"""Resolve DC inputs without mutating the model or promoting the part library."""
from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal
import re

from ..core.model import is_ground_net
from ..core.partkind import classify_part
from ..core.parts import FACTS_TRUST_VERIFIED
from ..core.power_domains import ldo_output_pin
from .powerbudget import _FIELDS, _quantity, inputs
from .powerroles import assembly_uncertain


_TLV = 'https://www.ti.com/lit/ds/symlink/tlv755p.pdf'
_CAN = 'https://www.ti.com/lit/ds/symlink/sn65hvd230.pdf'
_UART = 'https://atta.szlcsc.com/upload/public/pdf/source/20240313/115CDE92081B1D6CB446704AD5D0F5F2.pdf'
_AMP = 'https://www.ti.com/lit/ds/symlink/tlv9062.pdf'
_BUCK = 'https://www.ti.com/lit/ds/symlink/lm5164.pdf'
_DIGEST = {
    _UART: 'ebe7a6b64b6de0561dc5eadbb3d36f471a6cb11c978a109f05763a306f7928f5',
    _AMP: '886beb416b9396aeda7b289a677503edd80c3d566795d460e68df46f0251bda7',
    _BUCK: 'cce03619fbe13951eea47458cd45e140361637d8fef32ae143b82b16d597e32d',
    _TLV: '45404def9a9117803716726ee36e84a4d53d93bc1e430b5c26859c97bc323438',
    _CAN: 'e98fc0c59168c035d7958111924dae7e21e46ab45bdfd6400aef048299d6d716',
}


def _vendor(name):
    return re.split(r'[（(]', str(name or '').strip().upper())[0].strip().replace('TEXAS INSTRUMENTS','TI')


def _volts(value):
    if type(value) not in (float, int) or not 0 < value < 1e9:
        return None
    return format(Decimal(str(value)).normalize(), 'f') + 'V'


def _has_pin(pins, number, names, net=None):
    pin = pins.get(number)
    return bool(pin and pin.net and str(pin.name).strip().upper() in names and (net is None or pin.net == net))


def _pin_conditions(part, pins, endpoint, mode, unproven, accept, gaps):
    """Constrain device-specific aliases and modes to a matching pin map."""
    ref = part.designator
    footprint = (part.footprint or '').upper()
    net = endpoint.net
    mpn = part.mpn.strip().upper()

    def grounded(number, *names):
        return (_has_pin(pins,number,names) and is_ground_net(pins[number].net)
                and pins[number].net not in unproven)

    def window(low,high,source,condition,url):
        accept('MinVoltage',low,source,condition,url)
        accept('MaxVoltage',high,source,condition,url)

    if mpn=='CH340N' and endpoint.pin==ref+'.5' and _has_pin(pins,'8',('V3',),net):
        if mode not in (None,'3.3V'):
            gaps.append(f'{ref} V3 与 VCC 直连，和 SupplyMode 冲突，未采用手册值')
            return
        if (footprint=='SOP-8' and set(pins)==set('12345678') and grounded('3','GND')
                and _has_pin(pins,'5',('VCC',),net)):
            source='WCH CH340 手册（一）3C p.2–3, p.5 §6.3'
            window('3.1V','3.6V',source,'SOP-8，8 脚 V3 直连 5 脚 VCC，3.3 V 模式',_UART)
            accept('ICC','12mA',source,'工作态上限，25 °C，VCC = V3 = 3.3 V，不含 USB 总线引脚，未计入需求',
                   _UART,reference=True)
    elif mpn=='TLV9062IDR' and endpoint.pin==ref+'.8':
        if (footprint=='SOIC-8' and set(pins)==set('12345678') and grounded('4','VEE/GND','V-','V−')
                and _has_pin(pins,'8',('VCC','V+'),net) and _has_pin(pins,'1',('OUTA','OUT1'))
                and _has_pin(pins,'7',('OUTB','OUT2'))):
            window('1.8V','5.5V','TI SBOS839N p.6, p.10 §6.3','单电源，8 脚 V+ 相对接地的 4 脚 V−',_AMP)
    elif mpn=='LM5164DDAR' and endpoint.pin==ref+'.2':
        if (footprint=='SO-8-EP' and set(pins)==set('123456789') and grounded('1','GND') and grounded('9','EP')
                and pins['1'].net==pins['9'].net and _has_pin(pins,'2',('VIN',),net)
                and _has_pin(pins,'8',('SW',)) and _has_pin(pins,'5',('FB',))):
            window('6V','100V','TI SNVSAU4D p.3 表 4-1, p.4 §5.3',
                   'DDA，EP 接地，结温 −40 至 150 °C，输入推荐范围',_BUCK)
    elif (mpn=='SN65HVD231DR' and endpoint.pin==ref+'.3' and grounded('2','GND')
          and _has_pin(pins,'3',('VCC',),net)):
        window('3V','3.6V','TI SLOS346O p.5–6 §8.3','推荐工作范围',_CAN)
        if _has_pin(pins,'8',('RS',),net) and _has_pin(pins,'1',('D',),net):
            if mode not in (None,'sleep'):
                gaps.append(f'{ref} RS 和 D 均接 VCC，和 SupplyMode 冲突，未采用睡眠耗流')
                return
            accept('PeakCurrent','1uA','TI SLOS346O p.5 引脚，p.7 §8.5 ICC',
                   '睡眠，RS 和 D 均直连 VCC，推荐条件内稳态上限，不含唤醒与瞬态',_CAN)


def collect(model, roles, library):
    """Accept only addressable facts on certain, uniquely bound terminals."""
    fields = inputs(model)
    evidence, gaps = [], []
    by_mpn, by_code = defaultdict(list), defaultdict(list)
    for entry in getattr(library, 'parts', ()):
        if entry.mpn:
            by_mpn[entry.mpn.strip().upper()].append(entry)
        if entry.lcsc:
            by_code[entry.lcsc.strip().upper()].append(entry)
    loads = Counter(x.pin.rpartition('.')[0] for x in roles.loads)
    sources = Counter(x.pin.rpartition('.')[0] for x in roles.sources)
    load_pins = {p.pin for p in roles.loads}
    for endpoint in [*roles.loads, *roles.sources]:
        ref, _, number = endpoint.pin.rpartition('.')
        part = model.components[ref]
        if not endpoint.certain or assembly_uncertain(part) or not endpoint.net or endpoint.net in (model.unproven_nets or ()):
            continue
        pins = {str(p.number):p for p in part.pins}
        if len(pins) != len(part.pins) or number not in pins or '' in pins:
            continue
        mpn, code = (str(value or '').strip().upper() for value in (part.mpn, part.lcsc_part))
        maker = _vendor(part.manufacturer)
        candidates = by_code.get(code, ()) if code else by_mpn.get(mpn, ())
        if maker:
            candidates = [e for e in candidates if not e.manufacturer or _vendor(e.manufacturer) == maker]
        entry = candidates[0] if len(candidates) == 1 else None
        if entry and mpn and entry.mpn.strip().upper() != mpn:
            gaps.append(f'{ref} 型号与供应商编号冲突，未取用手册值')
            continue
        if entry and (entry.facts_trust != FACTS_TRUST_VERIFIED or entry.category_trust != FACTS_TRUST_VERIFIED):
            continue
        identity = mpn or (entry.mpn if entry else '')
        is_load = endpoint.pin in load_pins
        if (loads if is_load else sources)[ref] != 1:
            continue

        def accept(name, value, source, condition, url='', *, reference=False):
            if value is None or not source or _quantity(value, 'A' if reference else _FIELDS[name]) is None:
                return
            fact = dict(pin=endpoint.pin, field=name, value=value, mpn=identity, code=code,
                        condition=condition, source=source, origin='datasheet' if url else 'shelf',
                        decision='adopted')
            if url:
                fact.update(url=url, sha256=_DIGEST[url])
            if reference:
                evidence.append(dict(fact,decision='reference'))
                return
            row = fields.setdefault(ref, {})
            if name in row:
                fact['declared'] = str(row[name])[:48]
                if _quantity(row[name], _FIELDS[name]) != _quantity(value, _FIELDS[name]):
                    fact['decision'] = 'conflict'
                    row[name] = None
                    gaps.append(f'{ref}.{name} 的声明与手册冲突，暂停采用')
                else:
                    fact['decision'] = 'confirmed'
            else:
                row[name] = value
            evidence.append(fact)

        facts = (entry.facts or {}) if entry else {}
        if is_load:
            mode = (part.props or {}).get('Boardwise.SupplyMode')
            if (identity in ('TLV9062IDR','LM5164DDAR','SN65HVD231DR') or
                    (identity=='CH340N' and _has_pin(pins,'8',('V3',),endpoint.net))):
                if (mpn and maker==('WCH' if identity=='CH340N' else 'TI') and (not code or entry)
                        and ref not in model.duplicate_designators and ref not in model.cross_page_designators
                        and part.designator==ref and all(str(n).strip() for n in pins)):
                    _pin_conditions(part,pins,endpoint,mode,model.unproven_nets or (),accept,gaps)
                continue
            rows = [r for r in facts.get('supply_pins', ()) if number in r['pins'] and
                    r['name'].upper() == pins[number].name.strip().upper() and 'v_operating' in r]
            applicable = [r for r in rows if 'mode' not in r or r['mode'] == mode]
            if len(applicable) == 1:
                record, = applicable
                for key, v in zip(('MinVoltage','MaxVoltage'), record['v_operating'], strict=True):
                    accept(key, _volts(v), record['provenance'], record.get('mode','推荐工作范围'))
            elif rows:
                gaps.append(f'{endpoint.pin} 工作模式未唯一匹配，请核实 Boardwise.SupplyMode')
        elif entry and entry.category == 'ic.ldo' and ldo_output_pin(entry) == number:
            fixed = facts.get('ldo', {}).get('fixed_output')
            if fixed and _has_pin(pins, number, ('OUT','VOUT')):
                accept('SupplyVoltage', _volts(fixed['volts']), fixed['provenance'], '稳压工作时的标称值')

        if maker not in ('', 'TI') or (code and not entry):
            continue
        ground = (_has_pin(pins,'2',('GND',)) and is_ground_net(pins['2'].net)
                  and pins['2'].net not in (model.unproven_nets or ()))
        if identity == 'SN65HVD230DR' and is_load and number == '3' and ground and (
                _has_pin(pins,'3',('VCC',)) and _has_pin(pins,'8',('RS',),endpoint.net)):
            # SLOS346O, Table 8.5. 370 uA typical requires TJ/ambient and supply evidence.
            accept('PeakCurrent','600uA','TI SLOS346O p.5 引脚，p.7 §8.5 ICC',
                   '待机，RS 直接接 VCC，推荐工况内的稳态上限，不含瞬态',_CAN)
        if identity != 'TLV75533PDBVR' or not ground or not (
                _has_pin(pins,'1',('IN','VIN')) and _has_pin(pins,'5',('OUT','VOUT'))):
            continue
        if is_load and number == '1':
            for name, value in [('MinVoltage','1.45V'),('MaxVoltage','5.5V')]:
                accept(name,value,'TI SBVS320D p.3–4 §5.3','输入工作范围，另核压差',_TLV)
        if not is_load and number == '5':
            if not _has_pin(pins,'3',('EN',),pins['1'].net) or pins['1'].net in (model.unproven_nets or ()):
                gaps.append(f'{ref} EN 未证实直连 VIN，未假定稳压输出')
                continue
            accept('SupplyVoltage','3.3V','TI SBVS320D p.3, p.14, p.23 表 8-1',
                   'DBV，EN 接 VIN，按已稳压的标称输出估算，另核输入及温度',_TLV)
            accept('CurrentLimit','500mA','TI SBVS320D p.4 §5.3',
                   '推荐连续输出上限，结温 −40 至 125 °C，另核散热',_TLV)
    return fields, evidence, sorted(set(gaps))


def demand_evidence(model, roles, fields, library=None, switched=()):
    """Review each actual supply pin even if no region can be budgeted."""
    rows = {}
    counts = Counter(x.pin.rpartition('.')[0] for x in roles.loads)
    for end in roles.loads:
        ref = end.pin.rpartition('.')[0]
        part = model.components[ref]
        if not end.certain or assembly_uncertain(part) or not end.net or end.net in (model.unproven_nets or ()):
            continue
        data = fields.get(ref,{})
        peak = _quantity(data.get('PeakCurrent'),'A')
        normal = _quantity(data.get('LoadCurrent'),'A')
        if counts[ref]!=1 or (normal is not None and peak is not None and peak<normal):
            peak = None
        rows[end.pin] = dict(net=end.net,missing_current=peak is None,
            peak_a=float(peak) if peak is not None else None,
            basis='供电脚未取得唯一的最大需求，核对工况、负载和手册' if peak is None else '已核对 PeakCurrent 单位、脚位与正常电流关系')
    # A source rating cannot stand in for an aggregate demand. External
    # connections can draw additional current without being board inlets.
    rails = {r['net'] for r in rows.values()}
    for end in roles.sources:
        ref = end.pin.rpartition('.')[0]
        if not end.certain or assembly_uncertain(model.components[ref]):
            continue
        rails.add(end.net)
        rows.setdefault(end.pin,dict(net=end.net,scope='rail',missing_current=True,peak_a=None,
            basis='电源端的额定能力不能证明整条支路的最大需求上限，需核对同时负载'))
    blocked = set(model.duplicate_designators) | set(model.cross_page_designators)
    rails.update(switched)
    for ref,part in model.components.items():
        if ref in blocked or assembly_uncertain(part) or classify_part(part,library=library).kind!='connector':
            continue
        numbers=Counter(p.number for p in part.pins)
        for pin in part.pins:
            if not pin.number or numbers[pin.number]!=1 or pin.net not in rails:
                continue
            rows.setdefault(f'{ref}.{pin.number}',dict(net=pin.net,scope='port',missing_current=True,peak_a=None,
                basis='接口连接已识别供电网，外接负载的需求上限及方向待核实'))
    return rows
