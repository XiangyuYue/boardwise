"""672 — a position that was **never stated** is not a position this build read.

`title_block_box`'s ``assumed`` branch wrote one sentence for two different
sources: a caller that declared nothing (``position=None`` — the box-only
compile, and a page whose field is blank) and a page that declared a value this
build cannot read (``'9'``, ``'abc'``, ``'0'``).  The first was told
「title block: None is not a position this build reads, so the measured corner '3'
was assumed」 — a normal default reported as bad input, right beside
`title_block_keepouts`' own note that the corner was assumed.  `None` means
「nothing was declared」, not 「something unreadable was handed in」; 667 logged
the defect (§4 of ``evidence/667/ACCEPTANCE.md``) while fixing the neighbouring
half-sentence, and this batch separates the two sources **without moving a
float**.

Pinned, branch by branch:

* absent (``None``, blank string) -> :data:`UNSTATED_POSITION_NOTE`, the exact
  sentence `title_block_from_sheet_attrs` already used, and **not** the
  「None is not a position」 sentence;
* declared but unreadable (``'9'``, ``'abc'``, ``'0'``, ``'right-bottom'``) ->
  634A-07's sentence, unchanged (``test_634a`` pins ``'9'`` too);
* the rectangle is the measured corner for every one of them, float for float,
  and it still moves with a wider sheet;
* the assumption is still disclosed when `title_block_keepouts`' box-only note
  is not written (``has_title_block=True``) — 672 does not trade a false note
  for silence.
"""

from __future__ import annotations

from boardwise.core.pageframe import (
    DEFAULT_TITLE_BLOCK_POSITION,
    UNSTATED_POSITION_NOTE,
    title_block_box,
    title_block_from_sheet_attrs,
    title_block_keepouts,
)

A4 = (0.0, 0.0, 1170.0, 825.0)
#: The measured corner-3 block on A4 — `title_block_box`'s own reading, never
#: recomputed from a ratio here.
MEASURED = (460.0, 10.0, 1160.0, 190.0)
#: 667's box-only sentence (``test_650`` pins it too): it already says the corner
#: is assumed, which is why the second note used to read as 「someone handed in a
#: position we cannot read」.
BOX_ONLY = (
    "title block: this call was handed a page box and no sheet attributes, so the "
    "corner is assumed to be '3' and the inset is the measured default 10"
)
#: 634A-07's sentence for a value that **is** declared and still not read.
UNREADABLE = (
    "title block: {!r} is not a position this build reads, so the measured corner "
    "'3' was assumed"
)


# ------------------------------------------------------ absent: not declared


def test_a_box_only_call_says_the_position_was_not_stated() -> None:
    """The reported reading: two notes, and neither calls ``None`` bad input."""
    notes: list[str] = []
    keepouts = title_block_keepouts(A4, notes=notes)
    assert keepouts == (MEASURED,), keepouts
    assert UNSTATED_POSITION_NOTE in notes, notes
    assert not any("None is not a position" in note for note in notes), notes
    # 667's own note is untouched: this batch changes the second sentence only.
    assert BOX_ONLY in notes, notes


def test_the_unstated_note_is_the_reader_s_own_sentence() -> None:
    """One wording for one fact: the attrs-side reader and the box say the same."""
    attrs_notes: list[str] = []
    attrs_box = title_block_from_sheet_attrs(
        {"Width": "1170", "Height": "825"}, notes=attrs_notes
    )
    box_notes: list[str] = []
    box = title_block_box(A4, position=None, notes=box_notes)
    assert attrs_box == box == MEASURED
    assert attrs_notes == box_notes == [UNSTATED_POSITION_NOTE]


def test_a_blank_position_is_unstated_not_unreadable() -> None:
    """An empty field is an absent selector, not a value the build failed to read."""
    for value in ("", "   "):
        notes: list[str] = []
        assert title_block_box(A4, position=value, notes=notes) == MEASURED, value
        assert notes == [UNSTATED_POSITION_NOTE], (value, notes)


# ------------------------------------- declared and unreadable: keeps its words


def test_a_declared_value_this_build_cannot_read_keeps_its_own_sentence() -> None:
    """634A-07 still says exactly what it said; ``'9'`` must never read as absent."""
    for value in ("9", "abc", "0", "right-bottom"):
        notes: list[str] = []
        assert title_block_box(A4, position=value, notes=notes) == MEASURED, value
        assert UNREADABLE.format(value) in notes, (value, notes)
        assert UNSTATED_POSITION_NOTE not in notes, (value, notes)


# ------------------------------------------------------- geometry: not a float


def test_the_rectangle_is_the_measured_corner_float_for_float() -> None:
    """672 is a wording fix: every source gives the same rectangle, unchanged."""
    declared = title_block_box(A4, position=DEFAULT_TITLE_BLOCK_POSITION)
    assert declared == MEASURED
    assert title_block_box(A4, position=None) == declared
    for value in ("9", "abc", "", "  "):
        assert title_block_box(A4, position=value) == declared, value
    assert title_block_keepouts(A4)[0] == declared
    # ... and it still moves with the sheet, the absent case exactly as the declared.
    wide = (0.0, 0.0, 1655.0, 1170.0)
    assert title_block_box(wide, position=None) == title_block_box(
        wide, position="3"
    ) == (945.0, 10.0, 1645.0, 190.0)


# --------------------------------------------------- the disclosure is not off


def test_the_assumption_is_still_disclosed_without_the_box_only_note() -> None:
    """``has_title_block=True, position=None``: nothing else says it was assumed."""
    notes: list[str] = []
    keepouts = title_block_keepouts(
        A4, position=None, has_title_block=True, notes=notes
    )
    assert keepouts == (MEASURED,), keepouts
    assert notes == [UNSTATED_POSITION_NOTE], notes
    assert "assumed" in notes[0], notes
