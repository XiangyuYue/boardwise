"""068C2: tables, cross-row conditions and post-table notes in a safety source."""

from __future__ import annotations

import pytest

from boardwise import cli
from boardwise.engines import pcbreview

import test_safety068_gap as gap
import test_safety068_source as src

ROW6 = "| 条款 | 工况 | 项目 | 判据 | 限值 | 单位 |"
RULE6 = "| --- | --- | --- | --- | --- | --- |"
ROW7 = "| 条款 | 工况 | 项目 | 判据 | 限值 | 单位 | 备注 |"
RULE7 = "| --- | --- | --- | --- | --- | --- | --- |"


@pytest.fixture(autouse=True)
def _offline(tmp_path, monkeypatch):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("BOARDWISE_RUST_REVIEW", "off")


def _md(*lines: str) -> str:
    return "\n".join(lines) + "\n"


def _doc(tmp_path, text, name="standard.md"):
    return src._text(tmp_path, text, name)


def _scan(doc):
    return src._payload(3, "--safety-source", doc)


def _by_id(rows):
    indexed = {row["id"]: row for row in rows}
    assert len(indexed) == len(rows)
    return indexed


def _support_ids(candidate):
    support = candidate.get("support")
    assert isinstance(support, list) and support, candidate
    for entry in support:
        assert {"id", "page", "line", "quote"} <= set(entry), entry
        assert isinstance(entry["id"], str) and isinstance(entry["quote"], str)
    return {entry["id"] for entry in support}


def _support_points(candidate):
    support = candidate.get("support")
    assert isinstance(support, list) and support, candidate
    return {(entry.get("page"), entry.get("line")) for entry in support}


def _pdf(tmp_path, monkeypatch, text):
    path = tmp_path / "standard.pdf"
    path.write_bytes(b"%PDF-1.7\n%stub\n")
    monkeypatch.setattr(cli, "_pdf_text", lambda _path: (text, "stub"))
    return path


def test_a_reordered_pipe_table_is_read_by_header_not_by_position(tmp_path):
    row = "| mm | 7.2 | 2.54 | 同层铜间距 | 常温 | ≥ | |"
    payload = _scan(_doc(tmp_path, _md(
        "| 单位 | 条款 | 限值 | 项目 | 工况 | 判据 | 备注 |",
        "| --- | --- | --- | --- | --- | --- | --- |", row)))
    [candidate] = payload["candidates"]
    assert (candidate["id"], candidate["clause"], candidate["condition"],
            candidate["minimumMm"], candidate["unit"], candidate["column"]) == (
        "P1L3", "7.2", "常温", 2.54, "mm", 3)
    assert candidate["quote"] == row
    assert (1, 1) in _support_points(candidate)


def test_a_note_marks_only_its_own_row_for_review(tmp_path):
    payload = _scan(_doc(tmp_path, _md(
        ROW7, RULE7,
        "| 7.2 | 常温 | 同层铜间距 | ≥ | 2.54 | mm | |",
        "| 7.3 | 常温 | 同层铜间距 | ≥ | 3 | mm | 涂覆\\|样品除外 |",
        "| 7.4 | 湿热 | 同层铜间距 | ≥ | 4 | mm | |")))
    assert [row["id"] for row in payload["candidates"]] == ["P1L3", "P1L5"]
    [noted] = [row for row in payload["unresolved"] if row["id"] == "P1L4"]
    assert "涂覆" in noted["quote"] and "样品除外" in noted["quote"]


def test_matrix_cells_are_separate_candidates_with_their_own_column(tmp_path):
    line = "7.2,同层铜间距,≥,mm,2.54,3"
    payload = _scan(_doc(
        tmp_path, "条款,项目,判据,单位,工况:常温,工况:湿热\n" + line + "\n", "standard.csv"))
    rows = _by_id(payload["candidates"])
    assert list(rows) == ["P1L2C5", "P1L2C6"]
    assert (rows["P1L2C5"]["condition"], rows["P1L2C5"]["column"],
            rows["P1L2C5"]["minimumMm"]) == ("常温", 5, 2.54)
    assert (rows["P1L2C6"]["condition"], rows["P1L2C6"]["column"],
            rows["P1L2C6"]["minimumMm"]) == ("湿热", 6, 3)
    for row in rows.values():
        assert row["quote"] == line
        assert any("工况" in entry["quote"] for entry in row["support"])


def test_reordered_matrix_keeps_the_physical_column_ids(tmp_path):
    payload = _scan(_doc(tmp_path, _md(
        "|condition:humid|unit|condition:dry|operator|clause|metric|",
        "|3|mm|2.54|>=|7.2|same-layer copper gap|")))
    assert [(c["id"], c["column"], c["condition"], c["minimumMm"])
            for c in payload["candidates"]] == [
        ("P1L2C1", 1, "humid", 3), ("P1L2C3", 3, "dry", 2.54)]


def test_an_empty_matrix_cell_stays_visible_for_review(tmp_path):
    payload = _scan(_doc(
        tmp_path,
        "条款,项目,判据,单位,工况:常温,工况:湿热\n7.2,同层铜间距,≥,mm,2.54,\n",
        "standard.csv"))
    assert [row["id"] for row in payload["candidates"]] == ["P1L2C5"]
    assert "P1L2C6" in _by_id(payload["unresolved"])


@pytest.mark.parametrize("name", ["同上", "常温*", "待定", "涂覆板除外"])
def test_matrix_requires_an_explicit_condition_for_each_value(tmp_path, name):
    doc = _doc(tmp_path, f"条款,项目,判据,单位,工况:{name},工况:湿热\n"
               "7.2,同层铜间距,≥,mm,2.54,3\n", "standard.csv")
    payload = _scan(doc)
    assert [(c["id"], c["condition"], c["minimumMm"]) for c in payload["candidates"]] == [
        ("P1L2C6", "湿热", 3)]
    assert "P1L2C5" in _by_id(payload["unresolved"])


@pytest.mark.parametrize("header,condition", [
    ("工况:常温", "常温"), ("工况：常温", "常温"), ("condition:dry", "dry")])
def test_matrix_condition_headers_accept_both_colons(tmp_path, header, condition):
    other = "condition:hot" if header.startswith("condition:") else "工况:湿热"
    payload = _scan(_doc(
        tmp_path, f"条款,项目,判据,单位,{header},{other}\n7.2,同层铜间距,≥,mm,2.54,3\n",
        "standard.csv"))
    rows = _by_id(payload["candidates"])
    assert (rows["P1L2C5"]["condition"], rows["P1L2C5"]["column"]) == (condition, 5)


def test_same_as_above_inherits_the_adjacent_explicit_condition(tmp_path):
    payload = _scan(_doc(
        tmp_path,
        "条款,工况,项目,判据,限值,单位\n"
        "7.2,常温,同层铜间距,≥,2.54,mm\n"
        "7.3,同上,同层铜间距,≥,3,mm\n",
        "standard.csv"))
    rows = _by_id(payload["candidates"])
    assert list(rows) == ["P1L2", "P1L3"]
    assert (rows["P1L3"]["condition"], rows["P1L3"]["minimumMm"]) == ("常温", 3)
    assert "P1L2" in _support_ids(rows["P1L3"])
    assert (1, 1) in _support_points(rows["P1L2"])


def test_same_as_above_does_not_chain_or_cross_a_gap(tmp_path):
    chained = _scan(_doc(
        tmp_path,
        "条款,工况,项目,判据,限值,单位\n"
        "7.2,常温,同层铜间距,≥,2.54,mm\n"
        "7.3,同上,同层铜间距,≥,3,mm\n"
        "7.4,同上,同层铜间距,≥,3.5,mm\n",
        "chain.csv"))
    assert [row["id"] for row in chained["candidates"]] == ["P1L2", "P1L3"]
    assert "P1L4" in _by_id(chained["unresolved"])

    blank = _scan(_doc(
        tmp_path,
        "条款,工况,项目,判据,限值,单位\n"
        "7.2,常温,同层铜间距,≥,2.54,mm\n"
        "\n"
        "7.3,同上,同层铜间距,≥,3,mm\n",
        "blank.csv"))
    assert [row["id"] for row in blank["candidates"]] == ["P1L2"]
    assert "P1L4" in _by_id(blank["unresolved"])

    bad = _scan(_doc(
        tmp_path,
        "条款,工况,项目,判据,限值,单位\n"
        "7.2,常温,同层铜间距,≥,2.54,mm\n"
        "7.3,常温,同层铜间距,≥,3,mm,涂覆\n"
        "7.4,同上,同层铜间距,≥,2.8,mm\n",
        "bad.csv"))
    assert [row["id"] for row in bad["candidates"]] == ["P1L2"]
    assert "P1L4" in _by_id(bad["unresolved"])


def test_same_as_above_does_not_cross_a_pdf_page(tmp_path, monkeypatch):
    header = _md(ROW6, RULE6)
    text = ("<<<page 1>>>\n" + header + "| 7.2 | 常温 | 同层铜间距 | ≥ | 2.54 | mm |\n"
            "<<<page 2>>>\n" + header + "| 7.3 | 同上 | 同层铜间距 | ≥ | 3 | mm |\n")
    payload = _scan(_pdf(tmp_path, monkeypatch, text))
    assert [row["id"] for row in payload["candidates"]] == ["P1L3"]
    assert "P2L3" in _by_id(payload["unresolved"])


def test_a_bracket_line_and_its_adjacent_continuation_are_one_candidate(tmp_path):
    payload = _scan(_doc(tmp_path, "7.2 [常温]\n同层铜间距 ≥ 2.54 mm\n"))
    [candidate] = payload["candidates"]
    assert (candidate["id"], candidate["clause"], candidate["condition"],
            candidate["minimumMm"]) == ("P1L1", "7.2", "常温", 2.54)
    assert "P1L2" in _support_ids(candidate)
    assert "P1L2" not in _by_id(payload["unresolved"])


def test_a_blank_line_blocks_the_two_line_statement(tmp_path):
    payload = _scan(_doc(tmp_path, "7.2 [常温]\n\n同层铜间距 ≥ 2.54 mm\n"))
    assert payload["candidates"] == []
    assert {"P1L1", "P1L3"} <= set(_by_id(payload["unresolved"]))


def test_an_exception_after_a_continuation_blocks_the_first_id_only(tmp_path):
    payload = _scan(_doc(tmp_path, _md("7.2 [常温]", "同层铜间距 ≥ 2.54 mm", "",
                                      "例外：试制品除外", "7.3 [常温] 同层铜间距 ≥ 3 mm")))
    assert [c["id"] for c in payload["candidates"]] == ["P1L5"]
    assert {"P1L1", "P1L4"} <= set(_by_id(payload["unresolved"]))
    assert not payload["possibleConflicts"]


def test_quoted_csv_table_note_is_not_a_bad_record_after_a_valid_candidate(tmp_path):
    payload = _scan(_doc(tmp_path, _md(
        "clause,condition,metric,operator,value,unit", "7.2,dry,same-layer copper gap,>=,2.54,mm",
        '"Note 1: coated, pre-production boards excluded",,,,,'), "standard.csv"))
    assert not payload["candidates"]
    assert set(_by_id(payload["unresolved"])) == {"P1L2", "P1L3"}


def test_a_note_in_the_remarks_column_is_local_even_if_the_text_starts_with_note(tmp_path):
    payload = _scan(_doc(tmp_path, _md(
        ROW7, RULE7, "| 7.2 | 常温 | 同层铜间距 | ≥ | 2.54 | mm | |",
        "| 7.3 | 湿热 | 同层铜间距 | ≥ | 3 | mm | 注：涂覆样品除外 |")))
    assert [c["id"] for c in payload["candidates"]] == ["P1L3"]
    assert set(_by_id(payload["unresolved"])) == {"P1L4"}


@pytest.mark.parametrize("note", [
    "注：涂覆样品除外", "例外：试制品除外", "Note: coated samples excluded",
    "|注：涂覆板除外|", "涂覆板除外。", "Except coated boards.", "涂覆样品不适用。"])
def test_a_trailing_table_note_keeps_the_whole_table_pending(tmp_path, note):
    rows = ["| 7.2 | 常温 | 同层铜间距 | ≥ | 2.54 | mm |",
            "| 7.3 | 高温 | 同层铜间距 | ≥ | 3 | mm |"]
    blocked = _scan(_doc(tmp_path, _md(ROW6, RULE6, *rows, "", note), "blocked.md"))
    assert blocked["candidates"] == []
    assert blocked["unresolved"]
    clean = _scan(_doc(tmp_path, _md(ROW6, RULE6, *rows), "clean.md"))
    assert [row["id"] for row in clean["candidates"]] == ["P1L3", "P1L4"]


def test_a_numbered_note_blocks_only_the_second_table_before_board_access(tmp_path, monkeypatch):
    doc = _doc(tmp_path, _md(
        ROW6, RULE6, "| 7.2 | 常温 | 同层铜间距 | ≥ | 2.54 | mm |", "", "第二张表",
        ROW6, RULE6, "| 7.3 | 常温 | 同层铜间距 | ≥ | 3 | mm |",
        "| 7.4 | 湿热 | 同层铜间距 | ≥ | 4 | mm |", "", "注 1：试制品除外"))
    payload = _scan(doc)
    assert [c["id"] for c in payload["candidates"]] == ["P1L3"]
    assert {"P1L8", "P1L9", "P1L11"} <= set(_by_id(payload["unresolved"]))
    assert not payload["possibleConflicts"]
    choice = src._file(tmp_path, src._selection(doc, src._item("P1L8")))
    src._refused(gap._run("--safety-source", doc, "--safety-plan", choice))
    monkeypatch.setattr(pcbreview, "read_safety_board", lambda *a, **kw: pytest.fail("read board"))
    src._refused(gap._run(gap._flat_board(tmp_path), "--safety-source", doc, "--safety-plan", choice))


def test_a_trailing_exception_blocks_the_adjacent_prose_statement(tmp_path):
    blocked = _scan(_doc(
        tmp_path, "7.2 [常温] 同层铜间距 ≥ 2.54 mm\n\n例外：试制品除外\n", "blocked.txt"))
    assert blocked["candidates"] == []
    clean = _scan(_doc(tmp_path, "7.2 [常温] 同层铜间距 ≥ 2.54 mm\n", "clean.txt"))
    assert [row["id"] for row in clean["candidates"]] == ["P1L1"]


def test_a_separate_clause_with_an_exception_does_not_block_the_previous_one(tmp_path):
    payload = _scan(_doc(tmp_path, _md(src.CLAUSE, "7.3 [常温，涂覆板除外] 同层铜间距 ≥ 3 mm")))
    assert [row["id"] for row in payload["candidates"]] == ["P1L1"]
    assert "P1L2" in _by_id(payload["unresolved"])


def test_an_ambiguous_pipe_layout_yields_no_candidates(tmp_path):
    payload = _scan(_doc(tmp_path, _md(
        "| 序号 | 条件 | 项目 | 数值 |",
        "| --- | --- | --- | --- |",
        "| 7.2 | 常温 | 同层铜间距 | 2.54 |")))
    assert payload["candidates"] == []
    assert "P1L3" in _by_id(payload["unresolved"])


def test_the_old_six_column_csv_keeps_its_output_shape(tmp_path):
    payload = _scan(_doc(
        tmp_path,
        "clause,condition,metric,operator,value,unit\n7.2,常温,同层铜间距,>=,2.54,mm\n",
        "standard.csv"))
    [candidate] = payload["candidates"]
    assert set(candidate) == {
        "id", "page", "line", "quote", "clause", "condition", "minimumMm", "unit"}


@pytest.mark.parametrize("header", [
    "clause,condition,metric,operator,value,unit,remark",
    "clause,condition,metric,metric,value,unit"])
def test_an_unknown_or_duplicate_csv_header_is_refused(tmp_path, header):
    doc = _doc(tmp_path, header + "\n7.2,常温,同层铜间距,>=,2.54,mm\n", "standard.csv")
    code, out, err = gap._run("--safety-source", doc)
    assert code == 2 and out == "" and err


def test_a_matrix_column_is_selected_and_measured_on_its_own(tmp_path):
    doc = _doc(
        tmp_path,
        "条款,项目,判据,单位,工况:常温,工况:湿热\n7.2,同层铜间距,≥,mm,2.54,3\n",
        "standard.csv")
    for identifier, applies, code, status, mm in (
            ("P1L2C5", "常温、同层", 0, "pass", 2.54),
            ("P1L2C6", "湿热、同层", 1, "fail", 3)):
        selection = src._selection(doc, src._item(identifier, appliesWhen=applies))
        preview = src._preview(doc, selection, tmp_path, f"{identifier}.json")
        confirmed = src._file(
            tmp_path, src._confirmed(selection, preview), f"{identifier}-confirmed.json")
        payload = src._payload(
            code, gap._flat_board(tmp_path), "--safety-source", doc, "--safety-plan", confirmed)
        [item] = payload["items"]
        assert (item["id"], item["status"], item["gap"]["minimumMm"]) == (
            identifier, status, mm)


def test_a_header_change_with_the_same_pdf_bytes_breaks_the_confirmation(tmp_path, monkeypatch):
    header = "| 条款 | 项目 | 判据 | 单位 | 工况:常温 | 工况:湿热 |"
    rule = "| --- | --- | --- | --- | --- | --- |"
    text = {"value": "<<<page 1>>>\n" + _md(
        header, rule, "| 7.2 | 同层铜间距 | ≥ | mm | 2.54 | 3 |")}
    pdf = _pdf(tmp_path, monkeypatch, text["value"])
    monkeypatch.setattr(cli, "_pdf_text", lambda _path: (text["value"], "stub"))
    selection = src._selection(pdf, src._item("P1L3C5"))
    preview = src._preview(pdf, selection, tmp_path)
    confirmed = src._file(tmp_path, src._confirmed(selection, preview), "confirmed.json")
    args = gap._flat_board(tmp_path), "--safety-source", pdf, "--safety-plan", confirmed
    assert src._payload(0, *args)["items"][0]["status"] == "pass"
    text["value"] = text["value"].replace("工况:湿热", "工况:高温")
    monkeypatch.setattr(pcbreview, "read_safety_board", lambda *a, **kw: pytest.fail("read board"))
    src._refused(gap._run(*args))


def test_an_isolated_same_as_above_cannot_be_selected_even_with_a_board(tmp_path, monkeypatch):
    doc = _doc(
        tmp_path,
        "条款,工况,项目,判据,限值,单位\n7.2,同上,同层铜间距,≥,2.54,mm\n",
        "standard.csv")
    payload = _scan(doc)
    assert payload["candidates"] == []
    assert "P1L2" in _by_id(payload["unresolved"])
    choice = src._file(tmp_path, src._selection(doc, src._item("P1L2")), "choice.json")
    src._refused(gap._run("--safety-source", doc, "--safety-plan", choice))
    calls = []
    monkeypatch.setattr(
        pcbreview, "read_safety_board", lambda *_args, **_kwargs: calls.append(1))
    code, out, err = gap._run(
        gap._flat_board(tmp_path), "--safety-source", doc, "--safety-plan", choice)
    assert code == 2 and out == "" and err and calls == []
