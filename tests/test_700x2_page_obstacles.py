"""700X2: a v2 re-orientation also walls off the parts that do **not** move.

700W's page kept its electrical identity through U4 90°->0°, but once 700X put
the rotated body and its pin leads into the routing field the two remaining
hard findings were both on a **stationary** neighbour: the redrawn wire cut
R7's measured body and ran along R7.2's drawn pin lead. The stock field
(``addcomponent.avoid_from_geometry``) carries component **origins** only, so a
body that is not the group's and a pin lead that belongs to another part were
never obstacles at all.

This file pins the field, and only the field:

* every **non-moving ordinary part** with a measured `sch.geometry` ``bboxes``
  entry contributes that box to ``ObstacleField.boxes``;
* every pin of such a part that ``page_pins`` covers contributes the run from
  its tip to that part's measured body edge — the same "tip -> nearest point on
  the box" reading 700X uses for the rotated part — to ``ObstacleField.edges``;
* the part being re-oriented is read **only** through its rotated body/leads:
  its old body box and its vacated pin tips must not come back as obstacles;
* a part with no measured box, or a part ``page_pins`` does not cover, adds
  nothing (absence is the honest disclosure, never an invented obstacle);
* v1 (no ``to_rotation``) is the stock field byte for byte — no non-moving box,
  no non-moving lead.

The last test takes the **real** router: the unobstructed L from the rotated pin
to its far point really does cut a stationary neighbour's body, so the redraw
must detour.
"""

from __future__ import annotations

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

#: R2 is stationary and sits exactly where the redrawn wB would go: the plain L
#: from the rotated R1.2 (150, 400) to its far point (100, 250) runs down x=150,
#: straight through this box.
R2_AT = (155.0, 280.0)
R2_BODY = (140.0, 260.0, 170.0, 300.0)
R2_PINS = {"1": (155.0, 320.0), "2": (155.0, 240.0)}

#: R3 is stationary too, far from both wires, and carries no wire.
R3_AT = (400.0, 200.0)
R3_BODY = (390.0, 180.0, 410.0, 220.0)
R3_PINS = {"1": (400.0, 240.0), "2": (400.0, 160.0)}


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


def _lead(
    point: tuple[float, float], box: tuple[float, float, float, float],
) -> tuple[float, float, float, float]:
    """A pin lead: the tip, then the point of the measured box it faces."""
    return (
        point[0], point[1],
        min(max(point[0], box[0]), box[2]),
        min(max(point[1], box[1]), box[3]),
    )


def _page(*, with_r3_body: bool = True) -> dict:
    """R1 (the re-oriented part), two stationary neighbours, two boundary wires."""
    boxes = {"sheet-1": dict(PAGE_BOX)}
    boxes["p-R1"] = {
        "minX": BODY[0], "minY": BODY[1], "maxX": BODY[2], "maxY": BODY[3],
    }
    boxes["p-R2"] = {
        "minX": R2_BODY[0], "minY": R2_BODY[1],
        "maxX": R2_BODY[2], "maxY": R2_BODY[3],
    }
    if with_r3_body:
        boxes["p-R3"] = {
            "minX": R3_BODY[0], "minY": R3_BODY[1],
            "maxX": R3_BODY[2], "maxY": R3_BODY[3],
        }
    return {
        "components": [
            {"primitiveId": "p-R1",
             "state": {"Designator": "R1", "X": ORIGIN[0], "Y": ORIGIN[1],
                       "Rotation": 0.0, "ComponentType": "part"}},
            {"primitiveId": "p-R2",
             "state": {"Designator": "R2", "X": R2_AT[0], "Y": R2_AT[1],
                       "Rotation": 0.0, "ComponentType": "part"}},
            {"primitiveId": "p-R3",
             "state": {"Designator": "R3", "X": R3_AT[0], "Y": R3_AT[1],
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


def _page_pins(*, with_r3: bool = True) -> dict[str, dict[str, tuple[float, float]]]:
    """What the live page reports for **every** ordinary part, R1 included."""
    table = {"R1": dict(TIPS), "R2": dict(R2_PINS)}
    if with_r3:
        table["R3"] = dict(R3_PINS)
    return table


def _forced(anchor, target, **_kwargs):
    """A spy stand-in for the router: the field is what this file grades."""
    return [(float(anchor[0]), float(anchor[1])),
            (float(target[0]), float(target[1]))]


def _fields(
    monkeypatch, page: dict | None = None, *, page_pins=None, to_rotation=ANGLE,
):
    """Plan the move and return ``(moves, every field handed to the router)``."""
    seen: list[tuple[tuple[float, float], tuple[float, float], object]] = []

    def _spy(anchor, target, **kwargs):
        seen.append((tuple(anchor), tuple(target), kwargs.get("avoid")))
        return _forced(anchor, target)

    monkeypatch.setattr(mb.addcomponent, "wire_route", _spy)
    moves = mb.plan_wires(
        page if page is not None else _page(), _group(), _pins(), DX, DY,
        page_pins=_page_pins() if page_pins is None else page_pins,
        to_rotation=to_rotation,
    )
    return moves, seen


def _static_boxes() -> set[tuple[float, float, float, float]]:
    return {R2_BODY, R3_BODY}


def _static_leads() -> set[tuple[float, float, float, float]]:
    runs = {_lead(point, R2_BODY) for point in R2_PINS.values()}
    runs |= {_lead(point, R3_BODY) for point in R3_PINS.values()}
    return runs


def _rotated_body() -> tuple[float, float, float, float]:
    return _posed_box(BODY)


def _rotated_leads() -> set[tuple[float, float, float, float]]:
    box = _rotated_body()
    return {_lead(_posed(tip), box) for tip in TIPS.values()}


def test_v2_field_carries_non_moving_body_boxes(monkeypatch):
    _moves, seen = _fields(monkeypatch)
    assert seen, "the re-orientation takes both boundary wires off"
    expected = _static_boxes() | {_rotated_body()}
    for _anchor, _target, field in seen:
        assert field is not None
        assert set(field.boxes) == expected, (expected, field.boxes)
        assert len(field.boxes) == 3, "no box twice, and no sheet-sized wall"
        # The re-oriented part is read through its *rotated* box only: its
        # current file box is the pose the move is leaving.
        assert BODY not in field.boxes


def test_v2_field_carries_the_stationary_pin_leads(monkeypatch):
    _moves, seen = _fields(monkeypatch)
    expected = _static_leads() | _rotated_leads()
    assert len(_static_leads()) == 4, "two leads per stationary part"
    for _anchor, _target, field in seen:
        assert field is not None
        assert expected <= set(field.edges), (expected, field.edges)


def test_the_moving_part_vacated_pins_do_not_come_back(monkeypatch):
    _moves, seen = _fields(monkeypatch)
    # The lead the part has in its *current* file pose; a non-moving pass that
    # read the group's own bbox/pins would put exactly this run back.
    stale = {_lead(tip, BODY) for tip in TIPS.values()}
    for _anchor, _target, field in seen:
        assert field is not None
        assert not (stale & set(field.edges)), (
            "the moving part's file-pose lead came back as a wall"
        )
        assert BODY not in field.boxes
        for tip in TIPS.values():
            assert tip not in field.blocked, "a vacated pin must stay free"
            # 700V3's own rule stands: the tips the rotation *creates* are walls,
            # except the anchor of the wire being routed (its own goal).
            assert _posed(tip) in field.blocked or _posed(tip) == _anchor, (
                f"the rotated tip {_posed(tip)} is neither walled nor this wire's "
                "own anchor"
            )


def test_a_part_without_a_measured_box_contributes_nothing(monkeypatch):
    page = _page(with_r3_body=False)
    _moves, seen = _fields(monkeypatch, page)
    assert seen
    for _anchor, _target, field in seen:
        assert field is not None
        assert R3_BODY not in field.boxes, "no measured box means no box, not a guess"
        assert not any((edge[0], edge[1]) in set(R3_PINS.values())
                       for edge in field.edges), (
            "without R3's body there is no measured lead to draw either"
        )
        # The rest of the field is unchanged: R2 is still measured and walled.
        assert R2_BODY in field.boxes
        assert _static_leads() - {_lead(p, R3_BODY) for p in R3_PINS.values()} \
            <= set(field.edges)


def test_a_part_missing_from_page_pins_contributes_no_lead_claim(monkeypatch):
    _moves, seen = _fields(monkeypatch, page_pins=_page_pins(with_r3=False))
    assert seen
    r3_leads = {_lead(point, R3_BODY) for point in R3_PINS.values()}
    for _anchor, _target, field in seen:
        assert field is not None
        # The body is measured, so it is walled...
        assert R3_BODY in field.boxes
        # ...but with no pin data there is no proven lead, so none is invented.
        assert not (r3_leads & set(field.edges)), (r3_leads, field.edges)
        assert {_lead(point, R2_BODY) for point in R2_PINS.values()} \
            <= set(field.edges)


def test_v1_is_the_stock_field_unchanged():
    page = _page()
    field = mb._redraw_field(
        page, _group(), "A", (150.0, 400.0), pins=_pins(),
    )
    stock = addcomponent.avoid_from_geometry(page, "A")
    assert field.boxes == stock.boxes == ()
    assert field.edges == stock.edges
    assert field.own_vertices == stock.own_vertices
    assert field.own_edges == stock.own_edges


def test_v1_planning_still_hands_over_the_stock_field(monkeypatch):
    page = _page()
    _moves, seen = _fields(monkeypatch, page, to_rotation=None)
    assert seen, "v1 still routes both boundary wires"
    # v1 redraws each boundary wire from its own (unmoved) pin tip.
    net_by_anchor = {(100.0, 450.0): "A", (100.0, 350.0): "B"}
    for anchor, _target, field in seen:
        assert field is not None
        net = net_by_anchor[anchor]
        stock = addcomponent.avoid_from_geometry(page, net)
        assert field.boxes == (), "v1 carries no body box, the group's or anyone's"
        assert field.edges == stock.edges
        assert field.own_edges == stock.own_edges


def test_the_real_router_goes_round_a_stationary_body():
    moves = mb.plan_wires(
        _page(), _group(), _pins(), DX, DY,
        page_pins=_page_pins(), to_rotation=ANGLE,
    )
    assert moves, "the re-orientation takes both boundary wires off"
    leads = {_lead(point, R2_BODY) for point in R2_PINS.values()}
    for move in moves:
        points = list(move.points_after)
        for start, end in zip(points, points[1:]):
            assert not segment_hits_box(start, end, R2_BODY), (
                f"{move.primitive_id} cuts the stationary body {R2_BODY}: "
                f"{start}->{end}"
            )
            for edge in leads:
                assert not collinear_overlap(
                    start, end, (edge[0], edge[1]), (edge[2], edge[3]),
                ), (
                    f"{move.primitive_id} runs along a stationary pin lead {edge}: "
                    f"{start}->{end}"
                )
    # The fixture's own reason to exist: the unobstructed L from the rotated
    # R1.2 to its far point really does cross R2's body.
    from boardwise.engines.addcomponent import wire_route as plain_route

    ax, ay = _posed(TIPS["2"])
    straight = plain_route((ax, ay), (100.0, 250.0))
    assert straight is not None
    assert straight[-1] == (100.0, 250.0)
    assert any(
        segment_hits_box(start, end, R2_BODY)
        for start, end in zip(straight, straight[1:])
    ), straight
