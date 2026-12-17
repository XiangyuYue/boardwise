"""Independent expectations for the synthetic 068Q1d copper controls."""

import copy
import json
import sys
from pathlib import Path

import pytest

from tools import review_quality_068_power as power


@pytest.fixture(scope='module')
def batch(tmp_path_factory):
    out = tmp_path_factory.mktemp('power') / 'first'
    data = power.run(out)
    assert data == json.loads((out / 'summary.json').read_bytes())
    return out, data


def read_case(batch, name='nominal'):
    out, data = batch
    row = next(r for r in data['rows'] if r['case'] == name)
    return row, json.loads((out / row['evidence']).read_bytes())


def test_inventory_and_roles(batch):
    out, data = batch
    assert len(data['rows']) == 9 and all(r['agrees'] for r in data['rows'])
    assert data['metrics'] == dict(queries=27, connected=25, not_proven=2, located=7,
                                   estimates=5, withheld=4, matches=9, controls=9)
    assert len(json.loads((out / 'inputs.json').read_bytes())) == 18
    for row in data['rows']:
        _, raw = read_case(batch, row['case'])
        for role, pair in [('supply', ('J1', 'J2')), ('sense', ('J1', 'TP1')),
                           ('return', ('J3', 'J4'))]:
            result = raw['paths'][role]
            assert [result['query'][key]['ref'] for key in ('from', 'to')] == list(pair)
            assert Path(result['source']['path']).name == row['case'] + '.epro2'
            assert result['coverage']['board']['tracks'] == 5
            assert result['coverage']['net'] == ('GND' if role == 'return' else 'VBUS')
            assert not result['errors'] and not result['unknown']
            missing = (row['case'], role) in [('gap', 'supply'), ('return_gap', 'return')]
            assert result['verdict'] == ('NOT_PROVEN' if missing else 'CONNECTED')
            assert raw['exits'][role] == (2 if missing else 0)
        assert row['evidence'] in (out / 'report.md').read_text(encoding='utf8')


def test_thin_tap_does_not_enter_the_loop(batch):
    base, _ = read_case(batch)
    thin, _ = read_case(batch, 'thin_tap')
    assert base['loop'] == thin['loop']
    assert base['loop']['narrowest'] == ['feed-in', 'feed-neck', 'feed-out']
    assert base['loop']['width_mil'] == 80
    assert [s['id'] for s in thin['loop']['segments']] == ['feed-in', 'feed-neck', 'feed-out', 'return']
    assert [s['length_mil'] for s in thin['loop']['segments']] == [400, 400, 400, 1200]
    assert base['tap'] == {'id': 'sense-tap', 'width_mil': 8}
    assert thin['tap'] == {'id': 'sense-tap', 'width_mil': 4}
    assert base['dc'] == thin['dc']
    assert base['dc']['resistance_mohm'] == pytest.approx(13.2994285714)
    assert base['dc']['drop_mv'] == pytest.approx(39.8982857143)
    assert base['dc']['loss_mw'] == pytest.approx(119.694857143)


@pytest.mark.parametrize('name,ident,start,end,loss', [
    ('main_neck', 'feed-neck', [400, 0], [800, 0], 186.192),
    ('moved_neck', 'feed-out', [800, 0], [1200, 0], 186.192),
    ('return_neck', 'return', [1200, -500], [0, -500], 332.485714286),
])
def test_location_follows_the_neck(batch, name, ident, start, end, loss):
    row, _ = read_case(batch, name)
    loop = row['loop']
    assert loop['narrowest'] == [ident] and loop['width_mil'] == 20
    segment, = [s for s in loop['segments'] if s['id'] == ident]
    assert (segment['start'], segment['end'], segment['layers']) == (start, end, [1])
    assert segment['net'] == ('GND' if ident == 'return' else 'VBUS')
    assert row['dc']['loss_mw'] == pytest.approx(loss)


def test_ampacity_preserves_the_actual_rule_evidence(batch):
    for name, expected in [('thin_tap', [('VBUS', 'INFO', 4)]),
                           ('main_neck', [('VBUS', 'INFO', 8), ('VBUS', 'INFO', 20)]),
                           ('return_neck', [('GND', 'ERROR', 20), ('VBUS', 'INFO', 8)]),
                           ('no_current', []), ('no_thickness', [('VBUS', 'INFO', 8)])]:
        row, raw = read_case(batch, name)
        assert [(f['target']['net_refs'][0], f['severity'], f['target']['measurement']['value'])
                for f in raw['findings']] == expected
        for finding in raw['findings']:
            assert finding['rule_id'] == 'pcb-track-ampacity'
            assert finding['target']['measurement']['layer_ids'] == [1]
            assert finding['evidence']
        assert len(row['ampacity']) == len(expected)
    _, raw = read_case(batch, 'main_neck')
    assert 'feed-neck' in str(raw['findings'][1]['evidence'])
    raw['findings'][1]['target']['measurement']['layer_ids'] = [2]
    assert not power.assess('main_neck', raw)['agrees']


@pytest.mark.parametrize('name,missing', [('no_current', 'current_a'), ('no_thickness', 'copper_um')])
def test_no_implicit_current_or_thickness(batch, name, missing):
    row, raw = read_case(batch, name)
    assert missing not in raw['conditions'] and row['gaps'] == [missing]
    assert row['loop'] == read_case(batch)[0]['loop']
    assert row['dc']['drop_mv'] is None and row['dc']['loss_mw'] is None
    if name == 'no_current':
        assert row['dc']['resistance_mohm'] == pytest.approx(13.2994285714)
    else:
        assert row['dc']['resistance_mohm'] is None


@pytest.mark.parametrize('name,role', [('gap', 'supply'), ('return_gap', 'return')])
def test_one_unproven_leg_blocks_loop_claims(batch, name, role):
    row, raw = read_case(batch, name)
    assert raw['paths'][role]['path'] == []
    assert row['loop'] is None and row['gaps'] == [role]
    assert all(n is None for n in row['dc'].values())
    assert raw['paths']['sense']['verdict'] == 'CONNECTED'
    assert row['tap'] == {'id': 'sense-tap', 'width_mil': 8}
    raw['paths'][role]['query']['to']['ref'] = 'J9'
    assert not power.assess(name, raw)['agrees']


@pytest.mark.parametrize('invalid', [0, -1, True, '3', float('nan'), float('inf')])
def test_invalid_units_never_produce_loss(batch, invalid):
    for field in ('current_a', 'copper_um'):
        _, raw = read_case(batch)
        raw['conditions'][field] = invalid
        row = power.assess('nominal', raw)
        assert row['dc']['loss_mw'] is None and field in row['gaps'] and not row['agrees']


def test_scaling_uses_declared_quantities_and_observed_widths(batch):
    row, raw = read_case(batch)
    for field, factor in [('current_a', 4), ('copper_um', 0.5)]:
        changed = copy.deepcopy(raw)
        changed['conditions'][field] *= 2
        observed = power.assess('nominal', changed)
        assert observed['dc']['loss_mw'] == pytest.approx(row['dc']['loss_mw'] * factor)
        assert not observed['agrees']
    raw['paths']['supply']['path'][2]['width'] = 40
    changed = power.assess('nominal', raw)
    assert changed['loop']['narrowest'] == ['feed-neck']
    assert changed['dc']['loss_mw'] == pytest.approx(141.860571429)
    assert not changed['agrees']


@pytest.mark.parametrize('change', [
    lambda r: r['conditions'].update(sense_current_a=0.1),
    lambda r: r['conditions'].pop('sense'),
    lambda r: r['paths']['return']['coverage']['board'].update(pours=1),
    lambda r: r['paths']['sense']['unknown'].append({'code': 'duplicate_id'}),
    lambda r: r['paths']['supply']['path'][1].update(width=0),
    lambda r: r['paths']['supply']['path'][2].update(end=[799, 0]),
    lambda r: r['paths']['supply']['path'][2].update(id='feed-in'),
    lambda r: r['paths']['supply']['path'][2].update(layers=[2]),
    lambda r: r['paths']['sense']['path'][1].update(width=40),
    lambda r: r['paths']['return']['path'][1].update(net='VBUS'),
    lambda r: r['paths']['return']['path'][0].update(id='J4.1'),
    lambda r: r['paths']['return']['path'].insert(1, {'kind': 'via'}),
    lambda r: r['paths']['supply']['coverage']['board'].update(tracks=6),
    lambda r: r['pads']['J1.1'].update(x=10),
    lambda r: r['exits'].update(supply=2),
])
def test_no_estimate_from_unsupported_or_inconsistent_evidence(batch, change):
    _, raw = read_case(batch)
    change(raw)
    row = power.assess('nominal', raw)
    assert row['gaps'] and not row['agrees'] and row['loop'] is None
    assert all(value is None for value in row['dc'].values())


def test_repeat_and_drift(batch, tmp_path, monkeypatch):
    out, data = batch
    def compare(target, reference):
        monkeypatch.setattr(sys, 'argv', ['power', '--out', str(target), '--compare', str(reference)])
        return power.main()

    assert compare(tmp_path / 'second', out / 'summary.json') == 0
    altered = copy.deepcopy(data)
    altered['rows'][0]['loop']['width_mil'] = 7
    sample = tmp_path / 'older.json'
    sample.write_text(json.dumps(altered), encoding='utf8')
    assert compare(tmp_path / 'third', sample) == 1
    assert 'width_mil' in (tmp_path / 'third' / 'delta.diff').read_text(encoding='utf8')
    altered['rows'][0]['agrees'] = False
    monkeypatch.setattr(power, 'run', lambda out: altered)
    monkeypatch.setattr(sys, 'argv', ['power', '--out', 'ignored'])
    assert power.main() == 2
