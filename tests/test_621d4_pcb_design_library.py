"""621D4 — the raw PCB library and the DesignModel it names, one batch.

What this file pins, in the task book's order:

* **the request document** (§2) — root, document, ``identity`` and
  ``designInput`` are closed; ``libraryDocuments`` keeps ``source.documents``'s
  own order (not three ``documents_of_type`` passes stitched together), only
  ``DEVICE`` / ``FOOTPRINT`` / ``SYMBOL`` travel, ``DOCHEAD`` and ``body=None``
  records are dropped, and the three D3 tables travel with no library in them;
* **the process count** (§5) — one ``pcb-design`` batch per PCB document after
  D2's declarations, **zero** in ``off`` (library APIs and build alike),
  **zero** for a backup with no PCB document, **zero** for an empty batch and
  **zero** over the work-item limit; there is no third ``pcb-connectivity``
  process — the stub refuses that domain by name;
* **the library the answer carries** (§3) — ``last-META`` for DEVICE and
  FOOTPRINT, an empty title that still occupies its key, ``"null"`` kept
  verbatim, ``attributes: None`` as ``{}``, SYMBOL's two-phase ``parentId``
  attribution with no fallback to the open run once a slot is named, a
  repeated pin number overwritten in place, an empty table that never clears a
  previous one, and ``Pin Type`` / other ATTRs unread;
* **the answer document** (§4) — schema, domain, ``queryId``, identity, the
  closed ``library`` and the closed eight-field ``design``; a filled-in
  provenance field, a rewritten ``project``, a repeated designator or net, a
  non-null ``role``/``block``, an extra field or a wrong type is a **named
  refusal**, never a Python fallback;
* **the two consumers going through the library** (§1, §5) — ROBOT, LLC and
  the second public board keep their §6 library hash, their complete model,
  their ``run_review`` findings and their architecture, and ``off`` ==
  ``require`` for all of it;
* **the V4 seam** (§7) — a synthetic ``.eprj3`` with one and with two boards,
  each carrying its own library copy: two boards, two batches, two libraries,
  and never the other board's device.

The stub answers **D2's** ``pcb-declarations`` (``require`` walks the PCB
document through it first) and this batch's ``pcb-design``; D3's
``pcb-connectivity`` is answered by nobody on purpose, so a three-process
``require`` fails here by name rather than passing quietly.

Nothing here widens an existing test: 038P / 038P1's multi-board and
diverging-library refusals stay where they were written, D3's
``designjson`` negatives stay where 621D3 wrote them, and the ``off`` path
keeps its own hash anchors.
"""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from dataclasses import asdict
from pathlib import Path
import subprocess

import pytest

from boardwise.core import boardjson, designjson, libraryjson
from boardwise.core import reviewmath as core_reviewmath
from boardwise.core.architecture import generate_architecture
from boardwise.core.modeljson import Identity
from boardwise.engines.review import run_review
from boardwise.parsers.epro2_model import (
    build_design_model,
    device_metas,
    footprint_titles,
    symbol_pin_names,
)
from boardwise.parsers.eprj3 import load_eprj3_pcb_source
from boardwise.parsers.epru import (
    PCB_DOC_TYPE,
    Epro2Source,
    PcbContext,
    load_epro2_source,
)
from boardwise.parsers.epru_stream import ParseStats, split_documents

from test_038f4_eprj3_pcb_source import _head, _record, _write_project  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
ROBOT = FIXTURES / "ProPrj_ROBOT ctrl FOC_2026-09-16.epro2"
LLC = FIXTURES / "llc_board.epro2"
SECOND = FIXTURES / "ProPrj_毕设FOC驱动板_v1.0.0_2026-10-07.epro2"
#: A backup saved before layout: no PCB document at all.
NO_PCB = FIXTURES / "ch340_golden.epro2"

#: §6's frozen library table. ``docs`` / ``records`` are the **projected**
#: counts: the batch drops DOCHEAD, empty bodies and record kinds the library
#: readers never consume (621D5's shared projection), so these are transport
#: counts, not a raw record scan; the library/model hashes are unchanged.
LIBRARY_ANCHORS = {
    "ROBOT": {
        "docs": 160,
        "records": 1563,
        "devices": 60,
        "footprints": 40,
        "symbols": 59,
        "names": 330,
        "hash": "021d34fe8416a0c135460216c98059e766be7a67cad759cf15c88f6b0e891d71",
    },
    "LLC": {
        "docs": 245,
        "records": 1521,
        "devices": 81,
        "footprints": 81,
        "symbols": 79,
        "names": 263,
        "hash": "ab1f3c2800a069a48891d285279d40010e2e84bda2e728120b52d6f047022cd4",
    },
    "SECOND": {
        "docs": 282,
        "records": 2339,
        "devices": 110,
        "footprints": 68,
        "symbols": 102,
        "names": 475,
        "hash": "733ef55db3a015f1f3b1a8fc0497c0054ba74fc17397edf4ff06d753298b1756",
    },
}
#: D3 §5's model / findings / architecture numbers, unchanged by this batch.
MODEL_ANCHORS = {
    "ROBOT": {
        "model": "be8e59fde708643bd85af1d692fb408aa00f2ce2637fafe9b07a8b879372bdf4",
        "findings": "ab0d2f752c12283e1bee1ffe3441b7f8e4a87eb0817defc2fec2a01c1a6efede",
        "findings_count": 9,
        "slots": 152,
        "architecture": "cda57154a5da4dc1eed0c1d7b9f7b87c694f1ce9f7781c5f8418d416b7996114",
    },
    "LLC": {
        "model": "915d6a168f52919d98ecb2bbb4a179e1d275f9c7b2c34adfca61ee549918898e",
        "findings": "4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945",
        "findings_count": 0,
        "slots": 0,
        "architecture": "f0f0ab1616e5db0bdffc170de9e2b0463d329bbbc20ee4f0106c61dd1e7eb8e1",
    },
    "SECOND": {
        "model": "ba1f81d41d87e079b3aeedcf6ea90d85789db1020d079b2ac3dbc5b5e94935f9",
        "findings": "37b14dd28e6dc9499881a8814b80cdd55e05bf5fa5389c9f3465d10739d6ad70",
        "findings_count": 55,
        "slots": 268,
        "architecture": "225e2a925a0feef60a78249a75270462a885afeea0d726503885e1f83a807985",
    },
}
BOARDS = {"ROBOT": ROBOT, "LLC": LLC, "SECOND": SECOND}


def _digest(value: object) -> str:
    payload = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def library_json(devices, footprints, symbols) -> dict:
    """§6's canonical library: ``DeviceMeta``'s fields + both text tables."""
    return {
        "devices": {
            uuid: {
                "uuid": getattr(meta, "uuid", uuid),
                "title": meta.title,
                "attributes": dict(meta.attributes),
            }
            for uuid, meta in devices.items()
        },
        "footprints": dict(footprints),
        "symbols": {uuid: dict(table) for uuid, table in symbols.items()},
    }


def library_hash(devices, footprints, symbols) -> str:
    return _digest(library_json(devices, footprints, symbols))


def _rust_binary() -> Path | None:
    for candidate in core_reviewmath.binary_candidates({}):
        if candidate.is_file():
            return candidate
    return None


RUST = _rust_binary()
#: The **only** skip condition: no binary at all. A binary that predates this
#: batch (no ``pcb-design`` domain) must fail these tests — a stale build is a
#: red, not a skip.
requires_rust = pytest.mark.skipif(
    RUST is None,
    reason=(
        "the Rust boardwise-cli is not built in this checkout "
        "(`cargo build -p boardwise-cli`); the off/require comparison is the "
        "one thing a Python-only run cannot answer"
    ),
)


# --------------------------------------------------------------------------
# the stub: one process call, two domains, both answered by the test
# --------------------------------------------------------------------------


def _clean(value: object) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text in ("", "null", "NULL", "None", "-") else text


def _pin_key(number: str) -> tuple:
    try:
        return (0, int(number), "")
    except ValueError:
        return (1, float("inf"), number)


def _float(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0.0
    return float(value)


def _positive(value: object) -> float | None:
    number = _float(value)
    return number if number > 0 else None


def _text_or_none(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def declarations_answer(request: dict) -> dict:
    """D2's answer for ``request`` — the declarations ``require`` asks first."""
    results = []
    for document in request["documents"]:
        layers: dict[int, dict] = {}
        stackup: list[dict] = []
        net_meta: dict[str, dict] = {}
        for record in document["records"]:
            body = record["body"]
            if record["kind"] == "layer":
                layers[record["key"]] = {
                    "layerId": record["key"],
                    "name": str(body.get("layerName") or ""),
                    "layerType": str(body.get("layerType") or ""),
                }
            elif record["kind"] == "stackup":
                stackup.append(
                    {
                        "layerId": record["key"],
                        "zIndex": int(_float(body.get("zIndex"))),
                        "material": str(body.get("material") or ""),
                        "thickness": _float(body.get("thickness")),
                        "permittivity": _positive(body.get("permittivity")),
                        "lossTangent": _positive(body.get("lossTangent")),
                    }
                )
            else:
                positive = body.get("isPositiveNet")
                net_meta[record["key"]] = {
                    "name": record["key"],
                    "diffPair": _text_or_none(body.get("differentialName")),
                    "diffPositive": positive if isinstance(positive, bool) else None,
                    "equalLengthGroup": _text_or_none(body.get("equalLengthGroupName")),
                    "netClass": None,
                    "declaredDiffWidth": None,
                    "declaredDiffGap": None,
                }
        stackup.sort(key=lambda entry: entry["zIndex"])
        results.append(
            {
                "queryId": document["queryId"],
                "identity": document["identity"],
                "declarations": {
                    "layers": list(layers.values()),
                    "stackup": stackup,
                    "netMeta": list(net_meta.values()),
                },
            }
        )
    return {
        "schema": "boardwise.canonical-model/1",
        "domain": "pcb-declarations",
        "results": results,
    }


def _pin_names(document: dict) -> dict[str, str]:
    """§3's SYMBOL reading, computed here from the raw records."""
    slots: dict[str, list[str]] = {}
    indexed: list[list[str]] = []
    for record in document["records"]:
        if record["type"] != "PIN":
            continue
        pair = ["", ""]
        indexed.append(pair)
        if record["id"]:
            slots.setdefault(str(record["id"]), pair)
        slots.setdefault(f"e{record['body'].get('zIndex')}", pair)
    if not indexed:
        return {}
    open_slot: list[str] | None = None
    for record in document["records"]:
        body = record["body"]
        if record["type"] == "PIN":
            ref = f"e{body.get('zIndex')}"
            open_slot = slots.get(str(record["id"] or "")) or slots.get(ref)
            continue
        if record["type"] != "ATTR":
            continue
        key = str(body.get("key") or "")
        if key not in ("Pin Number", "Pin Name"):
            continue
        value = str(body.get("value") or "").strip()
        if not value or value == "null":
            continue
        index = 0 if key == "Pin Number" else 1
        # A named parent is authoritative: a miss falls back to the open run,
        # an already-filled field does not.
        slot = slots.get(str(body.get("parentId") or ""))
        if slot is None:
            slot = open_slot
        if slot is not None and not slot[index]:
            slot[index] = value
    return {number: name for number, name in indexed if number and name}


def _library_of(design_input: dict) -> tuple[dict, dict, dict]:
    devices: dict = {}
    footprints: dict = {}
    for document in design_input["libraryDocuments"]:
        doc_type = document["docType"]
        uuid = document["uuid"]
        if doc_type == "DEVICE" and uuid is not None:
            for record in document["records"]:
                if record["type"] != "META":
                    continue
                body = record["body"]
                devices[uuid] = {
                    "title": str(body.get("title") or ""),
                    "attributes": body.get("attributes") or {},
                }
        elif doc_type == "FOOTPRINT" and uuid is not None:
            for record in document["records"]:
                if record["type"] != "META":
                    continue
                footprints[uuid] = str(record["body"].get("title") or "")
    symbols: dict = {}
    for document in design_input["libraryDocuments"]:
        if document["docType"] != "SYMBOL" or not document["uuid"]:
            continue
        table = _pin_names(document)
        if table:
            symbols[document["uuid"]] = table
    return devices, footprints, symbols


def _design_of(
    design_input: dict, devices: dict, footprints: dict, symbols: dict
) -> dict:
    """The board assembled from ``design_input`` and the library above.

    This is the test's own reading of D3 §3 — the props join, ``_group_pins``,
    the natural pin order, the designator fold and the reverse-built net list.
    """
    placements = design_input["placements"]
    names: dict[str, dict[str, str]] = {}
    for placement in placements:
        device_uuid = placement["deviceId"]
        device = devices.get(device_uuid) if device_uuid else None
        if device is None:
            continue
        symbol_uuid = _clean(device["attributes"].get("Symbol"))
        table = symbols.get(symbol_uuid) if symbol_uuid else None
        if table:
            names[placement["id"]] = table

    pins_by_component: dict[str, list[dict]] = {}
    seen: dict[str, set[str]] = {}

    def add(component_id: str, number: str, net: str | None) -> None:
        if not number:
            return
        bucket = pins_by_component.setdefault(component_id, [])
        known = seen.setdefault(component_id, set())
        if number in known:
            if net is not None:
                for existing in bucket:
                    if existing["number"] == number and existing["net"] is None:
                        existing["net"] = net
            return
        known.add(number)
        bucket.append(
            {
                "number": number,
                "name": names.get(component_id, {}).get(number, ""),
                "net": net,
            }
        )

    for pad in design_input["pads"]:
        if pad["componentId"]:
            add(pad["componentId"], pad["pinNumber"] or "", pad["net"])
    for pad in design_input["padNets"]:
        add(pad["componentId"], pad["pinNumber"], pad["net"])
    for bucket in pins_by_component.values():
        bucket.sort(key=lambda pin: _pin_key(pin["number"]))

    components: list[dict] = []
    for placement in placements:
        designator = placement["designator"] or placement["id"]
        device_uuid = placement["deviceId"]
        device = devices.get(device_uuid) if device_uuid else None
        attributes = dict(device["attributes"]) if device is not None else {}
        footprint_uuid = placement["footprint"]
        footprint_name = (
            footprints.get(footprint_uuid, "") if footprint_uuid else ""
        ) or _clean(placement["attrs"].get("Origin Footprint"))
        props = dict(attributes)
        props.update(placement["attrs"])
        props["Device"] = device_uuid or ""
        props["DeviceTitle"] = device["title"] if device is not None else ""
        props["Footprint"] = footprint_uuid or ""
        props["FootprintName"] = footprint_name
        components.append(
            {
                "uid": placement["id"],
                "designator": designator,
                "value": _clean(attributes.get("Value"))
                or (device["title"] if device is not None else ""),
                "footprint": footprint_name,
                "lcscPart": _clean(attributes.get("Supplier Part")),
                "manufacturer": _clean(attributes.get("Manufacturer")),
                "mpn": _clean(attributes.get("Manufacturer Part")),
                "datasheet": _clean(attributes.get("Datasheet")),
                "props": props,
                "pins": pins_by_component.get(placement["id"], []),
                "role": None,
                "block": None,
            }
        )

    folded: dict[str, dict] = {}
    for component in components:
        folded[component["designator"]] = component
    nets: dict[str, dict] = {}
    for component in folded.values():
        for pin in component["pins"]:
            if pin["net"] is None:
                continue
            nets.setdefault(pin["net"], {"name": pin["net"], "pins": []})[
                "pins"
            ].append([component["designator"], pin["number"]])

    return {
        "components": list(folded.values()),
        "nets": list(nets.values()),
        "raw": {"project": design_input["project"]},
        "duplicateDesignators": [],
        "crossPageDesignators": {},
        "unprovenNets": {},
        "unprovenReasons": {},
        "pinWires": None,
    }


def library_answer(request: dict) -> dict:
    """The ``pcb-design`` answer for ``request``, computed independently here."""
    results = []
    for document in request["documents"]:
        design_input = document["designInput"]
        devices, footprints, symbols = _library_of(design_input)
        results.append(
            {
                "queryId": document["queryId"],
                "identity": document["identity"],
                "library": {
                    "devices": devices,
                    "footprints": footprints,
                    "symbols": symbols,
                },
                "design": _design_of(design_input, devices, footprints, symbols),
            }
        )
    return {
        "schema": "boardwise.canonical-model/1",
        "domain": "pcb-design",
        "results": results,
    }


def board_answer(request: dict) -> dict:
    """The ``pcb-board`` answer for ``request``: D2's and D4's halves, composed.

    621D6: production asks one domain that carries both, so the test composes
    the two answers it already computes independently — the declaration records
    go to :func:`declarations_answer`, the ``designInput`` to
    :func:`library_answer`, and the results are merged under one ``queryId`` and
    identity. Nothing here re-implements what either domain answers.
    """
    declared = declarations_answer(
        {
            "documents": [
                {
                    "queryId": document["queryId"],
                    "identity": document["identity"],
                    "records": document["declarations"],
                }
                for document in request["documents"]
            ]
        }
    )
    library = library_answer(
        {
            "documents": [
                {
                    "queryId": document["queryId"],
                    "identity": document["identity"],
                    "designInput": document["designInput"],
                }
                for document in request["documents"]
            ]
        }
    )
    return {
        "schema": "boardwise.canonical-model/1",
        "domain": boardjson.DOMAIN,
        "results": [
            {
                "queryId": one["queryId"],
                "identity": one["identity"],
                "declarations": one["declarations"],
                "library": two["library"],
                "design": two["design"],
            }
            for one, two in zip(declared["results"], library["results"])
        ],
    }


def _responding(*, calls=None, mutate=None, raw=None):
    """A ``process`` stand-in: record the call, then answer **both** domains."""

    def run(argv, payload, timeout):
        request = json.loads(payload.decode("utf-8"))
        domain = request.get("domain")
        if calls is not None:
            calls.append({"argv": list(argv), "request": request, "payload": payload})
        if raw is not None:
            return subprocess.CompletedProcess(argv, 0, raw, b"")
        if domain == "pcb-declarations":
            answer = declarations_answer(request)
        elif domain == libraryjson.DOMAIN:
            answer = library_answer(request)
        elif domain == boardjson.DOMAIN:
            answer = board_answer(request)
        else:
            raise AssertionError(
                f"this batch must not ask a {domain!r} domain; 621D4 is one "
                "pcb-design process per board, never declarations + library + "
                "connectivity"
            )
        if mutate is not None and domain in (libraryjson.DOMAIN, boardjson.DOMAIN):
            mutate(answer)
        return subprocess.CompletedProcess(
            argv, 0, json.dumps(answer, ensure_ascii=False).encode("utf-8"), b""
        )

    return run


def _boom(*_args, **_kwargs):  # pragma: no cover - it must never run
    raise AssertionError("this batch must not start a process")


@pytest.fixture
def require(monkeypatch):
    """``require`` mode with a stubbed process; yields the recorded calls.

    621D5: the stub answers the canonical domains only, so it pins the canonical
    transport by hand — ``raw_stream`` answers ``None`` and every source, real
    fixture or not, is asked under ``pcb-design``. The raw-line transport has its
    own file and its own stub; the two are never mixed here.
    """
    calls: list[dict] = []
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(calls=calls))
    monkeypatch.setattr(Epro2Source, "raw_stream", lambda self, document: None)
    return calls


@pytest.fixture
def stub(monkeypatch):
    """A stubbed process with **no** mode set — for the adapter's own tests.

    621D5's transport is pinned to the canonical records, as in :func:`require`.
    """
    calls: list[dict] = []
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(calls=calls))
    monkeypatch.setattr(Epro2Source, "raw_stream", lambda self, document: None)
    return calls


def _design_calls(calls):
    """D4's own domain — what a **direct** :func:`libraryjson.build` asks."""
    return [call for call in calls if call["request"].get("domain") == libraryjson.DOMAIN]


def _board_calls(calls):
    """621D6's ``pcb-board`` — what production writes (build and library APIs).

    ``build_design_model`` and ``device_metas`` / ``footprint_titles`` /
    ``symbol_pin_names`` ask this one domain instead of ``pcb-declarations`` +
    ``pcb-design``; the direct D4 API keeps asking ``pcb-design``.
    """
    return [call for call in calls if call["request"].get("domain") == boardjson.DOMAIN]


# --------------------------------------------------------------------------
# a synthetic source: raw library documents, with or without a board
# --------------------------------------------------------------------------


def _source(text: str) -> Epro2Source:
    stats = ParseStats(source="<synthetic>")
    return Epro2Source(
        source="<synthetic>",
        stats=stats,
        documents=split_documents(text, stats),
        project_meta={"title": "synthetic"},
    )


def _at(key: str, value: object, parent: str, *, record_id: str) -> str:
    return _record(
        {"type": "ATTR", "id": record_id},
        {"parentId": parent, "key": key, "value": value},
    )


_DEFAULT_ATTRIBUTES = {"Value": "10k", "Symbol": "sym1"}


def _library_stream(
    *,
    device_title: str = "10k",
    device_attributes: object = _DEFAULT_ATTRIBUTES,
    footprint_title: str = "R0805",
    second_device_title: str | None = None,
    empty_body_record: bool = False,
) -> str:
    """Only the three library document types — no PCB document at all."""
    lines = [
        _head("DEVICE", "dev1", "1.0.0"),
        _record(
            {"type": "META", "id": "META"},
            {
                "title": device_title,
                "attributes": device_attributes,
            },
        ),
    ]
    if second_device_title is not None:
        # last-META wins: same document, a later META replaces the earlier one
        lines.append(
            _record({"type": "META", "id": "META"}, {"title": second_device_title})
        )
    if empty_body_record:
        lines.append(_record({"type": "ATTR", "id": "empty"}, None))
    lines.extend(
        [
            _head("FOOTPRINT", "fp1", "1.0.0"),
            _record({"type": "META", "id": "META"}, {"title": footprint_title}),
            _head("SYMBOL", "sym1", "1.0.0"),
            _record({"type": "PIN", "id": "pin-1"}, {"zIndex": 1}),
            _at("Pin Number", "1", "pin-1", record_id="attr-n1"),
            _at("Pin Name", "A", "pin-1", record_id="attr-n2"),
        ]
    )
    return "\n".join(lines) + "\n"


def _board_stream(*, uuid: str = "pcb-uuid", title: str = "PCB1") -> str:
    """One board document plus the library documents its placement joins to."""
    lines = [
        _head("PCB", uuid, "4.1.60"),
        _record({"type": "META", "id": "META"}, {"title": title, "docType": 3}),
        _record(
            {"type": "COMPONENT", "id": "c1"},
            {"partId": "c1", "x": 10.0, "y": 20.0, "rotation": 0, "zIndex": 1},
        ),
        _at("Designator", "R1", "c1", record_id=f"attr-{uuid}-d"),
        _at("Footprint", "fp1", "c1", record_id=f"attr-{uuid}-f"),
        _at("Device", "dev1", "c1", record_id=f"attr-{uuid}-dev"),
        _record(
            {"type": "PAD_NET", "id": "pn-1"},
            {
                "componentId": "c1",
                "padNum": "1",
                "padId": "pad-1",
                "padNet": "GND",
            },
        ),
    ]
    return "\n".join(lines + [_library_stream()]) + "\n"


# --------------------------------------------------------------------------
# 1. `off` starts no process: the library APIs and the build
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(BOARDS))
def test_off_keeps_the_frozen_library_and_starts_no_process(monkeypatch, name):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    source = load_epro2_source(BOARDS[name])
    devices = device_metas(source)
    footprints = footprint_titles(source)
    symbols = symbol_pin_names(source)
    anchor = LIBRARY_ANCHORS[name]
    assert len(devices) == anchor["devices"]
    assert len(footprints) == anchor["footprints"]
    assert len(symbols) == anchor["symbols"]
    assert sum(len(table) for table in symbols.values()) == anchor["names"]
    assert library_hash(devices, footprints, symbols) == anchor["hash"]


def test_off_build_keeps_the_model_and_starts_no_process(monkeypatch):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    model = build_design_model(load_epro2_source(ROBOT))
    assert _digest(asdict(model)) == MODEL_ANCHORS["ROBOT"]["model"]


# --------------------------------------------------------------------------
# 2. the request document: closed, source order, no Python library tables
# --------------------------------------------------------------------------


def test_the_request_is_one_closed_document_in_source_order(stub):
    source = _source(
        _library_stream(device_title="", second_device_title="10k", empty_body_record=True)
    )
    library = libraryjson.build(
        Identity("s.epro2", "pcb1", None, "4.1.94"),
        _connectivity(source),
        _documents(source),
    )
    (call,) = stub
    assert call["argv"][1] == "model"
    request = call["request"]
    assert set(request) == {"schema", "domain", "documents"}
    assert request["schema"] == "boardwise.canonical-model-input/1"
    assert request["domain"] == "pcb-design"
    (document,) = request["documents"]
    assert set(document) == {"queryId", "identity", "designInput"}
    assert document["queryId"] == "pcb0"
    assert document["identity"] == {
        "source": "s.epro2",
        "boardUuid": "pcb1",
        "title": None,
        "editVersion": "4.1.94",
    }
    design_input = document["designInput"]
    # no Python library table travels: the library is read from the documents
    assert set(design_input) == {
        "project",
        "placements",
        "pads",
        "padNets",
        "libraryDocuments",
    }
    # source.documents order, one walk: DEVICE, FOOTPRINT, SYMBOL
    assert [row["docType"] for row in design_input["libraryDocuments"]] == [
        "DEVICE",
        "FOOTPRINT",
        "SYMBOL",
    ]
    assert [row["uuid"] for row in design_input["libraryDocuments"]] == [
        "dev1",
        "fp1",
        "sym1",
    ]
    for row in design_input["libraryDocuments"]:
        assert set(row) == {"docType", "uuid", "records"}
        for record in row["records"]:
            assert set(record) == {"type", "id", "body"}
            assert record["type"] != "DOCHEAD"
            assert record["body"] is not None
    # the empty-title META and the later META both travel: which one wins is
    # the backend's fold, not this projection's
    device_records = design_input["libraryDocuments"][0]["records"]
    assert [record["body"].get("title") for record in device_records] == ["", "10k"]
    # the empty-body record was dropped, not sent as a null
    assert all(record["body"] for record in device_records + design_input["libraryDocuments"][2]["records"][:1])

    # the answer's library is the canonical shape, and the board came with it
    assert library.devices["dev1"].title == "10k"
    assert library.footprints["fp1"] == "R0805"
    assert library.symbols["sym1"] == {"1": "A"}


def test_the_batch_is_refused_whole_over_the_work_item_limit(monkeypatch):
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(libraryjson, "MAX_WORK_ITEMS", 4)
    source = _source(_library_stream())
    with pytest.raises(libraryjson.LibraryContractError, match="work items"):
        libraryjson.build(
            Identity("s", "u"), _connectivity(source), _documents(source)
        )


def test_an_empty_batch_starts_no_process(monkeypatch):
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    assert libraryjson.connect([]) == []


def test_a_document_head_is_not_a_record_of_a_document(stub):
    with pytest.raises(libraryjson.LibraryContractError, match="DOCHEAD"):
        libraryjson.query(
            "pcb0",
            Identity("s", "u"),
            designjson.Connectivity(project={}),
            [
                libraryjson.LibraryDocument(
                    doc_type="DEVICE",
                    uuid="dev1",
                    records=(
                        libraryjson.Record(type="DOCHEAD", id=None, body={}),
                    ),
                )
            ],
        )


@pytest.mark.parametrize(
    "doc_type, uuid, table, expected",
    [
        # a document that states no uuid is relayed as null and the backend
        # skips it — every one of the three types, not only SYMBOL
        ("DEVICE", None, "devices", {}),
        ("FOOTPRINT", None, "footprints", {}),
        ("SYMBOL", None, "symbols", {}),
        # an empty string is a legal DEVICE/FOOTPRINT key and travels as one
        ("DEVICE", "", "devices", {"": {"title": "x", "attributes": {}}}),
        ("FOOTPRINT", "", "footprints", {"": "x"}),
        # ...and a legal SYMBOL document whose falsy id files no table
        ("SYMBOL", "", "symbols", {}),
    ],
)
def test_a_uuid_the_source_states_null_or_empty_is_relayed(
    stub, doc_type, uuid, table, expected
):
    """§2: the projection relays ``uuid: string|null`` verbatim.

    Which documents a *missing* or empty id excludes is the **backend's**
    rule (DEVICE / FOOTPRINT skip a null id, SYMBOL skips any falsy one), so
    this is a request-shape test, not a refusal: the answer is decoded too, so
    a projection that refused here would fail on the batch rather than on the
    ``query`` call alone.
    """
    document = libraryjson.LibraryDocument(
        doc_type=doc_type,
        uuid=uuid,
        records=(libraryjson.Record(type="META", id="META", body={"title": "x"}),),
    )
    answer = libraryjson.build(Identity("s", "u"), _empty(), [document])
    actual = getattr(answer, table)
    if table == "devices":
        actual = {
            uuid: {"title": device.title, "attributes": dict(device.attributes)}
            for uuid, device in actual.items()
        }
    assert actual == expected
    # the uuid travels exactly as stated: never invented, never emptied
    (call,) = stub
    (sent,) = call["request"]["documents"][0]["designInput"]["libraryDocuments"]
    assert (sent["docType"], sent["uuid"]) == (doc_type, uuid)


def test_only_the_three_library_document_types_travel(stub):
    with pytest.raises(libraryjson.LibraryContractError, match="docType"):
        libraryjson.query(
            "pcb0",
            Identity("s", "u"),
            _empty(),
            [libraryjson.LibraryDocument(doc_type="PCB", uuid="p1")],
        )


# --------------------------------------------------------------------------
# 3. `require`: one pcb-design batch after the declarations, same board
# --------------------------------------------------------------------------


def _connectivity(source: Epro2Source, document=None):
    """This backup's D3 tables, read the way ``epro2_model`` reads them."""
    from boardwise.parsers.epro2_model import _connectivity_input  # noqa: PLC0415

    context = source.pcb_context()
    return _connectivity_input(
        PcbContext() if context is None else context, source.project_meta
    )


def _documents(source: Epro2Source):
    from boardwise.parsers.epro2_model import _library_documents  # noqa: PLC0415

    return _library_documents(source)


def _empty():
    return designjson.Connectivity(project={})


def test_require_asks_one_pcb_board_batch(require):
    """621D6: a fresh build is **one** process, not declarations + design."""
    model = build_design_model(load_epro2_source(ROBOT))
    domains = [call["request"]["domain"] for call in require]
    assert domains == ["pcb-board"]
    (document,) = _board_calls(require)[0]["request"]["documents"]
    design_input = document["designInput"]
    anchor = LIBRARY_ANCHORS["ROBOT"]
    assert len(design_input["libraryDocuments"]) == anchor["docs"]
    assert (
        sum(len(row["records"]) for row in design_input["libraryDocuments"])
        == anchor["records"]
    )
    assert len(design_input["placements"]) == 49
    assert len(design_input["pads"]) == 221
    assert len(design_input["padNets"]) == 233
    # the board comes back assembled from the answer's own library
    assert _digest(asdict(model)) == MODEL_ANCHORS["ROBOT"]["model"]


@pytest.mark.parametrize("name", sorted(BOARDS))
def test_require_reproduces_the_library_and_the_model_of_every_anchor(require, name):
    source = load_epro2_source(BOARDS[name])
    model = build_design_model(load_epro2_source(BOARDS[name]))
    assert _digest(asdict(model)) == MODEL_ANCHORS[name]["model"]
    assert len(_board_calls(require)) == 1

    devices = device_metas(source)
    footprints = footprint_titles(source)
    symbols = symbol_pin_names(source)
    anchor = LIBRARY_ANCHORS[name]
    assert (len(devices), len(footprints), len(symbols)) == (
        anchor["devices"],
        anchor["footprints"],
        anchor["symbols"],
    )
    assert library_hash(devices, footprints, symbols) == anchor["hash"]
    # three library APIs, three batches (each one asks for what it needs), and
    # never a pcb-connectivity process
    assert len(_board_calls(require)) == 4


@pytest.mark.parametrize("name", sorted(BOARDS))
def test_the_library_apis_answer_from_the_batch_not_from_python(monkeypatch, name):
    """Clearing the answer's library must empty the public table too.

    621D5: this stub answers the canonical domain only, so the transport is
    pinned by hand — ``raw_stream`` says ``None`` and the batch stays
    ``pcb-design``. The raw-line transport is another domain, tested on its own.
    """

    def mutate(answer: dict) -> None:
        answer["results"][0]["library"] = {
            "devices": {},
            "footprints": {},
            "symbols": {},
        }

    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(
        core_reviewmath, "_run_process", _responding(mutate=mutate)
    )
    monkeypatch.setattr(Epro2Source, "raw_stream", lambda self, document: None)
    source = load_epro2_source(BOARDS[name])
    # `off` reads 60/40/59 on ROBOT; the answer said none, so none is what the
    # public API may report — a Python fallback would report the documents.
    assert device_metas(source) == {}
    assert footprint_titles(source) == {}
    assert symbol_pin_names(source) == {}


def test_a_backup_with_no_pcb_document_builds_empty_and_starts_no_process(monkeypatch):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    source = load_epro2_source(NO_PCB)
    model = build_design_model(source)
    assert model.components == {}
    assert model.nets == {}
    assert model.raw == {"project": dict(source.project_meta)}


def test_the_library_survives_a_context_with_no_board(require):
    """No PCB document: the library APIs still read it, the build still doesn't."""
    source = _source(_library_stream())
    assert device_metas(source)["dev1"].title == "10k"
    assert footprint_titles(source) == {"fp1": "R0805"}
    assert symbol_pin_names(source) == {"sym1": {"1": "A"}}
    # one batch per public API, and every one of them carries the library
    assert len(_board_calls(require)) == 3
    for call in _board_calls(require):
        (document,) = call["request"]["documents"]
        assert document["identity"]["boardUuid"] == ""
        design_input = document["designInput"]
        # an empty context participates rather than dropping the library
        assert design_input["placements"] == []
        assert design_input["pads"] == []
        assert len(design_input["libraryDocuments"]) == 3
    # and the build never starts one: there is no board to assemble
    assert build_design_model(source).components == {}
    assert len(_board_calls(require)) == 3


# --------------------------------------------------------------------------
# 4. the library semantics the backend owns: the stub and the real binary agree
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "stream, devices, footprints, symbols",
    [
        # last-META wins, inside one document
        (
            _library_stream(device_title="first", second_device_title="second"),
            {"dev1": {"title": "second", "attributes": {}}},
            {"fp1": "R0805"},
            {"sym1": {"1": "A"}},
        ),
        # an empty title still occupies its key; "null" is kept verbatim
        (
            _library_stream(device_title="", footprint_title="null"),
            {"dev1": {"title": "", "attributes": {"Value": "10k", "Symbol": "sym1"}}},
            {"fp1": "null"},
            {"sym1": {"1": "A"}},
        ),
        # attributes None -> {}
        (
            _library_stream(device_attributes=None),
            {"dev1": {"title": "10k", "attributes": {}}},
            {"fp1": "R0805"},
            {"sym1": {"1": "A"}},
        ),
    ],
)
def test_the_library_is_read_from_the_raw_documents(
    require, stream, devices, footprints, symbols
):
    source = _source(stream)
    got = libraryjson.build(
        Identity("s", "u"), _connectivity(source), _documents(source)
    )
    assert {
        uuid: {"title": device.title, "attributes": dict(device.attributes)}
        for uuid, device in got.devices.items()
    } == devices
    assert dict(got.footprints) == footprints
    assert {uuid: dict(table) for uuid, table in got.symbols.items()} == symbols


def test_a_repeated_document_keeps_the_first_position_and_the_last_value(require):
    stream = (
        "\n".join(
            [
                _library_stream(device_title="first").rstrip("\n"),
                _head("DEVICE", "dev1", "1.0.0"),
                _record({"type": "META", "id": "META"}, {"title": "last"}),
            ]
        )
        + "\n"
    )
    source = _source(stream)
    got = libraryjson.build(
        Identity("s", "u"), _connectivity(source), _documents(source)
    )
    assert list(got.devices) == ["dev1"]
    assert got.devices["dev1"].title == "last"
    # both documents travel, in source order — the fold is the backend's
    (call,) = _design_calls(require)
    rows = call["request"]["documents"][0]["designInput"]["libraryDocuments"]
    assert [row["docType"] for row in rows] == ["DEVICE", "FOOTPRINT", "SYMBOL", "DEVICE"]


# --------------------------------------------------------------------------
# 5. the answer is closed: every disagreement is a named refusal
# --------------------------------------------------------------------------


def _set(path, value):
    def mutate(answer: dict) -> None:
        target = answer
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value

    return mutate


def _drop(path, key):
    def mutate(answer: dict) -> None:
        target = answer
        for step in path:
            target = target[step]
        target.pop(key)

    return mutate


def _add(path, key, value):
    def mutate(answer: dict) -> None:
        target = answer
        for step in path:
            target = target[step]
        target[key] = value

    return mutate


LIB = ("results", 0, "library")
DESIGN = ("results", 0, "design")
DEVICE = ("results", 0, "library", "devices", "dev1")


@pytest.mark.parametrize(
    "mutate, message",
    [
        (_set(("schema",), "boardwise.canonical-model/2"), "schema"),
        (_set(("domain",), "pcb-connectivity"), "domain"),
        (_set(("results", 0, "queryId"), "pcb1"), "queryId"),
        (_set(("results", 0, "identity", "boardUuid"), "another"), "identity"),
        (_drop(LIB, "symbols"), "missing"),
        (_add(LIB, "layers", {}), "unknown field"),
        (_add(DEVICE, "extra", 1), "unknown field"),
        (_set(DEVICE + ("title",), 1), "not a string"),
        (_set(DEVICE + ("attributes",), []), "not an object"),
        (_set(LIB + ("footprints", "fp1"), 1), "not a string"),
        (_set(LIB + ("symbols", "sym1", "1"), 1), "not a string"),
        (_add(("results", 0), "library2", {}), "unknown field"),
        (_set(DESIGN + ("raw", "project"), {"title": "other"}), "project"),
        (_set(DESIGN + ("duplicateDesignators",), ["R1"]), "duplicateDesignators"),
        (_set(DESIGN + ("unprovenNets",), {"VCC": []}), "unprovenNets"),
        (_set(DESIGN + ("pinWires",), {"pins": {}}), "pinWires"),
        (_drop(DESIGN, "nets"), "missing"),
        (_set(DESIGN + ("nets",), [{"name": "", "pins": []}]), "empty"),
    ],
)
def test_a_bad_answer_is_refused_and_never_falls_back(monkeypatch, mutate, message):
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(mutate=mutate))
    # one board with its library: the mutations below need a device, a
    # footprint, a symbol pin, a component and a net to be there to break
    source = _source(_board_stream())
    with pytest.raises(libraryjson.LibraryContractError, match=message):
        libraryjson.build(
            Identity("s", "u"), _connectivity(source), _documents(source)
        )


def test_a_result_count_that_disagrees_with_the_batch_is_refused(monkeypatch):
    def mutate(answer: dict) -> None:
        answer["results"].append(dict(answer["results"][0]))

    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(mutate=mutate))
    source = _source(_library_stream())
    with pytest.raises(libraryjson.LibraryContractError, match="result"):
        libraryjson.build(
            Identity("s", "u"), _connectivity(source), _documents(source)
        )


def test_a_missing_binary_is_a_named_refusal_and_never_python(monkeypatch, tmp_path):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setenv(
        core_reviewmath.BINARY_ENV, str(tmp_path / "no-such-boardwise-cli.exe")
    )
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    with pytest.raises(core_reviewmath.ReviewMathBackendError, match="no binary"):
        build_design_model(load_epro2_source(ROBOT))
    with pytest.raises(core_reviewmath.ReviewMathBackendError, match="no binary"):
        device_metas(load_epro2_source(ROBOT))


# --------------------------------------------------------------------------
# 6. the two consumers and the V4 seam
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(BOARDS))
def test_the_two_consumers_see_the_same_board_in_off(monkeypatch, name):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    model = build_design_model(load_epro2_source(BOARDS[name]))
    assert _digest([asdict(finding) for finding in run_review(model)]) == (
        MODEL_ANCHORS[name]["findings"]
    )
    architecture = generate_architecture(model)
    assert len(architecture.section["slots"]) == MODEL_ANCHORS[name]["slots"]
    assert _digest(
        {
            "markdown": architecture.markdown,
            "section": architecture.section,
            "intent_markdown": architecture.intent_markdown,
        }
    ) == MODEL_ANCHORS[name]["architecture"]


def test_a_synthetic_eprj3_board_reads_its_own_library(tmp_path, require):
    root = _write_project(
        tmp_path / "single",
        pcb={"pcb/PCB1.epcb2": _board_stream(uuid="a")},
    )
    model = build_design_model(load_eprj3_pcb_source(root))
    assert list(model.components) == ["R1"]
    component = model.components["R1"]
    assert (component.value, component.footprint) == ("10k", "R0805")
    assert [(pin.number, pin.name, pin.net) for pin in component.pins] == [
        ("1", "A", "GND")
    ]
    (document,) = _board_calls(require)[0]["request"]["documents"]
    assert document["identity"]["boardUuid"] == "a"


def test_two_synthetic_boards_are_two_batches_with_their_own_copies(tmp_path, require):
    """Two boards, two batches. Each ``.epcb2`` file carries a library copy, so
    a batch for either board travels with **both** copies from the project's
    documents (the loader hands out one document list per project) — which is
    what "last-document wins" inside one batch is for. The two copies agree
    here; a diverging pair is 038P1's refusal, still tested where it was
    written."""
    root = _write_project(
        tmp_path / "proj",
        pcb={
            "pcb/PCB1.epcb2": _board_stream(uuid="a", title="PCB1"),
            "pcb/boards/PCB2.epcb2": _board_stream(uuid="b", title="PCB2"),
        },
    )
    source = load_eprj3_pcb_source(root)
    documents = source.documents_of_type(PCB_DOC_TYPE)
    assert len(documents) == 2
    models = [build_design_model(source, document) for document in documents]
    calls = _board_calls(require)
    assert len(calls) == 2
    identities = sorted(
        call["request"]["documents"][0]["identity"]["boardUuid"] for call in calls
    )
    assert identities == ["a", "b"]
    by_uuid = {document.uuid: model for document, model in zip(documents, models)}
    assert list(by_uuid["a"].nets) == ["GND"]
    assert list(by_uuid["b"].nets) == ["GND"]
    # the library travels with each batch — one copy per board file — and the
    # two boards are never merged into one document
    for call in calls:
        rows = call["request"]["documents"][0]["designInput"]["libraryDocuments"]
        assert Counter(row["docType"] for row in rows) == {
            "DEVICE": 2,
            "FOOTPRINT": 2,
            "SYMBOL": 2,
        }


# --------------------------------------------------------------------------
# 7. the real binary: library, model and both consumers, off == require
# --------------------------------------------------------------------------


@requires_rust
@pytest.mark.parametrize("name", sorted(BOARDS))
def test_real_require_reproduces_the_library_model_and_both_consumers(
    monkeypatch, name
):
    source = load_epro2_source(BOARDS[name])
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    off = build_design_model(source)
    off_library = (
        device_metas(load_epro2_source(BOARDS[name])),
        footprint_titles(load_epro2_source(BOARDS[name])),
        symbol_pin_names(load_epro2_source(BOARDS[name])),
    )

    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    required = build_design_model(load_epro2_source(BOARDS[name]))
    required_library = (
        device_metas(load_epro2_source(BOARDS[name])),
        footprint_titles(load_epro2_source(BOARDS[name])),
        symbol_pin_names(load_epro2_source(BOARDS[name])),
    )

    # the library is compared field for field, not only by hash
    assert required_library == off_library
    devices, footprints, symbols = required_library
    assert library_hash(devices, footprints, symbols) == LIBRARY_ANCHORS[name]["hash"]

    assert required == off
    assert _digest(asdict(required)) == MODEL_ANCHORS[name]["model"]
    findings = run_review(required)
    assert len(findings) == MODEL_ANCHORS[name]["findings_count"]
    architecture = generate_architecture(required)
    assert len(architecture.section["slots"]) == MODEL_ANCHORS[name]["slots"]
    assert _digest(
        {
            "markdown": architecture.markdown,
            "section": architecture.section,
            "intent_markdown": architecture.intent_markdown,
        }
    ) == MODEL_ANCHORS[name]["architecture"]


@requires_rust
def test_real_require_keeps_two_synthetic_boards_apart(tmp_path, monkeypatch):
    root = _write_project(
        tmp_path / "proj",
        pcb={
            "pcb/PCB1.epcb2": _board_stream(uuid="a", title="PCB1"),
            "pcb/boards/PCB2.epcb2": _board_stream(uuid="b", title="PCB2"),
        },
    )
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    source = load_eprj3_pcb_source(root)
    documents = source.documents_of_type(PCB_DOC_TYPE)
    off = [build_design_model(source, document) for document in documents]
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    required = [
        build_design_model(source, document)
        for document in source.documents_of_type(PCB_DOC_TYPE)
    ]
    assert required == off
    by_uuid = {document.uuid: model for document, model in zip(documents, required)}
    assert list(by_uuid["a"].nets) == ["GND"]
    assert list(by_uuid["b"].nets) == ["GND"]


@requires_rust
def test_real_require_keeps_the_library_of_a_backup_with_no_board(monkeypatch):
    """The fixture carries a library and no PCB document: ``off`` reads it, so
    ``require`` must too — and the build still answers the empty model."""
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    source = load_epro2_source(NO_PCB)
    off = (device_metas(source), footprint_titles(source), symbol_pin_names(source))
    assert off[0] and off[1] and off[2]

    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    fresh = load_epro2_source(NO_PCB)
    required = (
        device_metas(fresh),
        footprint_titles(fresh),
        symbol_pin_names(fresh),
    )
    assert required == off
    assert build_design_model(load_epro2_source(NO_PCB)).components == {}
