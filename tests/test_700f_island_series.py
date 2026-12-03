"""700F: the island local placer consumes an already-declared `seriesBranches` arm.

The gap is a **consumer**, not a contract: 548B1–B3 added `seriesBranches` and
made the whole-page compiler honour it, but `islandlayout.place_service_tree` —
the placer every single-island drawing goes through — chose each part's parent
from the nets alone (`_service_for`: a rail first, then the fewest pins, then the
net id, and only ever a part *nearer the anchor*).  On P5's `feedback` island
that gave `R8` `U4`'s ground pin and drew it horizontally left of the anchor
while its declared series partner `R7` stood above: the divider was stated by the
documents and not drawn.

Everything here is a synthesized, in-memory circuit, subgraph and symbol book —
no `.tmp` container, no production fixture, no editor.  The island is the
`feedback` shape in miniature: a three-pin reference (`U4`, `REF` pin up), a
two-part divider `R7`/`R8` between `VOUT` and `SEC_GND` with `FB_SENSE` as the
middle node, and `U4.REF` on that node.
"""

from __future__ import annotations

import inspect

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec, SeriesBranch
from boardwise.core.symbolprofile import SymbolPin, SymbolProfile
from boardwise.engines import islandcompile, islandlayout, readability

#: The island's whole netlist: the divider, the tap, and the reference's return.
#: `SEC_GND` is stated **before** `FB_SENSE` on purpose: breadth-first order then
#: reaches `R8` (BFS index 1) before its declared parent `R7` (index 2), which is
#: the conflict P5's own `feedback` island has — so a consumer that keeps the
#: derived order cannot pass these tests by accident.
NETS = {
    "VOUT": ("power", ("R7.1",)),
    "SEC_GND": ("gnd", ("R8.2", "U4.A")),
    "FB_SENSE": ("signal", ("R7.2", "R8.1", "U4.REF")),
    "LED_K": ("signal", ("U4.K",)),
}

#: The one arm P5 states, spelled the way the document spells it.
FEEDBACK_DIVIDER = SeriesBranch(
    id="feedback_divider", from_net="VOUT", to_net="SEC_GND",
    parts=("R7", "R8"), middle_net="FB_SENSE",
)


def _profile(ref: str, body, pins) -> SymbolProfile:
    return SymbolProfile(
        symbol_ref=ref, title=ref, body=body,
        pins=[
            SymbolPin(number=number, tip=tip, name=number, direction=direction)
            for number, tip, direction in pins
        ],
    )


def _profiles() -> dict[str, SymbolProfile]:
    return {
        # The production `R`: pins on the horizontal axis, 100 units tip to tip.
        "R": _profile("R", (-20.0, -10.0, 20.0, 10.0),
                      (("1", (-50.0, 0.0), "left"), ("2", (50.0, 0.0), "right"))),
        # The production `U_TL431` shape: A left, K right, REF up out of the body.
        "U_REF": _profile("U_REF", (-20.0, -20.0, 20.0, 20.0),
                          (("A", (-50.0, 0.0), "left"), ("K", (50.0, 0.0), "right"),
                           ("REF", (0.0, 40.0), "up"))),
    }


def _circuit() -> CircuitSpec:
    return CircuitSpec.from_dict({
        "kind": "boardwise-circuit-spec", "specVersion": 1,
        "parts": [
            {"id": "U4", "symbolRef": "U_REF", "value": "TL431"},
            {"id": "R7", "symbolRef": "R", "value": "10k"},
            {"id": "R8", "symbolRef": "R", "value": "2k2"},
        ],
        "nets": [
            {"id": net_id, "class": cls, "members": list(members)}
            for net_id, (cls, members) in NETS.items()
        ],
        "nc": [],
    })


def _subgraph(circuit: CircuitSpec) -> islandlayout.IslandSubgraph:
    """`feedback` as a subgraph: `VOUT`/`SEC_GND` reach other islands, the rest not."""
    crossing = {"VOUT", "SEC_GND"}
    return islandlayout.IslandSubgraph(
        island_id="feedback",
        role="feedback",
        parts=("U4", "R7", "R8"),
        nets=tuple(
            islandlayout.IslandNet(
                net_id=net.id,
                pins=tuple(
                    islandlayout.IslandPin(
                        part_id=member.partition(".")[0],
                        pin=member.partition(".")[2],
                    )
                    for member in net.members
                ),
                crossing=net.id in crossing,
            )
            for net in circuit.nets
        ),
        group="flyback",
    )


def _presentation(*, declared: bool = False) -> PresentationSpec:
    document = {
        "kind": "boardwise-presentation-spec", "specVersion": 1,
        "grammarRef": "flyback",
        "modules": [{"id": "flyback", "parts": ["U4", "R7", "R8"], "core": "U4"}],
        "islands": [
            {"id": "feedback", "parts": ["U4", "R7", "R8"], "role": "feedback",
             "name": "feedback", "group": "flyback", "owner": "U4", "kind": "core"},
        ],
    }
    if declared:
        document["seriesBranches"] = [{
            "id": "feedback_divider", "from": "VOUT", "to": "SEC_GND",
            "parts": ["R7", "R8"], "middleNet": "FB_SENSE",
        }]
    return PresentationSpec.from_dict(document)


def _block(series=()):
    circuit = _circuit()
    return islandlayout.layout_island(
        circuit, _subgraph(circuit), _profiles(), series=series,
    )


def _plan(series=()):
    return _block(series).plan()


def _part(plan, part_id: str):
    for placed in plan.parts:
        if placed.part_id == part_id:
            return placed
    raise AssertionError(f"{part_id} is not on the plan")


def _net_length(plan, net_id: str) -> float:
    total = 0.0
    for segment in plan.segments:
        if segment.net != net_id:
            continue
        total += sum(
            abs(b[0] - a[0]) + abs(b[1] - a[1])
            for a, b in zip(segment.points, segment.points[1:])
        )
    return total


# --------------------------------------------------------------------------- 1


def test_series_is_optional_and_defaults_to_nothing():
    """Every entry point takes the declaration as an optional, default-empty input."""
    for function in (
        islandlayout.place_service_tree,
        islandlayout.layout_island,
        islandlayout.island_blocks,
    ):
        parameter = inspect.signature(function).parameters["series"]
        assert parameter.default == (), (
            f"{function.__name__} must keep an optional, default-empty series "
            "input, so no caller is forced to know the key exists"
        )
    assert list(_presentation().series_branches) == []
    assert list(_presentation(declared=True).series_branches) == [FEEDBACK_DIVIDER]


def test_no_declaration_keeps_the_old_geometry():
    """`series=()` is byte-identical to the call that never mentions the key."""
    undeclared = _plan()
    explicit_empty = _plan(series=())
    assert [p.__dict__ for p in undeclared.parts] == [
        p.__dict__ for p in explicit_empty.parts
    ]
    assert undeclared.geometry_sha256() == explicit_empty.geometry_sha256()
    # …and that old geometry is the defect: R8 is not in R7's column at all.
    assert _part(undeclared, "R8").x != _part(undeclared, "R7").x


# --------------------------------------------------------------------------- 2


def test_declared_arm_seats_the_second_part_on_the_parent_middle_pin():
    """R8 stands beside **R7's** `FB_SENSE` foot, in R7's column, vertical."""
    declared = _plan(series=[FEEDBACK_DIVIDER])
    r7, r8 = _part(declared, "R7"), _part(declared, "R8")
    assert r8.x == r7.x, "the declared follower stands in its parent's column"
    assert r8.rotation % 180 == 90 and r7.rotation % 180 == 90, (
        "both parts of a vertical divider are drawn on the vertical axis"
    )
    assert r8.y < r7.y, "the follower is seated on the far side of the shared node"


def test_declared_order_places_the_parent_before_the_child():
    """The declaration wins over breadth-first order instead of being dropped."""
    order = ["R8", "R7", "U4"]
    assert islandlayout._series_order(order, {"R8": "R7"}) == ["R7", "R8", "U4"]
    assert islandlayout._series_order(order, {}) == order


# --------------------------------------------------------------------------- 3


def test_the_middle_node_route_does_not_get_longer():
    """The node is drawn between the two declared feet and is no worse than before.

    The declared seat is genuinely better *or* equal on the drawn length of
    `FB_SENSE`; it does not claim the node is short.  On this shape `U4`'s body
    stands between the parent's foot and the follower, so the node still has to
    route around it — that residue is the visual gate's finding, recorded here as
    a measured number rather than asserted away.
    """
    baseline = _net_length(_plan(), "FB_SENSE")
    declared = _net_length(_plan(series=[FEEDBACK_DIVIDER]), "FB_SENSE")
    assert declared <= baseline, (
        f"the declared arm made the middle node longer ({declared:g} > "
        f"{baseline:g}); the seat must not trade the old long return for a new one"
    )


# --------------------------------------------------------------------------- 4


def test_partition_labels_and_gate_do_not_regress():
    """The reading relation moves a part; it does not change the electricity."""
    circuit = _circuit()
    spec = _presentation(declared=True)
    subgraph = _subgraph(circuit)
    plan = islandlayout.layout_island(
        circuit, subgraph, _profiles(), series=spec.series_branches,
    ).plan()

    derived = readability.derive_netlist(plan, _profiles())
    assert {frozenset(group) for group in derived.groups} == {
        frozenset(net.members) for net in circuit.nets
    }
    internal_pins = {
        member for net in circuit.nets if net.id == "FB_SENSE"
        for member in net.members
    }
    assert internal_pins <= set(derived.wired_pins)

    checked = readability.check(
        plan, circuit, spec, _profiles(),
        scope=readability.ReadabilityScope(
            parts=frozenset(subgraph.parts),
            check_page_locks=False, check_module_locks=True,
        ),
    )
    assert checked.ok, [violation.render() for violation in checked.hard_violations]


def test_compile_island_passes_the_declaration_through():
    """The production entry point is the one that threads the key to the placer."""
    circuit = _circuit()
    result = islandcompile.compile_island(
        circuit, _presentation(declared=True), "feedback", _profiles(),
    )
    assert result.ok, (
        result.refusal.detail if result.refusal is not None else "no plan"
    )
    assert _part(result.plan, "R8").x == _part(result.plan, "R7").x
    assert _part(result.plan, "R8").rotation % 180 == 90


# --------------------------------------------------------------------------- 5


def _refusal(series) -> str:
    circuit = _circuit()
    with pytest.raises(ValueError) as raised:
        islandlayout.layout_island(
            circuit, _subgraph(circuit), _profiles(), series=series,
        )
    return str(raised.value)


def test_cross_island_arm_is_refused_by_name():
    """An arm split over two islands is named, never drawn as unrelated parts."""
    message = _refusal([SeriesBranch(
        id="split_arm", from_net="VOUT", to_net="SEC_GND",
        parts=("R7", "R9"), middle_net="FB_SENSE",
    )])
    assert "split_arm" in message
    assert "not on island" in message and "R9" in message


def test_cycle_is_refused_by_name():
    """Two arms pointing at each other draw no chain, so they are refused."""
    message = _refusal([
        SeriesBranch(id="a", from_net="VOUT", to_net="SEC_GND",
                     parts=("R7", "R8"), middle_net="FB_SENSE"),
        SeriesBranch(id="b", from_net="SEC_GND", to_net="VOUT",
                     parts=("R8", "R7"), middle_net="FB_SENSE"),
    ])
    assert "form a cycle" in message


def test_one_part_in_two_arms_is_refused_by_name():
    """One foot has one series reading; the second statement is refused."""
    message = _refusal([
        SeriesBranch(id="first", from_net="VOUT", to_net="SEC_GND",
                     parts=("R7", "R8"), middle_net="FB_SENSE"),
        SeriesBranch(id="second", from_net="FB_SENSE", to_net="SEC_GND",
                     parts=("U4", "R8"), middle_net="FB_SENSE"),
    ])
    assert "exactly one series reading" in message


def test_a_middle_net_that_does_not_join_the_arm_is_refused_by_name():
    """`middleNet` must be the node both feet really sit on."""
    message = _refusal([SeriesBranch(
        id="wrong_node", from_net="VOUT", to_net="SEC_GND",
        parts=("R7", "R8"), middle_net="SEC_GND",
    )])
    assert "wrong_node" in message and "that net carries" in message


def test_an_arm_cannot_seat_the_island_anchor():
    """The anchor is the frame's pole; the declaration cannot demote it."""
    message = _refusal([SeriesBranch(
        id="onto_anchor", from_net="VOUT", to_net="SEC_GND",
        parts=("R7", "U4"), middle_net="FB_SENSE",
    )])
    assert "anchor" in message and "onto_anchor" in message
