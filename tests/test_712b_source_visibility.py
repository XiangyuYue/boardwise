"""Standalone source visibility, document boundaries and physical joins."""

import json
from xml.etree import ElementTree as ET

import pytest

from boardwise.engines.svgpreview import render_schematic_svg


def _page(tmp_path, *, width='120', second_unit=False, body=True, duplicate=False, join=False):
    rows = []

    def put(kind, record_id, **fields):
        rows.append(json.dumps({'type': kind, 'id': record_id})+'||'+json.dumps(fields)+'|')

    put('DOCHEAD', 's', docType='SYMBOL', uuid='u')
    put('PART', 'part', name='A')
    if second_unit:
        put('PART', 'part2', name='B')
    if body:
        put('RECT', 'body', dotX1=-10, dotY1=-5, dotX2=10, dotY2=5)
    put('PIN', 'pin', x=-20, y=0, zIndex=2, rotation=0, length=10)
    put('ATTR', 'n', parentId='pin', key='Pin Number', value='1')
    if duplicate:
        put('DOCHEAD', 's2', docType='SYMBOL', uuid='u')
    put('DOCHEAD', 'pg', docType='SCH_PAGE', uuid='pg')
    put('COMPONENT', 'frame', x=0, y=0, zIndex=None)
    put('META', 'meta', title='Example')
    put('ATTR', 'w', parentId='frame', key='Width', value=width)
    put('ATTR', 'h', parentId='frame', key='Height', value='100')
    put('TEXT', 'caption', x=5, y=-86, fontSize=12, value='A < B & C')
    put('RECT', 'r', dotX1=100, dotY1=-95, dotX2=4, dotY2=-12)
    put('COMPONENT', 'c', x=70, y=-50, partId='part', zIndex=1)
    put('ATTR', 'd', parentId='c', key='Designator', value='U1', x=64, y=-60,
        valueVisible=True, align='LEFT_MIDDLE', rotation=0, fontSize=6.75)
    put('ATTR', 'a', parentId='c', key='Symbol', value='u')
    put('WIRE', 'wire', zIndex=4)
    put('LINE', 'line', lineGroup='wire', startX=20, startY=-50, endX=35 if join else 50, endY=-50)
    if join:
        put('LINE', 'right', lineGroup='wire', startX=35, startY=-50, endX=50, endY=-50)
    put('WIRE', 'branch', zIndex=5)
    put('LINE', 'tap', lineGroup='branch', startX=35, startY=-50 if join else -40, endX=35, endY=-70)
    for i, visible in enumerate([False, True]):
        put('ATTR', f'label{i}', parentId='wire', key='NET', value='DATA',
            x=27+10*i, y=-50, rotation=0, valueVisible=visible)
    path = tmp_path/'a.esch2'
    path.write_text('\n'.join(rows)+'\n', encoding='utf-8')
    return path


def test_hidden_label_does_not_hide_the_other_anchor(tmp_path):
    p = _page(tmp_path)
    before = p.read_bytes()
    root = ET.fromstring(render_schematic_svg(p))
    assert root.get('viewBox') == '-10 -110 140 120'
    data, = root.findall('.//{*}text[@data-role="net"]')
    assert data.text == 'DATA' and data.get('transform') == 'translate(37 -50)'
    assert data.get('text-anchor') == 'middle'
    title, = root.findall('.//{*}text[@data-role="title"]')
    assert title.text == 'A < B & C' and title.get('font-size') == '12'
    assert title.get('transform') == 'translate(5 -86)' and float(title.get('y')) == 0
    attr, = root.findall('.//{*}text[@data-role="attribute"]')
    assert attr.text == 'U1' and attr.get('font-size') == '6.75'
    rect, = root.findall('.//{*}rect[@data-page]')
    assert [float(rect.get(k)) for k in ('x','y','width','height')] == [4, -95, 96, 83]
    assert p.read_bytes() == before


@pytest.mark.parametrize('join', [False, True])
def test_crossing_is_distinct_from_an_explicit_tee(tmp_path, join):
    root = ET.fromstring(render_schematic_svg(_page(tmp_path, join=join)))
    pin, = root.findall('.//{*}line[@data-pin]')
    assert [float(pin.get(k)) for k in ('x1', 'y1', 'x2', 'y2')] == [50, -50, 60, -50]
    runs = {p.get('data-wire'): p.get('points') for p in root.findall('.//{*}polyline[@data-wire]')}
    assert runs['wire'] == ('20,-50 35,-50 50,-50' if join else '20,-50 50,-50')
    assert runs['branch'] == ('35,-50 35,-70' if join else '35,-40 35,-70')
    dots = root.findall('.//{*}circle[@data-junction]')
    assert [(d.get('cx'), d.get('cy'), d.get('data-junction')) for d in dots] == (
        [('35', '-50', '3')] if join else [])


@pytest.mark.parametrize('kwargs,reason', [
    ({'width': None}, 'Width'), ({'width': 'NaN'}, 'Width'), ({'width': '-2'}, 'positive'),
    ({'second_unit': True}, 'multi-unit'), ({'duplicate': True}, 'ambiguous'),
    ({'body': False}, 'graphics'),
])
def test_no_fallback_for_untrusted_geometry(tmp_path, kwargs, reason):
    with pytest.raises(ValueError, match=reason):
        render_schematic_svg(_page(tmp_path, **kwargs))
