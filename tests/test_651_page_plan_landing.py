"""651 / 632A-02: the S-01 title-block leg also covers a page document's plan.

Before this batch a **page document** handed to ``draw apply <candN.page.json>``
reached the landing with neither the island marker nor the S-01 reservation note:
`_cmd_draw_apply_page` rebuilds the plan at apply time from the document's `plan`
field, so ``_draw_plan_is_island_page(plan)`` answered ``False`` and the whole leg
(the live sheet read, the rectangle comparison, the refusal) was skipped — the
measured shape was "no ``sys.get_document_source``, no ``titleBlock``".
After it, the landing enters the leg through its own page-document predicate, and
the reservation is the document's own sheet read through the same
`core.pageframe` derivation the page compiler packed against.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from boardwise import cli
from boardwise.core import pageframe
from boardwise.core.changeplan import ChangePlan
from boardwise.core.pagelayoutplan import PageLayoutPlan

from test_057_draw_page_cli import (  # noqa: F401  (the page fixtures this batch reuses)
    LIBRARY,
    PAGE_BOX,
    _PageEditor,
    _apply,
    _netlist_for,
    _stub_editor,
    _stub_export,
    write_specs,
)
from test_569_title_block import _SheetPageEditor

#: The fake page's declared sheet (test_569's ``_FAKE_SHEET_ATTRS``) and the
#: block ``core.pageframe`` derives from it at the compile's default corner.
SHEET = (0.0, 0.0, 1169.0, 826.0)
TITLE = pageframe.title_block_keepouts(SHEET)[0]

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def _holder(circuit: Path, presentation: Path):
    return type("A", (), {
        "circuit": str(circuit), "presentation": str(presentation),
        "profiles": str(LIBRARY),
    })()


def _compiled_page(tmp_path: Path):
    """A real page document from the off-line page compile (057 sec.1)."""
    circuit, presentation = write_specs(tmp_path)
    out = tmp_path / "previews"
    assert cli.main([
        "draw", "compile", "--circuit", str(circuit), "--presentation", str(presentation),
        "--profiles", str(LIBRARY), "--page-box", PAGE_BOX, "--out", str(out),
    ]) == 0
    return out / "cand1.page.json", circuit, presentation


def _rebuilt(document: Path, circuit: Path, presentation: Path):
    """The plan ``_cmd_draw_apply_page`` builds at apply time, built the same way."""
    page = PageLayoutPlan.load(document)
    return page, cli._draw_plan_from_page(page, *cli._draw_inputs(_holder(circuit, presentation)))


# ------------------------- A. the page document enters and passes the leg


def test_a_page_document_landing_enters_and_passes_the_s01_leg(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    """632A-02: the rebuilt plan is not an island plan, yet its landing is a page.

    The old predicate is pinned to stay ``False`` for this plan — the guard is
    entered by the **page-document** predicate, not by widening 533's reading of
    the notes. The matching page then yields a `titleBlock` section whose live
    block equals the recorded one.
    """
    document, circuit, presentation = _compiled_page(tmp_path)
    capsys.readouterr()
    page, rebuilt = _rebuilt(document, circuit, presentation)

    assert cli._draw_plan_is_island_page(rebuilt) is False, (
        "the rebuilt plan carries no island marker — that is the 632A-02 shape"
    )
    assert cli._draw_plan_is_page_plan(type("A", (), {"_page_document": None})()) is False
    assert cli._draw_plan_is_page_plan(type("A", (), {"_page_document": page})()) is True
    assert pageframe.page_keep_out_from_notes(rebuilt.change.draw_notes) == (SHEET, TITLE), (
        "the document's own sheet is what the rebuilt plan records"
    )

    editor = _SheetPageEditor()
    _stub_editor(monkeypatch, editor)
    _stub_export(monkeypatch)
    editor.netlists = [{"components": {}}, _netlist_for(rebuilt)]

    code, report = _apply(
        editor, document, circuit, presentation, tmp_path, "--page", "page-1"
    )
    assert code == 0, report["notes"]
    assert "sys.get_document_source" in editor.calls, (
        "before 632A-02 the page document route read no sheet at all"
    )
    block = report["titleBlock"]
    assert block["planRecordedPageBox"] == list(SHEET)
    assert block["planRecordedTitleBlock"] == list(TITLE)
    assert block["livePageBox"] == list(SHEET)
    assert block["liveTitleBlock"] == list(TITLE)
    assert any("S-01: the plan's own title-block reservation" in line
               for line in report["notes"]), report["notes"]


# ------------------- B. the same sheet frame, the block in another corner


def test_a_page_document_on_a_page_with_another_title_block_corner_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    """Same 1169x826 sheet, `Title Block Position = 1`: the rectangle moves.

    The plan cleared the default corner's table; the page draws it on the other
    side, so the landing is refused by name before the first write — the block
    position is exactly what 533's box comparison never looked at.
    """
    document, circuit, presentation = _compiled_page(tmp_path)
    capsys.readouterr()
    _page, rebuilt = _rebuilt(document, circuit, presentation)

    editor = _SheetPageEditor(attrs={
        "Width": "1169", "Height": "826", "Blade Width": "10",
        "Title Block Position": "1", "Title Block": "1",
    })
    _stub_editor(monkeypatch, editor)
    _stub_export(monkeypatch)
    editor.netlists = [{"components": {}}, _netlist_for(rebuilt)]

    code, report = _apply(
        editor, document, circuit, presentation, tmp_path, "--page", "page-1"
    )
    assert code == 5
    assert report["reason"] == "landing_title_block_mismatch"
    assert report["outcome"] == "refused"
    block = report["titleBlock"]
    assert block["livePageBox"] == list(SHEET), "the sheet frame is the same one"
    assert block["liveTitleBlock"] != block["planRecordedTitleBlock"]
    assert block["liveTitleBlock"] is not None
    assert editor.writes == [], "a refused landing writes nothing"


# ------------------------------ C. a single module stays out of the leg


def test_a_single_module_plan_still_reads_no_sheet_and_has_no_title_block_section(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    """The other side: a module has no sheet, so neither predicate may open the leg."""
    plan_path = tmp_path / "module-plan.json"
    assert cli.main([
        "draw", "plan",
        "--circuit", str(FIXTURES / "drawapply" / "divider.circuit.json"),
        "--presentation", str(FIXTURES / "drawapply" / "divider.presentation.json"),
        "--profiles", str(FIXTURES / "drawapply" / "library.json"),
        "--out", str(plan_path),
    ]) == 0, capsys.readouterr().out
    plan = ChangePlan.load(plan_path)

    assert cli._draw_plan_is_island_page(plan) is False
    assert cli._draw_plan_is_page_plan(type("A", (), {})()) is False

    editor = _SheetPageEditor()
    _stub_editor(monkeypatch, editor)
    _stub_export(monkeypatch)
    editor.netlists = [{"components": {}}, _netlist_for(plan)]
    report_path = tmp_path / "module-apply.json"
    code = cli.main([
        "draw", "apply", str(plan_path), "--page", "page-1", "--instance", "inst-1",
        "--json", str(report_path),
    ])
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    assert code == 0, payload.get("notes")
    assert "titleBlock" not in payload, payload.get("titleBlock")
    assert "sys.get_document_source" not in editor.calls, (
        "a module landing must not start reading a sheet it never had"
    )


# ------------- E. a page that declares no title block is disclosed and lands


def test_a_page_document_landing_on_a_page_without_a_title_block_is_disclosed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    """`Title Block = 0`: there is no table, so the reservation is not compared —
    the landing says so and proceeds (the same branch 635A-01 pinned for islands)."""
    document, circuit, presentation = _compiled_page(tmp_path)
    capsys.readouterr()
    _page, rebuilt = _rebuilt(document, circuit, presentation)

    editor = _SheetPageEditor(attrs={
        "Width": "1169", "Height": "826", "Blade Width": "10", "Title Block": "0",
    })
    _stub_editor(monkeypatch, editor)
    _stub_export(monkeypatch)
    editor.netlists = [{"components": {}}, _netlist_for(rebuilt)]

    code, report = _apply(
        editor, document, circuit, presentation, tmp_path, "--page", "page-1"
    )
    assert code == 0, report["notes"]
    assert report["titleBlock"]["liveTitleBlock"] is None
    assert any("declares no title block" in line for line in report["notes"]), (
        report["notes"]
    )


# ------------- D. a page document that states no sheet is refused by name


def test_a_page_document_that_states_no_sheet_is_refused_by_name(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    """No sheet on the document: no reservation can be derived, and silence is
    not a licence.  The refusal has the page document's own reason — zero writes —
    rather than the island page's reason or a quiet pass."""
    document, circuit, presentation = _compiled_page(tmp_path)
    capsys.readouterr()
    page = PageLayoutPlan.load(document)
    page.page_box = None
    sheetless = tmp_path / "sheetless.page.json"
    page.dump(sheetless)
    page = PageLayoutPlan.load(sheetless)
    rebuilt = cli._draw_plan_from_page(page, *cli._draw_inputs(_holder(circuit, presentation)))
    assert pageframe.page_keep_out_from_notes(rebuilt.change.draw_notes) is None

    editor = _SheetPageEditor()
    _stub_editor(monkeypatch, editor)
    _stub_export(monkeypatch)
    editor.netlists = [{"components": {}}, _netlist_for(rebuilt)]

    code, report = _apply(
        editor, sheetless, circuit, presentation, tmp_path, "--page", "page-1"
    )
    assert code == 5
    assert report["reason"] == "page_plan_title_block_not_reserved"
    assert report["outcome"] == "refused"
    assert editor.writes == []
    assert "states no sheet box" in "\n".join(report["notes"]), report["notes"]
