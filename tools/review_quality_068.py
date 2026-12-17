"""Replay the 068Q1 offline development controls through public CLI handlers.

Run from the checkout with ``python -m tools.review_quality_068 --out DIR``.
DIR must be new. The historical review-eval report is kept intact alongside
the narrower object checks below. No registry, user projects or held-out data.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import platform
import sys
import time
from pathlib import Path

from boardwise.cli import main as cli
from boardwise.engines.review_eval import capture_outcomes
from tools.review_quality_068_cases import CASES, Case, netlist, write_cases, write_json


def _digest(data: object) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _rate(numerator: int, denominator: int) -> dict:
    return {'n': numerator, 'd': denominator,
            'rate': numerator / denominator if denominator else None}


def _one(rows: list, **filters) -> dict:
    matches = [r for r in rows if all(r[k] == v for k, v in filters.items())]
    if len(matches) != 1:
        raise ValueError(f'Expected one record for {filters}, got {len(matches)}')
    return matches[0]


def _row(name, area, ref, check, expected, actual, evidence, *, eligible=True):
    return dict(case=name, area=area, object=ref, check=check, expected=expected,
                result=actual, evidence=evidence, eligible=eligible)


def _crystal_record(c: Case, records: list[dict]) -> dict | None:
    # These frozen .enet cases each have one board. Never match X1 on another
    # board or infer a component identity from the total number of OK rows.
    found = [r for r in records if (r['board'], r['board_index'], r['rule_id'], r['subject'])
             == (c.name, 0, c.rule, c.ref)]
    if len(found) > 1:
        raise ValueError(f'Duplicate outcomes for {c.name}/{c.ref}')
    if not found:
        return None
    record = found[0]
    if record['state'] == 'OK':
        # Check both sides of the known loads in these particular controls.
        expected = {'X1 pin1 @ OSC_IN', 'X1 pin3 @ OSC_OUT', 'C1 pin1 @ OSC_IN',
                    'C1 pin2 @ GND', 'C2 pin1 @ OSC_OUT', 'C2 pin2 @ GND'}
        if not expected.issubset(record['evidence']):
            return None
    return record


def schematic_row(c: Case, board: dict, report: dict, records: list[dict] | None = None) -> dict:
    """One target per board. Preserve both the oracle match and the raw outcome."""
    if (board['board'] != c.name or board['holdout_excluded'] or board['reviewed']
            or board['queries_excluded'] != int(c.kind == 'query')):
        raise ValueError(f'Wrong dev input for {c.name}')
    evidence = [c.name + '.report.json', 'eval.json']
    record = None
    if c.family == 'oscillator' and records is not None:
        evidence.insert(0, c.name + '.outcomes.json')
        record = _crystal_record(c, records)
        if not any(m['rule_id'] == c.rule for m in board['rules']):
            if records or any(f['rule_id'] == c.rule for f in report['findings']):
                raise ValueError(f'Unregistered rule has evidence for {c.name}')
            row = _row(c.name, c.family, c.ref, c.rule, c.kind, 'NOT_RUN', evidence)
            row.update(match='missed' if c.kind == 'defect' else 'undecided',
                       unexplained=sum(m['fp_unexplained'] for m in board['rules']))
            return row
    metric = _one(board['rules'], rule_id=c.rule)
    d, e = metric['defects_hinted'], metric['exceptions_hinted']
    if (d != int(c.kind == 'defect') or e != int(c.kind == 'exception')
            or metric['detected'] + metric['missed'] + metric['caught_by_other'] != d
            or metric['fp_on_exception'] not in range(e + 1)):
        raise ValueError(f'Annotation accounting mismatch for {c.name}')
    findings = [f for f in report['findings'] if f['rule_id'] == c.rule]
    targets = [f for f in findings if c.ref in f['refs']]
    if report['summary'] != board['findings'] or len(findings) != metric['violations']:
        raise ValueError(f'review and review-eval disagree for {c.name}')
    unknown = [u for u in board['unknown_coverage']['unknowns']
               if u['rule_id'] == c.rule and u['subject'] == c.ref]
    outcomes = metric['outcomes']
    if record is not None:
        state = record['state']
        if (not outcomes or not outcomes.get(state) or not metric['outcome_pairs']
                or (state == 'VIOLATION') != bool(targets) or (state == 'UNKNOWN') != bool(unknown)):
            raise ValueError(f'Conflicting object outcome for {c.name}/{c.ref}')
        result = 'ALERT' if state == 'VIOLATION' else state
    elif unknown:
        result = 'UNKNOWN'
    elif targets:
        result = 'ALERT'
    elif c.family == 'oscillator' and records is not None:
        result = 'NO_OBJECT_EVIDENCE'
    elif outcomes and outcomes['OK'] == 1 and sum(outcomes.values()) == 1:
        # The LED controls each contain exactly one resistor and no capacitors.
        result = 'OK' if c.family == 'indicator' else 'NO_ALERT'
    else:
        result = 'NO_ALERT'
    row = _row(c.name, c.family, c.ref, c.rule, c.kind, result, evidence)
    if record is not None:
        row['object_outcome'] = {k: v for k, v in record.items() if k != 'message'}
    row.update(note=c.reason, unknown=[u['reason'] for u in unknown],
               alert_refs=[f['refs'] for f in targets],
               evidence_items=[f['evidence'] for f in targets],
               alerted_severity=[f['severity'] for f in targets],
               unexplained=sum(r['fp_unexplained'] for r in board['rules']),
               counts={key: metric[key] for key in ('detected', 'missed',
                       'caught_by_other', 'fp_on_exception')})
    if c.kind == 'defect':
        # Match the cause as well as the ref. Do not accept a coincidental mention
        # of OSC_OUT in the pin list for an alert about the opposite load.
        row['target_verified'] = any(
            f['severity'] == 'WARN' and (
                ('net(s) OSC_OUT.' in f['message'] and 'X1 pin3 @ OSC_OUT' in f['evidence'])
                if c.family == 'oscillator' else
                ("R1 value '1k'" in f['evidence'] and "R1 mpn 'FRC0805J471'" in f['evidence'])
            ) for f in targets)
        row['match'] = ('detected' if metric['detected'] else
                        'cross' if metric['caught_by_other'] else 'missed')
    elif c.kind == 'exception':
        row['match'] = ('false_alarm' if metric['fp_on_exception'] else
                         'undecided' if result in ('UNKNOWN', 'NO_OBJECT_EVIDENCE', 'NOT_APPLICABLE')
                         else 'no_false_alarm')
    else:
        row['match'] = 'excluded_query'
    # A ref in free text can satisfy the historic matcher without a usable target.
    if ((bool(metric['detected'] or metric['fp_on_exception']) != bool(targets) and c.kind != 'query')
            or (metric['detected'] and not row.get('target_verified'))):
        row['match'] = 'evidence_conflict'
    return row


def _context_rows(board: dict) -> list[dict]:
    rows = []
    for area, rule in [('supply', 'pwr-supply-on-known-domain'),
                       ('mcu_pins', 'conn-nc-and-must-connect')]:
        unknowns = [u for u in board['unknown_coverage']['unknowns']
                    if u['rule_id'] == rule and u['subject'] == 'U1']
        row = _row('osc_grounded', area, 'U1', rule, 'requires_part_data',
                   'UNKNOWN' if unknowns else 'NO_OBJECT_EVIDENCE', ['eval.json'])
        row['unknown'] = [u['reason'] for u in unknowns]
        rows.append(row)
    for area in ('single_fault', 'high_current', 'insulation'):
        rows.append(_row('scope', area, None, area, 'needs_applicable_sample',
                         'NOT_EXERCISED', [], eligible=False))
    return rows


def _pcb_row(name: str, payload: dict, rc: int) -> dict:
    status = payload['verdict']
    ends = [payload['query'][key] for key in ('from', 'to')]
    path = payload['path']
    if (payload['schema'] != 'boardwise.pcbNetPath/1'
            or payload['errors'] or payload['coverage']['net'] != 'GND'
            or payload['coverage']['elements']['pads'] != 2
            or [(p['ref'], p['pad'], p['net']) for p in ends] != [('J1', '1', 'GND'), ('J2', '1', 'GND')]
            or (path and (path[0]['id'], path[-1]['id']) != ('J1.1', 'J2.1'))
            or {'CONNECTED': 0, 'NOT_PROVEN': 2, 'INDETERMINATE': 3}.get(status) != rc
            or bool(path) != (status == 'CONNECTED')):
        raise ValueError(f'Inconsistent path report for {name}')
    row = _row(name, 'return_path', 'J1.1 → J2.1', 'pcb net-path',
               'track' if name == 'trace' else 'pour_only' if name == 'pour' else 'no_copper_bridge',
               status, [name + '.path.json'])
    row['hops'] = [{key: hop[key] for key in ('kind', 'id', 'layers')} for hop in path]
    row['elements'] = payload['coverage']['elements']
    row['ignored_codes'] = sorted(item['code'] for item in payload['ignored'])
    row['unknown_codes'] = sorted(item['code'] for item in payload['unknown'])
    return row


def score(rows: list[dict]) -> dict:
    identities = {(r['case'], r['check'], r['object']) for r in rows}
    if len(identities) != len(rows):
        raise ValueError('Duplicate check/object in a case')
    defects = [r for r in rows if r['expected'] == 'defect']
    exceptions = [r for r in rows if r['expected'] == 'exception']
    scored = [r for r in exceptions if r['match'] in ('false_alarm', 'no_false_alarm')]
    eligible = [r for r in rows if r['eligible']]
    # A quiet report alone cannot prove execution, even on a single-part board.
    executed = [r for r in eligible if r['result'] in
                ('ALERT', 'OK', 'UNKNOWN', 'CONNECTED', 'NOT_PROVEN', 'INDETERMINATE')]
    verified = [r for r in scored if r in executed]
    return {
        'execution': _rate(len(executed), len(eligible)),
        'without_execution_evidence': [r['case'] + '/' + r['check'] for r in eligible if r not in executed],
        'unknown_or_unproven': sum(r['result'] in ('UNKNOWN', 'INDETERMINATE', 'NOT_PROVEN')
                                   for r in executed),
        'no_alert_without_ok': sum(r['result'] == 'NO_ALERT' for r in eligible),
        'no_applicable_sample': [r['area'] for r in rows if not r['eligible']],
        'missed': _rate(sum(r['match'] not in ('detected', 'cross') for r in defects), len(defects)),
        'cross_matches': sum(r['match'] == 'cross' for r in defects),
        'evidence_conflicts': sum(r.get('match') == 'evidence_conflict' for r in rows),
        'false_alarms': _rate(sum(r['match'] == 'false_alarm' for r in scored), len(scored)),
        'verified_false_alarms': _rate(sum(r['match'] == 'false_alarm' for r in verified), len(verified)),
        'exceptions_not_scored': len(exceptions) - len(scored),
        'unexplained_findings': sum(r.get('unexplained', 0) for r in rows),
        'queries': sum(r['expected'] == 'query' for r in rows),
    }


def _ratio(value):
    return f"{value['n']}/{value['d']}" if value['d'] else '无分母'


def render(report: dict) -> str:
    metrics = report['metrics']
    labels = {'defect': '应报警', 'exception': '正常对照', 'query': '缺证待核',
              'requires_part_data': '需器件资料', 'needs_applicable_sample': '待补样本',
              'track': '走线及铺铜', 'pour_only': '仅铺铜', 'no_copper_bridge': '无跨接铜',
              'detected': '命中', 'missed': '**漏检**', 'cross': '其他规则命中',
              'no_false_alarm': '未见误报', 'false_alarm': '**误报**', 'excluded_query': '单列',
              'undecided': '待核', 'evidence_conflict': '**证据冲突**',
              'single_fault': '保护与单点失效', 'high_current': '大电流路径', 'insulation': '绝缘边界'}
    lines = ['# 068Q1b · 合成开发样本审查基线', '',
             '仅覆盖下面列出的合成对象。标注未经人工签核，未评测留出集。', '',
             f"- 有对象执行证据的检查项 {_ratio(metrics['execution'])}，其中缺证或未证实 "
             f"{metrics['unknown_or_unproven']} 项。另有 {metrics['no_alert_without_ok']} 项只见零告警，未计入执行分子。",
             f"- 漏检 {_ratio(metrics['missed'])}，交叉命中 {metrics['cross_matches']}。"
             f"正常对照观测到的误报 {_ratio(metrics['false_alarms'])}，限定有对象执行证据时为 "
             f"{_ratio(metrics['verified_false_alarms'])}，未计分例外 {metrics['exceptions_not_scored']}。",
             f"- 目标证据冲突 {metrics['evidence_conflicts']} 项。报告以原始评测与逐项证据交叉核对。",
             f"- 待核标注 {metrics['queries']}，未匹配发现 {metrics['unexplained_findings']}，均单列。",
             '- [输入与预期](inputs.json) · [原始评测](eval.json) · [运行条件和耗时](run.json) · [可比结果](summary.json)', '',
             '| 样本 | 检查项 | 对象 | 预期 | 入口结果 | 标注对照 | 原始证据 |',
             '|---|---|---|---|---|---|---|']
    for r in report['rows']:
        links = ' · '.join(f'[{i}]({path})' for i, path in enumerate(r['evidence'], 1))
        cells = [r['case'], r['check'], r['object'], r['expected'], r['result'], r.get('match'), links]
        lines.append('| ' + ' | '.join(labels.get(x, x) or '—' for x in cells) + ' |')
    lines.extend(['', '## 证据对照', ''])
    for r in report['rows']:
        if r['area'] == 'oscillator':
            record = r.get('object_outcome')
            if record:
                pins = '、'.join(f'`{item}`' for item in record['evidence'])
                lines.append(f"- [{r['case']}]({r['evidence'][0]}) 的 {r['object']} 返回 "
                             f"`{record['state']}`。{pins}")
            else:
                lines.append(f"- {r['case']} 的 {r['object']} 缺少可核对的晶振记录，结果为 `{r['result']}`。")
        if r['case'] == 'led_mismatch':
            lines.append(f"- R1 标值 1 kΩ，型号 FRC0805J471 对应 470 Ω，差约 2.13 倍。"
                         f"严格标注要求报警，规则返回 `{r['result']}`。下方另测 3 倍边界。")
        if r.get('unknown'):
            lines.append(f"- {r['object']} 的 `{r['check']}` 缺证原因为 `{'、'.join(r['unknown'])}`。")
        if r['area'] == 'return_path':
            n = r['elements']
            excluded = '，入口明确排除铺铜' if 'pour_excluded' in r['ignored_codes'] else ''
            lines.append(f"- [{r['case']}]({r['evidence'][0]}) 有 {n['pads']} 个焊盘、"
                         f"{n['tracks']} 条走线、{n['pours']} 条铺铜记录{excluded}，返回 `{r['result']}`。")
    lines.extend(['', '## 读数边界', '',
                  '- `NOT_RUN` 表示评测没有运行这条规则。`NO_OBJECT_EVIDENCE` 表示没有该对象的充分记录。两者均不计为已查。',
                  '- 晶振 `OK` 只说明识别到对应的对地电容，不验证电容值、晶振选型或振荡性能。',
                  '- `NO_ALERT` 只表示未报警。`OK` 为该规则自身的判定，仍须对照独立预期。',
                  '- `UNKNOWN` 是证据不足。`NOT_PROVEN` 只说明当前路径入口未能证明连接，不能据此判为断路。',
                  '- `NOT_EXERCISED` 表示缺少适用样本，未计入已知分母。执行比例只覆盖清单中的指定对象。',
                  '- `POUR` 与 `POURED` 分别记录同一区域的定义和填充。两条记录对应一处铺铜。',
                  '', '## R1 阈值诊断', '', '仅变更 R1 标值，不加入误报和漏报分母。', ''])
    for b in report['boundary']:
        lines.append(f"- [{b['value']}]({b['report']})　目标报警数 {b['alerts']}")
    return '\n'.join(lines) + '\n'


def run(out: Path) -> dict:
    from tools.review_quality_068_pcb import write_pcb_cases

    out.mkdir(parents=True, exist_ok=False)
    raw = out / 'inputs'
    files = write_cases(raw)
    pcbs = write_pcb_cases(raw / 'pcb')
    boundary = ['1409R', '1410R']
    for value in boundary:
        test = netlist(_one_case('led_matched'))
        test['components']['R1']['props']['Value'] = value
        write_json(raw / f'{value}.enet', test)

    # The CLI needs the actual source path. Only normalize that path for comparison.
    inputs = {}
    for path in sorted(raw.rglob('*')):
        if not path.is_file():
            continue
        if path in files:
            data = json.loads(path.read_bytes())
            data['source'] = Path(data['source']).name
            digest = _digest(data)
        else:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
        inputs[path.relative_to(raw).as_posix()] = digest
    manifest = {'split': 'dev', 'inputDigests': inputs,
                'expectations': [vars(c) for c in CASES], 'pcb': ['trace', 'pour', 'missing'],
                'diagnosticOnly': boundary}
    write_json(out / 'inputs.json', manifest)
    runs = []

    def call(name: str, args: list[str], allowed=(0,)) -> tuple[int, str]:
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            start = time.perf_counter()
            rc = cli(args)
            elapsed = time.perf_counter() - start
        runs.append({'args': args, 'exit': rc, 'seconds': elapsed})
        (out / f'{name}.log').write_text(stream.getvalue(), encoding='utf-8')
        if rc not in allowed:
            raise ValueError(f'{name} failed, exit {rc}')
        return rc, stream.getvalue()

    with capture_outcomes('xtal-load-caps') as captured:
        call('eval', ['review-eval', '--annotations', *map(str, files), '--split', 'dev',
                      '--json', str(out / 'eval.json')])
    evaluation = json.loads((out / 'eval.json').read_bytes())
    boards = evaluation['boards']
    if evaluation['split'] != 'dev' or len(boards) != len(CASES):
        raise ValueError('Unexpected evaluation population')

    def review(name: str) -> dict:
        result = out / f'{name}.report.json'
        call(name, ['review', str(raw / f'{name}.enet'), '--json', str(result)], (0, 1))
        return json.loads(result.read_bytes())

    rows = []
    for c in CASES:
        board = _one(boards, board=c.name)
        if len(board['rules']) != evaluation['provenance']['rule_count']:
            raise ValueError(f'Incomplete rule metrics for {c.name}')
        records = None
        if c.family == 'oscillator':
            records = [r for r in captured if r['board'] == c.name]
            write_json(out / (c.name + '.outcomes.json'), {
                'schema': '068Q1b.outcomes/1', 'board': c.name, 'rule_id': c.rule,
                'source_sha256': inputs[c.name + '.enet'], 'rows': records,
            })
        rows.append(schematic_row(c, board, review(c.name), records))
    rows.extend(_context_rows(_one(boards, board='osc_grounded')))
    diagnostic = []
    for value in boundary:
        alerts = [f for f in review(value)['findings']
                  if f['rule_id'] == 'param-value-mpn-match' and 'R1' in f['refs']]
        diagnostic.append({'value': value, 'alerts': len(alerts), 'report': f'{value}.report.json'})
    for name in ('trace', 'pour', 'missing'):
        code, text = call(name, ['pcb', 'net-path', str(pcbs[name]), '--from', 'J1.1',
                                 '--to', 'J2.1'], (0, 2, 3))
        path_data = json.loads(text)
        write_json(out / f'{name}.path.json', path_data)
        rows.append(_pcb_row(name, path_data, code))
    result = {'schema': '068Q1b/1', 'inputs': _digest(manifest), 'split': 'dev',
              'provenance': evaluation['provenance'], 'rows': rows,
              'metrics': score(rows), 'boundary': diagnostic}
    write_json(out / 'run.json', {'python': sys.version, 'system': platform.platform(),
               'runner': 'boardwise.cli.main', 'calls': runs,
               'cliSeconds': sum(r['seconds'] for r in runs), 'tokens': None,
               'manualChecks': None, 'missingReason': 'Local CLI does not measure these costs.'})
    write_json(out / 'summary.json', result)
    (out / 'report.md').write_text(render(result), encoding='utf-8')
    return result


def _one_case(name: str) -> Case:
    return next(c for c in CASES if c.name == name)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True, help='Unused output directory')
    parser.add_argument('--compare', type=Path, help='Previous summary.json')
    args = parser.parse_args()
    result = run(args.out)
    print(args.out / 'report.md', result['metrics'])
    if args.compare:
        old = json.loads(args.compare.read_bytes())
        if old != result:
            import difflib
            def lines(data):
                return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True).splitlines()
            diff = difflib.unified_diff(lines(old), lines(result), fromfile='before', tofile='after', lineterm='')
            (args.out / 'delta.diff').write_text('\n'.join(diff) + '\n', encoding='utf-8')
            print('Differences:', args.out / 'delta.diff')
            return 1
        print('Comparable evidence identical')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
