"""700X3: a v2 re-orientation walls off the measured **text** on the page.

700X2 made the stationary parts' bodies and pin leads walls and the redraw left
the two hard findings it inherited; the wire then found the one corridor the
field did not know about and crossed the SEC_GND flag's own name row
``[1124.5, 315.5, 1145.5, 335]`` (``wire-through-body`` + ``text-on-wire``).
The page has no per-text ``bboxes`` entry at all: ``sch.geometry`` carries part
and sheet boxes only. The measured text already exists in
:func:`boardwise.engines.readability._text_boxes` (part references/values, pin
rows, net labels, a flag's glyph and its name row), so the caller can measure it
once and hand it to the planner.

This file pins the field, and only the field:

* v2 (a re-orientation) puts every **caller-provided** measured text box into
  ``ObstacleField.boxes``, so the router treats it as a solid extent;
* the real router therefore detours round a text box the plain L crosses;
* no text boxes provided → no text wall: the field is exactly 700X2's, and the
  wire really does cross the box (absence is the uncovered disclosure, never a
  claim that the text was avoided);
* v1 (no ``to_rotation``) keeps the stock field byte for byte, whatever the
  caller passes — the text-box channel is a v2 addition.

The fixture is synthetic and carries no page designator: the 700W page itself is
replayed by ``.tmp_700x3/chain.py``, not by this file.
"""

from __future__ import annotations

import pytest

from boardwise.core.geometry import transform_point
from boardwise.engines import addcomponent
from boardwise.engines import moveblock as mb
from boardwise.engines.router import segment_hits_box

ORIGIN = (100.0, 400.0)
#: R1's measured body at its current file angle (0°): 40 wide, 60 tall.
BODY = (80.0, 370.0, 120.0, 430.0)
TIPS = {"1": (100.0, 450.0), "2": (100.0, 350.0)}
ANGLE = 90.0
DX, DY = 0.0, 0.0
PAGE_BOX = {"minX": 0.0, "minY": 0.0, "maxX": 1170.0, "maxY": 825.0}

#: A measured text box sitting astride the plain L's vertical run x=150: the
#: rotation puts R1.2 at (150, 400), the far point is (100, 250), and the L
#: falls at (150, 250). This is the same geometry class as f10 on 700W: a wall
#: the old field never carried.
TEXT_BOX = (140.0, 300.0, 160.0, 320.0)


def _posed(point: tuple[float, float]) -> tuple[float, float]:
    """One page point under the planned rigid transform, via the public helper."""
    return transform_point(
        point[0] - ORIGIN[0], point[1] - ORIGIN[1],
        rotation=ANGLE, mirror=False,
        ox=ORIGIN[0] + DX, oy=ORIGIN[1] + DY,
    )


def _page() -> dict:
    """R1 (the re-oriented part) and two boundary wires, no stationary part."""
    return {
        "components": [
            {"primitiveId": "p-R1",
             "state": {"Designator": "R1", "X": ORIGIN[0], "Y": ORIGIN[1],
                       "Rotation": 0.0, "ComponentType": "part"}},
            {"primitiveId": "sheet-1",
             "state": {"ComponentType": "sheet", "Designator": "", "X": 0, "Y": 0}},
        ],
        "wires": [
            {"primitiveId": "wA",
             "state": {"Line": [100.0, 450.0, 100.0, 520.0, 20.0, 520.0,
                                20.0, 400.0], "Net": "A"}},
            {"primitiveId": "wB",
             "state": {"Line": [100.0, 350.0, 100.0, 250.0], "Net": "B"}},
        ],
        "netlabels": [],
        "bboxes": {
            "sheet-1": dict(PAGE_BOX),
            "p-R1": {"minX": BODY[0], "minY": BODY[1],
                     "maxX": BODY[2], "maxY": BODY[3]},
        },
        "meta": {"available": {"components": True, "wires": True, "bboxes": True}},
    }


def _group() -> list[mb.Part]:
    return [mb.Part("R1", "p-R1", ORIGIN[0], ORIGIN[1], 0.0, ORIGIN)]


def _pins() -> dict[str, dict[str, tuple[float, float]]]:
    return {"R1": dict(TIPS)}


def _page_pins() -> dict[str, dict[str, tuple[float, float]]]:
    return {"R1": dict(TIPS)}


def _rotated_body() -> tuple[float, float, float, float]:
    corners = [
        _posed(point) for point in (
            (BODY[0], BODY[1]), (BODY[0], BODY[3]),
            (BODY[2], BODY[1]), (BODY[2], BODY[3]),
        )
    ]
    xs = [point[0] for point in corners]
    ys = [point[1] for point in corners]
    return (min(xs), min(ys), max(xs), max(ys))


def _forced(anchor, target, **_kwargs):
    """A spy stand-in for the router: the field is what this file grades."""
    return [(float(anchor[0]), float(anchor[1])),
            (float(target[0]), float(target[1]))]


def _fields(monkeypatch, *, text_boxes=(), to_rotation=ANGLE):
    """Plan the move and return ``(moves, every field handed to the router)``."""
    seen: list[tuple[tuple[float, float], tuple[float, float], object]] = []

    def _spy(anchor, target, **kwargs):
        seen.append((tuple(anchor), tuple(target), kwargs.get("avoid")))
        return _forced(anchor, target)

    monkeypatch.setattr(mb.addcomponent, "wire_route", _spy)
    moves = mb.plan_wires(
        _page(), _group(), _pins(), DX, DY,
        page_pins=_page_pins(), to_rotation=to_rotation,
        text_boxes=text_boxes,
    )
    return moves, seen


def test_v2_field_carries_the_caller_text_boxes(monkeypatch):
    _moves, seen = _fields(monkeypatch, text_boxes=(TEXT_BOX,))
    assert seen, "the re-orientation takes both boundary wires off"
    for _anchor, _target, field in seen:
        assert field is not None
        assert TEXT_BOX in field.boxes, (
            "a measured text box handed to a v2 plan must be a solid extent; "
            f"got {field.boxes!r}"
        )
        # 700X's rotated body is still walled; the text box is an addition, not
        # a replacement.
        assert _rotated_body() in field.boxes


def test_no_text_boxes_is_the_uncovered_field(monkeypatch):
    _moves, seen = _fields(monkeypatch, text_boxes=())
    assert seen
    for _anchor, _target, field in seen:
        assert field is not None
        assert TEXT_BOX not in field.boxes, (
            "nothing was measured, so nothing may be walled — and nothing may "
            "be claimed avoided either"
        )
        assert field.boxes == (_rotated_body(),), (
            "without text boxes the field is exactly 700X2's"
        )


def test_the_real_router_goes_round_the_text_box():
    moves = mb.plan_wires(
        _page(), _group(), _pins(), DX, DY,
        page_pins=_page_pins(), to_rotation=ANGLE,
        text_boxes=(TEXT_BOX,),
    )
    assert moves, "the re-orientation takes both boundary wires off"
    for move in moves:
        points = list(move.points_after)
        for start, end in zip(points, points[1:]):
            assert not segment_hits_box(start, end, TEXT_BOX), (
                f"{move.primitive_id} cuts the measured text box {TEXT_BOX}: "
                f"{start}->{end}"
            )
    # The fixture's own reason to exist: the plain L from the rotated R1.2 to
    # its far point really does cross the box, so the detour is the text wall
    # doing the work and not a route that happened to miss it.
    from boardwise.engines.addcomponent import wire_route as plain_route

    ax, ay = _posed(TIPS["2"])
    straight = plain_route((ax, ay), (100.0, 250.0))
    assert straight is not None
    assert straight[-1] == (100.0, 250.0)
    assert any(
        segment_hits_box(start, end, TEXT_BOX)
        for start, end in zip(straight, straight[1:])
    ), straight


def test_v1_is_the_stock_field_even_when_text_boxes_are_passed(monkeypatch):
    _moves, seen = _fields(
        monkeypatch, text_boxes=(TEXT_BOX,), to_rotation=None,
    )
    assert seen, "v1 still routes both boundary wires"
    net_by_anchor = {(100.0, 450.0): "A", (100.0, 350.0): "B"}
    for anchor, _target, field in seen:
        assert field is not None
        stock = addcomponent.avoid_from_geometry(_page(), net_by_anchor[anchor])
        assert field.boxes == stock.boxes == (), (
            "v1 carries no text wall: the channel is a v2 addition"
        )
        assert field.edges == stock.edges
        assert field.own_vertices == stock.own_vertices
        assert field.own_edges == stock.own_edges
