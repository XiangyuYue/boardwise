"""683: a box-only note must not call a **declared** inset a measured default.

Reproduced on ``ec70c0e`` (``evidence/683/REPORT.md`` §1)::

    >>> notes = []
    >>> title_block_keepouts((0, 0, 1170, 825), border=20, notes=notes)
    ((450.0, 20.0, 1150.0, 200.0),)
    ['title block: this call was handed a page box and no sheet attributes, so the '
     "corner is assumed to be '3' and the inset is the measured default 20"]

The rectangle is drawn at 20 — the number the caller declared — while the
sentence calls it 「the measured default」.  The default is 10 and nothing
measured it: ``border=20`` is a **declaration**, and 681 had just fixed the same
kind of lie one axis over (a declared corner called assumed).  Same defect, same
file, one dimension left: :data:`boardwise.core.pageframe.BOX_ONLY_ASSUMED_NOTE`
and :data:`~boardwise.core.pageframe.BOX_ONLY_STATED_NOTE` interpolate the
**final** margin into a sentence that describes its **source**, and there are
three sources, not one:

=============  ================================================================
no border      the inset really is the measured default 10 (667 / 672 / 681)
border=20      the inset is the **declared** 20
border=-5      declared and unreadable: the default stood in, and the sentence
border="wide"  says so — 683 forbids the silent fallback that keeps the value
border=nan     and drops the fact
=============  ================================================================

This batch changes wording and branching only.  Every rectangle stays float for
float against ``ec70c0e``, and the two axes stay orthogonal: the corner half
(681) and the inset half (683) each state the source of their own value, so no
branch may speak for the other.  The theme is 656 / 667 / 672 / 681's: a note is
a claim about a derivation, and it may only claim what actually happened.
"""

from __future__ import annotations

import math

import pytest

from boardwise.core.pageframe import (
    BLADE_WIDTH_DEFAULT,
    BOX_ONLY_ASSUMED_NOTE,
    BOX_ONLY_STATED_NOTE,
    DEFAULT_TITLE_BLOCK_POSITION,
    UNSTATED_POSITION_NOTE,
    title_block_box,
    title_block_keepouts,
)

#: The sheet the defect was reported on (also ``test_681``'s).
PAGE = (0, 0, 1170, 825)

#: ``TITLE_BLOCK_SIZE`` on :data:`PAGE` for the measured corner: 700x180 block,
#: inset from the two edges it touches.
DEFAULT_RECT = (460.0, 10.0, 1160.0, 190.0)

#: The new ``border=20`` reading: the same block, pushed 10 further in on both
#: touched edges — a **declared** inset, and the rectangle the note describes.
DECLARED_RECT = (450.0, 20.0, 1150.0, 200.0)

#: Corner 1 on :data:`PAGE` at the default inset (``test_681``'s reading).
CORNER1_RECT = (10.0, 635.0, 710.0, 815.0)

#: Corner 1 with ``border=20``: the declared inset moves it in by 10 again.
CORNER1_DECLARED_RECT = (20.0, 625.0, 720.0, 805.0)

#: The lead every box-only sentence opens with.  Verbatim, so a wording change
#: has to be a decision here too.
LEAD = (
    "title block: this call was handed a page box and no sheet attributes, so "
)

#: ① the declared source (the reported defect) — corner assumed, inset declared.
DECLARED_NOTE = (
    LEAD + "the corner is assumed to be '3' and the inset is the declared 20"
)

#: ② the absent source — 667/672/681's sentence, still true, byte for byte.
DEFAULT_NOTE = (
    LEAD + "the corner is assumed to be '3' and the inset is the measured default 10"
)

#: ③ the declared-but-unreadable source: the number that stood in, and the fact
#: that it was not the caller's number.  ``{border!r}`` keeps what was declared.
UNREADABLE_NOTE = (
    LEAD
    + "the corner is assumed to be '3' and the declared border -5 is not an "
    "inset this build reads, so the inset is the measured default 10"
)

#: The same three sources with the corner **declared** (681's axis): the corner
#: half says 「declared」 and the inset half keeps its own wording.  681's 「and
#: only」 is a statement about an assumed inset, so it survives only on ②.
DECLARED_CORNER_DECLARED_INSET = (
    LEAD + "the corner is the declared '1' and the inset is the declared 20"
)
DECLARED_CORNER_DEFAULT_INSET = (
    LEAD
    + "the corner is the declared '1' and only the inset is the measured default 10"
)


def _notes(**kwargs):
    notes: list[str] = []
    boxes = title_block_keepouts(PAGE, notes=notes, **kwargs)
    return boxes, notes


# ------------------------------------------------------- ① the reported defect


def test_a_declared_border_is_quoted_as_declared_not_as_a_default() -> None:
    """683's defect: ``border=20`` is a declaration; the note called it a default."""
    boxes, notes = _notes(border=20)
    assert boxes == (DECLARED_RECT,), boxes
    assert boxes[0] == title_block_box(PAGE, border=20), boxes
    assert notes[0] == DECLARED_NOTE, notes
    # the two halves of the lie, one at a time
    assert "measured default" not in notes[0], notes
    assert "the declared 20" in notes[0], notes


def test_the_number_the_note_states_is_the_number_the_rectangle_uses() -> None:
    """A sentence about an inset has to quote the inset, whatever its source."""
    for border, expected in (
        (None, (BLADE_WIDTH_DEFAULT, DEFAULT_RECT)),
        (20, (20.0, DECLARED_RECT)),
        (-5, (BLADE_WIDTH_DEFAULT, DEFAULT_RECT)),
        ("wide", (BLADE_WIDTH_DEFAULT, DEFAULT_RECT)),
    ):
        boxes, notes = _notes(border=border)
        margin, rect = expected
        assert boxes == (rect,), (border, boxes)
        # corner 3 touches the right and bottom edges: both offsets are the margin
        assert PAGE[2] - boxes[0][2] == margin, (border, boxes)
        assert boxes[0][1] - PAGE[1] == margin, (border, boxes)
        assert f"{margin:g}" in notes[0], (border, notes)


# ---------------------------------------------- ② one wording per inset source


def test_the_three_inset_sources_get_three_sentences() -> None:
    """absent / declared / declared-unreadable — 683 forbids collapsing them."""
    cases = {
        "absent": ({}, DEFAULT_NOTE, DEFAULT_RECT),
        "declared": ({"border": 20}, DECLARED_NOTE, DECLARED_RECT),
        "unreadable": ({"border": -5}, UNREADABLE_NOTE, DEFAULT_RECT),
    }
    for label, (kwargs, sentence, rect) in cases.items():
        boxes, notes = _notes(**kwargs)
        assert boxes == (rect,), (label, boxes)
        assert notes[0] == sentence, (label, notes)


@pytest.mark.parametrize(
    "border, declared",
    [
        (-5, "-5"),
        (-0.5, "-0.5"),
        ("wide", "'wide'"),
        ("", "''"),
        (float("nan"), "nan"),
        (float("inf"), "inf"),
    ],
)
def test_a_border_this_build_cannot_read_is_named_not_swallowed(
    border: object, declared: str
) -> None:
    """683: a fallback that keeps the number and loses the fact is not allowed.

    The rectangle is the default's (the safe direction this module has always
    taken for a bad inset), and the sentence says **both** things: what was
    declared, and which default replaced it.
    """
    boxes, notes = _notes(border=border)
    assert boxes == (DEFAULT_RECT,), (border, boxes)
    assert f"the declared border {declared} is not an inset this build reads" in (
        notes[0]
    ), (border, notes)
    assert notes[0].endswith("the inset is the measured default 10"), (border, notes)
    # it may never be presented as if the caller had asked for the default
    assert notes[0] != DEFAULT_NOTE, (border, notes)


def test_the_absent_border_keeps_667s_wording_byte_for_byte() -> None:
    """The one source that really is the measured default keeps its sentence."""
    _boxes, notes = _notes()
    assert notes[0] == BOX_ONLY_ASSUMED_NOTE.format(
        corner=DEFAULT_TITLE_BLOCK_POSITION, inset=BLADE_WIDTH_DEFAULT
    ), notes
    assert "the inset is the measured default 10" in notes[0], notes


# --------------------------------- ③ orthogonal to 681: corner and inset apart


def test_the_corner_half_and_the_inset_half_state_their_own_sources() -> None:
    """2 corner branches x 3 inset sources: no half may borrow the other's word."""
    cases = [
        ({}, DEFAULT_NOTE, DEFAULT_RECT),
        ({"border": 20}, DECLARED_NOTE, DECLARED_RECT),
        ({"border": "wide"}, None, DEFAULT_RECT),
        ({"position": "1"}, DECLARED_CORNER_DEFAULT_INSET, CORNER1_RECT),
        (
            {"position": "1", "border": 20},
            DECLARED_CORNER_DECLARED_INSET,
            CORNER1_DECLARED_RECT,
        ),
        ({"position": "1", "border": "wide"}, None, CORNER1_RECT),
    ]
    built = []
    for kwargs, sentence, rect in cases:
        boxes, notes = _notes(**kwargs)
        assert boxes == (rect,), (kwargs, boxes)
        if sentence is not None:
            assert notes[0] == sentence, (kwargs, notes)
        built.append(notes[0])
        # the corner half never claims a source the call did not have
        if kwargs.get("position") == "1":
            assert "the corner is the declared '1'" in notes[0], (kwargs, notes)
            assert "assumed" not in notes[0], (kwargs, notes)
        else:
            assert f"the corner is assumed to be '{DEFAULT_TITLE_BLOCK_POSITION}'" in (
                notes[0]
            ), (kwargs, notes)
        # the inset half names the source the call really had
        if kwargs.get("border") in (20,):
            assert "the inset is the declared 20" in notes[0], (kwargs, notes)
            assert "measured default" not in notes[0], (kwargs, notes)
        elif "border" in kwargs:
            assert "is not an inset this build reads" in notes[0], (kwargs, notes)
            assert "the inset is the measured default 10" in notes[0], (kwargs, notes)
        else:
            assert "the inset is the measured default 10" in notes[0], (kwargs, notes)
    # the six sentences are six, not one sentence repeated
    assert len(set(built)) == 6, built


def test_a_declared_corner_with_a_declared_inset_still_answers_only_itself() -> None:
    """681's 「and only」 may not survive on a branch where nothing is assumed."""
    _boxes, notes = _notes(position="1", border=20)
    assert "only" not in notes[0], notes
    assert "measured default" not in notes[0], notes


# ------------------------------------------- geometry: not one float moves


def test_every_inset_source_keeps_its_pre_fix_rectangle_float_for_float() -> None:
    """Wording only: these are ``ec70c0e``'s rectangles, source by source."""
    assert _notes()[0] == (DEFAULT_RECT,)
    assert _notes(border=20)[0] == (DECLARED_RECT,)
    assert _notes(border=-5)[0] == (DEFAULT_RECT,)
    assert _notes(border="wide")[0] == (DEFAULT_RECT,)
    assert _notes(border=0)[0] == ((470.0, 0.0, 1170.0, 180.0),)
    assert _notes(position="1")[0] == (CORNER1_RECT,)
    assert _notes(position="1", border=20)[0] == (CORNER1_DECLARED_RECT,)
    # the derivation the rectangle always had, at the resolved margin
    assert _notes(border=20)[0][0] == title_block_box(PAGE, border=20)
    assert _notes(border=-5)[0][0] == title_block_box(PAGE, border=BLADE_WIDTH_DEFAULT)
    assert _notes(border=20, position="1")[0][0] == title_block_box(
        PAGE, border=20, position="1"
    )


def test_the_default_and_the_unreadable_source_share_a_rectangle_but_not_a_note(
) -> None:
    """The whole point of 683: same geometry, different sentence."""
    (default, unreadable) = (_notes()[0], _notes(border="wide")[0])
    assert default == unreadable == (DEFAULT_RECT,)
    assert _notes()[1] != _notes(border="wide")[1]


# --------------------------------------------- the disclosure is never off


def test_not_one_branch_goes_silent() -> None:
    """683 removes the wrong source, never the note itself."""
    for kwargs in (
        {},
        {"border": 20},
        {"border": -5},
        {"border": "wide"},
        {"border": 0},
        {"position": "1"},
        {"position": "1", "border": 20},
        {"position": "1", "border": "wide"},
    ):
        _boxes, notes = _notes(**kwargs)
        assert notes, kwargs
        assert notes[0].startswith("title block:"), (kwargs, notes)
        assert len(notes[0]) > 40, (kwargs, notes)


def test_nothing_moved_on_the_other_two_branches() -> None:
    """672's unstated-position sentence and 656's no-block sentence are untouched."""
    _boxes, notes = _notes(border=20)
    assert UNSTATED_POSITION_NOTE in notes, notes
    assert len(notes) == 2, notes
    boxes, no_block = _notes(has_title_block=False)
    assert boxes == () and len(no_block) == 1, no_block


def test_the_measured_default_is_a_real_number_not_a_word_fixed_in_the_sentence(
) -> None:
    """The default quoted is the module's own constant, not a hard-coded 10."""
    assert math.isfinite(BLADE_WIDTH_DEFAULT) and BLADE_WIDTH_DEFAULT > 0
    _boxes, notes = _notes()
    assert f"the measured default {BLADE_WIDTH_DEFAULT:g}" in notes[0], notes
