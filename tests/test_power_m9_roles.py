"""Post-freeze regression probes. All electrical examples here are synthetic."""
import pytest

from boardwise.engines.powerreview import power_review
from boardwise.engines.powerroles import discover_power
from test_power_m3_budget import part, supply


def sink():
    return supply(part('J28','USB Type C',('VBUS','OUT'),('CC1','A'),('CC2','B'),('GND','GND')),
                  part('R91','5K1',('1','A'),('2','GND')),part('R83','5.1k OHM',('1','GND'),('2','B')))


def test_usb_cc_direction_evidence():
    m=sink()
    ends=[e for e in discover_power(m).sources if e.certain]
    assert [e.pin for e in ends]==['J28.1']
    assert 'R83' in ends[0].basis and 'R91' in ends[0].basis
    assert power_review(m)['boards'][0]['paths'][0]['before']['status']=='reachable'


@pytest.mark.parametrize('change',['missing','short','dnp','different','unproven','parallel','gnd','vbus','regulator','open'])
def test_unproven_usb_not_confirmed(change):
    m=sink()
    p=m.components['J28'].pins
    if change=='missing': del m.components['R83']
    if change=='short': p[1].net='B'
    if change=='dnp': m.components['R83'].props['DNP']='yes'
    if change=='different': m.components['R91'].value='56k'
    if change=='unproven': m.unproven_nets={'A':()}
    if change=='parallel': m.components['R88']=part('R88','100k',('1','B'),('2','OUT'))
    if change=='gnd': p[-1].net='AGND'
    if change=='vbus': p[1].net='OUT'
    if change=='regulator': m.components['U90']=part('U90','LDO',('VIN','Y'),('VOUT','OUT'),('GND','GND'))
    if change=='open': m.components['J28'].props['DNP']='yes'
    assert not any(e.certain and e.pin.startswith('J28.') for e in discover_power(m).sources)


def test_voltage_pin_and_io_require_distinct_evidence():
    m=supply(part('U70','ESP32-C3',('3V3','+3V3'),('GND','GND'),('IO2','CLK'),('EN','ENABLE')))
    def pins(): return [e.pin for e in discover_power(m).loads if e.pin.startswith('U70.')]
    assert not pins()
    m.raw={'source':'kicad-schematic','powerInputPins':{'U70':['1','4']}}
    assert pins()==['U70.1']
    assert power_review(m)['boards'][0]['modules']['devices']['U70']['confirmed']
    m.components['U70'].pins[0].net='+5V'
    assert not pins()


def test_power_ports_report_demand_without_direction_or_capacity_assumptions():
    m=supply(part('U8','LDO',('VI','RAW'),('GND','GND'),('VO','OUT')),
             part('J73','Header',('1','OUT'),('2','OUT'),('3','DATA')))
    m.components['U8'].props['Boardwise.CurrentLimit']='2A'
    b=power_review(m)['boards'][0]
    assert any(e['pin']=='U8.1' for e in b['loads'])
    assert not any(e['pin'].startswith('J73.') for e in b['sources'])
    assert {k for k in b['demand_evidence'] if k.startswith('J73.')}=={'J73.1','J73.2'}
    assert b['demand_evidence']['U8.3']['missing_current']
    assert '上限' in b['demand_evidence']['J73.2']['basis']


def test_sensor_switching_and_protection_with_pin_evidence():
    m=supply(part('U8','TMF8821',('VDD','OUT'),('GND','GND'),('SCL','A'),('SDA','B')),
             part('U51','TPS54331',('VIN','OUT'),('GND','GND'),('PH','X'),('VSNS','FB')),
             part('U52','TPS923610',('VIN','OUT'),('GND','GND'),('SW','Y'),('FB','Z'),('ADIM','PWM')),
             part('D20','PRTR5V0U2X',('GND','GND'),('I/O1','A'),('I/O2','B')))
    b=power_review(m)['boards'][0]
    assert {ref:r['kind'] for ref,r in b['modules']['devices'].items() if r['confirmed']}=={
        'U8':'sensor','U51':'regulator','U52':'driver','D20':'protection'}
    assert not any(s['net'] in ('X','Y') for s in b['sources'])
    m.components['U51'].pins[2].net='FB'
    m.components['U52'].pins[2].net='Z'
    assert all(not power_review(m)['boards'][0]['modules']['devices'][r]['confirmed'] for r in ('U51','U52'))


def test_controlled_port_has_no_implied_drive_or_current():
    m=sink()
    m.components.update({
        'Q50':part('Q50','PMOS',('D','LINK'),('G','CTRL'),('S','OUT')),
        'J50':part('J50','5V port',('1','GND'),('2','LINK')),
        'R55':part('R55','100',('1','CTRL'),('2','GATE'))})
    b=power_review(m)['boards'][0]
    assert b['modules']['devices']['Q50']['confirmed']
    assert b['demand_evidence']['J50.2']['missing_current']
    assert not any(e['pin']=='J50.2' and e['certain'] for e in b['sources'])
    m.components['Q50'].pins[1].net='OUT'
    assert not power_review(m)['boards'][0]['modules']['devices'].get('Q50',{}).get('confirmed')


def test_two_wire_connector_does_not_select_host():
    m=supply(part('J56','Qwiic',('GND','GND'),('3V3','+3V3'),('SCL','S1'),('SDA','S2')),
             part('U6','BME280',('VDD','+3V3'),('GND','GND'),('SCL','S1'),('SDA','S2')))
    sources=discover_power(m).sources
    assert [(s.pin,s.certain) for s in sources]==[('J56.2',False)]
    m.components['J56'].pins[3].net='S1'
    assert not discover_power(m).sources
