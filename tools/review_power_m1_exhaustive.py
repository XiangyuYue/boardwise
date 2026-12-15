"""Independent truth table for all optional links across four DC nets."""

from itertools import combinations, product
from pathlib import Path
import sys

from boardwise.core.model import Component, DesignModel, Pin
from boardwise.core.parts import PartLibrary
from boardwise.engines.powerreview import power_review
from review_power_m1_capture import ROOT, freeze, save


EDGES = list(combinations(('RAW', 'OUT', 'MID1', 'MID2'), 2))


def connected(edges):
    # Merge islands without using the production traversal or part classifier.
    islands = {node: {node} for edge in EDGES for node in edge}
    for a, b in edges:
        joined = islands[a] | islands[b]
        for node in joined:
            islands[node] = joined
    return 'RAW' in islands['OUT']


def oracle(states):
    active = [EDGES[i] for i, s in enumerate(states) if s == 1]
    options = [i for i, s in enumerate(states) if s == 2]
    table = {}
    for mask in range(1 << len(options)):
        table[mask] = connected(active + [EDGES[i] for j, i in enumerate(options) if mask & (1 << j)])
    material = {f'states.JP{i}' for j, i in enumerate(options) if any(
        value != table[mask ^ (1 << j)] for mask, value in table.items())}
    verdict = 'bypass' if all(table.values()) else 'unknown' if any(table.values()) else 'series'
    return verdict, material, len(table)


def part(ref, value, nets, names=('1', '2')):
    return Component(ref, ref, value, pins=[Pin(str(i), name, net) for i, (name, net) in
                                           enumerate(zip(names, nets), 1)])


def run(out: Path):
    assert not out.exists()
    version = freeze()
    counts = {'series': 0, 'bypass': 0, 'unknown': 0, 'assignments': 0, 'questions': 0}
    library = PartLibrary()
    for states in product(range(3), repeat=len(EDGES)):
        parts = [part('J1', 'Inlet', ('RAW', 'GND'), ('VIN', 'GND')),
                 part('U1', 'IC', ('OUT', 'GND'), ('VDD', 'GND')),
                 part('F1', 'Fuse', ('RAW', 'OUT'))]
        for i, state in enumerate(states):
            if state:
                ref, value = (f'R{i}', '0R') if state == 1 else (f'JP{i}', 'Strap')
                parts.append(part(ref, value, EDGES[i]))
        expected, questions, assignments = oracle(states)
        result = power_review(DesignModel({p.designator: p for p in parts}), library=library)
        b, = result['boards']
        path, = b['paths']
        assert path['before']['status'] == 'reachable'
        assert path['protections'] == {'F1': expected}, (states, path['protections'], expected)
        assert path['faults']['F1']['after']['status'] == {
            'series': 'absent', 'bypass': 'reachable', 'unknown': 'unknown'}[expected], states
        actual = {q['key'] for q in b['questions']}
        assert actual == questions, (states, actual, questions)
        assert len(actual) == len(b['questions'])
        counts[expected] += 1
        counts['assignments'] += assignments
        counts['questions'] += len(questions)
    assert freeze() == version
    save(out, {'source': version, 'pairs': EDGES, 'cases': 3 ** len(EDGES), 'counts': counts})
    print('729/729 classifications and question sets matched', counts)


if __name__ == '__main__':
    run(ROOT / 'evidence/power_m1' / sys.argv[1])
