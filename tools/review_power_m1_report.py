"""Build an offline evidence reader from previously captured production reports."""

from html import escape
import json
from pathlib import Path
import sys

from review_power_m1_capture import ROOT, freeze

DATA = ROOT / 'evidence/power_m1'
OUT = ROOT / 'outputs/review/power_m1'
SAMPLE = OUT / 'final'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def route(reading):
    if not reading['nets']:
        assert reading['status'] == 'absent'
        return '<b class="break">×　无通路</b>'
    chips = [escape(reading['nets'][0])]
    for step, net in zip(reading['steps'], reading['nets'][1:]):
        cls = 'option' if step['state'] == 'unknown' else 'fuse' if step['ref'] == 'F1' else 'link'
        title = escape(step['enter'] + ' → ' + step['leave'])
        chips.append(f'<b title="{title}" class="{cls}">' + escape(step['ref'])
                     + (' ?' if cls == 'option' else '') + '</b>')
        chips.append(escape(net))
    return '<i>→</i>'.join(chips)


def panel(state):
    section = read(SAMPLE / state / 'review.json')['power_paths']
    assert section == read(SAMPLE / state / 'checkup/report.json')['power_paths']
    board, = section['boards']
    paths = board['paths']
    result, = set(path['protections']['F1'] for path in paths)
    title, note = {
        'unknown': ('两路负载的结论都取决于 JP1', '断开时两路都失去通路，导通时两路都能绕过 F1。下方标有问号的是待确认的路线。'),
        'series': ('F1 开路后，两路均失去通路', 'JP1 已断开，另一条支路不通。该工况下两路均依赖 F1。'),
        'bypass': ('F1 开路后，两路仍可绕行', 'JP1 已导通。请核实这条经过 R3、R4 和 JP1 的并联支路是否符合保护意图。'),
    }[result]
    if board['questions']:
        note = escape(board['questions'][0]['request']) + '。' + note
    rows = []
    for p in paths:
        after = p['faults']['F1']['after']
        label = {'reachable': '仍连通', 'unknown': '待确认', 'absent': '已断开'}[after['status']]
        rows.append(f'''<div class="track"><div class="terms">{escape(p['source'])} → {escape(p['load'])}<em>{label}</em></div>
        <div class="routes"><small>原始通路</small><code>{route(p['before'])}</code>
        <small>F1 开路后</small><code>{route(after)}</code></div></div>''')
    matrix = []
    for ref in ('J1', 'F1', 'R1', 'R2', 'R3', 'R4', 'JP1'):
        values = []
        for p in paths:
            status = p['faults'][ref]['impact']
            label = {'unknown': '待确认', 'retained': '仍连通', 'lost': '失去通路', 'absent': '原本无通路'}[status]
            if p['faults'][ref].get('assembly') == 'open':
                label = '已断开'
            values.append('<td class="' + status + '">' + label + '</td>')
        matrix.append(f'<tr><th>{ref}</th>' + ''.join(values) + '</tr>')
    return f'''<article class="{state}"><div class="notice"><strong>{title}</strong><p>{note}</p></div>
    {''.join(rows)}<details><summary>逐件查看单点开路结果　·　7 个器件 × 2 个负载</summary>
    <table><thead><tr><th>单独断开</th><th>U1.1</th><th>U2.1</th></tr></thead><tbody>{''.join(matrix)}</tbody></table>
    <p>每次只断开表中一件，其余器件保持所选工况。已断开的器件保持断开。</p></details>
    <nav>该工况的原始文件　<a href="final/{state}/input.enet">输入网表</a><a href="final/{state}/review.md">审查报告</a>
    <a href="final/{state}/review.json">路径数据</a><a href="final/{state}/checkup/report.md">整板报告</a></nav></article>'''


def line(name, run):
    c = read(DATA / run / 'score.json')['counts']
    cells = [f"{c['all_correct']} / {c['cases']}"]
    for role in ('source', 'fuse', 'load'):
        ok = c[role + '_correct']
        extra = c[role + '_extra']
        cells.append(f"{ok} / {ok + c[role + '_missed']}" + (f'　多报 {extra}' if extra else ''))
    cells.append(f"{c['open_correct']} / {c['open_total']}")
    return f'<tr><th><a href="../../../evidence/power_m1/{run}/score.json">{name}</a></th>' + ''.join(
        '<td>' + text + '</td>' for text in cells) + '</tr>'


STYLE = '''
:root{color-scheme:light;--ink:#102e39;--muted:#506974;--teal:#06665e;--rule:#d8e3e5}
*{box-sizing:border-box}body{margin:0;color:var(--ink);background:#eff4f4;font:15px/1.65 'Segoe UI','Microsoft YaHei',sans-serif}
header{background:#102e39;color:white;border-top:5px solid #32c1a3}main,.wrap{max-width:1110px;padding:0 26px;margin:auto}
.wrap{padding-top:27px;padding-bottom:34px}aside{font:600 13px/1.6 Consolas,monospace;letter-spacing:1.6px;color:#89e6d3}
aside span{float:right;color:#c3dadd;letter-spacing:0}h1{font-size:clamp(26px,4vw,39px);letter-spacing:.3px;margin:17px 0 3px;line-height:1.4}
p{margin:5px 0;color:var(--muted)}header p{color:#d4e4e8;font-size:16px}section{background:white;margin:22px 0;border:1px solid var(--rule);border-radius:15px;padding:24px 30px}
h2{font-size:20px;margin:0}h2 span{font:600 14px Consolas;color:var(--teal);margin-right:12px}
.switch{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}.choices{display:flex;gap:3px;padding:4px;background:#eaf1f1;border-radius:9px}
input{position:absolute;width:1px;height:1px;opacity:0}label{cursor:pointer;padding:6px 17px;font-size:14px;color:#30505a;border-radius:6px;font-weight:600}
#u:checked~.switch [for=u],#o:checked~.switch [for=o],#c:checked~.switch [for=c]{background:var(--ink);color:white}
#u:focus-visible~.switch [for=u],#o:focus-visible~.switch [for=o],#c:focus-visible~.switch [for=c]{outline:3px solid #0daf9a}
article{display:none;--tint:#fff6df;--accent:#8c5200}.open{--tint:#e5f6f2;--accent:#086556}.closed{--tint:#ffebe6;--accent:#ad371f}
#u:checked~.unknown,#o:checked~.open,#c:checked~.closed{display:block}.notice{margin:18px 0 3px;background:var(--tint);border-left:4px solid var(--accent);border-radius:3px 8px 8px 3px;padding:14px 19px}
strong{font-size:19px;color:var(--accent)}.notice p{margin:3px 0;color:#324a53}.track{display:grid;grid-template-columns:170px 1fr;align-items:center;gap:10px;border-bottom:1px solid var(--rule);padding:19px 0}
.terms{font:bold 17px Consolas,monospace}em{display:block;font:600 13px/1.6 'Microsoft YaHei',sans-serif;color:var(--accent);margin-top:7px}
.routes{display:grid;align-items:center;grid-template-columns:86px 1fr;gap:10px}code{display:flex;flex-wrap:wrap;gap:6px;align-items:center;font:600 15px/1.6 Consolas,monospace}
small{color:var(--muted);font-size:14px}i{font-style:normal;color:#748e97}b{padding:1px 8px;border-radius:5px;background:#edf1f4}
.fuse{color:#075e55;background:#d3f1e9}.option{color:#824900;border:1px dashed #ba7b23;background:#fff7dc}.break{background:#edf2f5;color:#415865}
details{margin:17px 0}summary{cursor:pointer;color:var(--teal);font-weight:600}nav,footer{font-size:14px;color:var(--muted)}a{color:var(--teal);text-underline-offset:3px}nav a{margin-right:18px;display:inline-block}
.wide{overflow-x:auto}table{border-collapse:collapse;width:100%;text-align:right;white-space:nowrap;margin:15px 0 12px;font-variant-numeric:tabular-nums}th,td{padding:9px 14px;border-bottom:1px solid var(--rule)}th:first-child{text-align:left}thead{background:#ecf3f4;color:#395760;font-size:14px}
.wide tbody tr:last-child{background:#eaf8f4;font-weight:600}.lost{color:#a2392d}.retained{color:#075e55}.unknown td.unknown{color:#80521a}
footer{padding:0 5px 35px}footer a{font-weight:600}section>p{font-size:14px}section h2+p{margin-top:9px}
@media(max-width:900px){.track{grid-template-columns:1fr}.terms{display:flex;justify-content:space-between}em{margin:0}section{padding:18px}main,.wrap{padding-left:14px;padding-right:14px}}
@media(max-width:570px){.routes{grid-template-columns:1fr;gap:5px}code{font-size:14px;gap:4px}label{padding:6px 12px}aside span{float:none;display:block;margin-top:4px}.choices{width:100%;justify-content:space-around}nav a{margin-right:12px}th,td{padding:8px}.notice{padding:12px}strong{font-size:17px}}
@media print{body{background:white}article{display:block!important;break-inside:avoid}.choices,nav{display:none}section{border:none;padding:0}article:before{font-weight:bold}.unknown:before{content:'JP1 未确认'}.open:before{content:'JP1 断开'}.closed:before{content:'JP1 导通'}td.unknown:before{content:none}header,header p,aside,aside span{color:#162c36;background:white}}
'''


def build(runs):
    current = freeze()
    assert current == read(SAMPLE / 'checks.json')['source'] == read(DATA / runs[-1][1] / 'source.json')
    assert current == read(DATA / runs[1][1] / 'source.json') == read(DATA / 'exhaustive.json')['source']
    stats = read(DATA / runs[-1][1] / 'archives.json')
    boards = sum(a['boards'] for a in stats)
    partial = sum(a['boards_with_evidence'] for a in stats)
    fuses = sum((a['summary'] or {}).get('fuses', 0) for a in stats)
    html = f'''<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>供电路径审查 · F1 单点开路</title><style>{STYLE}</style>
    <header><div class="wrap"><aside>BOARDWISE　/　原理图审查<span>2026.12.15　 ·　 M1</span></aside>
    <h1>F1 断开后，哪些负载仍有供电通路？</h1><p>开发网表　·　1 个入口 J1.1　 /　 2 个负载 U1.1、U2.1　 /　 1 处可选跳线 JP1</p></div></header>
    <main><section><input id="u" name="state" type="radio" checked><input id="o" name="state" type="radio"><input id="c" name="state" type="radio">
    <div class="switch"><h2><span>01</span>切换 JP1 装配状态</h2><div class="choices"><label for="u">未确认</label><label for="o">断开</label><label for="c">导通</label></div></div>
    {''.join(panel(s) for s in ('unknown','open','closed'))}
    <p>三份输入仅改变 JP1 的状态声明。普通审查与整板审查的供电证据一致。示例中有 10 颗器件缺少资料，整板审查仍未完成。</p></section>
    <section><h2><span>02</span>独立样本与修正后复测</h2><p>每格为正确数 / 标注数。整例要求记录的端点、保护件和开路结果全部相符。复测沿用已揭盲样本。</p>
    <div class="wide"><table><thead><tr><th>样本批次</th><th>整例</th><th>入口脚</th><th>保险丝</th><th>负载脚</th><th>保险丝开路</th></tr></thead>
    <tbody>{''.join(line(name, run) for name, run in runs)}</tbody></table></div>
    <p>四个网络之间的 729 种接法已分别核对，保险丝开路结论和需要追问的跳线均与独立穷举一致。</p>
    <p>另有 {len(stats)} 份未标注归档输入，共 {boards} 块板。其中 {partial} 块产生供电证据，识别出 {fuses} 个保险丝。归档样本只用于检查适用范围，不计入准确率。</p></section>
    <footer>本页仅说明板内直流连通性。负载电流、压降、熔断条件和动作时间仍需核实。　<a href="acceptance.md">查看验收记录与限制 ↗</a></footer></main></html>'''
    (OUT / 'index.html').write_text(html, encoding='utf-8')


if __name__ == '__main__':
    build(list(zip(('首组盲测', '首组复测', '新样本盲测', '新样本复测'), sys.argv[1:], strict=True)))
