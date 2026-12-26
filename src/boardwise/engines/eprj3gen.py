"""Offline post-processing and Gate-1 self-audit for the .eprj3 generation route.

This module is the controlled, pure-function home of the page-level rules that
docs/draw.md (Project-file generation route) states for hand-generated
'.esch2' pages.  It deliberately does not replace 'draw compile' (layout),
the host readback / Protel2 Gate 2, the official 'format validate' command or
the native PNG visual Gate 3.

Coordinate convention
---------------------
Every coordinate in this module's public API is the **record coordinate**:
the number written in the '.esch2' record fields (COMPONENT.x/y, ATTR.x/y,
LINE.startX/startY/endX/endY).  The existing parser's canvas view negates the
stored y once; this module converts parser results back to the record frame at
the boundary, so callers edit the same numbers they read in the file.  The
routed '.eprj3' pages draw y upward in this frame: a GND flag's bars lie at
'fy-10 .. fy-19' and its name at 'fy-25'; a Power flag's bar lies at
'fy+10' and its name at 'fy+15'.

Import direction: owner 'draw'; imports only stdlib plus shared/draw
modules (parsers.epru_stream, parsers.schematic, core.geometry,
core.pageframe, core.textmetrics).
"""

from __future__ import annotations

import copy
import json
import math
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

from boardwise.core.geometry import COORD_PRECISION, transform_point
from boardwise.core.pageframe import (
    DEFAULT_TITLE_BLOCK_POSITION,
    NO_TITLE_BLOCK,
    TITLE_BLOCK_POSITIONS,
    page_box_from_sheet_attrs,
    title_block_from_sheet_attrs,
)
from boardwise.core.textmetrics import (
    FLAG_NAME_ROW,
    RENDER_TEXT_PX,
    TEXT_ROW_HEIGHT,
    advance,
    render_width,
)
from boardwise.parsers import schematic as _schematic
from boardwise.parsers.epru_stream import (
    EpruRecord,
    ParseStats,
    iter_epru_records,
    resolve_records,
)

__all__ = [
    "GATE1_SCHEMA",
    "GRID_SCHEMA",
    "LABEL_PLAN_SCHEMA",
    "FLAG_SYNC_SCHEMA",
    "FLAG_LIBRARY_SCHEMA",
    "GRID_STEP",
    "audit_esch2_page",
    "audit_grid5",
    "conservative_text_box",
    "ensure_flag_library_blocks",
    "plan_label_placement",
    "render_esch2_text",
    "snap_to_grid5",
    "sync_flag_name_attr",
]

GATE1_SCHEMA = "boardwise.eprj3Gate1Audit/1"
GRID_SCHEMA = "boardwise.eprj3Grid5Audit/1"
LABEL_PLAN_SCHEMA = "boardwise.eprj3LabelPlan/1"
FLAG_SYNC_SCHEMA = "boardwise.eprj3FlagSync/1"
FLAG_LIBRARY_SCHEMA = "boardwise.eprj3FlagLibrary/1"

GRID_STEP = 5.0
_EPS = 1e-6

#: Built-in flag Name ATTR table (record coordinate offsets from the flag
#: anchor).  Only rotation=0, unmirrored Ground-GND / Power-* flags use it.
FLAG_NAME_TABLE: dict[str, dict[str, Any]] = {
    "gnd": {"dx": 0.0, "dy": -25.0, "align": "CENTER_MIDDLE"},
    "power": {"dx": 0.0, "dy": 15.0, "align": "CENTER_BOTTOM"},
}

_BOX = tuple[float, float, float, float]


# ---------------------------------------------------------------------------
# small deterministic helpers
# ---------------------------------------------------------------------------


def _num(value: Any) -> float | None:
    """Finite float or None (bools and non-numeric scalars are not numbers)."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _snap5(value: float, step: float = GRID_STEP) -> float:
    """Nearest multiple of step; exact halves round toward +infinity."""
    result = math.floor(value / step + 0.5) * step
    return 0.0 if result == 0 else result


def _on_grid(value: float, step: float = GRID_STEP, eps: float = _EPS) -> bool:
    nearest = round(value / step) * step
    return abs(value - nearest) <= eps


def _issue(code: str, message: str, *, severity: str = "error",
           objectId: str | None = None, where: str | None = None,
           **extra: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "code": code,
        "severity": severity,
        "message": message,
        "objectId": objectId,
        "where": where,
    }
    out.update(extra)
    return out


def _round(value: float) -> float:
    result = round(float(value), COORD_PRECISION)
    return 0.0 if result == 0 else result


def _raw_point(canvas_x: Any, canvas_y: Any) -> tuple[float, float]:
    """Parser canvas coordinates -> record coordinates (negate y once)."""
    return (_round(float(canvas_x)), _round(-float(canvas_y)))


def _parse_error(message: str) -> dict[str, Any]:
    return {"ok": False, "issues": [_issue("page-unreadable", message, severity="error")]}


# ---------------------------------------------------------------------------
# page loading and parser reuse
# ---------------------------------------------------------------------------


@dataclass
class _PageDoc:
    kind: str                       # "text" | "records"
    raw: Any
    records: list[EpruRecord]
    raw_items: list[Any] | None = None
    touched: set[int] = field(default_factory=set)


def _record_from_mapping(item: Mapping[str, Any], index: int) -> EpruRecord:
    env = item.get("envelope") if isinstance(item.get("envelope"), Mapping) else item
    rtype = str(env.get("type") or item.get("type") or "")
    raw_id = env.get("id") if env.get("id") is not None else item.get("id")
    raw_body = item.get("body")
    body = copy.deepcopy(dict(raw_body)) if isinstance(raw_body, Mapping) else None
    return EpruRecord(
        line_no=index,
        type=rtype,
        ticket=env.get("ticket") if env.get("ticket") is not None else item.get("ticket"),
        id=None if raw_id is None else str(raw_id),
        first_ticket=env.get("firstTicket") if isinstance(env.get("firstTicket"), int) else item.get("firstTicket"),
        body=body,
        client=env.get("client"),
    )


def _read_page(page: Any) -> _PageDoc:
    """Load page text or a record list without mutating the caller's objects."""
    if isinstance(page, str):
        records = _schematic._iter_schematic_records(page, ParseStats())
        return _PageDoc(kind="text", raw=page, records=records)
    if isinstance(page, (bytes, bytearray)):
        raise TypeError("page must be .esch2 record-stream text or a record sequence, not bytes")
    raw_items = copy.deepcopy(list(page))
    records: list[EpruRecord] = []
    for index, item in enumerate(raw_items):
        if isinstance(item, EpruRecord):
            records.append(item)
        elif isinstance(item, Mapping):
            records.append(_record_from_mapping(item, index))
        else:
            raise TypeError(f"record {index} is neither EpruRecord nor mapping: {type(item).__name__}")
    return _PageDoc(kind="records", raw=raw_items, records=records, raw_items=raw_items)


def _mark_touched(doc: _PageDoc, rec: EpruRecord) -> None:
    doc.touched.add(rec.line_no)


def _emit(doc: _PageDoc, payload: dict[str, Any]) -> dict[str, Any]:
    """Return the mutated page in the same shape the caller supplied."""
    if doc.kind == "text":
        if doc.touched:
            lines = doc.raw.split("\n")
            by_line = {rec.line_no: rec for rec in doc.records}
            for line_no in sorted(doc.touched):
                rec = by_line.get(line_no)
                if rec is None or rec.body is None:
                    continue
                original = lines[line_no]
                sep = original.find("||")
                if sep < 0:
                    continue
                envelope = original[:sep]
                had_pipe = original.endswith("|")
                body_text = json.dumps(rec.body, ensure_ascii=False, separators=(",", ":"))
                lines[line_no] = envelope + "||" + body_text + ("|" if had_pipe else "")
            payload["text"] = "\n".join(lines)
        else:
            payload["text"] = doc.raw
    else:
        raw_items = doc.raw_items or []
        for rec in doc.records:
            if rec.line_no not in doc.touched:
                continue
            item = raw_items[rec.line_no]
            if isinstance(item, Mapping):
                item["body"] = copy.deepcopy(rec.body)
            # EpruRecord items are the same objects as rec: already mutated.
        payload["records"] = raw_items
    return payload


@dataclass
class _View:
    doc: _PageDoc
    records: list[EpruRecord]
    split: Any
    pages: list[str]
    device_meta: dict[str, Any]
    documents: dict[str, Any]
    symbols: dict[str, Any]
    details: dict[str, Any]
    markers: list[tuple[Any, dict[str, Any]]]

    @property
    def page(self) -> str:
        return self.pages[0] if len(self.pages) == 1 else ""


def _view(doc: _PageDoc) -> _View:
    records = doc.records
    split = _schematic._split_page(records)
    pages = _schematic._sheet_pages(records)
    device_meta = _schematic._collect_device_meta(records)
    documents = _schematic._collect_symbol_documents(records)
    symbols = _schematic._collect_symbols(records, pin_key="pin_id")
    details = _schematic._symbol_details_from_records(records, pin_key="pin_id")
    markers = list(_schematic._net_markers(split, device_meta, documents))
    return _View(doc, records, split, pages, device_meta, documents, symbols, details, markers)


def render_esch2_text(payload: Mapping[str, Any]) -> str:
    """Return the serialized ``.esch2`` text produced by ``_emit`` in ``payload``.

    Text-input operations (``sync_flag_name_attr`` / ``snap_to_grid5``) serialize
    through ``_emit`` into ``payload["text"]`` with untouched lines preserved.
    This accessor returns that text verbatim and raises ``TypeError`` when the
    caller supplied records instead of text (``payload`` carries ``records``).
    """
    text = payload.get("text") if isinstance(payload, Mapping) else None
    if not isinstance(text, str):
        raise TypeError(
            "payload does not carry serialized .esch2 text "
            "(pass the page as record-stream text, not a record sequence)"
        )
    return text


def _page_of_records(view: _View) -> list[tuple[str, EpruRecord]]:
    return list(_schematic._records_with_page(view.records))


def _doc_type_ok(view: _View) -> dict[str, Any] | None:
    if not view.pages:
        return _issue("page-missing", "no SCH_PAGE document found in the stream", where="DOCHEAD")
    if len(view.pages) > 1:
        return _issue(
            "multiple-pages",
            f"expected exactly one SCH_PAGE document, found {len(view.pages)}: {sorted(set(view.pages))}",
            where="DOCHEAD",
        )
    return None


def _flag_rows_of(view: _View, inst: Any, key: str) -> list[EpruRecord]:
    """ATTR rows of one flag instance on its own page (record-id first)."""
    by_record: list[EpruRecord] = []
    by_container: list[EpruRecord] = []
    for page, rec in _page_of_records(view):
        if rec.type != "ATTR" or not isinstance(rec.body, dict) or page != inst.page:
            continue
        if rec.body.get("key") != key:
            continue
        parent = str(rec.body.get("parentId") or "")
        if inst.record_id and parent == inst.record_id:
            by_record.append(rec)
        elif inst.container_id and parent == inst.container_id:
            by_container.append(rec)
    return by_record or by_container


def _flag_state(view: _View) -> list[dict[str, Any]]:
    """One row per placed flag marker, with its raw anchor and ATTR rows."""
    rows: list[dict[str, Any]] = []
    for inst, evidence in view.markers:
        if evidence.get("kind") != "flag":
            continue
        rows.append({
            "instance": inst,
            "evidence": evidence,
            "class": str(evidence.get("class") or ""),
            "net": str(evidence.get("value") or ""),
            "recordId": inst.record_id,
            "page": inst.page,
            "fx": float(inst.x),
            # parser canvas y = -stored; record y is -canvas y
            "fy": -float(inst.y),
            "rotation": float(inst.rotation or 0.0),
            "mirror": bool(inst.is_mirror),
            "nameRows": _flag_rows_of(view, inst, "Name"),
        })
    return rows


# ---------------------------------------------------------------------------
# 1. flag Name ATTR synchronization
# ---------------------------------------------------------------------------


def _flag_table(overrides: Mapping[str, Any] | None) -> dict[str, dict[str, Any]]:
    table = {key: dict(value) for key, value in FLAG_NAME_TABLE.items()}
    if overrides:
        for klass, entry in overrides.items():
            if klass not in table or not isinstance(entry, Mapping):
                continue
            for name in ("dx", "dy", "align"):
                if name in entry:
                    table[klass][name] = entry[name]
    return table


def sync_flag_name_attr(
    page: Any,
    *,
    flag_table: Mapping[str, Any] | None = None,
    overrides: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Write explicit absolute grid-aligned Name ATTR coordinates for flags.

    'flag_table' overrides the built-in per-class table in record
    coordinates; 'overrides' maps an instance record id or net name to
    {"dx", "dy", "align"} (instance override wins over class table).  The
    input page is never mutated.  Flags with a non-zero rotation, mirror, an
    unknown class or no Name ATTR row are kept verbatim and listed in
    'skipped' with a named reason.
    """
    doc = _read_page(page)
    view = _view(doc)
    table = _flag_table(flag_table)
    payload: dict[str, Any] = {
        "schema": FLAG_SYNC_SCHEMA,
        "ok": True,
        "changes": [],
        "notes": [],
        "skipped": [],
        "issues": [],
        "summary": {"checked": 0, "updated": 0, "unchanged": 0, "skipped": 0},
    }
    bad = _doc_type_ok(view)
    if bad is not None:
        payload["ok"] = False
        payload["issues"].append(bad)
        return _emit(doc, payload)

    for state in _flag_state(view):
        inst = state["instance"]
        klass = state["class"]
        net = state["net"]
        record_id = state["recordId"]
        payload["summary"]["checked"] += 1
        reason = ""
        if float(inst.rotation or 0.0) % 360 != 0:
            reason = "flag-rotation-unsupported"
        elif bool(inst.is_mirror):
            reason = "flag-mirror-unsupported"
        elif klass not in table:
            reason = "unknown-flag-class"
        elif not state["nameRows"]:
            reason = "name-attr-missing"
        if reason:
            payload["skipped"].append({
                "objectId": record_id, "net": net, "class": klass, "reason": reason,
            })
            payload["notes"].append(f"flag {record_id} ({net or '?'}): skipped — {reason}")
            payload["summary"]["skipped"] += 1
            continue

        entry = table[klass]
        if overrides:
            chosen = None
            for key in (record_id, net):
                if key and key in overrides and isinstance(overrides[key], Mapping):
                    chosen = overrides[key]
                    break
            if chosen is not None:
                entry = dict(entry)
                for name in ("dx", "dy", "align"):
                    if name in chosen:
                        entry[name] = chosen[name]
        dx = _num(entry.get("dx"))
        dy = _num(entry.get("dy"))
        align = entry.get("align")
        if dx is None or dy is None or not isinstance(align, str) or not align:
            payload["issues"].append(_issue(
                "flag-table-invalid", f"flag {record_id}: table entry {entry!r} is not usable",
                objectId=record_id, where="flag_table",
            ))
            payload["ok"] = False
            payload["summary"]["skipped"] += 1
            continue
        target_x = _snap5(state["fx"] + dx)
        target_y = _snap5(state["fy"] + dy)
        target_align = str(align)
        updated_here = False
        unchanged_here = False
        for rec in state["nameRows"]:
            body = rec.body or {}
            before = {"x": body.get("x"), "y": body.get("y"), "align": body.get("align")}
            old_x, old_y = _num(body.get("x")), _num(body.get("y"))
            if (old_x is not None and old_y is not None
                    and abs(old_x - target_x) <= _EPS and abs(old_y - target_y) <= _EPS
                    and body.get("align") == target_align):
                unchanged_here = True
                continue
            body["x"] = target_x
            body["y"] = target_y
            body["align"] = target_align
            if rec.body is not body:
                rec.body = body
            _mark_touched(doc, rec)
            updated_here = True
            payload["changes"].append({
                "objectId": record_id,
                "attrId": rec.id,
                "attrLine": rec.line_no,
                "net": net,
                "class": klass,
                "key": "Name",
                "before": before,
                "after": {"x": target_x, "y": target_y, "align": target_align},
            })
        if updated_here:
            payload["summary"]["updated"] += 1
        if unchanged_here:
            payload["summary"]["unchanged"] += 1
    return _emit(doc, payload)


# ---------------------------------------------------------------------------
# 2. 5-grid audit and explicit snap
# ---------------------------------------------------------------------------


def _grid_records(view: _View) -> list[dict[str, Any]]:
    """Raw-coordinate items the 5-grid rule covers, in deterministic order."""
    items: list[dict[str, Any]] = []

    def add(role: str, rec: EpruRecord, field: str, value: Any, object_id: str) -> None:
        items.append({
            "role": role, "record": rec, "field": field, "value": value,
            "objectId": object_id, "line": rec.line_no,
        })

    wire_group_ids = {str(group) for _page, group in view.split.wire_groups}
    for rec in view.records:
        if rec.type != "LINE" or not isinstance(rec.body, dict):
            continue
        if str(rec.body.get("lineGroup") or "") not in wire_group_ids:
            continue
        object_id = str(rec.id) if rec.id else f"LINE:{rec.line_no}"
        for field in ("startX", "startY", "endX", "endY"):
            if rec.body.get(field) is not None:
                add("line-endpoint", rec, field, rec.body.get(field), object_id)

    for state in _flag_state(view):
        inst = state["instance"]
        object_id = state["recordId"] or f"flag:{state['net']}"
        fx_record = None
        for page, rec in _page_of_records(view):
            if rec.type == "COMPONENT" and page == inst.page and str(rec.id or "") == str(inst.record_id):
                fx_record = rec
                break
        if fx_record is not None and isinstance(fx_record.body, dict):
            for field, value in (("x", state["fx"]), ("y", state["fy"])):
                items.append({
                    "role": "flag-anchor", "record": fx_record, "field": field,
                    "value": value, "objectId": object_id, "line": fx_record.line_no,
                })
        for rec in state["nameRows"]:
            body = rec.body or {}
            for field in ("x", "y"):
                if body.get(field) is not None:
                    add("flag-name", rec, field, body.get(field), str(rec.id) if rec.id else f"ATTR:{rec.line_no}")

    placement_ids = {(inst.page, inst.record_id) for inst in view.split.instances if inst.record_id}
    body_to_record = {
        id(rec.body): rec for rec in view.records if rec.type == "ATTR" and isinstance(rec.body, dict)
    }
    for item in view.split.loose:
        body = item.body
        if not isinstance(body, dict):
            continue
        key = body.get("key")
        if key not in ("NET", "Global Net Name"):
            continue
        if key == "NET" and not body.get("parentId"):
            continue
        if key == "Global Net Name":
            if not body.get("value"):
                continue
            parent = str(body.get("parentId") or "")
            if (item.page, parent) in placement_ids:
                continue
        rec = body_to_record.get(id(body))
        if rec is None:
            continue
        oid = str(rec.id) if rec.id else f"ATTR:{rec.line_no}"
        role = "net-label" if key == "NET" else "flag-anchor"
        for field in ("x", "y"):
            if body.get(field) is not None:
                add(role, rec, field, body.get(field), oid)
    order = {"line-endpoint": 0, "flag-anchor": 1, "flag-name": 2, "net-label": 3}
    items.sort(key=lambda row: (row["line"], order[row["role"]]))
    return items


def _grid_issues(view: _View) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    for item in _grid_records(view):
        value = _num(item["value"])
        if value is None:
            continue
        if _on_grid(value):
            continue
        issues.append(_issue(
            "off-grid-5",
            f"{item['role']} {item['field']}={value:g} is not a multiple of 5 (nearest {_snap5(value):g})",
            objectId=item["objectId"],
            where=f"{item['record'].type}[{item['line']}].{item['field']}",
            role=item["role"],
            field=item["field"],
            value=value,
            nearest=_snap5(value),
            recordLine=item["line"],
        ))
    return issues


def audit_grid5(page: Any) -> dict[str, Any]:
    """Report 5-grid issues on LINE ends, flag anchors and label coordinates.

    Read-only: never changes geometry.  Each issue carries role, field, value
    and nearest grid point; values are raw record fields.
    """
    doc = _read_page(page)
    view = _view(doc)
    issues: list[dict[str, Any]] = []
    bad = _doc_type_ok(view)
    payload: dict[str, Any] = {
        "schema": GRID_SCHEMA,
        "ok": True,
        "issues": issues,
        "summary": {"step": GRID_STEP, "checked": 0, "offGrid": 0},
    }
    if bad is not None:
        issues.append(bad)
        payload["ok"] = False
        return payload
    issues.extend(_grid_issues(view))
    checked = sum(1 for i in _grid_records(view) if _num(i["value"]) is not None)
    payload["summary"]["checked"] = checked
    payload["summary"]["offGrid"] = len(issues)
    payload["ok"] = not any(i["severity"] == "error" for i in issues)
    return payload


def snap_to_grid5(page: Any) -> dict[str, Any]:
    """Snap LINE endpoints, flag anchors and label x/y to the nearest 5.

    Only numeric coordinate fields covered by audit_grid5 change;
    ATTR.parentId, net membership and every other field stay verbatim.
    The returned changes list names raw record fields with before/after.
    """
    doc = _read_page(page)
    view = _view(doc)
    payload: dict[str, Any] = {
        "schema": GRID_SCHEMA,
        "ok": True,
        "changes": [],
        "issues": [],
        "summary": {"step": GRID_STEP, "checked": 0, "changedFields": 0, "changedRecords": 0},
    }
    bad = _doc_type_ok(view)
    if bad is not None:
        payload["ok"] = False
        payload["issues"].append(bad)
        return _emit(doc, payload)
    touched_records: set[int] = set()
    for item in _grid_records(view):
        value = _num(item["value"])
        if value is None:
            continue
        payload["summary"]["checked"] += 1
        if _on_grid(value):
            continue
        updated = _snap5(value)
        rec = item["record"]
        before = rec.body.get(item["field"])
        rec.body[item["field"]] = int(updated) if updated.is_integer() else updated
        _mark_touched(doc, rec)
        touched_records.add(rec.line_no)
        payload["changes"].append({
            "objectId": item["objectId"],
            "recordType": rec.type,
            "recordLine": rec.line_no,
            "role": item["role"],
            "field": item["field"],
            "before": before,
            "after": rec.body[item["field"]],
        })
    payload["summary"]["changedFields"] = len(payload["changes"])
    payload["summary"]["changedRecords"] = len(touched_records)
    return _emit(doc, payload)


# ---------------------------------------------------------------------------
# 3. flag library block completion
# ---------------------------------------------------------------------------


@dataclass
class _LibraryDoc:
    kind: str                  # "text" | "raw"
    raw: Any
    doc_type: str
    uuid: str
    signature: tuple[Any, ...]


def _doc_signature(records: list[EpruRecord]) -> tuple[Any, ...]:
    out: list[Any] = []
    for rec in records:
        body = rec.body
        if rec.type == "DOCHEAD":
            head = body or {}
            out.append(("DOCHEAD", str(head.get("docType") or ""), str(head.get("uuid") or "")))
            continue
        if body is None:
            continue
        out.append((rec.type, rec.id, json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))))
    return tuple(out)


def _normalize_library_doc(value: Any) -> _LibraryDoc | None:
    if isinstance(value, str):
        records = list(resolve_records(iter_epru_records(value, ParseStats())))
        heads = [r for r in records if r.type == "DOCHEAD"]
        if len(heads) != 1 or not isinstance(heads[0].body, dict):
            return None
        doc_type = str(heads[0].body.get("docType") or "")
        uuid = str(heads[0].body.get("uuid") or "")
        if not doc_type or not uuid:
            return None
        return _LibraryDoc("text", value, doc_type, uuid, _doc_signature(records))
    if isinstance(value, Mapping):
        if isinstance(value.get("text"), str):
            inner = _normalize_library_doc(value["text"])
            if inner is None:
                return None
            return _LibraryDoc("raw", copy.deepcopy(dict(value)), inner.doc_type, inner.uuid, inner.signature)
        if isinstance(value.get("records"), (list, tuple)):
            recs = []
            for index, item in enumerate(value["records"]):
                if isinstance(item, EpruRecord):
                    recs.append(item)
                elif isinstance(item, Mapping):
                    recs.append(_record_from_mapping(item, index))
                else:
                    return None
            recs = list(resolve_records(recs))
            heads = [r for r in recs if r.type == "DOCHEAD"]
            if len(heads) != 1:
                return None
            doc_type = str((heads[0].body or {}).get("docType") or "")
            uuid = str((heads[0].body or {}).get("uuid") or "")
            if not doc_type or not uuid:
                return None
            return _LibraryDoc("raw", copy.deepcopy(dict(value)), doc_type, uuid, _doc_signature(recs))
    return None


def ensure_flag_library_blocks(
    prefix_docs: Sequence[Any],
    page: Any,
    flag_blocks: Mapping[Any, Any],
) -> dict[str, Any]:
    """Complete the flag SYMBOL/DEVICE documents a page references.

    'prefix_docs' are the existing prefix documents (record-stream strings
    or mappings carrying "text"/"records"); 'flag_blocks' maps a library
    uuid (or (docType, uuid)) to a caller-supplied real library document.
    No uuid or document is ever invented.  Inputs are not mutated; the new
    list is returned in "documents".  This function does not run the
    official "format validate"; a cross-project META reference may still
    yield its informational REF_UNVERIFIABLE there.
    """
    payload: dict[str, Any] = {
        "schema": FLAG_LIBRARY_SCHEMA,
        "ok": True,
        "documents": [],
        "added": [],
        "conflicts": [],
        "missing": [],
        "issues": [],
        "notes": [],
        "summary": {"flags": 0, "requestedBlocks": 0, "added": 0,
                    "alreadyPresent": 0, "conflicts": 0, "missing": 0},
    }

    existing: list[_LibraryDoc] = []
    for index, raw in enumerate(prefix_docs):
        doc = _normalize_library_doc(raw)
        if doc is None:
            payload["issues"].append(_issue(
                "library-prefix-unreadable",
                f"prefix document #{index} is not a single readable DOCHEAD document",
                objectId=f"prefix:{index}", where="prefix_docs",
            ))
            continue
        existing.append(doc)
    by_uuid: dict[str, tuple[int, _LibraryDoc]] = {}
    for index, doc in enumerate(existing):
        first = by_uuid.get(doc.uuid)
        if first is None:
            by_uuid[doc.uuid] = (index, doc)
        elif first[1].signature != doc.signature or first[1].doc_type != doc.doc_type:
            issue = _issue(
                "library-block-conflict",
                f"prefix documents #{first[0]} and #{index} share uuid {doc.uuid} but differ in content",
                objectId=doc.uuid, where="prefix_docs", docType=doc.doc_type,
                uuid=doc.uuid, existingIndex=first[0], conflictingIndex=index,
            )
            payload["conflicts"].append(issue)
            payload["issues"].append(issue)

    provided: dict[Any, _LibraryDoc] = {}
    for key, value in (flag_blocks or {}).items():
        doc = _normalize_library_doc(value)
        if doc is None:
            continue
        provided[key] = doc
        provided.setdefault(doc.uuid, doc)
        provided.setdefault(f"{doc.doc_type}:{doc.uuid}", doc)

    page_doc = _read_page(page)
    view = _view(page_doc)
    requested: dict[tuple[str, str], dict[str, Any]] = {}

    def want(doc_type: str, uuid: str, net: str, record_id: str) -> None:
        entry = requested.setdefault((doc_type, uuid), {
            "docType": doc_type, "uuid": uuid, "nets": set(), "references": [],
        })
        if net:
            entry["nets"].add(net)
        if record_id and record_id not in entry["references"]:
            entry["references"].append(record_id)

    for state in _flag_state(view):
        ev = state["evidence"]
        payload["summary"]["flags"] += 1
        want("SYMBOL", str(ev.get("symbolUuid") or ""), state["net"], state["recordId"])
        device_uuid = str(ev.get("deviceUuid") or "")
        if device_uuid:
            want("DEVICE", device_uuid, state["net"], state["recordId"])

    payload["summary"]["requestedBlocks"] = len(requested)
    output: list[Any] = []
    for raw in prefix_docs:
        output.append(raw if isinstance(raw, str) else copy.deepcopy(raw))

    for (doc_type, uuid), info in sorted(requested.items()):
        nets = sorted(info["nets"])
        refs = sorted(info["references"])
        label = f"{doc_type} {uuid or '(unresolved)'} for flag(s) {', '.join(refs) or '?'} (net {', '.join(nets) or '?'})"
        if not uuid:
            issue = _issue(
                "missing-library-block",
                f"flag has no resolvable {doc_type} reference: {label}",
                objectId=refs[0] if refs else None, where=f"flag:{doc_type}", docType=doc_type,
                uuid="", nets=nets, references=refs, reason="unresolved-reference",
            )
            payload["missing"].append(issue)
            payload["issues"].append(issue)
            continue
        supplied = provided.get(uuid)
        if supplied is None:
            supplied = provided.get(f"{doc_type}:{uuid}")
        if supplied is None:
            reason = "provided-block-unreadable" if uuid in (flag_blocks or {}) else "caller-supplied-block-absent"
            issue = _issue(
                "missing-library-block",
                f"no caller-supplied {doc_type} block for uuid {uuid}: {label}",
                objectId=refs[0] if refs else None, where=f"flag:{doc_type}", docType=doc_type,
                uuid=uuid, nets=nets, references=refs, reason=reason,
            )
            payload["missing"].append(issue)
            payload["issues"].append(issue)
            continue
        if supplied.doc_type != doc_type or supplied.uuid != uuid:
            issue = _issue(
                "missing-library-block",
                f"caller-supplied block declares {supplied.doc_type} {supplied.uuid}, not {doc_type} {uuid}: {label}",
                objectId=refs[0] if refs else None, where=f"flag:{doc_type}", docType=doc_type,
                uuid=uuid, nets=nets, references=refs, reason="provided-document-mismatch",
            )
            payload["missing"].append(issue)
            payload["issues"].append(issue)
            continue
        present = by_uuid.get(uuid)
        if present is not None:
            _, old = present
            if old.doc_type == supplied.doc_type and old.signature == supplied.signature:
                payload["summary"]["alreadyPresent"] += 1
                payload["notes"].append(f"already present, identical content: {doc_type} {uuid} ({', '.join(nets) or '?'})")
                continue
            issue = _issue(
                "library-block-conflict",
                f"uuid {uuid} already exists in the prefix with different content ({old.doc_type} vs {supplied.doc_type}): {label}",
                objectId=uuid, where="prefix_docs", docType=doc_type, uuid=uuid,
                nets=nets, references=refs, existingIndex=present[0],
                existingDocType=old.doc_type, requestedDocType=doc_type,
            )
            payload["conflicts"].append(issue)
            payload["issues"].append(issue)
            continue
        output.append(copy.deepcopy(supplied.raw))
        by_uuid[uuid] = (len(output) - 1, supplied)
        payload["summary"]["added"] += 1
        payload["added"].append({
            "docType": doc_type, "uuid": uuid, "nets": nets, "references": refs,
            "index": len(output) - 1,
        })

    payload["documents"] = output
    payload["summary"]["conflicts"] = len(payload["conflicts"])
    payload["summary"]["missing"] = len(payload["missing"])
    payload["ok"] = not any(i["severity"] == "error" for i in payload["issues"])
    return payload


# ---------------------------------------------------------------------------
# 4. conservative text boxes and label placement
# ---------------------------------------------------------------------------

_ALIGN_SIDES = ("LEFT", "CENTER", "RIGHT")
_ALIGN_ROWS = ("TOP", "MIDDLE", "BOTTOM")


def _parse_align(align: Any) -> tuple[str, str]:
    text = str(align or "")
    horizontal, sep, vertical = text.partition("_")
    if not sep or horizontal not in _ALIGN_SIDES or vertical not in _ALIGN_ROWS:
        raise ValueError(f"unknown text alignment {align!r}")
    return horizontal, vertical


def conservative_text_box(
    text: str,
    x: float,
    y: float,
    align: str = "LEFT_BOTTOM",
    *,
    rotation: float = 0.0,
    font_px: float | None = None,
) -> tuple[float, float, float, float]:
    """Conservative axis-aligned text box in record coordinates.

    Zero degrees: RIGHT means the text extends toward -x from the anchor,
    LEFT toward +x; BOTTOM extends toward +y, TOP toward -y; CENTER and MIDDLE
    centre on the anchor.  Width reuses core.textmetrics (render_width, or the
    larger of render_width and advance at a stated font size); height is at
    least TEXT_ROW_HEIGHT / FLAG_NAME_ROW (10 units).  Non-zero rotation
    rotates the box corners counter-clockwise about the anchor and returns
    their bounding box, which can only over-estimate.
    """
    horizontal, vertical = _parse_align(align)
    width = render_width(text) if text else 0.0
    height = max(TEXT_ROW_HEIGHT, FLAG_NAME_ROW)
    size = _num(font_px)
    if size is not None and size > 0:
        width = max(width, advance(text, font_px=size)) if text else 0.0
        height = max(height, size)
    x = float(x)
    y = float(y)
    if horizontal == "LEFT":
        dx0, dx1 = 0.0, width
    elif horizontal == "CENTER":
        dx0, dx1 = -width / 2.0, width / 2.0
    else:
        dx0, dx1 = -width, 0.0
    if vertical == "BOTTOM":
        dy0, dy1 = 0.0, height
    elif vertical == "MIDDLE":
        dy0, dy1 = -height / 2.0, height / 2.0
    else:
        dy0, dy1 = -height, 0.0
    angle = _num(rotation)
    if angle is None:
        angle = 0.0
    if abs(angle % 360.0) < 1e-9:
        return (_round(x + dx0), _round(y + dy0), _round(x + dx1), _round(y + dy1))
    radians = math.radians(angle)
    cos_a, sin_a = math.cos(radians), math.sin(radians)
    xs: list[float] = []
    ys: list[float] = []
    for dx, dy in ((dx0, dy0), (dx0, dy1), (dx1, dy0), (dx1, dy1)):
        xs.append(x + dx * cos_a - dy * sin_a)
        ys.append(y + dx * sin_a + dy * cos_a)
    return (_round(min(xs)), _round(min(ys)), _round(max(xs)), _round(max(ys)))


def _boxes_overlap(a: Sequence[float], b: Sequence[float], *, tol: float = 1e-9) -> bool:
    return (min(a[2], b[2]) - max(a[0], b[0]) > tol
            and min(a[3], b[3]) - max(a[1], b[1]) > tol)


def _point_in_box(x: float, y: float, box: Sequence[float], *, tol: float = _EPS) -> bool:
    return box[0] - tol <= x <= box[2] + tol and box[1] - tol <= y <= box[3] + tol


def _box_within(inner: Sequence[float], outer: Sequence[float], *, tol: float = _EPS) -> bool:
    return (inner[0] >= outer[0] - tol and inner[1] >= outer[1] - tol
            and inner[2] <= outer[2] + tol and inner[3] <= outer[3] + tol)


def _segment_hits_box(a: Sequence[float], b: Sequence[float], box: Sequence[float],
                      *, tol: float = 1e-9) -> bool:
    """Closed segment vs closed axis-aligned box (Liang-Barsky, endpoints count)."""
    x0, y0, x1, y1 = box
    dx = float(b[0]) - float(a[0])
    dy = float(b[1]) - float(a[1])
    ax, ay = float(a[0]), float(a[1])
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, ax - x0 + tol), (dx, x1 + tol - ax),
                 (-dy, ay - y0 + tol), (dy, y1 + tol - ay)):
        if abs(p) < 1e-15:
            if q < 0:
                return False
            continue
        t = q / p
        if p < 0:
            if t > t1:
                return False
            t0 = max(t0, t)
        else:
            if t < t0:
                return False
            t1 = min(t1, t)
    return t0 <= t1


def _place_parser_point(inst: Any, local_canvas: tuple[float, float]) -> tuple[float, float]:
    """Symbol-local parser canvas point -> placed record coordinate."""
    cx, cy = transform_point(
        float(local_canvas[0]), float(local_canvas[1]),
        rotation=float(inst.rotation or 0.0), mirror=bool(inst.is_mirror),
        ox=float(inst.x), oy=float(inst.y),
    )
    return (_round(cx), _round(-cy))


def _place_box_raw(inst: Any, local_canvas_box: Sequence[float]) -> _BOX:
    x0, y0, x1, y1 = local_canvas_box
    corners = [
        _place_parser_point(inst, (x0, y0)),
        _place_parser_point(inst, (x0, y1)),
        _place_parser_point(inst, (x1, y0)),
        _place_parser_point(inst, (x1, y1)),
    ]
    xs = [p[0] for p in corners]
    ys = [p[1] for p in corners]
    return (_round(min(xs)), _round(min(ys)), _round(max(xs)), _round(max(ys)))


def _frame_ids(view: _View) -> set[str]:
    return {
        inst.record_id for inst in view.split.instances
        if inst.record_id and not inst.attrs.get("Designator", "").strip()
        and (inst.z_index is None or inst.attrs.get("Width") or inst.attrs.get("Height"))
    }


def _body_raw_box(view: _View, inst: Any, symbol_uuid: str | None = None) -> _BOX | None:
    uuid = symbol_uuid if symbol_uuid is not None else _schematic._symbol_uuid_of(inst, view.device_meta)
    detail = view.details.get(uuid)
    if detail is None:
        return None
    local = None
    units = getattr(detail, "units", None) or {}
    unit = units.get(inst.part_id) if inst.part_id else None
    if unit is not None and getattr(unit, "body", None) is not None:
        local = unit.body
    elif detail.body is not None:
        local = detail.body
    if local is None:
        return None
    return _place_box_raw(inst, local)


def _placed_bodies(view: _View) -> list[dict[str, Any]]:
    """Drawn body boxes (record coordinates) for all non-frame placements."""
    frames = _frame_ids(view)
    marker_by_inst = {id(inst): ev for inst, ev in view.markers}
    out: list[dict[str, Any]] = []
    for index, inst in enumerate(view.split.instances):
        if inst.record_id in frames:
            continue
        uuid = _schematic._symbol_uuid_of(inst, view.device_meta)
        box = _body_raw_box(view, inst, uuid)
        if box is None:
            continue
        designator = inst.attrs.get("Designator", "").strip()
        ev = marker_by_inst.get(id(inst))
        if designator:
            ident = designator
        elif ev is not None:
            ident = inst.record_id or f"flag:{ev.get('value') or index}"
        else:
            ident = inst.record_id or f"instance:{index}"
        out.append({"id": ident, "box": box, "recordId": inst.record_id})
    return out


def _page_wires_raw(view: _View) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for page, group in sorted(view.split.wire_groups):
        segments: list[tuple[tuple[float, float], tuple[float, float]]] = []
        for start, end in view.split.segments.get((page, group), []) or []:
            segments.append((_raw_point(start[0], start[1]), _raw_point(end[0], end[1])))
        out.append({"id": str(group), "page": page, "segments": segments})
    return out


def _refdes_boxes_from_page(view: _View) -> list[dict[str, Any]]:
    owners: set[str] = set()
    for inst in view.split.instances:
        designator = inst.attrs.get("Designator", "").strip()
        if designator and not designator.endswith("?"):
            for ident in (inst.record_id, inst.container_id):
                if ident:
                    owners.add(ident)
    out: list[dict[str, Any]] = []
    for page, rec in _page_of_records(view):
        if rec.type != "ATTR" or not isinstance(rec.body, dict):
            continue
        body = rec.body
        if body.get("key") not in ("Designator", "Value"):
            continue
        if str(body.get("parentId") or "") not in owners:
            continue
        value = str(body.get("value") or "").strip()
        if not value or body.get("valueVisible") is False:
            continue
        x, y = _num(body.get("x")), _num(body.get("y"))
        if x is None or y is None:
            continue
        try:
            box = conservative_text_box(
                value, x, y, str(body.get("align") or "LEFT_BOTTOM"),
                rotation=float(body.get("rotation") or 0.0), font_px=body.get("fontSize"),
            )
        except (ValueError, TypeError):
            continue
        ident = f"{body.get('parentId')}:{body.get('key')}:{rec.id or rec.line_no}"
        out.append({"id": ident, "box": box})
    return out


def _normalize_wires(wires: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for index, wire in enumerate(wires or []):
        if isinstance(wire, Mapping):
            wid = str(wire.get("id") if wire.get("id") is not None else f"wire:{index}")
            segments: list[tuple[tuple[float, float], tuple[float, float]]] = []
            if wire.get("segments") is not None:
                for seg in wire.get("segments") or []:
                    if len(seg) == 2 and len(seg[0]) == 2 and len(seg[1]) == 2:
                        segments.append(((float(seg[0][0]), float(seg[0][1])), (float(seg[1][0]), float(seg[1][1]))))
            elif wire.get("points") is not None:
                pts = [(float(p[0]), float(p[1])) for p in wire.get("points") or []]
                segments.extend(zip(pts, pts[1:]))
            out.append({"id": wid, "segments": segments})
    return out


def _normalize_box_list(items: Any, prefix: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for index, item in enumerate(items or []):
        if isinstance(item, Mapping):
            box = item.get("box")
            ident = str(item.get("id") if item.get("id") is not None else f"{prefix}:{index}")
        else:
            box = item
            ident = f"{prefix}:{index}"
        if box is None or len(box) != 4:
            continue
        x0, y0, x1, y1 = (float(v) for v in box)
        out.append({"id": ident, "box": (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))})
    return out


def _candidate_list(req: Mapping[str, Any], kind: str, side: str, default_align: str,
                    tip_x: float, tip_y: float, step: float) -> list[dict[str, Any]]:
    """Build the finite deterministic candidate ladder for one label request."""
    candidates: list[dict[str, Any]] = []

    def snap(value: float, origin: float, delta: float) -> float:
        return math.floor((origin + delta) / step + 0.5) * step

    explicit = req.get("candidates")
    if explicit:
        for entry in explicit:
            if isinstance(entry, Mapping):
                dx, dy = _num(entry.get("dx")), _num(entry.get("dy"))
                align = entry.get("align") or default_align
            elif isinstance(entry, (list, tuple)) and len(entry) >= 2:
                dx, dy = _num(entry[0]), _num(entry[1])
                align = entry[2] if len(entry) >= 3 and entry[2] else default_align
            else:
                raise ValueError("candidate entry must be a mapping or (dx, dy[, align])")
            if dx is None or dy is None:
                raise ValueError("candidate offset is not numeric")
            candidates.append({
                "x": _round(snap(0.0, tip_x, dx)), "y": _round(snap(0.0, tip_y, dy)),
                "align": str(align),
            })
    else:
        offset = req.get("offset")
        if offset is None:
            base_dx, base_dy = (0.0, 5.0) if kind == "stub" else (0.0, 0.0)
        elif isinstance(offset, Mapping):
            base_dx, base_dy = _num(offset.get("dx")), _num(offset.get("dy"))
        elif isinstance(offset, (list, tuple)) and len(offset) == 2:
            base_dx, base_dy = _num(offset[0]), _num(offset[1])
        else:
            raise ValueError("offset must be (dx, dy) or {dx, dy}")
        if base_dx is None or base_dy is None:
            raise ValueError("offset is not numeric")
        if kind == "stub":
            out = -1.0 if side == "left" else 1.0
            deltas = [(0.0, 0.0), (0.0, 5.0), (0.0, 10.0),
                      (out * 5.0, 0.0), (out * 5.0, 5.0), (out * 5.0, 10.0),
                      (-out * 5.0, 0.0), (-out * 5.0, 5.0)]
        else:
            deltas = [(0.0, 0.0), (0.0, 5.0), (0.0, 10.0), (0.0, -5.0),
                      (-5.0, 0.0), (-5.0, 5.0), (5.0, 0.0), (5.0, 5.0)]
        for ddx, ddy in deltas:
            candidates.append({
                "x": _round(snap(0.0, tip_x, base_dx + ddx)),
                "y": _round(snap(0.0, tip_y, base_dy + ddy)),
                "align": default_align,
            })
    unique: list[dict[str, Any]] = []
    seen: set[tuple[float, float, str]] = set()
    for candidate in candidates:
        _parse_align(candidate["align"])
        key = (candidate["x"], candidate["y"], candidate["align"])
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    return unique


def plan_label_placement(
    requests: Sequence[Mapping[str, Any]],
    *,
    wires: Any = None,
    bodies: Any = None,
    refdes_boxes: Any = None,
    existing_boxes: Any = None,
    page: Any = None,
    grid: float = GRID_STEP,
) -> dict[str, Any]:
    """Deterministically place label requests on the 5-grid near their tips.

    Each request is a mapping: {"id", "text", "kind": "stub"|"bus", "tip":
    (x, y), "side": "left"|"right", "carrier": wire id, and optional
    "align", "offset": (dx, dy), "candidates": [{"dx", "dy", "align"}]}.
    "tip" is the outer stub endpoint (stub) or the bus top endpoint (bus) in
    record coordinates; "top"/"anchor" are accepted aliases.  For a stub the
    default target is tip + (0, 5), align RIGHT_BOTTOM on the left side and
    LEFT_BOTTOM on the right side (text extends outward, away from the body);
    for a bus the default is the tip itself with LEFT_BOTTOM.  Every anchor is
    snapped to the grid.  A candidate is rejected when its conservative text
    box overlaps an already placed/existing box, a symbol body box, a refdes
    box, or intersects a wire segment not belonging to its own carrier.  The
    first legal candidate in the finite ladder wins; if none is legal the
    label is reported once as "label-unplaceable" and never dropped.

    Obstacles are explicit mappings {"id", "segments"|"points"} for wires and
    {"id", "box"} for bodies/refdes boxes.  When "page" is given, omitted
    wires are read from the page's WIRE/LINE records, omitted bodies are
    measured from the page's inline SYMBOL graphics, and omitted refdes boxes
    are read from visible Designator/Value ATTR rows.  Inputs are never
    mutated; each request gets its own independent target.
    """
    view: _View | None = None
    if page is not None:
        doc = _read_page(page)
        view = _view(doc)
    if wires is None:
        wire_list = _page_wires_raw(view) if view is not None else []
    else:
        wire_list = _normalize_wires(wires)
    if bodies is None:
        body_list = _placed_bodies(view) if view is not None else []
    else:
        body_list = _normalize_box_list(bodies, "body")
    if refdes_boxes is None:
        refdes_list = _refdes_boxes_from_page(view) if view is not None else []
    else:
        refdes_list = _normalize_box_list(refdes_boxes, "refdes")
    # normalize bodies already carrying {"id","box"} tuples unchanged
    if bodies is not None:
        body_list = [
            {"id": item["id"], "box": tuple(float(v) for v in item["box"])}
            for item in body_list
        ]
    refdes_list = [
        {"id": item["id"], "box": tuple(float(v) for v in item["box"])}
        for item in refdes_list
    ]
    placed_boxes: list[dict[str, Any]] = _normalize_box_list(existing_boxes, "existing")
    step = _num(grid)
    if step is None or step <= 0:
        raise ValueError("grid must be a positive number")
    issues: list[dict[str, Any]] = []
    placements: list[dict[str, Any]] = []
    if view is not None:
        bad = _doc_type_ok(view)
        if bad is not None:
            issues.append(bad)

    for index, raw_req in enumerate(requests):
        req = raw_req if isinstance(raw_req, Mapping) else {}
        label_id = str(req.get("id") if req.get("id") is not None else f"label-{index}")
        text = str(req.get("text") or "").strip()
        kind = str(req.get("kind") or "stub")
        carrier = req.get("carrier")
        carrier_id = str(carrier) if carrier is not None else None
        tip_value = req.get("tip", req.get("top", req.get("anchor")))
        problem = ""
        if not text:
            problem = "empty-label-text"
        elif kind not in ("stub", "bus"):
            problem = "unknown-label-kind"
        elif not isinstance(tip_value, (list, tuple)) or len(tip_value) != 2 or _num(tip_value[0]) is None or _num(tip_value[1]) is None:
            problem = "invalid-tip-coordinate"
        if problem:
            issue = _issue(
                "label-unplaceable", f"label {label_id}: {problem}",
                objectId=label_id, where=f"labels[{index}]", reason=problem,
            )
            issues.append(issue)
            placements.append({
                "id": label_id, "text": text, "kind": kind, "carrier": carrier_id,
                "status": "label-unplaceable", "reason": problem,
                "x": None, "y": None, "align": None, "box": None, "candidateIndex": None,
            })
            continue
        tip_x, tip_y = _num(tip_value[0]), _num(tip_value[1])
        side = str(req.get("side") or "left").lower()
        if side not in ("left", "right"):
            side = "left"
        if kind == "stub":
            default_align = "RIGHT_BOTTOM" if side == "left" else "LEFT_BOTTOM"
        else:
            default_align = "LEFT_BOTTOM"
        stated_align = req.get("align")
        if stated_align is not None:
            try:
                _parse_align(stated_align)
            except ValueError:
                issue = _issue(
                    "label-unplaceable", f"label {label_id}: invalid align {stated_align!r}",
                    objectId=label_id, where=f"labels[{index}]", reason="invalid-align",
                )
                issues.append(issue)
                placements.append({
                    "id": label_id, "text": text, "kind": kind, "carrier": carrier_id,
                    "status": "label-unplaceable", "reason": "invalid-align",
                    "x": None, "y": None, "align": None, "box": None, "candidateIndex": None,
                })
                continue
            default_align = str(stated_align)
        try:
            candidates = _candidate_list(req, kind, side, default_align, tip_x, tip_y, step)
        except ValueError as exc:
            issue = _issue(
                "label-unplaceable", f"label {label_id}: {exc}",
                objectId=label_id, where=f"labels[{index}]", reason="invalid-candidate-spec",
            )
            issues.append(issue)
            placements.append({
                "id": label_id, "text": text, "kind": kind, "carrier": carrier_id,
                "status": "label-unplaceable", "reason": "invalid-candidate-spec",
                "x": None, "y": None, "align": None, "box": None, "candidateIndex": None,
            })
            continue

        chosen: dict[str, Any] | None = None
        rejected: list[dict[str, Any]] = []
        for cand_index, candidate in enumerate(candidates):
            try:
                box = conservative_text_box(text, candidate["x"], candidate["y"], candidate["align"])
            except ValueError:
                rejected.append({"candidateIndex": cand_index, **candidate, "reasons": ["invalid-align"]})
                continue
            reasons: list[str] = []
            for other in placed_boxes:
                if _boxes_overlap(box, other["box"]):
                    reasons.append(f"text-box-overlap:{other['id']}")
            for body in body_list:
                if _boxes_overlap(box, body["box"]):
                    reasons.append(f"overlaps-symbol-body:{body['id']}")
            for refdes in refdes_list:
                if _boxes_overlap(box, refdes["box"]):
                    reasons.append(f"overlaps-refdes-box:{refdes['id']}")
            for wire in wire_list:
                if carrier_id is not None and wire["id"] == carrier_id:
                    continue
                if any(_segment_hits_box(seg[0], seg[1], box) for seg in wire["segments"]):
                    reasons.append(f"crosses-wire:{wire['id']}")
            if reasons:
                rejected.append({"candidateIndex": cand_index, **candidate, "reasons": reasons})
                continue
            chosen = {
                "id": label_id, "text": text, "kind": kind, "carrier": carrier_id,
                "status": "placed", "x": candidate["x"], "y": candidate["y"],
                "align": candidate["align"], "box": box, "candidateIndex": cand_index,
            }
            break
        if chosen is not None:
            chosen["rejected"] = rejected
            placements.append(chosen)
            placed_boxes.append({"id": label_id, "box": chosen["box"]})
            continue
        issue = _issue(
            "label-unplaceable",
            f"label {label_id} ({text}): every candidate in the {len(candidates)}-step ladder is blocked",
            objectId=label_id, where=f"labels[{index}]", text=text, kind=kind,
            carrier=carrier_id, reasons=rejected,
        )
        issues.append(issue)
        placements.append({
            "id": label_id, "text": text, "kind": kind, "carrier": carrier_id,
            "status": "label-unplaceable", "reason": "all-candidates-blocked",
            "x": None, "y": None, "align": None, "box": None, "candidateIndex": None,
            "rejected": rejected,
        })

    placed_count = sum(1 for p in placements if p["status"] == "placed")
    return {
        "schema": LABEL_PLAN_SCHEMA,
        "ok": not any(i["severity"] == "error" for i in issues),
        "placements": placements,
        "issues": issues,
        "summary": {
            "requested": len(placements),
            "placed": placed_count,
            "unplaceable": len(placements) - placed_count,
            "grid": step,
            "wires": len(wire_list),
            "bodies": len(body_list),
            "refdesBoxes": len(refdes_list),
        },
    }


# ---------------------------------------------------------------------------
# 5. offline Gate 1 audit
# ---------------------------------------------------------------------------


class _UF:
    """Minimal deterministic union-find over hashable nodes."""

    def __init__(self) -> None:
        self.parent: dict[Any, Any] = {}

    def find(self, node: Any) -> Any:
        self.parent.setdefault(node, node)
        root = node
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[node] != root:
            self.parent[node], node = root, self.parent[node]
        return root

    def union(self, a: Any, b: Any) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def _pin_ref(value: Any) -> str:
    if isinstance(value, (tuple, list)) and len(value) == 2:
        return f"{str(value[0]).strip()}.{str(value[1]).strip()}"
    return str(value).strip()


def _point_key(point: Sequence[float]) -> tuple[float, float]:
    return (_round(float(point[0])), _round(float(point[1])))


#: Contact tolerance (record units) for a point lying on a wire segment's span.
#: Same vertex-on-span convention as readability._segment_links / _on_segment:
#: an endpoint on another segment's span is a tee, a bare crossing is not.
_WIRE_CONTACT_TOL = 0.01


def _point_on_wire_span(
    point: Sequence[float],
    start: Sequence[float],
    end: Sequence[float],
    *,
    tol: float = _WIRE_CONTACT_TOL,
) -> bool:
    """True when ``point`` lies on segment ``start``–``end`` (including interior)."""
    px, py = float(point[0]), float(point[1])
    ax, ay = float(start[0]), float(start[1])
    bx, by = float(end[0]), float(end[1])
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)
    if length <= tol:
        return abs(px - ax) <= tol and abs(py - ay) <= tol
    if abs((px - ax) * dy - (py - ay) * dx) > tol * length:
        return False
    dot = (px - ax) * dx + (py - ay) * dy
    return -tol * length <= dot <= length * length + tol * length


def _junction_points(view: _View) -> list[tuple[float, float]]:
    """Explicit JUNCTION record points on this page, in record coordinates."""
    out: list[tuple[float, float]] = []
    for page, rec in _page_of_records(view):
        if rec.type != "JUNCTION":
            continue
        if view.page and page and page != view.page:
            continue
        body = rec.body if isinstance(rec.body, dict) else {}
        x, y = _num(body.get("x")), _num(body.get("y"))
        if x is None or y is None:
            at = body.get("at")
            if isinstance(at, (list, tuple)) and len(at) == 2:
                x, y = _num(at[0]), _num(at[1])
        if x is not None and y is not None:
            out.append(_point_key((x, y)))
    return out


def _union_wire_span_contacts(
    uf: _UF,
    endpoints: Sequence[tuple[tuple[float, float], Any, str]],
    spans: Sequence[tuple[tuple[float, float], tuple[float, float], str, Any]],
    junctions: Sequence[tuple[tuple[float, float], Any]],
) -> None:
    """Union same-group internal tees and explicit JUNCTIONs on wire spans.

    Rule (verified against existing audit-page tests and G03 fallback clause):
    - Same ``lineGroup``: a segment endpoint on another segment of the same WIRE
      group joins them (LCEDA merged polyline holding an unsplit trunk with an
      internal branch endpoint).  Cross-group tees with neither shared endpoint
      nor JUNCTION are not merged by span alone: existing tests pin cross-group
      interior touches as separate nets (test_eprj3gen._clean_body g1 vs g3).
    - Explicit ``JUNCTION`` points join every segment whose span they touch, in
      any ``lineGroup`` (dotted cross-group tees and dotted X crossings included).
      Pins/markers coincident with the JUNCTION point join via ``point_index``.
    - Bare pin tips on wire interiors without JUNCTION and bare interior X
      crossings without endpoints/JUNCTION never merge here.
    """
    for point, node, wid in endpoints:
        for start, end, other_wid, seg_node in spans:
            if other_wid != wid:
                continue
            if _point_on_wire_span(point, start, end):
                uf.union(node, seg_node)
    for jp, j_node in junctions:
        for start, end, _wid, seg_node in spans:
            if _point_on_wire_span(jp, start, end):
                uf.union(j_node, seg_node)


def _connectivity_audit(
    view: _View,
    expected_nets: Mapping[str, Iterable[Any]] | None,
    expected_nc: Iterable[Any] | None,
) -> dict[str, Any]:
    """Build the pin partition from wires, coincident pins and named carriers."""
    issues: list[dict[str, Any]] = []
    uf = _UF()
    point_index: dict[tuple[float, float], list[Any]] = {}
    wire_records = _page_wires_raw(view)
    wire_nodes: dict[str, list[tuple[int, int, tuple[float, float]]]] = {}
    seg_endpoints: list[tuple[tuple[float, float], Any, str]] = []
    seg_spans: list[tuple[tuple[float, float], tuple[float, float], str, Any]] = []

    for wire in wire_records:
        wid = wire["id"]
        entries: list[tuple[int, int, tuple[float, float]]] = []
        for index, (start, end) in enumerate(wire["segments"]):
            a_node = ("w", wid, index, "s")
            b_node = ("w", wid, index, "e")
            uf.find(a_node)
            uf.find(b_node)
            uf.union(a_node, b_node)
            point_index.setdefault(_point_key(start), []).append(a_node)
            point_index.setdefault(_point_key(end), []).append(b_node)
            seg_endpoints.append((_point_key(start), a_node, str(wid)))
            seg_endpoints.append((_point_key(end), b_node, str(wid)))
            seg_spans.append((_point_key(start), _point_key(end), str(wid), a_node))
            entries.append((index, 0, _point_key(start)))
            entries.append((index, 1, _point_key(end)))
        wire_nodes[wid] = entries

    # explicit NO_CONNECT parents on this page
    nc_parents: set[tuple[str, str]] = set()
    for item in view.split.loose:
        body = item.body
        if isinstance(body, dict) and body.get("key") == "NO_CONNECT":
            parent = str(body.get("parentId") or "")
            if parent:
                nc_parents.add((item.page, parent))

    pin_records: list[dict[str, Any]] = []
    designator_counts: dict[str, int] = {}
    for inst in view.split.instances:
        designator = inst.attrs.get("Designator", "").strip()
        if not designator or designator.endswith("?"):
            continue
        designator_counts[designator] = designator_counts.get(designator, 0) + 1
    for designator in sorted(d for d, count in designator_counts.items() if count > 1):
        issues.append(_issue(
            "duplicate-designator",
            f"designator {designator} is placed {designator_counts[designator]} times on this page",
            objectId=designator, where="COMPONENT",
        ))

    placement_index = 0
    for inst in view.split.instances:
        designator = inst.attrs.get("Designator", "").strip()
        if not designator or designator.endswith("?"):
            continue
        placement = placement_index
        placement_index += 1
        symbol_uuid = _schematic._symbol_uuid_of(inst, view.device_meta)
        symbol_def = view.symbols.get(symbol_uuid)
        if symbol_def is None:
            issues.append(_issue(
                "symbol-missing",
                f"part {designator} references SYMBOL {symbol_uuid or '(empty)'} which is not in the stream",
                objectId=designator, where="COMPONENT", symbolUuid=symbol_uuid,
            ))
            continue
        source = _schematic._unit_of(symbol_def, inst.part_id)
        container = inst.container_id or inst.record_id
        for number, (point, ez) in sorted(source.pins.items(), key=lambda kv: str(kv[0])):
            ref = f"{designator}.{number}"
            node = ("p", designator, str(number), placement)
            pin_tip = _place_parser_point(inst, point)
            is_nc = any(
                (inst.page, f"{owner}-{ez}") in nc_parents
                for owner in (container, inst.record_id) if owner
            )
            pin_records.append({
                "ref": ref, "designator": designator, "number": str(number),
                "node": node, "nc": is_nc, "point": pin_tip,
            })
            if is_nc:
                continue
            uf.find(node)
            point_index.setdefault(_point_key(pin_tip), []).append(node)

    # flag / port markers anchor at their symbol pin tips
    marker_rows: list[dict[str, Any]] = []
    for index, (inst, evidence) in enumerate(view.markers):
        if evidence.get("kind") not in ("flag", "port"):
            continue
        node = ("m", inst.page, inst.record_id or str(index), index)
        uf.find(node)
        symbol_uuid = str(evidence.get("symbolUuid") or "")
        symbol_def = view.symbols.get(symbol_uuid)
        raw_anchor = (float(inst.x), -float(inst.y))
        if symbol_def is None or not symbol_def.pins:
            code = "flag-symbol-missing" if evidence.get("kind") == "flag" else "port-symbol-missing"
            issues.append(_issue(
                code,
                f"{evidence.get('kind')} flag {evidence.get('value') or inst.record_id} has no pins: SYMBOL {symbol_uuid or '(empty)'} is missing or pin-less",
                objectId=inst.record_id, where="COMPONENT", symbolUuid=symbol_uuid,
            ))
            point_index.setdefault(_point_key(raw_anchor), []).append(node)
        else:
            for _number, (point, _ez) in sorted(symbol_def.pins.items(), key=lambda kv: str(kv[0])):
                raw_tip = _place_parser_point(inst, point)
                point_index.setdefault(_point_key(raw_tip), []).append(node)
        marker_rows.append({
            "node": node, "name": str(evidence.get("value") or "").strip(),
            "kind": str(evidence.get("kind") or ""), "class": str(evidence.get("class") or ""),
            "recordId": inst.record_id, "instance": inst,
        })

    # standalone loose Global Net Name flags are contact anchors too
    placement_ids = {(inst.page, inst.record_id) for inst in view.split.instances if inst.record_id}
    standalone: list[dict[str, Any]] = []
    loose_index = 0
    for item in view.split.loose:
        body = item.body
        loose_index += 1
        if not isinstance(body, dict) or body.get("key") != "Global Net Name":
            continue
        name = str(body.get("value") or "").strip()
        if not name:
            continue
        parent = str(body.get("parentId") or "")
        if (item.page, parent) in placement_ids:
            continue
        x, y = _num(body.get("x")), _num(body.get("y"))
        if x is None or y is None:
            continue
        node = ("sg", item.page, loose_index)
        uf.find(node)
        point_index.setdefault(_point_key((x, y)), []).append(node)
        standalone.append({"node": node, "name": name, "anchor": (x, y)})

    # Explicit JUNCTION dots join every conductor passing through their point
    # (including a dotted X crossing whose intersection is nobody's endpoint).
    junctions: list[tuple[tuple[float, float], Any]] = []
    for j_index, j_point in enumerate(_junction_points(view)):
        j_node = ("j", j_index)
        uf.find(j_node)
        j_key = _point_key(j_point)
        junctions.append((j_key, j_node))
        point_index.setdefault(j_key, []).append(j_node)

    # GAP-16: join same-lineGroup internal tees on unsplit trunks and explicit
    # JUNCTION contacts on spans; bare interior X crossings stay unjoined.
    _union_wire_span_contacts(uf, seg_endpoints, seg_spans, junctions)

    for nodes in point_index.values():
        for other in nodes[1:]:
            uf.union(nodes[0], other)

    # labels bound to their carrier wire by parentId
    group_names: dict[str, list[str]] = {}
    placement_keys = {(inst.page, inst.record_id) for inst in view.split.instances if inst.record_id}
    wire_owner_ids = set(wire_nodes)
    for item in view.split.loose:
        body = item.body
        if not isinstance(body, dict) or body.get("key") != "NET":
            continue
        value = str(body.get("value") or "").strip()
        if not value:
            continue
        wid = str(body.get("parentId") or "")
        names = group_names.setdefault(wid, [])
        if value not in names:
            names.append(value)
        if wid not in wire_owner_ids or not wire_nodes.get(wid):
            issues.append(_issue(
                "label-unbound",
                f"NET label {value!r} names wire group {wid or '(empty)'} which owns no WIRE LINE on this page",
                severity="warning", objectId=wid or value, where="ATTR:NET",
            ))

    root_names: dict[Any, dict[str, list[str]]] = {}

    def name_root(root: Any, name: str, source: str) -> None:
        if not name:
            return
        root_names.setdefault(root, {}).setdefault(name, []).append(source)

    for wid, entries in sorted(wire_nodes.items()):
        names = group_names.get(wid) or []
        if not names or not entries:
            continue
        root = uf.find(("w", wid, entries[0][0], "s" if entries[0][1] == 0 else "e"))
        for name in names:
            name_root(root, name, f"wire:{wid}")
    for row in marker_rows:
        name_root(uf.find(row["node"]), row["name"], f"{row['kind']}:{row['recordId']}")
    for row in standalone:
        name_root(uf.find(row["node"]), row["name"], "Global Net Name")

    root_pins: dict[Any, set[str]] = {}
    for pin in pin_records:
        if pin["nc"]:
            continue
        root = uf.find(pin["node"])
        root_pins.setdefault(root, set()).add(pin["ref"])

    nets: dict[str, set[str]] = {}
    pin_nets: dict[str, set[str]] = {}
    explicit_names: set[str] = set()
    for root, bucket in sorted(root_names.items(), key=lambda kv: str(kv[0])):
        explicit_names.update(bucket.keys())

    unnamed_roots: list[Any] = []
    for root in sorted(root_pins, key=lambda r: (sorted(root_pins[r]), str(r))):
        pins = root_pins[root]
        names = root_names.get(root) or {}
        if len(names) > 1:
            names_sorted = sorted(names)
            issues.append(_issue(
                "net-name-conflict",
                f"one conductor carries conflicting net names {names_sorted} on pins {sorted(pins)}",
                objectId=",".join(names_sorted), where="connectivity",
                nets=names_sorted, pins=sorted(pins), sources={n: names[n] for n in names_sorted},
            ))
            for name in names_sorted:
                nets.setdefault(name, set()).update(pins)
                for pin_ref in pins:
                    pin_nets.setdefault(pin_ref, set()).add(name)
        elif len(names) == 1:
            name = next(iter(names))
            nets.setdefault(name, set()).update(pins)
            for pin_ref in pins:
                pin_nets.setdefault(pin_ref, set()).add(name)
        else:
            unnamed_roots.append(root)

    taken = set(nets) | explicit_names
    next_index = 1
    for root in unnamed_roots:
        while f"NET{next_index}" in taken:
            next_index += 1
        name = f"NET{next_index}"
        nets[name] = set(root_pins[root])
        taken.add(name)
        for pin_ref in root_pins[root]:
            pin_nets.setdefault(pin_ref, set()).add(name)

    for pin_ref in sorted(p for p, names in pin_nets.items() if len(names) > 1):
        issues.append(_issue(
            "pin-on-multiple-nets",
            f"pin {pin_ref} belongs to more than one business net: {sorted(pin_nets[pin_ref])}",
            objectId=pin_ref, where="connectivity", pin=pin_ref, nets=sorted(pin_nets[pin_ref]),
        ))

    all_pins = sorted({pin["ref"] for pin in pin_records})
    explicit_nc = sorted({pin["ref"] for pin in pin_records if pin["nc"]})
    expected_checked = expected_nets is not None
    expected_nc_checked = expected_nc is not None
    expected_nc_set = {_pin_ref(p) for p in (expected_nc or [])}
    normalized_expected: dict[str, set[str]] | None = None
    unmentioned: list[str] = []

    if expected_checked:
        normalized_expected = {
            str(name): {_pin_ref(p) for p in pins}
            for name, pins in (expected_nets or {}).items()
        }
        owner_of: dict[str, list[str]] = {}
        for name, pins in normalized_expected.items():
            for pin_ref in sorted(pins):
                owner_of.setdefault(pin_ref, []).append(name)
        for pin_ref, owners in sorted(owner_of.items()):
            if len(owners) > 1:
                issues.append(_issue(
                    "expected-netlist-conflict",
                    f"expected netlist lists pin {pin_ref} in several nets: {sorted(owners)}",
                    objectId=pin_ref, where="expected_nets", nets=sorted(owners),
                ))
        for pin_ref in sorted(set(owner_of) & expected_nc_set):
            issues.append(_issue(
                "expected-netlist-conflict",
                f"expected netlist lists pin {pin_ref} both in a net and in expected_nc",
                objectId=pin_ref, where="expected_nets/expected_nc", nets=sorted(owner_of[pin_ref]),
            ))
        for name in sorted(normalized_expected):
            expected_pins = normalized_expected[name]
            actual_pins = nets.get(name, set())
            missing = sorted(expected_pins - actual_pins)
            extra = sorted(actual_pins - expected_pins)
            if missing or extra:
                issues.append(_issue(
                    "net-member-mismatch",
                    f"net {name}: missing {missing}, extra {extra}",
                    objectId=name, where="expected_nets", net=name, missing=missing, extra=extra,
                ))
        for name in sorted(nets):
            if name in normalized_expected:
                continue
            actual_pins = nets[name]
            if len(actual_pins) >= 2:
                issues.append(_issue(
                    "net-member-mismatch",
                    f"actual net {name} is not in the expected netlist: extra {sorted(actual_pins)}",
                    objectId=name, where="expected_nets", net=name, missing=[], extra=sorted(actual_pins),
                ))
        expected_pins_union = {pin_ref for pins in normalized_expected.values() for pin_ref in pins}
        unmentioned = sorted(set(all_pins) - expected_pins_union - expected_nc_set)

    if expected_nc_checked:
        for pin_ref in sorted(expected_nc_set):
            hits = sorted(name for name, pins in nets.items() if pin_ref in pins and len(pins) >= 2)
            if hits:
                issues.append(_issue(
                    "nc-pin-connected",
                    f"expected NC pin {pin_ref} is on multi-pin net(s) {hits}",
                    objectId=pin_ref, where="expected_nc", pin=pin_ref, nets=hits,
                ))
            if pin_ref not in all_pins:
                issues.append(_issue(
                    "nc-pin-unknown",
                    f"expected NC pin {pin_ref} does not exist on this page",
                    severity="warning", objectId=pin_ref, where="expected_nc",
                ))
            elif pin_ref not in explicit_nc:
                issues.append(_issue(
                    "nc-marker-missing",
                    f"expected NC pin {pin_ref} carries no NO_CONNECT ATTR on this page",
                    severity="warning", objectId=pin_ref, where="expected_nc",
                ))

    return {
        "issues": issues,
        "nets": {name: sorted(pins) for name, pins in sorted(nets.items())},
        "allPins": all_pins,
        "explicitNc": explicit_nc,
        "unmentioned": unmentioned,
        "expectedNcSet": sorted(expected_nc_set) if expected_nc_checked else None,
        "expectedChecked": expected_checked,
        "expectedNcChecked": expected_nc_checked,
        "components": len(designator_counts),
        "flags": len(marker_rows),
    }


def _text_rows(view: _View) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Collect NET labels and flag Name rows as text-box descriptors."""
    rows: list[dict[str, Any]] = []
    bad: list[dict[str, Any]] = []
    body_to_rec = {
        id(rec.body): rec for rec in view.records if rec.type == "ATTR" and isinstance(rec.body, dict)
    }
    for item in view.split.loose:
        body = item.body
        if not isinstance(body, dict) or body.get("key") != "NET":
            continue
        text = str(body.get("value") or "").strip()
        if not text or body.get("valueVisible") is False:
            continue
        x, y = _num(body.get("x")), _num(body.get("y"))
        if x is None or y is None:
            continue
        rec = body_to_rec.get(id(body))
        carrier = str(body.get("parentId") or "")
        ident = f"label:{rec.id if rec is not None and rec.id else (rec.line_no if rec is not None else text)}:{text}"
        rows.append({
            "id": ident, "kind": "net-label", "text": text, "x": x, "y": y,
            "align": str(body.get("align") or "CENTER_BOTTOM"),
            "rotation": body.get("rotation") if body.get("rotation") is not None else 0.0,
            "fontPx": body.get("fontSize"), "carrier": carrier, "objectId": ident,
        })
    for state in _flag_state(view):
        klass = state["class"]
        default_align = FLAG_NAME_TABLE.get(klass, {}).get("align", "LEFT_BOTTOM")
        for rec in state["nameRows"]:
            body = rec.body or {}
            text = str(body.get("value") if body.get("value") is not None else state["net"]).strip()
            if not text:
                text = state["net"]
            if not text:
                continue
            x, y = _num(body.get("x")), _num(body.get("y"))
            if x is None or y is None:
                continue
            ident = f"flag-name:{state['recordId']}" + (f":{rec.id}" if rec.id else "")
            rows.append({
                "id": ident, "kind": "flag-name", "text": text, "x": x, "y": y,
                "align": str(body.get("align") or default_align),
                "rotation": body.get("rotation") if body.get("rotation") is not None else 0.0,
                "fontPx": body.get("fontSize"), "carrier": "", "objectId": state["recordId"],
            })
    return rows, bad


def _canvas_box_to_record(box: Sequence[float]) -> _BOX:
    """Convert a ``core.pageframe`` canvas box (y up) to record coordinates."""
    ax, ay = _raw_point(box[0], box[1])
    bx, by = _raw_point(box[2], box[3])
    return (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))


def _box_direct(box: Sequence[float]) -> _BOX:
    return (_round(float(box[0])), _round(float(box[1])),
            _round(float(box[2])), _round(float(box[3])))


def _sheet_boxes_in_record(
    view: _View,
    canvas_sheet: Sequence[float],
    canvas_title: Sequence[float] | None,
    frames: set[str],
) -> tuple[_BOX, _BOX | None]:
    """Map ``pageframe`` canvas sheet/title boxes into record coordinates.

    ``page_box_from_sheet_attrs`` and ``title_block_from_sheet_attrs`` return
    canvas boxes ``(x0, y0, x1, y1)`` with y up (``core.pageframe``), whereas
    bodies, placement anchors, wire endpoints and text rows compared by the
    audit are record coordinates (``stored_y = -canvas_y``).  Standard .esch2
    pages map them through ``_raw_point`` to ``(x0, -y1, x1, -y0)`` and title
    box ``(tx0, -ty1, tx1, -ty0)``.  Legacy synthetic pages authored directly
    in positive record y are recognised by where their non-frame anchors and
    wire endpoints lie and compared in their own record frame.  Ties (and
    pages with no geometry) use the standard LCEDA record frame.
    """
    rec_sheet = _canvas_box_to_record(canvas_sheet)
    pos_sheet = _box_direct(canvas_sheet)
    rec_ys: list[float] = []
    for inst in view.split.instances:
        if inst.record_id not in frames:
            rec_ys.append(_round(-float(inst.y)))
    for wire in _page_wires_raw(view):
        for start, end in wire["segments"]:
            rec_ys.extend((start[1], end[1]))
    in_rec = sum(1 for y in rec_ys if rec_sheet[1] - _EPS <= y <= rec_sheet[3] + _EPS)
    in_pos = sum(1 for y in rec_ys if pos_sheet[1] - _EPS <= y <= pos_sheet[3] + _EPS)
    if in_pos > in_rec:
        return pos_sheet, _box_direct(canvas_title) if canvas_title is not None else None
    return rec_sheet, _canvas_box_to_record(canvas_title) if canvas_title is not None else None


def audit_esch2_page(
    page: Any,
    *,
    expected_nets: Mapping[str, Iterable[Any]] | None = None,
    expected_nc: Iterable[Any] | None = None,
    sheet_attrs: Mapping[str, Any] | None = None,
    flag_table: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Offline Gate 1 audit of one .esch2 page (format/self-audit half).

    Returns {"schema": "boardwise.eprj3Gate1Audit/1", "ok": bool, "issues":
    [...], "summary": {...}}.  It never writes and never mutates 'page'.

    ok is True when no issue has severity "error"; warnings/info do not fail.
    Without 'expected_nets' internal consistency (name conflicts, pin on two
    nets, geometry, grid, flag Name ATTR) is still checked and summary reports
    expectedNetlistChecked=False: a true ok then means "no internal error",
    NOT "matches the source netlist".  With 'expected_nets', every named net's
    business-pin member set must equal exactly (net-member-mismatch names
    missing/extra pins); unexpected multi-pin nets are reported the same way;
    expected_nc pins must not sit on any multi-pin net (nc-pin-connected).
    Pins absent from both expected_nets and expected_nc are reported as
    unmentionedPins, never counted as explicit NC (explicitNc lists pins that
    carry a NO_CONNECT ATTR on the page).

    Page size comes from 'sheet_attrs' when given, otherwise from the page's
    own declared sheet attributes; if neither states usable Width/Height the
    result carries page-size-unreadable and never assumes A4.  Title-block
    geometry reuses core.pageframe.title_block_from_sheet_attrs; an unreadable
    corner/inset/template is reported as title-block-unsupported rather than
    guessed.  'flag_table' optionally overrides the built-in flag Name table.
    All coordinates are record coordinates.
    """
    doc = _read_page(page)
    view = _view(doc)
    issues: list[dict[str, Any]] = []
    notes: list[str] = []

    bad_page = _doc_type_ok(view)
    if bad_page is not None:
        issues.append(bad_page)

    # --- sheet size and title block keep-out
    width = height = None
    sheet_status = ""
    sheet_box: _BOX | None = None
    title_box: _BOX | None = None
    title_checked = False
    attrs: dict[str, Any] = {}
    if sheet_attrs is not None:
        attrs = dict(sheet_attrs)
        sheet_status = "explicit"
    elif view.pages:
        declarations = _schematic._sheet_declarations(view.split, view.pages)
        first_key = view.pages[0]
        declaration = declarations.get(first_key)
        if declaration is not None:
            sheet_status = declaration.status
            if declaration.status == "declared":
                attrs = dict(declaration.attrs)
    canvas_sheet_box = page_box_from_sheet_attrs(attrs) if attrs else None
    if canvas_sheet_box is None:
        issues.append(_issue(
            "page-size-unreadable",
            f"page declares no usable Width/Height (sheet declaration status: {sheet_status or 'missing'}); no A4 fallback",
            objectId=view.page or None, where="sheet",
            sheetStatus=sheet_status or "missing",
        ))
    else:
        width, height = canvas_sheet_box[2], canvas_sheet_box[3]
        unsupported: list[str] = []
        template = str(attrs.get("Title Block", "") or "").strip()
        if template not in ("", "1", NO_TITLE_BLOCK):
            unsupported.append(f"Title Block template {template!r} is not one this build reads")
        position_raw = attrs.get("Title Block Position")
        position_text = str(position_raw).strip() if position_raw is not None else ""
        if position_text and position_text not in TITLE_BLOCK_POSITIONS:
            unsupported.append(f"Title Block Position {position_text!r} is not a known corner")
        blade = attrs.get("Blade Width")
        border = attrs.get("Border")
        if blade is not None and str(blade).strip() != "":
            value = _num(blade)
            if value is None or value <= 0:
                unsupported.append(f"Blade Width {blade!r} is not a usable positive inset")
        elif border is not None and str(border).strip() != "":
            value = _num(border)
            if value is None or value <= 0:
                unsupported.append(f"Border {border!r} is not a usable positive inset")
        canvas_title_box: _BOX | None = None
        if unsupported:
            issues.append(_issue(
                "title-block-unsupported",
                "title-block geometry cannot be trusted: " + "; ".join(unsupported),
                objectId=view.page or None, where="sheet", reasons=unsupported,
            ))
        else:
            tb_notes: list[str] = []
            canvas_title_box = title_block_from_sheet_attrs(attrs, notes=tb_notes)
            title_checked = True
            for note in tb_notes:
                notes.append(note)
        # core.pageframe boxes are canvas-frame; map both to record coordinates
        # before comparing with record-coordinate bodies/anchors/wires/text.
        sheet_box, title_box = _sheet_boxes_in_record(
            view, canvas_sheet_box, canvas_title_box, _frame_ids(view),
        )
        if title_box is not None and not _box_within(title_box, sheet_box):
            issues.append(_issue(
                "title-block-outside-sheet",
                f"title block box {title_box} reaches outside the sheet box {sheet_box}",
                objectId=view.page or None, where="sheet", box=list(title_box),
            ))

    # --- static geometry
    bodies = _placed_bodies(view)
    wires_raw = _page_wires_raw(view)
    marker_by_inst = {id(inst): ev for inst, ev in view.markers}
    frames = _frame_ids(view)
    seen_geo: set[tuple[str, str]] = set()

    def geo_once(code: str, object_id: str, message: str, where: str, **extra: Any) -> None:
        key = (code, object_id)
        if key in seen_geo:
            return
        seen_geo.add(key)
        issues.append(_issue(code, message, objectId=object_id, where=where, **extra))

    if sheet_box is not None:
        for body in bodies:
            ident, box = body["id"], body["box"]
            if not _box_within(box, sheet_box):
                geo_once("outside-sheet", ident, f"symbol body {box} extends outside sheet {sheet_box}", "body", box=list(box))
            if title_box is not None and _boxes_overlap(box, title_box, tol=1e-9):
                geo_once("title-block-intrusion", ident, f"symbol body {box} enters title-block keep-out {title_box}", "body", box=list(box))
        for inst in view.split.instances:
            if inst.record_id in frames:
                continue
            designator = inst.attrs.get("Designator", "").strip()
            ev = marker_by_inst.get(id(inst))
            if designator and not designator.endswith("?"):
                ident = designator
            elif ev is not None:
                ident = inst.record_id or f"flag:{ev.get('value')}"
            else:
                ident = inst.record_id or "instance"
            ax, ay = float(inst.x), -float(inst.y)
            if not _point_in_box(ax, ay, sheet_box):
                geo_once("outside-sheet", ident, f"placement anchor ({ax:g}, {ay:g}) lies outside sheet {sheet_box}", "COMPONENT")
            if title_box is not None and _point_in_box(ax, ay, title_box):
                geo_once("title-block-intrusion", ident, f"placement anchor ({ax:g}, {ay:g}) lies inside title-block keep-out {title_box}", "COMPONENT")
        for wire in wires_raw:
            ident = f"wire:{wire['id']}"
            for start, end in wire["segments"]:
                if not (_point_in_box(start[0], start[1], sheet_box) and _point_in_box(end[0], end[1], sheet_box)):
                    geo_once("outside-sheet", ident,
                             f"wire {wire['id']} endpoint ({start} -> {end}) leaves sheet {sheet_box}", "LINE")
                if title_box is not None and _segment_hits_box(start, end, title_box, tol=0.0):
                    geo_once("title-block-intrusion", ident,
                             f"wire {wire['id']} segment {start}->{end} enters title-block keep-out {title_box}", "LINE")

    # --- flag Name ATTR posture and position
    table = _flag_table(flag_table)
    flag_checked = 0
    flag_skipped: list[dict[str, Any]] = []
    for state in _flag_state(view):
        record_id = state["recordId"]
        klass = state["class"]
        reason = ""
        if float(state["rotation"]) % 360 != 0:
            reason = "flag-rotation-unsupported"
        elif state["mirror"]:
            reason = "flag-mirror-unsupported"
        elif klass not in table:
            reason = "unknown-flag-class"
        if reason:
            flag_skipped.append({"objectId": record_id, "net": state["net"], "reason": reason})
            continue
        flag_checked += 1
        entry = table[klass]
        expected_x = _snap5(state["fx"] + float(entry["dx"]))
        expected_y = _snap5(state["fy"] + float(entry["dy"]))
        expected_align = str(entry["align"])
        if not state["nameRows"]:
            issues.append(_issue(
                "flag-name-attr-missing",
                f"flag {record_id} ({state['net']}) has no Name ATTR row",
                objectId=record_id, where="ATTR:Name", net=state["net"], flagClass=klass,
            ))
            continue
        for rec in state["nameRows"]:
            body = rec.body or {}
            raw_x, raw_y = body.get("x"), body.get("y")
            if raw_x is None or raw_y is None:
                issues.append(_issue(
                    "flag-name-attr-null",
                    f"flag {record_id} ({state['net']}) Name ATTR has null coordinate x={raw_x!r} y={raw_y!r}; expected ({expected_x:g}, {expected_y:g}) {expected_align}",
                    objectId=record_id, where=f"ATTR[{rec.line_no}]", attrId=rec.id,
                    net=state["net"], flagClass=klass, x=raw_x, y=raw_y,
                    expected={"x": expected_x, "y": expected_y, "align": expected_align},
                ))
                continue
            x, y = _num(raw_x), _num(raw_y)
            if x is None or y is None:
                issues.append(_issue(
                    "flag-name-attr-stale",
                    f"flag {record_id} ({state['net']}) Name ATTR coordinate is not numeric: x={raw_x!r} y={raw_y!r}",
                    objectId=record_id, where=f"ATTR[{rec.line_no}]", attrId=rec.id,
                    net=state["net"], flagClass=klass, field="x/y", actual={"x": raw_x, "y": raw_y},
                    expected={"x": expected_x, "y": expected_y, "align": expected_align},
                ))
                continue
            if abs(x - expected_x) > _EPS or abs(y - expected_y) > _EPS:
                issues.append(_issue(
                    "flag-name-attr-stale",
                    f"flag {record_id} ({state['net']}) Name ATTR at ({x:g}, {y:g}) but expected ({expected_x:g}, {expected_y:g})",
                    objectId=record_id, where=f"ATTR[{rec.line_no}]", attrId=rec.id,
                    net=state["net"], flagClass=klass, field="x/y",
                    actual={"x": x, "y": y}, expected={"x": expected_x, "y": expected_y, "align": expected_align},
                ))
            if body.get("align") != expected_align:
                issues.append(_issue(
                    "flag-name-attr-stale",
                    f"flag {record_id} ({state['net']}) Name ATTR align {body.get('align')!r} but expected {expected_align!r}",
                    objectId=record_id, where=f"ATTR[{rec.line_no}]", attrId=rec.id,
                    net=state["net"], flagClass=klass, field="align",
                    actual=body.get("align"), expected=expected_align,
                ))
            rotation_value = body.get("rotation")
            rotation_num = _num(rotation_value) if rotation_value is not None else 0.0
            if rotation_num is None or rotation_num % 360 != 0:
                issues.append(_issue(
                    "flag-name-attr-stale",
                    f"flag {record_id} ({state['net']}) Name ATTR rotation {rotation_value!r} is not 0",
                    objectId=record_id, where=f"ATTR[{rec.line_no}]", attrId=rec.id,
                    net=state["net"], flagClass=klass, field="rotation",
                    actual=rotation_value, expected=0,
                ))

    # --- 5-grid audit (read-only)
    issues.extend(_grid_issues(view))

    # --- text boxes: pairwise, against non-own wires, bodies, refdes, frame
    text_descriptors, _ = _text_rows(view)
    text_boxes: list[dict[str, Any]] = []
    for row in text_descriptors:
        try:
            box = conservative_text_box(
                row["text"], row["x"], row["y"], row["align"],
                rotation=float(_num(row["rotation"]) if _num(row["rotation"]) is not None else 0.0),
                font_px=row["fontPx"],
            )
        except (ValueError, TypeError) as exc:
            issues.append(_issue(
                "text-box-unreadable",
                f"text {row['id']} cannot be measured conservatively: {exc}",
                objectId=row["id"], where=row["kind"], align=row["align"],
                rotation=row["rotation"],
            ))
            continue
        row["box"] = box
        text_boxes.append(row)

    refdes_boxes = _refdes_boxes_from_page(view)
    for row in text_boxes:
        box = row["box"]
        if sheet_box is not None and not _box_within(box, sheet_box):
            issues.append(_issue(
                "text-outside-sheet",
                f"text box {row['id']} {box} extends outside sheet {sheet_box}",
                objectId=row["id"], where=row["kind"], box=list(box),
            ))
        if title_box is not None and _boxes_overlap(box, title_box, tol=1e-9):
            issues.append(_issue(
                "text-in-title-block",
                f"text box {row['id']} {box} enters title-block keep-out {title_box}",
                objectId=row["id"], where=row["kind"], box=list(box),
            ))
        for refdes in refdes_boxes:
            if _boxes_overlap(box, refdes["box"]):
                issues.append(_issue(
                    "text-over-refdes",
                    f"text box {row['id']} ({row['text']!r}) overlaps refdes/value box {refdes['id']}",
                    objectId=row["id"], where=row["kind"], otherId=refdes["id"],
                    box=list(box), otherBox=list(refdes["box"]),
                ))
        for body in bodies:
            if _boxes_overlap(box, body["box"]):
                issues.append(_issue(
                    "text-over-symbol",
                    f"text box {row['id']} ({row['text']!r}) overlaps symbol body {body['id']}",
                    objectId=row["id"], where=row["kind"], bodyId=body["id"],
                    box=list(box), bodyBox=list(body["box"]),
                ))
        for wire in wires_raw:
            if row["carrier"] and wire["id"] == row["carrier"]:
                continue
            if any(_segment_hits_box(seg[0], seg[1], box) for seg in wire["segments"]):
                issues.append(_issue(
                    "text-over-wire",
                    f"text box {row['id']} ({row['text']!r}) intersects non-own wire {wire['id']}",
                    objectId=row["id"], where=row["kind"], wireId=wire["id"], box=list(box),
                ))
    for i in range(len(text_boxes)):
        for j in range(i + 1, len(text_boxes)):
            a, b = text_boxes[i], text_boxes[j]
            if _boxes_overlap(a["box"], b["box"]):
                issues.append(_issue(
                    "text-box-overlap",
                    f"text boxes {a['id']} and {b['id']} overlap: {a['box']} vs {b['box']}",
                    objectId=a["id"], where="text-boxes", otherId=b["id"],
                    boxes=[list(a["box"]), list(b["box"])],
                ))

    # --- connectivity and expected netlist checks
    connectivity = _connectivity_audit(view, expected_nets, expected_nc)
    issues.extend(connectivity["issues"])

    counts: dict[str, int] = {}
    for issue in issues:
        counts[issue["code"]] = counts.get(issue["code"], 0) + 1
    error_count = sum(1 for i in issues if i["severity"] == "error")
    warning_count = sum(1 for i in issues if i["severity"] == "warning")
    info_count = sum(1 for i in issues if i["severity"] == "info")
    return {
        "schema": GATE1_SCHEMA,
        "ok": error_count == 0,
        "issues": issues,
        "summary": {
            "pageUuid": view.page or None,
            "sheet": {
                "width": width, "height": height,
                "status": sheet_status or "missing",
                "titleBlockBox": list(title_box) if title_box is not None else None,
                "titleBlockChecked": title_checked,
            },
            "components": connectivity["components"],
            "pins": len(connectivity["allPins"]),
            "nets": connectivity["nets"],
            "explicitNc": connectivity["explicitNc"],
            "explicitNcCount": len(connectivity["explicitNc"]),
            "expectedNc": connectivity["expectedNcSet"],
            "expectedNcCount": len(connectivity["expectedNcSet"]) if connectivity["expectedNcSet"] is not None else None,
            "unmentionedPins": connectivity["unmentioned"],
            "unmentionedCount": len(connectivity["unmentioned"]),
            "expectedNetlistChecked": connectivity["expectedChecked"],
            "expectedNcChecked": connectivity["expectedNcChecked"],
            "flagName": {
                "checked": flag_checked,
                "skipped": flag_skipped,
            },
            "errorCount": error_count,
            "warningCount": warning_count,
            "infoCount": info_count,
            "issueCounts": dict(sorted(counts.items())),
            "notes": notes,
        },
    }
