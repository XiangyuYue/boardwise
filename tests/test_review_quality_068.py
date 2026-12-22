"""068Q1 — reproducible development baseline, no live inputs or label discovery."""
import copy
import json
import re
import sys
from pathlib import Path

import pytest

from boardwise.core.annotations import load_annotations
from boardwise.core.model import BoardModel, BoardRef, ProjectModel
from boardwise.engines import review as review_engine
from boardwise.engines import review_eval
from boardwise.rules.base import Outcome
from tools import review_quality_068 as quality
from tools.review_quality_068_cases import CASES, netlist, write_cases


def _read(path):
    return json.loads(path.read_bytes())


def _deltas(a, b, prefix=''):
    if isinstance(a, dict) and isinstance(b, dict):
        return [entry for k in sorted(set(a) | set(b))
                for entry in _deltas(a.get(k), b.get(k), prefix + '/' + k)]
    return [] if a == b else [(prefix, a, b)]


def test_minimal_inputs_are_unsigned_dev_with_one_change(tmp_path):
    paths = write_cases(tmp_path)
    assert len(paths) == 5
    for path in paths:
        annotation = load_annotations(path)
        assert not annotation.is_reviewed and not annotation.items_for_split('holdout')
        assert len(annotation.items_for_split('dev')) == 1
        assert Path(annotation.source) == path.with_suffix('.enet')
    a, b, c, d, e = map(netlist, CASES)
    assert _deltas(a, b) == [('/components/C2/pinInfoMap/2/net', 'GND', '')]
    assert _deltas(c, d) == [('/components/R1/props/Value', '470', '1k')]
    assert _deltas(c, e) == [('/components/R1/props/Manufacturer Part', 'FRC0805J471', None)]


@pytest.fixture(scope='module')
def baseline(tmp_path_factory):
    p = tmp_path_factory.mktemp('matrix') / 'first'
    return p, quality.run(p)


def _target(result, name):
    return next(row for row in result['rows'] if row['case'] == name)


def test_public_runs_preserve_silence_unknown_and_known_miss(baseline):
    out, result = baseline
    assert _read(out / 'summary.json') == result
    clean = _target(result, 'osc_grounded')
    assert clean['result'] == 'OK'
    assert clean['object_outcome']['subject'] == 'X1'
    assert set(clean['object_outcome']['evidence']) >= {
        'X1 pin1 @ OSC_IN', 'X1 pin3 @ OSC_OUT', 'C1 pin1 @ OSC_IN',
        'C1 pin2 @ GND', 'C2 pin1 @ OSC_OUT', 'C2 pin2 @ GND',
    }
    record, = _read(out / 'osc_grounded.outcomes.json')['rows']
    assert record.pop('message')
    assert clean['object_outcome'] == record
    assert _target(result, 'led_matched')['result'] == 'OK'
    hit = _target(result, 'osc_open')
    assert hit['match'] == 'detected' and hit['target_verified']
    assert hit['object_outcome']['state'] == 'VIOLATION'
    assert hit['alert_refs'] == [['X1']]
    assert _target(result, 'led_mismatch')['match'] == 'missed'
    assert _target(result, 'led_mismatch')['result'] == 'OK'
    missing = _target(result, 'led_no_mpn')
    assert (missing['result'], missing['match']) == ('UNKNOWN', 'excluded_query')
    assert missing['unknown'] == ['mpn-undecodable']
    assert [r['alerts'] for r in result['boundary']] == [0, 1]
    assert '1410 Ω' in _read(out / '1410R.report.json')['findings'][0]['message']
    assert _target(result, 'trace')['result'] == 'CONNECTED'
    assert any(h['kind'] == 'track' for h in _target(result, 'trace')['hops'])
    for name in ('pour', 'missing'):
        row = _target(result, name)
        assert row['result'] == 'NOT_PROVEN' and not row['unknown_codes']
        assert ('pour_excluded' in row['ignored_codes']) == (name == 'pour')
        assert row['elements']['pours'] == (2 if name == 'pour' else 0)
    assert result['metrics']['unknown_or_unproven'] == 5
    assert result['metrics']['execution'] == {'n': 10, 'd': 10, 'rate': 1.0}
    assert result['metrics']['without_execution_evidence'] == []
    assert result['metrics']['no_alert_without_ok'] == 0
    assert result['metrics']['verified_false_alarms'] == {'n': 0, 'd': 2, 'rate': 0}
    assert result['metrics']['no_applicable_sample'] == ['single_fault', 'high_current', 'insulation']
    assert result['metrics']['missed'] == {'n': 1, 'd': 2, 'rate': 0.5}
    assert result['metrics']['false_alarms'] == {'n': 0, 'd': 2, 'rate': 0}
    assert result['metrics']['queries'] == 1
    assert result['metrics']['evidence_conflicts'] == 0
    run = _read(out / 'run.json')
    assert len(run['calls']) == 11 and all(call['seconds'] >= 0 for call in run['calls'])
    assert run['cliSeconds'] == sum(call['seconds'] for call in run['calls'])
    assert run['tokens'] is None and run['manualChecks'] is None
    assert not any('holdout' in token or 'reviewsets/' in token
                   for cmd in run['calls'] for token in cmd['args'])
    for link in re.findall(r'\]\(([^)]+)\)', (out / 'report.md').read_text(encoding='utf8')):
        assert (out / link).is_file()


def test_invalid_pcb_query_cannot_get_credit(baseline):
    out, _ = baseline
    payload = _read(out / 'trace.path.json')
    for key, value in [('net', '3V3'), ('ref', 'J9'), ('pad', '2')]:
        bad = copy.deepcopy(payload)
        bad['query']['to'][key] = value
        with pytest.raises(ValueError, match='Inconsistent path'):
            quality._pcb_row('trace', bad, 0)
    payload['errors'].append({'code': 'invalid_input'})
    with pytest.raises(ValueError, match='Inconsistent path'):
        quality._pcb_row('trace', payload, 0)


def test_skipped_rule_has_no_execution_or_false_alarm_credit(tmp_path, monkeypatch):
    monkeypatch.setattr(review_engine, 'BUILTIN_RULES', [
        r for r in review_engine.BUILTIN_RULES if r.id != 'xtal-load-caps'])
    result = quality.run(tmp_path / 'without-xtal')
    for name in ('osc_grounded', 'osc_open'):
        assert _target(result, name)['result'] == 'NOT_RUN'
    assert result['metrics']['execution']['n'] == 8
    assert result['metrics']['missed']['n'] == 2
    assert result['metrics']['verified_false_alarms']['d'] == 1
    assert result['metrics']['exceptions_not_scored'] == 1


def test_missing_or_other_subject_cannot_supply_execution(baseline):
    out, result = baseline
    board = next(b for b in _read(out / 'eval.json')['boards'] if b['board'] == 'osc_grounded')
    report = _read(out / 'osc_grounded.report.json')
    correct = _target(result, 'osc_grounded')['object_outcome']
    for other in ([], [dict(correct, subject='X10')], [dict(correct, evidence=[])],
                  [dict(correct, rule_id='other')], [dict(correct, board='osc_open')],
                  [dict(correct, board_index=1)]):
        row = quality.schematic_row(CASES[0], board, report, other)
        assert row['result'] == 'NO_OBJECT_EVIDENCE'
        assert quality.score([row])['execution']['n'] == 0
        assert quality.score([row])['verified_false_alarms']['d'] == 0
    with pytest.raises(ValueError, match='Duplicate'):
        quality.schematic_row(CASES[0], board, report, [correct, correct])
    with pytest.raises(ValueError, match='Conflicting'):
        quality.schematic_row(CASES[0], board, report, [dict(correct, state='VIOLATION')])


def test_capture_keeps_the_same_reference_on_two_boards_separate(tmp_path):
    annotations = [load_annotations(p) for p in write_cases(tmp_path)[:2]]
    models = [review_eval.load_board_model(a.source) for a in annotations]
    project = ProjectModel(boards=[
        BoardModel(board=BoardRef(uuid=str(i), title='same'), components=m.components, nets=m.nets)
        for i, m in enumerate(models)
    ])
    rule = next(r for r in review_engine.BUILTIN_RULES if r.id == 'xtal-load-caps')
    with review_eval.capture_outcomes(rule.id) as rows:
        evaluation = review_eval.evaluate_annotations(annotations[0], project, [rule])
    assert [(r['board_index'], r['subject'], r['state']) for r in rows] == [
        (0, 'X1', 'OK'), (1, 'X1', 'VIOLATION')]
    assert 'OSC_OUT' in rows[1]['message']
    assert evaluation.metrics[0].outcome_pairs == 2


def test_capture_observes_only_the_requested_rule_during_actual_eval(tmp_path):
    path = write_cases(tmp_path)[0]
    annotation = load_annotations(path)
    model = review_eval.load_board_model(annotation.source)

    class Once:
        id = 'xtal-load-caps'
        calls = 0

        def check(self, model):
            return []

        def outcomes(self, model):
            self.calls += 1
            return [Outcome(self.id, 'OK', 'X1', evidence=['X1 pin1 @ OSC_IN'])]

    only = Once()
    with review_eval.capture_outcomes(only.id) as rows:
        with review_eval.capture_outcomes('other') as other:
            review_eval.evaluate_annotations(annotation, model, [only])
        assert not other and not rows
        review_eval.evaluate_annotations(annotation, model, [only])
    review_eval.evaluate_annotations(annotation, model, [only])
    assert only.calls == 3 and len(rows) == 1
    assert (rows[0]['board'], rows[0]['board_index'], rows[0]['subject']) == ('osc_grounded', 0, 'X1')


def test_wrong_net_cannot_get_credit_for_the_same_component(baseline):
    out, _ = baseline
    board = next(b for b in _read(out / 'eval.json')['boards'] if b['board'] == 'osc_open')
    report = _read(out / 'osc_open.report.json')
    f = report['findings'][0]
    f['message'] = f['message'].replace('OSC_OUT', 'OSC_IN')
    row = quality.schematic_row(CASES[1], board, report)
    assert row['match'] == 'evidence_conflict'
    assert quality.score([row])['missed']['n'] == 1
    board['rules'] = [r for r in board['rules'] if r['rule_id'] != CASES[1].rule]
    with pytest.raises(ValueError, match='Expected one'):
        quality.schematic_row(CASES[1], board, report)


def test_false_alarm_and_query_have_distinct_denominators(baseline):
    out, result = baseline
    board = next(b for b in _read(out / 'eval.json')['boards'] if b['board'] == 'osc_grounded')
    original = _read(out / 'osc_open.report.json')
    board['findings'] = original['summary']
    rule = next(r for r in board['rules'] if r['rule_id'] == 'xtal-load-caps')
    rule.update(fp_on_exception=1, violations=1)
    altered = quality.schematic_row(CASES[0], board, original)
    assert altered['match'] == 'false_alarm'
    metrics = quality.score([altered, _target(result, 'led_no_mpn')])
    assert metrics['false_alarms'] == {'n': 1, 'd': 1, 'rate': 1.0}
    assert metrics['missed']['rate'] is None
    with pytest.raises(ValueError, match='Duplicate'):
        quality.score([altered, altered])
    assert quality.score([])['execution']['rate'] is None


def test_repeat_and_comparison_exclude_runtime_but_show_changed_object(baseline, tmp_path, monkeypatch):
    original, result = baseline
    with pytest.raises(FileExistsError):
        quality.run(original)
    def invoke(out, previous):
        monkeypatch.setattr(sys, 'argv', ['068q', '--out', str(out), '--compare', str(previous)])
        return quality.main()
    assert invoke(tmp_path / 'second', original / 'summary.json') == 0
    changed = copy.deepcopy(result)
    _target(changed, 'led_mismatch')['match'] = 'detected'
    quality.write_json(tmp_path / 'previous.json', changed)
    assert invoke(tmp_path / 'third', tmp_path / 'previous.json') == 1
    diff = (tmp_path / 'third/delta.diff').read_text(encoding='utf8')
    assert '"detected"' in diff and '"missed"' in diff
