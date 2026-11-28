"""The canonical PCB declaration model: one versioned document, one process (621D2).

The first Rust slice that is **not** arithmetic is a *model* slice: the Python
``.epru`` walk already normalises the file's ``LAYER`` / ``LAYER_PHYS`` /
``NET`` records into three declarations (:class:`LayerInfo`,
:class:`StackupEntry`, :class:`NetMeta`), and 621D2 moves exactly that
projection to the Rust core while the record framing, the ticket/client
consistency view and ``parse_id_tuple`` stay in Python. This module is the
shared seam: it owns the two versioned documents, the batch limits and the
strict reading of the answer, and it rebuilds the three dataclasses.

**The document is closed.** ``boardwise.canonical-model-input/1`` carries
``schema`` / ``domain`` / ``documents``; a document carries ``queryId`` /
``identity`` / ``records``; a record carries ``kind`` / ``key`` / ``body``.
Nothing else may appear, and the answer
(``boardwise.canonical-model/1``) is read the same way: a field this module
does not know is a refusal, not a value to ignore, because a backend that
answers outside the contract is not answering *this* contract.

**One process per batch, never one per record.** A batch may carry up to
:data:`MAX_DOCUMENTS` documents, :data:`MAX_RECORDS` records in total,
:data:`MAX_INPUT_BYTES` of request and :data:`PROCESS_TIMEOUT_S` seconds of
process; over any of them the batch is refused **whole** — never truncated and
never partially answered. An empty batch returns without starting a process at
all, while a document with no declaration records still gets its one process
and three empty collections: 「传输了空集合」 and 「未传输」 are different
answers (§3).

**The process discipline is ``core.reviewmath``'s.** This module calls
:func:`~boardwise.core.reviewmath.run_document` and carries no mode switch, no
binary discovery, no runner and no environment variable of its own, so the
``off`` / ``require`` decision and the named refusals of a missing binary, a
timeout, a non-zero exit, stderr or bad JSON are the ones every other
``boardwise-cli`` subcommand already gets.

**No fallback, ever.** A response whose schema, domain, ``queryId`` order,
identity, field set, type, finiteness or null-ness disagrees with the request
raises :class:`~boardwise.core.reviewmath.ReviewMathBackendError`; the caller
that wanted Rust never gets a silently-Python declaration dressed as a Rust
one. ``off`` never runs this module's process path — the Python walk in
:mod:`boardwise.parsers.epru` reads its own records exactly as before — and it
starts no process either; this module is imported unconditionally (a mode check
that moved an import around would be a second switch, not a cheaper one).

**621E2 — no fallback here, either.** ``auto`` is not this module's decision: it
is :func:`boardwise.core.reviewmath.rust_or_python` in
:func:`boardwise.parsers.epru.collect_pcb_context`, whose Python half is the
declaration walk in that same function. This module still only ever answers what
a binary said, or refuses by name.

**What this module does not know.** No rule, no ``.epru`` line, no record id
tuple and no geometry: which records become declarations is the caller's
projection (``parsers.epru``), and what a declaration *means* stays with
``core.geometry`` / ``core.highspeed`` / ``core.measure``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
import math

from boardwise.core import reviewmath
from boardwise.core.geometry import LayerInfo, NetMeta, StackupEntry

#: The request document's tag (§2).
INPUT_SCHEMA = "boardwise.canonical-model-input/1"
#: The answer document's tag (§3).
OUTPUT_SCHEMA = "boardwise.canonical-model/1"
#: The one domain this batch carries; a second domain is a new explicit tag.
DOMAIN = "pcb-declarations"
#: The ``boardwise-cli`` subcommand that answers it.
COMMAND = "model"

#: At most this many documents in one batch (§4).
MAX_DOCUMENTS = 4096
#: At most this many declaration records in one batch, all documents together.
MAX_RECORDS = 262144
#: At most this many request bytes (§4) — the model batch is larger than the
#: review-math one because a board's declaration table is, and the limit is
#: the contract's, not a tuning knob.
MAX_INPUT_BYTES = 64 * 1024 * 1024
#: How long one batch may take before it is refused (§4).
PROCESS_TIMEOUT_S = 60.0

#: The three record kinds the projection may carry.
KINDS = ("layer", "stackup", "net")

_ROOT_FIELDS = frozenset({"schema", "domain", "documents"})
_DOCUMENT_FIELDS = frozenset({"queryId", "identity", "records"})
_IDENTITY_FIELDS = frozenset({"source", "boardUuid", "title", "editVersion"})
_RECORD_FIELDS = frozenset({"kind", "key", "body"})
_ANSWER_FIELDS = frozenset({"schema", "domain", "results"})
_RESULT_FIELDS = frozenset({"queryId", "identity", "declarations"})
_DECLARATIONS_FIELDS = frozenset({"layers", "stackup", "netMeta"})
_LAYER_FIELDS = frozenset({"layerId", "name", "layerType"})
_STACKUP_FIELDS = frozenset(
    {"layerId", "zIndex", "material", "thickness", "permittivity", "lossTangent"}
)
_NET_FIELDS = frozenset(
    {
        "name",
        "diffPair",
        "diffPositive",
        "equalLengthGroup",
        "netClass",
        "declaredDiffWidth",
        "declaredDiffGap",
    }
)


class ModelContractError(reviewmath.ReviewMathBackendError):
    """A document or an answer that is outside the canonical-model contract.

    A :class:`~boardwise.core.reviewmath.ReviewMathBackendError` because it is
    always a statement about the request or the environment — and never a bug
    to swallow: the caller asked for the Rust projection and did not get one.
    """


@dataclass(frozen=True)
class Identity:
    """A board's identity as the request states it (§2).

    ``board_uuid`` is the empty string when no host identity exists — it is
    never invented from a title, a position or a hash. ``title`` and
    ``edit_version`` are ``None`` when the file does not prove one; the null is
    「unknown」, not an empty string and not zero.
    """

    source: str
    board_uuid: str
    title: str | None = None
    edit_version: str | None = None

    def as_json(self) -> dict[str, object]:
        return {
            "source": self.source,
            "boardUuid": self.board_uuid,
            "title": self.title,
            "editVersion": self.edit_version,
        }


@dataclass(frozen=True)
class DeclarationRecord:
    """One normalised ``LAYER`` / ``LAYER_PHYS`` / ``NET`` record (§2).

    ``key`` is what ``parse_id_tuple`` already decided: a JSON integer for
    ``layer`` / ``stackup`` and the net's own name for ``net``. ``body`` is the
    raw record object — this module reads nothing out of it, and the fields it
    does not name are allowed to be there.
    """

    kind: str
    key: int | str
    body: Mapping[str, object]


@dataclass(frozen=True)
class Query:
    """One document of a batch: its identity and its records, in file order."""

    query_id: str
    identity: Identity
    records: tuple[DeclarationRecord, ...] = ()


@dataclass
class Declarations:
    """What one document declares — the three containers a ``PcbContext`` takes.

    ``layers`` and ``net_meta`` are dicts because the Python walk builds dicts
    (a repeated id is 「首次位置、最后值」), and ``stackup`` is a list because
    its order *is* the physical stack (§3).
    """

    layers: dict[int, LayerInfo]
    stackup: list[StackupEntry]
    net_meta: dict[str, NetMeta]


def _refuse(where: str, detail: str) -> ModelContractError:
    return ModelContractError(f"{where}: {detail}")


def query(
    query_id: str,
    identity: Identity,
    records: Iterable[DeclarationRecord] = (),
) -> Query:
    """One document of a batch, checked against the request contract.

    A caller's projection that cannot be expressed — a record kind the domain
    does not carry, a ``layer``/``stackup`` key that is not a JSON integer, a
    ``net`` key that is not a non-empty string, a body that is not an object —
    is refused here rather than serialised and half-answered.
    """
    if not isinstance(query_id, str) or not query_id:
        raise _refuse("a canonical-model document", f"queryId {query_id!r} is not a non-empty string")
    if not isinstance(identity, Identity):
        raise _refuse(f"document {query_id!r}", "identity is not an Identity")
    for name, value in (
        ("source", identity.source),
        ("boardUuid", identity.board_uuid),
    ):
        if not isinstance(value, str):
            raise _refuse(f"document {query_id!r} identity", f"{name} {value!r} is not a string")
    for name, value in (("title", identity.title), ("editVersion", identity.edit_version)):
        if value is not None and not isinstance(value, str):
            raise _refuse(
                f"document {query_id!r} identity", f"{name} {value!r} is neither a string nor null"
            )
    items: list[DeclarationRecord] = []
    for index, record in enumerate(records):
        where = f"document {query_id!r} record {index}"
        if not isinstance(record, DeclarationRecord):
            raise _refuse(where, "is not a DeclarationRecord")
        if record.kind not in KINDS:
            raise _refuse(where, f"kind {record.kind!r} is not one of {', '.join(KINDS)}")
        if record.kind == "net":
            if not isinstance(record.key, str) or not record.key:
                raise _refuse(where, f"net key {record.key!r} is not a non-empty string")
        elif isinstance(record.key, bool) or not isinstance(record.key, int):
            raise _refuse(where, f"{record.kind} key {record.key!r} is not a JSON integer")
        if not isinstance(record.body, Mapping):
            raise _refuse(where, "body is not an object")
        items.append(record)
    return Query(query_id=query_id, identity=identity, records=tuple(items))


def _document(queries: Sequence[Query]) -> dict[str, object]:
    return {
        "schema": INPUT_SCHEMA,
        "domain": DOMAIN,
        "documents": [
            {
                "queryId": item.query_id,
                "identity": item.identity.as_json(),
                "records": [
                    {"kind": record.kind, "key": record.key, "body": dict(record.body)}
                    for record in item.records
                ],
            }
            for item in queries
        ],
    }


def declare(
    queries: Sequence[Query], *, environ: object | None = None
) -> list[Declarations]:
    """Ask ``boardwise-cli model`` one batch, in **one** process (§4).

    ``queries`` are the batch's documents, in the order the caller wants them
    back; the answers come back in that same order. An empty batch starts no
    process. Everything else about the process — the binary, the argv, the
    timeout, the exit code, the stderr — is
    :func:`~boardwise.core.reviewmath.run_document`'s, and every failure it
    names is raised unchanged.
    """
    items = list(queries)
    if not items:
        return []
    total = sum(len(item.records) for item in items)
    if total > MAX_RECORDS:
        raise _refuse(
            "a canonical-model batch",
            f"carries at most {MAX_RECORDS} declaration records, got {total}; "
            "the batch is refused whole rather than truncated",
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
    return _declarations_of(answer, items)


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


def _text(value: object, where: str) -> str:
    if not isinstance(value, str):
        raise _refuse(where, f"is {type(value).__name__}, not a string")
    return value


def _maybe_text(value: object, where: str) -> str | None:
    return None if value is None else _text(value, where)


def _integer(value: object, where: str) -> int:
    """A JSON integer. A bool is not one: ``True`` would read as layer 1."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise _refuse(where, f"is {value!r}, not a JSON integer")
    return value


def _number(value: object, where: str) -> float:
    """A finite JSON number. A bool is not one and neither is ``inf``."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _refuse(where, f"is {value!r}, not a JSON number")
    number = float(value)
    if not math.isfinite(number):
        raise _refuse(where, f"is {value!r}, which is not finite")
    return number


def _physical(value: object, where: str) -> float | None:
    """A declared dielectric quantity: a positive number, else null (§3).

    Zero and negatives are 「未声明」 on the Python side
    (``epru._positive_or_none``), so an answer that writes ``0.0`` there is
    stating something the file did not: refused rather than carried.
    """
    if value is None:
        return None
    number = _number(value, where)
    if number <= 0:
        raise _refuse(where, f"is {value!r}; a non-positive dielectric is null, never 0.0")
    return number


def _identity_of(value: object, where: str) -> Identity:
    fields = _closed(value, _IDENTITY_FIELDS, where)
    identity = Identity(
        source=_text(fields["source"], f"{where}.source"),
        board_uuid=_text(fields["boardUuid"], f"{where}.boardUuid"),
        title=_maybe_text(fields["title"], f"{where}.title"),
        edit_version=_maybe_text(fields["editVersion"], f"{where}.editVersion"),
    )
    return identity


def _layer_row(value: object, where: str) -> LayerInfo:
    fields = _closed(value, _LAYER_FIELDS, where)
    return LayerInfo(
        layer_id=_integer(fields["layerId"], f"{where}.layerId"),
        name=_text(fields["name"], f"{where}.name"),
        layer_type=_text(fields["layerType"], f"{where}.layerType"),
    )


def _stackup_row(value: object, where: str) -> StackupEntry:
    fields = _closed(value, _STACKUP_FIELDS, where)
    return StackupEntry(
        layer_id=_integer(fields["layerId"], f"{where}.layerId"),
        z_index=_integer(fields["zIndex"], f"{where}.zIndex"),
        material=_text(fields["material"], f"{where}.material"),
        thickness=_number(fields["thickness"], f"{where}.thickness"),
        permittivity=_physical(fields["permittivity"], f"{where}.permittivity"),
        loss_tangent=_physical(fields["lossTangent"], f"{where}.lossTangent"),
    )


def _net_row(value: object, where: str) -> NetMeta:
    fields = _closed(value, _NET_FIELDS, where)
    name = _text(fields["name"], f"{where}.name")
    if not name:
        raise _refuse(f"{where}.name", "is empty; a net with no name declares nothing")
    positive = fields["diffPositive"]
    if positive is not None and not isinstance(positive, bool):
        raise _refuse(
            f"{where}.diffPositive",
            f"is {positive!r}; only a JSON bool or null is a polarity, and "
            'the string "false" would read as true',
        )
    # EasyEDA's net table states nothing about netclass membership or a
    # netclass's own width/gap, so this domain carries all three as null — the
    # fields exist for the KiCad side of the shared model (§3), and a backend
    # that fills one of them is answering outside this domain.
    for name_field in ("netClass", "declaredDiffWidth", "declaredDiffGap"):
        if fields[name_field] is not None:
            raise _refuse(
                f"{where}.{name_field}",
                f"is {fields[name_field]!r}; this domain declares none of "
                "netClass / declaredDiffWidth / declaredDiffGap",
            )
    return NetMeta(
        name=name,
        diff_pair=_maybe_text(fields["diffPair"], f"{where}.diffPair"),
        diff_positive=positive,
        equal_length_group=_maybe_text(
            fields["equalLengthGroup"], f"{where}.equalLengthGroup"
        ),
        net_class=None,
    )


def _declarations(value: object, where: str) -> Declarations:
    fields = _closed(value, _DECLARATIONS_FIELDS, where)

    def rows(key: str) -> list[object]:
        raw = fields[key]
        if not isinstance(raw, list):
            raise _refuse(f"{where}.{key}", f"is {type(raw).__name__}, not an array")
        return raw

    layers: dict[int, LayerInfo] = {}
    for index, row in enumerate(rows("layers")):
        info = _layer_row(row, f"{where}.layers[{index}]")
        # «首次位置、最后值» — dict assignment in file order, exactly as the
        # Python walk's `context.layers[layer_id] = …` behaves.
        layers[info.layer_id] = info

    stackup: list[StackupEntry] = []
    for index, row in enumerate(rows("stackup")):
        stackup.append(_stackup_row(row, f"{where}.stackup[{index}]"))

    net_meta: dict[str, NetMeta] = {}
    for index, row in enumerate(rows("netMeta")):
        meta = _net_row(row, f"{where}.netMeta[{index}]")
        net_meta[meta.name] = meta

    return Declarations(layers=layers, stackup=stackup, net_meta=net_meta)


def decode_result(
    result: object, asked: Query, *, where: str = "result"
) -> Declarations:
    """One already-batched answer's result, rebuilt against the document that asked.

    This is the **public** single-result entry (621D6 §3): the batch reader
    below, and :mod:`boardwise.core.boardjson`'s declarations half, both rebuild
    the three tables through it, so the closed ``queryId`` / identity / row
    checks and the 「首次位置、最后值」 folds are one implementation rather than
    one per domain. ``where`` only names the position in the refusal message, so
    a batch can say 「result 3」 while a single-document caller says 「result」.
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
            f"{asked.identity.as_json()!r}, and an answer under another "
            "board's identity is another board",
        )
    return _declarations(fields["declarations"], f"{where}.declarations")


def _declarations_of(answer: object, queries: Sequence[Query]) -> list[Declarations]:
    """The batch's answers, in request order, against the request itself."""
    root = _closed(answer, _ANSWER_FIELDS, "the canonical-model answer")
    if root["schema"] != OUTPUT_SCHEMA:
        raise _refuse(
            "the canonical-model answer",
            f"schema is {root['schema']!r}, not {OUTPUT_SCHEMA!r}",
        )
    if root["domain"] != DOMAIN:
        raise _refuse(
            "the canonical-model answer", f"domain is {root['domain']!r}, not {DOMAIN!r}"
        )
    results = root["results"]
    if not isinstance(results, list):
        raise _refuse(
            "the canonical-model answer",
            f"results is {type(results).__name__}, not an array",
        )
    if len(results) != len(queries):
        raise _refuse(
            "the canonical-model answer",
            f"carries {len(results)} result(s) for {len(queries)} document(s)",
        )
    out: list[Declarations] = []
    for index, (result, asked) in enumerate(zip(results, queries)):
        out.append(decode_result(result, asked, where=f"result {index}"))
    return out


__all__ = [
    "COMMAND",
    "DOMAIN",
    "DeclarationRecord",
    "Declarations",
    "Identity",
    "INPUT_SCHEMA",
    "KINDS",
    "MAX_DOCUMENTS",
    "MAX_INPUT_BYTES",
    "MAX_RECORDS",
    "ModelContractError",
    "OUTPUT_SCHEMA",
    "PROCESS_TIMEOUT_S",
    "Query",
    "declare",
    "decode_result",
    "query",
]
