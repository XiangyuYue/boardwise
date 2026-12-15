import pytest

from boardwise.engines.powerreview import power_review, render_power_paths
from test_power_m3_budget import set_fields, transfer, demand, driver, supply, inlet, part
from test_power_m6_conversion import converter


def events(m):
    return power_review(m)['boards'][0]['events']


def test_startup_propagates_and_adds_delays():
    m=converter()
    set_fields(m,'J1',ReadyTime='1ms',CurrentLimit='500mA')
    set_fields(m,'U1',ReadyTime='500us')
    set_fields(m,'U5',RequiredBy='1.2ms',StartupCurrent='600mA')
    e=events(m)
    r=e['cases']['startup']
    assert r['sources']['J1.1']['current_a']==pytest.approx(.601)
    assert r['sources']['J1.1']['status']=='over'
    assert r['loads']['U5.1']['ready_ms']==pytest.approx(1.5)
    assert r['loads']['U5.1']['timing_margin_ms']==pytest.approx(-.3)
    assert r['loads']['U5.1']['state']=='risk'
    assert '启动' in '\n'.join(render_power_paths(power_review(m)))


def test_upstream_open():
    m=converter()
    set_fields(m,'U1',PowerLimit='1W',MaxJunctionTemperature='125°C')
    m.components['F9']=part('F9','Fuse',('1','BAT'),('2','RAW'))
    m.components['J1'].pins[0].net='BAT'
    set_fields(m,'F9',SeriesResistance='0Ω',CopperResistance='0Ω')
    e=events(m)
    for k in ['open:J1','open:F9','open:U1']:
        leaf=e['cases'][k]['loads']['U5.1']
        assert leaf['state']=='lost' and leaf['voltage_v'] is None
        assert 'U1.3' in leaf['prior_chain'] and leaf['event']==k
    assert e['cases']['before']['loads']['U5.1']['state']=='reachable'
    assert e['cases']['startup']['loads']['U5.1']['state']=='unknown'


def test_thermal_risk_precedes_fault():
    e=events(converter())
    assert e['cases']['before']['loads']['U5.1']['state']=='risk'
    assert e['cases']['open:J1']['loads']['U5.1']['state']=='lost'


def test_dropout_is_not_loss_claim():
    m=converter(vin='3.4V')
    row=events(m)['cases']['before']['loads']['U5.1']
    assert row['state']=='risk' and '压差' in str(row['reasons'])


def uninterrupted():
    m=transfer()
    set_fields(m,'J1',CopperResistance='0Ω')
    for ref in ('F1','F2'):
        set_fields(m,ref,SeriesResistance='0Ω')
    set_fields(m,'U5',HoldCapacitance='100uF',TransferGap='40us',HoldIsolated='yes')
    return m


def test_transfer_time_and_overlap():
    m=uninterrupted()
    e=events(m)['cases']
    assert e['break_first']['loads']['U5.1']['state']=='lost'
    hold=e['break_first']['loads']['U5.1']['hold']
    assert hold['ideal_us']==pytest.approx(25) and hold['margin_us']==pytest.approx(-15)
    assert hold['status']=='insufficient'
    assert e['make_first']['loads']['U5.1']['state']=='unknown'
    assert e['after']['loads']['U5.1']['state']=='risk'
    set_fields(m,'U5',TransferGap='10us')
    assert events(m)['cases']['break_first']['loads']['U5.1']['hold']['status']=='upper_bound_only'


def test_hold_uses_terminal_voltage():
    m=uninterrupted()
    set_fields(m,'J1',CopperResistance='10mΩ')
    actual=events(m)['cases']['break_first']['loads']['U5.1']['hold']
    assert actual['ideal_us']==pytest.approx(24)


@pytest.mark.parametrize('field,value',[('HoldIsolated','no'),('TransferGap','40'),('HoldCapacitance','100m'),('PeakCurrent','')])
def test_never_guess_hold(field,value):
    m=uninterrupted()
    set_fields(m,'U5',**{field:value})
    assert 'hold' not in events(m)['cases']['break_first']['loads']['U5.1']


def test_shared_demand_and_missing_startup():
    m=supply(inlet('J1','OUT',None),part('U6','IC',('VDD','OUT'),('GND','GND'),('X','S')))
    driver(m)
    demand(m)
    demand(m,'U6')
    set_fields(m,'U5',StartupCurrent='400mA')
    assert events(m)['cases']['startup']['sources']['J1.1']['current_a'] is None
    set_fields(m,'U6',StartupCurrent='300mA')
    assert events(m)['cases']['startup']['sources']['J1.1']['current_a']==pytest.approx(.7)
