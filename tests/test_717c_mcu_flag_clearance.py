"""717C: flag leads keep visible clearance from foreign part bodies.

The MCU case compiles end to end through the production ladder: the VCC_3V3
flag on C5.1 used to pull a 60-unit vertical lead at x=125 beside R2's body
(0.5 units away) even though zero-width box crossing and hard violations were
empty. The minimal counterexample exercises the same clearance ruler on an
unrelated geometry with no part names, nets or coordinates from that page.
"""

from dataclasses import replace
import json
from pathlib import Path

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.engines import drawcompiler as dc
from boardwise.engines import readability
from boardwise.engines.drawapply import load_library

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ".tmp_068d1/inputs/mcu/boardwise"
FIXTURE = ROOT / "tests/fixtures/drawapply/library.json"


def _compile_mcu():
    circuit = CircuitSpec.load(SOURCE / "circuit.json")
    presentation_data = json.loads(
        (SOURCE / "presentation.json").read_text(encoding="utf-8-sig")
    )
    presentation_data["textPlacement"] = "native-attr"
    presentation = PresentationSpec.from_dict(presentation_data)
    book = load_library(SOURCE / "profiles.json")
    fixture = load_library(FIXTURE)
    book["PWR-VCC_3V3"] = replace(
        fixture["PWR-OUT"],
        symbol_ref="PWR-VCC_3V3",
        source="tests/fixtures/drawapply/library.json::PWR-OUT fixture alias",
    )
    budget = dc.CompileBudget(page_box=(0, 0, 1170, 825))
    result = dc.compile(circuit, presentation, book, budget)
    return circuit, presentation, book, budget, result


def test_generic_lead_body_clearance_ruler():
    # A vertical lead beside a box: one unit is inside the two-unit visible
    # clearance, four units is not. Deliberately unrelated to the MCU page.
    tight = dc._lead_body_too_close(
        [(10.0, 0.0), (10.0, 40.0)], [(0.0, 8.0, 9.0, 30.0)]
    )
    clear = dc._lead_body_too_close(
        [(10.0, 0.0), (10.0, 40.0)], [(0.0, 8.0, 6.0, 30.0)]
    )
    assert tight is not None
    assert "1 units" in tight
    assert clear is None
    assert dc.LEAD_BODY_CLEARANCE >= 2.0


def test_generic_lateral_path_leaves_along_pin_axis_first():
    # S-22: any vertical flag lead shifted sideways must first run along the
    # pin's own axis for at least one grid step, then turn, never past anchor.
    for point, anchor in (((40.0, 20.0), (40.0, 80.0)),
                          ((40.0, 80.0), (40.0, 20.0))):
        path = dc._lateral_flag_path(point, anchor, 15.0, 5.0)
        assert path is not None and len(path) == 4
        direction = 1.0 if anchor[1] > point[1] else -1.0
        first_x = abs(path[1][0] - point[0]) <= 1e-9
        first_y = (path[1][1] - point[1]) * direction
        assert first_x and 5.0 - 1e-9 <= first_y < abs(anchor[1] - point[1])
        assert abs(path[2][1] - path[1][1]) <= 1e-9
        assert abs(path[3][0] - path[2][0]) <= 1e-9
        assert abs(path[3][1] - anchor[1]) <= 1e-9
        # The jog row stays between the pin and the original anchor.
        assert 0.0 < (path[2][1] - point[1]) * direction < abs(
            anchor[1] - point[1]
        )
    assert dc._lateral_flag_path((0.0, 0.0), (0.0, 5.0), 10.0, 5.0) is None


def test_mcu_flag_lead_clears_neighbour_body_and_keeps_netlist():
    circuit, presentation, book, budget, result = _compile_mcu()
    assert result.ok, [str(f) for f in result.failures]
    assert result.candidates, "MCU input must produce a production candidate"
    plan = result.candidates[0]
    gate = readability.check(
        plan, circuit, presentation, book, page_box=budget.page_box
    )
    assert not plan.evidence.grammar_findings
    assert not gate.hard_violations
    assert not gate.grammar_findings

    netlist = readability.derive_netlist(plan, book)
    declared = {pin for net in circuit.nets for pin in net.members}
    expected = {net.id: set(net.members) for net in circuit.nets}
    expected["GND"].add("U1.63")
    expected["VCC_3V3"].add("U1.64")
    joined = set().union(*expected.values())
    for net in circuit.nets:
        for pin in net.members:
            assert set(netlist.group_of(pin)) == expected[net.id], (net.id, pin)
    assert set(netlist.wired_pins) == joined
    unused = set(netlist.pin_points) - joined
    for pin in unused:
        assert set(netlist.group_of(pin)) == {pin}
        assert not netlist.names_of(pin)
    assert len(unused) == 52
    assert len(netlist.pin_points) == 80

    placed = {part.part_id: part for part in readability._placed_parts(plan, book)}
    c5_pin = netlist.pin_points["C5.1"]
    r2_body = placed["R2"].body
    assert r2_body is not None
    leads = [
        segment
        for segment in plan.segments
        if segment.net == "VCC_3V3" and c5_pin in segment.points
    ]
    assert leads, "C5.1 must still reach its VCC_3V3 flag by a drawn lead"
    for segment in leads:
        gap = readability._polyline_box_gap(segment.points, r2_body)
        assert gap >= 2.0, (segment.points, gap)
        points = segment.points
        # S-22: leave C5.1 along its own vertical pin axis first for at least
        # one router.grid before any lateral move; never overrun the anchor.
        assert len(points) >= 4, points
        assert abs(points[1][0] - c5_pin[0]) <= 1e-9, points
        direction = 1.0 if points[-1][1] > c5_pin[1] else -1.0
        first_leg = (points[1][1] - c5_pin[1]) * direction
        assert first_leg >= budget.grid - 1e-9, (points, budget.grid)
        assert first_leg < abs(points[-1][1] - c5_pin[1]), points
        assert abs(points[2][1] - points[1][1]) <= 1e-9, points
        assert abs(points[3][0] - points[2][0]) <= 1e-9, points
        assert abs(points[-1][1] - points[3][1]) <= 1e-9, points
    # The electrical reading stays separate: R2.1 is BOOT0_N, R2.2 is GND.
    assert "C5.1" in netlist.group_of("U1.64")
    assert "R2.1" not in netlist.group_of("C5.1")
    assert "R2.2" not in netlist.group_of("C5.1")
    assert set(netlist.group_of("R2.1")) == {"R2.1", "U1.12"}
    assert "R2.2" in netlist.group_of("C5.2")
