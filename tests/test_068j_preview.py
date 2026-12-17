"""068J: the offline SVG preview's diagnostic layer.

These cases pin the three defects 068I's preview made visible, and the
diagnostic additions that keep the drawing readable without changing any
electrical fact:

* a rail flag's name is painted in the host-measured row from
  ``textmetrics.flag_name_box`` (on the far side of the glyph), after the
  opaque part bodies, not at a fixed ``+6/-4`` offset that a neighbouring
  part can cover;
* a fallback pin number is centred on its own pin row (the old baseline put
  the glyph centre 6.25 units above the pin, at a 10-unit pitch), is centred
  as a string so multi-digit numbers stay on their lead, and a real pin name
  is shown inside the body when it fits and cannot collide with the
  opposite side;
* a zero-width or zero-height body is drawn as an explicitly dashed
  diagnostic placeholder with the pins' leads reaching it, instead of a
  zero-dimension rectangle SVG/Qt drops silently.

Measured pin rows and captured native art keep their precedence: a part with
native art gets none of these diagnostic overlays.
"""

from __future__ import annotations

from xml.etree import ElementTree as ET

import pytest

from boardwise.core.layoutplan import (
    LayoutPart,
    LayoutPlan,
    LayoutPowerSymbol,
    LayoutSegment,
)
from boardwise.core.symbolprofile import SymbolPin, SymbolProfile, flag_glyph_box
from boardwise.core.textmetrics import advance, flag_name_box
from boardwise.engines import svgpreview

SVG = "{http://www.w3.org/2000/svg}"
PAGE = (0.0, 0.0, 240.0, 200.0)


def _root(svg: str) -> ET.Element:
    return ET.fromstring(svg)


def _canvas_y(svg_y: float, page: tuple[float, float, float, float] = PAGE) -> float:
    return page[3] - svg_y


def _num(node: ET.Element, name: str) -> float:
    return float(node.get(name) or 0.0)


# --------------------------------------------------------------- flag naming


def _flag_profiles() -> dict[str, SymbolProfile]:
    return {
        "PWR-VCC_3V3": SymbolProfile(
            symbol_ref="PWR-VCC_3V3",
            body=(-5.5, 0.0, 5.5, 10.5),
        ),
        # A neighbouring part body drawn over the old fixed-offset flag name.
        "R0603": SymbolProfile(
            symbol_ref="R0603",
            body=(-8.0, -3.0, 8.0, 3.0),
            pins=[
                SymbolPin(number="1", tip=(-18.0, 0.0)),
                SymbolPin(number="2", tip=(18.0, 0.0)),
            ],
        ),
    }


def _flag_plan() -> LayoutPlan:
    return LayoutPlan(
        parts=[LayoutPart(part_id="R2", symbol_ref="R0603", x=80.0, y=115.0)],
        power_symbols=[
            LayoutPowerSymbol(
                symbol_ref="PWR-VCC_3V3", net="VCC_3V3", x=45.0, y=110.0, rotation=0.0
            )
        ],
    )


def test_a_rail_flag_name_is_painted_at_the_measured_flag_name_box() -> None:
    profiles = _flag_profiles()
    plan = _flag_plan()
    root = _root(svgpreview.render_svg(plan, profiles, page_box=PAGE))
    flag = next(n for n in root.iter(f"{SVG}text") if (n.text or "") == "VCC_3V3")

    glyph = flag_glyph_box(profiles["PWR-VCC_3V3"], rotation=0.0, anchor=(45.0, 110.0))
    assert glyph is not None
    box = flag_name_box(glyph, (45.0, 110.0), "VCC_3V3", axis_up=glyph[3] > 110.0)
    assert box is not None

    assert flag.get("text-anchor") == "middle"
    assert _num(flag, "x") == pytest.approx((box[0] + box[2]) / 2.0, abs=1e-3)
    assert _num(flag, "y") == pytest.approx(PAGE[3] - (box[1] + 3.0), abs=1e-3)
    assert flag.get("font-size") == f"{svgpreview.NATIVE_TEXT_FONT_SIZE:g}"
    # The old fixed top-right offset (+6, -4) is not the measured row.
    assert _num(flag, "x") != pytest.approx(45.0 + 6.0, abs=0.5)
    assert _num(flag, "y") != pytest.approx(PAGE[3] - 110.0 - 4.0, abs=0.5)


def test_a_hanging_rail_flag_name_is_below_its_glyph_not_above_the_anchor() -> None:
    profiles = _flag_profiles()
    plan = LayoutPlan(
        power_symbols=[
            LayoutPowerSymbol(
                symbol_ref="PWR-VCC_3V3", net="VCC_3V3", x=45.0, y=110.0, rotation=180.0
            )
        ]
    )
    root = _root(svgpreview.render_svg(plan, profiles, page_box=PAGE))
    flag = next(n for n in root.iter(f"{SVG}text") if (n.text or "") == "VCC_3V3")
    glyph = flag_glyph_box(profiles["PWR-VCC_3V3"], rotation=180.0, anchor=(45.0, 110.0))
    assert glyph is not None
    assert glyph[3] <= 110.0  # the glyph hangs below the connection
    box = flag_name_box(glyph, (45.0, 110.0), "VCC_3V3", axis_up=glyph[3] > 110.0)
    assert box is not None
    assert _num(flag, "y") == pytest.approx(PAGE[3] - (box[1] + 3.0), abs=1e-3)
    assert box[1] < glyph[1]  # far side of the glyph from the connection
    assert flag.get("text-anchor") == "middle"


def test_the_flag_name_is_painted_after_the_neighbouring_part_body() -> None:
    """The old order put every flag name under the opaque part bodies."""
    root = _root(svgpreview.render_svg(_flag_plan(), _flag_profiles(), page_box=PAGE))
    children = list(root)
    flag_index = next(
        i
        for i, node in enumerate(children)
        if node.tag == f"{SVG}text" and (node.text or "") == "VCC_3V3"
    )
    body_index = next(
        i
        for i, node in enumerate(children)
        if node.tag == f"{SVG}rect"
        and node.get("fill") == svgpreview._COLOURS["body"]
        and node.get("stroke") == svgpreview._COLOURS["bodyEdge"]
        and node.get("stroke-dasharray") is None
    )
    assert body_index < flag_index


# ------------------------------------------------------------- pin diagnostics


def _mcu_profiles() -> dict[str, SymbolProfile]:
    return {
        "MCU": SymbolProfile(
            symbol_ref="MCU",
            body=(-20.0, -20.0, 20.0, 20.0),
            pins=[
                SymbolPin(number="7", name="NRST", tip=(-30.0, 15.0)),
                SymbolPin(number="8", name="PC0", tip=(-30.0, 5.0)),
                SymbolPin(number="15", name="VSS", tip=(-30.0, -5.0)),
                SymbolPin(number="16", name="VDD", tip=(-30.0, -15.0)),
            ],
        )
    }


def _mcu_root() -> ET.Element:
    plan = LayoutPlan(parts=[LayoutPart(part_id="U1", symbol_ref="MCU", x=120.0, y=100.0)])
    return _root(svgpreview.render_svg(plan, _mcu_profiles(), page_box=PAGE))


def test_fallback_pin_numbers_are_centred_on_their_own_pin_row() -> None:
    root = _mcu_root()
    numbers = {
        node.get("data-pin-number"): node
        for node in root.iter(f"{SVG}text")
        if node.get("data-pin-number")
    }
    assert set(numbers) == {"7", "8", "15", "16"}
    pins = _mcu_profiles()["MCU"].pins
    for pin in pins:
        node = numbers[pin.number]
        font = _num(node, "font-size")
        baseline_canvas = _canvas_y(_num(node, "y"))
        glyph_centre = baseline_canvas + 0.35 * font
        assert glyph_centre == pytest.approx(100.0 + pin.tip[1], abs=0.6), pin.number
        # Centred as a string on the visible lead (-30 .. -20 in local x).
        assert node.get("text-anchor") == "middle"
        assert _num(node, "x") == pytest.approx(120.0 - 25.0, abs=1e-3), pin.number
        # Dense pitch shrinks the fallback glyph instead of letting it overlap.
        assert font <= 10.0 * 0.85 + 1e-9


def test_fallback_pin_numbers_at_a_dense_pitch_do_not_overlap() -> None:
    root = _mcu_root()
    boxes: list[tuple[float, float, float, float]] = []
    for node in root.iter(f"{SVG}text"):
        if not node.get("data-pin-number"):
            continue
        text = node.text or ""
        font = _num(node, "font-size")
        half_w = advance(text, font_px=font) / 2.0
        centre_x = _num(node, "x")
        centre_y = _canvas_y(_num(node, "y")) + 0.35 * font
        boxes.append((centre_y - font / 2.0, centre_x - half_w, centre_y + font / 2.0, centre_x + half_w))
    assert len(boxes) == 4
    for i, first in enumerate(boxes):
        for second in boxes[i + 1 :]:
            overlap_y = min(first[2], second[2]) - max(first[0], second[0])
            overlap_x = min(first[3], second[3]) - max(first[1], second[1])
            assert not (overlap_y > 0 and overlap_x > 0), (first, second)


def test_compact_tip_distinguishes_an_inline_pin_from_a_near_miss_and_a_turn():
    plan = LayoutPlan(
        parts=[LayoutPart(part_id="U1", symbol_ref="MCU", x=120.0, y=100.0)],
        segments=[
            LayoutSegment(net="A", points=[(70, 115), (95, 115)]),
            LayoutSegment(net="B", points=[(65, 105), (85, 105), (85, 95), (90, 95)]),
        ],
    )
    root = _root(svgpreview.render_svg(plan, _mcu_profiles(), page_box=PAGE, scale=2))
    marks = {_num(n, 'cy'): n for n in root.iter(f'{SVG}circle') if _num(n, 'cx') == 180}
    inline, near, end = (marks[y] for y in (170, 190, 210))
    assert inline.get('fill') == end.get('fill') == svgpreview._COLOURS['wire']
    assert _num(inline, 'r') > _num(end, 'r') > 2.2
    assert near.get('fill') == svgpreview._COLOURS['page']
    assert near.get('stroke') == svgpreview._COLOURS['pin']
    assert _num(near, 'r') + _num(near, 'stroke-width') / 2 < 4
    assert not plan.junctions


def test_compact_tip_never_creates_a_dot_at_a_foreign_crossing_or_direct_flag():
    plan = LayoutPlan(
        parts=[LayoutPart(part_id="U1", symbol_ref="MCU", x=120.0, y=100.0)],
        segments=[
            LayoutSegment(net="A", points=[(70, 115), (95, 115)]),
            LayoutSegment(net="B", points=[(90, 112), (90, 118)]),
        ],
        power_symbols=[LayoutPowerSymbol(symbol_ref="PWR", net="V", x=90, y=105)],
    )
    root = _root(svgpreview.render_svg(plan, _mcu_profiles(), page_box=PAGE))
    tips = [n for n in root.iter(f'{SVG}circle') if _num(n, 'cx') == 90
            and _num(n, 'cy') in (85, 95) and n.get('fill') != svgpreview._COLOURS['flag']]
    assert len(tips) == 2
    assert all(n.get('fill') == svgpreview._COLOURS['pin'] for n in tips)
    assert not plan.junctions


def test_default_diagnostic_pins_show_real_pin_names_that_fit_inside_the_body() -> None:
    root = _mcu_root()
    names = {
        node.get("data-pin-name"): node
        for node in root.iter(f"{SVG}text")
        if node.get("data-pin-name")
    }
    assert set(names) == {"NRST", "PC0", "VSS", "VDD"}
    pins = _mcu_profiles()["MCU"].pins
    for pin in pins:
        node = names[pin.name]
        font = _num(node, "font-size")
        assert node.get("text-anchor") == "start"
        left = _num(node, "x")
        assert left == pytest.approx(120.0 - 20.0 + 0.5, abs=1e-3)
        assert left + advance(pin.name, font_px=font) <= 120.0  # inside the left half
        centre = _canvas_y(_num(node, "y")) + 0.35 * font
        assert centre == pytest.approx(100.0 + pin.tip[1], abs=0.6)


def test_a_pin_name_that_does_not_fit_the_body_is_not_printed() -> None:
    profiles = {
        "MCU": SymbolProfile(
            symbol_ref="MCU",
            body=(-30.0, -10.0, 30.0, 10.0),
            pins=[
                SymbolPin(
                    number="7",
                    name="AN_EXTREMELY_LONG_PIN_NAME_THAT_CANNOT_FIT",
                    tip=(-40.0, 0.0),
                )
            ],
        )
    }
    plan = LayoutPlan(parts=[LayoutPart(part_id="U1", symbol_ref="MCU", x=120.0, y=100.0)])
    root = _root(svgpreview.render_svg(plan, profiles, page_box=PAGE))
    assert not [n for n in root.iter(f"{SVG}text") if n.get("data-pin-name")]
    assert [n for n in root.iter(f"{SVG}text") if n.get("data-pin-number") == "7"]


# ------------------------------------------------------- zero-area body / lead


def _c0805_profiles() -> dict[str, SymbolProfile]:
    return {
        "C0805": SymbolProfile(
            symbol_ref="C0805",
            body=(-10.0, 0.0, 10.0, 0.0),
            pins=[
                SymbolPin(number="1", name="1", tip=(-20.0, 0.0)),
                SymbolPin(number="2", name="2", tip=(20.0, 0.0)),
            ],
        )
    }


def _c0805_svg(*, rotation: float = 0.0) -> str:
    plan = LayoutPlan(
        parts=[
            LayoutPart(
                part_id="C5", symbol_ref="C0805", x=120.0, y=100.0, rotation=rotation
            )
        ]
    )
    return svgpreview.render_svg(plan, _c0805_profiles(), page_box=PAGE)


def test_a_zero_height_body_is_a_visible_diagnostic_placeholder() -> None:
    root = _root(_c0805_svg())
    placeholders = [
        node
        for node in root.iter(f"{SVG}rect")
        if node.get("data-body-diagnostic") == "zero-height"
    ]
    assert len(placeholders) == 1
    placeholder = placeholders[0]
    assert _num(placeholder, "width") == pytest.approx(20.0)
    assert _num(placeholder, "height") > 0.0
    assert placeholder.get("stroke-dasharray")
    assert placeholder.get("fill") == svgpreview._COLOURS["body"]
    assert placeholder.get("stroke") == svgpreview._COLOURS["bodyEdge"]
    # No invisible zero-dimension diagnostic body rectangle is emitted.
    for rect in root.iter(f"{SVG}rect"):
        if rect.get("stroke") == svgpreview._COLOURS["bodyEdge"]:
            assert _num(rect, "width") > 0.0 and _num(rect, "height") > 0.0


def test_a_zero_width_body_is_a_visible_diagnostic_placeholder() -> None:
    root = _root(_c0805_svg(rotation=90.0))
    placeholders = [
        node
        for node in root.iter(f"{SVG}rect")
        if node.get("data-body-diagnostic") == "zero-width"
    ]
    assert len(placeholders) == 1
    placeholder = placeholders[0]
    assert _num(placeholder, "height") == pytest.approx(20.0)
    assert _num(placeholder, "width") > 0.0
    assert placeholder.get("stroke-dasharray")
    assert "zero-extent" in " ".join(root.itertext())


def test_ground_mark_hangs_inside_the_measured_frame():
    profile = SymbolProfile(symbol_ref="PWR-GND", body=(-10, 0, 10, 19))
    plan = LayoutPlan(power_symbols=[LayoutPowerSymbol(symbol_ref="PWR-GND", net="GND", x=50, y=100)])
    root = _root(svgpreview.render_svg(plan, {"PWR-GND": profile}, page_box=PAGE))
    mark, = [n for n in root.iter(f"{SVG}path") if n.get("data-flag-glyph") == "ground"]
    assert mark.get("d").startswith("M50.000 100.000 V109.500")
    assert mark.get("d").count(" H") == 3


def test_short_leads_do_not_delete_numbers_or_print_over_the_dot():
    root = _mcu_root()
    for node in root.iter(f"{SVG}text"):
        number = node.get("data-pin-number")
        if number:
            assert node.get("fill") != svgpreview._COLOURS["pin"]
            assert advance(number, font_px=_num(node, "font-size")) <= 10 - 2.2 + 1e-4
    profile = _mcu_profiles()["MCU"]
    profile.body = (-29, -20, 29, 20)
    plan = LayoutPlan(parts=[LayoutPart(part_id="U1", symbol_ref="MCU", x=120, y=100)])
    root = _root(svgpreview.render_svg(plan, {"MCU": profile}, page_box=PAGE))
    assert [n.text for n in root.iter(f"{SVG}text") if n.get("data-pin-number")] == ["7", "8", "15", "16"]


def test_pin_leads_join_each_tip_to_the_visible_body() -> None:
    root = _root(_c0805_svg())
    leads = {
        node.get("data-pin-lead"): node
        for node in root.iter(f"{SVG}line")
        if node.get("data-pin-lead")
    }
    assert set(leads) == {"1", "2"}
    for number, tip_x, body_x in (("1", 100.0, 110.0), ("2", 140.0, 130.0)):
        lead = leads[number]
        assert _num(lead, "x1") == pytest.approx(tip_x)
        assert _num(lead, "x2") == pytest.approx(body_x)
        assert _num(lead, "y1") == pytest.approx(_num(lead, "y2"))
        assert _canvas_y(_num(lead, "y1")) == pytest.approx(100.0)
        assert lead.get("stroke") == svgpreview._COLOURS["pin"]


def test_a_normal_body_gets_real_pin_leads_but_no_placeholder() -> None:
    root = _mcu_root()
    assert not [n for n in root.iter(f"{SVG}rect") if n.get("data-body-diagnostic")]
    leads = [n for n in root.iter(f"{SVG}line") if n.get("data-pin-lead")]
    assert len(leads) == 4
    for lead in leads:
        assert _num(lead, "x1") < _num(lead, "x2") == pytest.approx(120.0 - 20.0)
        assert _num(lead, "x1") == pytest.approx(120.0 - 30.0)


def test_native_art_keeps_precedence_over_every_diagnostic_overlay() -> None:
    art_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-15 -10 30 20">'
        '<g c_partid="part"><path d="M -10 0 h 20" style="stroke:#880000;fill:none"/></g>'
        "</svg>"
    )
    art = svgpreview.NativeSymbolArt(
        symbol_ref="C0805",
        rotation=0.0,
        mirror=False,
        svg=art_svg,
        source="068j synthetic native art",
    )
    plan = LayoutPlan(
        parts=[LayoutPart(part_id="C5", symbol_ref="C0805", x=120.0, y=100.0)]
    )
    root = _root(
        svgpreview.render_svg(plan, _c0805_profiles(), page_box=PAGE, native_art=[art])
    )
    assert [n for n in root.iter() if n.get("data-native-part") == "C5"]
    assert not [n for n in root.iter(f"{SVG}rect") if n.get("data-body-diagnostic")]
    assert not [n for n in root.iter(f"{SVG}line") if n.get("data-pin-lead")]
    assert not [n for n in root.iter(f"{SVG}text") if n.get("data-pin-name")]
    assert not [n for n in root.iter(f"{SVG}text") if n.get("data-pin-number")]
