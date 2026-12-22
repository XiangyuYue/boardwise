"""068G3: a role sibling of the routed net is not a foreign obstacle.

``_blocked_points`` is the router's wall set. Its member test must use the same
node the rest of the compiler already builds with ``_sibling_members``: the
undeclared same-role VDD/GND pads of a net belong to that net and are not walls
for it. Everything the spec says keeps its own wall: an explicit NC (even one
carrying the same role), a pin on another net, an unlisted pin, the other
rail's sibling, and any foreign wire vertex / label anchor / flag anchor.

The fixture is a real ``SymbolProfile`` and a real ``_prepare`` context; the
siblings are produced by the production ``_sibling_members``, never passed in
by hand. Frozen (pre-068G3) the two sibling-wall tests fail; the explicit NC /
foreign-pin test and the coincident-foreign-object controls pass on both trees
and guard the membership fix against deleting a coordinate after the fact.
"""

from __future__ import annotations

import pytest

from boardwise.core.circuitspec import (
    CircuitSpec,
    SpecNet,
    SpecNoConnect,
    SpecPart,
)
from boardwise.core.layoutplan import (
    LayoutLabel,
    LayoutPowerSymbol,
    LayoutSegment,
)
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPin, SymbolProfile, SymbolPose
from boardwise.engines import drawcompiler as dc

#: (number, name, tip, inferred role is read from the name — never hand-set)
_PINS = (
    ("1", "VDD", (70.0, 50.0)),
    ("2", "VDD", (70.0, 25.0)),
    ("3", "VDD", (70.0, 0.0)),
    ("4", "GND", (70.0, -25.0)),
    ("5", "GND", (70.0, -50.0)),
    ("6", "VBAT", (-70.0, 50.0)),
    ("7", "SIG", (-70.0, 25.0)),
    ("8", "SPARE", (-70.0, 0.0)),
)


def _book() -> dict[str, SymbolProfile]:
    profile = SymbolProfile(
        symbol_ref="XMCU",
        title="XMCU",
        body=(-60.0, -40.0, 60.0, 60.0),
        pins=[
            SymbolPin(
                number=number,
                name=name,
                tip=tip,
                direction="right" if tip[0] > 0 else "left",
            )
            for number, name, tip in _PINS
        ],
    )
    return {"XMCU": profile}


def _circuit() -> CircuitSpec:
    return CircuitSpec(
        parts=[SpecPart(id="U1", symbol_ref="XMCU", value="MCU")],
        nets=[
            SpecNet(id="VDD", cls="power", members=["U1.1"]),
            SpecNet(id="GND", cls="gnd", members=["U1.4"]),
            SpecNet(id="BAT", cls="power", members=["U1.6"]),
            SpecNet(id="SIG", cls="signal", members=["U1.7"]),
        ],
        nc=[SpecNoConnect(pin="U1.3")],
    )


def _context():
    circuit, book = _circuit(), _book()
    spec = PresentationSpec.from_dict({
        "grammarRef": "ic-periphery",
        "modules": [{
            "id": "host",
            "parts": ["U1"],
            "role": "host",
            "grammarRef": "ic-periphery",
            "core": "U1",
        }],
    })
    binding = dc.bind_grammar(circuit, spec, book)
    assert binding.ok, [item.detail for item in binding.failures]
    binding = dc._with_panel_groups(binding, spec, circuit)
    prepared = dc._prepare(
        circuit, spec, binding, book, dc.CompileBudget(max_candidates=4)
    )
    assert prepared.context is not None, [item.detail for item in prepared.failures]
    placed = dc._Placement(
        origins={"U1": (0.0, 0.0)},
        poses={"U1": SymbolPose(0, False)},
    )
    return prepared.context, placed


def _tip(ctx, placed, member):
    part_id, _, number = member.partition(".")
    point = dc._pin_point(ctx, part_id, number, placed.poses, placed.origins)
    assert point is not None, member
    return point


@pytest.mark.parametrize("rail, sibling, declared", [
    ("VDD", "U1.2", "U1.1"),
    ("GND", "U1.5", "U1.4"),
])
def test_an_auto_sibling_of_the_same_role_is_not_a_wall(
    rail, sibling, declared
):
    ctx, placed = _context()
    net = ctx.circuit.net(rail)
    assert net is not None
    assert dc._sibling_members(ctx, net) == {sibling}, "production auto-joins it"
    blocked = dc._blocked_points(ctx, placed, rail, [], [], [])
    assert _tip(ctx, placed, declared) not in blocked
    assert _tip(ctx, placed, sibling) not in blocked, "068G3: own net, not a wall"


def test_explicit_nc_and_foreign_pins_still_block():
    ctx, placed = _context()
    vdd = ctx.circuit.net("VDD")
    gnd = ctx.circuit.net("GND")
    assert vdd is not None and gnd is not None
    assert dc._sibling_members(ctx, vdd) == {"U1.2"}, "the NC VDD pad is excluded"
    blocked_vdd = dc._blocked_points(ctx, placed, "VDD", [], [], [])
    for member in ("U1.3", "U1.5", "U1.6", "U1.7", "U1.8"):
        assert _tip(ctx, placed, member) in blocked_vdd, member
    blocked_gnd = dc._blocked_points(ctx, placed, "GND", [], [], [])
    assert _tip(ctx, placed, "U1.2") in blocked_gnd, "VDD sibling is foreign to GND"


@pytest.mark.parametrize("foreign", ["segment vertex", "label anchor", "flag anchor"])
def test_a_foreign_object_at_the_sibling_tip_stays_a_wall(foreign):
    ctx, placed = _context()
    point = _tip(ctx, placed, "U1.2")
    labels, symbols, segments = [], [], []
    if foreign == "segment vertex":
        segments = [LayoutSegment(net="SIG", points=[point, (90.0, 25.0)])]
    elif foreign == "label anchor":
        labels = [LayoutLabel(
            net="SIG", text="SIG", bbox=(65.0, 20.0, 75.0, 30.0),
            x=point[0], y=point[1],
        )]
    else:
        symbols = [LayoutPowerSymbol(
            symbol_ref="PWR-3V3", net="SIG", x=point[0], y=point[1],
        )]
    blocked = dc._blocked_points(ctx, placed, "VDD", labels, symbols, segments)
    assert point in blocked, f"a foreign {foreign} still joins the sibling pin"
