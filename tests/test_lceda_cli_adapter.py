"""Contract tests for the closed LCEDA CLI read-only adapter."""

from __future__ import annotations

import base64
import hashlib
import json
import struct
import subprocess
import zlib
from types import SimpleNamespace

import pytest

from boardwise.lceda_cli import (
    CAPABILITY_CACHED,
    CAPABILITY_FRESH,
    CAPABILITY_SCHEMATIC,
    CAPABILITY_SCHEMATIC_NETLIST,
    CAPABILITY_SCHEMATIC_RENDER,
    DOCUMENT_TYPE_SCHEMATIC,
    EVIDENCE_SCHEMA,
    OPERATION_CACHED,
    OPERATION_GET_FRESH,
    OPERATION_SCHEMATIC_FRESH,
    OPERATION_SCHEMATIC_NETLIST,
    OPERATION_SCHEMATIC_RENDER,
    PREFLIGHT_SCHEMA,
    LcedaCliAdapterError,
    build_identity_source,
    build_invoke_source,
    collect_drc_evidence,
    collect_schematic_netlist_evidence,
    collect_schematic_render_evidence,
    discover_cli_installation,
    payload_sha256,
    probe_cli_command,
    preflight_session,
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


def _preflight(*, value=None, runner=None, **options):
    kwargs = {
        "expected_project_uuid": "project-1",
        "expected_page_uuid": "pcb-1",
        "expected_page_type": "pcb",
        "cli_version": "4.1.123",
    }
    kwargs.update(options)
    if runner is None:
        runner = _runner_for(_envelope(_value(None) if value is None else value))
    return preflight_session("official/lceda-pro.exe", kwargs.pop("session", "session-1"),
                             runner=runner, **kwargs)


@pytest.mark.parametrize("page_type,page,maker", [
    ("pcb", "pcb-1", _value), ("schematic", "sch-1", _schematic_value),
])
def test_preflight_identity_only_success(page_type, page, maker):
    calls = []
    value = maker({"mustNotEscape": True})
    stdout = _envelope(value)
    result = _preflight(
        runner=_runner_for(stdout, calls=calls),
        expected_page_type=page_type, expected_page_uuid=page,
    )
    assert result["schema"] == PREFLIGHT_SCHEMA
    assert result["source"] == "lceda-cli"
    assert result["coverage"]["complete"] is True
    assert result["error"] is None
    assert (result["projectUuid"], result["pageUuid"], result["pageType"]) == (
        "project-1", page, page_type,
    )
    assert "payload" not in result and "verdict" not in result
    source = build_identity_source(page_type)
    assert calls == [(["official/lceda-pro.exe", "invoke", "--session", "session-1",
                      "--code", source, "--timeout", "10000"], 10)]
    assert result["invocation"] == {
        "session": "session-1", "timeoutMs": 10000,
        "expectedProjectUuid": "project-1", "expectedPageUuid": page,
        "expectedPageType": page_type,
        "sourceSha256": hashlib.sha256(source.encode()).hexdigest(), "attempted": True,
    }
    assert result["transport"]["stdout"] == stdout
    assert result["transport"]["stdoutSha256"] == hashlib.sha256(stdout.encode()).hexdigest()


@pytest.mark.parametrize("page_type", ["pcb", "schematic"])
def test_identity_source_excludes_all_drc_and_other_operations(page_type):
    source = build_identity_source(page_type)
    for forbidden in ("Drc", "checkDetailed", "getDrcResult", "netlist", "render", "open(",
                      "__CLI__", "eval(", "Function(", "--args", "payload"):
        assert forbidden not in source
    assert "getCurrentProjectInfo()" in source
    assert "getCurrentDocumentInfo()" in source
    assert "getEditorCurrentVersion(true)" in source
    assert ("getCurrentPcbInfo()" if page_type == "pcb" else
            "getCurrentSchematicPageInfo()") in source


def test_identity_source_rejects_unknown_page_type():
    with pytest.raises(LcedaCliAdapterError):
        build_identity_source("pcb; arbitrary()")


@pytest.mark.parametrize("options,code", [
    ({"session": ""}, "INVALID_SESSION"),
    ({"session": " session-1"}, "INVALID_SESSION"),
    ({"session": "session-1 "}, "INVALID_SESSION"),
    ({"session": None}, "INVALID_SESSION"),
    ({"expected_project_uuid": ""}, "INVALID_TARGET"),
    ({"expected_project_uuid": " project-1"}, "INVALID_TARGET"),
    ({"expected_page_uuid": ""}, "INVALID_TARGET"),
    ({"expected_page_uuid": "pcb-1 "}, "INVALID_TARGET"),
    ({"expected_page_uuid": None}, "INVALID_TARGET"),
    ({"expected_page_type": "SCH"}, "INVALID_PAGE_TYPE"),
    ({"timeout_ms": 0}, "INVALID_TIMEOUT"),
    ({"timeout_ms": True}, "INVALID_TIMEOUT"),
])
def test_preflight_invalid_input_never_calls_runner(options, code):
    calls = []
    result = _preflight(runner=_runner_for(_envelope(_value(None)), calls=calls), **options)
    assert result["error"]["code"] == code
    assert result["coverage"]["complete"] is False
    assert result["invocation"]["attempted"] is False
    assert not calls


def test_preflight_without_runner_never_uses_default_runner(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("preflight launched a default process")

    monkeypatch.setattr(subprocess, "run", forbidden)
    result = preflight_session(
        "official/lceda-pro.exe", "session-1", expected_project_uuid="project-1",
        expected_page_uuid="pcb-1", expected_page_type="pcb", cli_version="4.1.123",
    )
    assert result["error"]["code"] == "CLI_NOT_READY"
    assert result["invocation"]["attempted"] is False
    assert result["invocation"]["sourceSha256"]


@pytest.mark.parametrize("stdout,code", [
    ("not json", "INVALID_ENVELOPE"),
    ("[]", "INVALID_ENVELOPE"),
    ('{"ok":true,"value":[]}', "INVALID_RESULT"),
    ('{"ok":false}', "CLI_ERROR"),
    ('{"ok":false,"error":{"code":"HOST_FAILURE","message":"failed"}}', "HOST_FAILURE"),
    (_envelope({"hostVersion": "4.1.123"}), "IDENTITY_UNREADABLE"),
])
def test_preflight_transport_envelope_failures(stdout, code):
    result = _preflight(runner=_runner_for(stdout))
    assert result["error"]["code"] == code
    assert result["invocation"]["attempted"] is True
    assert result["coverage"]["complete"] is False
    assert result["transport"]["stdout"] == stdout
    assert "payload" not in result and "verdict" not in result


@pytest.mark.parametrize("field,actual,code", [
    ("projectUuid", "wrong", "TARGET_MISMATCH"),
    ("pageUuid", "wrong", "TARGET_MISMATCH"),
    ("projectUuid", " project-1", "TARGET_MISMATCH"),
    ("pageType", "schematic", "PAGE_MISMATCH"),
    ("projectUuid", None, "IDENTITY_UNREADABLE"),
    ("pageUuid", None, "IDENTITY_UNREADABLE"),
    ("pageType", None, "IDENTITY_UNREADABLE"),
    ("documentUuid", "another-document", "IDENTITY_MISMATCH"),
    ("documentUuid", None, "IDENTITY_UNREADABLE"),
])
def test_preflight_rejects_unaligned_identity(field, actual, code):
    value = _value(None)
    value["identity"][field] = actual
    if field == "pageUuid":
        value["identity"]["documentUuid"] = actual
    result = _preflight(value=value)
    assert result["error"]["code"] == code
    assert result["coverage"]["complete"] is False


@pytest.mark.parametrize("version_field", ["hostVersion", "cliVersion"])
def test_preflight_missing_version_prevents_complete_coverage(version_field):
    value = _value(None)
    options = {}
    if version_field == "hostVersion":
        value["hostVersion"] = None
    else:
        options["cli_version"] = None
    result = _preflight(value=value, **options)
    assert result["coverage"]["complete"] is False
    assert version_field in result["unreadable"]


def test_preflight_user_values_are_argv_only():
    marker = "uuid'; arbitrary(); //"
    value = _value(None, page=marker, project=marker)
    calls = []
    result = _preflight(
        runner=_runner_for(_envelope(value), calls=calls), session=marker,
        expected_project_uuid=marker, expected_page_uuid=marker,
    )
    assert result["coverage"]["complete"] is True
    assert calls[0][0][3] == marker
    assert marker not in calls[0][0][5]
    assert calls[0][0][5] == build_identity_source("pcb")


def test_preflight_nonzero_exit_preserves_raw_stderr():
    stdout = _envelope(_value(None))

    def runner(argv, timeout):
        return SimpleNamespace(stdout=stdout, stderr="full failure\n", returncode=2)

    result = _preflight(runner=runner)
    assert result["error"]["code"] == "PROCESS_ERROR"
    assert result["coverage"]["complete"] is False
    assert result["transport"]["stderr"] == "full failure\n"
    assert result["transport"]["stderrSha256"] == hashlib.sha256(b"full failure\n").hexdigest()
    assert result["transport"]["returncode"] == 2


def test_preflight_timeout_preserves_exact_bytes():
    def runner(argv, timeout):
        raise subprocess.TimeoutExpired(argv, timeout, output=b"partial\xff", stderr=b"error\xfe")

    result = _preflight(runner=runner)
    assert result["error"]["code"] == "REQUEST_TIMEOUT"
    assert result["invocation"]["attempted"] is True
    assert result["transport"]["stdoutBase64"] == "cGFydGlhbP8="
    assert result["transport"]["stderrBase64"] == "ZXJyb3L+"
    assert result["transport"]["stdoutSha256"] == hashlib.sha256(b"partial\xff").hexdigest()
    assert result["coverage"]["complete"] is False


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


@pytest.mark.parametrize("operation", [OPERATION_CACHED, OPERATION_GET_FRESH, OPERATION_SCHEMATIC_FRESH])
@pytest.mark.parametrize("field", ["project", "page"])
def test_expected_target_mismatch_refuses_after_one_fixed_call(operation, field):
    value = _schematic_value([]) if operation == OPERATION_SCHEMATIC_FRESH else _value(_payload())
    calls = []
    expected = {"expected_project_uuid": "project-1", "expected_page_uuid": value["identity"]["pageUuid"]}
    expected[f"expected_{field}_uuid"] = "different-target"
    stdout = _envelope(value)
    result = collect_drc_evidence(
        "lceda-pro", "session-1", operation, cli_version="1.0.0",
        runner=_runner_for(stdout, calls=calls), **expected,
    )
    assert len(calls) == 1
    assert result["error"]["code"] == "TARGET_MISMATCH"
    assert result["coverage"]["complete"] is False
    assert result["payload"] is None and result["payloadSha256"] is None
    # This is a post-call comparison, not evidence that the host DRC never ran.
    assert result["transport"]["stdout"] == stdout
    assert result["invocation"]["attempted"] is True


def test_matching_target_keeps_the_native_result_and_invocation_receipt():
    stdout = _envelope(_value(_payload()))
    calls = []
    result = collect_drc_evidence(
        "lceda-pro", " session-1 ", OPERATION_GET_FRESH, cli_version="1.0.0",
        expected_project_uuid="project-1", expected_page_uuid="pcb-1",
        include_groups=True, timeout_ms=1234,
        runner=_runner_for(stdout, calls=calls),
    )
    assert result["error"] is None and result["coverage"]["complete"] is True
    receipt = result["invocation"]
    assert receipt["session"] == "session-1"
    assert receipt["timeoutMs"] == 1234 and receipt["includeGroups"] is True
    assert receipt["expectedProjectUuid"] == "project-1"
    assert receipt["expectedPageUuid"] == "pcb-1"
    assert receipt["attempted"] is True
    assert receipt["sourceSha256"] == hashlib.sha256(calls[0][0][5].encode("utf-8")).hexdigest()
    assert result["transport"]["returncode"] == 0
    assert result["transport"]["stdout"] == stdout
    assert result["transport"]["stderr"] == ""
    assert result["transport"]["stdoutSha256"] == hashlib.sha256(stdout.encode("utf-8")).hexdigest()


@pytest.mark.parametrize("schematic", [False, True])
def test_document_and_page_identity_must_agree(schematic):
    value = _schematic_value([]) if schematic else _value(_payload())
    value["identity"]["documentUuid"] = "another-document"
    result = collect_drc_evidence(
        "lceda-pro", "s1", OPERATION_SCHEMATIC_FRESH if schematic else OPERATION_CACHED,
        cli_version="1.0.0", runner=_runner_for(_envelope(value)),
    )
    assert result["error"]["code"] == "IDENTITY_MISMATCH"
    assert result["coverage"]["complete"] is False
    assert result["payload"] is None


@pytest.mark.parametrize("field", ["projectUuid", "pageUuid"])
def test_expected_identity_is_verbatim_and_never_trimmed_into_a_match(field):
    value = _value(_payload())
    value["identity"][field] = f" {value['identity'][field]} "
    result = collect_drc_evidence(
        "lceda-pro", "s1", OPERATION_CACHED, cli_version="1.0.0",
        expected_project_uuid="project-1", expected_page_uuid="pcb-1",
        runner=_runner_for(_envelope(value)),
    )
    assert result["error"]["code"] == "TARGET_MISMATCH"
    assert result["coverage"]["complete"] is False and result["payload"] is None


@pytest.mark.parametrize("target", ["", " padded ", 1])
def test_invalid_expected_identity_is_refused_before_process(target):
    result = collect_drc_evidence(
        "lceda-pro", "s1", OPERATION_CACHED, expected_page_uuid=target,
        runner=lambda *_: pytest.fail("invalid target must not invoke"),
    )
    assert result["error"]["code"] == "INVALID_TARGET"
    assert result["invocation"]["attempted"] is False
    assert result["invocation"]["sourceSha256"] is None


@pytest.mark.parametrize("failure", ["timeout", "process", "runner", "json", "business", "exit", "value", "operation"])
def test_failure_envelopes_keep_invocation_and_raw_transport(failure):
    stdout = "invalid JSON"
    stderr = "raw diagnostic 警告"
    returncode = 0
    operation = OPERATION_CACHED

    def runner(argv, timeout):
        if failure == "timeout":
            raise subprocess.TimeoutExpired(argv, timeout, output=b"\xffpartial", stderr=b"timeout detail")
        if failure == "process":
            raise OSError("cannot start")
        if failure == "runner":
            raise RuntimeError("runner failed")
        return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)

    if failure == "business":
        stdout = _envelope(None, ok=False, error={"code": "HOST_FAIL", "message": "not ready"})
    elif failure == "exit":
        stdout, returncode = _envelope(_value(_payload())), 7
    elif failure == "value":
        stdout = _envelope([])
    elif failure == "operation":
        operation = "arbitrary-code"
    result = collect_drc_evidence(
        "lceda-pro", "session-fail", operation, cli_version="1.0.0",
        timeout_ms=4321, runner=runner,
    )
    assert result["error"] and result["payload"] is None
    assert result["invocation"]["session"] == "session-fail"
    assert result["invocation"]["timeoutMs"] == 4321
    assert result["invocation"]["attempted"] is (failure != "operation")
    transport = result["transport"]
    if failure == "timeout":
        import base64
        assert transport["stdoutSha256"] == hashlib.sha256(b"\xffpartial").hexdigest()
        assert base64.b64decode(transport["stdoutBase64"]) == b"\xffpartial"
        assert transport["stderr"] == "timeout detail"
    elif failure in {"json", "business", "exit", "value"}:
        assert transport["stdout"] == stdout and transport["stderr"] == stderr
        assert transport["stdoutSha256"] == hashlib.sha256(stdout.encode("utf-8")).hexdigest()
        assert transport["returncode"] == returncode
    else:
        assert transport["stdout"] is None and transport["returncode"] is None


def _install_tree(root, *, name="client.pro.lceda.cn"):
    app = root / "resources" / "app"
    app.mkdir(parents=True)
    (root / "lceda-pro.exe").write_bytes(b"fake executable; never run")
    (root / "version").write_text("v41.2.1-jlc-sa-win-x64.6\n", encoding="utf-8")
    (app / "package.json").write_text(json.dumps({"name": name, "version": "4.1.123.test"}), encoding="utf-8")
    return root / "lceda-pro.exe"


def test_discovery_reads_explicit_installation_without_a_process(tmp_path):
    exe = _install_tree(tmp_path / "official")
    result = discover_cli_installation([exe, exe.parent])
    assert result["ok"] is True
    assert result["cliPath"] == str(exe.resolve())
    assert result["version"] == "v41.2.1-jlc-sa-win-x64.6"
    assert result["packageVersion"] == "4.1.123.test"
    assert result["runtimeVerified"] is False
    assert result["error"] is None


def test_discovery_accepts_explicit_environment_but_never_scans_path(tmp_path):
    exe = _install_tree(tmp_path / "official")
    result = discover_cli_installation(environment={"BOARDWISE_LCEDA_CLI": str(exe)})
    assert result["ok"] is True and result["cliPath"] == str(exe.resolve())
    result = discover_cli_installation(environment={"PATH": str(exe.parent)})
    assert result["error"]["code"] == "CLI_NOT_FOUND"


def test_discovery_refuses_ambiguous_and_missing_candidates(tmp_path):
    first, second = _install_tree(tmp_path / "a"), _install_tree(tmp_path / "b")
    result = discover_cli_installation([first, second])
    assert result["ok"] is False and result["cliPath"] is None
    assert result["error"]["code"] == "CLI_AMBIGUOUS"
    assert discover_cli_installation([tmp_path / "missing.exe"])["error"]["code"] == "CLI_NOT_FOUND"


def test_discovery_excludes_easyeda_agent_even_when_executable_is_renamed(tmp_path):
    exe = _install_tree(tmp_path / "other", name="easyeda-agent")
    result = discover_cli_installation([exe])
    assert result["ok"] is False and result["cliPath"] is None
    assert result["error"]["code"] == "NOT_OFFICIAL_CLI"
    assert result["candidates"][0]["packageName"] == "easyeda-agent"


@pytest.mark.parametrize("broken", ["package", "version", "executable"])
def test_discovery_never_fills_in_missing_install_metadata(tmp_path, broken):
    exe = _install_tree(tmp_path / "official")
    if broken == "package":
        (exe.parent / "resources" / "app" / "package.json").write_text("{", encoding="utf-8")
    elif broken == "version":
        (exe.parent / "version").write_text("", encoding="utf-8")
    else:
        # No destructive test cleanup; name a different, nonexistent exe.
        exe = exe.parent / "easyeda-pro.exe"
    result = discover_cli_installation([exe])
    assert result["ok"] is False and result["runtimeVerified"] is False
    assert result["error"] is not None


def test_probe_does_not_launch_without_an_injected_runner():
    result = probe_cli_command("lceda-pro.exe", "doctor")
    assert result["error"]["code"] == "CLI_NOT_READY"
    assert result["invocation"]["attempted"] is False


@pytest.mark.parametrize("command", ["open", "invoke", "stop", "session close", "--code", ("doctor", "--open")])
def test_probe_refuses_any_command_outside_the_closed_map(command):
    result = probe_cli_command("lceda-pro.exe", command, runner=lambda *_: pytest.fail("must not start"))
    assert result["error"]["code"] == "UNSUPPORTED_COMMAND"
    assert result["invocation"]["attempted"] is False


@pytest.mark.parametrize("command,tail,value", [
    ("doctor", ["doctor"], {"connected": True}),
    ("session-list", ["session", "list"], [{"id": "session-1"}]),
])
def test_probe_keeps_exact_fixed_argv_and_json(command, tail, value):
    calls = []
    stdout = _envelope(value)
    result = probe_cli_command(
        "lceda-pro.exe", command, timeout_ms=2345,
        runner=_runner_for(stdout, calls=calls),
    )
    assert calls == [(["lceda-pro.exe", *tail], 2.345)]
    assert result["ok"] is True and result["envelope"] == json.loads(stdout)
    assert result["transport"]["stdout"] == stdout
    assert result["transport"]["returncode"] == 0


def test_probe_help_is_text_and_does_not_infer_api_support():
    result = probe_cli_command("lceda-pro.exe", "help", runner=_runner_for("usage: official CLI\n"))
    assert result["ok"] is True and result["format"] == "text"
    assert result["envelope"] is None
    assert "capabilities" not in result


@pytest.mark.parametrize("failure,code", [
    ("timeout", "REQUEST_TIMEOUT"), ("process", "PROCESS_ERROR"),
    ("json", "INVALID_ENVELOPE"), ("exit", "PROCESS_ERROR"),
    ("business", "HOST_REFUSED"), ("context", "CLI_CONTEXT_UNAVAILABLE"),
    ("context-json", "CLI_CONTEXT_UNAVAILABLE"), ("disconnected", "CLI_NOT_READY"),
    ("empty-sessions", "CLI_NOT_READY"),
])
def test_probe_discloses_transport_and_context_failures(failure, code):
    stdout, stderr, returncode = "not JSON", "", 0
    command = "doctor"
    if failure == "exit":
        stdout, stderr, returncode = _envelope({"connected": True}), "failed", 5
    elif failure == "business":
        stdout = _envelope(None, ok=False, error={"code": "HOST_REFUSED", "message": "not now"})
    elif failure == "context":
        stderr, returncode = "LCEDA_CLI_CTX is missing", 1
    elif failure == "context-json":
        stdout = _envelope(None, ok=False, error={"code": "BOOT", "message": "LCEDA_CLI_CTX is missing"})
    elif failure == "disconnected":
        stdout = _envelope({"connected": False})
    elif failure == "empty-sessions":
        command, stdout = "session-list", _envelope([])

    def runner(argv, timeout):
        if failure == "timeout":
            raise subprocess.TimeoutExpired(argv, timeout, output=b"partial", stderr=b"timeout")
        if failure == "process":
            raise OSError("cannot start")
        return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)

    result = probe_cli_command("lceda-pro.exe", command, runner=runner)
    assert result["ok"] is False and result["error"]["code"] == code
    assert result["invocation"]["attempted"] is True
    if failure not in {"timeout", "process"}:
        assert result["transport"]["stdout"] == stdout
        assert result["transport"]["stderr"] == stderr
        assert result["transport"]["returncode"] == returncode


# ---------------------------------------------------------------------------
# Schematic netlist — a closed read beside SCH_Drc.check, not a DRC result.
# ---------------------------------------------------------------------------


def _netlist_value(text, *, page="sch-1", project="project-1", host="4.1.123"):
    value = _schematic_value(text, page=page, project=project, host=host)
    value["format"] = "Protel2"
    return value


def test_netlist_source_is_one_fixed_protel2_read_without_write_or_pcb():
    source = build_invoke_source(OPERATION_SCHEMATIC_NETLIST)
    assert source.count("eda.sch_ManufactureData.getNetlistFile(undefined, 'Protel2')") == 1
    assert "eda.sch_Netlist.getNetlist" not in source
    assert "file.arrayBuffer()" in source
    assert "btoa(binary)" in source
    assert "dmt_Schematic.getCurrentSchematicPageInfo" in source
    for forbidden in ("PCB", "Drc", "setNetlist", "saveFile", "open(", "stop(",
                      "__CLI__.args", "eval(", "new Function"):
        assert forbidden not in source
    assert source == build_invoke_source(OPERATION_SCHEMATIC_NETLIST)


def test_netlist_user_values_never_reach_the_javascript_source():
    marker = "uuid'; arbitrary(); //"
    calls = []
    result = collect_schematic_netlist_evidence(
        "lceda-pro", marker, cli_version="1.0.0",
        expected_project_uuid=marker, expected_page_uuid=marker,
        runner=_runner_for(
            _envelope(_netlist_value("NET1", page=marker, project=marker)), calls=calls,
        ),
    )
    assert result["coverage"]["complete"] is True
    argv = calls[0][0]
    assert argv[:4] == ["lceda-pro", "invoke", "--session", marker]
    assert argv[5] == build_invoke_source(OPERATION_SCHEMATIC_NETLIST)
    assert marker not in argv[5]
    assert "--args" not in argv and "--code-file" not in argv


def test_netlist_text_is_preserved_with_format_and_hash():
    text = "Designator Comment\nR1 10k\n\nNet NET1\nR1-1 U1-3\n"
    encoded = base64.b64encode(text.encode("utf-8")).decode("ascii")
    calls = []
    result = collect_schematic_netlist_evidence(
        "lceda-pro", "s1", cli_version="1.0.0", timeout_ms=4321,
        runner=_runner_for(_envelope(_netlist_value({
            "base64": encoded, "bytes": len(text.encode("utf-8")),
        })), calls=calls),
    )
    payload = {"format": "Protel2", "text": text}
    assert result["schema"] == EVIDENCE_SCHEMA
    assert result["operation"] == OPERATION_SCHEMATIC_NETLIST
    assert result["capability"] == CAPABILITY_SCHEMATIC_NETLIST
    assert result["pageType"] == "schematic"
    assert result["payload"] == payload
    assert result["payloadSha256"] == payload_sha256(payload)
    assert result["coverage"] == {
        "available": True, "textBytes": len(text.encode("utf-8")), "complete": True,
    }
    assert result["error"] is None
    assert "verdict" not in result and "exitCode" not in result
    assert calls[0][0][5] == build_invoke_source(OPERATION_SCHEMATIC_NETLIST)
    assert calls[0][1] == pytest.approx(4.321)


@pytest.mark.parametrize("text", ["", "   \n\t"])
def test_empty_netlist_is_neither_complete_nor_a_zero_net_result(text):
    result = collect_schematic_netlist_evidence(
        "lceda-pro", "s1", cli_version="1.0.0",
        runner=_runner_for(_envelope(_netlist_value(text))),
    )
    assert result["coverage"]["complete"] is False
    assert result["coverage"]["available"] is False
    assert result["coverage"]["textBytes"] == len(text.encode("utf-8"))
    assert result["error"]["code"] == "NETLIST_EMPTY"
    assert result["payload"] == {"format": "Protel2", "text": text}
    assert "violations" not in result["coverage"]
    assert "state" not in result["coverage"]


def test_non_string_netlist_payload_is_unreadable_not_empty():
    raw = {"nets": []}
    result = collect_schematic_netlist_evidence(
        "lceda-pro", "s1", cli_version="1.0.0",
        runner=_runner_for(_envelope(_netlist_value(raw))),
    )
    assert result["coverage"]["complete"] is False
    assert result["coverage"]["available"] is False
    assert result["coverage"]["textBytes"] is None
    assert result["error"]["code"] == "NETLIST_UNREADABLE"
    assert result["payload"] == raw
    assert "payload" in result["unreadable"]


@pytest.mark.parametrize("payload", [
    {"base64": "%%%", "bytes": 0},
    {"base64": base64.b64encode(b"net").decode("ascii"), "bytes": 4},
    {"base64": base64.b64encode(bytes.fromhex("ff")).decode("ascii"), "bytes": 1},
    {"base64": "", "bytes": True},
])
def test_netlist_file_rejects_invalid_base64_size_or_utf8(payload):
    result = collect_schematic_netlist_evidence(
        "lceda-pro", "s1", cli_version="1.0.0",
        runner=_runner_for(_envelope(_netlist_value(payload))),
    )
    assert result["coverage"]["complete"] is False
    assert result["coverage"]["available"] is False
    assert result["error"]["code"] == "NETLIST_UNREADABLE"


@pytest.mark.parametrize("error", [
    {"code": "NETLIST_EMPTY", "message": "getNetlistFile returned no file"},
    {"code": "NETLIST_UNREADABLE", "message": "file.arrayBuffer() failed"},
])
def test_netlist_file_errors_remain_incomplete(error):
    value = _netlist_value(None)
    value.update({"payload": None, "netlistError": error})
    result = collect_schematic_netlist_evidence(
        "lceda-pro", "s1", cli_version="1.0.0",
        runner=_runner_for(_envelope(value)),
    )
    assert result["coverage"]["complete"] is False
    assert result["coverage"]["available"] is False
    assert result["error"]["code"] == error["code"]


def test_netlist_rejects_pcb_identity_without_claiming_text_or_drc():
    calls = []
    result = collect_schematic_netlist_evidence(
        "lceda-pro", "s1", cli_version="1.0.0",
        runner=_runner_for(_envelope(_value("Protel2 text")), calls=calls),
    )
    assert len(calls) == 1
    assert "eda.sch_ManufactureData.getNetlistFile(undefined, 'Protel2')" in calls[0][0][5]
    assert result["error"]["code"] == "PAGE_MISMATCH"
    assert result["coverage"]["complete"] is False
    assert result["payload"] is None and result["payloadSha256"] is None
    assert "state" not in result["coverage"]


# ---------------------------------------------------------------------------
# Schematic native PNG render — one fixed ManufactureData read, local artifact.
# ---------------------------------------------------------------------------

# A real PNG, not a signature: 8-byte signature + 13-byte IHDR (1x1, 8-bit RGBA)
# + one IDAT + an empty IEND, every chunk CRC valid (70 bytes, decodes as one
# 1x1 RGBA image).  The fixture used to be the bare signature followed by 32
# zero bytes — a stream no decoder accepts — which let the adapter call a
# placeholder "complete"; S2-05 is exactly that.
PNG_BYTES = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d4944415478da63105432760100015900abcc7437bb"
    "0000000049454e44ae426082"
)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _png_chunk(ctype: bytes, body: bytes) -> bytes:
    """One PNG chunk with the CRC the format defines."""
    return (
        len(body).to_bytes(4, "big")
        + ctype
        + body
        + (zlib.crc32(ctype + body) & 0xFFFFFFFF).to_bytes(4, "big")
    )


def _png_with_idat(idat_body: bytes) -> bytes:
    """The 1x1 RGBA fixture with its IDAT body replaced, every CRC recomputed."""
    return PNG_BYTES[:33] + _png_chunk(b"IDAT", idat_body) + PNG_BYTES[58:]


def _render_value(
    base64_text=None, *, declared=None, sha256=None, name="sch-1.png",
    page="sch-1", project="project-1", host="4.1.123", render_error=None,
    value=None,
):
    value = _schematic_value(None, page=page, project=project, host=host) if value is None else value
    if render_error is not None:
        value["renderError"] = render_error
        return value
    if base64_text is None:
        return value
    if declared is None:
        declared = len(base64.b64decode(base64_text))
    payload = {"name": name, "base64": base64_text, "bytes": declared}
    if sha256 is not None:
        payload["sha256"] = sha256
    value["payload"] = payload
    return value


def _render(*, value, calls=None, **options):
    kwargs = {"cli_version": "1.0.0"}
    kwargs.update(options)
    return collect_schematic_render_evidence(
        "lceda-pro", "s1",
        runner=_runner_for(_envelope(value), calls=calls),
        **kwargs,
    )


def test_render_source_is_one_fixed_png_read_without_user_arguments():
    source = build_invoke_source(OPERATION_SCHEMATIC_RENDER)
    assert source.count("eda.sch_ManufactureData.getPngFile()") == 1
    assert "arrayBuffer()" in source
    assert "btoa(" in source and "String.fromCharCode" in source
    assert "dmt_Schematic.getCurrentSchematicPageInfo" in source
    for forbidden in (
        "saveFile", "open(", "fileName", "resolution", "setPng",
        "Drc", "PCB", "getNetlist", "__CLI__.args", "eval(", "new Function",
    ):
        assert forbidden not in source
    assert source == build_invoke_source(OPERATION_SCHEMATIC_RENDER)


def test_render_user_values_never_reach_the_javascript_source():
    marker = "x'; arbitrary(); //"
    encoded = base64.b64encode(PNG_BYTES).decode("ascii")
    calls = []
    result = _render(
        value=_render_value(encoded, page=marker, project=marker),
        calls=calls,
        expected_project_uuid=marker,
        expected_page_uuid=marker,
    )
    assert result["coverage"]["complete"] is True
    argv = calls[0][0]
    assert argv[:4] == ["lceda-pro", "invoke", "--session", "s1"]
    assert argv[5] == build_invoke_source(OPERATION_SCHEMATIC_RENDER)
    assert marker not in argv[5]
    assert "--args" not in argv and "--code-file" not in argv


@pytest.mark.parametrize("value", [
    _render_value(render_error={
        "code": "RENDER_EMPTY", "message": "getPngFile returned no file",
    }),
    _render_value(None),
])
def test_render_undefined_file_is_render_empty_not_zero_byte_success(value):
    result = _render(value=value)
    assert result["error"]["code"] == "RENDER_EMPTY"
    assert result["coverage"]["complete"] is False
    assert result["coverage"]["available"] is False
    assert result["coverage"]["bytes"] is None
    assert result["payload"] is None
    assert "artifactBase64" not in result


def test_render_arraybuffer_failure_is_invalid_result_not_empty_png():
    result = _render(value=_render_value(render_error={
        "code": "RENDER_UNREADABLE", "message": "file.arrayBuffer() failed",
    }))
    assert result["error"]["code"] == "INVALID_RESULT"
    assert result["error"]["detail"]["reason"] == "array-buffer"
    assert result["error"]["detail"]["hostCode"] == "RENDER_UNREADABLE"
    assert result["coverage"]["complete"] is False
    assert "artifactBase64" not in result


@pytest.mark.parametrize("name", ["pages.zip", "sch-1.png"])
def test_render_zip_is_named_unsupported_not_a_guessed_png(name):
    data = b"PK\x03\x04" + b"archive"
    encoded = base64.b64encode(data).decode("ascii")
    result = _render(value=_render_value(encoded, declared=len(data), name=name))
    assert result["error"]["code"] == "UNSUPPORTED_ARCHIVE"
    assert "zip" in result["unsupported"]
    assert result["coverage"]["complete"] is False
    assert "artifactBase64" not in result


@pytest.mark.parametrize("data", [b"GIF89a not a png", b"\x89PNG\r\n", b"\x00" * 16])
def test_render_non_png_signature_is_invalid_result(data):
    encoded = base64.b64encode(data).decode("ascii")
    result = _render(value=_render_value(encoded, declared=len(data)))
    assert result["error"]["code"] == "INVALID_RESULT"
    assert result["error"]["detail"]["reason"] == "png-signature"
    assert result["coverage"]["complete"] is False
    assert "artifactBase64" not in result


@pytest.mark.parametrize("data,why", [
    # the S2-05 counterexample: eight bytes of signature and nothing else
    (PNG_SIGNATURE, "before any IHDR chunk"),
    # the fixture this file used to call a success: signature + 32 zero bytes
    (PNG_SIGNATURE + b"\x00" * 32, "CRC"),
    # a real image cut before its first pixel data / before its end
    (PNG_BYTES[:-12], "before the IEND chunk"),
    (PNG_BYTES[:33], "no IDAT chunk"),
])
def test_render_bytes_that_are_not_one_complete_png_are_invalid(data, why):
    encoded = base64.b64encode(data).decode("ascii")
    result = _render(value=_render_value(encoded, declared=len(data)))
    assert result["error"]["code"] == "INVALID_RESULT"
    assert result["error"]["detail"]["reason"] == "png-structure"
    assert why.lower() in result["error"]["message"].lower()
    assert result["coverage"]["complete"] is False
    assert result["coverage"]["available"] is False
    assert result["payload"] is None
    assert "artifactBase64" not in result


def test_render_png_with_a_corrupt_ihdr_crc_is_not_a_complete_image():
    corrupt = bytearray(PNG_BYTES)
    corrupt[29] ^= 0xFF  # last byte of the IHDR chunk CRC
    encoded = base64.b64encode(bytes(corrupt)).decode("ascii")
    result = _render(value=_render_value(encoded, declared=len(corrupt)))
    assert result["error"]["detail"]["reason"] == "png-structure"
    assert "CRC" in result["error"]["message"]
    assert "artifactBase64" not in result


def test_render_trailing_bytes_after_iend_are_not_a_complete_image():
    encoded = base64.b64encode(PNG_BYTES + b"\x00").decode("ascii")
    result = _render(value=_render_value(encoded, declared=len(PNG_BYTES) + 1))
    assert result["error"]["detail"]["reason"] == "png-structure"
    assert "follow IEND" in result["error"]["message"]
    assert "artifactBase64" not in result


def test_render_fixture_is_a_decodable_png_not_a_signature():
    # The success fixture itself must be the thing the gate accepts: an IHDR
    # chunk of exactly 13 bytes, image facts a decoder can read, an IDAT and an
    # IEND, and the chunk CRCs the format defines.
    assert PNG_BYTES[:8] == PNG_SIGNATURE
    assert PNG_BYTES[8:12] == b"\x00\x00\x00\x0d"
    assert PNG_BYTES[12:16] == b"IHDR"
    width = int.from_bytes(PNG_BYTES[16:20], "big")
    height = int.from_bytes(PNG_BYTES[20:24], "big")
    assert (width, height) == (1, 1)
    assert PNG_BYTES.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82")
    assert len(PNG_BYTES) == 70


@pytest.mark.parametrize("idat_body,why", [
    # zero bytes of pixel data, a CRC-valid but empty IDAT
    (b"", "ends before the zlib stream is complete"),
    # a CRC-valid chunk that is not a zlib stream at all
    (b"not a zlib stream", "not a valid zlib stream"),
    # the real IDAT body cut so short the zlib stream never completes
    (PNG_BYTES[41:54][:5], "ends before the zlib stream is complete"),
])
def test_render_png_whose_idat_is_empty_garbage_or_short_is_invalid(idat_body, why):
    data = _png_with_idat(idat_body)
    encoded = base64.b64encode(data).decode("ascii")
    result = _render(value=_render_value(encoded, declared=len(data)))
    assert result["error"]["code"] == "INVALID_RESULT"
    assert result["error"]["detail"]["reason"] == "png-structure"
    assert why in result["error"]["message"]
    assert result["coverage"]["available"] is False
    assert result["coverage"]["complete"] is False
    assert result["payload"] is None
    assert "artifactBase64" not in result


def test_render_png_with_a_second_ihdr_is_not_a_complete_image():
    # Every CRC is valid: only the PNG grammar (exactly one IHDR, first) rejects it.
    data = PNG_BYTES[:33] + PNG_BYTES[8:33] + PNG_BYTES[33:]
    encoded = base64.b64encode(data).decode("ascii")
    result = _render(value=_render_value(encoded, declared=len(data)))
    assert result["error"]["code"] == "INVALID_RESULT"
    assert result["error"]["detail"]["reason"] == "png-structure"
    assert "more than one IHDR" in result["error"]["message"]
    assert result["coverage"]["complete"] is False
    assert "artifactBase64" not in result


def test_render_png_whose_idat_decompresses_to_the_wrong_scanline_length_is_invalid():
    # A complete, CRC-valid zlib stream — but one raw byte, while IHDR's 1x1
    # 8-bit RGBA image requires one filter byte plus four pixel bytes.
    data = _png_with_idat(zlib.compress(b"\x00"))
    encoded = base64.b64encode(data).decode("ascii")
    result = _render(value=_render_value(encoded, declared=len(data)))
    assert result["error"]["code"] == "INVALID_RESULT"
    assert result["error"]["detail"]["reason"] == "png-structure"
    assert "decompresses to 1 byte(s)" in result["error"]["message"]
    assert "needs 5" in result["error"]["message"]
    assert result["coverage"]["complete"] is False
    assert "artifactBase64" not in result


def test_render_interlaced_png_is_accepted_but_names_the_uncovered_length_boundary():
    # A 2x2 interlaced 8-bit RGBA image: Adam7 carries 2 pixels (pass 1 and
    # pass 7), so its raw stream is 10 bytes, not the 18 a non-interlaced 2x2
    # image would need.  The gate proves zlib completeness and says out loud
    # that the Adam7 scanline lengths are not covered.
    ihdr = _png_chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 6, 0, 0, 1))
    data = PNG_SIGNATURE + ihdr + _png_chunk(b"IDAT", zlib.compress(b"\x00" * 10))
    data += _png_chunk(b"IEND", b"")
    encoded = base64.b64encode(data).decode("ascii")
    result = _render(value=_render_value(encoded, declared=len(data)))
    assert result["error"] is None
    assert result["coverage"]["available"] is True
    assert result["coverage"]["complete"] is True
    assert result["coverage"]["uncovered"] == [
        "interlaced image: Adam7 pass boundaries are not checked against "
        "the IHDR scanline lengths (only zlib completeness is proven)"
    ]
    assert result["artifactBase64"] == encoded


@pytest.mark.parametrize("encoded,reason", [
    ("!!!not-base64!!!", "base64"),
    ("", "base64"),
])
def test_render_bad_base64_is_invalid_result(encoded, reason):
    result = _render(value=_render_value(encoded, declared=8))
    assert result["error"]["code"] == "INVALID_RESULT"
    assert result["error"]["detail"]["reason"] == reason
    assert result["coverage"]["complete"] is False
    assert "artifactBase64" not in result


def test_render_declared_size_mismatch_is_invalid_result():
    encoded = base64.b64encode(PNG_BYTES).decode("ascii")
    result = _render(value=_render_value(encoded, declared=len(PNG_BYTES) + 1))
    assert result["error"]["code"] == "INVALID_RESULT"
    assert result["error"]["detail"]["reason"] == "size"
    assert "artifactBase64" not in result


def test_render_declared_sha_mismatch_is_invalid_result():
    encoded = base64.b64encode(PNG_BYTES).decode("ascii")
    result = _render(value=_render_value(encoded, sha256="0" * 64))
    assert result["error"]["code"] == "INVALID_RESULT"
    assert result["error"]["detail"]["reason"] == "sha256"
    assert "artifactBase64" not in result


def test_render_success_keeps_summary_payload_and_redacts_large_transport():
    encoded = base64.b64encode(PNG_BYTES).decode("ascii")
    value = _render_value(encoded)
    stdout = _envelope(value)
    calls = []
    result = collect_schematic_render_evidence(
        "lceda-pro", "s1", cli_version="1.0.0", timeout_ms=1234,
        runner=_runner_for(stdout, calls=calls),
    )
    digest = hashlib.sha256(PNG_BYTES).hexdigest()
    payload = {
        "name": "sch-1.png", "mediaType": "image/png",
        "bytes": len(PNG_BYTES), "sha256": digest,
    }
    assert result["schema"] == EVIDENCE_SCHEMA
    assert result["operation"] == OPERATION_SCHEMATIC_RENDER
    assert result["capability"] == CAPABILITY_SCHEMATIC_RENDER
    assert result["payload"] == payload
    assert result["payloadSha256"] == payload_sha256(payload)
    assert result["artifactBase64"] == encoded
    assert result["coverage"] == {
        "available": True, "bytes": len(PNG_BYTES), "sha256": digest, "complete": True,
    }
    assert result["error"] is None
    transport = result["transport"]
    raw = stdout.encode("utf-8")
    assert transport["stdoutSha256"] == hashlib.sha256(raw).hexdigest()
    assert transport["stdoutBytes"] == len(raw)
    assert encoded not in transport["stdout"]
    assert transport["stdoutRedacted"]
    assert "stdoutBase64" not in transport
    assert calls[0][1] == pytest.approx(1.234)
    assert "verdict" not in result and "exitCode" not in result


def test_render_rejects_pcb_identity_without_claiming_a_png():
    calls = []
    result = _render(value=_value(None), calls=calls)
    assert len(calls) == 1
    assert "getPngFile()" in calls[0][0][5]
    assert result["error"]["code"] == "PAGE_MISMATCH"
    assert result["coverage"]["complete"] is False
    assert result["payload"] is None and result["payloadSha256"] is None
    assert "artifactBase64" not in result


def test_render_operation_is_not_accepted_as_a_drc_operation():
    with pytest.raises(LcedaCliAdapterError):
        collect_drc_evidence("lceda-pro", "s1", OPERATION_SCHEMATIC_RENDER)

