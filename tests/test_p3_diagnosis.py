"""P3-T1b: diagnosis reports evidence, not names, wording or list shape."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.engines import drawapply, drawcompiler as dc
from boardwise.engines.grammar.base import GrammarFailure
from boardwise.engines.readability import HardViolation, KIND_TEXT_OVERLAP

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "drawapply"
BOX = (0, -1000, 1200, 0)
TINY = (0, -50, 40, 0)
NAMES = ("budget-truncated", "accepted", "unmeasured", "grammar-inapplicable",
         "invalid-spec", "facts-missing", "layout-refused", "arrangement-overflow", "hard-conflict")


@pytest.fixture(scope="module")
def compiled():
    circuit = CircuitSpec.load(FIXTURES / "divider.circuit.json")
    presentation = PresentationSpec.load(FIXTURES / "divider.presentation.json")
    profiles = drawapply.load_library(FIXTURES / "library.json")
    baseline = dc.compile(circuit, presentation, profiles,
                          dc.CompileBudget(page_box=BOX))
    assert baseline.ok, baseline.failures
    seen, original = [], dc._variants

    def capture(ctx):
        seen.append(ctx)
        return original(ctx)

    with patch.object(dc, "_variants", capture):
        tiny = dc.compile(circuit, presentation, profiles,
                          dc.CompileBudget(page_box=TINY))
    assert not tiny.ok and tiny.rejected and seen
    return SimpleNamespace(circuit=circuit, presentation=presentation, profiles=profiles,
                           baseline=baseline, tiny=tiny, ctx=seen[0])


def _lines(result):
    lines = result.diagnosis()
    assert isinstance(lines, list) and lines
    assert all(isinstance(s, str) and s for s in lines)
    assert len(lines) == len(set(lines)) and result.diagnosis() == lines
    assert all(any(s == n or s.startswith(n) for n in NAMES) for s in lines)
    return lines


def _has(lines, name):
    return any(s == name or s.startswith(name) for s in lines)


def _arrangement_text(result):
    lines = _lines(result)
    assert _has(lines, "arrangement-overflow")
    text = "\n".join(lines)
    assert "current arrangement" in text
    assert "not a proof of the smallest legal layout" in text
    assert "the smallest legal layout of this circuit is at least" not in text
    assert "globally minimal" not in text.lower()
    return text


def test_real_binding_keeps_old_categories_without_false_facts_or_grammar(compiled):
    c, p, book = compiled.circuit, compiled.presentation, compiled.profiles
    unbound = dc.compile(c, replace(p, grammar_ref="ldo"), book,
                         dc.CompileBudget(page_box=BOX))
    missing = dc.compile(c, p, {}, dc.CompileBudget(page_box=BOX))
    assert not unbound.ok and not missing.ok
    assert unbound.categories() == missing.categories() == ["facts-missing"]
    assert unbound.failures[0].detail != missing.failures[0].detail
    assert unbound.summarize_failure_rounds() == [{"round": "first", "category": "facts-missing",
                                                    "detail": unbound.failures[0].detail}]
    a, b = _lines(unbound), _lines(missing)
    assert _has(a, "grammar-inapplicable") and not _has(a, "facts-missing")
    assert _has(b, "facts-missing") and not _has(b, "grammar-inapplicable")


def test_real_tiny_box_region_reports_only_current_arrangement(compiled):
    result, failure = compiled.tiny, compiled.tiny.failures[0]
    assert result.categories() == ["layout-unsat"]
    assert failure.category == "layout-unsat" and failure.subject == "region"
    assert "stated region is 40 x 50" in failure.detail
    margin = re.search(r"\d+(?:\.\d+)?-unit margin", failure.detail)
    assert margin, failure.detail
    assert "enlarge the region" in failure.action
    measured = re.search(r"\d+(?:\.\d+)? x \d+(?:\.\d+)? canvas units",
                         failure.detail)
    assert measured, failure.detail
    text = _arrangement_text(result)
    assert measured.group(0) in text and "stated region is 40 x 50" in text
    assert margin.group(0) in text and "enlarge the region" in text


def test_overflow_postcheck_and_both_wrappers_keep_arrangement_origin(compiled):
    raw = dc._overflow(compiled.ctx, compiled.baseline.candidates[0])
    assert raw is not None and raw.category == "layout-unsat"
    assert raw.subject == "region"
    _arrangement_text(dc.CompileResult(failures=[raw]))
    fallback = dc.LabelFallback(net="TAP", members=("R1.2", "R2.1"), promised="wire",
                                role="probe", stage="trunk", reason="probe", gave_up="wire", note="probe")
    wrapped = dc._refusal_after_downgrade(raw, [fallback])
    assert wrapped is not None and raw.detail in wrapped.detail
    assert "TAP" in wrapped.detail
    _arrangement_text(dc.CompileResult(failures=[wrapped]))
    rejected = dc.RejectedCandidate(
        variant="spacing=1 pose-variant=0", reason=raw.detail,
        violations=["[text-overlap] R1 + R2: probe"], failure=raw,
    )
    summary = dc._no_candidate_failures(
        dc.CompileResult(rejected=[rejected]), None,
    )
    assert len(summary) == 1 and raw.detail in summary[0].detail
    assert "variant(s) were built and refused" in summary[0].detail
    _arrangement_text(dc.CompileResult(failures=summary))


def test_real_gate_and_region_survive_together_but_lookalikes_do_not(compiled):
    violation = HardViolation(kind=KIND_TEXT_OVERLAP, objects=("R1", "R2"), evidence="touching")
    gate = dc._gate_failure(None, SimpleNamespace(label="probe"), [violation])
    assert gate.category == "layout-unsat" and gate.subject == "gate"
    gate_rejected = dc.RejectedCandidate(
        variant="gate probe", reason=gate.detail,
        violations=[violation.render()], failure=gate,
    )
    region = compiled.tiny.rejected[0]
    assert region.failure is not None and region.failure.subject == "region"
    mixed = dc.CompileResult(rejected=[gate_rejected, region], failures=[])
    lines = _lines(mixed)
    assert _has(lines, "hard-conflict") and _has(lines, "arrangement-overflow")
    reg = region.failure
    fake_gate = GrammarFailure(category=gate.category, detail=gate.detail,
                               action=gate.action, subject=gate.subject)
    fake_region = GrammarFailure(category=reg.category, detail=reg.detail,
                                 action=reg.action, subject=reg.subject)
    fake = dc.CompileResult(rejected=[
        dc.RejectedCandidate(
            variant="gate lookalike", reason=fake_gate.detail,
            violations=list(gate_rejected.violations), failure=fake_gate,
        ),
        dc.RejectedCandidate(
            variant="region lookalike", reason=fake_region.detail,
            violations=list(region.violations), failure=fake_region,
        ),
    ], failures=[])
    fake_lines = _lines(fake)
    assert _has(fake_lines, "layout-refused")
    assert not _has(fake_lines, "hard-conflict")
    assert not _has(fake_lines, "arrangement-overflow")


def test_truncation_priority_and_success_do_not_invent_geometry(compiled):
    base = compiled.baseline
    assert _has(_lines(base), "accepted")
    zero = dc.compile(
        compiled.circuit, compiled.presentation, compiled.profiles,
        dc.CompileBudget(page_box=BOX, time_budget_s=0.0),
    )
    assert zero.truncated and not zero.ok and not zero.candidates
    zero_lines = _lines(zero)
    assert len(zero_lines) == 1 and zero_lines[0].startswith("budget-truncated")
    assert not any(_has(zero_lines, name) for name in (
        "layout-refused", "arrangement-overflow", "hard-conflict", "accepted",
    ))
    zero_text = zero_lines[0].lower()
    assert re.search(r"\b0\b[^.\n]{0,60}candidate|candidate[^.\n]{0,60}\b0\b|"
                     r"\bno\b[^.\n]{0,30}verified candidate", zero_text), zero_lines
    stopped = replace(base, truncated=True, stop={
        "stage": "verified candidate probe", "elapsed": 1.25, "limit": 1.0,
        "done": 3, "planned": 5,
    })
    assert stopped.ok and len(stopped.candidates) == 3
    lines = _lines(stopped)
    assert len(lines) == 2
    assert lines[0].startswith("budget-truncated")
    assert lines[1].startswith("accepted")
    assert not any(_has(lines, name) for name in (
        "layout-refused", "arrangement-overflow", "hard-conflict",
    ))
    assert re.search(r"\b3\b[^.\n]{0,60}candidate|"
                     r"candidate[^.\n]{0,60}\b3\b", lines[0].lower()), lines


def test_unmeasured_and_structured_invalid_categories():
    assert dc.CompileResult().diagnosis() == ["unmeasured"]
    for category in ("circuit-invalid", "presentation-poor"):
        result = dc.CompileResult(failures=[
            GrammarFailure(category=category, detail="probe invalid input"),
        ])
        assert result.categories() == [category]
        lines = _lines(result)
        assert _has(lines, "invalid-spec")
        assert not _has(lines, "layout-refused")
