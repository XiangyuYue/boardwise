"""Evaluate the 068Q1e synthetic rectangular pad controls in a new directory.

The production measurement selects the pair. Only these unrotated rectangular
lands support the extra coordinate witness. No product approval is supplied.
"""

from __future__ import annotations

import argparse
import contextlib
import difflib
import hashlib
import io
import json
import math
import sys
import time
from collections import Counter
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

from boardwise import __version__
from boardwise.cli import main as cli
from boardwise.core import reviewmath
from boardwise.core.designintent import DesignIntent, IntentRail
from boardwise.core.geometry import MIL_TO_MM
from boardwise.core.measure import net_clearance, pad_corners
from boardwise.engines import review_eval
from boardwise.engines.pcbreview import read_safety_board
from boardwise.rules.pcb.base import PcbReviewContext
from boardwise.rules.pcb.ipc import VoltageSpacing
from tools.review_quality_068 import _digest
from tools.review_quality_068_cases import write_json
from tools.review_quality_068_spacing_cases import CASES, write_cases


CLAUSE = '7.2 [工作电压 ≤ 24 V，污染等级 2，基本绝缘，海拔 ≤ 2000 m] 同层铜间距 ≥ 0.127 mm'
SOURCE = '068Q1e 合成开发表 · 独立同层几何对照 · 非产品判据'
NETS = ('HV', 'LV')
FACTS = dict(workingVoltageV=19, pollutionDegree=2, insulationType='基本绝缘', altitudeM=1000)


def _review(*args) -> tuple[int, dict]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli(['review', *map(str, args)])
    if not out.getvalue():
        raise ValueError(f'review returned {code} for {args!r}: {err.getvalue()}')
    return code, json.loads(out.getvalue())


def _pad(pad) -> dict:
    return dict(component=pad.component, pin=pad.pin_number, net=pad.net,
                layers=pad.effective_layer_ids, shape=pad.shape, angle=pad.angle,
                hole=pad.has_hole, center=[pad.x, pad.y], size=[pad.width, pad.height],
                corners=[[p.x, p.y] for p in pad_corners(pad)])


def _capture(archive: Path, source: Path) -> dict:
    spec = json.loads(archive.with_suffix('.json').read_bytes())
    title, _, board = read_safety_board(archive)
    measured = {}
    for key in ('projection', 'same'):
        result = net_clearance(board, *NETS, same_layer_only=key == 'same')
        measured[key] = asdict(result) if result is not None else None

    rails = [IntentRail(net=net, slots={'voltage': f"{spec['rails'][net]}V"}
                        if net in spec['rails'] else {}) for net in NETS]
    ctx = PcbReviewContext(board=board, board_title=title, model=None,
                           intent=DesignIntent(rails=rails, signals=[]), module_of={})
    findings = [asdict(f) for f in VoltageSpacing().check(ctx)]

    # Preview the candidate only. No signature, confirmation, plan or board here.
    choice = archive.with_suffix('.selection.json')
    item = dict(id='P1L1', risk='同层铜边间距不足', appliesWhen='仅本批合成板',
                groupA=['HV'], groupB=['LV'], conditions=spec['conditions'])
    selection = dict(schema='boardwise.safetySelection/1', document='068Q1e 合成开发条件',
                     revision='dev1', sourceSha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                     items=[item])
    write_json(choice, selection)
    preview_exit, preview = _review('--safety-source', source, '--safety-plan', choice)

    # Separate, predeclared synthetic gap query. Never run it with missing facts.
    screen_exit = screen = None
    if (preview_exit == 3 and preview['schema'] == 'boardwise.safetyProposal/1'
            and spec['conditions'] == FACTS and not preview.get('questions')):
        table = archive.with_suffix('.gap.json')
        write_json(table, dict(schema='boardwise.safetyGap/1', source=SOURCE,
                               groupA=['HV'], groupB=['LV'], minimumMm=0.127))
        screen_exit, screen = _review(archive, '--safety-gap', table)
    return dict(**measured, spec=spec, findings=findings, pads=[_pad(p) for p in board.pads],
                other_copper=sum(map(len, (board.tracks, board.vias, board.pours, board.arcs))),
                preview_exit=preview_exit, preview=preview, screen_exit=screen_exit, screen=screen)


def _axis(a: list[float], b: list[float]) -> tuple[float, float]:
    """Closest coordinates on one axis. Choose the midpoint of any shared span."""
    if max(a) < min(b):
        return max(a), min(b)
    if max(b) < min(a):
        return min(a), max(b)
    mid = (max(min(a), min(b)) + min(max(a), max(b))) / 2
    return mid, mid


def _resolve(pads: list[dict], result: dict, side: str) -> dict | None:
    detail = result[f'element_{side}_detail']
    matches = [p for p in pads if (p['component'], p['pin']) == (detail.get('component'), detail.get('pin'))]
    if len(matches) != 1:
        return None
    pad = matches[0]
    if (detail.get('kind') != 'pad' or result[f'component_{side}'] != pad['component']
            or pad['net'] != result[f'net_{side}'] or pad['layers'] != detail['layers']
            or pad['layers'] not in ([1], [2]) or pad['shape'] != 'RECT'
            or pad['hole'] or pad['angle'] != 0 or pad['size'] != [60, 60]):
        return None
    x, y = pad['center']
    corners = sorted([[x + dx, y + dy] for dx in (-30, 30) for dy in (-30, 30)])
    if not all(math.isfinite(v) for v in (x, y)) or sorted(pad['corners']) != corners:
        return None
    return pad


def _locate(raw: dict, mode: str) -> dict | None:
    result = raw[mode]
    if (not result or raw['other_copper'] or len(raw['pads']) != 4
            or (result['net_a'], result['net_b']) != NETS):
        return None
    a, b = (_resolve(raw['pads'], result, s) for s in 'ab')
    if not a or not b:
        return None
    shared = sorted(set(a['layers']) & set(b['layers']))
    if shared != result['shared_layer_ids'] or (mode == 'same' and not shared):
        return None
    axes = [_axis([v[i] for v in a['corners']], [v[i] for v in b['corners']]) for i in (0, 1)]
    points = [list(point) for point in zip(*axes)]
    # Require an edge on each side. Do not invent edge witnesses for an area overlap.
    for pad, point in zip((a, b), points):
        if max(abs(c - v) for c, v in zip(pad['center'], point)) != 30:
            return None
    mil = result['distance']
    if (not math.isclose(math.dist(*points), mil, abs_tol=1e-9)
            or result['overlapping'] != (bool(shared) and mil == 0)):
        return None
    return dict(pair=[f"{p['component']}.{p['pin']}" for p in (a, b)], points=points,
                layers=[a['layers'], b['layers']], shared=shared, overlap=result['overlapping'],
                mil=mil, mm=float(Decimal(str(mil)) * Decimal(str(MIL_TO_MM))))


# Independent annotations for this development set only. The algorithm above
# never consumes an expected pair, a case name, or the comparison outcome.
# name -> same-layer pair ID, gap in mil, layer, IPC observation, synthetic screen
EXPECT = {
    'nominal': ('13', 2, 1, 'WARN', 'fail'),
    'moved': ('24', 8, 1, 'silent', 'pass'),
    'moved_tight': ('24', 3, 1, 'WARN', 'fail'),
    'ipc_equal': ('13', 4, 1, 'silent', 'fail'),
    'diagonal': ('13', 5, 1, 'silent', 'pass'),
    'touch': ('13', 0, 1, 'WARN', 'fail'),
    'masked': ('24', 8, 1, 'silent', 'pass'),
    'cross_only': (None, None, None, 'silent', 'unknown'),
    'no_insulation': ('13', 2, 1, 'WARN', 'pending'),
    'no_voltage': ('13', 2, 1, 'INFO', 'fail'),
    'bottom_pair': ('13', 0, 2, 'WARN', 'fail'),
    'masked_tight': ('24', 3, 1, 'WARN', 'fail'),
}


def _ipc_matches(raw: dict, expected: str) -> bool:
    findings = raw['findings']
    if expected == 'silent':
        return not findings
    if len(findings) != 1:
        return False
    f = findings[0]
    target = f.get('target') or {}
    if f['rule_id'] != VoltageSpacing.id or f['severity'] != expected or not f['evidence']:
        return False
    if expected == 'INFO':
        return target.get('net_refs') == ['HV'] and target.get('measurement') is None
    reading, same = target.get('measurement') or {}, raw['same']
    if not same or target.get('net_refs') != list(NETS):
        return False
    fields = ('component_a', 'component_b', 'element_a', 'element_b', 'element_a_detail',
              'element_b_detail', 'shared_layer_ids')
    return (reading.get('kind') == 'clearance' and reading.get('unit') == 'mil'
            and reading.get('value') == same['distance'] and not reading.get('within_one_footprint')
            and all(reading.get(k) == same[k] for k in fields))


def _screen_matches(raw: dict, witness: dict | None, expected: str) -> bool:
    preview, screen = raw['preview'], raw['screen']
    item = preview['items'][0]
    evidence = item['evidence']
    if (raw['preview_exit'] != 3 or len(preview['items']) != 1 or item['id'] != 'P1L1'
            or item['groupA'] != ['HV'] or item['groupB'] != ['LV']
            or item['conditions'] != raw['spec']['conditions']
            or preview['sourceSha256'] != hashlib.sha256((CLAUSE + '\n').encode()).hexdigest()
            or evidence['quote'] != CLAUSE or evidence['minimumMm'] != 0.127
            or evidence['page'] != 1 or evidence['line'] != 1 or evidence['unit'] != 'mm'
            or preview['unresolved'] or preview['possibleConflicts'] or 'confirmation' in preview):
        return False
    if expected == 'pending':
        return (screen is None and raw['screen_exit'] is None and 'selectionSha256' not in preview
                and preview['schema'] == 'boardwise.safetyQuestions/1'
                and [(q['id'], q['field']) for q in preview['questions']] == [('P1L1', 'insulationType')])
    if (preview['schema'] != 'boardwise.safetyProposal/1' or not preview.get('selectionSha256')
            or preview.get('questions') or not screen or screen['minimumMm'] != 0.127
            or screen['scope'] != 'same-layer-copper-gap' or screen['source'] != SOURCE
            or len(screen['checks']) != 1 or raw['screen_exit'] != {'pass': 0, 'fail': 1, 'unknown': 3}[expected]
            or screen['summary'] != {k: int(k == expected) for k in ('pass', 'fail', 'unknown')}):
        return False
    check = screen['checks'][0]
    if (check['netA'], check['netB']) != NETS or check['status'] != expected:
        return False
    if expected == 'unknown':
        return (check['sharedLayerIds'] == [] and bool(check['reasons'])
                and all(check[k] is None for k in ('elementA', 'elementB', 'distanceMil', 'distanceMm')))
    return bool(witness and check['elementA'] == raw['same']['element_a']
                and check['elementB'] == raw['same']['element_b'] and check['sharedLayerIds'] == witness['shared']
                and check['distanceMil'] == witness['mil'] and check['distanceMm'] == witness['mm'])


def _matches(row: dict, raw: dict) -> bool:
    name = row['case']
    pair, mil, layer, ipc, status = EXPECT[name]
    conditions = FACTS.copy()
    rails = {'HV': 24, 'LV': 5}
    if name == 'no_insulation':
        del conditions['insulationType']
    if name == 'no_voltage':
        del rails['HV']
    if raw['spec'] != dict(rails=rails, conditions=conditions):
        return False
    missing = {'no_insulation': ['insulationType'], 'no_voltage': ['HV.voltage'],
               'cross_only': ['same_layer']}
    if row['gaps'] != missing.get(name, []):
        return False
    same = row['same']
    if pair is None:
        if raw['same'] is not None or same is not None:
            return False
    else:
        x = 30 if pair == '13' else 230
        points = [[30, 30], [34, 33]] if name == 'diagonal' else [[x, 0], [x + mil, 0]]
        if (not same or same['pair'] != [f'J{n}.1' for n in pair] or same['shared'] != [layer]
                or same['points'] != points or same['mil'] != mil):
            return False
    if name in ('masked', 'masked_tight', 'cross_only'):
        expected_projection = dict(pair=['J1.1', 'J3.1'], points=[[30, 0], [30, 0]],
                                   layers=[[1], [2]], shared=[], mil=0, mm=0, overlap=False)
    else:
        expected_projection = same
    return (row['projection'] == expected_projection and _ipc_matches(raw, ipc)
            and _screen_matches(raw, same, status))


def assess(name: str, raw: dict) -> dict:
    same, projection = _locate(raw, 'same'), _locate(raw, 'projection')
    gaps = [q['field'] for q in raw['preview'].get('questions', [])]
    gaps.extend(f'{net}.voltage' for net in NETS if net not in raw['spec']['rails'])
    if same is None:
        gaps.append('same_layer' if raw['same'] is None else 'same_witness')
    if projection is None:
        gaps.append('projection_witness')
    findings = raw['findings']
    screen = raw['screen']
    row = dict(case=name, evidence=f'{name}.json', same=same, projection=projection, gaps=gaps,
               ipc=findings[0]['severity'] if findings else 'silent',
               screen=screen['checks'][0]['status'] if screen else 'pending',
               screen_exit=raw['screen_exit'], preview=raw['preview']['schema'],
               ipc_targets=[f['target'] for f in findings])
    row['agrees'] = _matches(row, raw)
    return row


def _describe(witness: dict | None) -> tuple[str, str, str]:
    if not witness:
        return '无读数', '—', '—'
    pair = ' → '.join(f'{pin} L{layers[0]}' for pin, layers in zip(witness['pair'], witness['layers']))
    points = ' → '.join(f'({x:g}, {y:g})' for x, y in witness['points'])
    return pair, points, f"{witness['mil']:g} / {witness['mm']:.4f}"


def render(data: dict) -> str:
    labels = dict(nominal='基准', moved='移开 J3', moved_tight='再移近 J4', ipc_equal='IPC 边界',
                  diagonal='对角', touch='顶层接触', masked='J3 换层', cross_only='全异层',
                  no_insulation='缺绝缘类型', no_voltage='缺 HV 轨电压', bottom_pair='底层接触',
                  masked_tight='换层后移近 J4')
    m = data['metrics']
    lines = [
        '# 068Q1e · HV 与 LV 最近铜边定位', '',
        f"{m['matches']}/{m['controls']} 组与预期一致。{m['same_layer']} 组有同层读数，"
        f"{m['projected']} 组有平面投影读数。每组名称链接到原始输出。", '',
        '## 同层铜边', '',
        '测量接口选出双方焊盘。评估脚本从解析出的角点推导一对最近点，平行边取公共区间中点。'
        '仅覆盖四个无旋转、无孔、60 × 60 mil 的矩形贴片焊盘。坐标沿用板文件坐标系。', '',
        '| 样本 | HV → LV 与所在层 | 边上坐标（mil） | 间距（mil / mm） | 电压规则 | 合成筛查 | 对照 |',
        '|---|---|---|---|---|---|---|',
    ]
    for row in data['rows']:
        name = row['case']
        pair, points, gap = _describe(row['same'])
        lines.append(f"| [{labels[name]}]({row['evidence']}) | {pair} | {points} | {gap} | "
                     f"{row['ipc']} | {row['screen']} | {'一致' if row['agrees'] else '差异'} |")
    lines.extend([
        '', '电压规则 `pcb-voltage-spacing` 对已知的 24 V 与 5 V 轨采用 4 mil 下限。'
        '`silent` 仅表示规则未发出条目。独立的[合成条款](inputs/dev.txt)下限为 5 mil（0.127 mm），'
        '`pass` 和 `fail` 只表示该项二维同层读数是否达到这个下限。', '',
        '缺绝缘类型时，工况预览提出追问，保留几何读数并将筛查标为 `pending`。'
        '缺 HV 轨电压时，电压规则给出 `INFO`。合成工况单独给定 19 V 工作电压，仍可运行独立筛查。', '',
        '## 平面投影与输入', '',
        '异层投影距离为零不能证明同层接触。全异层样本没有可测同层对，筛查返回 `unknown`。', '',
        '| 样本 | 投影最近对 | 边上坐标（mil） | 间距（mil / mm） | 输入文件 |',
        '|---|---|---|---|---|',
    ])
    for row in data['rows']:
        name = row['case']
        pair, points, gap = _describe(row['projection'])
        files = [('板', 'epro2'), ('工况', 'json'), ('预览', 'selection.json')]
        if row['screen_exit'] is not None:
            files.append(('筛查', 'gap.json'))
        links = ' · '.join(f'[{title}](inputs/{name}.{suffix})' for title, suffix in files)
        lines.append(f'| {labels[name]} | {pair} | {points} | {gap} | {links} |')
    lines.extend([
        '', '本批仅用合成开发样本。工况预览未签署确认，筛查另用预设同层表。'
        '这些读数不能证明整机绝缘合格，也不能确定空气间隙或爬电距离。', '',
        '[机器摘要](summary.json) · [输入校验值](inputs.json) · [运行记录](run.json)', '',
    ])
    return '\n'.join(lines)


def run(out: Path) -> dict:
    if tuple(EXPECT) != CASES:
        raise ValueError('Spacing controls do not match the evaluation inventory')
    out.mkdir(parents=True, exist_ok=False)
    directory = out / 'inputs'
    write_cases(directory)
    source = directory / 'dev.txt'
    source.write_bytes((CLAUSE + '\n').encode())
    rows, timings = [], []
    for name in CASES:
        start = time.perf_counter()
        raw = _capture(directory / f'{name}.epro2', source)
        timings.append(dict(case=name, seconds=time.perf_counter() - start))
        write_json(out / f'{name}.json', raw)
        rows.append(assess(name, raw))
    inputs = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(directory.iterdir())}
    write_json(out / 'inputs.json', inputs)
    metrics = dict(controls=len(rows), matches=sum(r['agrees'] for r in rows),
                   projected=sum(bool(r['projection']) for r in rows),
                   same_layer=sum(bool(r['same']) for r in rows),
                   screen=dict(Counter(r['screen'] for r in rows)), ipc=dict(Counter(r['ipc'] for r in rows)))
    provenance = dict(tool=__version__, rulebody=review_eval.rulebody_fingerprint(),
                      ruleset=review_eval.ruleset_fingerprint([VoltageSpacing.id]),
                      backend=reviewmath.backend_mode(), syntheticMinimumMm=0.127)
    data = dict(schema='068Q1e/1', split='dev', inputs=_digest(inputs), provenance=provenance,
                rows=rows, metrics=metrics)
    write_json(out / 'run.json', dict(python=sys.version, cases=timings, tokens=None, manualChecks=None,
                                     runner='net_clearance + VoltageSpacing + safety preview and gap'))
    write_json(out / 'summary.json', data)
    (out / 'report.md').write_bytes(render(data).encode('utf8'))
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path, help='New output directory')
    parser.add_argument('--compare', type=Path, help='Previous 068Q1e summary.json')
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
