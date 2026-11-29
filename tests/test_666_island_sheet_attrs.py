"""666: an island page reads the page's **own** sheet attributes, not only its box.

648 made ``islandlayout._sheet_keepouts`` derive the title block from ``page_box``
so a caller that stated a sheet and no keep-outs still reserved it (633A-02).  661
taught the compile path that the page's declared attributes are the statement of
where the block is — but only for the gate: ``drawcompiler._try_island_variants``
built the island packer's ``PageBudget`` without them, and ``_sheet_keepouts``
derived the measured corner a second time on top of the declared one.

The result was a **phantom block**: a page declaring ``Title Block Position = 1``
was reserved its own ``(10, 635, 710, 815)`` *and* the assumed corner 3
``(460, 10, 1160, 190)``, so the floor was the phantom's top edge ``190`` instead
of the blank band's ``123.75`` (825 x 15%) — 66.25 units of height thrown away.

This batch gives ``PageBudget`` the page's attribute record
(``sheet_attrs``, the tail field, default ``None``), makes ``_sheet_keepouts``
pick the reader the way ``drawcompiler._stated_title_block_keepouts`` already
does — ``title_block_from_sheet_attrs`` when the caller has the attributes,
``title_block_keepouts`` (the measured-corner assumption, with its note) when it
does not — and hands the record from ``CompileBudget`` to the packer's budget
(one line, ``drawcompiler.py:20229``).

Measured on this tree (``.tmp_666/probe_666.py``, flyback, 1170x825):

========  ====================================  =======  ====================
page      keep-outs                             floor    bbox
========  ====================================  =======  ====================
pos 1     ``(10, 635, 710, 815)``                123.75   y 125.0 … 500.5
pos 2     ``(10, 10, 710, 190)``                 190.0    y 190.0 … 570.5
pos 3     ``(460, 10, 1160, 190)``               190.0    y 190.0 … 570.5
pos 4     ``(460, 635, 1160, 815)``              123.75   y 125.0 … 500.5
none      ``(460, 10, 1160, 190)`` (assumed)     190.0    y 190.0 … 570.5
``Title Block = 0``  ``()``                      123.75   y 125.0 … 505.5
========  ====================================  =======  ====================

The tests pin the membership of the set (not just its count), the floor, the
packed box, the independent audit ``keepout_conflicts``, the two corners' offsets
float for float, and the production path's own two readings (the budget the
packer received and the page it packed) so neither the islandlayout branch nor
the one-line hand-over can be deleted without a red test.
"""

from __future__ import annotations

import pytest

import test_530g_title_block_keepout as g530
from test_054_draw_cli import _stub_editor, _stub_export
from test_533_island_guard import (
    FLYBACK_CIRCUIT,
    FLYBACK_LIBRARY,
    FLYBACK_PRESENTATION,
    LIVE_SHEET,
    _PageEditor,
)

from boardwise import cli
from boardwise.engines import drawcompiler as dc
from boardwise.engines import islandlayout as il

#: 岳's flyback sheet, the one 530g/665 measure on.
SHEET = (0.0, 0.0, 1170.0, 825.0)
CORNER_1 = (10.0, 635.0, 710.0, 815.0)
CORNER_2 = (10.0, 10.0, 710.0, 190.0)
CORNER_3 = (460.0, 10.0, 1160.0, 190.0)
CORNER_4 = (460.0, 635.0, 1160.0, 815.0)
#: The drawing's own extent with a bottom-corner block (665's measured value).
DRAWING_BBOX = (20.535064572425824, 190.0, 1023.1874485165794, 570.5)
#: The stacking height the ceiling split measures a band against.
BODY = 379.5
#: The offsets every bottom-corner page had before 666 — the two corners that
#: may not move must still land here exactly.
FLYBACK_OFFSETS = {
    "bridge": (600.0, 235.0),
    "control": (140.0, 520.0),
    "feedback": (605.0, 515.0),
    "primary": (140.0, 295.0),
    "secondary": (935.0, 265.0),
}


def _attrs(position: str, *, block: str = "1", width: int = 1170, height: int = 825):
    """The sheet attributes a live page hands over (the 650/661 spelling)."""
    return {
        "Width": str(width), "Height": str(height), "Blade Width": "10",
        "Title Block": block, "Title Block Position": position,
    }


def _packed(sheet, attrs=None, keepouts=()) -> il.PackedPage:
    circuit, presentation, book = g530._flyback()
    return il.island_page(
        circuit, presentation, book,
        page_budget=il.PageBudget(
            page_box=sheet, keepouts=tuple(keepouts), sheet_attrs=attrs,
        ),
    )


def _compiled(monkeypatch, budget):
    """Compile through the engine and keep the packer's budget and page."""
    circuit, presentation, book = g530._flyback()
    seen: dict = {}
    original = il.island_page

    def capture(*args, page_budget=None, **kwargs):
        page = original(*args, page_budget=page_budget, **kwargs)
        seen["budget"] = page_budget
        seen["page"] = page
        return page

    monkeypatch.setattr(il, "island_page", capture)
    result = dc.compile(circuit, presentation, book, budget)
    return result, seen


# ------------------------------------------------- the declared corner is the set


def test_a_declared_corner_one_is_the_only_block(monkeypatch) -> None:
    """Position 1: one block, the blank band's floor, and the compile says so.

    The old reading — ``(CORNER_1, CORNER_3)`` and ``floor=190`` — was the phantom
    block the packer derived on top of the declared one.  The causal assertions
    are the set's membership and the floor: a phantom cannot be filtered out
    without them, and the compile's own notes are read as the third witness.
    """
    page = _packed(SHEET, _attrs("1"))
    assert page.keepouts == (CORNER_1,), page.keepouts
    assert page.floor == 123.75, page.floor
    assert page.floor == pytest.approx(825.0 * 0.15), page.floor
    box = page.bbox()
    assert box[1] >= page.floor - 1e-9, box
    assert box[3] == pytest.approx(500.5), box
    assert box[3] <= CORNER_1[1] + 1e-9, box
    assert page.keepout_conflicts == [], page.keepout_conflicts
    assert any(
        "ceiling=635" in note and "band=511.25" in note
        and f"body={BODY:g}" in note
        for note in page.notes
    ), page.notes
    assert not any("assumed" in note for note in page.notes), page.notes

    result, seen = _compiled(
        monkeypatch, dc.CompileBudget(page_box=SHEET, sheet_attrs=_attrs("1")),
    )
    assert seen["budget"].sheet_attrs == _attrs("1"), seen["budget"].sheet_attrs
    assert seen["budget"].keepouts == (CORNER_1,), seen["budget"].keepouts
    assert seen["page"].keepouts == (CORNER_1,), seen["page"].keepouts
    assert seen["page"].floor == 123.75, seen["page"].floor
    assert result.ok is True, [item.render() for item in result.failures]
    assert len(result.candidates) == 1
    notes = "\n".join(result.notes)
    assert "S-01 keep-out: 1 keep-out box(es)" in notes, notes
    assert "floor=123.75" in notes and "band=511.25" in notes, notes


# ------------------------------------------------------- the corners that may not move


def test_the_two_bottom_corners_do_not_move() -> None:
    """Positions 2 and 3: the block is still at the bottom, float for float.

    ``Title Block Position`` 2/3 puts the block in the lower half, so the floor is
    the block's top edge ``190`` exactly as it was, the packed box and every
    island offset are unchanged, and no ceiling is manufactured.  The block is
    still one entry — the declaration and the caller's own keep-out are the same
    rectangle, merged by the 1e-9 union.
    """
    for position, block in (("2", CORNER_2), ("3", CORNER_3)):
        page = _packed(SHEET, _attrs(position), (block,))
        assert page.keepouts == (block,), (position, page.keepouts)
        assert page.floor == 190.0, position
        assert page.bbox() == pytest.approx(DRAWING_BBOX, abs=1e-9), position
        assert page.offsets == FLYBACK_OFFSETS, (position, page.offsets)
        assert page.keepout_conflicts == [], (position, page.keepout_conflicts)
        assert not any(note.startswith("ceiling:") for note in page.notes), (
            position, page.notes,
        )


# ------------------------------------------------------------ no attributes: unchanged


def test_no_attributes_keeps_the_assumed_corner(monkeypatch) -> None:
    """The offline/no-attribute page is byte-identical to 648's behaviour.

    This is the control the lead asked for separately: with no ``sheet_attrs`` the
    packer must still derive the measured corner from the box (and say so in a
    note), the page must still pack at ``floor=190`` with the 665 bbox, and the
    compile path must hand the packer a ``None`` record.  A branch that also
    changed this path would be a regression, not a fix.
    """
    page = _packed(SHEET)
    assert page.keepouts == (CORNER_3,), page.keepouts
    assert page.floor == 190.0, page.floor
    assert page.bbox() == pytest.approx(DRAWING_BBOX, abs=1e-9), page.bbox()
    assert page.offsets == FLYBACK_OFFSETS, page.offsets
    assert any("assumed" in note for note in page.notes), page.notes
    assert any("no sheet attributes" in note for note in page.notes), page.notes

    result, seen = _compiled(monkeypatch, dc.CompileBudget(page_box=SHEET))
    assert seen["budget"].sheet_attrs is None, seen["budget"].sheet_attrs
    assert seen["page"].keepouts == (CORNER_3,), seen["page"].keepouts
    assert seen["page"].floor == 190.0, seen["page"].floor
    assert result.ok is True, [item.render() for item in result.failures]
    assert "packed up from y=190" in "\n".join(result.notes)


# ------------------------------------------------------------- Title Block = 0


def test_a_page_that_declares_no_block_reserves_none() -> None:
    """``Title Block = 0`` on an island page: no block at all, and it says why.

    Before this batch the packer derived the measured corner even here (the gate
    had learnt the switch in 661).  The declared record answers ``None``, so the
    set is empty, the floor is the blank band and nothing lifts the page; the note
    says the attributes stated no block rather than the wrong "no box" sentence.
    """
    page = _packed(SHEET, _attrs("1", block="0"))
    assert page.keepouts == (), page.keepouts
    assert page.floor == 123.75, page.floor
    assert page.keepout_conflicts == [], page.keepout_conflicts
    assert any(
        "the page's own sheet attributes state no title block" in note
        for note in page.notes
    ), page.notes


# --------------------------------------------------------------- the CLI end


def test_the_cli_island_path_carries_the_live_attributes(monkeypatch) -> None:
    """`draw plan --page` -> `_draw_compile` -> `CompileBudget` -> `PageBudget`.

    The live page declares corner 1; the packer must receive that record and pack
    the phantom-free page (floor 123.75).  The capture is the production wiring —
    deleting the CLI's hand-over or the engine's one-line pass-through turns this
    red (M2/M4), which is what a test of the *end* has to do.
    """
    attrs = {**LIVE_SHEET, "Title Block Position": "1"}
    captured: dict = {}
    original = il.island_page

    def capture(*args, page_budget=None, **kwargs):
        page = original(*args, page_budget=page_budget, **kwargs)
        captured["budget"] = page_budget
        captured["page"] = page
        return page

    monkeypatch.setattr(il, "island_page", capture)
    _stub_editor(monkeypatch, _PageEditor(page="page-1", attrs=attrs))
    _stub_export(monkeypatch)
    code = cli.main([
        "draw", "plan",
        "--circuit", str(FLYBACK_CIRCUIT),
        "--presentation", str(FLYBACK_PRESENTATION),
        "--profiles", str(FLYBACK_LIBRARY),
        "--page", "page-1", "--instance", "inst-1",
        "--lcsc", "R3=C23242", "--lcsc", "R15=C23242",
    ])
    assert code == 0
    assert captured["budget"].sheet_attrs == attrs, captured["budget"].sheet_attrs
    assert captured["page"].keepouts == (CORNER_1,), captured["page"].keepouts
    assert captured["page"].floor == 123.75, captured["page"].floor
    assert captured["page"].keepout_conflicts == [], (
        captured["page"].keepout_conflicts
    )
