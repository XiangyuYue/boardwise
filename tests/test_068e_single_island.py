"""068E: a symbol's own value row that encloses its pad must not refuse the flag.

The 068D1c single-island probe measured the shape: the optocoupler's ``C1`` at
270 degrees has its value row strictly around its own ``C1.2`` tip, and both the
flag ladder and the MCU stop on the same sentence ("no lead fits anywhere around
that pad"). Under ``textPlacement: native-attr`` the landing *may* move that row,
so the compiler hands a row that encloses its own pad back to the ordinary text
ladder; without the switch the host's row is not the compiler's to move and the
pad is still refused — with the row named in the refusal.

The fixtures are this file's own: a tiny three-part host island whose capacitor
carries the declared row geometry. Nothing under ``tests/fixtures/`` or the
local ``.tmp_*`` inputs is read.
"""

from __future__ import annotations

import copy

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolProfile, SymbolPose
from boardwise.core.textmetrics import render_width
from boardwise.engines import drawcompiler as dc

NATIVE = "native-attr"
ORIGINS = {"U1": (300.0, 300.0), "C1": (100.0, 100.0), "R1": (200.0, 100.0)}
POSES = {part_id: SymbolPose(0, False) for part_id in ORIGINS}


def _pin(number, tip, direction):
    return {"number": number, "name": number, "tip": list(tip),
            "direction": direction, "length": 10.0, "pinType": "passive"}


def _symbol(ref, body, pins, texts):
    return {
        "kind": "boardwise-symbol-profile", "profileVersion": 1,
        "symbolRef": ref, "title": ref, "body": list(body), "pins": pins,
        "texts": texts, "source": "test fixture (068E single island)",
    }


def _book(value_y: float = -25.0):
    """The host and its two satellites; ``C1``'s value sits at ``value_y``."""
    payloads = {
        "XMCU": _symbol(
            "XMCU", [-70.0, -70.0, 70.0, 90.0],
            [_pin("VDD", [-80.0, 70.0], "left"),
             _pin("VSS", [-80.0, 60.0], "left"),
             _pin("BOOT0", [-80.0, 50.0], "left"),
             _pin("V33R", [80.0, 70.0], "right"),
             _pin("VSSR", [80.0, 60.0], "right")],
            [{"kind": "reference", "x": -60.0, "y": 95.0},
             {"kind": "value", "x": -60.0, "y": 85.0}]),
        "C": _symbol(
            "C", [-5.5, -8.5, 5.5, 8.5],
            [_pin("1", [0.0, 20.0], "up"), _pin("2", [0.0, -20.0], "down")],
            [{"kind": "reference", "x": -10.0, "y": 5.0},
             {"kind": "value", "x": -10.0, "y": value_y}]),
        "R": _symbol(
            "R", [-10.5, -4.5, 10.5, 4.5],
            [_pin("1", [-20.0, 0.0], "left"), _pin("2", [20.0, 0.0], "right")],
            [{"kind": "reference", "x": -10.0, "y": 5.0},
             {"kind": "value", "x": -10.0, "y": -15.0}]),
    }
    book = {
        ref: SymbolProfile.from_dict(copy.deepcopy(payload))
        for ref, payload in payloads.items()
    }
    book["PWR-3V3"] = SymbolProfile(
        symbol_ref="PWR-3V3", title="PWR-3V3", body=(-6.0, 0.0, 6.0, 18.0), pins=[])
    book["PWR-GND"] = SymbolProfile(
        symbol_ref="PWR-GND", title="PWR-GND", body=(-10.0, 0.0, 10.0, -19.0), pins=[])
    return book


def _circuit():
    return CircuitSpec.from_dict({
        "parts": [
            {"id": "U1", "symbolRef": "XMCU", "value": "XMCU",
             "provenance": "verified_recipe"},
            {"id": "C1", "symbolRef": "C", "value": "100nF",
             "provenance": "verified_recipe"},
            {"id": "R1", "symbolRef": "R", "value": "10k",
             "provenance": "verified_recipe"},
        ],
        "nets": [
            {"id": "3V3", "class": "power",
             "members": ["U1.VDD", "U1.V33R", "C1.1"],
             "provenance": "verified_recipe"},
            {"id": "GND", "class": "gnd",
             "members": ["U1.VSS", "U1.VSSR", "C1.2", "R1.2"],
             "provenance": "verified_recipe"},
            {"id": "BOOT0", "class": "signal",
             "members": ["U1.BOOT0", "R1.1"],
             "provenance": "verified_recipe"},
        ],
    })


def _spec(native: bool, side: str = ""):
    body = {
        "grammarRef": "ic-periphery",
        "modules": [{"id": "host", "parts": ["U1", "C1", "R1"],
                     "role": "host island", "grammarRef": "ic-periphery",
                     "core": "U1"}],
    }
    if native:
        body["textPlacement"] = NATIVE
    if side:
        body["partTexts"] = {"C1": side}
    return PresentationSpec.from_dict(body)


def _context(native: bool, *, value_y: float = -25.0, side: str = ""):
    circuit, spec, book = _circuit(), _spec(native, side), _book(value_y)
    binding = dc.bind_grammar(circuit, spec, book)
    assert binding.ok, [item.detail for item in binding.failures]
    binding = dc._with_panel_groups(binding, spec, circuit)
    prepared = dc._prepare(
        circuit, spec, binding, book, dc.CompileBudget(max_candidates=4))
    assert prepared.context is not None, [f.detail for f in prepared.failures]
    return prepared.context


def _placement():
    return dc._Placement(origins=dict(ORIGINS), poses=dict(POSES))


def _rows(ctx, placed):
    occupied, walls = dc._seat_first_text_inputs(ctx, placed)
    texts, failure = dc._part_texts(ctx, placed, occupied, walls)
    assert failure is None, (failure.category, failure.detail)
    return [(item.kind, item.text, item.bbox) for item in texts
            if item.part_id == "C1"]


def _declared(ctx):
    return dc._declared_rows(
        ctx, "C1", ctx.profile("C1"), POSES["C1"], ORIGINS["C1"])


def _covers(box, point):
    return box[0] < point[0] < box[2] and box[1] < point[1] < box[3]


def _own_tips(ctx):
    profile = ctx.profile("C1")
    return [dc._posed(pin.tip, POSES["C1"], ORIGINS["C1"])
            for pin in profile.pins]


def test_the_fixture_really_has_a_value_row_around_its_own_pad():
    """The measurement the batch rests on, restated from the profile alone."""
    ctx = _context(native=False)
    declared = _declared(ctx)
    value = [row for row in declared if row[0] == "value"][0]
    assert value[1] == "100nF"
    assert _covers(value[2], (ORIGINS["C1"][0], ORIGINS["C1"][1] - 20.0))
    assert value[2] == (
        ORIGINS["C1"][0] - 10.0, ORIGINS["C1"][1] - 25.0,
        ORIGINS["C1"][0] - 10.0 + render_width("100nF"),
        ORIGINS["C1"][1] - 25.0 + 10.0,
    )


def test_the_default_keeps_the_symbols_row_even_when_it_covers_its_pad():
    """No switch: the host prints its own row, so the compiler must not move it."""
    ctx = _context(native=False)
    assert _rows(ctx, _placement()) == _declared(ctx)


def test_native_without_part_texts_seats_a_row_that_covers_its_own_pad_clear():
    ctx = _context(native=True)
    rows = _rows(ctx, _placement())
    tips = _own_tips(ctx)
    assert rows != _declared(ctx)
    assert all(not _covers(box, tip) for _kind, _text, box in rows for tip in tips)


def test_native_keeps_the_declared_rows_when_none_covers_a_pad():
    ctx = _context(native=True, value_y=-15.0)
    assert _rows(ctx, _placement()) == _declared(ctx)


def test_native_keeps_a_row_touching_the_tip_at_its_boundary():
    ctx = _context(native=True, value_y=-20.0)
    assert _rows(ctx, _placement()) == _declared(ctx)


def test_automatic_reseat_preserves_the_measured_value_and_row_set():
    ctx = _context(native=True)
    profile = ctx.profile('C1')
    profile.value_row = 'CAL-220nF'
    profile.texts = [t for t in profile.texts if t.kind == 'value']
    rows = _rows(ctx, _placement())
    assert rows != _declared(ctx)
    assert [(role, text) for role, text, _ in rows] == [('value', 'CAL-220nF')]


def test_compile_explains_the_obstructing_row_on_the_actual_ground_pin():
    result = dc.compile(_circuit(), _spec(False), _book(),
                        budget=dc.CompileBudget(page_box=(0, 0, 1170, 825)))
    assert not result.candidates
    refusal = result.failures[0]
    assert refusal.subject == 'GND' and 'C1.2' in refusal.detail
    assert "value row '100nF'" in refusal.detail and 'native-attr' in refusal.action


def test_a_stated_side_keeps_using_the_ladder():
    ctx = _context(native=True, side="left")
    rows = _rows(ctx, _placement())
    assert rows != _declared(ctx)
    assert all(not _covers(box, tip) for _kind, _text, box in rows
               for tip in _own_tips(ctx))


def test_the_refusal_names_the_covering_row_and_offers_native_attr():
    ctx = _context(native=False)
    point = (ORIGINS["C1"][0], ORIGINS["C1"][1] - 20.0)
    pressed = dc._declared_row_on_pin(ctx, _placement(), "C1.2", point)
    assert pressed is not None and pressed[0] == "value" and pressed[1] == "100nF"
    # Under `native-attr` that row is already re-seated by the text pass, so the
    # original anchor is no longer what the page prints: no hint about it.
    assert dc._declared_row_on_pin(
        _context(native=True), _placement(), "C1.2", point) is None
    failure = dc._flag_on_pin_refusal(
        "GND", "C1.2", point, pressed=pressed)
    assert "value row '100nF'" in failure.detail
    assert "strictly encloses" in failure.detail
    assert "native-attr" in failure.action


def test_a_refusal_without_a_pressing_row_keeps_its_plain_reason():
    ctx = _context(native=True, value_y=-15.0)
    assert dc._declared_row_on_pin(
        ctx, _placement(), "C1.2", (100.0, 80.0)) is None
    failure = dc._flag_on_pin_refusal("GND", "C1.2", (100.0, 80.0))
    assert "value row" not in failure.detail
    assert "native-attr" not in failure.action
