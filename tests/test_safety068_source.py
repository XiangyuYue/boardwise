"""068C1: a local safety source, its candidates, and the confirmed selection."""

from __future__ import annotations

import hashlib
import json

import pytest

from boardwise import cli

import test_safety068_gap as gap

CLAUSE = "7.2 [常温] 同层铜间距 ≥ 2.54 mm"
NOTES = "内部备注"
DOCUMENT = "企业安规表"
REVISION = "v1.0"
CONDITION = "常温"
APPLIES = "常温、同层、污染等级 2、仅样品 A"
RECORD = "2026-12-13 用户确认：按原件第 7.2 条、常温工况执行"
PAGE1 = "<<<page 1>>>\n\n"
PAGE2 = "<<<page 2>>>\n" + CLAUSE + "\n"


@pytest.fixture(autouse=True)
def _offline(tmp_path, monkeypatch):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("BOARDWISE_RUST_REVIEW", "off")


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _text(tmp_path, text=CLAUSE + "\n", name="standard.txt"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def _pdf(tmp_path, monkeypatch, text=None):
    path = tmp_path / "standard.pdf"
    path.write_bytes(b"%PDF-1.7\n%stub\n")
    value = PAGE1 + PAGE2 if text is None else text
    monkeypatch.setattr(cli, "_pdf_text", lambda _path: (value, "stub"))
    return path


def _item(identifier="P2L1", **changes):
    item = {"id": identifier, "risk": "隔离边界同层铜距不足", "appliesWhen": APPLIES,
            "groupA": ["A"], "groupB": ["B"]}
    item.update(changes)
    return item


def _default_item(source, **changes):
    return _item("P2L1" if source.suffix == ".pdf" else "P1L1", **changes)


def _selection(source, *items, **changes):
    return {"schema": "boardwise.safetySelection/1", "sourceSha256": _sha(source),
            "document": DOCUMENT, "revision": REVISION,
            "items": list(items) or [_default_item(source)],
            **changes}


def _file(tmp_path, document, name="selection.json"):
    path = tmp_path / name
    text = document if isinstance(document, str) else json.dumps(document, ensure_ascii=False)
    path.write_text(text, encoding="utf-8")
    return path


def _confirmed(selection, preview):
    return {**selection,
            "confirmation": {"sha256": preview["selectionSha256"], "record": RECORD}}


def _payload(code, *argv):
    actual, out, err = gap._run(*argv)
    payload = json.loads(out or "{}")
    assert out.strip() and actual == code, (actual, err, payload)
    return payload


def _preview(doc, selection, tmp_path, name="selection.json"):
    return _payload(3, "--safety-source", doc, "--safety-plan", _file(tmp_path, selection, name))


def _refused(result):
    code, out, err = result
    assert code == 2 and out == "" and err


def test_a_text_source_reports_one_candidate_and_the_raw_file_sha(tmp_path):
    doc = _text(tmp_path)
    payload = _payload(3, "--safety-source", doc)
    assert payload["schema"] == "boardwise.safetySource/1"
    assert payload["sourceSha256"] == _sha(doc) and payload["fileName"] == doc.name
    assert payload["candidates"] == [{
        "id": "P1L1", "page": 1, "line": 1, "quote": CLAUSE,
        "clause": "7.2", "condition": CONDITION, "minimumMm": 2.54, "unit": "mm"}]
    assert payload["unresolved"] == []


def test_only_the_documented_csv_columns_are_recognised(tmp_path):
    csv = "clause,condition,metric,operator,value,unit\n7.2,常温,同层铜间距,>=,2.54,mm\n"
    [candidate] = _payload(3, "--safety-source", _text(tmp_path, csv, "standard.csv"))["candidates"]
    assert (candidate["clause"], candidate["condition"], candidate["minimumMm"],
            candidate["unit"]) == ("7.2", CONDITION, 2.54, "mm")
    assert "同层铜间距" in candidate["quote"] and candidate["page"] == 1


def test_pdf_pages_are_one_based_and_an_empty_page_stays_visible(tmp_path, monkeypatch):
    doc = _pdf(tmp_path, monkeypatch)
    payload = _payload(3, "--safety-source", doc)
    [candidate] = payload["candidates"]
    assert (candidate["id"], candidate["page"], candidate["line"], candidate["quote"]) == (
        "P2L1", 2, 1, CLAUSE)
    assert payload["sourceSha256"] == _sha(doc)
    [blank] = payload["unresolved"]
    assert blank["page"] == 1 and blank["reason"]


def test_creepage_ambiguity_foreign_units_and_lab_tests_are_not_candidates(tmp_path):
    lines = [CLAUSE, "7.3 [常温] 爬电距离 ≥ 5 mm", "7.4 [常温] 同层铜间距 ≥ 2.5~3 mm",
             "7.5 [常温] 同层铜间距 ≥ 100 mil", "7.6 [常温] 耐压试验 1500 VAC",
             "7.7 同层铜间距 ≥ 2.54 mm", "7.8 [常温] 同层铜间距 ≥ 2.54 MM",
             "7.9 [\ufffd] 同层铜间距 ≥ 2.54 mm", "7.10，同层铜间距≥2.54 mm",
             "7.11 [常温] 同层铜间距 ≥ 2.5400000000000001 mm"]
    payload = _payload(3, "--safety-source", _text(tmp_path, "\n".join(lines) + "\n"))
    assert [candidate["quote"] for candidate in payload["candidates"]] == [CLAUSE]
    assert [entry["quote"] for entry in payload["unresolved"]] == lines[1:]


@pytest.mark.parametrize("route", ["board", "view", "md", "gap", "finalize", "v1-plan"])
def test_the_source_alone_refuses_a_board_and_every_other_route(tmp_path, route):
    doc = _text(tmp_path)
    board, md, outdir = gap._flat_board(tmp_path), tmp_path / "r.md", tmp_path / "d"
    table = gap._table(tmp_path)
    plan = _file(tmp_path, {"schema": "boardwise.safetyPlan/1", "items": [
        {"id": "G1", "risk": "x", "confirmed": True, "gap": gap._row()}]}, "v1.json")
    routes = {
        "board": [board, "--safety-source", doc],
        "view": ["--safety-source", doc, "--view", "pcb"],
        "md": ["--safety-source", doc, "--md", md],
        "gap": ["--safety-source", doc, "--safety-gap", table],
        "finalize": ["finalize", "--out", outdir, "--safety-source", doc],
        "v1-plan": ["--safety-source", doc, "--safety-plan", plan],
    }
    _refused(gap._run(*routes[route]))
    assert not md.exists() and not outdir.exists()


def test_an_unconfirmed_selection_is_a_non_executable_proposal(tmp_path):
    doc = _text(tmp_path)
    payload = _payload(3, "--safety-source", doc,
                       "--safety-plan", _file(tmp_path, _selection(doc)))
    assert payload["schema"] == "boardwise.safetyProposal/1"
    digest = payload["selectionSha256"]
    assert isinstance(digest, str) and len(digest) == 64 and digest == digest.lower()
    assert payload["sourceSha256"] == _sha(doc) and payload["revision"] == REVISION
    [item] = payload["items"]
    assert item["evidence"]["quote"] == CLAUSE
    assert item["groupA"] == ["A"] and item["groupB"] == ["B"]
    assert "result" not in item and "gap" not in item and "planSha256" not in payload
    _refused(gap._run("--safety-plan", _file(tmp_path, _selection(doc))))


def test_conflicting_limits_stay_visible_without_changing_the_choice(tmp_path):
    doc = _text(tmp_path, CLAUSE + "\n7.3 [常温] 同层铜间距 ≥ 3 mm\n7.4 [高温] 同层铜间距 ≥ 4 mm")
    choice = _selection(doc, _item("P1L2"))
    proposal = _preview(doc, choice, tmp_path)
    assert proposal["possibleConflicts"] == [{"condition": CONDITION, "limits": {"P1L1": 2.54, "P1L2": 3}}]
    confirmed = _file(tmp_path, _confirmed(choice, proposal), "confirmed.json")
    preview = _payload(3, "--safety-source", doc, "--safety-plan", confirmed)
    assert preview["phase"] == "preview" and preview["archiveSha256"] is None
    result = _payload(1, gap._flat_board(tmp_path), "--safety-source", doc, "--safety-plan", confirmed)
    assert preview["planSha256"] == result["planSha256"]
    [item] = result["items"]
    assert item["id"] == "P1L2" and item["status"] == "fail" and item["gap"]["minimumMm"] == 3
    assert [row["id"] for row in result["excluded"]] == ["P1L1", "P1L3"]
    assert result["possibleConflicts"] == proposal["possibleConflicts"]
    assert "P1L1: 2.54 mm" in result["summaryMarkdown"] and "P1L2: 3.0 mm" in result["summaryMarkdown"]


def test_pdf_text_cannot_retarget_an_existing_id_under_the_same_hash(tmp_path, monkeypatch):
    source = _pdf(tmp_path, monkeypatch)
    choice = _selection(source)
    confirmed = _file(tmp_path, _confirmed(choice, _preview(source, choice, tmp_path)), "approved.json")
    monkeypatch.setattr(cli, "_pdf_text", lambda _: (PAGE1 + PAGE2.replace("2.54", "3.1"), "other"))
    _refused(gap._run(gap._flat_board(tmp_path), "--safety-source", source, "--safety-plan", confirmed))


def test_blank_confirmation_record_is_not_approval(tmp_path):
    source = _text(tmp_path)
    choice = _selection(source)
    confirmed = _confirmed(choice, _preview(source, choice, tmp_path))
    confirmed["confirmation"]["record"] = "  "
    _refused(gap._run(gap._flat_board(tmp_path), "--safety-source", source,
                      "--safety-plan", _file(tmp_path, confirmed)))


def test_an_unconfirmed_selection_refuses_a_board(tmp_path):
    doc = _text(tmp_path)
    _refused(gap._run(gap._flat_board(tmp_path), "--safety-source", doc,
                      "--safety-plan", _file(tmp_path, _selection(doc))))


_BAD_SELECTIONS = [
    ("missing-source", lambda doc, other: {k: v for k, v in _selection(doc).items()
                                           if k != "sourceSha256"}),
    ("mixed-source", lambda doc, other: _selection(other)),
    ("extra-key", lambda doc, other: _selection(doc, note="x")),
    ("wrong-schema", lambda doc, other: _selection(doc, schema="boardwise.safetySelection/2")),
    ("duplicate-id", lambda doc, other: _selection(doc, _default_item(doc), _default_item(doc))),
    ("unknown-id", lambda doc, other: _selection(doc, _item("P9L9"))),
    ("extra-minimum", lambda doc, other: _selection(doc, _default_item(doc, minimumMm=2))),
    ("extra-item-key", lambda doc, other: _selection(doc, _default_item(doc, metric="同层铜间距"))),
    ("blank-applies", lambda doc, other: _selection(doc, _default_item(doc, appliesWhen="  "))),
    ("empty-group", lambda doc, other: _selection(doc, _default_item(doc, groupA=[]))),
    ("duplicate-net", lambda doc, other: _selection(doc, _default_item(doc, groupA=["A", "A"]))),
    ("overlap", lambda doc, other: _selection(doc, _default_item(doc, groupB=["A"]))),
]


@pytest.mark.parametrize("build", [build for _, build in _BAD_SELECTIONS],
                         ids=[name for name, _ in _BAD_SELECTIONS])
def test_a_bad_selection_is_refused_before_any_proposal(tmp_path, build):
    doc = _text(tmp_path)
    other = _text(tmp_path, "7.1 [常温] 同层铜间距 ≥ 2 mm\n", "other.txt")
    _refused(gap._run("--safety-source", doc,
                      "--safety-plan", _file(tmp_path, build(doc, other))))


def test_a_duplicate_key_in_the_selection_is_refused(tmp_path):
    doc = _text(tmp_path)
    valid = json.dumps(_selection(doc), ensure_ascii=False)
    raw = valid.replace('"revision":', '"revision": "v1.0", "revision":', 1)
    assert raw.count('"revision"') == 2
    _refused(gap._run("--safety-source", doc, "--safety-plan", _file(tmp_path, raw)))


def test_a_confirmed_selection_measures_the_documented_clause(tmp_path, monkeypatch):
    doc = _pdf(tmp_path, monkeypatch)
    board = gap._flat_board(tmp_path)
    selection = _selection(doc)
    preview = _preview(doc, selection, tmp_path)
    confirmed = _file(tmp_path, _confirmed(selection, preview), "confirmed.json")
    payload = _payload(0, board, "--safety-source", doc, "--safety-plan", confirmed)
    assert payload["schema"] == "boardwise.safetyPlanResult/1"
    [item] = payload["items"]
    assert (item["id"], item["status"]) == ("P2L1", "pass")
    result = item["result"]
    assert result["schema"] == "boardwise.safetyGapResult/1"
    check = result["checks"][0]
    assert (check["status"], check["distanceMil"], check["distanceMm"]) == ("pass", 100, 2.54)
    summary = payload["summaryMarkdown"]
    assert REVISION in summary and CONDITION in summary and "仅样品 A" in summary
    assert RECORD in json.dumps(payload, ensure_ascii=False)


def test_a_gap_below_the_documented_limit_exits_one(tmp_path, monkeypatch):
    doc = _pdf(tmp_path, monkeypatch)
    board = gap._flat_board(tmp_path, y=90)
    selection = _selection(doc)
    preview = _preview(doc, selection, tmp_path)
    confirmed = _file(tmp_path, _confirmed(selection, preview), "confirmed.json")
    payload = _payload(1, board, "--safety-source", doc, "--safety-plan", confirmed)
    [item] = payload["items"]
    assert item["status"] == "fail"
    check = item["result"]["checks"][0]
    assert (check["status"], check["distanceMil"]) == ("fail", 80)
    assert check["distanceMm"] == pytest.approx(2.032)


@pytest.mark.parametrize("change", [{"groupB": ["C"]}, {"appliesWhen": "高温 125℃、同层"}],
                         ids=["network", "condition"])
def test_a_changed_scope_cannot_reuse_the_old_confirmation(tmp_path, monkeypatch, change):
    doc = _pdf(tmp_path, monkeypatch)
    preview = _preview(doc, _selection(doc), tmp_path)
    changed = _selection(doc, _item(**change))
    confirmed = _file(tmp_path, _confirmed(changed, preview), "changed.json")
    target = tmp_path / "out.json"
    code, out, err = gap._run(gap._flat_board(tmp_path), "--safety-source", doc,
                              "--safety-plan", confirmed, "--json", target)
    assert code == 2 and out == "" and err and not target.exists()


def test_a_condition_change_needs_a_new_preview_and_is_then_allowed(tmp_path, monkeypatch):
    doc = _pdf(tmp_path, monkeypatch)
    first = _preview(doc, _selection(doc), tmp_path)
    changed = _selection(doc, _item(appliesWhen=APPLIES + "·复核"))
    second = _preview(doc, changed, tmp_path, "second.json")
    assert second["selectionSha256"] != first["selectionSha256"]
    confirmed = _file(tmp_path, _confirmed(changed, second), "confirmed.json")
    payload = _payload(0, gap._flat_board(tmp_path), "--safety-source", doc,
                       "--safety-plan", confirmed)
    assert payload["items"][0]["status"] == "pass"


def test_a_changed_unselected_page_is_refused_with_its_candidate_intact(tmp_path, monkeypatch):
    doc = tmp_path / "standard.pdf"
    first = "<<<page 1>>>\n" + NOTES + " A\n\n<<<page 2>>>\n" + CLAUSE + "\n"
    doc.write_bytes(b"%PDF-1.7\n%first\n")
    text = {"value": first}
    monkeypatch.setattr(cli, "_pdf_text", lambda _path: (text["value"], "stub"))
    selection = _selection(doc)
    preview = _preview(doc, selection, tmp_path)
    confirmed = _file(tmp_path, _confirmed(selection, preview), "confirmed.json")
    text["value"] = first.replace(NOTES + " A", NOTES + " B：未选页改文")
    doc.write_bytes(b"%PDF-1.7\n%second\n")
    code, out, err = gap._run(gap._flat_board(tmp_path), "--safety-source", doc,
                              "--safety-plan", confirmed)
    assert code == 2 and out == "" and err


def test_scan_json_path_is_created_and_stdout_stays_empty(tmp_path):
    doc, target = _text(tmp_path), tmp_path / "source.json"
    code, out, err = gap._run("--safety-source", doc, "--json", target)
    assert code == 3 and out == "", err
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["schema"] == "boardwise.safetySource/1"
    assert payload["sourceSha256"] == _sha(doc)
