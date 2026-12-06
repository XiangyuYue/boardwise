"""700AB: the v2 netlabel ``move-to`` attachment target contract (synthetic only).

What this file pins:

* a `PlanAttachmentOp` may state ``action: "move-to"`` **only** with
  ``moveVersion: 2``, ``kind: "netlabel"``, a finite on-grid target that differs
  from the measured point, and no target rotation (the row never re-orients);
* the target is *not* the group delta: a move-to row is read beside ``dx/dy``
  and is not judged by them, while keep / move-with-group keep their old
  arithmetic and their old refusals;
* a work order states ``attachmentTargets`` one-to-one with the ids whose
  decision is ``move-to``, beside ``afterInput`` and a v2 ``toRotation``;
* the planner re-derives the row, refuses a netflag / wire-attr / direct-pin /
  junction label, and the redrawn wire's far endpoint is the **new** target.

Synthetic only: the page is 700V3's divider, the bridge is 037's fake. P5, a
real editor and visual acceptance are not covered by this file.
"""

from __future__ import annotations

import copy

import json

import pytest

from boardwise.core.changeplan import (
    ChangePlan,
    ChangePlanError,
    PlanAttachmentOp,
    PlanIsland,
    PlanMove,
    PlanSource,
    PlanWireOp,
    _attachment_ops_from,
    move_block_plan,
)
from boardwise.engines import agentadjusted as aa
from boardwise.engines import moveblock as mb

WIRE = "w1"


def _row(**over):
    base = dict(
        primitive_id="L1", wire_id=WIRE, kind="netlabel", net="LED_K",
        action="move-to", from_at=(100.0, 300.0), from_rotation=0.0,
        to_at=(100.0, 350.0), move_version=2,
    )
    base.update(over)
    return PlanAttachmentOp(**base)


def _json_row(**over):
    base = {
        "moveVersion": 2, "primitiveId": "L1", "wireId": WIRE,
        "kind": "netlabel", "net": "LED_K", "action": "move-to",
        "from": {"x": 100.0, "y": 300.0, "rotation": 0.0},
        "to": {"x": 100.0, "y": 350.0},
    }
    base.update(over)
    return base


def _wire_ops():
    return [PlanWireOp(primitive_id=WIRE, kind="redraw", net="LED_K",
                       points_before=[(100.0, 300.0), (150.0, 300.0)],
                       points_after=[(100.0, 350.0), (150.0, 300.0)])]


def _read(row, *, dx=0.0, dy=0.0):
    return _attachment_ops_from({"attachmentOps": [row]}, _wire_ops(), dx, dy)


# --------------------------------------------------------------------------
# 1. the row contract: move-to is version 2, netlabel only, on the grid
# --------------------------------------------------------------------------


def test_a_move_to_row_is_read_as_version_two():
    ops = _read(_json_row())
    assert len(ops) == 1
    assert ops[0].action == "move-to"
    assert ops[0].move_version == 2
    assert ops[0].to_at == (100.0, 350.0)


def test_a_move_to_row_is_not_judged_by_the_group_delta():
    # dx/dy are (0, 0) and the label still travels 50 units: a move-to target is
    # the agent's own point, never the group's displacement.
    ops = _read(_json_row(), dx=0.0, dy=0.0)
    assert ops[0].to_at == (100.0, 350.0)


def test_a_move_to_on_a_netflag_is_refused():
    with pytest.raises(ChangePlanError) as caught:
        _read(_json_row(kind="netflag"))
    assert "netlabel" in str(caught.value), str(caught.value)


def test_a_move_to_that_moves_nothing_is_refused():
    with pytest.raises(ChangePlanError) as caught:
        _read(_json_row(to={"x": 100.0, "y": 300.0}))
    assert "moves nothing" in str(caught.value), str(caught.value)


@pytest.mark.parametrize("target", [{"x": 103.0, "y": 350.0},
                                    {"x": 100.0, "y": 347.5}])
def test_a_move_to_off_the_five_grid_is_refused(target):
    with pytest.raises(ChangePlanError) as caught:
        _read(_json_row(to=target))
    assert "grid" in str(caught.value), str(caught.value)


@pytest.mark.parametrize("bad", [{"x": float("inf"), "y": 350.0},
                                 {"x": True, "y": 350.0}])
def test_a_move_to_target_must_be_finite_numbers(bad):
    with pytest.raises(ChangePlanError):
        _read(_json_row(to=bad))


def test_a_move_to_row_must_not_state_a_target_rotation():
    with pytest.raises(ChangePlanError) as caught:
        _read(_json_row(to={"x": 100.0, "y": 350.0, "rotation": 90.0}))
    assert "rotation" in str(caught.value) or "key" in str(caught.value), str(caught.value)


def test_a_move_to_row_with_version_one_is_refused():
    with pytest.raises(ChangePlanError) as caught:
        _read(_json_row(moveVersion=1))
    assert "moveVersion" in str(caught.value), str(caught.value)


def test_a_keep_row_with_version_two_is_refused():
    with pytest.raises(ChangePlanError) as caught:
        _read(_json_row(
            moveVersion=2, action="keep", to={"x": 100.0, "y": 300.0},
        ))
    assert "moveVersion" in str(caught.value), str(caught.value)


def test_a_move_to_row_without_a_target_is_refused():
    row = _json_row()
    row.pop("to")
    with pytest.raises(ChangePlanError):
        _read(row)


def test_the_old_keep_and_move_with_group_rows_are_unchanged():
    keep = _read(_json_row(
        moveVersion=1, action="keep", to={"x": 100.0, "y": 300.0},
    ))
    carried = _read(_json_row(
        moveVersion=1, action="move-with-group", to={"x": 100.0, "y": 350.0},
    ), dx=0.0, dy=50.0)
    assert keep[0].move_version == 1 and keep[0].action == "keep"
    assert carried[0].move_version == 1
    with pytest.raises(ChangePlanError):
        _read(_json_row(
            moveVersion=1, action="move-with-group", to={"x": 100.0, "y": 350.0},
        ), dx=0.0, dy=0.0)


# --------------------------------------------------------------------------
# 2. the builder: a v2 rotation may carry a move-to, a carry may not
# --------------------------------------------------------------------------


def _v2_plan(attachment_ops):
    return move_block_plan(
        PlanSource(),
        moves=[PlanMove(
            designator="U4", primitive_id="p-U4", from_at=(100.0, 100.0),
            from_rotation=0.0, to_at=(100.0, 100.0), move_version=2,
            to_rotation=90.0,
        )],
        wire_ops=_wire_ops(),
        islands=[PlanIsland(pin="U4.1", mates=[])],
        designators=["U4"],
        dx=0.0,
        dy=0.0,
        attachment_ops=attachment_ops,
    )


def test_a_v2_rotation_may_carry_a_move_to_row():
    plan = _v2_plan([_row()])
    assert plan.change.attachment_ops[0].action == "move-to"
    dumped = plan.to_jsonable()["change"]["attachmentOps"][0]
    assert dumped["moveVersion"] == 2
    assert dumped["action"] == "move-to"
    assert dumped["to"] == {"x": 100.0, "y": 350.0}


def test_a_v2_rotation_still_refuses_a_move_with_group_row():
    with pytest.raises(ChangePlanError) as caught:
        _v2_plan([_row(action="move-with-group", move_version=1,
                       to_at=(100.0, 350.0))])
    assert "move-with-group" in str(caught.value), str(caught.value)


# --------------------------------------------------------------------------
# 3. the work order: attachmentTargets one-to-one, beside afterInput+toRotation
# --------------------------------------------------------------------------


def _work(**over):
    base = {
        "schema": aa.SCHEMA, "mode": "agent-adjusted",
        "attachmentDecisions": {"L1": "move-to"}, "afterInput": "after.json",
        "toRotation": 90.0, "attachmentTargets": {"L1": [100.0, 350.0]},
    }
    base.update(over)
    return base


def test_an_old_work_order_has_no_attachment_targets():
    assert aa.attachment_targets_of({"schema": aa.SCHEMA}) is None


def test_the_targets_are_read_as_points():
    assert aa.attachment_targets_of(_work()) == {"L1": (100.0, 350.0)}


@pytest.mark.parametrize(
    "document, keyword",
    [
        (_work(attachmentTargets={}), "non-empty"),
        (_work(attachmentTargets=None), "non-empty"),
        ({key: value for key, value in _work().items() if key != "toRotation"},
         "toRotation"),
        (_work(attachmentDecisions={"L1": "keep"}), "one-to-one"),
        (_work(attachmentDecisions={"L1": "move-to", "L2": "move-to"}),
         "one-to-one"),
        (_work(attachmentTargets={"L1": [103.0, 350.0]}), "grid"),
        (_work(attachmentTargets={"L1": [100.0, float("nan")]}), "finite"),
        (_work(attachmentTargets={"L1": [True, 350.0]}), "finite"),
        (_work(attachmentTargets={"L1": [100.0]}), "pair"),
        (_work(attachmentDecisions={}), "one-to-one"),
    ],
)
def test_a_bad_attachment_targets_statement_is_refused_by_name(document, keyword):
    with pytest.raises(ValueError) as caught:
        aa.attachment_targets_of(document)
    assert keyword in str(caught.value), str(caught.value)


def test_a_move_to_decision_without_targets_is_refused_by_the_pair_reader():
    with pytest.raises(ValueError) as caught:
        aa.attachment_input_of({
            "attachmentDecisions": {"L1": "move-to"}, "afterInput": "a.json",
        })
    assert "attachmentTargets" in str(caught.value), str(caught.value)


# --------------------------------------------------------------------------
# 4. the planner's target table: one target per move-to, no others
# --------------------------------------------------------------------------


def _plan_attachments(decisions, *, targets=None, to_rotation=None):
    from test_700v3_repose_live import _bare_page

    kwargs = {}
    if to_rotation is not None:
        kwargs["to_rotation"] = to_rotation
    return mb.plan_attachments(
        _bare_page(0.0), [mb.Part("R1", "p-R1", 100.0, 400.0, 0.0, (100.0, 400.0))],
        {"R1": {"1": (100.0, 450.0), "2": (100.0, 350.0)}}, 0.0, 0.0,
        decisions, page_pins={"R1": {"1": (100.0, 450.0), "2": (100.0, 350.0)}},
        targets=targets, **kwargs,
    )


def test_a_move_to_decision_without_a_target_is_refused():
    with pytest.raises(mb.MoveRefused) as caught:
        _plan_attachments({"L1": "move-to"})
    assert "no point" in str(caught.value), str(caught.value)


def test_a_target_for_a_keep_decision_is_refused():
    with pytest.raises(mb.MoveRefused) as caught:
        _plan_attachments({"L1": "keep"}, targets={"L1": (100.0, 350.0)})
    assert "move-to" in str(caught.value), str(caught.value)


@pytest.mark.parametrize("target", [(103.0, 350.0), (100.0, 352.0),
                                    (float("inf"), 350.0), (True, 350.0)])
def test_an_off_grid_or_non_finite_target_is_refused(target):
    with pytest.raises(mb.MoveRefused):
        _plan_attachments({"L1": "move-to"}, targets={"L1": target})


# --------------------------------------------------------------------------
# 5. the after projection: a move-to label's anchor **and its box** travel by
#    (to - from) — never by the group delta
# --------------------------------------------------------------------------


def _projection(*, label_to=(100.0, 300.0), label_from=(100.0, 250.0),
                drop_label_row=False):
    """The 700S2 divider projected through a plan that carries a move-to row.

    The group travels (150, 0); the MID label travels (0, 50) on its own. The
    box is the part a label-only check would miss: an anchor at the target with
    the old box still sitting at the old point is a label drawn in two places.
    """
    from test_700s2_move_after import _before

    before = _before()
    rows = [PlanAttachmentOp(
        primitive_id="VINFLAG", wire_id="v1", kind="netflag", net="VIN",
        action="move-with-group", from_at=(150.0, 450.0), from_rotation=0.0,
        to_at=(300.0, 450.0), move_version=1,
    )]
    if not drop_label_row:
        rows.append(PlanAttachmentOp(
            primitive_id="MIDLABEL", wire_id="m1", kind="netlabel", net="MID",
            action="move-to", from_at=label_from, from_rotation=0.0,
            to_at=label_to, move_version=2,
        ))
    plan = move_block_plan(
        PlanSource(),
        moves=[PlanMove(
            designator="R1", primitive_id="p-R1", from_at=(100.0, 400.0),
            from_rotation=0.0, to_at=(250.0, 400.0), move_version=1,
        )],
        wire_ops=[
            PlanWireOp(primitive_id="v1", kind="redraw", net="VIN",
                       points_before=[(100.0, 450.0), (150.0, 450.0)],
                       points_after=[(250.0, 450.0), (300.0, 450.0)]),
            PlanWireOp(primitive_id="m1", kind="redraw", net="MID",
                       points_before=[(100.0, 350.0), (100.0, 250.0)],
                       points_after=[(250.0, 350.0), (250.0, 300.0),
                                     (100.0, 300.0)]),
        ],
        islands=[PlanIsland(pin="R1.1", mates=[])],
        designators=["R1"],
        dx=150.0,
        dy=0.0,
        attachment_ops=rows,
    )
    after = mb.layout_after_move(
        before, plan,
        wire_indices={"v1": 0, "m1": 1},
        pin_tips={"R1": {"1": (100.0, 450.0), "2": (100.0, 350.0)}},
        label_indices={} if drop_label_row else {"MIDLABEL": 0},
        flag_indices={"VINFLAG": 0},
    )
    return before, plan, after


def test_a_move_to_label_lands_on_its_target_and_its_box_follows():
    before, _plan, after = _projection()
    label = after.labels[0]
    assert (label.x, label.y) == (100.0, 300.0)
    # the box travels with the anchor by exactly the same (0, 50)
    assert tuple(label.bbox) == (100.0, 300.0, 130.0, 318.0)
    assert label.net == "MID" and label.text == "MID" and label.rotation == 0.0
    # the group delta is (150, 0): a carried label would be at (250, 250)
    assert after.labels[0].x != before.labels[0].x + 150.0
    # `before` is read, never written
    assert (before.labels[0].x, before.labels[0].y) == (100.0, 250.0)
    assert tuple(before.labels[0].bbox) == (100.0, 250.0, 130.0, 268.0)


def test_a_move_to_label_without_its_op_is_refused_not_left_behind():
    with pytest.raises(mb.MoveRefused) as caught:
        _projection(drop_label_row=True)
    assert "no attachment op accounts for it" in str(caught.value), str(caught.value)


def test_a_stale_move_to_anchor_is_refused():
    with pytest.raises(mb.MoveRefused) as caught:
        _projection(label_from=(100.0, 245.0))
    assert "stale attachment anchor" in str(caught.value), str(caught.value)


# --------------------------------------------------------------------------
# 6. a legal stub-label move-to: proof and the real fake apply
# --------------------------------------------------------------------------


def _stub_case(tmp_path):
    """MIDLABEL is on a stub end, not on R2.1, which stays on the MID wire."""
    import copy
    from test_700s2_move_after import _before
    from test_700t_after_proof import LIVE_PAGE, _after_document, _write

    before = _before()
    before.target.page_uuid = "page-1"
    before.segments[1].points = [(100.0, 350.0), (100.0, 250.0), (150.0, 250.0)]
    before.labels[0].x = 150.0
    before.labels[0].bbox = (150.0, 250.0, 180.0, 268.0)
    page = copy.deepcopy(LIVE_PAGE)
    page.setdefault("bboxes", {})["p-R1"] = {
        "minX": 85.0, "minY": 360.0, "maxX": 115.0, "maxY": 440.0,
    }
    for wire in page["wires"]:
        if wire["primitiveId"] == "m1":
            wire["state"]["Line"] = [100.0, 350.0, 100.0, 250.0, 150.0, 250.0]
    for entry in page["netlabels"]:
        if entry.get("primitiveId") == "MIDLABEL":
            entry["state"]["X"] = 150.0
            entry["state"]["Y"] = 250.0
    after_path = _write(tmp_path, _after_document(before=before), "after-input.json")
    return before, page, after_path


def _stub_plan(tmp_path, monkeypatch):
    from boardwise.engines import agentadjusted as aa
    from test_700v3_repose_live import EVIDENCE, LIVE_PINS, _plan, _write

    _before, page, after_path = _stub_case(tmp_path)
    work = aa.propose_agent_adjusted_move(
        EVIDENCE, ["R1"], 0, 0, "Move the stub label to clear space.",
        to_rotation=270.0,
        attachment_decisions={"MIDLABEL": "move-to", "VINFLAG": "keep"},
        after_input=str(after_path),
        attachment_targets={"MIDLABEL": (300.0, 250.0)},
    )
    work["wirePaths"] = {
        "v1": [[150, 400], [150, 450]],
        "m1": [[50, 400], [50, 250], [100, 250], [300, 250]],
    }
    work = _write(tmp_path, work, "move-to-work.json")
    code, bridge, out, json_out = _plan(
        tmp_path, monkeypatch, work, geometry=page, pins=LIVE_PINS,
    )
    assert code == 0, json_out.read_text(encoding="utf-8") if json_out.exists() else code
    plan = ChangePlan.load(out)
    op = plan.change.wire_ops[1]
    assert op.points_after == [(50.0, 400.0), (50.0, 250.0),
                               (100.0, 250.0), (300.0, 250.0)]
    attachment = plan.change.attachment_ops[0]
    assert attachment.action == "move-to" and attachment.to_at == (300.0, 250.0)
    aa.verify_after_proof(plan, json.loads(out.with_suffix(".after.json").read_text(encoding="utf-8")), out)
    return page, out


def _stub_after_page(before_page, plan_path):
    import copy
    page = copy.deepcopy(before_page)
    plan = ChangePlan.load(plan_path)
    removed = {op.primitive_id for op in plan.change.wire_ops}
    page["wires"] = [w for w in page["wires"] if w["primitiveId"] not in removed]
    for index, op in enumerate(plan.change.wire_ops):
        page["wires"].append({
            "primitiveId": f"new-{index}",
            "state": {"Line": [c for point in op.points_after for c in point],
                      "Net": op.net},
        })
    for entry in page["components"]:
        if entry["state"].get("Designator") == "R1":
            entry["state"]["Rotation"] = 90.0
    for entry in page["netlabels"]:
        if entry.get("primitiveId") == "MIDLABEL":
            entry["state"]["X"] = 300.0
            entry["state"]["Y"] = 250.0
    return page


def test_a_stub_label_move_to_proves_and_applies(monkeypatch, tmp_path):
    from test_700v3_repose_live import _apply, _writes

    before_page, plan_path = _stub_plan(tmp_path, monkeypatch)
    after_page = _stub_after_page(before_page, plan_path)
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan_path,
        before_page=before_page, after_page=after_page,
    )
    assert code == 0, report
    writes = _writes(bridge, "sch.modify_primitive")
    assert any(params.get("primitiveId") == "MIDLABEL"
               and params.get("x") == 300.0 and params.get("y") == 250.0
               for params in writes), writes
    assert report["verification"]["ok"] is True
    assert report["identity"]["differences"] == []
    assert [name for name, _params in bridge.writes].count("sch.doc.save") == 1


def test_a_stub_label_move_to_missing_proof_writes_nothing(monkeypatch, tmp_path):
    from test_700v3_repose_live import _apply

    before_page, plan_path = _stub_plan(tmp_path, monkeypatch)
    stripped = tmp_path / "without-proof.json"
    stripped.write_bytes(plan_path.read_bytes())
    code, bridge, _report = _apply(
        monkeypatch, tmp_path, stripped,
        before_page=before_page, after_page=_stub_after_page(before_page, plan_path),
    )
    assert code == 5
    assert bridge.writes == []


def test_a_stub_label_move_to_duplicate_is_not_saved(monkeypatch, tmp_path):
    import copy
    from test_700v3_repose_live import _apply

    before_page, plan_path = _stub_plan(tmp_path, monkeypatch)
    after_page = _stub_after_page(before_page, plan_path)
    duplicate = next(entry for entry in after_page["netlabels"]
                     if entry.get("primitiveId") == "MIDLABEL")
    extra = copy.deepcopy(duplicate)
    extra["primitiveId"] = "MIDLABEL-2"
    after_page["netlabels"].append(extra)
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan_path,
        before_page=before_page, after_page=after_page,
    )
    assert code != 0
    assert report["outcome"] != "applied"
    assert report["reason"] == "range_attachment_diff"
    assert "sch.doc.save" not in [name for name, _params in bridge.writes]


def test_a_stub_label_move_to_wrong_net_is_not_saved(monkeypatch, tmp_path):
    from test_700v3_repose_live import _apply

    before_page, plan_path = _stub_plan(tmp_path, monkeypatch)
    after_page = _stub_after_page(before_page, plan_path)
    for entry in after_page["netlabels"]:
        if entry.get("primitiveId") == "MIDLABEL":
            entry["state"]["Net"] = "WRONG"
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan_path,
        before_page=before_page, after_page=after_page,
    )
    assert code != 0
    assert report["verification"]["ok"] is False
    assert "sch.doc.save" not in [name for name, _params in bridge.writes]


def test_a_stub_label_move_to_missing_is_not_saved(monkeypatch, tmp_path):
    from test_700v3_repose_live import _apply

    before_page, plan_path = _stub_plan(tmp_path, monkeypatch)
    after_page = _stub_after_page(before_page, plan_path)
    after_page["netlabels"] = [entry for entry in after_page["netlabels"]
                               if entry.get("primitiveId") != "MIDLABEL"]
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan_path,
        before_page=before_page, after_page=after_page,
    )
    assert code != 0
    assert report["verification"]["ok"] is False
    assert "sch.doc.save" not in [name for name, _params in bridge.writes]
