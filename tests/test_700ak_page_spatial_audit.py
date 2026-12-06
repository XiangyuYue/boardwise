"""700AK — the page-level island spatial audit (additive soft evidence).

The nine page constraints decide legality and 056's five soft metrics measure the
**stated frames**. These tests pin the six numbers 700AK adds *under* them, which
measure what the page actually draws — one island at a time:

* ``page_spatial_audit``, ``page_min_drawing_gap``, ``page_min_frame_margin``,
  ``page_min_drawing_margin``, ``page_frame_utilization`` and
  ``page_drawing_utilization``;
* the old keys and every hard gate are unchanged (the pre-edit readings are
  recorded below as constants, taken from the 700AK backup of ``readability.py``
  before the change);
* the nearest pair is an **exact object-to-object** distance — the scenes below are
  chosen so a bounding-box gap would report a different number;
* a cross-island wire is page-level, never in an island's local bounds, and still
  counts for the page drawing extent.

The compiled scenes and the hand-built page fixtures come from
``test_056_pagecompiler`` rather than being restated here: one page compiler, one
set of scenes, one library.

700AN re-anchor: scene 3 is the **marked** spelling of the three-module chain and
is now a named zero-candidate refusal (``presentationSpec.flow[...]``), so it can
no longer carry the audit.  The audit's compiled page is scene 2 — the same chain
without the mark, which is the legal spelling — and its old-key constants are
derived from that page's own frames below.  The cross-island-wire half of the
audit stays reachable on the hand-built page, where 700AN's checker still names
the conductor a hard violation.
"""

from __future__ import annotations

import json
import math
import re

import pytest

import test_056_pagecompiler as t056
from boardwise import cli
from boardwise.core.layoutplan import LayoutPlan, LayoutSegment, LayoutText
from boardwise.core.pagelayoutplan import PageLayoutPlan, PageModule
from boardwise.engines import readability
from test_057_draw_page_cli import LIBRARY, PAGE_BOX, write_specs

UNMEASURED = readability.UNMEASURED
TOL = readability.TOL

NEW_KEYS = (
    "page_spatial_audit",
    "page_min_drawing_gap",
    "page_min_frame_margin",
    "page_min_drawing_margin",
    "page_frame_utilization",
    "page_drawing_utilization",
)
OLD_KEYS = (
    "page_cross_module_wire_length",
    "page_backflow_length",
    "page_crossings",
    "page_bends",
    "page_min_module_gap",
    "page_area",
)

#: 700AK's old-key readings for **scene 2**, the 700AN-legal spelling of 056's
#: three-module chain (scene 3 carries the mark and is refused before geometry).
#: Derived from the finished page rather than copied from a run: the frame union
#: is x 2..817 (815) by y 447..823 (376), so ``page_area`` = 815 x 376 = 306440;
#: the two horizontal frame gaps are 379-336 = 43 and 705-660 = 45, so the
#: minimum is 43; a legal page draws no conductor between modules (the whole point
#: of 700AN), so the cross-module wire length is 0.  The old keys are the
#: contract, so they are pinned as values, not as ">= 0".
BASE_SCENE = 2
BASE_OLD = {
    "page_cross_module_wire_length": 0.0,
    "page_backflow_length": 0.0,
    "page_crossings": 0.0,
    "page_bends": 0.0,
    "page_min_module_gap": 43.0,
    "page_area": 306440.0,
}

_BOUNDS = re.compile(
    r"final drawing bounds \[([-0-9.]+), ([-0-9.]+), ([-0-9.]+), ([-0-9.]+)\]"
)

_CACHE: dict[int, tuple] = {}


# ------------------------------------------------------------------ 小工具


def checked_scene(number: int = BASE_SCENE) -> tuple:
    """``(scene, page, CheckResult)`` for one of 056's compiled scenes."""
    if number not in _CACHE:
        scene = t056.scenes()[number]
        _result, page = t056.best_of(scene)
        checked = readability.check_page(
            page, scene.circuit, scene.presentation, t056.library(),
            keepouts=scene.budget.keepouts, module_gap=scene.budget.module_gap,
        )
        _CACHE[number] = (scene, page, checked)
    return _CACHE[number]


def island_line(checked, module_id: str) -> str:
    prefix = f"module {module_id!r}: "
    found = [
        line for line in checked.soft_reasons["page_spatial_audit"]
        if line.startswith(prefix)
    ]
    assert len(found) == 1, checked.soft_reasons["page_spatial_audit"]
    return found[0]


def island_bounds(checked, module_id: str) -> tuple[float, float, float, float]:
    found = _BOUNDS.search(island_line(checked, module_id))
    assert found is not None, island_line(checked, module_id)
    return tuple(float(value) for value in found.groups())


def two_island_page(
    *,
    page_box: tuple[float, float, float, float] | None = (0.0, 0.0, 600.0, 240.0),
    b_left: float = 310.0,
) -> PageLayoutPlan:
    """Two islands whose closest pair is a **bent wire** of ``a`` and a text of ``b``.

    ``a`` holds ``R1`` and an L-shaped wire; ``b`` holds ``R2`` and one value row.
    A second, straight wire leaves ``a`` for ``b`` — page-level by construction. The
    L wire's bounding box corner ``(250, 130)`` is empty, so the exact distance to
    the row (``math.dist((250, 130), (320, 90))``) and the box-to-box gap (70) are
    deliberately different numbers: a bounds-gap implementation cannot pass this.
    """
    plan = t056._keepout_layout(("R1", 70.0, 110.0), ("R2", b_left + 150.0, 110.0))
    plan = LayoutPlan(
        source=plan.source,
        parts=list(plan.parts),
        segments=[
            LayoutSegment(net="", points=[(170.0, 70.0), (170.0, 130.0), (250.0, 130.0)]),
            LayoutSegment(net="", points=[(250.0, 30.0), (320.0, 30.0)]),
        ],
        texts=[LayoutText(kind="value", text="10k", bbox=(320.0, 50.0, 360.0, 90.0),
                          part_id="R2", x=340.0, y=70.0)],
    )
    return PageLayoutPlan(
        plan=plan,
        modules=[
            PageModule(id="a", parts=["R1"], frame=(10.0, 10.0, 260.0, 210.0)),
            PageModule(id="b", parts=["R2"],
                       frame=(b_left, 10.0, b_left + 250.0, 210.0)),
        ],
        page_box=page_box,
    )


def two_island_check(page: PageLayoutPlan | None = None, **kwargs):
    """``(page, CheckResult)`` for the hand-built two-island page."""
    page = two_island_page() if page is None else page
    spec = t056._keepout_spec(("a", ["R1"]), ("b", ["R2"]))
    circuit = t056._keepout_circuit("R1", "R2")
    checked = readability.check_page(
        page, circuit, spec, t056.library(),
        keepouts=kwargs.pop("keepouts", ()),
        module_gap=kwargs.pop("module_gap", readability.PAGE_MODULE_GAP),
    )
    return page, checked


def hard_kinds(checked) -> list[str]:
    return [item.kind for item in checked.hard_violations]


# ------------------------------------------- an independent geometry redo


def _point_box(point, box) -> float:
    dx = max(box[0] - point[0], point[0] - box[2], 0.0)
    dy = max(box[1] - point[1], point[1] - box[3], 0.0)
    return math.hypot(dx, dy)


def _point_run(point, start, stop) -> float:
    dx, dy = stop[0] - start[0], stop[1] - start[1]
    length = dx * dx + dy * dy
    if length <= TOL * TOL:
        return math.hypot(point[0] - start[0], point[1] - start[1])
    t = ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length
    t = max(0.0, min(1.0, t))
    return math.hypot(point[0] - (start[0] + t * dx), point[1] - (start[1] + t * dy))


def _orientation(p, q, r) -> float:
    return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])


def _runs_meet(a, b, c, d) -> bool:
    o1, o2 = _orientation(a, b, c), _orientation(a, b, d)
    o3, o4 = _orientation(c, d, a), _orientation(c, d, b)
    if (o1 > 0.0) != (o2 > 0.0) and (o3 > 0.0) != (o4 > 0.0):
        return True

    def on(p, q, r) -> bool:
        if abs(_orientation(p, q, r)) > 1e-9:
            return False
        return (min(p[0], q[0]) - 1e-9 <= r[0] <= max(p[0], q[0]) + 1e-9
                and min(p[1], q[1]) - 1e-9 <= r[1] <= max(p[1], q[1]) + 1e-9)

    return on(a, b, c) or on(a, b, d) or on(c, d, a) or on(c, d, b)


def _run_run(a, b) -> float:
    a_edges = list(zip(a, a[1:]))
    b_edges = list(zip(b, b[1:]))
    best = math.inf
    for start, stop in a_edges:
        for other_start, other_stop in b_edges:
            if _runs_meet(start, stop, other_start, other_stop):
                return 0.0
            best = min(
                best,
                _point_run(start, other_start, other_stop),
                _point_run(stop, other_start, other_stop),
                _point_run(other_start, start, stop),
                _point_run(other_stop, start, stop),
            )
    return 0.0 if math.isinf(best) else best


def _run_box(points, box) -> float:
    corners = ((box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3]))
    edges = list(zip(corners, corners[1:] + corners[:1]))
    best = math.inf
    for start, stop in zip(points, points[1:]):
        for corner in corners:
            best = min(best, _point_run(corner, start, stop))
        for corner in (start, stop):
            best = min(best, _point_box(corner, box))
        for a, b in edges:
            if _runs_meet(start, stop, a, b):
                return 0.0
    return 0.0 if math.isinf(best) else best


def _objects(page: PageLayoutPlan, spec, circuit) -> list[dict]:
    """The final primitive set as plain geometry — resolved outside the audit."""
    profiles = t056.library()
    frames = {module.id: module.frame for module in page.modules}
    boxed, wired, tipped = readability._page_drawn_objects(
        page.plan, readability._placed_parts(page.plan, readability._profile_map(profiles)),
        readability._profile_map(profiles), frames,
        readability._part_membership(page.plan, spec),
        readability._nets_by_module(circuit, spec),
    )
    rows = [{"name": name, "kind": "box", "box": box, "points": ()}
            for name, box, _owners in boxed]
    rows += [{"name": name, "kind": "point", "box": None, "points": (tuple(point),)}
             for name, point, _owners in tipped]
    rows += [{"name": name, "kind": "wire", "box": None,
              "points": tuple(tuple(point) for point in points)}
             for name, points, _owners in wired]
    return rows


def _extent(obj) -> tuple[float, float, float, float]:
    if obj["box"] is not None:
        return obj["box"]
    xs = [point[0] for point in obj["points"]]
    ys = [point[1] for point in obj["points"]]
    return (min(xs), min(ys), max(xs), max(ys))


def _whole_inside(obj, frame) -> bool:
    box = _extent(obj)
    return (
        box[0] >= frame[0] - TOL and box[1] >= frame[1] - TOL
        and box[2] <= frame[2] + TOL and box[3] <= frame[3] + TOL
    )


def _exact_gap(left, right) -> float:
    if left["kind"] == "point" and right["kind"] == "point":
        return math.hypot(
            left["points"][0][0] - right["points"][0][0],
            left["points"][0][1] - right["points"][0][1],
        )
    if left["kind"] == "point" and right["kind"] == "box":
        return _point_box(left["points"][0], right["box"])
    if right["kind"] == "point" and left["kind"] == "box":
        return _point_box(right["points"][0], left["box"])
    if left["kind"] == "point" and right["kind"] == "wire":
        return min(_point_run(left["points"][0], a, b)
                   for a, b in zip(right["points"], right["points"][1:]))
    if right["kind"] == "point" and left["kind"] == "wire":
        return min(_point_run(right["points"][0], a, b)
                   for a, b in zip(left["points"], left["points"][1:]))
    if left["kind"] == "point":
        return _point_box(left["points"][0], right["box"])
    if left["kind"] == "box" and right["kind"] == "box":
        dx = max(left["box"][0] - right["box"][2], right["box"][0] - left["box"][2], 0.0)
        dy = max(left["box"][1] - right["box"][3], right["box"][1] - left["box"][3], 0.0)
        return math.hypot(dx, dy)
    if left["kind"] == "box":
        return _run_box(right["points"], left["box"])
    if right["kind"] == "box":
        return _run_box(left["points"], right["box"])
    return _run_run(left["points"], right["points"])


def _local_groups(page, spec, circuit) -> dict[str, list[str]]:
    """Group the final primitives by hand: exactly one frame holds it whole."""
    frames = {module.id: module.frame for module in page.modules}
    groups: dict[str, list[str]] = {name: [] for name in frames}
    for obj in _objects(page, spec, circuit):
        holders = [name for name, frame in frames.items() if _whole_inside(obj, frame)]
        if len(holders) == 1:
            groups[holders[0]].append(obj["name"])
    return groups


# ------------------------------------------------- 1. the audit on a real page


def test_the_legal_chain_audits_every_island_and_keeps_the_old_metrics():
    """One line per island, plus the utilizations and the four margins."""
    scene, page, checked = checked_scene()
    metrics, reasons = checked.soft_metrics, checked.soft_reasons

    assert set(NEW_KEYS) <= set(metrics)
    assert set(reasons) <= set(metrics)
    assert all(reasons[key] for key in reasons)
    assert metrics["page_spatial_audit"] == float(len(page.modules)) == 3.0
    assert hard_kinds(checked) == []

    roles = {module.id: module.role for module in scene.presentation.modules}
    parts = {module.id: module.parts for module in scene.presentation.modules}
    frames = {module.id: module.frame for module in page.modules}
    for module_id in sorted(frames):
        line = island_line(checked, module_id)
        assert f"role={roles[module_id]}" in line, line
        assert "parts=[" + ", ".join(sorted(parts[module_id])) + "]" in line, line
        assert "stated frame [" in line and "], final drawing bounds [" in line, line
        left, bottom, right, top = island_bounds(checked, module_id)
        frame = frames[module_id]
        assert left >= frame[0] and bottom >= frame[1], line
        assert right <= frame[2] and top <= frame[3], line
        assert line.endswith("local object(s)"), line
        assert not line.endswith(" 0 local object(s)"), line

    # the utilizations are the two extents over the sheet, and the frame share is
    # the same `page_area` the old key reports divided by the page's own area.
    page_area = (page.page_box[2] - page.page_box[0]) * (
        page.page_box[3] - page.page_box[1]
    )
    assert metrics["page_frame_utilization"] == pytest.approx(
        metrics["page_area"] / page_area
    )
    assert 0.0 < metrics["page_drawing_utilization"] < metrics["page_frame_utilization"]
    assert metrics["page_drawing_utilization"] <= 1.0
    assert "NOT true occupied area" in reasons["page_frame_utilization"][0]
    assert "NOT ink coverage" in reasons["page_drawing_utilization"][0]

    # the frame margin is the smallest of its four sides, recomputed from the
    # document's own frames rather than trusted from the reason string.
    union = (
        min(box[0] for box in frames.values()), min(box[1] for box in frames.values()),
        max(box[2] for box in frames.values()), max(box[3] for box in frames.values()),
    )
    sides = {
        "left": union[0] - page.page_box[0],
        "bottom": union[1] - page.page_box[1],
        "right": page.page_box[2] - union[2],
        "top": page.page_box[3] - union[3],
    }
    assert metrics["page_min_frame_margin"] == pytest.approx(min(sides.values()))
    for side in ("left", "bottom", "right", "top"):
        assert f"{side} {sides[side]:g}" in reasons["page_min_frame_margin"][0]
    limiting = min(sides, key=lambda side: sides[side])
    assert f"the {limiting} side is the smallest" in reasons["page_min_frame_margin"][0]

    # a drawing extent and a margin exist, and the reason names all four sides
    assert metrics["page_min_drawing_margin"] > 0.0
    for side in ("left", "bottom", "right", "top"):
        assert f"{side} " in reasons["page_min_drawing_margin"][0]

    # the old contract: the six pre-edit values, unchanged, and no hard finding
    assert {key: metrics[key] for key in OLD_KEYS} == BASE_OLD


def test_the_old_frame_metrics_are_not_restated_as_the_new_ones():
    """`page_min_module_gap` (frames) and `page_min_drawing_gap` (objects) differ."""
    _scene, page, checked = checked_scene()
    # reverse-computed from the page's own frames, not read back from the metric:
    # the frames sorted left-to-right have gaps 43 and 45, so the minimum is 43.
    frames = sorted((module.frame for module in page.modules), key=lambda box: box[0])
    frame_gaps = [right[0] - left[2] for left, right in zip(frames, frames[1:])]
    expected = min(frame_gaps)
    assert expected == 43.0, frame_gaps
    assert checked.soft_metrics["page_min_module_gap"] == expected
    assert checked.soft_metrics["page_min_drawing_gap"] != expected
    assert "not the frame gap" in checked.soft_reasons["page_min_drawing_gap"][0]


# ------------------------------- 2. the nearest pair is measured object to object


def test_the_nearest_pair_is_an_exact_object_distance_not_a_bounding_box():
    """The closest two objects, named, at the exact distance — reverse-computed.

    The hand-built page is chosen so the three candidate numbers are all different:
    the exact wire-to-row distance (80.62…), the two bounding boxes' gap (70) and the
    two frames' gap (50). The metric must be the first one, and the reason must name
    the pair, both objects and the number.
    """
    page, checked = two_island_check()
    exact = math.dist((250.0, 130.0), (320.0, 90.0))
    assert checked.soft_metrics["page_min_drawing_gap"] == pytest.approx(exact)
    assert checked.soft_metrics["page_min_module_gap"] == 50.0
    assert checked.soft_metrics["page_min_drawing_gap"] != pytest.approx(70.0)

    reason = checked.soft_reasons["page_min_drawing_gap"][0]
    assert "nearest island pair: a to b" in reason, reason
    assert "segments[0]" in reason and "texts[0] '10k'" in reason, reason
    assert "exact object-to-object distance" in reason, reason

    # independent brute force: group the primitives by hand, then measure every
    # cross-island pair with this file's own geometry (no engine distance helper).
    spec = t056._keepout_spec(("a", ["R1"]), ("b", ["R2"]))
    circuit = t056._keepout_circuit("R1", "R2")
    groups = _local_groups(page, spec, circuit)
    assert groups["a"] and groups["b"], groups
    objects = {obj["name"]: obj for obj in _objects(page, spec, circuit)}
    brute = min(
        (_exact_gap(objects[one], objects[other]), one, other)
        for one in groups["a"] for other in groups["b"]
    )
    assert brute[0] == pytest.approx(checked.soft_metrics["page_min_drawing_gap"])
    assert brute[1:] == ("segments[0]", "texts[0] '10k'")


# ------------------------------------- 3. the cross-island wire stays page-level


def test_a_cross_island_wire_is_page_level_and_still_sets_the_page_margin():
    """It is in no island's local bounds, named in the page-level list, and its own
    y = 30 is what the page drawing margin reports."""
    page, checked = two_island_check()
    metrics, reasons = checked.soft_metrics, checked.soft_reasons

    assert metrics["page_spatial_audit"] == 2.0
    page_level = [
        line for line in reasons["page_spatial_audit"] if line.startswith("page-level:")
    ]
    assert page_level == [
        "page-level: 1 object(s) that no single module frame holds whole: segments[1]"
    ], page_level

    # island bounds start at y = 60 (R1's tip) and stop at x = 250 (the L wire);
    # the cross wire at y = 30 would have shown up in both if it had been attributed.
    left, bottom, right, top = island_bounds(checked, "a")
    assert (left, bottom, right, top) == (60.0, 60.0, 250.0, 160.0)
    left_b, bottom_b, right_b, top_b = island_bounds(checked, "b")
    assert (left_b, bottom_b, right_b, top_b) == (320.0, 50.0, 470.0, 160.0)
    assert bottom > 30.0 and bottom_b > 30.0

    # …yet the page's own drawing extent does include it, so the page margin does.
    assert metrics["page_min_drawing_margin"] == 30.0
    assert "all 9 drawn object(s)" in reasons["page_min_drawing_margin"][0]
    assert "bottom 30" in reasons["page_min_drawing_margin"][0]
    assert "the bottom side is the smallest at 30 units" in (
        reasons["page_min_drawing_margin"][0]
    )
    # and the frames' own margin is a different, larger number
    assert metrics["page_min_frame_margin"] == 10.0


# ------------------------------- 4. nothing is silently dropped out of the audit


def test_an_out_of_frame_text_is_disclosed_and_the_hard_finding_stays():
    """A text row outside its frame is page-level *and* still a hard finding."""
    text = LayoutText(kind="value", text="10k", bbox=(190.0, 290.0, 270.0, 320.0),
                      part_id="R1", x=230.0, y=306.0)
    plan = t056._keepout_layout(("R1", 100.0, 100.0), texts=(text,))
    page = PageLayoutPlan(
        plan=plan,
        modules=[PageModule(id="main", parts=["R1"],
                            frame=(80.0, 40.0, 120.0, 160.0))],
        page_box=(-400.0, -400.0, 900.0, 900.0),
    )
    checked = readability.check_page(
        page, t056._keepout_circuit("R1"), t056._keepout_spec(("main", ["R1"])),
        t056.library(),
    )
    assert "geometry-outside-module-frames" in hard_kinds(checked), hard_kinds(checked)
    assert checked.soft_metrics["page_spatial_audit"] == 1.0
    page_level = [
        line for line in checked.soft_reasons["page_spatial_audit"]
        if line.startswith("page-level:")
    ]
    assert any("texts[0]" in line and "10k" in line for line in page_level), page_level
    assert any("no single module frame holds whole" in line for line in page_level)
    # the out-of-frame row is measured by the page margin, not quietly left out
    extent = (
        min(_extent(obj)[0] for obj in _objects(
            page, t056._keepout_spec(("main", ["R1"])), t056._keepout_circuit("R1"))),
        min(_extent(obj)[1] for obj in _objects(
            page, t056._keepout_spec(("main", ["R1"])), t056._keepout_circuit("R1"))),
        max(_extent(obj)[2] for obj in _objects(
            page, t056._keepout_spec(("main", ["R1"])), t056._keepout_circuit("R1"))),
        max(_extent(obj)[3] for obj in _objects(
            page, t056._keepout_spec(("main", ["R1"])), t056._keepout_circuit("R1"))),
    )
    assert extent[2] >= 270.0, "the out-of-frame row is part of the page drawing"
    expected = min(
        extent[0] - page.page_box[0], extent[1] - page.page_box[1],
        page.page_box[2] - extent[2], page.page_box[3] - extent[3],
    )
    assert checked.soft_metrics["page_min_drawing_margin"] == pytest.approx(expected)


def test_an_object_in_two_overlapping_frames_is_disclosed_as_ambiguous():
    """Two frames holding the same body: the audit says so, the gate still fires."""
    plan = t056._keepout_layout(("R1", 70.0, 110.0), ("R2", 280.0, 110.0))
    page = PageLayoutPlan(
        plan=plan,
        modules=[
            PageModule(id="a", parts=["R1"], frame=(10.0, 10.0, 300.0, 210.0)),
            PageModule(id="b", parts=["R2"], frame=(250.0, 10.0, 560.0, 210.0)),
        ],
        page_box=(0.0, 0.0, 600.0, 240.0),
    )
    checked = readability.check_page(
        page, t056._keepout_circuit("R1", "R2"),
        t056._keepout_spec(("a", ["R1"]), ("b", ["R2"])), t056.library(),
    )
    assert "module-frame-overlap" in hard_kinds(checked), hard_kinds(checked)
    assert checked.soft_metrics["page_spatial_audit"] == 1.0  # only R1 is unambiguous
    page_level = [
        line for line in checked.soft_reasons["page_spatial_audit"]
        if line.startswith("page-level:")
    ]
    assert any("more than one module frame holds whole" in line for line in page_level), (
        page_level
    )
    assert any("parts[R2]" in line for line in page_level), page_level


# --------------------------------------------- 5. the hard gates are unchanged


def test_the_hard_gates_still_decide_legality_and_the_audit_does_not():
    """Too close, off the page and on a keep-out: the same three kinds, and the new
    metrics are still measured (UNMEASURED is not used to hide a real value)."""
    _page, too_close = two_island_check(two_island_page(b_left=270.0))
    assert "module-frame-overlap" in hard_kinds(too_close), hard_kinds(too_close)
    assert too_close.soft_metrics["page_min_drawing_gap"] > 0.0

    _page, overflow = two_island_check(
        two_island_page(page_box=(0.0, 0.0, 400.0, 150.0))
    )
    assert "module-frame-overflow" in hard_kinds(overflow), hard_kinds(overflow)
    assert overflow.soft_metrics["page_min_frame_margin"] == pytest.approx(-160.0)
    assert overflow.soft_metrics["page_min_drawing_margin"] < 0.0

    _page, on_keepout = two_island_check(
        keepouts=((300.0, 20.0, 340.0, 45.0),)
    )
    assert "page-keepout-conflict" in hard_kinds(on_keepout), hard_kinds(on_keepout)
    assert on_keepout.soft_metrics["page_min_drawing_gap"] == pytest.approx(
        math.dist((250.0, 130.0), (320.0, 90.0))
    )


# ------------------------------------- 6. UNMEASURED is not a zero measurement


def test_one_island_has_no_drawing_gap_and_says_unmeasured_not_zero():
    plan = t056._keepout_layout(("R1", 100.0, 100.0))
    page = PageLayoutPlan(
        plan=plan,
        modules=[PageModule(id="main", parts=["R1"],
                            frame=(80.0, 40.0, 120.0, 160.0))],
        page_box=(-400.0, -400.0, 900.0, 900.0),
    )
    checked = readability.check_page(
        page, t056._keepout_circuit("R1"), t056._keepout_spec(("main", ["R1"])),
        t056.library(),
    )
    assert checked.soft_metrics["page_spatial_audit"] == 1.0
    assert checked.soft_metrics["page_min_drawing_gap"] == UNMEASURED
    reason = checked.soft_reasons["page_min_drawing_gap"][0]
    assert reason.startswith("no pair of islands has a measurable local drawing"), reason
    assert "UNMEASURED (not 0)" in reason, reason
    assert "0 units apart" not in reason
    # a single island still has a frame margin and a drawing extent
    assert checked.soft_metrics["page_min_frame_margin"] == pytest.approx(440.0)
    assert checked.soft_metrics["page_min_drawing_margin"] == pytest.approx(450.0)


def test_without_a_page_box_the_page_side_numbers_are_unmeasured():
    _page, checked = two_island_check(two_island_page(page_box=None))
    for key in (
        "page_min_frame_margin", "page_min_drawing_margin",
        "page_frame_utilization", "page_drawing_utilization",
    ):
        assert checked.soft_metrics[key] == UNMEASURED, key
        assert "no page box" in checked.soft_reasons[key][0], checked.soft_reasons[key]
    # the island audit itself needs no page box
    assert checked.soft_metrics["page_spatial_audit"] == 2.0
    assert checked.soft_metrics["page_min_drawing_gap"] > 0.0


def test_a_page_with_no_module_frame_reports_unmeasured_not_a_measured_empty():
    plan = t056._keepout_layout(("R1", 100.0, 100.0))
    page = PageLayoutPlan(plan=plan, modules=[], page_box=(0.0, 0.0, 600.0, 240.0))
    checked = readability.check_page(
        page, t056._keepout_circuit("R1"), t056._keepout_spec(), t056.library(),
    )
    assert checked.soft_metrics["page_spatial_audit"] == 0.0
    assert checked.soft_metrics["page_min_frame_margin"] == UNMEASURED
    assert checked.soft_metrics["page_frame_utilization"] == UNMEASURED
    assert "no module frame" in checked.soft_reasons["page_min_frame_margin"][0]
    assert "no module frame" in checked.soft_reasons["page_frame_utilization"][0]
    assert checked.soft_metrics["page_min_drawing_gap"] == UNMEASURED
    # the drawing side is still measurable: the object exists and the box is known
    assert checked.soft_metrics["page_min_drawing_margin"] > 0.0


# ------------------------------------------------------- 7. same input, same audit


def test_the_same_page_audits_identically_twice():
    for number in (BASE_SCENE, 7):
        scene, page, first = checked_scene(number)
        second = readability.check_page(
            page, scene.circuit, scene.presentation, t056.library(),
            keepouts=scene.budget.keepouts, module_gap=scene.budget.module_gap,
        )
        assert {key: first.soft_metrics[key] for key in NEW_KEYS} == {
            key: second.soft_metrics[key] for key in NEW_KEYS
        }
        for key in NEW_KEYS:
            assert first.soft_reasons[key] == second.soft_reasons[key]
        assert hard_kinds(first) == hard_kinds(second)

    page, first = two_island_check()
    _page, second = two_island_check(page)
    assert {key: first.soft_metrics[key] for key in NEW_KEYS} == {
        key: second.soft_metrics[key] for key in NEW_KEYS
    }


def test_draw_compile_exposes_the_same_audit_in_json_and_the_page_document(tmp_path):
    """The numbers reach callers; they are not trapped inside `check_page`."""
    circuit, presentation = write_specs(tmp_path)
    out = tmp_path / "compiled"
    report = tmp_path / "compile.json"
    code = cli.main([
        "draw", "compile", "--circuit", str(circuit),
        "--presentation", str(presentation), "--profiles", str(LIBRARY),
        "--page-box", PAGE_BOX, "--out", str(out), "--json", str(report),
    ])

    assert code == 0
    payload = json.loads(report.read_text(encoding="utf-8"))
    assert payload["pages"], payload
    metrics = payload["pages"][0]["metrics"]
    assert set(NEW_KEYS) <= set(metrics)
    candidates = sorted(out.glob("cand*.page.json"))
    assert candidates
    page = PageLayoutPlan.load(candidates[0])
    for key in NEW_KEYS:
        assert page.page_evidence.soft_metrics[key] == metrics[key]
    assert page.page_evidence.soft_reasons["page_spatial_audit"]


# --------------------------------------- 8. the 700AN refusal is not re-anchored

def test_the_former_main_path_scene_is_refused_by_name_before_any_audit():
    """Negative control 1: the cross-island conductor is still refused by name.

    Scene 3 is the document these tests used to audit.  700AN made it illegal
    *before geometry*; the two marked edges are named one failure each, there is
    no candidate to audit, and the failure says what the rule is.  A re-anchor
    that accepted this document — or silently dropped the failure — would turn
    this red.
    """
    result = t056.compile_scene(t056.scenes()[3])
    assert result.pages == []
    assert result.ranked == []
    assert result.rejected == []
    assert [(item.category, item.subject) for item in result.failures] == [
        ("presentation-poor", "presentationSpec.flow[pwr->rc]"),
        ("presentation-poor", "presentationSpec.flow[rc->div]"),
    ], result.render_failures()
    assert all("跨岛 0 导线" in item.detail for item in result.failures)


def test_a_drawn_cross_island_wire_is_still_named_and_still_measured():
    """Negative control 2: the checker half was not weakened either.

    The hand-built page draws one conductor from island a into island b.  The
    audit still measures both islands and the page margin (so the spatial side is
    not skipped when a wire exists), and that conductor is still a **named hard
    violation** — never tolerated because the compiled scene no longer carries
    one.
    """
    _page, checked = two_island_check()
    assert readability.KIND_CROSS_MODULE_WIRE in hard_kinds(checked), hard_kinds(checked)
    assert checked.soft_metrics["page_spatial_audit"] == 2.0
    assert checked.soft_metrics["page_min_drawing_margin"] == 30.0
    # ... and the old key still measures it: the crossing run is x 250 -> 320,
    # i.e. 70 units, so "0 on the legal scene" is a property of the scene, not a
    # metric that stopped counting conductors.
    assert checked.soft_metrics["page_cross_module_wire_length"] == 70.0
    assert checked.soft_metrics["page_min_module_gap"] == 50.0
