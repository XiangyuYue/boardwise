"""700X: a v2 re-orientation hands the router the rotated body and pin leads.

700W measured the gap on the real P5 page: U4 90°→0° kept the electrical
identity (32 pins + 2 NC) but the redrawn FB_SENSE crossed U4's own body and
one segment ran along REF's drawn pin line. The cause is in the *field*, not
the after proof: ``_redraw_field`` carried only the pinned points, so
``ObstacleField.boxes`` was empty and no pin lead was an ``edge`` — the router
was free to cut the body and to run along a lead.

This file pins that field, and only that field:

* the rotated (then translated) body box — the page's own measured
  ``bboxes`` entry put through the same ``transform_point`` the planner uses —
  joins ``ObstacleField.boxes``;
* one lead run per moved pin, from the rotated pin tip to the rotated body
  edge it points at, joins ``ObstacleField.edges``;
* a page with no measured body box gets **no invented box and no invented
  lead** (absence is the honest disclosure, `addcomponent.ObstacleField`'s own
  rule);
* v1 (no ``to_rotation``) is the stock field unchanged — no body box, no lead
  runs, exactly ``avoid_from_geometry``'s edges.

The last test takes the **real** router: the pre-move wire's far point sits
behind the part, so the un-obstructed L is a straight run through the rotated
body. It must come back with a detour.
"""

from __future__ import annotations

import copy

import pytest

from boardwise.core.geometry import transform_point
from boardwise.engines import addcomponent
from boardwise.engines import moveblock as mb
from boardwise.engines.router import collinear_overlap, segment_hits_box

ORIGIN = (100.0, 400.0)
#: R1's measured body at its **current** file angle (0°): 40 wide, 60 tall.
BODY = (80.0, 370.0, 120.0, 430.0)
TIPS = {"1": (100.0, 450.0), "2": (100.0, 350.0)}
ANGLE = 90.0
DX, DY = 0.0, 0.0
PAGE_BOX = {"minX": 0.0, "minY": 0.0, "maxX": 1170.0, "maxY": 825.0}


def _posed(point: tuple[float, float]) -> tuple[float, float]:
    """One page point under the planned rigid transform, via the public helper."""
    return transform_point(
        point[0] - ORIGIN[0], point[1] - ORIGIN[1],
        rotation=ANGLE, mirror=False,
        ox=ORIGIN[0] + DX, oy=ORIGIN[1] + DY,
    )


def _posed_box(box: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    corners = [
        _posed(point) for point in (
            (box[0], box[1]), (box[0], box[3]),
            (box[2], box[1]), (box[2], box[3]),
        )
    ]
    xs = [point[0] for point in corners]
    ys = [point[1] for point in corners]
    return (min(xs), min(ys), max(xs), max(ys))


def _page(with_body: bool = True) -> dict:
    """R1 plus a neighbour; two boundary wires, one of them behind the body.

    ``wA`` reaches R1.1 from above and ends at (20, 400) — after the quarter
    turn, that far point is on the *far side* of R1's body from the new pin, so
    the straight L is a run through the body. ``wB`` takes R1.2 straight down.
    """
    boxes = {"sheet-1": dict(PAGE_BOX)}
    if with_body:
        boxes["p-R1"] = {
            "minX": BODY[0], "minY": BODY[1], "maxX": BODY[2], "maxY": BODY[3],
        }
    return {
        "components": [
            {"primitiveId": "p-R1",
             "state": {"Designator": "R1", "X": ORIGIN[0], "Y": ORIGIN[1],
                       "Rotation": 0.0, "ComponentType": "part"}},
            {"primitiveId": "p-R2",
             "state": {"Designator": "R2", "X": 300.0, "Y": 300.0,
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
        "bboxes": boxes,
        "meta": {"available": {"components": True, "wires": True, "bboxes": True}},
    }


def _group() -> list[mb.Part]:
    return [mb.Part("R1", "p-R1", ORIGIN[0], ORIGIN[1], 0.0, ORIGIN)]


def _pins() -> dict[str, dict[str, tuple[float, float]]]:
    return {"R1": dict(TIPS)}


def _forced(anchor, target, **_kwargs):
    """A spy stand-in for the router: the field is what this file grades."""
    return [(float(anchor[0]), float(anchor[1])),
            (float(target[0]), float(target[1]))]


def _fields(monkeypatch, page: dict | None = None, *, to_rotation=ANGLE):
    """Plan the v2 move and return ``(moves, every field handed to the router)``."""
    seen: list[tuple[tuple[float, float], tuple[float, float], object]] = []

    def _spy(anchor, target, **kwargs):
        seen.append((tuple(anchor), tuple(target), kwargs.get("avoid")))
        return _forced(anchor, target)

    monkeypatch.setattr(mb.addcomponent, "wire_route", _spy)
    moves = mb.plan_wires(
        page if page is not None else _page(), _group(), _pins(), DX, DY,
        to_rotation=to_rotation,
    )
    return moves, seen


def _lead_runs() -> set[tuple[float, float, float, float]]:
    """Each lead: rotated tip -> the point of the rotated body box it faces."""
    box = _posed_box(BODY)
    runs = set()
    for tip in TIPS.values():
        point = _posed(tip)
        end = (
            min(max(point[0], box[0]), box[2]),
            min(max(point[1], box[1]), box[3]),
        )
        runs.add((point[0], point[1], end[0], end[1]))
    return runs


def test_v2_field_carries_the_rotated_body_box(monkeypatch):
    _moves, seen = _fields(monkeypatch)
    assert seen, "the re-orientation takes both boundary wires off"
    expected = _posed_box(BODY)
    for _anchor, _target, field in seen:
        assert field is not None
        assert field.boxes == (expected,), (expected, field.boxes)


def test_v2_field_carries_one_lead_run_per_moved_pin(monkeypatch):
    _moves, seen = _fields(monkeypatch)
    expected = _lead_runs()
    assert len(expected) == 2, "one per R1 pin"
    for _anchor, _target, field in seen:
        assert field is not None
        assert expected <= set(field.edges), (expected, field.edges)


def test_a_missing_body_box_is_disclosed_by_absence_not_invented(monkeypatch):
    page = _page(with_body=False)
    _moves, seen = _fields(monkeypatch, page)
    assert seen
    # The first route's field is the one without the plan's own sibling runs
    # (those legitimately start on the rotated tips of the wires drawn before).
    field = seen[0][2]
    tips = {_posed(tip) for tip in TIPS.values()}
    assert field is not None
    assert field.boxes == (), "no measured box means no box, not a guess"
    assert not any((edge[0], edge[1]) in tips for edge in field.edges), (
        "no body means no measured lead either — a guessed lead is an "
        "invented obstacle"
    )


def test_v1_is_the_stock_field_unchanged():
    page = _page()
    field = mb._redraw_field(page, _group(), "A", (150.0, 400.0), pins=_pins())
    stock = addcomponent.avoid_from_geometry(page, "A")
    assert field.boxes == stock.boxes == ()
    assert field.edges == stock.edges
    assert field.own_vertices == stock.own_vertices
    assert field.own_edges == stock.own_edges


def test_the_real_router_routes_round_the_rotated_body_and_its_leads():
    moves = mb.plan_wires(_page(), _group(), _pins(), DX, DY, to_rotation=ANGLE)
    box = _posed_box(BODY)
    leads = _lead_runs()
    assert moves, "the re-orientation takes both boundary wires off"
    for move in moves:
        points = list(move.points_after)
        for start, end in zip(points, points[1:]):
            assert not segment_hits_box(start, end, box), (
                f"{move.primitive_id} cuts the rotated body {box}: {start}->{end}"
            )
            for edge in leads:
                assert not collinear_overlap(
                    start, end, (edge[0], edge[1]), (edge[2], edge[3]),
                ), (
                    f"{move.primitive_id} runs along a pin lead {edge}: "
                    f"{start}->{end}"
                )
    # The fixture's own reason to exist: the unobstructed L really is the
    # straight run through the body, so the assertion above is not vacuous.
    from boardwise.engines.addcomponent import wire_route as plain_route

    straight = plain_route((150.0, 400.0), (20.0, 400.0))
    assert straight == [(150.0, 400.0), (20.0, 400.0)]
    assert segment_hits_box(straight[0], straight[1], box)
