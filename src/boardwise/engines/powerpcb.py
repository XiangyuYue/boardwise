"""Schematic witness → same-board pads → physical copper and return evidence."""
from collections import Counter, defaultdict
import math
from pathlib import Path

from ..core.model import ProjectModel, is_ground_net
from ..core.netpath import find_net_path
from ..core.pcbpower import series_power_loop
from ..core.pcbreturn import return_evidence
from .powerroles import assembly_uncertain
from .powerbudget import _quantity
from .reviewfront import _text


def match(model, source, units):
    """Map by stable BOARD link. Never use a human title as an identifier."""
    project = isinstance(model, ProjectModel)
    designs = model.boards if project else [model]
    if units is None:
        if not source or Path(source).suffix.lower() not in {'.epro2','.kicad_sch','.kicad_pro','.kicad_pcb'}:
            return {}
        from .pcbreview import review_units
        try:
            units = [(uuid, read) for _,uuid,read,_ in review_units(source)]
        except (OSError, ValueError, KeyError, RuntimeError):
            return {id(d): (None, 'PCB 文件无法读取') for d in designs}
    if not units:
        return {}
    identifiers = [getattr(getattr(d,'board',None),'uuid','') or '' for d in designs]
    counts = Counter(identifiers)
    matches = {}
    for d, key in zip(designs, identifiers):
        selected = [b for uuid,b in units if (uuid or '') == key]
        ambiguous = counts[key] != 1 or len(selected) != 1 or (not key and (project or len(units) > 1))
        if not key and source and Path(source).suffix.lower() == '.epro2':
            ambiguous = True
        matches[id(d)] = (None,'没有唯一匹配的 PCB 板标识') if ambiguous else (selected[0],None)
    return matches


def _grounds(model, lead):
    ref = lead.rpartition('.')[0]
    pads = [(f'{ref}.{p.number}',p.net) for p in model.components[ref].pins if p.net and is_ground_net(p.net)]
    return pads


def _allocate(row, owners, fields, facts, um):
    """Stage every entry before publishing any part of a loop."""
    pending = []
    for i,pin in enumerate(owners):
        ref = pin.rpartition('.')[0]
        data = fields.get(ref,{})
        if data.keys() & {'CopperResistance','CopperLength','CopperWidth'} or (i and 'CopperThickness' in data):
            raise ValueError('已有铜参数声明，几何结果未计入预算')
        nets = {row['supply'][i]['net']}
        if i==0:
            nets.add(row['return']['net'])
        resistance = (math.fsum(row['by_net_mohm'][n] for n in nets) if len(owners)>1
                      else row['resistance_mohm'])
        value = f'{resistance/1000:.12f}Ω'
        if not _quantity(value,'Ω'):
            raise ValueError('电阻超出预算可表示范围')
        scope = '首段及回流' if i==0 else '仅出线，不含器件电阻'
        evidence = dict(pin=pin,field='CopperResistance',value=value,mpn='',origin='pcb',
                        condition=f'{um:g} µm，20 °C，{scope}', decision='geometry',
                        source=', '.join(s['id'] for s in row['loop']['segments'] if s['net'] in nets))
        pending.append((ref,{k:v for k,v in data.items() if k!='CopperThickness'},evidence))
    for ref,data,evidence in pending:
        fields[ref] = dict(data,CopperResistance=evidence['value'])
        facts.append(evidence)


def inspect_paths(model, bound, paths, fields, facts):
    read, error = bound
    doc = {'schema':'boardwise.powerCopper/1', 'paths':[], 'gaps':[]}
    if error:
        doc['gaps'].append(error)
        return doc
    try:
        board = read() if callable(read) else read
    except (OSError, ValueError, KeyError, RuntimeError):
        doc['gaps'].append('PCB 几何读取失败')
        return doc
    if board is None or board.stats.conflicting_library_documents:
        doc['gaps'].append('PCB 缺失或库文档冲突')
        return doc
    pads = defaultdict(list)
    for p in board.pads:
        pads[f'{p.component}.{p.pin_number}'].append(p.net)
    cache = {}
    unproven = set(model.unproven_nets or ())
    count = Counter(ref for p in paths for ref in (p['source'].rpartition('.')[0],p['load'].rpartition('.')[0],
                                                  *(step['ref'] for step in p['before']['steps'])))
    blocked = set(model.duplicate_designators)|set(model.cross_page_designators)
    inventory = Counter(p.net for c in model.components.values() for p in c.pins if p.net)
    native = defaultdict(list)
    for t in board.tracks:
        native[t.id].append(t)

    def walk(a,b,net):
        if not net or net in unproven:
            raise ValueError(f'{a} → {b} 原理图网络 {net or "未命名"} 的连接未证')
        for pin in (a,b):
            if not pads[pin]:
                raise ValueError(f'{pin} 在所选 PCB 未找到对应焊盘，原理图网络 {net}')
            if len(pads[pin])!=1:
                raise ValueError(f'{pin} 在所选 PCB 有 {len(pads[pin])} 个同号焊盘，原理图网络 {net}')
            if pads[pin]!=[net]:
                raise ValueError(f'{pin} 网络不符，原理图 {net}，PCB {pads[pin][0] or "未命名"}')
        key = a,b,net
        if key not in cache:
            if len(cache) >= 64:
                raise ValueError('超出单板 64 段路径查询上限')
            trace = find_net_path(board,a,b)
            evidence = return_evidence(board,trace)
            tracks = [s for s in trace.path if s['kind']=='track' and s.get('width')]
            width = min((s['width'] for s in tracks), default=None)
            straight = []
            for s in tracks:
                candidates = native.get(s['id'],())
                if len(candidates)!=1:
                    continue
                t, = candidates
                if (t.net==net and t.straight and 0<t.width<math.inf and 0<t.length<math.inf
                        and 0<t.length/t.width<math.inf):
                    straight.append(dict(id=t.id,length_mil=t.length,width_mil=t.width,squares=t.length/t.width))
            cache[key] = (trace, dict(start=a,end=b,net=net,state=evidence['state'],
                viaDependent=evidence['viaDependent'], vias=evidence['vias'], layers=evidence['physicalLayers'],
                fillLayers=evidence['fillLayers'], gaps=evidence['gaps'], width_mil=width,
                narrowest=[s['id'] for s in tracks if s['width']==width],
                witness=[s['id'] for s in trace.path],**({'straight_tracks':straight} if straight else {})))
        return cache[key]

    for path in paths:
        source, load, before = path['source'], path['load'], path['before']
        if before['status'] != 'reachable':
            continue
        row = dict(source=source,load=load,supply=[],loop=None,resistance_mohm=None,gaps=[])
        doc['paths'].append(row)
        ref = source.rpartition('.')[0]
        start = source
        try:
            feeds,owners = [],[]
            for net, step in zip(before['nets'], [*before['steps'],{'enter':load,'leave':None}],strict=True):
                feed, segment = walk(start,step['enter'],net)
                feeds.append(feed)
                owners.append(start)
                row['supply'].append(segment)
                start = step['leave']
            starts,ends = _grounds(model,load),_grounds(model,source)
            if len(starts)!=1 or len(ends)!=1:
                if 0 < len(starts)*len(ends) <= 16:
                    row['return_candidates'] = [walk(a,b,gnd)[1] for a,gnd in starts
                                                for b,other in ends if gnd == other and a != b]
                raise ValueError(f'负载地脚 {len(starts)} 个，入口地脚 {len(ends)} 个，无法唯一分配回流电流')
            (a,gnd),(b,other) = starts[0],ends[0]
            if gnd != other:
                raise ValueError('两端地网不同')
            back, row['return'] = walk(a,b,gnd)
            refs = [pin.rpartition('.')[0] for pin in [*owners,load]]
            extra = [f'{n} 有 {inventory[n]} 个触点' for n in [*before['nets'],gnd] if inventory[n]!=2]
            if extra:
                raise ValueError('、'.join(extra)+'，仅展示铜路径见证')
            if (path['state']!='assessed'
                    or any(count[r]!=1 or r in blocked or assembly_uncertain(model.components[r]) for r in refs)
                    or any(step['state']!='closed' or len(model.components[step['ref']].pins)!=2
                           or {step['enter'],step['leave']}!={step['ref']+'.'+str(p.number)
                               for p in model.components[step['ref']].pins} for step in before['steps'])):
                raise ValueError('非唯一两端串联回路，仅展示铜路径见证')
            if any(s['state']!='independent' for s in [*row['supply'],row['return']]):
                raise ValueError('供电或回流依赖填充或未证')
            data = fields.get(ref,{})
            thickness = _quantity(data.get('CopperThickness'),'m')
            um = float(thickness * 1000000) if thickness else None
            row.update(series_power_loop(board,feeds,back,um), copper_um=um)
            if row['resistance_mohm'] is None:
                continue
            _allocate(row,owners,fields,facts,um)
        except (ValueError, OverflowError) as exc:
            row['gaps'].append(str(exc))
    return doc


def render(doc):
    lines = ['### PCB 供电与回流', '', '最窄处仅限所示走线。独立两端回路按 20 °C 均匀铜厚估算，不含接触电阻、温升及工差，不能证明载流安全。','']
    lines.extend('- '+_text(g) for g in doc['gaps'])
    for row in doc['paths']:
        lines.append(f"- {_text(row['source'])} → {_text(row['load'])}")
        for s in [*row['supply'], *([row['return']] if 'return' in row else row.get('return_candidates',[]))]:
            state = {'independent':'无需铺铜结果','fill_dependent':'依赖铺铜','not_proven':'未证'}[s['state']]
            neck = f"，最窄 {s['width_mil']:g} mil（{_text('、'.join(s['narrowest']))}）" if s['width_mil'] else ''
            via = '，依赖过孔' if s['viaDependent'] else ''
            lines.append(f"  - {_text(s['net'])}　{_text(s['start'])} → {_text(s['end'])}　{state}{neck}{via}")
            if rows := s.get('straight_tracks'):
                track = max(rows,key=lambda t:t['squares'])
                lines.append(f"    - 所示直线中方块数最大的一段 {_text(track['id'])}，"
                             f"{track['length_mil']:.5g} mil / {track['width_mil']:.5g} mil = {track['squares']:.5g} 方。"
                             '仅计该记录的几何，不代表实际分流或整条路径电阻。')
        if row['resistance_mohm'] is not None:
            lines.append(f"  - 回路铜阻 {row['resistance_mohm']:.5g} mΩ")
        lines.extend('  - '+_text(g) for g in row['gaps'])
    return [*lines,'']
