"""621D5 — the surviving EPRU **record lines** and the ``pcb-design-stream`` batch.

621D4 sent the library as decoded ``{type,id,body}`` objects: Python built one
dict per record, JSON-encoded each, and the backend decoded each again. The
semantics were right and the cost was Python-side object surgery, so 621D5 keeps
the *same* document set, the *same* consistency decisions and the *same* answer,
and changes only what crosses the seam — the original line the record was read
from.

What this file is the contract for:

* **§2 the raw carrier** — ``Epro2Source.raw_chunks`` / ``raw_origins`` /
  ``raw_stream``: one chunk for an ``.epro2`` archive, one chunk per
  ``pcb/**/*.epcb2`` for an ``.eprj3`` folder, nothing at all for a hand-built
  source, and never part of ``repr``/``eq``.
* **§2 the fragment** — the surviving records' own lines, sliced out of *that
  document's own chunk* at its own ``line_no``: no ``DOCHEAD``, no empty body, no
  re-encoded body, and never a line from the other board.
* **§3 the request** — ``domain="pcb-design-stream"``, ``libraryDocuments`` rows
  of ``{docType,uuid,text}``, work items counted in non-empty fragment lines, an
  empty fragment still travelling.
* **§4/§5 the answer** — read by D4's own decoder, so the two transports cannot
  answer two differently-shaped libraries; the stream's answer domain is the
  stream's, and D4's canonical domain is not mixed into it.
* **§5 the choice** — a source with raw text uses the stream, a hand-built source
  keeps D4's canonical records; ``off`` starts no process either way.

The stub here answers **both** transports from one independent reading: a
``pcb-design-stream`` request is decoded line by line back into D4's records and
answered by D4's own test-side assembler (``test_621d4``'s ``library_answer``).
That is what makes "raw and canonical answer the same thing" a comparison of two
transports rather than a comparison of one assembler with itself.

The real binary is exercised at the end: the only skip condition is **no binary
at all**. A binary that answers ``pcb-design`` but not ``pcb-design-stream``
fails these tests — a stale build is a red, not a skip.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import pytest

from boardwise.core import boardjson, designjson, libraryjson
from boardwise.core import reviewmath as core_reviewmath
from boardwise.core.architecture import generate_architecture
from boardwise.core.modeljson import Identity
from boardwise.engines.review import run_review
from boardwise.parsers.epro2_model import (
    build_design_model,
    device_metas,
    footprint_titles,
    symbol_pin_names,
)
from boardwise.parsers.eprj3 import load_eprj3_pcb_source
from boardwise.parsers.epru import (
    DEVICE_DOC_TYPE,
    PCB_DOC_TYPE,
    Epro2Source,
    PcbContext,
    load_epro2_source,
)
from boardwise.parsers.epru_stream import ParseStats, split_documents

from test_038f4_eprj3_pcb_source import _head, _record, _write_project  # noqa: E402
from test_621d4_pcb_design_library import (  # noqa: E402
    _at,
    _board_stream,
    board_answer,
    declarations_answer,
    library_answer,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
BOARDS = {
    "ROBOT": FIXTURES / "ProPrj_ROBOT ctrl FOC_2026-09-16.epro2",
    "LLC": FIXTURES / "llc_board.epro2",
    "SECOND": FIXTURES / "ProPrj_毕设FOC驱动板_v1.0.0_2026-10-07.epro2",
}
#: A backup saved before layout: a library and no PCB document at all.
NO_PCB = FIXTURES / "ch340_golden.epro2"


def _rust_binary() -> Path | None:
    for candidate in core_reviewmath.binary_candidates({}):
        if candidate.is_file():
            return candidate
    return None


RUST = _rust_binary()
requires_rust = pytest.mark.skipif(
    RUST is None,
    reason=(
        "the Rust boardwise-cli is not built in this checkout "
        "(`cargo build -p boardwise-cli`); off/require is the one comparison a "
        "Python-only run cannot answer"
    ),
)


# --------------------------------------------------------------------------
# the stub: both transports, answered from one independent reading
# --------------------------------------------------------------------------


def _fragment_records(text: str) -> list[dict]:
    """One fragment decoded back into D4's ``{type,id,body}`` rows.

    Deliberately the **narrowest** reading: split the line the way the format
    documents it, decode both halves, keep what a record is. It cannot repair,
    reorder or drop anything — so if a fragment lost a line or carried a
    ``DOCHEAD``, the answer below changes and the tests say so.
    """
    rows: list[dict] = []
    for line in text.split("\n"):
        if not line:
            continue
        core = line[:-1] if line.endswith("|") else line
        envelope_text, _, body_text = core.partition("||")
        envelope = json.loads(envelope_text)
        rows.append(
            {
                "type": str(envelope.get("type", "")),
                "id": envelope.get("id"),
                "body": json.loads(body_text) if body_text.strip() else None,
            }
        )
    return rows


def _canonical_request(request: dict) -> dict:
    """The same batch as a D4 ``pcb-design`` document, records decoded."""
    documents: list[dict] = []
    for document in request["documents"]:
        design_input = document["designInput"]
        documents.append(
            {
                "queryId": document["queryId"],
                "identity": document["identity"],
                "designInput": {
                    "project": design_input["project"],
                    "placements": design_input["placements"],
                    "pads": design_input["pads"],
                    "padNets": design_input["padNets"],
                    "libraryDocuments": [
                        {
                            "docType": item["docType"],
                            "uuid": item["uuid"],
                            "records": _fragment_records(item["text"]),
                        }
                        for item in design_input["libraryDocuments"]
                    ],
                },
            }
        )
    return {
        "schema": request["schema"],
        "domain": libraryjson.DOMAIN,
        "documents": documents,
    }


def stream_answer(request: dict) -> dict:
    """The ``pcb-design-stream`` answer: D4's assembler over the decoded lines."""
    answer = library_answer(_canonical_request(request))
    answer["domain"] = libraryjson.STREAM_DOMAIN
    return answer


def _responding(*, calls=None, mutate=None):
    """A ``process`` stand-in: record the call, then answer every domain."""

    def run(argv, payload, timeout):
        import subprocess

        request = json.loads(payload.decode("utf-8"))
        if calls is not None:
            calls.append({"argv": list(argv), "request": request, "payload": payload})
        domain = request.get("domain")
        if domain == libraryjson.STREAM_DOMAIN:
            answer = stream_answer(request)
        elif domain == libraryjson.DOMAIN:
            answer = library_answer(request)
        elif domain == "pcb-declarations":
            answer = declarations_answer(request)
        elif domain == boardjson.DOMAIN:
            # 621D6: production asks declarations + designInput in one domain.
            answer = board_answer(request)
        else:  # pragma: no cover - a new domain is a change this stub must see
            raise AssertionError(f"the stub answers no {domain!r} domain")
        if mutate is not None and domain == libraryjson.STREAM_DOMAIN:
            mutate(answer)
        return subprocess.CompletedProcess(
            argv, 0, json.dumps(answer, ensure_ascii=False).encode("utf-8"), b""
        )

    return run


def _boom(*_args, **_kwargs):  # pragma: no cover - it must never run
    raise AssertionError("this batch must not start a process")


@pytest.fixture
def require(monkeypatch):
    """``require`` mode with a stubbed process; yields the recorded calls."""
    calls: list[dict] = []
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(calls=calls))
    return calls


@pytest.fixture
def stub(monkeypatch):
    """A stubbed process with **no** mode set — for the adapter's own tests."""
    calls: list[dict] = []
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(calls=calls))
    return calls


def _stream_calls(calls) -> list[dict]:
    return [
        call
        for call in calls
        if call["request"].get("domain") == libraryjson.STREAM_DOMAIN
    ]


def _board_calls(calls) -> list[dict]:
    """621D6's ``pcb-board`` batches — what production asks for a build."""
    return [
        call for call in calls if call["request"].get("domain") == boardjson.DOMAIN
    ]


def _domains(calls) -> list[str]:
    return [call["request"].get("domain") for call in calls]


# --------------------------------------------------------------------------
# synthetic sources, with and without raw text
# --------------------------------------------------------------------------


def _raw_source(*chunks: str, project_meta: dict | None = None) -> Epro2Source:
    """One source decoded chunk by chunk, carrying each chunk verbatim.

    This is the loader's own shape (a chunk list plus a document→chunk map), so a
    multi-file source here resets ``line_no`` per chunk exactly as ``.eprj3``
    does — which is the bug the map exists to prevent.
    """
    stats = ParseStats(source="<synthetic>")
    documents: list = []
    origins: dict[int, int] = {}
    for index, chunk in enumerate(chunks):
        for document in split_documents(chunk, stats, consistent=True):
            documents.append(document)
            origins[id(document)] = index
    return Epro2Source(
        source="<synthetic>",
        stats=stats,
        documents=documents,
        project_meta=project_meta or {"title": "synthetic"},
        raw_chunks=tuple(chunks),
        raw_origins=origins,
    )


def _plain_source(text: str) -> Epro2Source:
    """A hand-built source: documents decoded, no raw text kept (D4's shape)."""
    stats = ParseStats(source="<synthetic>")
    return Epro2Source(
        source="<synthetic>",
        stats=stats,
        documents=split_documents(text, stats, consistent=True),
        project_meta={"title": "synthetic"},
    )


def _read_records(document) -> list:
    """The records the library read actually looks at — D5's projection rule.

    ``DEVICE`` / ``FOOTPRINT`` state their title in a ``META``; ``SYMBOL`` states
    pins in ``PIN`` and their names in ``ATTR``. Everything else in a library
    document (graphics, pads, text, marks) is carried by the file and read by
    nobody, so it is not carried in a batch. Stated here from the *readers'* own
    scope rather than imported from the module under test.
    """
    kinds = {
        "DEVICE": {"META"},
        "FOOTPRINT": {"META"},
        "SYMBOL": {"PIN", "ATTR"},
    }
    return [
        record
        for record in document.records
        if record.type != "DOCHEAD"
        and record.body is not None
        and record.type in kinds[document.doc_type]
    ]


def _pcb(source: Epro2Source, uuid: str | None = None):
    for document in source.documents_of_type(PCB_DOC_TYPE):
        if uuid is None or document.uuid == uuid:
            return document
    raise AssertionError(f"no PCB document {uuid!r} in this source")


def _empty_connectivity() -> designjson.Connectivity:
    return designjson.Connectivity(project={})


def _identity() -> Identity:
    return Identity("s.epro2", "pcb1", None, "4.1.94")


def _stream_documents(source: Epro2Source):
    from boardwise.parsers.epro2_model import _stream_library  # noqa: PLC0415

    return _stream_library(source)


def _library_source_documents(source: Epro2Source) -> list:
    """The source documents the stream batch carries, in D4's order.

    Same walk and same skip rules as ``_library_documents`` — that is the point:
    the two transports carry one **set** of documents, so the only thing left to
    differ is how each record's body crosses the seam.
    """
    from boardwise.parsers.epro2_model import (  # noqa: PLC0415
        _SKIP_DOCUMENT,
        _document_uuid,
    )

    out: list = []
    for document in source.documents:
        if document.doc_type not in libraryjson.LIBRARY_DOC_TYPES:
            continue
        if _document_uuid(document) is _SKIP_DOCUMENT:
            continue
        out.append(document)
    return out


def _canonical_documents(source: Epro2Source):
    from boardwise.parsers.epro2_model import _library_documents  # noqa: PLC0415

    return _library_documents(source)


def _library_shape(devices, footprints, symbols):
    """The three library tables in one comparable shape.

    ``device_metas`` answers ``DeviceMeta`` and the batch answers
    ``libraryjson.Device``; the fields are the same three, so the comparison is
    on fields rather than on two dataclasses that only happen to agree.
    """
    return (
        {uuid: (device.title, dict(device.attributes)) for uuid, device in devices.items()},
        dict(footprints),
        {uuid: dict(table) for uuid, table in symbols.items()},
    )


def _explicit_stream_library(source: Epro2Source, document=None):
    """The stream batch, asked for **by name** — D5 as an explicit alternative.

    Production never calls this: :func:`boardwise.parsers.epro2_model.build_design_model`
    and the public library APIs pin D4's canonical transport, because the
    measured raw-line batch was slower. The API stays so the two transports can
    be differenced, and it is fed the same projection (:func:`_stream_library`)
    the production path uses inside itself.
    """
    from boardwise.parsers.epro2_model import (  # noqa: PLC0415
        _connectivity_input,
        _document_identity,
        _stream_library,
    )

    target = document if document is not None else source.first_document(PCB_DOC_TYPE)
    stream = _stream_library(source)
    assert stream is not None, "this source carries no raw text"
    return libraryjson.build_stream(
        _document_identity(source, target),
        _connectivity_input(source.pcb_context() or PcbContext(), source.project_meta),
        stream,
    )


# --------------------------------------------------------------------------
# 1. §2 the raw carrier
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(BOARDS))
def test_an_epro2_backup_keeps_one_raw_chunk(name):
    source = load_epro2_source(BOARDS[name])
    assert len(source.raw_chunks) == 1
    # the archive holds one stream: every document answers that chunk, and no
    # document had to be mapped by hand
    assert source.raw_origins == {}
    for document in source.documents:
        assert source.raw_origin(document) == 0
        assert source.raw_stream(document) == source.raw_chunks[0]


def test_the_raw_text_is_outside_repr_and_equality():
    plain = Epro2Source(source="s", project_meta={})
    carrying = Epro2Source(source="s", project_meta={}, raw_chunks=("secret-line",))
    # the raw text is the *input* of the read, not part of the parsed payload
    assert plain == carrying
    assert "secret-line" not in repr(carrying)
    assert "raw_chunks" not in repr(carrying)
    assert "raw_origins" not in repr(carrying)


def test_a_hand_built_source_answers_no_raw_stream():
    source = _plain_source(_board_stream())
    document = _pcb(source)
    assert source.raw_chunks == ()
    assert source.raw_origin(document) is None
    assert source.raw_stream(document) is None


def test_a_document_of_an_unknown_chunk_is_never_guessed():
    """A multi-chunk source that never placed a document answers ``None``.

    Guessing chunk 0 would slice the document's line numbers out of the *other*
    board's file — the exact cross-board read the map exists to prevent.
    """
    chunks = (_board_stream(uuid="a"), _board_stream(uuid="b"))
    placed = split_documents(chunks[0], ParseStats())
    source = Epro2Source(
        source="<synthetic>",
        documents=placed,
        raw_chunks=chunks,
        # no origin recorded: a multi-chunk source has no default chunk
        raw_origins={},
    )
    assert source.raw_origin(placed[0]) is None
    assert source.raw_stream(placed[0]) is None
    assert source.raw_stream(None) is None
    # one chunk is the `.epro2` shape, where every document is that chunk's
    single = _raw_source(chunks[0])
    assert single.raw_origin(_pcb(single)) == 0


def test_an_eprj3_project_maps_each_board_file_to_its_own_chunk(tmp_path):
    root = _write_project(
        tmp_path / "proj",
        pcb={
            "pcb/PCB1.epcb2": _board_stream(uuid="a", title="PCB1"),
            "pcb/boards/PCB2.epcb2": _board_stream(uuid="b", title="PCB2"),
        },
    )
    source = load_eprj3_pcb_source(root)
    assert len(source.raw_chunks) == 2
    paths = source.project_meta["pcbPaths"]
    # ``pcb/boards/…`` sorts before ``pcb/PCB…`` on Windows' case-insensitive
    # path order, so the map is asserted per document rather than by position
    assert sorted(Path(path).name for path in paths) == ["PCB1.epcb2", "PCB2.epcb2"]
    for document in source.documents_of_type(PCB_DOC_TYPE):
        origin = source.raw_origin(document)
        assert origin in (0, 1)
        assert Path(paths[origin]).name == f"PCB{1 if document.uuid == 'a' else 2}.epcb2"
        assert source.raw_stream(document) == source.raw_chunks[origin]
        assert f'"uuid":"{document.uuid}"' in source.raw_stream(document)
    for document in source.documents:
        assert source.raw_origin(document) in (0, 1)
        assert source.raw_stream(document) in source.raw_chunks


# --------------------------------------------------------------------------
# 2. §2 the fragment: this document's own surviving lines
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(BOARDS))
def test_the_fragment_is_the_document_s_own_original_lines(name):
    source = load_epro2_source(BOARDS[name])
    chunk_lines = source.raw_chunks[0].split("\n")
    stream = _stream_documents(source)
    assert stream, "a real backup carries library documents"
    checked = 0
    for item in stream:
        document = next(
            candidate
            for candidate in source.documents
            if candidate.doc_type == item.doc_type and candidate.uuid == item.uuid
        )
        surviving = _read_records(document)
        lines = item.text.split("\n") if item.text else []
        assert len(lines) == len(surviving)
        # every line is byte-identical to the line at that record's own line_no
        for record, line in zip(surviving, lines):
            assert line == chunk_lines[record.line_no]
            assert json.loads(line.split("||")[0])["type"] == record.type
        checked += 1
    assert checked == len(stream)


def test_the_fragment_carries_no_dochead_and_no_empty_body():
    text = "\n".join(
        [
            _head("PCB", "pcb-uuid", "4.1.60"),
            _record({"type": "META", "id": "META"}, {"title": "PCB1", "docType": 3}),
            _head("SYMBOL", "sym1", "1.0.0"),
            _record({"type": "PIN", "id": "pin-1"}, {"zIndex": 1}),
            # an empty body states nothing and is dropped by the consistency view
            _record({"type": "ATTR", "id": "empty"}, None),
            # hand-written: the file says 1.50, and a re-serialised body would
            # say 1.5 — the backend must parse what the file said
            '{"type":"ATTR","id":"a1"}||{"key":"Pin Number","power":1.50}|',
            _record({"type": "POLY", "id": "poly-1"}, {"path": [[0, 0], [1, 1]]}),
        ]
    )
    source = _raw_source(text)
    (item,) = _stream_documents(source)
    assert item.doc_type == "SYMBOL"
    assert "DOCHEAD" not in item.text
    assert item.text.split("\n") == [
        _record({"type": "PIN", "id": "pin-1"}, {"zIndex": 1}),
        '{"type":"ATTR","id":"a1"}||{"key":"Pin Number","power":1.50}|',
    ]
    assert '1.5|' not in item.text


def test_the_batch_carries_only_the_records_the_library_reads(monkeypatch, require):
    """72% of a real library's lines state nothing the read looks at.

    ``DEVICE`` / ``FOOTPRINT`` are read for their ``META`` and ``SYMBOL`` for its
    ``PIN`` / ``ATTR``; the graphics, pads, text and marks a library document also
    carries are never looked at. They still cross the seam today, so this is the
    one projection that shrinks both transports — and it must not change a single
    library table or model field.
    """
    lines = [
        _head("PCB", "pcb-uuid", "4.1.60"),
        _record({"type": "META", "id": "META"}, {"title": "PCB1", "docType": 3}),
        _head("DEVICE", "dev1", "1.0.0"),
        _record({"type": "META", "id": "META"}, {"title": "10k"}),
        # every one of these is a real record type that a library document
        # carries and that no reader of it looks at
        _record({"type": "POLY", "id": "d-poly"}, {"path": [[0, 0], [1, 1]]}),
        _record({"type": "PAD", "id": "d-pad"}, {"num": "1", "width": 1.0}),
        _record({"type": "RECT", "id": "d-rect"}, {"dotX1": 0, "dotY1": 0}),
        _record({"type": "STRING", "id": "d-str"}, {"text": "10k"}),
        _head("FOOTPRINT", "fp1", "1.0.0"),
        _record({"type": "META", "id": "META"}, {"title": "R0805"}),
        _record({"type": "PAD", "id": "f-pad"}, {"num": "1", "width": 1.0}),
        _record({"type": "LINE", "id": "f-line"}, {"startX": 0, "startY": 0}),
        _record({"type": "RECT", "id": "f-rect"}, {"dotX1": 0, "dotY1": 0}),
        _head("SYMBOL", "sym1", "1.0.0"),
        _record({"type": "PIN", "id": "pin-1"}, {"zIndex": 1}),
        _at("Pin Number", "1", "pin-1", record_id="attr-n1"),
        _at("Pin Name", "A", "pin-1", record_id="attr-n2"),
        _record({"type": "POLY", "id": "s-poly"}, {"path": [[0, 0], [1, 1]]}),
        _record({"type": "RECT", "id": "s-rect"}, {"dotX1": 0, "dotY1": 0}),
    ]
    text = "\n".join(lines)
    source = _raw_source(text)
    canonical = _canonical_documents(source)
    stream = _stream_documents(source)

    # the same documents, the same order — and only the records the read uses
    assert [(item.doc_type, item.uuid) for item in stream] == [
        (item.doc_type, item.uuid) for item in canonical
    ]
    kinds = {item.doc_type: [record.type for record in item.records] for item in canonical}
    assert kinds == {
        "DEVICE": ["META"],
        "FOOTPRINT": ["META"],
        "SYMBOL": ["PIN", "ATTR", "ATTR"],
    }
    for item in stream:
        assert _fragment_records(item.text) == [
            {"type": record.type, "id": record.id, "body": record.body}
            for asked in canonical
            if asked.doc_type == item.doc_type and asked.uuid == item.uuid
            for record in _read_records(
                next(
                    document
                    for document in source.documents
                    if document.doc_type == item.doc_type and document.uuid == item.uuid
                )
            )
        ]
        for gone in ("POLY", "PAD", "RECT", "STRING", "LINE"):
            assert gone not in item.text

    # 19 records in the source, 5 carried: the work items are what is parsed
    assert sum(len(item.records) for item in canonical) == 5
    assert sum(sum(1 for line in item.text.split("\n") if line) for item in stream) == 5
    assert len(lines) == 19

    # and the library and the board are untouched by the projection
    library = libraryjson.build_stream(
        _identity(),
        _empty_connectivity(),
        stream,
    )
    assert library.devices["dev1"].title == "10k"
    assert library.footprints == {"fp1": "R0805"}
    assert library.symbols == {"sym1": {"1": "A"}}
    assert _stream_calls(require)


def test_an_eliminated_version_never_reaches_the_fragment():
    """Only the consistency view's winner travels — with *its* own line."""
    old = _record(
        {"type": "META", "id": "META", "ticket": 1}, {"title": "old-title"}
    )
    new = _record(
        {"type": "META", "id": "META", "ticket": 7}, {"title": "new-title"}
    )
    text = "\n".join(
        [
            _head("PCB", "pcb-uuid", "4.1.60"),
            _record({"type": "META", "id": "META"}, {"title": "PCB1", "docType": 3}),
            _head("DEVICE", "dev1", "1.0.0"),
            old,
            new,
        ]
    )
    source = _raw_source(text)
    (item,) = _stream_documents(source)
    assert item.text == new
    assert "old-title" not in item.text


def test_a_document_left_with_nothing_travels_empty():
    text = "\n".join(
        [
            _head("DEVICE", "dev1", "1.0.0"),
            _record({"type": "ATTR", "id": "x"}, None),
            _head("PCB", "pcb-uuid", "4.1.60"),
            _record({"type": "META", "id": "META"}, {"title": "PCB1"}),
        ]
    )
    source = _raw_source(text)
    (item,) = _stream_documents(source)
    assert (item.doc_type, item.uuid, item.text) == ("DEVICE", "dev1", "")


@pytest.mark.parametrize("name", sorted(BOARDS))
def test_the_stream_library_and_the_canonical_library_agree(name):
    """The two transports carry the same documents, in the same order, with the
    same records — that is what makes them two transports and not two readings."""
    source = load_epro2_source(BOARDS[name])
    stream = _stream_documents(source)
    canonical = _canonical_documents(source)
    assert [(item.doc_type, item.uuid) for item in stream] == [
        (item.doc_type, item.uuid) for item in canonical
    ]
    for item, asked in zip(stream, canonical):
        assert _fragment_records(item.text) == [
            {"type": record.type, "id": record.id, "body": record.body}
            for record in asked.records
        ]
    # the work items are the same count on both transports: DOCHEAD and empty
    # bodies are dropped on both, and nothing else is
    assert sum(
        sum(1 for line in item.text.split("\n") if line) for item in stream
    ) == sum(len(item.records) for item in canonical)


def _pcb_or_library_board(source: Epro2Source):
    """The board document a library-only source is asked under (or ``None``)."""
    return source.first_document(PCB_DOC_TYPE)


# --------------------------------------------------------------------------
# 3. §3 the request document
# --------------------------------------------------------------------------


def test_the_stream_request_is_one_closed_document(stub):
    libraryjson.build_stream(
        _identity(),
        _empty_connectivity(),
        [
            libraryjson.StreamDocument(
                doc_type="DEVICE",
                uuid="dev1",
                text=_record({"type": "META", "id": "META"}, {"title": "10k"}),
            )
        ],
    )
    (call,) = _stream_calls(stub)
    assert call["argv"][1] == "model"
    request = call["request"]
    assert set(request) == {"schema", "domain", "documents"}
    assert request["schema"] == "boardwise.canonical-model-input/1"
    assert request["domain"] == "pcb-design-stream"
    (document,) = request["documents"]
    assert set(document) == {"queryId", "identity", "designInput"}
    assert document["queryId"] == "pcb0"
    design_input = document["designInput"]
    # the library half is fragments, and the three board tables are D3's own
    assert set(design_input) == {
        "project",
        "placements",
        "pads",
        "padNets",
        "libraryDocuments",
    }
    (row,) = design_input["libraryDocuments"]
    assert set(row) == {"docType", "uuid", "text"}
    assert row["uuid"] == "dev1"
    assert row["text"].startswith('{"type":"META"')


def test_an_empty_fragment_still_travels(stub):
    """A document whose records all vanished is a document, not a missing one."""
    library = libraryjson.build_stream(
        _identity(),
        _empty_connectivity(),
        [libraryjson.StreamDocument(doc_type="FOOTPRINT", uuid="fp1", text="")],
    )
    (call,) = _stream_calls(stub)
    (row,) = call["request"]["documents"][0]["designInput"]["libraryDocuments"]
    assert row == {"docType": "FOOTPRINT", "uuid": "fp1", "text": ""}
    # the backend answered an empty library and the decoder read it as one
    assert library.devices == {}
    assert library.footprints == {}
    assert library.symbols == {}


def test_the_work_items_are_the_non_empty_fragment_lines(monkeypatch):
    monkeypatch.setattr(libraryjson, "MAX_WORK_ITEMS", 4)
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    with pytest.raises(libraryjson.LibraryContractError, match="work items"):
        libraryjson.build_stream(
            _identity(),
            _empty_connectivity(),
            [
                libraryjson.StreamDocument(
                    doc_type="DEVICE", uuid="dev1", text="a\nb\nc\nd\ne"
                )
            ],
        )


def test_a_blank_line_is_not_a_work_item(require):
    """A fragment's trailing newline is the file's, not a record to parse."""
    libraryjson.build_stream(
        _identity(),
        _empty_connectivity(),
        [
            libraryjson.StreamDocument(
                doc_type="DEVICE",
                uuid="dev1",
                text=_record({"type": "META", "id": "META"}, {"title": "10k"}) + "\n",
            )
        ],
    )
    assert len(_stream_calls(require)) == 1


def test_a_batch_with_no_document_starts_no_process(monkeypatch):
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    assert libraryjson.connect_stream([]) == []


def test_a_stream_answer_must_be_the_stream_domain(monkeypatch):
    def mutate(answer: dict) -> None:
        answer["domain"] = libraryjson.DOMAIN

    monkeypatch.setattr(
        core_reviewmath, "_run_process", _responding(mutate=mutate)
    )
    with pytest.raises(libraryjson.LibraryContractError, match="domain"):
        libraryjson.build_stream(
            _identity(),
            _empty_connectivity(),
            [libraryjson.StreamDocument(doc_type="DEVICE", uuid="dev1", text="")],
        )


def test_a_stream_answer_must_carry_one_result_per_document(monkeypatch):
    def mutate(answer: dict) -> None:
        answer["results"] = []

    monkeypatch.setattr(
        core_reviewmath, "_run_process", _responding(mutate=mutate)
    )
    with pytest.raises(libraryjson.LibraryContractError, match="result"):
        libraryjson.build_stream(
            _identity(),
            _empty_connectivity(),
            [libraryjson.StreamDocument(doc_type="DEVICE", uuid="dev1", text="")],
        )


# --------------------------------------------------------------------------
# 4. §5 production is the canonical transport, whatever the source carries
# --------------------------------------------------------------------------


def test_production_require_asks_the_canonical_domain(require):
    """A source **with** raw text still gets D4's canonical batch (621D5 ruling).

    Measured: the raw-line batch was slower than the canonical one (0.5274s vs
    0.1726s after the same projection), so the stream is not production. Having
    the text is not a reason to use it.
    """
    source = _raw_source(_board_stream(uuid="a", title="PCB1"))
    assert source.raw_chunks, "this source does carry raw text"
    build_design_model(source)
    domains = _domains(require)
    assert boardjson.DOMAIN in domains
    assert libraryjson.STREAM_DOMAIN not in domains
    (call,) = _board_calls(require)
    rows = call["request"]["documents"][0]["designInput"]["libraryDocuments"]
    assert set(rows[0]) == {"docType", "uuid", "records"}


def test_a_hand_built_source_keeps_the_canonical_batch(require):
    assert _plain_source(_board_stream()).raw_chunks == ()
    build_design_model(_plain_source(_board_stream()))
    domains = _domains(require)
    assert boardjson.DOMAIN in domains
    assert libraryjson.STREAM_DOMAIN not in domains


def test_the_public_library_apis_read_the_canonical_batch(require):
    source = _raw_source(_board_stream(uuid="a"))
    devices = device_metas(source)
    footprints = footprint_titles(source)
    symbols = symbol_pin_names(source)
    assert devices["dev1"].title == "10k"
    assert footprints == {"fp1": "R0805"}
    assert symbols == {"sym1": {"1": "A"}}
    assert len(_board_calls(require)) == 3
    assert libraryjson.STREAM_DOMAIN not in _domains(require)


def test_off_the_production_and_the_explicit_stream_all_agree(monkeypatch, require):
    """Three readings of one source: ``off``, production, explicit stream.

    The stream is not a mode and not a default — it is one API a caller can ask
    for by name (:func:`boardwise.core.libraryjson.build_stream`), and its
    library and board have to be the production ones, field for field.
    """
    text = _board_stream(uuid="a", title="PCB1")
    source = _raw_source(text)
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    off = build_design_model(source)
    off_library = (device_metas(source), footprint_titles(source), symbol_pin_names(source))

    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    production = build_design_model(source)
    production_library = (
        device_metas(source),
        footprint_titles(source),
        symbol_pin_names(source),
    )
    explicit = _explicit_stream_library(source)

    assert production == off
    assert production_library == off_library
    assert explicit.model == production
    assert explicit.model == off
    assert _library_shape(
        explicit.devices, explicit.footprints, explicit.symbols
    ) == _library_shape(*production_library)
    # and the explicit call is the only one that asked for the stream domain
    assert libraryjson.STREAM_DOMAIN in _domains(require)
    assert boardjson.DOMAIN in _domains(require)



@pytest.mark.parametrize("name", sorted(BOARDS))
def test_off_starts_no_process_even_with_raw_text(monkeypatch, name):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    source = load_epro2_source(BOARDS[name])
    assert build_design_model(source).components
    assert device_metas(source) and footprint_titles(source) and symbol_pin_names(source)


def test_a_build_without_a_board_starts_no_process(monkeypatch):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    source = load_epro2_source(NO_PCB)
    model = build_design_model(source)
    assert model.components == {}
    assert model.nets == {}
    assert model.raw == {"project": dict(source.project_meta)}


# --------------------------------------------------------------------------
# 5. V4: several chunks, one line numbering each
# --------------------------------------------------------------------------


def test_two_chunks_do_not_share_line_numbers():
    """``line_no`` restarts per file; each document is sliced from **its** chunk.

    Both files put the DEVICE document at the same line numbers and disagree on
    its title, so a fragment taken from the merged stream — or from the wrong
    chunk — would hand one board's title over as the other's document.
    """
    first = _board_stream(uuid="a", title="PCB1")
    second = _board_stream(uuid="b", title="PCB2").replace('"10k"', '"47k"')
    source = _raw_source(first, second)
    stream = _stream_documents(source)
    canonical = _canonical_documents(source)

    # one **set** of documents, in one order — the transport does not choose it
    assert [(item.doc_type, item.uuid) for item in stream] == [
        (item.doc_type, item.uuid) for item in canonical
    ]
    devices = [item.text for item in stream if item.doc_type == "DEVICE"]
    assert len(devices) == 2
    assert "10k" in devices[0] and "47k" not in devices[0]
    assert "47k" in devices[1] and "10k" not in devices[1]
    # the same record sits at the same line_no in both files — that is the trap
    assert len(devices[0].split("\n")) == len(devices[1].split("\n"))

    # every fragment is byte-identical to the line at its own document's line_no,
    # taken from that document's own chunk
    carried = _library_source_documents(source)
    assert len(carried) == len(stream) == len(canonical)
    for item, asked, document in zip(stream, canonical, carried):
        chunk = source.raw_stream(document)
        assert chunk is source.raw_chunks[source.raw_origin(document)]
        lines = chunk.split("\n")
        surviving = _read_records(document)
        assert item.text.split("\n") == [lines[record.line_no] for record in surviving]
        assert _fragment_records(item.text) == [
            {"type": record.type, "id": record.id, "body": record.body}
            for record in asked.records
        ]


def test_a_chunk_with_no_library_still_carries_the_source_library(monkeypatch, require):
    """A board whose own file holds no library is not answered from nothing.

    D4 walks ``source.documents`` and ignores which file a document came from;
    the stream must carry the same set, so the bare chunk's board is answered
    from the library that exists in the source — exactly as ``off`` and the
    production canonical batch answer it.
    """
    full = _board_stream(uuid="a", title="PCB1")
    bare = "\n".join(
        [
            _head("PCB", "b", "4.1.60"),
            _record({"type": "META", "id": "META"}, {"title": "PCB2", "docType": 3}),
        ]
    )
    source = _raw_source(full, bare)
    stream = _stream_documents(source)
    canonical = _canonical_documents(source)
    assert [(item.doc_type, item.uuid) for item in stream] == [
        (item.doc_type, item.uuid) for item in canonical
    ]
    assert {(item.doc_type, item.uuid) for item in stream} == {
        ("DEVICE", "dev1"),
        ("FOOTPRINT", "fp1"),
        ("SYMBOL", "sym1"),
    }

    # the bare board: production is canonical, and the explicit stream carries
    # that same library rather than an empty one
    bare_board = _pcb(source, "b")
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    off = build_design_model(source, bare_board)
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    production = build_design_model(source, bare_board)
    assert production == off
    assert boardjson.DOMAIN in _domains(require)
    explicit = _explicit_stream_library(source, bare_board)
    assert set(explicit.devices) == {"dev1"}
    assert explicit.footprints == {"fp1": "R0805"}
    assert explicit.symbols == {"sym1": {"1": "A"}}
    production_library = (
        device_metas(source),
        footprint_titles(source),
        symbol_pin_names(source),
    )
    assert _library_shape(
        explicit.devices, explicit.footprints, explicit.symbols
    ) == _library_shape(*production_library)
    assert libraryjson.STREAM_DOMAIN in _domains(require)




# --------------------------------------------------------------------------
# 6. a synthetic eprj3 project, one board and two
# --------------------------------------------------------------------------


def test_a_synthetic_eprj3_board_round_trips_through_the_stream(tmp_path, monkeypatch):
    root = _write_project(
        tmp_path / "proj", pcb={"pcb/PCB1.epcb2": _board_stream(uuid="a")}
    )
    source = load_eprj3_pcb_source(root)
    assert len(source.raw_chunks) == 1
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    off = build_design_model(source)
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding())
    required = build_design_model(load_eprj3_pcb_source(root))
    assert required == off
    assert list(off.nets) == ["GND"]


def test_a_two_board_project_answers_each_board_canonically(
    tmp_path, monkeypatch
):
    """Two files, two boards: production asks the canonical domain once per board.

    The per-file chunk map is still what the *stream* is sliced with — each
    fragment comes from its own file — but a build never reaches for it.
    """
    root = _write_project(
        tmp_path / "proj",
        pcb={
            "pcb/PCB1.epcb2": _board_stream(uuid="a", title="PCB1"),
            "pcb/boards/PCB2.epcb2": _board_stream(uuid="b", title="PCB2"),
        },
    )
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    source = load_eprj3_pcb_source(root)
    boards = source.documents_of_type(PCB_DOC_TYPE)
    off = [build_design_model(source, document) for document in boards]

    calls: list[dict] = []
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(calls=calls))
    required = [build_design_model(source, document) for document in boards]
    assert required == off
    assert not _stream_calls(calls)
    canonical = _board_calls(calls)
    assert len(canonical) == 2
    for call in canonical:
        (document,) = call["request"]["documents"]
        library = document["designInput"]["libraryDocuments"]
        assert {row["uuid"] for row in library} == {"dev1", "fp1", "sym1"}
        assert all("records" in row for row in library)

    # the stream's own addressing: each copy is sliced from its own file, and the
    # two copies of dev1 are the two files' own lines
    stream = _stream_documents(source)
    devices = [item for item in stream if item.doc_type == "DEVICE" and item.uuid == "dev1"]
    assert len(devices) == 2
    carried = [document for document in _library_source_documents(source)
               if document.doc_type == "DEVICE" and document.uuid == "dev1"]
    for item, document in zip(devices, carried):
        chunk = source.raw_stream(document)
        lines = chunk.split(chr(10))
        assert item.text.split(chr(10)) == [
            lines[record.line_no] for record in _read_records(document)
        ]


# --------------------------------------------------------------------------
# 7. the real binary: §7's matrix, off == require
# --------------------------------------------------------------------------


@requires_rust
@pytest.mark.parametrize("name", sorted(BOARDS))
def test_real_require_answers_canonically_and_matches_off(monkeypatch, name):
    """Library, model, findings and architecture: ``off`` == ``require`` (§6, §7).

    The transport is asserted, not assumed: a spy on the one process call records
    the domains the run actually asked, and production has to ask the canonical
    one **even here**, where the source carries every raw chunk the stream would
    need (621D5's ruling: the stream measured slower, so it is not production).
    """
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    source = load_epro2_source(BOARDS[name])
    off_library = (
        device_metas(source),
        footprint_titles(source),
        symbol_pin_names(source),
    )
    off = build_design_model(load_epro2_source(BOARDS[name]))
    assert off.components

    seen: list[str | None] = []
    real_run = core_reviewmath._run_process

    def spy(argv, payload, timeout):
        seen.append(json.loads(payload.decode("utf-8")).get("domain"))
        return real_run(argv, payload, timeout)

    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", spy)
    fresh = load_epro2_source(BOARDS[name])
    required_library = (
        device_metas(fresh),
        footprint_titles(fresh),
        symbol_pin_names(fresh),
    )
    required = build_design_model(load_epro2_source(BOARDS[name]))

    assert boardjson.DOMAIN in seen
    assert libraryjson.STREAM_DOMAIN not in seen
    assert required_library == off_library
    assert required == off
    assert asdict(required) == asdict(off)

    off_findings = run_review(off)
    assert run_review(required) == off_findings
    off_architecture = generate_architecture(off)
    required_architecture = generate_architecture(required)
    assert required_architecture.markdown == off_architecture.markdown
    assert required_architecture.section == off_architecture.section


@requires_rust
@pytest.mark.parametrize("name", sorted(BOARDS))
def test_real_explicit_stream_answers_the_same_board(monkeypatch, name):
    """The stream, asked for by name against the real binary, off the anchors.

    Same source, same projection, same answer: this is what makes the stream a
    usable *differential* API even though it is not the production path.
    """
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    off = build_design_model(load_epro2_source(BOARDS[name]))
    off_library = _library_shape(
        device_metas(load_epro2_source(BOARDS[name])),
        footprint_titles(load_epro2_source(BOARDS[name])),
        symbol_pin_names(load_epro2_source(BOARDS[name])),
    )

    seen: list[str | None] = []
    real_run = core_reviewmath._run_process

    def spy(argv, payload, timeout):
        seen.append(json.loads(payload.decode("utf-8")).get("domain"))
        return real_run(argv, payload, timeout)

    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", spy)
    explicit = _explicit_stream_library(load_epro2_source(BOARDS[name]))

    # the context is D2's batch; the library and the board are the stream's, and
    # the canonical library domain is never asked on this path
    assert seen == ["pcb-declarations", libraryjson.STREAM_DOMAIN]
    assert explicit.model == off
    assert _library_shape(
        explicit.devices, explicit.footprints, explicit.symbols
    ) == off_library


@requires_rust
def test_real_require_answers_a_two_board_folder(monkeypatch, tmp_path):
    """V4: two files, two chunks, two boards — and the same two models."""
    root = _write_project(
        tmp_path / "proj",
        pcb={
            "pcb/PCB1.epcb2": _board_stream(uuid="a", title="PCB1"),
            "pcb/boards/PCB2.epcb2": _board_stream(uuid="b", title="PCB2"),
        },
    )
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    source = load_eprj3_pcb_source(root)
    documents = source.documents_of_type(PCB_DOC_TYPE)
    off = [build_design_model(source, document) for document in documents]

    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    required = [build_design_model(source, document) for document in documents]
    assert required == off
    by_uuid = {document.uuid: model for document, model in zip(documents, required)}
    assert list(by_uuid["a"].nets) == ["GND"]
    assert list(by_uuid["b"].nets) == ["GND"]
