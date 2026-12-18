"""P3-G2b3: native flag walls carry their clearance, and grid snapping rechecks leads."""

from __future__ import annotations

from types import SimpleNamespace as NS

import pytest

from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile, flag_glyph_box
from boardwise.engines import drawcompiler as dc


def _ground() -> SymbolProfile:
    return SymbolProfile(
        symbol_ref="PWR-GND", title="Ground-GND", body=(-10, -19, 10, -10),
        pins=[SymbolPin(number="1", tip=(0, 0), direction="up", length=10)],
    )


def _rail() -> SymbolProfile:
    return SymbolProfile(
        symbol_ref="PWR-5V", title="Power-5V", body=(-5, 0, 5, 10), pins=[],
    )


def _ctx(native: bool = True):
    return NS(
        presentation=PresentationSpec.from_dict({
            "grammarRef": "mixed-island",
            **({"textPlacement": "native-attr"} if native else {}),
        }),
        budget=dc.CompileBudget(page_box=(0, 0, 400, 400)),
        circuit=NS(net=lambda _net: NS(cls="gnd")),
    )


def _router():
    return dc._Router(grid=5.0, residue=(0.0, 0.0), boxes=[],
                      bounds=(0.0, 0.0, 400.0, 400.0))


def _old_walls(profile, rotation, anchor, net):
    glyph = flag_glyph_box(profile, rotation=rotation, anchor=anchor)
    tight = dc._flag_box(profile, rotation, anchor, net, margin=0.0)
    return [glyph] + ([tight] if tight != glyph else [])


def _place(profile, net, router, *, native=None):
    anchor, rotation = (100.0, 100.0), 0.0
    segments, symbols, occupied, solids = [], [], [], []
    args = [net, profile, "PWR-" + net, anchor, rotation, None,
            segments, symbols, occupied, solids, router]
    if native is not None:
        args.append(native)
    dc._place_flag(*args)
    return segments, symbols, occupied, solids


@pytest.mark.parametrize("profile,net", [(_ground(), "GND"), (_rail(), "5V")])
def test_place_flag_native_adds_one_original_clearance_wall_and_keeps_tight_solids(profile, net):
    anchor, rotation = (100.0, 100.0), 0.0
    router = _router()
    prior = (10., 10., 25., 25.)
    router.flag_walls.append(prior)
    _segments, _symbols, occupied, solids = _place(profile, net, router, native=True)
    full = dc._flag_box(profile, rotation, anchor, net)
    tight = _old_walls(profile, rotation, anchor, net)
    assert router.flag_walls == [prior, full], router.flag_walls
    assert router.flag_walls[0] is prior
    assert occupied == solids == tight, (occupied, solids, tight)
    assert full != tight[0], "the clearance wall must be larger than the tight glyph"
    # A wire that only enters the original clearance band is a real obstacle.
    probe = ((full[0] + 1.0, full[1] + 1.0), (full[0] + 1.0, full[3] - 1.0))
    assert not dc._span_free(router, *probe, set(), router.flag_walls, wire=True)
    assert dc._span_free(router, *probe, set(), tight, wire=True)


@pytest.mark.parametrize("profile,net", [(_ground(), "GND"), (_rail(), "5V")])
def test_place_flag_without_native_keeps_the_old_walls_and_old_span(profile, net):
    anchor, rotation = (100.0, 100.0), 0.0
    router = _router()
    _segments, _symbols, occupied, solids = _place(profile, net, router)
    old = _old_walls(profile, rotation, anchor, net)
    assert router.flag_walls == old, router.flag_walls
    assert occupied == solids == old, (occupied, solids, old)
    full = dc._flag_box(profile, rotation, anchor, net)
    probe = ((full[0] + 1.0, full[1] + 1.0), (full[0] + 1.0, full[3] - 1.0))
    assert dc._span_free(router, *probe, set(), router.flag_walls, wire=True)


@pytest.mark.parametrize("native", [True, False])
@pytest.mark.parametrize("joint", [True, False])
def test_flag_pins_seats_forwards_native_to_joint_and_ordinary_placement(
    monkeypatch, native, joint,
):
    ctx, profile, router = _ctx(native), _ground(), _router()
    anchor = (100.0, 100.0)
    lead = ((100.0, 125.0), anchor)
    monkeypatch.setattr(
        dc, "_coreless_group_flag_length", lambda *a, **k: 25.0 if joint else None,
    )
    monkeypatch.setattr(dc, "_flag_pin_lead", lambda *a, **k: (anchor, lead, -1.0, []))
    failure = dc._flag_pins_seats(
        ctx, NS(), "GND", profile, "PWR-GND", [("U.1", lead[0])],
        router, [], [], [], [], set(), [], family=dc.flag_glyph_kind(profile),
        ordinary_seats=set(), stub=False, notes=[],
    )
    assert failure is None, (failure.category, failure.detail)
    expected = (
        [dc._flag_box(profile, 0.0, anchor, "GND")] if native
        else _old_walls(profile, 0.0, anchor, "GND")
    )
    assert router.flag_walls == expected, router.flag_walls


@pytest.mark.parametrize("native", [True, False])
def test_rail_flag_forwards_native_to_placement(monkeypatch, native):
    ctx, profile, router = _ctx(native), _ground(), _router()
    anchor, rotation = (100.0, 100.0), 0.0
    point = (100., 125.)
    router.flag_seats[("GND", "U.1")] = (anchor, rotation, (point, anchor))
    monkeypatch.setattr(dc, "_foreign_pin_lead_walls", lambda *a: ())
    placed, failure = dc._rail_flag(
        ctx, NS(), "GND", NS(), ("U.1", point), profile, "PWR-GND",
        router, [], [], [], [], set(), bodies=[], cluster="",
    )
    assert failure is None, (failure.category, failure.detail)
    assert placed == anchor, placed
    expected = (
        [dc._flag_box(profile, rotation, anchor, "GND")] if native
        else _old_walls(profile, rotation, anchor, "GND")
    )
    assert router.flag_walls == expected, router.flag_walls


@pytest.mark.parametrize(
    "name,y,blocked,expected_y,refused",
    [
        ("nearest-is-own-glyph", 108.0, set(), 100.0, False),
        ("farther-is-blocked", 108.0, {(100.0, 100.0)}, None, True),
        ("unobstructed-nearest", 110.0, set(), 105.0, False),
    ],
)
def test_grid_local_seat_rechecks_the_whole_candidate_lead(
    name, y, blocked, expected_y, refused,
):
    profile, origin = _ground(), (100.0, 103.0)
    lead = [(80.0, y), (100.0, y), origin]
    seat, moved, failure = dc._grid_local_seat(
        _ctx(), _router(), "RET", profile, origin, 0.0, lead, [], blocked,
        pin_walls=(),
    )
    if refused:
        assert failure is not None, (name, seat, moved)
        assert "RET" in failure.detail and "neither adjacent lattice node" in failure.detail
        assert seat == origin and list(moved) == lead, (seat, moved)
    else:
        assert failure is None, (name, failure.detail if failure else None)
        assert seat == (100.0, expected_y), (name, seat)
        assert list(moved) == [(80.0, y), (100.0, y), (100.0, expected_y)], moved


def test_grid_local_seat_refuses_a_real_neighbour_pin_wall_when_supplied():
    profiles = {
        "U": SymbolProfile(
            symbol_ref="U", body=(-5, 10, 5, 20),
            pins=[SymbolPin(number="1", tip=(0, 0), direction="down", length=10)],
        ),
        "Z": SymbolProfile(
            symbol_ref="Z", body=(-30, -13, -10, -7),
            pins=[SymbolPin(number="1", tip=(10, -10), direction="right", length=20)],
        ),
    }
    ctx = NS(
        profile=profiles.__getitem__,
        presentation=PresentationSpec.from_dict({
            "grammarRef": "mixed-island", "textPlacement": "native-attr",
        }),
        budget=dc.CompileBudget(page_box=(0, 0, 400, 400)),
    )
    placed = NS(
        poses={key: SymbolPose(0, False) for key in profiles},
        origins={"U": (100.0, 100.0), "Z": (100.0, 114.0)},
    )
    walls = dc._foreign_pin_lead_walls(ctx, placed, "U.1")
    origin = (100.0, 103.0)
    lead = [(80.0, 108.0), (100.0, 108.0), origin]
    candidate = [(80.0, 108.0), (100.0, 108.0), (100.0, 100.0)]
    assert walls and dc._lead_hits_pin_wall(candidate, walls, touching=True), (walls, candidate)
    seat, moved, failure = dc._grid_local_seat(
        ctx, _router(), "RET", _ground(), origin, 0.0, lead, [], set(),
        pin_walls=walls,
    )
    assert failure is not None, (seat, moved)
    assert "pin-wall" in failure.detail, failure.detail
    assert seat == origin and list(moved) == lead
    # The same own-glyph-only question still accepts the farther node.
    seat, moved, failure = dc._grid_local_seat(
        ctx, _router(), "RET", _ground(), origin, 0.0, lead, [], set(),
        pin_walls=(),
    )
    assert failure is None and seat == (100.0, 100.0), (seat, failure)


def test_grid_local_seat_omitting_pin_walls_keeps_543i_pinless_geometry_contract():
    profile = SymbolProfile(symbol_ref="PWR-GND", title="Ground-GND", body=(-10, 0, 10, 19), pins=[])
    origin = (100.0, 102.5)
    lead = [(80.0, 90.0), (100.0, 90.0), origin]
    seat, moved, failure = dc._grid_local_seat(
        _ctx(), _router(), "RET", profile, origin, 0.0, lead, [], set(),
    )
    assert failure is None, failure.detail if failure else None
    assert seat == (100.0, 100.0), (seat, moved)
    assert list(moved) == [(80.0, 90.0), (100.0, 90.0), (100.0, 100.0)], moved


def test_measured_flag_rechecks_even_without_explicit_pin_walls():
    origin = (100., 103.)
    lead = [(80., 108.), (100., 108.), origin]
    seat, moved, failure = dc._grid_local_seat(
        _ctx(), _router(), "RET", _ground(), origin, 0., lead, [], set(),
    )
    assert failure is None and seat == moved[-1] == (100., 100.)


@pytest.mark.parametrize("gap,free", [(4., False), (6., True)])
def test_replay_does_not_count_a_drawn_flag_clearance_twice(gap, free, monkeypatch):
    # CH343: the two visible flags are more than one clearance apart but
    # less than two. Only the rendered wall has known physical ink behind it.
    profile, router = _ground(), _router()
    _, _, occupied, solids = _place(profile, "RET", router, native=True)
    router.boxes = [*solids, *router.flag_walls]
    x = 120. + gap
    point, anchor = (x, 125.), (x, 100.)
    monkeypatch.setattr(dc, "_foreign_pin_lead_walls", lambda *a: ())
    def replay():
        return dc._flag_seat_replay_refusals(
            _ctx(), NS(), "GND", profile, "U.1", point, anchor, 0., (point, anchor),
            router, solids, set(), occupied, [],
        )
    assert (not replay()) == free
    # A separate service wall with equal coordinates is not drawn ink.
    router.flag_walls.append(tuple(list(router.flag_walls[0])))
    assert replay()
