"""Portable Q1g regressions. The five immutable archives are tested separately."""
import hashlib
import json

import pytest

from tools import review_quality_068_matrix as matrix
from tools import review_quality_068_matrix_source as source


def _fixture(tmp_path, monkeypatch):
    # A compact, independently declared source per group. Never read local outputs/.
    a = dict(eligible=True, check='param-value-mpn-match', object='R1', expected='defect',
             case='led_mismatch', result='OK', match='missed', evidence=['eval.json'])
    path = dict(eligible=True, check='pcb net-path', object='J1.1 → J2.1', result='NOT_PROVEN',
                expected='pour_only', evidence=['pcb.json'])
    b = [a, dict(path, case='pour', elements={'pours': 2}),
         dict(path, case='missing', elements={'pours': 0}, expected='no_copper_bridge'),
         dict(case='scope', eligible=False, check='insulation', object=None,
              result='NOT_EXERCISED', evidence=[])]
    c = [dict(case='mcu_no_mpn', check='pwr-domain-vs-range', object='U1', expected='query',
              reason='shelf-part-unknown', result='UNKNOWN', eligible=True, evidence=['mcu.json'])]
    roles = ('supply', 'sense', 'return')
    d = [dict(case='no_current', conditions={k: ['A', k] for k in roles}, evidence='raw.json',
              verdicts=dict.fromkeys(roles, 'CONNECTED'), exits=dict.fromkeys(roles, 0),
              witnesses={k: [dict(id=k, width=4, kind='track')] for k in roles}, gaps=['current_a'],
              loop=dict(narrowest=['A'], width_mil=80), dc=dict(resistance_mohm=2, loss_mw=None))]
    geom = dict(pair=['J1.1', 'J3.1'], points=[[30, 0], [32, 0]], layers=[[1], [1]], mil=2)
    e = [dict(case='no_insulation', same=geom, projection=geom, gaps=['insulationType'],
              screen='pending', screen_exit=None, ipc='WARN', evidence='raw.json'),
         dict(case='cross_only', same=None, projection=dict(geom, layers=[[1], [2]], mil=0),
              gaps=['same_layer'], screen='unknown', screen_exit=3, ipc='silent', evidence='raw.json')]
    before = dict(status='reachable', nets=['A'], steps=[], gaps=[])
    after = dict(status='absent', nets=[], steps=[], gaps=[])
    f = [dict(case='missing_role', evidence='raw.json',
              loads={'U1.1': dict(before=before, coverage='unknown', gaps=['protection'],
                                 faults={'F1': dict(impact='lost', after=after)})},
              relations={'U1.1': dict(relation='none', refusal='', ok=True, exit=0)})]
    score = dict(execution=dict(n=3, d=3), unknown_or_unproven=2, missed=dict(n=1, d=1))
    metrics = [score, dict(score, execution=dict(n=1, d=1), unknown_or_unproven=1, missed=dict(n=0,d=0)),
               dict(connected=3, queries=3, controls=1, located=1, estimates=0),
               dict(same_layer=1, controls=2, screen=dict(fail=0, **{'pass': 0}, unknown=1, pending=1)),
               dict(loads=1, coverage=dict(series=0, bypass=0, absent=0, unknown=1), simulations=1)]
    pins = {}
    root = tmp_path / 'archive'
    for key, rows, counts in zip('bcdef', [b, c, d, e, f], metrics, strict=True):
        folder = root / f'068q1{key}/run-1'
        (folder / 'inputs').mkdir(parents=True)
        (folder / 'inputs/sample').write_bytes(b'dev')
        manifest = {'sample': hashlib.sha256(b'dev').hexdigest()}
        if key == 'b':
            manifest = {'split': 'dev', 'inputDigests': manifest}
        summary = dict(schema=f'068Q1{key}/1', split='dev', inputs=source._digest(manifest),
                       rows=rows, metrics=counts)
        for name, data in [('summary.json', summary), ('inputs.json', manifest)]:
            (folder / name).write_bytes(json.dumps(data).encode())
        for name in ['eval.json', 'pcb.json', 'mcu.json', 'raw.json', 'report.md']:
            (folder / name).write_bytes(b'{}')
        pins[key] = source._archive(folder)
    monkeypatch.setattr(source, 'ARCHIVES', pins)
    return root


def test_object_inventory_and_limits(tmp_path, monkeypatch):
    root = _fixture(tmp_path, monkeypatch)
    out = tmp_path / 'first'
    data = matrix.run(root, out)
    assert matrix.run(root, tmp_path / 'second') == data == json.loads((out/'summary.json').read_bytes())
    for file in ['report.html', 'report.md']:
        text = (out/file).read_text(encoding='utf8')
        assert '漏检' in text and '绝缘类型' in text and '缺型号' in text
        assert (out/file).read_bytes() == (tmp_path/'second'/file).read_bytes()
    with pytest.raises(FileExistsError):
        matrix.run(root, out)
    batches = data['batches']
    assert list(batches) == list('bcdef')
    b,c,d,e,f = [batch['rows'] for batch in batches.values()]
    assert b[0]['match'] == 'missed' and b[0]['result'] == 'OK'
    assert [r['result'] for r in b[1:3]] == ['NOT_PROVEN', 'NOT_PROVEN']
    assert [r['gaps'] for r in b[1:3]] == [['pour_excluded'], ['no_copper_bridge']]
    assert b[3]['origin'] == 'scope' and not b[3]['eligible'] and not b[3]['executed']
    assert c[0]['object'] == 'U1' and c[0]['gaps'] == ['shelf-part-unknown']
    assert [r['origin'] for r in d] == ['entry'] * 3 + ['evaluation'] * 2
    assert d[3]['width_mil'] == 80 and d[3]['gaps'] == []
    assert d[4]['result'] == 'unknown' and d[4]['gaps'] == ['current_a']
    assert e[0]['distance_mil'] == 2 and not e[0]['gaps']
    assert not e[2]['executed'] and e[2]['result'] == 'pending'
    assert e[4]['result'] == 'unknown' and e[5]['distance_mil'] == 0
    assert e[6]['executed'] and e[6]['result'] == 'unknown' and e[7]['result'] == 'silent'
    assert batches['e']['counts']['screen']['not_executed'] == 1
    assert [(r['origin'],r['result']) for r in f] == [('entry','none'),('evaluation','unknown'),('evaluation','lost')]
    assert f[1]['gaps'] == ['protection'] and not f[2]['gaps']


@pytest.mark.parametrize('change', ['source', 'swap', 'input', 'split'])
def test_archive_drift_rejected_before_writing(tmp_path, monkeypatch, change):
    root = _fixture(tmp_path, monkeypatch)
    directory = root / '068q1b/run-1'
    path = directory / 'summary.json'
    data = json.loads(path.read_bytes())
    if change == 'swap':
        data['rows'][1]['case'], data['rows'][2]['case'] = 'missing','pour'
        path.write_bytes(json.dumps(data).encode())
    elif change == 'split':
        data['split'] = 'test'
        path.write_bytes(json.dumps(data).encode())
    else:
        (directory / ('inputs/sample' if change == 'input' else 'eval.json')).write_bytes(b'changed')
    with pytest.raises(ValueError, match='068q1b'):
        matrix.run(root, tmp_path / 'out')
    assert not (tmp_path/'out').exists()


def test_duplicate_check_is_not_silently_deduplicated(tmp_path, monkeypatch):
    data = source.load_sources(_fixture(tmp_path, monkeypatch))
    data['b']['rows'].append(data['b']['rows'][0])
    with pytest.raises(ValueError, match='duplicate'):
        matrix.build(data)
