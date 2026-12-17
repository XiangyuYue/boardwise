"""LDO-local IN/OUT supply-role aliases, without changing the shared role table."""
from dataclasses import replace

import pytest

import test_068i_signal_shunt as symbols
from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.engines import drawcompiler as dc, readability


def _case(input_name='IN', output_name='OUT', ground_name='GND', extra=None):
    _, _, profiles, budget = symbols._case(False)
    pins = [(ground_name, -60, 10), (output_name, -60, 0), (input_name, -60, -10)]
    if extra:
        pins.append(extra)
    core = symbols._profile('LDO3', [-50.5, -20.5, 40.5, 20.5], pins)
    book = {k: profiles[k] for k in ('R', 'C', 'PWR-GND')}
    book['LDO3'] = core
    parts = [('U1', 'LDO3', '3.3V LDO'), ('C1', 'C', '10uF/16V'),
             ('C2', 'C', '22uF/6.3V'), ('R1', 'R', '1k')]
    nets = [('SUPPLY', 'power', 'U1.3 C1.1'), ('REG', 'power', 'U1.2 C2.1 R1.1'),
            ('RETURN', 'gnd', 'U1.1 C1.2 C2.2 R1.2')]
    if extra:
        nets.append(('OTHER', 'power', 'U1.4'))
    circuit = CircuitSpec.from_dict({
        'parts': [dict(id=id_, symbolRef=ref, value=value) for id_, ref, value in parts],
        'nets': [{'id': n, 'class': kind, 'members': m.split()} for n, kind, m in nets]})
    presentation = PresentationSpec.from_dict({'grammarRef': 'ldo', 'modules': [
        dict(id='supply', core='U1', parts=[k for k, _, _ in parts], role='ldo')]})
    return circuit, presentation, book, budget


@pytest.mark.parametrize('input_name,output_name', [('IN', 'OUT'), ('VIN', 'VOUT')])
def test_supply_roles_compile_with_all_pins_on_the_right_nets(input_name, output_name):
    c, p, book, budget = _case(input_name, output_name)
    result = dc.compile(c, p, book, budget)
    assert result.ok, result.failures
    plan = result.candidates[0]
    gate = readability.check(plan, c, p, book, page_box=budget.page_box)
    assert not gate.hard_violations and not gate.grammar_findings
    netlist = readability.derive_netlist(plan, book)
    expected_pin_count = sum(len(book[part.symbol_ref].pins) for part in c.parts)
    assert expected_pin_count == 9
    assert len(netlist.wired_pins) == expected_pin_count
    for net in c.nets:
        expected = set(net.members)
        assert all(set(netlist.group_of(pin)) == expected for pin in expected)
        assert any(set(group) == expected for group in netlist.conductor_pins.values())


@pytest.mark.parametrize('extra', [('VIN', 50, 0), ('VOUT', 50, 0)])
def test_alias_and_existing_supply_role_on_different_nets_is_refused(extra):
    c, p, book, _ = _case(extra=extra)
    binding = dc.bind_grammar(c, p, book)
    assert not binding.ok
    assert any('different nets' in failure.detail for failure in binding.failures)


def _duplicate_supply_on_same_net(extra, net_id):
    c, p, book, budget = _case(extra=extra)
    data = c.to_jsonable()
    other = next(net for net in data['nets'] if net['id'] == 'OTHER')
    data['nets'].remove(other)
    next(net for net in data['nets'] if net['id'] == net_id)['members'].extend(other['members'])
    return CircuitSpec.from_dict(data), p, book, budget


@pytest.mark.parametrize('extra,net_id', [(('VIN', 50, 0), 'SUPPLY'),
                                          (('VOUT', 50, 0), 'REG')])
def test_alias_and_existing_supply_role_on_same_net_is_one_node(extra, net_id):
    c, p, book, budget = _duplicate_supply_on_same_net(extra, net_id)
    binding = dc.bind_grammar(c, p, book)
    assert binding.ok, binding.failures
    evidence = binding.bindings_for('core')[0].evidence
    assert 'LDO supply alias IN→VIN' in evidence
    assert 'LDO supply alias OUT→VOUT' in evidence
    assert f'{extra[0]}: pins' in evidence and 'one role, one node' in evidence
    result = dc.compile(c, p, book, budget)
    assert result.ok, result.failures
    plan = result.candidates[0]
    gate = readability.check(plan, c, p, book, page_box=budget.page_box)
    assert not gate.hard_violations and not gate.grammar_findings
    netlist = readability.derive_netlist(plan, book)
    assert len(netlist.wired_pins) == 10
    for net in c.nets:
        expected = set(net.members)
        assert all(set(netlist.group_of(pin)) == expected for pin in expected)
        assert any(set(group) == expected for group in netlist.conductor_pins.values())


def test_missing_ground_role_is_still_refused():
    c, p, book, _ = _case(ground_name='ADJ')
    assert not dc.bind_grammar(c, p, book).ok


def test_explicit_conflicting_electrical_role_is_not_overwritten():
    c, p, book, _ = _case()
    core = book['LDO3']
    book['LDO3'] = replace(core, pins=[*core.pins[:2],
                                      replace(core.pins[2], electrical_role='SIGNAL')])
    assert not dc.bind_grammar(c, p, book).ok
