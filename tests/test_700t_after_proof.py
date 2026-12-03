"""700T1: the work order + live planner + move-after proof chain.

700S2 could project a move plan onto a LayoutPlan and review it, but nothing
carried the input there: `edit plan --move` still built a plan with zero
attachment rows and `edit apply` refused every one of them. This batch closes
only the **evidence** gap — the work order may state each attachment's fate and
name an after-input, the live planner loads that input *before* it opens the
bridge, plans the attachments and wires, writes the plan, and then writes a
``<stem>.after.json`` proof built by the repository's own `layout_after_move` +
`review_move_after`.

Nothing here executes anything. `edit apply`'s 700R refusal is untouched and a
valid proof still cannot apply: the after side is a recomputable document, not a
write route. Every positive case is paired with the tamper it must refuse, and
the absence of both new work-order keys leaves the old document byte-for-byte
alone (the frozen literal below is the pre-700T engine output).
"""

from __future__ import annotations

import argparse
import copy
import json

import pytest

from boardwise import cli
from boardwise.engines import agentadjusted as aa
from boardwise.engines import moveblock as mb

from test_053b_readability import HASH, PAGE, _circuit, _presentation
from test_037_moveblock import (
    PAGE as OLD_PAGE,
    PINS as OLD_PINS,
    _FakeBridge,
    _model,
    _move_bridge,
    _stub_bridge,
    _stub_export,
)
from test_700s2_move_after import (
    FLAG_INDICES,
    LABEL_INDICES,
    PIN_TIPS,
    PROFILES,
    WIRE_INDICES,
    _before,
    _keep_plan,
)

PROFILE = next(iter(PROFILES.values()))


# --------------------------------------------------------------------------
# the after-input document, built from the 700S2 divider fixture
# --------------------------------------------------------------------------


def _after_document(*, before=None, circuit=None, **overrides) -> dict:
    payload = {
        "schema": aa.AFTER_INPUT_SCHEMA,
        "beforeLayout": (before or _before()).to_jsonable(),
        "circuit": (circuit or _circuit()).to_jsonable(),
        "presentation": _presentation().to_jsonable(),
        "profiles": [PROFILE.to_jsonable()],
        "wireIndices": dict(WIRE_INDICES),
        "labelIndices": dict(LABEL_INDICES),
        "flagIndices": dict(FLAG_INDICES),
        "pinTips": {
            key: {number: list(point) for number, point in table.items()}
            for key, table in PIN_TIPS.items()
        },
        "pageBox": list(PAGE),
        "keepouts": [],
    }
    payload.update(overrides)
    return payload


def _write(tmp_path, payload, name="after.json"):
    path = tmp_path / name
    if isinstance(payload, bytes):
        path.write_bytes(payload)
    elif isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _plan_with_page(tmp_path, *, page="page-1"):
    before = _before()
    before.target.page_uuid = page
    plan = _keep_plan()
    plan.source.page_uuid = page
    plan_path = tmp_path / "plan.json"
    plan.dump(plan_path)
    return before, plan, plan_path


def _build(tmp_path, *, page="page-1", **overrides):
    before, plan, plan_path = _plan_with_page(tmp_path, page=page)
    document = _after_document(before=before, **overrides)
    proof = aa.build_after_proof(plan, document, plan_path)
    return plan, document, proof, plan_path


def _refused(call, *fragments):
    with pytest.raises((ValueError, mb.MoveRefused)) as caught:
        call()
    message = str(caught.value)
    for fragment in fragments:
        assert fragment in message, message
    return message


# --------------------------------------------------------------------------
# 1. the work order: old bytes frozen, the new pair is explicit
# --------------------------------------------------------------------------

EVIDENCE = {
    "schema": aa.EVIDENCE_SCHEMA,
    "source": "page:P1",
    "pageGroups": [{"instances": [{
        "designator": "R1", "partId": "p-R1", "pageUuid": "page-1", "page": "P1",
    }]}],
}

OLD_ORDER = {
    "delta": {"dx": 150.0, "dy": 0.0},
    "designators": ["R1"],
    "evidenceSchema": "boardwise.v4-presentation-evidence/1",
    "guards": [
        "The live move-block planner must still prove the target is free.",
        "Attached wires are deleted and redrawn orthogonally; the host does not drag them.",
        "The live per-pin net partition must be identical after the move.",
        "Stale plans, changed findings and unreadable postconditions refuse the write.",
    ],
    "instances": [{
        "designator": "R1", "isMirror": False, "page": "P1", "pageUuid": "page-1",
        "partId": "p-R1", "rotation": 0, "symbolTitle": "", "symbolUuid": "",
    }],
    "mode": "agent-adjusted",
    "netlistIdentityProven": False,
    "nextCommand": [
        "boardwise", "edit", "plan", "--move", "--designators", "R1",
        "--dx", "150", "--dy", "0",
    ],
    "openQuestions": [],
    "schema": "boardwise.agent-adjusted-move/1",
    "semanticReason": "Free the lane.",
    "source": "page:P1",
    "status": "proposed",
    "targetFreeProven": False,
}


def test_the_old_order_is_byte_for_byte_the_frozen_document():
    work = aa.propose_agent_adjusted_move(EVIDENCE, ["R1"], 150, 0, "Free the lane.")
    assert work == OLD_ORDER
    assert "attachmentDecisions" not in work and "afterInput" not in work
    assert json.dumps(work, sort_keys=True) == json.dumps(OLD_ORDER, sort_keys=True)


def test_the_order_carries_the_decisions_and_the_after_input_path():
    work = aa.propose_agent_adjusted_move(
        EVIDENCE, ["R1"], 150, 0, "Free the lane.",
        attachment_decisions={"VINFLAG": "move-with-group", "MIDLABEL": "keep"},
        after_input="after-input.json",
    )
    assert work["attachmentDecisions"] == {
        "VINFLAG": "move-with-group", "MIDLABEL": "keep",
    }
    assert work["afterInput"] == "after-input.json"
    # the old fields are otherwise untouched
    assert {key: work[key] for key in OLD_ORDER} == OLD_ORDER


@pytest.mark.parametrize(
    "decisions, after_input, keyword",
    [
        ({}, "after.json", "non-empty"),
        ({"VINFLAG": "keep"}, "", "together"),
        (None, "after.json", "together"),
        ({"VINFLAG": "move"}, "after.json", "only"),
        ({"  ": "keep"}, "after.json", "empty"),
        (["VINFLAG"], "after.json", "non-empty"),
        ({"VINFLAG": "keep"}, "   ", "together"),
        ({"VINFLAG": "keep"}, 5, "non-empty path"),
    ],
)
def test_a_malformed_decision_pair_is_refused_by_the_engine(
        decisions, after_input, keyword):
    with pytest.raises(ValueError) as caught:
        aa.propose_agent_adjusted_move(
            EVIDENCE, ["R1"], 150, 0, "Free the lane.",
            attachment_decisions=decisions, after_input=after_input,
        )
    assert keyword in str(caught.value), str(caught.value)


# --------------------------------------------------------------------------
# 2. after-input/1: the repository's own specs, strictly read
# --------------------------------------------------------------------------


def test_after_input_round_trips_into_the_existing_models(tmp_path):
    path = _write(tmp_path, _after_document())
    parsed = aa.load_after_input(path)
    assert parsed.document == _after_document()
    assert parsed.before.to_jsonable() == _after_document()["beforeLayout"]
    assert parsed.circuit.to_jsonable() == _after_document()["circuit"]
    assert parsed.presentation.to_jsonable() == _after_document()["presentation"]
    assert len(parsed.profiles) == 1
    assert parsed.profiles[0].to_jsonable() == PROFILE.to_jsonable()
    assert parsed.wire_indices == WIRE_INDICES
    assert parsed.pin_tips["R1"]["1"] == (100.0, 450.0)
    assert parsed.page_box == tuple(float(value) for value in PAGE)


@pytest.mark.parametrize(
    "overrides, keyword",
    [
        ({"schema": "boardwise.move-after-input/2"}, "schema"),
        ({}, "missing key"),
        ({"extra": 1}, "unknown key"),
        ({"beforeLayout": {}}, "beforeLayout"),
        ({"circuit": 1}, "circuit"),
        ({"presentation": []}, "presentation"),
        ({"profiles": {}}, "profiles"),
        ({"profiles": [{}]}, "profiles[0]"),
        ({"wireIndices": {"v1": -1}}, "wireIndices"),
        ({"labelIndices": {"MIDLABEL": True}}, "labelIndices"),
        ({"flipIndices": {}}, "unknown key"),
        ({"pinTips": {"R1": {"1": [1]}}}, "pinTips"),
        ({"pageBox": [0, 0, 1000]}, "pageBox"),
        ({"pageBox": [0, 0, 0, 800]}, "pageBox"),
        ({"keepouts": {}}, "keepouts"),
    ],
)
def test_after_input_refuses_what_it_cannot_prove(overrides, keyword):
    payload = _after_document()
    if overrides == {}:
        payload.pop("wireIndices")
    else:
        payload.update(overrides)
    with pytest.raises(ValueError) as caught:
        aa.parse_after_input(payload)
    assert keyword in str(caught.value), str(caught.value)


def test_a_duplicate_profile_is_refused():
    payload = _after_document(profiles=[PROFILE.to_jsonable(), PROFILE.to_jsonable()])
    _refused(lambda: aa.parse_after_input(payload), "repeats symbol")


def test_bad_json_and_a_missing_file_are_named_refusals(tmp_path):
    bad = _write(tmp_path, "{not json", "bad.json")
    _refused(lambda: aa.load_after_input(bad), "is not JSON")
    _refused(lambda: aa.load_after_input(tmp_path / "absent.json"), "cannot be read")


# --------------------------------------------------------------------------
# 3. build/verify: every byte is recomputed, not trusted
# --------------------------------------------------------------------------


def test_build_then_verify_round_trips_the_whole_proof(tmp_path):
    plan, document, proof, plan_path = _build(tmp_path)
    import hashlib

    assert proof["schema"] == aa.AFTER_PROOF_SCHEMA
    assert proof["planSha256"] == hashlib.sha256(plan_path.read_bytes()).hexdigest()
    assert proof["sourceSha256"] == plan.source.input_sha256
    assert proof["input"] == document
    assert proof["afterLayout"]["target"]["pageUuid"] == "page-1"
    assert proof["review"] == {
        "checker": mb.MOVE_AFTER_CHECKER,
        "ok": True,
        "identityDifferences": [],
        "hardViolations": [],
    }
    assert aa.verify_after_proof(plan, proof, plan_path) is None
    # and the proof survives its own JSON round trip
    assert aa.verify_after_proof(
        plan, json.loads(json.dumps(proof)), plan_path
    ) is None


def test_verify_recomputes_the_after_layout_from_the_input(tmp_path):
    plan, _document, proof, plan_path = _build(tmp_path)
    tampered = copy.deepcopy(proof)
    tampered["afterLayout"]["parts"][0]["x"] = 999.0
    _refused(
        lambda: aa.verify_after_proof(plan, tampered, plan_path),
        "afterLayout differs",
    )


def test_verify_recomputes_the_input_itself(tmp_path):
    plan, _document, proof, plan_path = _build(tmp_path)
    tampered = copy.deepcopy(proof)
    # Swap the two canvas ids: the input is still schema-legal, but the plan's
    # rows no longer describe the segments they name.
    tampered["input"]["wireIndices"] = {"v1": 1, "m1": 0}
    _refused(
        lambda: aa.verify_after_proof(plan, tampered, plan_path),
        "stale wire",
    )


def test_a_changed_plan_file_is_refused_by_its_sha(tmp_path):
    plan, _document, proof, plan_path = _build(tmp_path)
    plan_path.write_bytes(plan_path.read_bytes() + b" ")
    _refused(
        lambda: aa.verify_after_proof(plan, proof, plan_path),
        "planSha256",
    )


def test_a_changed_source_sha_is_refused(tmp_path):
    plan, _document, proof, plan_path = _build(tmp_path)
    tampered = copy.deepcopy(proof)
    tampered["sourceSha256"] = "b" * 64
    _refused(
        lambda: aa.verify_after_proof(plan, tampered, plan_path),
        "sourceSha256",
    )


def test_a_changed_review_verdict_is_refused(tmp_path):
    plan, _document, proof, plan_path = _build(tmp_path)
    tampered = copy.deepcopy(proof)
    tampered["review"]["ok"] = False
    _refused(
        lambda: aa.verify_after_proof(plan, tampered, plan_path),
        "review.ok",
    )


def test_an_extra_top_level_key_is_a_named_refusal_not_stop_iteration(tmp_path):
    plan, _document, proof, plan_path = _build(tmp_path)
    tampered = copy.deepcopy(proof)
    tampered["unexpected"] = {"payload": "not part of the proof contract"}
    _refused(
        lambda: aa.verify_after_proof(plan, tampered, plan_path),
        "unexpected differs", "whole JSON",
    )


def test_a_page_uuid_mismatch_is_refused(tmp_path):
    plan, _document, proof, plan_path = _build(tmp_path)
    tampered = copy.deepcopy(proof)
    tampered["input"]["beforeLayout"]["target"]["pageUuid"] = "other-page"
    _refused(
        lambda: aa.verify_after_proof(plan, tampered, plan_path),
        "page",
    )


def test_a_review_that_is_not_ok_still_builds_a_diagnostic_proof(tmp_path):
    # A page box too small for the drawn page is a machine refusal the review
    # can state without inventing a second circuit.
    plan, _document, proof, plan_path = _build(tmp_path, pageBox=[0, 0, 200, 300])
    assert proof["review"]["ok"] is False
    assert proof["review"]["hardViolations"]
    _refused(
        lambda: aa.verify_after_proof(plan, proof, plan_path),
        "recomputed review is not ok",
    )


# --------------------------------------------------------------------------
# 4. the CLI: pre-bridge refusals and one fake live planner
# --------------------------------------------------------------------------


def _order_path(tmp_path, *, decisions, after_path):
    work = aa.propose_agent_adjusted_move(
        EVIDENCE, ["R1"], 150, 0, "Free the lane.",
        attachment_decisions=decisions, after_input=str(after_path),
    )
    return _write(tmp_path, work, "work.json")


def _plan_argv(*, out, json_out, work_order=None):
    argv = [
        "edit", "plan", "--move", "--designators", "R1",
        "--dx", "150", "--dy", "0", "-o", str(out), "--json", str(json_out),
    ]
    if work_order is not None:
        argv.extend(["--work-order", str(work_order)])
    return argv


def _no_bridge(_args):
    raise AssertionError("the plan opened the bridge before judging the order")


@pytest.mark.parametrize(
    "payload, keyword",
    [
        ({"attachmentDecisions": {"VINFLAG": "keep"}}, "together"),
        ({"afterInput": "after.json"}, "together"),
        ({"attachmentDecisions": {}, "afterInput": "after.json"}, "non-empty"),
        ({"attachmentDecisions": {"VINFLAG": "move"}, "afterInput": "after.json"},
         "only"),
        ({"attachmentDecisions": {"VINFLAG": "keep"}, "afterInput": "  "},
         "non-empty path"),
    ],
)
def test_a_bad_after_pair_is_refused_before_the_bridge(
        monkeypatch, tmp_path, capsys, payload, keyword):
    monkeypatch.setattr(cli, "_open_cli", _no_bridge)
    work = aa.propose_agent_adjusted_move(EVIDENCE, ["R1"], 150, 0, "Free the lane.")
    work.update(payload)
    path = _write(tmp_path, work, "work.json")
    out = tmp_path / "plan.json"
    code = cli.main(_plan_argv(out=out, json_out=tmp_path / "r.json", work_order=path))
    err = capsys.readouterr().err
    assert code == 5, err
    assert keyword in err, err
    assert "Traceback" not in err
    assert not out.exists()


def test_decisions_without_a_plan_file_are_refused_before_the_bridge(
        monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "_open_cli", _no_bridge)
    after = _write(tmp_path, _after_document())
    work = _order_path(
        tmp_path, decisions={"VINFLAG": "move-with-group"}, after_path=after,
    )
    code = cli.main(
        ["edit", "plan", "--move", "--designators", "R1", "--dx", "150",
         "--dy", "0", "--work-order", str(work)]
    )
    err = capsys.readouterr().err
    assert code == 5
    assert "needs -o" in err, err


# The live divider page, in the measured `sch.geometry` shape: R1 at (100,400)
# with the VIN stub+flag and the MID stub+label the fixture above projects.
LIVE_PAGE = {
    "components": [
        {"primitiveId": "p-R1",
         "state": {"Designator": "R1", "X": 100.0, "Y": 400.0,
                   "Rotation": 0.0, "ComponentType": "part"}},
        {"primitiveId": "p-R2",
         "state": {"Designator": "R2", "X": 100.0, "Y": 200.0,
                   "Rotation": 0.0, "ComponentType": "part"}},
        {"primitiveId": "VINFLAG",
         "state": {"ComponentType": "netflag", "X": 150.0, "Y": 450.0,
                   "Rotation": 0.0, "Net": "VIN", "Name": "VIN",
                   "Component": {"name": "Power-5V"}}},
        {"primitiveId": "sheet-1",
         "state": {"ComponentType": "sheet", "Designator": "", "X": 0, "Y": 0}},
    ],
    "wires": [
        {"primitiveId": "v1",
         "state": {"Line": [100.0, 450.0, 150.0, 450.0], "Net": "VIN"}},
        {"primitiveId": "m1",
         "state": {"Line": [100.0, 350.0, 100.0, 250.0], "Net": "MID"}},
        {"primitiveId": "g1",
         "state": {"Line": [100.0, 150.0, 100.0, 100.0], "Net": "GND"}},
    ],
    "netlabels": [
        {"primitiveId": "MIDLABEL",
         "state": {"Net": "MID", "X": 100.0, "Y": 250.0}},
    ],
    "bboxes": {"sheet-1": {"minX": 0, "minY": 0, "maxX": 1170, "maxY": 825}},
    "meta": {"available": {"components": True, "wires": True, "bboxes": True}},
}

LIVE_PINS = {
    "p-R1": {"1": (100.0, 450.0), "2": (100.0, 350.0)},
    "p-R2": {"1": (100.0, 250.0), "2": (100.0, 150.0)},
}


def _live_bridge():
    return _FakeBridge(geometry=[LIVE_PAGE], pins=LIVE_PINS, netlists=[{}])


def test_the_fake_live_planner_produces_both_ops_and_a_verifiable_proof(
        monkeypatch, tmp_path, capsys):
    _stub_bridge(monkeypatch, _live_bridge())
    _stub_export(monkeypatch, [
        _model(components=[("R1", ("", "")), ("R2", ("", ""))]),
    ])
    before = _before()
    before.target.page_uuid = "page-1"
    after = _write(tmp_path, _after_document(before=before))
    work = _order_path(
        tmp_path,
        decisions={"VINFLAG": "move-with-group", "MIDLABEL": "keep"},
        after_path=after,
    )
    out, json_out = tmp_path / "plan.json", tmp_path / "result.json"
    code = cli.main(_plan_argv(out=out, json_out=json_out, work_order=work))
    printed = capsys.readouterr()
    assert code == 0, printed.err + printed.out

    from boardwise.core.changeplan import ChangePlan

    plan = ChangePlan.load(out)
    assert {
        op.primitive_id: op.action for op in plan.change.attachment_ops
    } == {"MIDLABEL": "keep", "VINFLAG": "move-with-group"}
    assert plan.change.moves[0].to_at == (250.0, 400.0)
    wires = {op.primitive_id: op for op in plan.change.wire_ops}
    assert [list(point) for point in wires["v1"].points_after] == [
        [250.0, 450.0], [300.0, 450.0],
    ]
    assert [list(point) for point in wires["m1"].points_after] == [
        [250.0, 350.0], [250.0, 250.0], [100.0, 250.0],
    ]

    proof_path = out.with_suffix(".after.json")
    assert proof_path.exists()
    proof = json.loads(proof_path.read_text(encoding="utf-8"))
    assert proof["review"]["ok"] is True
    assert proof["sourceSha256"] == plan.source.input_sha256
    assert aa.verify_after_proof(plan, proof, out) is None
    payload = json.loads(json_out.read_text(encoding="utf-8"))
    assert payload["afterProof"] == str(proof_path)
    assert "after proof written" in printed.out


def test_the_new_path_reports_a_not_ok_review_as_exit_5(
        monkeypatch, tmp_path, capsys):
    _stub_bridge(monkeypatch, _live_bridge())
    _stub_export(monkeypatch, [
        _model(components=[("R1", ("", "")), ("R2", ("", ""))]),
    ])
    before = _before()
    before.target.page_uuid = "page-1"
    after = _write(
        tmp_path, _after_document(before=before, pageBox=[0, 0, 200, 300])
    )
    work = _order_path(
        tmp_path,
        decisions={"VINFLAG": "move-with-group", "MIDLABEL": "keep"},
        after_path=after,
    )
    out = tmp_path / "plan.json"
    code = cli.main(_plan_argv(
        out=out, json_out=tmp_path / "result.json", work_order=work,
    ))
    err = capsys.readouterr().err
    assert code == 5, err
    assert "not ok" in err and "after.json" in err
    proof_path = out.with_suffix(".after.json")
    assert proof_path.exists()
    assert json.loads(proof_path.read_text(encoding="utf-8"))["review"]["ok"] is False
    assert not (tmp_path / "result.json").exists()


def test_without_decisions_the_old_json_and_call_sequence_are_unchanged(
        monkeypatch, tmp_path, capsys):
    # The 037 two-part page: its only wire is internal, so the old `plan_wires`
    # path has no attachment to refuse and the 037 document is produced as-is.
    _stub_bridge(monkeypatch, _move_bridge())
    _stub_export(monkeypatch, [
        _model(components=[("U1", ("", "")), ("U2", ("", ""))]),
    ])
    out, json_out = tmp_path / "plan.json", tmp_path / "result.json"
    code = cli.main([
        "edit", "plan", "--move", "--designators", "U1,U2",
        "--dx", "100", "--dy", "0", "-o", str(out), "--json", str(json_out),
    ])
    assert code == 0, capsys.readouterr().err
    payload = json.loads(json_out.read_text(encoding="utf-8"))
    assert "afterProof" not in payload
    assert set(payload) == {
        "command", "ok", "kind", "designators", "delta", "moves", "wireOps",
        "islands", "baselineFindings", "sha256", "planPath", "plan", "notes",
    }
    assert not out.with_suffix(".after.json").exists()


# --------------------------------------------------------------------------
# 5. apply is still the 700R refusal, proof or no proof
# --------------------------------------------------------------------------


def test_a_plan_with_attachment_ops_and_no_proof_still_refuses_before_the_bridge(
        monkeypatch, tmp_path, capsys):
    from test_700r_attachment_move_contract import _op, _plan

    plan = _plan([_op()])
    path = tmp_path / "move.json"
    plan.dump(path)
    assert not path.with_suffix(".after.json").exists()
    opened = []
    monkeypatch.setattr(cli, "_open_cli", _no_bridge)
    assert cli._cmd_edit_apply(argparse.Namespace(plan=str(path))) == 5
    err = capsys.readouterr().err
    assert "attachmentOps" in err
    assert opened == []


def test_the_700r_guard_is_still_in_the_source():
    """The refusal is one source line group; a valid proof must not remove it."""
    source = __import__("pathlib").Path(cli.__file__).read_text(encoding="utf-8")
    marker = "attachmentOps"
    assert marker in source
    # the guard sits before `_open_cli` in `_cmd_edit_apply`
    apply_at = source.index("def _cmd_edit_apply")
    open_at = source.index("_open_cli(", apply_at)
    assert source.index(marker, apply_at) < open_at
