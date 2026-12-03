"""P5 agent decision: feedback is split by function, not by a new layout algorithm.

The proposed documents are an offline decision artifact, not an accepted drawing.
These tests pin the owner/shared-net proof and show a wrong owner is refused.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from boardwise.core.archipelago import validate_archipelago
from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence" / "p5-decision"


def _load():
    circuit = CircuitSpec.load(EVIDENCE / "proposed.circuit.json")
    spec = PresentationSpec.load(EVIDENCE / "proposed.presentation.json")
    return circuit, spec


def test_feedback_divider_and_driver_are_complete_functional_islands():
    circuit, spec = _load()
    validate_archipelago(circuit, spec)
    islands = {item.id: item for item in spec.islands}
    assert len(islands) == 6
    assert islands["feedback_divider"].parts == ["R7", "R8"]
    assert islands["feedback_divider"].owner == "T1"
    assert islands["feedback_driver"].parts == ["U4", "R9"]
    assert islands["feedback_driver"].owner == "U5"
    assert islands["feedback_divider"].role == "feedback"
    assert islands["feedback_driver"].role == "feedback"
    assert islands["feedback_divider"].side == "right"
    assert islands["feedback_driver"].side == ""
    divider = next(item for item in spec.main_paths if item.id == "feedback_divider")
    assert divider.attachments == [], (
        "U4 is now in feedback_driver; it must not also be seated inside the divider"
    )
    assert [item.net for item in circuit.open_interfaces] == ["GATE", "COMP"]
    assert all(item.direction == "input" for item in circuit.open_interfaces)


def test_a_wrong_island_owner_is_refused_instead_of_inventing_a_shared_net():
    circuit, spec = _load()
    raw = json.loads((EVIDENCE / "proposed.presentation.json").read_text(encoding="utf-8"))
    divider = next(item for item in raw["islands"] if item["id"] == "feedback_divider")
    divider["owner"] = "U5"  # U5 is in core, but has no net shared with R7/R8.
    wrong = PresentationSpec.from_dict(raw)
    with pytest.raises(ValueError, match=r"feedback_divider.*shares no net"):
        validate_archipelago(circuit, wrong)


def test_decision_document_is_linked_from_the_asset_inventory():
    inventory = (ROOT / "docs" / "draw-agent-assets.md").read_text(encoding="utf-8")
    assert "docs/p5-agent-decision.md" in inventory
    decision = (ROOT / "docs" / "p5-agent-decision.md").read_text(encoding="utf-8")
    assert "feedback_divider" in decision and "feedback_driver" in decision
    assert "R7、R8" in decision and "U4、R9" in decision
    assert "未连接 DSH EDA" in decision
