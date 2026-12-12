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

import copy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from boardwise import cli
from boardwise.engines import officialcli
from boardwise.engines.reviewread import review_read_section
from boardwise.lceda_cli import build_identity_source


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
