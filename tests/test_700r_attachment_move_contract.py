"""700R: `change.attachmentOps` — a readable, not-yet-executable move contract.

The batch adds one optional statement to a `move-block` ChangePlan: every
netlabel/netflag sitting on a wire the plan takes off, and whether it stays put
(``keep``) or travels with the group (``move-with-group``). The public contract
has three sides, and each one has tests here:

* the **row** — closed keys, ``moveVersion: 1``, identity facts, finite
  coordinates, and the two actions' displacement rules;
* the **two readers** — the JSON reader and `move_block_plan` refuse the same
  rows, and an empty list leaves the 037 document byte-identical;
* the **only execution claim this build may make** — `edit apply` refuses a
  non-empty list with exit 5 *before* `_open_cli`, so no daemon, bridge or page
  is touched. Nothing in this batch moves an attachment on a real host.
"""

from __future__ import annotations

import argparse
import copy
import json
import math

import pytest

from boardwise import cli
from boardwise.cli import _finding_signature  # noqa: F401  (import parity with 037)
from boardwise.core.changeplan import (
    ATTACHMENT_OP_ACTIONS,
    ATTACHMENT_OP_KINDS,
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

SHA = "a" * 64

ROW_KEYS = {
    "moveVersion", "primitiveId", "wireId", "kind", "net", "action", "from", "to",
}
FROM_KEYS = {"x", "y", "rotation"}
TO_KEYS = {"x", "y"}


# --------------------------------------------------------------------------
# fixtures: one valid 037 move plan, with or without attachment rows
# --------------------------------------------------------------------------


def _source() -> PlanSource:
    return PlanSource(input_sha256=SHA, page_uuid="page-1")


def _wire_ops() -> list[PlanWireOp]:
    return [
        PlanWireOp(
            primitive_id="wire-3",
            kind="redraw",
            net="SEC_GND",
            points_before=[(100.0, 200.0), (105.0, 200.0)],
            points_after=[(105.0, 200.0), (110.0, 200.0)],
        )
    ]


def _moves() -> list[PlanMove]:
    return [
        PlanMove(
            designator="R8",
            primitive_id="p-R8",
            from_at=(100.0, 300.0),
            from_rotation=0.0,
            to_at=(120.0, 300.0),
        )
    ]


def _plan(attachment_ops: list[PlanAttachmentOp] | None = None) -> ChangePlan:
    return move_block_plan(
        _source(),
        moves=_moves(),
        wire_ops=_wire_ops(),
        islands=[PlanIsland(pin="R8.1", mates=["U4.1"])],
        designators=["R8"],
        dx=20.0,
        dy=0.0,
        baseline_findings=["rule|WARN|old|1|"],
        attachment_ops=attachment_ops,
    )


def _op(**overrides) -> PlanAttachmentOp:
    fields = dict(
        primitive_id="flag-9",
        wire_id="wire-3",
        kind="netflag",
        net="SEC_GND",
        action="move-with-group",
        from_at=(100.0, 200.0),
        from_rotation=0.0,
        to_at=(120.0, 200.0),
    )
    fields.update(overrides)
    return PlanAttachmentOp(**fields)


def _row(**overrides) -> dict:
    row = {
        "moveVersion": 1,
        "primitiveId": "flag-9",
        "wireId": "wire-3",
        "kind": "netflag",
        "net": "SEC_GND",
        "action": "move-with-group",
        "from": {"x": 100.0, "y": 200.0, "rotation": 0.0},
        "to": {"x": 120.0, "y": 200.0},
    }
    row.update(overrides)
    return row


def _payload() -> dict:
    return _plan([_op()]).to_jsonable()


def _refused(payload: dict, *fragments: str) -> str:
    with pytest.raises(ChangePlanError) as caught:
        ChangePlan.from_jsonable(payload)
    message = str(caught.value)
    for fragment in fragments:
        assert fragment in message, message
    return message


def _old_shape_payload() -> dict:
    """A 037 `move-block` document as this build wrote it before 700R."""
    return {
        "planVersion": 1,
        "source": {
            "inputSha256": SHA,
            "projectUuid": "",
            "pageUuid": "page-1",
            "hostVersion": "",
            "connectorVersion": "",
        },
        "target": {
            "primitiveId": "",
            "designator": "R8",
            "expectedValue": "",
            "designators": ["R8"],
            "dx": 20.0,
            "dy": 0.0,
        },
        "change": {
            "kind": MOVE_BLOCK_KIND,
            "moves": [
                {
                    "designator": "R8",
                    "primitiveId": "p-R8",
                    "from": {"x": 100.0, "y": 300.0, "rotation": 0.0},
                    "to": {"x": 120.0, "y": 300.0},
                }
            ],
            "wireOps": [
                {
                    "primitiveId": "wire-3",
                    "kind": "redraw",
                    "net": "SEC_GND",
                    "pointsBefore": [[100.0, 200.0], [105.0, 200.0]],
                    "pointsAfter": [[105.0, 200.0], [110.0, 200.0]],
                }
            ],
            "islands": [{"pin": "R8.1", "mates": ["U4.1"]}],
            "baselineFindings": ["rule|WARN|old|1|"],
        },
        "preconditions": ["pageUuid page-1 is still the focused page"],
        "expectedPostcondition": [
            "every part of the group is at its planned point: R8 → (120, 300)"
        ],
    }


def _component_value_payload() -> dict:
    return {
        "planVersion": 1,
        "source": {
            "inputSha256": SHA,
            "projectUuid": "",
            "pageUuid": "page-1",
            "hostVersion": "",
            "connectorVersion": "",
        },
        "target": {"primitiveId": "p-R1", "designator": "R1", "expectedValue": "1k"},
        "change": {"kind": "component-value", "before": "1k", "after": "2k"},
        "preconditions": [],
        "expectedPostcondition": [],
    }


# --------------------------------------------------------------------------
# 1. the vocabulary and the dataclass default
# --------------------------------------------------------------------------


def test_the_attachment_vocabulary_is_closed_to_the_two_kinds_and_three_actions():
    assert ATTACHMENT_OP_KINDS == ("netlabel", "netflag")
    assert ATTACHMENT_OP_ACTIONS == ("keep", "move-with-group", "move-to")
    assert PlanAttachmentOp().move_version == 1


# --------------------------------------------------------------------------
# 2. the serializer: non-empty rows, exact keys, and the old bytes
# --------------------------------------------------------------------------


def test_a_row_is_written_with_the_closed_keys_in_the_stated_order():
    payload = _payload()
    rows = payload["change"]["attachmentOps"]
    assert len(rows) == 1
    row = rows[0]
    assert set(row) == ROW_KEYS
    assert list(row) == [
        "moveVersion", "primitiveId", "wireId", "kind", "net", "action", "from", "to",
    ]
    assert set(row["from"]) == FROM_KEYS
    assert set(row["to"]) == TO_KEYS
    assert row["moveVersion"] == 1
    assert row["action"] == "move-with-group"
    assert row["from"] == {"x": 100.0, "y": 200.0, "rotation": 0.0}
    assert row["to"] == {"x": 120.0, "y": 200.0}


def test_keep_and_move_rows_round_trip_through_json_and_keep_their_prose():
    ops = [
        _op(primitive_id="label-1", kind="netlabel", action="keep",
            from_at=(100.0, 200.0), to_at=(100.0, 200.0)),
        _op(),
    ]
    plan = _plan(ops)
    payload = plan.to_jsonable()
    assert [row["action"] for row in payload["change"]["attachmentOps"]] == [
        "keep", "move-with-group",
    ]
    loaded = ChangePlan.from_jsonable(json.loads(json.dumps(payload)))
    assert loaded.change.attachment_ops == ops
    assert loaded.to_jsonable() == payload
    assert loaded.preconditions == plan.preconditions
    assert loaded.expected_postcondition == plan.expected_postcondition
    assert any("attachment" in line for line in plan.preconditions)
    assert any("attachment" in line for line in plan.expected_postcondition)


def test_an_empty_list_writes_no_key_and_leaves_the_document_identical():
    plain = _plan()
    empty = _plan([])
    assert "attachmentOps" not in plain.to_jsonable()["change"]
    assert plain.to_jsonable() == empty.to_jsonable()
    assert json.dumps(plain.to_jsonable(), sort_keys=True) == json.dumps(
        empty.to_jsonable(), sort_keys=True
    )
    # The 037 prose, verbatim: an empty list adds no attachment line and loses
    # none of the lines the old plan carried.
    assert plain.preconditions == [
        "pageUuid page-1 is still the focused page",
        "every part of the group (R8) is still where the plan measured it",
        "the wires the plan takes off are still on the page",
        "the landing area 20 right / 0 down of the group is still free",
        "the recipes and designators are still the ones this plan was built from",
    ]
    assert len(plain.expected_postcondition) == 4
    assert plain.expected_postcondition[0] == (
        "every part of the group is at its planned point: R8 → (120, 300)"
    )
    assert plain.expected_postcondition[-1] == (
        "no rule reports a finding it did not report before"
    )
    assert not any(
        "attachment" in line
        for line in plain.preconditions + plain.expected_postcondition
    )


def test_an_old_037_document_dumps_back_to_the_same_bytes():
    old = _old_shape_payload()
    plan = ChangePlan.from_jsonable(copy.deepcopy(old))
    assert plan.change.attachment_ops == []
    assert plan.to_jsonable() == old
    assert json.dumps(plan.to_jsonable(), sort_keys=True) == json.dumps(
        old, sort_keys=True
    )
    assert not any(
        "attachment" in line
        for line in plan.preconditions + plan.expected_postcondition
    )


def test_an_empty_json_list_reads_as_nothing_and_is_not_written_back():
    payload = _plan().to_jsonable()
    payload["change"]["attachmentOps"] = []
    plan = ChangePlan.from_jsonable(payload)
    assert plan.change.attachment_ops == []
    assert "attachmentOps" not in plan.to_jsonable()["change"]


def test_only_the_move_block_kind_accepts_the_key():
    payload = _component_value_payload()
    payload["change"]["attachmentOps"] = [_row()]
    message = _refused(payload, "attachmentOps", "unknown key")
    assert message.startswith("change"), message


def test_the_closed_schema_declares_the_key_for_move_block_only():
    from boardwise.core import changeplan as cp

    assert "attachmentOps" in cp._CHANGE_KEYS[cp.MOVE_BLOCK_KIND]
    for kind, keys in cp._CHANGE_KEYS.items():
        if kind != cp.MOVE_BLOCK_KIND:
            assert "attachmentOps" not in keys, kind


# --------------------------------------------------------------------------
# 3. the JSON reader's refusals
# --------------------------------------------------------------------------


def _mutate(mutator) -> dict:
    payload = _payload()
    mutator(payload, payload["change"]["attachmentOps"][0])
    return payload


def _drop_version(payload, row):
    del row["moveVersion"]


def _version_two(payload, row):
    row["moveVersion"] = 2


def _version_true(payload, row):
    row["moveVersion"] = True


def _version_float(payload, row):
    row["moveVersion"] = 1.0


def _version_text(payload, row):
    row["moveVersion"] = "1"


def _unknown_kind(payload, row):
    row["kind"] = "netlabel-typo"


def _unknown_action(payload, row):
    row["action"] = "translate"


def _empty_primitive(payload, row):
    row["primitiveId"] = ""


def _numeric_primitive(payload, row):
    row["primitiveId"] = 7


def _empty_wire(payload, row):
    row["wireId"] = ""


def _unknown_wire(payload, row):
    row["wireId"] = "wire-9"


def _empty_net(payload, row):
    row["net"] = ""


def _numeric_net(payload, row):
    row["net"] = 5


def _duplicate_primitive(payload, row):
    payload["change"]["attachmentOps"].append(copy.deepcopy(row))


def _nan_to_x(payload, row):
    row["to"]["x"] = float("nan")


def _inf_from_y(payload, row):
    row["from"]["y"] = float("inf")


def _bool_to_y(payload, row):
    row["to"]["y"] = True


def _keep_moves(payload, row):
    row["action"] = "keep"
    row["to"] = {"x": 120.0, "y": 200.0}


def _move_short(payload, row):
    row["to"] = {"x": 110.0, "y": 200.0}


def _move_vertical(payload, row):
    row["to"] = {"x": 100.0, "y": 210.0}


def _missing_rotation(payload, row):
    del row["from"]["rotation"]


def _extra_row_key(payload, row):
    row["detail"] = "why"


def _extra_from_key(payload, row):
    row["from"]["mirror"] = False


def _not_a_list(payload, row):
    payload["change"]["attachmentOps"] = {"primitiveId": "flag-9"}


def _explicit_null(payload, row):
    payload["change"]["attachmentOps"] = None


def _row_not_object(payload, row):
    payload["change"]["attachmentOps"] = ["flag-9"]


@pytest.mark.parametrize(
    "mutator, fragments",
    [
        (_drop_version, ("moveVersion", "missing")),
        (_version_two, ("moveVersion",)),
        (_version_true, ("moveVersion",)),
        (_version_float, ("moveVersion",)),
        (_version_text, ("moveVersion", "integer")),
        (_unknown_kind, ("kind", "netlabel")),
        (_unknown_action, ("action", "keep")),
        (_empty_primitive, ("primitiveId", "empty")),
        (_numeric_primitive, ("primitiveId", "must be a string")),
        (_empty_wire, ("wireId", "empty")),
        (_unknown_wire, ("wireOps",)),
        (_empty_net, ("net", "empty")),
        (_numeric_net, ("net", "must be a string")),
        (_duplicate_primitive, ("twice",)),
        (_nan_to_x, ("finite",)),
        (_inf_from_y, ("finite",)),
        (_bool_to_y, ("finite",)),
        (_keep_moves, ("keep",)),
        (_move_short, ("target.dx/target.dy",)),
        (_move_vertical, ("target.dx/target.dy",)),
        (_missing_rotation, ("rotation", "finite")),
        (_extra_row_key, ("unknown key", "detail")),
        (_extra_from_key, ("unknown key", "mirror")),
        (_not_a_list, ("must be a list",)),
        (_explicit_null, ("must be a list", "None")),
        (_row_not_object, ("must be an object",)),
    ],
    ids=[
        "missing-version", "version-2", "bool-version", "float-version",
        "string-version", "unknown-kind", "unknown-action", "empty-primitive",
        "numeric-primitive", "empty-wire", "unknown-wire", "empty-net",
        "numeric-net", "duplicate-primitive", "nan-coordinate", "inf-coordinate",
        "bool-coordinate", "keep-with-displacement", "move-not-the-group-delta",
        "move-wrong-axis", "missing-rotation", "extra-row-key", "extra-from-key",
        "rows-not-a-list", "explicit-null", "row-not-an-object",
    ],
)
def test_the_json_reader_refuses_malformed_attachment_rows(mutator, fragments):
    _refused(_mutate(mutator), *fragments)


# --------------------------------------------------------------------------
# 4. the builder enforces the same invariants as the reader
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "overrides, fragments",
    [
        ({"wire_id": "wire-9"}, ("wireOps",)),
        ({"kind": "netlabel-typo"}, ("kind",)),
        ({"action": "translate"}, ("action",)),
        ({"primitive_id": ""}, ("primitiveId", "empty")),
        ({"net": ""}, ("net", "empty")),
        ({"action": "keep"}, ("keep",)),
        ({"to_at": (110.0, 200.0)}, ("target.dx/target.dy",)),
        ({"to_at": (float("nan"), 200.0)}, ("finite",)),
        ({"from_at": (True, 200.0)}, ("finite",)),
        ({"move_version": 2}, ("moveVersion",)),
        ({"move_version": True}, ("moveVersion",)),
        ({"from_at": None}, ("from",)),
        ({"to_at": None}, ("to",)),
    ],
    ids=[
        "unknown-wire", "unknown-kind", "unknown-action", "empty-primitive",
        "empty-net", "keep-with-displacement", "move-not-the-group-delta",
        "nan-coordinate", "bool-coordinate", "version-2", "bool-version",
        "missing-from", "missing-to",
    ],
)
def test_the_builder_refuses_the_same_rows(overrides, fragments):
    with pytest.raises(ChangePlanError) as caught:
        _plan([_op(**overrides)])
    message = str(caught.value)
    for fragment in fragments:
        assert fragment in message, message


def test_the_builder_refuses_a_duplicate_attachment_id():
    with pytest.raises(ChangePlanError) as caught:
        _plan([_op(), _op()])
    assert "twice" in str(caught.value), str(caught.value)


def test_the_builder_refuses_rows_with_no_wire_ops_to_sit_on():
    with pytest.raises(ChangePlanError) as caught:
        move_block_plan(
            _source(),
            moves=_moves(),
            wire_ops=[],
            islands=[PlanIsland(pin="R8.1", mates=["U4.1"])],
            designators=["R8"],
            dx=20.0,
            dy=0.0,
            attachment_ops=[_op()],
        )
    assert "wireOps" in str(caught.value), str(caught.value)


# --------------------------------------------------------------------------
# 5. apply: readable, not executable — exit 5 before `_open_cli`
# --------------------------------------------------------------------------


def test_apply_refuses_attachment_rows_before_opening_the_bridge(
    tmp_path, monkeypatch, capsys
):
    path = tmp_path / "move-plan.json"
    _plan([_op()]).dump(path)
    before = path.read_bytes()
    calls = []

    def _must_not_open(args):
        calls.append(args)
        raise AssertionError("_open_cli must not be called for attachmentOps")

    monkeypatch.setattr(cli, "_open_cli", _must_not_open)
    assert cli._cmd_edit_apply(argparse.Namespace(plan=str(path))) == 5
    assert calls == []
    assert path.read_bytes() == before
    err = capsys.readouterr().err
    for fragment in ("attachmentOps", "cannot execute", "nothing was opened", "readable"):
        assert fragment in err, err


def test_the_apply_refusal_names_every_row(tmp_path, monkeypatch, capsys):
    path = tmp_path / "move-plan.json"
    _plan([
        _op(primitive_id="label-1", kind="netlabel", action="keep",
            from_at=(100.0, 200.0), to_at=(100.0, 200.0)),
        _op(),
    ]).dump(path)
    monkeypatch.setattr(cli, "_open_cli", lambda args: 1 / 0)
    assert cli._cmd_edit_apply(argparse.Namespace(plan=str(path))) == 5
    err = capsys.readouterr().err
    assert "label-1" in err and "flag-9" in err, err
    assert "2 row(s)" in err, err
