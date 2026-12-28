"""E2 (draw-bb47-1228): direct 1:1 labels, horizontal flag `Name` moves, 543I exit.

Offline only: no daemon, no socket, no real EasyEDA host. End-to-end `draw apply`
cases run against the 054/534R in-memory fake editor.
"""
from __future__ import annotations

import asyncio
import json
import socket

import pytest

import boardwise.cli as cli
from boardwise.core import textmetrics
from boardwise.core.changeplan import (
    ChangePlan,
    ChangePlanError,
    PlanAttributeMove,
)
from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.layoutplan import (
    TEXT_MODE_NATIVE,
    LayoutLabel,
    LayoutPart,
    LayoutPlan,
    LayoutPowerSymbol,
    LayoutSegment,
    LayoutSource,
    label_wire_indices,
)
from boardwise.core.presentationspec import (
    TEXT_PLACEMENT_NATIVE,
    PresentationSpec,
)
from boardwise.core.symbolprofile import (
    SymbolPin,
    SymbolProfile,
    flag_glyph_box,
)
from boardwise.engines import drawapply

import test_054_draw_cli as base
import test_534r_attribute_moves as attr_mod


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network/daemon access forbidden in test_direct_flag_1228")

    monkeypatch.setenv("BOARDWISE_NO_AUTO_DAEMON", "1")
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(cli, "_open_cli", forbidden, raising=False)


PAGE_BOX = (0.0, 0.0, 800.0, 600.0)


def _profiles() -> dict[str, SymbolProfile]:
    profiles = [
        SymbolProfile(
            symbol_ref="R_TEST", title="R", body=(-10.0, -5.0, 10.0, 5.0),
            pins=[
                SymbolPin(number="1", tip=(-20.0, 0.0), direction="left", length=10.0),
                SymbolPin(number="2", tip=(20.0, 0.0), direction="right", length=10.0),
            ],
        ),
        SymbolProfile(
            symbol_ref="PWR-VBUS_OUT", title="Power-VBUS_OUT",
            body=(-5.0, 0.0, 5.0, 10.0), pins=[],
        ),
        SymbolProfile(
            symbol_ref="PWR-GND", title="Ground-GND",
            body=(-10.0, 0.0, 10.0, 19.0), pins=[],
        ),
    ]
    return {p.symbol_ref: p for p in profiles}


def _circuit() -> CircuitSpec:
    return CircuitSpec(
        parts=[
            SpecPart(id="R1", symbol_ref="R_TEST", value="10k", lcsc="C1001"),
            SpecPart(id="R2", symbol_ref="R_TEST", value="10k", lcsc="C1001"),
        ],
        nets=[
            SpecNet(id="SIG", cls="signal", members=["R1.2", "R2.1"]),
            SpecNet(id="VBUS_OUT", cls="power", members=["R1.1"]),
            SpecNet(id="GND", cls="gnd", members=["R2.2"]),
        ],
    )


def _layout(*, label_bbox=(122.0, 301.0, 158.0, 311.0)) -> LayoutPlan:
    book = _profiles()
    r_hash = book["R_TEST"].geometry_hash()
    p_hash = book["PWR-VBUS_OUT"].geometry_hash()
    g_hash = book["PWR-GND"].geometry_hash()
    return LayoutPlan(
        source=LayoutSource(circuit_sha256="a" * 64, presentation_sha256="b" * 64),
        parts=[
            LayoutPart(part_id="R1", symbol_ref="R_TEST", symbol_hash=r_hash, x=100.0, y=300.0),
            LayoutPart(part_id="R2", symbol_ref="R_TEST", symbol_hash=r_hash, x=300.0, y=300.0),
        ],
        segments=[
            # Carrier: starts at R1.2 tip (120, 300); label anchor lies at its near end.
            LayoutSegment(net="SIG", points=[(120.0, 300.0), (165.0, 300.0)]),
            # Connected continuation at (165, 300): NOT a carrier (purpose=""), and
            # belongs to the same continuous run so 543I statement 2 does not apply.
            LayoutSegment(net="SIG", points=[(165.0, 300.0), (165.0, 335.0)]),
        ],
        labels=[LayoutLabel(
            net="SIG", text="SIG", bbox=label_bbox, x=120.0, y=300.0,
            text_mode=TEXT_MODE_NATIVE,
        )],
        power_symbols=[
            LayoutPowerSymbol(
                symbol_ref="PWR-VBUS_OUT", symbol_hash=p_hash, net="VBUS_OUT",
                x=200.0, y=400.0, rotation=90.0,
            ),
            LayoutPowerSymbol(
                symbol_ref="PWR-GND", symbol_hash=g_hash, net="GND",
                x=300.0, y=400.0, rotation=0.0,
            ),
            LayoutPowerSymbol(
                symbol_ref="PWR-VBUS_OUT", symbol_hash=p_hash, net="VBUS_OUT",
                x=400.0, y=400.0, rotation=270.0,
            ),
        ],
        route="agent-adjusted",
    )


def _direct_plan(*, text_placement=TEXT_PLACEMENT_NATIVE, label_bbox=(122.0, 301.0, 158.0, 311.0)):
    presentation = (
        PresentationSpec(text_placement=text_placement)
        if text_placement else PresentationSpec()
    )
    return drawapply.agent_direct_plan(
        _layout(label_bbox=label_bbox), _circuit(), presentation, _profiles(),
        page_box=PAGE_BOX,
    )


# ------------------------------------------------------------ (1) no fallback
def test_agent_direct_plan_with_labels_never_calls_module_plan(monkeypatch):
    def forbidden_module_plan(*args, **kwargs):
        raise AssertionError("agent_direct_plan fell back to module_plan")

    monkeypatch.setattr(drawapply, "module_plan", forbidden_module_plan)
    layout = _layout()
    assert label_wire_indices(layout) == frozenset({0})
    plan = _direct_plan()

    wires = plan.change.draw_wires
    assert len(wires) == len(layout.segments)
    for wire, segment in zip(wires, layout.segments):
        assert wire.net == segment.net
        assert [tuple(p) for p in wire.points] == [tuple(p) for p in segment.points]
    assert wires[0].purpose == drawapply.LABEL_WIRE_PURPOSES[1]
    assert wires[0].purpose == "the wire that carries this net's label"
    assert drawapply.is_label_wire(wires[0])
    assert wires[1].purpose == ""
    assert not drawapply.is_label_wire(wires[1])

    moves = plan.change.attribute_moves
    wire_moves = [m for m in moves if m.owner_kind == "wire"]
    flag_moves = [m for m in moves if m.owner_kind == "flag"]
    assert len(wire_moves) == 1
    wm = wire_moves[0]
    assert (wm.wire_index, wm.role, wm.x, wm.y, wm.align_mode) == (0, "net", 122.0, 301.0, 3)

    # Non-ground flags at power_symbols indices 0 and 2 get horizontal Name moves;
    # GND at index 1 is skipped. built.flags order == draw_flags order 1:1.
    assert [m.flag_index for m in flag_moves] == [0, 2]
    assert [m.role for m in flag_moves] == ["net", "net"]
    for m in flag_moves:
        assert m.move_version == 1
        assert m.rotation == 0
        assert m.align_mode == 3
        assert m.value_visible is None
        flag = plan.change.draw_flags[m.flag_index]
        assert flag.kind == "Power" and flag.net == "VBUS_OUT"
        prof = _profiles()[flag.symbol_ref]
        glyph = flag_glyph_box(prof, rotation=flag.rotation, anchor=(flag.x, flag.y))
        w = textmetrics.render_width(flag.net)
        assert m.x % 5 == 0 and m.y % 5 == 0
        tbox = (m.x, m.y, m.x + w, m.y + 10.0)
        gap_x = max(tbox[0] - glyph[2], glyph[0] - tbox[2], 0.0)
        gap_y = max(tbox[1] - glyph[3], glyph[1] - tbox[3], 0.0)
        assert max(gap_x, gap_y) >= 10.0 - 1e-9

    notes = plan.change.draw_notes
    assert all("fallback" not in n for n in notes)
    assert any(
        n.startswith("agent_direct_plan: direct 1:1")
        and "with native label/flag Name moves" in n
        for n in notes
    )

    payload = plan.to_jsonable()
    assert ChangePlan.from_jsonable(payload).change.attribute_moves == moves


def test_agent_direct_plan_non_native_attr_keeps_automatic_pad_selection_and_flag_moves(monkeypatch):
    called = []
    real_auto = drawapply._automatic_pad_moves

    def spy_auto(*args, **kwargs):
        called.append(1)
        return real_auto(*args, **kwargs)

    monkeypatch.setattr(drawapply, "_automatic_pad_moves", spy_auto)
    plan = _direct_plan(text_placement="")
    assert called == [1]
    moves = plan.change.attribute_moves
    assert [m.owner_kind for m in moves] == ["flag", "flag"]
    assert [m.flag_index for m in moves if m.owner_kind == "flag"] == [0, 2]
    assert plan.change.draw_wires[0].purpose == drawapply.LABEL_WIRE_PURPOSES[1]


# ------------------------------------------------------------ (2) 543I offline
def test_agent_direct_plan_543i_refuses_label_box_beyond_carrier():
    bad_bbox = (210.0, 301.0, 246.0, 311.0)
    with pytest.raises(drawapply.DrawPlanError) as caught:
        _direct_plan(label_bbox=bad_bbox)
    msg = str(caught.value)
    assert "543I" in msg and "SIG" in msg

    # An off-carrier anchor of a native label is refused offline as well.
    layout = _layout()
    layout.labels.append(LayoutLabel(
        net="SIG", text="SIG", bbox=(500.0, 501.0, 540.0, 511.0),
        x=500.0, y=500.0, text_mode=TEXT_MODE_NATIVE,
    ))
    with pytest.raises(drawapply.DrawPlanError):
        drawapply.agent_direct_plan(
            layout, _circuit(),
            PresentationSpec(text_placement=TEXT_PLACEMENT_NATIVE),
            _profiles(), page_box=PAGE_BOX,
        )


# ------------------------------------------------------------ (3) JSON contract
def test_plan_attribute_move_part_wire_bytes_unchanged_and_flag_roundtrip(tmp_path):
    _path, plan = base._plan(tmp_path)
    plan = ChangePlan.from_jsonable(plan.to_jsonable())
    spec_id = plan.change.draw_parts[0].spec_id
    part_move = PlanAttributeMove(
        owner_kind="part", spec_id=spec_id, role="reference", x=280.0, y=335.0,
    )
    wire_move = PlanAttributeMove(
        owner_kind="wire", wire_index=0, role="net",
        x=370.0, y=320.0, align_mode=2,
    )
    plan.change.attribute_moves = [part_move, wire_move]
    rows = plan.to_jsonable()["change"]["attributeMoves"]
    expected_legacy = [
        {"moveVersion": 1, "owner": {"kind": "part", "specId": spec_id},
         "role": "reference", "to": {"x": 280.0, "y": 335.0}},
        {"moveVersion": 1, "owner": {"kind": "wire", "index": 0},
         "role": "net", "to": {"x": 370.0, "y": 320.0, "alignMode": 2}},
    ]
    assert rows == expected_legacy
    assert json.dumps(rows) == json.dumps(expected_legacy)

    flag_move = PlanAttributeMove(
        owner_kind="flag", flag_index=1, role="net",
        x=150.5, y=390.0, rotation=0, align_mode=3,
    )
    plan.change.attribute_moves.append(flag_move)
    dumped = json.loads(json.dumps(plan.to_jsonable()))
    flag_row = dumped["change"]["attributeMoves"][2]
    assert flag_row == {
        "moveVersion": 1,
        "owner": {"kind": "flag", "index": 1},
        "role": "net",
        "to": {"x": 150.5, "y": 390.0, "rotation": 0, "alignMode": 3},
    }
    assert json.dumps(dumped["change"]["attributeMoves"][:2]) == json.dumps(expected_legacy)
    loaded = ChangePlan.from_jsonable(dumped)
    assert loaded.change.attribute_moves == [part_move, wire_move, flag_move]
    assert loaded.change.attribute_moves[2].flag_index == 1


def test_flag_move_json_contract_refusals(tmp_path):
    _path, base_plan = base._plan(tmp_path)
    base_dict = json.loads(json.dumps(base_plan.to_jsonable()))
    assert len(base_dict["change"]["flags"]) == 2

    def load_row(row):
        payload = json.loads(json.dumps(base_dict))
        payload["change"]["attributeMoves"] = [row]
        return ChangePlan.from_jsonable(payload)

    ok_row = {
        "moveVersion": 1, "owner": {"kind": "flag", "index": 0},
        "role": "net", "to": {"x": 10, "y": 20, "rotation": 0, "alignMode": 3},
    }
    loaded = load_row(ok_row)
    assert loaded.change.attribute_moves[0].owner_kind == "flag"
    assert loaded.change.attribute_moves[0].flag_index == 0
    assert loaded.change.attribute_moves[0].to_fields() == {
        "x": 10.0, "y": 20.0, "rotation": 0.0, "alignMode": 3,
    }

    bad_rows = [
        ({**ok_row, "owner": {"kind": "flag", "index": 2}}, "outside this plan"),
        ({**ok_row, "owner": {"kind": "flag", "index": -1}}, "outside this plan"),
        ({**ok_row, "owner": {"kind": "flag", "index": True}}, "integer"),
        ({**ok_row, "owner": {"kind": "flag", "index": "0"}}, "integer"),
        ({**ok_row, "owner": {"kind": "flag", "index": 0, "primitiveId": "p"}}, "primitiveId"),
        ({**ok_row, "role": "value"}, "role"),
        ({**ok_row, "moveVersion": 2, "to": {"valueVisible": False}}, "moveVersion"),
        ({**ok_row, "to": {"x": 1, "valueVisible": False}}, "version 1|moveVersion"),
    ]
    for row, pattern in bad_rows:
        with pytest.raises(ChangePlanError, match=pattern):
            load_row(row)


# ------------------------------------------------------------ (4) flag_name_box
def test_flag_name_box_vertical_unchanged_and_horizontal_axis_centered():
    # 150 re-measured render_width (see test_147): vertical rows keep the exact
    # pre-change formula values and y bands 700..710 / 720..730.
    v_up = textmetrics.flag_name_box(
        (155, 695, 165, 700), (160, 690), "HVDC", axis_up=True,
    )
    assert v_up == textmetrics.flag_name_box(
        (155, 695, 165, 700), (160, 690), "HVDC", axis_up=True, rotation=0,
    )
    assert v_up == (149.8743734729494, 700, 170.1256265270506, 710.0)
    assert (v_up[1], v_up[3]) == (700, 710.0)
    assert (v_up[0] + v_up[2]) / 2.0 == pytest.approx(160.0)

    v_dn = textmetrics.flag_name_box(
        (275, 730, 285, 735), (280, 740), "SEC_12V", axis_up=False,
    )
    assert v_dn == textmetrics.flag_name_box(
        (275, 730, 285, 735), (280, 740), "SEC_12V", axis_up=False, rotation=180,
    )
    assert v_dn == (264.30581500872603, 720.0, 295.69418499127397, 730)
    assert (v_dn[1], v_dn[3]) == (720.0, 730)

    text = "VBUS_OUT"
    w = textmetrics.render_width(text)
    right_box = textmetrics.flag_name_box(
        (200.0, 395.0, 210.0, 405.0), (200.0, 400.0), text, axis_up=False, rotation=None,
    )
    assert right_box == pytest.approx((210.0, 395.0, 210.0 + w, 405.0))
    left_box = textmetrics.flag_name_box(
        (190.0, 395.0, 200.0, 405.0), (200.0, 400.0), text, axis_up=True, rotation=None,
    )
    assert left_box == pytest.approx((190.0 - w, 395.0, 190.0, 405.0))

    tall = textmetrics.flag_name_box(
        (190.0, 395.0, 200.0, 405.0), (200.0, 400.0), text, axis_up=True, rotation=90,
    )
    assert (tall[2] - tall[0]) < (tall[3] - tall[1])


# ------------------------------------------------------------ (5) CLI precheck & apply
def _fake_flag_caller(flag_parent_ids, extra_rows=(), netflag_components=None):
    rows = {
        "attr-flag-0": {
            "primitiveId": "attr-flag-0", "parentPrimitiveId": flag_parent_ids[0],
            "key": "Name", "value": "VBUS_OUT", "x": 10.0, "y": 20.0,
            "rotation": 90, "alignMode": 2, "valueVisible": True,
        },
        "attr-flag-2": {
            "primitiveId": "attr-flag-2", "parentPrimitiveId": flag_parent_ids[2],
            "key": "Name", "value": "VBUS_OUT", "x": 10.0, "y": 20.0,
            "rotation": 270, "alignMode": 2, "valueVisible": True,
        },
        "attr-wire-decoy": {
            "primitiveId": "attr-wire-decoy", "parentPrimitiveId": "w-0",
            "key": "Name", "value": "VBUS_OUT", "x": 10.0, "y": 20.0,
            "rotation": 0, "alignMode": 2, "valueVisible": True,
        },
    }
    for row in extra_rows:
        rows[row["primitiveId"]] = dict(row)
    calls = []

    async def fake_call(action, params=None, reason="", **kwargs):
        params = dict(params or {})
        calls.append((action, params, kwargs))
        if action == "sch.list_attributes":
            parent = params.get("parentPrimitiveId")
            out = [
                dict(r) for r in rows.values()
                if not parent or r.get("parentPrimitiveId") == parent
            ]
            return {"pageUuid": params.get("pageUuid"), "attributes": out, "readErrors": []}
        if action == "sch.geometry":
            return {"components": list(netflag_components or []), "wires": []}
        if action == "sch.move_attribute":
            row = rows.get(params.get("primitiveId"))
            if row is None or row.get("parentPrimitiveId") != params.get("parentPrimitiveId"):
                return {"applied": False, "mismatched": [{"field": "parentPrimitiveId"}]}
            if row.get("key") != params.get("expectedKey") or row.get("value") != params.get("expectedValue"):
                return {"applied": False, "mismatched": [{"field": "expectedValue"}]}
            for k in ("x", "y", "rotation", "alignMode", "valueVisible"):
                if k in params:
                    row[k] = params[k]
            after = {k: row.get(k) for k in ("x", "y", "rotation", "alignMode") if k in params}
            return {"applied": True, "after": after, "mismatched": []}
        raise AssertionError(f"unexpected bridge call {action}")

    return fake_call, calls, rows


def _run_moves(coro):
    return asyncio.run(coro)


def test_cli_execute_flag_moves_passes_parent_and_horizontal_to_fields():
    plan = _direct_plan()
    flag_moves = [m for m in plan.change.attribute_moves if m.owner_kind == "flag"]
    assert len(flag_moves) == 2
    fake_call, calls, rows = _fake_flag_caller(["flag-parent-0", "flag-parent-1", "flag-parent-2"])
    report = {"moves": []}
    notes: list[str] = []
    problems = _run_moves(cli._draw_attribute_moves(
        fake_call, "page-uuid-1", flag_moves, plan.change.draw_parts,
        plan.change.draw_wires, {}, ["w-0", "w-1"], report, notes,
        flags=plan.change.draw_flags, flag_ids=["flag-parent-0", "flag-parent-1", "flag-parent-2"],
    ))
    assert problems == [], problems
    assert len(report["moves"]) == 2 and all(m["applied"] for m in report["moves"])
    assert report["moves"][0]["owner"] == {"kind": "flag", "index": 0}

    move_calls = [p for a, p, _ in calls if a == "sch.move_attribute"]
    assert len(move_calls) == 2
    assert move_calls[0]["parentPrimitiveId"] == "flag-parent-0"
    assert move_calls[0]["primitiveId"] == "attr-flag-0"
    assert move_calls[0]["rotation"] == 0 and move_calls[0]["alignMode"] == 3
    assert move_calls[0]["x"] == flag_moves[0].x and move_calls[0]["y"] == flag_moves[0].y
    assert move_calls[0]["expectedKey"] == "Name"
    assert move_calls[0]["expectedValue"] == "VBUS_OUT"
    assert move_calls[1]["parentPrimitiveId"] == "flag-parent-2"
    assert move_calls[1]["primitiveId"] == "attr-flag-2"
    assert move_calls[1]["rotation"] == 0 and move_calls[1]["alignMode"] == 3
    assert rows["attr-wire-decoy"]["x"] == 10.0
    assert rows["attr-wire-decoy"]["rotation"] == 0

    list_calls = [p for a, p, _ in calls if a == "sch.list_attributes"]
    assert list_calls and all(
        p.get("pageUuid") == "page-uuid-1"
        and p.get("parentPrimitiveId") in ("flag-parent-0", "flag-parent-2")
        for p in list_calls
    )


def test_cli_flag_parent_fallback_unique_xy_and_ambiguity_and_bounds():
    plan = _direct_plan()
    flag_moves = [m for m in plan.change.attribute_moves if m.owner_kind == "flag"]
    f0 = plan.change.draw_flags[0]
    f2 = plan.change.draw_flags[2]
    netflags = [
        {"primitiveId": "nf-0", "state": {"ComponentType": "netflag", "X": f0.x, "Y": f0.y}},
        {"primitiveId": "part-same", "state": {"ComponentType": "part", "X": f0.x, "Y": f0.y}},
        {"primitiveId": "nf-2", "state": {"ComponentType": "netflag", "X": f2.x, "Y": f2.y}},
    ]
    fake_call, calls, rows = _fake_flag_caller(["nf-0", "nf-gnd", "nf-2"], netflag_components=netflags)
    problems = _run_moves(cli._draw_attribute_moves(
        fake_call, "page-uuid-1", flag_moves, plan.change.draw_parts,
        plan.change.draw_wires, {}, [], {"moves": []}, [],
        flags=plan.change.draw_flags, flag_ids=[None, None, None],
    ))
    assert problems == [], problems
    parents = [p["parentPrimitiveId"] for a, p, _ in calls if a == "sch.move_attribute"]
    assert parents == ["nf-0", "nf-2"]

    dup_geometry = netflags + [
        {"primitiveId": "nf-dup", "state": {"ComponentType": "netflag", "X": f0.x, "Y": f0.y}},
    ]
    fake_dup, calls_dup, _ = _fake_flag_caller(["nf-0", "nf-gnd", "nf-2"], netflag_components=dup_geometry)
    probs_dup = _run_moves(cli._draw_attribute_moves(
        fake_dup, "page-uuid-1", [flag_moves[0]], plan.change.draw_parts,
        plan.change.draw_wires, {}, [], {"moves": []}, [],
        flags=plan.change.draw_flags, flag_ids=[None],
    ))
    assert probs_dup
    assert not [1 for a, _, _ in calls_dup if a == "sch.move_attribute"]

    bad_move = PlanAttributeMove(
        owner_kind="flag", flag_index=99, role="net", x=1.0, y=2.0, rotation=0, align_mode=3,
    )
    fake_bad, calls_bad, _ = _fake_flag_caller(["nf-0", "nf-gnd", "nf-2"])
    probs_bad = _run_moves(cli._draw_attribute_moves(
        fake_bad, "page-uuid-1", [bad_move], plan.change.draw_parts,
        plan.change.draw_wires, {}, [], {"moves": []}, [],
        flags=plan.change.draw_flags, flag_ids=["nf-0"],
    ))
    assert probs_bad
    assert not [1 for a, _, _ in calls_bad if a == "sch.move_attribute"]


def test_cli_already_in_place_probe_supports_flag_moves():
    plan = _direct_plan()
    f0, fg, f2 = plan.change.draw_flags
    geometry = {
        "components": [
            {"primitiveId": "nf-0", "state": {"ComponentType": "netflag", "X": f0.x, "Y": f0.y}},
            {"primitiveId": "nf-gnd", "state": {"ComponentType": "netflag", "X": fg.x, "Y": fg.y}},
            {"primitiveId": "nf-2", "state": {"ComponentType": "netflag", "X": f2.x, "Y": f2.y}},
        ],
        "wires": [
            {"primitiveId": "w-page-0", "state": {"Net": "SIG"}},
        ],
    }

    def rows_for_all():
        out = []
        for m in plan.change.attribute_moves:
            if m.owner_kind == "wire":
                out.append({
                    "primitiveId": "row-wire-0", "parentPrimitiveId": "w-page-0",
                    "key": "Name", "value": "SIG", "x": m.x, "y": m.y,
                    "rotation": 0, "alignMode": m.align_mode, "valueVisible": True,
                })
            elif m.owner_kind == "flag":
                pid = {0: "nf-0", 2: "nf-2"}[m.flag_index]
                out.append({
                    "primitiveId": f"row-flag-{m.flag_index}", "parentPrimitiveId": pid,
                    "key": "Name", "value": "VBUS_OUT", "x": m.x, "y": m.y,
                    "rotation": 0, "alignMode": 3, "valueVisible": True,
                })
        return out

    assert cli._draw_attribute_move_problems(
        plan, {"attributes": rows_for_all(), "readErrors": []}, geometry,
    ) == []

    rows = rows_for_all()
    for r in rows:
        if r["primitiveId"] == "row-flag-0":
            r["rotation"] = 90
            r["alignMode"] = 2
    probs = cli._draw_attribute_move_problems(
        plan, {"attributes": rows, "readErrors": []}, geometry,
    )
    assert any("flag #0" in p and "rotation" in p for p in probs), probs

    plan.change.attribute_moves.append(PlanAttributeMove(
        owner_kind="flag", flag_index=7, role="net", x=0.0, y=0.0,
    ))
    probs_oob = cli._draw_attribute_move_problems(
        plan, {"attributes": rows, "readErrors": []}, geometry,
    )
    assert any("flag 下标越界" in p for p in probs_oob), probs_oob


def test_draw_apply_end_to_end_moves_flag_name_horizontally(monkeypatch, tmp_path):
    _path, plan = base._plan(tmp_path)
    plan = ChangePlan.from_jsonable(plan.to_jsonable())
    fidx = next(i for i, f in enumerate(plan.change.draw_flags) if f.kind == "Power")
    flag = plan.change.draw_flags[fidx]
    move = PlanAttributeMove(
        owner_kind="flag", flag_index=fidx, role="net",
        x=flag.x + 35.0, y=flag.y + 12.0, rotation=0, align_mode=3,
    )
    plan.change.attribute_moves = [move]
    plan_path = tmp_path / "flag-move-plan.json"
    plan.dump(plan_path)
    assert ChangePlan.load(plan_path).change.attribute_moves == [move]

    rows = attr_mod._attributes(plan)
    for i, f in enumerate(plan.change.draw_flags):
        rows.append({
            "primitiveId": f"a-flg-{i}", "parentPrimitiveId": f"flag-{i + 1}",
            "key": "Name", "value": f.net, "x": f.x, "y": f.y - 15,
            "rotation": 90, "alignMode": 2, "valueVisible": True,
        })
    editor = attr_mod._AttrEditor(
        exists=False, attributes=rows,
        netlists=[{"components": {}}, base._live_netlist_for(plan)],
    )
    code, payload = attr_mod._apply(
        monkeypatch, tmp_path, editor, plan_path, "flag-apply.json",
    )
    assert code == 0, payload
    assert payload["attributeMoves"]["applied"] is True, payload["attributeMoves"]
    entry = payload["attributeMoves"]["moves"][0]
    assert entry["owner"] == {"kind": "flag", "index": fidx}
    assert entry["parentPrimitiveId"] == f"flag-{fidx + 1}"
    assert entry["primitiveId"] == f"a-flg-{fidx}"

    writes = [p for a, p in editor.writes if a == "sch.move_attribute"]
    assert len(writes) == 1
    assert writes[0]["parentPrimitiveId"] == f"flag-{fidx + 1}"
    assert writes[0]["primitiveId"] == f"a-flg-{fidx}"
    assert writes[0]["rotation"] == 0 and writes[0]["alignMode"] == 3
    assert writes[0]["x"] == move.x and writes[0]["y"] == move.y


def test_agent_direct_label_moves_have_rotation_zero_and_merged_wire_parent_fallback():
    plan = _direct_plan()
    wire_moves = [m for m in plan.change.attribute_moves if m.owner_kind == "wire" and m.role == "net"]
    assert wire_moves and all(m.to_fields().get("rotation") == 0 for m in wire_moves)

    from boardwise.core.changeplan import PlanDrawWire
    w0 = PlanDrawWire(net="SIGA", points=((0.0, 0.0), (50.0, 0.0)), purpose="net-label")
    w1 = PlanDrawWire(net="SIGA", points=((200.0, 0.0), (250.0, 0.0)), purpose="net-label")
    m0 = PlanAttributeMove(owner_kind="wire", wire_index=0, role="net", x=30.0, y=5.0, rotation=0, align_mode=3)
    m1 = PlanAttributeMove(owner_kind="wire", wire_index=1, role="net", x=230.0, y=5.0, rotation=0, align_mode=3)
    rows = {
        "attr-A": {"primitiveId": "attr-A", "parentPrimitiveId": "merged-wA", "key": "Name",
                   "value": "SIGA", "x": 10.0, "y": 0.0, "rotation": 90, "alignMode": 1},
        "attr-B": {"primitiveId": "attr-B", "parentPrimitiveId": "merged-wB", "key": "Name",
                   "value": "SIGA", "x": 210.0, "y": 0.0, "rotation": 90, "alignMode": 1},
    }
    geo_wires = [
        {"primitiveId": "merged-wA", "state": {"Line": [[0.0, 0.0], [100.0, 0.0]]}},
        {"primitiveId": "merged-wB", "state": {"Line": [[180.0, 0.0], [260.0, 0.0]]}},
    ]
    calls = []

    async def fake_call(action, params=None, reason="", **kwargs):
        params = dict(params or {})
        calls.append((action, params))
        if action == "sch.list_attributes":
            parent = params.get("parentPrimitiveId")
            out = [dict(r) for r in rows.values() if not parent or r.get("parentPrimitiveId") == parent]
            return {"pageUuid": params.get("pageUuid"), "attributes": out, "readErrors": []}
        if action == "sch.geometry":
            return {"components": [], "wires": geo_wires, "netlabels": []}
        if action == "sch.move_attribute":
            row = rows[params["primitiveId"]]
            assert row["parentPrimitiveId"] == params["parentPrimitiveId"]
            for k in ("x", "y", "rotation", "alignMode"):
                if k in params:
                    row[k] = params[k]
            after = {k: row.get(k) for k in ("x", "y", "rotation", "alignMode")}
            return {"applied": True, "after": after, "mismatched": []}
        raise AssertionError(action)

    report = {"moves": []}
    notes = []
    probs = _run_moves(cli._draw_attribute_moves(
        fake_call, "page-x", [m0, m1], [], [w0, w1], {}, [None, None], report, notes,
    ))
    assert probs == [], probs
    assert rows["attr-A"]["rotation"] == 0 and rows["attr-A"]["x"] == 30.0
    assert rows["attr-B"]["rotation"] == 0 and rows["attr-B"]["x"] == 230.0
    mv = [p for a, p in calls if a == "sch.move_attribute"]
    assert [p["primitiveId"] for p in mv] == ["attr-A", "attr-B"]
    assert [p["parentPrimitiveId"] for p in mv] == ["merged-wA", "merged-wB"]
    assert all(p["rotation"] == 0 for p in mv)

    # Ambiguity guard: two candidate label rows overlapping the same carrier -> refuse, never pick first.
    rows2 = dict(rows)
    rows2["attr-A2"] = dict(rows["attr-A"], primitiveId="attr-A2")
    rows.clear()
    rows.update({k: dict(v, rotation=90, x=10.0) for k, v in rows2.items()})
    calls.clear()
    report2 = {"moves": []}
    probs2 = _run_moves(cli._draw_attribute_moves(
        fake_call, "page-x", [m0], [], [w0], {}, [None], report2, [],
    ))
    assert probs2
    assert not [1 for a, _ in calls if a == "sch.move_attribute"]
