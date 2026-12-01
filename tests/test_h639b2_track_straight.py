"""H639B-2: a flattened KiCad arc is not an exact straight TrackSegment."""

from __future__ import annotations

from test_r3_kicad_malformed import _board

from boardwise.core.geometry import Point, TrackSegment
from boardwise.parsers.kicad import read_kicad_board


def test_the_default_keeps_old_positional_construction_straight():
    segment = TrackSegment("s", None, 1, Point(0.0, 0.0), Point(10.0, 0.0), 2.0)

    assert segment.straight is True
    assert segment.length == 10.0


def test_kicad_segments_and_flattened_arcs_carry_different_straightness(tmp_path):
    path = _board(
        tmp_path,
        '(segment (start 0 0) (end 10 0) (layer "F.Cu") (width 0.25)'
        ' (net "GND") (uuid "line"))\n'
        '(arc (start 10 0) (mid 5 5) (end 0 10) (layer "F.Cu") (width 0.25)'
        ' (net "GND") (uuid "bend"))',
    )

    board = read_kicad_board(path)
    ordinary = [track for track in board.tracks if track.id == "line"]
    flattened = [track for track in board.tracks if track.id.startswith("bend#")]

    assert len(ordinary) == 1
    assert ordinary[0].straight is True
    assert flattened
    assert all(track.straight is False for track in flattened)
    assert all(track.net == "GND" for track in flattened)
