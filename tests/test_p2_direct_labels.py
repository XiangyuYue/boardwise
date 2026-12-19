"""P2b — offline direct-pin net labels: declared, re-derived, tamper-proof.

A label that sits **directly on one pin tip** has no wire a
``PlanAttachmentOp.wireId`` could name.  These tests pin the new, explicit
offline statement (``directLabelDecisions`` -> plan precondition + digest) and
the projection that follows it:

* no declaration -> the old ``direct pin attachment without wire`` refusal;
* ``move-with-group`` -> anchor and box follow the pin by the group delta;
* ``keep`` -> the label stays at its point and gets one explicit straight,
  orthogonal, same-net wire to the moved pin (a diagonal delta is refused);
* every binding field is re-derived from before + circuit + profiles + the
  plan, so a changed after-input row, before label, profile tip or plan digest
  is refused; a forged ``pinTips`` cannot hide an undeclared direct label;
* the existing ``review_move_after`` remains the full judge.
"""
from __future__ import annotations

import copy
import json

import pytest

from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.layoutplan import (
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
from boardwise.engines import directlabels
from boardwise.engines import layoutgeometry as lg
from boardwise.engines import moveblock as mb

from test_053b_readability import HASH, PAGE, _resistor_profile

RESISTOR = "R-VERT"
LABEL = "layout:label:0"
MOVE = "move-with-group"
NOTE = directlabels.NOTE_PREFIX


# --------------------------------------------------------------------------
# a one-part page whose only label sits directly on R1.1, with no wire at all
# --------------------------------------------------------------------------


def _solo_circuit() -> CircuitSpec:
    return CircuitSpec(
        parts=[SpecPart(id="R1", symbol_ref=RESISTOR, value="10k")],
        nets=[SpecNet(id="X", cls="signal", members=["R1.1"])],
    )


def _solo_presentation() -> PresentationSpec:
    return PresentationSpec(
        modules=[PresentationModule(id="solo", parts=["R1"], role="divider")],
        grammar_ref="voltage-divider",
    )


def _solo_before(*, anchor=None, net="X", part_id="R1") -> LayoutPlan:
    plan = LayoutPlan(
        source=LayoutSource(circuit_sha256=HASH, presentation_sha256=HASH),
        parts=[LayoutPart(
            part_id="R1", symbol_ref=RESISTOR, symbol_hash=HASH,
            x=100.0, y=400.0, rotation=0.0, reference="R1",
        )],
        texts=[LayoutText(
            kind="reference", text="R1", part_id="R1",
            x=130.0, y=470.0, bbox=(120.0, 460.0, 140.0, 480.0),
        )],
    )
    tip = lg.pin_points(plan, [_resistor_profile()])["R1"]["1"]
    x, y = anchor if anchor is not None else tip
    plan.labels = [LayoutLabel(
        net=net, text=net, x=float(x), y=float(y),
        bbox=(float(x) - 5.0, float(y) - 10.0, float(x) + 15.0, float(y) + 10.0),
        part_id=part_id,
    )]
    return plan


def _write_inputs(
    tmp_path, *, layout=None, circuit=None, presentation=None,
) -> aa.LayoutMoveInput:
    (layout or _solo_before()).dump(tmp_path / "layout.json")
    (tmp_path / "circuit.json").write_text(
        json.dumps((circuit or _solo_circuit()).to_jsonable()), encoding="utf-8",
    )
    (tmp_path / "presentation.json").write_text(
        json.dumps((presentation or _solo_presentation()).to_jsonable()),
        encoding="utf-8",
    )
    (tmp_path / "profiles.json").write_text(
        json.dumps({"profiles": [_resistor_profile().to_jsonable()]}),
        encoding="utf-8",
    )
    return aa.load_layout_move_input(
        layout=tmp_path / "layout.json",
        circuit=tmp_path / "circuit.json",
        presentation=tmp_path / "presentation.json",
        profiles=tmp_path / "profiles.json",
        page_box=PAGE,
    )


def _work(inputs, action=MOVE, *, decisions="default"):
    chosen = {LABEL: action} if decisions == "default" else decisions
    return aa.propose_layout_move(
        inputs, ["R1"], 150.0, 0.0,
        "Free the lane; the direct pin label is explicitly placed.",
        direct_label_decisions=chosen,
    )


def _plan(tmp_path, inputs, action=MOVE):
    return aa.plan_layout_move(
        inputs, _work(inputs, action), tmp_path / "plan.json",
    )


def _note(plan):
    notes = [line for line in plan.preconditions if line.startswith(NOTE)]
    assert len(notes) == 1
    return json.loads(notes[0][len(NOTE):])


# --------------------------------------------------------------------------
# positives
# --------------------------------------------------------------------------


def test_move_with_group_moves_anchor_and_box_and_binds_the_decision(tmp_path):
    inputs = _write_inputs(tmp_path)
    work = _work(inputs)
    assert work["directLabelDecisions"] == {LABEL: MOVE}
    assert "wirePaths" not in work          # independent of wirePaths
    assert "attachmentDecisions" not in work

    result = _plan(tmp_path, inputs)
    assert result.after_proof["review"]["ok"] is True
    label = result.after.labels[0]
    assert (label.x, label.y) == (250.0, 450.0)
    assert tuple(label.bbox) == (245.0, 440.0, 265.0, 460.0)
    assert result.after.segments == []
    assert result.after_input["directLabels"] == result.after_proof["input"]["directLabels"]
    row = result.after_input["directLabels"][0]
    assert row == {
        "id": LABEL, "partId": "R1", "pin": "1", "tip": [100.0, 450.0],
        "net": "X", "text": "X", "rotation": 0.0,
        "anchor": [100.0, 450.0], "bbox": [95.0, 440.0, 115.0, 460.0],
        "action": MOVE, "target": [250.0, 450.0],
    }
    payload = _note(result.plan)
    assert payload["decisions"] == {LABEL: MOVE}
    assert payload["bindingDigest"] == directlabels.binding_digest(
        result.after_input["directLabels"]
    )
    aa.verify_after_proof(result.plan, result.after_proof, tmp_path / "plan.json")


def test_keep_stays_at_the_old_pin_point_with_one_straight_same_net_wire(tmp_path):
    inputs = _write_inputs(tmp_path)
    result = _plan(tmp_path, inputs, "keep")
    assert result.after_proof["review"]["ok"] is True
    label = result.after.labels[0]
    assert (label.x, label.y) == (100.0, 450.0)
    assert tuple(label.bbox) == (95.0, 440.0, 115.0, 460.0)
    assert len(result.after.segments) == 1
    assert result.after.segments[0].net == "X"
    assert result.after.segments[0].points == [(100.0, 450.0), (250.0, 450.0)]
    row = result.after_input["directLabels"][0]
    assert row["action"] == "keep"
    assert row["target"] == [100.0, 450.0]
    aa.verify_after_proof(result.plan, result.after_proof, tmp_path / "plan.json")


def test_without_a_declaration_the_direct_label_is_still_refused(tmp_path):
    inputs = _write_inputs(tmp_path)
    work = aa.propose_layout_move(inputs, ["R1"], 150.0, 0.0, "Free the lane.")
    assert "directLabelDecisions" not in work
    with pytest.raises(ValueError, match="direct pin attachment without wire"):
        aa.plan_layout_move(inputs, work, tmp_path / "plan.json")
    assert not (tmp_path / "plan.json").exists()


# --------------------------------------------------------------------------
# shape / physical negatives
# --------------------------------------------------------------------------


def _refused(tmp_path, *, layout=None, decisions=None, dx=150.0, dy=0.0, needle=""):
    inputs = _write_inputs(tmp_path, layout=layout)
    chosen = {LABEL: MOVE} if decisions is None else decisions
    work = aa.propose_layout_move(
        inputs, ["R1"], dx, dy, "Refusal control.",
        direct_label_decisions=chosen,
    )
    with pytest.raises(ValueError, match=needle):
        aa.plan_layout_move(inputs, work, tmp_path / "plan.json")
    assert not (tmp_path / "plan.json").exists()


def test_a_label_that_is_not_on_a_pin_tip_is_refused(tmp_path):
    _refused(
        tmp_path, layout=_solo_before(anchor=(100.0, 460.0)),
        needle="not on any profile pin tip",
    )


def test_a_label_on_a_wire_is_not_a_direct_attachment(tmp_path):
    layout = _solo_before()
    layout.segments = [LayoutSegment(net="X", points=[(100.0, 450.0), (400.0, 450.0)])]
    _refused(
        tmp_path, layout=layout,
        needle="not a wire-free direct pin attachment",
    )


def test_a_conflicting_net_name_is_refused(tmp_path):
    _refused(tmp_path, layout=_solo_before(net="Y"), needle="conflicting net")


def test_a_wrong_owner_is_refused(tmp_path):
    _refused(tmp_path, layout=_solo_before(part_id="R2"), needle="wrong ownership")


def test_a_second_label_on_the_same_pin_is_a_duplicate_attachment(tmp_path):
    layout = _solo_before()
    layout.labels.append(LayoutLabel(
        net="X", text="X2", x=100.0, y=450.0,
        bbox=(95.0, 440.0, 115.0, 460.0),
    ))
    _refused(tmp_path, layout=layout, needle="duplicate attachments on one pin")


def test_a_power_symbol_on_the_same_pin_is_a_duplicate_attachment(tmp_path):
    layout = _solo_before()
    layout.power_symbols.append(LayoutPowerSymbol(
        symbol_ref="GND", symbol_hash=HASH, net="X", x=100.0, y=450.0,
    ))
    _refused(tmp_path, layout=layout, needle="duplicate attachment is refused")


def test_a_keep_with_a_diagonal_delta_never_guesses_a_bend(tmp_path):
    _refused(tmp_path, decisions={LABEL: "keep"}, dx=150.0, dy=50.0, needle="diagonal")


def _two_part_page(*, same_origin=False) -> tuple[LayoutPlan, CircuitSpec, PresentationSpec]:
    circuit = CircuitSpec(
        parts=[
            SpecPart(id="R1", symbol_ref=RESISTOR, value="10k"),
            SpecPart(id="R2", symbol_ref=RESISTOR, value="10k"),
        ],
        nets=[SpecNet(id="X", cls="signal", members=["R1.1", "R2.1"])],
    )
    presentation = PresentationSpec(
        modules=[PresentationModule(id="pair", parts=["R1", "R2"], role="divider")],
        grammar_ref="voltage-divider",
    )
    plan = LayoutPlan(
        source=LayoutSource(circuit_sha256=HASH, presentation_sha256=HASH),
        parts=[
            LayoutPart(
                part_id="R1", symbol_ref=RESISTOR, symbol_hash=HASH,
                x=100.0, y=400.0, reference="R1",
            ),
            LayoutPart(
                part_id="R2", symbol_ref=RESISTOR, symbol_hash=HASH,
                x=100.0 if same_origin else 500.0, y=400.0, reference="R2",
            ),
        ],
    )
    tips = lg.pin_points(plan, [_resistor_profile()])
    for index, name in enumerate(("R1", "R2")):
        x, y = tips[name]["1"]
        plan.labels.append(LayoutLabel(
            net="X", text="X", x=float(x), y=float(y),
            bbox=(float(x) - 5.0, float(y) - 10.0, float(x) + 15.0, float(y) + 10.0),
            part_id=name,
        ))
    return plan, circuit, presentation


def test_two_coincident_pin_tips_are_an_ambiguity_and_refuse(tmp_path):
    layout, circuit, presentation = _two_part_page(same_origin=True)
    inputs = _write_inputs(tmp_path, layout=layout, circuit=circuit, presentation=presentation)
    work = aa.propose_layout_move(
        inputs, ["R1", "R2"], 150.0, 0.0, "Ambiguous direct pin.",
        direct_label_decisions={LABEL: MOVE, "layout:label:1": MOVE},
    )
    with pytest.raises(ValueError, match="lies on 2 pin tips"):
        aa.plan_layout_move(inputs, work, tmp_path / "plan.json")


def test_a_decision_for_a_fixed_part_pin_is_refused(tmp_path):
    layout, circuit, presentation = _two_part_page()
    inputs = _write_inputs(tmp_path, layout=layout, circuit=circuit, presentation=presentation)
    work = aa.propose_layout_move(
        inputs, ["R1"], 150.0, 0.0, "Move only R1.",
        direct_label_decisions={LABEL: MOVE, "layout:label:1": MOVE},
    )
    with pytest.raises(ValueError, match="not a pin of the moved group"):
        aa.plan_layout_move(inputs, work, tmp_path / "plan.json")


def test_a_duplicate_decision_in_the_attachment_table_is_refused(tmp_path):
    inputs = _write_inputs(tmp_path)
    work = _work(inputs)
    work["attachmentDecisions"] = {LABEL: MOVE}
    work["wirePaths"] = {"layout:seg:0": [[250.0, 450.0], [250.0, 500.0]]}
    with pytest.raises(ValueError, match="both directLabelDecisions and attachmentDecisions"):
        aa.plan_layout_move(inputs, work, tmp_path / "plan.json")


@pytest.mark.parametrize("action", ["move-to", "", "follow"])
def test_an_action_outside_the_closed_vocabulary_is_refused(tmp_path, action):
    inputs = _write_inputs(tmp_path)
    with pytest.raises(ValueError):
        aa.propose_layout_move(
            inputs, ["R1"], 150.0, 0.0, "Bad action.",
            direct_label_decisions={LABEL: action},
        )


@pytest.mark.parametrize("key", ["layout:label:-1", "layout:label:00", "label:0", " "])
def test_a_non_canonical_label_key_is_refused(tmp_path, key):
    inputs = _write_inputs(tmp_path)
    with pytest.raises(ValueError):
        aa.propose_layout_move(
            inputs, ["R1"], 150.0, 0.0, "Bad key.",
            direct_label_decisions={key: MOVE},
        )


# --------------------------------------------------------------------------
# tampering: carried rows, before/profiles, plan declaration, forged proof
# --------------------------------------------------------------------------


AFTER_INPUT_TAMPERS = [
    ("text", "Y"), ("partId", "R2"), ("pin", "2"), ("tip", [0.0, 0.0]),
    ("net", "Y"), ("rotation", 90.0), ("anchor", [101.0, 450.0]),
    ("bbox", [0.0, 0.0, 1.0, 1.0]), ("action", "keep"),
    ("target", [100.0, 450.0]), ("id", "layout:label:1"),
]


@pytest.mark.parametrize("field,value", AFTER_INPUT_TAMPERS)
def test_a_changed_after_input_binding_is_refused(tmp_path, field, value):
    inputs = _write_inputs(tmp_path)
    result = _plan(tmp_path, inputs)
    forged = copy.deepcopy(result.after_proof["input"])
    forged["directLabels"][0][field] = value
    with pytest.raises(ValueError, match="directLabels differ|direct labels:"):
        aa.build_after_proof(result.plan, forged, tmp_path / "plan.json")


BEFORE_LABEL_TAMPERS = [
    ("text", "Y"), ("rotation", 90.0), ("bbox", [0.0, 0.0, 1.0, 1.0]),
    ("x", 101.0), ("net", "Y"), ("partId", "R2"),
]


@pytest.mark.parametrize("field,value", BEFORE_LABEL_TAMPERS)
def test_a_changed_before_label_breaks_the_plan_digest(tmp_path, field, value):
    inputs = _write_inputs(tmp_path)
    result = _plan(tmp_path, inputs)
    forged = copy.deepcopy(result.after_proof["input"])
    forged["beforeLayout"]["labels"][0][field] = value
    with pytest.raises(ValueError, match="direct labels:|after-input"):
        aa.build_after_proof(result.plan, forged, tmp_path / "plan.json")


def test_a_changed_profile_pin_tip_is_refused_not_read_from_pin_tips(tmp_path):
    inputs = _write_inputs(tmp_path)
    result = _plan(tmp_path, inputs)
    forged = copy.deepcopy(result.after_proof["input"])
    forged["profiles"][0]["pins"][0]["tip"][1] = 60.0
    with pytest.raises(ValueError, match="not on any profile pin tip"):
        aa.build_after_proof(result.plan, forged, tmp_path / "plan.json")


def _rewrite_note(plan, mutate):
    changed = copy.deepcopy(plan)
    for index, line in enumerate(changed.preconditions):
        if line.startswith(NOTE):
            payload = json.loads(line[len(NOTE):])
            mutate(payload)
            changed.preconditions[index] = NOTE + json.dumps(
                payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
            )
            break
    else:  # pragma: no cover - the fixture always states it
        raise AssertionError("no direct-label precondition")
    return changed


@pytest.mark.parametrize("change", ["decision", "digest", "schema"])
def test_a_changed_plan_declaration_is_refused(tmp_path, change):
    inputs = _write_inputs(tmp_path)
    result = _plan(tmp_path, inputs)
    if change == "decision":
        mutate = lambda p: p["decisions"].__setitem__(LABEL, "keep")
    elif change == "digest":
        mutate = lambda p: p.__setitem__("bindingDigest", "0" * 64)
    else:
        mutate = lambda p: p.__setitem__("schema", "forged")
    changed = _rewrite_note(result.plan, mutate)
    changed_path = tmp_path / "changed-plan.json"
    changed.dump(changed_path)
    with pytest.raises(ValueError, match="direct labels:|after-input"):
        aa.build_after_proof(changed, result.after_proof["input"], changed_path)


def test_a_forged_proof_after_layout_is_refused(tmp_path):
    inputs = _write_inputs(tmp_path)
    result = _plan(tmp_path, inputs)
    forged = copy.deepcopy(result.after_proof)
    forged["afterLayout"]["labels"][0]["x"] = 100.0
    with pytest.raises(ValueError, match="differs from the recomputed"):
        aa.verify_after_proof(result.plan, forged, tmp_path / "plan.json")


def test_a_forged_verdict_alone_is_not_trusted(tmp_path):
    inputs = _write_inputs(tmp_path)
    result = _plan(tmp_path, inputs)
    forged = copy.deepcopy(result.after_proof)
    forged["review"]["ok"] = True
    forged["afterLayout"]["labels"][0]["y"] = 0.0
    with pytest.raises(ValueError, match="differs from the recomputed"):
        aa.verify_after_proof(result.plan, forged, tmp_path / "plan.json")


def test_a_forged_pin_tips_cannot_hide_an_undeclared_direct_label(tmp_path):
    inputs = _write_inputs(tmp_path)
    result = _plan(tmp_path, inputs)
    no_note = copy.deepcopy(result.plan)
    no_note.preconditions = [
        line for line in no_note.preconditions if not line.startswith(NOTE)
    ]
    with pytest.raises(mb.MoveRefused, match="direct pin attachment without wire"):
        mb.layout_after_move(
            inputs.layout, no_note,
            wire_indices={}, label_indices={}, flag_indices={},
            pin_tips={"R1": {"1": (999.0, 999.0), "2": (888.0, 888.0)}},
            profiles=inputs.profiles, circuit=inputs.circuit,
        )


def test_forged_pin_tips_do_not_change_the_projection(tmp_path):
    inputs = _write_inputs(tmp_path)
    result = _plan(tmp_path, inputs)
    forged = copy.deepcopy(result.after_proof["input"])
    forged["pinTips"]["R1"] = {"1": [999.0, 999.0], "2": [888.0, 888.0]}
    rebuilt = aa.build_after_proof(result.plan, forged, tmp_path / "plan.json")
    assert rebuilt["review"]["ok"] is True
    after = LayoutPlan.from_dict(rebuilt["afterLayout"])
    assert (after.labels[0].x, after.labels[0].y) == (250.0, 450.0)


# --------------------------------------------------------------------------
# P2b review — an empty, stripped, wrongly owned or forged binding is no proof
# --------------------------------------------------------------------------


def test_initial_label_text_must_equal_the_circuit_pin_net(tmp_path):
    layout = _solo_before()
    layout.labels[0].text = "GND"
    _refused(tmp_path, layout=layout, needle="conflicting text")


def test_initial_label_net_is_not_stripped_before_comparing():
    layout = _solo_before()
    layout.labels[0].net = " X "
    with pytest.raises(directlabels.DirectLabelRefused, match="conflicting net"):
        directlabels.derive(
            layout, _solo_circuit(), [_resistor_profile()], {0: MOVE}, 150.0, 0.0,
        )


def test_initial_label_text_is_not_stripped_before_comparing():
    layout = _solo_before()
    layout.labels[0].text = "X "
    with pytest.raises(directlabels.DirectLabelRefused, match="conflicting text"):
        directlabels.derive(
            layout, _solo_circuit(), [_resistor_profile()], {0: MOVE}, 150.0, 0.0,
        )


def test_initial_label_without_an_owner_is_refused(tmp_path):
    _refused(tmp_path, layout=_solo_before(part_id=""), needle="wrong ownership")


def test_initial_label_owner_must_be_the_part_id_not_its_reference(tmp_path):
    layout = _solo_before()
    layout.parts[0].part_id = "e100"
    layout.labels[0].part_id = "R1"
    _refused(tmp_path, layout=layout, needle="wrong ownership")


def test_after_proof_refuses_missing_or_empty_carried_direct_labels(tmp_path):
    inputs = _write_inputs(tmp_path)
    result = _plan(tmp_path, inputs)
    missing = copy.deepcopy(result.after_proof["input"])
    del missing["directLabels"]
    empty = copy.deepcopy(result.after_proof["input"])
    empty["directLabels"] = []
    for forged in (missing, empty):
        with pytest.raises(ValueError, match="directLabels"):
            aa.build_after_proof(result.plan, forged, tmp_path / "plan.json")


def test_after_proof_refuses_a_missing_before_label_part_id(tmp_path):
    inputs = _write_inputs(tmp_path)
    result = _plan(tmp_path, inputs)
    forged = copy.deepcopy(result.after_proof["input"])
    del forged["beforeLayout"]["labels"][0]["partId"]
    with pytest.raises(ValueError, match="direct labels:|after-input"):
        aa.build_after_proof(result.plan, forged, tmp_path / "plan.json")


def test_after_proof_refuses_a_bool_where_the_binding_has_a_number(tmp_path):
    inputs = _write_inputs(tmp_path)
    result = _plan(tmp_path, inputs)
    forged = copy.deepcopy(result.after_proof["input"])
    forged["directLabels"][0]["rotation"] = False
    with pytest.raises(ValueError, match="directLabels differ|direct labels:"):
        aa.build_after_proof(result.plan, forged, tmp_path / "plan.json")


@pytest.mark.parametrize(
    ("field", "value"),
    [("mode", "live"), ("mode", ""), ("id_kind", "host-primitive-id"), ("id_kind", "")],
)
def test_a_direct_label_declaration_needs_an_offline_layout_source(
    tmp_path, field, value,
):
    inputs = _write_inputs(tmp_path)
    result = _plan(tmp_path, inputs)
    forged = copy.deepcopy(result.plan)
    setattr(forged.source, field, value)
    forged_path = tmp_path / "forged-source-plan.json"
    forged.dump(forged_path)
    with pytest.raises(ValueError, match="offline-layout|layout-index|direct labels:"):
        aa.build_after_proof(forged, result.after_proof["input"], forged_path)


@pytest.mark.parametrize("tail", ["\uff11", "\u0661", "\u00b2"])
def test_a_non_ascii_digit_label_index_is_refused(tail):
    with pytest.raises(directlabels.DirectLabelRefused, match="canonical label index"):
        directlabels.label_index(directlabels.LABEL_PREFIX + tail)


def test_a_non_ascii_index_in_a_work_order_is_refused(tmp_path):
    inputs = _write_inputs(tmp_path)
    with pytest.raises(ValueError, match="canonical label index"):
        aa.propose_layout_move(
            inputs, ["R1"], 150.0, 0.0, "Non-ASCII key.",
            direct_label_decisions={directlabels.LABEL_PREFIX + "\uff11": MOVE},
        )
