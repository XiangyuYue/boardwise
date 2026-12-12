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
import binascii
import hashlib
import io
import json
import os
import re
import signal
import stat
import struct
import subprocess
import zipfile
import zlib
from collections.abc import Callable, Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

EVIDENCE_SCHEMA = "boardwise.lceda-cli-evidence/1"
PREFLIGHT_SCHEMA = "boardwise.lceda-cli-preflight/1"
SOURCE = "lceda-cli"

OPERATION_CACHED = "cached"
OPERATION_GET_FRESH = "get-fresh"
OPERATION_SCHEMATIC_FRESH = "schematic-fresh"
OPERATION_SCHEMATIC_NETLIST = "schematic-netlist"
OPERATION_SCHEMATIC_RENDER = "schematic-render-png"
OPERATIONS = frozenset({
    OPERATION_CACHED,
    OPERATION_GET_FRESH,
    OPERATION_SCHEMATIC_FRESH,
    OPERATION_SCHEMATIC_NETLIST,
    OPERATION_SCHEMATIC_RENDER,
})

CAPABILITY_CACHED = "PCB_Drc.getDrcResult"
CAPABILITY_FRESH = "PCB_Drc.checkDetailed"
CAPABILITY_SCHEMATIC = "SCH_Drc.check"
CAPABILITY_SCHEMATIC_NETLIST = "SCH_ManufactureData.getNetlistFile"
CAPABILITY_SCHEMATIC_RENDER = "SCH_ManufactureData.getPngFile"

#: The one netlist format this adapter is allowed to request.  ``Protel2`` is
#: the host's net-grouped text format; the default ``JLCEDA`` form is JSON and
#: deliberately not reachable here, and the caller never supplies a format.
NETLIST_FORMAT = "Protel2"

PAGE_TYPE_PCB = "pcb"
DOCUMENT_TYPE_PCB = 3
PAGE_TYPE_SCHEMATIC = "schematic"
DOCUMENT_TYPE_SCHEMATIC = 1
STATES = frozenset({"notChecked", "checking", "passed", "failed", "incomplete"})
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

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

    if operation == OPERATION_SCHEMATIC_NETLIST:
        # One fixed schematic read: identity first, then the supported File
        # API with the Protel2 format. The file stays in memory and crosses the
        # invoke boundary as base64 bytes. No save/export or caller data enters
        # this source.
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
    format: 'Protel2',
    identityError: {code: 'PAGE_MISMATCH', message: 'focused document is not a schematic'}
  };
}
const file = await eda.sch_ManufactureData.getNetlistFile(undefined, 'Protel2');
if (!file) {
  return {
    hostVersion: hostVersion || null,
    identity,
    payload: null,
    format: 'Protel2',
    netlistError: {code: 'NETLIST_EMPTY', message: 'getNetlistFile returned no file'}
  };
}
let buffer;
try {
  buffer = await file.arrayBuffer();
} catch (error) {
  return {
    hostVersion: hostVersion || null,
    identity,
    payload: null,
    format: 'Protel2',
    netlistError: {code: 'NETLIST_UNREADABLE', message: 'file.arrayBuffer() failed'}
  };
}
if (!buffer) {
  return {
    hostVersion: hostVersion || null,
    identity,
    payload: null,
    format: 'Protel2',
    netlistError: {code: 'NETLIST_UNREADABLE', message: 'file.arrayBuffer() returned no bytes'}
  };
}
const bytes = new Uint8Array(buffer);
let binary = '';
const chunkSize = 0x8000;
for (let offset = 0; offset < bytes.length; offset += chunkSize) {
  binary += String.fromCharCode.apply(null, bytes.subarray(offset, offset + chunkSize));
}
return {
  hostVersion: hostVersion || null,
  identity,
  payload: {base64: btoa(binary), bytes: bytes.length},
  format: 'Protel2'
};
"""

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

    if operation == OPERATION_SCHEMATIC_RENDER:
        # One fixed native PNG read: identity first, then exactly one
        # `getPngFile()` call with no arguments (no caller file name, no
        # resolution). A File cannot be handed across the CLI boundary, so its
        # ArrayBuffer is base64-encoded in-page. Nothing here writes a file,
        # opens a document, saves, exports or evaluates caller code.
        return """
async function readFocus() {
  const project = await eda.dmt_Project.getCurrentProjectInfo();
  const document = await eda.dmt_SelectControl.getCurrentDocumentInfo();
  const page = await eda.dmt_Schematic.getCurrentSchematicPageInfo();
  const identity = {
    projectUuid: project?.uuid ?? null,
    pageUuid: page?.uuid ?? null,
    pageType: document?.documentType === 1 && page ? 'schematic' : 'non-schematic',
    documentUuid: document?.uuid ?? null,
    documentType: document?.documentType ?? null
  };
  let snapshot = null;
  if (identity.pageType === 'schematic' && page.uuid && document.uuid === page.uuid) {
    try {
      const sch = await eda.dmt_Schematic.getCurrentSchematicInfo();
      if (sch?.uuid && sch.uuid === page.parentSchematicUuid &&
          sch.parentProjectUuid === project?.uuid && Array.isArray(sch.page) &&
          sch.page.length <= 256 && sch.page.every(p => p?.parentSchematicUuid === sch.uuid)) {
        snapshot = {
          project:project.uuid, focus:page.uuid, document:document.uuid,
          parent:sch.uuid, schematic:sch.name, pages:sch.page.map(p => ({uuid:p.uuid, name:p.name}))
        };
      }
    } catch {
      // The native single-PNG path does not require the optional archive inventory.
    }
  }
  return {identity, snapshot};
}
const {identity, snapshot:before} = await readFocus();
const hostVersion = eda.sys_Environment.getEditorCurrentVersion(true);
if (identity.pageType !== 'schematic') {
  return {
    hostVersion: hostVersion || null,
    identity,
    payload: null,
    identityError: {code: 'PAGE_MISMATCH', message: 'focused document is not a schematic'}
  };
}
if (!identity.projectUuid || !identity.pageUuid || identity.documentUuid !== identity.pageUuid) {
  return {
    hostVersion, identity, payload:null,
    identityError:{code:'IDENTITY_MISMATCH', message:'inconsistent schematic focus'}
  };
}
const file = await eda.sch_ManufactureData.getPngFile();
const {identity:current, snapshot:after} = await readFocus();
if (JSON.stringify(identity) !== JSON.stringify(current)) {
  return {
    hostVersion, identity, payload:null,
    identityError:{code:'IDENTITY_MISMATCH', message:'schematic focus changed during render'}
  };
}
if (!file) {
  return {
    hostVersion: hostVersion || null,
    identity,
    payload: null,
    renderError: {code: 'RENDER_EMPTY', message: 'getPngFile returned no file'}
  };
}
let buffer;
try {
  buffer = await file.arrayBuffer();
} catch (error) {
  return {
    hostVersion: hostVersion || null,
    identity,
    payload: null,
    renderError: {code: 'RENDER_UNREADABLE', message: 'file.arrayBuffer() failed'}
  };
}
if (!buffer) {
  return {
    hostVersion: hostVersion || null,
    identity,
    payload: null,
    renderError: {code: 'RENDER_UNREADABLE', message: 'file.arrayBuffer() returned no bytes'}
  };
}
const bytes = new Uint8Array(buffer);
let binary = '';
const chunkSize = 0x8000;
for (let offset = 0; offset < bytes.length; offset += chunkSize) {
  binary += String.fromCharCode.apply(null, bytes.subarray(offset, offset + chunkSize));
}
const base64 = btoa(binary);
return {
  hostVersion: hostVersion || null,
  identity,
  payload: {name: typeof file.name === 'string' ? file.name : null, base64, bytes: bytes.length,
            ...(bytes[0] === 80 && bytes[1] === 75 ? {before, after} : {})}
};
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
    if operation == OPERATION_SCHEMATIC_RENDER:
        # A native PNG is bytes, not a DRC state.  Coverage says whether the
        # host actually produced a PNG; it never says the drawing looks right.
        return {
            "schema": EVIDENCE_SCHEMA,
            "source": SOURCE,
            "operation": operation,
            "hostVersion": None,
            "cliVersion": cli_version if isinstance(cli_version, str) and cli_version else None,
            "projectUuid": None,
            "pageUuid": None,
            "pageType": None,
            "capability": CAPABILITY_SCHEMATIC_RENDER,
            "payload": None,
            "coverage": {
                "available": False,
                "bytes": None,
                "sha256": None,
                "complete": False,
            },
            "unsupported": [],
            "unreadable": [],
            "error": None,
            "payloadSha256": None,
        }
    if operation == OPERATION_SCHEMATIC_NETLIST:
        # A netlist is text, not a DRC state: the coverage block says whether
        # the host actually produced netlist text, never passed/failed.
        return {
            "schema": EVIDENCE_SCHEMA,
            "source": SOURCE,
            "operation": operation,
            "hostVersion": None,
            "cliVersion": cli_version if isinstance(cli_version, str) and cli_version else None,
            "projectUuid": None,
            "pageUuid": None,
            "pageType": None,
            "capability": CAPABILITY_SCHEMATIC_NETLIST,
            "payload": None,
            "coverage": {
                "available": False,
                "textBytes": None,
                "complete": False,
            },
            "unsupported": [],
            "unreadable": [],
            "error": None,
            "payloadSha256": None,
        }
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


_TASKKILL_TIMEOUT_SECONDS = 15.0
_COMMUNICATE_GRACE_SECONDS = 5.0
_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def _tree_kill_argv(pid: int) -> list[str]:
    """The single closed command used to end one timed-out child tree."""
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        raise ValueError("process id must be a positive integer")
    return ["taskkill", "/PID", str(pid), "/T", "/F"]


def _kill_windows_tree(pid: int) -> None:
    """End exactly this process tree, without naming any other process."""
    try:
        subprocess.run(
            _tree_kill_argv(pid),
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=_TASKKILL_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        # taskkill itself failed; the caller still gets one bounded reaping
        # attempt instead of waiting on a child that may never exit.
        pass


def _kill_process_tree(process: subprocess.Popen[bytes]) -> None:
    """Terminate this child and its descendants, never any other process."""
    if os.name == "nt":
        _kill_windows_tree(process.pid)
        return
    try:
        # The child was started in its own session, so this group is its tree.
        os.killpg(os.getpgid(process.pid), signal.SIGKILL)
    except OSError:
        process.kill()


def subprocess_runner(
    argv: Sequence[str], timeout_seconds: float,
) -> subprocess.CompletedProcess[bytes]:
    """Run exactly one adapter-built argv and return the raw captured bytes.

    ``shell`` is always False and the environment is inherited untouched: the
    official executable constructs its own ``LCEDA_CLI_CTX``.  ``argv`` is only
    the closed whitelist the adapter built (``_argv`` / ``_PROBE_COMMANDS``).
    stdout/stderr are captured as bytes so a partially written or timed-out
    envelope keeps its exact payload for the caller's UTF-8 decode.

    A timeout ends only this child's process tree (``taskkill /PID <pid> /T /F``
    on Windows, the child's own session group elsewhere) and re-raises
    ``TimeoutExpired`` with the bytes already received.  A launcher failure
    stays an ``OSError``.  Neither is converted into an empty envelope.
    """
    command = [str(part) for part in argv]
    if (
        not isinstance(timeout_seconds, (int, float))
        or isinstance(timeout_seconds, bool)
        or not timeout_seconds > 0
    ):
        raise ValueError("timeout_seconds must be a positive number")
    process = subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        shell=False,
        start_new_session=True,
        creationflags=_CREATE_NO_WINDOW,
    )
    try:
        stdout, stderr = process.communicate(timeout=timeout_seconds)
    except subprocess.TimeoutExpired as exc:
        _kill_process_tree(process)
        try:
            stdout, stderr = process.communicate(timeout=_COMMUNICATE_GRACE_SECONDS)
        except subprocess.TimeoutExpired:
            process.kill()
            stdout, stderr = process.communicate()
        raise subprocess.TimeoutExpired(
            command,
            timeout_seconds,
            output=stdout if stdout is not None else (exc.output or b""),
            stderr=stderr if stderr is not None else (exc.stderr or b""),
        ) from exc
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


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


def _attach_netlist_payload(
    result: dict[str, Any], payload: Any, *, identity_ok: bool,
    netlist_error: Any = None,
) -> dict[str, Any]:
    """Decode the host File bytes and keep its Protel2 text verbatim.

    This never turns the text into a net count, a DRC state or a clean board:
    an empty (or whitespace-only) string is ``NETLIST_EMPTY`` and incomplete.
    String payloads remain readable for evidence captured before the File API
    migration. The generated invocation source never calls the deprecated API.
    """
    result["payload"] = payload
    result["payloadSha256"] = payload_sha256(payload)

    if isinstance(netlist_error, Mapping):
        code = _text(netlist_error.get("code"))
        if code not in {"NETLIST_EMPTY", "NETLIST_UNREADABLE"}:
            code = "NETLIST_UNREADABLE"
        message = _text(netlist_error.get("message")) or (
            "official CLI could not read the netlist file"
        )
        result["unreadable"].append("payload")
        result["coverage"]["reason"] = message
        result["error"] = _error(code, message)
        return result

    text: str | None
    if isinstance(payload, str):
        # Read existing evidence created before the File API migration.
        text = payload
    elif isinstance(payload, Mapping):
        encoded = payload.get("base64")
        declared_bytes = payload.get("bytes")
        if (
            not isinstance(encoded, str)
            or isinstance(declared_bytes, bool)
            or not isinstance(declared_bytes, int)
            or declared_bytes < 0
        ):
            text = None
        else:
            try:
                data = base64.b64decode(encoded, validate=True)
            except (binascii.Error, ValueError):
                data = None
            if data is None or len(data) != declared_bytes:
                text = None
            else:
                try:
                    text = data.decode("utf-8", errors="strict")
                except UnicodeDecodeError:
                    text = None
    else:
        text = None

    if text is None:
        result["unreadable"].append("payload")
        result["error"] = _error(
            "NETLIST_UNREADABLE",
            "official CLI netlist File data is invalid base64, has an incorrect byte count, or is not UTF-8",
        )
        return result

    text_bytes = len(text.encode("utf-8"))
    result["payload"] = {"format": NETLIST_FORMAT, "text": text}
    result["payloadSha256"] = payload_sha256(result["payload"])
    result["coverage"]["textBytes"] = text_bytes
    if not text.strip():
        result["coverage"]["complete"] = False
        result["coverage"]["reason"] = "host returned empty netlist text"
        result["unreadable"].append("payload.text")
        result["error"] = _error(
            "NETLIST_EMPTY", "official CLI returned an empty netlist string"
        )
        return result

    result["coverage"]["available"] = True
    complete = bool(identity_ok and result["hostVersion"] and result["cliVersion"])
    result["coverage"]["complete"] = complete
    if not complete and not result["error"]:
        result["coverage"]["reason"] = "netlist text or identity/version is incomplete"
    return result


_PNG_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
_PNG_ALLOWED_BIT_DEPTHS = {
    0: (1, 2, 4, 8, 16),
    2: (8, 16),
    3: (1, 2, 4, 8),
    4: (8, 16),
    6: (8, 16),
}


def _png_structure_problem(
    data: bytes, uncovered: list[str] | None = None, *, decoded_limit: int = 0,
) -> str | None:
    """The first structural reason these bytes are not one complete PNG.

    A signature is eight bytes and nothing else: an 8-byte "PNG" is a file cut
    before its first chunk, and claiming it is an image is exactly the kind of
    placeholder success this evidence layer must never produce.  This walks the
    chunk stream the format defines — exactly one IHDR first with its 13 bytes
    of image facts and a matching CRC, at least one IDAT, then an empty IEND,
    every chunk CRC checked, and no bytes after IEND — and then proves the IDAT
    bodies really are one complete zlib stream: the stream must reach its end
    with no trailing bytes, and for a non-interlaced image the decompressed raw
    bytes must be exactly ``height * (1 + row bytes)`` for the IHDR's width,
    height, colour type and bit depth, with every filter byte 0..4.  An
    interlaced image is only proven to decompress; its Adam7 scanline lengths
    stay uncovered and are named in ``uncovered`` when a list is supplied.  It
    returns ``None`` only when the whole stream holds.
    """
    if not data.startswith(PNG_SIGNATURE):
        return "the bytes do not start with the PNG signature"
    offset = len(PNG_SIGNATURE)
    seen = {"IHDR": False, "IDAT": False, "IEND": False}
    idat_parts: list[bytes] = []
    image: dict[str, int] = {}
    while offset < len(data):
        if len(data) - offset < 12:
            return f"the chunk header at byte {offset} is truncated"
        length = int.from_bytes(data[offset:offset + 4], "big")
        ctype = data[offset + 4:offset + 8]
        if length > 0x7FFFFFFF:
            return f"the chunk at byte {offset} declares an impossible length {length}"
        end = offset + 12 + length
        if end > len(data):
            return f"the {ctype!r} chunk at byte {offset} is truncated"
        body = data[offset + 8:offset + 8 + length]
        crc = int.from_bytes(data[offset + 8 + length:end], "big")
        if zlib.crc32(ctype + body) & 0xFFFFFFFF != crc:
            return f"the {ctype!r} chunk at byte {offset} has a mismatched CRC"
        if not seen["IHDR"]:
            if ctype != b"IHDR" or length != 13:
                return "the first chunk is not a 13-byte IHDR"
            width, height, bit_depth, colour, compression, filtering, interlace = (
                struct.unpack(">IIBBBBB", body)
            )
            if width < 1 or height < 1:
                return f"the IHDR states an empty image ({width}x{height})"
            if bit_depth not in (1, 2, 4, 8, 16):
                return f"the IHDR states an invalid bit depth {bit_depth}"
            if colour not in (0, 2, 3, 4, 6):
                return f"the IHDR states an invalid colour type {colour}"
            if (compression, filtering) != (0, 0) or interlace not in (0, 1):
                return (
                    "the IHDR states an unknown compression/filter/interlace method "
                    f"({compression}, {filtering}, {interlace})"
                )
            if bit_depth not in _PNG_ALLOWED_BIT_DEPTHS[colour]:
                return (
                    f"the IHDR states an invalid bit depth {bit_depth} for "
                    f"colour type {colour}"
                )
            seen["IHDR"] = True
            image = {
                "width": width,
                "height": height,
                "bit_depth": bit_depth,
                "colour": colour,
                "interlace": interlace,
            }
        elif ctype == b"IHDR":
            return "the stream carries more than one IHDR chunk"
        elif ctype == b"IDAT":
            seen["IDAT"] = True
            idat_parts.append(body)
        elif ctype == b"IEND":
            if length != 0:
                return "the IEND chunk is not empty"
            seen["IEND"] = True
            offset = end
            break
        offset = end
    if not seen["IHDR"]:
        return "the stream ends before any IHDR chunk"
    if not seen["IDAT"]:
        return "the stream carries no IDAT chunk (no image data)"
    if not seen["IEND"]:
        return "the stream ends before the IEND chunk"
    if offset != len(data):
        return f"{len(data) - offset} byte(s) follow IEND"

    decompressor = zlib.decompressobj()
    try:
        raw = decompressor.decompress(b"".join(idat_parts), decoded_limit + 1 if decoded_limit else 0)
    except zlib.error as exc:
        return f"the IDAT stream is not a valid zlib stream ({exc})"
    if decoded_limit and len(raw) > decoded_limit:
        return "the IDAT stream exceeds the archive image budget"
    if not decompressor.eof:
        return "the IDAT stream ends before the zlib stream is complete"
    if decompressor.unused_data:
        return (
            f"{len(decompressor.unused_data)} byte(s) follow the zlib stream "
            "inside the IDAT chunks"
        )
    if image["interlace"]:
        if uncovered is not None:
            uncovered.append(
                "interlaced image: Adam7 pass boundaries are not checked against "
                "the IHDR scanline lengths (only zlib completeness is proven)"
            )
        return None
    channels = _PNG_CHANNELS[image["colour"]]
    row_bytes = (image["width"] * channels * image["bit_depth"] + 7) // 8
    expected = image["height"] * (1 + row_bytes)
    if len(raw) != expected:
        return (
            f"the IDAT stream decompresses to {len(raw)} byte(s), but the IHDR "
            f"{image['width']}x{image['height']} {image['bit_depth']}-bit colour "
            f"type {image['colour']} image needs {expected}"
        )
    for row in range(image["height"]):
        filter_type = raw[row * (1 + row_bytes)]
        if filter_type > 4:
            return f"scanline {row} states an unknown filter type {filter_type}"
    return None


def _render_invalid(result: dict[str, Any], reason: str, message: str, **detail: Any) -> dict[str, Any]:
    result["unreadable"].append("payload")
    result["error"] = _error("INVALID_RESULT", message, reason=reason, **detail)
    return result


_RENDER_ZIP_MAX_BYTES = 5 * 1024 * 1024
_RENDER_ZIP_MAX_DECODED = 256 * 1024 * 1024


class _UnsupportedRenderArchive(ValueError):
    """Only constant reason codes cross the evidence boundary."""


def _render_page_map(
    payload: Mapping[str, Any], project: str | None, page: str | None,
) -> tuple[str, list[str], int]:
    before = payload.get("before")
    if not project or not page or not isinstance(before, Mapping) or before != payload.get("after"):
        raise _UnsupportedRenderArchive("page-snapshot")
    if (before.get("project") != project or before.get("focus") != page
            or before.get("document") != page or not _text(before.get("parent"))):
        raise _UnsupportedRenderArchive("page-identity")
    pages = before.get("pages")
    if (not isinstance(pages, list) or not 1 <= len(pages) <= 256
            or not all(isinstance(p, Mapping) for p in pages)):
        raise _UnsupportedRenderArchive("page-table")
    schematic = before.get("schematic")
    names = [p.get("name") for p in pages]
    ids = [p.get("uuid") for p in pages]
    if not all(isinstance(s, str) and 0 < len(s) <= 256 and s == s.strip()
               for s in (schematic, *names, *ids)):
        raise _UnsupportedRenderArchive("page-table")
    if page not in ids or len(set(ids)) != len(ids) or len(set(names)) != len(names):
        raise _UnsupportedRenderArchive("ambiguous-page")
    return schematic, names, ids.index(page) + 1


def _render_member_names(
    entries: list[zipfile.ZipInfo], schematic: str, names: list[str],
) -> list[str]:
    """Reconstruct the *whole* filename set. ZIP order and substrings are not identities."""
    if len(entries) != len(names):
        raise _UnsupportedRenderArchive("member-count")
    for entry in entries:
        mode = stat.S_IFMT(entry.external_attr >> 16)
        if (len(entry.orig_filename) > 1024 or re.search(r"[/\\:\x00-\x1f]", entry.orig_filename)
                or mode not in (0, stat.S_IFREG) or entry.external_attr & 0x10
                or entry.flag_bits & 1 or entry.compress_type != zipfile.ZIP_STORED
                or not 0 < entry.file_size == entry.compress_size <= _RENDER_ZIP_MAX_BYTES):
            raise _UnsupportedRenderArchive("member-format")
    first = entries[0].filename
    stamp = re.search(r"_([0-9]{4})([-_])([0-9]{1,2})\2([0-9]{1,2})\.png\Z", first)
    if not stamp:
        raise _UnsupportedRenderArchive("member-date")
    try:
        date(int(stamp[1]), int(stamp[3]), int(stamp[4]))
    except ValueError:
        raise _UnsupportedRenderArchive("member-date") from None
    suffixes = [f"_{schematic}_{i}-{name}{stamp[0]}" for i, name in enumerate(names, 1)]
    prefixes = [first[:-len(s)] for s in suffixes if first.endswith(s)]
    if len(prefixes) != 1 or not prefixes[0]:
        raise _UnsupportedRenderArchive("member-name")
    ordered = [prefixes[0] + suffix for suffix in suffixes]
    if set(ordered) != {entry.filename for entry in entries}:
        raise _UnsupportedRenderArchive("page-map")
    return ordered


def _render_archive_png(
    data: bytes, payload: Mapping[str, Any], project: str | None, page: str | None,
) -> tuple[bytes, dict[str, Any]]:
    if not data.startswith(b"PK\x03\x04") or len(data) > _RENDER_ZIP_MAX_BYTES:
        raise _UnsupportedRenderArchive("archive-format-or-size")
    digest = hashlib.sha256(data).hexdigest()
    claimed = payload.get("sha256")
    if claimed is not None and (not isinstance(claimed, str) or claimed.lower() != digest):
        raise _UnsupportedRenderArchive("archive-sha256")
    schematic, names, index = _render_page_map(payload, project, page)
    # Only the observed plain, single-volume layout. Bound the central directory
    # before ZipFile allocates its entry table; no trailing data, ZIP64 or comment.
    if len(data) < 22 or data[-22:-18] != b"PK\x05\x06":
        raise _UnsupportedRenderArchive("archive-directory")
    disk, start, count, total, size, offset, comment = struct.unpack_from("<4H2IH", data, len(data) - 18)
    if (disk or start or comment or count != total or total != len(names)
            or offset + size != len(data) - 22 or size > total * 8192):
        raise _UnsupportedRenderArchive("archive-directory")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        ordered = _render_member_names(archive.infolist(), schematic, names)
        remaining = _RENDER_ZIP_MAX_DECODED
        for i, path in enumerate(ordered, 1):
            image = archive.read(path)  # bounded ZIP_STORED members, CRC verified by ZipFile
            if len(image) != archive.getinfo(path).file_size or len(image) < 33:
                raise _UnsupportedRenderArchive("member-size")
            width, height = struct.unpack_from(">II", image, 16)
            if not (1 <= width <= 4096 and 1 <= height <= 4096) or image[28] != 0:
                raise _UnsupportedRenderArchive("member-dimensions-or-interlace")
            # Bound inflation even for an IDAT stream that lies about its IHDR.
            bits = image[24] * _PNG_CHANNELS.get(image[25], 0)
            decoded = height * (1 + (width * bits + 7) // 8)
            remaining -= decoded
            if remaining < 0 or decoded > 128 * 1024 * 1024:
                raise _UnsupportedRenderArchive("archive-image-budget")
            if _png_structure_problem(image, decoded_limit=decoded):
                raise _UnsupportedRenderArchive("member-png")
            if i == index:
                selected = image
    return selected, {
        "method": "schematic-page-name-and-index/v1", "pageCount": len(names),
        "focusIndex": index, "bytes": len(data), "sha256": digest,
    }


def _attach_render_payload(
    result: dict[str, Any], payload: Any, *, identity_ok: bool,
    render_error: Any = None, expected_project: str | None = None, expected_page: str | None = None,
) -> dict[str, Any]:
    """Validate one native PNG without ever inventing an image.

    The host ``File`` never crosses the CLI boundary; the fixed JavaScript
    returns its ArrayBuffer as base64 plus the declared byte length.  This
    function decays that into summary facts (name/mediaType/bytes/sha256) and
    keeps the validated base64 under the temporary ``artifactBase64`` key for
    the CLI to write.  An undefined File, an unbound ZIP, a bad base64 body, a
    non-PNG signature, a size disagreement or a host digest disagreement is an
    explicit refusal — never a zero-byte or placeholder success.
    """
    result["payload"] = None
    result["payloadSha256"] = None

    if render_error is not None:
        code = _text(render_error.get("code")) if isinstance(render_error, Mapping) else None
        if code == "RENDER_EMPTY" or payload is None and code is None:
            result["error"] = _error(
                "RENDER_EMPTY", "official CLI returned no native PNG file",
            )
            return result
        # An ArrayBuffer conversion failure (or an unknown host render error)
        # is not an empty image: it is an unusable result.
        return _render_invalid(
            result, "array-buffer",
            "official CLI could not convert the native PNG File to bytes",
            hostCode=code,
        )
    if payload is None:
        result["error"] = _error("RENDER_EMPTY", "official CLI returned no native PNG file")
        return result
    if not isinstance(payload, Mapping):
        return _render_invalid(result, "payload", "native PNG payload is not an object")

    declared = payload.get("bytes")
    if isinstance(declared, bool) or not isinstance(declared, int) or declared <= 0:
        return _render_invalid(
            result, "size", "native PNG byte count is missing or not a positive integer",
            declared=declared,
        )

    encoded = payload.get("base64")
    if not isinstance(encoded, str) or not encoded:
        return _render_invalid(result, "base64", "native PNG base64 body is empty or not text")
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        return _render_invalid(result, "base64", "native PNG base64 body cannot be decoded")
    if len(data) != declared:
        return _render_invalid(
            result, "size", "native PNG byte count disagrees with its base64 body",
            declared=declared, decoded=len(data),
        )

    name = _text(payload.get("name"))
    if data[:4] == b"PK\x03\x04" or (name or "").lower().endswith(".zip"):
        try:
            if not result["hostVersion"] or not result["cliVersion"]:
                raise _UnsupportedRenderArchive("missing-version")
            data, result["archive"] = _render_archive_png(data, payload, expected_project, expected_page)
        except (zipfile.BadZipFile, ValueError, EOFError, NotImplementedError, OSError, struct.error) as exc:
            result["unsupported"].append("zip")
            result["error"] = _error(
                "UNSUPPORTED_ARCHIVE", "cannot bind the ZIP to one verified schematic page",
                reason=str(exc) if isinstance(exc, _UnsupportedRenderArchive) else "archive-invalid",
            )
            return result
        name = "schematic.png"
    if not data.startswith(PNG_SIGNATURE):
        return _render_invalid(
            result, "png-signature", "native render bytes are not a PNG image",
            magic=data[:8].hex(),
        )
    uncovered: list[str] = []
    structure_problem = None if "archive" in result else _png_structure_problem(data, uncovered)
    if structure_problem:
        return _render_invalid(
            result, "png-structure",
            f"native render bytes are not one complete PNG: {structure_problem}",
            bytes=len(data), magic=data[:8].hex(),
        )

    digest = hashlib.sha256(data).hexdigest()
    claimed = None if "archive" in result else payload.get("sha256")
    if claimed is not None and (not isinstance(claimed, str) or claimed.lower() != digest):
        return _render_invalid(
            result, "sha256", "native PNG digest disagrees with the decoded bytes",
            claimed=claimed if isinstance(claimed, str) else None, computed=digest,
        )

    summary = {
        "name": name,
        "mediaType": "image/png",
        "bytes": len(data),
        "sha256": digest,
    }
    result["payload"] = summary
    result["payloadSha256"] = payload_sha256(summary)
    result["artifactBase64"] = base64.b64encode(data).decode("ascii")
    result["coverage"].update({
        "available": True,
        "bytes": len(data),
        "sha256": digest,
    })
    if uncovered:
        result["coverage"]["uncovered"] = uncovered
    complete = bool(identity_ok and result["hostVersion"] and result["cliVersion"])
    result["coverage"]["complete"] = complete
    if not complete and not result["error"]:
        result["coverage"]["reason"] = "native PNG bytes or identity/version is incomplete"
    return result


def _redact_render_transport(transport: dict[str, Any], *, single_png: bool) -> None:
    """Withhold inline bytes and page metadata; never describe a refusal as a saved PNG."""
    if "stdoutRedacted" in transport:
        return
    captured = transport.get("stdoutBase64")
    if captured is not None:
        try:
            blob = base64.b64decode(captured)
        except (ValueError, binascii.Error):  # pragma: no cover - runner-owned capture
            blob = b""
    elif isinstance(transport.get("stdout"), str) and transport["stdout"]:
        blob = transport["stdout"].encode("utf-8")
    else:
        return
    transport.pop("stdoutBase64", None)
    transport["stdoutBytes"] = len(blob)
    if transport.get("stdoutSha256") is None:
        transport["stdoutSha256"] = hashlib.sha256(blob).hexdigest()
    if not single_png:
        transport["stdout"] = "<redacted: inline native render response>"
        transport["stdoutRedacted"] = (
            "raw render response withheld; original stdout bound by stdoutSha256/stdoutBytes"
        )
        return
    transport["stdout"] = "<redacted: inline native PNG base64 moved to the local artifact>"
    transport["stdoutRedacted"] = (
        "inline native PNG base64 removed from transport; raw stdout bytes are bound by "
        "stdoutSha256/stdoutBytes and the decoded PNG bytes moved to the local artifact"
    )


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


def _collect_fixed_evidence(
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

    This is the single invoke/transport path: every public collector below
    funnels into it, and the only dependency injection point is ``runner``,
    which receives the fully constructed argv plus a timeout in seconds.  A
    transport/business failure is represented in the envelope and never
    converted into an empty DRC or an empty netlist.  ``operation`` is closed.
    Optional target UUIDs are compared against the returned identity after the
    fixed invocation: TARGET_MISMATCH does not mean the host read never ran.
    No caller data is interpolated into JavaScript.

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
        if operation == OPERATION_SCHEMATIC_RENDER:
            _redact_render_transport(
                transport, single_png="archive" not in result and result["coverage"]["complete"],
            )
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
    call = runner or subprocess_runner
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
    # A bytes-capturing runner keeps the raw payload in transportBase64; the
    # envelope gate reads the UTF-8 decode of the same capture.
    stdout = transport["stdout"]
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
        PAGE_TYPE_SCHEMATIC
        if operation in (
            OPERATION_SCHEMATIC_FRESH,
            OPERATION_SCHEMATIC_NETLIST,
            OPERATION_SCHEMATIC_RENDER,
        )
        else PAGE_TYPE_PCB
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
    elif operation == OPERATION_SCHEMATIC_NETLIST:
        result = _attach_netlist_payload(
            result,
            payload,
            identity_ok=identity_ok,
            netlist_error=value.get("netlistError"),
        )
    elif operation == OPERATION_SCHEMATIC_RENDER:
        identity = value["identity"]
        result = _attach_render_payload(
            result, payload, identity_ok=identity_ok, render_error=value.get("renderError"),
            expected_project=expected_project_uuid,
            expected_page=expected_page_uuid if (
                identity.get("documentUuid") == expected_page_uuid
                and type(identity.get("documentType")) is int and identity["documentType"] == 1
            ) else None,
        )
    else:
        result = _attach_payload(result, payload, identity_ok=identity_ok)
    if not result["cliVersion"] and "cliVersion" not in result["unreadable"]:
        result["unreadable"].append("cliVersion")
    return receipt(result)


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
    """Collect native DRC evidence through the one fixed invoke path.

    ``operation`` stays closed to ``cached`` / ``get-fresh`` /
    ``schematic-fresh``.  A refused or incomplete DRC is never ``violations=[]``.
    """
    if operation == OPERATION_SCHEMATIC_NETLIST:
        raise LcedaCliAdapterError(
            "schematic netlist is not a DRC operation; use collect_schematic_netlist_evidence"
        )
    if operation == OPERATION_SCHEMATIC_RENDER:
        raise LcedaCliAdapterError(
            "schematic render is not a DRC operation; use collect_schematic_render_evidence"
        )
    return _collect_fixed_evidence(
        cli_path, session, operation,
        include_groups=include_groups, cli_version=cli_version, timeout_ms=timeout_ms,
        runner=runner, expected_project_uuid=expected_project_uuid,
        expected_page_uuid=expected_page_uuid,
    )


def collect_schematic_netlist_evidence(
    cli_path: str | Path,
    session: str,
    *,
    cli_version: str | None = None,
    timeout_ms: int = 60_000,
    runner: Runner | None = None,
    expected_project_uuid: str | None = None,
    expected_page_uuid: str | None = None,
) -> dict[str, Any]:
    """Read the focused schematic's ``Protel2`` netlist as text evidence.

    The format is fixed (``NETLIST_FORMAT``); there is no caller-selected
    format, no JavaScript input and no write-back.  The result is text evidence
    only: empty text is ``NETLIST_EMPTY`` and incomplete, and no DRC
    passed/failed state or board verdict is derived from it.
    """
    return _collect_fixed_evidence(
        cli_path, session, OPERATION_SCHEMATIC_NETLIST,
        include_groups=False, cli_version=cli_version, timeout_ms=timeout_ms,
        runner=runner, expected_project_uuid=expected_project_uuid,
        expected_page_uuid=expected_page_uuid,
    )


def collect_schematic_render_evidence(
    cli_path: str | Path,
    session: str,
    *,
    cli_version: str | None = None,
    timeout_ms: int = 60_000,
    runner: Runner | None = None,
    expected_project_uuid: str | None = None,
    expected_page_uuid: str | None = None,
) -> dict[str, Any]:
    """Render the focused schematic natively and return PNG evidence.

    The operation and its JavaScript are fixed: one ``getPngFile()`` call with
    no arguments after the identity read.  The returned ``payload`` is summary
    facts only (name/mediaType/bytes/sha256); the validated bytes are exposed
    once as the temporary ``artifactBase64`` for the CLI to write to a new file.
    ZIPs require a stable page inventory and a one-to-one mapping of the entire
    archive. A missing File, unbound ZIP or malformed image is an explicit refusal.
    """
    return _collect_fixed_evidence(
        cli_path, session, OPERATION_SCHEMATIC_RENDER,
        include_groups=False, cli_version=cli_version, timeout_ms=timeout_ms,
        runner=runner, expected_project_uuid=expected_project_uuid,
        expected_page_uuid=expected_page_uuid,
    )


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
    # Bytes runners keep their exact capture; the envelope gate reads its decode.
    stdout = transport["stdout"]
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
    """Run a closed diagnostic through the supplied launcher runner.

    This function holds no ambient launcher of its own: the integration layer
    binds the one closed runner (:func:`subprocess_runner`) and tests inject a
    fake. ``_PROBE_COMMANDS`` is the only command map, so no open/invoke/session
    mutation is reachable here. A launch failure, empty answer, timeout or
    non-JSON body stays an explicit refusal and is never runtime verification.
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
    # The runner captures bytes; everywhere else reads the UTF-8 decode of the
    # same capture, with the exact bytes retained under stdoutBase64.
    stdout = transport["stdout"]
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
    "CAPABILITY_SCHEMATIC_NETLIST",
    "CAPABILITY_SCHEMATIC_RENDER",
    "DOCUMENT_TYPE_PCB",
    "DOCUMENT_TYPE_SCHEMATIC",
    "EVIDENCE_SCHEMA",
    "NETLIST_FORMAT",
    "PREFLIGHT_SCHEMA",
    "LcedaCliAdapterError",
    "OPERATION_CACHED",
    "OPERATION_GET_FRESH",
    "OPERATION_SCHEMATIC_FRESH",
    "OPERATION_SCHEMATIC_NETLIST",
    "OPERATION_SCHEMATIC_RENDER",
    "OPERATIONS",
    "PAGE_TYPE_PCB",
    "PAGE_TYPE_SCHEMATIC",
    "build_invoke_source",
    "build_identity_source",
    "collect_drc_evidence",
    "collect_schematic_netlist_evidence",
    "collect_schematic_render_evidence",
    "discover_cli_installation",
    "payload_sha256",
    "probe_cli_command",
    "subprocess_runner",
    "preflight_session",
]
