"""U-05-fix: a module refusal that ends the page before assembly says so.

The input is the shipped four-island CH343 sheet
(`blocklib/specs/ch343_uart.{circuit,presentation,library}.json`) on its own
1170 x 825 sheet, with the sheet's title-block keep-out — the same three pieces,
page box and keep-out U-05-recon replayed.

On `grid=2.5` the module `usb_c` refuses on `USB1.B6` (the local-label exception
534: the short carrier run has no legal end) and the page compiler stops there:
`ok=False`, `pages=0`, `ranked=0`, `rejected=0`. The lattice is not the cause —
the recon measured every module's `_lattice_residue` at exactly `(0, 0)` on this
grid — so the page-level `rejected=0` is **not** "no candidate failed": no page
variant was ever tried, because the module step that feeds the variant search
refused first. `pagecompiler.compile_page` has to say that in `notes`; a reader
who sees `0/0/0` and no sentence reads it as "nothing was refused".

`grid=5` is the negative control: the whole document compiles, so the page path
must carry no such early-refusal note, and the eight pages it lists are pinned
by geometry hash (the U-05-recon reading, byte for byte) so a note added on the
failure branch cannot move a page.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from boardwise.core import pageframe
from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.engines import drawapply, pagecompiler

ROOT = Path(__file__).resolve().parents[1]
SPECS = ROOT / "blocklib" / "specs"

#: The sheet the U-05 recon and the shipped CH343 page both use, and the one
#: keep-out the sheet's own title block derives (`pageframe.title_block_keepouts`).
SHEET = (0.0, 0.0, 1170.0, 825.0)

#: The three notes every compile of this document leaves before a page exists —
#: the budget line is per grid and is asserted with the grid it was built with.
SIDE_PREFERENCE_NOTES = [
    "boardwise-pagecompiler/1: sidePreferences names 'load', 'source' and no "
    "net in this circuit has that class — placement reads the map by net class, "
    "so that preference is stored and never asked for",
    "boardwise-pagecompiler/1: sidePreferences.input='left' states the side "
    "DEFAULT_SIDE_PREFERENCES already lays that role out on, so nothing adopts "
    "it and the drawing does not change — state a different side for that role, "
    "or a key naming a net class this circuit carries, to turn it",
    "boardwise-pagecompiler/1: sidePreferences.output='right' states the side "
    "DEFAULT_SIDE_PREFERENCES already lays that role out on, so nothing adopts "
    "it and the drawing does not change — state a different side for that role, "
    "or a key naming a net class this circuit carries, to turn it",
]

#: The eight page geometries `grid=5` produced in U-05-recon
#: (`.tmp_u05_recon/reading.json`, `runs[label=grid_5.0].page_hashes`), in the
#: order `compile_page` lists them. A page that moves is a geometry change.
GRID_5_PAGE_HASHES = [
    "9585b1f97769d051d21aa1111a26a259769740581e0fb058f3fc2de15a79b9af",
    "03813ffeeadf81f8331838e1067049c11cf91dbb85e86be4093b7644473e2818",
    "bb64f379d3759f4667956161a2b4e7148c9bcf98fff0530ac740ff9a947b506e",
    "ffa81b03025a889fdb683ac3c78245f2887ecd9244f4336ee4ecee8fa2ddf12b",
    "7fabd72456040fcad6d9d0be36f3372dc781b0779af63c90136280d7cff43e45",
    "46ba33978263ee565928dbfc239254818987784d0acb6f67569bf97b137c258e",
    "e324187f9868e1abc8c91c59317495668da927b8cd2de56b77247382a8499e77",
    "8cfacef78aa0ee40112e1a0678c593b614d083c13f647e99702251056b03d0f3",
]

#: How the disclosure names itself. It is asserted as a substring, never as the
#: whole sentence: the wording may be improved, the three facts may not vanish.
_UNSAID = "no page variant was tried"


def _budget(grid: float) -> pagecompiler.PageCompileBudget:
    return pagecompiler.PageCompileBudget(
        page_box=SHEET,
        keepouts=tuple(pageframe.title_block_keepouts(SHEET)),
        grid=grid,
    )


@pytest.fixture(scope="module")
def ch343():
    """The original three pieces, compiled once per grid the recon pinned."""
    circuit = CircuitSpec.load(SPECS / "ch343_uart.circuit.json")
    presentation = PresentationSpec.load(SPECS / "ch343_uart.presentation.json")
    book = drawapply.load_library(SPECS / "ch343_uart.library.json")
    return {
        "circuit": circuit,
        "presentation": presentation,
        "book": book,
        "grid_2_5": pagecompiler.compile_page(
            circuit, presentation, book, _budget(2.5)
        ),
        "grid_5": pagecompiler.compile_page(
            circuit, presentation, book, _budget(5.0)
        ),
    }


def test_module_refusal_before_assembly_is_disclosed(ch343):
    """`rejected=0` on a page that never entered the variant search is untried.

    The module refusal is real (USB1.B6, the 534 local-label carrier) and the
    page counters stay exactly the recon's; what was missing is the sentence
    that says the variant search never ran.
    """
    result = ch343["grid_2_5"]

    # The page really stopped with no page and no rejected variant, and the
    # lattice is not claimed to be the reason.
    assert result.ok is False
    assert len(result.pages) == 0
    assert len(result.ranked) == 0
    assert len(result.rejected) == 0

    # The module refusal that ended it is unchanged — its subject, its category
    # and the pin the run actually named.
    assert len(result.failures) == 1
    failure = result.failures[0]
    assert failure.category == "layout-unsat"
    assert failure.subject == "modules[usb_c]"
    assert "USB1.B6 is named by the local-label exception (534)" in failure.detail

    # Every note the budget and the document already produced is still there,
    # in order, before the new one.
    assert result.notes[:4] == [
        "boardwise-pagecompiler/1: lattice 2.5 units, module gap 40 "
        "(ladder 1x, 1.6x), frame padding 20",
        *SIDE_PREFERENCE_NOTES,
    ]

    # The disclosure: exactly one note says the page was never assembled, and
    # it is the last one — an appendix to the refusals, not a replacement.
    assert len(result.notes) == 5
    disclosure = result.notes[-1]
    assert disclosure.startswith("boardwise-pagecompiler/1:")
    assert _UNSAID in disclosure
    assert "rejected=0" in disclosure
    assert "untried" in disclosure
    # The count is the result's own: one module refused, said as one.
    assert f"{len(result.failures)} module compilation refusal(s)" in disclosure
    assert sum(_UNSAID in note for note in result.notes) == 1


def test_successful_page_carries_no_early_refusal_note(ch343):
    """The negative control: eight pages, no disclosure, the same geometry."""
    result = ch343["grid_5"]

    # The page path reached the end, so the early-refusal sentence is a lie here
    # and must not be printed.
    assert result.ok is True
    assert not [note for note in result.notes if _UNSAID in note]
    # Nothing else about the notes moved: the four document notes plus the
    # assembled-page summary, and no fifth disclosure.
    assert len(result.notes) == 5
    assert result.notes[0] == (
        "boardwise-pagecompiler/1: lattice 5 units, module gap 40 "
        "(ladder 1x, 1.6x), frame padding 20"
    )
    assert result.notes[1:4] == SIDE_PREFERENCE_NOTES
    assert result.notes[4] == (
        "8 legal page(s) from 20 variant(s) built; the gate was the independent "
        "readability checker (the nine on the merged drawing, the page domain "
        "on the frames), and the ranking compares its layers without summing them"
    )

    # The readings the recon pinned, unchanged.
    assert len(result.pages) == 8
    assert len(result.ranked) == 12
    assert len(result.rejected) == 12
    assert [page.page_geometry_sha256() for page in result.pages] == (
        GRID_5_PAGE_HASHES
    )
