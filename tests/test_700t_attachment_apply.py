"""700T2: a valid after-proof lets `edit apply` execute an attachment move.

700T1 closed the evidence half — a work order may decide each attachment's fate,
the live planner emits `change.attachmentOps` and writes a recomputable
`<plan>.after.json` — and `edit apply` still refused every such plan before the
bridge. This batch opens exactly one door: **when the sidecar proof verifies**,
the existing 037 move executor carries the rows too (parts first, then the wires
off, then each `move-with-group` attachment in place, then the redraw, then an
independent geometry + netlist read-back). A missing, broken, tampered or not-ok
proof still exits 5 with nothing opened; a plan without attachment rows keeps its
old fields, call sequence and exit codes.

700T4 changes one attachment write: the host refuses `sch.modify_primitive` on a
net flag, so a netflag `move-with-group` row is deleted and placed again with
`sch.place_power` (the new id is proven, not assumed). The 700T1 fixture's flag is
named VIN and the production rail judgement deliberately answers `''` for it
(`test_029a` pins that), so the mechanics tests below supply the rail kind; the
production refusal itself is pinned by
`test_a_non_rail_flag_is_refused_without_writing`.

Nothing here is a live run: every bridge is a fake. A real run, the visual gate
and P5 remain the main agent's after an independent re-verification.
"""

from __future__ import annotations

import json

from boardwise import cli
from boardwise.engines import addcomponent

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
from test_700t_after_proof import (
    LIVE_PAGE,
    LIVE_PINS,
    _after_document,
    _order_path,
    _write,
)
from test_700s2_move_after import _before

DECISIONS = {"VINFLAG": "move-with-group", "MIDLABEL": "keep"}

#: The page after one R1 (+150, 0) move: the part and the VIN flag at their
#: targets, the MID label kept on its anchor, and the two redrawn wires under
#: **new** ids (the host gives a redrawn wire a new primitive, 037).
AFTER_PAGE = {
    "components": [
        {"primitiveId": "p-R1",
         "state": {"Designator": "R1", "X": 250.0, "Y": 400.0,
                   "Rotation": 0.0, "ComponentType": "part"}},
        {"primitiveId": "p-R2",
         "state": {"Designator": "R2", "X": 100.0, "Y": 200.0,
                   "Rotation": 0.0, "ComponentType": "part"}},
        {"primitiveId": "VINFLAG-2",
         "state": {"ComponentType": "netflag", "X": 300.0, "Y": 450.0,
                   "Rotation": 0.0, "Net": "VIN", "Name": "VIN",
                   "Component": {"name": "Power-5V"}}},
        {"primitiveId": "sheet-1",
         "state": {"ComponentType": "sheet", "Designator": "", "X": 0, "Y": 0}},
    ],
    "wires": [
        {"primitiveId": "v1-new",
         "state": {"Line": [250.0, 450.0, 300.0, 450.0], "Net": "VIN"}},
        {"primitiveId": "m1-new",
         "state": {"Line": [250.0, 350.0, 250.0, 250.0, 100.0, 250.0], "Net": "MID"}},
        {"primitiveId": "g1",
         "state": {"Line": [100.0, 150.0, 100.0, 100.0], "Net": "GND"}},
    ],
    "netlabels": [
        {"primitiveId": "MIDLABEL",
         "state": {"Net": "MID", "X": 100.0, "Y": 250.0}},
    ],
    "bboxes": dict(LIVE_PAGE["bboxes"]),
    "meta": dict(LIVE_PAGE["meta"]),
}

#: Two readings that share every pin's company (037's `islands` reading), with
#: the actual VIN/MID/GND partitions rather than an empty-net placeholder.
PLAIN_NETS = _live(
    ("R1", {"1": "VIN", "2": "MID"}),
    ("R2", {"1": "MID", "2": "GND"}),
)


def _copy(page: dict) -> dict:
    return json.loads(json.dumps(page))


def _with_flag(page: dict, at: tuple[float, float], primitive_id: str = "VINFLAG") -> dict:
    """The page with its VIN flag put at ``at`` and nowhere else."""
    page = _copy(page)
    for key in ("components", "netlabels"):
        page[key] = [item for item in page[key]
                     if item["primitiveId"] not in ("VINFLAG", "VINFLAG-2")]
    page["components"].append(
        {"primitiveId": primitive_id,
         "state": {"ComponentType": "netflag", "X": float(at[0]), "Y": float(at[1]),
                   "Rotation": 0.0, "Net": "VIN", "Name": "VIN"}})
    return page


def _without(page: dict, primitive_id: str) -> dict:
    page = _copy(page)
    for key in ("components", "netlabels"):
        page[key] = [item for item in page[key] if item["primitiveId"] != primitive_id]
    return page


def _with_label(page: dict, primitive_id: str, net: str, at: tuple[float, float]) -> dict:
    page = _copy(page)
    page["netlabels"].append(
        {"primitiveId": primitive_id,
         "state": {"Net": net, "X": float(at[0]), "Y": float(at[1])}})
    return page


class _ApplyBridge(_FakeBridge):
    """The 037 fake plus per-primitive modify failure and netflag placement."""

    def __init__(self, *, geometry, netlists=(), fail_modify=(), fail_delete=(),
                 fail_place=(), place_uuid="VINFLAG-2", **kwargs):
        super().__init__(geometry=geometry, pins=LIVE_PINS, netlists=netlists,
                         **kwargs)
        self.fail_modify = set(fail_modify)
        self.fail_delete = set(fail_delete)
        self.fail_place = set(fail_place)
        self.place_uuid = place_uuid

    async def call(self, action, params=None, **route):
        params = params or {}
        if action == "sch.modify_primitive" and \
                params.get("primitiveId") in self.fail_modify:
            self.calls.append(action)
            self.writes.append((action, params))
            raise _BridgeError("CONNECTOR_ERROR",
                               "TypeError: Cannot destructure property 'cmdKey'")
        if action == "sch.delete_primitives" and \
                set(params.get("primitiveIds") or []) & self.fail_delete:
            self.calls.append(action)
            self.writes.append((action, params))
            raise _BridgeError("CONNECTOR_ERROR", "delete returned false")
        if action == "sch.place_power":
            self.calls.append(action)
            self.writes.append((action, params))
            if params.get("net") in self.fail_place:
                raise _BridgeError("CONNECTOR_ERROR",
                                   "the editor refused the Power flag")
            return {"uuid": self.place_uuid, "landed": True,
                    "requested": params,
                    "readback": {"net": params.get("net"), "x": params.get("x"),
                                 "y": params.get("y"), "verified": True}}
        return await super().call(action, params, **route)


def _prepare_plan(tmp_path, monkeypatch):
    """The real chain: work order + after-input → `edit plan --move` → plan+proof."""
    planning = _FakeBridge(geometry=[LIVE_PAGE], pins=LIVE_PINS, netlists=[PLAIN_NETS])
    _stub_bridge(monkeypatch, planning)
    _stub_export(monkeypatch, [_model(components=[("R1", ("", "")),
                                                  ("R2", ("", ""))])])
    before = _before()
    before.target.page_uuid = "page-1"
    after = _write(tmp_path, _after_document(before=before))
    work = _order_path(tmp_path, decisions=DECISIONS, after_path=after)
    out = tmp_path / "plan.json"
    code = cli.main([
        "edit", "plan", "--move", "--designators", "R1",
        "--dx", "150", "--dy", "0", "-o", str(out),
        "--json", str(tmp_path / "plan-result.json"), "--work-order", str(work),
    ])
    assert code == 0, "the planner did not produce a plan"
    assert out.with_suffix(".after.json").exists(), \
        "700T1's proof must exist before apply may run"
    return out


def _apply(monkeypatch, tmp_path, plan_path, *, geometry, netlists=(), **kwargs):
    bridge = _ApplyBridge(geometry=geometry, netlists=list(netlists), **kwargs)
    _stub_bridge(monkeypatch, bridge)
    _stub_export(monkeypatch, [
        _model(components=[("R1", ("", "")), ("R2", ("", ""))]),
        _model(components=[("R1", ("", "")), ("R2", ("", ""))]),
    ])
    result = tmp_path / "apply.json"
    code = cli.main(["edit", "apply", str(plan_path), "--json", str(result)])
    report = json.loads(result.read_text(encoding="utf-8")) if result.exists() else {}
    return code, bridge, report


def _write_actions(bridge):
    return [action for action, _params in bridge.writes]


def _mentions(bridge, primitive_id):
    return [action for action, params in bridge.writes
            if primitive_id in json.dumps(params)]


# --------------------------------------------------------------------------
# 1. a valid proof: the measured write order, and it lands
# --------------------------------------------------------------------------


def test_a_verified_proof_carries_the_group_and_its_attachments(monkeypatch, tmp_path):
    plan = _prepare_plan(tmp_path, monkeypatch)
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan,
        geometry=[LIVE_PAGE, AFTER_PAGE], netlists=[PLAIN_NETS, PLAIN_NETS],
    )
    assert code == 0, report.get("notes")
    # parts → the wires off → the flag off → its replacement → the redraw → save
    assert _write_actions(bridge) == [
        "sch.modify_primitive",     # R1
        "sch.delete_primitives",    # v1
        "sch.delete_primitives",    # m1
        "sch.delete_primitives",    # VINFLAG: the host refuses modify on a flag
        "sch.place_power",          # its replacement
        "sch.place_wire",           # v1's replacement
        "sch.place_wire",           # m1's replacement
        "sch.doc.save",
    ]
    assert not _mentions(bridge, "MIDLABEL"), "a keep row must not be written"
    deleted = [params for action, params in bridge.writes
               if action == "sch.delete_primitives"]
    assert any(params["primitiveIds"] == ["VINFLAG"] for params in deleted), \
        "the netflag is taken off before its replacement is placed"
    placed = [params for action, params in bridge.writes
              if action == "sch.place_power"]
    assert placed == [{"kind": "Power", "net": "VIN", "x": 300.0, "y": 450.0,
                       "rotation": 0.0, "mirror": False, "pageUuid": "page-1"}]
    assert report["verification"]["ok"] is True
    assert report["identity"]["differences"] == []
    assert [(row["primitiveId"], row["action"], row["ok"])
            for row in report["attachmentOps"]] == [
        ("MIDLABEL", "keep", True), ("VINFLAG", "move-with-group", True)]
    assert report["attachmentOps"][1]["replacementId"] == "VINFLAG-2"
    assert report["range"]["attachmentsPlanned"] == ["MIDLABEL", "VINFLAG"]
    assert report["range"]["attachmentsReplaced"] == [{
        "from": "VINFLAG", "to": "VINFLAG-2", "kind": "netflag", "net": "VIN",
        "at": {"x": 300.0, "y": 450.0}, "action": "move-with-group",
    }]
    assert report["range"]["attachmentsVanished"] == ["VINFLAG"]
    assert report["range"]["attachmentsAppeared"] == ["VINFLAG-2"]
    assert report["range"]["wiresVanished"] == ["m1", "v1"]
    assert _write_actions(bridge).count("sch.doc.save") == 1
    assert "2 attachment(s) kept or replaced as planned" in report["final"]


def test_the_success_summary_prints_one_line_per_attachment(monkeypatch, tmp_path,
                                                            capsys):
    plan = _prepare_plan(tmp_path, monkeypatch)
    code, _bridge, _report = _apply(
        monkeypatch, tmp_path, plan,
        geometry=[LIVE_PAGE, AFTER_PAGE], netlists=[PLAIN_NETS, PLAIN_NETS],
    )
    printed = capsys.readouterr().out
    assert code == 0
    assert "attach  netlabel MIDLABEL net MID keep" in printed
    assert "attach  netflag VINFLAG net VIN move-with-group" in printed
    assert "(150, 450) → (300, 450)" in printed


# --------------------------------------------------------------------------
# 2. no valid proof, no bridge: a missing / tampered sidecar
# --------------------------------------------------------------------------


def _no_bridge(_args):
    raise AssertionError("the bridge was opened for a plan without a valid proof")


def test_a_missing_proof_still_refuses_before_the_bridge(monkeypatch, tmp_path, capsys):
    planned = _prepare_plan(tmp_path, monkeypatch)
    # Keep the original plan+proof as evidence; use a copy whose sidecar was
    # never written instead of deleting anything (the repository's no-unlink rule).
    plan = tmp_path / "plan-without-proof.json"
    plan.write_bytes(planned.read_bytes())
    assert not plan.with_suffix(".after.json").exists()
    monkeypatch.setattr(cli, "_open_cli", _no_bridge)
    code = cli.main(["edit", "apply", str(plan)])
    err = capsys.readouterr().err
    assert code == 5, err
    for fragment in ("attachmentOps", "cannot execute", "nothing was opened",
                     "readable", "no after proof"):
        assert fragment in err, err
    assert "Traceback" not in err


def test_a_tampered_proof_refuses_before_the_bridge(monkeypatch, tmp_path, capsys):
    plan = _prepare_plan(tmp_path, monkeypatch)
    proof_path = plan.with_suffix(".after.json")
    proof = json.loads(proof_path.read_text(encoding="utf-8"))
    proof["afterLayout"]["target"]["pageUuid"] = "other-page"
    proof_path.write_text(json.dumps(proof), encoding="utf-8")
    monkeypatch.setattr(cli, "_open_cli", _no_bridge)
    code = cli.main(["edit", "apply", str(plan)])
    err = capsys.readouterr().err
    assert code == 5, err
    assert "did not verify" in err and "nothing was opened" in err
    assert "Traceback" not in err


def test_a_corrupt_proof_refuses_before_the_bridge(monkeypatch, tmp_path, capsys):
    plan = _prepare_plan(tmp_path, monkeypatch)
    plan.with_suffix(".after.json").write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(cli, "_open_cli", _no_bridge)
    code = cli.main(["edit", "apply", str(plan)])
    err = capsys.readouterr().err
    assert code == 5, err
    assert "is not JSON" in err and "nothing was opened" in err
    assert "Traceback" not in err


# --------------------------------------------------------------------------
# 3. the live page disagrees with the plan: zero writes
# --------------------------------------------------------------------------


def test_a_hand_moved_attachment_is_stale_and_nothing_is_written(monkeypatch, tmp_path):
    plan = _prepare_plan(tmp_path, monkeypatch)
    # R1 is still where the plan measured it; only the flag was nudged by hand.
    page = _with_flag(LIVE_PAGE, (155.0, 450.0))
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan, geometry=[page], netlists=[PLAIN_NETS],
    )
    assert code == 4, report.get("notes")
    assert report["reason"] == "stale_attachment"
    assert bridge.writes == [], "a stale attachment plan writes nothing"
    assert "VINFLAG" in " ".join(report["notes"])


def test_an_occupied_attachment_target_is_refused_before_any_write(monkeypatch,
                                                                   tmp_path):
    plan = _prepare_plan(tmp_path, monkeypatch)
    page = _copy(LIVE_PAGE)
    page["components"].append(
        {"primitiveId": "p-R3",
         "state": {"Designator": "R3", "X": 300.0, "Y": 450.0,
                   "Rotation": 0.0, "ComponentType": "part"}})
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan, geometry=[page], netlists=[PLAIN_NETS],
    )
    assert code == 4, report.get("notes")
    assert report["reason"] == "target_occupied"
    assert bridge.writes == [], "an occupied target writes nothing"
    assert "VINFLAG" in " ".join(report["notes"])


# --------------------------------------------------------------------------
# 4. the write fails / the read-back disagrees / the netlist changes: no save
# --------------------------------------------------------------------------


def test_a_refused_netflag_placement_is_not_saved(monkeypatch, tmp_path):
    plan = _prepare_plan(tmp_path, monkeypatch)
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan,
        geometry=[LIVE_PAGE, LIVE_PAGE], netlists=[PLAIN_NETS],
        fail_place=("VIN",),
    )
    assert code == 2, report.get("notes")
    assert report["reason"] == "netflag_place_refused"
    assert "sch.doc.save" not in _write_actions(bridge)
    assert [row["ok"] for row in report["attachmentOps"]] == [True, False]
    assert _write_actions(bridge) == [
        "sch.modify_primitive", "sch.delete_primitives", "sch.delete_primitives",
        "sch.delete_primitives", "sch.place_power",
    ]


def test_a_refused_netflag_delete_is_not_saved(monkeypatch, tmp_path):
    plan = _prepare_plan(tmp_path, monkeypatch)
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan,
        geometry=[LIVE_PAGE, LIVE_PAGE], netlists=[PLAIN_NETS],
        fail_delete=("VINFLAG",),
    )
    assert code == 2, report.get("notes")
    assert report["reason"] == "netflag_delete_refused"
    assert "sch.doc.save" not in _write_actions(bridge)
    assert "sch.place_power" not in _write_actions(bridge), \
        "a flag that is still there may not gain a second copy"
    assert [row["ok"] for row in report["attachmentOps"]] == [True, False]


def test_a_netflag_placement_without_uuid_is_not_saved(monkeypatch, tmp_path):
    plan = _prepare_plan(tmp_path, monkeypatch)
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan,
        geometry=[LIVE_PAGE, LIVE_PAGE], netlists=[PLAIN_NETS],
        place_uuid=None,
    )
    assert code == 2, report.get("notes")
    assert report["reason"] == "netflag_place_no_uuid"
    assert "sch.doc.save" not in _write_actions(bridge)
    assert report["attachmentOps"][1]["replacementId"] == ""
    assert [row["ok"] for row in report["attachmentOps"]] == [True, False]


def test_a_non_rail_flag_is_refused_without_writing(monkeypatch, tmp_path):
    """No measured glyph and no rail-vocabulary answer means no supported flag kind."""
    plan = _prepare_plan(tmp_path, monkeypatch)
    page = _copy(LIVE_PAGE)
    for component in page["components"]:
        if component["primitiveId"] == "VINFLAG":
            component["state"].pop("Component", None)
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan,
        geometry=[page, page], netlists=[PLAIN_NETS],
    )
    assert code == 2, report.get("notes")
    assert report["reason"] == "netflag_not_rail"
    assert bridge.writes == [], "no flag kind, no delete, no placement"
    assert "VIN" in " ".join(report["notes"])


def test_a_changed_netlist_is_not_saved(monkeypatch, tmp_path):
    plan = _prepare_plan(tmp_path, monkeypatch)
    changed = _live(("R1", {"1": "VIN", "2": ""}), ("R2", {"1": "VIN", "2": ""}))
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan,
        geometry=[LIVE_PAGE, AFTER_PAGE], netlists=[PLAIN_NETS, changed],
    )
    assert code == 2, report.get("notes")
    assert report["reason"] == "netlist_changed"
    assert "sch.doc.save" not in _write_actions(bridge)


# --------------------------------------------------------------------------
# 5. the attachment postcondition refuses a wrong / missing attachment
# --------------------------------------------------------------------------


def test_an_attachment_left_behind_fails_the_postcondition(monkeypatch, tmp_path):
    """Everything else landed; only the flag is still at its old point."""
    plan = _prepare_plan(tmp_path, monkeypatch)
    page = _with_flag(AFTER_PAGE, (150.0, 450.0), "VINFLAG-2")
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan,
        geometry=[LIVE_PAGE, page], netlists=[PLAIN_NETS, PLAIN_NETS],
    )
    assert code == 3, report.get("notes")
    assert report["reason"] == "verification_disagrees"
    assert any("VINFLAG" in item and "found 0" in item
               for item in report["verification"]["canvas"]), report["verification"]
    assert "sch.doc.save" not in _write_actions(bridge)


def test_a_vanished_attachment_fails_the_postcondition(monkeypatch, tmp_path):
    plan = _prepare_plan(tmp_path, monkeypatch)
    page = _without(AFTER_PAGE, "VINFLAG-2")
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan,
        geometry=[LIVE_PAGE, page], netlists=[PLAIN_NETS, PLAIN_NETS],
    )
    assert code == 3, report.get("notes")
    assert report["reason"] == "verification_disagrees"
    assert any("VINFLAG" in item and "found 0" in item
               for item in report["verification"]["canvas"]), report["verification"]
    assert "sch.doc.save" not in _write_actions(bridge)


def test_a_replacement_with_the_wrong_rotation_fails_the_postcondition(monkeypatch,
                                                                       tmp_path):
    plan = _prepare_plan(tmp_path, monkeypatch)
    page = _copy(AFTER_PAGE)
    for item in page["components"]:
        if item["primitiveId"] == "VINFLAG-2":
            item["state"]["Rotation"] = 90.0
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan,
        geometry=[LIVE_PAGE, page], netlists=[PLAIN_NETS, PLAIN_NETS],
    )
    assert code == 3, report.get("notes")
    assert any("VINFLAG" in item and "found 0" in item
               for item in report["verification"]["canvas"]), report["verification"]
    assert "sch.doc.save" not in _write_actions(bridge)


def test_a_replacement_with_the_wrong_net_fails_the_postcondition(monkeypatch,
                                                                  tmp_path):
    plan = _prepare_plan(tmp_path, monkeypatch)
    page = _copy(AFTER_PAGE)
    for item in page["components"]:
        if item["primitiveId"] == "VINFLAG-2":
            item["state"]["Net"] = "GND"
            item["state"]["Name"] = "GND"
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan,
        geometry=[LIVE_PAGE, page], netlists=[PLAIN_NETS, PLAIN_NETS],
    )
    assert code == 3, report.get("notes")
    assert any("VINFLAG" in item and "found 0" in item
               for item in report["verification"]["canvas"]), report["verification"]
    assert "sch.doc.save" not in _write_actions(bridge)


def test_two_replacement_candidates_fail_the_postcondition(monkeypatch, tmp_path):
    plan = _prepare_plan(tmp_path, monkeypatch)
    page = _copy(AFTER_PAGE)
    page["components"].append(
        {"primitiveId": "VINFLAG-3",
         "state": {"ComponentType": "netflag", "X": 300.0, "Y": 450.0,
                   "Rotation": 0.0, "Net": "VIN", "Name": "VIN",
                   "Component": {"name": "Power-5V"}}})
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan,
        geometry=[LIVE_PAGE, page], netlists=[PLAIN_NETS, PLAIN_NETS],
    )
    assert code == 3, report.get("notes")
    assert any("VINFLAG" in item and "found 2" in item
               for item in report["verification"]["canvas"]), report["verification"]
    assert "sch.doc.save" not in _write_actions(bridge)


# --------------------------------------------------------------------------
# 6. the range guard compares attachment ids before and after
# --------------------------------------------------------------------------


def test_an_unexpected_attachment_disappearance_fails_the_range_guard(monkeypatch,
                                                                      tmp_path):
    plan = _prepare_plan(tmp_path, monkeypatch)
    before = _with_label(LIVE_PAGE, "EXTRA", "GND", (400.0, 100.0))
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan,
        geometry=[before, AFTER_PAGE], netlists=[PLAIN_NETS, PLAIN_NETS],
    )
    assert code == 2, report.get("notes")
    assert report["reason"] == "range_attachment_diff"
    assert report["range"]["attachmentsUnexpectedVanished"] == ["EXTRA"]
    assert "sch.doc.save" not in _write_actions(bridge)


def test_an_unexpected_new_attachment_fails_the_range_guard(monkeypatch, tmp_path):
    plan = _prepare_plan(tmp_path, monkeypatch)
    after = _with_label(AFTER_PAGE, "EXTRA", "GND", (400.0, 100.0))
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan,
        geometry=[LIVE_PAGE, after], netlists=[PLAIN_NETS, PLAIN_NETS],
    )
    assert code == 2, report.get("notes")
    assert report["reason"] == "range_attachment_diff"
    assert report["range"]["attachmentsUnexpectedAppeared"] == ["EXTRA"]
    assert "sch.doc.save" not in _write_actions(bridge)


def test_an_unplanned_netflag_fails_the_range_guard(monkeypatch, tmp_path):
    """Only the replacement of a planned row may appear; a second flag is an accident."""
    plan = _prepare_plan(tmp_path, monkeypatch)
    after = _copy(AFTER_PAGE)
    after["components"].append(
        {"primitiveId": "EXTRAFLAG",
         "state": {"ComponentType": "netflag", "X": 400.0, "Y": 100.0,
                   "Rotation": 0.0, "Net": "GND", "Name": "GND"}})
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan,
        geometry=[LIVE_PAGE, after], netlists=[PLAIN_NETS, PLAIN_NETS],
    )
    assert code == 2, report.get("notes")
    assert report["reason"] == "range_attachment_diff"
    assert report["range"]["attachmentsUnexpectedAppeared"] == ["EXTRAFLAG"]
    assert "sch.doc.save" not in _write_actions(bridge)


def test_an_already_applied_page_is_not_written_to(monkeypatch, tmp_path):
    plan = _prepare_plan(tmp_path, monkeypatch)
    code, bridge, report = _apply(
        monkeypatch, tmp_path, plan, geometry=[AFTER_PAGE], netlists=[PLAIN_NETS],
    )
    assert code == 0, report.get("notes")
    assert report["outcome"] == "already_applied"
    assert bridge.writes == [], "an already-applied page takes zero writes"
    assert report["idempotence"]["satisfied"] is True


def test_the_old_plan_without_attachment_rows_is_unchanged(monkeypatch, tmp_path):
    plan_path, _plan = _move_plan(tmp_path)
    bridge = _move_bridge()
    _stub_bridge(monkeypatch, bridge)
    _stub_export(monkeypatch, [
        _model(components=[("U1", ("", "")), ("U2", ("", ""))]),
        _model(components=[("U1", ("", "")), ("U2", ("", ""))]),
    ])
    result = tmp_path / "apply.json"
    code = cli.main(["edit", "apply", str(plan_path), "--json", str(result)])
    assert code == 0
    report = json.loads(result.read_text(encoding="utf-8"))
    assert "attachmentOps" not in report
    assert "attachmentsVanished" not in report["range"]
    assert _write_actions(bridge) == [
        "sch.modify_primitive", "sch.modify_primitive",
        "sch.delete_primitives", "sch.place_wire", "sch.doc.save",
    ]
    assert "attachment(s)" not in report["final"]
