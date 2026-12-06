"""700AJ: the sheet a `draw preflight` proved travels through compile, plan, apply.

The chain's failure mode is a drawing packed for one sheet and landed on another
(the A3 candidate pasted onto an A4 page).  These cases pin the *causal lines* of
that chain, not a helper in isolation: the report's box becomes the compiled
page's ``page_box``; a stated box that disagrees with it is refused; a report that
proved nothing is refused rather than defaulted; a live page re-reads its own
sheet before `draw plan` compiles or builds anything (saved ``--layout`` pages
included); and `draw apply` never turns a stated ``--page-box`` into the landing's
sheet when the page itself cannot be read.

Every fake is the existing one (057's page editor, 054's fake landing, 533's
document-source writer) — this file adds the versioned report and the A3/A4
sheets, never a second editor.
"""

from __future__ import annotations

import hashlib
import json

import pytest

from boardwise import cli
from boardwise.core import pageframe
from boardwise.core.changeplan import ChangePlan
from boardwise.core.pagelayoutplan import PageLayoutPlan

from test_054_draw_cli import _stub_editor, _stub_export
from test_057_draw_page_cli import (
    LIBRARY,
    PAGE_BOX,
    _PageEditor,
    page_presentation,
    write_specs,
)
from test_533_island_guard import (
    FLYBACK_CIRCUIT,
    FLYBACK_LCSC,
    FLYBACK_LIBRARY,
    FLYBACK_PRESENTATION,
    _flyback_plan,
    _source,
)

PAGE_UUID = "page-aj-1"
PROJECT_UUID = "proj-aj-1"

#: A4 landscape, as the host states it (533's measured 1170x825 page).
A4_BOX = (0.0, 0.0, 1170.0, 825.0)
A4_ATTRS = {"Width": "1170", "Height": "825", "Title Block": "1",
            "Title Block Position": "3", "Blade Width": "10"}
A4_TITLE_BLOCK = (460.0, 10.0, 1160.0, 190.0)
#: A3 landscape — the sheet nobody may silently paste onto it.
A3_BOX = (0.0, 0.0, 1655.0, 1170.0)
A3_ATTRS = {"Width": "1655", "Height": "1170", "Title Block": "1",
            "Title Block Position": "3", "Blade Width": "10"}


class _SheetEditor(_PageEditor):
    """057's page editor, answering `sys.get_document_source` with a real sheet."""

    def __init__(self, *args, attrs: dict | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.sheet_attrs = dict(A4_ATTRS if attrs is None else attrs)

    async def call(self, action, params=None, **route):
        if action == "sys.get_document_source":
            self.calls.append(action)
            return {"uuid": self.page, "type": "page",
                    "data": _source(self.sheet_attrs, attached=True)}
        return await super().call(action, params, **route)


def _report(tmp_path, *, box=A3_BOX, attrs=A3_ATTRS, ok=True,
            schema=None, page_uuid=PAGE_UUID, name="preflight.json"):
    """A `boardwise draw preflight --json` report, shaped as 700AI writes it."""
    payload = {
        "schema": cli.DRAW_PREFLIGHT_SCHEMA if schema is None else schema,
        "command": "preflight",
        "ok": ok,
        "pageUuid": page_uuid,
        "projectUuid": PROJECT_UUID,
        "projectName": "test",
        "pageBox": list(box) if box is not None else None,
        "sheetAttrs": dict(attrs or {}),
        "problems": [] if ok else [{
            "code": "page-size-unreadable",
            "message": "the page states no usable Width/Height",
            "action": "set the page's sheet in the editor",
        }],
        "nextCommand": None if not ok else "boardwise draw compile ...",
    }
    path = tmp_path / name
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _compile(tmp_path, circuit, presentation, *extra):
    out = tmp_path / "compiled"
    code = cli.main([
        "draw", "compile", "--circuit", str(circuit),
        "--presentation", str(presentation), "--profiles", str(LIBRARY),
        "--out", str(out), "--json", str(tmp_path / "compile.json"), *extra,
    ])
    return code, out


def _pages(out):
    return sorted(out.glob("cand*.page.json"))


def _plan_argv(tmp_path, circuit, presentation, *extra):
    return [
        "draw", "plan", "--circuit", str(circuit),
        "--presentation", str(presentation), "--profiles", str(LIBRARY),
        "--out", str(tmp_path / "plan.json"),
        "--json", str(tmp_path / "report.json"), *extra,
    ]


# ------------------------------------------------- ① the report's sheet compiles


def test_a_preflighted_a3_sheet_is_the_page_the_candidate_records(tmp_path):
    circuit, presentation = write_specs(tmp_path)
    report = _report(tmp_path)
    code, out = _compile(tmp_path, circuit, presentation, "--preflight", str(report))

    assert code == 0
    pages = _pages(out)
    assert pages, "the page compile wrote no candidate"
    assert PageLayoutPlan.load(pages[0]).page_box == A3_BOX, (
        "the compiled page must be the sheet the preflight proved"
    )
    payload = json.loads((tmp_path / "compile.json").read_text(encoding="utf-8"))
    notes = "\n".join(payload["notes"])
    digest = hashlib.sha256(report.read_bytes()).hexdigest()[:12]
    assert str(report) in notes, notes
    assert PAGE_UUID in notes, notes
    assert digest in notes, "the note must name the evidence file by its sha256"
    assert "1655" in notes, "the note has to state the A3 sheet the report proved"


def test_a_report_and_a_manual_box_that_disagree_are_refused(tmp_path, capsys):
    circuit, presentation = write_specs(tmp_path)
    report = _report(tmp_path)
    code, out = _compile(
        tmp_path, circuit, presentation,
        "--preflight", str(report), "--page-box", "0,0,1170,825",
    )

    assert code == 5
    err = capsys.readouterr().err
    assert str(report) in err and "--page-box" in err, err
    assert not _pages(out), "nothing may be compiled when the two sheets disagree"


@pytest.mark.parametrize("bad", [
    {"ok": False},
    {"box": None},
    {"schema": "boardwise.draw-preflight/2"},
    {"page_uuid": ""},
])
def test_a_report_that_proved_no_sheet_is_refused_never_defaulted(
    tmp_path, capsys, bad
):
    circuit, presentation = write_specs(tmp_path)
    report = _report(tmp_path, **bad)
    code, out = _compile(tmp_path, circuit, presentation, "--preflight", str(report))

    assert code == 5
    assert not _pages(out) and not out.exists(), "a refused report compiles nothing"
    err = capsys.readouterr().err
    assert "--preflight" in err, err
    assert "1170" not in err and "825" not in err, (
        f"the refusal must not smuggle an A4 default in: {err}"
    )


# -------------------------------------- ④ the live page is re-read before plan


def test_a_saved_a3_page_is_refused_on_a_live_a4_page_before_compiling(
    tmp_path, monkeypatch, capsys
):
    from boardwise.engines import pagecompiler

    circuit, presentation = write_specs(tmp_path)
    code, out = _compile(tmp_path, circuit, presentation,
                         "--page-box", "0,0,1655,1170")
    assert code == 0
    saved = _pages(out)[0]
    assert PageLayoutPlan.load(saved).page_box == A3_BOX

    editor = _SheetEditor()
    _stub_editor(monkeypatch, editor)
    _stub_export(monkeypatch)
    compiled: list[int] = []
    original = pagecompiler.compile_page

    def counted(*args, **kwargs):
        compiled.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(pagecompiler, "compile_page", counted)

    code = cli.main(_plan_argv(
        tmp_path, circuit, presentation,
        "--layout", str(saved), "--page", editor.page,
    ))

    assert code == 5, capsys.readouterr().out
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert report["reason"] == "page-size-mismatch", report["notes"]
    assert "1655" in "\n".join(report["notes"]) and "1170" in "\n".join(report["notes"])
    assert not (tmp_path / "plan.json").exists(), "no plan for a sheet that is not there"
    assert compiled == [], "the refusal happens before the page compiler runs"
    assert "sys.get_document_source" in editor.calls, (
        "the plan must read the live sheet, not trust the saved page's box"
    )
    assert editor.writes == []


def test_a_page_plan_on_a_live_a4_page_adopts_the_real_sheet(tmp_path, monkeypatch, capsys):
    circuit, presentation = write_specs(tmp_path)
    editor = _SheetEditor()
    _stub_editor(monkeypatch, editor)
    _stub_export(monkeypatch)

    code = cli.main(_plan_argv(tmp_path, circuit, presentation,
                               "--page", editor.page))

    assert code == 0, capsys.readouterr().out
    plan = ChangePlan.load(tmp_path / "plan.json")
    assert pageframe.page_keep_out_from_notes(plan.change.draw_notes) == (
        A4_BOX, A4_TITLE_BLOCK,
    ), "the reservation has to be the block the live A4 sheet draws"
    assert "sys.get_document_source" in editor.calls


# --------------------------------------- ⑥ a stated box is not a read, at apply


def test_apply_refuses_an_unreadable_page_even_with_a_stated_box(
    tmp_path, monkeypatch, capsys
):
    from test_533_island_guard import _PageEditor as _LandingEditor

    editor = _LandingEditor(page="page-1", attrs={})
    _stub_editor(monkeypatch, editor)
    _stub_export(monkeypatch)
    path, _plan_obj = _flyback_plan(tmp_path, page_box="0,0,1170,825")

    code = cli.main([
        "draw", "apply", str(path), "--page", "page-1", "--instance", "inst-1",
        "--page-box", "0,0,1170,825",
        "--json", str(tmp_path / "apply.json"),
    ])

    payload = json.loads((tmp_path / "apply.json").read_text(encoding="utf-8"))
    assert code == 5, capsys.readouterr().out
    assert payload["reason"] == "landing_sheet_unreadable", payload["notes"]
    assert payload["titleBlock"]["statedPageBox"] == [0.0, 0.0, 1170.0, 825.0]
    assert payload["titleBlock"]["livePageBox"] is None
    assert "declaration" in "\n".join(payload["notes"]), (
        "the refusal has to say a stated box is a declaration, not a reading"
    )
    assert editor.writes == [], "the refusal is zero-write"
    assert payload["write"]["calls"] == 0


# ---------------------------------------- ⑦ the offline explicit route is intact


def test_the_offline_explicit_page_box_still_compiles_the_same_page(tmp_path):
    circuit, presentation = write_specs(tmp_path)
    code, out = _compile(tmp_path, circuit, presentation, "--page-box", PAGE_BOX)

    assert code == 0
    page = PageLayoutPlan.load(_pages(out)[0])
    assert page.page_box == (0.0, 0.0, 1169.0, 826.0)
    payload = json.loads((tmp_path / "compile.json").read_text(encoding="utf-8"))
    assert not any("draw preflight" in note for note in payload["notes"]), (
        "a purely offline compile must not claim preflight evidence it never had"
    )


# ------------------- ⑧ a block the page compiler cannot consume is refused first


@pytest.mark.parametrize("attrs", [
    {"Width": "1170", "Height": "825", "Title Block": "1",
     "Title Block Position": "1", "Blade Width": "10"},
    {"Width": "1170", "Height": "825", "Title Block": "1",
     "Title Block Position": "3", "Blade Width": "40"},
])
def test_a_page_block_outside_the_box_derivation_is_refused_before_compiling(
    tmp_path, monkeypatch, capsys, attrs
):
    """`pagecompiler._page_keepouts` only knows `page_box`.

    A page whose own attributes move its block (another corner, a wider blade) gets
    the truthful rectangle reserved and then a 「S-01 NOT protected」 disclosure
    computed from the box-only assumption — a false alarm.  This batch does not
    extend the engine, so the CLI refuses by name **before** it runs: no candidate,
    no compile, and the misleading conclusion is never printed.
    """
    from boardwise.engines import pagecompiler

    circuit, presentation = write_specs(tmp_path)
    report = _report(tmp_path, attrs=attrs)
    compiled: list[int] = []
    original = pagecompiler.compile_page

    def counted(*args, **kwargs):
        compiled.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(pagecompiler, "compile_page", counted)

    code, out = _compile(tmp_path, circuit, presentation, "--preflight", str(report))

    printed = capsys.readouterr()
    assert code == 5, printed.out
    assert compiled == [], "the refusal precedes pagecompiler.compile_page"
    assert not _pages(out), "no candidate for a block the compiler cannot consume"
    assert "not supported" in printed.err or "only consumes" in printed.err, printed.err
    assert "NOT protected" not in (printed.out + printed.err), (
        "the compiler's box-only false alarm must not be printed"
    )


def test_a_page_that_declares_no_block_still_compiles_conservatively(tmp_path):
    """`Title Block = 0` is not the unsupported case: pack box-only, say so."""
    circuit, presentation = write_specs(tmp_path)
    attrs = {"Width": "1170", "Height": "825", "Title Block": "0",
             "Title Block Position": "3", "Blade Width": "10"}
    report = _report(tmp_path, attrs=attrs)
    code, out = _compile(tmp_path, circuit, presentation, "--preflight", str(report))

    assert code == 0
    payload = json.loads((tmp_path / "compile.json").read_text(encoding="utf-8"))
    notes = "\n".join(payload["notes"])
    assert pageframe.NO_BLOCK_NOTE_PREFIX in notes, notes
    assert "NOT protected" not in notes, notes


# --------------------------- ⑨ the report must be about the page it is used on


@pytest.mark.parametrize("focused", [False, True], ids=["explicit-page", "focused-page"])
def test_a_report_about_another_page_is_refused_even_at_the_same_size(
    tmp_path, monkeypatch, capsys, focused
):
    from boardwise.engines import pagecompiler

    circuit, presentation = write_specs(tmp_path)
    editor = _SheetEditor()  # page-1, live A4
    _stub_editor(monkeypatch, editor)
    _stub_export(monkeypatch)
    report = _report(tmp_path, box=A4_BOX, attrs=A4_ATTRS, page_uuid="some-other-page")
    compiled: list[int] = []
    original = pagecompiler.compile_page

    def counted(*args, **kwargs):
        compiled.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(pagecompiler, "compile_page", counted)

    code = cli.main(_plan_argv(
        tmp_path, circuit, presentation,
        *(["--instance", "inst-1"] if focused else ["--page", editor.page]),
        "--preflight", str(report),
    ))

    assert code == 5, capsys.readouterr().out
    payload = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert payload["reason"] == "page-size-evidence-page-mismatch", payload["notes"]
    assert "some-other-page" in "\n".join(payload["notes"])
    assert not (tmp_path / "plan.json").exists()
    assert compiled == [], "the identity check precedes the page compiler"


@pytest.mark.parametrize("focused", [False, True], ids=["explicit-page", "focused-page"])
def test_a_report_about_this_page_is_accepted(tmp_path, monkeypatch, capsys, focused):
    circuit, presentation = write_specs(tmp_path)
    editor = _SheetEditor()
    _stub_editor(monkeypatch, editor)
    _stub_export(monkeypatch)
    report = _report(tmp_path, box=A4_BOX, attrs=A4_ATTRS, page_uuid=editor.page)

    code = cli.main(_plan_argv(
        tmp_path, circuit, presentation,
        *(["--instance", "inst-1"] if focused else ["--page", editor.page]),
        "--preflight", str(report),
    ))

    assert code == 0, capsys.readouterr().out
    plan = ChangePlan.load(tmp_path / "plan.json")
    assert pageframe.page_keep_out_from_notes(plan.change.draw_notes) == (
        A4_BOX, A4_TITLE_BLOCK,
    )
    notes = "\n".join(plan.change.draw_notes)
    assert str(report) in notes and editor.page in notes, notes


# -------------------- ⑩ the single-module multi-island path has the same gates


def _flyback_live_plan_args(tmp_path, *extra):
    return [
        "draw", "plan",
        "--circuit", str(FLYBACK_CIRCUIT),
        "--presentation", str(FLYBACK_PRESENTATION),
        "--profiles", str(FLYBACK_LIBRARY),
        "--lcsc", f"R3={FLYBACK_LCSC}", "--lcsc", f"R15={FLYBACK_LCSC}",
        "--out", str(tmp_path / "single-module-island-plan.json"),
        *extra,
    ]


def test_a_single_module_island_plan_rejects_an_explicit_a3_box_on_live_a4(
    tmp_path, monkeypatch, capsys
):
    from test_533_island_guard import _PageEditor as _IslandEditor

    editor = _IslandEditor(page="page-1", netlists=[{"components": {}}])
    _stub_editor(monkeypatch, editor)
    _stub_export(monkeypatch)
    compiled: list[int] = []
    original = cli._draw_compile

    def counted(*args, **kwargs):
        compiled.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(cli, "_draw_compile", counted)
    code = cli.main(_flyback_live_plan_args(
        tmp_path, "--page", "page-1", "--page-box", "0,0,1655,1170",
    ))

    captured = capsys.readouterr()
    assert code == 5, captured.out
    assert "1655" in captured.err
    assert compiled == [], "the live A3/A4 check precedes the module compiler"
    assert not (tmp_path / "single-module-island-plan.json").exists()


def test_a_single_module_island_plan_rejects_a_report_for_another_page(
    tmp_path, monkeypatch, capsys
):
    from test_533_island_guard import _PageEditor as _IslandEditor

    editor = _IslandEditor(page="page-1", netlists=[{"components": {}}])
    _stub_editor(monkeypatch, editor)
    _stub_export(monkeypatch)
    report = _report(tmp_path, box=A4_BOX, attrs=A4_ATTRS, page_uuid="another-page")
    compiled: list[int] = []
    original = cli._draw_compile

    def counted(*args, **kwargs):
        compiled.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(cli, "_draw_compile", counted)
    code = cli.main(_flyback_live_plan_args(
        tmp_path, "--page", "page-1", "--preflight", str(report),
    ))

    captured = capsys.readouterr()
    assert code == 5, captured.out
    assert "another page" in captured.err and "another-page" in captured.err
    assert compiled == [], "the page identity check precedes the module compiler"
    assert not (tmp_path / "single-module-island-plan.json").exists()
