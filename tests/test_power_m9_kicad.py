"""Independent flat schematic probes for power symbols and ERC flags."""
import pytest

from boardwise import cli
from boardwise.parsers.kicad import read_kicad_schematic_model, schematic_connectivity


def flat(path, flag='PWR_FLAG', etype='power_out'):
    path.write_text(f'''(kicad_sch (version 20231120)
      (lib_symbols
        (symbol "power:Test" (power) (symbol "Test_0_0"
           (pin {etype} line (at 0 0 0) (name "pwr") (number "1"))))
        (symbol "Reg" (symbol "Reg_1_1"
           (pin power_in line (at 0 0 0) (name "IN") (number "1"))
           (pin power_in line (at 5 0 0) (name "GND") (number "2"))
           (pin power_out line (at 10 0 0) (name "OUT") (number "3")))))
      (symbol (lib_id "Reg") (at 10 10 0) (property "Reference" "U87") (property "Value" "LDO"))
      (symbol (lib_id "power:Test") (at 10 10 0) (property "Reference" "#FLG1") (property "Value" "{flag}"))
      (symbol (lib_id "power:Test") (at 15 10 0) (property "Reference" "#FLG2") (property "Value" "{flag}"))
      (label "GND" (at 15 10 0)) (global_label "VIN" (at 10 10 0)) (label "OUT" (at 20 10 0)))''',encoding='utf8')
    return path


@pytest.mark.parametrize('flag,etype',[('PWR_FLAG','power_out'), ('','power_in')])
def test_separate_rails(tmp_path,flag,etype):
    path=flat(tmp_path/'flags.kicad_sch',flag,etype)
    assert schematic_connectivity(path).net_of == {(0,'1'):'VIN',(0,'2'):'GND',(0,'3'):'OUT'}
    model=read_kicad_schematic_model(path)
    assert list(model.components)==['U87']
    assert [p.net for p in model.components['U87'].pins]==['VIN','GND','OUT']


def test_real_global_power_still_connects(tmp_path):
    path=flat(tmp_path/'real.kicad_sch','VCC','power_in')
    assert schematic_connectivity(path).net_of == {(0,'1'):'VCC',(0,'2'):'VCC',(0,'3'):'OUT'}


def test_kicad_assembly_and_pin_metadata(tmp_path):
    from boardwise.engines.powerroles import assembly_uncertain
    path=flat(tmp_path/'unfitted.kicad_sch')
    path.write_text(path.read_text('utf8').replace('(lib_id "Reg")','(lib_id "Reg") (dnp yes)'),encoding='utf8')
    m=read_kicad_schematic_model(path)
    assert assembly_uncertain(m.components['U87'])
    assert m.raw['powerInputPins']=={'U87':['1','2']}
    assert m.nets['VIN'].pins==[('U87','1')]


def test_review_consumer_keeps_input_on_separate_net(tmp_path):
    path=flat(tmp_path/'flags.kicad_sch')
    md=tmp_path/'review.md'
    assert cli.main(['review',str(path),'--md',str(md)]) in (0,1)
    text=md.read_text('utf8')
    assert 'U87.1' in text and 'VIN' in text


@pytest.mark.parametrize('unit,second,number,duplicate',[
    (2,'Dual','4',False), (1,'Dual','4',True), (2,'Other','4',True), (2,'Dual','1',True)])
def test_separate_units_and_real_collisions(tmp_path,unit,second,number,duplicate):
    from boardwise.engines.review import run_review
    path=tmp_path/'units.kicad_sch'
    path.write_text(f'''(kicad_sch
      (lib_symbols (symbol "Dual"
        (symbol "Dual_1_1" (pin input line (at 0 0 0) (name "A") (number "1")))
        (symbol "Dual_2_1" (pin input line (at 0 0 0) (name "B") (number "{number}")))))
      (symbol (lib_id "Dual") (at 10 10 0) (unit 1) (uuid "unit-1")
        (property "Reference" "U90") (property "Value" "Dual"))
      (symbol (lib_id "Dual") (at 15 10 0) (unit {unit}) (uuid "unit-2")
        (property "Reference" "U90") (property "Value" "{second}"))
      (label "L" (at 10 10 0)) (label "R" (at 15 10 0)))''',encoding='utf8')
    m=read_kicad_schematic_model(path)
    assert bool(m.duplicate_designators)==duplicate
    assert ('R' in m.unproven_nets)==duplicate
    assert any(f.rule_id=='conn-duplicate-designators' for f in run_review(m))==duplicate
    assert m.nets['R'].pins==([] if duplicate else [('U90','4')])
    assert {p.number:p.net for p in m.components['U90'].pins}==({'1':'L'} if duplicate else {'1':'L','4':'R'})
