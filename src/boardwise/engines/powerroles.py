"""电源审查第一里程碑：从一块的单板模型里列候选端点与潜在串联器件。

本模块只做**角色识别**，不选审查路径、不判定哪条链路真正构成保护、不替
``analyze_protection`` 填表。它回答三个问题：哪些脚有证据是供电输入或稳压
输出（``sources``），哪些脚有证据是用电输入（``loads``），哪些两端器件可能
串在供电路径上（``links``）。候选是否足够可信由 ``certain`` / ``state``
两个字段分开陈述，调用方据此决定要不要送进影响分析。

证据口径刻意保守，全部来自传入的 ``DesignModel`` 与货架：

* 位号前缀与引脚名只做部件族判断；决定方向至少还要有引脚角色、网络名或
  货架类别之一，绝不单凭 ``VCC`` / ``OUT`` / 位号认定方向。
* 货架只采信 ``verified`` 的类别与 facts；``machine_verified`` / ``candidate``
  的声明不参与角色结论（与 ``rules.facts`` 的结论闸一致）。模型自带的
  值/型号/元数据只是弱声明，不足以把普通 IC 的 OUT 脚说成电源。
* 接口连接器不是电源：脚名是 OUT/VOUT/OUTPUT 的连接器、以及接在已确认
  稳压输出网上的连接器不输出为 source；普通 IC 的 IN/OUT 信号脚同理。
* 缺脚号、重复脚号、重复位号、未接网络或 ``unproven_nets`` 上的端点一律
  不确立，并记进 ``gaps``。重复位号与越界/多脚的选择留给审查线主流程。
* 链路只报两端、两网不同、均非地的非电容器件；一端接地的真实 F/FU
  保险丝例外保留为 ``fuse`` + ``unknown`` 的接地异常证据，不参与保护网
  推断。保险丝、0R、磁珠按“已装且直流导通”的显式常规假设记为 closed
  （有显式 DNP/断开标记则 open）；标值 0R/0Ω 的跳线按 closed，显式 DNP
  优先 open，其他焊桥/跳线默认 unknown；二极管、开关、非零电阻等未建模
  两端器件记为 ``unknown`` + ``unknown``，绝不假设导通。装配/值证据自相
  矛盾时 state 记 unknown。
* 受控通路 IC（明确 Load Switch，或同时有 VIN、VOUT、ON/CTRL 且非已知
  稳压器）的输入不列普通终端负载；``controlled_terminals`` 只返回两侧
  已核实且无歧义的脚号。``controls`` 另存这些候选通路和漏源脚明确的场效应管。
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from math import isfinite
from typing import Any

from boardwise.core.model import Component, DesignModel, Pin, is_ground_net
from boardwise.core.partkind import (
    KIND_CAPACITOR,
    KIND_CONNECTOR,
    KIND_DIODE,
    KIND_FUSE,
    KIND_IC,
    KIND_INDUCTOR,
    KIND_RELAY,
    KIND_RESISTOR,
    KIND_SWITCH,
    KIND_TESTPOINT,
    KIND_TRANSISTOR,
    classify_part,
    shelf_declaration,
)
from boardwise.core.parts import (
    FACTS_TRUST_VERIFIED,
    PartEntry,
    PartLibrary,
    parse_resistance_field,
    resolve_component_facts,
)
from boardwise.core.pinrole import pin_role
from boardwise.core.power_domains import ldo_output_pin
from boardwise.core.railquery import is_supply_name, name_states_volts
from boardwise.core.values import parse_resistance_ohms

__all__ = ["Endpoint", "Link", "ControlledLink", "PowerRoles", "controlled_terminals", "discover_power",
           "operating_evidence"]


@dataclass
class Endpoint:
    """One candidate power endpoint.

    ``certain`` is true only when the evidence is explicit: a named supply
    input pin, a battery's positive terminal, a verified regulator's declared
    output/input, or an IC supply pin. Net-name-only and protection-context
    readings stay false.
    """

    pin: str
    net: str
    basis: str
    certain: bool


@dataclass
class Link:
    """One potential series power device (two terminals, two non-ground nets)."""

    ref: str
    kind: str  # fuse | zero | jumper | bead | unknown
    state: str  # open | closed | unknown
    basis: str


@dataclass
class ControlledLink(Link):
    """One uncertain conduction pair. Keep every parallel pad as evidence."""

    nets: list[str]
    pins: list[str]
    terminals: list[list[str]]
    controls: list[dict[str, str]]


@dataclass
class PowerRoles:
    """What role discovery found; every list is sorted and duplicate-free."""

    sources: list[Endpoint]
    loads: list[Endpoint]
    links: list[Link]
    gaps: list[str]
    conflicts: dict[str, str] = field(default_factory=dict)
    controls: list[ControlledLink] = field(default_factory=list)
    opaque_contacts: dict[str, set[str]] = field(default_factory=dict)


LINK_KINDS = frozenset({"fuse", "zero", "jumper", "bead", "unknown"})

_REGULATOR_CATEGORIES = frozenset({"ic.ldo", "ic.buck"})
_REGULATOR_WORDS = (
    "ldo",
    "low dropout",
    "linear regulator",
    "voltage regulator",
    "regulator",
    "buck",
    "boost",
    "buck-boost",
    "step-down",
    "step down",
    "dc-dc",
    "dcdc",
    "稳压",
    "降压",
    "升压",
    "线性电源",
)
_REGULATOR_MPN = re.compile(
    r"(?:AMS1117|AZ1117|LM1117|LM317|LM337|LM117|RT9013|XC6206|ME6211|HT7333|"
    r"HT7533|TLV1117|NCP1117|MIC5219|MP1584|MP2307|MP2315|LM2596|LM2576|"
    r"TPS5430|TPS562\d*|SY8068|SY8205|JW5068|XL4015|XL6009|L78\d\d|LM78\d\d)",
    re.IGNORECASE,
)
_POWER_CONNECTOR_TEXT = re.compile(
    r"(?:DC[-_ ]?JACK|DC[-_ ]?0\d\d|DCJ|BARREL|POWER\s+JACK|POWER\s+CONNECTOR|"
    r"PWR[ _]JACK|PWR[ _]CONN|XT\d0|BATTERY\s+(?:HOLDER|CONNECTOR)|"
    r"电池盒|电池座|电源座|电源接口|电源输入|DC座|DC接口)",
    re.IGNORECASE,
)
_BATTERY_TEXT = re.compile(
    r"(?:BATTERY|锂电池?|锂电|18650|CR20\d\d|CR2032|LIR\d+|LIPO|LI-ION|NIMH|"
    r"镍氢|纽扣电池)",
    re.IGNORECASE,
)
_BATTERY_DESIGNATOR = re.compile(r"^(?:BT|BAT|BATT|BATTERY)\d", re.IGNORECASE)
_BATTERY_POSITIVE = frozenset(
    {"+", "POS", "POSITIVE", "BAT+", "BATT+", "BATTERY+", "+BAT", "+BATT", "VBAT", "V+"}
)
_BATTERY_NEGATIVE = frozenset(
    {"-", "NEG", "NEGATIVE", "GND", "VSS", "BAT-", "BATT-", "BATTERY-", "-BAT", "V-"}
)
_EXPLICIT_POWER_PIN = frozenset(
    {
        "DCIN", "DC_IN", "DC+", "PWR_IN", "POWER_IN", "VIN+", "VINP", "VIN_DC",
        "PWR+", "PWR", "INPUT", "IN+",
    }
)
#: Connector *port* names that are explicit input evidence. Generic supply
#: names (VCC/VBUS/VDD/+5V) are not direction evidence: they stay candidates.
_CONNECTOR_INPUT_PIN = re.compile(
    r"^(?:VIN|PWR_?IN|POWER_?IN|DC_?IN|DC\+|INPUT|IN\+|PWR\+|SUPPLY|"
    r"(?:VCC|VDD|VBUS|VBAT)_?IN)\d*$"
)
_FUSE_HOLDER_TEXT = re.compile(
    r"(?:FUSE\s*(?:HOLDER|CLIP|SOCKET|BLOCK|BOX|CARRIER)|FUSEHOLDER|"
    r"保险(?:丝)?座|保险丝夹|保险丝盒|保险座)",
    re.IGNORECASE,
)
_FUSE_TEXT = re.compile(
    r"(?:FUSE|保险丝|保险管|保险|自恢复保险|PPTC|POLYFUSE|RESETTABLE\s+FUSE)",
    re.IGNORECASE,
)
_JEWELER_TEXT = re.compile(
    r"(?:JUMPER|SOLDER\s*BRIDGE|SOLDERBRIDGE|焊桥|焊盘短接|跳线|短接点|"
    r"SOLDER\s*JUMPER|SOLDERJUMPER)",
    re.IGNORECASE,
)
_JEWELER_PREFIX = frozenset({"JP", "SB", "SJ", "JMP", "BRIDGE"})
_BEAD_TEXT = re.compile(r"(?:磁珠|FERRITE(?:\s+BEAD)?|BEAD)", re.IGNORECASE)
_BEAD_PREFIX = frozenset({"FB", "LBEAD", "BEAD"})
_DIODE_TEXT = re.compile(r"(?:TVS|ZENER|ESD|二极管|DIODE)", re.IGNORECASE)
_LOAD_VALUE = re.compile(r"(?:\bLOAD\b|负载)", re.IGNORECASE)
_LOAD_SWITCH_TEXT = re.compile(
    r"(?:\bLOAD[\s_-]*SWITCH\b|\bLOADSWITCH\b|负载开关|高侧开关)",
    re.IGNORECASE,
)
_SUPPLY_VALUE = re.compile(r"(?:^|[^A-Z])(?:SUPPLY|供电|电源输入|电源)(?:$|[^A-Z])", re.IGNORECASE)
_CAPACITOR_PREFIX = frozenset({"C"})
_IC_PREFIX = frozenset({"U", "IC", "DRV"})

_OPEN_MARK = re.compile(
    r"(?:\b(?:DNP|DNF|DO\s+NOT\s+POPULATE|NOT\s+POPULATED|UNPOPULATED|NOPOP|"
    r"NO\s+LOAD|OPEN|DISCONNECTED|OFF|NC)\b|不装|不贴|不焊|空贴|未贴|未装|"
    r"断开|未连接)",
    re.IGNORECASE,
)
_CLOSED_MARK = re.compile(
    r"(?:\b(?:SHORT|SHORTED|CLOSED|CONNECTED)\b|已短接|短接|连通|闭合|导通)",
    re.IGNORECASE,
)
_ASSEMBLY_KEY = re.compile(
    r"(?:DNP|POPULATE|BOM|ASSEMBLY|装配|贴装|贴片|焊接|CONVERT\s+TO\s+PCB|"
    r"SHORT|短接|OPEN|CLOSED|STATE|STATUS)",
    re.IGNORECASE,
)
_FALSE_VALUES = frozenset({"no", "false", "0", "n", "否", "不", "没有"})
_TRUE_VALUES = frozenset({"yes", "true", "1", "y", "是"})
_UNFITTED = re.compile(
    r"\b(?:DNP|DNF|DO\s+NOT\s+POPULATE|NOT\s+POPULATED|UNPOPULATED|NOPOP)\b|不装|不贴|不焊|空贴|未贴|未装",
    re.IGNORECASE,
)


def _entry_of(comp: Component, library: PartLibrary | None) -> PartEntry | None:
    if library is None:
        return None
    try:
        entry, _matched = resolve_component_facts(library, comp)
    except Exception:  # noqa: BLE001 — an unreadable shelf entry is no evidence
        return None
    return entry


def _is_verified(entry: PartEntry | None) -> bool:
    return (
        entry is not None
        and getattr(entry, "facts_trust", FACTS_TRUST_VERIFIED) == FACTS_TRUST_VERIFIED
        and getattr(entry, "category_trust", FACTS_TRUST_VERIFIED) == FACTS_TRUST_VERIFIED
    )


def _declared_text(comp: Component, entry: PartEntry | None) -> str:
    """The part's own declarations and, only when verified, its shelf identity."""
    props = comp.props or {}
    # Manufacturer is deliberately absent: a maker called "xcfuse" is not a
    # fuse, and a part's identity must not be inferred from its vendor string.
    parts: list[str] = [
        comp.value,
        comp.mpn,
        comp.footprint,
    ]
    for key in ("Type", "LCSC Part Name", "Supplier Footprint", "device_name", "Description", "描述"):
        value = props.get(key)
        if isinstance(value, str) and value.strip():
            parts.append(value)
    if _is_verified(entry):
        parts.extend([str(entry.value or ""), str(entry.mpn or "")])
    return " | ".join(part for part in parts if part)


def _designator_prefix(comp: Component) -> str:
    match = re.match(r"^([A-Za-z]+)", comp.designator or "")
    return match.group(1).upper() if match else ""


def _is_connector(comp: Component, kind: str, category: str | None) -> bool:
    return (
        kind == KIND_CONNECTOR
        or category == "connector"
        or _designator_prefix(comp) in {"J", "P", "H", "CN", "USB"}
    )


def _pin_name(pin: Pin) -> str:
    return re.sub(r"\s+", " ", (pin.name or "").strip()).upper()


def _pin_ref(comp: Component, pin: Pin) -> str:
    return f"{comp.designator}.{pin.number}"


def _positive_supply_name(net: str | None) -> bool:
    """A *positive* supply rail name, never a ground/negative/logic-output name."""
    text = str(net or "").strip()
    if not text or is_ground_net(text):
        return False
    upper = text.upper()
    if upper.startswith("-"):
        return False
    if any(token in upper for token in ("VEE", "VSS", "VREFN")):
        return False
    if re.search(r"(?:^|[^A-Z])(?:OUT|OUTPUT|VOUT)(?:[^A-Z]|$)", upper):
        return False
    stated = name_states_volts(text)
    if stated:
        return not stated.strip().startswith("-")
    return is_supply_name(text)


def _is_supply_input_pin(name: str) -> bool:
    """Strict role+name test used for IC supply pins and connectors."""
    text = (name or "").strip()
    if not text:
        return False
    normalized = re.sub(r"\s+", "", text).upper()
    if normalized in _EXPLICIT_POWER_PIN:
        return True
    if pin_role(text) == "OUT":
        return False
    # AVDD/DVDD/VCCA/VCCIO/... are explicit IC supply names that pinrole does
    # not enumerate. VOUT is excluded by the role test above.
    if re.fullmatch(r"[A-Z]{0,3}(?:VDD|VCC|VBAT|VBUS)[A-Z0-9_]*", normalized):
        return True
    if pin_role(text) != "IN":
        return False
    return is_supply_name(text)


def _explicit_power_input_name(name: str) -> bool:
    """Connector pin names that themselves say "power input".

    ``VIN`` / ``PWR_IN`` / ``SUPPLY`` are directions. ``VCC`` / ``VBUS`` /
    ``+5V`` are supply vocabulary without a direction, so they stay candidates.
    """
    text = (name or "").strip()
    if not text:
        return False
    if pin_role(text) == "OUT":
        return False
    normalized = re.sub(r"\s+", "", text).upper()
    if normalized in _EXPLICIT_POWER_PIN:
        return True
    return bool(_CONNECTOR_INPUT_PIN.fullmatch(normalized))


def _resistance_ohms(text: str) -> Decimal | None:
    stripped = (text or "").strip()
    if not stripped:
        return None
    parsed = parse_resistance_field(stripped, shorthand=True)
    if parsed is not None:
        return parsed
    first = stripped.split()[0]
    if first != stripped:
        return parse_resistance_field(first, shorthand=True)
    return None


def _regulator_basis(
    comp: Component, entry: PartEntry | None, classification_kind: str
) -> str:
    """Why this part is read as a voltage regulator; "" when nothing says so."""
    declared = (comp.props or {}).get('Boardwise.Converter')
    if declared in ('LDO','Buck','Boost'):
        return f'Boardwise.Converter 声明为 {declared}'
    if str(comp.mpn or '').strip().upper() == 'TLV75533PDBVR':
        return 'TI SBVS320D p.3、23，TLV75533PDBVR 固定输出 LDO'
    category = shelf_declaration(entry)
    if category in _REGULATOR_CATEGORIES:
        return f"货架已核验类别 {category}"
    text = _declared_text(comp, entry)
    low = text.lower()
    for word in _REGULATOR_WORDS:
        if word in low:
            return f"器件自述含“{word}”"
    hit = _REGULATOR_MPN.search(text)
    if hit:
        return f"型号 {hit.group(0)} 属常见稳压器"
    return ""


def _controlled_pin_sides(
    pin: Pin, *, explicit_switch: bool
) -> tuple[bool, bool, bool]:
    """Whether one pin names the input, output, or ON/CTRL terminal."""
    key = re.sub(r"[\s_\-/]+", "", _pin_name(pin))
    is_vin = bool(re.fullmatch(r"VIN\d*\+?", key))
    is_vout = bool(re.fullmatch(r"VOUT\d*\+?", key))
    if explicit_switch:
        is_vin = is_vin or bool(re.fullmatch(r"IN\d*\+?", key))
        is_vout = is_vout or bool(re.fullmatch(r"OUT\d*\+?", key))
    is_control = bool(re.fullmatch(r"(?:ON|CTRL|ONCTRL|CTRLON)\d*", key))
    return is_vin, is_vout, is_control


def _is_controlled_path_component(comp: Component) -> bool:
    """A non-regulator IC whose input is switched through to its output."""
    if _regulator_basis(comp, None, "unknown"):
        return False
    explicit_switch = bool(_LOAD_SWITCH_TEXT.search(_declared_text(comp, None)))
    if explicit_switch:
        return True
    sides = [
        _controlled_pin_sides(pin, explicit_switch=False) for pin in comp.pins
    ]
    return all(any(side[index] for side in sides) for index in range(3))


def controlled_terminals(comp: Component) -> tuple[str, str] | None:
    """Return verified ``(input, output)`` pin numbers for a controlled-path IC.

    A named Load Switch, or a non-regulator IC with VIN, VOUT and ON/CTRL,
    qualifies.  Both sides must each identify exactly one pin with a unique,
    non-empty number; otherwise no path is claimed.  A returned pair is only
    a candidate for the caller to check for an unmodelled bypass, never proof
    that the switch is closed.
    """
    if not _is_controlled_path_component(comp):
        return None
    explicit_switch = bool(_LOAD_SWITCH_TEXT.search(_declared_text(comp, None)))
    inputs: list[Pin] = []
    outputs: list[Pin] = []
    for pin in comp.pins:
        is_vin, is_vout, _ = _controlled_pin_sides(
            pin, explicit_switch=explicit_switch
        )
        if is_vin:
            inputs.append(pin)
        if is_vout:
            outputs.append(pin)
    numbers: list[str] = []
    for candidates in (inputs, outputs):
        if len(candidates) != 1:
            return None
        number = str(candidates[0].number or "").strip()
        if not number:
            return None
        if sum(str(pin.number or "").strip() == number for pin in comp.pins) != 1:
            return None
        numbers.append(number)
    if numbers[0] == numbers[1]:
        return None
    return numbers[0], numbers[1]


def _is_battery(comp: Component, text: str) -> tuple[bool, bool]:
    """``(is_battery, strong_text_evidence)``."""
    hit = _BATTERY_TEXT.search(text)
    if hit:
        return True, True
    if _BATTERY_DESIGNATOR.match(comp.designator or ""):
        return True, False
    return False, False


def _is_power_connector_text(text: str) -> bool:
    return bool(_POWER_CONNECTOR_TEXT.search(text))


def _pin_usable(
    model: DesignModel,
    comp: Component,
    pin: Pin,
    gaps: list[str],
    *,
    report_unproven: bool = True,
) -> bool:
    """Whether one pin can carry an endpoint/link claim at all."""
    number = str(pin.number or "").strip()
    if not number:
        gaps.append(f"{comp.designator} 有引脚缺脚号，未确立其电源角色")
        return False
    net = (pin.net or "").strip()
    if not net:
        if pin_role(pin.name) == "IN" and is_supply_name(pin.name):
            gaps.append(f"{_pin_ref(comp, pin)} 供电脚未接网络，未确立")
        return False
    if model.unproven_nets and (net in model.unproven_nets):
        if report_unproven:
            gaps.append(f"{_pin_ref(comp, pin)} 所在网络 {net} 未证，未确立")
        return False
    return True


def _collect_pins(
    model: DesignModel,
    comp: Component,
    gaps: list[str],
) -> tuple[dict[str, Pin], set[str], bool]:
    """Usable pins by number, numbers refused as duplicates, and "has bad pin"."""
    numbers: dict[str, list[Pin]] = {}
    missing = False
    for pin in comp.pins:
        number = str(pin.number or "").strip()
        if not number:
            missing = True
            continue
        numbers.setdefault(number, []).append(pin)
    bad = {number for number, pins in numbers.items() if len(pins) > 1}
    if bad:
        gaps.append(
            f"{comp.designator} 引脚号重复（{', '.join(sorted(bad))}），未确立这些脚"
        )
    if missing:
        gaps.append(f"{comp.designator} 有引脚缺脚号，未确立其电源角色")
    usable: dict[str, Pin] = {}
    for number, pins in numbers.items():
        if number in bad or len(pins) != 1:
            continue
        pin = pins[0]
        if not _pin_usable(model, comp, pin, gaps):
            continue
        usable[number] = pin
    return usable, bad, missing


def _ground_pin(pin: Pin) -> bool:
    if pin_role(pin.name) == "GND":
        return True
    net = (pin.net or "").strip()
    return bool(net) and is_ground_net(net)


def _marker_text(comp: Component, *, include_export_flags: bool = True) -> tuple[str, bool, bool]:
    """Text used for assembly/value state, plus no/yes flags from assembly props."""
    chunks: list[str] = [comp.value or "", comp.footprint or ""]
    open_flag = False
    closed_flag = False
    for key, value in (comp.props or {}).items():
        if not _ASSEMBLY_KEY.search(str(key)):
            continue
        text = str(value) if not isinstance(value, bool) else ("true" if value else "false")
        chunks.append(text)
        low = str(key).lower()
        if "dnp" in low:
            if value is True or low and str(value).strip().lower() in _TRUE_VALUES | {"dnp"}:
                open_flag = True
        if (any(word in low for word in ("populate", "贴装", "贴片", "装配")) or
                (include_export_flags and any(word in low for word in ("convert to pcb", "add into bom")))):
            if str(value).strip().lower() in _FALSE_VALUES:
                open_flag = True
        if any(word in low for word in ("short", "close", "短接")):
            if value is True or str(value).strip().lower() in _TRUE_VALUES | {"short", "closed", "短接"}:
                closed_flag = True
    return " | ".join(chunk for chunk in chunks if chunk), open_flag, closed_flag


def _assemble_state(comp: Component, kind: str) -> tuple[str, str]:
    """Return ``(state, reason)`` for one two-terminal candidate."""
    text, open_flag, closed_flag = _marker_text(comp)
    # Part labels commonly use underscores as token delimiters (e.g. SJ_DNP).
    text = text.replace("_", " ")
    saw_open = open_flag or bool(_OPEN_MARK.search(text))
    saw_closed = closed_flag or bool(_CLOSED_MARK.search(text))
    zero_jumper = kind == "jumper" and _resistance_ohms(comp.value or "") == 0
    if zero_jumper and saw_open:
        return "open", "装配属性/值显式断开或不装，优先于 0R/0Ω 闭合标值"
    if saw_open and saw_closed:
        return "unknown", "装配属性/值同时给出断开与闭合，保守记未知"
    if saw_open:
        return "open", "装配属性/值显式断开或不装"
    if saw_closed:
        return "closed", "装配属性/值显式闭合或已短接"
    if kind == "fuse":
        return "closed", "按保险丝已装且完好导通的常规假设"
    if kind == "zero":
        return "closed", "按 0Ω 电阻已装且导通的常规假设"
    if kind == "bead":
        return "closed", "按磁珠已装且直流导通的常规假设"
    if zero_jumper:
        return "closed", "跳线标值 0R/0Ω，按已闭合"
    if kind == "jumper":
        return "unknown", "跳线/焊桥未声明开合，默认不假设导通"
    return "unknown", "模型不判定该类器件导通"


def _controlled_link(item, gaps: list[str]) -> ControlledLink | None:
    """Identify actual current terminals without inferring a drive level or polarity."""
    comp = item["comp"]
    ref = comp.designator
    if len(comp.pins) < 3 or item["regulator"]:
        return None
    if item["controlled"]:
        pair = controlled_terminals(comp)
        if not pair:
            gaps.append(f"{ref} 受控器件的输入、输出脚不能唯一配对，未建立通路")
            return None
        groups = [[number] for number in pair]
        control_pins = [p for p in comp.pins if _controlled_pin_sides(p, explicit_switch=False)[2]
                        or _pin_name(p) in {"EN", "ENABLE"}]
        label = "受控开关输入与输出"
    elif item["kind"] == KIND_TRANSISTOR:
        # A package may repeat a drain/source on several pads. A second
        # channel (two gates, or different nets on one side) cannot be merged.
        names = [_pin_name(p) for p in comp.pins]
        control_names = {"G", "GATE", "栅极"}
        channel = ({"D", "DRAIN", "漏极"}, {"S", "SOURCE", "源极"})
        if not all(any(n in side for n in names) for side in channel):
            return None
        control_pins = [p for p in comp.pins if _pin_name(p) in control_names]
        if len(control_pins) != 1 or any(n not in control_names | channel[0] | channel[1] for n in names):
            gaps.append(f"{ref} 漏源与控制脚不能唯一配对，未建立通路")
            return None
        groups = [[str(p.number).strip() for p in comp.pins if _pin_name(p) in side] for side in channel]
        label = "场效应管漏极与源极"
    else:
        return None
    usable = item["usable"]
    if item["bad"] or item["missing_number"] or any(n not in usable for group in groups for n in group):
        gaps.append(f"{ref} 通流脚或网络证据不完整，未建立通路")
        return None
    sides = [[usable[n] for n in sorted(group)] for group in groups]
    if any(len({p.net.strip() for p in side}) != 1 for side in sides):
        gaps.append(f"{ref} 同侧通流脚分属不同网络，未建立通路")
        return None
    nets = [side[0].net.strip() for side in sides]
    if nets[0] == nets[1] or any(is_ground_net(n) for n in nets):
        return None
    terminals = [[_pin_ref(comp, p) for p in side] for side in sides]
    controls = [{"pin": _pin_ref(comp, pin), "name": pin.name, "net": (pin.net or "").strip()}
                for pin in control_pins]
    marker, omitted, shorted = _marker_text(comp, include_export_flags=False)
    marker = marker.replace("_", " ")
    unfitted = (omitted or _UNFITTED.search(marker)) and not (shorted or _CLOSED_MARK.search(marker))
    # OFF does not establish reverse blocking. Neither a populated part nor a
    # label such as CLOSED is proof that the channel carries current here.
    reason = "明确不装" if unfitted else "导通与反向阻断待核实"
    basis = f"{label} {'、'.join(terminals[0])} 与 {'、'.join(terminals[1])}，{reason}"
    return ControlledLink(ref, "controlled", "open" if unfitted else "unknown", basis,
                          nets, [side[0] for side in terminals], terminals, controls)


# Only these ordering codes are covered by the reviewed YFP function table.
_TI_HIGH = {"TPS22916BYFPR", "TPS22916BYFPT", "TPS22916CYFPR", "TPS22916CYFPT",
            "TPS22916CNYFPR", "TPS22916CNYFPT"}
_TI_LOW = {"TPS22916BLYFPR", "TPS22916CLYFPR", "TPS22916CLYFPT", "TPS22916CNLYFPR"}
_CATALOGUE = {"C22379475": "2N7002K"}
_TI_SHEET = {
    "source": "TI SLVSDO5F 第 3–5、17 页，表 5-1、§6.3、§6.5、§8.3.3、表 8-1",
    "url": "https://www.ti.com/lit/ds/symlink/tps22916.pdf",
    "sha256": "a4d81b70556d5564aaee9baf455b7651375a94c629448f3f7e7ced2f5c41b33f",
}
_MOS_SHEET = {
    "source": "宏嘉诚 2N7002K（C22379475）第 1–2 页，SOT-23 脚位、IDSS、RDS(on)、VSD",
    "url": "https://datasheet.lcsc.com/datasheet/pdf/a2f43c1a60a861bf3c8ac550bcf5f81c.pdf?productCode=C22379475",
    "sha256": "b69fa0671c8c604820d8432507e7f94914e717725f54dd34c691cd6488b92441",
}


def _drive_volts(value):
    # Exact decimal limits. Do not interpret a rail name, logic label or unitless value.
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,12})?\s*[Vv]", value.strip()):
        return Decimal(value.strip()[:-1].strip())
    return None


def _switch_mode(high, nets, props, evidence):
    vin = _drive_volts(props.get("Boardwise.VIN"))
    if vin is None or not 1 <= vin <= Decimal("5.5"):
        return "请给出 Boardwise.VIN，推荐输入范围为 1 至 5.5 V"
    evidence["levels"][nets["A2"]] = str(vin)
    on = _drive_volts(props.get("Boardwise.ON"))
    fixed = {nets["B1"]: Decimal(0), nets["A2"]: vin}.get(nets["B2"])
    if fixed is not None:
        if "Boardwise.ON" in props and on != fixed:
            return "声明的 ON 电压与使能脚实际接线冲突"
        on = fixed
    elif is_ground_net(nets["B2"]):
        return "ON 与 B1 的地网不同，请先确认参考电位"
    if on is None or not (0 <= on <= Decimal("0.35") or 1 <= on <= Decimal("5.5")):
        return "请核实 Boardwise.ON，低电平为 0 至 0.35 V，高电平为 1 至 5.5 V"
    evidence["levels"][nets["B2"]] = str(on)
    if nets["B2"] == nets["A1"]:
        return "ON 与输出同网，需另核启动和反馈工况"
    enabled = (on >= 1) == high
    mode = f"VIN={vin} V，ON={on} V，{'高' if high else '低'}有效"
    if fixed is not None:
        mode += "，ON 与 " + ("GND" if on == 0 else "VIN") + " 同网"
    vout = _drive_volts(props.get("Boardwise.VOUT"))
    if "Boardwise.VOUT" in props:
        if vout is None or not 0 <= vout <= Decimal("5.5"):
            return "Boardwise.VOUT 超出 0 至 5.5 V 或格式有误"
        evidence["levels"][nets["A1"]] = str(vout)
        mode += f"，VOUT={vout} V"
    if "Boardwise.RCB" in props:
        if props["Boardwise.RCB"] != "held" or not enabled or vout is None or vout <= vin:
            return "需使能、VOUT 高于 VIN 且独立确认反向保护已动作并持续保持（Boardwise.RCB=held）"
        evidence["entries"] = dict.fromkeys(evidence["entries"], "open")
        return mode + "，按声明的反向保护已动作且持续保持推演，未计漏电"
    if enabled and vout is not None and vout > vin:
        return mode + "，反向偏置。仅凭压差不能确定保护是否已动作，请核实反向电流与响应过程"
    evidence["entries"][evidence["pads"][0]] = "closed" if enabled else "open"
    return (mode + ("，允许 VIN 向 VOUT 通流" if enabled else "，VIN 向 VOUT 关断") +
            "。请核实反向保护是否已触发并保持，不能仅凭 ON 电平或典型响应时间判定隔离")


def _mos_mode(nets, props, evidence):
    vgs = _drive_volts(props.get("Boardwise.VGS"))
    if nets["1"] == nets["2"]:
        if "Boardwise.VGS" in props and vgs != 0:
            return "栅源同网与声明的 VGS 冲突"
        vgs = Decimal(0)
    if nets["1"] == nets["3"]:
        return "栅漏同网，需另核偏置与反馈工况"
    if vgs not in (0, Decimal("4.5"), 10):
        return "请核实 Boardwise.VGS。只采用 0、4.5、10 V 测试点，门限电压不能证明充分导通"
    evidence["vgs"] = str(vgs)
    evidence["entries"][evidence["pads"][0]] = "open" if vgs == 0 else "closed"
    channel = "沟道关断" if vgs == 0 else "按手册 RDS(on) 测试点允许漏极向源极通流"
    return f"VGS={vgs} V，{channel}。按 25 ℃ 测试条件，源极向漏极仍需核实偏置、体二极管和实际电流"


def _device_mode(comp, link, model, library):
    props = comp.props or {}
    mpn = (comp.mpn or "").strip().upper()
    switch = mpn in _TI_HIGH | _TI_LOW
    if not switch and mpn != "2N7002K":
        return None
    pads = list(link.pins)
    result = {"mpn": mpn, "pads": pads, "entries": dict.fromkeys(pads, "unknown"), "levels": {}}
    makers = {"TI", "TEXAS INSTRUMENTS", "TI(德州仪器)", "德州仪器"} if switch else {
        "R+O", "宏嘉诚", "R+O(宏嘉诚)"}
    entry = _entry_of(comp, library)
    code = (comp.lcsc_part or "").strip().upper()
    if ((comp.manufacturer and comp.manufacturer.strip().upper() not in makers)
            or (_CATALOGUE.get(code, mpn if switch else None) != mpn)
            or (_is_verified(entry) and (
                (entry.mpn and entry.mpn.strip().upper() != mpn)
                or (entry.manufacturer and entry.manufacturer.strip().upper() not in makers)
                or (entry.lcsc and comp.lcsc_part and entry.lcsc.upper() != comp.lcsc_part.upper())))):
        return {**result, "basis": "请核对制造商、完整订购号和供应商料号，身份不足或冲突"}
    names = ({"A2": "VIN", "A1": "VOUT", "B2": "ON", "B1": "GND"} if switch
             else {"3": "D", "2": "S", "1": "G"})
    pins = {str(p.number): _pin_name(p) for p in comp.pins}
    nets = {str(p.number): (p.net or "").strip() for p in comp.pins}
    if (pins != names or len(comp.pins) != len(names) or not all(nets.values())
            or set(nets.values()).intersection(model.unproven_nets or ())
            or (switch and not is_ground_net(nets["B1"]))):
        return {**result, "basis": "请核对手册脚位、控制脚及参考地的接线和网络证据"}
    result["sheet"] = dict(_TI_SHEET if switch else _MOS_SHEET)
    result["nets"] = nets
    marker, omitted, _ = _marker_text(comp, include_export_flags=False)
    if omitted or _UNFITTED.search(marker.replace("_", " ")):
        return {**result, "basis": "装配标记冲突，请先确认是否装配"}
    result["basis"] = (_switch_mode(mpn in _TI_HIGH, nets, props, result) if switch
                       else _mos_mode(nets, props, result))
    return result


def operating_evidence(model: DesignModel, controls: list[ControlledLink], library: PartLibrary | None) -> dict:
    """Bind reviewed device functions to board-local pads and declared conditions."""
    evidence = {}
    levels = defaultdict(set)
    grounds = defaultdict(set)
    for link in controls:
        if link.state == "open":
            continue
        item = _device_mode(model.components[link.ref], link, model, library)
        if item:
            evidence[link.ref] = item
            for net, volts in item["levels"].items():
                levels[net].add(Decimal(volts))
                grounds[net].add(item["nets"]["B1"])
    for item in evidence.values():
        nets = item.get("nets", {})
        conflict = any(len(levels[net]) > 1 or len(grounds[net]) > 1 for net in nets.values())
        reason = "同网电压声明冲突或参考地不一致，请核对工况"
        # A second device's declared input is evidence on this very output.
        # Compare only direct net ties. Never propagate a level across a fuse,
        # an optional strap, or an assumed conducting channel.
        if "A1" in nets and item["entries"][item["pads"][0]] == "closed" and not conflict:
            output, supply = nets["A1"], nets["A2"]
            if grounds[output] and grounds[output] != {nets["B1"]}:
                conflict = True
            elif levels[output] and next(iter(levels[output])) > Decimal(item["levels"][supply]):
                conflict = True
                reason = "同网声明显示 VOUT 高于 VIN，请核实反向偏置及保护动作状态"
        if "vgs" in item:
            gate, source = levels[nets["1"]], levels[nets["2"]]
            if gate and source and not conflict:
                conflict = (grounds[nets["1"]] != grounds[nets["2"]]
                            or next(iter(gate)) - next(iter(source)) != Decimal(item["vgs"]))
        if conflict:
            item.update(entries=dict.fromkeys(item["pads"], "unknown"), basis=reason)
    return evidence


def _opaque_contacts(item) -> set[str]:
    """Unpaired contacts can raise a local question but never join regions."""
    comp, kind = item["comp"], item["kind"]
    if len(comp.pins) < 3 or item["regulator"]:
        return set()
    if item["controlled"]:
        explicit = bool(_LOAD_SWITCH_TEXT.search(item["text"]))
        sides = [set(), set()]
        for p in comp.pins:
            vin, vout, _ = _controlled_pin_sides(p, explicit_switch=explicit)
            if (vin or vout) and p.net and not is_ground_net(p.net.strip()):
                sides[int(vout)].add(p.net.strip())
        return sides[0] | sides[1] if all(sides) else set()
    if kind not in (KIND_TRANSISTOR, KIND_SWITCH, KIND_RELAY):
        return set()
    names = r"(?:EN|ENABLE|ON|CTRL)\d*"
    if kind == KIND_TRANSISTOR:
        names = r"(?:G|GATE|栅极|B|BASE|基极|EN|ENABLE|ON|CTRL)\d*"
    return {p.net.strip() for p in comp.pins if p.net and not is_ground_net(p.net.strip())
            and not re.fullmatch(names, _pin_name(p))}


def _link_kind(comp: Component, entry: PartEntry | None, kind: str, text: str) -> str:
    """One of the five Link kinds, for a two-terminal non-ground part."""
    prefix = _designator_prefix(comp)
    category = shelf_declaration(entry)
    if _FUSE_HOLDER_TEXT.search(text):
        return "unknown"
    if (
        kind not in (KIND_CONNECTOR, KIND_IC)
        and category not in {"connector", "ic"}
        and kind != KIND_CAPACITOR
        and not str(category).startswith("ic")
        and (kind == KIND_FUSE or category == "fuse" or _FUSE_TEXT.search(text))
    ):
        return "fuse"
    if prefix in _JEWELER_PREFIX or _JEWELER_TEXT.search(text):
        return "jumper"
    if prefix in _BEAD_PREFIX or _BEAD_TEXT.search(text):
        return "bead"
    if kind == KIND_RESISTOR or category in {"res", "resistor"} or prefix == "R":
        ohms = _resistance_ohms(comp.value)
        if ohms is None and _is_verified(entry):
            ohms = _resistance_ohms(str(entry.value or ""))
        if ohms == 0:
            return "zero"
    return "unknown"


def _kind_label(kind: str) -> str:
    return {
        KIND_FUSE: "保险丝",
        KIND_DIODE: "二极管",
        KIND_SWITCH: "开关",
        KIND_RESISTOR: "电阻",
        KIND_INDUCTOR: "电感",
        KIND_CAPACITOR: "电容",
        KIND_CONNECTOR: "连接器",
        KIND_IC: "IC",
    }.get(kind, "两端器件")


def _endpoint(
    comp: Component,
    pin: Pin,
    net: str,
    basis: str,
    certain: bool,
) -> Endpoint:
    return Endpoint(
        pin=f"{comp.designator}.{pin.number}",
        net=net,
        basis=basis,
        certain=certain,
    )


def source_declarations(model: DesignModel) -> set[str]:
    return {c.designator for c in model.components.values()
            if any(key in (c.props or {}) for key in ("Boardwise.Source", "Boardwise.NextSource"))}


def assembly_uncertain(comp: Component) -> bool:
    marker, omitted, _ = _marker_text(comp, include_export_flags=False)
    unclear = any(str(key).strip().lower()=='dnp' and str(value).strip().lower() not in _FALSE_VALUES | {''}
                  for key,value in (comp.props or {}).items())
    return bool(omitted or unclear or _UNFITTED.search(marker.replace("_", " ")))


def _voltage_pin(model, comp, pin):
    """Require both library direction and agreement of pin and rail voltage."""
    raw = model.raw or {}
    if (raw.get('source') != 'kicad-schematic' or str(pin.number) not in
            raw.get('powerInputPins', {}).get(comp.designator, ())):
        return False
    name = _pin_name(pin).lstrip('+')
    return bool(re.fullmatch(r'\d{1,2}V\d{0,2}', name) and
                name == str(pin.net).upper().lstrip('+') and
                any(p.net and is_ground_net(p.net) and p.net not in (model.unproven_nets or ())
                    and pin_role(p.name) == 'GND' for p in comp.pins))


def _usb_sink(item, info, members):
    """Identify a fixed sink from separate CC pull-downs. No current claim."""
    port = item['comp']
    if ('USB' not in item['text'].upper() or assembly_uncertain(port) or item['bad']
            or item['missing_number']):
        return ''
    nets = defaultdict(list)
    for pin in port.pins:
        if _pin_name(pin) in ('CC1','CC2','GND','VBUS'):
            if str(pin.number).strip() not in item['usable']:
                return ''
            nets[_pin_name(pin)].append(pin.net)
    if (len(nets['CC1']) != 1 or len(nets['CC2']) != 1 or len(set(nets['VBUS'])) != 1
            or len(set(nets['GND'])) != 1 or not is_ground_net(nets['GND'][0])
            or len({v[0] for v in nets.values()}) != 4):
        return ''
    resistors = []
    for cc in ('CC1','CC2'):
        net = nets[cc][0]
        if is_ground_net(net):
            return ''
        pulls = []
        for ref, pin in members[net]:
            if ref == port.designator:
                continue
            other = info.get(ref)
            if not other or str(pin.number).strip() not in other['usable']:
                return ''
            part = other['comp']
            identity = (part.mpn or part.value or '').upper()
            if (other['kind'] == KIND_TESTPOINT or re.match(r'^(?:TPD[1246]E|PESD|PRTR5V|USBLC6)',identity)
                    or (identity.startswith(('LM358','LM393')) and _pin_name(pin) in ('+','-'))):
                continue
            if (other['kind'] != KIND_RESISTOR or assembly_uncertain(part) or len(part.pins) != 2
                    or len(other['usable']) != 2 or {p.net for p in part.pins} != {net,nets['GND'][0]}
                    or parse_resistance_ohms(part.value or '') != 5100):
                return ''
            pulls.append(ref)
        if len(pulls) != 1:
            return ''
        resistors.extend(pulls)
    return f'CC1、CC2 分别经 {resistors[0]}、{resistors[1]} 的 5.1 kΩ 接地，按固定受电端识别，供电能力待核实'


def _indicator_loads(info, members, sources, links):
    """A source and a dedicated current-limiting resistor witness the load role only."""
    feeds = defaultdict(list)
    for endpoint in sources:
        ref = endpoint.pin.rpartition('.')[0]
        if endpoint.certain and ref in info and not assembly_uncertain(info[ref]['comp']):
            feeds[endpoint.net].append(endpoint.pin)
    resistors = {l.ref for l in links if l.kind == 'unknown' and l.state == 'unknown'}
    for ref, item in info.items():
        led = item['comp']
        if (item['kind'] != KIND_DIODE or (led.props or {}).get('kicad_lib_id') != 'Device:LED'
                or len(led.pins) != 2 or len(item['usable']) != 2 or assembly_uncertain(led)):
            continue
        pins = {_pin_name(p): p for p in item['usable'].values()}
        if set(pins) != {'A','K'} or not is_ground_net(pins['K'].net):
            continue
        anode = pins['A']
        local = members[anode.net]
        peers = [(r,q) for r,q in local if r != ref]
        if is_ground_net(anode.net) or len(local) != 2 or len(peers) != 1:
            continue
        r, tap = peers[0]
        if r not in resistors or info[r]['kind'] != KIND_RESISTOR:
            continue
        part = info[r]['comp']
        if (assembly_uncertain(part) or (part.props or {}).get('kicad_lib_id') != 'Device:R'
                or len(part.pins) != 2 or len(info[r]['usable']) != 2 or tap not in part.pins):
            continue
        feed = next(p.net for p in part.pins if p is not tap)
        ohms = parse_resistance_field(part.value or '', shorthand=True)
        if (len(feeds[feed]) != 1 or ohms is None or not isfinite(ohms) or float(ohms) <= 0
                or parse_resistance_ohms(part.value) != float(ohms)):
            continue
        yield _endpoint(led, anode, anode.net,
                        f"LED 阴极接 {pins['K'].net}，阳极仅经 {r}（{ohms:g} Ω）接 {feeds[feed][0]} 的 {feed}，电流待核实", True)


def discover_power(
    model: DesignModel,
    *,
    library: PartLibrary | None = None,
) -> PowerRoles:
    """List candidate sources, loads and series power links for one board."""
    if library is None:
        from boardwise.rules.facts import read_default_library

        library = read_default_library()
    if not isinstance(model, DesignModel):
        raise TypeError(f"discover_power reads a DesignModel, not {type(model).__name__}")

    gaps: list[str] = []
    repeated = set(getattr(model, "duplicate_designators", ()) or ())
    repeated.update(getattr(model, "cross_page_designators", {}) or {})
    info: dict[str, dict[str, Any]] = {}

    for designator in sorted(model.components):
        comp = model.components[designator]
        if not comp.designator:
            gaps.append(f"{designator} 缺位号，未确立其电源角色")
            continue
        if comp.designator in repeated:
            gaps.append(f"位号 {comp.designator} 重复，未确立其电源角色")
            continue
        entry = _entry_of(comp, library)
        try:
            classification = classify_part(comp, library=library)
            kind = classification.kind
        except Exception:  # noqa: BLE001 — unclassifiable is not a role claim
            kind = "unknown"
        usable, bad_numbers, missing_number = _collect_pins(model, comp, gaps)
        text = _declared_text(comp, entry)
        regulator_basis = _regulator_basis(comp, entry, kind)
        category = shelf_declaration(entry)
        info[comp.designator] = {
            "comp": comp,
            "entry": entry,
            "kind": kind,
            "text": text,
            "usable": usable,
            "bad": bad_numbers,
            "missing_number": missing_number,
            "category": category,
            "connector": _is_connector(comp, kind, category),
            "regulator": regulator_basis,
            "controlled": not regulator_basis and _is_controlled_path_component(comp),
        }

    endpoint_owners = {
        _pin_ref(item["comp"], pin): designator
        for designator, item in info.items()
        for pin in item["usable"].values()
    }
    sources: list[Endpoint] = []
    loads: list[Endpoint] = []
    source_keys: set[tuple[str, str]] = set()
    load_keys: set[tuple[str, str]] = set()
    source_refs: set[str] = set()
    load_refs: set[str] = set()
    conflicts: dict[str, str] = {}

    for designator in sorted(info):
        item = info[designator]
        comp: Component = item["comp"]
        category = item["category"]
        prefix = _designator_prefix(comp)
        is_connector = item["connector"]
        label = "连接器" if is_connector else "器件"
        for pin in item["usable"].values():
            net = (pin.net or "").strip()
            if not net or not is_ground_net(net):
                continue
            name = _pin_name(pin)
            if _is_supply_input_pin(pin.name) or _positive_supply_name(name):
                conflicts[_pin_ref(comp, pin)] = (
                    f"{label} {comp.designator} 的供电端口 {pin.name or pin.number} "
                    f"实际接地面网络 {net}；脚名与真实网络冲突，保留为标注异常，不作为供电入口"
                )

    def add_source(endpoint: Endpoint) -> None:
        key = (endpoint.pin, endpoint.net)
        if key not in source_keys:
            sources.append(endpoint)
            source_keys.add(key)
            source_refs.add(endpoint_owners[endpoint.pin])

    def add_load(endpoint: Endpoint) -> None:
        key = (endpoint.pin, endpoint.net)
        if key not in load_keys:
            loads.append(endpoint)
            load_keys.add(key)
            load_refs.add(endpoint_owners[endpoint.pin])

    # --- regulators: outputs are sources, supply inputs are loads -------------
    regulated_nets: set[str] = set()
    for designator in sorted(info):
        item = info[designator]
        comp: Component = item["comp"]
        entry: PartEntry | None = item["entry"]
        basis_words = item["regulator"]
        if not basis_words:
            continue
        usable: dict[str, Pin] = item["usable"]
        category = item["category"]
        output_numbers: set[str] = set()
        declared_output = ""
        if category in _REGULATOR_CATEGORIES and _is_verified(entry):
            declared_output = ldo_output_pin(entry) or ""
        if declared_output:
            # Trusted facts name the output pin; they outrank a pin-name guess.
            output_numbers.add(str(declared_output))
            if declared_output not in usable:
                gaps.append(
                    f"{comp.designator} 货架声明的输出脚 {declared_output} 缺失/重复/未证，未确立输出"
                )
        else:
            for number, pin in usable.items():
                if pin_role(pin.name) == "OUT":
                    output_numbers.add(number)
        for number in sorted(output_numbers):
            pin = usable.get(number)
            if pin is None:
                continue
            if _ground_pin(pin):
                gaps.append(f"{_pin_ref(comp, pin)} 输出脚在接地上，未确立")
                continue
            net = (pin.net or "").strip()
            if not net or (model.unproven_nets and net in model.unproven_nets):
                gaps.append(f"{_pin_ref(comp, pin)} 输出网络未证，未确立")
                continue
            regulated_nets.add(net)
            add_source(
                _endpoint(
                    comp,
                    pin,
                    net,
                    f"{comp.designator} 稳压输出脚 {pin.name or pin.number} 接 {net}（{basis_words}）",
                    True,
                )
            )
        for number, pin in usable.items():
            if number in output_numbers:
                continue
            if pin_role(pin.name) != "IN" and not (_pin_name(pin) == 'VI' and output_numbers):
                continue
            if _ground_pin(pin):
                continue
            net = (pin.net or "").strip()
            add_load(
                _endpoint(
                    comp,
                    pin,
                    net,
                    f"{comp.designator} 稳压输入脚 {pin.name or pin.number} 接 {net}（{basis_words}）",
                    True,
                )
            )

    # --- IC supply pins -------------------------------------------------------
    for designator in sorted(info):
        item = info[designator]
        comp = item["comp"]
        kind = item["kind"]
        category = item["category"]
        if kind != KIND_IC and not str(category).startswith("ic"):
            continue
        usable = item["usable"]
        text = item["text"]
        explicit_switch = bool(_LOAD_SWITCH_TEXT.search(text))
        for number, pin in usable.items():
            if item["controlled"]:
                is_vin, _, _ = _controlled_pin_sides(
                    pin, explicit_switch=explicit_switch
                )
                if is_vin:
                    continue
            if not _is_supply_input_pin(pin.name) and not _voltage_pin(model,comp,pin):
                continue
            if _ground_pin(pin):
                continue
            net = (pin.net or "").strip()
            add_load(
                _endpoint(
                    comp,
                    pin,
                    net,
                    f"{comp.designator} IC 供电脚 {pin.name} 接 {net}",
                    True,
                )
            )

    # --- links: candidate series devices and protection context --------------
    links: list[Link] = []
    protection_nets: set[str] = set()
    for designator in sorted(info):
        item = info[designator]
        comp: Component = item["comp"]
        entry: PartEntry | None = item["entry"]
        kind = item["kind"]
        text = item["text"]
        category = item["category"]
        prefix = _designator_prefix(comp)
        if len(comp.pins) != 2:
            if kind in (KIND_FUSE,) or prefix in _JEWELER_PREFIX | _BEAD_PREFIX:
                if kind != KIND_CONNECTOR:
                    gaps.append(f"{comp.designator} 不是完整两脚器件，未列为链路")
            continue
        usable: dict[str, Pin] = item["usable"]
        if len(usable) != 2:
            # Recognised series-protection families still deserve a gap; an
            # ordinary capacitor/connector with an unusable pin does not.
            if (
                kind == KIND_FUSE
                or prefix in _JEWELER_PREFIX | _BEAD_PREFIX
                or _FUSE_TEXT.search(text)
            ):
                gaps.append(f"{comp.designator} 两端网络缺失/重复/未证，未列为链路")
            continue
        pin_a, pin_b = list(usable.values())
        net_a = (pin_a.net or "").strip()
        net_b = (pin_b.net or "").strip()
        if not net_a or not net_b:
            continue
        link_kind = _link_kind(comp, entry, kind, text)
        if _FUSE_HOLDER_TEXT.search(text):
            # a fuse holder/socket is not a fuse and never a series device
            continue
        one_end_ground = is_ground_net(net_a) != is_ground_net(net_b)
        if one_end_ground and link_kind == "fuse" and prefix in {"F", "FU"}:
            ground_net = net_a if is_ground_net(net_a) else net_b
            live_net = net_b if is_ground_net(net_a) else net_a
            basis = (
                f"{comp.designator} 保险丝，两端 {pin_a.number}({net_a})—{pin_b.number}({net_b})；"
                f"一端接地面网络 {ground_net}、另一端接 {live_net}，属接地异常；"
                "状态未知，不假定导通"
            )
            links.append(Link(ref=comp.designator, kind="fuse", state="unknown", basis=basis))
            continue
        if link_kind == "unknown":
            if kind in (KIND_CAPACITOR, KIND_CONNECTOR, KIND_IC, KIND_TESTPOINT):
                continue
            if category in {"capacitor", "connector"} or prefix in _IC_PREFIX | {"C"}:
                continue
            # A plain two-terminal part with no recognisable family is still a
            # possible series device, but its conduction is unmodelled.
        if is_ground_net(net_a) and is_ground_net(net_b):
            continue
        if net_a == net_b:
            # Two pins of one recognised series-protection part on the same
            # net: a parallel/bypass candidate the caller must keep, not drop.
            if link_kind not in {"fuse", "zero", "jumper", "bead"}:
                continue
        elif is_ground_net(net_a) or is_ground_net(net_b):
            # ground-branch (shunt/TVS/cap) is not a series link
            if kind == KIND_DIODE or _DIODE_TEXT.search(text):
                other = net_b if is_ground_net(net_a) else net_a
                if other and not is_ground_net(other):
                    protection_nets.add(other)
            continue
        state, reason = _assemble_state(comp, link_kind)
        label = (
            _kind_label(kind)
            if link_kind == "unknown"
            else {"fuse": "保险丝", "zero": "0Ω电阻", "jumper": "跳线/焊桥", "bead": "磁珠"}.get(
                link_kind, link_kind
            )
        )
        basis = (
            f"{comp.designator} {label}，两端 {pin_a.number}({net_a})—{pin_b.number}({net_b})；{reason}"
        )
        links.append(Link(ref=comp.designator, kind=link_kind, state=state, basis=basis))
        if link_kind in {"fuse", "zero", "jumper", "bead"}:
            protection_nets.update((net_a, net_b))
        if kind == KIND_DIODE or _DIODE_TEXT.search(text):
            protection_nets.update((net_a, net_b))

    # --- explicit value labels: "Load A" on a two-pin grounded part -----------
    labelled_loads: set[str] = set()
    for designator in sorted(info):
        item = info[designator]
        comp: Component = item["comp"]
        usable = item["usable"]
        if item["regulator"] or item["controlled"] or len(comp.pins) != 2 or len(usable) != 2:
            continue
        if not _LOAD_VALUE.search(comp.value or ""):
            continue
        ground_pins = [pin for pin in usable.values() if _ground_pin(pin)]
        non_ground = [pin for pin in usable.values() if not _ground_pin(pin)]
        if len(ground_pins) != 1 or len(non_ground) != 1:
            continue
        pin = non_ground[0]
        net = (pin.net or "").strip()
        add_load(
            _endpoint(
                comp,
                pin,
                net,
                f"器件值标注“{comp.value}”，非地脚 {pin.name or pin.number} 接 {net}",
                True,
            )
        )
        labelled_loads.add(comp.designator)

    # --- connector sources ----------------------------------------------------
    declared = source_declarations(model)
    members = defaultdict(list)
    for ref, part in model.components.items():
        for terminal in part.pins:
            if terminal.net:
                members[terminal.net].append((ref, terminal))
    for designator in sorted(info):
        item = info[designator]
        comp: Component = item["comp"]
        kind = item["kind"]
        category = item["category"]
        usable = item["usable"]
        text = item["text"]
        prefix = _designator_prefix(comp)
        if not item["connector"]:
            continue
        is_battery, battery_strong = _is_battery(comp, text)
        if is_battery:
            # batteries are handled in the battery block, not as connectors
            continue
        if not usable:
            if len(comp.pins) > 0:
                gaps.append(f"{comp.designator} 连接器引脚证据不足，未确立电源角色")
            else:
                gaps.append(f"{comp.designator} 连接器缺引脚，未确立电源角色")
            continue
        ground_pins = [pin for pin in usable.values() if _ground_pin(pin)]
        non_ground = [pin for pin in usable.values() if not _ground_pin(pin)]
        power_connector = _is_power_connector_text(text)
        sink = _usb_sink(item,info,members)
        bus_nets = {name:[p.net for p in non_ground if _pin_name(p)==name]
                    for name in ('SCL','SDA','3V3')}
        qwiic = ('QWIIC' in text.upper() and not assembly_uncertain(comp)
                 and any(is_ground_net(p.net) for p in ground_pins)
                 and all(len(n)==1 for n in bus_nets.values())
                 and len({n[0] for n in bus_nets.values()})==3)
        for pin in non_ground:
            net = (pin.net or "").strip()
            name = _pin_name(pin)
            out_named = pin_role(pin.name) == "OUT" or name in {"OUT", "OUTPUT", "VOUT", "VO"}
            if out_named:
                continue
            if net in regulated_nets:
                # an output interface on a rail already driven by a regulator
                continue
            if name == 'VBUS' and sink:
                add_source(_endpoint(comp,pin,net,f'USB {designator} 的 VBUS 接 {net}，{sink}',True))
                continue
            if qwiic and name=='3V3' and _positive_supply_name(net):
                specified = (comp.props or {}).get('Boardwise.Source') in ('on','off','disconnected')
                reason = '按供电声明推演' if specified else '串接端口方向待核实'
                add_source(_endpoint(comp,pin,net,f'Qwiic {designator} 的 3V3 接 {net}，{reason}',specified))
                continue
            if (declared and name == "VBUS" and (prefix == "USB" or "USB" in text.upper())
                    and any(is_ground_net(p.net) for p in ground_pins)):
                # VBUS can be bidirectional. A USB label alone cannot establish a driver.
                specified = any((comp.props or {}).get(key) in ("on", "off", "disconnected")
                                for key in ("Boardwise.Source", "Boardwise.NextSource"))
                reason = "按入口声明推演" if specified else "入口方向待确认"
                add_source(_endpoint(comp, pin, net, f"USB 连接器 {designator} 的 VBUS 接 {net}，{reason}", specified))
                continue
            explicit_pin = _explicit_power_input_name(pin.name)
            positive_net = _positive_supply_name(net)
            supply_value = bool(_SUPPLY_VALUE.search(comp.value or ""))
            if (
                supply_value
                and len(comp.pins) == 2
                and len(ground_pins) == 1
                and len(non_ground) == 1
            ):
                add_source(
                    _endpoint(
                        comp,
                        pin,
                        net,
                        f"连接器 {comp.designator} 值为“{comp.value}”（供电），另脚接地，{pin.name or pin.number} 接 {net}",
                        True,
                    )
                )
                continue
            if explicit_pin:
                add_source(
                    _endpoint(
                        comp,
                        pin,
                        net,
                        f"输入连接器 {comp.designator} 电源脚 {pin.name} 接 {net}",
                        True,
                    )
                )
                continue
            if power_connector and positive_net and ground_pins and len(non_ground) == 1:
                add_source(
                    _endpoint(
                        comp,
                        pin,
                        net,
                        f"电源连接器 {comp.designator} 的 {pin.name or pin.number} 接正向供电网 {net}",
                        True,
                    )
                )
                continue
            if len(comp.pins) == 2 and len(ground_pins) == 1 and len(non_ground) == 1:
                if positive_net:
                    add_source(
                        _endpoint(
                            comp,
                            pin,
                            net,
                            f"两脚连接器 {comp.designator} 一脚接地、另脚接正向供电网 {net}，方向按待确认候选",
                            False,
                        )
                    )
                elif net in protection_nets:
                    add_source(
                        _endpoint(
                            comp,
                            pin,
                            net,
                            f"两脚连接器 {comp.designator} 一脚接地、另脚 {net} 邻接保护器件，方向待确认",
                            False,
                        )
                    )

    # --- battery sources ------------------------------------------------------
    for designator in sorted(info):
        item = info[designator]
        comp: Component = item["comp"]
        kind = item["kind"]
        usable = item["usable"]
        text = item["text"]
        is_battery, battery_strong = _is_battery(comp, text)
        if not is_battery:
            continue
        if not usable:
            gaps.append(f"{comp.designator} 电池引脚证据不足，未确立电源角色")
            continue
        ground_pins = [pin for pin in usable.values() if _ground_pin(pin)]
        non_ground = [pin for pin in usable.values() if not _ground_pin(pin)]
        for pin in non_ground:
            net = (pin.net or "").strip()
            name = _pin_name(pin)
            if name in _BATTERY_NEGATIVE or pin_role(pin.name) == "GND":
                continue
            explicit_positive = name in _BATTERY_POSITIVE or (
                pin_role(pin.name) == "IN" and is_supply_name(pin.name)
            )
            if explicit_positive:
                add_source(
                    _endpoint(
                        comp,
                        pin,
                        net,
                        f"电池 {comp.designator} 正极脚 {pin.name or pin.number} 接 {net}",
                        True,
                    )
                )
            elif battery_strong and ground_pins and _positive_supply_name(net):
                add_source(
                    _endpoint(
                        comp,
                        pin,
                        net,
                        f"电池 {comp.designator} 经 {pin.name or pin.number} 接正向供电网 {net}（另一脚接地）",
                        True,
                    )
                )
            elif len(non_ground) == 1 and ground_pins:
                add_source(
                    _endpoint(
                        comp,
                        pin,
                        net,
                        f"电池 {comp.designator} 仅 {pin.name or pin.number} 脚接 {net}、另一脚接地，正极方向待确认",
                        False,
                    )
                )

    # --- explicit value label "Supply" on a two-pin grounded part ------------
    for designator in sorted(info):
        item = info[designator]
        comp: Component = item["comp"]
        usable = item["usable"]
        if len(comp.pins) != 2 or len(usable) != 2:
            continue
        if not _SUPPLY_VALUE.search(comp.value or ""):
            continue
        if comp.designator in labelled_loads:
            continue
        ground_pins = [pin for pin in usable.values() if _ground_pin(pin)]
        non_ground = [pin for pin in usable.values() if not _ground_pin(pin)]
        if len(ground_pins) != 1 or len(non_ground) != 1:
            continue
        pin = non_ground[0]
        net = (pin.net or "").strip()
        pin_name = _pin_name(pin)
        if pin_role(pin.name) == "OUT" or pin_name in {"OUT", "OUTPUT", "VOUT", "VO"}:
            continue
        if net in regulated_nets:
            # an output interface on a rail a regulator already drives is not
            # a supply inlet, even when its value says "Supply"/"Power"
            continue
        add_source(
            _endpoint(
                comp,
                pin,
                net,
                f"器件 {comp.designator} 值标注“{comp.value}”（供电），一脚接地、另脚 {pin.name or pin.number} 接 {net}",
                True,
            )
        )

    # --- two-pin grounded connector/IC: connector may be a tentative inlet;
    #     a U/IC with one signal pin and one ground is only ever a load --------
    for designator in sorted(info):
        item = info[designator]
        if item["controlled"]:
            continue
        comp: Component = item["comp"]
        usable = item["usable"]
        if len(comp.pins) != 2 or len(usable) != 2:
            continue
        kind = item["kind"]
        category = item["category"]
        prefix = _designator_prefix(comp)
        looks_ic = (
            kind == KIND_IC
            or str(category).startswith("ic")
            or prefix in _IC_PREFIX
        )
        if kind != KIND_CONNECTOR and not looks_ic:
            continue
        ground_pins = [pin for pin in usable.values() if _ground_pin(pin)]
        non_ground = [pin for pin in usable.values() if not _ground_pin(pin)]
        if len(ground_pins) != 1 or len(non_ground) != 1:
            continue
        pin = non_ground[0]
        net = (pin.net or "").strip()
        pin_name = _pin_name(pin)
        if pin_role(pin.name) == "OUT" or pin_name in {"OUT", "OUTPUT", "VOUT", "VO"}:
            # an explicit OUT/VOUT pin is an output, never an uncertain inlet
            continue
        if kind == KIND_CONNECTOR:
            if comp.designator in source_refs:
                continue
            if net in protection_nets:
                add_source(
                    _endpoint(
                        comp,
                        pin,
                        net,
                        f"两脚连接器 {comp.designator} 一脚接地、另脚 {net} 邻接保护器件，供电入口待确认",
                        False,
                    )
                )
        elif looks_ic and comp.designator not in labelled_loads:
            if comp.designator in load_refs:
                continue
            if not item["regulator"] and _is_supply_input_pin(pin.name):
                add_load(_endpoint(comp, pin, net,
                                   f"{comp.designator} 的 {pin.name} 脚接 {net}，另一脚接地", True))
                continue
            add_load(
                _endpoint(
                    comp,
                    pin,
                    net,
                    f"两脚 IC 类器件 {comp.designator} 一脚接地、另脚 {pin.name or pin.number} 接 {net}，仅按负载候选",
                    False,
                )
            )

    for endpoint in _indicator_loads(info, members, sources, links):
        add_load(endpoint)
    sources.sort(key=lambda e: (e.pin, e.net, e.certain))
    loads.sort(key=lambda e: (e.pin, e.net, e.certain))
    links.sort(key=lambda link: link.ref)
    controls = []
    opaque_contacts = {}
    endpoints = {e.pin.rpartition(".")[0] for e in sources + loads}
    for ref in sorted(info):
        link = _controlled_link(info[ref], gaps)
        if link is not None:
            if ref not in endpoints:
                controls.append(link)
                continue
            gaps.append(f"{ref} 同时有独立供电脚，未将该器件简化为两端通路")
        contacts = _opaque_contacts(info[ref])
        if len(contacts) >= 2:
            opaque_contacts[ref] = contacts
    return PowerRoles(
        sources=sources,
        loads=loads,
        links=links,
        gaps=sorted(set(gaps)),
        conflicts=dict(sorted(conflicts.items())),
        controls=controls,
        opaque_contacts=opaque_contacts,
    )
