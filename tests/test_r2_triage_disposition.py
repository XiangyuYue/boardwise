"""R2: triage disposition + contextHash auto-reopen (production entry points only).

Every path here goes through the real CLI handlers (checkup --file, triage,
triage-batch, review finalize / --dry-run) with BOARDWISE_HOME isolated to the
test tmp_path.  The board is either the public read-only fixture
tests/fixtures/ch340_golden.epro2 or the same synthetic crystal board the 063
tests build: no editor, no daemon, no bridge.
"""

from __future__ import annotations

import copy
import hashlib
import json
import zipfile
from pathlib import Path

import pytest

import boardwise.cli as cli
from boardwise.engines.checkup import (
    TRIAGE_DISPOSITION_SCHEMA,
    TRIAGE_UNJUDGEABLE,
    TRIAGE_VERDICT_CHOICES,
    TRIAGE_VERDICTS,
    triage_context_hash,
)
import test_537d_finalize_cli as fc

FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "ch340_golden.epro2"


@pytest.fixture(autouse=True)
def _isolated_home(monkeypatch, tmp_path):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("BOARDWISE_NO_AUTO_DAEMON", "1")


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


def _read(out: Path) -> dict:
    return json.loads((out / "report.json").read_text(encoding="utf-8"))


def _sidecar(out: Path) -> dict:
    return json.loads((out / "warning-triage.json").read_text(encoding="utf-8"))


def _write_sidecar(out: Path, payload: dict) -> None:
    (out / "warning-triage.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _checkup(board: Path, out: Path) -> dict:
    code = cli.main(["checkup", "--file", str(board), "--out", str(out)])
    report = _read(out)
    expected = 3 if report["completion"]["verdict"] == "incomplete" else 0
    assert code == expected
    return report


def _triage(out: Path, *argv: str) -> int:
    return cli.main(["triage", "--out", str(out), *argv])


def _close_all(out: Path, report: dict) -> None:
    for slot in report["warning_triage"]:
        assert _triage(
            out, "--key", slot["key"], "--verdict", "无害",
            "--reason", "综合判断：该警告不影响设计正确性",
        ) == 0


def _valid_disposition(slot: dict, *, kind: str = "explained", actor: str | None = None) -> dict:
    if actor is None:
        actor = "engineer" if kind == "accepted" else "ai"
    return {
        "schema": TRIAGE_DISPOSITION_SCHEMA,
        "kind": kind,
        "reason": "工程师已核实",
        "actor": actor,
        "contextHash": triage_context_hash(slot),
        "createdAt": "2026-12-23T10:00:00+0800",
    }


def _files(out: Path) -> dict:
    names = ("report.json", "report.md", "board-report.md", "warning-triage.json")
    return {name: (out / name).read_bytes() if (out / name).is_file() else None for name in names}


# ---------------------------------------------------------------------------
# 1. backward compatibility: old vocabulary, old output, no new keys
# ---------------------------------------------------------------------------


def test_legacy_vocabulary_and_no_disposition_output_is_unchanged(tmp_path, monkeypatch):
    assert TRIAGE_VERDICTS == ("有益", "有害", "无害")
    assert TRIAGE_UNJUDGEABLE == "needs-manual"
    assert TRIAGE_VERDICT_CHOICES == ("有益", "有害", "无害", "needs-manual")
    _clean_board(monkeypatch)
    board, out = _board(tmp_path), tmp_path / "out"
    report = _checkup(board, out)
    keys = [slot["key"] for slot in report["warning_triage"]]
    assert len(keys) == 3
    legacy_json = tmp_path / "legacy.json"
    assert _triage(
        out, "--key", keys[0], "--verdict", "有益", "--reason", "阻容在隔壁页",
        "--json", str(legacy_json),
    ) == 0
    payload = json.loads(legacy_json.read_text(encoding="utf-8"))
    assert "disposition" not in payload and "warningDisposition" not in payload
    for key in keys[1:]:
        assert _triage(out, "--key", key, "--verdict", "无害", "--reason", "不接实际电路") == 0
    report = _read(out)
    assert report["completion"]["verdict"] == "complete"
    assert report["completion"]["verdictWhy"] == []
    assert "warningDispositionSummary" not in report
    assert "warningDisposition" not in report["completion"]
    for entry in _sidecar(out)["entries"]:
        assert "disposition" not in entry
    markdown = (out / "report.md").read_text(encoding="utf-8")
    assert "处置披露（disposition）" not in markdown


# ---------------------------------------------------------------------------
# 2. CLI validation, actor rules, no writes on a refused disposition
# ---------------------------------------------------------------------------


def test_triage_cli_disposition_validation_and_actor(tmp_path, monkeypatch, capsys):
    _clean_board(monkeypatch)
    board, out = _board(tmp_path), tmp_path / "out"
    report = _checkup(board, out)
    keys = [slot["key"] for slot in report["warning_triage"]]
    assert _triage(out, "--key", keys[0], "--verdict", "有益", "--reason", "阻容在隔壁页") == 0
    before_report = (out / "report.json").read_bytes()
    before_sidecar = (out / "warning-triage.json").read_bytes()

    def untouched():
        assert (out / "report.json").read_bytes() == before_report
        assert (out / "warning-triage.json").read_bytes() == before_sidecar

    capsys.readouterr()
    assert _triage(
        out, "--key", keys[1], "--verdict", "有害", "--reason", "真的有害",
        "--disposition", "accepted",
    ) == 2
    err = capsys.readouterr().err
    assert "accepted" in err and "--by-engineer" in err
    untouched()
    assert _triage(
        out, "--key", keys[1], "--verdict", "有害", "--reason", "真的有害", "--by-engineer",
    ) == 2
    assert "--by-engineer" in capsys.readouterr().err
    untouched()
    assert _triage(
        out, "--key", keys[1], "--verdict", "有害", "--reason", "   ", "--disposition", "explained",
    ) == 2
    assert "reason" in capsys.readouterr().err
    untouched()
    with pytest.raises(SystemExit) as excinfo:
        _triage(
            out, "--key", keys[1], "--verdict", "有害", "--reason", "真的有害",
            "--disposition", "bogus",
        )
    assert excinfo.value.code == 2
    untouched()
    assert _triage(
        out, "--key", keys[1], "--verdict", "needs-manual", "--reason", "来源只有合计",
        "--disposition", "explained",
    ) == 2
    err = capsys.readouterr().err
    assert "needs-manual" in err and "warningsPendingTriage" in err
    untouched()

    # explained without --by-engineer records actor=ai.
    assert _triage(
        out, "--key", keys[1], "--verdict", "有害", "--reason", "已解释为何无害",
        "--disposition", "explained",
    ) == 0
    report = _read(out)
    row = next(entry for entry in _sidecar(out)["entries"] if entry["key"] == keys[1])
    disp = row["disposition"]
    assert disp["kind"] == "explained" and disp["actor"] == "ai"
    assert disp["schema"] == TRIAGE_DISPOSITION_SCHEMA and len(disp["contextHash"]) == 64
    slot = next(item for item in report["warning_triage"] if item["key"] == keys[1])
    assert disp["contextHash"] == triage_context_hash(slot)
    assert report["completion"]["warningDisposition"] == {
        "explained": 1, "accepted": 0, "reopened": 0, "invalid": 0,
    }

    # explained with --by-engineer records actor=engineer.
    assert _triage(
        out, "--key", keys[2], "--verdict", "无害", "--reason", "工程师本人解释",
        "--disposition", "explained", "--by-engineer",
    ) == 0
    report = _read(out)
    slot2 = next(item for item in report["warning_triage"] if item["key"] == keys[2])
    assert slot2["disposition"]["actor"] == "engineer"
    assert slot2["disposition"]["kind"] == "explained"

    # accepted requires --by-engineer and records actor=engineer; JSON declares it.
    accepted_json = tmp_path / "accepted.json"
    assert _triage(
        out, "--key", keys[1], "--verdict", "有害", "--reason", "工程师接受风险",
        "--disposition", "accepted", "--by-engineer", "--json", str(accepted_json),
    ) == 0
    payload = json.loads(accepted_json.read_text(encoding="utf-8"))
    report = _read(out)
    slot1 = next(item for item in report["warning_triage"] if item["key"] == keys[1])
    assert slot1["disposition"]["kind"] == "accepted"
    assert slot1["disposition"]["actor"] == "engineer"
    assert payload["disposition"] == slot1["disposition"]
    assert payload["warningDisposition"]["accepted"] == 1
    assert payload["warningDisposition"]["explained"] == 1
    assert report["completion"]["warningDisposition"] == {
        "explained": 1, "accepted": 1, "reopened": 0, "invalid": 0,
    }


# ---------------------------------------------------------------------------
# 3. needs-manual is a hard pending contract, even against a hand-edited JSON
# ---------------------------------------------------------------------------


def test_needs_manual_stays_pending_with_hand_edited_disposition(tmp_path, monkeypatch, capsys):
    _clean_board(monkeypatch)
    board, out = _board(tmp_path), tmp_path / "out"
    report = _checkup(board, out)
    _close_all(out, report)
    assert _read(out)["completion"]["verdict"] == "complete"
    capsys.readouterr()

    sidecar = _sidecar(out)
    report = _read(out)
    entry = sidecar["entries"][0]
    slot = next(item for item in report["warning_triage"] if item["key"] == entry["key"])
    fake_slot = {**slot, "verdict": "needs-manual"}
    fake = _valid_disposition(fake_slot, kind="accepted")
    entry["verdict"] = "needs-manual"
    entry["reason"] = "需要人工复核"
    entry["disposition"] = fake
    _write_sidecar(out, sidecar)

    report2 = _checkup(board, out)
    comp = report2["completion"]
    assert comp["warningsPendingTriage"] == 1
    assert comp["warningsNeedsManual"] == 1
    assert comp["verdict"] == "complete-with-open-items"
    assert comp["warningDisposition"] == {"explained": 0, "accepted": 0, "reopened": 0, "invalid": 1}
    summary = report2["warningDispositionSummary"]
    assert summary["dispositioned"] == 0 and summary["invalid"] == 1
    assert summary["invalidDispositions"][0]["key"] == entry["key"]
    assert "needs-manual" in summary["invalidDispositions"][0]["problem"]
    edited_slot = next(item for item in report2["warning_triage"] if item["key"] == entry["key"])
    assert edited_slot["verdict"] == "needs-manual"
    assert "disposition" not in edited_slot
    assert any("disposition" in note and "拒收" in note for note in report2["source"]["notes"])

    # _apply_warning_triage is the defensive layer too: re-gating from the
    # report slots alone still counts needs-manual as pending + needs-manual,
    # ignores the attached disposition and discloses it as invalid.
    other_key = next(key for key in [s["key"] for s in report2["warning_triage"]]
                     if key != entry["key"])
    assert _triage(out, "--key", other_key, "--verdict", "无害", "--reason", "再次确认") == 0
    report3 = _read(out)
    comp3 = report3["completion"]
    assert comp3["warningsPendingTriage"] == 1
    assert comp3["warningsNeedsManual"] == 1
    assert comp3["warningDisposition"]["accepted"] == 0
    assert comp3["warningDisposition"]["invalid"] == 1
    assert comp3["verdict"] == "complete-with-open-items"

    hand = copy.deepcopy(report3)
    hand_slots = [dict(slot) for slot in hand["warning_triage"]]
    target = next(item for item in hand_slots if item["key"] == entry["key"])
    target["disposition"] = _valid_disposition(target, kind="accepted")
    regated = cli._apply_warning_triage(hand, hand_slots)
    assert regated["completion"]["warningsPendingTriage"] == 1
    assert regated["completion"]["warningsNeedsManual"] == 1
    assert regated["completion"]["warningDisposition"]["accepted"] == 0
    assert regated["completion"]["warningDisposition"]["invalid"] == 1
    assert "disposition" not in next(s for s in regated["warning_triage"] if s["key"] == entry["key"])
    assert regated["completion"]["verdict"] == "complete-with-open-items"


# ---------------------------------------------------------------------------
# 4. accepted caps at complete-with-open-items; hard gates stay hard
# ---------------------------------------------------------------------------


def test_accepted_caps_verdict_and_incomplete_hard_gate_holds(tmp_path, monkeypatch):
    original_unreviewed = cli.unreviewed_parts
    _clean_board(monkeypatch)
    board, out = _board(tmp_path), tmp_path / "out"
    report = _checkup(board, out)
    keys = [slot["key"] for slot in report["warning_triage"]]
    _close_all(out, report)
    report = _read(out)
    assert report["completion"]["verdict"] == "complete"
    assert report["completion"]["verdictWhy"] == []

    assert _triage(
        out, "--key", keys[0], "--verdict", "无害", "--reason", "工程师已解释",
        "--disposition", "explained", "--by-engineer",
    ) == 0
    explained = _read(out)
    assert explained["completion"]["verdict"] == "complete"
    assert explained["completion"]["verdictWhy"] == []
    assert explained["summary"]["conclusion"] == "无 ERROR"
    assert explained["completion"]["warningDisposition"] == {
        "explained": 1, "accepted": 0, "reopened": 0, "invalid": 0,
    }
    assert "工程师接受处置" not in explained["summary"]["conclusion"]

    assert _triage(
        out, "--key", keys[1], "--verdict", "有害", "--reason", "工程师接受该风险",
        "--disposition", "accepted", "--by-engineer",
    ) == 0
    accepted = _read(out)
    comp = accepted["completion"]
    assert comp["verdict"] == "complete-with-open-items"
    assert comp["warningDisposition"]["accepted"] == 1
    assert any("工程师接受处置" in why for why in comp["verdictWhy"])
    assert "工程师接受处置" in accepted["summary"]["conclusion"]
    assert accepted["summary"]["conclusion"] != "无 ERROR"
    assert accepted["summary"]["exitCode"] == 0
    markdown = (out / "report.md").read_text(encoding="utf-8")
    assert "处置披露（disposition）" in markdown
    assert "工程师接受该风险" in markdown
    assert "complete-with-open-items" in markdown

    # An originally incomplete report (public fixture: parts lack datasheets)
    # stays incomplete and its exit code stays 3 — acceptance does not lift it.
    # Restore the real datasheet trigger lifted for the synthetic board above.
    monkeypatch.setattr(cli, "unreviewed_parts", original_unreviewed)
    before_hash = hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
    real_out = tmp_path / "real_out"
    real = _checkup(FIXTURE, real_out)
    assert real["completion"]["verdict"] == "incomplete"
    assert len(real["warning_triage"]) >= 1
    real_slot = real["warning_triage"][0]
    assert _triage(
        real_out, "--key", real_slot["key"], "--verdict", "无害",
        "--reason", "工程师接受该警告风险", "--disposition", "accepted", "--by-engineer",
    ) == 0
    real_after = _read(real_out)
    assert real_after["completion"]["verdict"] == "incomplete"
    assert real_after["summary"]["exitCode"] == 3
    assert real_after["completion"]["warningDisposition"]["accepted"] == 1
    assert any("工程师接受处置" in why for why in real_after["completion"]["verdictWhy"])
    assert "工程师接受处置" in real_after["summary"]["conclusion"]
    assert hashlib.sha256(FIXTURE.read_bytes()).hexdigest() == before_hash


# ---------------------------------------------------------------------------
# 5. contextHash: stable when unchanged, reopened on verdict / context change
# ---------------------------------------------------------------------------


def test_context_hash_keeps_and_reopens(tmp_path, monkeypatch, capsys):
    _clean_board(monkeypatch)
    board, out = _board(tmp_path), tmp_path / "out"
    report = _checkup(board, out)
    keys = [slot["key"] for slot in report["warning_triage"]]
    _close_all(out, report)
    assert _triage(
        out, "--key", keys[0], "--verdict", "无害", "--reason", "工程师接受该风险",
        "--disposition", "accepted", "--by-engineer",
    ) == 0
    accepted = _read(out)
    disp = accepted["warning_triage"][0]["disposition"]
    assert accepted["completion"]["verdict"] == "complete-with-open-items"
    capsys.readouterr()

    # Same warning, same verdict: the disposition stays valid across checkup.
    rerun = _checkup(board, out)
    assert rerun["completion"]["warningDisposition"] == {
        "explained": 0, "accepted": 1, "reopened": 0, "invalid": 0,
    }
    assert rerun["completion"]["verdict"] == "complete-with-open-items"
    assert rerun["warning_triage"][0]["disposition"] == disp
    assert "自动重开" not in "\n".join(rerun["source"]["notes"])

    # The verdict changes: the old accepted entry stays in the sidecar as an
    # audit trail, but its contextHash no longer matches -> reopened.
    assert _triage(out, "--key", keys[0], "--verdict", "有益", "--reason", "改判为有益") == 0
    reopened = _read(out)
    assert reopened["completion"]["verdict"] == "complete"
    assert reopened["completion"]["warningDisposition"] == {
        "explained": 0, "accepted": 0, "reopened": 1, "invalid": 0,
    }
    summary = reopened["warningDispositionSummary"]
    assert summary["dispositioned"] == 0 and summary["reopened"] == 1
    item = summary["reopenedDispositions"][0]
    assert item["key"] == keys[0] and item["kind"] == "accepted"
    assert item["storedContextHash"] == disp["contextHash"]
    assert item["currentContextHash"] != disp["contextHash"]
    assert len(item["currentContextHash"]) == 64
    assert "disposition" not in reopened["warning_triage"][0]
    side_entry = next(entry for entry in _sidecar(out)["entries"] if entry["key"] == keys[0])
    assert side_entry["disposition"] == disp
    markdown = (out / "report.md").read_text(encoding="utf-8")
    assert "自动重开" in markdown and keys[0] in markdown

    # A fresh checkup keeps reporting the reopened record (never silently clean).
    again = _checkup(board, out)
    assert again["completion"]["verdict"] == "complete"
    assert again["completion"]["warningDisposition"] == {
        "explained": 0, "accepted": 0, "reopened": 1, "invalid": 0,
    }
    assert any("自动重开" in note for note in again["source"]["notes"])


# ---------------------------------------------------------------------------
# 6. malformed / hand-edited dispositions: disclosed, never counted
# ---------------------------------------------------------------------------


def test_invalid_hand_edited_dispositions_are_disclosed_not_counted(tmp_path, monkeypatch):
    _clean_board(monkeypatch)
    board, out = _board(tmp_path), tmp_path / "out"
    report = _checkup(board, out)
    _close_all(out, report)
    report = _read(out)
    slot0 = report["warning_triage"][0]
    valid = _valid_disposition(slot0, kind="explained")
    variants = [
        ("bad-schema", {**valid, "schema": "boardwise.triageDisposition/2"}, "schema"),
        ("bad-kind", {**valid, "kind": "dismissed"}, "kind"),
        ("blank-reason", {**valid, "reason": "   "}, "reason"),
        ("bad-hash", {**valid, "contextHash": "abc123"}, "contextHash"),
        ("uppercase-hash", {**valid, "contextHash": valid["contextHash"].upper()}, "contextHash"),
        ("missing-field", {k: v for k, v in valid.items() if k != "createdAt"}, "键集合"),
        ("extra-field", {**valid, "note": "extra"}, "键集合"),
        ("accepted-by-ai", {**valid, "kind": "accepted", "actor": "ai"}, "actor"),
        ("not-object", "explained", "对象"),
    ]
    for name, bad, needle in variants:
        entries = copy.deepcopy(_sidecar(out)["entries"])
        entries[0]["disposition"] = bad
        _write_sidecar(out, {"version": 1, "entries": entries})
        rep = _checkup(board, out)
        comp = rep["completion"]
        assert comp["verdict"] == "complete", name
        assert comp["warningDisposition"] == {
            "explained": 0, "accepted": 0, "reopened": 0, "invalid": 1,
        }, name
        summary = rep["warningDispositionSummary"]
        assert summary["invalid"] == 1 and summary["dispositioned"] == 0, name
        assert summary["invalidDispositions"][0]["key"] == slot0["key"], name
        assert needle in summary["invalidDispositions"][0]["problem"], (
            name, summary["invalidDispositions"],
        )
        assert "disposition" not in rep["warning_triage"][0], name
        assert any("disposition" in note and "拒收" in note for note in rep["source"]["notes"]), name
        kept = next(entry for entry in _sidecar(out)["entries"] if entry["key"] == slot0["key"])
        assert kept["disposition"] == bad, name


# ---------------------------------------------------------------------------
# 7. triage-batch input contract
# ---------------------------------------------------------------------------


def test_triage_batch_disposition_contract(tmp_path, monkeypatch, capsys):
    _clean_board(monkeypatch)
    board, out = _board(tmp_path), tmp_path / "out"
    report = _checkup(board, out)
    keys = [slot["key"] for slot in report["warning_triage"]]
    capsys.readouterr()

    def batch(rows: list[dict], name: str) -> int:
        path = tmp_path / f"{name}.json"
        path.write_text(
            json.dumps({"schema": "boardwise.triage-batch/1", "entries": rows}, ensure_ascii=False),
            encoding="utf-8",
        )
        return cli.main(["triage-batch", "--out", str(out), "--input", str(path)])

    before = _files(out)
    negatives = [
        ([{"key": keys[0], "verdict": "无害", "reason": "接受风险",
           "disposition": "accepted"}], "byEngineer"),
        ([{"key": keys[0], "verdict": "needs-manual", "reason": "需人工看",
           "disposition": "explained"}], "needs-manual"),
        ([{"key": keys[0], "verdict": "无害", "reason": "无害", "byEngineer": True}],
         "byEngineer"),
        ([{"key": keys[0], "verdict": "无害", "reason": "无害",
           "disposition": "dismissed"}], "disposition"),
        ([{"key": keys[0], "verdict": "无害", "reason": "无害", "disposition": "explained",
           "byEngineer": "yes"}], "byEngineer"),
    ]
    for index, (rows, needle) in enumerate(negatives):
        assert batch(rows, f"bad-{index}") == 2
        err = capsys.readouterr().err
        assert needle in err, (index, needle, err)
        assert _files(out) == before, index

    rows = [
        {"key": keys[0], "verdict": "无害", "reason": "综合判断：不影响电路",
         "disposition": "explained"},
        {"key": keys[1], "verdict": "有害", "reason": "工程师接受该风险",
         "disposition": "accepted", "byEngineer": True},
        {"key": keys[2], "verdict": "needs-manual", "reason": "来源只有合计，需人工看"},
    ]
    path = tmp_path / "valid.json"
    path.write_text(
        json.dumps({"schema": "boardwise.triage-batch/1", "entries": rows}, ensure_ascii=False),
        encoding="utf-8",
    )
    assert cli.main(["triage-batch", "--out", str(out), "--input", str(path), "--json", "-"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema"] == "boardwise.triage-batch-result/1"
    applied = {row["key"]: row for row in payload["applied"]}
    assert applied[keys[0]]["disposition"]["kind"] == "explained"
    assert applied[keys[0]]["disposition"]["actor"] == "ai"
    assert applied[keys[1]]["disposition"]["kind"] == "accepted"
    assert applied[keys[1]]["disposition"]["actor"] == "engineer"
    assert "disposition" not in applied[keys[2]]
    assert payload["warningDisposition"]["explained"] == 1
    assert payload["warningDisposition"]["accepted"] == 1

    rep = _read(out)
    comp = rep["completion"]
    assert comp["verdict"] == "complete-with-open-items"
    assert comp["warningsPendingTriage"] == 1 and comp["warningsNeedsManual"] == 1
    assert comp["warningDisposition"] == {
        "explained": 1, "accepted": 1, "reopened": 0, "invalid": 0,
    }
    slots = {slot["key"]: slot for slot in rep["warning_triage"]}
    assert slots[keys[0]]["disposition"]["actor"] == "ai"
    assert slots[keys[1]]["disposition"]["actor"] == "engineer"
    assert "disposition" not in slots[keys[2]]
    side = {entry["key"]: entry for entry in _sidecar(out)["entries"]}
    assert side[keys[0]]["disposition"]["kind"] == "explained"
    assert side[keys[1]]["disposition"]["kind"] == "accepted"
    assert "disposition" not in side[keys[2]]

    again = _checkup(board, out)
    assert again["completion"]["warningDisposition"] == {
        "explained": 1, "accepted": 1, "reopened": 0, "invalid": 0,
    }
    assert again["completion"]["verdict"] == "complete-with-open-items"
    assert again["completion"]["warningsPendingTriage"] == 1
    assert again["completion"]["warningsNeedsManual"] == 1


# ---------------------------------------------------------------------------
# 8. review finalize / --dry-run: report and sidecar must tell one story
# ---------------------------------------------------------------------------


def test_review_finalize_detects_disposition_tampering(tmp_path, capsys):
    out, _written = fc._make_review(tmp_path)
    assert cli.main(["review", "finalize", "--out", str(out), "--dry-run"]) == 0
    base_preview = json.loads(capsys.readouterr().out)
    assert base_preview["ok"] is True
    assert "warningDispositionSummary" not in base_preview

    assert _triage(
        out, "--key", "w1", "--verdict", "有益", "--reason", "工程师接受该警告风险",
        "--disposition", "accepted", "--by-engineer",
    ) == 0
    capsys.readouterr()
    accepted = _read(out)
    assert accepted["warningDispositionSummary"]["accepted"] == 1
    derived = copy.deepcopy(accepted)
    cli._derive_checkup_report_sections(derived)
    (out / "review-summary.md").write_text(fc._filled(derived), encoding="utf-8")

    assert cli.main(["review", "finalize", "--out", str(out), "--dry-run"]) == 0
    preview = json.loads(capsys.readouterr().out)
    assert preview["ok"] is True
    assert preview["warningDispositionSummary"]["accepted"] == 1
    assert preview["warningDispositionSummary"]["dispositioned"] == 1

    # Hide accepted from report.json: slots, summary and completion counts gone.
    tampered = copy.deepcopy(accepted)
    tampered.pop("warningDispositionSummary", None)
    tampered["completion"].pop("warningDisposition", None)
    for slot in tampered["warning_triage"]:
        slot.pop("disposition", None)
    fc._rewrite_report(out, tampered)
    assert cli.main(["review", "finalize", "--out", str(out), "--dry-run"]) == 1
    failed = json.loads(capsys.readouterr().out)
    assert failed["ok"] is False
    codes = {issue["code"] for issue in failed["issues"]}
    assert "triage-disposition-summary-mismatch" in codes
    assert "triage-disposition-completion-mismatch" in codes

    before = fc._files(out)
    assert cli.main(["review", "finalize", "--out", str(out)]) == 1
    text = capsys.readouterr().out
    assert "triage-disposition-summary-mismatch" in text
    assert "triage-disposition-completion-mismatch" in text
    assert fc._files(out) == before
    assert not (out / "finalize.json").exists()

    # The reverse direction: sidecar loses the disposition the report claims.
    fc._rewrite_report(out, accepted)
    sidecar_path = out / "warning-triage.json"
    sidecar_bytes = sidecar_path.read_bytes()
    sidecar = json.loads(sidecar_bytes.decode("utf-8"))
    for entry in sidecar["entries"]:
        if entry.get("key") == "w1":
            entry.pop("disposition", None)
    sidecar_path.write_text(
        json.dumps(sidecar, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    assert cli.main(["review", "finalize", "--out", str(out), "--dry-run"]) == 1
    failed_side = json.loads(capsys.readouterr().out)
    codes_side = {issue["code"] for issue in failed_side["issues"]}
    assert "triage-disposition-summary-mismatch" in codes_side
    assert "triage-disposition-completion-mismatch" in codes_side
    sidecar_path.write_bytes(sidecar_bytes)

    # Only the slot copy is missing while report summary and sidecar agree:
    # finalize trusts the sidecar, restores the slot and signs the delivery.
    slot_missing = copy.deepcopy(accepted)
    for slot in slot_missing["warning_triage"]:
        slot.pop("disposition", None)
    fc._rewrite_report(out, slot_missing)
    assert cli.main(["review", "finalize", "--out", str(out)]) == 0
    capsys.readouterr()
    final_report = _read(out)
    final_slot = next(slot for slot in final_report["warning_triage"] if slot["key"] == "w1")
    assert final_slot["disposition"]["kind"] == "accepted"
    assert final_slot["disposition"]["actor"] == "engineer"
    assert final_report["warningDispositionSummary"]["accepted"] == 1
    assert (out / "finalize.json").is_file()
