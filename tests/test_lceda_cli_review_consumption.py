"""701: the official LCEDA CLI DRC reading consumed by the review report.

The command under test merges **one native CLI reading** into an existing
`checkup` report as `report.officialCli` and touches nothing else. Two promises
are the whole point and both are pinned here:

* a reading the report cannot be reconciled with costs **zero runner calls** and
  leaves `report.json` byte-identical (the refusal must be free);
* the merge changes no verdict-bearing field — `completion`, `summary`,
  `conclusion`, `evidence`, `findings`, `warning_triage`, `drc`, `schema` — even
  when the native reading is incomplete.

The official CLI is never launched: `cli._LCEDA_CLI_RUNNER` is replaced with a
fake that answers the two fixed adapter scripts, exactly like the existing
`tests/test_lceda_cli_surface.py` harness.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from boardwise import cli
from boardwise.engines import officialcli
from boardwise.engines.reviewread import review_read_section
from boardwise.lceda_cli import (
    OPERATION_SCHEMATIC_FRESH,
    OPERATION_SCHEMATIC_NETLIST,
    OPERATION_SCHEMATIC_RENDER,
    build_identity_source,
    build_invoke_source,
    payload_sha256,
)


# --------------------------------------------------------------------------
# fixtures: a verified-looking installation, a synthetic report, a fake runner
# --------------------------------------------------------------------------
def install_tree(root: Path) -> Path:
    app = root / "resources" / "app"
    app.mkdir(parents=True)
    exe = root / "lceda-pro.exe"
    exe.write_bytes(b"fake executable; never run")
    (root / "version").write_text("v41.test\n", encoding="utf-8")
    (app / "package.json").write_text(
        json.dumps({"name": "client.pro.lceda.cn", "version": "4.1.test"}),
        encoding="utf-8",
    )
    return exe


def synthetic_report(*, project_uuid: str | None = "proj-synthetic") -> dict:
    source = {"tier": "project-archive", "name": "SYNTH"}
    if project_uuid is not None:
        source["project"] = {"projectUuid": project_uuid, "name": "SYNTH"}
    return {
        "schema": "boardwise.checkup/7",
        "toolVersion": "test",
        "source": source,
        "model": {"components": 1, "nets": 1, "designators": ["R1"]},
        "summary": {
            "exitCode": 1,
            "conclusion": "1 项 ERROR",
            "errorCount": 1,
            "warnCount": 1,
            "infoCount": 0,
        },
        "conclusion": {
            "verdict": "incomplete",
            "exitCode": 1,
            "mayClaimPassed": False,
            "mayQuotePassed": False,
            "oneLiner": "1 项 ERROR",
            "blockers": ["1 项 ERROR"],
        },
        "completion": {
            "verdict": "incomplete",
            "warningsPendingTriage": 1,
            "warningsNeedsManual": 0,
            "verdictWhy": ["1 项 ERROR"],
            "coverage": {"modelEmpty": False, "checksRun": ["synthetic"]},
        },
        "findings": [
            {
                "rule": "synthetic-rule",
                "severity": "ERROR",
                "message": "合成 finding",
                "locations": ["R1.1"],
            }
        ],
        "warning_triage": [],
        "drc": {
            "state": "failed",
            "violations": [{"rule": "synthetic-drc"}],
            "totalCount": 1,
        },
        "evidence": {
            "schema": "boardwise.evidence/1",
            "channels": {},
        },
    }


def write_report(out: Path, report: dict) -> Path:
    """Write the report **through the real writer**, like `checkup` does.

    `_write_checkup_report` derives `board_report`/`conclusion`, so a report
    handed to the merge has already been through it. Normalising here is what
    makes the immutability assertion meaningful: the command must change none of
    those derived fields either.
    """
    out.mkdir(parents=True, exist_ok=True)
    path = out / "report.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    cli._write_checkup_report(out, json.loads(path.read_text(encoding="utf-8")))
    return path


def envelope(value: dict) -> str:
    return json.dumps({"ok": True, "value": value})


def identity_value(*, project: str = "proj-synthetic", page: str = "page-1",
                   page_type: str = "pcb") -> dict:
    return {
        "hostVersion": "4.1.123",
        "identity": {
            "projectUuid": project,
            "pageUuid": page,
            "pageType": page_type,
            "documentUuid": page,
            "documentType": 3 if page_type == "pcb" else 1,
        },
    }


def drc_value(*, project: str = "proj-synthetic", page: str = "page-1",
              page_type: str = "pcb", payload: object = None) -> dict:
    value = identity_value(project=project, page=page, page_type=page_type)
    value["payload"] = (
        {"state": "passed", "totalCount": 0, "failedItems": 0, "violations": []}
        if payload is None
        else payload
    )
    return value


class FakeRunner:
    """Answers the adapter's two fixed scripts; records every call."""

    def __init__(self, *, page_type: str = "pcb", drc: dict | None = None,
                 preflight: dict | None = None) -> None:
        self.calls: list[list[str]] = []
        self.identity_script = build_identity_source(page_type)
        self.drc = drc if drc is not None else drc_value(page_type=page_type)
        self.preflight = preflight if preflight is not None else identity_value(
            page_type=page_type
        )

    def __call__(self, argv, timeout_seconds):  # noqa: ARG002 - adapter signature
        self.calls.append(list(argv))
        if self.identity_script in argv:
            return SimpleNamespace(stdout=envelope(copy.deepcopy(self.preflight)),
                                   stderr="", returncode=0)
        return SimpleNamespace(stdout=envelope(copy.deepcopy(self.drc)),
                               stderr="", returncode=0)


@pytest.fixture()
def review_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A report directory plus a stubbed `board-report.md` writer.

    `_write_board_report` is not this batch's subject and its renderer walks
    sections a synthetic report does not carry; the command's own product path is
    still exercised for `report.json` and `report.md`, which are the two files
    this section must appear in.
    """
    out = tmp_path / "review"
    out.mkdir()
    monkeypatch.setattr(cli, "_write_board_report", lambda *_a, **_k: None)
    return out


def run_command(out: Path, exe: Path, *extra: str) -> int:
    argv = [
        "review-official-evidence",
        "--out", str(out),
        "--cli", str(exe),
        "--session", "session-1",
        "--page", "page-1",
    ]
    if "--kind" not in extra:
        argv += ["--kind", "pcb"]
    argv += list(extra)
    return cli.main(argv)


def snapshot(report: dict) -> dict:
    return {
        key: copy.deepcopy(report.get(key))
        for key in (
            "schema", "source", "summary", "conclusion", "completion",
            "findings", "warning_triage", "drc", "evidence", "model",
        )
    }


# --------------------------------------------------------------------------
# 1. the complete cached PCB reading
# --------------------------------------------------------------------------
def test_pcb_cached_merge_is_exit0_and_changes_no_verdict_field(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    exe = install_tree(tmp_path / "install")
    report = synthetic_report()
    write_report(review_dir, report)
    before = snapshot(json.loads((review_dir / "report.json").read_text(encoding="utf-8")))
    runner = FakeRunner()
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)

    code = run_command(review_dir, exe)

    assert code == 0, capsys.readouterr()
    saved = json.loads((review_dir / "report.json").read_text(encoding="utf-8"))
    assert snapshot(saved) == before, "officialCli must not move any verdict field"
    section = saved[officialcli.OFFICIAL_CLI_KEY]
    assert section["schema"] == officialcli.OFFICIAL_CLI_SCHEMA
    assert section["source"] == "lceda-cli"
    assert section["identity"] == {
        "officialProjectUuid": "proj-synthetic",
        "officialPageUuid": "page-1",
        "reportProjectUuid": "proj-synthetic",
        "verifiedAgainstReport": True,
    }
    assert section["notAttempted"] == ["netlist", "render"]
    (row,) = section["sources"]
    assert row["kind"] == "pcb" and row["mode"] == "cached"
    assert row["complete"] is True
    capture = row["captureFile"]
    blob = (review_dir / capture["file"]).read_bytes()
    assert len(blob) == capture["bytes"]
    assert hashlib.sha256(blob).hexdigest() == capture["sha256"]
    # the guarded markdown section really rendered
    markdown = (review_dir / "report.md").read_text(encoding="utf-8")
    assert "官方 CLI 原生证据（officialCli）" in markdown
    assert capture["sha256"] in markdown
    # preflight then one DRC read: exactly two runner calls
    assert len(runner.calls) == 2


# --------------------------------------------------------------------------
# 2. a project the report does not confirm: exit 2, zero calls, no write
# --------------------------------------------------------------------------
def test_project_conflict_is_exit2_with_zero_runner_and_untouched_report(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    exe = install_tree(tmp_path / "install")
    write_report(review_dir, synthetic_report(project_uuid="proj-a"))
    before = (review_dir / "report.json").read_bytes()
    report_md = review_dir / "report.md"
    runner = FakeRunner()
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)

    code = run_command(review_dir, exe, "--project", "proj-b")

    assert code == 2
    assert runner.calls == [], "a refused project must cost zero official CLI calls"
    assert (review_dir / "report.json").read_bytes() == before
    assert not report_md.exists()
    assert not list(review_dir.glob("lceda-cli-evidence-*.json"))
    assert "不一致" in capsys.readouterr().err


# --------------------------------------------------------------------------
# 3. no report project uuid: collect, but never claim verification (exit 1)
# --------------------------------------------------------------------------
def test_missing_report_project_uuid_collects_but_is_exit1(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    exe = install_tree(tmp_path / "install")
    write_report(review_dir, synthetic_report(project_uuid=None))
    runner = FakeRunner(drc=drc_value(project="other-project"))
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)

    code = run_command(review_dir, exe)

    assert code == 1, capsys.readouterr()
    # no project to preflight against: the DRC read is the only call
    assert len(runner.calls) == 1
    saved = json.loads((review_dir / "report.json").read_text(encoding="utf-8"))
    identity = saved[officialcli.OFFICIAL_CLI_KEY]["identity"]
    assert identity["reportProjectUuid"] is None
    assert identity["officialProjectUuid"] == "other-project"
    assert identity["verifiedAgainstReport"] is False
    assert list(review_dir.glob("lceda-cli-evidence-*.json")), "the reading still lands"


# --------------------------------------------------------------------------
# 4. an incomplete native reading: exit 1, capture and merge still land
# --------------------------------------------------------------------------
def test_incomplete_reading_is_exit1_and_still_merged(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    exe = install_tree(tmp_path / "install")
    write_report(review_dir, synthetic_report())
    # totalCount 2 but one violation returned and no failedItems: not complete.
    runner = FakeRunner(drc=drc_value(payload={
        "state": "failed", "totalCount": 2, "failedItems": None,
        "violations": [{"rule": "x"}],
    }))
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)

    code = run_command(review_dir, exe)

    assert code == 1, capsys.readouterr()
    saved = json.loads((review_dir / "report.json").read_text(encoding="utf-8"))
    (row,) = saved[officialcli.OFFICIAL_CLI_KEY]["sources"]
    assert row["complete"] is False
    assert row["coverage"]["totalCount"] == 2
    assert (review_dir / row["captureFile"]["file"]).is_file()
    assert "incomplete" in capsys.readouterr().err


# --------------------------------------------------------------------------
# 5. broken vs absent report
# --------------------------------------------------------------------------
def test_broken_report_is_exit2_and_absent_report_is_exit3(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    exe = install_tree(tmp_path / "install")
    runner = FakeRunner()
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)

    assert run_command(review_dir, exe) == 3  # no report.json at all
    assert runner.calls == []
    (review_dir / "report.json").write_text("{not json", encoding="utf-8")
    assert run_command(review_dir, exe) == 2
    assert runner.calls == []
    assert capsys.readouterr().err


# --------------------------------------------------------------------------
# 6. repeated / fresh readings: dedupe by triple, files preserved
# --------------------------------------------------------------------------
def test_repeated_and_fresh_readings_are_preserved_and_split(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    exe = install_tree(tmp_path / "install")
    write_report(review_dir, synthetic_report())
    first = FakeRunner()
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", first)
    assert run_command(review_dir, exe) == 0

    # a second cached reading with a *different* payload: a new capture file,
    # the old one kept, the older row moved to superseded[]
    second = FakeRunner(drc=drc_value(payload={
        "state": "failed", "totalCount": 1, "failedItems": 0,
        "violations": [{"rule": "one"}],
    }))
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", second)
    assert run_command(review_dir, exe) == 0

    # and one fresh reading for the same page: cached/fresh stay apart
    fresh = FakeRunner(drc=drc_value(payload={
        "state": "passed", "totalCount": 0, "failedItems": 0, "violations": [],
    }))
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", fresh)
    assert run_command(review_dir, exe, "--mode", "get-fresh", "--include-groups") == 0

    saved = json.loads((review_dir / "report.json").read_text(encoding="utf-8"))
    section = saved[officialcli.OFFICIAL_CLI_KEY]
    keys = [(row["kind"], row["mode"], row["pageUuid"]) for row in section["sources"]]
    assert keys == [("pcb", "cached", "page-1"), ("pcb", "get-fresh", "page-1")]
    assert len({row["checkedAt"] for row in section["sources"]}) == 2
    assert len(section["superseded"]) == 1  # the replaced cached row, not deleted
    assert section["superseded"][0]["checkedAt"] != section["sources"][0]["checkedAt"]
    assert [row["mode"] for row in section["byMode"]["cached"]] == ["cached"]
    assert [row["mode"] for row in section["byMode"]["get-fresh"]] == ["get-fresh"]
    assert len(list(review_dir.glob("lceda-cli-evidence-*.json"))) == 3


def test_identical_capture_bytes_are_never_rewritten(tmp_path: Path) -> None:
    payload = {
        "schema": officialcli.OFFICIAL_CLI_SCHEMA,
        "source": "lceda-cli",
        "checkedAt": "2026-01-01T00:00:00+00:00",
        "kind": "pcb", "mode": "cached", "pageUuid": "page-1",
        "includeGroups": False,
    }
    out = tmp_path / "out"
    out.mkdir()
    capture, reused = officialcli.write_capture(out, payload)
    assert reused is False
    path = out / capture["file"]
    stamp = path.stat().st_mtime_ns
    same, reused_again = officialcli.write_capture(out, payload)
    assert reused_again is True
    assert same == capture
    assert path.stat().st_mtime_ns == stamp
    # a *different* payload (another checkedAt) is a different file
    other = dict(payload, checkedAt="2026-01-02T00:00:00+00:00")
    capture2, _ = officialcli.write_capture(out, other)
    assert capture2["file"] != capture["file"]
    assert len(list(out.glob("lceda-cli-evidence-*.json"))) == 2


# --------------------------------------------------------------------------
# 7. the evidence merge rewrite keeps officialCli
# --------------------------------------------------------------------------
def test_evidence_merge_rewrite_keeps_official_cli(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    exe = install_tree(tmp_path / "install")
    write_report(review_dir, synthetic_report())
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", FakeRunner())
    assert run_command(review_dir, exe) == 0
    saved = json.loads((review_dir / "report.json").read_text(encoding="utf-8"))
    capture = saved[officialcli.OFFICIAL_CLI_KEY]["sources"][0]["captureFile"]

    # The rewrite path `review-evidence` uses after its own merge.
    cli._write_checkup_report(review_dir, saved)
    cli._write_checkup_markdown(review_dir, saved)

    again = json.loads((review_dir / "report.json").read_text(encoding="utf-8"))
    assert again[officialcli.OFFICIAL_CLI_KEY]["sources"][0]["captureFile"] == capture
    assert (review_dir / capture["file"]).is_file()
    assert capture["sha256"] in (review_dir / "report.md").read_text(encoding="utf-8")


# --------------------------------------------------------------------------
# 8. review-read: the new section and the capture in artifacts
# --------------------------------------------------------------------------
def test_review_read_serves_official_cli_and_verifies_the_capture(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    exe = install_tree(tmp_path / "install")
    write_report(review_dir, synthetic_report())
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", FakeRunner())
    assert run_command(review_dir, exe) == 0
    saved = json.loads((review_dir / "report.json").read_text(encoding="utf-8"))

    payload = review_read_section(saved, "officialCli")
    assert payload["status"] == "ok"
    assert payload["notAttempted"] == ["netlist", "render"]
    (row,) = payload["sources"]
    assert row["kind"] == "pcb" and row["mode"] == "cached"
    # missing section is an explicit absence, never "nothing found"
    missing = review_read_section(synthetic_report(), "officialCli")
    assert missing["status"] == "missing" and missing["section"] is None
    assert "未采集" in missing["note"]

    artifacts = review_read_section(saved, "artifacts")
    rows = [
        row for row in artifacts["artifacts"]
        if row["source"] == "officialCli.sources.captureFile"
    ]
    assert len(rows) == 1
    verified = cli._review_read_artifacts_payload(artifacts, review_dir)
    row = next(
        item for item in verified["artifacts"]
        if item["source"] == "officialCli.sources.captureFile"
    )
    assert row["error"] is None
    assert row["bytesMatch"] is True
    assert row["sha256Matches"] is True

    # tampering with the capture is a contradiction, not silence
    capture = saved[officialcli.OFFICIAL_CLI_KEY]["sources"][0]["captureFile"]
    (review_dir / capture["file"]).write_bytes(b"{}\n")
    tampered = cli._review_read_artifacts_payload(
        review_read_section(saved, "artifacts"), review_dir
    )
    row = next(
        item for item in tampered["artifacts"]
        if item["source"] == "officialCli.sources.captureFile"
    )
    assert row["error"] in {"bytes-mismatch", "sha256-mismatch"}


# --------------------------------------------------------------------------
# 9. closed flag vocabulary
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    "extra",
    [
        ["--kind", "schematic", "--mode", "cached"],   # schematic has no mode
        ["--include-groups"],                          # groups need get-fresh
        ["--kind", "schematic", "--include-groups"],   # schematic has no groups
    ],
)
def test_illegal_flag_combinations_are_exit2_before_the_runner(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys, extra: list[str],
) -> None:
    exe = install_tree(tmp_path / "install")
    write_report(review_dir, synthetic_report())
    runner = FakeRunner()
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)

    code = run_command(review_dir, exe, *extra)

    assert code == 2
    assert runner.calls == []
    assert capsys.readouterr().err


def test_preflight_failure_json_write_error_is_exit_two_not_three(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A preflight answer is exit 3, but failing to write that answer is exit 2."""
    exe = install_tree(tmp_path / "install")
    write_report(review_dir, synthetic_report())
    report_path = review_dir / "report.json"
    before = report_path.read_bytes()
    runner = FakeRunner(preflight=identity_value(project="different-project"))
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)

    code = run_command(
        review_dir, exe, "--json", str(tmp_path / "missing-parent" / "result.json"),
    )

    assert code == 2
    assert len(runner.calls) == 1, "only the identity read may run"
    assert report_path.read_bytes() == before
    assert list(review_dir.glob("lceda-cli-evidence-*.json")) == []


NETLIST_TEXT = "[\nR1\nSYNTHETIC_PRIVATE_NETLIST_负控\n]\n"
NETLIST_FLAGS = ("--kind", "schematic", "--channel", "netlist")


def test_native_netlist_report_cites_only_local_text_and_preserves_the_report(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys,
) -> None:
    exe = install_tree(tmp_path / "install")
    path = write_report(review_dir, synthetic_report())
    previous = json.loads(path.read_text(encoding="utf-8"))
    previous["conclusion"]["oneLiner"] = "verdict sentinel: do not derive this again"
    path.write_text(json.dumps(previous, ensure_ascii=False), encoding="utf-8")
    (review_dir / "board-report.md").write_bytes(b"previous board report")
    (review_dir / "review-summary.md").write_bytes(b"manual notes")
    value = identity_value(page_type="schematic")
    value["payload"] = NETLIST_TEXT
    runner = FakeRunner(page_type="schematic", drc=value)
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    receipt = tmp_path / "answer.json"

    assert run_command(review_dir, exe, *NETLIST_FLAGS, "--json", str(receipt)) == 0
    assert len(runner.calls) == 3
    native_source = build_invoke_source(OPERATION_SCHEMATIC_NETLIST)
    drc_source = build_invoke_source(OPERATION_SCHEMATIC_FRESH)
    assert runner.identity_script in runner.calls[0] and runner.identity_script in runner.calls[2]
    assert native_source in runner.calls[1]
    assert all(drc_source not in argv for argv in runner.calls)
    answer = json.loads(receipt.read_text(encoding="utf-8"))
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert {key: value for key, value in saved.items() if key != "officialCli"} == previous
    assert (review_dir / "board-report.md").read_bytes() == b"previous board report"
    assert (review_dir / "review-summary.md").read_bytes() == b"manual notes"
    section = review_read_section(saved, "officialCli")
    assert section["notAttempted"] == answer["notAttempted"] == ["render"]
    assert section["section"]["byMode"] == {"cached": [], "get-fresh": []}
    expected_payload = {"format": "Protel2", "text": NETLIST_TEXT}
    expected_summary = {
        "format": "Protel2", "textBytes": len(NETLIST_TEXT.encode("utf-8")),
        "payloadSha256": payload_sha256(expected_payload),
    }
    (row,) = section["sources"]
    assert row["netlist"] == expected_summary
    assert (row["kind"], row["mode"], row["pageUuid"]) == ("schematic", "protel2", "page-1")
    assert answer["evidence"]["payload"] == {
        key: value for key, value in expected_summary.items() if key != "payloadSha256"
    }
    assert answer["postflight"]["coverage"]["complete"] is True
    capture = review_dir / row["captureFile"]["file"]
    assert json.loads(capture.read_bytes())["evidence"]["payload"] == expected_payload
    for text in (
        path.read_text(encoding="utf-8"), receipt.read_text(encoding="utf-8"),
        (review_dir / "report.md").read_text(encoding="utf-8"), capsys.readouterr().out,
    ):
        assert "SYNTHETIC_PRIVATE_NETLIST" not in text
        assert "stdoutBase64" not in text
    assert "不声明网表只含该页" in (review_dir / "report.md").read_text(encoding="utf-8")

    # An explicit or default DRC read on this same page cannot replace the netlist.
    drc_runner = FakeRunner(page_type="schematic", drc=drc_value(page_type="schematic", payload=[]))
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", drc_runner)
    implicit = tmp_path / "implicit.json"
    explicit = tmp_path / "explicit.json"
    assert run_command(review_dir, exe, "--kind", "schematic", "--json", str(implicit)) == 0
    assert run_command(review_dir, exe, "--kind", "schematic", "--channel", "drc",
                       "--json", str(explicit)) == 0
    implicit_result, explicit_result = map(lambda p: json.loads(p.read_bytes()), (implicit, explicit))
    assert implicit_result.keys() == explicit_result.keys()
    assert "channel" not in implicit_result and "postflight" not in implicit_result
    assert implicit_result["evidence"] == explicit_result["evidence"]
    assert drc_runner.calls[:3] == drc_runner.calls[3:]
    current = json.loads(path.read_text(encoding="utf-8"))
    drc_section = current["officialCli"]
    assert drc_section["sources"][0] == row
    assert len(drc_section["sources"]) == 2
    assert len(drc_section["superseded"]) == 1
    assert drc_section["byMode"]["get-fresh"] == [drc_section["sources"][1]]
    assert drc_section["notAttempted"] == ["render"]
    assert len(drc_runner.calls) == 6

    artifacts = review_read_section(current, "artifacts")

    def artifact_row():
        return next(
            item for item in cli._review_read_artifacts_payload(artifacts, review_dir)["artifacts"]
            if item["channel"] == "schematic/protel2"
        )

    assert artifact_row()["sha256Matches"] is True
    capture.write_bytes(capture.read_bytes().replace(b"SYNTHETIC_PRIVATE_NETLIST", b"corrupted"))
    assert artifact_row()["error"] in {"bytes-mismatch", "sha256-mismatch"}


@pytest.mark.parametrize("when", ["preflight", "netlist", "postflight"])
def test_native_netlist_identity_drift_never_merges(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, when: str,
) -> None:
    from boardwise import lceda_cli

    exe = install_tree(tmp_path / "install")
    path = write_report(review_dir, synthetic_report())
    original = path.read_bytes()
    good = identity_value(page_type="schematic")
    bad = identity_value(page="page-other", page_type="schematic")
    good["payload"] = NETLIST_TEXT
    runner = FakeRunner(page_type="schematic", preflight=bad if when == "preflight" else good, drc=good)

    def run(argv, timeout):
        if when == "postflight" and len(runner.calls) == 2:
            runner.preflight = bad
        return runner(argv, timeout)

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", run)
    if when == "netlist":
        # Bypass adapter checks: the consumer must independently reject an
        # apparently complete reading for another page, even if postflight is good.
        monkeypatch.setattr(
            lceda_cli, "collect_schematic_netlist_evidence",
            lambda *args, **kwargs: {
                "projectUuid": "proj-synthetic", "pageUuid": "page-other", "pageType": "schematic",
                "coverage": {"complete": True, "textBytes": len(NETLIST_TEXT.encode("utf-8"))},
                "payload": {"format": "Protel2", "text": NETLIST_TEXT},
                "payloadSha256": payload_sha256({"format": "Protel2", "text": NETLIST_TEXT}),
            },
        )
    receipt = tmp_path / "answer.json"
    assert run_command(review_dir, exe, *NETLIST_FLAGS, "--json", str(receipt)) == 3
    assert len(runner.calls) == (3 if when == "postflight" else 1)
    assert path.read_bytes() == original
    assert not list(review_dir.glob("lceda-cli-evidence-*.json"))
    answer = json.loads(receipt.read_bytes())
    assert answer["stage"] == when and answer["evidence"] is None
    assert NETLIST_TEXT not in receipt.read_text(encoding="utf-8")


@pytest.mark.parametrize("when", ["evidence", "postflight"])
def test_schematic_drc_identity_drift_never_merges(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, when: str,
) -> None:
    exe = install_tree(tmp_path / "install")
    path = write_report(review_dir, synthetic_report())
    original = path.read_bytes()
    good_identity = identity_value(page_type="schematic")
    bad_identity = identity_value(page="page-other", page_type="schematic")
    good_drc = drc_value(page_type="schematic", payload=[])
    bad_drc = drc_value(page="page-other", page_type="schematic", payload=[])
    runner = FakeRunner(
        page_type="schematic",
        preflight=good_identity,
        drc=good_drc if when == "postflight" else bad_drc,
    )

    def run(argv, timeout):
        if when == "postflight" and len(runner.calls) == 2:
            runner.preflight = bad_identity
        return runner(argv, timeout)

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", run)
    receipt = tmp_path / "answer.json"
    assert run_command(review_dir, exe, "--kind", "schematic", "--json", str(receipt)) == 3
    assert len(runner.calls) == (3 if when == "postflight" else 2)
    assert path.read_bytes() == original
    assert not list(review_dir.glob("lceda-cli-evidence-*.json"))
    answer = json.loads(receipt.read_bytes())
    assert answer["evidence"] is None
    assert answer["complete"] is False
    assert answer["verifiedAgainstReport"] is False


def test_native_netlist_missing_payload_does_not_record_a_complete_reading(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys,
) -> None:
    exe = install_tree(tmp_path / "install")
    path = write_report(review_dir, synthetic_report())
    value = identity_value(page_type="schematic")
    value["netlistError"] = {"code": "NETLIST_UNREADABLE", "message": "SYNTHETIC_PRIVATE_NETLIST"}
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", FakeRunner(page_type="schematic", drc=value))
    answer = tmp_path / "answer.json"
    assert run_command(review_dir, exe, *NETLIST_FLAGS, "--json", str(answer)) == 1
    assert json.loads(answer.read_bytes())["evidence"]["error"]["code"] == "NETLIST_UNREADABLE"
    row, = json.loads(path.read_bytes())["officialCli"]["sources"]
    assert row["complete"] is False and row["netlist"]["textBytes"] is None
    assert json.loads(path.read_bytes())["officialCli"]["notAttempted"] == ["render"]
    for text in (capsys.readouterr().err, answer.read_text(encoding="utf-8"),
                 path.read_text(encoding="utf-8"), (review_dir / "report.md").read_text(encoding="utf-8")):
        assert "SYNTHETIC_PRIVATE_NETLIST" not in text


@pytest.mark.parametrize("invalid", ["no-project", "pcb", "mode", "groups", "existing", "reserved"])
def test_native_netlist_invalid_inputs_refuse_before_running(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, invalid: str,
) -> None:
    exe = install_tree(tmp_path / "install")
    path = write_report(
        review_dir, synthetic_report(project_uuid=None if invalid == "no-project" else "proj-synthetic")
    )
    original = path.read_bytes()
    flags = {
        "pcb": ("--kind", "pcb", "--channel", "netlist"),
        "mode": (*NETLIST_FLAGS, "--mode", "cached"),
        "groups": (*NETLIST_FLAGS, "--include-groups"),
        "existing": (*NETLIST_FLAGS, "--json", str(path)),
        "reserved": (*NETLIST_FLAGS, "--json", str(review_dir / "lceda-cli-evidence-future.json")),
    }.get(invalid, NETLIST_FLAGS)
    runner = FakeRunner(page_type="schematic")
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    assert run_command(review_dir, exe, *flags) == 2
    assert runner.calls == []
    assert path.read_bytes() == original


# --------------------------------------------------------------------------
# native schematic render (P1): PNG artifact + JSON capture + report citation
# --------------------------------------------------------------------------
RENDER_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNgYGAAAAAEAAH2FzhVAAAAAElFTkSuQmCC"
)
RENDER_PNG_ALT = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)
RENDER_FLAGS = ("--kind", "schematic", "--channel", "render")
RENDER_SOURCE = build_invoke_source(OPERATION_SCHEMATIC_RENDER)
DRC_SCHEMATIC_SOURCE = build_invoke_source(OPERATION_SCHEMATIC_FRESH)


def render_value(*, project: str = "proj-synthetic", page: str = "page-1",
                 png: bytes = RENDER_PNG, barrier: bool = False) -> dict:
    value = identity_value(project=project, page=page, page_type="schematic")
    declared = len(png) + (1 if barrier else 0)
    value["payload"] = {
        "name": "page-1.png",
        "base64": base64.b64encode(png).decode("ascii"),
        "bytes": declared,
    }
    return value


def test_native_render_cites_png_and_json_and_never_leaks_the_image_body(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys,
) -> None:
    exe = install_tree(tmp_path / "install")
    path = write_report(review_dir, synthetic_report())
    previous = json.loads(path.read_text(encoding="utf-8"))
    previous["conclusion"]["oneLiner"] = "verdict sentinel: do not derive this again"
    path.write_text(json.dumps(previous, ensure_ascii=False), encoding="utf-8")
    (review_dir / "board-report.md").write_bytes(b"previous board report")
    (review_dir / "review-summary.md").write_bytes(b"manual notes")
    runner = FakeRunner(page_type="schematic", drc=render_value())
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    receipt = tmp_path / "answer.json"

    assert run_command(review_dir, exe, *RENDER_FLAGS, "--json", str(receipt)) == 0
    assert len(runner.calls) == 3
    assert runner.identity_script in runner.calls[0] and runner.identity_script in runner.calls[2]
    assert RENDER_SOURCE in runner.calls[1]
    assert all(DRC_SCHEMATIC_SOURCE not in argv for argv in runner.calls)

    answer = json.loads(receipt.read_text(encoding="utf-8"))
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert {key: value for key, value in saved.items() if key != "officialCli"} == previous
    assert (review_dir / "board-report.md").read_bytes() == b"previous board report"
    assert (review_dir / "review-summary.md").read_bytes() == b"manual notes"
    assert answer["channel"] == "render"
    assert answer["complete"] is True and answer["verifiedAgainstReport"] is True
    assert answer["exitCode"] == 0
    assert answer["postflight"]["coverage"]["complete"] is True

    section = review_read_section(saved, "officialCli")
    (row,) = section["sources"]
    png_sha = hashlib.sha256(RENDER_PNG).hexdigest()
    assert (row["kind"], row["mode"], row["pageUuid"]) == ("schematic", "render", "page-1")
    assert row["complete"] is True
    assert row["mediaType"] == "image/png"
    assert row["bytes"] == len(RENDER_PNG) and row["sha256"] == png_sha
    capture_file = row["captureFile"]
    artifact_file = row["artifactFile"]
    assert capture_file["file"].endswith(".json")
    assert artifact_file["file"].endswith(f"{png_sha[:16]}.png")
    assert artifact_file["bytes"] == len(RENDER_PNG)
    assert artifact_file["sha256"] == png_sha

    # Render rows are neither DRC rows nor netlist rows.
    assert section["section"]["byMode"] == {"cached": [], "get-fresh": []}
    assert section["notAttempted"] == ["netlist"]
    collected, not_attempted = officialcli.attempted_channels(section["section"])
    assert collected == ["render"] and not_attempted == ["netlist"]

    png_path = review_dir / artifact_file["file"]
    assert png_path.read_bytes() == RENDER_PNG
    capture_text = (review_dir / capture_file["file"]).read_text(encoding="utf-8")
    capture_payload = json.loads(capture_text)
    assert "artifactBase64" not in capture_text
    assert capture_payload["evidence"]["payload"] == {
        "name": "page-1.png", "mediaType": "image/png",
        "bytes": len(RENDER_PNG), "sha256": png_sha,
    }
    leaked = base64.b64encode(RENDER_PNG).decode("ascii")
    for text in (
        path.read_text(encoding="utf-8"), receipt.read_text(encoding="utf-8"),
        (review_dir / "report.md").read_text(encoding="utf-8"), capture_text,
        capsys.readouterr().out, capsys.readouterr().err,
    ):
        assert "artifactBase64" not in text
        assert leaked not in text
        assert "stdoutBase64" not in text

    markdown = (review_dir / "report.md").read_text(encoding="utf-8")
    assert "原生图片：`image/png`" in markdown
    assert artifact_file["file"] in markdown
    assert "不等于视觉通过" in markdown

    artifacts = review_read_section(saved, "artifacts")
    rows = cli._review_read_artifacts_payload(artifacts, review_dir)["artifacts"]
    by_source = {item["source"]: item for item in rows}
    assert by_source["officialCli.sources.captureFile"]["sha256Matches"] is True
    assert by_source["officialCli.sources.artifactFile"]["sha256Matches"] is True
    assert by_source["officialCli.sources.artifactFile"]["bytesOnDisk"] == len(RENDER_PNG)

    # Tampering with the PNG is named, not tolerated.
    png_path.write_bytes(RENDER_PNG[:-1] + b"\x00")
    rows = cli._review_read_artifacts_payload(
        review_read_section(saved, "artifacts"), review_dir
    )["artifacts"]
    tampered = {item["source"]: item for item in rows}["officialCli.sources.artifactFile"]
    assert tampered["error"] in {"bytes-mismatch", "sha256-mismatch"}

    # An explicit DRC read of the same page coexists with the render row.
    drc_runner = FakeRunner(page_type="schematic", drc=drc_value(page_type="schematic", payload=[]))
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", drc_runner)
    assert run_command(review_dir, exe, "--kind", "schematic") == 0
    current = json.loads(path.read_text(encoding="utf-8"))
    drc_section = current["officialCli"]
    assert [item["mode"] for item in drc_section["sources"]] == ["render", "get-fresh"]
    assert [item["mode"] for item in drc_section["byMode"]["get-fresh"]] == ["get-fresh"]
    # Render + DRC collected; the netlist was never requested, so it stays named.
    assert drc_section["notAttempted"] == ["netlist"]
    collected, not_attempted = officialcli.attempted_channels(drc_section)
    assert collected == ["drc", "render"] and not_attempted == ["netlist"]


@pytest.mark.parametrize("when", ["preflight", "render", "postflight"])
def test_native_render_identity_drift_never_merges(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, when: str,
) -> None:
    from boardwise import lceda_cli

    exe = install_tree(tmp_path / "install")
    path = write_report(review_dir, synthetic_report())
    original = path.read_bytes()
    good = render_value()
    bad = render_value(page="page-other")
    runner = FakeRunner(page_type="schematic", preflight=bad if when == "preflight" else good, drc=good)

    def run(argv, timeout):
        if when == "postflight" and len(runner.calls) == 2:
            runner.preflight = bad
        return runner(argv, timeout)

    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", run)
    if when == "render":
        monkeypatch.setattr(
            lceda_cli, "collect_schematic_render_evidence",
            lambda *args, **kwargs: {
                "projectUuid": "proj-synthetic", "pageUuid": "page-other", "pageType": "schematic",
                "payload": {"name": "page-1.png", "mediaType": "image/png",
                            "bytes": len(RENDER_PNG),
                            "sha256": hashlib.sha256(RENDER_PNG).hexdigest()},
                "coverage": {"complete": True, "available": True, "bytes": len(RENDER_PNG),
                             "sha256": hashlib.sha256(RENDER_PNG).hexdigest()},
                "artifactBase64": base64.b64encode(RENDER_PNG).decode("ascii"),
            },
        )
    receipt = tmp_path / "answer.json"
    assert run_command(review_dir, exe, *RENDER_FLAGS, "--json", str(receipt)) == 3
    assert len(runner.calls) == {"preflight": 1, "render": 1, "postflight": 3}[when]
    assert path.read_bytes() == original
    assert not list(review_dir.glob("lceda-cli-evidence-*.json"))
    assert not list(review_dir.glob("lceda-cli-artifact-*.png"))
    answer = json.loads(receipt.read_bytes())
    assert answer["channel"] == "render"
    assert answer["evidence"] is None
    assert base64.b64encode(RENDER_PNG).decode("ascii") not in receipt.read_text(encoding="utf-8")


def test_native_render_invalid_inputs_refuse_before_running(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    exe = install_tree(tmp_path / "install")
    path = write_report(review_dir, synthetic_report())
    original = path.read_bytes()
    flags = {
        "pcb": ("--kind", "pcb", "--channel", "render"),
        "mode": (*RENDER_FLAGS, "--mode", "cached"),
        "groups": (*RENDER_FLAGS, "--include-groups"),
        "existing": (*RENDER_FLAGS, "--json", str(path)),
        "reserved": (*RENDER_FLAGS, "--json", str(review_dir / "lceda-cli-artifact-future.png")),
    }
    runner = FakeRunner(page_type="schematic", drc=render_value())
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)
    for extra in flags.values():
        assert run_command(review_dir, exe, *extra) == 2
    assert runner.calls == []
    assert path.read_bytes() == original

    # No report project UUID: the render cannot be bound, so it never runs.
    (review_dir / "report.json").write_bytes(original)
    write_report(review_dir, synthetic_report(project_uuid=None))
    before = (review_dir / "report.json").read_bytes()
    assert run_command(review_dir, exe, *RENDER_FLAGS) == 2
    assert runner.calls == []
    assert (review_dir / "report.json").read_bytes() == before


def test_native_render_reuses_identical_bytes_and_refuses_a_stale_artifact(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    exe = install_tree(tmp_path / "install")
    path = write_report(review_dir, synthetic_report())
    runner = FakeRunner(page_type="schematic", drc=render_value())
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)

    first = tmp_path / "first.json"
    second = tmp_path / "second.json"
    assert run_command(review_dir, exe, *RENDER_FLAGS, "--json", str(first)) == 0
    assert run_command(review_dir, exe, *RENDER_FLAGS, "--json", str(second)) == 0
    answer_1 = json.loads(first.read_text(encoding="utf-8"))
    answer_2 = json.loads(second.read_text(encoding="utf-8"))
    # The capture is keyed by its own payload (checkedAt differs), so a second
    # collection is a new reading; the **PNG** is keyed by the image bytes and is reused.
    assert answer_1["captureFile"] != answer_2["captureFile"]
    assert answer_1["captureReused"] is False and answer_2["captureReused"] is False
    assert answer_1["artifactFile"] == answer_2["artifactFile"]
    assert answer_2["artifactReused"] is True
    section = json.loads(path.read_text(encoding="utf-8"))["officialCli"]
    assert len(section["sources"]) == 1 and len(section["superseded"]) == 1
    pngs = list(review_dir.glob("lceda-cli-artifact-*.png"))
    assert len(pngs) == 1 and pngs[0].read_bytes() == RENDER_PNG

    # A same-named file with different bytes is never overwritten and never merged.
    alt_sha = hashlib.sha256(RENDER_PNG_ALT).hexdigest()
    stale = review_dir / f"lceda-cli-artifact-schematic-render-page-1-{alt_sha[:16]}.png"
    stale.write_bytes(b"stale bytes that must not be overwritten")
    before = path.read_bytes()
    monkeypatch.setattr(
        cli, "_LCEDA_CLI_RUNNER", FakeRunner(page_type="schematic", drc=render_value(png=RENDER_PNG_ALT)),
    )
    assert run_command(review_dir, exe, *RENDER_FLAGS) == 2
    assert path.read_bytes() == before
    assert stale.read_bytes() == b"stale bytes that must not be overwritten"


def test_native_render_without_a_verified_png_is_never_complete(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    exe = install_tree(tmp_path / "install")
    path = write_report(review_dir, synthetic_report())
    runner = FakeRunner(page_type="schematic", drc=render_value(barrier=True))
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", runner)

    assert run_command(review_dir, exe, *RENDER_FLAGS) == 1
    row, = json.loads(path.read_text(encoding="utf-8"))["officialCli"]["sources"]
    assert row["complete"] is False
    assert "artifactFile" not in row
    assert not list(review_dir.glob("lceda-cli-artifact-*.png"))


def test_native_render_summary_disagreeing_with_its_bytes_is_never_merged(
    review_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys,
) -> None:
    """A forged ``coverage.complete`` must not outvote the bytes.

    The adapter-supplied envelope is replaced with one that claims a complete
    reading of PNG-A in its payload summary while ``artifactBase64`` carries
    PNG-B. Identity, coverage and the declared size/hash all look complete, so
    only the consumer's own in-memory comparison can catch it: the reading must
    decay to incomplete, cite no artifact, and never publish the base64.
    """
    from boardwise import lceda_cli

    exe = install_tree(tmp_path / "install")
    path = write_report(review_dir, synthetic_report())
    previous = json.loads(path.read_text(encoding="utf-8"))
    png_a = hashlib.sha256(RENDER_PNG).hexdigest()
    png_b = hashlib.sha256(RENDER_PNG_ALT).hexdigest()
    assert png_a != png_b
    monkeypatch.setattr(
        lceda_cli, "collect_schematic_render_evidence",
        lambda *args, **kwargs: {
            "projectUuid": "proj-synthetic", "pageUuid": "page-1", "pageType": "schematic",
            "payload": {"name": "page-1.png", "mediaType": "image/png",
                        "bytes": len(RENDER_PNG), "sha256": png_a},
            "coverage": {"complete": True, "available": True,
                         "bytes": len(RENDER_PNG), "sha256": png_a},
            "artifactBase64": base64.b64encode(RENDER_PNG_ALT).decode("ascii"),
        },
    )
    monkeypatch.setattr(cli, "_LCEDA_CLI_RUNNER", FakeRunner(page_type="schematic"))
    receipt = tmp_path / "answer.json"

    assert run_command(review_dir, exe, *RENDER_FLAGS, "--json", str(receipt)) == 1
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert {key: value for key, value in saved.items() if key != "officialCli"} == previous
    (row,) = saved["officialCli"]["sources"]
    assert row["complete"] is False
    assert "artifactFile" not in row
    assert row["error"]["code"] == "RENDER_INCOMPLETE"
    assert not list(review_dir.glob("lceda-cli-artifact-*.png"))
    assert list(review_dir.glob("lceda-cli-evidence-*.json")), "the reading is still captured"
    for text in (
        (review_dir / row["captureFile"]["file"]).read_text(encoding="utf-8"),
        receipt.read_text(encoding="utf-8"),
        path.read_text(encoding="utf-8"),
        (review_dir / "report.md").read_text(encoding="utf-8"),
        capsys.readouterr().out,
        capsys.readouterr().err,
    ):
        assert "artifactBase64" not in text
        assert base64.b64encode(RENDER_PNG_ALT).decode("ascii") not in text


# --------------------------------------------------------------------------
# 10. officialCli.superseded[]: a replaced reading still cites its files
# --------------------------------------------------------------------------
def _cited(name: str, blob: bytes, *, kind: str = "capture") -> dict:
    return {
        "file": name,
        "kind": kind,
        "bytes": len(blob),
        "sha256": hashlib.sha256(blob).hexdigest(),
    }


def _official_cli_section(rows: list[dict], *, sources: list[dict] | None = None) -> dict:
    return {
        "schema": officialcli.OFFICIAL_CLI_SCHEMA,
        "source": officialcli.OFFICIAL_CLI_SOURCE,
        "sources": list(sources or []),
        "superseded": rows,
    }


def test_review_read_verifies_every_superseded_citation(review_dir: Path) -> None:
    """superseded[] is evidence too: its capture and PNG are both verified.

    The replaced render row is not in ``sources`` any more, so a projection that
    only walks ``sources`` loses two files the report still cites. This test pins
    the order (after sources, before the standard outputs), both file kinds, the
    absent-file rows, and the row that never named a capture file at all.
    """
    (review_dir / "captures").mkdir()
    current = b'{"current": true}\n'
    old = b'{"old": true}\n'
    png = b"\x89PNG\r\n\x1a\nold reading\n"
    (review_dir / "captures" / "current.json").write_bytes(current)
    (review_dir / "captures" / "old.json").write_bytes(old)
    (review_dir / "captures" / "old.png").write_bytes(png)

    report = synthetic_report()
    report["officialCli"] = _official_cli_section(
        [
            {
                "kind": "pcb",
                "mode": officialcli.MODE_RENDER,
                "captureFile": _cited("captures/old.json", old),
                "artifactFile": _cited("captures/old.png", png, kind="image"),
            },
            {
                "kind": "pcb",
                "mode": officialcli.MODE_CACHED,
                "captureFile": _cited("captures/gone.json", b"{}\n"),
                "artifactFile": _cited("captures/gone.png", b"gone\n", kind="image"),
            },
            {"kind": "pcb", "mode": officialcli.MODE_CACHED},
        ],
        sources=[
            {
                "kind": "pcb",
                "mode": officialcli.MODE_CACHED,
                "captureFile": _cited("captures/current.json", current),
            }
        ],
    )
    before = copy.deepcopy(report)

    payload = review_read_section(report, "artifacts")
    # A projection is a read: the report object is not mutated by adding rows.
    assert json.dumps(report, sort_keys=True) == json.dumps(before, sort_keys=True)

    ordered = [row["source"] for row in payload["artifacts"]]
    assert ordered[:6] == [
        "officialCli.sources.captureFile",
        "officialCli.superseded.captureFile",
        "officialCli.superseded.artifactFile",
        "officialCli.superseded.captureFile",
        "officialCli.superseded.artifactFile",
        "officialCli.superseded.captureFile",
    ]

    verified = cli._review_read_artifacts_payload(payload, review_dir)
    assert verified["status"] == "unavailable"
    current_row, old_capture, old_png, gone_capture, gone_png, empty = (
        verified["artifacts"][:
        6]
    )
    for row in (current_row, old_capture, old_png):
        assert row["error"] is None
        assert row["exists"] is True
        assert row["bytesMatch"] is True
        assert row["sha256Matches"] is True
    for row in (gone_capture, gone_png):
        assert row["error"] == "missing"
        assert row["exists"] is False
    # The row that lost its captureFile is still a row; the CLI names the gap.
    assert empty["artifact"] == {}
    assert empty["error"] == "missing-file"
    assert empty["path"] is None
    # channel keeps the sources[] spelling: kind/mode of the row it came from.
    assert old_capture["channel"] == "pcb/render"
    assert gone_capture["channel"] == "pcb/cached"
    assert empty["channel"] == "pcb/cached"


def test_review_read_accepts_superseded_citations_that_match_the_disk(
    review_dir: Path,
) -> None:
    """A complete superseded pair is a pass, not merely an extra row."""
    (review_dir / "captures").mkdir()
    capture = b'{"replaced": true}\n'
    png = b"\x89PNG\r\n\x1a\nreplaced reading\n"
    (review_dir / "captures" / "old.json").write_bytes(capture)
    (review_dir / "captures" / "old.png").write_bytes(png)
    report = synthetic_report()
    report["officialCli"] = _official_cli_section(
        [
            {
                "kind": "pcb",
                "mode": officialcli.MODE_RENDER,
                "captureFile": _cited("captures/old.json", capture),
                "artifactFile": _cited("captures/old.png", png, kind="image"),
            }
        ]
    )

    verified = cli._review_read_artifacts_payload(
        review_read_section(report, "artifacts"), review_dir
    )
    assert verified["status"] == "ok"
    rows = [
        row
        for row in verified["artifacts"]
        if row["source"].startswith("officialCli.superseded.")
    ]
    assert [row["source"] for row in rows] == [
        "officialCli.superseded.captureFile",
        "officialCli.superseded.artifactFile",
    ]
    for row in rows:
        assert row["error"] is None
        assert row["bytesMatch"] is True
        assert row["sha256Matches"] is True
