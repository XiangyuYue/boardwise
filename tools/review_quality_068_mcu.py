"""Run isolated 068Q1c controls with the production review and evaluation engines.

Use ``python -m tools.review_quality_068_mcu --out DIR``. No default shelf, CLI
registry, user design or previously generated annotation is modified or loaded.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path

from boardwise import __version__
from boardwise.core.annotations import load_annotations
from boardwise.core.parts import PartLibrary, load_parts
from boardwise.engines import review, review_eval
from boardwise.rules.facts import DomainVsRange, NcAndMustConnect, SupplyOnKnownDomain
from tools.review_quality_068 import _digest, _ratio, score
from tools.review_quality_068_cases import write_json
from tools.review_quality_068_mcu_cases import CASE_NAMES, DOMAIN, RANGE, REQUIRED, RULES, write_cases


def rules_for(library: PartLibrary) -> list:
    return [cls(library=library) for cls in (SupplyOnKnownDomain, DomainVsRange, NcAndMustConnect)]


def _index(items: list[dict], key: str = 'rule_id') -> dict[str, dict]:
    # Every case has just one U1, one supply pin and one required connection.
    result = {item[key]: item for item in items}
    if len(result) != len(items) or not set(result).issubset(RULES):
        raise ValueError(f'Duplicate or unexpected {key} in MCU control')
    return result


def _capture(path: Path, library: PartLibrary, rules: list) -> dict:
    annotation = load_annotations(path)
    items = annotation.items_for_split('dev')
    if (annotation.board != path.stem or Path(annotation.source) != path.with_suffix('.enet')
            or annotation.is_reviewed or len(items) != len(annotation.items)
            or [i.rule_hint for i in items] != list(RULES) or any(i.ref != 'U1' for i in items)):
        raise ValueError(f'Unexpected MCU development annotations in {path}')
    model = review_eval.load_board_model(annotation.source)
    part, = library.parts
    u1 = model.components['U1']
    if u1.mpn and u1.mpn != part.mpn:
        raise ValueError(f'Unexpected MCU identity on {path.stem}')
    # Preserve the actual input independently of the rule's own description.
    # In particular, an OK must-connect outcome has no evidence strings.
    facts = part.facts
    required, = facts['must_connect']
    supply, = facts['supply_pins']
    pins = {pin.number: pin.net or '' for pin in u1.pins}
    with review_eval.capture_outcomes(*RULES) as outcomes:
        evaluation = review_eval.evaluate_annotations(annotation, model, rules, split='dev')
    report = json.loads(review.render_json(review.check_rules(model, rules)))
    if (report['summary'] != evaluation.severity_counts or evaluation.excluded_holdout
            or evaluation.queries != sum(i.kind == 'query' for i in items)):
        raise ValueError(f'Inconsistent review and evaluation on {path.stem}')
    raw_eval = asdict(evaluation)
    raw_eval['source'] = 'inputs/' + path.with_suffix('.enet').name
    for unknown, original in zip(raw_eval['unknowns'], evaluation.unknowns, strict=True):
        unknown['reason'] = review_eval.unknown_reason_category(original)
    return dict(case=path.stem, items=[asdict(i) for i in items], mpn=u1.mpn, pins=pins,
                supply=supply if u1.mpn else None, required=required if u1.mpn else None,
                evaluation=raw_eval, outcomes=outcomes, report=report)


def _expected_object(raw: dict, rule: str) -> dict:
    if not raw['mpn']:
        return {'object': 'U1'}
    if rule == REQUIRED:
        pin = raw['required']['pin']
        return {'object': f'U1 pin{pin}', 'net': raw['pins'][pin], 'required_net': raw['required']['to']}
    pin, = raw['supply']['pins']
    return {'object': f'U1 pin{pin}', 'net': raw['pins'][pin]}


def _pin_evidence_matches(row: dict, outcome: dict) -> bool:
    if row['object'] == 'U1':
        return outcome['state'] == 'UNKNOWN' and not outcome['evidence']
    net, rule = row['net'], row['check']
    if rule == REQUIRED and outcome['state'] == 'OK':
        return net == row['required_net']
    text = f"{row['object']} @ {net or '(no net)'}"
    if rule in (DOMAIN, RANGE) and outcome['state'] != 'UNKNOWN':
        # Independent values for just the two named rails in the frozen inputs.
        volts = {'3V3': '3.3', '+5V': '5.0'}.get(net)
        if volts is None:
            return False
        if rule == DOMAIN:
            # This rule carries its voltage and source in the message only.
            if (f'at {volts} V' not in outcome['message']
                    or f'net name {net!r}' not in outcome['message']):
                return False
        else:
            text += f' = {volts} V'
    return outcome['evidence'] == [text]


def _alert_matches(row: dict, finding: dict, item: dict) -> bool:
    target = finding['target'] or {}
    if (finding['severity'] != item['severity'] or finding['refs'] != ['U1']
            or finding['evidence'] != row['pin_evidence'] or target.get('component_ref') != 'U1'
            or target.get('pin_refs') != [row['object'].removeprefix('U1 pin')]):
        return False
    if row['check'] == REQUIRED:
        return (target.get('expected_before') == row['net']
                and target.get('suggested_after') == row['required_net']
                and target.get('net_refs') == [n for n in (row['net'], row['required_net']) if n])
    return row['check'] == RANGE and row['net'] == '+5V'


def assess(raw: dict) -> list[dict]:
    """Require a pin match in addition to the historical ref-level metrics."""
    case = raw['case']
    oracle = _index(raw['items'], 'rule_hint')
    metrics = _index(raw['evaluation']['metrics'])
    unknowns = _index(raw['evaluation']['unknowns'])
    outcomes = _index(raw['outcomes'])
    findings = _index(raw['report']['findings'])
    if (case not in CASE_NAMES or raw['evaluation']['board'] != case or set(oracle) != set(RULES)
            or (set(outcomes) | set(findings) | set(unknowns)) - set(metrics)):
        raise ValueError(f'Inconsistent input or rule inventory on {case}')
    rows = []
    for rule in RULES:
        item, metric = oracle[rule], metrics.get(rule)
        outcome, finding = outcomes.get(rule), findings.get(rule)
        kind = item['kind']
        row = dict(case=case, check=rule, **_expected_object(raw, rule), expected=kind,
                   eligible=True, result='NOT_RUN' if metric is None else 'NO_OBJECT_EVIDENCE',
                   agrees=False, evidence=[f'{case}.json'],
                   match={'exception': 'undecided', 'defect': 'missed', 'query': 'excluded_query'}[kind])
        rows.append(row)
        if metric is None:
            continue
        row['unexplained'] = metric['fp_unexplained']
        if (metric['defects_hinted'] != int(kind == 'defect')
                or metric['exceptions_hinted'] != int(kind == 'exception')
                or metric['violations'] != int(finding is not None)):
            raise ValueError(f'Inconsistent annotation or finding counts for {case}/{rule}')
        if finding:
            row.update(severity=finding['severity'], target=finding['target'])
            if kind == 'exception':
                row['match'] = 'false_alarm'
        if not outcome:
            continue
        state = outcome['state']
        if (outcome['board'], outcome['board_index'], outcome['subject']) != (case, 0, row['object']):
            raise ValueError(f'Wrong board or subject for {case}/{rule}')
        counts = metric['outcome_counts'] or {}
        if (metric['outcome_pairs'] != 1 or counts.get(state) != 1 or sum(counts.values()) != 1
                or (state == 'UNKNOWN') != (rule in unknowns)):
            raise ValueError(f'Inconsistent outcome counts for {case}/{rule}')
        actual = 'ALERT' if state == 'VIOLATION' and finding else state
        row.update(result=actual, pin_evidence=outcome['evidence'])
        verified = _pin_evidence_matches(row, outcome) and (state == 'VIOLATION') == bool(finding)
        if state == 'UNKNOWN':
            unknown = unknowns[rule]
            row['reason'] = unknown['reason']
            verified &= (unknown['subject'] == row['object'] and bool(outcome['missing_fact'])
                         and unknown['missing_fact'] == outcome['missing_fact'])
        if kind == 'defect':
            if finding:
                verified &= metric['detected'] == 1 and _alert_matches(row, finding, item)
                row['match'] = 'detected' if verified else 'evidence_conflict'
                row['agrees'] = verified
        elif kind == 'exception':
            if not finding and state == 'OK' and verified:
                row.update(match='no_false_alarm', agrees=True)
        else:
            expected_reason = 'shelf-part-unknown' if case == 'mcu_no_mpn' else 'domain-unknown'
            row['agrees'] = verified and state == 'UNKNOWN' and row['reason'] == expected_reason
        if not verified and row['match'] != 'false_alarm':
            row['match'] = 'evidence_conflict'
    return rows


def render(data: dict) -> str:
    metrics = data['metrics']
    lines = ['# 068Q1c · 主控供电与必接脚', '',
             '仅评测虚构主控 BW-DEV-MCU 的三项规则。开发标注未经人工签核，未评测留出集或整板。', '',
             f"- 有执行记录 {_ratio(metrics['execution'])}，其中 {metrics['unknown_or_unproven']} 项缺证。"
             f"与预期不符 {sum(not row['agrees'] for row in data['rows'])} 项。",
             f"- 漏检 {_ratio(metrics['missed'])}，正常对照误报 {_ratio(metrics['false_alarms'])}，"
             f"未评分的正常对照 {metrics['exceptions_not_scored']} 项，待核标注 {metrics['queries']} 项单列。",
             '- [合成条件](inputs/synthetic-spec.md) · [独立器件库](inputs/synthetic-parts.json) · '
             '[输入摘要](inputs.json) · [可比结果](summary.json) · [运行记录](run.json)', '',
             '## 单项变化与实测', '',
             'U1.1 要同时核对电压来源和允许范围。U1.2 必须接 GND。点击样本可查看原始判定、告警及缺证理由。', '',
             '| 样本 | 相对正常样本的变化 | 供电域 | 电压范围 | 必接脚 | 与标注一致 | 输入 |',
             '|---|---|---|---|---|---|---|']
    changes = ['无', 'U1.1 → +5V', 'U1.1 → AUX', 'U1.2 → 3V3', 'U1.2 悬空', '移除 U1 型号']
    for name, change in zip(CASE_NAMES, changes, strict=True):
        rows = [r for r in data['rows'] if r['case'] == name]
        cells = [r.get('severity', r['result']) for r in rows]
        match = '是' if all(r['agrees'] for r in rows) else '**否**'
        links = f'[网表](inputs/{name}.enet) · [标注](inputs/{name}.json)'
        lines.append('| ' + ' | '.join([f'[{name}]({name}.json)', change, *cells, match, links]) + ' |')
    lines += ['', '## 分规则读数', '',
              '| 检查项 | 有执行记录 | 漏检 | 正常对照误报 | 待核标注 |',
              '|---|---|---|---|---|']
    for rule, counts in data['by_rule'].items():
        lines.append(f"| `{rule}` | {_ratio(counts['execution'])} | {_ratio(counts['missed'])} | "
                     f"{_ratio(counts['false_alarms'])} | {counts['queries']} |")
    lines += ['', '## 告警与资料缺口', '']
    for row in data['rows']:
        link = f"[{row['case']}]({row['case']}.json)"
        prefix = f"- {link} · `{row['object']}` · `{row['check']}`"
        if row.get('severity'):
            pins = '、'.join(row.get('pin_evidence', [])) or '缺少引脚证据'
            target = row.get('target') or {}
            after = target.get('suggested_after')
            detail = f'，要求接到 {after}' if after else ''
            lines.append(f"{prefix}　{row['severity']}，{pins}{detail}。")
        if row.get('reason'):
            reason = {'domain-unknown': 'AUX 缺电压来源', 'shelf-part-unknown': '缺型号，无法确定引脚约束'}
            lines.append(f"{prefix}　{reason.get(row['reason'], row['reason'])}。")
        if not row['agrees']:
            lines.append(f"{prefix}　**待复核**，预期 `{row['expected']}`，实际 `{row['result']}`，"
                         f"对照 `{row['match']}`。")
    lines += ['', '## 读数边界', '',
              '- 合成工作范围为 3.0 至 3.6 V，绝对上限为 4.0 V。供电域 OK 只说明电压可识别。',
              '- UNKNOWN 保留缺证原因。NOT_RUN 和 NO_OBJECT_EVIDENCE 不计入执行分子。',
              '- 单独出现 VIOLATION 表示异常判定缺少实际告警，按证据冲突处理，缺陷计入漏检。',
              '- 移除型号后只在 U1 层面报告缺证。目标引脚和网络按网表及器件资料核对。',
              '- 每个样本分别记录三个检查项。此处的分母与 068Q1b 独立，不能推断实际项目的检出率。', '']
    return '\n'.join(lines)


def run(out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=False)
    directory = out / 'inputs'
    annotations = write_cases(directory)
    if tuple(p.stem for p in annotations) != CASE_NAMES:
        raise ValueError('Incomplete MCU controls')
    inputs = {}
    for path in sorted(directory.iterdir()):
        if path in annotations:
            # Only the directory portion of the generated source path varies.
            doc = json.loads(path.read_bytes())
            doc['source'] = Path(doc['source']).name
            inputs[path.name] = _digest(doc)
        else:
            inputs[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    write_json(out / 'inputs.json', inputs)
    rules_library = load_parts(directory / 'synthetic-parts.json')
    rules = rules_for(rules_library)
    rows, timings = [], []
    for path in annotations:
        start = time.perf_counter()
        raw = _capture(path, rules_library, rules)
        timings.append(dict(case=path.stem, seconds=time.perf_counter() - start))
        write_json(out / f'{path.stem}.json', raw)
        rows.extend(assess(raw))
    provenance = dict(tool=__version__, rule_count=len(rules), rulebody=review_eval.rulebody_fingerprint(),
                      ruleset=review_eval.ruleset_fingerprint([r.id for r in rules]))
    by_rule = {rule: score([r for r in rows if r['check'] == rule]) for rule in RULES}
    data = dict(schema='068Q1c/1', split='dev', inputs=_digest(inputs), provenance=provenance,
                rows=rows, metrics=score(rows), by_rule=by_rule)
    write_json(out / 'run.json', dict(python=sys.version, cases=timings, tokens=None, manualChecks=None,
                                     runner='evaluate_annotations + check_rules, synthetic shelf'))
    write_json(out / 'summary.json', data)
    (out / 'report.md').write_bytes(render(data).encode('utf8'))
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path, help='New output directory')
    parser.add_argument('--compare', type=Path, help='Previous 068Q1c summary.json')
    args = parser.parse_args()
    data = run(args.out)
    print(args.out / 'report.md', data['metrics'])
    if args.compare:
        previous = json.loads(args.compare.read_bytes())
        if previous != data:
            def lines(result):
                return json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2).splitlines()
            diff = difflib.unified_diff(lines(previous), lines(data), 'before', 'after', lineterm='')
            (args.out / 'delta.diff').write_text('\n'.join(diff) + '\n', encoding='utf8')
            return 1
        print('Comparable evidence identical')
    return 0 if all(row['agrees'] for row in data['rows']) else 2


if __name__ == '__main__':
    raise SystemExit(main())
