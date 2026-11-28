"""The raw PCB library and the board it names: one batch, one process (621D4).

621D3 assembled a :class:`~boardwise.core.model.DesignModel` in Rust from three
library tables **Python had already read** (``DEVICE`` metadata, ``FOOTPRINT``
titles, ``SYMBOL`` pin names). This module closes that last Python read: a
``pcb-design`` batch carries the ``PcbContext`` tables *and* the raw
``DEVICE`` / ``FOOTPRINT`` / ``SYMBOL`` documents, and the backend answers both
the canonical library and the design assembled **from that same library** — one
process, and therefore one set of facts for the public library API and for
:func:`~boardwise.parsers.epro2_model.build_design_model`.

**Why one batch and not three.** A declarations batch, then a library batch,
then a connectivity batch would be three processes per PCB document and, worse,
two readings of the library (the one that answered and the one Python still
held). The contract here is one document in, one document out, with
``library`` and ``design`` side by side so neither can be computed from a
different table.

**The documents are closed.** The request is
``boardwise.canonical-model-input/1`` with ``domain="pcb-design"``; a document
carries ``queryId`` / ``identity`` / ``designInput``, and ``designInput``
carries ``project``, the three ``PcbContext`` tables and ``libraryDocuments``.
A library document carries ``docType`` / ``uuid`` / ``records``; a record
carries ``type`` / ``id`` / ``body`` and nothing else. The answer is
``boardwise.canonical-model/1`` with the same domain: a result carries
``queryId`` / ``identity`` / ``library`` / ``design``.

**The library is read, not re-read.** ``devices`` / ``footprints`` /
``symbols`` travel in the order the source documents were written, because
「首次位置、最后值」 is decided by it: the backend folds ``last-META`` /
``last-document`` wins for ``DEVICE`` and ``FOOTPRINT``, and for ``SYMBOL``
the two-phase ``parentId`` attribution. This module does **not** implement any
of that — that would be the second reading the batch exists to avoid. It
validates the library's *shape* and then rebuilds the ``DesignModel`` through
:func:`boardwise.core.designjson.decode_result`, so there is one design
validator in the package, not two.

**No process discipline of its own.** The mode switch, the binary, the timeout
and the named refusals of a missing binary / non-zero exit / stderr / bad JSON
are :func:`~boardwise.core.reviewmath.run_document`'s, exactly as they are for
:mod:`boardwise.core.designjson`. The identity type is
:class:`~boardwise.core.modeljson.Identity`, and the ``Connectivity`` /
``Placement`` / ``Pad`` / ``Device`` dataclasses are D3's — a second copy of
any of them would be a second vocabulary for the same board.

**621E2 — the switch is the caller's.** ``auto`` is decided where both halves exist
(:func:`boardwise.parsers.epro2_model._rust_library`, over
:func:`boardwise.core.reviewmath.rust_or_python`), whose Python half is the
DEVICE / FOOTPRINT / SYMBOL walks in that module; nothing here answers half a
library, and nothing here falls back.

**621D5 — the same answer over the raw lines.** ``pcb-design`` carries decoded
``{type,id,body}`` records, which cost Python an object per record, a JSON encode
of each, and the backend a decode of each. :data:`STREAM_DOMAIN`
(``pcb-design-stream``) carries the **original record line** of every surviving
record instead. The document set, the consistency decisions and the board tables
are identical — the only difference is how a record's body crosses the seam — so
the request builders, the limits and the answer decoder are shared
(:func:`_connectivity_json`, :func:`_libraries_of` with a ``domain``), and the
answer shape is one: ``pcb-design-stream`` results are read by D4's decoder.
Two decoders for one answer would be the second reading this batch exists to
avoid, in the other direction.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from boardwise.core import designjson, reviewmath
from boardwise.core.designjson import Connectivity, Device
from boardwise.core.model import DesignModel
from boardwise.core.modeljson import Identity

#: The request document's tag (D2's and D3's, reused: one root schema, one
#: domain tag — the ``domain`` string is what picks the projection).
INPUT_SCHEMA = "boardwise.canonical-model-input/1"
#: The answer document's tag.
OUTPUT_SCHEMA = "boardwise.canonical-model/1"
#: The domain this batch carries: library **and** design in one answer.
DOMAIN = "pcb-design"
#: 621D5's domain: the same answer, asked with the surviving EPRU record **lines**
#: instead of ``{type,id,body}`` objects. One answer shape, two transports.
STREAM_DOMAIN = "pcb-design-stream"
#: The ``boardwise-cli`` subcommand that answers it.
COMMAND = "model"
#: The ``queryId`` one PCB document asks under.
QUERY_ID = "pcb0"

#: At most this many documents in one batch (§2).
MAX_DOCUMENTS = 4096
#: At most this many work items in one batch, all documents together (§2).
MAX_WORK_ITEMS = 262144
#: At most this many request bytes (§2).
MAX_INPUT_BYTES = 64 * 1024 * 1024
#: How long one batch may take before it is refused (§2).
PROCESS_TIMEOUT_S = 60.0

#: The three document types a ``libraryDocuments`` array may carry, in the
#: order the request states them (the source's own document order is what the
#: caller passes; this tuple is only the membership test).
LIBRARY_DOC_TYPES = ("DEVICE", "FOOTPRINT", "SYMBOL")

#: ``DOCHEAD`` splits documents in the record stream; it is not a record of
#: one and never travels in a batch.
_DOC_HEAD = "DOCHEAD"

_ROOT_FIELDS = frozenset({"schema", "domain", "documents"})
_DOCUMENT_FIELDS = frozenset({"queryId", "identity", "designInput"})
_DESIGN_INPUT_FIELDS = frozenset(
    {"project", "placements", "pads", "padNets", "libraryDocuments"}
)
_LIBRARY_DOCUMENT_FIELDS = frozenset({"docType", "uuid", "records"})
_RECORD_FIELDS = frozenset({"type", "id", "body"})

_ANSWER_FIELDS = frozenset({"schema", "domain", "results"})
_RESULT_FIELDS = frozenset({"queryId", "identity", "library", "design"})
_LIBRARY_FIELDS = frozenset({"devices", "footprints", "symbols"})
_DEVICE_FIELDS = frozenset({"title", "attributes"})


class LibraryContractError(designjson.DesignContractError):
    """A document or an answer that is outside the canonical library contract.

    A :class:`~boardwise.core.designjson.DesignContractError` because it is the
    same ``boardwise-cli model`` seam and the same statement — the caller asked
    for the Rust library and the Rust board, and did not get one. A caller that
    catches D3's error therefore catches D4's too.
    """


@dataclass(frozen=True)
class Record:
    """One raw record of a ``DEVICE`` / ``FOOTPRINT`` / ``SYMBOL`` document.

    ``id`` is ``None`` when the record states none and ``body`` is always an
    object: a record with no body is not a record this batch carries (§2), and
    the projection that drops it is the parser's, not this module's.
    """

    type: str
    id: str | None
    body: Mapping[str, object]


@dataclass(frozen=True)
class LibraryDocument:
    """One source library document: its type, its uuid and its records (§2).

    ``uuid`` is ``None`` only where the source states none, and an empty
    string is a legal key: this layer relays the id, it does not decide what a
    missing or empty one excludes. That decision is the backend's
    (``DEVICE`` / ``FOOTPRINT`` skip a null id, ``SYMBOL`` skips any falsy one),
    so a file ``off`` quietly skips is skipped on both paths rather than
    refused on one of them.
    """

    doc_type: str
    uuid: str | None
    records: tuple[Record, ...] = ()


@dataclass(frozen=True)
class Query:
    """One document of a batch: its identity, its tables and its library (§2)."""

    query_id: str
    identity: Identity
    connectivity: Connectivity
    library: tuple[LibraryDocument, ...] = ()


@dataclass(frozen=True)
class Library:
    """What one batch answered, both halves of it (§4).

    ``devices`` / ``footprints`` / ``symbols`` are the canonical library — the
    public library API's reading — and ``model`` is the board assembled from
    **that** library. They are one object because they were one answer.
    """

    devices: Mapping[str, Device] = field(default_factory=dict)
    footprints: Mapping[str, str] = field(default_factory=dict)
    symbols: Mapping[str, Mapping[str, str]] = field(default_factory=dict)
    model: DesignModel = field(default_factory=DesignModel)


@dataclass(frozen=True)
class StreamDocument:
    """One library document of a ``pcb-design-stream`` batch: its **raw lines** (§3).

    ``text`` is one EPRU record-line fragment — the original lines of the records
    this document's consistency view kept, in file order, with ``DOCHEAD`` and
    every empty body left out (621D5). It is deliberately **not** a re-serialised
    body: re-encoding ``{type,id,body}`` would be the very Python object surgery
    this transport exists to avoid, and it would not be byte-identical to the file
    either (float text and key order).

    An empty ``text`` is legal and still travels: a document whose every record
    was dropped is a document, not a missing one, and the backend decides what an
    empty fragment means exactly as it decides what an empty record list means.
    """

    doc_type: str
    uuid: str | None
    text: str = ""


@dataclass(frozen=True)
class StreamQuery:
    """One ``pcb-design-stream`` document: identity, tables and raw fragments (§3)."""

    query_id: str
    identity: Identity
    connectivity: Connectivity
    library: tuple[StreamDocument, ...] = ()


def _refuse(where: str, detail: str) -> LibraryContractError:
    return LibraryContractError(f"{where}: {detail}")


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
    if not isinstance(value, (list, tuple)):
        raise _refuse(where, f"is {type(value).__name__}, not an array")
    return list(value)


# --------------------------------------------------------------------------
# the request document
# --------------------------------------------------------------------------


def _document_of(value: object, where: str) -> LibraryDocument:
    if not isinstance(value, LibraryDocument):
        raise _refuse(where, "is not a LibraryDocument")
    doc_type = _string(value.doc_type, f"{where}.docType")
    if doc_type not in LIBRARY_DOC_TYPES:
        raise _refuse(
            f"{where}.docType",
            f"is {doc_type!r}; a library document is one of "
            f"{', '.join(LIBRARY_DOC_TYPES)} and another type is another "
            "reading",
        )
    # ``uuid`` is relayed exactly as the source states it: a string or null.
    # *Which* document a missing id excludes is the backend's rule (DEVICE /
    # FOOTPRINT drop a null id, SYMBOL drops any falsy one), and refusing here
    # would turn a file the ``off`` walk quietly skips into a hard failure.
    uuid = _nullable_string(value.uuid, f"{where}.uuid")
    records: list[Record] = []
    for index, record in enumerate(_array(value.records, f"{where}.records")):
        spot = f"{where}.records[{index}]"
        if not isinstance(record, Record):
            raise _refuse(spot, "is not a Record")
        kind = _string(record.type, f"{spot}.type")
        if kind == _DOC_HEAD:
            raise _refuse(
                f"{spot}.type",
                "is DOCHEAD; a document head splits the stream and is not a "
                "record of a document",
            )
        body = record.body
        if body is None:
            raise _refuse(
                f"{spot}.body",
                "is null; a record with no body states nothing and is dropped "
                "before the batch, never carried as a null",
            )
        records.append(
            Record(
                type=kind,
                id=_nullable_string(record.id, f"{spot}.id"),
                body=_object(body, f"{spot}.body"),
            )
        )
    return LibraryDocument(doc_type=doc_type, uuid=uuid, records=tuple(records))


def query(
    query_id: str,
    identity: Identity,
    connectivity: Connectivity,
    library: Iterable[LibraryDocument] = (),
) -> Query:
    """One document of a batch, checked against the request contract (§2).

    ``identity`` / ``connectivity`` are validated by
    :func:`boardwise.core.designjson.query` — the same placement, pad and
    pad-net rules, the same ``project`` — so this batch cannot accept a table
    the connectivity batch would refuse. What is added here is the library:
    its document types, its uuids and its records.
    """
    base = designjson.query(query_id, identity, connectivity)
    documents = tuple(
        _document_of(item, f"document {query_id!r} libraryDocuments[{index}]")
        for index, item in enumerate(library)
    )
    return Query(
        query_id=base.query_id,
        identity=base.identity,
        connectivity=base.connectivity,
        library=documents,
    )


def work_items(item: Query) -> int:
    """§2's count for one document: placements + pads + padNets + records.

    The library counts **its records**, not its documents: a batch's cost is
    what the backend has to walk, and an empty document costs nothing to walk.
    """
    return (
        len(item.connectivity.placements)
        + len(item.connectivity.pads)
        + len(item.connectivity.pad_nets)
        + sum(len(document.records) for document in item.library)
    )


def _stream_work_items(item: StreamQuery) -> int:
    """§3's count for one document: placements + pads + padNets + non-empty lines.

    An empty line in a fragment is not a work item — the fragment is a slice of a
    file, and the file's own blank line (or a trailing newline) is not a record.
    What the backend has to parse is what this counts.
    """
    return (
        len(item.connectivity.placements)
        + len(item.connectivity.pads)
        + len(item.connectivity.pad_nets)
        + sum(
            sum(1 for line in document.text.split("\n") if line)
            for document in item.library
        )
    )


def _connectivity_json(item: Query | StreamQuery) -> dict[str, object]:
    """``designInput``'s four tables — D2–D5's, one projection (§2, §3).

    The three board tables are byte-for-byte the ones D3 sends, and the library
    half is filled by whichever transport the caller is on. Sending a Python
    library read beside either transport is the second set of facts the batch
    exists to prevent, so the library tables inside ``connectivity`` are never
    serialised here at all.
    """
    connectivity = item.connectivity
    return {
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
    }


def design_input_json(item: Query | StreamQuery) -> dict[str, object]:
    """``designInput``'s five tables — one spelling for every transport (§2, §3).

    621D6 adds a third domain that carries the same five tables beside D2's
    declarations, so the projection down to JSON lives here once:
    :mod:`boardwise.core.boardjson` sends this and nothing else, which is what
    keeps ``pcb-board`` from growing a second spelling of placements/pads/
    padNets/libraryDocuments. Whichever transport the caller is on fills the
    library half; the three board tables are D3's own bytes.
    """
    design_input = _connectivity_json(item)
    if isinstance(item, StreamQuery):
        design_input["libraryDocuments"] = [
            {"docType": document.doc_type, "uuid": document.uuid, "text": document.text}
            for document in item.library
        ]
    else:
        design_input["libraryDocuments"] = [
            {
                "docType": document.doc_type,
                "uuid": document.uuid,
                "records": [
                    {
                        "type": record.type,
                        "id": record.id,
                        "body": dict(record.body),
                    }
                    for record in document.records
                ],
            }
            for document in item.library
        ]
    return design_input


def _document_json(item: Query) -> dict[str, object]:
    return {
        "queryId": item.query_id,
        "identity": item.identity.as_json(),
        "designInput": design_input_json(item),
    }


def _stream_document_json(item: StreamQuery) -> dict[str, object]:
    return {
        "queryId": item.query_id,
        "identity": item.identity.as_json(),
        "designInput": design_input_json(item),
    }



def connect(
    queries: Iterable[Query], *, environ: object | None = None
) -> list[Library]:
    """Ask ``boardwise-cli model`` one batch, in **one** process (§4).

    One :class:`Library` comes back per document, in the order the caller
    stated them. An empty batch starts no process and answers nothing.
    """
    items = list(queries)
    if not items:
        return []
    total = sum(work_items(item) for item in items)
    if total > MAX_WORK_ITEMS:
        raise _refuse(
            "a canonical-library batch",
            f"carries at most {MAX_WORK_ITEMS} work items, got {total}; the "
            "batch is refused whole rather than truncated",
        )
    answer = reviewmath.run_document(
        {
            "schema": INPUT_SCHEMA,
            "domain": DOMAIN,
            "documents": [_document_json(item) for item in items],
        },
        command=COMMAND,
        environ=environ,
        item_ids=[item.query_id for item in items],
        max_items=MAX_DOCUMENTS,
        max_input_bytes=MAX_INPUT_BYTES,
        timeout=PROCESS_TIMEOUT_S,
    )
    return _libraries_of(answer, items)


def build(
    identity: Identity,
    connectivity: Connectivity,
    library: Iterable[LibraryDocument],
    *,
    query_id: str = QUERY_ID,
    environ: object | None = None,
) -> Library:
    """One document's library **and** model, in one process (§4).

    The convenience shape :mod:`boardwise.parsers.epro2_model` uses: a caller
    that has one board and wants one answer does not have to spell out the
    batch. It is the same :func:`connect` — not a second path.
    """
    (answer,) = connect(
        [query(query_id, identity, connectivity, library)], environ=environ
    )
    return answer


def _stream_document_of(value: object, where: str) -> StreamDocument:
    if not isinstance(value, StreamDocument):
        raise _refuse(where, "is not a StreamDocument")
    doc_type = _string(value.doc_type, f"{where}.docType")
    if doc_type not in LIBRARY_DOC_TYPES:
        raise _refuse(
            f"{where}.docType",
            f"is {doc_type!r}; a library document is one of "
            f"{', '.join(LIBRARY_DOC_TYPES)} and another type is another "
            "reading",
        )
    # Same relay rule as D4's `uuid`: which document a missing id excludes is
    # the backend's rule, not this layer's (§3).
    return StreamDocument(
        doc_type=doc_type,
        uuid=_nullable_string(value.uuid, f"{where}.uuid"),
        text=_string(value.text, f"{where}.text"),
    )


def stream_query(
    query_id: str,
    identity: Identity,
    connectivity: Connectivity,
    library: Iterable[StreamDocument] = (),
) -> StreamQuery:
    """One ``pcb-design-stream`` document, checked against §3.

    ``identity`` / ``connectivity`` go through :func:`boardwise.core.designjson.query`
    — D2's and D3's rules, unchanged — so a stream batch cannot accept a table the
    connectivity batch would refuse. The fragments themselves are relayed: what a
    malformed line, a non-object body or a non-string id means is the backend's
    named refusal (§3), and re-parsing them here would be a second reading of the
    stream this transport exists to send unread.
    """
    base = designjson.query(query_id, identity, connectivity)
    documents = tuple(
        _stream_document_of(
            item, f"document {query_id!r} libraryDocuments[{index}]"
        )
        for index, item in enumerate(library)
    )
    return StreamQuery(
        query_id=base.query_id,
        identity=base.identity,
        connectivity=base.connectivity,
        library=documents,
    )


def connect_stream(
    queries: Iterable[StreamQuery], *, environ: object | None = None
) -> list[Library]:
    """Ask ``boardwise-cli model`` one ``pcb-design-stream`` batch, one process (§3).

    The same subcommand, the same limits, the same one-process discipline and the
    same answer shape as :func:`connect`; only the transport differs, so the
    answer is read by the **same** :func:`_libraries_of` with D5's domain instead
    of D4's.
    """
    items = list(queries)
    if not items:
        return []
    total = sum(_stream_work_items(item) for item in items)
    if total > MAX_WORK_ITEMS:
        raise _refuse(
            "a pcb-design-stream batch",
            f"carries at most {MAX_WORK_ITEMS} work items, got {total}; the "
            "batch is refused whole rather than truncated",
        )
    answer = reviewmath.run_document(
        {
            "schema": INPUT_SCHEMA,
            "domain": STREAM_DOMAIN,
            "documents": [_stream_document_json(item) for item in items],
        },
        command=COMMAND,
        environ=environ,
        item_ids=[item.query_id for item in items],
        max_items=MAX_DOCUMENTS,
        max_input_bytes=MAX_INPUT_BYTES,
        timeout=PROCESS_TIMEOUT_S,
    )
    return _libraries_of(answer, items, domain=STREAM_DOMAIN)


def build_stream(
    identity: Identity,
    connectivity: Connectivity,
    library: Iterable[StreamDocument],
    *,
    query_id: str = QUERY_ID,
    environ: object | None = None,
) -> Library:
    """One document's library **and** model from raw record lines, one process (§3).

    D4's :func:`build`, one transport over: the caller has the surviving record
    *lines* of this board's library documents instead of their decoded bodies.
    The answer is read by D4's decoder, so the two transports cannot answer two
    differently-shaped libraries.
    """
    (answer,) = connect_stream(
        [stream_query(query_id, identity, connectivity, library)], environ=environ
    )
    return answer



# --------------------------------------------------------------------------
# reading the answer
# --------------------------------------------------------------------------


def _devices_of(value: object, where: str) -> dict[str, Device]:
    out: dict[str, Device] = {}
    for key, item in _object(value, where).items():
        uuid = _string(key, f"{where} key")
        fields = _closed(item, _DEVICE_FIELDS, f"{where}[{uuid!r}]")
        out[uuid] = Device(
            title=_string(fields["title"], f"{where}[{uuid!r}].title"),
            attributes=_object(fields["attributes"], f"{where}[{uuid!r}].attributes"),
        )
    return out


def _text_table(value: object, where: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for key, item in _object(value, where).items():
        name = _string(key, f"{where} key")
        out[name] = _string(item, f"{where}[{name!r}]")
    return out


def _library_of(value: object, where: str) -> Library:
    fields = _closed(value, _LIBRARY_FIELDS, where)
    symbols: dict[str, dict[str, str]] = {}
    for key, table in _object(fields["symbols"], f"{where}.symbols").items():
        uuid = _string(key, f"{where}.symbols key")
        symbols[uuid] = _text_table(table, f"{where}.symbols[{uuid!r}]")
    return Library(
        devices=_devices_of(fields["devices"], f"{where}.devices"),
        footprints=_text_table(fields["footprints"], f"{where}.footprints"),
        symbols=symbols,
    )


def _libraries_of(
    answer: object, queries: Sequence[Query | StreamQuery], *, domain: str = DOMAIN
) -> list[Library]:
    """The batch's answers, in request order, against the request itself.

    ``domain`` is the one thing the two transports do not share: D4 asks and is
    answered ``pcb-design``, D5 asks and is answered ``pcb-design-stream``, and an
    answer tagged with the other one is refused rather than read. Everything after
    the tag — result order, ``queryId``, the library tables, the design — is this
    one function, because two decoders for one answer shape is exactly the second
    reading §4 forbids.
    """
    root = _closed(answer, _ANSWER_FIELDS, "the canonical-library answer")
    if root["schema"] != OUTPUT_SCHEMA:
        raise _refuse(
            "the canonical-library answer",
            f"schema is {root['schema']!r}, not {OUTPUT_SCHEMA!r}",
        )
    if root["domain"] != domain:
        raise _refuse(
            "the canonical-library answer",
            f"domain is {root['domain']!r}, not {domain!r}",
        )
    results = _array(root["results"], "the canonical-library answer.results")
    if len(results) != len(queries):
        raise _refuse(
            "the canonical-library answer",
            f"carries {len(results)} result(s) for {len(queries)} document(s)",
        )
    return [
        decode_result(result, asked, where=f"result {index}")
        for index, (result, asked) in enumerate(zip(results, queries))
    ]


def decode_result(
    result: object, asked: Query | StreamQuery, *, where: str = "result"
) -> Library:
    """One already-batched answer's result, rebuilt against the document that asked.

    This is the **public** single-result entry (621D6 §3): D4's and D5's batch
    readers, and :mod:`boardwise.core.boardjson`'s library half, all rebuild
    both halves through it, so the closed ``library``, the design validator and
    the 「the board is assembled from **this answer's** library」 rule are one
    implementation rather than one per domain. ``where`` only names the position
    in the refusal message.
    """
    fields = _closed(result, _RESULT_FIELDS, where)
    if fields["queryId"] != asked.query_id:
        raise _refuse(
            f"{where}.queryId",
            f"is {fields['queryId']!r}; the batch asked {asked.query_id!r} "
            "at this position and answers are read in request order",
        )
    answered = _library_of(fields["library"], f"{where}.library")
    # The model is rebuilt through D3's public single-result entry over a
    # Connectivity carrying **this answer's** library, so the board and
    # the tables above are one reading: a design validated against a
    # second (request-side) library would let the two disagree.
    asked_model = designjson.Query(
        query_id=asked.query_id,
        identity=asked.identity,
        connectivity=Connectivity(
            project=asked.connectivity.project,
            placements=asked.connectivity.placements,
            pads=asked.connectivity.pads,
            pad_nets=asked.connectivity.pad_nets,
            devices=answered.devices,
            footprints=answered.footprints,
            symbols=answered.symbols,
        ),
    )
    try:
        model = designjson.decode_result(
            {
                "queryId": fields["queryId"],
                "identity": fields["identity"],
                "design": fields["design"],
            },
            asked_model,
            where=where,
        )
    except designjson.DesignContractError as error:
        # The design half is D3's validator, and it speaks D3's error. The
        # caller asked for a pcb-design batch, so the refusal is that
        # batch's too — same message, same cause, one vocabulary.
        raise LibraryContractError(str(error)) from error
    return Library(
        devices=answered.devices,
        footprints=answered.footprints,
        symbols=answered.symbols,
        model=model,
    )


__all__ = [
    "COMMAND",
    "DOMAIN",
    "INPUT_SCHEMA",
    "LIBRARY_DOC_TYPES",
    "Library",
    "LibraryContractError",
    "LibraryDocument",
    "MAX_DOCUMENTS",
    "MAX_INPUT_BYTES",
    "MAX_WORK_ITEMS",
    "OUTPUT_SCHEMA",
    "PROCESS_TIMEOUT_S",
    "QUERY_ID",
    "Query",
    "Record",
    "STREAM_DOMAIN",
    "StreamDocument",
    "StreamQuery",
    "build",
    "build_stream",
    "connect",
    "connect_stream",
    "decode_result",
    "design_input_json",
    "query",
    "stream_query",
    "work_items",
]
