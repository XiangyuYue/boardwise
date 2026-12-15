"""Use published conditional limits only within their stated scope."""
from copy import deepcopy

import pytest

from boardwise.core.model import Pin
from boardwise.engines.powerreview import power_review, render_power_paths
from test_power_m3_budget import inlet, part, set_fields, supply
from test_power_m4_facts import standby


def device(kind):
    identity,code,vendor,footprint,pins={
        'uart':('CH340N','C2977777','WCH','SOP-8','UD+ UD- GND RTS# VCC TXD RXD V3'),
        'amp':('TLV9062IDR','C398355','TI','SOIC-8','OUTA INA- INA+ VEE/GND INB+ INB- OUTB VCC'),
        'buck':('LM5164DDAR','C477928','TI','SO-8-EP','GND VIN EN/UVLO RON FB PGOOD BST SW EP'),
    }[kind]
    pairs=[(n, 'GND' if n in ('GND','VEE/GND','EP') else 'OUT' if n in ('VCC','VIN','V3') else 'SIG'+str(i))
           for i,n in enumerate(pins.split())]
    m=supply(inlet('J1','OUT',None))
    p=part('U5',identity,*pairs)
    p.mpn,p.manufacturer,p.lcsc_part,p.footprint=identity,vendor,code,footprint
    m.components['U5']=p
    return m


@pytest.mark.parametrize('kind,n,low,high',[('uart',5,'3.1V','3.6V'),('amp',8,'1.8V','5.5V'),('buck',2,'6V','100V')])
def test_recommended_only(kind,n,low,high):
    m=device(kind)
    original=deepcopy(m)
    doc=power_review(m)
    b=doc['boards'][0]
    assert b['budget']['inputs']['U5']==dict(MinVoltage=low,MaxVoltage=high)
    assert b['demand_evidence'][f'U5.{n}']['missing_current'] and m==original
    evidence=[f for f in b['budget']['evidence'] if f['pin']==f'U5.{n}']
    assert all(f['url'].startswith('https://') and len(f['sha256'])==64 and 'p.' in f['source'] for f in evidence)
    if kind=='uart':
        assert [f['value'] for f in evidence if f['decision']=='reference']==['12mA']
        assert '25 °C' in '\n'.join(render_power_paths(doc))


@pytest.mark.parametrize('kind',['uart','amp','buck'])
@pytest.mark.parametrize('change',['maker','code','pin','dnp','return','duplicate','ambiguous','footprint','wrong_mpn','number'])
def test_reject_unsupported(kind,change):
    m=device(kind)
    p=m.components['U5']
    if change=='maker': p.manufacturer='other'
    if change=='code': p.lcsc_part='C12877445'
    if change=='pin': p.pins[{'uart':7,'amp':6,'buck':7}[kind]].name='NC'
    if change=='dnp': p.props['DNP']='yes'
    if change=='return': p.pins[{'uart':2,'amp':3,'buck':8}[kind]].net='BIAS'
    if change=='duplicate': p.pins[-1].number='1'
    if change=='ambiguous': m.unproven_nets={'GND':()}
    if change=='footprint': p.footprint='DIP-16'
    if change=='wrong_mpn': p.mpn+='X'
    if change=='number': p.pins[3].number='20'
    b=power_review(m)['boards'][0]
    assert not any(f.get('pin','').startswith('U5.') for f in b.get('budget',{}).get('evidence',[]))


@pytest.mark.parametrize('change',['separate','mode','peak','voltage'])
def test_uart_working_point_does_not_grant_a_peak(change):
    m=device('uart')
    if change=='separate': m.components['U5'].pins[-1].net='CAP'
    if change=='mode': set_fields(m,'U5',SupplyMode='5V')
    if change=='peak': set_fields(m,'U5',PeakCurrent='20mA')
    if change=='voltage': set_fields(m,'U5',MinVoltage='2.9V')
    b=power_review(m)['boards'][0]
    row=b.get('budget',{}).get('inputs',{}).get('U5',{})
    if change in ('mode','separate'): assert not row and '12mA' not in str(b)
    if change=='voltage': assert row['MinVoltage'] is None and '冲突' in str(b['budget']['gaps'])
    assert b['demand_evidence']['U5.5']['peak_a']==(.020 if change=='peak' else None)


@pytest.mark.parametrize('change',['sleep','rs','data','absent','standby','wrong','mode'])
def test_sleep_requires_two_ties(change):
    m=standby()
    p=m.components['U5']
    p.mpn=p.value='SN65HVD231DR'
    p.manufacturer='TI'
    p.lcsc_part=''
    if change!='absent': p.pins.append(Pin('1','D','OUT' if change!='data' else 'TX'))
    if change=='rs': p.pins[2].net='RUN'
    if change=='wrong': p.pins[-1].name='TX'
    if change=='standby': p.mpn='SN65HVD232DR'
    if change=='mode': set_fields(m,'U5',SupplyMode='normal')
    b=power_review(m)['boards'][0]
    assert b['demand_evidence']['U5.3']['peak_a']==(1e-6 if change=='sleep' else None)
    if change=='sleep':
        assert b['budget']['inputs']['U5']==dict(MinVoltage='3V',MaxVoltage='3.6V',PeakCurrent='1uA')
        assert '睡眠' in str(b['budget']['evidence'])
