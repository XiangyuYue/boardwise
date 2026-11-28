"""One board — declarations, library and DesignModel — in **one** batch (621D6).

621D5 left production ``build_design_model`` at two processes per PCB document:
D2's ``pcb-declarations`` batch filled the three declaration tables before the
walk, and then D4's ``pcb-design`` batch answered the library and the board.
Neither batch can see the other, so asking them together is the only way to
lose a process without reading anything twice.

**The document is the union, not a renaming.** ``domain="pcb-board"`` carries
D2's declaration records *and* D4's ``designInput`` in one document, and answers
``declarations`` / ``library`` / ``design`` side by side:

    source.pcb_context(defer_declarations=True)   # geometry only, no D2
      -> pcb-board (declarations + designInput, one process)
      -> declarations -> back into that same PcbContext
      -> library + DesignModel (same batch, same facts)

**This module owns no rules.** Which ``.epru`` record becomes a declaration is
``parsers.epru``'s projection, the declaration answer is rebuilt by
:func:`boardwise.core.modeljson.decode_result`, and the library **and** the board
are rebuilt by :func:`boardwise.core.libraryjson.decode_result` — the same two
single-result entries D2's and D4's own batch readers use. What is written here
is the document, the work-item count and the root checks that belong to *this*
domain; a second declaration, library or design validator would be a second set
of facts for one board, which is exactly what the batch exists to prevent.

**No process discipline of its own.** The mode switch, the binary, the argv, the
timeout and the named refusals of a missing binary / non-zero exit / stderr /
bad JSON are :func:`boardwise.core.reviewmath.run_document`'s, as they are for
D2–D5. An empty batch starts no process; the limits are D4's (4096 documents,
262144 work items, 64 MiB, 60 s), and a batch over any of them is refused whole.
Work items are D2's records plus D4's placements + pads + padNets + library
records, because that is what the backend has to walk (§5).

**621E2 — the switch is the caller's.** This module is the batch's *Rust* half and
carries no fallback: ``auto`` is decided where both halves exist, by
:func:`boardwise.core.reviewmath.rust_or_python` in
:func:`boardwise.parsers.epro2_model.build_design_model`, whose Python half is a
whole build from zero rather than anything this module could return half of.

**D2–D5 stay.** ``pcb-declarations`` / ``pcb-connectivity`` / ``pcb-design`` /
``pcb-design-stream`` keep their domains, their documents and their direct APIs;
this module adds a domain rather than renaming one, and the old modules are the
ones doing the validating here.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from boardwise.core import designjson, libraryjson, modeljson, reviewmath
from boardwise.core.designjson import Connectivity
from boardwise.core.libraryjson import Library, LibraryDocument
from boardwise.core.modeljson import DeclarationRecord, Identity

#: The request document's tag (D2's and D4's, reused).
INPUT_SCHEMA = "boardwise.canonical-model-input/1"
#: The answer document's tag.
OUTPUT_SCHEMA = "boardwise.canonical-model/1"
#: This batch's domain: declarations **and** library **and** design in one answer.
DOMAIN = "pcb-board"
#: The ``boardwise-cli`` subcommand that answers it.
COMMAND = "model"
#: The ``queryId`` one board asks under.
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
_DOCUMENT_FIELDS = frozenset({"queryId", "identity", "declarations", "designInput"})
_ANSWER_FIELDS = frozenset({"schema", "domain", "results"})
_RESULT_FIELDS = frozenset(
    {"queryId", "identity", "declarations", "library", "design"}
)


class BoardContractError(
    modeljson.ModelContractError, libraryjson.LibraryContractError
):
    """A document or an answer that is outside the ``pcb-board`` contract.

    Both halves' errors at once — a :class:`modeljson.ModelContractError` and a
    :class:`libraryjson.LibraryContractError` (and therefore
    :class:`~boardwise.core.designjson.DesignContractError` and
    :class:`~boardwise.core.reviewmath.ReviewMathBackendError`) — because this
    batch answers both halves, and a caller that catches either batch's error
    must also catch this one. The messages are the halves' own: a refusal here
    does not re-word what D2 or D4 already said.
    """


@dataclass(frozen=True)
class Query:
    """One document of a batch: its identity, its declarations and its board (§2).

    ``declarations`` is D2's ``{kind,key,body}`` projection and ``library`` is
    D4's raw library documents; ``connectivity`` is D3's four tables. They are
    one object because they are one answer, and because two of them travelling
    under one identity is what lets the backend answer both halves from one
    reading of the board.
    """

    query_id: str
    identity: Identity
    declarations: tuple[DeclarationRecord, ...] = ()
    connectivity: Connectivity = field(default_factory=lambda: Connectivity(project={}))
    library: tuple[LibraryDocument, ...] = ()


@dataclass(frozen=True)
class Board:
    """What one board's batch answered, all of it (§3).

    ``declarations`` is D2's three tables — what the caller backfills into the
    :class:`~boardwise.parsers.epru.PcbContext` it deferred — and ``library`` is
    D4's answer: the canonical library and the ``DesignModel`` assembled from
    **that** library. Empty declarations are legal and mean this document
    declared nothing (the public library APIs ask with none), not that the
    answer is missing.
    """

    declarations: modeljson.Declarations
    library: Library


def _refuse(where: str, detail: str) -> BoardContractError:
    return BoardContractError(f"{where}: {detail}")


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


def query(
    query_id: str,
    identity: Identity,
    declarations: Iterable[DeclarationRecord] = (),
    connectivity: Connectivity | None = None,
    library: Iterable[LibraryDocument] = (),
) -> Query:
    """One document of a batch, checked against the request contract (§2).

    The declaration half goes through :func:`boardwise.core.modeljson.query` and
    the board half through :func:`boardwise.core.libraryjson.query`, so this
    batch cannot accept a record D2 would refuse or a table D4 would refuse.
    What is added here is only that the two travel together under one identity.
    """
    declared = modeljson.query(query_id, identity, declarations)
    board = libraryjson.query(
        declared.query_id,
        declared.identity,
        designjson.Connectivity(project={}) if connectivity is None else connectivity,
        library,
    )
    return Query(
        query_id=board.query_id,
        identity=board.identity,
        declarations=declared.records,
        connectivity=board.connectivity,
        library=board.library,
    )


def _work_items(item: Query) -> int:
    """§2's count for one document: D2's records + D4's items.

    Library documents count **their records**, not themselves — an empty
    document costs nothing to walk. The library is counted once: it travels
    once, and §5's 2187 work items for ROBOT are 121 declarations + 2066 D4
    items, not a second copy of the library records.
    """
    return len(item.declarations) + libraryjson.work_items(
        libraryjson.Query(
            query_id=item.query_id,
            identity=item.identity,
            connectivity=item.connectivity,
            library=item.library,
        )
    )


def _document_json(item: Query) -> dict[str, object]:
    """One document: D2's records and D4's five ``designInput`` tables (§2).

    ``designInput`` is built by :func:`boardwise.core.libraryjson.design_input_json`,
    the same spelling D4 and D5 send, so the placements / pads / padNets /
    libraryDocuments bytes cannot drift between the three domains.
    """
    board = libraryjson.Query(
        query_id=item.query_id,
        identity=item.identity,
        connectivity=item.connectivity,
        library=item.library,
    )
    return {
        "queryId": item.query_id,
        "identity": item.identity.as_json(),
        "declarations": [
            {"kind": record.kind, "key": record.key, "body": dict(record.body)}
            for record in item.declarations
        ],
        "designInput": libraryjson.design_input_json(board),
    }


def board(
    queries: Iterable[Query], *, environ: object | None = None
) -> list[Board]:
    """Ask ``boardwise-cli model`` one ``pcb-board`` batch, in one process (§2).

    One :class:`Board` comes back per document, in the order the caller stated
    them; an empty batch starts no process and answers nothing. Every failure
    :func:`~boardwise.core.reviewmath.run_document` names is raised unchanged.
    """
    items = list(queries)
    if not items:
        return []
    total = sum(_work_items(item) for item in items)
    if total > MAX_WORK_ITEMS:
        raise _refuse(
            "a pcb-board batch",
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
        item_ids=[item.query_id for item in items],
        max_items=MAX_DOCUMENTS,
        max_input_bytes=MAX_INPUT_BYTES,
        timeout=PROCESS_TIMEOUT_S,
        environ=environ,
    )
    return _boards_of(answer, items)


def build(
    identity: Identity,
    declarations: Iterable[DeclarationRecord],
    connectivity: Connectivity,
    library: Iterable[LibraryDocument],
    *,
    query_id: str = QUERY_ID,
    environ: object | None = None,
) -> Board:
    """One board's three halves, in one process (§2).

    The convenience shape :mod:`boardwise.parsers.epro2_model` uses: it is the
    same :func:`board`, not a second path.
    """
    (answer,) = board(
        [query(query_id, identity, declarations, connectivity, library)],
        environ=environ,
    )
    return answer


# --------------------------------------------------------------------------
# reading the answer
# --------------------------------------------------------------------------


def _declarations_of(
    fields: Mapping[str, object], asked: Query, where: str
) -> modeljson.Declarations:
    """The ``declarations`` half, rebuilt by D2's single-result entry (§3, §4)."""
    return modeljson.decode_result(
        {
            "queryId": fields["queryId"],
            "identity": fields["identity"],
            "declarations": fields["declarations"],
        },
        modeljson.Query(
            query_id=asked.query_id,
            identity=asked.identity,
            records=asked.declarations,
        ),
        where=where,
    )


def _library_of(
    fields: Mapping[str, object], asked: Query, where: str
) -> Library:
    """The ``library`` + ``design`` half, rebuilt by D4's single-result entry."""
    return libraryjson.decode_result(
        {
            "queryId": fields["queryId"],
            "identity": fields["identity"],
            "library": fields["library"],
            "design": fields["design"],
        },
        libraryjson.Query(
            query_id=asked.query_id,
            identity=asked.identity,
            connectivity=asked.connectivity,
            library=asked.library,
        ),
        where=where,
    )


def _boards_of(answer: object, queries: Sequence[Query]) -> list[Board]:
    """The batch's answers, in request order, against the request itself."""
    root = _closed(answer, _ANSWER_FIELDS, "the canonical-board answer")
    if root["schema"] != OUTPUT_SCHEMA:
        raise _refuse(
            "the canonical-board answer",
            f"schema is {root['schema']!r}, not {OUTPUT_SCHEMA!r}",
        )
    if root["domain"] != DOMAIN:
        raise _refuse(
            "the canonical-board answer",
            f"domain is {root['domain']!r}, not {DOMAIN!r}",
        )
    results = root["results"]
    if not isinstance(results, list):
        raise _refuse(
            "the canonical-board answer",
            f"results is {type(results).__name__}, not an array",
        )
    if len(results) != len(queries):
        raise _refuse(
            "the canonical-board answer",
            f"carries {len(results)} result(s) for {len(queries)} document(s)",
        )
    out: list[Board] = []
    for index, (result, asked) in enumerate(zip(results, queries)):
        where = f"result {index}"
        fields = _closed(result, _RESULT_FIELDS, where)
        try:
            out.append(
                Board(
                    declarations=_declarations_of(fields, asked, where),
                    library=_library_of(fields, asked, where),
                )
            )
        except (modeljson.ModelContractError, libraryjson.LibraryContractError) as error:
            # Each half keeps its own validator and its own sentence; the batch
            # speaks this domain's error too, so a caller that catches one
            # ``pcb-board`` refusal catches both halves. Same message, same
            # cause, one vocabulary (the precedent is D4 wrapping D3's).
            raise BoardContractError(str(error)) from error
    return out


__all__ = [
    "Board",
    "BoardContractError",
    "COMMAND",
    "DOMAIN",
    "INPUT_SCHEMA",
    "MAX_DOCUMENTS",
    "MAX_INPUT_BYTES",
    "MAX_WORK_ITEMS",
    "OUTPUT_SCHEMA",
    "PROCESS_TIMEOUT_S",
    "QUERY_ID",
    "Query",
    "board",
    "build",
    "query",
]
