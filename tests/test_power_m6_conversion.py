"""Independent power balance, voltage sag and thermal checks."""
import pytest

from boardwise.engines.powerreview import power_review, render_power_paths
from test_power_m3_budget import driver, inlet, part, set_fields, supply, demand


def converter(kind='LDO',vin='5V',vout='3.3V'):
    m = supply(inlet('J1','RAW',None),part('U1',kind,('VIN','RAW'),('GND','GND'),('VOUT','OUT')))
    driver(m,limit='2A',copper='0Ω')
    set_fields(m,'J1',SupplyVoltage=vin)
    set_fields(m,'U1',Converter=kind,SupplyVoltage=vout,CurrentLimit='1A',CopperResistance='0Ω',
               MinVoltage='2V',MaxVoltage='18V',PowerLimit='500mW',AmbientTemperature='40°C',
               ThermalResistance='100°C/W',MaxJunctionTemperature='100°C')
    if kind=='LDO':
        set_fields(m,'U1',QuiescentCurrent='1mA',Dropout='200mV')
    else:
        set_fields(m,'U1',Efficiency='80%')
    demand(m)
    set_fields(m,'U5',MinVoltage='3V',MaxVoltage='13V')
    return m


def result(m,mode='normal'):
    return power_review(m)['boards'][0]['conversion']['cases']['before'][mode]


def test_ldo():
    m=converter()
    row=result(m)
    u=row['stages']['U1']
    assert u['status']=='within'
    assert u['input_a']==pytest.approx(.201)
    assert u['headroom_v']==pytest.approx(1.5)
    assert u['loss_w']==pytest.approx(.345)
    assert u['junction_c']==pytest.approx(74.5)
    assert u['junction_margin_c']==pytest.approx(25.5)
    assert row['sources']['J1.1']['current_a']==pytest.approx(.201)
    peak=result(m,'maximum')['stages']['U1']
    assert peak['status']=='over' and peak['junction_margin_c']==pytest.approx(-8.5)
    assert '结温' in '\n'.join(render_power_paths(power_review(m)))


@pytest.mark.parametrize('kind,vin,vout,amps,loss',[
    ('Buck','12V','5V',1.25/12,.25),('Boost','5V','12V',.6,.6)])
def test_switching(kind,vin,vout,amps,loss):
    m=converter(kind,vin,vout)
    u=result(m)['stages']['U1']
    assert u['input_a']==pytest.approx(amps)
    assert u['loss_w']==pytest.approx(loss)
    assert u['efficiency']==pytest.approx(.8)


def test_fixed_point_with_sibling():
    m=converter('Buck','12V','5V')
    m.components['U6']=part('U6','IC',('VDD','RAW'),('GND','GND'),('X','S'))
    demand(m,'U6','1A','1A')
    set_fields(m,'J1',CopperResistance='1Ω')
    # VIN = 12 - (1 + 1.25/VIN). Select the stable high voltage root.
    u=result(m)['stages']['U1']
    assert u['input_v']==pytest.approx((11+116**.5)/2)
    assert u['input_v']*u['input_a']==pytest.approx(1.25)
    set_fields(m,'J1',CopperResistance='40Ω')
    assert result(m)['stages']['U1']['status']!='within'


def test_cascade_and_source_overload():
    m=converter()
    m.components['U2']=part('U2','Buck',('VIN','BAT'),('GND','GND'),('VOUT','RAW'))
    m.components['J1'].pins[0].net='BAT'
    set_fields(m,'J1',SupplyVoltage='12V',CurrentLimit='100mA')
    set_fields(m,'U2',Converter='Buck',SupplyVoltage='5V',Efficiency='80%',CurrentLimit='500mA',CopperResistance='0Ω')
    r=result(m)
    assert r['sources']['J1.1']['current_a']==pytest.approx(.201*5/.8/12)
    assert r['sources']['J1.1']['status']=='over'
    assert r['status']=='over'


@pytest.mark.parametrize('field,bad', [('Efficiency','0%'),('Efficiency','105%'),('Efficiency','80'),
    ('LoadCurrent','1mA'),('QuiescentCurrent','2mA'),('Converter','Boost'),('Converter','??')])
def test_no_fabricated_input(field,bad):
    m=converter('Buck','12V','5V')
    set_fields(m,'U1',**{field:bad})
    u=result(m)['stages']['U1']
    assert u['status']!='within' and u['input_a'] is None and u['gaps']


def test_missing_thermal_and_dropout():
    m=converter(vin='3.4V')
    set_fields(m,'U1',ThermalResistance='1')
    u=result(m)['stages']['U1']
    assert u['headroom_v']==pytest.approx(-.1) and u['status']=='over'
    assert u['junction_c'] is None
    set_fields(m,'U1',QuiescentCurrent=None)
    assert result(m)['stages']['U1']['input_a'] is None


def test_cycle_rejected():
    m=converter()
    m.components.pop('J1')
    m.components['U2']=part('U2','Buck',('VIN','OUT'),('GND','GND'),('VOUT','RAW'))
    set_fields(m,'U2',Converter='Buck',SupplyVoltage='5V',Efficiency='80%',CurrentLimit='500mA',CopperResistance='0Ω')
    assert '循环' in str(result(m)['gaps'])


def test_datasheet_dropout_only_at_published_test_point():
    from test_power_m4_facts import ldo
    m=ldo()
    driver(m,copper='0Ω')
    set_fields(m,'U1',QuiescentCurrent='1mA',CopperResistance='0Ω')
    m.components['U5']=part('U5','MCU',('VDD','OUT'),('GND','GND'),('X','SIG'))
    demand(m,peak='500mA')
    assert result(m)['stages']['U1']['headroom_v'] is None
    peak=result(m,'maximum')['stages']['U1']
    assert peak['headroom_v']==pytest.approx(1.462)
    assert 'p.6' in peak['dropout_basis']


def test_enable_and_uncertain_copper():
    from boardwise.core.model import Pin
    m=converter()
    m.components['U1'].pins.append(Pin('4','EN','LOGIC'))
    assert result(m)['stages']['U1']['input_a'] is None
    m.components['U1'].pins[-1].net='RAW'
    m.components['J1'].props.pop('Boardwise.CopperResistance')
    assert result(m)['stages']['U1']['input_a'] is None
