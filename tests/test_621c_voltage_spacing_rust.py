"""621C: ``pcb-voltage-spacing`` asks the Rust core, once, when told to.

The batch is a vertical slice of one **criterion** — the required spacing a pair
of nets is judged against — so this file pins each layer separately and then the
whole:

* **``off`` does not move** — the per-pair ``required_spacing_mil(judged)`` call
  stays where it was, at the same module-level name (so the monkeypatch surface
  is intact), and no process is started even when the environment names a binary
  that is not there;
* **the channel the review-math batch travels on** — the superset of the two
  quantities the rule may judge (every ``abs(v)`` and every ``|a − b|`` of the
  priced voltages), asked once, with ``null`` as a *value* above 1000 V. 621D7
  retired the ``check``-level caller (the ``rule`` document judges the pairs
  now): the ``check``-level process assertions, the eleven-shape ``off``/``require``
  parity and the ``require`` half of the fixture digest live in
  ``tests/test_621d7_voltage_spacing_rule.py``, and what stays here is the
  channel's own unit tests plus the ``off`` rendering;
* **the adapter's refusals** — null-with-a-display, an int/bool/string value, a
  wrong operation, a missing or extra row, a repeated id, a timeout, a non-zero
  exit, bad JSON and a wrong schema tag are all refusals, and a **width** answer
  is still never allowed to be null (621B is not loosened by this batch);
* **the judgement does not move** — eleven synthetic shapes (WARN, silence, the
  swing bound, both exemptions, a short, the cross-layer drop, footprint pitch
  INFO and its external WARN, the >1000 V UNKNOWN, a missing voltage) produce
  byte-identical findings in ``off`` and ``require``;
* **the fixture** — the public ROBOT fixture's Finding+section+voltages+
  conflicts canonical SHA-256 is the frozen ``38256374…`` with ``off``, and no
  binary is touched.

The synthetic half drives the adapter against a *stub* process that answers the
same time-independent arithmetic (the arithmetic itself is 621A's).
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
from boardwise.core.designintent import DesignIntent, IntentRail
from boardwise.core.geometry import PadGeometry
from boardwise.engines.pcbreview import run_pcb_review
from boardwise.core import reviewmath as core_reviewmath
from boardwise.rules import reviewmath
from boardwise.rules.pcb import ipc
from boardwise.rules.pcb.base import PcbReviewContext
from boardwise.rules.pcb.ipc import VoltageSpacing, declared_voltages, required_spacing_mil
from tools.differential_compare import canonical_bytes

#: The synthetic vocabulary is 126c's — same pads, same tracks, same hand
#: subtraction — so this file adds the Rust seam rather than a second fixture
#: language for one rule.
from test_126c_pcb_ipc_rules import (  # noqa: E402  (after the import block)
    _board,
    _contract,
    _ctx,
    _pad,
    _track,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/ProPrj_ROBOT ctrl FOC_2026-09-16.epro2"
INTENT_PATH = ROOT / "blocklib/intents/robot-ctrl-foc.intent.json"

#: Canonical digest of the ROBOT fixture's Finding+section+voltages+conflicts.
#: Re-pinned after the grammar's value reading established VCC from the
#: architecture (one unknown-voltage finding retired) and 653 expanded the
#: circle outline (the false open-outline note retired). Off and require were
#: independently measured as the same 55ef17c4… document before this pin moved.
ROBOT_SHA256 = "55ef17c4519c1a761f24d63f5d06d2debb86b105b9d1989d641b61cbf4d2a71c"


def _rust_binary() -> Path | None:
    for candidate in reviewmath.binary_candidates({}):
        if candidate.is_file():
            return candidate
    return None


RUST = _rust_binary()


# ---------------------------------------------------------------------------
# the process seam: a stub that answers the same arithmetic
# ---------------------------------------------------------------------------


def _spacing_answer(payload: bytes) -> bytes:
    """What the Rust core answers for a spacing batch, computed by Python."""
    request = json.loads(payload)
    results = []
    for query in request["queries"]:
        value = required_spacing_mil(query["differentialVolts"])
        results.append(
            {
                "queryId": query["queryId"],
                "operation": query["operation"],
                "value": value,
                "displayMil": None if value is None else format(value, ".1f"),
            }
        )
    return json.dumps({"schema": reviewmath.RESULT_SCHEMA, "results": results}).encode(
        "utf-8"
    )


def _completed(stdout: bytes = b"", stderr: bytes = b"", returncode: int = 0):
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


class Stub:
    """A ``_run_process`` that records every call and answers like the core."""

    def __init__(self, respond=None):
        self.calls: list[dict] = []
        self._respond = respond or (
            lambda argv, payload, timeout: _completed(_spacing_answer(payload))
        )

    def __call__(self, argv, payload, timeout):
        self.calls.append({"argv": list(argv), "request": json.loads(payload)})
        return self._respond(list(argv), payload, timeout)

    @property
    def queries(self) -> list[dict]:
        return [query for call in self.calls for query in call["request"]["queries"]]

    @property
    def judged(self) -> list[float]:
        return [query["differentialVolts"] for query in self.queries]


@pytest.fixture
def stub(monkeypatch):
    installed = Stub()
    monkeypatch.setattr(reviewmath, "_run_process", installed)
    monkeypatch.setenv("BOARDWISE_RUST_BIN", str(RUST) if RUST else os.devnull)
    return installed


@pytest.fixture
def require_mode(monkeypatch):
    """`require`, and a binary path that need not exist.

    The resolver is the **shared** module's (621D1 §2): since 621D7 the rule asks
    its own `rule` document through `core.reviewmath`, so that is where a test
    without a binary points.
    """
    monkeypatch.setenv(reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(
        core_reviewmath, "resolve_binary", lambda environ=None: Path("boardwise-cli")
    )


def _ask(differentials: list[float]) -> list[reviewmath.SpacingQuery]:
    return [
        reviewmath.SpacingQuery(query_id=f"s{index}", differential_volts=value)
        for index, value in enumerate(differentials)
    ]


# ---------------------------------------------------------------------------
# the adapter: one document, two operations, one process discipline
# ---------------------------------------------------------------------------


def test_a_spacing_batch_states_its_own_operation_and_name(stub):
    answers = reviewmath.rust_required_spacings(_ask([8.7, 0.0]))
    assert answers == {"s0": 4.0, "s1": 4.0}
    assert len(stub.calls) == 1
    request = stub.calls[0]["request"]
    assert request["name"] == reviewmath.SPACING_BATCH_NAME == "pcb-voltage-spacing"
    assert [query["operation"] for query in request["queries"]] == [
        reviewmath.SPACING_OPERATION,
        reviewmath.SPACING_OPERATION,
    ]
    assert [query["differentialVolts"] for query in request["queries"]] == [8.7, 0.0]
    # The width payload's fields are not the spacing payload's: no `amps` here.
    assert all("amps" not in query for query in request["queries"])


def test_a_null_answer_is_the_table_declining_and_travels_as_a_value(stub):
    """Above the table's ceiling the core says ``null`` — an answer, not an error."""
    answers = reviewmath.rust_required_spacings(_ask([1200.0]))
    assert answers == {"s0": None}
    assert required_spacing_mil(1200.0) is None
    assert required_spacing_mil(1000.0) is not None


def test_a_spacing_value_still_owes_its_one_decimal_display(stub):
    def respond(argv, payload, timeout):
        return _completed(
            json.dumps(
                {
                    "schema": reviewmath.RESULT_SCHEMA,
                    "results": [
                        {
                            "queryId": "s0",
                            "operation": reviewmath.SPACING_OPERATION,
                            "value": 4.0,
                            "displayMil": "4.00",
                        }
                    ],
                }
            ).encode("utf-8")
        )

    stub._respond = respond
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        reviewmath.rust_required_spacings(_ask([0.0]))
    assert "displayMil" in str(caught.value)


def test_null_with_a_display_is_refused(stub):
    def respond(argv, payload, timeout):
        return _completed(
            json.dumps(
                {
                    "schema": reviewmath.RESULT_SCHEMA,
                    "results": [
                        {
                            "queryId": "s0",
                            "operation": reviewmath.SPACING_OPERATION,
                            "value": None,
                            "displayMil": "4.0",
                        }
                    ],
                }
            ).encode("utf-8")
        )

    stub._respond = respond
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        reviewmath.rust_required_spacings(_ask([1200.0]))
    assert "null in both" in str(caught.value)


@pytest.mark.parametrize("value", [4, True, "4.0", [4.0]])
def test_a_non_float_spacing_value_is_refused(stub, value):
    def respond(argv, payload, timeout):
        return _completed(
            json.dumps(
                {
                    "schema": reviewmath.RESULT_SCHEMA,
                    "results": [
                        {
                            "queryId": "s0",
                            "operation": reviewmath.SPACING_OPERATION,
                            "value": value,
                            "displayMil": "4.0",
                        }
                    ],
                }
            ).encode("utf-8")
        )

    stub._respond = respond
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        reviewmath.rust_required_spacings(_ask([0.0]))
    assert "finite JSON float" in str(caught.value)


def test_a_wrong_operation_is_refused_against_the_query_not_the_batch(stub):
    """A width answer to a spacing question is a refusal, not a number."""

    def respond(argv, payload, timeout):
        return _completed(
            json.dumps(
                {
                    "schema": reviewmath.RESULT_SCHEMA,
                    "results": [
                        {
                            "queryId": "s0",
                            "operation": reviewmath.WIDTH_OPERATION,
                            "value": 4.0,
                            "displayMil": "4.0",
                        }
                    ],
                }
            ).encode("utf-8")
        )

    stub._respond = respond
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        reviewmath.rust_required_spacings(_ask([0.0]))
    assert reviewmath.WIDTH_OPERATION in str(caught.value)


def test_a_width_answer_is_still_never_null(stub):
    """621B's width contract is not loosened by the spacing one."""

    def respond(argv, payload, timeout):
        return _completed(
            json.dumps(
                {
                    "schema": reviewmath.RESULT_SCHEMA,
                    "results": [
                        {
                            "queryId": "w0",
                            "operation": reviewmath.WIDTH_OPERATION,
                            "value": None,
                            "displayMil": None,
                        }
                    ],
                }
            ).encode("utf-8")
        )

    stub._respond = respond
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        reviewmath.rust_required_widths(
            [reviewmath.WidthQuery(query_id="w0", amps=3.0, inner=False)]
        )
    assert "value" in str(caught.value)


@pytest.mark.parametrize("count", [0, 2])
def test_a_result_count_that_is_not_the_query_count_is_refused(stub, count):
    rows = [
        {
            "queryId": "s0",
            "operation": reviewmath.SPACING_OPERATION,
            "value": 4.0,
            "displayMil": "4.0",
        }
    ] * count

    def respond(argv, payload, timeout):
        return _completed(
            json.dumps({"schema": reviewmath.RESULT_SCHEMA, "results": rows}).encode(
                "utf-8"
            )
        )

    stub._respond = respond
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        reviewmath.rust_required_spacings(_ask([0.0]))
    assert "partial batch is refused" in str(caught.value)


def test_a_repeated_spacing_query_id_is_refused_before_the_process(stub):
    queries = [
        reviewmath.SpacingQuery(query_id="s0", differential_volts=0.0),
        reviewmath.SpacingQuery(query_id="s0", differential_volts=4.0),
    ]
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        reviewmath.rust_required_spacings(queries)
    assert "repeats queryId" in str(caught.value)
    assert stub.calls == []


@pytest.mark.parametrize(
    "kwargs",
    [
        {"query_id": "", "differential_volts": 0.0},
        {"query_id": "s0", "differential_volts": True},
        {"query_id": "s0", "differential_volts": "4"},
        {"query_id": "s0", "differential_volts": float("nan")},
        {"query_id": "s0", "differential_volts": float("inf")},
    ],
)
def test_a_spacing_query_that_could_not_be_asked_is_refused_before_the_process(
    stub, kwargs
):
    with pytest.raises(reviewmath.ReviewMathBackendError):
        reviewmath.rust_required_spacings([reviewmath.SpacingQuery(**kwargs)])
    assert stub.calls == []


@pytest.mark.parametrize(
    "respond",
    [
        lambda argv, payload, timeout: _completed(b"not json"),
        lambda argv, payload, timeout: _completed(
            json.dumps({"schema": "boardwise.review-math/2", "results": []}).encode()
        ),
        lambda argv, payload, timeout: _completed(b"", b'{"error":{"message":"boom"}}', 2),
        lambda argv, payload, timeout: _completed(b"{}", b"warning", 0),
    ],
)
def test_a_broken_spacing_batch_is_refused_not_answered_in_python(stub, respond):
    stub._respond = respond
    queries = _ask([0.0])
    with pytest.raises(reviewmath.ReviewMathBackendError):
        reviewmath.rust_required_spacings(queries)


def test_a_spacing_timeout_is_refused_not_retried(stub):
    def respond(argv, payload, timeout):
        raise subprocess.TimeoutExpired(argv, timeout)

    stub._respond = respond
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        reviewmath.rust_required_spacings(_ask([0.0]))
    assert "did not answer within" in str(caught.value)
    assert len(stub.calls) == 1, "a timeout is refused, never retried"


def test_an_empty_spacing_batch_starts_nothing(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("an empty batch must not start a process")

    monkeypatch.setattr(reviewmath, "_run_process", boom)
    monkeypatch.setattr(reviewmath, "resolve_binary", boom)
    assert reviewmath.rust_required_spacings([]) == {}


# ---------------------------------------------------------------------------
# the limits: 90 voltages are 4095 queries, 91 are refused whole
# ---------------------------------------------------------------------------


def _priced(count: int) -> dict[str, tuple[float, str]]:
    """``count`` unique priced nets, net 0 the board's own 0 V reference."""
    return {f"n{index}": (index * 1.5, "synthetic") for index in range(count)}


def test_ninety_voltages_are_one_batch_and_at_most_4095_queries(stub):
    """4095 queries in **one** process — the channel at its own ceiling.

    621D7 retired ``ipc._spacing_batch``: the rule's superset (every ``abs(v)``
    and every ``|a − b|`` of the priced voltages) is no longer a query list — the
    ``rule`` document states one row per net pair instead. What is pinned here is
    the channel the number came from: ``n + n(n−1)/2`` at ninety voltages is
    4095, and 4095 queries travel in one batch.
    """
    asked = [float(index) for index in range(4095)]
    answers = reviewmath.rust_required_spacings(_ask(asked))
    assert 90 + 90 * 89 // 2 == 4095
    assert len(stub.calls) == 1
    assert len(answers) == len(stub.queries) == 4095
    assert stub.judged == asked


def test_the_batch_limit_is_4096_so_the_ninety_one_voltage_bound_is_refused(stub):
    """91 voltages bound 4186 queries: refused whole, never split per pair."""
    assert 91 + 91 * 90 // 2 == 4186 > reviewmath.MAX_QUERIES == 4096
    accepted = reviewmath.rust_required_spacings(_ask([float(index) for index in range(4095)]))
    assert len(accepted) == 4095
    assert len(stub.calls) == 1
    stub.calls.clear()
    with pytest.raises(reviewmath.ReviewMathBackendError) as caught:
        reviewmath.rust_required_spacings(
            _ask([float(index) for index in range(4186)])
        )
    assert "at most 4096 queries" in str(caught.value)
    assert "4186" in str(caught.value)
    assert stub.calls == [], "refused whole, never split into several processes"


# ---------------------------------------------------------------------------
# the rule: off and require agree, shape by shape
# ---------------------------------------------------------------------------


def _rails(*pairs: tuple[str, str]) -> DesignIntent:
    return _contract(rails=[IntentRail(net=net, slots={"voltage": v}) for net, v in pairs])


def _layer_pad(component: str, pin: str, *, x: float, net: str, layer_id: int) -> PadGeometry:
    """126c's 40x40 pad, on a stated layer — 126c's own pads are layer 1 only."""
    return PadGeometry(
        id=f"{component}.{pin}",
        component=component,
        pin_number=pin,
        net=net,
        footprint_layer_id=layer_id,
        x=x,
        y=0.0,
        width=40.0,
        height=40.0,
        shape="RECT",
        angle=0.0,
    )


def _cases() -> dict[str, tuple[PcbReviewContext, list[str]]]:
    """Eleven shapes, each with the severities the rule has always produced."""
    return {
        # `+24V` 24 V against `GND` 0 V: the 15–30 V band's 4 mil, on a 2 mil gap.
        "warn-24v-gnd": (
            _ctx(
                _board(
                    [_pad("J1", "1", x=0.0, y=0.0, net="+24V"),
                     _pad("J2", "1", x=42.0, y=0.0, net="GND")],
                    [],
                ),
                None,
                _rails(("+24V", "24V")),
            ),
            ["WARN"],
        ),
        # `+24V` against `+5V`: 19 V apart → the same 4 mil band, a 5 mil gap.
        "pass-24v-5v": (
            _ctx(
                _board(
                    [_pad("J1", "1", x=0.0, y=0.0, net="+24V"),
                     _pad("J2", "1", x=45.0, y=0.0, net="+5V")],
                    [],
                ),
                None,
                _rails(("+24V", "24V"), ("+5V", "5V")),
            ),
            [],
        ),
        # 516's same-nominal case: two 311 V names 60 mil apart, judged by the
        # swing bound (311 V → 100 mil), not by their 0 V difference.
        "swing-bound-311v": (
            _ctx(
                _board(
                    [_pad("J1", "1", x=0.0, y=0.0, net="HV"),
                     _pad("J2", "1", x=100.0, y=0.0, net="U")],
                    [],
                ),
                None,
                _rails(("HV", "311V"), ("U", "311V")),
            ),
            ["WARN"],
        ),
        # 岳裁定 4: two grounds are one node, 2 mil apart or not.
        "two-grounds": (
            _ctx(
                _board(
                    [_pad("G1", "1", x=0.0, y=0.0, net="GND"),
                     _pad("G2", "1", x=42.0, y=0.0, net="PGND")],
                    [],
                ),
                None,
                None,
            ),
            [],
        ),
        # The design's own join: one potential and coincident copper.
        "coincident-same-potential": (
            _ctx(
                _board(
                    [_pad("J1", "1", x=0.0, y=0.0, net="RAIL_A"),
                     _pad("J2", "1", x=0.0, y=0.0, net="RAIL_B")],
                    [],
                ),
                None,
                _rails(("RAIL_A", "5V"), ("RAIL_B", "5V")),
            ),
            [],
        ),
        # … but overlap alone is a short, not an exemption.
        "touching-different-voltage": (
            _ctx(
                _board(
                    [_pad("J1", "1", x=0.0, y=0.0, net="RAIL_A"),
                     _pad("J2", "1", x=0.0, y=0.0, net="RAIL_B")],
                    [],
                ),
                None,
                _rails(("RAIL_A", "5V"), ("RAIL_B", "12V")),
            ),
            ["WARN"],
        ),
        # 127b: closest copper a prepreg apart is not a layout gap.
        "cross-layer-drop": (
            _ctx(
                _board(
                    [_layer_pad("J1", "1", x=0.0, net="HV", layer_id=1),
                     _layer_pad("J2", "1", x=0.0, net="SIG", layer_id=2)],
                    [],
                ),
                None,
                _rails(("HV", "311V"), ("SIG", "5V")),
            ),
            [],
        ),
        # issue #85: the pair is one footprint's own pitch, the external pair is
        # over the band → reported, INFO.
        "pitch-info": (
            _ctx(
                _board(
                    [_pad("U1", "1", x=0.0, y=0.0, net="HV"),
                     _pad("U1", "2", x=0.0, y=60.0, net="GND")],
                    [
                        _track("hv-1", x1=-900.0, y1=-200.0, x2=900.0, y2=-200.0,
                               net="HV", width=10.0),
                        _track("gnd-1", x1=-900.0, y1=400.0, x2=900.0, y2=400.0,
                               net="GND", width=10.0),
                    ],
                ),
                None,
                _rails(("HV", "311V")),
            ),
            ["INFO"],
        ),
        # Same pitch, an external pair under the band → the WARN it always was.
        "pitch-external-warn": (
            _ctx(
                _board(
                    [_pad("U1", "1", x=0.0, y=0.0, net="HV"),
                     _pad("U1", "2", x=0.0, y=60.0, net="GND")],
                    [
                        _track("hv-1", x1=400.0, y1=0.0, x2=600.0, y2=0.0,
                               net="HV", width=10.0),
                        _track("gnd-1", x1=400.0, y1=50.0, x2=600.0, y2=50.0,
                               net="GND", width=10.0),
                    ],
                ),
                None,
                _rails(("HV", "311V")),
            ),
            ["WARN"],
        ),
        # Above the table's ceiling the band is UNKNOWN, not extrapolated.
        "over-1000v": (
            _ctx(
                _board(
                    [_pad("J1", "1", x=0.0, y=0.0, net="HV2"),
                     _pad("J2", "1", x=140.0, y=0.0, net="GND")],
                    [],
                ),
                None,
                _rails(("HV2", "1200V")),
            ),
            ["INFO"],
        ),
        # A rail nobody priced: one UNKNOWN row beside a pair that passes.
        "missing-voltage": (
            _ctx(
                _board(
                    [_pad("J1", "1", x=0.0, y=0.0, net="VCC"),
                     _pad("J2", "1", x=300.0, y=0.0, net="+5V"),
                     _pad("J3", "1", x=600.0, y=0.0, net="GND")],
                    [],
                ),
                None,
                _contract(
                    rails=[
                        IntentRail(net="VCC", slots={}),
                        IntentRail(net="+5V", slots={"voltage": "5V"}),
                    ]
                ),
            ),
            ["INFO"],
        ),
    }


@pytest.mark.parametrize("case", sorted(_cases()))
def test_off_renders_the_eleven_shapes(monkeypatch, case):
    """``off`` keeps the Python judgement and every word of it (621D7 moved the
    ``require`` half to ``tests/test_621d7_voltage_spacing_rule.py``, where one
    ``rule`` process answers these same eleven shapes)."""
    ctx, expected = _cases()[case]
    monkeypatch.setenv("BOARDWISE_RUST_BIN", "/nonexistent/boardwise-cli")
    monkeypatch.setenv(reviewmath.MODE_ENV, "off")
    off = [asdict(finding) for finding in VoltageSpacing().check(ctx)]
    assert [row["severity"] for row in off] == expected, case


def test_the_three_voltage_robot_shape_is_four_queries(stub):
    """`{0.0, 3.3, 12.0}` → `{0.0, 3.3, 8.7, 12.0}`: four queries, one process.

    621D7 retired ``ipc._spacing_batch`` (the rule batch judges the pairs now), so
    this is the ``review-math`` channel's own unit test — the surface
    ``rules/reviewmath.rust_required_spacings`` still serves the differential and
    621B's neighbours."""
    answers = reviewmath.rust_required_spacings(_ask([0.0, 3.3, 8.7, 12.0]))
    assert sorted(answers) == ["s0", "s1", "s2", "s3"]
    assert all(answer == 4.0 for answer in answers.values())
    assert len(stub.calls) == 1
    assert stub.judged == [0.0, 3.3, 8.7, 12.0]


def test_off_keeps_the_python_call_per_pair(monkeypatch):
    """The monkeypatch surface 621B's neighbours use stays exactly where it was."""
    ctx, _ = _cases()["swing-bound-311v"]
    monkeypatch.setenv(reviewmath.MODE_ENV, "off")
    monkeypatch.setenv("BOARDWISE_RUST_BIN", "/nonexistent/boardwise-cli")
    seen: list[float] = []
    real = ipc.required_spacing_mil

    def counting(judged):
        seen.append(judged)
        return real(judged)

    monkeypatch.setattr(ipc, "required_spacing_mil", counting)
    findings = VoltageSpacing().check(ctx)
    assert seen == [311.0], "one call, with the judged quantity"
    assert [finding.severity for finding in findings] == ["WARN"]


def test_a_board_with_no_pair_starts_no_process(monkeypatch, require_mode):
    """One priced net, no pair to judge: no document at all (§3's own rule)."""

    def boom(argv, payload, timeout):
        raise AssertionError("one priced net is no pair, so no process")

    ctx = _ctx(
        _board([_pad("G1", "1", x=0.0, y=0.0, net="GND")], []),
        None,
        _contract(rails=[IntentRail(net="VCC", slots={})]),
    )
    monkeypatch.setattr(core_reviewmath, "_run_process", boom)
    VoltageSpacing().check(ctx)


def test_a_backend_failure_is_one_named_broken_rule(monkeypatch, require_mode):
    from boardwise.engines.review import _run_rules

    def refuse(argv, payload, timeout):
        raise OSError("no such binary")

    monkeypatch.setattr(core_reviewmath, "_run_process", refuse)
    ctx, _ = _cases()["swing-bound-311v"]
    collector: list[str] = []
    findings = _run_rules(ctx, [VoltageSpacing()], rules_errored=collector)
    assert findings == []
    assert collector == ["pcb-voltage-spacing"]


def _robot_payload(findings, section, model, intent) -> dict:
    ctx = PcbReviewContext(board=None, model=model, intent=intent, module_of={})
    voltages, conflicts = declared_voltages(ctx, model)
    return {
        "findings": [asdict(finding) for finding in findings],
        "section": section,
        "voltages": {
            net: [value, where] for net, (value, where) in sorted(voltages.items())
        },
        "conflicts": conflicts,
    }


def test_the_robot_fixture_keeps_the_frozen_off_digest(monkeypatch):
    """The public fixture's Finding+section digest, frozen before 621C existed.

    621D7 moved the **require** half of this pin to
    ``tests/test_621d7_voltage_spacing_rule.py``, which drives the same run
    through one stubbed ``rule`` process and pins the same digest. ``off`` is
    pinned here, with no binary in sight.
    """
    monkeypatch.setenv("BOARDWISE_RUST_BIN", "/nonexistent/boardwise-cli")
    monkeypatch.setenv(reviewmath.MODE_ENV, "off")
    intent = DesignIntent.load(INTENT_PATH)
    model, _ = cli._load_model(FIXTURE, view="schematic")
    seen: list[str] = []

    def counting(argv, payload, timeout, _seen=seen):
        _seen.append(argv[1])
        raise AssertionError("off starts no process")

    monkeypatch.setattr(core_reviewmath, "_run_process", counting)
    findings, section = run_pcb_review(
        FIXTURE, model=model, intent=intent, rules=[VoltageSpacing()]
    )
    digest = hashlib.sha256(
        canonical_bytes(_robot_payload(findings, section, model, intent))
    ).hexdigest()
    assert digest == ROBOT_SHA256, digest
    assert section["rules_errored"] == []
    assert section["boards"][0]["checksRun"] == ["pcb-voltage-spacing"]
    assert seen == [], "off starts no process"
