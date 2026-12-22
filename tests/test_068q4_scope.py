"""068Q4: offline selection waivers that are scoped to a project or one run.

Only synthetic netlists and the real offline CLI are used: the R1
(FRC0805J471, value 1410R) / LED1 / J1 structure comes from
``tools.review_quality_068_cases``.  No fixture, real project or network is
touched, and ``BOARDWISE_HOME`` points at an empty directory beside the test.

The file pins, one section per test:

* a ``--save-selection`` decision is written to ``DesignIntent.decisions`` and
  reused on the same .enet path by a later ``checkup --file``;
* the same bytes at another path with the same contract do not inherit it
  (the old ``acceptedUnknown`` cannot express this);
* changing only R1's value invalidates R1's saved decision (state ``changed``)
  while LED1's decision stays applied;
* ``--waive-selection-once`` is for that run only: it does not write a contract
  and does not alter an existing one, even when that contract has a saved
  decision;
* ``--revoke`` needs no reason and restores the datasheet request;
* saving without a reason, an intent or a project file is refused;
* J1's ``connector-pinout`` obligation is not a selection request and cannot
  be waived;
* a reviewer's ``needs-datasheet.json`` mark survives a selection waiver.

Every report that still owes a datasheet is checked for the actual
``unreviewed_parts[].designator`` and ``needs_datasheet[].part`` rows, the
unchanged ``param-value-mpn-match`` WARN finding and an honest (not passed)
verdict.  Exit codes are read from the report, not forced to one number.
"""

from __future__ import annotations

import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from boardwise import cli
from boardwise.engines.checkup import TRIGGER_MARKED
from tools.review_quality_068_cases import CASES, netlist, write_json

REASON = "离线合成测试：这颗器件的选型资料本轮不需要审查"
MARK_REASON = "审查者仍要求核这颗 LED 的脚位定义"
WHO = "tester"


# ---------------------------------------------------------------------------
# synthetic inputs and running the public CLI
# ---------------------------------------------------------------------------
@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    return tmp_path


def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = cli.main(argv)
        except SystemExit as exc:  # argparse refuses misuse with SystemExit(2)
            code = exc.code if isinstance(exc.code, int) else 2
    return code, out.getvalue(), err.getvalue()


def _led_netlist(r1_value: str = "1410R") -> dict:
    """The Q1 led_matched board, with R1's value chosen by the test.

    1410R is 3.00x the 470 ohm decoded from FRC0805J471, so the base checkup
    carries one real ``param-value-mpn-match`` WARN; 470 carries none.
    """
    case = next(c for c in CASES if c.name == "led_matched")
    data = netlist(case)
    data["components"]["R1"]["props"]["Value"] = r1_value
    return data


def _write_netlist(path: Path, r1_value: str = "1410R") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, _led_netlist(r1_value))


def _checkup(out: Path, netlist_path: Path, *,
             intent: Path | None = None,
             once: tuple[tuple[str, str], ...] = ()) -> dict:
    argv = ["checkup", "--file", str(netlist_path), "--out", str(out)]
    if intent is not None:
        argv += ["--intent", str(intent)]
    for part, reason in once:
        argv += ["--waive-selection-once", part, reason]
    code, _out, err = _run(argv)
    assert code in (0, 1, 3), f"checkup exited {code}: {err}"
    assert "Traceback" not in err
    report_path = Path(out) / "report.json"
    assert report_path.is_file(), f"checkup wrote no report: {err}"
    return json.loads(report_path.read_text(encoding="utf-8"))


def _accept(netlist_path: Path, intent: Path | None, part: str, *,
            reason: str | None = REASON, who: str | None = WHO,
            revoke: bool = False) -> tuple[int, str, str]:
    argv = ["parts", "accept-unknown", part, "--save-selection"]
    if revoke:
        argv.append("--revoke")
    if reason is not None:
        argv += ["--reason", reason]
    if who:
        argv += ["--who", who]
    argv += ["--file", str(netlist_path)]
    if intent is not None:
        argv += ["--intent", str(intent)]
    return _run(argv)


def _save(netlist_path: Path, intent: Path, *parts: str) -> None:
    for part in parts:
        code, _out, err = _accept(netlist_path, intent, part)
        assert code == 0, f"saving {part} failed: {err}"
        assert "Traceback" not in err


# ---------------------------------------------------------------------------
# report readings
# ---------------------------------------------------------------------------
def _rows(report: dict, section: str) -> list[dict]:
    return [row for row in report.get(section) or [] if isinstance(row, dict)]


def _unreviewed(report: dict) -> set[str]:
    return {str(row.get("designator")) for row in _rows(report, "unreviewed_parts")}


def _needed(report: dict) -> set[str]:
    return {str(row.get("part")) for row in _rows(report, "needs_datasheet")}


def _accepted(report: dict) -> set[tuple[str, str | None]]:
    return {
        (str(row.get("designator")), row.get("scope"))
        for row in _rows(report, "accepted_unknown")
        if row.get("designator")
    }


def _decisions(report: dict) -> list[dict]:
    block = report.get("selectionScope") or {}
    decisions = block.get("decisions")
    assert isinstance(decisions, list), f"selectionScope.decisions is not a list: {block!r}"
    return [item for item in decisions if isinstance(item, dict)]


def _decision(report: dict, part: str, scope: str) -> dict:
    matches = [
        item for item in _decisions(report)
        if item.get("part") == part and item.get("scope") == scope
    ]
    assert len(matches) == 1, f"expected one {scope} decision for {part}: {matches}"
    item = matches[0]
    assert item.get("state") in ("applied", "changed", "absent", "inactive")
    return item


def _value_mpn_warnings(report: dict) -> list[dict]:
    """The R1 value/MPN WARN findings, complete except one provenance tail.

    A baseline run may pass a non-existent ``--intent``; the finding's message
    then ends in a ``；intent-missing: <contract path>`` note.  That note says
    where the contract was looked for, not anything about the electrical
    reading, so it is the only thing removed before the whole findings are
    compared field-for-field.  Every other field, and the rest of the message,
    must stay identical across waived and unwaived runs.
    """
    out = []
    for finding in _rows(report, "findings"):
        if (
            finding.get("rule_id") != "param-value-mpn-match"
            or finding.get("severity") != "WARN"
            or "R1" not in (finding.get("refs") or [])
        ):
            continue
        clean = dict(finding)
        message = str(clean.get("message") or "")
        marker = "；intent-missing"
        if marker in message:
            clean["message"] = message.split(marker, 1)[0]
        out.append(clean)
    return out


def _assert_not_passed(report: dict) -> None:
    assert report["completion"]["verdict"] != "complete"
    assert report["conclusion"]["mayQuotePassed"] is False


# ---------------------------------------------------------------------------
# project scope: saved, reused on the same path, invalidated by a value change
# ---------------------------------------------------------------------------
def test_a_saved_project_decision_is_reused_on_the_same_path(env):
    net = env / "project" / "board.enet"
    _write_netlist(net, "1410R")
    intent = env / "contracts" / "intent.json"

    baseline = _checkup(env / "out-before", net, intent=env / "missing.json")
    warnings = _value_mpn_warnings(baseline)
    assert warnings, "1410R must produce the real R1 value/MPN WARN"
    assert _unreviewed(baseline) == {"R1", "LED1", "J1"}

    _save(net, intent, "R1", "LED1")
    saved = json.loads(intent.read_text(encoding="utf-8"))
    assert saved.get("decisions"), "a saved selection belongs to DesignIntent.decisions"
    serialized = json.dumps(saved, ensure_ascii=False)
    assert "R1" in serialized and "LED1" in serialized

    keys = []
    for name in ("out-first", "out-second"):
        report = _checkup(env / name, net, intent=intent)
        assert _unreviewed(report) == {"J1"}
        assert _needed(report) == {"J1"}
        assert ("R1", "project") in _accepted(report)
        assert ("LED1", "project") in _accepted(report)
        assert _decision(report, "R1", "project")["state"] == "applied"
        assert _decision(report, "LED1", "project")["state"] == "applied"
        assert _value_mpn_warnings(report) == warnings
        _assert_not_passed(report)
        keys.append(report["selectionScope"]["projectKey"])
    assert keys[0] == keys[1]


def test_same_bytes_at_another_path_do_not_inherit_the_project_decision(env):
    net = env / "first" / "board.enet"
    _write_netlist(net, "1410R")
    intent = env / "contracts" / "intent.json"
    _save(net, intent, "R1", "LED1")
    here = _checkup(env / "out-here", net, intent=intent)
    assert ("R1", "project") in _accepted(here)
    assert _unreviewed(here) == {"J1"}

    elsewhere = env / "second" / "board.enet"
    elsewhere.parent.mkdir(parents=True, exist_ok=True)
    elsewhere.write_bytes(net.read_bytes())

    report = _checkup(env / "out-elsewhere", elsewhere, intent=intent)
    assert _unreviewed(report) == {"R1", "LED1", "J1"}
    assert _needed(report) == {"R1", "LED1", "J1"}
    assert not any(
        row.get("designator") in {"R1", "LED1"}
        for row in _rows(report, "accepted_unknown")
    )
    # A record for another project is not disclosed here at all: no decisions
    # list, no projectKey, no leak of the other project's saved entries.
    assert "selectionScope" not in report
    assert _value_mpn_warnings(report)
    _assert_not_passed(report)


def test_changing_r1_invalidates_its_decision_while_led1_stays_waived(env):
    net = env / "board.enet"
    _write_netlist(net, "470")
    intent = env / "contracts" / "intent.json"
    baseline = _checkup(env / "out-before", net, intent=env / "missing.json")
    assert not _value_mpn_warnings(baseline)
    _save(net, intent, "R1", "LED1")

    applied = _checkup(env / "out-saved", net, intent=intent)
    assert _unreviewed(applied) == {"J1"}
    assert {"R1", "LED1"} <= {part for part, _scope in _accepted(applied)}

    # Same path, same contract, same board; only R1's value changes.
    _write_netlist(net, "1410R")
    report = _checkup(env / "out-changed", net, intent=intent)
    assert _decision(report, "R1", "project")["state"] == "changed"
    assert _decision(report, "LED1", "project")["state"] == "applied"
    assert _unreviewed(report) == {"R1", "J1"}
    assert _needed(report) == {"R1", "J1"}
    assert ("LED1", "project") in _accepted(report)
    assert not any(
        row.get("designator") == "R1" for row in _rows(report, "accepted_unknown")
    )
    warnings = _value_mpn_warnings(report)
    assert len(warnings) == 1
    assert "R1" in warnings[0]["refs"]
    _assert_not_passed(report)


# ---------------------------------------------------------------------------
# one-run scope: applies now, leaves no contract behind, expires next run
# ---------------------------------------------------------------------------
def test_once_waivers_apply_only_to_their_own_run_and_write_no_contract(env):
    net = env / "board.enet"
    _write_netlist(net, "1410R")
    baseline = _checkup(env / "out-before", net)
    warnings = _value_mpn_warnings(baseline)
    assert warnings

    report = _checkup(
        env / "out-once", net,
        once=(("R1", REASON), ("LED1", REASON)),
    )
    assert _unreviewed(report) == {"J1"}
    assert _needed(report) == {"J1"}
    assert ("R1", "once") in _accepted(report)
    assert ("LED1", "once") in _accepted(report)
    assert _decision(report, "R1", "once")["state"] == "applied"
    assert _decision(report, "LED1", "once")["state"] == "applied"
    assert _value_mpn_warnings(report) == warnings
    _assert_not_passed(report)

    home = env / "home"
    assert not (home / "design-intent").exists(), "once must not create a contract"

    again = _checkup(env / "out-again", net)
    assert _unreviewed(again) == {"R1", "LED1", "J1"}
    assert _needed(again) == {"R1", "LED1", "J1"}
    assert not _accepted(again)
    assert "selectionScope" not in again
    assert not (home / "design-intent").exists()
    _assert_not_passed(again)


def test_once_never_modifies_an_existing_project_contract(env):
    net = env / "board.enet"
    _write_netlist(net, "1410R")
    intent = env / "contracts" / "intent.json"
    _save(net, intent, "R1")
    before = intent.read_bytes()

    first = _checkup(env / "out-once", net, intent=intent, once=(("LED1", REASON),))
    assert intent.read_bytes() == before
    assert ("R1", "project") in _accepted(first)
    assert ("LED1", "once") in _accepted(first)
    assert _decision(first, "R1", "project")["state"] == "applied"
    assert _decision(first, "LED1", "once")["state"] == "applied"
    assert _unreviewed(first) == {"J1"}

    second = _checkup(env / "out-next", net, intent=intent)
    assert intent.read_bytes() == before
    assert ("R1", "project") in _accepted(second)
    assert not any(
        row.get("designator") == "LED1" for row in _rows(second, "accepted_unknown")
    )
    assert _unreviewed(second) == {"LED1", "J1"}
    assert _needed(second) == {"LED1", "J1"}
    assert _decision(second, "R1", "project")["state"] == "applied"
    _assert_not_passed(second)


# ---------------------------------------------------------------------------
# revoke and explicit refusals
# ---------------------------------------------------------------------------
def test_revoke_restores_only_the_named_parts_request_without_a_reason(env):
    net = env / "board.enet"
    _write_netlist(net, "1410R")
    intent = env / "contracts" / "intent.json"
    _save(net, intent, "R1", "LED1")
    saved = _checkup(env / "out-saved", net, intent=intent)
    assert _unreviewed(saved) == {"J1"}

    code, _out, err = _accept(
        net, intent, "R1", reason=None, who=None, revoke=True,
    )
    assert code == 0, err
    assert "Traceback" not in err
    contract = json.loads(intent.read_text(encoding="utf-8"))
    assert not any(
        "R1" in json.dumps(item, ensure_ascii=False)
        for item in contract.get("decisions") or []
    )

    report = _checkup(env / "out-revoked", net, intent=intent)
    assert _unreviewed(report) == {"R1", "J1"}
    assert _needed(report) == {"R1", "J1"}
    assert ("LED1", "project") in _accepted(report)
    assert not any(
        row.get("designator") == "R1" for row in _rows(report, "accepted_unknown")
    )
    assert _decision(report, "LED1", "project")["state"] == "applied"
    assert _value_mpn_warnings(report)
    _assert_not_passed(report)


def test_saving_without_a_reason_or_an_intent_is_refused(env):
    net = env / "board.enet"
    _write_netlist(net, "1410R")
    intent = env / "contracts" / "intent.json"

    code, _out, err = _accept(net, intent, "R1", reason=None)
    assert code == 2
    assert "--reason" in err and "Traceback" not in err
    assert not intent.exists()

    code, _out, err = _accept(net, intent, "R1", reason="   ")
    assert code == 2
    assert "--reason" in err and "Traceback" not in err
    assert not intent.exists()

    code, _out, err = _accept(net, None, "R1")
    assert code == 2
    assert ("intent" in err.lower() or "合同" in err) and "Traceback" not in err
    assert not (env / "home" / "design-intent").exists()

    code, _out, err = _run([
        "parts", "accept-unknown", "R1", "--save-selection",
        "--reason", REASON, "--intent", str(intent),
    ])
    assert code == 2
    assert "Traceback" not in err
    assert not intent.exists()

    # A one-run waiver is also an authorisation: a bare ref with no reason is
    # refused by the command line before any report is written.
    out = env / "out-no-reason"
    code, _out, err = _run([
        "checkup", "--file", str(net), "--out", str(out),
        "--waive-selection-once", "R1",
    ])
    assert code == 2
    assert "Traceback" not in err
    assert not (out / "report.json").exists()


# ---------------------------------------------------------------------------
# only automatic selection requests are waivable; reviewer marks stay
# ---------------------------------------------------------------------------
def test_j1_connector_pinout_is_not_a_selection_waiver(env):
    net = env / "board.enet"
    _write_netlist(net, "1410R")
    baseline = _checkup(env / "out-before", net)
    j1 = next(
        row for row in _rows(baseline, "unreviewed_parts")
        if row.get("designator") == "J1"
    )
    assert j1.get("obligation") == "connector-pinout"

    out = env / "out-once"
    code, _stdout, err = _run([
        "checkup", "--file", str(net), "--out", str(out),
        "--waive-selection-once", "J1", REASON,
    ])
    if code == 2:
        # Refusing the request outright is also an acceptable "not waived".
        assert "Traceback" not in err
        assert not (out / "report.json").exists()
        return
    assert code in (0, 1, 3), f"checkup exited {code}: {err}"
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert "J1" in _unreviewed(report)
    row = next(r for r in _rows(report, "needs_datasheet") if r.get("part") == "J1")
    assert row.get("obligation") == "connector-pinout"
    assert ("J1", "once") not in _accepted(report)
    assert not any(
        item.get("part") == "J1" and item.get("state") == "applied"
        for item in _decisions(report)
    )
    _assert_not_passed(report)


def test_a_reviewer_mark_survives_a_once_waiver(env):
    net = env / "board.enet"
    _write_netlist(net, "1410R")
    seeded = env / "seed"
    _checkup(seeded, net)
    code, _out, err = _run([
        "need-datasheet", "--out", str(seeded),
        "--part", "LED1", "--reason", MARK_REASON,
    ])
    assert code == 0, err
    sidecar = seeded / "needs-datasheet.json"
    assert sidecar.is_file()

    out = env / "out-marked"
    out.mkdir(parents=True, exist_ok=True)
    (out / sidecar.name).write_bytes(sidecar.read_bytes())
    report = _checkup(out, net, once=(("LED1", REASON),))

    rows = [
        row for row in _rows(report, "needs_datasheet")
        if row.get("part") == "LED1"
    ]
    assert rows, "a reviewer mark must not disappear because a selection was waived"
    assert any(row.get("trigger") == TRIGGER_MARKED for row in rows)
    assert any(MARK_REASON in str(row.get("reason") or "") for row in rows)
    _assert_not_passed(report)
