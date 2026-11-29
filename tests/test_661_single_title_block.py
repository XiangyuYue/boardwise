"""661: one page, one title block.

650 handed the page's **declared** block to the compile through
``budget.keepouts``, but the engine derived the block itself as well
(``drawcompiler._island_keepouts`` asked ``pageframe.title_block_keepouts``
unconditionally).  A page declaring corner 1 was therefore reserved two blocks:

    budget.keepouts      ((10.0, 635.0, 710.0, 815.0),)
    dc._island_keepouts  ((10.0, 635.0, 710.0, 815.0), (460.0, 10.0, 1160.0, 190.0))

The second rectangle is the measured corner 3 the page never stated: it lifted
the packer's floor to 190 and kept the bottom-right of the sheet unusable.

661 puts the page's own attribute record on the budget
(``CompileBudget.sheet_attrs``) and makes the engine read the block through
``pageframe.title_block_from_sheet_attrs`` — the same reader `draw apply` uses.
These tests pin the **membership of the effective set**, box for box, on both
paths (island and ordinary): the corner the page declares, the corner the old
box-only derivation still gives a page with no attributes, and the two ends of
the ``Title Block`` switch.
"""

from __future__ import annotations

from boardwise import cli
from boardwise.core import pageframe
from boardwise.engines import drawcompiler

from test_054_draw_cli import _stub_editor, _stub_export
from test_533_island_guard import (
    FLYBACK_CIRCUIT,
    FLYBACK_LIBRARY,
    FLYBACK_PRESENTATION,
    LIVE_PAGE_BOX,
    LIVE_SHEET,
    _PageEditor,
)

#: The rectangle `Title Block Position = 1` puts on the live sheet — read by
#: `pageframe.title_block_from_sheet_attrs`, never written as a constant in the
#: production code this test guards.
CORNER_1 = (10.0, 635.0, 710.0, 815.0)
#: The measured corner 3 the old box-only derivation assumed for every page.
MEASURED_CORNER = (460.0, 10.0, 1160.0, 190.0)


def _sheet(**overrides) -> dict:
    return {**LIVE_SHEET, **overrides}


# ------------------------------------- the page's own corner is the only block


def test_a_declared_corner_one_leaves_exactly_one_block() -> None:
    """The phantoms are gone: the declared rectangle is the whole set.

    Two spellings of the same statement, because the CLI both hands the block
    through ``keepouts`` (650) and hands the attributes (661): whichever union
    the engine builds, the page gets its own block once and no other.
    """
    budget = drawcompiler.CompileBudget(
        page_box=LIVE_PAGE_BOX,
        keepouts=(CORNER_1,),
        sheet_attrs=_sheet(**{"Title Block Position": "1"}),
    )
    assert drawcompiler._island_keepouts(budget) == (CORNER_1,), (
        drawcompiler._island_keepouts(budget)
    )
    assert drawcompiler._page_keepouts(budget) == (CORNER_1,), (
        drawcompiler._page_keepouts(budget)
    )

    # The attributes alone state the block: a caller that states no keep-out of
    # its own still gets exactly the declared corner, not the measured one.
    bare = drawcompiler.CompileBudget(
        page_box=LIVE_PAGE_BOX,
        sheet_attrs=_sheet(**{"Title Block Position": "1"}),
    )
    assert drawcompiler._island_keepouts(bare) == (CORNER_1,), (
        drawcompiler._island_keepouts(bare)
    )
    assert MEASURED_CORNER not in drawcompiler._island_keepouts(budget)


def test_a_page_box_alone_keeps_the_measured_corner_verbatim() -> None:
    """No attributes anywhere: the derivation is unchanged, value for value.

    This is the control for "did not break the offline path": the tuple is the
    one ``pageframe.title_block_keepouts`` gives for the box, and the assertion
    names it rather than counting entries.
    """
    budget = drawcompiler.CompileBudget(page_box=LIVE_PAGE_BOX)
    derived = pageframe.title_block_keepouts(LIVE_PAGE_BOX)
    assert derived == (MEASURED_CORNER,), derived

    assert drawcompiler._island_keepouts(budget) == (MEASURED_CORNER,), (
        drawcompiler._island_keepouts(budget)
    )
    assert drawcompiler._page_keepouts(budget) == (MEASURED_CORNER,), (
        drawcompiler._page_keepouts(budget)
    )
    # And the derived block is the one the page keep-out ledger quotes.
    assert drawcompiler._island_keepouts(budget) == derived


def test_a_declared_corner_three_is_the_same_rectangle_as_the_derivation() -> None:
    """The counter-example: the attribute path and the old assumption agree here.

    Corner 3 is the measured corner, so a page declaring it must be reserved the
    same rectangle, box for box — the reading is legal and changes nothing.
    """
    budget = drawcompiler.CompileBudget(
        page_box=LIVE_PAGE_BOX,
        sheet_attrs=_sheet(**{"Title Block Position": "3"}),
    )
    assert drawcompiler._island_keepouts(budget) == (MEASURED_CORNER,), (
        drawcompiler._island_keepouts(budget)
    )
    assert drawcompiler._island_keepouts(budget) == pageframe.title_block_keepouts(
        LIVE_PAGE_BOX
    )


# --------------------------------------------- 634A-05: a page with no block


def test_a_page_that_declares_no_block_reserves_none() -> None:
    """``Title Block = 0`` must not get the measured corner back through the engine.

    Before 661 the CLI correctly reserved nothing, and the engine put the
    default block back — the same "two readers" defect, with the opposite
    symptom.  Both paths must answer with no block at all.
    """
    budget = drawcompiler.CompileBudget(
        page_box=LIVE_PAGE_BOX,
        keepouts=(),
        sheet_attrs=_sheet(**{"Title Block": "0"}),
    )
    assert drawcompiler._island_keepouts(budget) == (), (
        drawcompiler._island_keepouts(budget)
    )
    assert drawcompiler._page_keepouts(budget) == (), (
        drawcompiler._page_keepouts(budget)
    )
    assert MEASURED_CORNER not in drawcompiler._island_keepouts(budget)


# ------------------------------------------------- the CLI hands the attributes


def test_the_cli_puts_the_page_attributes_on_the_budget(monkeypatch) -> None:
    """`draw plan --page` -> `_draw_compile` -> `CompileBudget.sheet_attrs`.

    The engine derives the block on its own path, so the record has to reach it:
    a CLI that only filled ``keepouts`` is exactly what produced the phantom
    block.  The budget is caught at the compile entrance and read the way the
    engine reads it.
    """
    attrs = _sheet(**{"Title Block Position": "1"})
    seen: dict = {}

    class _Stopped:
        ok = False

        def render_failures(self) -> str:
            return ""

    def _spy(circuit, presentation, profiles, budget, **kwargs):
        seen["sheet_attrs"] = dict(budget.sheet_attrs or {})
        seen["keepouts"] = tuple(budget.keepouts)
        seen["effective"] = drawcompiler._island_keepouts(budget)
        return _Stopped()

    monkeypatch.setattr(drawcompiler, "compile", _spy)
    editor = _PageEditor(page="page-1", attrs=attrs)
    _stub_editor(monkeypatch, editor)
    _stub_export(monkeypatch)
    cli.main([
        "draw", "plan",
        "--circuit", str(FLYBACK_CIRCUIT),
        "--presentation", str(FLYBACK_PRESENTATION),
        "--profiles", str(FLYBACK_LIBRARY),
        "--page", "page-1", "--instance", "inst-1",
        "--lcsc", "R3=C23242", "--lcsc", "R15=C23242",
    ])

    assert seen["sheet_attrs"]["Title Block Position"] == "1", seen["sheet_attrs"]
    assert seen["sheet_attrs"]["Width"] == LIVE_SHEET["Width"], seen["sheet_attrs"]
    assert seen["keepouts"] == (CORNER_1,), seen["keepouts"]
    # The one statement the engine will pack and gate against.
    assert seen["effective"] == (CORNER_1,), seen["effective"]
