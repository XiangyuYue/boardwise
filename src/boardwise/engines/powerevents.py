"""Discrete DC states and declared delay budgets, with upstream provenance."""
from collections import Counter
from decimal import Decimal
import re

from .powerbudget import _fmt, _quantity, _ref, _STAGES
from .powerconversion import solve
from .reviewfront import _text

_FIELDS = ('StartupCurrent','ReadyTime','RequiredBy','TransferGap','HoldCapacitance','HoldIsolated')
_TIME = {'s':1e6,'ms':1e3,'us':1}
_CAP = {'F':1e6,'mF':1e3,'uF':1,'nF':.001}
_NAMES = dict(reachable='有通路',lost='供电通路中断',risk='有超限风险',unknown='缺证')


def declarations(model):
    rows = {}
    for ref,c in model.components.items():
        props = c.props or {}
        row = {key:props['Boardwise.'+key] for key in _FIELDS if 'Boardwise.'+key in props}
        if row:
            rows[ref]={k:v if isinstance(v,str) and len(v)<=48 else None for k,v in row.items()}
    return rows


def _read(value, units):
    if isinstance(value,str):
        m=re.fullmatch(r'(\d{1,9}(?:\.\d{1,9})?)\s*([a-zA-Z]+)',value.strip().replace('µ','u').replace('μ','u'))
        if m and m[2] in units:
            return float(m[1])*units[m[2]]


def _hold(before, data):
    # C in uF, I in A, result in us. No shared capacitor or back-driven bus.
    gap = _read(data.get('TransferGap'),_TIME)
    cap = _read(data.get('HoldCapacitance'),_CAP)
    low,voltage,amps = (before.get(k) for k in ('min_v','voltage_v','current_a'))
    if (data.get('HoldIsolated')!='yes' or not cap or gap is None or not amps or not low
            or voltage is None or voltage<low or before['state']!='reachable'):
        return None
    ideal = float(Decimal(str(cap))*(Decimal(str(voltage))-Decimal(str(low)))/Decimal(str(amps)))
    return dict(ideal_us=ideal,margin_us=ideal-gap,gap_us=gap,
                status='insufficient' if gap>ideal else 'upper_bound_only')


def _trace(pin, raw, stages, declared, startup):
    row = raw['loads'][pin]
    chain,reasons,seen=[],[],set()
    risks,unknown,lost = [],[],False
    current = pin
    ready = 0.
    while current:
        if current in seen:
            unknown.append('循环依赖')
            break
        seen.add(current)
        load = raw['loads'].get(current,{})
        if load.get('status')=='unpowered':
            lost=True
            reasons.append(f'{current} 无可用供电通路')
            break
        route=load.get('route')
        if not route:
            unknown.append(f'{current} 供电入口或路径未证')
            break
        source=route[0]
        ref=_ref(source)
        chain.extend(reversed(route))
        if load.get('status')=='over':
            risks.append(f'{current} 电压越界')
        elif load.get('status')!='within' or load.get('current_a') is None:
            unknown.append(f'{current} 输入范围、电流或压降未证')
        for name in route:
            item=raw['sources' if name==source else 'segments'].get(name,{})
            if item.get('status')=='over':
                risks.append(f'{name} 电流或功耗超限')
            elif item.get('status') not in ('within','calculated'):
                unknown.append(f'{name} 额定值或压降未证')
        if startup:
            delay=_read(declared.get(ref,{}).get('ReadyTime'),_TIME)
            ready=ready+delay if delay is not None and ready is not None else None
        if ref not in stages:
            break
        stage=raw['stages'].get(ref,{})
        if stage.get('status')=='over':
            risks.append(f'{ref} 压差、转换方向或耗散越界')
        elif stage.get('status')!='within':
            unknown.append(f'{ref} 转换工作点或热条件未证')
        current=stages[ref]['input']
    extra={}
    if startup and not lost:
        data=declared.get(_ref(pin),{})
        deadline=_read(data.get('RequiredBy'),_TIME)
        if ready is not None and chain and current in raw['loads'] and raw['loads'][current].get('route'):
            extra['ready_ms']=ready/1000
        if deadline is not None and 'ready_ms' in extra:
            extra['timing_margin_ms']=(deadline-ready)/1000
            if deadline<ready:
                risks.append(f'{pin} 启动就绪晚于要求')
        elif 'RequiredBy' in data:
            unknown.append(f'{pin} 启动延时或期限未证')
    state='lost' if lost else 'risk' if risks else 'unknown' if unknown else 'reachable'
    return dict(chain=chain,state=state,reasons=reasons if lost else risks+unknown,
                voltage_v=None if lost or unknown or risks else row.get('voltage_v'),
                current_a=row.get('current_a'), min_v=row.get('min_v'),**extra)


def analyze(stages,plans,fields,ambiguous,declared):
    keys = set().union(*(p.keys() for p in plans))
    cases,gaps={},[]
    doc = dict(schema='boardwise.powerEvents/1',inputs=declared,cases=cases,gaps=gaps)
    pins = {pin for p in plans for pin in p['before'][0]['loads']}
    starts = {pin:_quantity(declared.get(_ref(pin),{}).get('StartupCurrent'),'A') for pin in pins}
    if len(keys)*max(1,len(pins))*max(len(stages),1)>8192 or len(keys)>128 or len(pins)>256:
        gaps.append('组合超出事件联算上限，保留分区明细')
    else:
        for key in ['before','startup','break_first','make_first','after',*sorted(k for k in keys if k.startswith('open:'))]:
            if key!='startup' and key not in keys:
                continue
            startup=key=='startup'
            raw=solve(stages,plans,fields,ambiguous,'maximum','before' if startup else key,starts if startup else None)
            loads={pin:_trace(pin,raw,stages,declared,startup) for pin in raw['loads']}
            for pin in sorted(pins-loads.keys()):
                loads[pin]=dict(chain=[],state='unknown',voltage_v=None,reasons=raw['gaps'])
            if key!='before':
                for pin,row in loads.items():
                    if row['state']=='lost':
                        row['prior_chain']=cases['before']['loads'][pin]['chain']
                        row['event']=key
            if key=='break_first':
                for pin,row in loads.items():
                    data=declared.get(_ref(pin),{})
                    if row['state']=='lost' and data.keys() & {'HoldCapacitance','TransferGap'}:
                        if info:=_hold(cases['before']['loads'][pin],data):
                            row['hold']=info
                        else:
                            gaps.append(f'{pin} 缺少隔离、有效电容、断开时长或稳态依据')
            failed = {s['output'] for s in stages.values() if loads.get(s['input'],{}).get('state')=='lost'}
            cases[key]=dict(loads=loads,sources={k:v for k,v in raw['sources'].items() if k not in failed},
                            gaps=raw['gaps'])
    counts=Counter(v['state'] for c in cases.values() for v in c['loads'].values())
    doc['counts']={k:counts[k] for k in _NAMES}
    return doc


def render(doc):
    lines=['### 启动、切换与故障传播','',
           '启动按同时达到声明需求和逐级就绪延时估算，其他状态按最大需求。通路中断后仅估算已声明隔离的理想恒流电容保持上界。未模拟波形、保护动作或自动恢复。','']
    for key,case in doc['cases'].items():
        title = '启动' if key=='startup' else _STAGES.get(key,'单独断开 '+key[5:])
        lines.append(f"- **{_text(title)}**")
        for pin,row in case['loads'].items():
            if key.startswith('open:') and row==doc['cases']['before']['loads'][pin]:
                continue
            path = ' ← '.join(map(_text,[pin,*row['chain']]))
            if row.get('prior_chain') and not row['chain']:
                path+='（原路径经 '+' ← '.join(map(_text,row['prior_chain']))+'）'
            lines.append(f"  - {path}　{_NAMES[row['state']]}　"+'、'.join(map(_text,row['reasons'])))
            if 'timing_margin_ms' in row:
                lines.append(f"    - 就绪 {_fmt(row['ready_ms'])} ms，时间余量 {_fmt(row['timing_margin_ms'])} ms")
            if item:=row.get('hold'):
                lines.append(f"    - 理想保持上界 {_fmt(item['ideal_us'])} µs，切换间隔 {_fmt(item['gap_us'])} µs，余量 {_fmt(item['margin_us'])} µs")
        if key=='startup':
            for pin,source in case['sources'].items():
                lines.append(f"  - {_text(pin)} 启动需求 {_fmt(source['current_a'],1000)} mA")
    lines.extend('- '+_text(g) for g in doc['gaps'])
    return [*lines,'']
