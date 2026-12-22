"""Small, unsigned dev controls for 068Q1a. No user files or holdout discovery."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Case:
    name: str
    family: str
    rule: str
    ref: str
    kind: str
    reason: str


_OSC = ('oscillator', 'xtal-load-caps', 'X1')
_LED = ('indicator', 'param-value-mpn-match', 'R1')
CASES = (
    Case('osc_grounded', *_OSC, 'exception', 'Both loads grounded; two grounded case pins.'),
    Case('osc_open', *_OSC, 'defect', 'OSC_OUT has no grounded capacitor; C2.2 is open.'),
    Case('led_matched', *_LED, 'exception', 'FRC0805J471 denotes 470 ohm and matches R1.'),
    Case('led_mismatch', *_LED, 'defect', 'R1 says 1k while FRC0805J471 denotes 470 ohm.'),
    Case('led_no_mpn', *_LED, 'query', 'No R1 part number. A match cannot be verified.'),
)


def _part(ref: str, value: str, nets: list[str], mpn: str = '') -> dict:
    props = {'Designator': ref, 'Value': value}
    if mpn:
        props['Manufacturer Part'] = mpn
    return {'props': props, 'pinInfoMap': {str(i): {'net': n} for i, n in enumerate(nets, 1)}}


def netlist(case: Case) -> dict:
    if case.family == 'oscillator':
        parts = [
            _part('X1', '12MHz', ['OSC_IN', 'GND', 'OSC_OUT', 'GND']),
            _part('C1', '18pF', ['OSC_IN', 'GND']),
            _part('C2', '18pF', ['OSC_OUT', '' if case.name == 'osc_open' else 'GND']),
            _part('U1', 'MCU', ['OSC_IN', 'OSC_OUT', '3V3', 'GND']),
        ]
    else:
        parts = [
            _part('R1', '1k' if case.name == 'led_mismatch' else '470',
                  ['3V3', 'LED_A'], '' if case.name == 'led_no_mpn' else 'FRC0805J471'),
            _part('LED1', 'Red', ['LED_A', 'GND']),
            _part('J1', 'Supply', ['3V3', 'GND']),
        ]
    return {'version': '1.0', 'components': {p['props']['Designator']: p for p in parts}}


def write_json(path: Path, data: object) -> None:
    path.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode())


def write_cases(directory: Path) -> list[Path]:
    """One target per input, so aggregate per-rule metrics can be cross-checked."""
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for c in CASES:
        source = directory / (c.name + '.enet')
        write_json(source, netlist(c))
        item = {'ref': c.ref, 'rule_hint': c.rule, 'kind': c.kind, 'note': c.reason}
        if c.kind == 'defect':
            item['severity'] = 'WARN'
        annotation = directory / (c.name + '.json')
        write_json(annotation, {
            'schema': 'boardwise-review-annotations/1', 'board': c.name,
            'source': source.as_posix(), 'split_default': 'dev', 'items': [item],
        })
        paths.append(annotation)
    return paths
