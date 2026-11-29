"""662: the S-01 note says what the compile read, and a no-block page can land.

Two gaps of one source, left open by 650 (`evidence/650/ACCEPTANCE.md` §6):

1. **The note told the old story.** 650 taught the compile to *read*
   `Title Block Position` (a `Position=1` page reserves `(10, 635, 710, 815)`),
   but `keep_out_note` still wrote `corner 3 (position not read at compile
   time)` over that rectangle — a disclosure that was made and said the opposite
   of what was done (645's defect class).
2. **A page with no title block could never land.**  `Title Block = 0` compiles
   correctly to no reservation, which left the plan with **no** record at all;
   `draw apply`'s S-01 leg can only read 「no record」 as 「reserved nothing」 and
   refused a legal drawing with `island_page_title_block_not_reserved`.

The assertions pin the branch identity — the note's own words, the refusal's
own name, the `titleBlock` fields — not an exit code: an exit code cannot tell
「allowed because there is no table」 from 「allowed because nobody looked」.

The contract `test_650`/`test_569` pin is **not** loosened: the no-block record
has its own prefix, `page_keep_out_from_notes` keeps answering `None` for it
(that is also the 530F/532 shape the landing must refuse), and
`page_no_block_from_notes` is what tells the two apart.
"""

from __future__ import annotations

import json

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

#: The corner-1 rectangle for corner 1 on this 1170x825 sheet, as the page's own
#: reader gives it (`Title Block Position = 1`: left/top, inset by Blade Width).
CORNER_1 = pageframe.title_block_from_sheet_attrs(
    {**LIVE_SHEET, "Title Block Position": "1"}
)
#: `Position = 2` (left/bottom) — the declared corner an island page can actually
#: be packed above, so it is the one that reaches a plan **file**.
CORNER_2 = pageframe.title_block_from_sheet_attrs(
    {**LIVE_SHEET, "Title Block Position": "2"}
)
DECLARED = "(declared)"
OLD_STORY = "position not read at compile time"


def _s01_lines(plan) -> list[str]:
    return [str(note) for note in plan.change.draw_notes
            if str(note).startswith(pageframe.KEEP_OUT_NOTE_PREFIX)]


def _no_block_lines(plan) -> list[str]:
    return [str(note) for note in plan.change.draw_notes
            if str(note).startswith(pageframe.NO_BLOCK_NOTE_PREFIX)]


def _live_plan(tmp_path, monkeypatch, attrs, *, name="plan.json"):
    """`draw plan --page page-1` (no `--page-box`) against a page stating ``attrs``."""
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
    written = json.loads(report.read_text(encoding="utf-8")) if report.exists() else {}
    return code, out, written


def _apply(tmp_path, plan_path, *, page="page-1", attrs=None, monkeypatch=None):
    editor = _PageEditor(page=page, attrs=attrs)
    _stub_editor(monkeypatch, editor)
    _stub_export(monkeypatch)
    code = cli.main([
        "draw", "apply", str(plan_path), "--page", page, "--instance", "inst-1",
        "--json", str(tmp_path / "apply.json"),
    ])
    payload = json.loads(
        (tmp_path / "apply.json").read_text(encoding="utf-8")
    )
    return code, payload, editor


# ------------------------------------- 1. a declared corner reaches the note


def test_a_declared_corner_one_is_written_as_declared(tmp_path, monkeypatch):
    """`Position = 1`: the note says corner 1 (declared), never 「not read」.

    Corner 1 cuts the top band, so the five islands cannot pack under it on any
    sheet height (650 hit the same wall and used corner 2 end to end).  The note
    is written **before** the compile is called, so the wording is captured on
    the real `draw plan` path with the compiler spied — before 662 this line said
    ``corner 3 (position not read at compile time)`` over a corner-1 rectangle.
    """
    written: list[str] = []
    real_note = pageframe.keep_out_note
    seen_keepouts: list = []

    class _Stopped:
        ok = False

        def render_failures(self) -> str:
            return ""

    def _spy(circuit, presentation, profiles, budget, **kwargs):
        seen_keepouts.append(tuple(budget.keepouts))
        return _Stopped()

    def _note(*args, **kwargs):
        text = real_note(*args, **kwargs)
        written.append(text)
        return text

    monkeypatch.setattr(drawcompiler, "compile", _spy)
    monkeypatch.setattr(pageframe, "keep_out_note", _note)
    _live_plan(tmp_path, monkeypatch, {**LIVE_SHEET, "Title Block Position": "1"})

    assert seen_keepouts == [(CORNER_1,)], seen_keepouts
    assert len(written) == 1, written
    note = written[0]
    assert f"corner 1 {DECLARED}" in note, note
    assert OLD_STORY not in note, note
    # The rectangle and the named corner are the same reading.
    assert pageframe.page_keep_out_from_notes([note]) == (LIVE_PAGE_BOX, CORNER_1)


def test_a_declared_corner_in_the_plan_file_says_declared(tmp_path, monkeypatch):
    """`Position = 2`: the plan file's own note names corner 2 as a reading."""
    code, out, _report = _live_plan(
        tmp_path, monkeypatch, {**LIVE_SHEET, "Title Block Position": "2"}
    )
    assert code == 0, out
    plan = ChangePlan.load(out)
    lines = _s01_lines(plan)
    assert len(lines) == 1, lines
    assert f"corner 2 {DECLARED}" in lines[0], lines[0]
    assert OLD_STORY not in lines[0], lines[0]
    # The machine-readable part still parses value by value.
    assert pageframe.page_keep_out_from_notes(plan.change.draw_notes) == (
        LIVE_PAGE_BOX, CORNER_2,
    ), plan.change.draw_notes


# ----------------------------------- 2. the control: no attributes, no reading


def test_the_box_only_note_still_says_the_position_was_not_read(tmp_path, capsys):
    """The offline path has no page attributes, so it keeps saying so.

    This is the branch that must **not** be "fixed": without a reading there is
    nothing to declare, and a note that claimed one would be the 645 defect
    again in the other direction.
    """
    _path, plan = _flyback_plan(tmp_path, page_box="0,0,1170,825")
    lines = _s01_lines(plan)
    assert len(lines) == 1, lines
    assert f"corner {pageframe.DEFAULT_TITLE_BLOCK_POSITION}" in lines[0], lines[0]
    assert OLD_STORY in lines[0], lines[0]
    assert DECLARED not in lines[0], lines[0]
    assert f"corner {pageframe.DEFAULT_TITLE_BLOCK_POSITION} (assumed / " in lines[0]
    # Two-argument `keep_out_note` is the same wording, and prints the same note.
    direct = pageframe.keep_out_note(
        LIVE_PAGE_BOX, pageframe.title_block_keepouts(LIVE_PAGE_BOX)
    )
    assert direct == lines[0], (direct, lines[0])
    assert OLD_STORY in capsys.readouterr().out


# ------------------------------------------------- 3. the note's parse contract


def test_the_note_round_trips_every_declared_corner_value_by_value():
    """`%.17g` both ways, for all four corners — the landing compares at 1e-6."""
    for position in ("1", "2", "3", "4"):
        attrs = {**LIVE_SHEET, "Title Block Position": position}
        corner, assumed = pageframe.corner_from_sheet_attrs(attrs)
        assert (corner, assumed) == (position, False), (position, corner, assumed)
        rect = pageframe.title_block_from_sheet_attrs(attrs)
        note = pageframe.keep_out_note(
            LIVE_PAGE_BOX, (rect,), position=corner, assumed=assumed,
        )
        assert f"corner {position} {DECLARED}" in note, note
        assert pageframe.page_keep_out_from_notes([note]) == (LIVE_PAGE_BOX, rect)
        assert cli._draw_same_box(
            pageframe.page_keep_out_from_notes([note])[1], rect
        )
        # A reservation note is not a no-block record, and vice versa.
        assert pageframe.page_no_block_from_notes([note]) is None


def test_an_unreadable_position_is_assumed_and_says_assumed():
    """`Title Block Position = 9` is not a reading: the note says 「assumed」."""
    attrs = {**LIVE_SHEET, "Title Block Position": "9"}
    corner, assumed = pageframe.corner_from_sheet_attrs(attrs)
    assert (corner, assumed) == (pageframe.DEFAULT_TITLE_BLOCK_POSITION, True)
    rect = pageframe.title_block_from_sheet_attrs(attrs)
    note = pageframe.keep_out_note(
        LIVE_PAGE_BOX, (rect,), position=corner, assumed=assumed,
    )
    assert f"corner {pageframe.DEFAULT_TITLE_BLOCK_POSITION} (assumed)" in note, note
    assert DECLARED not in note, note
    # An absent selector is the same answer.
    absent = {key: value for key, value in LIVE_SHEET.items()
              if key != "Title Block Position"}
    assert pageframe.corner_from_sheet_attrs(absent)[1] is True


# -------------------------------------- 4. a no-block page can actually land


def test_a_no_block_plan_records_it_and_gets_past_the_s01_leg(tmp_path, monkeypatch):
    """`Title Block = 0` on both sides: a legal packing that must land.

    Before 662 the plan carried nothing, so the S-01 leg answered
    `island_page_title_block_not_reserved` and wrote nothing — forever, for a
    page that has no table to land inside.
    """
    no_block = {**LIVE_SHEET, "Title Block": "0"}
    code, out, _report = _live_plan(tmp_path, monkeypatch, no_block, name="plan.json")
    assert code == 0, out
    plan = ChangePlan.load(out)

    lines = _no_block_lines(plan)
    assert len(lines) == 1, plan.change.draw_notes
    assert "no title block" in lines[0], lines[0]
    assert "`Title Block = 0`" in lines[0], lines[0]
    # The reservation reader keeps its own answer (650/569 unchanged)...
    assert pageframe.page_keep_out_from_notes(plan.change.draw_notes) is None
    assert _s01_lines(plan) == [], plan.change.draw_notes
    # ...and the no-block reader is what distinguishes it.
    assert pageframe.page_no_block_from_notes(plan.change.draw_notes) == LIVE_PAGE_BOX
    # A real 「reserved nothing」 plan is still `None` to both readers.
    assert pageframe.page_no_block_from_notes(
        [f"{pageframe.KEEP_OUT_NOTE_PREFIX} nothing was reserved"]
    ) is None

    code, payload, editor = _apply(
        tmp_path, out, attrs=no_block, monkeypatch=monkeypatch
    )
    assert payload["reason"] != "island_page_title_block_not_reserved", payload["reason"]
    assert payload["titleBlock"]["planRecordedNoTitleBlock"] is True, payload["titleBlock"]
    assert payload["titleBlock"]["planRecordedTitleBlock"] is None, payload["titleBlock"]
    assert payload["titleBlock"]["livePageBox"] == list(LIVE_PAGE_BOX)
    joined = "\n".join(payload["notes"])
    assert "nothing was reserved to compare" in joined, joined
    # The guard let it through and the writes began (the fake editor's own limit
    # is where this run stops, exactly as `test_533`'s protected landing does).
    assert payload["write"]["calls"] > 0, payload["write"]
    assert editor.writes, "the S-01 leg passed and the writes reached the editor"


def test_a_no_block_plan_landing_on_a_page_with_a_block_is_refused(tmp_path, monkeypatch):
    """The counter-example: the page draws a table the packing never cleared."""
    no_block = {**LIVE_SHEET, "Title Block": "0"}
    code, out, _report = _live_plan(tmp_path, monkeypatch, no_block, name="plan.json")
    assert code == 0, out
    plan = ChangePlan.load(out)
    assert pageframe.page_no_block_from_notes(plan.change.draw_notes) == LIVE_PAGE_BOX

    # The plan's page had no table; this page has one at corner 3.
    code, payload, editor = _apply(
        tmp_path, out, attrs=LIVE_SHEET, monkeypatch=monkeypatch
    )
    assert code == 5, payload
    assert payload["reason"] == "landing_title_block_unexpected", payload["reason"]
    assert payload["write"]["calls"] == 0, payload["write"]
    assert editor.writes == [], "the refusal happens before the first write"
    assert payload["titleBlock"]["planRecordedNoTitleBlock"] is True
    assert payload["titleBlock"]["liveTitleBlock"] == list(LIVE_TITLE_BLOCK)
    joined = "\n".join(payload["notes"])
    assert "`Title Block = 1`" in joined, joined
    assert "landing_title_block_unexpected" not in joined  # the notes are prose
    assert str(tuple(round(value, 1) for value in LIVE_TITLE_BLOCK)) in joined, joined
