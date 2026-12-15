"""Physical interface witnesses and four independent motor signals."""
import json

import pytest

from boardwise import cli
from boardwise.core.model import DesignModel
from boardwise.engines.powerreview import power_review, power_headline, render_power_paths
from test_power_m3_budget import part, supply


def port():
    return DesignModel({'J1':part('J1','Header',('Pin_1','SENSE'),kicad_lib_id='Connector:Conn_01x01_Female'),
                        'R1':part('R1','1k',('1','SENSE'),('2','GND'))})


def test_one_contact_needs_real_peer():
    doc=power_review(port())
    board,=doc['boards']
    assert board['modules']['signal_ports']=={'J1':[dict(pin='J1.1',net='SENSE',peer='R1.1')]}
    assert board['modules']['devices']['J1']['confirmed'] and doc['summary']['modules']['confirmed']==1
    assert not board['sources'] and not board['loads'] and not board['paths']
    assert '信号接口' in power_headline(doc) and 'R1.1' in '\n'.join(render_power_paths(doc))


@pytest.mark.parametrize('change',['dnp','peer_dnp','unproven','nc','peer_nc','short','duplicate','peer_duplicate',
                                   'no_peer','missing','wrong','pad','wrong_pin','power','intended_power'])
def test_no_confirmation_from_symbol_alone(change):
    m=port()
    j,r=m.components.values()
    if change=='dnp': j.props['DNP']='yes'
    if change=='peer_dnp': r.props['DNP']='yes'
    if change=='unproven': m.unproven_nets={'SENSE':()}
    if change=='nc': j.pins[0].name='NC'
    if change=='peer_nc': r.pins[0].name='N/C'
    if change=='short': r.pins[0].number='2'
    if change=='duplicate': m.duplicate_designators={'J1':[]}
    if change=='peer_duplicate': m.cross_page_designators={'R1':[]}
    if change=='no_peer': r.pins[0].net=None
    if change=='missing': j.props.clear()
    if change=='wrong': j.props['kicad_lib_id']='Other:NotConn_01x01'
    if change=='pad': j.footprint='TestPoint:TestPoint_Pad_D1.0mm'
    if change=='wrong_pin': j.pins[0].number='7'
    if change=='power': j.pins[0].net=r.pins[0].net='+5V'
    if change=='intended_power': j.pins[0].name='VCC'
    for board in power_review(m).get('boards',[]):
        assert not board.get('modules',{}).get('signal_ports')
        assert not board['modules']['devices']['J1']['confirmed']


@pytest.mark.parametrize('change',['valid','short','missing','unproven','nognd','wrong','dnp','duplicate','rail'])
def test_four_terminal_driver(change):
    p=part('U1','A3908',('VDD','VIN'),('GND','GND'),('IN1','LEFT'),('IN2','RIGHT'),('OUTA','M1'),('OUTB','M2'))
    m=supply(p)
    if change=='short': p.pins[-1].net='LEFT'
    if change=='missing': p.pins[-1].net=None
    if change=='unproven': m.unproven_nets={'RIGHT':()}
    if change=='nognd': p.pins[1].net='LEFT'
    if change=='wrong': p.value='A39080'
    if change=='dnp': p.props['DNP']='yes'
    if change=='duplicate': p.pins.append(part('U1','',('OUTA','OTHER')).pins[0]); p.pins[-1].number='7'
    if change=='rail': p.pins[4].net='+5V'
    row=power_review(m)['boards'][0]['modules']['devices'].get('U1',{})
    assert bool(row.get('confirmed') and row['kind']=='driver')==(change=='valid')


def test_jack_witness_reaches_both_cli_reports(tmp_path):
    file=tmp_path/'signal.kicad_sch'
    file.write_text('''(kicad_sch (version 20231120)
      (lib_symbols
        (symbol "Connector:AudioJack2" (symbol "AudioJack2_1_1"
          (pin passive line (at 0 0 0) (name "Tip") (number "T"))
          (pin passive line (at 5 0 0) (name "Sleeve") (number "S"))))
        (symbol "Device:R" (symbol "R_1_1"
          (pin passive line (at 0 0 0) (name "~") (number "1"))
          (pin passive line (at 0 5 0) (name "~") (number "2")))))
      (symbol (lib_id "Connector:AudioJack2") (at 10 10 0) (property "Reference" "J1") (property "Value" "Audio"))
      (symbol (lib_id "Device:R") (at 10 10 0) (property "Reference" "R1") (property "Value" "1k"))
      (label "MIC" (at 10 10 0)) (label "GND" (at 15 10 0)))''',encoding='utf8')
    js,out=tmp_path/'review.json',tmp_path/'out'
    assert cli.main(['review',str(file),'--json',str(js)]) in (0,1)
    assert cli.main(['checkup','--file',str(file),'--out',str(out)]) in (0,1,3)
    a,b=[json.loads(p.read_text('utf8'))['power_paths'] for p in (js,out/'report.json')]
    assert a==b and a['boards'][0]['modules']['signal_ports']['J1']==[dict(pin='J1.T',net='MIC',peer='R1.1')]
