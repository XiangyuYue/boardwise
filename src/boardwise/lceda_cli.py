"""Closed, read-only adapter for the LCEDA Pro command-line client.

This module is deliberately an assembly-layer boundary, not a second bridge and
not a review engine.  The official client can execute arbitrary JavaScript via
``invoke``; that surface is *not* exposed here.  The only sources this adapter
can send are the fixed DRC reads documented by the installed client: PCB
``getDrcResult``/``checkDetailed`` and schematic ``SCH_Drc.check``.

The result is a provenance/evidence envelope.  It never produces a boardwise
verdict and it never treats an absent or incomplete host answer as an empty DRC.
Callers may inject ``runner`` in tests; production callers must supply the
explicit executable path and an existing official CLI session id.  This module
does not open, stop, close, switch or focus an editor window.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

EVIDENCE_SCHEMA = "boardwise.lceda-cli-evidence/1"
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
    result: dict[str, Any], value: Mapping[str, Any], *, expected_page_type: str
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


def collect_drc_evidence(
    cli_path: str | Path,
    session: str,
    operation: str,
    *,
    include_groups: bool = False,
    cli_version: str | None = None,
    timeout_ms: int = 60_000,
    runner: Runner | None = None,
) -> dict[str, Any]:
    """Run one fixed official CLI read and return a boardwise evidence envelope.

    The function is intentionally synchronous like the existing CLI adapters.
    A transport/business failure is represented in the envelope and never
    converted into ``violations=[]``.  ``operation`` is closed; ``runner`` is
    the only dependency injection point and receives the fully constructed argv
    plus a timeout in seconds.
    """
    if operation not in OPERATIONS:
        return _failure(operation if isinstance(operation, str) else "", cli_version,
                        "UNSUPPORTED_OPERATION", f"unsupported LCEDA CLI operation: {operation!r}")
    if not isinstance(session, str) or not session.strip():
        return _failure(operation, cli_version, "INVALID_SESSION", "official CLI session is required")
    if not isinstance(timeout_ms, int) or isinstance(timeout_ms, bool) or not 1 <= timeout_ms <= 86_400_000:
        return _failure(operation, cli_version, "INVALID_TIMEOUT", "timeout_ms must be 1..86400000")
    if not isinstance(include_groups, bool):
        return _failure(operation, cli_version, "INVALID_OPTIONS", "include_groups must be a bool")
    source = build_invoke_source(operation, include_groups=include_groups)
    argv = _argv(cli_path, session.strip(), source, timeout_ms)
    call = runner or _default_runner
    result = _base_envelope(operation, cli_version)
    try:
        completed = call(argv, timeout_ms / 1000.0)
    except subprocess.TimeoutExpired as exc:
        return _failure(operation, cli_version, "REQUEST_TIMEOUT", "official CLI invoke timed out",
                        stderr=str(getattr(exc, "stderr", "") or ""))
    except OSError as exc:
        return _failure(operation, cli_version, "PROCESS_ERROR", f"could not start official CLI: {exc}")
    except Exception as exc:  # noqa: BLE001 - injected runner/transport is disclosed
        return _failure(operation, cli_version, "RUNNER_ERROR", f"official CLI runner failed: {exc}")

    stdout = getattr(completed, "stdout", "")
    stderr = getattr(completed, "stderr", "")
    returncode = getattr(completed, "returncode", 0)
    try:
        envelope = _decode_stdout(stdout)
    except LcedaCliAdapterError as exc:
        return _failure(operation, cli_version, "INVALID_ENVELOPE", str(exc), stderr=stderr,
                        returncode=returncode)
    if envelope.get("ok") is not True:
        error = envelope.get("error")
        if isinstance(error, Mapping):
            code = _text(error.get("code")) or "CLI_ERROR"
            message = _text(error.get("message")) or "official CLI returned ok=false"
        else:
            code, message = "CLI_ERROR", "official CLI returned ok=false without an error object"
        return _failure(operation, cli_version, code, message, stderr=stderr, returncode=returncode)
    if returncode not in (0, None):
        return _failure(operation, cli_version, "PROCESS_ERROR",
                        f"official CLI exited with code {returncode}", stderr=stderr,
                        returncode=returncode)
    value = envelope.get("value")
    if not isinstance(value, Mapping):
        return _failure(operation, cli_version, "INVALID_RESULT",
                        "official CLI ok=true did not contain a value object", stderr=stderr)

    expected_page_type = (
        PAGE_TYPE_SCHEMATIC if operation == OPERATION_SCHEMATIC_FRESH else PAGE_TYPE_PCB
    )
    result, identity_ok = _attach_identity(result, value, expected_page_type=expected_page_type)
    if not identity_ok:
        # A page/identity refusal is not a zero-violation result, even if a
        # malformed caller/host envelope happens to carry a payload field.
        return result
    payload = value.get("payload")
    if operation == OPERATION_SCHEMATIC_FRESH:
        result = _attach_schematic_payload(result, payload, identity_ok=identity_ok)
    else:
        result = _attach_payload(result, payload, identity_ok=identity_ok)
    if not result["cliVersion"] and "cliVersion" not in result["unreadable"]:
        result["unreadable"].append("cliVersion")
    return result


__all__ = [
    "CAPABILITY_CACHED",
    "CAPABILITY_FRESH",
    "CAPABILITY_SCHEMATIC",
    "DOCUMENT_TYPE_PCB",
    "DOCUMENT_TYPE_SCHEMATIC",
    "EVIDENCE_SCHEMA",
    "LcedaCliAdapterError",
    "OPERATION_CACHED",
    "OPERATION_GET_FRESH",
    "OPERATION_SCHEMATIC_FRESH",
    "OPERATIONS",
    "PAGE_TYPE_PCB",
    "PAGE_TYPE_SCHEMATIC",
    "build_invoke_source",
    "collect_drc_evidence",
    "payload_sha256",
]
