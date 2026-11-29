"""648: the page and island compilers derive S-01's title block from their sheet.

646's inventory (`outputs/hole646/INVENTORY.md`) named this the cheapest drawing
gap with the highest payoff: `core.pageframe.title_block_from_sheet_attrs` was
called nowhere in production, and the compilers disclosed a protection they never
made.  Three measured holes are pinned here, each against the branch that has to
exist for the hole to stay shut:

* **633A-01 / 632A-01** — a page compile handed a sheet and no keep-outs returned
  ``ok=True pages=8`` while objects sat inside the block `(460, 10, 1160, 190)`.
  The test does not stop at the note: it captures what the packer was *handed*
  (`pagepacking.pack_frames`, the production seam at `pagecompiler._pack_modules`)
  and walks the delivered page for anything inside the block.
* **633A-02 / 632A-03** — `islandlayout.island_page` with a page box and no
  keep-outs packed at floor 90/123.75 with two part bodies inside the table.
  The test pins the derived keep-out on the `PackedPage` and the lifted floor.
* **645-B-03** — the disclosure used to be keyed on ``not budget.keepouts``, so any
  unrelated region silenced it while the block stayed unprotected.  The test pins
  the branch: with no block in the final set the sentence is written, whatever
  else the caller stated.

The module path is the control: `_module_budget_for` drops the page on purpose (a
module compiles without a sheet, its own frame is what the page places), so no
keep-out may appear there.
"""

from __future__ import annotations

import pytest

import test_056_pagecompiler as m056
import test_530g_title_block_keepout as g530

from boardwise.core import pageframe
from boardwise.engines import drawcompiler as dc
from boardwise.engines import islandlayout as il
from boardwise.engines import pagecompiler as pc

#: The sheet 岳's flyback page declares, and the block that sheet reserves.
SHEET = (0.0, 0.0, 1170.0, 825.0)
BLOCK = (460.0, 10.0, 1160.0, 190.0)


def _overlaps(first, second) -> bool:
    return (
        first[0] < second[2] and second[0] < first[2]
        and first[1] < second[3] and second[1] < first[3]
    )


@pytest.fixture()
def gate_keepouts(monkeypatch):
    """Every keep-out tuple the page gate is handed, in call order.

    Two production seams, both of them the *gate* and not the packer: this scene's
    arrangement is placed by `_place_module_frames`, which never calls
    `pagepacking.pack_frames`, so the one consumer every page candidate must pass
    is `readability.check_page` (the frame/page half) and `readability.check`
    (the drawing half).  The hole's own wording was 「页闸只判帧，不判元素」 —
    so this fixture reads what that gate was told.
    """
    seen: list[tuple] = []
    for name in ("check_page", "check"):
        real = getattr(pc.readability, name)

        def spy(*args, _real=real, **kwargs):
            seen.append(tuple(kwargs.get("keepouts") or ()))
            return _real(*args, **kwargs)

        monkeypatch.setattr(pc.readability, name, spy)
    return seen


def _page_budget(**overrides) -> pc.PageCompileBudget:
    fields = {
        "page_box": SHEET,
        "grid": m056.PAGE.grid,
    }
    fields.update(overrides)
    return pc.PageCompileBudget(**fields)


def _compile(**overrides) -> pc.PageCompileResult:
    scene = m056.scenes()[2]
    return pc.compile_page(
        scene.circuit, scene.presentation, m056.library(),
        _page_budget(**overrides),
    )


# ------------------------------------------- 633A-01: the block is geometry


def test_a_stated_sheet_hands_the_title_block_to_the_gate(gate_keepouts) -> None:
    """The derived rectangle is in the keep-outs the page gate is *handed* (633A-01).

    A note is not a protection: this asserts the exact box travels into
    `readability.check_page` / `readability.check`, the two gates every page
    candidate must pass, and that the delivered candidates have nothing inside it.
    Both halves matter — the hole's first reading was `ok=True pages=8` with four
    objects in the block, and its diagnosis was that the page gate judged frames
    while being told nothing to judge them against.
    """
    result = _compile()  # keepouts=() is the default: the sheet is the only input
    assert result.ok, result.render_failures()
    assert result.pages, "the page has to be delivered for the walk below"

    handed = [keep for call in gate_keepouts for keep in call]
    assert BLOCK in handed, (
        "the page gate was never handed the sheet's title block; calls were "
        f"{gate_keepouts}"
    )

    book = m056.library()
    for page in result.pages:
        inside = g530._objects_inside(page.plan, book, BLOCK)
        assert inside == [], inside


def test_the_derivation_is_not_announced_as_an_absence() -> None:
    """The old sentence ("this path does not derive") must be gone (633A-01)."""
    result = _compile()
    notes = " ".join(result.notes)
    assert "does not derive the sheet's own title block" not in notes, result.notes
    assert "NOT protected" not in notes, result.notes
    # ... and the derivation's own account is what a reader gets instead.
    assert any("title block:" in note for note in result.notes), result.notes


def test_a_sheet_too_small_for_its_block_still_says_so() -> None:
    """`title_block_fits`' note survives the derivation (634A-02, requirement 3)."""
    result = _compile(page_box=(0.0, 0.0, 600.0, 500.0))
    notes = " ".join(result.notes)
    assert "smaller than the block it has to hold" in notes, result.notes
    assert "the smallest page is" in notes, result.notes


# ------------------------------------------------ the module path is the control


def test_a_module_budget_has_no_page_and_no_keepouts() -> None:
    """`_module_budget_for` drops the sheet on purpose — nothing may leak in.

    The module's frame is what the page places; compiled against the sheet every
    module would anchor to the sheet's corner and land on top of every other one
    (the docstring's own reason).  So the page's derived block must not appear in
    the module budget, and the ordinary path's derivation must answer `()` for it.
    """
    budget = _page_budget()
    derived = pc._page_keepouts(budget, [])
    assert BLOCK in derived  # the page itself does reserve it

    module = pc._module_budget_for(budget.module_budget, budget)
    assert module.page_box is None
    assert module.keepouts == ()
    assert dc._page_keepouts(module) == ()


def test_a_page_with_no_box_cannot_derive_one() -> None:
    """The page compiler refuses a compile with no sheet, so no silent empty set."""
    with pytest.raises(pc.PageCompileError):
        _compile(page_box=None)


# ---------------------------------------------------------- 645-B-03: disclosure


def test_the_disclosure_is_keyed_on_the_block_not_on_other_keepouts(
    gate_keepouts,
) -> None:
    """An unrelated region must not silence the sentence (645-B-03).

    The failing shape measured in the hole: one keep-out the drawing never
    touches, and the S-01 disclosure disappeared while the block stayed
    unprotected.  The branch now asks whether the final set holds the sheet's own
    block; a caller's own regions are kept exactly as stated (the derivation is
    the page-stated-nothing case), and the page that ends up without the block is
    told so.
    """
    unrelated = (1150.0, 800.0, 1165.0, 820.0)
    result = _compile(keepouts=(unrelated,))
    notes = " ".join(result.notes)
    assert "holds no title-block keep-out" in notes, result.notes
    assert "S-01's block is NOT protected" in notes, result.notes

    handed = [keep for call in gate_keepouts for keep in call]
    assert unrelated in handed, handed
    assert BLOCK not in handed, (
        "the caller stated its own regions; the derivation must not add one "
        f"behind its back, gate was handed {gate_keepouts}"
    )


def test_a_page_with_no_sheet_also_gets_the_disclosure() -> None:
    """No sheet at all is the same branch: no block, so the sentence is written."""
    unrelated = (0.0, 0.0, 40.0, 40.0)
    notes: list[str] = []
    keepouts = pc._page_keepouts(
        pc.PageCompileBudget(page_box=None, keepouts=(unrelated,)), notes
    )
    assert keepouts == (unrelated,), keepouts
    assert any("holds no title-block keep-out" in note for note in notes), notes
    assert any("S-01's block is NOT protected" in note for note in notes), notes


# ------------------------------------------------- 633A-02: the island library entry


def test_the_island_entry_derives_the_block_from_its_own_page_box() -> None:
    """`island_page(page_budget=PageBudget(page_box=sheet))` packs clear of S-01.

    The measured hole: two part bodies inside `(460, 10, 1160, 190)`,
    `conflicts=[]` because `budget.keepouts` was empty, and a floor of 90/123.75
    where the derived block lifts the page to 190.  The block has to reach the
    packer's own audit — an echoed note would leave the floor where the hole put
    it.
    """
    block = pageframe.title_block_keepouts(g530.FLYBACK_SHEET)[0]
    page = g530._packed(g530.FLYBACK_SHEET)  # no keep-outs stated by the caller
    assert page.keepouts == (block,), page.keepouts
    assert page.floor == block[3], (page.floor, block)
    assert page.keepout_conflicts == [], page.keepout_conflicts
    assert any("S-01 keep-out" in note for note in page.notes), page.notes

    circuit, presentation, book = g530._flyback()
    inside = g530._objects_inside(page.plan(), book, block)
    assert inside == [], inside


def test_the_island_entry_without_a_page_stays_empty_and_says_so() -> None:
    """No sheet is no title block — the empty tuple is right, the silence is not."""
    circuit, presentation, book = g530._flyback()
    page = il.island_page(
        circuit, presentation, book,
        page_budget=il.PageBudget(keepouts=()),
    )
    assert page.keepouts == (), page.keepouts
    assert page.floor < 190.0, page.floor
    assert any(
        "no sheet's title block was reserved" in note for note in page.notes
    ), page.notes
