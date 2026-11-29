"""656 — the title block's keep-out never reaches outside its sheet (634A-02/633A-05),
and the minimum page and `title_block_fits` agree on one inset per touched edge (642A-01).

The pins below are branch identities, not "it fits": the exact box each branch
returns, and the note's own words (the raw rectangle it clipped, the sheet size,
the minimum page).  A fitting page is the control: its rectangle must stay
value-for-value what it was before this batch.
"""

from __future__ import annotations

from boardwise.core.pageframe import (
    BLADE_WIDTH_DEFAULT,
    MINIMUM_TITLE_BLOCK_PAGE,
    TITLE_BLOCK_SIZE,
    title_block_box,
    title_block_fits,
    title_block_keepouts,
)


def _inside(rect, page) -> bool:
    return (
        page[0] <= rect[0] <= rect[2] <= page[2]
        and page[1] <= rect[1] <= rect[3] <= page[3]
    )


def test_a_600x400_sheet_clips_the_keepout_and_still_states_the_raw_rectangle() -> None:
    """644 §4's first reading: `(-110, 10, 590, 190)` is no longer handed on."""
    page = (0.0, 0.0, 600.0, 400.0)
    notes: list[str] = []
    keepouts = title_block_keepouts(page, notes=notes)
    assert keepouts == ((0.0, 10.0, 590.0, 190.0),), keepouts
    assert _inside(keepouts[0], page)
    text = " ".join(notes)
    assert "the sheet is 600x400" in text, text
    assert "smaller than the block it has to hold" in text, text
    # the original reading is disclosed, not silently replaced
    assert "(-110, 10, 590, 190)" in text, text
    assert "reaches outside the drawing" in text, text
    assert "clipped to the sheet: (0, 10, 590, 190)" in text, text
    assert "the smallest page is 710x190" in text, text


def test_a_200x150_sheet_clips_on_both_axes() -> None:
    """644 §4's second reading: `(-510, 10, 190, 190)` is outside x *and* y."""
    page = (0.0, 0.0, 200.0, 150.0)
    notes: list[str] = []
    keepouts = title_block_keepouts(page, notes=notes)
    assert keepouts == ((0.0, 10.0, 190.0, 150.0),), keepouts
    assert _inside(keepouts[0], page)
    text = " ".join(notes)
    assert "the sheet is 200x150" in text, text
    assert "(-510, 10, 190, 190)" in text, text
    assert "clipped to the sheet: (0, 10, 190, 150)" in text, text


def test_the_exact_minimum_page_keeps_the_whole_block_unclipped() -> None:
    """710x190 holds the block flush to the far edge: no clip, no "too small" note."""
    page = (0.0, 0.0, 710.0, 190.0)
    notes: list[str] = []
    keepouts = title_block_keepouts(page, notes=notes)
    assert title_block_fits(page) is True
    assert keepouts == ((0.0, 10.0, 700.0, 190.0),), keepouts
    assert keepouts == (title_block_box(page),), keepouts
    assert _inside(keepouts[0], page)
    text = " ".join(notes)
    assert "smaller than the block" not in text, notes
    assert "clipped" not in text, notes


def test_fits_and_the_minimum_page_agree_on_one_inset_per_touched_edge() -> None:
    """642A-01: the constant is the guard's own boundary, not a second rule.

    Geometrically the block is anchored at a corner and inset only from the two
    edges it touches, so each axis needs one margin (700+10, 180+10), not two.
    """
    assert MINIMUM_TITLE_BLOCK_PAGE == (
        TITLE_BLOCK_SIZE[0] + BLADE_WIDTH_DEFAULT,
        TITLE_BLOCK_SIZE[1] + BLADE_WIDTH_DEFAULT,
    )
    assert MINIMUM_TITLE_BLOCK_PAGE == (710.0, 190.0)
    assert title_block_fits((0.0, 0.0, *MINIMUM_TITLE_BLOCK_PAGE)) is True
    assert title_block_fits((0.0, 0.0, 709.0, 190.0)) is False
    assert title_block_fits((0.0, 0.0, 710.0, 189.0)) is False
    # The old readings are still True — and now the constant says so too; before
    # this batch they contradicted MINIMUM_TITLE_BLOCK_PAGE=(720,200).
    assert title_block_fits((0.0, 0.0, 710.0, 190.0)) is True
    assert title_block_fits((0.0, 0.0, 719.0, 199.0)) is True


def test_a_fitting_page_is_value_for_value_unchanged() -> None:
    """The control: clipping is a branch, not a change to every keep-out."""
    page = (0.0, 0.0, 1170.0, 825.0)
    notes: list[str] = []
    keepouts = title_block_keepouts(page, notes=notes)
    assert keepouts == ((460.0, 10.0, 1160.0, 190.0),), keepouts
    assert keepouts == (title_block_box(page),), keepouts
    text = " ".join(notes)
    assert "smaller than the block" not in text, notes
    assert "clipped" not in text, notes
    # the border/position inputs keep their old values too
    assert title_block_keepouts(page, border=20.0) == (
        (450.0, 20.0, 1150.0, 200.0),
    )
    assert title_block_keepouts(page, position="1") == (
        (10.0, 635.0, 710.0, 815.0),
    )


def test_every_corner_stays_on_a_600x400_sheet() -> None:
    """Clipping is per axis, so a top-left block is clipped differently, not not-at-all."""
    page = (0.0, 0.0, 600.0, 400.0)
    for position in ("1", "2", "3", "4"):
        keepouts = title_block_keepouts(page, position=position)
        assert len(keepouts) == 1, (position, keepouts)
        assert _inside(keepouts[0], page), (position, keepouts)


def test_a_page_too_small_for_even_the_inset_has_no_keepout_and_says_so() -> None:
    """5x5: the block's in-sheet part is empty, so there is nothing to return."""
    page = (0.0, 0.0, 5.0, 5.0)
    notes: list[str] = []
    assert title_block_keepouts(page, notes=notes) == ()
    text = " ".join(notes)
    assert "smaller than the block it has to hold" in text, text
    assert "(-705, 10, -5, 190)" in text, text
    assert "no part of it lands on the sheet" in text, text
