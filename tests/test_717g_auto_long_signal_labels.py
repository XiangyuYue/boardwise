"""717G: the S-09 over-bend signal route automatically becomes paired labels.

The original MCU presentation only states ``textPlacement: native-attr`` and
names no ``localLabelObligations``.  Its winner drew BOOT0_N as one continuous
wire with three bend changes (above S-09's single-root upper limit of two), so
the compiler derives the existing local-label expression for that net and
replays the SAME variant/reselection/fallback and 717F joint-corridor pipeline.
The short straight NRST_N control stays one continuous wire, and a generic
non-MCU counterexample proves the trigger is route structure, not a net name.
"""

from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile
from boardwise.engines import drawcompiler as dc
from boardwise.engines import readability
from boardwise.engines.drawapply import load_library

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ".tmp_068d1/inputs/mcu/boardwise"
FIXTURE = ROOT / "tests/fixtures/drawapply/library.json"


def _compile_original_mcu():
    circuit = CircuitSpec.load(SOURCE / "circuit.json")
    raw = json.loads((SOURCE / "presentation.json").read_text(encoding="utf-8-sig"))
    assert "localLabelObligations" not in raw
    raw["textPlacement"] = "native-attr"
    assert "localLabelObligations" not in raw
    presentation = PresentationSpec.from_dict(raw)
    book = load_library(SOURCE / "profiles.json")
    book["PWR-VCC_3V3"] = replace(
        load_library(FIXTURE)["PWR-OUT"],
        symbol_ref="PWR-VCC_3V3",
        source="tests/fixtures/drawapply/library.json::PWR-OUT fixture alias",
    )
    budget = dc.CompileBudget(page_box=(0, 0, 1170, 825))
    digest_before = presentation.sha256()
    result = dc.compile(circuit, presentation, book, budget)
    return circuit, presentation, book, budget, result, digest_before


def test_original_mcu_auto_labels_overbent_signal_and_keeps_short_wire():
    circuit, presentation, book, budget, result, digest_before = _compile_original_mcu()
    assert presentation.local_label_obligations == []
    assert presentation.sha256() == digest_before
    assert result.ok, [str(f) for f in result.failures]
    assert len(result.candidates) == 1
    plan = result.candidates[0]
    # The original presentation digest is retained and auditable on the plan.
    assert plan.source.presentation_sha256 == digest_before
    assert plan.source.circuit_sha256 == circuit.sha256()

    gate = readability.check(
        plan, circuit, presentation, book, page_box=budget.page_box
    )
    assert not plan.evidence.grammar_findings
    assert not plan.evidence.hard_violations
    assert not gate.hard_violations
    assert not gate.grammar_findings

    # Derived decision is recorded in notes and the countable fallback list.
    [fallback] = result.label_fallbacks
    assert fallback.net == "BOOT0_N"
    assert fallback.promised == "wire"
    assert fallback.stage == dc.AUTO_LOCAL_LABEL_STAGE
    assert "needs 3 bends" in fallback.reason, fallback.reason
    assert digest_before in fallback.note
    auto_notes = [
        note for note in plan.notes
        if note.startswith(dc.AUTO_LOCAL_LABEL_NOTE_PREFIX)
    ]
    assert len(auto_notes) == 1
    assert "BOOT0_N" in auto_notes[0] and "3 bends" in auto_notes[0]
    assert digest_before in auto_notes[0]
    assert "localLabelObligations" in auto_notes[0]

    # Exactly two labels on two short same-axis carriers, one pin each.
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
            seg.points[1][1] - seg.points[0][1]
        )
        assert 0.0 < stretch <= 2.0 * budget.grid, seg.points
        ends = {dc._key(point) for point in seg.points}
        hits = [pin for pin, point in pins.items() if dc._key(point) in ends]
        assert len(hits) == 1, (seg.points, hits)
        assert not (set(pins.values()) <= set(seg.points))
        touched.add(hits[0])
        part_id, _, token = hits[0].partition(".")
        placed_part = placed[part_id]
        pocket_pose = SymbolPose(placed_part.rotation, placed_part.mirror)
        escape = dc._pin_escape(book[placed_part.symbol_ref], token, pocket_pose)
        leg = (
            seg.points[1][0] - seg.points[0][0],
            seg.points[1][1] - seg.points[0][1],
        )
        assert abs(leg[0] * escape[1] - leg[1] * escape[0]) <= 1e-9, (
            seg.points, escape)
        assert leg[0] * escape[0] + leg[1] * escape[1] >= budget.grid - 1e-9, (
            seg.points, escape)
        assert dc._key(seg.points[0]) == dc._key(pins[hits[0]])
    assert touched == set(pins)
    assert {dc._key((label.x, label.y)) for label in boot_labels} == {
        dc._key(seg.points[-1]) for seg in carriers
    }
    # The old four-leg U wire is gone: no BOOT0_N conductor joins both pins.
    assert not any(
        set(pins.values()) <= {dc._key(point) for point in seg.points}
        for seg in plan.segments if seg.net == "BOOT0_N"
    )

    # Short straight control: NRST_N stays one continuous wire, unlabeled.
    nrst_segments = [seg for seg in plan.segments if seg.net == "NRST_N"]
    assert len(nrst_segments) == 1
    assert len(nrst_segments[0].points) == 2
    assert dc._route_bend_count(nrst_segments[0].points) == 0
    assert not [label for label in plan.labels if label.net == "NRST_N"]
    assert [item.net for item in result.label_fallbacks] == ["BOOT0_N"]

    # C5.1's VCC flag lead still keeps S-22 and visible clearance from R2.
    netlist = readability.derive_netlist(plan, book)
    c5_pin = netlist.pin_points["C5.1"]
    r2_body = placed["R2"].body
    assert r2_body is not None
    leads = [seg for seg in plan.segments
             if seg.net == "VCC_3V3" and c5_pin in seg.points]
    assert leads
    for seg in leads:
        assert readability._polyline_box_gap(seg.points, r2_body) >= 2.0
        r2_part = placed["R2"]
        r2_profile = book[r2_part.symbol_ref]
        r2_pin2 = dc._pin_of_token(r2_profile, "2")
        r2_origin = (r2_part.x, r2_part.y)
        r2_pin_walls = dc._pin_walls(
            replace(r2_profile, pins=(r2_pin2,)),
            SymbolPose(r2_part.rotation, r2_part.mirror),
            r2_origin,
        )
        assert r2_pin_walls
        for start, end in zip(seg.points, seg.points[1:]):
            for wall in r2_pin_walls:
                assert not dc._segment_hits_box(start, end, wall), (
                    seg.points, "leg crosses foreign pin lead", wall)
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

    # Electrical reading and untouched-pin accounting stay as declared.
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


def test_generic_route_structure_trigger_has_no_mcu_names_or_thresholds():
    # Names, parts and coordinates are deliberately unrelated to the MCU page.
    def net(name, cls, members):
        return SimpleNamespace(id=name, cls=cls, members=tuple(members))

    nets = {
        "SIG_BENT": net("SIG_BENT", "signal", ["A.1", "B.2"]),
        "SIG_STRAIGHT": net("SIG_STRAIGHT", "signal", ["C.1", "D.2"]),
        "SIG_TWO_BENDS": net("SIG_TWO_BENDS", "signal", ["E.1", "F.2"]),
        "SIG_OBLIGATED": net("SIG_OBLIGATED", "signal", ["G.1", "H.2"]),
        "SIG_EXPLICIT": net("SIG_EXPLICIT", "signal", ["I.1", "J.2"]),
        "SIG_LABELED": net("SIG_LABELED", "signal", ["K.1", "L.2"]),
        "SIG_THREE": net("SIG_THREE", "signal", ["M.1", "N.2", "O.3"]),
        "RAIL": net("RAIL", "power", ["P.1", "Q.2"]),
        "RETURN": net("RETURN", "gnd", ["R.1", "S.2"]),
    }
    circuit = SimpleNamespace(net=lambda name: nets.get(name))

    def seg(name, *points):
        return SimpleNamespace(net=name, points=tuple(points))

    bent = ((0.0, 0.0), (0.0, 40.0), (60.0, 40.0), (60.0, 10.0), (90.0, 10.0))
    plan = SimpleNamespace(
        segments=[
            seg("SIG_BENT", *bent),
            seg("SIG_STRAIGHT", (0.0, 0.0), (80.0, 0.0)),
            seg("SIG_TWO_BENDS", (0.0, 0.0), (0.0, 30.0), (50.0, 30.0),
                (50.0, 60.0)),
            seg("SIG_OBLIGATED", *bent),
            seg("SIG_EXPLICIT", *bent),
            seg("SIG_LABELED", *bent),
            seg("SIG_THREE", *bent),
            seg("RAIL", *bent),
            seg("RETURN", *bent),
        ],
        labels=[SimpleNamespace(net="SIG_LABELED")],
        power_symbols=[],
    )
    result = SimpleNamespace(
        candidates=[plan],
        grammar=SimpleNamespace(obligations=[
            SimpleNamespace(kind=dc.DIRECT_WIRE, nets=("SIG_OBLIGATED",)),
        ]),
    )
    presentation = SimpleNamespace(
        local_label_obligations=[SimpleNamespace(nets=["SIG_EXPLICIT"])],
        direct_wiring_obligations=[],
    )
    # S-09's own upper limit is the only boundary: 0/1/2 bends stay wires.
    assert dc.S09_MAX_ROUTE_BENDS == 2
    assert dc._route_bend_count(((0.0, 0.0),)) == 0
    assert dc._route_bend_count(((0.0, 0.0), (10.0, 0.0), (20.0, 0.0))) == 0
    assert dc._route_bend_count(
        ((0.0, 0.0), (0.0, 20.0), (20.0, 20.0))) == 1
    assert dc._route_bend_count(
        ((0.0, 0.0), (0.0, 20.0), (20.0, 20.0), (20.0, 40.0))) == 2
    assert dc._route_bend_count(bent) == 3
    targets = dc._auto_local_label_targets(result, circuit, presentation)
    assert [item["net"] for item in targets] == ["SIG_BENT"]
    assert targets[0]["bends"] == 3
    assert targets[0]["members"] == ("A.1", "B.2")


def test_generic_lateral_lead_rejects_foreign_pin_wall_horizontal_leg():
    # No MCU part names, net names or coordinates: one generic two-pin
    # placement, a generic flag profile and a rightward-only anchor preference.
    # Every rightward lateral candidate's middle horizontal leg (y=5) crosses
    # the foreign pin's drawn vertical lead at x=42.5; the own pin is exempt.
    flag_profile = load_library(FIXTURE)["PWR-OUT"]
    own = SymbolProfile(
        symbol_ref="TL", title="TL", body=(-10.0, -10.0, 10.0, 10.0),
        pins=[SymbolPin(number="1", tip=(40.0, 0.0), name="1",
                        direction="up", length=5.0)],
    )
    foreign = SymbolProfile(
        symbol_ref="TF", title="TF", body=(-5.0, -10.0, 5.0, 20.0),
        pins=[SymbolPin(number="2", tip=(42.5, 0.0), name="2",
                        direction="down", length=20.0)],
    )
    profiles = {"P1": own, "F1": foreign}
    ctx = SimpleNamespace(profile=lambda part_id: profiles[part_id])
    placed = SimpleNamespace(
        poses={"P1": SymbolPose(0, False), "F1": SymbolPose(0, False)},
        origins={"P1": (0.0, 0.0), "F1": (0.0, 0.0)},
    )
    walls = dc._foreign_pin_lead_walls(ctx, placed, "P1.1")
    assert len(walls) == 1, walls
    sample_lead = ((40.0, 0.0), (40.0, 5.0), (45.0, 5.0), (45.0, 30.0))
    assert dc._lead_hits_pin_wall(sample_lead, walls)
    router = dc._Router(
        grid=5.0, residue=(0.0, 0.0), boxes=[],
        bounds=(0.0, 0.0, 500.0, 500.0),
    )
    router.reserved = {}
    router.flag_walls = []
    router.edges = []
    selected = dc._lateral_flag_lead(
        ctx, placed, "SIG", flag_profile, "P1.1", (40.0, 0.0),
        (40.0, 30.0), 1.0, router, set(), [], (),
        lambda anchor, _hang: anchor[0] > 40.0,
    )
    assert selected is None, selected
