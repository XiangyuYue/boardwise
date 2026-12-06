from dataclasses import replace

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPose, pose_box
from boardwise.engines import islandlayout, readability
from test_530f_gate_tolerance import _flyback
from test_700h_chain_attachments import RIGHT, _circuit, _plan, _profile, _profiles, _spec, _subgraph


def _power_stage(*, mirror_allowed):
    circuit, original, profiles = _flyback()
    power = "T1 Q1 R5 D3 C11 C13 R7 R8 R9 U4 U5".split()
    document = original.to_jsonable()
    document["islands"] = [
        {"id": "power", "role": "bridge", "parts": power},
        {"id": "other", "role": "control", "parts": [
            part.id for part in circuit.parts if part.id not in power
        ]},
    ]
    document["mainPaths"] = [{
        "id": "divider",
        "chain": ["net:SEC_12V", "part:R7", "net:FB_SENSE", "part:R8", "net:SEC_GND"],
        "attachments": [{"part": "U4", "pin": "1", "side": "top"}],
    }]
    spec = PresentationSpec.from_dict(document)
    if not mirror_allowed:
        key = circuit.part("U4").symbol_ref
        profile = profiles[key]
        profiles[key] = replace(profile, poses=[
            pose for pose in profile.poses if pose != SymbolPose(90, True)
        ])
    graph = next(g for g in islandlayout.island_subgraphs(circuit, spec) if g.island_id == "power")
    block = islandlayout.layout_island(circuit, graph, profiles, main_paths=spec.main_paths)
    return block.plan(), profiles


def test_same_side_alternative_leaves_the_rectifier_and_capacitor_feet_exposed():
    plan, profiles = _power_stage(mirror_allowed=True)
    placed = next(p for p in plan.parts if p.part_id == "U4")
    xmin, ymin, xmax, ymax = pose_box(
        profiles[placed.symbol_ref].body, rotation=placed.rotation, mirror=placed.mirror,
        ox=placed.x, oy=placed.y,
    )
    derived = readability.derive_netlist(plan, profiles)
    for member in ("C13.2", "D3.2"):
        x, y = derived.pin_points[member]
        assert not (xmin < x < xmax and ymin < y < ymax), member
    for pair in ({"C11.1", "R7.1"}, {"R7.2", "U4.1"}, {"D3.2", "T1.4"}):
        assert any(pair <= set(pins) for pins in derived.conductor_pins.values())


def test_all_occupied_poses_refuse_with_the_path_host_and_obstructed_foot():
    with pytest.raises(islandlayout.IslandAttachmentError, match=r"divider.*U4\.1.*(C13\.2|D3\.2)"):
        _power_stage(mirror_allowed=False)


def test_clean_attached_divider_keeps_its_original_pose():
    placed = next(p for p in _plan(RIGHT).parts if p.part_id == "U4")
    assert (placed.rotation, placed.mirror) == (90, False)


def _seat_with_probe(x, *, net, attachments, cathode):
    document = _circuit().to_jsonable()
    document["parts"].append({"id": "J1", "symbolRef": "TESTPOINT", "value": "probe"})
    next(n for n in document["nets"] if n["id"] == net)["members"].append("J1.1")
    circuit = CircuitSpec.from_dict(document)
    graph = replace(_subgraph(circuit), parts=("U4", "R7", "R8", "J1"))
    profiles = _profiles()
    profiles["TESTPOINT"] = _profile("TESTPOINT", None, [("1", (0, 0), "right")])
    profiles["U_REF"] = _profile(
        "U_REF", (-20, -20, 20, 20),
        [("A", (-50, 0), "left"), cathode, ("REF", (0, 40), "up")],
        poses=[SymbolPose(90, False)],
    )
    origins = {"R7": (-40, 85), "R8": (-40, -85), "U4": (0, 0), "J1": (x, 0)}
    poses = {"R7": SymbolPose(270, False), "R8": SymbolPose(270, False),
             "U4": SymbolPose(90, False), "J1": SymbolPose(0, False)}

    islandlayout._seat_attachments(
        _spec(attachments).main_paths, facts=islandlayout._facts(graph, circuit, profiles),
        subgraph=graph, book=profiles, circuit=circuit, origins=origins, poses=poses,
        anchor="R7", budget=islandlayout.IslandBudget(),
    )
    return origins["J1"][0] - origins["U4"][0]


@pytest.mark.parametrize("tip_x,covered", [(30, True), (40, False)])
def test_body_after_the_side_branch_shift_checks_the_interior_and_keeps_the_edge(tip_x, covered):
    # U4.K coincides with a divider foot before the 20-unit shift along +x.
    params = dict(net="VOUT", attachments=RIGHT, cathode=("K", (35, 40), "up"))
    if covered:
        with pytest.raises(islandlayout.IslandAttachmentError, match=r"U4\.REF.*J1\.1"):
            _seat_with_probe(tip_x, **params)
    else:
        assert _seat_with_probe(tip_x, **params) == 20


def test_another_declared_tap_uses_its_final_seat():
    # The second tapping foot starts inside U4 and moves to the trunk after U4.
    assert _seat_with_probe(
        0, net="FB_SENSE", attachments=[*RIGHT, {"part": "J1", "pin": "1", "side": "left"}],
        cathode=("K", (50, 0), "right"),
    ) == -40
