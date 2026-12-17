"""Cross-check the two readings independently on the native Q2a controls."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import replace

import pytest

from boardwise.core.geometry import Point
from boardwise.parsers.epru import parse_epro2
from tools import review_quality_068_return as replay


@pytest.fixture(scope='module')
def captured(tmp_path_factory):
    root = tmp_path_factory.mktemp('native')
    first = root / 'first'
    rows = replay.run(first)['rows']
    return first, {r['case']: r for r in rows}


def test_cardinality_does_not_answer_the_pair_question(captured):
    _, rows = captured
    assert len(rows) == 8
    assert {k for k, v in rows.items() if v['copper']['state'] == 'fill_dependent'} == {'pour', 'extra_island'}
    for name, row in rows.items():
        q = row['copper']
        assert (q['start'], q['end'], q['net']) == ('J1.1', 'J2.1', 'GND')
        for view in ['without_fill', 'with_fill']:
            filled = view == 'with_fill'
            shared = name == 'trace' or (filled and name in {'pour', 'extra_island'})
            islands = q[view]['islands']
            ids = [i['element_ids'] for i in islands]
            for pad in ['J1.1', 'J2.1']:
                assert sum(group.count(pad) for group in ids) == 1
            assert any({'J1.1', 'J2.1'} <= set(group) for group in ids) is shared
            assert q[view]['same_island'] is shared
            assert all(not item.startswith('pour-region-') for group in ids for item in group)
            if not filled:
                assert all('POURED' not in item for group in ids for item in group)
    split = rows['split']['copper']['with_fill']['islands']
    extra = rows['extra_island']['copper']['with_fill']['islands']
    assert len(split) == len(extra) == 2
    assert [sorted(i['element_ids']) for i in split] == [
        sorted([pad, '["POURED","pour-region-1"]']) for pad in ['J1.1', 'J2.1']]
    assert extra[-1]['element_ids'] == ['["POURED","pour-region-2"]']
    assert [i['layer_ids'] for i in rows['other_layer']['copper']['with_fill']['islands']] == [[1], [1], [2]]


def test_cli_is_retained_and_only_the_input_root_is_normalized(captured):
    directory, rows = captured
    for name, row in rows.items():
        raw = json.loads((directory / f'{name}.path.json').read_bytes())
        source = directory / 'inputs' / f'pcb_net_path_{name}.epro2'
        assert source.read_bytes() and hashlib.sha256(source.read_bytes()).hexdigest() == row['sha256']
        assert raw['source']['path'] == str(source)
        raw['source']['path'] = source.relative_to(directory).as_posix()
        assert raw == row['path']['report']
        assert (raw['verdict'], row['path']['exit']) == (('CONNECTED', 0) if name == 'trace' else ('NOT_PROVEN', 2))
        assert [step['id'] for step in raw['path']] == (['J1.1', 'track-bridge-1', 'J2.1'] if name == 'trace' else [])
        assert any(i['code'] == 'pour_excluded' for i in raw['ignored']) == (name != 'missing')
        assert raw['errors'] == raw['unknown'] == []


def test_replay_links_and_actual_geometry(captured):
    directory, _ = captured
    other = directory.parent / 'second'
    replay.run(other)
    for file in ('report.html', 'summary.json'):
        assert (directory / file).read_bytes() == (other / file).read_bytes()
    report = (directory / 'report.html').read_text(encoding='utf-8')
    links = re.findall(r'href="([^"]+)"', report)
    assert len(set(links)) == len(links) == 17
    assert all((directory / link).is_file() for link in links)
    assert report.count('<svg ') == 8
    assert report.count('<path class="bottom"') == 1
    assert report.count('<path class="top"') == 7
    assert report.count('<line ') == 1
    assert report.count('NOT_PROVEN') == 7
    with pytest.raises(FileExistsError):
        replay.run(directory)


def test_identical_cli_negatives_cannot_be_promoted_by_the_supplement(captured):
    _, rows = captured
    row = rows['pour']
    path = dict(row['path'], exit=0, report=dict(row['path']['report'], verdict='CONNECTED'))
    with pytest.raises(ValueError, match='net-path'):
        replay._check('pour', path, row['copper'])
    with pytest.raises(ValueError, match='island evidence'):
        replay._check('pour', row['path'], rows['region_only']['copper'])


@pytest.mark.parametrize('fault', ['line', 'bad_outline', 'bad_hole', 'no_rings', 'no_layer', 'unknown_layer'])
def test_unusable_result_never_supplies_a_bridge(captured, fault):
    directory, _ = captured
    board = parse_epro2(directory / 'inputs/pcb_net_path_pour.epro2')
    piece = next(s for s in board.pours if s.kind == 'poured')
    line = [Point(0, 0), Point(150, 0), Point(300, 0)]
    changes = {
        'line': dict(points=line, rings=[line]),
        'bad_outline': dict(rings=[[], *piece.rings]),
        'bad_hole': dict(rings=[*piece.rings, line]),
        'no_rings': dict(rings=[]),
        'no_layer': dict(layer_id=None),
        'unknown_layer': dict(layer_id=99),
    }
    # Leave the original net index in place to detect stale geometry leaking into a view.
    broken = replace(board, pours=[replace(piece, **changes[fault])])
    q = replay.query_return(broken, 'GND', 'J1.1', 'J2.1')
    assert (q['state'], q['results']) == ('not_proven', 0)
    assert q['with_fill']['islands'] == q['without_fill']['islands']


@pytest.mark.parametrize('other_net', ['GND', 'VCC', None])
def test_pad_reference_must_be_unique_across_the_board(captured, other_net):
    directory, _ = captured
    board = parse_epro2(directory / 'inputs/pcb_net_path_pour.epro2')
    ambiguous = replace(board, pads=[*board.pads, replace(board.pads[0], net=other_net)])
    q = replay.query_return(ambiguous, 'GND', 'J1.1', 'J2.1')
    assert (q['state'], q['reason']) == ('not_proven', 'endpoint_ambiguous')
    assert q['with_fill'] is q['without_fill'] is None
