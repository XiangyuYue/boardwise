"""Offline integration of scope, questions, base verdict and safety evidence."""

import hashlib
import json

import pytest

from boardwise import cli
from boardwise.core.designintent import DesignIntent
from boardwise.core.model import BoardModel, BoardRef, Component
from boardwise.engines import checkup
from test_safety068_gap import _flat_board, _row


def test_selection_requires_an_unambiguous_unchanged_board():
    board = BoardModel(board=BoardRef(uuid="a", title="A"), components={"R1": Component("R1", "470")})
    intent, _ = checkup.update_selection_decision(
        DesignIntent(), board, project="p", part="R1", board="A", reason="核过选型",
        who="reviewer", when="2026-12-14", revoke=False,
    )
    rows = [{"designator": "R1", "boards": []}]

    def apply():
        return checkup.apply_selection_decisions(board, rows, intent, project="p", once=[], who="", when="")

    assert apply()[0] == []
    board.duplicate_designators = ["R1"]
    assert apply()[0] == rows and apply()[2][0]["state"] == "inactive"
    board.duplicate_designators = []
    board.board = BoardRef(uuid="b", title="A")
    assert apply()[0] == rows and apply()[2][0]["state"] == "changed"


def test_open_questions_track_manual_work_after_selection():
    report = {
        "intent": {"required": [{"object": "VCC", "label": "目标电压"}]},
        "needs_datasheet": [{"part": "R1", "pins": [1], "trigger": "marked", "reason": "复核功率"}],
        "warning_triage": [{"key": "overload", "verdict": ""}],
    }
    first = checkup.board_report_section(report)["questions"]
    assert [q["kind"] for q in first] == ["intent", "datasheet", "triage"]
    assert "引脚 1" in first[1]["target"] and "复核功率" in first[1]["request"]
    report["warning_triage"] = []
    assert checkup.board_report_section(report)["questions"] == first[:2]


@pytest.fixture()
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("BOARDWISE_RUST_REVIEW", "off")
    board = _flat_board(tmp_path)
    return ["checkup", "--file", str(board), "--out", str(tmp_path / "out")]


def _run(argv, tmp_path):
    assert cli.main(argv) == 3  # Deliberately incomplete schematic in this two-track fixture.
    folder = tmp_path / "out"
    report = json.loads((folder / "report.json").read_bytes())
    assert not report.get("renderErrors")
    assert report["conclusion"]["mayQuotePassed"] is False
    return report


def _plan(folder, enabled=True):
    plan = folder / "plan.json"
    plan.write_text(json.dumps({
        "schema": "boardwise.safetyPlan/1", "enabled": enabled,
        "items": [{"id": "G1", "risk": "隔离边界", "confirmed": True, "gap": _row(minimumMm=3)},
                  {"id": "T1", "risk": "耐压试验", "pending": "缺台架记录"}],
    }), encoding="utf-8")
    return ["--safety-plan", str(plan)]


def test_without_a_plan_do_not_claim_safety_coverage(project, tmp_path):
    report = _run(project, tmp_path)
    assert "safetyPlan" not in report
    assert "尚未检查" in report["board_report"]["frontPage"]["safety"]


def test_safety_follows_current_plan_and_preserves_base_checks(project, tmp_path):
    first = _run(project + _plan(tmp_path), tmp_path)
    assert "safetyPlan" in first
    plan = first["safetyPlan"]
    assert plan["archiveSha256"] == hashlib.sha256((tmp_path / "sample.epro2").read_bytes()).hexdigest()
    assert [item["status"] for item in plan["items"]] == ["fail", "pending"]
    assert plan["items"][0]["result"]["checks"][0]["distanceMm"] == 2.54
    for name in ("board-report.md", "report.md", "review-summary.md"):
        text = (tmp_path / "out" / name).read_text(encoding="utf-8")
        assert "2.54" in text and "耐压试验" in text
        if name != "review-summary.md":
            assert "未满足 1 项" in text and "整机试验" in text
            assert '(#review-safety)' in text and 'id="review-safety"' in text
            assert "A ↔ B 同层铜距 2.54 mm，计划下限 3 mm" in text.split("### 整板阅读顺序")[0]
    second = _run(project + _plan(tmp_path, False), tmp_path)
    assert second["findings"] == first["findings"] and first["findings"]
    assert second["board_report"]["verdict"] == first["board_report"]["verdict"]
    assert "关闭" in second["board_report"]["frontPage"]["safety"]
    assert all(row["status"] == "off" for row in second["safetyPlan"]["items"])
    summary = (tmp_path / "out/review-summary.md").read_text(encoding="utf-8")
    current, _, old = summary.partition("## 产品安规（历史记录，非本轮）")
    assert "关闭" in current and "2.54" not in current and "2.54" in old


def test_duplicate_safety_plan_is_refused_before_creating_artifacts(project, tmp_path):
    assert cli.main(project + _plan(tmp_path) * 2) == 2
    assert not (tmp_path / "out").exists()


def test_plan_cannot_be_the_current_report(project, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    target = out / "report.json"
    original = _plan(tmp_path)
    data = (tmp_path / "plan.json").read_bytes()
    target.write_bytes(data)
    assert cli.main(project + [original[0], str(target)]) == 2
    assert target.read_bytes() == data


def test_archive_change_after_safety_read_stops_publication(project, tmp_path, monkeypatch):
    from boardwise.engines import reviewsafety

    run = reviewsafety.run_safety_plan

    def change_after_read(source, plan):
        result = run(source, plan)
        with open(source, "ab") as stream:
            stream.write(b"changed")
        return result

    monkeypatch.setattr(reviewsafety, "run_safety_plan", change_after_read)
    assert cli.main(project + _plan(tmp_path)) == 2
    assert not (tmp_path / "out" / "report.json").exists()
