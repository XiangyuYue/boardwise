"""068Q1d development controls for explicitly declared series copper paths.

Run with python -m tools.review_quality_068_power --out NEW_DIRECTORY.
Only the generated five-track fixture is in scope. A copper witness alone
cannot establish a unique route, load sharing, or the current on a tap.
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
from dataclasses import asdict
from pathlib import Path

from boardwise import __version__
from boardwise.cli import main as cli
from boardwise.core import reviewmath
from boardwise.core.designintent import DesignIntent, IntentSignal
from boardwise.engines import review_eval
from boardwise.engines.pcbreview import review_units
from boardwise.rules.pcb.base import PcbReviewContext
from boardwise.rules.pcb.ipc import TrackAmpacity
from tools.review_quality_068 import _digest
from tools.review_quality_068_cases import write_json
from tools.review_quality_068_power_cases import CASES, write_cases


# Independent fixture contract. The calculation below never reads case labels.
ENDPOINTS = {'supply': ['J1.1', 'J2.1'], 'sense': ['J1.1', 'TP1.1'], 'return': ['J3.1', 'J4.1']}
PADS = {'J1.1': (0, 0, 'VBUS'), 'J2.1': (1200, 0, 'VBUS'), 'TP1.1': (400, 400, 'VBUS'),
        'J3.1': (1200, -500, 'GND'), 'J4.1': (0, -500, 'GND')}
ROUTES = {'supply': ['feed-in', 'feed-neck', 'feed-out'],
          'sense': ['feed-in', 'sense-tap'], 'return': ['return']}
JOINTS = {'supply': [[400, 0], [800, 0]], 'sense': [[400, 0]], 'return': []}
BOARD = dict(pads=5, tracks=5, vias=0, pours=0, arcs=0, arcRecordsUnconsumed=0,
             netlessTracks=0, netlessVias=0)
RHO_20 = 1.724e-8  # assumed Ω·m at 20 °C


def _positive(value) -> bool:
    return type(value) in (int, float) and 0 < value < math.inf


def _capture(source: Path) -> dict:
    conditions = json.loads(source.with_suffix('.json').read_bytes())
    paths, exits = {}, {}
    for role in ENDPOINTS:
        start, stop = conditions[role]
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            exits[role] = cli(['pcb', 'net-path', str(source), '--from', start, '--to', stop])
        paths[role] = json.loads(stream.getvalue())

    # Use the same reader as pcb net-path. Current applies to both named legs.
    (unit,) = review_units(source)
    title, _, read_board, _ = unit
    board = read_board()
    pads = {f'{p.component}.{p.pin_number}': dict(x=p.x, y=p.y, net=p.net,
                                                layers=p.effective_layer_ids, size=[p.width, p.height])
            for p in board.pads}
    amps = conditions.get('current_a')
    signals = [IntentSignal(net=n, slots={'range': f'{amps}A'})
               for n in ('VBUS', 'GND') if _positive(amps)]
    ctx = PcbReviewContext(board=board, board_title=title, model=None,
                           intent=DesignIntent(signals=signals, rails=[]), module_of={})
    findings = [asdict(f) for f in TrackAmpacity().check(ctx)]
    return dict(conditions=conditions, paths=paths, exits=exits, pads=pads, findings=findings)


def _supported(raw: dict, role: str) -> bool:
    """Validate query identity and inventory for both positive and negative results."""
    start, stop = ENDPOINTS[role]
    path = raw['paths'][role]
    net = PADS[start][2]
    coverage = path['coverage']
    count = (2, 1) if role == 'return' else (3, 4)
    for key, endpoint in [('from', start), ('to', stop)]:
        pad = path['query'][key]
        if (f"{pad.get('ref')}.{pad.get('pad')}" != endpoint or pad.get('net') != net
                or pad.get('shape') != 'RECT' or pad.get('layers') != [1]):
            return False
    return (raw['conditions'].get(role) == [start, stop]
            and path['errors'] == [] and path['unknown'] == [] and path['viaCount'] == 0
            and all(i['code'] == 'non_copper_records_unconsumed' and i['types'] == {'META': 1}
                    for i in path['ignored'])
            and coverage['board'] == BOARD and coverage['net'] == net
            and coverage['graph']['excluded'] == 0 and coverage['copperLayers'] == [1, 2]
            and coverage['elements'] == dict(pads=count[0], tracks=count[1], vias=0, pours=0))


def _witness(raw: dict, role: str) -> list[dict] | None:
    """Require the complete ordered witness, including the centreline joints."""
    start, stop = ENDPOINTS[role]
    path = raw['paths'][role]
    if (raw['exits'][role] != 0 or path['verdict'] != 'CONNECTED' or not _supported(raw, role)):
        return None
    items = path['path']
    if ([e.get('id') for e in items] != [start, *ROUTES[role], stop]
            or path['hopCount'] != len(items) - 1
            or any(e['net'] != PADS[start][2] or e['layers'] != [1] for e in items)):
        return None
    for pad in [items[0], items[-1]]:
        if (pad['kind'] != 'pad' or pad['shape'] != 'RECT'
                or f"{pad['ref']}.{pad['pad']}" != pad['id']):
            return None
    points = [list(PADS[start][:2]), *JOINTS[role], list(PADS[stop][:2])]
    tracks = items[1:-1]
    for line, a, b in zip(tracks, points[:-1], points[1:], strict=True):
        if (line['kind'] != 'track' or line['start'] != a or line['end'] != b
                or not _positive(line['width']) or line['width'] > 100):
            return None
    return tracks


def _measure(raw: dict) -> tuple[dict | None, dict | None, list[str]]:
    legs = {role: _witness(raw, role) for role in ENDPOINTS}
    gaps = [role for role, lines in legs.items() if not lines]
    expected_pads = {ref: dict(x=x, y=y, net=n, layers=[1], size=[60, 60])
                     for ref, (x, y, n) in PADS.items()}
    if raw['pads'] != expected_pads:
        gaps.append('pads')
    sense = raw['conditions'].get('sense_current_a')
    if type(sense) not in (int, float) or sense != 0:
        gaps.append('sense_current_a')
    tap = legs['sense'][-1] if legs['sense'] else None
    branch = dict(id=tap['id'], width_mil=tap['width']) if tap else None
    if gaps:
        return None, branch, gaps
    # J1 to the junction belongs to both witnesses. Count it once under load.
    if legs['supply'][0] != legs['sense'][0]:
        return None, None, ['shared_track']
    segments = [dict(t, length_mil=math.dist(t['start'], t['end']))
                for t in legs['supply'] + legs['return']]
    width = min(t['width'] for t in segments)
    narrowest = [t['id'] for t in segments if t['width'] == width]
    return dict(width_mil=width, narrowest=narrowest, segments=segments), branch, []


def _dc(loop: dict | None, conditions: dict, gaps: list[str]) -> dict:
    result = dict(resistance_mohm=None, drop_mv=None, loss_mw=None)
    for field in ('current_a', 'copper_um'):
        if not _positive(conditions.get(field)):
            gaps.append(field)
    if loop is None or 'copper_um' in gaps:
        return result
    # L/W is dimensionless. Never substitute the IPC rule's reference foil.
    squares = math.fsum(s['length_mil'] / s['width'] for s in loop['segments'])
    resistance = RHO_20 * squares * 1e9 / conditions['copper_um']
    if not _positive(resistance):
        gaps.append('resistance_range')
        return result
    result['resistance_mohm'] = resistance
    if 'current_a' not in gaps:
        amps = conditions['current_a']
        drop = amps * resistance
        loss = amps * drop
        if _positive(drop) and _positive(loss):
            result.update(drop_mv=drop, loss_mw=loss)
        else:
            gaps.append('current_range')
    return result


# One independent expected reading per control, including the two NOT_PROVEN legs.
# Expected DC values below are in mΩ and mW, derived from 27, 42 and 75 squares.
EXPECT = {
    'nominal': (None, None, 13.2994285714, 119.694857143),
    'thin_tap': (None, None, 13.2994285714, 119.694857143),
    'main_neck': ('feed-neck', None, 20.688, 186.192),
    'moved_neck': ('feed-out', None, 20.688, 186.192),
    'return_neck': ('return', None, 36.9428571429, 332.485714286),
    'no_current': (None, 'current_a', 13.2994285714, None),
    'no_thickness': (None, 'copper_um', None, None),
    'gap': (None, 'supply', None, None),
    'return_gap': (None, 'return', None, None),
}


def _matches(row: dict, raw: dict) -> bool:
    name = row['case']
    neck, gap, r, loss = EXPECT[name]
    conditions = dict(ENDPOINTS, sense_current_a=0, current_a=3, copper_um=35)
    if gap in ('current_a', 'copper_um'):
        del conditions[gap]
    if raw['conditions'] != conditions or row['gaps'] != ([gap] if gap else []):
        return False
    for role, path in raw['paths'].items():
        expected = ('NOT_PROVEN', 2) if gap == role else ('CONNECTED', 0)
        if (path['verdict'], raw['exits'][role]) != expected or not _supported(raw, role):
            return False
        if gap == role and (path['path'] or path['hopCount']):
            return False
    tap = 4 if name == 'thin_tap' else 8
    if row['tap'] != dict(id='sense-tap', width_mil=tap):
        return False
    findings = [('VBUS', 'INFO', tap)] if gap != 'current_a' else []
    if neck == 'return':
        findings.insert(0, ('GND', 'ERROR', 20))
    elif neck:
        findings.append(('VBUS', 'INFO', 20))
    if row['ampacity'] != [dict(rule='pcb-track-ampacity', nets=[net], severity=severity,
                                measurement=dict(kind='width', unit='mil', value=w, layer_ids=[1]))
                           for net, severity, w in findings]:
        return False
    if any(not f['evidence'] for f in raw['findings']):
        return False
    loop = row['loop']
    if gap in ENDPOINTS:
        if loop is not None:
            return False
    else:
        if not loop:
            return False
        if (loop['width_mil'] != (20 if neck else 80)
                or loop['narrowest'] != ([neck] if neck else ['feed-in', 'feed-neck', 'feed-out'])):
            return False
    for key, expected in [('resistance_mohm', r), ('loss_mw', loss), ('drop_mv', loss / 3 if loss else None)]:
        actual = row['dc'][key]
        if expected is None and actual is not None:
            return False
        if expected is not None and (actual is None or not math.isclose(actual, expected)):
            return False
    return True


def assess(name: str, raw: dict) -> dict:
    loop, tap, gaps = _measure(raw)
    dc = _dc(loop, raw['conditions'], gaps)
    ampacity = [dict(rule=f['rule_id'], severity=f['severity'], nets=f['target']['net_refs'],
                     measurement=f['target']['measurement']) for f in raw['findings']]
    row = dict(case=name, evidence=f'{name}.json', conditions=raw['conditions'],
               verdicts={k: v['verdict'] for k, v in raw['paths'].items()},
               witnesses={k: v['path'] for k, v in raw['paths'].items()},
               exits=raw['exits'], loop=loop, tap=tap, dc=dc, gaps=gaps, ampacity=ampacity)
    row['agrees'] = _matches(row, raw)
    return row


LABELS = {'nominal': '基准', 'thin_tap': '收窄采样支路', 'main_neck': '收窄供电中段',
          'moved_neck': '收窄负载端', 'return_neck': '收窄回流段', 'no_current': '撤去电流',
          'no_thickness': '撤去铜厚', 'gap': '供电留缺口', 'return_gap': '回流留缺口'}
GAPS = {'supply': '供电路径未证实', 'return': '回流路径未证实', 'sense': '采样路径未证实',
        'current_a': '需确认负载电流', 'copper_um': '需确认成品铜厚'}


def _value(number) -> str:
    return '—' if number is None else f'{number:.3f}'


def render(data: dict) -> str:
    m = data['metrics']
    lines = [
        '# 068Q1d · 大电流路径与铜颈', '',
        f"合成开发集共 {m['controls']} 组，{m['matches']} 组符合预期。"
        f"{m['queries']} 次路径查询中，{m['connected']} 次有铜连接证据，{m['not_proven']} 次未证实。"
        f"{m['located']} 组可定位最窄线段，{m['estimates']} 组可估算铜损，{m['withheld']} 组缺证。",
        '', '## 先核对主路与采样支路', '',
        '固定负载的供电路径为 J1.1 → J2.1，回流为 J3.1 → J4.1。'
        'J1.1 → TP1.1 是空载采样路径，分叉前的 `feed-in` 只计一次。'
        '角色来自各组工况文件。点击样本名可查三次原始查询、退出码、焊盘和载流规则证据。', '',
        '| 样本 | 采样线 mil | 主回路最窄 mil | 最窄线段（含并列） | 电阻 mΩ | 压降 mV | 铜损 mW | 缺口 |',
        '|---|---:|---:|---|---:|---:|---:|---|',
    ]
    for row in data['rows']:
        loop, tap, dc = row['loop'], row['tap'], row['dc']
        label = LABELS[row['case']] + ('' if row['agrees'] else ' ⚠ 与预期不符')
        gaps = '、'.join(GAPS.get(g, g) for g in row['gaps']) or '无'
        ids = '、'.join(loop['narrowest']) if loop else '—'
        lines.append(f"| [{label}]({row['evidence']}) | {tap['width_mil'] if tap else '—'} "
                     f"| {loop['width_mil'] if loop else '—'} | {ids} | {_value(dc['resistance_mohm'])} "
                     f"| {_value(dc['drop_mv'])} | {_value(dc['loss_mw'])} | {gaps} |")
    lines += ['', '## 定位与原规则读数', '',
              '坐标和宽度均为 mil。`pcb-track-ampacity` 按整网判断，采用其 IPC-2221 参考条件（1 oz、温升 10 °C）。'
              '宽主干旁的细线按宽度分组列入 INFO 待核。缺电流时规则没有可判定的载流对象。'
              '请对照路径复核承载电流的段，几何最窄本身不能判定过载。', '',
              '| 输入与工况 | 供电 / 采样 / 回流 | 最窄段所在网络、层及起止坐标 | 原规则的网络、级别与宽度 |',
              '|---|---|---|---|']
    for row in data['rows']:
        name, loop = row['case'], row['loop']
        locations = []
        if loop:
            for s in loop['segments']:
                if s['id'] in loop['narrowest']:
                    locations.append(f"{s['id']} · {s['net']} L{s['layers'][0]} {s['start']} → {s['end']}")
        findings = [f"{','.join(f['nets'])} {f['severity']} {f['measurement']['value']:g}"
                    for f in row['ampacity'] if f['measurement']]
        verdicts = ' / '.join(row['verdicts'][role] for role in ENDPOINTS)
        lines.append(f"| [{LABELS[name]}](inputs/{name}.epro2) · [工况](inputs/{name}.json) | {verdicts} "
                     f"| {'<br>'.join(locations) or '—'} | {'、'.join(findings) or '无读数'} |")
    lines += ['', '## 估计范围', '',
              '- 按 20 °C 铜电阻率 1.724 × 10⁻⁸ Ω·m，R = ρ Σ(长度 / 宽度) / 铜厚，压降为 IR，铜损为 I²R。'
              '基准声明 3 A 和 35 µm。缺电流只列可算的电阻，缺铜厚不引用载流规则默认值或 FR4 板厚。',
              '- 只计这张合成板的顶层直线段中心线，假定截面均匀、采样支路 0 A。'
              '未计焊盘扩散、接触、温升、公差、过孔、铺铜、并联分流、器件和板外连接。',
              '- `NOT_PROVEN` 表示现有铜证据不足，需核对缺失连接。无法据此判定开路或整板合格。'
              '表中横线表示没有可用的估计。', '',
              '[可比读数](summary.json) · [输入哈希](inputs.json) · [运行记录](run.json)', '']
    return '\n'.join(lines)


def run(out: Path) -> dict:
    if tuple(EXPECT) != CASES:
        raise ValueError('Power controls do not match the evaluation inventory')
    out.mkdir(parents=True, exist_ok=False)
    directory = out / 'inputs'
    write_cases(directory)
    inputs = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(directory.iterdir())}
    write_json(out / 'inputs.json', inputs)
    rows, timings = [], []
    for name in CASES:
        start = time.perf_counter()
        raw = _capture(directory / f'{name}.epro2')
        timings.append(dict(case=name, seconds=time.perf_counter() - start))
        write_json(out / f'{name}.json', raw)
        rows.append(assess(name, raw))
    results = [v for row in rows for v in row['verdicts'].values()]
    estimates = sum(r['dc']['loss_mw'] is not None for r in rows)
    metrics = dict(queries=len(results), connected=results.count('CONNECTED'),
                   not_proven=results.count('NOT_PROVEN'), located=sum(bool(r['loop']) for r in rows),
                   estimates=estimates, withheld=len(rows) - estimates,
                   matches=sum(r['agrees'] for r in rows), controls=len(rows))
    provenance = dict(tool=__version__, rulebody=review_eval.rulebody_fingerprint(),
                      ruleset=review_eval.ruleset_fingerprint([TrackAmpacity.id]),
                      backend=reviewmath.backend_mode(), rho_ohm_m=RHO_20, temperature_c=20)
    data = dict(schema='068Q1d/1', split='dev', inputs=_digest(inputs), provenance=provenance,
                rows=rows, metrics=metrics)
    write_json(out / 'run.json', dict(python=sys.version, cases=timings, tokens=None, manualChecks=None,
                                     runner='pcb net-path + TrackAmpacity, synthetic series fixture'))
    write_json(out / 'summary.json', data)
    (out / 'report.md').write_bytes(render(data).encode('utf8'))
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path, help='New output directory')
    parser.add_argument('--compare', type=Path, help='Previous 068Q1d summary.json')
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
