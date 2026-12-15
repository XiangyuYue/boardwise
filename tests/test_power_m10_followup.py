"""Synthetic positive and counterexamples after the independent observations were scored."""
import pytest

from boardwise.core.model import DesignModel
from boardwise.engines.powerreview import power_review
from boardwise.engines.powerroles import discover_power
from test_power_m3_budget import part, inlet


def indicator():
    return DesignModel({
        'J7': inlet('J7','RAW',None),
        'R8': part('R8','2k2',('1','LED_A'),('2','RAW'),kicad_lib_id='Device:R'),
        'D7': part('D7','LED',('A','LED_A'),('K','GND'),kicad_lib_id='Device:LED'),
    })


def test_indicator_role_does_not_guess_current():
    b,=power_review(indicator())['boards']
    d,=b['loads']
    assert d['pin']=='D7.1' and d['certain'] and 'R8' in d['basis']
    assert b['demand_evidence']['D7.1']['missing_current']
    assert [(x['ref'],x['kind'],x['state']) for x in b['links']]==[('R8','resistor','closed')]
    assert len(b['paths'])==1 and len(b['sources'])==1


@pytest.mark.parametrize('change',['branch','zero','unclear','dnp','source_dnp','not_led','signal','unknown',
                                   'reverse','open','unproven','duplicate','short','other','conflict','no_return'])
def test_indicator_guard(change):
    m=indicator()
    j,r,d=m.components.values()
    if change=='branch': m.components['C5']=part('C5','1u',('1','LED_A'),('2','GND'))
    if change=='zero': r.value='0R'
    if change=='unclear': d.props['DNP']='maybe'
    if change=='dnp': r.props['DNP']='yes'
    if change=='source_dnp': j.props['DNP']='1'
    if change=='not_led': d.props['kicad_lib_id']='Device:D'
    if change=='signal': r.pins[1].net='SIGNAL'
    if change=='unknown': r.value='TBD'
    if change=='reverse': d.pins[0].name,d.pins[1].name='K','A'
    if change=='open': r.pins[0].net=None
    if change=='unproven': m.unproven_nets={'LED_A':()}
    if change=='duplicate': m.cross_page_designators={'R8':[]}
    if change=='short': d.pins[1].number='1'
    if change=='other': r.props['kicad_lib_id']='Device:C'
    if change=='conflict': r.value='1k 4k7'
    if change=='no_return': d.pins[1].net='SENSE'
    assert not any(e.pin.startswith('D7.') for e in discover_power(m).loads)


def buck():
    return DesignModel({
        'U7':part('U7','TPS40305',('VDD','VIN'),('GND','GND'),('FB','SENSE'),
                  ('HDRV','GH'),('LDRV','GL'),('SW','PHASE')),
        'Q7':part('Q7','NMOS',('G','GH'),('D','VIN'),('S','PHASE')),
        'Q8':part('Q8','NMOS',('G','GL'),('D','PHASE'),('S','GND')),
        'L4':part('L4','33uH',('1','OUT'),('2','PHASE')),
    })


def test_external_switches_confirm_function_only():
    board,=power_review(buck())['boards']
    device=board['modules']['devices']['U7']
    assert device['confirmed'] and device['kind']=='regulator'
    assert all(r in device['basis'] for r in ['Q7','Q8','L4'])
    assert not board['sources'] and not board.get('conversion')


@pytest.mark.parametrize('change',['part','gate','flip','missing','duplicate','conflict','unproven','ambiguous',
                                   'dnp','same','supply','ground','fb','no_filter','short','open','extra','phase',
                                   'second_gate','rail','whitespace','floating','bad_source_pad'])
def test_controller_guard(change):
    m=buck()
    u,h,l,f=m.components.values()
    if change=='part': u.value+='0'
    if change=='gate': l.pins[0].net='GH'
    if change=='flip': h.pins[1].net,h.pins[2].net='PHASE','VIN'
    if change=='missing': h.pins[0].net=None
    if change=='duplicate': m.duplicate_designators={'Q8':[]}
    if change=='conflict': h.pins[0].number='2'
    if change=='unproven': m.unproven_nets={'PHASE':()}
    if change=='ambiguous': m.components['Q4']=part('Q4','NMOS',('G','GH'),('D','VIN'),('S','PHASE'))
    if change=='dnp': f.props['DNP']='maybe'
    if change=='same': u.pins[2].net='GH'
    if change=='supply': u.pins[0].net=None
    if change=='ground': l.pins[2].net='AGND'
    if change=='fb': u.pins[2].net=None
    if change=='no_filter': m.components.pop('L4')
    if change=='short': f.pins[0].net='GND'
    if change=='open': f.pins[0].net=None
    if change=='extra': u.pins.append(part('U7','',('SW','OTHER')).pins[0]); u.pins[-1].number='7'
    if change=='phase': h.pins[-1].net='OTHER'
    if change=='second_gate': m.components['Q4']=part('Q4','NMOS',('G','GL'),('D','A'),('S','B'))
    if change=='rail': h.pins[0].net=u.pins[3].net='+5V'
    if change=='whitespace': f.pins[0].net=' '
    if change=='floating': m.unproven_nets={'OUT':()}
    if change=='bad_source_pad': h.pins.append(part('Q7','',('','OTHER')).pins[0]); h.pins[-1].number='4'
    for b in power_review(m).get('boards',[]):
        assert not b.get('modules',{}).get('devices',{}).get('U7',{}).get('confirmed')
