"""660 — the three still-open `PresentationSpec` validation gaps, re-tested.

Three holes 646 re-read as open on `6d2e88e`:

* **633B-01** a misspelled key was stored and silently ignored. The top level and
  every nested object were already closed (`_check_keys`), and `ca907f5` only
  made the *consumer* disclose an unread preference; the one open surface was
  the **key of `sidePreferences`**, a free-form map, at the document level and
  inside `modules[*].presentation`. It is now refused with the key and the
  position it is written at.
* **633B-05** `sharedParts` naming an undeclared part was already refused at
  `6d2e88e` (pinned by `test_633b_presentationspec.py`); the shape that still had
  two answers is a part **two modules claim and the document does not list**:
  the boundary reads it, the compiler refuses it as `presentation-poor`. One
  ruling, both halves pinned here: readable, then named by the compiler. 682 kept
  the silent half exactly as it is and closed the written half elsewhere (an
  explicit `sharedParts: []` that omits a shared part is refused at the boundary,
  `tests/test_682_shared_parts_declared.py`), so the payloads below stay silent
  on purpose: what they pin is the absent key, not the empty list.
* **633B-06** `{}` and `{"modules": []}` were both accepted with nothing saying
  what they mean. They are now one documented reading — a spec that places
  nothing — and one written shape.

The counters here are the point: each refusal asserts the **key/position in the
message**, and the accept case asserts the parsed facts, so deleting the check
(or widening the vocabulary to everything) turns a case red instead of green.
"""

from __future__ import annotations

import copy

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import (
    PresentationSpec,
    PresentationSpecError,
)
from boardwise.engines.drawcompiler import _reference_failures

BASE = {
    "modules": [
        {"id": "pwr", "parts": ["R1"], "role": "input"},
        {"id": "sense", "parts": ["C1"], "role": "output"},
    ]
}


def document(**changes):
    out = copy.deepcopy(BASE)
    out.update(changes)
    return out


def minimal_circuit(*part_ids: str) -> CircuitSpec:
    """A circuit that declares exactly `part_ids`, two pins each."""
    parts = [
        {"id": part_id, "value": "10k", "symbolRef": "Device:R"}
        for part_id in part_ids
    ]
    nets = []
    for part_id in part_ids:
        nets.append({"id": f"{part_id}_A", "members": [f"{part_id}.1"]})
        nets.append({"id": f"{part_id}_B", "members": [f"{part_id}.2"]})
    return CircuitSpec.from_dict({"parts": parts, "nets": nets})


# ---------------------------------------------------------------- 633B-01


def test_b01_a_misspelled_side_preference_key_is_refused_by_name():
    """`imput` is refused where it is written, not stored for a later note."""
    with pytest.raises(PresentationSpecError) as exc:
        PresentationSpec.from_dict(document(sidePreferences={"imput": "left"}))
    message = str(exc.value)
    assert "imput" in message, message
    assert "$.sidePreferences.imput" in message, message
    # the vocabulary is named, so the reader can fix the word from the message
    for word in ("input", "output", "power", "gnd", "load", "signal"):
        assert word in message, message


def test_b01_a_misspelled_module_override_key_is_refused_at_its_position():
    """The module-level map is the same map, and names `modules[0]`."""
    with pytest.raises(PresentationSpecError) as exc:
        PresentationSpec.from_dict(
            document(
                modules=[
                    {
                        "id": "pwr",
                        "parts": ["R1"],
                        "presentation": {"sidePreferences": {"imput": "left"}},
                    }
                ]
            )
        )
    message = str(exc.value)
    assert "imput" in message, message
    assert "modules[0].presentation.sidePreferences.imput" in message, message


def test_b01_the_readers_vocabulary_is_not_refused():
    """Port directions and net classes are read, so they are not typos.

    `test_098` states a `load` side and `placement` reads the map by net class
    (`signal` / `other` are `CircuitSpec`'s own classes); a closed schema must not
    refuse either. An absent key stays legal too (633B-06's stance: an absent
    key is not a refusal).
    """
    stated = {"load": "left", "feedback": "right", "signal": "top", "other": "bottom"}
    spec = PresentationSpec.from_dict(document(sidePreferences=stated))
    for key, side in stated.items():
        assert spec.side_preferences[key] == side, key
    # the four defaults are still there, unchanged, around the stated entries
    assert spec.side_preferences["input"] == "left"
    assert spec.side_preferences["gnd"] == "bottom"

    silent = PresentationSpec.from_dict(document())
    assert silent.side_preferences == {
        "input": "left",
        "output": "right",
        "power": "top",
        "gnd": "bottom",
    }


# ---------------------------------------------------------------- 633B-05


def test_b05_shared_parts_naming_an_undeclared_part_is_refused():
    """A named part no module declares is a named refusal (unchanged at 6d2e88e)."""
    with pytest.raises(PresentationSpecError) as exc:
        PresentationSpec.from_dict(document(sharedParts=["ZZ9"]))
    message = str(exc.value)
    assert "$.sharedParts" in message, message
    assert "ZZ9" in message, message
    assert "no module declares" in message, message


def test_b05_an_unlisted_shared_part_is_readable_and_the_compiler_names_it():
    """One ruling for the shape that had two answers.

    The payload states no `sharedParts` key at all — a silence, which 682 kept
    readable — so the boundary reads it (two groups, no claim about ownership,
    `shared_parts` stays empty) and `drawcompiler` refuses it by name as
    `presentation-poor`, naming the part and both groups. The two answers are
    two stages of one rule, not two rules; a document that wants the sharing must
    list the part in `sharedParts`.
    """
    payload = {
        "modules": [
            {"id": "pwr", "parts": ["R1"], "role": "input"},
            {"id": "sense", "parts": ["R1"], "role": "output"},
        ]
    }
    spec = PresentationSpec.from_dict(payload)
    assert spec.shared_parts == [], "nothing was declared as shared on purpose"
    assert spec.modules_of_part("R1") == ["pwr", "sense"]

    failures = _reference_failures(minimal_circuit("R1"), spec)
    shared = [f for f in failures if f.subject == "R1"]
    assert len(shared) == 1, [(f.category, f.subject, f.detail) for f in failures]
    assert shared[0].category == "presentation-poor", shared[0].category
    assert "'pwr'" in shared[0].detail and "'sense'" in shared[0].detail, shared[0].detail


def test_b05_a_listed_shared_part_is_one_stated_answer():
    """The counter-case: listing it is what makes the sharing a statement."""
    payload = {
        "modules": [
            {"id": "pwr", "parts": ["R1"], "role": "input"},
            {"id": "sense", "parts": ["R1"], "role": "output"},
        ],
        "sharedParts": ["R1"],
    }
    spec = PresentationSpec.from_dict(payload)
    assert spec.shared_parts == ["R1"]
    assert spec.modules_of_part("R1") == ["pwr", "sense"]
    assert PresentationSpec.from_dict(spec.to_jsonable()) == spec


# ---------------------------------------------------------------- 633B-06


def test_b06_both_empty_shapes_are_one_reading():
    """`{}`, `{"modules": []}` and an omitted key are the same document.

    The meaning is stated where the field is: a spec that places nothing — no
    frames, the implicit empty island `all` — and `to_jsonable()` writes the one
    shape (`"modules": []`), so the three inputs converge after a round trip.
    """
    empty = PresentationSpec.from_dict({})
    explicit = PresentationSpec.from_dict({"modules": []})
    shorthand = PresentationSpec.from_dict({"grammarRef": ""})

    assert empty == explicit == shorthand
    assert empty.modules == []
    assert empty.to_jsonable() == explicit.to_jsonable()
    assert empty.to_jsonable()["modules"] == []
    assert [island.id for island in empty.effective_islands()] == ["all"]


# ---------------------------------------------------------------- no false reject


def test_a_legal_document_is_not_falsely_refused():
    """The counter-case the whole batch must keep green: a real spec still loads."""
    payload = {
        "specVersion": 1,
        "grammarRef": "flyback",
        "modules": [
            {"id": "pwr", "parts": ["R1"], "role": "input", "core": "R1"},
            {
                "id": "sense",
                "parts": ["C1"],
                "role": "output",
                "presentation": {"sidePreferences": {"load": "left"}},
            },
        ],
        "flow": [["pwr", "sense"]],
        "sidePreferences": {"input": "left", "signal": "top"},
        "portRoles": {"N1": "input"},
    }
    spec = PresentationSpec.from_dict(payload)
    assert [module.id for module in spec.modules] == ["pwr", "sense"]
    assert spec.module("sense").side_preferences == {"load": "left"}
    assert spec.side_preferences["signal"] == "top"
    assert [(edge.from_module, edge.to_module) for edge in spec.flow] == [
        ("pwr", "sense")
    ]
    assert PresentationSpec.from_dict(spec.to_jsonable()) == spec
