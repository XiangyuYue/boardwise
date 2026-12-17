"""Offline HTML and Markdown views of the same Q1 evidence index."""
from html import escape
from urllib.parse import quote


TITLES = dict(b='基础电路与回流', c='主控供电与必接脚', d='主回路与铜损', e='最近铜边与筛查', f='保护与单点开路')
LIMITS = dict(
    b='晶振记录来自评测时捕获的对象结果。电阻用唯一候选核对。三类无样本项和 1409 Ω、1410 Ω 两个阈值探针均不计入分母。',
    c='规则引擎显式加载合成资料。默认审查不会加载这份资料。缺型号时只保留器件级结论，不能填补 Q1b 的 U1 缺口。',
    d='路径查询保留各端点的铜连接证据。主路角色取自工况，铜颈与直流铜损由评估脚本推导。限定单层串联线段，不判断并联分流与板外回路。',
    e='测量接口给出对象、层和距离，矩形边缘坐标由评估脚本推导。电压规则与合成下限分列。投影零距离不能证明同层接触，二维读数不能签认绝缘。',
    f='原查询只解释网表关系。评估脚本按单源、理想双向导通模型追踪正电源。每次只断开一个元件，无法判断实际供电、回流、额定值或熔断能力。')
CHECK = {'xtal-load-caps': '晶振负载', 'param-value-mpn-match': '标值与型号',
         'pwr-supply-on-known-domain': '供电域', 'pwr-domain-vs-range': '电压范围',
         'conn-nc-and-must-connect': '必接脚', 'pcb net-path': '回流路径',
         'single_fault': '单点失效', 'high_current': '大电流', 'insulation': '绝缘',
         'supply': '供电路径', 'return': '回流路径', 'sense': '采样路径', 'neck': '主回路铜颈',
         'loss': '线段铜损', 'same': '同层最近对', 'projection': '投影最近对', 'screen': '独立筛查',
         'ipc': '电压间距规则', 'relation': '原始网表关系', 'coverage': '保护覆盖'}
ORIGIN = {'entry': '现有入口', 'evaluation': '评估推导', 'scope': '范围外'}
RESULT = {'series': '必经 F1', 'bypass': '有旁路', 'absent': '原本无路', 'lost': '新失去路径',
          'retained': '仍可达', 'pending': '未运行', 'silent': '未告警', 'none': '未列关系',
          'same-net': '同网', 'unknown-pin': '缺引脚', 'located': '已定位', 'estimated': '已估算',
          'NOT_EXERCISED': '无样本', 'NOT_PROVEN': '未证实', 'CONNECTED': '已连接', 'unknown': '待核',
          'UNKNOWN': '待核', 'ALERT': '告警', 'fail': '低于下限', 'pass': '达到下限'}
GAPS = {'mpn-undecodable': '型号不可解码', 'shelf-part-unknown': '器件资料', 'domain-unknown': '供电域来源',
        'pour_excluded': '铺铜未参与', 'no_copper_bridge': '无桥接铜证据', 'supply': '供电路径', 'return': '回流路径',
        'copper_um': '铜厚', 'current_a': '电流', 'HV.voltage': 'HV 电压', 'insulationType': '绝缘类型',
        'same_layer': '同层对象', 'protection': '保护用途', 'U2.1': '目标引脚'}
INTRO = '仅限五批合成开发样本。各批独立计数，执行过仍可能缺证。无整板覆盖率、留出集结果或产品签核。'


def _overview(b, m):
    if b in 'bc':
        done, miss = m['execution'], m['missed']
        return (f"{done['n']}/{done['d']} 项有记录，{m['unknown_or_unproven']} 项缺证。"
                f"已标缺陷漏检 {miss['n']}/{miss['d']}")
    if b == 'd':
        return (f"{m['connected']}/{m['queries']} 次路径查询证实连接。{m['controls']} 组中 "
                f"{m['located']} 组定位铜颈，{m['estimates']} 组估算铜损")
    if b == 'e':
        s = m['screen']
        return (f"{m['same_layer']}/{m['controls']} 组有同层读数。筛查低于下限 {s['fail']}，"
                f"达到 {s['pass']}，待核 {s['unknown']}，未运行 {s['pending']}")
    c = m['coverage']
    return (f"{m['loads']} 项负载观测，必经 {c['series']}，旁路 {c['bypass']}，原无路 {c['absent']}，"
            f"待核 {c['unknown']}。另计 {m['simulations']} 项开路影响")


def _fields(r):
    label = CHECK.get(r['check'], r['check'].replace('open:', '单点开路 · '))
    execution = '已执行' if r['executed'] else ('未执行' if r['eligible'] else '无适用样本')
    result = RESULT.get(r['result'], r['result'])
    if r.get('severity'):
        result += ' ' + r['severity']
    if r.get('match') == 'missed':
        result += ' · 漏检'
    gaps = '、'.join(GAPS.get(g, g.replace('states.', '状态 ')) for g in r['gaps'])
    return [r['case'], label, r['object'] or '—', ORIGIN[r['origin']], execution, result, r['basis'],
            r['note'], gaps or '—']


def _attention(r):
    if r.get('match') == 'missed':
        return 'miss'
    if r['gaps'] or not r['executed']:
        return 'gap' if r['eligible'] else 'scope'
    return 'flag' if r['result'] in ('ALERT', 'WARN', 'lost', 'fail') else 'read'


def _links(r, url):
    names = {'eval.json': '评测'}
    return [(names.get(p, '对象' if 'outcomes' in p else '原件'), url + quote(p)) for p in r['evidence']]


def render(data, relative):
    md = ['# 068Q1g · 逐对象覆盖矩阵', '', INTRO, '', '[筛选与搜索](report.html) · [结构化记录](summary.json)', '',
          '已执行表示对应入口或评估过程有运行记录。规则未告警不代表对象通过。缺证按检查项计，可与已执行重叠。', '',
          '| 批次 | 对象 | 本批读数 |', '|---|---|---|']
    cards, sections = [], []
    for b, batch in data['batches'].items():
        title = TITLES[b]
        text = _overview(b, batch['metrics'])
        url = quote(relative) + '/' + batch['source'] + '/'
        md.append(f'| [Q1{b}]({url}report.md) | {title} | {text} |')
        cards.append(f'<button data-batch="{b}" aria-pressed="false"><b>Q1{b}</b><strong>{title}</strong>{text}</button>')
        links = [('来源报告', 'report.md'), ('原始摘要', 'summary.json'), ('输入清单', 'inputs.json')]
        body = ['', f'## Q1{b} · {title}', '', LIMITS[b], '',
                ' · '.join(f'[{name}]({url}{p})' for name, p in links), '',
                '| 检查项 | 应查 | 已执行 | 未执行 | 缺证 |', '|---|---:|---:|---:|---:|']
        for k, v in batch['counts'].items():
            if v['eligible']:
                body.append(f"| {CHECK.get(k, k)} | {v['eligible']} | {v['executed']} | {v['not_executed']} | {v['gaps']} |")
        body += ['', '| 样本 | 检查项 | 对象 | 来源 | 执行 | 结果 | 依据 | 读数 | 缺口 | 证据 |', '|---'*10+'|']
        rows = []
        for r in batch['rows']:
            fields = _fields(r)
            refs = _links(r, url)
            source = f"摘要第 {r['source_row'] + 1} 行"
            body.append('| ' + ' | '.join(x.replace('|', '\\|') for x in fields) + ' | ' +
                        ' · '.join(f'[{label}]({path})' for label, path in refs + [(source, url+'summary.json')]) + ' |')
            case, check, obj, origin, ran, result, basis, note, gap = map(escape, fields)
            evidence = ' '.join(f'<a href="{path}">{label}</a>' for label, path in refs)
            extra = escape(' '.join([r['check'], r['result'], *r['gaps']]), quote=True)
            rows.append(f'''<tr data-kind="{_attention(r)}" data-origin="{r['origin']}" data-keys="{extra}">
<td><b>{obj}</b><small>{case}</small></td><td>{check}<small>{basis}</small></td>
<td>{origin}<small>{ran}</small></td><td><span>{result}</span></td>
<td>{note}</td><td>{gap}</td><td>{evidence}<small><a title="{source}" href="{url}summary.json">rows[{r['source_row']}]</a></small></td></tr>''')
        navbar = '　'.join(f'<a href="{url}{p}">{name}</a>' for name,p in links)
        sections.append((body, f'''<section id="q1{b}"><h2>Q1{b}　{title}</h2><div>{navbar}</div>
<p>{LIMITS[b]}</p><div class="scroll"><table><thead><tr><th>对象 / 样本</th><th>检查 / 依据</th>
<th>来源 / 执行</th><th>结果</th><th>读数与解释</th><th>缺口</th><th>证据</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div></section>'''))
    for body, _ in sections:
        md.extend(body)
    html = (_HEAD + INTRO + '</p><div class="cards">' + ''.join(cards) + '</div>' + _FILTER +
            ''.join(html for _, html in sections) + _END)
    return '\n'.join(md) + '\n', html


_HEAD = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>068Q1g · 逐对象覆盖矩阵</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:1660px;padding:32px 4%;background:#f4f6f5;color:#183346;font:15px/1.6 "Segoe UI","Microsoft YaHei",sans-serif}
a{color:#006858;text-underline-offset:3px}header{display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;color:#35655d}
h1{font-size:clamp(25px,3vw,36px);margin:16px 0 0}h2{font-size:21px;margin:0 0 6px}p{color:#486070;margin:5px 0 18px}
.cards{display:grid;grid-template-columns:repeat(5,1fr);gap:10px}button,select,input{font:inherit;color:inherit;border:1px solid #c2d1ce;border-radius:7px;background:white;padding:8px 12px}
button,select{cursor:pointer}button:hover,button[aria-pressed=true]{background:#e0f3ec;border-color:#127662}.cards button{font-size:14px;text-align:left;align-content:start;padding:15px}
.cards strong{display:block;font-size:17px;color:#132f43;margin:4px 0 8px}.cards b{color:#007666;letter-spacing:1px}
aside{margin:17px 0 0;padding:10px 14px;border-left:4px solid #b26d13;background:#fff5de;color:#693a09}
nav{display:flex;align-items:center;flex-wrap:wrap;gap:9px;position:sticky;top:0;background:#f4f6f5;padding:16px 0;z-index:1}input{flex:1;min-width:180px}output{font-size:14px;color:#42625f}
section{background:white;border:1px solid #dce4e3;border-radius:10px;padding:22px;margin-bottom:24px}section>div,section p{font-size:14px}
.scroll{overflow:auto}table{width:100%;min-width:1030px;border-collapse:collapse;table-layout:fixed}td,th{text-align:left;vertical-align:top;padding:12px 9px;border-top:1px solid #dbe4e4;overflow-wrap:anywhere}
th{background:#eaf0f0}th:first-child,th:nth-child(2){width:16%}th:nth-child(3),th:nth-child(4),th:nth-child(6){width:11%}th:last-child{width:10%}
small{display:block;color:#536878;font-size:13px;margin-top:3px}tr:hover{background:#f7fbfa}td span{display:inline-block;border-radius:4px;padding:1px 6px;background:#edf2f6}
[data-kind=miss] span,[data-kind=flag] span{color:#932d1a;background:#ffe5dc}[data-kind=gap] span{color:#784700;background:#fff0c4}
@media(max-width:1010px){.cards{grid-template-columns:repeat(2,1fr)}nav{position:static}section{padding:12px}}
@media print{nav,.cards{display:none}body,section{padding:0}table{min-width:0;font-size:10px}small{font-size:9px}td,th{padding:4px}tr{break-inside:avoid}}
</style><header><b>BOARDWISE　 /　 审查质量　 ·　 068Q1g</b><div><a href="report.md">Markdown</a>　　 <a href="summary.json">JSON</a></div></header>
<h1>逐对象覆盖矩阵</h1><p>'''
_FILTER = '''<aside><b>优先核对</b>　R1 的 1 kΩ 与型号对应的 470 Ω 不符，现有规则返回 OK。换用独立主控资料、增加其他批次样本，都不能消除这项漏检。 <button id="miss">查看漏检</button></aside>
<nav><input id="search" type="search" placeholder="搜索样本、对象、规则或证据缺口" aria-label="搜索矩阵">
<select id="origin" aria-label="证据来源"><option value="">全部来源</option><option value="entry">现有入口</option><option value="evaluation">评估推导</option><option value="scope">无适用样本</option></select>
<select id="kind" aria-label="记录类型"><option value="">全部记录</option><option value="gap">缺证或待核</option><option value="miss">漏检</option><option value="flag">告警、低于下限或失去路径</option></select>
<button id="reset">重置</button><output aria-live="polite"></output></nav>
<p>点击上方批次可筛选。已执行表示有运行记录，未告警不能推断通过。证据栏的 rows[n] 指向该批摘要的数组下标。</p>'''
_END = '''<script>
const $=s=>document.querySelector(s), cards=[...document.querySelectorAll('[data-batch]')];
const search=$('#search'),kind=$('#kind'),origin=$('#origin');let batch='';
function show(){
 const term=search.value.trim().toLowerCase();let found=false;
 cards.forEach(c=>c.setAttribute('aria-pressed',String(batch===c.dataset.batch)));
 for(const section of document.querySelectorAll('section')){
  let any=false;
  for(const row of section.querySelectorAll('tbody tr')){
   row.hidden=!!((batch&&section.id!=='q1'+batch)||(kind.value&&row.dataset.kind!==kind.value)||
   (origin.value&&row.dataset.origin!==origin.value)||!(row.textContent+' '+row.dataset.keys).toLowerCase().includes(term));
   any ||= !row.hidden;
  }section.hidden=!any;found ||= any;
 }$('output').textContent=found?(batch?'Q1'+batch:'全部批次'):'没有匹配记录';
}
function reset(){search.value=kind.value=origin.value=batch='';show()}
cards.forEach(c=>c.onclick=()=>{batch=batch===c.dataset.batch?'':c.dataset.batch;show()});
$('#reset').onclick=reset;$('#miss').onclick=()=>{reset();kind.value='miss';show()};
search.oninput=kind.onchange=origin.onchange=show;show();
</script></html>'''
