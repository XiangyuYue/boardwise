"""A part-first ``mainPaths`` chain is a seat, not a comment.

The gap this pins: ``mainPaths`` was consumed only when the entry wrote
``attachments`` *and* its chain read ``net:part:net:part:net``.  A document that
declares its main chain in **reading order with the parts first** —

    ``part:T1 — net:SEC_SW — part:D3 — net:SEC_12V — part:C11``

— was accepted by the grammar and then silently dropped by the island seat, so
every part kept the parent its own nets gave it.  On the doorlock flyback that
put the output capacitor ``C11`` in ``R9.1``'s slot *before* the rectifier, shut
``T1.4``'s +x channel with ``C11``'s body, and the wire that has to reach the pin
had nowhere to go but through a part.  The refusal was reported by
``readability``; the cause was the seat.

Everything here is a synthesized, in-memory circuit, subgraph and symbol book —
no ``.tmp`` container, no evidence copy, no editor.  The assertions are read off
the **production** ``layout_island`` result (origins/poses and the drawn
conductor groups), never off a helper, and the negative control pins the one
behaviour that must not change: a net-first chain without ``attachments`` keeps
the old geometry.  The geometric measure is the declared chain's own first
direction, so no test fixes an axis or a coordinate.
"""

from __future__ import annotations

import json
import math
import pathlib

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import (
    PathAttachment, PresentationPath, PresentationSpec, SeriesBranch,
)
from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile, SymbolText
from boardwise.engines import islandlayout as il
from boardwise.engines import readability as rb

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPECS = ROOT / "blocklib" / "specs"

#: One channel, borrowed from the production budget rather than invented.
TOL = 1e-6


# --------------------------------------------------------------- the器件 library
#
# Hand-written profiles: the batch judges *seating*, so the library is a set of
# plain pin spans with the directions the placer reads.  No parser fixture, no
# editor round trip.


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
        # The transformer's shape: a wide body with the secondary switch on the
        # +x side, the return above it, and two crossing pins on the primary.
        "T": _profile("T", (-40.0, -50.0, 40.0, 50.0), (
            ("1", (-60.0, 0.0), "left"),
            ("3", (0.0, -60.0), "down"),
            ("4", (60.0, 0.0), "right"),
            ("6", (0.0, 60.0), "up"),
        )),
        # The rectifier: SEC_SW on the left pad, SEC_12V on the right one.
        "D": _profile("D", (-20.0, -10.0, 20.0, 10.0), (
            ("2", (-50.0, 0.0), "left"),
            ("1", (50.0, 0.0), "right"),
        )),
        # The output capacitor: rail up, return down.
        "C": _profile("C", (-14.0, -20.0, 14.0, 20.0), (
            ("1", (0.0, 40.0), "up"),
            ("2", (0.0, -40.0), "down"),
        )),
        # A second two-pin part on the rail: it shares the switch net too, so the
        # local table has a candidate *nearer the anchor* than either chain part.
        "R": _profile("R", (-20.0, -10.0, 20.0, 10.0), (
            ("1", (-50.0, 0.0), "left"),
            ("2", (50.0, 0.0), "right"),
        )),
    }


# ---------------------------------------------------------------- the netlists
#
# `SEC_SW` carries `R9` as well as `T1.4`/`D3.2`, and `R9.1` sits on `SEC_12V`:
# the table therefore hands `D3` and `C11` to `R9.1` unless the declared chain is
# consumed.  Net order is the breadth-first order, so the trap is exact.

NETS = (
    ("SEC_SW", "signal", ("T1.4", "R9.2", "D3.2")),
    ("SEC_12V", "power", ("D3.1", "R9.1", "C11.1")),
    ("SEC_GND", "gnd", ("T1.6", "C11.2")),
    ("HVDC", "power", ("T1.1",)),
    ("PRI", "signal", ("T1.3",)),
)

PARTS = (
    ("T1", "T", "EE25"),
    ("D3", "D", "1N5819"),
    ("C11", "C", "220uF"),
    ("R9", "R", "1k"),
)


def _net_members() -> dict[str, tuple[str, ...]]:
    return {net_id: members for net_id, _cls, members in NETS}


def _circuit(*, drop: tuple[str, ...] = ()) -> CircuitSpec:
    """The three-part chain's circuit; ``drop`` removes parts (cross-island shapes)."""
    kept = [row for row in PARTS if row[0] not in drop]
    members = {
        net_id: tuple(
            member for member in pins
            if member.partition(".")[0] not in drop
        )
        for net_id, _cls, pins in NETS
    }
    return CircuitSpec.from_dict({
        "kind": "boardwise-circuit-spec", "specVersion": 1,
        "parts": [
            {"id": part_id, "symbolRef": ref, "value": value}
            for part_id, ref, value in kept
        ],
        "nets": [
            {"id": net_id, "class": cls, "members": list(members[net_id])}
            for net_id, cls, _pins in NETS
            if members[net_id]
        ],
        "nc": [],
    })


def _subgraph(circuit: CircuitSpec, *, island: str = "power_stage") -> il.IslandSubgraph:
    """The one island holding every part, with the crossing nets marked."""
    members = _net_members()
    crossing = {"HVDC", "PRI"}
    parts = tuple(part.id for part in circuit.parts)
    return il.IslandSubgraph(
        island_id=island,
        role="secondary",
        parts=parts,
        nets=tuple(
            il.IslandNet(
                net_id=net.id,
                pins=tuple(
                    il.IslandPin(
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


def _declared_path() -> PresentationPath:
    return PresentationPath(
        id="secondary_off",
        chain=[
            "part:T1", "net:SEC_SW", "part:D3", "net:SEC_12V", "part:C11",
        ],
    )


# ------------------------------------------------------------ reading the plan


def _part(block, part_id: str):
    return next(part for part in block.parts if part.part_id == part_id)


def _tip(block, book, part_id: str, pin_number: str) -> tuple[float, float]:
    part = _part(block, part_id)
    profile = book[part.symbol_ref]
    pin = profile.pin(pin_number)
    assert pin is not None, f"{part_id} has no pin {pin_number}"
    return il._posed_point(
        pin.tip,
        SymbolPose(rotation=int(part.rotation), mirror=bool(part.mirror)),
        (part.x, part.y),
    )


def _outward(block, book, part_id: str, pin_number: str) -> tuple[float, float]:
    part = _part(block, part_id)
    profile = book[part.symbol_ref]
    return il._pin_outward(
        profile, pin_number,
        SymbolPose(rotation=int(part.rotation), mirror=bool(part.mirror)),
    )


def _along(point, origin, direction) -> float:
    return (point[0] - origin[0]) * direction[0] + (point[1] - origin[1]) * direction[1]


def _off_axis(point, origin, direction) -> float:
    """The distance from ``point`` to the ray ``origin + t*direction``."""
    return abs(
        (point[0] - origin[0]) * direction[1] - (point[1] - origin[1]) * direction[0]
    )


def _seated(block, book, child: str, child_pin: str, parent: str, parent_pin: str):
    """``child``'s own foot stands on ``parent``'s outward ray: the seat, measured."""
    parent_tip = _tip(block, book, parent, parent_pin)
    child_tip = _tip(block, book, child, child_pin)
    direction = _outward(block, book, parent, parent_pin)
    length = math.hypot(child_tip[0] - parent_tip[0], child_tip[1] - parent_tip[1])
    off = _off_axis(child_tip, parent_tip, direction)
    along = _along(child_tip, parent_tip, direction)
    assert off < TOL and along > 0.0 and length > 0.0, (
        f"{child}.{child_pin} is not seated on {parent}.{parent_pin}'s outward "
        f"ray: parent tip {parent_tip}, child tip {child_tip}, direction "
        f"{direction}, off-axis {off:.3f}, along {along:.3f}"
    )
    return parent_tip, child_tip


def _layout(main_paths=(), *, circuit=None, island: str = "power_stage"):
    circuit = circuit or _circuit()
    book = _profiles()
    return il.layout_island(
        circuit, _subgraph(circuit, island=island), book,
        main_paths=tuple(main_paths),
    )


# --------------------------------------------------------------------- 三件链


def test_a_part_first_three_part_chain_seats_rectifier_and_capacitor():
    """`T1 —SEC_SW— D3 —SEC_12V— C11`: both arms are consumed by the seat.

    The net table alone gives both `D3` and `C11` to `R9.1` (it is nearer the
    anchor and stands on the rail).  The declaration says `D3` faces `T1.4` and
    `C11` faces `D3.1`; that is measured on the placed feet, and the same reading
    is then asserted on the declared chain's own direction, so a page that keeps
    the table's order cannot pass by accident.
    """
    block = _layout([_declared_path()])
    book = _profiles()

    t14, d32 = _seated(block, book, "D3", "2", "T1", "4")
    _d31, c111 = _seated(block, book, "C11", "1", "D3", "1")

    # The causal reading: along the chain's own first direction the rectifier's
    # output foot has to lie before the capacitor's rail foot.  On the unmodified
    # production this measured `D3.1 = ... < C11.1 = ...` the other way round (the
    # capacitor stood in `R9.1`'s slot), which is why the seat and not the route
    # is the thing under test.
    direction = _outward(block, book, "T1", "4")
    along_d31 = _along(_d31, t14, direction)
    along_c111 = _along(c111, t14, direction)
    assert along_d31 + 1.0 < along_c111, (
        "declared chain T1.4 -> D3 -> C11 lands out of order: "
        f"along(T1.4 -> D3.2) D3.1={along_d31:.1f} is not before "
        f"C11.1={along_c111:.1f}"
    )


def test_the_two_part_chain_arm_is_consumed_by_the_placer():
    """A two-part chain is one arm, and it has to win over the nearer rail part.

    Here `R9` stands on `SEC_SW` nearer the anchor than `D3`, so the table would
    seat `D3` on `R9.2`.  The declared chain says `D3` faces `T1.4`; the feet are
    the measurement.
    """
    block = _layout([PresentationPath(
        id="off_switch", chain=["part:T1", "net:SEC_SW", "part:D3"],
    )])
    _seated(block, _profiles(), "D3", "2", "T1", "4")


def test_the_declared_chain_is_also_what_the_island_draws():
    """The seat reaches the drawn plan: the two chain feet are wired together.

    Asserting the origins alone would pass on a page whose net is unwired; the
    independent reader (`readability.derive_netlist`) is asked for the conductor
    group instead, and both chain feet have to be in the same drawn group.
    """
    block = _layout([_declared_path()])
    book = _profiles()
    derived = rb.derive_netlist(block.plan(), book)
    assert "D3.1" in derived.wired_pins and "C11.1" in derived.wired_pins
    assert derived.group_of("D3.1") == derived.group_of("C11.1"), (
        "the declared chain's middle net is not drawn as one conductor: "
        f"D3.1 -> {derived.group_of('D3.1')}, "
        f"C11.1 -> {derived.group_of('C11.1')}"
    )


def test_an_attached_chain_is_not_projected_a_second_time():
    """A five-step chain that states an attachment is read once, by 700H.

    The attachment arm and a part-first projection of the same chain would name
    the same child twice, and the seat refuses that by name.  A clean layout
    therefore proves the entry took the attachment path only — and the seated
    divider proves it took it at all.
    """
    circuit = CircuitSpec.from_dict({
        "kind": "boardwise-circuit-spec", "specVersion": 1,
        "parts": [
            {"id": "U4", "symbolRef": "U", "value": "TL431"},
            {"id": "R7", "symbolRef": "R", "value": "10k"},
            {"id": "R8", "symbolRef": "R", "value": "2k2"},
        ],
        "nets": [
            {"id": "VOUT", "class": "power", "members": ["R7.1"]},
            {"id": "FB_SENSE", "class": "signal",
             "members": ["R7.2", "R8.1", "U4.REF"]},
            {"id": "SEC_GND", "class": "gnd", "members": ["R8.2", "U4.A"]},
            {"id": "LED_K", "class": "signal", "members": ["U4.K"]},
        ],
        "nc": [],
    })
    book = dict(_profiles())
    book["U"] = _profile("U", (-20.0, -20.0, 20.0, 20.0), (
        ("A", (-50.0, 0.0), "left"),
        ("K", (50.0, 0.0), "right"),
        ("REF", (0.0, 40.0), "up"),
    ))
    path = PresentationPath(
        id="feedback_divider",
        chain=["net:VOUT", "part:R7", "net:FB_SENSE", "part:R8", "net:SEC_GND"],
        attachments=[PathAttachment(part="U4", pin="REF", side="right")],
    )
    block = il.layout_island(
        circuit, _subgraph(circuit, island="feedback"), book, main_paths=[path],
    )
    # The arm the attachment states: `R8` is seated on `R7.2`'s trunk, not refused
    # as a duplicate child and not left to the net table.
    _seated_with(block, book, "R8", "1", "R7", "2")


def _seated_with(block, book, child, child_pin, parent, parent_pin, *, tol=1e-6):
    """`child`'s foot is coaxial with `parent`'s foot on the chain's trunk axis.

    The 700H seat puts the child's foot on the trunk's midpoint, i.e. on the line
    through the two chain feet, so coaxiality is the relation asserted here.
    """
    first = _tip(block, book, parent, parent_pin)
    second = _tip(block, book, child, child_pin)
    assert math.hypot(second[0] - first[0], second[1] - first[1]) > 0.0
    # The trunk is a run between two chain feet; on the synthetic divider it is
    # horizontal, so the child's foot has to share its y (the seat slids the host
    # along the trunk and puts the foot on it).
    assert abs(second[1] - first[1]) < tol or abs(second[0] - first[0]) < tol, (
        f"{child}.{child_pin} at {second} is not on the trunk through "
        f"{parent}.{parent_pin} at {first}"
    )


# ------------------------------------- the parallel decap on a declared middle网


def _decap_profiles() -> dict[str, SymbolProfile]:
    """The chain's library plus the host, and the two *different* capacitors.

    The bulk output capacitor and the ceramic beside it are two library symbols
    on any real board (`CAP-SMD-220UF` against `C0603`), and the difference is
    load-bearing here: the bulk part's own value row is printed back over its
    rail pin, which is what widens the lead between `D3.1` and `C11.1` on P5 to
    the ~115 units a follower needs.  A fixture with one symbol for both would
    squeeze the follower out past the rectifier for a reason that has nothing to
    do with the rule under test.
    """
    book = _profiles()
    book["C"] = SymbolProfile(
        symbol_ref="C", title="C", body=(-14.0, -20.0, 14.0, 20.0),
        pins=[
            SymbolPin(number="1", tip=(0.0, 20.0), name="1", direction="up", length=10.0),
            SymbolPin(number="2", tip=(0.0, -20.0), name="2", direction="down", length=10.0),
        ],
        texts=[SymbolText(kind="value", x=-50.0, y=5.0)],
    )
    book["CS"] = SymbolProfile(
        symbol_ref="CS", title="CS", body=(-7.0, -3.5, 7.0, 3.5),
        pins=[
            SymbolPin(number="1", tip=(0.0, 10.0), name="1", direction="up", length=5.0),
            SymbolPin(number="2", tip=(0.0, -10.0), name="2", direction="down", length=5.0),
        ],
        texts=[SymbolText(kind="value", x=-10.0, y=3.0)],
    )
    book["U"] = _profile("U", (-20.0, -20.0, 20.0, 20.0), (
        ("1", (0.0, 40.0), "up"),
        ("2", (-50.0, 0.0), "left"),
    ))
    return book


def _decap_circuit() -> CircuitSpec:
    """The chain's island with a **second** capacitor on the same rail.

    `C13` is a rail-return part by the production criterion (one `power` pin on
    `SEC_12V`, one `gnd` pin on `SEC_GND`), and no path names it.  `R7`/`R8` are
    the divider and `U4` the host attached to its own `mainPaths` entry — the
    same three statements the P5 page writes, in one island.
    """
    nets = (
        ("SEC_SW", "signal", ("T1.4", "R9.2", "D3.2")),
        ("SEC_12V", "power", ("D3.1", "R9.1", "C11.1", "C13.1", "R7.1")),
        ("SEC_GND", "gnd", ("T1.6", "C11.2", "C13.2", "R8.2", "U4.2")),
        ("FB_SENSE", "signal", ("R7.2", "R8.1", "U4.1")),
        ("HVDC", "power", ("T1.1",)),
        ("PRI", "signal", ("T1.3",)),
    )
    return CircuitSpec.from_dict({
        "kind": "boardwise-circuit-spec", "specVersion": 1,
        "parts": [
            {"id": "T1", "symbolRef": "T", "value": "EE25"},
            {"id": "D3", "symbolRef": "D", "value": "1N5819"},
            {"id": "C11", "symbolRef": "C", "value": "220uF"},
            {"id": "C13", "symbolRef": "CS", "value": "100nF"},
            {"id": "R9", "symbolRef": "R", "value": "1k"},
            {"id": "R7", "symbolRef": "R", "value": "10k"},
            {"id": "R8", "symbolRef": "R", "value": "2k2"},
            {"id": "U4", "symbolRef": "U", "value": "TL431"},
        ],
        "nets": [
            {"id": net_id, "class": cls, "members": list(pins)}
            for net_id, cls, pins in nets
        ],
        "nc": [],
    })


def _decap_subgraph(circuit: CircuitSpec) -> il.IslandSubgraph:
    return il.IslandSubgraph(
        island_id="power_stage",
        role="secondary",
        parts=tuple(part.id for part in circuit.parts),
        nets=tuple(
            il.IslandNet(
                net_id=net.id,
                pins=tuple(
                    il.IslandPin(
                        part_id=member.partition(".")[0],
                        pin=member.partition(".")[2],
                    )
                    for member in net.members
                ),
                crossing=net.id in {"HVDC", "PRI"},
            )
            for net in circuit.nets
        ),
        group="flyback",
    )


def _divider_path() -> PresentationPath:
    return PresentationPath(
        id="divider",
        chain=["net:SEC_12V", "part:R7", "net:FB_SENSE", "part:R8", "net:SEC_GND"],
        attachments=[PathAttachment(part="U4", pin="1", side="top")],
    )


def test_a_parallel_decap_on_a_declared_middle_net_follows_the_chain():
    """A decap on an arm's middle net is that arm's parallel follower.

    `secondary_off` declares `T1 —SEC_SW— D3 —SEC_12V— C11`, and `C13` stands on
    the same `SEC_12V` rail while no path names it.  The rail table would hand it
    to whichever part is nearer the anchor (here `D3`/`R9`), i.e. a general supply
    slot — exactly the seat the P5 page refused as
    ``seating U4.1 on side 'top' covers required pin C13.1``.  The rule under test
    reads it as `C11`'s follower on that declared net instead: the foot stands on
    `C11.1`'s outward ray, past `D3.1` on the chain's own direction, and the
    sampling host's body does not hold the decap's foot.
    """
    circuit = _decap_circuit()
    book = _decap_profiles()
    block = il.layout_island(
        circuit, _decap_subgraph(circuit), book,
        main_paths=[_declared_path(), _divider_path()],
    )
    d31, c111 = _seated(block, book, "C11", "1", "D3", "1")
    # The follower is seated on the arm's latter part (`C11`), not on the rail
    # table's nearer part.
    _c111_parent, c131 = _seated(block, book, "C13", "1", "C11", "1")

    # Both capacitors land on the chain's own direction, after the rectifier's
    # output foot — the causal reading of "the decap follows the chain".
    direction = _outward(block, book, "D3", "1")
    along_c111 = _along(c111, d31, direction)
    along_c131 = _along(c131, d31, direction)
    assert along_c111 > 1.0 and along_c131 > 1.0, (
        "the parallel decap is not on the declared chain's direction after "
        f"D3.1: along(C11.1)={along_c111:.1f}, along(C13.1)={along_c131:.1f}"
    )

    # The host's body must not hold the decap's own foot.  The production seat
    # refuses such a pose, so on a landed block this is a statement about where
    # `C13` was put: it is not standing in the seat `U4` needs.
    host = _part(block, "U4")
    body = il.pose_box(
        book["U"].body, rotation=int(host.rotation), mirror=bool(host.mirror),
        ox=host.x, oy=host.y,
    )
    x, y = c131
    assert body is not None and not (
        body[0] + TOL < x < body[2] - TOL and body[1] + TOL < y < body[3] - TOL
    ), f"C13.1 at {c131} is inside the host U4's body {body}"


def test_a_decap_the_chain_itself_names_is_not_projected_twice():
    """A decap written as a chain part is the chain's own arm, not a follower.

    ``T1 —SEC_SW— D3 —SEC_12V— C11 —SEC_GND— C13`` already projects the arm
    ``C11 —SEC_GND— C13``; reading `C13` again as a parallel follower of the
    `SEC_12V` arm would make it two arms' ``parts[1]`` and the seat refuses that
    by name.  A clean layout therefore proves the claim filter: only a decap no
    path names is a follower.
    """
    circuit = _decap_circuit()
    book = _decap_profiles()
    path = PresentationPath(
        id="secondary_off",
        chain=[
            "part:T1", "net:SEC_SW", "part:D3", "net:SEC_12V", "part:C11",
            "net:SEC_GND", "part:C13",
        ],
    )
    block = il.layout_island(
        circuit, _decap_subgraph(circuit), book, main_paths=[path],
    )
    _d31, c111 = _seated(block, book, "C11", "1", "D3", "1")
    _c112, c132 = _seated(block, book, "C13", "2", "C11", "2")
    # ...and the follower of the *claimed* decap is nobody: `C13` kept the arm
    # the chain itself states, and `C11.1` is still the chain's own middle foot.
    assert _along(c111, _d31, _outward(block, book, "D3", "1")) > 1.0


# ------------------------------------------------------- the negative controls


def test_a_net_first_chain_without_attachments_keeps_the_old_geometry():
    """The declaration form this batch does **not** consume keeps its old picture.

    A five-step ``net:part:net:part:net`` entry with no ``attachments`` adds
    nothing today (700H's reader is attachment-gated), and it must go on adding
    nothing: every origin and pose equals the same circuit laid out with no
    ``mainPaths`` at all.
    """
    net_first = PresentationPath(
        id="legacy",
        chain=["net:SEC_SW", "part:D3", "net:SEC_12V", "part:C11", "net:SEC_GND"],
    )
    with_path = _layout([net_first])
    without = _layout()
    assert [_part_key(part) for part in with_path.parts] == [
        _part_key(part) for part in without.parts
    ]


def _part_key(part):
    return (part.part_id, part.x, part.y, part.rotation, part.mirror)


# ------------------------------------------------------- refusals by name, 不静默


def test_a_chain_spanning_two_islands_is_refused_by_name():
    """An arm whose two parts sit on different islands cannot be seated here.

    Dropping it silently is exactly the defect this batch fixes, so the island
    that holds only one end must name the entry and the missing part.
    """
    circuit = _circuit(drop=("D3", "C11", "R9"))  # T1 alone keeps the island alive
    island = _subgraph(circuit)
    # The island this call lays out holds `D3` only — the other end (`T1`) is on
    # the island the same page draws elsewhere.
    elsewhere = il.IslandSubgraph(
        island_id="secondary",
        role="secondary",
        parts=("D3",),
        nets=tuple(
            il.IslandNet(
                net_id=net.net_id,
                pins=tuple(pin for pin in net.pins if pin.part_id == "D3"),
                crossing=net.crossing,
            )
            for net in island.nets
            if any(pin.part_id == "D3" for pin in net.pins)
        ),
        group="flyback",
    )
    full = _circuit()
    with pytest.raises(ValueError, match="is not on island"):
        il.layout_island(
            full, elsewhere, _profiles(), main_paths=[_declared_path()],
        )


def test_two_chains_ending_on_one_part_are_refused_by_name():
    """One foot carries exactly one series reading: the second arm is refused."""
    two = [
        PresentationPath(id="a", chain=["part:T1", "net:SEC_SW", "part:D3"]),
        PresentationPath(id="b", chain=["part:R9", "net:SEC_12V", "part:D3"]),
    ]
    with pytest.raises(ValueError, match="exactly one series reading"):
        _layout(two)


def test_a_two_step_part_first_chain_is_refused_by_name():
    """`part:T1 — net:SEC_SW` is not half a chain; it is a named refusal.

    A chain that stops on a net states no arm any reader here seats.  Until
    S1-H1 the length gate simply skipped it, so the declaration was accepted by
    the grammar and then dropped without a note.
    """
    with pytest.raises(ValueError, match="mainPaths entry 'off_switch'") as raised:
        _layout([PresentationPath(
            id="off_switch", chain=["part:T1", "net:SEC_SW"],
        )])
    message = str(raised.value)
    assert "part-first chain of 2 steps" in message
    assert "net 'SEC_SW'" in message


def test_a_four_step_part_first_chain_is_refused_at_its_tail_net():
    """The 4-step form seated its first arm and dropped `net:SEC_12V` in silence.

    That is the same defect one longer: the tail net is named now, and the
    refusal happens before the reader derives even the first arm — there is no
    half-read chain left to place.
    """
    with pytest.raises(ValueError, match="mainPaths entry 'half_chain'") as raised:
        _layout([PresentationPath(id="half_chain", chain=[
            "part:T1", "net:SEC_SW", "part:D3", "net:SEC_12V",
        ])])
    message = str(raised.value)
    assert "part-first chain of 4 steps" in message
    assert "net 'SEC_12V'" in message
    assert "dropped in silence" in message


def test_an_even_chain_wholly_on_another_island_is_not_refused_here():
    """The parity refusal is this picture's only when a chain part is here.

    Every island is handed the page's whole `mainPaths`; a chain on another
    island is that island's picture, exactly as for the arm gate below.  The
    refusal must not fire on the island that holds none of it.
    """
    circuit = _circuit()
    whole = _subgraph(circuit)
    elsewhere = il.IslandSubgraph(
        island_id="secondary",
        role="secondary",
        parts=("D3",),
        nets=tuple(
            il.IslandNet(
                net_id=net.net_id,
                pins=tuple(pin for pin in net.pins if pin.part_id == "D3"),
                crossing=net.crossing,
            )
            for net in whole.nets
            if any(pin.part_id == "D3" for pin in net.pins)
        ),
        group="flyback",
    )
    block = il.layout_island(
        circuit, elsewhere, _profiles(),
        main_paths=[PresentationPath(
            id="elsewhere", chain=["part:T1", "net:SEC_SW"],
        )],
    )
    assert [part.part_id for part in block.parts] == ["D3"]


# ------------------------------------------------- cycle attribution, 键名不错位


def test_a_cycle_formed_by_chain_arms_is_named_main_paths_entries():
    """A ring of part-first chain arms is a `mainPaths` statement (S1-H2).

    `_series_order` used to hard-code `seriesBranches entries` even though its
    parent map was built from chain arms as well, so the refusal pointed at a
    document key the page never wrote.  The entry is reachable from a page: two
    part-first arms pointing at each other make the ring.
    """
    with pytest.raises(ValueError) as raised:
        _layout([
            PresentationPath(id="forward", chain=[
                "part:D3", "net:SEC_12V", "part:C11",
            ]),
            PresentationPath(id="back", chain=[
                "part:C11", "net:SEC_12V", "part:D3",
            ]),
        ])
    message = str(raised.value)
    assert "form a cycle" in message
    assert "mainPaths entry" in message
    assert "seriesBranches entries" not in message


def test_a_series_branches_cycle_keeps_its_historical_wording():
    """The fix attributes a cycle, it does not rename `seriesBranches`.

    A pure `seriesBranches` ring keeps the exact sentence it had (only the
    source word is derived now), so no existing refusal text shifts.
    """
    circuit = _circuit()
    with pytest.raises(ValueError) as raised:
        il.layout_island(
            circuit, _subgraph(circuit), _profiles(),
            series=[
                SeriesBranch(id="a", from_net="SEC_SW", to_net="SEC_SW",
                             parts=("R9", "D3"), middle_net="SEC_SW"),
                SeriesBranch(id="b", from_net="SEC_SW", to_net="SEC_SW",
                             parts=("D3", "R9"), middle_net="SEC_SW"),
            ],
        )
    assert str(raised.value).startswith("seriesBranches entries ")


def test_a_derived_decap_arm_carries_its_own_neutral_source():
    """The parallel follower was written under no key, so it names none (S1-H2).

    A refusal about a derived decap arm may not attribute it to `mainPaths` (the
    document never wrote that arm) or to `seriesBranches`; it names the derived
    source instead.
    """
    circuit = _decap_circuit()
    subgraph = _decap_subgraph(circuit)
    book = _decap_profiles()
    chain_arms = il._part_first_arms([_declared_path()], subgraph)
    derived = il._parallel_decap_arms(
        chain_arms, tuple(chain_arms), [_declared_path()],
        facts=il._facts(subgraph, circuit, book),
        subgraph=subgraph, book=book, circuit=circuit, anchor="T1",
    )
    assert derived, "the fixture no longer derives a decap follower"
    assert all(arm.derived for arm in derived)
    assert {il._arm_name(arm) for arm in derived} == {"derived decap arm"}


# ------------------------------- the decap row walk computes its own sign (S4-H1)
#
# `place_service_tree` walks the second member of a decap row along its own axis,
# and the walk needs to know **which side** of the row it grows on (`_row_sign`).
# Until S4-H1 the call stood *after* the walk's `while`, so the very first part
# whose ladder index is not zero read `sign` before it had ever been assigned;
# every later part silently inherited the previous part's side.  The fixtures
# below are the audit's shape, driven through the public `layout_island` entry.


def _row_walk_profiles() -> dict[str, SymbolProfile]:
    """One host symbol and one plain two-pin symbol for both capacitors.

    Sharing the symbol is load-bearing: the row's slot order is then decided by
    the value alone (`100n` sorts before `220uF/25V`), while breadth-first order
    hands the placer the 220uF part first — exactly the pass that used to read
    an unset `sign`.
    """
    return {
        "IC6": _profile("IC6", (-30.0, -40.0, 30.0, 40.0), (
            ("1", (-50.0, 30.0), "left"),
            ("2", (-50.0, 20.0), "left"),
            ("3", (-50.0, 10.0), "left"),
            ("4", (-50.0, 0.0), "left"),
            ("5", (-50.0, -10.0), "left"),
            ("6", (-50.0, -20.0), "left"),
        )),
        "P": _profile("P", (-10.0, -20.0, 10.0, 20.0), (
            ("1", (0.0, 50.0), "up"),
            ("2", (0.0, -50.0), "down"),
        )),
    }


def _row_walk_circuit(decaps: tuple[str, ...] = ("220uF/25V", "100n")) -> CircuitSpec:
    """The host's supply pin, with one or two rail-return parts hanging off it."""
    parts = [{"id": "U1", "symbolRef": "IC6", "value": "MCU"}]
    supply = ["U1.1"]
    ground: list[str] = []
    for index, value in enumerate(decaps, start=1):
        parts.append({"id": f"C{index}", "symbolRef": "P", "value": value})
        supply.append(f"C{index}.1")
        ground.append(f"C{index}.2")
    return CircuitSpec.from_dict({
        "kind": "boardwise-circuit-spec", "specVersion": 1,
        "parts": parts,
        "nets": [
            {"id": "SEC_12V", "class": "power", "members": supply},
            {"id": "SEC_GND", "class": "gnd", "members": ground},
        ],
    })


def _row_walk_subgraph(circuit: CircuitSpec) -> il.IslandSubgraph:
    return il.IslandSubgraph(
        island_id="power_stage",
        role="secondary",
        parts=tuple(part.id for part in circuit.parts),
        nets=tuple(
            il.IslandNet(
                net_id=net.id,
                pins=tuple(
                    il.IslandPin(
                        part_id=member.partition(".")[0],
                        pin=member.partition(".")[2],
                    )
                    for member in net.members
                ),
                crossing=False,
            )
            for net in circuit.nets
        ),
        group="flyback",
    )


def test_the_first_decap_row_pass_reads_a_sign_of_its_own():
    """S4-H1: the second member of a row is walked, not refused and not crashed.

    The ladder is ``[C2, C1]`` (value order) but breadth-first order is
    ``[C1, C2]``, so `C1` is the ladder's second member and the first part the
    placer walks.  The public entry must lay the island out; both feet must leave
    `U1.1` on its own direction at the same lead, with the row walk separating
    them across it (before S4-H1 this call raised `UnboundLocalError`).
    """
    circuit = _row_walk_circuit()
    book = _row_walk_profiles()
    block = il.layout_island(circuit, _row_walk_subgraph(circuit), book)

    assert {part.part_id for part in block.parts} == {"U1", "C1", "C2"}
    supply = _tip(block, book, "U1", "1")
    direction = _outward(block, book, "U1", "1")
    feet = {part_id: _tip(block, book, part_id, "1") for part_id in ("C1", "C2")}
    leads = [_along(foot, supply, direction) for foot in feet.values()]
    assert min(leads) > 0.0, f"a decap foot is behind U1.1's own direction: {leads}"
    assert max(leads) - min(leads) < TOL, (
        f"the two decaps were not walked at one lead: {leads}"
    )
    offsets = sorted(_off_axis(foot, supply, direction) for foot in feet.values())
    assert offsets[0] < TOL, f"the row's first member is off its own ray: {offsets}"
    assert offsets[1] > 1.0, (
        "the second member did not get its own row offset — the walk did not run: "
        f"{offsets}"
    )


def test_a_single_decap_on_the_supply_pin_still_takes_the_ray():
    """The one-member control: no row walk, so the old seat is untouched.

    S4-H1 is only about the *second* member's walk; a single decap has ladder
    index zero and must keep standing on `U1.1`'s outward ray exactly as before.
    """
    circuit = _row_walk_circuit(("100n",))
    book = _row_walk_profiles()
    block = il.layout_island(circuit, _row_walk_subgraph(circuit), book)

    assert {part.part_id for part in block.parts} == {"U1", "C1"}
    _seated(block, book, "C1", "1", "U1", "1")


#: The legal flyback page's 19 placements, captured from the pre-fix module
#: (`island_id`, part, x, y, rotation, mirror).  The sign hoist must not move any
#: of them.
FLYBACK_GOLDEN = [
    ["bridge", "T1", 455.0, 65.0, 0.0, False],
    ["bridge", "U5", 600.0, 65.0, 0.0, False],
    ["control", "C10", 185.0, 350.0, 0.0, True],
    ["control", "R10", 140.0, 350.0, 0.0, False],
    ["feedback", "R7", 510.0, 350.0, 0.0, False],
    ["feedback", "R8", 685.0, 345.0, 0.0, True],
    ["feedback", "R9", 455.0, 350.0, 0.0, True],
    ["feedback", "U4", 605.0, 345.0, 0.0, False],
    ["primary", "C5", 140.0, 225.0, 90.0, False],
    ["primary", "C6", 195.0, 35.0, 90.0, False],
    ["primary", "D1", 140.0, 175.0, 270.0, False],
    ["primary", "Q1", 140.0, 125.0, 0.0, False],
    ["primary", "R15", 140.0, 270.0, 270.0, False],
    ["primary", "R3", 78.0, 225.0, 90.0, False],
    ["primary", "R4", 140.0, 80.0, 270.0, False],
    ["primary", "R5", 197.0, 80.0, 270.0, False],
    ["secondary", "C11", 860.0, 95.0, 90.0, True],
    ["secondary", "C13", 880.0, 38.0, 0.0, True],
    ["secondary", "D3", 935.0, 95.0, 0.0, False],
]


def _flyback_library() -> dict[str, SymbolProfile]:
    payload = json.loads(
        (SPECS / "flyback_uc3845.library.json").read_text(encoding="utf-8")
    )
    return {
        profile.symbol_ref: profile
        for profile in (SymbolProfile.from_dict(entry) for entry in payload["profiles"])
    }


def test_the_legal_flyback_drawing_keeps_every_origin_and_pose():
    """The real page is the invariant: 19 parts, same origin/rotation/mirror.

    On the flyback the second decap stands past `DECAP_ROW_CAP`, so the walk
    itself never moves; what this pins is that computing the row's sign earlier
    changes nothing for a drawing that already reads correctly.  The golden was
    read off the pre-fix module, so a fix that moved any legal part would show
    up here rather than in a reviewer's eye.
    """
    circuit = CircuitSpec.load(SPECS / "flyback_uc3845.circuit.json")
    presentation = PresentationSpec.load(SPECS / "flyback_uc3845.presentation.json")
    page = il.island_page(circuit, presentation, _flyback_library())

    rows = sorted(
        [
            [block.island_id, part.part_id, part.x, part.y, part.rotation, part.mirror]
            for block in page.blocks
            for part in block.parts
        ]
    )
    assert len(rows) == 19, f"the page no longer places 19 parts: {len(rows)}"
    assert rows == FLYBACK_GOLDEN
