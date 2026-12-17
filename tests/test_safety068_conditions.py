"""068C3: only a selected candidate's own condition asks for product facts."""

from __future__ import annotations

import json
import re

import pytest

from boardwise.engines import pcbreview

import test_safety068_gap as gap
from test_safety068_source import (
    _confirmed, _file, _item, _payload, _preview, _refused, _selection, _text,
)

FOUR = "工作电压 ≤ 250 V，污染等级 2，基本绝缘，海拔 ≤ 2000 m"
LIVE = {"workingVoltageV": 230, "pollutionDegree": 3, "insulationType": "加强绝缘",
        "altitudeM": 3500}
ORDER = ["workingVoltageV", "pollutionDegree", "insulationType", "altitudeM"]
WORDS = {"workingVoltageV": ("工作电压",), "pollutionDegree": ("污染",),
         "insulationType": ("绝缘",), "altitudeM": ("海拔",)}
UNITS = {"workingVoltageV": ("V", "伏"), "altitudeM": ("m", "米")}


def _clause(condition=FOUR, clause="7.2", limit="同层铜间距 ≥ 2.54 mm"):
    return f"{clause} [{condition}] {limit}\n"


def _asked(payload):
    assert "questions" in payload, payload["schema"]
    return [(question["id"], question["field"]) for question in payload["questions"]]


def _actual_values(text):
    """The live values with their Chinese labels and units, not the source limits."""
    return (re.search(r"工作电压[^。\n]{0,12}230\s*V", text)
            and re.search(r"污染(?:等级|度)?\s*[:：=]?\s*3", text)
            and "加强绝缘" in text
            and re.search(r"海拔[^。\n]{0,12}3500\s*m", text))


def test_scan_asks_the_four_dimensions_per_candidate_and_dedupes(tmp_path):
    chinese = _clause("海拔 ≤ 2000 m、污染度 PD2、加强绝缘、工作电压 ≤ 250 V、"
                      "working voltage ≤ 250 V")
    english = ("7.3 [working voltage 250 V, pollution degree 2, basic insulation, "
               "altitude 2000 m] same-layer copper gap >= 3 mm\n")
    payload = _payload(3, "--safety-source", _text(tmp_path, chinese + english))
    assert payload["schema"] == "boardwise.safetySource/1"
    assert [candidate["condition"] for candidate in payload["candidates"]] == [
        "海拔 ≤ 2000 m、污染度 PD2、加强绝缘、工作电压 ≤ 250 V、working voltage ≤ 250 V",
        "working voltage 250 V, pollution degree 2, basic insulation, altitude 2000 m"]
    assert set(payload["candidates"][0]) == {
        "id", "page", "line", "quote", "clause", "condition", "minimumMm", "unit"}
    # Each dimension is asked once in a fixed order, even when the text repeats it.
    assert _asked(payload) == [(identifier, field) for identifier in ("P1L1", "P1L2")
                               for field in ORDER]
    for question in payload["questions"]:
        assert all(word in question["prompt"] for word in WORDS[question["field"]])
        if question["field"] in UNITS:
            assert any(unit in question["prompt"] for unit in UNITS[question["field"]])
        assert re.search(r"[\u4e00-\u9fff]", question["prompt"])


def test_a_source_without_dimensions_keeps_the_old_contract(tmp_path):
    doc = _text(tmp_path)
    scan = _payload(3, "--safety-source", doc)
    assert set(scan) == {"schema", "fileName", "sourceSha256", "candidates", "unresolved",
                         "possibleConflicts", "notice"}
    proposal = _payload(3, "--safety-source", doc, "--safety-plan",
                        _file(tmp_path, _selection(doc)))
    assert proposal["schema"] == "boardwise.safetyProposal/1"
    assert "questions" not in proposal
    assert set(proposal["items"][0]) == {
        "id", "risk", "appliesWhen", "groupA", "groupB", "evidence"}


def test_applies_when_text_does_not_create_a_requirement(tmp_path):
    doc = _text(tmp_path)
    choice = _selection(doc, _item(
        "P1L1", appliesWhen="工作电压 250 V、污染等级 2、基本绝缘、海拔 2000 m"))
    payload = _payload(3, "--safety-source", doc, "--safety-plan", _file(tmp_path, choice))
    assert payload["schema"] == "boardwise.safetyProposal/1"
    assert payload["items"][0]["appliesWhen"].startswith("工作电压 250 V")
    assert "conditions" not in payload["items"][0] and "questions" not in payload


@pytest.mark.parametrize("extra", [{}, {"conditions": {}}])
def test_source_and_applies_when_cannot_answer_a_condition(tmp_path, extra):
    doc = _text(tmp_path, _clause())
    choice = _selection(doc, _item("P1L1", appliesWhen=FOUR, **extra))
    pending = _preview(doc, choice, tmp_path)
    assert pending["schema"] == "boardwise.safetyQuestions/1"
    assert _asked(pending) == [("P1L1", field) for field in ORDER]
    assert not pending["items"][0].get("conditions")
    assert "selectionSha256" not in pending and "planSha256" not in pending


@pytest.mark.parametrize("extra", [{"conditions": {"workingVoltageV": 230}}, {"groupB": ["A"]}])
def test_missing_first_item_does_not_mask_a_bad_second_item(tmp_path, extra):
    doc = _text(tmp_path, _clause() + _clause("海拔 2000 m", "7.3"))
    choice = _selection(doc, _item("P1L1"), _item("P1L2", **extra))
    _refused(gap._run("--safety-source", doc, "--safety-plan", _file(tmp_path, choice)))


def test_withstand_and_bare_insulation_are_not_questions(tmp_path):
    doc = _text(tmp_path, _clause("耐压试验 1500 VAC、常温、型号 PD20、PD2A")
                + _clause("绝缘耐压 3000 V、常温", "7.3", "同层铜间距 ≥ 3 mm"))
    scan = _payload(3, "--safety-source", doc)
    assert not scan.get("questions")
    choice = _selection(doc, _item("P1L1"), _item("P1L2"))
    proposal = _payload(3, "--safety-source", doc, "--safety-plan", _file(tmp_path, choice))
    assert proposal["schema"] == "boardwise.safetyProposal/1"
    assert all("conditions" not in item for item in proposal["items"])


def test_only_selected_unanswered_items_are_asked_and_answers_survive(tmp_path):
    doc = _text(tmp_path, _clause("工作电压 ≤ 250 V") + _clause("污染等级 2", "7.3")
                + _clause("常温", "7.4", "同层铜间距 ≥ 4 mm"))
    choice = _selection(doc,
                        _item("P1L1", appliesWhen="常温", conditions={"workingVoltageV": 230}),
                        _item("P1L2", appliesWhen="常温"))
    pending = _payload(3, "--safety-source", doc,
                       "--safety-plan", _file(tmp_path, choice))
    assert pending["schema"] == "boardwise.safetyQuestions/1"
    assert _asked(pending) == [("P1L2", "pollutionDegree")]
    first, second = pending["items"]
    assert first["conditions"] == {"workingVoltageV": 230}
    assert first["evidence"]["quote"] == "7.2 [工作电压 ≤ 250 V] 同层铜间距 ≥ 2.54 mm"
    assert "conditions" not in second and second["evidence"]["id"] == "P1L2"
    assert [entry["id"] for entry in pending["excluded"]] == ["P1L3"]
    assert pending["unresolved"] == [] and pending["possibleConflicts"] == []
    assert "selectionSha256" not in pending and "planSha256" not in pending
    assert "summaryMarkdown" not in pending


def test_missing_answers_block_a_board_or_confirmation_before_reading(tmp_path, monkeypatch):
    doc = _text(tmp_path, _clause(FOUR))
    board = gap._flat_board(tmp_path)

    def no_read(*_args, **_changes):
        raise AssertionError("the board was read before the omitted condition was asked")

    monkeypatch.setattr(pcbreview, "read_safety_board", no_read)
    base = _selection(doc, _item("P1L1", conditions={"workingVoltageV": 230}))
    pending = _file(tmp_path, base, "pending.json")
    assert _payload(3, "--safety-source", doc, "--safety-plan",
                    pending)["schema"] == "boardwise.safetyQuestions/1"
    _refused(gap._run(board, "--safety-source", doc, "--safety-plan", pending))
    # A self-written confirmation must not stand in for the missing answers.
    stale = _file(tmp_path, {**base, "confirmation": {
        "sha256": "0" * 64, "record": "人工确认（无指纹）"}}, "stale.json")
    _refused(gap._run("--safety-source", doc, "--safety-plan", stale))
    _refused(gap._run(board, "--safety-source", doc, "--safety-plan", stale))


def test_confirmed_live_values_reach_preview_and_measurement(tmp_path):
    doc = _text(tmp_path, _clause(FOUR))
    choice = _selection(doc, _item("P1L1", appliesWhen="A、B 两网之间", conditions=LIVE))
    proposal = _preview(doc, choice, tmp_path)
    [proposed] = proposal["items"]
    assert proposed["conditions"] == LIVE
    confirmed = _file(tmp_path, _confirmed(choice, proposal), "confirmed.json")
    preview = _payload(3, "--safety-source", doc, "--safety-plan", confirmed)
    assert preview["phase"] == "preview"
    [item] = preview["items"]
    condition = item["evidence"]["condition"]
    assert item["conditions"] == LIVE
    for text in (item["gap"]["source"], preview["summaryMarkdown"]):
        assert condition in text and re.search("实况|实际", text) and _actual_values(text)
    assert preview["selectionSha256"] == proposal["selectionSha256"]
    result = _payload(0, gap._flat_board(tmp_path), "--safety-source", doc,
                      "--safety-plan", confirmed)
    assert result["phase"] == "executed" and result["planSha256"]
    [executed] = result["items"]
    assert executed["status"] == "pass" and executed["conditions"] == LIVE
    assert executed["gap"]["source"] == item["gap"]["source"]
    assert result["selectionSha256"] == proposal["selectionSha256"]
    for text in (executed["gap"]["source"], result["summaryMarkdown"]):
        assert condition in text and re.search("实况|实际", text) and _actual_values(text)


def test_changing_an_answer_needs_a_new_preview_and_confirmation(tmp_path):
    doc = _text(tmp_path, _clause("海拔 ≤ 2000 m"))
    original = _selection(doc, _item("P1L1", conditions={"altitudeM": 1500}))
    first = _preview(doc, original, tmp_path)
    baseline = _preview(doc, _confirmed(original, first), tmp_path, "original.json")
    changed = _selection(doc, _item("P1L1", conditions={"altitudeM": 3500}))
    stale = _file(tmp_path, _confirmed(changed, first), "stale.json")
    _refused(gap._run("--safety-source", doc, "--safety-plan", stale))
    _refused(gap._run(gap._flat_board(tmp_path), "--safety-source", doc, "--safety-plan", stale))
    second = _preview(doc, changed, tmp_path, "second.json")
    assert second["selectionSha256"] != first["selectionSha256"]
    fresh = _file(tmp_path, _confirmed(changed, second), "fresh.json")
    updated = _payload(3, "--safety-source", doc, "--safety-plan", fresh)
    assert updated["phase"] == "preview"
    assert updated["planSha256"] != baseline["planSha256"]


def _with(**changes):
    return {**LIVE, **changes}


_BAD_CONDITIONS = [
    ("null-object", None),
    ("array", []),
    ("voltage-bool", _with(workingVoltageV=True)),
    ("voltage-zero", _with(workingVoltageV=0)),
    ("voltage-negative", _with(workingVoltageV=-1)),
    ("voltage-string", _with(workingVoltageV="230")),
    ("pollution-zero", _with(pollutionDegree=0)),
    ("pollution-five", _with(pollutionDegree=5)),
    ("pollution-fraction", _with(pollutionDegree=2.5)),
    ("pollution-bool", _with(pollutionDegree=True)),
    ("insulation-unknown", _with(insulationType="未知")),
    ("insulation-blank", _with(insulationType=" ")),
    ("altitude-null", _with(altitudeM=None)),
    ("altitude-bool", _with(altitudeM=False)),
    ("altitude-string", _with(altitudeM="2000")),
    ("extra-key", {**LIVE, "note": "x"}),
]


@pytest.mark.parametrize("conditions", [value for _, value in _BAD_CONDITIONS],
                         ids=[name for name, _ in _BAD_CONDITIONS])
def test_invalid_or_extra_condition_values_are_refused(tmp_path, conditions):
    doc = _text(tmp_path, _clause(FOUR))
    choice = _selection(doc, _item("P1L1", conditions=conditions))
    _refused(gap._run("--safety-source", doc, "--safety-plan", _file(tmp_path, choice)))


@pytest.mark.parametrize("raw_value", ['1e999', '230, "workingVoltageV": 231'])
def test_infinite_or_duplicate_condition_values_are_refused(tmp_path, raw_value):
    doc = _text(tmp_path, _clause(FOUR))
    raw = json.dumps(_selection(doc, _item("P1L1", conditions=LIVE)), ensure_ascii=False)
    raw = raw.replace('"workingVoltageV": 230', '"workingVoltageV": ' + raw_value)
    assert raw_value in raw
    _refused(gap._run("--safety-source", doc, "--safety-plan", _file(tmp_path, raw)))


@pytest.mark.parametrize("altitude,insulation", [
    (0, "reinforced insulation"), (-10.5, "加强"), (0, "reinforced"), (1500, "基本绝缘"),
])
def test_finite_altitude_and_insulation_names_are_valid(tmp_path, altitude, insulation):
    doc = _text(tmp_path, _clause("海拔 ≤ 2000 m，加强绝缘"))
    conditions = {"altitudeM": altitude, "insulationType": insulation}
    payload = _payload(3, "--safety-source", doc, "--safety-plan", _file(
        tmp_path, _selection(doc, _item("P1L1", conditions=conditions))))
    assert payload["schema"] == "boardwise.safetyProposal/1"
    assert payload["items"][0]["conditions"] == conditions


def test_paired_clauses_ask_independently_in_selection_order(tmp_path):
    doc = _text(tmp_path, _clause("operating voltage 250 V, PD2, insulation type")
                + _clause("PD2，绝缘类型", "7.3"))
    choice = _selection(doc, _item("P1L2", conditions={"pollutionDegree": 2}), _item("P1L1"))
    assert _asked(_preview(doc, choice, tmp_path)) == [
        ("P1L2", "insulationType"), ("P1L1", "workingVoltageV"),
        ("P1L1", "pollutionDegree"), ("P1L1", "insulationType")]


def test_a_matrix_asks_only_the_dimension_of_its_own_column(tmp_path):
    table = ("条款,项目,判据,单位,工况:工作电压 250 V,工况:污染等级 2\n"
             "7.2,同层铜间距,≥,mm,2.54,3\n")
    doc = _text(tmp_path, table, "matrix.csv")
    payload = _payload(3, "--safety-source", doc)
    assert [(candidate["id"], candidate["condition"])
            for candidate in payload["candidates"]] == [
        ("P1L2C5", "工作电压 250 V"), ("P1L2C6", "污染等级 2")]
    assert _asked(payload) == [("P1L2C5", "workingVoltageV"), ("P1L2C6", "pollutionDegree")]
    answered = _selection(doc, _item("P1L2C5", conditions={"workingVoltageV": 230}),
                          _item("P1L2C6"))
    pending = _payload(3, "--safety-source", doc, "--safety-plan",
                       _file(tmp_path, answered))
    assert _asked(pending) == [("P1L2C6", "pollutionDegree")]


def test_an_inherited_condition_asks_for_its_own_item(tmp_path):
    table = ("| 条款 | 工况 | 项目 | 判据 | 限值 | 单位 |\n"
             "| --- | --- | --- | --- | --- | --- |\n"
             "| 7.2 | 工作电压 250 V | 同层铜间距 | ≥ | 2.54 | mm |\n"
             "| 7.3 | 同上 | 同层铜间距 | ≥ | 3 | mm |\n")
    payload = _payload(3, "--safety-source", _text(tmp_path, table))
    assert [(candidate["id"], candidate["condition"])
            for candidate in payload["candidates"]] == [
        ("P1L3", "工作电压 250 V"), ("P1L4", "工作电压 250 V")]
    assert _asked(payload) == [("P1L3", "workingVoltageV"), ("P1L4", "workingVoltageV")]
