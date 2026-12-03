"""700T4: a netflag `move-with-group` is replaced by delete + `place_power`.

The host refuses `sch.modify_primitive` on a net flag ("仅当器件类型为元件时允许
使用该函数进行修改" — the real 700T3 apply), so the only supported write takes the
old flag off and places a fresh one. The new primitive id is therefore expected to
change, but not freely: it must be the **one** flag of the same kind and net at the
row's `to`, with the recorded rotation, and that point has to be an endpoint of the
wire the plan redrew. A `keep` row still requires its original id.

Everything here is offline: this file pins `moveblock.netflag_replacements` and the
canvas leg of `postcondition_problems`. The full fake apply chain (write order,
no-save on a failed write, range) lives in `test_700t_attachment_apply.py`; the real
page, P5 and the visual gate stay with the main agent.
"""

from __future__ import annotations

from boardwise.core.changeplan import (
    PlanAttachmentOp,
    PlanMove,
    PlanSource,
    PlanWireOp,
    move_block_plan,
)
from boardwise.engines import moveblock as mb

WIRE = PlanWireOp(
    primitive_id="v1", kind="redraw", net="",
    points_before=[(150.0, 450.0), (300.0, 450.0)],
    points_after=[(250.0, 450.0), (300.0, 450.0)],
)


def _op(*, action="move-with-group", to=(300.0, 450.0), rotation=0.0,
        wire_id="v1", net="VIN") -> PlanAttachmentOp:
    return PlanAttachmentOp(
        primitive_id="VINFLAG", wire_id=wire_id, kind="netflag", net=net,
        action=action, from_at=(150.0, 450.0), from_rotation=rotation,
        to_at=to,
    )


def _page(flags=(), wire_points=(300.0, 450.0, 250.0, 450.0), *,
          part_at=(250.0, 400.0)) -> dict:
    components = [
        {"primitiveId": "p-R1",
         "state": {"Designator": "R1", "X": part_at[0], "Y": part_at[1],
                   "Rotation": 0.0, "ComponentType": "part"}},
    ]
    for primitive_id, net, at, rotation in flags:
        components.append({
            "primitiveId": primitive_id,
            "state": {"ComponentType": "netflag", "X": at[0], "Y": at[1],
                      "Rotation": rotation, "Net": net, "Name": net,
                      "Component": {"name": "Power-5V" if net == "VIN" else "Ground-GND"}}
        })
    return {
        "components": components,
        "wires": [{"primitiveId": "v1-new",
                   "state": {"Line": list(wire_points), "Net": ""}}],
        "netlabels": [],
    }


def _plan(op: PlanAttachmentOp):
    return move_block_plan(
        PlanSource(page_uuid="page-1"),
        moves=[PlanMove(designator="R1", primitive_id="p-R1",
                        from_at=(100.0, 400.0), from_rotation=0.0,
                        to_at=(250.0, 400.0))],
        wire_ops=[WIRE], islands=[], designators=["R1"], dx=150.0, dy=0.0,
        attachment_ops=[op],
    )


def test_the_unique_same_kind_net_pose_flag_on_the_redrawn_wire_is_the_replacement():
    page = _page([("VINFLAG-2", "VIN", (300.0, 450.0), 0.0)])
    candidates = mb.netflag_replacements(page, [WIRE], _op())
    assert [item.primitive_id for item in candidates] == ["VINFLAG-2"]
    assert mb.postcondition_problems(_plan(_op()), geometry=page, live={})["canvas"] == []


def test_a_two_point_wire_read_end_for_end_still_qualifies():
    page = _page([("VINFLAG-2", "VIN", (300.0, 450.0), 0.0)],
                 wire_points=(250.0, 450.0, 300.0, 450.0))
    assert [item.primitive_id for item in
            mb.netflag_replacements(page, [WIRE], _op())] == ["VINFLAG-2"]


def test_the_old_id_is_not_a_replacement_even_at_the_target():
    page = _page([("VINFLAG", "VIN", (300.0, 450.0), 0.0)])
    assert mb.netflag_replacements(page, [WIRE], _op()) == []


def test_a_flag_at_another_point_is_not_a_replacement():
    page = _page([("VINFLAG-2", "VIN", (300.0, 440.0), 0.0)])
    assert mb.netflag_replacements(page, [WIRE], _op()) == []


def test_a_flag_with_another_net_is_not_a_replacement():
    page = _page([("VINFLAG-2", "GND", (300.0, 450.0), 0.0)])
    assert mb.netflag_replacements(page, [WIRE], _op()) == []


def test_a_flag_with_another_rotation_is_not_a_replacement():
    page = _page([("VINFLAG-2", "VIN", (300.0, 450.0), 90.0)])
    assert mb.netflag_replacements(page, [WIRE], _op()) == []


def test_a_flag_that_is_not_an_endpoint_of_the_redrawn_wire_is_not_a_replacement():
    # `to` is a midpoint of a three-point wire, not one of its two ends.
    wire = PlanWireOp(
        primitive_id="v1", kind="redraw", net="",
        points_before=[(150.0, 450.0), (300.0, 450.0)],
        points_after=[(250.0, 450.0), (275.0, 450.0), (300.0, 450.0)],
    )
    page = _page([("VINFLAG-2", "VIN", (275.0, 450.0), 0.0)],
                 wire_points=(250.0, 450.0, 275.0, 450.0, 300.0, 450.0))
    assert mb.netflag_replacements(
        page, [wire], _op(to=(275.0, 450.0))) == []


def test_two_candidates_are_reported_as_ambiguous_not_picked():
    page = _page([("VINFLAG-2", "VIN", (300.0, 450.0), 0.0),
                  ("VINFLAG-3", "VIN", (300.0, 450.0), 0.0)])
    assert len(mb.netflag_replacements(page, [WIRE], _op())) == 2
    problems = mb.postcondition_problems(_plan(_op()), geometry=page, live={})["canvas"]
    assert any("found 2" in item for item in problems), problems


def test_a_keep_row_still_requires_its_original_id():
    page = _page([("VINFLAG-2", "VIN", (300.0, 450.0), 0.0)])
    problems = mb.postcondition_problems(
        _plan(_op(action="keep", to=(150.0, 450.0))), geometry=page, live={}
    )["canvas"]
    assert any("VINFLAG" in item and "not on the page" in item
               for item in problems), problems


def test_a_replacement_with_a_different_power_kind_is_rejected():
    page = _page([("VINFLAG-2", "VIN", (300.0, 450.0), 0.0)])
    page["components"][-1]["state"]["Component"]["name"] = "Ground-GND"
    assert mb.netflag_replacements(page, [WIRE], _op(), power_kind="Power") == []


def test_a_move_with_group_without_its_replacement_is_a_canvas_problem():
    page = _page([])
    problems = mb.postcondition_problems(_plan(_op()), geometry=page, live={})["canvas"]
    assert any("VINFLAG" in item and "found 0" in item
               for item in problems), problems
