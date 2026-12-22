"""End-to-end U1 controls and negative checks for scoring the wrong evidence."""
import copy
import json
import re
import sys

import pytest

from boardwise.rules.facts import DomainVsRange, NcAndMustConnect
from tools import review_quality_068_mcu as mcu


@pytest.fixture(scope='module')
def baseline(tmp_path_factory):
    out = tmp_path_factory.mktemp('controls') / 'first'
    return out, mcu.run(out)


def _rows(data, case):
    return [r for r in data['rows'] if r['case'] == case]


def test_pin_evidence_distinguishes_voltage_from_range_and_wrong_net_from_open(baseline):
    out, data = baseline
    assert json.loads((out / 'summary.json').read_bytes()) == data
    assert len(data['rows']) == 18 and data['provenance']['rule_count'] == 3
    assert data['metrics']['execution'] == {'n': 18, 'd': 18, 'rate': 1.0}
    assert data['metrics']['unknown_or_unproven'] == data['metrics']['queries'] == 5
    assert data['metrics']['missed'] == {'n': 0, 'd': 3, 'rate': 0.0}
    assert data['metrics']['false_alarms'] == {'n': 0, 'd': 10, 'rate': 0.0}
    assert [(r['missed']['d'], r['false_alarms']['d'], r['queries'])
            for r in data['by_rule'].values()] == [(0, 4, 2), (1, 3, 2), (2, 3, 1)]
    assert data['by_rule']['pwr-supply-on-known-domain']['missed']['rate'] is None
    assert data['metrics']['evidence_conflicts'] == data['metrics']['unexplained_findings'] == 0
    assert all(r['agrees'] for r in data['rows'])
    supply, bounds, pin = _rows(data, 'mcu_ok')
    assert [r['object'] for r in (supply, bounds, pin)] == ['U1 pin1', 'U1 pin1', 'U1 pin2']
    assert [r['result'] for r in (supply, bounds, pin)] == ['OK'] * 3
    assert pin['net'] == pin['required_net'] == 'GND'
    assert bounds['pin_evidence'] == ['U1 pin1 @ 3V3 = 3.3 V']
    supply, bounds, pin = _rows(data, 'mcu_overvoltage')
    assert [r['result'] for r in (supply, bounds, pin)] == ['OK', 'ALERT', 'OK']
    assert bounds['severity'] == 'ERROR' and bounds['match'] == 'detected'
    assert bounds['pin_evidence'] == ['U1 pin1 @ +5V = 5.0 V']
    for name, before in [('mcu_miswired', '3V3'), ('mcu_open', '')]:
        s, b, p = _rows(data, name)
        assert [r['result'] for r in (s, b, p)] == ['OK', 'OK', 'ALERT']
        assert p['match'] == 'detected' and p['severity'] == 'ERROR'
        assert p['target']['pin_refs'] == ['2']
        assert (p['target']['expected_before'], p['target']['suggested_after']) == (before, 'GND')
    assert [r.get('reason') for r in _rows(data, 'mcu_unknown_rail')] == [
        'domain-unknown', 'domain-unknown', None]
    missing = _rows(data, 'mcu_no_mpn')
    assert len(missing) == 3 and all(r['object'] == 'U1' and r['reason'] == 'shelf-part-unknown'
                                     and r['result'] == 'UNKNOWN' for r in missing)
    assert all('net' not in r and 'required_net' not in r for r in missing)
    text = (out / 'report.md').read_text(encoding='utf8')
    links = re.findall(r'\]\(([^)]+)\)', text)
    assert len(links) >= 7 and all((out / p).is_file() for p in links)
    assert '0/3' in text and '0/10' in text and '18/18' in text
    assert len(json.loads((out / 'run.json').read_bytes())['cases']) == 6


def test_wrong_board_pin_rule_or_duplicate_cannot_borrow_execution(baseline):
    out, _ = baseline
    raw = json.loads((out / 'mcu_ok.json').read_bytes())
    for changed in ({'board': 'mcu_open'}, {'board_index': 1}, {'subject': 'U1 pin10'},
                    {'rule_id': 'other'}, {'subject': 'U10 pin1'}):
        bad = copy.deepcopy(raw)
        bad['outcomes'][0].update(changed)
        with pytest.raises(ValueError):
            mcu.assess(bad)
    raw['outcomes'].append(raw['outcomes'][0])
    with pytest.raises(ValueError):
        mcu.assess(raw)


def test_wrong_alert_pin_net_level_or_correction_has_no_detection_credit(baseline):
    out, _ = baseline
    raw = json.loads((out / 'mcu_miswired.json').read_bytes())
    for changed in ({'pin_refs': ['1']}, {'component_ref': 'U10'}, {'expected_before': ''},
                    {'suggested_after': '+5V'}, {'net_refs': ['GND']}):
        bad = copy.deepcopy(raw)
        bad['report']['findings'][0]['target'].update(changed)
        row = mcu.assess(bad)[2]
        assert row['match'] == 'evidence_conflict' and not row['agrees']
    for changed in ({'severity': 'WARN'}, {'evidence': ['U1 pin2 @ +5V']}, {'refs': ['U10']}):
        bad = copy.deepcopy(raw)
        bad['report']['findings'][0].update(changed)
        assert mcu.assess(bad)[2]['match'] == 'evidence_conflict'


def test_incorrect_voltage_or_missing_source_is_not_verified(baseline):
    out, _ = baseline
    raw = json.loads((out / 'mcu_overvoltage.json').read_bytes())
    for change in ["at 3.3 V — net name '+5V'", "at 5.0 V — net name '3V3'"]:
        bad = copy.deepcopy(raw)
        bad['outcomes'][0]['message'] = "U1 pin1 (VDD) sits on '+5V' " + change
        assert mcu.assess(bad)[0]['match'] == 'evidence_conflict'
    raw['outcomes'][1]['evidence'] = ['U1 pin1 @ +5V = 3.3 V']
    raw['report']['findings'][0]['evidence'] = raw['outcomes'][1]['evidence']
    assert mcu.assess(raw)[1]['match'] == 'evidence_conflict'
    unknown = json.loads((out / 'mcu_unknown_rail.json').read_bytes())
    unknown['evaluation']['unknowns'][0]['reason'] = 'shelf-part-unknown'
    assert not mcu.assess(unknown)[0]['agrees']


def test_outcome_without_a_finding_is_a_miss_and_the_report_still_opens(tmp_path, monkeypatch):
    monkeypatch.setattr(DomainVsRange, 'check', lambda self, model: [])
    out = tmp_path / 'silent'
    monkeypatch.setattr(sys, 'argv', ['mcu', '--out', str(out)])
    assert mcu.main() == 2
    result = json.loads((out / 'summary.json').read_bytes())
    assert result['metrics']['missed']['n'] == 1
    assert result['metrics']['evidence_conflicts'] == 1
    assert '待复核' in (out / 'report.md').read_text(encoding='utf8')


def test_omitted_rule_and_missing_rows_do_not_improve_results(tmp_path, monkeypatch):
    real = mcu.rules_for
    monkeypatch.setattr(mcu, 'rules_for', lambda lib: [r for r in real(lib) if r.id != DomainVsRange.id])
    result = mcu.run(tmp_path / 'omitted')
    assert _rows(result, 'mcu_overvoltage')[1]['result'] == 'NOT_RUN'
    assert result['metrics']['execution']['n'] == 12
    assert result['metrics']['missed']['n'] == 1
    assert result['metrics']['exceptions_not_scored'] == 3
    monkeypatch.setattr(mcu, 'rules_for', real)
    monkeypatch.setattr(NcAndMustConnect, 'outcomes', lambda self, model: [])
    lost = mcu.run(tmp_path / 'missing')
    assert _rows(lost, 'mcu_ok')[2]['result'] == 'NO_OBJECT_EVIDENCE'
    assert lost['metrics']['execution']['n'] == 12 and lost['metrics']['missed']['n'] == 2


def test_inverting_synthetic_connections_counts_misses_and_false_alarms(tmp_path, monkeypatch):
    original = NcAndMustConnect._rows

    def invert(self, model):
        other = copy.deepcopy(model)
        if other.components['U1'].mpn:
            pin = next(p for p in other.components['U1'].pins if p.number == '2')
            pin.net = '3V3' if pin.net == 'GND' else 'GND'
        return original(self, other)

    monkeypatch.setattr(NcAndMustConnect, '_rows', invert)
    data = mcu.run(tmp_path / 'inverted')
    assert data['metrics']['missed']['n'] == 2
    assert data['metrics']['false_alarms']['n'] == 3
    assert not _rows(data, 'mcu_ok')[2]['agrees']


def test_repeat_preserves_hashes_and_exposes_changed_results(baseline, tmp_path, monkeypatch):
    first, data = baseline
    with pytest.raises(FileExistsError):
        mcu.run(first)
    def invoke(name, previous):
        monkeypatch.setattr(sys, 'argv', ['mcu', '--out', str(tmp_path / name), '--compare', str(previous)])
        return mcu.main()
    assert invoke('again', first / 'summary.json') == 0
    for name in ('summary.json', 'inputs.json', 'report.md', 'mcu_miswired.json'):
        assert (tmp_path / 'again' / name).read_bytes() == (first / name).read_bytes()
    changed = copy.deepcopy(data)
    _rows(changed, 'mcu_open')[2]['result'] = 'OK'
    previous = tmp_path / 'previous.json'
    previous.write_text(json.dumps(changed), encoding='utf8')
    assert invoke('changed', previous) == 1
    assert 'ALERT' in (tmp_path / 'changed/delta.diff').read_text(encoding='utf8')
