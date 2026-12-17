"""Independent, hand-computed witnesses for the 068Q1e synthetic PCB set."""

import copy
import json
import math
import sys

import pytest

from tools import review_quality_068_spacing as spacing


@pytest.fixture(scope='module')
def batch(tmp_path_factory):
    out = tmp_path_factory.mktemp('spacing') / 'first'
    data = spacing.run(out)
    assert data == json.loads((out / 'summary.json').read_bytes())
    return out, {r['case']: r for r in data['rows']}


def raw(batch, name):
    out, rows = batch
    return json.loads((out / rows[name]['evidence']).read_bytes())


@pytest.mark.parametrize('case,pair,points,distance,shared,ipc,screen', [
    ('nominal', ['J1.1', 'J3.1'], [[30, 0], [32, 0]], 2, [1], 'WARN', 'fail'),
    ('moved', ['J2.1', 'J4.1'], [[230, 0], [238, 0]], 8, [1], 'silent', 'pass'),
    ('moved_tight', ['J2.1', 'J4.1'], [[230, 0], [233, 0]], 3, [1], 'WARN', 'fail'),
    ('ipc_equal', ['J1.1', 'J3.1'], [[30, 0], [34, 0]], 4, [1], 'silent', 'fail'),
    ('diagonal', ['J1.1', 'J3.1'], [[30, 30], [34, 33]], 5, [1], 'silent', 'pass'),
    ('touch', ['J1.1', 'J3.1'], [[30, 0], [30, 0]], 0, [1], 'WARN', 'fail'),
    ('masked', ['J2.1', 'J4.1'], [[230, 0], [238, 0]], 8, [1], 'silent', 'pass'),
    ('masked_tight', ['J2.1', 'J4.1'], [[230, 0], [233, 0]], 3, [1], 'WARN', 'fail'),
    ('bottom_pair', ['J1.1', 'J3.1'], [[30, 0], [30, 0]], 0, [2], 'WARN', 'fail'),
    ('no_insulation', ['J1.1', 'J3.1'], [[30, 0], [32, 0]], 2, [1], 'WARN', 'pending'),
    ('no_voltage', ['J1.1', 'J3.1'], [[30, 0], [32, 0]], 2, [1], 'INFO', 'fail'),
])
def test_same_layer_identity_edges_and_two_separate_criteria(
        batch, case, pair, points, distance, shared, ipc, screen):
    row = batch[1][case]
    witness = row['same']
    assert witness['pair'] == pair and witness['shared'] == shared
    assert witness['layers'] == [shared, shared] and witness['points'] == points
    assert witness['mil'] == distance == math.dist(*points)
    assert witness['mm'] == pytest.approx(distance * 0.0254)
    assert witness['overlap'] is (distance == 0)
    assert row['ipc'] == ipc and row['screen'] == screen and row['agrees']
    evidence = raw(batch, case)
    if ipc == 'WARN':
        alert, = evidence['findings']
        target = alert['target']
        assert target['net_refs'] == ['HV', 'LV']
        measurement = target['measurement']
        assert measurement['value'] == distance and measurement['unit'] == 'mil'
        assert measurement['shared_layer_ids'] == shared
        assert [measurement['component_' + s] + '.1' for s in 'ab'] == pair
    if screen != 'pending':
        check, = evidence['screen']['checks']
        assert check['distanceMil'] == distance and check['sharedLayerIds'] == shared
        assert evidence['screen_exit'] == (0 if screen == 'pass' else 1)


@pytest.mark.parametrize('name', ['masked', 'masked_tight', 'cross_only'])
def test_projection_never_substitutes_for_same_layer(batch, name):
    row = batch[1][name]
    projection = row['projection']
    assert projection['mil'] == 0 and not projection['overlap']
    assert projection['pair'] == ['J1.1', 'J3.1']
    assert projection['shared'] == [] and projection['layers'] == [[1], [2]]
    if name == 'cross_only':
        evidence = raw(batch, name)
        assert row['same'] is None and row['screen'] == 'unknown' and row['ipc'] == 'silent'
        assert row['gaps'] == ['same_layer'] and evidence['screen_exit'] == 3
        check, = evidence['screen']['checks']
        assert check['distanceMil'] is None and check['elementA'] is None and check['reasons']
    else:
        assert row['same']['pair'] != projection['pair']
        assert row['same']['mil'] > 0


def test_missing_conditions_preserve_geometry_and_do_not_borrow_evidence(batch):
    out, rows = batch
    base, missing, volts = (rows[k] for k in ('nominal', 'no_insulation', 'no_voltage'))
    assert base['same'] == missing['same'] == volts['same']
    assert missing['gaps'] == ['insulationType'] and volts['gaps'] == ['HV.voltage']
    pending = raw(batch, 'no_insulation')
    assert pending['preview']['schema'] == 'boardwise.safetyQuestions/1'
    assert [q['field'] for q in pending['preview']['questions']] == ['insulationType']
    assert 'selectionSha256' not in pending['preview']
    assert pending['screen'] is None and pending['screen_exit'] is None
    assert not (out/'inputs'/'no_insulation.gap.json').exists()
    other = raw(batch, 'no_voltage')
    assert other['preview']['schema'] == 'boardwise.safetyProposal/1'
    assert other['findings'][0]['target']['net_refs'] == ['HV']
    assert other['findings'][0]['target']['measurement'] is None
    for name in rows:
        choice = json.loads((out/'inputs'/f'{name}.selection.json').read_bytes())
        assert 'confirmation' not in choice


def test_count_all_queries_without_equating_silence_and_coverage(batch):
    out, rows = batch
    data = json.loads((out/'summary.json').read_bytes())
    assert len(rows) == 12 and all(r['agrees'] for r in rows.values())
    assert data['metrics'] == {
        'controls': 12, 'matches': 12, 'projected': 12, 'same_layer': 11,
        'screen': {'pass': 3, 'fail': 7, 'unknown': 1, 'pending': 1},
        'ipc': {'WARN': 6, 'INFO': 1, 'silent': 5},
    }
    report = (out/'report.md').read_text(encoding='utf8')
    assert all(r['evidence'] in report for r in rows.values())
    assert all(word in report for word in ['异层', '绝缘类型', '爬电距离', '空气间隙', 'HV 轨电压'])


@pytest.mark.parametrize('name,change', [
    ('nominal', lambda r: r['same']['element_a_detail'].update(pin='2')),
    ('nominal', lambda r: r['same'].update(component_a='J2')),
    ('nominal', lambda r: r['same'].update(distance=3)),
    ('nominal', lambda r: r['pads'][0].update(angle=45)),
    ('nominal', lambda r: r['pads'][0].update(shape='OVAL')),
    ('nominal', lambda r: r['pads'].append(copy.deepcopy(r['pads'][0]))),
    ('nominal', lambda r: r['pads'][0].update(layers=[])),
    ('nominal', lambda r: r['pads'][0].update(net='LV')),
    ('nominal', lambda r: r['pads'][0]['corners'][0].__setitem__(0, 60)),
    ('nominal', lambda r: r['same'].update(shared_layer_ids=[2])),
    ('nominal', lambda r: r['findings'][0]['target']['measurement'].update(component_b='J4')),
    ('nominal', lambda r: r['findings'][0]['target']['measurement']['element_a_detail'].update(pin='9')),
    ('nominal', lambda r: r['findings'].clear()),
    ('nominal', lambda r: r['screen']['checks'][0].update(distanceMm=2)),
    ('nominal', lambda r: r['screen']['checks'][0].update(elementB='pad J4.1 on layer 1')),
    ('nominal', lambda r: r['screen'].update(minimumMm=0.1)),
    ('nominal', lambda r: r.update(screen_exit=0)),
    ('nominal', lambda r: r['preview']['items'][0]['evidence'].update(line=5)),
    ('no_voltage', lambda r: r['findings'][0]['target'].update(net_refs=['LV'])),
    ('no_insulation', lambda r: r['preview']['questions'][0].update(field='altitudeM')),
    ('masked_tight', lambda r: r.update(same=r['projection'])),
    ('cross_only', lambda r: r['projection'].update(overlapping=True)),
    ('cross_only', lambda r: r['screen']['checks'][0].update(distanceMil=0)),
])
def test_conflicts_do_not_earn_credit(batch, name, change):
    evidence = raw(batch, name)
    change(evidence)
    assert not spacing.assess(name, evidence)['agrees']


def test_compare_and_failed_reading_exit_codes(batch, tmp_path, monkeypatch):
    out, _ = batch
    def compare(target, original):
        monkeypatch.setattr(sys, 'argv', ['spacing', '--out', str(target), '--compare', str(original)])
        return spacing.main()

    assert compare(tmp_path/'second', out/'summary.json') == 0
    data = json.loads((out/'summary.json').read_bytes())
    data['rows'][0]['same']['points'][0][1] = 5
    older = tmp_path/'older.json'
    older.write_text(json.dumps(data), encoding='utf8')
    assert compare(tmp_path/'third', older) == 1
    assert 'points' in (tmp_path/'third'/'delta.diff').read_text(encoding='utf8')
    data['rows'][0]['agrees'] = False
    monkeypatch.setattr(spacing, 'run', lambda out: data)
    monkeypatch.setattr(sys, 'argv', ['spacing', '--out', 'unused'])
    assert spacing.main() == 2
