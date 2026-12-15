"""Scope is per occurrence, before selecting the first placement."""
import json

import pytest

from boardwise.core.candidate import candidate_from_netlist
from boardwise.parsers.enet import enet_dict_to_model
from boardwise.parsers.schematic import build_project_model
from test_702_convert_to_pcb import _device
from test_large_project_duplicate_designators import _archive, _page, _placement, _resistor_symbol

OUT = {"AddIntoBom": "false", "AddIntoPcb": "false"}


def drawing(tmp_path, flags, *, reverse=False, other_page=False, extra=False, library=None):
    lines = _resistor_symbol() + (library or [])
    ghost = _placement('ghost', 'R2', {'Device': 'd', 'Value': '1k', **flags}, 0.0)
    real = _placement('real', 'R2', {'Device': 'dev', 'Value': '2k', 'Boardwise.LoadCurrent': '1A'}, 40.0)
    if extra:
        real += _placement('second', 'R2', {'Device': 'dev2'}, 80.0)
    if other_page:
        lines += _page('p1', None, ghost) + _page('p2', None, real)
    else:
        lines += _page('p1', None, real + ghost if reverse else ghost + real)
    return _archive(tmp_path, lines)


@pytest.mark.parametrize('reverse,other_page', [(False, False), (True, False), (False, True)])
def test_filter_before_root(tmp_path, reverse, other_page):
    path = drawing(tmp_path, OUT, reverse=reverse, other_page=other_page)
    raw = build_project_model(path).boards[0]
    assert raw.repeated_designators() == ['R2']
    assert raw.components['R2'].value == ('2k' if reverse else '1k')
    board = build_project_model(path, product_only=True).boards[0]
    assert board.repeated_designators() == []
    assert not board.unproven_nets
    assert board.components['R2'].value == '2k'
    assert board.components['R2'].props['Boardwise.LoadCurrent'] == '1A'
    assert len(board.components['R2'].pins) == 2
    assert board.raw['productExclusions'][0]['id'] == 'c-ghost-0.0'


def test_identical_symbol_occurrences_have_distinct_evidence(tmp_path):
    lines = _resistor_symbol() + _page('p1',None,
        _placement('r.1','R2',OUT,0.0) + _placement('r.1','R2',OUT,40.0))
    board = build_project_model(_archive(tmp_path,lines), product_only=True).boards[0]
    assert [r['id'] for r in board.raw['productExclusions']] == ['c-r.1-0.0','c-r.1-40.0']


@pytest.mark.parametrize('flags', [dict(AddIntoBom=False), dict(AddIntoPcb=False), {},
    {**OUT, 'Add into BOM': 'Yes'}, {**OUT, 'AddIntoPcb': 'null'}, {'DNP': 'yes'},
    {**OUT, 'AddIntoPcb': 0}])
def test_uncertain_or_partial_keeps_duplicate(tmp_path, flags):
    board = build_project_model(drawing(tmp_path, flags), product_only=True).boards[0]
    assert board.duplicate_designators == ['R2']
    assert 'productExclusions' not in board.raw


def test_mixed_real_and_excluded(tmp_path):
    board = build_project_model(drawing(tmp_path, OUT, extra=True), product_only=True).boards[0]
    assert board.duplicate_designators == ['R2']
    assert board.components['R2'].value == '2k'


@pytest.mark.parametrize('instance,conflict,excluded', [({},False,True), ({'AddIntoBom':'yes'},False,False),
    ({'Convert to PCB':''},False,False), ({},True,False)])
def test_library(tmp_path, instance, conflict, excluded):
    lib = _device('d','D',{'Convert to PCB':' NO ', 'Add into BOM':False})
    if conflict:
        lib += _device('d','D',{'Convert to PCB':'yes','Add into BOM':False})
    path = drawing(tmp_path, instance, library=lib)
    board = build_project_model(path, product_only=True).boards[0]
    assert bool(board.duplicate_designators) is not excluded
    if excluded:
        assert board.raw['productExclusions'][0]['bom'] == 'device'


def entries(flags):
    return {'components': {str(i): {'props': {'Designator':'R2','Value':str(i),**f},
        'pinInfoMap': {'1': {'number':'1','net':f'N{i}'}}} for i,f in enumerate(flags)}}


@pytest.mark.parametrize('reader', [enet_dict_to_model, lambda data, **kwargs: candidate_from_netlist(json.dumps(data), **kwargs)])
def test_netlists(reader):
    assert reader(entries([{}, OUT])).components['R2'].value == '1'
    for flags, expected in (([OUT, {}], '1'), ([{}, OUT], '0')):
        model = reader(entries(flags), product_only=True)
        assert model.components['R2'].value == expected
        assert set(model.nets) == {'N' + expected}
        assert model.repeated_designators() == []
    model = reader(entries([OUT, {}, {}]), product_only=True)
    assert model.duplicate_designators == ['R2'] and 'N2' in model.unproven_nets
    assert set(model.nets) == {'N1'}
    empty = reader(entries([OUT, OUT]), product_only=True)
    assert not empty.components and not empty.nets and len(empty.raw['productExclusions']) == 2


def test_partial_cannot_combine_across_placements():
    data = entries([{'AddIntoBom':False}, {'Convert to PCB':'no'}])
    assert enet_dict_to_model(data, product_only=True).duplicate_designators == ['R2']


def test_both_flags_required(tmp_path):
    board = build_project_model(drawing(tmp_path, {'AddIntoBom':'no'}), product_only=True).boards[0]
    assert board.duplicate_designators == ['R2']


@pytest.mark.parametrize('kind', ['drawing', 'real', 'empty', 'plain'])
def test_product_cli(tmp_path, kind):
    from boardwise import cli
    if kind == 'drawing':
        path = drawing(tmp_path, OUT)
    else:
        path = tmp_path / 'scope.enet'
        path.write_text(json.dumps(entries({'real':[OUT, {}, {}], 'empty':[OUT, OUT], 'plain':[{}]}[kind])))
    js, md, out = tmp_path/'review.json', tmp_path/'review.md', tmp_path/'check'
    code = cli.main(['review', str(path), '--json', str(js), '--md', str(md)])
    assert code == {'drawing':0, 'real':1,'empty':3,'plain':0}[kind]
    code = cli.main(['checkup','--file',str(path),'--out',str(out)])
    assert code == 3 if kind == 'empty' else code in (0, 1, 3)
    a, b = [json.loads(f.read_text(encoding='utf8')) for f in (js, out/'report.json')]
    assert a.get('product_exclusions') == b.get('product_exclusions')
    if kind == 'plain':
        assert 'product_exclusions' not in a and 'product_exclusions' not in b
    else:
        assert len(a['product_exclusions']) == (2 if kind == 'empty' else 1)
        for f in (md, out/'report.md'):
            assert '同时声明不进 BOM 和 PCB' in f.read_text(encoding='utf8')
    for report in (a, b):
        assert ('conn-duplicate-designators' in json.dumps(report['findings'])) == (kind == 'real')
