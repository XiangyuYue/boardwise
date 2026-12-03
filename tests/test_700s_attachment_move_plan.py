"""700S1: the attachment list and the guarded wire plan for a group move.

700R gave the plan a **data contract** for a netlabel/netflag sitting on a wire a
move takes off (`PlanAttachmentOp`) and made `edit apply` refuse a non-empty list
before it opens the bridge. It gave nobody a producer: `moveblock.plan_wires`
still refused every wire carrying an attachment, and the P5 R8 probe that moved
the geometry behind the plan's back produced shorts and an undeclared T.

This slice produces the rows from a synthetic `sch.geometry`: the caller decides
each attachment's fate (`keep` / `move-with-group`) and never its coordinates.

The tests are the two shapes plus every named refusal, and one thing that must be
tested on `plan_wires` and not only on `plan_attachments`: **a hand-made,
surface-legal row list cannot skip the topology, identity or coverage checks** —
`plan_wires` re-derives the expected rows from the current geometry and compares
every field, so the other-pin / T / missing-`page_pins` refusals still fire.

Nothing here opens a bridge, a daemon or a page: the geometry is a dict, the pins
are a dict, and `edit apply` is exercised only for its pre-bridge refusal.
"""

from __future__ import annotations

import argparse
import json

import pytest

from boardwise import cli
from boardwise.core.changeplan import (
    ChangePlan,
    PlanAttachmentOp,
    PlanIsland,
    PlanMove,
    PlanSource,
    move_block_plan,
)
from boardwise.engines import moveblock as mb

FRAME = {"minX": 0, "minY": 0, "maxX": 1170, "maxY": 825}


# --------------------------------------------------------------------------
# fixtures: a `sch.geometry` dump in the measured shape
# --------------------------------------------------------------------------


def _page(*, parts=(), wires=(), netlabels=(), netflags=(), bboxes=None):
    """A page whose netlabels and netflags are named the way decisions name them."""
    return {
        "components": [
            {"primitiveId": f"p-{name}",
             "state": {"Designator": name, "X": x, "Y": y, "Rotation": 0.0,
                       "ComponentType": "part"}}
            for name, x, y in parts
        ] + [
            {"primitiveId": primitive_id,
             "state": {"ComponentType": "netflag", "X": x, "Y": y, "Rotation": rotation,
                       "Net": net, "Name": net}}
            for primitive_id, net, x, y, rotation in netflags
        ] + [
            {"primitiveId": "sheet-1",
             "state": {"ComponentType": "sheet", "Designator": "", "X": 0, "Y": 0}},
        ],
        "wires": [
            {"primitiveId": primitive_id,
             "state": {"Line": [c for pair in points for c in pair], "Net": net}}
            for primitive_id, net, points in wires
        ],
        "netlabels": [
            {"primitiveId": primitive_id,
             "state": {"Net": net, "X": x, "Y": y}}
            for primitive_id, net, x, y in netlabels
        ],
        "bboxes": {"sheet-1": FRAME, **(bboxes or {})},
        "meta": {"available": {"components": True, "wires": True, "bboxes": True}},
    }


def _refused(call, *fragments):
    with pytest.raises(mb.MoveRefused) as caught:
        call()
    text = str(caught.value)
    for fragment in fragments:
        assert fragment in text, text
    return text


# A keep page: R8.1 at (345,310), a straight boundary wire to (500,310), and a
# netlabel sitting exactly on that far endpoint.
def _keep_page():
    page = _page(
        parts=[("R8", 300.0, 300.0)],
        wires=[("w-stub", "N", [(345.0, 310.0), (500.0, 310.0)])],
        netlabels=[("lbl-1", "N", 500.0, 310.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0)}}
    return page, pins, mb.resolve_group(page, ["R8"], pins)


# A move page: the same stub, but the other end carries a local netflag and an
# unrelated part U9 stands well clear of the leg.
def _move_page():
    page = _page(
        parts=[("R8", 300.0, 300.0), ("U9", 900.0, 400.0)],
        wires=[("w-stub", "SIG", [(345.0, 310.0), (500.0, 310.0)])],
        netflags=[("flg-1", "SIG", 500.0, 310.0, 90.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0)}}
    page_pins = {"R8": {"1": (345.0, 310.0)}, "U9": {"1": (945.0, 400.0)}}
    return page, pins, page_pins, mb.resolve_group(page, ["R8"], pins)


# --------------------------------------------------------------------------
# 1. the two positive shapes
# --------------------------------------------------------------------------


def test_a_netlabel_at_the_far_endpoint_is_kept_and_the_redraw_lands_back_on_it():
    page, pins, group = _keep_page()
    ops = mb.plan_attachments(page, group, pins, 100.0, 0.0, {"lbl-1": "keep"})
    assert len(ops) == 1
    op = ops[0]
    assert op.primitive_id == "lbl-1" and op.wire_id == "w-stub"
    assert (op.kind, op.net, op.action) == ("netlabel", "N", "keep")
    assert op.from_at == (500.0, 310.0) and op.to_at == (500.0, 310.0), (
        "keep states from == to: the attachment does not move"
    )
    assert op.from_rotation == 0.0 and op.move_version == 1
    wires = mb.plan_wires(page, group, pins, 100.0, 0.0, attachment_ops=ops)
    assert len(wires) == 1
    after = wires[0].points_after
    assert after[0] == (445.0, 310.0), "the redraw starts at the moved pin"
    assert after[-1] == (500.0, 310.0), (
        "and ends on the attachment's fixed anchor, not on some other point"
    )


def test_a_netflag_at_the_far_endpoint_can_also_be_kept():
    page = _page(
        parts=[("R8", 300.0, 300.0)],
        wires=[("w-stub", "N", [(345.0, 310.0), (500.0, 310.0)])],
        netflags=[("flg-1", "N", 500.0, 310.0, 0.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0)}}
    group = mb.resolve_group(page, ["R8"], pins)
    ops = mb.plan_attachments(page, group, pins, 100.0, 0.0, {"flg-1": "keep"})
    wires = mb.plan_wires(page, group, pins, 100.0, 0.0, attachment_ops=ops)
    assert wires[0].points_after[-1] == (500.0, 310.0), (
        "the fixed flag is the legal wire endpoint, not an obstacle to route around"
    )


def test_a_local_netflag_moves_with_a_two_point_stub_and_keeps_its_net_and_pose():
    page, pins, page_pins, group = _move_page()
    ops = mb.plan_attachments(
        page, group, pins, 100.0, 50.0, {"flg-1": "move-with-group"},
        page_pins=page_pins,
    )
    assert len(ops) == 1
    op = ops[0]
    assert (op.kind, op.net, op.action) == ("netflag", "SIG", "move-with-group")
    assert op.from_at == (500.0, 310.0) and op.to_at == (600.0, 360.0), (
        "the attachment travels by exactly the group's delta"
    )
    assert op.from_rotation == 90.0, "and nothing re-orients it"
    wires = mb.plan_wires(
        page, group, pins, 100.0, 50.0,
        attachment_ops=ops, page_pins=page_pins,
    )
    assert len(wires) == 1
    assert wires[0].net == "SIG", "the redrawn conductor still carries the same net"
    assert wires[0].points_after == ((445.0, 360.0), (600.0, 360.0)), (
        "both stub ends are translated by the delta — not re-routed, not left behind"
    )


def test_ops_and_wires_enter_move_block_plan_and_round_trip_whole_plan_apply_refuses(
    tmp_path, monkeypatch, capsys
):
    """The positive rows are 700R rows, so they go into a plan and come back out.

    The last statement is the one that has not changed: apply still refuses the
    non-empty list before it opens anything, and that is the only execution claim
    this batch makes.
    """
    page = _page(
        parts=[("R8", 300.0, 300.0), ("U9", 900.0, 400.0)],
        wires=[
            ("w-keep", "A", [(345.0, 310.0), (500.0, 310.0)]),
            ("w-move", "B", [(345.0, 330.0), (500.0, 330.0)]),
        ],
        netlabels=[("lbl-a", "A", 500.0, 310.0)],
        netflags=[("flg-b", "B", 500.0, 330.0, 0.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0), "2": (345.0, 330.0)}}
    page_pins = {
        "R8": {"1": (345.0, 310.0), "2": (345.0, 330.0)},
        "U9": {"1": (945.0, 400.0)},
    }
    group = mb.resolve_group(page, ["R8"], pins)
    decisions = {"lbl-a": "keep", "flg-b": "move-with-group"}
    ops = mb.plan_attachments(
        page, group, pins, 100.0, 0.0, decisions, page_pins=page_pins,
    )
    assert [op.primitive_id for op in ops] == ["flg-b", "lbl-a"]
    wires = mb.plan_wires(
        page, group, pins, 100.0, 0.0,
        attachment_ops=ops, page_pins=page_pins,
    )
    assert len(wires) == 2
    assert [op.action for op in ops] == ["move-with-group", "keep"]
    plan = move_block_plan(
        PlanSource(input_sha256="a" * 64, page_uuid="page-1"),
        moves=[
            PlanMove(
                designator=part.designator, primitive_id=part.primitive_id,
                from_at=part.at, from_rotation=part.rotation,
                to_at=(part.x + 100.0, part.y),
            )
            for part in group
        ],
        wire_ops=[mb.wire_op_from(item) for item in wires],
        islands=[PlanIsland(pin="R8.1", mates=[]), PlanIsland(pin="R8.2", mates=[])],
        designators=["R8"],
        dx=100.0,
        dy=0.0,
        attachment_ops=ops,
    )
    payload = plan.to_jsonable()
    loaded = ChangePlan.from_jsonable(payload)
    assert loaded.change.attachment_ops == ops, (
        "the produced rows are the contract's rows, and they survive the round trip"
    )
    assert json.loads(json.dumps(payload)) == payload
    path = tmp_path / "move-plan.json"
    plan.dump(path)
    opened = []

    def _must_not_open(args):
        opened.append(args)
        raise AssertionError("_open_cli must not be called for attachmentOps")

    monkeypatch.setattr(cli, "_open_cli", _must_not_open)
    assert cli._cmd_edit_apply(argparse.Namespace(plan=str(path))) == 5
    assert opened == []
    err = capsys.readouterr().err
    for fragment in ("attachmentOps", "cannot execute", "nothing was opened"):
        assert fragment in err, err


# --------------------------------------------------------------------------
# 2. the named refusals of plan_attachments
# --------------------------------------------------------------------------


def test_a_missing_decision_is_refused_by_name():
    page, pins, group = _keep_page()
    _refused(
        lambda: mb.plan_attachments(page, group, pins, 100.0, 0.0, {}),
        "no decision", "lbl-1", "keep",
    )


def test_an_extra_decision_is_refused_by_name():
    _unused, pins, group = _keep_page()
    # The page carries w-stub with no attachment at all; the decision names one.
    bare = _page(
        parts=[("R8", 300.0, 300.0)],
        wires=[("w-stub", "N", [(345.0, 310.0), (500.0, 310.0)])],
    )
    _refused(
        lambda: mb.plan_attachments(bare, group, pins, 100.0, 0.0, {"lbl-1": "keep"}),
        "not an attachment on a wire this move takes off", "lbl-1",
    )


def test_an_unknown_action_is_refused_by_the_closed_vocabulary():
    page, pins, group = _keep_page()
    _refused(
        lambda: mb.plan_attachments(page, group, pins, 100.0, 0.0, {"lbl-1": "delete"}),
        "delete", "keep",
    )


def test_an_attachment_without_a_canvas_id_is_refused():
    page = _page(
        parts=[("R8", 300.0, 300.0)],
        wires=[("w-stub", "N", [(345.0, 310.0), (500.0, 310.0)])],
        netlabels=[("", "N", 500.0, 310.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0)}}
    group = mb.resolve_group(page, ["R8"], pins)
    _refused(
        lambda: mb.plan_attachments(page, group, pins, 100.0, 0.0, {}),
        "primitiveId", "netlabel",
    )


def test_an_attachment_without_a_net_name_is_refused():
    page = _page(
        parts=[("R8", 300.0, 300.0)],
        wires=[("w-stub", "N", [(345.0, 310.0), (500.0, 310.0)])],
        netlabels=[("lbl-1", "", 500.0, 310.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0)}}
    group = mb.resolve_group(page, ["R8"], pins)
    _refused(
        lambda: mb.plan_attachments(page, group, pins, 100.0, 0.0, {"lbl-1": "keep"}),
        "no net name", "lbl-1",
    )


def test_one_wire_with_two_attachments_is_refused():
    page = _page(
        parts=[("R8", 300.0, 300.0)],
        wires=[("w-stub", "N", [(345.0, 310.0), (500.0, 310.0)])],
        netlabels=[("lbl-1", "N", 500.0, 310.0)],
        netflags=[("flg-2", "N", 500.0, 310.0, 0.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0)}}
    group = mb.resolve_group(page, ["R8"], pins)
    _refused(
        lambda: mb.plan_attachments(
            page, group, pins, 100.0, 0.0,
            {"lbl-1": "keep", "flg-2": "move-with-group"},
            page_pins={"R8": {"1": (345.0, 310.0)}},
        ),
        "carries 2 attachments", "lbl-1", "flg-2",
    )


def test_an_internal_wire_carrying_an_attachment_is_refused():
    page = _page(
        parts=[("R8", 300.0, 300.0), ("U2", 600.0, 300.0)],
        wires=[("w-internal", "MID", [(345.0, 310.0), (345.0, 320.0), (555.0, 320.0)])],
        netlabels=[("lbl-mid", "MID", 345.0, 320.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0)}, "U2": {"1": (555.0, 320.0)}}
    group = mb.resolve_group(page, ["R8", "U2"], pins)
    _refused(
        lambda: mb.plan_attachments(page, group, pins, 100.0, 0.0, {"lbl-mid": "keep"}),
        "internal", "w-internal",
    )


def test_a_keep_attachment_away_from_the_far_endpoint_is_refused():
    """A bend is not the far endpoint, so a label on it cannot be kept in place."""
    page = _page(
        parts=[("R8", 300.0, 300.0)],
        wires=[("w-bent", "N", [(345.0, 310.0), (345.0, 320.0), (555.0, 320.0)])],
        netlabels=[("lbl-1", "N", 345.0, 320.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0)}}
    group = mb.resolve_group(page, ["R8"], pins)
    _refused(
        lambda: mb.plan_attachments(page, group, pins, 100.0, 0.0, {"lbl-1": "keep"}),
        "far endpoint", "lbl-1",
    )


def test_an_attachment_shared_by_two_wires_is_refused_as_ambiguous_identity():
    """The far endpoint is a junction: which wire carries the label is not decided."""
    page = _page(
        parts=[("R8", 300.0, 300.0)],
        wires=[
            ("w-stub", "N", [(345.0, 310.0), (500.0, 310.0)]),
            ("w-tail", "M", [(500.0, 310.0), (700.0, 310.0)]),
        ],
        netlabels=[("lbl-1", "N", 500.0, 310.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0)}}
    group = mb.resolve_group(page, ["R8"], pins)
    _refused(
        lambda: mb.plan_attachments(page, group, pins, 100.0, 0.0, {"lbl-1": "keep"}),
        "sits on 2 wires", "w-stub", "w-tail",
    )


def test_a_move_stub_with_a_bend_is_refused():
    page = _page(
        parts=[("R8", 300.0, 300.0)],
        wires=[("w-bent", "N", [(345.0, 310.0), (345.0, 320.0), (555.0, 320.0)])],
        netflags=[("flg-1", "N", 555.0, 320.0, 0.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0)}}
    group = mb.resolve_group(page, ["R8"], pins)
    _refused(
        lambda: mb.plan_attachments(
            page, group, pins, 100.0, 0.0, {"flg-1": "move-with-group"},
            page_pins={"R8": {"1": (345.0, 310.0)}},
        ),
        "恰好两点", "stub",
    )


def test_a_move_stub_with_a_repeated_point_is_refused():
    page = _page(
        parts=[("R8", 300.0, 300.0)],
        wires=[("w-zero", "N", [(345.0, 310.0), (345.0, 310.0)])],
        netflags=[("flg-1", "N", 345.0, 310.0, 0.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0)}}
    group = mb.resolve_group(page, ["R8"], pins)
    _refused(
        lambda: mb.plan_attachments(
            page, group, pins, 100.0, 0.0, {"flg-1": "move-with-group"},
            page_pins={"R8": {"1": (345.0, 310.0)}},
        ),
        "same point twice",
    )


def test_a_move_attachment_on_the_group_pin_end_is_refused():
    page = _page(
        parts=[("R8", 300.0, 300.0)],
        wires=[("w-stub", "N", [(345.0, 310.0), (500.0, 310.0)])],
        netflags=[("flg-1", "N", 345.0, 310.0, 0.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0)}}
    group = mb.resolve_group(page, ["R8"], pins)
    _refused(
        lambda: mb.plan_attachments(
            page, group, pins, 100.0, 0.0, {"flg-1": "move-with-group"},
            page_pins={"R8": {"1": (345.0, 310.0)}},
        ),
        "另一端", "flg-1",
    )


def test_a_second_pin_on_the_stub_is_refused_by_name():
    page = _page(
        parts=[("R8", 300.0, 300.0), ("U9", 400.0, 250.0)],
        wires=[("w-stub", "SIG", [(345.0, 310.0), (500.0, 310.0)])],
        netflags=[("flg-1", "SIG", 500.0, 310.0, 0.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0)}}
    page_pins = {"R8": {"1": (345.0, 310.0)}, "U9": {"3": (420.0, 310.0)}}
    group = mb.resolve_group(page, ["R8"], pins)
    _refused(
        lambda: mb.plan_attachments(
            page, group, pins, 100.0, 0.0, {"flg-1": "move-with-group"},
            page_pins=page_pins,
        ),
        "other things on it", "U9.3",
    )


def test_page_pins_must_cover_every_ordinary_part():
    page, pins, page_pins, group = _move_page()
    _refused(
        lambda: mb.plan_attachments(
            page, group, pins, 100.0, 0.0, {"flg-1": "move-with-group"},
            page_pins={"R8": page_pins["R8"]},
        ),
        "missing the pin data", "U9",
    )


def test_move_with_group_without_page_pins_is_refused():
    page, pins, _page_pins, group = _move_page()
    _refused(
        lambda: mb.plan_attachments(
            page, group, pins, 100.0, 0.0, {"flg-1": "move-with-group"},
        ),
        "needs page_pins",
    )


def test_without_ops_a_label_on_a_boundary_wire_keeps_the_old_refusal():
    """The 037 path is unchanged: no ops means the attachment is still a refusal."""
    page, pins, group = _keep_page()
    _refused(
        lambda: mb.plan_wires(page, group, pins, 100.0, 0.0),
        "netlabel", "v1 一律拒绝",
    )


def test_an_unknown_component_on_a_decided_wire_keeps_the_old_refusal():
    """A decided label does not launder another part's origin sitting on the wire."""
    page = _page(
        parts=[("R8", 300.0, 300.0), ("U9", 500.0, 310.0)],
        wires=[("w-stub", "N", [(345.0, 310.0), (500.0, 310.0)])],
        netlabels=[("lbl-1", "N", 500.0, 310.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0)}}
    group = mb.resolve_group(page, ["R8"], pins)
    ops = mb.plan_attachments(page, group, pins, 100.0, 0.0, {"lbl-1": "keep"})
    _refused(
        lambda: mb.plan_wires(page, group, pins, 100.0, 0.0, attachment_ops=ops),
        "non-group attachment", "part U9",
    )


# --------------------------------------------------------------------------
# 3. a hand-made row list cannot skip the guards (the P5 lesson)
# --------------------------------------------------------------------------


def _hand_made(**overrides):
    """A row that *looks* like the contract allows it — no plan_attachments ran."""
    fields = dict(
        primitive_id="flg-1", wire_id="w-stub", kind="netflag", net="SIG",
        action="move-with-group", from_at=(500.0, 310.0), from_rotation=0.0,
        to_at=(600.0, 310.0),
    )
    fields.update(overrides)
    return PlanAttachmentOp(**fields)


def test_a_hand_made_row_cannot_skip_the_other_pin_check():
    page = _page(
        parts=[("R8", 300.0, 300.0), ("U9", 400.0, 250.0)],
        wires=[("w-stub", "SIG", [(345.0, 310.0), (500.0, 310.0)])],
        netflags=[("flg-1", "SIG", 500.0, 310.0, 0.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0)}}
    page_pins = {"R8": {"1": (345.0, 310.0)}, "U9": {"3": (420.0, 310.0)}}
    group = mb.resolve_group(page, ["R8"], pins)
    _refused(
        lambda: mb.plan_wires(
            page, group, pins, 100.0, 0.0,
            attachment_ops=[_hand_made()], page_pins=page_pins,
        ),
        "other things on it", "U9.3",
    )


def test_a_hand_made_row_cannot_skip_the_stub_shape_check():
    page = _page(
        parts=[("R8", 300.0, 300.0)],
        wires=[("w-bent", "SIG", [(345.0, 310.0), (345.0, 320.0), (555.0, 320.0)])],
        netflags=[("flg-1", "SIG", 555.0, 320.0, 0.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0)}}
    group = mb.resolve_group(page, ["R8"], pins)
    _refused(
        lambda: mb.plan_wires(
            page, group, pins, 100.0, 0.0,
            attachment_ops=[_hand_made(wire_id="w-bent", from_at=(555.0, 320.0),
                                        to_at=(655.0, 320.0))],
            page_pins={"R8": {"1": (345.0, 310.0)}},
        ),
        "恰好两点", "stub",
    )


def test_a_hand_made_row_cannot_skip_the_page_pins_coverage_check():
    page, pins, _page_pins, group = _move_page()
    _refused(
        lambda: mb.plan_wires(
            page, group, pins, 100.0, 50.0, attachment_ops=[_hand_made()],
        ),
        "needs page_pins",
    )


def test_a_hand_made_row_cannot_move_the_attachment_anywhere_but_by_the_delta():
    page, pins, page_pins, group = _move_page()
    _refused(
        lambda: mb.plan_wires(
            page, group, pins, 100.0, 50.0,
            attachment_ops=[_hand_made(to_at=(555.0, 315.0), from_rotation=90.0)],
            page_pins=page_pins,
        ),
        "to_at",
    )


def test_a_hand_made_row_list_that_omits_an_attachment_is_refused():
    page = _page(
        parts=[("R8", 300.0, 300.0)],
        wires=[("w-stub", "N", [(345.0, 310.0), (500.0, 310.0)])],
        netlabels=[("lbl-1", "N", 500.0, 310.0)],
        netflags=[("flg-2", "N", 500.0, 310.0, 0.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0)}}
    group = mb.resolve_group(page, ["R8"], pins)
    _refused(
        lambda: mb.plan_wires(
            page, group, pins, 100.0, 0.0,
            attachment_ops=[_hand_made(
                primitive_id="lbl-1", kind="netlabel", net="N", action="keep",
                from_at=(500.0, 310.0), to_at=(500.0, 310.0),
            )],
            page_pins={"R8": {"1": (345.0, 310.0)}},
        ),
        "no decision", "flg-2",
    )


def test_a_hand_made_keep_row_on_an_internal_wire_is_refused():
    page = _page(
        parts=[("R8", 300.0, 300.0), ("U2", 600.0, 300.0)],
        wires=[("w-internal", "MID", [(345.0, 310.0), (345.0, 320.0), (555.0, 320.0)])],
        netlabels=[("lbl-mid", "MID", 345.0, 320.0)],
    )
    pins = {"R8": {"1": (345.0, 310.0)}, "U2": {"1": (555.0, 320.0)}}
    group = mb.resolve_group(page, ["R8", "U2"], pins)
    _refused(
        lambda: mb.plan_wires(
            page, group, pins, 100.0, 0.0,
            attachment_ops=[_hand_made(
                primitive_id="lbl-mid", wire_id="w-internal", kind="netlabel",
                net="MID", action="keep",
                from_at=(345.0, 320.0), to_at=(345.0, 320.0),
            )],
        ),
        "internal", "w-internal",
    )


def test_a_hand_made_row_cannot_use_a_float_contract_version():
    page, pins, page_pins, group = _move_page()
    _refused(
        lambda: mb.plan_wires(
            page, group, pins, 100.0, 50.0,
            attachment_ops=[_hand_made(
                from_rotation=90.0, to_at=(600.0, 360.0), move_version=1.0,
            )],
            page_pins=page_pins,
        ),
        "moveVersion", "integer 1",
    )


def test_a_hand_made_row_cannot_use_empty_page_pin_coverage():
    page, pins, page_pins, group = _move_page()
    page_pins["U9"] = {}
    _refused(
        lambda: mb.plan_wires(
            page, group, pins, 100.0, 50.0,
            attachment_ops=[_hand_made(from_rotation=90.0, to_at=(600.0, 360.0))],
            page_pins=page_pins,
        ),
        "missing the pin data", "U9",
    )
