"""694 (637A-02): one optional wall-clock bound for a whole module compile.

Before this batch the module compiler was bounded only by how many variants the
ladder happens to hold: a slow input could spend the full price of *every* rung,
and the page compiler had no ceiling to hand down. ``CompileBudget.time_budget_s``
is that ceiling — ``None`` (the default) reads no clock at all and leaves every
answer byte-identical, a number is the **total** seconds one ``compile()`` call
may spend (not one variant's: a per-variant ceiling would be silently widened by
adding ladder rungs), and a spent budget is a **named** ``layout-unsat`` refusal
— how far the search got, how many seconds it took, what the budget was — with the
same sentence in ``notes`` so a caller that reads only the notes still sees it.

The stop is checked **before** each variant is built, in two places that are two
stages of the same search: the ordinary candidate ladder
(:func:`_try_variants`) and the order-baseline measurement pass
(:func:`_order_baseline`), which runs *inside* the first variant's build. Both
sit before the thing they would build, so a spent budget can only cost variants
that were never tried — never a half-built plan.

Determinism discipline: the timeout tests use a **zero-second** budget, which
fires before the first variant on every machine, and the readable-seconds
assertions replace ``time.monotonic`` through ``monkeypatch`` (no ``sleep``, no
measured duration in an assertion).
"""

from __future__ import annotations

import inspect
import math
import re
from pathlib import Path

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolProfile
from boardwise.engines import drawapply, drawcompiler

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "drawapply"
CIRCUIT = FIXTURES / "divider.circuit.json"
PRESENTATION = FIXTURES / "divider.presentation.json"
LIBRARY = FIXTURES / "library.json"
PAGE_BOX = (0.0, -1000.0, 1200.0, 0.0)

#: The zero-budget stop, with the seconds left as "two decimals, whatever the
#: machine measured" — the exact reading is pinned by the mocked-clock test.
STOP_AT_ZERO = re.compile(
    r"stopped with 0 of \d+ variant\(s\) done: \d+\.\d{2} s elapsed against "
    r"time_budget_s=0s"
)


@pytest.fixture(scope="module")
def circuit() -> CircuitSpec:
    return CircuitSpec.load(CIRCUIT)


@pytest.fixture(scope="module")
def presentation() -> PresentationSpec:
    return PresentationSpec.load(PRESENTATION)


@pytest.fixture(scope="module")
def profiles() -> dict[str, SymbolProfile]:
    return drawapply.load_library(LIBRARY)


def _compile(circuit, presentation, profiles, **budget_kwargs):
    budget = drawcompiler.CompileBudget(page_box=PAGE_BOX, **budget_kwargs)
    return drawcompiler.compile(circuit, presentation, profiles, budget)


def _digests(result) -> list[str]:
    """Every candidate's own geometry digest, in ranking order."""
    return [plan.geometry_sha256() for plan in result.candidates]


def _clock(*readings: float):
    """A ``time.monotonic`` stand-in: these readings in order, then the last one.

    The start of the compile takes the first reading and every checkpoint after
    it takes the next, so ``(0.0, 5.0)`` measures a five-second run without
    sleeping. Repeating the last value keeps a stray extra read harmless, and
    ``read.calls["n"]`` is how many readings were taken — which is how the test
    below positions a stop without hard-coding the ladder's length.
    """

    calls = {"n": 0}

    def read() -> float:
        index = calls["n"]
        calls["n"] += 1
        return readings[min(index, len(readings) - 1)]

    read.calls = calls
    return read


# --------------------------------------------------------------------------- #
# The field: optional, and None is the shipped default
# --------------------------------------------------------------------------- #


def test_the_bound_is_optional_and_defaults_to_none() -> None:
    field = drawcompiler.CompileBudget.__dataclass_fields__["time_budget_s"]
    assert field.default is None
    assert drawcompiler.CompileBudget().time_budget_s is None
    assert "time_budget_s" in inspect.signature(
        drawcompiler.CompileBudget
    ).parameters


def test_a_budget_that_is_not_a_duration_is_refused(
    circuit, presentation, profiles
) -> None:
    for bad in (-1.0, -1, math.nan, math.inf, -math.inf, True, "1", object()):
        with pytest.raises(drawcompiler.CompileError):
            _compile(circuit, presentation, profiles, time_budget_s=bad)


# --------------------------------------------------------------------------- #
# 1. a zero-second budget stops before the first variant
# --------------------------------------------------------------------------- #


def test_a_zero_budget_stops_before_the_first_variant(
    circuit, presentation, profiles
) -> None:
    """Machine-independent: zero seconds is spent before variant one is built."""
    result = _compile(circuit, presentation, profiles, time_budget_s=0.0)
    assert result.candidates == []
    assert not result.ok
    assert result.rejected == [], "no variant was built, so none can be refused"
    assert result.failures, "a spent budget is a named refusal, never an empty table"
    failure = result.failures[0]
    assert failure.category == "layout-unsat"
    assert STOP_AT_ZERO.search(failure.detail), failure.detail
    # The stop is the **ladder's own** checkpoint, before any variant is built —
    # not the baseline pass that runs inside the first build. Naming the stage is
    # what tells "stopped before variant one" apart from "stopped in the middle
    # of variant one".
    assert "the variant build ladder stopped" in failure.detail, failure.detail
    # The two ways out are both stated: a bigger budget, or a simpler input.
    assert "time_budget_s" in failure.action
    assert "None" in failure.action
    assert "page box" in failure.action


def test_the_detail_and_the_note_carry_the_same_reading(
    circuit, presentation, profiles, monkeypatch
) -> None:
    """Pins the exact formatting: ``0.00 s`` and ``time_budget_s=0s``, no sleep."""
    monkeypatch.setattr(drawcompiler.time, "monotonic", _clock(0.0, 0.0))
    result = _compile(circuit, presentation, profiles, time_budget_s=0.0)
    failure = result.failures[0]
    assert "0.00 s" in failure.detail, failure.detail
    assert "time_budget_s=0s" in failure.detail, failure.detail
    note = result.notes[-1]
    assert "0 of " in note and "0.00 s" in note and "time_budget_s=0s" in note
    assert note.endswith("; the remaining variant(s) were not tried"), note
    sentence = note.rsplit("; the remaining variant(s) were not tried", 1)[0]
    assert failure.detail.startswith(sentence), (
        "the note and the failure must be one statement, not two paraphrases"
    )


# --------------------------------------------------------------------------- #
# 2-3. no budget, and a budget that cannot bite, change nothing
# --------------------------------------------------------------------------- #


def test_an_explicit_none_is_the_unbudgeted_run(circuit, presentation, profiles) -> None:
    default = _compile(circuit, presentation, profiles)
    explicit = _compile(circuit, presentation, profiles, time_budget_s=None)
    assert default.candidates, "the fixture must compile, or this proves nothing"
    assert _digests(explicit) == _digests(default)
    assert explicit.notes == default.notes
    assert len(explicit.candidates) == len(default.candidates)


def test_a_generous_budget_changes_nothing(circuit, presentation, profiles) -> None:
    default = _compile(circuit, presentation, profiles)
    generous = _compile(circuit, presentation, profiles, time_budget_s=600.0)
    assert default.candidates
    assert len(generous.candidates) == len(default.candidates)
    assert _digests(generous) == _digests(default)


def test_the_default_path_never_reads_the_clock(
    circuit, presentation, profiles, monkeypatch
) -> None:
    """``None`` means no clock at all, not a very large budget."""

    def _boom() -> float:
        raise AssertionError("the unbudgeted path must not read the clock")

    monkeypatch.setattr(drawcompiler.time, "monotonic", _boom)
    result = _compile(circuit, presentation, profiles)
    assert result.ok, result.failures
    assert result.candidates


# --------------------------------------------------------------------------- #
# 4. the seconds in the answer are the clock's, not a stopwatch
# --------------------------------------------------------------------------- #


def test_the_stop_reports_the_clock_reading(
    circuit, presentation, profiles, monkeypatch
) -> None:
    """Readings ``0`` then ``5``: the detail must say five seconds, two decimals."""
    monkeypatch.setattr(drawcompiler.time, "monotonic", _clock(0.0, 5.0))
    result = _compile(circuit, presentation, profiles, time_budget_s=0.0)
    assert result.candidates == []
    detail = result.failures[0].detail
    assert "5.00 s elapsed" in detail, detail
    assert "time_budget_s=0s" in detail, detail
    assert "0 of " in detail, detail


# --------------------------------------------------------------------------- #
# The second checkpoint: the order-baseline pass, inside the first build
# --------------------------------------------------------------------------- #


def test_the_baseline_checkpoint_names_its_own_stage(
    circuit, presentation, profiles, monkeypatch
) -> None:
    """A one-second budget that is spent by the pass inside the first build.

    The three readings are the compile's start, the candidate ladder's first
    checkpoint (still inside the budget) and the baseline pass's own checkpoint
    (over it). If that second checkpoint did not exist, the ladder's *next*
    checkpoint would answer instead and name ``variant build ladder`` — that is
    what this test forbids.
    """
    monkeypatch.setattr(drawcompiler.time, "monotonic", _clock(0.0, 0.0, 5.0))
    result = _compile(circuit, presentation, profiles, time_budget_s=1.0)
    assert result.candidates == []
    detail = result.failures[0].detail
    assert "order-baseline measurement pass" in detail, detail
    assert "with 0 of " in detail, detail
    assert "5.00 s elapsed" in detail, detail
    assert "time_budget_s=1s" in detail, detail
    assert "variant build ladder" not in detail, detail


def test_a_stop_after_a_candidate_keeps_the_candidate(
    circuit, presentation, profiles, monkeypatch
) -> None:
    """The budget may cost untried variants; it never throws away a drawing.

    Where the checkpoints fall is the compiler's business, so the stop is placed
    by measurement: one run with a clock that never reaches the budget counts the
    readings, and the second run spends the budget on the **last** of them — by
    which point earlier variants have been ranked. A run that answered "no
    candidate" here would have thrown away a legal drawing to report a timeout.
    """
    learn = _clock(0.0)
    monkeypatch.setattr(drawcompiler.time, "monotonic", learn)
    full = _compile(circuit, presentation, profiles, time_budget_s=1.0)
    assert full.candidates, full.failures
    total = learn.calls["n"]
    assert total >= 3, "start plus at least one checkpoint per variant"

    monkeypatch.setattr(
        drawcompiler.time, "monotonic", _clock(*([0.0] * (total - 1) + [5.0]))
    )
    stopped = _compile(circuit, presentation, profiles, time_budget_s=1.0)
    assert stopped.candidates, "the drawing found before the stop must survive"
    assert _digests(stopped) == _digests(full)[: len(stopped.candidates)], (
        "a stop after a candidate must keep the drawings that were found, "
        "whole and in the same order, never a truncated or invented one"
    )
    assert not stopped.failures
    assert any(
        "remaining variant(s) were not tried" in note for note in stopped.notes
    ), stopped.notes
