"""A second foot on the tap side must not land on the divider trunk."""

import pytest

from boardwise.core.symbolprofile import SymbolPose
from boardwise.engines import islandlayout, readability
from test_700h_chain_attachments import _circuit, _profile, _profiles, _spec, _subgraph, _tip


def _layout(side, cathode_y):
    circuit = _circuit()
    profiles = _profiles()
    profiles["U_REF"] = _profile(
        "U_REF", (-20, -20, 20, 20),
        (("A", (-50, 0), "left"), ("K", (cathode_y, 40), "up"),
         ("REF", (0, 40), "up")),
        poses=[SymbolPose(0, False), SymbolPose(90, False), SymbolPose(270, False)],
    )
    spec = _spec([{"part": "U4", "pin": "REF", "side": side}])
    block = islandlayout.layout_island(
        circuit, _subgraph(circuit), profiles, main_paths=spec.main_paths,
    )
    return block.plan(), profiles


@pytest.mark.parametrize("side,sign", [("right", 1), ("left", -1)])
def test_sibling_pin_forces_a_real_midpoint_branch(side, sign):
    plan, profiles = _layout(side, 35)
    a = _tip(plan, profiles, "R7", "2")
    b = _tip(plan, profiles, "R8", "1")
    tap = _tip(plan, profiles, "U4", "REF")
    middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    assert (tap[0] - middle[0]) * sign > 0
    assert tap[1] == pytest.approx(middle[1])
    actual = [set(map(tuple, segment.points)) for segment in plan.segments
              if segment.net == "FB_SENSE"]
    assert len(actual) == 3
    for tip in (a, b, tap):
        assert {tip, middle} in actual
    assert [(j.x, j.y) for j in plan.junctions if j.net == "FB_SENSE"] == [middle]
    wiring = readability.derive_netlist(plan, profiles)
    assert set(wiring.group_of("U4.REF")) == {"U4.REF", "R7.2", "R8.1"}
    assert set(wiring.group_of("U4.K")) == {"U4.K"}


def test_a_coincident_foreign_pin_cannot_be_seated():
    with pytest.raises(islandlayout.IslandAttachmentError, match=r"U4\.K.*FB_SENSE"):
        _layout("right", 0)
