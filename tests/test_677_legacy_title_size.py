"""677: the shelf packer's title-block carve **is** the real table (700x180).

Before 677, :data:`boardwise.engines.layout.TITLE_BLOCK` re-typed task 006's
estimate — ``330x110`` at the bottom-right — while
:data:`boardwise.core.pageframe.TITLE_BLOCK_SIZE` states the block the sheet
symbol really draws (``700x180``; 530g/634A measured it from the ``.epro2``
``TABLE`` and from ``evidence/521/521_page.svg``).  The estimate is a strict
*subset* of the real table, so the packer started its first shelf at
``y = 140`` inside a band the table already covers, the router treated
``(459..839, 10..190)`` as free copper space, and every ``*_ON_TITLE_BLOCK``
ruler only fired inside the smaller carve.

These tests pin the disease, not a passing value:

* the carve equals ``pageframe.TITLE_BLOCK_SIZE`` (M1: re-typing 330x110 reds);
* the carve's edges are the block's public inset, and ``layout`` carries **no
  second copy of the numbers** — the single-source check reads the module's own
  AST (M2: writing 700/180 twice reds);
* behaviour: a point that the real table covers but the old carve did not is
  reported, and the first shelf starts above the real table's top edge.
"""

from __future__ import annotations

import ast
from pathlib import Path

from boardwise.core import pageframe
from boardwise.core.model import DesignModel
from boardwise.engines import layout as L

LAYOUT_SOURCE = Path(L.__file__)


def _size_of_carve() -> tuple[float, float]:
    x0, y0, x1, y1 = L.TITLE_BLOCK
    return (x1 - x0, y1 - y0)


# ---------------------------------------------------------------- the datum


def test_the_carve_is_the_real_block_size() -> None:
    """700x180 is the block's measured size, and the carve is exactly it (M1)."""
    assert _size_of_carve() == pageframe.TITLE_BLOCK_SIZE == (700.0, 180.0)


def test_the_carve_edges_are_the_block_inset_at_the_bottom_right() -> None:
    """The block is anchored to the corner and inset only from the two edges it
    touches (pageframe's own geometry): right edge ``W - margin``, bottom
    ``margin``, left = right - width, top = bottom + height."""
    x0, y0, x1, y1 = L.TITLE_BLOCK
    margin = pageframe.BLADE_WIDTH_DEFAULT
    assert margin == L.FRAME
    assert x1 == L.SHEET_WIDTH - margin
    assert y0 == margin
    assert x1 - x0 == pageframe.TITLE_BLOCK_SIZE[0]
    assert y1 - y0 == pageframe.TITLE_BLOCK_SIZE[1]


def test_the_size_is_derived_not_re_typed() -> None:
    """Single source of truth, asserted on the module's own AST (M2).

    A value-only check cannot catch a second copy of ``700``/``180`` — it would
    agree with itself.  So the assignment to ``TITLE_BLOCK`` must *name*
    ``pageframe.TITLE_BLOCK_SIZE`` and may carry no numeric literal of its own
    for the two dimensions.  Re-typing the numbers in this module (the exact
    regression 669/672 left behind) reds here even though the values match.
    """
    tree = ast.parse(LAYOUT_SOURCE.read_text(encoding="utf-8"))
    assignments = [
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(getattr(target, "id", None) == "TITLE_BLOCK" for target in node.targets)
    ]
    assert len(assignments) == 1, "TITLE_BLOCK must be assigned exactly once"
    source = ast.unparse(assignments[0])
    assert "pageframe.TITLE_BLOCK_SIZE" in source, source
    numbers = {
        node.value
        for node in ast.walk(assignments[0])
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float))
        and not isinstance(node.value, bool)
    }
    assert not ({700.0, 180.0, 330.0, 110.0} & {float(value) for value in numbers}), source


# ---------------------------------------------------------------- behaviour


def test_a_pinless_part_inside_the_real_table_is_reported() -> None:
    """(500, 150) is inside the real 700x180 table but outside the old 330x110
    carve: the old ruler let it pass, the real one reports it (M1)."""
    model = DesignModel()
    placement = L.Placement("MH9", 500.0, 150.0, None)
    violations = L.validate_full(model, [placement], [], {}, annotation_anchors=[])
    assert [v.code for v in violations] == ["PLACEMENT_ON_TITLE_BLOCK"], violations


def test_the_first_shelf_starts_above_the_real_table() -> None:
    """``row_y`` is ``TITLE_BLOCK[3] + BOX_GAP`` = 220, so a box whose own top
    edge sits BOX_PAD above its origin lands at 220 + 20 = 240 (was 160 under
    the 330x110 carve).  The formula is *not* touched here: only the datum it
    reads changed."""
    offsets = {"U1": {"1": (0.0, 0.0), "2": (20.0, 0.0)}}
    placements, _rows = L._pack(offsets, ["U1"])
    assert placements[0].y == 240.0
    assert placements[0].y == (
        L.TITLE_BLOCK[3] + L.BOX_GAP + L.BOX_PAD
    ) - 0.0
