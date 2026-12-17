"""068Q2a: ``query_return`` keeps fill dependence separate from the CLI.

The three canonical controls come from ``tools.review_quality_068_pcb`` and
are parsed with the real ``.epru`` reader. Every other case is an in-memory
replacement of one of those boards, so the difference between the control and
the counterexample is the one record named in the test (never a second corpus).
"""

from __future__ import annotations

import copy
from dataclasses import replace

import pytest

from boardwise.core.geometry import (
    BoardGeometry,
    Point,
    PourShape,
    TrackSegment,
    index_by_net,
)
from boardwise.parsers.epru import parse_epro2
from tools.review_quality_068_pcb import write_pcb_cases
from tools.review_quality_068_return_query import query_return

_GND = "GND"
_POURED_ID = '["POURED","pour-region-1"]'


@pytest.fixture(scope="module")
def boards(tmp_path_factory: pytest.TempPathFactory) -> dict[str, BoardGeometry]:
    directory = tmp_path_factory.mktemp("pcb068q2a_query")
    paths = write_pcb_cases(directory / "cases")
    return {name: parse_epro2(path) for name, path in paths.items()}


def _rect(x0: float, y0: float, x1: float, y1: float) -> list[Point]:
    return [
        Point(x0, y0),
        Point(x1, y0),
        Point(x1, y1),
        Point(x0, y1),
    ]


def _rebuild(board: BoardGeometry, **changes: object) -> BoardGeometry:
    fields = {
        "pads": board.pads,
        "tracks": board.tracks,
        "vias": board.vias,
        "pours": board.pours,
        "arcs": board.arcs,
    }
    fields.update(changes)
    return replace(
        board,
        **fields,
        nets=index_by_net(
            fields["pads"],  # type: ignore[arg-type]
            fields["tracks"],  # type: ignore[arg-type]
            fields["vias"],  # type: ignore[arg-type]
            fields["pours"],  # type: ignore[arg-type]
            fields["arcs"],  # type: ignore[arg-type]
        ),
    )


def _with_poured(
    board: BoardGeometry, pieces: list[PourShape]
) -> BoardGeometry:
    """Replace this board's ``POURED`` pieces, keeping every declared region."""
    pours = [pour for pour in board.pours if pour.kind != "poured"] + pieces
    return _rebuild(board, pours=pours)


def _piece(
    ident: str,
    outline: list[Point],
    *,
    rings: list[list[Point]] | None = None,
    net: str = _GND,
    layer_id: int = 1,
) -> PourShape:
    return PourShape(
        id=ident,
        net=net,
        layer_id=layer_id,
        kind="poured",
        points=outline,
        rings=rings if rings is not None else [outline],
        poured_from="pour-region-1",
    )


def _flat_elements(view: dict) -> list[str]:
    return [
        element_id
        for island in view["islands"]
        for element_id in island["element_ids"]
    ]


def test_trace_is_independent_and_the_track_survives_both_views(
    boards: dict[str, BoardGeometry],
) -> None:
    result = query_return(boards["trace"], _GND, "J1.1", "J2.1")

    assert result["state"] == "independent"
    assert result["reason"] == "joined_without_poured_results"
    assert result["regions"] == 1
    assert result["results"] == 1
    assert result["without_fill"]["same_island"] is True
    assert result["with_fill"]["same_island"] is True

    without = _flat_elements(result["without_fill"])
    assert "track-bridge-1" in without
    assert "J1.1" in without and "J2.1" in without
    # Neither the declared POUR region nor its result may answer this side.
    assert "pour-region-1" not in without
    assert _POURED_ID not in without


def test_pour_is_fill_dependent_and_the_declared_region_is_excluded(
    boards: dict[str, BoardGeometry],
) -> None:
    result = query_return(boards["pour"], _GND, "J1.1", "J2.1")

    assert result["state"] == "fill_dependent"
    assert result["reason"] == "joined_only_by_poured_results"
    assert result["regions"] == 1
    assert result["results"] == 1
    assert result["without_fill"]["same_island"] is False
    assert result["with_fill"]["same_island"] is True
    assert result["with_fill"]["start_island_id"] == result["with_fill"][
        "end_island_id"
    ]

    without = _flat_elements(result["without_fill"])
    assert "pour-region-1" not in without
    assert _POURED_ID not in without
    with_fill = _flat_elements(result["with_fill"])
    assert "pour-region-1" not in with_fill
    assert _POURED_ID in with_fill


def test_missing_is_not_proven_with_no_results(
    boards: dict[str, BoardGeometry],
) -> None:
    result = query_return(boards["missing"], _GND, "J1.1", "J2.1")

    assert result["state"] == "not_proven"
    assert result["reason"] == "no_poured_results"
    assert result["regions"] == 0
    assert result["results"] == 0
    assert result["without_fill"]["same_island"] is False
    assert result["with_fill"]["same_island"] is False


def test_declared_pour_alone_does_not_join_the_terminals(
    boards: dict[str, BoardGeometry],
) -> None:
    """The 068Q1a false positive: a POUR region is intent, not result copper."""
    board = _with_poured(boards["pour"], [])
    result = query_return(board, _GND, "J1.1", "J2.1")

    assert result["regions"] == 1
    assert result["results"] == 0
    assert result["state"] == "not_proven"
    assert result["reason"] == "no_poured_results"
    assert result["with_fill"]["same_island"] is False
    assert "pour-region-1" not in _flat_elements(result["with_fill"])


def test_extra_isolated_island_does_not_decide_the_answer(
    boards: dict[str, BoardGeometry],
) -> None:
    """Two targets in one island is the criterion, not ``island_count == 1``."""
    base = next(pour for pour in boards["pour"].pours if pour.kind == "poured")
    far = _piece(
        "poured-far",
        _rect(900.0, 900.0, 1100.0, 1100.0),
    )
    board = _with_poured(boards["pour"], [base, far])

    result = query_return(board, _GND, "J1.1", "J2.1")

    assert result["results"] == 2
    assert result["state"] == "fill_dependent"
    assert result["with_fill"]["island_count"] >= 2
    assert result["with_fill"]["start_island_id"] == result["with_fill"][
        "end_island_id"
    ]


def test_split_result_pieces_may_share_an_id_without_endpoint_ambiguity(
    boards: dict[str, BoardGeometry],
) -> None:
    left = _piece(_POURED_ID, _rect(-100.0, -100.0, 100.0, 100.0))
    right = _piece(_POURED_ID, _rect(200.0, -100.0, 400.0, 100.0))
    board = _with_poured(boards["pour"], [left, right])

    result = query_return(board, _GND, "J1.1", "J2.1")

    assert result["results"] == 2
    assert result["state"] == "not_proven"
    assert result["reason"] == "poured_results_do_not_join"
    assert result["with_fill"]["same_island"] is False
    assert result["with_fill"]["start_island_id"] is not None
    assert result["with_fill"]["end_island_id"] is not None
    holders = [
        island["island_id"]
        for island in result["with_fill"]["islands"]
        if _POURED_ID in island["element_ids"]
    ]
    assert len(holders) == 2


def test_a_void_cut_through_the_result_is_not_connectivity(
    boards: dict[str, BoardGeometry],
) -> None:
    outline = _rect(-200.0, -200.0, 500.0, 200.0)
    void = _rect(-150.0, -150.0, 450.0, 150.0)
    board = _with_poured(
        boards["pour"],
        [_piece(_POURED_ID, outline, rings=[outline, void])],
    )

    result = query_return(board, _GND, "J1.1", "J2.1")

    assert result["results"] == 1
    assert result["state"] == "not_proven"
    assert result["reason"] == "poured_results_do_not_join"
    assert result["with_fill"]["same_island"] is False


def test_a_fill_sharing_the_endpoint_id_is_refused(
    boards: dict[str, BoardGeometry],
) -> None:
    base = next(pour for pour in boards["pour"].pours if pour.kind == "poured")
    board = _with_poured(boards["pour"], [replace(base, id="J1.1")])

    result = query_return(board, _GND, "J1.1", "J2.1")

    assert result["state"] == "not_proven"
    assert result["reason"] == "endpoint_id_conflict"
    assert result["invalid_endpoint"] == "start"
    assert result["with_fill"] is None
    assert result["without_fill"] is None


def test_wrong_layer_or_wrong_net_result_does_not_join(
    boards: dict[str, BoardGeometry],
) -> None:
    base = next(pour for pour in boards["pour"].pours if pour.kind == "poured")

    wrong_layer = _with_poured(
        boards["pour"], [replace(base, layer_id=2)]
    )
    layer_result = query_return(wrong_layer, _GND, "J1.1", "J2.1")
    assert layer_result["results"] == 1
    assert layer_result["reason"] == "poured_results_do_not_join"
    assert layer_result["with_fill"]["same_island"] is False

    wrong_net = _with_poured(boards["pour"], [replace(base, net="VCC")])
    net_result = query_return(wrong_net, _GND, "J1.1", "J2.1")
    assert net_result["results"] == 0
    assert net_result["reason"] == "no_poured_results"


def test_unknown_other_net_and_cross_net_duplicate_names(
    boards: dict[str, BoardGeometry],
) -> None:
    unknown = query_return(boards["pour"], _GND, "J9.1", "J2.1")
    assert unknown["reason"] == "endpoint_unknown"
    assert unknown["with_fill"] is None

    foreign_track = TrackSegment(
        id="J9.1",
        net="VCC",
        layer_id=1,
        start=Point(0.0, 0.0),
        end=Point(10.0, 0.0),
        width=10.0,
    )
    other_net = _rebuild(
        boards["pour"], tracks=boards["pour"].tracks + [foreign_track]
    )
    other = query_return(other_net, _GND, "J9.1", "J2.1")
    assert other["reason"] == "endpoint_other_net"
    assert other["with_fill"] is None

    # A duplicate name on another net must not poison the GND lookup.
    cloned = TrackSegment(
        id="J1.1",
        net="VCC",
        layer_id=1,
        start=Point(0.0, 0.0),
        end=Point(20.0, 0.0),
        width=10.0,
    )
    scoped = _rebuild(
        boards["pour"], tracks=boards["pour"].tracks + [cloned]
    )
    scoped_result = query_return(scoped, _GND, "J1.1", "J2.1")
    assert scoped_result["state"] == "fill_dependent"


def test_identical_and_unmeasured_endpoints_are_refused(
    boards: dict[str, BoardGeometry],
) -> None:
    identical = query_return(boards["trace"], _GND, "J1.1", "J1.1")
    assert identical["reason"] == "endpoints_identical"
    assert identical["with_fill"] is None
    assert identical["without_fill"] is None

    ghost = TrackSegment(
        id="ghost-track",
        net=_GND,
        layer_id=None,
        start=Point(0.0, 0.0),
        end=Point(30.0, 0.0),
        width=10.0,
    )
    board = _rebuild(
        boards["trace"], tracks=boards["trace"].tracks + [ghost]
    )
    unmeasured = query_return(board, _GND, "ghost-track", "J2.1")
    assert unmeasured["reason"] == "endpoint_not_measured"
    assert unmeasured["invalid_endpoint"] == "start"
    assert unmeasured["with_fill"] is None


def test_the_original_board_is_not_mutated(
    boards: dict[str, BoardGeometry],
) -> None:
    board = boards["pour"]
    snapshot = copy.deepcopy(board)

    query_return(board, _GND, "J1.1", "J2.1")
    query_return(board, _GND, "J9.1", "J2.1")

    assert board == snapshot
    assert [pour.kind for pour in board.pours] == ["pour", "poured"]
    assert board.net(_GND).element_count == snapshot.net(_GND).element_count


def test_result_contract_and_island_shape(
    boards: dict[str, BoardGeometry],
) -> None:
    result = query_return(boards["pour"], _GND, "J1.1", "J2.1")
    assert {"state", "reason", "net", "start", "end", "regions", "results",
            "with_fill", "without_fill"} <= set(result)
    assert result["state"] in {"independent", "fill_dependent", "not_proven"}
    assert isinstance(result["reason"], str) and result["reason"]

    for view in (result["with_fill"], result["without_fill"]):
        assert isinstance(view["same_island"], bool)
        for island in view["islands"]:
            assert {"island_id", "element_ids", "layer_ids"} <= set(island)
            assert isinstance(island["island_id"], int)
            assert all(isinstance(item, str) for item in island["element_ids"])
            assert all(isinstance(item, int) for item in island["layer_ids"])
