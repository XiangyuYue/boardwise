"""Official LCEDA CLI DRC evidence as an **independent** ``report.officialCli``.

Why this module exists (701 / review consumption). The official CLI's native DRC
reading is real evidence, but the review report had only two places to put it and
both are lies:

* ``report.evidence.channels`` is a **closed six-channel ledger**. Its merge
  functions rebuild exactly those six rows, so a seventh key is dropped on the
  next ``review-evidence`` run, and its status vocabulary
  (``collected``/``failed``/``not-attempted``) is about the bridge, not about a
  CLI read;
* ``report.drc`` is the board-level DRC section the offline rule engine owns —
  writing native CLI counts there changes the board's counts, which is exactly
  what a read-only evidence merge must never do.

So the native reading gets a root-level section of its own, merged by this
module, and nothing else in the report is touched. The section is evidence, not
a verdict: ``complete`` says the CLI reading was read whole, never that the
board passed, and this module computes no verdict, no count change and no
delivery disclosure code.

What is deliberately dumb here: the module performs no subprocess call. The
command in ``boardwise.cli`` reuses ``lceda_cli.preflight_session`` and
``lceda_cli.collect_drc_evidence`` (the one adapter, its one runner injection
point) and hands their envelopes to the pure functions below for fingerprinting,
merging and naming. ``write_capture`` is the only filesystem step, and it is
write-once: the file name is derived from the payload's own sha256, so two
different payloads can never collide and an identical payload is never rewritten.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Mapping

#: The report key this module owns. One spelling, imported by the CLI, the
#: markdown renderer and ``review-read`` so a section cannot be half-renamed.
OFFICIAL_CLI_KEY = "officialCli"

#: The result envelope of ``boardwise review-official-evidence``.
OFFICIAL_CLI_SCHEMA = "boardwise.review-official-evidence/1"

#: The section's own ``source``. Fixed, and distinct from the bridge's
#: ``live-capture``/``archive`` labels: two channels' evidence is never mixed.
OFFICIAL_CLI_SOURCE = "lceda-cli"

#: Capture files live beside the report and are named
#: ``lceda-cli-evidence-<kind>-<mode>-<page>-<sha256 prefix>.json``.
CAPTURE_PREFIX = "lceda-cli-evidence"

CAPTURE_KINDS = ("pcb", "schematic")
CAPTURE_MODES = ("cached", "get-fresh")
MODE_CACHED = "cached"
MODE_FRESH = "get-fresh"
MODE_NETLIST = "protel2"
MODE_RENDER = "render"

#: Render artifacts live beside the report and are named
#: ``lceda-cli-artifact-<kind>-<mode>-<page>-<sha256 prefix>.png``.
ARTIFACT_PREFIX = "lceda-cli-artifact"
ARTIFACT_SUFFIX = ".png"

#: Channels this command did **not** ask the official CLI for. Written out
#: explicitly so a reader cannot mistake an absent netlist/render row for a
#: collected one: ``notAttempted`` is a statement, an empty section would not be.
NOT_ATTEMPTED_CHANNELS = ("netlist", "render")

#: This command's exit codes. They describe **one collection**, never the board.
EXIT_OK = 0
EXIT_PARTIAL = 1
EXIT_INVALID = 2
EXIT_CANNOT_STATE = 3

#: Everything a capture file name may contain after the fixed prefix. A UUID is
#: already safe; this is the belt-and-braces guard so a hostile ``--page`` value
#: cannot escape the review directory through a file name.
_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


def report_project_uuid(report: object) -> str:
    """The project the **report** reviewed, from ``source.project.projectUuid``.

    One field and no fallback. A document UUID is a page id, and comparing it
    with the focused project would either refuse every honest run or "verify"
    the design against one of its own pages. ``""`` means the report cannot say
    which project it reviewed — legal input, but the merge then never claims the
    design was verified (exit 1).
    """
    if not isinstance(report, Mapping):
        return ""
    source = report.get("source")
    project = source.get("project") if isinstance(source, Mapping) else None
    if not isinstance(project, Mapping):
        return ""
    value = project.get("projectUuid")
    return str(value).strip() if isinstance(value, str) else ""


def input_problem(*, kind: str, mode: str | None, include_groups: bool) -> str:
    """Why this argument combination cannot run, or ``""`` when it can.

    A schematic DRC is one fixed fresh read: a caller-supplied mode would be
    silently ignored, and groups belong to the PCB host API, so both are refused
    by name (exit 2) instead of being dropped. ``--include-groups`` on a cached
    PCB read is the same refusal: a cached answer cannot honour the request, and
    answering as if it had would be evidence the caller did not ask for.
    """
    if kind not in CAPTURE_KINDS:
        return f"--kind 必须是 {'/'.join(CAPTURE_KINDS)} 之一（收到 {kind!r}）"
    if mode is not None and mode not in CAPTURE_MODES:
        return f"--mode 必须是 {'/'.join(CAPTURE_MODES)} 之一（收到 {mode!r}）"
    if kind == "schematic":
        if mode is not None:
            return "--kind schematic 不接受 --mode：原理图 DRC 只有一条固定的 fresh 读取"
        if include_groups:
            return "--kind schematic 不接受 --include-groups：分组只属于 PCB 宿主读取"
        return ""
    if include_groups and (mode or MODE_CACHED) != MODE_FRESH:
        return "--include-groups 需要 --mode get-fresh（cached 结果无法回答分组请求）"
    return ""


def project_problem(report_uuid: str, requested: str | None) -> str:
    """Why ``--project`` cannot be reconciled with this report, or ``""``.

    An omitted ``--project`` is fine: the report's own project is used and the
    identity block says whether that was possible. A **supplied** project that
    the report cannot confirm is refused (exit 2) before any runner starts — a
    named project the report does not know is not a row this command may add.
    """
    if not requested:
        return ""
    requested = requested.strip()
    if not requested:
        return "--project 不能是空白"
    if not report_uuid:
        return (
            "报告没有 source.project.projectUuid，无法把 --project 核成同一设计；"
            "省略 --project 可采集，但不会声称已核实"
        )
    if requested != report_uuid:
        return (
            f"--project {requested!r} 与报告的 source.project.projectUuid "
            f"{report_uuid!r} 不一致——本命令不把另一设计的原生证据并进这份报告"
        )
    return ""


def _safe(value: str) -> str:
    return _SAFE_NAME.sub("_", str(value))[:64]


def capture_file_name(*, kind: str, mode: str, page_uuid: str, sha256: str) -> str:
    """The deterministic capture file name for one payload digest.

    Deriving the name from the payload's own hash is what makes the two
    requirements hold at once: a *different* reading (another page, another
    ``checkedAt``, another violation list) always gets a new file and is
    preserved, while the *same* bytes are never written twice.
    """
    return (
        f"{CAPTURE_PREFIX}-{_safe(kind)}-{_safe(mode)}-"
        f"{_safe(page_uuid)}-{sha256[:16]}.json"
    )


def artifact_file_name(*, kind: str, mode: str, page_uuid: str, sha256: str) -> str:
    """The deterministic PNG artifact name: the image's own sha256 names it.

    Same rule as :func:`capture_file_name`, for the same reason: a different
    image always lands in a new file, and the identical bytes are never rewritten
    (they are read back and reused). A same-named file whose bytes disagree is a
    contradiction the writer refuses instead of overwriting.
    """
    return (
        f"{ARTIFACT_PREFIX}-{_safe(kind)}-{_safe(mode)}-"
        f"{_safe(page_uuid)}-{sha256[:16]}{ARTIFACT_SUFFIX}"
    )



def canonical_blob(payload: Any) -> bytes:
    """The one serialisation a capture file is written with, and hashed as.

    ``sort_keys`` + two-space indent + a trailing newline, exactly like
    ``live-evidence.json``: the same reading must hash to the same bytes today
    and tomorrow, because ``captureFile.sha256`` is how a later reader asks
    whether this is the file that was merged.
    """
    return (
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")


def payload_sha256(payload: Any) -> str:
    return hashlib.sha256(canonical_blob(payload)).hexdigest()


def write_capture(out_dir: Path, payload: Mapping[str, Any]) -> tuple[dict[str, Any], bool]:
    """Write one capture payload once; return ``(captureFile, reused)``.

    Write-once by construction: the target name carries the payload's sha256
    prefix, and an existing file is read back and compared rather than
    overwritten. ``reused=True`` means the identical bytes were already on disk
    and nothing was touched (not even a timestamp) — a repeated collection of one
    unchanged reading is not a new artifact.

    Raises ``OSError`` (directory missing/unwritable) or ``ValueError`` (an
    existing file whose bytes disagree with the name that names them, or a write
    that did not read back) — the caller maps both to exit 2 and keeps the
    report untouched.
    """
    if not out_dir.is_dir():
        raise OSError(f"review directory does not exist: {out_dir}")
    blob = canonical_blob(payload)
    digest = hashlib.sha256(blob).hexdigest()
    name = capture_file_name(
        kind=str(payload.get("kind") or ""),
        mode=str(payload.get("mode") or ""),
        page_uuid=str(payload.get("pageUuid") or ""),
        sha256=digest,
    )
    target = out_dir / name
    capture_file = {"file": name, "bytes": len(blob), "sha256": digest}
    if target.is_file():
        existing = target.read_bytes()
        if existing == blob:
            return capture_file, True
        raise ValueError(
            f"capture file {name} exists with different bytes; refusing to overwrite"
        )
    with open(target, "xb") as handle:
        handle.write(blob)
    written = target.read_bytes()
    if written != blob:
        raise ValueError(f"written capture file does not match its payload: {name}")
    return capture_file, False


def build_payload(
    *,
    kind: str,
    mode: str,
    page_uuid: str,
    include_groups: bool,
    checked_at: str,
    report_uuid: str,
    preflight: Mapping[str, Any] | None,
    evidence: Mapping[str, Any],
) -> dict[str, Any]:
    """The capture payload: the two adapter envelopes plus the identity verdict.

    The evidence envelope is stored **whole** (its ``invocation``/``transport``
    receipts are what make a refusal auditable), and the identity block is the
    one place this command says whether the native read was provably the report's
    own design. ``verifiedAgainstReport`` needs a non-empty report project uuid
    *and* an official project uuid equal to it; there is no third route to true.
    """
    official_project = evidence.get("projectUuid")
    official_page = evidence.get("pageUuid")
    verified = bool(
        report_uuid
        and isinstance(official_project, str)
        and official_project == report_uuid
    )
    identity = {
        "officialProjectUuid": official_project if isinstance(official_project, str) else None,
        "officialPageUuid": official_page if isinstance(official_page, str) else None,
        "reportProjectUuid": report_uuid or None,
        "verifiedAgainstReport": verified,
    }
    return {
        "schema": OFFICIAL_CLI_SCHEMA,
        "source": OFFICIAL_CLI_SOURCE,
        "checkedAt": checked_at,
        "kind": kind,
        "mode": mode,
        "includeGroups": bool(include_groups),
        "pageUuid": page_uuid,
        "identity": identity,
        "preflight": dict(preflight) if isinstance(preflight, Mapping) else None,
        "evidence": dict(evidence),
    }


def capture_complete(payload: Mapping[str, Any]) -> bool:
    """Whether the capture states a complete native reading (not a board pass)."""
    evidence = payload.get("evidence")
    coverage = evidence.get("coverage") if isinstance(evidence, Mapping) else None
    return bool(isinstance(coverage, Mapping) and coverage.get("complete") is True)


def netlist_summary(evidence: Mapping[str, Any]) -> dict[str, Any]:
    """Expose only the shape of a netlist reading, never host output or messages.

    ``transport`` can hold the entire export even after ``payload.text`` is
    removed. Error text/details are host-controlled too. The capture can carry
    the normalized Protel2 text, but the report and answer get this allowlist.
    """
    coverage = evidence.get("coverage")
    complete = isinstance(coverage, Mapping) and coverage.get("complete") is True
    size = coverage.get("textBytes") if isinstance(coverage, Mapping) else None
    digest = evidence.get("payloadSha256")
    raw_error = evidence.get("error")
    code = raw_error.get("code") if isinstance(raw_error, Mapping) else None
    if code not in ("NETLIST_EMPTY", "NETLIST_UNREADABLE"):
        code = "NETLIST_INCOMPLETE"
    return {
        "source": OFFICIAL_CLI_SOURCE,
        "operation": "schematic-netlist",
        "coverage": {
            "complete": complete,
            "textBytes": size if complete and type(size) is int and size > 0 else None,
        },
        "payload": {
            "format": "Protel2",
            "textBytes": size if complete and type(size) is int and size > 0 else None,
        },
        "payloadSha256": (
            digest if complete and isinstance(digest, str) and re.fullmatch("[0-9a-f]{64}", digest)
            else None
        ),
        "error": None if complete else {"code": code, "message": "native netlist reading is incomplete"},
    }


_SHA256_HEX = re.compile(r"[0-9a-f]{64}")


def render_summary(evidence: Mapping[str, Any]) -> dict[str, Any]:
    """Expose only the shape of a native PNG reading, never its bytes.

    The adapter's validated PNG travels as ``artifactBase64`` and is written to
    its own file before this summary is ever built; the report, Markdown and
    receipts get this allowlist — media type, size, digest, coverage, the
    redacted archive binding and an error **code** — so no image body, base64,
    original ZIP, page table or host/transport text can reach a published field.

    ``complete`` needs a whole PNG summary (``image/png``, positive byte count,
    a lowercase 64-hex digest) *and* the adapter's own ``coverage.complete``:
    a half-verified image never becomes a complete reading.
    """
    coverage = evidence.get("coverage")
    coverage = coverage if isinstance(coverage, Mapping) else {}
    payload = evidence.get("payload")
    payload = payload if isinstance(payload, Mapping) else {}
    digest = payload.get("sha256")
    size = payload.get("bytes")
    media = payload.get("mediaType")
    whole = bool(
        coverage.get("complete") is True
        and media == "image/png"
        and type(size) is int
        and size > 0
        and isinstance(digest, str)
        and _SHA256_HEX.fullmatch(digest)
    )
    archive_summary = None
    if whole and isinstance(evidence.get("archive"), Mapping):
        archive = evidence["archive"]
        archive_summary = {
            key: archive.get(key)
            for key in ("method", "pageCount", "focusIndex")
            if archive.get(key) is not None
        }
        archive_summary["bytes"] = (
            archive.get("bytes") if type(archive.get("bytes")) is int else None
        )
        archive_summary["sha256"] = (
            archive.get("sha256")
            if isinstance(archive.get("sha256"), str)
            and _SHA256_HEX.fullmatch(archive["sha256"])
            else None
        )
    raw_error = evidence.get("error")
    code = raw_error.get("code") if isinstance(raw_error, Mapping) else None
    if code not in (
        "RENDER_EMPTY", "RENDER_INVALID", "UNSUPPORTED_ARCHIVE", "TARGET_MISMATCH",
        "PAGE_MISMATCH", "IDENTITY_UNREADABLE", "IDENTITY_MISMATCH",
    ):
        code = "RENDER_INCOMPLETE"
    return {
        "source": OFFICIAL_CLI_SOURCE,
        "operation": "schematic-render",
        "payload": {
            "mediaType": "image/png",
            "bytes": size if whole else None,
            "sha256": digest if whole else None,
        },
        "coverage": {
            "complete": whole,
            "available": coverage.get("available") is True,
            "bytes": coverage.get("bytes") if whole and type(coverage.get("bytes")) is int else None,
            "sha256": (
                coverage.get("sha256")
                if whole
                and isinstance(coverage.get("sha256"), str)
                and _SHA256_HEX.fullmatch(coverage["sha256"])
                else None
            ),
        },
        "archive": archive_summary,
        "error": None if whole else {
            "code": code,
            "message": "native schematic render reading is incomplete or unverified",
        },
    }


def source_row(
    payload: Mapping[str, Any],
    capture_file: Mapping[str, Any],
    artifact_file: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """One ``sources[]`` row: what was read, when, and which file holds it."""
    evidence = payload.get("evidence")
    evidence = evidence if isinstance(evidence, Mapping) else {}
    coverage = evidence.get("coverage")
    coverage = coverage if isinstance(coverage, Mapping) else {}
    row: dict[str, Any] = {
        "kind": payload.get("kind"),
        "mode": payload.get("mode"),
        "operation": evidence.get("operation"),
        "pageUuid": payload.get("pageUuid"),
        "includeGroups": bool(payload.get("includeGroups")),
        "checkedAt": payload.get("checkedAt"),
        "complete": coverage.get("complete") is True,
        "coverage": {
            key: coverage.get(key)
            for key in ("state", "totalCount", "failedItems", "violationsReturned")
        },
        "projectUuid": (payload.get("identity") or {}).get("officialProjectUuid")
        if isinstance(payload.get("identity"), Mapping)
        else None,
        "error": evidence.get("error"),
        "captureFile": dict(capture_file),
    }
    if isinstance(coverage.get("reason"), str) and coverage["reason"]:
        row["coverage"]["reason"] = coverage["reason"]
    if row["mode"] == MODE_NETLIST:
        netlist = netlist_summary(evidence)
        row["coverage"] = {"complete": netlist["coverage"]["complete"]}
        row["netlist"] = {**netlist["payload"], "payloadSha256": netlist["payloadSha256"]}
        row["error"] = netlist["error"]
    elif row["mode"] == MODE_RENDER:
        # A render row is a picture citation, not a DRC row: the state/count
        # keys belong to DRC and are deliberately absent here.
        render = render_summary(evidence)
        row["operation"] = render["operation"]
        row["complete"] = render["coverage"]["complete"]
        row["coverage"] = dict(render["coverage"])
        row["mediaType"] = render["payload"]["mediaType"]
        row["bytes"] = render["payload"]["bytes"]
        row["sha256"] = render["payload"]["sha256"]
        row["archive"] = render["archive"]
        row["error"] = render["error"]
        if artifact_file is not None:
            row["artifactFile"] = dict(artifact_file)
    return row


def _section_skeleton() -> dict[str, Any]:
    return {
        "schema": OFFICIAL_CLI_SCHEMA,
        "source": OFFICIAL_CLI_SOURCE,
        "identity": {
            "officialProjectUuid": None,
            "officialPageUuid": None,
            "reportProjectUuid": None,
            "verifiedAgainstReport": False,
        },
        "sources": [],
        "superseded": [],
        "byMode": {MODE_CACHED: [], MODE_FRESH: []},
        "notAttempted": list(NOT_ATTEMPTED_CHANNELS),
        "updatedAt": None,
    }


def merge_section(
    existing: object,
    payload: Mapping[str, Any],
    capture_file: Mapping[str, Any],
    artifact_file: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The new ``report.officialCli`` section: previous rows kept, one replaced.

    * ``sources[]`` is keyed by ``(kind, mode, pageUuid)``: the new reading
      **replaces** the row for that triple (the newest reading is the answer for
      that target), in the position the older one held;
    * the replaced row is not lost — it moves to ``superseded[]``, because a
      different ``checkedAt`` is a different reading and "dedupe" must not mean
      "delete the earlier evidence";
    * ``byMode`` partitions the **DRC** rows into cached/fresh, and nothing else:
      a netlist or render row is a different channel and must never be counted
      as a DRC result;
    * ``notAttempted`` keeps a channel name only while the section holds no row
      for it — an attempted render is not "not attempted" any more;
    * every other key of the report is untouched, and a section of another
      schema is refused rather than silently rebuilt.

    Raises ``ValueError`` when the existing value is not a section this module
    can extend (the caller's exit 2).
    """
    if existing is None:
        section = _section_skeleton()
    elif isinstance(existing, Mapping):
        schema = existing.get("schema")
        if schema not in (None, "", OFFICIAL_CLI_SCHEMA):
            raise ValueError(
                f"report.{OFFICIAL_CLI_KEY}.schema is {schema!r}, not {OFFICIAL_CLI_SCHEMA!r}"
            )
        section = {
            key: existing.get(key) for key in existing
        }  # shallow copy: the report dict is never mutated in place
        for key, default in _section_skeleton().items():
            if key not in section:
                section[key] = default
    else:
        raise ValueError(f"report.{OFFICIAL_CLI_KEY} is not an object")

    row = source_row(payload, capture_file, artifact_file)
    key = (row.get("kind"), row.get("mode"), row.get("pageUuid"))
    sources = [item for item in section.get("sources") or [] if isinstance(item, Mapping)]
    superseded = [dict(item) for item in section.get("superseded") or [] if isinstance(item, Mapping)]
    merged: list[Any] = []
    replaced: Mapping[str, Any] | None = None
    for item in sources:
        if (item.get("kind"), item.get("mode"), item.get("pageUuid")) == key:
            replaced = item
            merged.append(row)
        else:
            merged.append(item)
    if replaced is None:
        merged.append(row)
    else:
        superseded.insert(0, dict(replaced))

    section["schema"] = OFFICIAL_CLI_SCHEMA
    section["source"] = OFFICIAL_CLI_SOURCE
    section["identity"] = dict(payload.get("identity") or _section_skeleton()["identity"])
    section["sources"] = merged
    section["superseded"] = superseded
    section["byMode"] = {
        MODE_CACHED: [item for item in merged if item.get("mode") == MODE_CACHED],
        MODE_FRESH: [item for item in merged if item.get("mode") == MODE_FRESH],
    }
    section["notAttempted"] = [
        name for name in NOT_ATTEMPTED_CHANNELS
        if not any(
            item.get("mode") == (
                MODE_NETLIST if name == "netlist" else MODE_RENDER
            )
            for item in merged
        )
    ]
    section["updatedAt"] = payload.get("checkedAt")
    return section


def exit_code(*, complete: bool, verified: bool) -> int:
    """0 only for a complete reading of the report's own design; else 1.

    ``verified=False`` covers both "the report has no project uuid" and "the
    official project uuid is not the report's": the reading landed (exit 1 says
    so) but nothing here claims it was this design.
    """
    return EXIT_OK if (complete and verified) else EXIT_PARTIAL


def attempted_channels(section: object) -> tuple[list[str], list[str]]:
    """``(collected, notAttempted)`` channel names for a section, for readers.

    A missing section is **nothing collected**, never "all clean".
    """
    if not isinstance(section, Mapping):
        return [], list(NOT_ATTEMPTED_CHANNELS)
    modes = [row.get("mode") for row in section.get("sources") or [] if isinstance(row, Mapping)]
    collected = ["drc"] if any(mode in (MODE_CACHED, MODE_FRESH) for mode in modes) else []
    if MODE_NETLIST in modes:
        collected.append("netlist")
    if MODE_RENDER in modes:
        collected.append("render")
    not_attempted = [
        str(name) for name in (section.get("notAttempted") or []) if isinstance(name, str)
    ]
    return collected, not_attempted
