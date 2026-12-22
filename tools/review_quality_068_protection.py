"""068Q1f development controls for declared DC feed paths and single opens.

Run with python -m tools.review_quality_068_protection --out NEW_DIR.
Only the generator's single-source, two-terminal fixture is in scope.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import sys
import time
from collections import Counter, deque
from pathlib import Path

from boardwise import __version__
from boardwise.commands.reviewnet import KIND_CONNECTION, answer_query
from boardwise.core.connectivity import pin_net
from boardwise.core.netlist import NetlistView
from boardwise.parsers.enet import parse_enet
from tools.review_quality_068 import _digest
from tools.review_quality_068_cases import write_json
from tools.review_quality_068_protection_cases import CASES, write_cases


FAULTS = ('F1', 'R1', 'R2', 'R3', 'R4', 'JP1')
ELEMENTS = (*FAULTS, 'C1')
LOADS = ('U1.1', 'U2.1')


def capture(path: Path) -> dict:
    spec = json.loads(path.with_suffix('.json').read_bytes())
    model = parse_enet(path)
    view = NetlistView.from_model(model)
    if (set(model.components) != {'J1', 'U1', 'U2', *ELEMENTS} or view.ambiguous_designators()
            or any(key != part.uid for key, part in model.components.items())):
        raise ValueError('Unexpected or ambiguous instance inventory')
    pins = {}
    for pin in view.pin_refs():
        net = pin_net(model, pin.designator, pin.number)
        if (pin.ref in pins or (net or '') != view.net_of(pin)
                or (net and pin not in view.members(net))):
            raise ValueError(f'Inconsistent pin evidence for {pin.ref}')
        pins[pin.ref] = net
    queries = {}
    for load in spec['loads']:
        body, code = answer_query(view, kind=KIND_CONNECTION, from_pin=spec['source'], to_pin=load)
        queries[load] = dict(exit=code, answer=body)
    return dict(spec=spec, pins=pins, unproven=sorted(view.unproven_nets), queries=queries,
                values={ref: part.value for ref, part in model.components.items()})


def _path(pins: dict, states: dict, source: str, target: str, opened: str | None,
          possible: bool) -> dict | None:
    """Breadth-first witness, preserving parallel branches and actual pin direction."""
    queue = deque([(source, [source], [])])
    seen = {source}
    while queue:
        net, nets, steps = queue.popleft()
        if net == target:
            unknown = any(step['state'] == 'unknown' for step in steps)
            return dict(status='unknown' if unknown else 'reachable', nets=nets, steps=steps)
        for ref in ELEMENTS:
            state = states.get(ref, 'unknown')
            if ref == opened or state == 'open' or (state != 'closed' and not possible):
                continue
            enter, leave = f'{ref}.1', f'{ref}.2'
            if pins[leave] == net:
                enter, leave = leave, enter
            dest = pins[leave]
            if pins[enter] != net or dest in seen:
                continue
            seen.add(dest)
            step = dict(ref=ref, enter=enter, leave=leave, state=state)
            queue.append((dest, [*nets, dest], [*steps, step]))
    return None


def _reading(raw: dict, load: str, opened: str | None = None) -> dict:
    spec, pins = raw['spec'], raw['pins']
    source, states = spec['source'], spec['states']
    needed = [source, load]
    for ref in ELEMENTS:
        if ref != opened and states.get(ref) != 'open':
            needed.extend((f'{ref}.1', f'{ref}.2'))
    gaps = [pin for pin in needed if not pins.get(pin) or pins[pin] in raw['unproven']]
    if gaps:
        return dict(status='unknown', nets=[], steps=[], gaps=gaps)
    # Reachability is monotone in the set of conducting edges. A known path
    # suffices. Absence requires exhausting even the possibly closed edges.
    for possible in (False, True):
        path = _path(pins, states, pins[source], pins[load], opened, possible)
        if path is not None:
            path['gaps'] = [f"states.{s['ref']}" for s in path['steps'] if s['state'] == 'unknown']
            return path
    return dict(status='absent', nets=[], steps=[], gaps=[])


def _impact(before: str, after: str) -> str:
    if before == 'absent':
        return 'absent'
    if before == 'unknown' or after == 'unknown':
        return 'unknown'
    return 'lost' if after == 'absent' else 'retained'


def assess(raw: dict) -> dict:
    """Calculate per-load effects without consulting a case name or annotation."""
    spec = raw['spec']
    states, role = spec['states'], spec.get('protection')
    if (spec['source'] != 'J1.1' or spec['loads'] != list(LOADS) or role not in (None, 'F1')
            or set(states) - set(ELEMENTS) or set(states.values()) - {'closed', 'open'}
            or states.get('C1') != 'open'):
        raise ValueError('Unsupported source, load, protection or DC state declaration')
    loads = {}
    for load in spec['loads']:
        before = _reading(raw, load)
        faults = {}
        for opened in FAULTS:
            after = _reading(raw, load, opened)
            faults[opened] = dict(after=after, impact=_impact(before['status'], after['status']))
        gaps = list(before['gaps'])
        if role is None:
            coverage = 'unknown'
            gaps.append('protection')
        else:
            result = faults[role]
            coverage = {'lost': 'series', 'retained': 'bypass', 'absent': 'absent',
                        'unknown': 'unknown'}[result['impact']]
            gaps.extend(result['after']['gaps'])
        loads[load] = dict(coverage=coverage, gaps=sorted(set(gaps)), before=before, faults=faults)
    return loads


# Manual development annotations. Each string gives initial reachability, then
# the six independent opens in FAULTS order. R reachable, A absent, ? unknown.
_NORMAL = ('RAARRRR', 'RARARRR')
_OFF = 'AAAAAAA'
EXPECT = {
    'nominal': _NORMAL,
    'branch_bypass': ('RRARRRR', _NORMAL[1]),
    'direct': ('RRRRRRR', _NORMAL[1]),
    'parallel': ('RRARRRR', 'RRRARRR'),
    'backfeed': ('RRRRRRR', 'RRRARRR'),
    'partial': ('RRRRAAA', _NORMAL[1]),
    'unknown_bypass': ('R?ARRRR', 'R?RARRR'),
    'unknown_branch': (_NORMAL[0], '?A?A???'),
    'missing_load': (_NORMAL[0], '???????'),
    'open_branch': (_NORMAL[0], _OFF),
    'open_fuse': (_OFF, _OFF),
    'unknown_fuse': ('?AA????', '?A?A???'),
    'bypass_unknown_fuse': ('RRAR???', 'RRRA???'),
    'missing_role': _NORMAL,
    'same_net': (_OFF, _OFF),
    'strapped': _NORMAL,
}


def _valid_trace(raw: dict, load: str, read: dict, opened: str | None) -> bool:
    pins, spec = raw['pins'], raw['spec']
    steps, nets = read['steps'], read['nets']
    if not nets:
        return not steps and ((read['status'] == 'absent' and not read['gaps']) or
                              (load not in pins and read['status'] == 'unknown' and read['gaps'] == [load]))
    if (nets[0] != pins[spec['source']] or nets[-1] != pins.get(load) or len(nets) != len(steps) + 1
            or len(set(nets)) != len(nets) or set(nets).intersection(raw['unproven'])):
        return False
    gaps = []
    for a, b, step in zip(nets, nets[1:], steps):
        ref = step['ref']
        state = spec['states'].get(ref, 'unknown')
        if (ref not in FAULTS or ref == opened or state == 'open' or step['state'] != state
                or {step['enter'], step['leave']} != {ref + '.1', ref + '.2'}
                or pins.get(step['enter']) != a or pins.get(step['leave']) != b):
            return False
        if state == 'unknown':
            gaps.append('states.' + ref)
    return read['gaps'] == gaps and read['status'] == ('unknown' if gaps else 'reachable')


def _matches(name: str, load: str, result: dict, raw: dict) -> bool:
    query = raw['queries'][load]
    body = query['answer']
    if body['schema'] != 'boardwise.netQuery/1' or body['kind'] != KIND_CONNECTION:
        return False
    if name == 'missing_load' and load == 'U2.1':
        if (query['exit'], body['ok'], body['relation'], body['refusal']) != (2, False, 'unknown', 'unknown-pin'):
            return False
    else:
        if query['exit'] != 0 or not body['ok'] or body['relation'] != (
                'same-net' if name == 'direct' and load == 'U1.1' else 'none'):
            return False
        for end, pin in [('from', 'J1.1'), ('to', load)]:
            if body[end] != dict(ref=pin, source_id=pin.split('.')[0], net=raw['pins'][pin]):
                return False
    code = EXPECT[name][LOADS.index(load)]
    expected = {'RA': 'series', 'RR': 'bypass', 'AA': 'absent'}.get(code[:2], 'unknown')
    if name == 'missing_role':
        expected = 'unknown'
    gap = {'unknown_bypass': 'states.JP1', 'unknown_branch': 'states.R2',
           'missing_load': 'U2.1', 'unknown_fuse': 'states.F1', 'missing_role': 'protection'}
    if (result['coverage'] != expected
            or result['gaps'] != ([gap[name]] if expected == 'unknown' else [])
            or set(result['faults']) != set(FAULTS)):
        return False
    statuses = {'A': 'absent', 'R': 'reachable', '?': 'unknown'}
    if result['before']['status'] != statuses[code[0]] or not _valid_trace(raw, load, result['before'], None):
        return False
    for fault, char in zip(FAULTS, code[1:], strict=True):
        observation = result['faults'][fault]
        after = observation['after']
        impact = {'RA': 'lost', 'RR': 'retained', 'AA': 'absent'}.get(code[0] + char, 'unknown')
        if (after['status'] != statuses[char] or observation['impact'] != impact
                or not _valid_trace(raw, load, after, fault)):
            return False
    return True


def run(out: Path) -> dict:
    if tuple(EXPECT) != CASES:
        raise ValueError('Protection controls do not match the inventory')
    out.mkdir(parents=True, exist_ok=False)
    directory = out / 'inputs'
    write_cases(directory)
    inputs = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(directory.iterdir())}
    write_json(out / 'inputs.json', inputs)
    rows, timings = [], []
    for name in CASES:
        started = time.perf_counter()
        raw = capture(directory / f'{name}.enet')
        loads = assess(raw)
        timings.append(dict(case=name, seconds=time.perf_counter() - started))
        checks = {load: _matches(name, load, loads[load], raw) for load in LOADS}
        write_json(out / f'{name}.json', raw)
        relations = {pin: {'exit': query['exit'], **{k: v for k, v in query['answer'].items() if k != 'reason'}}
                     for pin, query in raw['queries'].items()}
        rows.append(dict(case=name, evidence=f'{name}.json', relations=relations, loads=loads, checks=checks,
                         agrees=all(checks.values())))
    results = [v for row in rows for v in row['loads'].values()]
    faults = [f for result in results for f in result['faults'].values()]
    metrics = dict(controls=len(rows), matches=sum(row['agrees'] for row in rows),
                   loads=len(results), simulations=len(faults),
                   coverage=dict(Counter(r['coverage'] for r in results)),
                   impacts=dict(Counter(f['impact'] for f in faults)),
                   f1=dict(Counter(r['faults']['F1']['impact'] for r in results)))
    data = dict(schema='068Q1f/1', split='dev', inputs=_digest(inputs), tool=__version__,
                assumptions=dict(source='J1.1', loads=list(LOADS), singleOpens=list(FAULTS),
                                 network='ideal bidirectional DC links, positive feed only'),
                metrics=metrics, rows=rows)
    write_json(out / 'run.json', dict(python=sys.version, cases=timings, tokens=None, manualChecks=None,
                                     missingReason='Local queries do not measure these costs.',
                                     runner='parse_enet + review-net answer_query + declared DC paths'))
    write_json(out / 'summary.json', data)
    (out / 'report.md').write_bytes(render(data).encode('utf8'))
    return data


LABELS = dict(nominal='基准串联', branch_bypass='支路绕过 F1', direct='U1 与源同网',
              parallel='长旁路闭合', backfeed='经 R1 反向回供', partial='回供处 R1 已开',
              unknown_bypass='跳线状态缺失', unknown_branch='R2 状态缺失', missing_load='缺 U2.1',
              open_branch='R2 已开', open_fuse='F1 已开', unknown_fuse='F1 状态缺失',
              bypass_unknown_fuse='旁路闭合且 F1 未知', missing_role='缺保护角色',
              same_net='F1 两端同网', strapped='F1 两端对调')
COVERAGE = dict(series='必经 F1', bypass='存在旁路', absent='原本无路', unknown='待核')
IMPACT = dict(lost='失去路径', retained='仍可达', absent='原本无路', unknown='待核')


def _describe(read: dict) -> str:
    if not read['nets']:
        return '无路径' if read['status'] == 'absent' else '缺引脚证据'
    prefix = '可能经 ' if read['status'] == 'unknown' else ''
    parts = [read['nets'][0]]
    for step, dest in zip(read['steps'], read['nets'][1:]):
        parts.extend([f"{step['enter']}→{step['leave']}", dest])
    return prefix + ' · '.join(parts)


def render(data: dict) -> str:
    m = data['metrics']
    counts = '，'.join(f"{m['coverage'].get(k, 0)} 项{v}" for k, v in COVERAGE.items())
    lines = [
        '# 068Q1f · 保护器件与单点开路', '',
        f"{m['matches']}/{m['controls']} 组与标注一致。共 {m['loads']} 个负载观测，{counts}。", '',
        '逐一从 J1.1 检查到 U1.1、U2.1 的正电源路径。若原本可达且断开指定保护件后无路，'
        '则该负载必经保护件。若断开后仍可达，表中给出绕行路径。每个元件开路都从原始工况单独计算。', '',
        '## F1 在哪些供电路径上', '',
        '| 样本与原始查询 | U1.1 | U2.1 | 保护判定缺口 | 核对 | 输入 |',
        '|---|---|---|---|---|---|',
    ]
    for row in data['rows']:
        name, loads = row['case'], row['loads']
        coverage = ' | '.join(COVERAGE[loads[pin]['coverage']] for pin in LOADS)
        gaps = sorted({g for v in loads.values() for g in v['gaps']})
        lines.append(f"| [{LABELS[name]}]({row['evidence']}) | {coverage} | {', '.join(gaps) or '—'} | "
                     f"{'一致' if row['agrees'] else '差异'} | [网表](inputs/{name}.enet) · [工况](inputs/{name}.json) |")
    lines.extend([
        '', '缺保护角色时不推断器件用途。下表仍独立列出 F1 作为普通导电元件开路时的影响。'
        '装配状态未知时，先检查已知导通的路径，再纳入可能导通的元件。只在后一种情况下可达的路径标为待核。', '',
        '## 每次只断开一个元件', '',
        f"共 {m['simulations']} 个逐负载观测。状态相对原工况判断，原本无路不计入新增影响。"
        f"其中仅将 F1 置为开路时，{m['f1'].get('lost', 0)} 项失去路径，"
        f"{m['f1'].get('retained', 0)} 项仍可达，{m['f1'].get('absent', 0)} 项原本无路，"
        f"{m['f1'].get('unknown', 0)} 项待核。", '',
        '| 样本 | 负载 | ' + ' | '.join(FAULTS) + ' | 影响待核依据 |',
        '|---|---|' + '---|' * (len(FAULTS) + 1),
    ])
    for row in data['rows']:
        for pin, load in row['loads'].items():
            results = ' | '.join(IMPACT[load['faults'][f]['impact']] for f in FAULTS)
            gaps = set(load['before']['gaps'])
            for fault in load['faults'].values():
                gaps.update(fault['after']['gaps'])
            lines.append(f"| {LABELS[row['case']]} | {pin} | {results} | {', '.join(sorted(gaps)) or '—'} |")
    lines.extend([
        '', '## J1.1 到各负载的路径证据', '',
        '每格展示一条路径。直接同网时只显示网名。元件两端依遍历顺序列出，箭头不表示实测电流方向。'
        '其他单点开路的逐脚记录见[机器摘要](summary.json)。', '',
        '| 样本 | 负载 | 初始路径 | F1 开路后的路径 |', '|---|---|---|---|',
    ])
    for row in data['rows']:
        for pin, load in row['loads'].items():
            lines.append(f"| {LABELS[row['case']]} | {pin} | {_describe(load['before'])} | "
                         f"{_describe(load['faults']['F1']['after'])} |")
    lines.extend([
        '', '## 判断范围', '',
        '合成 ENET 由现有解析器读取。`review-net` 查询的 `none` 只表示该对引脚没有已报告的同网或串并联关系。'
        '跨器件路径由评估脚本按声明状态计算，保留缺脚拒答。C1 按直流稳态开路处理，闭合器件双向导通。', '',
        '假设只有一个源且只查正电源端。未验证回流、实际负载供电、电流分配、短路、额定值、熔断时间或实物安全性。', '',
        '[输入校验值](inputs.json) · [采集计时](run.json)', '',
    ])
    return '\n'.join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path, help='New output directory')
    parser.add_argument('--compare', type=Path, help='Previous 068Q1f summary.json')
    args = parser.parse_args()
    data = run(args.out)
    print(args.out / 'report.md', data['metrics'])
    if args.compare:
        previous = json.loads(args.compare.read_bytes())
        if previous != data:
            def lines(result):
                return json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2).splitlines()

            diff = difflib.unified_diff(lines(previous), lines(data), 'before', 'after', lineterm='')
            (args.out / 'delta.diff').write_bytes(('\n'.join(diff) + '\n').encode())
            return 1
        print('Comparable evidence identical')
    return 0 if all(row['agrees'] for row in data['rows']) else 2


if __name__ == '__main__':
    raise SystemExit(main())
