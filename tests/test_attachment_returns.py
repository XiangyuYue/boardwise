"""Hand-written opposing banks: a flag must not bend a return on its pin."""

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolProfile
from boardwise.engines import drawcompiler as dc, readability as rd


def _symbol(name, body, pins):
    return SymbolProfile.from_dict({
        'symbolRef': name, 'title': name, 'body': body,
        'pins': [dict(number=str(index), name=f'P{index}', tip=[x, 0], direction=side,
                      **({'length': 10} if x else {}))
                 for index, (x, side) in enumerate(pins, 1)],
        'source': 'hand-written horizontal bank / upright ground flag',
    })


def _bank(left, grouping):
    side = 'left' if left else 'right'
    book = {
        'PAD': _symbol('PAD', [-25, -10, 25, 10], [(-35 if left else 35, side)]),
        'Z': _symbol('Z', [-15, -5, 15, 5], [(-25, 'left'), (25, 'right')]),
        'PWR-GND': _symbol('PWR-GND', [-8, -15, 8, 0], [(0, 'up')]),
    }
    branch = ['R8', 'R9', 'R10']
    near, far = ('2', '1') if left else ('1', '2')
    returns = [p + '.' + far for p in branch]
    circuit = CircuitSpec.from_dict({
        'parts': [dict(id='J3', symbolRef='PAD', value='IO')]
                 + [dict(id=p, symbolRef='Z', value='2k') for p in branch],
        'nets': [{'id': 'DATA', 'class': 'signal',
                  'members': ['J3.1'] + [p + '.' + near for p in branch]},
                 {'id': 'GND', 'class': 'gnd', 'members': returns}],
    })
    presentation = dict(grammarRef='mixed-island', labelPolicy={'highFanout': 'wire'},
                        modules=[dict(id='ports', core='J3', parts=['J3', *branch])])
    if grouping == 'individual':
        presentation['flagShareGroups'] = [{'net': 'GND', 'groups': [[m] for m in returns]}]
    budget = dc.CompileBudget(page_box=(0, 0, 1170, 825), time_budget_s=5,
                              max_candidates=1, min_candidates=1, spacing_ladder=(1.,),
                              gnd_cluster_radius=100 if grouping == 'radius' else 0)
    return circuit, PresentationSpec.from_dict(presentation), book, budget


@pytest.mark.parametrize('left', [False, True], ids=['right', 'left'])
@pytest.mark.parametrize('grouping', ['shared', 'individual', 'radius'])
def test_outward_returns_keep_the_declared_conductors(left, grouping):
    c, p, book, budget = _bank(left, grouping)
    result = dc.compile(c, p, book, budget)
    assert result.ok and not result.truncated and not result.rejected, result.notes
    plan, = result.candidates
    graph = rd.derive_netlist(plan, book)
    assert not plan.labels and not rd.collinear_wire_overlaps(plan)
    assert set(graph.pin_points) == graph.wired_pins == {m for n in c.nets for m in n.members}
    for net in c.nets:
        for m in net.members:
            assert graph.group_of(m) == tuple(sorted(net.members))
            assert not set(graph.names_of(m)) - {net.id}
    rails = set(c.net('GND').members)
    carriers = {k: set(v) for k, v in graph.conductor_pins.items() if rails.intersection(v)}
    groups = {'shared': [3], 'individual': [1, 1, 1], 'radius': [1, 2]}[grouping]
    assert sorted(map(len, carriers.values())) == groups
    assert set.union(*carriers.values()) == rails
    assert [s.net for s in plan.power_symbols] == ['GND'] * len(groups)
    for conductor in carriers:
        assert set(graph.conductor_names[conductor]) == {'GND'}

    # Reject an incidental contact on a passing trunk even if a stub is also present.
    sign = -1 if left else 1
    issues = []
    for member in sorted(rails):
        tip = graph.pin_points[member]
        far = next(m for m in c.net('DATA').members if m.split('.')[0] == member.split('.')[0])
        assert (tip[0] - graph.pin_points[far][0]) * sign > 0
        legs = []
        for line in plan.segments:
            if line.net != 'GND':
                continue
            for a, b in zip(line.points, line.points[1:]):
                if tip == a or tip == b:
                    other = b if tip == a else a
                    legs.append(((other[0] - tip[0]) * sign, other[1] - tip[1]))
                elif (min(a[0], b[0]) <= tip[0] <= max(a[0], b[0]) and
                      min(a[1], b[1]) <= tip[1] <= max(a[1], b[1])):
                    issues.append((member, 'passing trunk'))
        if len(legs) != 1 or legs[0][0] < budget.grid or legs[0][1] != 0:
            issues.append((member, legs))
    assert not issues, issues
