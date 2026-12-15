"""Independent hand cases for DC steady-state budgets on synthetic boards."""
import json

import pytest

from boardwise import cli
from boardwise.core.model import BoardModel, BoardRef, ProjectModel
from test_power_m2c_sources import dual, enet, inlet, link, part, review, supply, ti


def set_fields(m, ref, **fields):
    m.components[ref].props.update({'Boardwise.' + k: v for k, v in fields.items()})


def driver(m, ref='J1', limit='500mA', copper='10mΩ'):
    set_fields(m, ref, SupplyVoltage='5V', CurrentLimit=limit, CopperResistance=copper)


def demand(m, ref='U5', normal='200mA', peak='400mA'):
    set_fields(m, ref, LoadCurrent=normal, PeakCurrent=peak, MinVoltage='4.9V', MaxVoltage='5.5V')


def tree():
    m = supply(inlet('J1','RAW',None), link('F1','RAW','BUS'), link('F2','BUS','OUT'),
               part('U6','IC',('VDD','BUS'),('GND','GND'),('X','SIG2')))
    driver(m)
    set_fields(m,'F1',SeriesResistance='90mΩ',CopperResistance='20mΩ',PowerLimit='20mW')
    set_fields(m,'F2',SeriesResistance='0.15Ω',CopperResistance='50mΩ',CurrentLimit='500mA')
    demand(m)
    demand(m,'U6','100mA','200mA')
    return m


def transfer(first='on', second='disconnected'):
    m = dual(first, second, ('disconnected','on'))
    for i in ('1','2'):
        driver(m,'J'+i, '500mA' if i == '1' else '300mA')
        set_fields(m,'F'+i,SeriesResistance='100mΩ',CopperResistance='0Ω')
    demand(m)
    return m


def budgets(m):
    return review(m)['boards'][0]['budget']


def run_case(m, stage='before', mode='normal'):
    region, = budgets(m)['regions']
    return region['cases'][stage][mode]


def test_hand_calculation():
    m = tree()
    row = run_case(m)
    assert row['sources']['J1.1']['current_a'] == .3
    assert row['segments']['F1']['loss_w'] == .0081
    assert row['segments']['F1']['copper_loss_w'] == .0018
    assert row['segments']['F2']['current_a'] == .2
    assert row['loads']['U5.1']['voltage_v'] == 4.924
    assert row['loads']['U5.1']['low_margin_v'] == .024
    assert row['loads']['U6.1']['voltage_v'] == 4.964
    assert row['status'] == 'within'


def test_maximum_overload():
    row = run_case(tree(), mode='maximum')
    assert row['sources']['J1.1']['current_margin_a'] == -.1
    assert row['segments']['F1']['power_margin_w'] == -.0124
    assert row['loads']['U5.1']['voltage_v'] == 4.848
    assert row['loads']['U5.1']['low_margin_v'] == -.052
    assert row['status'] == 'over'


def test_branch_open_reduces_shared_current():
    row = run_case(tree(), 'open:F2')
    assert row['loads']['U5.1']['status'] == 'unpowered'
    assert row['sources']['J1.1']['current_a'] == .1
    assert row['loads']['U6.1']['voltage_v'] == 4.988
    assert run_case(tree(), 'open:J1')['status'] == 'unpowered'


def test_transfer_gap_and_overlap():
    m = transfer()
    assert run_case(m,'after','maximum')['sources']['J2.1']['current_margin_a'] == -.1
    assert run_case(m,'break_first')['status'] == 'unpowered'
    assert run_case(m,'make_first')['status'] == 'unknown'
    assert run_case(transfer('on','off'))['status'] == 'unknown'
    assert run_case(transfer('on',None))['status'] == 'unknown'


def test_parallel_refused_until_open():
    m = tree()
    m.components['F3'] = link('F3','BUS','OUT')
    assert run_case(m)['status'] == 'unknown'
    assert run_case(m,'open:F3')['loads']['U5.1']['voltage_v'] == 4.924


@pytest.mark.parametrize('bad', ['1','1mV','NaNA','1e500A','-1A','1.2 A typical', True, None, {}, '1'*400+'A'])
def test_invalid_demand_propagates_upstream(bad):
    m = tree()
    set_fields(m,'U6',LoadCurrent=bad)
    row = run_case(m)
    assert row['sources']['J1.1']['current_a'] is None
    assert row['loads']['U5.1']['voltage_v'] is None
    assert row['segments']['F2']['current_a'] == .2
    assert row['status'] == 'unknown'
    assert 'U6.LoadCurrent' in str(row['gaps'])


def test_normal_does_not_fill_missing_peak_or_missing_copper():
    m = tree()
    del m.components['U6'].props['Boardwise.PeakCurrent']
    assert run_case(m)['status'] == 'within'
    assert run_case(m,mode='maximum')['status'] == 'unknown'
    del m.components['F2'].props['Boardwise.CopperResistance']
    row = run_case(m)
    assert row['loads']['U5.1']['voltage_v'] is None
    assert row['loads']['U6.1']['voltage_v'] == 4.964
    assert row['segments']['F2']['loss_w'] == .006


def test_geometry_and_boundary_equality():
    m = supply(inlet('J1','OUT',None))
    set_fields(m,'J1',SupplyVoltage='5V', CurrentLimit='200mA', CopperLength='100mm',
               CopperWidth='1mm',CopperThickness='35um')
    demand(m)
    row = run_case(m)
    assert row['sources']['J1.1']['copper_ohm'] == pytest.approx(.049257142857)
    assert row['sources']['J1.1']['current_margin_a'] == 0
    assert row['status'] == 'within'
    set_fields(m,'J1',CopperResistance='0Ω')
    assert run_case(m)['status'] == 'unknown'


def test_zero_copper_upper_limit_and_inconsistent_demand():
    m = supply(inlet('J1','OUT',None))
    driver(m,copper='0Ω')
    demand(m)
    set_fields(m,'U5',MaxVoltage='4.95V')
    assert run_case(m)['loads']['U5.1']['high_margin_v'] == -.05
    assert run_case(m)['status'] == 'over'
    set_fields(m,'U5',PeakCurrent='10mA')
    assert run_case(m,mode='maximum')['status'] == 'unknown'


def test_unknown_load_or_assembly_and_explicit_off():
    m = tree()
    set_fields(m,'J1',Source='off')
    assert run_case(m)['status'] == 'unpowered'
    set_fields(m,'J1',Source='on')
    m.components['U5'].props['DNP'] = 'yes'
    assert run_case(m)['status'] == 'unknown'


def test_no_current_duplicated_over_pads():
    m = tree()
    m.components['U5'].pins.append(type(m.components['U5'].pins[0])('4','VDD','OUT'))
    assert run_case(m)['sources']['J1.1']['current_a'] is None


@pytest.mark.parametrize('bad', ['dup','unproven','unmapped','pin'])
def test_dropped_demand_does_not_make_margin_optimistic(bad):
    m = tree()
    if bad == 'dup':
        m.duplicate_designators = ['U6']
    elif bad == 'unproven':
        m.unproven_nets['OUT'] = ('p1','p2')
    elif bad == 'unmapped':
        m.components['X1'] = part('X1','x',('SIG','RAW'),('Y','BUS'),('Z','GND'))
        demand(m,'X1')
    else:
        m.components['U5'].pins[2].number = '1'
    result = budgets(m)
    assert result['gaps'] and result['counts']['within'] == 0


@pytest.mark.parametrize('on,expected', [('3.3V','within'), ('0V','unpowered'), (None,'unknown')])
def test_switch_state_is_respected(on, expected):
    m = supply(inlet('J1','MID','on'),ti(on=on))
    driver(m)
    set_fields(m,'J1',SupplyVoltage='3.3V')
    demand(m)
    set_fields(m,'U5',MinVoltage='3V', MaxVoltage='3.6V')
    set_fields(m,'U2',SeriesResistance='20mΩ',CopperResistance='0Ω')
    assert run_case(m)['status'] == expected


def test_drive_assumptions_cannot_contradict_the_inlet():
    m = supply(inlet('J1','MID','on'),ti(vin='3.3V'))
    driver(m,copper='0Ω')
    demand(m)
    set_fields(m,'U2',SeriesResistance='20mΩ',CopperResistance='0Ω')
    row = run_case(m)
    assert row['status'] == 'unknown' and '冲突' in str(row['gaps'])


def test_regulator_output_bounded_separately():
    m = supply(part('U1','AMS1117-3.3',('VIN','RAW'),('GND','GND'),('VOUT','OUT')), inlet('J1','RAW',None))
    driver(m,'U1','150mA','0Ω')
    set_fields(m,'U1',SupplyVoltage='3.3V')
    demand(m)
    set_fields(m,'U5',MinVoltage='3V',MaxVoltage='3.6V')
    rows = [r['cases']['before']['normal'] for r in budgets(m)['regions']]
    out = next(r for r in rows if 'U1.3' in r['sources'])
    assert out['sources']['U1.3']['current_margin_a'] == -.05
    assert out['status'] == 'over'
    assert all(s['current_a'] is None for r in rows for pin,s in r['sources'].items() if pin == 'J1.1')


def test_board_local_and_optional():
    assert 'budget' not in review(dual())['summary']
    a, b = tree(), tree()
    driver(b,limit='100mA')
    p = ProjectModel(boards=[BoardModel(components=m.components,board=BoardRef(id_,id_))
                             for id_,m in [('a',a), ('b',b)]], source='test')
    assert [x['budget']['regions'][0]['cases']['before']['normal']['status']
            for x in review(p)['boards']] == ['within','over']


@pytest.mark.parametrize('fused',[True,False])
def test_both_reports(tmp_path, fused):
    m = tree() if fused else supply(inlet('J1','OUT',None))
    if not fused:
        driver(m,limit='100mA')
        demand(m)
    f, md, js, out = [tmp_path/name for name in ('dc.enet','r.md','r.json','out')]
    f.write_text(json.dumps(enet(m)),encoding='utf8')
    assert cli.main(['review',str(f),'--md',str(md),'--json',str(js)]) in (0,1)
    assert cli.main(['checkup','--file',str(f),'--out',str(out)]) in (0,1,3)
    doc = json.loads(js.read_text(encoding='utf8'))['power_paths']
    assert doc == json.loads((out/'report.json').read_text(encoding='utf8'))['power_paths']
    assert doc['summary']['budget']['over'] > 0
    for report in (md, out/'report.md'):
        text = report.read_text(encoding='utf8')
        assert all(x in text for x in ['直流供电预算','电流裕量','最大','U5.1','超限'])
