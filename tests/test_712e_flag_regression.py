"""A horizontal ground pin with one free elbow. Exercise the actual flag seat."""

import pytest

from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile
from boardwise.engines import islandlayout as il


def _ground(*, existing=(), multi=False, hint=True):
    # From (20, 0) the only unblocked grid corner is (25, 0), turning down.
    # A previous stub is present in the run lists but not the initial wire boxes.
    tip = (20.0, 0.0)
    pin = il.IslandPin('U1', '1')
    tips = {pin: tip}
    if multi:
        tips[il.IslandPin('U1', '2')] = (-10.0, 0.0)
    model = SymbolProfile(
        symbol_ref='IC', body=(-5, -5, 10, 5),
        pins=[SymbolPin(number='1', tip=tip, direction='right', length=10),
              SymbolPin(number='2', tip=(-10, 0), direction='left', length=5)],
    )
    # Library boxes extend along +y. The ground family's own offset flips it.
    ground = SymbolProfile(symbol_ref='PWR-GND', title='PWR-GND',
                           body=(-10.5, 0, 10.5, 19.5), pins=[])
    circuit = CircuitSpec(parts=[SpecPart(id='U1', symbol_ref='IC')],
                          nets=[SpecNet(id='GND', cls='gnd', members=list(map(str, tips)))])
    block = il.IslandBlock(island_id='elbow', role='test', anchor='U1')
    field = il._Field(extents=(), bodies=(), leads=(('U1.1', (tip, (10, 0))),),
                      pins=(('J1.1', (20, 5)), ('J1.2', (20, -5)),
                            ('J1.3', (28, 0)), ('J1.4', (25, 5))))
    ok = il._name_one_net(
        block, il.IslandNet('GND', tuple(tips), crossing=True), list(tips),
        tips=tips, poses={'U1': SymbolPose(rotation=0)},
        book={'IC': model, 'PWR-GND': ground}, circuit=circuit, field=field,
        others=(), budget=il.IslandBudget(slot_rungs=1), occupied=[],
        own_runs=list(existing), foreign_runs=list(existing), hard_boxes=[model.body],
        ground_domains=frozenset({'GND'}), single_pin=False, attach_hint=pin if hint else None,
    )
    return ok, block


def test_ground_turn_preserves_family_and_defers_to_other_straight_ends():
    for kwargs in ({}, {'multi': True, 'hint': False}):
        ok, block = _ground(**kwargs)
        assert ok and not block.notes and not block.labels
        segment, = block.segments
        assert segment.points == [(20, 0), (25, 0), (25, -30)]
        flag, = block.power_symbols
        assert (flag.symbol_ref, flag.x, flag.y, flag.rotation) == ('PWR-GND', 25, -30, 0)
        assert block.power_boxes == [(14.5, -49.5, 35.5, -30)]
    ok, block = _ground(multi=True, hint=True)
    assert not ok and len(block.segments[0].points) == 2


@pytest.mark.parametrize('run', [
    ((25, 0), (35, 0)),     # another wire starts on the corner
    ((25, -15), (35, -15)), # its endpoint would make a T inside the new leg
    ((18, -15), (35, -15)), # the new leg would introduce an X
    ((18, -35), (35, -35)), # the wire misses both legs but goes through the glyph
])
def test_previous_stub_blocks_the_last_turn(run):
    ok, block = _ground(existing=[run])
    assert not ok
    assert len(block.segments[0].points) == 2
    assert any('no clear way out' in note for note in block.notes)
