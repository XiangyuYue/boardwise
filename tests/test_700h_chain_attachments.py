"""700H: a host attached to a reading chain is seated beside it, on the stated side.

The gap this batch closes is *not* a pose search.  700G swept all eight legal
`U_TL431` poses with 700F's series seat and the best `FB_SENSE` drawing was
**116** where a plain T measures **70**: the residue is `U4`'s own body sitting
on the divider's axis, because the anchor is the frame's pole and the chain is
seated *through* it.  No rotation fixes that; the relation "this host stands on
the reader's right of this chain, its REF foot taps the trunk" had no key.

Everything here is a synthesized circuit, subgraph and symbol book — no `.tmp`
container, no production fixture, no editor.  The island is P5's `feedback`
shape in miniature (700F's own fixture): `U4` with `REF` on `FB_SENSE`, `R7` and
`R8` between `VOUT` and `SEC_GND`.
"""

from __future__ import annotations

import json

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import (
    PATH_ATTACHMENT_SIDES,
    PathAttachment,
    PresentationPath,
    PresentationSpec,
    PresentationSpecError,
)
from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile, pose_box
from boardwise.engines import drawcompiler, islandcompile, islandlayout, readability

NETS = {
    "VOUT": ("power", ("R7.1",)),
    "SEC_GND": ("gnd", ("R8.2", "U4.A")),
    "FB_SENSE": ("signal", ("R7.2", "R8.1", "U4.REF")),
    "LED_K": ("signal", ("U4.K",)),
}
CHAIN = ("net:VOUT", "part:R7", "net:FB_SENSE", "part:R8", "net:SEC_GND")


def _profile(ref: str, body, pins, poses=None) -> SymbolProfile:
    return SymbolProfile(
        symbol_ref=ref, title=ref, body=body,
        poses=list(poses) if poses is not None else
        [SymbolPose(0, False), SymbolPose(90, False), SymbolPose(270, False)],
        pins=[
            SymbolPin(number=number, tip=tip, name=number, direction=direction)
            for number, tip, direction in pins
        ],
    )


def _profiles() -> dict[str, SymbolProfile]:
    return {
        # P5's `R` stands vertical by preference, which is what makes the
        # divider's two feet one straight column (700F's seat reads this pose).
        "R": _profile("R", (-20.0, -10.0, 20.0, 10.0),
                      (("1", (-50.0, 0.0), "left"), ("2", (50.0, 0.0), "right")),
                      poses=[SymbolPose(270, False), SymbolPose(0, False)]),
        "U_REF": _profile("U_REF", (-20.0, -20.0, 20.0, 20.0),
                          (("A", (-50.0, 0.0), "left"), ("K", (50.0, 0.0), "right"),
                           ("REF", (0.0, 40.0), "up"))),
    }


def _circuit() -> CircuitSpec:
    return CircuitSpec.from_dict({
        "kind": "boardwise-circuit-spec", "specVersion": 1,
        "parts": [
            {"id": "U4", "symbolRef": "U_REF", "value": "TL431"},
            {"id": "R7", "symbolRef": "R", "value": "10k"},
            {"id": "R8", "symbolRef": "R", "value": "2k2"},
        ],
        "nets": [
            {"id": net_id, "class": cls, "members": list(members)}
            for net_id, (cls, members) in NETS.items()
        ],
        "nc": [],
    })


def _subgraph(circuit: CircuitSpec) -> islandlayout.IslandSubgraph:
    return islandlayout.IslandSubgraph(
        island_id="feedback", role="feedback",
        parts=("U4", "R7", "R8"),
        nets=tuple(
            islandlayout.IslandNet(
                net_id=net.id,
                pins=tuple(
                    islandlayout.IslandPin(part_id=member.partition(".")[0],
                                            pin=member.partition(".")[2])
                    for member in net.members
                ),
                crossing=net.id in {"VOUT", "SEC_GND"},
            )
            for net in circuit.nets
        ),
        group="flyback",
    )


def _document(attachments=None, islands=None) -> dict:
    document = {
        "kind": "boardwise-presentation-spec", "specVersion": 1,
        "grammarRef": "flyback",
        "modules": [{"id": "flyback", "parts": ["U4", "R7", "R8"], "core": "U4"}],
        "islands": islands if islands is not None else [
            {"id": "feedback", "parts": ["U4", "R7", "R8"], "role": "feedback",
             "name": "feedback", "group": "flyback", "owner": "U4", "kind": "core"},
        ],
        "mainPaths": [{
            "id": "feedback_divider", "chain": list(CHAIN),
            "note": "FB_SENSE is the divider's middle node and U4's reference foot",
            **({"attachments": attachments} if attachments is not None else {}),
        }],
    }
    return document


def _spec(attachments=None) -> PresentationSpec:
    return PresentationSpec.from_dict(_document(attachments))


RIGHT = [{"part": "U4", "pin": "REF", "side": "right"}]


def _plan(attachments=None) -> object:
    circuit = _circuit()
    return islandlayout.layout_island(
        circuit, _subgraph(circuit), _profiles(),
        main_paths=_spec(attachments).main_paths,
    ).plan()


def _part(plan, part_id: str):
    for placed in plan.parts:
        if placed.part_id == part_id:
            return placed
    raise AssertionError(f"{part_id} is not on the plan")


def _tip(plan, profiles, part_id: str, pin: str):
    placed = _part(plan, part_id)
    profile = profiles[placed.symbol_ref]
    return islandlayout._posed_point(
        profile.pin(pin).tip,
        SymbolPose(rotation=placed.rotation, mirror=placed.mirror),
        (placed.x, placed.y),
    )


def _net_length(plan, net_id: str) -> float:
    total = 0.0
    for segment in plan.segments:
        if segment.net != net_id:
            continue
        total += sum(abs(b[0] - a[0]) + abs(b[1] - a[1])
                     for a, b in zip(segment.points, segment.points[1:]))
    return total


# --------------------------------------------------------------------------- 1
# the contract


def test_attachment_defaults_to_empty_and_is_not_written():
    path = PresentationPath(id="p", chain=list(CHAIN))
    assert path.attachments == []
    dumped = path.__class__.__dict__  # keeps the attribute real, not guessed
    assert dumped is not None
    spec = _spec()
    text = json.dumps(spec.to_jsonable())
    assert "attachments" not in text, (
        "a document that states no attachment must serialise exactly as before"
    )
    assert PresentationSpec.from_dict(spec.to_jsonable()).sha256() == spec.sha256()


def test_attachment_is_the_closed_three_keys():
    spec = _spec(RIGHT)
    path = spec.main_paths[0]
    assert path.attachments == [PathAttachment(part="U4", pin="REF", side="right")]
    assert set(PATH_ATTACHMENT_SIDES) == {"left", "right", "top", "bottom"}
    assert json.dumps(_spec(RIGHT).to_jsonable()).count("attachments") == 1


@pytest.mark.parametrize("entry, needle", [
    ({"part": "U4", "pin": "REF", "side": "up"}, "side"),
    ({"part": "U4", "pin": "REF", "side": "right", "offset": 12.0}, "offset"),
    ({"part": "U4", "pin": "REF", "side": "right", "x": 3.0}, "x"),
    ({"part": "", "pin": "REF", "side": "right"}, "part"),
    ({"part": "U4", "pin": "", "side": "right"}, "pin"),
])
def test_a_coordinate_or_an_unknown_side_is_refused_by_name(entry, needle):
    with pytest.raises(PresentationSpecError) as raised:
        _spec([entry])
    assert needle in str(raised.value)


def test_one_host_has_one_entry():
    with pytest.raises(PresentationSpecError) as raised:
        _spec([RIGHT[0], dict(RIGHT[0])])
    assert "U4" in str(raised.value) and "one host" in str(raised.value)


# --------------------------------------------------------------------------- 2
# the negative control: no attachment, no movement


def test_a_main_path_without_attachments_keeps_the_old_geometry():
    baseline = _plan(None)
    explicit_empty = islandlayout.layout_island(
        _circuit(), _subgraph(_circuit()), _profiles(), main_paths=[],
    ).plan()
    assert baseline.geometry_sha256() == explicit_empty.geometry_sha256()
    # …and it is the 700G defect: R8 is not in R7's column and the body sits on
    # the divider's axis.
    assert _part(baseline, "R8").x != _part(baseline, "R7").x


def test_the_document_without_the_key_keeps_its_digest():
    without = _spec()
    with_key = _spec(RIGHT)
    assert without.sha256() != with_key.sha256()
    assert without.sha256() == PresentationSpec.from_dict(
        _document()).sha256()
    assert "attachments" not in json.dumps(without.to_jsonable())


# --------------------------------------------------------------------------- 3
# the positive: 70-unit T, host beside the chain


def test_the_attachment_draws_a_plain_t():
    plan = _plan(RIGHT)
    profiles = _profiles()
    r7 = _tip(plan, profiles, "R7", "2")
    r8 = _tip(plan, profiles, "R8", "1")
    ref = _tip(plan, profiles, "U4", "REF")
    trunk = ((r7[0] - r8[0]) ** 2 + (r7[1] - r8[1]) ** 2) ** 0.5
    assert trunk > 0.0
    midpoint = ((r7[0] + r8[0]) / 2.0, (r7[1] + r8[1]) / 2.0)
    assert ref == pytest.approx(midpoint, abs=1e-6), (
        "the reference foot lands on the trunk's midpoint — a T, not a detour"
    )
    drawn = _net_length(plan, "FB_SENSE")
    assert drawn == pytest.approx(trunk, abs=1e-9), (
        f"the drawn node ({drawn:g}) must be the plain trunk ({trunk:g}): 700G's "
        "best pose was 46 units of body detour over the same trunk"
    )


def test_the_host_stands_on_the_declared_side_and_stays_off_the_trunk():
    plan = _plan(RIGHT)
    profiles = _profiles()
    r7 = _tip(plan, profiles, "R7", "2")
    r8 = _tip(plan, profiles, "R8", "1")
    u4 = _part(plan, "U4")
    # same column, vertical divider
    assert _part(plan, "R7").x == _part(plan, "R8").x
    assert _part(plan, "R7").rotation % 180 == 90
    assert _part(plan, "R8").rotation % 180 == 90
    # body strictly to the right of the trunk (the trunk is vertical here)
    assert u4.x > r7[0], "the host body must stand on the declared (right) side"
    # and it does not cross the trunk: the **body** box (pins excluded — the foot
    # is supposed to touch the trunk) never meets the trunk segment
    body = pose_box(profiles[u4.symbol_ref].body, rotation=u4.rotation,
                    mirror=u4.mirror, ox=u4.x, oy=u4.y)
    assert body is not None
    assert not islandlayout._box_hits_segment(body, r7, r8)


def test_the_stated_side_is_the_side_the_body_lands_on():
    left = _plan([{"part": "U4", "pin": "REF", "side": "left"}])
    right = _plan(RIGHT)
    profiles = _profiles()
    # The anchor is re-based onto the origin in both pictures, so the side is
    # read off the host's body against the trunk, not off the host's x alone.
    left_trunk = _tip(left, profiles, "R7", "2")
    right_trunk = _tip(right, profiles, "R7", "2")
    assert _part(left, "U4").x < left_trunk[0], "side left puts the body left of the trunk"
    assert _part(right, "U4").x > right_trunk[0], "side right puts it right"
    assert _part(left, "U4").y == _part(right, "U4").y


def test_the_electricity_is_unchanged_and_the_gate_is_clean():
    circuit = _circuit()
    spec = _spec(RIGHT)
    profiles = _profiles()
    result = islandcompile.compile_island(circuit, spec, "feedback", profiles)
    assert result.ok, result.refusal.detail if result.refusal is not None else ""
    assert result.gate.hard_violations == [], [
        violation.render() for violation in result.gate.hard_violations
    ]
    derived = readability.derive_netlist(result.plan, profiles)
    assert {frozenset(group) for group in derived.groups} == {
        frozenset(net.members) for net in circuit.nets
    }
    soft = getattr(result.plan.evidence, "soft_metrics", {}) or {}
    if "crossings" in soft:
        assert soft["crossings"] == 0


# --------------------------------------------------------------------------- 4
# cross-document refusals (drawcompiler's, before any layout)


def _draw_failures(attachments, islands=None, chain=None) -> list[str]:
    document = _document(attachments, islands)
    if chain is not None:
        document["mainPaths"][0]["chain"] = list(chain)
    spec = PresentationSpec.from_dict(document)
    return [
        failure.detail
        for failure in drawcompiler.declaration_reference_failures(_circuit(), spec)
    ]


def test_an_unknown_attachment_part_is_refused_by_name():
    details = _draw_failures([{"part": "U9", "pin": "REF", "side": "right"}])
    assert any("U9" in detail and "no such part" in detail for detail in details)


def test_an_unknown_attachment_pin_is_refused_by_name():
    details = _draw_failures([{"part": "U4", "pin": "X", "side": "right"}])
    assert any("U4.X" in detail and "pin" in detail for detail in details)


def test_a_chain_part_cannot_attach_to_its_own_chain():
    # R7 is one of the chain parts: a host is what the chain serves.
    details = _draw_failures([{"part": "R7", "pin": "2", "side": "right"}])
    assert any("R7" in detail and "own parts" in detail
               for detail in details)


def test_a_host_on_another_island_is_refused_by_name():
    islands = [
        {"id": "feedback", "parts": ["R7", "R8"], "role": "feedback",
         "name": "feedback", "group": "flyback", "owner": "U4", "kind": "functional"},
        {"id": "control", "parts": ["U4"], "role": "control",
         "name": "control", "group": "flyback", "owner": "U4", "kind": "core"},
    ]
    details = _draw_failures(RIGHT, islands)
    assert any("U4" in detail and "not on the chain's island" in detail
               for detail in details)


def test_a_chain_of_the_wrong_shape_is_refused_by_name():
    details = _draw_failures(RIGHT, chain=("net:VOUT", "part:R7", "net:FB_SENSE"))
    assert any("two-part chain" in detail for detail in details)


# --------------------------------------------------------------------------- 5
# the placer's own named refusals


def _layout_error(attachments) -> str:
    circuit = _circuit()
    with pytest.raises(ValueError) as raised:
        islandlayout.layout_island(
            circuit, _subgraph(circuit), _profiles(),
            main_paths=_spec(attachments).main_paths,
        )
    return str(raised.value)


def test_a_foot_the_profile_does_not_have_is_refused_by_name():
    message = _layout_error([{"part": "U4", "pin": "GATE", "side": "right"}])
    assert "U4.GATE" in message and "no pin" in message


def test_a_side_no_legal_pose_can_face_is_refused_by_name():
    # The chain runs up the U4 axis: `top`/`bottom` put the body along the trunk.
    message = _layout_error([{"part": "U4", "pin": "REF", "side": "top"}])
    assert "side 'top'" in message and "no legal pose" in message


# --------------------------------------------------------------------------- 6
# 700I: the attached net is wired through the tap, not around it
#
# 700H seated the host, but `_wire_net` still walked the middle net's pins around
# the hub (R8.1 → R7.2 → U4.REF), so the trunk was drawn as a -50 U plus the tap:
# 125 units of copper over a 70-unit trunk.  A divider with a tap is one line —
# foot → foot with the tap in the middle — so the path is the document's order,
# and only for that net.

#: The no-attachment picture, pinned: 700I may not move a chain that states none.
_NO_ATTACHMENT_GEOMETRY = (
    "8529af238eef1c8c849e175f9488d38b44ed2545726fc40ca3f37429b833ef28"
)


def _points(plan, net_id: str) -> list[tuple[float, float]]:
    return [
        (float(point[0]), float(point[1]))
        for segment in plan.segments if segment.net == net_id
        for point in segment.points
    ]


def _links(plan, net_id: str) -> list[list[tuple[float, float]]]:
    return [
        [(float(point[0]), float(point[1])) for point in segment.points]
        for segment in plan.segments if segment.net == net_id
    ]


def test_the_attachment_chain_runs_foot_to_tap_to_foot():
    plan = _plan(RIGHT)
    profiles = _profiles()
    r7 = _tip(plan, profiles, "R7", "2")
    r8 = _tip(plan, profiles, "R8", "1")
    ref = _tip(plan, profiles, "U4", "REF")
    links = _links(plan, "FB_SENSE")
    assert links in (
        [[r7, ref], [ref, r8]], [[r8, ref], [ref, r7]],
    ), (
        "the middle net is two links through the tap (R7.2 → U4.REF → R8.1, or "
        f"its exact reverse); the plan drew {links}"
    )


def test_the_attachment_trunk_is_seventy_units_and_never_leaves_its_column():
    plan = _plan(RIGHT)
    profiles = _profiles()
    r7 = _tip(plan, profiles, "R7", "2")
    assert _net_length(plan, "FB_SENSE") == pytest.approx(70.0, abs=1e-9)
    # 700H's U bent out to x = -50 to get around the host: nothing on the trunk
    # may leave the column the two ladder feet share.
    assert {point[0] for point in _points(plan, "FB_SENSE")} == {r7[0]}


def test_a_chain_without_an_attachment_keeps_the_angular_walk():
    plan = _plan(None)
    assert plan.geometry_sha256() == _NO_ATTACHMENT_GEOMETRY, (
        "700I touches only nets an attachment states; the plain chain is the "
        "same picture it was"
    )
    tips = {
        islandlayout.IslandPin("R7", "2"): (-40.0, 35.0),
        islandlayout.IslandPin("R8", "1"): (-40.0, -35.0),
        islandlayout.IslandPin("U4", "REF"): (-40.0, 0.0),
    }
    assert [str(pin) for pin in islandlayout._chain_order(list(tips), tips)] == [
        "R8.1", "R7.2", "U4.REF",
    ], "the angular walk itself is not redefined — only the attached net skips it"


def _extra_foot_circuit() -> CircuitSpec:
    nets = dict(NETS)
    nets["FB_SENSE"] = ("signal", ("R7.2", "R8.1", "U4.REF", "R9.1"))
    return CircuitSpec.from_dict({
        "kind": "boardwise-circuit-spec", "specVersion": 1,
        "parts": [
            {"id": "U4", "symbolRef": "U_REF", "value": "TL431"},
            {"id": "R7", "symbolRef": "R", "value": "10k"},
            {"id": "R8", "symbolRef": "R", "value": "2k2"},
            {"id": "R9", "symbolRef": "R", "value": "1k"},
        ],
        "nets": [
            {"id": net_id, "class": cls, "members": list(members)}
            for net_id, (cls, members) in nets.items()
        ],
        "nc": [],
    })


def test_a_middle_net_with_an_unmodelled_foot_is_refused_by_name():
    circuit = _extra_foot_circuit()
    subgraph = islandlayout.IslandSubgraph(
        island_id="feedback", role="feedback",
        parts=("U4", "R7", "R8", "R9"),
        nets=tuple(
            islandlayout.IslandNet(
                net_id=net.id,
                pins=tuple(
                    islandlayout.IslandPin(part_id=member.partition(".")[0],
                                            pin=member.partition(".")[2])
                    for member in net.members
                ),
                crossing=net.id in {"VOUT", "SEC_GND"},
            )
            for net in circuit.nets
        ),
        group="flyback",
    )
    with pytest.raises(ValueError) as raised:
        islandlayout.layout_island(
            circuit, subgraph, _profiles(), main_paths=_spec(RIGHT).main_paths,
        )
    message = str(raised.value)
    assert "R9.1" in message, (
        "a fourth foot on the trunk is named, never silently dropped: " + message
    )


def test_a_stated_order_that_would_cut_a_pin_off_is_refused_by_name():
    net = islandlayout.IslandNet(
        net_id="FB_SENSE",
        pins=(islandlayout.IslandPin("R7", "2"), islandlayout.IslandPin("R8", "1"),
              islandlayout.IslandPin("U4", "REF")),
        crossing=False,
    )
    with pytest.raises(ValueError) as raised:
        islandlayout._attachment_order(
            net,
            list(net.pins),
            [islandlayout.IslandPin("R7", "2"), islandlayout.IslandPin("U4", "REF")],
        )
    message = str(raised.value)
    assert "R8.1" in message and "cut off" in message
