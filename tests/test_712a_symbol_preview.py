"""712A: one ``SymbolGraphic`` primitive becomes exactly one SVG node.

711L made a ``SYMBOL`` document's ARC readable (`SymbolGraphic`, three anchors
``start``/``refer``/``end``) but nothing drew it. ``svgpreview._graphic_svg``
turns **one** parsed primitive into **one** namespace-free SVG element so the
existing preview path can show a real symbol instead of a body box.

What this file pins, all of it derived from geometry rather than from the
implementation's own formulas:

* the mapping is a caller-supplied isometric ``project`` from one ``(x, y)``
  tuple to one SVG ``(x, y)`` — no scaling. A translation therefore leaves a
  circle's radius and a rect's width alone, and a reflection (mirror) flips
  winding without changing any length;
* ``rect`` re-sorts the two projected corners (the source keeps them unsorted);
  ``poly`` keeps every source point in order and is ``polygon`` only when
  ``closed`` is true; ``circle`` keeps the source radius verbatim;
* an ``arc`` is one ``M start`` plus **one** ``A rx ry 0 large sweep end``: the
  radius is the circumradius of the three projected anchors, and the two flags
  must describe the arc that **actually passes through** the projected
  ``refer``. That is the whole point — an inverted ``sweep`` or a dropped large
  arc draws a different curve that still starts and ends in the right place, so
  only a refer-point check can tell them apart;
* an unsupported primitive kind, a non-finite or boolean coordinate, a wrong
  anchor count and three collinear arc anchors are refused with ``ValueError``
  instead of emitting ``nan``/``inf`` into an SVG attribute.

Deliberately **not** pinned here (no stated contract yet): zero/negative circle
radius, a rect whose two corners coincide, and text/fill/stroke attributes.
Everything is synthesised in memory — no fixture, no project, no editor.
"""

from __future__ import annotations

import math
import re
from xml.etree import ElementTree as ET

import pytest

from boardwise.engines.svgpreview import _graphic_svg
from boardwise.parsers.schematic import SymbolGraphic

TAU = math.tau

_ELEMENT_KINDS = {"rect", "polyline", "polygon", "circle", "path"}


def _graphic(
    kind: str,
    points: tuple[tuple[object, object], ...],
    *,
    closed: object = None,
    radius: object = None,
    record: str = "rec-1",
) -> SymbolGraphic:
    """One ``SymbolGraphic`` row exactly as the parser projects it."""
    return SymbolGraphic(
        symbol="SYM",
        document=0,
        record=record,
        kind=kind,
        points=points,
        closed=closed,
        radius=radius,
    )


def _flip(point: tuple[float, float]) -> tuple[float, float]:
    """The preview's own map: canvas y-up -> SVG y-down, isometric (mirror)."""
    x, y = point
    return (x, 200.0 - y)


def _shift(point: tuple[float, float]) -> tuple[float, float]:
    x, y = point
    return (x + 100.0, y - 3.0)


def _mirror_x(point: tuple[float, float]) -> tuple[float, float]:
    x, y = point
    return (-x, y)


def _node(svg: str) -> ET.Element:
    """The single namespace-free element a primitive must produce."""
    assert isinstance(svg, str)
    assert "xmlns" not in svg
    root = ET.fromstring(svg)
    assert root.tag in _ELEMENT_KINDS, root.tag
    assert len(root) == 0
    return root


def _number(node: ET.Element, name: str) -> float:
    raw = node.get(name)
    assert raw is not None, f"{node.tag} lost {name}"
    return float(raw)


_TOKEN = re.compile(r"[A-Za-z]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def _path(svg: str) -> tuple[tuple[float, float], tuple[float, float], tuple[float, ...]]:
    """``(start, end, (rx, ry, rotation, large, sweep))`` of a one-arc path."""
    root = _node(svg)
    assert root.tag == "path", root.tag
    tokens = _TOKEN.findall(root.get("d") or "")
    assert len(tokens) == 11, tokens
    assert tokens[0] == "M", tokens
    assert tokens[3] == "A", tokens
    start = (float(tokens[1]), float(tokens[2]))
    rx, ry, rotation = float(tokens[4]), float(tokens[5]), float(tokens[6])
    large, sweep = float(tokens[7]), float(tokens[8])
    end = (float(tokens[9]), float(tokens[10]))
    assert rotation == 0.0
    assert large in (0.0, 1.0) and sweep in (0.0, 1.0)
    return start, end, (rx, ry, rotation, large, sweep)


def _points(svg: str) -> list[tuple[float, float]]:
    root = _node(svg)
    raw = root.get("points") or ""
    out: list[tuple[float, float]] = []
    for pair in raw.split():
        x, y = pair.split(",")
        out.append((float(x), float(y)))
    return out


# --- arc geometry, derived here so an implementation cannot vouch for itself ---


def _circumcentre(
    a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]
) -> tuple[float, float]:
    ax, ay = a
    bx, by = b
    cx, cy = c
    d = 2.0 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    assert abs(d) > 1e-12, "the three anchors are collinear"
    a2, b2, c2 = ax * ax + ay * ay, bx * bx + by * by, cx * cx + cy * cy
    return (
        (a2 * (by - cy) + b2 * (cy - ay) + c2 * (ay - by)) / d,
        (a2 * (cx - bx) + b2 * (ax - cx) + c2 * (bx - ax)) / d,
    )


def _angle(centre: tuple[float, float], point: tuple[float, float]) -> float:
    return math.atan2(point[1] - centre[1], point[0] - centre[0]) % TAU


def _arc_reference(
    start: tuple[float, float],
    refer: tuple[float, float],
    end: tuple[float, float],
) -> tuple[float, tuple[float, float], float, int, int]:
    """``(radius, centre, span, large, sweep)`` of the SVG arc start->refer->end.

    SVG's ``sweep`` 1 draws in the positive-angle direction, i.e. the branch of
    the circle reached by **increasing** the polar angle in the final (y-down)
    frame. So the traversal direction is decided by whether ``refer`` comes
    before ``end`` on that branch, and ``large`` is simply "span exceeds pi".
    """
    centre = _circumcentre(start, refer, end)
    radius = math.hypot(start[0] - centre[0], start[1] - centre[1])
    s, m, e = (_angle(centre, p) for p in (start, refer, end))
    if (m - s) % TAU < (e - s) % TAU:
        sweep, span = 1, (e - s) % TAU
    else:
        sweep, span = 0, (s - e) % TAU
    return radius, centre, span, int(span > math.pi), sweep


def _assert_arc(
    svg: str,
    start: tuple[float, float],
    refer: tuple[float, float],
    end: tuple[float, float],
) -> tuple[float, int, int]:
    """The emitted arc must be *the* arc through ``refer``, not merely its ends."""
    got_start, got_end, (rx, ry, _rotation, large, sweep) = _path(svg)
    assert got_start == pytest.approx(start, abs=1e-9)
    assert got_end == pytest.approx(end, abs=1e-9)
    assert rx == pytest.approx(ry, rel=0, abs=1e-12)

    radius, centre, span, want_large, want_sweep = _arc_reference(start, refer, end)
    assert rx == pytest.approx(radius, rel=1e-9)
    assert int(sweep) == want_sweep, (sweep, want_sweep)

    # A half circle is the one place the flag is ambiguous: span == pi renders
    # identically either way, so only a non-degenerate span is pinned.
    if abs(span - math.pi) > 1e-9:
        assert int(large) == want_large, (large, want_large)

    # And the drawn branch has to contain the refer anchor.
    drawn = span
    s, m = _angle(centre, start), _angle(centre, refer)
    reached = ((m - s) if sweep else (s - m)) % TAU
    assert reached <= drawn + 1e-9, (reached, drawn)
    return radius, int(large), int(sweep)


def _on_circle(degrees: float, radius: float = 10.0) -> tuple[float, float]:
    theta = math.radians(degrees)
    return (radius * math.cos(theta), radius * math.sin(theta))


def _emit_arc(
    start: tuple[float, float],
    refer: tuple[float, float],
    end: tuple[float, float],
    project,
) -> tuple[float, int, int]:
    svg = _graphic_svg(_graphic("arc", (start, refer, end)), project)
    return _assert_arc(svg, *(project(p) for p in (start, refer, end)))


# --- rect / polyline / polygon / circle -------------------------------------


def test_rect_is_one_node_that_re_sorts_the_projected_corners() -> None:
    # Source order is deliberately reversed, and canvas y grows up.
    graphic = _graphic("rect", ((30.0, 40.0), (10.0, 10.0)))
    root = _node(_graphic_svg(graphic, _flip))
    assert root.tag == "rect"
    assert _number(root, "x") == pytest.approx(10.0)
    assert _number(root, "y") == pytest.approx(160.0)
    assert _number(root, "width") == pytest.approx(20.0)
    assert _number(root, "height") == pytest.approx(30.0)


def test_polyline_keeps_source_order_and_reports_no_closed_polygon() -> None:
    points = ((0.0, 0.0), (5.0, 10.0), (10.0, 0.0))
    root = _node(_graphic_svg(_graphic("poly", points), _flip))
    assert root.tag == "polyline"
    assert _points(_graphic_svg(_graphic("poly", points), _flip)) == pytest.approx(
        [_flip(p) for p in points]
    )


def test_closed_poly_is_a_polygon_with_the_same_points() -> None:
    points = ((0.0, 0.0), (5.0, 10.0), (10.0, 0.0))
    root = _node(_graphic_svg(_graphic("poly", points, closed=True), _flip))
    assert root.tag == "polygon"
    assert _points(_graphic_svg(_graphic("poly", points, closed=True), _flip)) == (
        pytest.approx([_flip(p) for p in points])
    )


def test_explicitly_open_poly_is_a_polyline() -> None:
    root = _node(_graphic_svg(_graphic("poly", ((0.0, 0.0), (4.0, 2.0)), closed=False), _flip))
    assert root.tag == "polyline"


def test_circle_moves_with_the_projection_but_keeps_its_radius() -> None:
    # "No scaling": an isometric projection must not touch a length.
    graphic = _graphic("circle", ((12.5, 7.25),), radius=7.5)
    root = _node(_graphic_svg(graphic, _shift))
    assert root.tag == "circle"
    assert _number(root, "cx") == pytest.approx(112.5)
    assert _number(root, "cy") == pytest.approx(4.25)
    assert _number(root, "r") == pytest.approx(7.5)


# --- arcs: small, large, half, mirrored ------------------------------------


@pytest.mark.parametrize('project,expected', [(_shift, 1), (_flip, 0)])
def test_small_arc_uses_the_minor_branch_and_passes_through_refer(project, expected) -> None:
    start, refer, end = _on_circle(0), _on_circle(45), _on_circle(90)
    radius, large, sweep = _emit_arc(start, refer, end, project)
    assert radius == pytest.approx(10.0)
    assert (large, sweep) == (0, expected)


@pytest.mark.parametrize('project,expected', [(_shift, 1), (_flip, 0)])
def test_large_arc_keeps_the_large_flag_instead_of_silently_taking_the_short_way(project, expected) -> None:
    # 0 -> 120 -> 300 degrees: a 300 degree sweep, and the minor arc between the
    # same endpoints misses the refer anchor entirely.
    start, refer, end = _on_circle(0), _on_circle(120), _on_circle(300)
    radius, large, sweep = _emit_arc(start, refer, end, project)
    assert radius == pytest.approx(10.0)
    assert large == 1
    assert sweep == expected


@pytest.mark.parametrize('project,expected', [(_shift, 1), (_flip, 0)])
def test_half_circle_is_a_half_circle_through_refer(project, expected) -> None:
    start, refer, end = _on_circle(0), _on_circle(90), _on_circle(180)
    radius, _large, sweep = _emit_arc(start, refer, end, project)
    assert radius == pytest.approx(10.0)
    assert sweep == expected
    # The refer anchor is the midpoint of the drawn half, so it cannot sit on
    # the other branch: a flipped sweep would leave it off the drawn arc, which
    # _assert_arc already refuses.


def test_mirroring_the_projection_flips_the_sweep_and_nothing_else() -> None:
    start, refer, end = _on_circle(0), _on_circle(45), _on_circle(90)
    plain = _graphic_svg(_graphic("arc", (start, refer, end)), _shift)
    mirrored = _graphic_svg(_graphic("arc", (start, refer, end)), _mirror_x)

    _, _, (rx, ry, _r0, large, sweep) = _path(plain)
    assert (rx, ry, large, sweep) == pytest.approx((10.0, 10.0, 0.0, 1.0))

    mirrored_start = _mirror_x(start)
    mirrored_refer = _mirror_x(refer)
    mirrored_end = _mirror_x(end)
    assert _path(mirrored)[0] == pytest.approx(mirrored_start)
    assert _path(mirrored)[1] == pytest.approx(mirrored_end)
    radius, large_m, sweep_m = _assert_arc(
        mirrored, mirrored_start, mirrored_refer, mirrored_end
    )
    assert radius == pytest.approx(10.0)
    assert large_m == 0
    assert sweep_m == 0  # winding inverted by the reflection


def test_arc_emits_exactly_one_move_and_one_arc() -> None:
    start, refer, end = _on_circle(0), _on_circle(45), _on_circle(90)
    svg = _graphic_svg(_graphic("arc", (start, refer, end)), _flip)
    assert svg.count("<") == 1 and svg.count("A") == 1 and "Z" not in svg
    _path(svg)  # exactly M, one A, nothing else


# --- refusals ---------------------------------------------------------------


@pytest.mark.parametrize(
    "graphic",
    [
        pytest.param(_graphic("line", ((0.0, 0.0), (1.0, 1.0))), id="unsupported-kind"),
        pytest.param(_graphic("text", ((0.0, 0.0),)), id="unsupported-text"),
        pytest.param(_graphic("rect", ((0.0, True), (5.0, 5.0))), id="boolean-coordinate"),
        pytest.param(_graphic("poly", ((0.0, 0.0), (math.nan, 1.0))), id="nan-coordinate"),
        pytest.param(
            _graphic("circle", ((math.inf, 0.0),), radius=5.0), id="infinite-coordinate"
        ),
        pytest.param(_graphic("arc", ((0.0, 0.0), (1.0, 1.0))), id="arc-two-anchors"),
        pytest.param(
            _graphic("arc", ((0.0, 0.0), (1.0, 0.0), (2.0, 0.0))), id="collinear-arc"
        ),
        pytest.param(_graphic("rect", ((0.0, 0.0),)), id="rect-one-corner"),
        pytest.param(_graphic("poly", ((0.0, 0.0),)), id="poly-one-point"),
    ],
)
def test_malformed_graphics_are_refused_with_value_error(graphic: SymbolGraphic) -> None:
    with pytest.raises(ValueError):
        _graphic_svg(graphic, _flip)


def test_a_reflected_projection_cannot_produce_a_degenerate_circle() -> None:
    # Guard against "mirror means negative radius": the radius is a length.
    root = _node(_graphic_svg(_graphic("circle", ((0.0, 0.0),), radius=3.0), _mirror_x))
    assert _number(root, "r") == pytest.approx(3.0)
    assert _number(root, "cx") == pytest.approx(0.0)
