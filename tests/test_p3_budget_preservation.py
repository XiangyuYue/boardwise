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


def test_already_truncated_compile_does_not_derive(circuit, presentation, profiles):
    clock = [0.0]
    auto_calls = []
    old_try = dc._try_variants

    def stop_after_candidates(ctx, variants, result, *args, **kwargs):
        seed = old_try(ctx, variants, result, *args, **kwargs)
        assert result.ranked and all(item.plan.evidence.checked for item in result.ranked)
        clock[0] = 2.0
        dc._time_budget_gate(ctx, "verified candidate probe", 1, 2)
        return seed

    def targets(*args, **kwargs):
        auto_calls.append(True)
        return []

    with patch.object(dc.time, "monotonic", lambda: clock[0]), \
            patch.object(dc, "_try_variants", stop_after_candidates), \
            patch.object(dc, "_auto_local_label_targets", targets):
        result = _compile(circuit, presentation, profiles, time_budget_s=1.0)
    assert result.ok and _digests(result)
    assert auto_calls == [], "a candidate compile already cut short must not start derivation"
    _assert_stop(result, stage="verified candidate probe", elapsed=2.0, limit=1.0, done=1)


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


def test_auto_retry_shares_one_clock_and_stops_expired_derivation(circuit, presentation, profiles):
    baseline = _compile(circuit, presentation, profiles)
    assert baseline.ok
    original_digest = presentation.sha256()
    clock = [0.0]
    starts = []
    binds_after_expiry = []
    old_start = dc._start_time_budget
    old_bind = dc.bind_grammar
    target = dict(net="TAP", members=("R1.2", "R2.1"), bends=3, points=())

    def trace_start(budget):
        starts.append(clock[0])
        return old_start(budget)

    def targets(result, *args):
        assert result.ok and result.candidates[0].evidence.checked
        clock[0] = 2.0
        return [target]

    def observe_bind(*args, **kwargs):
        if clock[0] >= 1.0:
            binds_after_expiry.append(clock[0])
        return old_bind(*args, **kwargs)

    with patch.object(dc.time, "monotonic", lambda: clock[0]), \
            patch.object(dc, "_start_time_budget", trace_start), \
            patch.object(dc, "_auto_local_label_targets", targets), \
            patch.object(dc, "bind_grammar", observe_bind):
        result = _compile(circuit, presentation, profiles, time_budget_s=1.0)
    assert starts == [0.0], "the derivable retry must not restart the compile clock"
    assert binds_after_expiry == [], "an expired auto-derivation must stop before binding"
    assert result.ok
    assert _digests(result) == _digests(baseline)
    assert result.candidates[0].source.presentation_sha256 == original_digest
    assert presentation.sha256() == original_digest
    assert result.label_fallbacks == []
    _assert_stop(result, stage="auto local-label derivation", elapsed=2.0, limit=1.0)
    note = result.notes[-1]
    assert "kept the original continuous-wire candidate" in note
    assert "time_budget_s" in note


def test_second_compile_pass_reuses_original_clock_start(circuit, presentation, profiles):
    baseline = _compile(circuit, presentation, profiles)
    clock = [0.0]
    starts = []
    old_start = dc._start_time_budget
    target = dict(net="TAP", members=("R1.2", "R2.1"), bends=3, points=())

    def trace_start(budget):
        starts.append(clock[0])
        return old_start(budget)

    def targets(result, *args):
        clock[0] = 0.5
        return [target]

    with patch.object(dc.time, "monotonic", lambda: clock[0]), \
            patch.object(dc, "_start_time_budget", trace_start), \
            patch.object(dc, "_auto_local_label_targets", targets):
        result = _compile(circuit, presentation, profiles, time_budget_s=1.0)
    assert starts == [0.0], "a second _compile_once must reuse the first start"
    assert result.ok
    assert _digests(result) == _digests(baseline)
    assert result.truncated is False and result.stop is None


def test_derived_pass_truncated_with_no_candidate_keeps_original(circuit, presentation, profiles):
    baseline = _compile(circuit, presentation, profiles)
    original_digest = presentation.sha256()
    target = dict(net="TAP", members=("R1.2", "R2.1"), bends=3, points=())
    old_once = dc._compile_once
    calls = []

    def second_pass(circuit_spec, presentation_spec, book, budget, **kwargs):
        calls.append(presentation_spec.sha256())
        if len(calls) == 1:
            return old_once(circuit_spec, presentation_spec, book, budget, **kwargs)
        retry = dc.CompileResult()
        retry.truncated = True
        retry.stop = {
            "stage": "derived variant ladder", "elapsed": 1.25,
            "limit": 1.0, "done": 0, "planned": 2,
        }
        return retry

    with patch.object(dc, "_compile_once", second_pass), \
            patch.object(dc, "_auto_local_label_targets", lambda *args: [target]):
        result = _compile(circuit, presentation, profiles, time_budget_s=1.0)
    assert len(calls) == 2 and calls[0] == original_digest and calls[1] != original_digest
    assert result.ok
    assert _digests(result) == _digests(baseline)
    assert result.candidates[0].source.presentation_sha256 == original_digest
    assert presentation.sha256() == original_digest
    assert result.label_fallbacks == []
    _assert_stop(result, stage="derived variant ladder", elapsed=1.25, limit=1.0)
    note = result.notes[-1]
    assert "cut short" in note and "time_budget_s" in note
    assert "kept the original continuous-wire candidate" in note
    assert "found no legal candidate" not in note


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


def test_legal_derivation_restores_original_digest_and_records_fallback(circuit, presentation, profiles):
    baseline = _compile(circuit, presentation, profiles)
    original_digest = presentation.sha256()
    target = dict(net="TAP", members=("R1.2", "R2.1"), bends=3, points=())
    old_once = dc._compile_once
    calls = []
    derived_digest = []

    def legal_retry(circuit_spec, presentation_spec, book, budget, **kwargs):
        calls.append(presentation_spec.sha256())
        if len(calls) == 1:
            return old_once(circuit_spec, presentation_spec, book, budget, **kwargs)
        derived_digest.append(presentation_spec.sha256())
        retry = old_once(circuit, presentation, book, budget, **kwargs)
        assert retry.ok and retry.ranked
        for plan in retry.candidates:
            plan.source = replace(plan.source, presentation_sha256=derived_digest[0])
        for candidate in retry.ranked:
            candidate.plan.source = replace(
                candidate.plan.source, presentation_sha256=derived_digest[0],
            )
        return retry

    with patch.object(dc, "_compile_once", legal_retry), \
            patch.object(dc, "_auto_local_label_targets", lambda *args: [target]):
        result = _compile(circuit, presentation, profiles)
    assert len(calls) == 2 and calls[0] == original_digest
    assert derived_digest and derived_digest[0] != original_digest
    assert result.ok and not result.truncated and result.stop is None
    assert _digests(result) == _digests(baseline)
    assert presentation.sha256() == original_digest
    assert not presentation.local_label_obligations
    assert result.candidates[0].source.presentation_sha256 == original_digest
    [fallback] = result.label_fallbacks
    assert fallback.net == "TAP"
    assert fallback.promised == "wire"
    assert fallback.stage == dc.AUTO_LOCAL_LABEL_STAGE
    assert "needs 3 bends" in fallback.reason
    assert original_digest in fallback.note
    assert any(
        note.startswith(dc.AUTO_LOCAL_LABEL_NOTE_PREFIX) and "TAP" in note
        for note in result.candidates[0].notes
    )
