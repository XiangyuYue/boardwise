"""Test a power flag with all twelve straight seats obstructed.

The pins use the local coordinates in the flyback power island. A synthetic
occupied row blocks the first two elbows. The old leftward fallback put the
HVDC name one unit inside the transformer body.
"""

from __future__ import annotations

from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile
from boardwise.engines import islandlayout as il

#: 712D's measured frame, verbatim in the island's own units.
TIP = (10.0, 35.0)
#: The elbow 712D scored all-zero: 15 out along the pin axis, then 30 to +x.
CORNER = (10.0, 20.0)
END = (40.0, 20.0)
#: The transformer's extent: what the straight-left flag row landed on.
T1_EXTENT = (-30.5, 35.0, 20.0, 115.0)
#: `Q1`'s body, which closes every straight downward rung.
Q1_BODY = (-30.0, -20.0, 14.5, 20.0)
#: A name already placed before this net: closes the inner elbows.
PRIOR_SEAT = (30.0, 41.0, 52.0, 46.0)
# The nearest left seat hits the body. Only the longer stubs reach T1.3.
FOREIGN_TIPS = (("T1.2", (20.0, 35.0)), ("T1.3", (-30.0, 35.0)))
#: `T1.1`'s drawn lead, into the body — the straight upward rung rides it.
LEAD = ("T1.1", (TIP, (10.0, 50.0)))
#: The elbow's second leg: the page's +x (712D's 「向右」).
TURN = (1.0, 0.0)
FLAG_REF = "PWR-HVDC"
FLAG_BODY = (-5.5, 0.0, 5.5, 10.5)


# ------------------------------------------------------------------- the model


def _transformer() -> SymbolProfile:
    """`T1` as the island sees it: pin 1 points down, its lead into the body."""
    return SymbolProfile(
        symbol_ref="XFMR",
        title="XFMR",
        body=(-10.0, 0.0, 10.0, 60.0),
        pins=[SymbolPin(number="1", tip=(0.0, 0.0), direction="down")],
    )


def _flag() -> SymbolProfile:
    """A flag profile: a glyph box and **no pins**, how the module spots a flag."""
    return SymbolProfile(symbol_ref=FLAG_REF, title=FLAG_REF, body=FLAG_BODY, pins=[])


def _walled_field() -> il._Field:
    return il._Field(
        extents=(("T1", T1_EXTENT),),
        bodies=(),
        pins=FOREIGN_TIPS,
        leads=(LEAD,),
    )


def _name_one_net(
    *,
    attach_hint: il.IslandPin | None,
    pins: list[il.IslandPin] | None = None,
    tips: dict[il.IslandPin, tuple[float, float]] | None = None,
    field: il._Field | None = None,
    others=(("T1", T1_EXTENT),),
    hard_boxes=(Q1_BODY,),
    occupied=(PRIOR_SEAT,),
) -> tuple[bool, list[list[tuple[float, float]]], il.IslandBlock]:
    """One crossing `HVDC` net named at its `T1.1` blob, through production."""
    pin = il.IslandPin("T1", "1")
    pins = [pin] if pins is None else pins
    tips = {pin: TIP} if tips is None else tips
    book = {"XFMR": _transformer(), FLAG_REF: _flag()}
    block = il.IslandBlock(island_id="712e", role="test", anchor="T1")
    clear = il._name_one_net(
        block,
        il.IslandNet("HVDC", tuple(pins), crossing=True),
        list(pins),
        tips=tips,
        poses={"T1": SymbolPose(rotation=0)},
        book=book,
        circuit=CircuitSpec(
            parts=[SpecPart(id="T1", symbol_ref="XFMR")],
            nets=[SpecNet(id="HVDC", cls="power", members=["T1.1"])],
        ),
        field=_walled_field() if field is None else field,
        others=tuple(others),
        budget=il.IslandBudget(),
        occupied=list(occupied),
        own_runs=[],
        hard_boxes=list(hard_boxes),
        foreign_runs=[],
        ground_domains=frozenset(),
        single_pin=False,
        attach_hint=attach_hint,
    )
    paths = [[tuple(point) for point in segment.points] for segment in block.segments]
    return clear, paths, block


def _seat(direction, anchor) -> il.Box:
    return il._flag_seat(_flag(), direction, anchor, "HVDC")[1]


# ------------------------------------------- the elbow, one flag and one turn


def test_a_walled_flag_turns_one_elbow_out_of_the_wall() -> None:
    """Straight refused everywhere: the flag turns once and sits at the far end.

    The first leg is on the pin's own axis (``-y``), the turn is a right angle,
    and the flag is recorded at the elbow's far end with the seat `_flag_seat`
    gives that direction — one flag symbol, no label, and no note, because the
    answer is a clear way out and not a downgrade.
    """
    clear, paths, block = _name_one_net(attach_hint=None)
    assert clear is True
    assert paths == [[TIP, CORNER, END]], paths
    assert block.notes == [], block.notes

    assert block.labels == []
    assert len(block.power_symbols) == 1, block.power_symbols
    symbol = block.power_symbols[0]
    assert symbol.net == "HVDC"
    assert (symbol.x, symbol.y) == END
    assert block.power_boxes == [_seat(TURN, END)]


def test_the_elbow_is_clear_on_the_leg_rules_and_the_box_keys() -> None:
    """"Clear" is the production measurement, not this test's opinion.

    The six leg flags of `_stub_leg_hits` are all ``False`` for the whole path,
    and the chosen seat overlaps neither the parts' extents (key 5) nor the name
    already placed (key 7).  A flag brings no host-printed row, so the label row
    key is structurally 0 (`wire_name_box` is the label's key).
    """
    _clear, _paths, block = _name_one_net(attach_hint=None)
    points = block.segments[0].points
    far = points[-1]
    hits = il._stub_leg_hits(
        list(zip(points, points[1:])), far,
        foreign_runs=(), foreign_tips=FOREIGN_TIPS, own_runs=[],
        hard_boxes=[Q1_BODY], others=(), texts=[], lead_lines=(LEAD,),
    )
    assert hits == (False,) * 6, hits

    seat = block.power_boxes[0]
    assert not any(il._overlaps(seat, extent) for _id, extent in (("T1", T1_EXTENT),))
    assert not any(il._overlaps(seat, other) for other in (PRIOR_SEAT,))


def test_the_712d_straight_left_seat_is_the_overlap_this_replaces() -> None:
    """The defect, measured: the left straight's seat lands on the transformer.

    `HVDC` on the straight left stub is ``(10,35) -> (-20,35)`` and its flag box
    reaches into `T1_EXTENT` — `readability`'s `text-overlap`, the finding 712D
    recorded on the page.  The elbow's seat is outside that extent, which is why
    the first test above can call its answer clear.
    """
    left = _seat((-1.0, 0.0), (-20.0, 35.0))
    assert il._overlaps(left, T1_EXTENT)
    assert left[3] - 54.5 == 1.0  # T1 body's lower edge in the local frame


# ----------------------------------------------- straights keep their priority


def test_a_clear_straight_is_taken_without_any_bend() -> None:
    """Straight wins: an unobstructed pin keeps its 30-long first rung.

    This is the control that keeps the new branch a repair.  Nothing walls the
    pin here, so the search must answer with the two-point stub at the first
    rung and no note — not an elbow.
    """
    clear, paths, block = _name_one_net(
        attach_hint=None,
        field=il._Field(extents=(), bodies=(), pins=(), leads=(LEAD,)),
        others=(), hard_boxes=(), occupied=(),
    )
    assert clear is True
    assert paths == [[TIP, (10.0, 5.0)]], paths
    assert block.notes == [], block.notes
    assert (block.power_symbols[0].x, block.power_symbols[0].y) == (10.0, 5.0)
    assert block.labels == []


def test_a_straight_attempt_with_another_attach_point_is_not_bent() -> None:
    """The caller walks the ends first; a hinted attempt stays straight.

    With two local pins and `T1.1` named as the attach point, the caller is
    still trying straight ways out one end at a time, so the same wall must give
    the old ``False`` and the least-damaging straight stub.  The elbow belongs
    to the final fallback (``attach_hint is None``), not to every attempt.
    """
    other = il.IslandPin("R1", "2")
    pin = il.IslandPin("T1", "1")
    clear, paths, block = _name_one_net(
        attach_hint=pin,
        pins=[pin, other],
        tips={pin: TIP, other: (200.0, 200.0)},
    )
    assert clear is False
    assert paths == [[TIP, (-20.0, 35.0)]], paths
    assert any("no clear way out" in note for note in block.notes), block.notes


def test_a_turn_that_is_not_clear_does_not_claim_a_way_out() -> None:
    """No clean elbow either: the search says so instead of laundering it.

    The same wall, but the horizontal escape is now closed at every rung (a
    wide placed name to +x, the transformer extent to -x).  The one-elbow branch
    must find nothing clear, return ``False`` and keep the note; a version that
    bent anyway would be buying a finding, not fixing one.
    """
    clear, paths, block = _name_one_net(
        attach_hint=None,
        others=(("T1", (-200.0, 35.0, 20.0, 115.0)),),
        occupied=((25.0, 10.0, 120.0, 46.0),),
    )
    assert clear is False
    assert len(paths) == 1 and len(paths[0]) == 2, paths
    assert any("no clear way out" in note for note in block.notes), block.notes
