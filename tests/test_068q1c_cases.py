"""Frozen 068Q1c development inputs independent of the evaluator."""
import json
from pathlib import Path

import pytest

from boardwise.core.annotations import load_annotations
from boardwise.core.parts import load_parts
from tools import review_quality_068_mcu_cases as cases


def test_controls_only_change_one_u1_field(tmp_path):
    paths = cases.write_cases(tmp_path)
    assert [p.stem for p in paths] == [
        'mcu_ok', 'mcu_overvoltage', 'mcu_unknown_rail', 'mcu_miswired', 'mcu_open', 'mcu_no_mpn']
    reference = json.loads(paths[0].with_suffix('.enet').read_bytes())
    u1 = reference['components']['U1']
    assert u1['props']['Manufacturer Part'] == 'BW-DEV-MCU'
    assert u1['pinInfoMap'] == {'1': {'net': '3V3'}, '2': {'net': 'GND'}, '3': {'net': 'GND'}}
    for p, (pin, expected) in zip(paths[1:], [('1', '+5V'), ('1', 'AUX'), ('2', '3V3'),
                                             ('2', ''), (None, None)], strict=True):
        actual = json.loads(p.with_suffix('.enet').read_bytes())
        part = actual['components']['U1']
        if pin:
            assert part['pinInfoMap'][pin]['net'] == expected
            part['pinInfoMap'][pin]['net'] = u1['pinInfoMap'][pin]['net']
        else:
            assert 'Manufacturer Part' not in part['props']
            part['props']['Manufacturer Part'] = 'BW-DEV-MCU'
        assert actual == reference
    with pytest.raises(ValueError):
        cases.netlist('mcu_typo')


def test_synthetic_shelf_is_local_and_explicit(tmp_path):
    cases.write_cases(tmp_path)
    lib = load_parts(tmp_path / 'synthetic-parts.json')
    part, = lib.parts
    assert 'synthetic' in ' '.join(lib.notes).lower()
    assert (part.category, part.mpn) == ('ic.mcu', 'BW-DEV-MCU')
    supply, = part.facts['supply_pins']
    assert (supply['pins'], supply['name']) == (['1'], 'VDD')
    assert supply['v_operating'] == [3.0, 3.6] and supply['v_abs_max'] == [-0.3, 4.0]
    required, = part.facts['must_connect']
    assert (required['pin'], required['to']) == ('2', 'GND')
    assert 'synthetic' in required['provenance'].lower()


def test_oracle_is_unsigned_dev_and_covers_each_rule_once(tmp_path):
    paths = cases.write_cases(tmp_path / 'a')
    repeat = cases.write_cases(tmp_path / 'b')
    expected = ['eee', 'ede', 'qqe', 'eed', 'eed', 'qqq']
    for path, other, kinds in zip(paths, repeat, expected, strict=True):
        annotation = load_annotations(path)
        assert annotation.board == path.stem and not annotation.is_reviewed
        assert Path(annotation.source) == path.with_suffix('.enet')
        assert annotation.items_for_split('holdout') == []
        items = annotation.items_for_split('dev')
        assert [i.rule_hint for i in items] == ['pwr-supply-on-known-domain',
                                               'pwr-domain-vs-range', 'conn-nc-and-must-connect']
        assert ''.join(i.kind[0] for i in items) == kinds
        assert all(i.ref == 'U1' and i.note and i.severity == ('ERROR' if i.kind == 'defect' else '')
                   for i in items)
        assert load_annotations(other).items == items
        assert path.with_suffix('.enet').read_bytes() == other.with_suffix('.enet').read_bytes()
    assert (tmp_path / 'a/synthetic-parts.json').read_bytes() == (tmp_path / 'b/synthetic-parts.json').read_bytes()
