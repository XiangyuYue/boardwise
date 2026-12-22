"""A free reference/value pair must not steal the only straight signal run."""

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolProfile
from boardwise.engines import drawcompiler as dc, readability as rd


def _pair(left, swap):
    def symbol(name, body, pins):
        return SymbolProfile.from_dict({
            'symbolRef': name, 'title': name, 'body': body,
            'pins': [dict(number=n, name='P' + n, tip=[x, y], direction=side,
                          **({'length': 10} if x else {})) for n, x, y, side in pins],
            'source': 'hand-built pair of IO pins and two shunts',
        })

    x, side = (-35, 'left') if left else (35, 'right')
    top, bottom = ('2', '1') if swap else ('1', '2')
    near, far = ('2', '1') if left else ('1', '2')
    book = {
        'IO': symbol('IO', [-25, -10, 25, 10], [(bottom, x, -5, side), (top, x, 5, side)]),
        'Z': symbol('Z', [-15, -4, 15, 4], [('1', -25, 0, 'left'), ('2', 25, 0, 'right')]),
        'PWR-GND': symbol('PWR-GND', [-8, -15, 8, 0], [('1', 0, 0, 'up')]),
    }
    c = CircuitSpec.from_dict({
        'parts': [dict(id='U4', symbolRef='IO', value='Y'),
                  dict(id='R6', symbolRef='Z', value='1k'), dict(id='R8', symbolRef='Z', value='2k')],
        'nets': [{'id': 'LO', 'class': 'signal', 'members': ['U4.' + bottom, 'R8.' + near]},
                 {'id': 'HI', 'class': 'signal', 'members': ['R6.' + near, 'U4.' + top]},
                 {'id': 'GND', 'class': 'gnd', 'members': ['R6.' + far, 'R8.' + far]}],
    })
    p = PresentationSpec.from_dict({
        'grammarRef': 'mixed-island', 'labelPolicy': {'highFanout': 'wire'},
        'modules': [{'id': 'ports', 'core': 'U4', 'parts': ['U4', 'R8', 'R6']}],
    })
    budget = dc.CompileBudget(page_box=(0, 0, 1170, 825), time_budget_s=5,
                              max_candidates=1, min_candidates=1, spacing_ladder=(1.,))
    return c, p, book, budget


@pytest.mark.parametrize('left', [False, True], ids=['right', 'left'])
@pytest.mark.parametrize('swap', [False, True], ids=['usual', 'reversed'])
def test_free_rows_leave_the_facing_pair_straight(left, swap):
    c, p, book, budget = _pair(left, swap)
    result = dc.compile(c, p, book, budget)
    assert result.ok and not result.rejected and not result.truncated, result.notes
    plan, = result.candidates
    graph = rd.derive_netlist(plan, book)
    assert not plan.labels and not rd.collinear_wire_overlaps(plan)
    assert set(graph.pin_points) == graph.wired_pins == {m for net in c.nets for m in net.members}
    for net in c.nets:
        for m in net.members:
            assert graph.group_of(m) == tuple(sorted(net.members))
            assert not set(graph.names_of(m)) - {net.id}
    assert [s.net for s in plan.power_symbols] == ['GND']
    rows = sorted((t.part_id, t.kind, t.text) for t in plan.texts if t.kind in ('reference', 'value'))
    assert rows == sorted((part, kind, text) for part, value in [('U4', 'Y'), ('R6', '1k'), ('R8', '2k')]
                          for kind, text in [('reference', part), ('value', value)])
    # Only the upper pair is aligned. The lower resistor needs the bank pitch.
    other, host = (graph.pin_points[m] for m in c.net('HI').members)
    low, offset = (graph.pin_points[m] for m in c.net('LO').members)
    assert host[1] == other[1] and low[1] != offset[1]
    assert (other[0] - host[0]) * (-1 if left else 1) > 0
    a, b = sorted((host, other))
    blocked = [(t.text, t.bbox) for t in plan.texts
               if t.bbox[0] < b[0] and t.bbox[2] > a[0] and t.bbox[1] <= a[1] <= t.bbox[3]]
    runs = [s.points for s in plan.segments if s.net == 'HI']
    assert not blocked, (a, b, blocked, runs)
    line, = runs
    assert len(line) == 2 and set(line) == {a, b}, runs
