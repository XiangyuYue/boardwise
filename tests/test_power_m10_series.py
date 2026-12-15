"""Hand-calculated, two-terminal feeds with a separate component loss."""
from copy import deepcopy
from dataclasses import replace

import pytest

from boardwise.core.geometry import Point
from boardwise.core.model import BoardModel, BoardRef, ProjectModel
from boardwise.engines.powerreview import power_review, render_power_paths
from test_power_m3_budget import demand, inlet, link, part, set_fields, supply
from test_power_m5_pcb import board, joined


def series(board):
    m=supply(inlet('J1','VBUS',None),link('F1','VBUS','OUT'))
    set_fields(m,'J1',SupplyVoltage='5V',CurrentLimit='4A',CopperThickness='35um')
    set_fields(m,'F1',SeriesResistance='10mΩ')
    demand(m,normal='3A',peak='4A')
    pads=[replace(p,net='OUT') if p.component=='U5' and p.pin_number=='1' else p for p in board.pads]
    for n,x,net in [('1',400,'VBUS'),('2',800,'OUT')]:
        pads.append(replace(pads[0],component='F1',component_id='fuse',pin_number=n,x=x,net=net))
    tracks=[replace(t,net='OUT') if t.id=='feed-out' else t for t in board.tracks if t.id!='feed-neck']
    return replace(board,pads=pads,tracks=tracks,nets={}),m


def test_independent_series_and_loss(board):
    b,m=series(board)
    original=deepcopy(m)
    report=power_review(m,pcb_units=[('',b)])
    result,=report['boards']
    pair,=result['pcb']['paths']
    assert m==original
    # 400/80 + 400/80 + 1200/100 squares, R in ohms for 35 µm copper.
    sheet=1.724e-8/35e-6
    assert pair['resistance_mohm']==pytest.approx(1000*22*sheet)
    assert pair['loop']['length_mil']==2000
    assert pair['supply'][1]['straight_tracks']==[dict(id='feed-out',length_mil=400,width_mil=80,squares=5)]
    facts={f['pin']:f for f in result['budget']['evidence'] if f['origin']=='pcb'}
    assert set(facts)=={'J1.1','F1.2'} and facts['F1.2']['source']=='feed-out'
    assert 'feed-out' not in facts['J1.1']['source']
    for mode,i in [('normal',3),('maximum',4)]:
        case=result['budget']['regions'][0]['cases']['before'][mode]
        assert case['loads']['U5.1']['drop_v']==pytest.approx(i*(.01+22*sheet))
        assert case['sources']['J1.1']['copper_loss_w']==pytest.approx(i*i*17*sheet)
        assert case['segments']['F1']['copper_loss_w']==pytest.approx(i*i*5*sheet)
        assert case['segments']['F1']['loss_w']==pytest.approx(i*i*.01)
    assert '方块数' in '\n'.join(render_power_paths(report))


@pytest.mark.parametrize('change',['extra','ground','branch','contact','open','manual','thickness','missing',
                                    'unproven','mislabel','duplicate','pad','leg','dnp','unknown','shared'])
def test_all_or_nothing(board,change):
    b,m=series(board)
    if change=='extra': b.tracks.append(replace(b.tracks[0],id='overlap'))
    if change=='ground': m.components['R2']=part('R2','1k',('1','GND'),('2','SIG'))
    if change=='branch': m.components['R2']=part('R2','1k',('1','OUT'),('2','SIG'))
    if change=='contact': b.tracks.append(replace(b.tracks[0],net='SIG',id='foreign',start=Point(900,-100),end=Point(900,100)))
    if change=='open': b.tracks[:]=[t for t in b.tracks if t.net!='GND']
    if change=='manual': set_fields(m,'F1',CopperResistance='2mΩ')
    if change=='thickness': set_fields(m,'F1',CopperThickness='70um')
    if change=='missing': m.components['J1'].props.pop('Boardwise.CopperThickness')
    if change=='unproven': m.unproven_nets={'OUT':()}
    if change=='mislabel': b.pads[-1]=replace(b.pads[-1],net='VBUS')
    if change=='duplicate': m.duplicate_designators={'F1':[]}
    if change=='pad': b.pads.append(b.pads[-1])
    if change=='leg': b.tracks[:]=[t for t in b.tracks if t.net!='VBUS']
    if change=='dnp': m.components['F1'].props['DNP']='yes'
    if change=='unknown': m.components['F1'].props['DNP']='maybe'
    if change=='shared': m.components['U6']=part('U6','IC',('VDD','OUT'),('GND','GND'),('X','SIG'))
    result=joined(replace(b,nets={}),m)
    budget=result.get('budget',{})
    assert not any(f['origin']=='pcb' for f in budget.get('evidence',[]))
    assert 'CopperResistance' not in budget.get('inputs',{}).get('J1',{})
    if change=='manual': assert budget['inputs']['F1']['CopperResistance']=='2mΩ'
    if change=='pad': assert 'F1.2 在所选 PCB 有 2 个同号焊盘' in str(result['pcb'])
    if change=='mislabel': assert 'F1.2 网络不符，原理图 OUT，PCB VBUS' in str(result['pcb'])
    if change=='branch': assert 'OUT 有 3 个触点' in str(result['pcb'])
    if change=='missing':
        pair,=result['pcb']['paths']
        assert pair['supply'][0]['straight_tracks'][0]['squares']==5
        assert pair['resistance_mohm'] is None and pair['gaps']==['copper_thickness']


def test_stale_net_index_cannot_hide_extra_copper(board):
    b,m=series(board)
    b.tracks.append(replace(b.tracks[0],net='SIG',id='hidden'))
    row,=joined(b,m)['pcb']['paths']
    assert row['resistance_mohm'] is None and 'stale_net_index' in row['gaps']


def test_pad_missing_is_distinct_from_net_mismatch(board):
    b,m=series(board)
    row,=joined(replace(b,pads=b.pads[:-1],nets={}),m)['pcb']['paths']
    assert 'F1.2 在所选 PCB 未找到对应焊盘' in row['gaps'][0]
    assert row['resistance_mohm'] is None


def test_two_links_and_reversed_pins(board):
    b,m=series(board)
    b.pads[-1]=replace(b.pads[-1],x=550,net='MID')
    b.pads.extend([replace(b.pads[-1],component='F2',component_id='fuse2',pin_number='2',x=650),
                   replace(b.pads[-1],component='F2',component_id='fuse2',pin_number='1',x=800,net='OUT')])
    b.tracks.append(replace(b.tracks[0],id='mid',net='MID',width=20,start=Point(550,0),end=Point(650,0)))
    m.components['F1'].pins[1].net='MID'
    m.components['F2']=link('F2','OUT','MID')
    set_fields(m,'F2',SeriesResistance='5mΩ')
    budget=joined(replace(b,nets={}),m)['budget']
    facts={f['pin']:f['source'] for f in budget.get('evidence',[]) if f['origin']=='pcb'}
    assert facts['F1.2']=='mid' and facts['F2.1']=='feed-out'
    assert budget['regions'][0]['cases']['before']['maximum']['loads']['U5.1']['drop_v']==pytest.approx(4*(.015+27*1.724e-8/35e-6))


def test_no_component_resistance_inferred(board):
    b,m=series(board)
    m.components['F1'].props.clear()
    r=joined(b,m)
    assert r['pcb']['paths'][0]['resistance_mohm'] is not None
    assert r['budget']['regions'][0]['cases']['before']['maximum']['loads']['U5.1']['drop_v'] is None


def test_board_identity_and_missing_thickness(board):
    b,m=series(board)
    units=[BoardModel(board=BoardRef(uuid=k,title='copy'),components=deepcopy(m.components)) for k in ('a','b')]
    units[0].components['J1'].props.clear()
    a,c=power_review(ProjectModel(boards=units),pcb_units=[('a',b),('b',b)])['boards']
    assert 'CopperResistance' not in a['budget']['inputs']['F1']
    assert 'CopperResistance' in c['budget']['inputs']['F1']
