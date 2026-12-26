"""Unnamed-wire collinear merge verification (ruling A / pit 32, AA6-WIREV).

Internal plan wires land unnamed (``purpose == ""`` -> ``wire_carries_its_name``
is False).  The host merges two touching collinear plan wires into one longer
primitive (pit 32), so the planned joint is an interior point of the merged
page segment rather than a vertex.  ``_wire_problems`` must accept that joint
when real page copper overlaps a collinear leg of the plan over a positive
length — and still refuse perpendicular crossings, point-only touches,
foreign-named segments, and missing copper.  Self-contained: no bridge, no
daemon, no external fixture directories.
"""

from __future__ import annotations

import types

from boardwise.core.changeplan import PlanDrawWire
from boardwise.engines import drawapply


def _wire(net, points, purpose=""):
    return PlanDrawWire(net=net, points=[tuple(p) for p in points], purpose=purpose)


def _plan(*wires):
    return types.SimpleNamespace(
        change=types.SimpleNamespace(draw_wires=list(wires), draw_flags=[])
    )


def _geometry(segments):
    """`segments` is a sequence of `(flat_xy_list, net_name)` page primitives."""
    return {
        "components": [],
        "wires": [
            {"primitiveId": f"w-{index}", "state": {"Line": list(coords), "Net": net}}
            for index, (coords, net) in enumerate(segments)
        ],
        "netlabels": [],
    }


def _has_spot_vertex_error(problems, x, y):
    needle = f"no wire vertex at ({x:g}, {y:g})"
    return any(needle in problem for problem in problems)


def test_two_collinear_unnamed_wires_merged_into_one_page_segment_passes():
    w1 = _wire("SIG", [(260, 485), (300, 485)])
    w2 = _wire("SIG", [(315, 485), (300, 485)])
    assert not drawapply.wire_carries_its_name(w1)
    assert not drawapply.wire_carries_its_name(w2)
    plan = _plan(w1, w2)
    geometry = _geometry([([260, 485, 315, 485], "")])
    # (300, 485) is interior to the merged segment, not one of its endpoints.
    assert drawapply._wire_problems(plan, geometry) == []


def test_real_host_merged_unnamed_segments_are_accepted_on_mirrored_shape():
    # Same shape as DEV-02 CAN_RX / STB_S: an elbow wire plus a collinear stub
    # meeting at (700, 565); the host merges the horizontal part across the
    # bend point into (655, 565)-(715, 565) while the vertical leg stays whole.
    plan = _plan(
        _wire("STB_S", [(655, 495), (655, 565), (700, 565)]),
        _wire("STB_S", [(715, 565), (700, 565)]),
    )
    geometry = _geometry(
        [([655, 495, 655, 565], ""), ([655, 565, 715, 565], "")]
    )
    problems = drawapply._wire_problems(plan, geometry)
    assert not any("no wire vertex" in p for p in problems), problems
    assert not any("a segment did not land" in p for p in problems), problems
    assert problems == []


def test_perpendicular_crossing_at_spot_is_still_refused():
    plan = _plan(
        _wire("SIG", [(260, 485), (300, 485)]),
        _wire("SIG", [(315, 485), (300, 485)]),
    )
    # Pure perpendicular wire through (300, 485): nothing of the plan landed.
    pure_cross = _geometry([([300, 465, 300, 505], "")])
    problems_a = drawapply._wire_problems(plan, pure_cross)
    assert problems_a
    assert any(
        "no wire vertex" in p and "(300, 485)" in p for p in problems_a
    ), problems_a

    # Even with real horizontal copper making the net attributable, a
    # perpendicular crossing at (300, 485) is not collinear landing copper.
    with_stub = _geometry(
        [([260, 485, 290, 485], ""), ([300, 465, 300, 505], "")]
    )
    problems_b = drawapply._wire_problems(plan, with_stub)
    assert _has_spot_vertex_error(problems_b, 300, 485), problems_b


def test_zero_overlap_collinear_touch_is_still_refused():
    # The touching page segment starts at x=300.004, so its axial overlap with
    # the planned leg 260..300 is 300 - 300.004 = -0.004 (zero overlap).  It
    # still passes _near_polyline (0.01 rounding: 300.004 -> 300.0), while
    # (300, 485) itself is NOT an endpoint of that page primitive — so the
    # test isolates the interior-point merge branch from `spot in have`.
    # The extra (260,485)-(290,485) stub keeps `attributed` True so the vertex
    # diagnostic names (300, 485).
    plan = _plan(_wire("SIG", [(260, 485), (300, 485)]))
    touching = _geometry(
        [([260, 485, 290, 485], ""), ([300.004, 485, 350, 485], "")]
    )
    problems = drawapply._wire_problems(plan, touching)
    assert _has_spot_vertex_error(problems, 300, 485), problems

    # Positive-overlap control on the exact same fixture: shifting the second
    # segment start to 299.9 gives 0.1 (> PAGE_POINT_PRECISION) of overlap and
    # (300, 485) still is not a page vertex — now the merge branch proves it.
    overlapping = _geometry(
        [([260, 485, 290, 485], ""), ([299.9, 485, 350, 485], "")]
    )
    assert not _has_spot_vertex_error(
        drawapply._wire_problems(plan, overlapping), 300, 485
    )


def test_foreign_named_segment_never_proves_unnamed_wire():
    plan = _plan(
        _wire("SIG", [(260, 485), (300, 485)]),
        _wire("SIG", [(315, 485), (300, 485)]),
    )
    foreign = _geometry([([260, 485, 315, 485], "FOREIGN_NET")])
    problems = drawapply._wire_problems(plan, foreign)
    assert _has_spot_vertex_error(problems, 300, 485), problems

    # Same geometry carrying this wire's own net name is allowed (seg_net == net).
    same_net = _geometry([([260, 485, 315, 485], "SIG")])
    assert drawapply._wire_problems(plan, same_net) == []


def test_missing_copper_and_named_branch_unchanged():
    unnamed_plan = _plan(_wire("SIG", [(260, 485), (300, 485)]))
    empty_page = _geometry([])
    empty_problems = drawapply._wire_problems(unnamed_plan, empty_page)
    assert empty_problems
    assert any("no wire vertex" in p for p in empty_problems)
    assert any("a segment did not land" in p for p in empty_problems)

    # Named label wire (purpose carries a LABEL_WIRE_PURPOSES marker).
    named_wire = _wire("LBL_NET", [(100, 200), (150, 200)], purpose="name stub")
    assert drawapply.wire_carries_its_name(named_wire)
    assert drawapply._wire_problems(
        _plan(named_wire), _geometry([([100, 200, 150, 200], "LBL_NET")])
    ) == []
    # Named 534A branch still accepts a same-net merged collinear extension.
    assert drawapply._wire_problems(
        _plan(named_wire), _geometry([([100, 200, 180, 200], "LBL_NET")])
    ) == []
    # Named wire on unnamed page copper is still refused by name + length,
    # identical to before the unnamed exemption was added.
    named_refused = drawapply._wire_problems(
        _plan(named_wire), _geometry([([100, 200, 180, 200], "")])
    )
    assert named_refused == [
        "net LBL_NET: no wire vertex at (100, 200) on the page, but the plan draws a wire reaching it",
        "net LBL_NET: no wire vertex at (150, 200) on the page, but the plan draws a wire reaching it",
        "net LBL_NET: the plan draws 50 units of wire and the page holds 0 — a segment did not land",
    ]
