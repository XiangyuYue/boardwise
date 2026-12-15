"""Conditional DC load flow on previously verified radial region plans."""
from collections import Counter, defaultdict
from decimal import Decimal
import math
import re

from ..core.model import is_ground_net
from .powerbudget import _case, _quantity, _ref, _fmt, _LABEL, _MODES
from .powerroles import assembly_uncertain
from .reviewfront import _text


LIMITS = ['转换级按已稳压的输出需求反推。LDO 加接地电流，降压和升压按已含静态损耗的总效率。',
          '工作点只适用于所给工况。压差不足或超限时不保证输出。结温按声明板况的稳态热阻估算，未计热耦合和瞬态。']
_DATA = ('Converter','Efficiency','QuiescentCurrent','Dropout','AmbientTemperature',
         'ThermalResistance','MaxJunctionTemperature')


def identify(model, roles, facts):
    inputs, outputs = defaultdict(list), defaultdict(list)
    for ends,by_ref in [(roles.loads,inputs),(roles.sources,outputs)]:
        for end in ends:
            by_ref[_ref(end.pin)].append(end)
    stages = {}
    fixed_ldos = {_ref(f['pin']) for f in facts if f['field']=='SupplyVoltage'
                  and f['decision']!='conflict' and f['mpn']=='TLV75533PDBVR'}
    for ref,part in model.components.items():
        props = part.props or {}
        settings = {k:props['Boardwise.'+k] for k in _DATA if 'Boardwise.'+k in props}
        supported = ref in fixed_ldos
        if ref in inputs and ref in outputs and 'Converter' not in settings and not supported:
            # Preserve the input dependency even where efficiency, thermal data
            # and converter type are absent. Never drive a rail from SW alone.
            value = (part.value or '').strip().upper()
            if value in ('LDO','BUCK','BOOST'):
                settings['Converter']={'LDO':'LDO','BUCK':'Buck','BOOST':'Boost'}[value]
            elif any(k in props for k in ('Boardwise.SupplyVoltage','Boardwise.CurrentLimit')):
                settings['Converter']=None
        if not settings and not supported:
            continue
        if 'Converter' not in settings and not supported and ref not in outputs:
            continue
        kind = settings.get('Converter','LDO' if supported else None)
        gaps = []
        if kind not in ('LDO','Buck','Boost') or (supported and kind!='LDO') or (
                str(part.value or '').strip() in ('LDO','Buck','Boost') and kind!=part.value.strip()):
            gaps.append('转换类型未证或与手册冲突')
        if (len(inputs[ref])!=1 or len(outputs[ref])!=1 or assembly_uncertain(part)
                or not all(e.certain and e.net for e in inputs[ref]+outputs[ref])):
            gaps.append('输入、输出或装配未唯一核实')
        a,b = [ends[ref][0] if len(ends[ref])==1 else None for ends in (inputs,outputs)]
        grounds = [p.net for p in part.pins if (p.name or '').strip().upper() in ('GND','AGND','PGND','VSS')]
        if not grounds or not all(net and is_ground_net(net) and net not in (model.unproven_nets or ()) for net in grounds):
            gaps.append('转换器地脚未证')
        if any((p.name or '').upper() in ('EN','ENABLE','SHDN','ON','/EN','EN#') and
               (not a or p.net!=a.net or p.name.upper() not in ('EN','ENABLE','ON')) for p in part.pins):
            gaps.append('使能工况未证')
        stages[ref] = dict(kind=kind if isinstance(kind,str) else None,input=a.pin if a else None,
                           output=b.pin if b else None, gaps=gaps,
                           basis='TI SBVS320D' if supported else 'Boardwise.Converter' if 'Boardwise.Converter' in props else '器件标注与输入输出脚',
                           settings={k:v if isinstance(v,str) and len(v)<=48 else None for k,v in settings.items()})
    return stages


def _si(value,unit):
    x = _quantity(value,unit)
    return None if x is None else float(x)


def _unit(value,unit):
    if isinstance(value,str) and len(value)<=48:
        m = re.fullmatch(r'(-?\d{1,8}(?:\.\d{1,9})?)\s*'+re.escape(unit),value.strip())
        if m:
            return float(m[1])


def _stage(settings, data, vin, amps):
    params, kind = settings['settings'],settings['kind']
    gaps = list(settings['gaps'])
    vout = _si(data.get('SupplyVoltage'),'V')
    result = dict(input_v=vin,output_v=vout,input_a=None,output_a=amps,efficiency=None,loss_w=None,
                  headroom_v=None,junction_c=None,junction_margin_c=None,power_margin_w=None,
                  status='unknown',gaps=gaps)
    if not vin or vin<=0 or not vout or amps is None or amps<0:
        gaps.append('输入端电压、输出电压或负载需求未证')
    if 'LoadCurrent' in data or 'PeakCurrent' in data:
        gaps.append('转换器已声明输入需求，未叠加反推值')
    if gaps:
        return result
    headroom = None
    if kind=='LDO':
        iq = _si(params.get('QuiescentCurrent'),'A')
        dropout = _si(params.get('Dropout'),'V')
        if settings['basis']=='TI SBVS320D' and amps==.5:
            result['dropout_basis']='TI SBVS320D p.6，DBV 3.3 V，500 mA，−40 至 125 °C 最大压差 238 mV'
            if 'Dropout' in params and (dropout is None or dropout < .238):
                gaps.append('所给压差不能覆盖手册最大值')
            dropout = max(.238, dropout or 0.)
        result['dropout_v']=dropout
        if iq is None or 'Efficiency' in params:
            gaps.append('LDO 需单独声明静态电流，不接受总效率')
            return result
        current = math.fsum([amps,iq])
        if dropout is None:
            gaps.append('缺少对应负载的压差要求')
        else:
            headroom = round(vin-vout-dropout,12)
    else:
        eta = _unit(params.get('Efficiency'),'%')
        if eta is None or not 0 < eta <= 100 or 'QuiescentCurrent' in params or not amps:
            gaps.append('需非零负载及包含静态电流的总效率，范围 (0,100]%')
            return result
        if (kind=='Buck' and vin<=vout) or (kind=='Boost' and vin>=vout):
            gaps.append('输入输出电压与转换方向冲突')
            result['status']='over'
            return result
        current = vout*amps/(vin*eta/100)
    if not math.isfinite(current) or current>1e12:
        gaps.append('电流超出联算范围')
        return result
    result.update(input_a=current,headroom_v=headroom)
    if vin<vout and kind=='LDO':
        result['status']='over'
        gaps.append('LDO 输入低于输出，无法维持稳压')
        return result
    loss = max(0.,vin*current-vout*amps)
    result.update(loss_w=loss,efficiency=vout*amps/(vin*current) if current else None)
    margins = [] if headroom is None else [headroom]
    if 'PowerLimit' in data:
        power = _si(data['PowerLimit'],'W')
        if power:
            result['power_margin_w'] = power-loss
            margins.append(power-loss)
        else:
            gaps.append('耗散功率上限无效')
    ambient = _unit(params.get('AmbientTemperature'),'°C')
    maximum = _unit(params.get('MaxJunctionTemperature'),'°C')
    theta = _unit(params.get('ThermalResistance'),'°C/W')
    if ambient is None or maximum is None or min(ambient,maximum)<-273.15 or theta is None or theta<=0:
        gaps.append('环境温度、最高结温或对应板况热阻未证')
    else:
        junction = ambient+loss*theta
        result.update(junction_c=junction,junction_margin_c=maximum-junction)
        margins.append(maximum-junction)
    result['status']='over' if any(x < -1e-10 for x in margins) else 'unknown' if gaps else 'within'
    return result


def _cyclic(stages, plans):
    edges = {ref:_ref(routes[s['input']][0]) for ref,s in stages.items()
             for _,routes,_ in plans if s['input'] in routes}
    for node in edges:
        seen = set()
        while node in edges:
            if node in seen:
                return True
            seen.add(node)
            node=edges[node]
    return False


def solve(stages, plans, fields, ambiguous, mode, key='before', extra=None):
    """Re-use the unique-path allocation. Iterate only the converter input demands."""
    selected = [p.get(key,p['before']) for p in plans]
    if len(stages)>32 or sum(len(routes) for _,routes,_ in selected)>256 or _cyclic(stages,selected):
        return dict(status='unknown',sources={},stages={},loads={},segments={},gaps=['转换级循环依赖或超出联算规模'])
    initial = {s['input']:None for s in stages.values() if s['input']}
    demands = {**(extra or {}),**initial}
    last = {}
    for iteration in range(64):
        result = dict(sources={},stages={},loads={},segments={},gaps=[],iterations=iteration+1)
        states = []
        for stage,routes,errors in selected:
            region = _case(fields,ambiguous,stage,routes,errors,mode,demands=demands)
            for label in ('sources','loads','segments'):
                result[label].update(region[label])
            result['gaps'].extend(region['gaps'])
            states.append(region['status'])
        changes = {}
        for ref,s in stages.items():
            pin,output = s['input'],s['output']
            load = result['loads'].get(pin,{})
            src = result['sources'].get(output,{})
            vin = load.get('voltage_v')
            if vin is None and iteration==0 and load.get('route'):
                vin = result['sources'].get(load['route'][0],{}).get('supply_v')
            if vin is not None:
                last[ref] = vin
            # A sibling may still lack demand. A provisional seed is discarded
            # below if the converged voltage cannot actually be evaluated.
            row = _stage(s,fields.get(ref,{}),last.get(ref),src.get('current_a'))
            result['stages'][ref]=row
            if pin:
                changes[pin]=Decimal(str(row['input_a'])) if row['input_a'] is not None else None
            states.append(row['status'])
        def equal(a,b):
            return a==b or (a is not None and b is not None and math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-15))
        if all(equal(v,demands[pin]) for pin,v in changes.items()):
            for ref,s in stages.items():
                row = result['stages'][ref]
                if row['input_a'] is not None and result['loads'].get(s['input'],{}).get('voltage_v') is None:
                    # No path loss, no usable fixed point. Do not leak trial currents.
                    return _invalid(stages,'输入端电压缺证，无法收敛到可信工作点')
            result['status'] = next((v for v in ('over','unknown','unpowered') if v in states),'within')
            return result
        demands.update(changes)
    return _invalid(stages,'64 次迭代未收敛，未采用试算值')


def _invalid(stages,gap):
    rows = {ref:_stage(s,{},None,None) for ref,s in stages.items()}
    return dict(status='unknown',sources={},stages=rows,loads={},segments={},gaps=[gap])


def analyze(stages,plans,fields,ambiguous):
    cases = {mode:solve(stages,plans,fields,ambiguous,mode) for mode in _MODES}
    totals = Counter(r['status'] for r in cases.values())
    return dict(schema='boardwise.conversion/1',devices=stages,cases={'before':cases},
                counts={k:totals[k] for k in _LABEL})


def render(doc):
    lines = ['### 转换级联算','']
    for mode,r in doc['cases']['before'].items():
        lines.append(f"**{_MODES[mode]} · {_LABEL[r['status']]}**")
        for ref,u in r['stages'].items():
            dev = doc['devices'][ref]
            lines.append(f"- {_text(ref)} {_text(dev['kind'] or '类型待核')}　输入 {_fmt(u['input_v'])} V / "
                         f"{_fmt(u['input_a'],1000)} mA，输出 {_fmt(u['output_v'])} V / {_fmt(u['output_a'],1000)} mA，"
                         f"损耗 {_fmt(u['loss_w'],1000)} mW，结温 {_fmt(u['junction_c'])} °C，结温余量 {_fmt(u['junction_margin_c'])} °C")
            if u['headroom_v'] is not None:
                lines.append(f"  - 稳压压差余量 {_fmt(u['headroom_v'],1000)} mV")
            if 'dropout_basis' in u:
                lines.append('  - '+u['dropout_basis'])
            lines.extend('  - '+_text(g) for g in u['gaps'])
        for pin,s in r['sources'].items():
            lines.append(f"- {_text(pin)} 合计需求 {_fmt(s['current_a'],1000)} mA，电流余量 {_fmt(s['current_margin_a'],1000)} mA")
        lines.extend('- '+_text(g) for g in r['gaps'])
        lines.append('')
    return lines
