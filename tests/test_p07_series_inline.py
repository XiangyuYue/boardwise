"""P07: an isolated, explicitly declared series arm reads along its host pin.

The tracked fixture ``input_declared.json`` carries the same circuit and
profiles twice: once with a declared ``seriesBranches`` arm and once with the
undeclared ``first`` presentation whose historical geometry is pinned.  The
declared arm is a narrow, completely isolated contract: only when every
condition of ``_inline_series_direction`` holds may the two arms be seated on
the unturned host pin's outward axis; every other document must abstain and
keep its old geometry.
"""
import copy
import json
import math
from pathlib import Path

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolProfile
from boardwise.engines import drawcompiler as dc
from boardwise.engines import readability

FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "docs" / "verification" / "p07-inline-1222" / "input_declared.json"
)
#: Baseline of the undeclared presentation at base 7a7970f: it must not move
#: a single coordinate when the declared-only mechanism is present.
FIRST_GEOMETRY = "57c335e6ecdf73739af2c172bb94a352fa25ec81fa1e93a77d9b77985238c22c"
INLINE_GEOMETRY = "706493cb5c71ea0e32297dcbcc227038d5f82dd94fd9575500c7aebdc358ca18"


def _load():
    data = json.loads(FIXTURE.read_text("utf-8"))
    circuit = CircuitSpec.from_dict(data["circuit"])
    declared = PresentationSpec.from_dict(data["presentation"])
    first = PresentationSpec.from_dict(data["first_presentation"])
    profiles = {
        key: SymbolProfile.from_dict(value)
        for key, value in data["profiles"].items()
    }
    budget = dc.CompileBudget(
        page_box=tuple(float(v) for v in data["page_box"]),
        min_candidates=data["compile_budget"]["min_candidates"],
        max_candidates=data["compile_budget"]["max_candidates"],
        spacing_ladder=tuple(data["compile_budget"]["spacing_ladder"]),
        time_budget_s=data["compile_budget"]["time_budget_s"],
    )
    return data, circuit, declared, first, profiles, budget


def _compile(circuit, presentation, profiles, budget):
    return dc.compile(circuit, presentation, profiles, budget)


def _s22_first_segment_ok(points, tip, outward):
    """First leg leaves the pin tip strictly outwards with positive length.

    ``points`` is the conductor polyline (a list of ``(x, y)`` points), ``tip``
    the pin tip, ``outward`` the pin's page-space outward unit axis.  The leg
    adjacent to the endpoint that coincides with the tip must be collinear with
    ``outward`` and point the same way with a positive length.
    """
    pts = [tuple(p) for p in points]
    tol = 1e-6
    for index in (0, len(pts) - 1):
        if len(pts) < 2:
            break
        if math.dist(pts[index], tip) > tol:
            continue
        adj = pts[1] if index == 0 else pts[-2]
        delta = (adj[0] - tip[0], adj[1] - tip[1])
        return (
            delta[0] * outward[0] + delta[1] * outward[1] > tol
            and abs(delta[0] * outward[1] - delta[1] * outward[0]) <= tol
        )
    return False


def _rotate(vec, degrees):
    theta = math.radians(degrees)
    c, s = round(math.cos(theta)), round(math.sin(theta))
    return (vec[0] * c - vec[1] * s, vec[0] * s + vec[1] * c)


_PIN_AXIS = {
    "left": (-1.0, 0.0), "right": (1.0, 0.0),
    "up": (0.0, -1.0), "down": (0.0, 1.0),
}


def _pin_geometry(plan, profiles):
    """Page-space tip and outward axis for every pin of every placed part."""
    out = {}
    for part in plan.parts:
        profile = profiles[part.symbol_ref]
        for pin in profile.pins:
            tip = _rotate((pin.tip[0], pin.tip[1]), part.rotation)
            axis = _rotate(_PIN_AXIS[pin.direction], part.rotation)
            if part.mirror:
                tip = (-tip[0], tip[1])
                axis = (-axis[0], axis[1])
            out[f"{part.part_id}.{pin.number}"] = {
                "tip": (round(part.x + tip[0], 6), round(part.y + tip[1], 6)),
                "outward": (round(axis[0], 6), round(axis[1], 6)),
                "direction": pin.direction,
            }
    return out


def _net_members(circuit):
    out = {}
    for net in circuit.nets:
        key = tuple(sorted(net.members))
        for member in key:
            out[member] = key
    return out


def _pin_net(circuit):
    out = {}
    for net in circuit.nets:
        for member in net.members:
            out[member] = net.id
    return out


def _segments_by_net(plan):
    out = {}
    for segment in plan.segments:
        out.setdefault(segment.net, []).append([tuple(p) for p in segment.points])
    return out


def _gate(plan, circuit, presentation, profiles, page_box):
    result = readability.check(
        plan, circuit, presentation, profiles,
        grammar_checker=dc.check_grammar, page_box=page_box,
    )
    grammar = dc.check_grammar(plan, circuit, presentation, profiles)
    return result, grammar


def test_s22_predicate_and_historical_hook_is_a_live_negative_control():
    straight = [(0.0, 0.0), (10.0, 0.0)]
    assert _s22_first_segment_ok(straight, (0.0, 0.0), (1.0, 0.0))
    assert _s22_first_segment_ok(
        list(reversed(straight)), (10.0, 0.0), (-1.0, 0.0)
    )
    # The same first leg with the outward axis rotated a quarter turn is a
    # perpendicular entry (or an opposite one) and must not count.
    assert not _s22_first_segment_ok(straight, (0.0, 0.0), (0.0, 1.0))
    assert not _s22_first_segment_ok(straight, (0.0, 0.0), (0.0, -1.0))
    assert not _s22_first_segment_ok(straight, (0.0, 0.0), (-1.0, 0.0))
    # zero-length first leg is not "straight out".
    assert not _s22_first_segment_ok([(0.0, 0.0), (0.0, 0.0)], (0.0, 0.0), (1.0, 0.0))

    data, circuit, _declared, first, profiles, budget = _load()
    compiled = _compile(circuit, first, profiles, budget)
    assert compiled.ok and compiled.candidates
    plan = compiled.candidates[0]
    pins = _pin_geometry(plan, profiles)
    segments = _segments_by_net(plan)
    out_points = segments["OUT"][0]
    # The undeclared historical candidate is the hook: at both OUT ends the
    # first leg is perpendicular to that pin's own outward axis, so both fail.
    for pin_id in ("U1.1", "R1.1"):
        assert not _s22_first_segment_ok(
            out_points, pins[pin_id]["tip"], pins[pin_id]["outward"]
        ), pin_id


def test_declared_isolated_arm_runs_inline_along_the_host_pin_axis():
    data, circuit, declared, _first, profiles, budget = _load()
    compiled = _compile(circuit, declared, profiles, budget)
    assert compiled.ok is True
    assert len(compiled.candidates) == 1
    plan = compiled.candidates[0]

    gate, grammar = _gate(
        plan, circuit, declared, profiles, tuple(data["page_box"])
    )
    assert gate.hard_violations == []
    assert gate.grammar_findings == []
    assert grammar == []
    assert gate.soft_metrics["crossings"] == 0.0
    assert gate.soft_metrics["bends"] == 1.0
    assert gate.soft_metrics["wire_length"] <= 150.0

    # Pin audit: every actual pin of the placed profiles, connected exactly as
    # the declared netlist says, no NC and no unmentioned pin.
    netlist = readability.derive_netlist(plan, profiles)
    pins = _pin_geometry(plan, profiles)
    declared_groups = _net_members(circuit)
    assert len(pins) == 5
    assert set(pins) == {"U1.1", "R1.1", "R1.2", "R2.1", "R2.2"}
    assert sorted(netlist.wired_pins) == sorted(pins)
    for pin_id in pins:
        assert netlist.pin_group.get(pin_id) == declared_groups.get(pin_id), pin_id
    assert not [pin for pin in pins if pin not in declared_groups]  # no NC
    assert not [pin for pin in pins if pin not in netlist.pin_group]

    # Inline and chain order: OUT and MID are single straight horizontal legs,
    # and the five pins share one y axis in the declared chain order.
    segments = _segments_by_net(plan)
    for net_id in ("OUT", "MID"):
        assert len(segments[net_id]) == 1, net_id
        points = segments[net_id][0]
        assert len(points) == 2, net_id
        assert abs(points[0][1] - points[1][1]) <= 1e-6, net_id
        assert abs(points[0][0] - points[1][0]) > 1e-6, net_id
    ordered = ("U1.1", "R1.1", "R1.2", "R2.1", "R2.2")
    pin_net = _pin_net(circuit)
    assert len({round(pins[pin_id]["tip"][1], 6) for pin_id in ordered}) == 1
    xs = [pins[pin_id]["tip"][0] for pin_id in ordered]
    assert all(left < right for left, right in zip(xs, xs[1:])), xs

    # Every pin leaves its tip along its own outward axis (S-22).  The outward
    # vectors come from each profile's pin direction and the placed rotation.
    for pin_id in ordered:
        net_id = pin_net[pin_id]
        assert net_id in ("OUT", "MID", "GND")
        points = segments[net_id][0]
        assert _s22_first_segment_ok(
            points, pins[pin_id]["tip"], pins[pin_id]["outward"]
        ), pin_id
        assert pins[pin_id]["direction"] in ("left", "right")

    # Fingerprint recorded for the report; quality is asserted by the checks
    # above, not by this value.
    assert isinstance(plan.geometry_sha256(), str)


def test_undeclared_first_presentation_keeps_its_historical_geometry():
    data, circuit, _declared, first, profiles, budget = _load()
    compiled = _compile(circuit, first, profiles, budget)
    assert compiled.ok is True
    assert len(compiled.candidates) == 1
    plan = compiled.candidates[0]
    assert plan.geometry_sha256() == FIRST_GEOMETRY
    assert plan.geometry_sha256() != INLINE_GEOMETRY
    # It is history, not an inline arm: never silently deduces a relation.
    assert dc._inline_series_direction(circuit, first, profiles) is None


@pytest.mark.parametrize(
    "mutate",
    [
        lambda presentation: presentation["modules"][0].update(
            {"branchOrder": ["R1", "R2"]}
        ),
        lambda presentation: presentation.update(
            {"sidePreferences": {"output": "left"}}
        ),
        lambda presentation: presentation.setdefault("labelPolicy", {}).update(
            {"stub": "straight"}
        ),
    ],
    ids=("module-branch-order", "conflicting-reading-side", "label-policy-bound"),
)
def test_declared_out_of_contract_variants_abstain(mutate):
    data, circuit, declared, _first, profiles, budget = _load()
    rewritten = copy.deepcopy(data["presentation"])
    mutate(rewritten)
    variant = PresentationSpec.from_dict(rewritten)
    assert variant != declared
    assert dc._inline_series_direction(circuit, variant, profiles) is None

    compiled = _compile(circuit, variant, profiles, budget)
    assert compiled.ok is True
    assert len(compiled.candidates) == 1
    assert compiled.candidates[0].geometry_sha256() != INLINE_GEOMETRY


def test_left_facing_host_inlines_the_chain_to_the_left():
    data, circuit, declared, _first, profiles, budget = _load()
    mirrored_profiles = copy.deepcopy(data["profiles"])
    host = mirrored_profiles["IC1"]
    host["body"] = [-40, -5, 10, 5]
    host["pins"][0]["tip"] = [-50, 0]
    host["pins"][0]["direction"] = "left"
    left_profiles = {
        key: SymbolProfile.from_dict(value)
        for key, value in mirrored_profiles.items()
    }

    assert dc._inline_series_direction(circuit, declared, left_profiles) == (-1.0, 0.0)
    compiled = _compile(circuit, declared, left_profiles, budget)
    assert compiled.ok is True
    assert len(compiled.candidates) == 1
    plan = compiled.candidates[0]
    page_box = tuple(data["page_box"])
    gate, grammar = _gate(plan, circuit, declared, left_profiles, page_box)
    assert gate.hard_violations == []
    assert gate.grammar_findings == []
    assert grammar == []

    pins = _pin_geometry(plan, left_profiles)
    ordered = ("U1.1", "R1.1", "R1.2", "R2.1", "R2.2")
    assert len({round(pins[pin_id]["tip"][1], 6) for pin_id in ordered}) == 1
    xs = [pins[pin_id]["tip"][0] for pin_id in ordered]
    assert all(left > right for left, right in zip(xs, xs[1:])), xs
    parts = {part.part_id: part for part in plan.parts}
    assert parts["U1"].x > parts["R1"].x > parts["R2"].x

    segments = _segments_by_net(plan)
    pin_net = _pin_net(circuit)
    for pin_id in ordered:
        points = segments[pin_net[pin_id]][0]
        assert _s22_first_segment_ok(
            points, pins[pin_id]["tip"], pins[pin_id]["outward"]
        ), pin_id
    for net_id in ("OUT", "MID"):
        points = segments[net_id][0]
        assert len(points) == 2 and abs(points[0][1] - points[1][1]) <= 1e-6
