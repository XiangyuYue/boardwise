"""Offline layout move — the engine half of draw-offline-move (no CLI).

The chain this batch closes starts from four files an agent can actually
produce *without an editor*: a compiled ``LayoutPlan``, the ``CircuitSpec`` and
``PresentationSpec`` it was compiled from, and the measured profile book. It ends
at the documents that already existed: an ``agent-adjusted`` work order, a
``move-block`` ChangePlan and a recomputable after proof.

The assertions here are about **honesty and reuse**, not about a nicer drawing:

* the work order writes the real input kind (``boardwise-layout-plan``), five
  null identities and an explicit coverage gap — never V4 evidence and never a
  fabricated page;
* the ChangePlan's wire rows come from the existing ``plan_wires`` (and
  ``wire_op_from``), its pin tips from ``drawapply.posed_pin_offsets``, its
  netlist from ``readability.derive_netlist``, and its after from
  ``layout_after_move`` + ``review_move_after`` + ``build_after_proof``; this
  file fills none of those in by hand;
* the same geometry and delta produce the same ``WireMove`` rows through the
  adapter as through a hand-built live ``sch.geometry`` — one planner, two
  readers;
* every capability the first version does not have (re-orientation, attachments,
  CBB, a stated board) is refused by name;
* 711A: a declared ``wirePaths`` is read by the same reader the live lane uses
  (minus the after-proof pair, which an offline order builds instead of
  stating), forwarded to the existing ``plan_wires`` and drawn **point for
  point** — no router call, no inserted bend — while the plan still proves
  itself after.

The negative controls are numbered as in ``tasks/draw_offline_move_plan.md`` §4.7
(N1..N6). Each one is a tamper of the *input*, and each must refuse before a plan
file exists.
"""

from __future__ import annotations

import hashlib
import json

import pytest

from boardwise.core.changeplan import ChangePlan
from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.layoutplan import (
    LayoutLabel,
    LayoutPart,
    LayoutPlan,
    LayoutSegment,
    LayoutSource,
    LayoutText,
)
from boardwise.core.presentationspec import PresentationModule, PresentationSpec
from boardwise.engines import agentadjusted as aa
from boardwise.engines import layoutgeometry as lg
from boardwise.engines import moveblock as mb

from test_053b_readability import HASH, PAGE, _resistor_profile
from test_700t_after_proof import EVIDENCE as V1_EVIDENCE
from test_700t_after_proof import OLD_ORDER as V1_ORDER

RESISTOR = "R-VERT"


# --------------------------------------------------------------------------
# one clean fixture: two resistors, both nets fully inside the moved group
# --------------------------------------------------------------------------
#
# The first version plans a *translation of plain parts* and nothing else, so
# the fixture deliberately has no label and no power symbol on any wire the move
# takes off: an attachment is a semantic decision this version refuses, and a
# fixture carrying one would only test the refusal. Both nets (A and B) are
# wires between two group pins, so the group carries its whole electrical world
# with it and the after identity is judged on the same four pins.


def _circuit() -> CircuitSpec:
    return CircuitSpec(
        parts=[
            SpecPart(id="R1", symbol_ref=RESISTOR, value="10k"),
            SpecPart(id="R2", symbol_ref=RESISTOR, value="10k"),
        ],
        nets=[
            SpecNet(id="A", cls="signal", members=["R1.1", "R2.1"]),
            SpecNet(id="B", cls="signal", members=["R1.2", "R2.2"]),
        ],
    )


def _presentation() -> PresentationSpec:
    return PresentationSpec(
        modules=[PresentationModule(id="divider", parts=["R1", "R2"], role="divider")],
        grammar_ref="voltage-divider",
    )


def _before() -> LayoutPlan:
    return LayoutPlan(
        source=LayoutSource(circuit_sha256=HASH, presentation_sha256=HASH),
        parts=[
            LayoutPart(
                part_id="R1", symbol_ref=RESISTOR, symbol_hash=HASH,
                x=100.0, y=400.0, rotation=0.0, reference="R1",
            ),
            LayoutPart(
                part_id="R2", symbol_ref=RESISTOR, symbol_hash=HASH,
                x=300.0, y=400.0, rotation=0.0, reference="R2",
            ),
        ],
        segments=[
            LayoutSegment(net="A", points=[(100.0, 450.0), (300.0, 450.0)]),
            LayoutSegment(net="B", points=[(100.0, 350.0), (300.0, 350.0)]),
        ],
        texts=[
            LayoutText(
                kind="reference", text="R1", part_id="R1",
                x=130.0, y=470.0, bbox=(120.0, 460.0, 140.0, 480.0),
            ),
            LayoutText(
                kind="reference", text="R2", part_id="R2",
                x=330.0, y=470.0, bbox=(320.0, 460.0, 340.0, 480.0),
            ),
        ],
    )


def _write_inputs(
    tmp_path, *, layout=None, profiles=None, page_box=PAGE,
    circuit=None, presentation=None,
) -> aa.LayoutMoveInput:
    """Write the four inputs and load them through the one loader."""
    root = tmp_path
    (layout or _before()).dump(root / "layout.json")
    (root / "circuit.json").write_text(
        json.dumps((circuit or _circuit()).to_jsonable()), encoding="utf-8",
    )
    (root / "presentation.json").write_text(
        json.dumps((presentation or _presentation()).to_jsonable()),
        encoding="utf-8",
    )
    book = profiles if profiles is not None else {"profiles": [_resistor_profile().to_jsonable()]}
    (root / "profiles.json").write_text(json.dumps(book), encoding="utf-8")
    return aa.load_layout_move_input(
        layout=root / "layout.json",
        circuit=root / "circuit.json",
        presentation=root / "presentation.json",
        profiles=root / "profiles.json",
        page_box=page_box,
    )


# A protocol-shaped alias so the helper's return type reads as what it is.


def _work(inputs, names=("R1", "R2"), dx=150, dy=0, reason="Free the lane."):
    return aa.propose_layout_move(inputs, list(names), dx, dy, reason)


def _plan_file(tmp_path):
    return tmp_path / "plan.json"


# --------------------------------------------------------------------------
# a **boundary** fixture (711A): R3 stands still, so R2.2's leg to it is the
# wire this move takes off — the one a declared `wirePaths` may name.
# --------------------------------------------------------------------------

#: The declared run for the boundary leg, after the group has moved by 150 on x.
#: Deliberately not the straight default: a planner that searched would draw
#: (450, 350) → (700, 350), so drawing these five points proves the run came
#: from the order and not from `addcomponent.wire_route`.
_TAIL_PATH = ((450.0, 350.0), (450.0, 300.0), (650.0, 300.0),
              (650.0, 350.0), (700.0, 350.0))


def _tail_circuit() -> CircuitSpec:
    return CircuitSpec(
        parts=[
            SpecPart(id="R1", symbol_ref=RESISTOR, value="10k"),
            SpecPart(id="R2", symbol_ref=RESISTOR, value="10k"),
            SpecPart(id="R3", symbol_ref=RESISTOR, value="10k"),
        ],
        nets=[
            SpecNet(id="A", cls="signal", members=["R1.1", "R2.1"]),
            SpecNet(id="B", cls="signal", members=["R2.2", "R3.1"]),
        ],
    )


def _tail_presentation() -> PresentationSpec:
    return PresentationSpec(
        modules=[
            PresentationModule(id="divider", parts=["R1", "R2"], role="divider"),
            PresentationModule(id="tail", parts=["R3"], role="divider"),
        ],
        grammar_ref="voltage-divider",
    )


def _tail_before() -> LayoutPlan:
    plan = _before()
    plan.parts.append(LayoutPart(
        part_id="R3", symbol_ref=RESISTOR, symbol_hash=HASH,
        x=700.0, y=300.0, rotation=0.0, reference="R3",
    ))
    # B leaves the moved group at R2.2 and lands on the standing R3.1.
    plan.segments[1] = LayoutSegment(
        net="B", points=[(300.0, 350.0), (700.0, 350.0)],
    )
    plan.texts.append(LayoutText(
        kind="reference", text="R3", part_id="R3",
        x=730.0, y=370.0, bbox=(720.0, 360.0, 740.0, 380.0),
    ))
    return plan


def _tail_inputs(tmp_path) -> aa.LayoutMoveInput:
    return _write_inputs(
        tmp_path, layout=_tail_before(),
        circuit=_tail_circuit(), presentation=_tail_presentation(),
    )


def _tail_work(inputs, wire_paths=None):
    work = aa.propose_layout_move(
        inputs, ["R1", "R2"], 150, 0,
        "Free the lane; the R3 leg keeps its far end.",
    )
    if wire_paths is not None:
        work["wirePaths"] = {
            key: [list(point) for point in points]
            for key, points in wire_paths.items()
        }
    return work


#: The declared run for a wire whose far end carries a net label the move keeps.
_KEEP_PATH = ((250.0, 450.0), (250.0, 500.0), (500.0, 500.0), (500.0, 450.0))


def _keep_circuit() -> CircuitSpec:
    return CircuitSpec(
        parts=[SpecPart(id="R1", symbol_ref=RESISTOR, value="10k")],
        nets=[SpecNet(id="X", cls="signal", members=["R1.1"])],
    )


def _keep_presentation() -> PresentationSpec:
    return PresentationSpec(
        modules=[PresentationModule(id="solo", parts=["R1"], role="divider")],
        grammar_ref="voltage-divider",
    )


def _keep_before(*, second_label=False) -> LayoutPlan:
    labels = [
        LayoutLabel(net="X", text="X", x=500.0, y=450.0,
                    bbox=(495.0, 440.0, 515.0, 460.0)),
    ]
    if second_label:
        labels.append(LayoutLabel(
            net="X", text="X2", x=400.0, y=450.0,
            bbox=(395.0, 440.0, 415.0, 460.0),
        ))
    return LayoutPlan(
        source=LayoutSource(circuit_sha256=HASH, presentation_sha256=HASH),
        parts=[LayoutPart(
            part_id="R1", symbol_ref=RESISTOR, symbol_hash=HASH,
            x=100.0, y=400.0, rotation=0.0, reference="R1",
        )],
        segments=[LayoutSegment(net="X", points=[(100.0, 450.0), (500.0, 450.0)])],
        labels=labels,
        texts=[LayoutText(
            kind="reference", text="R1", part_id="R1",
            x=130.0, y=470.0, bbox=(120.0, 460.0, 140.0, 480.0),
        )],
    )


def _keep_inputs(tmp_path, *, second_label=False) -> aa.LayoutMoveInput:
    return _write_inputs(
        tmp_path, layout=_keep_before(second_label=second_label),
        circuit=_keep_circuit(), presentation=_keep_presentation(),
    )


def _keep_work(inputs, *, decisions=None, wire_paths=None):
    work = aa.propose_layout_move(
        inputs, ["R1"], 150, 0, "Free the lane; the label stays where it is.",
    )
    if wire_paths is not None:
        work["wirePaths"] = {
            key: [list(point) for point in points]
            for key, points in wire_paths.items()
        }
    if decisions is not None:
        work["attachmentDecisions"] = dict(decisions)
    return work


# --------------------------------------------------------------------------
# 1. positive: one translation, planned by the existing planner, proved after
# --------------------------------------------------------------------------


def test_the_engine_plans_a_translation_and_proves_its_after(tmp_path):
    inputs = _write_inputs(tmp_path)
    work = _work(inputs)

    # -- the v2 work order tells the truth about what it read -------------
    assert work["schema"] == "boardwise.agent-adjusted-move/2"
    assert work["mode"] == "agent-adjusted"
    assert work["evidenceSchema"] == "boardwise-layout-plan"
    assert work["sourceKind"] == "offline-layout"
    assert work["identity"] == {
        "projectUuid": None, "boardUuid": None, "pageUuid": None,
        "hostVersion": None, "connectorVersion": None,
    }
    assert work["coverage"]["complete"] is False
    assert set(work["coverage"]["missing"]) >= {
        "host-page-identity", "target-free", "netlist-identity",
    }
    assert set(work["inputHashes"]) == {
        "layout", "circuit", "presentation", "profiles", "pageBox",
    }
    assert work["inputHashes"] == inputs.hashes
    assert work["targetFreeProven"] is False
    assert work["netlistIdentityProven"] is False
    assert [item["pageUuid"] for item in work["instances"]] == ["", ""]

    path = _plan_file(tmp_path)
    move = aa.plan_layout_move(inputs, work, path)

    # -- the plan reuses the existing rows and declares its source --------
    plan = move.plan
    assert plan.plan_version == 1
    assert plan.route == "agent-adjusted"
    assert plan.source.input_sha256 == inputs.hashes["layout"]
    assert plan.source.layout_sha256 == inputs.hashes["layout"]
    assert plan.source.mode == "offline-layout"
    assert plan.source.evidence_schema == "boardwise-layout-plan"
    assert plan.source.coverage_complete is False
    assert plan.source.id_kind == "layout-index"
    assert plan.source.project_uuid == "" and plan.source.page_uuid == ""
    assert [row.to_at for row in plan.change.moves] == [(250.0, 400.0), (450.0, 400.0)]
    assert [(op.primitive_id, op.net) for op in plan.change.wire_ops] == [
        ("layout:seg:0", "A"), ("layout:seg:1", "B"),
    ]
    # The rows are the planner's: the offline side did not shift points itself.
    assert [op.points_before for op in plan.change.wire_ops] == [
        [(100.0, 450.0), (300.0, 450.0)],
        [(100.0, 350.0), (300.0, 350.0)],
    ]
    for op in plan.change.wire_ops:
        assert op.points_after[0] == (op.points_before[0][0] + 150.0, op.points_before[0][1])
        assert op.points_after[-1] == (
            op.points_before[-1][0] + 150.0, op.points_before[-1][1],
        )
    assert [(item.pin, item.mates) for item in plan.change.islands] == [
        ("R1.1", ["R2.1"]), ("R1.2", ["R2.2"]),
        ("R2.1", ["R1.1"]), ("R2.2", ["R1.2"]),
    ]

    # -- the after proof recomputes, and the after really moved -----------
    assert move.after_proof["schema"] == aa.AFTER_PROOF_SCHEMA
    assert move.after_proof["review"]["ok"] is True, move.after_proof["review"]
    assert move.after_proof["sourceSha256"] == inputs.hashes["layout"]
    assert aa.verify_after_proof(plan, move.after_proof, path) is None
    assert [(part.part_id, part.x, part.y) for part in move.after.parts] == [
        ("R1", 250.0, 400.0), ("R2", 450.0, 400.0),
    ]
    assert move.after.route == "agent-adjusted"
    assert move.after.evidence.checked is False

    # -- the written file is the plan, and it survives its own reader -----
    raw = path.read_bytes()
    loaded = ChangePlan.load(path)
    assert loaded.source.mode == "offline-layout"
    assert loaded.to_jsonable() == plan.to_jsonable()
    again = tmp_path / "plan2.json"
    loaded.dump(again)
    assert again.read_bytes() == raw


def test_the_page_box_hash_is_the_canonical_text_not_a_path():
    assert aa.page_box_text((0.0, 0.0, 1000.0, 800.0)) == "0,0,1000,800"
    assert aa.page_box_sha256((0.0, 0.0, 1000.0, 800.0)) == hashlib.sha256(
        b"0,0,1000,800"
    ).hexdigest()
    # one rectangle, one spelling: -0.0 and 1e3 are the same page
    assert aa.page_box_text((-0.0, 0, 1e3, 800.0)) == "0,0,1000,800"
    with pytest.raises(ValueError, match="not a positive box"):
        aa.page_box_sha256((0.0, 0.0, 0.0, 800.0))


# --------------------------------------------------------------------------
# 2. negative controls N1..N6 — each refuses before a plan file exists
# --------------------------------------------------------------------------


def test_n1_a_changed_input_hash_is_refused(tmp_path):
    inputs = _write_inputs(tmp_path)
    work = _work(inputs)
    work["inputHashes"] = dict(work["inputHashes"])
    work["inputHashes"]["layout"] = "0" * 64
    path = _plan_file(tmp_path)
    with pytest.raises(ValueError, match=r"inputHashes\.layout"):
        aa.plan_layout_move(inputs, work, path)
    assert not path.exists()


def test_n2_a_fabricated_page_identity_is_refused(tmp_path):
    inputs = _write_inputs(tmp_path)
    work = _work(inputs)
    work["identity"] = dict(work["identity"])
    work["identity"]["pageUuid"] = "test"
    path = _plan_file(tmp_path)
    with pytest.raises(ValueError, match=r"identity\.pageUuid"):
        aa.plan_layout_move(inputs, work, path)
    assert not path.exists()


def test_n3_a_foreign_net_tee_on_group_pins_is_refused(tmp_path):
    before = _before()
    # A foreign net that runs through three group pins in one primitive: the
    # 037 planner's own reading refuses it ("reports 3 group pins on one
    # primitive") because v1 does not guess how a T migrates.
    before.segments.append(
        LayoutSegment(net="X", points=[(100.0, 450.0), (100.0, 350.0), (300.0, 350.0)])
    )
    inputs = _write_inputs(tmp_path, layout=before)
    work = _work(inputs)
    path = _plan_file(tmp_path)
    with pytest.raises(ValueError, match="3 group pins"):
        aa.plan_layout_move(inputs, work, path)
    assert not path.exists()


def test_n4_a_target_under_another_part_is_refused(tmp_path):
    before = _before()
    before.parts.append(LayoutPart(
        part_id="R3", symbol_ref=RESISTOR, symbol_hash=HASH,
        x=250.0, y=400.0, rotation=0.0, reference="R3",
    ))
    inputs = _write_inputs(tmp_path, layout=before)
    work = _work(inputs)
    path = _plan_file(tmp_path)
    with pytest.raises(ValueError, match="is occupied"):
        aa.plan_layout_move(inputs, work, path)
    assert not path.exists()


def test_n5_a_missing_profile_is_refused(tmp_path):
    now = _resistor_profile().to_jsonable()
    now["symbolRef"] = "SOME-OTHER-SYMBOL"
    with pytest.raises(ValueError, match="no profile for symbol"):
        _write_inputs(tmp_path, profiles={"profiles": [now]})


def test_n6_a_changed_planned_before_point_is_refused(tmp_path):
    inputs = _write_inputs(tmp_path)
    move = aa.plan_layout_move(inputs, _work(inputs), _plan_file(tmp_path))
    row = move.plan.change.wire_ops[0]
    points = list(row.points_before)
    # Tamper a **non-first** point on purpose: a check that only compared a
    # prefix would accept this row and deliver a plan about a wire that is not
    # the one on the page (mutation M1 targets exactly this).
    points[-1] = (points[-1][0], points[-1][1] + 1.0)
    row.points_before = points
    with pytest.raises(mb.MoveRefused, match="stale wire points"):
        aa.build_after_proof(move.plan, move.after_input, _plan_file(tmp_path))


def test_a_not_ok_after_review_is_never_returned_as_success(tmp_path):
    # A page box too small for the drawn page is a machine refusal the review
    # can state without inventing a second circuit.
    inputs = _write_inputs(tmp_path, page_box=(0.0, 0.0, 200.0, 300.0))
    path = _plan_file(tmp_path)
    with pytest.raises(ValueError, match="after review is not ok"):
        aa.plan_layout_move(inputs, _work(inputs), path)


# --------------------------------------------------------------------------
# 3. the two consumers are equivalent: one planner, two geometry readers
# --------------------------------------------------------------------------


def _live_geometry() -> dict:
    """The same page in the measured ``sch.geometry`` shape, with host ids."""
    return {
        "components": [
            {"primitiveId": "p-R1", "state": {
                "ComponentType": "part", "Designator": "R1",
                "X": 100.0, "Y": 400.0, "Rotation": 0.0}},
            {"primitiveId": "p-R2", "state": {
                "ComponentType": "part", "Designator": "R2",
                "X": 300.0, "Y": 400.0, "Rotation": 0.0}},
        ],
        "wires": [
            {"primitiveId": "v0", "state": {"Net": "A", "Line": [100.0, 450.0, 300.0, 450.0]}},
            {"primitiveId": "v1", "state": {"Net": "B", "Line": [100.0, 350.0, 300.0, 350.0]}},
        ],
        "netlabels": [],
        "bboxes": {},
    }


def test_the_offline_and_live_consumers_plan_the_same_wires(tmp_path):
    inputs = _write_inputs(tmp_path)
    pins = lg.pin_points(inputs.layout, inputs.profiles)

    offline_geometry = lg.geometry(inputs.layout)
    offline_group = mb.resolve_group(offline_geometry, ["R1", "R2"], pins)
    offline_wires = mb.plan_wires(offline_geometry, offline_group, pins, 150, 0)
    mb.check_target_free(offline_geometry, offline_group, 150, 0, wire_ops=offline_wires)

    live_geometry = _live_geometry()
    live_group = mb.resolve_group(live_geometry, ["R1", "R2"], pins)
    live_wires = mb.plan_wires(live_geometry, live_group, pins, 150, 0)
    mb.check_target_free(live_geometry, live_group, 150, 0, wire_ops=live_wires)

    def rows(wires):
        return [
            (wire.net, wire.points_before, wire.points_after, wire.why)
            for wire in wires
        ]

    assert rows(offline_wires) == rows(live_wires)
    # Only the ids differ, and the offline ones say what they are.
    assert {wire.primitive_id for wire in offline_wires} == {"layout:seg:0", "layout:seg:1"}
    assert {wire.primitive_id for wire in live_wires} == {"v0", "v1"}
    assert lg.segment_index("layout:seg:1") == 1
    assert lg.segment_index("v1") is None


# --------------------------------------------------------------------------
# 4. what the first version refuses by name
# --------------------------------------------------------------------------


def test_an_attachment_on_an_affected_wire_is_refused(tmp_path):
    before = _before()
    before.labels.append(LayoutLabel(
        net="A", text="A", x=300.0, y=450.0, bbox=(300.0, 445.0, 315.0, 455.0),
    ))
    inputs = _write_inputs(tmp_path, layout=before)
    path = _plan_file(tmp_path)
    with pytest.raises(ValueError, match="non-group attachment"):
        aa.plan_layout_move(inputs, _work(inputs), path)
    assert not path.exists()


@pytest.mark.parametrize("key, value, fragment", [
    ("toRotation", 90.0, "later batch"),
    ("recompileWithLocks", [], "later batch"),
])
def test_a_capability_the_first_version_does_not_have_is_refused(
        tmp_path, key, value, fragment):
    inputs = _write_inputs(tmp_path)
    work = _work(inputs)
    work[key] = value
    with pytest.raises(ValueError, match=fragment):
        aa.plan_layout_move(inputs, work, _plan_file(tmp_path))


def test_a_work_order_that_names_a_board_is_refused(tmp_path):
    inputs = _write_inputs(tmp_path)
    work = _work(inputs)
    work["boardUuid"] = "a-real-board"
    with pytest.raises(ValueError, match="board scope"):
        aa.plan_layout_move(inputs, work, _plan_file(tmp_path))


def test_a_cbb_parameter_is_refused(tmp_path):
    import dataclasses

    inputs = _write_inputs(tmp_path)
    cbb = CircuitSpec(
        parts=[
            SpecPart(id="R1", symbol_ref=RESISTOR, value="10k", params={"cbb": "divider"}),
            SpecPart(id="R2", symbol_ref=RESISTOR, value="10k"),
        ],
        nets=[
            SpecNet(id="A", cls="signal", members=["R1.1", "R2.1"]),
            SpecNet(id="B", cls="signal", members=["R1.2", "R2.2"]),
        ],
    )
    with pytest.raises(ValueError, match="CBB"):
        _work(dataclasses.replace(inputs, circuit=cbb))


# --------------------------------------------------------------------------
# 4b. 711A: a declared wirePaths is drawn point for point, not searched
# --------------------------------------------------------------------------


def test_a_declared_wire_path_is_drawn_point_for_point_without_the_router(
        tmp_path, monkeypatch):
    inputs = _tail_inputs(tmp_path)
    work = _tail_work(inputs, {"layout:seg:1": _TAIL_PATH})
    # An offline order's after-input is built by the planner, so neither half
    # of the live pair is stated — and the reader accepts the path without it.
    assert "attachmentDecisions" not in work and "afterInput" not in work
    assert aa.wire_paths_of(work) == {"layout:seg:1": _TAIL_PATH}

    searched: list[tuple[tuple[float, float], ...]] = []
    original = mb.addcomponent.wire_route

    def recording(start, end, **kwargs):
        searched.append((tuple(start), tuple(end)))
        return original(start, end, **kwargs)

    monkeypatch.setattr(mb.addcomponent, "wire_route", recording)
    path = _plan_file(tmp_path)
    move = aa.plan_layout_move(inputs, work, path)

    rows = {op.primitive_id: op for op in move.plan.change.wire_ops}
    tail = rows["layout:seg:1"]
    assert tail.points_before == [(300.0, 350.0), (700.0, 350.0)]
    assert tail.points_after == [tuple(point) for point in _TAIL_PATH]
    declared_row = next(
        item for item in move.wire_moves if item.primitive_id == "layout:seg:1"
    )
    assert "declared wirePaths" in declared_row.why
    # One wire was declared and is drawn as declared; the internal one was
    # searched in the same pass — so the router was neither called for the
    # declared leg nor skipped for the rest.
    assert any(start == (250.0, 450.0) for start, _ in searched)
    assert not any(start == (450.0, 350.0) for start, _ in searched)

    # The after side is recomputed from the plan, and it lands on R3.1.
    assert move.after_proof["review"]["ok"] is True, move.after_proof["review"]
    assert aa.verify_after_proof(move.plan, move.after_proof, path) is None
    after_segments = {segment.net: tuple(segment.points) for segment in move.after.segments}
    assert after_segments["B"] == _TAIL_PATH
    assert [(part.part_id, part.x, part.y) for part in move.after.parts] == [
        ("R1", 250.0, 400.0), ("R2", 450.0, 400.0), ("R3", 700.0, 300.0),
    ]


def test_a_live_order_still_needs_the_pair_for_a_declared_path():
    live_order = {
        "schema": aa.SCHEMA,
        "delta": {"dx": 150.0, "dy": 0.0},
        "designators": ["R1", "R2"],
        "wirePaths": {"v1": [[0.0, 0.0], [0.0, 10.0]]},
    }
    with pytest.raises(ValueError, match="attachmentDecisions"):
        aa.wire_paths_of(live_order)


def test_a_v2_offline_order_that_spells_the_after_pair_is_refused(tmp_path):
    inputs = _tail_inputs(tmp_path)
    work = _tail_work(inputs, {"layout:seg:1": _TAIL_PATH})
    work["afterInput"] = "after.json"
    path = _plan_file(tmp_path)
    with pytest.raises(ValueError, match="afterInput"):
        aa.plan_layout_move(inputs, work, path)
    assert not path.exists()
    work.pop("afterInput")
    work["attachmentTargets"] = {"L": [0.0, 0.0]}
    with pytest.raises(ValueError, match="attachmentTargets"):
        aa.plan_layout_move(inputs, work, path)
    assert not path.exists()


@pytest.mark.parametrize("paths, fragment", [
    ({"layout:seg:1": [(450.0, 350.0), (500.0, 500.0)]}, "diagonal"),
    ({}, "non-empty object"),
    ({"layout:seg:1": [(450.0, 350.0), (450.0, 350.0)]}, "repeats the point"),
    ({"layout:seg:1": [(450.0, 350.0)]}, "at least 2"),
    ({"layout:seg:1": [(450.0, 350.0), (450.0, float("inf"))]}, "finite"),
    ({"layout:seg:1": [(450.0, 350.0), (450.0, 300.0), (450.0, 350.0)]},
     "twice"),
    ({"layout:seg:9": [(450.0, 350.0), (700.0, 350.0)]}, "not touched"),
    ({"layout:seg:0": [(250.0, 450.0), (450.0, 450.0)]}, "not internal wires"),
])
def test_a_declared_path_the_planner_cannot_honour_is_refused(
        tmp_path, paths, fragment):
    inputs = _tail_inputs(tmp_path)
    work = _tail_work(inputs)
    work["wirePaths"] = {
        key: [list(point) for point in points] for key, points in paths.items()
    }
    path = _plan_file(tmp_path)
    with pytest.raises(ValueError, match=fragment):
        aa.plan_layout_move(inputs, work, path)
    assert not path.exists()


def test_a_declared_path_must_start_on_the_moved_pin(tmp_path):
    inputs = _tail_inputs(tmp_path)
    wrong = ((400.0, 350.0), (400.0, 300.0), (700.0, 300.0), (700.0, 350.0))
    work = _tail_work(inputs, {"layout:seg:1": wrong})
    path = _plan_file(tmp_path)
    with pytest.raises(ValueError, match="starts at"):
        aa.plan_layout_move(inputs, work, path)
    assert not path.exists()


# --------------------------------------------------------------------------
# 4c. 711A (2): the agent's own attachment fates, re-derived by plan_attachments
# --------------------------------------------------------------------------


def test_a_keep_attachment_rides_the_declared_path_and_proves_its_after(tmp_path):
    inputs = _keep_inputs(tmp_path)
    work = _keep_work(
        inputs,
        wire_paths={"layout:seg:0": _KEEP_PATH},
        decisions={"layout:label:0": "keep"},
    )
    # The decision table is the agent's semantic statement; the after-input is
    # still not this order's to state.
    assert "afterInput" not in work
    assert aa.offline_attachment_decisions_of(work) == {"layout:label:0": "keep"}

    path = _plan_file(tmp_path)
    move = aa.plan_layout_move(inputs, work, path)

    rows = {op.primitive_id: op for op in move.plan.change.wire_ops}
    assert rows["layout:seg:0"].points_before == [(100.0, 450.0), (500.0, 450.0)]
    assert rows["layout:seg:0"].points_after == [
        tuple(point) for point in _KEEP_PATH
    ]
    row = next(
        item for item in move.wire_moves if item.primitive_id == "layout:seg:0"
    )
    assert "declared wirePaths" in row.why
    assert "keeps" in row.why

    # The after proof recomputes and the label is still where it was.
    assert move.after_proof["review"]["ok"] is True, move.after_proof["review"]
    assert aa.verify_after_proof(move.plan, move.after_proof, path) is None
    labels = {label.text: (label.x, label.y) for label in move.after.labels}
    assert labels["X"] == (500.0, 450.0)


def test_a_decision_table_without_wire_paths_is_refused(tmp_path):
    inputs = _keep_inputs(tmp_path)
    work = _keep_work(inputs, decisions={"layout:label:0": "keep"})
    path = _plan_file(tmp_path)
    with pytest.raises(ValueError, match="wirePaths"):
        aa.plan_layout_move(inputs, work, path)
    assert not path.exists()


def test_a_move_to_decision_is_not_part_of_the_offline_order(tmp_path):
    inputs = _keep_inputs(tmp_path)
    work = _keep_work(
        inputs, wire_paths={"layout:seg:0": _KEEP_PATH},
        decisions={"layout:label:0": "move-to"},
    )
    path = _plan_file(tmp_path)
    with pytest.raises(ValueError, match="move-to"):
        aa.plan_layout_move(inputs, work, path)
    assert not path.exists()


@pytest.mark.parametrize("decisions, fragment", [
    ({"layout:label:7": "keep"}, "no decision for"),
    ({"layout:label:0": "carry"}, "this build reads"),
    ({}, "non-empty object"),
])
def test_a_decision_table_the_planner_cannot_honour_is_refused(
        tmp_path, decisions, fragment):
    inputs = _keep_inputs(tmp_path)
    work = _keep_work(
        inputs, wire_paths={"layout:seg:0": _KEEP_PATH}, decisions=decisions,
    )
    path = _plan_file(tmp_path)
    with pytest.raises(ValueError, match=fragment):
        aa.plan_layout_move(inputs, work, path)
    assert not path.exists()


def test_an_attachment_left_out_of_the_table_is_refused(tmp_path):
    inputs = _keep_inputs(tmp_path, second_label=True)
    work = _keep_work(
        inputs, wire_paths={"layout:seg:0": _KEEP_PATH},
        decisions={"layout:label:0": "keep"},
    )
    path = _plan_file(tmp_path)
    with pytest.raises(ValueError, match="no attachment op accounts"):
        aa.plan_layout_move(inputs, work, path)
    assert not path.exists()


# --------------------------------------------------------------------------
# 5. the v1 documents are frozen
# --------------------------------------------------------------------------


def test_the_v1_work_order_is_byte_for_byte_the_frozen_document():
    work = aa.propose_agent_adjusted_move(
        V1_EVIDENCE, ["R1"], 150, 0, "Free the lane.",
    )
    assert work == V1_ORDER
    assert json.dumps(work, sort_keys=True) == json.dumps(V1_ORDER, sort_keys=True)
    assert not (set(work) & {
        "sourceKind", "inputHashes", "identity", "coverage",
    })


def test_a_host_measured_plan_dumps_without_the_offline_keys(tmp_path):
    from test_700s2_move_after import _keep_plan

    plan = _keep_plan()
    plan.source.input_sha256 = "a" * 64
    # A live planner fills the canvas ids; 700S2's builder rows carry none, and
    # this test is about the *source* block, not about the ids.
    plan.change.moves[0].primitive_id = "p-R1"
    for op in plan.change.wire_ops:
        op.primitive_id = {"VIN": "v1", "MID": "m1"}[op.net]
    for op in plan.change.attachment_ops:
        op.wire_id = {"VIN": "v1", "MID": "m1"}.get(op.net, op.wire_id)
    from boardwise.core.changeplan import PlanIsland

    plan.change.islands = [
        PlanIsland(pin=f"R1.{number}", mates=[]) for number in ("1", "2")
    ]
    first = tmp_path / "old.json"
    plan.dump(first)
    raw = first.read_bytes()
    document = json.loads(raw)
    assert set(document["source"]) == {
        "inputSha256", "projectUuid", "pageUuid", "hostVersion", "connectorVersion",
    }
    again = tmp_path / "old2.json"
    ChangePlan.load(first).dump(again)
    assert again.read_bytes() == raw

# ==========================================================================
# 9. the command surface: both commands, the one planner, no bridge
# ==========================================================================
#
# The engine half above proves the chain. These tests are about the **command**
# half of the same contract: `draw move-propose --layout` must write the v2 order
# and `edit plan --move --layout` must plan it — both without a daemon — while
# `edit apply` refuses an offline plan by name. Every refusal here is asserted on
# its message, because an exit code alone would let a mutation move the refusal
# somewhere else and still look green.

import argparse
from pathlib import Path

from boardwise import cli


def _box_text() -> str:
    return ",".join(f"{float(value):g}" for value in PAGE)


def _propose_argv(root, out, *extra) -> list[str]:
    return [
        "draw", "move-propose",
        "--layout", str(root / "layout.json"),
        "--circuit", str(root / "circuit.json"),
        "--presentation", str(root / "presentation.json"),
        "--profiles", str(root / "profiles.json"),
        "--page-box", _box_text(),
        "--designators", "R1,R2", "--dx", "150", "--dy", "0",
        "--reason", "Free the lane.",
        "-o", str(out),
        *extra,
    ]


def _plan_argv(root, work, out, *extra, json_out=None) -> list[str]:
    argv = [
        "edit", "plan", "--move",
        "--layout", str(root / "layout.json"),
        "--work-order", str(work),
        "--circuit", str(root / "circuit.json"),
        "--presentation", str(root / "presentation.json"),
        "--profiles", str(root / "profiles.json"),
        "--page-box", _box_text(),
        "-o", str(out),
        *extra,
    ]
    if json_out is not None:
        argv += ["--json", str(json_out)]
    return argv


def _proposed(tmp_path) -> tuple[aa.LayoutMoveInput, object, object]:
    """Write the four inputs, propose the order through the CLI, return the files."""
    inputs = _write_inputs(tmp_path)
    work_path = tmp_path / "work.json"
    code = cli.main(_propose_argv(tmp_path, work_path))
    assert code == 0, "the CLI could not propose from a layout it can read"
    return inputs, work_path, tmp_path / "plan.json"


def test_the_cli_writes_the_v2_order_from_a_layout(tmp_path, capsys):
    _proposed_dir = tmp_path / "run"
    _proposed_dir.mkdir()
    inputs = _write_inputs(_proposed_dir)
    out = tmp_path / "work.json"
    assert cli.main(_propose_argv(_proposed_dir, out)) == 0
    work = json.loads(out.read_text(encoding="utf-8"))
    assert work["schema"] == "boardwise.agent-adjusted-move/2"
    assert work["evidenceSchema"] == "boardwise-layout-plan"
    assert work["sourceKind"] == "offline-layout"
    assert work["source"] == str(_proposed_dir / "layout.json")
    assert work["inputHashes"] == inputs.hashes
    assert work["identity"] == {
        "projectUuid": None, "boardUuid": None, "pageUuid": None,
        "hostVersion": None, "connectorVersion": None,
    }
    assert work["coverage"]["complete"] is False
    # The order names the command that consumes it, with the same argv.
    assert work["nextCommand"][:5] == [
        "boardwise", "edit", "plan", "--move", "--layout",
    ]
    assert str(out) in work["nextCommand"]
    assert "agent-adjusted proposal from the layout" in capsys.readouterr().err


def test_move_propose_requires_exactly_one_source():
    for argv in (
        ["draw", "move-propose", "--designators", "R1", "--dx", "5", "--dy", "0",
         "--reason", "x"],
        ["draw", "move-propose", "--evidence", "e.json", "--layout", "l.json",
         "--designators", "R1", "--dx", "5", "--dy", "0", "--reason", "x"],
    ):
        with pytest.raises(SystemExit) as caught:
            cli.main(argv)
        assert caught.value.code == 2


def test_move_propose_layout_refuses_a_missing_bound_input(tmp_path, capsys):
    _write_inputs(tmp_path)
    argv = [item for item in _propose_argv(tmp_path, tmp_path / "w.json")
            if item not in ("--profiles", str(tmp_path / "profiles.json"))]
    assert cli.main(argv) == 2
    assert "--profiles" in capsys.readouterr().err


def test_the_cli_plans_offline_and_writes_the_bound_after_proof(tmp_path, capsys):
    inputs, work_path, plan_path = _proposed(tmp_path)
    report = tmp_path / "r.json"
    code = cli.main(_plan_argv(tmp_path, work_path, plan_path, json_out=report))
    assert code == 0, capsys.readouterr().err

    plan = ChangePlan.load(plan_path)
    assert plan.change.kind == "move-block"
    assert plan.route == "agent-adjusted"
    assert plan.source.mode == "offline-layout"
    assert plan.source.evidence_schema == "boardwise-layout-plan"
    assert plan.source.id_kind == "layout-index"
    assert plan.source.input_sha256 == inputs.hashes["layout"]
    assert {item.designator for item in plan.change.moves} == {"R1", "R2"}

    proof_path = plan_path.with_suffix(".after.json")
    proof = json.loads(proof_path.read_text(encoding="utf-8"))
    digest = hashlib.sha256(plan_path.read_bytes()).hexdigest()
    assert proof["planSha256"] == digest
    assert proof["review"]["ok"] is True
    # The CLI re-verifies the artifact it wrote; the engine's own check is not
    # the only reader of the file on disk.
    aa.verify_after_proof(plan, proof, plan_path)

    payload = json.loads(report.read_text(encoding="utf-8"))
    assert payload["ok"] is True
    assert payload["route"] == "agent-adjusted"
    assert payload["afterProof"] == str(proof_path)
    assert payload["planSha256"] == digest
    assert payload["source"]["mode"] == "offline-layout"
    assert payload["coverage"]["complete"] is False


def test_plan_offline_needs_the_work_order(tmp_path, capsys):
    _write_inputs(tmp_path)
    argv = [item for item in _plan_argv(tmp_path, "unused.json", tmp_path / "p.json")
            if item not in ("--work-order", "unused.json")]
    assert cli.main(argv) == 5
    err = capsys.readouterr().err
    assert "--work-order" in err
    assert not (tmp_path / "p.json").exists()


def test_plan_offline_refuses_a_v1_order(tmp_path, capsys):
    inputs, work_path, plan_path = _proposed(tmp_path)
    # The v1 order is the *same documented shape* with the old schema stamp: the
    # reader must refuse the version, not quietly accept the v2 keys beside it.
    v1 = json.loads(work_path.read_text(encoding="utf-8"))
    v1["schema"] = "boardwise.agent-adjusted-move/1"
    work_path.write_text(json.dumps(v1), encoding="utf-8")
    assert cli.main(_plan_argv(tmp_path, work_path, plan_path)) == 5
    err = capsys.readouterr().err
    assert "boardwise.agent-adjusted-move/1" in err
    assert not plan_path.exists()


def test_plan_offline_refuses_an_order_written_for_other_bytes(tmp_path, capsys):
    inputs, work_path, plan_path = _proposed(tmp_path)
    # Rewrite the layout after the order was proposed: same paths, other bytes.
    changed = _before()
    changed.parts[0].x = 105.0
    changed.dump(tmp_path / "layout.json")
    assert cli.main(_plan_argv(tmp_path, work_path, plan_path)) == 5
    err = capsys.readouterr().err
    assert "inputHashes.layout" in err
    assert not plan_path.exists()


def test_plan_offline_refuses_a_delta_stated_twice(tmp_path, capsys):
    _write_inputs(tmp_path)
    work_path = tmp_path / "work.json"
    work_path.write_text(json.dumps(V1_ORDER), encoding="utf-8")
    argv = _plan_argv(tmp_path, work_path, tmp_path / "p.json") + ["--dx", "5"]
    assert cli.main(argv) == 5
    assert "second planner" in capsys.readouterr().err


def test_plan_offline_needs_an_out_path_for_the_proof(tmp_path, capsys):
    _write_inputs(tmp_path)
    work_path = tmp_path / "work.json"
    work_path.write_text(json.dumps(V1_ORDER), encoding="utf-8")
    argv = [item for item in _plan_argv(tmp_path, work_path, tmp_path / "p.json")
            if item not in ("-o", str(tmp_path / "p.json"))]
    assert cli.main(argv) == 5
    assert ".after.json" in capsys.readouterr().err


def test_plan_offline_is_judged_before_the_bridge():
    """The offline branch is dispatched at the top, before `_open_cli`."""
    source = Path(cli.__file__).read_text(encoding="utf-8")
    plan_at = source.index("def _cmd_edit_plan_move(")
    dispatch_at = source.index("_cmd_edit_plan_move_offline(args)", plan_at)
    open_at = source.index("_open_cli(", plan_at)
    assert dispatch_at < open_at


# --------------------------------------------------------------------------
# 10. `edit apply` refuses an offline plan by three source anchors, plus the
#     structural `layout:` ids that survive deleting all three
# --------------------------------------------------------------------------
#
# Each key alone must be enough: the contract's rule is that deleting `mode` is
# not the way around the refusal, so the gate is an OR of three statements, and
# these tests pin each one separately. All of them must refuse **before**
# `_open_cli`, which is asserted by making that door record and raise.
#
# Deleting all three is not the way around it either: every id the offline
# projection invents starts with `layout:`, and a plan whose moves keep such an
# id is still a layout plan. That is the structural half of the gate.


def _offline_plan(tmp_path) -> Path:
    inputs, work_path, plan_path = _proposed(tmp_path)
    assert cli.main(_plan_argv(tmp_path, work_path, plan_path)) == 0
    return plan_path


def _strip_offline_keys(plan_path: Path, *keys: str) -> Path:
    document = json.loads(plan_path.read_text(encoding="utf-8"))
    for key in keys:
        del document["source"][key]
    plan_path.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    return plan_path


def _no_bridge(args):
    raise AssertionError("the offline gate must refuse before _open_cli")


def test_apply_refuses_an_offline_plan_with_its_proof_present(
        tmp_path, capsys, monkeypatch):
    plan_path = _offline_plan(tmp_path)
    assert plan_path.with_suffix(".after.json").exists()
    monkeypatch.setattr(cli, "_open_cli", _no_bridge)
    assert cli._cmd_edit_apply(argparse.Namespace(plan=str(plan_path))) == 5
    err = capsys.readouterr().err
    assert "source.mode=offline-layout" in err
    assert "readable, not executable" in err


def test_apply_still_refuses_when_mode_was_removed(tmp_path, capsys, monkeypatch):
    plan_path = _offline_plan(tmp_path)
    _strip_offline_keys(plan_path, "mode")
    monkeypatch.setattr(cli, "_open_cli", _no_bridge)
    assert cli._cmd_edit_apply(argparse.Namespace(plan=str(plan_path))) == 5
    err = capsys.readouterr().err
    assert "source.idKind=layout-index" in err
    assert "source.mode=" not in err


def test_apply_still_refuses_when_mode_and_id_kind_were_removed(
        tmp_path, capsys, monkeypatch):
    plan_path = _offline_plan(tmp_path)
    _strip_offline_keys(plan_path, "mode", "idKind")
    monkeypatch.setattr(cli, "_open_cli", _no_bridge)
    assert cli._cmd_edit_apply(argparse.Namespace(plan=str(plan_path))) == 5
    err = capsys.readouterr().err
    assert "source.evidenceSchema=boardwise-layout-plan" in err
    assert "source.mode=" not in err and "source.idKind=" not in err


def _strip_all_source_keys_and_wire_ops(plan_path: Path) -> Path:
    """The audit's threat shape: no source key, no wireOp, legal designators."""
    document = json.loads(plan_path.read_text(encoding="utf-8"))
    for key in ("mode", "idKind", "evidenceSchema"):
        del document["source"][key]
    assert document["change"]["moves"], "the fixture must plan at least one part move"
    document["change"]["wireOps"] = []
    document["change"].pop("attachmentOps", None)
    plan_path.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    return plan_path


def test_apply_still_refuses_when_all_three_source_keys_were_removed(
        tmp_path, capsys, monkeypatch):
    """All three keys gone + no wireOp is still refused, by the structural id.

    This is the shape the audit found would otherwise reach `_open_cli`: a
    translation whose designators and poses happen to match the live page. The
    move row's `layout:part:` id is the offline fact that cannot be deleted
    without making the plan name no target at all.
    """
    plan_path = _strip_all_source_keys_and_wire_ops(_offline_plan(tmp_path))
    monkeypatch.setattr(cli, "_open_cli", _no_bridge)
    assert cli._cmd_edit_apply(argparse.Namespace(plan=str(plan_path))) == 5
    err = capsys.readouterr().err
    assert "change.moves[0].primitive_id=layout:part:" in err
    assert "source.mode=" not in err and "source.idKind=" not in err
    assert "source.evidenceSchema=" not in err
    assert "readable, not executable" in err


def test_apply_refuses_a_layout_label_id_in_a_wire_op(
        tmp_path, capsys, monkeypatch):
    """A label/flag layout id is never an execution target either."""
    plan_path = _offline_plan(tmp_path)
    document = json.loads(plan_path.read_text(encoding="utf-8"))
    assert document["change"]["wireOps"], "the fixture must plan one redraw"
    document["change"]["wireOps"][0]["primitiveId"] = "layout:label:0"
    document["change"].pop("attachmentOps", None)
    plan_path.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    monkeypatch.setattr(cli, "_open_cli", _no_bridge)
    assert cli._cmd_edit_apply(argparse.Namespace(plan=str(plan_path))) == 5
    err = capsys.readouterr().err
    assert "change.wire_ops[0].primitive_id=layout:label:0" in err
    assert "readable, not executable" in err


def test_the_structural_gate_reads_four_prefixes_and_no_free_text():
    """All four prefixes are structural; a reason/value is never scanned."""
    from types import SimpleNamespace as NS

    def pose(**fields):
        return NS(**fields)

    offline = NS(
        source=NS(mode="", id_kind="", evidence_schema=""),
        change=NS(
            moves=[pose(primitive_id="layout:part:R1", designator="R1")],
            wire_ops=[pose(primitive_id="layout:seg:0", net="A")],
            attachment_ops=[
                pose(primitive_id="layout:label:1", wire_id="layout:seg:0"),
            ],
            draw_wires=[pose(primitive_id="layout:flag:2")],
            draw_flags=[],
            target=None,
            attachment=None,
        ),
    )
    statements = cli._offline_plan_statement(offline)
    for text in (
        "change.moves[0].primitive_id=layout:part:R1",
        "change.wire_ops[0].primitive_id=layout:seg:0",
        "change.attachment_ops[0].primitive_id=layout:label:1",
        "change.attachment_ops[0].wire_id=layout:seg:0",
        "change.draw_wires[0].primitive_id=layout:flag:2",
    ):
        assert text in statements, text

    prose = NS(
        source=NS(mode="", id_kind="", evidence_schema=""),
        change=NS(
            moves=[pose(primitive_id="gge1a2b", designator="layout:part:R1",
                        value="layout:part:R1")],
            wire_ops=[], attachment_ops=[], draw_wires=[], draw_flags=[],
            target=None, attachment=None,
        ),
    )
    assert cli._offline_plan_statement(prose) == ""


def test_a_host_plan_with_ordinary_ids_is_not_refused(tmp_path, monkeypatch):
    """The structural gate must not touch a plan whose ids are host ids."""
    plan_path = _strip_all_source_keys_and_wire_ops(_offline_plan(tmp_path))
    document = json.loads(plan_path.read_text(encoding="utf-8"))
    for row in document["change"]["moves"]:
        row["primitiveId"] = "gge1a2b"
    plan_path.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    reached = []

    def _record(args):
        reached.append(args.plan)
        raise RuntimeError("bridge reached")

    monkeypatch.setattr(cli, "_open_cli", _record)
    with pytest.raises(RuntimeError):
        cli._cmd_edit_apply(argparse.Namespace(plan=str(plan_path)))
    assert reached == [str(plan_path)]


def test_the_offline_gate_sits_before_the_proof_gate_in_the_source():
    source = Path(cli.__file__).read_text(encoding="utf-8")
    apply_at = source.index("def _cmd_edit_apply")
    gate_at = source.index("_offline_plan_statement(plan)", apply_at)
    open_at = source.index("_open_cli(", apply_at)
    assert gate_at < open_at
