"""Schematic-side design model: SCH_PAGE -> components, pins, nets.

001/002 built the PCB-side parsers; this module is 005's addition for
schematic-only projects (the CH340G golden board has no PCB). It reads the
same ``.epru`` record stream (via :func:`iter_epru_records`, so the framing
stays in one place) and produces the regular
:class:`boardwise.core.model.DesignModel` contract, so ``compare`` and the
future generator work on one shape regardless of the source.

Encoding notes (measured on ``tests/fixtures/ch340_golden.epro2``, EasyEDA
Pro 3.2.149):

- A component instance is a ``COMPONENT`` record (``partId``, ``x``, ``y``,
  ``rotation``, ``isMirror``) followed in the stream by its ``ATTR`` records.
  ``Symbol`` names the SYMBOL document (uuid) that defines the symbol,
  ``Device`` the DEVICE document, ``Designator`` the instance designator.
  The linkage is pure stream adjacency — the attributes' ``parentId`` is the
  *symbol* uuid, not the instance's.
- A SYMBOL document defines pins: ``PIN`` records whose ``(x, y)`` is the
  connection point in symbol-local coordinates, with the pin number in a
  ``Pin Number`` ATTR that *names* the pin through ``parentId`` — either the
  synthesised ``"e<pin zIndex>"`` (V3 exports) or the ``PIN`` row's own ``id``
  (measured on 3.2.186's incrementally saved symbols, where that id is a hash).
  The attribute may sit anywhere in the document: 3.2.186 appends a changed
  pin's attributes to the **end** of it (049, ``docs/epru-format.md`` §8.1).
- Wires: a ``WIRE`` head record followed by ``LINE`` segments; segments of
  one wire share a ``lineGroup``. A ``NET`` ATTR whose ``parentId`` is a
  ``lineGroup`` names that wire (usually empty — most nets are unnamed).
- Power symbols are component instances without a designator that carry a
  ``Global Net Name`` ATTR (``VCC``, ``GND``, ``+5V`` ...); their symbol pin
  names the net it touches. A *standalone* ``Global Net Name`` ATTR (one
  whose ``parentId`` is neither the instance's ``partId`` nor a symbol-scoped
  ``parentId``) is a positioned power flag: its ``(x, y)`` is a connection
  point carrying that net name.
- ``NO_CONNECT`` ATTRs mark pins as intentionally unconnected; their
  ``parentId`` names a page-local container and a format-specific pin key.

Net names are resolved in this order: explicit ``NET`` label, power net
(symbol instance or standalone flag), then a deterministic fallback
(``NET1``, ``NET2``, ... assigned in a canonical cluster order) so the same
topology always yields the same names — golden-vs-candidate comparisons must
not depend on the editor's own auto-naming.

Known v0 limitations, recorded rather than hidden:

- Connectivity is endpoint-exact: a wire that *crosses* another, or that
  terminates in the middle of one (a T junction without a shared endpoint),
  is not detected. EasyEDA draws real junctions as shared endpoints.
"""

from __future__ import annotations

import math
import re
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

from boardwise.core.geometry import (
    COORD_PRECISION as _COORD_PRECISION,
)
from boardwise.core.geometry import transform_point as _transform_point
from boardwise.core.model import (
    TRUNCATED_BY_BLOCK_PORT,
    TRUNCATED_BY_CROSS_PAGE_DESIGNATOR,
    TRUNCATED_BY_DESIGNATOR,
    BoardModel,
    BoardRef,
    Component,
    DesignModel,
    MultiBoardProjectError,
    Net,
    Pin,
    ProjectModel,
    SymbolPlacement,
    output_exclusions,
    record_product_exclusion,
)
from boardwise.core.partkind import METADATA_TYPE_KEYS

from .epru_stream import (
    ParseStats,
    iter_epru_records,
    load_epru_text,
    resolve_records,
)

#: Round coordinates to this many decimals before matching endpoints to pins.
#: The stream stores grid-snapped values; float parsing can add trailing
#: noise, and 6 decimals is far below any real grid step.
#: Re-exported: the transform and the rounding live in `core.geometry`
#: now, because `core` cannot import `parsers` but both need them.
COORD_PRECISION = _COORD_PRECISION

Point = tuple[float, float]


@dataclass
class _PinSet:
    """One part's pins out of a multi-unit SYMBOL document (552).

    A dual op-amp is one ``DEVICE`` the library draws as two symbols: the SYMBOL
    document carries both units' ``PIN`` rows and each row names its own part by
    ``partId``. This is that partition, so a placement whose ``partId`` hits one
    of these keys can take **its** pins instead of every unit's.
    """

    pins: dict[str, tuple[Point, str]] = field(default_factory=dict)
    pin_names: dict[str, str] = field(default_factory=dict)
    pin_types: dict[str, str] = field(default_factory=dict)
    pin_lengths: dict[str, Any] = field(default_factory=dict)
    pin_rotations: dict[str, Any] = field(default_factory=dict)
    pin_texts: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)
    duplicate_numbers: bool = False


@dataclass
class _SymbolDef:
    """One SYMBOL library document.

    ``pins`` maps pin **number** -> (local point, ez key). ``pin_names`` maps
    the same numbers to the ``Pin Name`` attribute (``GND``, ``VBUS``, ``CC1``,
    …). The two are different identity systems for the same pin, and the
    second is what survives a library-symbol revision: measured 2026-09-14 on
    the golden board, where the file's USB-C symbol numbers its pins ``1..14``
    while the current library names the same physical contacts
    ``A1B12``/``B5``/``CC1`` — so a number-only identity is a false bank of
    differences, and the name is the stable key.
    """

    uuid: str
    title: str = ""
    pins: dict[str, tuple[Point, str]] = field(default_factory=dict)
    #: Pin number -> ``Pin Name`` attribute value (empty string when the
    #: symbol declares no name for that pin).
    pin_names: dict[str, str] = field(default_factory=dict)
    #: Pin number -> ``Pin Type`` (``Undefined``/``Power``/``Input``…).
    pin_types: dict[str, str] = field(default_factory=dict)
    #: ``PIN.partId`` -> the pins that part declares (552). Kept **beside** the
    #: full maps above, which stay complete for every consumer that has no unit.
    parts: dict[str, _PinSet] = field(default_factory=dict)
    #: Whether every numbered ``PIN`` of the document named a ``partId``, which
    #: makes ``parts`` a partition instead of a fragment. A document where some
    #: pins name no part may not be read per unit: the unit pins would silently
    #: drop the unnamed ones, and dropping pins is what this parser may not do.
    parts_complete: bool = False
    #: Pin number -> the raw ``length`` its ``PIN`` row stated, verbatim (a
    #: number normally, the file's own scalar when the row got it wrong). A key
    #: **absent** means that row stated none. Kept raw so the profile layer can
    #: tell "not stated" from "stated but unusable" without this parser deciding
    #: which numbers are legal.
    pin_lengths: dict[str, Any] = field(default_factory=dict)
    #: Pin number -> the raw ``rotation`` its ``PIN`` row stated, same rules.
    pin_rotations: dict[str, Any] = field(default_factory=dict)
    #: Pin number -> ``"name"``/``"number"`` -> the ``Pin Name``/``Pin Number``
    #: ATTR record that names that pin, geometry included (708B). Same key space
    #: as :attr:`pins`; a pin whose document states no such row has no key here.
    #: The merge stays first-wins per ``(pin, kind)``, exactly like the pin
    #: fields above: two copies are compared (:func:`_pin_text_conflicts`), never
    #: merged. The profile decides what of this it can state.
    pin_texts: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)


@dataclass
class _Instance:
    """One placed COMPONENT on a schematic page, with its trailing ATTRs."""

    part_id: str
    x: float
    y: float
    rotation: float
    is_mirror: bool
    z_index: Any = None
    attrs: dict[str, str] = field(default_factory=dict)
    #: The ``id`` of the ``COMPONENT`` record this placement was read from.
    #: It is what an attribute's ``parentId`` names when it belongs to this
    #: instance, and it is the only way to file an attribute that the editor
    #: wrote far away from its component (042 §WI-1) — "ATTR follows
    #: COMPONENT" is not a property of an incrementally saved document.
    record_id: str = ""
    #: The common ``parentId`` of the trailing attributes — the instance's
    #: container id in the original document. ``NO_CONNECT`` references pins
    #: through it (``"<container>-e<pin element id>"``).
    container_id: str = ""
    #: The ``SCH_PAGE`` document uuid this placement came from. Two pages are
    #: two coordinate systems (and, in a multi-board project, two boards), so
    #: every connectivity question is asked per page (040 §WI-1).
    page: str = ""


@dataclass
class _Page:
    """Everything the schematic pass needs from one ``SCH_PAGE`` document."""

    instances: list[_Instance] = field(default_factory=list)
    loose_attrs: list[dict[str, Any]] = field(default_factory=list)
    segments: dict[str, list[tuple[Point, Point]]] = field(default_factory=dict)


@dataclass(frozen=True)
class _LooseAttr:
    """A page-level ATTR together with the ``SCH_PAGE`` it was read from.

    *Loose* = it does not belong to the component before it: a ``NET`` label
    (its ``parentId`` is a wire group), a ``NO_CONNECT`` (a symbol pin), or a
    standalone ``Global Net Name`` flag. The page travels with it because both
    the flag's anchor and every coordinate lookup are page-local (040 §WI-1).
    """

    page: str
    body: dict[str, Any]


_PageKey = tuple[str, str]  # (SCH_PAGE uuid, local element id)


@dataclass
class _PageSplit:
    """One walk of the schematic records, ready for a page-scoped build.

    ``segments`` keeps **every** line group, graphics included: that is the raw
    drawing, and the replay path (:func:`collect_page_layout`) reads it as
    geometry. ``wire_groups`` names the subset a ``WIRE`` head owns — the only
    groups allowed to join a net (040 §WI-2; measured on the 毕设 board, where a
    header symbol's bracket graphic otherwise shorted three pins into one).

    A copied page can reuse every group id of the original. Scope *before*
    collecting segments, classifying wires or slicing boards: one board can
    itself contain multiple such pages.
    """

    instances: list[_Instance] = field(default_factory=list)
    loose: list[_LooseAttr] = field(default_factory=list)
    segments: dict[_PageKey, list[tuple[Point, Point]]] = field(default_factory=dict)
    wire_groups: set[_PageKey] = field(default_factory=set)
    # Keep repeated declarations before the instance attribute dict collapses them.
    sheet_fields: list[tuple[str, _Instance | None, dict[str, Any]]] = field(default_factory=list)

    def net_labels(self) -> Iterable[tuple[_PageKey, str]]:
        """Explicit names in source order, including empty values."""
        for item in self.loose:
            body = item.body
            if body.get("key") == "NET" and body.get("parentId"):
                yield (item.page, str(body["parentId"])), str(body.get("value") or "").strip()


def page_y(stored: Any) -> float:
    """A stored page y -> **canvas** y. This is the one negation (task 010c).

    Measured 2026-09-18 (task 010c, M1): the `.epro2` stores y *opposite* to the
    editor's canvas — `stored_y = -canvas_y`, exact on 35 of 42 parts when the
    live `sch.geometry` of a project is compared against that same project's own
    file, and never the same sign. The canvas itself is y **up** (a two-marker
    test renders `y=700` at the page top, confirmed in the GUI).

    Since 010c's convention is "file space is canvas space", every coordinate a
    parser hands over is negated exactly here and nowhere else — callers work in
    canvas space and must not negate again.
    """
    return -float(stored or 0)


_page_y = page_y  # compatibility alias: the parser's own callers keep this name


def _page_box(
    box: tuple[float, float, float, float],
) -> tuple[float, float, float, float]:
    """A stored bbox -> canvas bbox: ``[x0, y0, x1, y1] -> [x0, -y1, x1, -y0]``.

    The y range swaps ends, so a caller that reads ``box[1]`` as "the low edge"
    keeps meaning it.
    """
    x0, y0, x1, y1 = box
    return (x0, -y1, x1, -y0)


def _iter_schematic_records(text: str, stats: ParseStats) -> list[Any]:
    """Records of the schematic-relevant documents, in stream order.

    Collects every record of a ``SCH_PAGE`` or ``SYMBOL`` document *including*
    its ``DOCHEAD``, so the downstream groupers can see document boundaries.
    ``DEVICE`` documents contribute only their ``META`` (the device title the
    generator uses as a library-search keyword); everything else (PCB,
    FOOTPRINT, ...) is skipped after counting.

    ``SCH`` and ``BOARD`` documents contribute only their ``META`` too, and for
    one reason: they carry the board chain (040b §WI-1), which is

        ``SCH_PAGE.META.schematic`` → ``SCH.META.board`` → ``BOARD.META.title``

    — measured 2026-09-26 to hit on every real fixture (1 to 3 boards each) and
    to dangle exactly once, on the injected orphan page. Nothing else about those
    documents is read: their rules and their empty bodies are not part numbers.

    The stream is read through the **consistency view**
    (:func:`boardwise.parsers.epru_stream.resolve_records`) *before* the doc-type
    filter below: one element id that arrived more than once competes only inside
    its own document, so the cut has to happen per ``DOCHEAD`` first. Applying it
    before the filter is what keeps ``SCH_PAGE`` (which
    ``epru_stream.split_documents`` does not retain) on the same view the PCB and
    library readers get, and what keeps a resolved winner's first-slot position —
    which is the adjacency ``_split_page`` depends on. The filter itself is
    unchanged: every record of a ``SCH_PAGE``/``SYMBOL``/``DEVICE`` document, only
    the ``META`` of a ``SCH``/``BOARD`` document.
    """
    out: list[Any] = []
    keep = False
    meta_only = False
    for record in resolve_records(iter_epru_records(text, stats), stats):
        if record.type == "DOCHEAD":
            # A head with no readable body is not a head this reader can use:
            # ``iter_epru_records`` hands an empty or non-object body on as
            # ``None`` and promises it never raises for it, so the record is
            # skipped — the same reading ``epru_stream.split_documents`` makes
            # of the same field (101 #5).
            doc_type = (record.body or {}).get("docType")
            keep = doc_type in ("SCH_PAGE", "SYMBOL", "DEVICE")
            meta_only = doc_type in ("SCH", "BOARD")
            if keep or meta_only:
                out.append(record)
            continue
        if keep:
            out.append(record)
        elif meta_only and record.type == "META":
            out.append(record)
    return out


def _collect_device_titles(records: list[Any]) -> dict[str, str]:
    """DEVICE doc uuid -> device title, from each document's ``META``."""
    return {
        uuid: meta["title"]
        for uuid, meta in _collect_device_meta(records).items()
        if meta.get("title")
    }


#: The title a board gets when the container declares none: a project with no
#: ``BOARD`` document (every library-only or single-sheet export), and the folder
#: format's synthetic sample. One implicit board is what such a project is — not
#: a board we invented a name for.
IMPLICIT_BOARD_TITLE = "Board1"

#: The title of the group holding pages whose ``schematic`` reference dangles in
#: a project that has **more than one** board (040b §WI-0.2). ASCII and stable,
#: because it lands in a report and in a finding's ``board``: the report's own
#: prose says, in the reader's language, that these pages are in no board
#: document.
UNATTACHED_BOARD_TITLE = "unattached"


def board_partition(
    records: list[Any], *, project_meta: dict[str, Any] | None = None
) -> list[BoardRef]:
    """Group a project's ``SCH_PAGE`` documents into boards (040b §WI-1).

    The container states the chain itself, so this reads it rather than
    inferring one (039d had to match designator sets to guess the page↔board
    map — that guess is what this function replaces):

    * ``.epro2``: ``SCH_PAGE.META.schematic`` → ``SCH.META.board`` →
      ``BOARD.META.title``. Measured 2026-09-26 on six real fixtures: 100% hit
      (毕设 3 boards / 3 schematics / 4 pages, 高速电机控制器 2/2/3, the other
      four single-board), and the one dangling reference is the injected
      ``duplicate-designator`` orphan page.
    * eprj3 folder: the same chain lives in the index JSON —
      ``profile.sheets[page_uuid].schematic_uuid`` →
      ``profile.schematics[uuid].board`` → ``profile.boards[uuid].title`` (the
      official example's ``P1.esch2`` really does carry the sheet uuid in its
      ``SCH_PAGE`` DOCHEAD: ``ea6d0c40a1576515``). The 038 synthetic sample
      declares neither ``boards`` nor ``sheets``, so it lands on the implicit
      board — which is why the folder path must tolerate both.

    Boards come back in container order (``zIndex``, then uuid), each with its
    pages in stream order. A board with no page is kept: "this board has no
    schematic in the export" is a reading, and silently dropping it would make a
    three-board project look like a two-board one.

    Pages whose reference dangles are folded into the single board when there is
    exactly one, and otherwise land in :data:`UNATTACHED_BOARD_TITLE` — the
    report has to be able to say "this page is in no board document" instead of
    picking one (§WI-0.2).
    """
    page_uuids = [
        str((record.body or {}).get("uuid") or "")
        for record in records
        if record.type == "DOCHEAD" and (record.body or {}).get("docType") == "SCH_PAGE"
    ]
    if str((project_meta or {}).get("format") or "") == "eprj3":
        boards, page_to_schematic = _board_chain_from_index(project_meta or {})
    else:
        boards, page_to_schematic = _board_chain_from_records(records)

    board_of_page: dict[str, str] = {}
    orphan_pages: list[str] = []
    for page_uuid in page_uuids:
        schematic = page_to_schematic.get(page_uuid)
        board_uuid = boards.get("schematic_board", {}).get(schematic or "")
        if board_uuid in boards["order"]:
            board_of_page[page_uuid] = board_uuid
        else:
            orphan_pages.append(page_uuid)

    if not boards["order"]:
        # No BOARD document at all (or a folder index without profile.boards):
        # one implicit board holds the project.
        return [
            BoardRef(uuid="", title=IMPLICIT_BOARD_TITLE, page_uuids=tuple(page_uuids))
        ]

    if orphan_pages and len(boards["order"]) == 1:
        for page_uuid in orphan_pages:
            board_of_page[page_uuid] = boards["order"][0]
        orphan_pages = []

    refs: list[BoardRef] = []
    for board_uuid in boards["order"]:
        pages = tuple(
            page_uuid for page_uuid in page_uuids if board_of_page.get(page_uuid) == board_uuid
        )
        refs.append(
            BoardRef(
                uuid=board_uuid,
                title=boards["titles"].get(board_uuid) or board_uuid,
                page_uuids=pages,
            )
        )
    if orphan_pages:
        refs.append(
            BoardRef(
                uuid="",
                title=UNATTACHED_BOARD_TITLE,
                page_uuids=tuple(orphan_pages),
            )
        )
    return refs


def _board_chain_from_records(
    records: list[Any],
) -> tuple[dict[str, Any], dict[str, str | None]]:
    """The board chain as the ``.epro2`` record stream states it.

    Returns ``(boards, page_to_schematic)`` where ``boards`` is
    ``{"order": [...], "titles": {...}, "schematic_board": {...}}``.
    """
    order: list[str] = []
    titles: dict[str, str] = {}
    z_index: dict[str, Any] = {}
    schematic_board: dict[str, str] = {}
    page_to_schematic: dict[str, str | None] = {}
    doc_type = uuid = ""
    for record in records:
        if record.type == "DOCHEAD":
            head = record.body or {}
            doc_type = str(head.get("docType") or "")
            uuid = str(head.get("uuid") or "")
            continue
        if record.type != "META":
            continue
        body = record.body
        if body is None:
            continue  # an empty body states no fact: nothing to read (101 #5)
        if doc_type == "BOARD":
            order.append(uuid)
            titles[uuid] = str(body.get("title") or "")
            z_index[uuid] = body.get("zIndex")
        elif doc_type == "SCH":
            schematic_board[uuid] = str(body.get("board") or "")
        elif doc_type == "SCH_PAGE":
            page_to_schematic[uuid] = body.get("schematic")
    # zIndex is the container's own board order; uuid breaks ties so two runs of
    # the same file never disagree.
    order.sort(key=lambda board_uuid: (
        z_index.get(board_uuid) if isinstance(z_index.get(board_uuid), (int, float)) else 10**6,
        board_uuid,
    ))
    return (
        {"order": order, "titles": titles, "schematic_board": schematic_board},
        page_to_schematic,
    )


def _board_chain_from_index(
    project_meta: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, str | None]]:
    """The same chain, as the folder format's index JSON states it (WI-0)."""
    profile = project_meta.get("profile")
    profile = profile if isinstance(profile, dict) else {}
    boards_raw = profile.get("boards") or {}
    schematics_raw = profile.get("schematics") or {}
    sheets_raw = profile.get("sheets") or {}
    order: list[str] = []
    titles: dict[str, str] = {}
    z_index: dict[str, Any] = {}
    if isinstance(boards_raw, dict):
        for board_uuid, board in boards_raw.items():
            order.append(str(board_uuid))
            if isinstance(board, dict):
                titles[str(board_uuid)] = str(board.get("title") or "")
                z_index[str(board_uuid)] = board.get("zIndex")
    schematic_board: dict[str, str] = {}
    if isinstance(schematics_raw, dict):
        for schematic_uuid, schematic in schematics_raw.items():
            if isinstance(schematic, dict):
                schematic_board[str(schematic_uuid)] = str(schematic.get("board") or "")
    page_to_schematic: dict[str, str | None] = {}
    if isinstance(sheets_raw, dict):
        for sheet_uuid, sheet in sheets_raw.items():
            if isinstance(sheet, dict):
                page_to_schematic[str(sheet_uuid)] = sheet.get("schematic_uuid")
    order.sort(key=lambda board_uuid: (
        z_index.get(board_uuid) if isinstance(z_index.get(board_uuid), (int, float)) else 10**6,
        board_uuid,
    ))
    return (
        {"order": order, "titles": titles, "schematic_board": schematic_board},
        page_to_schematic,
    )


#: The DEVICE ``META.attributes`` keys the resolver needs, mapped to the
#: :class:`Component` field each one fills. Order matters: the first non-empty
#: value wins, and the fields are read in this order below.
DEVICE_ATTR_FIELDS: tuple[tuple[str, str], ...] = (
    ("Supplier Part", "lcsc_part"),
    ("Manufacturer Part", "mpn"),
    ("Manufacturer", "manufacturer"),
    ("Datasheet", "datasheet"),
    ("Supplier Footprint", "footprint"),
    ("Name", "name_template"),
)

#: Where the DEVICE's strings that declare *what the part is* travel in a
#: ``device_meta`` entry (190f). A nested key rather than a flat one because
#: these are **props keys**, not :class:`Component` fields, and the reader that
#: wants them is :func:`boardwise.core.partkind.classify_part`, which reads
#: ``props[METADATA_TYPE_KEYS]`` — the same spelling the PCB-side view uses, so
#: a rule cannot see one vocabulary on one view and another on the other.
DECLARED_TYPE_KEY = "declared_type"

#: Where the **library** DEVICE's own 「投不投板」 flag travels in a
#: ``device_meta`` entry (702B2). A separate key from the props key because this
#: is the *library* half: the placement repeats it only sometimes — measured
#: archives carry ``Convert to PCB`` in the DEVICE ``META.attributes`` while the
#: page's own ATTR list omits it — so a reader that only looks at the instance
#: sees "no declaration" where the library declared one. The props key stays the
#: editor's spelling (``"Convert to PCB"``), because that is what a rule looks up.
LIBRARY_CONVERT_KEY = "convert_to_pcb"

#: Where the **library** DEVICE's own 「加入 BOM」 flag travels in a
#: ``device_meta`` entry (1223), mirroring :data:`LIBRARY_CONVERT_KEY`. The
#: props key stays the editor's spelling (``"Add into BOM"``). Like the PCB
#: flag this is only a model fact exposed for later review rules; this batch
#: changes no rule output. Absent stays absent — there is no default.
LIBRARY_BOM_KEY = "add_into_bom"


def _collect_device_meta(
    records: list[Any], parse_stats: ParseStats | None = None, *, product_only: bool = False,
) -> dict[str, dict[str, Any]]:
    """DEVICE doc uuid -> the library metadata that only the DEVICE has.

    Why this join exists (measured 2026-09-14, the 006b "library swap" root
    cause): a placed COMPONENT's own trailing ATTRs are a *partial copy* of
    the library device. When the schematic was saved with a stale local value
    or an empty field, the instance does **not** carry the truth — the DEVICE
    document does. U3 on the golden board is the worked example: its instance
    ATTRs say ``Value=1kΩ`` and ``Supplier Part=''`` while its DEVICE META
    says ``title=FRC0805J471 TS`` / ``Supplier Footprint=0805``. Resolving
    the placement from the instance alone therefore searched for a 1kΩ part
    of unspecified size and landed on a different library item — which is
    exactly the "库件替换" that put 0603 parts where the golden had 0402.

    The META is per-DEVICE, not per-instance, so two placements of the same
    device share one entry; the join key is the instance's ``Device`` attr
    (a DEVICE document uuid, confirmed 28/28 on the golden board in 005).

    ``is_part`` is 042 §WI-2's addition: ``"yes"`` when the library device
    declares a ``Designator`` template, ``"no"`` for a power symbol, a net flag
    or the page frame. It is the only fact in the record stream that says "this
    placement is supposed to have a name", which is what lets a parse say how
    many placements it could **not** name instead of silently dropping them
    (see :class:`boardwise.core.geometry.ParseStats`).

    **190f: the 立创 type fields travel too** (:data:`DECLARED_TYPE_KEY`). They
    are in the same ``META.attributes`` dict as everything above — 108 of them in
    实板A's own archive — and until 190f no reader of the **schematic** view took
    them, which is why the review's datasheet gate still asked about a
    ``U``-designated 330 kΩ chip resistor: the声明 was in the file, one record
    away, and the reading could not see it. Only
    :data:`boardwise.core.partkind.METADATA_TYPE_KEYS`' three keys are carried,
    not the whole ``attributes`` dict: the props a rule reads stay countable, and
    which keys a judgement may use is a decision made in one place.

    ``parse_stats`` (optional, so a titles-only caller can stay as it was) is
    where the merge's one blind spot now leaves a trace: V4 copies a used part's
    ``DEVICE`` into every page that places it, so one uuid can arrive several
    times. Reading stays **first-wins**, and
    ``parse_stats.conflicting_library_documents`` counts the later copies whose
    *model-visible* meta differs from the first (title, the
    :data:`DEVICE_ATTR_FIELDS` values, the library ``Symbol``, the declared type
    keys, ``is_part``, and since 702B2 the library's own ``Convert to PCB`` flag
    — it is compared because it is model-visible now: it decides whether a PCB
    rule exempts the part — and since 1223 the library's own ``Add into BOM``
    flag, exposed as a model fact for later review rules). ``editVersion``,
    ``zIndex``/record order and raw text
    are deliberately outside the comparison — they differ without changing a
    reading, so counting them would be a false alarm.

    A ``DEVICE`` document that carries more than one ``META`` is read the way it
    always was — the document's first ``META`` is its meta and the rest are
    ignored — and that rule is not generalised into a document normaliser here.
    """
    out: dict[str, dict[str, Any]] = {}
    uuid = ""
    conflicting_flags = set()
    # Whether the *current* DEVICE document's first META has already been read:
    # per document, not per uuid, so a second META inside one document is the
    # same "already read" case it always was.
    read_meta = False
    for record in records:
        if record.type == "DOCHEAD":
            head = record.body or {}
            uuid = str(head.get("uuid") or "") if head.get("docType") == "DEVICE" else ""
            read_meta = False
            continue
        if not uuid or record.type != "META" or read_meta:
            continue
        read_meta = True
        body = record.body or {}
        attributes = body.get("attributes") or {}
        meta: dict[str, Any] = {"title": str(body.get("title") or "").strip()}
        if isinstance(attributes, dict):
            for key, field in DEVICE_ATTR_FIELDS:
                value = attributes.get(key)
                if value is None:
                    continue
                text = str(value).strip()
                # `"null"` is the editor's literal for "unset" (006 finding);
                # treat it as absent so a stale string cannot outrank a real value.
                if text and text != "null":
                    meta[field] = text
            # The DEVICE's own Symbol uuid is the library symbol *as saved in
            # the library*, which can differ from the instance's stale copy.
            symbol = str(attributes.get("Symbol") or "").strip()
            if symbol and symbol != "null":
                meta["symbol"] = symbol
            # 190f: the 立创 type fields, under their own names — the props keys
            # `classify_part` reads (`METADATA_TYPE_KEYS`, imported below at the
            # use site so `parsers -> core` stays the only arrow).
            declared = {
                key: str(attributes.get(key) or "").strip()
                for key in METADATA_TYPE_KEYS
                if str(attributes.get(key) or "").strip() not in ("", "null")
            }
            if declared:
                meta[DECLARED_TYPE_KEY] = declared
            # Whether the *library* device is a part or a symbol (042 §WI-2):
            # a real part's META declares the designator it will be assigned
            # (``"R?"``/``"U?"``) and its ``Convert to PCB``/``Add into BOM``
            # flags, while a power symbol, a net flag and the page frame carry
            # only Symbol/Name/Description. Measured on all eight fixtures
            # (2026-09-26): every instance that ends up with no designator is
            # either the frame or a device with ``is_part == "no"``, and
            # ``llc_board.epro2``'s ``DC+`` flag is the case that defeats the
            # alternative title convention (``Ground-GND``/``Power-5V``) —
            # its title has no hyphen and both its ``Global Net Name`` and
            # ``Name`` attributes are empty strings.
            meta["is_part"] = "yes" if str(attributes.get("Designator") or "").strip() else "no"
            # 702B2: the library's own 「投不投板」 flag, **verbatim** — one key,
            # never the attribute bag. The page's ATTR list is a partial copy of
            # the device (see this function's docstring), so a placement that
            # never repeated the flag is still a part the library declared, and
            # `_fill_board_model` falls back to this when the instance is silent.
            # Absent stays absent: no default, so a library that never declared
            # it cannot make a part look exempt.
            library_convert = attributes.get("Convert to PCB")
            if library_convert is not None:
                meta[LIBRARY_CONVERT_KEY] = str(library_convert)
            # 1223: the library's own 「加入 BOM」 flag, **verbatim**, same shape
            # as ``Convert to PCB`` above. This is a model fact exposed for
            # later review rules; this batch changes no rule output. Absent
            # stays absent so a library that never declared it writes no key.
            library_bom = attributes.get("Add into BOM")
            if library_bom is not None:
                meta[LIBRARY_BOM_KEY] = str(library_bom)
            if product_only and (flags := output_exclusions(attributes)):
                meta["output_exclusions"] = flags
        first = out.get(uuid)
        if product_only and first is not None and first.get("output_exclusions") != meta.get("output_exclusions"):
            conflicting_flags.add(uuid)
        if first is None:
            out[uuid] = meta
        elif first != meta and parse_stats is not None:
            # Same uuid, a different library device: first wins, the later copy
            # is counted (see the docstring — only the model-visible projection
            # is compared, so a re-save that changed nothing readable is 0).
            parse_stats.conflicting_library_documents += 1
    for key in conflicting_flags:
        out[key].pop("output_exclusions", None)
    return out


#: The shape of a **raw library id** where a footprint name belongs: 16 or 32
#: hex digits, or two such segments joined by ``_`` (a screw footprint id
#: measured on a real board). Same shape the review rule recognises as
#: :data:`boardwise.rules.pcb.footprint.LIBRARY_ID_RE`; the two are kept apart
#: because ``parsers`` may only import ``core`` (``tests/test_layer_rules.py``),
#: and a test pins that they agree on a shared corpus.
FOOTPRINT_ID_RE = re.compile(
    r"^(?:[0-9a-fA-F]{16}|[0-9a-fA-F]{32})(?:_(?:[0-9a-fA-F]{16}|[0-9a-fA-F]{32}))*$"
)


def _collect_footprint_titles(
    text: str, stats: ParseStats | None = None
) -> dict[str, str]:
    """FOOTPRINT document uuid -> its ``META.title`` (the footprint name).

    This is the archive's own ``id -> 封装名`` table, and it is what makes the
    library-id fallback below possible at all: the schematic's ``Footprint``
    attribute stores the **library footprint uuid**, and the same ``.epro2``
    carries the FOOTPRINT document that uuid names — with the footprint's name
    in its META title. Measured 2026-10-13 across ``tests/fixtures``: all 16
    placements whose schematic field holds an id resolve this way — 14 of them to
    the very document the PCB side names, and 2 (``级联多电平-主拓扑``'s
    ``U1``/``U2``) to a *different* document that carries the same title. So the
    lookup is a real one: it is not the PCB side echoed back.

    Walks :func:`iter_epru_records` directly rather than the page-filtered
    :func:`_iter_schematic_records`, which drops FOOTPRINT documents by design.
    The stream is read through the consistency view
    (:func:`boardwise.parsers.epru_stream.resolve_records`), so a FOOTPRINT title
    is the version the format's rule picked, not whichever copy came last.

    ``stats`` is optional and belongs to the **independent** caller, which has
    no other pass over this stream. :func:`build_project_model` deliberately
    leaves it out: its own :func:`_iter_schematic_records` already resolved the
    whole stream (every document type, FOOTPRINT included) against that counter,
    so forwarding the same object here would report each duplicate group twice —
    once per view pass. The diagnostics are complete either way; the raw framing
    counters stay with the first pass (the stream is decoded here without one).
    """
    titles: dict[str, str] = {}
    uuid = ""
    for record in resolve_records(iter_epru_records(text), stats):
        if record.type == "DOCHEAD":
            head = record.body or {}
            uuid = (
                str(head.get("uuid") or "")
                if head.get("docType") == "FOOTPRINT" else ""
            )
            continue
        if not uuid or record.type != "META":
            continue
        if uuid in titles:
            continue
        titles[uuid] = str((record.body or {}).get("title") or "").strip()
    return titles


def _resolve_declared_footprint(
    value: str, titles: dict[str, str]
) -> tuple[str, str]:
    """``(footprint name, raw library id)`` for a declared footprint field.

    When the field holds a library id **and** this archive carries the FOOTPRINT
    document that id names, the document's title is returned as the name and the
    id as the second element (the caller keeps it: the raw value must survive,
    because "the editor wrote an id" and "the editor wrote a name" are two
    different statements about the file).

    Everything else — a real name, an empty field, an id with no matching
    document in this archive — comes back unchanged with ``""`` as the id, so a
    caller cannot mistake "not resolvable" for "resolved".
    """
    text = str(value or "").strip()
    if not text or not FOOTPRINT_ID_RE.match(text):
        return text, ""
    title = titles.get(text, "")
    if title:
        return title, text
    return text, ""


def _looks_like_a_nameless_part(
    inst: Any, device_meta: dict[str, dict[str, str]]
) -> bool:
    """Was this placement supposed to have a designator and did not get one?

    Called only for instances that arrive at the parts pass with no usable
    designator, and answers whether that is *expected*. ``False`` covers the
    three kinds of placement that legitimately have none:

    * the title-block frame (``zIndex`` absent) — a page, not a placement;
    * a power symbol or net flag — the library DEVICE declares no
      ``Designator`` template, and its ``Global Net Name``/``Name`` names the
      net it stands for;
    * the same when the DEVICE document is not in the file at all, judged by
      those two attributes instead.

    Everything else is a part the parse could not name, which is what
    042 §WI-2 counts. A missing DEVICE document counts as "unexplained" on
    purpose — "no library document" is not evidence of "not a part", and
    assuming it is would reproduce the silence being fixed. Measured
    2026-09-26 on all eight fixtures: 0 on the golden, llc, 药箱, 毕设 and
    synthetic eprj3 boards; 5 on ``robot_live.epro2`` and 67 on the 高速板
    **before** :func:`_split_page` filed the displaced attribute blocks — the
    parts the model was missing, to the count — and 0 on all eight after.
    """
    if inst.z_index is None:
        return False
    meta = device_meta.get((inst.attrs.get("Device") or "").strip())
    if meta is not None:
        return meta.get("is_part") == "yes"
    return not (
        (inst.attrs.get("Global Net Name") or "").strip()
        or (inst.attrs.get("Name") or "").strip()
    )


def _symbol_uuid_of(inst: Any, device_meta: dict[str, dict[str, str]]) -> str:
    """The instance's ``Symbol`` uuid, falling back to the DEVICE META (013).

    EasyEDA does not write the ``Symbol`` ATTR on early-placed basic parts
    (R/C/L/TP, old small-ticket instances): measured 2026-09-20 on the
    graduation board — 132 instances carry it, 25 do not, and those 25 are
    exactly the components that previously parsed out pin-less. Their DEVICE
    META ``attributes.Symbol`` is always present and points at a SYMBOL
    document with full PIN records, so the fallback resolves the library's
    own symbol. Instance-first on purpose: a *stale* instance copy (the 006b
    "library swap" lesson) is a placement-level fact that must not be
    overwritten by the library — the fallback only fires when the instance
    field is empty, which is "the editor never wrote it", not "the editor
    wrote an old one".
    """
    uuid = (inst.attrs.get("Symbol") or "").strip()
    if uuid:
        return uuid
    meta = device_meta.get((inst.attrs.get("Device") or "").strip(), {})
    return str(meta.get("symbol") or "").strip()


def resolve_component_identity(
    inst_attrs: dict[str, str], device_meta: dict[str, str]
) -> tuple[dict[str, str], list[str]]:
    """Merge one instance's attrs with its DEVICE META; report where each came from.

    **Instance wins where it has a value, META fills the gaps.** The instance
    is the *placement* (its Value may be a deliberate local override, which is
    legitimate), but an empty instance field must not shadow a populated
    library field — that gap is what made U3 unresolvable.

    Returns ``(fields, provenance)`` where ``fields`` uses the
    :class:`Component` field names and ``provenance`` lists
    ``"<field>=instance|device|<missing>"`` for every field, so the caller can
    report per-part fidelity instead of silently guessing.
    """
    fields: dict[str, str] = {}
    provenance: list[str] = []
    for attr_key, field in DEVICE_ATTR_FIELDS:
        raw = inst_attrs.get(attr_key)
        instance_value = str(raw).strip() if raw is not None else ""
        if instance_value and instance_value != "null":
            fields[field] = instance_value
            provenance.append(f"{field}=instance")
        elif device_meta.get(field):
            fields[field] = device_meta[field]
            provenance.append(f"{field}=device")
        else:
            fields[field] = ""
            provenance.append(f"{field}=missing")
    return fields, provenance


def _records_with_page(records: list[Any]) -> Iterable[tuple[str, Any]]:
    """A library DOCHEAD can interrupt a folder page without ending it.

    Emit every head (even an unreadable one) so it still ends pending runs;
    only a SCH_PAGE head changes the coordinate system and local id scope.
    """
    page = ""
    for record in records:
        if record.type == "DOCHEAD" and (record.body or {}).get("docType") == "SCH_PAGE":
            page = str(record.body.get("uuid") or "")
        yield page, record


def _wire_head_groups(records: list[Any]) -> set[str]:
    """Flat raw id inventory for fixture measurements, not for connectivity."""
    return {group for _page, group in _page_wire_groups(records)}


def _page_wire_groups(records: list[Any]) -> set[_PageKey]:
    """The line groups that are **wires**: the groups a ``WIRE`` record names.

    Measured 2026-09-26 (040 §WI-2) on all nine page-streams of the fixture set:
    a ``WIRE`` head carries the group id of its own ``LINE`` members in its ``id``
    (``WIRE id=3a042cc210e78826`` ⇢ ``LINE … lineGroup=3a042cc210e78826``), and
    **every** ``NET`` label's ``parentId`` is one of those groups — 0 exceptions,
    on the golden board (33 wire groups / 27 labels / 40 groups) and on the
    毕设 board (page ``40daf``: 60 / 58 / 163; page ``5f0f``: 226 / 204 / 445).
    The groups no head names are the graphics that come free with a placed
    symbol.

    The older form of this test — "the group of the next ``LINE`` record after a
    head" — reads the same file but **misses wires**: the golden board's
    ``C9.1 = GND`` wire (group ``53e74bed8853c849``) has two body-less ``LINE``
    placeholders between its head and its only real ``LINE``, so a scan that
    stops at the first ``LINE`` sees no group and drops that wire's connection
    (measured: 040 §WI-0, the regression that the 006b note did not catch). Both
    readings are kept, unioned: they agree on every measured stream, and the
    union stays correct if a future export writes a different id pair, which is
    exactly the failure mode 038 hit with PIN keys.

    Documents are **not** filtered here, deliberately: on all eight real
    fixtures every ``WIRE`` record sits inside its ``SCH_PAGE``, but the
    synthetic eprj3 page (``tests/fixtures/eprj3_synth``) stores the page's own
    elements after a ``SYMBOL`` section within the same glued stream, and a
    doc-type filter drops that page's only wire (measured: the 038 model test
    goes red). A head names a group only in the enclosing page's scope.
    """
    groups: set[_PageKey] = set()
    pending = False
    for page, record in _records_with_page(records):
        if record.type == "DOCHEAD":
            pending = False
            continue
        if record.type == "WIRE":
            if record.id:
                groups.add((page, str(record.id)))  # a head names its own group
            pending = True
            continue
        if record.type != "LINE":
            # Every other kind of element is transparent to the head→line
            # pairing.
            continue
        if not record.body:
            # A body-less LINE carries no group and does not end the head's run.
            continue
        if pending:
            pending = False
            group = str(record.body.get("lineGroup") or "")
            if group:
                groups.add((page, group))
    return groups


def _split_page(records: list[Any], parse_stats: ParseStats | None = None, *, product_only: bool = False) -> _PageSplit:
    """Group page records into component instances, loose ATTRs, wire segments.

    A ``COMPONENT`` record owns the ATTR records that immediately follow it —
    and, when they are not there, the ones that **name its record id**. The
    second half is 042 §WI-1, and it is not a refinement: EasyEDA Pro's
    incremental save inserts a changed ``COMPONENT`` back at its old ``ticket``
    position while its ATTRs are appended to the end of the document, so
    "ATTR follows COMPONENT" is a property of untouched parts only. Measured
    2026-09-26 on ``robot_live.epro2``: R4 / U8 / USB1 / SWD were read with no
    attributes at all (and with them C11, the 0603 capacitor whose own block
    was displaced, so the parse gave *its* designator to the component that had
    been drawn next to the block) — six parts mis-read on one page, silently,
    because a component with no Designator is simply not a part downstream.

    One ATTR is filed in this order:

    1. ``NET`` / ``NO_CONNECT`` — page-level, always loose: their ``parentId``
       is a wire group or a symbol pin, never a component.
    2. the **page frame** and ``Global Net Name`` — also page-level. The frame
       is the one ``COMPONENT`` with no ``zIndex`` (the same marker
       :func:`_fill_board_model` and :func:`collect_page_layout` use for "this
       is the page, not a placement"), and the attributes it names are the
       page's own metadata (``Width``/``Height``/``Page Size``/``@Page Name``).
       They stay in the loose list, which is where :func:`collect_page_layout`
       reads ``sheet_attrs`` from — attaching them would move a page's
       geometry onto an instance and change that reading for no gain (measured:
       it does, on the 高速板, whose two frames declare 1655x1170 and
       1170x825). ``Global Net Name`` keeps the rule it always had: loose
       unless the instance it follows claims it, because its ``parentId`` is a
       *library* template id (shared by every GND flag) or a container id.
    3. the record id its ``parentId`` names, when that id is a ``COMPONENT``
       drawn on the **same page** — the 042 half.
    4. the instance it follows, exactly as before.

    Step 4 is what leaves documents that do not parent ATTRs to components
    alone: the synthetic ``eprj3`` page (``tests/fixtures/eprj3_synth``)
    parents every ATTR to something else, and on the untouched parts of all
    eight real fixtures steps 3 and 4 agree — 042's regression tests assert that
    agreement on the fixture set rather than assuming it.

    ``parse_stats`` (task 042 §WI-1) counts the attributes that only step 3
    could place. It is optional so the four other callers keep their behaviour;
    :func:`build_project_model` is the one that passes it.

    Every instance and every loose attribute carries the ``SCH_PAGE`` it came
    from: a page is a coordinate system, and a multi-board project's pages are
    different boards, so nothing here may be pooled across them (040 §WI-1).
    The record-id index is page-checked for the same reason — a displaced
    block must not be moved onto another board by a parentId that matches its
    uuid there.
    """
    split = _PageSplit()
    split.wire_groups = _page_wire_groups(records)
    instances = split.instances
    loose = split.loose
    segments = split.segments

    # --- pass 1: every COMPONENT, so pass 2 can resolve a record id in either
    # direction. (The incremental save writes a displaced block *after* its
    # component as measured, but nothing in the format promises that, and a
    # lookup that only worked backwards would be a second silent drop.)
    for page, record in _records_with_page(records):
        body = record.body
        if record.type != "COMPONENT" or body is None:
            continue
        instance = _Instance(
            part_id=str(body.get("partId") or ""),
            x=float(body.get("x") or 0),
            y=_page_y(body.get("y")),
            rotation=float(body.get("rotation") or 0),
            is_mirror=bool(body.get("isMirror") or False),
            z_index=body.get("zIndex"),
            record_id=str(record.id or ""),
            page=page,
        )
        instances.append(instance)

    by_record_id: dict[_PageKey, _Instance] = {}
    for instance in instances:
        if instance.record_id:
            by_record_id.setdefault((instance.page, instance.record_id), instance)

    # --- pass 2: the walk itself, unchanged except for step 3 above.
    current: _Instance | None = None
    next_instance = 0

    def owned_by_instance(attr: dict[str, Any]) -> bool:
        parent = attr.get("parentId")
        key = attr.get("key")
        if key == "NET":
            return False  # belongs to a wire group
        if key == "NO_CONNECT":
            return False  # belongs to a symbol pin
        if key == "Global Net Name":
            # A power symbol's net name travels with its instance — but its
            # parentId is the *library* part template id (shared by every
            # GND flag), or the instance's container id, never the instance
            # part id alone. Claim it when either matches; anything else is a
            # standalone page flag handled by position.
            if current is None:
                return False
            return parent in (current.part_id, current.container_id)
        return True

    on_page = False
    for page, record in _records_with_page(records):
        body = record.body
        if record.type == 'DOCHEAD':
            on_page = (body or {}).get('docType') == 'SCH_PAGE'
        if record.type == "DOCHEAD" or body is None:
            current = None
            continue
        if record.type == "COMPONENT":
            current = instances[next_instance]  # pass 1 appended it in this order
            next_instance += 1
            continue
        if record.type == "ATTR":
            key = str(body.get("key"))
            named: _Instance | None = None
            if key not in ("NET", "NO_CONNECT", "Global Net Name"):
                candidate = by_record_id.get((page, str(body.get("parentId") or "")))
                if candidate is not None and candidate.z_index is not None:
                    named = candidate
            if named is not None:
                owner = named
            elif current is not None and owned_by_instance(body):
                owner = current
            else:
                if on_page and key in _SHEET_ATTR_KEYS:
                    split.sheet_fields.append((page, None, body))
                loose.append(_LooseAttr(page=page, body=body))
                continue
            if key in _SHEET_ATTR_KEYS:
                split.sheet_fields.append((page, owner, body))
            value = body.get("value")
            if product_only and key in owner.attrs and output_exclusions({key: value}):
                # Repeated contradictory ATTRs cannot prove an exclusion.
                if output_exclusions({key: owner.attrs[key]}) != output_exclusions({key: value}):
                    value = None
            owner.attrs[key] = "" if value is None else str(value)
            # The container id is the common parentId of the instance's own
            # ATTRs, and ``NO_CONNECT`` addresses a pin through it
            # (``"<container>-e<pin element id>"``). A rescued instance had no
            # attributes to take one from, so its first one must supply it.
            if not owner.container_id and body.get("parentId"):
                owner.container_id = str(body.get("parentId"))
            if parse_stats is not None and owner is not current:
                # Filed by the record id it names, not by its neighbour: this
                # is the only count that says "the document was edited, so
                # adjacency was not enough".
                parse_stats.attrs_attached_by_parent_id += 1
            continue
        if record.type == "ELE_PLACEHOLDER":
            # A placeholder is part of the element it precedes — it must NOT
            # end the current attribute run (measured: a power symbol's
            # Global Net Name attr comes after one).
            continue
        if record.type == "LINE":
            group = body.get("lineGroup")
            if group:
                start = (round(float(body.get("startX") or 0), COORD_PRECISION),
                         round(_page_y(body.get("startY")), COORD_PRECISION))
                end = (round(float(body.get("endX") or 0), COORD_PRECISION),
                       round(_page_y(body.get("endY")), COORD_PRECISION))
                segments.setdefault((page, str(group)), []).append((start, end))
            continue
        # Any other element ends the current attribute run.
        current = None
    return split


@dataclass(frozen=True)
class PlacedAttribute:
    """One ``ATTR`` that a page draws, with the component record it names.

    This is the *geometry* half of a component's attributes: ``_Instance.attrs``
    keeps only the string value, so ``Designator``/``Name`` text could be read
    but never located. The record here is one ATTR row as the file wrote it —
    every key, source order, duplicates and all — not a merged attribute bag.

    ``parent`` is the ``id`` of the ``COMPONENT`` record the row names, never
    the instance's container id: ``container_id`` belongs to ``NO_CONNECT``
    (``"<container>-e<pin>"``) and is a different identifier even when both
    rows sit next to the same placement. ``page`` is the ``SCH_PAGE`` uuid,
    because the same record id on two pages is two facts (040 §WI-1); a reader
    that dropped the page would merge two boards' text.

    ``value`` is the file's own scalar — ``""``, ``"  "`` and a missing value
    stay distinguishable here, since the raw record is what a fidelity check
    compares. ``x``/``y`` are the row's anchor in **canvas** coordinates (the
    stored y negated exactly once by :func:`page_y`, both rounded like every
    other coordinate); a malformed coordinate stays verbatim, exactly as
    :func:`_pin_text_record` keeps it, so a caller can name the bad row instead
    of being handed a silent zero. ``font_size``/``align``/``value_visible``
    are the row's ``fontSize``/``align``/``valueVisible``, each as stated — no
    consumer in this batch, kept so the projection does not have to be reopened
    for them.
    """

    page: str
    parent: str
    key: str
    value: Any
    x: Any
    y: Any
    rotation: Any
    font_size: Any = None
    align: Any = None
    value_visible: Any = None


def _placed_coordinate(stored: Any, *, negate: bool = False) -> Any:
    """One placed ATTR coordinate: rounded canvas value, or the raw scalar."""
    number = _normalized_pin_field(stored)
    if number is None:
        return stored
    return round(page_y(number) if negate else number, COORD_PRECISION)


def collect_placed_attributes(path: str | Path) -> list[PlacedAttribute]:
    """Every drawn component ``ATTR`` of a page, in stream order.

    *Placed* is strict and has exactly two halves: the row states an ``x``
    (``x is not None``, so a zero anchor is placed and a missing one is not),
    and its ``parentId`` names a ``COMPONENT`` **record id** drawn on the
    **same page**. Both halves matter. ``parentId`` is not ``partId`` and not
    the common container id the value attributes carry — those name a library
    template or a placement container, and using them here would sweep a
    neighbouring row onto the wrong part. The page half is what keeps a
    record id that repeats across pages from being filed to the first page.

    The grouping is :func:`_split_page`, the proven one: this reader asks it
    which ``(page, record id)`` pairs are placements and then walks the same
    records in stream order for the attributes, so it adds no second container
    or page parser. The ATTR stream is not taken from ``_Instance.attrs``
    either — that bag has already dropped the geometry this projection exists
    to keep.

    No key is filtered (a page frame's own text and a power flag's
    ``Global Net Name`` are placed attributes too), duplicates are **not**
    deduplicated by ``(parent, key)``: one ATTR row is one fact, and merging
    two rows would splice one row's value onto another's geometry.
    ``NET``/``NO_CONNECT``/pin rows never match, because their ``parentId`` is
    a wire group, a symbol pin or ``"<container>-e<pin>"``, not a component
    record id.
    """
    text, meta = load_epru_text(Path(path))
    stats = ParseStats(source=str(path), editor_version=meta.get("editorVersion"))
    records = _iter_schematic_records(text, stats)
    owners = {
        (instance.page, instance.record_id)
        for instance in _split_page(records).instances
        if instance.record_id
    }

    out: list[PlacedAttribute] = []
    page = ""
    for record in records:
        body = record.body
        if record.type == "DOCHEAD":
            if body is not None and body.get("docType") == "SCH_PAGE":
                page = str(body.get("uuid") or "")
            continue
        if record.type != "ATTR" or body is None:
            continue
        if body.get("x") is None:
            continue
        parent = str(body.get("parentId") or "")
        if (page, parent) not in owners:
            continue
        out.append(
            PlacedAttribute(
                page=page,
                parent=parent,
                key=str(body.get("key")),
                value=body.get("value"),
                x=_placed_coordinate(body.get("x")),
                y=_placed_coordinate(body.get("y"), negate=True),
                rotation=body.get("rotation"),
                font_size=body.get("fontSize"),
                align=body.get("align"),
                value_visible=body.get("valueVisible"),
            )
        )
    return out


#: The three ATTR keys that describe one pin. Everything else a SYMBOL document
#: carries (``Device``, ``Value``, ``Add into BOM``, the ``ELE_PLACEHOLDER``
#: twins) describes the symbol or an element, not a pin.
_PIN_ATTR_KEYS = ("Pin Number", "Pin Name", "Pin Type")


@dataclass
class _PinRun:
    """One ``PIN`` record of a SYMBOL document, with the attributes that name it.

    A run is kept as a mutable object rather than three local strings because
    its attributes can arrive **after** the next ``PIN`` has already opened
    (see :func:`_collect_symbols`): the run has to stay addressable until its
    document ends, so that a late attribute can still be filed to it.
    """

    point: Point
    ref: str
    number: str = ""
    name: str = ""
    type: str = ""
    #: The ``partId`` the ``PIN`` row names. A multi-unit device's SYMBOL holds
    #: every unit's pins, each row saying which part it belongs to (measured:
    #: ``TLV9062IDR.1`` / ``TLV9062IDR.2``); empty on a document that does not
    #: partition its pins.
    part_id: str = ""
    #: The row's own ``length`` / ``rotation`` as stated, or ``None`` when the
    #: row says nothing. Kept un-normalized: a malformed scalar must stay
    #: distinguishable from an absent field so the profile can report it.
    length: Any = None
    rotation: Any = None
    #: ``"name"``/``"number"`` -> the text ATTR that draws this pin's name or
    #: number, geometry included (708B). Filed by ``parentId`` with the same
    #: two-step rule as the string fields, first-wins per kind.
    pin_texts: dict[str, dict[str, Any]] = field(default_factory=dict)


def _pin_ref(record: Any, pin_key: str) -> str:
    """The key that ties a PIN to the attributes and NO_CONNECT parents naming it.

    V3 (``.epro2``) keys them by the *synthesised* ``e<zIndex>`` (measured: 12 of
    the golden fixture's PIN rows have an ``id`` that is NOT ``e<zIndex>``, and
    its NO_CONNECT parents carry ``-e<zIndex>``); eprj3 keys them by the PIN row's
    own ``id`` (038 §1, spec + example: ``PIN id:"e1"`` with ``ATTR
    parentId:"e1"``). Branching on the format is what the V3 regression demanded.
    """
    if pin_key == "pin_id" and record.id:
        return str(record.id)
    return f"e{record.body.get('zIndex')}"


def _fill_pin_attr(run: _PinRun, key: str, value: str) -> bool:
    """Write one pin attribute into ``run`` unless it already carries one.

    Returns whether it was written, which is what lets a caller fall through to
    its next candidate: a field is never overwritten (first writer wins), so a
    duplicate attribute can only land on a pin that has none."""
    if key == "Pin Number":
        if run.number:
            return False
        run.number = value
    elif key == "Pin Name":
        if run.name:
            return False
        run.name = value
    else:
        if run.type:
            return False
        run.type = value
    return True


#: The two pin ATTR keys that are *drawn* text, mapped to the kind name the
#: profile's ``pinTexts.pins`` speaks. ``Pin Type`` draws nothing and is not one.
_PIN_TEXT_KEYS = {"Pin Name": "name", "Pin Number": "number"}


def _pin_text_record(body: Mapping[str, Any]) -> dict[str, Any]:
    """One ``Pin Name``/``Pin Number`` ATTR as the record this parser keeps.

    ``value``/``rotation``/``fontSize``/``align``/``valueVisible`` are kept as
    the file wrote them — ``valueVisible`` in particular has to stay
    distinguishable from a missing flag, because "the row does not say" and "the
    row says hidden" are different facts the profile reports differently.

    ``x``/``y`` are the row's own anchor in **canvas** coordinates: the y goes
    through :func:`page_y` exactly once, with the pin tip, and both are rounded
    like every other coordinate this parser hands over. A malformed coordinate
    stays **verbatim** (not rounded, not zeroed) so the profile can name it
    instead of being handed a silent guess.
    """
    x = _normalized_pin_field(body.get("x"))
    y = _normalized_pin_field(body.get("y"))
    return {
        "value": str(body.get("value") or "").strip(),
        "x": body.get("x") if x is None else round(x, COORD_PRECISION),
        "y": body.get("y") if y is None else round(_page_y(y), COORD_PRECISION),
        "rotation": body.get("rotation"),
        "fontSize": body.get("fontSize"),
        "align": str(body.get("align") or ""),
        "valueVisible": body.get("valueVisible"),
    }


def _fill_pin_text(run: _PinRun, kind: str, body: Mapping[str, Any]) -> bool:
    """File one text ATTR record on ``run`` unless that kind is already filed.

    The same first-wins rule as :func:`_fill_pin_attr`, one level down: a pin
    draws at most one name and one number. A second copy is *not* merged into
    the first — merging would silently splice one document's text onto another's
    geometry, and :func:`_pin_text_conflicts` is where the disagreement is
    counted instead.
    """
    if kind in run.pin_texts:
        return False
    run.pin_texts[kind] = _pin_text_record(body)
    return True


def _symbol_definition(symbol: _SymbolDef) -> tuple[Any, ...]:
    """The definition projection two copies of one library symbol are compared by.

    Everything a reading of the part depends on — uuid, title, pin number →
    *point*, pin names, pin types — and deliberately **not** the pin's ``ez
    ref``. The ref is a handle inside one document: eprj3 keys a pin by the PIN
    row's own ``id`` and V3 by ``e<zIndex>``, both per-document numbering, so a
    copy that renumbers its elements while describing the same part (same
    points, same names, same types) is the same definition and must not read as
    a conflict.

    That is a claim about *definitions* only. ``NO_CONNECT`` resolution does use
    the refs of the document first-wins kept, and it is a separate relation —
    a pin whose renumbered copy would break that link is not what this count
    reports.

    ``PIN.length`` / ``PIN.rotation`` are **not** in this tuple: they are
    compared separately by :func:`_pin_field_conflicts`, because their
    disagreement is three-state (stated/stated, stated/silent, silent/silent)
    and a tuple equality cannot express "one copy said nothing, which is not a
    disagreement".
    """
    return (
        symbol.uuid,
        symbol.title,
        tuple(sorted((number, point) for number, (point, _ref) in symbol.pins.items())),
        tuple(sorted(symbol.pin_names.items())),
        tuple(sorted(symbol.pin_types.items())),
        # 552: which part each pin belongs to is part of the definition — two
        # copies that assign the same pins to different units are not the same
        # symbol, and first-wins would hide it.
        tuple(
            (part_id, tuple(sorted(unit.pins)),
             tuple(sorted(unit.pin_names.items())),
             tuple(sorted(unit.pin_types.items())))
            for part_id, unit in sorted(symbol.parts.items())
        ),
    )


def _normalized_pin_field(value: Any) -> float | None:
    """A PIN row's ``length``/``rotation`` as the number two copies are compared by.

    ``None`` means this copy states **no usable value** — the field is missing,
    non-numeric or non-finite. Comparing the numbers (not their spellings) is
    also what makes ``1`` and ``1.0`` the same measurement.
    """
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _pin_field_conflicts(first: _SymbolDef, second: _SymbolDef) -> bool:
    """Do two copies of one uuid state **different** ``length``/``rotation``?

    Three-state on purpose, and the asymmetry is the point: a definition
    difference is two *stated* values that differ. A partial copy that omits a
    field on one side is not a disagreement about the symbol — it is silence,
    and silence conflicts with nothing. So ``1`` vs ``1.0`` is agreement, one
    side missing is agreement, and only two usable values that diverge count.
    The merge itself stays first-wins (:func:`_commit_symbol`); this function
    only decides whether the dropped copy is counted.
    """
    for attribute in ("pin_lengths", "pin_rotations"):
        left = getattr(first, attribute)
        right = getattr(second, attribute)
        for number in set(left) & set(right):
            here = _normalized_pin_field(left[number])
            there = _normalized_pin_field(right[number])
            if here is not None and there is not None and here != there:
                return True
    return False


#: The text ATTR fields compared as **numbers** between two copies of one
#: symbol. ``align`` and ``valueVisible`` have their own stated-value rules, and
#: the text's own content is already covered by the definition tuple
#: (``pin_names`` / the pin map), so it is not repeated here.
_PIN_TEXT_NUMERIC_FIELDS = ("x", "y", "rotation", "fontSize")


def _pin_text_conflicts(first: _SymbolDef, second: _SymbolDef) -> bool:
    """Do two copies of one uuid draw a shared pin's name/number differently?

    The same three-state asymmetry as :func:`_pin_field_conflicts`, applied to
    the text ATTR: a disagreement is two **usable** values that differ. A copy
    that omits a coordinate (or writes something unreadable) is silence and
    conflicts with nothing; ``1`` vs ``1.0`` is the same measurement; ``align``
    only counts when both sides state one; ``valueVisible`` only when both sides
    state a boolean. What is compared is the shared ``(pin number, kind)`` set —
    a row only one copy carries says nothing about the other.

    The merge itself stays first-wins (:func:`_commit_symbol`): this function
    only decides whether the dropped copy is counted.
    """
    for number in set(first.pin_texts) & set(second.pin_texts):
        left = first.pin_texts[number]
        right = second.pin_texts[number]
        for kind in set(left) & set(right):
            here, there = left[kind], right[kind]
            for attribute in _PIN_TEXT_NUMERIC_FIELDS:
                a = _normalized_pin_field(here.get(attribute))
                b = _normalized_pin_field(there.get(attribute))
                if a is not None and b is not None and a != b:
                    return True
            align_here = str(here.get("align") or "")
            align_there = str(there.get("align") or "")
            if align_here and align_there and align_here != align_there:
                return True
            visible_here = here.get("valueVisible")
            visible_there = there.get("valueVisible")
            if (
                isinstance(visible_here, bool)
                and isinstance(visible_there, bool)
                and visible_here != visible_there
            ):
                return True
    return False


def _commit_symbol(
    records: list[Any], symbols: dict[str, _SymbolDef],
    parse_stats: ParseStats | None, pin_key: str,
) -> None:
    """Turn one buffered SYMBOL document into a :class:`_SymbolDef`.

    Two phases, and the order is the whole point: every ``PIN`` of the document
    is collected **first**, so that an attribute appearing anywhere in that
    document — before its pin as easily as after it — can be filed to the run it
    names by ``parentId``. Both spellings of a pin's id are indexed (the PIN
    row's own ``id`` and the format's ref), because a file may use either.

    Then the attributes are attributed in stream order:

    1. to the run its ``parentId`` names, when that run is still missing the
       key — this is 042's rule (``parentId``, not position) one level down,
       and it is what recovers a pin whose number was appended to the end of
       the document;
    2. otherwise to the **open run** (the last ``PIN`` seen) when it is missing
       the key — the pre-049 stream-adjacency rule, kept as the fallback for
       documents that parent their attributes to something this module does not
       index (the synthetic streams in the tests use ``<uuid>-e<n>``).

    A field is never overwritten, so nothing that adjacency already placed moves.

    ``parse_stats`` (task 020 §WI-1) counts the runs that end the document with
    no number: such a pin is not in the symbol's pin map, so the whole pin —
    name, position and every connection it makes — is dropped. Counting changes
    nothing about the returned symbol.

    A V4 export copies a used part's ``SYMBOL`` into every page that places it,
    so the same uuid reaches this merge once per page. The merge stays
    **first-wins**; ``parse_stats.conflicting_library_documents`` is only the
    trace of the case that used to be silent — a later document under the same
    uuid that is *not* the same symbol (a pin more, a moved pin, another name).
    The comparison is :func:`_symbol_definition`: the **definition** the model
    reads — uuid, title, pin number → point, pin names, pin types — and **not**
    the pin's ``(point, ez ref)`` ref, which is a document-local handle (see
    there). So two copies that differ only in ``editVersion``, in the order
    their records were written, or in the element numbering their document
    happens to use compare equal and count nothing. The first copy's refs stay
    in the model untouched; the ``NO_CONNECT`` parent chain is a separate
    relation resolved against them and is not judged by this count.
    """
    symbol = _SymbolDef(uuid="")
    runs: list[_PinRun] = []
    # Two indexes, never one: a pin's own record id and its format ref can
    # *collide across pins* — the eprj3 stream in the tests numbers its pins
    # ``id=e1,e2,…`` while the synthesised ref for the same rows is
    # ``e2,e3,…``, so merging them into one dict silently hands one pin's
    # attributes to its neighbour. Each lookup therefore picks its own side
    # first: an attribute's ``parentId`` is a record id when some pin answers to
    # it (measured on every fixture: all 82 of the golden board's and all 330 of
    # the DCDC board's Pin Number parents name the PIN row's own id), and the
    # open-run lookup uses the row's own id, which cannot be ambiguous.
    by_id: dict[str, _PinRun] = {}
    by_ref: dict[str, _PinRun] = {}
    for record in records:
        if record.type == "DOCHEAD":
            symbol.uuid = str((record.body or {}).get("uuid") or "")
            continue
        body = record.body
        if body is None:
            # An empty body is nothing to read (the framing contract): the record
            # is skipped, never turned into a key or a position (101 #5). The
            # drop is already counted as ``ParseStats.empty_body_records``.
            continue
        if record.type == "META":
            symbol.title = str(body.get("title") or "")
            continue
        if record.type != "PIN":
            continue
        run = _PinRun(
            point=(round(float(body.get("x") or 0), COORD_PRECISION),
                   round(_page_y(body.get("y")), COORD_PRECISION)),
            ref=_pin_ref(record, pin_key),
            part_id=str(body.get("partId") or "").strip(),
            length=body.get("length"),
            rotation=body.get("rotation"),
        )
        runs.append(run)
        if record.id:
            by_id.setdefault(str(record.id), run)
        by_ref.setdefault(run.ref, run)

    def run_named_by(ref: str) -> _PinRun | None:
        """The run an attribute's ``parentId`` names, by either spelling."""
        return by_id.get(ref) or by_ref.get(ref)

    open_run: _PinRun | None = None
    for record in records:
        if record.type == "DOCHEAD":
            open_run = None
            continue
        body = record.body
        if body is None:
            continue  # same skip as above: no key, no ``parentId`` to file by
        if record.type == "PIN":
            open_run = by_id.get(str(record.id or "")) or by_ref.get(
                _pin_ref(record, pin_key)
            )
            continue
        if record.type != "ATTR" or body.get("key") not in _PIN_ATTR_KEYS:
            continue
        value = str(body.get("value") or "").strip()
        if not value or value == "null":
            continue
        named = run_named_by(str(body.get("parentId") or ""))
        key = str(body.get("key"))
        for run in (named, open_run):
            if run is not None and _fill_pin_attr(run, key, value):
                break
        # 708B: the same row, one level down, keeps its drawn geometry too. The
        # two filings are independent (a string is filled by one rule, a text
        # record by the same rule on its own field), so neither can block the
        # other. An empty ``value`` never reaches here (skipped above), which is
        # what makes "no text, no record" — an ATTR with nothing to draw is not
        # a row anybody could measure.
        kind = _PIN_TEXT_KEYS.get(key)
        if kind is not None:
            for run in (named, open_run):
                if run is not None and _fill_pin_text(run, kind, body):
                    break

    parts_complete = True
    for run in runs:
        if not run.number:
            if parse_stats is not None:
                # The run ended with a position but no number: the pin is
                # dropped (there is no key to file it under). Counted, never
                # guessed at — a name-only pin has no identity to key on.
                parse_stats.pins_dropped_no_number += 1
            continue
        symbol.pins[run.number] = (run.point, run.ref)
        if run.length is not None:
            symbol.pin_lengths[run.number] = run.length
        if run.rotation is not None:
            symbol.pin_rotations[run.number] = run.rotation
        if run.name:
            symbol.pin_names[run.number] = run.name
        if run.type:
            symbol.pin_types[run.number] = run.type
        if run.pin_texts:
            symbol.pin_texts[run.number] = dict(run.pin_texts)
        if not run.part_id:
            parts_complete = False
            continue
        unit = symbol.parts.setdefault(run.part_id, _PinSet())
        unit.duplicate_numbers |= run.number in unit.pins
        unit.pins[run.number] = (run.point, run.ref)
        if run.length is not None:
            unit.pin_lengths[run.number] = run.length
        if run.rotation is not None:
            unit.pin_rotations[run.number] = run.rotation
        if run.pin_texts:
            unit.pin_texts[run.number] = dict(run.pin_texts)
        if run.name:
            unit.pin_names[run.number] = run.name
        if run.type:
            unit.pin_types[run.number] = run.type
    symbol.parts_complete = parts_complete and bool(symbol.parts)
    if symbol.uuid:
        first = symbols.get(symbol.uuid)
        if first is None:
            symbols[symbol.uuid] = symbol
        elif (_symbol_definition(first) != _symbol_definition(symbol)
              or _pin_field_conflicts(first, symbol)
              or _pin_text_conflicts(first, symbol)):
            # Same uuid, a different definition: the first document wins (V4
            # copies the library per page, and a page's copy is not a new
            # definition), but the drop is now counted instead of silent. The
            # pin refs are outside the comparison — see `_symbol_definition`.
            #
            # `PIN.length`/`PIN.rotation` are compared by their own three-state
            # rule (`_pin_field_conflicts`): one copy omitting a field is not a
            # definition conflict, two stated values that differ are.
            if parse_stats is not None:
                parse_stats.conflicting_library_documents += 1


def _collect_symbols(
    records: list[Any], parse_stats: ParseStats | None = None, *,
    pin_key: str = "zIndex",
) -> dict[str, _SymbolDef]:
    """Group SYMBOL documents into ``uuid -> pin number -> (point, ez key)``.

    A document is handed to :func:`_commit_symbol` as a whole, because a pin's
    attributes are filed by the ``parentId`` that names the pin and not by
    stream position: 3.2.186's incremental save appends a changed pin's
    ``Pin Number`` to the **end** of the symbol document (measured 2026-09-27 on
    the 级联多电平 module symbol, where the eight signal pins' numbers sit in one
    block after the last ``PIN``, each naming its own pin's record id — the same
    displacement 042 measured for components one level up). Position alone loses
    those numbers twice over: the absent pins are dropped, and the block is
    absorbed by whichever run happens to be open last. Measured on that fixture,
    the shape cost 14 pins (7 per module instance, two instances) and gave the
    survivor the wrong number; on the FPC board the same shape (attributes
    *before* their pins) shifted every number of the PS7516 symbol by one.

    Each pin run also carries ``Pin Name`` and ``Pin Type`` ATTRs, and they
    arrive in an arbitrary order relative to ``Pin Number`` (measured: the USB-C
    symbol emits Pin Name first, then Pin Number, then Pin Type), which is why
    each key is filled independently rather than by position in the run.
    """
    symbols: dict[str, _SymbolDef] = {}
    buffer: list[Any] = []  # the records of the open SYMBOL document
    buffering = False
    for record in records:
        if record.type == "DOCHEAD":
            if buffering:
                _commit_symbol(buffer, symbols, parse_stats, pin_key)
            buffering = (record.body or {}).get("docType") == "SYMBOL"
            buffer = [record] if buffering else []
            continue
        if buffering:
            buffer.append(record)
    if buffering:
        _commit_symbol(buffer, symbols, parse_stats, pin_key)
    return symbols


class _UnionFind:
    """Minimal union-find over hashable nodes."""

    def __init__(self) -> None:
        self._parent: dict[Any, Any] = {}

    def find(self, node: Any) -> Any:
        self._parent.setdefault(node, node)
        root = node
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[node] != root:  # path compression
            self._parent[node], node = root, self._parent[node]
        return root

    def union(self, a: Any, b: Any) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self._parent[rb] = ra

    def clusters(self) -> dict[Any, list[Any]]:
        groups: dict[Any, list[Any]] = {}
        for node in self._parent:
            groups.setdefault(self.find(node), []).append(node)
        return groups


def _stats_for(
    parse_stats: ParseStats | None, path: str | Path, meta: dict[str, Any]
) -> ParseStats:
    """One :class:`ParseStats` for this parse: the caller's, or a private one.

    A caller that wants to read what a parse dropped hands its own object in
    (task 020 §WI-1); the provenance fields are filled here because the source
    path and the editor version only exist *after* the file is decoded. A
    caller that does not care passes nothing and gets a throwaway — the
    counters then cost one integer increment per drop and are discarded, which
    is what every parse did before this existed.
    """
    if parse_stats is None:
        return ParseStats(source=str(path), editor_version=meta.get("editorVersion"))
    if not parse_stats.source:
        parse_stats.source = str(path)
    if not parse_stats.editor_version:
        parse_stats.editor_version = meta.get("editorVersion")
    return parse_stats


def _pin_key_for(meta: dict[str, Any]) -> str:
    """Which key ties a PIN to its attributes in *this* file's format.

    The container knows (``eprj3`` sets ``meta['format']``), and that is the whole
    reason this is a function rather than a constant: V3's `.epro2` files key pin
    attributes by the synthesised ``e<zIndex>`` (the golden fixture has 12 PIN rows
    whose own ``id`` differs from it, and every NO_CONNECT parent carries
    ``-e<zIndex>``), while eprj3 keys them by the PIN row's own ``id``. Switching
    the whole build to the eprj3 key broke V3 in the measurement this branch
    exists for, so the format decides and the V3 tests are the arbiter.
    """
    return "pin_id" if str(meta.get("format") or "") == "eprj3" else "zIndex"

def build_pin_offsets(
    path: str | Path, *, parse_stats: ParseStats | None = None
) -> dict[str, dict[str, Point]]:
    """Designator -> pin number -> *symbol-local* pin offset.

    The draw flow places every component unrotated and unmirrored, so a
    placed pin's page position is exactly ``placement + offset``. The
    offsets come from the golden file's own symbol definitions — the same
    library parts the connector places — which sidesteps the measured fact
    that ``sch_PrimitivePin.getAll()`` returns nothing for schematic pages
    (pins belong to symbols, not to the page primitive list).

    Coordinates are in the same units as the page (editor canvas units,
    1:1 with the file — measured). ``parse_stats`` counts the drops; see
    :func:`_stats_for`.
    """
    text, meta = load_epru_text(Path(path))
    stats = _stats_for(parse_stats, path, meta)
    records = _iter_schematic_records(text, stats)
    instances = _split_page(records).instances
    symbols = _collect_symbols(records, stats, pin_key=_pin_key_for(meta))
    device_meta = _collect_device_meta(records, stats)

    offsets: dict[str, dict[str, Point]] = {}
    for inst in instances:
        designator = (inst.attrs.get("Designator") or "").strip()
        if not designator or designator.endswith("?"):
            continue
        # 013: early-placed parts carry no Symbol ATTR — fall back to the
        # DEVICE META so their pins resolve like everyone else's.
        symbol_def = symbols.get(_symbol_uuid_of(inst, device_meta))
        if symbol_def is None:
            stats.components_without_symbol += 1  # task 020 §WI-1: counted, not hidden
            continue
        offsets[designator] = {
            number: point for number, (point, _ez) in symbol_def.pins.items()
        }
    return offsets


@dataclass(frozen=True)
class SymbolUnitPrimitive:
    """One drawn primitive of one SYMBOL unit, with its own provenance (P1b).

    `part_id` is the raw ``partId`` the record stated ("" when it stated none),
    `symbol`/`record_id` name the document and record it came from.  `points`
    are canvas coordinates (`_placed_coordinate` rules); `box` is the unit's
    own envelope in the same canvas space, or ``None`` when no exact envelope
    could be computed from the record (never replaced by a guessed box).
    """

    symbol: str
    record_id: str | None
    part_id: str
    kind: str
    points: tuple[tuple[Any, Any], ...]
    closed: Any = None
    radius: Any = None
    radii: tuple[Any, Any] | None = None
    rotation: Any = None
    box: tuple[float, float, float, float] | None = None


@dataclass
class SymbolUnit:
    """The pins and drawn body of ONE ``partId`` of a SYMBOL document (P1b).

    A unit is a projection, not a guess: pins come from ``_PinSet`` for this
    exact partId, primitives are the records whose own ``partId`` names it.
    `refusal` is non-empty when this unit cannot be projected (no primitive,
    an uncomputable envelope, an incomplete document partition, no pins).
    """

    part_id: str
    offsets: dict[str, Point] = field(default_factory=dict)
    pin_names: dict[str, str] = field(default_factory=dict)
    pin_types: dict[str, str] = field(default_factory=dict)
    pin_lengths: dict[str, Any] = field(default_factory=dict)
    pin_rotations: dict[str, Any] = field(default_factory=dict)
    pin_texts: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)
    body: tuple[float, float, float, float] | None = None
    primitives: tuple[SymbolUnitPrimitive, ...] = ()
    refusal: str = ""


@dataclass
class SymbolDetail:
    """Everything one ``SYMBOL`` document contributes, in one parse.

    A block template needs all of it at once — pin offsets to place the part's
    tips, pin *names* because that is the identity that survives a library
    revision, and the measured drawn extent to bound the part. Reading it
    through three separate helpers re-parsed the same file three times and
    let the three answers drift; this is the one shape they all come from.
    """

    uuid: str
    title: str = ""
    #: Pin number -> symbol-local offset (file coordinates).
    offsets: dict[str, Point] = field(default_factory=dict)
    pin_names: dict[str, str] = field(default_factory=dict)
    pin_types: dict[str, str] = field(default_factory=dict)
    #: Measured drawn extent (RECT/POLY/CIRCLE union), or ``None``.
    body: tuple[float, float, float, float] | None = None
    #: Pin number -> the raw ``length`` its ``PIN`` row stated, in the same key
    #: space as :attr:`offsets`. A pin whose row stated none has **no key** —
    #: an absent field is not filled with a guess. The scalar is kept verbatim
    #: (number, or the malformed value the file wrote) so
    #: :func:`boardwise.core.symbolprofile.from_parsed_symbol` can leave an
    #: unusable value empty **and** say so, instead of two different facts
    #: ("silent" and "unreadable") collapsing into one ``None``.
    pin_lengths: dict[str, Any] = field(default_factory=dict)
    #: Pin number -> the raw ``rotation`` its ``PIN`` row stated, same rules.
    #: The profile turns a stated 0/90/180/270 into the outward ``direction``.
    pin_rotations: dict[str, Any] = field(default_factory=dict)
    #: Pin number -> ``"name"``/``"number"`` -> the ``Pin Name``/``Pin Number``
    #: ATTR record, geometry included (708B): ``value``, canvas ``x``/``y``,
    #: ``rotation``, ``fontSize``, ``align`` and ``valueVisible``, each as
    #: stated. Same key space as :attr:`offsets`. This is the fidelity half of
    #: the batch: ``fontSize``/``rotation``/``align`` end **here** — the profile
    #: and the layout compiler do not claim to consume them.
    pin_texts: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)
    #: P1b: partId -> that unit's own pins, drawn body and primitives.  Built
    #: from the same records as the whole-symbol maps; absent when the SYMBOL
    #: has no complete pin partition (then no unit profile may be invented).
    units: dict[str, SymbolUnit] = field(default_factory=dict)
    #: Non-empty when drawn primitives cannot all be attributed to a declared
    #: partId; every unit projection of this symbol is then refused.
    units_refusal: str = ""


def collect_part_device_placements(path: str | Path) -> list[tuple[str, str, str]]:
    """``(designator, device uuid, page uuid)`` **per placement**, in page order (643A-4).

    The list-shaped sibling of :func:`collect_part_devices`, for the one reading
    that must not lose anything: a board can place two different devices under
    one designator, and a ``dict`` keyed by the designator keeps only the last
    of them. Measured on two real boards — the second device vanished, and could
    even be reported as a library part nobody placed.

    A repeat of the same ``(designator, device)`` is kept here as well: one
    record on the page is one placement, and deciding whether two of them are
    "the same fact" is the consumer's call, not this reader's.

    The page is part of the fact, not decoration: a page is a board (040 §WI-1),
    so the same designator on two pages is two boards each having its own ``R1``,
    which is not a duplicate at all. Only a repeat *inside* one page is the
    643A-4 case, and a reader that dropped the page could not tell the two apart.

    The grouping is still :func:`_split_page` — this is a second *reading* of
    the proven grouping, not a second implementation of it. ``?``-designators
    (unannotated parts) and attributes missing either half are skipped exactly
    as the dict reader skips them, so the two readers never disagree about
    which placements exist.
    """
    text, meta = load_epru_text(Path(path))
    stats = ParseStats(source=str(path), editor_version=meta.get("editorVersion"))
    records = _iter_schematic_records(text, stats)
    instances = _split_page(records).instances

    out: list[tuple[str, str, str]] = []
    for inst in instances:
        designator = (inst.attrs.get("Designator") or "").strip()
        device = (inst.attrs.get("Device") or "").strip()
        if not designator or designator.endswith("?") or not device:
            continue
        out.append((designator, device, inst.page))
    return out


def collect_part_devices(path: str | Path) -> dict[str, str]:
    """Designator -> the ``DEVICE`` document uuid the placement uses.

    The join the part harvest needs (008b): the schematic says *which device* is
    placed, and the DEVICE document's ``META`` then supplies the LCSC C-number,
    the MPN and the footprint. It goes through :func:`_split_page` rather than
    re-deriving "which ATTRs belong to this COMPONENT" — that rule has four
    clauses (an ATTR run ends at any other element, except ``ELE_PLACEHOLDER``
    and ``LINE``, and a body-less record ends it too) and a re-implementation
    that missed one of them silently attributed designators to the wrong device.

    A designator placed **twice** keeps its last placement here — this shape has
    one answer per designator by definition, and 008b's consumers were written
    against that. A caller that must see both placements reads
    :func:`collect_part_device_placements`; that is why the list exists rather
    than this function growing a second return shape.
    """
    out: dict[str, str] = {}
    for designator, device, _page in collect_part_device_placements(path):
        out[designator] = device
    return dict(sorted(out.items()))


def collect_library_documents(path: str | Path) -> dict[str, tuple[str, str]]:
    """Document uuid -> ``(title, source)`` for the library documents.

    Both halves matter: the **title** is the library vocabulary name
    (``R0402`` — the thing a consumer must use, per 006b), and ``source`` is
    ``"<libraryDocUuid>|<libraryUuid>"``, the pair the library answers to. Only
    ``DEVICE``, ``FOOTPRINT`` and ``SYMBOL`` documents have either.

    Read through the consistency view
    (:func:`boardwise.parsers.epru_stream.resolve_records`), so the ``META`` a
    library document answers with is the version the format's ticket/client rule
    picked rather than the last copy in the stream.
    """
    text, meta = load_epru_text(Path(path))
    stats = ParseStats(source=str(path), editor_version=meta.get("editorVersion"))
    out: dict[str, tuple[str, str]] = {}
    uuid = ""
    keep = False
    for record in resolve_records(iter_epru_records(text, stats), stats):
        if record.type == "DOCHEAD":
            body = record.body or {}
            doc_type = str(body.get("docType") or "")
            keep = doc_type in ("DEVICE", "FOOTPRINT", "SYMBOL")
            uuid = str(body.get("uuid") or "") if keep else ""
            continue
        if not keep or not uuid or record.type != "META":
            continue
        body = record.body or {}
        out[uuid] = (str(body.get("title") or ""), str(body.get("source") or ""))
        keep = False  # one META per document
    return out


# --------------------------------------------------------------------------
# 038Q17: native CBB block instances (read-only)
# --------------------------------------------------------------------------

#: The ``META.docType`` of a **block** symbol document — the SYMBOL document the
#: editor creates for a placed CBB. A number, and deliberately not the
#: ``DOCHEAD`` namespace: every symbol document's head says
#: ``docType: "SYMBOL"``, block or not, so only the ``META`` field separates
#: them (measured 2026-11-15 on the placed block: ``META.docType = 17`` against
#: ``2``/``18``/``19``/``20``/``22`` on every other symbol document of the same
#: container).
BLOCK_SYMBOL_DOC_TYPE = 17

#: ``identity_status`` of a :class:`BlockInstance`. All three anchors held.
BLOCK_VERIFIED = "verified"
#: All three anchors held, so this **is** a block — but its ``META.source`` did
#: not name a source symbol + CBB project, so where it came from is unknown.
BLOCK_SOURCE_UNRESOLVED = "source-unresolved"
#: The part id names a block symbol, and the ``Symbol`` anchor does not bind
#: the instance to it. Not a block, and not an ordinary part either.
BLOCK_UNRESOLVED = "unresolved"

#: The two ways anchor 2 can fail after anchor 1 matched.
BLOCK_SYMBOL_MISSING = "symbol-missing"
BLOCK_SYMBOL_MISMATCH = "symbol-mismatch"

#: The two ways ``META.source`` can fail to name a source symbol + CBB.
BLOCK_SOURCE_EMPTY = "source-empty"
BLOCK_SOURCE_MALFORMED = "source-malformed"


@dataclass(frozen=True)
class BlockPort:
    """One pin of a block's local symbol, in **symbol-local** coordinates.

    Read through the existing SYMBOL pin path (:func:`_collect_symbols`), so a
    port is a port by the same rules a component's pin is: a ``PIN`` record with
    a ``Pin Number`` somewhere in its document. ``point`` is the file's own
    symbol-local coordinate (already page-y-normalised), **not** the placed page
    position — the block's placement is on the row itself, and a caller that
    wants page geometry transforms by it.
    """

    number: str
    name: str
    pin_type: str
    point: Point


@dataclass(frozen=True)
class BlockInstance:
    """One placed native CBB block, exactly as the container states it.

    **Identity is three anchors, all required** (038Q17): the instance's
    ``partId`` names a ``PART`` record inside a SYMBOL document; the instance's
    ``ATTR Symbol`` is that very document's uuid; and that document's
    ``META.docType`` is :data:`BLOCK_SYMBOL_DOC_TYPE`. Anchor 1 alone matches
    ordinary parts too — an ordinary part's ``partId`` is ``<device>.1`` and its
    symbol document carries a ``PART`` record with exactly that id — so it is
    anchor 3 that separates a block from a part, and anchor 2 that binds *this*
    instance to the symbol rather than to a page-wide guess.

    **What is not identity** (measured on a real placed block, all of it empty
    there): ``Reuse Block`` is ``null`` on a genuine block, so its emptiness
    refutes nothing and its value proves nothing; an instance-level
    ``Designator``/``Name`` is a label a user may type into any placement; the
    ``partId`` shape alone cannot decide (the page frame and the power flags
    share one template id across several symbol documents). ``designator`` and
    ``reuse_block`` are on the row **as disclosure only** — no decision in this
    module reads them.

    ``ports`` is the local symbol's pin set, and an empty tuple is a real
    reading: the measured block has zero PIN records, so a caller must not read
    ``ports == ()`` as "the ports were not parsed".
    """

    #: The ``SCH_PAGE`` uuid the placement is drawn on (its own coordinate
    #: system, and in a multi-board project its own board).
    page_uuid: str
    #: The ``COMPONENT`` record id — the instance identity a page can have two of
    #: under one ``part_id``.
    primitive_id: str
    part_id: str
    #: The local SYMBOL document the three anchors resolved, or ``""`` when they
    #: did not.
    local_symbol: str
    #: The ``ATTR Symbol`` value **verbatim** (``""`` when the attribute is
    #: absent). Kept next to ``local_symbol`` so a mismatch is visible instead of
    #: being flattened into "no block".
    symbol_attr: str
    #: ``META.source`` first segment — the block's symbol in its source CBB.
    #: Opaque identity, kept exactly as stored (no shape or case is imposed).
    source_symbol: str
    #: ``META.source`` second segment — the source **CBB project** identity. Not
    #: a library identity: the same field on a library document pairs a document
    #: with a library, which is why only a block symbol's source is read here.
    #: Opaque and verbatim, like the first segment.
    source_cbb: str
    #: The local symbol document's ``META.title``.
    title: str
    x: float
    y: float
    rotation: float
    is_mirror: bool
    z_index: Any
    ports: tuple[BlockPort, ...]
    identity_status: str
    #: Empty for :data:`BLOCK_VERIFIED`; one of the ``BLOCK_*`` reason constants
    #: otherwise.
    identity_reason: str
    #: Instance-level label, disclosed only — never part of the identity.
    designator: str
    #: ``ATTR Reuse Block``, disclosed only — never part of the identity.
    reuse_block: str


@dataclass(frozen=True)
class _SymbolDocument:
    """The four facts about one SYMBOL document that block identity needs.

    Collected in one pass rather than by widening :class:`_SymbolDef`: that
    dataclass is compared copy-against-copy by :func:`_symbol_definition`, so a
    field added there would change what "the same library symbol" means.
    """

    uuid: str
    title: str = ""
    #: ``META.docType`` as written — kept untyped so a string ``"17"`` is not
    #: silently accepted as the block number.
    doc_type: Any = None
    #: ``META.source`` verbatim (``""`` when the document has none).
    source: str = ""
    #: ``PART`` record ids of this document, in stream order.
    part_ids: tuple[str, ...] = ()


def _symbol_document_view(document: _SymbolDocument) -> tuple[Any, ...]:
    """The model-visible projection two copies of one SYMBOL document compare by.

    Everything this reader's callers decide on: title, ``docType``, ``source`` and
    the ``PART`` ids it declares (sorted, because a re-save may reorder records
    without changing what the document says). Record order, ``editVersion`` and
    anything else outside this file's reading are deliberately left out — they
    differ between two copies that mean the same thing.
    """
    return (
        document.title,
        document.doc_type,
        document.source,
        tuple(sorted(document.part_ids)),
    )


def _collect_symbol_documents(
    records: list[Any], parse_stats: ParseStats | None = None
) -> dict[str, _SymbolDocument]:
    """SYMBOL document uuid -> :class:`_SymbolDocument`, **first copy wins**.

    ``records`` is the shape :func:`_iter_schematic_records` returns. A document
    is read as a whole (``PART`` ids anywhere inside it), because an
    incrementally saved symbol writes its records in an arbitrary order — the
    same reason :func:`_collect_symbols` buffers a document before committing it.

    First-wins is not a detail: a V4 export copies a used symbol into **every**
    page that places it, so the same uuid reaches this pass more than once. The
    block reading takes its ``META`` (``docType``, ``source``) and its ``PART``
    ids from here while it takes its ports from :func:`_collect_symbols`, so a
    last-wins merge would let a row mix one copy's document type and source with
    another copy's pins — a block read out of two different documents. Both
    passes therefore keep the first copy.

    ``parse_stats`` (optional, so the independent view pass can stay silent)
    counts the later copies whose :func:`_symbol_document_view` differs from the
    first: that is the "same uuid, a different document" case, and it lands on
    ``conflicting_library_documents`` — the same counter :func:`_collect_symbols`
    uses for pin-level differences, which keeps its own comparison and its own
    counting untouched. A copy that differs only in a way this reading cannot see
    counts nothing.
    """
    out: dict[str, _SymbolDocument] = {}
    uuid = ""
    title = ""
    doc_type: Any = None
    source = ""
    parts: list[str] = []
    read_meta = False

    def commit() -> None:
        if not uuid:
            return
        document = _SymbolDocument(
            uuid=uuid, title=title, doc_type=doc_type, source=source,
            part_ids=tuple(parts),
        )
        first = out.get(uuid)
        if first is None:
            out[uuid] = document
        elif first != document and parse_stats is not None:
            # Not a drop of a record but of a meaning: the first copy is what
            # the block view reads, and the later one now leaves a trace.
            if _symbol_document_view(first) != _symbol_document_view(document):
                parse_stats.conflicting_library_documents += 1

    for record in records:
        if record.type == "DOCHEAD":
            commit()
            body = record.body or {}
            uuid = (
                str(body.get("uuid") or "")
                if body.get("docType") == "SYMBOL" else ""
            )
            title, doc_type, source, parts = "", None, "", []
            read_meta = False
            continue
        if not uuid or record.body is None:
            continue
        if record.type == "PART":
            part_id = str(record.id or "")
            if part_id:
                parts.append(part_id)
        elif record.type == "META" and not read_meta:
            read_meta = True
            body = record.body
            title = str(body.get("title") or "")
            doc_type = body.get("docType")
            source = str(body.get("source") or "")
    commit()
    return out


def _block_part_index(
    documents: dict[str, _SymbolDocument],
) -> dict[str, tuple[str, ...]]:
    """``PART.id`` -> the SYMBOL documents that declare it, in document order.

    One id can live in several documents: the page frame and the power flags
    share a template id (``pid8a0e77bacb214e`` on the fixtures), so a lookup that
    kept only one document would hand the block question to an arbitrary symbol.
    """
    by_part: dict[str, list[str]] = {}
    for document in documents.values():
        for part_id in document.part_ids:
            by_part.setdefault(part_id, []).append(document.uuid)
    return {part_id: tuple(uuids) for part_id, uuids in by_part.items()}


def _is_block_document(document: _SymbolDocument | None) -> bool:
    """Is this the SYMBOL document of a block (anchor 3)?

    ``type(...) is int`` on purpose: the container writes ``17`` as a JSON
    number, while ``"17"`` (a string somewhere else in the format) is not the
    document type this rule is about.
    """
    return (
        document is not None
        and type(document.doc_type) is int
        and document.doc_type == BLOCK_SYMBOL_DOC_TYPE
    )


def _block_symbol_of(
    inst: _Instance,
    documents: dict[str, _SymbolDocument],
    by_part: dict[str, tuple[str, ...]],
) -> tuple[str, str]:
    """``(local symbol uuid, unresolved reason)`` for one placement.

    Three answers, and the caller must keep them apart:

    * ``("", "")`` — **not a block question at all**: the ``partId`` names no
      ``PART`` record, or the symbol it resolves to is a plain symbol document
      (docType 2/18/20/…). Ordinary parts, the page frame and the power flags
      land here, which is what keeps their readings untouched.
    * ``("<uuid>", "")`` — all three anchors held: this is a block.
    * ``("", "<reason>")`` — anchor 1 matched a block symbol document and anchor
      2 did not bind the instance to it (:data:`BLOCK_SYMBOL_MISSING` /
      :data:`BLOCK_SYMBOL_MISMATCH`). The block question is **open**: it is
      neither a block nor an ordinary part, and a caller may not file it as
      either.

    Why **any** block document among the hits opens the question: the contract is
    "the part id matched a block, so a missing or disagreeing ``Symbol`` may not
    be filed as an ordinary part". Shared template ids (the page frame's) are
    declared by several documents at once, so both shapes occur in one hit list —
    a block document *and* plain ones — and a placement carrying that id with no
    usable ``Symbol`` would otherwise fall back to "just a part" silently. A
    ``Symbol`` that does resolve still decides on its own: it names a block
    document -> a block, it names a plain one -> an ordinary placement, whatever
    else shares the id.
    """
    part_id = (inst.part_id or "").strip()
    hits = by_part.get(part_id) if part_id else None
    if not hits:
        return "", ""
    names_a_block = any(_is_block_document(documents[uuid]) for uuid in hits)
    symbol = inst.attrs.get("Symbol") or ""
    if symbol:
        if symbol not in hits:
            return ("", BLOCK_SYMBOL_MISMATCH) if names_a_block else ("", "")
        return (symbol, "") if _is_block_document(documents[symbol]) else ("", "")
    return ("", BLOCK_SYMBOL_MISSING) if names_a_block else ("", "")


def _split_block_source(source: str) -> tuple[str, str] | None:
    """``"<source symbol>|<source CBB project>"`` -> its two segments verbatim.

    The real placed block states its origin **only** here, two hops from the
    instance (``COMPONENT`` → ``ATTR Symbol`` → that symbol's ``META.source``),
    and exactly two segments: measured 2026-11-15 as
    ``"c657f757a2cf294b|e1534426e8710eee54c05f40826edc26bfeecd…"`` — the source
    CBB's symbol id and the CBB project id. The second segment is **not** a
    library uuid.

    The two segments are treated as **opaque identities**: the container writes
    bare hex ids today, but nothing in the format promises that, so no shape is
    imposed here. A segment comes back exactly as stored (case included), and
    "usable" means only: exactly two segments, both non-empty, neither with
    leading or trailing whitespace. Empty, blank, padded or differently split
    values come back ``None`` — the caller reports them as source-unresolved
    instead of trimming or reassembling the pieces it happens to recognise.
    """
    segments = str(source or "").split("|")
    if len(segments) != 2:
        return None
    symbol, cbb = segments
    if not symbol or not cbb:
        return None
    if symbol != symbol.strip() or cbb != cbb.strip():
        return None
    return symbol, cbb


@dataclass(frozen=True)
class _BlockCatalogue:
    """One container's SYMBOL documents, indexed the way block identity asks.

    Built once per parse: :func:`collect_block_instances` reads it for the rows it
    returns, and :func:`_fill_board_model` consults it so a placed block is not
    filed as a part that lost its designator. Both ask the **same** function
    (:func:`_block_symbol_of`), so the two views cannot disagree about what a
    block is.
    """

    documents: dict[str, _SymbolDocument] = field(default_factory=dict)
    by_part: dict[str, tuple[str, ...]] = field(default_factory=dict)

    @classmethod
    def from_records(
        cls, records: list[Any], parse_stats: ParseStats | None = None
    ) -> "_BlockCatalogue":
        """Build the index; ``parse_stats`` counts same-uuid copies that differ.

        ``collect_block_instances`` is an **independent view pass** and leaves it
        out (its reading of the stream is not the parse's), while
        :func:`build_project_model` passes its own counters so a diverging copy
        is reported once, by the pass that owns the diagnostics.
        """
        documents = _collect_symbol_documents(records, parse_stats)
        return cls(documents=documents, by_part=_block_part_index(documents))

    def reading(self, inst: _Instance) -> tuple[str, str]:
        return _block_symbol_of(inst, self.documents, self.by_part)


def collect_block_instances(path: str | Path) -> list[BlockInstance]:
    """Every placed native CBB block on the pages of ``path``, in stream order.

    Read-only, and deliberately **not** a second parser: it walks the pages
    through :func:`_iter_schematic_records` + :func:`_split_page`, so a block's
    attributes are grouped by exactly the rules a component's are, and its ports
    come from the same SYMBOL pin reader a component's pins do. Nothing was added
    to a record whitelist for this.

    A row is returned for:

    * a **verified block** — all three anchors (:class:`BlockInstance`) — whose
      ``identity_status`` is :data:`BLOCK_VERIFIED`, or
      :data:`BLOCK_SOURCE_UNRESOLVED` when its symbol's ``META.source`` is empty
      or malformed (the block is still a block; where it came from is not
      stated, and nothing is guessed);
    * an **unresolved block candidate** — ``partId`` names a block symbol
      document and the ``Symbol`` anchor is missing or points elsewhere —
      ``identity_status`` :data:`BLOCK_UNRESOLVED` with the reason named.

    An instance that is not a block question at all is **not** returned: an
    ordinary part, the page frame, a power/net flag, and a page whose only
    block-document is unplaced (a docType-17 symbol with no instance) produce no
    row. A block that a user typed a designator onto is still a block — the value
    is disclosed in ``designator`` and changes nothing.

    What this batch does **not** claim: the measured block's symbol has no pins,
    so an empty ``ports`` here is the container's reading, not proof that a
    block's ports are read in general; and nothing here says anything about
    multi-block pages, nested blocks, or whether such a block is electrically
    complete.
    """
    text, meta = load_epru_text(Path(path))
    stats = ParseStats(source=str(path), editor_version=meta.get("editorVersion"))
    records = _iter_schematic_records(text, stats)
    # No ``stats``: this is an independent view pass, and its counters would be
    # a second reading of the same stream (same reason as
    # `collect_part_devices`, which also calls `_split_page` bare).
    split = _split_page(records)
    symbols = _collect_symbols(records, pin_key=_pin_key_for(meta))
    blocks = _BlockCatalogue.from_records(records)

    out: list[BlockInstance] = []
    for inst in split.instances:
        local_symbol, reason = blocks.reading(inst)
        if not local_symbol and not reason:
            continue
        document = blocks.documents.get(local_symbol) if local_symbol else None
        source_symbol = ""
        source_cbb = ""
        if document is None:
            status = BLOCK_UNRESOLVED
        else:
            pair = _split_block_source(document.source)
            if pair is None:
                status = BLOCK_SOURCE_UNRESOLVED
                reason = (
                    BLOCK_SOURCE_EMPTY
                    if not document.source.strip() else BLOCK_SOURCE_MALFORMED
                )
            else:
                status = BLOCK_VERIFIED
                source_symbol, source_cbb = pair
        ports: tuple[BlockPort, ...] = ()
        symbol_def = symbols.get(local_symbol) if local_symbol else None
        if symbol_def is not None:
            ports = tuple(
                BlockPort(
                    number=number,
                    name=symbol_def.pin_names.get(number, ""),
                    pin_type=symbol_def.pin_types.get(number, ""),
                    point=point,
                )
                for number, (point, _ref) in sorted(symbol_def.pins.items())
            )
        out.append(
            BlockInstance(
                page_uuid=inst.page,
                primitive_id=inst.record_id,
                part_id=inst.part_id,
                local_symbol=local_symbol,
                symbol_attr=inst.attrs.get("Symbol") or "",
                source_symbol=source_symbol,
                source_cbb=source_cbb,
                title=document.title if document is not None else "",
                x=inst.x,
                y=inst.y,
                rotation=inst.rotation,
                is_mirror=inst.is_mirror,
                z_index=inst.z_index,
                ports=ports,
                identity_status=status,
                identity_reason=reason,
                designator=(inst.attrs.get("Designator") or "").strip(),
                reuse_block=inst.attrs.get("Reuse Block") or "",
            )
        )
    return out


def collect_symbol_details(path: str | Path) -> dict[str, SymbolDetail]:
    """SYMBOL document uuid -> :class:`SymbolDetail`. One parse, all geometry.

    Symbols are included when they have pins *or* drawn geometry: a power flag
    has no pins but does have a glyph, and the annotation lint needs the glyph
    to predict the marker box.
    """
    text, meta = load_epru_text(Path(path))
    stats = ParseStats(source=str(path), editor_version=meta.get("editorVersion"))
    records = _iter_schematic_records(text, stats)
    return _symbol_details_from_records(
        records, stats, pin_key=_pin_key_for(meta)
    )


def _numeric_box(points: Iterable[tuple[Any, Any]]) -> tuple[float, float, float, float] | None:
    """Finite file-coordinate box of the given points, or None if any is unreadable."""
    xs: list[float] = []
    ys: list[float] = []
    for x, y in points:
        try:
            fx, fy = float(x), float(y)
        except (TypeError, ValueError):
            return None
        if not (math.isfinite(fx) and math.isfinite(fy)):
            return None
        xs.append(fx)
        ys.append(fy)
    if not xs:
        return None
    return (
        round(min(xs), COORD_PRECISION), round(min(ys), COORD_PRECISION),
        round(max(xs), COORD_PRECISION), round(max(ys), COORD_PRECISION),
    )


def _arc_envelope(
    start: tuple[Any, Any], refer: tuple[Any, Any], end: tuple[Any, Any],
) -> tuple[float, float, float, float] | None:
    """Exact bbox of the circular arc start -> refer -> end, in file coordinates.

    Collinear or repeated anchors do not prove a circle. Cardinal points that
    lie on the arc are included, so a bulge past the three anchors is measured.
    None means an anchor was unreadable - never a fabricated box.
    """
    anchors = []
    for raw in (start, refer, end):
        try:
            x, y = float(raw[0]), float(raw[1])
        except (TypeError, ValueError, IndexError):
            return None
        if not (math.isfinite(x) and math.isfinite(y)):
            return None
        anchors.append((x, y))
    (x0, y0), (x1, y1), (x2, y2) = anchors
    d = 2.0 * (x0 * (y1 - y2) + x1 * (y2 - y0) + x2 * (y0 - y1))
    if abs(d) < 1e-12:
        return None
    s0, s1, s2 = x0 * x0 + y0 * y0, x1 * x1 + y1 * y1, x2 * x2 + y2 * y2
    ux = (s0 * (y1 - y2) + s1 * (y2 - y0) + s2 * (y0 - y1)) / d
    uy = (s0 * (x2 - x1) + s1 * (x0 - x2) + s2 * (x1 - x0)) / d
    radius = math.hypot(x0 - ux, y0 - uy)
    a0 = math.atan2(y0 - uy, x0 - ux)
    a1 = math.atan2(y1 - uy, x1 - ux)
    a2 = math.atan2(y2 - uy, x2 - ux)
    tau = 2.0 * math.pi
    d1 = (a1 - a0) % tau
    d2 = (a2 - a0) % tau
    points = list(anchors)
    ccw = d1 <= d2
    span = d2 if ccw else ((a0 - a2) % tau)
    for angle in (0.0, math.pi / 2.0, math.pi, 3.0 * math.pi / 2.0):
        delta = ((angle - a0) % tau) if ccw else ((a0 - angle) % tau)
        if delta <= span + 1e-12:
            points.append((ux + radius * math.cos(angle), uy + radius * math.sin(angle)))
    return _numeric_box(points)


def _ellipse_envelope(
    center_x: Any, center_y: Any, radius_x: Any, radius_y: Any, rotation: Any,
) -> tuple[float, float, float, float] | None:
    """Exact axis-aligned bbox of a rotated ellipse, in file coordinates."""
    try:
        cx, cy = float(center_x), float(center_y)
        rx, ry = abs(float(radius_x)), abs(float(radius_y))
        theta = math.radians(float(rotation or 0))
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (cx, cy, rx, ry, theta)):
        return None
    cos_t, sin_t = abs(math.cos(theta)), abs(math.sin(theta))
    half_w = math.hypot(rx * cos_t, ry * sin_t)
    half_h = math.hypot(rx * sin_t, ry * cos_t)
    return (cx - half_w, cy - half_h, cx + half_w, cy + half_h)


def _unit_primitive(
    record_type: str, body: Mapping[str, Any], *, record_id: str | None, symbol: str,
) -> SymbolUnitPrimitive | None:
    """One drawn primitive with its raw partId and its own (canvas) envelope."""
    part_id = str(body.get("partId") or "").strip()

    def canvas(x: Any, y: Any) -> tuple[Any, Any]:
        return (_placed_coordinate(x), _placed_coordinate(y, negate=True))

    if record_type == "RECT":
        x1, y1 = body.get("dotX1"), body.get("dotY1")
        x2, y2 = body.get("dotX2"), body.get("dotY2")
        box = _numeric_box([(x1, y1), (x2, y2)])
        return SymbolUnitPrimitive(
            symbol, record_id, part_id, "rect",
            (canvas(x1, y1), canvas(x2, y2)),
            box=None if box is None else _page_box(box),
        )
    if record_type == "POLY":
        points = body.get('points')
        if not isinstance(points, list) or len(points) < 2 or not all(isinstance(p, Mapping) for p in points):
            points = []
        box = _numeric_box([(p.get("x"), p.get("y")) for p in points])
        return SymbolUnitPrimitive(
            symbol, record_id, part_id, "poly",
            tuple(canvas(p.get("x"), p.get("y")) for p in points),
            closed=body.get("closed"),
            box=None if box is None else _page_box(box),
        )
    if record_type == "CIRCLE":
        cx, cy, radius = body.get("centerX"), body.get("centerY"), body.get("radius")
        box = None
        try:
            r = abs(float(radius))
            box = _numeric_box([
                (float(cx) - r, float(cy) - r), (float(cx) + r, float(cy) + r),
            ])
        except (TypeError, ValueError):
            box = None
        return SymbolUnitPrimitive(
            symbol, record_id, part_id, "circle", (canvas(cx, cy),),
            radius=radius, box=None if box is None else _page_box(box),
        )
    if record_type == "ARC":
        start = (body.get("startX"), body.get("startY"))
        refer = (body.get("referX"), body.get("referY"))
        end = (body.get("endX"), body.get("endY"))
        box = _arc_envelope(start, refer, end)
        return SymbolUnitPrimitive(
            symbol, record_id, part_id, "arc",
            (canvas(*start), canvas(*refer), canvas(*end)),
            box=None if box is None else _page_box(box),
        )
    if record_type == "ELLIPSE":
        cx, cy = body.get("centerX"), body.get("centerY")
        rx, ry = body.get("radiusX"), body.get("radiusY")
        rotation = body.get("rotation")
        box = _ellipse_envelope(cx, cy, rx, ry, rotation)
        return SymbolUnitPrimitive(
            symbol, record_id, part_id, "ellipse", (canvas(cx, cy),),
            radii=(rx, ry), rotation=rotation,
            box=None if box is None else _page_box(box),
        )
    return None


def _symbol_details_from_records(
    records: list[Any],
    parse_stats: ParseStats | None = None,
    *,
    pin_key: str = "zIndex",
) -> dict[str, SymbolDetail]:
    """The records -> details half of :func:`collect_symbol_details`.

    Split out (038Q4) so a **single-symbol** container reader can reuse the one
    implementation of "what a SYMBOL document contributes" instead of copying
    the RECT/POLY/CIRCLE and PIN rules. The rules are unchanged: the pin map
    comes from :func:`_collect_symbols` keyed by the caller's ``pin_key``, the
    drawn extent is the union of every RECT/POLY/CIRCLE under the document's own
    ``DOCHEAD``, and a document with geometry but no pins is still included.

    ``records`` is expected in the shape :func:`_iter_schematic_records` returns
    (``DOCHEAD`` boundaries kept, non-schematic documents already dropped).
    """
    symbols = _collect_symbols(records, parse_stats, pin_key=pin_key)

    extents: dict[str, tuple[float, float, float, float]] = {}

    def grow(uuid: str, box: tuple[float, float, float, float] | None) -> None:
        if not uuid or box is None:
            return
        previous = extents.get(uuid)
        extents[uuid] = box if previous is None else (
            min(previous[0], box[0]),
            min(previous[1], box[1]),
            max(previous[2], box[2]),
            max(previous[3], box[3]),
        )

    uuid = ""
    for record in records:
        if record.type == "DOCHEAD":
            head = record.body or {}
            uuid = str(head.get("uuid") or "") if head.get("docType") == "SYMBOL" else ""
            continue
        if not uuid or record.body is None:
            continue
        body = record.body
        if record.type == "RECT":
            try:
                x1, y1 = float(body["dotX1"]), float(body["dotY1"])
                x2, y2 = float(body["dotX2"]), float(body["dotY2"])
            except (KeyError, TypeError, ValueError):
                continue
            grow(uuid, (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)))
            continue
        if record.type == "POLY":
            points = body.get("points") or []
            try:
                xs = [float(p["x"]) for p in points]
                ys = [float(p["y"]) for p in points]
            except (KeyError, TypeError, ValueError):
                continue
            if xs and ys:
                grow(uuid, (min(xs), min(ys), max(xs), max(ys)))
            continue
        if record.type == "CIRCLE":
            try:
                cx, cy = float(body["centerX"]), float(body["centerY"])
                radius = float(body["radius"])
            except (KeyError, TypeError, ValueError):
                continue
            grow(uuid, (cx - radius, cy - radius, cx + radius, cy + radius))

    # P1b: the same SYMBOL documents, projected per partId.  The whole-symbol
    # `extents` above stays exactly as it was (RECT/POLY/CIRCLE union); the
    # unit projection reads every drawn kind with the record's own partId.
    # Equal copies occur in V4 page bundles. Do not mix the first document's
    # pins with another copy's geometry, even if they share the same UUID.
    copies: dict[str, list[list[SymbolUnitPrimitive]]] = {}
    uuid = ""
    for record in records:
        if record.type == "DOCHEAD":
            head = record.body or {}
            uuid = str(head.get("uuid") or "") if head.get("docType") == "SYMBOL" else ""
            if uuid:
                copies.setdefault(uuid, []).append([])
            continue
        if not uuid or record.body is None:
            continue
        primitive = _unit_primitive(
            record.type, record.body, record_id=getattr(record, "id", None), symbol=uuid,
        )
        if primitive is not None:
            copies[uuid][-1].append(primitive)

    details: dict[str, SymbolDetail] = {}
    for key, symbol in symbols.items():
        box = extents.get(key)
        versions = copies.get(key) or [[]]
        rows = versions[0]
        unit_map: dict[str, SymbolUnit] = {}
        units_refusal = ""
        if symbol.parts:
            if any(other != rows for other in versions[1:]):
                units_refusal = 'conflicting primitive documents for the same symbol UUID'
            elif not symbol.parts_complete:
                units_refusal = (
                    "pin partition is incomplete: not every PIN names a partId"
                )
            declared = set(symbol.parts)
            unowned = [p for p in rows if not p.part_id or p.part_id not in declared]
            if unowned and not units_refusal:
                units_refusal = (
                    f"{len(unowned)} drawn primitive(s) name no declared partId; "
                    "unit geometry cannot be attributed"
                )
            for part_id, pin_set in symbol.parts.items():
                offsets = {
                    number: point for number, (point, _ez) in pin_set.pins.items()
                }
                own = tuple(p for p in rows if p.part_id == part_id)
                refusal = units_refusal
                unit_box = None
                if pin_set.duplicate_numbers:
                    refusal = refusal or 'duplicate pin numbers in unit'
                if not own:
                    refusal = refusal or "unit has no drawn primitive"
                elif any(p.box is None for p in own):
                    refusal = refusal or "unit primitive has no computable envelope"
                else:
                    unit_box = (
                        min(p.box[0] for p in own), min(p.box[1] for p in own),
                        max(p.box[2] for p in own), max(p.box[3] for p in own),
                    )
                if not offsets:
                    refusal = refusal or "unit declares no pin"
                unit_map[part_id] = SymbolUnit(
                    part_id=part_id,
                    offsets=offsets,
                    pin_names={
                        n: pin_set.pin_names[n] for n in offsets if n in pin_set.pin_names
                    },
                    pin_types={
                        n: pin_set.pin_types[n] for n in offsets if n in pin_set.pin_types
                    },
                    pin_lengths=dict(pin_set.pin_lengths),
                    pin_rotations=dict(pin_set.pin_rotations),
                    pin_texts={n: {kind: dict(record) for kind, record in texts.items()}
                               for n, texts in pin_set.pin_texts.items()},
                    body=None if unit_box is None else unit_box,
                    primitives=own,
                    refusal=refusal,
                )
        details[key] = SymbolDetail(
            uuid=key,
            title=symbol.title,
            offsets={number: point for number, (point, _ez) in symbol.pins.items()},
            pin_names=dict(symbol.pin_names),
            pin_types=dict(symbol.pin_types),
            body=None if box is None else _page_box(box),
            pin_lengths=dict(symbol.pin_lengths),
            pin_rotations=dict(symbol.pin_rotations),
            pin_texts={
                number: {kind: dict(record) for kind, record in rows.items()}
                for number, rows in symbol.pin_texts.items()
            },
            units=unit_map,
            units_refusal=units_refusal,
        )
    for key, box in extents.items():
        details.setdefault(key, SymbolDetail(uuid=key, body=_page_box(box)))
    return details


@dataclass(frozen=True)
class SymbolGraphic:
    """One ``RECT``/``POLY``/``CIRCLE``/``ARC`` primitive of a ``SYMBOL`` document (709E).

    :class:`SymbolDetail` keeps only the union bbox of these primitives, so a
    diode's triangle or a cathode bar cannot be checked against the source.
    This is the read-only projection that keeps each primitive instead: source
    order, its own envelope id and its own document.

    ``document`` is the 0-based ordinal among **every** ``DOCHEAD`` in the
    stream, including documents the schematic reader drops (a ``FOOTPRINT``
    head still occupies a slot). A ``SYMBOL`` uuid may repeat; the ordinal, not
    the uuid, is what makes two such documents distinguishable, so nothing
    here is merged by ``symbol``.

    ``points`` is a tuple of ``(x, y)`` pairs in **canvas** coordinates: x is
    normalized and y is negated exactly once through :func:`_placed_coordinate`.
    A malformed coordinate is kept verbatim, never turned into ``0``. ``RECT``
    keeps exactly the two source corners (``x1/y1`` then ``x2/y2``, not sorted)
    and has ``closed=None``; ``POLY`` keeps every source point in order and the
    source ``closed`` value as stated; ``CIRCLE`` (711G) keeps exactly one
    point, its source centre, and the source ``radius`` in :attr:`radius`.
    The radius is a length, so it is never negated and never repaired: an
    unreadable radius is kept exactly as written, and a ``RECT``/``POLY`` row
    has ``radius=None``. ``ARC`` (711L) keeps exactly the three source anchors
    in source order — ``start``, ``refer``, ``end`` — each ``(x, y)`` with y
    negated exactly once. ``refer`` is the arc's own middle anchor, never a
    centre: no radius is inferred or invented, so an ``ARC`` row also has
    ``radius=None`` and ``closed=None``.
    """

    symbol: str
    document: int
    record: str | None
    kind: str
    points: tuple[tuple[Any, Any], ...]
    closed: Any = None
    radius: Any = None


def _graphic_point(point: Any) -> tuple[Any, Any]:
    """One POLY point as a canvas ``(x, y)`` pair, malformed values verbatim."""
    if not isinstance(point, Mapping):
        return (point, None)
    return (
        _placed_coordinate(point.get("x")),
        _placed_coordinate(point.get("y"), negate=True),
    )


def _stream_documents(text: str, stats: ParseStats) -> list[tuple[str, str]]:
    """Every raw-stream ``DOCHEAD`` as ``(docType, uuid)``, in stream order.

    ``_iter_schematic_records`` deliberately drops the heads of documents the
    schematic reader does not consume. The ordinal this projection reports is
    over the **whole** stream, so the raw order is read once here through the
    same low-level reader and used to locate each retained head.
    """
    out: list[tuple[str, str]] = []
    for record in resolve_records(iter_epru_records(text, stats), stats):
        if record.type != "DOCHEAD":
            continue
        head = record.body or {}
        out.append(
            (str(head.get("docType") or ""), str(head.get("uuid") or ""))
        )
    return out


def _symbol_graphics_from_records(
    records: list[Any], documents: list[tuple[str, str]]
) -> tuple[SymbolGraphic, ...]:
    """The projection loop of :func:`collect_symbol_graphics`, over records.

    Split out (710A) so the ``kind="symbol"`` JSON reader projects exactly the
    same primitives through one implementation instead of a second copy: the
    rules are unchanged — only a record under a ``DOCHEAD`` whose ``docType`` is
    exactly ``SYMBOL`` is projected, duplicate records are not deduplicated, an
    unreadable coordinate or radius is kept as written, and two ``SYMBOL``
    documents sharing a uuid stay two documents via ``document``.

    ``records`` is the shape :func:`_iter_schematic_records` returns;
    ``documents`` is every raw-stream ``DOCHEAD`` as ``(docType, uuid)`` in
    stream order (:func:`_stream_documents`), because ``document`` counts every
    head, including the documents the schematic view drops.
    """
    out: list[SymbolGraphic] = []
    cursor = 0
    document = -1
    symbol = ""
    for record in records:
        if record.type == "DOCHEAD":
            head = record.body or {}
            doc_type = str(head.get("docType") or "")
            uuid = str(head.get("uuid") or "")
            while cursor < len(documents) and documents[cursor] != (doc_type, uuid):
                cursor += 1
            if cursor >= len(documents):
                document = -1
                symbol = ""
                continue
            document = cursor
            cursor += 1
            symbol = uuid if doc_type == "SYMBOL" else ""
            continue
        if not symbol or record.body is None:
            continue
        body = record.body
        if record.type == "RECT":
            out.append(
                SymbolGraphic(
                    symbol=symbol,
                    document=document,
                    record=record.id,
                    kind="rect",
                    points=(
                        (
                            _placed_coordinate(body.get("dotX1")),
                            _placed_coordinate(body.get("dotY1"), negate=True),
                        ),
                        (
                            _placed_coordinate(body.get("dotX2")),
                            _placed_coordinate(body.get("dotY2"), negate=True),
                        ),
                    ),
                )
            )
            continue
        if record.type == "POLY":
            out.append(
                SymbolGraphic(
                    symbol=symbol,
                    document=document,
                    record=record.id,
                    kind="poly",
                    points=tuple(
                        _graphic_point(point)
                        for point in (body.get("points") or [])
                    ),
                    closed=body.get("closed"),
                )
            )
            continue
        if record.type == "CIRCLE":
            out.append(
                SymbolGraphic(
                    symbol=symbol,
                    document=document,
                    record=record.id,
                    kind="circle",
                    points=(
                        (
                            _placed_coordinate(body.get("centerX")),
                            _placed_coordinate(body.get("centerY"), negate=True),
                        ),
                    ),
                    radius=body.get("radius"),
                )
            )
            continue
        if record.type == "ARC":
            # 711L: three source anchors in order. ``refer`` is the middle
            # anchor of the arc, not a centre, so no radius is derived here.
            out.append(
                SymbolGraphic(
                    symbol=symbol,
                    document=document,
                    record=record.id,
                    kind="arc",
                    points=(
                        (
                            _placed_coordinate(body.get("startX")),
                            _placed_coordinate(body.get("startY"), negate=True),
                        ),
                        (
                            _placed_coordinate(body.get("referX")),
                            _placed_coordinate(body.get("referY"), negate=True),
                        ),
                        (
                            _placed_coordinate(body.get("endX")),
                            _placed_coordinate(body.get("endY"), negate=True),
                        ),
                    ),
                )
            )
    return tuple(out)


def collect_symbol_graphics(path: str | Path) -> list[SymbolGraphic]:
    """Every ``RECT``/``POLY``/``CIRCLE``/``ARC`` inside a ``SYMBOL``, in source order.

    Only a record under a ``DOCHEAD`` whose ``docType`` is exactly ``SYMBOL``
    is projected; a page frame's rectangle, a footprint's polyline and every
    other document are not part of a symbol's drawn body. Duplicate records are
    not deduplicated, an unreadable coordinate or radius is kept as written, and
    two ``SYMBOL`` documents sharing a uuid stay two documents via ``document``.
    """
    text, meta = load_epru_text(Path(path))
    stats = ParseStats(source=str(path), editor_version=meta.get("editorVersion"))
    records = _iter_schematic_records(text, stats)
    documents = _stream_documents(
        text, ParseStats(source=str(path), editor_version=meta.get("editorVersion"))
    )
    return list(_symbol_graphics_from_records(records, documents))


def collect_symbol_defs(path: str | Path) -> dict[str, dict[str, tuple[float, float]]]:
    """SYMBOL document uuid -> pin number -> symbol-local pin offset.

    Public helper for the geometry-path candidate builder: the editor's
    ``sch.geometry`` dump does not expose pin primitives (measured), so pin
    positions on a placed page are ``component position + symbol offset``.
    Offsets are in file coordinates (y grows downward from the top-left
    page origin); see :func:`_transform_point` for the rotation convention.
    """
    return {
        uuid: dict(detail.offsets)
        for uuid, detail in collect_symbol_details(path).items()
        if detail.offsets
    }


def collect_part_placements(path: str | Path) -> dict[tuple[float, float], str]:
    """Page position (file coordinates) -> designator, for parts only.

    The geometry readback reports a part's X/Y in editor canvas units, which
    are 1:1 with the file except that the file's y axis is negated; callers
    convert before looking up. Positions are exact matches in practice —
    the editor stores the placed origin verbatim.
    """
    text, meta = load_epru_text(Path(path))
    stats = ParseStats(source=str(path), editor_version=meta.get("editorVersion"))
    records = _iter_schematic_records(text, stats)
    instances = _split_page(records).instances
    out: dict[tuple[float, float], str] = {}
    for inst in instances:
        designator = (inst.attrs.get("Designator") or "").strip()
        if not designator or designator.endswith("?"):
            continue
        out[(round(float(inst.x), COORD_PRECISION), round(float(inst.y), COORD_PRECISION))] = (
            designator
        )
    return out


def build_project_model(
    path: str | Path, *, parse_stats: ParseStats | None = None, product_only: bool = False,
) -> ProjectModel:
    """Parse a schematic project into **one :class:`BoardModel` per board**.

    The boards come from the container's own chain (:func:`board_partition`), so
    a project that declares three boards yields three models and one that
    declares none yields one. Within a board, pages keep 040's page-scoped
    connectivity; across boards, nothing is shared — which is what makes the
    two ``U2``s of the 毕设 project both survive instead of the later one
    overwriting the earlier (040b §WI-2).

    ``parse_stats`` is the same caller-owned counter object
    ``build_schematic_model`` takes; every board's parse fills the same one.
    """
    text, meta = load_epru_text(Path(path))
    stats = _stats_for(parse_stats, path, meta)
    records = _iter_schematic_records(text, stats)

    split = _split_page(records, stats, product_only=product_only)
    symbols = _collect_symbols(records, stats, pin_key=_pin_key_for(meta))
    device_meta = _collect_device_meta(records, stats, product_only=product_only)
    # No ``stats``: the pass above already resolved this stream (all document
    # types) against it, so handing it here would count every duplicate group
    # twice. The titles are read from the same view either way.
    footprint_titles = _collect_footprint_titles(text)
    # 038Q17: one index of the SYMBOL documents, so the parts pass and
    # `collect_block_instances` ask the same question about the same placement.
    # ``stats`` in: a second copy of one symbol uuid that this reading can see
    # differently is counted once, here, not in the independent view pass.
    blocks = _BlockCatalogue.from_records(records, stats)

    project = ProjectModel(source=str(path), project_raw={"project": dict(meta)})
    for ref in board_partition(records, project_meta=meta):
        board_model = BoardModel(board=ref)
        _fill_board_model(
            board_model, _board_slice(split, ref.page_uuids), symbols, device_meta,
            stats, footprint_titles, blocks, product_only=product_only,
        )
        project.boards.append(board_model)

    # One project-scoped fact per board: which of this board's designators other
    # boards also use, and in which order (so exactly one board reports it).
    cross = project.multi_board_designators()
    for board_model in project.boards:
        board_model.cross_board_designators = {
            designator: titles
            for designator, titles in cross.items()
            if board_model.board.title in titles
        }
    return project


def _board_slice(split: _PageSplit, page_uuids: tuple[str, ...]) -> _PageSplit:
    """The part of a project-wide :class:`_PageSplit` that belongs to one board."""
    pages = set(page_uuids)
    return _PageSplit(
        instances=[inst for inst in split.instances if inst.page in pages],
        loose=[item for item in split.loose if item.page in pages],
        segments={key: segs for key, segs in split.segments.items() if key[0] in pages},
        wire_groups={key for key in split.wire_groups if key[0] in pages},
        sheet_fields=[row for row in split.sheet_fields if row[0] in pages],
    )


def build_schematic_model(
    path: str | Path, *, parse_stats: ParseStats | None = None
) -> DesignModel:
    """Parse a **single-board** schematic into a :class:`DesignModel`.

    The project's one board comes back as a :class:`BoardModel` (a
    :class:`DesignModel` with its board identity attached), so every existing
    consumer keeps its shape: the fields, the two repeat lists and the rules'
    input are what they were. A project with more than one board raises
    :class:`MultiBoardProjectError` — see :func:`build_project_model` for the
    entry point that handles those, and 040b §WI-2 for why a single model cannot.

    Raises the same errors :func:`boardwise.parsers.epru.load_epro2_source`
    raises for unreadable or encrypted inputs; the CLI turns those into exit
    code 2 instead of a traceback.

    ``parse_stats`` (task 020 §WI-1) is an optional caller-owned
    :class:`ParseStats` the parse fills in as it goes, so a caller can report
    what was dropped. The returned model is the same either way — the counters
    are the only difference.
    """
    project = build_project_model(path, parse_stats=parse_stats)
    if len(project.boards) > 1:
        raise MultiBoardProjectError(
            f"{path}: {len(project.boards)} boards "
            f"({', '.join(project.board_titles())}) — a project is not one "
            "model; use build_project_model()"
        )
    if not project.boards:
        return DesignModel()
    return project.boards[0]


def _unit_of(symbol_def: _SymbolDef, part_id: str) -> _SymbolDef | _PinSet:
    """The pins one placement may claim: its own unit's, or the whole symbol.

    552: an **exact** ``partId`` hit on a document whose every pin names a part
    narrows the reading to that unit. Everything else -- no ``partId`` on the
    placement, an old document that does not partition its pins, a ``partId``
    the symbol does not declare, a partially partitioned document -- falls back
    to the whole symbol, which is the pre-552 reading. Guessing a unit is the
    one thing this must not do.
    """
    if not part_id or not symbol_def.parts_complete:
        return symbol_def
    unit = symbol_def.parts.get(part_id)
    if unit is None or not unit.pins:
        return symbol_def
    return unit


def _one_device_several_units(evidence: list[tuple[int, str, str, str]]) -> bool:
    """Are these same-designator placements the units of ONE physical part? (552)

    Only the file's own identity may answer: every placement carries the same
    non-empty ``Unique ID``, the same non-empty ``Device``, and a **different**
    non-empty ``partId``. Anything else is a repeat -- two copies of one library
    part share their ``partId`` (the DCDC board's ``100NF`` x4), a copied
    placement keeps its ``Unique ID`` as well, and an identity with an empty
    field is no identity at all. MPN, Value, footprint, title and coordinates
    are not evidence and are never consulted.
    """
    if len(evidence) < 2:
        return False
    uids = {uid for _index, uid, _device, _part in evidence}
    devices = {device for _index, _uid, device, _part in evidence}
    parts = [part for _index, _uid, _device, part in evidence]
    return (
        len(uids) == 1 and "" not in uids
        and len(devices) == 1 and "" not in devices
        and all(parts)
        and len(set(parts)) == len(parts)
    )


def _fill_board_model(
    model: BoardModel,
    split: _PageSplit,
    symbols: dict[str, _SymbolDef],
    device_meta: dict[str, dict[str, str]],
    stats: ParseStats,
    footprint_titles: dict[str, str],
    blocks: _BlockCatalogue,
    *, product_only: bool = False,
) -> None:
    """Fill one board's model from the records of its own pages (040b §WI-2).

    Everything below reads only ``split``, which
    :func:`build_project_model` has already narrowed to this board: that
    narrowing *is* the batch. The rules are 040's (page-scoped connectivity,
    wire-head-only groups) and the two repeat lists are 040's classification
    computed per board, so "same page", "same board, several pages" and "also on
    another board" are now three different readings instead of one.

    ``footprint_titles`` is the archive's ``FOOTPRINT uuid -> title`` table
    (:func:`_collect_footprint_titles`); it is consulted only when the declared
    footprint field holds a library id instead of a name.

    ``blocks`` (038Q17) is the container's block index, asked about **every**
    placement before the designator branch — not only the nameless ones. A block
    is not a part of this model in any designator state: it has none by nature
    (counting it as a part that lost its name was a false alarm — measured: one
    placed block turned ``instances_without_designator`` from 0 to 1 on the V4
    container while the model's component list stayed correct), and a user-typed
    ``Designator`` on it is a label, not a library part, so turning it into a
    ``Component`` would put a part in the model the drawing does not have. An
    unresolved block candidate is treated the same way: it is neither. Both stay
    out of the ordinary netlist too, and ``collect_block_instances`` is where they
    are reported.
    """
    instances, segments = split.instances, split.segments
    # Connectivity reads the first NET attribute per group, as net_labels_of
    # does on a single page. Keep the page in the lookup even within one board.
    wire_labels: dict[_PageKey, str] = {}
    for wire_key, value in split.net_labels():
        wire_labels.setdefault(wire_key, value)

    components: dict[str, Component] = {}
    # designator -> {page uuid: placements seen}, so a designator that repeats
    # can be told apart **within this board**: twice on one page is a clash in
    # one netlist, once each on two pages is one board drawn on several sheets
    # (040 §WI-3; across boards it is not a repeat at all any more).
    placements_seen: dict[str, dict[str, int]] = {}
    # 1223: designator -> every placement's own assembly flags, in traversal
    # order. Collected from each fresh placement ``Component.props`` before
    # ``components.setdefault`` discards later copies; published only for the
    # designators the repeat classifier below reports.
    placement_flags: dict[str, list[dict[str, Any]]] = {}
    # (instance, component, [(pin number, page point, ez key, pin name)])
    placed: list[tuple[_Instance, Component, list[tuple[str, Point, str, str]]]] = []
    # designator -> every placement's own identity, in placement order: (index
    # into ``placed``, Unique ID, Device, partId). 552 reads a multi-unit part
    # from nothing else -- see `_one_device_several_units`.
    unit_evidence: dict[str, list[tuple[int, str, str, str]]] = {}

    # --- instances that carry a real designator become model components
    for inst in instances:
        designator = (inst.attrs.get("Designator") or "").strip()
        # 038Q17, before the designator branch and regardless of its value: a
        # block instance — and an instance whose part id names a block symbol
        # while its Symbol anchor fails — is not a part of this model at all. It
        # has no `Device` document and no library part behind it, so building a
        # `Component` would invent a part the drawing does not have (a
        # hand-typed `Designator` on a block is a label, not a library part).
        # This is also what keeps a block from turning up in
        # `instances_without_designator` as "a part we could not name" — the
        # false signal — without touching `_looks_like_a_nameless_part`, whose
        # semantics are still exactly right for every real part. Diverting for
        # **every** designator state is the point: the measured block carries
        # none, but a filled one must not change what the placement is.
        local_symbol, block_reason = blocks.reading(inst)
        if local_symbol or block_reason:
            continue
        meta = device_meta.get((inst.attrs.get("Device") or "").strip(), {})
        if product_only and designator and record_product_exclusion(
            model, designator, inst.record_id or inst.part_id, inst.attrs, page=inst.page,
            defaults=meta.get("output_exclusions"),
        ):
            continue
        if not designator or designator.endswith("?"):
            # Power symbols and the title-block frame are not parts — but a
            # placement the *library* says is a part has to be reported when it
            # arrives here nameless, because that is exactly how 042's five
            # lost parts (and the 高速板's 67) were being dropped: no
            # designator, so no component, so nothing in the model and nothing
            # in the report (042 §WI-2).
            if _looks_like_a_nameless_part(inst, device_meta):
                stats.instances_without_designator += 1
            continue
        # 013: instance-first symbol uuid, DEVICE META as the fallback for
        # early-placed parts whose instance ATTR never carried one. Pin-less
        # components were the symptom: without the symbol document the pins
        # never instantiate, and every connection they make is lost.
        symbol_uuid = _symbol_uuid_of(inst, device_meta)
        # Joined identity: the instance is the placement, the DEVICE META is
        # the library. See `resolve_component_identity` for why the empty
        # instance field must not shadow a populated library field.
        fields, provenance = resolve_component_identity(inst.attrs, meta)
        # The declared footprint, and the library id behind it when the file
        # stored one instead of a name (bug98-B): the ATTR holds the library
        # footprint uuid on the placements the DEVICE left a blank Supplier
        # Footprint for, and this archive carries that uuid's FOOTPRINT
        # document — so the name is a lookup, not a guess. The raw value is kept
        # on the component either way.
        declared_footprint = fields.get("footprint", "") or (
            inst.attrs.get("Footprint") or ""
        ).strip()
        footprint, footprint_library_id = _resolve_declared_footprint(
            declared_footprint, footprint_titles
        )
        if footprint_library_id:
            provenance.append("footprint=library-id")
        component = Component(
            uid=symbol_uuid or inst.part_id,
            designator=designator,
            value=(inst.attrs.get("Value") or "").strip(),
            footprint=footprint,
            lcsc_part=fields.get("lcsc_part", ""),
            manufacturer=fields.get("manufacturer", ""),
            mpn=fields.get("mpn", ""),
            datasheet=fields.get("datasheet", ""),
        )
        if footprint_library_id:
            component.props["footprint_library_id"] = footprint_library_id
        # 190f: the 立创 type fields the DEVICE declares, under their own names —
        # the props keys :func:`boardwise.core.partkind.classify_part` reads.
        # Only `DECLARED_TYPE_KEY`'s three keys are copied, never the whole
        # `attributes` dict (see `_collect_device_meta`), and `setdefault` so a
        # future instance-level source can win without a silent overwrite.
        declared = meta.get(DECLARED_TYPE_KEY)
        if isinstance(declared, dict):
            for key in METADATA_TYPE_KEYS:
                value = declared.get(key)
                if value:
                    component.props.setdefault(key, value)
        # The library device title (e.g. "CH340G") is what a keyword search
        # resolves when the part has no LCSC number of its own.
        device_name = meta.get("title", "")
        if device_name:
            component.props["device_name"] = device_name
        # Per-part fidelity, so a silent gap in the golden can never be
        # mistaken for a resolve that merely failed at placement time.
        component.props["identity_provenance"] = provenance
        component.props["device_uuid"] = (inst.attrs.get("Device") or "").strip()
        if meta.get("symbol"):
            component.props["library_symbol_uuid"] = meta["symbol"]
        # 711K: the placement's own ``Unique ID`` ATTR, verbatim, under its own
        # key. On a real page this is the handle that tells two placements apart
        # (``gge1``…``gge6`` on the reference ``demo01``), and it is **not** the
        # symbol uuid: ``Component.uid`` above stays the SYMBOL's, so two
        # capacitor placements that share one symbol share one ``uid`` while
        # their ``Unique ID``s differ. Without this key no reader can reconcile a
        # piece of page-level identity against the drawing, because the only
        # identity the model kept was the library one. A part that declares no
        # such ATTR gets **no key and no default** — the props shape of every
        # other component, and of this one, is exactly what it was before.
        unique_id = inst.attrs.get("Unique ID")
        if unique_id:
            component.props["unique_id"] = unique_id
        # 702B: the placed part's 「投不投板」 declaration, **verbatim** — the PCB
        # footprint rule (`rules/pcb/footprint.py`) reads it to tell 「按设计不进
        # PCB」 from 「同步缺失」, and without it that rule has no input on a real
        # `.epro2` (the props above are the only keys a Component gets).
        # Deliberately one key, not the whole `inst.attrs` bag: a wholesale copy
        # would turn a rule lookup into a second identity source and would make
        # every unlisted attribute suddenly look like a model fact. **The
        # instance wins**: a page that repeated the flag is the placement's own
        # statement and outranks the library's. Only when the instance has no
        # such ATTR does the DEVICE's meta (702B2) answer — archives routinely
        # keep it in the library and not on the page. A part declared nowhere
        # gets **no key and no default**, so its props shape is exactly what it
        # was before this line existed.
        if "Convert to PCB" in inst.attrs:
            component.props["Convert to PCB"] = inst.attrs["Convert to PCB"]
        elif LIBRARY_CONVERT_KEY in meta:
            component.props["Convert to PCB"] = meta[LIBRARY_CONVERT_KEY]
        # 1223: the placed part's 「加入 BOM」 declaration, **verbatim** and
        # with the same instance-first / library-fallback rule as
        # ``Convert to PCB`` above. This only exposes a model fact whose
        # consumer is later review rules; this batch changes no rule verdict.
        # No bool normalisation and no default key: a part declared nowhere
        # keeps its old props shape exactly.
        if "Add into BOM" in inst.attrs:
            component.props["Add into BOM"] = inst.attrs["Add into BOM"]
        elif LIBRARY_BOM_KEY in meta:
            component.props["Add into BOM"] = meta[LIBRARY_BOM_KEY]
        if product_only:
            component.props.update({k: v for k, v in inst.attrs.items() if k.startswith("Boardwise.")})
        placement_flags.setdefault(designator, []).append({
            "page": str(inst.page),
            "has_add_into_bom": "Add into BOM" in component.props,
            "add_into_bom": component.props.get("Add into BOM"),
            "has_convert_to_pcb": "Convert to PCB" in component.props,
            "convert_to_pcb": component.props.get("Convert to PCB"),
        })
        # Count placements per page for the repeat classification below. The
        # first placement starts as the designator's root component; 552 later
        # proves same-physical-part units and adds their pins/nets to that root.
        # Only unresolved duplicates retain 049/105's first-placement fallback;
        # pages and boards remain separate netlist scopes (040/040b).
        pages_of = placements_seen.setdefault(designator, {})
        pages_of[inst.page] = pages_of.get(inst.page, 0) + 1
        components.setdefault(designator, component)
        model.components.setdefault(designator, component)
        symbol_def = symbols.get(symbol_uuid)
        pins: list[tuple[str, Point, str, str]] = []
        local_pins: list[tuple[str, str, Point]] = []
        if symbol_def is not None:
            # 552: a multi-unit device's placement takes **its own** unit's pins
            # when the file names the unit it is; every other placement keeps the
            # whole symbol (`_unit_of`).
            source = _unit_of(symbol_def, inst.part_id)
            for number, (point, ez) in sorted(source.pins.items(), key=lambda kv: kv[0]):
                page_point = _transform_point(
                    point[0], point[1], rotation=inst.rotation,
                    mirror=inst.is_mirror, ox=inst.x, oy=inst.y,
                )
                pin_name = source.pin_names.get(number, "")
                pins.append((number, page_point, ez, pin_name))
                local_pins.append((number, pin_name, point))
        else:
            # No symbol document behind this placement: the component is in the
            # model but carries no pins at all, so nothing it connects can be
            # checked. Counted (task 020 §WI-1) — the model itself is unchanged.
            stats.components_without_symbol += 1
        # Neither the root of a merged component nor its DEVICE can reconstruct
        # these per-placement _symbol_uuid_of / _unit_of decisions later.
        model.symbol_placements.setdefault(designator, []).append(SymbolPlacement(
            page=inst.page, record_id=inst.record_id, part_id=inst.part_id,
            symbol_uuid=symbol_uuid,
            source=("instance" if (inst.attrs.get("Symbol") or "").strip() else
                    "device" if symbol_uuid else "missing"),
            unit_count=len(symbol_def.parts) if symbol_def else 0,
            rotation=inst.rotation, mirror=inst.is_mirror, pins=tuple(local_pins),
        ))
        placed.append((inst, component, pins))
        unit_evidence.setdefault(designator, []).append((
            len(placed) - 1,
            (inst.attrs.get("Unique ID") or "").strip(),
            (inst.attrs.get("Device") or "").strip(),
            inst.part_id.strip(),
        ))

    # --- connectivity graph, page-scoped (040 §WI-1)
    #
    # Every key carries the page: a page is its own coordinate system, and in a
    # multi-board project its own board. Pooling them welded three boards'
    # netlists into one graph — the 毕设 board's "C115 has both pins on AGND"
    # and "U5 pin 5 is on AGND" were both that weld (039d), not the drawing.
    uf = _UnionFind()
    point_index: dict[tuple[str, Point], list[Any]] = {}

    # Only groups a WIRE head owns are wires (040 §WI-2). The rest of the
    # drawing — a placed symbol's own graphics — is not copper, and one such
    # segment (the 毕设 board's 46-unit vertical between its +24V and PGND
    # rails) was shorting a whole capacitor bank.
    for page, group in sorted(split.wire_groups):
        segs = segments.get((page, group)) or []
        for index, (start, end) in enumerate(segs):
            start_node = ("w", page, group, index, "s")
            end_node = ("w", page, group, index, "e")
            uf.find(start_node)
            uf.find(end_node)
            uf.union(start_node, end_node)  # segments of one wire are one net
            point_index.setdefault((page, start), []).append(start_node)
            point_index.setdefault((page, end), []).append(end_node)
    for nodes in point_index.values():
        for other in nodes[1:]:
            uf.union(nodes[0], other)  # wires touching at a point

    # --- 527C2: the geometry itself, per page, for a cross-view reader
    #
    # The netlist above decides *whether* a pin is connected; this block only
    # records *where the drawing put things*, because "is this pin on a line at
    # all?" is a question no netlist answers and a cross-view check has to ask.
    # It is generated here, inside this board's ``split``: ``BoardModel.raw`` is
    # the whole file's blocks (and later pages silently lose to the first at
    # equal keys). The replay's split runs aren't the source segments either.
    #
    # ``wire_groups`` is 040 §WI-2's gate reused verbatim: only a group a
    # ``WIRE`` head owns is a wire, so a placed symbol's own graphic cannot make
    # a pin look drawn-on. ``segments`` already holds these in canvas space,
    # rounded once at the parse boundary, so no coordinate is negated here.
    #
    # Every page of *this board* is a key even when it carries no wire: "this
    # sheet has no lines" is a reading, and a reader that has to guess between
    # "no wires" and "never looked" cannot tell an empty sheet from a missing one.
    wires_by_page: dict[str, list[tuple[Point, Point]]] = {
        page: []
        for page in (*getattr(model.board, "page_uuids", ()),
                     *(inst.page for inst in instances))
    }
    for page, group in sorted(split.wire_groups):
        wires_by_page.setdefault(page, []).extend(segments.get((page, group)) or [])
    # --- no-connect pins: ``NO_CONNECT`` parents are
    # ``"<instance container id>-e<pin element id>"``; the container id is the
    # common parentId of that instance's trailing attributes.
    nc_set: set[tuple[str, str, str]] = set()
    for item in split.loose:
        body = item.body
        if body.get("key") == "NO_CONNECT":
            parent = str(body.get("parentId") or "")
            if "-e" in parent:
                container, ez = parent.rsplit("-e", 1)
                if container and ez:
                    nc_set.add((item.page, container, f"e{ez}"))

    pin_nodes: dict[tuple[str, str, str], Any] = {}
    for placement, (inst, component, pins) in enumerate(placed):
        for number, point, ez, _pin_name in pins:
            # (page, designator, number): the designator alone is not an
            # identity once two pages can hold it (040 §WI-1) — plus the
            # placement itself (049 P1): two placements sharing one designator
            # on one page share one node per pin number otherwise, and the union
            # below welds every island they sit on into one cluster. Measured on
            # the DCDC board: `100NF` x4 and `10UF` x2 welded e10225 (GND),
            # e10783, e11449 (VCCA), e14930 (VCC) and e38515 (+5V) into one
            # island, named by the alphabetically first label ("+5V") — so
            # U10's VOUT, drawn on the VCC wire, read as +5V.
            key = (inst.page, component.designator, number)
            node = key + (placement,)
            pin_nodes[key] = node
            uf.find(node)
            if (inst.page, inst.container_id, ez) in nc_set:
                continue  # NC pins stay off the connectivity graph
            touching = point_index.get((inst.page, point))
            if touching:
                uf.union(node, touching[0])

    # --- 038g: a ``Short-Symbol`` placement joins the two halves it bridges
    #
    # A solder jumper is placed with one pin on each half of one net and nothing
    # in between, so the halves arrived as two nets. Measured on the 038g
    # sample's second sheet: ten designator-less ``Short-Symbol`` placements,
    # each with one pin on a labelled stub that carries no part and the other on
    # the wired side that does — ten nets the drawing means as one.
    #
    # The join is page-scoped like every other edge here (040 §WI-1), and a
    # short with a pin on bare canvas joins nothing at all: the missing half has
    # no node to reach, and naming it would invent a connection.
    SHORT_SYMBOL_TITLE = "Short-Symbol"

    def _device_title(inst: Any) -> str:
        return device_meta.get(
            (inst.attrs.get("Device") or "").strip(), {}
        ).get("title", "")

    shorts = [inst for inst in instances if _device_title(inst) == SHORT_SYMBOL_TITLE]
    # cluster root (after the join) -> labels seen on the side of a bridged net
    # that carries real part pins. Membership in this dict *is* "this cluster
    # is held together by a jumper", which is what picks the naming order below.
    short_pin_labels: dict[Any, list[str]] = {}
    if shorts:
        pre_clusters = uf.clusters()
        # Each short's sides, as the cluster each side was on *before* the join.
        # Two shorts touching the same wire therefore resolve to one side, and a
        # chain of them carries the pin-side label across the whole chain.
        short_sides: list[list[Any]] = []
        for inst in shorts:
            symbol_def = symbols.get(_symbol_uuid_of(inst, device_meta))
            if symbol_def is None:
                if not (inst.attrs.get("Designator") or "").strip():
                    # The flag pass below no longer sees a jumper (038g), so
                    # this is the only place left that can count a *nameless*
                    # placement with no symbol behind it; a named one was
                    # already counted by the parts pass above.
                    stats.components_without_symbol += 1
                continue
            sides: list[Any] = []
            for _number, (point, _ez) in sorted(symbol_def.pins.items()):
                page_point = _transform_point(
                    point[0], point[1], rotation=inst.rotation,
                    mirror=inst.is_mirror, ox=inst.x, oy=inst.y,
                )
                nodes = point_index.get((inst.page, page_point))
                if not nodes:
                    sides = []  # dangling pin: this short joins nothing
                    break
                sides.append(nodes[0])
            if len(sides) < 2:
                continue
            roots = [uf.find(side) for side in sides]
            if len(set(roots)) < 2:
                # Every pin was already on one cluster before the join: this
                # jumper adds no edge (a redundant short across a net that is
                # already one net). Recording it would put that cluster on the
                # jumper naming path below and flip a plain cluster from
                # label-first to flag-first, which no copper change justifies.
                continue
            short_sides.append(roots)

        # A part's pin is "real"; a jumper's own pins are not, so a side is
        # pin-bearing only when a part is what the copper actually serves.
        real_pin_nodes = {
            (inst.page, component.designator, number, placement)
            for placement, (inst, component, pins) in enumerate(placed)
            if _device_title(inst) != SHORT_SYMBOL_TITLE
            for number, _point, _ez, _name in pins
        }
        for roots in short_sides:
            for other in roots[1:]:
                uf.union(roots[0], other)
        for roots in short_sides:
            bucket = short_pin_labels.setdefault(uf.find(roots[0]), [])
            for root in dict.fromkeys(roots):
                members = pre_clusters.get(root) or []
                if not any(node in real_pin_nodes for node in members):
                    continue
                bucket.extend(sorted(
                    {wire_labels.get((node[1], node[2]), "")
                     for node in members if node[0] == "w"} - {""},
                ))

    # --- power pins and standalone power flags inject net names
    #
    # A flag's net name resolution order (measured against the editor's own
    # netlist 2026-09-13): the explicit ``Global Net Name`` value, then the
    # flag's ``Name`` attribute, then the *device title* — flag library
    # devices are titled ``Ground-GND`` / ``Power-VCC`` / ``Power-5V``, and
    # the half after the hyphen is exactly the net the editor assigns. The
    # last case covers the ten flags on this board whose GNN attribute is
    # empty and whose Name is blank: without the device title their nets
    # came out as deterministic ``NETn`` names while the editor called them
    # GND/+5V/VCC.
    forced: dict[Any, str] = {}
    markers = list(_net_markers(split, device_meta, blocks.documents))
    model.flag_facts = _flag_facts(markers)
    for inst, evidence in markers:
        net_name = evidence["value"]
        # 013: the same empty-Symbol-ATTR fallback as the parts pass — an
        # early-placed flag with no instance Symbol must still anchor its
        # net at the library symbol's pin position.
        symbol_def = symbols.get(evidence["symbolUuid"])
        if symbol_def is None:
            # A flag with a net name but no symbol: it cannot anchor anything,
            # and every wire it was meant to name keeps its auto-name. Counted
            # with the parts pass (task 020 §WI-1) — one counter for "this
            # placement has no symbol behind it", whether it is a part or a flag.
            stats.components_without_symbol += 1
            continue
        for _number, (point, _ez) in symbol_def.pins.items():
            page_point = _transform_point(
                point[0], point[1], rotation=inst.rotation,
                mirror=inst.is_mirror, ox=inst.x, oy=inst.y,
            )
            for node in point_index.get((inst.page, page_point), []):
                forced.setdefault(uf.find(node), net_name)
    placement_ids = {(i.page, i.record_id) for i in instances if i.record_id}
    for item in split.loose:
        # Standalone power flags carry the net name and the point where it
        # attaches; both must be present to be usable. The page comes with the
        # attribute — the same coordinate on another page is another node.
        body = item.body
        if body.get("key") == "Global Net Name" and body.get("value"):
            if (item.page, body.get("parentId")) in placement_ids:
                continue  # displaced instance text, not a second pin at the text origin
            x, y = body.get("x"), body.get("y")
            if x is None or y is None:
                continue
            flag_point = (round(float(x), COORD_PRECISION),
                          round(_page_y(y), COORD_PRECISION))
            for node in point_index.get((item.page, flag_point), []):
                forced.setdefault(uf.find(node), str(body["value"]))

    # --- name every cluster deterministically
    labels: dict[Any, str] = {}
    clusters = uf.clusters()
    explicit: dict[Any, str] = {}
    # 038g2: net cluster (after the join) -> every explicit NET label the
    # jumper's cluster carries, both sides. ``short_pin_labels`` above keeps
    # only the part-bearing side's, because that is what *names* the net; the
    # other side's label is not a name, it is evidence — see the closure below.
    short_alias_labels: dict[Any, set[str]] = {}
    for root, nodes in clusters.items():
        # explicit NET label on any wire group of the cluster (the wire node is
        # ("w", page, group, index, end), so its key includes both page and group)
        group_labels = sorted(
            {wire_labels.get((n[1], n[2]), "") for n in nodes if n[0] == "w"}
            - {""},
        )
        pin_labels = short_pin_labels.get(root)
        if pin_labels is not None:
            short_alias_labels[root] = set(group_labels)
            # 038g: a net a jumper holds together is named by the side that
            # carries the parts — the power flag first (it is the rail name the
            # drawing itself gave the net), then that side's explicit label,
            # then the alphabetical order below. A plain cluster keeps the old
            # order, label first (the V3 calibration behaviour).
            if root in forced:
                explicit[root] = forced[root]
            elif pin_labels:
                explicit[root] = sorted(set(pin_labels))[0]
            elif group_labels:
                explicit[root] = group_labels[0]
        elif group_labels:
            explicit[root] = group_labels[0]
        elif root in forced:
            explicit[root] = forced[root]
    # deterministic auto-names for the remaining clusters, in canonical order
    remaining = sorted(
        (root for root in clusters if root not in explicit),
        key=lambda root: min(sorted(str(n) for n in clusters[root])),
    )
    # Issue #73: the fallback ``NETn`` must not reuse a name an explicit label
    # already owns. Two circuits — one unnamed cluster, one a hand-written label
    # that happens to read ``NET1`` — used to share the name, and ``nets.setdefault``
    # welded them into one net **silently**: no ``unproven`` mark, so every rule
    # that reads a member list saw a fabricated union. ``NET1``/``NET2`` are legal
    # things a designer types, and unlike the editor's own derived names
    # (``$11N…``, :mod:`boardwise.engines.draw`) this ``NETn`` family is the one
    # that can collide with a human label. The fix is to step over a taken number
    # rather than to change an explicit label — the name on the drawing is the
    # truth, the auto-name is ours. A free number always exists (the explicit set
    # is finite), so this terminates without a bound check.
    taken = set(explicit.values())
    next_index = 1
    for root in remaining:
        while f"NET{next_index}" in taken:
            next_index += 1
        explicit[root] = f"NET{next_index}"
        taken.add(explicit[root])
    labels = explicit

    # --- 038g2: a jumper's straddled NET names are still evidence of one net
    #
    # 038g names a jumped cluster by the side that carries the parts and keeps
    # only that name, so the other side's explicit ``NET`` label stops being a
    # name. It is not decoration: a stub elsewhere on the sheet carrying the
    # same name is the drawing's own statement that it is the same net, and the
    # name was the only edge that ever joined it. Measured on the V4 sample
    # (PCB-A): six driver pins sat alone on their own single-member nets
    # because the jumper's stub had been renamed to the phase/sense name the
    # part side won, while the pin's own stub island still carried the old one.
    #
    # So keep every accepted jumper's own labels, build the equivalence closure
    # "these labels mean one net", and move each cluster named by one of them
    # onto a single main name. That name stays 038g's choice unless the closure
    # holds several jumper mains: then a ``forced`` (power-flag) main wins, else
    # the string order decides — never the order the records happen to arrive
    # in, which would make the reading depend on the file's layout.
    #
    # This is a rename, not a second netlist: only ``labels[root]`` moves, so
    # ``Pin.net`` and ``Net.pins`` are still filled exactly once below and no
    # alias survives as a net of its own. Clusters the closure does not name are
    # untouched, and it runs after the ``NETn`` pass so the auto-name sequence
    # is unchanged. What it must not do is reach beyond 038g's own gate: only a
    # jumper that joined two clusters contributes labels, so a redundant short,
    # a dangling one and a plain multi-label cluster keep the old behaviour, and
    # the pages/boards are already separate graphs above.
    if short_alias_labels:
        alias_uf = _UnionFind()
        # main name -> did a power flag force it (the closure's priority)
        short_mains: dict[str, bool] = {}
        for root, cluster_labels in short_alias_labels.items():
            main = labels[root]
            alias_uf.find(main)
            short_mains[main] = short_mains.get(main, False) or root in forced
            for cluster_label in cluster_labels:
                alias_uf.find(cluster_label)
                alias_uf.union(main, cluster_label)
        closure: dict[Any, set[str]] = {}
        for root, cluster_labels in short_alias_labels.items():
            for cluster_label in (*cluster_labels, labels[root]):
                closure.setdefault(alias_uf.find(cluster_label), set()).add(cluster_label)
        redirect: dict[str, str] = {}
        for names in closure.values():
            mains = [name for name in names if name in short_mains]
            if not mains:
                continue
            flagged = sorted(name for name in mains if short_mains[name])
            main = (flagged or sorted(mains))[0]
            for name in names:
                if name != main:
                    redirect[name] = main
        for root, name in labels.items():
            labels[root] = redirect.get(name, name)

    model.wire_nets = {
        (page, group): tuple(labels[uf.find(('w', page, group, i, 's'))]
                             for i in range(len(segments.get((page, group), ()))))
        for page, group in sorted(split.wire_groups)
    }

    # --- 552: one physical part, several units (contract §3/§4)
    #
    # The identity gate above says these placements *are* one part; this says
    # their netlist is one netlist. A pin number that two units both declare may
    # only be merged when both read the **same** net: a conflict, or a number one
    # unit reads and the other does not, is a knowledge gap -- the old
    # duplicate-designator reading (with 107's truncation note) stands rather
    # than a netlist invented to look unique.
    unit_candidates = {
        designator: [index for index, *_rest in evidence]
        for designator, evidence in unit_evidence.items()
        if _one_device_several_units(evidence)
    }
    merged_units: dict[str, tuple[int, ...]] = {}
    for designator, indexes in sorted(unit_candidates.items()):
        # The reading compared here is the one the model will publish as
        # ``Pin.net``: a ``NO_CONNECT`` pin is on no net (``None``), every other
        # pin is its cluster's name or ``None`` when that cluster has none. A
        # bare net *name* was not the same question -- it made "no connect" and
        # "no name" both read ``""``, so a number one unit leaves open could be
        # compared as though the two units had agreed.
        readings: dict[str, list[str | None]] = {}
        for index in indexes:
            inst, _component, pins = placed[index]
            for number, _point, ez, _pin_name in pins:
                if (inst.page, inst.container_id, ez) in nc_set:
                    readings.setdefault(number, []).append(None)
                    continue
                readings.setdefault(number, []).append(
                    labels.get(uf.find((inst.page, designator, number, index)), "")
                    or None
                )
        conflicted = any(
            len(names) > 1 and len(set(names)) != 1
            for names in readings.values()
        )
        if not conflicted:
            merged_units[designator] = tuple(indexes)
    # The placements whose readings this model keeps: the first per designator
    # (049/105's rule) plus every unit of a merged part. Everything else is the
    # dropped copy whose net 107 files as unproven.
    kept: set[int] = set()
    first_of: dict[str, int] = {}
    for index, (_inst, component, _pins) in enumerate(placed):
        first_of.setdefault(component.designator, index)
    kept.update(first_of.values())
    for indexes in merged_units.values():
        kept.update(indexes)

    # (designator, pin number) -> page + posed point. Only the placement the
    # model **keeps** writes here, the same rule 049/105 set for net members: a
    # second placement of one designator that is not a unit of the same part is
    # not in this netlist, so it must not claim the pin's position either.
    # ``setdefault`` states that: the first placement seen wins, exactly as
    # ``components`` does -- and for the units of one part a shared pin number is
    # one physical pin, so its first drawn position is the reading.
    pin_points: dict[tuple[str, str], tuple[str, float, float]] = {}
    for placement, (inst, component, pins) in enumerate(placed):
        if placement not in kept:
            continue
        for number, point, _ez, _pin_name in pins:
            pin_points.setdefault(
                (component.designator, number), (inst.page, point[0], point[1])
            )
    model.pin_wires = {
        "binding": "endpoint",
        "pins": pin_points,
        "wires": wires_by_page,
    }

    # --- fill Pin.net and reverse-build nets
    nets: dict[str, Net] = {}
    # 107: net name -> the repeated designators whose dropped placement would
    # have joined it. Filled by the guard below, read after the repeat lists are
    # classified (the kind of repeat is only known there).
    dropped_on: dict[str, list[str]] = {}
    for placement, (inst, component, pins) in enumerate(placed):
        # 552: a unit of a merged part writes onto the designator's **root**
        # component -- the one the model keeps -- because the part is one part.
        # Every other placement keeps writing on its own object, exactly as
        # before (a dropped copy's readings were never reachable by a consumer).
        root = components.get(component.designator)
        target = root if (root is not None and placement in kept) else component
        for number, point, ez, pin_name in pins:
            # the pin's own page and its own placement (040 §WI-1, 049 P1): the
            # same node the union pass above attached.
            node = (inst.page, component.designator, number, placement)
            name = labels.get(uf.find(node), "")
            is_nc = (inst.page, inst.container_id, ez) in nc_set
            # One pin per number: the units of one part may agree on a power pin,
            # and a number written twice would make ``pins`` ambiguous for every
            # consumer that looks a pin up by number.
            if not any(existing.number == number for existing in target.pins):
                target.pins.append(
                    Pin(number=number, name=pin_name,
                        net=None if is_nc else (name or None))
                )
            if is_nc or not name:
                continue
            net = nets.setdefault(name, Net(name=name))
            # 105: only the placement the model **keeps** may write a member. The
            # member key is the binary ``(designator, pin)`` — it carries no
            # placement — so a second placement of the same name used to push the
            # *same* tuple into a *different* net. On the DCDC board
            # ``('100NF','1')`` was a member of GND, NET1, VCC and VCCA at once:
            # one pin on four nets is not a state any layout can produce, and
            # every consumer of ``net.pins`` (the rules that look a member's
            # designator up in ``components``, decap's bridging test, checkup's
            # module union, the netlist export) read it as if it were.
            #
            # Only unresolved duplicate placements are dropped. Their names are
            # still recorded in ``duplicate_designators`` /
            # ``cross_page_designators`` below and reported as an ERROR, but they
            # cannot claim membership under 049/105's first-placement fallback.
            # All placements of a 552 multi-unit part are in ``kept`` and never
            # take this branch.
            #
            # The net itself is still created above — deliberately, *before* this
            # line: dropping the net as well would leave ``Pin.net`` naming a net
            # ``model.nets`` does not carry, which is a worse inconsistency for a
            # consumer than a net whose member list came out empty.
            if placement not in kept:
                # 107: the net is created, the member is not written — and the
                # net is now one whose member list came out **short**. That is a
                # knowledge gap, not a reading, so it is filed where a rule can
                # refuse on it (``unproven_nets``) instead of being left implicit
                # in a missing member. The name the pin reads is known here — it
                # is this placement's own cluster — which makes it collectable.
                dropped = dropped_on.setdefault(name, [])
                if component.designator not in dropped:
                    dropped.append(component.designator)
                continue
            member = (component.designator, number)
            if member not in net.pins:
                net.pins.append(member)
    model.nets = nets

    # --- how a repeated designator reads **within this board** (040 §WI-3, 040b)
    for designator in sorted(placements_seen):
        if designator in merged_units:
            # 552: the units of one physical part are not two parts answering to
            # one name -- their pins are on the nets the drawing puts them on, so
            # there is no clash to report and no placement left out.
            continue
        pages_of = placements_seen[designator]
        if sum(pages_of.values()) < 2:
            continue
        if any(count > 1 for count in pages_of.values()):
            # twice on one page: two parts, one name, one netlist — the clash
            # CONN-1 is about. (Defect dominates when both kinds are true.)
            model.duplicate_designators.append(designator)
        elif len(pages_of) > 1:
            # one placement per page, several pages of *this board*: one design
            # drawn across sheets, so the name still resolves to two parts in
            # one netlist. (Until 040b this bucket also held the cross-board
            # repeats, which is exactly what it must no longer do.)
            model.cross_page_designators[designator] = sorted(pages_of)

    # 1223: expose the per-placement assembly flags only for names that the
    # classifier above reported as repeated in this board (never single
    # placements and never a 552 merged multi-unit). Facts only: no rule reads
    # these yet, so every rule verdict stays unchanged.
    model.duplicate_placement_flags = {
        name: placement_flags[name]
        for name in sorted(
            set(model.duplicate_designators) | set(model.cross_page_designators)
        )
        if len(placement_flags.get(name, ())) >= 2
    }

    # R3: facts-only per-placement pin->net side view for repeated designators
    # (boardwise.placementPinView/1). Reads only the placement/label/NC locals
    # above; ``net.pins`` and ``unproven_*`` below are neither read nor touched.
    model.placement_pin_view = _placement_pin_view_for_board(
        placed, kept, merged_units,
        set(model.duplicate_designators) | set(model.cross_page_designators),
        labels, uf, nc_set,
    )

    # --- the nets whose member list those drops may have truncated (107)
    #
    # Filed into the same channel the per-page merge uses
    # (``DesignModel.unproven_nets``), because a consumer needs no new verb: a
    # name listed there is one no net-shaped rule may conclude about, in either
    # direction. What is new is the reason (``unproven_reasons``): the merge's
    # gap is "these pages may be two boards", this one is "this netlist is
    # missing the members a dropped placement would have added". The DCDC board
    # is the worked example — ``VCC`` is where the dropped copies of ``100NF``
    # sit, so "no grounded capacitor on VCC" (a WARN) and "a capacitor is on
    # VCC" (an OK) are equally unestablished there, and 岳's ruling is that the
    # row says UNKNOWN rather than the WARN it used to be.
    for name, designators in sorted(dropped_on.items()):
        phrases = [
            _dropped_placement_phrase(placements_seen.get(designator, {}), designator)
            for designator in sorted(designators)
        ]
        codes = [
            _truncation_code(placements_seen.get(designator, {}))
            for designator in sorted(designators)
        ]
        detail = (
            "the 2nd and later placement of "
            if len(phrases) == 1 else "the 2nd and later placements of "
        ) + " and ".join(phrases) + " are not in this netlist"
        model.unproven_reasons[name] = (
            TRUNCATED_BY_DESIGNATOR
            if TRUNCATED_BY_DESIGNATOR in codes
            else TRUNCATED_BY_CROSS_PAGE_DESIGNATOR,
            detail,
        )
        seen = model.unproven_nets.get(name, ())
        model.unproven_nets[name] = tuple(sorted(set(seen) | _dropped_pages(
            placements_seen, designators)))

    # --- 038Q18: a block port drawn on a wire truncates that net's members too
    #
    # Same channel as 107 above, for a different hole: a placed CBB block is not
    # a ``Component`` (038Q17), so the net its port is drawn on lists every *other*
    # pin and none of the block's. That made the P47 container's ``NRST`` read as a
    # single-member net — "nothing is under this label, so the reset pin is bare"
    # — while the block's port sat on the very wire end. Filed, not exempted: no
    # global pass is awarded and no rule threshold moves; a rule that counts
    # members finds the name here and refuses, exactly as it does for 107.
    #
    # Runs **after** the duplicate-designator filing so a net that already
    # carries that reason keeps its code: the older evidence is not replaced by
    # this one, the detail is appended to it.
    for name, (pages, ports) in sorted(
        _block_port_net_hits(
            blocks, symbols, instances, point_index, uf, labels, nc_set
        ).items()
    ):
        seen = model.unproven_nets.get(name, ())
        model.unproven_nets[name] = tuple(sorted(set(seen) | pages))
        # A net whose **only** connection is a block port has no ordinary member,
        # so the reverse-built ``nets`` above never created it. It still exists on
        # the drawing (a named wire with a block on it), and a name filed as
        # unproven while absent from ``nets`` is a contradiction a consumer cannot
        # read: ``unproven_nets[name]`` says "this net's membership is unknown",
        # ``nets[name]`` says "no such net". Created empty — ``pins=[]`` is the
        # reading, the same way an empty sheet is — and **after** the auto-names
        # are fixed, so no ``NETn`` moves (names are already assigned above).
        nets.setdefault(name, Net(name=name))
        detail = _block_port_detail(ports)
        existing = model.unproven_reasons.get(name)
        if existing is None:
            model.unproven_reasons[name] = (TRUNCATED_BY_BLOCK_PORT, detail)
        else:
            code, old_detail = existing
            model.unproven_reasons[name] = (
                code, f"{old_detail}; {detail}" if old_detail else detail,
            )


def _dropped_pages(
    placements_seen: dict[str, dict[str, int]], designators: list[str]
) -> set[str]:
    """The pages the dropped placements of ``designators`` sit on."""
    return {
        page
        for designator in designators
        for page in placements_seen.get(designator, {})
    }


def _placement_pin_view_for_board(
    placed: list[tuple[_Instance, Component, list[tuple[str, Point, str, str]]]],
    kept: set[int],
    merged_units: dict[str, tuple[int, ...]],
    repeated_names: set[str],
    labels: dict[Any, str],
    uf: _UnionFind,
    nc_set: set[tuple[str, str, str]],
) -> dict[str, list[dict[str, Any]]]:
    """Per-placement pin->net rows for repeated designators (R3, side view).

    Reads each placement's own ``pins`` tuple and its own cluster root in
    ``labels``/``uf``/``nc_set`` — the exact inputs that set ``Pin.net`` in the
    netlist loop — never ``model.nets``/``net.pins``, because a dropped copy
    is deliberately absent from ``net.pins``. ``instanceKey`` is unique
    within the board even when ``Unique ID`` is shared or missing.
    """
    by_designator: dict[str, list[int]] = {}
    for index, (_inst, component, _pins) in enumerate(placed):
        by_designator.setdefault(component.designator, []).append(index)

    used_keys: set[str] = set()
    view: dict[str, list[dict[str, Any]]] = {}
    for name in sorted(repeated_names):
        if name in merged_units:
            continue
        rows: list[dict[str, Any]] = []
        for placement in by_designator.get(name, []):
            inst, component, pins = placed[placement]
            pin_rows: list[dict[str, Any]] = []
            for number, _point, ez, pin_name in pins:
                node = (inst.page, component.designator, number, placement)
                net_name = labels.get(uf.find(node), "")
                is_nc = (inst.page, inst.container_id, ez) in nc_set
                pin_rows.append({
                    "number": number,
                    "name": pin_name,
                    "net": None if is_nc else (net_name or None),
                })
            base = (inst.attrs.get("Unique ID") or "").strip() or inst.record_id.strip()
            if base and base not in used_keys:
                instance_key = base
            else:
                seed = base or f"placement@{inst.page}"
                suffix = 2
                while f"{seed}#{suffix}" in used_keys:
                    suffix += 1
                instance_key = f"{seed}#{suffix}"
            used_keys.add(instance_key)
            rows.append({
                "instanceKey": instance_key,
                "designator": name,
                "pageUuid": str(inst.page),
                "inNetPins": placement in kept,
                "pins": pin_rows,
                "addIntoBom": component.props.get("Add into BOM"),
                "convertToPcb": component.props.get("Convert to PCB"),
            })
        if len(rows) >= 2:
            view[name] = rows
    return view


#: One block port that meets a wire end: ``(primitive id, block label, port, page)``.
#:
#: The **primitive id** is in the tuple because a designator is not an identity:
#: two block instances may both be labelled ``CBB1`` (nothing stops a user typing
#: the same label twice), and the detail has to be able to say *which* one is on
#: the wire. Merging them would report one port where the drawing has two.
_BlockPortHit = tuple[str, str, str, str]


def _block_port_net_hits(
    blocks: _BlockCatalogue,
    symbols: dict[str, _SymbolDef],
    instances: list[_Instance],
    point_index: dict[tuple[str, Point], list[Any]],
    uf: _UnionFind,
    labels: dict[Any, str],
    nc_set: set[tuple[str, str, str]],
) -> dict[str, tuple[set[str], list[_BlockPortHit]]]:
    """``net name -> (pages, [(primitive id, block, port, page), ...])``.

    The one question this answers (038Q18) is **geometric**, and it has to be:
    the container has no record that ties a block port to a wire (measured on the
    P47 container — only the numbers agree, ``(380, 370)`` on both sides). So the
    port is placed with the *same* :func:`transform_point` the parts pass uses
    (rotation, mirror and origin, never a second copy of that arithmetic) and
    looked up in the same ``point_index`` the pins are looked up in; a hit means
    the port sits on a real ``WIRE`` endpoint, not merely near one.

    Read **after** ``labels`` are final, and without touching the union-find: a
    block is not a netlist node (038Q17 keeps it out of ``Component`` and out of
    ``Net.pins``), so adding one would renumber the auto-named clusters and move
    every ``NETn`` on every board that carries a block (N3). This function only
    *reads* the root a wire end already has.

    Nothing is reported for a block whose ports are empty, for a port that meets
    no wire end, for an NC port (the same ``NO_CONNECT`` skip the parts pass
    makes), or for an unresolved block candidate (its symbol was never bound, so
    it has no ports to speak of).
    """
    hits: dict[str, tuple[set[str], list[_BlockPortHit]]] = {}
    for inst in instances:
        local_symbol, _reason = blocks.reading(inst)
        if not local_symbol:
            continue
        symbol_def = symbols.get(local_symbol)
        if symbol_def is None or not symbol_def.pins:
            continue
        label = (inst.attrs.get("Designator") or "").strip() or inst.record_id
        for number, (point, ez) in sorted(symbol_def.pins.items()):
            if (inst.page, inst.container_id, ez) in nc_set:
                continue  # an NC port is not drawn on the net, same rule as a pin
            page_point = _transform_point(
                point[0], point[1], rotation=inst.rotation,
                mirror=inst.is_mirror, ox=inst.x, oy=inst.y,
            )
            nodes = point_index.get((inst.page, page_point))
            if not nodes:
                continue  # no wire end under this port: nothing to disclose
            name = labels.get(uf.find(nodes[0]), "")
            if not name:
                continue
            pages, ports = hits.setdefault(name, (set(), []))
            pages.add(inst.page)
            hit = (inst.record_id, label, number, inst.page)
            if hit not in ports:
                ports.append(hit)
    return hits


def _block_port_detail(ports: list[_BlockPortHit]) -> str:
    """The sentence :attr:`DesignModel.unproven_reasons` files for one net.

    Each port is named by its designator **and** its primitive id, so two
    instances that carry the same label stay two facts.
    """
    listed = "; ".join(
        f"block {label!r} (primitive {primitive!r}) port {number!r} on page {page!r}"
        for primitive, label, number, page in ports
    )
    return (
        "a native block's ports are not expanded into this netlist, so its "
        f"connection is missing from the member list ({listed})"
    )


def _truncation_code(pages_of: dict[str, int]) -> str:
    """Which kind of repeat this designator is — 040 §WI-3's two buckets.

    Several copies on **one page** are two parts claiming one name in one
    netlist; one copy on each of several pages of **this board** is one design
    drawn on several sheets. A designator that is both is the first — the defect
    dominates, exactly as ``duplicate_designators`` above reads it.
    """
    if any(count > 1 for count in pages_of.values()):
        return TRUNCATED_BY_DESIGNATOR
    return TRUNCATED_BY_CROSS_PAGE_DESIGNATOR


def _dropped_placement_phrase(pages_of: dict[str, int], designator: str) -> str:
    """``'100NF' (4 placements on page '…')`` — one designator's own clause."""
    pages = sorted(pages_of)
    if len(pages) == 1:
        where = f"page {pages[0]!r}"
    else:
        where = "pages " + ", ".join(repr(page) for page in pages)
    if _truncation_code(pages_of) == TRUNCATED_BY_DESIGNATOR:
        return f"{designator!r} ({sum(pages_of.values())} placements on {where})"
    return f"{designator!r} (one placement on each of {where})"


def net_labels_of(
    segments: dict[str, list[tuple[Point, Point]]],
    loose: list[dict[str, Any]],
    group: str,
) -> str:
    """The explicit ``NET`` label of one wire group (``""`` when unlabelled)."""
    for body in loose:
        if body.get("key") == "NET" and str(body.get("parentId") or "") == group:
            return str(body.get("value") or "").strip()
    return ""


# --------------------------------------------------------------------------
# 006b: golden page layout (replay input)
# --------------------------------------------------------------------------
#
# "Layout is data": the golden ``.epro2`` carries the human's own placement —
# every COMPONENT's x/y/rotation/mirror, every WIRE's line segments, every
# visibility choice for the net-name attributes. The replay generator
# (``engines.replay``) copies that geometry onto a fresh page instead of
# inventing one, so zoning / orientation / spacing are inherited rather than
# re-solved. This section extracts that data; nothing here changes the
# connectivity pass above.
#
# How a *wire* is told apart from a symbol's own graphics (both arrive as
# ``LINE`` records with a ``lineGroup``, measured on the golden fixture: 40
# groups, 128 lines, but only 33 ``WIRE`` heads):
#
# * each ``WIRE`` head owns the group of the **next** ``LINE`` record after it
#   — 33 heads -> 33 distinct groups, no group owned twice (measured);
# * the corroborating signature: every ``NET`` attribute's ``parentId`` is one
#   of those 33 groups (27/27 measured), and the seven leftover groups carry
#   neither a head nor a ``NET`` attribute (they are the short pin-lead
#   graphics that come free with a placed symbol).
#
# Both facts are asserted in the tests, so a future format change fails loudly
# instead of silently replaying symbol graphics as wires.


@dataclass
class PlacedPart:
    """One placed part on a golden page, in *file* coordinates."""

    designator: str
    x: float
    y: float
    rotation: float
    mirror: bool
    symbol_uuid: str = ""


@dataclass
class PlacedFlag:
    """One power / ground flag: the net name and where the human put it."""

    net: str
    kind: str  # 'Power' | 'Ground'
    x: float
    y: float
    rotation: float
    mirror: bool
    #: The flag symbol's library uuid — its drawn glyph is a measured symbol
    #: body (10..19 units from the anchor, measured), which is what the
    #: annotation lint needs to predict the rendered marker box.
    symbol_uuid: str = ""
    page: str = ""
    record_id: str = ""


@dataclass(frozen=True)
class SourceGlyph:
    """Native artwork for source preview only, never a power placement."""

    page: str
    record_id: str
    symbol_uuid: str
    x: float
    y: float
    rotation: float
    mirror: bool


@dataclass
class WireRun:
    """One wire polyline (a chained, branch-split run) in *file* coordinates."""

    group: str
    net: str
    points: list[Point]
    page: str = ""


@dataclass(frozen=True)
class WireEvidence:
    """Source inventory, independent of branch splitting and visible ink."""

    page: str
    group: str
    state: str
    segments: tuple[tuple[Point, Point], ...]
    zero_points: tuple[Point, ...]
    labels: tuple[tuple[str, Point | None], ...]
    runs: int

    @property
    def diagnostic(self) -> str:
        return f'wire {self.page}/{self.group}: {self.state}'


@dataclass
class SheetDeclaration:
    """One sheet, never a union of dimensions from different frames."""

    status: str
    attrs: dict[str, str] = field(default_factory=dict)
    loose: dict[str, str] = field(default_factory=dict)
    attached: dict[str, str] = field(default_factory=dict)
    origin: Point = (0.0, 0.0)
    declarations: list[tuple[str, str, str, str]] = field(default_factory=list)
    frame_id: str = ''


@dataclass
class NetLabelAnchor:
    """One *visible* net-name label (``NET`` attribute with a value)."""

    net: str
    x: float
    y: float
    rotation: float
    page: str = ""
    group: str = ""


@dataclass
class PageLayout:
    """Everything the replay needs from one golden schematic page."""

    parts: list[PlacedPart] = field(default_factory=list)
    flags: list[PlacedFlag] = field(default_factory=list)
    wires: list[WireRun] = field(default_factory=list)
    labels: list[NetLabelAnchor] = field(default_factory=list)
    #: The sheet symbol's own declared geometry (``Width``/``Height``/
    #: ``Border``/``Title Block Position``/... , as strings). Read from the page
    #: frame's own attributes since 042 — see :func:`collect_page_layout`.
    sheet_attrs: dict[str, str] = field(default_factory=dict)
    #: The sheet element's anchor, file coordinates.
    sheet_origin: Point = (0.0, 0.0)
    #: Wire groups whose segments could not be chained (should be empty).
    notes: list[str] = field(default_factory=list)
    sheets: dict[str, SheetDeclaration] = field(default_factory=dict)
    wire_evidence: list[WireEvidence] = field(default_factory=list)
    source_glyphs: list[SourceGlyph] = field(default_factory=list)

    def wire_groups(self) -> int:
        if self.wire_evidence:
            return sum(g.state != 'orphan-label' for g in self.wire_evidence)
        return len({(run.page, run.group) for run in self.wires})


def _round_point(x: Any, y: Any) -> Point:
    return (round(float(x or 0), COORD_PRECISION), round(float(y or 0), COORD_PRECISION))


def _chain_segments(segments: list[tuple[Point, Point]]) -> list[list[Point]]:
    """Split a segment soup into polylines (one per branch-free run).

    Wires arrive as unordered ``LINE`` records that may share endpoints, and a
    net can branch (a T). A single editor wire primitive is a polyline, so a
    branch has to become several runs: edges are walked from every odd-degree
    node (and from whatever is left) until the walk runs out of unused edges.
    Deterministic: nodes and edges are processed in sorted order.
    """
    edges: list[tuple[Point, Point]] = []
    for a, b in segments:
        if a == b:
            continue  # zero-length placeholders exist in real exports
        edges.append((a, b))
    if not edges:
        return []

    adjacency: dict[Point, list[int]] = {}
    for index, (a, b) in enumerate(edges):
        adjacency.setdefault(a, []).append(index)
        adjacency.setdefault(b, []).append(index)

    degree = {node: len(inc) for node, inc in adjacency.items()}
    used: set[int] = set()
    runs: list[list[Point]] = []

    def walk(start: Point) -> list[Point]:
        run = [start]
        node = start
        while True:
            candidates = sorted(i for i in adjacency.get(node, []) if i not in used)
            if not candidates:
                break
            # Prefer the straight continuation so a crossing-free run stays
            # one polyline instead of turning at every shared node.
            straight = [
                i for i in candidates
                if (run[-2] if len(run) >= 2 else None) is not None
                and _collinear(run[-2], node, _other(edges[i], node))
            ]
            pick = straight[0] if straight else candidates[0]
            used.add(pick)
            a, b = edges[pick]
            node = b if a == node else a
            run.append(node)
        return run

    for node in sorted(degree, key=lambda p: (p[0], p[1])):
        if degree[node] % 2 == 1:
            runs.append(walk(node))
    for node in sorted(degree, key=lambda p: (p[0], p[1])):
        while any(i not in used for i in adjacency[node]):
            runs.append(walk(node))
    return [run for run in runs if len(run) >= 2]


def _other(edge: tuple[Point, Point], node: Point) -> Point:
    return edge[1] if edge[0] == node else edge[0]


def _collinear(a: Point, b: Point, c: Point) -> bool:
    return (abs(a[0] - b[0]) < 1e-9 and abs(b[0] - c[0]) < 1e-9) or (
        abs(a[1] - b[1]) < 1e-9 and abs(b[1] - c[1]) < 1e-9
    )


def flag_class_from_title(title: str) -> str:
    """The library family is evidence; a net spelled GND is not."""
    if title.startswith("Ground-"):
        return "gnd"
    if title.startswith("Power-"):
        return "power"
    return ""


def _marker_role(symbol: _SymbolDocument | None, device_title: str) -> str:
    """The native document type identifies a role, not the electrical class."""
    doc_type = symbol.doc_type if symbol and type(symbol.doc_type) is int else None
    titles = (device_title, symbol.title if symbol else '')
    if doc_type in (BLOCK_SYMBOL_DOC_TYPE, 20) or any(t.startswith(('Sheet-', 'Drawing-Symbol')) for t in titles):
        return 'other'
    if doc_type == 22 or 'Short-Symbol' in titles:
        return 'short'
    if doc_type == 19 or any(t.lower().startswith(('netport-', 'port-')) for t in titles):
        return 'port'
    # A type 18 marker may be called just 'GND'. Keep its explicit name;
    # the spelling alone still cannot prove a Ground-* or Power-* family.
    return 'marker' if doc_type == 18 else ''


def _net_markers(
    split: _PageSplit, device_meta: dict[str, dict[str, str]],
    documents: dict[str, _SymbolDocument],
) -> Iterable[tuple[_Instance, dict[str, Any]]]:
    """One placement-level reading for connectivity, replay and facts.

    A displaced GNN can name the instance record rather than a shared template.
    Don't reparent it in _split_page: loose text still has its own geometry.
    Netports name signals but must never become power/ground placements.
    """
    displaced = {(a.page, str(a.body['parentId'])): str(a.body['value']).strip()
                 for a in split.loose if a.body.get('key') == 'Global Net Name'
                 and a.body.get('parentId') and a.body.get('value')}
    for inst in split.instances:
        attrs = inst.attrs
        device = device_meta.get(attrs.get('Device', '').strip(), {})
        if attrs.get('Designator', '').strip() or device.get('is_part') == 'yes':
            continue
        uuid = _symbol_uuid_of(inst, device_meta)
        symbol = documents.get(uuid)
        title = device.get('title', '')
        symbol_title = symbol.title if symbol else ''
        titles = (title, symbol_title)
        role = _marker_role(symbol, title)
        if role in ('short', 'other'):
            continue
        port = role == 'port'
        classes = {flag_class_from_title(t) for t in titles} - {''}
        gnn = attrs.get('Global Net Name', '').strip() or displaced.get((inst.page, inst.record_id), '')
        if not (classes or role or gnn):
            continue
        name = attrs.get('Name', '').strip()
        # Only a flag DEVICE supplies a default. A port's suffix is a direction.
        default = title.partition('-')[2].strip() if flag_class_from_title(title) and not port else ''
        value = gnn or name or default
        if not value:
            continue
        yield inst, {
            'kind': 'port' if port else 'flag', 'value': value,
            'key': 'Global Net Name' if gnn else 'Name' if name else 'DEVICE.title',
            'pageUuid': inst.page, 'instanceId': inst.record_id,
            'parentId': inst.container_id or inst.record_id, 'partId': inst.part_id,
            'symbolUuid': uuid, 'symbolTitle': symbol_title, 'deviceTitle': title,
            'deviceUuid': attrs.get('Device', '').strip(),
            'symbolSource': 'instance' if attrs.get('Symbol', '').strip() else 'device' if uuid else 'missing',
            'x': inst.x, 'y': inst.y, 'rotation': inst.rotation, 'isMirror': inst.is_mirror,
            'class': next(iter(classes)) if len(classes) == 1 and not port else '',
            'classConflict': len(classes) > 1,
        }


def _flag_facts(markers: list[tuple[_Instance, dict[str, Any]]]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for _, row in markers:
        if row['kind'] == 'flag':
            groups.setdefault(row['value'], []).append(row)
    facts = []
    for net, rows in groups.items():
        symbols = {r['symbolUuid'] for r in rows}
        classes = {r['class'] for r in rows}
        ambiguity = []
        if '' in symbols:
            ambiguity.append('missing-symbol')
        if len(symbols - {''}) > 1:
            ambiguity.append('multiple-symbols')
        if len(classes) > 1 or any(r['classConflict'] for r in rows):
            ambiguity.append('class-conflict')
        elif '' in classes:
            ambiguity.append('unknown-class')
        facts.append({'net': net, 'class': next(iter(classes)) if 'class-conflict' not in ambiguity else '',
                      'symbolUuid': '' if ambiguity else next(iter(symbols)),
                      'evidence': rows, 'ambiguity': ambiguity})
    return facts


#: The ATTR keys that describe the *sheet* rather than a part — page size, the
#: border, the title-block box, the drawing regions. Preserve both homes
#: until the per-page agreement check, including repeated declarations.
_SHEET_ATTR_KEYS: tuple[str, ...] = (
    "Width", "Height", "Border", "Size", "Page Size", "Blade Width",
    "Title Block", "Title Block Position", "Region Start",
    "X Region Count", "Y Region Count",
)


def collect_page_layout(path: str | Path, *, page_uuid: str | None = None) -> PageLayout:
    """Extract the golden page's *layout* (replay input) — task 006b.

    Reads the same ``SCH_PAGE`` records the connectivity pass reads, but keeps
    the geometry the model throws away: part origins and rotations, flag
    positions and orientations, wire polylines, and the anchors of the
    *visible* net labels. Coordinates stay in **file** space; the replay
    generator owns the file->canvas conversion.

    A flag's or a part's *identity* comes from the instance's own attributes,
    which is why 042's parentId rule shows up here as data and not as code: an
    instance whose attribute block was displaced now carries its
    ``Designator``/``Symbol``, so this reader sees the same parts the
    connectivity pass does instead of nameless orphans.
    """
    text, meta = load_epru_text(Path(path))
    stats = ParseStats(source=str(path), editor_version=meta.get("editorVersion"))
    records = _iter_schematic_records(text, stats)
    split = _split_page(records)
    pages = _sheet_pages(records)
    if page_uuid is not None:
        if pages.count(page_uuid) != 1:
            raise ValueError(f'page {page_uuid!r} absent or ambiguous')
        pages = [page_uuid]
        split = _board_slice(split, (page_uuid,))
    instances, segments = split.instances, split.segments
    device_meta = _collect_device_meta(records)
    documents = _collect_symbol_documents(records)

    layout = PageLayout()

    # --- parts, and the sheet element
    for inst in instances:
        designator = (inst.attrs.get("Designator") or "").strip()
        if designator and not designator.endswith("?"):
            layout.parts.append(
                PlacedPart(
                    designator=designator,
                    x=round(float(inst.x), COORD_PRECISION),
                    y=round(float(inst.y), COORD_PRECISION),
                    rotation=float(inst.rotation or 0.0),
                    mirror=bool(inst.is_mirror),
                    symbol_uuid=_symbol_uuid_of(inst, device_meta),
                )
            )
            continue
        if not designator and inst.z_index is not None:
            uid = _symbol_uuid_of(inst, device_meta)
            device = device_meta.get(inst.attrs.get('Device', '').strip(), {})
            if _marker_role(documents.get(uid), device.get('title', '')) in ('short', 'port'):
                layout.source_glyphs.append(SourceGlyph(
                    inst.page, inst.record_id, uid, inst.x, inst.y, inst.rotation, inst.is_mirror,
                ))
    for inst, evidence in _net_markers(split, device_meta, documents):
        if evidence['kind'] != 'flag' or not evidence['class']:
            continue
        layout.flags.append(
            PlacedFlag(
                net=evidence['value'],
                kind='Ground' if evidence['class'] == 'gnd' else 'Power',
                x=round(float(inst.x), COORD_PRECISION),
                y=round(float(inst.y), COORD_PRECISION),
                rotation=float(inst.rotation or 0.0),
                mirror=bool(inst.is_mirror),
                symbol_uuid=evidence['symbolUuid'], page=inst.page, record_id=inst.record_id,
            )
        )

    # Keep *all* labels, even an empty NET attribute with an anchor or a
    # nonempty one without coordinates. Neither makes an unowned LINE copper.
    labels: dict[_PageKey, list[tuple[str, Point | None]]] = {}
    for item in split.loose:
        body = item.body
        if body.get("key") != "NET":
            continue
        group = str(body.get('parentId') or '')
        value = str(body.get("value") or "").strip()
        anchor = None
        if body.get('x') is not None and body.get('y') is not None:
            anchor = _round_point(body['x'], _page_y(body['y']))
        labels.setdefault((item.page, group), []).append((value, anchor))
        if not value or anchor is None:
            continue
        layout.labels.append(
            NetLabelAnchor(
                net=value, x=anchor[0], y=anchor[1], page=item.page, group=group,
                rotation=float(body.get("rotation") or 0.0),
            )
        )

    for key in sorted(split.wire_groups | labels.keys()):
        page, group = key
        raw = segments.get(key, [])
        names = tuple(labels.get(key, ()))
        owned = key in split.wire_groups
        runs = _chain_segments(raw) if owned else []
        zeros = tuple(a for a, b in raw if a == b)
        if not owned:
            state = 'orphan-label'
        elif not raw:
            state = 'empty'
        elif len(zeros) == len(raw):
            state = 'zero-only'
        else:
            state = 'split' if len(runs) > 1 else 'single'
            source_edges = Counter(tuple(sorted((a, b))) for a, b in raw if a != b)
            output_edges = Counter(tuple(sorted(edge)) for run in runs for edge in zip(run, run[1:]))
            if source_edges != output_edges:
                state = 'edge-mismatch'
        trace = WireEvidence(page, group, state, tuple(raw), zeros, names, len(runs))
        layout.wire_evidence.append(trace)
        if state not in ('single', 'split'):
            layout.notes.append(trace.diagnostic)
        distinct_names = {n for n, _ in names}
        if len(distinct_names) > 1:
            layout.notes.append(f'wire {page}/{group}: conflicting NET declarations')
        net = names[0][0] if len(distinct_names) == 1 else ''
        for run in runs:
            layout.wires.append(WireRun(group, net, run, page))

    layout.sheets = _sheet_declarations(split, pages)
    if len(pages) == 1:
        sheet = layout.sheets[pages[0]]
        layout.sheet_attrs = dict(sheet.attrs)
        layout.sheet_origin = sheet.origin
    else:
        layout.notes.append('select a single page for sheet geometry')
    for page, sheet in layout.sheets.items():
        if sheet.status != 'declared':
            layout.notes.append(f'sheet {page}: {sheet.status}')
    return layout


def sheet_attrs_from_bodies(bodies: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    """The sheet symbol's declared geometry, from one home of ATTR bodies.

    The one reading of :data:`_SHEET_ATTR_KEYS`, shared by
    :func:`collect_page_layout` (which has the bodies a *file* parse produced)
    and :func:`sheet_attrs_from_text` (which has the bodies a *document source*
    produced, 533) — so a page read off the editor cannot answer a different
    sheet than the same page read off disk.
    """
    attrs: dict[str, str] = {}
    for body in bodies:
        key = str(body.get("key") or "")
        if key in _SHEET_ATTR_KEYS:
            value = body.get("value")
            if value is not None:
                attrs[key] = str(value)
    return attrs


def _sheet_pages(records: list[Any]) -> list[str]:
    return [page for page, r in _records_with_page(records)
            if r.type == 'DOCHEAD' and (r.body or {}).get('docType') == 'SCH_PAGE']


def _sheet_declarations(split: _PageSplit, pages: list[str]) -> dict[str, SheetDeclaration]:
    result = {}
    for page in pages:
        instances = [i for i in split.instances if i.page == page]
        frames = [i for i in instances if not i.attrs.get('Designator', '').strip() and
                  (i.z_index is None or i.attrs.get('Width') or i.attrs.get('Height'))]
        declared = SheetDeclaration('missing')
        result[page] = declared
        homes: dict[str, list[dict[str, Any]]] = {'loose': [], 'attached': []}
        parents: set[str] = set()
        values: dict[str, set[str]] = {}
        for sheet, owner, body in split.sheet_fields:
            if sheet != page or (owner is not None and owner not in frames):
                continue
            home = 'attached' if owner is not None else 'loose'
            parent = owner.record_id if owner else str(body.get('parentId') or '')
            key = str(body['key'])
            value = body.get('value')
            if value is None:
                continue
            if parent and key in ('Width', 'Height'):
                parents.add(parent)
            homes[home].append(body)
            values.setdefault(key, set()).add(str(value))
            declared.declarations.append((home, parent, key, str(value)))
        declared.loose = sheet_attrs_from_bodies(homes['loose'])
        declared.attached = sheet_attrs_from_bodies(homes['attached'])
        if len(frames) > 1 or len(parents) > 1 or pages.count(page) > 1:
            declared.status = 'multiple'
            continue
        if frames:
            declared.origin = _round_point(frames[0].x, frames[0].y)
            declared.frame_id = frames[0].record_id
        if (any(len(choices) > 1 for choices in values.values()) or
                ('Size' in values and 'Page Size' in values and values['Size'] != values['Page Size'])):
            declared.status = 'conflict'
            continue
        if not any({'Width', 'Height'} <= attrs.keys()
                   for attrs in (declared.attached, declared.loose)):
            declared.status = 'incomplete' if values else 'missing'
            continue
        attrs = {**declared.loose, **declared.attached}
        try:
            dimensions = [float(attrs[k]) for k in ('Width', 'Height')]
        except ValueError:
            dimensions = []
        if not dimensions or any(not math.isfinite(v) or v <= 0 for v in dimensions):
            declared.status = 'invalid'
            continue
        declared.status = 'declared'
        declared.attrs = attrs
    return result


def sheet_declarations_from_text(text: str) -> dict[str, SheetDeclaration]:
    """Return per-page declarations and raw evidence, including conflicts."""
    records = _iter_schematic_records(text, ParseStats(source='<document source>'))
    return _sheet_declarations(_split_page(records), _sheet_pages(records))


def sheet_attrs_from_text(text: str) -> dict[str, str]:
    """A page's declared sheet geometry, from a record stream as **text**.

    The stream `sys.get_document_source` hands back (533) is the active
    document's own ``||``-separated records, the same shape an ``.epru`` entry
    inside an ``.epro2`` has — so the reader is the file reader over a string:
    :func:`_iter_schematic_records` then :func:`_split_page`, and then the sheet
    keys out of both homes of ATTRs. Nothing here reads connectivity; a
    caller that wants those has the file paths.

    An empty or unreadable stream returns ``{}``, which a caller must read as
    "this page stated nothing", never as "this page is A4".

    **Two homes, because the host writes them in two.** A file parse leaves the
    sheet attrs *loose* (that is what :func:`collect_page_layout` has always
    read); the live document source returned by `sys.get_document_source`
    attaches them to the sheet symbol's own **instance** instead — measured
    2026-10-21 on `test`'s page `f575d25746aca408`, where every sheet key came
    back under the instance whose ``Symbol`` is ``24bca7036f446d3c``. So both
    are read. At least one home must state both dimensions; a conflicting or
    incomplete sheet cannot supply geometry. Use sheet_declarations_from_text
    for per-page diagnostics. An ordinary part's ``Size`` isn't a page size.
    """
    sheets = sheet_declarations_from_text(text)
    return next(iter(sheets.values())).attrs if len(sheets) == 1 else {}


def collect_symbol_bodies(path: str | Path) -> dict[str, tuple[float, float, float, float]]:
    """SYMBOL document uuid -> **measured** drawn extent, symbol-local.

    The drawn symbol is real geometry in the library: a ``RECT`` for an IC
    body (measured: CH340G declares ``(-30, 45) -> (30, -45)``, the crystal
    ``(-20, 20) -> (20, -20)``) and ``POLY``/``CIRCLE`` for passives and
    indicators (a 0402 capacitor draws its plates and leads as four POLYs).
    The union of those records is the box a human sees.

    ``PIN`` records are deliberately *not* part of it: a pin is a connection
    point, and an IC's pin leads run well outside its body — bounding by pin
    extents instead makes the human's own decoupling capacitors "overlap" the
    chip they decouple (measured: 19 false ``BOX_OVERLAP`` rows on the golden
    page with a pin-extent box, none with the drawn extent).

    Coordinates are symbol-local, y up, exactly like
    :func:`collect_symbol_defs`. Read through :func:`collect_symbol_details`,
    which is the one parse all three answers come from.
    """
    return {
        uuid: detail.body
        for uuid, detail in collect_symbol_details(path).items()
        if detail.body is not None
    }
