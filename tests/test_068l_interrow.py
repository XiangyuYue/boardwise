"""068L: the default seat is kept, with one inter-row trial beside it."""
from dataclasses import replace

import pytest

from boardwise.engines import drawcompiler as dc, readability
from test_068i_signal_shunt import _case

ORIGINAL = [(385, 635), (410, 635), (410, 625), (415, 625)]
INTERROW = [(380, 635), (380, 640), (405, 640), (405, 625), (415, 625)]


@pytest.fixture(scope='module')
def compilation():
    c, p, book, budget = _case()
    seeds = []
    real = dc._interrow_shunt

    def capture(ctx, built):
        seeds.append((ctx, built))
        return real(ctx, built)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(dc, '_interrow_shunt', capture)
        result = dc.compile(c, p, book, budget)
    return (c, p, book, budget, result), seeds


@pytest.fixture(scope='module')
def page(compilation):
    return compilation[0]


class _Joined:
    """A real netlist whose wired set claims one idle pin is connected."""

    def __init__(self, inner, pin):
        self._inner = inner
        self.wired_pins = set(inner.wired_pins) | {pin}

    def __getattr__(self, name):
        return getattr(self._inner, name)


def _paths(plan, net):
    return [s.points for s in plan.segments if s.net == net]


def _centre(plan, part_id):
    q, = [q for q in plan.parts if q.part_id == part_id]
    return (q.x, q.y)


def _covered(plan, net, fixed, lo, hi, vertical):
    """Whether one axis-aligned span is drawn, split or merged."""
    spans = []
    for s in plan.segments:
        if s.net != net:
            continue
        for a, b in zip(s.points, s.points[1:]):
            on_line = a[0] == b[0] == fixed if vertical else a[1] == b[1] == fixed
            if on_line:
                spans.append(sorted((a[1], b[1]) if vertical else (a[0], b[0])))
    reach = lo
    for a, b in sorted(spans):
        if a > reach:
            break
        reach = max(reach, b)
    return reach >= hi


def _interrow(result):
    return next(pl for pl in result.candidates if _paths(pl, 'STRAP') == [INTERROW])


def test_first_candidate_keeps_the_original_bend(page):
    *_, result = page
    assert result.ok, result.failures
    first = result.candidates[0]
    assert _paths(first, 'STRAP') == [ORIGINAL]
    assert _centre(first, 'R8') == (385, 615)
    assert _centre(first, 'U7') == (510, 580)


def test_interrow_candidate_runs_between_the_rows(page):
    *_, result = page
    new = _interrow(result)
    assert new is not result.candidates[0]
    assert _centre(new, 'R8') == (380, 615)
    assert _covered(new, 'GND', 380, 555, 595, True)
    assert _covered(new, 'GND', 555, 330, 380, False)
    lead = next(p for p in _paths(new, 'GND') if (415, 595) in (p[0], p[-1]))
    if lead[-1] == (415, 595):
        lead = lead[::-1]
    assert lead[1][0] < 415 and lead[1][1] == 595
    assert lead[-1] == (380, 590)
    assert all(a[0] == b[0] or a[1] == b[1] for a, b in zip(lead, lead[1:]))
    assert sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(lead, lead[1:])) == 40
    assert any(j.net == 'GND' and (j.x, j.y) == (380, 590) for j in new.junctions)


def test_interrow_gate_is_measured_on_the_new_candidate(page):
    c, p, book, budget, result = page
    new = _interrow(result)
    gate = readability.check(new, c, p, book, page_box=budget.page_box)
    assert not gate.hard_violations and not gate.grammar_findings
    assert gate.soft_metrics['crossings'] == 0
    assert gate.soft_metrics['bends'] <= 20
    assert gate.soft_metrics['wire_length'] <= 2497.5
    assert new.evidence.checker == 'boardwise-readability/1'
    assert new.evidence.soft_metrics == gate.soft_metrics
    assert not new.evidence.hard_violations


def test_interrow_leaves_the_rest_of_the_sheet(page):
    *_, result = page
    first, new = result.candidates[0], _interrow(result)
    assert ({q.part_id: (q.x, q.y) for q in new.parts if q.part_id != 'R8'}
            == {q.part_id: (q.x, q.y) for q in first.parts if q.part_id != 'R8'})
    assert _paths(new, 'RESET') == _paths(first, 'RESET') == [[(300, 675), (415, 675)]]
    flags = [(s.net, s.x, s.y, s.rotation) for s in new.power_symbols if s.net == 'VCC_3V3']
    assert flags == [(s.net, s.x, s.y, s.rotation) for s in first.power_symbols
                     if s.net == 'VCC_3V3'] and len(flags) == 11
    caps = {'C1', 'C2', 'C3', 'C4', 'C5', 'C6'}
    rows = lambda pl: [(t.part_id, t.kind, t.text, t.x, t.y, t.bbox)
                       for t in pl.texts if t.part_id in caps]
    assert rows(new) == rows(first)


def test_interrow_keeps_every_pin_in_its_net(page):
    c, _, book, _, result = page
    first = readability.derive_netlist(result.candidates[0], book)
    new = readability.derive_netlist(_interrow(result), book)
    assert set(new.pin_points) == set(first.pin_points)
    for pin in new.pin_points:
        assert set(new.group_of(pin)) == set(first.group_of(pin))
    expected = {net.id: set(net.members) for net in c.nets}
    expected['GND'].add('U7.63')
    expected['VCC_3V3'].add('U7.64')
    for members in expected.values():
        assert all(set(new.group_of(pin)) == members for pin in members)


@pytest.mark.parametrize('limit', [1, 6])
def test_no_interrow_trial_without_candidate_budget(page, limit):
    c, p, book, budget, _ = page
    result = dc.compile(c, p, book, replace(budget, max_candidates=limit))
    assert result.ok
    assert [_paths(pl, 'STRAP') for pl in result.candidates] == [[ORIGINAL]]


def test_candidates_are_deduplicated_and_ranked(page):
    *_, result = page
    first, new = result.candidates[0], _interrow(result)
    digests = [pl.geometry_sha256() for pl in result.candidates]
    assert len(digests) == len(set(digests)) == 2
    assert first.geometry_sha256() != new.geometry_sha256()
    assert [q.plan.geometry_sha256() for q in result.ranked] == digests


def test_guard_refuses_a_neighbour_that_turns_wired(compilation, monkeypatch):
    (ctx, built), = compilation[1]
    assert dc._interrow_shunt(ctx, built) is not None
    real = dc.derive_netlist

    def derive(plan, book):
        netlist = real(plan, book)
        return _Joined(netlist, 'U7.11')

    monkeypatch.setattr(dc, 'derive_netlist', derive)
    assert dc._interrow_shunt(ctx, built) is None


def test_guard_refuses_a_second_plan_that_fails_the_gate(page, monkeypatch):
    original = page[-1].candidates[0].to_jsonable()
    assert _interrow(page[-1])
    real = readability.check

    def check(plan, *args, **kwargs):
        result = real(plan, *args, **kwargs)
        if any(q.part_id == 'R8' and q.x == 380 for q in plan.parts):
            return replace(result, hard_violations=('injected',))
        return result

    monkeypatch.setattr(dc.readability, 'check', check)
    c, p, book, budget, _ = page
    result = dc.compile(c, p, book, budget)
    assert result.ok
    assert [pl.to_jsonable() for pl in result.candidates] == [original]
