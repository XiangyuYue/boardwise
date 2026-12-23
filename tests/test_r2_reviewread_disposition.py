"""R2 + DSH consumption loop: review-read's warningDispositionSummary section and the
triage-batch disposition/byEngineer pass-through, through the real CLI entry points.

Python is the only judge. The batch shapes written here are exactly what
``boardwise_triage_batch`` writes ({key, verdict, reason} plus optional
disposition/byEngineer); the positive case and three refusal cases go through
``triage-batch`` and then ``review-read --section warningDispositionSummary``.
Every path is isolated to tmp_path (BOARDWISE_HOME, synthetic board/report);
no editor, daemon or bridge is touched.
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

import pytest

import boardwise.cli as cli


@pytest.fixture(autouse=True)
def _isolated_home(monkeypatch, tmp_path):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("BOARDWISE_NO_AUTO_DAEMON", "1")


# --- synthetic crystal board (same public shape the 063/R2 tests use) ---------


def _record(type_: str, body: dict | None = None, id_: str | None = None) -> str:
    envelope: dict = {"type": type_, "ticket": 1}
    if id_ is not None:
        envelope["id"] = id_
    payload = json.dumps(body, separators=(",", ":")) if body is not None else ""
    return json.dumps(envelope, separators=(",", ":")) + "||" + payload + "|"


def _symbol(uuid: str, pins: list[tuple[str, float, float]]) -> list[str]:
    out = [_record("DOCHEAD", {"docType": "SYMBOL", "uuid": uuid, "editVersion": "3.2.149"}),
           _record("META", {"title": "XTAL", "docType": "SYMBOL"}, id_="meta-1")]
    for index, (number, x, y) in enumerate(pins):
        pin_id = f"{uuid}-pin{index}"
        out.append(_record("PIN", {"x": x, "y": y, "zIndex": index + 2}, id_=pin_id))
        out.append(_record("ATTR", {"parentId": pin_id, "key": "Pin Number", "value": number},
                           id_=f"{pin_id}-n"))
        out.append(_record("ATTR", {"parentId": pin_id, "key": "Pin Name", "value": f"P{number}"},
                           id_=f"{pin_id}-name"))
    return out


def _board(tmp_path: Path) -> Path:
    lines = [_record("DOCHEAD", {"docType": "SCH_PAGE", "uuid": "page-1"}),
             _record("CANVAS", {"originX": 0, "originY": 0, "unit": "0.01inch"}, id_="canvas-1")]
    lines += _symbol("sym-xtal", [("1", 0.0, 0.0), ("2", 20.0, 0.0)])
    for index, designator in enumerate(("Y1", "Y2", "Y3")):
        part = f"inst-{designator}"
        x, y = 300.0 + index * 200.0, -500.0
        lines.append(_record("COMPONENT", {"partId": part, "x": x, "y": y, "rotation": 0,
                                           "isMirror": False, "zIndex": 10}, id_=f"c-{part}"))
        lines.append(_record("ATTR", {"parentId": part, "key": "Designator", "value": designator},
                             id_=f"d-{part}"))
        lines.append(_record("ATTR", {"parentId": part, "key": "Symbol", "value": "sym-xtal"},
                             id_=f"s-{part}"))
        group = f"grp-{index}"
        lines.append(_record("WIRE", {"zIndex": 40}, id_=group))
        lines.append(_record("LINE", {"lineGroup": group, "startX": x, "startY": y,
                                      "endX": x + 100.0, "endY": y}))
        lines.append(_record("ATTR", {"parentId": group, "key": "NET", "value": f"SIG_{index}"},
                             id_=f"net-{index}"))
    path = tmp_path / "synth_crystals.epro2"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("synth.epru", "\n".join(lines) + "\n")
        archive.writestr("project2.json", json.dumps({"title": "synthetic"}))
    return path


def _clean_board(monkeypatch) -> None:
    monkeypatch.setattr(cli, "unreviewed_parts", lambda *args, **kwargs: [])


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _checkup(board: Path, out: Path) -> dict:
    code = cli.main(["checkup", "--file", str(board), "--out", str(out)])
    report = _read(out / "report.json")
    expected = 3 if report["completion"]["verdict"] == "incomplete" else 0
    assert code == expected
    return report


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_projection(out: Path, target: Path, *extra: str) -> tuple[int, dict | None, str]:
    if target.exists():
        raise AssertionError(f"target unexpectedly exists before read: {target}")
    code = cli.main(["review-read", "--out", str(out), "--json", str(target), *extra])
    payload = _read(target) if target.exists() else None
    return code, payload, ""


# --- 1. review-read: the new section, and the untouched verdict section --------


def test_review_read_projects_warning_disposition_summary(tmp_path, capsys):
    summary = {
        "schema": "boardwise.triageDispositionSummary/1",
        "explained": 1,
        "accepted": 1,
        "dispositioned": 2,
        "reopened": 0,
        "invalid": 0,
        "explainedRows": [{"key": "w1", "kind": "explained", "reason": "阻容在隔壁页",
                           "actor": "ai", "contextHash": "a" * 64,
                           "createdAt": "2026-12-23T10:00:00+0800"}],
        "acceptedRows": [{"key": "w2", "kind": "accepted", "reason": "工程师接受该风险",
                          "actor": "engineer", "contextHash": "b" * 64,
                          "createdAt": "2026-12-23T10:05:00+0800"}],
        "reopenedDispositions": [],
        "invalidDispositions": [],
    }
    report = {
        "schema": "boardwise.checkup/7",
        "conclusion": {"status": "complete-with-open-items",
                       "summary": "工程师接受处置"},
        "completion": {"verdict": "complete-with-open-items", "warningDisposition": {
            "explained": 1, "accepted": 1, "reopened": 0, "invalid": 0}},
        "summary": {"exitCode": 0, "conclusion": "工程师接受处置"},
        "warningDispositionSummary": summary,
    }
    out = tmp_path / "out"
    out.mkdir()
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    target = tmp_path / "summary-read.json"

    code = cli.main(["review-read", "--out", str(out), "--section",
                     "warningDispositionSummary", "--json", str(target)])
    assert code == 0
    assert capsys.readouterr().err == ""
    envelope = _read(target)
    assert envelope["schema"] == "boardwise.review-read/1"
    assert envelope["section"] == "warningDispositionSummary"
    assert Path(envelope["report"]["path"]) == (out / "report.json").resolve()
    assert envelope["report"]["schema"] == "boardwise.checkup/7"
    payload = envelope["payload"]
    assert payload["status"] == "ok"
    assert payload["section"] == report["warningDispositionSummary"] == summary
    assert payload["source"] == "report.warningDispositionSummary"
    assert "ok" not in envelope

    # The pre-existing verdict section keeps its historical answer.
    verdict_target = tmp_path / "verdict-read.json"
    assert cli.main(["review-read", "--out", str(out), "--section", "verdict",
                     "--json", str(verdict_target)]) == 0
    verdict = _read(verdict_target)
    assert verdict["section"] == "verdict"
    assert verdict["payload"]["status"] == "ok"
    assert verdict["payload"]["conclusion"] == report["conclusion"]
    assert verdict["payload"]["authority"] == "report.conclusion"
    assert "warningDispositionSummary" not in verdict["payload"]


# --- 2. old report without the key: the same explicit absence as officialCli ---


def test_review_read_missing_warning_disposition_summary_is_explicit_not_zero(tmp_path):
    report = {
        "schema": "boardwise.checkup/7",
        "conclusion": {"status": "complete"},
        "completion": {"verdict": "complete"},
        "summary": {"exitCode": 0, "conclusion": "done"},
    }
    out = tmp_path / "out"
    out.mkdir()
    (out / "report.json").write_text(json.dumps(report), encoding="utf-8")
    before = _sha(out / "report.json")

    target = tmp_path / "old-summary.json"
    code = cli.main(["review-read", "--out", str(out), "--section",
                     "warningDispositionSummary", "--json", str(target)])
    official_target = tmp_path / "official-missing.json"
    official_code = cli.main(["review-read", "--out", str(out), "--section",
                              "officialCli", "--json", str(official_target)])
    assert code == official_code == 0
    payload = _read(target)["payload"]
    official = _read(official_target)["payload"]
    # Same absence convention as officialCli when absent: missing + section None.
    assert payload["status"] == official["status"] == "missing"
    assert payload["section"] is None and official["section"] is None
    assert "dispositioned" not in payload
    assert "accepted" not in payload and "explained" not in payload
    assert "warningDispositionSummary" in payload["note"]
    assert _read(target)["section"] == "warningDispositionSummary"
    assert _read(official_target)["section"] == "officialCli"
    assert _sha(out / "report.json") == before

    # A non-object value is not a usable section either: explicit missing, no
    # uncaught exception and no invented zero summary.
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "report.json").write_text(
        json.dumps({**report, "warningDispositionSummary": "not-an-object"}), encoding="utf-8")
    bad_target = tmp_path / "bad-summary.json"
    assert cli.main(["review-read", "--out", str(bad), "--section",
                     "warningDispositionSummary", "--json", str(bad_target)]) == 0
    bad_payload = _read(bad_target)["payload"]
    assert bad_payload["status"] == "missing" and bad_payload["section"] is None
    assert "dispositioned" not in bad_payload


# --- 3. presentation filters: identical refusal as any other non-findings -----


@pytest.mark.parametrize("flag", [
    ("--min-severity", "WARN"),
    ("--exclude-rule", "some-rule"),
])
def test_review_read_filter_flags_refused_for_new_section_like_official_cli(tmp_path, capsys, flag):
    report = {
        "schema": "boardwise.checkup/7",
        "conclusion": {"status": "complete"},
        "warningDispositionSummary": {"dispositioned": 1, "accepted": 1},
    }
    out = tmp_path / "out"
    out.mkdir()
    (out / "report.json").write_text(json.dumps(report), encoding="utf-8")
    before = _sha(out / "report.json")

    new_target = tmp_path / "new-filter.json"
    old_target = tmp_path / "old-filter.json"
    capsys.readouterr()
    new_code = cli.main(["review-read", "--out", str(out), "--section",
                         "warningDispositionSummary", *flag, "--json", str(new_target)])
    new_err = capsys.readouterr().err
    old_code = cli.main(["review-read", "--out", str(out), "--section", "officialCli",
                         *flag, "--json", str(old_target)])
    old_err = capsys.readouterr().err
    assert new_code == old_code == 2
    assert not new_target.exists() and not old_target.exists()
    assert "只对 --section findings" in new_err
    assert "只对 --section findings" in old_err
    assert "--section warningDispositionSummary" in new_err
    assert _sha(out / "report.json") == before


# --- 4. cross-layer contract: the DSH-written batch shape is accepted ---------


def test_triage_batch_accepts_dsh_disposition_shape_and_review_read_sees_it(
    tmp_path, monkeypatch, capsys
):
    _clean_board(monkeypatch)
    board, out = _board(tmp_path), tmp_path / "out"
    report = _checkup(board, out)
    key = report["warning_triage"][0]["key"]
    dsh_batch = {
        "schema": "boardwise.triage-batch/1",
        "entries": [{
            "key": key,
            "verdict": "有益",
            "reason": "阻容在隔壁页，风险由工程师接受",
            "disposition": "accepted",
            "byEngineer": True,
        }],
    }
    batch_path = tmp_path / "triage-batch.json"
    batch_path.write_text(json.dumps(dsh_batch, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    result_path = tmp_path / "triage-batch-result.json"
    capsys.readouterr()
    code = cli.main(["triage-batch", "--out", str(out), "--input", str(batch_path),
                     "--json", str(result_path)])
    assert code == 0, capsys.readouterr().err
    result = _read(result_path)
    assert result["schema"] == "boardwise.triage-batch-result/1"
    assert result["applied"][0]["key"] == key
    applied_disp = result["applied"][0]["disposition"]
    assert applied_disp["schema"] == "boardwise.triageDisposition/1"
    assert applied_disp["kind"] == "accepted"
    assert applied_disp["actor"] == "engineer"
    assert len(applied_disp["contextHash"]) == 64

    after = _read(out / "report.json")
    summary = after["warningDispositionSummary"]
    assert summary["schema"] == "boardwise.triageDispositionSummary/1"
    assert summary["accepted"] >= 1
    assert summary["dispositioned"] == summary["accepted"] + summary["explained"]
    assert any(row["key"] == key for row in summary["acceptedRows"])
    side = _read(out / "warning-triage.json")
    entry = next(row for row in side["entries"] if row["key"] == key)
    assert entry["disposition"]["kind"] == "accepted"
    assert entry["disposition"]["actor"] == "engineer"

    # The read outlet serves exactly what the write outlet disclosed.
    target = tmp_path / "summary-read.json"
    assert cli.main(["review-read", "--out", str(out), "--section",
                     "warningDispositionSummary", "--json", str(target)]) == 0
    payload = _read(target)["payload"]
    assert payload["status"] == "ok"
    assert payload["section"] == summary
    assert payload["source"] == "report.warningDispositionSummary"
    assert payload["section"]["accepted"] == 1


# --- 5. refusals stay Python's: exit 2 and every file byte-identical -----------


def test_triage_batch_rejects_bad_disposition_rows_atomically(tmp_path, monkeypatch, capsys):
    _clean_board(monkeypatch)
    board, out = _board(tmp_path), tmp_path / "out"
    report = _checkup(board, out)
    keys = [slot["key"] for slot in report["warning_triage"]]
    key = keys[0]
    # Create the sidecar first with an unrelated plain verdict so both files
    # exist and their bytes are what a refused disposition batch must keep.
    assert cli.main(["triage", "--out", str(out), "--key", keys[1], "--verdict", "无害",
                     "--reason", "先分诊这一条，无处置"]) == 0
    capsys.readouterr()
    report_sha = _sha(out / "report.json")
    side_sha = _sha(out / "warning-triage.json")
    assert "warningDispositionSummary" not in _read(out / "report.json")

    bad_cases = [
        ("accepted_without_byEngineer",
         {"key": key, "verdict": "有益", "reason": "工程师接受", "disposition": "accepted"},
         "byEngineer"),
        ("accepted_with_false_byEngineer",
         {"key": key, "verdict": "有益", "reason": "工程师接受", "disposition": "accepted",
          "byEngineer": False},
         "byEngineer"),
        ("needs_manual_with_disposition",
         {"key": key, "verdict": "needs-manual", "reason": "待人工确认",
          "disposition": "explained", "byEngineer": True},
         "needs-manual"),
        ("misspelled_disposition",
         {"key": key, "verdict": "有益", "reason": "拼错词", "disposition": "acceptd",
          "byEngineer": True},
         "disposition"),
    ]
    for name, entry, expected_error in bad_cases:
        batch_path = tmp_path / f"bad-{name}.json"
        batch_path.write_text(json.dumps({
            "schema": "boardwise.triage-batch/1", "entries": [entry]},
            ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        result_path = tmp_path / f"bad-{name}-result.json"
        capsys.readouterr()
        code = cli.main(["triage-batch", "--out", str(out), "--input", str(batch_path),
                         "--json", str(result_path)])
        err = capsys.readouterr().err
        assert code == 2, name
        assert expected_error in err, (name, err)
        assert not result_path.exists(), name
        assert _sha(out / "report.json") == report_sha, name
        assert _sha(out / "warning-triage.json") == side_sha, name
        assert "warningDispositionSummary" not in _read(out / "report.json"), name
    # The summary was never created by a refused batch: the read outlet still
    # reports explicit absence, not zero dispositions.
    target = tmp_path / "still-missing.json"
    assert cli.main(["review-read", "--out", str(out), "--section",
                     "warningDispositionSummary", "--json", str(target)]) == 0
    payload = _read(target)["payload"]
    assert payload["status"] == "missing" and payload["section"] is None
    assert "dispositioned" not in payload

