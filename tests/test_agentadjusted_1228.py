"""Focused tests for 1228 agent-adjusted flag/label/local-label/detour/loop/pin-line rules."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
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
    by_id, _rm, _r, pol, groups, _exp, _ll = aa._al_validate_proposal(prop_with(good), cs, ps)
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


def _osc_stub_ctx(cs, book):
    ctx = aa._AlContext(cs, PresentationSpec(), book, (0.0, 0.0, 1000.0, 600.0), [], None)
    poses = {'R1': (200.0, 200.0), 'R2': (200.0, 280.0), 'R3': (620.0, 200.0), 'R4': (620.0, 280.0)}
    for p in cs.parts:
        x, y = poses[p.id]
        g = aa._al_part_geom(book[p.symbol_ref], x, y, 0, False, p.id, p.value, True)
        ctx.part_geoms.append(g)
        ctx.register_part_pins(g)
    for net in cs.nets:
        for k in net.members:
            ctx.expected_net_of[k] = net.id
    return ctx


def test_local_label_exit_pins_validation_and_explicit_exit_selection(monkeypatch):
    cs, ps, book = _osc_circuit(), PresentationSpec(), _profiles()
    base_parts = [
        {'partId': 'R1', 'x': 200, 'y': 200}, {'partId': 'R2', 'x': 200, 'y': 280},
        {'partId': 'R3', 'x': 620, 'y': 200}, {'partId': 'R4', 'x': 620, 'y': 280},
    ]
    groups = [['R1.2', 'R2.2'], ['R3.2', 'R4.2']]

    def prop_with_ll(ll_policy):
        return {
            'schema': AGENT_LAYOUT_SCHEMA, 'railMode': 'pin-flags',
            'parts': base_parts, 'netPolicies': {'OSC': ll_policy},
        }

    good = {'policy': 'local-label', 'groups': groups, 'exitPins': ['R2.2', None]}
    vals = aa._al_validate_proposal(prop_with_ll(good), cs, ps)
    assert len(vals) == 7
    assert vals[4]['OSC'] == groups and vals[5]['OSC'] == ['R2.2', None]
    vals_tuple = aa._al_validate_proposal(
        prop_with_ll({'policy': 'local-label', 'groups': groups, 'exitPins': ('R1.2', 'R4.2')}), cs, ps
    )
    assert vals_tuple[5]['OSC'] == ['R1.2', 'R4.2']
    vals_default = aa._al_validate_proposal(prop_with_ll({'policy': 'local-label', 'groups': groups}), cs, ps)
    assert vals_default[5].get('OSC') is None

    bad_exit_pins = [
        ['R1.2'],                        # shorter than groups
        ['R1.2', 'R3.2', 'R4.2'],        # longer than groups
        ['R3.2', None],                  # pin belongs to group 1, not group 0
        ['R1.2', 'R1.2'],                # group 1 pin not in group 1
        'R1.2',                          # str instead of list/tuple
        {'0': 'R1.2', '1': None},        # dict instead of list/tuple
        [123, None],                     # non-str non-None entry
    ]
    for ep in bad_exit_pins:
        with pytest.raises(AgentAdjustedLayoutError):
            aa._al_validate_proposal(
                prop_with_ll({'policy': 'local-label', 'groups': groups, 'exitPins': ep}), cs, ps
            )

    # Default (omitted / None / all-None) keeps legacy x,y-sorted exit selection byte-for-byte.
    j0, p0 = aa._al_place_local_label_group_stubs(_osc_stub_ctx(cs, book), 'OSC', groups, '')
    assert p0 == [] and [j['exit_key'] for j in j0] == ['R1.2', 'R3.2']
    j1, p1 = aa._al_place_local_label_group_stubs(_osc_stub_ctx(cs, book), 'OSC', groups, '', exit_pins=None)
    j2, p2 = aa._al_place_local_label_group_stubs(_osc_stub_ctx(cs, book), 'OSC', groups, '', exit_pins=[None, None])
    assert p1 == [] and p2 == []
    for other in (j1, j2):
        assert [(j['exit_key'], j['mid'], j['end']) for j in other] == [(j['exit_key'], j['mid'], j['end']) for j in j0]

    # Explicit non-x-smallest exit pins are honored exactly.
    j_exp, p_exp = aa._al_place_local_label_group_stubs(
        _osc_stub_ctx(cs, book), 'OSC', groups, '', exit_pins=['R2.2', 'R4.2']
    )
    assert p_exp == []
    assert [j['exit_key'] for j in j_exp] == ['R2.2', 'R4.2']
    assert [j['label'].part_id for j in j_exp] == ['R2', 'R4']

    # Explicit exit stub precheck failure never silently falls back to another pin and reports cause.
    monkeypatch.setattr(aa, '_al_stubs_clear_of_same_net', lambda *a, **k: False)
    j_fail, p_fail = aa._al_place_local_label_group_stubs(
        _osc_stub_ctx(cs, book), 'OSC', groups, '', exit_pins=['R2.2', 'R4.2']
    )
    assert j_fail is None and len(p_fail) == 1
    assert 'precheck rejects' in p_fail[0] and 'sameNetRay=' in p_fail[0] and 'exit=R2.2' in p_fail[0]


def test_local_label_half_bridge_subcircuit_explicit_exit_pins():
    inp = Path(__file__).resolve().parents[1] / 'docs' / 'verification' / 'draw-bb47-1228' / 'contract' / 'inputs'
    profs = drawapply.load_library(str(inp / 'profiles.json'))
    full_circ = CircuitSpec.load(str(inp / 'circuit_rev1.json'))
    pres = replace(PresentationSpec(), text_placement='native-attr')
    keep = {'U2', 'Q1', 'Q2', 'R1', 'R2', 'D1', 'C8', 'L1'}
    parts = [p for p in full_circ.parts if p.id in keep]
    sig_ids = ('HO_A', 'LO_A', 'Q1_G', 'Q2_G', 'SW_A', 'BST_A')
    rail_ids = ('VIN', 'GND', 'VCC12')
    nets = []
    for n in full_circ.nets:
        if n.id not in sig_ids and n.id not in rail_ids:
            continue
        mem = [m for m in n.members if m.partition('.')[0] in keep]
        if mem:
            nets.append(SpecNet(id=n.id, cls='signal' if n.id in sig_ids else n.cls, members=mem))
    circ = CircuitSpec(parts=parts, nets=nets)

    ux, uy, dx_q, d_ho, d_lo, dx_l1, c8_dx = 260, 520, 115, 25, 20, 130, -30
    qx, q1y, q2y = ux + dx_q, uy + 40 + d_ho, uy - 30 - d_lo
    sym_of = {p.id: p.symbol_ref for p in parts}
    y_a = aa._al_part_geom(profs[sym_of['Q1']], qx, q1y, 0, False, 'Q1', '', True)['pins']['3'][1]
    y_b = aa._al_part_geom(profs[sym_of['Q2']], qx, q2y, 0, False, 'Q2', '', True)['pins']['4'][1]
    l1y = round(((y_a + y_b) / 2) / 5) * 5
    lx = round((qx + 10 + dx_l1 + 20) / 5) * 5
    c8x = round((ux - 10 + c8_dx) / 5) * 5
    c8y = round((uy + 75 - (-20)) / 5) * 5
    pose = {
        'Q1': (qx, q1y, 0, False), 'Q2': (qx, q2y, 0, False), 'U2': (ux, uy, 270, False),
        'C8': (c8x, c8y, 270, False), 'D1': (c8x - 40, c8y, 270, False),
        'R1': (ux + 50, q1y, 0, False), 'R2': (ux + 60, q2y, 0, False), 'L1': (lx, l1y, 0, False),
    }
    groups = [['C8.2', 'U2.4'], ['L1.1', 'Q1.3', 'Q2.4']]
    policies = {k: 'copper' for k in ('HO_A', 'LO_A', 'Q1_G', 'Q2_G', 'BST_A')}
    policies['SW_A'] = {'policy': 'local-label', 'groups': groups, 'exitPins': ['U2.4', 'L1.1']}
    prop = {
        'schema': AGENT_LAYOUT_SCHEMA, 'railMode': 'pin-flags',
        'parts': [
            {'partId': p.id, 'x': pose[p.id][0], 'y': pose[p.id][1],
             'rotation': pose[p.id][2], 'mirror': pose[p.id][3]}
            for p in parts
        ],
        'netPolicies': policies,
    }
    res = plan_agent_adjusted_layout(prop, circ, pres, profs, page_box=(0, 0, 1170, 825), keepouts=((460, 10, 1160, 190),))
    assert res.ok, (res.refusal_reason, res.problems)
    layout = res.layout
    assert layout is not None

    sw_segs = [s for s in layout.segments if s.net == 'SW_A']
    sw_labels = [l for l in layout.labels if l.net == 'SW_A']
    tips = {}
    for p in layout.parts:
        g = aa._al_part_geom(profs[p.symbol_ref], p.x, p.y, p.rotation, p.mirror, p.part_id, '', True)
        for num, t in g['pins'].items():
            tips[f'{p.part_id}.{num}'] = t

    seg_adj = {i: set() for i in range(len(sw_segs))}
    for i in range(len(sw_segs)):
        for j in range(i + 1, len(sw_segs)):
            pi, pj = sw_segs[i].points, sw_segs[j].points
            if any(aa._al_on_polyline(pt, pj) for pt in pi) or any(aa._al_on_polyline(qt, pi) for qt in pj):
                seg_adj[i].add(j)
                seg_adj[j].add(i)

    def comp_of_pin(pin_key):
        tip = tips[pin_key]
        start = {i for i, s in enumerate(sw_segs) if aa._al_on_polyline(tip, s.points)}
        assert start, f'pin {pin_key} tip touches no SW_A copper'
        seen, stack = set(start), list(start)
        while stack:
            i = stack.pop()
            for j in seg_adj[i]:
                if j not in seen:
                    seen.add(j)
                    stack.append(j)
        return seen

    comp_drv = comp_of_pin('C8.2')
    comp_pwr = comp_of_pin('L1.1')
    assert comp_drv == comp_of_pin('U2.4')
    assert comp_pwr == comp_of_pin('Q1.3') == comp_of_pin('Q2.4')
    assert comp_drv.isdisjoint(comp_pwr)
    assert comp_drv | comp_pwr == set(range(len(sw_segs))), 'extra disconnected SW_A copper component'
    assert len(sw_labels) == 2
    for comp in (comp_drv, comp_pwr):
        on_comp = [l for l in sw_labels if any(aa._al_on_polyline((l.x, l.y), sw_segs[i].points) for i in comp)]
        assert len(on_comp) == 1

    cyc_ctx = SimpleNamespace(segments=layout.segments)
    assert sum(aa._al_copper_cycle_rank(cyc_ctx, n.id) for n in circ.nets) == 0


def test_connect_options_tail_guard_blocks_tail_touch_and_allows_mid_join():
    def make_ctx():
        ctx = aa._AlContext(CircuitSpec(parts=[], nets=[]), PresentationSpec(), {}, (0.0, 0.0, 500.0, 500.0), [], None)
        ctx.part_geoms = []
        ctx.pin_lines = []
        ctx.all_pin_tips = {'U1.1': (40.0, 95.0)}
        ctx.expected_net_of = {'U1.1': 'N1'}
        ctx.segments.append(aa._AlLayoutSegment(net='N1', points=[(100.0, 50.0), (100.0, 70.0)]))
        ctx.segments.append(aa._AlLayoutSegment(net='N1', points=[(100.0, 70.0), (100.0, 120.0)]))
        ctx._ll_tail_guard = [(tuple(ctx.segments[1].points), (100.0, 70.0), (100.0, 120.0))]
        return ctx

    start_opts = [((55.0, 95.0), [(40.0, 95.0), (55.0, 95.0)])]
    # Without guard, (55,95)->(100,95) straight route joins tail interior and is accepted.
    ctx_unguarded = make_ctx()
    delattr(ctx_unguarded, '_ll_tail_guard')
    ok_ug, _ = aa._al_connect_options(ctx_unguarded, 'N1', 'U1.1', start_opts, [((100.0, 95.0), None)], None, max_calls=8)
    assert ok_ug, 'unguarded fixture sanity: expected direct route to tail interior to succeed without guard'

    # With guard, the tail-touching route must be rolled back and never committed.
    ctx = make_ctx()
    ok, errs = aa._al_connect_options(ctx, 'N1', 'U1.1', start_opts, [((100.0, 95.0), None)], None, max_calls=8)
    assert not ok, f'tail-interior touching route accepted despite guard: {errs}'
    assert len(ctx.segments) == 2
    assert aa._al_copper_cycle_rank(ctx, 'N1') == 0

    # Legal T join at guard mid (100,70) into front stem is not blocked by tail protection.
    ctx_mid = make_ctx()
    ok_mid, errs_mid = aa._al_connect_options(ctx_mid, 'N1', 'U1.1', start_opts, [((100.0, 70.0), None)], {0}, max_calls=8)
    assert ok_mid, errs_mid
    t_pts, g_mid, g_end = ctx_mid._ll_tail_guard[0]
    for s in ctx_mid.segments[2:]:
        assert not aa._al_on_polyline(g_end, s.points)
        assert all(aa._al_pt_eq(p, g_mid) or not aa._al_on_polyline(p, t_pts) for p in s.points)
def test_label_length_policy_opt_in_and_label_stagger():
    from boardwise.core.circuitspec import CircuitSpec, SpecPart, SpecNet
    inp = Path(__file__).resolve().parents[1] / 'docs' / 'verification' / 'draw-bb47-1228' / 'contract' / 'inputs'
    profs = drawapply.load_library(str(inp / 'profiles.json'))
    fc = CircuitSpec.load(str(inp / 'circuit_rev1.json'))
    u_sym = next(p.symbol_ref for p in fc.parts if p.id == 'U2')
    part = SpecPart(id='U2', value='UCC27211DR', symbol_ref=u_sym)
    cs = CircuitSpec(parts=[part], nets=[
        SpecNet(id='PWM_AH', cls='signal', members=['U2.5']),
        SpecNet(id='PWM_AL', cls='signal', members=['U2.6']),
    ])
    ps = PresentationSpec(text_placement='native-attr')

    def build_prop(pl_net):
        return {'schema': AGENT_LAYOUT_SCHEMA, 'railMode': 'pin-flags',
                'parts': [{'partId': 'U2', 'x': 300, 'y': 300, 'rotation': 270, 'mirror': False}],
                'netPolicies': pl_net}

    r0 = aa.plan_agent_adjusted_layout(build_prop({'PWM_AH': 'label', 'PWM_AL': 'label'}), cs, ps, profs,
                                       page_box=(0, 0, 1170, 825), keepouts=())
    assert r0.ok, (r0.refusal_reason, r0.problems)

    def ov_area(labels):
        worst = 0.0
        for i in range(len(labels)):
            for j in range(i + 1, len(labels)):
                a, b = labels[i].bbox, labels[j].bbox
                ar = max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
                worst = max(worst, ar)
        return worst

    assert ov_area(r0.layout.labels) > 100.0
    prop_opt = build_prop({'PWM_AH': 'label', 'PWM_AL': {'policy': 'label', 'labelLength': 70}})
    by_id, _rm, _r, pol, _g, _ep, llen = aa._al_validate_proposal(prop_opt, cs, ps)
    assert pol == {'PWM_AH': 'label', 'PWM_AL': 'label'} and llen == {'PWM_AL': 70.0}
    r1 = aa.plan_agent_adjusted_layout(prop_opt, cs, ps, profs, page_box=(0, 0, 1170, 825), keepouts=())
    assert r1.ok, (r1.refusal_reason, r1.problems)
    assert len(r1.layout.labels) == 2 and ov_area(r1.layout.labels) == 0.0
    for lb in r1.layout.labels:
        segs = [s.points for s in r1.layout.segments if s.net == lb.net]
        assert len(segs) == 1 and len(segs[0]) == 2
        assert abs(segs[0][0][0] - lb.x) < 1e-3 and abs(segs[0][1][0] - lb.x) < 1e-3

    vals_default = aa._al_validate_proposal(build_prop({'PWM_AL': {'policy': 'label'}}), cs, ps)
    assert vals_default[6] == {}
    for bad in (0, -10, '70', True):
        with pytest.raises(AgentAdjustedLayoutError):
            aa._al_validate_proposal(build_prop({'PWM_AL': {'policy': 'label', 'labelLength': bad}}), cs, ps)
    rail_part = SpecPart(id='C1', value='1u', symbol_ref=next(p.symbol_ref for p in fc.parts if p.id == 'C1'))
    cs_rail = CircuitSpec(parts=[rail_part], nets=[SpecNet(id='3V3', cls='power', members=['C1.1'])])
    bad_rail = {'schema': AGENT_LAYOUT_SCHEMA, 'railMode': 'pin-flags', 'parts': [{'partId': 'C1', 'x': 100, 'y': 100, 'rotation': 0, 'mirror': False}], 'netPolicies': {'3V3': {'policy': 'label', 'labelLength': 70}}}
    with pytest.raises(AgentAdjustedLayoutError):
        aa._al_validate_proposal(bad_rail, cs_rail, ps)
