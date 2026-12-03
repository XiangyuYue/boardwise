"""700V: move-block v2 — one unmirrored part actually re-orients (file angles).

The causal claims this file pins, all against the *public* contracts:

* v1 is frozen: no `moveVersion`, no `to.rotation`, same bytes and same
  precondition/postcondition prose;
* v2 states `moveVersion: 2` and `to.rotation` in LayoutPlan/file angles, and a
  round-trip keeps both;
* every illegal v2 shape is refused **by name** — a non-90 angle, a bool, NaN,
  an unknown version, `to.rotation` on a v1 row, a mirror key, two move rows, a
  v2 row whose angle does not change, a v2 row with no target angle;
* the builder refuses the same shapes the JSON reader refuses, so a plan built
  in code cannot state what a loaded plan is rejected for;
* v2 attachment rows are `keep` only.

The first red run on the unmodified tree is the evidence that these tests pin
the causal hunks: `PlanMove` has no `move_version`/`to_rotation`, so the v2
tests fail with a `TypeError` while the v1 tests already pass.
"""

from __future__ import annotations

import json

import pytest

from boardwise.core.changeplan import (
    MOVE_BLOCK_KIND,
    ChangePlan,
    ChangePlanError,
    PlanAttachmentOp,
    PlanIsland,
    PlanMove,
    PlanSource,
    PlanWireOp,
    move_block_plan,
)


def _source() -> PlanSource:
    return PlanSource(input_sha256="0" * 64, page_uuid="page-1", project_uuid="proj-1")


def _wire() -> PlanWireOp:
    return PlanWireOp(
        primitive_id="w-1",
        kind="redraw",
        net="MID",
        points_before=[(100.0, 100.0), (200.0, 100.0)],
        points_after=[(100.0, 100.0), (200.0, 100.0)],
    )


def _v1_plan() -> ChangePlan:
    return move_block_plan(
        _source(),
        moves=[PlanMove(
            designator="R1", primitive_id="p-R1",
            from_at=(100.0, 100.0), from_rotation=0.0, to_at=(150.0, 100.0),
        )],
        wire_ops=[_wire()],
        islands=[PlanIsland(pin="R1.1", mates=["R2.2"])],
        designators=["R1"],
        dx=50.0,
        dy=0.0,
        baseline_findings=[],
    )


def _v2_plan(angle: float = 90.0, origin: tuple[float, float] = (100.0, 100.0),
             delta: tuple[float, float] = (0.0, 0.0)) -> ChangePlan:
    return move_block_plan(
        _source(),
        moves=[PlanMove(
            designator="U4", primitive_id="p-U4",
            from_at=origin, from_rotation=0.0,
            to_at=(origin[0] + delta[0], origin[1] + delta[1]),
            move_version=2, to_rotation=angle,
        )],
        wire_ops=[_wire()],
        islands=[PlanIsland(pin="U4.1", mates=["R1.2"])],
        designators=["U4"],
        dx=delta[0],
        dy=delta[1],
        baseline_findings=[],
    )


def _roundtrip(plan: ChangePlan, tmp_path) -> tuple[dict, ChangePlan]:
    path = tmp_path / "plan.json"
    plan.dump(path)
    text = path.read_text(encoding="utf-8")
    loaded = ChangePlan.load(path)
    return json.loads(text), loaded


# ---------------------------------------------------------------- v1 frozen


def test_v1_json_keeps_exact_keys_and_prose(tmp_path) -> None:
    payload, loaded = _roundtrip(_v1_plan(), tmp_path)
    row = payload["change"]["moves"][0]
    assert row == {
        "designator": "R1",
        "primitiveId": "p-R1",
        "from": {"x": 100.0, "y": 100.0, "rotation": 0.0},
        "to": {"x": 150.0, "y": 100.0},
    }
    assert loaded.to_jsonable() == payload
    assert "moveVersion" not in json.dumps(payload)
    assert loaded.change.moves[0].move_version == 1
    assert loaded.change.moves[0].to_rotation is None
    # The 037 prose must not grow a rotation line for a translation.
    assert not any("rotat" in line.lower() for line in loaded.expected_postcondition)


def test_v1_row_with_target_angle_is_refused(tmp_path) -> None:
    payload, _ = _roundtrip(_v1_plan(), tmp_path)
    payload["change"]["moves"][0]["to"]["rotation"] = 90.0
    path = tmp_path / "v1_angle.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ChangePlanError):
        ChangePlan.load(path)


# ---------------------------------------------------------------- v2 happy path


@pytest.mark.parametrize("angle", [90.0, 180.0, 270.0, -90.0])
def test_v2_roundtrip_keeps_version_and_file_angle(angle: float, tmp_path) -> None:
    payload, loaded = _roundtrip(_v2_plan(angle), tmp_path)
    row = payload["change"]["moves"][0]
    assert row["moveVersion"] == 2
    assert row["to"]["rotation"] == angle % 360.0
    assert loaded.change.moves[0].move_version == 2
    assert loaded.change.moves[0].to_rotation == angle % 360.0
    assert loaded.to_jsonable() == payload


def test_v2_rotation_about_origin_is_zero_displacement(tmp_path) -> None:
    payload, _ = _roundtrip(_v2_plan(180.0), tmp_path)
    row = payload["change"]["moves"][0]
    # A pure re-orientation rotates about the part origin: the origin itself
    # does not travel, so a v2 plan may carry dx=dy=0 — and only for a rotation
    # that actually changes the pose (the same-angle case is refused below).
    assert row["from"]["x"] == row["to"]["x"]
    assert row["from"]["y"] == row["to"]["y"]
    assert row["from"]["rotation"] != row["to"]["rotation"]


# ---------------------------------------------------------------- v2 refusals


def _refuse(tmp_path, payload: dict, name: str) -> ChangePlanError:
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ChangePlanError) as excinfo:
        ChangePlan.load(path)
    return excinfo.value


@pytest.mark.parametrize("angle", [45.0, 30.0, 1.0])
def test_v2_non_90_angle_refused(tmp_path, angle: float) -> None:
    payload, _ = _roundtrip(_v2_plan(), tmp_path)
    payload["change"]["moves"][0]["to"]["rotation"] = angle
    error = _refuse(tmp_path, payload, f"angle{angle:g}")
    assert "90" in str(error)


@pytest.mark.parametrize("value", [True, False])
def test_v2_bool_angle_refused(tmp_path, value: bool) -> None:
    payload, _ = _roundtrip(_v2_plan(), tmp_path)
    payload["change"]["moves"][0]["to"]["rotation"] = value
    _refuse(tmp_path, payload, f"bool{value}")


def test_v2_nan_angle_refused(tmp_path) -> None:
    payload, _ = _roundtrip(_v2_plan(), tmp_path)
    payload["change"]["moves"][0]["to"]["rotation"] = float("nan")
    _refuse(tmp_path, payload, "nan")


def test_v2_unknown_version_refused(tmp_path) -> None:
    payload, _ = _roundtrip(_v2_plan(), tmp_path)
    payload["change"]["moves"][0]["moveVersion"] = 3
    _refuse(tmp_path, payload, "version3")


def test_v2_missing_target_angle_refused(tmp_path) -> None:
    payload, _ = _roundtrip(_v2_plan(), tmp_path)
    del payload["change"]["moves"][0]["to"]["rotation"]
    _refuse(tmp_path, payload, "missing-angle")


def test_v2_same_angle_refused(tmp_path) -> None:
    payload, _ = _roundtrip(_v2_plan(), tmp_path)
    payload["change"]["moves"][0]["from"]["rotation"] = 90.0
    payload["change"]["moves"][0]["to"]["rotation"] = 90.0
    _refuse(tmp_path, payload, "same-angle")


def test_v2_mirror_key_refused(tmp_path) -> None:
    payload, _ = _roundtrip(_v2_plan(), tmp_path)
    payload["change"]["moves"][0]["to"]["mirror"] = False
    _refuse(tmp_path, payload, "mirror")


def test_v2_two_move_rows_refused(tmp_path) -> None:
    payload, _ = _roundtrip(_v2_plan(), tmp_path)
    second = json.loads(json.dumps(payload["change"]["moves"][0]))
    second["designator"] = "U5"
    second["primitiveId"] = "p-U5"
    payload["change"]["moves"].append(second)
    payload["target"]["designators"] = ["U4", "U5"]
    _refuse(tmp_path, payload, "two-rows")


# ---------------------------------------------------------------- builder parity


def test_builder_refuses_non_90_angle() -> None:
    with pytest.raises((ChangePlanError, ValueError)):
        _v2_plan(45.0)


def test_builder_refuses_same_angle() -> None:
    with pytest.raises((ChangePlanError, ValueError)):
        move_block_plan(
            _source(),
            moves=[PlanMove(
                designator="U4", primitive_id="p-U4",
                from_at=(100.0, 100.0), from_rotation=90.0,
                to_at=(100.0, 100.0), move_version=2, to_rotation=90.0,
            )],
            wire_ops=[_wire()],
            islands=[PlanIsland(pin="U4.1", mates=[])],
            designators=["U4"], dx=0.0, dy=0.0,
        )


def test_builder_refuses_two_v2_rows() -> None:
    with pytest.raises((ChangePlanError, ValueError)):
        move_block_plan(
            _source(),
            moves=[
                PlanMove(designator="U4", primitive_id="p-U4",
                         from_at=(0.0, 0.0), to_at=(0.0, 0.0),
                         move_version=2, to_rotation=90.0),
                PlanMove(designator="U5", primitive_id="p-U5",
                         from_at=(100.0, 0.0), to_at=(100.0, 0.0),
                         move_version=2, to_rotation=90.0),
            ],
            wire_ops=[], islands=[PlanIsland(pin="U4.1", mates=[])],
            designators=["U4", "U5"], dx=0.0, dy=0.0,
        )


def test_builder_refuses_v2_without_target_angle() -> None:
    with pytest.raises((ChangePlanError, ValueError)):
        move_block_plan(
            _source(),
            moves=[PlanMove(
                designator="U4", primitive_id="p-U4",
                from_at=(0.0, 0.0), to_at=(0.0, 0.0), move_version=2,
            )],
            wire_ops=[], islands=[PlanIsland(pin="U4.1", mates=[])],
            designators=["U4"], dx=0.0, dy=0.0,
        )


# ---------------------------------------------------------------- attachments


def test_v2_attachment_op_must_keep(tmp_path) -> None:
    payload, _ = _roundtrip(_v2_plan(), tmp_path)
    payload["change"]["attachmentOps"] = [{
        "moveVersion": 1,
        "primitiveId": "lbl-1",
        "wireId": "w-1",
        "kind": "netlabel",
        "net": "MID",
        "action": "move-with-group",
        "from": {"x": 120.0, "y": 100.0, "rotation": 0.0},
        "to": {"x": 120.0, "y": 100.0},
    }]
    _refuse(tmp_path, payload, "v2-move-with-group")


def test_v2_empty_attachments_is_allowed() -> None:
    plan = _v2_plan()
    assert plan.change.attachment_ops == []
    assert "attachmentOps" not in plan.to_jsonable()["change"]
