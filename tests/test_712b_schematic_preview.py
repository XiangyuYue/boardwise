"""712B: a standalone ``.esch2`` page renders to one offline SVG.

``render_schematic_svg`` is the page-level sibling of ``render_symbol_svg``
(712A). It must read the same standalone page the parsers read, draw it in the
page's **declared** frame, and say exactly where things are: a pin leg at its
tip, a wire at its polyline vertices, a junction only where three wire ends
meet — never where two wires merely cross.

Everything here is synthesised in ``tmp_path``: no reference bundle, no fixture,
no real project. Coordinates are chosen so each assertion fails on a different
mistake (a dropped negation, a joined crossing, a lost pin leg).
"""

from __future__ import annotations

import json
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from boardwise.engines.svgpreview import render_schematic_svg

#: Page frame: origin (100, 700), declared 400 x 300. The frame rect is drawn
#: from ``-origin.y - height`` upward, so it covers y 400..700 in the SVG.
FRAME = (100.0, 700.0, 400.0, 300.0)
#: One part at (200, 500) on a single-unit symbol with one pin at (-20, 0),
#: rotation 180, length 10 -> leg from (180, 500) to (170, 500).
PART = (200.0, 500.0)
PIN_LEG = ((180.0, 500.0), (170.0, 500.0))
#: A T: two collinear segments plus a spur, all ending/beginning at (150, 600).
T_POINT = (150.0, 600.0)
T_RUN = ((130.0, 600.0), (150.0, 600.0), (170.0, 600.0))
T_SPUR = ((150.0, 600.0), (150.0, 580.0))
#: A plain crossing at (250, 650): neither wire has a vertex there.
CROSS = (250.0, 650.0)
CROSS_H = ((220.0, 650.0), (280.0, 650.0))
CROSS_V = ((250.0, 680.0), (250.0, 620.0))
#: One drawn page rectangle (a note box), in file coordinates as written.
PAGE_RECT = (300.0, 450.0, 380.0, 480.0)


def _record(envelope: dict, body: dict | None = None) -> str:
    head = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))
    return head + "|||" if body is None else (
        head + "||" + json.dumps(body, ensure_ascii=False, separators=(",", ":")) + "|"
    )


def _page_lines(*, sheet_attrs: bool = True, graphic: bool = True,
                t_as_crossing: bool = False, with_spur: bool = True) -> list[str]:
    """One saved page: frame, one part, two wire groups, one page text."""
    out = [_record({"type": "DOCHEAD"}, {"docType": "SCH_PAGE", "uuid": "page-1"})]
    # The page frame is the COMPONENT without zIndex. Its declared geometry is
    # kept as *loose* ATTR rows: a META between the frame and them ends the
    # attribute run, so Width/Height are page facts, not the frame's own text.
    out.append(_record({"type": "COMPONENT", "id": "frame"},
                       {"x": FRAME[0], "y": FRAME[1], "rotation": 0, "isMirror": False}))
    out.append(_record({"type": "META", "id": "META-frame"}, {"docType": "SCH_PAGE"}))
    if sheet_attrs:
        out.append(_record({"type": "ATTR", "id": "fw"},
                           {"parentId": "sheet-sym", "key": "Width", "value": str(int(FRAME[2]))}))
        out.append(_record({"type": "ATTR", "id": "fh"},
                           {"parentId": "sheet-sym", "key": "Height", "value": str(int(FRAME[3]))}))
    out.append(_record({"type": "COMPONENT", "id": "c-u1"},
                       {"partId": "inst-u1", "x": PART[0], "y": PART[1], "rotation": 0,
                        "isMirror": False, "zIndex": 10}))
    out.append(_record({"type": "ATTR", "id": "d-u1"},
                       {"parentId": "inst-u1", "key": "Designator", "value": "U1"}))
    out.append(_record({"type": "ATTR", "id": "s-u1"},
                       {"parentId": "inst-u1", "key": "Symbol", "value": "sym-1"}))
    # --- wires
    out.append(_record({"type": "WIRE", "id": "w-t"}, {"zIndex": 40}))
    for index, (a, b) in enumerate((T_RUN[0:2], T_RUN[1:3])):
        out.append(_record({"type": "LINE", "id": f"lt-{index}"},
                           {"lineGroup": "w-t", "startX": a[0], "startY": a[1],
                            "endX": b[0], "endY": b[1]}))
    if with_spur and not t_as_crossing:
        out.append(_record({"type": "LINE", "id": "lt-spur"},
                           {"lineGroup": "w-t", "startX": T_SPUR[0][0], "startY": T_SPUR[0][1],
                            "endX": T_SPUR[1][0], "endY": T_SPUR[1][1]}))
    out.append(_record({"type": "WIRE", "id": "w-x"}, {"zIndex": 41}))
    # The crossing keeps the same two wires whether or not the T is a crossing.
    out.append(_record({"type": "LINE", "id": "lx-h"},
                       {"lineGroup": "w-x", "startX": CROSS_H[0][0], "startY": CROSS_H[0][1],
                        "endX": CROSS_H[1][0], "endY": CROSS_H[1][1]}))
    out.append(_record({"type": "LINE", "id": "lx-v"},
                       {"lineGroup": "w-x", "startX": CROSS_V[0][0], "startY": CROSS_V[0][1],
                        "endX": CROSS_V[1][0], "endY": CROSS_V[1][1]}))
    if t_as_crossing:
        # Same T geometry, but the spur now starts *above* the horizontal and
        # ends inside it: no shared vertex, so no junction may be drawn.
        out.append(_record({"type": "LINE", "id": "lt-cross"},
                           {"lineGroup": "w-t", "startX": 150, "startY": 580,
                            "endX": 150, "endY": 610}))
    out.append(_record({"type": "TEXT", "id": "t1"},
                       {"value": "POWER", "x": 300, "y": 560, "rotation": 0,
                        "fontSize": 9, "align": "LEFT_BOTTOM"}))
    out.append(_record({"type": "RECT", "id": "note"},
                       {"dotX1": PAGE_RECT[0], "dotY1": PAGE_RECT[1],
                        "dotX2": PAGE_RECT[2], "dotY2": PAGE_RECT[3]}))
    # --- the symbol document
    out.append(_record({"type": "DOCHEAD"}, {"docType": "SYMBOL", "uuid": "sym-1"}))
    out.append(_record({"type": "META", "id": "META"}, {"title": "U", "docType": "SYMBOL"}))
    if graphic:
        out.append(_record({"type": "RECT", "id": "r1"},
                           {"partId": "pid-1", "dotX1": -20, "dotY1": -10,
                            "dotX2": 20, "dotY2": 10}))
    out.append(_record({"type": "PIN", "id": "e1"},
                       {"x": -20.0, "y": 0.0, "zIndex": 5, "rotation": 180, "length": 10}))
    out.append(_record({"type": "ATTR", "id": "n1"},
                       {"parentId": "e1", "key": "Pin Number", "value": "1"}))
    out.append(_record({"type": "ATTR", "id": "m1"},
                       {"parentId": "e1", "key": "Pin Name", "value": "VIN"}))
    return out


def _render(tmp_path: Path, **options) -> ET.Element:
    page = tmp_path / "P1.esch2"
    page.write_text("\n".join(_page_lines(**options)) + "\n", encoding="utf-8")
    return ET.fromstring(render_schematic_svg(page))


def _points(element: ET.Element) -> list[tuple[float, float]]:
    return [tuple(map(float, pair.split(","))) for pair in element.get("points").split()]


def _nodes(root: ET.Element, name: str, **attrs: str) -> list[ET.Element]:
    """All descendants with this local tag and these exact attributes.

    ``ElementTree``'s own ``findall`` does not take ``{*}tag[@attr='v']`` on
    every supported version, and the page groups its wires/parts one level
    down, so the walk is explicit here.
    """
    return [node for node in root.iter()
            if node.tag.rsplit("}", 1)[-1] == name
            and all(node.get(key) == value for key, value in attrs.items())]


def _wires(root: ET.Element, group: str) -> list[list[tuple[float, float]]]:
    return [_points(node) for node in _nodes(root, "polyline")
            if node.get("data-wire") == group]


# --------------------------------------------------------------------------
# 1. the declared frame is the canvas, and y is the canvas' -y
# --------------------------------------------------------------------------


def test_the_page_is_drawn_in_its_declared_frame(tmp_path):
    root = _render(tmp_path)

    assert root.get("data-kind") == "boardwise-source-preview/1"
    assert _nodes(root, "title")[0].text == "P1.esch2"
    # 400 + 2*10 margin, 300 + 2*10 margin; the viewBox starts ten units left of
    # the origin and ten above ``-origin.y - height`` — negative y is up.
    assert [float(v) for v in root.get("viewBox").split()] == pytest.approx(
        [FRAME[0] - 10, 700 - FRAME[3] - 10, FRAME[2] + 20, FRAME[3] + 20])
    assert float(root.get("width")) == pytest.approx(2 * (FRAME[2] + 20))
    assert float(root.get("height")) == pytest.approx(2 * (FRAME[3] + 20))

    frame, = [node for node in _nodes(root, "rect") if node.get("fill") == "white"]
    # The page origin's stored y is already canvas (``-file y``), so the frame
    # is drawn from ``origin.y - height`` upward to ``origin.y``.
    assert [float(frame.get(k)) for k in ("x", "y")] == pytest.approx(
        [FRAME[0], FRAME[1] - FRAME[3]])
    assert [float(frame.get(k)) for k in ("width", "height")] == pytest.approx(
        [FRAME[2], FRAME[3]])
    # A page rectangle is drawn at its stored corners, sorted into a size.
    note, = _nodes(root, "rect", **{"data-page": "rect"})
    assert [float(note.get(k)) for k in ("x", "y", "width", "height")] == pytest.approx(
        [PAGE_RECT[0], PAGE_RECT[1], PAGE_RECT[2] - PAGE_RECT[0],
         PAGE_RECT[3] - PAGE_RECT[1]])


# --------------------------------------------------------------------------
# 2. geometry lands on the declared coordinates, not near them
# --------------------------------------------------------------------------


def test_the_pin_leg_starts_at_the_tip_and_runs_outward(tmp_path):
    root = _render(tmp_path)

    owner, = _nodes(root, "g", **{"data-owner": "U1"})
    symbol, = _nodes(owner, "g", **{"data-symbol": "sym-1"})
    legs = [node for node in _nodes(symbol, "line") if "data-pin" in node.attrib]
    assert len(legs) == 1
    assert [float(legs[0].get(k)) for k in ("x1", "y1", "x2", "y2")] == pytest.approx(
        [*PIN_LEG[0], *PIN_LEG[1]])
    # The leg is drawn, not routed: the tip is its inner end.
    assert _nodes(symbol, "text") == []


def test_a_wire_keeps_every_vertex_it_was_written_with(tmp_path):
    root = _render(tmp_path)

    assert _wires(root, "w-t") == [list(T_RUN), list(T_SPUR)]
    assert _wires(root, "w-x") == [list(CROSS_H), list(CROSS_V)]


def test_visible_page_text_is_drawn(tmp_path):
    root = _render(tmp_path)

    texts = [node.text for node in _nodes(root, "text")]
    assert "POWER" in texts


# --------------------------------------------------------------------------
# 3. a T is a junction; a crossing is not
# --------------------------------------------------------------------------


def test_a_junction_is_three_wire_ends_and_nothing_else(tmp_path):
    root = _render(tmp_path)

    junctions = [node for node in _nodes(root, "circle") if "data-junction" in node.attrib]
    assert [(node.get("data-junction"), float(node.get("cx")), float(node.get("cy")))
            for node in junctions] == [("3", *T_POINT)]
    assert not any((float(node.get("cx")), float(node.get("cy"))) == CROSS
                   for node in junctions)


def test_the_same_spur_as_a_crossing_draws_no_junction(tmp_path):
    """Negative control: move the spur so it ends past the run, not on it."""
    root = _render(tmp_path, t_as_crossing=True)

    assert [node for node in _nodes(root, "circle") if "data-junction" in node.attrib] == []
    # Both wires are still drawn: only the junction count changed.
    assert len(_nodes(root, "polyline")) == 4
    assert _wires(root, "w-x") == [list(CROSS_H), list(CROSS_V)]


# --------------------------------------------------------------------------
# 4. what the page does not declare is refused, not guessed
# --------------------------------------------------------------------------


def test_a_page_without_declared_size_is_refused(tmp_path):
    page = tmp_path / "P1.esch2"
    page.write_text("\n".join(_page_lines(sheet_attrs=False)) + "\n", encoding="utf-8")

    with pytest.raises(ValueError, match="declared Width and Height"):
        render_schematic_svg(page)


def test_a_symbol_without_art_is_refused(tmp_path):
    page = tmp_path / "P1.esch2"
    page.write_text("\n".join(_page_lines(graphic=False)) + "\n", encoding="utf-8")

    with pytest.raises(ValueError, match="graphics from one matching symbol"):
        render_schematic_svg(page)
