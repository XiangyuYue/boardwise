"""621B: ``pcb-track-ampacity`` asks the Rust core, once, when told to.

The batch is a vertical slice, so this file pins each layer of it separately and
then the whole:

* **the mode switch** — absent/empty is ``auto``: Rust with the named Python
  fallback (621E5, 621E2); ``off`` is the Python arithmetic alone and ``require``
  is Rust alone, and every other spelling is refused by name rather than read as
  one of them;
* **``off`` does not move** — one ``required_width_mil`` call per judged layer,
  the same call site and keyword as before, and no process is started even when
  the environment names a binary that is not there;
* **``require`` is one process per ``check``** — the unique amperes are collected
  first and each is asked for both faces (the ROBOT fixture's two 3 A
  declarations are two queries in one process, not two processes), and every
  component/layer then looks its own number up;
* **the adapter's refusals** — no binary, a timeout, a non-zero exit, stderr on a
  successful exit, bad JSON, a wrong schema tag or root, a wrong/duplicate
  ``queryId``, a wrong operation, a missing or extra row, an int/null/boolean
  ``value``, a ``displayMil`` that is not the value's one-decimal spelling, and
  both limits (4096 queries, 4 MiB). None of them may fall back to Python;
* **the engine's half** — a backend failure is one *named* broken rule
  (``rules_errored``), not a silent Python answer and not a board-level pass;
* **the judgement does not move** — the threshold's exact edge and the far side
  of it, outer vs inner, a conductor with no tracks, a layer the document does
  not define, an unreadable declaration, the #84 branch reading and an unnamed
  member of a conductor all produce byte-identical findings in ``off`` and
  ``require``;
* **the real binary** — the public ROBOT fixture's Finding+section+currents
  canonical SHA-256 is the frozen ``e50f535c…`` in both modes, one process and
  two queries.

The synthetic-board half drives ``ipc`` against a *stub* process that answers the
same arithmetic (so it needs no Rust and cannot be circular for the arithmetic,
which 621A already pinned); the last section drives the real
``rust/target/debug/boardwise-cli`` and is skipped only where a checkout has not
built it.
"""

from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import subprocess

import pytest

from boardwise import cli
from boardwise.core.designintent import DesignIntent, IntentSignal
from boardwise.core.geometry import (
    BoardGeometry,
    ComponentPlacement,
    LayerInfo,
    Point,
    PourShape,
    TrackSegment,
)
from boardwise.engines.pcbreview import run_pcb_review
from boardwise.rules import reviewmath
from boardwise.rules.pcb import ipc
from boardwise.rules.pcb.base import PcbReviewContext
from boardwise.rules.pcb.ipc import TrackAmpacity, declared_currents, required_width_mil
from tools.differential_compare import canonical_bytes

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/ProPrj_ROBOT ctrl FOC_2026-09-16.epro2"
INTENT_PATH = ROOT / "blocklib/intents/robot-ctrl-foc.intent.json"

#: Canonical digest of the ROBOT fixture's Finding+section+currents. The only
#: pre-653 payload difference is the false open-outline note retiring when the
#: circle became a real closed ring; off and require remain byte-identical.
ROBOT_SHA256 = "ed02d4d0f1b7c738c553aee52077f3f186fe0368aed655f1365460b0e80ba9bc"

LAYERS = {
    1: LayerInfo(layer_id=1, name="Top Layer", layer_type="TOP"),
    2: LayerInfo(layer_id=2, name="Bottom Layer", layer_type="BOTTOM"),
    16: LayerInfo(layer_id=16, name="Inner2", layer_type="SIGNAL"),
}


def _rust_binary() -> Path | None:
    """This checkout's own debug binary, if it has been built."""
    for candidate in reviewmath.binary_candidates({}):
        if candidate.is_file():
            return candidate
    return None


RUST = _rust_binary()
requires_rust = pytest.mark.skipif(
    RUST is None,
    reason="no rust/target/debug/boardwise-cli in this checkout (`cargo build -p boardwise-cli`)",
)


# ---------------------------------------------------------------------------
# synthetic boards — the same vocabulary test_84/test_126c use
# ---------------------------------------------------------------------------


def _track(
    ident: str,
    *,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    width: float,
    net: str = "IRbus",
    layer: int = 1,
) -> TrackSegment:
    return TrackSegment(
        id=ident,
        net=net,
        layer_id=layer,
        start=Point(x1, y1),
        end=Point(x2, y2),
        width=width,
    )


def _pour(
    ident: str, *, x0: float, y0: float, x1: float, y1: float, net: str = "IRbus"
) -> PourShape:
    return PourShape(
        id=ident,
        net=net,
        layer_id=1,
        kind="fill",
        points=[
            Point(x0, y0),
            Point(x1, y0),
            Point(x1, y1),
            Point(x0, y1),
        ],
    )


def _board(
    tracks: list[TrackSegment],
    pours: list[PourShape] = (),
    *,
    layers=None,
) -> BoardGeometry:
    return BoardGeometry(
        source="synthetic",
        name="SYNTH",
        layers=dict(layers if layers is not None else LAYERS),
        components=[
            ComponentPlacement(id="c-J1", designator="J1", x=0.0, y=0.0, layer_id=1)
        ],
        pads=[],
        tracks=list(tracks),
        pours=list(pours),
    )


def _ctx(board: BoardGeometry, amps: str, *, net: str = "IRbus") -> PcbReviewContext:
    return PcbReviewContext(
        board=board,
        board_title="SYNTH",
        model=None,
        intent=DesignIntent(
            signals=[IntentSignal(net=net, slots={"range": amps})], rails=[]
        ),
        module_of={},
    )


def _two_layer_board(width: float = 10.0) -> BoardGeometry:
    return _board(
        [
            _track("t1", x1=0.0, y1=0.0, x2=1000.0, y2=0.0, width=width, layer=1),
            _track("t2", x1=0.0, y1=200.0, x2=1000.0, y2=200.0, width=width, layer=16),
        ]
    )


def _real_board_shape() -> BoardGeometry:
    """Issue #84's shrub: a 30 mil trunk, three 10 mil taps, a 500 mil pour."""
    return _board(
        [
            _track("t1", x1=0.0, y1=100.0, x2=1200.0, y2=100.0, width=30.0),
            _track("s1", x1=100.0, y1=100.0, x2=100.0, y2=600.0, width=10.0),
            _track("s2", x1=300.0, y1=100.0, x2=300.0, y2=600.0, width=10.0),
            _track("s3", x1=500.0, y1=100.0, x2=500.0, y2=600.0, width=10.0),
        ],
        [_pour("p1", x0=0.0, y0=0.0, x1=3000.0, y1=500.0)],
    )


# ---------------------------------------------------------------------------
# the process seam: a stub that answers the same arithmetic
# ---------------------------------------------------------------------------


def _python_answer(payload: bytes) -> bytes:
    """What the Rust core answers for this batch — computed by the Python copy."""
    request = json.loads(payload)
    results = []
    for query in request["queries"]:
        value = required_width_mil(
            query["amps"], inner=query["inner"], thickness_mil=query["thicknessMil"]
        )
        results.append(
            {
                "queryId": query["queryId"],
                "operation": query["operation"],
                "value": value,
                "displayMil": format(value, ".1f"),
            }
        )
    return json.dumps(
        {"schema": reviewmath.RESULT_SCHEMA, "results": results}
    ).encode("utf-8")


def _completed(stdout: bytes = b"", stderr: bytes = b"", returncode: int = 0):
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


class Stub:
    """A ``_run_process`` that records every call and answers like the core."""

    def __init__(self, respond=None):
        self.calls: list[dict] = []
        self._respond = respond or (lambda argv, payload, timeout: _completed(_python_answer(payload)))

    def __call__(self, argv, payload, timeout):
        self.calls.append(
            {
                "argv": list(argv),
                "request": json.loads(payload),
                "payload_bytes": len(payload),
                "timeout": timeout,
            }
        )
        return self._respond(list(argv), payload, timeout)

    @property
    def queries(self) -> list[dict]:
        return [query for call in self.calls for query in call["request"]["queries"]]


@pytest.fixture
def stub(monkeypatch):
    """A registered stub, with the mode left to the test."""
    installed = Stub()
    monkeypatch.setattr(reviewmath, "_run_process", installed)
    monkeypatch.setenv("BOARDWISE_RUST_BIN", str(RUST) if RUST else os.devnull)
    return installed


@pytest.fixture
def require_mode(monkeypatch):
    monkeypatch.setenv(reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(reviewmath, "resolve_binary", lambda environ=None: Path("boardwise-cli"))


# ---------------------------------------------------------------------------
# the mode switch
# ---------------------------------------------------------------------------


def test_the_default_mode_is_auto_and_the_three_modes_are_named():
    # 621E5: absent/empty is `auto`; the three explicit spellings do not move.
    assert reviewmath.backend_mode({}) == "auto"
    assert reviewmath.backend_mode({reviewmath.MODE_ENV: ""}) == "auto"
    assert reviewmath.backend_mode({reviewmath.MODE_ENV: "   "}) == "auto"
    assert reviewmath.backend_mode({reviewmath.MODE_ENV: "off"}) == "off"
    assert reviewmath.backend_mode({reviewmath.MODE_ENV: " require "}) == "require"
    assert reviewmath.backend_mode({reviewmath.MODE_ENV: "auto"}) == "auto"
    for value in ("AUTO", "python", "rust", "1", "true"):
        with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
            reviewmath.backend_mode({reviewmath.MODE_ENV: value})
        message = str(caught.value)
        assert value in message, message
        assert "refused" in message, message
    # A mode nobody defined is a `ValueError`, so the engine records it.
    assert issubclass(reviewmath.ReviewMathBackendError, ValueError)


def test_a_bad_mode_is_one_named_broken_rule(monkeypatch):
    from boardwise.engines.review import _run_rules

    monkeypatch.setenv(reviewmath.MODE_ENV, "python")
    collector: list[str] = []
    findings = _run_rules(_ctx(_two_layer_board(), "3A"), [TrackAmpacity()], rules_errored=collector)
    assert findings == []
    assert collector == ["pcb-track-ampacity"]


# ---------------------------------------------------------------------------
# `off`: the Python surface does not move
# ---------------------------------------------------------------------------


def test_off_never_starts_a_process_and_keeps_one_call_per_layer(monkeypatch):
    # 621E5: `off` is stated, not inherited from the environment — an unset
    # `BOARDWISE_RUST_REVIEW` is `auto` now.
    monkeypatch.setenv(reviewmath.MODE_ENV, "off")
    # A binary that cannot exist: `off` may not even look for it.
    monkeypatch.setenv("BOARDWISE_RUST_BIN", "/nonexistent/boardwise-cli")

    def boom(*args, **kwargs):  # pragma: no cover - must not run
        raise AssertionError("off must not touch the Rust backend")

    monkeypatch.setattr(reviewmath, "rust_required_widths", boom)
    calls: list[dict] = []

    def counting(amps, *, inner=False, thickness_mil=ipc.COPPER_THICKNESS_MIL):
        calls.append({"amps": amps, "inner": inner, "thickness": thickness_mil})
        return required_width_mil(amps, inner=inner, thickness_mil=thickness_mil)

    monkeypatch.setattr(ipc, "required_width_mil", counting)

    findings = TrackAmpacity().check(_ctx(_two_layer_board(), "3A"))
    # Two copper layers, two per-layer questions — the call site 621B left alone.
    assert [call["inner"] for call in calls] == [False, True]
    assert [call["amps"] for call in calls] == [3.0, 3.0]
    assert [f.severity for f in findings] == ["ERROR", "ERROR"]
    messages = "\n".join(f.message for f in findings)
    assert "53.8 mil" in messages and "140.0 mil" in messages


def test_off_needs_no_binary_even_for_a_board_that_would_ask(monkeypatch):
    monkeypatch.setenv(reviewmath.MODE_ENV, "off")
    monkeypatch.setenv("BOARDWISE_RUST_BIN", "/nonexistent/boardwise-cli")
    findings = TrackAmpacity().check(_ctx(_two_layer_board(), "3A"))
    assert [f.severity for f in findings] == ["ERROR", "ERROR"]


# ---------------------------------------------------------------------------
# `require`: one process, one batch, no Python arithmetic
# ---------------------------------------------------------------------------


def test_require_asks_one_process_for_two_unique_amperes(monkeypatch, stub, require_mode):
    monkeypatch.setattr(
        ipc,
        "required_width_mil",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("require must not call the Python arithmetic")
        ),
    )
    board = _board(
        [
            _track("t1", x1=0.0, y1=0.0, x2=1000.0, y2=0.0, width=10.0, net="U+"),
            _track("t2", x1=0.0, y1=200.0, x2=1000.0, y2=200.0, width=10.0, net="W+"),
        ]
    )
    ctx = PcbReviewContext(
        board=board,
        board_title="SYNTH",
        model=None,
        intent=DesignIntent(
            signals=[
                IntentSignal(net="U+", slots={"range": "±3A"}),
                IntentSignal(net="W+", slots={"range": "±2A"}),
            ],
            rails=[],
        ),
        module_of={},
    )
    findings = TrackAmpacity().check(ctx)
    assert [f.severity for f in findings] == ["ERROR", "ERROR"]
    assert {"U+", "W+"} == {net for f in findings for net in f.target.net_refs}
    assert len(stub.calls) == 1
    assert stub.calls[0]["argv"][-1] == "review-math"
    assert stub.calls[0]["timeout"] == reviewmath.PROCESS_TIMEOUT_S
    request = stub.calls[0]["request"]
    assert request["schema"] == reviewmath.SAMPLE_SCHEMA
    assert request["name"] == reviewmath.BATCH_NAME
    assert [(q["amps"], q["inner"], q["operation"]) for q in request["queries"]] == [
        (2.0, False, "required_width_mil"),
        (2.0, True, "required_width_mil"),
        (3.0, False, "required_width_mil"),
        (3.0, True, "required_width_mil"),
    ]
    assert [q["queryId"] for q in request["queries"]] == [
        "w0-outer",
        "w0-inner",
        "w1-outer",
        "w1-inner",
    ]
    assert all(q["thicknessMil"] == 1.378 for q in request["queries"])


def test_require_answers_the_same_findings_as_off(monkeypatch, stub, require_mode):
    board = _two_layer_board(10.0)
    ctx = _ctx(board, "3A")
    monkeypatch.setenv(reviewmath.MODE_ENV, "off")
    off = [asdict(finding) for finding in TrackAmpacity().check(ctx)]
    monkeypatch.setenv(reviewmath.MODE_ENV, "require")
    require = [asdict(finding) for finding in TrackAmpacity().check(ctx)]
    assert off == require
    assert len(stub.calls) == 1


def test_require_starts_nothing_when_the_batch_is_empty(monkeypatch, stub, require_mode):
    """An unreadable declaration is an UNKNOWN, and it asks no arithmetic."""
    findings = TrackAmpacity().check(_ctx(_two_layer_board(), "5V"))
    assert stub.calls == []
    assert [f.severity for f in findings] == ["INFO"]


def test_require_starts_nothing_when_there_is_no_subject(monkeypatch, stub):
    """No contract, no current slot: the rule is silent and no process runs."""
    monkeypatch.setenv(reviewmath.MODE_ENV, "require")
    ctx = PcbReviewContext(
        board=_two_layer_board(), board_title="SYNTH", model=None, intent=None, module_of={}
    )
    assert TrackAmpacity().check(ctx) == []
    assert stub.calls == []


# ---------------------------------------------------------------------------
# the adapter's refusals — every one of them, no Python fallback
# ---------------------------------------------------------------------------


def _queries(count: int = 2, *, amps: float = 3.0) -> list[reviewmath.WidthQuery]:
    return [
        reviewmath.WidthQuery(
            query_id=f"w{index}-{'inner' if index % 2 else 'outer'}",
            amps=amps,
            inner=bool(index % 2),
        )
        for index in range(count)
    ]


def _ask(queries=None, *, stub=None):
    return reviewmath.rust_required_widths(queries if queries is not None else _queries())


def test_the_adapter_answers_by_query_id(monkeypatch, stub):
    widths = _ask()
    assert widths == {
        "w0-outer": required_width_mil(3.0),
        "w1-inner": required_width_mil(3.0, inner=True),
    }
    assert len(stub.calls) == 1


def test_an_empty_batch_is_free(monkeypatch):
    def boom(*args, **kwargs):  # pragma: no cover - must not run
        raise AssertionError("an empty batch starts nothing")

    monkeypatch.setattr(reviewmath, "_run_process", boom)
    assert _ask([]) == {}


def test_a_missing_binary_is_named(monkeypatch):
    monkeypatch.setenv("BOARDWISE_RUST_BIN", "/nonexistent/boardwise-cli")
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        _ask()
    message = str(caught.value)
    assert "boardwise-cli" in message, message
    assert "no binary is there" in message, message
    assert "no Python fallback" in message, message


def test_a_source_checkout_without_a_build_is_named(monkeypatch):
    monkeypatch.delenv("BOARDWISE_RUST_BIN", raising=False)
    monkeypatch.setattr(reviewmath, "binary_candidates", lambda environ=None: [])
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        _ask()
    assert "boardwise-cli" in str(caught.value)


def test_a_timeout_is_refused_not_retried(monkeypatch, stub):
    def timeout(argv, payload, timeout):
        raise subprocess.TimeoutExpired(argv, timeout)

    stub._respond = timeout
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        _ask()
    message = str(caught.value)
    assert "30 s" in message, message
    assert len(stub.calls) == 1


def test_a_non_zero_exit_carries_the_rust_reason(monkeypatch, stub):
    envelope = {
        "schema": "boardwise.cli-result/1",
        "command": "review-math",
        "exitCode": 2,
        "error": {"code": "BAD_REQUEST", "message": "repeated queryId"},
    }
    stub._respond = lambda argv, payload, timeout: _completed(
        stderr=json.dumps(envelope).encode(), returncode=2
    )
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        _ask()
    message = str(caught.value)
    assert "exited 2" in message and "repeated queryId" in message, message


def test_stderr_on_a_successful_exit_is_refused(monkeypatch, stub):
    stub._respond = lambda argv, payload, timeout: _completed(
        _python_answer(payload), b"warning: something", 0
    )
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        _ask()
    assert "stderr" in str(caught.value)


def test_bad_json_is_refused(monkeypatch, stub):
    stub._respond = lambda argv, payload, timeout: _completed(b"{not json")
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        _ask()
    assert "JSON" in str(caught.value)


def _answered(mutate):
    """A responder whose document is the right one, then ``mutate``d."""

    def respond(argv, payload, timeout):
        document = json.loads(_python_answer(payload))
        mutate(document)
        return _completed(json.dumps(document).encode())

    return respond


def test_a_wrong_schema_tag_is_refused(monkeypatch, stub):
    stub._respond = _answered(lambda doc: doc.__setitem__("schema", "boardwise.review-math/2"))
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        _ask()
    assert "review-math/2" in str(caught.value)


def test_extra_root_and_row_fields_are_refused(monkeypatch, stub):
    stub._respond = _answered(lambda doc: doc.__setitem__("extra", 1))
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        _ask()
    assert "extra" in str(caught.value)
    stub._respond = _answered(lambda doc: doc["results"][0].__setitem__("note", "x"))
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        _ask()
    assert "note" in str(caught.value)


def test_too_few_or_too_many_results_are_refused(monkeypatch, stub):
    for mutate in (lambda doc: doc["results"].pop(), lambda doc: doc["results"].append(dict(doc["results"][0]))):
        stub._respond = _answered(mutate)
        with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
            _ask()
        assert "partial batch" in str(caught.value) or "result(s) for" in str(caught.value)


def test_a_repeated_query_id_is_refused_before_the_process(monkeypatch, stub):
    queries = _queries()
    queries[1] = reviewmath.WidthQuery(query_id=queries[0].query_id, amps=3.0, inner=True)
    with pytest.raises(reviewmath.ReviewMathBackendError, match="repeats queryId"):
        _ask(queries)
    assert stub.calls == []


def test_a_wrong_or_repeated_query_id_is_refused(monkeypatch, stub):
    stub._respond = _answered(lambda doc: doc["results"][0].__setitem__("queryId", "w9-outer"))
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        _ask()
    assert "w9-outer" in str(caught.value)
    stub._respond = _answered(lambda doc: doc["results"][1].__setitem__("queryId", "w0-outer"))
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        _ask()
    assert "w0-outer" in str(caught.value)


def test_a_wrong_operation_is_refused(monkeypatch, stub):
    stub._respond = _answered(
        lambda doc: doc["results"][0].__setitem__("operation", "required_spacing_mil")
    )
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        _ask()
    assert "required_spacing_mil" in str(caught.value)


@pytest.mark.parametrize("value", [53, True, None, "53.8"])
def test_an_int_bool_null_or_string_value_is_refused(monkeypatch, stub, value):
    stub._respond = _answered(lambda doc: doc["results"][0].__setitem__("value", value))
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        _ask()
    assert "finite JSON float" in str(caught.value), str(caught.value)


def test_a_display_that_does_not_follow_its_value_is_refused(monkeypatch, stub):
    stub._respond = _answered(lambda doc: doc["results"][0].__setitem__("displayMil", "53.9"))
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        _ask()
    message = str(caught.value)
    assert "53.9" in message and "53.8" in message, message
    stub._respond = _answered(lambda doc: doc["results"][0].__setitem__("displayMil", 53.8))
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        _ask()
    assert "displayMil" in str(caught.value)


def test_the_query_limit_is_a_refusal_not_a_truncation(monkeypatch):
    def boom(*args, **kwargs):  # pragma: no cover - must not run
        raise AssertionError("an over-limit batch starts nothing")

    monkeypatch.setattr(reviewmath, "_run_process", boom)
    assert reviewmath.MAX_QUERIES == 4096
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        _ask(_queries(reviewmath.MAX_QUERIES + 1))
    assert "4096" in str(caught.value)


def test_the_byte_limit_is_a_refusal_not_a_truncation(monkeypatch):
    def boom(*args, **kwargs):  # pragma: no cover - must not run
        raise AssertionError("an over-limit batch starts nothing")

    monkeypatch.setattr(reviewmath, "_run_process", boom)
    assert reviewmath.MAX_INPUT_BYTES == 4 * 1024 * 1024
    fat = [
        reviewmath.WidthQuery(query_id=f"q{index}-{'x' * 1100}", amps=3.0, inner=bool(index % 2))
        for index in range(reviewmath.MAX_QUERIES)
    ]
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        _ask(fat)
    assert str(reviewmath.MAX_INPUT_BYTES) in str(caught.value)


def test_a_query_that_could_not_be_asked_is_refused_before_the_process(monkeypatch):
    def boom(*args, **kwargs):  # pragma: no cover - must not run
        raise AssertionError("a malformed query starts nothing")

    monkeypatch.setattr(reviewmath, "_run_process", boom)

    def query(**overrides):
        fields = {"query_id": "w", "amps": 3.0, "inner": False}
        fields.update(overrides)
        return reviewmath.WidthQuery(**fields)

    for build in (
        lambda: query(query_id=""),
        lambda: query(amps=True),
        lambda: query(amps=float("inf")),
        lambda: query(inner=0),
        lambda: query(thickness_mil=0.0),
        lambda: query(thickness_mil=float("nan")),
    ):
        with pytest.raises(reviewmath.ReviewMathBackendError):
            _ask([build()])


def test_the_rule_records_a_backend_failure_by_name(monkeypatch):
    from boardwise.engines.review import _run_rules

    monkeypatch.setenv(reviewmath.MODE_ENV, "require")
    monkeypatch.setenv("BOARDWISE_RUST_BIN", "/nonexistent/boardwise-cli")
    collector: list[str] = []
    findings = _run_rules(
        _ctx(_two_layer_board(), "3A"), [TrackAmpacity()], rules_errored=collector
    )
    assert findings == []
    assert collector == ["pcb-track-ampacity"]
    # …and the direct adapter call still shows the specific reason.
    with pytest.raises(reviewmath.ReviewMathBackendError):
        reviewmath.rust_required_widths(_queries(1))


# ---------------------------------------------------------------------------
# the judgement does not move: off and require agree, case by case
# ---------------------------------------------------------------------------

_BOUNDARY = required_width_mil(3.0)


def _cases() -> dict[str, PcbReviewContext]:
    return {
        "exact-threshold": _ctx(_board([_track("t1", x1=0.0, y1=0.0, x2=900.0, y2=0.0, width=_BOUNDARY)]), "3A"),
        "just-below": _ctx(_board([_track("t1", x1=0.0, y1=0.0, x2=900.0, y2=0.0, width=_BOUNDARY - 2e-9)]), "3A"),
        "outer-passes-inner-fails": _ctx(_two_layer_board(60.0), "3A"),
        "no-tracks": _ctx(_board([], [_pour("p1", x0=0.0, y0=0.0, x1=500.0, y1=500.0)]), "3A"),
        "undefined-layer": _ctx(
            _board([_track("t1", x1=0.0, y1=0.0, x2=900.0, y2=0.0, width=10.0, layer=99)]), "3A"
        ),
        "unreadable-current": _ctx(_two_layer_board(), "5V"),
        "branch": _ctx(_real_board_shape(), "1.88A"),
    }


@pytest.mark.parametrize("case", sorted(_cases()))
def test_off_and_require_reach_the_same_findings(monkeypatch, stub, require_mode, case):
    ctx = _cases()[case]
    monkeypatch.setenv(reviewmath.MODE_ENV, "off")
    off = [asdict(finding) for finding in TrackAmpacity().check(ctx)]
    monkeypatch.setenv(reviewmath.MODE_ENV, "require")
    require = [asdict(finding) for finding in TrackAmpacity().check(ctx)]
    assert off == require, case
    assert len(stub.calls) <= 1, case


def test_the_threshold_edge_is_the_same_judgement_in_both_modes(monkeypatch, stub, require_mode):
    exact = _board([_track("t1", x1=0.0, y1=0.0, x2=900.0, y2=0.0, width=_BOUNDARY)])
    under = _board([_track("t1", x1=0.0, y1=0.0, x2=900.0, y2=0.0, width=_BOUNDARY - 2e-9)])
    # The 1e-9 epsilon the layer comparison has always had: `min_width + 1e-9`.
    assert TrackAmpacity().check(_ctx(exact, "3A")) == []
    errors = TrackAmpacity().check(_ctx(under, "3A"))
    assert [f.severity for f in errors] == ["ERROR"]


# ---------------------------------------------------------------------------
# the real binary: the public fixture, both modes, one process, two queries
# ---------------------------------------------------------------------------


def _robot_payload(findings, section, model, intent) -> dict:
    currents = declared_currents(
        PcbReviewContext(board=None, model=model, intent=intent, module_of={})
    )
    return {
        "findings": [asdict(finding) for finding in findings],
        "section": section,
        "currents": {
            net: [value, where] for net, (value, where) in sorted(currents.items())
        },
    }


@requires_rust
def test_the_robot_fixture_is_byte_identical_in_both_modes(monkeypatch):
    monkeypatch.setenv("BOARDWISE_RUST_BIN", str(RUST))
    intent = DesignIntent.load(INTENT_PATH)
    model, _ = cli._load_model(FIXTURE, view="schematic")
    digests = {}
    for mode in ("off", "require"):
        monkeypatch.setenv(reviewmath.MODE_ENV, mode)
        seen: list[dict] = []
        real_run = reviewmath._run_process

        def counting(argv, payload, timeout, _real=real_run, _seen=seen):
            _seen.append({"argv": list(argv), "request": json.loads(payload)})
            return _real(argv, payload, timeout)

        monkeypatch.setattr(reviewmath, "_run_process", counting)
        findings, section = run_pcb_review(
            FIXTURE, model=model, intent=intent, rules=[TrackAmpacity()]
        )
        digests[mode] = hashlib.sha256(
            canonical_bytes(_robot_payload(findings, section, model, intent))
        ).hexdigest()
        assert digests[mode] == ROBOT_SHA256, (mode, digests[mode])
        assert section["rules_errored"] == [], mode
        assert section["boards"][0]["checksRun"] == ["pcb-track-ampacity"], mode
        if mode == "off":
            assert seen == [], "off starts no process"
        else:
            # One process, two queries: the two declarations are both 3 A.
            assert len(seen) == 1, seen
            assert len(seen[0]["request"]["queries"]) == 2, seen
            assert [query["amps"] for query in seen[0]["request"]["queries"]] == [3.0, 3.0]
            assert [query["inner"] for query in seen[0]["request"]["queries"]] == [False, True]
        monkeypatch.setattr(reviewmath, "_run_process", real_run)
    assert digests["off"] == digests["require"] == ROBOT_SHA256


@requires_rust
def test_the_real_binary_refuses_a_malformed_batch_through_the_adapter(monkeypatch):
    monkeypatch.setenv("BOARDWISE_RUST_BIN", str(RUST))
    request = reviewmath.request_document([reviewmath.WidthQuery(query_id="w", amps=3.0, inner=False)])
    completed = reviewmath._run_process(
        [str(RUST), "review-math"], json.dumps(request).encode(), reviewmath.PROCESS_TIMEOUT_S
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == b""
    envelope = json.loads(completed.stdout)
    assert envelope["schema"] == reviewmath.RESULT_SCHEMA
    assert envelope["results"][0]["value"] == required_width_mil(3.0)

    broken = reviewmath._run_process(
        [str(RUST), "review-math"],
        b'{"schema":"boardwise.review-math-sample/1","name":"n","queries":[{"queryId":"w","operation":"required_width_mil","amps":true}]}',
        reviewmath.PROCESS_TIMEOUT_S,
    )
    assert broken.returncode == 2
    assert broken.stdout == b""
    failure = json.loads(broken.stderr)
    assert failure["schema"] == "boardwise.cli-result/1"
    assert failure["command"] == "review-math"
    assert failure["error"]["code"] == "BAD_REQUEST"
