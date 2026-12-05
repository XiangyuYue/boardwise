"""Contract tests for the closed LCEDA CLI read-only adapter."""

from __future__ import annotations

import hashlib
import json
import subprocess
from types import SimpleNamespace

import pytest

from boardwise.lceda_cli import (
    CAPABILITY_CACHED,
    CAPABILITY_FRESH,
    CAPABILITY_SCHEMATIC,
    DOCUMENT_TYPE_SCHEMATIC,
    EVIDENCE_SCHEMA,
    OPERATION_CACHED,
    OPERATION_GET_FRESH,
    OPERATION_SCHEMATIC_FRESH,
    build_invoke_source,
    collect_drc_evidence,
    payload_sha256,
)


def _payload(*, state="passed", total=0, failed=0, violations=None):
    return {
        "state": state,
        "totalCount": total,
        "failedItems": failed,
        "violations": [] if violations is None else violations,
        "checkedAt": 1700000000000,
    }


def _value(payload, *, page="pcb-1", project="project-1", host="4.1.123"):
    return {
        "hostVersion": host,
        "identity": {
            "projectUuid": project,
            "pageUuid": page,
            "pageType": "pcb",
            "documentUuid": page,
            "documentType": 3,
        },
        "payload": payload,
    }


def _schematic_value(payload, *, page="sch-1", project="project-1", host="4.1.123"):
    return {
        "hostVersion": host,
        "identity": {
            "projectUuid": project,
            "pageUuid": page,
            "pageType": "schematic",
            "documentUuid": page,
            "documentType": DOCUMENT_TYPE_SCHEMATIC,
        },
        "payload": payload,
    }


def _runner_for(stdout, *, returncode=0, calls=None):
    def runner(argv, timeout):
        if calls is not None:
            calls.append((list(argv), timeout))
        return SimpleNamespace(stdout=stdout, stderr="", returncode=returncode)

    return runner


def _envelope(value, *, ok=True, error=None):
    row = {"ok": ok}
    if ok:
        row["value"] = value
    elif error is not None:
        row["error"] = error
    return json.dumps(row, ensure_ascii=False)


def test_fixed_sources_have_no_arbitrary_code_escape_hatch():
    cached = build_invoke_source(OPERATION_CACHED)
    fresh = build_invoke_source(OPERATION_GET_FRESH, include_groups=True)
    assert "getDrcResult" in cached
    assert "checkDetailed({includeGroups: true})" in fresh
    for source in (cached, fresh):
        assert "__CLI__.args" not in source
        assert "eval(" not in source
        assert "new Function" not in source
        assert "open(" not in source
        assert "stop(" not in source


def test_schematic_source_is_fixed_verbose_check_and_never_pcb():
    source = build_invoke_source(OPERATION_SCHEMATIC_FRESH)
    assert "sch_Drc.check(true, false, true)" in source
    assert "PCB_Drc" not in source
    assert "dmt_Schematic.getCurrentSchematicPageInfo" in source
    assert "check(false" not in source
    assert "__CLI__.args" not in source
    assert "eval(" not in source
    assert "open(" not in source
    assert "stop(" not in source


def test_schematic_fresh_preserves_error_rows_and_is_not_boardwise_verdict():
    payload = [
        {"type": "warn", "rule": "SHOWDANDLING", "primitives": [{"name": "R17"}]},
        {"type": "error", "rule": "ATTRMATCHCODE", "net": "N1"},
    ]
    calls = []
    result = collect_drc_evidence(
        "lceda-pro", "s1", OPERATION_SCHEMATIC_FRESH, cli_version="1.0.0",
        runner=_runner_for(_envelope(_schematic_value(payload)), calls=calls),
    )
    assert result["capability"] == CAPABILITY_SCHEMATIC
    assert result["coverage"] == {
        "state": "failed",
        "totalCount": 2,
        "failedItems": None,
        "violationsReturned": 2,
        "complete": True,
    }
    assert result["payload"] == payload
    assert "verdict" not in result and "exitCode" not in result
    assert "sch_Drc.check(true, false, true)" in calls[0][0][5]
    assert "PCB_Drc" not in calls[0][0][5]


def test_empty_schematic_result_is_a_complete_native_fact():
    result = collect_drc_evidence(
        "lceda-pro", "s1", OPERATION_SCHEMATIC_FRESH, cli_version="1.0.0",
        runner=_runner_for(_envelope(_schematic_value([]))),
    )
    assert result["coverage"]["complete"] is True
    assert result["coverage"]["state"] == "passed"
    assert result["coverage"]["totalCount"] == 0
    assert result["payload"] == []


def test_schematic_non_array_payload_is_not_empty_or_complete():
    result = collect_drc_evidence(
        "lceda-pro", "s1", OPERATION_SCHEMATIC_FRESH, cli_version="1.0.0",
        runner=_runner_for(_envelope(_schematic_value({"errors": []}))),
    )
    assert result["coverage"]["complete"] is False
    assert result["payload"] == {"errors": []}
    assert result["error"]["code"] == "INVALID_RESULT"
    assert result["payload"] != []


def test_schematic_operation_rejects_pcb_identity():
    result = collect_drc_evidence(
        "lceda-pro", "s1", OPERATION_SCHEMATIC_FRESH, cli_version="1.0.0",
        runner=_runner_for(_envelope(_value([]))),
    )
    assert result["error"]["code"] == "PAGE_MISMATCH"
    assert result["coverage"]["complete"] is False
    assert result["payload"] is None


def test_fresh_uses_the_exact_session_and_closed_arguments():
    calls = []
    payload = _payload(state="failed", total=1, violations=[{"ruleName": "clearance"}])
    result = collect_drc_evidence(
        r"D:\lceda-pro\lceda-pro.exe",
        "session-7",
        OPERATION_GET_FRESH,
        include_groups=True,
        cli_version="1.0.0",
        timeout_ms=1234,
        runner=_runner_for(_envelope(_value(payload)), calls=calls),
    )
    assert result["capability"] == CAPABILITY_FRESH
    assert result["operation"] == OPERATION_GET_FRESH
    argv, timeout = calls[0]
    assert argv[:4] == [r"D:\lceda-pro\lceda-pro.exe", "invoke", "--session", "session-7"]
    assert argv[-2:] == ["--timeout", "1234"]
    assert "includeGroups: true" in argv[5]
    assert "--args" not in argv and "--code-file" not in argv
    assert timeout == pytest.approx(1.234)
    assert result["coverage"]["complete"] is True
    assert result["payload"]["violations"][0]["ruleName"] == "clearance"


def test_cached_capability_and_payload_hash_are_stable():
    payload = _payload(state="passed")
    result = collect_drc_evidence(
        "lceda-pro", "s1", OPERATION_CACHED, cli_version="1.0.0",
        runner=_runner_for(_envelope(_value(payload))),
    )
    assert result["schema"] == EVIDENCE_SCHEMA
    assert result["source"] == "lceda-cli"
    assert result["pageType"] == "pcb"
    assert result["projectUuid"] == "project-1"
    assert result["pageUuid"] == "pcb-1"
    assert result["unsupported"] == []
    assert result["capability"] == CAPABILITY_CACHED
    assert result["coverage"]["complete"] is True
    expected = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    assert result["payloadSha256"] == expected == payload_sha256(payload)


@pytest.mark.parametrize("state", ["notChecked", "checking", "incomplete"])
def test_nonterminal_host_states_never_become_complete(state):
    result = collect_drc_evidence(
        "lceda-pro", "s1", OPERATION_CACHED, cli_version="1.0.0",
        runner=_runner_for(_envelope(_value(_payload(state=state)))),
    )
    assert result["coverage"]["state"] == state
    assert result["coverage"]["complete"] is False
    assert result["payload"]["violations"] == []
    assert result["error"] is None


def test_failed_items_make_even_a_failed_state_incomplete():
    payload = _payload(state="failed", total=1, failed=1, violations=[{"ruleName": "rule"}])
    result = collect_drc_evidence(
        "lceda-pro", "s1", OPERATION_GET_FRESH, cli_version="1.0.0",
        runner=_runner_for(_envelope(_value(payload))),
    )
    assert result["coverage"]["state"] == "failed"
    assert result["coverage"]["failedItems"] == 1
    assert result["coverage"]["complete"] is False
    assert "failedItems" in result["coverage"]["reason"]


def test_failed_state_with_complete_details_is_fact_not_boardwise_verdict():
    payload = _payload(state="failed", total=1, violations=[{"ruleName": "clearance"}])
    result = collect_drc_evidence(
        "lceda-pro", "s1", OPERATION_GET_FRESH, cli_version="1.0.0",
        runner=_runner_for(_envelope(_value(payload))),
    )
    assert result["coverage"]["complete"] is True
    assert result["coverage"]["state"] == "failed"
    assert "verdict" not in result
    assert "exitCode" not in result


@pytest.mark.parametrize(
    "stdout,expected_code",
    [
        (_envelope(None, ok=False, error={"code": "INCOMPLETE_RESULT", "message": "rules failed"}),
         "INCOMPLETE_RESULT"),
        ("not-json", "INVALID_ENVELOPE"),
        (json.dumps({"ok": True, "value": {"identity": {}}}), "IDENTITY_UNREADABLE"),
    ],
)
def test_transport_or_business_failures_are_not_empty_drc(stdout, expected_code):
    result = collect_drc_evidence(
        "lceda-pro", "s1", OPERATION_GET_FRESH, cli_version="1.0.0",
        runner=_runner_for(stdout),
    )
    assert result["coverage"]["complete"] is False
    assert result["payload"] is None
    assert result["payloadSha256"] is None
    assert result["error"] is not None
    assert result["error"]["code"] == expected_code
    assert result["payload"] != {"violations": []}


def test_non_pcb_focus_is_a_refusal_and_never_calls_drc():
    calls = []
    value = {
        "hostVersion": "4.1.123",
        "identity": {
            "projectUuid": "project-1",
            "pageUuid": "page-1",
            "pageType": "non-pcb",
            "documentUuid": "page-1",
            "documentType": 1,
        },
        "payload": None,
        "identityError": {"code": "PAGE_MISMATCH", "message": "not PCB"},
    }
    result = collect_drc_evidence(
        "lceda-pro", "s1", OPERATION_CACHED, cli_version="1.0.0",
        runner=_runner_for(_envelope(value), calls=calls),
    )
    assert len(calls) == 1
    assert result["error"]["code"] == "PAGE_MISMATCH"
    assert result["coverage"]["complete"] is False
    assert result["payload"] is None


def test_missing_identity_or_version_is_disclosed_not_fabricated():
    value = _value(_payload(), project=None, page=None, host=None)
    result = collect_drc_evidence(
        "lceda-pro", "s1", OPERATION_CACHED, cli_version=None,
        runner=_runner_for(_envelope(value)),
    )
    assert result["projectUuid"] is None
    assert result["pageUuid"] is None
    assert result["hostVersion"] is None
    assert result["cliVersion"] is None
    assert result["coverage"]["complete"] is False
    assert {"projectUuid", "pageUuid", "hostVersion", "cliVersion"} <= set(result["unreadable"])


def test_min_distance_and_clearance_are_preserved_in_host_units():
    violation = {"ruleName": "clearance", "minDistance": 3, "clearance": 5}
    result = collect_drc_evidence(
        "lceda-pro", "s1", OPERATION_GET_FRESH, cli_version="1.0.0",
        runner=_runner_for(_envelope(_value(_payload(state="failed", total=1, violations=[violation])))),
    )
    assert result["payload"]["violations"][0]["minDistance"] == 3
    assert result["payload"]["violations"][0]["clearance"] == 5


def test_timeout_and_invalid_operation_do_not_open_or_fallback():
    def timeout_runner(argv, timeout):
        raise subprocess.TimeoutExpired(argv, timeout)

    timeout = collect_drc_evidence("lceda-pro", "s1", OPERATION_CACHED,
                                   cli_version="1.0.0", runner=timeout_runner)
    assert timeout["error"]["code"] == "REQUEST_TIMEOUT"
    assert timeout["payload"] is None
    bad = collect_drc_evidence("lceda-pro", "s1", "invoke-anything", cli_version="1.0.0",
                               runner=lambda *_: pytest.fail("runner must not be called"))
    assert bad["error"]["code"] == "UNSUPPORTED_OPERATION"
    assert bad["capability"] is None

