"""621D6 — declarations + library + DesignModel in **one** ``pcb-board`` batch.

What this file pins, in the task book's order:

* **one process, not two** (§1) — a fresh ``build_design_model`` under
  ``require`` asks ``pcb-board`` exactly once, and a later
  ``build_board_geometry`` over the same source asks nothing (the cached,
  backfilled context is shared);
* **the deferral** (§4) — a deferred context has no declaration tables, starts
  no ``pcb-declarations`` batch and runs no Python ``LAYER`` / ``LAYER_PHYS`` /
  ``NET`` branch, while every other table (placements, pads, padNets, tracks,
  vias, pours, silk) and the finished geometry are unchanged;
* **the backfill** (§4) — the answer's three tables replace ``layers`` /
  ``stackup`` / ``net_meta`` on the **same** ``PcbContext``, before the build
  returns, so ``BoardGeometry`` and the model read one object; ``off`` refuses
  to defer at all and starts no process;
* **the document and the answer** (§2, §3) — one closed document carrying D2's
  declaration records beside D4's ``designInput``, one closed result carrying
  ``declarations`` / ``library`` / ``design``; an identity, a declaration kind,
  a declaration row, an empty declaration array and the result count are all
  checked, and a disagreement is a named refusal that never falls back;
* **both consumers and the library APIs** (§5) — ROBOT, LLC and the second
  public board keep their D3–D5 hashes for declarations, library, model,
  geometry, ``run_review``, ``generate_architecture``, ``identify_diff_pairs``
  and ``read_stackup``; the public library APIs ask the same domain with **no**
  declaration records and take its library half;
* **the V4 seam** (§6) — a synthetic ``.eprj3`` with one and with two boards:
  two boards, two batches, each under its own identity.

The stub answers ``pcb-board`` by composing D4's own ``declarations_answer`` and
``library_answer`` — two readings this repository already writes out — so this
file adds no third answer and cannot drift from D3/D4/D5's.

Nothing here widens an existing test: D2–D5's own domains, documents and
negative controls stay where 621D2–621D5 wrote them, and ``off`` keeps its
frozen hashes.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
import subprocess

import pytest

from boardwise.core import boardjson, reviewmath as core_reviewmath
from boardwise.core.architecture import generate_architecture
from boardwise.core.highspeed import identify_diff_pairs
from boardwise.core.measure import read_stackup
from boardwise.engines.review import run_review
from boardwise.parsers.epro2_model import (
    _connectivity_input,
    _document_identity,
    _library_documents,
    build_design_model,
    device_metas,
    footprint_titles,
    symbol_pin_names,
)
from boardwise.parsers.eprj3 import load_eprj3_pcb_source
from boardwise.parsers.epru import (
    PCB_DOC_TYPE,
    PcbContext,
    build_board_geometry,
    declaration_records,
    load_epro2_source,
)
from boardwise.parsers.epru import DeferredDeclarationsError, Epro2Source

from test_621d4_pcb_design_library import (  # noqa: E402
    BOARDS,
    LIBRARY_ANCHORS,
    MODEL_ANCHORS,
    _board_stream,
    _library_stream,
    _source,
    board_answer,
    declarations_answer,
)
from test_038f4_eprj3_pcb_source import _write_project  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
NO_PCB = FIXTURES / "ch340_golden.epro2"

#: §5's ROBOT number: 121 D2 declaration records (+ 2066 D4 items = 2187).
ROBOT_DECLARATIONS = 121
#: §5's ROBOT declaration tables, unchanged by D6.
ROBOT_TABLES = (62, 13, 46)


def _rust_binary() -> Path | None:
    for candidate in core_reviewmath.binary_candidates({}):
        if candidate.is_file():
            return candidate
    return None


RUST = _rust_binary()
#: The **only** skip condition: no binary at all. A binary that predates this
#: batch (no ``pcb-board`` domain) must fail these tests — a stale build is a
#: red, not a skip.
requires_rust = pytest.mark.skipif(
    RUST is None,
    reason=(
        "the Rust boardwise-cli is not built in this checkout "
        "(`cargo build -p boardwise-cli`); off/require is the one comparison a "
        "Python-only run cannot answer"
    ),
)


def _digest(value: object) -> str:
    payload = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


# --------------------------------------------------------------------------
# the stub: the same two readings, composed under 621D6's domain
# --------------------------------------------------------------------------


def _responding(*, calls=None, mutate=None, raw=None):
    """A ``process`` stand-in: record the call, answer ``pcb-board``.

    Any other domain is refused **by name**, so a production path that went back
    to asking D2 or D4 separately fails here instead of passing quietly.
    """

    def run(argv, payload, timeout):
        request = json.loads(payload.decode("utf-8"))
        domain = request.get("domain")
        if calls is not None:
            calls.append({"argv": list(argv), "request": request, "payload": payload})
        if raw is not None:
            return subprocess.CompletedProcess(argv, 0, raw, b"")
        if domain != boardjson.DOMAIN:  # pragma: no cover - fails by name
            raise AssertionError(
                f"621D6 asks one {boardjson.DOMAIN!r} batch; this one asked "
                f"{domain!r}. The old domains stay for their own direct APIs"
            )
        answer = board_answer(request)
        if mutate is not None:
            mutate(answer)
        return subprocess.CompletedProcess(
            argv, 0, json.dumps(answer, ensure_ascii=False).encode("utf-8"), b""
        )

    return run


def _boom(*_args, **_kwargs):  # pragma: no cover - it must never run
    raise AssertionError("this batch must not start a process")


@pytest.fixture
def require(monkeypatch):
    calls: list[dict] = []
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(calls=calls))
    return calls


@pytest.fixture
def off(monkeypatch):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    return None


def _asked(source: Epro2Source, document=None) -> boardjson.Query:
    """This backup's one document, read the way ``epro2_model`` reads it."""
    target = document if document is not None else source.first_document(PCB_DOC_TYPE)
    context = source.pcb_context()
    return boardjson.query(
        boardjson.QUERY_ID,
        _document_identity(source, target),
        () if target is None else declaration_records(target),
        _connectivity_input(PcbContext() if context is None else context, source.project_meta),
        _library_documents(source),
    )


def _tables(context: PcbContext) -> tuple[int, int, int]:
    return (len(context.layers), len(context.stackup), len(context.net_meta))


# --------------------------------------------------------------------------
# 1. one process, and the document that carries both halves
# --------------------------------------------------------------------------


def test_a_fresh_build_asks_one_pcb_board_batch(require):
    model = build_design_model(load_epro2_source(BOARDS["ROBOT"]))
    assert [call["request"]["domain"] for call in require] == ["pcb-board"]
    request = require[0]["request"]
    assert set(request) == {"schema", "domain", "documents"}
    assert request["schema"] == "boardwise.canonical-model-input/1"
    (document,) = request["documents"]
    assert set(document) == {"queryId", "identity", "declarations", "designInput"}
    assert document["queryId"] == "pcb0"
    assert len(document["declarations"]) == ROBOT_DECLARATIONS
    design_input = document["designInput"]
    assert set(design_input) == {
        "project",
        "placements",
        "pads",
        "padNets",
        "libraryDocuments",
    }
    assert len(design_input["placements"]) == 49
    assert len(design_input["pads"]) == 221
    assert len(design_input["padNets"]) == 233
    # §5: D2's 121 + D4's 2066 work items, the library counted once
    assert (
        len(document["declarations"])
        + len(design_input["placements"])
        + len(design_input["pads"])
        + len(design_input["padNets"])
        + sum(len(row["records"]) for row in design_input["libraryDocuments"])
    ) == 2187
    assert _digest(asdict(model)) == MODEL_ANCHORS["ROBOT"]["model"]


def test_the_declaration_records_are_d2s_kinds_in_file_order(require):
    build_design_model(load_epro2_source(BOARDS["ROBOT"]))
    (document,) = require[0]["request"]["documents"]
    kinds = [row["kind"] for row in document["declarations"]]
    assert set(kinds) <= {"layer", "stackup", "net"}
    for row in document["declarations"]:
        assert set(row) == {"kind", "key", "body"}
        if row["kind"] == "net":
            assert isinstance(row["key"], str) and row["key"]
        else:
            assert isinstance(row["key"], int) and not isinstance(row["key"], bool)


# --------------------------------------------------------------------------
# 2. the deferral: geometry without the three tables, no D2, no process
# --------------------------------------------------------------------------


def test_a_deferred_context_defers_the_three_tables_and_nothing_else(monkeypatch):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    source = load_epro2_source(BOARDS["ROBOT"])
    context = source.pcb_context(defer_declarations=True)
    assert context.declarations_pending is True
    assert _tables(context) == (0, 0, 0)
    # every other table is the walk's own, full reading
    assert len(context.placements) == 49
    assert len(context.pads) == 221
    assert context.tracks and context.vias
    assert context.pad_nets_by_pin
    # and its own declaration branches never ran: those three kinds are still
    # "read" (they travel in the batch), so they are not unconsumed either
    assert "LAYER" not in source.stats.unconsumed_types
    assert "NET" not in source.stats.unconsumed_types


def test_off_refuses_to_defer_and_starts_no_process(off):
    source = load_epro2_source(BOARDS["ROBOT"])
    with pytest.raises(ValueError, match="require"):
        source.pcb_context(defer_declarations=True)


def test_a_plain_context_after_a_deferred_walk_is_whole(monkeypatch):
    """A deferred cache nobody filled is still answered — from D2, not left empty."""

    def run(argv, payload, timeout):
        request = json.loads(payload.decode("utf-8"))
        assert request["domain"] == "pcb-declarations"
        answer = declarations_answer(request)
        return subprocess.CompletedProcess(
            argv, 0, json.dumps(answer, ensure_ascii=False).encode("utf-8"), b""
        )

    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", run)
    source = load_epro2_source(BOARDS["ROBOT"])
    deferred = source.pcb_context(defer_declarations=True)
    assert deferred.layers == {}
    # the historic question still gets the historic answer, on the same object
    whole = source.pcb_context()
    assert whole is deferred
    assert _tables(whole) == ROBOT_TABLES
    assert whole.declarations_pending is False


# --------------------------------------------------------------------------
# 3. the backfill: same context, same geometry, declarations from the answer
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(BOARDS))
def test_require_fills_the_same_context_and_keeps_the_geometry(monkeypatch, name):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    off_source = load_epro2_source(BOARDS[name])
    off_context = off_source.pcb_context()
    off_geometry = _digest(asdict(build_board_geometry(off_source)))

    calls: list[dict] = []
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(calls=calls))
    source = load_epro2_source(BOARDS[name])
    model = build_design_model(source)
    context = source.pcb_context()
    assert context.declarations_pending is False
    assert len(calls) == 1

    def rows(entries):
        return [asdict(entry) for entry in entries]

    assert rows(context.layers.values()) == rows(off_context.layers.values())
    assert rows(context.stackup) == rows(off_context.stackup)
    assert rows(context.net_meta.values()) == rows(off_context.net_meta.values())
    assert _digest(asdict(model)) == MODEL_ANCHORS[name]["model"]
    # the geometry reads the same context and asks nothing: one batch per source
    geometry = build_board_geometry(source)
    assert _digest(asdict(geometry)) == off_geometry
    assert len(calls) == 1


def test_the_declaration_consumers_read_the_backfilled_tables(monkeypatch, require):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom, raising=False)
    off_board = build_board_geometry(load_epro2_source(BOARDS["ROBOT"]))
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(calls=require))
    source = load_epro2_source(BOARDS["ROBOT"])
    model = build_design_model(source)
    board = build_board_geometry(source)
    assert (len(board.layers), len(board.stackup), len(board.net_meta)) == ROBOT_TABLES
    assert identify_diff_pairs(board) == identify_diff_pairs(off_board)
    assert identify_diff_pairs(board), "ROBOT declares a diff pair"
    assert read_stackup(board).copper_layers
    assert len(run_review(model)) == MODEL_ANCHORS["ROBOT"]["findings_count"]
    assert len(generate_architecture(model).section["slots"]) == (
        MODEL_ANCHORS["ROBOT"]["slots"]
    )
    assert len(require) == 1


# --------------------------------------------------------------------------
# 4. the public library APIs: the same domain, the library half
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(BOARDS))
def test_the_library_apis_ask_one_board_with_no_declarations(require, name):
    source = load_epro2_source(BOARDS[name])
    devices = device_metas(source)
    footprints = footprint_titles(source)
    symbols = symbol_pin_names(source)
    assert len(require) == 3
    anchor = LIBRARY_ANCHORS[name]
    assert (len(devices), len(footprints), len(symbols)) == (
        anchor["devices"],
        anchor["footprints"],
        anchor["symbols"],
    )
    for call in require:
        assert call["request"]["domain"] == "pcb-board"
        (document,) = call["request"]["documents"]
        # no board was walked, so nothing is declared — and the library still is
        assert document["declarations"] == []
        assert document["designInput"]["placements"] == []
        assert document["designInput"]["libraryDocuments"]


def test_a_backup_with_no_pcb_keeps_its_library(require):
    source = load_epro2_source(NO_PCB)
    assert source.pcb_context() is None
    assert device_metas(source)
    (document,) = require[0]["request"]["documents"]
    assert document["declarations"] == []
    assert document["identity"]["boardUuid"] == ""


def test_a_build_without_a_board_starts_no_process(monkeypatch):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    source = load_epro2_source(NO_PCB)
    model = build_design_model(source)
    assert model.components == {}
    assert model.raw == {"project": dict(source.project_meta)}


def test_an_empty_batch_starts_no_process(monkeypatch):
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    assert boardjson.board([]) == []


# --------------------------------------------------------------------------
# 5. the answer is closed: every disagreement is a named refusal
# --------------------------------------------------------------------------


def _set(path, value):
    def mutate(answer: dict) -> None:
        target = answer
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value

    return mutate


def _drop(path, key):
    def mutate(answer: dict) -> None:
        target = answer
        for step in path:
            target = target[step]
        target.pop(key)

    return mutate


def _add(path, key, value):
    def mutate(answer: dict) -> None:
        target = answer
        for step in path:
            target = target[step]
        target[key] = value

    return mutate


BOARD = ("results", 0)
DECLARATIONS = ("results", 0, "declarations")
STACKUP_ROW = {
    "layerId": 1,
    "zIndex": 0,
    "material": "FR4",
    "thickness": 1.6,
    "permittivity": 0.0,
    "lossTangent": None,
}
NET_ROW = {
    "name": "GND",
    "diffPair": None,
    "diffPositive": None,
    "equalLengthGroup": None,
    "netClass": None,
    "declaredDiffWidth": None,
    "declaredDiffGap": None,
}


@pytest.mark.parametrize(
    "mutate, message",
    [
        (_set(("schema",), "boardwise.canonical-model/2"), "schema"),
        (_set(("domain",), "pcb-design"), "domain"),
        (_set(BOARD + ("queryId",), "pcb1"), "queryId"),
        (_set(BOARD + ("identity", "boardUuid"), "another"), "identity"),
        (_drop(BOARD, "declarations"), "missing"),
        (_add(BOARD, "input", {}), "unknown field"),
        (_drop(DECLARATIONS, "layers"), "missing"),
        (_set(DECLARATIONS + ("layers",), [{"layerId": 1}]), "missing"),
        (
            _set(
                DECLARATIONS + ("layers",),
                [{"layerId": True, "name": "", "layerType": ""}],
            ),
            "not a JSON integer",
        ),
        (_set(DECLARATIONS + ("stackup",), [STACKUP_ROW]), "never 0.0"),
        (_set(DECLARATIONS + ("netMeta",), [dict(NET_ROW, name="")]), "empty"),
        (_set(DECLARATIONS + ("netMeta",), [{"name": "GND"}]), "missing"),
        (_set(DECLARATIONS + ("netMeta",), [dict(NET_ROW, diffPositive="false")]), "bool"),
    ],
)
def test_a_bad_declaration_half_is_refused(monkeypatch, mutate, message):
    # 621E5: the context parse stays Python, so the one process asked here is
    # `boardjson.board`'s own `pcb-board` batch and nothing else.
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(mutate=mutate))
    source = _source(_board_stream())
    with pytest.raises(boardjson.BoardContractError, match=message):
        boardjson.board([_asked(source)])


def test_an_empty_declarations_array_is_a_legal_answer(monkeypatch):
    """「传输了空集合」 and 「未传输」 are different answers (§2)."""

    def mutate(answer: dict) -> None:
        answer["results"][0]["declarations"] = {
            "layers": [],
            "stackup": [],
            "netMeta": [],
        }

    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(mutate=mutate))
    (board,) = boardjson.board([_asked(_source(_board_stream()))])
    assert (board.declarations.layers, board.declarations.stackup) == ({}, [])
    assert board.declarations.net_meta == {}
    assert board.library.model.components


def test_a_result_count_that_disagrees_with_the_batch_is_refused(monkeypatch):
    def mutate(answer: dict) -> None:
        answer["results"].append(dict(answer["results"][0]))

    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(mutate=mutate))
    # 621E5: as above — the batch under test is `boardjson.board`'s, so the
    # context parse is declared Python and adds no second batch.
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    with pytest.raises(boardjson.BoardContractError, match="result"):
        boardjson.board([_asked(_source(_board_stream()))])


# --------------------------------------------------------------------------
# 6. the V4 seam: one synthetic board and two, under their own identities
# --------------------------------------------------------------------------


def test_a_synthetic_eprj3_board_is_one_batch_with_its_own_library(tmp_path, require):
    root = _write_project(
        tmp_path / "single", pcb={"pcb/PCB1.epcb2": _board_stream(uuid="a")}
    )
    model = build_design_model(load_eprj3_pcb_source(root))
    assert list(model.components) == ["R1"]
    assert [
        (pin.number, pin.name, pin.net) for pin in model.components["R1"].pins
    ] == [("1", "A", "GND")]
    (call,) = require
    (document,) = call["request"]["documents"]
    assert document["identity"]["boardUuid"] == "a"
    assert document["designInput"]["libraryDocuments"]
    assert document["declarations"] == []


def test_two_synthetic_boards_are_two_batches_under_their_own_identities(
    tmp_path, require
):
    root = _write_project(
        tmp_path / "proj",
        pcb={
            "pcb/PCB1.epcb2": _board_stream(uuid="a", title="PCB1"),
            "pcb/boards/PCB2.epcb2": _board_stream(uuid="b", title="PCB2"),
        },
    )
    source = load_eprj3_pcb_source(root)
    documents = source.documents_of_type(PCB_DOC_TYPE)
    models = [build_design_model(source, document) for document in documents]
    assert len(require) == 2
    assert sorted(
        call["request"]["documents"][0]["identity"]["boardUuid"] for call in require
    ) == ["a", "b"]
    assert [model.components["R1"].value for model in models] == ["10k", "10k"]


# --------------------------------------------------------------------------
# 7. the real binary: one process, and every consumer unchanged
# --------------------------------------------------------------------------


@requires_rust
@pytest.mark.parametrize("name", sorted(BOARDS))
def test_real_require_is_one_pcb_board_process_and_matches_off(monkeypatch, name):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    off_source = load_epro2_source(BOARDS[name])
    off_model = build_design_model(off_source)
    off_library = (
        device_metas(off_source),
        footprint_titles(off_source),
        symbol_pin_names(off_source),
    )
    off_geometry = build_board_geometry(off_source)

    seen: list[str] = []
    real_run = core_reviewmath._run_process

    def spy(argv, payload, timeout):
        seen.append(json.loads(payload.decode("utf-8")).get("domain"))
        return real_run(argv, payload, timeout)

    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", spy)
    source = load_epro2_source(BOARDS[name])
    model = build_design_model(source)
    # one process for the build, and none while the model is being built
    assert seen == ["pcb-board"]
    context = source.pcb_context()
    assert context.declarations_pending is False
    board = build_board_geometry(source)
    assert seen == ["pcb-board"]
    assert _digest(asdict(board)) == _digest(asdict(off_geometry))
    assert _digest(asdict(model)) == _digest(asdict(off_model))
    assert (len(board.layers), len(board.stackup), len(board.net_meta)) == (
        len(off_geometry.layers),
        len(off_geometry.stackup),
        len(off_geometry.net_meta),
    )
    required_library = (
        device_metas(source),
        footprint_titles(source),
        symbol_pin_names(source),
    )
    assert required_library == off_library
    assert seen == ["pcb-board"] * 4

    assert run_review(model) == run_review(off_model)
    required_architecture = generate_architecture(model)
    off_architecture = generate_architecture(off_model)
    assert required_architecture.markdown == off_architecture.markdown
    assert required_architecture.section == off_architecture.section
    assert identify_diff_pairs(board) == identify_diff_pairs(off_geometry)
    assert read_stackup(board) == read_stackup(off_geometry)


@requires_rust
def test_real_require_keeps_two_synthetic_boards_apart(tmp_path, monkeypatch):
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

    seen: list[str] = []
    real_run = core_reviewmath._run_process

    def spy(argv, payload, timeout):
        request = json.loads(payload.decode("utf-8"))
        seen.append(
            f"{request['domain']}:{request['documents'][0]['identity']['boardUuid']}"
        )
        return real_run(argv, payload, timeout)

    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", spy)
    fresh = load_eprj3_pcb_source(root)
    required = [build_design_model(fresh, document) for document in fresh.documents_of_type(PCB_DOC_TYPE)]
    assert [asdict(model) for model in required] == [asdict(model) for model in off]
    # two boards, two batches, each under its own identity — in whatever order
    # `pcb_files` lists the folder, and never merged into one document
    assert sorted(seen) == ["pcb-board:a", "pcb-board:b"]


# --------------------------------------------------------------------------
# 8. review: a pending context in `off` is a refusal, never a D2 read
# --------------------------------------------------------------------------


def test_a_pending_context_is_refused_in_off_without_a_process(monkeypatch):
    """A deferred build that never came back must not be finished by D2 in `off`.

    The review's repro: ``require`` walks the context, the ``pcb-board`` batch
    fails, the cache is left pending — and then an ``off`` caller asks
    ``source.pcb_context()``.  Filling it through
    ``modeljson.declare``/``_model_declarations`` would be a **Rust process in
    ``off``** and a Python-path context whose three tables came from a batch the
    caller never asked for.  The answer is a named refusal, with no process and
    no half-filled context handed out.
    """
    calls: list[dict] = []
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(calls=calls))
    source = load_epro2_source(BOARDS["ROBOT"])
    deferred = source.pcb_context(defer_declarations=True)
    assert deferred.declarations_pending is True
    assert calls == []

    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    with pytest.raises(DeferredDeclarationsError, match="defer_declarations"):
        source.pcb_context()
    # no process, and the caller does not get the unfilled object as an answer
    assert deferred.declarations_pending is True
    assert deferred.layers == {}


def test_a_pending_context_is_still_recovered_under_require(monkeypatch):
    """Under ``require`` the same cache is finished by D2 — one process, once."""

    def run(argv, payload, timeout):
        request = json.loads(payload.decode("utf-8"))
        assert request["domain"] == "pcb-declarations"
        answer = declarations_answer(request)
        return subprocess.CompletedProcess(
            argv, 0, json.dumps(answer, ensure_ascii=False).encode("utf-8"), b""
        )

    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", run)
    source = load_epro2_source(BOARDS["ROBOT"])
    deferred = source.pcb_context(defer_declarations=True)
    whole = source.pcb_context()
    assert whole is deferred
    assert _tables(whole) == ROBOT_TABLES
    assert whole.declarations_pending is False
