"""Source symbol placement in the offline preview (712A)."""

from dataclasses import replace
from xml.etree import ElementTree as ET

import pytest

from boardwise.engines.svgpreview import render_symbol_svg
from boardwise.parsers.elibz import SymbolJson, SymbolJsonError
from boardwise.parsers.schematic import SymbolDetail, SymbolGraphic


def _symbol():
    name = dict(value='IN<&', x=-3, y=2, align='LEFT_BOTTOM', valueVisible=True,
                fontSize=9, rotation=0)
    detail = SymbolDetail(
        uuid='U&1', offsets={'1': (-15, 4)}, pin_lengths={'1': 10}, pin_rotations={'1': 0},
        pin_texts={'1': {'name': name, 'number': dict(name, value='hidden', valueVisible=False)}},
    )
    body = SymbolGraphic(symbol=detail.uuid, document=0, record='b', kind='rect',
                         points=((-5, -8), (5, 8)), closed=None)
    return SymbolJson(detail, (body,), detail.uuid, '<&>', '2.3', 'a'*64, 'b'*64,
                      unit_profiles=(('part', None),))


@pytest.mark.parametrize('angle,mirror,pin,placement,side', [
    (0, False, (-15, -4, -5, -4), 'translate(-3 -2)', 'start'),
    (0, True, (15, -4, 5, -4), 'translate(3 -2)', 'end'),
    (90, True, (4, 15, 4, 5), 'translate(2 3) rotate(-90)', 'start'),
    (180, False, (15, 4, 5, 4), 'translate(3 2)', 'end'),
    (270, False, (4, -15, 4, -5), 'translate(2 -3) rotate(-90)', 'end'),
])
def test_art_pin_and_only_visible_text_share_one_pose(angle, mirror, pin, placement, side):
    root = ET.fromstring(render_symbol_svg(_symbol(), rotation=angle, mirror=mirror))
    assert root.find('{*}title').text == '<&>'
    group = root.find('{*}g')
    assert group.get('data-symbol') == 'U&1'
    body, leg, text = group
    assert body.tag.endswith('}rect') and leg.get('data-pin') == '1'
    assert [float(leg.get(k)) for k in ('x1', 'y1', 'x2', 'y2')] == pytest.approx(pin)
    assert float(body.get('width')) == (16 if angle % 180 else 10)
    assert text.text == 'IN<&' and text.get('text-anchor') == side
    assert text.get('transform') == placement and float(text.get('font-size')) == 6
    x, y, w, h = map(float, root.get('viewBox').split())
    assert x < pin[0] < x+w and y < pin[1] < y+h


def test_do_not_merge_units_documents_or_identities():
    s = _symbol()
    with pytest.raises(SymbolJsonError, match='2 units'):
        render_symbol_svg(replace(s, unit_profiles=(('a', None), ('b', None))))
    g, = s.graphics
    for fields in (dict(graphics=()), dict(symbol_uuid='foreign'),
                   dict(graphics=(replace(g, symbol='elsewhere'),)),
                   dict(graphics=(g, replace(g, document=1)))):
        with pytest.raises(ValueError):
            render_symbol_svg(replace(s, **fields))


def test_no_guess_for_missing_pin_dimensions_or_bad_pose():
    s = _symbol()
    for pose in (dict(mirror=1), dict(rotation=45), dict(rotation=True), dict(rotation=10**400)):
        with pytest.raises(ValueError):
            render_symbol_svg(s, **pose)
    for lengths in ({}, {'1': -1}, {'1': False}, {'1': float('nan')}):
        with pytest.raises(ValueError):
            render_symbol_svg(replace(s, detail=replace(s.detail, pin_lengths=lengths)))


def test_automatic_frame_contains_the_curve_between_anchors():
    s = _symbol()
    arc = replace(s.graphics[0], kind='arc', points=((50, 0), (-30, 40), (0, -50)))
    circle = replace(s.graphics[0], kind='circle', points=((0, -65),), radius=8)
    root = ET.fromstring(render_symbol_svg(replace(s, graphics=(arc, circle))))
    x, y, w, h = map(float, root.get('viewBox').split())
    assert x < -50 and y < -50 and x+w > 50 and y+h > 73
