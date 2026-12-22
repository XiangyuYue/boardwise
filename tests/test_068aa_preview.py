"""Fallback numbers can clear a short horizontal lead only on an empty row."""
from copy import deepcopy
from xml.etree import ElementTree as ET

import pytest

from boardwise.core.layoutplan import (
    LayoutJunction, LayoutLabel, LayoutPart, LayoutPlan, LayoutPowerSymbol,
    LayoutSegment, LayoutText,
)
from boardwise.core.symbolprofile import SymbolPin, SymbolProfile
from boardwise.core.textmetrics import pin_rows
from boardwise.engines import svgpreview


def pair():
    plan = LayoutPlan(parts=[LayoutPart(part_id="R1", symbol_ref="R", x=120, y=100)])
    book = {"R": SymbolProfile(
        symbol_ref="R", body=(-10, -5, 10, 5),
        pins=[SymbolPin(number="1", tip=(-20, 0)), SymbolPin(number="2", tip=(20, 0))],
    )}
    return plan, book


def render(plan, book, *, top=200, scale=1.0, **options):
    before = deepcopy((plan, book))
    root = ET.fromstring(svgpreview.render_svg(
        plan, book, page_box=(0, 0, 240, top), scale=scale, **options,
    ))
    assert (plan, book) == before
    return root


def centres(root, *, top=200, scale=1.0):
    found = {}
    for t in root.iter():
        key = t.get("data-pin-number")
        if key is not None:
            assert key == t.text and key not in found and t.get("text-anchor") == "middle"
            size = float(t.get("font-size")) / scale
            found[key] = (float(t.get("x")) / scale, top - float(t.get("y")) / scale + .35 * size, size)
    return found


@pytest.mark.parametrize("scale", [1.0, 2.0])
@pytest.mark.parametrize("mirror", [False, True])
def test_free_numbers_clear_their_leads_without_changing_the_pin_geometry(scale, mirror):
    plan, book = pair()
    plan.parts[0].mirror = mirror
    plan.segments = [LayoutSegment(net="N", points=[(55, 100), (100, 100)])]
    plan.texts = [LayoutText(kind="value", text="10k", bbox=(97, 84, 115, 94))]
    root = render(plan, book, scale=scale)
    rows = centres(root, scale=scale)
    assert set(rows) == {"1", "2"}
    leads = {t.get("data-pin-lead"): tuple(float(t.get(k)) / scale for k in ("x1", "y1", "x2", "y2"))
             for t in root.iter() if t.get("data-pin-lead")}
    for number, left in [("1", not mirror), ("2", mirror)]:
        assert leads[number] == ((100, 100, 110, 100) if left else (140, 100, 130, 100))
        assert rows[number] == pytest.approx((105 if left else 135, 105.5, 9), abs=.001)
    assert sum(t.text == "10k" for t in root.iter()) == 1


@pytest.mark.parametrize("obstacle", ["wire", "text", "label", "junction", "flag", "body", "body-first"])
def test_an_occupied_row_keeps_only_the_blocked_number_in_place(obstacle):
    plan, book = pair()
    if obstacle == "wire":
        # Neither endpoint lies inside the glyph, the middle of a run crosses it.
        plan.segments = [LayoutSegment(net="N", points=[(80, 122), (80, 106), (109, 106)])]
    elif obstacle == "text":
        plan.texts = [LayoutText(kind="reference", text="R1", bbox=(111, 111, 99, 101))]
    elif obstacle == "label":
        plan.labels = [LayoutLabel(net="FB", text="FB", x=91, y=106, bbox=(99, 101, 111, 111))]
    elif obstacle == "junction":
        plan.junctions = [LayoutJunction(net="N", x=104, y=108)]
    elif obstacle == "flag":
        plan.power_symbols = [LayoutPowerSymbol(symbol_ref="FLAG", net="V", x=104, y=106)]
    else:
        book["B"] = SymbolProfile(symbol_ref="B", body=(-2, -2, 2, 2))
        plan.parts.insert(int(obstacle == "body"), LayoutPart(part_id="B1", symbol_ref="B", x=105, y=107))
    rows = centres(render(plan, book))
    assert rows["1"] == pytest.approx((105, 100, 9), abs=.001)
    assert rows["2"] == pytest.approx((135, 105.5, 9), abs=.001)


def test_no_room_at_page_edge():
    rows = centres(render(*pair(), top=108), top=108)
    assert rows["1"] == pytest.approx((105, 100, 9), abs=.001)
    assert rows["2"] == pytest.approx((135, 100, 9), abs=.001)


def test_measured_number_stays_at_its_calibrated_location():
    plan, book = pair()
    profile = book["R"]
    profile.pin_text_offsets = {"number": (9.5, -.915)}
    profile.pin_text_kinds = {"1": ("number",)}
    root = render(plan, book)
    row, = [t for t in root.iter() if t.get("data-pin-text") == "pinNumber"]
    (_, _, (a, b, c, d)), = pin_rows(profile, (120, 100))
    assert row.text == "1"
    assert float(row.get("x")) == pytest.approx((a+c)/2, abs=.001)
    assert float(row.get("y")) == pytest.approx(200-(b+d)/2+3, abs=.001)
    assert centres(root) == {}


@pytest.mark.parametrize("kind", ["dense", "placeholder", "too-short", "vertical"])
def test_other_diagnostics_keep_their_original_pin_row(kind):
    plan, book = pair()
    profile = book["R"]
    if kind == "dense":
        profile.pins[1].tip = (-20, 5)
    elif kind == "placeholder":
        profile.body = (-10, 0, 10, 0)
    elif kind == "too-short":
        profile.pins[0].tip = (-17, 0)
    else:
        plan.parts[0].rotation = 90
    root = render(plan, book)
    x, y, _ = centres(root)["1"]
    lead, = [t for t in root.iter() if t.get("data-pin-lead") == "1"]
    assert y == pytest.approx(200 - (float(lead.get("y1")) + float(lead.get("y2"))) / 2, abs=.001)
    if kind == "vertical":
        assert x > 120


@pytest.mark.parametrize("reverse", [False, True])
def test_raised_number_must_clear_its_neighbours_original_row(reverse):
    plan, book = pair()
    book["S"] = deepcopy(book["R"])
    book["S"].symbol_ref = "S"
    for pin, number in zip(book["S"].pins, ["3", "4"]):
        pin.number = number
    plan.parts.append(LayoutPart(part_id="S1", symbol_ref="S", x=120, y=112))
    if reverse:
        plan.parts.reverse()
    rows = centres(render(plan, book))
    assert rows["1"] == pytest.approx((105, 100, 9), abs=.001)
    assert rows["2"] == pytest.approx((135, 100, 9), abs=.001)
    assert rows["3"] == pytest.approx((105, 117.5, 9), abs=.001)
    assert rows["4"] == pytest.approx((135, 117.5, 9), abs=.001)
