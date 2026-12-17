"""717F: a local label and a flag share one corridor, not two blind owners.

The MCU page states BOOT0_N as paired local labels.  The label carrier booked
only its thin run, while the host prints the label's attribute box and the
neighbouring VCC flag had already taken that room.  The fix books the same
attribute box the carrier pass will print (``_reserve_local_label_box``) and
lets a vertical flag lead ask the existing S-22 lateral selector for a clear
column when another net's reserved lane crosses the straight one.
"""

from dataclasses import replace
import json
from pathlib import Path

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPose
from boardwise.engines import drawcompiler as dc
from boardwise.engines import readability
from boardwise.engines.drawapply import load_library

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ".tmp_068d1/inputs/mcu/boardwise"
FIXTURE = ROOT / "tests/fixtures/drawapply/library.json"


def test_generic_label_box_booking_blocks_a_foreign_flag_room():
    # No MCU name, part or coordinate: a label at an arbitrary far point claims
    # its attribute-box cells; the existing strict flag-room ruler refuses a
    # foreign glyph in that room and accepts the same glyph without the claim.
    router = dc._Router(
        grid=5.0, residue=(0.0, 0.0), boxes=[],
        bounds=(0.0, 0.0, 800.0, 800.0),
    )
    taken: dict[tuple[float, float], str] = {}
    cells = dc._reserve_local_label_box(
        router, "SIG", (40.0, 40.0), (-1.0, 0.0), (45.0, 40.0),
        "U9", [], taken, {(45.0, 40.0)},
    )
    assert cells, "a native local label must claim a name-box corridor"
    for cell in cells:
        taken[cell] = "SIG"
    held = (min(c[0] for c in cells), min(c[1] for c in cells),
            max(c[0] for c in cells), max(c[1] for c in cells))
    router.reserved = taken
    router.reserved_exempt = "PWR"
    room = dc._flag_room(router, [], (0.0, 0.0, 800.0, 800.0), set())
    router.reserve_strict = True
    assert not room(held, held), "strict flag room must see the label box"
    router.reserve_strict = False
    assert room(held, held), "the claim is the only reason the room was refused"


def _compile_mcu():
    circuit = CircuitSpec.load(SOURCE / "circuit.json")
    raw = json.loads((SOURCE / "presentation.json").read_text(encoding="utf-8-sig"))
    raw["textPlacement"] = "native-attr"
    raw["localLabelObligations"] = [
        {"nets": ["BOOT0_N"], "note": "paired labels for the long signal"}
    ]
    presentation = PresentationSpec.from_dict(raw)
    book = load_library(SOURCE / "profiles.json")
    book["PWR-VCC_3V3"] = replace(
        load_library(FIXTURE)["PWR-OUT"],
        symbol_ref="PWR-VCC_3V3",
        source="tests/fixtures/drawapply/library.json::PWR-OUT fixture alias",
    )
    budget = dc.CompileBudget(page_box=(0, 0, 1170, 825))
    result = dc.compile(circuit, presentation, book, budget)
    return circuit, presentation, book, budget, result


def test_mcu_boot0_labels_and_vcc_flag_share_a_legal_corridor():
    circuit, presentation, book, budget, result = _compile_mcu()
    assert result.ok, [str(f) for f in result.failures]
    assert len(result.candidates) == 1
    plan = result.candidates[0]
    gate = readability.check(
        plan, circuit, presentation, book, page_box=budget.page_box
    )
    assert not plan.evidence.grammar_findings
    assert not gate.hard_violations
    assert not gate.grammar_findings

    # Exactly two labels, each on one short carrier that touches one pin.
    boot_labels = [label for label in plan.labels if label.net == "BOOT0_N"]
    assert len(boot_labels) == 2
    carriers = [seg for seg in plan.segments if seg.net == "BOOT0_N"]
    assert len(carriers) == 2
    pins = {"R2.1": (120.0, 625.0), "U1.12": (415.0, 625.0)}
    placed = {part.part_id: part for part in readability._placed_parts(plan, book)}
    touched = set()
    for seg in carriers:
        assert len(seg.points) == 2, seg.points
        stretch = abs(seg.points[1][0] - seg.points[0][0]) + abs(
            seg.points[1][1] - seg.points[0][1])
        assert 0.0 < stretch <= 2.0 * budget.grid, seg.points
        ends = {dc._key(p) for p in seg.points}
        hits = [pin for pin, point in pins.items() if dc._key(point) in ends]
        assert len(hits) == 1, (seg.points, hits)
        assert not (set(pins.values()) <= set(seg.points))
        touched.add(hits[0])
        part_id, _, token = hits[0].partition(".")
        placed_part = placed[part_id]
        pocket_pose = SymbolPose(placed_part.rotation, placed_part.mirror)
        escape = dc._pin_escape(book[placed_part.symbol_ref], token, pocket_pose)
        leg = (seg.points[1][0] - seg.points[0][0],
               seg.points[1][1] - seg.points[0][1])
        assert abs(leg[0] * escape[1] - leg[1] * escape[0]) <= 1e-9, (
            seg.points, escape)
        assert leg[0] * escape[0] + leg[1] * escape[1] >= budget.grid - 1e-9, (
            seg.points, escape)
        assert dc._key(seg.points[0]) == dc._key(pins[hits[0]])
    assert touched == set(pins)
    assert {dc._key((l.x, l.y)) for l in boot_labels} == {
        dc._key(seg.points[-1]) for seg in carriers
    }

    # C5.1 keeps a drawn VCC flag lead; it clears R2's body and preserves S-22.
    netlist = readability.derive_netlist(plan, book)
    c5_pin = netlist.pin_points["C5.1"]
    r2_body = placed["R2"].body
    assert r2_body is not None
    leads = [seg for seg in plan.segments
             if seg.net == "VCC_3V3" and c5_pin in seg.points]
    assert leads
    for seg in leads:
        assert readability._polyline_box_gap(seg.points, r2_body) >= 2.0
        points = seg.points
        assert len(points) >= 4
        assert abs(points[1][0] - c5_pin[0]) <= 1e-9
        direction = 1.0 if points[-1][1] > c5_pin[1] else -1.0
        first_leg = (points[1][1] - c5_pin[1]) * direction
        assert first_leg >= budget.grid - 1e-9
        assert first_leg < abs(points[-1][1] - c5_pin[1])
        assert abs(points[2][1] - points[1][1]) <= 1e-9
        assert abs(points[3][0] - points[2][0]) <= 1e-9
        assert abs(points[-1][1] - points[3][1]) <= 1e-9

    # Netlist and untouched-pin accounting stay exactly as declared.
    expected = {net.id: set(net.members) for net in circuit.nets}
    expected["GND"].add("U1.63")
    expected["VCC_3V3"].add("U1.64")
    joined = set().union(*expected.values())
    for net in circuit.nets:
        for pin in net.members:
            assert set(netlist.group_of(pin)) == expected[net.id], (net.id, pin)
    assert set(netlist.wired_pins) == joined
    assert len(netlist.wired_pins) == 28
    unused = set(netlist.pin_points) - joined
    assert len(unused) == 52
    for pin in unused:
        assert set(netlist.group_of(pin)) == {pin}
        assert not netlist.names_of(pin)
    assert set(netlist.group_of("R2.1")) == {"R2.1", "U1.12"}
    assert set(netlist.group_of("U1.12")) == {"R2.1", "U1.12"}
