"""Pin, condition and provenance checks independent of PCB calculations."""
import json
from copy import deepcopy

import pytest

from boardwise import cli
from boardwise.core.model import Pin
from boardwise.core.parts import PartEntry, PartLibrary
from boardwise.engines.powerreview import power_review, render_power_paths
from test_power_m3_budget import enet, inlet, part, set_fields, supply


def standby():
    m = supply(inlet('J1', 'OUT', None))
    u = m.components['U5']
    u.mpn = u.value = 'SN65HVD230DR'
    u.lcsc_part = 'C12084'
    u.pins = [Pin('2','GND','GND'), Pin('3','VCC','OUT'), Pin('8','RS','OUT'),
              Pin('6','CANL','L'), Pin('7','CANH','H')]
    return m


def ldo():
    m = standby()
    m.components['J1'].pins[0].net = 'RAW'
    u = part('U1','TLV75533PDBVR',('IN','RAW'),('GND','GND'),('EN','RAW'),('NC',''),('OUT','OUT'))
    u.mpn = u.value
    m.components['U1'] = u
    return m


def test_direct_standby_and_typical_not_assumed():
    m = standby()
    original = deepcopy(m)
    doc = power_review(m)
    assert m == original
    b = doc['boards'][0]['budget']
    assert b['inputs']['U5'] == {'MinVoltage':'3V','MaxVoltage':'3.6V','PeakCurrent':'600uA'}
    assert 'p.7' in str(b['evidence']) and '待机' in '\n'.join(render_power_paths(doc))
    row = b['regions'][0]['cases']['before']
    assert row['normal']['loads']['U5.3']['current_a'] is None
    assert row['maximum']['loads']['U5.3']['current_a'] == .0006
    assert row['maximum']['status'] == 'unknown'


@pytest.mark.parametrize('bad',['mode','vendor','lcsc','number','name','duplicate','unproven','ground','dnp'])
def test_reject_wrong_condition_or_identity(bad):
    m = standby()
    u = m.components['U5']
    if bad == 'mode': u.pins[2].net = 'RUN'
    if bad == 'vendor': u.manufacturer = 'Not TI'
    if bad == 'lcsc': u.lcsc_part = 'C6186'
    if bad == 'number': u.pins[1].number = '4'
    if bad == 'name': u.pins[1].name = 'VDD'
    if bad == 'duplicate': u.pins.append(Pin('8','RS','OUT'))
    if bad == 'unproven': m.unproven_nets = {'OUT':('ambiguous',)}
    if bad == 'ground': m.unproven_nets = {'GND':('ambiguous',)}
    if bad == 'dnp': u.props['DNP'] = 'yes'
    doc = power_review(m)
    assert '600uA' not in str(doc)


def test_conflicting_declared_limit_cannot_replace_handbook():
    m = standby()
    set_fields(m,'U5',MaxVoltage='6V')
    b = power_review(m)['boards'][0]['budget']
    assert b['inputs']['U5']['MaxVoltage'] is None
    assert '冲突' in str(b['gaps']) and '6V' in str(b['evidence'])


def test_demand_gap_is_not_zero_or_missing_section():
    m = supply(inlet('J1','OUT',None))
    row = power_review(m)['boards'][0]['demand_evidence']['U5.1']
    assert row['missing_current'] and row['peak_a'] is None
    assert power_review(standby())['boards'][0]['demand_evidence']['U5.3']['peak_a']==.0006


def test_programmable_modes_require_explicit_identity_and_mode():
    m = standby()
    u = m.components['U5']
    u.mpn, u.lcsc_part, u.value = 'CH340G','C14267','CH340G'
    u.pins[1].number = '16'
    assert 'MinVoltage' not in str(power_review(m))
    set_fields(m,'U5',SupplyMode='5V')
    result = power_review(m)['boards'][0]['budget']['inputs']['U5']
    assert result == {'MinVoltage':'4V','MaxVoltage':'5.3V'}


def test_verified_shelf_only_and_no_abs_max_substitution():
    m = standby()
    u = m.components['U5']
    u.mpn, u.lcsc_part = 'X-123',''
    claim = {'pins':['3'],'name':'VCC','v_abs_max':[0,8], 'provenance':'https://example.com/data p.5'}
    e = PartEntry('example',mpn=u.mpn,category='ic.mcu',facts={'supply_pins':[claim]})
    lib = PartLibrary(parts=[e])
    assert 'MaxVoltage' not in str(power_review(m,library=lib))
    claim['v_operating'] = [2.4,3.6]
    assert '2.4V' in str(power_review(m,library=lib))
    e.facts_trust = 'candidate'
    assert '2.4V' not in str(power_review(m,library=lib))


def test_tlv_output_and_enable_condition():
    m = ldo()
    b = power_review(m)['boards'][0]['budget']
    assert b['inputs']['U1']['CurrentLimit'] == '500mA'
    assert b['inputs']['U1']['SupplyVoltage'] == '3.3V'
    assert b['inputs']['U1']['MaxVoltage'] == '5.5V'
    assert 'p.23' in str(b['evidence'])
    m.components['U1'].pins[2].net = 'GND'
    assert 'SupplyVoltage' not in str(power_review(m)['boards'][0]['budget']['inputs'].get('U1',{}))


def test_auto_both_commands(tmp_path):
    file, out, js = tmp_path/'input.enet', tmp_path/'out', tmp_path/'report.json'
    file.write_text(json.dumps(enet(standby())), encoding='utf8')
    assert cli.main(['review',str(file),'--json',str(js)]) in (0,1)
    assert cli.main(['checkup','--file',str(file),'--out',str(out)]) in (0,1,3)
    a = json.loads(js.read_text('utf8'))['power_paths']
    assert a == json.loads((out/'report.json').read_text('utf8'))['power_paths']
    assert '600uA' in str(a)
