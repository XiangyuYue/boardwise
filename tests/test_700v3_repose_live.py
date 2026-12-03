"""700V3: the work order's optional rotation and the fake live plan/apply.

700V/700V2 closed the offline half: `PlanMove` v2 carries a file-angle
``to.rotation`` and the move-block projection rotates pins, wires, bodies and
part-owned text. What is still missing is the **consumer boundary**:

* a work order has no ``toRotation``, so a pure rotation has no way in and a
  ``(0, 0)`` delta is refused outright;
* ``edit plan --move`` builds every row from the page's **raw** (host) rotation
  and never passes ``to_rotation``, so the 700V2 planner branch is unreachable;
* ``edit apply`` opens its after-proof gate only on ``change.attachmentOps``, so
  a no-attachment v2 plan can write with no proof at all — and it hands the host
  the raw angle instead of the ``editor_pose`` conversion.

Everything here is offline: the bridge is the 037 fake. A real run, saving, the
container, multi-board, CBB/netflag and P5 are **not** covered and are not
claimed.
"""

from __future__ import annotations

import json

import pytest

from boardwise import cli
from boardwise.core.changeplan import ChangePlan
from boardwise.core.geometry import transform_point
from boardwise.core.layoutplan import LayoutSegment
from boardwise.engines import agentadjusted as aa
from boardwise.engines import moveblock as mb
from boardwise.engines.draw import editor_pose

from test_037_moveblock import (
    _BridgeError,
    _FakeBridge,
    _live,
    _model,
    _move_bridge,
    _move_plan,
    _stub_bridge,
    _stub_export,
)
from test_700t_after_proof import LIVE_PAGE, LIVE_PINS, _after_document, _write
from test_700s2_move_after import _before

#: Two readings that share every pin's company (the 037 `islands` reading).
PLAIN_NETS = _live(
    ("R1", {"1": "VIN", "2": "MID"}),
    ("R2", {"1": "MID", "2": "GND"}),
)

#: The one attachment left on a wire the rotation takes off, decided `keep` —
#: the only fate a v2 re-orientation can honour (700T1).
KEEPS = {"VINFLAG": "keep"}

#: R1 (unmirrored) plus a mirrored M1 and a second ordinary part, so the
#: single-part / unmirrored work-order guards have something to refuse.
EVIDENCE = {
    "schema": aa.EVIDENCE_SCHEMA,
    "source": "page:P1",
    "pageGroups": [{"instances": [
        {"designator": "R1", "partId": "p-R1", "pageUuid": "page-1", "page": "P1",
         "rotation": 0.0, "isMirror": False},
        {"designator": "R2", "partId": "p-R2", "pageUuid": "page-1", "page": "P1",
         "rotation": 0.0, "isMirror": False},
        {"designator": "M1", "partId": "p-M1", "pageUuid": "page-1", "page": "P1",
         "rotation": 0.0, "isMirror": True},
    ]}],
}


#: R1's measured pose at file 0°, its body box, and the VIN stub's far point.
_R1_ORIGIN = (100.0, 400.0)
_R1_BODY = (85.0, 360.0, 115.0, 440.0)
_VIN_FAR = (150.0, 450.0)


def _tip(offset: tuple[float, float], angle: float) -> tuple[float, float]:
    """One R1 pin tip at a **file** angle — `core.geometry.transform_point` itself."""
    return transform_point(
        offset[0], offset[1], rotation=angle, mirror=False,
        ox=_R1_ORIGIN[0], oy=_R1_ORIGIN[1],
    )


def _posed(angle: float) -> dict:
    """How the divider is **drawn** when R1 sits at a file angle.

    One source for the three things that have to agree: the live page the planner
    reads, the pins the editor reports for it, and the after-input's before
    layout. A page at host 270° is a part at file 90°, and the wires attached to
    its pins are drawn from *those* tips — not from the 0° ones. Keeping them in
    one place is what makes the raw-angle case provable instead of a page whose
    picture and whose layout disagree by a quarter turn.
    """
    def uniq(points):
        out: list[tuple[float, float]] = []
        for point in points:
            point = (float(point[0]), float(point[1]))
            if not out or out[-1] != point:
                out.append(point)
        return tuple(out)

    one = _tip((0.0, 50.0), angle)
    two = _tip((0.0, -50.0), angle)
    corners = [
        _tip((x - _R1_ORIGIN[0], y - _R1_ORIGIN[1]), angle)
        for x, y in (
            (_R1_BODY[0], _R1_BODY[1]), (_R1_BODY[2], _R1_BODY[1]),
            (_R1_BODY[0], _R1_BODY[3]), (_R1_BODY[2], _R1_BODY[3]),
        )
    ]
    xs = [point[0] for point in corners]
    ys = [point[1] for point in corners]
    return {
        "pins": {"1": one, "2": two},
        "vin": uniq([one, (one[0], _VIN_FAR[1]), _VIN_FAR]),
        "mid": uniq([two, (two[0], 250.0), (100.0, 250.0)]),
        "bbox": (min(xs), min(ys), max(xs), max(ys)),
    }


def _posed_pins(angle: float) -> dict:
    posed = _posed(angle)
    return {"p-R1": dict(posed["pins"]), "p-R2": dict(LIVE_PINS["p-R2"])}


def _copy(page: dict) -> dict:
    return json.loads(json.dumps(page))


def _page(rotation: float = 0.0) -> dict:
    """The live divider page with R1's **host** rotation set.

    The page keeps its VIN flag: it sits on one of the two wires a rotation of
    R1 takes off, and the after-input layout the proof is built from names it, so
    a rotation that is planned at all decides it as ``keep`` (a v2 re-orientation
    only keeps an attachment) — which is what `_rotation_plan` states.

    The **MID label is not on this page.** A kept label names its carrier along
    the carrier's longest run, and rotating R1 a quarter turn leaves that redraw
    vertical-dominant here (the divider is 100 apart vertically and 50
    horizontally), so no route could give the name a horizontal row: the fixture
    can prove the rotation's rows, writes and read-back, not a horizontal name
    row it has no room for. 700S2's translation scenario keeps the label and its
    horizontal run; the label-bearing page is the empty-table refusal's own test
    below. Nothing here claims a label-carrying rotation.
    """
    page = _copy(LIVE_PAGE)
    pose = _posed(editor_pose(float(rotation), False)[0])
    # 700V2 refuses a rotation whose own body box it cannot see: the rotated
    # target occupies more than the origin. One ordinary two-pin body about R1.
    box = pose["bbox"]
    page.setdefault("bboxes", {})["p-R1"] = {
        "minX": box[0], "minY": box[1], "maxX": box[2], "maxY": box[3],
    }
    # The two wires attached to R1 are drawn from the tips **this** pose gives.
    for wire in page["wires"]:
        if wire["primitiveId"] == "v1":
            wire["state"]["Line"] = [c for point in pose["vin"] for c in point]
        elif wire["primitiveId"] == "m1":
            wire["state"]["Line"] = [c for point in pose["mid"] for c in point]
    page["netlabels"] = [
        entry for entry in page["netlabels"]
        if entry.get("primitiveId") != "MIDLABEL"
    ]
    for entry in page["components"]:
        if entry["state"].get("Designator") == "R1":
            entry["state"]["Rotation"] = float(rotation)
    return page


def _bare_page(rotation: float = 0.0) -> dict:
    """The same page with no attachment on the rotated wires.

    Used by the scenarios that carry **no** after proof at all (an old v1 order,
    an empty decision table with nothing affected): 700T1 refuses a wire whose
    reported point carries an undecided label or flag, and rightly so.
    """
    page = _page(rotation)
    page["components"] = [
        entry for entry in page["components"]
        if entry.get("primitiveId") != "VINFLAG"
    ]
    page["netlabels"] = [
        entry for entry in page["netlabels"]
        if entry.get("primitiveId") != "MIDLABEL"
    ]
    return page


def _after_input(tmp_path, rotation: float = 0.0):
    """The rotation scenarios' after-input: the divider **without** the MID label.

    Same reason as `_page`: the label is the one attachment this fixture's
    quarter turn cannot keep horizontally named, so it is not on the page and not
    in the layout the proof is built from — the mapping and the drawing say the
    same thing, and no attachment is silently dropped.
    """
    before = _before(mid_label=False)
    before.target.page_uuid = "page-1"
    pose = _posed(float(rotation))
    # The after-input describes the page the plan was **measured** on, and the
    # plan states file angles: a page at host 270° is a part at file 90°, so the
    # before layout has to say the same — the part's angle, the two wires drawn
    # from its tips, and the tips themselves.
    before.parts[0].rotation = float(rotation)
    before.segments[0] = LayoutSegment(net="VIN", points=list(pose["vin"]))
    before.segments[1] = LayoutSegment(net="MID", points=list(pose["mid"]))
    return _write(tmp_path, _after_document(
        before=before, labelIndices={},
        pinTips={
            "R1": {number: list(point) for number, point in pose["pins"].items()},
        },
    ))


def _work(tmp_path, *, to_rotation=None, designators=("R1",), dx=0.0, dy=0.0,
          decisions=None, after_path=None, name="work.json"):
    payload = aa.propose_agent_adjusted_move(
        EVIDENCE, list(designators), dx, dy, "Re-orient the divider.",
        to_rotation=to_rotation,
        attachment_decisions=decisions,
        after_input=str(after_path) if after_path is not None else "",
    )
    return _write(tmp_path, payload, name)


def _plan(tmp_path, monkeypatch, work, *, geometry=None, designators="R1",
          dx="0", dy="0", name="plan.json", pins=None):
    bridge = _FakeBridge(
        geometry=[geometry if geometry is not None else _page()],
        pins=LIVE_PINS if pins is None else pins, netlists=[PLAIN_NETS],
    )
    _stub_bridge(monkeypatch, bridge)
    _stub_export(monkeypatch, [_model(components=[("R1", ("", "")),
                                                 ("R2", ("", ""))])])
    out = tmp_path / name
    json_out = tmp_path / (name + ".result.json")
    code = cli.main([
        "edit", "plan", "--move", "--designators", designators,
        "--dx", dx, "--dy", dy, "-o", str(out),
        "--json", str(json_out), "--work-order", str(work),
    ])
    return code, bridge, out, json_out


def _rotation_plan(tmp_path, monkeypatch, *, to_rotation=90.0, host=0.0):
    after = _after_input(tmp_path, rotation=editor_pose(host, False)[0])
    work = _work(tmp_path, to_rotation=to_rotation, decisions=KEEPS,
                 after_path=after)
    code, bridge, out, json_out = _plan(
        tmp_path, monkeypatch, work, geometry=_page(host),
        pins=_posed_pins(editor_pose(host, False)[0]))
    return code, bridge, out, json_out


def _host_after_page(plan_path, *, rotation: float) -> dict:
    """The page a fake host leaves behind: R1 at ``rotation``, wires redrawn."""
    plan = ChangePlan.load(plan_path)
    page = _page(rotation)
    removed = {op.primitive_id for op in plan.change.wire_ops}
    page["wires"] = [w for w in page["wires"] if w["primitiveId"] not in removed]
    for index, op in enumerate(plan.change.wire_ops):
        page["wires"].append({
            "primitiveId": f"new-{index}",
            "state": {"Line": [c for point in op.points_after for c in point],
                      "Net": op.net},
        })
    return page


class _RotateBridge(_FakeBridge):
    """The 037 fake, but ``sch.modify_primitive`` echoes the rotation it got."""

    async def call(self, action, params=None, **route):
        params = params or {}
        if action == "sch.modify_primitive":
            self.calls.append(action)
            self.writes.append((action, params))
            self.modify_attempts += 1
            if self.modify_fails and self.modify_attempts <= self.modify_fails:
                raise _BridgeError("CONNECTOR_ERROR",
                                   "TypeError: Cannot destructure property 'cmdKey'")
            return {"before": {"x": 0, "y": 0, "rotation": 0, "mirror": False},
                    "after": {"x": params.get("x"), "y": params.get("y"),
                              "rotation": params.get("rotation", 0),
                              "mirror": False}}
        return await super().call(action, params, **route)


def _apply(monkeypatch, tmp_path, plan_path, *, before_page, after_page,
           netlists=None):
    bridge = _RotateBridge(
        geometry=[before_page], after_geometry=after_page,
        pins=LIVE_PINS, netlists=list(netlists or (PLAIN_NETS, PLAIN_NETS)),
    )
    _stub_bridge(monkeypatch, bridge)
    _stub_export(monkeypatch, [
        _model(components=[("R1", ("", "")), ("R2", ("", ""))]),
        _model(components=[("R1", ("", "")), ("R2", ("", ""))]),
    ])
    result = tmp_path / "apply.json"
    code = cli.main(["edit", "apply", str(plan_path), "--json", str(result)])
    report = json.loads(result.read_text(encoding="utf-8")) if result.exists() else {}
    return code, bridge, report


def _writes(bridge, action):
    return [params for name, params in bridge.writes if name == action]


# --------------------------------------------------------------------------
# 1. the work order: an optional file-angle rotation
# --------------------------------------------------------------------------


def test_a_work_order_carries_an_optional_file_angle_rotation(tmp_path):
    after = _after_input(tmp_path)
    work = aa.propose_agent_adjusted_move(
        EVIDENCE, ["R1"], 0, 0, "Turn the divider a quarter turn.",
        to_rotation=90, attachment_decisions={}, after_input=str(after),
    )
    assert work["toRotation"] == 90.0
    assert work["delta"] == {"dx": 0.0, "dy": 0.0}
    assert work["attachmentDecisions"] == {}
    # The old command line is the only way in: no new CLI flag.
    assert work["nextCommand"] == [
        "boardwise", "edit", "plan", "--move",
        "--designators", "R1", "--dx", "0", "--dy", "0",
    ]


def test_an_old_work_order_has_no_rotation_and_still_refuses_a_no_op(tmp_path):
    work = aa.propose_agent_adjusted_move(EVIDENCE, ["R1"], 150, 0, "Free the lane.")
    assert "toRotation" not in work
    assert set(work) == {
        "schema", "mode", "status", "source", "evidenceSchema", "designators",
        "delta", "semanticReason", "instances", "targetFreeProven",
        "netlistIdentityProven", "openQuestions", "guards", "nextCommand",
    }
    with pytest.raises(ValueError, match="non-zero delta"):
        aa.propose_agent_adjusted_move(EVIDENCE, ["R1"], 0, 0, "No-op.")


@pytest.mark.parametrize(
    "payload, keyword",
    [
        ({"designators": ["R1", "R2"]}, "exactly one part"),
        ({"designators": ["M1"]}, "mirrored"),
        ({"to_rotation": 45.0}, "multiple of 90"),
        ({"to_rotation": True}, "finite number of degrees"),
        ({"to_rotation": float("nan")}, "finite"),
        ({"to_rotation": 90.0, "after_input": ""}, "afterInput"),
        ({"to_rotation": 90.0, "attachment_decisions": {"X": "keep"},
          "after_input": ""}, "together"),
    ],
)
def test_a_bad_rotation_work_order_is_refused_by_name(tmp_path, payload, keyword):
    after = _after_input(tmp_path)
    kwargs = {
        "designators": ["R1"], "to_rotation": 90.0,
        "attachment_decisions": {}, "after_input": str(after),
    }
    kwargs.update(payload)
    with pytest.raises(ValueError) as caught:
        aa.propose_agent_adjusted_move(
            EVIDENCE, list(kwargs.pop("designators")), 0, 0, "Turn it.",
            **kwargs,
        )
    assert keyword in str(caught.value), str(caught.value)


def test_an_empty_decision_table_is_only_read_with_a_rotation(tmp_path):
    after = _after_input(tmp_path)
    # v1: the 700T1 refusal is unchanged.
    with pytest.raises(ValueError, match="non-empty"):
        aa.attachment_input_of({"attachmentDecisions": {}, "afterInput": str(after)})
    # v2: an empty table is legal — "no affected attachment".
    assert aa.attachment_input_of(
        {"attachmentDecisions": {}, "afterInput": str(after), "toRotation": 90}
    ) == ({}, str(after))


# --------------------------------------------------------------------------
# 2. the fake live plan: raw angle in, file angle out
# --------------------------------------------------------------------------


def test_the_live_planner_turns_a_raw_angle_into_a_file_angle(
        monkeypatch, tmp_path, capsys):
    code, _bridge, out, json_out = _rotation_plan(tmp_path, monkeypatch)
    printed = capsys.readouterr()
    assert code == 0, printed.err + printed.out
    plan = ChangePlan.load(out)
    row = plan.change.moves[0]
    assert (row.move_version, row.to_rotation) == (2, 90.0)
    assert row.from_rotation == 0.0, "the page's raw 0° is file 0°"
    assert row.to_at == (100.0, 400.0), "a rotation needs no displacement"
    assert row.from_at == (100.0, 400.0)
    # The 700V2 planner ran: the wire to the moved pin starts at the rotated tip.
    assert plan.change.wire_ops, "a rotation that moves pins must redraw its wires"
    payload = json.loads(json_out.read_text(encoding="utf-8"))
    assert payload["moves"][0]["to"]["rotation"] == 90.0
    assert out.with_suffix(".after.json").exists()


def test_a_page_at_270_degrees_reads_as_file_90(monkeypatch, tmp_path, capsys):
    """The raw host angle is negated once, at the boundary — never twice."""
    code, _bridge, out, _json = _rotation_plan(
        tmp_path, monkeypatch, to_rotation=0.0, host=270.0)
    printed = capsys.readouterr()
    assert code == 0, printed.err + printed.out
    row = ChangePlan.load(out).change.moves[0]
    assert (row.from_rotation, row.to_rotation) == (90.0, 0.0)
    assert editor_pose(90.0, False)[0] == 270.0


def test_270_is_not_turned_into_90(monkeypatch, tmp_path, capsys):
    """Direction negative control: the file angle is the one that was asked for."""
    code, _bridge, out, json_out = _rotation_plan(
        tmp_path, monkeypatch, to_rotation=270.0)
    printed = capsys.readouterr()
    assert code == 0, printed.err + printed.out
    row = ChangePlan.load(out).change.moves[0]
    assert row.to_rotation == 270.0
    payload = json.loads(json_out.read_text(encoding="utf-8"))
    assert payload["moves"][0]["to"]["rotation"] == 270.0
    assert editor_pose(270.0, False)[0] == 90.0, "the host is handed 90°, not 270°"


def test_a_same_angle_rotation_is_refused_at_plan_time(
        monkeypatch, tmp_path, capsys):
    after = _after_input(tmp_path)
    work = _work(tmp_path, to_rotation=0.0, decisions={}, after_path=after)
    code, _bridge, out, _json = _plan(tmp_path, monkeypatch, work)
    err = capsys.readouterr().err
    assert code == 5, err
    assert "does not rotate it" in err, err
    assert not out.exists()


def test_a_mirrored_part_is_refused_at_plan_time(monkeypatch, tmp_path, capsys):
    after = _after_input(tmp_path)
    work = _write(tmp_path, {
        **aa.propose_agent_adjusted_move(
            EVIDENCE, ["R1"], 0, 0, "Turn it.", to_rotation=90,
            attachment_decisions={}, after_input=str(after)),
        "instances": [{**EVIDENCE["pageGroups"][0]["instances"][0],
                       "isMirror": True}],
    }, "mirrored.json")
    code, bridge, out, _json = _plan(tmp_path, monkeypatch, work)
    err = capsys.readouterr().err
    assert code == 5, err
    assert "mirrored" in err, err
    assert not out.exists()
    assert bridge.writes == []


def test_an_empty_decision_table_with_an_affected_attachment_is_refused(
        monkeypatch, tmp_path, capsys):
    """The table may be empty only when no attachment rides a taken-off wire."""
    after = _after_input(tmp_path)
    work = _work(tmp_path, to_rotation=90.0, decisions={}, after_path=after)
    code, bridge, out, _json = _plan(
        tmp_path, monkeypatch, work, geometry=_copy(LIVE_PAGE))
    err = capsys.readouterr().err
    assert code == 5, err
    assert "no decision" in err, err
    assert not out.exists()
    assert bridge.writes == []


def test_an_old_work_order_keeps_the_old_plan_shape(monkeypatch, tmp_path):
    work = _work(tmp_path, dx=150.0)
    code, _bridge, out, _json = _plan(
        tmp_path, monkeypatch, work, geometry=_bare_page(), dx="150", dy="0")
    assert code == 0
    plan = ChangePlan.load(out)
    assert plan.change.moves[0].move_version == 1
    assert plan.change.moves[0].to_rotation is None
    text = out.read_text(encoding="utf-8")
    assert "moveVersion" not in text and "to.rotation" not in text


# --------------------------------------------------------------------------
# 3. the fake apply: editor_pose, read-back and the proof gate
# --------------------------------------------------------------------------


def test_the_apply_writes_the_editor_pose_rotation(monkeypatch, tmp_path, capsys):
    code, _bridge, out, _json = _rotation_plan(tmp_path, monkeypatch)
    assert code == 0, capsys.readouterr().err
    target = _host_after_page(out, rotation=editor_pose(90.0, False)[0])
    code, bridge, report = _apply(
        monkeypatch, tmp_path, out, before_page=_page(), after_page=target)
    printed = capsys.readouterr().out
    assert code == 0, printed
    params = _writes(bridge, "sch.modify_primitive")[0]
    assert params["rotation"] == 270.0, "file 90° is host 270°, through editor_pose"
    assert (params["x"], params["y"]) == (100.0, 400.0)
    assert report["verification"]["ok"] is True
    assert report["identity"]["differences"] == []
    assert report["outcome"] != "already_applied"


def test_a_page_already_at_the_target_angle_is_not_written_to(
        monkeypatch, tmp_path, capsys):
    code, _bridge, out, _json = _rotation_plan(tmp_path, monkeypatch)
    assert code == 0, capsys.readouterr().err
    target = _host_after_page(out, rotation=270.0)
    code, bridge, report = _apply(
        monkeypatch, tmp_path, out, before_page=target, after_page=target)
    printed = capsys.readouterr().out
    assert code == 0, printed
    assert report["outcome"] == "already_applied", report.get("reason")
    assert bridge.writes == []


def test_the_wrong_host_angle_is_neither_success_nor_already_applied(
        monkeypatch, tmp_path, capsys):
    """Host 90° is file 270°, not the plan's file 90°: refuse, write nothing."""
    code, _bridge, out, _json = _rotation_plan(tmp_path, monkeypatch)
    assert code == 0, capsys.readouterr().err
    page = _host_after_page(out, rotation=90.0)
    code, bridge, report = _apply(
        monkeypatch, tmp_path, out, before_page=page, after_page=page)
    printed = capsys.readouterr().out
    assert code == 4, printed
    assert report["outcome"] == "refused"
    assert report["reason"] == "stale_pose", report.get("reason")
    assert bridge.writes == []


def test_a_rotation_that_did_not_land_fails_the_postcondition(
        monkeypatch, tmp_path, capsys):
    code, _bridge, out, _json = _rotation_plan(tmp_path, monkeypatch)
    assert code == 0, capsys.readouterr().err
    # The host accepted the write but the page still reads the old angle.
    target = _host_after_page(out, rotation=0.0)
    code, bridge, report = _apply(
        monkeypatch, tmp_path, out, before_page=_page(), after_page=target)
    printed = capsys.readouterr().out
    assert code == 3, printed
    assert report["verification"]["ok"] is False
    assert report["outcome"] == "unknown"
    assert "sch.doc.save" not in [name for name, _params in bridge.writes]


def test_a_changed_netlist_is_not_saved(monkeypatch, tmp_path, capsys):
    code, _bridge, out, _json = _rotation_plan(tmp_path, monkeypatch)
    assert code == 0, capsys.readouterr().err
    target = _host_after_page(out, rotation=270.0)
    changed = _live(("R1", {"1": "VIN", "2": "GND"}),
                    ("R2", {"1": "MID", "2": "GND"}))
    code, bridge, report = _apply(
        monkeypatch, tmp_path, out, before_page=_page(), after_page=target,
        netlists=(PLAIN_NETS, changed))
    printed = capsys.readouterr().out
    assert code == 2, printed
    assert report["outcome"] == "failed"
    assert report["identity"]["differences"]
    assert "sch.doc.save" not in [name for name, _params in bridge.writes]


def test_a_v2_plan_without_a_proof_writes_nothing(monkeypatch, tmp_path, capsys):
    """A no-attachment v2 plan owes the same after proof an attachment one does.

    The plan is taken from a real rotation and then stripped of its attachment
    rows, which is exactly the shape this gate exists for: a moveVersion 2 row
    with no attachment op and no ``.after.json`` beside it.
    """
    code, _bridge, out, _json = _rotation_plan(tmp_path, monkeypatch)
    assert code == 0, capsys.readouterr().err
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["change"].pop("attachmentOps", []) != [], "the fixture planned keeps"
    bare = tmp_path / "no-proof.json"
    bare.write_text(json.dumps(payload), encoding="utf-8")
    assert ChangePlan.load(bare).change.attachment_ops == []

    def _no_bridge(_args):
        raise AssertionError("apply opened the bridge without an after proof")

    monkeypatch.setattr(cli, "_open_cli", _no_bridge)
    result = tmp_path / "apply.json"
    code = cli.main(["edit", "apply", str(bare), "--json", str(result)])
    err = capsys.readouterr().err
    assert code == 5, err
    assert "after proof" in err, err
    assert "nothing was opened" in err, err
    assert not result.exists()


def test_an_old_plan_still_writes_no_rotation_key(monkeypatch, tmp_path, capsys):
    plan_path, _plan_obj = _move_plan(tmp_path)
    bridge = _move_bridge()
    _stub_bridge(monkeypatch, bridge)
    _stub_export(monkeypatch, [
        _model(components=[("U1", ("", "")), ("U2", ("", ""))]),
        _model(components=[("U1", ("", "")), ("U2", ("", ""))]),
    ])
    code = cli.main(["edit", "apply", str(plan_path),
                     "--json", str(tmp_path / "apply.json")])
    assert code == 0, capsys.readouterr().out
    for params in _writes(bridge, "sch.modify_primitive"):
        assert "rotation" not in params, params
