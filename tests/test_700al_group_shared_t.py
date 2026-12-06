"""700AL: a v1 **group** move with declared ``wirePaths`` and a migrated T.

One narrow contract, synthetic only:

* a v1 (translation, **no** ``toRotation``) work order may declare ``wirePaths``
  beside its ``attachmentDecisions`` + ``afterInput`` pair — the same shape
  checks as 700Z, the same two 700AF anchor exemptions, no new schema;
* a before ``LayoutJunction`` sitting on an affected wire is no longer refused
  outright and is never relocated by "point + delta": it migrates only when the
  after ``wireOps`` re-prove it — same non-empty net, same participating wire
  set, exactly one candidate — otherwise the projection refuses;
* ``layout_after_move`` keeps unaffected junctions in their order, replaces the
  migrated one, and still appends only the 700AF-derived T that is not there.

Synthetic only: no real project, no editor, no live write. Every bridge is a
fake; the after proof is the repository's own document, and a visual pass is
explicitly **not** claimed here.
"""

from __future__ import annotations

import json

import pytest

from boardwise import cli
from boardwise.core.changeplan import PlanMove, PlanSource, PlanWireOp, move_block_plan
from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecNoConnect, SpecPart
from boardwise.core.layoutplan import (
    LayoutJunction,
    LayoutLabel,
    LayoutPart,
    LayoutPlan,
    LayoutPowerSymbol,
    LayoutSegment,
    LayoutSource,
    LayoutText,
)
from boardwise.core.presentationspec import PresentationModule, PresentationSpec
from boardwise.engines import agentadjusted as aa
from boardwise.engines import moveblock as mb

from test_053b_readability import HASH, PAGE, RESISTOR, _resistor_profile
from test_037_moveblock import (
    _FakeBridge,
    _live,
    _model,
    _stub_bridge,
    _stub_export,
)
from test_700t_attachment_apply import _ApplyBridge

PROFILES = {RESISTOR: _resistor_profile()}

#: R1 (VIN-ish SIG_X + MID), R2 (MID + VIN flag), R3 (SIG_X + NC), R9 anchor.
_PINS = {
    "R1": {"1": (100.0, 450.0), "2": (100.0, 350.0)},
    "R2": {"1": (100.0, 250.0), "2": (100.0, 150.0)},
    "R3": {"1": (400.0, 250.0), "2": (400.0, 150.0)},
    "R9": {"1": (700.0, 450.0), "2": (700.0, 350.0)},
}
_LIVE_PINS = {f"p-{name}": dict(table) for name, table in _PINS.items()}

#: The declared shared trunk: R1.1 → up → left to the SIG_X name, with the
#: branch start at (250,500) strictly inside it.
_TRUNK_AFTER = [[300.0, 450.0], [300.0, 500.0], [250.0, 500.0], [190.0, 500.0]]
#: The branch: new T → its own static far end (the second kept SIG_X name).
_BRANCH_AFTER = [[250.0, 500.0], [250.0, 520.0], [400.0, 520.0]]

_DECISIONS = {
    "SX_LABEL": "keep",
    "SX2_LABEL": "keep",
    "VINFLAG": "move-with-group",
}

_WIRE_INDICES = {"t1": 0, "b1": 1, "m1": 2, "f1": 3}
_LABEL_INDICES = {"SX_LABEL": 0, "SX2_LABEL": 1}
_FLAG_INDICES = {"VINFLAG": 0}


def _page() -> dict:
    """The live page in the measured ``sch.geometry`` shape."""
    return {
        "components": [
            {"primitiveId": "p-R1", "state": {"Designator": "R1", "X": 100.0,
             "Y": 400.0, "Rotation": 0.0, "ComponentType": "part"}},
            {"primitiveId": "p-R2", "state": {"Designator": "R2", "X": 100.0,
             "Y": 200.0, "Rotation": 0.0, "ComponentType": "part"}},
            {"primitiveId": "p-R3", "state": {"Designator": "R3", "X": 400.0,
             "Y": 200.0, "Rotation": 0.0, "ComponentType": "part"}},
            {"primitiveId": "p-R9", "state": {"Designator": "R9", "X": 700.0,
             "Y": 400.0, "Rotation": 0.0, "ComponentType": "part"}},
            {"primitiveId": "VINFLAG", "state": {
                "ComponentType": "netflag", "X": 100.0, "Y": 120.0,
                "Rotation": 0.0, "Net": "VIN", "Name": "VIN",
                "Component": {"name": "Power-5V"}}},
            {"primitiveId": "sheet-1", "state": {
                "ComponentType": "sheet", "Designator": "", "X": 0, "Y": 0}},
        ],
        "wires": [
            {"primitiveId": "t1", "state": {
                "Line": [100.0, 450.0, 190.0, 450.0, 190.0, 500.0], "Net": "SIG_X"}},
            {"primitiveId": "b1", "state": {
                "Line": [100.0, 450.0, 100.0, 480.0, 400.0, 480.0, 400.0, 520.0], "Net": "SIG_X"}},
            {"primitiveId": "m1", "state": {
                "Line": [100.0, 350.0, 100.0, 250.0], "Net": "MID"}},
            {"primitiveId": "f1", "state": {
                "Line": [100.0, 150.0, 100.0, 120.0], "Net": "VIN"}},
            {"primitiveId": "y1", "state": {
                "Line": [400.0, 250.0, 480.0, 250.0], "Net": "SIG_X"}},
            {"primitiveId": "sx1", "state": {
                "Line": [700.0, 450.0, 760.0, 450.0], "Net": "SIG_X"}},
            {"primitiveId": "sy1", "state": {
                "Line": [700.0, 350.0, 760.0, 350.0], "Net": "SIG_X"}},
        ],
        "netlabels": [
            {"primitiveId": "SX_LABEL", "state": {"Net": "SIG_X", "X": 190.0, "Y": 500.0}},
            {"primitiveId": "SX2_LABEL", "state": {"Net": "SIG_X", "X": 400.0, "Y": 520.0}},
            {"primitiveId": "SY_LABEL", "state": {"Net": "SIG_X", "X": 480.0, "Y": 250.0}},
            {"primitiveId": "R9X", "state": {"Net": "SIG_X", "X": 760.0, "Y": 450.0}},
            {"primitiveId": "R9Y", "state": {"Net": "SIG_X", "X": 760.0, "Y": 350.0}},
        ],
        "bboxes": {"sheet-1": {"minX": 0, "minY": 0, "maxX": 1000, "maxY": 800}},
        "meta": {"available": {"components": True, "wires": True, "bboxes": True}},
    }


def _circuit() -> CircuitSpec:
    return CircuitSpec(
        parts=[
            SpecPart(id="R1", symbol_ref=RESISTOR, value="10k"),
            SpecPart(id="R2", symbol_ref=RESISTOR, value="10k"),
            SpecPart(id="R3", symbol_ref=RESISTOR, value="10k"),
            SpecPart(id="R9", symbol_ref=RESISTOR, value="10k"),
        ],
        nets=[
            SpecNet(id="SIG_X", cls="signal",
                    members=["R1.1", "R3.1", "R9.1", "R9.2"]),
            SpecNet(id="MID", cls="signal", members=["R1.2", "R2.1"]),
            SpecNet(id="VIN", cls="power", members=["R2.2"]),
        ],
        nc=[SpecNoConnect(pin="R3.2", provenance="engineer_confirmed")],
    )


def _presentation() -> PresentationSpec:
    return PresentationSpec(
        modules=[
            PresentationModule(id="moved", parts=["R1", "R2"], role="divider"),
            PresentationModule(id="anchor", parts=["R3", "R9"], role="terminator"),
        ],
        grammar_ref="voltage-divider",
        user_locks=[],
    )


def _before(*, junction: bool = True) -> LayoutPlan:
    return LayoutPlan(
        source=LayoutSource(circuit_sha256=HASH, presentation_sha256=HASH),
        parts=[
            LayoutPart(part_id="R1", symbol_ref=RESISTOR, symbol_hash=HASH,
                      x=100.0, y=400.0, rotation=0.0, reference="R1"),
            LayoutPart(part_id="R2", symbol_ref=RESISTOR, symbol_hash=HASH,
                      x=100.0, y=200.0, rotation=0.0, reference="R2"),
            LayoutPart(part_id="R3", symbol_ref=RESISTOR, symbol_hash=HASH,
                      x=400.0, y=200.0, rotation=0.0, reference="R3"),
            LayoutPart(part_id="R9", symbol_ref=RESISTOR, symbol_hash=HASH,
                      x=700.0, y=400.0, rotation=0.0, reference="R9"),
        ],
        segments=[
            LayoutSegment(net="SIG_X", points=[(100.0, 450.0), (190.0, 450.0), (190.0, 500.0)]),
            LayoutSegment(net="SIG_X", points=[(100.0, 450.0), (100.0, 480.0), (400.0, 480.0), (400.0, 520.0)]),
            LayoutSegment(net="MID", points=[(100.0, 350.0), (100.0, 250.0)]),
            LayoutSegment(net="VIN", points=[(100.0, 150.0), (100.0, 120.0)]),
            LayoutSegment(net="SIG_X", points=[(400.0, 250.0), (480.0, 250.0)]),
            LayoutSegment(net="SIG_X", points=[(700.0, 450.0), (760.0, 450.0)]),
            LayoutSegment(net="SIG_X", points=[(700.0, 350.0), (760.0, 350.0)]),
        ],
        junctions=(
            [LayoutJunction(net="SIG_X", x=190.0, y=480.0)] if junction else []
        ),
        labels=[
            LayoutLabel(net="SIG_X", text="SIG_X", x=190.0, y=500.0,
                        bbox=(190.0, 500.0, 220.0, 518.0)),
            LayoutLabel(net="SIG_X", text="SIG_X", x=400.0, y=520.0,
                        bbox=(400.0, 520.0, 430.0, 538.0)),
            LayoutLabel(net="SIG_X", text="SIG_X", x=480.0, y=250.0,
                        bbox=(480.0, 250.0, 510.0, 268.0)),
            LayoutLabel(net="SIG_X", text="SIG_X", x=760.0, y=450.0,
                        bbox=(760.0, 450.0, 790.0, 468.0)),
            LayoutLabel(net="SIG_X", text="SIG_X", x=760.0, y=350.0,
                        bbox=(760.0, 350.0, 790.0, 368.0)),
        ],
        power_symbols=[
            LayoutPowerSymbol(symbol_ref="PWR-VIN", symbol_hash=HASH, net="VIN",
                              x=100.0, y=120.0, rotation=0.0),
        ],
        texts=[
            LayoutText(kind="reference", text="R1", part_id="R1",
                       x=120.0, y=400.0, bbox=(120.0, 390.0, 145.0, 410.0)),
            LayoutText(kind="value", text="10k", part_id="R1",
                       x=120.0, y=370.0, bbox=(120.0, 360.0, 145.0, 380.0)),
            LayoutText(kind="reference", text="R2", part_id="R2",
                       x=120.0, y=200.0, bbox=(120.0, 190.0, 145.0, 210.0)),
            LayoutText(kind="value", text="10k", part_id="R2",
                       x=120.0, y=170.0, bbox=(120.0, 160.0, 145.0, 180.0)),
            LayoutText(kind="reference", text="R3", part_id="R3",
                       x=420.0, y=200.0, bbox=(420.0, 190.0, 445.0, 210.0)),
            LayoutText(kind="value", text="10k", part_id="R3",
                       x=420.0, y=170.0, bbox=(420.0, 160.0, 445.0, 180.0)),
            LayoutText(kind="nc", text="NC", part_id="R3",
                       x=420.0, y=140.0, bbox=(420.0, 130.0, 445.0, 150.0)),
            LayoutText(kind="reference", text="R9", part_id="R9",
                       x=720.0, y=400.0, bbox=(720.0, 390.0, 745.0, 410.0)),
            LayoutText(kind="value", text="10k", part_id="R9",
                       x=720.0, y=370.0, bbox=(720.0, 360.0, 745.0, 380.0)),
        ],
    )


def _after_input(before: LayoutPlan) -> dict:
    return {
        "schema": aa.AFTER_INPUT_SCHEMA,
        "beforeLayout": before.to_jsonable(),
        "circuit": _circuit().to_jsonable(),
        "presentation": _presentation().to_jsonable(),
        "profiles": [next(iter(PROFILES.values())).to_jsonable()],
        "wireIndices": dict(_WIRE_INDICES),
        "labelIndices": dict(_LABEL_INDICES),
        "flagIndices": dict(_FLAG_INDICES),
        "pinTips": {name: {number: list(point) for number, point in table.items()}
                    for name, table in _PINS.items() if name in ("R1", "R2")},
        "pageBox": list(PAGE),
        "keepouts": [],
    }


_EVIDENCE = {
    "schema": aa.EVIDENCE_SCHEMA,
    "source": "page:P1",
    "pageGroups": [{"instances": [
        {"designator": name, "partId": f"p-{name}", "pageUuid": "page-1", "page": "P1"}
        for name in ("R1", "R2")
    ]}],
}

PLAIN_NETS = _live(
    ("R1", {"1": "SIG_X", "2": "MID"}),
    ("R2", {"1": "MID", "2": "VIN"}),
    ("R3", {"1": "SIG_X", "2": ""}),
    ("R9", {"1": "SIG_X", "2": "SIG_X"}),
)

AFTER_PAGE = {
    "components": [
        {"primitiveId": "p-R1", "state": {"Designator": "R1", "X": 300.0,
         "Y": 400.0, "Rotation": 0.0, "ComponentType": "part"}},
        {"primitiveId": "p-R2", "state": {"Designator": "R2", "X": 300.0,
         "Y": 200.0, "Rotation": 0.0, "ComponentType": "part"}},
        {"primitiveId": "p-R3", "state": {"Designator": "R3", "X": 400.0,
         "Y": 200.0, "Rotation": 0.0, "ComponentType": "part"}},
        {"primitiveId": "p-R9", "state": {"Designator": "R9", "X": 700.0,
         "Y": 400.0, "Rotation": 0.0, "ComponentType": "part"}},
        {"primitiveId": "VINFLAG-2", "state": {
            "ComponentType": "netflag", "X": 300.0, "Y": 120.0,
            "Rotation": 0.0, "Net": "VIN", "Name": "VIN",
            "Component": {"name": "Power-5V"}}},
        {"primitiveId": "sheet-1", "state": {
            "ComponentType": "sheet", "Designator": "", "X": 0, "Y": 0}},
    ],
    "wires": [
        {"primitiveId": "t1-new", "state": {
            "Line": [300.0, 450.0, 300.0, 500.0, 250.0, 500.0, 190.0, 500.0],
            "Net": "SIG_X"}},
        {"primitiveId": "b1-new", "state": {
            "Line": [250.0, 500.0, 250.0, 520.0, 400.0, 520.0], "Net": "SIG_X"}},
        {"primitiveId": "m1-new", "state": {
            "Line": [300.0, 350.0, 300.0, 250.0], "Net": "MID"}},
        {"primitiveId": "f1-new", "state": {
            "Line": [300.0, 150.0, 300.0, 120.0], "Net": "VIN"}},
        {"primitiveId": "y1", "state": {
            "Line": [400.0, 250.0, 480.0, 250.0], "Net": "SIG_X"}},
        {"primitiveId": "sx1", "state": {
            "Line": [700.0, 450.0, 760.0, 450.0], "Net": "SIG_X"}},
        {"primitiveId": "sy1", "state": {
            "Line": [700.0, 350.0, 760.0, 350.0], "Net": "SIG_X"}},
    ],
    "netlabels": [
        {"primitiveId": "SX_LABEL", "state": {"Net": "SIG_X", "X": 190.0, "Y": 500.0}},
        {"primitiveId": "SX2_LABEL", "state": {"Net": "SIG_X", "X": 400.0, "Y": 520.0}},
        {"primitiveId": "SY_LABEL", "state": {"Net": "SIG_X", "X": 480.0, "Y": 250.0}},
        {"primitiveId": "R9X", "state": {"Net": "SIG_X", "X": 760.0, "Y": 450.0}},
        {"primitiveId": "R9Y", "state": {"Net": "SIG_X", "X": 760.0, "Y": 350.0}},
    ],
    "bboxes": dict(_page()["bboxes"]),
    "meta": dict(_page()["meta"]),
}


def _write(tmp_path, payload, name="doc.json"):
    path = tmp_path / name
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _work_order(tmp_path, *, after_path, wire_paths=None) -> "object":
    before = _before()
    before.target.page_uuid = "page-1"
    work = aa.propose_agent_adjusted_move(
        _EVIDENCE, ["R1", "R2"], 200, 0,
        "Drag the divider island; the shared SIG_X tee migrates by proof.",
        attachment_decisions=_DECISIONS, after_input=str(after_path),
    )
    if wire_paths is not None:
        work["wirePaths"] = wire_paths
    return _write(tmp_path, work, "work.json")


def _plan(tmp_path, monkeypatch, *, wire_paths=None, before_no_junction=False):
    planning = _FakeBridge(geometry=[_page()], pins=_LIVE_PINS, netlists=[PLAIN_NETS])
    _stub_bridge(monkeypatch, planning)
    _stub_export(monkeypatch, [_model(components=[
        ("R1", ("", "")), ("R2", ("", "")), ("R3", ("", "")), ("R9", ("", "")),
    ])])
    before = _before(junction=not before_no_junction)
    before.target.page_uuid = "page-1"
    after = _write(tmp_path, _after_input(before), "after-input.json")
    work = _work_order(tmp_path, after_path=after, wire_paths=wire_paths)
    out = tmp_path / "plan.json"
    code = cli.main([
        "edit", "plan", "--move", "--designators", "R1,R2",
        "--dx", "200", "--dy", "0", "-o", str(out),
        "--json", str(tmp_path / "plan-result.json"), "--work-order", str(work),
    ])
    return code, out, tmp_path / "plan-result.json"


def _apply_plan(tmp_path, monkeypatch, plan_path, *, netlists=None):
    bridge = _ApplyBridge(geometry=[_page(), AFTER_PAGE],
                          netlists=list(netlists or [PLAIN_NETS, PLAIN_NETS]))
    _stub_bridge(monkeypatch, bridge)
    _stub_export(monkeypatch, [_model(components=[
        ("R1", ("", "")), ("R2", ("", "")), ("R3", ("", "")), ("R9", ("", "")),
    ]) for _ in range(2)])
    result = tmp_path / "apply.json"
    code = cli.main(["edit", "apply", str(plan_path), "--json", str(result)])
    report = json.loads(result.read_text(encoding="utf-8")) if result.exists() else {}
    return code, bridge, report


# --------------------------------------------------------------------------
# 1. the v1 work order may declare wirePaths at all
# --------------------------------------------------------------------------


def test_a_v1_translation_order_may_declare_wire_paths():
    work = {
        "delta": {"dx": 200.0, "dy": 0.0},
        "designators": ["R1", "R2"],
        "attachmentDecisions": dict(_DECISIONS),
        "afterInput": "after.json",
        "wirePaths": {"t1": _TRUNK_AFTER, "b1": _BRANCH_AFTER},
    }
    assert "wirePaths" not in work or "toRotation" not in work
    paths = aa.wire_paths_of(work)
    assert paths == {
        "t1": tuple(tuple(point) for point in _TRUNK_AFTER),
        "b1": tuple(tuple(point) for point in _BRANCH_AFTER),
    }
    # The pair is still mandatory: a path without a proof is a claim nothing
    # recomputes, and the shape gate is still 700Z's.
    with pytest.raises(ValueError, match="attachmentDecisions"):
        aa.wire_paths_of({"delta": {"dx": 200.0, "dy": 0.0},
                          "wirePaths": {"t1": _TRUNK_AFTER}})
    with pytest.raises(ValueError, match="diagonal"):
        aa.wire_paths_of(dict(work, wirePaths={"t1": [[0.0, 0.0], [10.0, 10.0]]}))


# --------------------------------------------------------------------------
# 2. the public chain: work order → plan + after proof
# --------------------------------------------------------------------------


def test_a_v1_group_move_plans_with_declared_paths_and_a_migrated_tee(
        tmp_path, monkeypatch):
    code, plan_path, result_path = _plan(
        tmp_path, monkeypatch,
        wire_paths={"t1": _TRUNK_AFTER, "b1": _BRANCH_AFTER},
    )
    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}
    assert code == 0, result.get("notes") or result

    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    moves = {row["designator"]: row for row in plan["change"]["moves"]}
    assert set(moves) == {"R1", "R2"}, moves
    for name, (x, y) in (("R1", (300.0, 400.0)), ("R2", (300.0, 200.0))):
        assert [moves[name]["to"]["x"], moves[name]["to"]["y"]] == [x, y]
    ops = {row["primitiveId"]: row for row in plan["change"]["wireOps"]}
    assert ops["m1"]["pointsAfter"] == [[300.0, 350.0], [300.0, 250.0]]
    assert ops["t1"]["pointsAfter"] == _TRUNK_AFTER
    assert ops["b1"]["pointsAfter"] == _BRANCH_AFTER
    attachments = {row["primitiveId"]: row["action"]
                   for row in plan["change"]["attachmentOps"]}
    assert attachments == _DECISIONS, attachments

    proof_path = plan_path.with_suffix(".after.json")
    assert proof_path.exists(), "the after proof must be written beside the plan"
    proof = json.loads(proof_path.read_text(encoding="utf-8"))
    after = proof["afterLayout"]
    junctions = [(item["net"], item["x"], item["y"]) for item in after["junctions"]]
    assert junctions == [("SIG_X", 250.0, 500.0)], junctions
    review = proof["review"]
    assert review["ok"] is True, review.get("hardViolations") or review
    assert review["identityDifferences"] == []
    text_rows = {(row["partId"], row["kind"]): row for row in after["texts"]}
    assert len(text_rows) == 9
    for key, expected_x in {
        ("R1", "reference"): 320.0, ("R1", "value"): 320.0,
        ("R2", "reference"): 320.0, ("R2", "value"): 320.0,
        ("R3", "reference"): 420.0, ("R3", "value"): 420.0,
        ("R3", "nc"): 420.0,
        ("R9", "reference"): 720.0, ("R9", "value"): 720.0,
    }.items():
        assert text_rows[key]["x"] == expected_x, key
    # NC stays NC after the projection; no conductor lands on fixed R3.2 (400,150).
    assert not [segment for segment in after["segments"]
                if [400.0, 150.0] in segment["points"]]
    assert result == {} or result.get("ok") is True


# --------------------------------------------------------------------------
# 3. the same plan executes through the fake executor, saving once
# --------------------------------------------------------------------------


def test_the_verified_plan_applies_and_saves_once(tmp_path, monkeypatch):
    code, plan_path, _result = _plan(
        tmp_path, monkeypatch,
        wire_paths={"t1": _TRUNK_AFTER, "b1": _BRANCH_AFTER},
    )
    assert code == 0
    code, bridge, report = _apply_plan(tmp_path, monkeypatch, plan_path)
    assert code == 0, report.get("notes") or report
    writes = [action for action, _params in bridge.writes]
    assert writes[0] == "sch.modify_primitive", writes
    assert writes.count("sch.modify_primitive") == 2, writes
    assert writes.count("sch.place_wire") == 4, writes
    assert writes.count("sch.doc.save") == 1, writes
    assert writes[-1] == "sch.doc.save", writes
    assert "sch.place_power" in writes and "sch.place_wire" in writes, writes
    assert writes.index("sch.place_power") < writes.index("sch.place_wire"), writes
    # Both kept boundary names are never written; the flag is replaced instead.
    for label in ("SX_LABEL", "SX2_LABEL"):
        assert not [action for action, params in bridge.writes
                    if action != "sch.doc.save" and label in json.dumps(params)]
    assert report["identity"]["differences"] == [], report["identity"]
    assert report["verification"]["ok"] is True


# --------------------------------------------------------------------------
# 4. the after live netlist is the gate: an NC short or a lost branch is not saved
# --------------------------------------------------------------------------


def test_a_live_nc_short_after_the_move_is_not_saved(tmp_path, monkeypatch):
    code, plan_path, _result = _plan(
        tmp_path, monkeypatch,
        wire_paths={"t1": _TRUNK_AFTER, "b1": _BRANCH_AFTER},
    )
    assert code == 0
    shorted = _live(
        ("R1", {"1": "SIG_X", "2": "MID"}),
        ("R2", {"1": "MID", "2": "VIN"}),
        ("R3", {"1": "SIG_X", "2": "SIG_X"}),   # the NC pin is now on SIG_X
        ("R9", {"1": "SIG_X", "2": "SIG_X"}),
    )
    code, bridge, report = _apply_plan(
        tmp_path, monkeypatch, plan_path, netlists=[PLAIN_NETS, shorted],
    )
    assert code != 0, report
    assert [action for action, _params in bridge.writes].count("sch.doc.save") == 0


# --------------------------------------------------------------------------
# 5. a before tee with no after proof is still refused by the projection
# --------------------------------------------------------------------------


def _plain_before(*, extra_wire: bool, junction: bool = True) -> LayoutPlan:
    segments = [LayoutSegment(net="VIN", points=[(100.0, 450.0), (150.0, 450.0)])]
    if extra_wire:
        # An untouched same-net wire crossing the affected run at (130,450):
        # the tee spans a wire this plan does not redraw.
        segments.append(
            LayoutSegment(net="VIN", points=[(130.0, 400.0), (130.0, 500.0)])
        )
    return LayoutPlan(
        source=LayoutSource(circuit_sha256=HASH, presentation_sha256=HASH),
        parts=[LayoutPart(part_id="R1", symbol_ref=RESISTOR, symbol_hash=HASH,
                          x=100.0, y=400.0, rotation=0.0, reference="R1")],
        segments=segments,
        junctions=([LayoutJunction(net="VIN", x=130.0, y=450.0)] if junction else []),
        labels=[], power_symbols=[], texts=[],
    )


def _project(before: LayoutPlan) -> LayoutPlan:
    plan = move_block_plan(
        PlanSource(),
        moves=[PlanMove(designator="R1", from_at=(100.0, 400.0),
                        from_rotation=0.0, to_at=(300.0, 400.0))],
        wire_ops=[PlanWireOp(
            primitive_id="v1", kind="redraw", net="VIN",
            points_before=[(100.0, 450.0), (150.0, 450.0)],
            points_after=[(300.0, 450.0), (350.0, 450.0)],
        )],
        islands=[], designators=["R1"], dx=200.0, dy=0.0, attachment_ops=[],
    )
    return mb.layout_after_move(
        before, plan, wire_indices={"v1": 0},
        pin_tips={"R1": {"1": (100.0, 450.0), "2": (100.0, 350.0)}},
    )


def test_a_before_tee_without_an_after_proof_is_refused():
    with pytest.raises(mb.MoveRefused) as caught:
        _project(_plain_before(extra_wire=False))
    message = str(caught.value)
    assert "sits on a wire this plan redraws" in message
    assert "唯一重证" in message


def test_a_before_tee_that_reaches_an_unaffected_wire_is_refused():
    with pytest.raises(mb.MoveRefused) as caught:
        _project(_plain_before(extra_wire=True))
    message = str(caught.value)
    assert "未受影响" in message
