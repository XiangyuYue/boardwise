"""068Q3 capture: pinned Q1b–f inputs, cost accounting and read-back validation."""
import json
import shutil
import types

import pytest

from tools import review_quality_068_q3_capture as q3


@pytest.fixture(scope='module')
def captured(tmp_path_factory):
    root = tmp_path_factory.mktemp('q3capture')
    out = root / 'dev'
    out.mkdir()
    sources, conditions, cost = q3.capture(out)
    return types.SimpleNamespace(root=root, out=out, sources=sources,
                                 conditions=conditions, cost=cost)


def test_real_dev_capture_reuses_pinned_inputs(captured):
    sources, out = captured.sources, captured.out
    assert list(sources) == list(q3.KEYS)
    for key, summary in sources.items():
        assert summary['schema'] == f'068Q1{key}/1'
        assert summary['split'] == 'dev'
        # The pinned digest is the whole point: another input set cannot pass.
        assert summary['inputs'] == q3.INPUTS[key]
        assert json.loads((out / key / 'summary.json').read_bytes()) == summary
        assert q3.verify(out / key, key) == summary
        assert summary['rows'] and summary['metrics']
    conditions = captured.conditions
    assert conditions['split'] == 'dev' and conditions['batches'] == list(q3.KEYS)
    assert conditions['inputs'] == q3.INPUTS
    assert 'tokens' not in conditions and 'seconds' not in conditions
    assert not any(str(out) in json.dumps(value) for value in conditions.values())
    assert q3.conditions() == conditions
    for key, record in captured.cost.items():
        assert record['seconds'] > 0
        assert record['runner'] and record['summarySha256']
        assert record['tokens'] is None and record['manualChecks'] is None
        assert set(record['missing']) == {'tokens', 'manualChecks', 'source'}
        assert 'never inferred as 0' in record['missing']['tokens']


def test_recorded_cost_keeps_real_zero_apart_from_missing(tmp_path):
    out = tmp_path / 'costs'
    out.mkdir()
    costs = {'b': {'tokens': 0, 'manualChecks': 0, 'source': '手工记录:b 本次未消耗'},
             'c': {'tokens': 12, 'source': '手工记录:c 会话用量'}}
    sources, _, cost = q3.capture(out, costs)
    assert set(sources) == set(q3.KEYS)
    assert cost['b']['tokens'] == 0 and cost['b']['manualChecks'] == 0
    assert cost['b']['missing'] == {} and cost['b']['source'] == '手工记录:b 本次未消耗'
    assert cost['c']['tokens'] == 12 and cost['c']['manualChecks'] is None
    assert set(cost['c']['missing']) == {'manualChecks'}
    assert cost['c']['source'] == '手工记录:c 会话用量'
    for key in 'def':
        assert cost[key]['tokens'] is None and cost[key]['manualChecks'] is None
        assert set(cost[key]['missing']) == {'tokens', 'manualChecks', 'source'}


@pytest.mark.parametrize('costs', [
    {'g': {'tokens': 1, 'source': 'x'}},
    {'bc': {'tokens': 1, 'source': 'x'}},
    {'': {'tokens': 1, 'source': 'x'}},
    {'b': {'tokens': 1}},
    {'b': {'tokens': 1, 'source': '   '}},
    {'b': {'tokens': -1, 'source': 'x'}},
    {'b': {'tokens': 1.5, 'source': 'x'}},
    {'b': {'tokens': True, 'source': 'x'}},
    {'b': {'tokens': '3', 'source': 'x'}},
    {'b': {'tokens': None, 'manualChecks': None, 'source': 'x'}},
    {'b': {'tokens': 1, 'seconds': 2, 'source': 'x'}},
    {'b': [1, 'x']},
    [('b', 1)],
])
def test_validate_costs_rejects(costs):
    with pytest.raises(ValueError):
        q3.validate_costs(costs)


def test_validate_costs_accepts_and_defaults_to_empty():
    assert q3.validate_costs(None) == {}
    assert q3.validate_costs({'f': {'manualChecks': 3, 'source': '人工补查 3 次'}}) == {
        'f': {'tokens': None, 'manualChecks': 3, 'source': '人工补查 3 次'}}


def test_capture_refuses_an_existing_or_absent_directory(tmp_path, captured):
    assert not (tmp_path / 'absent').exists()
    with pytest.raises(ValueError, match='must already exist'):
        q3.capture(tmp_path / 'absent')
    with pytest.raises(ValueError, match='already exists'):
        q3.capture(captured.out)


def test_capture_rejects_another_input_set(tmp_path, monkeypatch):
    out = tmp_path / 'drift'
    out.mkdir()

    def fake_run(directory):
        directory.mkdir()
        summary = {'schema': '068Q1b/1', 'split': 'dev', 'inputs': '0' * 64, 'rows': []}
        (directory / 'summary.json').write_bytes(json.dumps(summary).encode())
        return summary

    monkeypatch.setitem(q3.MODULES, 'b', types.SimpleNamespace(run=fake_run))
    with pytest.raises(ValueError, match='input digests differ'):
        q3.capture(out)
    assert not (out / 'c').exists()


@pytest.mark.parametrize('change', ['split', 'inputs', 'evidence', 'inputsjson'])
def test_verify_rejects_drift(tmp_path, captured, change):
    source = captured.out / 'c'
    target = tmp_path / change
    shutil.copytree(source, target)
    if change == 'inputsjson':
        (target / 'inputs.json').write_bytes(b'{"tampered": "0"}')
    else:
        summary = json.loads((target / 'summary.json').read_bytes())
        if change == 'split':
            summary['split'] = 'test'
        elif change == 'inputs':
            summary['inputs'] = '1' * 64
        else:
            summary['rows'][0]['evidence'] = ['missing.json']
        (target / 'summary.json').write_bytes(json.dumps(summary).encode())
    with pytest.raises(ValueError):
        q3.verify(target, 'c')
