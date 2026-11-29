"""Where the sheet's title block is — the keep-out S-01 is about.

`docs/schematic-style-spec.md` S-01 is a hard rule: 「标题栏是禁地，整图下方留白」
— content does not enter the title-block rectangle, and the drawing keeps ~15% of
the sheet height blank below it.  This module is the **first half of that
sentence**: it says, for a page and its declared sheet attributes, which
rectangle the title block occupies.  The second half (the blank band) is a
packing rule and lives in `islandlayout.PageBudget`.

**The block is the sheet symbol's own table, not a ratio.**  A page's frame is a
library *symbol* (嘉立创EDA专业版: 图纸符号) attached to the page; the title block
is a ``TABLE`` primitive inside that symbol, and the page's declared attributes
(``Width`` / ``Height`` / ``Border`` / ``Blade Width`` / ``Title Block`` /
``Title Block Position`` / the region counts) are attributes of the symbol.  Read
out of the golden fixtures — the same ``Drawing-Symbol_A4`` in
``ProPrj_ROBOT ctrl FOC`` (1655x1170) and ``ch340_golden`` (1170x825):

* ``TABLE.startX = 460, startY = -190``, ``colSizes`` summing to **700.0**,
  ``rowSizes`` summing to **180.0** — the block is 700 x 180, in canvas units;
* and the page's own copies of the symbol's attributes are *translated* with the
  page width and **not** with the page height: every field's x on the 1655-wide
  page is its x on the 1170-wide page **plus 485** (= 1655 - 1170), while every y
  is identical on the 825-tall and the 1170-tall page.  So the block is anchored
  to the **corner** and does not scale with the sheet: the two pages put it at
  ``(460, 10)-(1160, 190)`` and ``(945, 10)-(1645, 190)``.

That x-shift is the whole reason this is a model rather than a constant: a page
whose ``Width`` is not 1170 moves the block, and a keep-out that did not move
with it would leave the sheet's own title block outside the reserved area.

**The render agrees.**  ``evidence/521/521_page.svg`` (the editor's own
``export.render`` of the golden flyback page, 1170x825) draws that table at
``x 460..1160, y -190..-10`` screen = ``(460, 10)-(1160, 190)`` canvas — the same
numbers the file states, measured from the picture.  Both were checked in this
batch (``evidence/530g/probes/25_sheet_symbol.py`` and the SVG walk that reads
the ``table-*`` fill rects).

**The block is bigger than the legacy constant.**  `engines.layout.TITLE_BLOCK`
carves 320 x 100 at the bottom-right (``(W - 330, 10, W - 10, 110)``, task 006's
"标题栏禁区（右下 330×110）"); the real block is 700 x 180.  The legacy rectangle
is therefore a **subset** of the real one, which is why S-01 could not be kept by
the constant: on the flyback's own sheet the island page as packed before this
batch had 41 objects inside the *real* block (``evidence/530g/report.md``).  This
module states the real one; **677 made ``engines.layout.TITLE_BLOCK`` derive from
it** (``TITLE_BLOCK_SIZE`` plus this module's ``BLADE_WIDTH_DEFAULT`` inset)
rather than re-type the estimate — one source of truth, so the shelf packer and
the keep-out no longer disagree about the table.

**Positions.**  ``Title Block Position`` selects a corner.  Only **3 =
bottom-right** is measured (every page we have that is not ``Title Block = 0``
declares 3, and the render above shows a bottom-right block), and it is the only
value `TITLE_BLOCK_POSITION_MEASURED` holds; the other three corners are the
declared reading of the selector and are marked unmeasured.  An unknown or absent
value falls back to the measured corner — a keep-out that is stated and slightly
wrong costs layout space, and one that is skipped costs the rule.
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Mapping

from .symbolprofile import Box

#: The block's own drawn size, in canvas units.  Sum of ``colSizes`` and of
#: ``rowSizes`` in the ``Drawing-Symbol_A4`` table — see the module docstring for
#: which two fixtures state it and which render draws it.
TITLE_BLOCK_SIZE: tuple[float, float] = (700.0, 180.0)

#: ``Blade Width`` as every fixture we have declares it — the frame inset, and so
#: the gap between the block and the sheet edge.  Used when a page does not state
#: one; a stated non-positive value is treated as "not stated" rather than as
#: "the block hangs off the sheet".
BLADE_WIDTH_DEFAULT: float = 10.0


def _minimum_page(margin: float) -> tuple[float, float]:
    """The smallest page that holds the block, inset by ``margin`` (656).

    The block is anchored to one corner and inset **only from the two edges it
    touches** (:func:`title_block_box`): on a bottom-right page its right edge is
    at ``x1 - margin`` and its bottom edge at ``y0 + margin``; the left and top
    edges are free.  Containment therefore needs one margin per axis, not two::

        x0 = page_x1 - margin - 700 >= page_x0   <=>   page width  >= 700 + margin
        y0 = page_y0 + margin        >= page_y0   and   y1 = y0 + 180 <= page_y1
                                                 <=>   page height >= 180 + margin

    So the minimum is ``700 + margin`` by ``180 + margin`` — ``710x190`` with the
    measured inset 10.  ``700 + 2*margin`` would be the answer only if the block
    were inset from *both* horizontal edges (centred); it is not, and the old
    two-inset constant (720x200) contradicted both this geometry and
    :func:`title_block_fits` (642A-01).
    """
    return (TITLE_BLOCK_SIZE[0] + margin, TITLE_BLOCK_SIZE[1] + margin)


#: The smallest page that can hold the block plus its inset — **one inset per
#: touched edge**, i.e. ``700x180`` plus :data:`BLADE_WIDTH_DEFAULT` on each axis.
#: Stated so a caller can refuse a page **before** the packing starts: a block
#: wider than its sheet is not a keep-out, it is a rectangle that reaches outside
#: the drawing (634A-02/03).  Derived from :func:`_minimum_page`, the same
#: expression :func:`title_block_fits` judges at, so the constant and the guard
#: cannot disagree again (642A-01).
MINIMUM_TITLE_BLOCK_PAGE: tuple[float, float] = _minimum_page(BLADE_WIDTH_DEFAULT)

#: ``Title Block Position`` -> ``(horizontal, vertical)`` corner, **as declared**.
#:
#: Only ``3`` has ever been measured (the rendered block on every page we have).
#: The other three are the reading this repo has written down, not a reading
#: anyone checked: no 2x2 grid order is claimed, because the two orderings
#: disagree about 3 and 4 and only 3 is pinned by evidence (634A-08).
TITLE_BLOCK_POSITIONS: Mapping[str, tuple[str, str]] = {
    "1": ("left", "top"),
    "2": ("left", "bottom"),
    "3": ("right", "bottom"),
    "4": ("right", "top"),
}

#: The positions this repo has actually seen on a page.  A page's own render is
#: the evidence for 3 (module docstring); 1, 2 and 4 are declared, not measured,
#: and a future batch that can drive the editor should move them here one at a
#: time.
TITLE_BLOCK_POSITION_MEASURED: frozenset[str] = frozenset({"3"})

#: What ``Title Block Position`` falls back to when the page does not state a
#: usable value: the corner that was measured.
DEFAULT_TITLE_BLOCK_POSITION = "3"

#: The one sentence for 「no position was stated at all」 — a caller that has no
#: sheet attributes to hand over, or a page whose field is blank.  672: it is
#: **not** an unreadable value.  `_corner` calls both an absent selector and a
#: value it cannot read ``assumed`` (the rectangle is the measured corner either
#: way), but only the second may be reported as 「not a position this build
#: reads」; saying that of ``None`` accuses a caller that declared nothing of
#: handing over garbage.  Both readers (:func:`title_block_box` and
#: :func:`title_block_from_sheet_attrs`) say this same sentence, so the fact has
#: one wording, not three.
UNSTATED_POSITION_NOTE = (
    "title block: the page states no `Title Block Position`, so the measured "
    f"corner {DEFAULT_TITLE_BLOCK_POSITION!r} was assumed"
)

#: The lead every box-only sentence opens with (667): what the call was, and what
#: it was not, handed.  No inset or corner branch may move this half.
BOX_ONLY_LEAD = (
    "title block: this call was handed a page box and no sheet attributes, so "
)

#: The corner half of that sentence — two wordings, never one (681 / 642A-02):
#: a corner the caller handed over is a **reading**, a corner it did not is an
#: assumption about the one measured corner.
BOX_ONLY_CORNER_ASSUMED = "the corner is assumed to be {corner!r}"
BOX_ONLY_CORNER_STATED = "the corner is the declared {corner!r}"

#: The inset half — **one wording per source** (683).  ``{inset:g}`` is the margin
#: the rectangle actually uses, and it is only 「the measured default」 when the
#: caller declared no ``border`` at all.  681 fixed this half of the sentence for
#: the corner and left the inset calling itself a default even when the caller
#: had declared ``border=20`` — 声明值被说成默认值, the same lie one axis over.  A
#: declaration this build cannot read is now reported *as* unreadable next to the
#: default that stood in for it: keeping the value while losing the fact that it
#: was not the caller's number is the silent fallback 683 forbids.
BOX_ONLY_INSET_DEFAULT = "the inset is the measured default {inset:g}"
BOX_ONLY_INSET_DECLARED = "the inset is the declared {inset:g}"
BOX_ONLY_INSET_UNREADABLE = (
    "the declared border {border!r} is not an inset this build reads, so the "
    "inset is the measured default {inset:g}"
)

#: 667's box-only sentence, templated.  It is **true** only of a call that stated
#: neither a corner nor a ``border``: the rectangle then really is the measured
#: defaults'.
BOX_ONLY_ASSUMED_NOTE = (
    BOX_ONLY_LEAD + BOX_ONLY_CORNER_ASSUMED + " and " + BOX_ONLY_INSET_DEFAULT
)

#: 681 / 642A-02: the same disclosure when the caller **did** hand a corner over.
#: `position` reaches `title_block_box` unchanged, so ``position='1'`` is a
#: corner-1 rectangle; the sentence above kept calling that corner an assumed
#: ``'3'`` — 做了与说的相反.  Only the *inset* is an assumption in this branch, so
#: the connector keeps the 681 wording 「and only」 — and only for the inset that
#: really is the measured default (683).
BOX_ONLY_STATED_NOTE = (
    BOX_ONLY_LEAD
    + BOX_ONLY_CORNER_STATED
    + " and only "
    + BOX_ONLY_INSET_DEFAULT
)

#: ``Title Block`` -> the symbol's template selector, as far as this repo can
#: read it: every page that has a title block declares ``1``, and the one page
#: that declares ``0`` (级联多电平-主拓扑, 900x825) declares no block size at all.
#: That reading is **unverified** — nothing here has seen a page with ``0``
#: rendered — so it is only honoured by
#: :func:`title_block_from_sheet_attrs`, which is the reader that has the
#: attribute in front of it; a caller with no attributes (the compiler path)
#: always reserves the block, which is the safe direction to be wrong in.
NO_TITLE_BLOCK = "0"


class PageFrameError(ValueError):
    """A page that cannot hold its own title block (634A-02/03)."""


def _as_float(value: Any) -> float | None:
    """``value`` as a float, or ``None`` when it is not a usable number."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _corner(position: Any) -> tuple[tuple[str, str], bool]:
    """``((horizontal, vertical), assumed)`` for a declared position.

    ``assumed`` is true when the value is not one this build reads — an absent
    selector, ``0``, ``9``, ``right-bottom``.  The *rectangle* is the same as a
    declared ``3`` would give (the measured corner, and 634A-01's safe direction),
    but the caller can now tell the two apart and say so (634A-07).
    """
    text = str(position).strip() if position is not None else ""
    corner = TITLE_BLOCK_POSITIONS.get(text)
    if corner is None:
        return TITLE_BLOCK_POSITIONS[DEFAULT_TITLE_BLOCK_POSITION], True
    return corner, False


def _states_no_position(position: Any) -> bool:
    """Is ``position`` simply **not declared**, rather than declared and unread?

    672.  ``None`` is what a caller hands over when it has no sheet attributes,
    and a blank string is an empty field; `_corner` calls both "absent" and falls
    back to the measured corner.  Neither is a value this build failed to read —
    ``0`` and ``9`` are.  The distinction only decides **which sentence** the
    assumption is reported in (:data:`UNSTATED_POSITION_NOTE` vs 634A-07's
    「not a position this build reads」); the rectangle is the same either way.
    """
    return position is None or not str(position).strip()


def _keepout_inset(border: Any) -> tuple[float, str]:
    """``(margin, source)`` — the inset a box-only keep-out is drawn at, and why.

    ``source`` is ``"declared"`` (the caller handed a usable number over),
    ``"default"`` (it handed nothing over) or ``"unreadable"`` (it handed
    something over that this build cannot use — a negative number, a blank
    string, a word, a NaN).  The last two draw the rectangle at the same margin,
    which is exactly why they may not share a sentence (683): the rectangle
    cannot tell a caller that its ``border`` was ignored — only the note can.

    The margin is bit-for-bit what this module floored at before 683
    (``_as_float`` then ``< 0`` then the default), so no rectangle moves.
    """
    if border is None:
        return BLADE_WIDTH_DEFAULT, "default"
    declared = _as_float(border)
    if declared is None or declared < 0:
        return BLADE_WIDTH_DEFAULT, "unreadable"
    return declared, "declared"


def _box_only_note(position: Any, margin: float, source: str, border: Any) -> str:
    """The one sentence a box-only call gets, corner half and inset half apart.

    The two axes are independent (683): the corner comes from ``position``
    (:func:`_corner`, 681) and the inset from ``border`` (:func:`_keepout_inset`),
    and each half names the source of **its own** value.  Wording only — the
    rectangle is :func:`title_block_box`'s, computed from the same ``margin``
    quoted here, so the sentence and the geometry cannot disagree about the
    number either.  Every branch returns a sentence: 683 removes the wrong
    source, never the disclosure.
    """
    _shape, assumed = _corner(position)
    if assumed:
        corner = BOX_ONLY_CORNER_ASSUMED.format(corner=DEFAULT_TITLE_BLOCK_POSITION)
        connector = " and "
    else:
        corner = BOX_ONLY_CORNER_STATED.format(corner=str(position).strip())
        # 681's 「and only」 belongs to the branch where the inset alone is an
        # assumption; a declared or unreadable border has its own wording (683).
        connector = " and only "
    if source == "declared":
        inset = BOX_ONLY_INSET_DECLARED.format(inset=margin)
        connector = " and "
    elif source == "unreadable":
        inset = BOX_ONLY_INSET_UNREADABLE.format(border=border, inset=margin)
        connector = " and "
    else:
        inset = BOX_ONLY_INSET_DEFAULT.format(inset=margin)
    return BOX_ONLY_LEAD + corner + connector + inset


def _inset(attrs: Mapping[str, Any]) -> tuple[float, str]:
    """``(margin, note)`` — the frame inset a page declares.

    ``Blade Width`` first, then ``Border``, then :data:`BLADE_WIDTH_DEFAULT`.  A
    non-positive number is "not stated", the reading this module has always had:
    a stated ``0`` must not hang the block off the sheet.  ``note`` is empty
    unless the inset came from ``Border`` — which is the *frame's* inset, not the
    block's, so a page that states only that one is worth saying out loud
    (634A-04).  The two are not compared when both are stated: on every measured
    page ``Border`` is the frame line width (1) and ``Blade Width`` the gap (10),
    so "they disagree" is the normal case, not a defect.
    """
    blade = _as_float(attrs.get("Blade Width"))
    if blade is not None and blade > 0:
        return blade, ""
    border = _as_float(attrs.get("Border"))
    if border is not None and border > 0:
        return border, (
            f"`Blade Width` is not stated, so the block is inset by the frame's own "
            f"`Border` ({border:g})"
        )
    return BLADE_WIDTH_DEFAULT, ""


def title_block_fits(
    page_box: Box, *, border: float = BLADE_WIDTH_DEFAULT
) -> bool:
    """Can this page hold the block and its inset on both touched edges (634A-02)?

    A rectangle wider or taller than the sheet is not a keep-out: nothing can be
    packed clear of it, and a plan that carries it across a run carries a
    rectangle that reaches outside the drawing.  The caller decides whether to
    refuse the page — this is the measurement, not the policy.

    The measurement is :func:`_minimum_page`'s own ``block + one margin`` per
    axis — the block is anchored at a corner and inset only from the edges it
    touches, so the free edges need no margin.  ``MINIMUM_TITLE_BLOCK_PAGE`` is
    that same expression at :data:`BLADE_WIDTH_DEFAULT`, which is why
    ``title_block_fits(MINIMUM_TITLE_BLOCK_PAGE)`` is ``True`` and ``False`` one
    unit below it on either axis (642A-01).
    """
    margin = _as_float(border)
    if margin is None or margin < 0:
        margin = BLADE_WIDTH_DEFAULT
    minimum = _minimum_page(margin)
    return (page_box[2] - page_box[0]) >= minimum[0] and (
        page_box[3] - page_box[1]
    ) >= minimum[1]


def title_block_box(
    page_box: Box,
    *,
    border: float = BLADE_WIDTH_DEFAULT,
    position: Any = DEFAULT_TITLE_BLOCK_POSITION,
    notes: list[str] | None = None,
) -> Box:
    """The title block's rectangle on ``page_box``, in the page's own coordinates.

    ``page_box`` is ``(x0, y0, x1, y1)`` in canvas units, y **up** (010c), exactly
    the box `drawcompiler.CompileBudget.page_box` and
    `islandlayout.PageBudget.page_box` take.  ``border`` is the frame inset
    (``Blade Width``); it is floored at 0 so a stated 0 puts the block flush with
    the corner instead of outside the sheet.

    The block keeps its own size (``TITLE_BLOCK_SIZE``) — it does not scale with
    the sheet — and is anchored to the corner ``position`` names, inset by
    ``border`` from both edges it touches.

    ``position`` that is **not stated at all** (``None``, or a blank string) is
    not an unreadable value: the note says the page stated no position
    (:data:`UNSTATED_POSITION_NOTE`), while a value that *is* stated and still
    not read (``0``, ``9``, ``right-bottom``) keeps the 「not a position this
    build reads」 sentence 634A-07 pinned (672).
    """
    width, height = TITLE_BLOCK_SIZE
    margin = _as_float(border)
    if margin is None or margin < 0:
        margin = BLADE_WIDTH_DEFAULT
    (horizontal, vertical), assumed = _corner(position)
    if assumed and notes is not None:
        # 634A-07: the rectangle looks like a declared `3`; only this says it is not.
        # 672: an *absent* selector is not a value this build failed to read.  A
        # box-only call used to be told 「None is not a position this build reads」
        # — a normal default reported as bad input, next to a note that already
        # said the corner was assumed.  The two sources now say what they are.
        if _states_no_position(position):
            notes.append(UNSTATED_POSITION_NOTE)
        else:
            notes.append(
                f"title block: {position!r} is not a position this build reads, so "
                f"the measured corner {DEFAULT_TITLE_BLOCK_POSITION!r} was assumed"
            )
    if horizontal == "left":
        x0, x1 = page_box[0] + margin, page_box[0] + margin + width
    else:
        x0, x1 = page_box[2] - margin - width, page_box[2] - margin
    if vertical == "bottom":
        y0, y1 = page_box[1] + margin, page_box[1] + margin + height
    else:
        y0, y1 = page_box[3] - margin - height, page_box[3] - margin
    return (x0, y0, x1, y1)


def page_box_from_sheet_attrs(attrs: Mapping[str, Any]) -> Box | None:
    """The page's own box ``(0, 0, Width, Height)``, or ``None`` when unstated.

    A page's origin is its bottom-left corner in canvas units — the frame the
    island page packs in and the one `--page-box 0,0,W,H` states by hand — so a
    page reader that has the declared attributes has the box too. ``None`` means
    the page stated no usable ``Width``/``Height``; it never means A4.
    """
    width = _as_float(attrs.get("Width"))
    height = _as_float(attrs.get("Height"))
    if width is None or height is None or width <= 0 or height <= 0:
        return None
    return (0.0, 0.0, width, height)


def title_block_from_sheet_attrs(
    attrs: Mapping[str, Any],
    *,
    default_position: Any = DEFAULT_TITLE_BLOCK_POSITION,
    notes: list[str] | None = None,
) -> Box | None:
    """The title block's rectangle for a page's declared sheet attributes.

    ``attrs`` is what a page reader hands over — `parsers.schematic.PageLayout`'s
    ``sheet_attrs``, i.e. the ``Width``/``Height``/``Border``/``Blade Width``/
    ``Title Block``/``Title Block Position``/region-count strings straight out of
    the file.  The page box is then ``(0, 0, Width, Height)``: a page's own origin
    is its bottom-left corner in canvas units (the same frame the island page packs
    in), which is why the width is what moves the block and the height is not read
    by it at all.

    ``None`` means **"this page states no title block"**, and there is exactly one
    such case here: ``Title Block`` is :data:`NO_TITLE_BLOCK`, or the page states
    no usable ``Width``/``Height``.  The region counts (``X``/``Y Region Count``)
    are deliberately **not** read: they divide the frame into the zone ticks the
    editor draws, and the block's size and place are independent of them — the
    two measured pages declare 6x4 and put the same 700x180 block in the corner.
    """
    template = str(attrs.get("Title Block", "") or "").strip()
    if template == NO_TITLE_BLOCK:
        return None
    box = page_box_from_sheet_attrs(attrs)
    if box is None:
        return None
    border, inset_note = _inset(attrs)
    if notes is not None and inset_note:
        notes.append(f"title block: {inset_note}")
    position = attrs.get("Title Block Position")
    if _states_no_position(position):
        # 634A-07: normalising an absent selector to the measured one is right
        # (the block has to be somewhere), but it used to become
        # indistinguishable from a page that declared it — `_corner` only spoke
        # up for a value it could not read, and by then the value was ``"3"``.
        # 672: the wording is shared with `title_block_box`'s absent branch, so
        # 「not declared」 reads the same wherever it is reported.
        if notes is not None:
            notes.append(UNSTATED_POSITION_NOTE)
        position = default_position
    return title_block_box(box, border=border, position=position, notes=notes)


def corner_from_sheet_attrs(attrs: Mapping[str, Any]) -> tuple[str, bool]:
    """``(position, assumed)`` — the corner a page's own attributes state.

    634A-01/650 taught the compile to **read** ``Title Block Position``; 662 is
    what carries that reading into the plan's note, because `keep_out_note` still
    wrote 「corner 3 (position not read at compile time)」 over a rectangle it had
    derived from corner 1 — a disclosure that told the old story (645's defect:
    做了披露、说的是旧话).

    ``assumed`` is true when the page states no value this build reads — an
    absent selector, ``0``, ``9``, ``right-bottom`` — which is :func:`_corner`'s
    own judgement, so the note and the rectangle cannot disagree.  The pair is
    handed to :func:`keep_out_note`; that function does not re-derive it.
    """
    text = str(attrs.get("Title Block Position", "") or "").strip()
    _shape, assumed = _corner(text if text else None)
    if assumed:
        return DEFAULT_TITLE_BLOCK_POSITION, True
    return text, False


def title_block_keepouts(
    page_box: Box | None,
    *,
    position: Any = None,
    border: float | None = None,
    has_title_block: bool | None = None,
    notes: list[str] | None = None,
) -> tuple[Box, ...]:
    """The keep-out a compile states for a page it was handed, or ``()`` for none.

    ``page_box is None`` (no page stated) means the drawing defines its own frame,
    and a drawing with no sheet has no sheet's title block to keep out of.

    The three optional inputs are what 634A-01/-05 added: a caller that has the
    page's **attributes** hands them over (`position=`, `border=`,
    `has_title_block=`), and a caller that does not says so by leaving them
    ``None``.  ``None`` still reserves the block — the safe direction, since a
    skipped keep-out costs the rule — but every step that was an assumption is
    written into ``notes`` instead of being indistinguishable from a reading
    (634A-05: `Title Block=0` used to give one answer here and another from
    `title_block_from_sheet_attrs`).

    ``position=`` that **is** stated is a reading, not an assumption: 681 makes
    the box-only note say ``the declared '1'`` and leave only the inset an
    assumption, because that position is what decides the rectangle below
    (642A-02).  ``border=`` has a source of its own and 683 makes the note say
    it: a usable declaration is quoted as **declared**, an absent one as the
    **measured default**, and one this build cannot read (negative, blank, not a
    number, NaN) is named as unreadable next to the default that replaced it —
    a fallback that keeps the number and drops the fact is not allowed to hide
    behind the value's own wording.  The two axes are independent: the corner
    half and the inset half each state their own source.
    The three cases keep their own sentences: stated corner
    (:data:`BOX_ONLY_STATED_NOTE`), no corner at all (:data:`BOX_ONLY_ASSUMED_NOTE`
    plus :data:`UNSTATED_POSITION_NOTE` from `title_block_box`), and
    ``has_title_block=False`` (656's 「no keep-out was reserved」).

    A page smaller than the block (642A-01 / 634A-02) still answers with a
    keep-out, but **only with the part of the block that is on the sheet**: the
    rectangle returned never reaches outside ``page_box``.  The whole raw
    rectangle and the reason are written into ``notes``, so the caller can refuse
    the page at its own entrance (岳 J3) while the packer keeps clear of the block
    it can see.  ``notes=None`` therefore clips silently — a caller that wants the
    disclosure must pass the list.
    """
    if page_box is None:
        return ()
    if has_title_block is False:
        if notes is not None:
            notes.append(
                "title block: the page declares `Title Block = 0`, so no title-block "
                "keep-out was reserved"
            )
        return ()
    margin, inset_source = _keepout_inset(border)
    if has_title_block is None and notes is not None:
        # The sentence states the assumptions this helper makes when it has no
        # sheet attrs to read: the inset, and — only when no corner was handed
        # over — the corner too.  It used to end at "and the inset the measured
        # default" (667 fixed that half-sentence) and it used to say
        # 「the corner is assumed to be '3'」 for **every** call, including one
        # that passed ``position='1'`` and got a corner-1 rectangle back
        # (642A-02: 做了与说的相反).  `_corner` is the same judgement
        # `title_block_box` makes below, so the two cannot disagree again.
        #
        # 683: the inset half has a source too.  ``_keepout_inset`` judged it once
        # — the same judgement the rectangle below is drawn from — so a declared
        # ``border=20`` is quoted as declared, an absent one as the measured
        # default, and a declaration this build cannot read is named next to the
        # default that replaced it instead of passing itself off as that default.
        # `_box_only_note` keeps the corner half (681) and the inset half on
        # their own axes; neither may speak for the other.
        notes.append(_box_only_note(position, margin, inset_source, border))
    if title_block_fits(page_box, border=margin):
        return (
            title_block_box(page_box, border=margin, position=position, notes=notes),
        )
    # 634A-02/633A-05 + 642A-01. The block is bigger than the sheet. The
    # **refusal** is a policy and belongs at the compile entrance, which is where
    # a page box is chosen (岳 J3: 松一点 — do not hard-refuse inside a geometry
    # helper, but say the fact out loud so the caller can judge); `title_block_fits`
    # and `PageFrameError` are the two symbols that entrance needs.  The *geometry*
    # this helper returns, however, must never reach outside the drawing, so the
    # rectangle is clipped to the sheet instead of being returned whole: the
    # in-sheet part is still a real keep-out (dropping it would let the packer put
    # parts under the block that is visible on the page), and the raw reading is
    # kept in `notes` — clipping must not be silent.  A page so small that no part
    # of the block lands on it has no keep-out at all, and says that too.
    block = title_block_box(page_box, border=margin, position=position, notes=notes)
    clipped = (
        max(block[0], page_box[0]),
        max(block[1], page_box[1]),
        min(block[2], page_box[2]),
        min(block[3], page_box[3]),
    )
    minimum = MINIMUM_TITLE_BLOCK_PAGE
    empty = clipped[2] <= clipped[0] or clipped[3] <= clipped[1]
    if notes is not None:
        notes.append(
            f"title block: the sheet is {page_box[2] - page_box[0]:g}x"
            f"{page_box[3] - page_box[1]:g}, smaller than the block it has to "
            f"hold ({TITLE_BLOCK_SIZE[0]:g}x{TITLE_BLOCK_SIZE[1]:g} plus the "
            f"frame inset {margin:g}) — the block's rectangle "
            f"({block[0]:g}, {block[1]:g}, {block[2]:g}, {block[3]:g}) reaches "
            f"outside the drawing"
            + (
                " and no part of it lands on the sheet, so no title-block keep-out "
                f"was reserved; the smallest page is {minimum[0]:g}x{minimum[1]:g}"
                if empty
                else f"; the keep-out was clipped to the sheet: "
                f"({clipped[0]:g}, {clipped[1]:g}, {clipped[2]:g}, {clipped[3]:g})"
                f"; the smallest page is {minimum[0]:g}x{minimum[1]:g}"
            )
        )
    if empty:
        return ()
    return (clipped,)


#: The prefix of the note a compile writes into the **plan** when it reserved a
#: sheet's title block.  A plan is a file that travels (054 §四.1) and the
#: landing stage is a different run, so the fact "this drawing was packed for
#: this sheet, with the block kept out" has to be written down — a landing that
#: could not read it could not tell a protected drawing from the 530F/532 one
#: that landed 32 primitives in the title block.
KEEP_OUT_NOTE_PREFIX = "S-01 plan keep-out:"

#: ``page box (x0, y0, x1, y1)`` and ``title block (...)`` as
#: :func:`keep_out_note` writes them.  Parsed back by
#: :func:`page_keep_out_from_notes`; every value is spelled ``%.17g``, the
#: shortest form that parses back to the same Python float, because the landing
#: compares these boxes at 1e-6 (``cli._draw_same_box``) and the note is the only
#: carrier of the sheet between the two runs.  ``%g``'s 6 significant digits wrote
#: 1234.567 as ``1234.57`` and 1169.0049999 as ``1169``, which the landing then
#: called a different sheet.
_KEEP_OUT_PATTERN = re.compile(
    r"page box \(\s*([-0-9.eE+]+)\s*,\s*([-0-9.eE+]+)\s*,\s*([-0-9.eE+]+)\s*,\s*([-0-9.eE+]+)\s*\)"
    r"\s*,?\s*(?:title block|keep-out)\s*\(\s*"
    r"([-0-9.eE+]+)\s*,\s*([-0-9.eE+]+)\s*,\s*([-0-9.eE+]+)\s*,\s*([-0-9.eE+]+)\s*\)"
)


#: The prefix of the note a compile writes when the page it packed for declares
#: **no** title block (`Title Block = 0`).  650 left that case with no record at
#: all, so `draw apply` could read it only as 「reserved nothing」 and refused a
#: legal drawing with `island_page_title_block_not_reserved` — a page that has no
#: table can never clear one, so the fact had to become sayable (662).
#:
#: It is deliberately **not** :data:`KEEP_OUT_NOTE_PREFIX` plus a suffix: a
#: reader that looks for a *reservation* by prefix must keep answering 「no
#: reservation」 for this plan (that is the shape 530F/532 carry, and what
#: refusal depends on), and only :func:`page_no_block_from_notes` claims this
#: record.  「无块」 and 「完全没 reservation」 are told apart by **which** reader
#: answers; the older contract that both look like `None` to the reservation
#: reader is kept on purpose.
NO_BLOCK_NOTE_PREFIX = "S-01 plan: no title block"

#: ``page box (...)`` inside a :data:`NO_BLOCK_NOTE_PREFIX` line.  Same
#: ``%.17g`` spelling as the reservation note, for the same reason: the landing
#: compares sheets at 1e-6 (``cli._draw_same_box``) and the note is the only
#: carrier of the sheet between the two runs.
_NO_BLOCK_PATTERN = re.compile(
    r"page box \(\s*([-0-9.eE+]+)\s*,\s*([-0-9.eE+]+)\s*,"
    r"\s*([-0-9.eE+]+)\s*,\s*([-0-9.eE+]+)\s*\)"
)


def _note_corner(position: Any, assumed: bool | None) -> tuple[str, str]:
    """``(corner, tag)`` — the corner the compile used, and what it *was*.

    ``assumed is None`` is a caller that handed no reading over: the box-only
    derivation, whose corner is the measured default and whose note has always
    said the position was never read (634A-06).  A caller that **has** the
    page's attributes says which case it is — ``False`` is a corner the page
    states (「declared」), ``True`` is a value this build does not read
    (「assumed」) — and nothing here guesses between them: 650 read the position
    at compile time, so a note that still said 「not read」 was telling the old
    story (645's defect, one layer down).
    """
    corner = (
        DEFAULT_TITLE_BLOCK_POSITION if position is None else str(position).strip()
    )
    if assumed is None:
        return corner, "assumed / position not read at compile time"
    return corner, ("assumed" if assumed else "declared")


def keep_out_note(
    page_box: Box,
    keepouts: Iterable[Box] | None,
    *,
    position: Any = None,
    assumed: bool | None = None,
) -> str:
    """The note a compile writes so a later landing can read what it reserved.

    One line, machine-readable on the way back in
    (:func:`page_keep_out_from_notes`), and it says **which page** as well as
    which rectangle: a plan packed for a 1170-wide sheet landed on a 1655-wide
    one must be refused, and the block on the two is not the same rectangle.

    ``position`` / ``assumed`` are the corner the compile actually used, as the
    caller read it (:func:`corner_from_sheet_attrs` over the page's own
    attributes).  They are **not** re-derived here: the note may not claim a
    reading the caller did not make, and it may not hide one it did.

    ``keepouts is None`` is the third case 662 makes sayable — the page declares
    no title block at all.  It writes a :data:`NO_BLOCK_NOTE_PREFIX` line that
    :func:`page_no_block_from_notes` parses back to the page box, while
    :func:`page_keep_out_from_notes` keeps answering ``None`` for it, exactly as
    it does for 「nothing was reserved」.
    """
    box = (
        f"({page_box[0]:.17g}, {page_box[1]:.17g}, {page_box[2]:.17g}, "
        f"{page_box[3]:.17g})"
    )
    if keepouts is None:
        return (
            f"{NO_BLOCK_NOTE_PREFIX} — page box {box} declares "
            f"`Title Block = {NO_TITLE_BLOCK}` at compile time, so no title-block "
            "keep-out was reserved and there is no table on this page to clear"
        )
    boxes = tuple(keepouts)
    if not boxes:
        return f"{KEEP_OUT_NOTE_PREFIX} nothing was reserved"
    rect = boxes[0]
    corner, tag = _note_corner(position, assumed)
    return (
        f"{KEEP_OUT_NOTE_PREFIX} page box {box}, title block "
        f"({rect[0]:.17g}, {rect[1]:.17g}, {rect[2]:.17g}, {rect[3]:.17g}); "
        f"corner {corner} ({tag}), "
        f"fits {'yes' if title_block_fits(page_box) else 'no'} — the sheet's own "
        "table is a keep-out, so the packing was told to clear it"
    )


def page_no_block_from_notes(notes: Iterable[Any]) -> Box | None:
    """The page box of a plan that recorded 「this page has no title block」, or ``None``.

    662.  :func:`page_keep_out_from_notes` answers ``None`` both for a plan that
    reserved nothing (530F deviation 4 / 532 — the shape a landing must refuse)
    and for a plan whose page declares ``Title Block = 0`` (a legal drawing that
    must be allowed to land).  The two are *not* the same news, so the second one
    has its own reader: a landing asks this one **first** and only falls back to
    the refusal when both are silent.
    """
    for note in notes:
        text = str(note)
        if not text.startswith(NO_BLOCK_NOTE_PREFIX):
            continue
        found = _NO_BLOCK_PATTERN.search(text)
        if found is None:
            continue
        values = tuple(float(item) for item in found.groups())
        return (values[0], values[1], values[2], values[3])
    return None


def page_keep_out_from_notes(notes: Iterable[Any]) -> tuple[Box, Box] | None:
    """``(page_box, title_block)`` out of a plan's own notes, or ``None``.

    ``None`` is the answer for a plan that never reserved anything — the two
    drawings that landed in a title block (530F deviation 4, 532's page A) carry
    exactly this shape, and the landing stage reads it as a refusal rather than
    as an absence of news.
    """
    for note in notes:
        text = str(note)
        if not text.startswith(KEEP_OUT_NOTE_PREFIX):
            continue
        found = _KEEP_OUT_PATTERN.search(text)
        if found is None:
            continue
        values = tuple(float(item) for item in found.groups())
        return (
            (values[0], values[1], values[2], values[3]),
            (values[4], values[5], values[6], values[7]),
        )
    return None
