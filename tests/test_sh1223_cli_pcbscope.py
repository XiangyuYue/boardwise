"""sh-cli-pcbscope-1223: CLI resume keys and the footprint-scope completion gate.

Synthetic only (板A / PCB1 / PCB2 / R1 / R2). No fixtures, no bridge, no daemon.
"""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pytest

from boardwise import cli
from boardwise.engines import pcbreview
from boardwise.rules.base import Finding

SHELF = Path(__file__).resolve().parents[1] / "blocklib" / "parts.json"
KIND = "pcb-board"


# ---------------------------------------------------------------------------
# synthetic one-BOARD / two-PCB archive
# ---------------------------------------------------------------------------


def _record(envelope: dict, body: dict | None = None) -> str:
    head = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))
    if body is None:
        return head + "|||"
    return head + "||" + json.dumps(body, ensure_ascii=False, separators=(",", ":")) + "|"


def _document(doc_type: str, uuid: str, meta: dict) -> list[str]:
    return [
        _record({"type": "DOCHEAD"}, {"docType": doc_type, "uuid": uuid}),
        _record({"type": "META", "id": f"meta-{uuid}"}, meta),
    ]


def _pcb(uuid: str, title: str, board: str) -> list[str]:
    return [
        *_document("PCB", uuid, {"title": title, "board": board, "docType": 3}),
        _record(
            {"type": "CANVAS", "id": f"canvas-{uuid}"},
            {"originX": 0, "originY": 1000.0, "yAxisDirection": "up"},
        ),
    ]


def _symbol() -> list[str]:
    records = [
        _record({"type": "DOCHEAD"}, {"docType": "SYMBOL", "uuid": "sym-1"}),
        _record({"type": "META", "id": "meta-sym-1"}, {"title": "R", "docType": "SYMBOL"}),
    ]
    for index, number in enumerate(("1", "2")):
        records.extend(
            [
                _record(
                    {"type": "PIN", "id": f"pin-{index}"},
                    {"x": 0.0, "y": float(index) * 10.0, "zIndex": index + 1},
                ),
                _record(
                    {"type": "ATTR", "id": f"pn-{index}"},
                    {"parentId": f"pin-{index}", "key": "Pin Number", "value": number},
                ),
            ]
        )
    return records


def _part(component_id: str, designator: str) -> list[str]:
    return [
        _record(
            {"type": "COMPONENT", "id": component_id},
            {"partId": component_id, "x": 100.0, "y": 0.0, "rotation": 0, "zIndex": 5},
        ),
        _record(
            {"type": "ATTR", "id": f"{component_id}-d"},
            {"parentId": component_id, "key": "Designator", "value": designator},
        ),
        _record(
            {"type": "ATTR", "id": f"{component_id}-s"},
            {"parentId": component_id, "key": "Symbol", "value": "sym-1"},
        ),
    ]


def _stream() -> str:
    records = [
        *_document("SCH_PAGE", "page-1", {"schematic": "sch-1", "title": "Page 1"}),
        *_part("inst-1", "R1"),
        *_part("inst-2", "R2"),
        *_symbol(),
        *_document("SCH", "sch-1", {"board": "board-a"}),
        *_document("BOARD", "board-a", {"title": "板A", "zIndex": 1}),
        *_pcb("pcb-1", "PCB1", "board-a"),
        *_pcb("pcb-2", "PCB2", "board-a"),
    ]
    return "\n".join(records) + "\n"


def _archive(target: Path) -> Path:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("project2.json", json.dumps({"title": "synthetic"}))
        archive.writestr("proj.epru", _stream())
    target.write_bytes(buffer.getvalue())
    return target


def _run(path: Path, out: Path, *extra: str) -> tuple[int, dict | None, dict | None]:
    code = cli.main(
        ["checkup", "--file", str(path), "--out", str(out), "--library", str(SHELF), *extra]
    )
    report_path = out / "report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else None
    progress_path = out / "progress.json"
    progress = (
        json.loads(progress_path.read_text(encoding="utf-8"))
        if progress_path.is_file()
        else None
    )
    return code, report, progress


@pytest.fixture(autouse=True)
def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))


class _PcbQuiet:
    id = "test-sh1223-pcb-quiet"
    title = "sh1223 quiet PCB probe"
    level = "WARN"
    source = "test"

    def check(self, ctx):
        return [
            Finding(
                rule_id=self.id,
                severity="WARN",
                message=f"{ctx.board_title} pcb visited",
                level="WARN",
            )
        ]


def _pcb_interrupt_on(title: str):
    class _Rule:
        id = "test-sh1223-pcb-quiet"
        title = "sh1223 quiet PCB probe"
        level = "WARN"
        source = "test"

        def check(self, ctx):
            if ctx.board_title == title:
                raise KeyboardInterrupt(f"synthetic interrupt on {title}")
            return [
                Finding(
                    rule_id=self.id,
                    severity="WARN",
                    message=f"{ctx.board_title} pcb visited",
                    level="WARN",
                )
            ]

    return _Rule()


# ---------------------------------------------------------------------------
# A — resume keys are disambiguated for one BOARD with two PCB documents
# ---------------------------------------------------------------------------


def test_pcb_resume_keys_disambiguate_the_two_documents(tmp_path):
    project = _archive(tmp_path / "two_pcb.epro2")
    units = pcbreview.review_units(project)
    keys = pcbreview.pcb_resume_keys(units)
    assert [unit[0] for unit in units] == ["PCB1", "PCB2"]
    assert keys == ["board-a::pcb:0", "board-a::pcb:1"]
    assert len(set(keys)) == 2


def test_ambiguous_pcb_resume_keeps_both_units_apart(tmp_path, monkeypatch, capsys):
    project = _archive(tmp_path / "two_pcb.epro2")
    out = tmp_path / "out"
    full_out = tmp_path / "full"

    monkeypatch.setattr(pcbreview, "BUILTIN_PCB_RULES", [_PcbQuiet()])
    full_code, full_report, _ = _run(project, full_out)
    assert full_report is not None
    assert [b["title"] for b in full_report["pcb_review"]["boards"]] == ["PCB1", "PCB2"]

    monkeypatch.setattr(pcbreview, "BUILTIN_PCB_RULES", [_pcb_interrupt_on("PCB2")])
    code, _, progress = _run(project, out)
    assert code == cli.CHECKUP_INTERRUPT_EXIT
    run_id = progress["runId"]
    partial = json.loads(
        (out / f"report.partial-{run_id}.json").read_text(encoding="utf-8")
    )
    pcb_units = [u for u in partial["units"] if u["kind"] == KIND]
    assert [u["title"] for u in pcb_units] == ["PCB1"]
    assert pcb_units[0]["checkpoint"]["title"] == "PCB1"
    # The full unit table's keys are distinct, and PCB1's completed key is the
    # first of them: a bare uuid would collapse the two checkpoints.
    units = pcbreview.review_units(project)
    keys = pcbreview.pcb_resume_keys(units)
    assert keys == ["board-a::pcb:0", "board-a::pcb:1"]
    assert keys[0] != keys[1]
    capsys.readouterr()

    monkeypatch.setattr(pcbreview, "BUILTIN_PCB_RULES", [_PcbQuiet()])
    code, report, progress2 = _run(project, out, "--resume", run_id)
    err = capsys.readouterr().err
    assert "resume-entry-unmatched" not in err
    assert "resume-entry-mismatch" not in err
    assert report is not None, f"the resume must produce a report (code={code}, err={err[-800:]})"
    assert report["pcb_review"]["boards"], "the PCB section must survive resume"
    assert [b["title"] for b in report["pcb_review"]["boards"]] == ["PCB1", "PCB2"]
    assert report["source"]["resume"]["resumedPcbUnits"] == ["PCB1"]
    assert report["source"]["resume"]["boardsRunThisRun"] == ["PCB2"]
    # Each board's rows are its own, never the other PCB's checkpoint rows.
    for entry in report["pcb_review"]["boards"]:
        rows = [report["findings"][i] for i in entry["findings"]]
        assert all(row["board"] == entry["title"] for row in rows)
        assert all(entry["title"] in row["message"] for row in rows)
    assert report["pcb_review"]["boards"] == full_report["pcb_review"]["boards"]
    assert [u["resumed"] for u in progress2["units"]] == [True, True, False]


# ---------------------------------------------------------------------------
# B — footprintScope.checked == False is not a pass
# ---------------------------------------------------------------------------


def test_unchecked_footprint_scope_forces_incomplete(tmp_path):
    project = _archive(tmp_path / "two_pcb.epro2")
    code, report, _ = _run(project, tmp_path / "out")
    assert report is not None
    boards = report["pcb_review"]["boards"]
    assert [b["title"] for b in boards] == ["PCB1", "PCB2"]
    assert all(b["footprintScope"]["status"] == "ambiguous-partition" for b in boards)
    assert all(b["footprintScope"]["checked"] is False for b in boards)
    # No footprint ERROR: the gate must be the disclosure itself, not an error.
    footprint_errors = [
        f for f in report["findings"]
        if f.get("rule_id") == "pcb-footprint-consistency" and f.get("severity") == "ERROR"
    ]
    assert footprint_errors == []
    assert report["completion"]["verdict"] == "incomplete"
    assert report["conclusion"]["mayQuotePassed"] is False
    assert any(
        "封装对账未做" in reason for reason in report["completion"]["verdictWhy"]
    )
    assert "封装对账未做" in report["summary"]["conclusion"]
    assert "coverage" in report["completion"]
    assert "footprintScope" not in report["completion"]["coverage"]


def test_completion_regate_reads_footprint_scope_without_other_errors(tmp_path):
    """Only the new gate decides: neutral counts would otherwise be `complete`."""
    report = {
        "completion": {"scope": {"rules": 21, "boards": 1, "pages": 1}},
        "model": {"boards": [{"pages": ["p1"]}]},
        "summary": {"errorCount": 0, "errors": []},
        "unreviewed_parts": [],
        "warning_triage": [],
        "architecture": {"totals": {"slots": 4, "filled": 4, "stale": 0}},
        "pcb_review": {
            "boards": [
                {
                    "title": "PCB1",
                    "boardUuid": "board-a",
                    "footprintScope": {
                        "status": "ambiguous-partition",
                        "boardUuid": "board-a",
                        "pcbDocuments": ["PCB1", "PCB2"],
                        "checked": False,
                    },
                },
                {
                    "title": "PCB2",
                    "boardUuid": "board-a",
                    "footprintScope": {
                        "status": "ambiguous-partition",
                        "boardUuid": "board-a",
                        "pcbDocuments": ["PCB1", "PCB2"],
                        "checked": False,
                    },
                },
            ]
        },
    }
    completion = cli._completion_from_report(report, needs_datasheet=[])
    assert completion["verdict"] == "incomplete"
    assert completion["verdictWhy"] == [
        "同一 board 关联多份 PCB 且缺器件分区映射，封装对账未做（非检查通过）"
    ]
    assert completion["pcbFootprintUnchecked"] is True
    assert completion["coverage"] == cli._clean_coverage()

    # Negative control: the same counts with checked=True (explicit partition)
    # or no footprintScope at all stay complete.
    checked = json.loads(json.dumps(report))
    for entry in checked["pcb_review"]["boards"]:
        entry["footprintScope"]["checked"] = True
        entry["footprintScope"]["status"] = "explicit-partition"
    assert cli._completion_from_report(checked, needs_datasheet=[])["verdict"] == "complete"
    no_scope = json.loads(json.dumps(report))
    for entry in no_scope["pcb_review"]["boards"]:
        entry.pop("footprintScope")
    assert cli._completion_from_report(no_scope, needs_datasheet=[])["verdict"] == "complete"

# ---------------------------------------------------------------------------
# B2 — an incomplete ambiguous-scope report still finalizes when disclosed
# ---------------------------------------------------------------------------


def test_ambiguous_footprint_report_finalizes_with_disclosure(tmp_path, capsys):
    from test_537d_finalize_cli import _filled, _make_review

    out, written = _make_review(tmp_path)
    written["pcb_review"] = {
        "boards": [
            {
                "title": "PCB1",
                "boardUuid": "board-a",
                "footprintScope": {
                    "status": "ambiguous-partition",
                    "boardUuid": "board-a",
                    "pcbDocuments": ["PCB1", "PCB2"],
                    "checked": False,
                },
            },
            {
                "title": "PCB2",
                "boardUuid": "board-a",
                "footprintScope": {
                    "status": "ambiguous-partition",
                    "boardUuid": "board-a",
                    "pcbDocuments": ["PCB1", "PCB2"],
                    "checked": False,
                },
            },
        ]
    }
    cli._apply_warning_triage(written, written.get("warning_triage") or [])
    assert written["completion"]["verdict"] == "incomplete"
    assert "封装对账未做" in written["summary"]["conclusion"]
    cli._write_checkup_report(out, written)
    final = json.loads((out / "report.json").read_text(encoding="utf-8"))
    (out / "review-summary.md").write_text(_filled(final), encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["review", "finalize", "--out", str(out)]) == 0
