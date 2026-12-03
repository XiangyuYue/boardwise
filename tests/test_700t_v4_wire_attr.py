"""700T3: a V4 wire-carried Name ATTR keeps its name across a redraw.

The first real `test V4` read showed the shape the 700T2 fakes missed: a VIN/GND
conductor reports ``Net=""``, and MID is not a far-end netlabel primitive but
``PrimitiveType=Attribute, Key=Name, Value=MID, ParentPrimitiveId=<wire>,
X=300, Y=300``. Deleting the wire deletes that ATTR, and the redrawn wire asks the
host for a **new** one, so its primitive id is allowed to change — while the old
netlabel primitive keeps its id. 700T4 changes the netflag half: the host refuses
`sch.modify_primitive` on a flag, so the VIN flag is delete + `sch.place_power`
and its id changes to the proven replacement (`VINFLAG-NEW`), never by assumption.

This file pins the measured minimal shape (R11/R12, VIN flag, a centre MID Name
ATTR) and the full fake chain: plan → after proof → apply with the
list/move_attribute recovery and the replacement-only range guard. Everything is
a fake bridge; the real page, P5 and the visual gate stay with the main agent.
"""

from __future__ import annotations

import json

import pytest

from boardwise import cli
from boardwise.core.changeplan import (
    PlanAttachmentOp,
    PlanMove,
    PlanWireOp,
    move_block_plan,
    PlanSource,
)
from boardwise.core.layoutplan import (
    LayoutLabel,
    LayoutPart,
    LayoutPlan,
    LayoutPowerSymbol,
    LayoutSegment,
    LayoutSource,
    LayoutText,
)
from boardwise.engines import agentadjusted as aa
from boardwise.engines import moveblock as mb

from test_037_moveblock import (
    _BridgeError,
    _FakeBridge,
    _live,
    _model,
    _stub_bridge,
    _stub_export,
)
from test_053b_readability import (
    HASH,
    PAGE,
    RESISTOR,
    _circuit,
    _presentation,
    _resistor_profile,
)

PROFILE = _resistor_profile()
PROFILES = {RESISTOR: PROFILE}

VIN_WIRE = "v1"
MID_WIRE = "m1"
GND_WIRE = "g1"
MID_ATTR = "MIDATTR"

#: The live V4 shape: VIN/GND conductors are unnamed; MID is the wire-attr row.
LIVE_PAGE = {
    "components": [
        {"primitiveId": "p-R11",
         "state": {"Designator": "R11", "X": 100.0, "Y": 400.0,
                   "Rotation": 0.0, "ComponentType": "part"}},
        {"primitiveId": "p-R12",
         "state": {"Designator": "R12", "X": 400.0, "Y": 300.0,
                   "Rotation": 0.0, "ComponentType": "part"}},
        {"primitiveId": "VINFLAG",
         "state": {"ComponentType": "netflag", "X": 100.0, "Y": 500.0,
                   "Rotation": 0.0, "Net": "VIN", "Name": "VIN",
                   "Component": {"name": "Power-5V"}}},
        {"primitiveId": "GNDFLAG",
         "state": {"ComponentType": "netflag", "X": 400.0, "Y": 200.0,
                   "Rotation": 0.0, "Net": "GND", "Name": "GND"}},
        {"primitiveId": "sheet-1",
         "state": {"ComponentType": "sheet", "Designator": "", "X": 0, "Y": 0}},
    ],
    "wires": [
        {"primitiveId": VIN_WIRE,
         "state": {"Line": [100.0, 450.0, 100.0, 500.0], "Net": ""}},
        {"primitiveId": MID_WIRE,
         "state": {"Line": [100.0, 350.0, 400.0, 350.0], "Net": "MID"}},
        {"primitiveId": GND_WIRE,
         "state": {"Line": [400.0, 250.0, 400.0, 200.0], "Net": ""}},
    ],
    "netlabels": [
        {"primitiveId": MID_ATTR,
         "state": {"PrimitiveType": "Attribute", "X": 350.0, "Y": 350.0,
                   "Rotation": None, "Key": "Name", "Value": "MID",
                   "KeyVisible": False, "ValueVisible": True,
                   "ParentPrimitiveId": MID_WIRE}},
    ],
    "bboxes": {"sheet-1": {"minX": 0, "minY": 0, "maxX": 1170, "maxY": 825}},
    "meta": {"available": {"components": True, "wires": True, "bboxes": True}},
}

LIVE_PINS = {
    "p-R11": {"1": (100.0, 450.0), "2": (100.0, 350.0)},
    "p-R12": {"1": (400.0, 350.0), "2": (400.0, 250.0)},
}

PLAIN_NETS = _live(
    ("R11", {"1": "VIN", "2": "MID"}),
    ("R12", {"1": "MID", "2": "GND"}),
)
DECISIONS = {"VINFLAG": "move-with-group", MID_ATTR: "keep"}

WIRE_INDICES = {"v1": 0, "m1": 1, "g1": 2}
LABEL_INDICES = {MID_ATTR: 0}
FLAG_INDICES = {"VINFLAG": 0, "GNDFLAG": 1}
PIN_TIPS = {"R11": {"1": (100.0, 450.0), "2": (100.0, 350.0)}}


def _before_layout(*, mid_label: bool = True) -> LayoutPlan:
    """The divider in logical names — VIN/GND segments keep their net."""
    return LayoutPlan(
        source=LayoutSource(circuit_sha256=HASH, presentation_sha256=HASH),
        parts=[
            LayoutPart(part_id="R11", symbol_ref=RESISTOR, symbol_hash=HASH,
                       x=100.0, y=400.0, rotation=0.0, reference="R11"),
            LayoutPart(part_id="R12", symbol_ref=RESISTOR, symbol_hash=HASH,
                       x=400.0, y=300.0, rotation=0.0, reference="R12"),
        ],
        segments=[
            LayoutSegment(net="VIN", points=[(100.0, 450.0), (100.0, 500.0)]),
            LayoutSegment(net="MID", points=[(100.0, 350.0), (400.0, 350.0)]),
            LayoutSegment(net="GND", points=[(400.0, 250.0), (400.0, 200.0)]),
        ],
        junctions=[],
        labels=(
            [LayoutLabel(net="MID", text="MID", x=350.0, y=350.0,
                         bbox=(335.0, 340.0, 365.0, 360.0))]
            if mid_label else []
        ),
        power_symbols=[
            LayoutPowerSymbol(symbol_ref="PWR-VIN", symbol_hash=HASH, net="VIN",
                              x=100.0, y=500.0, rotation=0.0),
            LayoutPowerSymbol(symbol_ref="PWR-GND", symbol_hash=HASH, net="GND",
                              x=400.0, y=200.0, rotation=0.0),
        ],
        texts=[
            LayoutText(kind="reference", text="R11", part_id="R11",
                       x=75.0, y=420.0, bbox=(60.0, 410.0, 90.0, 430.0)),
            LayoutText(kind="value", text="1k", part_id="R11",
                       x=75.0, y=380.0, bbox=(60.0, 370.0, 90.0, 390.0)),
            LayoutText(kind="reference", text="R12", part_id="R12",
                       x=425.0, y=320.0, bbox=(410.0, 310.0, 440.0, 330.0)),
            LayoutText(kind="value", text="1k", part_id="R12",
                       x=425.0, y=280.0, bbox=(410.0, 270.0, 440.0, 290.0)),
        ],
    )


def _document(before: LayoutPlan | None = None) -> dict:
    return _document_v4(before)


def _circuit_for_v4():
    """R11/R12 in the divider's own names, not the 053b R1/R2."""
    from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart

    return CircuitSpec(
        parts=[
            SpecPart(id="R11", symbol_ref=RESISTOR, value="1k"),
            SpecPart(id="R12", symbol_ref=RESISTOR, value="1k"),
        ],
        nets=[
            SpecNet(id="VIN", cls="power", members=["R11.1"]),
            SpecNet(id="MID", cls="signal", members=["R11.2", "R12.1"]),
            SpecNet(id="GND", cls="gnd", members=["R12.2"]),
        ],
        nc=[],
    )


def _presentation_for_v4():
    from boardwise.core.presentationspec import PresentationModule, PresentationSpec

    return PresentationSpec(
        modules=[PresentationModule(id="main", parts=["R11", "R12"], role="divider")],
        grammar_ref="voltage-divider",
        user_locks=[],
    )


def _document_v4(before: LayoutPlan | None = None) -> dict:
    before = before or _before_layout()
    before.target.page_uuid = "page-1"
    return {
        "schema": aa.AFTER_INPUT_SCHEMA,
        "beforeLayout": (before or _before_layout()).to_jsonable(),
        "circuit": _circuit_for_v4().to_jsonable(),
        "presentation": _presentation_for_v4().to_jsonable(),
        "profiles": [PROFILE.to_jsonable()],
        "wireIndices": {"v1": 0, "m1": 1},
        "labelIndices": dict(LABEL_INDICES),
        "flagIndices": {"VINFLAG": 0},
        "pinTips": {
            key: {number: list(point) for number, point in table.items()}
            for key, table in PIN_TIPS.items()
        },
        "pageBox": list(PAGE),
        "keepouts": [],
    }


def _group() -> list[mb.Part]:
    return [
        mb.Part(designator="R11", primitive_id="p-R11", x=100.0, y=400.0,
                rotation=0.0, at=(100.0, 400.0)),
    ]


def _plan_direct(*, decisions=None, dx=150.0, dy=0.0, geometry=None):
    geometry = geometry or LIVE_PAGE
    group = _group()
    pins = {"R11": LIVE_PINS["p-R11"]}
    ops = mb.plan_attachments(
        geometry, group, pins, dx, dy, decisions if decisions is not None else DECISIONS,
        page_pins={"R11": dict(LIVE_PINS["p-R11"]),
                   "R12": dict(LIVE_PINS["p-R12"])},
    )
    wires = mb.plan_wires(
        geometry, group, pins, dx, dy, attachment_ops=ops,
        page_pins={"R11": dict(LIVE_PINS["p-R11"]),
                   "R12": dict(LIVE_PINS["p-R12"])},
    )
    return move_block_plan(
        PlanSource(page_uuid="page-1"),
        moves=[PlanMove(designator="R11", primitive_id="p-R11",
                        from_at=(100.0, 400.0), from_rotation=0.0,
                        to_at=(100.0 + dx, 400.0 + dy))],
        wire_ops=[mb.wire_op_from(item) for item in wires],
        islands=[], designators=["R11"], dx=dx, dy=dy,
        attachment_ops=ops,
    )


# --------------------------------------------------------------------------
# 1. recognition and planning
# --------------------------------------------------------------------------


def test_the_v4_attribute_row_is_a_wire_attr_and_reads_net_from_value():
    rows = {item.primitive_id: item for item in mb.attachments(LIVE_PAGE)}
    attr = rows[MID_ATTR]
    assert attr.kind == "netlabel"
    assert attr.carrier == "wire-attr"
    assert attr.parent_id == MID_WIRE
    assert attr.net == "MID"
    assert attr.at == (350.0, 350.0)
    # The old primitives keep the empty carrier and their coordinate carrier.
    assert rows["VINFLAG"].carrier == ""


def test_plan_accepts_a_centre_wire_attr_keep_and_carries_the_flag():
    ops = {item.primitive_id: item for item in _plan_direct().change.attachment_ops}
    assert set(ops) == {MID_ATTR, "VINFLAG"}
    keep = ops[MID_ATTR]
    assert (keep.kind, keep.net, keep.action) == ("netlabel", "MID", "keep")
    assert keep.wire_id == MID_WIRE
    assert keep.from_at == keep.to_at == (350.0, 350.0)
    flag = ops["VINFLAG"]
    assert (flag.action, flag.to_at) == ("move-with-group", (250.0, 500.0))


def test_wire_attr_move_with_group_is_a_named_refusal():
    with pytest.raises(mb.MoveRefused) as caught:
        _plan_direct(decisions={"VINFLAG": "move-with-group",
                                MID_ATTR: "move-with-group"})
    assert "wire-carried Name ATTR" in str(caught.value)
    assert "第一版具名拒绝" in str(caught.value)


def test_old_primitive_keep_still_requires_the_far_endpoint():
    page = json.loads(json.dumps(LIVE_PAGE))
    page["netlabels"] = [
        {"primitiveId": "OLDLABEL",
         "state": {"Net": "MID", "X": 100.0, "Y": 350.0}},
    ]
    with pytest.raises(mb.MoveRefused) as caught:
        _plan_direct(decisions={"VINFLAG": "move-with-group",
                                "OLDLABEL": "keep"}, geometry=page)
    assert "far endpoint" in str(caught.value)


def test_wire_attr_keep_is_refused_when_the_text_is_off_the_drawn_run():
    page = json.loads(json.dumps(LIVE_PAGE))
    page["netlabels"][0]["state"]["Y"] = 370.0
    with pytest.raises(mb.MoveRefused) as caught:
        _plan_direct(decisions={"VINFLAG": "move-with-group", MID_ATTR: "keep"},
                     geometry=page)
    assert "drawn run" in str(caught.value)


def test_straight_route_hint_produces_the_requested_boundary_segment():
    group = _group()
    pins = {"R11": LIVE_PINS["p-R11"]}
    ops = mb.plan_attachments(
        LIVE_PAGE, group, pins, 150.0, 0.0, DECISIONS,
        page_pins={"R11": dict(LIVE_PINS["p-R11"]),
                   "R12": dict(LIVE_PINS["p-R12"])},
    )
    wires = mb.plan_wires(
        LIVE_PAGE, group, pins, 150.0, 0.0,
        attachment_ops=ops,
        page_pins={"R11": dict(LIVE_PINS["p-R11"]),
                   "R12": dict(LIVE_PINS["p-R12"])},
        wire_routes={MID_WIRE: "straight"},
    )
    mid = next(item for item in wires if item.primitive_id == MID_WIRE)
    assert mid.points_after == ((250.0, 350.0), (400.0, 350.0))


def test_straight_route_rejects_an_unknown_strategy_or_wire():
    group = _group()
    pins = {"R11": LIVE_PINS["p-R11"]}
    ops = mb.plan_attachments(
        LIVE_PAGE, group, pins, 150.0, 0.0, DECISIONS,
        page_pins={"R11": dict(LIVE_PINS["p-R11"]),
                   "R12": dict(LIVE_PINS["p-R12"])},
    )
    with pytest.raises(mb.MoveRefused, match="only 'straight'"):
        mb.plan_wires(
            LIVE_PAGE, group, pins, 150.0, 0.0,
            attachment_ops=ops,
            page_pins={"R11": dict(LIVE_PINS["p-R11"]),
                       "R12": dict(LIVE_PINS["p-R12"])},
            wire_routes={MID_WIRE: "detour"},
        )
    with pytest.raises(mb.MoveRefused, match="not touched"):
        mb.plan_wires(
            LIVE_PAGE, group, pins, 150.0, 0.0,
            attachment_ops=ops,
            page_pins={"R11": dict(LIVE_PINS["p-R11"]),
                       "R12": dict(LIVE_PINS["p-R12"])},
            wire_routes={"missing": "straight"},
        )


# --------------------------------------------------------------------------
# 2. the fake live chain: plan + after proof + apply
# --------------------------------------------------------------------------


def _write(tmp_path, payload, name):
    path = tmp_path / name
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _work(tmp_path, after_path) -> object:
    work = aa.propose_agent_adjusted_move(
        {
            "schema": aa.EVIDENCE_SCHEMA,
            "source": "page:P9",
            "pageGroups": [{"instances": [{
                "designator": "R11", "partId": "p-R11",
                "pageUuid": "page-1", "page": "P9",
            }]}],
        },
        ["R11"], 150, 0, "Free the lane.",
        attachment_decisions=DECISIONS, after_input=str(after_path),
    )
    return _write(tmp_path, work, "work.json")


def _prepare_plan(tmp_path, monkeypatch):
    planning = _FakeBridge(geometry=[LIVE_PAGE], pins=LIVE_PINS,
                           netlists=[PLAIN_NETS])
    _stub_bridge(monkeypatch, planning)
    _stub_export(monkeypatch, [_model(components=[("R11", ("", "")),
                                                  ("R12", ("", ""))])])
    after_input = _write(tmp_path, _document_v4(), "after-input.json")
    work = _work(tmp_path, after_input)
    out = tmp_path / "plan.json"
    code = cli.main([
        "edit", "plan", "--move", "--designators", "R11",
        "--dx", "150", "--dy", "0", "-o", str(out),
        "--json", str(tmp_path / "plan-result.json"), "--work-order", str(work),
    ])
    assert code == 0, "the planner refused the V4 after input"
    assert out.with_suffix(".after.json").exists()
    return out


def _new_wire_id(primitive_id: str) -> str:
    return f"{primitive_id}-new"


def _after_page(plan, *, attr_at=(300.0, 350.0), extra_attr=False,
                rename_flag=False, move_to_target=True,
                flag_at=(250.0, 500.0)) -> dict:
    """The page after R11 (+150, 0), built from the plan's own point rows."""
    wires = []
    for item in plan.change.wire_ops:
        state = {"Line": [c for point in item.points_after for c in point],
                 "Net": item.net}
        wires.append({"primitiveId": _new_wire_id(item.primitive_id),
                      "state": state})
    if not any(item.primitive_id == GND_WIRE for item in plan.change.wire_ops):
        wires.append({"primitiveId": GND_WIRE,
                      "state": {"Line": [400.0, 250.0, 400.0, 200.0],
                                "Net": ""}})
    target = (350.0, 350.0) if move_to_target else tuple(attr_at)
    netlabels = [
        {"primitiveId": "MIDATTR-NEW",
         "state": {"PrimitiveType": "Attribute", "X": target[0], "Y": target[1],
                   "Rotation": None, "Key": "Name", "Value": "MID",
                   "KeyVisible": False, "ValueVisible": True,
                   "ParentPrimitiveId": _new_wire_id(MID_WIRE)}},
    ]
    if extra_attr:
        netlabels.append(
            {"primitiveId": "EXTRA-ATTR",
             "state": {"PrimitiveType": "Attribute", "X": 420.0, "Y": 200.0,
                       "Rotation": None, "Key": "Name", "Value": "OTHER",
                       "ValueVisible": True,
                       "ParentPrimitiveId": GND_WIRE}})
    page = {
        "components": [
            {"primitiveId": "p-R11",
             "state": {"Designator": "R11", "X": 250.0, "Y": 400.0,
                       "Rotation": 0.0, "ComponentType": "part"}},
            {"primitiveId": "p-R12",
             "state": {"Designator": "R12", "X": 400.0, "Y": 300.0,
                       "Rotation": 0.0, "ComponentType": "part"}},
            {"primitiveId": "OTHERFLAG" if rename_flag else "VINFLAG-NEW",
             "state": {"ComponentType": "netflag", "X": flag_at[0], "Y": flag_at[1],
                       "Rotation": 0.0, "Net": "VIN", "Name": "VIN",
                       "Component": {"name": "Power-5V"}}},
            {"primitiveId": "GNDFLAG",
             "state": {"ComponentType": "netflag", "X": 400.0, "Y": 200.0,
                       "Rotation": 0.0, "Net": "GND", "Name": "GND"}},
            {"primitiveId": "sheet-1",
             "state": {"ComponentType": "sheet", "Designator": "", "X": 0, "Y": 0}},
        ],
        "wires": wires,
        "netlabels": netlabels,
        "bboxes": dict(LIVE_PAGE["bboxes"]),
        "meta": dict(LIVE_PAGE["meta"]),
    }
    return page


def _attr_row(x=300.0, y=350.0, *, parent=None, value="MID", pid="MIDATTR-NEW"):
    return {"primitiveId": pid, "key": "Name", "value": value,
            "parentPrimitiveId": parent or _new_wire_id(MID_WIRE),
            "x": x, "y": y, "rotation": 0.0, "valueVisible": True,
            "keyVisible": False}


class _WireAttrBridge(_FakeBridge):
    """The 037 fake plus the attribute listing / move the recovery needs."""

    def __init__(self, *, attr_rows, attr_mode="ok", **kwargs):
        super().__init__(**kwargs)
        self.attr_rows = [dict(row) for row in attr_rows]
        self.attr_mode = attr_mode

    async def call(self, action, params=None, **route):
        params = params or {}
        if action == "sch.list_attributes":
            self.calls.append(action)
            parent = params.get("parentPrimitiveId")
            rows = [dict(row) for row in self.attr_rows
                    if not parent or row.get("parentPrimitiveId") == parent]
            return {"attributes": rows}
        if action == "sch.move_attribute":
            self.calls.append(action)
            self.writes.append((action, params))
            row = next((item for item in self.attr_rows
                        if item.get("primitiveId") == params.get("primitiveId")), None)
            if self.attr_mode == "refused":
                return {"applied": False, "mismatched": ["x"]}
            if row is not None:
                row["x"], row["y"] = params["x"], params["y"]
            after = {"x": params["x"], "y": params["y"], "key": "Name",
                     "value": params.get("expectedValue")}
            if self.attr_mode == "wrong-after":
                after["x"] = params["x"] + 10.0
            return {"applied": True, "after": after}
        if action == "sch.place_power":
            self.calls.append(action)
            self.writes.append((action, params))
            return {"uuid": "VINFLAG-NEW", "landed": True,
                    "requested": params,
                    "readback": {"net": params.get("net"), "x": params.get("x"),
                                 "y": params.get("y"), "verified": True}}
        if action == "sch.place_wire":
            self.calls.append(action)
            self.writes.append((action, params))
            net = params.get("net")
            if net == "MID":
                return {"uuid": _new_wire_id(MID_WIRE)}
            return {"uuid": _new_wire_id(VIN_WIRE)}
        return await super().call(action, params, **route)


def _apply(monkeypatch, tmp_path, plan_path, *, after_page, attr_rows,
           attr_mode="ok"):
    bridge = _WireAttrBridge(
        geometry=[LIVE_PAGE, after_page], pins=LIVE_PINS,
        netlists=[PLAIN_NETS, PLAIN_NETS], attr_rows=attr_rows,
        attr_mode=attr_mode,
    )
    _stub_bridge(monkeypatch, bridge)
    _stub_export(monkeypatch, [
        _model(components=[("R11", ("", "")), ("R12", ("", ""))]),
        _model(components=[("R11", ("", ""))]),
    ])
    result = tmp_path / "apply.json"
    code = cli.main(["edit", "apply", str(plan_path), "--json", str(result)])
    report = json.loads(result.read_text(encoding="utf-8")) if result.exists() else {}
    return code, bridge, report


def _actions(bridge):
    return [action for action, _params in bridge.writes]


def test_apply_moves_the_part_and_flag_and_restores_the_new_attr_id(monkeypatch,
                                                                    tmp_path):
    plan_path = _prepare_plan(tmp_path, monkeypatch)
    plan = _load_plan(plan_path)
    after = _after_page(plan)
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan_path, after_page=after,
        attr_rows=[_attr_row(300.0, 350.0)],
    )
    assert code == 0, report.get("notes")
    assert _actions(bridge)[:3] == [
        "sch.modify_primitive", "sch.delete_primitives", "sch.delete_primitives",
    ]
    assert _actions(bridge).count("sch.move_attribute") == 1
    assert _actions(bridge).count("sch.doc.save") == 1
    row = next(item for item in report["attachmentOps"]
               if item["primitiveId"] == MID_ATTR)
    assert row["carrier"] == "wire-attr"
    assert row["replacementId"] == "MIDATTR-NEW"
    assert report["range"]["attachmentsReplaced"][0]["from"] == MID_ATTR
    assert report["range"]["attachmentsReplaced"][0]["to"] == "MIDATTR-NEW"
    assert report["range"]["attachmentsUnexpectedVanished"] == []
    assert report["range"]["attachmentsUnexpectedAppeared"] == []


def _load_plan(path):
    from boardwise.core.changeplan import ChangePlan

    return ChangePlan.load(path)


def test_an_attr_already_at_the_target_takes_zero_move_attribute(monkeypatch,
                                                                  tmp_path):
    plan_path = _prepare_plan(tmp_path, monkeypatch)
    plan = _load_plan(plan_path)
    after = _after_page(plan)
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan_path, after_page=after,
        attr_rows=[_attr_row(350.0, 350.0)],
    )
    assert code == 0, report.get("notes")
    assert "sch.move_attribute" not in _actions(bridge)
    row = next(item for item in report["attachmentOps"]
               if item["primitiveId"] == MID_ATTR)
    assert row["replacementId"] == "MIDATTR-NEW"


@pytest.mark.parametrize(
    "attr_rows, mode, reason",
    [
        ([_attr_row(300.0, 350.0, pid="A1"),
          _attr_row(300.0, 350.0, pid="A2")], "ok", "wire_attr_ambiguous"),
        ([], "ok", "wire_attr_not_found"),
        ([_attr_row(300.0, 350.0)], "refused", "wire_attr_move_refused"),
        ([_attr_row(300.0, 350.0)], "wrong-after", "wire_attr_move_refused"),
    ],
)
def test_attr_recovery_refuses_and_never_saves(monkeypatch, tmp_path,
                                               attr_rows, mode, reason):
    plan_path = _prepare_plan(tmp_path, monkeypatch)
    plan = _load_plan(plan_path)
    after = _after_page(plan)
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan_path, after_page=after,
        attr_rows=attr_rows, attr_mode=mode,
    )
    assert code == 2, report.get("notes")
    assert report["reason"] == reason
    assert "sch.doc.save" not in _actions(bridge)


# --------------------------------------------------------------------------
# 3. postcondition / range only allow the unique planned replacement
# --------------------------------------------------------------------------


def test_a_duplicate_wire_attr_makes_the_postcondition_fail(monkeypatch, tmp_path):
    plan_path = _prepare_plan(tmp_path, monkeypatch)
    plan = _load_plan(plan_path)
    after = _after_page(plan)
    after["netlabels"].append(dict(after["netlabels"][0] | {
        "primitiveId": "MIDATTR-COPY",
        "state": dict(after["netlabels"][0]["state"] | {"X": 350.0, "Y": 350.0}),
    }))
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan_path, after_page=after,
        attr_rows=[_attr_row(300.0, 350.0)],
    )
    assert code == 3, report.get("notes")
    assert report["reason"] == "verification_disagrees"
    assert any("exactly one ATTR" in item
               for item in report["verification"]["canvas"]), report["verification"]
    assert "sch.doc.save" not in _actions(bridge)


def test_an_extra_name_attr_fails_the_replacement_only_range(monkeypatch, tmp_path):
    plan_path = _prepare_plan(tmp_path, monkeypatch)
    plan = _load_plan(plan_path)
    after = _after_page(plan, extra_attr=True)
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan_path, after_page=after,
        attr_rows=[_attr_row(300.0, 350.0)],
    )
    assert code == 2, report.get("notes")
    assert report["reason"] == "range_attachment_diff"
    assert report["range"]["attachmentsUnexpectedAppeared"] == ["EXTRA-ATTR"]
    assert "sch.doc.save" not in _actions(bridge)


def test_a_netflag_replacement_off_the_planned_point_still_fails(monkeypatch,
                                                                 tmp_path):
    """700T4: a netflag may change id, but only the unique proven replacement."""
    plan_path = _prepare_plan(tmp_path, monkeypatch)
    plan = _load_plan(plan_path)
    after = _after_page(plan, flag_at=(250.0, 510.0))
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan_path, after_page=after,
        attr_rows=[_attr_row(300.0, 350.0)],
    )
    assert code == 3, report.get("notes")
    assert any("VINFLAG" in item and "found 0" in item
               for item in report["verification"]["canvas"]), report["verification"]
    assert "sch.doc.save" not in _actions(bridge)


# --------------------------------------------------------------------------
# 4. layout_after_move: unnamed host wires map through their flags only
# --------------------------------------------------------------------------


def _unnamed_plan(*, gnd=False):
    wire_ops = [
        PlanWireOp(primitive_id=VIN_WIRE, kind="redraw", net="",
                   points_before=[(100.0, 450.0), (100.0, 500.0)],
                   points_after=[(250.0, 450.0), (250.0, 500.0)]),
    ]
    attachment_ops = [
        PlanAttachmentOp(
            primitive_id="VINFLAG", wire_id=VIN_WIRE, kind="netflag", net="VIN",
            action="keep", from_at=(100.0, 500.0), from_rotation=0.0,
            to_at=(100.0, 500.0),
        ),
    ]
    if gnd:
        wire_ops.append(PlanWireOp(
            primitive_id=GND_WIRE, kind="redraw", net="",
            points_before=[(400.0, 250.0), (400.0, 200.0)],
            points_after=[(400.0, 250.0), (400.0, 200.0)],
        ))
        attachment_ops.append(PlanAttachmentOp(
            primitive_id="GNDFLAG", wire_id=GND_WIRE, kind="netflag", net="GND",
            action="keep", from_at=(400.0, 200.0), from_rotation=0.0,
            to_at=(400.0, 200.0),
        ))
    return move_block_plan(
        PlanSource(page_uuid="page-1"),
        moves=[PlanMove(designator="R11", primitive_id="p-R11",
                        from_at=(100.0, 400.0), from_rotation=0.0,
                        to_at=(250.0, 400.0))],
        wire_ops=wire_ops, islands=[], designators=["R11"], dx=150.0, dy=0.0,
        attachment_ops=attachment_ops,
    )


def test_layout_after_keeps_the_logical_net_for_unnamed_v_in_and_gnd():
    after = mb.layout_after_move(
        _before_layout(), _unnamed_plan(gnd=True),
        wire_indices={"v1": 0, "g1": 2},
        pin_tips={key: dict(value) for key, value in PIN_TIPS.items()},
        label_indices={}, flag_indices={"VINFLAG": 0, "GNDFLAG": 1},
    )
    assert [segment.net for segment in after.segments] == ["VIN", "MID", "GND"]


def test_the_unnamed_mapping_needs_the_same_named_flag_on_the_run():
    before = _before_layout()
    # positive: the VIN flag sits on the VIN run
    assert mb._unnamed_host_wire_proved(before, before.segments[0]) is True
    # no flag at all
    before.power_symbols = [before.power_symbols[1]]
    assert mb._unnamed_host_wire_proved(before, before.segments[0]) is False
    # a flag of another name
    before = _before_layout()
    before.power_symbols[0].net = "GND"
    assert mb._unnamed_host_wire_proved(before, before.segments[0]) is False


def test_layout_after_refuses_an_unnamed_wire_with_the_wrong_flag_name():
    before = _before_layout()
    before.power_symbols[0].net = "GND"
    before.power_symbols[1].net = "GND"
    with pytest.raises(mb.MoveRefused) as caught:
        mb.layout_after_move(
            before, _unnamed_plan(gnd=True),
            wire_indices={"v1": 0, "g1": 2},
            pin_tips={key: dict(value) for key, value in PIN_TIPS.items()},
            label_indices={}, flag_indices={"VINFLAG": 0, "GNDFLAG": 1},
        )
    assert "stale" in str(caught.value)


# --------------------------------------------------------------------------
# 5. the after proof with the measured V4 shape recomputes
# --------------------------------------------------------------------------


def test_the_after_proof_recomputes_with_unnamed_v_in_and_a_centre_mid():
    plan = _plan_direct()
    plan.source.page_uuid = "page-1"
    plan_path = None
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as folder:
        plan_path = Path(folder) / "plan.json"
        plan.dump(plan_path)
        proof = aa.build_after_proof(plan, _document_v4(), plan_path)
        assert proof["review"]["ok"] is True, proof["review"]
        assert aa.verify_after_proof(plan, proof, plan_path) is None
        # the live rows are unnamed, the after plan keeps the logical names
        assert [row.net for row in plan.change.wire_ops] == ["", "MID"]
        after = LayoutPlan.from_dict(proof["afterLayout"])
        assert after.segments[0].net == "VIN"
        assert after.segments[1].net == "MID"


def test_a_target_on_an_authorized_old_wire_is_free_but_a_foreign_point_is_not():
    page = {
        "components": [
            {"primitiveId": "p-R11",
             "state": {"Designator": "R11", "X": 200.0, "Y": 300.0,
                       "Rotation": 0.0, "ComponentType": "part"}},
            {"primitiveId": "VINFLAG",
             "state": {"ComponentType": "netflag", "X": 150.0, "Y": 300.0,
                       "Rotation": 0.0, "Net": "VIN", "Name": "VIN",
                       "Component": {"name": "Power-5V"}}},
        ],
        "wires": [
            {"primitiveId": "v1", "state": {
                "Line": [180.0, 300.0, 150.0, 300.0], "Net": ""}},
        ],
        "netlabels": [],
        "bboxes": {},
        "meta": {},
    }
    group = [mb.Part(designator="R11", primitive_id="p-R11", x=200.0, y=300.0,
                     rotation=0.0, at=(200.0, 300.0))]
    attachment = PlanAttachmentOp(
        primitive_id="VINFLAG", wire_id="v1", kind="netflag", net="VIN",
        action="move-with-group", from_at=(150.0, 300.0), from_rotation=0.0,
        to_at=(100.0, 300.0),
    )
    wire = PlanWireOp(
        primitive_id="v1", kind="redraw", net="",
        points_before=[(180.0, 300.0), (150.0, 300.0)],
        points_after=[(130.0, 300.0), (100.0, 300.0)],
    )
    # R11 lands on the VIN flag/wire point that this very plan vacates.
    mb.check_target_free(
        page, group, -50.0, 0.0,
        attachment_ops=[attachment], wire_ops=[wire],
    )
    page["wires"].append(
        {"primitiveId": "foreign", "state": {
            "Line": [150.0, 302.0, 180.0, 302.0], "Net": "OTHER"}},
    )
    with pytest.raises(mb.MoveRefused, match="occupied"):
        mb.check_target_free(
            page, group, -50.0, 0.0,
            attachment_ops=[attachment], wire_ops=[wire],
        )


def test_layout_after_accepts_a_whole_two_point_wire_reversed():
    plan = _unnamed_plan(gnd=True)
    plan.change.wire_ops[0].points_before = [(100.0, 500.0), (100.0, 450.0)]
    after = mb.layout_after_move(
        _before_layout(), plan,
        wire_indices={"v1": 0, "g1": 2},
        pin_tips={key: dict(value) for key, value in PIN_TIPS.items()},
        label_indices={}, flag_indices={"VINFLAG": 0, "GNDFLAG": 1},
    )
    assert after.segments[0].net == "VIN"


def test_layout_after_still_refuses_three_point_reordering():
    before = _before_layout()
    before.segments[0].points = [(100.0, 450.0), (100.0, 475.0), (100.0, 500.0)]
    plan = _unnamed_plan()
    plan.change.wire_ops[0].points_before = [
        (100.0, 500.0), (100.0, 475.0), (100.0, 450.0),
    ]
    with pytest.raises(mb.MoveRefused, match="stale wire points"):
        mb.layout_after_move(
            before, plan, wire_indices={"v1": 0},
            pin_tips={key: dict(value) for key, value in PIN_TIPS.items()},
            label_indices={}, flag_indices={"VINFLAG": 0},
        )


def test_replacement_matching_accepts_a_reversed_two_point_redraw():
    plan = _plan_direct()
    after = _after_page(plan)
    wire = next(item for item in after["wires"]
                if item["primitiveId"] == _new_wire_id(MID_WIRE))
    line = wire["state"]["Line"]
    wire["state"]["Line"] = [line[2], line[3], line[0], line[1]]
    keep = next(item for item in plan.change.attachment_ops
                if item.primitive_id == MID_ATTR)
    candidates = mb.wire_attr_replacements(after, plan.change.wire_ops, keep)
    assert [item.primitive_id for item in candidates] == ["MIDATTR-NEW"]
