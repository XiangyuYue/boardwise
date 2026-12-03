"""700S2A: the explicit 180-degree collinear-overlap after-gate.

The older readability rules judge a wire through a *symbol*, a wire along a
*pin*, a bare *end*, and a *T* into another wire.  None of them judges the one
geometry 岳 ruled unacceptable: two conductors printed along the same line for a
positive length.  A 90-degree crossing with no junction is acceptable and must
stay acceptable.

This batch ships the checker only — ``collinear_wire_overlaps`` — and does not
wire it into ``check()``.  The negative-control test below is the proof: the old
check on a plan that *has* such an overlap reports no ``collinear-wire-overlap``,
while the direct call reports it.  Integrating it belongs to 700S2B.
"""

from __future__ import annotations

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.layoutplan import LayoutPlan, LayoutSegment
from boardwise.core.presentationspec import PresentationSpec
from boardwise.engines.readability import (
    HARD_KINDS,
    KIND_COLLINEAR_WIRE_OVERLAP,
    KIND_UNDECLARED_JUNCTION,
    KIND_WIRE_THROUGH_BODY,
    check,
    collinear_wire_overlaps,
)


def _plan(*segments: tuple[str, list[tuple[float, float]]]) -> LayoutPlan:
    return LayoutPlan(segments=[
        LayoutSegment(net=net, points=list(points)) for net, points in segments
    ])


def _objects(violations) -> list[tuple[str, ...]]:
    return [item.objects for item in violations]


# ------------------------------------------------ the contract and its shape


def test_the_new_kind_is_exported_and_sits_after_undeclared_junction():
    """One new kind, one fixed slot: both rules judge how wires meet."""
    assert KIND_COLLINEAR_WIRE_OVERLAP == "collinear-wire-overlap"
    assert (
        HARD_KINDS.index(KIND_COLLINEAR_WIRE_OVERLAP)
        == HARD_KINDS.index(KIND_UNDECLARED_JUNCTION) + 1
    )
    assert (
        HARD_KINDS.index(KIND_COLLINEAR_WIRE_OVERLAP)
        < HARD_KINDS.index(KIND_WIRE_THROUGH_BODY)
    )


# ------------------------------------------------------------ the positives


def test_two_nets_on_one_horizontal_run_report_the_shared_length():
    """Different nets, same line: the reader cannot tell which wire is which."""
    found = collinear_wire_overlaps(_plan(
        ("VIN", [(0.0, 0.0), (100.0, 0.0)]),
        ("GND", [(40.0, 0.0), (60.0, 0.0)]),
    ))
    assert [item.kind for item in found] == [KIND_COLLINEAR_WIRE_OVERLAP]
    assert found[0].objects == (
        "segments[0].edges[0]", "segments[1].edges[0]",
    )
    assert "VIN" in found[0].evidence and "GND" in found[0].evidence
    assert "20 units" in found[0].evidence


def test_the_same_net_overlapping_itself_vertically_is_reported():
    """Same net is still a defect: two wires on one line hide each other."""
    found = collinear_wire_overlaps(_plan(
        ("MID", [(0.0, 0.0), (0.0, 100.0)]),
        ("MID", [(0.0, 40.0), (0.0, 70.0)]),
    ))
    assert _objects(found) == [
        ("segments[0].edges[0]", "segments[1].edges[0]"),
    ]
    assert "30 units" in found[0].evidence


def test_a_reversed_overlap_is_the_same_sentence():
    found = collinear_wire_overlaps(_plan(
        ("A", [(0.0, 0.0), (100.0, 0.0)]),
        ("B", [(80.0, 0.0), (20.0, 0.0)]),
    ))
    assert _objects(found) == [
        ("segments[0].edges[0]", "segments[1].edges[0]"),
    ]
    assert "60 units" in found[0].evidence


def test_a_complete_duplicate_is_reported_once():
    found = collinear_wire_overlaps(_plan(
        ("A", [(0.0, 0.0), (100.0, 0.0)]),
        ("A", [(0.0, 0.0), (100.0, 0.0)]),
    ))
    assert _objects(found) == [
        ("segments[0].edges[0]", "segments[1].edges[0]"),
    ]
    assert "100 units" in found[0].evidence


def test_one_folded_polyline_overlapping_itself_is_reported():
    """The same segment doubles back over 60 units of its own first run."""
    found = collinear_wire_overlaps(_plan(
        ("A", [(0.0, 0.0), (100.0, 0.0), (40.0, 0.0)]),
    ))
    assert _objects(found) == [
        ("segments[0].edges[0]", "segments[0].edges[1]"),
    ]
    assert "60 units" in found[0].evidence


# ------------------------------------------------------------ the negatives


@pytest.mark.parametrize("segments", [
    # two wires meeting at exactly one endpoint — the normal end-to-end join
    (("A", [(0.0, 0.0), (100.0, 0.0)]), ("B", [(100.0, 0.0), (200.0, 0.0)])),
    # a shared endpoint with a corner
    (("A", [(0.0, 0.0), (100.0, 0.0)]), ("B", [(100.0, 0.0), (100.0, 50.0)])),
    # parallel, not collinear
    (("A", [(0.0, 0.0), (100.0, 0.0)]), ("B", [(0.0, 10.0), (100.0, 10.0)])),
    # collinear but disjoint
    (("A", [(0.0, 0.0), (50.0, 0.0)]), ("B", [(60.0, 0.0), (100.0, 0.0)])),
    # 90-degree crossing with no junction — acceptable by ruling
    (("A", [(0.0, 50.0), (100.0, 50.0)]), ("B", [(50.0, 0.0), (50.0, 100.0)])),
    # an ordinary T: one wire merely touches the other at a point
    (("A", [(0.0, 0.0), (100.0, 0.0)]), ("B", [(50.0, 0.0), (50.0, 50.0)])),
])
def test_geometry_that_is_not_a_collinear_overlap_is_not_reported(segments):
    assert collinear_wire_overlaps(_plan(*segments)) == []


def test_the_order_is_the_plan_order_and_two_runs_agree():
    """Deterministic: segment then sub-edge, pair order stated, no sets."""
    plan = _plan(
        ("A", [(0.0, 0.0), (100.0, 0.0)]),
        ("B", [(40.0, 0.0), (60.0, 0.0)]),
        ("C", [(30.0, 0.0), (80.0, 0.0)]),
    )
    first = collinear_wire_overlaps(plan)
    second = collinear_wire_overlaps(plan)
    assert [item.render() for item in first] == [item.render() for item in second]
    assert _objects(first) == [
        ("segments[0].edges[0]", "segments[1].edges[0]"),
        ("segments[0].edges[0]", "segments[2].edges[0]"),
        ("segments[1].edges[0]", "segments[2].edges[0]"),
    ]


# ------------------------------------------- the negative control (old check)


def test_the_old_check_does_not_gain_the_new_kind():
    """700S2A changes no old output: check() is blind to the new rule.

    The same plan proves both halves: the old entry point reports **no**
    ``collinear-wire-overlap`` (so no compile's findings moved), while the direct
    call reports it.  Integration is 700S2B's, behind an explicit after stage.
    """
    plan = _plan(
        ("VIN", [(0.0, 0.0), (100.0, 0.0)]),
        ("GND", [(40.0, 0.0), (60.0, 0.0)]),
    )
    result = check(plan, CircuitSpec(), PresentationSpec(), {})
    assert KIND_COLLINEAR_WIRE_OVERLAP not in [
        item.kind for item in result.hard_violations
    ]
    direct = collinear_wire_overlaps(plan)
    assert [item.kind for item in direct] == [KIND_COLLINEAR_WIRE_OVERLAP]


def test_a_tee_is_still_the_old_undeclared_junction_rule():
    """The boundary between the two rules, on one plan: T stays where it was."""
    plan = _plan(
        ("A", [(0.0, 0.0), (100.0, 0.0)]),
        ("B", [(50.0, 0.0), (50.0, 50.0)]),
    )
    result = check(plan, CircuitSpec(), PresentationSpec(), {})
    assert KIND_UNDECLARED_JUNCTION in [item.kind for item in result.hard_violations]
    assert collinear_wire_overlaps(plan) == []
