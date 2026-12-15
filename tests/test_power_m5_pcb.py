"""Join a real parsed synthetic copper inventory to independent schematic pins."""
from dataclasses import replace

import pytest

from boardwise.core.model import BoardModel, BoardRef, ProjectModel
from boardwise.engines.powerreview import power_review, render_power_paths
from boardwise.parsers.epru import parse_epro2
from test_power_m3_budget import demand, inlet, set_fields, supply
from tools.review_quality_068_power_cases import write_cases


@pytest.fixture(scope='module')
def board(tmp_path_factory):
    root = tmp_path_factory.mktemp('m5') / 'inputs'
    write_cases(root)
    b = parse_epro2(root / 'nominal.epro2')
    rename = {'J1':('J1','1'), 'J2':('U5','1'), 'J3':('U5','2'), 'J4':('J1','2')}
    pads = [replace(p, component=rename[p.component][0], pin_number=rename[p.component][1])
            for p in b.pads if p.component in rename]
    return replace(b, pads=pads, tracks=[t for t in b.tracks if t.id != 'sense-tap'], nets={})


def schematic():
    m = supply(inlet('J1', 'VBUS', None), load='VBUS')
    set_fields(m,'J1', SupplyVoltage='5V', CurrentLimit='4A', CopperThickness='35um')
    demand(m, normal='3A', peak='4A')
    return m


def joined(b, m=None):
    return power_review(m or schematic(), pcb_units=[('',b)])['boards'][0]


def test_joint_loop(board):
    m = schematic()
    report = power_review(m, pcb_units=[('',board)])
    result, = report['boards']
    pair, = result['pcb']['paths']
    assert pair['return']['state'] == 'independent'
    assert pair['supply'][0]['width_mil'] == 80
    assert pair['loop']['length_mil'] == 2400
    assert pair['resistance_mohm'] == pytest.approx(13.2994285714)
    before = result['budget']['regions'][0]['cases']['before']
    assert before['normal']['loads']['U5.1']['drop_v'] == pytest.approx(.0398982857143)
    assert before['maximum']['sources']['J1.1']['copper_loss_w'] == pytest.approx(.21279085714)
    assert 'Boardwise.CopperResistance' not in m.components['J1'].props
    assert 'PCB' in '\n'.join(render_power_paths(report))


@pytest.mark.parametrize('change', ['neck','open','renamed','extra','wrong_ground','absent','duplicate'])
def test_mutate_copper(board, change):
    tracks, pads = list(board.tracks), list(board.pads)
    if change == 'neck':
        tracks = [replace(t,width=40) if t.id == 'feed-neck' else t for t in tracks]
    elif change == 'open':
        tracks = [t for t in tracks if t.net != 'GND']
    elif change == 'renamed':
        tracks = [replace(t,net='X') if t.net=='VBUS' else t for t in tracks]
        pads = [replace(p,net='X') if p.net=='VBUS' else p for p in pads]
    elif change == 'extra':
        tracks.append(replace(tracks[0],id='parallel'))
    elif change == 'wrong_ground':
        pads = [replace(p,net='AGND') if p.net=='GND' else p for p in pads]
    elif change == 'absent':
        pads.pop()
    else:
        pads.append(pads[0])
    result = joined(replace(board,pads=pads,tracks=tracks,nets={}))
    row, = result['pcb']['paths']
    if change == 'neck':
        assert row['loop']['narrowest'] == ['feed-neck']
        assert row['resistance_mohm'] == pytest.approx(15.7622857143)
    else:
        assert row['resistance_mohm'] is None and row['gaps']
        assert 'CopperResistance' not in result['budget']['inputs']['J1']


def test_no_double_count(board):
    m = schematic()
    m.components['J1'].props.pop('Boardwise.CopperThickness')
    set_fields(m,'J1',CopperResistance='20mΩ')
    result = joined(board, m)
    assert result['pcb']['paths'][0]['resistance_mohm'] is None
    assert result['budget']['inputs']['J1']['CopperResistance'] == '20mΩ'


def test_uuid_only(board):
    units = [BoardModel(board=BoardRef(uuid=key,title='same'),components=schematic().components)
             for key in ('a','b')]
    model = ProjectModel(boards=units)
    for pairs, accepted in [([('b',board)], True), ([('b',board),('b',board)],False), ([('',board)],False)]:
        a,b = power_review(model,pcb_units=pairs)['boards']
        assert 'CopperResistance' not in a['budget']['inputs']['J1']
        assert ('CopperResistance' in b['budget']['inputs']['J1']) is accepted
