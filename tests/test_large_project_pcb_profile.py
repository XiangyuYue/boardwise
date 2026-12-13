"""B08 — the read-only profile **inside** the PCB phase.

B07 put 85.9 % of the 14-board wall clock in ``checkup``'s ``pcb`` stage and left
the question it could not answer: where inside that stage? This file pins the
answer's *contract* — not a speed-up, an opt-in observation:

* a default call is byte-identical (no ``profile`` key, no per-rule records);
* a profiled call names every PCB document and every rule it walked, with
  ``ok`` / ``error`` / ``not-run`` kept apart;
* the four measured parts fit inside the unit's own ``totalMs``;
* ``checkup --timings`` carries the profile into ``report.pcb_review.profile``
  and changes nothing else; a run without the flag carries none.

The session cache in ``tests/_pcb_cache.py`` bypasses a profiled call (the list
is filled by the walk, so a hit would leave it empty) and forwards it to the
real runner by identity; ``tests/test_pcb_review_cache.py`` pins that. These
tests therefore call the installed runner exactly as production does.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

from boardwise import cli
from boardwise.engines import pcbreview

_tests_dir = str(Path(__file__).resolve().parent)
if _tests_dir not in sys.path:
    sys.path.insert(0, _tests_dir)
import test_large_project_board_scope as helper  # noqa: E402


@pytest.fixture
def board(tmp_path):
    return helper._archive(tmp_path / "pcb.epro2", helper._stream())


class _SleepyRule:
    """A rule that spends a known amount of time so a positive ms can be pinned."""

    id = "profile-sleepy"

    def __init__(self, seconds: float) -> None:
        self.seconds = seconds

    def check(self, ctx):  # noqa: ANN001 - the rule contract is duck-typed here
        time.sleep(self.seconds)
        return []


class _BrokenRule:
    id = "profile-broken"

    def check(self, ctx):  # noqa: ANN001
        raise RuntimeError("synthetic rule failure")


def _finding_shape(findings: list) -> list[tuple]:
    return [
        (finding.rule_id, finding.message, finding.board, finding.severity)
        for finding in findings
    ]


def _parts(unit: dict) -> float:
    return (
        unit["readBoardMs"]
        + unit["readPcbModelMs"]
        + unit["crossViewMs"]
        + unit["rulesMs"]
    )


def test_default_call_has_no_profile_and_profiling_changes_nothing_else(board):
    plain_findings, plain_section = pcbreview.run_pcb_review(board)
    assert "profile" not in plain_section, "a default call must stay byte-identical"

    profile: list = []
    profiled_findings, profiled_section = pcbreview.run_pcb_review(
        board, profile_out=profile
    )

    assert profiled_section["profile"]["schema"] == pcbreview.PCB_PROFILE_SCHEMA
    assert profiled_section["profile"]["boards"] is profile
    stripped = dict(profiled_section)
    stripped.pop("profile")
    assert stripped == plain_section
    assert _finding_shape(profiled_findings) == _finding_shape(plain_findings)
    assert len(profile) == len(plain_section["boards"]) == 2


def test_every_board_and_every_rule_is_measured_inside_the_unit_total(board):
    profile: list = []
    _, section = pcbreview.run_pcb_review(board, profile_out=profile)
    rule_ids = [rule.id for rule in pcbreview.BUILTIN_PCB_RULES]

    for unit, entry in zip(section["boards"], profile):
        assert unit["title"] == entry["board"]
        assert entry["boardUuid"] == unit["boardUuid"]
        for key in (
            "readBoardMs",
            "readPcbModelMs",
            "crossViewMs",
            "rulesMs",
            "totalMs",
        ):
            assert isinstance(entry[key], (int, float)), key
            assert entry[key] >= 0, key
        assert entry["readBoardMs"] > 0, "reading a board is real work, never a fake 0"
        assert entry["readPcbModelMs"] > 0, "building the netlist view is real work"
        assert entry["totalMs"] > 0
        # Every rule is named, in list order, with a measured ms and a status.
        assert [row["id"] for row in entry["rules"]] == rule_ids
        assert all(row["status"] == "ok" for row in entry["rules"])
        assert all(
            isinstance(row["ms"], (int, float)) and row["ms"] >= 0
            for row in entry["rules"]
        )
        assert any(row["ms"] > 0 for row in entry["rules"])
        assert entry["rulesMs"] == round(
            sum(row["ms"] for row in entry["rules"]), 3
        )
        # The four windows are disjoint and inside this unit's own clock.
        assert _parts(entry) <= entry["totalMs"] + 0.05


def test_a_slow_rule_has_a_positive_share_and_a_raising_rule_is_named_error(board):
    sleepy = _SleepyRule(0.05)
    broken = _BrokenRule()
    rules = [sleepy, broken]
    profile: list = []
    _, section = pcbreview.run_pcb_review(
        board, rules=rules, profile_out=profile
    )

    rule_rows = {row["id"]: row for row in profile[0]["rules"]}
    assert rule_rows["profile-sleepy"]["status"] == "ok"
    assert rule_rows["profile-sleepy"]["ms"] >= 40.0
    assert rule_rows["profile-broken"]["status"] == "error"
    assert rule_rows["profile-broken"]["ms"] >= 0.0
    # `error` is a different statement from `not-run`, and the section agrees.
    assert "profile-broken" in section["rules_errored"]
    assert profile[0]["rulesMs"] == round(
        rule_rows["profile-sleepy"]["ms"] + rule_rows["profile-broken"]["ms"], 3
    )
    assert profile[0]["totalMs"] >= profile[0]["rulesMs"]


def test_a_unit_that_never_reaches_the_rules_leaves_them_not_run(board, monkeypatch):
    def _boom(*_args, **_kwargs):
        raise RuntimeError("synthetic cross-view failure")

    monkeypatch.setattr(pcbreview, "cross_view_section", _boom)
    profile: list = []
    with pytest.raises(RuntimeError, match="synthetic cross-view failure"):
        pcbreview.run_pcb_review(board, profile_out=profile)

    assert len(profile) == 1, "the unit is named before it is read"
    entry = profile[0]
    assert entry["readBoardMs"] >= 0.0 and entry["readPcbModelMs"] >= 0.0
    assert entry["crossViewMs"] is None and entry["rulesMs"] is None
    assert entry["totalMs"] is None, "an unfinished unit has no total"
    assert entry["rules"], "the rule list is seeded before the walk"
    assert {row["status"] for row in entry["rules"]} == {"not-run"}
    assert all(row["ms"] is None for row in entry["rules"]), "never a fake 0 ms"


def _write_cli(board, out: Path, extra: list[str]) -> tuple[int, dict]:
    code = cli.main(
        [
            "checkup",
            "--file",
            str(board),
            "--out",
            str(out),
            "--library",
            str(helper.SHELF),
            *extra,
        ]
    )
    return code, json.loads((out / "report.json").read_text(encoding="utf-8"))


def test_cli_carries_the_profile_only_with_timings(board, tmp_path):
    code_off, off = _write_cli(board, tmp_path / "off", [])
    code_on, on = _write_cli(board, tmp_path / "on", ["--timings"])

    assert "profile" not in ((off.get("pcb_review") or {}).get("profile") or {})
    assert "profile" not in (off.get("pcb_review") or {})
    assert "timing" not in off

    pcb_on = on.get("pcb_review") or {}
    prof = pcb_on.get("profile") or {}
    assert prof.get("schema") == pcbreview.PCB_PROFILE_SCHEMA
    assert len(prof["boards"]) == len(pcb_on["boards"]) == 2

    # Nothing but the profile (and the B03 timing section) moved.
    assert code_on == code_off
    assert on["completion"]["verdict"] == off["completion"]["verdict"]
    assert on["summary"]["exitCode"] == off["summary"]["exitCode"]
    assert len(on["findings"]) == len(off["findings"])
    boards_off = [dict(entry) for entry in (off.get("pcb_review") or {}).get("boards", [])]
    boards_on = [dict(entry) for entry in pcb_on["boards"]]
    assert boards_on == boards_off

    # B03's pcb.ms keeps its scope: at least the profiled units, never less.
    pcb_ms = on["timing"]["stages"]["pcb"]["ms"]
    assert pcb_ms >= sum(entry["totalMs"] for entry in prof["boards"]) - 0.05


def test_cli_timings_reports_a_broken_rule_as_error_in_the_profile(
    board, tmp_path, monkeypatch
):
    monkeypatch.setattr(
        pcbreview, "BUILTIN_PCB_RULES", [*pcbreview.BUILTIN_PCB_RULES, _BrokenRule()]
    )
    code, report = _write_cli(board, tmp_path / "broken", ["--timings"])

    pcb = report["pcb_review"]
    assert "profile-broken" in pcb["rules_errored"]
    rows = {
        row["id"]: row
        for unit in pcb["profile"]["boards"]
        for row in unit["rules"]
    }
    assert rows["profile-broken"]["status"] == "error"
    assert rows["profile-broken"]["ms"] >= 0.0
    # The rule really did not run on this board, so it is not claimed by checksRun.
    assert all(
        "profile-broken" not in entry["checksRun"] for entry in pcb["boards"]
    )
    assert code == report["summary"]["exitCode"]
