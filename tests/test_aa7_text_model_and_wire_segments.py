"""AA7: horizontal flag name boxes, vertical-first flags, MPN width and host Line segments.

Self-contained: no bridge, no daemon, no external capture directories.
"""
from __future__ import annotations

import types

import pytest

from boardwise.core import textmetrics
from boardwise.core.changeplan import PlanDrawWire
from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import (
    SymbolPin,
    SymbolPose,
    SymbolProfile,
    SymbolText,
    flag_glyph_box,
)
from boardwise.engines import agentadjusted, drawapply, drawlint, readability


_FONT_STYLE = (
    "font-family:'Arial';font-size:7.006200555911909px;font-style:normal;"
    "font-weight:normal;fill:#0000FF;stroke:none;"
)


def _flag_svg(node_id: str, x: float, y_svg: float, net: str, dy: int) -> str:
    return (
        f'<text style="{_FONT_STYLE}" id="{node_id}" c_partid="part_attr" '
        f'x="{x:g}" y="{y_svg:g}" text-anchor="middle" '
        f'transform="rotate(-90, {x:g}, {y_svg:g})" dominant-baseline="ideographic">'
        f'<tspan xml:space="preserve" x="{x:g}" dx="0" dy="{dy}">{net}</tspan></text>'
    )


HORIZONTAL_SAMPLES = [
    pytest.param(
        90, (180, 315, 190, 325), (190, 320), "3V3",
        _flag_svg("t1", 180, -320, "3V3", 0), id="rot90-3v3-a",
    ),
    pytest.param(
        90, (295, 490, 305, 500), (305, 495), "3V3",
        _flag_svg("t2", 295, -495, "3V3", 0), id="rot90-3v3-b",
    ),
    pytest.param(
        270, (415, 490, 425, 500), (415, 495), "5V_CAN",
        _flag_svg("t3", 425, -495, "5V_CAN", 8), id="rot270-5v-can",
    ),
    pytest.param(
        90, (510, 485, 520, 495), (520, 490), "5V_CAN",
        _flag_svg("t4", 510, -490, "5V_CAN", 0), id="rot90-5v-can-a",
    ),
    pytest.param(
        90, (410, 315, 420, 325), (420, 320), "5V_CAN",
        _flag_svg("t5", 410, -320, "5V_CAN", 0), id="rot90-5v-can-b",
    ),
]


def _expected_horizontal_formula(glyph, anchor, net: str, rot: int):
    scale = 7.006200555911909 / textmetrics.RENDER_TEXT_PX
    length = textmetrics.render_width(net) * scale
    height = textmetrics.CANVAS_TEXT_UNITS * scale
    if rot % 360 == 90:
        return (
            glyph[0] - length / 2.0, anchor[1],
            glyph[0] - length / 2.0 + height, anchor[1] + length,
        )
    return (
        glyph[2] - length / 2.0, anchor[1] - 8.0,
        glyph[2] - length / 2.0 + height, anchor[1] - 8.0 + length,
    )


@pytest.mark.parametrize("rot,glyph,anchor,net,svg_text", HORIZONTAL_SAMPLES)
def test_horizontal_flag_name_box_matches_drawlint_render_boxes(rot, glyph, anchor, net, svg_text):
    boxes = drawlint.text_boxes_from_render(f"<svg>{svg_text}</svg>")
    assert len(boxes) == 1
    host_box = boxes[0].box
    model = textmetrics.flag_name_box(
        glyph, anchor, net, axis_up=(glyph[3] > anchor[1]), rotation=rot,
    )
    assert model is not None
    assert max(abs(float(m) - float(h)) for m, h in zip(model, host_box)) <= 0.25, (model, host_box)
    assert model == pytest.approx(_expected_horizontal_formula(glyph, anchor, net, rot), abs=1e-9)

    # Default / non-horizontal rotation keeps the legacy vertical model verbatim.
    vglyph, vanchor = (155, 695, 165, 700), (160, 690)
    cx = vanchor[0]
    w = textmetrics.render_width("HVDC")
    legacy = (cx - w / 2.0, 700, cx + w / 2.0, 710)
    assert textmetrics.flag_name_box(vglyph, vanchor, "HVDC", axis_up=True) == legacy
    assert textmetrics.flag_name_box(vglyph, vanchor, "HVDC", axis_up=True, rotation=0) == legacy
    assert textmetrics.flag_name_box(vglyph, vanchor, "HVDC", axis_up=True, rotation=180) == legacy


def _rail_profile():
    return SymbolProfile(
        symbol_ref="PWR-5V_OUT", title="5V flag", body=(-5.0, 0.0, 5.0, 10.0), pins=[],
    )


def test_flag_row_callers_pass_rotation_and_build_field_has_other_net_flag_rows():
    prof = _rail_profile()
    book = {prof.symbol_ref: prof}
    symbol = types.SimpleNamespace(
        symbol_ref=prof.symbol_ref, net="5V_OUT", x=510.0, y=490.0, rotation=90.0,
    )
    glyph = flag_glyph_box(prof, rotation=90.0, anchor=(symbol.x, symbol.y))
    row = readability._flag_name_row(None, book, 0, symbol, glyph)
    assert row is not None
    assert (row[2] - row[0]) < (row[3] - row[1]), f"expected tall rotated row, got {row}"
    assert row == pytest.approx(
        _expected_horizontal_formula(glyph, (symbol.x, symbol.y), symbol.net, 90), abs=1e-9,
    )
    legacy_row = textmetrics.flag_name_box(
        glyph, (symbol.x, symbol.y), symbol.net, axis_up=(glyph[3] > symbol.y),
    )
    assert row != legacy_row

    ctx = types.SimpleNamespace(
        part_geoms=[],
        keepouts=(),
        baseline_boxes=(),
        presentation=types.SimpleNamespace(text_placement=""),
        flag_info=[
            ("OTHER_NET", (100.0, 100.0), (90.0, 95.0, 100.0, 105.0), (80.0, 100.0, 90.0, 110.0)),
            ("OWN_NET", (200.0, 200.0), (190.0, 195.0, 200.0, 205.0), (180.0, 200.0, 190.0, 210.0)),
        ],
        text_boxes=lambda: ([], None),
        baseline_geometry=None,
        all_pin_tips={},
        expected_net_of={},
        baseline_pins=[],
        pin_lines=[],
        segments=[],
    )
    field = agentadjusted._al_build_field(ctx, "OWN_NET")
    boxes = [tuple(b) for b in field.boxes]
    assert (79.5, 99.5, 90.5, 110.5) in boxes
    assert (179.5, 199.5, 190.5, 210.5) not in boxes
    assert (89.5, 94.5, 100.5, 105.5) in boxes
    assert (189.5, 194.5, 200.5, 205.5) in boxes


def _horizontal_resistor_profile():
    return SymbolProfile(
        symbol_ref="R_TEST", title="R", body=(-10.0, -5.0, 10.0, 5.0),
        pins=[
            SymbolPin(number="1", tip=(-20.0, 0.0), direction="left", length=10.0),
            SymbolPin(number="2", tip=(20.0, 0.0), direction="right", length=10.0),
        ],
    )


def test_agentadjusted_vertical_flag_preferred_on_horizontal_pin():
    r = _horizontal_resistor_profile()
    pwr = _rail_profile()
    book = {r.symbol_ref: r, pwr.symbol_ref: pwr}
    cs = CircuitSpec(
        parts=[SpecPart(id="R1", symbol_ref=r.symbol_ref, value="10k", lcsc="C1")],
        nets=[SpecNet(id="5V_OUT", cls="power", members=["R1.2"])],
    )
    # A rail net defaults to pin flags under railMode="pin-flags" (netPolicies only
    # overrides with "copper"/"label", and S-16 forbids "label" on a rail).
    prop = {
        "schema": agentadjusted.AGENT_LAYOUT_SCHEMA,
        "parts": [{"partId": "R1", "x": 200, "y": 200}],
        "railMode": "pin-flags",
        "netPolicies": {},
    }
    res = agentadjusted.plan_agent_adjusted_layout(
        prop, cs, PresentationSpec(), book, page_box=(0, 0, 600, 500),
    )
    assert res.ok is True, (res.refusal_reason, res.problems)
    assert res.layout is not None
    flags = [s for s in res.layout.power_symbols if s.net == "5V_OUT"]
    assert flags, "expected a rail flag on 5V_OUT"
    rotations = [int(round(s.rotation)) % 360 for s in flags]
    assert all(rot in (0, 180) for rot in rotations), (
        f"rail flag should prefer vertical rot 0/180, got {rotations}"
    )


def test_part_geom_value_box_covers_host_mpn_and_designator_width():
    base = _horizontal_resistor_profile()
    profile = SymbolProfile(
        symbol_ref=base.symbol_ref, title="ACT45B-510-2P-TL003", body=base.body,
        pins=base.pins,
        texts=[
            SymbolText(kind="reference", x=-8.0, y=12.0),
            SymbolText(kind="value", x=-8.0, y=-22.0),
        ],
    )
    mpn = "ACT45B-510-2P-TL003"
    raw = {
        kind: (text, box)
        for kind, text, box in textmetrics.symbol_rows(
            profile, (840.0, 480.0), reference="L1", value="51uH",
            pose=SymbolPose(rotation=180, mirror=True),
        )
    }
    assert "reference" in raw and "value" in raw, raw

    geom = agentadjusted._al_part_geom(
        profile, 840.0, 480.0, 180, True, "L1", "51uH", True, mpn=mpn,
    )
    vbox = next(b for kind, _t, b in geom["texts"] if kind == "value")
    rbox = next(b for kind, _t, b in geom["texts"] if kind == "reference")
    assert (vbox[2] - vbox[0]) >= textmetrics.render_width(mpn) - 1e-9
    assert vbox[0] == pytest.approx(raw["value"][1][0])
    assert vbox[1] == pytest.approx(raw["value"][1][1])
    assert vbox[3] == pytest.approx(raw["value"][1][3])
    assert (rbox[2] - rbox[0]) >= textmetrics.render_width("L10") - 1e-9
    assert rbox[0] == pytest.approx(raw["reference"][1][0])
    assert rbox[1] == pytest.approx(raw["reference"][1][1])
    assert vbox in geom["text_boxes"] and rbox in geom["text_boxes"]

    hidden = agentadjusted._al_part_geom(
        profile, 840.0, 480.0, 180, True, "L1", "51uH", False, mpn=mpn,
    )
    kinds = [kind for kind, _t, _b in hidden["texts"]]
    assert "value" not in kinds
    assert "reference" in kinds


def _wire_plan(*wires):
    return types.SimpleNamespace(
        change=types.SimpleNamespace(draw_wires=list(wires), draw_flags=[]),
    )


def _wire_geometry(line_coords):
    return {
        "components": [],
        "wires": [{"state": {"Line": list(line_coords), "Net": ""}}],
        "netlabels": [],
    }


def test_wire_problems_host_segment_pairs_do_not_bridge_air_gap():
    wire = PlanDrawWire(net="SIG", points=[(0, 0), (30, 0)], purpose="")
    assert not drawapply.wire_carries_its_name(wire)
    plan = _wire_plan(wire)

    air_gap = _wire_geometry([0, 0, 5, 0, 25, 0, 30, 0])
    problems = drawapply._wire_problems(plan, air_gap)
    assert problems, "expected _wire_problems to report the 20-unit air gap, got []"

    # Positive control: two touching real copper segments, 4 points (even).
    touching = _wire_geometry([0, 0, 15, 0, 15, 0, 30, 0])
    assert drawapply._wire_problems(plan, touching) == []

    # Odd-count point list is a continuous hand-written polyline path.
    l_wire = PlanDrawWire(net="SIG", points=[(0, 0), (30, 0), (30, 30)], purpose="")
    l_plan = _wire_plan(l_wire)
    odd_path = _wire_geometry([0, 0, 30, 0, 30, 30])
    assert drawapply._wire_problems(l_plan, odd_path) == []