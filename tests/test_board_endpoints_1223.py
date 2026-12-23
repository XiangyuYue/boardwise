"""Board-endpoint contract and dual-source extraction tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from boardwise.core.board_endpoints import (
    BoardEndpoint,
    endpoints_from_geometry_pads,
    endpoints_from_pcb_readback,
    summarize_board_endpoints,
)
from boardwise.core.geometry import PadGeometry
from boardwise.parsers.epru import extract_board, load_epro2_source


EXTERNAL_TEXT = "板外端点，需外部电路证据"
CONNECTED_TEXT = "已连接器件引脚"


def _endpoint(primitive_id: str, **overrides) -> BoardEndpoint:
    values = {
        "primitive_id": primitive_id,
        "net": None,
        "x": 0.0,
        "y": 0.0,
        "width": 1.0,
        "height": 1.0,
        "pin_number": None,
        "component_id": None,
        "owner_kind": "unassigned_pad",
    }
    values.update(overrides)
    return BoardEndpoint(**values)


def test_geometry_classification_priority_and_metadata():
    pads = [
        PadGeometry(
            id="named",
            component="R1",
            component_id="c1",
            pin_number="1",
            net="SIG",
            x=1.0,
            y=2.0,
            width=3.0,
            height=4.0,
            hole_type="ROUND",
            hole_diameter=1.0,
            hole_width=1.0,
            hole_height=1.0,
            plated=True,
            effective_layer_ids=[1],
        ),
        PadGeometry(
            id="outsider",
            component="R9",
            component_id="c9",
            net="SIG",
            x=5.0,
            y=6.0,
            hole_type="ROUND",
            hole_diameter=1.0,
            hole_width=1.0,
            hole_height=1.0,
            plated=None,
            effective_layer_ids=[1],
        ),
        PadGeometry(
            id="unnamed_round",
            component="",
            component_id="c2",
            pin_number="2",
            net="PE",
            x=7.0,
            y=8.0,
            width=9.0,
            height=10.0,
            hole_type="ROUND",
            hole_diameter=1.5,
            hole_width=1.5,
            hole_height=1.5,
            plated=True,
            effective_layer_ids=[1, 2],
        ),
        PadGeometry(
            id="orphan",
            component="",
            component_id="c_orphan",
            net="PE",
            x=9.0,
            y=10.0,
            hole_type="ROUND",
            hole_diameter=1.0,
            hole_width=1.0,
            hole_height=1.0,
            plated=False,
            effective_layer_ids=[],
        ),
        PadGeometry(
            id="free",
            component=None,
            component_id=None,
            net=None,
            x=11.0,
            y=12.0,
            hole_type="ROUND",
            hole_diameter=2.0,
            hole_width=2.0,
            hole_height=2.0,
            plated=None,
            effective_layer_ids=None,
        ),
        PadGeometry(
            id="slot",
            component="",
            component_id="cslot",
            net="PE",
            x=13.0,
            y=14.0,
            hole_type="SLOT",
            hole_diameter=99.0,
            hole_width=3.0,
            hole_height=1.5,
            plated=False,
            effective_layer_ids=[],
        ),
        PadGeometry(
            id="unknownpos",
            component="",
            component_id=None,
            net=None,
            x=None,  # type: ignore[arg-type]
            y=None,  # type: ignore[arg-type]
            width=None,  # type: ignore[arg-type]
            height=None,  # type: ignore[arg-type]
            plated=None,
            effective_layer_ids=None,
        ),
        PadGeometry(
            id="footprint_only",
            component="",
            component_id=None,
            net=None,
            x=15.0,
            y=16.0,
            footprint_layer_id=1,
            effective_layer_ids=None,
        ),
    ]

    default = endpoints_from_geometry_pads(pads, valid_component_ids={"c2", "cslot"})
    assert {e.primitive_id for e in default} == {
        "unnamed_round",
        "orphan",
        "free",
        "slot",
        "unknownpos",
        "footprint_only",
    }

    got = endpoints_from_geometry_pads(
        list(reversed(pads)),
        named_designators={"R1"},
        valid_component_ids={"c2", "cslot"},
    )
    assert [e.primitive_id for e in got] == [
        "free",
        "footprint_only",
        "unknownpos",
        "unnamed_round",
        "orphan",
        "slot",
        "outsider",
    ]
    by_id = {e.primitive_id: e for e in got}
    assert "named" not in by_id
    assert by_id["outsider"].owner_kind == "unassigned_pad"
    assert by_id["outsider"].component_id == "c9"
    assert by_id["unnamed_round"].owner_kind == "unnamed_placement_pad"
    assert by_id["orphan"].owner_kind == "unassigned_pad"
    assert by_id["free"].owner_kind == "unassigned_pad"
    assert by_id["slot"].owner_kind == "unnamed_placement_pad"
    assert by_id["footprint_only"].owner_kind == "unassigned_pad"

    assert by_id["unnamed_round"].plated is True
    assert by_id["orphan"].plated is False
    assert by_id["free"].plated is None
    assert by_id["outsider"].plated is None

    assert by_id["unnamed_round"].effective_layer_ids == (1, 2)
    assert by_id["orphan"].effective_layer_ids == ()
    assert by_id["free"].effective_layer_ids is None
    assert by_id["footprint_only"].effective_layer_ids is None
    assert by_id["footprint_only"].has_copper is False
    assert by_id["footprint_only"].copper_layers_unknown is True
    assert by_id["unnamed_round"].has_copper is True
    assert by_id["orphan"].has_copper is False
    assert by_id["orphan"].has_hole is True
    assert by_id["orphan"].is_bare_mechanical_hole is True
    assert by_id["free"].is_bare_mechanical_hole is False

    assert by_id["slot"].hole_type == "SLOT"
    assert by_id["slot"].hole_diameter is None
    assert by_id["slot"].hole_width == 3.0
    assert by_id["slot"].hole_height == 1.5
    assert by_id["slot"].has_hole is True
    assert by_id["slot"].plated is False

    assert by_id["unknownpos"].x is None
    assert by_id["unknownpos"].y is None
    assert by_id["unknownpos"].width is None
    assert by_id["unknownpos"].height is None

    rendered = by_id["unnamed_round"].to_dict()
    assert set(rendered) == {
        "primitive_id",
        "net",
        "x",
        "y",
        "width",
        "height",
        "pin_number",
        "component_id",
        "owner_kind",
        "hole_type",
        "hole_width",
        "hole_height",
        "hole_diameter",
        "plated",
        "effective_layer_ids",
    }
    assert rendered["effective_layer_ids"] == [1, 2]
    assert json.loads(json.dumps(rendered, sort_keys=True)) == rendered
    assert by_id["free"].to_dict()["effective_layer_ids"] is None
    assert by_id["orphan"].to_dict()["effective_layer_ids"] == []

    with pytest.raises(ValueError):
        _endpoint("bad", owner_kind="component")


def test_geometry_without_valid_component_ids_keeps_unnamed_placement():
    pad = PadGeometry(
        id="p",
        component="",
        component_id="c2",
        net="PE",
        x=1.0,
        y=2.0,
    )
    got = endpoints_from_geometry_pads([pad])
    assert len(got) == 1
    assert got[0].owner_kind == "unnamed_placement_pad"


def test_live_readback_extraction_ownership_holes_and_coverage():
    meta = {
        "unavailable": ["pcb_PrimitiveString"],
        "returned": 8,
        "nullEntries": 1,
    }
    readback = {
        "kind": "pcb",
        "components": [
            {"primitiveId": "C_NAMED", "designator": "R1"},
            {"primitiveId": "C_UNNAMED", "designator": ""},
            {"primitiveId": "C_NONE", "designator": None},
        ],
        "primitives": [
            {"__meta": meta},
            {
                "namespace": "pcb_PrimitivePad",
                "primitiveId": "pad_named",
                "fields": {
                    "ComponentId": "C_NAMED",
                    "Designator": "R1",
                    "Net": "SIG",
                    "X": 1,
                    "Y": 2,
                },
            },
            {
                "namespace": "pcb_PrimitivePad",
                "primitiveId": "pad_des_only",
                "fields": {
                    "Designator": "R2",
                    "Net": "SIG",
                    "X": 2,
                    "Y": 2,
                },
            },
            {
                "namespace": "pcb_PrimitivePad",
                "primitiveId": "pad_unnamed",
                "fields": {
                    "ComponentPrimitiveId": "C_UNNAMED",
                    "Net": "OUT",
                    "X": 3.0,
                    "Y": 4.0,
                    "HoleRadius": 2.0,
                    "Plated": False,
                    "Layer": 1,
                    "layerId": 1,
                },
            },
            {
                "namespace": "pcb_PrimitivePad",
                "primitiveId": "pad_unknown_owner",
                "fields": {
                    "ParentComponentId": "C_OTHER",
                    "Net": "HIDDEN",
                    "X": 5.0,
                    "Y": 5.0,
                    "Plated": True,
                },
            },
            {
                "namespace": "pcb_PrimitivePad",
                "primitiveId": "pad_named_owner",
                "fields": {
                    "PartPrimitiveId": "C_NAMED",
                    "Net": "SIG",
                    "X": 6.0,
                    "Y": 6.0,
                },
            },
            {
                "namespace": "pcb_PrimitivePad",
                "primitiveId": "pad_free",
                "fields": {
                    "PrimitiveId": "pad_free",
                    "Net": "PE",
                    "X": 7.0,
                    "Y": 8.0,
                    "HoleRadius": 3.0,
                    "Plated": True,
                },
            },
            {
                "namespace": "pcb_PrimitivePad",
                "primitiveId": "pad_free_unknown",
                "fields": {
                    "PrimitiveId": "pad_free_unknown",
                    "HoleRadius": 1.5,
                    "Plated": None,
                },
            },
            {
                "namespace": "pcb_PrimitivePad",
                "primitiveId": "pad_slot",
                "fields": {
                    "Net": "MOUNT",
                    "X": 20.0,
                    "Y": 21.0,
                    "Hole": {
                        "type": "SLOT",
                        "width": 5.0,
                        "height": 2.0,
                        "Plated": False,
                    },
                },
            },
            {
                "namespace": "pcb_PrimitiveLine",
                "primitiveId": "line_1",
                "fields": {"X": 0, "Y": 0},
            },
        ],
    }

    result = endpoints_from_pcb_readback(readback)
    endpoints = result["endpoints"]
    coverage = result["coverage"]
    by_id = {e.primitive_id: e for e in endpoints}
    assert [e.primitive_id for e in endpoints] == [
        "pad_free_unknown",
        "pad_slot",
        "pad_unnamed",
        "pad_free",
    ]
    assert coverage["primitivesMeta"] == meta
    assert coverage["totalPadPrimitivesSeen"] == 8
    assert coverage["nonPadPrimitiveRows"] == 1
    assert coverage["endpointsProduced"] == 4
    assert coverage["componentPadPrimitivesSkipped"] == 4
    assert coverage["unnamedPlacementPadCount"] == 1
    assert coverage["unassignedPadCount"] == 3
    assert coverage["endpointsWithUnknownPosition"] == 1
    assert coverage["endpointsWithUnknownNet"] == 1
    assert coverage["namedComponentIdsSeen"] == 1
    assert coverage["unnamedComponentIdsSeen"] == 2
    assert coverage["contradictoryComponentIds"] == 0
    dumped = json.loads(
        json.dumps(
            {
                "endpoints": [e.to_dict() for e in endpoints],
                "coverage": coverage,
            },
            sort_keys=True,
        )
    )
    assert dumped["coverage"] == coverage
    assert dumped["endpoints"] == [e.to_dict() for e in endpoints]

    unnamed = by_id["pad_unnamed"]
    assert unnamed.owner_kind == "unnamed_placement_pad"
    assert unnamed.component_id == "C_UNNAMED"
    assert unnamed.net == "OUT"
    assert unnamed.x == 3.0 and unnamed.y == 4.0
    assert unnamed.width is None and unnamed.height is None
    assert unnamed.hole_type == ""
    assert unnamed.hole_diameter == 4.0
    assert unnamed.hole_width == 4.0
    assert unnamed.hole_height == 4.0
    assert unnamed.plated is False
    assert unnamed.effective_layer_ids is None
    assert unnamed.copper_layers_unknown is True
    assert unnamed.has_hole is True

    free = by_id["pad_free"]
    assert free.owner_kind == "unassigned_pad"
    assert free.component_id is None
    assert free.net == "PE"
    assert free.hole_diameter == 6.0
    assert free.hole_width == 6.0
    assert free.hole_height == 6.0
    assert free.plated is True
    assert free.effective_layer_ids is None

    slot = by_id["pad_slot"]
    assert slot.owner_kind == "unassigned_pad"
    assert slot.hole_type == "SLOT"
    assert slot.hole_diameter is None
    assert slot.hole_width == 5.0
    assert slot.hole_height == 2.0
    assert slot.plated is False

    no_pos = by_id["pad_free_unknown"]
    assert no_pos.x is None and no_pos.y is None
    assert no_pos.net is None
    assert no_pos.hole_diameter == 3.0
    assert no_pos.plated is None
    assert no_pos.has_hole is True


def test_live_contradictory_component_id_is_not_claimed_as_endpoint():
    readback = {
        "kind": "pcb",
        "components": [
            {"primitiveId": "C_DUP", "designator": "R1"},
            {"primitiveId": "C_DUP", "designator": None},
        ],
        "primitives": [
            {"__meta": {"unavailable": [], "returned": 1}},
            {
                "namespace": "pcb_PrimitivePad",
                "primitiveId": "pad_dup",
                "fields": {
                    "ComponentId": "C_DUP",
                    "Net": "PE",
                    "X": 1.0,
                    "Y": 2.0,
                },
            },
        ],
    }
    result = endpoints_from_pcb_readback(readback)
    assert result["endpoints"] == []
    assert result["coverage"]["componentPadPrimitivesSkipped"] == 1
    assert result["coverage"]["contradictoryComponentIds"] == 1
    assert result["coverage"]["unnamedPlacementPadCount"] == 0


def test_summary_judgement_counts_coverage_and_order_invariance():
    endpoints = [
        _endpoint(
            "pe_plated",
            net="PE",
            owner_kind="unassigned_pad",
            hole_type="ROUND",
            hole_width=1.0,
            hole_height=1.0,
            hole_diameter=1.0,
            plated=True,
            effective_layer_ids=None,
        ),
        _endpoint(
            "pe_unknown",
            net="PE",
            owner_kind="unnamed_placement_pad",
            hole_type="ROUND",
            hole_width=2.0,
            hole_height=2.0,
            hole_diameter=2.0,
            plated=None,
            effective_layer_ids=(),
        ),
        _endpoint(
            "gnd_connected",
            net="GND",
            hole_type="ROUND",
            hole_width=3.0,
            hole_height=3.0,
            hole_diameter=3.0,
            plated=False,
            effective_layer_ids=(1, 2),
        ),
        _endpoint("no_net_none", net=None, effective_layer_ids=None),
        _endpoint("no_net_empty", net="", effective_layer_ids=None),
    ]
    coverage = {
        "source": "synthetic",
        "primitivesMeta": {"unavailable": [], "returned": 2},
    }

    summary = summarize_board_endpoints(
        endpoints, component_nets={"GND"}, coverage=coverage
    )
    assert summary["version"] == 1
    assert summary["totalEndpoints"] == 5
    assert summary["coverage"] == coverage
    assert summary["byNet"] == [
        {
            "net": "GND",
            "endpointCount": 1,
            "hasComponentPins": True,
            "requiresExternalCircuitEvidence": False,
            "statusText": CONNECTED_TEXT,
        },
        {
            "net": "PE",
            "endpointCount": 2,
            "hasComponentPins": False,
            "requiresExternalCircuitEvidence": True,
            "statusText": EXTERNAL_TEXT,
        },
    ]
    assert summary["counts"] == {
        "platedHoleEndpointCount": 1,
        "bareMechanicalHoleCount": 1,
        "unknownPlatedCount": 1,
        "noNetEndpointCount": 2,
        "copperLayerUnknownCount": 3,
    }
    assert json.loads(json.dumps(summary, sort_keys=True)) == summary

    reversed_summary = summarize_board_endpoints(
        list(reversed(endpoints)), component_nets={"GND"}, coverage=coverage
    )
    assert reversed_summary == summary

    without_component_nets = summarize_board_endpoints(endpoints)
    assert without_component_nets["coverage"] is None
    assert {
        row["net"]: row["requiresExternalCircuitEvidence"]
        for row in without_component_nets["byNet"]
    } == {"GND": True, "PE": True}
    assert all(
        row["statusText"] == EXTERNAL_TEXT
        for row in without_component_nets["byNet"]
    )


def test_geometry_and_live_consumers_are_equivalent_on_shared_facts():
    geometry_pads = [
        PadGeometry(
            id="pad_u",
            component="",
            component_id="m1",
            pin_number="5",
            net="PE",
            x=10.0,
            y=20.0,
            width=2.0,
            height=2.0,
            hole_type="ROUND",
            hole_diameter=1.0,
            hole_width=1.0,
            hole_height=1.0,
            plated=False,
            effective_layer_ids=None,
        ),
        PadGeometry(
            id="pad_f",
            component="",
            component_id=None,
            pin_number="2",
            net="GND",
            x=30.0,
            y=40.0,
            width=2.0,
            height=2.0,
            hole_type="ROUND",
            hole_diameter=2.0,
            hole_width=2.0,
            hole_height=2.0,
            plated=True,
            effective_layer_ids=None,
        ),
        PadGeometry(
            id="pad_named",
            component="R1",
            component_id="c1",
            pin_number="1",
            net="GND",
            x=50.0,
            y=60.0,
            width=2.0,
            height=2.0,
            hole_type="ROUND",
            hole_diameter=1.0,
            hole_width=1.0,
            hole_height=1.0,
            plated=True,
            effective_layer_ids=[1],
        ),
    ]
    readback = {
        "kind": "pcb",
        "components": [
            {"primitiveId": "c1", "designator": "R1"},
            {"primitiveId": "m1", "designator": None},
        ],
        "primitives": [
            {"__meta": {"unavailable": [], "returned": 3}},
            {
                "namespace": "pcb_PrimitivePad",
                "primitiveId": "pad_named",
                "fields": {
                    "ComponentId": "c1",
                    "Designator": "R1",
                    "PinNumber": "1",
                    "Net": "GND",
                    "X": 50.0,
                    "Y": 60.0,
                    "Width": 2.0,
                    "Height": 2.0,
                    "Hole": {
                        "holeType": "ROUND",
                        "width": 1.0,
                        "height": 1.0,
                        "Plated": True,
                    },
                },
            },
            {
                "namespace": "pcb_PrimitivePad",
                "primitiveId": "pad_u",
                "fields": {
                    "ComponentPrimitiveId": "m1",
                    "Designator": "",
                    "PinNumber": "5",
                    "Net": "PE",
                    "X": 10.0,
                    "Y": 20.0,
                    "Width": 2.0,
                    "Height": 2.0,
                    "Hole": {
                        "type": "ROUND",
                        "width": 1.0,
                        "height": 1.0,
                        "plated": False,
                    },
                },
            },
            {
                "namespace": "pcb_PrimitivePad",
                "primitiveId": "pad_f",
                "fields": {
                    "PrimitiveId": "pad_f",
                    "PinNumber": "2",
                    "Net": "GND",
                    "X": 30.0,
                    "Y": 40.0,
                    "Width": 2.0,
                    "Height": 2.0,
                    "HoleDiameter": 2.0,
                    "HoleWidth": 2.0,
                    "HoleHeight": 2.0,
                    "HoleType": "ROUND",
                    "Plated": True,
                },
            },
        ],
    }

    geometry_endpoints = endpoints_from_geometry_pads(geometry_pads)
    live_endpoints = endpoints_from_pcb_readback(readback)["endpoints"]
    assert [e.to_dict() for e in geometry_endpoints] == [
        e.to_dict() for e in live_endpoints
    ]
    assert [e.owner_kind for e in geometry_endpoints] == [
        "unassigned_pad",
        "unnamed_placement_pad",
    ]

    geometry_summary = summarize_board_endpoints(
        geometry_endpoints, component_nets={"GND"}
    )
    live_summary = summarize_board_endpoints(live_endpoints, component_nets={"GND"})
    assert geometry_summary == live_summary
    assert geometry_summary["byNet"] == [
        {
            "net": "GND",
            "endpointCount": 1,
            "hasComponentPins": True,
            "requiresExternalCircuitEvidence": False,
            "statusText": CONNECTED_TEXT,
        },
        {
            "net": "PE",
            "endpointCount": 1,
            "hasComponentPins": False,
            "requiresExternalCircuitEvidence": True,
            "statusText": EXTERNAL_TEXT,
        },
    ]


def test_public_fixtures_match_geometry_and_summary_judgement():
    fixture_paths = sorted(
        (Path(__file__).resolve().parent / "fixtures").glob("*.epro2")
    )
    assert fixture_paths
    matched_boards = 0
    matched_endpoints = 0
    for path in fixture_paths:
        source = load_epro2_source(path)
        footprints = source.footprints()
        for document in source.documents_of_type("PCB"):
            board = extract_board(document, footprints, source.stats)
            free_pads = [
                pad for pad in board.pads if not (pad.component or "").strip()
            ]
            if not free_pads:
                continue
            matched_boards += 1
            endpoints = endpoints_from_geometry_pads(board.pads)
            expected_count = sum(
                1 for pad in board.pads if not (pad.component or "").strip()
            )
            assert len(endpoints) == expected_count
            matched_endpoints += len(endpoints)
            for endpoint in endpoints:
                candidates = [
                    pad
                    for pad in free_pads
                    if pad.id == endpoint.primitive_id
                    and pad.x == endpoint.x
                    and pad.y == endpoint.y
                ]
                assert len(candidates) == 1
                pad = candidates[0]
                assert endpoint.net == pad.net
                assert endpoint.plated is pad.plated
                assert endpoint.x == pad.x
                assert endpoint.y == pad.y
                assert endpoint.owner_kind == "unnamed_placement_pad"

            component_nets = {
                pad.net
                for pad in board.pads
                if (pad.component or "").strip() and pad.net
            }
            summary = summarize_board_endpoints(
                endpoints, component_nets=component_nets
            )
            by_net = {row["net"]: row for row in summary["byNet"]}
            for endpoint in endpoints:
                if not endpoint.net:
                    continue
                row = by_net[endpoint.net]
                needs_external = endpoint.net not in component_nets
                assert (
                    row["requiresExternalCircuitEvidence"] is needs_external
                )
                assert row["statusText"] == (
                    EXTERNAL_TEXT if needs_external else CONNECTED_TEXT
                )
            assert (
                summary["counts"]["noNetEndpointCount"]
                == sum(1 for endpoint in endpoints if not endpoint.net)
            )
    assert matched_boards >= 1
    assert matched_endpoints >= 1
