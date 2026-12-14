"""B05: the presentation-layer findings filter on ``boardwise review-read``.

Why this file exists. Large external reports drown a handful of ``ERROR`` /
``WARN`` rows in hundreds of ``param-rc-cutoff`` ``INFO`` rows, and B04's
progress/partial work made the review readable but not the *report*. B05 adds
one narrow presentation filter to the existing structured read, so a reader can
hide the noise **without re-running** ``checkup``. The contract this file pins:

* the filter is a presentation step over the payload deep copy. It never touches
  the report object, ``report.json``'s bytes or the four products beside it, and
  never re-derives a verdict, a summary or a triage count;
* with neither flag the output is byte-for-byte the pre-B05 envelope and carries
  no ``filter`` key — 「默认零变化」 is a byte assertion, not a promise;
* severities rank INFO < WARN < ERROR; a row whose severity is **unknown or
  missing** is kept and counted in ``filter.unknownSeverityKept``, never hidden
  silently (the same 「absence is not an answer」 rule as the 537D projections);
* ``--exclude-rule`` matches ``rule_id`` **verbatim**; a row without a string
  ``rule_id`` never matches; an empty id is a named exit 2;
* both flags are refused (exit 2) on every section except ``findings``;
* the triage ledger and its two counts are copied through untouched
  (``filter.triageFiltered`` is ``false``).

The synthetic report below is deliberately the size the field complaint is
about: 4 ERROR + 12 WARN + 4 INFO = 20 rows, with ``param-rc-cutoff`` appearing
at INFO *and* WARN, plus a case-different ``PARAM-RC-CUTOFF`` that must not
match. ``with_unknown=True`` adds one unrecognised severity and one row with no
severity key at all.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import pytest

from boardwise import cli
from boardwise.engines.reviewread import (
    REVIEW_READ_SCHEMA,
    filter_findings_payload,
    review_read_section,
)

REPORT_SCHEMA = "boardwise.checkup/7"

PROTECTED = ("report.json", "report.md", "board-report.md", "review-summary.md")

REPORT_MD_SENTINEL = "REPORT-MD-SENTINEL\n"
BOARD_MD_SENTINEL = "BOARD-MD-SENTINEL\n"
SUMMARY_SENTINEL = "SUMMARY-MD-SENTINEL\n"
LIVE_EVIDENCE_SENTINEL = '{"sentinel": "live-evidence"}\n'


# ---------------------------------------------------------------------------
# synthetic report
# ---------------------------------------------------------------------------


def _finding(severity: str, rule_id: str, index: int) -> dict:
    return {
        "rule": rule_id,
        "rule_id": rule_id,
        "severity": severity,
        "message": f"合成 {severity} 行 {index}",
        "locations": [f"U{index}.1"],
    }


def synthetic_report(*, with_unknown: bool = False) -> dict:
    """4 ERROR + 12 WARN + 4 INFO, with the B05 noise distribution.

    ``param-rc-cutoff`` appears on one WARN and two INFO rows; a fourth INFO row
    carries ``PARAM-RC-CUTOFF`` (different case) and must survive an exclusion.
    """
    findings: list[dict] = []
    for i in range(4):
        findings.append(_finding("ERROR", f"err-rule-{i}", i))
    for i in range(11):
        findings.append(_finding("WARN", f"warn-rule-{i}", 100 + i))
    findings.append(_finding("WARN", "param-rc-cutoff", 111))
    findings.append(_finding("INFO", "info-rule-0", 200))
    findings.append(_finding("INFO", "info-rule-1", 201))
    findings.append(_finding("INFO", "param-rc-cutoff", 202))
    findings.append(_finding("INFO", "PARAM-RC-CUTOFF", 203))
    if with_unknown:
        findings.append(_finding("MAYBE", "info-rule-9", 300))
        findings.append({"message": "合成：整行没有 severity 键", "locations": ["U9.1"]})
    return {
        "schema": REPORT_SCHEMA,
        "conclusion": {
            "verdict": "fail",
            "summary": "合成结论：4 ERROR 让这轮不能通过",
            "reasons": ["合成"],
        },
        "summary": {
            "conclusion": "合成的一句人话结论",
            "exitCode": 1,
        },
        "completion": {"verdict": "complete", "complete": True, "incomplete": False},
        "findings": findings,
        "warning_triage": [
            {
                "key": "boardwise-rule:xtal-load-caps:Y1",
                "source": "rule",
                "text": "合成的一条有文本警告",
                "verdicted": True,
                "verdict": "有害",
                "reason": "合成：文本已判",
            },
            {
                "key": "host-erc:warn",
                "source": "host-erc",
                "text": "",
                "count": 3,
                "verdict": "needs-manual",
                "reason": "合成：来源只有合计",
            },
            {
                "key": "boardwise-rule:unjudged:U9",
                "source": "rule",
                "text": "合成的一条还没人判的警告",
            },
        ],
    }


def write_out(tmp_path: Path, report: dict | None = None) -> Path:
    out = tmp_path / "out"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(
        json.dumps(
            report if report is not None else synthetic_report(),
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (out / "report.md").write_text(REPORT_MD_SENTINEL, encoding="utf-8")
    (out / "board-report.md").write_text(BOARD_MD_SENTINEL, encoding="utf-8")
    (out / "review-summary.md").write_text(SUMMARY_SENTINEL, encoding="utf-8")
    (out / "live-evidence.json").write_text(LIVE_EVIDENCE_SENTINEL, encoding="utf-8")
    return out


def hashes(out: Path) -> dict[str, str]:
    return {
        name: hashlib.sha256((out / name).read_bytes()).hexdigest()
        for name in PROTECTED
        if (out / name).exists()
    }


def run_cli(*argv: str) -> int:
    return cli.main(["review-read", *argv])


def read_stdout_json(capsys) -> dict:
    captured = capsys.readouterr()
    assert captured.err == "", captured.err
    assert captured.out.endswith("\n")
    return json.loads(captured.out)


# ---------------------------------------------------------------------------
# 1) default: no filter, byte-identical output, no `filter` key
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "section",
    ["verdict", "findings", "crossView", "coverage", "officialCli"],
)
def test_default_output_is_byte_identical_to_the_pre_b05_envelope(
    section, tmp_path, capsys
):
    report = synthetic_report()
    out = write_out(tmp_path, report)

    assert run_cli("--out", str(out), "--section", section) == 0
    captured = capsys.readouterr()
    assert captured.err == ""

    # This is exactly the pre-B05 construction: the envelope around the pure
    # projection, pretty JSON, one trailing newline.
    expected_envelope = {
        "schema": REVIEW_READ_SCHEMA,
        "section": section,
        "report": {
            "path": str((out / "report.json").resolve()),
            "schema": report["schema"],
        },
        "payload": review_read_section(report, section),
    }
    expected = json.dumps(expected_envelope, ensure_ascii=False, indent=2) + "\n"
    assert captured.out == expected


def test_default_findings_payload_has_no_filter_key(tmp_path, capsys):
    out = write_out(tmp_path)
    assert run_cli("--out", str(out), "--section", "findings") == 0
    payload = read_stdout_json(capsys)["payload"]
    assert "filter" not in payload
    assert len(payload["findings"]) == 20
    assert payload["warningsPendingTriage"] == 2
    assert payload["warningsNeedsManual"] == 1


# ---------------------------------------------------------------------------
# 2) severity filter: 4 ERROR + 12 WARN + 4 INFO
# ---------------------------------------------------------------------------


def test_min_warn_keeps_the_sixteen_error_and_warn_rows():
    payload = filter_findings_payload(
        review_read_section(synthetic_report(), "findings"), min_severity="WARN"
    )
    assert len(payload["findings"]) == 16
    assert payload["filter"] == {
        "minSeverity": "WARN",
        "excludeRules": [],
        "before": 20,
        "after": 16,
        "hiddenBySeverity": 4,
        "hiddenByRule": 0,
        "unknownSeverityKept": 0,
        "triageFiltered": False,
    }
    assert {row["severity"] for row in payload["findings"]} == {"WARN", "ERROR"}


def test_min_error_keeps_only_the_four_errors_and_min_info_keeps_all():
    base = review_read_section(synthetic_report(), "findings")

    errors = filter_findings_payload(base, min_severity="ERROR")
    assert len(errors["findings"]) == 4
    assert {row["severity"] for row in errors["findings"]} == {"ERROR"}
    assert errors["filter"]["hiddenBySeverity"] == 16

    everything = filter_findings_payload(base, min_severity="INFO")
    assert len(everything["findings"]) == 20
    assert everything["filter"]["hiddenBySeverity"] == 0


# ---------------------------------------------------------------------------
# 3) rule filter: verbatim rule_id, no rule_id never matches
# ---------------------------------------------------------------------------


def test_exclude_rule_matches_rule_id_verbatim_and_only_that_rule():
    payload = filter_findings_payload(
        review_read_section(synthetic_report(), "findings"),
        exclude_rules=["param-rc-cutoff"],
    )
    rules = [row.get("rule_id") for row in payload["findings"]]
    assert "param-rc-cutoff" not in rules
    # The upper-case spelling is a different rule id and survives (逐字匹配).
    assert "PARAM-RC-CUTOFF" in rules
    assert len(payload["findings"]) == 18
    assert payload["filter"] == {
        "minSeverity": None,
        "excludeRules": ["param-rc-cutoff"],
        "before": 20,
        "after": 18,
        "hiddenBySeverity": 0,
        "hiddenByRule": 2,
        "unknownSeverityKept": 0,
        "triageFiltered": False,
    }


def test_a_row_without_rule_id_never_matches_an_exclusion():
    base = review_read_section(synthetic_report(with_unknown=True), "findings")
    payload = filter_findings_payload(base, exclude_rules=["param-rc-cutoff"])
    assert any("rule_id" not in row for row in payload["findings"])


def test_combined_filters_hide_by_severity_first_then_by_rule():
    payload = filter_findings_payload(
        review_read_section(synthetic_report(), "findings"),
        min_severity="ERROR",
        exclude_rules=["param-rc-cutoff"],
    )
    # The two `param-rc-cutoff` rows are INFO/WARN, so severity hides them
    # first; the ERROR rows carry other rule ids and stay.
    assert len(payload["findings"]) == 4
    assert payload["filter"]["hiddenBySeverity"] == 16
    assert payload["filter"]["hiddenByRule"] == 0
    assert payload["filter"]["before"] - payload["filter"]["after"] == 16


def test_filtering_every_rule_yields_an_explicit_empty_answer():
    report = synthetic_report()
    rules = sorted({row["rule_id"] for row in report["findings"]})
    payload = filter_findings_payload(
        review_read_section(report, "findings"), exclude_rules=rules
    )
    assert payload["findings"] == []
    assert payload["filter"]["after"] == 0
    assert payload["filter"]["hiddenByRule"] == 20
    assert payload["status"] == "ok"


# ---------------------------------------------------------------------------
# 4) unknown / missing severity is kept, never hidden
# ---------------------------------------------------------------------------


def test_unknown_or_missing_severity_is_kept_and_counted():
    base = review_read_section(synthetic_report(with_unknown=True), "findings")
    assert len(base["findings"]) == 22
    payload = filter_findings_payload(base, min_severity="ERROR")
    kept = payload["findings"]
    assert len(kept) == 6  # 4 ERROR + MAYBE + no-severity row
    assert payload["filter"]["unknownSeverityKept"] == 2
    assert payload["filter"]["hiddenBySeverity"] == 16
    assert any(row.get("severity") == "MAYBE" for row in kept)
    assert any("severity" not in row for row in kept)


def test_unknown_severity_excluded_by_rule_is_not_counted_as_kept():
    base = review_read_section(synthetic_report(with_unknown=True), "findings")
    payload = filter_findings_payload(base, exclude_rules=["info-rule-9"])
    assert all(row.get("severity") != "MAYBE" for row in payload["findings"])
    assert payload["filter"]["hiddenByRule"] == 1
    assert payload["filter"]["unknownSeverityKept"] == 1, (
        "only the row with no severity key survives; the excluded MAYBE row is not kept"
    )


# ---------------------------------------------------------------------------
# 5) the triage ledger and the two counts never move
# ---------------------------------------------------------------------------


def test_triage_ledger_and_counts_are_copied_through_untouched():
    report = synthetic_report()
    base = review_read_section(report, "findings")
    payload = filter_findings_payload(base, min_severity="ERROR")
    assert payload["warning_triage"] == report["warning_triage"]
    assert payload["warning_triage"] == base["warning_triage"]
    assert payload["warningsPendingTriage"] == base["warningsPendingTriage"] == 2
    assert payload["warningsNeedsManual"] == base["warningsNeedsManual"] == 1
    assert payload["filter"]["triageFiltered"] is False


def test_the_input_payload_and_the_report_are_not_mutated():
    report = synthetic_report()
    payload = review_read_section(report, "findings")
    before_payload = copy.deepcopy(payload)
    before_report = copy.deepcopy(report)
    filter_findings_payload(
        payload, min_severity="ERROR", exclude_rules=["param-rc-cutoff"]
    )
    assert payload == before_payload
    assert report == before_report


# ---------------------------------------------------------------------------
# 6) CLI-level: report untouched, sections refuse the flags, named refusals
# ---------------------------------------------------------------------------


def test_cli_filter_changes_only_payload_and_never_the_report(tmp_path, capsys):
    report = synthetic_report()
    out = write_out(tmp_path, report)
    before = hashes(out)
    report_bytes = (out / "report.json").read_bytes()

    assert (
        run_cli("--out", str(out), "--section", "findings", "--min-severity", "WARN")
        == 0
    )
    envelope = read_stdout_json(capsys)
    payload = envelope["payload"]
    assert len(payload["findings"]) == 16
    assert payload["filter"]["before"] == 20
    assert envelope["section"] == "findings"
    assert envelope["report"]["schema"] == report["schema"]

    assert hashes(out) == before
    assert (out / "report.json").read_bytes() == report_bytes


def test_cli_writes_the_same_filtered_bytes_to_a_json_file(tmp_path, capsys):
    out = write_out(tmp_path)
    target = tmp_path / "filtered.json"
    assert (
        run_cli(
            "--out",
            str(out),
            "--section",
            "findings",
            "--exclude-rule",
            "param-rc-cutoff",
            "--json",
            str(target),
        )
        == 0
    )
    captured = capsys.readouterr()
    assert captured.out == ""
    envelope = json.loads(target.read_text(encoding="utf-8"))
    assert len(envelope["payload"]["findings"]) == 18
    assert "param-rc-cutoff" not in {
        row.get("rule_id") for row in envelope["payload"]["findings"]
    }


@pytest.mark.parametrize("section", ["verdict", "crossView", "coverage", "netlist"])
def test_filter_flags_are_exit_two_on_every_other_section(section, tmp_path, capsys):
    out = write_out(tmp_path)
    before = hashes(out)
    assert (
        run_cli("--out", str(out), "--section", section, "--min-severity", "WARN")
        == 2
    )
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "--section findings" in captured.err
    assert hashes(out) == before


@pytest.mark.parametrize("rule", ["", "   "])
def test_empty_exclude_rule_is_refused_by_name(rule, tmp_path, capsys):
    out = write_out(tmp_path)
    before = hashes(out)
    assert (
        run_cli("--out", str(out), "--section", "findings", "--exclude-rule", rule)
        == 2
    )
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "exclude-rule" in captured.err and "空" in captured.err
    assert hashes(out) == before


def test_an_unknown_min_severity_is_refused_by_the_api():
    payload = review_read_section(synthetic_report(), "findings")
    with pytest.raises(ValueError, match="未知的最低严重度"):
        filter_findings_payload(payload, min_severity="FATAL")


# ---------------------------------------------------------------------------
# 7) `--json` may not overwrite the run's own state (B04 progress / B10A partial)
# ---------------------------------------------------------------------------
#
# `review-read` refused the five protected product names from 537D1a, but a
# checkup `--out` also holds the run's durable state: B04's `progress.json` and
# B10A's resumable `report.partial-<runId>.json`. Both used to be accepted as
# `--json` targets and were replaced by the review-read envelope with exit 0,
# which destroys the progress/resume evidence behind them. These tests pin the
# gap from both sides: the two state files are ordinary writable files holding
# non-envelope bytes (so a successful write really would replace them), and the
# command now refuses them **before** the write with exit 2 and unchanged bytes.

PROGRESS_SENTINEL = '{"schema": "boardwise.checkup-progress/1", "sentinel": "progress"}\n'
PARTIAL_SENTINEL = '{"schema": "boardwise.checkup-partial/1", "sentinel": "partial"}\n'
PARTIAL_RUN_ID = "0123456789abcdef0123456789abcdef"


def test_json_refuses_to_overwrite_progress_and_partial_before_writing(
    tmp_path, capsys
):
    out = write_out(tmp_path)
    progress = out / cli.CHECKUP_PROGRESS_FILE
    partial = cli._checkup_partial_path(out, PARTIAL_RUN_ID)
    progress.write_bytes(PROGRESS_SENTINEL.encode("utf-8"))
    partial.write_bytes(PARTIAL_SENTINEL.encode("utf-8"))
    assert progress.is_file() and partial.is_file()
    # These are writable regular files (the test just wrote them), so the
    # refusal below is the command's guard — not a read-only file or a directory.
    before = {path: path.read_bytes() for path in (progress, partial)}
    assert all(not blob.startswith(b'{\n  "schema": "boardwise.review-read/1"')
               for blob in before.values())
    protected_before = hashes(out)
    report_bytes = (out / "report.json").read_bytes()

    for target in (progress, partial):
        assert (
            run_cli(
                "--out", str(out), "--section", "verdict", "--json", str(target)
            )
            == 2
        )
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "拒绝写入" in captured.err
        assert target.name in captured.err
        # Named as the run's own state, not as a generic write failure.
        assert "状态文件" in captured.err
        assert target.read_bytes() == before[target]
        assert (out / "report.json").read_bytes() == report_bytes
        assert hashes(out) == protected_before


def test_a_same_named_state_file_in_another_directory_stays_writable(
    tmp_path, capsys
):
    # The guard is about *this* run's `--out`, not about the file name in the
    # abstract: a `progress.json` somewhere else is a normal new JSON target.
    out = write_out(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    target = elsewhere / cli.CHECKUP_PROGRESS_FILE
    assert (
        run_cli("--out", str(out), "--section", "verdict", "--json", str(target))
        == 0
    )
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == ""
    envelope = json.loads(target.read_text(encoding="utf-8"))
    assert envelope["schema"] == REVIEW_READ_SCHEMA
    assert envelope["section"] == "verdict"


def test_an_ordinary_json_path_is_still_written_with_the_stdout_bytes(
    tmp_path, capsys
):
    out = write_out(tmp_path)
    assert run_cli("--out", str(out), "--section", "verdict") == 0
    stdout_blob = capsys.readouterr().out
    target = out / "verdict-projection.json"
    assert (
        run_cli("--out", str(out), "--section", "verdict", "--json", str(target))
        == 0
    )
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == ""
    assert target.read_bytes() == stdout_blob.encode("utf-8")


@pytest.mark.parametrize(
    "name",
    ["report.json", "report.md", "board-report.md", "review-summary.md",
     "live-evidence.json"],
)
def test_the_five_protected_names_are_still_refused(name, tmp_path, capsys):
    out = write_out(tmp_path)
    target = out / name
    before = target.read_bytes()
    assert (
        run_cli("--out", str(out), "--section", "verdict", "--json", str(target))
        == 2
    )
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "拒绝写入" in captured.err
    assert target.name in captured.err
    assert target.read_bytes() == before
