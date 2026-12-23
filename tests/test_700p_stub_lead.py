"""700P: a boundary stub may not ride the pin's own lead line either.

700O proved where 700N's `wire-on-pin-line` came from and left the route alone:
the 17 units along `C11.1`'s lead were **not** `_route`'s answer (it already
detours) but the boundary stub — `segments[20]` of the rejected page,
`(1045,240) → (1075,240)`, produced by `_name_one_net` / `_stub_leg_hits`.

`_stub_leg_hits` is the boundary stub's whole electrical/clearance verdict and it
had six rules: a far end on a foreign run, a leg over a foreign pin tip, a leg
collinear with the island's own runs, a body, another part's extent, a text.  The
pin's **lead line** — the very thing `readability` calls `wire-on-pin-line` and
`_route` already measures as key 9 — was not among them, so a stub could lie on
it and still be stamped *clear* and win.

What this batch pins, and nothing else:

* the C11.1 shape: a leg along the pin's own lead is **not** clear, while the
  same six flags, the same six-element return and the same key order stay put;
* a caller that passes no leads — every call outside `_name_one_net` — keeps the
  old answer exactly (`leads` defaults to empty);
* at search level, a clear way out that shares no run with a lead is taken, so
  the 17-unit stub is not produced when the page has an alternative;
* with no alternative the least-damaging stub is still drawn, but the search
  **says so** — it is not a silent "clear" (700O's own reading of 「不假干净」).
"""

from __future__ import annotations

import pytest

from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile
from boardwise.engines import islandlayout as il

#: 700N's rejected geometry, verbatim (see `evidence/700o/REPORT.md`):
#: `C11.1`'s tip, the far end of its 17-unit lead (the lead runs *into* the part,
#: which is why a stub going +x rides it), and the point the stub reached —
#: ``tip + IslandBudget().stub``.
C11_TIP = (1045.0, 240.0)
C11_LEAD_END = (1062.0, 240.0)
C11_LEAD = ("C11.1", (C11_TIP, C11_LEAD_END))
STUB_END = (1075.0, 240.0)
#: A foreign pin tip that walls off the pin's own escape (`C11.1` points −x).
BLOCK_LEFT = ("D3.2", (1015.0, 240.0))
#: Foreign tips that wall off both vertical ways out at every rung the ladder
#: tries, leaving only the lead-riding +x stub.
BLOCK_UP = ("R9.2", (1045.0, 270.0))
BLOCK_DOWN = ("R10.2", (1045.0, 210.0))


# --------------------------------------------------------------------- the model


def _profile() -> SymbolProfile:
    """`C11` as the island sees it: a part whose pin 1 points −x, lead into body.

    The body sits to the +x side (``1062`` onward), so the 17 units from the tip
    to ``1062`` are that pin's **lead** and a stub leaving +x at the default
    ``IslandBudget().stub`` rides all 17 of them.
    """
    return SymbolProfile(
        symbol_ref="R_LEAD",
        body=(1062.0, 233.0, 1075.0, 247.0),
        pins=[SymbolPin(number="1", tip=C11_TIP, direction="left", length=17.0)],
    )


def _field(leads, extra_tips=()) -> il._Field:
    return il._Field(
        extents=(), bodies=(), pins=tuple(extra_tips), leads=tuple(leads),
    )


def _name_one_net(field: il._Field):
    """One crossing net named at `C11.1`, through the production entry."""
    book = {"R_LEAD": _profile()}
    circuit = CircuitSpec(
        parts=[SpecPart(id="C11", symbol_ref="R_LEAD")],
        nets=[SpecNet(id="VOUT", cls="signal", members=["C11.1"])],
    )
    pin = il.IslandPin("C11", "1")
    block = il.IslandBlock(island_id="700p", role="test", anchor="C11")
    clear = il._name_one_net(
        block, il.IslandNet("VOUT", (pin,), crossing=True), [pin],
        tips={pin: C11_TIP}, poses={"C11": SymbolPose(rotation=0)}, book=book,
        circuit=circuit, field=field, others=(), budget=il.IslandBudget(),
        occupied=[], own_runs=[], hard_boxes=[],
        foreign_runs=[], ground_domains=frozenset(), single_pin=False,
        attach_hint=pin,
    )
    paths = [[tuple(point) for point in segment.points] for segment in block.segments]
    return clear, paths, list(block.notes)


def _lead_overlap(points) -> float:
    return sum(
        il._run_overlap(a, b, C11_TIP, C11_LEAD_END)
        for a, b in zip(points, points[1:])
    )


# ------------------------------------------------- the six flags, lead included


def test_a_stub_along_a_lead_is_not_clear() -> None:
    """The C11.1 leg, judged by `_stub_leg_hits` itself.

    Flag 3 (index 2 — the collinear one `_add_boundary_names` calls rule 2) is
    where the lead overlap is read: "a run lying on a run this pin's drawing
    already owns" is the same sentence as "a run lying on the island's own run",
    one object over, and folding it in is what keeps the six flags and their
    order untouched.  Before 700P the tuple was all-``False`` here.
    """
    hits = il._stub_leg_hits(
        [(C11_TIP, STUB_END)], STUB_END,
        foreign_runs=(), foreign_tips=(), own_runs=(), hard_boxes=(),
        others=(), texts=(), lead_lines=(C11_LEAD,),
    )
    assert hits == (False, False, True, False, False, False), hits
    assert len(hits) == 6, hits


def test_without_leads_the_six_flags_are_what_they_were() -> None:
    """Old calls unchanged: `leads` defaults to empty, so the same leg is clear.

    Every caller outside `_name_one_net` (and every test written before this
    batch) passes no leads; if the new constraint had been made mandatory or
    spelled as a seventh flag, this call and the shape above would move.
    """
    assert il._stub_leg_hits(
        [(C11_TIP, STUB_END)], STUB_END,
        foreign_runs=(), foreign_tips=(), own_runs=(), hard_boxes=(),
        others=(), texts=(),
    ) == (False, False, False, False, False, False)
    # A leg doubling back on the island's own run is still refused by the same
    # flag, with no lead in sight — that is the sentence the fold reuses.
    own = [(C11_TIP, C11_LEAD_END)]
    assert il._stub_leg_hits(
        [(C11_TIP, STUB_END)], STUB_END,
        foreign_runs=(), foreign_tips=(), own_runs=own, hard_boxes=(),
        others=(), texts=(),
    ) == (False, False, True, False, False, False)


def test_the_other_five_flags_keep_their_positions() -> None:
    """Each remaining rule still lands on its own slot, lead or no lead.

    Cheap on purpose: one box per object, one leg each, so a fold that had
    shifted the tuple or re-ordered the keys would show up as a wrong bool here
    rather than only on a page.
    """
    leg = [(C11_TIP, (C11_TIP[0] - 100.0, C11_TIP[1]))]
    far = leg[0][1]
    #: A 10x10 box straddling the leg's middle (not its end): `_crosses` measures a
    #: run through a box's **interior**, so a box the run merely stops at says
    #: nothing.
    box = (leg[0][1][0] + 45.0, 235.0, leg[0][1][0] + 55.0, 245.0)
    base = dict(foreign_runs=(), foreign_tips=(), own_runs=(), hard_boxes=(),
                others=(), texts=(), lead_lines=(C11_LEAD,))
    assert il._stub_leg_hits(leg, far, **{**base, "foreign_runs": leg})[0] is True
    assert il._stub_leg_hits(
        leg, far, **{**base, "foreign_tips": (("R1.1", (far[0], far[1])),)},
    )[1] is True
    assert il._stub_leg_hits(leg, far, **{**base, "hard_boxes": (box,)})[3] is True
    assert il._stub_leg_hits(leg, far, **{**base, "others": (("R2", box),)})[4] is True

    class _Text:
        bbox = box

    assert il._stub_leg_hits(leg, far, **{**base, "texts": (_Text(),)})[5] is True
    # ...and the lead flag fires on the same leg shape without touching them.
    assert il._stub_leg_hits(
        [(C11_TIP, STUB_END)], STUB_END, **base,
    ) == (False, False, True, False, False, False)


# ------------------------------------------------------------ the search itself


def test_a_clear_way_out_that_does_not_ride_the_lead_is_taken() -> None:
    """`C11.1`'s own escape is walled off, so the answer used to be the lead.

    700N's shape exactly: the −x way out ends on `D3.2`'s tip, the radial +x way
    is open and rides `C11.1`'s lead for 17 units.  With the lead read as a
    refusal the search must find another way out — any other way out — and the
    page must not carry a conductor on the pin's line.
    """
    clear, paths, notes = _name_one_net(
        _field((C11_LEAD,), (BLOCK_LEFT,)),
    )
    assert clear is True, (paths, notes)
    assert paths, notes
    for points in paths:
        assert _lead_overlap(points) == 0.0, (points, "still rides C11.1's lead")
    assert paths != [[C11_TIP, STUB_END]], paths


def test_with_no_other_way_out_the_stub_is_kept_and_says_so() -> None:
    """No clear way out at all: the least-damaging stub, but never silent.

    The lead-riding +x stub is still drawn — a name with a wire under it says
    more than a name with a gap — but the search reports that it found nothing
    clear and names the net, so a reader is told rather than handed a "clear"
    stub that the gate refuses.  Before 700P this returned ``clear is True``.
    """
    clear, paths, notes = _name_one_net(
        _field((C11_LEAD,), (BLOCK_LEFT, BLOCK_UP, BLOCK_DOWN)),
    )
    assert clear is False, (paths, notes)
    assert paths == [[C11_TIP, STUB_END]], paths
    assert _lead_overlap(paths[0]) == 17.0
    assert any("least-damaging" in note for note in notes), notes
    assert any("VOUT" in note for note in notes), notes


if __name__ == "__main__":  # pragma: no cover - manual probe
    raise SystemExit(pytest.main([__file__, "-q"]))


# ------------------------------------- wp-b-cross: stub true-crossing on foreign runs


def test_stub_leg_true_crossing_penalty_breaks_clear_tie() -> None:
    """T1a (wp-b-cross-r2): soft cross penalty breaks ties after key 5, inside key 8.

    Both ``+x`` (pin own escape) and ``-x`` straight stubs are clear on every
    ``key[:-1]`` key.  ``+x`` crosses the foreign run at x=1022 and lands at
    x=1030 (8 units past the crossing >= grid 5); ``-x`` does not cross.  With
    the cross term in key 8, ``min`` over clear picks ``-x``; without it (M1)
    all nine keys tie at 0 and first-seen ``+x`` wins through the wire.
    """
    tip = (1000.0, 500.0)
    prof = SymbolProfile(
        symbol_ref="R_CROSS",
        body=(960.0, 485.0, 985.0, 515.0),
        pins=[SymbolPin(number="1", tip=tip, direction="right", length=15.0)],
    )
    book = {"R_CROSS": prof}
    circuit = CircuitSpec(
        parts=[SpecPart(id="R1", symbol_ref="R_CROSS")],
        nets=[SpecNet(id="N_X", cls="signal", members=["R1.1"])],
    )
    pin = il.IslandPin("R1", "1")
    foreign = [((1022.0, 480.0), (1022.0, 520.0))]
    cross_legs = [(tip, (1030.0, 500.0))]
    assert il._legs_cross_foreign_runs(cross_legs, (1030.0, 500.0), foreign, 5.0) is True
    # Same crossing geometry, far barely past the wire (< one grid step): unpenalized.
    assert il._legs_cross_foreign_runs(
        cross_legs, (1024.0, 500.0), foreign, 5.0,
    ) is False

    block = il.IslandBlock(island_id="t1a", role="test", anchor="R1")
    clear = il._name_one_net(
        block, il.IslandNet("N_X", (pin,), crossing=True), [pin],
        tips={pin: tip}, poses={"R1": SymbolPose(rotation=0)}, book=book,
        circuit=circuit, field=_field((), ()), others=(),
        budget=il.IslandBudget(), occupied=[], own_runs=[], hard_boxes=[],
        foreign_runs=foreign, ground_domains=frozenset(), single_pin=False,
        attach_hint=pin,
    )
    paths = [[tuple(point) for point in segment.points] for segment in block.segments]
    assert clear is True, (paths, list(block.notes))
    assert paths, block.notes
    crossings = [
        (a, b) for pts in paths for a, b in zip(pts, pts[1:])
        for s, t in foreign if il._true_crossing(a, b, s, t)
    ]
    assert crossings == [], (paths, crossings)


def test_cross_penalty_ranked_after_key5_hard_part_overlap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """T1b (wp-b-cross-r2): cross penalty must not outrank hard key 5 box overlap.

    Mirrors 700q's ``LED_K`` x ``R8`` mechanism: ``+x`` crosses a foreign run
    (soft S-11) but its label box is clean (key 5 == 0); every non-crossing
    direction has its label box overlapping ``others`` part extent (key 5 == 1).
    The search must tolerate the soft cross to avoid putting the label on the
    part.  If cross moves back to flag 0 / key 0 (mutation M2, wp-b-cross A),
    ``+x`` gets key 0 == 1, clear becomes empty and ``best`` picks a key 0 == 0,
    key 5 == 1 label-on-part seat instead.
    """
    tip = (1000.0, 500.0)
    extent = (1045.0, 543.0, 1055.0, 547.0)  # off y=500 and x=1000 leg lines
    box_clean = (1040.0, 460.0, 1060.0, 470.0)
    box_on_part = (1040.0, 540.0, 1060.0, 550.0)
    assert not il._overlaps(box_clean, extent)
    assert il._overlaps(box_on_part, extent)

    def fake_name_box(net_id, end, direction, budget):
        return box_clean if abs(direction[1]) <= 1e-9 and direction[0] > 0 else box_on_part

    monkeypatch.setattr(il, "_name_box", fake_name_box)
    prof = SymbolProfile(
        symbol_ref="R_CROSS2",
        body=(960.0, 485.0, 985.0, 515.0),
        pins=[SymbolPin(number="1", tip=tip, direction="right", length=15.0)],
    )
    book = {"R_CROSS2": prof}
    circuit = CircuitSpec(
        parts=[SpecPart(id="R1", symbol_ref="R_CROSS2")],
        nets=[SpecNet(id="LED_K", cls="signal", members=["R1.1"])],
    )
    pin = il.IslandPin("R1", "1")
    foreign = [((1022.0, 480.0), (1022.0, 520.0))]
    block = il.IslandBlock(island_id="t1b", role="test", anchor="R1")
    clear = il._name_one_net(
        block, il.IslandNet("LED_K", (pin,), crossing=True), [pin],
        tips={pin: tip}, poses={"R1": SymbolPose(rotation=0)}, book=book,
        circuit=circuit, field=_field((), ()), others=(("R8", extent),),
        budget=il.IslandBudget(), occupied=[], own_runs=[], hard_boxes=[],
        foreign_runs=foreign, ground_domains=frozenset(), single_pin=False,
        attach_hint=pin,
    )
    assert clear is True, (block.labels, block.notes)
    assert block.labels, block.notes
    assert not il._overlaps(block.labels[0].bbox, extent), (
        "label box was pushed onto part extent to avoid a soft cross",
        block.labels[0].bbox,
    )
    paths = [[tuple(point) for point in segment.points] for segment in block.segments]
    legs = [(a, b) for pts in paths for a, b in zip(pts, pts[1:])]
    assert any(
        il._true_crossing(a, b, s, t) for a, b in legs for s, t in foreign
    ), paths


def test_stub_leg_endpoint_touch_is_not_a_true_crossing() -> None:
    """T2 (wp-b-cross-r2): endpoint meetings stay non-crosses; six flags unchanged.

    Pins the division of labour after r2: ``_true_crossing`` ignores endpoint
    T/L meetings, ``_stub_leg_hits`` keeps its original six flags (flag 0 only
    checks ``far`` on a foreign run, NOT leg-interior true crosses), and ``far``
    landing on a foreign run still trips flag 0.
    """
    # (a) Foreign wire endpoint T-meets interior of leg 1; far off the wire.
    legs_a = [((0.0, 0.0), (0.0, 40.0)), ((0.0, 40.0), (-30.0, 40.0))]
    far_a = (-30.0, 40.0)
    foreign_a = [((0.0, 20.0), (25.0, 20.0))]
    assert not il._on_run(foreign_a[0][0], foreign_a[0][1], far_a)
    assert not il._legs_cross_foreign_runs(legs_a, far_a, foreign_a, 5.0)
    assert il._stub_leg_hits(
        legs_a, far_a,
        foreign_runs=foreign_a, foreign_tips=(), own_runs=(),
        hard_boxes=(), others=(), texts=(),
    ) == (False, False, False, False, False, False)

    # (b) L-shaped shared corner at (0, 40), no overlapping stretch.
    legs_b = [((0.0, 0.0), (0.0, 40.0)), ((0.0, 40.0), (-30.0, 40.0))]
    far_b = (-30.0, 40.0)
    foreign_b = [((0.0, 40.0), (25.0, 40.0))]
    assert not il._legs_cross_foreign_runs(legs_b, far_b, foreign_b, 5.0)
    assert il._stub_leg_hits(
        legs_b, far_b,
        foreign_runs=foreign_b, foreign_tips=(), own_runs=(),
        hard_boxes=(), others=(), texts=(),
    ) == (False, False, False, False, False, False)

    # (c) Pure interior true cross: cross helper True, but flag 0 stays False.
    legs_c = [((0.0, 0.0), (0.0, 30.0)), ((0.0, 30.0), (50.0, 30.0))]
    far_c = (50.0, 30.0)
    foreign_c = [((-40.0, 22.0), (40.0, 22.0))]
    assert not il._on_run(foreign_c[0][0], foreign_c[0][1], far_c)
    assert il._true_crossing(legs_c[0][0], legs_c[0][1], *foreign_c[0])
    assert il._legs_cross_foreign_runs(legs_c, far_c, foreign_c, 5.0) is True
    hits_c = il._stub_leg_hits(
        legs_c, far_c,
        foreign_runs=foreign_c, foreign_tips=(), own_runs=(),
        hard_boxes=(), others=(), texts=(),
    )
    assert hits_c == (False, False, False, False, False, False), hits_c

    # (d) Legacy behaviour kept: far landing on a foreign run still trips flag 0.
    far_on = il._stub_leg_hits(
        [((0.0, 0.0), (0.0, 40.0))], (0.0, 40.0),
        foreign_runs=[((-20.0, 40.0), (20.0, 40.0))],
        foreign_tips=(), own_runs=(), hard_boxes=(), others=(), texts=(),
    )
    assert far_on[0] is True, far_on


def test_name_one_net_avoids_foreign_run_crossing_and_consumes_stub_leg_hits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """T3 (wp-b-cross-r2): production _name_one_net consumes cross penalty in _stub_cost.

    ``C11.1`` tip (1045, 240) points -x; a vertical foreign conductor at x=1030
    crosses every -x straight rung strictly inside both segments, with ``far``
    15 units past the crossing (>= grid 5).  Spies on _legs_cross_foreign_runs
    prove the production search calls it and uses its verdict to pick a path
    that does not cross the foreign wire.
    """
    real_cross = il._legs_cross_foreign_runs
    cross_calls = []

    def cross_spy(legs, far, foreign_runs, grid):
        result = real_cross(legs, far, foreign_runs, grid)
        cross_calls.append((list(legs), far, result))
        return result

    monkeypatch.setattr(il, "_legs_cross_foreign_runs", cross_spy)
    foreign = [((1030.0, 200.0), (1030.0, 280.0))]
    book = {"R_LEAD": _profile()}
    circuit = CircuitSpec(
        parts=[SpecPart(id="C11", symbol_ref="R_LEAD")],
        nets=[SpecNet(id="VOUT", cls="signal", members=["C11.1"])],
    )
    pin = il.IslandPin("C11", "1")
    block = il.IslandBlock(island_id="wpbcross", role="test", anchor="C11")
    clear = il._name_one_net(
        block, il.IslandNet("VOUT", (pin,), crossing=True), [pin],
        tips={pin: C11_TIP}, poses={"C11": SymbolPose(rotation=0)}, book=book,
        circuit=circuit, field=_field((C11_LEAD,), ()), others=(),
        budget=il.IslandBudget(), occupied=[], own_runs=[], hard_boxes=[],
        foreign_runs=foreign, ground_domains=frozenset(), single_pin=False,
        attach_hint=pin,
    )
    assert len(cross_calls) > 0, "_name_one_net -> _stub_cost must call cross helper"
    assert any(item[2] is True for item in cross_calls), "cross penalty never fired True"
    paths = [[tuple(point) for point in segment.points] for segment in block.segments]
    assert clear is True, (paths, list(block.notes))
    assert paths, block.notes
    crossings = [
        (pts, (a, b), (s, t))
        for pts in paths
        for a, b in zip(pts, pts[1:])
        for s, t in foreign
        if il._true_crossing(a, b, s, t)
    ]
    assert crossings == [], (paths, crossings)
