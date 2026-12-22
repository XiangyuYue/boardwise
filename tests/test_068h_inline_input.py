"""The same single cell should draw with or without a redundant parts list."""
from dataclasses import replace

import pytest

from boardwise.engines import drawcompiler as dc, readability
from test_068g_pullup_seat import _case


def _first(c, p, book, budget):
    result = dc.compile(c, p, book, budget)
    assert result.ok, result.failures
    plan = result.candidates[0]
    graph = readability.derive_netlist(plan, book)
    for net in c.nets:
        assert all(set(graph.group_of(pin)) == set(net.members) for pin in net.members)
        if len(net.members) > 1:
            assert any(set(net.members) <= set(group) for group in graph.conductor_pins.values())
    gate = readability.check(plan, c, p, book, page_box=budget.page_box)
    assert not gate.hard_violations
    assert gate.soft_metrics['crossings'] == 0
    return plan, graph.pin_points


@pytest.mark.parametrize('flag', [True, False])
def test_whole_page_keeps_the_pullup_and_geometry(flag):
    c, p, book, budget = _case(flag=flag)
    explicit, pins = _first(c, p, book, budget)
    lean, actual = _first(c, replace(p, modules=[]), book, budget)
    assert actual['R8.1'][0] == actual['R8.2'][0]
    assert actual['R8.1'][1] > actual['R8.2'][1] == actual['U7.4'][1]
    assert actual == pins
    for attr in ('parts', 'segments', 'junctions', 'labels', 'texts', 'power_symbols'):
        assert getattr(explicit, attr) == getattr(lean, attr), attr


@pytest.mark.parametrize('flag', [True, False])
def test_series_input_is_one_straight_wire(flag):
    c, p, book, budget = _case(flag=flag)
    plan, pins = _first(c, p, book, budget)
    outer, inner, host = (pins[k] for k in ('R1.1', 'R1.2', 'U7.1'))
    assert outer[1] == inner[1] == host[1] > pins['U7.2'][1]
    assert outer[0] < inner[0] < host[0]
    wire, = [s for s in plan.segments if s.net == 'LED']
    assert sorted(wire.points) == [inner, host]


@pytest.mark.parametrize('mode', ['default', 'plain', 'side', 'capacitor', 'ambiguous',
                                  'lock', 'input-side', 'module-side', 'explicit', 'not-resistor',
                                  'zero', 'reversed', 'two-inputs'])
def test_unrelated_or_explicit_inputs_keep_the_shelf(mode):
    c, p, book, budget = _case(mode)
    if mode == 'input-side':
        p = replace(p, modules=[], side_preferences={**p.side_preferences, 'input': 'right'})
    elif mode == 'module-side':
        p = replace(p, modules=[replace(p.modules[0], side_preferences={'input': 'right'})])
    elif mode == 'explicit':
        p = replace(p, modules=[replace(p.modules[0], free_parts=['R1'])])
    elif mode in ('not-resistor', 'zero'):
        value = '1nF' if mode == 'not-resistor' else '0R'
        c = replace(c, parts=[replace(r, value=value) if r.id == 'R1' else r for r in c.parts])
    elif mode == 'reversed':
        p = replace(p, modules=[])
        swap = {'R1.1': 'R1.2', 'R1.2': 'R1.1'}
        c = replace(c, nets=[replace(n, members=[swap.get(k, k) for k in n.members]) for n in c.nets])
    elif mode == 'two-inputs':
        p = replace(p, modules=[])
        c.parts.append(replace(c.part('R1'), id='R5'))
        c.nets.extend([replace(c.net('IN'), id='OTHER_IN', members=['R5.1']),
                       replace(c.net('LED'), id='LED2', members=['R5.2', 'U7.5'])])
        host = book['HOST']
        host.pins.append(replace(host.pins[0], number='5', name='B', tip=(-45, 0)))
    ctx = dc._prepare(c, p, dc.bind_grammar(c, p, book), book, budget).context
    assert ctx is not None and ctx.slots['R1'].kind == 'free'
    origins, _, _ = dc._chain_and_shelf_layout(ctx, dc._Variant('first', 1, 0))
    assert origins['R1'][1] < origins['U7'][1]
    if mode == 'two-inputs':
        assert origins['R5'][1] == origins['R1'][1]
