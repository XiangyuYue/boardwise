"""U-05-geometry: small grids must not erase the bent label-carrier family.

The old straight rungs stay an exact prefix and smaller lattices append rungs
up to the original 60-unit reach.  The two bent rungs stay unchanged: on the
U-05 input their vertical middle run is vetoed, so they cannot substitute for
the missing straight reach.
"""

from __future__ import annotations

import hashlib

import pytest
from test_u05_page_disclosure import SPECS, _budget, _UNSAID

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.engines import drawapply, drawcompiler as dc, pagecompiler

POINT = (215.0, 680.0)
DIRECTION = (-1.0, 0.0)
GRID_5_SHA256 = "319800ebbaed3004d9a677a491400a936d85aa15b4faec7bf186f84330ebe97d"
GRID_2_5_STRAIGHT_PREFIX_SHA256 = "7004631e027b0093783b6b1412530d60ad9009ab2e75c591dfaafb9617853942"
GRID_2_5_BENT_SHA256 = "89dd575bae1485e5a0b3894723125b28a9839aa067ff449fea9e6f9dac587aa4"


def _paths(grid: float):
    return dc._local_label_paths(POINT, DIRECTION, grid)


def _digest(value) -> str:
    return hashlib.sha256(repr(value).encode("utf-8")).hexdigest()


def _aside(entry) -> float:
    path = entry[1]
    return abs(path[2][1] - path[0][1])


def test_the_five_unit_candidate_sequence_is_byte_for_byte_unchanged():
    paths = _paths(5.0)

    assert len(paths) == 34
    assert _digest(paths) == GRID_5_SHA256
    assert sorted({_aside(entry) for entry in paths if len(entry[1]) == 4}) == [5.0, 10.0]


def test_grid_2_5_extends_only_the_straight_reach():
    paths = _paths(2.5)
    straight = [entry for entry in paths if len(entry[1]) == 2]
    bent = [entry for entry in paths if len(entry[1]) == 4]

    assert len(straight) == 24
    assert _digest(straight[:12]) == GRID_2_5_STRAIGHT_PREFIX_SHA256
    assert abs(straight[-1][1][-1][0] - POINT[0]) == 60.0
    assert _digest(bent) == GRID_2_5_BENT_SHA256
    assert sorted({_aside(entry) for entry in bent}) == [2.5, 5.0]


def test_an_extreme_grid_has_a_bounded_straight_ladder():
    paths = _paths(0.25)
    straight = [entry for entry in paths if len(entry[1]) == 2]
    bent = [entry for entry in paths if len(entry[1]) == 4]

    assert len(straight) == dc.LOCAL_LABEL_RUNG_CAP == 120
    assert abs(straight[-1][1][-1][0] - POINT[0]) == 30.0
    assert len(bent) == 22
    assert sorted({_aside(entry) for entry in bent}) == [0.25, 0.5]


@pytest.fixture(scope="module")
def grid_2_5_page():
    circuit = CircuitSpec.load(SPECS / "ch343_uart.circuit.json")
    presentation = PresentationSpec.load(SPECS / "ch343_uart.presentation.json")
    book = drawapply.load_library(SPECS / "ch343_uart.library.json")
    return pagecompiler.compile_page(circuit, presentation, book, _budget(2.5))


def test_the_original_grid_2_5_input_compiles_eight_pages(grid_2_5_page):
    result = grid_2_5_page

    assert result.ok is True, [
        (failure.category, failure.subject, failure.detail)
        for failure in result.failures
    ]
    assert len(result.pages) == 8
    assert not result.failures
    assert not [note for note in result.notes if _UNSAID in note]
    assert result.notes[-1].startswith("8 legal page(s) from ")
