r"""Build a :class:`~boardwise.core.model.DesignModel` from an ``.epro2`` backup.

Where ``.enet`` carries a finished netlist, an ``.epro2`` backup carries a
placed board. This module reconstructs the netlist view of that board so the
same L1 rules can run on both inputs.

How each :class:`~boardwise.core.model.Component` field is filled, and what
is measurably available on the LLC fixture (47 placed components):

===================  ===========================================================  =======
field                source                                                       filled
===================  ===========================================================  =======
``designator``       PCB ``ATTR key="Designator"`` on the COMPONENT               47/47
``value``            DEVICE ``Value`` attribute, else DEVICE title                47/47*
``footprint``        FOOTPRINT document title behind ``ATTR key="Footprint"``     43/47
``lcsc_part``        DEVICE ``Supplier Part``                                     44/47
``manufacturer``     DEVICE ``Manufacturer``                                      44/47
``mpn``              DEVICE ``Manufacturer Part``                                 44/47
``datasheet``        DEVICE ``Datasheet``                                         36/47
``props``            DEVICE attributes + instance attrs + resolve keys            all
``pins``             footprint pads (``pin_number``) and ``PAD_NET`` nets         all
===================  ===========================================================  =======

\* Only 10/47 devices define a ``Value`` attribute; the rest fall back to the
DEVICE title, which is what EasyEDA shows for parts that encode their value
in the device name ("10k", "472M 1KV", "US5M"). It is a display string, not a
parsed quantity.

Left deliberately empty, because the source data is not retained:

- ``Component.role`` / ``Component.block`` — stage-2 intent metadata, still
  unpopulated everywhere.

``Pin.name`` was empty for every ``.epro2`` board until 131a and is now filled.
The names live in SYMBOL documents, which :func:`split_documents` used to drop;
they are kept again and joined through the library — ``placement -> DEVICE ->
DEVICE["Symbol"] -> SYMBOL`` — because the PCB document names no symbol itself
(measured: a placement's attributes are ``Channel ID`` / ``Group ID`` /
``Unique ID`` / ``Value`` and nothing else). Measured coverage after the join:
**122/122, 33/33, 49/49 and 47/47** placements across the four board fixtures,
and 0 pins named on a backup that carries no SYMBOL documents. This is what
revives ``core.architecture._SUPPLY_PIN``, which had been matching nothing here.

The 4/47 components without a footprint name are the same 4 that carry no
``ATTR key="Footprint"``: they have no pad geometry in the backup either, so
they contribute no pins.

621D3 moved the **assembly** of this model to the Rust core, and 621D4 moved
the three library tables with it: ``off`` (the default) still walks the
documents here, while ``require`` sends this :class:`PcbContext` **and the raw
``DEVICE`` / ``FOOTPRINT`` / ``SYMBOL`` documents** to
``boardwise-cli model`` as one ``pcb-design`` batch and consumes the board it
answers (:mod:`boardwise.core.libraryjson`). The public
:func:`device_metas` / :func:`footprint_titles` / :func:`symbol_pin_names` in
``require`` read the same batch and take its ``library`` half, so the library a
caller asks for and the library the model was built from are one reading, not
two. Both modes read the same context and the same documents.

621D6 made the two batches **one**. ``build_design_model`` walks the context
with ``defer_declarations=True`` (geometry and placement context, no D2 batch,
no Python ``LAYER`` / ``LAYER_PHYS`` / ``NET`` branch), asks one
``pcb-board`` batch for the declarations **and** the library **and** the board,
and writes the answer's three tables back into that same ``PcbContext``
(:meth:`~boardwise.parsers.epru.Epro2Source.backfill_declarations`) before it
returns. A fresh build is therefore one process instead of two, the geometry
that follows reads the same context, and no path reaches D2's domain twice
(:mod:`boardwise.core.boardjson` owns the document and reads both halves back
through D2's and D4's own single-result decoders).

621D5 changed what the batch **carries**. Production still sends D4's canonical
``{type,id,body}`` records, but only the ones the library read looks at:
:func:`_carried_record` keeps ``META`` for ``DEVICE`` / ``FOOTPRINT`` and
``PIN`` / ``ATTR`` for ``SYMBOL``, which drops 72% of a real backup's library
lines and took ROBOT's build from 0.2669s to 0.1726s.

The batch itself carries another transport — the surviving records' **original
lines** as ``domain="pcb-design-stream"`` (:func:`_stream_library` +
:func:`boardwise.core.libraryjson.build_stream`). It is measured **slower** than
the canonical one on the same projection (0.5274s vs 0.1726s on ROBOT), so it is
not what a build uses: it exists as an explicit differential/experiment API, has
no environment variable, and no caller reaches it through this module's public
functions. Both transports project the same records, so the difference they
measure is the transport itself.

621E2 gave that whole build a fallback. ``BOARDWISE_RUST_REVIEW=auto`` asks the
same ``pcb-board`` batch — same deferral, same document, same identity, so a
success is ``require``'s model — and, when the backend refuses **by name**,
answers with a complete Python build **from zero**: :func:`_fresh_python_model`
re-walks the document instead of reading the deferred half, so ``auto`` never
hands out a half-filled context and never raises ``DeferredDeclarationsError``
(that error stays ``off``'s statement about a state ``off`` cannot fill). The
three public library APIs state the same switch once (:func:`_rust_library`).
``off`` and ``require`` are what they were, byte for byte.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..core import boardjson, designjson, libraryjson, modeljson, reviewmath
from ..core.model import Component, DesignModel, Net, Pin
from .enet import optional_object, require_object
from .epru import (
    DEVICE_DOC_TYPE,
    FOOTPRINT_DOC_TYPE,
    PCB_DOC_TYPE,
    SYMBOL_DOC_TYPE,
    Document,
    Epro2Source,
    PcbContext,
    collect_pcb_context,
    declaration_records,
)

__all__ = [
    "DeviceMeta", "device_metas", "footprint_titles", "symbol_pin_names",
    "build_design_model",
]

#: The three ATTR keys that describe one SYMBOL pin. Same three the schematic
#: parser reads (`parsers/schematic.py::_PIN_ATTR_KEYS`); restated here because
#: this module walks SYMBOL records itself and must not import the schematic
#: parser to learn them.
_PIN_ATTR_KEYS = frozenset({"Pin Number", "Pin Name"})


#: DEVICE attribute keys mapped onto the first-class Component fields. The
#: same key names are used by the ``.enet`` export, so a rule cannot tell the
#: two inputs apart.
ATTR_VALUE = "Value"
ATTR_LCSC = "Supplier Part"
ATTR_MANUFACTURER = "Manufacturer"
ATTR_MPN = "Manufacturer Part"
ATTR_DATASHEET = "Datasheet"

#: The DEVICE attribute pointing at the SYMBOL document that names this
#: device's pins. It is the PCB-side model's **only** route to a pin name: a
# placement's own attributes carry no symbol pointer (131a).
ATTR_SYMBOL = "Symbol"

#: EasyEDA writes the string "null" where a library attribute is unset.
_NULL_LITERALS = {"", "null", "NULL", "None", "-"}

#: 621E2: the slice names ``auto``'s fallback reports, one per model-side
#: ``boardwise-cli model`` call point. They are frozen strings — a debug line
#: names the same batch across releases — and they are the *build's* names, not a
#: sub-step's, because a fallback takes the whole build (never half of each).
MODEL_SLICE = "pcb-board model batch"
LIBRARY_SLICE = "pcb-board library batch"


@dataclass
class DeviceMeta:
    """The library metadata of one DEVICE document."""

    uuid: str
    title: str = ""
    attributes: dict[str, Any] = field(default_factory=dict)


def _clean(value: Any) -> str:
    """Normalise an attribute value; unset ones (``"null"``) become ``""``."""
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text in _NULL_LITERALS else text


def device_metas(source: Epro2Source) -> dict[str, DeviceMeta]:
    """Return DEVICE document uuid -> its library metadata.

    The two dict-shaped fields it joins are shape-gated (:class:`NetlistShapeError`,
    issue #28): a record stream whose DEVICE ``attributes`` is a list is a damaged
    file, and saying *where* beats an ``AttributeError`` from inside this walk —
    everything downstream reads these attributes as a mapping.

    621D4: under ``require`` the table is the ``library.devices`` half of one
    ``pcb-design`` batch (:mod:`boardwise.core.libraryjson`) read from the same
    ``DEVICE`` documents — one reading, shared with the model that batch also
    answers. ``off`` keeps the walk below and starts no process. 621E2: ``auto``
    asks that batch and, on a named backend refusal, answers with the same walk
    (:func:`_walk_device_metas`) — one backend for the table, whole.
    """
    library = _rust_library(source)
    if library is not None:
        return {
            uuid: DeviceMeta(
                uuid=uuid, title=device.title, attributes=dict(device.attributes)
            )
            for uuid, device in library.devices.items()
        }
    return _walk_device_metas(source)


def _walk_device_metas(source: Epro2Source) -> dict[str, DeviceMeta]:
    """The DEVICE walk: ``off``'s answer, and ``auto``'s fallback (621E2)."""
    metas: dict[str, DeviceMeta] = {}
    for document in source.documents_of_type(DEVICE_DOC_TYPE):
        for record in document.records:
            if record.type != "META" or record.body is None or document.uuid is None:
                continue
            where = f"DEVICE {document.uuid}"
            body = require_object(record.body, where)
            metas[document.uuid] = DeviceMeta(
                uuid=document.uuid,
                title=str(body.get("title") or ""),
                attributes=optional_object(body.get("attributes"), f"{where}.attributes"),
            )
    return metas


def footprint_titles(source: Epro2Source) -> dict[str, str]:
    """Return FOOTPRINT document uuid -> its title (the footprint name).

    This is the footprint actually on the board. ``COMPONENT.attrs["Origin
    Footprint"]`` is *not* used for ``Component.footprint``: it records the
    footprint the part was imported with and goes stale when the designer
    swaps it (measured: C1 has ``Origin Footprint``
    ``CAP-TH_L7.9-W3.5-P7.50-D0.5-S2.4`` but sits on
    ``CAP-SMD_L8.0-W6.0-LS11.4``).

    621D4/621E2: ``require`` reads the same batch, and ``auto`` reads it or falls
    back to this walk (:func:`_walk_footprint_titles`).
    """
    library = _rust_library(source)
    if library is not None:
        return dict(library.footprints)
    return _walk_footprint_titles(source)


def _walk_footprint_titles(source: Epro2Source) -> dict[str, str]:
    """The FOOTPRINT walk: ``off``'s answer, and ``auto``'s fallback (621E2)."""
    titles: dict[str, str] = {}
    for document in source.documents_of_type(FOOTPRINT_DOC_TYPE):
        if document.uuid is None:
            continue
        for record in document.records:
            if record.type == "META" and record.body is not None:
                titles[document.uuid] = str(record.body.get("title") or "")
    return titles


def symbol_pin_names(source: Epro2Source) -> dict[str, dict[str, str]]:
    """SYMBOL document uuid -> ``pin number -> Pin Name`` (131a).

    This is the **only** place an ``.epro2`` backup writes a pin's name, and
    :func:`build_design_model` joins through the library to fill ``Pin.name`` on
    the PCB side. Measured on the fixtures: a placement's own PCB attributes
    carry ``Channel ID`` / ``Group ID`` / ``Unique ID`` / ``Value`` and **no**
    ``Symbol`` pointer, so the only route is ``placement ->
    DEVICE (placement.attrs["Device"]) -> DEVICE.attributes["Symbol"] ->
    SYMBOL`` — resolved for 122/122, 33/33, 49/49 and 47/47 placements on the
    four board fixtures.

    Two phases, and the order is the point — the same displacement the
    schematic parser documents (``parsers/schematic.py::_commit_symbol``): a
    3.2.186 incremental save appends a changed pin's attributes to the **end**
    of the SYMBOL document, so a pin's attributes are filed by the ``parentId``
    that names it and never by stream position. Every ``PIN`` row is collected
    first, under **both** of its spellings (its own record ``id`` and the
    synthesised ``e<zIndex>`` ref — a V3 file uses either, and on the golden
    board they differ for 12 pin rows), then the attributes are attributed in
    stream order, falling back to the open run only when the ``parentId`` names
    nothing this walk indexed. A field is never overwritten, so nothing already
    placed moves.

    Returns empty for a backup carrying no SYMBOL documents rather than raising:
    names are *extra* evidence, and a board saved before they existed still
    parses.

    621D4: under ``require`` the table is the ``library.symbols`` half of the
    same ``pcb-design`` batch, so the two-phase attribution above is the
    backend's and this walk does not run. 621E2: ``auto`` asks that batch and, on
    a named backend refusal, runs this walk (:func:`_walk_symbol_pin_names`).
    """
    library = _rust_library(source)
    if library is not None:
        return {uuid: dict(table) for uuid, table in library.symbols.items()}
    return _walk_symbol_pin_names(source)


def _walk_symbol_pin_names(source: Epro2Source) -> dict[str, dict[str, str]]:
    """The two-phase SYMBOL attribution: ``off``'s answer, ``auto``'s fallback."""
    names: dict[str, dict[str, str]] = {}
    for document in source.documents_of_type(SYMBOL_DOC_TYPE):
        uuid = document.uuid
        if not uuid:
            continue
        # pin record id -> [number, name]; each PIN is indexed under both
        # spellings, pointing at the same mutable pair.
        slots: dict[str, list[str]] = {}
        indexed: list[list[str]] = []
        for record in document.records:
            body = record.body
            if body is None or record.type != "PIN":
                continue
            pair = ["", ""]
            indexed.append(pair)
            if record.id:
                slots.setdefault(str(record.id), pair)
            slots.setdefault(f"e{body.get('zIndex')}", pair)
        if not indexed:
            continue
        open_slot: list[str] | None = None
        for record in document.records:
            body = record.body
            if body is None:
                continue
            if record.type == "PIN":
                ref = f"e{body.get('zIndex')}"
                open_slot = slots.get(str(record.id or "")) or slots.get(ref)
                continue
            if record.type != "ATTR":
                continue
            key = str(body.get("key") or "")
            if key not in _PIN_ATTR_KEYS:
                continue
            value = str(body.get("value") or "").strip()
            if not value or value == "null":
                continue
            index = 0 if key == "Pin Number" else 1
            slot = slots.get(str(body.get("parentId") or ""))
            if slot is None:
                slot = open_slot
            # First writer wins: a duplicate attribute can only land on a pin
            # that has none, so nothing already placed is displaced.
            if slot is not None and not slot[index]:
                slot[index] = value
        table = {number: name for number, name in indexed if number and name}
        if table:
            names[uuid] = table
    return names


def _pin_sort_key(number: str) -> tuple[int, int | float, str]:
    """Sort pin numbers naturally: ``"2"`` before ``"10"``, letters last."""
    try:
        return (0, int(number), "")
    except ValueError:
        return (1, float("inf"), number)


def build_design_model(
    source: Epro2Source, document: "Document | None" = None
) -> DesignModel:
    """Build the netlist view of an already-decoded :class:`Epro2Source`.

    Uses the cached :class:`PcbContext`, so building geometry and the model
    from one ``.epro2`` walks the PCB document exactly once. Components are
    keyed by designator — the same key :class:`BoardGeometry` exposes through
    ``board.component(designator)`` — so the two views cross-reference.

    ``document`` scopes the read to **one** PCB document (131c). Omitting it
    keeps the historic behaviour exactly: the backup's *first* PCB document,
    cached on the source. So every existing caller is unaffected, and a caller
    that wants one model per board (the PCB review runner does) says which
    document it means. The historic default is the first-document blind spot
    131c's ``run_pcb_review`` closes for the rules, not for the parser — see
    :func:`boardwise.engines.pcbreview.run_pcb_review`.

    Returns an empty model (not an error) when the backup has no PCB
    document, so batch runs survive a backup that was saved before layout.

    621D3/621D4: the *assembly* of that model — the props/value/footprint join,
    ``_group_pins``, the natural pin order, the reverse-built net list and the
    designator fold — happens in ``boardwise-cli model`` when
    ``BOARDWISE_RUST_REVIEW=require``, together with the DEVICE / FOOTPRINT /
    SYMBOL library tables it is assembled from: one ``pcb-design`` batch per
    PCB document (:mod:`boardwise.core.libraryjson`). ``off`` reads the same
    context and assembles the same board here, including the three library
    walks (:func:`_python_model`). The mode is the shared one
    (:func:`boardwise.core.reviewmath.backend_mode`), and in ``require`` a
    missing binary, a timeout, a bad answer or an identity that does not match
    raises :class:`~boardwise.core.reviewmath.ReviewMathBackendError`.
    621D5: the ``require`` batch is D4's canonical records, projected down to the
    ones the library read uses (:func:`_one_board`, 621D6's batch). The raw-line transport is a
    separate, explicitly called API — never a mode and never a default.

    621E2 §3 (D6): ``auto`` asks the very same batch — the deferral, the batch and
    the backfill are ``require``'s, so a success is ``require``'s model — and when
    the backend refuses **by name** it answers with a whole new Python build from
    zero (:func:`_fresh_python_model`): a fresh, complete walk of the document,
    never the deferred half-product (:class:`~boardwise.parsers.epru.
    DeferredDeclarationsError` is ``off``'s statement, not ``auto``'s), and never
    one document half Rust and half Python.
    """
    mode = reviewmath.backend_mode()
    # 621D6: under `require` the context is walked **without** the three
    # declaration tables and without D2's batch, because the one `pcb-board`
    # batch below answers them together with the library and the board; every
    # other shape of this function is the historic one. 621E2: `auto` defers the
    # same way, so its Rust half *is* this build — the price of that is paid on
    # the fallback, which re-walks from zero.
    context = _walk(source, document, defer_declarations=mode != "off")
    if context is None:
        return _python_model(source, None)
    if mode == "off":
        return _python_model(source, context)
    return reviewmath.rust_or_python(
        mode,
        lambda: _pcb_board_model(context, source, document),
        lambda: _fresh_python_model(source, document),
        slice_name=MODEL_SLICE,
    )


def _walk(
    source: Epro2Source,
    document: "Document | None",
    *,
    defer_declarations: bool,
    rust_declarations: bool = True,
) -> "PcbContext | None":
    """This board's context, walked once — cached, or scoped to ``document``."""
    if defer_declarations:
        source.snapshot_stats()
    if document is None:
        return source.pcb_context(
            defer_declarations=defer_declarations,
            rust_declarations=rust_declarations,
        )
    return collect_pcb_context(
        document,
        source.footprints(),
        source.stats,
        source.footprint_artwork(),
        defer_declarations=defer_declarations,
        rust_declarations=rust_declarations,
    )


def _fresh_python_model(
    source: Epro2Source, document: "Document | None"
) -> DesignModel:
    """``auto``'s fallback: the whole Python build, from zero (621E2 §3, D6).

    The Rust attempt left nothing anybody may read — under ``require``'s shape
    the cached context is a *pending* one whose three tables the batch still
    owed. So this walks the document again, deferring nothing: a deferred cache
    is discarded by :meth:`~boardwise.parsers.epru.Epro2Source.pcb_context`
    itself (``auto`` re-walks instead of raising
    :class:`~boardwise.parsers.epru.DeferredDeclarationsError`), and the three
    library walks answer in Python rather than asking the backend a second time.
    What comes back is ``off``'s model, whole — the one behaviour where ``auto``
    and ``off`` may differ is that ``auto`` is never handed a half-product. The
    discarded walk's audit counts are taken back as well
    (:meth:`~boardwise.parsers.epru.Epro2Source.restore_stats`), so the
    ``BoardGeometry`` that carries ``stats`` is ``off``'s too.
    """
    source.restore_stats()
    context = _walk(source, document, defer_declarations=False, rust_declarations=False)
    return _python_model(source, context)


def _python_model(
    source: Epro2Source, context: "PcbContext | None"
) -> DesignModel:
    """The model, assembled in Python from an already-walked context (``off``).

    ``context`` is ``None`` when the backup has no PCB document: the answer is
    then the empty model with the project meta, and not an error.
    """
    model = DesignModel()
    if context is None:
        model.raw["project"] = dict(source.project_meta)
        return model

    devices = _walk_device_metas(source)
    footprints = _walk_footprint_titles(source)
    symbols = _walk_symbol_pin_names(source)

    pins_by_component = _group_pins(context, _pin_names_of(context, devices, symbols))

    for placement in context.placements:
        designator = placement.designator or placement.id
        device_uuid = context.device_ids.get(placement.id)
        device = devices.get(device_uuid) if device_uuid else None
        attributes = device.attributes if device is not None else {}

        footprint_uuid = placement.footprint
        footprint_name = (
            footprints.get(footprint_uuid, "") if footprint_uuid else ""
        ) or _clean(placement.attrs.get("Origin Footprint"))

        props: dict[str, Any] = dict(attributes)
        props.update(placement.attrs)
        props["Device"] = device_uuid or ""
        props["DeviceTitle"] = device.title if device is not None else ""
        props["Footprint"] = footprint_uuid or ""
        props["FootprintName"] = footprint_name

        model.components[designator] = Component(
            uid=placement.id,
            designator=designator,
            value=_clean(attributes.get(ATTR_VALUE))
            or (device.title if device is not None else ""),
            footprint=footprint_name,
            lcsc_part=_clean(attributes.get(ATTR_LCSC)),
            manufacturer=_clean(attributes.get(ATTR_MANUFACTURER)),
            mpn=_clean(attributes.get(ATTR_MPN)),
            datasheet=_clean(attributes.get(ATTR_DATASHEET)),
            props=props,
            pins=pins_by_component.get(placement.id, []),
        )

    # Reverse-build the net list from component pins — identical to the
    # .enet path, so L1 rules see the same structure either way.
    for component in model.components.values():
        for pin in component.pins:
            if pin.net is None:
                continue
            net = model.nets.setdefault(pin.net, Net(name=pin.net))
            net.pins.append((component.designator, pin.number))

    model.raw["project"] = dict(source.project_meta)
    return model


def _rust_library(source: Epro2Source) -> libraryjson.Library | None:
    """This backup's library from **one** batch, or ``None`` when Python answers.

    ``off`` asks for nothing — the three walks below are its answer — and
    ``auto`` asks the same batch ``require`` asks and, on a named backend
    refusal, answers with those walks. Stating the switch once here is what keeps
    each public library API to exactly one Python reading
    (:func:`_walk_device_metas`, :func:`_walk_footprint_titles`,
    :func:`_walk_symbol_pin_names`), and what keeps ``auto``'s fallback from
    asking a backend that has already refused for the same build.
    """
    mode = reviewmath.backend_mode()
    if mode == "off":
        return None
    return reviewmath.rust_or_python(
        mode,
        lambda: _library_answer(source),
        lambda: None,
        slice_name=LIBRARY_SLICE,
    )


def _library_answer(
    source: Epro2Source, document: "Document | None" = None
) -> libraryjson.Library:
    """One library batch over this backup's documents (621D4/621D5).

    The public library APIs only want the ``library`` half, so the context they
    send is **empty** — the library does not depend on the board, and this
    keeps the batch's work items to the records themselves. An empty context
    participates rather than being skipped: a backup with no PCB document still
    has a library, and losing it because the board was saved before layout is
    exactly what §5 forbids.

    ``identity`` still names the board the answer belongs to (the first PCB
    document's uuid, or empty when there is none), so a batch for this backup
    is the same document the model batch would carry. 621D6: those APIs now ask
    D6's ``pcb-board`` domain as well — with **no** declaration records, since a
    library does not depend on the board — and take its ``library`` half; a
    backup with no PCB document therefore answers empty declarations and its
    real library, and the build for it still starts no process at all.

    621D5/621D6: :func:`_one_board` pins D4's canonical transport for every source —
    the raw-line stream is an explicit API, not a choice this layer makes.
    """
    target = document if document is not None else source.first_document(PCB_DOC_TYPE)
    return _one_board(source, target, PcbContext(), ()).library


def _pcb_board_model(
    context: PcbContext,
    source: Epro2Source,
    document: "Document | None",
) -> DesignModel:
    """This document's model, assembled by ``boardwise-cli model`` (621D4–621D6).

    The batch carries the same :class:`PcbContext` D3 sent plus the raw
    ``DEVICE`` / ``FOOTPRINT`` / ``SYMBOL`` documents, and the model comes back
    already built from that answer's own library — there is no second library
    read on this path, which is the whole point of §1.

    ``identity`` is what this layer can prove, exactly as the declarations
    batch states it: the source string the run was given, the document's own
    ``uuid`` (empty when it has none — never invented), the document's
    ``editVersion`` when it is a string, and ``title`` as ``None`` because a
    PCB document's title is the caller's mapping (``project_meta``), not this
    document's own statement.

    ``document`` is ``None`` when the caller asked for the backup's first PCB
    document; the document *behind* the cached context is looked up the same
    way :meth:`Epro2Source.pcb_context` looked it up, so the identity names the
    board the context was walked from.
    """
    target = document if document is not None else source.first_document(PCB_DOC_TYPE)
    board = _one_board(
        source,
        target,
        context,
        () if target is None else declaration_records(target),
    )
    # 621D6 §4: the answer's three tables go back into the **same** context the
    # walk produced, before this function returns — geometry, model and every
    # later consumer read one object, and D2 is never asked again.
    source.backfill_declarations(
        context,
        board.declarations,
        document=target,
        footprints=source.footprints(),
        artwork=source.footprint_artwork(),
    )
    return board.library.model


def _one_board(
    source: Epro2Source,
    target: "Document | None",
    context: PcbContext,
    declarations: "tuple[modeljson.DeclarationRecord, ...]",
) -> boardjson.Board:
    """One board — declarations, library and model — in one batch (621D6 §1).

    The domain is ``pcb-board``: D2's declaration records and D4's canonical
    ``{type,id,body}`` library records travel in one document, so the three
    declaration tables, the library and the board built from it are one answer
    from one process. D2's and D4's own domains stay for their direct APIs.

    Production is pinned: the batch carries decoded ``{type,id,body}`` records no
    matter what the source holds. 621D5 measured the alternative and lost —
    ROBOT's surviving raw lines took 0.6025s against 0.2669s canonically, and
    0.5274s against 0.1726s once both carried the same projection — so the raw
    stream is **not** what a build uses, and a source having the text is not a
    reason to reach for it.

    What the batch carries is nevertheless a projection: :func:`_carried_record`
    drops the record types the library read never looks at (72% of ROBOT's
    library lines). That is the optimisation that survived measurement, and it
    benefits this transport directly.

    The stream remains available to a caller that names it —
    :func:`boardwise.core.libraryjson.build_stream` fed by
    :func:`_stream_library` — as an explicit differential/experiment path. It is
    not reachable from here, there is no environment variable for it, and no
    caller can get it by accident.
    """
    return boardjson.build(
        _document_identity(source, target),
        declarations,
        _connectivity_input(context, source.project_meta),
        _library_documents(source),
    )


def _stream_library(
    source: Epro2Source,
) -> tuple[libraryjson.StreamDocument, ...] | None:
    """This source's library documents as surviving original record lines (§3).

    One walk over ``source.documents`` — the **same set, in the same order,** as
    D4's :func:`_library_documents` — keeping only the documents whose records
    this batch carries. Which chunk a document's lines come from is that
    document's own business: each one is sliced out of ``source.raw_stream(document)``
    by its own ``line_no``, so a project whose boards live in separate files
    still hands the backend one library set, each fragment addressed in the file
    it was read from.

    That is deliberately *not* scoped to the board being asked about: a document
    is a library document because the source has it, not because it happens to
    sit in the same file as this board. Scoping by chunk would drop a library
    another file legitimately holds and answer a board from less than ``off`` and
    D4 answer it from — a semantic change this batch must not make. (038P1's own
    guards already refuse the one unsafe case: two files whose copies of a
    library uuid disagree.)

    Two kinds of record do not travel: ``DOCHEAD`` (it introduces a document, it
    is not a record of one) and a record whose body is empty (``…||`` states
    nothing). A document left with no lines at all still travels with ``text=""``
    — see :class:`boardwise.core.libraryjson.StreamDocument`.

    Returns ``None`` — the whole batch falls back to D4's canonical records —
    as soon as **any** document cannot be addressed: a hand-built source keeps no
    raw text at all, and a source that decoded a document from a chunk it cannot
    name must not have that document's lines guessed. Half a stream and half a
    canonical library would be two readings dressed as one.
    """
    if not source.raw_chunks:
        return None
    documents: list[libraryjson.StreamDocument] = []
    for document in source.documents:
        if document.doc_type not in libraryjson.LIBRARY_DOC_TYPES:
            continue
        uuid = _document_uuid(document)
        if uuid is _SKIP_DOCUMENT:
            continue
        chunk = source.raw_stream(document)
        if chunk is None:
            return None
        documents.append(
            libraryjson.StreamDocument(
                doc_type=document.doc_type,
                uuid=uuid,
                text=_surviving_text(document, chunk.split("\n")),
            )
        )
    return tuple(documents)


#: Returned by :func:`_document_uuid` for a document the library key cannot hold.
_SKIP_DOCUMENT = object()

#: Which record types of a library document the library read actually looks at
#: (621D5 perf). ``DEVICE`` / ``FOOTPRINT`` state their title in a ``META``;
#: ``SYMBOL`` states its pins in ``PIN`` and their names in ``ATTR``. A library
#: document also carries graphics, pads, text and marks — 3931 of ROBOT's 5494
#: projected records, 72% — and nothing in this package reads one of them.
_LIBRARY_RECORD_KINDS: dict[str, frozenset[str]] = {
    DEVICE_DOC_TYPE: frozenset({"META"}),
    FOOTPRINT_DOC_TYPE: frozenset({"META"}),
    SYMBOL_DOC_TYPE: frozenset({"PIN", "ATTR"}),
}


def _carried_record(document: "Document", record) -> bool:
    """Does this record state anything the library read looks at? (§2, §3)

    One predicate for **both** transports (:func:`_library_documents` for D4's
    canonical records, :func:`_surviving_text` for D5's raw lines), because the
    two must project the same records or their libraries could differ by
    transport. Three things never travel: ``DOCHEAD`` (it introduces a document,
    it is not a record of one), a record with no body (``…||`` states nothing),
    and a record type no reader of this document reads.

    This filters only what crosses the seam — never what a reader sees. ``off``
    still walks the whole document, and the backend's own readers already skip
    exactly these types, so the library and the board are unchanged.
    """
    if record.type == "DOCHEAD" or record.body is None:
        return False
    kinds = _LIBRARY_RECORD_KINDS.get(str(document.doc_type))
    return kinds is None or record.type in kinds


def _surviving_text(document: "Document", lines: list[str]) -> str:
    """The original lines of ``document``'s surviving records, in file order.

    ``lines`` is the chunk ``document`` was decoded from, split exactly the way
    :func:`boardwise.parsers.epru_stream.iter_epru_records` split it, so
    ``record.line_no`` addresses this list and nothing else. What travels is
    :func:`_carried_record`'s answer — the same predicate D4's canonical records
    use, so the two transports project one set of records. Nothing is dropped
    *late*: a record the batch never carries is not sent and then ignored, it is
    not sent.
    """
    picked: list[str] = []
    for record in document.records:
        if not _carried_record(document, record):
            continue
        picked.append(lines[record.line_no])
    return "\n".join(picked)



def _document_identity(
    source: Epro2Source, target: "Document | None"
) -> modeljson.Identity:
    """The identity one PCB document is asked under (D3's, unchanged)."""
    return modeljson.Identity(
        source=str(source.stats.source or ""),
        board_uuid=str(getattr(target, "uuid", "") or ""),
        title=None,
        edit_version=(
            target.edit_version
            if isinstance(getattr(target, "edit_version", None), str)
            else None
        ),
    )


def _document_uuid(document: "Document") -> object:
    """The library key of one document, or :data:`_SKIP_DOCUMENT` (§2, §3).

    A DEVICE / FOOTPRINT document with no uuid is skipped exactly where the
    ``off`` walks skip it (the first META's key), and a SYMBOL document is
    skipped on any falsy uuid — a document that states no key states no entry.
    One function for both transports, because the two must skip the same
    documents or their libraries would differ by transport.
    """
    if document.doc_type == "SYMBOL":
        return document.uuid or _SKIP_DOCUMENT
    return document.uuid if document.uuid is not None else _SKIP_DOCUMENT


def _library_documents(source: Epro2Source) -> tuple[libraryjson.LibraryDocument, ...]:
    """This backup's raw ``DEVICE`` / ``FOOTPRINT`` / ``SYMBOL`` documents (§2).

    The order is ``source.documents``'s own — one walk over the stream, not
    three ``documents_of_type`` passes stitched together — because the batch's
    「首次位置、最后值」 answers are decided by it. Within a document the
    records keep file order, and :func:`_carried_record` decides what travels:
    not ``DOCHEAD``, not an empty body, and not a record type the library read
    does not look at (621D5). The document itself stays even when that leaves it
    with no records.

    The projection is **transport-neutral**: D5's raw lines use the same
    predicate, so a record cannot be carried by one transport and dropped by the
    other. ``off`` is unaffected — it walks the whole document, and the types
    dropped here are exactly the ones its own readers already skip.
    """
    documents: list[libraryjson.LibraryDocument] = []
    for document in source.documents:
        if document.doc_type not in libraryjson.LIBRARY_DOC_TYPES:
            continue
        uuid = _document_uuid(document)
        if uuid is _SKIP_DOCUMENT:
            continue
        records = tuple(
            libraryjson.Record(type=record.type, id=record.id, body=record.body)
            for record in document.records
            if _carried_record(document, record)
        )
        documents.append(
            libraryjson.LibraryDocument(
                doc_type=document.doc_type,
                uuid=uuid,
                records=records,
            )
        )
    return tuple(documents)


def _connectivity_input(
    context: PcbContext,
    project_meta: dict[str, Any],
) -> designjson.Connectivity:
    """The canonical connectivity tables of one already-read PCB document (§2).

    This is a **projection**, not a second reading: every value is what
    :func:`collect_pcb_context` already produced, in the order it produced it.
    Two orders are load-bearing and are not sorted here:

    * ``pads`` follows ``context.pads`` and ``padNets`` follows
      ``context.pad_nets_by_pin.items()``, because 「先 pads 后 padNets」 and
      「首次建立、重复只补网」 are decided by that order;
    * ``placements`` follows ``context.placements``, because a repeated
      designator keeps the first position and the last component.

    The three library tables are **empty** here on purpose (621D4): the raw
    library documents travel beside this projection in the same batch, and the
    backend reads them. Sending a Python library read as well would be the
    second set of facts the batch exists to prevent.

    ``attrs`` and ``project`` travel as the original objects: this layer
    decides *which* keys exist, never what they contain.
    """
    return designjson.Connectivity(
        project=dict(project_meta),
        placements=tuple(
            designjson.Placement(
                id=placement.id,
                designator=placement.designator or placement.id,
                footprint=placement.footprint,
                device_id=context.device_ids.get(placement.id, ""),
                attrs=placement.attrs,
            )
            for placement in context.placements
        ),
        pads=tuple(
            designjson.Pad(
                component_id=pad.component_id or "",
                pin_number=pad.pin_number or "",
                net=pad.net,
            )
            for pad in context.pads
        ),
        pad_nets=tuple(
            designjson.Pad(component_id=component_id, pin_number=number, net=net)
            for (component_id, number), net in context.pad_nets_by_pin.items()
        ),
    )


def _pin_names_of(
    context: PcbContext,
    devices: dict[str, DeviceMeta],
    symbols: dict[str, dict[str, str]],
) -> dict[str, dict[str, str]]:
    """Placement id -> ``pin number -> Pin Name``, joined through the library.

    The join is ``placement -> DEVICE -> DEVICE["Symbol"] -> SYMBOL`` because
    the PCB document itself names no symbol (measured: placement attrs are
    ``Channel ID`` / ``Group ID`` / ``Unique ID`` / ``Value`` only). A placement
    whose device, whose ``Symbol`` attribute or whose symbol document is missing
    contributes **no** names — the pins keep ``name=""`` and every consumer
    already treats that as "not measured" rather than as "no name".

    Only *named* pins are listed. A symbol pin the library left unnamed is not
    an entry, so a lookup can never mistake the absence of an entry for a name
    that was read and found empty.
    """
    names: dict[str, dict[str, str]] = {}
    for placement in context.placements:
        device_uuid = context.device_ids.get(placement.id)
        device = devices.get(device_uuid) if device_uuid else None
        if device is None:
            continue
        symbol_uuid = _clean(device.attributes.get(ATTR_SYMBOL))
        if not symbol_uuid:
            continue
        table = symbols.get(symbol_uuid)
        if table:
            names[placement.id] = table
    return names


def _group_pins(
    context: PcbContext, names_by_component: dict[str, dict[str, str]] | None = None
) -> dict[str, list[Pin]]:
    """Group pins by component id, from footprint pads then ``PAD_NET``.

    Pads come first because they are the physical pins; ``PAD_NET`` records
    that name a pin no pad instantiated still describe real connectivity, so
    they are appended rather than dropped. ``names_by_component`` supplies the
    ``Pin Name`` the SYMBOL document declares (131a); a pin the library leaves
    unnamed keeps ``name=""``. Unconnected pins get ``net=None``.
    """
    pins: dict[str, list[Pin]] = {}
    seen: dict[str, set[str]] = {}
    names = names_by_component or {}

    def add(component_id: str, number: str, net: str | None) -> None:
        if not number:
            return
        bucket = pins.setdefault(component_id, [])
        known = seen.setdefault(component_id, set())
        if number in known:
            # Second sighting: only fill in a net the pad did not carry.
            if net is not None:
                for existing in bucket:
                    if existing.number == number and existing.net is None:
                        existing.net = net
            return
        known.add(number)
        bucket.append(
            Pin(
                number=number,
                name=names.get(component_id, {}).get(number, ""),
                net=net,
            )
        )

    for pad in context.pads:
        if pad.component_id:
            add(pad.component_id, pad.pin_number or "", pad.net)
    for (component_id, number), net in context.pad_nets_by_pin.items():
        add(component_id, number, net)

    for bucket in pins.values():
        bucket.sort(key=lambda pin: _pin_sort_key(pin.number))
    return pins
