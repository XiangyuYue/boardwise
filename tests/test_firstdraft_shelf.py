"""C1: the first rung seats a unique core's pin-to-ground parts by its pins.

The fixture is an independent, hand-written symbol: a five-pin host with
three right-facing pins and two left-facing pins.  Every resistor is a free
two-terminal part with its pin 1 on one host signal pin and pin 2 on the
external ground.  The declared order deliberately differs from both name order
and host pin order so the declared stable append is what the test measures.
"""

from __future__ import annotations

from functools import lru_cache

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.layoutplan import LayoutPlan
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolProfile
from boardwise.engines import drawcompiler as dc
from boardwise.engines import readability as rd


PITCH = 50.0
GAP = 40.0

# Circuit order is also the module declaration order.  It is not sorted:
# R2 precedes R1 on host pin 1 and R5 precedes R6 on host pin 4.
ORDER = ["U1", "R5", "R2", "R6", "R1", "R4", "R7", "R3"]
RESISTORS = ORDER[1:]

HOST_PROFILE = {
    "symbolRef": "IC",
    "title": "IC",
    "body": [-30.0, -30.0, 30.0, 30.0],
    "pins": [
        {"number": "1", "name": "A", "tip": [50.0, 20.0],
         "direction": "right", "length": 10.0},
        {"number": "2", "name": "B", "tip": [50.0, 0.0],
         "direction": "right", "length": 10.0},
        {"number": "3", "name": "C", "tip": [50.0, -20.0],
         "direction": "right", "length": 10.0},
        {"number": "4", "name": "D", "tip": [-50.0, 0.0],
         "direction": "left", "length": 10.0},
        {"number": "5", "name": "E", "tip": [-50.0, -20.0],
         "direction": "left", "length": 10.0},
    ],
    "source": "independent hand-written test symbol; not from a sample",
}

RES_PROFILE = {
    "symbolRef": "RES",
    "title": "RES",
    "body": [-20.0, -5.0, 20.0, 5.0],
    "pins": [
        {"number": "1", "name": "S", "tip": [-30.0, 0.0],
         "direction": "left", "length": 10.0},
        {"number": "2", "name": "R", "tip": [30.0, 0.0],
         "direction": "right", "length": 10.0},
    ],
    "source": "independent hand-written test symbol; not from a sample",
}

SIGNAL_NETS = [
    {"id": "S1", "class": "signal", "members": ["U1.1", "R2.1", "R1.1"]},
    {"id": "S2", "class": "signal", "members": ["U1.2", "R3.1"]},
    {"id": "S3", "class": "signal", "members": ["U1.3", "R4.1"]},
    {"id": "S4", "class": "signal", "members": ["U1.4", "R5.1", "R6.1"]},
    {"id": "S5", "class": "signal", "members": ["U1.5", "R7.1"]},
]
GROUND = {
    "id": "GND", "class": "gnd",
    "members": [f"{part}.2" for part in RESISTORS],
}

# Expected origins relative to U1 and the pose of every placed part.
EXPECTED = {
    "R2": (120.0, 20.0, 0.0, False),     # pin 1: first declared, host row
    "R1": (120.0, 70.0, 0.0, False),     # pin 1: appended upward
    "R3": (120.0, -30.0, 0.0, False),    # pin 2: pitched clear of pin 1
    "R4": (120.0, -80.0, 0.0, False),    # pin 3: next pitch down
    "R5": (-120.0, 0.0, 0.0, True),      # pin 4: first declared, host row
    "R6": (-120.0, 50.0, 0.0, True),     # pin 4: appended upward
    "R7": (-120.0, -50.0, 0.0, True),    # pin 5: left column
}


def _document(*, free_parts: tuple[str, ...] = ()):
    parts = [
        {"id": part, "symbolRef": "IC" if part == "U1" else "RES",
         "value": part}
        for part in ORDER
    ]
    module = {"id": "BLK", "core": "U1", "parts": list(ORDER)}
    if free_parts:
        module["freeParts"] = list(free_parts)
    circuit = CircuitSpec.from_dict(
        {"parts": parts, "nets": [*SIGNAL_NETS, GROUND]}
    )
    presentation = PresentationSpec.from_dict(
        {"grammarRef": "mixed-island", "modules": [module]}
    )
    profiles = {
        "IC": SymbolProfile.from_dict(HOST_PROFILE),
        "RES": SymbolProfile.from_dict(RES_PROFILE),
    }
    return circuit, presentation, profiles


@lru_cache(maxsize=4)
def _compile(free_parts: tuple[str, ...] = ()) -> dc.CompileResult:
    circuit, presentation, profiles = _document(free_parts=free_parts)
    budget = dc.CompileBudget(
        page_box=(0.0, 0.0, 1170.0, 825.0),
        min_candidates=1,
        max_candidates=1,
        spacing_ladder=(1.0,),
        lane=PITCH,
        time_budget_s=20.0,
    )
    return dc.compile(circuit, presentation, profiles, budget)


@lru_cache(maxsize=4)
def _plan(free_parts: tuple[str, ...] = ()) -> LayoutPlan:
    result = _compile(free_parts)
    assert result.ok, [failure.detail for failure in result.failures]
    assert not result.truncated
    assert len(result.candidates) == 1
    return result.candidates[0]


def _origins(
    plan: LayoutPlan, host_id: str = "U1"
) -> dict[str, tuple[float, float]]:
    host = plan.part(host_id)
    assert host is not None
    return {
        part.part_id: (part.x - host.x, part.y - host.y)
        for part in plan.parts
    }


def _part(plan: LayoutPlan, part_id: str):
    found = plan.part(part_id)
    assert found is not None, part_id
    return found


def _pin_tip(part, profile: dict, number: str) -> tuple[float, float]:
    pin = next(item for item in profile["pins"] if item["number"] == number)
    x, y = pin["tip"]
    if part.mirror:
        x = -x
    rotation = int(round(part.rotation)) % 360
    for _ in range(rotation // 90):
        x, y = -y, x
    return (part.x + x, part.y + y)


def _pin_direction(
    profile: dict, number: str, rotation: float, mirror: bool = False
) -> str:
    pin = next(item for item in profile["pins"] if item["number"] == number)
    direction = pin["direction"]
    if mirror:
        direction = {"left": "right", "right": "left"}.get(direction, direction)
    order = ["right", "up", "left", "down"]
    return order[(order.index(direction) + int(round(rotation)) // 90) % 4]


def _component(plan: LayoutPlan, net: str) -> set[tuple[float, float]]:
    """Vertices connected by the plan's wires of one net."""
    parent: dict[tuple[float, float], tuple[float, float]] = {}

    def find(point):
        while parent.setdefault(point, point) != point:
            parent[point] = parent[parent[point]]
            point = parent[point]
        return point

    def union(left, right):
        parent[find(left)] = find(right)

    for segment in plan.segments:
        if segment.net != net:
            continue
        points = [(round(x, 6), round(y, 6)) for x, y in segment.points]
        for point in points:
            find(point)
        for left, right in zip(points, points[1:]):
            union(left, right)
    return set(parent)


def test_compile_ok_and_positions_exact() -> None:
    plan = _plan()
    origins = _origins(plan)
    assert origins["U1"] == (0.0, 0.0)
    assert set(origins) == set(ORDER)
    for part_id, (x, y, rotation, mirror) in EXPECTED.items():
        assert origins[part_id] == (x, y), part_id
        placed = _part(plan, part_id)
        assert placed.rotation == rotation, part_id
        assert placed.mirror is mirror, part_id


def test_compile_wires_the_declared_netlist() -> None:
    plan = _plan()
    for net in SIGNAL_NETS:
        vertices = _component(plan, net["id"])
        tips = []
        for member in net["members"]:
            part_id, pin = member.split(".")
            placed = _part(plan, part_id)
            profile = HOST_PROFILE if part_id == "U1" else RES_PROFILE
            tips.append(_pin_tip(placed, profile, pin))
        assert all(
            (round(x, 6), round(y, 6)) in vertices for x, y in tips
        ), (net["id"], net["members"])
        roots = {(x, y) for x, y in tips}
        # Every listed pin of this net is on one wire component; no other
        # signal net's pins are needed to join them.
        reachable = set()
        todo = [next(iter(roots))]
        adjacency: dict[tuple[float, float], set[tuple[float, float]]] = {}
        for segment in plan.segments:
            if segment.net != net["id"]:
                continue
            points = [(round(x, 6), round(y, 6)) for x, y in segment.points]
            for left, right in zip(points, points[1:]):
                adjacency.setdefault(left, set()).add(right)
                adjacency.setdefault(right, set()).add(left)
        while todo:
            point = todo.pop()
            if point in reachable:
                continue
            reachable.add(point)
            todo.extend(adjacency.get(point, ()))
        assert roots <= reachable, (net["id"], roots - reachable)


def test_shared_end_faces_the_host_and_columns_align() -> None:
    plan = _plan()
    u1 = _part(plan, "U1")
    right = {"R2", "R1", "R3", "R4"}
    left = {"R5", "R6", "R7"}
    for part_id in right:
        placed = _part(plan, part_id)
        # pin 1 (the shared signal end) points left, at the host's right pins.
        assert _pin_direction(
            RES_PROFILE, "1", placed.rotation, placed.mirror
        ) == "left"
        signal = _pin_tip(placed, RES_PROFILE, "1")
        ground = _pin_tip(placed, RES_PROFILE, "2")
        host_pin = {"R2": "1", "R1": "1", "R3": "2", "R4": "3"}[part_id]
        host = _pin_tip(u1, HOST_PROFILE, host_pin)
        assert signal[0] - host[0] == GAP
        assert ground[0] - signal[0] == 60.0
        assert ground[0] > signal[0]
    for part_id in left:
        placed = _part(plan, part_id)
        assert _pin_direction(
            RES_PROFILE, "1", placed.rotation, placed.mirror
        ) == "right"
        signal = _pin_tip(placed, RES_PROFILE, "1")
        ground = _pin_tip(placed, RES_PROFILE, "2")
        host_pin = {"R5": "4", "R6": "4", "R7": "5"}[part_id]
        host = _pin_tip(u1, HOST_PROFILE, host_pin)
        assert host[0] - signal[0] == GAP
        assert signal[0] - ground[0] == 60.0
        assert ground[0] < signal[0]
    # One vertical column line for each side's unique shared ends.
    assert {_pin_tip(_part(plan, p), RES_PROFILE, "1")[0] for p in right} == {
        u1.x + 50.0 + GAP
    }
    assert {_pin_tip(_part(plan, p), RES_PROFILE, "1")[0] for p in left} == {
        u1.x - 50.0 - GAP
    }


def test_same_pin_declaration_appends_upward_without_renaming() -> None:
    plan = _plan()
    origins = _origins(plan)
    # Declared R2 before R1 on host pin 1; R5 before R6 on host pin 4.
    assert origins["R2"] == (120.0, 20.0)
    assert origins["R1"] == (120.0, 20.0 + PITCH)
    assert origins["R5"] == (-120.0, 0.0)
    assert origins["R6"] == (-120.0, PITCH)
    # Name order would have put R1 (alphabetically first) at the host row.
    assert origins["R2"][1] < origins["R1"][1]
    assert origins["R5"][1] < origins["R6"][1]


def test_pin_order_is_kept_and_does_not_cross() -> None:
    plan = _plan()
    origins = _origins(plan)
    # Right side: host pins 1,2,3 are at y 20,0,-20 (pin order, top to
    # bottom); their attachment rows must stay in that order.
    assert origins["R2"][1] > origins["R3"][1] > origins["R4"][1]
    # Left side: host pin 4 is above pin 5; their rows keep that order.
    assert origins["R5"][1] > origins["R7"][1]
    # Pitch is derived from the tallest attached box + the existing channel.
    assert origins["R2"][1] - origins["R3"][1] == PITCH
    assert origins["R3"][1] - origins["R4"][1] == PITCH
    assert origins["R5"][1] - origins["R7"][1] == PITCH


def test_declared_free_parts_keep_the_old_shelf() -> None:
    # modules[].freeParts is the engineer's explicit free declaration: the new
    # path must not consume it, so the old name-sorted shelf stays.
    plan = _plan(tuple(RESISTORS))
    origins = _origins(plan)
    assert all(origins[part][1] < -30.0 for part in RESISTORS)
    assert [origins[part][0] for part in sorted(RESISTORS)] == sorted(
        origins[part][0] for part in RESISTORS
    )
    assert len({origins[part][1] for part in RESISTORS}) == 1


TALL_PROFILE = {
    "symbolRef": "CAP2",
    "title": "CAP2",
    "body": [-20.0, -25.0, 20.0, 25.0],
    "pins": RES_PROFILE["pins"],
    "source": "independent hand-written tall box; 50 units high",
}


def _pitch_plan(
    *,
    with_tall: bool = False,
    omit_module: str | None = None,
    reverse_pins: bool = False,
) -> tuple[LayoutPlan, dict[str, SymbolProfile], dict[str, list[str]]]:
    order = list(ORDER)
    signals = [
        {"id": "S1", "class": "signal",
         "members": ["U1.1", "R2.1", "R1.1"]},
        {"id": "S2", "class": "signal", "members": ["U1.2", "R3.1"]},
        {"id": "S3", "class": "signal", "members": ["U1.3", "R4.1"]},
        {"id": "S4", "class": "signal", "members": ["U1.4", "R5.1", "R6.1"]},
        {"id": "S5", "class": "signal", "members": ["U1.5", "R7.1"]},
    ]
    ground = [f"{part}.2" for part in order[1:]]
    host_ref = "ICR" if reverse_pins else "IC"
    symbol = {"U1": host_ref, "C1": "CAP2"}
    if with_tall:
        order.append("C1")
        signals[0]["members"].append("C1.1")
        ground.append("C1.2")
    parts = [
        {"id": part, "symbolRef": symbol.get(part, "RES"), "value": part}
        for part in order
    ]
    nets = [*signals, {"id": "GND", "class": "gnd", "members": ground}]
    module_parts = [part for part in order if part != omit_module]
    circuit = CircuitSpec.from_dict({"parts": parts, "nets": nets})
    presentation = PresentationSpec.from_dict({
        "grammarRef": "mixed-island",
        "modules": [{"id": "BLK2", "core": "U1", "parts": module_parts}],
    })
    host_profile = dict(HOST_PROFILE)
    if reverse_pins:
        host_profile.update(
            symbolRef="ICR", title="ICR",
            pins=list(reversed(HOST_PROFILE["pins"])),
        )
    profiles = {
        host_ref: SymbolProfile.from_dict(host_profile),
        "RES": SymbolProfile.from_dict(RES_PROFILE),
        "CAP2": SymbolProfile.from_dict(TALL_PROFILE),
    }
    result = dc.compile(
        circuit,
        presentation,
        profiles,
        dc.CompileBudget(
            page_box=(0.0, 0.0, 1170.0, 825.0),
            min_candidates=1,
            max_candidates=1,
            spacing_ladder=(1.0,),
            time_budget_s=20.0,
        ),
    )
    assert result.ok, [failure.detail for failure in result.failures]
    assert not result.truncated
    assert len(result.candidates) == 1
    by_name = {net["id"]: list(net["members"]) for net in nets}
    return result.candidates[0], profiles, by_name


def _assert_derived_netlist(
    plan: LayoutPlan,
    profiles: dict[str, SymbolProfile],
    nets: dict[str, list[str]],
) -> None:
    derived = rd.derive_netlist(plan, profiles)
    all_pins = {pin for members in nets.values() for pin in members}
    assert set(derived.pin_group) == all_pins
    assert derived.wired_pins == all_pins
    for net, members in nets.items():
        expected = tuple(sorted(members))
        for pin in members:
            assert derived.group_of(pin) == expected, (
                net, pin, derived.group_of(pin)
            )
    assert derived.conductor_pins
    assert derived.segment_conductors


def test_default_lane_append_preserves_rows_and_expands_only_new_tall_row() -> None:
    before, profiles, nets = _pitch_plan()
    after, profiles_after, nets_after = _pitch_plan(with_tall=True)
    old = _origins(before, "U1")
    new = _origins(after, "U1")
    # Small equal-height parts take one full default lane (60), not the old
    # global height+channel round-to-nearest value (50).
    assert old["R2"][0] == old["R1"][0]
    assert old["R1"][1] - old["R2"][1] == dc.LANE
    assert old["R2"][1] > old["R3"][1] > old["R4"][1]
    # Appending a 50-high box expands its new row to ceil(50+40)=90 only.
    assert new["C1"][1] - old["R1"][1] == 90.0
    assert all(new[part] == origin for part, origin in old.items())
    _assert_derived_netlist(before, profiles, nets)
    _assert_derived_netlist(after, profiles_after, nets_after)


def test_incomplete_module_keeps_the_old_shelf() -> None:
    plan, profiles, nets = _pitch_plan(omit_module="R5")
    origins = _origins(plan, "U1")
    free = set(origins) - {"U1"}
    # The incomplete module is not a licence to consume its free parts: the
    # generic shelf remains one row below the host, in name order.
    assert len({origins[part][1] for part in free}) == 1
    assert all(origins[part][1] < origins["U1"][1] - 30.0 for part in free)
    assert [origins[part][0] for part in sorted(free)] == sorted(
        origins[part][0] for part in free
    )
    _assert_derived_netlist(plan, profiles, nets)


def test_physical_pin_geometry_orders_columns_when_numbers_reverse() -> None:
    plan, _, _ = _pitch_plan(reverse_pins=True)
    origins = _origins(plan, "U1")
    assert origins["R2"][1] > origins["R3"][1] > origins["R4"][1]
    assert origins["R5"][1] > origins["R7"][1]
