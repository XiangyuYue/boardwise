"""Q3 acceptance with fresh development data only. No local archives required."""
from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from urllib.parse import unquote
from html.parser import HTMLParser

import pytest

from tools import review_quality_068_q3 as q3
from tools import review_quality_068_q3_score as score
from tools.review_quality_068_q3_diff import compare
from tools.review_quality_068_q3_view import render


@pytest.fixture(scope='module')
def session(tmp_path_factory):
    parent = tmp_path_factory.mktemp('q3 dev')
    path = parent / 'run one'
    data, delta = q3.run(path)
    assert delta is None and data == q3.load_run(path)
    return path, data


def _by_case(rows, case, rule):
    row, = (r for r in rows if r['case'] == case and r['rule'] == rule)
    return row


def _metrics(data, key, rule=None):
    return score.metrics([r for r in data['rows'] if r['batch'] == key and (not rule or r['rule'] == rule)])


def _counts(data):
    return tuple((data[k]['n'], data[k]['d']) for k in ('execution', 'missed', 'falseAlarms'))


def test_frozen_targets_and_independent_denominators(session):
    path, data = session
    rows = data['rows']
    assert len(rows) == 380 and len(data['groups']) == 28
    assert len({(r['batch'], r['case']) for r in rows if r['eligible']}) == 51
    assert _counts(_metrics(data, 'b')) == ((10, 10), (1, 2), (0, 2))
    assert _counts(_metrics(data, 'c')) == ((18, 18), (0, 3), (0, 10))
    assert _counts(_metrics(data, 'd')) == ((45, 45), (0, 0), (0, 0))
    assert _counts(_metrics(data, 'e', 'review --safety-gap')) == ((11, 12), (0, 7), (0, 3))
    assert _counts(_metrics(data, 'e', 'pcb-voltage-spacing')) == ((12, 12), (0, 6), (0, 4))
    assert _counts(_metrics(data, 'f')) == ((256, 256), (0, 0), (0, 0))
    assert _metrics(data, 'b')['unlabelled'] == 2 and _metrics(data, 'b')['excluded'] == 3
    assert _metrics(data, 'd')['missed']['rate'] is None
    assert sum(g['gaps'] for g in data['groups']) == 64
    assert sum(g['notExecuted'] for g in data['groups']) == 1
    assert all((path / f).is_file() for r in rows for f in r['evidence'])
    assert all(r['kind'] in ('control', 'query') for r in rows if r['origin'] == 'evaluation')
    assert [r['case'] for r in rows if r['status'] == 'missed'] == ['led_mismatch']
    assert _by_case(rows, 'no_insulation', 'review --safety-gap')['executed'] is False
    assert _by_case(rows, 'ipc_equal', 'pcb-voltage-spacing')['status'] == 'no_false_alarm'
    assert _by_case(rows, 'ipc_equal', 'review --safety-gap')['status'] == 'detected'
    assert _by_case(rows, 'cross_only', 'pcb-voltage-spacing')['status'] == 'pending'
    assert all(x['tokens'] is None and x['manualChecks'] is None for x in data['cost'].values())


def _sources(path):
    return {key: q3._read(path / key / 'summary.json') for key in 'bcdef'}


def test_skip_cannot_erase_a_defect_or_count_an_exception_as_pass(session):
    path, old = session
    raw = _sources(path)
    for target in raw['b']['rows'][:2]:
        target.update(result='NOT_RUN', match='undecided')
    rows = score.observations(raw, path)
    result = _metrics({'rows': rows}, 'b')
    assert _counts(result) == ((8, 10), (2, 2), (0, 1))
    assert result['unscored'] == 1
    diff = compare(old, dict(old, rows=rows))
    assert diff['counts']['regression'] == 2
    assert all('not_executed' in ch['added'] for ch in diff['changes'])


def test_real_rule_removed_in_memory_is_a_regression(monkeypatch, tmp_path, session):
    from boardwise.engines import review
    path, _ = session
    rules = [r for r in review.BUILTIN_RULES if r.id != 'xtal-load-caps']
    monkeypatch.setattr(review, 'BUILTIN_RULES', rules)
    out = tmp_path / 'removed'
    assert q3.main(['--out', str(out), '--compare', str(path)]) == 1
    diff = q3._read(out / 'diff.json')
    assert diff['counts']['regression'] == 2
    assert {c['id'].split('/')[1] for c in diff['changes'] if c['decision'] == 'regression'} == {
        'osc_grounded', 'osc_open'}
    assert _counts(_metrics(q3.load_run(out), 'b')) == ((8, 10), (2, 2), (0, 1))


def test_equal_totals_still_expose_regression_and_false_alarm(session):
    path, old = session
    raw = _sources(path)
    source = {r['case']: r for r in raw['b']['rows'][:5]}
    source['osc_grounded'].update(result='ALERT', match='false_alarm', alerted_severity=['WARN'])
    source['osc_open'].update(result='OK', match='missed')
    source['led_mismatch'].update(result='ALERT', match='detected', target_verified=True)
    current = dict(old, rows=score.observations(raw, path))
    assert _counts(_metrics(current, 'b')) == ((10, 10), (1, 2), (1, 2))
    diff = compare(old, current)
    assert diff['counts'] == dict(regression=2, improvement=1, review=0)
    assert {x['id'].split('/')[1] for x in diff['changes'] if x['decision'] == 'regression'} == {
        'osc_grounded', 'osc_open'}
    view = render(current, diff, '../run one')
    assert '../run%20one/b/osc_open.report.json' in view and '退化 2 项' in view


def test_unscored_conflict_and_zero_denominator():
    assert score.classify('defect', 'ALERT', 'evidence_conflict', True, False) == 'missed'
    assert score.classify('exception', 'UNKNOWN', 'no_false_alarm', True, True) == 'unscored'
    assert score.classify('exception', 'ALERT', 'false_alarm', True, False) == 'false_alarm'
    assert score.classify('exception', 'OK', 'false_alarm', True, False) == 'unscored'
    assert score.classify('exception', 'ALERT', 'no_false_alarm', True, False) == 'unscored'
    assert score.classify('defect', 'OK', 'detected', True, False) == 'missed'
    assert score.metrics([])['falseAlarms'] == {'n': 0, 'd': 0, 'rate': None}


def test_unverified_false_alarm_and_moved_geometry_are_not_silent(session):
    path, old = session
    raw = _sources(path)
    row = next(r for r in raw['e']['rows'] if r['case'] == 'diagonal')
    row['same']['pair'][0] = 'J9.1'
    row['ipc'] = 'WARN'  # no matching finding in the raw record
    current = dict(old, rows=score.observations(raw, path))
    assert _metrics(current, 'e', 'pcb-voltage-spacing')['unscored'] == 1
    diff = compare(old, current)
    assert any(x['decision'] == 'regression' and 'evidence_conflict' in x['added'] for x in diff['changes'])
    assert any('object' in x['fields'] and x['decision'] == 'review' for x in diff['changes'])


def test_unlabelled_or_query_does_not_inflate_fp_population(session):
    path, old = session
    raw = _sources(path)
    raw['b']['rows'][4].update(result='OK', unknown=[])
    rows = score.observations(raw, path)
    assert _metrics({'rows': rows}, 'b')['falseAlarms']['d'] == 2
    change, = compare(old, dict(old, rows=rows))['changes']
    assert change['decision'] == 'regression' and 'unexpected_conclusion' in change['added']


@pytest.mark.parametrize('field', ['scope', 'labels', 'harness', 'conditions', 'inputs', 'split'])
def test_refuse_non_comparable_runs(session, field):
    _, data = session
    with pytest.raises(ValueError, match=field):
        compare(data, {**data, field: 'changed'})


def test_missing_duplicate_or_relabelled_row_rejected(session):
    path, old = session
    for rows in [old['rows'][1:], old['rows'] + old['rows'][:1],
                 [dict(old['rows'][0], risk='P3'), *old['rows'][1:]]]:
        with pytest.raises(ValueError):
            compare(old, dict(old, rows=rows))
    raw = _sources(path)
    raw['c']['rows'][0]['expected'] = 'query'
    with pytest.raises(ValueError, match='Annotation drift'):
        score.observations(raw, path)
    raw = _sources(path)
    raw['c']['rows'].pop()
    with pytest.raises(ValueError, match='scope'):
        score.observations(raw, path)


def test_ignore_runtime_text_and_cost_but_keep_deltas(session):
    _, data = session
    changed = deepcopy(data)
    changed['cost']['b'].update(seconds=0.0, tokens=0, manualChecks=5)
    changed['versions']['b']['tool'] = 'new'
    changed['rows'][0]['reason'] = '<script>throw 1</script>'
    diff = compare(data, changed)
    assert diff['changes'] == [] and diff['versionsBefore'] != diff['versionsAfter']
    assert diff['cost']['b']['seconds']['delta'] == -data['cost']['b']['seconds']
    assert diff['cost']['b']['tokens'] == dict(before=None, after=0, delta=None)
    assert '<script>throw' not in render(changed, diff, '..')


def test_holdout_is_never_read_and_duplicate_cost_rejected(monkeypatch, tmp_path, session):
    path, data = session
    original = Path.open
    def guarded(self, *args, **kwargs):
        if 'holdout' in self.parts:
            pytest.fail('holdout payload accessed')
        return original(self, *args, **kwargs)
    monkeypatch.setattr(Path, 'open', guarded)
    out = tmp_path / 'dev comparison'
    supplied = {'b': dict(tokens=0, manualChecks=1, source='fixture')}
    rerun, diff = q3.run(out, path, supplied)
    assert not diff['changes'] and rerun['rows'] == data['rows']
    assert q3.load_run(out)['cost']['b']['manualChecks'] == 1
    with pytest.raises(FileExistsError):
        q3.run(out)
    with pytest.raises(ValueError, match='baseline'):
        q3.run(path / 'nested', path)
    with pytest.raises(ValueError, match='registry'):
        q3.run(tmp_path / 'other', score.ROOT / 'holdout')
    cost = tmp_path / 'bad.json'
    cost.write_text('{"b":{},"b":{}}', encoding='utf8')
    with pytest.raises(ValueError, match='Duplicate'):
        q3._read(cost)
    # Modify only the fresh disposable run.
    (out / 'b' / 'eval.json').write_text('{}', encoding='utf8')
    with pytest.raises(ValueError, match='modified'):
        q3.load_run(out)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.ids = [], []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'href' in attrs:
            self.links.append(unquote(attrs['href']))
        if 'id' in attrs:
            self.ids.append(attrs['id'])


def test_report_links_and_anchors(session):
    path, data = session
    html = (path / 'report.html').read_text(encoding='utf8')
    links = Links()
    links.feed(html)
    assert len(links.ids) == len(set(links.ids)) and len(links.links) > len(data['rows'])
    for link in links.links:
        assert link[1:] in links.ids if link.startswith('#') else (path / link).is_file()
    assert 'led_mismatch' in html and '留出集未运行' in html
    assert json.loads((path / 'dev.json').read_bytes())['reviewed'] is False
