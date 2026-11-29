"""686 — an optional wall-clock bound for the packing search (hole 636A-04).

HEAD bounded the search only by ``max_nodes`` (20000 candidates, already a keyword
argument of ``pack_frames``); nothing bounded *time*, so a caller that raised the
node budget could wait arbitrarily long, and the page compiler never even passed
a node budget down.  This batch adds ``time_budget_s``: ``None`` (default) reads
no clock at all and leaves every answer byte-identical, while a number stops the
search once that many seconds elapsed.

The stop is reported with the packer's existing ``truncated`` status and the
existing ``budget-exhausted`` code — no new status value, because the downstream
closed set (``pagecompiler._PACKING_KINDS``) is a different layer's vocabulary —
and the detail says the stop was on **time**, not proof that nothing fits.

Determinism discipline: the default path is pinned by comparing a full battery
against the pre-change module (see ``.tmp_686``), and the timeout tests use a
**zero-second** budget, which fires before the first candidate on every machine.
No test asserts a measured duration: wall clock varies in CI.  The one timing
word these tests require is the detail's own ``measured <n>s`` reading.
"""

from __future__ import annotations

import inspect
import math

import pytest
from types import SimpleNamespace

from boardwise.engines import pagecompiler, pagepacking

PAGE = (0.0, 0.0, 640.0, 420.0)
TWO = ({"a": (0.0, 0.0, 100.0, 300.0), "b": (0.0, 0.0, 100.0, 100.0)}, ("a", "b"),
       (0.0, 0.0, 240.0, 400.0))
WHY = "636A-04: the search needs a wall-clock bound, and its stop must say so"


def _pack(*args, **kwargs):
    return pagepacking.pack_frames(*args, **kwargs)


def _timed_out():
    return _pack({"a": (0.0, 0.0, 100.0, 100.0)}, ("a",), PAGE, time_budget_s=0.0)


# --------------------------------------------------------------------------- #
# The default is the pre-686 packer, clock untouched
# --------------------------------------------------------------------------- #


def test_the_default_budget_is_none_and_max_nodes_is_public() -> None:
    """Both bounds are visible on the signature; ``None`` is the shipped default.

    ``max_nodes`` existed before this batch but was not forwarded by the page
    compiler; on this layer it is public and pinned here so a later change cannot
    quietly make the time budget mandatory.
    """
    parameters = inspect.signature(pagepacking.pack_frames).parameters
    assert parameters["time_budget_s"].default is None
    assert parameters["max_nodes"].default == pagepacking.DEFAULT_MAX_NODES == 20000
    assert pagepacking.DEFAULT_TIME_BUDGET_S is None


def test_the_default_path_never_reads_a_clock(monkeypatch) -> None:
    """``time_budget_s=None`` means no clock at all, not a very large budget.

    Patching the module's own clock to explode is the sharpest available proof:
    a default call that consulted it would fail here instead of quietly costing
    a syscall per candidate.
    """

    def _boom() -> float:
        raise AssertionError("the default (unbounded) path must not read the clock")

    monkeypatch.setattr(pagepacking.time, "monotonic", _boom)
    result = _pack(*TWO[0:2], TWO[2])
    assert result.ok and result.status == pagepacking.STATUS_PACKED
    assert result.nodes == 3


def test_explicit_none_and_a_generous_budget_change_nothing() -> None:
    frames, order, page = TWO
    baseline = _pack(frames, order, page)
    assert _pack(frames, order, page, time_budget_s=None) == baseline
    assert _pack(frames, order, page, time_budget_s=3600.0) == baseline


# --------------------------------------------------------------------------- #
# A zero-second budget is a deterministic time stop
# --------------------------------------------------------------------------- #


def test_zero_budget_stops_on_time_with_the_existing_truncated_status() -> None:
    result = _timed_out()
    assert result.status == pagepacking.STATUS_TRUNCATED
    assert result.truncated and not result.ok
    assert result.placements == () and result.frames == {}
    assert result.failure is not None
    assert result.failure.code == pagepacking.FAILURE_BUDGET_EXHAUSTED
    assert result.nodes == 0, "a zero-second budget stops before the first candidate"


def test_the_detail_says_time_not_proof_and_carries_both_numbers() -> None:
    failure = _timed_out().failure
    assert failure is not None
    detail = failure.detail
    assert "time_budget_s=0s" in detail, detail
    assert "measured" in detail and detail.count("s") >= 2, detail
    assert "time stop" in detail, detail
    assert "not a proof" in detail, detail
    assert "unsat" not in detail.lower(), "a time stop must not read as a proof"


def test_the_action_tells_the_author_what_to_change() -> None:
    """Reuses the 684 table: the budget stop is answered, not just described."""
    failure = _timed_out().failure
    assert failure is not None
    assert failure.action == pagepacking.FAILURE_ACTIONS[
        pagepacking.FAILURE_BUDGET_EXHAUSTED
    ]
    assert "fewer modules" in failure.action
    assert "not a proof" in failure.action


def test_two_time_stops_agree_on_everything_but_the_measured_seconds() -> None:
    """The stop shape is deterministic; only the measured reading may vary."""
    first, second = _timed_out(), _timed_out()
    assert (first.status, first.nodes) == (second.status, second.nodes)
    assert first.failure is not None and second.failure is not None
    assert first.failure.code == second.failure.code
    assert "time_budget_s=0s" in first.failure.detail
    assert "time_budget_s=0s" in second.failure.detail


def test_a_hard_input_still_stops_at_zero_without_waiting() -> None:
    """Twenty frames that would otherwise search millions of nodes."""
    frames = {f"m{i}": (0.0, 0.0, 90.0, 90.0) for i in range(20)}
    order = tuple(f"m{i}" for i in range(20))
    result = _pack(frames, order, (0.0, 0.0, 400.0, 400.0), gap=0.0, grid=0.0,
                   time_budget_s=0.0)
    assert result.status == pagepacking.STATUS_TRUNCATED
    assert result.nodes == 0


# --------------------------------------------------------------------------- #
# Refused numbers, and the status vocabulary that did not grow
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "budget", [-1.0, -1, math.nan, math.inf, -math.inf, True, "1", object()]
)
def test_a_budget_that_is_not_a_duration_is_refused(budget: object) -> None:
    result = _pack({"a": (0.0, 0.0, 10.0, 10.0)}, ("a",), PAGE, time_budget_s=budget)
    assert result.status == pagepacking.STATUS_REJECTED
    assert result.failure is not None
    assert result.failure.code == pagepacking.FAILURE_INVALID_ARGUMENT
    assert "time_budget_s" in result.failure.detail
    assert result.nodes == 0


def test_a_zero_budget_is_a_legal_duration() -> None:
    """Zero is an intentional deterministic stop, not an invalid number."""
    assert _timed_out().failure is not None
    assert _timed_out().failure.code != pagepacking.FAILURE_INVALID_ARGUMENT


def test_no_new_status_value_was_added() -> None:
    """The status vocabulary is the downstream layer's closed set, untouched."""
    assert {
        pagepacking.STATUS_PACKED,
        pagepacking.STATUS_UNSAT,
        pagepacking.STATUS_TRUNCATED,
        pagepacking.STATUS_REJECTED,
    } == {"packed", "unsat", "truncated", "rejected"}
    assert pagecompiler._PACKING_KINDS[pagepacking.STATUS_TRUNCATED] == (
        pagecompiler.KIND_PACKING_TRUNCATED
    )


# --------------------------------------------------------------------------- #
# What the page compiler does with a timed-out answer
# --------------------------------------------------------------------------- #

_VARIANT = SimpleNamespace(label="compact#1", order=("A",))
_BUDGET = SimpleNamespace(module_gap=40.0, grid=5.0, page_box=(0.0, 0.0, 100.0, 100.0))
_INNER = (10.0, 10.0, 90.0, 90.0)
_LOCAL = {"A": (0.0, 0.0, 300.0, 200.0)}


def test_a_time_stop_reaches_the_page_layer_as_presentation_poor() -> None:
    """Status mapping is unchanged; the reason string carries the time reading.

    The category is pinned because a time stop is not a layout proof, and the
    page layer already maps ``truncated`` to ``presentation-poor``.
    """
    packed = _pack(_LOCAL, ("A",), (0.0, 0.0, 100.0, 100.0), gap=40.0, grid=5.0,
                   time_budget_s=0.0)
    failure = pagecompiler._packing_failure(_VARIANT, packed, _BUDGET, _INNER, _LOCAL)
    assert packed.status == pagepacking.STATUS_TRUNCATED
    assert failure.category == pagecompiler.FAILURE_PRESENTATION_POOR
    assert "time_budget_s=0s" in failure.detail
    assert "not a proof" in failure.detail
