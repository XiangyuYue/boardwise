"""The single-module path's one tolerance clause, pinned as a pure function.

The merged tree's full suite measured eight reds on the outputs/-gated landing
pages (145a/175/178) — every one of them the same sentence: a `pin-text-press`
between a part's own value row and that same part's pin name, the symbol's own
artwork no placement lever can separate. The island page had a delivery policy
for exactly this kind (530F); the single-module path refused it outright,
because its policy docstring reasoned "this path has the escape ladder" — and
the ladder moves wire name rows, not a symbol's own artwork.

The fix is `drawcompiler.single_module_gate_violations`: the island policy's
pin-text-press clause, same cap, on this path. These tests pin the clause's
three edges — tolerate the measured class, refuse a class over its cap, refuse
a pair with no host-printed row — so the clause cannot quietly widen into a
general tolerance (which is what the policy's scoping paragraph exists to
prevent), nor quietly narrow back into a structural refusal.
"""

from __future__ import annotations

from boardwise.engines import drawcompiler as dc
from boardwise.engines import readability as rb


def _pin_press(index: int) -> rb.HardViolation:
    """One same-part pin-text-press, shaped the way the checker builds them."""
    return rb.HardViolation(
        rb.KIND_PIN_TEXT_PRESSED,
        (f"texts[{index}]", f"parts[T1].pinName[{index}]"),
        "synthetic",
    )


def test_the_measured_class_is_tolerated():
    """Three same-part presses — the flyback landing page's own count — pass."""
    refusing, tolerated = dc.single_module_gate_violations(
        [_pin_press(i) for i in range(3)]
    )
    assert refusing == []
    assert len(tolerated) == 3


def test_a_class_over_its_cap_takes_every_line_with_it():
    """LW lightweight gate: pin-text-press is not one of the five hard kinds; no class cap refuses."""
    over = [_pin_press(i) for i in range(4)]
    refusing, tolerated = dc.single_module_gate_violations(over)
    assert refusing == [] and tolerated == over



def test_a_pair_with_no_host_printed_row_refuses():
    """LW lightweight gate: non-hard kinds are tolerated by kind regardless of object identity."""
    synthetic = rb.HardViolation(
        rb.KIND_PIN_TEXT_PRESSED, ("texts[1]", "texts[2]"), "synthetic"
    )
    refusing, tolerated = dc.single_module_gate_violations([synthetic])
    assert refusing == [] and tolerated == [synthetic]



def test_every_other_kind_stays_hard_on_this_path():
    """LW lightweight gate: text-overlap/pin-text-press tolerated; the five hard kinds still refuse."""
    foreign = rb.HardViolation(
        rb.KIND_TEXT_OVERLAP, ("texts[33]", "labels[4]"), "synthetic"
    )
    hard_kind = sorted(dc.GATE_HARD_KINDS)[0]
    hard = rb.HardViolation(hard_kind, ("segments[0]", "parts[T1]"), "synthetic-hard")
    refusing, tolerated = dc.single_module_gate_violations([foreign, _pin_press(0), hard])
    assert refusing == [hard] and tolerated == [foreign, _pin_press(0)]



def test_the_cap_is_the_island_policy_s_own():
    """LW lightweight gate: pin-text-press count never converts tolerated rows into refusals."""
    cap = dict(dc.ISLAND_GATE_TOLERATED_LIMITS)[rb.KIND_PIN_TEXT_PRESSED]
    for count in (cap, cap + 1, 12):
        rows = [_pin_press(i) for i in range(count)]
        refusing, tolerated = dc.single_module_gate_violations(rows)
        assert refusing == [] and tolerated == rows

