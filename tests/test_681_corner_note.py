"""681 / 642A-02: the box-only note must not call a **declared** corner assumed.

Reproduced before the fix (``.tmp_681/repro_before.txt``)::

    >>> title_block_keepouts((0, 0, 1170, 825), position="1", notes=notes)
    [(10.0, 635.0, 710.0, 815.0)]
    ['title block: this call was handed a page box and no sheet attributes, so the '
     "corner is assumed to be '3' and the inset is the measured default 10"]

The rectangle is corner 1 (``title_block_box``'s own corner-1 reading), while the
note said the corner was assumed to be ``'3'`` — 做了与说的相反.  The cause was
`pageframe.title_block_keepouts`: it wrote 667's box-only sentence for **every**
call with ``has_title_block is None`` and never looked at ``position``, even
though that same ``position`` is what decides the rectangle one line later.

This batch changes wording and branching only.  Every rectangle stays float for
float; the three cases keep three sentences (681: 不许合并):

=====================  =========================================================
stated corner          ``BOX_ONLY_STATED_NOTE`` — the corner is the declared one,
                       only the inset is the measured default
no corner at all       ``BOX_ONLY_ASSUMED_NOTE`` (667's sentence, still true here)
                       + ``UNSTATED_POSITION_NOTE`` (672)
``has_title_block=0``  656's 「no title-block keep-out was reserved」
=====================  =========================================================
"""

from __future__ import annotations

from boardwise.core.pageframe import (
    BOX_ONLY_ASSUMED_NOTE,
    BOX_ONLY_STATED_NOTE,
    DEFAULT_TITLE_BLOCK_POSITION,
    UNSTATED_POSITION_NOTE,
    title_block_box,
    title_block_from_sheet_attrs,
    title_block_keepouts,
)

#: The sheet the defect was reported on.
PAGE = (0, 0, 1170, 825)

#: Every declared corner's block on :data:`PAGE`, **hard-coded readings of the
#: unchanged geometry** — 681 is a wording fix, so these may not move by so much
#: as one float.  Taken from the pre-fix run (``.tmp_681/repro_before.txt``) and
#: cross-checked against `title_block_box` below.
CORNERS = {
    "1": (10.0, 635.0, 710.0, 815.0),
    "2": (10.0, 10.0, 710.0, 190.0),
    "3": (460.0, 10.0, 1160.0, 190.0),
    "4": (460.0, 635.0, 1160.0, 815.0),
}

#: 656's sentence, verbatim (also pinned by `test_650_title_block_attrs`).
NO_BLOCK = (
    "title block: the page declares `Title Block = 0`, so no title-block keep-out "
    "was reserved"
)


def _notes(**kwargs):
    notes: list[str] = []
    boxes = title_block_keepouts(PAGE, notes=notes, **kwargs)
    return boxes, notes


# --------------------------------------------------------- ① the reported defect


def test_a_stated_corner_one_is_not_reported_as_an_assumed_three() -> None:
    """642A-02: rectangle corner 1, note said assumed '3' — both halves checked."""
    boxes, notes = _notes(position="1")
    assert boxes == (CORNERS["1"],), boxes
    # the rectangle really is the declared corner 1, not the measured one ...
    assert boxes[0] == title_block_box(PAGE, position="1")
    assert boxes[0] != title_block_box(PAGE, position="3")
    # ... and the note now says so instead of the old lie.
    assert notes == [
        "title block: this call was handed a page box and no sheet attributes, so "
        "the corner is the declared '1' and only the inset is the measured default 10"
    ], notes
    assert "assumed" not in notes[0], notes


def test_the_declared_corner_is_the_one_named_for_every_readable_position() -> None:
    """The sentence names the corner that was handed over — never a fixed '3'."""
    for position in ("1", "2", "3", "4"):
        boxes, notes = _notes(position=position)
        assert boxes == (CORNERS[position],), (position, boxes)
        assert notes == [
            BOX_ONLY_STATED_NOTE.format(corner=position, inset=10)
        ], (position, notes)
        assert f"declared {position!r}" in notes[0], (position, notes)
        assert "assumed" not in notes[0], (position, notes)


# --------------------------------------------------- ② no position stated (672)


def test_no_position_still_says_the_measured_corner_was_assumed() -> None:
    """672 is untouched: the corner really is assumed in this branch."""
    boxes, notes = _notes()
    assert boxes == (CORNERS["3"],), boxes
    assert notes == [
        BOX_ONLY_ASSUMED_NOTE.format(corner=DEFAULT_TITLE_BLOCK_POSITION, inset=10),
        UNSTATED_POSITION_NOTE,
    ], notes
    assert "assumed to be '3'" in notes[0], notes


def test_a_blank_position_is_the_unstated_branch_not_the_declared_one() -> None:
    """An empty field is no reading, so it may not claim a declared corner."""
    for value in ("", "   "):
        _boxes, notes = _notes(position=value)
        assert UNSTATED_POSITION_NOTE in notes, (value, notes)
        assert not any("the declared" in note for note in notes), (value, notes)


# ------------------------------------- ③ has_title_block=False (656), unchanged


def test_no_block_keeps_its_own_sentence_and_reserves_nothing() -> None:
    boxes, notes = _notes(has_title_block=False)
    assert boxes == (), boxes
    assert notes == [NO_BLOCK], notes


# ------------------------------------------------ geometry: not one float moves


def test_the_three_cases_keep_their_rectangles_float_for_float() -> None:
    """Wording only: all three cases return exactly the pre-fix rectangles."""
    stated, _ = _notes(position="1")
    unstated, _ = _notes()
    no_block, _ = _notes(has_title_block=False)
    assert stated == (CORNERS["1"],), stated
    assert unstated == (CORNERS["3"],), unstated
    assert no_block == (), no_block
    # no float drift against the derivation the rectangle always had
    assert stated[0] == title_block_box(PAGE, border=10, position="1")
    assert unstated[0] == title_block_box(PAGE, border=10, position="3")


def test_the_stated_branch_moves_with_the_sheet_exactly_as_the_rectangle_does() -> (
    None
):
    """A wider sheet: same rectangle as ``title_block_box``, and the note follows."""
    wide = (0, 0, 1655, 1170)
    notes: list[str] = []
    boxes = title_block_keepouts(wide, position="1", notes=notes)
    assert boxes == ((10.0, 980.0, 710.0, 1160.0),), boxes
    assert boxes[0] == title_block_box(wide, position="1")
    assert boxes[0] != title_block_box(wide, position="3")
    assert "declared '1'" in notes[0], notes


def test_an_unreadable_declared_value_still_assumes_and_says_why() -> None:
    """634A-07 keeps its sentence; the box-only line stays true ('3' is used)."""
    boxes, notes = _notes(position="9")
    assert boxes == (CORNERS["3"],), boxes
    assert notes[0] == BOX_ONLY_ASSUMED_NOTE.format(
        corner=DEFAULT_TITLE_BLOCK_POSITION, inset=10
    ), notes
    assert "'9' is not a position this build reads" in notes[1], notes


# ---------------------------------------------------- the disclosure is not off


def test_each_branch_writes_a_readable_title_block_note() -> None:
    """No branch may go silent: 681 removes the lie, not the disclosure."""
    cases = {
        "stated": {"position": "1"},
        "unstated": {},
        "no_block": {"has_title_block": False},
    }
    seen = set()
    for label, kwargs in cases.items():
        _boxes, notes = _notes(**kwargs)
        assert notes, (label, notes)
        for note in notes:
            assert isinstance(note, str) and note.strip(), (label, notes)
            assert note.startswith("title block:"), (label, notes)
        seen.add(label)
    assert seen == {"stated", "unstated", "no_block"}


def test_a_declared_corner_never_reads_as_an_assumption() -> None:
    """The 642A-02 shape: no 'assumed' anywhere when the corner was handed over."""
    for position in ("1", "2", "4"):
        _boxes, notes = _notes(position=position)
        assert not any("assumed" in note for note in notes), (position, notes)


def test_the_attrs_reader_states_a_declared_corner_without_assumed() -> None:
    """The same fact from a page's own attributes: corner 1 is a reading."""
    notes: list[str] = []
    box = title_block_from_sheet_attrs(
        {"Width": "1170", "Height": "825", "Title Block Position": "1"}, notes=notes
    )
    assert box == CORNERS["1"], box
    assert notes == [], notes


# --------------------------------------------------- how the sentence is built


def test_the_two_box_only_sentences_differ_in_exactly_the_corner_claim() -> None:
    """Guard against a future edit collapsing the two wordings back into one."""
    stated = BOX_ONLY_STATED_NOTE.format(corner="1", inset=10)
    assumed = BOX_ONLY_ASSUMED_NOTE.format(corner="3", inset=10)
    assert stated != assumed
    assert "the declared '1'" in stated
    assert "assumed" not in stated
    assert "assumed to be '3'" in assumed
    assert "declared" not in assumed
