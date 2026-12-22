"""Replay the eight offline 068Q2a controls. Run with -m and --out NEW_DIR."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from html import escape
from pathlib import Path

from boardwise import __version__, cli
from boardwise.parsers.epru import parse_epro2
from tools.review_quality_068 import _digest
from tools.review_quality_068_cases import write_json
from tools.review_quality_068_return_cases import write_return_cases
from tools.review_quality_068_return_query import query_return

# Independent expectations for these controls. Never used to build a query or a verdict.
# Values specify native region count, filled pieces, islands with results, evidence state.
EXPECTED = {
    'trace': (1, 1, 1, 'independent'),
    'pour': (1, 1, 1, 'fill_dependent'),
    'missing': (0, 0, 2, 'not_proven'),
    'region_only': (1, 0, 2, 'not_proven'),
    'short': (1, 1, 2, 'not_proven'),
    'split': (1, 2, 2, 'not_proven'),
    'other_layer': (1, 1, 3, 'not_proven'),
    'extra_island': (2, 2, 2, 'fill_dependent'),
}
LABELS = {
    'trace': '直线与填充并存', 'pour': '只靠填充跨接', 'missing': '撤去铜桥与区域',
    'region_only': '只有区域声明', 'short': '填充只到左端', 'split': '同一记录分成两块',
    'other_layer': '填充移到底层', 'extra_island': '右侧另有孤岛',
}
STATES = {'independent': '撤去填充仍同岛', 'fill_dependent': '加入填充后同岛',
          'not_proven': '尚未证实同岛'}


def _capture(source: Path, output: Path) -> dict:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(['pcb', 'net-path', str(source), '--from', 'J1.1', '--to', 'J2.1'])
    if err.getvalue() or not out.getvalue():
        raise ValueError(f'{source.name} net-path exit {code} {err.getvalue()}')
    raw = json.loads(out.getvalue())
    output.write_bytes(out.getvalue().encode('utf-8'))
    if raw['source'].pop('path') != str(source):
        raise ValueError(f'{source.name} source mismatch')
    # Only this machine-dependent path is normalized. Retain the original stdout beside it.
    raw['source']['path'] = source.relative_to(output.parent).as_posix()
    return {'exit': code, 'report': raw}


def _geometry(board) -> dict:
    return {
        'pads': [[p.x, p.y, p.width, p.height] for p in board.pads],
        'tracks': [[t.start.x, t.start.y, t.end.x, t.end.y, t.width] for t in board.tracks],
        'shapes': [dict(id=s.id, kind=s.kind, layer=s.layer_id, parent=s.poured_from,
                        rings=[[[p.x, p.y] for p in ring] for ring in (s.rings or [s.points])])
                   for s in board.pours],
    }


def _check(name: str, path: dict, query: dict) -> None:
    regions, pieces, _, state = EXPECTED[name]
    raw = path['report']
    excluded = [r['count'] for r in raw['ignored'] if r['code'] == 'pour_excluded']
    actual = (query['regions'], query['results'], len(query['with_fill']['islands']), query['state'])
    if actual != EXPECTED[name]:
        raise ValueError(f'{name} island evidence {actual} differs from {EXPECTED[name]}')
    if (query['with_fill']['same_island'] != (state != 'not_proven') or
            query['without_fill']['same_island'] != (state == 'independent')):
        raise ValueError(f'{name} target pair disagrees with evidence state')
    if (raw['schema'] != 'boardwise.pcbNetPath/1' or raw['errors'] or raw['unknown'] or
            excluded != ([regions + pieces] if regions else []) or
            (path['exit'], raw['verdict']) != ((0, 'CONNECTED') if name == 'trace' else (2, 'NOT_PROVEN'))):
        raise ValueError(f'{name} unexpected net-path response')


def run(directory: Path) -> dict:
    directory.mkdir(parents=True, exist_ok=False)
    files = write_return_cases(directory / 'inputs')
    if tuple(files) != tuple(EXPECTED):
        raise ValueError('unexpected control inventory')
    rows = []
    for name, source in files.items():
        path = _capture(source, directory / f'{name}.path.json')
        board = parse_epro2(source)
        evidence = query_return(board, 'GND', 'J1.1', 'J2.1')
        _check(name, path, evidence)
        rows.append(dict(case=name, sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                         path=path, copper=evidence, geometry=_geometry(board)))
    summary = dict(schema='068Q2a/1', version=__version__, unit='mil',
                   counts=dict(Counter(r['copper']['state'] for r in rows)), rows=rows)
    summary['digest'] = _digest(summary)
    write_json(directory / 'summary.json', summary)
    (directory / 'report.html').write_bytes(_report(summary).encode('utf-8'))
    return summary


def _drawing(geometry: dict, title: str) -> str:
    """One scale for all eight boards. SVG uses the parsed board coordinates."""
    layers = []
    for s in geometry['shapes']:
        style = 'region' if s['kind'] == 'pour' else 'bottom' if s['layer'] == 2 else 'top'
        path = ''.join('M' + ' L'.join(f'{x:g},{-y:g}' for x, y in ring) + ' Z' for ring in s['rings'])
        layers.append(f'<path class="{style}" fill-rule="evenodd" d="{path}"/>')
    for x, y, u, v, width in geometry['tracks']:
        layers.append(f'<line x1="{x}" y1="{-y}" x2="{u}" y2="{-v}" stroke-width="{width}"/>')
    for x, y, w, h in geometry['pads']:
        layers.append(f'<rect x="{x-w/2}" y="{-y-h/2}" width="{w}" height="{h}"/>')
    return (f'<svg viewBox="-77 -75 658 150" role="img" aria-label="{escape(title)}">'
            + ''.join(layers) + '</svg>')


def _report(summary: dict) -> str:
    rows = []
    for row in summary['rows']:
        name, q, path = row['case'], row['copper'], row['path']
        raw = path['report']
        views = [q['without_fill'], q['with_fill']]
        cells = ''.join(f'<td>{"同岛" if view["same_island"] else "分属不同岛"}'
                        f'<small>全网 {len(view["islands"])} 岛</small></td>' for view in views)
        detail = f'声明 {q["regions"]} 区 · 有效填充 {q["results"]} 片'
        rows.append(f'''<tr><td><a href="{raw['source']['path']}">{LABELS[name]}</a><small>{name}</small></td>
            <td>{_drawing(row['geometry'], LABELS[name])}</td>
            <td><a href="{name}.path.json">{raw['verdict']}</a><small>退出 {path['exit']}</small></td>
            {cells}<td class="{q['state']}">{STATES[q['state']]}<small>{detail}</small></td></tr>''')
    c = summary['counts']
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>铺铜与目标焊盘 · 068Q2a</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f4f7f9;color:#163044;font:15px/1.55 'Microsoft YaHei',sans-serif}}
main{{max-width:1340px;margin:auto;padding:26px 3%}}header{{display:flex;align-items:center;justify-content:space-between}}
h1{{font-size:28px;margin:6px 0}}p{{margin:6px 0 14px}}a{{color:#155679;text-underline-offset:4px}}
small,header{{color:#526779;font-size:13px}}small{{display:block;font-weight:400}}.legend{{font-size:14px;margin-bottom:8px}}
.legend b{{padding-right:18px;white-space:nowrap}}.wrap{{overflow-x:auto}}table{{background:white;width:100%;border-collapse:collapse;min-width:965px}}
th,td{{padding:8px 14px;text-align:left;border-bottom:1px solid #dce4e8;white-space:nowrap}}th{{background:#19394a;color:white;font-weight:500}}
td:nth-child(2){{width:30%;padding:3px 8px}}svg{{display:block;width:100%;height:72px}}
path.region{{fill:none;stroke:#8496a4;stroke-width:4;stroke-dasharray:10 6}}path.top{{fill:#92d5c2}}path.bottom{{fill:#c3b4ed}}
rect{{fill:#d59232;stroke:#794c12;stroke-width:3}}line{{stroke:#12394f}}.fill_dependent{{color:#00634e;font-weight:bold}}
.independent{{color:#174c79;font-weight:bold}}.not_proven{{color:#8e4a0f}}footer{{margin-top:16px;font-size:14px}}
</style><main><header><span>068Q2a　/　离线合成对照　·　{summary['version']}</span>
<a href="summary.json">逐岛成员、层号、坐标与输入摘要 ↗</a></header>
<h1>铺铜能否把 J1.1 和 J2.1 连到同一铜岛？</h1>
<p>两端均为顶层 GND 焊盘，相距 300 mil。{c['independent']} 组撤去填充仍同岛，{c['fill_dependent']} 组加入填充后同岛，{c['not_proven']} 组尚未证实。原路径命令排除铺铜，结论单列。</p>
<div class="legend"><b style="color:#915514">■ 顶层焊盘</b><b>━ 直线</b><b style="color:#08745f">■ 顶层填充</b><b style="color:#66539f">■ 底层填充</b><b>┄ 区域声明</b>左为 J1.1，右为 J2.1。所有图按同一比例绘制。</div>
<div class="wrap"><table><thead><tr><th>样本原件</th><th>解析的铜形状</th><th>pcb net-path</th><th>排除填充</th><th>计入有效填充</th><th>两端的几何证据</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<footer><strong>如何复核</strong>　先看两端所在的岛，再看整网数量。两块分片与另有孤岛两组都共计两岛，只有后一组的两端同岛。<br>
区域声明不参加测量。未证实的样本需核查实际填充、层与跨层连接，不能据此认定开路。同岛也不能证明回流电流分布、阻抗或安规达标。</footer>
</main></html>'''


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--compare', type=Path, help='previous summary.json')
    args = parser.parse_args()
    summary = run(args.out)
    if args.compare and json.loads(args.compare.read_bytes()) != summary:
        raise SystemExit('non-identical replay')
    print(summary['counts'], summary['digest'])


if __name__ == '__main__':
    main()
