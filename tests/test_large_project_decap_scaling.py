"""B09 — ``pcb-decap-distance`` reads only the PCB document's own board.

B08 measured this rule at 76.4% of the 14-board PCB stage; B09's cProfile put
99.0% of that inside :func:`~boardwise.rules.pcb.distance._ic_pairs`, which was
asked of the **whole project** on every PCB unit (1960 ``device_facts`` calls
for 140 components — evidence/large-project-b09). The fix is a scope, not a
judgement: :func:`~boardwise.rules.pcb.distance._rule_scope` resolves the
document's own ``META.board`` link through the rules-side
``schematic_board_of`` and hands the single board model to both readings.

What these tests pin, and what they deliberately do **not**:

* **every PCB unit visits exactly one board model** — the causal assertion,
  measured by counting the models the two readings are handed (a reverted
  ``ctx.model`` turns it red);
* **no link / an unknown link keeps the whole project** — the conservative
  fallback (picking ``boards[0]`` turns it red);
* **the same rows** as the unlinked reading on a project whose boards carry
  their own designators (the 判定不变 half);
* **a repeated designator is not measured from another board's netlist** — the
  one place the rows genuinely narrow, and the reason the scope is per board at
  all (asserted on its own input, not hidden inside the equivalence test).

No timing is asserted: a wall-clock bound on a shared host is a broken test, so
the numbers live in the evidence directory.
"""

from __future__ import annotations

from dataclasses import asdict

import pytest

from boardwise.core.geometry import (
    BoardGeometry,
    ComponentPlacement,
    PadGeometry,
)
from boardwise.core.model import (
    BoardModel,
    BoardRef,
    Component,
    Net,
    Pin,
    ProjectModel,
)
from boardwise.rules.pcb import distance as distance_module
from boardwise.rules.pcb.base import PcbReviewContext
from boardwise.rules.pcb.distance import DecapDistance

BOARD_A = "board-a"
BOARD_B = "board-b"

SUPPLY = "3V3"
GROUND = "GND"


# ---------------------------------------------------------------------------
# synthetic fixtures
# ---------------------------------------------------------------------------


def _pad(component: str, pin: str, *, x: float, y: float, net: str) -> PadGeometry:
    """A 40x40 mil axis-aligned pad, so every gap below is ``|x1 - x2|`` - 40."""
    return PadGeometry(
        id=f"{component}.{pin}",
        component=component,
        pin_number=pin,
        net=net,
        footprint_layer_id=1,
        x=x,
        y=y,
        width=40.0,
        height=40.0,
        shape="RECT",
        angle=0.0,
    )


def _place(designator: str, x: float) -> ComponentPlacement:
    return ComponentPlacement(id=f"inst-{designator}", designator=designator, x=x, y=0.0)


def _comp(designator: str, *, value: str = "", pins: list[Pin]) -> Component:
    return Component(
        uid=f"u-{designator}", designator=designator, value=value, pins=list(pins)
    )


def _board_model(uuid: str, title: str, components: list[Component]) -> BoardModel:
    """One project board: its own components **and** its own net index."""
    model = BoardModel(
        board=BoardRef(uuid=uuid, title=title),
        components={component.designator: component for component in components},
    )
    nets: dict[str, Net] = {}
    for component in components:
        for pin in component.pins:
            if not pin.net:
                continue
            nets.setdefault(pin.net, Net(name=pin.net)).pins.append(
                (component.designator, pin.number)
            )
    model.nets = nets
    return model


def _ic(designator: str, net: str = SUPPLY) -> Component:
    """A three-pin part: one supply pin, one signal pin, one ground pin."""
    return _comp(
        designator,
        pins=[
            Pin("1", "VCC", net),
            Pin("2", "OUT", "SIG"),
            Pin("3", "GND", GROUND),
        ],
    )


def _cap(designator: str, net: str = SUPPLY) -> Component:
    """A ``100nF`` capacitor bridging ``net`` to a *different* ground net."""
    return _comp(
        designator,
        value="100nF",
        pins=[Pin("1", "1", net), Pin("2", "2", "AGND")],
    )


def _pcb(parts: list[tuple[str, float]], *, with_cap: bool = True) -> BoardGeometry:
    """One PCB document: the parts' placements plus their pads.

    ``with_cap`` puts a capacitor's pads on this document; without it the
    document carries the IC only (the "schematic names it, this board does not
    carry it" case 126b documents as *silence*).
    """
    pads: list[PadGeometry] = []
    components: list[ComponentPlacement] = []
    for designator, x in parts:
        components.append(_place(designator, x))
        if designator.startswith("U"):
            pads.extend(
                [
                    _pad(designator, "1", x=x, y=0.0, net=SUPPLY),
                    _pad(designator, "2", x=x, y=0.0, net="SIG"),
                    _pad(designator, "3", x=x, y=0.0, net=GROUND),
                ]
            )
        else:
            pads.extend(
                [
                    _pad(designator, "1", x=x, y=0.0, net=SUPPLY),
                    _pad(designator, "2", x=x, y=0.0, net="AGND"),
                ]
            )
    if not with_cap:
        pads = [pad for pad in pads if not pad.component.startswith("C")]
        components = [c for c in components if not str(c.designator).startswith("C")]
    return BoardGeometry(
        source="synthetic", name="B09", components=components, pads=pads
    )


def _project() -> tuple[ProjectModel, dict[str, BoardModel]]:
    """Two boards, **disjoint designators**, one over-limit capacitor each side.

    Board A carries ``U1``/``C1`` (350 mil apart → WARN) and board B carries
    ``U2``/``C2`` (150 mil apart → silence). The designators are disjoint on
    purpose: this is the input on which scoping must be *exactly* equivalent.
    """
    board_a = _board_model(BOARD_A, "Board A", [_ic("U1"), _cap("C1")])
    board_b = _board_model(BOARD_B, "Board B", [_ic("U2"), _cap("C2")])
    return ProjectModel(boards=[board_a, board_b]), {BOARD_A: board_a, BOARD_B: board_b}


def _ctx(
    model: object | None, board: BoardGeometry, board_uuid: str = ""
) -> PcbReviewContext:
    return PcbReviewContext(
        board=board, board_title="PCB", model=model, board_uuid=board_uuid
    )


def _rows(findings) -> list[dict]:
    """The six fields the task book compares, plus the stamped board."""
    return [
        {
            "rule_id": finding.rule_id,
            "severity": finding.severity,
            "message": finding.message,
            "evidence": list(finding.evidence),
            "level": finding.level,
            "target": asdict(finding.target) if finding.target is not None else None,
            "board": finding.board,
        }
        for finding in findings
    ]


def _record_scopes(monkeypatch) -> list[tuple[str, object]]:
    """Wrap both readings and record the model each one is handed."""
    seen: list[tuple[str, object]] = []
    real_supply = distance_module._supply_nets
    real_pairs = distance_module._ic_pairs

    def supply(model):
        seen.append(("supply", model))
        return real_supply(model)

    def pairs(model, library=None):
        seen.append(("ic", model))
        return real_pairs(model, library)

    monkeypatch.setattr(distance_module, "_supply_nets", supply)
    monkeypatch.setattr(distance_module, "_ic_pairs", pairs)
    return seen


# ---------------------------------------------------------------------------
# the causal assertion: one board model per PCB unit
# ---------------------------------------------------------------------------


def test_each_pcb_unit_hands_exactly_its_own_board_model_to_both_readings(monkeypatch):
    """Two boards, two PCB documents → each unit sees its own model, twice.

    This is the measurement B09 exists for. It counts the **objects** the two
    readings receive, not a complexity claim: with ``_rule_scope`` reverted to
    ``ctx.model`` each unit is handed the ``ProjectModel`` and this goes red;
    with the board taken by position (``boards[0]``) the second unit's identity
    assertion goes red.
    """
    model, boards = _project()
    seen = _record_scopes(monkeypatch)

    for uuid, geometry in (
        (BOARD_A, _pcb([("U1", 0.0), ("C1", 350.0)])),
        (BOARD_B, _pcb([("U2", 0.0), ("C2", 150.0)])),
    ):
        seen.clear()
        DecapDistance().check(_ctx(model, geometry, uuid))

        assert [kind for kind, _ in seen] == ["supply", "ic"], seen
        for kind, scope in seen:
            assert scope is boards[uuid], (uuid, kind, type(scope).__name__)
            assert scope is not model


def test_the_project_model_is_never_the_scope_when_the_link_resolves(monkeypatch):
    """The ProjectModel itself must not reach either reading on a linked run."""
    model, _boards = _project()
    seen = _record_scopes(monkeypatch)

    DecapDistance().check(_ctx(model, _pcb([("U1", 0.0), ("C1", 350.0)]), BOARD_A))

    assert seen, "both readings must have run"
    assert all(scope is not model for _kind, scope in seen)


# ---------------------------------------------------------------------------
# the fallback: no link, or a link naming no board, keeps the whole project
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("board_uuid", ["", "board-nowhere"])
def test_an_unresolvable_link_keeps_the_whole_project(monkeypatch, board_uuid):
    """A document whose link is unreadable is **not** guessed onto ``boards[0]``.

    Both readings still receive the ``ProjectModel`` — the historical,
    conservative reading — for an empty ``META.board`` and for a uuid the model
    does not hold. A position-based guess turns this red.
    """
    model, _boards = _project()
    seen = _record_scopes(monkeypatch)

    DecapDistance().check(
        _ctx(model, _pcb([("U1", 0.0), ("C1", 350.0)]), board_uuid)
    )

    assert [kind for kind, _ in seen] == ["supply", "ic"], seen
    assert all(scope is model for _kind, scope in seen), board_uuid


def test_a_single_board_model_is_its_own_scope(monkeypatch):
    """The ``DesignModel``/``BoardModel`` input is unchanged by the scope.

    A plain single-board model has no project to scan, so both readings are
    handed that same object — the 单板等价 half of the task book.
    """
    board_model = _board_model(BOARD_A, "Board A", [_ic("U1"), _cap("C1")])
    seen = _record_scopes(monkeypatch)

    DecapDistance().check(
        _ctx(board_model, _pcb([("U1", 0.0), ("C1", 350.0)]), "")
    )

    assert all(scope is board_model for _kind, scope in seen), seen


# ---------------------------------------------------------------------------
# 判定不变: the linked reading produces the same rows as the unlinked one
# ---------------------------------------------------------------------------


def test_linked_and_unlinked_readings_produce_identical_rows():
    """Same input, same rows — the scope changes *which board is read*, not what
    is said about it.

    The linked context and the unlinked one (the pre-B09 reading) are compared
    field by field on both PCB documents: rule id, severity, message, evidence,
    level, structured target and board. The comparison is only meaningful
    because the two boards carry their own designators; the repeated-designator
    case is its own test below.
    """
    model, _boards = _project()
    for uuid, geometry in (
        (BOARD_A, _pcb([("U1", 0.0), ("C1", 350.0)])),
        (BOARD_B, _pcb([("U2", 0.0), ("C2", 150.0)])),
    ):
        linked = _rows(DecapDistance().check(_ctx(model, geometry, uuid)))
        unlinked = _rows(DecapDistance().check(_ctx(model, geometry, "")))

        assert linked == unlinked, uuid

    over_limit = _rows(
        DecapDistance().check(
            _ctx(model, _pcb([("U1", 0.0), ("C1", 350.0)]), BOARD_A)
        )
    )
    assert over_limit, "the over-limit board must still report its row"
    assert over_limit[0]["severity"] == "WARN"
    # The inside-the-line board stays silent, exactly as before the scope.
    assert (
        DecapDistance().check(
            _ctx(model, _pcb([("U2", 0.0), ("C2", 150.0)]), BOARD_B)
        )
        == []
    )


def test_a_pcb_document_does_not_report_another_boards_designators():
    """Each document's rows name only parts its own board model carries."""
    model, _boards = _project()
    rows = _rows(
        DecapDistance().check(_ctx(model, _pcb([("U1", 0.0), ("C1", 350.0)]), BOARD_A))
    )

    joined = " ".join(
        [row["message"] for row in rows]
        + [entry for row in rows for entry in row["evidence"]]
        + [str(row["target"]) for row in rows]
    )
    assert "U2" not in joined and "C2" not in joined


# ---------------------------------------------------------------------------
# the supply half: another board's KNOWN must not promote this board's net
# ---------------------------------------------------------------------------


def test_another_boards_known_rail_does_not_promote_this_boards_net(monkeypatch):
    """Semantic negative for the supply scope, with the two boards disagreeing.

    ``_supply_nets`` is now asked of the linked board only, so the question this
    pins is: **whose domain inference decides?** The same net name ``3V3`` is a
    CONFLICT on board A (excluded: no KNOWN and no UNKNOWN) and a known 3.3 V
    rail on board B. Feeding A's document, the old all-boards reading merged
    B's KNOWN and measured A's IC on it; the scoped reading must not — A's own
    answer is the only one that counts. Board B's document still gets its row,
    because *its own* inference says KNOWN, so the test cannot pass by the
    inference having been broken altogether.
    """
    from boardwise.core.power_domains import DomainGuess

    model, boards = _project()
    calls: list[str] = []

    def fake_infer(board_model, library, *, allow_machine=False):
        uuid = str(getattr(getattr(board_model, "board", None), "uuid", "") or "")
        calls.append(uuid)
        if uuid == BOARD_A:
            # CONFLICT: a real state, and one `_supply_nets` deliberately excludes.
            return {
                "3V3": DomainGuess(
                    net="3V3",
                    state="CONFLICT",
                    volts=None,
                    detail="3.0 V per synthetic A / 5.0 V per synthetic A2",
                )
            }
        return {
            "3V3": DomainGuess(
                net="3V3", state="KNOWN", volts=3.3, source="synthetic B"
            )
        }

    monkeypatch.setattr(distance_module, "infer_net_domains", fake_infer)

    geometry_a = _pcb([("U1", 0.0), ("C1", 350.0)])
    geometry_b = _pcb([("U2", 0.0), ("C2", 350.0)])

    # Board A: its own state is CONFLICT, so the net is not a supply net here —
    # even though board B calls the same name a known rail.
    assert DecapDistance().check(_ctx(model, geometry_a, BOARD_A)) == []
    assert calls, "the inference must actually have been asked"

    # The control: the pre-B09 all-boards reading merged B's KNOWN in and did
    # report A's IC on it. This assertion is what makes the one above a
    # statement about the scope rather than about the monkeypatch.
    unlinked = DecapDistance().check(_ctx(model, geometry_a, ""))
    assert len(unlinked) == 1
    assert "3V3" in unlinked[0].message

    # Board B: its own inference says KNOWN, so its own row survives unchanged.
    linked_b = DecapDistance().check(_ctx(model, geometry_b, BOARD_B))
    assert len(linked_b) == 1
    assert linked_b[0].severity == "WARN"
    assert BOARD_B in calls and BOARD_A in calls


# ---------------------------------------------------------------------------
# the one place the rows narrow: a repeated designator
# ---------------------------------------------------------------------------


def test_a_repeated_designator_is_not_measured_from_the_other_boards_netlist():
    """``U1`` on two boards: the other board's capacitor is not this PCB's.

    Before B09 both boards' ``U1`` were fed through this PCB's geometry, so the
    *other* board's ``C1`` (a part this document does not carry) could be
    measured against this document's ``U1`` pads and reported as a WARN on this
    board. With the scope, board A's own model is the only one read, its own
    pool has no capacitor on ``3V3``, and the row is the honest INFO. This is
    the intended narrowing the task book calls 「其他板不串」; it is asserted on
    its own input so it is never mistaken for the equivalence tests above.
    """
    model, _boards = _project()
    # Both boards carry a part called U1; only board B also has a C1 on 3V3.
    board_a = _board_model(BOARD_A, "Board A", [_ic("U1")])
    board_b = _board_model(BOARD_B, "Board B", [_ic("U1"), _cap("C1")])
    model = ProjectModel(boards=[board_a, board_b])
    geometry = _pcb([("U1", 0.0), ("C1", 350.0)])

    linked = DecapDistance().check(_ctx(model, geometry, BOARD_A))
    unlinked = DecapDistance().check(_ctx(model, geometry, ""))

    severities = sorted(finding.severity for finding in linked)
    assert severities == ["INFO"], [finding.message for finding in linked]
    assert linked[0].target is not None
    assert "3V3" in linked[0].message
    # The pre-B09 reading measured B's C1 through A's pads and added the WARN.
    assert sorted(finding.severity for finding in unlinked) == ["INFO", "WARN"]
