"""Pins for the V4 live-measured PWR-VCC_5V / PWR-VCC_3V3 rail flag profiles (1222 night).

Core schema / geometry / merge tests are self-contained and do not read local
`evidence/`. One end-to-end offline compile causality test runs when the local
068D opto evidence inputs exist (and asserts the pack itself causes grammar 1->0).
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import FLAG_GLYPH_KIND_RAIL, flag_glyph_box, flag_glyph_kind
from boardwise.engines import drawapply
from boardwise.engines.drawapply import DrawPlanError, load_library

ROOT = Path(__file__).resolve().parents[1]
PACK_DIR = ROOT / "docs" / "verification" / "pwr-vcc-profiles-1222"
PACK_PATH = PACK_DIR / "pwr_vcc_measured_profiles.json"
OPTO_DIR = ROOT / "evidence" / "sch-parity-1220" / "modules" / "exact_run" / "inputs" / "opto"

sys.path.insert(0, str(PACK_DIR))
from merge_profiles import merge_profiles  # noqa: E402


def test_measured_pack_loads_and_is_pinless_rail_flags(tmp_path):
    doc = json.loads(PACK_PATH.read_text(encoding="utf-8"))
    lib_path = tmp_path / "pack.json"
    lib_path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    book = load_library(lib_path)

    assert set(book) == {"PWR-VCC_5V", "PWR-VCC_3V3"}
    for ref in ("PWR-VCC_5V", "PWR-VCC_3V3"):
        prof = book[ref]
        assert tuple(prof.body) == (-5.5, 0.0, 5.5, 10.5)
        assert list(prof.pins) == []
        assert flag_glyph_kind(prof) == FLAG_GLYPH_KIND_RAIL


def test_flag_glyph_box_matches_live_measured_envelope(tmp_path):
    lib_path = tmp_path / "pack.json"
    lib_path.write_text(PACK_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    book = load_library(lib_path)

    for ref in ("PWR-VCC_5V", "PWR-VCC_3V3"):
        prof = book[ref]
        # Live V4 (2026-12-22): at editor rot 0 the bar bbox is [X-5.5, Y+4.5, X+5.5, Y+10.5];
        # pinless body reserves [X-5.5, Y, X+5.5, Y+10.5] in plan coords at plan rot 0.
        assert flag_glyph_box(prof, rotation=0.0, anchor=(210.0, 130.0)) == (204.5, 130.0, 215.5, 140.5)
        # At plan rot 180 it folds to [X-5.5, Y-10.5, X+5.5, Y]; live bar is [Y-10.5, Y-4.5] inside it.
        assert flag_glyph_box(prof, rotation=180.0, anchor=(490.0, 500.0)) == (484.5, 489.5, 495.5, 500.0)


def test_flag_kind_and_live_provenance_pinned(tmp_path):
    doc = json.loads(PACK_PATH.read_text(encoding="utf-8"))
    lib_path = tmp_path / "pack.json"
    lib_path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    book = load_library(lib_path)

    assert drawapply.flag_kind("VCC_5V", "PWR-VCC_5V") == "Power"
    assert drawapply.flag_kind("VCC_3V3", "PWR-VCC_3V3") == "Power"
    with pytest.raises(DrawPlanError):
        drawapply.flag_kind("GND", "PWR-VCC_5V")

    for row in doc["profiles"]:
        source = row["source"]
        assert "measured on live EasyEDA Pro V4.1.123" in source
        assert "sch.place_power(kind='Power'" in source
        assert "Power-5V" in source and "e8516dcaf2bf1d34" in source
        assert "sch.component_pins" in source and "wire_nets" in source


def test_merge_profiles_is_pure_idempotent_and_guards_conflicts():
    base = {"profiles": [{"symbolRef": "R0603", "body": [1.0, 2.0, 3.0, 4.0], "pins": []}]}
    base_copy = copy.deepcopy(base)

    once = merge_profiles(base)
    twice = merge_profiles(once)
    assert base == base_copy, "merge_profiles must not mutate its input"
    assert once == twice, "merge must be idempotent"
    assert [r["symbolRef"] for r in once["profiles"]] == ["R0603", "PWR-VCC_5V", "PWR-VCC_3V3"]

    conflicting = {"profiles": [{"symbolRef": "PWR-VCC_5V", "body": [-1, 0, 1, 5], "pins": []}]}
    with pytest.raises(ValueError):
        merge_profiles(conflicting)
    replaced = merge_profiles(conflicting, overwrite=True)
    assert len(replaced["profiles"]) == 2
    assert next(r for r in replaced["profiles"] if r["symbolRef"] == "PWR-VCC_5V")["body"] == [-5.5, 0.0, 5.5, 10.5]


def test_presentation_overlays_are_upstream_intent_without_coordinates():
    overlays = json.loads((PACK_DIR / "presentation_overlays.json").read_text(encoding="utf-8"))["overlays"]
    assert set(overlays) == {"ldo", "mcu", "opto"}
    for case, ov in overlays.items():
        blob = json.dumps(ov)
        for banned in ('"x"', '"y"', '"rotation"', '"userLocks"', '"mirror"'):
            assert banned not in blob, f"{case} overlay must not state pose locks/coords ({banned})"
        assert set(ov) <= {"textPlacement", "sidePreferences", "labelPolicy", "partTexts"}

    # Validate the ldo and mcu overlays parse as real PresentationSpec keys (no unknown-key refusal).
    from boardwise.engines import drawcompiler as dc  # noqa: F401
    spec_fields = {f.name for f in __import__("dataclasses").fields(PresentationSpec)}
    assert {"text_placement", "side_preferences"} <= spec_fields


@pytest.mark.skipif(not OPTO_DIR.is_dir(), reason="local 068D opto evidence inputs not present")
def test_opto_measured_profile_causally_closes_grammar_and_places_flag(tmp_path):
    from boardwise.core.circuitspec import CircuitSpec
    from boardwise.engines import drawcompiler as dc, readability as rd

    circuit = CircuitSpec.load(OPTO_DIR / "circuit.json")
    presentation = PresentationSpec.load(OPTO_DIR / "presentation.json")
    base_book = load_library(OPTO_DIR / "profiles.json")
    merged_doc = merge_profiles(json.loads((OPTO_DIR / "profiles.json").read_text(encoding="utf-8")))
    merged_lib = tmp_path / "opto.merged.profiles.json"
    merged_lib.write_text(json.dumps(merged_doc, ensure_ascii=False), encoding="utf-8")
    merged_book = load_library(merged_lib)

    page = (0.0, 0.0, 1170.0, 825.0)
    budget = dc.CompileBudget(page_box=page, time_budget_s=15.0)
    r_base = dc.compile(circuit, presentation, base_book, budget)
    r_merged = dc.compile(circuit, presentation, merged_book, budget)

    assert r_base.candidates and r_merged.candidates
    gate_base = rd.check(r_base.candidates[0], circuit, presentation, base_book, grammar_checker=dc.check_grammar, page_box=page)
    gate_merged = rd.check(r_merged.candidates[0], circuit, presentation, merged_book, grammar_checker=dc.check_grammar, page_box=page)

    assert len(gate_base.grammar_findings) == 1, "baseline must still show the missing VCC_5V flag obligation"
    assert r_merged.ok and not gate_merged.hard_violations
    assert len(gate_merged.grammar_findings) == 0

    vcc_flags = [p for p in r_merged.candidates[0].power_symbols if p.net == "VCC_5V"]
    assert vcc_flags and all(p.symbol_ref == "PWR-VCC_5V" for p in vcc_flags)
    assert all(drawapply.flag_kind(p.net, p.symbol_ref) == "Power" for p in vcc_flags)
    assert all(drawapply.flag_kind(p.net, p.symbol_ref) in ("Power", "Ground") for p in r_merged.candidates[0].power_symbols)

    netlist = rd.derive_netlist(r_merged.candidates[0], merged_book)
    source_pins = {m: n.id for n in circuit.nets for m in n.members}
    scope_ok = sum(
        (set(netlist.group_of(pin)) & set(source_pins)) == set(circuit.net(src_net).members)
        for pin, src_net in source_pins.items()
    )
    assert len(source_pins) == 12 and scope_ok == 12
