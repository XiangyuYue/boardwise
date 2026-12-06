"""Closed, read-only adapter for the LCEDA Pro command-line client.

This module is deliberately an assembly-layer boundary, not a second bridge and
not a review engine.  The official client can execute arbitrary JavaScript via
``invoke``; that surface is *not* exposed here.  The only sources this adapter
can send are fixed identity reads and the DRC reads documented by the installed
client: PCB ``getDrcResult``/``checkDetailed`` and schematic ``SCH_Drc.check``.

The result is a provenance/evidence envelope.  It never produces a boardwise
verdict and it never treats an absent or incomplete host answer as an empty DRC.
Callers may inject ``runner`` in tests; production callers must supply the
explicit executable path and an existing official CLI session id.  This module
does not open, stop, close, switch or focus an editor window.
"""

from __future__ import annotations

import base64
import hashlib
import json
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

EVIDENCE_SCHEMA = "boardwise.lceda-cli-evidence/1"
PREFLIGHT_SCHEMA = "boardwise.lceda-cli-preflight/1"
SOURCE = "lceda-cli"

OPERATION_CACHED = "cached"
OPERATION_GET_FRESH = "get-fresh"
OPERATION_SCHEMATIC_FRESH = "schematic-fresh"
OPERATIONS = frozenset({OPERATION_CACHED, OPERATION_GET_FRESH, OPERATION_SCHEMATIC_FRESH})

CAPABILITY_CACHED = "PCB_Drc.getDrcResult"
CAPABILITY_FRESH = "PCB_Drc.checkDetailed"
CAPABILITY_SCHEMATIC = "SCH_Drc.check"

PAGE_TYPE_PCB = "pcb"
DOCUMENT_TYPE_PCB = 3
PAGE_TYPE_SCHEMATIC = "schematic"
DOCUMENT_TYPE_SCHEMATIC = 1
STATES = frozenset({"notChecked", "checking", "passed", "failed", "incomplete"})

Runner = Callable[[Sequence[str], float], Any]


class LcedaCliAdapterError(ValueError):
    """A caller/configuration error before an official CLI call is made."""


def _canonical_json(value: Any) -> str:
    """Return the hash representation used by the evidence contract."""
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def payload_sha256(payload: Any) -> str | None:
    """Hash a JSON payload, or return ``None`` for a missing payload."""
    if payload is None:
        return None
    try:
        encoded = _canonical_json(payload).encode("utf-8")
    except (TypeError, ValueError):
        return None
    return hashlib.sha256(encoded).hexdigest()


def build_invoke_source(operation: str, *, include_groups: bool = False) -> str:
    """Build one of the fixed JavaScript bodies.

    ``operation`` is selected from a closed map and ``include_groups`` is a
    Python bool.  No caller-provided source, function name, or argument object
    is interpolated into the body.  The identity reads intentionally precede
    the DRC call and a non-PCB focus returns a structured business result rather
    than running PCB code on a schematic page.
    """
    if operation not in OPERATIONS:
        raise LcedaCliAdapterError(f"unsupported LCEDA CLI operation: {operation!r}")
    if not isinstance(include_groups, bool):
        raise LcedaCliAdapterError("include_groups must be a bool")

    if operation == OPERATION_SCHEMATIC_FRESH:
        # Schematic DRC has no cached-result API and deliberately uses the
        # verbose-error mode.  Keep all three arguments literal: the boolean
        # result form is not detailed evidence for this adapter.
        return """
const project = await eda.dmt_Project.getCurrentProjectInfo();
const document = await eda.dmt_SelectControl.getCurrentDocumentInfo();
const schematic = await eda.dmt_Schematic.getCurrentSchematicPageInfo();
const hostVersion = eda.sys_Environment.getEditorCurrentVersion(true);
const identity = {
  projectUuid: project?.uuid ?? null,
  pageUuid: schematic?.uuid ?? null,
  pageType: document?.documentType === 1 && schematic ? 'schematic' : 'non-schematic',
  documentUuid: document?.uuid ?? null,
  documentType: document?.documentType ?? null
};
if (identity.pageType !== 'schematic') {
  return {
    hostVersion: hostVersion || null,
    identity,
    payload: null,
    identityError: {code: 'PAGE_MISMATCH', message: 'focused document is not a schematic'}
  };
}
const payload = await eda.sch_Drc.check(true, false, true);
return {hostVersion: hostVersion || null, identity, payload};
"""

    if operation == OPERATION_CACHED:
        drc_line = "const payload = await eda.pcb_Drc.getDrcResult();"
    else:
        groups = "true" if include_groups else "false"
        drc_line = (
            "const payload = await eda.pcb_Drc.checkDetailed({"
            f"includeGroups: {groups}"
            "});"
        )
    # Keep this as a literal template.  In particular, do not add a generic
    # `__CLI__.args`, `eval`, `Function`, or user code escape hatch here.
    return """
const project = await eda.dmt_Project.getCurrentProjectInfo();
const document = await eda.dmt_SelectControl.getCurrentDocumentInfo();
const pcb = await eda.dmt_Pcb.getCurrentPcbInfo();
const hostVersion = eda.sys_Environment.getEditorCurrentVersion(true);
const identity = {
  projectUuid: project?.uuid ?? null,
  pageUuid: pcb?.uuid ?? null,
  pageType: document?.documentType === 3 && pcb ? 'pcb' : 'non-pcb',
  documentUuid: document?.uuid ?? null,
  documentType: document?.documentType ?? null
};
if (identity.pageType !== 'pcb') {
  return {
    hostVersion: hostVersion || null,
    identity,
    payload: null,
    identityError: {code: 'PAGE_MISMATCH', message: 'focused document is not a PCB'}
  };
}
""" + drc_line + """
return {hostVersion: hostVersion || null, identity, payload};
"""


def build_identity_source(page_type: str) -> str:
    """Return a fixed identity-only read, with no caller data in JavaScript."""
    if page_type == PAGE_TYPE_SCHEMATIC:
        return """
const project = await eda.dmt_Project.getCurrentProjectInfo();
const document = await eda.dmt_SelectControl.getCurrentDocumentInfo();
const schematic = await eda.dmt_Schematic.getCurrentSchematicPageInfo();
const hostVersion = eda.sys_Environment.getEditorCurrentVersion(true);
const identity = {
  projectUuid: project?.uuid ?? null,
  pageUuid: schematic?.uuid ?? null,
  pageType: document?.documentType === 1 && schematic ? 'schematic' : 'non-schematic',
  documentUuid: document?.uuid ?? null,
  documentType: document?.documentType ?? null
};
return {hostVersion: hostVersion || null, identity};
"""
    if page_type == PAGE_TYPE_PCB:
        return """
const project = await eda.dmt_Project.getCurrentProjectInfo();
const document = await eda.dmt_SelectControl.getCurrentDocumentInfo();
const pcb = await eda.dmt_Pcb.getCurrentPcbInfo();
const hostVersion = eda.sys_Environment.getEditorCurrentVersion(true);
const identity = {
  projectUuid: project?.uuid ?? null,
  pageUuid: pcb?.uuid ?? null,
  pageType: document?.documentType === 3 && pcb ? 'pcb' : 'non-pcb',
  documentUuid: document?.uuid ?? null,
  documentType: document?.documentType ?? null
};
return {hostVersion: hostVersion || null, identity};
"""
    raise LcedaCliAdapterError(f"unsupported identity page type: {page_type!r}")


def _base_envelope(operation: str, cli_version: str | None) -> dict[str, Any]:
    if operation == OPERATION_CACHED:
        capability = CAPABILITY_CACHED
    elif operation == OPERATION_GET_FRESH:
        capability = CAPABILITY_FRESH
    elif operation == OPERATION_SCHEMATIC_FRESH:
        capability = CAPABILITY_SCHEMATIC
    else:
        # A rejected operation must not claim that any host capability ran.
        capability = None
    return {
        "schema": EVIDENCE_SCHEMA,
        "source": SOURCE,
        "operation": operation,
        "hostVersion": None,
        "cliVersion": cli_version if isinstance(cli_version, str) and cli_version else None,
        "projectUuid": None,
        "pageUuid": None,
        "pageType": None,
        "capability": capability,
        "payload": None,
        "coverage": {
            "state": "unreadable",
            "totalCount": None,
            "failedItems": None,
            "violationsReturned": None,
            "complete": False,
        },
        "unsupported": [],
        "unreadable": [],
        "error": None,
        "payloadSha256": None,
    }


def _error(code: str, message: str, **detail: Any) -> dict[str, Any]:
    row: dict[str, Any] = {"code": code, "message": message}
    if detail:
        row["detail"] = detail
    return row


def _failure(
    operation: str,
    cli_version: str | None,
    code: str,
    message: str,
    *,
    unreadable: Sequence[str] = (),
    **detail: Any,
) -> dict[str, Any]:
    result = _base_envelope(operation, cli_version)
    result["error"] = _error(code, message, **detail)
    result["unreadable"] = list(unreadable)
    if not result["cliVersion"]:
        result["unreadable"].append("cliVersion")
    return result


def _text(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _number(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and not value.is_integer():
        return None
    value = int(value)
    return value if value >= 0 else None


def _decode_stdout(stdout: Any) -> dict[str, Any]:
    if not isinstance(stdout, str) or not stdout.strip():
        raise LcedaCliAdapterError("official CLI returned empty stdout")
    try:
        value = json.loads(stdout)
    except (TypeError, ValueError) as exc:
        raise LcedaCliAdapterError(f"official CLI returned invalid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise LcedaCliAdapterError("official CLI envelope is not a JSON object")
    return value


def _argv(
    cli_path: str | Path,
    session: str,
    source: str,
    timeout_ms: int,
) -> list[str]:
    # Deliberately no `open`, `--code-file`, user `--code`, `--args`, or shell.
    return [
        str(cli_path),
        "invoke",
        "--session",
        session,
        "--code",
        source,
        "--timeout",
        str(timeout_ms),
    ]


def _default_runner(argv: Sequence[str], timeout_seconds: float) -> Any:
    return subprocess.run(
        list(argv),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_seconds,
        check=False,
    )


def _attach_identity(
    result: dict[str, Any], value: Mapping[str, Any], *, expected_page_type: str,
    expected_project_uuid: str | None = None,
    expected_page_uuid: str | None = None,
) -> tuple[dict[str, Any], bool]:
    identity = value.get("identity")
    if not isinstance(identity, Mapping):
        result["unreadable"].append("identity")
        result["error"] = _error("IDENTITY_UNREADABLE", "official CLI result did not include identity")
        return result, False

    result["hostVersion"] = _text(value.get("hostVersion"))
    result["projectUuid"] = _text(identity.get("projectUuid"))
    result["pageUuid"] = _text(identity.get("pageUuid"))
    result["pageType"] = _text(identity.get("pageType"))
    if not result["hostVersion"]:
        result["unreadable"].append("hostVersion")
    if not result["cliVersion"]:
        result["unreadable"].append("cliVersion")
    for field in ("projectUuid", "pageUuid", "pageType"):
        if not result[field]:
            result["unreadable"].append(field)

    if value.get("identityError"):
        identity_error = value.get("identityError")
        if isinstance(identity_error, Mapping):
            code = _text(identity_error.get("code")) or "PAGE_MISMATCH"
            message = _text(identity_error.get("message")) or (
                "focused document is not a schematic"
                if expected_page_type == PAGE_TYPE_SCHEMATIC
                else "focused document is not a PCB"
            )
        else:
            code, message = "PAGE_MISMATCH", (
                "focused document is not a schematic"
                if expected_page_type == PAGE_TYPE_SCHEMATIC
                else "focused document is not a PCB"
            )
        result["error"] = _error(code, message)
        if "pageType" not in result["unreadable"]:
            result["unreadable"].append("pageType")
        return result, False
    if not result["pageType"]:
        result["error"] = _error("IDENTITY_UNREADABLE", "project/page type identity is incomplete")
        return result, False
    if result["pageType"] != expected_page_type:
        result["error"] = _error(
            "PAGE_MISMATCH",
            "focused document is not a schematic"
            if expected_page_type == PAGE_TYPE_SCHEMATIC
            else "focused document is not a PCB",
        )
        return result, False
    if not result["projectUuid"] or not result["pageUuid"]:
        result["error"] = _error("IDENTITY_UNREADABLE", "project/page identity is incomplete")
        return result, False
    document_uuid = _text(identity.get("documentUuid"))
    if document_uuid and document_uuid != result["pageUuid"]:
        result["error"] = _error(
            "IDENTITY_MISMATCH", "focused document and page UUID disagree",
            documentUuid=document_uuid, pageUuid=result["pageUuid"],
        )
        return result, False
    for field, expected in (
        ("projectUuid", expected_project_uuid), ("pageUuid", expected_page_uuid),
    ):
        if expected is not None and identity.get(field) != expected:
            result["error"] = _error(
                "TARGET_MISMATCH", f"official CLI returned a different {field}",
                field=field, expected=expected, actual=identity.get(field),
            )
            return result, False
    return result, True


def _attach_payload(result: dict[str, Any], payload: Any, *, identity_ok: bool) -> dict[str, Any]:
    """Validate the host business result without judging the board."""
    result["payload"] = payload
    result["payloadSha256"] = payload_sha256(payload)
    if not isinstance(payload, Mapping):
        result["coverage"]["state"] = "unreadable"
        result["unreadable"].append("payload")
        result["error"] = result["error"] or _error(
            "INVALID_RESULT", "official CLI value.payload is not an IPCB_DrcResult object"
        )
        return result

    state = payload.get("state")
    total_count = _number(payload.get("totalCount"))
    failed_items = _number(payload.get("failedItems"))
    violations = payload.get("violations")
    result["coverage"].update({
        "state": state if state in STATES else "unreadable",
        "totalCount": total_count,
        "failedItems": failed_items,
        "violationsReturned": len(violations) if isinstance(violations, list) else None,
    })
    if state not in STATES:
        result["unreadable"].append("payload.state")
    if total_count is None:
        result["unreadable"].append("payload.totalCount")
    if failed_items is None:
        result["unreadable"].append("payload.failedItems")
    if not isinstance(violations, list):
        result["unreadable"].append("payload.violations")

    complete = bool(
        identity_ok
        and result["hostVersion"]
        and result["cliVersion"]
        and state in {"passed", "failed"}
        and total_count is not None
        and failed_items == 0
        and isinstance(violations, list)
        and total_count == len(violations)
    )
    result["coverage"]["complete"] = complete
    if state in {"notChecked", "checking", "incomplete"}:
        result["coverage"]["reason"] = f"host state is {state}; no complete DRC result"
    elif failed_items not in (None, 0):
        result["coverage"]["reason"] = "host reported failedItems; result is incomplete"
    elif not complete and not result["error"]:
        result["coverage"]["reason"] = "DRC payload or identity is incomplete"
    return result


def _attach_schematic_payload(
    result: dict[str, Any], payload: Any, *, identity_ok: bool
) -> dict[str, Any]:
    """Validate the raw ``ISCH_DrcError[]`` result without creating a verdict."""
    result["payload"] = payload
    result["payloadSha256"] = payload_sha256(payload)
    if not isinstance(payload, list):
        result["coverage"]["state"] = "unreadable"
        result["unreadable"].append("payload")
        result["error"] = result["error"] or _error(
            "INVALID_RESULT", "official CLI value.payload is not an ISCH_DrcError[] array"
        )
        return result

    result["coverage"].update({
        "state": "passed" if not payload else "failed",
        "totalCount": len(payload),
        "failedItems": None,
        "violationsReturned": len(payload),
    })
    complete = bool(
        identity_ok
        and result["hostVersion"]
        and result["cliVersion"]
    )
    result["coverage"]["complete"] = complete
    if not complete and not result["error"]:
        result["coverage"]["reason"] = "DRC payload or identity is incomplete"
    return result


def _record_transport(
    transport: dict[str, Any], *, stdout: Any = None, stderr: Any = None,
    returncode: int | None = None,
) -> None:
    """Keep captured output in full; byte output also keeps its exact base64.

    Normal subprocess output is decoded UTF-8 text. TimeoutExpired may instead
    carry bytes, including incomplete UTF-8. Hash those bytes before decoding,
    and retain base64 so the diagnostic is recoverable without guessing.
    """
    transport["returncode"] = returncode
    for name, value in (("stdout", stdout), ("stderr", stderr)):
        if isinstance(value, bytes):
            blob = value
            transport[name] = value.decode("utf-8", errors="replace")
            transport[name + "Base64"] = base64.b64encode(value).decode("ascii")
        elif isinstance(value, str):
            blob = value.encode("utf-8")
            transport[name] = value
        else:
            blob = None
            transport[name] = None
        transport[name + "Sha256"] = hashlib.sha256(blob).hexdigest() if blob is not None else None


def collect_drc_evidence(
    cli_path: str | Path,
    session: str,
    operation: str,
    *,
    include_groups: bool = False,
    cli_version: str | None = None,
    timeout_ms: int = 60_000,
    runner: Runner | None = None,
    expected_project_uuid: str | None = None,
    expected_page_uuid: str | None = None,
) -> dict[str, Any]:
    """Run one fixed official CLI read and return a boardwise evidence envelope.

    The function is intentionally synchronous like the existing CLI adapters.
    A transport/business failure is represented in the envelope and never
    converted into ``violations=[]``.  ``operation`` is closed; ``runner`` is
    the only dependency injection point and receives the fully constructed argv
    plus a timeout in seconds. Optional target UUIDs are compared against the
    returned identity after the fixed invocation: TARGET_MISMATCH does not mean
    the host DRC was never called. No caller data is interpolated into JavaScript.

    Every result carries invocation and transport receipts, including refusals
    and exceptions. Raw captured stdout/stderr stay local in this envelope;
    consumers must not publish them as anonymized evidence without review.
    """
    invocation = {
        "session": session.strip() if isinstance(session, str) else None,
        "timeoutMs": timeout_ms,
        "includeGroups": include_groups,
        "expectedProjectUuid": expected_project_uuid,
        "expectedPageUuid": expected_page_uuid,
        "sourceSha256": None,
        "attempted": False,
    }
    transport: dict[str, Any] = {}
    _record_transport(transport)

    def receipt(result: dict[str, Any]) -> dict[str, Any]:
        result["invocation"] = dict(invocation)
        result["transport"] = dict(transport)
        return result

    def failed(code: str, message: str, **detail: Any) -> dict[str, Any]:
        return receipt(_failure(
            operation if isinstance(operation, str) else "", cli_version, code, message, **detail,
        ))

    if operation not in OPERATIONS:
        return failed("UNSUPPORTED_OPERATION", f"unsupported LCEDA CLI operation: {operation!r}")
    if not isinstance(session, str) or not session.strip():
        return failed("INVALID_SESSION", "official CLI session is required")
    if not isinstance(timeout_ms, int) or isinstance(timeout_ms, bool) or not 1 <= timeout_ms <= 86_400_000:
        return failed("INVALID_TIMEOUT", "timeout_ms must be 1..86400000")
    if not isinstance(include_groups, bool):
        return failed("INVALID_OPTIONS", "include_groups must be a bool")
    for name, target in (
        ("expected_project_uuid", expected_project_uuid),
        ("expected_page_uuid", expected_page_uuid),
    ):
        if target is not None and (not isinstance(target, str) or not target or target != target.strip()):
            return failed("INVALID_TARGET", f"{name} must be a non-blank UUID without surrounding whitespace")
    source = build_invoke_source(operation, include_groups=include_groups)
    invocation["sourceSha256"] = hashlib.sha256(source.encode("utf-8")).hexdigest()
    argv = _argv(cli_path, session.strip(), source, timeout_ms)
    call = runner or _default_runner
    result = _base_envelope(operation, cli_version)
    try:
        invocation["attempted"] = True
        completed = call(argv, timeout_ms / 1000.0)
    except subprocess.TimeoutExpired as exc:
        _record_transport(transport, stdout=exc.output, stderr=exc.stderr)
        return failed("REQUEST_TIMEOUT", "official CLI invoke timed out",
                      stderr=transport["stderr"] or "")
    except OSError as exc:
        return failed("PROCESS_ERROR", f"could not start official CLI: {exc}")
    except Exception as exc:  # noqa: BLE001 - injected runner/transport is disclosed
        return failed("RUNNER_ERROR", f"official CLI runner failed: {exc}")

    stdout = getattr(completed, "stdout", "")
    stderr = getattr(completed, "stderr", "")
    returncode = getattr(completed, "returncode", 0)
    _record_transport(transport, stdout=stdout, stderr=stderr, returncode=returncode)
    stderr = transport["stderr"]
    try:
        envelope = _decode_stdout(stdout)
    except LcedaCliAdapterError as exc:
        return failed("INVALID_ENVELOPE", str(exc), stderr=stderr, returncode=returncode)
    if envelope.get("ok") is not True:
        error = envelope.get("error")
        if isinstance(error, Mapping):
            code = _text(error.get("code")) or "CLI_ERROR"
            message = _text(error.get("message")) or "official CLI returned ok=false"
        else:
            code, message = "CLI_ERROR", "official CLI returned ok=false without an error object"
        return failed(code, message, stderr=stderr, returncode=returncode)
    if returncode not in (0, None):
        return failed("PROCESS_ERROR", f"official CLI exited with code {returncode}",
                      stderr=stderr, returncode=returncode)
    value = envelope.get("value")
    if not isinstance(value, Mapping):
        return failed("INVALID_RESULT", "official CLI ok=true did not contain a value object", stderr=stderr)

    expected_page_type = (
        PAGE_TYPE_SCHEMATIC if operation == OPERATION_SCHEMATIC_FRESH else PAGE_TYPE_PCB
    )
    result, identity_ok = _attach_identity(
        result, value, expected_page_type=expected_page_type,
        expected_project_uuid=expected_project_uuid, expected_page_uuid=expected_page_uuid,
    )
    if not identity_ok:
        # A page/identity refusal is not a zero-violation result, even if a
        # malformed caller/host envelope happens to carry a payload field.
        return receipt(result)
    payload = value.get("payload")
    if operation == OPERATION_SCHEMATIC_FRESH:
        result = _attach_schematic_payload(result, payload, identity_ok=identity_ok)
    else:
        result = _attach_payload(result, payload, identity_ok=identity_ok)
    if not result["cliVersion"] and "cliVersion" not in result["unreadable"]:
        result["unreadable"].append("cliVersion")
    return receipt(result)


def preflight_session(
    cli_path: str | Path,
    session: str,
    *,
    expected_project_uuid: str,
    expected_page_uuid: str,
    expected_page_type: str,
    cli_version: str | None = None,
    timeout_ms: int = 10_000,
    runner: Runner | None = None,
) -> dict[str, Any]:
    """Read and compare the identity of one explicitly selected CLI session.

    No executable is launched unless the caller supplies a runner. A successful
    receipt proves only the identity read at that instant; it does not reserve
    the editor focus or authorize a later operation.
    """
    result: dict[str, Any] = {
        "schema": PREFLIGHT_SCHEMA,
        "source": SOURCE,
        "hostVersion": None,
        "cliVersion": _text(cli_version),
        "projectUuid": None,
        "pageUuid": None,
        "pageType": None,
        "unreadable": [],
        "error": None,
        "coverage": {"complete": False},
        "invocation": {
            "session": session if isinstance(session, str) else None,
            "timeoutMs": timeout_ms,
            "expectedProjectUuid": expected_project_uuid,
            "expectedPageUuid": expected_page_uuid,
            "expectedPageType": expected_page_type,
            "sourceSha256": None,
            "attempted": False,
        },
        "transport": {},
    }
    invocation, transport = result["invocation"], result["transport"]
    _record_transport(transport)

    def failed(code: str, message: str, **detail: Any) -> dict[str, Any]:
        result["error"] = _error(code, message, **detail)
        return result

    if not isinstance(session, str) or not session or session != session.strip():
        return failed("INVALID_SESSION", "session must be non-blank without surrounding whitespace")
    for name, target in (
        ("expected_project_uuid", expected_project_uuid),
        ("expected_page_uuid", expected_page_uuid),
    ):
        if not isinstance(target, str) or not target or target != target.strip():
            return failed("INVALID_TARGET", f"{name} must be non-blank without surrounding whitespace")
    if expected_page_type not in (PAGE_TYPE_PCB, PAGE_TYPE_SCHEMATIC):
        return failed("INVALID_PAGE_TYPE", "expected_page_type must be schematic or pcb")
    if not isinstance(timeout_ms, int) or isinstance(timeout_ms, bool) or not 1 <= timeout_ms <= 86_400_000:
        return failed("INVALID_TIMEOUT", "timeout_ms must be 1..86400000")
    source = build_identity_source(expected_page_type)
    invocation["sourceSha256"] = hashlib.sha256(source.encode("utf-8")).hexdigest()
    if runner is None:
        return failed("CLI_NOT_READY", "an explicitly verified CLI runner is required")
    argv = _argv(cli_path, session, source, timeout_ms)
    try:
        invocation["attempted"] = True
        completed = runner(argv, timeout_ms / 1000.0)
    except subprocess.TimeoutExpired as exc:
        _record_transport(transport, stdout=exc.output, stderr=exc.stderr)
        return failed("REQUEST_TIMEOUT", "official CLI identity read timed out")
    except OSError as exc:
        return failed("PROCESS_ERROR", f"could not start official CLI: {exc}")
    except Exception as exc:  # noqa: BLE001 - injected runner failures remain evidence
        return failed("RUNNER_ERROR", f"official CLI runner failed: {exc}")
    stdout = getattr(completed, "stdout", "")
    returncode = getattr(completed, "returncode", 0)
    _record_transport(
        transport, stdout=stdout, stderr=getattr(completed, "stderr", ""), returncode=returncode,
    )
    try:
        envelope = _decode_stdout(stdout)
    except LcedaCliAdapterError as exc:
        return failed("INVALID_ENVELOPE", str(exc))
    if envelope.get("ok") is not True:
        error = envelope.get("error")
        code = _text(error.get("code")) if isinstance(error, Mapping) else None
        message = _text(error.get("message")) if isinstance(error, Mapping) else None
        return failed(code or "CLI_ERROR", message or "official CLI returned ok=false")
    if returncode not in (0, None):
        return failed("PROCESS_ERROR", f"official CLI exited with code {returncode}")
    value = envelope.get("value")
    if not isinstance(value, Mapping):
        return failed("INVALID_RESULT", "official CLI ok=true did not contain a value object")
    result, identity_ok = _attach_identity(
        result, value, expected_page_type=expected_page_type,
        expected_project_uuid=expected_project_uuid, expected_page_uuid=expected_page_uuid,
    )
    if identity_ok and not _text(value["identity"].get("documentUuid")):
        result["unreadable"].append("documentUuid")
        return failed("IDENTITY_UNREADABLE", "focused document UUID is missing")
    result["coverage"]["complete"] = identity_ok and not result["unreadable"]
    return result


def discover_cli_installation(
    candidates: Sequence[str | Path] = (), *,
    environment: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Read explicit installation metadata without executing or searching PATH.

    BOARDWISE_LCEDA_CLI is consulted only in the supplied environment mapping.
    A caller may supply an install directory or its lceda-pro.exe. Package name
    and both static versions prove which installation was selected, never that
    its CLI launcher or editor API works. Duplicate paths collapse; multiple
    verified installations refuse selection rather than choosing the first.
    """
    result: dict[str, Any] = {
        "schema": "boardwise.lceda-cli-discovery/1", "ok": False,
        "cliPath": None, "installRoot": None, "version": None,
        "packageVersion": None, "runtimeVerified": False,
        "candidates": [], "error": None,
    }
    supplied = list(candidates)
    if environment and environment.get("BOARDWISE_LCEDA_CLI"):
        supplied.append(environment["BOARDWISE_LCEDA_CLI"])
    seen: set[Path] = set()
    valid: list[dict[str, Any]] = []
    for candidate in supplied:
        row = None
        try:
            path = Path(candidate).expanduser().resolve()
            if path.is_dir():
                path = path / "lceda-pro.exe"
            if path in seen:
                continue
            seen.add(path)
            row = {"cliPath": str(path), "packageName": None, "error": None}
            result["candidates"].append(row)
            if not path.is_file():
                row["error"] = _error("CLI_NOT_FOUND", "candidate executable does not exist")
                continue
            root = path.parent
            package = json.loads((root / "resources" / "app" / "package.json").read_text(encoding="utf-8-sig"))
            row["packageName"] = package.get("name") if isinstance(package, dict) else None
            if row["packageName"] != "client.pro.lceda.cn" or path.name.lower() != "lceda-pro.exe":
                row["error"] = _error("NOT_OFFICIAL_CLI", "candidate is not the verified LCEDA installation layout")
                continue
            version = (root / "version").read_text(encoding="utf-8-sig").strip()
            package_version = _text(package.get("version"))
            if not version or not package_version:
                row["error"] = _error("VERSION_UNREADABLE", "installation version or package version is missing")
                continue
            row.update({"installRoot": str(root), "version": version, "packageVersion": package_version})
            valid.append(row)
        except (OSError, ValueError, TypeError) as exc:
            # The candidate is retained even if its metadata cannot be read.
            error = _error("INSTALL_METADATA_UNREADABLE", str(exc))
            if row is not None:
                row["error"] = error
            else:
                result["candidates"].append({"cliPath": str(candidate), "packageName": None, "error": error})
    if len(valid) > 1:
        result["error"] = _error("CLI_AMBIGUOUS", "multiple verified CLI installations were supplied")
    elif not valid:
        rows = result["candidates"]
        result["error"] = rows[0]["error"] if len(rows) == 1 else _error(
            "CLI_NOT_FOUND", "no verified official CLI installation was supplied",
        )
    else:
        result.update({key: valid[0][key] for key in ("cliPath", "installRoot", "version", "packageVersion")})
        result["ok"] = True
    return result


_PROBE_COMMANDS = {
    "doctor": ("doctor",),
    "session-list": ("session", "list"),
    "help": ("--help",),
}


def probe_cli_command(
    cli_path: str | Path, command: str, *, timeout_ms: int = 10_000,
    runner: Runner | None = None,
) -> dict[str, Any]:
    """Run a closed diagnostic through an explicitly supplied launcher runner.

    There is deliberately no default subprocess launcher: the installed exe's
    --help was observed to enter/reuse the GUI, while cli-node.js on its own
    lacks LCEDA_CLI_CTX. A static install discovery cannot authorize either
    launch route. An integration must first verify and inject its launcher;
    tests inject a fake. No open/invoke/session mutation is in this map.
    """
    result: dict[str, Any] = {
        "schema": "boardwise.lceda-cli-probe/1", "ok": False,
        "command": command, "format": None, "envelope": None, "error": None,
        "invocation": {"attempted": False, "timeoutMs": timeout_ms, "argv": None},
        "transport": {},
    }
    transport = result["transport"]
    _record_transport(transport)

    def refuse(code: str, message: str) -> dict[str, Any]:
        result["error"] = _error(code, message)
        return result

    if not isinstance(command, str) or command not in _PROBE_COMMANDS:
        return refuse("UNSUPPORTED_COMMAND", "only doctor, session-list and help diagnostics are permitted")
    if not isinstance(timeout_ms, int) or isinstance(timeout_ms, bool) or not 1 <= timeout_ms <= 60_000:
        return refuse("INVALID_TIMEOUT", "diagnostic timeout_ms must be 1..60000")
    if runner is None:
        return refuse("CLI_NOT_READY", "no verified launcher runner supplied; no process was started")
    argv = [str(cli_path), *_PROBE_COMMANDS[command]]
    result["invocation"]["argv"] = argv
    result["invocation"]["attempted"] = True
    try:
        completed = runner(argv, timeout_ms / 1000)
    except subprocess.TimeoutExpired as exc:
        _record_transport(transport, stdout=exc.output, stderr=exc.stderr)
        return refuse("REQUEST_TIMEOUT", "official CLI diagnostic timed out")
    except Exception as exc:  # noqa: BLE001 — launcher failures are diagnostic facts
        return refuse("PROCESS_ERROR", f"could not run official CLI diagnostic: {exc}")
    stdout = getattr(completed, "stdout", None)
    _record_transport(
        transport, stdout=stdout, stderr=getattr(completed, "stderr", None),
        returncode=getattr(completed, "returncode", None),
    )
    output = (transport["stdout"] or "") + "\n" + (transport["stderr"] or "")
    if "LCEDA_CLI_CTX" in output and "missing" in output.lower():
        # A missing Electron launch context is not an unsupported host API.
        if isinstance(stdout, str):
            try:
                result["envelope"] = _decode_stdout(stdout)
                result["format"] = "json"
            except LcedaCliAdapterError:
                pass
        return refuse("CLI_CONTEXT_UNAVAILABLE", "official CLI launch context is missing")
    if transport["returncode"] != 0:
        return refuse("PROCESS_ERROR", f"official CLI diagnostic exited with {transport['returncode']!r}")
    if command == "help":
        if not isinstance(stdout, str) or not stdout.strip():
            return refuse("INVALID_OUTPUT", "help produced no text; CLI readiness is unproven")
        result["format"], result["ok"] = "text", True
        return result
    try:
        envelope = _decode_stdout(stdout)
    except LcedaCliAdapterError as exc:
        return refuse("INVALID_ENVELOPE", str(exc))
    result["envelope"], result["format"] = envelope, "json"
    if envelope.get("ok") is not True:
        error = envelope.get("error")
        error = error if isinstance(error, Mapping) else {}
        return refuse(_text(error.get("code")) or "CLI_ERROR", _text(error.get("message")) or "official CLI returned ok=false")
    value = envelope.get("value")
    if command == "doctor":
        if not isinstance(value, Mapping):
            return refuse("INVALID_RESULT", "doctor did not return a diagnostic object")
        if value.get("connected") is not True:
            return refuse("CLI_NOT_READY", "official CLI endpoint is not connected")
    elif not isinstance(value, list):
        return refuse("INVALID_RESULT", "session list did not return an array")
    elif not value:
        return refuse("CLI_NOT_READY", "no official CLI session was reported")
    result["ok"] = True
    return result


__all__ = [
    "CAPABILITY_CACHED",
    "CAPABILITY_FRESH",
    "CAPABILITY_SCHEMATIC",
    "DOCUMENT_TYPE_PCB",
    "DOCUMENT_TYPE_SCHEMATIC",
    "EVIDENCE_SCHEMA",
    "PREFLIGHT_SCHEMA",
    "LcedaCliAdapterError",
    "OPERATION_CACHED",
    "OPERATION_GET_FRESH",
    "OPERATION_SCHEMATIC_FRESH",
    "OPERATIONS",
    "PAGE_TYPE_PCB",
    "PAGE_TYPE_SCHEMATIC",
    "build_invoke_source",
    "build_identity_source",
    "collect_drc_evidence",
    "discover_cli_installation",
    "payload_sha256",
    "probe_cli_command",
    "preflight_session",
]
