"""Unsigned 068Q1c controls. The MCU and its constraints are fictional."""
from __future__ import annotations

from pathlib import Path

from boardwise.core.parts import PartEntry, PartLibrary, library_to_json
from tools.review_quality_068_cases import _part, write_json


DOMAIN = 'pwr-supply-on-known-domain'
RANGE = 'pwr-domain-vs-range'
REQUIRED = 'conn-nc-and-must-connect'
RULES = (DOMAIN, RANGE, REQUIRED)
MPN = 'BW-DEV-MCU'

# The oracle is authored independently of the engine's findings. A known
# voltage is not necessarily one that the part can tolerate.
_CONTROLS = {
    'mcu_ok':           ('3V3', 'GND', MPN, ('exception', 'exception', 'exception')),
    'mcu_overvoltage':  ('+5V', 'GND', MPN, ('exception', 'defect',    'exception')),
    'mcu_unknown_rail': ('AUX', 'GND', MPN, ('query',     'query',     'exception')),
    'mcu_miswired':     ('3V3', '3V3', MPN, ('exception', 'exception', 'defect')),
    'mcu_open':         ('3V3', '',    MPN, ('exception', 'exception', 'defect')),
    'mcu_no_mpn':       ('3V3', 'GND', '',  ('query',     'query',     'query')),
}
CASE_NAMES = tuple(_CONTROLS)

_SPEC = '''# BW-DEV-MCU · 068Q1c 合成测试条件

本文件只定义离线回归输入。器件、型号、编号、库标识和数值均为虚构，不能用于选型、采购或生产。

## 1 供电

U1 的 1 脚是 VDD，工作电压为 3.0 至 3.6 V，绝对极限范围为 −0.3 至 4.0 V。

## 2 必接脚

U1 的 2 脚必须接到 GND。另有 3 脚接地，连接器 J1 提供各网络的固定端点。
'''


def _library() -> PartLibrary:
    source = 'Synthetic 068Q1c, file:synthetic-spec.md'
    part = PartEntry(
        key='ic.mcu.068q1c', value=MPN, mpn=MPN, category='ic.mcu', lcsc='C990680001',
        deviceUuid='synthetic-device', libraryUuid='synthetic-library',
        facts={
            'supply_pins': [{'pins': ['1'], 'name': 'VDD', 'v_operating': [3.0, 3.6],
                             'v_abs_max': [-0.3, 4.0], 'provenance': source + ', sec.1'}],
            'must_connect': [{'pin': '2', 'to': 'GND', 'provenance': source + ', sec.2'}],
        },
    )
    return PartLibrary(parts=[part], notes=['Synthetic control only. All identifiers and limits are fictional.'])


def netlist(name: str) -> dict:
    if name not in _CONTROLS:
        raise ValueError(f'Unknown MCU control {name}')
    rail, strap, mpn, _ = _CONTROLS[name]
    return {'version': '1.0', 'components': {
        'U1': _part('U1', 'MCU', [rail, strap, 'GND'], mpn),
        'J1': _part('J1', 'Supply', ['3V3', 'GND', '+5V', 'AUX']),
    }}


def _notes(rail, strap, mpn):
    if not mpn:
        return ['U1 缺型号，无法确认供电脚。', 'U1 缺型号，无法确认电压范围。',
                'U1 缺型号，无法确认必接要求。']
    if rail == 'AUX':
        domain, bounds = 'AUX 无电压来源。', 'AUX 电压未知，无法判断范围。'
    else:
        domain = f'从网名 {rail} 可读出电压。'
        bounds = '5.0 V 超过 4.0 V 上限。' if rail == '+5V' else '3.3 V 在工作范围内。'
    return ['U1.1 ' + domain, 'U1.1 ' + bounds, f'U1.2 要求接 GND，实际为 {strap or "悬空"}。']


def write_cases(directory: Path) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / 'synthetic-spec.md').write_bytes(_SPEC.encode('utf8'))
    write_json(directory / 'synthetic-parts.json', library_to_json(_library()))
    paths = []
    for name, (rail, strap, mpn, kinds) in _CONTROLS.items():
        source = directory / f'{name}.enet'
        write_json(source, netlist(name))
        items = []
        for rule, kind, note in zip(RULES, kinds, _notes(rail, strap, mpn), strict=True):
            item = dict(ref='U1', rule_hint=rule, kind=kind, note=note)
            if kind == 'defect':
                item['severity'] = 'ERROR'
            items.append(item)
        path = directory / f'{name}.json'
        write_json(path, dict(schema='boardwise-review-annotations/1', board=name,
                              source=source.as_posix(), split_default='dev', items=items))
        paths.append(path)
    return paths
