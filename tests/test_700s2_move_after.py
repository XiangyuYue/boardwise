"""700S2B: projecting a move-block ChangePlan onto a LayoutPlan, and reviewing it.

The layer this batch adds is a *projection*, not a second model: every after
coordinate comes from a plan row that is checked field by field against the
before plan, every identity the plan does not account for is a named refusal,
and the review reads the picture with the existing offline instruments
(`derive_netlist`, `readability.check`, 700S2A's `collinear_wire_overlaps`).

The fixture is the 053b double-resistor divider, imported rather than copied
(the profile, the CircuitSpec and the PresentationSpec are the ones that checker
was pinned against).  Geometry per the independently verified probe:

* R1 at (100, 400), R2 at (100, 200), both vertical resistors;
* VIN: a local stub (100,450) -> (150,450) with the VIN flag at its far end;
* MID: (100,350) -> (100,250), with the fixed label at (100,250) (R2.1's tip);
* GND: (100,150) -> (100,100) with the GND flag at the far end;
* R1's reference/value texts carry both a box and an x/y anchor.

Moving R1 by (150, 0): the VIN stub and its flag travel together
(move-with-group), the MID label stays and the wire is redrawn
(250,350)->(250,250)->(100,250) - the last horizontal run (150) is longer than
the vertical one (100), so the host prints a horizontal name row.
"""

from __future__ import annotations

import pytest

from boardwise.core.changeplan import (
    ChangePlan,
    PlanAttachmentOp,
    PlanMove,
    PlanSource,
    PlanWireOp,
    move_block_plan,
)
from boardwise.core.circuitspec import SpecNoConnect
from boardwise.core.layoutplan import (
    EVIDENCE_VERDICT_NOT_RUN,
    ROUTE_AGENT_ADJUSTED,
    LayoutJunction,
    LayoutLabel,
    LayoutPart,
    LayoutPlan,
    LayoutPowerSymbol,
    LayoutSegment,
    LayoutSource,
    LayoutText,
)
from boardwise.engines import moveblock as mb
from boardwise.engines import readability
from boardwise.engines.readability import KIND_COLLINEAR_WIRE_OVERLAP, KIND_NC_PIN_CONNECTED

from test_053b_readability import (
    HASH,
    PAGE,
    RESISTOR,
    _circuit,
    _presentation,
    _resistor_profile,
)

PROFILES = {RESISTOR: _resistor_profile()}

WIRE_INDICES = {"v1": 0, "m1": 1}
LABEL_INDICES = {"MIDLABEL": 0}
FLAG_INDICES = {"VINFLAG": 0}
PIN_TIPS = {"R1": {"1": (100.0, 450.0), "2": (100.0, 350.0)}}


# --------------------------------------------------------------- the fixture


def _before(*, mid_label: bool = True) -> LayoutPlan:
    """The divider the projection starts from (without a label when asked)."""
    return LayoutPlan(
        source=LayoutSource(circuit_sha256=HASH, presentation_sha256=HASH),
        parts=[
            LayoutPart(
                part_id="R1", symbol_ref=RESISTOR, symbol_hash=HASH,
                x=100.0, y=400.0, rotation=0.0, reference="R1",
            ),
            LayoutPart(
                part_id="R2", symbol_ref=RESISTOR, symbol_hash=HASH,
                x=100.0, y=200.0, rotation=0.0, reference="R2",
            ),
        ],
        segments=[
            LayoutSegment(net="VIN", points=[(100.0, 450.0), (150.0, 450.0)]),
            LayoutSegment(net="MID", points=[(100.0, 350.0), (100.0, 250.0)]),
            LayoutSegment(net="GND", points=[(100.0, 150.0), (100.0, 100.0)]),
        ],
        junctions=[],
        labels=(
            [LayoutLabel(
                net="MID", text="MID", x=100.0, y=250.0,
                bbox=(100.0, 250.0, 130.0, 268.0),
            )] if mid_label else []
        ),
        power_symbols=[
            LayoutPowerSymbol(
                symbol_ref="PWR-VIN", symbol_hash=HASH, net="VIN",
                x=150.0, y=450.0, rotation=0.0,
            ),
            LayoutPowerSymbol(
                symbol_ref="PWR-GND", symbol_hash=HASH, net="GND",
                x=100.0, y=100.0, rotation=0.0,
            ),
        ],
        texts=[
            LayoutText(
                kind="reference", text="R1", part_id="R1",
                x=130.0, y=470.0, bbox=(120.0, 460.0, 140.0, 480.0),
            ),
            LayoutText(
                kind="value", text="10k", part_id="R1",
                x=130.0, y=410.0, bbox=(115.0, 405.0, 145.0, 415.0),
            ),
            LayoutText(
                kind="reference", text="R2", part_id="R2",
                x=130.0, y=235.0, bbox=(120.0, 228.0, 140.0, 242.0),
            ),
        ],
    )


def _keep_plan(
    *,
    dx: float = 150.0,
    dy: float = 0.0,
    vin_wire: bool = True,
    vin_op: bool = True,
    mid_wire: bool = True,
    mid_label_op: bool = True,
) -> ChangePlan:
    """R1 moves; VIN stub+flag travel, MID label stays, MID wire is redrawn."""
    moves = [PlanMove(
        designator="R1", from_at=(100.0, 400.0), from_rotation=0.0,
        to_at=(100.0 + dx, 400.0 + dy),
    )]
    wire_ops: list[PlanWireOp] = []
    attachment_ops: list[PlanAttachmentOp] = []
    if vin_wire:
        wire_ops.append(PlanWireOp(
            primitive_id="v1", kind="redraw", net="VIN",
            points_before=[(100.0, 450.0), (150.0, 450.0)],
            points_after=[(100.0 + dx, 450.0 + dy), (150.0 + dx, 450.0 + dy)],
        ))
    if mid_wire:
        wire_ops.append(PlanWireOp(
            primitive_id="m1", kind="redraw", net="MID",
            points_before=[(100.0, 350.0), (100.0, 250.0)],
            points_after=[
                (100.0 + dx, 350.0 + dy), (100.0 + dx, 250.0 + dy), (100.0, 250.0),
            ],
        ))
    if vin_op:
        attachment_ops.append(PlanAttachmentOp(
            primitive_id="VINFLAG", wire_id="v1", kind="netflag", net="VIN",
            action="move-with-group",
            from_at=(150.0, 450.0), from_rotation=0.0,
            to_at=(150.0 + dx, 450.0 + dy),
        ))
    if mid_label_op:
        attachment_ops.append(PlanAttachmentOp(
            primitive_id="MIDLABEL", wire_id="m1", kind="netlabel", net="MID",
            action="keep",
            from_at=(100.0, 250.0), from_rotation=0.0, to_at=(100.0, 250.0),
        ))
    return move_block_plan(
        PlanSource(), moves=moves, wire_ops=wire_ops, islands=[],
        designators=["R1"], dx=dx, dy=dy, attachment_ops=attachment_ops,
    )


def _apply(before: LayoutPlan, plan, **overrides) -> LayoutPlan:
    params = {
        "wire_indices": dict(WIRE_INDICES),
        "pin_tips": {key: dict(value) for key, value in PIN_TIPS.items()},
        "label_indices": dict(LABEL_INDICES),
        "flag_indices": dict(FLAG_INDICES),
    }
    params.update(overrides)
    return mb.layout_after_move(before, plan, **params)


def _review(before: LayoutPlan, after: LayoutPlan, *, circuit=None):
    return mb.review_move_after(
        before, after, circuit or _circuit(), _presentation(), PROFILES,
        page_box=PAGE,
    )


def _refused(call, *fragments: str) -> None:
    with pytest.raises(mb.MoveRefused) as caught:
        call()
    message = str(caught.value)
    for fragment in fragments:
        assert fragment in message, message


# ----------------------------------------------------------- the fixture gate


def test_the_fixture_has_no_collinear_overlap_before_anything_moves():
    # The before page is the starting state, not the thing reviewed: its MID
    # carrier is vertical, and the after route deliberately gives the name a
    # longer horizontal run. Only the 700S2A gate is asserted here;
    # review_move_after judges the after plan.
    assert readability.collinear_wire_overlaps(_before()) == []


# ---------------------------------------------------------------- positives


def test_keep_projects_the_move_and_the_fixed_mid_label_and_review_is_ok():
    before = _before()
    snapshot = before.to_jsonable()
    digest = before.geometry_sha256()

    after = _apply(before, _keep_plan())

    # before is read, not written
    assert before.to_jsonable() == snapshot
    assert before.geometry_sha256() == digest
    assert after is not before

    r1 = next(item for item in after.parts if item.part_id == "R1")
    assert (r1.x, r1.y) == (250.0, 400.0)
    assert r1.rotation == 0.0
    assert after.segments[0].points == [(250.0, 450.0), (300.0, 450.0)]
    assert after.segments[1].points == [(250.0, 350.0), (250.0, 250.0), (100.0, 250.0)]
    # the fixed label is untouched
    assert (after.labels[0].x, after.labels[0].y) == (100.0, 250.0)
    assert after.labels[0].bbox == (100.0, 250.0, 130.0, 268.0)
    # the local flag travelled with its stub, same net and pose
    assert (after.power_symbols[0].x, after.power_symbols[0].y) == (300.0, 450.0)
    assert after.power_symbols[0].net == "VIN"
    assert after.power_symbols[0].rotation == 0.0
    # part-owned text moved with the same delta
    assert after.texts[0].bbox == (270.0, 460.0, 290.0, 480.0)
    assert (after.texts[0].x, after.texts[0].y) == (280.0, 470.0)
    assert after.texts[1].bbox == (265.0, 405.0, 295.0, 415.0)

    assert after.route == ROUTE_AGENT_ADJUSTED
    assert after.route_declared is True
    assert after.evidence.checked is False
    assert after.evidence.verdict == EVIDENCE_VERDICT_NOT_RUN

    review = _review(before, after)
    assert review.identity_differences == ()
    assert review.check.ok, [item.render() for item in review.check.hard_violations]
    assert review.ok is True
    assert review.plan is not after
    assert review.plan.evidence.checker == mb.MOVE_AFTER_CHECKER
    assert "move-after" in review.plan.evidence.checker
    assert review.plan.evidence.hard_violations == []
    assert review.plan.geometry_sha256() == after.geometry_sha256()
    # after itself was not mutated by the review
    assert after.evidence.verdict == EVIDENCE_VERDICT_NOT_RUN


def test_move_with_group_flag_positive_keeps_partition_and_wired_state():
    """The probe-verified move-flag shape: VIN stub+flag travel, MID is redrawn."""
    before = _before(mid_label=False)
    plan = _keep_plan(dx=100.0, mid_label_op=False)
    after = _apply(before, plan, label_indices={})

    assert after.parts[0].x == 200.0
    assert after.power_symbols[0].x == 250.0
    assert after.power_symbols[0].net == "VIN"
    assert after.segments[1].points == [
        (200.0, 350.0), (200.0, 250.0), (100.0, 250.0),
    ]
    review = _review(before, after)
    assert review.identity_differences == ()
    assert review.check.ok, [item.render() for item in review.check.hard_violations]
    assert review.ok is True


# --------------------------------------------------------------- refusals


def test_a_wire_with_no_explicit_index_is_refused():
    _refused(
        lambda: _apply(_before(), _keep_plan(), wire_indices={"v1": 0}),
        "m1", "no index",
    )


def test_a_duplicate_wire_index_is_refused():
    _refused(
        lambda: _apply(_before(), _keep_plan(), wire_indices={"v1": 0, "m1": 0}),
        "both", "to index 0",
    )


def test_an_out_of_range_index_is_refused():
    _refused(
        lambda: _apply(_before(), _keep_plan(), wire_indices={"v1": 0, "m1": 99}),
        "outside",
    )


def test_an_extra_mapping_is_refused():
    _refused(
        lambda: _apply(
            _before(), _keep_plan(),
            wire_indices={"v1": 0, "m1": 1, "ghost": 2},
        ),
        "ghost", "no wireOp uses",
    )


def test_a_stale_part_pose_is_refused():
    plan = _keep_plan()
    plan.change.moves[0].from_at = (105.0, 400.0)
    _refused(lambda: _apply(_before(), plan), "stale part pose")


def test_a_stale_part_rotation_is_refused():
    plan = _keep_plan()
    plan.change.moves[0].from_rotation = 90.0
    _refused(lambda: _apply(_before(), plan), "stale part pose", "re-orient")


def test_stale_ordered_wire_points_are_refused():
    before = _before()
    before.segments[1].points = [(100.0, 350.0), (100.0, 300.0), (100.0, 250.0)]
    plan = _keep_plan()
    # A whole two-point wire may be reported reversed on V4. Three-point
    # reordering is still a stale path, and is what this negative control pins.
    plan.change.wire_ops[1].points_before = [
        (100.0, 250.0), (100.0, 300.0), (100.0, 350.0),
    ]
    _refused(lambda: _apply(before, plan), "stale wire points", "ordered")


def test_a_stale_wire_net_is_refused():
    plan = _keep_plan()
    plan.change.wire_ops[1].net = "GND"
    _refused(lambda: _apply(_before(), plan), "stale wire")


def test_a_junction_without_an_after_proof_is_refused():
    """700AL did not blanket-allow tees: this one has no matching after T."""
    before = _before()
    before.junctions.append(LayoutJunction(net="MID", x=100.0, y=300.0))
    _refused(
        lambda: _apply(before, _keep_plan()),
        "junctions[0]", "唯一重证",
    )


def test_a_stale_attachment_anchor_is_refused():
    plan = _keep_plan()
    plan.change.attachment_ops[1].from_at = (110.0, 250.0)
    _refused(lambda: _apply(_before(), plan), "stale attachment anchor")


def test_a_stale_attachment_rotation_is_refused():
    plan = _keep_plan()
    plan.change.attachment_ops[1].from_rotation = 90.0
    _refused(lambda: _apply(_before(), plan), "stale attachment rotation")


def test_an_attachment_of_the_wrong_kind_is_refused():
    plan = _keep_plan()
    plan.change.attachment_ops[0].kind = "netlabel"
    _refused(
        lambda: _apply(
            _before(), plan, label_indices={}, flag_indices={"VINFLAG": 0},
        ),
        "wrong kind",
    )


def test_a_moved_part_text_without_an_anchor_is_refused():
    before = _before()
    before.texts[0].x = None
    before.texts[0].y = None
    _refused(lambda: _apply(before, _keep_plan()), "no x/y anchor")


def test_a_moved_parts_label_without_an_op_is_refused():
    before = _before()
    before.labels[0].part_id = "R1"
    _refused(
        lambda: _apply(
            before, _keep_plan(mid_label_op=False),
            label_indices={},
        ),
        "留下孤儿名字", "no attachment op",
    )


def test_pin_tips_must_cover_every_moved_part():
    _refused(
        lambda: _apply(_before(), _keep_plan(), pin_tips={}),
        "pin_tips does not cover",
    )


def test_an_unaccounted_label_on_an_affected_wire_is_refused():
    _refused(
        lambda: _apply(_before(), _keep_plan(mid_label_op=False), label_indices={}),
        "labels[0]", "affected wire", "全覆盖",
    )


def test_an_unaccounted_flag_on_an_affected_wire_is_refused():
    _refused(
        lambda: _apply(_before(), _keep_plan(vin_op=False), flag_indices={}),
        "powerSymbols[0]", "affected wire", "全覆盖",
    )


def test_a_direct_flag_on_a_moved_pin_without_an_op_is_refused():
    before = _before()
    before.segments = [seg for seg in before.segments if seg.net != "VIN"]
    before.power_symbols[0].x = 100.0
    before.power_symbols[0].y = 450.0
    plan = _keep_plan(vin_wire=False, vin_op=False)
    _refused(
        lambda: _apply(
            before, plan, wire_indices={"m1": 0}, flag_indices={},
        ),
        "direct pin attachment", "powerSymbols[0]",
    )


def test_a_direct_label_with_no_part_id_on_a_moved_pin_is_still_refused():
    before = _before()
    before.labels.append(LayoutLabel(
        net="MID", text="MID", x=100.0, y=350.0,
        bbox=(100.0, 350.0, 130.0, 368.0), part_id="",
    ))
    _refused(
        lambda: _apply(before, _keep_plan()),
        "direct pin attachment", "labels[1]",
    )


# ------------------------------------------------------------- negative controls


def test_an_nc_pin_wired_by_the_drawing_is_caught():
    before = _before()
    after = _apply(before, _keep_plan())
    circuit = _circuit(nc=[SpecNoConnect(pin="R1.2", provenance="engineer_confirmed")])
    review = _review(before, after, circuit=circuit)
    kinds = [item.kind for item in review.check.hard_violations]
    assert KIND_NC_PIN_CONNECTED in kinds
    assert review.ok is False


def test_a_wire_left_behind_reports_a_wired_to_unwired_difference():
    before = _before()
    after = _apply(
        before,
        _keep_plan(vin_wire=False, vin_op=False),
        wire_indices={"m1": 1},
        flag_indices={},
    )
    review = _review(before, after)
    assert any("R1.1" in line and "unwired" in line for line in review.identity_differences)
    assert review.ok is False


def test_text_left_behind_is_reported_even_when_the_netlist_is_identical():
    before = _before()
    after = _apply(before, _keep_plan())
    after.texts[0].bbox = before.texts[0].bbox
    after.texts[0].x = before.texts[0].x
    after.texts[0].y = before.texts[0].y
    review = _review(before, after)
    assert any("did not follow" in line for line in review.identity_differences)
    assert review.ok is False


def test_a_180_degree_collinear_overlap_is_caught_by_the_extra_gate():
    before = _before()
    after = _apply(before, _keep_plan())
    after.segments.append(
        LayoutSegment(net="VIN", points=[(250.0, 450.0), (300.0, 450.0)])
    )
    assert readability.collinear_wire_overlaps(after)
    review = _review(before, after)
    kinds = [item.kind for item in review.check.hard_violations]
    assert KIND_COLLINEAR_WIRE_OVERLAP in kinds
    assert review.identity_differences == ()
    assert review.ok is False


def test_a_ninety_degree_crossing_is_not_a_collinear_overlap():
    before = _before()
    after = _apply(before, _keep_plan())
    after.segments.append(
        LayoutSegment(net="SIG", points=[(175.0, 200.0), (175.0, 300.0)])
    )
    assert readability.collinear_wire_overlaps(after) == []
    review = _review(before, after)
    kinds = [item.kind for item in review.check.hard_violations]
    assert KIND_COLLINEAR_WIRE_OVERLAP not in kinds


def test_a_label_left_off_its_carrier_is_a_hard_after_violation():
    before = _before()
    after = _apply(before, _keep_plan())
    after.labels[0].x = 110.0
    after.labels[0].y = 260.0
    review = _review(before, after)
    kinds = [item.kind for item in review.check.hard_violations]
    assert readability.KIND_NATIVE_LABEL_OFF_CARRIER in kinds
    assert review.ok is False


def test_a_non_move_block_plan_is_refused():
    from test_053b_readability import _case

    other = _case().plan
    _refused(
        lambda: mb.layout_after_move(
            _before(), other, wire_indices={}, pin_tips={},
        ),
        "must be a ChangePlan",
    )
