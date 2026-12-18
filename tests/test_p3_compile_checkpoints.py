"""P3 T2c: compile must honour the checkpoint hooks inside placement and routing.

Fake-clock black-box controls over the repository's drawapply divider fixture.
The first candidate is produced, checked and registered by the real compiler;
only then is a second real build allowed to enter the original search loops.
"""

from __future__ import annotations

from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.engines import drawapply, drawcompiler as dc


FIXTURES = Path(__file__).resolve().parent / "fixtures" / "drawapply"
BOX = (0, -1000, 1200, 0)
ANNEAL = "placement anneal"
COST_FIELD = "routing cost field"
FORWARD = "routing forward search"


@pytest.fixture(scope="module")
def circuit() -> CircuitSpec:
    return CircuitSpec.load(FIXTURES / "divider.circuit.json")


@pytest.fixture(scope="module")
def presentation() -> PresentationSpec:
    return PresentationSpec.load(FIXTURES / "divider.presentation.json")


@pytest.fixture(scope="module")
def profiles():
    return drawapply.load_library(FIXTURES / "library.json")


@pytest.fixture(scope="module")
def baseline(circuit, presentation, profiles):
    def boom():
        raise AssertionError("time_budget_s=None must not read the clock")

    with patch.object(dc.time, "monotonic", boom):
        result = dc.compile(
            circuit, presentation, profiles, dc.CompileBudget(page_box=BOX)
        )
    assert result.ok, result.failures
    return result


def _digests(result) -> list[str]:
    return [plan.geometry_sha256() for plan in result.candidates]


def _compile_armed(
    circuit, presentation, profiles, *, stage, done, placement=None, force_router=False
):
    """Run compile with a gate spy that sets the fake clock only at one hook."""
    clock = [0.0]
    seen = []
    contexts = []
    held = []
    entered = {"place": 0, "cost_field": 0, "route": 0}
    original_variants = dc._variants
    original_record = dc._record_built_candidate
    original_gate = dc._time_budget_gate
    original_straight = dc._collinear
    original_bent = dc._elbow_route
    original_connect = dc._connect_net
    original_place = dc.placement.place
    original_route = dc._Router.route
    original_cost_field = dc._Router._cost_field
    connect_depth = [0]

    def variants(ctx):
        contexts.append(ctx)
        found = list(original_variants(ctx))
        if placement == "first":
            return [dc._topology_variant()]
        if placement == "second":
            return [found[0], dc._topology_variant()]
        return found

    def record(ctx, result, *args, **kwargs):
        answer = original_record(ctx, result, *args, **kwargs)
        if result.ranked and not held:
            assert all(item.plan.evidence.checked for item in result.ranked)
            held.extend(sorted(item.plan.geometry_sha256() for item in result.ranked))
        return answer

    def gate(ctx, which, done_count, planned):
        seen.append((which, done_count, planned))
        if (which, done_count) == (stage, done):
            clock[0] = 2.0
        return original_gate(ctx, which, done_count, planned)

    def connect(*args, **kwargs):
        connect_depth[0] += 1
        try:
            return original_connect(*args, **kwargs)
        finally:
            connect_depth[0] -= 1

    def straight(*args, **kwargs):
        if force_router and held and connect_depth[0]:
            return False
        return original_straight(*args, **kwargs)

    def bent(*args, **kwargs):
        if force_router and held and connect_depth[0]:
            return None
        return original_bent(*args, **kwargs)

    def place(*args, **kwargs):
        entered["place"] += 1
        return original_place(*args, **kwargs)

    def route(*args, **kwargs):
        entered["route"] += 1
        return original_route(*args, **kwargs)

    def cost_field(*args, **kwargs):
        entered["cost_field"] += 1
        return original_cost_field(*args, **kwargs)

    with ExitStack() as stack:
        stack.enter_context(patch.object(dc.time, "monotonic", lambda: clock[0]))
        stack.enter_context(patch.object(dc, "_variants", variants))
        stack.enter_context(patch.object(dc, "_record_built_candidate", record))
        stack.enter_context(patch.object(dc, "_time_budget_gate", gate))
        stack.enter_context(patch.object(dc.placement, "place", place))
        stack.enter_context(patch.object(dc._Router, "route", route))
        stack.enter_context(patch.object(dc._Router, "_cost_field", cost_field))
        if force_router:
            stack.enter_context(patch.object(dc, "_connect_net", connect))
            stack.enter_context(patch.object(dc, "_collinear", straight))
            stack.enter_context(patch.object(dc, "_elbow_route", bent))
        result = dc.compile(
            circuit, presentation, profiles,
            dc.CompileBudget(page_box=BOX, time_budget_s=1.0),
        )
    return result, held, seen, contexts, entered, clock


def _assert_stop(result, *, stage, done, planned_unknown=False):
    assert result.truncated is True
    assert result.stop is not None
    assert set(result.stop) == {"stage", "elapsed", "limit", "done", "planned"}
    assert result.stop["stage"] == stage
    assert result.stop["done"] == done
    assert result.stop["elapsed"] == pytest.approx(2.0)
    assert result.stop["limit"] == pytest.approx(1.0)
    if planned_unknown:
        assert result.stop["planned"] is None
    else:
        assert isinstance(result.stop["planned"], int)
        assert result.stop["planned"] > done


def _assert_note_unit(result, unit):
    notes = [note for note in result.notes if "time_budget_s=" in note]
    assert notes
    note = notes[-1]
    assert unit in note.lower()
    assert "of none" not in note.lower()
    assert "variant" not in note.lower()


def _assert_preserved(result, held):
    assert held, "the fixture must register a checked first candidate"
    assert result.ok, result.failures
    assert result.failures == []
    assert _digests(result) == held
    assert all(plan.evidence.checked for plan in result.candidates)


def test_placement_anneal_second_batch_stops_inside_real_place(circuit, presentation, profiles):
    result, held, seen, contexts, entered, _ = _compile_armed(
        circuit, presentation, profiles,
        stage=ANNEAL, done=32, placement="second",
    )
    assert entered["place"] > 0, "the real placement search never ran"
    _assert_stop(result, stage=ANNEAL, done=32)
    _assert_preserved(result, held)
    _assert_note_unit(result, "iteration")
    assert any(which == ANNEAL and count == 0 for which, count, _ in seen)
    assert contexts and contexts[0].topology is None, "an interrupted placement was cached"


def test_cost_field_second_batch_stops_the_reverse_heap(circuit, presentation, profiles):
    result, held, seen, contexts, entered, _ = _compile_armed(
        circuit, presentation, profiles,
        stage=COST_FIELD, done=128, force_router=True,
    )
    assert entered["route"] > 0 and entered["cost_field"] > 0
    _assert_stop(result, stage=COST_FIELD, done=128, planned_unknown=True)
    _assert_preserved(result, held)
    _assert_note_unit(result, "heap pop")
    assert any(which == COST_FIELD and count == 0 for which, count, _ in seen)
    assert contexts and contexts[0].topology is None


def test_forward_search_stops_at_a_real_heap_pop(circuit, presentation, profiles):
    result, held, seen, contexts, entered, _ = _compile_armed(
        circuit, presentation, profiles,
        stage=FORWARD, done=0, force_router=True,
    )
    assert entered["route"] > 0
    _assert_stop(result, stage=FORWARD, done=0, planned_unknown=True)
    _assert_preserved(result, held)
    _assert_note_unit(result, "heap pop")
    assert any(which == FORWARD for which, _, _ in seen), "the forward heap never ran"
    assert contexts and contexts[0].topology is None


def test_deep_stop_with_no_candidate_is_only_the_budget_refusal(circuit, presentation, profiles):
    result, held, seen, contexts, entered, _ = _compile_armed(
        circuit, presentation, profiles,
        stage=ANNEAL, done=0, placement="first",
    )
    assert entered["place"] > 0, "the real placement search never ran"
    assert held == []
    _assert_stop(result, stage=ANNEAL, done=0)
    _assert_note_unit(result, "iteration")
    assert contexts and contexts[0].topology is None
    assert result.candidates == [] and result.rejected == []
    assert result.ok is False
    assert len(result.failures) == 1
    failure = result.failures[0]
    detail = failure.detail.lower()
    assert failure.category == dc.FAILURE_LAYOUT_UNSAT
    assert "cut short" in detail and "not found inside the budget" in detail
    assert "found no legal candidate" not in detail
    assert not any("found no legal candidate" in note.lower() for note in result.notes)


def test_default_and_generous_budget_stay_untruncated(circuit, presentation, profiles, baseline):
    with patch.object(dc.time, "monotonic", lambda: 0.0):
        generous = dc.compile(
            circuit, presentation, profiles,
            dc.CompileBudget(page_box=BOX, time_budget_s=100.0),
        )
    assert generous.ok, generous.failures
    assert generous.truncated is False and generous.stop is None
    assert _digests(generous) == _digests(baseline)
    assert not any("time_budget_s=" in note for note in generous.notes)
