"""P3-G2b2: native reserved flag seats are replayed against the live picture.

Synthetic local geometry only: no evidence file, production net or page anchor.
"""

from __future__ import annotations

from types import SimpleNamespace as NS

import pytest

from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile
from boardwise.core.layoutplan import LayoutSegment
from boardwise.engines import drawcompiler as dc
from boardwise.engines import readability as rd


def _ground() -> SymbolProfile:
    return SymbolProfile(
        symbol_ref="PWR-GND", title="Ground-GND", body=(-10, -19, 10, -10),
        pins=[SymbolPin(number="1", tip=(0, 0), direction="up", length=10)],
    )


def _u() -> SymbolProfile:
    return SymbolProfile(
        symbol_ref="U", body=(-5, 10, 5, 20),
        pins=[SymbolPin(number="1", tip=(0, 0), direction="down", length=10)],
    )


def _page(*, native: bool = True):
    spec = {"grammarRef": "mixed-island"}
    if native:
        spec["textPlacement"] = "native-attr"
    point = (100.0, 100.0)
    profiles = {"U": _u()}
    ctx = NS(
        profile=profiles.__getitem__, budget=dc.CompileBudget(),
        presentation=PresentationSpec.from_dict(spec),
        circuit=NS(net=lambda _net_id: None),
    )
    placed = NS(poses={"U": SymbolPose(0, False)}, origins={"U": point})
    solids, bodies = dc._placed_flag_obstacles(ctx, placed)
    router = dc._Router(
        grid=5.0, residue=(0.0, 0.0), boxes=list(solids),
        bounds=(0.0, 0.0, 200.0, 200.0),
    )
    return NS(
        point=point, ctx=ctx, placed=placed, solids=solids, bodies=bodies,
        router=router, blocked=set(), profile=_ground(), ref="PWR-GND",
        net="GND", member="U.1",
    )


def _seat(page, rail: bool):
    if rail:
        anchor, rotation, lead, failure = dc._rail_flag_seat(
            page.ctx, page.placed, page.net, page.member, page.point,
            page.profile, page.router, page.blocked, page.solids, page.bodies,
        )
        assert failure is None and lead is not None
        return anchor, rotation, tuple(lead)
    anchor, lead, hang, _crossings = dc._flag_pin_lead(
        page.ctx, page.placed, page.net, page.profile, page.member,
        page.point, page.router, page.blocked, page.solids, page.bodies,
    )
    assert lead is not None
    return (
        anchor,
        dc._flag_rotation((0.0, hang), dc.flag_glyph_kind(page.profile)),
        tuple(lead),
    )


def _brush(page):
    line = [(110.0, 50.0), (110.0, 95.0)]
    dc._set_foreign_edges(
        page.router, [LayoutSegment(net="GND_B", points=line)], page.net,
    )
    return line


def _play_pin(page, old, ordinary: bool, monkeypatch=None):
    if monkeypatch is not None:
        monkeypatch.setattr(dc, "_coreless_group_flag_length", lambda *a, **k: None)
    page.router.flag_seats[(page.net, page.member)] = old
    segments, symbols, occupied, notes = [], [], [], []
    failure = dc._flag_pins_seats(
        page.ctx, page.placed, page.net, page.profile, page.ref,
        [(page.member, page.point)], page.router, segments, symbols,
        occupied, page.solids, page.blocked, page.bodies,
        family=dc.flag_glyph_kind(page.profile),
        ordinary_seats={(page.net, page.member)} if ordinary else set(),
        stub=False, notes=notes,
    )
    flag = symbols[0] if symbols else None
    lead = tuple(segments[0].points) if segments else None
    return NS(
        failure=failure, notes=notes, symbols=symbols,
        anchor=(flag.x, flag.y) if flag else None,
        rotation=flag.rotation if flag else None, lead=lead,
    )


def _play_rail(page, old):
    page.router.flag_seats[(page.net, page.member)] = old
    segments, symbols, occupied = [], [], []
    anchor, failure = dc._rail_flag(
        page.ctx, page.placed, page.net, NS(points=[(page.member, page.point)]),
        (page.member, page.point), page.profile, page.ref, page.router,
        segments, symbols, occupied, page.solids, page.blocked, page.bodies,
    )
    flag = symbols[0] if symbols else None
    lead = tuple(segments[0].points) if segments else None
    return NS(
        failure=failure, symbols=symbols,
        anchor=anchor or ((flag.x, flag.y) if flag else None),
        rotation=flag.rotation if flag else None, lead=lead,
    )


def _assert_axis_first_lateral(page, lost, brush):
    assert lost.failure is None, lost.failure
    assert len(lost.symbols) == 1 and lost.lead is not None
    part, _, token = page.member.partition(".")
    axis = dc._pin_direction(page.ctx, part, token, page.placed.poses)
    assert axis is not None and axis[0] == 0.0
    assert lost.lead[0] == page.point
    assert lost.lead[1] == (
        page.point[0], page.point[1] + axis[1] * page.router.grid,
    )
    glyph = dc.flag_glyph_box(
        page.profile, rotation=lost.rotation, anchor=lost.anchor,
    )
    assert rd._polyline_box_gap(brush, glyph) >= 5.0
    walls = dc._foreign_pin_lead_walls(page.ctx, page.placed, page.member)
    assert dc._flag_lead_refusal(
        page.ctx, page.net, page.profile, lost.anchor, lost.rotation,
        lost.lead, walls,
    ) is None


@pytest.mark.parametrize("ordinary", [True, False])
def test_native_pin_replay_rechecks_without_flag_walls(ordinary, monkeypatch):
    free = _page()
    old = _seat(free, rail=False)
    kept = _play_pin(free, old, ordinary, monkeypatch)
    assert kept.failure is None, kept.failure
    assert (kept.anchor, kept.rotation, kept.lead) == old
    assert not any("was dropped" in note for note in kept.notes), kept.notes

    page = _page()
    old = _seat(page, rail=False)
    brush = _brush(page)
    lost = _play_pin(page, old, ordinary, monkeypatch)
    assert any("reserved lane of U.1 was dropped" in n for n in lost.notes), lost.notes
    _assert_axis_first_lateral(page, lost, brush)
    assert (lost.anchor, lost.rotation, lost.lead) != old


def test_native_rail_replay_rechecks_nonordinary_reserved_seat():
    free = _page()
    old = _seat(free, rail=True)
    kept = _play_rail(free, old)
    assert kept.failure is None, kept.failure
    assert (kept.anchor, kept.rotation, kept.lead) == old

    page = _page()
    old = _seat(page, rail=True)
    brush = _brush(page)
    lost = _play_rail(page, old)
    _assert_axis_first_lateral(page, lost, brush)
    assert (lost.anchor, lost.rotation, lost.lead) != old


@pytest.mark.parametrize("mode", ["ordinary", "joint", "rail"])
@pytest.mark.parametrize("wrong", ["pin", "anchor"])
def test_native_replay_reconnects_both_ends(mode, wrong, monkeypatch):
    page = _page()
    anchor, angle, lead = _seat(page, rail=mode == "rail")
    if wrong == "pin":
        lead = ((page.point[0], page.point[1]-5), *lead[1:])
    else:
        lead = (*lead[:-1], (anchor[0], anchor[1]+5))
    bad = (anchor, angle, lead)
    fixed = (_play_rail(page, bad) if mode == "rail" else
             _play_pin(page, bad, mode == "ordinary", monkeypatch))
    assert fixed.failure is None and len(fixed.symbols) == 1
    assert fixed.lead[0] == page.point and fixed.lead[-1] == fixed.anchor
    if mode != "rail":
        assert any("was dropped" in note for note in fixed.notes)


@pytest.mark.parametrize("moved", [False, True])
def test_flag_only_wall_blocks_replay_unless_still_this_seat(moved, monkeypatch):
    page = _page()
    old = _seat(page, rail=False)
    anchor, angle, _ = old
    # Overlap the flag but not the lead. A previous position for this key
    # cannot authorize ignoring that wall at a different position.
    offset = 12 if moved else 0
    own = dc._flag_box(page.profile, angle, (anchor[0]+offset, anchor[1]), page.net)
    page.router.flag_seat_walls = {(page.net, page.member): own}
    page.router.flag_walls = [own] if moved else [own, (109., 54., 112., 66.)]
    lost = _play_pin(page, old, True, monkeypatch)
    assert any("was dropped" in note for note in lost.notes)


def test_legacy_rail_still_uses_the_original_body_list():
    page = _page(native=False)
    old = _seat(page, rail=True)
    page.router.flag_walls = [(94., 82., 106., 88.)]
    assert _seat(page, rail=True) == old


def test_replay_skips_only_its_own_reserved_wall_object(monkeypatch):
    page = _page()
    old = _seat(page, rail=False)
    own = dc._flag_box(page.profile, old[1], old[0], page.net)
    page.router.flag_seat_walls = {(page.net, page.member): own}
    page.router.flag_walls = [own]
    page.router.boxes = [*page.solids, own]
    kept = _play_pin(page, old, True, monkeypatch)
    assert kept.failure is None, kept.failure
    assert (kept.anchor, kept.rotation, kept.lead) == old
    assert not any("was dropped" in n for n in kept.notes), kept.notes

    page = _page()
    old = _seat(page, rail=False)
    own = dc._flag_box(page.profile, old[1], old[0], page.net)
    other = (own[0], own[1], own[2], own[3])
    assert other == own and other is not own
    page.router.flag_seat_walls = {(page.net, page.member): own}
    page.router.flag_walls = [own, other]
    page.router.boxes = [*page.solids, own, other]
    lost = _play_pin(page, old, True, monkeypatch)
    assert any("reserved lane of U.1 was dropped" in n for n in lost.notes), lost.notes
    assert lost.failure is not None or not lost.symbols or (
        (lost.anchor, lost.rotation, lost.lead) != old)


def test_native_replay_refuses_a_lead_crossing_a_foreign_pin_wall(monkeypatch):
    page = _page()
    old = _seat(page, rail=False)
    wall = (94.0, 82.0, 106.0, 88.0)
    monkeypatch.setattr(dc, "_foreign_pin_lead_walls", lambda *a, **k: (wall,))
    lost = _play_pin(page, old, True, monkeypatch)
    assert any("reserved lane of U.1 was dropped" in n for n in lost.notes), lost.notes
    assert lost.failure is not None or all(
        not dc._segment_hits_box(a, b, wall)
        for a, b in zip(lost.lead, lost.lead[1:])
    )


def test_rail_straight_fallback_sees_existing_flag_walls():
    page = _page()
    wall = (94.0, 82.0, 106.0, 88.0)
    page.router.flag_walls = [wall]
    anchor, rotation, lead, failure = dc._rail_flag_seat(
        page.ctx, page.placed, page.net, page.member, page.point,
        page.profile, page.router, page.blocked, page.solids, page.bodies,
    )
    if lead is not None:
        assert all(
            not dc._segment_hits_box(a, b, wall)
            for a, b in zip(lead, lead[1:])
        ), (anchor, rotation, lead)
    else:
        assert failure is not None


def test_seat_wire_flags_records_the_exact_own_wall_object(monkeypatch):
    page = _page()
    row = (
        page.net, page.member, page.point, page.profile, page.ref,
        "gnd", True, page.net,
    )
    monkeypatch.setattr(dc, "_wire_flag_seats", lambda *a, **k: [row])
    monkeypatch.setattr(dc, "_blocked_points", lambda *a, **k: set())
    seat = ((100.0, 75.0), 0.0, ((100.0, 100.0), (100.0, 75.0)))
    monkeypatch.setattr(dc, "_rail_flag_seat", lambda *a, **k: (*seat, None))
    walls = dc._seat_wire_flags(
        page.ctx, page.placed, {}, [page.net], page.router, page.solids,
        page.bodies, set(), {},
    )
    assert len(walls) == 1
    assert page.router.flag_seats[(page.net, page.member)] == seat
    assert page.router.flag_seat_walls[(page.net, page.member)] is walls[0]
