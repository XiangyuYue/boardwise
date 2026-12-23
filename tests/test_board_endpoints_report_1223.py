"""Rev 1223: offline pcb review discloses non-component board endpoints.

The disclosure is additive: the same run must produce identical findings,
checksRun, rules_errored and board-entry keys apart from ``boardEndpoints``.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from boardwise.core.geometry import BoardGeometry, ComponentPlacement, PadGeometry
from boardwise.core.model import Component, DesignModel
from boardwise.engines import pcbreview
from boardwise.rules.base import Finding
from boardwise.rules.pcb.base import PcbRule

FIXTURE = (
    Path(__file__).resolve().parent
    / "fixtures"
    / "DCDC-12V9V转5V3V3_2026-09-27.epro2"
)

RULE_ID = "pcb-endpoint-disclosure-synthetic"
RAISING_RULE_ID = "pcb-endpoint-disclosure-raising"


class _SyntheticFindingRule(PcbRule):
    id = RULE_ID
    title = "synthetic disclosure invariant rule"
    level = "WARN"
    source = "synthetic"

    def check(self, ctx):
        return [
            Finding(
                rule_id=self.id,
                severity="WARN",
                message="synthetic finding for the disclosure invariant",
                level="component",
            )
        ]


class _SyntheticRaisingRule(PcbRule):
    id = RAISING_RULE_ID
    title = "synthetic errored rule"
    level = "WARN"
    source = "synthetic"

    def check(self, ctx):
        raise RuntimeError("synthetic rule failure")


def _pad(
    pad_id,
    *,
    component=None,
    component_id=None,
    pin_number=None,
    net=None,
    **extra,
):
    return PadGeometry(
        id=pad_id,
        component=component,
        component_id=component_id,
        pin_number=pin_number,
        net=net,
        footprint_layer_id=1,
        x=0.0,
        y=0.0,
        local_x=0.0,
        local_y=0.0,
        width=30.0,
        height=30.0,
        shape="RECT",
        angle=0.0,
        **extra,
    )


def _pads():
    return [
        _pad(
            "p-r1-1",
            component="R1",
            component_id="c-R1",
            pin_number="1",
            net="VCC",
        ),
        _pad(
            "p-r1-2",
            component="R1",
            component_id="c-R1",
            pin_number="2",
            net="GND",
        ),
        _pad(
            "p-mech-only",
            net="MECH_ONLY",
            hole_type="ROUND",
            hole_width=40.0,
            hole_height=40.0,
            hole_diameter=40.0,
            plated=False,
            effective_layer_ids=[],
        ),
        _pad(
            "p-mech-vcc",
            net="VCC",
            hole_type="ROUND",
            hole_width=40.0,
            hole_height=40.0,
            hole_diameter=40.0,
            plated=True,
            effective_layer_ids=[1, 2],
        ),
    ]


def _board(pads=None):
    return BoardGeometry(
        source="synthetic",
        name="SYNTH",
        components=[ComponentPlacement(id="c-R1", designator="R1", layer_id=1)],
        pads=_pads() if pads is None else pads,
    )


def _unit(board):
    pcb_model = DesignModel(
        components={
            "R1": Component(uid="p-R1", designator="R1", footprint="0402")
        }
    )
    return (
        "PCB1",
        "board-1",
        lambda: board,
        lambda _board, pcb_model=pcb_model: pcb_model,
    )


def _review(board, rules=None):
    return pcbreview.run_pcb_review(
        "synthetic.epro2",
        rules=(
            [_SyntheticFindingRule(), _SyntheticRaisingRule()]
            if rules is None
            else rules
        ),
        units=[_unit(board)],
    )


def test_board_endpoints_shape_and_judgement():
    _findings, section = _review(_board())
    entry = section["boards"][0]
    endpoints = entry["boardEndpoints"]

    assert endpoints["version"] == 1
    assert endpoints["totalEndpoints"] == 2
    assert endpoints["coverage"] == {"source": "offline-pcb-pads"}

    by_net = {row["net"]: row for row in endpoints["byNet"]}
    assert by_net["MECH_ONLY"] == {
        "net": "MECH_ONLY",
        "endpointCount": 1,
        "hasComponentPins": False,
        "requiresExternalCircuitEvidence": True,
        "statusText": "板外端点，需外部电路证据",
    }
    assert by_net["VCC"] == {
        "net": "VCC",
        "endpointCount": 1,
        "hasComponentPins": True,
        "requiresExternalCircuitEvidence": False,
        "statusText": "已连接器件引脚",
    }
    assert "GND" not in by_net
    assert {row["primitive_id"] for row in endpoints["endpoints"]} == {
        "p-mech-only",
        "p-mech-vcc",
    }
    assert {row["owner_kind"] for row in endpoints["endpoints"]} == {
        "unassigned_pad"
    }
    assert endpoints["counts"] == {
        "platedHoleEndpointCount": 1,
        "bareMechanicalHoleCount": 1,
        "unknownPlatedCount": 0,
        "noNetEndpointCount": 0,
        "copperLayerUnknownCount": 0,
    }


def test_board_endpoints_are_pure_disclosure(monkeypatch):
    board = _board()
    findings_a, section_a = _review(board)
    original = pcbreview._board_entry

    def _without_board_endpoints(*args, **kwargs):
        kwargs.pop("board_endpoints", None)
        return original(*args, **kwargs)

    monkeypatch.setattr(pcbreview, "_board_entry", _without_board_endpoints)
    findings_b, section_b = _review(board)

    entry_a = section_a["boards"][0]
    entry_b = section_b["boards"][0]
    assert "boardEndpoints" in entry_a
    assert "boardEndpoints" not in entry_b
    assert json.dumps(
        [asdict(finding) for finding in findings_a],
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    ) == json.dumps(
        [asdict(finding) for finding in findings_b],
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    assert section_a["rules_errored"] == section_b["rules_errored"] == [
        RAISING_RULE_ID
    ]
    assert entry_a["checksRun"] == entry_b["checksRun"] == [RULE_ID]
    assert {
        key: value for key, value in entry_a.items() if key != "boardEndpoints"
    } == entry_b


def test_board_endpoints_are_order_invariant():
    forward = _review(_board())[1]["boards"][0]["boardEndpoints"]
    backward = _review(_board(list(reversed(_pads()))))[1]["boards"][0][
        "boardEndpoints"
    ]
    assert json.dumps(forward, ensure_ascii=False, sort_keys=True) == json.dumps(
        backward, ensure_ascii=False, sort_keys=True
    )


def test_named_designators_and_component_ids_are_the_boards_own():
    pads = _pads() + [
        _pad(
            "p-orphan-designator",
            component="R404",
            component_id="c-R404",
            pin_number="1",
            net="MECH_ONLY",
        ),
        _pad(
            "p-orphan-component",
            component_id="c-ghost",
            pin_number="1",
            net="MECH_ONLY",
        ),
    ]
    entry = _review(_board(pads))[1]["boards"][0]
    endpoints = entry["boardEndpoints"]
    assert endpoints["totalEndpoints"] == 4
    by_id = {row["primitive_id"]: row for row in endpoints["endpoints"]}
    assert by_id["p-orphan-designator"]["owner_kind"] == "unassigned_pad"
    assert by_id["p-orphan-designator"]["component_id"] == "c-R404"
    assert by_id["p-orphan-component"]["owner_kind"] == "unassigned_pad"


def test_public_fixture_mechanical_endpoints_are_not_component_pads():
    boards = []
    _findings, section = pcbreview.run_pcb_review(FIXTURE, rules=[], boards_out=boards)
    assert section is not None
    entries = {entry["title"]: entry for entry in section["boards"]}
    assert set(entries) == {"PCB1", "PCB2"}
    assert entries["PCB2"]["boardEndpoints"]["totalEndpoints"] == 0

    endpoints = entries["PCB1"]["boardEndpoints"]
    assert endpoints["version"] == 1
    assert endpoints["totalEndpoints"] == 6
    assert endpoints["counts"] == {
        "platedHoleEndpointCount": 6,
        "bareMechanicalHoleCount": 0,
        "unknownPlatedCount": 0,
        "noNetEndpointCount": 4,
        "copperLayerUnknownCount": 0,
    }
    assert endpoints["byNet"] == [
        {
            "net": "+5V",
            "endpointCount": 1,
            "hasComponentPins": True,
            "requiresExternalCircuitEvidence": False,
            "statusText": "已连接器件引脚",
        },
        {
            "net": "GND",
            "endpointCount": 1,
            "hasComponentPins": True,
            "requiresExternalCircuitEvidence": False,
            "statusText": "已连接器件引脚",
        },
    ]
    assert {row["owner_kind"] for row in endpoints["endpoints"]} == {
        "unnamed_placement_pad"
    }
    assert {row["component_id"] for row in endpoints["endpoints"]} == {"e45"}
    assert all(
        row["plated"] is True and row["hole_type"]
        for row in endpoints["endpoints"]
    )

    board = next(
        board
        for entry, board in zip(section["boards"], boards)
        if entry["title"] == "PCB1"
    )
    blank_designator_ids = {
        pad.id for pad in board.pads if not (pad.component or "").strip()
    }
    assert len(blank_designator_ids) == 6
    assert {row["primitive_id"] for row in endpoints["endpoints"]} == (
        blank_designator_ids
    )
    placement = next(component for component in board.components if component.id == "e45")
    assert not (placement.designator or "").strip()
