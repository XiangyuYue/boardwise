"""P3-G2b1: native flag ladders grade the whole proposed lead before choosing.

Only synthetic local geometry is used here (no production part, net or page
coordinate).  A native pin and a native rail flag both used to walk a straight
lead through a neighbouring pin stroke, and to fall back to a flat lead pressed
across their own glyph.  The same ruler now refuses those rungs while the
untouched controls, text rows, strict reservations and non-native drawings keep
their old answers.
"""

from __future__ import annotations

from types import SimpleNamespace as NS

import pytest

from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile
from boardwise.engines import drawcompiler as dc
from boardwise.engines import readability as rd


def _ground() -> SymbolProfile:
    return SymbolProfile(
        symbol_ref="PWR-GND", title="Ground-GND", body=(-10, -19, 10, -10),
        pins=[SymbolPin(number="1", tip=(0, 0), direction="up", length=10)],
    )


def _u_profile(same_part_other: bool) -> SymbolProfile:
    pins = [SymbolPin(number="1", tip=(0, 0), direction="down", length=10)]
    if same_part_other:
        # A second pin of the *same* part, with the same lead-wall shape as the
        # neighbouring part's pin below.  Only U.1 itself is exempt.
        pins.append(SymbolPin(number="2", tip=(10, -10), direction="right", length=20))
    return SymbolProfile(
        symbol_ref="U", body=(-5, 10, 5, 20), pins=pins,
    )


def _z_profile() -> SymbolProfile:
    return SymbolProfile(
        symbol_ref="Z", body=(-30, -13, -10, -7),
        pins=[SymbolPin(number="1", tip=(10, -10), direction="right", length=20)],
    )


def _native_presentation(native: bool) -> PresentationSpec:
    spec = {"grammarRef": "mixed-island"}
    if native:
        spec["textPlacement"] = "native-attr"
    return PresentationSpec.from_dict(spec)


def _page(mode: str = "free", *, native: bool = True, same_part: bool = False):
    """The witness geometry, rebuilt from profiles and poses each call."""
    point = (100, 100)
    profiles = {"U": _u_profile(same_part_other=same_part)}
    if mode == "pin":
        profiles["Z"] = _z_profile()
    ctx = NS(
        profile=profiles.__getitem__, budget=dc.CompileBudget(),
        presentation=_native_presentation(native),
    )
    placed = NS(
        poses={key: SymbolPose(0, False) for key in profiles},
        origins={key: point for key in profiles},
    )
    solids, bodies = dc._placed_flag_obstacles(ctx, placed)
    text_box = None
    if mode == "text":
        text_box = (94, 81, 106, 87)
        solids.append(text_box)
        bodies.append(text_box)
    if mode == "flat":
        # No bent glyph fits; the flat, unturned lead would be the last rung.
        for box in [(0, 125, 200, 190), (0, 0, 200, 75)]:
            solids.append(box)
            bodies.append(box)
    router = dc._Router(grid=5, residue=(0, 0), boxes=solids, bounds=(0, 0, 200, 200))
    if mode == "lane":
        router.reserved = {(100.0, 90.0): "SIG"}
        router.reserved_exempt = "GND"
        router.reserve_strict = True
    blocked = {(110, 90)} if mode == "pin" else set()
    return NS(
        point=point, profiles=profiles, ctx=ctx, placed=placed,
        solids=solids, bodies=bodies, router=router, blocked=blocked,
        ground=_ground(), text_box=text_box,
    )


def _seat(page, *, rail: bool):
    """Ask the production selector for this page; normalise its four outputs."""
    ctx, placed, router, blocked = page.ctx, page.placed, page.router, page.blocked
    solids, bodies, ground = page.solids, page.bodies, page.ground
    if rail:
        anchor, rotation, lead, _failure = dc._rail_flag_seat(
            ctx, placed, "GND", "U.1", page.point, ground, router,
            blocked, solids, bodies,
        )
        return anchor, rotation, lead
    anchor, lead, hang, _crossings = dc._flag_pin_lead(
        ctx, placed, "GND", ground, "U.1", page.point, router,
        blocked, solids, bodies,
    )
    rotation = dc._flag_rotation((0.0, hang), dc.flag_glyph_kind(ground))
    return anchor, rotation, lead


def _own_ink(page, anchor, rotation, lead):
    glyph = dc.flag_glyph_box(page.ground, rotation=rotation, anchor=anchor)
    return rd._flag_body_offence("GND", anchor, lead, glyph, wire_net="GND")


def test_bound_circuit_rejects_the_same_foreign_pin_stroke():
    page = _page("pin")
    circuit = CircuitSpec(
        parts=[SpecPart(id=key, symbol_ref=key) for key in page.profiles],
        nets=[SpecNet(id="GND", cls="ground", members=["U.1"])],
    )
    page.ctx = dc._Context(
        circuit=circuit, presentation=page.ctx.presentation,
        binding=dc.GrammarResult(ok=True), book=page.profiles,
        budget=page.ctx.budget, axis="x", progress=(1.0, 0.0),
        chain_net_rank={}, slots={}, chain=[], accepted={}, body_dirs={},
    )
    anchor, rotation, lead = _seat(page, rail=False)
    assert lead is not None
    walls = dc._foreign_pin_lead_walls(page.ctx, page.placed, "U.1")
    assert len(walls) == 1
    assert not dc._lead_hits_pin_wall(lead, walls, touching=True), lead
    assert _own_ink(page, anchor, rotation, lead) is None
    assert lead[1] == (100.0, 95.0)


@pytest.mark.parametrize("rail", [False, True])
def test_native_pin_and_rail_avoid_the_foreign_pin_lead(rail):
    page = _page("pin")
    walls = dc._foreign_pin_lead_walls(page.ctx, page.placed, "U.1")
    assert len(walls) == 1, walls
    anchor, rotation, lead = _seat(page, rail=rail)
    assert lead is not None, (rail, anchor)
    assert lead[0] == page.point
    assert anchor != page.point
    # The neighbour's drawn stroke is foreign ink for every leg, including a
    # rail flag; the lead must not graze it either.
    assert not dc._lead_hits_pin_wall(lead, walls), lead
    assert _own_ink(page, anchor, rotation, lead) is None, lead
    # S-22: the first leg still leaves along the pin's own outward axis.  The
    # lateral row is tried before flipping to the opposite direction.
    assert lead[1] == (100.0, 95.0), lead


@pytest.mark.parametrize("rail", [False, True])
def test_native_free_control_keeps_the_old_straight_ladder(rail):
    page = _page("free")
    anchor, rotation, lead = _seat(page, rail=rail)
    assert lead is not None
    assert rotation == 0.0
    if rail:
        assert lead == ((100, 100), (100.0, 75.0))
    else:
        assert lead == ((100, 100), (100.0, 70.0))
    assert _own_ink(page, anchor, rotation, lead) is None


@pytest.mark.parametrize("rail", [False, True])
def test_same_part_other_pin_is_foreign_but_own_pin_is_exempt(rail):
    page = _page("pin", same_part=True)
    walls = dc._foreign_pin_lead_walls(page.ctx, page.placed, "U.1")
    assert len(walls) == 2, walls
    anchor, rotation, lead = _seat(page, rail=rail)
    assert lead is not None, (rail, anchor)
    assert not dc._lead_hits_pin_wall(lead, walls), lead
    assert _own_ink(page, anchor, rotation, lead) is None, lead


@pytest.mark.parametrize("rail", [False, True])
def test_native_flat_last_rung_cannot_press_its_own_glyph(rail):
    page = _page("flat")
    anchor, rotation, lead = _seat(page, rail=rail)
    assert lead is None, (rail, anchor, rotation, lead)
    assert anchor == page.point


@pytest.mark.parametrize("rail", [False, True])
def test_native_text_and_strict_foreign_reservation_still_win(rail):
    text_page = _page("text")
    anchor, rotation, lead = _seat(text_page, rail=rail)
    assert lead is not None
    assert text_page.text_box is not None
    assert not any(
        dc._segment_hits_box(start, end, text_page.text_box)
        for start, end in zip(lead, lead[1:])
    ), lead
    assert _own_ink(text_page, anchor, rotation, lead) is None

    lane_page = _page("lane")
    anchor, rotation, lead = _seat(lane_page, rail=rail)
    assert lead == ((100, 100), (70.0, 100.0), (70.0, 75.0)), lead
    reserved = (100.0, 90.0)
    assert all(
        not dc._strictly_on_segment(reserved, start, end)
        for start, end in zip(lead, lead[1:])
    ), lead
    assert _own_ink(lane_page, anchor, rotation, lead) is None


@pytest.mark.parametrize("rail", [False, True])
def test_non_native_drawing_keeps_its_old_answer(rail):
    # The new occupancy ruler is a native-placement rule; fixtures without the
    # presentation switch must keep the exact answer they had before.
    pinned = _page("pin", native=False)
    _anchor, _rotation, lead = _seat(pinned, rail=rail)
    assert lead is not None
    assert lead == (
        ((100, 100), (100.0, 75.0)) if rail else ((100, 100), (100.0, 70.0))
    ), lead
    flat = _page("flat", native=False)
    _anchor, _rotation, lead = _seat(flat, rail=rail)
    assert lead is not None and lead[-1] == (70.0, 100.0), lead


def test_anchor_optional_lead_check_is_hard_before_near_and_fallback():
    router = dc._Router(
        grid=5, residue=(0, 0), boxes=[], bounds=(-100, -100, 100, 100),
    )
    point = (0.0, 0.0)
    refused = []
    crowded = []

    def lead_ok(anchor, lead, _hang):
        refused.append(lead)
        # Refuse the first (nearest-shape) rung only; the ladder must go on.
        return lead[-1][1] != -30.0

    anchor, lead, _hang = dc._flag_anchor(
        router, point, (0.0, -1.0), set(), lead_ok=lead_ok,
        near=lambda candidate: (crowded.append(candidate), "crowded")[1],
    )
    assert lead is not None, (anchor, refused, crowded)
    assert lead[-1] == (0.0, -10.0), lead
    assert refused and refused[0][-1] == (0.0, -30.0)
    assert all(item[-1] != (0.0, -30.0) for item in crowded), crowded

    # Omitting the optional check is exactly the old four-question answer.
    anchor, lead, _hang = dc._flag_anchor(router, point, (0.0, -1.0), set())
    assert lead is not None and lead[-1] == (0.0, -30.0), lead


def test_lateral_selector_asks_the_own_glyph_ruler_only_native():
    page = _page("free")
    ground = page.ground
    point = page.point
    anchor = (100.0, 90.0)
    router = dc._Router(grid=5, residue=(0, 0), boxes=[], bounds=(0, 0, 200, 200))
    # hang=+1 is the ground flag's downward rotation: at this (upward) anchor
    # the glyph lies back over the last leg.  The lateral selector must refuse it
    # on a native page, where the full proposed lead is graded.
    native = dc._lateral_flag_lead(
        page.ctx, page.placed, "GND", ground, "U.1", point, anchor, 1.0,
        router, set(), (), (), lambda _anchor, _hang: True,
    )
    assert native is None, native
    bare = NS(profile=page.ctx.profile)
    non_native = dc._lateral_flag_lead(
        bare, page.placed, "GND", ground, "U.1", point, anchor, 1.0,
        router, set(), (), (), lambda _anchor, _hang: True,
    )
    assert non_native is not None, non_native
    new_anchor, lead = non_native
    assert new_anchor != anchor and lead[0] == point


def test_pin_lateral_honours_the_stated_only_length():
    page = _page("pin")
    anchor, lead, hang, _crossings = dc._flag_pin_lead(
        page.ctx, page.placed, "GND", page.ground, "U.1", page.point,
        page.router, page.blocked, page.solids, page.bodies, only_length=25,
    )
    assert lead is not None, (anchor, hang)
    assert lead[0] == page.point
    assert abs(anchor[1] - page.point[1]) == 25.0, (anchor, lead)
    assert lead[-1] == anchor
    assert lead[1] == (100.0, 95.0), lead
    walls = dc._foreign_pin_lead_walls(page.ctx, page.placed, "U.1")
    assert not dc._lead_hits_pin_wall(lead, walls, touching=True), lead
    rotation = dc._flag_rotation((0.0, hang), dc.flag_glyph_kind(page.ground))
    assert _own_ink(page, anchor, rotation, lead) is None, lead

    # The ordinary rung is still 30 when no stated reach is asked for, and a
    # straight 25 is honoured on the free page without the pin-wall detour.
    ordinary_anchor, _rotation, ordinary_lead = _seat(page, rail=False)
    assert ordinary_lead is not None
    assert abs(ordinary_anchor[1] - page.point[1]) == 30.0
    free = _page("free")
    _free_anchor, free_lead, _free_hang, _free_crossings = dc._flag_pin_lead(
        free.ctx, free.placed, "GND", free.ground, "U.1", free.point,
        free.router, free.blocked, free.solids, free.bodies, only_length=25,
    )
    assert free_lead == ((100, 100), (100.0, 75.0)), free_lead


@pytest.mark.parametrize(
    "wall",
    [
        (95.0, 80.0, 100.0, 85.0),   # the vertical lead lies along its edge
        (100.0, 100.0, 104.0, 104.0),  # only the lead's start touches a corner
    ],
)
def test_native_pin_wall_refuses_edge_and_corner_contact(wall):
    page = _page("free")
    anchor, rotation, lead = _seat(page, rail=False)
    assert lead == ((100, 100), (100.0, 70.0)), lead
    # The historical interior question says no positive-length interior run.
    assert not dc._lead_hits_pin_wall(lead, [wall])
    # Native placement asks printed-ink contact: edge and corner are refusals.
    assert dc._flag_lead_refusal(
        page.ctx, "GND", page.ground, anchor, rotation, lead, [wall],
    ) == "pin-wall"


def test_non_native_lateral_takes_first_grid_step_when_only_grazing():
    page = _page("free")
    bare = NS(profile=page.ctx.profile)
    point = page.point
    anchor = (100.0, 90.0)
    router = dc._Router(
        grid=5, residue=(0, 0), boxes=[], bounds=(0, 0, 200, 200),
    )
    # The first +5 side shift runs along the wall's top edge; a tighter second
    # step would hit the interior, so only the historical interior test may let
    # the first grid cell through on this non-native page.
    graze = (101.0, 94.0, 104.0, 95.0)
    selected = dc._lateral_flag_lead(
        bare, page.placed, "GND", page.ground, "U.1", point, anchor, 1.0,
        router, set(), (), (), lambda _anchor, _hang: True,
        pin_walls=(graze,),
    )
    assert selected is not None
    new_anchor, lead = selected
    assert lead == (
        (100, 100), (100.0, 95.0), (105.0, 95.0), (105.0, 90.0),
    ), lead
    assert new_anchor == (105.0, 90.0)


def test_native_rail_wall_branch_stays_out_of_service_strict(monkeypatch):
    page = _page("pin")
    reserved = (115.0, 90.0)
    page.router.reserved = {reserved: "SIG"}
    page.router.reserve_strict = False
    monkeypatch.setattr(dc, "_service_channels", lambda _ctx: True)
    # Isolate the rail selector's own new wall branch from its pin fallback.
    monkeypatch.setattr(
        dc, "_flag_pin_lead",
        lambda *_args, **_kwargs: (page.point, None, -1.0, []),
    )
    _anchor, _rotation, lead = _seat(page, rail=True)
    assert lead is None, lead


@pytest.mark.parametrize("rail", [False, True])
@pytest.mark.parametrize("axis", [None, (1.0, 0.0)])
def test_pin_wall_does_not_authorize_a_new_vertical_detour_without_a_vertical_axis(
    monkeypatch, rail, axis,
):
    page = _page("pin")
    # The straight vertical run is blocked by the pin stroke. Prevent the
    # horizontal ladder from finishing before it reaches that refusal, leaving
    # the one-grid vertical detour geometrically free but not authorized.
    for box in [(102, 99, 108, 101), (92, 99, 98, 101)]:
        page.solids.append(box)
        page.bodies.append(box)
    monkeypatch.setattr(dc, "_pin_direction", lambda *_: axis)
    if rail:
        monkeypatch.setattr(dc, "_flag_pin_lead", lambda *a, **k: (page.point, None, -1.0, []))
    _, _, lead = _seat(page, rail=rail)
    assert lead is None, lead


def test_non_native_straight_rail_still_needs_no_pin_direction(monkeypatch):
    page = _page("free", native=False)
    monkeypatch.setattr(dc, "_pin_direction", lambda *_: pytest.fail("unexpected orientation read"))
    assert _seat(page, rail=True)[2] == ((100, 100), (100.0, 75.0))
