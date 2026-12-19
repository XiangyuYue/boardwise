"""P3-G1: native one-pin flag glyphs project in SYMBOL coordinates.

The expected boxes below are independent literals: the native frame is
translated so its unique pin tip is the origin, the body and the measured pin
line are bounded there, then the four corners are turned by the given pose.
No production helper computes an expectation here.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from boardwise.core.layoutplan import LayoutPlan, LayoutPowerSymbol, LayoutSegment
from boardwise.core.symbolprofile import (
    SymbolPin,
    SymbolProfile,
    flag_glyph_box,
    pose_box,
)
from boardwise.engines import drawcompiler, readability


def _native_ground() -> SymbolProfile:
    # Native SYMBOL frame: tip (4, -3), body -10..10 x -19..-10 about the tip,
    # outward direction "up", drawn length 10 (the inward end is the body top).
    return SymbolProfile(
        symbol_ref="Ground-GND",
        title="Ground-GND",
        body=(-6.0, -22.0, 14.0, -13.0),
        pins=[SymbolPin(
            number="1", name="GND", tip=(4.0, -3.0),
            direction="up", length=10.0,
        )],
    )


def _native_rail() -> SymbolProfile:
    # Deliberately eccentric and asymmetric about its tip (-7, 6): the pennant
    # is 2..15 above the tip and spreads -3..9 horizontally.
    return SymbolProfile(
        symbol_ref="Power-VCC",
        title="Power-VCC",
        body=(-10.0, 8.0, 2.0, 21.0),
        pins=[SymbolPin(
            number="1", name="VCC", tip=(-7.0, 6.0),
            direction="down", length=2.0,
        )],
    )


ANCHOR = (100.0, 200.0)

GROUND_BOXES = {
    0.0: (90.0, 181.0, 110.0, 200.0),
    90.0: (100.0, 190.0, 119.0, 210.0),
    180.0: (90.0, 200.0, 110.0, 219.0),
    270.0: (81.0, 190.0, 100.0, 210.0),
}

RAIL_BOXES = {
    0.0: (97.0, 200.0, 109.0, 215.0),
    90.0: (85.0, 197.0, 100.0, 209.0),
    180.0: (91.0, 185.0, 103.0, 200.0),
    270.0: (100.0, 191.0, 115.0, 203.0),
}


@pytest.mark.parametrize("rotation", [0.0, 90.0, 180.0, 270.0])
def test_native_ground_projects_from_its_unique_tip_without_family_turn(rotation):
    profile = _native_ground()
    before = profile.geometry_hash()
    assert flag_glyph_box(profile, rotation=rotation, anchor=ANCHOR) == pytest.approx(
        GROUND_BOXES[rotation]
    )
    assert profile.geometry_hash() == before
    # The old family turn is a different box: disabling the one-pin branch is
    # what this expectation catches.
    old = pose_box(profile.body, rotation=rotation + 180.0, mirror=False,
                   ox=ANCHOR[0], oy=ANCHOR[1])
    assert old != pytest.approx(GROUND_BOXES[rotation])


@pytest.mark.parametrize("rotation", [0.0, 90.0, 180.0, 270.0])
def test_native_rail_projects_its_eccentric_asymmetric_body(rotation):
    profile = _native_rail()
    before = profile.geometry_hash()
    assert flag_glyph_box(profile, rotation=rotation, anchor=ANCHOR) == pytest.approx(
        RAIL_BOXES[rotation]
    )
    assert profile.geometry_hash() == before
    old = pose_box(profile.body, rotation=rotation, mirror=False,
                   ox=ANCHOR[0], oy=ANCHOR[1])
    assert old != pytest.approx(RAIL_BOXES[rotation])


@pytest.mark.parametrize(
    ("direction", "length", "expected"),
    [
        ("up", 25.0, (-10.0, -25.0, 10.0, 0.0)),
        ("down", 25.0, (-10.0, -19.0, 10.0, 25.0)),
        ("left", 25.0, (-10.0, -19.0, 25.0, 0.0)),
        ("right", 25.0, (-25.0, -19.0, 10.0, 0.0)),
        ("up", None, (-10.0, -19.0, 10.0, 0.0)),
        ("", 50.0, (-10.0, -19.0, 10.0, 0.0)),
    ],
)
def test_measured_pin_line_is_included_and_unknown_length_or_direction_is_not_guessed(
    direction, length, expected
):
    profile = SymbolProfile(
        symbol_ref="Ground-GND",
        body=(-10.0, -19.0, 10.0, -10.0),
        pins=[SymbolPin(
            number="1", name="GND", tip=(0.0, 0.0),
            direction=direction, length=length,
        )],
    )
    assert flag_glyph_box(profile, rotation=0.0, anchor=(0.0, 0.0)) == pytest.approx(
        expected
    )


@pytest.mark.parametrize("rotation", [0.0, 90.0, 180.0, 270.0])
def test_pinless_legacy_library_keeps_family_offset_and_measurement(rotation):
    # Canonical positive-y convention libraries: ground hangs by its 180 turn,
    # rail by 0; the body is used as-is, never tip-translated.
    ground = SymbolProfile(
        symbol_ref="PWR-GND", title="PWR-GND", body=(-10.0, 0.0, 10.0, 19.0),
    )
    rail = SymbolProfile(
        symbol_ref="PWR-VCC", title="PWR-VCC", body=(-3.0, 0.0, 9.0, 15.0),
    )
    assert flag_glyph_box(ground, rotation=rotation, anchor=ANCHOR) == pytest.approx(
        GROUND_BOXES[rotation]
    )
    assert flag_glyph_box(rail, rotation=rotation, anchor=ANCHOR) == pytest.approx(
        RAIL_BOXES[rotation]
    )
    assert ground.body == (-10.0, 0.0, 10.0, 19.0)
    assert rail.body == (-3.0, 0.0, 9.0, 15.0)


def test_missing_body_and_multi_pin_profiles_are_not_given_the_one_pin_formula():
    empty = SymbolProfile(
        symbol_ref="Ground-GND",
        pins=[SymbolPin(number="1", name="GND", tip=(4.0, -3.0),
                        direction="up", length=10.0)],
    )
    assert empty.body is None
    assert flag_glyph_box(empty, rotation=0.0, anchor=ANCHOR) is None
    pinless = SymbolProfile(symbol_ref="PWR-GND", body=None)
    assert flag_glyph_box(pinless, rotation=0.0, anchor=ANCHOR) is None

    multi = SymbolProfile(
        symbol_ref="Ground-GND",
        body=(-10.0, 0.0, 10.0, 19.0),
        pins=[
            SymbolPin(number="1", name="GND", tip=(0.0, 0.0), direction="up"),
            SymbolPin(number="2", name="GND", tip=(0.0, 30.0), direction="down"),
        ],
    )
    # A multi-pin profile is not a native single-pin flag: the old convention
    # still turns its raw body by the ground family's 180 degrees.
    assert flag_glyph_box(multi, rotation=0.0, anchor=ANCHOR) == pytest.approx(
        (90.0, 181.0, 110.0, 200.0)
    )


def test_one_pin_ordinary_part_stays_readable_and_unchanged(tmp_path):
    from boardwise.engines.drawapply import load_library

    path = tmp_path / "library.json"
    path.write_text(json.dumps({"profiles": [{
        "kind": "boardwise-symbol-profile",
        "profileVersion": 1,
        "symbolRef": "Ground-GND",
        "body": [-10.0, -19.0, 10.0, -10.0],
        "pins": [{
            "number": "1", "name": "GND", "tip": [0.0, 0.0],
            "direction": "up", "length": 10.0,
        }],
    }]}), encoding="utf-8")
    before = path.read_bytes()
    profile = load_library(path)["Ground-GND"]
    assert profile.body == (-10.0, -19.0, 10.0, -10.0)
    assert len(profile.pins) == 1
    assert profile.pins[0].tip == (0.0, 0.0)
    assert profile.pins[0].direction == "up"
    assert path.read_bytes() == before
    # The ordinary part's own pose transform is untouched.
    assert pose_box(profile.body, rotation=0.0, mirror=False, ox=0.0, oy=0.0) == (
        -10.0, -19.0, 10.0, -10.0
    )
    assert pose_box(profile.body, rotation=90.0, mirror=False, ox=0.0, oy=0.0) == pytest.approx(
        (10.0, -10.0, 19.0, 10.0)
    )


def _flag_plan(profile, rotation, segments):
    return LayoutPlan(
        segments=[LayoutSegment(net=net, points=points) for net, points in segments],
        power_symbols=[LayoutPowerSymbol(
            symbol_ref=profile.symbol_ref,
            symbol_hash=profile.geometry_hash(),
            net="GND",
            x=ANCHOR[0], y=ANCHOR[1], rotation=rotation,
        )],
    )


def test_drawcompiler_flag_box_and_ground_seats_use_the_projected_native_box():
    profile = _native_ground()
    assert drawcompiler._flag_box(
        profile, 0.0, ANCHOR, "GND", margin=0.0
    ) == pytest.approx(GROUND_BOXES[0.0])
    assert drawcompiler._flag_box(
        profile, 180.0, ANCHOR, "GND", margin=0.0
    ) == pytest.approx(GROUND_BOXES[180.0])

    ctx = SimpleNamespace(
        circuit=SimpleNamespace(nets=[
            SimpleNamespace(id="GND", cls="gnd", members={"U1.1"}),
        ]),
        budget=SimpleNamespace(gnd_flag="Ground-GND"),
        book={"Ground-GND": profile},
        presentation=SimpleNamespace(side_for=lambda role: ""),
    )
    seats = drawcompiler._flag_seats(ctx)
    assert len(seats) == 1
    # glyph at anchor (0,-30) with clearance 5: (-15,-54,15,-25), unioned with
    # the pin origin (0,0) and the anchor.
    assert seats[0].box == pytest.approx((-15.0, -54.0, 15.0, 0.0))


@pytest.mark.parametrize("rotation", [90.0, 270.0])
def test_drawcompiler_flag_box_contains_the_asymmetric_native_rail(rotation):
    profile = _native_rail()
    expected = RAIL_BOXES[rotation]
    box = drawcompiler._flag_box(profile, rotation, ANCHOR, "VCC", margin=0.0)
    assert box[0] <= expected[0] and box[1] <= expected[1]
    assert box[2] >= expected[2] and box[3] >= expected[3]


@pytest.mark.parametrize(
    ("rotation", "lead", "stem_y", "body_y"),
    [
        (0.0, [(100.0, 200.0), (100.0, 230.0)], 195.0, 185.0),
        (180.0, [(100.0, 200.0), (100.0, 170.0)], 205.0, 215.0),
    ],
)
def test_readability_accepts_the_outward_lead_but_refuses_stem_and_body_crossings(
    rotation, lead, stem_y, body_y
):
    profile = _native_ground()
    profiles = {profile.symbol_ref: profile}

    legal = _flag_plan(profile, rotation, [("GND", lead)])
    assert readability._check_bodies(legal, [], profiles) == []
    assert readability._check_flag_body_on_wire(legal, profiles) == []

    crossed = _flag_plan(profile, rotation, [
        ("VCC", [(80.0, stem_y), (120.0, stem_y)]),
        ("VCC", [(80.0, body_y), (120.0, body_y)]),
    ])
    bodies = readability._check_bodies(crossed, [], profiles)
    assert len(bodies) == 2
    assert {item.kind for item in bodies} == {readability.KIND_WIRE_THROUGH_BODY}
    assert {item.objects for item in bodies} == {
        ("segments[0]", "powerSymbols[0]"),
        ("segments[1]", "powerSymbols[0]"),
    }
    flag = readability._check_flag_body_on_wire(crossed, profiles)
    assert len(flag) == 2
    assert {item.kind for item in flag} == {readability.KIND_FLAG_BODY_ON_WIRE}
    assert {item.objects for item in flag} == {
        ("powerSymbols[0]", "segments[0]"),
        ("powerSymbols[0]", "segments[1]"),
    }


@pytest.mark.parametrize("rotation", [90.0, 270.0])
def test_readability_consumes_the_eccentric_rail_glyph_at_quarter_turns(rotation):
    profile = _native_rail()
    expected = RAIL_BOXES[rotation]
    plan = LayoutPlan(power_symbols=[LayoutPowerSymbol(
        symbol_ref=profile.symbol_ref,
        symbol_hash=profile.geometry_hash(),
        net="VCC", x=ANCHOR[0], y=ANCHOR[1], rotation=rotation,
    )])
    symbol = plan.power_symbols[0]
    assert readability._flag_glyph_box(
        {profile.symbol_ref: profile}, symbol
    ) == pytest.approx(expected)
    extents = readability._drawn_extents(plan, [], {profile.symbol_ref: profile})
    assert len(extents) == 1
    name, box, owner = extents[0]
    assert (name, owner) == ("powerSymbols[0]", "powerSymbols[0]")
    assert box == pytest.approx(expected)
