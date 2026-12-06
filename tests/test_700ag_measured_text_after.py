"""700AG: measured target-pose text rows after a repose, and measured pin rows.

The gap this batch closes: a v2 re-orientation has a measured target pose, but
`layout_after_move` only followed the *before* text rows, so a part whose before
page never printed a value landed with no value even when the profile states the
target-pose anchor. The projection now accepts already-measured rows from
`textmetrics.symbol_rows` and adds **only** the kinds the before page lacks.

The second half: `svgpreview` painted every pin number with one generic
``tip + (4, -3)`` offset although `textmetrics.pin_rows` already models the
measured row. A calibrated pin is now drawn at that measured box and its generic
number is suppressed; an uncalibrated profile keeps the old bytes.
"""

from __future__ import annotations

import copy
import hashlib

import pytest

from boardwise.core.circuitspec import SpecPart
from boardwise.core.layoutplan import (
    LayoutPart,
    LayoutPlan,
    LayoutSource,
    LayoutText,
)
from boardwise.core.symbolprofile import (
    SymbolPin,
    SymbolPose,
    SymbolProfile,
    SymbolText,
)
from boardwise.core.textmetrics import pin_rows, symbol_rows
from boardwise.engines import agentadjusted as aa
from boardwise.engines import moveblock as mb
from boardwise.engines import readability
from boardwise.engines.svgpreview import render_svg

from test_053b_readability import HASH, _circuit
from test_700v2_repose_after import (
    PINS_0,
    PROFILE,
    _apply,
    _before,
    _document,
    _refused,
    _v1_plan,
    _v2_plan,
)

#: The rot-0 anchors are the same rows `_before()` already states; the rot-90
#: anchors are the measured positions of those rows after the turn — R1's
#: reference and value move to (-70, +30) / (-10, +15) from the origin. Only a
#: profile that states these can produce a target row.
CAL_PROFILE = copy.deepcopy(PROFILE)
CAL_PROFILE.texts = [
    SymbolText(kind="reference", x=30.0, y=70.0),
    SymbolText(kind="value", x=15.0, y=10.0),
    SymbolText(kind="reference", x=-70.0, y=30.0, rotation=90.0, mirror=False),
    SymbolText(kind="value", x=-10.0, y=15.0, rotation=90.0, mirror=False),
]


def _before_missing_value() -> LayoutPlan:
    """R1 keeps its reference row only — the before page never printed a value."""
    before = _before()
    before.texts = [text for text in before.texts if text.kind != "value"]
    return before


def _proof_with(tmp_path, before, plan, profiles):
    path = tmp_path / "plan.json"
    plan.dump(path)
    document = _document(before, PINS_0)
    document["profiles"] = [profile.to_jsonable() for profile in profiles]
    return aa.build_after_proof(plan, document, path), path


def _r1_texts(proof):
    return [
        item for item in proof["afterLayout"]["texts"]
        if item["partId"] == "R1"
    ]


# ------------------------------------------------- A. measured target rows


def test_v2_target_pose_adds_the_missing_value_row_and_verifies(tmp_path):
    before = _before_missing_value()
    plan = _v2_plan()
    proof, path = _proof_with(tmp_path, before, plan, [CAL_PROFILE])

    rows = [item for item in _r1_texts(proof) if item["kind"] == "value"]
    assert len(rows) == 1
    measured = symbol_rows(
        CAL_PROFILE, (250.0, 400.0), reference="R1", value="10k",
        pose=SymbolPose(rotation=90, mirror=False),
    )
    expected = {kind: (text, box) for kind, text, box in measured}
    assert "value" in expected
    text, box = expected["value"]
    assert rows[0]["text"] == text
    assert tuple(rows[0]["bbox"]) == pytest.approx(box)
    assert tuple(rows[0]["bbox"]) == pytest.approx(
        (rows[0]["x"], rows[0]["y"], box[2], box[3])
    ), "the new row anchors at its box's lower-left corner"
    assert rows[0]["rotation"] == 0.0
    assert proof["review"]["ok"] is True, proof["review"]
    aa.verify_after_proof(plan, proof, path)


def test_only_the_missing_kind_is_added_and_existing_rows_stay(tmp_path):
    before = _before()
    plan = _v2_plan()
    proof, _path = _proof_with(tmp_path, before, plan, [CAL_PROFILE])
    baseline = _apply(before, plan)

    baseline_reference = next(
        item for item in baseline.texts
        if item.part_id == "R1" and item.kind == "reference"
    )
    proof_reference = next(
        item for item in _r1_texts(proof) if item["kind"] == "reference"
    )
    assert tuple(proof_reference["bbox"]) == pytest.approx(baseline_reference.bbox)
    assert proof_reference["x"] == pytest.approx(baseline_reference.x)
    assert len(_r1_texts(proof)) == len(
        [item for item in baseline.texts if item.part_id == "R1"]
    ), "both kinds already existed, so nothing is appended or replaced"


def test_direct_layout_after_move_without_target_rows_keeps_old_behaviour():
    before = _before_missing_value()
    after = _apply(before, _v2_plan())
    assert not [
        item for item in after.texts
        if item.part_id == "R1" and item.kind == "value"
    ], "the default call does not invent the missing row"


def test_a_non_v2_plan_gets_no_target_rows(tmp_path):
    before = _before_missing_value()
    plan = _v1_plan(dx=50.0)
    proof, _path = _proof_with(tmp_path, before, plan, [CAL_PROFILE])
    assert not [
        item for item in _r1_texts(proof) if item["kind"] == "value"
    ]

    with pytest.raises(mb.MoveRefused) as caught:
        mb.layout_after_move(
            before, plan,
            wire_indices={"v1": 0, "m1": 1},
            pin_tips={"R1": dict(PINS_0["R1"])},
            label_indices={"MIDLABEL": 0},
            flag_indices={"VINFLAG": 0},
            target_texts=(LayoutText(kind="value", text="10k", bbox=(0, 0, 1, 1)),),
        )
    assert "not a v2 re-orientation" in str(caught.value)


def test_a_profile_without_measured_anchors_adds_nothing(tmp_path):
    before = _before_missing_value()
    proof, _path = _proof_with(tmp_path, before, _v2_plan(), [PROFILE])
    assert not [
        item for item in _r1_texts(proof) if item["kind"] == "value"
    ]


def test_a_missing_profile_or_circuit_part_yields_no_target_rows(tmp_path):
    before = _before_missing_value()
    plan = _v2_plan()
    path = tmp_path / "plan.json"
    plan.dump(path)

    document = _document(before, PINS_0)
    document["profiles"] = []
    assert aa._target_text_rows(aa.parse_after_input(document), plan) == ()

    document["profiles"] = [CAL_PROFILE.to_jsonable()]
    document["circuit"] = _circuit(
        parts=[SpecPart(id="R2", symbol_ref="R-VERT", value="10k")],
        nets=[], nc=[],
    ).to_jsonable()
    assert aa._target_text_rows(aa.parse_after_input(document), plan) == ()


def test_a_tampered_target_row_is_refused_by_verify(tmp_path):
    before = _before_missing_value()
    plan = _v2_plan()
    proof, path = _proof_with(tmp_path, before, plan, [CAL_PROFILE])
    aa.verify_after_proof(plan, proof, path)

    tampered = copy.deepcopy(proof)
    row = next(
        item for item in _r1_texts(tampered) if item["kind"] == "value"
    )
    row["bbox"][0] += 1.0
    row["x"] = float(row["bbox"][0])
    _refused(
        lambda: aa.verify_after_proof(plan, tampered, path),
        "differs",
    )


# -------------------------------------------------------- B. measured pin rows

#: A three-pin symbol with horizontal pins: pin 1 (left) measured for both its
#: name and number, pin 2 (right) measured for its name only, pin 3 (down) not
#: on the measured x axis at all. The offsets are the native U4 measurement.
PIN_OFFSETS = {"name": (13.7, -5.915), "number": (9.5, -0.915)}


def _pin_profile(calibrated: bool = True) -> SymbolProfile:
    return SymbolProfile(
        symbol_ref="U4-T",
        body=(-20.0, -20.0, 20.0, 20.0),
        pins=[
            SymbolPin(number="1", tip=(-50.0, 0.0), name="IN"),
            SymbolPin(number="2", tip=(50.0, 0.0), name="OUT"),
            SymbolPin(number="3", tip=(0.0, -50.0), name="GND"),
        ],
        pin_text_offsets=dict(PIN_OFFSETS) if calibrated else {},
        pin_text_kinds={"1": ("name", "number"), "2": ("name",)},
    )


def _pin_plan() -> LayoutPlan:
    return LayoutPlan(
        source=LayoutSource(),
        parts=[LayoutPart(
            part_id="U4", symbol_ref="U4-T", symbol_hash=HASH,
            x=200.0, y=200.0, rotation=0.0, mirror=False, reference="U4",
        )],
        texts=[],
    )


def test_measured_pin_rows_are_drawn_at_the_pin_rows_boxes():
    profile = _pin_profile()
    svg = render_svg(_pin_plan(), {"U4-T": profile}, page_box=(0.0, 0.0, 400.0, 400.0))
    pose = SymbolPose(rotation=0, mirror=False)
    rows = pin_rows(profile, (200.0, 200.0), pose)
    assert {kind for kind, _text, _box in rows} == {"pinName", "pinNumber"}
    for kind, text, box in rows:
        centre_x = (box[0] + box[2]) / 2.0
        centre_y = (box[1] + box[3]) / 2.0
        assert (
            f'x="{centre_x:.3f}" y="{400.0 - centre_y + 3.0:.3f}"'
            in svg
        ), f"{kind} {text!r} is not at its measured box centre"
        assert f'data-pin-text="{kind}"' in svg
    assert svg.count('data-pin-text="pinName"') == 2
    assert svg.count('data-pin-text="pinNumber"') == 1
    # The measured pin 1 prints its number once (the measured row); the generic
    # diagnostic number the old renderer put at tip+(4,-3) is gone.
    assert 'font-size="9">1</text>' not in svg
    assert svg.count(">1</text>") == 1

    # Pin 2 is measured for its NAME only, so its number is not calibrated and
    # must keep exactly one generic diagnostic — no chip text is deleted.
    assert svg.count(">OUT</text>") == 1
    assert 'font-size="9">2</text>' in svg
    assert svg.count(">2</text>") == 1

    # The unmeasured pin 3 keeps exactly the old diagnostic number.
    assert 'font-size="9">3</text>' in svg
    assert 'x="204.000" y="247.000"' in svg


def test_preview_and_readability_read_the_same_pin_rows():
    profile = _pin_profile()
    plan = _pin_plan()
    boxes = {
        tuple(box)
        for _name, box, owner, _text in readability._text_boxes(plan, {"U4-T": profile})
        if owner == "U4"
    }
    rows = pin_rows(profile, (200.0, 200.0), SymbolPose(rotation=0, mirror=False))
    assert {tuple(box) for _kind, _text, box in rows} <= boxes


def test_an_uncalibrated_profile_keeps_the_old_svg_bytes():
    profile = _pin_profile(calibrated=False)
    svg = render_svg(_pin_plan(), {"U4-T": profile}, page_box=(0.0, 0.0, 400.0, 400.0))
    assert "data-pin-text" not in svg
    assert 'font-size="9">1</text>' in svg
    assert 'font-size="9">2</text>' in svg
    assert 'font-size="9">3</text>' in svg
    assert "measured textmetrics.pin_rows" not in svg
    # A byte pin taken from the pre-change renderer (`.tmp_700ag/baseline/
    # svgpreview.py`): an uncalibrated plan must not move at all.
    assert hashlib.sha256(svg.encode("utf-8")).hexdigest() == (
        "a9ceea7d14a9c283aa4c2bf65e1df17bde773826dfb86462887517e7470adc66"
    )


def test_a_calibrated_profile_is_still_drawn_without_the_pin_boxes():
    profile = _pin_profile()
    svg = render_svg(_pin_plan(), {"U4-T": profile}, page_box=(0.0, 0.0, 400.0, 400.0))
    assert "textmetrics.pin_rows" in svg
    assert svg.count("data-pin-text=") == 3
