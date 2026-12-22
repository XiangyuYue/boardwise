"""P3 T1a: one compile clock, structured stops and preservation of verified work.

These are synthetic, fake-clock controls.  They do not measure real speed.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.engines import drawapply, drawcompiler as dc


FIXTURES = Path(__file__).resolve().parent / "fixtures" / "drawapply"
ISLAND_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "doorlock-group-assembler" / "single"
DIVIDER_BOX = (0, -1000, 1200, 0)
ISLAND_BOX = (0, 0, 1200, 1000)


@pytest.fixture(scope="module")
def circuit() -> CircuitSpec:
    return CircuitSpec.load(FIXTURES / "divider.circuit.json")


@pytest.fixture(scope="module")
def presentation() -> PresentationSpec:
    return PresentationSpec.load(FIXTURES / "divider.presentation.json")


@pytest.fixture(scope="module")
def profiles():
    return drawapply.load_library(FIXTURES / "library.json")


def _clock(*readings: float):
    calls = {"n": 0}

    def read() -> float:
        index = calls["n"]
        calls["n"] += 1
        return readings[min(index, len(readings) - 1)]

    read.calls = calls
    return read


def _compile(circuit, presentation, profiles, *, box=DIVIDER_BOX, **kwargs):
    budget = dc.CompileBudget(page_box=box, **kwargs)
    return dc.compile(circuit, presentation, profiles, budget)


def _digests(result) -> list[str]:
    return [plan.geometry_sha256() for plan in result.candidates]


def _assert_stop(result, *, stage, elapsed, limit, done=0):
    assert result.truncated is True
    assert result.stop is not None
    assert set(result.stop) == {"stage", "elapsed", "limit", "done", "planned"}
    assert result.stop["stage"] == stage
    assert result.stop["elapsed"] == pytest.approx(elapsed)
    assert result.stop["limit"] == pytest.approx(limit)
    assert result.stop["done"] == done
    assert isinstance(result.stop["planned"], int)
    assert result.stop["planned"] > done


def test_default_compile_reads_no_clock_and_reports_no_truncation(circuit, presentation, profiles):
    def boom():
        raise AssertionError("time_budget_s=None must not read the clock")

    with patch.object(dc.time, "monotonic", boom):
        result = dc.compile(circuit, presentation, profiles)
    assert result.ok, result.failures
    assert result.truncated is False
    assert result.stop is None
    assert all("time_budget_s=" not in note for note in result.notes)


def test_zero_budget_stops_at_first_ladder_gate_with_structured_fields(circuit, presentation, profiles):
    clock = _clock(0.0, 0.0)
    with patch.object(dc.time, "monotonic", clock):
        result = _compile(circuit, presentation, profiles, time_budget_s=0.0)
    assert clock.calls["n"] == 2
    assert not result.ok and result.candidates == [] and result.rejected == []
    assert result.failures and result.failures[0].category == "layout-unsat"
    _assert_stop(result, stage="variant build ladder", elapsed=0.0, limit=0.0)
    assert "the remaining variant(s) were not tried" in result.notes[-1]


def test_order_baseline_is_third_clock_read_and_has_structured_stop(circuit, presentation, profiles):
    clock = _clock(0.0, 0.0, 5.0)
    with patch.object(dc.time, "monotonic", clock):
        result = _compile(circuit, presentation, profiles, time_budget_s=1.0)
    assert clock.calls["n"] == 3
    assert result.candidates == [] and not result.ok
    _assert_stop(
        result, stage="order-baseline measurement pass", elapsed=5.0, limit=1.0,
    )
    assert result.failures and result.failures[0].category == "layout-unsat"




def test_two_dimensional_rescue_passes_verified_ranking_through_stop(circuit, presentation, profiles):
    held = []
    clock = [0.0]
    old_try = dc._try_variants

    def dispatch(ctx, variants, result, *args, **kwargs):
        if not ctx.two_dimensional_seats:
            return None
        old_try(ctx, variants, result, *args, **kwargs)
        assert result.ranked and all(item.plan.evidence.checked for item in result.ranked)
        held[:] = [
            item.plan.geometry_sha256()
            for item in sorted(result.ranked, key=lambda item: item.key)
        ]
        clock[0] = 2.0
        dc._time_budget_gate(ctx, "rescue probe", len(variants), len(variants) + 1)

    with patch.object(dc.time, "monotonic", lambda: clock[0]), \
            patch.object(dc, "_try_variants", dispatch):
        result = _compile(circuit, presentation, profiles, time_budget_s=1.0)
    assert held, "the fixture must reach the real rescue build and gate"
    assert result.ok, result.failures
    assert _digests(result) == held
    assert result.failures == []
    _assert_stop(
        result, stage="rescue probe", elapsed=2.0, limit=1.0,
        done=result.stop["planned"] - 1,
    )








def test_optional_ground_shunt_interruption_preserves_verified_candidate(circuit, presentation, profiles):
    baseline = _compile(circuit, presentation, profiles)
    assert baseline.ok
    clock = [0.0]
    old_repair = dc._ground_shunt_repair
    calls = []

    def interrupt_at_repair(ctx, variant, built):
        calls.append(built.plan.geometry_sha256())
        clock[0] = 2.0
        return old_repair(ctx, variant, built)

    with patch.object(dc.time, "monotonic", lambda: clock[0]), \
            patch.object(dc, "_ground_shunt_repair", interrupt_at_repair):
        result = _compile(circuit, presentation, profiles, time_budget_s=1.0)
    assert calls, "the verified candidate must reach the optional repair gate"
    assert calls[0] == _digests(baseline)[0]
    assert result.ok, result.failures
    assert _digests(result) == _digests(baseline)[:1]
    assert result.failures == []
    _assert_stop(result, stage="ground shunt repair", elapsed=2.0, limit=1.0)


def test_ground_shunt_repair_inner_gate_preserves_verified_candidate(circuit, presentation, profiles):
    baseline = _compile(circuit, presentation, profiles)
    assert baseline.ok
    clock = [0.0]
    old_repair = dc._ground_shunt_repair
    calls = []

    def interrupt_inside_repair(ctx, variant, built):
        calls.append(built.plan.geometry_sha256())
        assert not built.checked.hard_violations
        clock[0] = 2.0
        dc._time_budget_gate(ctx, "inner route", 15, 16)
        return old_repair(ctx, variant, built)

    with patch.object(dc.time, "monotonic", lambda: clock[0]), \
            patch.object(dc, "_ground_shunt_repair", interrupt_inside_repair):
        result = _compile(circuit, presentation, profiles, time_budget_s=1.0)
    assert calls, "the verified candidate must reach the optional repair"
    assert calls[0] == _digests(baseline)[0]
    assert result.ok, result.failures
    assert _digests(result) == _digests(baseline)[:1]
    assert result.candidates[0].evidence.checked
    assert result.failures == []
    _assert_stop(result, stage="inner route", elapsed=2.0, limit=1.0, done=15)


def test_island_first_build_is_gated_before_layout(circuit, profiles):
    source = CircuitSpec.load(ISLAND_FIXTURES / "circuit.json")
    presentation = PresentationSpec.load(ISLAND_FIXTURES / "presentation.json")
    book = drawapply.load_library(ISLAND_FIXTURES / "profiles.json")
    baseline = _compile(source, presentation, book, box=ISLAND_BOX)
    assert baseline.ok and _digests(baseline)
    clock = _clock(0.0, 0.0)
    with patch.object(dc.time, "monotonic", clock):
        result = _compile(source, presentation, book, box=ISLAND_BOX, time_budget_s=0.0)
    assert clock.calls["n"] == 2
    assert not result.ok and result.candidates == [] and result.rejected == []
    assert result.failures and result.failures[0].category == "layout-unsat"
    _assert_stop(result, stage="island page build", elapsed=0.0, limit=0.0)


