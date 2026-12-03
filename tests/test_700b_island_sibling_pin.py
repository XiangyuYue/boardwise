"""700B: a boundary stub may not run through a sibling pin of its own part.

The gap these tests pin (700A, P5 `isolation_transformer`, T1):

* `islandlayout._name_one_net` already refuses a stub that runs over a
  **foreign pin tip** (`foreign_tips`, built from `field.pins`), and
  `SymbolProfile` profiles are allowed to state pins whose `length` is unknown —
  P5's profiles state `length = null` for every pin.
* `islandlayout._field` dropped such a pin **before** it appended the tip to
  `field.pins` (`if axis is None or not pin.length: continue`), so on P5
  `field.pins` was empty, `foreign_tips` was empty, and the guard could not fire.
* `SEC_SW` therefore left `T1.S1` at `(0,-60)` straight down for one stub length
  and ended at `(0,-90)`, running through the **same part's** `T1.S2` at
  `(0,-80)` — a net the spec keeps apart.  The gate read it as
  `netlist-partition-mismatch` + `undeclared-junction`, and the vertical stub as
  `name-row-vertical`.

Everything here is a **synthesized, in-memory** circuit/presentation/profile
book: no `.tmp` container, no real project export, no production fixture.  The
assertions are read from the produced plan and from `readability`, i.e. the
production ruler, never from coordinates this test picks.
"""

from __future__ import annotations

import math

from boardwise.core import textmetrics as tm
from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.layoutplan import LayoutSource
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile
from boardwise.engines import islandlayout as il
from boardwise.engines import readability

#: The sibling gap the fixture states: well inside one stub length.
SIBLING_GAP = 20.0


def _symbol(ref: str, body, pins) -> SymbolProfile:
    """A profile whose pins all have an **unknown** length, like P5's own."""
    return SymbolProfile(
        symbol_ref=ref,
        title=ref,
        body=body,
        pins=[
            SymbolPin(
                number=number, tip=(x, y), name=number, direction=direction,
                length=None,
            )
            for number, x, y, direction in pins
        ],
        poses=[SymbolPose(rotation=0)],
    )


def _transformer(width: float, first: float, second: float) -> SymbolProfile:
    """T1: two secondary pins on one vertical line, the lower one the sibling."""
    return _symbol(
        "T_700B",
        (-width, -50.0, width, 50.0),
        (
            ("S1", 0.0, first, "down"),
            ("S2", 0.0, second, "down"),
        ),
    )


def _diode() -> SymbolProfile:
    return _symbol(
        "D_700B", (-10.0, -10.0, 10.0, 10.0),
        (("1", 0.0, 20.0, "up"), ("2", 0.0, -20.0, "down")),
    )


def _inputs(width: float = 50.0, first: float = -60.0, second: float = -80.0):
    circuit = CircuitSpec.from_dict({
        "kind": "boardwise-circuit-spec",
        "specVersion": 1,
        "parts": [
            {"id": "T1", "symbolRef": "T_700B"},
            {"id": "D1", "symbolRef": "D_700B"},
        ],
        "nets": [
            {"id": "SEC_SW", "class": "signal", "members": ["T1.S1", "D1.1"]},
            {"id": "SEC_GND", "class": "signal", "members": ["T1.S2", "D1.2"]},
        ],
    })
    presentation = PresentationSpec.from_dict({
        "kind": "boardwise-presentation-spec",
        "specVersion": 1,
        "modules": [
            {"id": "iso", "parts": ["T1"], "core": "T1"},
            {"id": "sec", "parts": ["D1"], "core": "D1"},
        ],
        "islands": [
            {"id": "iso", "parts": ["T1"], "role": "bridge", "name": "iso",
             "group": "iso", "owner": "T1", "kind": "core"},
            {"id": "sec", "parts": ["D1"], "role": "secondary", "name": "sec",
             "group": "sec", "owner": "D1", "kind": "core"},
        ],
    })
    book = {"T_700B": _transformer(width, first, second), "D_700B": _diode()}
    return circuit, presentation, book


def _layout(circuit, presentation, book):
    crossing = set(cross_island_nets(circuit, presentation.effective_islands()))
    island = next(
        item for item in presentation.effective_islands() if item.id == "iso"
    )
    subgraph = il.island_subgraph(circuit, island, crossing)
    block = il.layout_island(circuit, subgraph, book)
    plan = block.plan(source=LayoutSource(
        circuit_sha256=circuit.sha256(),
        presentation_sha256=presentation.sha256(),
    ))
    return block, plan


def cross_island_nets(circuit, islands):
    from boardwise.core.islands import cross_island_nets as _cross
    return _cross(circuit, islands)


def _pin_point(plan, profile, pin_number: str) -> tuple[float, float]:
    """A pin's tip on the page, from the profile's own tip and the plan's part."""
    part = next(item for item in plan.parts if item.part_id == "T1")
    pin = profile.pin(pin_number)
    assert pin is not None
    assert float(part.rotation) == 0.0 and not part.mirror
    return (part.x + pin.tip[0], part.y + pin.tip[1])


def _distance_to_run(point, run) -> float:
    """Point-to-segment distance, computed here so the code under test cannot mark
    its own homework."""
    (ax, ay), (bx, by) = run
    px, py = point
    dx, dy = bx - ax, by - ay
    span = dx * dx + dy * dy
    if span <= 1e-18:
        return math.dist(point, run[0])
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / span))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _runs(plan, net_id):
    return [
        (tuple(segment.points[index]), tuple(segment.points[index + 1]))
        for segment in plan.segments
        if segment.net == net_id
        for index in range(len(segment.points) - 1)
    ]


# --------------------------------------------------------------------- the gap


def test_a_sibling_pin_of_the_same_part_is_not_crossed() -> None:
    """T1.S1's boundary stub must not run through T1.S2, one stub away."""
    circuit, presentation, book = _inputs()
    block, plan = _layout(circuit, presentation, book)
    sibling = _pin_point(plan, book["T_700B"], "S2")
    # The fixture really states 700A's geometry: same x, one gap apart.
    first = _pin_point(plan, book["T_700B"], "S1")
    assert abs(first[0] - sibling[0]) <= 1e-9
    assert 0.0 < math.dist(first, sibling) <= il.IslandBudget().stub
    assert _runs(plan, "SEC_SW"), "the net must be drawn for this test to say anything"
    for run in _runs(plan, "SEC_SW"):
        assert _distance_to_run(sibling, run) > 1e-6, (
            f"the SEC_SW stub {run} runs through the sibling pin T1.S2 {sibling}"
        )


def test_the_two_secondary_pins_stay_in_their_own_partitions() -> None:
    """`derive_netlist` must keep the two nets apart and each named once."""
    circuit, presentation, book = _inputs()
    block, plan = _layout(circuit, presentation, book)
    derived = readability.derive_netlist(plan, book)
    assert derived.group_of("T1.S1") != derived.group_of("T1.S2")
    assert set(derived.names_of("T1.S1")) == {"SEC_SW"}
    assert set(derived.names_of("T1.S2")) == {"SEC_GND"}


def test_the_gate_reads_no_partition_junction_or_vertical_name() -> None:
    """The production ruler's verdict on the island, not this test's own."""
    circuit, presentation, book = _inputs()
    block, plan = _layout(circuit, presentation, book)
    checked = readability.check(
        plan, circuit, presentation, book,
        scope=readability.ReadabilityScope(
            parts=frozenset({"T1"}), check_page_locks=False,
        ),
    )
    kinds = [violation.kind for violation in checked.hard_violations]
    for refused in (
        readability.KIND_NETLIST_PARTITION,
        readability.KIND_UNDECLARED_JUNCTION,
        readability.KIND_NAME_ROW_VERTICAL,
    ):
        assert refused not in kinds, checked.hard_violations
    assert checked.ok, [violation.render() for violation in checked.hard_violations]


def test_the_boundary_name_is_carried_horizontally() -> None:
    """S-20, read off the host's own ruler (`textmetrics`), not a box shape."""
    circuit, presentation, book = _inputs()
    block, plan = _layout(circuit, presentation, book)
    segment = next(item for item in plan.segments if item.net == "SEC_SW")
    points = [tuple(point) for point in segment.points]
    runs = tm._straight_runs(points)
    assert runs, points
    a, b = max(runs, key=lambda run: math.dist(run[0], run[1]))
    assert abs(a[1] - b[1]) <= 1e-9, (
        f"the host would rotate this name: its longest run is vertical ({a}, {b})"
    )
    assert tm.wire_name_box(points, "SEC_SW") is not None


def test_an_island_with_no_clear_exit_is_refused_not_short_circuited() -> None:
    """A negative control: no clear way out is reported, and the least-damaging
    fallback may not pick the leg that shorts the sibling pin while an
    electrically clean one exists.

    The body is wide enough that every horizontal reach stays inside the part's
    own drawn extent and the lower pin sits exactly one stub length down, so the
    search finds no clear exit at all and must say so.
    """
    circuit, presentation, book = _inputs(width=200.0, first=-60.0, second=-90.0)
    block, plan = _layout(circuit, presentation, book)
    assert any(
        "no clear way out" in note and "SEC_SW" in note for note in block.notes
    ), block.notes
    sibling = _pin_point(plan, book["T_700B"], "S2")
    for run in _runs(plan, "SEC_SW"):
        assert _distance_to_run(sibling, run) > 1e-6, (
            f"the fallback shorted T1.S1 onto T1.S2 through {run}"
        )


# ------------------------------------------------- 700D: the leg's own extent


def _no_exit_notes(block) -> list[str]:
    return [
        note for note in block.notes
        if "no clear way out" in note and "SEC_SW" in note
    ]


def _label_bbox(plan, net_id):
    label = next(item for item in plan.labels if item.net == net_id)
    return tuple(round(value, 6) for value in label.bbox)


def test_700d_a_leg_from_the_parts_own_pin_is_not_blocked_by_its_own_extent() -> None:
    """700D: only key[4] stops seeing the attached part's own extent.

    Baseline (700B, ``islandlayout.py`` SHA ``534123b3…``) refuses **every** way
    out on this fixture — key[4] reads the leg's start, which is the part's own
    pin tip, as a crossing of that part's extent — so the answer that ships is
    the least-damaging fallback at reach 62 and the note says "no clear way out".
    After 700D that same 62 is **clear**: the note must go and **nothing may
    move**.  If key[5] were relaxed too (700C variant A, visually rejected) the
    name box would be free to sit inside the part and the stub would fall back to
    the first rung, which is what the geometry assertions below refuse.
    """
    circuit, presentation, book = _inputs()
    block, plan = _layout(circuit, presentation, book)
    assert _no_exit_notes(block) == [], _no_exit_notes(block)
    assert _runs(plan, "SEC_SW") == [((0.0, -60.0), (62.0, -60.0))]
    assert _label_bbox(plan, "SEC_SW") == (70.0, -65.0, 100.187449, -55.0)


def test_700d_the_negative_control_keeps_its_note_and_its_stub() -> None:
    """The name box still refuses to sit inside its own part (key[5], unchanged).

    On the 700B negative control every reach's name box lands inside the wide
    part's own footprint, so the honest note and the 30-long least-damaging
    answer must survive 700D.  This is the conservative half of the change: a
    variant that relaxes key[5] as well (A) loses the note here *and* shortens
    the positive stub, so this test is what keeps 700D from drifting into A.
    """
    circuit, presentation, book = _inputs(width=200.0, first=-60.0, second=-90.0)
    block, plan = _layout(circuit, presentation, book)
    assert len(_no_exit_notes(block)) == 1, block.notes
    assert _runs(plan, "SEC_SW") == [((0.0, -60.0), (30.0, -60.0))]
    assert _label_bbox(plan, "SEC_SW") == (38.0, -65.0, 68.187449, -55.0)


def test_700d_the_relaxed_leg_keeps_every_earlier_safety_property() -> None:
    """What 700B won may not be traded for one missing note.

    The two nets stay apart in `derive_netlist`, the name still rides a flat
    carrier (S-20, read off the host's own `textmetrics`), and the production
    ruler still finds no partition split, no undeclared junction and no vertical
    name row — i.e. relaxing the leg did not reopen the short the sibling pin
    guard closed.
    """
    circuit, presentation, book = _inputs()
    block, plan = _layout(circuit, presentation, book)
    derived = readability.derive_netlist(plan, book)
    assert derived.group_of("T1.S1") != derived.group_of("T1.S2")
    assert set(derived.names_of("T1.S1")) == {"SEC_SW"}
    assert set(derived.names_of("T1.S2")) == {"SEC_GND"}
    points = [
        tuple(point) for segment in plan.segments if segment.net == "SEC_SW"
        for point in segment.points
    ]
    runs = tm._straight_runs(points)
    assert runs, points
    a, b = max(runs, key=lambda run: math.dist(run[0], run[1]))
    assert abs(a[1] - b[1]) <= 1e-9, f"the name would be rotated: {a} -> {b}"
    checked = readability.check(
        plan, circuit, presentation, book,
        scope=readability.ReadabilityScope(
            parts=frozenset({"T1"}), check_page_locks=False,
        ),
    )
    kinds = [violation.kind for violation in checked.hard_violations]
    for refused in (
        readability.KIND_NETLIST_PARTITION,
        readability.KIND_UNDECLARED_JUNCTION,
        readability.KIND_NAME_ROW_VERTICAL,
    ):
        assert refused not in kinds, checked.hard_violations
    assert checked.ok, [violation.render() for violation in checked.hard_violations]
