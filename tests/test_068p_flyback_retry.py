"""A rejected flyback page can get one new placement within its own islands."""
from dataclasses import replace
import json
from pathlib import Path

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.pageframe import title_block_keepouts
from boardwise.core.presentationspec import PathAttachment, PresentationPath, PresentationSpec, UserLock
from boardwise.engines import drawapply, drawcompiler as dc, grammar, islandlayout, readability


BOX = (0., 0., 1170., 825.)


def case():
    # Rebuild the minimal input from the tracked block. No local captures needed.
    root = Path(__file__).resolve().parents[1] / 'blocklib' / 'specs'
    raw = json.loads((root / 'flyback_uc3845.circuit.json').read_text('utf8'))
    for group, fields in [('parts', ('id', 'symbolRef', 'value')), ('nets', ('id', 'class', 'members'))]:
        raw[group] = [{k: row[k] for k in fields} for row in raw[group]]
    raw['operatingConditions'] = {'note': 'D1 synthetic, no source annotations'}
    c = CircuitSpec.from_dict(raw)
    book = drawapply.load_library(root / 'flyback_uc3845.library.json')
    p = PresentationSpec.from_dict({
        'kind': 'boardwise-presentation-spec', 'specVersion': 1, 'grammarRef': 'flyback',
        'sidePreferences': {'input': 'left', 'output': 'right', 'power': 'top', 'gnd': 'bottom'},
        'modules': [dict(id='flyback', role='flyback', core='T1', parts=[part.id for part in c.parts])],
        'islands': [
            dict(id='power_stage', role='bridge', owner='T1', kind='core', group='flyback',
                 parts='T1 Q1 R5 D3 C11 C13 R7 R8 R9 U4 U5'.split()),
            dict(id='clamp', role='primary', owner='Q1', kind='functional', group='flyback',
                 side='left', parts='C5 R3 R15 D1'.split()),
            dict(id='sense', role='control', owner='Q1', kind='functional', group='flyback',
                 side='top', parts=['R4', 'C6']),
            dict(id='compensation', role='control', owner='U5', kind='functional', group='flyback',
                 side='right', parts=['C10', 'R10']),
        ],
        'mainPaths': [
            dict(id='primary_on', chain='net:HVDC part:T1 net:SW part:Q1 net:SRC part:R5 net:PGND'.split()),
            dict(id='secondary_off', chain='part:T1 net:SEC_SW part:D3 net:SEC_12V part:C11'.split()),
            dict(id='divider', chain='net:SEC_12V part:R7 net:FB_SENSE part:R8 net:SEC_GND'.split()),
        ],
    })
    return c, p, book


def test_retry_preserves_partition_and_continuous_returns():
    c, p, book = case()
    before = p.sha256()
    result = dc.compile(c, p, book, dc.CompileBudget(page_box=BOX, grid=5))
    assert len(result.rejected) == 1 and 'wire-through-body' in result.rejected[0].reason
    assert len(result.candidates) == 1, result.failures
    plan = result.best()
    assert any('flyback feedback' in n for n in plan.evidence.notes)
    assert plan.source.presentation_sha256 == p.sha256() == before
    assert not any(path.attachments for path in p.main_paths)
    gate = readability.check(plan, c, p, book, page_box=BOX, keepouts=title_block_keepouts(BOX))
    assert not gate.hard_violations
    assert not readability.soft_floor_violations(plan, gate.soft_metrics, book)
    assert gate.soft_metrics['crossings'] == 1
    nl = readability.derive_netlist(plan, book)
    connected = {pin for net in c.nets for pin in net.members}
    assert len(connected) == 44 and connected == set(nl.wired_pins)
    for net in c.nets:
        assert all(set(nl.group_of(pin)) == set(net.members) for pin in net.members)
        if net.id in ('SEC_GND', 'SEC_12V'):
            assert any(set(net.members) <= set(group) for group in nl.conductor_pins.values())
    assert not any({'U5.4', 'C10.1'} <= set(g) for g in nl.conductor_pins.values())
    assert set(nl.pin_points) - connected == {'T1.2', 'T1.5'}
    for pin in ('T1.2', 'T1.5'):
        assert set(nl.group_of(pin)) == {pin} and not nl.names_of(pin)
    row = [nl.pin_points[k] for k in ('T1.4', 'D3.2', 'D3.1', 'C11.1', 'C13.1')]
    assert all(x < xx and y == yy for (x,y), (xx,yy) in zip(row, row[1:]))


@pytest.mark.parametrize('guard', ['budget', 'attachment', 'direction', 'path'])
def test_ineligible_page_does_not_attempt_another_placement(monkeypatch, guard):
    c, p, book = case()
    if guard == 'attachment':
        p.main_paths[-1] = replace(p.main_paths[-1], attachments=[PathAttachment('U4', '1', 'top')])
    elif guard == 'direction':
        p.side_preferences['output'] = 'left'
    elif guard == 'path':
        p.main_paths = p.main_paths[:-1]
    count = 0
    page = islandlayout.island_page

    def watch(*args, **kwargs):
        nonlocal count
        count += 1
        return page(*args, **kwargs)

    monkeypatch.setattr(islandlayout, 'island_page', watch)
    budget = dc.CompileBudget(page_box=BOX, grid=5, max_candidates=1 if guard == 'budget' else 8)
    result = dc.compile(c, p, book, budget)
    assert count == 1
    if guard == 'attachment':
        assert result.ok
    else:
        assert not result.ok
        assert len(result.rejected) == 1


def three_island_case(primary_on):
    c, p, book = case()
    islands = p.effective_islands()
    core = next(i for i in islands if i.id == 'power_stage')
    comp = next(i for i in islands if i.id == 'compensation')
    merged = replace(core, parts=[*core.parts, *comp.parts])
    islands = [merged if i.id == core.id else i for i in islands if i.id != comp.id]
    paths = [q for q in p.main_paths if primary_on or q.id != 'primary_on']
    return c, replace(p, islands=islands, main_paths=paths), book


@pytest.mark.parametrize('primary_on', [False, True])
def test_three_island_feedback_retry_aligns_unique_return(primary_on):
    c, p, book = three_island_case(primary_on)
    before, raw = p.sha256(), p.to_jsonable()
    result = dc.compile(c, p, book, dc.CompileBudget(page_box=BOX, grid=5))
    assert len(result.candidates) == 1, result.failures
    assert len(result.rejected) == 1
    plan = result.best()
    assert any('flyback feedback' in n for n in plan.evidence.notes)
    assert p.sha256() == before and p.to_jsonable() == raw
    assert plan.source.presentation_sha256 == before
    gate = readability.check(plan, c, p, book, page_box=BOX,
                             keepouts=title_block_keepouts(BOX))
    assert not gate.hard_violations
    assert not readability.soft_floor_violations(plan, gate.soft_metrics, book)
    assert gate.soft_metrics['crossings'] == 1
    nl = readability.derive_netlist(plan, book)
    connected = {pin for net in c.nets for pin in net.members}
    assert len(connected) == 44 and connected == set(nl.wired_pins)
    for net in c.nets:
        assert all(set(nl.group_of(pin)) == set(net.members) for pin in net.members)
    assert any(set(g) == {'C10.1', 'U5.4'} for g in nl.conductor_pins.values())
    assert set(nl.group_of('R10.1')) == {'R10.1'}
    assert set(nl.pin_points) - connected == {'T1.2', 'T1.5'}
    for pin in ('T1.2', 'T1.5'):
        assert set(nl.group_of(pin)) == {pin} and not nl.names_of(pin)


def _feedback_hint_inputs():
    c, p, book = three_island_case(True)
    binding = grammar.bind(c, p, book)
    core = next(i for i in p.effective_islands() if i.id == 'power_stage')
    return c, p, book, binding, set(core.parts) - {'T1', 'R5', 'Q1', 'D3', 'C11', 'C13'}


def test_feedback_return_hint_requires_unique_return_even_if_other_part_is_bound():
    c, p, book, binding, row = _feedback_hint_inputs()
    assert islandlayout._feedback_return_hint(c, p, book, binding, row | {'R5'}) is None


def test_feedback_return_hint_checks_singleton_in_whole_circuit():
    c, p, book, binding, row = _feedback_hint_inputs()
    # Move the far end of the sense capacitor onto this signal outside the feedback row.
    changed = replace(c, nets=[
        replace(n, members=[*n.members, 'C6.1']) if n.id == 'VFB_NF'
        else replace(n, members=[k for k in n.members if k != 'C6.1']) for n in c.nets
    ])
    assert islandlayout._feedback_return_hint(changed, p, book, binding, row) is None


def test_feedback_return_hint_yields_to_explicit_paths():
    c, p, book, binding, row = _feedback_hint_inputs()
    hint = islandlayout._feedback_return_hint
    assert hint(c, p, book, binding, row) is not None
    for step in ('part:U5', 'part:C10', 'part:R10', 'net:COMP', 'net:VFB_NF'):
        changed = replace(
            p,
            main_paths=[*p.main_paths, PresentationPath(id='explicit', chain=[step])],
        )
        assert hint(c, changed, book, binding, row) is None, step


def test_feedback_return_hint_refuses_ambiguity_or_unrelated_ground():
    c, p, book, binding, row = _feedback_hint_inputs()
    hint = islandlayout._feedback_return_hint
    for role in ('opto', 'compensation'):
        extra = next(b for b in binding.bindings if b.role == role)
        doubled = replace(binding, bindings=(*binding.bindings, extra))
        assert hint(c, p, book, doubled, row) is None, role
    assert hint(c, p, book, binding, row | {'C6'}) is None
    assert hint(c, p, book, binding, (row - {'R10'}) | {'C6'}) is None
    assert hint(c, p, book, binding, row - {'C10'}) is None
    same_ground = replace(binding, bindings=tuple(
        replace(b, part_id=binding.net_of('pgnd')) if b.role == 'sec-gnd' else b
        for b in binding.bindings
    ))
    assert hint(c, p, book, same_ground, row) is None
    broken = replace(c, nets=[
        replace(n, members=[m for m in n.members if m != 'C10.2'])
        if n.id == 'PGND' else n for n in c.nets
    ])
    assert hint(broken, p, book, binding, row) is None
    doubled = replace(c, nets=[
        replace(n, members=['U5.2', 'C10.1']) if n.id == 'LED_A' else n
        for n in c.nets
    ])
    assert hint(doubled, p, book, binding, row) is None


@pytest.mark.parametrize('guard', ['lock', 'attachment', 'direction'])
def test_feedback_return_hint_keeps_document_guards(guard):
    c, p, book = three_island_case(True)
    binding = grammar.bind(c, p, book)
    if guard == 'lock':
        p = replace(p, user_locks=[UserLock('C10')])
    elif guard == 'attachment':
        first = replace(p.main_paths[0], attachments=[PathAttachment('U4', '1', 'top')])
        p = replace(p, main_paths=[first, *p.main_paths[1:]])
    else:
        p = replace(p, side_preferences={**p.side_preferences, 'output': 'left'})
    assert islandlayout.flyback_feedback_block(
        c, p, book, binding, islandlayout.IslandBudget(),
    ) is None


def _plan_wire_lead_crossings(plan, circuit, book):
    """Strict interior crossings between a wire and a foreign net's pin lead."""
    placed = readability._placed_parts(plan, book)
    owner = {pin: net.id for net in circuit.nets for pin in net.members}
    found = []
    for name, (tip, inner) in readability._pin_lines(placed, book):
        pin = name[len('parts['):].replace('].', '.', 1)
        for segment in plan.segments:
            if segment.net == owner.get(pin):
                continue
            for start, end in zip(segment.points, segment.points[1:]):
                if islandlayout._true_crossing(start, end, tip, inner):
                    found.append((segment.net, pin, (start, end)))
    return found


def _bare_lead_field(*leads):
    return islandlayout._Field(
        extents=(), bodies=(), pins=(), leads=tuple(leads), rows=(),
    )


def test_route_breaks_exact_cost_tie_to_avoid_foreign_pin_lead():
    # The two L-shapes have identical original keys, including length 20.
    # X.1's lead crosses only the first; only the equal-key tie-break may move.
    lead = ((5., -5.), (5., 5.))
    routed = islandlayout._route(
        (0., 0.), (10., 10.), _bare_lead_field(('X.1', lead)), (),
        own=('A.1', 'B.1'), same_net=('A.1', 'B.1'), net_id='N',
    )
    assert routed is not None
    path, tier, complaints = routed
    assert tier == 1 and not complaints
    assert path == [(0., 0.), (0., 10.), (10., 10.)]
    assert not any(
        islandlayout._true_crossing(start, end, *lead)
        for start, end in zip(path, path[1:])
    )


def test_route_lead_tie_ignores_same_net_pin_outside_segment_endpoints():
    # X.1 is on this net but is not either endpoint of this segment. It must
    # stay excluded from the new crossing count, so the first L still wins.
    lead = ((5., -5.), (5., 5.))
    routed = islandlayout._route(
        (0., 0.), (10., 10.), _bare_lead_field(('X.1', lead)), (),
        own=('A.1', 'B.1'), same_net=('A.1', 'B.1', 'X.1'), net_id='N',
    )
    assert routed is not None
    assert routed[0] == [(0., 0.), (10., 0.), (10., 10.)]
    assert any(
        islandlayout._true_crossing(start, end, *lead)
        for start, end in zip(routed[0], routed[0][1:])
    )


def test_route_keeps_original_tie_when_both_equal_paths_cross_two_leads():
    leads = (
        ('X.1', ((5., -5.), (5., 5.))),
        ('Y.1', ((5., 5.), (5., 15.))),
    )
    routed = islandlayout._route(
        (0., 0.), (10., 10.), _bare_lead_field(*leads), (),
        own=('A.1', 'B.1'), same_net=('A.1', 'B.1'), net_id='N',
    )
    assert routed is not None
    assert routed[0] == [(0., 0.), (10., 0.), (10., 10.)]


@pytest.mark.parametrize('three', [False, True])
def test_flyback_has_no_new_wire_lead_crossings(three):
    c, p, book = three_island_case(True) if three else case()
    result = dc.compile(c, p, book, dc.CompileBudget(page_box=BOX, grid=5))
    assert len(result.candidates) == 1, result.failures
    plan = result.best()
    hits = _plan_wire_lead_crossings(plan, c, book)
    # The current offers have no equal-key alternative that removes these;
    # a future solver may remove them, but no regression may add another pin.
    assert {pin for _net, pin, _run in hits} <= {'R9.1', 'U5.1', 'U5.2'}
