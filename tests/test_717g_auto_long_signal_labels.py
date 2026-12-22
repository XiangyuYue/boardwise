"""The retired auto-local-label second pass must not re-enter compile().

The ordinary compiler may return a long continuous signal wire (the ordinary
hard/grammar gate has already accepted it).  It must no longer derive a local
label obligation from that wire and rerun the whole compile pipeline behind the
caller's back.  Explicit localLabelObligations remain a separate, declared path.
The pin-wall/lateral-lead behaviour is independent of that fallback.
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile
from boardwise.engines import drawcompiler as dc
from boardwise.engines import readability
from boardwise.engines.drawapply import load_library

import mcu_synthetic

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/drawapply/library.json"


def _compile_original_mcu():
    old_once = dc._compile_once
    calls = []

    def counted(*args, **kwargs):
        calls.append(1)
        return old_once(*args, **kwargs)

    circuit = mcu_synthetic.circuit()
    raw = mcu_synthetic.presentation_dict()
    assert "localLabelObligations" not in raw
    raw["textPlacement"] = "native-attr"
    assert "localLabelObligations" not in raw
    presentation = PresentationSpec.from_dict(raw)
    book = mcu_synthetic.book()
    budget = dc.CompileBudget(page_box=(0, 0, 1170, 825))
    digest_before = presentation.sha256()
    with patch.object(dc, "_compile_once", counted):
        result = dc.compile(circuit, presentation, book, budget)
    return circuit, presentation, book, budget, result, digest_before, calls


def test_overbent_signal_stays_a_wire_and_compile_runs_only_once():
    circuit, presentation, book, budget, result, digest_before, calls = (
        _compile_original_mcu()
    )
    assert len(calls) == 1, "the retired auto-label derivation must not rerun _compile_once"
    assert presentation.local_label_obligations == []
    assert presentation.sha256() == digest_before
    assert result.ok, [str(f) for f in result.failures]
    assert len(result.candidates) == 1
    plan = result.candidates[0]
    assert plan.source.presentation_sha256 == digest_before
    assert plan.source.circuit_sha256 == circuit.sha256()
    assert result.label_fallbacks == []
    assert not any(note.startswith("auto-local-label:") for note in plan.notes)
    assert not any(note.startswith("auto-local-label:") for note in result.notes)

    # No derived local-label obligation and no derived carrier for BOOT0_N.
    assert [label for label in plan.labels if label.net == "BOOT0_N"] == []
    boot_segments = [segment for segment in plan.segments if segment.net == "BOOT0_N"]
    assert len(boot_segments) == 1
    points = list(boot_segments[0].points)
    assert len(points) > 3, "the control fixture must still exercise an over-bent wire"
    netlist = readability.derive_netlist(plan, book)
    tips = {dc._key(netlist.pin_points["R2.1"]), dc._key(netlist.pin_points["U1.12"])}
    assert tips <= {dc._key(point) for point in points}
    assert set(netlist.group_of("R2.1")) == {"R2.1", "U1.12"}
    assert set(netlist.group_of("U1.12")) == {"R2.1", "U1.12"}

    # The ordinary hard/grammar gate still accepts the original candidate; a
    # long two-pin wire is a style finding, not permission to rewrite the input.
    gate = readability.check(plan, circuit, presentation, book, page_box=budget.page_box)
    assert not plan.evidence.grammar_findings
    assert not plan.evidence.hard_violations
    assert not gate.hard_violations
    assert not gate.grammar_findings

    # The short NRST_N control is untouched and still one straight wire.
    nrst = [segment for segment in plan.segments if segment.net == "NRST_N"]
    assert len(nrst) == 1 and len(nrst[0].points) == 2
    assert not [label for label in plan.labels if label.net == "NRST_N"]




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
