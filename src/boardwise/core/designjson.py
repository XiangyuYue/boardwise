"""The canonical PCB connectivity model: one batch, one process (621D3).

:mod:`boardwise.parsers.epro2_model` has always built a
:class:`~boardwise.core.model.DesignModel` out of four things Python had
already read: one :class:`~boardwise.parsers.epru.PcbContext` (placements,
pads, the per-pin net projection, the device join) and three library tables
(DEVICE metadata, FOOTPRINT titles, SYMBOL pin names). 621D3 moves the
**assembly** of that model — the props/value/footprint join, ``_group_pins``,
the natural pin order, the reverse-built net list, the designator fold — to the
Rust core, and this module is the seam. What Python still reads is the
container, the record framing and those three library tables: this is a
connectivity slice, not a claim that the library parsers were migrated.

**The documents are closed.** The request is
``boardwise.canonical-model-input/1`` with ``domain="pcb-connectivity"``; a
document carries ``queryId`` / ``identity`` / ``connectivity``, and
``connectivity`` carries ``project`` plus the six tables (``placements``,
``pads``, ``padNets``, ``devices``, ``footprints``, ``symbols``) and nothing
else. The answer is ``boardwise.canonical-model/1`` with the same domain; a
result carries ``queryId`` / ``identity`` / ``design``, and ``design`` carries
exactly eight fields. A field this module does not know is a refusal, not a
value to ignore.

**What the answer may not say.** ``duplicateDesignators`` is ``[]``,
``crossPageDesignators`` / ``unprovenNets`` / ``unprovenReasons`` are ``{}``
and ``pinWires`` is ``null`` — the PCB single-document reading states none of
them, and a backend that fills one in is claiming a measurement it did not
take. The same eight-field contract keeps ``role`` / ``block`` at ``null`` and
``raw`` at ``{"project": <the request's own project>}``, so the project travels
back **value for value** and no source or version key is invented on the way.

**One process per batch, never one per board.** A batch carries at most
:data:`MAX_DOCUMENTS` documents, :data:`MAX_WORK_ITEMS` work items in total,
:data:`MAX_INPUT_BYTES` of request and :data:`PROCESS_TIMEOUT_S` seconds of
process; over any of them the batch is refused **whole**. Work items are
placements + pads + pad-nets + devices + footprints + every symbol pin-name
entry, computed here *before* the batch is serialised, because a 64 MiB
document is not the only way to ask too much. An empty batch returns without
starting a process at all.

**The process discipline is ``core.reviewmath``'s,** and the identity type is
:class:`~boardwise.core.modeljson.Identity` — this module owns no mode switch,
no binary discovery, no runner and no environment variable of its own. The
``off`` / ``require`` decision, the named refusals of a missing binary, a
timeout, a non-zero exit, stderr and bad JSON are the ones every other
``boardwise-cli model`` caller already gets, and there is **no fallback**: a
caller that asked for Rust never receives a silently-Python board. 621E2:
``auto`` is not this module's decision either — it is
:func:`boardwise.core.reviewmath.rust_or_python` at the caller
(:func:`boardwise.parsers.epro2_model.build_design_model`, through
:mod:`boardwise.core.boardjson`), whose Python half is a whole build from zero.

**What this module does not know.** No record framing, no pad geometry, no
rule, no rule's judgement: which placement becomes which row is
``parsers/epro2_model``'s projection, and what the assembled board *means*
stays with ``engines.review`` / ``core.architecture``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from boardwise.core import reviewmath
from boardwise.core.model import Component, DesignModel, Net, Pin
from boardwise.core.modeljson import Identity

#: The request document's tag (D2's, reused: one root schema, one domain tag).
INPUT_SCHEMA = "boardwise.canonical-model-input/1"
#: The answer document's tag.
OUTPUT_SCHEMA = "boardwise.canonical-model/1"
#: The domain this batch carries; the declarations domain is a different one.
DOMAIN = "pcb-connectivity"
#: The ``boardwise-cli`` subcommand that answers it.
COMMAND = "model"
#: The ``queryId`` one PCB document asks under. A batch is one document, so the
#: id names the *board*, not a position.
QUERY_ID = "pcb0"

#: At most this many documents in one batch (§2).
MAX_DOCUMENTS = 4096
#: At most this many work items in one batch, all documents together (§2).
MAX_WORK_ITEMS = 262144
#: At most this many request bytes (§2).
MAX_INPUT_BYTES = 64 * 1024 * 1024
#: How long one batch may take before it is refused (§2).
PROCESS_TIMEOUT_S = 60.0

_ROOT_FIELDS = frozenset({"schema", "domain", "documents"})
_DOCUMENT_FIELDS = frozenset({"queryId", "identity", "connectivity"})
_IDENTITY_FIELDS = frozenset({"source", "boardUuid", "title", "editVersion"})
_CONNECTIVITY_FIELDS = frozenset(
    {
        "project",
        "placements",
        "pads",
        "padNets",
        "devices",
        "footprints",
        "symbols",
    }
)
_PLACEMENT_FIELDS = frozenset({"id", "designator", "footprint", "deviceId", "attrs"})
_PAD_FIELDS = frozenset({"componentId", "pinNumber", "net"})

_ANSWER_FIELDS = frozenset({"schema", "domain", "results"})
_RESULT_FIELDS = frozenset({"queryId", "identity", "design"})
_DESIGN_FIELDS = frozenset(
    {
        "components",
        "nets",
        "raw",
        "duplicateDesignators",
        "crossPageDesignators",
        "unprovenNets",
        "unprovenReasons",
        "pinWires",
    }
)
_COMPONENT_FIELDS = frozenset(
    {
        "uid",
        "designator",
        "value",
        "footprint",
        "lcscPart",
        "manufacturer",
        "mpn",
        "datasheet",
        "props",
        "pins",
        "role",
        "block",
    }
)
_PIN_FIELDS = frozenset({"number", "name", "net"})
_NET_FIELDS = frozenset({"name", "pins"})
_RAW_FIELDS = frozenset({"project"})


class DesignContractError(reviewmath.ReviewMathBackendError):
    """A document or an answer that is outside the canonical connectivity contract.

    A :class:`~boardwise.core.reviewmath.ReviewMathBackendError` because it is
    always a statement about the request or the environment — never a bug to
    swallow: the caller asked for the Rust assembly and did not get one.
    """


@dataclass(frozen=True)
class Placement:
    """One ``PcbContext`` placement, as the request states it (§2).

    ``designator`` is what the board shows and ``id`` is what the context keys
    on; a placement that names no designator travels with the id in both
    positions, because that is the fallback the Python loop applied.
    """

    id: str
    designator: str | None
    footprint: str | None
    device_id: str
    attrs: Mapping[str, object]


@dataclass(frozen=True)
class Pad:
    """One pad or one ``PAD_NET`` pin: the same three fields, one meaning.

    ``net`` is ``None`` for 「未连接」 — an empty name is never invented to say
    the same thing.
    """

    component_id: str
    pin_number: str
    net: str | None


@dataclass(frozen=True)
class Device:
    """One DEVICE document's library metadata: its title and its attributes."""

    title: str
    attributes: Mapping[str, object]


@dataclass(frozen=True)
class Connectivity:
    """What one PCB document's connectivity is assembled from (§2).

    Every table keeps the order the ``PcbContext`` and the three library reads
    produced: the projections behind them are not re-sorted, and the answer is
    read in the same order, because 「首次位置、最后值」 is decided by it.
    """

    project: Mapping[str, object]
    placements: tuple[Placement, ...] = ()
    pads: tuple[Pad, ...] = ()
    pad_nets: tuple[Pad, ...] = ()
    devices: Mapping[str, Device] = field(default_factory=dict)
    footprints: Mapping[str, str] = field(default_factory=dict)
    symbols: Mapping[str, Mapping[str, str]] = field(default_factory=dict)


@dataclass(frozen=True)
class Query:
    """One document of a batch: its identity and its connectivity (§2)."""

    query_id: str
    identity: Identity
    connectivity: Connectivity


def _refuse(where: str, detail: str) -> DesignContractError:
    return DesignContractError(f"{where}: {detail}")


def _object(value: object, where: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise _refuse(where, f"is {type(value).__name__}, not an object")
    return value


def _string(value: object, where: str) -> str:
    if not isinstance(value, str):
        raise _refuse(where, f"is {type(value).__name__}, not a string")
    return value


def _nullable_string(value: object, where: str) -> str | None:
    return None if value is None else _string(value, where)


def _text_table(value: object, where: str) -> dict[str, str]:
    table = _object(value, where)
    out: dict[str, str] = {}
    for key, item in table.items():
        name = _string(key, f"{where} key")
        out[name] = _string(item, f"{where}[{name!r}]")
    return out


def _pad_tables(items: object, where: str) -> tuple[Pad, ...]:
    if not isinstance(items, (list, tuple)):
        raise _refuse(where, f"is {type(items).__name__}, not an array")
    out: list[Pad] = []
    for index, item in enumerate(items):
        spot = f"{where}[{index}]"
        if not isinstance(item, Pad):
            raise _refuse(spot, "is not a Pad")
        net = _nullable_string(item.net, f"{spot}.net")
        if net == "":
            raise _refuse(
                f"{spot}.net",
                "is empty; an unconnected pin is null, and an empty name would "
                "be a net called nothing",
            )
        out.append(
            Pad(
                component_id=_string(item.component_id, f"{spot}.componentId"),
                pin_number=_string(item.pin_number, f"{spot}.pinNumber"),
                net=net,
            )
        )
    return tuple(out)


def _work_items(connectivity: Connectivity) -> int:
    """The batch work items, counted the way §2 defines them.

    The three library tables count as items **themselves** — a document that
    names a million symbols with no pin in them is still a batch over the
    limit — and every ``symbols`` entry adds its own pin-name count on top.
    """
    return (
        len(connectivity.placements)
        + len(connectivity.pads)
        + len(connectivity.pad_nets)
        + len(connectivity.devices)
        + len(connectivity.footprints)
        + len(connectivity.symbols)
        + sum(len(table) for table in connectivity.symbols.values())
    )


def query(
    query_id: str,
    identity: Identity,
    connectivity: Connectivity,
) -> Query:
    """One document of a batch, checked against the request contract (§2).

    A projection that cannot be expressed — a placement id that is not a
    string, a pad net that is neither a name nor ``null``, a device table whose
    value is not a ``{title, attributes}`` object, a symbol table with a
    non-string pin name — is refused here rather than serialised and
    half-answered. What is **not** checked is the business reading: an empty
    library table is a board with no library, not an error.
    """
    if not isinstance(query_id, str) or not query_id:
        raise _refuse(
            "a canonical-connectivity document", f"queryId {query_id!r} is not a non-empty string"
        )
    if not isinstance(identity, Identity):
        raise _refuse(f"document {query_id!r}", "identity is not an Identity")
    for name, value in (("source", identity.source), ("boardUuid", identity.board_uuid)):
        if not isinstance(value, str):
            raise _refuse(f"document {query_id!r} identity", f"{name} {value!r} is not a string")
    for name, value in (("title", identity.title), ("editVersion", identity.edit_version)):
        if value is not None and not isinstance(value, str):
            raise _refuse(
                f"document {query_id!r} identity",
                f"{name} {value!r} is neither a string nor null",
            )
    if not isinstance(connectivity, Connectivity):
        raise _refuse(f"document {query_id!r}", "connectivity is not a Connectivity")

    where = f"document {query_id!r} connectivity"
    project = _object(connectivity.project, f"{where}.project")

    placements: list[Placement] = []
    for index, item in enumerate(connectivity.placements):
        spot = f"{where}.placements[{index}]"
        if not isinstance(item, Placement):
            raise _refuse(spot, "is not a Placement")
        placements.append(
            Placement(
                id=_string(item.id, f"{spot}.id"),
                designator=_nullable_string(item.designator, f"{spot}.designator"),
                footprint=_nullable_string(item.footprint, f"{spot}.footprint"),
                device_id=_string(item.device_id, f"{spot}.deviceId"),
                attrs=_object(item.attrs, f"{spot}.attrs"),
            )
        )

    devices: dict[str, Device] = {}
    for key, item in _object(connectivity.devices, f"{where}.devices").items():
        uuid = _string(key, f"{where}.devices key")
        if not isinstance(item, Device):
            raise _refuse(f"{where}.devices[{uuid!r}]", "is not a Device")
        devices[uuid] = Device(
            title=_string(item.title, f"{where}.devices[{uuid!r}].title"),
            attributes=_object(item.attributes, f"{where}.devices[{uuid!r}].attributes"),
        )

    symbols: dict[str, dict[str, str]] = {}
    for key, table in _object(connectivity.symbols, f"{where}.symbols").items():
        uuid = _string(key, f"{where}.symbols key")
        symbols[uuid] = _text_table(table, f"{where}.symbols[{uuid!r}]")

    checked = Connectivity(
        project=project,
        placements=tuple(placements),
        pads=_pad_tables(connectivity.pads, f"{where}.pads"),
        pad_nets=_pad_tables(connectivity.pad_nets, f"{where}.padNets"),
        devices=devices,
        footprints=_text_table(connectivity.footprints, f"{where}.footprints"),
        symbols=symbols,
    )
    return Query(query_id=query_id, identity=identity, connectivity=checked)


def _document(queries: Sequence[Query]) -> dict[str, object]:
    documents = []
    for item in queries:
        connectivity = item.connectivity
        documents.append(
            {
                "queryId": item.query_id,
                "identity": item.identity.as_json(),
                "connectivity": {
                    "project": dict(connectivity.project),
                    "placements": [
                        {
                            "id": placement.id,
                            "designator": placement.designator,
                            "footprint": placement.footprint,
                            "deviceId": placement.device_id,
                            "attrs": dict(placement.attrs),
                        }
                        for placement in connectivity.placements
                    ],
                    "pads": [
                        {
                            "componentId": pad.component_id,
                            "pinNumber": pad.pin_number,
                            "net": pad.net,
                        }
                        for pad in connectivity.pads
                    ],
                    "padNets": [
                        {
                            "componentId": pad.component_id,
                            "pinNumber": pad.pin_number,
                            "net": pad.net,
                        }
                        for pad in connectivity.pad_nets
                    ],
                    "devices": {
                        uuid: {"title": device.title, "attributes": dict(device.attributes)}
                        for uuid, device in connectivity.devices.items()
                    },
                    "footprints": dict(connectivity.footprints),
                    "symbols": {
                        uuid: dict(table) for uuid, table in connectivity.symbols.items()
                    },
                },
            }
        )
    return {"schema": INPUT_SCHEMA, "domain": DOMAIN, "documents": documents}


def connect(
    queries: Iterable[Query], *, environ: object | None = None
) -> list[DesignModel]:
    """Ask ``boardwise-cli model`` one batch, in **one** process (§4).

    ``queries`` are the batch's documents, in the order the caller wants them
    back; one :class:`~boardwise.core.model.DesignModel` comes back per
    document, in that same order. An empty batch starts no process and answers
    no model. Everything else about the process is
    :func:`~boardwise.core.reviewmath.run_document`'s.
    """
    items = list(queries)
    if not items:
        return []
    total = sum(_work_items(item.connectivity) for item in items)
    if total > MAX_WORK_ITEMS:
        raise _refuse(
            "a canonical-connectivity batch",
            f"carries at most {MAX_WORK_ITEMS} work items, got {total}; the batch "
            "is refused whole rather than truncated",
        )
    answer = reviewmath.run_document(
        _document(items),
        command=COMMAND,
        environ=environ,
        item_ids=[item.query_id for item in items],
        max_items=MAX_DOCUMENTS,
        max_input_bytes=MAX_INPUT_BYTES,
        timeout=PROCESS_TIMEOUT_S,
    )
    return _designs_of(answer, items)


# --------------------------------------------------------------------------
# reading the answer
# --------------------------------------------------------------------------


def _closed(value: object, fields: frozenset[str], where: str) -> Mapping[str, object]:
    """``value`` as an object carrying exactly ``fields`` and nothing else."""
    if not isinstance(value, Mapping):
        raise _refuse(where, f"is {type(value).__name__}, not an object")
    keys = set(value)
    missing = sorted(fields - keys)
    if missing:
        raise _refuse(where, f"is missing {', '.join(missing)}")
    extra = sorted(str(key) for key in keys - fields)
    if extra:
        raise _refuse(where, f"carries the unknown field(s) {', '.join(extra)}")
    return value


def _array(value: object, where: str) -> list[object]:
    if not isinstance(value, list):
        raise _refuse(where, f"is {type(value).__name__}, not an array")
    return value


def _identity_of(value: object, where: str) -> Identity:
    fields = _closed(value, _IDENTITY_FIELDS, where)
    return Identity(
        source=_string(fields["source"], f"{where}.source"),
        board_uuid=_string(fields["boardUuid"], f"{where}.boardUuid"),
        title=_nullable_string(fields["title"], f"{where}.title"),
        edit_version=_nullable_string(fields["editVersion"], f"{where}.editVersion"),
    )


def _empty_provenance(fields: Mapping[str, object], where: str) -> None:
    """The five provenance fields must be the PCB reading's own empty answer (§3).

    A non-empty list, a single entry in one of the three maps, or a
    ``pinWires`` object is the answer stating a measurement this slice did not
    take — 「未证明」 dressed as 「已证明」 — so it is refused rather than
    carried into a ``DesignModel`` whose consumers read exactly those fields.
    """
    duplicates = _array(fields["duplicateDesignators"], f"{where}.duplicateDesignators")
    if duplicates:
        raise _refuse(
            f"{where}.duplicateDesignators",
            f"carries {duplicates!r}; the PCB single-document reading reports "
            "duplicate designators as an empty list and this slice does not add warners",
        )
    for key in ("crossPageDesignators", "unprovenNets", "unprovenReasons"):
        table = _object(fields[key], f"{where}.{key}")
        if table:
            raise _refuse(
                f"{where}.{key}",
                f"carries {sorted(str(name) for name in table)}; this domain "
                "states no cross-page, unproven or reason entry",
            )
    if fields["pinWires"] is not None:
        raise _refuse(
            f"{where}.pinWires",
            "is not null; a PCB connectivity answer has no drawing to place a pin on",
        )


def _raw_of(value: object, where: str, asked: Connectivity) -> dict[str, object]:
    fields = _closed(value, _RAW_FIELDS, where)
    project = fields["project"]
    if not isinstance(project, Mapping):
        raise _refuse(f"{where}.project", f"is {type(project).__name__}, not an object")
    if project != asked.project:
        raise _refuse(
            f"{where}.project",
            "is not the request's own project object; the project travels back "
            "value for value and this answer carries a different one",
        )
    return {"project": dict(project)}


def _pins_of(value: object, where: str) -> list[Pin]:
    pins: list[Pin] = []
    for index, row in enumerate(_array(value, where)):
        spot = f"{where}[{index}]"
        fields = _closed(row, _PIN_FIELDS, spot)
        net = _nullable_string(fields["net"], f"{spot}.net")
        if net == "":
            raise _refuse(
                f"{spot}.net",
                "is empty; an unconnected pin is null, and an empty name would "
                "be a net called nothing",
            )
        pins.append(
            Pin(
                number=_string(fields["number"], f"{spot}.number"),
                name=_string(fields["name"], f"{spot}.name"),
                net=net,
            )
        )
    return pins


def _component_row(value: object, where: str) -> Component:
    fields = _closed(value, _COMPONENT_FIELDS, where)
    for key in ("role", "block"):
        if fields[key] is not None:
            raise _refuse(
                f"{where}.{key}",
                f"is {fields[key]!r}; stage-2 intent metadata is unpopulated on "
                "every PCB model and this domain carries both as null",
            )
    props = _object(fields["props"], f"{where}.props")
    return Component(
        uid=_string(fields["uid"], f"{where}.uid"),
        designator=_string(fields["designator"], f"{where}.designator"),
        value=_string(fields["value"], f"{where}.value"),
        footprint=_string(fields["footprint"], f"{where}.footprint"),
        lcsc_part=_string(fields["lcscPart"], f"{where}.lcscPart"),
        manufacturer=_string(fields["manufacturer"], f"{where}.manufacturer"),
        mpn=_string(fields["mpn"], f"{where}.mpn"),
        datasheet=_string(fields["datasheet"], f"{where}.datasheet"),
        props=dict(props),
        pins=_pins_of(fields["pins"], f"{where}.pins"),
    )


def _net_row(value: object, where: str) -> Net:
    fields = _closed(value, _NET_FIELDS, where)
    name = _string(fields["name"], f"{where}.name")
    if not name:
        raise _refuse(f"{where}.name", "is empty; a net with no name states no connectivity")
    pins: list[tuple[str, str]] = []
    for index, pair in enumerate(_array(fields["pins"], f"{where}.pins")):
        spot = f"{where}.pins[{index}]"
        if not isinstance(pair, list) or len(pair) != 2:
            raise _refuse(spot, f"is {pair!r}, not a [designator, pinNumber] pair")
        pins.append(
            (
                _string(pair[0], f"{spot}[0]"),
                _string(pair[1], f"{spot}[1]"),
            )
        )
    return Net(name=name, pins=pins)


def _design_of(value: object, where: str, asked: Connectivity) -> DesignModel:
    fields = _closed(value, _DESIGN_FIELDS, where)
    _empty_provenance(fields, where)

    components: dict[str, Component] = {}
    for index, row in enumerate(_array(fields["components"], f"{where}.components")):
        component = _component_row(row, f"{where}.components[{index}]")
        # «首次位置、最后组件» is the **producer's** fold: the backend collapses a
        # repeated designator before answering, so two rows under one name are
        # the answer disagreeing with its own contract. Folding them again here
        # would silently accept a board whose component list was not folded.
        if component.designator in components:
            raise _refuse(
                f"{where}.components[{index}].designator",
                f"repeats {component.designator!r}; a repeated designator is "
                "folded into one component before the answer is written",
            )
        components[component.designator] = component

    nets: dict[str, Net] = {}
    for index, row in enumerate(_array(fields["nets"], f"{where}.nets")):
        net = _net_row(row, f"{where}.nets[{index}]")
        if net.name in nets:
            raise _refuse(
                f"{where}.nets[{index}].name",
                f"repeats {net.name!r}; one net name is one net row",
            )
        nets[net.name] = net

    return DesignModel(
        components=components,
        nets=nets,
        raw=_raw_of(fields["raw"], f"{where}.raw", asked),
    )


def decode_result(
    result: object, asked: Query, *, where: str = "result"
) -> DesignModel:
    """One already-batched answer's result, rebuilt against the document that asked.

    This is the **public** single-result entry (621D4 §5): the batch reader
    below and :mod:`boardwise.core.libraryjson` both rebuild a ``DesignModel``
    through it, so the closed eight-field design, the empty provenance, the
    repeated designator / net refusals and the ``project`` echo are one
    implementation rather than one per domain. ``where`` only names the
    position in the refusal message, so a batch can say 「result 3」 while a
    single-document caller says 「result」.
    """
    fields = _closed(result, _RESULT_FIELDS, where)
    if fields["queryId"] != asked.query_id:
        raise _refuse(
            f"{where}.queryId",
            f"is {fields['queryId']!r}; the batch asked {asked.query_id!r} at "
            "this position and answers are read in request order",
        )
    identity = _identity_of(fields["identity"], f"{where}.identity")
    if identity != asked.identity:
        raise _refuse(
            f"{where}.identity",
            f"is {identity.as_json()!r}; the document asked "
            f"{asked.identity.as_json()!r}, and a board answered under another "
            "identity is another board",
        )
    return _design_of(fields["design"], f"{where}.design", asked.connectivity)


def _designs_of(answer: object, queries: Sequence[Query]) -> list[DesignModel]:
    """The batch's models, in request order, against the request itself."""
    root = _closed(answer, _ANSWER_FIELDS, "the canonical-connectivity answer")
    if root["schema"] != OUTPUT_SCHEMA:
        raise _refuse(
            "the canonical-connectivity answer",
            f"schema is {root['schema']!r}, not {OUTPUT_SCHEMA!r}",
        )
    if root["domain"] != DOMAIN:
        raise _refuse(
            "the canonical-connectivity answer",
            f"domain is {root['domain']!r}, not {DOMAIN!r}",
        )
    results = _array(root["results"], "the canonical-connectivity answer.results")
    if len(results) != len(queries):
        raise _refuse(
            "the canonical-connectivity answer",
            f"carries {len(results)} result(s) for {len(queries)} document(s)",
        )
    out: list[DesignModel] = []
    for index, (result, asked) in enumerate(zip(results, queries)):
        out.append(decode_result(result, asked, where=f"result {index}"))
    return out


__all__ = [
    "COMMAND",
    "Connectivity",
    "DOMAIN",
    "DesignContractError",
    "Device",
    "INPUT_SCHEMA",
    "Identity",
    "MAX_DOCUMENTS",
    "MAX_INPUT_BYTES",
    "MAX_WORK_ITEMS",
    "OUTPUT_SCHEMA",
    "PROCESS_TIMEOUT_S",
    "Pad",
    "Placement",
    "QUERY_ID",
    "Query",
    "connect",
    "decode_result",
    "query",
]
