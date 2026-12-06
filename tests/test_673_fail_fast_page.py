"""673: a page too small for its own title block is refused *before* the modules.

637A-01 (646's inventory, `outputs/hole646/INVENTORY.md` §2.1) read
`_compile_modules` before the sheet's own frame judgement: a 60x40 page paid the
whole module compilation (17-19 s on a real circuit, 646's own reading) and the
twelve-variant search to be told 「the smallest of them needs 780 x 329.5」 — a
number about the arrangement, never about the sheet that had no room for its own
table.  This batch moves the sheet's minimum to the entrance.

The refusal is `pageframe.title_block_fits` (656's minimum page, 710x190),
evaluated on `budget.page_box` alone, so it is known before a module is compiled.
These tests pin the **ordering** with a spy on `pagecompiler._compile_modules`,
not with a clock: elapsed time is reported in the batch's evidence, never
asserted (it moves on a loaded CI host).

The last two tests keep the *other* half honest: a page that holds the block but
not the modules still compiles them and still reports the measured arrangement
size it needed.  The early refusal must not swallow that path.

700AN re-anchor: the old fixtures used ``m056.scenes()[3]``, the chain with two
page-level ``mainPath`` marks.  That document is now refused **before any
geometry** (two named ``presentationSpec.flow[...]`` failures), so it can no
longer exercise a page-size judgement at all.  The page-size tests use scene 2 —
the same chain without the mark — and the new control below proves the 700AN
refusal is not mistaken for the title-block gate.
"""

from __future__ import annotations

import pytest

import test_056_pagecompiler as m056

from boardwise.engines import pagecompiler as pc

#: Clearly below `pageframe.MINIMUM_TITLE_BLOCK_PAGE` (710x190): the sheet cannot
#: hold the 700x180 title block plus its 10-unit inset, so nothing can be packed.
TINY = (0.0, 0.0, 60.0, 40.0)
#: The A4-ish sheet 056 runs its scenes on: holds the block, has room for the chain.
ROOMY = (0.0, 0.0, 1169.0, 826.0)


@pytest.fixture()
def module_compiles(monkeypatch):
    """Every `_compile_modules` call this compile made, in order.

    Counting the call is the proof the batch asks for: a timing assertion cannot
    tell "not compiled" from "compiled fast", and on a small scene the compile
    takes milliseconds anyway.
    """
    calls: list[object] = []
    real = pc._compile_modules

    def spy(ctx, result):
        calls.append(ctx)
        return real(ctx, result)

    monkeypatch.setattr(pc, "_compile_modules", spy)
    return calls


def _compile(scene, page_box):
    return pc.compile_page(
        scene.circuit,
        scene.presentation,
        m056.library(),
        pc.PageCompileBudget(page_box=page_box),
    )


# ------------------------------------------------ 637A-01: refuse at the entrance


def test_a_page_too_small_for_its_block_refuses_before_any_module_is_compiled(
    module_compiles,
) -> None:
    """The expensive step did not run, and the refusal says why (637A-01)."""
    result = _compile(m056.scenes()[2], TINY)
    assert module_compiles == [], (
        "the modules were compiled for a page that cannot hold its own title "
        f"block: {len(module_compiles)} call(s)"
    )
    assert not result.ok
    assert result.pages == []
    # Nothing was arranged, so there is no variant audit trail to read.
    assert result.rejected == []
    assert result.categories() == ["presentation-poor"]
    failure = result.failures[0]
    assert failure.subject == "page"
    assert "cannot hold its own title block" in failure.detail
    assert "60 x 40" in failure.detail
    assert "710 x 190" in failure.detail
    assert "before any module was compiled" in failure.detail
    assert "710 x 190" in failure.action
    # 648's derivation still explains the geometry; the early refusal does not
    # hide the measurement it refused on.
    assert any(
        "smaller than the block it has to hold" in note for note in result.notes
    ), result.notes


def test_a_page_that_holds_the_block_still_compiles_its_modules(module_compiles) -> None:
    """The normal page is untouched: one module compile and a delivered page."""
    result = _compile(m056.scenes()[2], ROOMY)
    assert result.ok, result.render_failures()
    assert len(module_compiles) == 1


def test_the_page_is_reported_first_when_a_module_is_also_invalid(
    module_compiles,
) -> None:
    """Page-too-small wins over an invalid module, and the control proves the fall.

    This is the one ordering 673 changes on purpose: the sheet is refused before
    `_compile_modules` runs, so a module error cannot have been found.  The same
    document on a page that holds the block reaches the module compile and is
    reported `circuit-invalid` — so the assertion is about *when* the page is
    judged, not about this scene being invalid for some other reason.
    """
    invalid_scene = m056.scenes()[5]

    small = _compile(invalid_scene, TINY)
    assert module_compiles == []
    assert small.categories() == ["presentation-poor"]
    assert "cannot hold its own title block" in small.failures[0].detail
    assert "circuit-invalid" not in small.categories()

    control = _compile(invalid_scene, ROOMY)
    assert module_compiles, "the control page must reach the module compile"
    assert "circuit-invalid" in control.categories(), control.render_failures()


def test_the_gate_is_the_title_block_minimum_not_an_arbitrary_small_size(
    module_compiles,
) -> None:
    """709x190 is refused; 710x190 is not, so the criterion is `title_block_fits`."""
    scene = m056.scenes()[2]

    narrow = _compile(scene, (0.0, 0.0, 709.0, 190.0))
    assert module_compiles == []
    assert "cannot hold its own title block" in narrow.failures[0].detail

    legal_frame = _compile(scene, (0.0, 0.0, 710.0, 190.0))
    assert len(module_compiles) == 1, (
        "a page that fits the title block must reach the module compile and be "
        "judged as an arrangement, not refused at the entrance"
    )
    assert not legal_frame.ok
    detail = " ".join(failure.detail for failure in legal_frame.failures)
    assert "the smallest of them needs" in detail, detail
    assert "cannot hold its own title block" not in detail


def test_a_frame_legal_page_that_cannot_hold_the_modules_still_reports_the_size(
    module_compiles,
) -> None:
    """The old 056 scene-4 reading survives for a page that holds the block.

    400x300 is now refused one stage earlier (it cannot hold the block), so this
    keeps the 「reports the measured arrangement size」 behaviour on a sheet the
    title block does fit: 800x300 holds the 710x190 minimum and is still too
    small for the chain, which must be measured after the modules are compiled.
    """
    result = _compile(m056.scenes()[2], (0.0, 0.0, 800.0, 300.0))
    assert len(module_compiles) == 1
    assert not result.ok
    assert result.categories() == ["presentation-poor"]
    detail = " ".join(failure.detail for failure in result.failures)
    assert "the smallest of them needs" in detail, detail
    assert "not squeezed" in detail, detail


def test_a_cross_island_main_path_is_not_misread_as_a_page_size_gate(
    module_compiles,
) -> None:
    """Negative control: 700AN's refusal is not the title-block gate in disguise.

    The marked document is refused on the tiny sheet and on the roomy one with
    the same two named ``mainPath`` failures and no title-block wording in either
    case.  That is the proof the refusal happened before the page-size judgement:
    if a 700AN refusal were ever counted as "page too small", the roomy half
    would differ, and the detail would mention the block.
    """
    document = m056.scenes()[3]
    for box in (TINY, ROOMY):
        result = _compile(document, box)
        assert module_compiles == []
        assert result.pages == []
        assert result.categories() == ["presentation-poor"]
        assert len(result.failures) == 2
        assert {failure.subject for failure in result.failures} == {
            "presentationSpec.flow[pwr->rc]",
            "presentationSpec.flow[rc->div]",
        }
        detail = " ".join(failure.detail for failure in result.failures)
        assert "title block" not in detail, detail
        assert "跨岛 0 导线" in detail
