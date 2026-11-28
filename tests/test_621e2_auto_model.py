"""621E2, model side: ``auto`` asks the same batch, and falls back to a whole build.

``tasks/621e2_auto_mode.md`` §4 asks every slice for the same four-way
differential, and the model slice (621D2–D6) is the one whose Python answer is a
**whole build**, not a per-item retry. So this file pins, in the book's order:

1. **auto success == require** — same batch, same bytes, same process count: the
   model (``pcb-board``), the three library tables and the declarations
   (``pcb-declarations``) each answer identically, and ROBOT's anchor still holds;
2. **auto failure == off** — against §4's three forced backend failures (no
   binary, a foreign build, a crash) the model, the library, the declarations and
   the ``BoardGeometry`` are ``off``'s bytes, with zero stdout/stderr bytes and
   no process at all where the binary never resolves;
3. **require vs the same failures** — still a named
   :class:`~boardwise.core.reviewmath.ReviewMathBackendError`, unchanged;
4. **the debug switch** — ``BOARDWISE_RUST_DEBUG=1`` prints exactly one stderr
   line, naming the slice that fell back, and nothing on stdout;
5. **D6's deferred clause** — ``auto`` never reads the deferred half-product and
   never raises :class:`~boardwise.parsers.epru.DeferredDeclarationsError`: a
   pending cache (what a failed ``require`` build leaves behind) is discarded and
   the board is rebuilt from zero, identical to ``off``'s fresh build. That is
   the one behaviour where ``auto`` and ``off`` differ, and ``off`` keeps
   refusing the same state.

Every process here is a stub driven by 621D4's own answers, so nothing in this
file needs a Rust binary and a stale build cannot make it pass or skip.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
import subprocess

import pytest

from boardwise.core import boardjson, modeljson
from boardwise.core import reviewmath as core_reviewmath
from boardwise.parsers.epro2_model import (
    LIBRARY_SLICE,
    MODEL_SLICE,
    build_design_model,
    device_metas,
    footprint_titles,
    symbol_pin_names,
)
from boardwise.parsers.epru import (
    DECLARATIONS_SLICE,
    PCB_DOC_TYPE,
    DeferredDeclarationsError,
    build_board_geometry,
    load_epro2_source,
)

from test_621d4_pcb_design_library import (  # noqa: E402
    BOARDS,
    MODEL_ANCHORS,
    _digest,
    board_answer,
    declarations_answer,
)

#: §4's three forced backend failures: no binary, a foreign build, a crash.
FAILURES = ("no-binary", "wrong-version", "crash")
#: The board whose anchors the whole model side is measured against.
NAME = "ROBOT"


def _completed(argv, stdout: bytes = b"", stderr: bytes = b"", returncode: int = 0):
    return subprocess.CompletedProcess(argv, returncode, stdout, stderr)


def _boom(*_args, **_kwargs):  # pragma: no cover - it must never run
    raise AssertionError("this build starts no process")


#: The seams as imported, so one test can install a failure after another test
#: body (or its own baseline) has booby-trapped them.
_REAL_SEAMS = {
    "resolve_binary": core_reviewmath.resolve_binary,
    "_run_process": core_reviewmath._run_process,
    "_run_version_process": core_reviewmath._run_version_process,
}


class Stub:
    """One process stand-in for every model-side domain, counting what was asked.

    ``pcb-board`` is answered by D6's composed answer and ``pcb-declarations`` by
    D2's own (:mod:`test_621d4_pcb_design_library`), so this file adds no third
    reading of the documents and cannot drift from D2/D4/D6's.
    """

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def __call__(self, argv, payload, timeout):
        request = json.loads(payload.decode("utf-8"))
        self.calls.append({"argv": list(argv), "request": request})
        domain = request.get("domain")
        if domain == boardjson.DOMAIN:
            answer = board_answer(request)
        elif domain == modeljson.DOMAIN:
            answer = declarations_answer(request)
        else:  # pragma: no cover - a wrong domain fails by name
            raise AssertionError(f"the model side asks {domain!r} nowhere")
        return _completed(argv, json.dumps(answer, ensure_ascii=False).encode("utf-8"))

    @property
    def domains(self) -> list[str]:
        return [call["request"]["domain"] for call in self.calls]


def _mode(monkeypatch, value: str | None) -> None:
    if value is None:
        monkeypatch.delenv(core_reviewmath.MODE_ENV, raising=False)
    else:
        monkeypatch.setenv(core_reviewmath.MODE_ENV, value)


def _install_failure(monkeypatch, kind: str) -> None:
    """Force one of §4's three backend failures, at the real seam, no stub left."""
    for name, seam in _REAL_SEAMS.items():
        monkeypatch.setattr(core_reviewmath, name, seam)
    if kind == "no-binary":
        monkeypatch.setenv(core_reviewmath.BINARY_ENV, "/nonexistent/boardwise-cli")
        monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
        return
    if kind == "wrong-version":
        # An existing file — this one — answering `version` with another build.
        monkeypatch.setenv(core_reviewmath.BINARY_ENV, str(Path(__file__)))
        document = {
            "schema": core_reviewmath.VERSION_SCHEMA,
            "command": core_reviewmath.VERSION_COMMAND,
            "exitCode": 0,
            "version": "0.0.0-not-this-build",
        }
        monkeypatch.setattr(
            core_reviewmath,
            "_run_version_process",
            lambda argv, timeout: _completed(
                argv, json.dumps(document).encode("utf-8")
            ),
        )
        monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
        return
    if kind == "crash":
        def crash(argv, payload, timeout):  # pragma: no cover - counted, not read
            return _completed(argv, b"", b'{"error":{"message":"segfault"}}', 3)

        monkeypatch.setattr(
            core_reviewmath, "resolve_binary", lambda environ=None: Path("boardwise-cli")
        )
        monkeypatch.setattr(core_reviewmath, "_run_process", crash)
        return
    raise AssertionError(f"unknown failure kind {kind!r}")


def _tables(context) -> tuple[int, int, int]:
    return (len(context.layers), len(context.stackup), len(context.net_meta))


def _declarations(context) -> str:
    """The three declaration tables, as one comparable digest."""
    return _digest(
        {
            "layers": {key: asdict(value) for key, value in context.layers.items()},
            "stackup": [asdict(entry) for entry in context.stackup],
            "net_meta": {key: asdict(value) for key, value in context.net_meta.items()},
        }
    )


def _library(source) -> dict[str, str]:
    """The three public library tables, as one comparable digest each."""
    return {
        "devices": _digest(
            {uuid: asdict(meta) for uuid, meta in device_metas(source).items()}
        ),
        "footprints": _digest(footprint_titles(source)),
        "symbols": _digest(symbol_pin_names(source)),
    }


def _payload(source) -> dict[str, object]:
    """Everything §4 group 2 compares, read in the order a caller reads it."""
    model = build_design_model(source)
    context = source.pcb_context()
    return {
        "model": _digest(asdict(model)),
        "geometry": _digest(asdict(build_board_geometry(source))),
        "declarations": _declarations(context),
        "tables": _tables(context),
        "pending": context.declarations_pending,
        "library": _library(source),
    }


# ---------------------------------------------------------------------------
# 1. auto success == require: one batch, one answer, one process
# ---------------------------------------------------------------------------


def test_auto_success_is_require_byte_for_byte(monkeypatch):
    stub = Stub()
    _mode(monkeypatch, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", stub)
    require_source = load_epro2_source(BOARDS[NAME])
    require_model = build_design_model(require_source)
    require_context = require_source.pcb_context()
    require_geometry = _digest(asdict(build_board_geometry(require_source)))
    require_payload = {
        "model": _digest(asdict(require_model)),
        "geometry": require_geometry,
        "declarations": _declarations(require_context),
        "tables": _tables(require_context),
    }
    require_calls = [call["request"] for call in stub.calls]

    auto_stub = Stub()
    _mode(monkeypatch, "auto")
    monkeypatch.setattr(core_reviewmath, "_run_process", auto_stub)
    auto_source = load_epro2_source(BOARDS[NAME])
    auto_model = build_design_model(auto_source)
    auto_context = auto_source.pcb_context()
    auto_payload = {
        "model": _digest(asdict(auto_model)),
        "geometry": _digest(asdict(build_board_geometry(auto_source))),
        "declarations": _declarations(auto_context),
        "tables": _tables(auto_context),
    }
    auto_calls = [call["request"] for call in auto_stub.calls]

    # same bytes, and the require anchor still holds
    assert auto_payload == require_payload
    assert auto_payload["model"] == MODEL_ANCHORS[NAME]["model"]
    assert (auto_payload["tables"]) == (62, 13, 46)
    # same batch, same process count: one `pcb-board`, no fallback, no D2
    assert [request["domain"] for request in auto_calls] == [boardjson.DOMAIN]
    assert auto_calls == require_calls
    assert auto_context.declarations_pending is False


def test_auto_success_equals_require_for_the_library_apis(monkeypatch):
    _mode(monkeypatch, "require")
    require_stub = Stub()
    monkeypatch.setattr(core_reviewmath, "_run_process", require_stub)
    require_tables = _library(load_epro2_source(BOARDS[NAME]))
    require_calls = require_stub.domains

    _mode(monkeypatch, "auto")
    auto_stub = Stub()
    monkeypatch.setattr(core_reviewmath, "_run_process", auto_stub)
    auto_tables = _library(load_epro2_source(BOARDS[NAME]))

    assert auto_tables == require_tables
    assert auto_stub.domains == require_calls == [boardjson.DOMAIN] * 3
    assert require_tables["devices"] and require_tables["symbols"]


def test_auto_answers_the_declarations_from_the_same_batch_as_require(monkeypatch):
    _mode(monkeypatch, "require")
    require_stub = Stub()
    monkeypatch.setattr(core_reviewmath, "_run_process", require_stub)
    require_source = load_epro2_source(BOARDS[NAME])
    require_context = require_source.pcb_context()
    require_answer = (_declarations(require_context), _tables(require_context))

    _mode(monkeypatch, "auto")
    auto_stub = Stub()
    monkeypatch.setattr(core_reviewmath, "_run_process", auto_stub)
    auto_source = load_epro2_source(BOARDS[NAME])
    auto_context = auto_source.pcb_context()
    auto_answer = (_declarations(auto_context), _tables(auto_context))

    assert auto_answer == require_answer
    assert require_stub.domains == auto_stub.domains == [modeljson.DOMAIN]


# ---------------------------------------------------------------------------
# 2. auto failure == off: the whole build, from zero, in Python
# ---------------------------------------------------------------------------


def _off_payload(monkeypatch) -> dict[str, object]:
    """``off``'s answer, with both process seams booby-trapped.

    621E5: the baseline is *stated* — an unset ``BOARDWISE_RUST_REVIEW`` is
    ``auto`` now, and this helper's subject is the Python-only mode.
    """
    _mode(monkeypatch, "off")
    monkeypatch.delenv(core_reviewmath.BINARY_ENV, raising=False)
    monkeypatch.delenv(core_reviewmath.DEBUG_ENV, raising=False)
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    payload = _payload(load_epro2_source(BOARDS[NAME]))
    assert payload["pending"] is False
    return payload


@pytest.mark.parametrize("kind", FAILURES)
def test_auto_against_a_forced_failure_is_off_byte_for_byte(monkeypatch, kind, capsys):
    off_payload = _off_payload(monkeypatch)
    capsys.readouterr()  # anything `off` said is not this test's subject

    _mode(monkeypatch, "auto")
    _install_failure(monkeypatch, kind)
    auto_payload = _payload(load_epro2_source(BOARDS[NAME]))

    assert auto_payload == off_payload
    # a fallback is not a finding and not a message: no byte on either stream
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


@pytest.mark.parametrize("kind", ("no-binary", "wrong-version"))
def test_a_binary_that_never_runs_starts_no_process_at_all(monkeypatch, kind):
    _mode(monkeypatch, "auto")
    _install_failure(monkeypatch, kind)
    source = load_epro2_source(BOARDS[NAME])
    model = build_design_model(source)
    assert _digest(asdict(model)) == MODEL_ANCHORS[NAME]["model"]
    assert source.pcb_context().declarations_pending is False


def test_the_fallback_is_a_python_build_and_asks_nothing_further(monkeypatch):
    """One refusal for the build: the three tables and the library answer here."""
    attempts: list[str] = []

    def refuse(argv, payload, timeout):
        attempts.append(json.loads(payload.decode("utf-8")).get("domain"))
        return _completed(argv, b"", b'{"error":{"message":"segfault"}}', 3)

    _mode(monkeypatch, "auto")
    monkeypatch.setattr(
        core_reviewmath, "resolve_binary", lambda environ=None: Path("boardwise-cli")
    )
    monkeypatch.setattr(core_reviewmath, "_run_process", refuse)
    source = load_epro2_source(BOARDS[NAME])
    model = build_design_model(source)

    assert attempts == [boardjson.DOMAIN]
    assert _digest(asdict(model)) == MODEL_ANCHORS[NAME]["model"]
    # and the geometry that follows reads the rebuilt context, not a process
    build_board_geometry(source)
    assert attempts == [boardjson.DOMAIN]


# ---------------------------------------------------------------------------
# 3. require against the same failures: still a named refusal
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("kind", FAILURES)
def test_require_against_the_same_failure_still_raises_by_name(monkeypatch, kind):
    _mode(monkeypatch, "require")
    _install_failure(monkeypatch, kind)
    source = load_epro2_source(BOARDS[NAME])
    with pytest.raises(core_reviewmath.ReviewMathBackendError) as caught:
        build_design_model(source)
    # named, not swallowed, and never the deferred state's error
    assert not isinstance(caught.value, DeferredDeclarationsError)


@pytest.mark.parametrize("kind", FAILURES)
def test_require_still_raises_for_the_library_apis(monkeypatch, kind):
    _mode(monkeypatch, "require")
    _install_failure(monkeypatch, kind)
    source = load_epro2_source(BOARDS[NAME])
    for api in (device_metas, footprint_titles, symbol_pin_names):
        with pytest.raises(core_reviewmath.ReviewMathBackendError):
            api(source)


# ---------------------------------------------------------------------------
# 4. the debug switch: exactly one line, naming the slice, never on stdout
# ---------------------------------------------------------------------------


def test_the_debug_switch_names_the_model_slice_once(monkeypatch, capsys):
    _mode(monkeypatch, "auto")
    _install_failure(monkeypatch, "no-binary")
    monkeypatch.setenv(core_reviewmath.DEBUG_ENV, "1")
    build_design_model(load_epro2_source(BOARDS[NAME]))

    captured = capsys.readouterr()
    assert captured.out == ""
    lines = captured.err.splitlines()
    assert len(lines) == 1, captured.err
    assert MODEL_SLICE in lines[0]
    assert "auto" in lines[0] and core_reviewmath.MODE_ENV in lines[0]


def test_the_debug_switch_names_the_library_slice_once(monkeypatch, capsys):
    _mode(monkeypatch, "auto")
    _install_failure(monkeypatch, "no-binary")
    monkeypatch.setenv(core_reviewmath.DEBUG_ENV, "1")
    device_metas(load_epro2_source(BOARDS[NAME]))

    captured = capsys.readouterr()
    assert captured.out == ""
    lines = captured.err.splitlines()
    assert len(lines) == 1, captured.err
    assert LIBRARY_SLICE in lines[0]


def test_the_debug_switch_names_the_declarations_slice_once(monkeypatch, capsys):
    _mode(monkeypatch, "auto")
    _install_failure(monkeypatch, "no-binary")
    monkeypatch.setenv(core_reviewmath.DEBUG_ENV, "1")
    context = load_epro2_source(BOARDS[NAME]).pcb_context()

    captured = capsys.readouterr()
    assert captured.out == ""
    lines = captured.err.splitlines()
    assert len(lines) == 1, captured.err
    assert DECLARATIONS_SLICE in lines[0]
    assert _tables(context) == (62, 13, 46)


# ---------------------------------------------------------------------------
# 5. D6: the fallback is a build from zero, never the deferred half-product
# ---------------------------------------------------------------------------


def _pending_source(monkeypatch):
    """What a failed ``require`` build leaves behind: a cache nobody filled."""
    _mode(monkeypatch, "require")
    _install_failure(monkeypatch, "no-binary")
    source = load_epro2_source(BOARDS[NAME])
    with pytest.raises(core_reviewmath.ReviewMathBackendError):
        build_design_model(source)
    pending = source.pcb_context(defer_declarations=True)
    assert pending is not None and pending.declarations_pending is True
    assert _tables(pending) == (0, 0, 0)
    return source


def test_off_still_refuses_a_pending_context(monkeypatch):
    """The frozen half of the difference: ``off`` names the state, it does not fill it."""
    source = _pending_source(monkeypatch)
    _mode(monkeypatch, "off")
    with pytest.raises(DeferredDeclarationsError):
        source.pcb_context()


def test_auto_discards_a_pending_context_instead_of_raising(monkeypatch):
    """The 621E2 half: ``auto`` walks a fresh, complete context from the document."""
    source = _pending_source(monkeypatch)
    _mode(monkeypatch, "auto")
    _install_failure(monkeypatch, "no-binary")

    context = source.pcb_context()
    assert context.declarations_pending is False
    assert _tables(context) == (62, 13, 46)
    off_source = load_epro2_source(BOARDS[NAME])
    _mode(monkeypatch, "off")
    assert _declarations(context) == _declarations(off_source.pcb_context())


def test_auto_after_a_failed_require_build_returns_the_whole_python_model(monkeypatch):
    """§3's one real ``auto``/``off`` difference, end to end and byte for byte."""
    off_payload = _off_payload(monkeypatch)
    source = _pending_source(monkeypatch)

    _mode(monkeypatch, "auto")
    _install_failure(monkeypatch, "no-binary")
    auto_payload = _payload(source)

    assert auto_payload == off_payload
    assert auto_payload["pending"] is False


def test_a_document_scoped_fallback_undoes_the_discarded_walk(monkeypatch):
    """The deferred walk's audit counts are not ``off``'s — the fallback takes them back.

    ``document`` is stated, so the deferred walk is this call's own and nothing
    else can undo it: the fallback must restore ``stats`` itself, or the board it
    rebuilds reports a walk nobody kept (131c: the PCB review runner reads one
    document this way, so this is the shape production uses).
    """
    _mode(monkeypatch, "off")
    monkeypatch.delenv(core_reviewmath.BINARY_ENV, raising=False)
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    off_source = load_epro2_source(BOARDS[NAME])
    off_document = off_source.first_document(PCB_DOC_TYPE)
    off_model = _digest(asdict(build_design_model(off_source, off_document)))
    off_stats = asdict(off_source.stats)

    _mode(monkeypatch, "auto")
    _install_failure(monkeypatch, "no-binary")
    source = load_epro2_source(BOARDS[NAME])
    auto_model = _digest(
        asdict(build_design_model(source, source.first_document(PCB_DOC_TYPE)))
    )

    assert auto_model == off_model == MODEL_ANCHORS[NAME]["model"]
    assert asdict(source.stats) == off_stats
