"""D: simple free pin-to-ground attachments get a real outward first grid step.

Hand-written symbols only: a horizontal three-pin host with three free
resistors on pin 1, one on pin 2 and two on pin 3.  Every attachment's other
end is on the external ground and every shared end faces its host pin.
"""

from __future__ import annotations

from functools import lru_cache

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolProfile
from boardwise.engines import drawcompiler as dc
from boardwise.engines import readability as rd


GRID = 5.0
ORDER = ["U1", "R1", "R2", "R3", "R4", "R5", "R6"]
RESISTORS = ORDER[1:]
HOST = {
    "symbolRef": "IC",
    "title": "IC",
    "body": [-30.0, -30.0, 30.0, 30.0],
    "pins": [
        {"number": "1", "name": "A", "tip": [50.0, 20.0],
         "direction": "right", "length": 10.0},
        {"number": "2", "name": "B", "tip": [50.0, -20.0],
         "direction": "right", "length": 10.0},
        {"number": "3", "name": "C", "tip": [-50.0, 0.0],
         "direction": "left", "length": 10.0},
    ],
    "source": "independent hand-written test symbol; not from a sample",
}
RES = {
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
SIGNALS = [
    {"id": "S1", "class": "signal",
     "members": ["U1.1", "R1.1", "R2.1", "R3.1"]},
    {"id": "S2", "class": "signal", "members": ["U1.2", "R4.1"]},
    {"id": "S3", "class": "signal",
     "members": ["U1.3", "R5.1", "R6.1"]},
]
GROUND = {
    "id": "GND", "class": "gnd",
    "members": [f"{part}.2" for part in RESISTORS],
}
VECTORS = {
    "left": (-1.0, 0.0), "right": (1.0, 0.0),
    "up": (0.0, -1.0), "down": (0.0, 1.0),
}


def _document(*, labels: bool = False, free_parts: bool = False):
    parts = [
        {"id": part, "symbolRef": "IC" if part == "U1" else "RES",
         "value": part}
        for part in ORDER
    ]
    module = {"id": "BLK", "core": "U1", "parts": list(ORDER)}
    if free_parts:
        module["freeParts"] = list(RESISTORS)
    presentation = {
        "grammarRef": "mixed-island", "modules": [module],
        "labelPolicy": {"highFanout": "wire"},
    }
    if labels:
        presentation["localLabelObligations"] = [
            {"nets": ["S1"], "note": "label control"}
        ]
    return (
        CircuitSpec.from_dict(
            {"parts": parts, "nets": [*SIGNALS, GROUND]}
        ),
        PresentationSpec.from_dict(presentation),
        {
            "IC": SymbolProfile.from_dict(HOST),
            "RES": SymbolProfile.from_dict(RES),
        },
    )


@lru_cache(maxsize=4)
def _compile(labels: bool = False, free_parts: bool = False):
    circuit, presentation, profiles = _document(
        labels=labels, free_parts=free_parts,
    )
    budget = dc.CompileBudget(
        page_box=(0.0, 0.0, 1170.0, 825.0),
        min_candidates=1,
        max_candidates=1,
        spacing_ladder=(1.0,),
        time_budget_s=20.0,
    )
    return dc.compile(circuit, presentation, profiles, budget)


def _plan(labels: bool = False, free_parts: bool = False):
    result = _compile(labels, free_parts)
    assert result.ok, [failure.detail for failure in result.failures]
    assert not result.truncated
    assert len(result.candidates) == 1
    return result.candidates[0]


def _part(plan, part_id):
    found = plan.part(part_id)
    assert found is not None, part_id
    return found


def _profile_of(part_id):
    return HOST if part_id == "U1" else RES


def _pin_tip(part, number):
    pin = next(
        item for item in _profile_of(part.part_id)["pins"]
        if item["number"] == number
    )
    x, y = pin["tip"]
    if part.mirror:
        x = -x
    for _ in range(int(round(part.rotation)) // 90):
        x, y = -y, x
    return (part.x + x, part.y + y)


def _pin_vector(part, number):
    pin = next(
        item for item in _profile_of(part.part_id)["pins"]
        if item["number"] == number
    )
    dx, dy = VECTORS[pin["direction"]]
    if part.mirror:
        dx = -dx
    for _ in range(int(round(part.rotation)) // 90):
        dx, dy = -dy, dx
    return (dx, dy)


def _outward_steps(plan, net, member):
    part_id, number = member.split(".")
    part = _part(plan, part_id)
    tip = tuple(round(value, 6) for value in _pin_tip(part, number))
    vec = _pin_vector(part, number)
    steps = []
    for segment in plan.segments:
        if segment.net != net:
            continue
        points = [tuple(round(value, 6) for value in point)
                  for point in segment.points]
        for a, b in zip(points, points[1:]):
            for near, far in ((a, b), (b, a)):
                if near != tip:
                    continue
                dx, dy = far[0] - tip[0], far[1] - tip[1]
                along = dx * vec[0] + dy * vec[1]
                across = abs(dx * vec[1] - dy * vec[0])
                if along > 0.0 and across < 1e-6:
                    steps.append(along)
    return steps


def test_production_compile_wires_every_attachment_and_keeps_outward_first_step():
    plan = _plan()
    for net in SIGNALS:
        for member in net["members"]:
            steps = _outward_steps(plan, net["id"], member)
            assert steps, (net["id"], member)
            assert max(steps) >= GRID - 1e-6, (net["id"], member, steps)
    for net in SIGNALS:
        derived = rd.derive_netlist(
            plan, {"IC": SymbolProfile.from_dict(HOST),
                   "RES": SymbolProfile.from_dict(RES)}
        )
        expected = tuple(sorted(net["members"]))
        for member in net["members"]:
            assert derived.pin_group[member] == expected, member
        carriers = {
            conductor for conductor, pins in derived.conductor_pins.items()
            if any(member in pins for member in net["members"])
        }
        assert len(carriers) == 1, (net["id"], carriers)
        assert set(derived.conductor_pins[next(iter(carriers))]) == set(
            net["members"]
        ), net["id"]


def test_three_same_pin_attachments_do_not_share_a_vertical_hit_on_the_tip():
    plan = _plan()
    # Same-pin rows are distinct; every pin gets its own one-grid stem, so
    # no pin's first run is the vertical column through other pins' tips.
    for member in ("U1.1", "R1.1", "R2.1", "R3.1"):
        steps = _outward_steps(plan, "S1", member)
        assert steps == [GRID], (member, steps)
    assert plan is not None


def test_label_control_gets_no_stem():
    plan = _plan(labels=True)
    # S1 is named by the presentation, so it is not a wire signal; the
    # compiler must keep its label path (whose own short name stubs are all
    # one grid or less) and must not add a wire stem for it.
    labels = [label for label in plan.labels if label.net == "S1"]
    assert labels, "the label control must still draw S1's labels"
    for segment in plan.segments:
        if segment.net != "S1":
            continue
        a, b = segment.points[0], segment.points[-1]
        assert abs(b[0] - a[0]) + abs(b[1] - a[1]) <= GRID + 1e-6, segment


def _straight_compile():
    parts = [{"id": "U1", "symbolRef": "IC", "value": "U1"},
             {"id": "R1", "symbolRef": "RES", "value": "R1"}]
    circuit = CircuitSpec.from_dict({
        "parts": parts,
        "nets": [
            {"id": "S1", "class": "signal", "members": ["U1.1", "R1.1"]},
            {"id": "GND", "class": "gnd", "members": ["R1.2"]},
        ],
    })
    presentation = PresentationSpec.from_dict({
        "grammarRef": "mixed-island",
        "modules": [{"id": "BLK", "core": "U1",
                     "parts": ["U1", "R1"]}],
        "labelPolicy": {"highFanout": "wire"},
    })
    straight_host = dict(HOST)
    straight_host["pins"] = [HOST["pins"][0]]
    profiles = {"IC": SymbolProfile.from_dict(straight_host),
                "RES": SymbolProfile.from_dict(RES)}
    budget = dc.CompileBudget(
        page_box=(0.0, 0.0, 1170.0, 825.0),
        min_candidates=1, max_candidates=1,
        spacing_ladder=(1.0,), time_budget_s=20.0,
    )
    return dc.compile(circuit, presentation, profiles, budget)


def test_aligned_straight_control_stays_one_unsplit_segment():
    result = _straight_compile()
    assert result.ok, [failure.detail for failure in result.failures]
    plan = result.candidates[0]
    segments = [segment for segment in plan.segments if segment.net == "S1"]
    assert len(segments) == 1, segments
    tips = {
        tuple(round(v, 6) for v in _pin_tip(_part(plan, member.split(".")[0]),
                                             member.split(".")[1]))
        for member in ("U1.1", "R1.1")
    }
    assert set(segments[0].points) == tips
