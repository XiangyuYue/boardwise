"""700Q direction correction: live pin geometry outranks the old rotation word map.

The four reversed words in 700N's synthetic profiles were measurement-conversion
errors, not a layout degree of freedom.  The corrected copy is produced from the
same live tip/body facts.  These tests prove the input correction and its actual
page effect; they do not make the remaining feedback crossing or missing native
poses a visual pass.
"""
from __future__ import annotations

import copy
from pathlib import Path

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.layoutplan import LayoutSource
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import _direction
from boardwise.engines import drawapply, drawcompiler, islandlayout as il, readability

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = ROOT / "evidence/700n/synthetic.profiles.json"
CORRECTED = ROOT / "evidence/700q/direction-fix/synthetic.profiles.json"
PRESENTATION = ROOT / "evidence/700q/main-path-anchor/p5-main-paths.presentation.json"


def _docs():
    import json
    return (
        json.loads(ORIGINAL.read_text(encoding="utf-8")),
        json.loads(CORRECTED.read_text(encoding="utf-8")),
    )


def test_only_the_four_reversed_direction_words_change():
    before, after = _docs()
    changes = []
    for old, new in zip(before["profiles"], after["profiles"]):
        assert old["symbolRef"] == new["symbolRef"]
        assert old["body"] == new["body"]
        assert len(old["pins"]) == len(new["pins"])
        for old_pin, new_pin in zip(old["pins"], new["pins"]):
            for key in ("number", "name", "tip", "length", "electricalRole", "pinType"):
                assert old_pin.get(key) == new_pin.get(key)
            if old_pin["direction"] != new_pin["direction"]:
                changes.append((new["symbolRef"], new_pin["number"],
                                old_pin["direction"], new_pin["direction"]))
    assert changes == [
        ("NMOS-TO251", "3", "up", "down"),
        ("NMOS-TO251", "2", "down", "up"),
        ("CAP-SMD-220UF", "2", "up", "down"),
        ("CAP-SMD-220UF", "1", "down", "up"),
    ]


def test_every_corrected_direction_is_the_body_derived_fact_and_negative_control():
    _before, after = _docs()
    checked = 0
    for profile in after["profiles"]:
        if profile.get("kind") != "boardwise-symbol-profile":
            continue
        body = tuple(profile["body"]) if profile.get("body") else None
        for pin in profile["pins"]:
            derived = _direction(tuple(pin["tip"]), body)
            assert pin["direction"] == derived, (
                profile["symbolRef"], pin["number"], pin["direction"], derived,
            )
            checked += 1
    # 11 unique part-symbol profiles; R0603 is shared by R5 and R8.  The placed
    # page has 34 pin instances, but this library-level audit has 32 unique rows.
    assert checked == 32
    q1 = next(row for row in after["profiles"] if row["symbolRef"] == "NMOS-TO251")
    old_word = copy.deepcopy(q1["pins"][0])
    old_word["direction"] = "up"
    assert old_word["direction"] != _direction(tuple(old_word["tip"]), tuple(q1["body"])), (
        "restoring Q1.3=up must remain a visible contradiction, not a passing negative control"
    )


def _page(spec_path=PRESENTATION):
    circuit = CircuitSpec.load(ROOT / "evidence/700n/synthetic.circuit.json")
    spec = PresentationSpec.load(spec_path)
    book = drawapply.load_library(CORRECTED)
    budget = drawcompiler.CompileBudget(page_box=(0.0, 0.0, 1170.0, 825.0))
    page = il.island_page(
        circuit, spec, book, budget=il.IslandBudget(),
        page_budget=il.PageBudget(
            grid=budget.grid, page_box=budget.page_box,
            keepouts=drawcompiler._island_keepouts(budget),
            sheet_attrs=budget.sheet_attrs,
        ),
    )
    plan = page.plan(source=LayoutSource(
        circuit_sha256=circuit.sha256(), presentation_sha256=spec.sha256()))
    checked = readability.check(plan, circuit, spec, book, page_box=budget.page_box)
    return plan, checked, book


def test_src_and_vout_are_direct_and_only_feedback_crossing_remains():
    plan, checked, book = _page()
    assert checked.hard_violations == []
    assert readability.soft_floor_violations(plan, checked.soft_metrics, book) == []
    src = next(segment for segment in plan.segments if segment.net == "SRC")
    assert src.points == [(170.0, 285.0), (170.0, 280.0)]
    assert abs(src.points[0][1] - src.points[1][1]) == 5.0
    vout = [segment for segment in plan.segments if segment.net == "VOUT"]
    assert any(segment.points == [(1005.0, 210.0), (985.0, 210.0)] for segment in vout)
    q1 = plan.part("Q1")
    assert (q1.rotation, q1.mirror) == (0.0, False)
    assert plan.part("C11").mirror is False
    assert checked.soft_reasons.get("crossings") == [
        "segments[25] x segments[28] at (1025, 330.5)"
    ]


def test_original_and_main_path_documents_draw_the_same_layers_after_correction():
    original, _checked, _book = _page(ROOT / "evidence/700n/synthetic.presentation.json")
    variant, _checked2, _book2 = _page()
    for attribute in ("parts", "segments", "labels", "power_symbols", "junctions", "texts"):
        left = getattr(original, attribute)
        right = getattr(variant, attribute)
        assert left == right, attribute
