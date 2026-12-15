import pytest

from boardwise.core.designintent import DesignIntent, IntentBlock
from boardwise.core.model import BoardModel, BoardRef, ProjectModel
from boardwise.engines.powerreview import power_review, render_power_paths
from test_power_m3_budget import inlet, part, set_fields, supply


def device():
    m=supply(inlet('J1','RAW',None),part('F1','Fuse',('1','RAW'),('2','VIN')),
             part('U1','LDO',('VIN','VIN'),('GND','GND'),('VOUT','OUT')),
             part('U2','BME280',('VDD','OUT'),('GND','GND'),('SCL','CLK'),('SDA','DATA')),
             part('U3','CH340G',('VCC','OUT'),('GND','GND'),('TXD','RX'),('RXD','TX')),
             part('U4','DRV8833',('VCC','OUT'),('GND','GND'),('AIN1','PWM'),('AOUT1','MOTOR')),
             part('C1','100nF',('1','OUT'),('2','GND')))
    m.components['U5']=part('U5','STM32F103C8T6',('VDD','OUT'),('VSS','GND'),('PA1','RX'),('PA2','CLK'),('PA3','PWM'))
    return m


def modules(m,**kw):
    return power_review(m,**kw)['boards'][0]['modules']


def test_seven_and_interconnect():
    r=modules(device())
    assert {k:v['kind'] for k,v in r['devices'].items() if v['confirmed']}=={
        'J1':'connector','F1':'protection','U1':'regulator','U2':'sensor','U3':'communication','U4':'driver','U5':'mcu'}
    assert r['signals']=={'RX':['U3.3','U5.3'],'CLK':['U2.3','U5.4'],'PWM':['U4.3','U5.5']}
    assert all(v['basis'] and v['pins'] for v in r['devices'].values())
    assert 'BME280' in '\n'.join(render_power_paths(power_review(device())))


@pytest.mark.parametrize('change',['wrong','unproven','dnp','duplicate','ground','unknown','short'])
def test_no_function_from_name_alone(change):
    m=device()
    u=m.components['U2']
    if change=='wrong': u.pins[2].name='BRIGHT'
    if change=='unproven': m.unproven_nets={'CLK':('ambiguous',)}
    if change=='dnp': u.props['DNP']='yes'
    if change=='duplicate': u.pins[2].number='1'
    if change=='ground': u.pins[1].net='SIG'
    if change=='unknown': u.value='LM358'
    if change=='short': u.pins[2].net='DATA'
    set_fields(m,'U2',Function='sensor')
    row=modules(m)['devices']['U2']
    assert not row['confirmed'] and row['intent']=='unknown'


def test_contract_and_conflict():
    m=device()
    set_fields(m,'U5',Function='communication')
    d=DesignIntent(blocks=[IntentBlock('sensing','sensor',['U2','C1']),IntentBlock('wrong','mcu',['U3']),
                           IntentBlock('old','regulator',['U1'],stale=True),IntentBlock('missing','driver',['U0'])])
    r=modules(m,intent=d)
    assert r['devices']['U5']['intent']=='conflict'
    assert [b['status'] for b in r['blocks']]==['supported','conflict','unknown','unknown']
    assert 'function.U5' in str(power_review(m)['boards'][0]['questions'])
    multi=ProjectModel(boards=[BoardModel(board=BoardRef(k,'a'),components=device().components) for k in ('a','b')])
    assert all(b['status']=='unknown' for b in modules(multi,intent=d)['blocks'])


def test_declared_module_is_visible_on_both_commands(tmp_path):
    import json
    from boardwise import cli
    from test_power_m3_budget import enet
    m=device()
    set_fields(m,'U2',Function='sensor')
    src,js,out=[tmp_path/name for name in ('function.enet','r.json','out')]
    src.write_text(json.dumps(enet(m)),encoding='utf8')
    assert cli.main(['review',str(src),'--json',str(js)]) in (0,1)
    assert cli.main(['checkup','--file',str(src),'--out',str(out)]) in (0,1,3)
    a,b=[json.loads(p.read_text('utf8'))['power_paths']['boards'][0]['modules'] for p in [js,out/'report.json']]
    assert a==b and a['devices']['U2']['intent']=='supported'
