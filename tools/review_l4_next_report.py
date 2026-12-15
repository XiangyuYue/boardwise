"""Render sealed observations, local geometry and unresolved quantities offline."""
from collections import Counter
from hashlib import sha256
from html import escape
import json
from pathlib import Path


ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'evidence/l4_next/eval'
OUT=ROOT/'outputs/review/l4_next'


def read(name):
    return json.loads((DATA/name).read_text('utf8'))


def e(value):
    return escape(str(value),quote=True)


def value(v):
    if type(v) is bool:
        return '是' if v else '否'
    return e(v) if v is not None else '未确认'


def record(group,state,title,detail,body):
    return (f'<details class="row" data-group="{group}" data-state="{state}"><summary>'
            f'<span class="tag {state}">{dict(ok="相符",weak="清单未列",skip="未评分",bad="不符",gap="缺证",fact="已采纳",ref="仅供参考")[state]}</span>'
            f'<strong>{e(title)}</strong><span class="detail">{e(detail)}</span></summary><div class="body">{body}</div></details>')


def observations(group):
    labels=dict(observation='观察',defect='缺陷',exception='例外',gap='缺口')
    metrics=dict(source='供电入口',load='负载',module='功能',missing_current='最大电流缺证',rule='规则')
    source=DATA.parent/'followup/fresh' if group=='post' else DATA/group
    for file in sorted(source.glob('case-*.json')):
        c=read(file)
        for x in c['rows']:
            state={'match':'ok','unscored':'skip','mismatch':'bad'}[x['status']]
            if state=='ok' and x['proof']=='端点清单无该脚':
                state='weak'
            pin=x['ref']+('.'+str(x['pin']) if x.get('pin') else '')
            expected=x['expected'] if x['metric']!='rule' else x['label']=='defect'
            detail=f"{c['family']} · {x['risk']} · {labels[x['label']]}"
            body=(f"<b>预期 {value(expected)}　实际 {value(x['actual'])}</b>"
                  f"<p>程序依据　{e(x.get('proof') or '缺少可计分的证据')}</p>"
                  f"<p>独立标注　{e(x['basis'])}</p><small>{e(x['id'])} · {e(x['expected'])} · {e(c['sha256'])}</small>")
            yield record(group,state,f"{pin}　{metrics[x['metric']]}",detail,body)


def archive(group):
    for b in read('detail.json'):
        board=f"{b['sha256'][:8]} · {b['board'] or '单板网表'}"
        if group=='path':
            for p in b['paths']:
                body=''.join('<p>'+e(g)+'</p>' for g in p['gaps'])
                for leg in p['legs']:
                    body+=f"<b>{e(leg['net'])}　{e(leg['start'])} → {e(leg['end'])}</b><ul>"
                    for t in leg['straight_tracks']:
                        body+=f"<li>{e(t['id'])}　{t['length_mil']:.5g} mil ÷ {t['width_mil']:.5g} mil ≈ {t['squares']:.5g} 方</li>"
                    body+='</ul>'
                body+='<small>直线记录可能重复出现或属于并联路径，不能直接相加推算回路电阻。</small>'
                detail=board+(' · 有局部尺寸' if p['legs'] else ' · 无可用直线记录')
                yield record(group,'gap',p['source']+' → '+p['load'],detail,body)
        elif group=='fact':
            for f in b['facts']:
                state={'adopted':'fact','reference':'ref','conflict':'bad','confirmed':'ok','geometry':'fact'}[f['decision']]
                title=f"{f['pin']}　{f['field']}　{f['value']}"
                body=f"<p>{e(f['condition'])}</p><p>{e(f['source'])}</p><small>{e(f.get('url',''))}　{e(f.get('sha256',''))}</small>"
                yield record(group,state,title,f['mpn']+' · '+board,body)
        elif group=='current':
            for pin,d in b['demands'].items():
                if d['missing_current']:
                    kind={'rail':'入口或供电轨','port':'外接端口'}.get(d.get('scope'),'负载脚')
                    yield record(group,'gap',f"{pin}　{d['net']}",kind+' · '+board,f"<p>{e(d['basis'])}</p><small>{e(b['sha256'])}</small>")


def main():
    followup=DATA.parent/'followup'
    for folder in [DATA,followup]:
        seal=read(folder/'fresh-seal.json')
        if {f.relative_to(folder).as_posix() for f in folder.rglob('*.json') if f.name!='fresh-seal.json'}!=set(seal):
            raise ValueError('incomplete evidence set')
        for f,d in seal.items():
            if sha256((folder/f).read_bytes()).hexdigest()!=d:
                raise ValueError('changed '+f)
    if read('fresh/sources.json')!=read(followup/'fresh/sources.json'):
        raise ValueError('different projects')
    def annotations(folder):
        return [(case['sha256'],{k:r.get(k) for k in ('id','ref','pin','metric','label','risk','expected','basis')})
                for file in sorted((folder/'fresh').glob('case-*.json')) for case in [read(file)] for r in case['rows']]
    if annotations(DATA)!=annotations(followup):
        raise ValueError('different observations')
    result=read('result.json')
    scores={s['sample']:s['score'] for s in result['samples']}
    scores['post']=read(followup/'fresh/summary.json')
    groups=dict(fresh='首次评分',post='修复回归',first='首批回归',second='补测回归',path='PCB 回路',fact='手册参数',current='电流缺口')
    lists={k:list(observations(k) if k in scores else archive(k)) for k in groups}
    for k,r in scores.items():
        assert r['total']==len(lists[k]) and not r['errors']
    a=result['archive']
    assert len(lists['current'])==a['demand_gaps'] and len(lists['path'])==a['pairs']
    assert len(lists['fact'])==sum(a['decisions'].values())
    buttons=''.join(f'<button type="button" data-key="{k}" aria-pressed="{str(k=="fresh").lower()}">{v}　{len(lists[k])}</button>' for k,v in groups.items())
    rows=''.join(''.join(v) for v in lists.values())
    r=scores['fresh']
    cards=''.join(f'<article><small>{e(k)}</small><b>{e(v)}</b></article>' for k,v in [
        ('新样本执行',f"{r['executed']} / {r['total']}"),('已执行中相符',f"{r['correct']} / {r['executed']}"),
        ('高风险缺陷召回', '缺少真值' if not r['high_risk_recall']['d'] else f"{r['high_risk_recall']['n']} / {r['high_risk_recall']['d']}"),
        ('实际归档完整铜阻',f"{a['estimated']} / {a['pairs']}")])
    messages={k:f"{v['families']} 个项目族，执行 {v['executed']}/{v['total']}，相符 {v['correct']} 项，不符 {v['wrong']} 项。清单未列按既定口径计分，仅代表未列为端点。" for k,v in scores.items()}
    messages['post']='同一批样本已解封，仅用于开发回归。'+messages['post']
    messages['second']=messages['second'].replace('4 个项目族','3 个项目的 4 张图')
    messages.update(path='每行是一对入口和负载。展开可查看未能估算整条回路铜阻的原因及局部走线尺寸。',
                    fact='参数按板和引脚记录。仅供参考的条件电流不会计入整板预算。',current='同一供电轨、外接端口与负载可能同时列出。缺证不能按零电流计算。')
    html='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Boardwise · M9 后续复验</title><style>
*{box-sizing:border-box}body{margin:0;background:#f2f5f7;color:#122f3d;font:15px/1.65 system-ui,"Microsoft YaHei",sans-serif}main{width:min(1150px,94%);margin:auto;padding:34px 0 80px}header{border-top:5px solid #137873;padding:20px 24px;background:#092f40;color:white;border-radius:8px}h1{font-size:clamp(22px,4vw,32px);margin:3px 0 9px}header small{color:#90e5d8;letter-spacing:2px}header p{margin:0;color:#d4e6ed}section{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:12px 0 25px}article,details{background:white;border:1px solid #dae3e7;border-radius:7px}article{padding:14px 18px}article b{display:block;font-size:25px}small,.detail,#note{color:#455f6b}nav,.filter{display:flex;flex-wrap:wrap;gap:8px}button,input,select{font:inherit;color:inherit;background:white;border:1px solid #b9cbd1;border-radius:6px;padding:7px 12px}button{cursor:pointer}button[aria-pressed=true]{background:#086764;border-color:#086764;color:white}.filter{align-items:center;margin:15px 0 10px}input{flex:1;min-width:160px}#note{font-size:14px}details{margin:6px 0}summary{cursor:pointer;display:grid;grid-template-columns:90px minmax(180px,1fr) 46% 20px;align-items:center;gap:10px;padding:13px 17px}summary:after{content:'＋';color:#19746e}details[open] summary:after{content:'−'}summary:hover{background:#f5fbfc}summary strong{overflow-wrap:anywhere}.tag{font-size:13px;text-align:center;border-radius:5px;color:#07655e;background:#def5ed;padding:3px}.weak,.skip,.gap,.ref{color:#814503;background:#fff1d9}.bad{color:#9c2922;background:#ffe6df}.detail{font-size:14px;overflow-wrap:anywhere}.body{overflow-wrap:anywhere;border-top:1px solid #dce6eb;padding:15px 20px;background:#fbfdfd}.body p{margin:7px 0}footer{margin-top:24px;overflow-wrap:anywhere}a{color:#006d65} @media(max-width:760px){section{grid-template-columns:1fr 1fr}summary{grid-template-columns:74px 1fr 16px;padding:10px;gap:6px}.detail{grid-row:2;grid-column:2/-1}article{padding:10px}button{font-size:14px}header{padding:15px}}
</style><main><header><small>BOARDWISE　/　离线审查　·　2026.12.15</small><h1>M9 后续复验　·　L4 仍缺证</h1><p>新样本与开发回归分开统计。展开每行可核对证据，机器标注仍待工程师签核。</p></header>
<section>'''+cards+'''</section><nav>'''+buttons+'''</nav><div class="filter"><input id="query" placeholder="搜索位号、网络、型号或依据" aria-label="搜索证据"><select id="status" aria-label="按状态筛选"><option value="">全部状态</option><option value="skip">未评分</option><option value="weak">清单未列</option><option value="bad">不符</option><option value="ok">相符</option><option value="gap">缺证</option><option value="fact">已采纳</option><option value="ref">仅供参考</option></select><span id="count" aria-live="polite"></span></div><p id="note"></p><div id="rows">'''+rows+'''</div><footer><a href="acceptance.md">验收记录与复跑方法</a>　·　<small>冻结标识 '''+sha256((DATA/'version.json').read_bytes()).hexdigest()+'''</small></footer></main><script>
const notes='''+json.dumps(messages,ensure_ascii=False)+''';
let group='fresh';const byId=id=>document.getElementById(id),query=byId('query'),state=byId('status');
const rows=Array.from(document.querySelectorAll('details')),buttons=Array.from(document.querySelectorAll('button'));
function show(){let n=0;for(const row of rows){row.hidden=row.dataset.group!==group||(state.value&&state.value!==row.dataset.state)||!row.textContent.toLowerCase().includes(query.value.trim().toLowerCase());if(!row.hidden)n++}
byId('count').textContent='显示 '+n+' 条';byId('note').textContent=notes[group];for(const b of buttons)b.setAttribute('aria-pressed',String(b.dataset.key===group))}
for(const b of buttons)b.onclick=()=>{group=b.dataset.key;query.value='';state.value='';show()};query.oninput=state.onchange=show;show();
</script></html>'''
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'index.html').write_text(html,encoding='utf8')
    print({k:len(v) for k,v in lists.items()})


if __name__=='__main__':
    main()
