"""Task 705: a pair found by the **net-name heuristic** is an ``INFO``, not a ``WARN``.

The field case: an external board's phase-current sense nets ``IU+``/``IU-``,
``IV+``/``IV-``, ``IW+``/``IW-`` are matched by
:func:`~boardwise.core.highspeed.identify_diff_pairs`' suffix heuristic and came
back as three equal-length ``WARN``s. They are not a declared differential pair,
so the length comparison is **not** a defect a reviewer must act on.

The contract 705 lands (task book §③):

* ``reading.source == "declared"`` → unchanged: a >5.0 mil skew or a different
  layer set is a ``WARN``.
* ``reading.source == "heuristic"`` → the **same measurement and the same
  row**, at ``INFO``, with the evidence saying out loud that a name suffix is
  weak evidence and the row does not claim a differential defect.
* the wording never tells an ``INFO`` row 「超过才 WARN」; each source states its
  own mapping.

Nothing here adds a list of net names, infers frequency or current type, or
changes pairing / measurement / the 5.0 mil threshold — the last two tests are
the negative controls for exactly that (the same geometry under other names
behaves identically, and a declared pair of the same shape keeps its ``WARN``).
"""

from __future__ import annotations

import pytest

from boardwise.core.geometry import (
    BoardGeometry,
    NetGeometry,
    NetMeta,
    Point,
    TrackSegment,
    ViaGeometry,
)
from boardwise.core.highspeed import (
    DIFFPAIR_SKEW_MIL,
    identify_diff_pairs,
    measure_diff_pair,
)
from boardwise.rules.pcb.base import PcbReviewContext
from boardwise.rules.pcb.highspeed import DiffPairSkew

SKEW_ID = "pcb-hs-diffpair-skew"

#: The three phase-current sense pairs of the field board, and their copper.
PHASES = (("IU", 100.0, 118.0), ("IV", 100.0, 126.0), ("IW", 100.0, 140.0))


def _track(track_id: str, net: str, layer_id: int | None, length: float, y: float = 0.0):
    return TrackSegment(
        id=track_id,
        net=net,
        layer_id=layer_id,
        start=Point(0.0, y),
        end=Point(length, y),
        width=6.0,
    )


def _board(tracks=(), vias=(), declared=()) -> BoardGeometry:
    board = BoardGeometry(source="synthetic")
    board.tracks = list(tracks)
    board.vias = list(vias)
    nets: dict[str, NetGeometry] = {}
    for track in board.tracks:
        if track.net:
            nets.setdefault(track.net, NetGeometry(name=track.net)).tracks.append(track)
    for via in board.vias:
        if via.net:
            nets.setdefault(via.net, NetGeometry(name=via.net)).vias.append(via)
    board.nets = nets
    for group, positive, names in declared:
        for name in names:
            board.net_meta[name] = NetMeta(
                name=name, diff_pair=group, diff_positive=(name == positive)
            )
    return board


def _phase_tracks(prefixes=("IU", "IV", "IW"), lengths=None) -> list[TrackSegment]:
    """One positive/negative track per phase, on layer 1, ``y`` staggered."""
    table = {prefix: (positive, negative) for prefix, positive, negative in PHASES}
    table["HS"] = (100.0, 118.0)
    if lengths is not None:
        table.update(lengths)
    rows: list[TrackSegment] = []
    for index, prefix in enumerate(prefixes):
        positive, negative = table[prefix]
        rows.append(_track(f"{prefix}-p", f"{prefix}+", 1, positive, 10.0 * index))
        rows.append(
            _track(f"{prefix}-n", f"{prefix}-", 1, negative, 10.0 * index + 5.0)
        )
    return rows


def _rows(board: BoardGeometry) -> list:
    return DiffPairSkew().check(PcbReviewContext(board=board))


# ---------------------------------------------------------------------------
# 1. the field shape: three suffix-matched phase pairs, three INFO rows
# ---------------------------------------------------------------------------


def test_the_three_phase_pairs_are_all_info_and_none_is_a_warn():
    board = _board(tracks=_phase_tracks())

    pairs = identify_diff_pairs(board)
    assert [(pair.group, pair.source) for pair in pairs] == [
        ("IU", "heuristic"),
        ("IV", "heuristic"),
        ("IW", "heuristic"),
    ]

    rows = _rows(board)
    assert len(rows) == 3, "the same three rows the measurement produced before 705"
    assert [row.severity for row in rows] == ["INFO", "INFO", "INFO"]
    assert not [row for row in rows if row.severity == "WARN"]
    assert [row.rule_id for row in rows] == [SKEW_ID] * 3


def test_an_info_row_keeps_the_measurement_the_source_and_the_layer_reading():
    """705 changes the severity, not what was measured or listed."""
    board = _board(tracks=_phase_tracks())
    reading = {pair.group: measure_diff_pair(board, pair) for pair in identify_diff_pairs(board)}

    rows = {row.evidence[0].split(":")[0]: row for row in _rows(board)}
    assert set(rows) == {"IU", "IV", "IW"}
    for group, positive, negative in PHASES:
        before = reading[group]
        row = rows[group]
        assert before.source == "heuristic"
        assert before.skew_mil == pytest.approx(negative - positive)
        assert before.skew_mil > DIFFPAIR_SKEW_MIL
        text = " | ".join(row.evidence)
        assert f"正 {group}+ / 负 {group}-（heuristic）" in row.evidence[0]
        assert f"正 {before.positive_length_mil:.3f} mil" in text
        assert f"负 {before.negative_length_mil:.3f} mil" in text
        assert f"{before.skew_mil:.3f} mil" in text
        assert "逐层长度" in text, "the per-layer table travels with the row"
        assert "过孔数：正 0 / 负 0" in text
        assert row.target.net_refs == [f"{group}+", f"{group}-"]
        assert "层集合相同" in row.message


def test_an_info_row_says_weak_evidence_and_never_promises_a_warn():
    board = _board(tracks=_phase_tracks())
    rows = _rows(board)

    for row in rows:
        assert row.severity == "INFO"
        # The row states the reading *and* refuses to call it a differential defect.
        assert "超阈值" in row.message, "the measurement did cross the line"
        assert "网名启发式" in row.message
        assert "弱证据" in row.message
        assert "不足以认定差分缺陷" in row.message
        assert "不据此要求按等长整改" in row.message
        text = " | ".join(row.evidence)
        assert "超过才 WARN" not in text, "an INFO row must not say a WARN is coming"
        assert "超过只出 INFO（网名启发式" in text


# ---------------------------------------------------------------------------
# 2. negative controls: no name list, and the declared source keeps its WARN
# ---------------------------------------------------------------------------


def test_the_severity_follows_the_source_not_the_net_names():
    """The same copper under names nobody could list behaves identically."""
    lengths = {prefix: (100.0, 118.0) for prefix in ("QQ", "RR")}
    board = _board(tracks=_phase_tracks(("QQ", "RR"), lengths))

    pairs = identify_diff_pairs(board)
    assert [pair.source for pair in pairs] == ["heuristic", "heuristic"]
    rows = _rows(board)
    assert len(rows) == 2
    assert [row.severity for row in rows] == ["INFO", "INFO"]
    assert "QQ" in rows[0].evidence[0] or "RR" in rows[0].evidence[0]


def test_the_same_phase_shape_declared_is_still_a_warn():
    """The declared counterexample: identical geometry, ``WARN`` as in 200C2."""
    board = _board(
        tracks=_phase_tracks(),
        declared=[
            ("DP_U", "IU+", ["IU+", "IU-"]),
            ("DP_V", "IV+", ["IV+", "IV-"]),
            ("DP_W", "IW+", ["IW+", "IW-"]),
        ],
    )

    pairs = identify_diff_pairs(board)
    assert [(pair.group, pair.source) for pair in pairs] == [
        ("DP_U", "declared"),
        ("DP_V", "declared"),
        ("DP_W", "declared"),
    ]
    rows = _rows(board)
    assert len(rows) == 3
    assert [row.severity for row in rows] == ["WARN", "WARN", "WARN"]
    for row in rows:
        assert "编辑器声明" in row.message
        assert "网名启发式" not in row.message
        assert "超过才 WARN（宿主声明）" in " | ".join(row.evidence)


def test_a_board_with_both_sources_files_each_pair_at_its_own_severity():
    """Per-pair, not per-board: one declared pair keeps ``WARN`` beside two INFOs."""
    board = _board(
        tracks=_phase_tracks(("IU", "IV", "HS")),
        declared=[("DP_U", "IU+", ["IU+", "IU-"])],
    )

    sources = {(pair.group, pair.source) for pair in identify_diff_pairs(board)}
    assert sources == {("DP_U", "declared"), ("IV", "heuristic"), ("HS", "heuristic")}

    rows = {row.evidence[0].split(":")[0]: row for row in _rows(board)}
    assert rows["DP_U"].severity == "WARN"
    assert rows["IV"].severity == "INFO"
    assert rows["HS"].severity == "INFO"


# ---------------------------------------------------------------------------
# 3. the measurement itself is untouched
# ---------------------------------------------------------------------------


def test_the_within_tolerance_heuristic_pair_stays_silent():
    """705 lowers the severity of a hit; it does not add rows to quiet pairs."""
    lengths = {"IU": (100.0, 105.0), "IV": (100.0, 100.0), "IW": (100.0, 96.0)}
    board = _board(tracks=_phase_tracks(lengths=lengths))
    assert [pair.source for pair in identify_diff_pairs(board)] == ["heuristic"] * 3
    assert _rows(board) == []


def test_the_threshold_constant_and_layer_judgement_are_unchanged():
    """A layer-set difference alone still files a row — at the heuristic severity."""
    board = _board(
        tracks=[
            _track("p1", "IU+", 1, 100.0),
            _track("n1", "IU-", 1, 60.0, 5.0),
            _track("n2", "IU-", 2, 40.0, 5.0),
        ],
        vias=[ViaGeometry(id="v1", net="IU-", x=1.0, y=5.0)],
    )
    reading = measure_diff_pair(board, identify_diff_pairs(board)[0])

    assert DIFFPAIR_SKEW_MIL == 5.0
    assert reading.skew_mil == 0.0
    assert reading.layer_sets_differ is True
    rows = _rows(board)
    assert len(rows) == 1
    assert rows[0].severity == "INFO"
    assert "层集合不同" in rows[0].message
    assert "过孔数：正 0 / 负 1" in " | ".join(rows[0].evidence)
