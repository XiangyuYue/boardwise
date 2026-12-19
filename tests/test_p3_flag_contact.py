"""P3-G3a: a rail flag only satisfies its obligation where it touches the net.

The circuit, layout plan and profiles here are synthetic.  The production
grammar checker is called as-is; the fixture deliberately leaves the flag's
*name* equal to the net so that a name-only reader takes the dangling symbol
for a real expression.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.layoutplan import (
    LayoutLabel,
    LayoutPart,
    LayoutPlan,
    LayoutPowerSymbol,
    LayoutSegment,
)
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPin, SymbolProfile
from boardwise.engines import drawcompiler as dc


def _book():
    return {
        "U": SymbolProfile(
            symbol_ref="U",
            title="U",
            body=(0.0, -15.0, 20.0, 10.0),
            pins=[
                SymbolPin(number="1", tip=(0.0, 0.0), direction="down", length=10.0),
                SymbolPin(number="2", tip=(20.0, 0.0), direction="down", length=10.0),
                SymbolPin(number="3", tip=(10.0, -10.0), direction="down", length=10.0),
            ],
        )
    }


def _circuit():
    return CircuitSpec(
        parts=[SpecPart(id="U1", symbol_ref="U"), SpecPart(id="U2", symbol_ref="U")],
        nets=[
            SpecNet(id="GND", cls="gnd", members=["U1.1", "U2.1"]),
            SpecNet(id="VCC", cls="power", members=["U1.2", "U2.2"]),
            SpecNet(id="SIG", cls="signal", members=["U1.3", "U2.3"]),
        ],
    )


def _presentation():
    return PresentationSpec.from_dict({
        "kind": "boardwise-presentation-spec",
        "specVersion": 1,
        "grammarRef": "mixed-island",
        "modules": [{
            "id": "island",
            "parts": ["U1", "U2"],
            "role": "synthetic two-member nets",
            "grammarRef": "mixed-island",
            "core": "U1",
        }],
    })


def _pin_point(net: str, member: int) -> tuple[float, float]:
    """The page point of GND.1 or VCC.1 on the two synthetic U parts."""
    x = 100.0 if member == 1 else 160.0
    if net == "GND":
        return (x, 100.0)
    if net == "VCC":
        return (x + 20.0, 100.0)
    return (x + 10.0, 90.0)


def _flag(net: str, x: float, y: float) -> LayoutPowerSymbol:
    return LayoutPowerSymbol(
        symbol_ref="PWR-" + net, net=net, x=x, y=y, rotation=0.0,
    )


def _valid_flag(net: str) -> LayoutPowerSymbol:
    x, y = _pin_point(net, 1)
    return _flag(net, x, y)


def _label(net: str, x: float, y: float) -> LayoutLabel:
    return LayoutLabel(
        net=net, text=net, bbox=(x - 5.0, y - 5.0, x + 5.0, y + 5.0), x=x, y=y,
    )


def _plan(*, flags, segments=(), labels=()):
    return LayoutPlan(
        parts=[
            LayoutPart(part_id="U1", symbol_ref="U", x=100.0, y=100.0),
            LayoutPart(part_id="U2", symbol_ref="U", x=160.0, y=100.0),
        ],
        segments=[
            LayoutSegment(net=net, points=list(points))
            for net, points in segments
        ],
        labels=list(labels),
        power_symbols=list(flags),
    )


def _net_findings(plan, net: str):
    findings = dc.check_grammar(
        plan, _circuit(), _presentation(), _book(),
    )
    return [
        item for item in findings
        if item.objects == (f"circuitSpec.nets[{net}]",)
    ]


@pytest.mark.parametrize("net", ["GND", "VCC"])
def test_a_flag_on_a_real_member_pin_tip_is_contact(net):
    other = "VCC" if net == "GND" else "GND"
    plan = _plan(flags=[_valid_flag(net), _valid_flag(other)])
    assert _net_findings(plan, net) == []


@pytest.mark.parametrize("net", ["GND", "VCC"])
def test_a_flag_on_a_conductor_carrying_a_real_member_is_contact(net):
    other = "VCC" if net == "GND" else "GND"
    pin = _pin_point(net, 1)
    anchor = (pin[0], pin[1] - 20.0)
    plan = _plan(
        flags=[_flag(net, *anchor), _valid_flag(other)],
        segments=[(net, [pin, anchor])],
    )
    assert _net_findings(plan, net) == []


@pytest.mark.parametrize("net", ["GND", "VCC"])
def test_one_contacting_flag_covers_both_members_without_per_pin_flags(net):
    other = "VCC" if net == "GND" else "GND"
    plan = _plan(flags=[_valid_flag(net), _valid_flag(other)])
    assert len([flag for flag in plan.power_symbols if flag.net == net]) == 1
    assert _net_findings(plan, net) == []


@pytest.mark.parametrize("net", ["GND", "VCC"])
def test_a_dangling_flag_of_the_same_name_is_not_contact(net):
    other = "VCC" if net == "GND" else "GND"
    plan = _plan(flags=[_flag(net, 300.0, 300.0), _valid_flag(other)])
    findings = _net_findings(plan, net)
    assert len(findings) == 1, [item.render() for item in findings]
    assert findings[0].kind == dc.KIND_OBLIGATION_MISSING
    assert "flag" in findings[0].detail and "touches" in findings[0].detail


@pytest.mark.parametrize("net", ["GND", "VCC"])
def test_a_flag_on_an_isolated_wire_without_a_member_is_not_contact(net):
    other = "VCC" if net == "GND" else "GND"
    plan = _plan(
        flags=[_flag(net, 300.0, 320.0), _valid_flag(other)],
        segments=[(net, [(300.0, 300.0), (300.0, 320.0)])],
    )
    findings = _net_findings(plan, net)
    assert len(findings) == 1, [item.render() for item in findings]
    assert findings[0].kind == dc.KIND_OBLIGATION_MISSING
    assert "flag" in findings[0].detail and "touches" in findings[0].detail


@pytest.mark.parametrize("net", ["GND", "VCC"])
def test_a_same_name_remote_flag_is_not_contact_through_the_name(net):
    """The remote wire is one node by name, but carries no member conductor."""
    other = "VCC" if net == "GND" else "GND"
    real = _pin_point(net, 1)
    plan = _plan(
        flags=[_flag(net, 300.0, 320.0), _valid_flag(other)],
        segments=[(net, [(300.0, 300.0), (300.0, 320.0)])],
        labels=[
            _label(net, *real),
            _label(net, 300.0, 300.0),
        ],
    )
    findings = _net_findings(plan, net)
    assert len(findings) == 1, [item.render() for item in findings]
    assert findings[0].kind == dc.KIND_OBLIGATION_MISSING
    assert "flag" in findings[0].detail and "touches" in findings[0].detail


def test_a_ground_drawn_as_a_label_only_keeps_its_flag_obligation():
    plan = _plan(
        flags=[_valid_flag("VCC")],
        labels=[_label("GND", *_pin_point("GND", 1))],
    )
    findings = _net_findings(plan, "GND")
    assert any(
        item.kind == dc.KIND_OBLIGATION_MISSING
        and "net label(s) carry its name" in item.detail
        for item in findings
    ), [item.render() for item in findings]


def test_named_member_is_graded_against_its_canonical_pin_number():
    circuit = _circuit()
    book = _book()
    book['U'].pins[1] = replace(book['U'].pins[1], name='RAIL')
    circuit.net('VCC').members[:] = ['U1.RAIL', 'U2.RAIL']
    plan = _plan(flags=[_valid_flag('GND'), _valid_flag('VCC')])
    findings = dc.check_grammar(plan, circuit, _presentation(), book)
    assert not [f for f in findings if f.kind == dc.KIND_BINDING_UNPLACED]
    assert not [f for f in findings if 'circuitSpec.nets[VCC]' in f.objects]


def test_a_second_style_still_counts_even_when_one_flag_floats():
    other_style = replace(_flag('GND', 300., 300.), symbol_ref='PWR-EARTH')
    plan = _plan(flags=[_valid_flag('GND'), other_style, _valid_flag('VCC')])
    findings = _net_findings(plan, 'GND')
    assert any('flag:PWR-EARTH' in f.detail and 'flag:PWR-GND' in f.detail for f in findings)
