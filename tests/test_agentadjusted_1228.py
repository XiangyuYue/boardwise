"""Focused tests for 1228 agent-adjusted flag/label/local-label/detour/loop/pin-line rules."""
from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest

from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.layoutplan import label_wire_indices
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPin, SymbolProfile
from boardwise.engines import drawapply
from boardwise.engines import agentadjusted as aa
from boardwise.engines.agentadjusted import (
    AGENT_LAYOUT_SCHEMA,
    AgentAdjustedLayoutError,
    plan_agent_adjusted_layout,
)


def _profiles():
    r = SymbolProfile(
        symbol_ref="R_TEST", title="R", body=(-10.0, -5.0, 10.0, 5.0),
        pins=[
            SymbolPin(number="1", tip=(-20.0, 0.0), direction="left", length=10.0),
            SymbolPin(number="2", tip=(20.0, 0.0), direction="right", length=10.0),
        ],
    )
    gnd = SymbolProfile(symbol_ref="PWR-GND", title="GND flag", body=(-5.5, 0.0, 5.5, 10.5), pins=[])
    pwr = SymbolProfile(symbol_ref="PWR-5V_OUT", title="5V flag", body=(-5.5, 0.0, 5.5, 10.5), pins=[])
    return {p.symbol_ref: p for p in (r, gnd, pwr)}


def _ic_profile():
    return SymbolProfile(
        symbol_ref="U_Q", title="U", body=(-12.0, -20.0, 12.0, 20.0),
        pins=[
            SymbolPin(number="L", tip=(-22.0, 0.0), direction="left", length=10.0),
            SymbolPin(number="R", tip=(22.0, 0.0), direction="right", length=10.0),
            SymbolPin(number="T", tip=(0.0, -30.0), direction="up", length=10.0),
            SymbolPin(number="B", tip=(0.0, 30.0), direction="down", length=10.0),
        ],
    )


def _flag_ctx_for_u_out(u):
    book = _profiles()
    prof = _ic_profile()
    probe_g = aa._al_part_geom(prof, 0.0, 0.0, 0, False, "U1", "IC", True)
    num = next(n for n, d in probe_g["out_dir"].items() if tuple(d) == tuple(u))
    g = aa._al_part_geom(prof, 400.0, 300.0, 0, False, "U1", "IC", True)
    ctx = aa._AlContext(CircuitSpec(parts=[], nets=[]), PresentationSpec(), book, (0.0, 0.0, 1170.0, 825.0), [], None)
    ctx.part_geoms.append(g)
    ctx.register_part_pins(g)
    for k in ctx.all_pin_tips:
        ctx.expected_net_of[k] = "GND"
    return ctx, f"U1.{num}"


def test_flag_flow_prefers_u_out_outward_for_all_four_pin_directions(monkeypatch):
    for u in [(1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)]:
        ctx, pin_key = _flag_ctx_for_u_out(u)
        assert tuple(aa._al_pin_out(ctx, pin_key)) == tuple(u), (aa._al_pin_out(ctx, pin_key), u)
        seen = []
        orig = aa._al_flag_geom_info
        def spy(symbol, prof, flow_dir=(0.0, -1.0)):
            info = orig(symbol, prof, flow_dir)
            seen.append((id(symbol), flow_dir, info[2]))
            return info
        monkeypatch.setattr(aa, "_al_flag_geom_info", spy)
        ok, msg = aa._al_place_flag_for_pin(ctx, "GND", "gnd", pin_key)
        monkeypatch.setattr(aa, "_al_flag_geom_info", orig)
        assert ok, msg
        psym = ctx.power_symbols[-1]
        chosen_flow = next(f for sid, f, _g in seen if sid == id(psym))
        assert tuple(chosen_flow) == tuple(u), f"u_out={u} chose non-outward flow {chosen_flow}"
        g = ctx.flag_info[-1][2]
        gcx, gcy = (g[0] + g[2]) / 2.0, (g[1] + g[3]) / 2.0
        assert (gcx - psym.x) * u[0] + (gcy - psym.y) * u[1] > 0.0


def test_flag_glyph_only_rejects_overlapping_glyphs():
    prof = SymbolProfile(
        symbol_ref="U_PAIR", title="U", body=(-12.0, -20.0, 12.0, 20.0),
        pins=[
            SymbolPin(number="1", tip=(-22.0, 0.0), direction="left", length=10.0),
            SymbolPin(number="2", tip=(-22.0, 5.0), direction="left", length=10.0),
        ],
    )
    ctx = aa._AlContext(CircuitSpec(parts=[], nets=[]), PresentationSpec(), _profiles(), (0.0, 0.0, 1170.0, 825.0), [], None)
    g = aa._al_part_geom(prof, 400.0, 300.0, 0, False, "U1", "IC", True)
    ctx.part_geoms.append(g)
    ctx.register_part_pins(g)
    for k in ctx.all_pin_tips:
        ctx.expected_net_of[k] = "GND"
    ok1, m1 = aa._al_place_flag_for_pin(ctx, "GND", "gnd", "U1.1")
    assert ok1, m1
    g1 = ctx.flag_info[0][2]
    ok2, m2 = aa._al_place_flag_for_pin(ctx, "GND", "gnd", "U1.2")
    assert ok2, m2
    g2 = ctx.flag_info[1][2]
    assert aa._al_overlap_area(g1, g2) <= 2.0, (g1, g2)

def test_label_candidates_pure_u_out_no_z_no_side_exit():
    tip = (300.0, 300.0)
    for u in [(1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)]:
        cands = aa._al_label_candidates("SWCLK", tip, u, "")
        assert cands
        straight = [c for c in cands if len(c[0]) == 2]
        assert straight, f"no straight candidate for {u}"
        for pts, (lx, ly), box in cands:
            assert len(pts) <= 3, f"Z jog candidate survived: {pts}"
            dx, dy = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
            assert dx * u[0] + dy * u[1] > 0 and abs(dx * u[1] - dy * u[0]) < 1e-6, (pts, u)
            assert aa._al_on_polyline((lx, ly), pts)
        for pts, (lx, ly), box in straight:
            assert (lx, ly) == pts[-1]
            if u[1] == 0:
                low, high = sorted((pts[0][0], pts[-1][0]))
                assert box[0] >= low - 1e-6 and box[2] <= high + 1e-6
            else:
                low, high = sorted((pts[0][1], pts[-1][1]))
                assert box[1] >= low - 1e-6 and box[3] <= high + 1e-6


def _native_carrier_probs(layout, page_box):
    idxs = sorted(label_wire_indices(layout))
    wires = [
        SimpleNamespace(net=layout.segments[i].net, points=layout.segments[i].points, purpose="label")
        for i in idxs
    ]
    return drawapply.native_carrier_problems(layout.labels, wires, page_box=page_box)


def _assert_label_geometry_clean(layout, page_box):
    for label in layout.labels:
        holders = [
            s for s in layout.segments
            if s.net == label.net and aa._al_on_polyline((float(label.x), float(label.y)), s.points)
        ]
        assert len(holders) == 1, f"label {label.net} anchor on {len(holders)} segments"
    assert _native_carrier_probs(layout, page_box) == []


def test_vertical_pin_label_layout_straight_and_native_carrier_clean():
    r_up = SymbolProfile(
        symbol_ref="R_UP", title="R", body=(-5.0, -10.0, 5.0, 10.0),
        pins=[
            SymbolPin(number="1", tip=(0.0, -20.0), direction="down", length=10.0),
            SymbolPin(number="2", tip=(0.0, 20.0), direction="up", length=10.0),
        ],
    )
    gnd = SymbolProfile(symbol_ref="PWR-GND", title="GND", body=(-5.5, 0.0, 5.5, 10.5), pins=[])
    book = {"R_UP": r_up, "PWR-GND": gnd}
    cs = CircuitSpec(
        parts=[
            SpecPart(id="R1", symbol_ref="R_UP", value="10k", lcsc="C1"),
            SpecPart(id="R2", symbol_ref="R_UP", value="10k", lcsc="C1"),
        ],
        nets=[
            SpecNet(id="OSC_CLK", cls="signal", members=["R1.1", "R2.1"]),
            SpecNet(id="GND", cls="gnd", members=["R1.2", "R2.2"]),
        ],
    )
    # Verify u_out of pin 1 is vertical.
    g = aa._al_part_geom(r_up, 200, 200, 0, False, "R1", "10k", True)
    assert abs(g["out_dir"]["1"][1]) == 1.0 and g["out_dir"]["1"][0] == 0.0
    prop = {
        "schema": AGENT_LAYOUT_SCHEMA,
        "railMode": "pin-flags",
        "parts": [{"partId": "R1", "x": 200, "y": 200}, {"partId": "R2", "x": 360, "y": 200}],
        "netPolicies": {"OSC_CLK": "label"},
    }
    for tp in ("", "native-attr"):
        ps = replace(PresentationSpec(), text_placement=tp)
        res = plan_agent_adjusted_layout(prop, cs, ps, book, page_box=(0, 0, 800, 600))
        assert res.ok, (tp, res.refusal_reason, res.problems)
        _assert_label_geometry_clean(res.layout, (0, 0, 800, 600))
        for s in res.layout.segments:
            if s.net == "OSC_CLK":
                assert len(s.points) == 2
                assert abs(s.points[0][0] - s.points[-1][0]) < 1e-6, f"not vertical u_out stub: {s.points}"


def _osc_circuit():
    return CircuitSpec(
        parts=[
            SpecPart(id=f"R{i}", symbol_ref="R_TEST", value="10k", lcsc="C1")
            for i in range(1, 5)
        ],
        nets=[
            SpecNet(id="OSC", cls="signal", members=["R1.2", "R2.2", "R3.2", "R4.2"]),
            SpecNet(id="GND", cls="gnd", members=["R1.1", "R2.1", "R3.1", "R4.1"]),
        ],
    )


def test_local_label_policy_validation():
    cs, ps, book = _osc_circuit(), PresentationSpec(), _profiles()
    base_parts = [
        {"partId": "R1", "x": 200, "y": 200}, {"partId": "R2", "x": 200, "y": 260},
        {"partId": "R3", "x": 600, "y": 200}, {"partId": "R4", "x": 600, "y": 260},
    ]
    def prop_with(policy):
        return {
            "schema": AGENT_LAYOUT_SCHEMA, "railMode": "pin-flags",
            "parts": base_parts, "netPolicies": {"OSC": policy},
        }

    good = {"policy": "local-label", "groups": [["R1.2", "R2.2"], ["R3.2", "R4.2"]]}
    by_id, _rm, _r, pol, groups = aa._al_validate_proposal(prop_with(good), cs, ps)
    assert pol["OSC"] == "local-label"
    assert groups["OSC"] == [["R1.2", "R2.2"], ["R3.2", "R4.2"]]

    members = ["R1.2", "R2.2", "R3.2", "R4.2"]
    bads = [
        {"policy": "local-label", "groups": [["R1.2", "R2.2"], ["R3.2"]]},  # missing R4.2
        {"policy": "local-label", "groups": [["R1.2", "R2.2"], ["R1.2"]]},  # duplicate R1.2
        {"policy": "local-label", "groups": [members]},  # fewer than 2 groups
        {"policy": "local-label", "groups": [[], members]},  # empty group despite full union
        {"policy": "other", "groups": [["R1.2"], ["R2.2", "R3.2", "R4.2"]]},
    ]
    for b in bads:
        with pytest.raises(AgentAdjustedLayoutError):
            plan_agent_adjusted_layout(prop_with(b), cs, ps, book)

    # Rail net hard refusal even when groups partition rail members exactly.
    rail_prop = {
        "schema": AGENT_LAYOUT_SCHEMA, "railMode": "pin-flags",
        "parts": base_parts,
        "netPolicies": {"GND": {"policy": "local-label", "groups": [["R1.1", "R2.1"], ["R3.1", "R4.1"]]}}},
    with pytest.raises(AgentAdjustedLayoutError):
        plan_agent_adjusted_layout(rail_prop, cs, ps, book)


def test_local_label_two_groups_isolated_copper_and_one_label_each():
    cs, book = _osc_circuit(), _profiles()
    prop = {
        "schema": AGENT_LAYOUT_SCHEMA, "railMode": "pin-flags",
        "parts": [
            {"partId": "R1", "x": 200, "y": 200}, {"partId": "R2", "x": 200, "y": 280},
            {"partId": "R3", "x": 620, "y": 200}, {"partId": "R4", "x": 620, "y": 280},
        ],
        "netPolicies": {
            "OSC": {"policy": "local-label", "groups": [["R1.2", "R2.2"], ["R3.2", "R4.2"]]}
        },
    }
    for tp in ("", "native-attr"):
        ps = replace(PresentationSpec(), text_placement=tp)
        res = plan_agent_adjusted_layout(prop, cs, ps, book, page_box=(0, 0, 1000, 600))
        assert res.ok, (tp, res.refusal_reason, res.problems)
        layout = res.layout
        osc_labels = [l for l in layout.labels if l.net == "OSC"]
        assert len(osc_labels) == 2
        _assert_label_geometry_clean(layout, (0, 0, 1000, 600))
        # Physical partition of OSC copper: group A pins R1.2,R2.2 together, group B pins R3.2,R4.2 together, A != B.
        tips = {}
        for p in layout.parts:
            g = aa._al_part_geom(book[p.symbol_ref], p.x, p.y, p.rotation, p.mirror, p.part_id, "", True)
            for num, t in g["pins"].items():
                tips[f"{p.part_id}.{num}"] = t
        osc_segs = [s for s in layout.segments if s.net == "OSC"]

        def comp_from_pin(pin_key):
            tip = tips[pin_key]
            start = {i for i, s in enumerate(osc_segs) if aa._al_on_polyline(tip, s.points)}
            seen = set(start)
            stack = list(start)
            while stack:
                i = stack.pop()
                for j, sj in enumerate(osc_segs):
                    if j in seen:
                        continue
                    if any(aa._al_on_polyline(p, sj.points) for p in osc_segs[i].points) or any(
                        aa._al_on_polyline(q, osc_segs[i].points) for q in sj.points
                    ):
                        seen.add(j)
                        stack.append(j)
            return seen

        ca = comp_from_pin("R1.2")
        assert "R2.2" in [pk for pk in ("R2.2",) if any(aa._al_on_polyline(tips[pk], osc_segs[i].points) for i in ca)]
        assert "R3.2" not in [pk for pk in ("R3.2",) if any(aa._al_on_polyline(tips[pk], osc_segs[i].points) for i in ca)]
        cb = comp_from_pin("R3.2")
        assert ca.isdisjoint(cb), "two local-label groups physically bridged!"
        assert any(aa._al_on_polyline(tips["R4.2"], osc_segs[i].points) for i in cb)
        # Exactly one label anchor lies on each group's component.
        assert sum(1 for l in osc_labels if any(aa._al_on_polyline((l.x, l.y), osc_segs[i].points) for i in ca)) == 1
        assert sum(1 for l in osc_labels if any(aa._al_on_polyline((l.x, l.y), osc_segs[i].points) for i in cb)) == 1


def _open_cycle_ctx():
    ctx = aa._AlContext(CircuitSpec(parts=[], nets=[]), PresentationSpec(), {}, (0.0, 0.0, 500.0, 500.0), [], None)
    ctx.part_geoms = []
    ctx.pin_lines = []
    ctx.all_pin_tips = {"U1.1": (100.0, 100.0), "U1.2": (50.0, 100.0)}
    ctx.expected_net_of = {"U1.1": "N1", "U1.2": "N1"}
    # U-shaped existing trunk: two open ends (100,100) and (100,200), index 0.
    ctx.segments.append(aa._AlLayoutSegment(net="N1", points=[(100.0, 100.0), (200.0, 100.0), (200.0, 200.0), (100.0, 200.0)]))
    return ctx


def test_connect_options_rejects_cycle_loop_and_allows_normal_tee():
    ctx = _open_cycle_ctx()
    assert aa._al_copper_cycle_rank(ctx, "N1") == 0
    n_segs = len(ctx.segments)
    # Bridging (100,100) to (100,200) on the same U trunk creates a loop: must rollback and refuse.
    ok, errs = aa._al_connect_options(
        ctx, "N1", "U1.1",
        [((100.0, 100.0), None)],
        [((100.0, 200.0), None), ((200.0, 150.0), None)],
        {0}, max_calls=8,
    )
    assert not ok, "loop-forming bridge was accepted"
    assert any("cycle-loop-rejected" in e for e in errs), errs
    assert len(ctx.segments) == n_segs
    assert aa._al_copper_cycle_rank(ctx, "N1") == 0

    # Normal T connection from new pin (50,100) into trunk (100,100) is acyclic and must pass.
    ctx2 = _open_cycle_ctx()
    ok_t, errs_t = aa._al_connect_options(
        ctx2, "N1", "U1.2",
        [((50.0, 100.0), [ (50.0, 100.0), (70.0, 100.0) ])],
        [((120.0, 100.0), None)],
        {0}, max_calls=6,
    )
    assert ok_t, errs_t
    assert aa._al_copper_cycle_rank(ctx2, "N1") == 0


def test_detour_includes_stem_q1g_55_15_rejected_and_zero_direct_no_pass():
    # Full path: tip (100,100) -> stem end (155,100) (55u) -> back to target (115,100) (40u): L=95, M=15.
    full = [(100.0, 100.0), (155.0, 100.0), (115.0, 100.0)]
    assert aa._al_manhattan_detour_ok((155.0, 100.0), (115.0, 100.0), [(155.0, 100.0), (115.0, 100.0)], ratio=1.6, slack=40.0)
    assert not aa._al_manhattan_detour_ok(full[0], full[-1], full, ratio=1.6, slack=40.0)
    # M == 0 with L > 0 must be rejected (no direct<=1e-6 white pass).
    assert not aa._al_manhattan_detour_ok((100.0, 100.0), (100.0, 100.0), [(100.0, 100.0), (130.0, 100.0), (100.0, 100.0)], ratio=1.6, slack=40.0)

    ctx = aa._AlContext(CircuitSpec(parts=[], nets=[]), PresentationSpec(), {}, (0.0, 0.0, 500.0, 500.0), [], None)
    ctx.part_geoms = []
    ctx.pin_lines = []
    ctx.all_pin_tips = {"U1.1": (100.0, 100.0)}
    ctx.expected_net_of = {"U1.1": "N1"}
    # Vertical trunk at x=115 carrying target (115,100); stem crosses it to (155,100).
    ctx.segments.append(aa._AlLayoutSegment(net="N1", points=[(115.0, 60.0), (115.0, 140.0)]))
    n_segs = len(ctx.segments)
    ok, errs = aa._al_connect_options(
        ctx, "N1", "U1.1",
        [((155.0, 100.0), [(100.0, 100.0), (155.0, 100.0)])],
        [((115.0, 100.0), None)],
        {0}, max_calls=6,
    )
    assert not ok, f"Q1_G-type foldback with stem was accepted: {errs}"
    assert len(ctx.segments) == n_segs


def test_part_conflicts_pin_lines_and_foreign_pin_line_tip():
    other = {
        "part_id": "U1", "body": (195.0, 100.0, 235.0, 140.0),
        "pins": {"1": (180.0, 110.0)}, "out_dir": {"1": (-1.0, 0.0)},
        "pin_lines": [((180.0, 110.0), (195.0, 110.0))],
    }
    ctx = aa._AlContext(CircuitSpec(parts=[], nets=[]), PresentationSpec(), {}, (0.0, 0.0, 500.0, 500.0), [], None)
    ctx.part_geoms = [other]
    ctx.expected_net_of = {"U1.1": "NET_B", "R2.1": "NET_A"}
    # Candidate pin line vertical at x=185 touching (185,110) on other's pin line: no collinear overlap, pure tip-on-line.
    cand = {
        "part_id": "R2", "body": (100.0, 120.0, 130.0, 150.0),
        "pins": {"1": (185.0, 110.0)}, "out_dir": {"1": (0.0, 1.0)},
        "pin_lines": [((185.0, 110.0), (185.0, 125.0))],
    }
    reasons = aa._al_part_conflicts(ctx, cand)
    assert any("foreign pin line" in r for r in reasons), reasons
    # Same net: tip on same-net pin line alone (without overlap) is not a foreign-pin-line conflict.
    ctx.expected_net_of["R2.1"] = "NET_B"
    same_reasons = aa._al_part_conflicts(ctx, cand)
    assert not any("pin line" in r for r in same_reasons), same_reasons
    # Collinear overlap > 1 unit of pin lines is refused regardless of net.
    cand_overlap = dict(cand)
    cand_overlap["pin_lines"] = [((178.0, 110.0), (192.0, 110.0))]
    ctx.expected_net_of["R2.1"] = "NET_B"
    assert any("overlaps pin line" in r for r in aa._al_part_conflicts(ctx, cand_overlap))
