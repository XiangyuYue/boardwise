"""A polyline count cannot vouch for a page's source groups or frame."""
import json
import zipfile

import pytest

from boardwise.parsers import schematic as s


def row(kind, uid, **body):
    return json.dumps({'type': kind, 'id': uid}, separators=(',', ':')) + '||' + json.dumps(body) + '|'


def page(name):
    return row('DOCHEAD', name, docType='SCH_PAGE', uuid=name)


def sheet(prefix, parent, **fields):
    return [row('ATTR', prefix+str(i), key=k, value=v, parentId=parent)
            for i, (k, v) in enumerate(fields.items())]


def save(root, rows):
    text = '\n'.join(rows) + '\n'
    path = root / 'sheet.epro2'
    with zipfile.ZipFile(path, 'x') as z:
        z.writestr('sheet.epru', text)
    return text, path


def test_one_split_cannot_cancel_one_missing_group_or_copy_its_page(tmp_path):
    rows = [page('a'), row('WIRE', 'g', zIndex=1)]
    for i, (x, y) in enumerate([(10, 0), (0, 10), (-10, 0)]):
        rows.append(row('LINE', str(i), lineGroup='g', startX=0, startY=0, endX=x, endY=y))
    rows += [row('WIRE', 'empty', zIndex=2), page('b'), row('WIRE', 'g', zIndex=3),
             row('LINE', 'z', lineGroup='g', startX=5, startY=8, endX=5, endY=8),
             row('ATTR', 'n', parentId='g', key='NET', value='ZERO', x=7, y=9),
             row('ATTR', 'orphan', parentId='graphic', key='NET', value='FLOAT', x=8, y=9),
             row('LINE', 'stroke', lineGroup='graphic', startX=5, startY=0, endX=20, endY=0)]
    _, path = save(tmp_path, rows)
    layout = s.collect_page_layout(path)
    assert len(layout.wires) == 2 and all(w.page == 'a' for w in layout.wires)
    assert layout.wire_groups() == 3
    trace = {(g.page, g.group): g for g in layout.wire_evidence}
    assert set(trace) == {('a', 'g'), ('a', 'empty'), ('b', 'g'), ('b', 'graphic')}
    assert trace['a', 'g'].runs == 2 and len(trace['a', 'g'].segments) == 3
    assert trace['a', 'empty'].state == 'empty'
    zero = trace['b', 'g']
    assert zero.state == 'zero-only' and zero.zero_points == ((5, -8),)
    assert zero.labels == (('ZERO', (7, -9)),)
    assert trace['b', 'graphic'].state == 'orphan-label'
    assert any('empty' in n and 'a' in n for n in layout.notes)
    assert any('graphic' in n for n in layout.notes)
    board, = s.build_project_model(path).boards
    assert board.wire_nets['b', 'g'] == ('ZERO',)
    assert ('b', 'graphic') not in board.wire_nets


def test_mixed_zero_and_lost_edge_or_conflicting_names_are_not_hidden(tmp_path, monkeypatch):
    rows = [page('a'), row('WIRE', 'w', zIndex=1)]
    for i, (start, end) in enumerate([(0, 0), (0, 10), (10, 20)]):
        rows.append(row('LINE', f'l{i}', lineGroup='w', startX=start, startY=1, endX=end, endY=1))
    rows += [row('ATTR', 'n1', parentId='w', key='NET', value='A'),
             row('ATTR', 'n2', parentId='w', key='NET', value='B')]
    _, path = save(tmp_path, rows)
    layout = s.collect_page_layout(path)
    trace, = layout.wire_evidence
    assert trace.state == 'single' and trace.zero_points == ((0, -1),)
    assert trace.labels == (('A', None), ('B', None)) and layout.wires[0].net == ''
    assert any('conflicting NET' in n for n in layout.notes)
    monkeypatch.setattr(s, '_chain_segments', lambda segments: [[(0, -1), (10, -1)]])
    damaged = s.collect_page_layout(path)
    assert damaged.wire_evidence[0].state == 'edge-mismatch'
    assert any('a/w: edge-mismatch' in n for n in damaged.notes)


def test_frame_fields_agree_in_both_homes_and_both_readers(tmp_path):
    fields = {'Width': '1655', 'Height': '1170', 'Title Block Position': '2', 'Border': '1'}
    rows = [page('p'), *sheet('s', 'frame', **fields), row('COMPONENT', 'frame', x=20, y=-5),
            *sheet('i', 'frame', **fields), row('COMPONENT', 'part', zIndex=1),
            *sheet('p', 'part', Designator='R1', Width='1', Height='2', Size='tiny')]
    text, path = save(tmp_path, rows)
    layout = s.collect_page_layout(path)
    assert layout.sheet_attrs == s.sheet_attrs_from_text(text) == fields
    assert layout.sheet_origin == (20, 5)
    assert layout.sheets['p'].status == 'declared'
    assert layout.sheets['p'].loose == layout.sheets['p'].attached == fields


@pytest.mark.parametrize(('second', 'status'), [
    ('mismatch', 'conflict'), ('two', 'multiple'), ('partial', 'incomplete'),
    ('none', 'missing'), ('duplicate', 'conflict'), ('invalid', 'invalid'),
])
def test_never_synthesize_or_silently_override_a_frame(tmp_path, second, status):
    rows = [page('p')]
    fields = {'Width': '1170', 'Height': '825', 'Title Block Position': '3'}
    if second == 'partial':
        rows += sheet('a', 's', Width='1170')
    elif second == 'invalid':
        rows += sheet('a', 's', Width='NaN', Height='825')
    elif second != 'none':
        rows += sheet('a', 's', **fields)
        if second == 'mismatch':
            rows += [row('COMPONENT', 's', x=1), *sheet('i', 's', **{**fields, 'Title Block Position': '1'})]
        if second == 'two':
            rows += sheet('b', 't', **fields)
        if second == 'duplicate':
            rows += sheet('c', 's', Height='999')
    text, path = save(tmp_path, rows)
    layout = s.collect_page_layout(path)
    assert layout.sheets['p'].status == status
    assert s.sheet_attrs_from_text(text) == layout.sheet_attrs == {}
    assert layout.notes


def test_different_pages_do_not_share_frame_even_when_ids_match(tmp_path):
    rows = []
    for p, w in [('a', '1655'), ('b', '1170')]:
        rows += [page(p), row('COMPONENT', 'e1', zIndex=1), *sheet('a', 'e1', Width=w, Height='825')]
    text, path = save(tmp_path, rows)
    layout = s.collect_page_layout(path)
    assert s.sheet_attrs_from_text(text) == layout.sheet_attrs == {}
    assert {p: d.attrs['Width'] for p, d in layout.sheets.items()} == {'a': '1655', 'b': '1170'}
    assert s.collect_page_layout(path, page_uuid='b').sheet_attrs == {'Width': '1170', 'Height': '825'}
    with pytest.raises(ValueError, match='absent'):
        s.collect_page_layout(path, page_uuid='missing')


def test_preview_preserves_non_power_glyphs_and_zero_evidence_without_false_ink(tmp_path):
    from xml.etree import ElementTree as ET
    from boardwise.engines.svgpreview import render_schematic_svg

    rows = [page('p'), row('COMPONENT', 'frame', zIndex=1, x=0, y=0),
            *sheet('s', 'frame', Width='150', Height='100')]
    for i, title in enumerate(('Netport-IN', 'Short-Symbol')):
        uid = f'c{i}'
        rows += [row('COMPONENT', uid, zIndex=i+2, x=30+i*30, y=-25),
                 *sheet(uid, uid, Symbol=f'sym{i}', Name='IN')]
    rows += [row('WIRE', 'w', zIndex=5),
             row('LINE', 'z', lineGroup='w', startX=30, startY=-25, endX=30, endY=-25),
             row('ATTR', 'label', key='NET', value='IN', parentId='w', x=40, y=-20)]
    for i, title in enumerate(('Netport-IN', 'Short-Symbol')):
        rows += [row('DOCHEAD', f'head{i}', docType='SYMBOL', uuid=f'sym{i}'),
                 row('META', 'meta', title=title, docType=(19, 22)[i]),
                 row('RECT', 'r', dotX1=-2, dotY1=-2, dotX2=2, dotY2=2)]
    path = tmp_path / 'native.esch2'
    path.write_text('\n'.join(rows)+'\n', encoding='utf-8')
    layout = s.collect_page_layout(path)
    assert not layout.flags and not layout.wires and 'wire p/w: zero-only' in layout.notes
    root = ET.fromstring(render_schematic_svg(path))
    assert {g.get('data-symbol') for g in root.findall('.//{*}g[@data-symbol]')} == {'sym0', 'sym1'}
    assert not root.findall('.//{*}polyline') and not root.findall('.//{*}circle')
    zero, = root.findall('.//{*}desc[@data-zero-group]')
    assert (zero.get('data-zero-group'), zero.get('data-points'), zero.text) == ('w', '30,-25', 'wire p/w: zero-only')
    assert root.find('.//{*}text[@data-role="net"]').text == 'IN'
    # A real hole must still stop preview even if another group is a documented zero.
    bad = tmp_path / 'missing.esch2'
    bad.write_text('\n'.join([*rows[:1], row('WIRE', 'lost', zIndex=7), *rows[1:]])+'\n', encoding='utf-8')
    with pytest.raises(ValueError, match='lost: empty'):
        render_schematic_svg(bad)
