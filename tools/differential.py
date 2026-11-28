"""Run the 540C Python side of the JSON differential/golden cases.

Process boundary (540C F5): an input the runner cannot use — an unknown case kind,
a case book without its ``cases`` array, an input the contract schema refuses, a
missing file, or an ``--output`` whose parent directory does not exist — is a
*request* failure, not a differing golden. It leaves stdout empty and writes one
``boardwise.cli-result/1`` envelope to stderr with ``command: "differential"``,
``exitCode: 2`` and ``error.code: "BAD_REQUEST"``, then exits 2 — the shape the
Rust CLI already states every failure in. The message keeps the local diagnostic
(the path that was not found, the schema error list); it is deliberately *not* a
copy of the Rust text, which carries the OS's own localized wording and would
pin a platform string as if it were a contract.

A run that read every case still exits 0 (goldens agree) or 1 (a golden
disagrees); nothing else about those two paths changed, byte for byte.

Known gap, deliberately left open by this batch: argparse's *usage* errors (an
unknown flag, a flag missing its value, ``-h``/``--help``) keep argparse's own
text on stderr and argparse's own exit 2. The Rust CLI now parses
``--flag=value`` and answers ``-h``/``--help``, so the two surfaces are no longer
missing each other outright; what still differs is argparse's unambiguous-prefix
abbreviation, its help ordering and wording, and its error phrasing (F6).
Freezing one shape here would pin that disagreement instead of removing one. See
:func:`main`.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

from boardwise.core.layoutplan import LayoutPlan
from boardwise.parsers.epru_stream import ParseStats, iter_epru_records, split_documents
from boardwise.parsers.schematic import (
    _SymbolDef,
    _collect_device_meta,
    _collect_footprint_titles,
    _collect_symbols,
    _resolve_declared_footprint,
)
from boardwise.rules.pcb.ipc import (
    COPPER_THICKNESS_MIL,
    required_spacing_mil,
    required_width_mil,
)
from tools.contract_validate import ContractValidationError, assert_valid, load_path
from tools.differential_compare import (
    MATH_KIND,
    canonical_bytes,
    math_case_ok,
    write_text_lf,
)

ROOT = Path(__file__).resolve().parents[1]
#: The envelope every boardwise command states a failure in: the Rust CLI writes
#: this same document (schema, command, exitCode, error, and no payload).
CLI_RESULT_SCHEMA = "boardwise.cli-result/1"
#: "the request cannot be carried out" — never 1, which means a golden differs.
ERROR_EXIT_CODE = 2
#: ``kind`` → schema file.
#:
#: ``symbol-library-sample`` (038L) joined as the seventh kind once its two
#: declared samples were published into the case book; the projection it gates is
#: :func:`_symbol_library_projection`, the same one the Rust runner derives from
#: the same `text` + `pinKey`.
#:
#: ``device-library-sample`` (038M) is the eighth kind and states the same thing
#: on both sides: its two declared DEVICE library samples are published as cases,
#: gated by their own file, and the projection each runner derives from `text`
#: alone — a DEVICE document is addressed by its own uuid, so the input carries no
#: key selector — is compared as golden.
#:
#: ``footprint-library-sample`` (038N) is the ninth kind. Its input also states
#: only `text`: the projection is the archive's own ``uuid -> META.title`` table,
#: taken from `_collect_footprint_titles` unchanged — that reader has no stats and
#: no counter, so the projection has none either.
#:
#: ``footprint-declared-sample`` (038T) is the tenth kind and reads the *other*
#: half of the same table: an input states a record stream plus one schematic
#: ``Footprint`` field, and both runners answer "what did this field declare" with
#: :func:`~boardwise.parsers.schematic._resolve_declared_footprint` over
#: :func:`~boardwise.parsers.schematic._collect_footprint_titles`' titles. The
#: field may be a real name, a raw library id this archive names, or an id it does
#: not — and the empty string, which the contract states rather than defaults.
#:
#: ``review-math-sample`` (621A) is the eleventh kind and the first whose input is
#: arithmetic rather than a document: a batch of IPC-2221 queries the two runners
#: answer by calling the same two pure functions. Its input tag is
#: :data:`REVIEW_MATH_SAMPLE_SCHEMA`, its output tag :data:`REVIEW_MATH_SCHEMA`.
SCHEMAS = {
    "review-report-projection": "review-report-v1.schema.json",
    "layout-plan-geometry": "layout-plan-v1.schema.json",
    "compile-result-projection": "draw-compile-result-v1.schema.json",
    "compile-page-result-projection": "draw-page-compile-result-v1.schema.json",
    "lint-result-projection": "draw-lint-result-v1.schema.json",
    "epru-stream-sample": "epru-stream-sample-v1.schema.json",
    "symbol-library-sample": "symbol-library-sample-v1.schema.json",
    "device-library-sample": "device-library-sample-v1.schema.json",
    "footprint-library-sample": "footprint-library-sample-v1.schema.json",
    "footprint-declared-sample": "footprint-declared-sample-v1.schema.json",
    MATH_KIND: "review-math-sample-v1.schema.json",
}
#: Schema tag of the `.epru` stream projection both runners emit.
EPRU_STREAM_SCHEMA = "boardwise.epru-stream/1"
#: Schema tag of the SYMBOL library projection both runners emit.
SYMBOL_LIBRARY_SCHEMA = "boardwise.symbol-library/1"
#: Schema tag of the DEVICE library projection both runners emit.
DEVICE_LIBRARY_SCHEMA = "boardwise.device-library/1"
#: Schema tag of the FOOTPRINT library projection both runners emit.
FOOTPRINT_LIBRARY_SCHEMA = "boardwise.footprint-library/1"
#: Schema tag of the declared-footprint resolution both runners emit.
FOOTPRINT_DECLARED_SCHEMA = "boardwise.footprint-declared/1"
#: Input tag of a declared IPC-2221 arithmetic batch (see `contracts/json/
#: review-math-sample-v1.schema.json`).
REVIEW_MATH_SAMPLE_SCHEMA = "boardwise.review-math-sample/1"
#: Output tag of the results one such batch projects.
REVIEW_MATH_SCHEMA = "boardwise.review-math/1"
#: The two operations a query may state, spelled as the functions they call.
WIDTH_OPERATION = "required_width_mil"
SPACING_OPERATION = "required_spacing_mil"
REVIEW_MATH_OPERATIONS = (WIDTH_OPERATION, SPACING_OPERATION)
#: The fields each operation takes. A query that states a field belonging to the
#: *other* operation is refused by name rather than read as a default: the JSON
#: Schema subset the contracts use cannot express the discriminated union, so the
#: runner states it.
WIDTH_QUERY_FIELDS = frozenset({"queryId", "operation", "amps", "inner", "thicknessMil"})
SPACING_QUERY_FIELDS = frozenset({"queryId", "operation", "differentialVolts"})
#: The only three keys a batch document may state. Checked here rather than left
#: to the schema alone, because the projection is also a public entry point: a
#: caller that hands it a dict never passed the schema gate, and an unrelated key
#: accepted at the root would be a field no consumer reads.
REVIEW_MATH_ROOT_FIELDS = frozenset({"schema", "name", "queries"})
#: The two refs a pin can be addressed by, as the sample contract's
#: ``pinKey`` enum states them (V3 ``.epro2`` vs eprj3).
SYMBOL_PIN_KEYS = ("zIndex", "pin_id")


def _required(mapping: dict[str, Any], key: str, where: str) -> Any:
    """A key the document must state; its absence is a request failure."""
    try:
        return mapping[key]
    except KeyError:
        raise ValueError(f"{where} is missing the required key {key!r}") from None


def _schema_name(kind: Any) -> str:
    """The schema file gating one case kind; an unknown kind is refused by name."""
    try:
        return SCHEMAS[kind]
    except (KeyError, TypeError):
        raise ValueError(f"unknown differential case kind: {kind!r}") from None


def _load_case_input(case: dict[str, Any], root: Path) -> Any:
    path = root / _required(case, "input", "a differential case")
    # The case input and the schema that gates it are both read through the one
    # strict loader: a `NaN`/`Infinity` token is not JSON, and Python's default
    # parser would accept a file the Rust side refuses.
    payload = load_path(path)
    schema = load_path(ROOT / "contracts" / "json" / _schema_name(case.get("kind")))
    assert_valid(payload, schema)
    return payload


def _preview_names(previews: list[str]) -> list[str]:
    """The final path segment of each preview, derived the way the Rust runner does.

    Rust's runner splits on both separators (`/` and a backslash) whatever the
    host OS is. `Path(item).name` does not: on POSIX a backslash is an ordinary
    character, so the same Windows-style preview projected as one long name there
    and as its basename on Windows. Normalizing first makes this host-independent
    and states the same rule the contract's preview pattern enforces.
    """
    return [item.replace("\\", "/").rsplit("/", 1)[-1] for item in previews]


def _epru_stream_projection(text: str) -> dict[str, Any]:
    """Project one ``.epru`` record stream — a second *view*, never a parser.

    The counts and the document split come from the real readers,
    :func:`~boardwise.parsers.epru_stream.split_documents` (which itself walks
    :func:`~boardwise.parsers.epru_stream.iter_epru_records`), so a differential
    mismatch can only ever be about the projection, never about a private copy
    of the framing rules. The per-line loop below re-reads each line **only** to
    recover what the stream scan does not hand back per record — the decoded
    type, body presence, and whether the body was empty — and it reads them from
    the same decoder with a throwaway :class:`ParseStats`, because folding those
    counts into the stream's own stats would count every record twice.

    Line numbers are the file's: the decoder numbers a one-line text from 0, so
    the loop's index replaces ``record.line_no``. A kept-document index is
    attached from the split's own ``records`` (each records its ``line_no``), so
    a record belongs to a document exactly when the splitter put it there.

    What is deliberately **not** emitted: bodies (presence only), the record types
    this parser has never seen (that is a drift signal on ``ParseStats``, not a
    projection field), and any reason a line was malformed — Python never
    classifies the failure, and a classification invented here would be a field
    the Rust side could only agree with by copying it.
    """
    stats = ParseStats()
    documents = split_documents(text, stats)
    owners: dict[int, int] = {}
    for index, document in enumerate(documents):
        for record in document.records:
            owners[record.line_no] = index
    records: list[dict[str, Any]] = []
    for line_no, line in enumerate(text.split("\n")):
        if not line:
            continue
        line_stats = ParseStats()
        decoded = list(iter_epru_records(line, line_stats))
        if not decoded:
            # Malformed: the line is still a record (both runners report the
            # same line count), it just carries no decoded field.
            records.append({
                "lineNo": line_no,
                "type": "",
                "hasBody": False,
                "emptyBody": False,
                "malformed": True,
            })
            continue
        record = decoded[0]
        item: dict[str, Any] = {
            "lineNo": line_no,
            "type": record.type,
            "hasBody": record.has_body,
            "emptyBody": line_stats.empty_body_records > 0,
            "malformed": False,
        }
        # ``docType`` lives in the **body** of a ``DOCHEAD``; ``str`` is what the
        # splitter counts in ``document_types``, so both say the same name.
        doc_type = (record.body or {}).get("docType") if record.type == "DOCHEAD" else None
        if doc_type is not None:
            item["docType"] = str(doc_type)
        owner = owners.get(line_no)
        if owner is not None:
            item["document"] = owner
        records.append(item)
    return {
        "schema": EPRU_STREAM_SCHEMA,
        "records": records,
        "total": stats.total_records,
        "malformed": stats.malformed_records,
        "emptyBody": stats.empty_body_records,
        "documents": [
            {"docType": document.doc_type, "recordCount": len(document.records)}
            for document in documents
        ],
        "documentTypes": dict(stats.document_types),
        "recordsByType": dict(stats.records_by_type),
    }


def _symbol_pin(symbol: _SymbolDef, number: str) -> dict[str, Any]:
    """One pin of a ``_SymbolDef``, in the projection's spelling.

    The point is **already canvas space**: ``_commit_symbol`` negates the stored
    y once (``_page_y``) and rounds to ``COORD_PRECISION``, so flipping it again
    here would be the second negation task 010c forbids. ``name``/``type`` are
    omitted rather than stated empty — a pin the library never named has no
    name, and ``""`` would be a value the Rust side could only reproduce by
    inventing the same placeholder.
    """
    point, ref = symbol.pins[number]
    pin: dict[str, Any] = {"point": [point[0], point[1]], "ref": ref}
    name = symbol.pin_names.get(number)
    if name:
        pin["name"] = name
    pin_type = symbol.pin_types.get(number)
    if pin_type:
        pin["type"] = pin_type
    return pin


def _symbol_library_projection(payload: dict[str, Any]) -> dict[str, Any]:
    """Project one ``.epru`` SYMBOL library — a second *view*, never a parser.

    Both counts and both merge rules come from the real reader:
    :func:`~boardwise.parsers.epru_stream.iter_epru_records` decodes the stream
    into the records the schematic parser consumes, and
    :func:`~boardwise.parsers.schematic._collect_symbols` turns those records
    into ``uuid -> _SymbolDef`` exactly as the review path does — including
    first-wins on a repeated uuid, its conflicting-document counter, and the
    dropped-pin counter for a run that ends with no number. Both counters come
    from the **same** :class:`~boardwise.core.geometry.ParseStats`, so a
    differential mismatch can only ever be about the projection.

    What is deliberately **not** emitted: the ``Pin Name``/``Pin Type`` of a pin
    that has no number (there is no key to file it under — it is counted, not
    projected), any record the symbol parser does not read, and the
    ``editVersion`` of a document (two copies that differ only there are the
    same symbol, and the counter already says so).
    """
    pin_key = payload["pinKey"]
    if pin_key not in SYMBOL_PIN_KEYS:
        raise ValueError(f"unknown symbol pinKey: {pin_key!r}")
    stats = ParseStats()
    records = list(iter_epru_records(payload["text"], stats))
    symbols = _collect_symbols(records, stats, pin_key=pin_key)
    return {
        "schema": SYMBOL_LIBRARY_SCHEMA,
        "pinKey": pin_key,
        "symbols": {
            uuid: {
                "title": symbol.title,
                "pins": {
                    number: _symbol_pin(symbol, number) for number in symbol.pins
                },
            }
            for uuid, symbol in symbols.items()
        },
        "pinsDroppedNoNumber": stats.pins_dropped_no_number,
        "conflictingDocuments": stats.conflicting_library_documents,
    }


def _device_library_projection(payload: dict[str, Any]) -> dict[str, Any]:
    """Project one ``.epru`` DEVICE library — a *view*, never a parser.

    Both the map and the one counter come from the real reader:
    :func:`~boardwise.parsers.epru_stream.iter_epru_records` decodes the stream
    into the records the schematic parser consumes, and
    :func:`~boardwise.parsers.schematic._collect_device_meta` turns those records
    into ``uuid -> meta`` exactly as the review path does — including the
    document's first ``META`` winning over its later ones, first-wins on a
    repeated uuid, and the conflicting-document counter for a later copy whose
    model-visible meta differs. The counter is read from the **same**
    :class:`~boardwise.core.geometry.ParseStats` the collector filled, so a
    differential mismatch can only ever be about the projection.

    The entries are emitted as the collector returns them, deliberately
    untranslated: what a DEVICE means to the model is decided in **one** place
    (``_collect_device_meta``), and a second spelling here would be a field the
    Rust side could only agree with by copying this projection instead of the
    reading. ``editVersion``, the element numbering and the order the records
    were written are outside the comparison on both sides.
    """
    stats = ParseStats()
    records = list(iter_epru_records(payload["text"], stats))
    devices = _collect_device_meta(records, stats)
    return {
        "schema": DEVICE_LIBRARY_SCHEMA,
        "devices": devices,
        "conflictingDocuments": stats.conflicting_library_documents,
    }


def _footprint_library_projection(payload: dict[str, Any]) -> dict[str, Any]:
    """Project one ``.epru`` FOOTPRINT library — a *view*, never a parser.

    The whole map comes from the real reader:
    :func:`~boardwise.parsers.schematic._collect_footprint_titles` walks the
    record stream itself and returns ``uuid -> title`` exactly as the review path
    reads it — only ``FOOTPRINT`` documents open a uuid, only a ``META`` fills it,
    the document's first ``META`` wins, and an empty title still occupies the
    entry. The titles are emitted as that reader returns them, deliberately
    untranslated.

    What is deliberately **not** emitted: a conflict or dropped-record counter.
    That reader is called with no :class:`~boardwise.core.geometry.ParseStats` and
    counts nothing, so a count here would be a number the Rust side could only
    agree with by inventing it. ``attributes``, ``editVersion``, the element
    numbering and the record order are outside the comparison on both sides.
    """
    return {
        "schema": FOOTPRINT_LIBRARY_SCHEMA,
        "footprints": _collect_footprint_titles(payload["text"]),
    }


def _footprint_declared_projection(payload: dict[str, Any]) -> dict[str, Any]:
    """Resolve one declared ``Footprint`` field against one ``.epru`` library.

    Both halves come from the readers the model path already uses, in the order
    it uses them: :func:`~boardwise.parsers.schematic._collect_footprint_titles`
    builds the archive's ``uuid -> title`` table from ``text``, and
    :func:`~boardwise.parsers.schematic._resolve_declared_footprint` answers what
    ``value`` declares against it. Nothing here re-states either rule — a name
    alone, an empty field and an id this archive does not name all stay
    "unresolved", and only a hit in the table names a footprint *and* keeps the
    raw id beside it.

    What is deliberately **not** emitted: which of the three branches fired. The
    pair ``(footprint, libraryId)`` already says it — ``""`` as the id is "not
    resolved", and a caller inferring more would be reading a second field the
    Rust side could only agree with by copying this projection.
    """
    titles = _collect_footprint_titles(payload["text"])
    footprint, library_id = _resolve_declared_footprint(payload["value"], titles)
    return {
        "schema": FOOTPRINT_DECLARED_SCHEMA,
        "footprint": footprint,
        "libraryId": library_id,
    }


def _math_number(query: dict[str, Any], key: str, where: str) -> float:
    """One required JSON number field of a query; a boolean is not a number."""
    if key not in query:
        raise ValueError(f"{where} is missing the required field {key!r}")
    value = query[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(
            f"{where}.{key} must be a JSON number, got {value!r}"
            f" ({type(value).__name__})"
        )
    if not math.isfinite(value):
        raise ValueError(f"{where}.{key} must be a finite number, got {value!r}")
    return float(value)


def _review_math_projection(payload: dict[str, Any]) -> dict[str, Any]:
    """Answer one batch of IPC-2221 queries with the rule module's own functions.

    A *second view*, never a second implementation: each query is evaluated by
    :func:`~boardwise.rules.pcb.ipc.required_width_mil` or
    :func:`~boardwise.rules.pcb.ipc.required_spacing_mil` — the same pure
    functions :class:`~boardwise.rules.pcb.ipc.TrackAmpacity` and
    :class:`~boardwise.rules.pcb.ipc.VoltageSpacing` call — so a differential
    mismatch can only ever be about the projection, never about a copy of the
    arithmetic. That includes every early return: a non-positive current answers
    ``0.0``, a voltage past :data:`~boardwise.rules.pcb.ipc.SPACING_TABLE_MAX_V`
    answers ``None``, and the spacing table keeps its own ``<= high`` walk.

    The input's defaults are the functions' defaults, stated once each:
    ``inner`` is ``false`` and ``thicknessMil`` is
    :data:`~boardwise.rules.pcb.ipc.COPPER_THICKNESS_MIL` (1.378, 1 oz). An
    explicit thickness must be **greater than 0** — a zero-thickness conductor
    would make the area-to-width division a ``ZeroDivisionError`` dressed as an
    answer — and every refusal below names the field it is about, in the shape
    the rest of this module's request failures use.

    ``displayMil`` is the projection's one human-readable convenience (one
    decimal place, the spelling the report's own messages use) and is explicitly
    **not** a new production report field: it exists so a differential case can
    pin what a reader would see beside the raw value, and ``None`` follows the
    value it describes.
    """
    if payload.get("schema") != REVIEW_MATH_SAMPLE_SCHEMA:
        raise ValueError(
            f"unsupported review-math-sample schema: {payload.get('schema')!r}"
        )
    unrelated = sorted(set(payload) - REVIEW_MATH_ROOT_FIELDS)
    if unrelated:
        raise ValueError(
            "a review-math-sample states only schema, name and queries, and this "
            f"one also states {unrelated}"
        )
    name = payload.get("name")
    if not isinstance(name, str) or not name:
        raise ValueError(
            f"a review-math-sample states a non-empty name, got {name!r}"
        )
    queries = payload.get("queries")
    if not isinstance(queries, list):
        raise ValueError(
            "a review-math-sample states a queries array, got "
            f"{type(queries).__name__}"
        )
    seen: set[str] = set()
    results: list[dict[str, Any]] = []
    for index, query in enumerate(queries):
        where = f"review-math-sample queries[{index}]"
        if not isinstance(query, dict):
            raise ValueError(f"{where} is a JSON object, got {type(query).__name__}")
        query_id = query.get("queryId")
        if not isinstance(query_id, str) or not query_id:
            raise ValueError(
                f"{where} states a non-empty string queryId, got {query_id!r}"
            )
        if query_id in seen:
            # Case-sensitive and unique: two answers filed under one id would make
            # the results array impossible to read back per query.
            raise ValueError(
                f"{where}.queryId {query_id!r} repeats an earlier queryId in this "
                "batch; queryId is case-sensitive and must be unique"
            )
        seen.add(query_id)
        operation = query.get("operation")
        if operation not in REVIEW_MATH_OPERATIONS:
            raise ValueError(
                f"{where}.operation {operation!r} is not one of "
                f"{list(REVIEW_MATH_OPERATIONS)}"
            )
        allowed = WIDTH_QUERY_FIELDS if operation == WIDTH_OPERATION else SPACING_QUERY_FIELDS
        unrelated = sorted(set(query) - allowed)
        if unrelated:
            raise ValueError(
                f"{where} states field(s) {unrelated} that operation "
                f"{operation!r} does not take (it takes "
                f"{sorted(allowed - {'queryId', 'operation'})})"
            )
        if operation == WIDTH_OPERATION:
            amps = _math_number(query, "amps", where)
            inner = query.get("inner", False)
            if not isinstance(inner, bool):
                raise ValueError(
                    f"{where}.inner must be a JSON boolean, got {inner!r}"
                    f" ({type(inner).__name__})"
                )
            thickness = (
                _math_number(query, "thicknessMil", where)
                if "thicknessMil" in query
                else COPPER_THICKNESS_MIL
            )
            if thickness <= 0.0:
                raise ValueError(
                    f"{where}.thicknessMil must be greater than 0, got {thickness!r}"
                )
            value = required_width_mil(amps, inner=inner, thickness_mil=thickness)
        else:
            value = required_spacing_mil(
                _math_number(query, "differentialVolts", where)
            )
        results.append({
            "queryId": query_id,
            "operation": operation,
            "value": value,
            "displayMil": None if value is None else format(value, ".1f"),
        })
    return {"schema": REVIEW_MATH_SCHEMA, "results": results}


def project_payload(kind: str, payload: Any) -> dict[str, Any]:
    """Emit the language-neutral projection from an already-parsed payload.

    Separate from :func:`project_case` so the fixture generator can project the
    exact sanitized object it is about to publish, before any file exists — the
    expected value can then never describe a file other than the one written.
    """
    if kind == "review-report-projection":
        summary = payload["summary"]
        return {
            "schema": payload["schema"],
            "completionVerdict": payload["completion"]["verdict"],
            "summaryExitCode": summary["exitCode"],
            "findingCount": len(payload["findings"]),
            "errorCount": summary["errorCount"],
            "warnCount": summary["warnCount"],
            "infoCount": summary["infoCount"],
            "evidenceDelivery": payload["evidence"]["delivery"]["status"],
        }
    if kind == "layout-plan-geometry":
        plan = LayoutPlan.from_dict(payload)
        return {
            "geometrySha256": plan.geometry_sha256(),
            "partCount": len(plan.parts),
            "segmentCount": len(plan.segments),
            "junctionCount": len(plan.junctions),
            "labelCount": len(plan.labels),
            "powerSymbolCount": len(plan.power_symbols),
            "textCount": len(plan.texts),
        }
    if kind == "compile-result-projection":
        return {
            "command": payload["command"],
            "ok": payload["ok"],
            "candidateCount": len(payload["candidates"]),
            "failureCount": len(payload["failures"]),
            "previewNames": _preview_names(payload["previews"]),
        }
    if kind == "compile-page-result-projection":
        # A page document holds pages. `candidateCount` belongs to the module
        # shape, so the page projection counts what this document actually states
        # rather than renaming it into a field the producer never wrote.
        return {
            "command": payload["command"],
            "ok": payload["ok"],
            "pageCount": len(payload["pages"]),
            "failureCount": len(payload["failures"]),
            "previewNames": _preview_names(payload["previews"]),
        }
    if kind == "lint-result-projection":
        return {
            "source": payload["source"],
            "exitCode": payload["exitCode"],
            "errorCount": payload["counts"]["ERROR"],
            "findingCount": len(payload["findings"]),
            "textReadable": payload["textReadable"],
        }
    if kind == "epru-stream-sample":
        return _epru_stream_projection(payload["text"])
    if kind == "symbol-library-sample":
        return _symbol_library_projection(payload)
    if kind == "device-library-sample":
        return _device_library_projection(payload)
    if kind == "footprint-library-sample":
        return _footprint_library_projection(payload)
    if kind == "footprint-declared-sample":
        return _footprint_declared_projection(payload)
    if kind == MATH_KIND:
        return _review_math_projection(payload)
    raise ValueError(f"unknown differential case kind: {kind!r}")


def project_case(case: dict[str, Any], root: Path) -> dict[str, Any]:
    """Read one input and emit the language-neutral, deliberately small projection."""
    return project_payload(case["kind"], _load_case_input(case, root))


def run_cases(cases_path: Path, root: Path, runner: str = "python") -> dict[str, Any]:
    book = load_path(cases_path)
    if not isinstance(book, dict):
        raise ValueError(f"a case book is a JSON object, got {type(book).__name__}")
    if book.get("schema") != "boardwise.differential-cases/1":
        raise ValueError(f"unsupported case-book schema: {book.get('schema')!r}")
    cases = book.get("cases")
    if not isinstance(cases, list):
        # A book with no case list has nothing to compare; say so instead of
        # leaving the caller with a KeyError it cannot act on.
        raise ValueError(
            f"case book {str(cases_path)!r} states no cases array "
            f"(got {type(cases).__name__})"
        )
    rows = []
    for index, case in enumerate(cases):
        where = f"case book cases[{index}]"
        if not isinstance(case, dict):
            raise ValueError(f"{where} is a JSON object, got {type(case).__name__}")
        case_id = _required(case, "id", where)
        expected = _required(case, "expected", where)
        actual = project_case(case, root)
        row: dict[str, Any] = {"id": case_id}
        if case.get("kind") == MATH_KIND:
            # 621A: the one kind whose rows state their kind, and the one whose
            # width values are compared with the 1e-9 tolerance. Both decisions
            # are taken by tools.differential_compare, so the runner that produced
            # the row and the comparator that judged it cannot disagree.
            row["kind"] = MATH_KIND
            row["ok"] = math_case_ok(actual, expected)
        else:
            # Type-strict on purpose: Python's `==` calls True == 1 and
            # 95.0 == 95 equal, so a golden that spells a boolean as 1 would pass
            # here and fail on the Rust side. The bytes are the contract.
            row["ok"] = canonical_bytes(actual) == canonical_bytes(expected)
        row["actual"] = actual
        row["expected"] = expected
        rows.append(row)
    return {
        "schema": "boardwise.differential-report/1",
        "runner": runner,
        "ok": all(row["ok"] for row in rows),
        "cases": rows,
    }


def failure_envelope(error: BaseException) -> dict[str, Any]:
    """The ``boardwise.cli-result/1`` document one request failure is stated in.

    No ``payload``: a failure states no result, exactly like the Rust CLI's
    ``CliResult::failure``. The message is this machine's own diagnostic, labelled
    by the kind of failure — an OS error keeps the OS wording and the path, a
    schema refusal keeps its error list.
    """
    message = str(error).strip() or type(error).__name__
    if isinstance(error, ContractValidationError):
        label = "contract error"
    elif isinstance(error, json.JSONDecodeError):
        label = "JSON error"
    elif isinstance(error, OSError):
        label = "I/O error"
    else:
        label = "invalid request"
    return {
        "schema": CLI_RESULT_SCHEMA,
        "command": "differential",
        "exitCode": ERROR_EXIT_CODE,
        "error": {"code": "BAD_REQUEST", "message": f"{label}: {message}"},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", default=str(ROOT / "contracts" / "differential" / "cases.json"))
    parser.add_argument("--root", default=str(ROOT), help="Case input root (usually the repository).")
    parser.add_argument("--output", default="", help="Also write the full report as structured JSON.")
    # Usage errors stay argparse's own (see the module docstring): this batch pins
    # the runner's failures, not the abbreviation, help text and error wording the
    # Rust side still spells its own way, so `parse_args` is outside the handler
    # on purpose.
    args = parser.parse_args()
    try:
        report = run_cases(Path(args.cases), Path(args.root))
        text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        # Write before printing: a failed write must leave stdout empty, so nobody
        # reading stdout sees a report that contradicts the exit code.
        if args.output:
            write_text_lf(Path(args.output), text)
    except (ContractValidationError, OSError, ValueError) as error:
        # One envelope, stderr, exit 2 — the same failure surface the Rust CLI has
        # (F5). Never a traceback: a script is allowed to branch on this.
        sys.stderr.write(
            json.dumps(failure_envelope(error), ensure_ascii=False, indent=2) + "\n"
        )
        return ERROR_EXIT_CODE
    print(text, end="")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
