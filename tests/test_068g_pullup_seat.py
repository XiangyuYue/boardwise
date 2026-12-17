"""Exercise the mixed-island shelf through actual binding and routing."""
import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolProfile
from boardwise.engines import drawcompiler as dc, readability


def _profile(ref, box, pins, x=-10):
    return SymbolProfile.from_dict({
        'symbolRef': ref, 'title': ref, 'body': box,
        'pins': [dict(number=str(i), name=name, direction='left' if dx < 0 else 'right',
                      length=10, tip=[dx, dy])
                 for i, (name, dx, dy) in enumerate(pins, 1)],
        'texts': [dict(kind='reference', x=x, y=20 if len(pins)==4 else 5),
                  dict(kind='value', x=x, y=-25 if len(pins)==4 else -15)] if pins else [],
    })


def _case(mode='wire', flag=True):
    book = {
        'HOST': _profile('HOST', [-25.5,-17.5,25.5,17.5],
                         [('AN',-45,10),('CAT',-45,-10),('EM',45,-10),('COL',45,10)], -25),
        'R': _profile('R', [-10.5,-4.5,10.5,4.5], [('1',-20,0),('2',20,0)]),
        'C': _profile('C', [-5.5,-8.5,5.5,8.5], [('1',-15,0),('2',15,0)]),
        'PWR-GND': _profile('PWR-GND', [-10,0,10,10], []),
    }
    if flag:
        book['PWR-RAIL'] = _profile('PWR-RAIL', [-5.5,0,5.5,10.5], [])
    parts = [('U7','HOST','ISO'), ('R1','R','1k'), ('R8','R','1nF' if mode=='capacitor' else '4k7'),
             ('R9','R','10k'), ('C4','C','2nF')]
    nets = [('IN','signal',['R1.1']), ('LED','signal',['U7.1','R1.2']),
            ('GND','gnd',['U7.2','U7.3','C4.2','R9.2']), ('RAIL','power',['R8.1']),
            ('OUT','signal',['U7.4','R8.2','C4.1','R9.1'])]
    if mode=='ambiguous':
        parts.append(('R6','R','10k'))
        nets[-1][2].append('R6.2')
        nets.append(('OTHER','power',['R6.1']))
    c = CircuitSpec.from_dict({
        'parts': [dict(id=k, symbolRef=ref, value=v) for k,ref,v in parts],
        'nets': [{'id':k,'class':cls,'members':m} for k,cls,m in nets],
    })
    spec = dict(grammarRef='mixed-island', modules=[dict(id='cell',parts=[k for k,_,_ in parts])])
    if mode!='default':
        spec['labelPolicy'] = {'highFanout':'wire'}
    if mode!='plain':
        spec['textPlacement'] = 'native-attr'
    if mode=='side':
        spec['sidePreferences'] = {'power':'left'}
    if mode=='lock':
        spec['userLocks'] = [{'partId':'R8','x':300,'y':400,'rotation':0}]
    return c, PresentationSpec.from_dict(spec), book, dc.CompileBudget(page_box=(0,0,1170,825))


def _placement(mode):
    c,p,b,budget = _case(mode)
    ctx = dc._prepare(c,p,dc.bind_grammar(c,p,b),b,budget).context
    assert ctx is not None and ctx.slots['R8'].kind=='free'
    origins,poses,_ = dc._chain_and_shelf_layout(ctx, dc._Variant('first',1,0))
    return origins,poses


@pytest.mark.parametrize('flag',[True,False])
def test_pullup_lands_on_the_output_without_crossing_return(flag):
    c,p,b,budget = _case(flag=flag)
    result = dc.compile(c,p,b,budget)
    assert result.ok, result.failures
    plan = result.candidates[0]
    graph = readability.derive_netlist(plan,b)
    for net in c.nets:
        assert all(set(graph.group_of(k))==set(net.members) for k in net.members)
        if len(net.members)>1:
            assert any(set(net.members)<=set(group) for group in graph.conductor_pins.values())
    gate = readability.check(plan,c,p,b,page_box=budget.page_box)
    assert not gate.hard_violations
    assert gate.soft_metrics['crossings']==0
    pins = graph.pin_points
    assert pins['U7.4'][1]==pins['R8.2'][1]==pins['C4.1'][1] < pins['R8.1'][1]
    assert pins['U7.4'][0]<pins['R8.2'][0]<pins['C4.1'][0]
    assert any(q.net=='RAIL' for q in plan.power_symbols)==flag


@pytest.mark.parametrize('mode',['default','plain','side','capacitor','ambiguous','lock'])
def test_other_placements_keep_the_free_shelf_or_lock(mode):
    origins,poses = _placement(mode)
    assert poses['R8'].rotation==0
    if mode=='lock':
        assert origins['R8']==(300,400)
    else:
        assert origins['R8'][1]==origins['R1'][1]<origins['U7'][1]
