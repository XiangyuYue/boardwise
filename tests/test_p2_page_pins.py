"""P2a: the offline move planner hands the whole page's pin table to moveblock.

``plan_layout_move`` reads a compiled ``LayoutPlan`` and must prove a
``move-with-group`` attachment stub carries no other part's pin. That proof
needs the pin tips of **every ordinary part on the page**, not only the moved
group: ``layoutgeometry.pin_points`` already returns that table. These tests
pin the three places that table has to reach — the decision planner, the
paths-only planner, and the wire planner's own re-derivation — plus the
refusal when a fixed part's row is missing or empty.
"""

from __future__ import annotations

import pytest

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

from test_053b_readability import HASH, PAGE
from test_offline_move_plan import (
    _KEEP_PATH,
    _TAIL_PATH,
    _keep_inputs,
    _keep_work,
    _plan_file,
    _tail_inputs,
    _tail_work,
    _write_inputs,
)

#: The declared run for R1.2's boundary leg to the standing R3.1. It is not a
#: translated stub; the label stub is the other wire and is carried by its row.
_PAGE_PATH = (
    (250.0, 350.0), (250.0, 200.0), (800.0, 200.0), (800.0, 350.0), (700.0, 350.0),
)


def _page_before():
    """R1 moves with its labelled stub; R3 stands still elsewhere on the page."""
    return LayoutPlan(
        source=LayoutSource(circuit_sha256=HASH, presentation_sha256=HASH),
        parts=[
            LayoutPart(
                part_id="R1", symbol_ref="R-VERT", symbol_hash=HASH,
                x=100.0, y=400.0, rotation=0.0, reference="R1",
            ),
            LayoutPart(
                part_id="R3", symbol_ref="R-VERT", symbol_hash=HASH,
                x=700.0, y=300.0, rotation=0.0, reference="R3",
            ),
        ],
        segments=[
            LayoutSegment(net="X", points=[(100.0, 450.0), (500.0, 450.0)]),
            LayoutSegment(net="W", points=[(100.0, 350.0), (700.0, 350.0)]),
        ],
        labels=[LayoutLabel(
            net="X", text="X", x=500.0, y=450.0,
            bbox=(495.0, 440.0, 515.0, 460.0),
        )],
        texts=[
            LayoutText(
                kind="reference", text="R1", part_id="R1",
                x=130.0, y=470.0, bbox=(120.0, 460.0, 140.0, 480.0),
            ),
            LayoutText(
                kind="reference", text="R3", part_id="R3",
                x=730.0, y=370.0, bbox=(720.0, 360.0, 740.0, 380.0),
            ),
        ],
    )


def _page_circuit():
    return CircuitSpec(
        parts=[
            SpecPart(id="R1", symbol_ref="R-VERT", value="10k"),
            SpecPart(id="R3", symbol_ref="R-VERT", value="10k"),
        ],
        nets=[
            SpecNet(id="X", cls="signal", members=["R1.1"]),
            SpecNet(id="W", cls="signal", members=["R1.2", "R3.1"]),
        ],
    )


def _page_presentation():
    return PresentationSpec(
        modules=[
            PresentationModule(id="solo", parts=["R1"], role="divider"),
            PresentationModule(id="fixed", parts=["R3"], role="divider"),
        ],
        grammar_ref="voltage-divider",
    )


def _page_inputs(tmp_path):
    return _write_inputs(
        tmp_path, layout=_page_before(), circuit=_page_circuit(),
        presentation=_page_presentation(), page_box=PAGE,
    )


def _page_work(inputs, *, decisions=None):
    work = aa.propose_layout_move(
        inputs, ["R1"], 150, 0,
        "Free the lane; the label travels with the straight stub.",
    )
    # An offline order can state a decision only beside declared wirePaths; the
    # stub wire is translated by its row, the other boundary wire is declared.
    work["wirePaths"] = {"layout:seg:1": [list(point) for point in _PAGE_PATH]}
    if decisions is not None:
        work["attachmentDecisions"] = dict(decisions)
    return work


def test_a_move_with_group_attachment_plans_with_the_whole_page_pins(tmp_path):
    inputs = _page_inputs(tmp_path)
    work = _page_work(inputs, decisions={"layout:label:0": "move-with-group"})
    path = _plan_file(tmp_path)

    move = aa.plan_layout_move(inputs, work, path)

    assert path.is_file()
    attachment_ops = move.plan.change.attachment_ops
    assert [(op.primitive_id, op.wire_id, op.action) for op in attachment_ops] == [
        ("layout:label:0", "layout:seg:0", "move-with-group"),
    ]
    assert attachment_ops[0].from_at == (500.0, 450.0)
    assert attachment_ops[0].to_at == (650.0, 450.0)
    wire_ops = {op.primitive_id: op for op in move.plan.change.wire_ops}
    assert wire_ops["layout:seg:0"].points_after == [(250.0, 450.0), (650.0, 450.0)]
    assert wire_ops["layout:seg:1"].points_after == [
        tuple(point) for point in _PAGE_PATH
    ]

    # The moved-only after contract is unchanged: R3's pin table helped prove
    # the stub, but it is neither in pinTips nor moved in the after layout.
    assert set(move.after_input["pinTips"]) == {"R1"}
    parts = {part.reference: (part.x, part.y) for part in move.after.parts}
    assert parts == {"R1": (250.0, 400.0), "R3": (700.0, 300.0)}
    assert [(label.text, label.x, label.y) for label in move.after.labels] == [
        ("X", 650.0, 450.0),
    ]
    assert move.after_proof["review"]["ok"] is True, move.after_proof["review"]
    assert aa.verify_after_proof(move.plan, move.after_proof, path) is None


def test_a_paths_only_order_with_a_fixed_part_still_plans(tmp_path, monkeypatch):
    inputs = _tail_inputs(tmp_path)
    work = _tail_work(inputs, {"layout:seg:1": _TAIL_PATH})
    assert "attachmentDecisions" not in work
    path = _plan_file(tmp_path)
    # An empty decision table has no stub on which to exercise the other-pin
    # guard. Observe both invocations without replacing the real planner.
    planner = aa.moveblock.plan_attachments
    calls = []

    def observe(*args, **kwargs):
        calls.append(kwargs.get("page_pins"))
        return planner(*args, **kwargs)

    monkeypatch.setattr(aa.moveblock, "plan_attachments", observe)

    move = aa.plan_layout_move(inputs, work, path)

    full = aa.layoutgeometry.pin_points(inputs.layout, inputs.profiles)
    assert calls and all(row == full for row in calls)
    assert tuple(move.after.segments[1].points) == _TAIL_PATH
    assert move.after_proof["review"]["ok"] is True, move.after_proof["review"]
    assert aa.verify_after_proof(move.plan, move.after_proof, path) is None
    parts = {part.reference: (part.x, part.y) for part in move.after.parts}
    assert parts == {"R1": (250.0, 400.0), "R2": (450.0, 400.0), "R3": (700.0, 300.0)}
    assert "R3" not in move.after_input["pinTips"]


def test_a_fixed_tip_inside_the_carried_stub_refuses_the_move(tmp_path, monkeypatch):
    inputs = _page_inputs(tmp_path)
    work = _page_work(inputs, decisions={"layout:label:0": "move-with-group"})
    tips = aa.layoutgeometry.pin_points(inputs.layout, inputs.profiles)
    tips["R3"]["2"] = (300.0, 450.0)  # interior of R1's X stub, not its endpoint
    monkeypatch.setattr(aa.layoutgeometry, "pin_points", lambda *_: tips)
    path = _plan_file(tmp_path)
    with pytest.raises(ValueError, match=r"other things on it: .*pin R3\.2"):
        aa.plan_layout_move(inputs, work, path)
    assert not path.exists()


def test_a_keep_decision_still_rides_its_declared_path(tmp_path):
    inputs = _keep_inputs(tmp_path)
    work = _keep_work(
        inputs,
        wire_paths={"layout:seg:0": _KEEP_PATH},
        decisions={"layout:label:0": "keep"},
    )
    path = _plan_file(tmp_path)

    move = aa.plan_layout_move(inputs, work, path)

    assert [(op.primitive_id, op.action) for op in move.plan.change.attachment_ops] == [
        ("layout:label:0", "keep"),
    ]
    assert [(label.text, label.x, label.y) for label in move.after.labels] == [
        ("X", 500.0, 450.0),
    ]
    assert move.after_proof["review"]["ok"] is True, move.after_proof["review"]
    assert aa.verify_after_proof(move.plan, move.after_proof, path) is None


def _incomplete_page_pins(monkeypatch, *, empty=False):
    """A page pin source that loses the standing part's row (or empties it)."""
    real = aa.layoutgeometry.pin_points

    def partial(plan, profiles):
        table = real(plan, profiles)
        if empty:
            table["R3"] = {}
        else:
            table.pop("R3", None)
        return table

    monkeypatch.setattr(aa.layoutgeometry, "pin_points", partial)


@pytest.mark.parametrize("empty", [False, True], ids=["missing-fixed-part", "empty-row"])
def test_an_incomplete_page_pin_table_is_refused_before_a_plan_exists(
        tmp_path, monkeypatch, empty):
    inputs = _page_inputs(tmp_path)
    work = _page_work(inputs, decisions={"layout:label:0": "move-with-group"})
    _incomplete_page_pins(monkeypatch, empty=empty)
    path = _plan_file(tmp_path)

    with pytest.raises(ValueError, match="page_pins is missing the pin data of R3"):
        aa.plan_layout_move(inputs, work, path)
    assert not path.exists()


@pytest.mark.parametrize("order", ["attachment", "paths", "plain"])
@pytest.mark.parametrize("loss", ["row", "pin", "invalid-tip"])
def test_fixed_part_evidence_is_required_even_without_a_stub(
        tmp_path, monkeypatch, order, loss):
    if order == "attachment":
        inputs = _page_inputs(tmp_path)
        work = _page_work(inputs, decisions={"layout:label:0": "move-with-group"})
    else:
        inputs = _tail_inputs(tmp_path)
        work = _tail_work(inputs, {"layout:seg:1": _TAIL_PATH} if order == "paths" else None)
    tips = aa.layoutgeometry.pin_points(inputs.layout, inputs.profiles)
    # R3.2 is not on any net. Counting connected pins alone would miss it.
    if loss == "row":
        del tips["R3"]
    elif loss == "pin":
        del tips["R3"]["2"]
    else:
        tips["R3"]["2"] = (float("nan"), 250.0)
    monkeypatch.setattr(aa.layoutgeometry, "pin_points", lambda *_: tips)
    path = _plan_file(tmp_path)
    with pytest.raises(ValueError, match=r"page_pins.*R3"):
        aa.plan_layout_move(inputs, work, path)
    assert not path.exists()
