"""621D3 — the canonical PCB connectivity model behind its two real consumers.

What this file pins, in the task book's order:

* **the request document** (§2) — root, document, identity and ``connectivity``
  are closed; placements / pads / padNets travel in the order the ``PcbContext``
  produced them, the three library tables travel as read, and ``project`` is the
  caller's own object;
* **the process count** (§4) — one connectivity batch per PCB document, **zero**
  in ``off``, **zero** for an empty batch, **zero** for a backup with no PCB
  document, and **zero** when the work-item limit is exceeded;
* **the assembled board** (§3) — the designator fold («首次位置、最后组件»), the
  duplicate-pin net fill, the natural pin order, the unnamed pin, the isolated
  pad, a library that is not there, and ``props`` / ``value`` / ``footprint``
  built in the documented order;
* **the answer document** (§3) — schema, domain, ``queryId`` order, identity,
  the eight closed design fields, every row's closed field set, the empty
  provenance and ``pinWires: null``; a filled-in provenance field, a rewritten
  ``project``, a non-null ``role``, an extra field or a wrong type is a **named
  refusal**, never a Python fallback;
* **the two consumers** (§1, §5) — ROBOT, LLC and the second public board keep
  their complete model, their ``run_review`` findings and their architecture,
  and ``require`` reproduces all three through the **real binary**;
* **the V4 seam** (§6) — a synthetic ``.eprj3`` folder with one and with two
  boards: each board is its own batch under its own identity and the two
  identities never cross.

The stub answers **both** domains of ``boardwise-cli model`` — D2's
``pcb-declarations`` and this batch's ``pcb-connectivity`` — because ``require``
walks the PCB document through D2 first; a stub that answered one domain would
make every connectivity test pass by never reaching it.

Nothing here widens an existing test: the multi-board and diverging-library
refusals stay where 038P / 038P1 wrote them, and the ``off`` path keeps its own
hash anchors.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
import subprocess

import pytest

from boardwise.core import boardjson, designjson, libraryjson
from boardwise.core import reviewmath as core_reviewmath
from boardwise.core.architecture import generate_architecture
from boardwise.core.model import Component, DesignModel, Net, Pin
from boardwise.core.modeljson import Identity
from boardwise.engines.review import run_review
from boardwise.parsers.epro2_model import build_design_model
from boardwise.parsers.eprj3 import load_eprj3_pcb_source
from boardwise.parsers.epru import PCB_DOC_TYPE, Epro2Source, load_epro2_source

from test_038f4_eprj3_pcb_source import _head, _record, _write_project  # noqa: E402
from test_621d4_pcb_design_library import (  # noqa: E402
    board_answer,
    library_answer,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
ROBOT = FIXTURES / "ProPrj_ROBOT ctrl FOC_2026-09-16.epro2"
LLC = FIXTURES / "llc_board.epro2"
SECOND = FIXTURES / "ProPrj_毕设FOC驱动板_v1.0.0_2026-10-07.epro2"
#: A backup saved before layout: no PCB document at all.
NO_PCB = FIXTURES / "ch340_golden.epro2"

#: §5's frozen table. ``model``, ``findings`` and ``architecture`` are §5's own
#: numbers, reproduced here through §5's canonicalisation: model and findings
#: over ``dataclasses.asdict``; architecture over the three products
#: ``{"markdown", "section", "intent_markdown"}`` — sorted keys, compact UTF-8,
#: ``allow_nan=False``, the envelope excluded. The slot counts (152 / 0 / 268)
#: are asserted beside the digest, so a number that moved is named twice.
ROBOT_ANCHOR = {
    "model": "be8e59fde708643bd85af1d692fb408aa00f2ce2637fafe9b07a8b879372bdf4",
    "findings": "ab0d2f752c12283e1bee1ffe3441b7f8e4a87eb0817defc2fec2a01c1a6efede",
    "findings_count": 9,
    "slots": 152,
    "architecture": "cda57154a5da4dc1eed0c1d7b9f7b87c694f1ce9f7781c5f8418d416b7996114",
}
LLC_ANCHOR = {
    "model": "915d6a168f52919d98ecb2bbb4a179e1d275f9c7b2c34adfca61ee549918898e",
    "findings": "4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945",
    "findings_count": 0,
    "slots": 0,
    "architecture": "f0f0ab1616e5db0bdffc170de9e2b0463d329bbbc20ee4f0106c61dd1e7eb8e1",
}
SECOND_ANCHOR = {
    "model": "ba1f81d41d87e079b3aeedcf6ea90d85789db1020d079b2ac3dbc5b5e94935f9",
    "findings": "37b14dd28e6dc9499881a8814b80cdd55e05bf5fa5389c9f3465d10739d6ad70",
    "findings_count": 55,
    "slots": 268,
    "architecture": "225e2a925a0feef60a78249a75270462a885afeea0d726503885e1f83a807985",
}
ANCHORS = {"ROBOT": ROBOT_ANCHOR, "LLC": LLC_ANCHOR, "SECOND": SECOND_ANCHOR}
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


def model_hash(model: DesignModel) -> str:
    """§5's model hash: ``dataclasses.asdict`` of the whole model."""
    return _digest(asdict(model))


def findings_hash(findings) -> str:
    return _digest([asdict(finding) for finding in findings])


def architecture_hash(result) -> str:
    return _digest(
        {
            "markdown": result.markdown,
            "section": result.section,
            "intent_markdown": result.intent_markdown,
        }
    )


def _rust_binary() -> Path | None:
    for candidate in core_reviewmath.binary_candidates({}):
        if candidate.is_file():
            return candidate
    return None


RUST = _rust_binary()
#: The **only** skip condition: no binary at all. A binary that is there but
#: predates this batch (no ``pcb-connectivity`` domain) must fail these tests —
#: a stale build is a red, not a skip.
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
    """D2's answer for ``request`` — the declarations this walk also asks for."""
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


def connectivity_answer(request: dict) -> dict:
    """The connectivity answer for ``request``, computed independently here.

    This is the test's own reading of §3 — the props join, ``_group_pins``, the
    natural pin order, the designator fold and the reverse-built net list — and
    not a call into the production adapter: the stub has to be able to disagree
    with the adapter, which is exactly what makes the negative controls below
    worth anything.
    """
    results = []
    for document in request["documents"]:
        connectivity = document["connectivity"]
        project = connectivity["project"]
        placements = connectivity["placements"]
        devices = connectivity["devices"]
        footprints = connectivity["footprints"]
        symbols = connectivity["symbols"]

        # placement id -> {pin number: name}, joined placement -> DEVICE ->
        # DEVICE["Symbol"] -> SYMBOL. A missing link contributes nothing.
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

        for pad in connectivity["pads"]:
            if pad["componentId"]:
                add(pad["componentId"], pad["pinNumber"] or "", pad["net"])
        for pad in connectivity["padNets"]:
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

        # the fold is the **producer's** (§3): a repeated designator keeps the
        # first position and the last component, and the answer carries the
        # folded rows — nets are reverse-built from those, in pin order.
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

        results.append(
            {
                "queryId": document["queryId"],
                "identity": document["identity"],
                "design": {
                    "components": list(folded.values()),
                    "nets": list(nets.values()),
                    "raw": {"project": project},
                    "duplicateDesignators": [],
                    "crossPageDesignators": {},
                    "unprovenNets": {},
                    "unprovenReasons": {},
                    "pinWires": None,
                },
            }
        )
    return {
        "schema": "boardwise.canonical-model/1",
        "domain": "pcb-connectivity",
        "results": results,
    }


def _responding(*, calls=None, mutate=None, raw=None):
    """A ``process`` stand-in: record the call, then answer every domain.

    D2's ``pcb-declarations`` and D3's ``pcb-connectivity`` are answered here;
    so is 621D4's ``pcb-design``, because ``require`` now asks *that* domain
    and answers the board from the library it reads out of the raw records —
    :func:`test_621d4_pcb_design_library.library_answer` is that reading, and
    reusing it keeps one stub reading instead of two that could disagree.
    """

    def run(argv, payload, timeout):
        request = json.loads(payload.decode("utf-8"))
        domain = request.get("domain")
        if calls is not None:
            calls.append({"argv": list(argv), "request": request, "payload": payload})
        if raw is not None:
            return subprocess.CompletedProcess(argv, 0, raw, b"")
        if domain == designjson.DOMAIN:
            answer = connectivity_answer(request)
        elif domain == libraryjson.DOMAIN:
            answer = library_answer(request)
        elif domain == "pcb-declarations":
            answer = declarations_answer(request)
        elif domain == boardjson.DOMAIN:
            # 621D6: production asks declarations + designInput in one domain;
            # the test composes the same two answers it already writes out.
            answer = board_answer(request)
        else:  # pragma: no cover - a new domain is a change this stub must see
            raise AssertionError(f"the stub answers no {domain!r} domain")
        if mutate is not None and domain in (
            designjson.DOMAIN,
            libraryjson.DOMAIN,
            boardjson.DOMAIN,
        ):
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

    621D5: D3/D4's stub answers the canonical domains only, so it pins the
    canonical transport by hand — ``raw_stream`` returns ``None`` and every
    source, real fixture or not, goes through ``pcb-design``. The raw-line
    transport has its own file and its own stub; the two are never mixed here.
    """
    calls: list[dict] = []
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(calls=calls))
    monkeypatch.setattr(Epro2Source, "raw_stream", lambda self, document: None)
    return calls


@pytest.fixture
def stub(monkeypatch):
    """A stubbed process with **no** mode set — for the adapter's own tests.

    ``designjson.connect`` is the batch, not the mode: the caller
    (``build_design_model``) decides whether it runs at all, so these tests call
    it directly and only need the process answered. 621D5's transport is pinned
    to the canonical records, as in :func:`require`.
    """
    calls: list[dict] = []
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(calls=calls))
    monkeypatch.setattr(Epro2Source, "raw_stream", lambda self, document: None)
    return calls


def _connectivity_calls(calls):
    return [call for call in calls if call["request"].get("domain") == designjson.DOMAIN]


def _design_calls(calls):
    """D4's ``pcb-design`` batches — what a **direct** library API asks.

    ``_connectivity_calls`` above still names D3's own ``designjson.connect``
    batches, and the direct unit tests keep asking that domain: the D3 contract
    is still there.
    """
    return [call for call in calls if call["request"].get("domain") == libraryjson.DOMAIN]


def _board_calls(calls):
    """621D6's ``pcb-board`` — what ``require``'s production path asks now.

    One batch per PCB document carries D2's declaration records and D3/D4's
    ``designInput``, so the old ``["pcb-declarations", "pcb-design"]`` pair is
    one domain and one process.
    """
    return [call for call in calls if call["request"].get("domain") == boardjson.DOMAIN]


# --------------------------------------------------------------------------
# a synthetic board with library records, built the 038F4 way
# --------------------------------------------------------------------------


def _at(uuid: str, key: str, value: object, parent: str) -> str:
    return _record(
        {"type": "ATTR", "id": f"attr-{uuid}-{key}"},
        {"parentId": parent, "key": key, "value": value},
    )


def _pad_net(component: str, pin: str, net: str | None, pad: str | None = None) -> str:
    return _record(
        {"type": "PAD_NET", "id": f"pn-{component}-{pin}"},
        {
            "componentId": component,
            "padNum": pin,
            "padId": f"pad-{component}-{pin}" if pad is None else pad,
            "padNet": net,
        },
    )


def _board_stream(
    *,
    uuid: str = "pcb-uuid",
    version: str | None = "4.1.60",
    title: str = "PCB1",
    pad_nets: tuple[tuple[str, str, str | None], ...] = (("c1", "1", "GND"),),
) -> str:
    """One board document plus the library documents its placement joins to.

    The library is one DEVICE (title + ``Symbol``), one FOOTPRINT (title) and
    one SYMBOL naming pin 1 — enough for the `placement -> DEVICE ->
    DEVICE["Symbol"] -> SYMBOL` join to fill a pin name, and for the footprint
    and value columns to be read. Pads come from ``PAD_NET`` records only (no
    FOOTPRINT pad template), which is what 「pin 无 pad」 looks like.
    """
    lines = [
        _head("PCB", uuid, version),
        _record({"type": "META", "id": "META"}, {"title": title, "docType": 3}),
        _record(
            {"type": "COMPONENT", "id": "c1"},
            {"partId": "c1", "x": 10.0, "y": 20.0, "rotation": 0, "zIndex": 1},
        ),
        _at(uuid, "Designator", "R1", "c1"),
        _at(uuid, "Footprint", f"fp-{uuid}", "c1"),
        _at(uuid, "Device", f"dev-{uuid}", "c1"),
    ]
    for component, pin, net in pad_nets:
        lines.append(_pad_net(component, pin, net))
    lines.extend(
        [
            _head("DEVICE", f"dev-{uuid}", "1.0.0"),
            _record(
                {"type": "META", "id": "META"},
                {
                    "title": "10k",
                    "attributes": {"Value": "10k", "Symbol": f"sym-{uuid}"},
                },
            ),
            _head("FOOTPRINT", f"fp-{uuid}", "1.0.0"),
            _record({"type": "META", "id": "META"}, {"title": "R0805"}),
            _head("SYMBOL", f"sym-{uuid}", "1.0.0"),
            _record({"type": "PIN", "id": "pin-1"}, {"zIndex": 1}),
            _at(uuid, "Pin Number", "1", "pin-1"),
            _at(uuid, "Pin Name", "A", "pin-1"),
        ]
    )
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------
# 1. `off` starts no process and keeps the Python assembly
# --------------------------------------------------------------------------


def test_off_starts_no_process_and_keeps_its_hash(monkeypatch):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    model = build_design_model(load_epro2_source(ROBOT))
    assert model_hash(model) == ROBOT_ANCHOR["model"]


def test_a_backup_with_no_pcb_document_stays_empty_and_starts_no_process(monkeypatch):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    source = load_epro2_source(NO_PCB)
    model = build_design_model(source)
    # the historic empty model, plus the project it was able to read — and the
    # two `_boom` holes above prove no process was started to say so
    assert model.components == {}
    assert model.nets == {}
    assert model.raw == {"project": dict(source.project_meta)}


def test_an_empty_batch_starts_no_process(monkeypatch):
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    assert designjson.connect([]) == []


def test_too_many_work_items_are_refused_before_any_process(monkeypatch):
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(designjson, "MAX_WORK_ITEMS", 4)
    connectivity = designjson.Connectivity(
        project={"title": "public"},
        placements=(
            designjson.Placement("c1", "R1", None, "", {}),
            designjson.Placement("c2", "R2", None, "", {}),
        ),
        pads=(designjson.Pad("c1", "1", "GND"),),
        pad_nets=(designjson.Pad("c1", "2", None),),
        symbols={"sym": {"1": "A"}},
    )
    with pytest.raises(designjson.DesignContractError, match="work items"):
        designjson.connect(
            [
                designjson.query(
                    "pcb0",
                    Identity(source="s", board_uuid="u"),
                    connectivity,
                )
            ]
        )


# --------------------------------------------------------------------------
# 2. the request document: closed, in the context's own order
# --------------------------------------------------------------------------


def test_the_batch_is_one_closed_document_in_context_order(monkeypatch):
    calls: list[dict] = []
    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(calls=calls))
    connectivity = designjson.Connectivity(
        project={"title": "public", "path": "E:/LC Project/x.eprj3"},
        placements=(
            designjson.Placement(
                id="c1",
                designator=None,
                footprint="fp1",
                device_id="dev1",
                attrs={"Channel ID": "R1", "Origin Footprint": "R0603"},
            ),
            designjson.Placement("c2", "R2", None, "", {"Value": "1k"}),
        ),
        pads=(designjson.Pad("c1", "2", None), designjson.Pad("", "9", "GND")),
        pad_nets=(designjson.Pad("c1", "1", "GND"), designjson.Pad("c1", "2", "VCC")),
        devices={
            "dev1": designjson.Device(
                title="10k", attributes={"Value": "10k", "Symbol": "sym1"}
            )
        },
        footprints={"fp1": "R0805"},
        symbols={"sym1": {"1": "A", "2": "B"}},
    )
    (model,) = designjson.connect(
        [designjson.query("pcb0", Identity("s.epro2", "pcb1", None, "4.1.94"), connectivity)]
    )

    assert len(calls) == 1
    assert calls[0]["argv"][1] == "model"
    request = calls[0]["request"]
    assert set(request) == {"schema", "domain", "documents"}
    assert request["schema"] == "boardwise.canonical-model-input/1"
    assert request["domain"] == "pcb-connectivity"
    (document,) = request["documents"]
    assert set(document) == {"queryId", "identity", "connectivity"}
    assert document["queryId"] == "pcb0"
    assert document["identity"] == {
        "source": "s.epro2",
        "boardUuid": "pcb1",
        "title": None,
        "editVersion": "4.1.94",
    }
    connectivity_json = document["connectivity"]
    assert set(connectivity_json) == {
        "project",
        "placements",
        "pads",
        "padNets",
        "devices",
        "footprints",
        "symbols",
    }
    # the project travels as the caller's own object, verbatim
    assert connectivity_json["project"] == {
        "title": "public",
        "path": "E:/LC Project/x.eprj3",
    }
    assert [row["id"] for row in connectivity_json["placements"]] == ["c1", "c2"]
    assert set(connectivity_json["placements"][0]) == {
        "id",
        "designator",
        "footprint",
        "deviceId",
        "attrs",
    }
    # attrs is the original object: the business key this domain never reads is
    # still there
    assert connectivity_json["placements"][0]["attrs"] == {
        "Channel ID": "R1",
        "Origin Footprint": "R0603",
    }
    # pads and padNets keep their own order and are never merged
    assert connectivity_json["pads"] == [
        {"componentId": "c1", "pinNumber": "2", "net": None},
        {"componentId": "", "pinNumber": "9", "net": "GND"},
    ]
    assert connectivity_json["padNets"] == [
        {"componentId": "c1", "pinNumber": "1", "net": "GND"},
        {"componentId": "c1", "pinNumber": "2", "net": "VCC"},
    ]
    assert connectivity_json["devices"] == {
        "dev1": {"title": "10k", "attributes": {"Value": "10k", "Symbol": "sym1"}}
    }
    assert connectivity_json["footprints"] == {"fp1": "R0805"}
    assert connectivity_json["symbols"] == {"sym1": {"1": "A", "2": "B"}}

    # and the answer rebuilds the model: designator falls back to the id,
    # the duplicate pin only fills a missing net, names come from the join
    assert model.components["c1"].designator == "c1"
    assert [(pin.number, pin.name, pin.net) for pin in model.components["c1"].pins] == [
        ("1", "A", "GND"),
        ("2", "B", "VCC"),
    ]
    assert list(model.nets) == ["GND", "VCC"]
    assert model.nets["GND"].pins == [("c1", "1")]
    # an isolated pad names no placement, so it makes no component and no net
    assert "9" not in model.nets


# --------------------------------------------------------------------------
# 3. the assembled board: the old loop's five load-bearing rules
# --------------------------------------------------------------------------


def _design(stub, *, placements, pads=(), pad_nets=(), devices=None, footprints=None,
            symbols=None, project=None):
    connectivity = designjson.Connectivity(
        project=project or {"title": "public"},
        placements=placements,
        pads=tuple(pads),
        pad_nets=tuple(pad_nets),
        devices=devices or {},
        footprints=footprints or {},
        symbols=symbols or {},
    )
    (model,) = designjson.connect(
        [designjson.query("pcb0", Identity("s", "u"), connectivity)]
    )
    return model


def test_a_repeated_designator_keeps_its_first_position_and_last_component(stub):
    model = _design(
        stub,
        placements=(
            designjson.Placement("c1", "R1", None, "", {"Value": "1k"}),
            designjson.Placement("c2", "R2", None, "", {"Value": "2k"}),
            designjson.Placement("c3", "R1", None, "", {"Value": "3k"}),
        )
    )
    assert list(model.components) == ["R1", "R2"]
    assert model.components["R1"].uid == "c3"
    assert model.components["R1"].props["Value"] == "3k"
    # 「不借迁移新增告警」: the duplicate is still not reported as a warning
    assert model.duplicate_designators == []


def test_a_second_sighting_of_a_pin_only_fills_a_missing_net(stub):
    model = _design(
        stub,
        placements=(designjson.Placement("c1", "R1", None, "", {}),),
        pads=(
            designjson.Pad("c1", "1", None),
            designjson.Pad("c1", "2", "VCC"),
            designjson.Pad("c1", "1", "GND"),
            designjson.Pad("c1", "2", "OTHER"),
        ),
        pad_nets=(designjson.Pad("c1", "3", "GND"),),
    )
    pins = model.components["R1"].pins
    assert [(pin.number, pin.net) for pin in pins] == [
        ("1", "GND"),
        ("2", "VCC"),
        ("3", "GND"),
    ]
    assert model.nets["VCC"].pins == [("R1", "2")]
    assert model.nets["GND"].pins == [("R1", "1"), ("R1", "3")]


def test_pins_are_in_natural_order_and_an_unnamed_pin_keeps_an_empty_name(stub):
    model = _design(
        stub,
        placements=(designjson.Placement("c1", "U1", None, "dev1", {}),),
        pads=tuple(
            designjson.Pad("c1", number, None)
            for number in ("10", "2", "A2", "1", " 3 ", "-1")
        ),
        devices={
            "dev1": designjson.Device(title="", attributes={"Symbol": "sym1"}),
        },
        symbols={"sym1": {"1": "A"}},
    )
    assert [pin.number for pin in model.components["U1"].pins] == [
        "-1",
        "1",
        "2",
        " 3 ",
        "10",
        "A2",
    ]
    assert [pin.name for pin in model.components["U1"].pins] == [
        "",
        "A",
        "",
        "",
        "",
        "",
    ]


def test_a_missing_library_yields_an_empty_name_value_and_footprint(stub):
    model = _design(
        stub,
        placements=(
            designjson.Placement("c1", "R1", "fp-missing", "dev-missing", {}),
        ),
        pads=(designjson.Pad("c1", "1", None),),
    )
    component = model.components["R1"]
    assert (component.value, component.footprint, component.lcsc_part) == ("", "", "")
    assert component.pins[0].name == ""
    assert component.props["Device"] == "dev-missing"
    assert component.props["DeviceTitle"] == ""
    assert component.props["Footprint"] == "fp-missing"
    assert component.props["FootprintName"] == ""


def test_props_are_device_attributes_overridden_by_the_placement_attrs(stub):
    model = _design(
        stub,
        placements=(
            designjson.Placement(
                "c1",
                "R1",
                "fp1",
                "dev1",
                {"Value": "1k", "Origin Footprint": "R0603", "Channel ID": "A"},
            ),
        ),
        devices={
            "dev1": designjson.Device(
                title="10k",
                attributes={
                    "Value": "10k",
                    "Supplier Part": "C1",
                    "Manufacturer": "YAGEO",
                    "Manufacturer Part": "RC0603",
                    "Datasheet": "http://x",
                },
            )
        },
        footprints={"fp1": "R0805"},
    )
    component = model.components["R1"]
    # §3 rule 3: the *value* is DEVICE.Value (or the DEVICE title), while the
    # placement's own attrs only override the props — so the two disagree here
    # on purpose and the assertion can tell which field it read
    assert component.value == "10k"
    assert component.props["Value"] == "1k"
    assert component.footprint == "R0805"
    assert component.lcsc_part == "C1"
    assert component.manufacturer == "YAGEO"
    assert component.mpn == "RC0603"
    assert component.datasheet == "http://x"
    assert component.props == {
        "Value": "1k",
        "Supplier Part": "C1",
        "Manufacturer": "YAGEO",
        "Manufacturer Part": "RC0603",
        "Datasheet": "http://x",
        "Origin Footprint": "R0603",
        "Channel ID": "A",
        "Device": "dev1",
        "DeviceTitle": "10k",
        "Footprint": "fp1",
        "FootprintName": "R0805",
    }


# --------------------------------------------------------------------------
# 4. the answer is closed: every disagreement is a named refusal
# --------------------------------------------------------------------------


def _design_of(answer: dict) -> dict:
    return answer["results"][0]["design"]


def _component_of(answer: dict) -> dict:
    return _design_of(answer)["components"][0]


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


DESIGN = ("results", 0, "design")
COMPONENT = ("results", 0, "design", "components", 0)


@pytest.mark.parametrize(
    "mutate, message",
    [
        (_set(("schema",), "boardwise.canonical-model/2"), "schema"),
        (_set(("domain",), "pcb-declarations"), "domain"),
        (_set(("results", 0, "queryId"), "pcb1"), "queryId"),
        (
            _set(("results", 0, "identity", "boardUuid"), "another"),
            "identity",
        ),
        (_set(DESIGN + ("raw", "project"), {"title": "other"}), "project"),
        (_add(DESIGN + ("raw",), "version", "1"), "unknown field"),
        (_drop(DESIGN, "components"), "missing"),
        (_set(DESIGN + ("duplicateDesignators",), ["R1"]), "duplicateDesignators"),
        (_set(DESIGN + ("crossPageDesignators",), {"R1": ["p1"]}), "crossPageDesignators"),
        (_set(DESIGN + ("unprovenNets",), {"VCC": []}), "unprovenNets"),
        (_set(DESIGN + ("unprovenReasons",), {"VCC": ["a", "b"]}), "unprovenReasons"),
        (_set(DESIGN + ("pinWires",), {"pins": {}}), "pinWires"),
        (_set(COMPONENT + ("role",), "power"), "role"),
        (_set(COMPONENT + ("block",), "buck"), "block"),
        (_add(COMPONENT, "extra", 1), "unknown field"),
        (_drop(COMPONENT, "lcscPart"), "missing"),
        (_set(COMPONENT + ("pins", 0, "name"), 1), "not a string"),
        (_set(COMPONENT + ("props",), []), "not an object"),
        (_set(COMPONENT + ("pins",), "pins"), "not an array"),
        (_set(DESIGN + ("nets", 0, "name"), ""), "empty"),
        (_set(DESIGN + ("nets", 0, "pins"), [["R1", "1", "x"]]), "pair"),
        (_set(DESIGN + ("nets", 0, "pins"), [["R1", 1]]), "not a string"),
    ],
)
def test_a_bad_answer_is_refused_and_never_falls_back(monkeypatch, mutate, message):
    monkeypatch.setattr(
        core_reviewmath, "_run_process", _responding(mutate=mutate)
    )
    connectivity = designjson.Connectivity(
        project={"title": "public"},
        placements=(designjson.Placement("c1", "R1", None, "", {}),),
        pads=(designjson.Pad("c1", "1", "GND"),),
    )
    with pytest.raises(designjson.DesignContractError, match=message):
        designjson.connect(
            [designjson.query("pcb0", Identity("s", "u"), connectivity)]
        )


def test_a_result_count_that_disagrees_with_the_batch_is_refused(monkeypatch):
    def mutate(answer: dict) -> None:
        answer["results"].append(dict(answer["results"][0]))

    monkeypatch.setattr(core_reviewmath, "_run_process", _responding(mutate=mutate))
    connectivity = designjson.Connectivity(
        project={}, placements=(designjson.Placement("c1", "R1", None, "", {}),)
    )
    with pytest.raises(designjson.DesignContractError, match="result"):
        designjson.connect([designjson.query("pcb0", Identity("s", "u"), connectivity)])


def test_a_missing_binary_is_a_named_refusal_and_never_python(monkeypatch, tmp_path):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    monkeypatch.setenv(
        core_reviewmath.BINARY_ENV, str(tmp_path / "no-such-boardwise-cli.exe")
    )
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    with pytest.raises(core_reviewmath.ReviewMathBackendError, match="no binary"):
        build_design_model(load_epro2_source(ROBOT))


# --------------------------------------------------------------------------
# 5. `build_design_model` in `require`: one batch per document, same board
# --------------------------------------------------------------------------


def test_require_asks_once_per_document_after_the_declarations_batch(require):
    model = build_design_model(load_epro2_source(ROBOT))
    domains = [call["request"]["domain"] for call in require]
    # 621D6: the document is walked with the three declaration tables deferred
    # and assembled in **one** batch that answers them, the library and the
    # board together — the old `pcb-declarations` + `pcb-design` pair is one
    # `pcb-board` process, and it is still one batch per document
    assert domains == ["pcb-board"]
    assert model_hash(model) == ROBOT_ANCHOR["model"]


@pytest.mark.parametrize("name", sorted(BOARDS))
def test_require_reproduces_the_full_model_of_every_anchor(require, name):
    model = build_design_model(load_epro2_source(BOARDS[name]))
    assert model_hash(model) == ANCHORS[name]["model"]
    design = _board_calls(require)
    assert len(design) == 1
    request = design[0]["request"]
    assert request["domain"] == "pcb-board"
    (document,) = request["documents"]
    source = load_epro2_source(BOARDS[name])
    assert document["identity"]["source"] == str(source.stats.source or "")
    # 621D4: the library is *not* a Python table any more — the raw
    # DEVICE/FOOTPRINT/SYMBOL documents travel in the same batch and the
    # backend answers both the library and the board from them
    design_input = document["designInput"]
    assert set(design_input) == {
        "project",
        "placements",
        "pads",
        "padNets",
        "libraryDocuments",
    }
    assert design_input["libraryDocuments"]
    assert design_input["placements"] == list(design_input["placements"])
    assert design_input["pads"] and design_input["padNets"]


@pytest.mark.parametrize("name", sorted(BOARDS))
def test_the_two_consumers_see_the_same_board_in_off(monkeypatch, name):
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    model = build_design_model(load_epro2_source(BOARDS[name]))
    assert findings_hash(run_review(model)) == ANCHORS[name]["findings"]
    architecture = generate_architecture(model)
    assert len(architecture.section["slots"]) == ANCHORS[name]["slots"]
    assert architecture_hash(architecture) == ANCHORS[name]["architecture"]


# --------------------------------------------------------------------------
# 6. the V4 seam: a synthetic .eprj3 with one and with two boards
# --------------------------------------------------------------------------


def _two_board_project(tmp_path: Path) -> Path:
    return _write_project(
        tmp_path / "proj",
        pcb={
            "pcb/PCB1.epcb2": _board_stream(uuid="a", title="PCB1"),
            "pcb/boards/PCB2.epcb2": _board_stream(
                uuid="b", title="PCB2", pad_nets=(("c1", "1", "VCC"),)
            ),
        },
    )


def test_a_synthetic_eprj3_board_assembles_in_both_modes(tmp_path, require):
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
    assert list(model.nets) == ["GND"]
    (document,) = _board_calls(require)[0]["request"]["documents"]
    assert document["identity"]["boardUuid"] == "a"
    assert document["designInput"]["libraryDocuments"]


def test_two_synthetic_boards_are_two_batches_under_their_own_identities(
    tmp_path, require
):
    root = _two_board_project(tmp_path)
    source = load_eprj3_pcb_source(root)
    documents = source.documents_of_type(PCB_DOC_TYPE)
    assert len(documents) == 2

    models = [build_design_model(source, document) for document in documents]

    design = _board_calls(require)
    # one design batch per board, and no board is asked twice
    assert len(design) == 2
    identities = [
        call["request"]["documents"][0]["identity"]["boardUuid"] for call in design
    ]
    # the two boards are two batches under two identities — in whatever order
    # `pcb_files` lists the folder, but never merged into one document
    assert sorted(identities) == ["a", "b"]
    assert [call["request"]["documents"][0]["queryId"] for call in design] == [
        "pcb0",
        "pcb0",
    ]
    by_uuid = {document.uuid: model for document, model in zip(documents, models)}
    assert list(by_uuid["a"].nets) == ["GND"]
    assert list(by_uuid["b"].nets) == ["VCC"]
    # each model carries its own project and its own net, never the other's
    assert by_uuid["a"].raw["project"] == by_uuid["b"].raw["project"]
    assert by_uuid["a"].components["R1"].pins[0].net == "GND"
    assert by_uuid["b"].components["R1"].pins[0].net == "VCC"


# --------------------------------------------------------------------------
# 7. the real binary: the three anchors through both consumers
# --------------------------------------------------------------------------


@requires_rust
@pytest.mark.parametrize("name", sorted(BOARDS))
def test_real_require_reproduces_the_model_and_both_consumers(monkeypatch, name):
    """The task book's three anchors, with the **real** ``boardwise-cli``.

    ``off`` and ``require`` are compared **as dataclasses**, not as the wire
    arrays: the canonical transport is not this hash's shape (§5).
    """
    source = load_epro2_source(BOARDS[name])
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "off")
    off = build_design_model(source)
    monkeypatch.setenv(core_reviewmath.MODE_ENV, "require")
    required = build_design_model(load_epro2_source(BOARDS[name]))

    assert required == off
    assert model_hash(required) == ANCHORS[name]["model"]
    findings = run_review(required)
    assert len(findings) == ANCHORS[name]["findings_count"]
    assert findings_hash(findings) == ANCHORS[name]["findings"]
    architecture = generate_architecture(required)
    assert len(architecture.section["slots"]) == ANCHORS[name]["slots"]
    assert architecture_hash(architecture) == ANCHORS[name]["architecture"]


@requires_rust
def test_real_require_keeps_two_synthetic_boards_apart(tmp_path, monkeypatch):
    root = _two_board_project(tmp_path)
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
    # by uuid, never by the folder's listing order: PCB2(b) sorts before PCB1(a)
    by_uuid = {document.uuid: model for document, model in zip(documents, required)}
    assert list(by_uuid["a"].nets) == ["GND"]
    assert list(by_uuid["b"].nets) == ["VCC"]


# --------------------------------------------------------------------------
# 8. review1: the batch's own limits, and the answer's two folds
# --------------------------------------------------------------------------


def _one_pin_connect(monkeypatch, mutate=None):
    """One placement, one pad on ``GND``, through the stubbed process."""
    monkeypatch.setattr(
        core_reviewmath, "_run_process", _responding(mutate=mutate)
    )
    connectivity = designjson.Connectivity(
        project={},
        placements=(designjson.Placement("c1", "R1", None, "", {"Value": "1k"}),),
        pads=(designjson.Pad("c1", "1", "GND"),),
    )
    return designjson.connect(
        [designjson.query("pcb0", Identity("s", "u"), connectivity)]
    )


def test_work_items_count_the_symbol_table_too(monkeypatch):
    """§2 counts ``devices``/``footprints``/``symbols`` as tables, not only rows.

    One placement + two symbol pin entries is 3; the symbol table itself is the
    4th item, so a limit of 3 must refuse. Dropping ``len(symbols)`` from the
    count lets this batch through and starts a process.
    """
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(designjson, "MAX_WORK_ITEMS", 3)
    connectivity = designjson.Connectivity(
        project={},
        placements=(designjson.Placement("c1", "R1", None, "", {}),),
        symbols={"sym1": {"1": "A", "2": "B"}},
    )
    with pytest.raises(designjson.DesignContractError, match="work items"):
        designjson.connect(
            [designjson.query("pcb0", Identity("s", "u"), connectivity)]
        )


def test_an_empty_pad_net_is_refused_at_the_request(monkeypatch):
    """An empty net is 「未连接」 written as a name; §2 says null, so refuse."""
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    for table in ("pads", "pad_nets"):
        connectivity = designjson.Connectivity(
            project={},
            placements=(designjson.Placement("c1", "R1", None, "", {}),),
            pads=(designjson.Pad("c1", "1", ""),) if table == "pads" else (),
            pad_nets=(designjson.Pad("c1", "1", ""),) if table == "pad_nets" else (),
        )
        with pytest.raises(designjson.DesignContractError, match="net"):
            designjson.connect(
                [designjson.query("pcb0", Identity("s", "u"), connectivity)]
            )


def test_an_empty_pin_net_in_the_answer_is_refused(monkeypatch):
    def mutate(answer: dict) -> None:
        answer["results"][0]["design"]["components"][0]["pins"][0]["net"] = ""

    with pytest.raises(designjson.DesignContractError, match="net"):
        _one_pin_connect(monkeypatch, mutate)


def test_a_repeated_designator_in_the_answer_is_refused(monkeypatch):
    """The producer folds; a response that hands two rows over is refused."""

    def mutate(answer: dict) -> None:
        design = answer["results"][0]["design"]
        design["components"].append(dict(design["components"][0]))

    with pytest.raises(designjson.DesignContractError, match="designator"):
        _one_pin_connect(monkeypatch, mutate)


def test_a_repeated_net_name_in_the_answer_is_refused(monkeypatch):
    def mutate(answer: dict) -> None:
        design = answer["results"][0]["design"]
        design["nets"].append({"name": design["nets"][0]["name"], "pins": []})

    with pytest.raises(designjson.DesignContractError, match="net"):
        _one_pin_connect(monkeypatch, mutate)


def test_a_request_over_the_byte_limit_is_refused_before_any_process(monkeypatch):
    monkeypatch.setattr(core_reviewmath, "_run_process", _boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", _boom)
    monkeypatch.setattr(designjson, "MAX_INPUT_BYTES", 32)
    connectivity = designjson.Connectivity(
        project={},
        placements=(designjson.Placement("c1", "R1", None, "", {}),),
        pads=(designjson.Pad("c1", "1", "GND"),),
    )
    with pytest.raises(core_reviewmath.ReviewMathBackendError, match="bytes"):
        designjson.connect(
            [designjson.query("pcb0", Identity("s", "u"), connectivity)]
        )
