"""665: an upper title block is the page's **ceiling**, not its floor.

650 read `Title Block Position` into the compiler; 663 found the twin defect it
left behind.  ``_page_floor`` took the **top** edge of *every* keep-out sharing
the drawing's x-range as the y to pack up from, which is right for the bottom
corners (2 and 3) and wrong by the height of the sheet for the top ones:

======  =========================  =====  ==========================================
corner  keep-out                   floor  result before 665
======  =========================  =====  ==========================================
1       ``(10, 635, 710, 815)``    815    bbox top 1195.5 on an 825-tall sheet — a
                                          380.5-tall drawing packed 370.5 units off
                                          the paper, ``ok=False candidates=0``
4       ``(460, 635, 1160, 815)``  815    the same, mirrored
2       ``(10, 10, 710, 190)``      190    correct, and must stay bit-identical
3       ``(460, 10, 1160, 190)``    190    correct, and must stay bit-identical
======  =========================  =====  ==========================================

The repair reads the same keep-out from the other side: an upper block presses
the **ceiling** down to its ``keep[1]``, the top row is snapped *down* from it
(mirror of the bottom row's ``_snap_up``), and a band shorter than the drawing is
*named* (``band=`` / ``body=``) instead of being packed as though it fitted.

**Measured on this tree** (``.tmp_665/probe_665.py``, before -> after):

* corner 1: ``floor`` 815 -> 190, ``bbox`` ``(20.54, 815)-(1023.19, 1195.5)`` ->
  ``(20.54, 190)-(1023.19, 569.5)``, ``compile`` ``ok=False candidates=0`` ->
  ``ok=True candidates=1``;
* corner 4: the same two numbers;
* corners 2 and 3: ``floor`` 190 and ``bbox``
  ``(20.535064572425824, 190.0, 1023.1874485165794, 570.5)`` — unchanged to the
  last float, including every island offset (the regression proof);
* 1170x400 corner 1: with the declared attributes the floor is the blank band's
  ``60``, the ceiling is the block's ``210`` and the band is ``150 < body=379.5``;
  the packer stacks into it and the audit names three islands inside the block
  (before 666 the phantom corner 3 lifted the floor to ``190``, the band was
  ``20`` and the refusal named that number instead).

``body`` is 379.5, not the 380.5 the 663 note quotes: 380.5 is the *packed extent*
before this change (``1195.5 - 815``), which included ``_snap``'s round-up.  With
the top row snapped **down** the extent is the body itself, ``569.5 - 190``.

**666 重钉**: the corner-1/4 row above (``floor 190``, band 445) was measured on a
page that stated a box and **no attributes**.  `_sheet_keepouts` then derived the
measured corner 3 on top of the handed corner-1 block, and the floor was the
phantom's top edge.  A page that *declares* ``Title Block Position = 1`` now reads
that declaration (`islandlayout.PageBudget.sheet_attrs`, carried from
`CompileBudget.sheet_attrs` by `drawcompiler._try_island_variants`), so the block
is the only one, the floor is the blank band's ``123.75``, the band is ``511.25``
and the packed top is ``500.5``.  The 190/445 numbers are still the honest reading
of a page with no attributes (the no-attribute path is unchanged, and test_666
pins it); they were never the reading of a declared corner-1 page.

The tests below pin numbers and branches, not just ``ok``: the packed box, the
floor/ceiling the split returns, the offsets of the two corners that may not
move, and the exact words of the refusal.
"""

from __future__ import annotations

import pytest

import test_530g_title_block_keepout as g530

from boardwise.core import pageframe
from boardwise.engines import drawcompiler as dc
from boardwise.engines import islandlayout as il

#: 岳's flyback sheet (the one `test_530g` measures the floor on).
SHEET = (0.0, 0.0, 1170.0, 825.0)
#: ``Position = 1`` (left/top) and ``4`` (right/top): the two blocks 665 repairs.
CORNER_1 = (10.0, 635.0, 710.0, 815.0)
CORNER_4 = (460.0, 635.0, 1160.0, 815.0)
#: ``Position = 2`` / ``3``: the bottom corners, correct before this batch.
CORNER_2 = (10.0, 10.0, 710.0, 190.0)
CORNER_3 = (460.0, 10.0, 1160.0, 190.0)
#: The drawing's own extent, measured — what the x-test is decided against.
DRAWING_BBOX = (20.535064572425824, 190.0, 1023.1874485165794, 570.5)
#: ``pack_islands``' stacking height for the five flyback blocks (see the note
#: above: 379.5 is the body; 380.5 was the snapped extent before 665).
BODY = 379.5
#: The offsets every corner page had before the ceiling split — the two bottom
#: corners must still land here exactly.
FLYBACK_OFFSETS = {
    "bridge": (600.0, 235.0),
    "control": (140.0, 520.0),
    "feedback": (605.0, 515.0),
    "primary": (140.0, 295.0),
    "secondary": (935.0, 265.0),
}


def _attrs(position: str, width: int = 1170, height: int = 825) -> dict[str, str]:
    """The sheet attributes the CLI hands a page (the 650/661 spelling)."""
    return {
        "Width": str(width), "Height": str(height), "Blade Width": "10",
        "Title Block": "1", "Title Block Position": position,
    }


def _packed(sheet, keepouts=(), attrs=None) -> il.PackedPage:
    circuit, presentation, book = g530._flyback()
    return il.island_page(
        circuit, presentation, book,
        page_budget=il.PageBudget(
            page_box=sheet, keepouts=tuple(keepouts), sheet_attrs=attrs,
        ),
    )


def _band(sheet, keepouts, attrs=None) -> tuple[float, float | None, list[str]]:
    """`_page_floor`'s own answer for one column, on the page's effective set.

    The function takes the column layout it is asked about (`x0`, `widths`,
    `order`), so the test hands it the drawing `pack_islands` would produce and
    reads the split directly — the branch itself, not a page that hides it.  The
    keep-out set goes through `_sheet_keepouts` first because that is the pair
    production calls (`pack_islands:2722`): the sheet's own corner block is
    *derived* there and never passed in, and a split measured without it would be
    the blank band alone.
    """
    budget, _notes = il._sheet_keepouts(
        il.PageBudget(
            page_box=sheet, keepouts=tuple(keepouts), sheet_attrs=attrs,
        )
    )
    return il._page_floor(budget, {0: 20.535064572425824}, {0: 1002.652}, [0])


# --------------------------------------------------------------- the two top corners


def test_a_top_corner_block_is_a_ceiling() -> None:
    """Corner 1: the block's **bottom** edge bounds the drawing, not its top.

    Before 665 this page packed at ``floor=815`` and its bbox reached ``y=1195.5``
    — 370.5 units above an 825-tall sheet — and the compiler refused it
    (``ok=False candidates=0``).  The causal assertion is the bbox top: the union
    of the blocks may not rise into ``(10, 635, 710, 815)``, and ``floor`` alone
    would not prove it (``815`` satisfies ``bbox[1] >= floor`` too).
    """
    page = _packed(SHEET, (CORNER_1,), attrs=_attrs("1"))
    assert page.keepouts == (CORNER_1,), page.keepouts
    assert page.floor == 123.75, page.floor
    box = page.bbox()
    assert box[3] == pytest.approx(500.5), box
    assert box[3] <= CORNER_1[1] + 1e-9, box
    assert box[1] >= page.floor - 1e-9, box
    assert page.keepout_conflicts == []
    assert any(
        "ceiling=635" in note and "band=511.25" in note and f"body={BODY:g}" in note
        for note in page.notes
    ), page.notes

    circuit, presentation, book = g530._flyback()
    result = dc.compile(
        circuit, presentation, book,
        dc.CompileBudget(page_box=SHEET, sheet_attrs=_attrs("1")),
    )
    assert result.ok is True, [item.render() for item in result.failures]
    assert len(result.candidates) == 1


def test_a_right_top_corner_is_the_same_ceiling() -> None:
    """Corner 4: the same repair on the other side, through the x-test.

    ``(460, 635, 1160, 815)`` only shares the drawing's x-range because the
    drawing reaches 1023.19, i.e. past the block's left edge 460 — so this case
    also proves the split is decided on x, not on the corner's name.  The control
    at the end is the other half of that proof: a top block entirely to the right
    of the drawing presses nothing, and the page keeps the geometry it had.
    """
    page = _packed(SHEET, (CORNER_4,), attrs=_attrs("4"))
    assert page.floor == 123.75, page.floor
    box = page.bbox()
    assert box[2] > CORNER_4[0], box  # 1023.19 > 460: the x-ranges do intersect
    assert box[3] == pytest.approx(500.5), box
    assert box[3] <= CORNER_4[1] + 1e-9, box
    assert page.keepout_conflicts == []
    assert any("ceiling=635" in note for note in page.notes), page.notes

    circuit, presentation, book = g530._flyback()
    result = dc.compile(
        circuit, presentation, book,
        dc.CompileBudget(page_box=SHEET, sheet_attrs=_attrs("4")),
    )
    assert result.ok is True, [item.render() for item in result.failures]
    assert len(result.candidates) == 1

    far = (1050.0, 635.0, 1160.0, 815.0)  # right of the drawing's 1023.19 edge
    clear = _packed(SHEET, (far,))
    assert clear.floor == 190.0
    assert clear.bbox() == pytest.approx(DRAWING_BBOX, abs=1e-9), clear.bbox()
    assert not any(note.startswith("ceiling:") for note in clear.notes), clear.notes


# ------------------------------------------------------- the corners that may not move


def test_the_two_bottom_corners_do_not_move() -> None:
    """The regression pin: 2 and 3 are where they were, to the last float.

    Every number here is the pre-665 one (``.tmp_665/before.txt``): the floor, the
    packed box and each island's ``(dx, dy)``.  The ceiling split must be the
    identity on a bottom-corner page — a keep-out below the sheet's midline sets
    no ceiling at all (`_page_floor` returns ``None``), which is *why* nothing
    moves, so the branch is asserted and not only its consequence.
    """
    for position, block in (("2", CORNER_2), ("3", CORNER_3)):
        page = _packed(SHEET, (block,), attrs=_attrs(position))
        assert page.keepouts == (block,), (position, page.keepouts)
        assert page.floor == 190.0, position
        assert page.bbox() == pytest.approx(DRAWING_BBOX, abs=1e-9), position
        assert page.offsets == FLYBACK_OFFSETS, (position, page.offsets)
        assert not any(note.startswith("ceiling:") for note in page.notes), (
            position, page.notes,
        )

        floor, ceiling, account = _band(SHEET, (block,))
        assert floor == 190.0, position
        assert ceiling is None, (position, ceiling)
        assert not any("ceiling is" in note for note in account), account


# ------------------------------------------------------------- the band that is too short


def test_a_band_that_cannot_hold_the_islands_is_named() -> None:
    """1170x400, corner 1 declared: ``band=150`` against ``body=379.5``, and it says so.

    The old refusal blamed the blocks' own sizes (「pack into … outside the stated
    page」) at ``floor=390`` — the top block's own top edge again.  **666 重钉**:
    on a page that declares corner 1 the floor is the blank band's ``60``, the
    ceiling is the block's ``210``, so the band is ``150`` — the sentence that
    names the real gap travels in the page's notes, which the compiler echoes into
    ``result.notes`` before it refuses.  The packer does stack into the band (the
    phantom corner 3 is gone), so the audit adds three islands inside the block;
    the refusal *category* is still ``layout-unsat`` (`_try_island_variants` owns
    that text, and this batch's file domain does not reach it).
    """
    short = (0.0, 0.0, 1170.0, 400.0)
    block = (10.0, 210.0, 710.0, 390.0)
    declared = _attrs("1", 1170, 400)
    assert pageframe.title_block_box(short, position="1") == block

    page = _packed(short, (block,), attrs=declared)
    floor, ceiling, _account = _band(short, (block,), attrs=declared)
    assert (floor, ceiling) == (60.0, 210.0)
    assert ceiling - floor == 150.0
    named = " ".join(page.notes)
    # The branch, not just the two numbers: the ``>=`` branch of the same split
    # states ``band=150`` too, so a comparison that only grepped for the value
    # would stay green with the refusal branch deleted (measured: M3 mutation,
    # 7 passed).  The ``<`` is what says "the band does not hold the drawing".
    assert f"band=150 < body={BODY:g}" in named, page.notes

    circuit, presentation, book = g530._flyback()
    result = dc.compile(
        circuit, presentation, book,
        dc.CompileBudget(page_box=short, sheet_attrs=declared),
    )
    assert result.ok is False
    assert result.candidates == []
    assert [item.category for item in result.failures] == [dc.FAILURE_LAYOUT_UNSAT]
    refusal = " ".join(result.render_failures()) + " " + " ".join(result.notes)
    assert f"band=150 < body={BODY:g}" in refusal, refusal
    # 666 re-pin: with the declared corner the floor is the blank band's 60, so
    # the packer does stack the islands into the band (unlike the phantom-corner
    # page, whose floor=190 made the band 20 and refused before packing).  The
    # audit is what names the defect now: three islands inside the block.
    assert "keep-out conflict:" in refusal, refusal


# ------------------------------------------------------------ the block across the midline


def test_a_block_that_spans_the_middle_is_named() -> None:
    """A keep-out across the midline is a floor **and** a ceiling — never one half.

    ``(0, 300, 1170, 500)`` straddles the 825-tall sheet's middle (412.5), so
    neither half of the split can claim it: clearing it upward needs the floor at
    500, clearing it downward needs the ceiling at 300, and the band is negative.
    The packer says ``spans`` and states both numbers instead of guessing which
    side the engineer meant.
    """
    spanning = (0.0, 300.0, 1170.0, 500.0)
    page = _packed(SHEET, (spanning,))
    assert page.floor == 500.0
    assert any("spans the sheet's middle" in note for note in page.notes), page.notes

    floor, ceiling, account = _band(SHEET, (spanning,))
    assert floor == 500.0
    assert ceiling == 300.0
    assert any(
        "spans" in note and "y=500" in note and "y=300" in note for note in account
    ), account


def test_a_lower_half_block_still_raises_the_floor() -> None:
    """The control: the repair did not turn the floor off for every keep-out.

    A block wholly below the midline is still ground the drawing is lifted above,
    and it must not manufacture a ceiling (that would be the mirror mistake, and
    it would move every page 530g measures).
    """
    lower = (0.0, 0.0, 1170.0, 300.0)
    page = _packed(SHEET, (lower,))
    assert page.floor == 300.0
    assert page.bbox()[1] >= page.floor - 1e-9, page.bbox()
    assert not any(note.startswith("ceiling:") for note in page.notes), page.notes

    floor, ceiling, account = _band(SHEET, (lower,))
    assert floor == 300.0
    assert ceiling is None
    assert any("packed up from y=300" in note for note in account), account


def test_the_top_row_is_snapped_down_under_a_tight_ceiling() -> None:
    """The ceiling is a bound, not a hint — the branch `_snap_down` exists for.

    A ceiling exactly one body above the floor (``569.5 = 190 + 379.5``) leaves no
    slack: ``_snap`` rounds the top row to the *nearest* lattice point, which is
    one unit **up** here, and the drawing would enter the block it was lifted
    under.  Asserting the box alone would pass by luck on a page with slack, so
    this page has none, and the audit is read too (`keepout_conflicts`).
    """
    tight = (0.0, 190.0 + BODY, 1170.0, 825.0)
    page = _packed(SHEET, (tight,))
    assert page.floor == 190.0
    assert page.bbox()[3] <= tight[1] + 1e-9, page.bbox()
    assert page.keepout_conflicts == [], page.keepout_conflicts
    assert any(
        f"ceiling={190.0 + BODY:g}" in note and ">=" in note for note in page.notes
    ), page.notes

    floor, ceiling, _account = _band(SHEET, (tight,))
    assert (floor, ceiling) == (190.0, 190.0 + BODY)
