"""Tests for the guarded agent-adjusted layout planner in agentadjusted.py."""
from __future__ import annotations

from dataclasses import replace

import pytest

from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.layoutplan import LayoutPlan, label_wire_indices
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPin, SymbolProfile, flag_glyph_box
from boardwise.engines import drawapply, readability
from boardwise.engines.agentadjusted import (
    AGENT_LAYOUT_SCHEMA,
    AgentAdjustedLayoutError,
    plan_agent_adjusted_layout,
)


def _profiles() -> dict[str, SymbolProfile]:
    r = SymbolProfile(
        symbol_ref="R_TEST", title="R", body=(-10.0, -5.0, 10.0, 5.0),
        pins=[
            SymbolPin(number="1", tip=(-20.0, 0.0), direction="left", length=10.0),
            SymbolPin(number="2", tip=(20.0, 0.0), direction="right", length=10.0),
        ],
    )
    u = SymbolProfile(
        symbol_ref="U_DENSE", title="U", body=(-10.0, -15.0, 10.0, 15.0),
        pins=[
            SymbolPin(number="1", tip=(-20.0, 10.0), direction="left", length=10.0),
            SymbolPin(number="2", tip=(-20.0, 0.0), direction="left", length=10.0),
            SymbolPin(number="3", tip=(20.0, 0.0), direction="right", length=10.0),
        ],
    )
    gnd = SymbolProfile(
        symbol_ref="PWR-GND", title="GND flag", body=(-10.0, 9.5, 10.0, 19.5), pins=[],
    )
    pwr = SymbolProfile(
        symbol_ref="PWR-5V_OUT", title="5V flag", body=(-5.0, 0.0, 5.0, 10.0), pins=[],
    )
    return {p.symbol_ref: p for p in (r, u, gnd, pwr)}


def _circuit() -> CircuitSpec:
    return CircuitSpec(
        parts=[
            SpecPart(id="R1", symbol_ref="R_TEST", value="10k", lcsc="C1001"),
            SpecPart(id="R2", symbol_ref="R_TEST", value="10k", lcsc="C1001"),
            SpecPart(id="U1", symbol_ref="U_DENSE", value="IC", lcsc="C2002"),
        ],
        nets=[
            SpecNet(id="SIG", cls="signal", members=["R1.2", "R2.1"]),
            SpecNet(id="GND", cls="gnd", members=["R2.2", "U1.1", "U1.2"]),
            SpecNet(id="5V_OUT", cls="power", members=["U1.3"]),
        ],
    )


def _proposal(positions: dict[str, tuple[float, float]] | None = None) -> dict:
    base = {"R1": (100, 300), "R2": (320, 300), "U1": (520, 300)}
    if positions:
        base.update(positions)
    return {
        "schema": AGENT_LAYOUT_SCHEMA,
        "parts": [
            {"partId": pid, "x": xy[0], "y": xy[1]}
            for pid, xy in sorted(base.items())
        ],
    }


def _segments_cross(a, b) -> bool:
    def on_seg(p, s):
        (x1, y1), (x2, y2) = s
        if abs(x1 - x2) < 1e-6 and abs(p[0] - x1) < 1e-6:
            return min(y1, y2) - 1e-6 <= p[1] <= max(y1, y2) + 1e-6
        if abs(y1 - y2) < 1e-6 and abs(p[1] - y1) < 1e-6:
            return min(x1, x2) - 1e-6 <= p[0] <= max(x1, x2) + 1e-6
        return False

    sa = list(zip(a.points, a.points[1:]))
    sb = list(zip(b.points, b.points[1:]))
    for p1, p2 in sa:
        for q1, q2 in sb:
            for p in (p1, p2):
                if on_seg(p, (q1, q2)):
                    return True
            for q in (q1, q2):
                if on_seg(q, (p1, p2)):
                    return True
            if (p1[0] - p2[0]) * (q1[1] - q2[1]) - (p1[1] - p2[1]) * (q1[0] - q2[0]) != 0:
                def side(a1, a2, b1):
                    return (a2[0] - a1[0]) * (b1[1] - a1[1]) - (a2[1] - a1[1]) * (b1[0] - a1[0])
                s1, s2 = side(p1, p2, q1), side(p1, p2, q2)
                t1, t2 = side(q1, q2, p1), side(q1, q2, p2)
                if s1 * s2 < -1e-9 and t1 * t2 < -1e-9:
                    return True
    return False


def _assert_no_cross_net_touch(layout: LayoutPlan) -> None:
    segs = list(layout.segments)
    for i, left in enumerate(segs):
        for right in segs[i + 1:]:
            if left.net == right.net:
                continue
            assert not _segments_cross(left, right), (
                f"segments of {left.net!r} and {right.net!r} intersect: "
                f"{left.points} vs {right.points}"
            )


def test_schema_validation_rejects_bad_proposals():
    cs, ps, book = _circuit(), _presentation(), _profiles()
    bad = []
    p = _proposal(); p["schema"] = "wrong/1"; bad.append(p)
    p = _proposal(); p["unknownKey"] = 1; bad.append(p)
    p = _proposal(); p["parts"] = p["parts"][:-1]; bad.append(p)
    p = _proposal(); p["parts"].append(dict(p["parts"][0])); bad.append(p)
    p = _proposal(); p["parts"].append({"partId": "R99", "x": 700, "y": 300}); bad.append(p)
    p = _proposal(); p["parts"][0]["x"] = 103; bad.append(p)
    p = _proposal(); p["parts"][0]["rotation"] = 45; bad.append(p)
    p = _proposal(); p["parts"][0]["mirror"] = "yes"; bad.append(p)
    p = _proposal(); p["railMode"] = "bus"; bad.append(p)
    p = _proposal(); p["netPolicies"] = {"NO_SUCH_NET": "copper"}; bad.append(p)
    p = _proposal(); p["netPolicies"] = {"SIG": "wire"}; bad.append(p)
    for item in bad:
        with pytest.raises(AgentAdjustedLayoutError):
            plan_agent_adjusted_layout(item, cs, ps, book)


def _presentation() -> PresentationSpec:
    return PresentationSpec()


def test_rail_net_label_policy_is_refused():
    cs, ps, book = _circuit(), _presentation(), _profiles()
    for rail in ("GND", "5V_OUT"):
        prop = _proposal()
        prop["netPolicies"] = {rail: "label"}
        with pytest.raises(AgentAdjustedLayoutError):
            plan_agent_adjusted_layout(prop, cs, ps, book)


def test_signal_and_rail_layout_passes_readability_and_module_plan(tmp_path):
    from boardwise.engines.drawcompiler import GATE_HARD_KINDS as _GATE_HARD_KINDS
    cs, ps, book = _circuit(), _presentation(), _profiles()
    res = plan_agent_adjusted_layout(
        _proposal(), cs, ps, book, page_box=(0, 0, 800, 600),
    )
    assert res.ok, (res.refusal_reason, res.problems)
    layout = res.layout
    assert layout.route == "agent-adjusted"
    assert "provenanceSha256" not in layout.to_jsonable()
    assert layout.evidence.verdict == "pass"
    chk = readability.check(layout, cs, ps, book, page_box=(0, 0, 800, 600))
    assert [v for v in (chk.hard_violations) if v.kind in _GATE_HARD_KINDS] == []
    assert drawapply.net_name_problems(layout) == []
    plan = drawapply.module_plan(
        layout, cs, ps, book, label_stubs=True, page_box=(0, 0, 800, 600),
    )
    assert plan.change.kind == "draw-module"
    flag_nets = {f.net for f in plan.change.draw_flags}
    assert "GND" in flag_nets and "5V_OUT" in flag_nets
    assert "GND" not in drawapply.label_wire_nets(plan)
    assert "5V_OUT" not in drawapply.label_wire_nets(plan)
    for w in plan.change.draw_wires:
        assert not drawapply.wire_carries_its_name(w)
    out = tmp_path / "layout.json"
    layout.dump(out)
    loaded = LayoutPlan.load(out)
    assert loaded.route == "agent-adjusted"
    assert loaded.geometry_sha256() == layout.geometry_sha256()
    res2 = plan_agent_adjusted_layout(
        _proposal(), cs, ps, book, page_box=(0, 0, 800, 600),
    )
    assert res2.ok and res2.layout.geometry_sha256() == layout.geometry_sha256()


def test_label_policy_signal_gets_carrier_wire_and_merges_name():
    from boardwise.engines.drawcompiler import GATE_HARD_KINDS as _GATE_HARD_KINDS
    cs = _circuit()
    cs.nets[0].members = ["R1.2", "R2.1"]
    book = _profiles()
    prop = _proposal()
    prop["netPolicies"] = {"SIG": "label"}
    for text_placement in ("", "native-attr"):
        ps = replace(_presentation(), text_placement=text_placement)
        res = plan_agent_adjusted_layout(
            prop, cs, ps, book, page_box=(0, 0, 800, 600),
        )
        assert res.ok, (text_placement, res.refusal_reason, res.problems)
        layout = res.layout
        assert label_wire_indices(layout)
        plan = drawapply.module_plan(
            layout, cs, ps, book, label_stubs=True, page_box=(0, 0, 800, 600),
        )
        carriers = [
            w for w in plan.change.draw_wires
            if w.net == "SIG" and drawapply.wire_carries_its_name(w)
        ]
        assert carriers, (text_placement, plan.change.draw_wires)
        assert "SIG" in drawapply.label_wire_nets(plan)
        assert "GND" not in drawapply.label_wire_nets(plan)
        assert [v for v in (readability.check(layout, cs, ps, book, page_box=(0, 0, 800, 600)).hard_violations) if v.kind in _GATE_HARD_KINDS] == []


def test_dense_pin_rail_uses_flag_and_never_netlabel():
    cs = CircuitSpec(
        parts=[
            SpecPart(id="U1", symbol_ref="U_DENSE", value="IC", lcsc="C2002"),
            SpecPart(id="R1", symbol_ref="R_TEST", value="1k", lcsc="C1001"),
        ],
        nets=[
            SpecNet(id="GND", cls="gnd", members=["U1.1", "U1.2"]),
            SpecNet(id="SIG", cls="signal", members=["U1.3", "R1.2"]),
        ],
    )
    ps, book = _presentation(), _profiles()
    prop = _proposal({"U1": (300, 300), "R1": (380, 310)})
    prop["parts"] = [p for p in prop["parts"] if p["partId"] in ("U1", "R1")]
    prop["railMode"] = "pin-flags"
    res = plan_agent_adjusted_layout(prop, cs, ps, book, page_box=(0, 0, 800, 600))
    assert res.ok, (res.refusal_reason, res.problems)
    layout = res.layout
    gnd_flags = [s for s in layout.power_symbols if s.net == "GND"]
    assert len(gnd_flags) >= 2
    glyphs = [flag_glyph_box(book[s.symbol_ref], rotation=s.rotation, anchor=(s.x, s.y)) for s in gnd_flags]
    for i, ga in enumerate(glyphs):
        for gb in glyphs[i + 1:]:
            overlap_w = min(ga[2], gb[2]) - max(ga[0], gb[0])
            overlap_h = min(ga[3], gb[3]) - max(ga[1], gb[1])
            assert not (overlap_w > 1e-6 and overlap_h > 1e-6), (ga, gb)
    carriers = label_wire_indices(layout)
    assert all(i not in carriers for i, s in enumerate(layout.segments) if s.net == "GND")
    assert not [l for l in layout.labels if l.net == "GND"]
    plan = drawapply.module_plan(layout, cs, ps, book, label_stubs=True, page_box=(0, 0, 800, 600))
    assert "GND" not in drawapply.label_wire_nets(plan)
    assert sum(1 for f in plan.change.draw_flags if f.net == "GND") >= 2


def test_local_placement_adjustment_is_recorded_and_bounded():
    cs = CircuitSpec(
        parts=[
            SpecPart(id="R1", symbol_ref="R_TEST", value="10k", lcsc="C1001"),
            SpecPart(id="R2", symbol_ref="R_TEST", value="10k", lcsc="C1001"),
        ],
        nets=[SpecNet(id="SIG", cls="signal", members=["R1.2", "R2.1"])],
    )
    ps, book = _presentation(), _profiles()
    prop = {
        "schema": AGENT_LAYOUT_SCHEMA,
        "parts": [
            {"partId": "R1", "x": 200, "y": 300},
            {"partId": "R2", "x": 210, "y": 300},
        ],
    }
    res = plan_agent_adjusted_layout(prop, cs, ps, book, search_radius=80, page_box=(0, 0, 800, 600))
    assert res.ok, (res.refusal_reason, res.problems)
    assert res.adjustments
    assert any("R2" in a or "R1" in a for a in res.adjustments)
    placed = {p.part_id: (p.x, p.y) for p in res.layout.parts}
    assert placed["R1"] != (200, 300) or placed["R2"] != (210, 300)

    res0 = plan_agent_adjusted_layout(prop, cs, ps, book, search_radius=0, page_box=(0, 0, 800, 600))
    assert res0.ok is True
    assert res0.refusal_reason != "unsat_placement"
    assert res0.layout is not None


def test_walled_or_foreign_short_route_never_drawn():
    cs = CircuitSpec(
        parts=[
            SpecPart(id="R1", symbol_ref="R_TEST", value="1k", lcsc="C1"),
            SpecPart(id="R2", symbol_ref="R_TEST", value="1k", lcsc="C1"),
            SpecPart(id="R3", symbol_ref="R_TEST", value="1k", lcsc="C1"),
            SpecPart(id="R4", symbol_ref="R_TEST", value="1k", lcsc="C1"),
        ],
        nets=[
            SpecNet(id="NET_A", cls="signal", members=["R1.1", "R2.2"]),
            SpecNet(id="NET_B", cls="signal", members=["R3.1", "R4.1"]),
        ],
    )
    ps, book = _presentation(), _profiles()
    prop = {
        "schema": AGENT_LAYOUT_SCHEMA,
        "parts": [
            {"partId": "R1", "x": 130, "y": 300},
            {"partId": "R2", "x": 670, "y": 300},
            {"partId": "R3", "x": 420, "y": 150},
            {"partId": "R4", "x": 420, "y": 450},
        ],
    }
    keepouts = [(0.0, 0.0, 110.0, 600.0), (690.0, 0.0, 800.0, 600.0)]
    res = plan_agent_adjusted_layout(
        prop, cs, ps, book, page_box=(0, 0, 800, 600), keepouts=keepouts, search_radius=0,
    )
    if res.layout is not None:
        _assert_no_cross_net_touch(res.layout)
    assert res.ok is False
    assert res.problems

    open_cs = CircuitSpec(
        parts=cs.parts,
        nets=[
            SpecNet(id="NET_A", cls="signal", members=["R1.2", "R2.1"]),
            SpecNet(id="NET_B", cls="signal", members=["R3.2", "R4.1"]),
        ],
    )
    open_prop = _proposal({"R1": (100, 200), "R2": (500, 200), "R3": (100, 380), "R4": (500, 380)})
    open_prop["parts"] = [p for p in open_prop["parts"] if p["partId"] != "U1"]
    open_res = plan_agent_adjusted_layout(
        open_prop, open_cs, ps, book, page_box=(0, 0, 800, 600), search_radius=0,
    )
    assert open_res.ok, (open_res.refusal_reason, open_res.problems)
    _assert_no_cross_net_touch(open_res.layout)


def test_crossing_router_polyline_never_lands_as_short(monkeypatch):
    import boardwise.engines.agentadjusted as aa

    cs = CircuitSpec(
        parts=[
            SpecPart(id="R1", symbol_ref="R_TEST", value="1k", lcsc="C1"),
            SpecPart(id="R2", symbol_ref="R_TEST", value="1k", lcsc="C1"),
            SpecPart(id="R3", symbol_ref="R_TEST", value="1k", lcsc="C1"),
            SpecPart(id="R4", symbol_ref="R_TEST", value="1k", lcsc="C1"),
        ],
        nets=[
            SpecNet(id="NET_A", cls="signal", members=["R1.2", "R2.1"]),
            SpecNet(id="NET_B", cls="signal", members=["R3.2", "R4.1"]),
        ],
    )
    ps, book = _presentation(), _profiles()
    # Positions so NET_A and NET_B horizontal channels are interleaved;
    # fake router ignores foreign wires (as real router crosses field.edges at cost 120).
    prop = {
        "schema": AGENT_LAYOUT_SCHEMA,
        "parts": [
            {"partId": "R1", "x": 100, "y": 200},
            {"partId": "R2", "x": 300, "y": 200},
            {"partId": "R3", "x": 100, "y": 400},
            {"partId": "R4", "x": 300, "y": 400},
        ],
    }

    def fake_l_route(anchor, target, field, *, grid=5.0, bounds=None):
        ax, ay = float(anchor[0]), float(anchor[1])
        tx, ty = float(target[0]), float(target[1])
        if ax == tx or ay == ty:
            return [(ax, ay), (tx, ty)]
        return [(ax, ay), (tx, ay), (tx, ty)]

    monkeypatch.setattr(aa._al_ac, "route_orthogonal", fake_l_route)
    res = plan_agent_adjusted_layout(prop, cs, ps, book, page_box=(0, 0, 800, 600), search_radius=0)
    if res.layout is not None:
        _assert_no_cross_net_touch(res.layout)
    # NET_A horizontal y=200 and NET_B vertical/horizontal crossing must be caught by post-check.
    assert not res.ok or all(
        not _segments_cross(s1, s2)
        for i, s1 in enumerate(res.layout.segments)
        for s2 in res.layout.segments[i + 1:]
        if s1.net != s2.net
    )


def _label_test_ctx(
    pins, nets, *, body=(60.0, 80.0, 90.0, 120.0), inner_x=90.0, u_out=(1.0, 0.0),
    keepouts=(), foreign_segments=(), page_box=(0.0, 0.0, 1170.0, 825.0),
):
    import boardwise.engines.agentadjusted as aa

    ctx = aa._AlContext(_circuit(), _presentation(), _profiles(), page_box, list(keepouts), None)
    nums = {key.partition(".")[1]: tip for key, tip in pins.items()}
    ctx.part_geoms = [{
        "part_id": "U1", "body": body, "pins": nums,
        "out_dir": {num: u_out for num in nums},
    }]
    ctx.all_pin_tips = dict(pins)
    ctx.expected_net_of = dict(nets)
    ctx.pin_lines = [(tip, (inner_x, tip[1])) for tip in pins.values()]
    for fnet, points in foreign_segments:
        ctx.segments.append(aa._AlLayoutSegment(net=fnet, points=[tuple(p) for p in points]))
    return ctx


def _has_pure_interior_cross(pts, fpts) -> bool:
    import boardwise.engines.agentadjusted as aa

    for a, b in zip(pts, pts[1:]):
        for c, d in zip(fpts, fpts[1:]):
            if aa._al_seg_intersect(a, b, c, d) and not (
                aa._al_on_seg(a, c, d) or aa._al_on_seg(b, c, d)
                or aa._al_on_seg(c, a, b) or aa._al_on_seg(d, a, b)
            ):
                return True
    return False


def _assert_label_stub_safe(ctx, seg, net) -> None:
    import boardwise.engines.agentadjusted as aa

    assert seg.net == net
    assert ctx.segment_problems(net, seg.points) == []
    edges = list(zip(seg.points, seg.points[1:]))
    for a, b in edges:
        for pk, tip in ctx.all_pin_tips.items():
            if ctx.expected_net_of.get(pk) != net:
                assert not aa._al_on_seg(tip, a, b), f"stub touches foreign pin {pk} at {tip}"
    for other in ctx.segments:
        if other.net == net:
            continue
        for a, b in edges:
            for c, d in zip(other.points, other.points[1:]):
                if aa._al_seg_intersect(a, b, c, d):
                    # Any shared endpoint/T-join/L-join/collinear overlap puts an endpoint on the other segment.
                    assert not (
                        aa._al_on_seg(a, c, d) or aa._al_on_seg(b, c, d)
                        or aa._al_on_seg(c, a, b) or aa._al_on_seg(d, a, b)
                    ), f"unsafe non-crossing contact between {seg.points} and {other.points}"


def test_label_stub_pure_interior_crossing_is_allowed_without_junction():
    import boardwise.engines.agentadjusted as aa

    fseg_pts = [(130.0, 0.0), (130.0, 300.0)]
    ctx = _label_test_ctx(
        {"U1.1": (100.0, 100.0)}, {"U1.1": "SIG_ONE"},
        body=(50.0, 40.0, 85.0, 160.0), inner_x=85.0,
        foreign_segments=[("FOREIGN_W", fseg_pts)],
    )
    foreign_seg = ctx.segments[0]
    ok, probs = aa._al_place_labels_for_net(ctx, "SIG_ONE", "", 0)
    assert ok, probs
    new_segs = [s for s in ctx.segments if s.net == "SIG_ONE"]
    assert new_segs
    for seg in new_segs:
        _assert_label_stub_safe(ctx, seg, "SIG_ONE")
    assert any(_has_pure_interior_cross(s.points, fseg_pts) for s in new_segs)
    assert foreign_seg.net == "FOREIGN_W" and list(foreign_seg.points) == fseg_pts
    assert len(ctx.labels) == 1 and ctx.labels[0].net == "SIG_ONE"
    assert aa._al_on_polyline((ctx.labels[0].x, ctx.labels[0].y), new_segs[0].points)
    # Pure cross-net crossing must not create a junction or merge nets.
    assert aa._al_compute_junctions(ctx) == []


def test_label_stub_dense_10pitch_column_fans_out_outward_without_touching_neighbors():
    import boardwise.engines.agentadjusted as aa

    ys = [535.0, 545.0, 555.0, 565.0, 575.0]
    pins = {f"U1.{i + 1}": (475.0, y) for i, y in enumerate(ys)}
    nets = {"U1.1": "N1", "U1.2": "N2", "U1.3": "SIG_Z", "U1.4": "N4", "U1.5": "N5"}
    ctx = _label_test_ctx(
        pins, nets, body=(440.0, 515.0, 465.0, 595.0), inner_x=465.0,
        keepouts=[(490.0, 550.0, 520.0, 560.0)],
        foreign_segments=[
            ("N2", [(475.0, 545.0), (485.0, 545.0)]),
            ("N4", [(475.0, 565.0), (485.0, 565.0)]),
        ],
    )
    # Z fanout is forbidden: stubs must be straight u_out or u_out-first-leg L (len 2 or 3), never Z.
    ok, probs = aa._al_place_labels_for_net(ctx, "SIG_Z", "", 0)
    assert ok, probs
    new_segs = [s for s in ctx.segments if s.net == "SIG_Z"]
    assert len(new_segs) == 1
    pts = new_segs[0].points
    assert len(pts) in (2, 3), f"expected straight or u_out-L stub without Z, got {pts}"
    (x0, y0), (x1, y1) = pts[0], pts[1]
    assert (x0, y0) == (475.0, 555.0) and abs(y1 - y0) < 1e-6 and x1 > x0
    _assert_label_stub_safe(ctx, new_segs[0], "SIG_Z")
    # Every generated candidate leaves along u_out (horizontal), never along the pin-row column.
    cands = aa._al_label_candidates("SIG_Z", (475.0, 555.0), (1.0, 0.0), "")
    assert cands
    assert all(len(cpts) <= 3 for cpts, _e, _b in cands)
    for cpts, _end, _box in cands:
        assert abs(cpts[1][1] - cpts[0][1]) < 1e-6, f"candidate leaves along pin row: {cpts}"
    vcands = aa._al_label_candidates("SIG_Z", (475.0, 555.0), (0.0, 1.0), "")
    zcands = [item for item in vcands if len(item[0]) >= 3]
    assert zcands
    for cpts, _end, _box in zcands:
        assert abs(cpts[1][0] - cpts[0][0]) < 1e-6 and cpts[1][1] > cpts[0][1], f"must leave along u_out: {cpts}"


@pytest.mark.parametrize(
    "case",
    [
        "t_join_on_foreign_interior", "foreign_endpoint_on_stub_interior",
        "parallel_overlap", "foreign_pin_touch", "keepout", "foreign_body",
        "flag_glyph", "foreign_flag_anchor",
    ],
)
def test_label_stub_commit_rejects_unsafe_contacts(case):
    import boardwise.engines.agentadjusted as aa

    foreign_segments = []
    keepouts = []
    pts = [(100.0, 100.0), (160.0, 100.0)]
    if case == "t_join_on_foreign_interior":
        foreign_segments = [("F", [(130.0, 80.0), (130.0, 120.0)])]
        pts = [(100.0, 100.0), (130.0, 100.0)]
    elif case == "foreign_endpoint_on_stub_interior":
        foreign_segments = [("F", [(130.0, 100.0), (130.0, 130.0)])]
    elif case == "parallel_overlap":
        foreign_segments = [("F", [(120.0, 100.0), (170.0, 100.0)])]
    elif case == "keepout":
        keepouts = [(120.0, 95.0, 130.0, 105.0)]
    ctx = _label_test_ctx(
        {"U1.1": (100.0, 100.0)}, {"U1.1": "SIG_SAFE"},
        keepouts=keepouts, foreign_segments=foreign_segments,
    )
    if case == "foreign_pin_touch":
        ctx.all_pin_tips["U1.9"] = (130.0, 100.0)
        ctx.expected_net_of["U1.9"] = "F"
    elif case == "foreign_body":
        ctx.part_geoms.append({
            "part_id": "U2", "body": (120.0, 90.0, 140.0, 110.0), "pins": {}, "out_dir": {},
        })
    elif case == "flag_glyph":
        ctx.flag_info.append(("F", (130.0, 100.0), (125.0, 95.0, 135.0, 105.0), None))
    elif case == "foreign_flag_anchor":
        ctx.flag_info.append(("F", (130.0, 100.0), (135.0, 95.0, 145.0, 105.0), None))

    assert ctx.segment_problems("SIG_SAFE", pts)
    before = len(ctx.segments)
    ok, sp = aa._al_commit_segments_tx(ctx, "SIG_SAFE", [pts])
    assert not ok, f"{case} must be rejected, got committed {ctx.segments[before:]}"
    assert sp
    assert len(ctx.segments) == before


def test_label_stub_failure_reports_dedup_real_reasons_and_rolls_back():
    import boardwise.engines.agentadjusted as aa

    ctx = _label_test_ctx(
        {"U1.1": (100.0, 100.0)}, {"U1.1": "SIG_NEG"},
        body=(60.0, 40.0, 90.0, 160.0), inner_x=90.0,
        keepouts=[(95.0, 0.0, 300.0, 300.0)], page_box=(0.0, 0.0, 400.0, 400.0),
    )
    ctx.part_geoms.append({
        "part_id": "U2", "body": (60.0, 40.0, 90.0, 160.0), "pins": {}, "out_dir": {},
    })
    ok, probs = aa._al_place_labels_for_net(ctx, "SIG_NEG", "", 0)
    assert not ok
    assert ctx.segments == [] and ctx.labels == []
    assert len(probs) == 1
    msg = probs[0]
    entries = msg.split(" | ")
    assert 1 <= len(entries) <= 4, msg
    assert all("(x" in entry for entry in entries), msg
    assert any("crosses keepout (x" in entry for entry in entries), msg
    assert "touches non-own pin" not in msg
