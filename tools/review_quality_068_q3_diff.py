"""Compare stable targets, preserving regressions even if totals cancel out."""
from __future__ import annotations

from tools.review_quality_068_q3_score import groups


def _index(rows):
    index = {r['id']: r for r in rows}
    if not index or len(index) != len(rows):
        raise ValueError('Empty or duplicate comparison population')
    return index


def _issues(row):
    flags = set()
    if row['eligible'] and not row['executed']:
        flags.add('not_executed')
    if row['gap']:
        flags.add('gap')
    if row['status'] in {'missed', 'false_alarm', 'unscored', 'unexpected_conclusion'}:
        flags.add(row['status'])
    if row['match'] == 'evidence_conflict':
        flags.add('evidence_conflict')
    return flags


def compare(before, after):
    for field in ('schema', 'split', 'conditions', 'labels', 'inputs', 'scope', 'harness'):
        if before[field] != after[field]:
            raise ValueError(f'Not comparable: {field} changed')
    if after['split'] != 'dev':
        raise ValueError('Only dev comparisons are supported')
    left, right = _index(before['rows']), _index(after['rows'])
    if left.keys() != right.keys():
        raise ValueError('Not comparable: added or missing sample')
    changes = []
    fixed = ('batch', 'case', 'subject', 'rule', 'origin', 'project', 'risk', 'kind', 'eligible')
    tracked = ('object', 'executed', 'gap', 'gaps', 'result', 'status', 'match', 'severity',
               'witness', 'evidence', 'unexplained')
    for identity in sorted(left):
        a, b = left[identity], right[identity]
        if any(a[k] != b[k] for k in fixed):
            raise ValueError(f'Not comparable: label or scope changed for {identity}')
        changed = [k for k in tracked if a[k] != b[k]]
        if not changed:
            continue
        worse, better = _issues(b) - _issues(a), _issues(a) - _issues(b)
        if b['unexplained'] > a['unexplained']:
            worse.add('unexplained')
        if a['unexplained'] > b['unexplained']:
            better.add('unexplained')
        decision = 'regression' if worse else 'improvement' if better else 'review'
        changes.append(dict(id=identity, decision=decision, added=sorted(worse), resolved=sorted(better),
                            fields=changed, before={k: a[k] for k in tracked}, after={k: b[k] for k in tracked}))
    costs = {}
    for key in 'bcdef':
        costs[key] = {}
        for field in ('seconds', 'tokens', 'manualChecks'):
            a, b = before['cost'][key][field], after['cost'][key][field]
            costs[key][field] = dict(before=a, after=b, delta=b - a if None not in (a, b) else None)
    return dict(changes=changes, counts={k: sum(c['decision'] == k for c in changes)
                                        for k in ('regression', 'improvement', 'review')},
                groupsBefore=groups(before['rows']), groupsAfter=groups(after['rows']),
                cost=costs, versionsBefore=before['versions'], versionsAfter=after['versions'])
