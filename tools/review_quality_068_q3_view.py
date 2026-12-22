"""Self-contained HTML for the frozen dev run. All evidence links are local."""
from __future__ import annotations

from html import escape
from urllib.parse import quote

from tools.review_quality_068_matrix_view import CHECK, LIMITS, ORIGIN, TITLES


PROJECTS = dict(oscillator='晶振', indicator='指示灯', mcu='主控', power='大电流', spacing='铜间距',
                protection='保护电路', scope='无样本', **{'return': '回流'})
KINDS = dict(defect='已知缺陷', exception='合法例外', query='缺证样本', control='功能对照',
             unlabelled='未标注', scope='范围外')
STATES = dict(detected='命中', missed='漏检', false_alarm='误报', no_false_alarm='未误报',
              unscored='例外未评分', pending='待核', unexpected_conclusion='缺证结论待审', **KINDS)
DECISION = dict(regression='退化', improvement='改善', review='证据变化待核')
ISSUES = {'missed', 'false_alarm', 'unscored', 'unexpected_conclusion'}
STYLE = '''
*{box-sizing:border-box}body{margin:0;background:#f3f6f8;color:#173145;font:15px/1.65 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:1240px;margin:auto;padding:26px}header,section{background:white;border:1px solid #dce5ec;border-radius:13px;padding:20px 24px;margin-bottom:18px}
header{background:#12364a;color:#fff}header a{color:#9ceadd}header p{color:#d7e5ea}h1,h2,p{margin:0 0 10px}h1{font-size:28px}h2{font-size:19px}
small,.muted{color:#52687b}header small{color:#9ceadd;letter-spacing:1px}a{color:#076c75;text-underline-offset:3px}nav,form{display:flex;align-items:center;flex-wrap:wrap;gap:16px}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;vertical-align:top;padding:9px 10px;border-bottom:1px solid #e2eaf0}th{background:#edf3f6;white-space:nowrap}tr:hover, tr:target{background:#fbf7e7}td{overflow-wrap:anywhere}td:first-child{min-width:110px}
.bad{color:#a32f10;font-weight:650}.good{color:#0a6755;font-weight:600}.wrap{overflow-x:auto}summary{cursor:pointer;color:#09636d;font-weight:600;padding:9px 0}details{border-top:1px solid #dbe5eb;padding:3px 0}
input,select,button{font:inherit;background:white;border:1px solid #99adbd;border-radius:6px;padding:5px 10px;max-width:100%}button{cursor:pointer;color:#006566}form{margin-bottom:12px;gap:9px}code{font-size:13px;overflow-wrap:anywhere}#items th{position:sticky;top:0}#items{max-height:680px}#items td:nth-child(2){min-width:160px}#items td:nth-child(4){min-width:180px}#items td:last-child{min-width:100px}#items td small{display:block;max-width:360px}
@media(max-width:720px){main{padding:8px}header,section{padding:14px}h1{font-size:23px}nav{gap:10px}}@media print{.wrap,#items{max-height:none;overflow:visible}form{display:none}}
'''
SCRIPT = '''
const form=document.querySelector('form'), rows=[...document.querySelectorAll('#items tbody tr')];
function filter(){let n=0;const q=form.elements.query.value.trim().toLowerCase();for(const row of rows){
 row.hidden=!(row.textContent.toLowerCase().includes(q)&&(!form.elements.batch.value||row.dataset.batch===form.elements.batch.value)&&(!form.elements.flag.value||row.dataset.flags.split(' ').includes(form.elements.flag.value)));
 if(!row.hidden)n++;}document.querySelector('output').textContent=`${n} / ${rows.length} 项`;}
function locate(){const row=document.getElementById(location.hash.slice(1));if(row&&row.dataset.batch){form.reset();filter();row.scrollIntoView({block:'center'});}}
form.oninput=filter;form.onsubmit=e=>e.preventDefault();form.onreset=()=>setTimeout(filter);window.onhashchange=locate;filter();locate();
'''


def _table(headers, lines):
    head = ''.join(f'<th>{h}</th>' for h in headers.split())
    return f'<div class="wrap"><table><thead><tr>{head}</tr></thead><tbody>{"".join(lines)}</tbody></table></div>'


def _line(*cells, attrs=''):
    return f'<tr {attrs}>' + ''.join(f'<td>{x}</td>' for x in cells) + '</tr>'


def _ratio(item):
    if not item['d']:
        return '—'
    value = f"{item['n']}/{item['d']}"
    return f'<span class="bad">{value}</span>' if item['n'] else value


def _amount(value):
    return '缺失' if value is None else (f'{value:.3f}' if isinstance(value, float) else str(value))


def _links(names, prefix=''):
    return ' '.join(f'<a href="{quote(prefix + name)}">原件{i}</a>' for i, name in enumerate(names, 1))


def render(data, delta, baseline):
    rows, cost = data['rows'], data['cost']
    numbers = {r['id']: n for n, r in enumerate(rows, 1)}
    def anchor(identity):
        return f'<a href="#r{numbers[identity]}">{escape(identity)}</a>'
    def problem(r):
        return r['status'] in ISSUES or r['match'] == 'evidence_conflict'
    changes = delta['changes'] if delta else []
    changed = {c['id'] for c in changes}
    parts = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
             f'<title>068Q3 · 开发集评测</title><style>{STYLE}</style><main><header>',
             f'<small>BOARDWISE　/　068Q3　·　{escape(data["revision"])}</small>',
             '<h1>开发集评测' + ('对比' if delta else '基线') + '</h1>',
             f'<p>五批合成电路 · {len({(r["batch"],r["case"]) for r in rows if r["eligible"]})} 个场景 · '
             '标注待人工复核 · 留出集未运行</p>',
             '<nav><a href="#scores">分组结果</a><a href="#cost">成本</a><a href="#detail">逐项证据</a>'
             '<a href="dev.json">标注</a><a href="summary.json">结果 JSON</a><a href="run.json">运行条件</a>'
             '<a href="manifest.json">文件摘要</a></nav></header>']
    if delta:
        counts = delta['counts']
        parts.extend(['<section><h2>与基线的差异</h2>',
                      f'<p>退化 {counts["regression"]} 项，改善 {counts["improvement"]} 项，证据变化待核 {counts["review"]} 项。 '
                      f'<a href="{quote(baseline)}/report.html">基线报告</a> · <a href="diff.json">完整差异与前后版本</a></p>'])
        if changes:
            parts.append(_table('判定 对象 变化字段 之前 之后', (
                _line(DECISION[c['decision']], anchor(c['id']), escape(', '.join(c['fields'])),
                      STATES[c['before']['status']] + ' ' + _links(c['before']['evidence'], baseline + '/'),
                      STATES[c['after']['status']] + ' ' + _links(c['after']['evidence'])) for c in changes)))
        parts.append('</section>')
    parts.append('<section><h2>需要复核</h2>')
    findings = [r for r in rows if problem(r) or (r['eligible'] and not r['executed'])]
    if findings:
        parts.append(_table('对象 标注 观察 依据', (_line(anchor(r['id']), KINDS[r['kind']],
                    '<span class="bad">' + (STATES[r['status']] if r['executed'] else '未执行') + '</span>',
                    escape(r['reason'])) for r in findings)))
    else:
        parts.append('<p>未发现目标误报、漏检、证据冲突或未执行项。缺证仍需单列核对。</p>')
    parts.append('</section><section id="scores"><h2>按项目、规则和预设风险分组</h2>'
                 '<p class="muted">漏检分母为全部应发现缺陷。误报分母只含有效评估的合法例外。无分母显示 —。执行与缺证可重叠，各类推演单列。</p>')
    for key, title in TITLES.items():
        parts.append(f'<details {"open" if key in "bce" else ""}><summary>Q1{key}　{title}</summary>'
                     f'<p class="muted">{LIMITS[key]} <a href="{key}/summary.json">批次摘要</a> · <a href="{key}/inputs.json">输入</a></p>')
        parts.append(_table('项目 规则 来源 风险 执行/应查 缺证 漏检 误报 例外未评分 未标注 范围外', (
            _line(PROJECTS[g['project']], escape(CHECK.get(g['rule'], g['rule'])), ORIGIN[g['origin']], g['risk'],
                  f"{g['execution']['n']}/{g['execution']['d']}" if g['execution']['d'] else '—', g['gaps'],
                  _ratio(g['missed']), _ratio(g['falseAlarms']), g['unscored'], g['unlabelled'], g['excluded'])
            for g in data['groups'] if g['batch'] == key)))
        parts.append('</details>')
    parts.append('</section><section id="cost"><h2>每批采集成本</h2><p>秒数包含生成输入、运行、核对和写盘。缺失无法换算成零。耗时不参与退化判定。</p>')
    lines = []
    for key, item in cost.items():
        cells = [f'<a href="{key}/run.json">Q1{key}</a>']
        for field in ('seconds', 'tokens', 'manualChecks'):
            cells.append(_amount(item[field]))
            if delta:
                cells.append(_amount(delta['cost'][key][field]['delta']))
        cells.append(escape(item.get('source') or '本地工具只计时'))
        lines.append(_line(*cells))
    parts.append(_table('批次 秒 Δ秒 Token ΔToken 人工补查 Δ补查 来源' if delta else '批次 秒 Token 人工补查 来源', lines))
    parts.append('</section><section id="detail"><h2>逐项证据</h2><form><input name="query" aria-label="查找" placeholder="输入样本、对象或规则">'
                 '<select name="batch" aria-label="批次"><option value="">全部批次</option>' + ''.join(
                     f'<option value="{k}">Q1{k}</option>' for k in TITLES) + '</select>'
                 '<select name="flag" aria-label="筛选"><option value="">全部状态</option><option value="issue">误报、漏检或待复核</option>'
                 '<option value="changed">本轮变化</option><option value="gap">缺证</option><option value="skip">未执行</option>'
                 '<option value="evaluation">评估推导</option><option value="unlabelled">未标注</option></select>'
                 '<button type="reset">重置</button><output></output></form><div id="items">')
    lines = []
    for r in rows:
        flags = [r['origin'], r['kind']]
        if r['id'] in changed:
            flags.append('changed')
        if problem(r):
            flags.append('issue')
        if r['gap']:
            flags.append('gap')
        if r['eligible'] and not r['executed']:
            flags.append('skip')
        attrs = f'id="r{numbers[r["id"]]}" data-batch="{r["batch"]}" data-flags="{" ".join(flags)}"'
        observed = STATES[r['status']] if r['status'] != 'control' else ORIGIN[r['origin']]
        if not r['executed'] and r['eligible']:
            observed += ' · 未执行'
        extra = ', '.join(r['gaps'])
        lines.append(_line(f'Q1{r["batch"]} · {r["risk"]}<small>{escape(r["case"])}</small>',
                           escape(r['rule']) + '<small>' + escape(r['object'] or '—') + '</small>',
                           KINDS[r['kind']], f'<span class="{"bad" if problem(r) else ""}">{observed}</span>'
                           f'<small>{escape(r["result"])}　{escape(extra)}</small>', _links(r['evidence']), attrs=attrs))
    parts.extend([_table('场景 规则与对象 标注 观察与缺口 证据', lines), '</div></section></main>',
                  f'<script>{SCRIPT}</script></html>'])
    return '\n'.join(parts)
