"""An empty schematic does not erase evidence from the independent PCB runner."""

import json
from copy import deepcopy
from pathlib import Path
from zipfile import ZipFile

import pytest

from boardwise import cli


def _archive(path, *, with_pcb=True):
    def line(kind, uid, **body):
        return json.dumps({"type": kind, "id": uid}) + "||" + json.dumps(body) + "|"

    # Real parser, real independent rules, no schematic placements or host DRC.
    records = [
        line("DOCHEAD", "board", docType="BOARD", uuid="board"),
        line("META", "META", title="Board-A"),
    ]
    if with_pcb:
        records += [
            line("DOCHEAD", "pcb", docType="PCB", uuid="pcb"),
            # Independent documents: there is no schematic board link.
            line("META", "META", title="Layout-B"),
            line("COMPONENT", "c", x=0, y=0, layerId=1, attrs={}),
            line("ATTR", "attr", parentId="c", key="Designator", value="R1"),
        ]
    with ZipFile(path, "w") as archive:
        archive.writestr("project2.json", json.dumps({"title": "anonymous"}))
        archive.writestr("doc.epru", "\n".join(records) + "\n")
    return path


def _scoped(report):
    why = report["completion"]["verdictWhy"]
    assert report["conclusion"]["blockers"] == why
    for text in ("；".join(why), report["conclusion"]["oneLiner"], report["summary"]["conclusion"]):
        assert "整次审查没有输入" not in text and "该板对所有规则不可见" not in text
        assert "原理图" in text and "独立 PCB 检查" in text
    assert report["drc"]["pcb"]["checked"] is False
    assert report["completion"]["verdict"] == report["conclusion"]["verdict"] == "incomplete"
    assert report["summary"]["exitCode"] == report["conclusion"]["exitCode"] == 3
    assert report["conclusion"]["mayQuotePassed"] is False


@pytest.mark.parametrize("with_pcb", [False, True], ids=["truly-empty", "independent-pcb"])
def test_first_report_scopes_all_quotable_outputs(tmp_path, monkeypatch, with_pcb):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    out = tmp_path / "out"
    shelf = Path(__file__).resolve().parents[1] / "blocklib" / "parts.json"
    archive = _archive(tmp_path / "input.epro2", with_pcb=with_pcb)
    assert cli.main(["checkup", "--file", str(archive),
                     "--out", str(out), "--library", str(shelf)]) == 3
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert (report["model"]["view"], report["model"]["components"], report["model"]["nets"]) == (
        "schematic", 0, 0,
    )
    if not with_pcb:
        assert "pcb_review" not in report and "independentPcbChecks" not in report["completion"]["coverage"]
        assert "整次审查没有输入" in report["summary"]["conclusion"]
        assert "整次审查没有输入" in report["conclusion"]["oneLiner"]
        assert report["conclusion"]["verdict"] == "incomplete"
        return
    board, = report["pcb_review"]["boards"]
    assert board["components"] == 1 and board["checksRun"]
    assert report["completion"]["coverage"]["boardsEmptyNames"] == ["Board-A"]
    assert report["completion"]["coverage"]["hostPcbDrcUnchecked"] is True
    _scoped(report)
    notes = "\n".join(report["source"]["notes"])
    assert "归档读不出内容" not in notes and "独立 PCB 检查" in notes
    for name in ("report.md", "board-report.md"):
        markdown = (out / name).read_text(encoding="utf-8")
        assert "独立 PCB 检查" in markdown
        for misleading in ("整次审查没有输入", "该板对所有规则不可见", "归档读不出内容"):
            assert misleading not in markdown
    coverage_line, = [line for line in (out / "report.md").read_text(encoding="utf-8").splitlines()
                      if line.startswith("- 覆盖：解析")]
    assert "原理图" in coverage_line and "独立 PCB 检查" in coverage_line


def _legacy():
    return {
        "model": {"view": "schematic", "components": 0, "nets": 0},
        "completion": {"coverage": {"modelEmpty": True, "boardsEmpty": 1,
                                    "boardsEmptyNames": ["Board-A"], "hostPcbDrcUnchecked": True}},
        "summary": {"errorCount": 0, "exitCode": 3},
        "findings": [{"ruleId": "synthetic-info", "severity": "INFO", "message": "unchanged"}],
        "source": {"notes": ["historical observation"]},
        "drc": {"pcb": {"checked": False}},
        "pcb_review": {"available": True, "boards": [
            {"title": "Different PCB", "components": 2, "checksRun": ["pcb-example"], "findings": []},
        ]},
    }


@pytest.mark.parametrize("regate", [cli._apply_warning_triage, cli._apply_needs_datasheet])
def test_regating_old_json_uses_its_measured_pcb_section(regate, tmp_path):
    old = _legacy()
    report = regate(deepcopy(old), [])
    cli._write_checkup_report(tmp_path, report)
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    _scoped(report)
    for untouched in ("findings", "pcb_review", "drc", "source"):
        assert report[untouched] == old[untouched]
    board_clause, = [why for why in report["completion"]["verdictWhy"] if "Board-A" in why]
    assert "原理图" in board_clause and "PCB" not in board_clause  # no title-based attribution


def test_one_empty_schematic_board_does_not_claim_its_pcb_was_reviewed():
    report = _legacy()
    report["model"]["components"] = 4  # another schematic board is populated
    report["completion"]["coverage"]["modelEmpty"] = False
    report["architecture"] = {"totals": {"slots": 1, "filled": 1, "stale": 0}}
    report = cli._apply_warning_triage(report, [])
    board_clause, = [why for why in report["completion"]["verdictWhy"] if "Board-A" in why]
    assert "原理图" in board_clause and "PCB" not in board_clause
    assert report["completion"]["verdict"] == "complete-with-open-items"
    assert report["summary"]["exitCode"] == 0 and "模型为空" not in report["summary"]["conclusion"]


def test_cached_disclosure_without_board_evidence_is_not_proof():
    report = _legacy()
    report["completion"]["coverage"]["independentPcbChecks"] = True
    del report["pcb_review"]
    report = cli._apply_warning_triage(report, [])
    assert "independentPcbChecks" not in report["completion"]["coverage"]
    assert "整次审查没有输入" in report["summary"]["conclusion"]


@pytest.mark.parametrize(("view", "pcb"), [
    ("schematic", None),
    ("schematic", {"available": False, "boards": [{"components": 1, "checksRun": ["r"]}]}),
    ("schematic", {"available": True, "boards": []}),
    ("schematic", {"available": True, "boards": [{"components": 0, "checksRun": ["r"]}]}),
    ("schematic", {"available": True, "boards": [{"components": True, "checksRun": ["r"]}]}),
    ("schematic", {"available": True, "boards": [{"components": "2", "checksRun": ["r"]}]}),
    ("schematic", {"available": True, "boards": [{"components": 2, "checksRun": [" ", None]}]}),
    ("schematic", {"available": True, "boards": [{"components": 2, "checksRun": "r"}]}),
    ("schematic", {"available": True, "boards": [
        {"title": "same", "components": 1, "checksRun": []},
        {"title": "same", "components": 0, "checksRun": ["r"]},
    ]}),
    ("pcb", {"available": True, "boards": [{"components": 1, "checksRun": ["r"]}]}),
    (None, {"available": True, "boards": [{"components": 1, "checksRun": ["r"]}]}),
])
def test_missing_board_evidence_cannot_upgrade_a_legacy_report(view, pcb):
    report = _legacy()
    if view is None:
        del report["model"]["view"]
    else:
        report["model"]["view"] = view
    if pcb is None:
        del report["pcb_review"]
    else:
        report["pcb_review"] = pcb
    # Neither a host answer nor a nonempty findings array is PCB-runner evidence.
    report["drc"]["pcb"]["checked"] = True
    report = cli._apply_warning_triage(report, [])
    for text in ("；".join(report["completion"]["verdictWhy"]), report["summary"]["conclusion"]):
        assert "整次审查没有输入" in text and "独立 PCB 检查" not in text
    assert report["completion"]["verdict"] == "incomplete" and report["summary"]["exitCode"] == 3
