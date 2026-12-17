"""A fixed-output package with an ambiguous pad name, exercised without host data."""
from dataclasses import replace

import pytest

import test_068i_signal_shunt as symbols
from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.engines import drawcompiler as dc, readability
from boardwise.engines.grammar.base import role_pins


def _case(model='AMS1117-3.3', ground='gnd'):
    _, _, profiles, budget = symbols._case(False)
    core = symbols._profile(model, [-50.5, -20.5, 40.5, 20.5], [
        ('ADJ(GND)', -60, 10), ('VOUT', -60, 0), ('VIN', -60, -10), ('VOUT', 50, 0)])
    book = {k: profiles[k] for k in ('R', 'C', 'PWR-GND')}
    book[model] = replace(core, title=model + ' LDO (SOT-223)')
    parts = [('U5', model, '3.3V 1A LDO'), ('C7', 'C', '10uF/16V'),
             ('C8', 'C', '22uF/6.3V'), ('R2', 'R', '1k')]
    nets = [('SUPPLY', 'power', 'U5.3 C7.1'), ('REG', 'power', 'U5.2 U5.4 C8.1 R2.1'),
            ('RETURN', ground, 'U5.1 C7.2 C8.2 R2.2')]
    c = CircuitSpec.from_dict({
        'parts': [dict(id=id_, symbolRef=ref, value=v) for id_, ref, v in parts],
        'nets': [{'id': n, 'class': kind, 'members': m.split()} for n, kind, m in nets]})
    p = PresentationSpec.from_dict({'grammarRef': 'ldo', 'modules': [
        dict(id='supply', core='U5', parts=[k for k, _, _ in parts], role='ldo')]})
    return c, p, book, budget


def test_fixed_ground_is_local_to_ldo_binding():
    c, p, book, _ = _case()
    binding = dc.bind_grammar(c, p, book)
    assert binding.ok, binding.failures
    assert binding.net_of('gnd') == 'RETURN'
    assert 'ADJ(GND)' in binding.bindings_for('core')[0].evidence
    assert 'GND' not in role_pins(book['AMS1117-3.3'])
    assert not book['AMS1117-3.3'].pins[0].electrical_role


@pytest.mark.parametrize('fault', ['adjustable', 'unknown', 'wrong_net', 'role', 'package',
                                   'split', 'mpn', 'lcsc', 'pin_number', 'bare_adj'])
def test_an_ambiguous_or_contradictory_pad_does_not_bind(fault):
    model = {'adjustable': 'AMS1117-ADJ', 'unknown': 'UNKNOWN-3.3'}.get(fault, 'AMS1117-3.3')
    c, p, book, _ = _case(model, 'signal' if fault == 'wrong_net' else 'gnd')
    core = book[model]
    if fault == 'unknown':
        book[model] = replace(core, title='AMS1117-3.3 LDO (SOT-223)')
    if fault == 'package':
        book[model] = replace(core, title=model + ' SOT-89')
    if fault in ('role', 'pin_number', 'bare_adj'):
        change = {'role': dict(electrical_role='ADJ'), 'pin_number': dict(number='5'),
                  'bare_adj': dict(name='ADJ')}[fault]
        book[model] = replace(core, pins=[replace(core.pins[0], **change), *core.pins[1:]])
    if fault == 'mpn':
        c = replace(c, parts=[replace(c.parts[0], mpn='AMS1117-ADJ'), *c.parts[1:]])
    if fault == 'lcsc':
        c = replace(c, parts=[replace(c.parts[0], lcsc='C12345'), *c.parts[1:]])
    if fault == 'split':
        c = replace(c, nets=[replace(c.nets[0], members=[*c.nets[0].members, 'U5.4']),
                             replace(c.nets[1], members=['U5.2', 'C8.1', 'R2.1']), c.nets[2]])
    assert not dc.bind_grammar(c, p, book).ok


def test_ldo_default_repair_keeps_all_three_nets_on_wire():
    c, p, book, budget = _case()
    result = dc.compile(c, p, book, budget)
    assert result.ok, result.failures
    plan = result.candidates[0]
    assert not readability.check(plan, c, p, book, page_box=budget.page_box).hard_violations
    nl = readability.derive_netlist(plan, book)
    assert len(nl.wired_pins) == 10
    for net in c.nets:
        group = set(net.members)
        assert all(set(nl.group_of(pin)) == group for pin in group)
        assert any(set(members) == group for members in nl.conductor_pins.values())
    assert len(result.candidates) + len(result.rejected) <= budget.max_candidates
