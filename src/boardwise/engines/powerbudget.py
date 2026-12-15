"""DC budget v1. Allocate demands only on proven, unique radial routes."""

from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal, localcontext
import re

from ..core.pcbpower import RHO_20
from .powersources import build_group
from .reviewfront import _text


_UNITS = {
    'V': {'V': '1', 'mV': '.001'}, 'A': {'A': '1', 'mA': '.001', 'uA': '.000001'},
    'W': {'W': '1', 'mW': '.001'}, 'Ω': {'Ω': '1', 'mΩ': '.001', 'uΩ': '.000001'},
    'm': {'m': '1', 'mm': '.001', 'um': '.000001', 'mil': '.0000254'},
}
_FIELDS = {'SupplyVoltage':'V', 'CurrentLimit':'A', 'LoadCurrent':'A', 'PeakCurrent':'A',
           'MinVoltage':'V', 'MaxVoltage':'V', 'PowerLimit':'W', 'SeriesResistance':'Ω',
           'CopperResistance':'Ω', 'CopperLength':'m', 'CopperWidth':'m', 'CopperThickness':'m'}
_STAGES = {'before':'当前', 'after':'切换后', 'break_first':'先断后接', 'make_first':'先接后断'}
_LABEL = {'within':'已核对项在限内', 'over':'超限', 'unknown':'缺证', 'unpowered':'断供'}
_MODES = {'normal':'正常', 'maximum':'最大'}
_ZERO = Decimal(0)
LIMITS = [
    '直流供电预算按已声明的恒流需求和入口端电压估算，最大工况按同时达到峰值计算。超限时仅表示需求，实际输出可能下降或关断。',
    '入口和串接件各自的铜段止于下一分支点，按 20 °C 估算。仅标明 PCB 回路的铜阻含回流。未计焊点、温升、动态及未声明的额定值。',
    '分区预算将稳压输出作为独立入口。跨级输入和散热见转换级联算，未建模的使能及保护动作需另证。',
]


def _ref(pin):
    return pin.rpartition('.')[0]


def _quantity(value, unit):
    if not isinstance(value, str) or len(value) > 48:
        return None
    text = value.strip().replace('µ','u').replace('μ','u').replace('ohm','Ω')
    match = re.fullmatch(r'([0-9]{1,12}(?:\.[0-9]{1,12})?)\s*([a-zA-ZΩ]+)', text)
    if not match or match[2] not in _UNITS[unit]:
        return None
    return Decimal(match[1]) * Decimal(_UNITS[unit][match[2]])


def _number(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {k: _number(v) for k,v in value.items()}
    return value


def _mul(x, y):
    if x is not None and y is not None:
        return x * y


def _minus(x, y):
    if x is not None and y is not None:
        return x - y


def _sum(values):
    total = _ZERO
    for value in values:
        if value is None:
            return None
        total += value
    return total


def _status(margins, incomplete=False):
    if any(v is not None and v < 0 for v in margins):
        return 'over'
    if incomplete or not margins or None in margins:
        return 'unknown'
    return 'within'


def _allocate(group, stage, opened, links, on_route):
    """A BFS witness alone cannot establish current in a parallel branch."""
    routes = {}
    errors = []
    if stage['backfeed']:
        errors.append('入口间可能通流，需核实反向隔离或实际分流')
    for pin, row in stage['loads'].items():
        if row['status'] == 'absent':
            continue
        if len(row['confirmed']) != 1 or row['possible']:
            errors.append(f'{pin} 没有唯一确定的供电入口或通路')
            continue
        source, = row['confirmed']
        trial = group['routes'][source][pin]
        path = trial['faults'][opened]['after'] if opened in trial['faults'] else trial['before']
        refs = [step['ref'] for step in path['steps']]
        if set(refs) != on_route(links, path['nets'][0], path['nets'][-1], opened):
            errors.append(f'{pin} 存在并联或未排除的旁路，无法分配支路电流')
            continue
        routes[pin] = [source, *refs]
    return routes, errors


def _case(fields, ambiguous, stage, routes, errors, mode, *, demands=None):
    gaps = list(errors)
    loads, sources, segments = {}, {}, {}
    active = {p for p, state in stage['states'].items() if state == 'on'}
    if 'unknown' in stage['states'].values():
        gaps.append('入口供电状态或装配状态不明确')
    for pin, reading in stage['loads'].items():
        loads[pin] = {'status':'unpowered' if reading['status'] == 'absent' else 'unknown',
                      'voltage_v':None, 'route':routes.get(pin, [])}
    result = {'loads':loads, 'sources':sources, 'segments':segments, 'gaps':gaps}
    if gaps or not routes:
        return {**result, 'status':'unknown' if gaps else 'unpowered'}

    def read(ref, name, *, optional=False):
        data = fields.get(ref, {})
        if optional and name not in data:
            return None
        value = _quantity(data.get(name), _FIELDS[name])
        if value is None or (value == 0 and name in {'SupplyVoltage', 'CurrentLimit', 'PowerLimit',
                                                    'CopperLength','CopperWidth','CopperThickness'}):
            gaps.append(f'{ref}.{name} 缺失或数值、单位无效')
            return None
        return value

    def copper(ref):
        data = fields.get(ref, {})
        dims = ('CopperLength','CopperWidth','CopperThickness')
        if not any(k in data for k in dims):
            return read(ref,'CopperResistance')
        if 'CopperResistance' in data:
            gaps.append(f'{ref} 铜阻和几何重复声明')
            return None
        length, width, thickness = (read(ref, k) for k in dims)
        if None not in (length, width, thickness):
            return Decimal(str(RHO_20)) * length / (width * thickness)

    downstream = defaultdict(list)
    for pin, chain in routes.items():
        ref = _ref(pin)
        if demands is not None and pin in demands:
            current = demands[pin]
            if current is None:
                gaps.append(f'{pin} 工况需求未证')
        else:
            normal = read(ref, 'LoadCurrent', optional=mode == 'maximum')
            current = normal if mode == 'normal' else read(ref, 'PeakCurrent')
            if mode == 'maximum' and normal is not None and current is not None and current < normal:
                gaps.append(f'{ref}.PeakCurrent 小于正常电流')
                current = None
        if ref in ambiguous:
            gaps.append(f'{ref} 有多个供电脚，需逐脚核实需求')
            current = None
        loads[pin]['current_a'] = current
        for name in chain:
            downstream[name].append(pin)

    for name, pins in downstream.items():
        inlet = name in active
        ref = _ref(name) if inlet else name
        current = _sum(loads[pin]['current_a'] for pin in pins)
        cu = copper(ref)
        ohms = _ZERO if inlet else read(ref,'SeriesResistance')
        drop, copper_drop = _mul(current,ohms), _mul(current,cu)
        loss = _mul(current,drop)
        limit = read(ref,'CurrentLimit',optional=not inlet)
        margin = _minus(limit, current)
        row = {'loads':pins, 'current_a':current, 'current_limit_a':limit, 'current_margin_a':margin,
               'copper_ohm':cu, 'copper_drop_v':copper_drop, 'copper_loss_w':_mul(current,copper_drop),
               'total_drop_v':_sum((drop,copper_drop))}
        margins = [margin] if inlet or 'CurrentLimit' in fields.get(ref,{}) else []
        if inlet:
            row['supply_v'] = read(ref,'SupplyVoltage')
            sources[name] = row
        else:
            watts = read(ref,'PowerLimit',optional=True)
            row.update(resistance_ohm=ohms, drop_v=drop, loss_w=loss, power_limit_w=watts,
                       power_margin_w=_minus(watts,loss))
            if 'PowerLimit' in fields.get(ref,{}):
                margins.append(row['power_margin_w'])
            segments[name] = row
        row['status'] = (_status(margins, row['total_drop_v'] is None or (inlet and row['supply_v'] is None))
                         if margins else ('calculated' if row['total_drop_v'] is not None else 'unknown'))

    for pin, chain in routes.items():
        ref = _ref(pin)
        source = sources[chain[0]]
        drop = _sum([source['total_drop_v'], *(segments[name]['total_drop_v'] for name in chain[1:])])
        voltage = _minus(source['supply_v'],drop)
        low, high = read(ref,'MinVoltage'), read(ref,'MaxVoltage')
        if low is not None and high is not None and low > high:
            gaps.append(f'{ref} 电压下限大于上限')
            low = high = None
        margins = [_minus(voltage,low),_minus(high,voltage)]
        loads[pin].update(voltage_v=voltage, drop_v=drop, min_v=low, max_v=high,
                          low_margin_v=margins[0], high_margin_v=margins[1], status=_status(margins))
    states = {r['status'] for group in (sources, segments, loads) for r in group.values()}
    result['status'] = next((s for s in ('over','unknown','unpowered') if s in states), 'within')
    if gaps and result['status'] == 'within':
        result['status'] = 'unknown'
    return _number(result)


def inputs(model):
    return {ref: row for ref, part in model.components.items() if (row := {
        k: part.props['Boardwise.'+k] for k in _FIELDS if 'Boardwise.'+k in (part.props or {})})}


def uncertain_nets(model, fields, known):
    """A dropped demand or ambiguous placement can understate the entire upstream load."""
    uncertain = defaultdict(set)
    repeats = set(model.duplicate_designators) | set(model.cross_page_designators)
    for ref, part in model.components.items():
        numbers = [str(pin.number or '').strip() for pin in part.pins]
        nets = {(pin.net or '').strip() for pin in part.pins if pin.net}
        if (ref in repeats or (ref in fields and ref not in known) or '' in numbers
                or len(numbers) != len(set(numbers)) or nets.intersection(model.unproven_nets)):
            for net in nets:
                uncertain[net].add(ref)
    return uncertain


def analyze_region(model, fields, sources, loads, links, group, trace, on_route, ambiguous, *, plans=None):
    refs = {_ref(p.pin) for p in sources}
    if not sources or not loads:
        raise ValueError('入口或负载缺失')
    if group is None:
        if len(refs) > 1:
            raise ValueError('需逐个声明入口工况并确认供电关系')
        group = build_group(model, links, sources, loads, trace, lambda *args: None, assume_single=True)
    cases = {}
    plan = {}
    levels = {net:Decimal(value) for link in links for net,value in
              link.get('operating',{}).get('levels',{}).items()}
    stages = [(k, group[k], None) for k in _STAGES if k in group]
    stages.extend(('open:'+ref, stage, ref) for ref, stage in group['faults'].items())
    with localcontext() as ctx:
        ctx.prec = 60
        for key, stage, opened in stages:
            routes, errors = _allocate(group, stage, opened, links, on_route)
            for source, state in stage['states'].items():
                net = group['sources'][source]['net']
                if state == 'on' and net in levels:
                    data = fields.get(_ref(source), {})
                    voltage = _quantity(data.get('SupplyVoltage'), 'V')
                    if voltage is not None and levels[net] != voltage:
                        errors.append(f'{net} 入口电压与同网驱动条件冲突')
            plan[key] = (stage, routes, errors)
            cases[key] = {'states':stage['states'], **{
                mode: _case(fields, ambiguous, stage, routes, errors, mode) for mode in _MODES}}
    if plans is not None:
        plans.append(plan)
    implicit = [ref for ref in refs if 'Boardwise.Source' not in (model.components[ref].props or {})] if len(refs)==1 else []
    return {'sources':sorted(group['sources']), 'assumed_on':implicit, 'cases':cases}


def summarize(regions, gaps, fields, facts=()):
    counts = Counter(case[mode]['status'] for region in regions for case in region['cases'].values() for mode in _MODES)
    return {'schema':'boardwise.powerBudget/1', 'regions':regions, 'gaps':sorted(set(gaps)),
            **({'evidence':facts} if facts else {}),
            'inputs':{ref:{k:v if isinstance(v,str) and len(v) <= 48 else None for k,v in row.items()}
                      for ref,row in fields.items()}, 'counts':{k:counts[k] for k in _LABEL}}


def _fmt(value, scale=1):
    return '缺证' if value is None else f'{value * scale:.7g}'


def render_budget(budget):
    lines = ['### 直流供电预算', '']
    for fact in budget.get('evidence', ()):
        state = {'adopted':'取自手册','confirmed':'已核对','conflict':'冲突停用','geometry':'PCB 回路',
                 'reference':'仅供工况参考'}[fact['decision']]
        lines.append(f"- {_text(fact['pin'])} {_text(fact['mpn'])} {_text(fact['field'])} "
                     f"{_text(fact['value'])}（{state}），{_text(fact['condition'])}，{_text(fact['source'],360)}")
    for gap in budget['gaps']:
        lines.append('- ' + _text(gap))
    for region in budget['regions']:
        if region['assumed_on']:
            lines.append('单入口 ' + _text(region['assumed_on'][0]) + ' 未声明状态，假定工作。')
        for stage, case in region['cases'].items():
            label = _STAGES.get(stage) or (_text(stage[5:]) + ' 开路')
            for mode, title in _MODES.items():
                row = case[mode]
                lines.extend(['', f"**{label} · {title}需求 · {_LABEL[row['status']]}**", ''])
                for pin, src in row['sources'].items():
                    lines.append(f"- {_text(pin)} 供电 {_fmt(src['supply_v'])} V，合计 {_fmt(src['current_a'],1000)} mA，"
                                 f"电流裕量 {_fmt(src['current_margin_a'],1000)} mA，铜损 {_fmt(src['copper_loss_w'],1000)} mW")
                for ref, leg in row['segments'].items():
                    limits = ''
                    if leg['current_margin_a'] is not None:
                        limits += f"，电流裕量 {_fmt(leg['current_margin_a'],1000)} mA"
                    if leg['power_margin_w'] is not None:
                        limits += f"，功率裕量 {_fmt(leg['power_margin_w'],1000)} mW"
                    lines.append(f"- {_text(ref)} {_fmt(leg['current_a'],1000)} mA，含铜压降 {_fmt(leg['total_drop_v'],1000)} mV，"
                                 f"器件损耗 {_fmt(leg['loss_w'],1000)} mW，铜损 {_fmt(leg['copper_loss_w'],1000)} mW{limits}")
                for pin, load in row['loads'].items():
                    line = f"- {_text(pin)} {_LABEL[load['status']]}"
                    if 'drop_v' in load:
                        line += (f"，预计 {_fmt(load['voltage_v'])} V，下限裕量 {_fmt(load['low_margin_v'],1000)} mV，"
                                 f"上限裕量 {_fmt(load['high_margin_v'],1000)} mV")
                    lines.append(line)
                lines.extend('- 待核实 ' + _text(gap) for gap in row['gaps'])
    return [*lines, '']
