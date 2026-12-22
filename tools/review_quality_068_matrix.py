"""Index the five saved Q1 development runs. No production checks run here."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from collections import Counter
from pathlib import Path

from tools.review_quality_068_matrix_source import load_sources
from tools.review_quality_068_matrix_view import render


def _row(source, check, obj, result, basis, note, *, origin='entry', gaps=(), evidence=None,
         executed=True, **details):
    eligible = origin != 'scope'
    return dict(case=source['case'], check=check, object=obj, result=result, origin=origin,
                eligible=eligible, executed=executed, basis=basis, note=note,
                gaps=sorted(set(gaps)), evidence=evidence if evidence is not None else [source['evidence']],
                **details)


def _schematic(r):
    check, obj, result = r['check'], r['object'], r['result']
    case = r['case']
    if not r['eligible']:
        later = {'single_fault': 'Q1f', 'high_current': 'Q1d', 'insulation': 'Q1e'}[check]
        yield _row(r, check, obj, result, '原批无适用样本', f'{later} 另有对照，原分母不变',
                   origin='scope', executed=False, evidence=[])
        return
    gaps = list(r.get('unknown', []))
    if r.get('reason'):
        gaps.append(r['reason'])
    if case.startswith('mcu_'):
        basis = '合成器件库 · 规则引擎'
        if 'net' not in r:
            note = '缺型号，仅有器件级记录，不能定位引脚'
        else:
            note = r['net'] or '引脚悬空'
            if 'required_net' in r:
                note += '，要求 ' + r['required_net']
                if result == 'OK':
                    note += '，引脚由输入和约束复核'
            elif check == 'pwr-domain-vs-range':
                note += '，上限 4 V'
            if gaps:
                note += '，电压来源待核'
    elif check == 'pcb net-path':
        basis = 'GND · pcb net-path'
        note = {'trace': '可沿 track-bridge-1 追溯', 'pour': '仅铺铜，路径查询排除铺铜',
                'missing': '撤去铺铜后仍未证实连接'}[case]
        note += f"，铺铜记录 {r['elements']['pours']} 条"
        if result == 'NOT_PROVEN':
            gaps.append('pour_excluded' if case == 'pour' else 'no_copper_bridge')
    elif obj == 'U1':
        basis, note = 'review-eval · 上下文', '缺 U1 器件资料，保留该板原始缺口'
    elif obj == 'X1':
        basis = '评测时捕获规则对象记录'
        note = '双负载接地，外壳接地' if case == 'osc_grounded' else 'C2.2 悬空，X1.3 所在 OSC_OUT 缺负载'
    else:
        basis = 'review-eval · 单电阻对照'
        note = {'led_matched': 'R1 标值与型号均为 470 Ω',
                'led_mismatch': '已知漏检，1 kΩ 与 470 Ω 相差约 2.13 倍，未达 3 倍阈值',
                'led_no_mpn': '缺 R1 型号，阻值对应关系待核'}[case]
    severity = r.get('severity') or ' '.join(r.get('alerted_severity', []))
    yield _row(r, check, obj, result, basis, note, gaps=gaps, evidence=r['evidence'],
               executed=result not in ('NO_ALERT', 'NO_OBJECT_EVIDENCE'),
               expected=r['expected'], match=r.get('match'), severity=severity)


def _power(r):
    cond = r['conditions']
    for role in ('supply', 'sense', 'return'):
        result = r['verdicts'][role]
        tracks = [w for w in r['witnesses'][role] if w['kind'] == 'track']
        note = ' → '.join(f"{t['id']} ({t['width']:g} mil)" for t in tracks)
        yield _row(r, role, ' → '.join(cond[role]), result, '声明端点 · pcb net-path',
                   note or '铜连接未证实，需核对该路径', gaps=[] if result == 'CONNECTED' else [role],
                   exit=r['exits'][role])
    loop, dc = r['loop'], r['dc']
    main = '供电及回流'
    note = (f"{loop['width_mil']:g} mil · {', '.join(loop['narrowest'])}" if loop else '主回路证据不完整')
    yield _row(r, 'neck', main, 'located' if loop else 'unknown', '声明角色 · 排除空载支路',
               note, origin='evaluation', gaps=[g for g in r['gaps'] if g in ('supply', 'return')],
               narrowest=loop['narrowest'] if loop else [], width_mil=loop['width_mil'] if loop else None)
    loss = dc['loss_mw']
    note = f"{loss:.3f} mW · {cond['current_a']} A，{cond['copper_um']} μm" if loss is not None else '暂停估算'
    if dc['resistance_mohm'] is not None:
        note += f"，{dc['resistance_mohm']:.3f} mΩ"
    yield _row(r, 'loss', main, 'estimated' if loss is not None else 'unknown', '20 °C · 串联线段',
               note, origin='evaluation', gaps=r['gaps'], dc=dc)


def _spacing(r):
    for key in ('same', 'projection'):
        pair = r[key]
        obj, note = 'HV ↔ LV', '全异层，无同层读数'
        if pair:
            layers = ['/'.join(map(str, side)) for side in pair['layers']]
            obj = ' ↔ '.join(f'{pad} L{layer}' for pad, layer in zip(pair['pair'], layers, strict=True))
            note = f"{pair['mil']:g} mil，评估推导坐标 " + ' ↔ '.join(f'({x:g}, {y:g})' for x, y in pair['points'])
        yield _row(r, key, obj, 'located' if pair else 'unknown', 'HV 与 LV · net_clearance',
                   note, gaps=[] if pair else ['same_layer'], distance_mil=pair['mil'] if pair else None,
                   derived_points_mil=pair['points'] if pair else None)
    status = r['screen']
    screen_note = {'pending': '预览缺绝缘类型，未调用筛查', 'unknown': '已调用，无同层读数',
                   'pass': '达到合成同层下限', 'fail': '低于合成同层下限'}
    yield _row(r, 'screen', 'HV ↔ LV', status, '合成下限 5 mil · safety-gap', screen_note[status],
               gaps=[g for g in r['gaps'] if g in ('insulationType', 'same_layer')],
               executed=r['screen_exit'] is not None, exit=r['screen_exit'])
    ipc = r['ipc']
    yield _row(r, 'ipc', 'HV ↔ LV', ipc, 'pcb-voltage-spacing',
               {'silent': '规则无条目，无法据此判定通过', 'INFO': 'HV 轨电压待补',
                'WARN': '低于已知电压对应的 4 mil 下限'}[ipc],
               gaps=[g for g in r['gaps'] if g in ('HV.voltage', 'same_layer')])


def _route(reading):
    if not reading['nets']:
        return '原无通路' if reading['status'] == 'absent' else '缺引脚'
    if not reading['steps']:
        return '同网'
    return ('可能经 ' if reading['status'] == 'unknown' else '') + ' → '.join(
        f"{s['enter']}→{s['leave']}" for s in reading['steps'])


def _protection(r):
    for pin, load in r['loads'].items():
        query = r['relations'][pin]
        relation = query['refusal'] or query['relation']
        yield _row(r, 'relation', pin, relation, 'J1.1 起点 · review-net',
                   {'none': '未列直接关系，跨器件通路另查', 'same-net': '起点与目标同网',
                    'unknown-pin': '缺目标引脚，查询拒答'}[relation],
                   gaps=[] if query['ok'] else [pin], exit=query['exit'])
        before = load['before']
        faults = load['faults']
        opened = faults['F1']['after']
        note = f"初始路径为{_route(before)}，F1 开路后" + ('无通路' if opened['status'] == 'absent' else _route(opened))
        yield _row(r, 'coverage', pin, load['coverage'], 'J1.1 起点 · F1 保护角色', note,
                   origin='evaluation', gaps=load['gaps'], before=before['status'], after=opened['status'])
        for part, fault in faults.items():
            after = fault['after']
            gaps = before['gaps'] + after['gaps'] if fault['impact'] == 'unknown' else []
            yield _row(r, 'open:' + part, pin, fault['impact'], 'J1.1 起点 · 仅断开 ' + part,
                       f"{before['status']} → {after['status']}", origin='evaluation', gaps=gaps,
                       before=before['status'], after=after['status'])


def _counts(rows):
    return dict(eligible=sum(r['eligible'] for r in rows), executed=sum(r['executed'] for r in rows),
                not_executed=sum(r['eligible'] and not r['executed'] for r in rows),
                gaps=sum(bool(r['gaps']) for r in rows), results=dict(Counter(r['result'] for r in rows)))


def build(sources):
    batches = {}
    for key, convert in zip('bcdef', (_schematic, _schematic, _power, _spacing, _protection), strict=True):
        src = sources[key]
        rows = []
        for index, original in enumerate(src['rows']):
            for row in convert(original):
                row['source_row'] = index
                rows.append(row)
        if len({(r['case'], r['check'], r['object']) for r in rows}) != len(rows):
            raise ValueError(f'Q1{key} duplicate check and object')
        counts = {check: _counts([r for r in rows if r['check'] == check])
                  for check in dict.fromkeys(r['check'] for r in rows)}
        batches[key] = dict(source=f'068q1{key}/run-1', schema=src['schema'], inputs=src['inputs'],
                            provenance=src.get('provenance', {'tool': src.get('tool')}),
                            metrics=src['metrics'], counts=counts, rows=rows)
    return dict(schema='068Q1g/1', split='dev', batches=batches)


def run(root: Path, out: Path) -> dict:
    if out.exists():
        raise FileExistsError(out)
    data = build(load_sources(root))
    for batch in data['batches'].values():
        directory = root / batch['source']
        batch['summary_sha256'] = hashlib.sha256((directory / 'summary.json').read_bytes()).hexdigest()
        for filename in ['inputs.json', 'report.md', *(f for r in batch['rows'] for f in r['evidence'])]:
            if Path(filename).name != filename or not (directory / filename).is_file():
                raise ValueError(f'Invalid evidence link {directory / filename}')
    relative = Path(os.path.relpath(root, out)).as_posix()
    markdown, html = render(data, relative)
    out.mkdir(parents=True, exist_ok=False)
    for file, text in [('summary.json', json.dumps(data, ensure_ascii=False, indent=2) + '\n'),
                       ('report.md', markdown), ('report.html', html)]:
        (out / file).write_bytes(text.encode('utf8'))
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('outputs/review'))
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--compare', type=Path)
    args = parser.parse_args()
    data = run(args.root, args.out)
    print(args.out / 'report.html', {k: len(b['rows']) for k, b in data['batches'].items()})
    if args.compare:
        old = json.loads(args.compare.read_bytes())
        if old != data:
            print('Matrix changed, compare summary.json with', args.compare)
            return 1
        print('Comparable evidence identical')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
