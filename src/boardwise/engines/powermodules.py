"""Identify functional anchors from component identity AND connected pin groups."""
from collections import defaultdict
import re

from ..core.architecture import controller_evidence
from ..core.model import is_ground_net
from ..core.partkind import classify_part
from ..core.railquery import is_supply_name, name_states_volts
from .powerroles import assembly_uncertain
from .reviewfront import _text


NAMES = dict(mcu='主控',communication='通信',sensor='传感',driver='驱动',protection='保护',
             regulator='稳压',connector='连接器')
_FAMILIES = {
    'mcu': r'MCU\b|STM(?:32|8)|GD32|CH32|CH58|ESP(?:32|8266)|AT(?:MEGA|TINY|SAM)|RP(?:2040|2350)|NRF5\d|MSP430|PIC\d\d|LPC\d|EFM32|STC\d',
    'communication': r'CH34[0-5]|CP210\d|FT23\d|SN65HVD|MCP25(?:1|6)|TJA10|MAX(?:32|48|23)|SP(?:32|48)|LAN87|W5[15]00|ENC28|FT2232|CAN TRANSCEIVER',
    'sensor': r'TMF88\d\d|BME\d|BMP\d|SHT\d|DHT\d|MPU[6-9]|LSM6|ADXL\d|LIS[23]|INA2\d\d|TMP\d|DS18B20|BH1750|ICM-?\d|BNO0|AHT\d|SENSOR\b',
    'driver': r'A3908(?:EEETR-T)?$|TPS9236\d\d|DRV\d|L29[38]|TB6612|A4988|TMC\d|ULN[2-3]|MOTOR DRIVER|IR21\d|UCC27\d|MOSFET DRIVER',
    'regulator': r'TPS40305(?:DRC[RT])?$|TPS54[1-6]\d\d|LM25(?:76|96)|MP15(?:84|93)',
    'protection': r'PRTR5V|TPD[1246]E|TVS\b|ESD\d|USBLC6|PESD|SM[ABJC]J\d|PTC FUSE|FUSE\b',
}
_BUS_PAIRS = [('SCL|SCK|SCLK','SDA|SDI|SDO|MISO|MOSI'),('TX|TXD|TXD0','RX|RXD|RXD0'),
              ('CANH|CAN_H','CANL|CAN_L'),(r'(?:USB_?|U)?D[+P]',r'(?:USB_?|U)?D[-M]'),('A','B')]


def _paired(signals,patterns):
    for a,b in patterns:
        left = {p['net'] for p in signals if re.fullmatch(a,p['name'])}
        right = {p['net'] for p in signals if re.fullmatch(b,p['name'])}
        if left and right and left.isdisjoint(right):
            return True
    return False


def _signal_name(name):
    return name and not (is_ground_net(name) or is_supply_name(name) or name_states_volts(name)
                         or name.upper() in ('NC','N/C','NO_CONNECT','VEE','VSS'))


def _bridge(signals):
    group = [q for q in signals if q['name'] in ('IN1','IN2','OUTA','OUTB')]
    return (len(group)==len({q['name'] for q in group})==len({q['net'] for q in group})==4
            and all(_signal_name(q['net']) for q in group))


def _buck_stage(model,library,duplicates,part,inputs):
    """Witness the external stage without making the switch node a DC output."""
    names = {'VDD','GND','FB','HDRV','LDRV','SW'}
    terminals = [((p.name or '').strip().upper(),p.net) for p in part.pins]
    selected = [(key,net) for key,net in terminals if key in names]
    nets = dict(selected)
    unknown = model.unproven_nets or ()
    if (len(selected)!=6 or set(nets)!=names or len(set(nets.values()))!=6
            or any(not n or not n.strip() or n in unknown or is_ground_net(n)!=(key=='GND') for key,n in selected)
            or any(not _signal_name(nets[key]) for key in ('HDRV','LDRV','SW','FB'))
            or nets['VDD'] not in {e.net for e in inputs}):
        return ''
    high,low,filters = [],[],[]
    phase = nets['SW']
    for ref,p in model.components.items():
        if not any(q.net==phase or (q.net in (nets['HDRV'],nets['LDRV']) and
                                     (q.name or '').upper() in ('G','GATE')) for q in p.pins):
            continue
        kind = classify_part(p,library=library).kind
        if kind not in ('transistor','inductor'):
            continue
        numbers = [str(q.number or '').strip() for q in p.pins]
        if (ref in duplicates or p.designator!=ref or assembly_uncertain(p) or '' in numbers
                or len(set(numbers))!=len(numbers) or any(not q.net or not q.net.strip() or q.net in unknown for q in p.pins)):
            return ''
        if kind=='inductor':
            out = [q.net for q in p.pins if q.net!=phase]
            if len(numbers)!=2 or len(out)!=1 or is_ground_net(out[0]) or out[0] in nets.values():
                return ''
            filters.append(ref)
            continue
        named = [(q.name.strip().upper(),q.net) for q in p.pins if (q.name or '').strip()]
        pins = dict(named)
        if (len(named)!=3 or set(pins)!={'G','D','S'} or
                any(q.net!=pins['S'] for q in p.pins if not (q.name or '').strip())):
            return ''
        if pins==dict(G=nets['HDRV'],D=nets['VDD'],S=phase):
            high.append(ref)
        elif pins==dict(G=nets['LDRV'],D=phase,S=nets['GND']):
            low.append(ref)
        else:
            return ''
    if len(high)==len(low)==len(filters)==1:
        return f"高侧 {high[0]}、低侧 {low[0]} 共接 {phase}，经 {filters[0]} 输出，工作状态待核实"
    return ''


def _peers(model,duplicates):
    # Two distinct refs suffice to witness a peer even on high fanout nets.
    peers = defaultdict(dict)
    for ref,part in sorted(model.components.items()):
        numbers = [str(q.number or '').strip() for q in part.pins]
        if (ref in duplicates or ref!=part.designator or '' in numbers or
                len(numbers)!=len(set(numbers)) or assembly_uncertain(part)):
            continue
        for number,q in zip(numbers,part.pins):
            if q.net and (q.name or '').strip().upper() not in ('NC','N/C','NO_CONNECT') and len(peers[q.net])<2:
                peers[q.net].setdefault(ref,f'{ref}.{number}')
    return peers


def _contacts(part,signals,peers):
    symbol = str((part.props or {}).get('kicad_lib_id') or '').split(':')[-1].upper()
    if re.search(r'TEST[_ ]?POINT|(?:^|:)TP_',part.footprint or '',re.I):
        return []
    jack = re.search(r'(?:^|_)(?:AUDIO)?JACK(?:[234]|_|$)',symbol)
    header = re.fullmatch(r'CONN_(\d{2})X(\d{2})(?:_(?:FEMALE|MALE|ODD_EVEN))?(?:-CONNECTOR)?',symbol)
    rows = []
    for q in signals:
        n = q['pin'].rpartition('.')[2]
        tip = jack and q['name'] in ('T','TIP','R','RING','RING1','RING2')
        contact = (header and int(header[1])*int(header[2])==len(part.pins)
                   and n.isdecimal() and len(n)<=4 and 1<=int(n)<=len(part.pins) and q['name']=='PIN_'+n)
        if not ((tip or contact) and _signal_name(q['net'])):
            continue
        peer = next((pin for r,pin in peers.get(q['net'],{}).items() if r!=part.designator),None)
        if peer:
            rows.append(dict(pin=q['pin'],net=q['net'],peer=peer))
    return rows


def _family(part,library,ref,inputs,outputs,fuses):
    if ref in fuses:
        return 'protection',fuses[ref]
    if ref in inputs and ref in outputs:
        return 'regulator',outputs[ref][0].basis
    kind = classify_part(part,library=library)
    if kind.kind=='connector':
        return 'connector',kind.reason
    if kind.kind not in ('ic','diode','fuse','unknown'):
        return None,''
    identity = (part.mpn or part.value or '').strip().upper()
    for key,pattern in _FAMILIES.items():
        if re.match(pattern,identity):
            return key,identity
    if kind.kind=='ic' and (basis:=controller_evidence(part,library)):
        return 'mcu',basis
    return None,''


def controlled_outputs(model, roles, library):
    """Locate a switched supply port without predicting the FET's state."""
    result = {}
    if not roles.controls:
        return result
    rails = {e.net for e in [*roles.loads,*roles.sources] if e.net and e.certain}
    blocked = set(model.duplicate_designators) | set(model.cross_page_designators)
    external, members = set(), defaultdict(set)
    for ref, part in model.components.items():
        if ref in blocked or assembly_uncertain(part):
            continue
        numbers = [p.number for p in part.pins]
        if not all(numbers) or len(set(numbers))!=len(numbers):
            continue
        for p in part.pins:
            if p.net:
                members[p.net].add(ref)
        if classify_part(part,library=library).kind=='connector':
            external.update(p.net for p in part.pins if p.net)
    for link in roles.controls:
        if link.state=='open' or len(link.controls)!=1:
            continue
        gate = link.controls[0]
        if (gate['name'].upper() not in ('G','GATE') or not gate['net'] or gate['net'] in link.nets
                or gate['net'] in (model.unproven_nets or ()) or is_ground_net(gate['net'])):
            continue
        if link.ref not in members[gate['net']] or len(members[gate['net']]) < 2:
            continue
        drain, source = link.nets
        if source in rails and drain in external and drain not in rails:
            result[link.ref] = drain
    return result


def inspect(model,roles,library,intent,scoped,ask,switched=None):
    devices,signal_members = {},defaultdict(list)
    inputs,outputs = defaultdict(list),defaultdict(list)
    for group,ends in [(inputs,roles.loads),(outputs,roles.sources)]:
        for e in ends:
            if e.certain and e.net:
                group[e.pin.rpartition('.')[0]].append(e)
    fuses = {l.ref:l.basis for l in roles.links if l.kind=='fuse' and l.state=='closed'}
    rails = {e.net for e in [*roles.loads,*roles.sources] if e.net and e.certain}
    if switched is None:
        switched = controlled_outputs(model,roles,library)
    duplicates = set(model.duplicate_designators)|set(model.cross_page_designators)
    peers,ports = None,{}
    for ref,p in sorted(model.components.items()):
        intended = (p.props or {}).get('Boardwise.Function')
        kind,basis = _family(p,library,ref,inputs,outputs,fuses)
        if ref in switched:
            kind,basis = 'driver',f'源极接供电，漏极接外部接口 {switched[ref]}，栅极独立连接，导通待核实'
        if not kind and intended is None:
            continue
        numbers = [str(q.number or '').strip() for q in p.pins]
        pins = [dict(pin=f'{ref}.{n}',name=(q.name or '').strip().upper(),net=q.net)
                for q,n in zip(p.pins,numbers) if n and q.net and q.net not in (model.unproven_nets or ())]
        safe = (ref not in duplicates and not assembly_uncertain(p) and '' not in numbers
                and len(numbers)==len(set(numbers)) and p.designator==ref)
        nets = {q['net'] for q in pins}
        ground = any(is_ground_net(q['net']) and re.fullmatch(r'(?:[APD]?GND|[AD]?VSS)\d*',q['name']) for q in pins)
        signals = [q for q in pins if not is_ground_net(q['net']) and q['net'] not in rails and q['name'] not in ('NC','N/C')]
        powered = ref in inputs and ground
        if kind=='protection':
            connected = len(nets)>=2 and (ref in fuses or any(is_ground_net(net) for net in nets))
        elif kind=='connector':
            connected = len(nets)>=2
            if safe and signals and (p.props or {}).get('kicad_lib_id'):
                if peers is None:
                    peers = _peers(model,duplicates)
                if contacts := _contacts(p,signals,peers):
                    ports[ref] = contacts
                    connected = True
                    basis += '，接口符号与信号对端相符'
        elif kind=='regulator' and basis.startswith('TPS40305'):
            stage = _buck_stage(model,library,duplicates,p,inputs[ref]) if safe and powered else ''
            connected = bool(stage)
            if stage:
                basis += '，'+stage
        elif kind=='regulator':
            connected = powered and (bool(outputs[ref]) and
                {e.net for e in inputs[ref]}.isdisjoint(e.net for e in outputs[ref]) or
                not outputs[ref] and _paired(signals,[(r'PH|SW|LX',r'FB|VSNS|VFB')]))
        elif kind=='driver' and basis.startswith('A3908'):
            connected = powered and _bridge(signals)
        elif kind=='driver':
            connected = ref in switched or powered and (_paired(signals,[(r'[AB]?IN\d*|PWM\d*|STEP|DIR|EN',r'[AB]?OUT\d*|[12][AB]|HO|LO|GATE')]) or
                _paired(signals,[('FB|VFB','SW|LX')]) and _paired(signals,[('ADIM|DIM|PWM','SW|LX')]))
        elif kind in ('communication','sensor'):
            connected = powered and (_paired(signals,_BUS_PAIRS) or (kind=='sensor' and any(
                q['name'] in ('DQ','DATA','VOUT','AOUT') for q in signals)))
        elif kind=='mcu':
            connected = powered and any(re.match(r'P[A-Z0-9]\d|IO\d|GP(?:IO)?\d|SWD|NRST|RESET|UART|XTAL|OSC',q['name']) for q in signals)
        else:
            connected = False
        confirmed = bool(safe and connected)
        state = 'undeclared' if intended is None else 'unknown'
        if confirmed:
            if isinstance(intended,str) and intended in NAMES:
                state = 'supported' if kind==intended else 'conflict'
            for q in signals:
                signal_members[q['net']].append(q['pin'])
        if state in ('conflict','unknown'):
            ask('function.'+ref,ref,f'请核实 {ref} 的 Boardwise.Function、器件型号和功能引脚接线')
        devices[ref] = dict(kind=kind,confirmed=confirmed,basis=basis,pins=pins,intent=state,
                            declared=intended[:80] if isinstance(intended,str) else None,
                            gap='' if confirmed else '型号、装配、位号或必要接线未证')
    blocks=[]
    for block in getattr(intent,'blocks',()):
        anchors = [ref for ref in block.parts if devices.get(ref,{}).get('confirmed')]
        status = 'unknown'
        if (scoped and not block.stale and block.kind in NAMES and anchors
                and all(r in model.components and r not in duplicates for r in block.parts)):
            if any(devices[r]['kind']==block.kind for r in anchors):
                status='supported'
            elif len(block.parts)==1:
                status='conflict'
        blocks.append(dict(id=block.id,kind=block.kind,status=status,anchors=anchors if scoped else [],
                           stale=block.stale,provenance=block.provenance))
        if status=='conflict':
            ask('block.'+block.id,block.id,f'请核实设计合同 blocks 中 {block.id} 的功能与成员')
    signals = {k:sorted(v) for k,v in signal_members.items() if len({p.rpartition('.')[0] for p in v})>=2}
    return dict(schema='boardwise.functionalEvidence/1',devices=devices,signals=signals,blocks=blocks,
                **({'signal_ports':ports} if ports else {}))


def render(doc):
    labels = dict(supported='有接线支持',conflict='冲突',unknown='待核实',undeclared='未声明')
    lines = ['### 功能器件与设计意图','','信号共网仅说明连接。协议、时序和实际用途需另行核实。','']
    for ref,row in doc['devices'].items():
        mark = '接线支持' if row['confirmed'] else row['gap']
        pins = '、'.join(f"{_text(p['pin'])} {_text(p['name'])} → {_text(p['net'])}" for p in row['pins'][:8])
        lines.append(f"- {_text(ref)}　{NAMES.get(row['kind'],'功能待核')}（{_text(row['basis'])}），{mark}，意图{labels[row['intent']]}。{pins}")
    for net,members in doc['signals'].items():
        lines.append(f"- 共享信号 {_text(net)}　"+' ↔ '.join(map(_text,members)))
    for contacts in doc.get('signal_ports',{}).values():
        for q in contacts:
            lines.append(f"- 信号接口 {_text(q['pin'])} ↔ {_text(q['peer'])}，网络 {_text(q['net'])}。")
    for block in doc['blocks']:
        lines.append(f"- 合同块 {_text(block['id'])}　{_text(block['kind'])}，{labels[block['status']]}。"+'、'.join(map(_text,block['anchors'])))
    return [*lines,'']
