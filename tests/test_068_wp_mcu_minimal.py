"""WP-B: near on a multi-pin shared net must measure a real coupling pin pair.

Generic fixture ids only (A1/B2/C7, RAIL_Y/GND_N/SIG_X) — never part-specific names.
Pure in-memory: no evidence/, fixture-file or .tmp reads.
"""
from __future__ import annotations

from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile
from boardwise.engines import drawcompiler as dc
from boardwise.engines import placement as pl
from boardwise.engines.grammar.base import GrammarResult, RelativeConstraint

_GRID = 5.0


def _kw():
    return dict(
        grid=_GRID, near_limit=dc.NEAR_LIMIT,
        lateral=(1.0, 0.0), progress=(0.0, -1.0),
    )


def _multi_pin_maps(cap_gap: float):
    """A1 has TWO pins on RAIL_Y: token '1' at x=0 and token '2' at x=300.

    B2 hangs off the rail at x=300+cap_gap, i.e. right beside A1.2 when
    cap_gap is small, while far from A1.1 (the lexicographically first token).
    """
    nets_of = {
        "A1": {"1": "RAIL_Y", "2": "RAIL_Y", "5": "GND_N"},
        "B2": {"1": "RAIL_Y", "2": "GND_N"},
    }
    origins = {"A1": (150.0, 0.0), "B2": (300.0 + cap_gap, 20.0)}
    pin_pts = {
        ("A1", "1"): (0.0, 0.0),
        ("A1", "2"): (300.0, 0.0),
        ("A1", "5"): (0.0, 40.0),
        ("B2", "1"): (300.0 + cap_gap, 0.0),
        ("B2", "2"): (300.0 + cap_gap, 40.0),
    }
    return nets_of, origins, pin_pts


def _points_between(relation, cap_gap: float):
    nets_of, origins, pin_pts = _multi_pin_maps(cap_gap)
    return pl.relation_points_between(
        relation,
        nets_of=lambda pid: nets_of[pid],
        origin_of=lambda pid: origins.get(pid),
        pin_of=lambda pid, token: pin_pts.get((pid, token)),
        class_of=lambda net: {"RAIL_Y": "power", "GND_N": "gnd", "SIG_X": "signal"}[net],
        net_members={"RAIL_Y": 3, "GND_N": 2, "SIG_X": 2},
    )


def _circuit() -> CircuitSpec:
    return CircuitSpec(
        parts=[SpecPart(id="A1", symbol_ref="CORE_X"), SpecPart(id="B2", symbol_ref="CAP_X")],
        nets=[
            SpecNet(id="RAIL_Y", cls="power", members=["A1.1", "A1.2", "B2.1"]),
            SpecNet(id="GND_N", cls="gnd", members=["A1.5", "B2.2"]),
        ],
    )


def _compiler_points(cap_gap: float):
    _n, _o, pin_pts = _multi_pin_maps(cap_gap)
    return dc._points_for_relation(
        _circuit(),
        pl.PlacementRelation(pl.NEAR, "B2", "A1"),
        origin_of=lambda pid: _o.get(pid),
        pin_of=lambda pid, token: pin_pts.get((pid, token)),
    )


def _gate_violations(cap_gap: float):
    _n, _o, pin_pts = _multi_pin_maps(cap_gap)
    binding = GrammarResult(
        ok=True,
        constraints=(RelativeConstraint(
            kind=pl.NEAR, subject="B2", object="A1",
            reason="decoupling branch belongs beside its core supply pin",
        ),),
    )
    return dc._relation_violations(
        _circuit(), binding,
        origin_of=lambda pid: _o.get(pid),
        pin_of=lambda pid, token: pin_pts.get((pid, token)),
        grid=_GRID, near_limit=dc.NEAR_LIMIT,
        lateral=(1.0, 0.0), progress=(0.0, -1.0),
    )


def _search_points(cap_gap: float):
    _n, origins, pin_pts = _multi_pin_maps(cap_gap)
    prof_a = SymbolProfile(
        symbol_ref="CORE_X", body=(-100.0, -30.0, 100.0, 30.0),
        pins=[
            SymbolPin(number="1", name="1", tip=(-150.0, 0.0), direction="left"),
            SymbolPin(number="2", name="2", tip=(150.0, 0.0), direction="right"),
            SymbolPin(number="5", name="5", tip=(-150.0, 40.0), direction="left"),
        ],
    )
    prof_b = SymbolProfile(
        symbol_ref="CAP_X", body=(-5.0, -10.0, 5.0, 10.0),
        pins=[
            SymbolPin(number="1", name="1", tip=(0.0, -20.0), direction="up"),
            SymbolPin(number="2", name="2", tip=(0.0, 20.0), direction="down"),
        ],
    )
    pins_map = {
        "A1": {t: p for (pid, t), p in pin_pts.items() if pid == "A1"},
        "B2": {t: p for (pid, t), p in pin_pts.items() if pid == "B2"},
    }
    request = pl.PlacementInput(
        parts=(
            pl.PlacementPart("A1", prof_a, (SymbolPose(),)),
            pl.PlacementPart("B2", prof_b, (SymbolPose(),)),
        ),
        nets=(
            pl.PlacementNet("RAIL_Y", (("A1", "1"), ("A1", "2"), ("B2", "1")), cls="power"),
            pl.PlacementNet("GND_N", (("A1", "5"), ("B2", "2")), cls="gnd"),
        ),
        relations=(pl.PlacementRelation(pl.NEAR, "B2", "A1"),),
        iterations=1, restarts=1,
    )
    return pl.relation_points(
        request, request.relations[0], pins_map, origins)


def test_near_multi_pin_measures_closest_pair_on_shared_net():
    pts = _points_between(pl.PlacementRelation(pl.NEAR, "B2", "A1"), 20.0)
    assert pts == ((320.0, 0.0), (300.0, 0.0))
    assert pl.relation_holds(pl.NEAR, pts, **_kw()) is True
    assert pl.relation_miss(pl.NEAR, pts, **_kw()) == 0.0


def test_near_compiler_gate_and_placement_search_share_same_points():
    # cap_gap=20: B2.1 sits 20 from A1.2 (on RAIL_Y) but 320 from A1.1.
    pts_c = _compiler_points(20.0)
    pts_s = _search_points(20.0)
    assert pts_c == ((320.0, 0.0), (300.0, 0.0))
    assert pts_s == pts_c
    assert dc._relation_holds(pl.NEAR, pts_c, **_kw()) is True
    assert _gate_violations(20.0) == []


def test_near_multi_pin_tie_break_is_deterministic():
    nets = {
        "A1": {"2": "RAIL_Y"},
        "B2": {"3": "RAIL_Y", "1": "RAIL_Y"},
    }
    pts_pin = {
        ("A1", "2"): (300.0, 0.0),
        ("B2", "1"): (320.0, 10.0),
        ("B2", "3"): (280.0, 10.0),
    }
    # Both B2 pins are hypot(20, 10) from A1.2; insertion order must not matter.
    for order in (("3", "1"), ("1", "3")):
        nets_b = {t: "RAIL_Y" for t in order}
        got = pl.relation_points_between(
            pl.PlacementRelation(pl.NEAR, "B2", "A1"),
            nets_of=lambda pid: nets["A1"] if pid == "A1" else nets_b,
            origin_of=lambda pid: (0.0, 0.0),
            pin_of=lambda pid, token: pts_pin.get((pid, token)),
            class_of=lambda net: "power",
        )
        assert got == ((320.0, 10.0), (300.0, 0.0))


def test_near_keeps_547s_signal_net_priority_N2():
    # SIG_X is shared and declared signal: its pin pair (120 apart) must be the
    # measured pair, never a closer rail pair on RAIL_Y.
    nets_of = {
        "A1": {"7": "SIG_X", "1": "RAIL_Y", "2": "RAIL_Y"},
        "B2": {"7": "SIG_X", "1": "RAIL_Y"},
    }
    pin_pts = {
        ("A1", "7"): (0.0, 0.0), ("B2", "7"): (120.0, 0.0),
        ("A1", "1"): (0.0, 50.0), ("A1", "2"): (200.0, 50.0), ("B2", "1"): (210.0, 50.0),
    }
    got = pl.relation_points_between(
        pl.PlacementRelation(pl.NEAR, "B2", "A1"),
        nets_of=lambda pid: nets_of[pid],
        origin_of=lambda pid: (0.0, 0.0),
        pin_of=lambda pid, token: pin_pts.get((pid, token)),
        class_of=lambda net: {"SIG_X": "signal", "RAIL_Y": "power"}[net],
    )
    assert got == ((120.0, 0.0), (0.0, 0.0))


def test_alignment_kinds_keep_first_token_reading():
    pts = _points_between(pl.PlacementRelation(pl.SAME_COLUMN, "B2", "A1"), 20.0)
    assert pts == ((320.0, 0.0), (0.0, 0.0))


def test_single_pin_per_shared_net_unchanged():
    nets_of = {"A1": {"9": "RAIL_Y"}, "B2": {"4": "RAIL_Y"}}
    got = pl.relation_points_between(
        pl.PlacementRelation(pl.NEAR, "B2", "A1"),
        nets_of=lambda pid: nets_of[pid],
        origin_of=lambda pid: (0.0, 0.0),
        pin_of=lambda pid, token: {("A1", "9"): (10.0, 20.0), ("B2", "4"): (40.0, 20.0)}.get((pid, token)),
        class_of=lambda net: "power",
    )
    assert got == ((40.0, 20.0), (10.0, 20.0))


def test_near_threshold_negative_control_N1():
    assert dc.NEAR_LIMIT == 300.0
    budget = dc.CompileBudget(page_box=(0.0, 0.0, 800.0, 600.0))
    assert budget.near_limit == 300.0
    # Closest pair on RAIL_Y is B2.1(660,0) to A1.2(300,0) -> 360 > 300.
    pts = _points_between(pl.PlacementRelation(pl.NEAR, "B2", "A1"), 360.0)
    assert pts == ((660.0, 0.0), (300.0, 0.0))
    assert pts is not None
    assert pl.relation_holds(pl.NEAR, pts, **_kw()) is False
    assert dc._relation_holds(pl.NEAR, pts, **_kw()) is False
    assert pl.relation_miss(pl.NEAR, pts, **_kw()) > 0.0
    assert _compiler_points(360.0) == pts
    assert len(_gate_violations(360.0)) == 1
