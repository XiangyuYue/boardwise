"""068B1: safety plan preview/execute, its JSON/markdown, and its summary seat."""

from __future__ import annotations

import hashlib
import json

import pytest

from boardwise import cli
from boardwise.engines import pcbreview
from boardwise.engines.checkup import CHAINS_KEY, SAFETY_DEFAULT, render_review_summary
from boardwise.engines.reviewfinalize import merge_review_summary, split_markdown_row

import test_537d_finalize_cli as fx
import test_safety068_gap as gap

HEADING = "## 产品安规（本轮）"
HISTORY = "## 产品安规（历史记录，非本轮）"
RISK = "旧风险：隔离边界铜距不足（上一轮手工结论）"


@pytest.fixture(autouse=True)
def _offline(tmp_path, monkeypatch):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("BOARDWISE_RUST_REVIEW", "off")


def _item(identifier="G1", risk="隔离边界铜距不足", **changes):
    item = {"id": identifier, "risk": risk, "confirmed": True, "gap": gap._row()}
    item.update(changes)
    return item


def _doc(*items, **changes):
    return {"schema": "boardwise.safetyPlan/1", "items": list(items), **changes}


def _plan(tmp_path, doc=None):
    path = tmp_path / "plan.json"
    doc = _doc() if doc is None else doc
    path.write_text(doc if isinstance(doc, str) else json.dumps(doc, ensure_ascii=False),
                    encoding="utf-8")
    return path


def _payload(code, *argv):
    actual, out, err = gap._run(*argv)
    payload = json.loads(out or "{}")
    assert out.strip() and actual == code, (actual, err, payload)
    return payload


def test_preview_without_a_file_is_three_and_measures_nothing(tmp_path):
    plan = _plan(tmp_path, _doc(
        _item(), {"id": "T1", "risk": "耐压", "pending": "需试验记录"}))
    payload = _payload(3, "--safety-plan", plan)
    assert (payload["schema"], payload["enabled"], payload["scope"], payload["phase"]) == (
        "boardwise.safetyPlanResult/1", True, "all", "preview")
    assert [(row["id"], row["risk"], row["status"]) for row in payload["items"]] == [
        ("G1", "隔离边界铜距不足", "planned"), ("T1", "耐压", "pending")]
    assert all("result" not in row for row in payload["items"])
    summary = payload["summaryMarkdown"]
    assert summary.splitlines()[0] == HEADING
    assert "G1" in summary and "隔离边界铜距不足" in summary and "2" in summary
    assert payload["planSha256"] == hashlib.sha256(plan.read_bytes()).hexdigest()
    assert payload["archiveSha256"] is None


def test_only_measures_selected_items_and_excludes_the_rest(tmp_path):
    board = gap._flat_board(tmp_path)
    plan = _plan(tmp_path, _doc(
        _item("G1", gap=gap._row(minimumMm=2)),
        _item("G2", "第二条铜距下限", gap=gap._row(minimumMm=3)), only=["G1"]))
    payload = _payload(0, board, "--safety-plan", plan)
    assert (payload["scope"], payload["phase"]) == ("selected", "executed")
    first, second = payload["items"]
    assert (first["id"], first["status"], second["id"], second["status"]) == (
        "G1", "pass", "G2", "excluded")
    assert first["result"]["schema"] == "boardwise.safetyGapResult/1"
    assert first["result"]["checks"][0]["distanceMm"] == 2.54
    assert "result" not in second  # measuring G2 at 3 mm would have failed
    summary = payload["summaryMarkdown"]
    assert summary.splitlines()[0] == HEADING and "2.54" in summary
    assert payload["planSha256"] == hashlib.sha256(plan.read_bytes()).hexdigest()
    assert payload["archiveSha256"] == hashlib.sha256(board.read_bytes()).hexdigest()
    assert "G2" in summary and "范围外" in summary


def test_a_shortfall_and_a_pending_item_report_both_and_exit_one(tmp_path):
    plan = _plan(tmp_path, _doc(
        _item("G2", "第二条铜距下限", gap=gap._row(minimumMm=3)),
        {"id": "T1", "risk": "耐压", "pending": "需试验记录"}))
    payload = _payload(1, gap._flat_board(tmp_path), "--safety-plan", plan)
    fail, pending = payload["items"]
    assert (fail["status"], pending["status"]) == ("fail", "pending")
    assert fail["result"]["summary"] == {"pass": 0, "fail": 1, "unknown": 0}
    summary = payload["summaryMarkdown"]
    assert "G2" in summary and "3" in summary and "2.54" in summary


def test_a_disabled_plan_never_reads_the_board(tmp_path):
    plan = _plan(tmp_path, _doc(_item(), enabled=False))
    payload = _payload(0, tmp_path / "absent.epro2", "--safety-plan", plan)
    assert (payload["enabled"], payload["scope"], payload["phase"]) == (False, "off", "off")
    assert [row["status"] for row in payload["items"]] == ["off"]
    assert "关闭" in payload["summaryMarkdown"] and payload["archiveSha256"] is None
    assert all("result" not in row for row in payload["items"])


@pytest.mark.parametrize("item", [
    {"id": "T1", "risk": "耐压", "pending": "需试验记录"},
    {"id": "G1", "risk": "隔离边界铜距不足", "confirmed": False, "gap": gap._row()},
])
def test_an_unconfirmed_or_pending_item_does_not_read_the_file(tmp_path, item):
    plan = _plan(tmp_path, _doc(item))
    payload = _payload(3, tmp_path / "absent.epro2", "--safety-plan", plan)
    assert payload["phase"] == "pending"
    [row] = payload["items"]
    assert row["status"] == "pending" and "result" not in row


def test_an_unknown_measurement_is_three_not_a_pass(tmp_path):
    plan = _plan(tmp_path, _doc(_item()))
    payload = _payload(3, gap._board(tmp_path), "--safety-plan", plan)
    [row] = payload["items"]
    assert row["status"] == "unknown"
    assert row["result"]["checks"][0]["status"] == "unknown"


def test_schema_alone_is_pending_not_a_pass(tmp_path):
    plan = _plan(tmp_path, {"schema": "boardwise.safetyPlan/1"})
    result = _payload(3, tmp_path / "absent.epro2", "--safety-plan", plan)
    assert result["enabled"] and result["phase"] == "pending"
    assert result["items"] == [] and result["summaryMarkdown"] == SAFETY_DEFAULT


def test_confirmed_items_share_one_read_without_measuring_other_items(tmp_path, monkeypatch):
    reads, screens = [], []
    read, screen = pcbreview.read_safety_board, pcbreview.screen_safety_gap

    def record_read(path):
        reads.append(path)
        return read(path)

    def record_screen(title, uuid, board, table):
        screens.append(table["minimumMm"])
        return screen(title, uuid, board, table)

    monkeypatch.setattr(pcbreview, "read_safety_board", record_read)
    monkeypatch.setattr(pcbreview, "screen_safety_gap", record_screen)
    plan = _plan(tmp_path, _doc(_item(), _item("G2", gap=gap._row(minimumMm=2.54)),
                               _item("G3", confirmed=False), _item("G4"), only=["G1", "G2", "G3"]))
    board = gap._flat_board(tmp_path)
    result = _payload(3, board, "--safety-plan", plan)
    assert len(reads) == 1 and screens == [2, 2.54]
    assert [i["status"] for i in result["items"]] == ["pass", "pass", "pending", "excluded"]


def test_plan_rejects_a_changed_archive_before_export(tmp_path, monkeypatch):
    read = pcbreview.read_safety_board

    def replace_archive(path):
        result = read(path)
        gap._flat_board(tmp_path, y=90)
        return result

    monkeypatch.setattr(pcbreview, "read_safety_board", replace_archive)
    target = tmp_path / "result.json"
    code, out, err = gap._run(gap._flat_board(tmp_path), "--safety-plan", _plan(tmp_path, _doc(_item())),
                              "--json", target)
    assert code == 2 and not out and "archive changed" in err and not target.exists()


def test_plan_validates_the_aggregate_pair_budget(tmp_path):
    first = _item(gap=gap._row(groupA=[f"A{i}" for i in range(64)],
                               groupB=[f"B{i}" for i in range(64)]))
    code, out, err = gap._run("--safety-plan", _plan(tmp_path, _doc(first, _item("G2"))))
    assert code == 2 and not out and "4096" in err


def test_markup_in_plan_values_cannot_start_another_section(tmp_path):
    plan = _plan(tmp_path, _doc(_item(risk="`\u2028## 4. 下一步\n" + HEADING)))
    text = _payload(3, "--safety-plan", plan)["summaryMarkdown"]
    assert [line.strip() for line in text.splitlines() if line.strip().startswith("## ")] == [HEADING]


@pytest.mark.parametrize("only", [[], ["MISSING"], ["G1", "G1"]])
def test_only_must_be_non_empty_known_and_unique(tmp_path, only):
    plan = _plan(tmp_path, _doc(_item(), only=only))
    code, out, err = gap._run("--safety-plan", plan)
    assert code == 2 and out == "" and err


@pytest.mark.parametrize("doc", [
    _doc(note="extra"),
    {"schema": "boardwise.safetyPlan/2", "items": []},
    {"schema": "boardwise.safetyPlan/1", "items": {}},
    _doc(enabled="false"),
    _doc(_item(), _item()),
    _doc({"id": "G1", "risk": "x", "confirmed": True}),
    _doc({"id": "G1", "confirmed": False}),
    _doc({"id": "G1", "risk": "x", "confirmed": True, "gap": gap._row(), "pending": "p"}),
    '{"schema":"boardwise.safetyPlan/1","schema":"boardwise.safetyPlan/1","items":[]}',
], ids=["extra", "schema", "items-shape", "boolean", "duplicate-id", "no-gap",
        "no-risk", "pending-and-gap", "duplicate-key"])
def test_plan_shape_is_enforced_as_an_input_refusal(tmp_path, doc):
    plan = _plan(tmp_path, doc)
    code, out, err = gap._run("--safety-plan", plan)
    assert code == 2 and out == "" and err


@pytest.mark.parametrize("kind", ["gap", "view", "md", "finalize"])
def test_plan_is_refused_beside_any_other_review_route(tmp_path, kind):
    plan = _plan(tmp_path)
    board, md, outdir = gap._flat_board(tmp_path), tmp_path / "r.md", tmp_path / "d"
    if kind == "gap":
        argv = [board, "--safety-gap", gap._table(tmp_path), "--safety-plan", plan]
    elif kind == "view":
        argv = [board, "--view", "pcb", "--safety-plan", plan]
    elif kind == "md":
        argv = [board, "--md", md, "--safety-plan", plan]
    else:
        argv = ["finalize", "--out", outdir, "--safety-plan", plan]
    code, out, err = gap._run(*argv)
    assert code == 2 and out == "" and "--safety-plan" in err
    assert not md.exists() and not outdir.exists()


def _with_safety(text):
    block = HEADING + "\n\n- " + RISK + "：实测 2.54 mm，要求 2 mm。\n"
    start = text.find(HEADING)
    return (text if start < 0 else text[:start]).rstrip() + "\n\n" + block


def test_appending_to_a_default_cannot_leave_an_old_reading_current():
    report = {"findings": [], CHAINS_KEY: []}
    text = render_review_summary(report, [])
    assert text.endswith(SAFETY_DEFAULT) and text.count(HEADING) == 1
    old = text + "\n" + HEADING + "\n\nG1: 2.54 mm.\n"
    merged = merge_review_summary(old, report, report, [])
    assert merged.count(HEADING) == 1 and merged.count(HISTORY) == 1
    assert HISTORY + "\n\nG1: 2.54 mm." in merged
    assert merge_review_summary(merged, report, report, []) == merged


def test_duplicate_blocks_preserve_crlf_manual_sections_and_existing_history():
    report = {"findings": [], CHAINS_KEY: []}
    original = render_review_summary(report, [])
    extra = ("\nA: 2.54 mm\n\n## 手工注记\n\n保留空格   \n\n" + SAFETY_DEFAULT
             + "\n" + HEADING + "\n\nB: 1.22 mm\n\n" + HISTORY + "\n\n早期测量\n")
    merged = merge_review_summary((original + extra).replace("\n", "\r\n"), report, report, [])
    assert merged.count(HEADING) == 1 and merged.count(HISTORY) == 3
    assert "\n" not in merged.replace("\r\n", "")
    current = merged.split(HEADING, 1)[1].split(HISTORY, 1)[0]
    assert (HEADING + current).replace("\r\n", "\n").strip() == SAFETY_DEFAULT.strip()
    assert merged.count("A: 2.54 mm") == merged.count("B: 1.22 mm") == 1
    assert "A: 2.54 mm\r\n\r\n## 手工注记\r\n\r\n保留空格   \r\n\r\n" + HISTORY in merged
    assert merged.endswith(HISTORY + "\r\n\r\n早期测量\r\n")
    assert merge_review_summary(merged, report, report, []) == merged


def test_safety_text_cannot_fill_in_for_engineering_next_steps(tmp_path):
    out, _ = fx._make_review(tmp_path)
    path = out / "review-summary.md"
    text = _with_safety(path.read_text(encoding="utf-8"))
    assert fx.fx.NEXT_STEPS in text
    path.write_text(text.replace(fx.fx.NEXT_STEPS, ""), encoding="utf-8")
    assert cli.main(["review", "finalize", "--out", str(out)]) != 0


def test_merge_renames_the_old_current_section_and_restores_defaults(tmp_path):
    out, written = fx._make_review(tmp_path)
    chains = written[CHAINS_KEY]
    text = _with_safety((out / "review-summary.md").read_text(encoding="utf-8"))
    text = text.replace(fx.fx.ADVICE, r"核对 A\|B 的间距。", 1)
    merged = merge_review_summary(text, written, written, chains)
    first = next(line for line in merged.splitlines() if line.startswith("| 0 |"))
    cells = [cell.strip() for cell in split_markdown_row(first)]
    assert len(cells) == 7 and cells[4] == chains[0]["problem"] and "|" in cells[4]
    assert cells[6] == "核对 A|B 的间距。"
    assert merged.count(HEADING) == 1 and merged.count(HISTORY) == 1
    current, history = merged.split(HEADING, 1)[1].split(HISTORY, 1)
    for phrase in ("默认开启", "待指定依据", "尚未检查"):
        assert phrase in current
    assert RISK not in current and "2.54" not in current
    assert RISK in history
    assert merge_review_summary(merged, written, written, chains) == merged

    (out / "review-summary.md").write_text(merged, encoding="utf-8")
    assert cli.main(["review", "finalize", "--out", str(out)]) == 0
    after = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert after["conclusion"] == written["conclusion"]
    synced = (out / "review-summary.md").read_text(encoding="utf-8")
    assert synced.count(HEADING) == 1 and synced.count(HISTORY) == 1


def test_an_old_summary_without_a_safety_section_still_finalizes(tmp_path):
    out, written = fx._make_review(tmp_path)
    text = (out / "review-summary.md").read_text(encoding="utf-8")
    start = text.find(HEADING)
    if start >= 0:
        (out / "review-summary.md").write_text(text[:start].rstrip() + "\n", encoding="utf-8")
    assert cli.main(["review", "finalize", "--out", str(out)]) == 0
    after = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert after["conclusion"] == written["conclusion"]
