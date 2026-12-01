"""H639B-2: flattened arc chords are evidence gaps, not exact copper hops."""

from __future__ import annotations

from test_550_pcb_net_path import _board, _pad, _track

from boardwise.core.geometry import Point, TrackSegment
from boardwise.core.netpath import CONNECTED, INDETERMINATE, find_net_path


def _chord() -> TrackSegment:
    return TrackSegment(
        id="arc#0", net="N1", layer_id=1,
        start=Point(5.0, 0.0), end=Point(95.0, 0.0), width=10.0,
        straight=False,
    )


def test_an_arc_chord_cannot_claim_a_connection_or_a_clean_negative():
    board = _board(
        pads=(_pad("R1", "1", "N1", 0, 0), _pad("R2", "1", "N1", 100, 0)),
        tracks=(_chord(),),
    )

    result = find_net_path(board, "R1.1", "R2.1")

    assert result.verdict == INDETERMINATE
    assert result.path == []
    assert [row["code"] for row in result.unknown] == ["arc_chord_geometry_unsupported"]
    assert result.unknown[0]["id"] == "arc#0"


def test_a_real_straight_path_still_wins_with_the_arc_gap_disclosed():
    board = _board(
        pads=(_pad("R1", "1", "N1", 0, 0), _pad("R2", "1", "N1", 100, 0)),
        tracks=(
            _chord(),
            _track("line", "N1", 1, (5.0, 0.0), (95.0, 0.0)),
        ),
    )

    result = find_net_path(board, "R1.1", "R2.1")

    assert result.verdict == CONNECTED
    assert result.path
    assert [row["code"] for row in result.unknown] == ["arc_chord_geometry_unsupported"]


def test_an_exact_track_keeps_the_old_clean_positive_answer():
    board = _board(
        pads=(_pad("R1", "1", "N1", 0, 0), _pad("R2", "1", "N1", 100, 0)),
        tracks=(_track("line", "N1", 1, (5.0, 0.0), (95.0, 0.0)),),
    )

    result = find_net_path(board, "R1.1", "R2.1")

    assert result.verdict == CONNECTED
    assert result.unknown == []
