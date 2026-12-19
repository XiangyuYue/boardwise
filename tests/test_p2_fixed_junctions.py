"""P2c: an explicitly selected, fixed T across a redrawn and an untouched wire.

The work order stays closed: the only new optional key is ``keepJunctions``,
a non-empty list of distinct non-negative junction indices (not bools), and it
is only read beside an explicit ``wirePaths``.  The default refusal for a T
carried by both a redrawn wire and an untouched one is unchanged.

The plan carries one readable precondition line with the decisions and a
digest of the derived binding (point, net, wires, before/after point sets).
``layout_after_move`` re-derives that binding from the before layout and the
plan rows and verifies the digest; a forged digest must refuse.

Geometry is deliberately narrow: before and after each exactly one moving and
one fixed wire carry the point, both on the same non-empty net, the fixed wire
is point-for-point unchanged, the moving wire changes only one endpoint and
keeps every other point in order, the two wires touch at exactly that one
point (no overlap, no second crossing), and the three orthogonal directions are
identical before and after (one wire strictly through, the other ending there).
Nothing here touches a real project or the live lane.
"""

from __future__ import annotations

import copy
import json
from types import SimpleNamespace

import pytest

from boardwise.core.layoutplan import LayoutJunction, LayoutLabel, LayoutSegment
from boardwise.engines import agentadjusted as aa
from boardwise.engines import moveblock as mb

from test_offline_move_plan import (
    _tail_before,
    _tail_circuit,
    _tail_presentation,
    _write_inputs,
)

FIXED_PREFIX = "offline fixed junctions: "


# --------------------------------------------------------------------------
# the lead's repro: fixed B branch (550,350)->(550,420), junction (550,350),
# the redrawn B run (300,350)->(700,350) becomes (450,350)->(700,350)
# --------------------------------------------------------------------------


def _tee_before():
    plan = _tail_before()
    plan.segments.append(LayoutSegment(
        net="B", points=[(550.0, 350.0), (550.0, 420.0), (750.0, 420.0)],
    ))
    plan.junctions.append(LayoutJunction(net="B", x=550.0, y=350.0))
    # the fixed branch ends with a horizontal run that carries its name; the
    # label keeps that far end anchored (it is not on a redrawn wire)
    plan.labels.append(LayoutLabel(
        net="B", text="B", x=750.0, y=420.0,
        bbox=(745.0, 410.0, 765.0, 430.0),
    ))
    return plan


def _tee_inputs(tmp_path):
    return _write_inputs(
        tmp_path, layout=_tee_before(),
        circuit=_tail_circuit(), presentation=_tail_presentation(),
    )


def _tee_work(inputs, *, keep=...):
    work = aa.propose_layout_move(
        inputs, ["R1", "R2"], 150, 0,
        "Free the lane; the B tee stays at its fixed branch point.",
    )
    points = [(450.0, 350.0), (700.0, 350.0)]
    work["wirePaths"] = {
        "layout:seg:1": [list(point) for point in points],
    }
    if keep is not ...:
        work["keepJunctions"] = keep
    return work


# --------------------------------------------------------------------------
# unit geometry fixtures (M27 shape from the task: moving bent middle run,
# fixed endpoint at (185,645))
# --------------------------------------------------------------------------

_M27_SEGMENTS = [
    ("B", [(130.0, 645.0), (420.0, 645.0), (420.0, 670.0)]),
    ("B", [(220.0, 755.0), (185.0, 755.0), (185.0, 645.0)]),
]
_M27_JUNCTION = ("B", 185.0, 645.0)
_M27_AFTER = {0: [(120.0, 645.0), (420.0, 645.0), (420.0, 670.0)]}


def _fixedjunctions():
    from boardwise.engines import fixedjunctions
    return fixedjunctions


def _unit_before(segments, junction):
    plan = _tail_before()
    plan.segments = [
        LayoutSegment(net=net, points=[tuple(point) for point in points])
        for net, points in segments
    ]
    plan.junctions = [
        LayoutJunction(net=junction[0], x=junction[1], y=junction[2]),
    ]
    return plan


def _derive(segments, junction, after, decisions=(0,)):
    fj = _fixedjunctions()
    return fj.derive(
        _unit_before(segments, junction),
        fj.parse_decisions(list(decisions)),
        {index: [tuple(point) for point in points] for index, points in after.items()},
    )


def _expect_geometry_refusal(segments, junction, after, match, *, decisions=(0,)):
    fj = _fixedjunctions()
    with pytest.raises(fj.FixedJunctionRefused, match=match):
        _derive(segments, junction, after, decisions=decisions)


# --------------------------------------------------------------------------
# positive: explicit selection plans, keeps the fixed tee, writes the reading
# --------------------------------------------------------------------------


def test_explicit_keep_junction_plans_and_keeps_the_fixed_tee(tmp_path):
    inputs = _tee_inputs(tmp_path)
    move = aa.plan_layout_move(
        inputs, _tee_work(inputs, keep=[0]), tmp_path / "plan.json",
    )

    junctions = [(j.net, float(j.x), float(j.y)) for j in move.after.junctions]
    assert junctions == [("B", 550.0, 350.0)]
    wires = [
        (segment.net, tuple((float(x), float(y)) for x, y in segment.points))
        for segment in move.after.segments
    ]
    assert ("B", ((450.0, 350.0), (700.0, 350.0))) in wires
    assert ("B", ((550.0, 350.0), (550.0, 420.0), (750.0, 420.0))) in wires
    # the untouched branch is point for point unchanged; the redrawn run
    # changed exactly its moved endpoint and kept its far end in place
    assert move.after_proof["review"]["ok"] is True

    notes = [
        line for line in move.plan.preconditions
        if isinstance(line, str) and line.startswith(FIXED_PREFIX)
    ]
    assert len(notes) == 1
    payload = json.loads(notes[0][len(FIXED_PREFIX):])
    assert set(payload) == {"schema", "decisions", "bindingDigest"}
    assert payload["schema"] == "boardwise.fixed-junction-decisions/1"
    assert payload["decisions"] == [0]
    assert len(payload["bindingDigest"]) == 64
    assert all(ch in "0123456789abcdef" for ch in payload["bindingDigest"])


def test_geometry_keeps_a_bent_moving_middle_and_static_endpoint():
    rows = _derive(_M27_SEGMENTS, _M27_JUNCTION, _M27_AFTER)
    assert len(rows) == 1
    row = rows[0]
    assert row["index"] == 0
    assert row["point"] == [185.0, 645.0]
    assert row["net"] == "B"
    assert row["movingWire"] == 0
    assert row["fixedWire"] == 1
    assert row["before"]["movingRole"] == "interior"
    assert row["before"]["fixedRole"] == "endpoint"
    assert row["after"]["movingRole"] == "interior"
    assert row["after"]["fixedRole"] == "endpoint"
    assert row["after"]["movingPoints"][1:] == [[420.0, 645.0], [420.0, 670.0]]
    assert row["before"]["fixedPoints"] == row["after"]["fixedPoints"]


# --------------------------------------------------------------------------
# default and selection boundaries stay exactly as they were
# --------------------------------------------------------------------------


def test_without_keep_junctions_the_cross_boundary_tee_still_refuses(tmp_path):
    inputs = _tee_inputs(tmp_path)
    work = _tee_work(inputs)
    with pytest.raises(ValueError, match="carried both"):
        aa.plan_layout_move(inputs, work, tmp_path / "plan.json")
    assert not (tmp_path / "plan.json").exists()


def test_only_the_selected_junction_is_exempted(tmp_path):
    plan = _tail_before()
    plan.segments.append(LayoutSegment(
        net="B", points=[(550.0, 350.0), (550.0, 420.0)],
    ))
    plan.segments.append(LayoutSegment(
        net="B", points=[(620.0, 350.0), (620.0, 420.0)],
    ))
    plan.junctions.append(LayoutJunction(net="B", x=550.0, y=350.0))
    plan.junctions.append(LayoutJunction(net="B", x=620.0, y=350.0))
    inputs = _write_inputs(
        tmp_path, layout=plan, circuit=_tail_circuit(),
        presentation=_tail_presentation(),
    )
    work = _tee_work(inputs, keep=[0])
    with pytest.raises(ValueError, match="carried both"):
        aa.plan_layout_move(inputs, work, tmp_path / "plan.json")
    assert not (tmp_path / "plan.json").exists()


@pytest.mark.parametrize("bad", [
    [], [True], [-1], [0, 0], ["0"], [0.5], [None], 0, {"0": "keep"},
])
def test_keep_junctions_shape_is_closed(tmp_path, bad):
    inputs = _tee_inputs(tmp_path)
    work = _tee_work(inputs, keep=bad)
    with pytest.raises(ValueError, match="keepJunctions"):
        aa.plan_layout_move(inputs, work, tmp_path / "plan.json")
    assert not (tmp_path / "plan.json").exists()


def test_keep_junctions_needs_explicit_wire_paths(tmp_path):
    inputs = _tee_inputs(tmp_path)
    work = aa.propose_layout_move(
        inputs, ["R1", "R2"], 150, 0,
        "Free the lane; the B tee stays at its fixed branch point.",
    )
    work["keepJunctions"] = [0]
    with pytest.raises(ValueError, match="wirePaths"):
        aa.plan_layout_move(inputs, work, tmp_path / "plan.json")
    assert not (tmp_path / "plan.json").exists()


def test_keep_junctions_must_name_an_existing_junction(tmp_path):
    inputs = _tee_inputs(tmp_path)
    work = _tee_work(inputs, keep=[1])
    with pytest.raises(ValueError, match="junction"):
        aa.plan_layout_move(inputs, work, tmp_path / "plan.json")
    assert not (tmp_path / "plan.json").exists()


# --------------------------------------------------------------------------
# digest and source binding: forged or relocated declarations refuse
# --------------------------------------------------------------------------


def _forged_digest_plan(move):
    prefix = FIXED_PREFIX
    plan = copy.deepcopy(move.plan)
    hits = 0
    for index, line in enumerate(plan.preconditions):
        if isinstance(line, str) and line.startswith(prefix):
            hits += 1
            payload = json.loads(line[len(prefix):])
            good = payload["bindingDigest"]
            payload["bindingDigest"] = ("0" if good[0] != "0" else "1") + good[1:]
            plan.preconditions[index] = prefix + json.dumps(
                payload, sort_keys=True, separators=(",", ":"),
            )
    assert hits == 1
    return plan


def test_a_forged_binding_digest_is_refused(tmp_path):
    inputs = _tee_inputs(tmp_path)
    move = aa.plan_layout_move(
        inputs, _tee_work(inputs, keep=[0]), tmp_path / "plan.json",
    )
    plan = _forged_digest_plan(move)
    info = move.after_input
    tips = {
        name: {
            pin: (float(point[0]), float(point[1]))
            for pin, point in table.items()
        }
        for name, table in info["pinTips"].items()
    }
    with pytest.raises(mb.MoveRefused, match="bindingDigest"):
        mb.layout_after_move(
            inputs.layout, plan,
            wire_indices=info["wireIndices"],
            label_indices=info["labelIndices"],
            flag_indices=info["flagIndices"],
            pin_tips=tips,
            profiles=inputs.profiles,
            circuit=inputs.circuit,
        )


def test_the_declaration_is_only_read_on_the_offline_layout_source():
    fj = _fixedjunctions()
    decisions = fj.parse_decisions([0])
    rows = _derive(_M27_SEGMENTS, _M27_JUNCTION, _M27_AFTER)
    note = fj.plan_note(decisions, rows)
    good = SimpleNamespace(
        preconditions=[note],
        source=SimpleNamespace(mode="offline-layout", id_kind="layout-index"),
    )
    parsed, digest = fj.plan_decisions(good)
    assert parsed == decisions
    assert digest == fj.binding_digest(rows)

    wrong_mode = SimpleNamespace(
        preconditions=[note],
        source=SimpleNamespace(mode="live", id_kind="layout-index"),
    )
    with pytest.raises(fj.FixedJunctionRefused, match="offline-layout"):
        fj.plan_decisions(wrong_mode)

    wrong_kind = SimpleNamespace(
        preconditions=[note],
        source=SimpleNamespace(mode="offline-layout", id_kind="wire-id"),
    )
    with pytest.raises(fj.FixedJunctionRefused, match="layout-index"):
        fj.plan_decisions(wrong_kind)


# --------------------------------------------------------------------------
# geometry negatives: every one is a named refusal from the pure derivation
# --------------------------------------------------------------------------


def test_a_foreign_net_fixed_wire_is_refused():
    segments = [
        ("B", [(130.0, 645.0), (420.0, 645.0), (420.0, 670.0)]),
        ("C", [(220.0, 755.0), (185.0, 755.0), (185.0, 645.0)]),
    ]
    _expect_geometry_refusal(
        segments, _M27_JUNCTION, _M27_AFTER, r"net",
    )


def test_an_empty_junction_net_is_refused():
    segments = _M27_SEGMENTS
    _expect_geometry_refusal(
        segments, ("", 185.0, 645.0), _M27_AFTER, r"net",
    )


def test_a_third_wire_through_the_point_is_refused():
    segments = list(_M27_SEGMENTS) + [
        ("B", [(185.0, 600.0), (185.0, 700.0)]),
    ]
    _expect_geometry_refusal(
        segments, _M27_JUNCTION, _M27_AFTER,
        r"exactly one moving wire and one fixed wire",
    )


def test_a_third_after_wire_through_the_point_is_refused():
    segments = list(_M27_SEGMENTS) + [
        ("B", [(185.0, 700.0), (300.0, 700.0)]),
    ]
    after = dict(_M27_AFTER)
    after[2] = [(185.0, 645.0), (300.0, 645.0)]
    _expect_geometry_refusal(
        segments, _M27_JUNCTION, after, r"after the move",
    )


def test_a_positive_length_overlap_at_the_contact_is_refused():
    # the fixed branch shares a 30-unit run with the moving trung: M14's shape
    segments = [
        ("B", [(130.0, 645.0), (420.0, 645.0), (420.0, 670.0)]),
        ("B", [(185.0, 645.0), (155.0, 645.0), (155.0, 755.0)]),
    ]
    _expect_geometry_refusal(
        segments, _M27_JUNCTION, _M27_AFTER, r"overlap",
    )


def test_a_disconnected_after_moving_wire_is_refused():
    after = {0: [(190.0, 645.0), (420.0, 645.0), (420.0, 670.0)]}
    _expect_geometry_refusal(
        _M27_SEGMENTS, _M27_JUNCTION, after, r"after the move",
    )


def test_a_second_crossing_after_the_move_is_refused():
    segments = [
        ("B", [(150.0, 645.0), (400.0, 645.0)]),
        ("B", [(200.0, 645.0), (200.0, 560.0), (500.0, 560.0), (500.0, 700.0)]),
    ]
    after = {0: [(150.0, 645.0), (600.0, 645.0)]}
    _expect_geometry_refusal(
        segments, ("B", 200.0, 645.0), after, r"contact",
    )


def test_a_dropped_bend_is_refused():
    after = {0: [(120.0, 645.0), (420.0, 645.0)]}
    _expect_geometry_refusal(
        _M27_SEGMENTS, _M27_JUNCTION, after, r"point",
    )


def test_a_moved_internal_point_is_refused():
    after = {0: [(120.0, 645.0), (400.0, 645.0), (420.0, 670.0)]}
    _expect_geometry_refusal(
        _M27_SEGMENTS, _M27_JUNCTION, after, r"one endpoint",
    )


def test_two_changed_endpoints_are_refused():
    after = {0: [(120.0, 645.0), (420.0, 645.0), (420.0, 700.0)]}
    _expect_geometry_refusal(
        _M27_SEGMENTS, _M27_JUNCTION, after, r"one endpoint",
    )


def test_a_diagonal_fixed_run_is_refused():
    segments = [
        ("B", [(130.0, 645.0), (420.0, 645.0), (420.0, 670.0)]),
        ("B", [(185.0, 645.0), (220.0, 700.0)]),
    ]
    _expect_geometry_refusal(
        _M27_SEGMENTS[0:1] + [segments[1]], _M27_JUNCTION, _M27_AFTER,
        r"orthogonal",
    )


def test_a_bend_at_the_fixed_point_is_not_a_straight_through_run():
    # the moving wire turns at the point instead of running strictly through
    segments = [
        ("B", [(130.0, 645.0), (185.0, 645.0), (185.0, 755.0)]),
        ("B", [(185.0, 645.0), (300.0, 645.0)]),
    ]
    after = {0: [(120.0, 645.0), (185.0, 645.0), (185.0, 755.0)]}
    _expect_geometry_refusal(
        segments, ("B", 185.0, 645.0), after,
        r"strict|interior|through|endpoint",
    )


def test_duplicate_selection_is_refused():
    fj = _fixedjunctions()
    with pytest.raises(fj.FixedJunctionRefused, match="twice"):
        fj.parse_decisions([0, 0])


def test_a_junction_index_outside_the_before_plan_is_refused():
    _expect_geometry_refusal(
        _M27_SEGMENTS, _M27_JUNCTION, _M27_AFTER,
        r"junction", decisions=(1,),
    )


# --------------------------------------------------------------------------
# P2c guard: two source Ts, revisited points and non-string nets are refused;
# the selected moving wire must itself be the declared wirePaths run
# --------------------------------------------------------------------------


def test_two_source_junctions_on_one_point_are_refused(tmp_path):
    plan = _tee_before()
    plan.junctions.append(copy.deepcopy(plan.junctions[0]))
    inputs = _write_inputs(
        tmp_path, layout=plan,
        circuit=_tail_circuit(), presentation=_tail_presentation(),
    )
    work = _tee_work(inputs, keep=[0, 1])
    path = tmp_path / "plan.json"
    with pytest.raises(ValueError, match="junction"):
        aa.plan_layout_move(inputs, work, path)
    assert not path.exists()


def test_a_derived_wire_that_revisits_a_point_is_refused():
    # A loop off the through run; every run is orthogonal and the only contact
    # with the fixed branch is the T itself, so only the repeated point refuses.
    loop = [
        (130.0, 645.0), (420.0, 645.0), (420.0, 700.0), (500.0, 700.0),
        (500.0, 645.0), (420.0, 645.0), (420.0, 670.0),
    ]
    after = {0: [(120.0, 645.0)] + loop[1:]}
    _expect_geometry_refusal(
        [("B", loop), _M27_SEGMENTS[1]], _M27_JUNCTION, after,
        r"repeats|revisit",
    )


@pytest.mark.parametrize("points", [
    [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0), (0.0, 0.0)],
    [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0), (10.0, 10.0)],
])
def test_clean_points_refuses_a_revisited_point(points):
    fj = _fixedjunctions()
    with pytest.raises(fj.FixedJunctionRefused, match="repeats|revisit"):
        fj._clean_points(points, "wire")


@pytest.mark.parametrize("net", [185, " ", "\t\n"])
def test_a_non_string_or_blank_junction_net_is_refused(net):
    # The wires carry the exact value the old str(net or "") coercion produced.
    wire_net = str(net)
    segments = [
        (wire_net, [(130.0, 645.0), (420.0, 645.0), (420.0, 670.0)]),
        (wire_net, [(220.0, 755.0), (185.0, 755.0), (185.0, 645.0)]),
    ]
    _expect_geometry_refusal(segments, (net, 185.0, 645.0), _M27_AFTER, r"net")


def test_a_declared_path_for_another_leg_does_not_cover_the_selected_tee(tmp_path):
    plan = _tee_before()
    plan.segments.append(LayoutSegment(
        net="A", points=[(100.0, 450.0), (50.0, 450.0)],
    ))
    inputs = _write_inputs(
        tmp_path, layout=plan,
        circuit=_tail_circuit(), presentation=_tail_presentation(),
    )
    work = _tee_work(inputs, keep=[0])
    # The other boundary leg is declared; the selected T's moving wire
    # (layout:seg:1) is left to the default router.
    work["wirePaths"] = {"layout:seg:3": [[250.0, 450.0], [50.0, 450.0]]}
    path = tmp_path / "plan.json"
    with pytest.raises(ValueError, match="wirePaths"):
        aa.plan_layout_move(inputs, work, path)
    assert not path.exists()


def test_a_derived_fixed_wire_that_revisits_the_tee_point_is_refused():
    segments = [
        ("B", [(130.0, 645.0), (420.0, 645.0), (420.0, 670.0)]),
        ("B", [(185.0, 645.0), (185.0, 710.0), (185.0, 645.0), (185.0, 530.0)]),
    ]
    _expect_geometry_refusal(
        segments, _M27_JUNCTION, _M27_AFTER, r"repeats|revisit",
    )
