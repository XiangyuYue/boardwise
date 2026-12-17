"""708C: the official ``sections`` read projected onto the existing flat census.

The official CLI answers one ``sections`` document; ``drawapply.guard_problems``
consumes the flat ``sch.geometry`` dump.  These tests pin the projection between
the two — same primitive fingerprint and digest for the same page, and zero writes
whenever a section is missing, unavailable, failed, malformed, ambiguous or from
another page.  Nothing here contacts an editor: the runner is
``test_lceda_apply.FakeHost`` and a "host" is a JSON payload.
"""

from __future__ import annotations

import copy
from typing import Any

import pytest

from boardwise.core.changeplan import PlanDrawBaseline
from boardwise.engines import drawapply
from boardwise.engines import lcedaapply as m

from test_lceda_apply import (
    FORBIDDEN_IN_SOURCE,
    PAGE,
    PROJECT,
    FakeHost,
    applier,
    make_plan,
    matching_pins,
)

SECTIONS = tuple(m.OFFICIAL_GEOMETRY_SECTIONS.values())
NAMESPACES = tuple(m.OFFICIAL_GEOMETRY_SECTIONS)

#: One page with content in every section: a part carrying value/OtherProperty,
#: a polyline wire, a pin, a net label, and one of each drawing primitive.
ROWS: dict[str, list[dict[str, Any]]] = {
    "components": [
        {
            "primitiveId": "c1",
            "state": {
                "PrimitiveId": "c1", "X": 100.0, "Y": 200.0, "Rotation": 90.0,
                "Designator": "U1", "ComponentType": "part",
                "OtherProperty": {
                    "Value": "LM2596", "Manufacturer": "TI", "Footprint": "SOP-8",
                },
            },
        },
        {
            "primitiveId": "c2",
            "state": {
                "PrimitiveId": "c2", "X": 110.0, "Y": 200.0, "Rotation": 0.0,
                "Designator": "", "ComponentType": "netflag", "Net": "GND",
            },
        },
    ],
    "wires": [{
        "primitiveId": "w1",
        "state": {
            "PrimitiveId": "w1", "Net": "VIN", "Line": [
                100.0, 200.0, 140.0, 200.0, 140.0, 230.0,
            ],
        },
    }],
    "pins": [{
        # top-level id absent: the projection must fall back to state.PrimitiveId
        "primitiveId": None,
        "state": {
            "PrimitiveId": "p1", "PinNumber": "1", "Designator": "U1",
            "X": 100.0, "Y": 200.0, "Net": "VIN",
        },
    }],
    "netlabels": [{
        "primitiveId": "n1",
        "state": {
            "PrimitiveId": "n1", "Net": "VIN", "Text": "VIN", "X": 150.0, "Y": 210.0,
        },
    }],
    "texts": [{
        "primitiveId": "t1",
        "state": {"PrimitiveId": "t1", "Text": "note", "X": 200.0, "Y": 300.0},
    }],
    "buses": [{
        "primitiveId": "b1",
        "state": {"PrimitiveId": "b1", "Net": "ADDR", "Line": [10.0, 10.0, 20.0, 10.0]},
    }],
    "circles": [{
        "primitiveId": "o1",
        "state": {"PrimitiveId": "o1", "CenterX": 50.0, "CenterY": 60.0, "Radius": 5.0},
    }],
    "rectangles": [{
        "primitiveId": "r1",
        "state": {"PrimitiveId": "r1", "X": 1.0, "Y": 2.0, "Width": 30.0, "Height": 40.0},
    }],
    "arcs": [{
        "primitiveId": "a1",
        "state": {"PrimitiveId": "a1", "StartX": 0.0, "StartY": 0.0, "EndX": 9.0},
    }],
    "polygons": [{
        "primitiveId": "g1",
        "state": {
            "PrimitiveId": "g1", "Points": [0.0, 0.0, 10.0, 0.0, 10.0, 10.0],
        },
    }],
}


def _rows(rows: dict[str, list[dict[str, Any]]] | None = None) -> dict[str, Any]:
    return copy.deepcopy(ROWS if rows is None else rows)


def flat_geometry(rows: dict[str, list[dict[str, Any]]] | None = None) -> dict[str, Any]:
    """The flat dump ``sch.geometry`` promises, built from the same rows."""
    source = _rows(rows)
    flat: dict[str, Any] = {key: source[key] for key in SECTIONS}
    available = {key: True for key in SECTIONS}
    available["bboxes"] = False
    flat["bboxes"] = {}
    flat["meta"] = {
        "available": available,
        "sheets": [
            row["primitiveId"] for row in source["components"]
            if str(row["state"].get("ComponentType") or "") == "sheet"
        ],
    }
    return flat


def official_geometry(
    rows: dict[str, list[dict[str, Any]]] | None = None, *, page: str = PAGE,
) -> dict[str, Any]:
    """The transport's ``sections`` answer, built from the same rows."""
    source = _rows(rows)
    sections = {
        namespace: {"available": True, "items": source[key]}
        for namespace, key in m.OFFICIAL_GEOMETRY_SECTIONS.items()
    }
    return {"pageUuid": page, "sections": sections}


def baseline_of(geometry: dict[str, Any]) -> PlanDrawBaseline:
    census = drawapply.canvas_census(geometry)
    return PlanDrawBaseline(
        page_uuid=PAGE,
        components=census.components,
        wire_count=census.wire_count,
        netflag_count=census.netflag_count,
        netlabel_count=census.netlabel_count,
        unnumbered_count=census.unnumbered_count,
        pin_count=census.pin_count,
        digest=census.digest,
    )


def plan_with(baseline: PlanDrawBaseline):
    plan = make_plan()
    plan.change.draw_baseline = baseline
    return plan


def _empty_rows() -> dict[str, list[dict[str, Any]]]:
    return {key: [] for key in SECTIONS}


# ---------------------------------------------------------------------------
# 1. equivalence: the official read and the flat dump are the same page
# ---------------------------------------------------------------------------

def test_official_sections_project_to_the_flat_census() -> None:
    projected, problem = m._project_official_sections(official_geometry(), PAGE)
    assert problem is None
    flat = flat_geometry()

    official_rows = drawapply.primitive_fingerprint(projected)
    flat_rows = drawapply.primitive_fingerprint(flat)
    assert official_rows == flat_rows
    assert {row["section"] for row in official_rows} == set(SECTIONS)
    assert drawapply.canvas_census(projected).digest == drawapply.canvas_census(flat).digest
    # the value/OtherProperty, polyline, pin and net-label rows all survived
    part = next(row for row in official_rows if row["section"] == "components")
    assert part["state"]["OtherProperty"]["Value"] == "LM2596"
    assert any(row["section"] == "wires" and len(row["state"]["Line"]) == 6
               for row in official_rows)
    assert any(row["section"] == "pins" and row["id"] == "p1" for row in official_rows)
    assert any(row["section"] == "netlabels" and row["id"] == "n1" for row in official_rows)


def test_an_empty_official_page_matches_the_empty_flat_digest() -> None:
    projected, problem = m._project_official_sections(official_geometry(_empty_rows()), PAGE)
    assert problem is None
    assert drawapply.canvas_census(projected).digest == (
        drawapply.canvas_census(flat_geometry(_empty_rows())).digest
    )


def test_a_matching_official_baseline_lands_the_fake_plan() -> None:
    host = FakeHost(pins=matching_pins(), geometry=official_geometry())
    report = applier(host).execute_plan(plan_with(baseline_of(flat_geometry())))
    assert report["outcome"] == "ok", report.get("stopped")
    assert host.calls[0] == m.ACTION_GEOMETRY
    assert [kind for kind, _ in host.created] == ["component", "wire", "power"]


def test_a_flat_dump_keeps_the_old_behaviour() -> None:
    flat = flat_geometry()
    host = FakeHost(pins=matching_pins(), geometry=flat)
    report = applier(host).execute_plan(plan_with(baseline_of(flat)))
    assert report["outcome"] == "ok", report.get("stopped")
    assert host.calls[0] == m.ACTION_GEOMETRY


# ---------------------------------------------------------------------------
# 2. a different page / a bad digest is refused with zero writes
# ---------------------------------------------------------------------------

def test_a_changed_point_after_the_plan_refuses_with_zero_writes() -> None:
    rows = _rows()
    plan = plan_with(baseline_of(flat_geometry(rows)))
    rows["polygons"][0]["state"]["Points"] = [0.0, 0.0, 99.0, 0.0, 10.0, 10.0]
    host = FakeHost(pins=matching_pins(), geometry=official_geometry(rows))

    with pytest.raises(m.LcedaPlanError) as caught:
        applier(host).execute_plan(plan)
    assert caught.value.code == "UNVERIFIED_BASELINE"
    assert caught.value.detail["problems"]
    assert host.created == []


def test_a_wrong_recorded_digest_refuses_with_zero_writes() -> None:
    plan = plan_with(PlanDrawBaseline(page_uuid=PAGE, digest="a" * 64))
    host = FakeHost(pins=matching_pins(), geometry=official_geometry())

    with pytest.raises(m.LcedaPlanError) as caught:
        applier(host).execute_plan(plan)
    assert caught.value.code == "UNVERIFIED_BASELINE"
    assert host.created == []


# ---------------------------------------------------------------------------
# 3. every projection defect is unknown, never an empty section
# ---------------------------------------------------------------------------

def _missing_section(payload: dict[str, Any]) -> None:
    del payload["sections"]["sch_PrimitiveArc"]


def _unavailable(payload: dict[str, Any]) -> None:
    payload["sections"]["sch_PrimitiveBus"]["available"] = False


def _reason(payload: dict[str, Any]) -> None:
    payload["sections"]["sch_PrimitiveText"]["reason"] = "getAll threw"


def _read_errors(payload: dict[str, Any]) -> None:
    payload["sections"]["sch_PrimitivePin"]["readErrors"] = ["read getState_X failed"]


def _items_not_a_list(payload: dict[str, Any]) -> None:
    payload["sections"]["sch_PrimitiveWire"]["items"] = {"w1": True}


def _item_not_a_mapping(payload: dict[str, Any]) -> None:
    payload["sections"]["sch_PrimitiveCircle"]["items"] = ["c1"]


def _state_not_a_mapping(payload: dict[str, Any]) -> None:
    payload["sections"]["sch_PrimitiveComponent"]["items"][0]["state"] = "U1"


def _state_missing(payload: dict[str, Any]) -> None:
    del payload["sections"]["sch_PrimitiveText"]["items"][0]["state"]


def _missing_id(payload: dict[str, Any]) -> None:
    item = payload["sections"]["sch_PrimitiveRectangle"]["items"][0]
    item["primitiveId"] = None
    item["state"].pop("PrimitiveId")


def _duplicate_id(payload: dict[str, Any]) -> None:
    items = payload["sections"]["sch_PrimitivePin"]["items"]
    items.append(copy.deepcopy(items[0]))


def _wrong_page(payload: dict[str, Any]) -> None:
    payload["pageUuid"] = "some-other-page"


@pytest.mark.parametrize(
    ("mutate", "marker"),
    [
        (_missing_section, "did not carry"),
        (_unavailable, "could not be read"),
        (_reason, "discloses a read failure"),
        (_read_errors, "discloses readErrors"),
        (_items_not_a_list, "not a primitive list"),
        (_item_not_a_mapping, "is not a mapping"),
        (_state_not_a_mapping, "no state mapping"),
        (_state_missing, "no state mapping"),
        (_missing_id, "no primitiveId"),
        (_duplicate_id, "twice"),
        (_wrong_page, "not the authorised page"),
    ],
    ids=[
        "missing-section", "unavailable", "reason", "readErrors", "non-list",
        "item-not-mapping", "bad-state", "missing-state", "missing-id",
        "duplicate-id", "wrong-page",
    ],
)
def test_a_projection_defect_is_unverified_with_zero_writes(mutate, marker: str) -> None:
    payload = official_geometry()
    mutate(payload)
    host = FakeHost(pins=matching_pins(), geometry=payload)

    with pytest.raises(m.LcedaPlanError) as caught:
        applier(host).execute_plan(plan_with(baseline_of(flat_geometry())))

    assert caught.value.code == "UNVERIFIED_BASELINE"
    assert marker in caught.value.message, caught.value.message
    assert caught.value.detail["pageUuid"] == PAGE
    assert host.calls == [m.ACTION_GEOMETRY]
    assert host.created == []


# ---------------------------------------------------------------------------
# 4. V4: the attribute-derived net label projects like the native row
# ---------------------------------------------------------------------------

def _attribute_rows() -> dict[str, list[dict[str, Any]]]:
    rows = _rows()
    # What the connector's fallback answers for a V4 page: the net label is the
    # wire's own `Name` attribute (or a `Key=='NET'` one), dumped as its state.
    rows["netlabels"] = [
        {
            "primitiveId": "attr-net",
            "state": {
                "PrimitiveId": "attr-net", "Key": "Name", "Value": "VIN",
                "ParentPrimitiveId": "w1", "X": 150.0, "Y": 210.0,
            },
        },
        {
            "primitiveId": "attr-2",
            "state": {
                "PrimitiveId": "attr-2", "Key": "NET", "Value": "VIN",
                "ParentPrimitiveId": "w1",
            },
        },
    ]
    return rows


def test_the_v4_attribute_netlabel_shape_projects_equivalently() -> None:
    rows = _attribute_rows()
    projected, problem = m._project_official_sections(official_geometry(rows), PAGE)
    assert problem is None
    assert drawapply.primitive_fingerprint(projected) == (
        drawapply.primitive_fingerprint(flat_geometry(rows))
    )
    assert drawapply.canvas_census(projected).digest == (
        drawapply.canvas_census(flat_geometry(rows)).digest
    )

    host = FakeHost(pins=matching_pins(), geometry=official_geometry(rows))
    report = applier(host).execute_plan(plan_with(baseline_of(flat_geometry(rows))))
    assert report["outcome"] == "ok", report.get("stopped")
    assert host.created and host.created[0][0] == "component"


# ---------------------------------------------------------------------------
# 5. the snippet carries the whole read, not a five-field approximation
# ---------------------------------------------------------------------------

def test_the_geometry_snippet_reads_every_namespace_and_the_deep_state() -> None:
    source = m.build_source(
        m.ACTION_GEOMETRY, {},
        expected_project_uuid=PROJECT, expected_page_uuid=PAGE,
    )
    for namespace in NAMESPACES:
        assert namespace in source
    for marker in (
        "getAllPrimitiveId", "getAll", "getState_", "__truncated",
        "MaxArray", "4, 512", "sch_PrimitiveAttribute", "ParentPrimitiveId",
        "instanceof Blob", "__bwNativeAbsent", "call getState_",
    ):
        assert marker in source, marker
    # the old five-field row is not the state any more
    assert "['X', 'Y', 'Rotation', 'Net', 'Designator']" not in source
    for forbidden in FORBIDDEN_IN_SOURCE:
        assert forbidden not in source, forbidden
