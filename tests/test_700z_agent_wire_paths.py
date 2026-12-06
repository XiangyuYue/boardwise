"""700Z/700AL: the agent's explicit orthogonal ``wirePaths`` (synthetic).

The contract this file pins:

* a work order may state ``wirePaths`` beside ``attachmentDecisions`` +
  ``afterInput``; v2 paths start at the rotated pin, while 700AL's v1 paths
  start at the translated pin. Missing proof inputs and malformed paths still
  refuse by name and every old document without wirePaths is untouched;
* each id is a boundary wire of this move, the point list is finite,
  orthogonal, duplicate-free and **drawn exactly**: start on the rotated group
  pin, end on the original far endpoint (or the keep anchor);
* no router call stands behind the declared run, and no refusal silently
  repairs a point or falls back to ``wire_route``;
* the plan still runs the attachment re-derivation, the final sibling T /
  180° check and the full after proof; without a proof nothing is planned.

Synthetic only: the fixture page is 700V3's divider, the bridge is the 037
fake. P5, a real editor, path *search* and native art are not covered.
"""

from __future__ import annotations

import json

import pytest

from boardwise import cli
from boardwise.core.changeplan import ChangePlan
from boardwise.engines import agentadjusted as aa
from boardwise.engines import moveblock as mb
from boardwise.engines.draw import editor_pose

from test_700t_after_proof import _write
from test_700v3_repose_live import (
    EVIDENCE,
    KEEPS,
    PLAIN_NETS,
    _after_input,
    _bare_page,
    _apply,
    _host_after_page,
    _page,
    _plan,
    _posed_pins,
    _writes,
)
from test_700v3a_sibling_routes import _tee

#: R1 at file 0 (host 0): pin 1 on VIN (far (150,450)), pin 2 on MID (far (100,250)).
_PINS = {"R1": {"1": (100.0, 450.0), "2": (100.0, 350.0)}}
_BRIDGE_PINS = _posed_pins(0.0)
_GROUP = [mb.Part("R1", "p-R1", 100.0, 400.0, 0.0, (100.0, 400.0))]

#: At 270° R1's pin 1 lands at (150,400): a two-point straight run to (150,450).
_STRAIGHT = {"v1": [[150.0, 400.0], [150.0, 450.0]],
              "m1": [[50.0, 400.0], [50.0, 300.0], [100.0, 300.0], [100.0, 250.0]]}
#: At 90° both runs bend; v1 is the four-point path (V, H, V).
_POLYLINE = {
    "v1": [[50.0, 400.0], [50.0, 450.0], [150.0, 450.0]],
    "m1": [[150.0, 400.0], [150.0, 250.0], [100.0, 250.0]],
}


def _paths_of(**paths):
    return {wire_id: [list(point) for point in points]
            for wire_id, points in paths.items()}


def _plan_wires(paths, *, rotation=270.0, wire_routes=None, **kwargs):
    return mb.plan_wires(
        _bare_page(0.0), _GROUP, _PINS, 0.0, 0.0,
        attachment_ops=kwargs.pop("attachment_ops", []),
        page_pins={"R1": dict(_PINS["R1"])},
        wire_routes=wire_routes,
        wire_paths=paths,
        to_rotation=rotation,
        **kwargs,
    )


def _declared_points(moves):
    return {item.primitive_id: tuple(item.points_after) for item in moves}


def _points(document):
    return {key: tuple(tuple(float(value) for value in point) for point in points)
            for key, points in document.items()}


# --------------------------------------------------------------------------
# 1. the work order's entry: absent, shape, prerequisites
# --------------------------------------------------------------------------


def test_an_old_work_order_has_no_wire_paths_entry():
    assert aa.wire_paths_of({"schema": aa.SCHEMA, "mode": "agent-adjusted"}) is None
    assert aa.wire_paths_of({"attachmentDecisions": {}, "toRotation": 90}) is None


def test_the_declared_paths_are_read_point_for_point():
    paths = aa.wire_paths_of({
        "wirePaths": {"v1": [[150, 400], [150, 450]]},
        "attachmentDecisions": {}, "afterInput": "after.json", "toRotation": 270,
    })
    assert paths == {"v1": ((150.0, 400.0), (150.0, 450.0))}


@pytest.mark.parametrize(
    "document, keyword",
    [
        ({"wirePaths": {"v1": [[0, 0], [0, 10]]}}, "attachmentDecisions and afterInput"),
        ({"wirePaths": {"v1": [[0, 0], [10, 10]]}, "attachmentDecisions": {},
          "afterInput": "a.json"}, "diagonal"),
        ({"wirePaths": {}, "attachmentDecisions": {}, "afterInput": "a.json",
          "toRotation": 90}, "non-empty"),
        ({"wirePaths": {"v1": [[0, 0]]}, "attachmentDecisions": {},
          "afterInput": "a.json", "toRotation": 90}, "at least 2"),
        ({"wirePaths": {"v1": [[0, 0], [float("nan"), 10]]},
          "attachmentDecisions": {}, "afterInput": "a.json", "toRotation": 90},
         "finite"),
        ({"wirePaths": {"v1": [[0, 0], [True, 10]]}, "attachmentDecisions": {},
          "afterInput": "a.json", "toRotation": 90}, "bool is not a coordinate"),
        ({"wirePaths": {"v1": [[0, 0], [0, 10], [0, 0]]},
          "attachmentDecisions": {}, "afterInput": "a.json", "toRotation": 90},
         "twice"),
        ({"wirePaths": {"v1": [[0, 0], [10, 10]]}, "attachmentDecisions": {},
          "afterInput": "a.json", "toRotation": 90}, "diagonal"),
        ({"wirePaths": {}, "wireRoutes": {"v1": "straight"},
          "attachmentDecisions": {}, "afterInput": "a.json", "toRotation": 90},
         "non-empty"),
        ({"wirePaths": {"v1": [[0, 0], [0, 10]]},
          "wireRoutes": {"v1": "straight"}, "attachmentDecisions": {},
          "afterInput": "a.json", "toRotation": 90}, "wireRoutes"),
    ],
)
def test_a_bad_wire_paths_statement_is_refused_by_name(document, keyword):
    with pytest.raises(ValueError) as caught:
        aa.wire_paths_of(document)
    assert keyword in str(caught.value), str(caught.value)


# --------------------------------------------------------------------------
# 2. the planner draws the declared points and nothing else
# --------------------------------------------------------------------------


def test_a_two_point_straight_path_is_drawn_exactly(monkeypatch):
    def _no_router(*_args, **_kwargs):
        raise AssertionError("the declared path must not be searched again")

    monkeypatch.setattr(mb.addcomponent, "wire_route", _no_router)
    moves = _plan_wires(_paths_of(**_STRAIGHT))
    drawn = _declared_points(moves)
    assert drawn["v1"] == ((150.0, 400.0), (150.0, 450.0))
    assert "declared wirePaths" in moves[0].why


def test_a_four_point_polyline_is_drawn_exactly(monkeypatch):
    def _no_router(*_args, **_kwargs):
        raise AssertionError("the declared path must not be searched again")

    monkeypatch.setattr(mb.addcomponent, "wire_route", _no_router)
    moves = _plan_wires(_paths_of(**_STRAIGHT))
    drawn = _declared_points(moves)
    assert drawn["v1"] == ((150.0, 400.0), (150.0, 450.0))
    assert drawn["m1"] == (
        (50.0, 400.0), (50.0, 300.0), (100.0, 300.0), (100.0, 250.0),
    )
    assert len(moves) == 2


def test_the_final_sibling_check_still_runs_on_declared_paths(monkeypatch):
    """A declared path is not exempt: the T the editor would make is refused."""
    tee = {
        "v1": [[50.0, 400.0], [50.0, 420.0], [150.0, 420.0], [150.0, 450.0]],
        # m1 crosses v1's horizontal run at (125,420) with no shared vertex.
        "m1": [[150.0, 400.0], [120.0, 400.0], [120.0, 420.0], [120.0, 250.0], [100.0, 250.0]],
    }
    with pytest.raises(mb.MoveRefused) as caught:
        _plan_wires(_paths_of(**tee), rotation=90.0)
    assert "shared endpoint" in str(caught.value), str(caught.value)


def test_a_declared_path_starting_off_the_rotated_pin_is_refused():
    with pytest.raises(mb.MoveRefused) as caught:
        _plan_wires(_paths_of(v1=[[140.0, 400.0], [140.0, 450.0]]))
    message = str(caught.value)
    assert "starts at" in message and "rotated" in message, message


def test_a_declared_path_ending_off_the_far_endpoint_is_refused():
    with pytest.raises(mb.MoveRefused) as caught:
        _plan_wires(_paths_of(v1=[[150.0, 400.0], [150.0, 440.0]]))
    message = str(caught.value)
    assert "ends at" in message and "endpoint" in message, message


def test_an_unknown_wire_id_is_refused():
    with pytest.raises(mb.MoveRefused) as caught:
        _plan_wires(_paths_of(v9=[[150.0, 400.0], [150.0, 450.0]]))
    assert "not touched by this move" in str(caught.value)


def test_an_internal_wire_id_is_refused(monkeypatch):
    class _Internal:
        primitive_id = "v1"
        net = "VIN"
        points = ((100.0, 450.0),)
        hits = [("R1", "1"), ("R1", "2")]

    monkeypatch.setattr(mb, "_touched_wires", lambda *_a, **_k: [_Internal()])
    with pytest.raises(mb.MoveRefused) as caught:
        _plan_wires(_paths_of(v1=[[150.0, 400.0], [150.0, 450.0]]))
    assert "not internal wires" in str(caught.value)


def test_a_move_with_group_stub_cannot_take_a_declared_path(monkeypatch):
    class _Op:
        action = "move-with-group"
        kind = "netflag"
        primitive_id = "F1"
        wire_id = "v1"
        to_at = (150.0, 450.0)
        from_at = (150.0, 450.0)

    monkeypatch.setattr(mb, "_verify_attachment_ops", lambda *_a, **_k: [_Op()])
    with pytest.raises(mb.MoveRefused) as caught:
        _plan_wires(_paths_of(**_STRAIGHT), attachment_ops=[_Op()])
    assert "move-with-group" in str(caught.value), str(caught.value)


def test_wire_paths_and_wire_routes_for_one_wire_conflict():
    with pytest.raises(mb.MoveRefused) as caught:
        _plan_wires(_paths_of(**_STRAIGHT), wire_routes={"v1": "straight"})
    assert "wireRoutes" in str(caught.value) or "wire_routes" in str(caught.value)


def test_wire_paths_without_a_v2_rotation_are_allowed_for_a_translation():
    """700AL: a v1 path starts at the translated pin, not a rotated one."""
    moves = _plan_wires(
        _paths_of(v1=[[100.0, 450.0], [150.0, 450.0]]),
        rotation=None,
    )
    assert _declared_points(moves)["v1"] == ((100.0, 450.0), (150.0, 450.0))


def test_wire_paths_without_the_attachment_path_is_refused():
    with pytest.raises(mb.MoveRefused) as caught:
        mb.plan_wires(_bare_page(0.0), _GROUP, _PINS, 0.0, 0.0,
                      wire_paths=_paths_of(**_STRAIGHT), to_rotation=270.0)
    assert "attachment path" in str(caught.value), str(caught.value)


# --------------------------------------------------------------------------
# 3. the fake live plan: the order is carried, the after proof is bound
# --------------------------------------------------------------------------


def _work(tmp_path, paths, *, to_rotation=270.0, name="work.json"):
    after = _after_input(tmp_path, rotation=editor_pose(0.0, False)[0])
    payload = aa.propose_agent_adjusted_move(
        EVIDENCE, ["R1"], 0, 0, "Route the boundary wires by hand.",
        to_rotation=to_rotation, attachment_decisions=dict(KEEPS),
        after_input=str(after),
    )
    payload["wirePaths"] = {key: [list(point) for point in points]
                            for key, points in paths.items()}
    return _write(tmp_path, payload, name)


def test_the_live_plan_carries_wire_paths_and_binds_the_after_proof(
        tmp_path, monkeypatch, capsys):
    work = _work(tmp_path, _STRAIGHT)
    code, _bridge, out, json_out = _plan(
        tmp_path, monkeypatch, work, geometry=_page(0.0), pins=_BRIDGE_PINS)
    printed = capsys.readouterr()
    assert code == 0, printed.err + printed.out
    plan = ChangePlan.load(out)
    payload = json.loads(json_out.read_text(encoding="utf-8"))
    assert payload.get("afterProof"), "the plan's own after proof is the gate"
    drawn = {op.primitive_id: tuple(op.points_after) for op in plan.change.wire_ops}
    assert drawn["v1"] == ((150.0, 400.0), (150.0, 450.0))


def test_a_plan_without_a_proof_is_refused_before_the_bridge(tmp_path, monkeypatch):
    from test_700v3_repose_live import _page as page

    work = _write(tmp_path, {
        "schema": aa.SCHEMA, "mode": "agent-adjusted", "status": "proposed",
        "designators": ["R1"], "delta": {"dx": 0.0, "dy": 0.0},
        "semanticReason": "no proof", "instances": [],
        "targetFreeProven": False, "netlistIdentityProven": False,
        "openQuestions": [], "guards": [], "nextCommand": [],
        "toRotation": 270.0, "wirePaths": _paths_of(**_STRAIGHT),
    }, "no-proof.json")

    def _no_bridge(_args):
        raise AssertionError("a work order without a proof must not open the bridge")

    monkeypatch.setattr(cli, "_open_cli", _no_bridge)
    code = cli.main([
        "edit", "plan", "--move", "--designators", "R1",
        "--dx", "0", "--dy", "0", "-o", str(tmp_path / "plan.json"),
        "--work-order", str(work),
    ])
    assert code == 5


# --------------------------------------------------------------------------
# 4. the fake apply: the declared path is written and read back; a stale
#    page saves nothing
# --------------------------------------------------------------------------


def _runs(params):
    runs = []

    def walk(node):
        if isinstance(node, list):
            if node and all(
                isinstance(point, list) and len(point) == 2
                and all(isinstance(value, (int, float)) for value in point)
                for point in node
            ):
                runs.append(tuple(tuple(float(value) for value in point)
                                  for point in node))
            for item in node:
                walk(item)
        elif isinstance(node, dict):
            for item in node.values():
                walk(item)

    walk(params)
    return runs


def test_a_fake_apply_writes_the_declared_path_and_reads_it_back(
        tmp_path, monkeypatch, capsys):
    work = _work(tmp_path, _POLYLINE, to_rotation=90.0)
    code, _bridge, out, _json = _plan(
        tmp_path, monkeypatch, work, geometry=_page(0.0), pins=_BRIDGE_PINS)
    assert code == 0, capsys.readouterr().err
    plan = ChangePlan.load(out)
    declared = {op.primitive_id: tuple(op.points_after)
                for op in plan.change.wire_ops}

    code, bridge, report = _apply(
        monkeypatch, tmp_path, out,
        before_page=_page(0.0), after_page=_host_after_page(out, rotation=270.0),
        netlists=[PLAIN_NETS, PLAIN_NETS],
    )
    assert code == 0, report.get("notes")
    placed = [run for params in _writes(bridge, "sch.place_wire")
              for run in _runs(params)]
    for path in declared.values():
        assert path in placed, (path, placed)
    assert "sch.doc.save" in [action for action, _params in bridge.writes]


def test_a_stale_after_page_is_not_saved(tmp_path, monkeypatch, capsys):
    work = _work(tmp_path, _POLYLINE, to_rotation=90.0)
    code, _bridge, out, _json = _plan(
        tmp_path, monkeypatch, work, geometry=_page(0.0), pins=_BRIDGE_PINS)
    assert code == 0, capsys.readouterr().err
    code, bridge, report = _apply(
        monkeypatch, tmp_path, out,
        before_page=_page(0.0), after_page=_page(0.0),
        netlists=[PLAIN_NETS, PLAIN_NETS],
    )
    assert code != 0
    assert "sch.doc.save" not in [action for action, _params in bridge.writes]
    assert report, "a refusal still reports why"
