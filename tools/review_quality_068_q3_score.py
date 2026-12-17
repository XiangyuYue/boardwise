"""Score frozen 068Q3 dev cases. The holdout is never a source for this module."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from tools import review_quality_068_matrix as matrix
from tools.review_quality_068 import _digest, _rate
from tools.review_quality_068_spacing import _ipc_matches, _screen_matches


ROOT = Path(__file__).resolve().parents[1] / 'reviewsets' / '068q3'
LABELS = '3c02e54a05291333a1f907dacbf722e65848fd94f5c15789d50dfd9a5a1bafbd'
SCOPE = 'c26db62c536a793e8660f9148ed45ee9d50e11d8df1bcf7f8fda614c677443f9'
UNEXECUTED = {'NOT_RUN', 'NOT_APPLICABLE', 'NO_OBJECT_EVIDENCE', 'NO_ALERT', 'pending'}
UNKNOWN = {'UNKNOWN', 'INDETERMINATE', 'NOT_PROVEN', 'unknown'}


def labels():
    data = json.loads((ROOT / 'dev.json').read_bytes())
    if data['split'] != 'dev' or _digest(data) != LABELS:
        raise ValueError('Unexpected development label revision')
    return data


def _label(book, batch, row):
    case, check, obj = row['case'], row['check'], row['object']
    if batch == 'b':
        if not row['eligible']:
            return 'scope', '—', 'scope', '原批无适用样本'
        if case in book['return_path']:
            expected = book['return_path'][case]
            return 'return', 'P2', 'control' if expected == 'CONNECTED' else 'query', expected
        if obj == 'U1':
            return 'oscillator', 'P1', 'unlabelled', '上下文记录，未标注判定'
        family, rule, ref, risk, kind, reason = book['b'][case]
        if (rule, ref) != (check, obj):
            raise ValueError('Different rule or target')
        return family, risk, kind, reason
    config = book[batch]
    target = config['cases'][case]
    if batch == 'c':
        return 'mcu', 'P1', target[config['rules'].index(check)], config['intent']
    if batch == 'd':
        return 'power', 'P1', 'query' if check in target else 'control', config['intent']
    if batch == 'e':
        if check in config['columns']:
            kind = target[config['columns'].index(check)]
        else:
            kind = 'query' if case == 'cross_only' and check == 'same' else 'control'
        return 'spacing', 'P2', kind, config['intent']
    code = target[['U1.1', 'U2.1'].index(obj)]
    if check == 'relation':
        missing = case == 'missing_load' and obj == 'U2.1'
    elif check == 'coverage':
        missing = case == 'missing_role' or '?' in code[:2]
    else:
        fault = ['F1', 'R1', 'R2', 'R3', 'R4', 'JP1'].index(check.removeprefix('open:'))
        missing = code[0] == '?' or (code[0] != 'A' and code[fault + 1] == '?')
    return 'protection', 'P1', 'query' if missing else 'control', config['intent']


def _witness(key, row, src):
    """Only structured values. Keep raw prose in the linked batch records."""
    check = row['check']
    if key in 'bc':
        return {k: src[k] for k in ('target', 'net', 'required_net', 'alert_refs', 'hops', 'elements',
                                    'ignored_codes', 'unknown_codes', 'counts', 'target_verified') if k in src}
    if key == 'd':
        if check in src['witnesses']:
            return dict(path=src['witnesses'][check], exit=src['exits'][check])
        return dict(loop=src['loop'], ampacity=src['ampacity'], tap=src['tap']) if check == 'neck' else src['dc']
    if key == 'e':
        if check == 'ipc':
            return dict(targets=src['ipc_targets'])
        if check == 'screen':
            return dict(same=src['same'], exit=src['screen_exit'], preview=src['preview'])
        return src[check]
    pin = row['object']
    if check == 'relation':
        return src['relations'][pin]
    load = src['loads'][pin]
    fault = 'F1' if check == 'coverage' else check.removeprefix('open:')
    return dict(before=load['before'], after=load['faults'][fault]['after'])


def _spacing_match(row, src, raw, kind):
    # IPC can return no findings. Only the explicitly invoked two-net check with
    # a measured same-layer pair and declared voltages is an evaluated negative.
    result = row['result']
    if row['check'] == 'screen':
        alert, negative = 'fail', 'pass'
        verified = result in (alert, negative) and _screen_matches(raw, src['same'], result)
    else:
        alert, negative = 'WARN', 'silent'
        verified = (result in (alert, negative) and bool(src['same']) and not row['gaps']
                    and _ipc_matches(raw, result))
    if not verified:
        return 'evidence_conflict' if result in (alert, negative) else 'undecided'
    if kind == 'defect':
        return 'detected' if result == alert else 'missed'
    return 'false_alarm' if result == alert else 'no_false_alarm'


def classify(kind, result, match, executed, gap):
    alarm = result in ('ALERT', 'WARN', 'fail')
    if kind == 'defect':
        return 'detected' if executed and not gap and alarm and match == 'detected' else 'missed'
    if kind == 'exception':
        if not executed or gap:
            return 'unscored'
        if alarm and match == 'false_alarm':
            return match
        if result in ('OK', 'pass', 'silent') and match == 'no_false_alarm':
            return match
        return 'unscored'
    if kind == 'query':
        return 'pending' if gap else 'unexpected_conclusion'
    return kind


def observations(sources, directory):
    book = labels()
    if set(sources) != set('bcdef') or any(s['split'] != 'dev' for s in sources.values()):
        raise ValueError('Expected exactly five development batches')
    batches = matrix.build(sources)['batches']
    inventory, rows = [], []
    for key, group in batches.items():
        for r in group['rows']:
            case, check = r['case'], r['check']
            # The *selected* nearest pair may move. Its identity belongs in the
            # witness, not in the stable key for the requested net pair.
            subject = 'HV ↔ LV' if key == 'e' else r['object']
            inventory.append([key, case, check, subject, r['origin'], r['eligible']])
            src = sources[key]['rows'][r['source_row']]
            family, risk, kind, reason = _label(book, key, r)
            result = r['result']
            executed = r['executed'] and result not in UNEXECUTED
            gap = bool(r['gaps']) or result in UNKNOWN or result in UNEXECUTED
            match = r.get('match')
            if key in 'bc' and kind in ('defect', 'exception', 'query') and check != 'pcb net-path':
                if src['expected'] != kind:
                    raise ValueError(f'Annotation drift in {case}/{check}')
            if key == 'e' and kind in ('defect', 'exception'):
                raw = json.loads((directory / key / src['evidence']).read_bytes())
                match = _spacing_match(r, src, raw, kind)
            status = classify(kind, result, match, executed, gap)
            rule = {'screen': 'review --safety-gap', 'ipc': 'pcb-voltage-spacing'}.get(check, check)
            rows.append(dict(id='/'.join([key, case, check, subject or '-']), batch=key, case=case,
                             project=family, risk=risk, rule=rule, subject=subject, object=r['object'],
                             origin=r['origin'], eligible=r['eligible'], kind=kind, reason=reason,
                             executed=executed, gap=gap, gaps=r['gaps'], result=result, match=match,
                             severity=r.get('severity'), status=status, witness=_witness(key, r, src),
                             evidence=[f'{key}/{f}' for f in r['evidence']],
                             unexplained=src.get('unexplained', 0)))
    if _digest(sorted(inventory)) != SCOPE or len({r['id'] for r in rows}) != len(rows):
        raise ValueError('Changed development scope, missing or duplicate target')
    return sorted(rows, key=lambda r: r['id'])


def metrics(rows):
    active = [r for r in rows if r['eligible']]
    kinds = Counter(r['kind'] for r in active)
    states = Counter(r['status'] for r in active)
    return dict(execution=_rate(sum(r['executed'] for r in active), len(active)),
                notExecuted=sum(not r['executed'] for r in active), gaps=sum(r['gap'] for r in active),
                missed=_rate(states['missed'], kinds['defect']),
                falseAlarms=_rate(states['false_alarm'], states['false_alarm'] + states['no_false_alarm']),
                unscored=states['unscored'], queries=kinds['query'], unlabelled=kinds['unlabelled'],
                controls=kinds['control'], excluded=len(rows) - len(active),
                conflicts=sum(r['match'] == 'evidence_conflict' for r in active),
                unexpected=states['unexpected_conclusion'], unexplained=sum(r['unexplained'] for r in active))


def groups(rows):
    # Distinguish derived experiments from public checks, and never pool unlike units.
    buckets = defaultdict(list)
    for row in rows:
        buckets[tuple(row[k] for k in ('batch', 'origin', 'project', 'rule', 'risk'))].append(row)
    return [dict(batch=k[0], origin=k[1], project=k[2], rule=k[3], risk=k[4], **metrics(items))
            for k, items in sorted(buckets.items())]
