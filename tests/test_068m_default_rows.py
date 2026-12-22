"""Exercise default double-pad recovery on two synthetic single-island models."""
from dataclasses import replace

import pytest

import test_068g_pullup_seat as opto
import test_068i_signal_shunt as mcu
from boardwise.core.layoutplan import LayoutPlan, ROUTE_REFERENCE_REPLAY
from boardwise.engines import drawapply, drawcompiler as dc, readability


def _case(kind):
    c, p, book, budget = mcu._case(False)
    if kind == 'opto':
        capacitor = book['C']
        c, p, book, budget = opto._case('default', False)
        book['C'] = capacitor
    return c, replace(p, text_placement=''), book, budget


def _moves(layout, circuit, presentation, book):
    plan = drawapply.module_plan(layout, circuit, presentation, book,
                                 lcsc_by_part={part.part_id: 'C1' for part in layout.parts})
    return [(m.owner_kind, m.spec_id, m.role, m.x, m.y) for m in plan.change.attribute_moves]


@pytest.mark.parametrize('kind,affected', [('mcu', {'C1', 'C2', 'C3', 'C4', 'C6'}),
                                            ('opto', {'C4'})])
def test_default_reseats_only_blocked_parts(kind, affected):
    c, p, book, budget = _case(kind)
    result = dc.compile(c, p, book, budget)
    assert result.ok, result.failures
    assert not p.text_placement and not p.part_texts
    assert len(result.candidates) == 1
    assert len(result.rejected) + 1 <= budget.max_candidates
    plan = LayoutPlan.from_dict(result.candidates[0].to_jsonable())
    assert not readability.check(plan, c, p, book, page_box=budget.page_box).hard_violations
    nl = readability.derive_netlist(plan, book)
    groups = {n.id: set(n.members) for n in c.nets}
    if kind == 'mcu':
        groups['GND'].add('U7.63')
        groups['VCC_3V3'].add('U7.64')
    joined = set().union(*groups.values())
    assert set(nl.wired_pins) == joined
    for group in groups.values():
        assert all(set(nl.group_of(member)) == group for member in group)
    assert all(set(nl.group_of(pin)) == {pin} for pin in set(nl.pin_points) - joined)
    expected = [('part', t.part_id, t.kind, *t.bbox[:2])
                for t in plan.texts if t.part_id in affected]
    assert len(expected) == 2 * len(affected)
    assert _moves(plan, c, p, book) == expected
    assert not _moves(replace(plan, route=ROUTE_REFERENCE_REPLAY), c, p, book)


def test_no_default_repair_when_budget_is_spent():
    c, p, book, budget = _case('opto')
    result = dc.compile(c, p, book, replace(budget, max_candidates=1))
    assert not result.ok
    assert 'C4.2' in result.rejected[0].reason


def test_stated_side_blocks_automatic_retry():
    c, p, book, budget = _case('opto')
    result = dc.compile(c, replace(p, part_texts={'C4': 'right'}), book, budget)
    assert not result.ok
    assert 'C4.2' in result.rejected[0].reason
