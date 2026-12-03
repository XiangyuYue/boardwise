"""700V2: the offline LayoutPlan after-proof actually projects a v2 rotation.

The contract this file pins (all through production entry points, never a
private re-implementation):

* a v2 row rotates every pin about the part origin by ``to_rotation -
  from_rotation`` (file CCW, via ``core.geometry.transform_point``) and only
  then adds the row's delta — 0→90, 90→0 and 90→270 are asserted by value so a
  sign flip or a 90/270 swap cannot pass;
* ``plan_wires`` starts from the **rotated** pin and no longer treats the old
  group origin/pin as the new position;
* ``check_target_free`` judges the rotated **body/bbox**, not just the origin;
* ``layout_after_move`` writes ``part.rotation`` and reposes part-owned text
  anchors/boxes with the same rigid transform; ``_text_differences`` compares
  against that transform instead of a bare dx/dy;
* v2 ``plan_attachments`` accepts ``keep`` only and refuses ``move-with-group``
  even when the caller bypasses the ChangePlan reader;
* mirrored parts, a missing text anchor, a wrong version/target angle, a
  multi-part plan, direct pin attachments and a junction on an affected wire
  are named refusals;
* a v1 row on the same input keeps its geometry byte for byte.

The first red run on the unmodified tree is evidence for the causal hunks: the
``layout_after_move`` positive cases fail on geometry (rotation/text/pins), not
on a missing constructor field.
"""

from __future__ import annotations

import copy

import pytest

from boardwise.core.changeplan import (
    ChangePlan,
    PlanAttachmentOp,
    PlanIsland,
    PlanMove,
    PlanSource,
    PlanWireOp,
    move_block_plan,
)
from boardwise.core.layoutplan import LayoutPlan
from boardwise.engines import agentadjusted as aa
from boardwise.engines import moveblock as mb
from boardwise.engines import readability

from test_053b_readability import HASH, PAGE, _circuit, _presentation
from test_700s2_move_after import (
    FLAG_INDICES,
    LABEL_INDICES,
    PROFILES,
    WIRE_INDICES,
    _keep_plan,
)

PROFILE = next(iter(PROFILES.values()))

#: R1 at (250, 400) with a vertical two-pin resistor profile: pin 1 is the
#: upper tip (0, +50), pin 2 the lower one. Rotating the part CCW by 90° puts
#: pin 1 at (200, 400) and pin 2 at (300, 400) — the asymmetric fact every
#: positive below leans on. The x offset keeps the redrawn name carriers
#: horizontal (a quarter-turned name row would be a readability finding of its
#: own and would hide the pin judgement).
PINS_0 = {"R1": {"1": (250.0, 450.0), "2": (250.0, 350.0)}}
PINS_90 = {"R1": {"1": (200.0, 400.0), "2": (300.0, 400.0)}}


# --------------------------------------------------------------------- fixtures


def _before() -> LayoutPlan:
    from boardwise.core.layoutplan import (
        LayoutLabel,
        LayoutPart,
        LayoutPlan,
        LayoutPowerSymbol,
        LayoutSegment,
        LayoutSource,
        LayoutText,
    )

    return LayoutPlan(
        source=LayoutSource(circuit_sha256=HASH, presentation_sha256=HASH),
        parts=[
            LayoutPart(
                part_id="R1", symbol_ref="R-VERT", symbol_hash=HASH,
                x=250.0, y=400.0, rotation=0.0, reference="R1",
            ),
            LayoutPart(
                part_id="R2", symbol_ref="R-VERT", symbol_hash=HASH,
                x=100.0, y=200.0, rotation=0.0, reference="R2",
            ),
        ],
        segments=[
            LayoutSegment(net="VIN", points=[(250.0, 450.0), (300.0, 450.0)]),
            LayoutSegment(net="MID", points=[
                (250.0, 350.0), (250.0, 250.0), (100.0, 250.0),
            ]),
            LayoutSegment(net="GND", points=[(100.0, 150.0), (100.0, 100.0)]),
        ],
        junctions=[],
        labels=[LayoutLabel(
            net="MID", text="MID", x=100.0, y=250.0,
            bbox=(100.0, 250.0, 130.0, 268.0),
        )],
        power_symbols=[
            LayoutPowerSymbol(
                symbol_ref="PWR-VIN", symbol_hash=HASH, net="VIN",
                x=300.0, y=450.0, rotation=0.0,
            ),
            LayoutPowerSymbol(
                symbol_ref="PWR-GND", symbol_hash=HASH, net="GND",
                x=100.0, y=100.0, rotation=0.0,
            ),
        ],
        texts=[
            LayoutText(
                kind="reference", text="R1", part_id="R1",
                x=280.0, y=470.0, bbox=(270.0, 460.0, 290.0, 480.0),
            ),
            LayoutText(
                kind="value", text="10k", part_id="R1",
                x=280.0, y=410.0, bbox=(265.0, 405.0, 295.0, 415.0),
            ),
            LayoutText(
                kind="reference", text="R2", part_id="R2",
                x=130.0, y=235.0, bbox=(120.0, 228.0, 140.0, 242.0),
            ),
        ],
    )


def _before_rotated() -> LayoutPlan:
    """The same divider with R1 already at 90° (the 90→0 / 90→270 start)."""
    before = _before()
    r1 = before.parts[0]
    r1.rotation = 90.0
    before.segments[0].points = [(200.0, 400.0), (200.0, 450.0), (300.0, 450.0)]
    before.segments[1].points = [(300.0, 400.0), (300.0, 250.0), (100.0, 250.0)]
    before.texts[0].x, before.texts[0].y = 180.0, 430.0
    before.texts[0].bbox = (170.0, 420.0, 190.0, 440.0)
    before.texts[1].x, before.texts[1].y = 240.0, 430.0
    before.texts[1].bbox = (235.0, 415.0, 245.0, 445.0)
    return before


def _wire_ops_90() -> list[PlanWireOp]:
    return [
        PlanWireOp(
            primitive_id="v1", kind="redraw", net="VIN",
            points_before=[(250.0, 450.0), (300.0, 450.0)],
            points_after=[(200.0, 400.0), (200.0, 450.0), (300.0, 450.0)],
        ),
        PlanWireOp(
            primitive_id="m1", kind="redraw", net="MID",
            points_before=[
                (250.0, 350.0), (250.0, 250.0), (100.0, 250.0),
            ],
            points_after=[(300.0, 400.0), (300.0, 250.0), (100.0, 250.0)],
        ),
    ]


def _wire_ops_back() -> list[PlanWireOp]:
    return [
        PlanWireOp(
            primitive_id="v1", kind="redraw", net="VIN",
            points_before=[(200.0, 400.0), (200.0, 450.0), (300.0, 450.0)],
            points_after=[(250.0, 450.0), (300.0, 450.0)],
        ),
        PlanWireOp(
            primitive_id="m1", kind="redraw", net="MID",
            points_before=[(300.0, 400.0), (300.0, 250.0), (100.0, 250.0)],
            points_after=[
                (250.0, 350.0), (250.0, 250.0), (100.0, 250.0),
            ],
        ),
    ]


def _keep_attachments() -> list[PlanAttachmentOp]:
    return [
        PlanAttachmentOp(
            primitive_id="VINFLAG", wire_id="v1", kind="netflag", net="VIN",
            action="keep", from_at=(300.0, 450.0), to_at=(300.0, 450.0),
        ),
        PlanAttachmentOp(
            primitive_id="MIDLABEL", wire_id="m1", kind="netlabel", net="MID",
            action="keep", from_at=(100.0, 250.0), to_at=(100.0, 250.0),
        ),
    ]


def _v2_plan(
    *,
    from_rotation: float = 0.0,
    to_rotation: float = 90.0,
    dx: float = 0.0,
    dy: float = 0.0,
    wire_ops: list[PlanWireOp] | None = None,
    attachment_ops: list[PlanAttachmentOp] | None = None,
) -> ChangePlan:
    rows = _wire_ops_90() if wire_ops is None else wire_ops
    return move_block_plan(
        PlanSource(input_sha256="0" * 64, page_uuid=""),
        moves=[PlanMove(
            designator="R1", primitive_id="p-R1",
            from_at=(250.0, 400.0), from_rotation=from_rotation,
            to_at=(250.0 + dx, 400.0 + dy),
            move_version=2, to_rotation=to_rotation,
        )],
        wire_ops=rows,
        islands=[PlanIsland(pin="R1.1"), PlanIsland(pin="R1.2", mates=["R2.1"])],
        designators=["R1"], dx=dx, dy=dy,
        attachment_ops=_keep_attachments() if attachment_ops is None else attachment_ops,
    )


def _apply(before: LayoutPlan, plan: ChangePlan, *, pins=None, indices=None):
    params = {
        "wire_indices": dict(WIRE_INDICES),
        "pin_tips": {key: dict(value) for key, value in (pins or PINS_0).items()},
        "label_indices": dict(LABEL_INDICES),
        "flag_indices": dict(FLAG_INDICES),
    }
    params.update(indices or {})
    return mb.layout_after_move(before, plan, **params)


def _v1_plan(dx: float = 50.0) -> ChangePlan:
    return move_block_plan(
        PlanSource(input_sha256="0" * 64, page_uuid=""),
        moves=[PlanMove(
            designator="R1", primitive_id="p-R1",
            from_at=(250.0, 400.0), from_rotation=0.0,
            to_at=(250.0 + dx, 400.0),
        )],
        wire_ops=[
            PlanWireOp(
                primitive_id="v1", kind="redraw", net="VIN",
                points_before=[(250.0, 450.0), (300.0, 450.0)],
                points_after=[(250.0 + dx, 450.0), (300.0 + dx, 450.0)],
            ),
            PlanWireOp(
                primitive_id="m1", kind="redraw", net="MID",
                points_before=[
                    (250.0, 350.0), (250.0, 250.0), (100.0, 250.0),
                ],
                points_after=[
                    (250.0 + dx, 350.0), (250.0 + dx, 250.0), (100.0, 250.0),
                ],
            ),
        ],
        islands=[PlanIsland(pin="R1.1"), PlanIsland(pin="R1.2", mates=["R2.1"])],
        designators=["R1"], dx=dx, dy=0.0,
        attachment_ops=[
            PlanAttachmentOp(
                primitive_id="VINFLAG", wire_id="v1", kind="netflag", net="VIN",
                action="move-with-group",
                from_at=(300.0, 450.0), to_at=(300.0 + dx, 450.0),
            ),
            PlanAttachmentOp(
                primitive_id="MIDLABEL", wire_id="m1", kind="netlabel", net="MID",
                action="keep", from_at=(100.0, 250.0), to_at=(100.0, 250.0),
            ),
        ],
    )


def _document(before: LayoutPlan, pins: dict) -> dict:
    return {
        "schema": aa.AFTER_INPUT_SCHEMA,
        "beforeLayout": before.to_jsonable(),
        "circuit": _circuit().to_jsonable(),
        "presentation": _presentation().to_jsonable(),
        "profiles": [PROFILE.to_jsonable()],
        "wireIndices": dict(WIRE_INDICES),
        "labelIndices": dict(LABEL_INDICES),
        "flagIndices": dict(FLAG_INDICES),
        "pinTips": {key: {number: list(point) for number, point in table.items()}
                    for key, table in pins.items()},
        "pageBox": list(PAGE),
        "keepouts": [],
    }


def _proof(tmp_path, before, plan, pins):
    path = tmp_path / "plan.json"
    plan.dump(path)
    doc = _document(before, pins)
    proof = aa.build_after_proof(plan, doc, path)
    return proof, path


def _refused(call, *fragments: str):
    with pytest.raises((mb.MoveRefused, ValueError)) as caught:
        call()
    message = str(caught.value)
    for fragment in fragments:
        assert fragment in message, message
    return message


# ---------------------------------------------------- projection: pins & texts


def test_v2_0_to_90_rotates_pins_text_and_rotation():
    before = _before()
    after = _apply(before, _v2_plan())

    r1 = next(item for item in after.parts if item.part_id == "R1")
    assert (r1.x, r1.y) == (250.0, 400.0)
    assert r1.rotation == 90.0
    # The derived netlist is the production reading of the pins: a translated
    # move would leave them at (100, 450)/(100, 350).
    net = readability.derive_netlist(after, PROFILES)
    assert net.pin_points["R1.1"] == (200.0, 400.0)
    assert net.pin_points["R1.2"] == (300.0, 400.0)
    # part-owned text travels by the same rigid transform (anchor AND box)
    reference = next(item for item in after.texts if item.kind == "reference")
    value = next(item for item in after.texts if item.kind == "value")
    assert (reference.x, reference.y) == (180.0, 430.0)
    assert reference.bbox == (170.0, 420.0, 190.0, 440.0)
    assert (value.x, value.y) == (240.0, 430.0)
    assert value.bbox == (235.0, 415.0, 245.0, 445.0)
    assert reference.rotation == 90.0 and value.rotation == 90.0
    # before is read, never written
    assert before.parts[0].rotation == 0.0
    assert before.texts[0].bbox == (270.0, 460.0, 290.0, 480.0)


def test_v2_90_to_0_rotates_back_the_other_way():
    before = _before_rotated()
    plan = _v2_plan(
        from_rotation=90.0, to_rotation=0.0, wire_ops=_wire_ops_back(),
    )
    after = _apply(before, plan, pins=PINS_90)

    net = readability.derive_netlist(after, PROFILES)
    assert after.parts[0].rotation == 0.0
    assert net.pin_points["R1.1"] == (250.0, 450.0)
    assert net.pin_points["R1.2"] == (250.0, 350.0)
    reference = next(item for item in after.texts if item.kind == "reference")
    value = next(item for item in after.texts if item.kind == "value")
    assert (reference.x, reference.y) == (280.0, 470.0)
    assert reference.bbox == (270.0, 460.0, 290.0, 480.0)
    assert (value.x, value.y) == (280.0, 410.0)
    assert value.bbox == (265.0, 405.0, 295.0, 415.0)


def test_v2_90_to_270_is_half_a_turn_not_a_quarter():
    before = _before_rotated()
    plan = _v2_plan(
        from_rotation=90.0, to_rotation=270.0, wire_ops=_wire_ops_back(),
    )
    after = _apply(before, plan, pins=PINS_90)

    assert after.parts[0].rotation == 270.0
    net = readability.derive_netlist(after, PROFILES)
    assert net.pin_points["R1.1"] == (300.0, 400.0)
    assert net.pin_points["R1.2"] == (200.0, 400.0)


def test_v1_translation_on_the_same_input_keeps_its_geometry():
    before = _before()
    plan = _v1_plan(dx=50.0)
    after = _apply(before, plan)
    assert after.parts[0].rotation == 0.0
    assert (after.parts[0].x, after.parts[0].y) == (300.0, 400.0)
    assert after.texts[0].bbox == (320.0, 460.0, 340.0, 480.0)
    assert (after.texts[0].x, after.texts[0].y) == (330.0, 470.0)
    assert after.texts[0].rotation == 0.0


# ------------------------------------------------------ after-proof end to end


def test_v2_rotation_builds_and_verifies_a_full_after_proof(tmp_path):
    before = _before()
    plan = _v2_plan()
    proof, path = _proof(tmp_path, before, plan, PINS_0)

    assert proof["review"]["ok"] is True, proof["review"]
    assert proof["review"]["identityDifferences"] == []
    assert proof["review"]["hardViolations"] == []
    assert proof["afterLayout"]["parts"][0]["rotation"] == 90.0
    # the whole document is recomputed from its own input, not trusted
    aa.verify_after_proof(plan, proof, path)


def test_v2_stale_unrotated_wire_is_caught_by_the_proof(tmp_path):
    before = _before()
    plan = _v2_plan()
    # a translation-shaped redraw: the pin in the picture is no longer the
    # rotated one, so R1.2 stops being wired
    plan.change.wire_ops[1].points_after = [
        (250.0, 350.0), (250.0, 250.0), (100.0, 250.0),
    ]
    proof, path = _proof(tmp_path, before, plan, PINS_0)
    assert proof["review"]["ok"] is False
    assert any("R1.2" in line for line in proof["review"]["identityDifferences"])
    _refused(lambda: aa.verify_after_proof(plan, proof, path), "not ok")


def test_v2_short_between_nets_is_caught_by_the_proof(tmp_path):
    before = _before()
    plan = _v2_plan()
    # the MID redraw now lands on the VIN flag: two nets become one
    plan.change.wire_ops[1].points_after = [
        (300.0, 400.0), (300.0, 450.0),
    ]
    proof, _path = _proof(tmp_path, before, plan, PINS_0)
    assert proof["review"]["ok"] is False
    assert proof["review"]["identityDifferences"]
    assert any(
        "R1.2" in line or "R2.1" in line
        for line in proof["review"]["identityDifferences"]
    )


def test_v2_text_without_an_anchor_is_refused():
    before = _before()
    before.texts[0].x = None
    before.texts[0].y = None
    _refused(lambda: _apply(before, _v2_plan()), "anchor")


def test_v2_mirrored_part_is_refused():
    before = _before()
    before.parts[0].mirror = True
    _refused(lambda: _apply(before, _v2_plan()), "mirror")


def test_v2_same_angle_is_refused_by_the_projection():
    plan = _v2_plan()
    plan.change.moves[0].to_rotation = 0.0
    _refused(lambda: _apply(_before(), plan), "does not change")


def test_v2_unknown_version_and_missing_angle_are_refused():
    plan = _v2_plan()
    plan.change.moves[0].move_version = 3
    _refused(lambda: _apply(_before(), plan), "moveVersion", "3")

    plan = _v2_plan()
    plan.change.moves[0].to_rotation = None
    _refused(lambda: _apply(_before(), plan), "target angle")


def test_v2_multi_part_plan_is_refused():
    plan = _v2_plan()
    second = copy.deepcopy(plan.change.moves[0])
    second.designator = "R2"
    second.primitive_id = "p-R2"
    plan.change.moves.append(second)
    _refused(lambda: _apply(_before(), plan), "one part", "single")


def test_a_junction_on_an_affected_wire_is_still_refused():
    before = _before()
    from boardwise.core.layoutplan import LayoutJunction
    before.junctions.append(LayoutJunction(net="VIN", x=275.0, y=450.0))
    _refused(lambda: _apply(before, _v2_plan()), "junction")


# ------------------------------------------------- plan_wires: the new pin wins


def _geometry(*, rotation=0.0, mirror=False, wires=(), bboxes=None, flags=()):
    components = [
        {"primitiveId": "p-R1", "state": {
            "Designator": "R1", "X": 250.0, "Y": 400.0, "Rotation": rotation,
            "Mirror": mirror, "ComponentType": "part"}},
        {"primitiveId": "p-R2", "state": {
            "Designator": "R2", "X": 100.0, "Y": 200.0, "Rotation": 0.0,
            "ComponentType": "part"}},
        {"primitiveId": "sheet-1", "state": {"ComponentType": "sheet"}},
    ] + list(flags)
    return {
        "components": components,
        "wires": [
            {"primitiveId": primitive_id,
             "state": {"Line": [value for point in points for value in point],
                       "Net": net}}
            for primitive_id, net, points in wires
        ],
        "netlabels": [],
        "bboxes": {"sheet-1": {"minX": 0, "minY": 0, "maxX": 1170, "maxY": 825},
                   **(bboxes or {})},
        "meta": {"available": {"components": True, "wires": True, "bboxes": True}},
    }


def _group(rotation=0.0):
    return [mb.Part(
        designator="R1", primitive_id="p-R1", x=250.0, y=400.0,
        rotation=rotation, at=(250.0, 400.0),
    )]


def test_plan_wires_v2_internal_wire_uses_rotated_pins_and_frees_the_old_origin():
    geometry = _geometry(wires=[
        ("w-mid", "MID", [(250.0, 450.0), (250.0, 350.0)]),
    ])
    wires = mb.plan_wires(geometry, _group(), PINS_0, 0.0, 0.0, to_rotation=90.0)
    assert len(wires) == 1
    assert tuple(wires[0].points_after) == ((200.0, 400.0), (300.0, 400.0))
    # the straight run passes over the part's old origin: if the snapshot's old
    # group origin still blocked the route, this would have to bend
    assert len(wires[0].points_after) == 2


def test_plan_wires_v2_frees_vacated_group_pins(monkeypatch):
    geometry = _geometry(wires=[
        ("w-mid", "MID", [(250.0, 450.0), (250.0, 350.0)]),
    ])
    seen = []

    def route(start, end, *, avoid):
        seen.append(avoid)
        return [start, end]

    monkeypatch.setattr(mb.addcomponent, "wire_route", route)
    mb.plan_wires(geometry, _group(), PINS_0, 0.0, 0.0, to_rotation=90.0)

    assert len(seen) == 1
    blocked = set(seen[0].blocked)
    assert (250.0, 450.0) not in blocked, "the vacated pin must not wall off the new route"
    assert (250.0, 350.0) not in blocked, "the other vacated pin is not the new pose either"
    assert (100.0, 200.0) in blocked, "the non-moving part stays an obstacle"


def test_plan_wires_v2_boundary_wire_starts_at_the_rotated_pin():
    geometry = _geometry(wires=[
        ("w-out", "OUT", [(250.0, 450.0), (300.0, 450.0)]),
    ])
    wires = mb.plan_wires(geometry, _group(), PINS_0, 0.0, 0.0, to_rotation=90.0)
    assert wires[0].points_after[0] == (200.0, 400.0)
    assert wires[0].points_after[-1] == (300.0, 450.0)
    assert (250.0, 450.0) not in wires[0].points_after


def test_plan_wires_v2_90_to_0_and_90_to_270_directions():
    geometry = _geometry(wires=[
        ("w-mid", "MID", [(200.0, 400.0), (300.0, 400.0)]),
    ])
    back = mb.plan_wires(
        geometry, _group(90.0), PINS_90, 0.0, 0.0, to_rotation=0.0,
    )
    assert tuple(back[0].points_after) == ((250.0, 450.0), (250.0, 350.0))

    half = mb.plan_wires(
        geometry, _group(90.0), PINS_90, 0.0, 0.0, to_rotation=270.0,
    )
    assert tuple(half[0].points_after) == ((300.0, 400.0), (200.0, 400.0))


def test_plan_wires_v2_refuses_a_multi_part_group_and_a_mirror():
    geometry = _geometry()
    two = _group() + [mb.Part(
        designator="R2", primitive_id="p-R2", x=100.0, y=200.0,
        rotation=0.0, at=(100.0, 200.0),
    )]
    _refused(
        lambda: mb.plan_wires(geometry, two, PINS_0, 0.0, 0.0, to_rotation=90.0),
        "one unmirrored part",
    )
    mirrored = _geometry(mirror=True)
    _refused(
        lambda: mb.plan_wires(mirrored, _group(), PINS_0, 0.0, 0.0,
                              to_rotation=90.0),
        "mirror",
    )


# ------------------------------------------- check_target_free: body, not origin


def test_check_target_free_v2_uses_the_rotated_body_box():
    # R1's own body (240,380)-(260,420) rotated 90° about (250,400) covers
    # x 230..270, y 390..410. The foreign box starts at x=265: it does NOT
    # contain the origin (250,400), so an origin-only check passes and only the
    # rotated body check can refuse.
    geometry = _geometry(
        bboxes={
            "p-R1": {"minX": 240, "minY": 380, "maxX": 260, "maxY": 420},
            "p-X": {"minX": 265, "minY": 390, "maxX": 280, "maxY": 410},
        },
    )
    _refused(
        lambda: mb.check_target_free(
            geometry, _group(), 0.0, 0.0, to_rotation=90.0,
        ),
        "body", "box",
    )


def test_check_target_free_v2_passes_when_the_rotated_body_is_clear():
    geometry = _geometry(
        bboxes={
            "p-R1": {"minX": 240, "minY": 380, "maxX": 260, "maxY": 420},
            "p-X": {"minX": 200, "minY": 600, "maxX": 220, "maxY": 620},
        },
    )
    mb.check_target_free(geometry, _group(), 0.0, 0.0, to_rotation=90.0)


# ----------------------------------------------- v2 attachments: keep only


def _flag_geometry():
    return _geometry(
        wires=[("w-vin", "VIN", [(250.0, 450.0), (300.0, 450.0)])],
        flags=[{"primitiveId": "p-FLAG", "state": {
            "ComponentType": "netflag", "Net": "VIN", "X": 300.0, "Y": 450.0,
            "Rotation": 0.0}}],
    )


def test_plan_attachments_v2_accepts_keep():
    ops = mb.plan_attachments(
        _flag_geometry(), _group(), PINS_0, 0.0, 0.0,
        {"p-FLAG": "keep"}, to_rotation=90.0,
    )
    assert len(ops) == 1
    assert ops[0].action == "keep"
    assert ops[0].from_at == (300.0, 450.0)
    assert ops[0].to_at == (300.0, 450.0)


def test_plan_attachments_v2_refuses_move_with_group_on_a_direct_call():
    _refused(
        lambda: mb.plan_attachments(
            _flag_geometry(), _group(), PINS_0, 0.0, 0.0,
            {"p-FLAG": "move-with-group"}, to_rotation=90.0,
        ),
        "keep", "move-with-group",
    )


# ----------------------------------------------------------- text differences


def test_text_differences_rejects_translated_only_text():
    """A part that changed pose must not accept text that merely shifted."""
    before = _before()
    after = _before()
    after.parts[0].rotation = 90.0
    after.texts[0].x = float(after.texts[0].x) + 50.0
    after.texts[0].bbox = (320.0, 460.0, 340.0, 480.0)
    problems = mb._text_differences(before, after)
    assert problems, "a rotated part whose text only shifted must be reported"