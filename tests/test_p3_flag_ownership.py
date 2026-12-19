"""P3-G2a: a flag lead exemption needs the conductor's own net and direction.

The synthetic glyphs are stated directly.  The tests call the production ruler,
the native on-wire gate, the compiler's candidate ruler and the page relocation
scan; they do not copy any of those decisions into a test helper.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from boardwise.core.layoutplan import LayoutPlan, LayoutPowerSymbol, LayoutSegment
from boardwise.core.symbolprofile import SymbolProfile, flag_glyph_box
from boardwise.engines import drawcompiler, pagecompiler, readability


ANCHOR = (100.0, 100.0)


def _bar(bottom: float = 0.0) -> SymbolProfile:
    """A pin-less horizontal flag bar ending at (or above) its own anchor."""
    return SymbolProfile(
        symbol_ref="PWR-VCC",
        title="PWR-VCC",
        body=(-10.0, -30.0, 10.0, bottom),
        pins=[],
    )


def _plan(
    profile: SymbolProfile,
    flag_net: str,
    segments: list[tuple[str | None, list[tuple[float, float]]]],
) -> LayoutPlan:
    return LayoutPlan(
        segments=[
            LayoutSegment(net=net, points=list(points))
            for net, points in segments
        ],
        power_symbols=[LayoutPowerSymbol(
            symbol_ref=profile.symbol_ref,
            symbol_hash=profile.geometry_hash(),
            net=flag_net,
            x=ANCHOR[0],
            y=ANCHOR[1],
            rotation=0.0,
        )],
    )


def _ctx(profiles: dict[str, SymbolProfile], placement: str = "native-attr"):
    return SimpleNamespace(
        book=dict(profiles),
        budget=pagecompiler.PageCompileBudget(
            page_box=(0.0, 0.0, 400.0, 400.0), grid=5.0,
        ),
        presentation=SimpleNamespace(text_placement=placement),
    )


@pytest.mark.parametrize(
    ("flag_net", "wire_net", "expected"),
    [
        ("PGND", "PGND", 0),
        ("PGND", "GND", 1),
        ("PGND", "PGND1", 1),
        ("PGND", "", 1),
        ("PGND", None, 1),
    ],
)
def test_gate_uses_the_wire_net_not_the_flag_net_for_an_anchor_occupant(
    flag_net, wire_net, expected,
):
    profile = _bar()
    plan = _plan(
        profile, flag_net,
        [(wire_net, [ANCHOR, (ANCHOR[0], ANCHOR[1] + 40.0)])],
    )
    got = readability._check_flag_body_on_wire(
        plan, {profile.symbol_ref: profile},
    )
    assert len(got) == expected, [item.evidence for item in got]
    if expected:
        assert got[0].kind == readability.KIND_FLAG_BODY_ON_WIRE
        assert got[0].objects == ("powerSymbols[0]", "segments[0]")


@pytest.mark.parametrize(
    ("wire_net", "expected"),
    [("PGND", 0), ("GND", 1), ("", 1)],
)
def test_pinless_bar_separated_from_its_anchor_still_denies_foreign_occupancy(
    wire_net, expected,
):
    profile = _bar(bottom=-4.0)
    glyph = flag_glyph_box(profile, rotation=0.0, anchor=ANCHOR)
    assert glyph == (90.0, 70.0, 110.0, 96.0)
    lead = [ANCHOR, (ANCHOR[0], ANCHOR[1] + 80.0)]
    # The bar ends four units above the anchor: the anchor is separate from the
    # box but still inside the clearance band, and the rest of the run is clear.
    # This is the old pin-less shape whose anchor used to look like its own lead.
    anchor_gap, _ = readability._polyline_box_nearest([ANCHOR], glyph)
    assert anchor_gap == pytest.approx(4.0)
    assert readability._polyline_box_gap(lead[1:], glyph) >= 5.0
    plan = _plan(profile, "PGND", [(wire_net, lead)])
    got = readability._check_flag_body_on_wire(
        plan, {profile.symbol_ref: profile},
    )
    assert len(got) == expected, [item.evidence for item in got]
    if expected:
        assert "passes 4 units from the glyph" in got[0].evidence


def test_legacy_four_argument_ruler_is_the_known_own_lead_form():
    profile = _bar()
    glyph = flag_glyph_box(profile, rotation=0.0, anchor=ANCHOR)
    lead = [ANCHOR, (ANCHOR[0], ANCHOR[1] + 40.0)]
    assert readability._flag_body_offence(
        "PGND", ANCHOR, lead, glyph,
    ) is None
    assert readability._flag_body_offence(
        "PGND", ANCHOR, lead, glyph, wire_net="PGND",
    ) is None
    for wire_net in ("GND", "PGND1", "", None):
        assert readability._flag_body_offence(
            "PGND", ANCHOR, lead, glyph, wire_net=wire_net,
        ) is not None, wire_net


def test_gate_accepts_a_same_net_outward_lead_at_either_end():
    profile = _bar()
    glyph = flag_glyph_box(profile, rotation=0.0, anchor=ANCHOR)
    far = (ANCHOR[0], ANCHOR[1] + 40.0)
    for points in ([ANCHOR, far], [far, ANCHOR]):
        assert readability._flag_lead_exempt("PGND", ANCHOR, points, glyph)
        plan = _plan(profile, "PGND", [("PGND", points)])
        assert readability._check_flag_body_on_wire(
            plan, {profile.symbol_ref: profile},
        ) == []


def test_same_net_return_fold_into_the_clearance_band_is_still_reported():
    profile = _bar()
    glyph = flag_glyph_box(profile, rotation=0.0, anchor=ANCHOR)
    folded = [
        ANCHOR,
        (ANCHOR[0], ANCHOR[1] + 20.0),
        (ANCHOR[0], ANCHOR[1] + 2.0),
    ]
    assert readability._flag_body_offence(
        "PGND", ANCHOR, folded, glyph,
    ) is not None
    plan = _plan(profile, "PGND", [("PGND", folded)])
    assert len(readability._check_flag_body_on_wire(
        plan, {profile.symbol_ref: profile},
    )) == 1


@pytest.mark.parametrize("wire_net", ["GND", "", None])
def test_a_far_wire_stays_clean_even_when_its_net_is_foreign_or_unknown(wire_net):
    profile = _bar()
    glyph = flag_glyph_box(profile, rotation=0.0, anchor=ANCHOR)
    far = [
        (glyph[0] - 20.0, glyph[3] + 10.0),
        (glyph[2] + 20.0, glyph[3] + 10.0),
    ]
    assert readability._polyline_box_gap(far, glyph) >= 5.0
    plan = _plan(profile, "PGND", [(wire_net, far)])
    assert readability._check_flag_body_on_wire(
        plan, {profile.symbol_ref: profile},
    ) == []


@pytest.mark.parametrize(("gap", "expected"), [(5.0, 0), (4.9, 1)])
def test_the_existing_five_unit_boundary_is_unchanged(gap, expected):
    profile = _bar()
    glyph = flag_glyph_box(profile, rotation=0.0, anchor=ANCHOR)
    parallel = [
        (glyph[0] - 20.0, glyph[3] + gap),
        (glyph[2] + 20.0, glyph[3] + gap),
    ]
    plan = _plan(profile, "PGND", [("GND", parallel)])
    got = readability._check_flag_body_on_wire(
        plan, {profile.symbol_ref: profile},
    )
    assert len(got) == expected, [item.evidence for item in got]


@pytest.mark.parametrize(
    ("anchor", "points"),
    [
        ((20.0, 8.0), [(20.0, 8.0), (20.0, 40.0)]),
        ((19.0, 10.0), [(19.0, 10.0), (100.0, -100.0)]),
    ],
)
def test_positive_centre_dot_cannot_exempt_an_edge_run_or_body_entry(
    anchor, points,
):
    glyph = (0.0, 0.0, 20.0, 10.0)
    centre = ((glyph[0] + glyph[2]) / 2.0, (glyph[1] + glyph[3]) / 2.0)
    outward = (anchor[0] - centre[0], anchor[1] - centre[1])
    heading = (points[-1][0] - anchor[0], points[-1][1] - anchor[1])
    assert outward[0] * heading[0] + outward[1] * heading[1] > 0.0
    assert readability._polyline_box_gap(points[1:], glyph) >= 5.0
    assert not readability._flag_lead_exempt(
        "PGND", anchor, points, glyph,
    )
    assert readability._flag_body_offence(
        "PGND", anchor, points, glyph,
    ) is not None


def test_wire_ruler_separates_foreign_edges_from_this_flags_own_edges():
    profile = _bar()
    anchor = ANCHOR
    glyph = flag_glyph_box(profile, rotation=0.0, anchor=anchor)
    own_lead = [anchor, (anchor[0], anchor[1] + 40.0)]
    near = [
        (glyph[0] - 20.0, glyph[3] + 1.0),
        (glyph[2] + 20.0, glyph[3] + 1.0),
    ]
    ctx = _ctx({profile.symbol_ref: profile})

    def ruler(edges, own_edges, context=ctx):
        router = SimpleNamespace(edges=list(edges), own_edges=list(own_edges))
        return drawcompiler._flag_wire_ruler(
            context, "PGND", profile, router,
        )(anchor, 0.0)

    # The same geometry is refused in router.edges (foreign) and allowed only
    # in router.own_edges.  Losing either list's meaning fails one of the two.
    assert ruler([own_lead], []) is False
    assert ruler([], [own_lead]) is True
    assert ruler([], [near]) is False
    # Non-native pages keep the old permissive module-ladder answer.
    assert ruler([own_lead], [], _ctx({profile.symbol_ref: profile}, placement="")) is True


@pytest.mark.parametrize("wire_net", ["GND", "", None])
@pytest.mark.parametrize("bottom", [0.0, -10.0])
def test_page_relocation_refuses_a_foreign_or_unnamed_anchor_occupant_without_editing(
    wire_net, bottom,
):
    profile = _bar(bottom)
    ctx = _ctx({profile.symbol_ref: profile})
    moving = LayoutPowerSymbol(
        symbol_ref=profile.symbol_ref,
        symbol_hash=profile.geometry_hash(),
        net="PGND",
        x=ANCHOR[0],
        y=ANCHOR[1],
        rotation=0.0,
    )
    drawn = pagecompiler._Drawn(
        segments=[LayoutSegment(
            net=wire_net,
            points=[ANCHOR, (ANCHOR[0], ANCHOR[1] + 40.0)],
        )],
        symbols=[moving],
    )
    frames = {"power": (0.0, 0.0, 399.0, 399.0)}
    before = [(segment.net, list(segment.points)) for segment in drawn.segments]
    got = pagecompiler._relocate_native_flags(ctx, drawn, frames, {})
    assert isinstance(got, pagecompiler.GrammarFailure), got
    assert got.category == pagecompiler.FAILURE_LAYOUT_UNSAT
    assert got.subject == "PGND"
    assert "occupies the anchor" in got.detail
    assert f"{-bottom or 0:g} units from the glyph" in got.detail
    assert "inside the 5-unit clearance" not in got.detail
    assert "label" not in got.action.lower()
    assert "label" not in got.detail.lower()
    assert moving.net == "PGND"
    assert (moving.x, moving.y) == ANCHOR
    assert [(segment.net, list(segment.points)) for segment in drawn.segments] == before
    assert frames == {"power": (0.0, 0.0, 399.0, 399.0)}


def test_a_moving_lead_must_keep_the_same_clearance_from_other_flags():
    moving_profile = _bar()
    other_profile = SymbolProfile(
        symbol_ref="PWR-PGND",
        title="PWR-PGND",
        body=(-2.5, -2.5, 2.5, 2.5),
        pins=[],
    )
    profiles = {
        moving_profile.symbol_ref: moving_profile,
        other_profile.symbol_ref: other_profile,
    }
    ctx = _ctx(profiles)
    moving = LayoutPowerSymbol(
        symbol_ref=moving_profile.symbol_ref,
        symbol_hash=moving_profile.geometry_hash(),
        net="GND",
        x=ANCHOR[0],
        y=ANCHOR[1],
        rotation=0.0,
    )
    candidate = (160.0, 60.0)
    added = [ANCHOR, candidate]
    added_glyph = flag_glyph_box(
        moving_profile, rotation=0.0, anchor=candidate,
    )
    assert added_glyph is not None

    # This other flag's glyph lies just below the diagonal new lead: a gap of
    # about 3.05 units, never an intersection of the two boxes.
    near = LayoutPowerSymbol(
        symbol_ref=other_profile.symbol_ref,
        symbol_hash=other_profile.geometry_hash(),
        net="PGND",
        x=130.5,
        y=87.5,
        rotation=0.0,
    )
    near_glyph = flag_glyph_box(
        other_profile, rotation=0.0, anchor=(near.x, near.y),
    )
    assert near_glyph == (128.0, 85.0, 133.0, 90.0)
    assert readability._first_box_crossing(added, near_glyph) is None
    gap = readability._polyline_box_gap(added, near_glyph)
    assert 0.0 < gap < readability.FLAG_BODY_CLEARANCE

    drawn = pagecompiler._Drawn(
        segments=[], symbols=[moving, near],
    )
    frames = {"power": (0.0, 0.0, 399.0, 399.0)}
    got = pagecompiler._flag_candidate(
        ctx, drawn, frames, [], 0, moving, moving_profile,
        "power", candidate, (0.0, 0.0, 400.0, 400.0),
    )
    assert got is None

    # A distant second flag does not block the very same candidate.
    near.x, near.y = 300.0, 250.0
    got_far = pagecompiler._flag_candidate(
        ctx, drawn, frames, [], 0, moving, moving_profile,
        "power", candidate, (0.0, 0.0, 400.0, 400.0),
    )
    assert got_far is not None


def test_unknown_flag_profile_and_non_native_mover_keep_the_existing_gates():
    profile = _bar()
    missing = LayoutPlan(
        segments=[LayoutSegment(
            net="GND", points=[ANCHOR, (ANCHOR[0], ANCHOR[1] + 40.0)],
        )],
        power_symbols=[LayoutPowerSymbol(
            symbol_ref="PWR-UNKNOWN", net="PGND",
            x=ANCHOR[0], y=ANCHOR[1], rotation=0.0,
        )],
    )
    assert readability._check_flag_body_on_wire(missing, {}) == []

    ctx = _ctx({profile.symbol_ref: profile}, placement="")
    drawn = pagecompiler._Drawn(
        segments=[LayoutSegment(
            net="GND", points=[ANCHOR, (ANCHOR[0], ANCHOR[1] + 40.0)],
        )],
        symbols=[LayoutPowerSymbol(
            symbol_ref=profile.symbol_ref,
            symbol_hash=profile.geometry_hash(),
            net="PGND",
            x=ANCHOR[0], y=ANCHOR[1], rotation=0.0,
        )],
    )
    before = [(segment.net, list(segment.points)) for segment in drawn.segments]
    assert pagecompiler._relocate_native_flags(
        ctx, drawn, {"power": (0.0, 0.0, 399.0, 399.0)}, {},
    ) == []
    assert (drawn.symbols[0].x, drawn.symbols[0].y) == ANCHOR
    assert [(segment.net, list(segment.points)) for segment in drawn.segments] == before


@pytest.mark.parametrize(
    ("wire_net", "points"),
    [
        ("GND", [ANCHOR, (ANCHOR[0], ANCHOR[1] + 40.0)]),
        ("", [ANCHOR, (ANCHOR[0], ANCHOR[1] + 40.0)]),
        (None, [ANCHOR, (ANCHOR[0], ANCHOR[1] + 40.0)]),
        ("GND", [(60.0, 100.0), (140.0, 100.0)]),
        ("", [(60.0, 100.0), (140.0, 100.0)]),
        (None, [(60.0, 100.0), (140.0, 100.0)]),
    ],
)
def test_far_anchor_occupied_by_a_foreign_or_unnamed_wire_is_reported_with_the_true_gap(
    wire_net, points,
):
    profile = _bar(bottom=-10.0)
    glyph = flag_glyph_box(profile, rotation=0.0, anchor=ANCHOR)
    assert glyph == (90.0, 70.0, 110.0, 90.0)
    assert readability._polyline_box_gap(points, glyph) == pytest.approx(10.0)
    assert readability._flag_body_offence(
        "PGND", ANCHOR, points, glyph, wire_net=wire_net,
    ) is not None
    plan = _plan(profile, "PGND", [(wire_net, points)])
    got = readability._check_flag_body_on_wire(
        plan, {profile.symbol_ref: profile},
    )
    assert len(got) == 1, [item.evidence for item in got]
    assert got[0].kind == readability.KIND_FLAG_BODY_ON_WIRE
    assert got[0].objects == ("powerSymbols[0]", "segments[0]")
    evidence = got[0].evidence
    assert "anchor" in evidence
    assert "10 units from the glyph" in evidence
    assert "outside the 5-unit clearance" in evidence
    assert "inside the 5-unit clearance" not in evidence


def test_far_anchor_same_net_outward_lead_and_legacy_form_remain_clean():
    profile = _bar(bottom=-10.0)
    glyph = flag_glyph_box(profile, rotation=0.0, anchor=ANCHOR)
    far = (ANCHOR[0], ANCHOR[1] + 40.0)
    for points in ([ANCHOR, far], [far, ANCHOR]):
        assert readability._flag_lead_exempt("PGND", ANCHOR, points, glyph)
        assert readability._flag_body_offence(
            "PGND", ANCHOR, points, glyph,
        ) is None
        assert readability._flag_body_offence(
            "PGND", ANCHOR, points, glyph, wire_net="PGND",
        ) is None
    plan = _plan(profile, "PGND", [("PGND", [ANCHOR, far])])
    assert readability._check_flag_body_on_wire(
        plan, {profile.symbol_ref: profile},
    ) == []


def test_wire_ruler_refuses_a_foreign_far_anchor_occupant_for_a_pinless_bar():
    profile = _bar(bottom=-10.0)
    ctx = _ctx({profile.symbol_ref: profile})
    for points in (
        [ANCHOR, (ANCHOR[0], ANCHOR[1] + 40.0)],
        [(60.0, 100.0), (140.0, 100.0)],
    ):
        router = SimpleNamespace(
            edges=[tuple(points)], own_edges=[],
        )
        assert drawcompiler._flag_wire_ruler(
            ctx, "PGND", profile, router,
        )(ANCHOR, 0.0) is False
    router = SimpleNamespace(edges=[(ANCHOR, (100.0, 140.0))], own_edges=[])
    assert drawcompiler._flag_wire_ruler(
        _ctx({profile.symbol_ref: profile}, placement=""),
        "PGND", profile, router,
    )(ANCHOR, 0.0) is True


def test_eccentric_diagonal_lead_needs_the_old_centre_dot_and_the_boundary_exit():
    glyph = (0.0, 0.0, 20.0, 10.0)
    anchor = (20.0, 10.0)
    centre = (10.0, 5.0)
    outward = (anchor[0] - centre[0], anchor[1] - centre[1])
    bad_end = (30.0, -90.0)
    bad_heading = (bad_end[0] - anchor[0], bad_end[1] - anchor[1])
    assert outward[0] * bad_heading[0] + outward[1] * bad_heading[1] < 0.0
    assert readability._polyline_box_gap([bad_end], glyph) >= 5.0
    assert not readability._flag_lead_exempt(
        "PGND", anchor, [anchor, bad_end], glyph,
    )
    assert readability._flag_body_offence(
        "PGND", anchor, [anchor, bad_end], glyph,
    ) is not None
    good_end = (30.0, 110.0)
    good_heading = (good_end[0] - anchor[0], good_end[1] - anchor[1])
    assert outward[0] * good_heading[0] + outward[1] * good_heading[1] > 0.0
    assert readability._flag_lead_exempt(
        "PGND", anchor, [anchor, good_end], glyph,
    )
    assert readability._flag_body_offence(
        "PGND", anchor, [anchor, good_end], glyph,
    ) is None


def _flag_candidate_for(foreign):
    profile = _bar()
    ctx = _ctx({profile.symbol_ref: profile})
    moving = LayoutPowerSymbol(
        symbol_ref=profile.symbol_ref,
        symbol_hash=profile.geometry_hash(),
        net="PGND",
        x=100.0,
        y=100.0,
        rotation=0.0,
    )
    drawn = pagecompiler._Drawn(
        segments=[foreign] if foreign is not None else [],
        symbols=[moving],
    )
    frames = {"power": (0.0, 0.0, 399.0, 399.0)}
    return pagecompiler._flag_candidate(
        ctx, drawn, frames, [], 0, moving, profile, "power",
        (100.0, 60.0), (0.0, 0.0, 400.0, 400.0),
    )


@pytest.mark.parametrize(
    ("net", "points"),
    [
        ("GND", [(100.0, 80.0), (140.0, 80.0)]),
        ("", [(100.0, 80.0), (140.0, 80.0)]),
        (None, [(100.0, 80.0), (140.0, 80.0)]),
        ("GND", [(60.0, 100.0), (140.0, 100.0)]),
        ("", [(60.0, 100.0), (140.0, 100.0)]),
        (None, [(60.0, 100.0), (140.0, 100.0)]),
    ],
)
def test_candidate_lead_may_not_touch_a_foreign_or_unnamed_wire_at_any_vertex(
    net, points,
):
    lead = [(100.0, 100.0), (100.0, 60.0)]
    assert readability._segment_links([lead, points])
    assert _flag_candidate_for(
        LayoutSegment(net=net, points=list(points)),
    ) is None
    # The same page without the foreign run is a legal move.
    assert _flag_candidate_for(None) is not None


def test_candidate_lead_may_cross_a_foreign_wire_without_a_shared_vertex():
    foreign = LayoutSegment(
        net="GND", points=[(60.0, 80.0), (140.0, 80.0)],
    )
    lead = [(100.0, 100.0), (100.0, 60.0)]
    assert readability._segment_links([lead, list(foreign.points)]) == []
    assert _flag_candidate_for(None) is not None
    assert _flag_candidate_for(foreign) is not None
