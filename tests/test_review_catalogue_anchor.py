"""An explicit, independent archive quantity may corroborate an MPN reading."""
import pytest

from boardwise.core.model import Component, DesignModel, Pin
from boardwise.rules.params import ValueMpnMatch


def model():
    c = Component(uid='lib', designator='R77', value='470', mpn='MF1/2W-2K±1%-ST52',
                  lcsc_part='C12345', pins=[Pin('1', '1', 'A'), Pin('2', '2', 'B')],
                  props={'Type':'金属膜电阻', 'LCSC Part Name':'金属膜电阻 2kΩ ±1% 500mW',
                         'device_uuid':'unit', 'identity_provenance':['mpn=device','lcsc_part=device']})
    return DesignModel(components={'R77':c})


def test_nominal_has_its_own_field_and_location():
    rule = ValueMpnMatch()
    board = model()
    [row] = rule.outcomes(board)
    assert row.state == 'VIOLATION'
    [hit] = rule.check(board)
    assert hit.severity == 'WARN' and hit.target.component_ref == 'R77'
    assert not hit.target.suggested_after
    assert 'LCSC Part Name' in row.message and '2kΩ' in row.message
    assert any('C12345' in e and '2kΩ' in e for e in hit.evidence)


@pytest.mark.parametrize('key,value', [
    ('LCSC Part Name', '金属膜电阻 2k ±1%'), ('LCSC Part Name', '电阻 2kΩ 3kΩ'),
    ('LCSC Part Name', '电阻 2kΩ / 2kΩ'), ('LCSC Part Name', '电阻 2kΩ~4k'),
    ('LCSC Part Name', '电阻 ≤2kΩ'), ('LCSC Part Name','电阻 2MΩ'),
    ('LCSC Part Name','电阻 470Ω'), ('LCSC Part Name','电阻 2kV'),
    ('LCSC Part Name',None), ('Type','热敏电阻'), ('Type','电容'),
    ('identity_provenance', ['mpn=instance','lcsc_part=device']), ('device_uuid',''),
    ('LCSC Part Name','阻抗 2kΩ 传感器'), ('LCSC Part Name', ['2kΩ']),
])
def test_catalogue_is_not_a_free_text_override(key,value):
    m = model()
    m.components['R77'].props[key] = value
    assert ValueMpnMatch().outcomes(m)[0].state == 'UNKNOWN'


@pytest.mark.parametrize('change', ['multiple','code','repeated','cross-page','pins','wrong-ref'])
def test_ambiguous_subject_does_not_acquire_an_anchor(change):
    m = model()
    c = m.components['R77']
    if change=='multiple':
        c.mpn='RC0603FR-074K7L'
        c.props['LCSC Part Name']='金属膜电阻 4.7kΩ ±1%'
    if change=='code': c.lcsc_part=''
    if change=='repeated': m.duplicate_designators=['R77']
    if change=='cross-page': m.cross_page_designators={'R77':['one','two']}
    if change=='pins': c.pins[1].number='1'
    if change=='wrong-ref': c.designator='R78'
    assert ValueMpnMatch().outcomes(m)[0].state=='UNKNOWN'


def test_amplitude_and_078_unknown_stay_intact():
    m=model()
    c=m.components['R77']
    c.value='1k'
    assert ValueMpnMatch().outcomes(m)[0].state=='OK'
    c.props={}
    c.mpn='MF1/4W-1K±1%-ST52'
    c.value='330'
    assert ValueMpnMatch().outcomes(m)[0].state=='UNKNOWN'
