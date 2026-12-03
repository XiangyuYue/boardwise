"""Task 703: a foreign net's anti-pad is not a reference-plane split.

``pcb-hs-cross-split`` (200B) measures 「which part of this segment has ground
copper under it」, and that measurement was right. What it lacked was a
**cause** classification: every uncovered stretch was filed as a split, so a
USB pair hopping over the D− via's clearance void — and CANL over an XT30 pad's
anti-pad — was reported as a P1 crossing a plane gap.

The public contract this file pins (:doc:`tasks/703_cross_split_antipad.md` §3):

* a new audit list :attr:`TrackCoverage.clearances` (default empty) and a new
  kind :data:`BREAK_CLEARANCE`, which **never** appears in ``breaks`` and never
  raises the rule;
* an uncovered stretch is a clearance only when **all three** of its sample
  points (start, mid, end) lie in the *same void of the same pour*, that void
  holds a via or pad **centre**, and that object's net differs from the pour's;
* no length threshold is introduced anywhere: long splits, stretches spanning
  several voids, keepouts with no object centre and same-net vias all stay
  :data:`BREAK_GAP`.

The counter-examples come first: the four ways a void is *not* an anti-pad.
"""

from __future__ import annotations

import pytest

from boardwise.core.geometry import (
    BoardGeometry,
    LayerInfo,
    NetGeometry,
    NetMeta,
    PadGeometry,
    Point,
    PourShape,
    StackupEntry,
    TrackSegment,
    ViaGeometry,
)
from boardwise.core.highspeed import (
    BREAK_BOUNDARY,
    BREAK_CLEARANCE,
    BREAK_GAP,
    STATUS_MEASURED,
    TrackCoverage,
    measure_track_coverage,
)
from boardwise.rules.pcb.base import PcbReviewContext
from boardwise.rules.pcb.highspeed import CrossSplit

RULE_ID = "pcb-hs-cross-split"

#: Same four-layer stack as ``tests/test_200b_cross_split.py``: a bottom trace
#: (2) references Inner2 (16), a real, splittable signal layer.
LAYERS = {
    1: LayerInfo(layer_id=1, name="Top Layer", layer_type="SIGNAL"),
    15: LayerInfo(layer_id=15, name="Inner1", layer_type="PLANE"),
    16: LayerInfo(layer_id=16, name="Inner2", layer_type="SIGNAL"),
    2: LayerInfo(layer_id=2, name="Bottom Layer", layer_type="SIGNAL"),
}

STACKUP = [
    StackupEntry(layer_id=1, z_index=1000),
    StackupEntry(layer_id=15, z_index=1002),
    StackupEntry(layer_id=16, z_index=1004),
    StackupEntry(layer_id=2, z_index=9000),
]


def _point(x: float, y: float) -> Point:
    return Point(x, y)


def _rect(x0: float, y0: float, x1: float, y1: float) -> list[Point]:
    return [_point(x0, y0), _point(x1, y0), _point(x1, y1), _point(x0, y1)]


def _disc(cx: float, cy: float, radius: float, sides: int = 16) -> list[Point]:
    """A void that reads like the round anti-pad a via's clearance actually is."""
    import math

    return [
        _point(
            cx + radius * math.cos(2 * math.pi * index / sides),
            cy + radius * math.sin(2 * math.pi * index / sides),
        )
        for index in range(sides)
    ]


def _track(track_id: str, start, end, net: str, layer: int = 2) -> TrackSegment:
    return TrackSegment(
        id=track_id, net=net, layer_id=layer, start=_point(*start), end=_point(*end), width=8.0
    )


def _pour(pour_id: str, net: str, layer: int, ring, voids=(), kind="poured") -> PourShape:
    rings = [list(ring)] + [list(void) for void in voids]
    return PourShape(
        id=pour_id, net=net, layer_id=layer, kind=kind, points=list(ring), rings=rings
    )


def _via(via_id: str, net: str, x: float, y: float) -> ViaGeometry:
    return ViaGeometry(id=via_id, net=net, x=x, y=y, hole_diameter=12.0, via_diameter=24.0)


def _pad(pad_id: str, net: str, x: float, y: float, size: float = 60.0) -> PadGeometry:
    return PadGeometry(
        id=pad_id,
        component="XT30",
        pin_number="1",
        net=net,
        footprint_layer_id=1,
        effective_layer_ids=[1, 15, 16, 2],
        x=x,
        y=y,
        width=size,
        height=size,
        hole_diameter=40.0,
        plated=True,
    )


def _board(tracks, pours, nets, vias=(), pads=(), meta=()) -> BoardGeometry:
    board = BoardGeometry(source="synthetic", layers=dict(LAYERS), stackup=list(STACKUP))
    board.nets = {name: NetGeometry(name=name) for name in nets}
    board.net_meta = {item.name: item for item in meta}
    board.pours = list(pours)
    board.tracks = list(tracks)
    board.vias = list(vias)
    board.pads = list(pads)
    for track in board.tracks:
        geoms = board.nets.setdefault(track.net, NetGeometry(name=track.net))
        geoms.tracks.append(track)
    return board


def _filled_band(void_ring):
    """One pour spanning the segment with exactly the given void(s) cut into it."""
    return _pour("p1", "GND", 16, _rect(-100, -100, 1100, 100), voids=void_ring)


# ---------------------------------------------------------------------------
# 1. the four ways a void is *not* an anti-pad — all stay BREAK_GAP
# ---------------------------------------------------------------------------


def test_a_void_with_no_object_centre_is_still_a_gap():
    """The 200B case, unchanged: a hand-drawn slot is a split, not an anti-pad.

    ``tests/test_200b_cross_split.py::test_a_void_in_the_pour_is_read_as_a_gap``
    is the same geometry — that test must not have moved. Here it is re-asked
    with an **empty** via/pad set so the new sieve has nothing to exempt.
    """
    track = _track("t1", (0, 0), (1000, 0), "USB_D+")
    board = _board(
        [track],
        [_filled_band([_rect(400, -50, 600, 50)])],
        ["USB_D+", "GND"],
    )
    coverage = measure_track_coverage(board, track)

    assert coverage.status == STATUS_MEASURED
    assert [item.kind for item in coverage.breaks] == [BREAK_GAP]
    assert coverage.breaks[0].at.x == pytest.approx(500.0)
    assert coverage.clearances == []
    assert len(CrossSplit().check(PcbReviewContext(board=board))) == 1


def test_a_same_net_via_in_the_void_is_still_a_gap():
    """A GND via sits *in* GND copper — the pour was not cut for it."""
    track = _track("t2", (0, 0), (1000, 0), "USB_D+")
    board = _board(
        [track],
        [_filled_band([_rect(400, -50, 600, 50)])],
        ["USB_D+", "GND"],
        vias=[_via("v1", "GND", 500.0, 0.0)],
    )
    coverage = measure_track_coverage(board, track)

    assert [item.kind for item in coverage.breaks] == [BREAK_GAP]
    assert coverage.clearances == []
    assert len(CrossSplit().check(PcbReviewContext(board=board))) == 1


def test_a_via_with_no_net_name_is_not_known_foreign():
    """「not attributed」 is not 「foreign」: no net, no exemption."""
    track = _track("t3", (0, 0), (1000, 0), "USB_D+")
    board = _board(
        [track],
        [_filled_band([_rect(400, -50, 600, 50)])],
        ["USB_D+", "GND"],
        vias=[_via("v1", None, 500.0, 0.0)],
    )
    coverage = measure_track_coverage(board, track)

    assert [item.kind for item in coverage.breaks] == [BREAK_GAP]
    assert coverage.clearances == []


def test_a_foreign_object_outside_the_void_does_not_exempt_it():
    """The centre must be *in* the void: a nearby CANL pad exempts nothing."""
    track = _track("t4", (0, 0), (1000, 0), "USB_D+")
    board = _board(
        [track],
        [_filled_band([_rect(400, -50, 600, 50)])],
        ["USB_D+", "GND", "CANL"],
        pads=[_pad("u1-1", "CANL", 500.0, 90.0)],
    )
    coverage = measure_track_coverage(board, track)

    assert [item.kind for item in coverage.breaks] == [BREAK_GAP]
    assert coverage.clearances == []


def test_a_stretch_spanning_two_voids_is_not_exempted():
    """Two touching anti-pads are two holes, not one — the middle is bare copper
    gone between them, so this stays a split (no per-void 「小缝忽略」)."""
    track = _track("t5", (0, 0), (1000, 0), "USB_D+")
    board = _board(
        [track],
        [_filled_band([_rect(300, -50, 500, 50), _rect(500, -50, 700, 50)])],
        ["USB_D+", "GND", "USB_D-"],
        vias=[_via("v1", "USB_D-", 400.0, 0.0), _via("v2", "USB_D-", 600.0, 0.0)],
    )
    coverage = measure_track_coverage(board, track)

    assert [item.kind for item in coverage.breaks] == [BREAK_GAP]
    assert coverage.clearances == []
    assert len(CrossSplit().check(PcbReviewContext(board=board))) == 1


def test_a_long_split_between_two_pours_is_not_exempted():
    """300 mil of bare laminate between two pours: a plain split, no threshold."""
    track = _track("t6", (0, 0), (1000, 0), "USB_D+")
    board = _board(
        [track],
        [
            _pour("p1", "GND", 16, _rect(-100, -100, 400, 100)),
            _pour("p2", "GND", 16, _rect(700, -100, 1100, 100)),
        ],
        ["USB_D+", "GND", "USB_D-"],
        vias=[_via("v1", "USB_D-", 200.0, 0.0)],
    )
    coverage = measure_track_coverage(board, track)

    assert [item.kind for item in coverage.breaks] == [BREAK_GAP]
    assert coverage.breaks[0].at.x == pytest.approx(550.0)
    assert coverage.clearances == []


def test_a_boundary_between_touching_pours_is_unchanged_by_a_nearby_via():
    """703 does not touch the boundary reading: copper changing owner still fires."""
    track = _track("t7", (0, 0), (1000, 0), "USB_D+")
    board = _board(
        [track],
        [
            _pour("p1", "GND", 16, _rect(-100, -100, 500, 100)),
            _pour("p2", "GND", 16, _rect(500, -100, 1100, 100)),
        ],
        ["USB_D+", "GND", "USB_D-"],
        vias=[_via("v1", "USB_D-", 500.0, 0.0)],
    )
    coverage = measure_track_coverage(board, track)

    assert [item.kind for item in coverage.breaks] == [BREAK_BOUNDARY]
    assert coverage.clearances == []
    assert len(CrossSplit().check(PcbReviewContext(board=board))) == 1


# ---------------------------------------------------------------------------
# 2. the anti-pad itself — USB via and XT30 pad
# ---------------------------------------------------------------------------


def test_usb_trace_over_a_foreign_vias_anti_pad_is_silent():
    """USB_D+ hops the D− via's round clearance void: audit only, no row."""
    track = _track("t8", (0, 0), (1000, 0), "USB_D+")
    board = _board(
        [track],
        [_filled_band([_disc(500.0, 0.0, 60.0)])],
        ["USB_D+", "GND", "USB_D-"],
        vias=[_via("v1", "USB_D-", 500.0, 0.0)],
    )
    coverage = measure_track_coverage(board, track)

    assert coverage.status == STATUS_MEASURED
    assert coverage.breaks == []
    assert [item.kind for item in coverage.clearances] == [BREAK_CLEARANCE]
    clearance = coverage.clearances[0]
    assert clearance.at.x == pytest.approx(500.0)
    assert clearance.before == (0,) and clearance.after == (0,)
    assert len(coverage.runs) == 2
    assert CrossSplit().check(PcbReviewContext(board=board)) == []


def test_canl_over_an_xt30_pad_anti_pad_is_silent():
    """A rect void around a foreign through-hole pad is the same category.

    ``CAN_L`` carries no high-speed token, so it is a subject only because the
    file **declares** ``CAN_H/CAN_L`` as ``DP2`` — the same path the real
    report took. The control below is the same board with the XT30 pad taken
    away: then the void is a real split and the rule fires, so this test cannot
    pass by the rule simply ignoring the net.
    """
    meta = [
        NetMeta(name="CAN_H", diff_pair="DP2", diff_positive=False),
        NetMeta(name="CAN_L", diff_pair="DP2", diff_positive=True),
    ]
    track = _track("t9", (0, 0), (1000, 0), "CAN_L")
    pours = [_filled_band([_rect(430, -70, 570, 70)])]
    nets = ["CAN_H", "CAN_L", "GND", "XT30_V+"]

    board = _board(
        [track], pours, nets, pads=[_pad("u1-1", "XT30_V+", 500.0, 0.0)], meta=meta
    )
    coverage = measure_track_coverage(board, track)

    assert coverage.breaks == []
    assert len(coverage.clearances) == 1
    assert coverage.clearances[0].at.x == pytest.approx(500.0)
    assert CrossSplit().check(PcbReviewContext(board=board)) == []

    control = _board([track], pours, nets, meta=meta)
    assert [item.kind for item in measure_track_coverage(control, track).breaks] == [
        BREAK_GAP
    ]
    assert len(CrossSplit().check(PcbReviewContext(board=control))) == 1


def test_two_separate_anti_pads_are_two_clearances_and_no_break():
    """Each void is its own stretch; both are audit rows, neither is a split."""
    track = _track("t10", (0, 0), (1000, 0), "USB_D+")
    board = _board(
        [track],
        [_filled_band([_disc(300.0, 0.0, 50.0), _disc(700.0, 0.0, 50.0)])],
        ["USB_D+", "GND", "USB_D-"],
        vias=[_via("v1", "USB_D-", 300.0, 0.0), _via("v2", "USB_D-", 700.0, 0.0)],
    )
    coverage = measure_track_coverage(board, track)

    assert coverage.breaks == []
    assert [round(item.at.x) for item in coverage.clearances] == [300, 700]
    assert CrossSplit().check(PcbReviewContext(board=board)) == []


# ---------------------------------------------------------------------------
# 3. a real split next to an anti-pad: one break, one audit row
# ---------------------------------------------------------------------------


def test_a_real_gap_beside_an_anti_pad_reports_only_the_gap():
    """The row counts the split and nothing else; the clearance stays audit-only.

    The evidence line that *names* the excluded clearance is not added in 703:
    ``rules/pcb/highspeed.py``'s bytes are pinned by the rule-body digest in
    ``tests/test_126a_pcb_review_plumbing.py``, and 703's file domain stops at
    ``core/highspeed.py``. What is pinned here is the contract's requirement —
    the row exists for the gap, counts one break, and says nothing about a
    clearance.
    """
    track = _track("t11", (0, 0), (1000, 0), "USB_D+")
    board = _board(
        [track],
        [
            _pour("p1", "GND", 16, _rect(-100, -100, 300, 100), voids=[_disc(150.0, 0.0, 50.0)]),
            _pour("p2", "GND", 16, _rect(600, -100, 1100, 100)),
        ],
        ["USB_D+", "GND", "USB_D-"],
        vias=[_via("v1", "USB_D-", 150.0, 0.0)],
    )
    coverage = measure_track_coverage(board, track)

    assert [item.kind for item in coverage.breaks] == [BREAK_GAP]
    assert coverage.breaks[0].at.x == pytest.approx(450.0)
    assert [item.kind for item in coverage.clearances] == [BREAK_CLEARANCE]
    assert coverage.clearances[0].at.x == pytest.approx(150.0)

    findings = CrossSplit().check(PcbReviewContext(board=board))
    assert len(findings) == 1
    row = findings[0]
    assert row.rule_id == RULE_ID and row.severity == "WARN"
    assert "共 1 处断点" in row.message
    assert "clearance" not in row.message
    text = " | ".join(row.evidence)
    assert "gap" in text and "(450.0, 0.0) mil" in text
    # The anti-pad's own coordinate is not in the row: it is not a break.
    assert "(150.0, 0.0) mil" not in text
    assert "boundary" not in text


def test_a_top_only_smd_pad_does_not_exempt_a_void_on_the_reference_layer():
    """The pad's copper is on Top (1); the split is on Inner2 (16).

    A top-side SMD part can neither create nor justify a void in a plane two
    layers below it, so the object is only a candidate anti-pad when the
    reference layer is in its own copper reading.
    """
    track = _track("t13", (0, 0), (1000, 0), "USB_D+")
    top_pad = _pad("u2-1", "USB_D-", 500.0, 0.0, size=20.0)
    top_pad.effective_layer_ids = [1]
    top_pad.hole_diameter = None
    top_pad.plated = None
    board = _board(
        [track],
        [_filled_band([_rect(400, -50, 600, 50)])],
        ["USB_D+", "GND", "USB_D-"],
        pads=[top_pad],
    )
    coverage = measure_track_coverage(board, track)

    assert [item.kind for item in coverage.breaks] == [BREAK_GAP]
    assert coverage.clearances == []
    assert len(CrossSplit().check(PcbReviewContext(board=board))) == 1


def test_a_bottom_only_pad_does_not_exempt_a_void_on_an_inner_layer():
    """Bottom (2) is not the reference either: the same rule, the other face."""
    track = _track("t14", (0, 0), (1000, 0), "USB_D+")
    bottom_pad = _pad("u3-1", "USB_D-", 500.0, 0.0, size=20.0)
    bottom_pad.effective_layer_ids = [2]
    bottom_pad.hole_diameter = None
    bottom_pad.plated = None
    board = _board(
        [track],
        [_filled_band([_rect(400, -50, 600, 50)])],
        ["USB_D+", "GND", "USB_D-"],
        pads=[bottom_pad],
    )
    coverage = measure_track_coverage(board, track)

    assert [item.kind for item in coverage.breaks] == [BREAK_GAP]
    assert coverage.clearances == []
    assert len(CrossSplit().check(PcbReviewContext(board=board))) == 1


def test_a_void_belonging_to_a_third_pour_does_not_exempt_the_stretch():
    """The void must be cut into a pour that **bounds** the stretch.

    Here the uncovered 400..600 mil is one void of a third pour that covers
    nothing of the line (its void spans the pour's whole height), with a
    foreign **all-layer** via in it. The copper on the two sides belongs to two
    other pours, so this void is not the reason the return path stops: it stays
    a split, and only the pour-set filter can tell.
    """
    track = _track("t15", (0, 0), (1000, 0), "USB_D+")
    board = _board(
        [track],
        [
            _pour("p1", "GND", 16, _rect(-100, -100, 400, 100)),
            _pour("p2", "GND", 16, _rect(600, -100, 1100, 100)),
            _pour("p3", "GND", 16, _rect(400, -100, 600, 100), voids=[_rect(400, -50, 600, 50)]),
        ],
        ["USB_D+", "GND", "USB_D-"],
        vias=[_via("v1", "USB_D-", 500.0, 0.0)],
    )
    coverage = measure_track_coverage(board, track)

    assert [item.kind for item in coverage.breaks] == [BREAK_GAP]
    assert coverage.clearances == []


# ---------------------------------------------------------------------------
# 4. the audit list's own shape
# ---------------------------------------------------------------------------


def test_clearances_default_to_empty_and_never_enter_breaks():
    """Every coverage record — covered, clear, silent — starts with no audit rows."""
    coverage = TrackCoverage()
    assert coverage.clearances == [] and coverage.breaks == []

    track = _track("t12", (0, 0), (1000, 0), "USB_D+")
    continuous = _board(
        [track],
        [_pour("p1", "GND", 16, _rect(-100, -100, 1100, 100))],
        ["USB_D+", "GND", "USB_D-"],
        vias=[_via("v1", "USB_D-", 1200.0, 0.0)],
    )
    measured = measure_track_coverage(continuous, track)
    assert (measured.status, measured.breaks, measured.clearances) == (
        STATUS_MEASURED,
        [],
        [],
    )
