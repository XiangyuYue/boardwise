"""700V3A: v2 sibling routes must see each other (the rotation short).

Root cause this file pins: a 90° re-orientation puts both R1 pins on the two
boundary wires' *new* anchors. `plan_wires` planned every redraw against the
page only, so the second new path could land on the first one's span and tee at
(150, 400) — an undeclared junction the editor turns into a short. The proof
then refuses the plan (exit 5) and nothing is applied.

Before the sibling-obstacle + final T/collinear-check work in
`moveblock.plan_wires`, the first test is exit 5 and the second never raises.
After it, both go green — and a node-free 90° crossing must stay legal, a
shared pin/attachment endpoint must stay legal.
"""

from __future__ import annotations

import json

import pytest

from boardwise.core.changeplan import ChangePlan
from boardwise.engines import moveblock as mb

from test_700v3_repose_live import _bare_page, _rotation_plan


def _wire(primitive_id: str, points) -> mb.WireMove:
    return mb.WireMove(primitive_id, "N", (), tuple(points), "fixture")


def _on_run(point, a, b, tol: float = 1e-6) -> bool:
    cross = (b[0] - a[0]) * (point[1] - a[1]) - (b[1] - a[1]) * (point[0] - a[0])
    if abs(cross) > tol:
        return False
    return (
        min(a[0], b[0]) - tol <= point[0] <= max(a[0], b[0]) + tol
        and min(a[1], b[1]) - tol <= point[1] <= max(a[1], b[1]) + tol
    )


def _tee(left, right):
    """The first point where one planned path meets the other undeclared.

    A point that is an endpoint of **both** paths is a shared pin/attachment
    endpoint and is legal; everything else that lies on the other path is the
    junction the editor would make.
    """
    for points, other in ((left, right), (right, left)):
        last = len(points) - 1
        for index, point in enumerate(points):
            for a, b in zip(other, other[1:]):
                if not _on_run(point, a, b):
                    continue
                shared = index in (0, last) and (
                    (point[0], point[1]) == (a[0], a[1])
                    or (point[0], point[1]) == (b[0], b[1])
                )
                if not shared:
                    return point
    return None


def test_a_90_degree_repose_plans_both_boundary_wires_without_a_tee(
        tmp_path, monkeypatch, capsys):
    code, _bridge, out, json_out = _rotation_plan(tmp_path, monkeypatch)
    printed = capsys.readouterr()
    assert code == 0, printed.err + printed.out
    plan = ChangePlan.load(out)
    payload = json.loads(json_out.read_text(encoding="utf-8"))
    assert payload.get("afterProof"), "the plan's own after proof is the gate"
    ops = list(plan.change.wire_ops)
    assert len(ops) >= 2, "the rotation takes two boundary wires off"
    for index, left in enumerate(ops):
        for right in ops[index + 1:]:
            meeting = _tee(left.points_after, right.points_after)
            assert meeting is None, (
                f"{left.primitive_id} and {right.primitive_id} meet at {meeting} "
                "without a shared endpoint"
            )


def test_plan_wires_refuses_a_forced_tee_before_it_returns(monkeypatch):
    """Not the after proof: `plan_wires` itself must refuse the tee."""
    paths = iter([
        [(50.0, 400.0), (150.0, 400.0), (150.0, 450.0)],
        [(150.0, 400.0), (150.0, 300.0), (100.0, 300.0), (100.0, 250.0)],
    ])

    def _forced(anchor, target, *, avoid=None, grid=None, bounds=None):
        return [tuple(map(float, point)) for point in next(paths)]

    monkeypatch.setattr(mb.addcomponent, "wire_route", _forced)
    group = [mb.Part("R1", "p-R1", 100.0, 400.0, 0.0, (100.0, 400.0))]
    pins = {"R1": {"1": (100.0, 450.0), "2": (100.0, 350.0)}}
    with pytest.raises(mb.MoveRefused) as caught:
        mb.plan_wires(_bare_page(), group, pins, 0.0, 0.0, to_rotation=90.0)
    message = str(caught.value)
    assert "shared endpoint" in message, message
    assert "(150, 400)" in message, message


def test_the_final_check_lets_a_node_free_crossing_through():
    left = _wire("v1", [(0.0, 0.0), (100.0, 0.0)])
    right = _wire("m1", [(50.0, -50.0), (50.0, 50.0)])
    assert mb._sibling_route_problems([left, right]) == []


def test_the_final_check_refuses_a_tee_and_a_collinear_overlap():
    left = _wire("v1", [(0.0, 0.0), (100.0, 0.0)])
    tee = mb._sibling_route_problems([left, _wire("m1", [(50.0, 0.0), (50.0, 50.0)])])
    assert tee and "shared endpoint" in tee[0], tee
    overlap = mb._sibling_route_problems(
        [left, _wire("m1", [(50.0, 0.0), (150.0, 0.0)])])
    assert overlap and "collinear" in overlap[0], overlap
    # A shared endpoint with a straight continuation is not an overlap.
    assert mb._sibling_route_problems(
        [left, _wire("m1", [(100.0, 0.0), (200.0, 0.0)])]) == []


def test_a_later_v2_route_is_handed_the_earlier_path_as_obstacles(monkeypatch):
    """The carry itself, not its side effects: route #2 gets run #1 as walls.

    `_rotation_plan`'s page alone (700V3's occupied pins) already stops the tee
    this fixture used to make, so the end-to-end test above cannot tell whether
    the sibling path is carried at all. This one reads the field the planner
    hands the router: dropping the carry leaves both lists empty of the earlier
    run and turns this red.
    """
    real = mb.addcomponent.wire_route
    seen = []

    def _spy(anchor, target, **kwargs):
        seen.append((tuple(anchor), tuple(target), kwargs.get("avoid")))
        return real(anchor, target, **kwargs)

    monkeypatch.setattr(mb.addcomponent, "wire_route", _spy)
    group = [mb.Part("R1", "p-R1", 100.0, 400.0, 0.0, (100.0, 400.0))]
    pins = {"R1": {"1": (100.0, 450.0), "2": (100.0, 350.0)}}
    moves = mb.plan_wires(_bare_page(), group, pins, 0.0, 0.0, to_rotation=90.0)
    assert len(moves) == 2, [item.primitive_id for item in moves]
    first, second = moves
    own = {tuple(second.points_after[0]), tuple(second.points_after[-1])}
    carried = [point for point in first.points_after if point not in own]
    assert carried, "the two redraws must not be the same path"
    field = next(avoid for anchor, _target, avoid in seen if anchor == second.points_after[0])
    assert field is not None
    for point in carried:
        assert point in field.blocked, (point, field.blocked)
    for start, end in zip(first.points_after, first.points_after[1:]):
        assert (start[0], start[1], end[0], end[1]) in field.edges, field.edges
