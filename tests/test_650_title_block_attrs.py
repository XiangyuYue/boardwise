"""650 / 634A-01, 633A-04, 634A-05, 634A-07: the title block is read, not assumed.

`draw plan` bound to a live page already read the page's sheet attributes
(`_draw_live_page_box`), but handed only the **box** on to `_draw_compile`, which
derived the block for the measured corner 3 whatever the page declared.  These
tests pin the branch identity, not the exit code: the rectangle the compile
reserves, and the exact note that says where it came from.

634A-01/633A-04: a declared corner reaches the compile, through
`pageframe.title_block_from_sheet_attrs` — the reader the landing compares
against (635A-01).  634A-05: `Title Block = 0` gives the same "no block" answer
`title_block_keepouts(has_title_block=False)` gives, in that reader's own words.
634A-07: a page that states no `Title Block Position` says so instead of falling
back to 3 in silence; the offline `--page-box` path keeps its own assumed note.

The fakes are 533's (a live document source) and 054's (the editor), imported.
"""

from __future__ import annotations

from boardwise import cli
from boardwise.core import pageframe
from boardwise.core.changeplan import ChangePlan
from boardwise.engines import drawcompiler

from test_054_draw_cli import _stub_editor, _stub_export
from test_533_island_guard import (
    FLYBACK_CIRCUIT,
    FLYBACK_LIBRARY,
    FLYBACK_PRESENTATION,
    LIVE_PAGE_BOX,
    LIVE_SHEET,
    LIVE_TITLE_BLOCK,
    _PageEditor,
    _flyback_plan,
)

#: The rectangle `Title Block Position = 1` puts on the live sheet (left/top:
#: x0 = 0 + Blade Width 10, y0 = 825 - 10 - 180).  Measured by
#: `pageframe.title_block_from_sheet_attrs`, never written as a constant here.
CORNER_1 = (10.0, 635.0, 710.0, 815.0)
#: The same block one declared corner down (left/bottom) — the corner an island
#: page can actually be packed above, so this one reaches a plan file.
CORNER_2 = (10.0, 10.0, 710.0, 190.0)
ASSUMED_CORNER = (
    "title block: this call was handed a page box and no sheet attributes, so the "
    "corner is assumed to be '3' and the inset is the measured default 10"
)
UNSTATED_POSITION = (
    "title block: the page states no `Title Block Position`, so the measured "
    "corner '3' was assumed"
)
NO_BLOCK = (
    "title block: the page declares `Title Block = 0`, so no title-block keep-out "
    "was reserved"
)


def _live_plan(tmp_path, monkeypatch, attrs, *, name="plan.json"):
    """`draw plan --page page-1` (no `--page-box`) against a page stating ``attrs``."""
    import json

    editor = _PageEditor(page="page-1", attrs=attrs)
    _stub_editor(monkeypatch, editor)
    _stub_export(monkeypatch)
    out = tmp_path / name
    report = out.with_suffix(".report.json")
    code = cli.main([
        "draw", "plan",
        "--circuit", str(FLYBACK_CIRCUIT),
        "--presentation", str(FLYBACK_PRESENTATION),
        "--profiles", str(FLYBACK_LIBRARY),
        "--page", "page-1", "--instance", "inst-1",
        "--lcsc", "R3=C23242", "--lcsc", "R15=C23242",
        "--out", str(out), "--json", str(report),
    ])
    return code, out, json.loads(report.read_text(encoding="utf-8"))


# ------------------------------------------- 634A-01 / 633A-04: the declared corner


def test_a_declared_corner_one_is_the_block_the_compile_reserves(monkeypatch):
    """The compile is handed the page's own block, not the measured default.

    Before 650 the budget carried `(460, 10, 1160, 190)` for this page — the
    corner-3 rectangle — because `_draw_compile` derived it from the box alone.
    """
    attrs = {**LIVE_SHEET, "Title Block Position": "1"}
    assert pageframe.title_block_from_sheet_attrs(attrs) == CORNER_1

    notes: list[str] = []
    reserved = cli._draw_title_block_keepout(LIVE_PAGE_BOX, attrs, notes)
    assert reserved == (CORNER_1,), reserved
    # A declared corner is a reading: nothing may call it an assumption.
    assert notes == [], notes

    seen: dict = {}

    class _Stopped:
        ok = False

        def render_failures(self) -> str:
            return ""

    def _spy(circuit, presentation, profiles, budget, **kwargs):
        seen["keepouts"] = tuple(budget.keepouts)
        return _Stopped()

    monkeypatch.setattr(drawcompiler, "compile", _spy)
    editor = _PageEditor(page="page-1", attrs=attrs)
    _stub_editor(monkeypatch, editor)
    _stub_export(monkeypatch)
    code = cli.main([
        "draw", "plan",
        "--circuit", str(FLYBACK_CIRCUIT),
        "--presentation", str(FLYBACK_PRESENTATION),
        "--profiles", str(FLYBACK_LIBRARY),
        "--page", "page-1", "--instance", "inst-1",
        "--lcsc", "R3=C23242", "--lcsc", "R15=C23242",
    ])
    del code
    assert seen["keepouts"] == (CORNER_1,), seen


def test_the_plan_records_the_declared_corner_and_packs_clear_of_it(
    tmp_path, monkeypatch
):
    """End to end: the reservation note carries corner 2, and the packing clears it."""
    code, out, report = _live_plan(
        tmp_path, monkeypatch, {**LIVE_SHEET, "Title Block Position": "2"}
    )
    assert code == 0, out
    plan = ChangePlan.load(out)
    assert pageframe.page_keep_out_from_notes(plan.change.draw_notes) == (
        LIVE_PAGE_BOX, CORNER_2,
    ), plan.change.draw_notes
    assert any(
        "read off the page's own sheet attributes" in note
        for note in report["notes"]
    ), report["notes"]
    assert not any("assumed" in note for note in plan.change.draw_notes)
    lowest = min(
        [point[1] for wire in plan.change.draw_wires for point in wire.points]
        + [part.y for part in plan.change.draw_parts]
        + [flag.y for flag in plan.change.draw_flags]
    )
    assert lowest >= CORNER_2[3], lowest


# ------------------------------------------------------- 634A-05: Title Block = 0


def test_a_page_that_declares_no_block_reserves_none_and_says_so(
    tmp_path, monkeypatch
):
    """The attribute path and the box-only reader must give one answer, one way."""
    code, out, report = _live_plan(
        tmp_path, monkeypatch, {**LIVE_SHEET, "Title Block": "0"}
    )
    assert code == 0, out
    plan = ChangePlan.load(out)
    assert pageframe.page_keep_out_from_notes(plan.change.draw_notes) is None
    assert NO_BLOCK in report["notes"], report["notes"]
    # The same sentence `title_block_keepouts(has_title_block=False)` states —
    # not a second wording of the same fact.
    box_only: list[str] = []
    assert pageframe.title_block_keepouts(
        LIVE_PAGE_BOX, has_title_block=False, notes=box_only
    ) == ()
    assert box_only == [NO_BLOCK], box_only
    assert not any("S-01 plan keep-out:" in note for note in plan.change.draw_notes)


# ------------------------------------------- 634A-07: an unstated corner is said


def test_a_page_that_states_no_position_falls_back_and_says_so(
    tmp_path, monkeypatch
):
    """Absent selector -> measured 3 (the rectangle), and the assumption is stated."""
    attrs = {key: value for key, value in LIVE_SHEET.items()
             if key != "Title Block Position"}
    code, out, report = _live_plan(tmp_path, monkeypatch, attrs)
    assert code == 0, out
    plan = ChangePlan.load(out)
    assert pageframe.page_keep_out_from_notes(plan.change.draw_notes) == (
        LIVE_PAGE_BOX, LIVE_TITLE_BLOCK,
    ), plan.change.draw_notes
    assert UNSTATED_POSITION in report["notes"], report["notes"]


def test_an_offline_page_box_keeps_the_box_only_note(tmp_path, capsys):
    """No attributes anywhere: the measured corner, and `title_block_keepouts`' note."""
    _path, plan = _flyback_plan(tmp_path, page_box="0,0,1170,825")
    printed = capsys.readouterr().out
    assert pageframe.page_keep_out_from_notes(plan.change.draw_notes) == (
        LIVE_PAGE_BOX, LIVE_TITLE_BLOCK,
    ), plan.change.draw_notes
    assert ASSUMED_CORNER in printed, printed
    assert "read off the page's own sheet attributes" not in printed, printed


def test_a_declared_corner_three_is_still_the_measured_rectangle(
    tmp_path, monkeypatch
):
    """The counter-example: the value that was always assumed is now a reading, and
    the rectangle is unchanged to the unit."""
    code, out, report = _live_plan(tmp_path, monkeypatch, LIVE_SHEET)
    assert code == 0, out
    plan = ChangePlan.load(out)
    assert pageframe.page_keep_out_from_notes(plan.change.draw_notes) == (
        LIVE_PAGE_BOX, LIVE_TITLE_BLOCK,
    ), plan.change.draw_notes
    assert not any("assumed" in note for note in report["notes"]), report["notes"]
    assert not any("states no `Title Block Position`" in note
                   for note in report["notes"])
