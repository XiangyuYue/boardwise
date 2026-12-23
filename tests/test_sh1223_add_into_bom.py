"""1223: ``Add into BOM`` is exposed as a verbatim model fact.

Public contract: the schematic parser copies the placement's own
``Add into BOM`` ATTR into ``Component.props["Add into BOM"]``; when the page
omits it, the linked DEVICE ``META.attributes["Add into BOM"]`` answers; when
neither declares it, the key is absent and the props shape is unchanged. Values
are strings kept verbatim (no bool normalisation), exactly like
``Convert to PCB``. This batch exposes a fact only: no rule verdict changes.

All synthetic records use neutral names (``BRD_A``/``R1``...). The two real
fixtures are read-only; their names are public, repo-tracked test fixtures.
"""

from __future__ import annotations

import json
import zipfile
from collections import Counter
from pathlib import Path

from boardwise.core.geometry import BoardGeometry
from boardwise.core.model import DesignModel
from boardwise.engines.review import run_review
from boardwise.parsers.schematic import (
    LIBRARY_BOM_KEY,
    build_project_model,
    build_schematic_model,
)
from boardwise.rules.pcb.base import PcbReviewContext
from boardwise.rules.pcb.footprint import FootprintConsistency, declares_not_for_pcb

FIXTURES = Path(__file__).parent / "fixtures"
REAL_A = FIXTURES / "ch340_golden.epro2"
REAL_B = FIXTURES / "llc_board.epro2"

BOM = "Add into BOM"
CONVERT = "Convert to PCB"


def _record(type_: str, *, ticket: int, id: str | None = None,
            body: dict | None = None) -> str:
    envelope: dict = {"type": type_, "ticket": ticket}
    if id is not None:
        envelope["id"] = id
    text = json.dumps(envelope)
    return f"{text}|||" if body is None else f"{text}||{json.dumps(body)}|"


def _part(uid: str, ticket: int, *, x: float = 0.0) -> str:
    return _record("COMPONENT", ticket=ticket, id=uid, body={
        "partId": "R0603.1", "x": x, "y": 0.0, "rotation": 0,
        "isMirror": False, "zIndex": 5,
    })


def _attr(uid: str, parent: str, key: str, value: str, *, ticket: int) -> str:
    return _record("ATTR", ticket=ticket, id=uid, body={
        "parentId": parent, "key": key, "value": value,
    })


def _device(uuid: str, title: str, attributes: dict) -> list[str]:
    return [
        _record("DOCHEAD", ticket=0, body={
            "docType": "DEVICE", "uuid": uuid, "editVersion": "3.2.186",
        }),
        _record("META", ticket=0, id=f"meta-{uuid}", body={
            "title": title, "docType": 20, "attributes": attributes,
        }),
    ]


def _write_epro2(directory: Path, name: str, lines: list[str]) -> Path:
    path = directory / name
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("synth.epru", "\n".join(lines) + "\n")
        archive.writestr("project2.json", json.dumps({"title": "BRD_A"}))
    return path


def _synth(directory: Path, *, with_bom: bool) -> Path:
    """Paired synthetic page: same identity and Convert flags, optional BOM facts."""
    lib_attrs = {
        "Designator": "R?", "Supplier Footprint": "0603", "Name": "R-0603",
        CONVERT: "yes",
    }
    lib_with_bom = {**lib_attrs, BOM: "no"} if with_bom else dict(lib_attrs)
    lines = _device("dev-bom", "R-0603", lib_with_bom)
    lines += _device("dev-plain", "R-0603", lib_attrs)
    lines.append(_record("DOCHEAD", ticket=0, body={
        "docType": "SCH_PAGE", "uuid": "p1",
    }))
    cases = [
        ("R1", "dev-bom", "yes", []),
        ("R2", "dev-bom", None, []),
        ("R3", "dev-plain", None, []),
        ("R4", "dev-plain", "true", [(CONVERT, "False")]),
        ("R5", "dev-plain", "false", [(CONVERT, "yes")]),
        ("R6", "dev-plain", "no", [(CONVERT, "False")]),
        ("R7", "dev-plain", "yes", [(CONVERT, "False")]),
    ]
    ticket = 1
    for index, (ref, device_uuid, instance_bom, extra) in enumerate(cases):
        uid = f"c{index}"
        lines.append(_part(uid, ticket, x=50.0 * index))
        ticket += 1
        attrs = [("Designator", ref), ("Device", device_uuid), *extra]
        if with_bom and instance_bom is not None:
            attrs.append((BOM, instance_bom))
        for key, value in attrs:
            lines.append(_attr(
                f"a{index}-{key.replace(' ', '_')}", uid, key, value,
                ticket=ticket,
            ))
            ticket += 1
    return _write_epro2(
        directory, f"sh1223_synth_{'bom' if with_bom else 'plain'}.epro2", lines
    )


def _components(directory: Path, *, with_bom: bool) -> dict:
    project = build_project_model(_synth(directory, with_bom=with_bom))
    assert len(project.boards) == 1
    return project.boards[0].components


def _pcb_ctx(model: DesignModel) -> PcbReviewContext:
    return PcbReviewContext(
        board=BoardGeometry(source="synthetic", name="BRD_A"),
        board_title="BRD_A",
        model=model,
        pcb_model=DesignModel(),
        board_uuid="",
    )


def _duplicate(directory: Path, *, with_bom: bool) -> Path:
    attrs = {"Designator": "R?", "Supplier Footprint": "0603", "Name": "R-0603"}
    lines = _device("dev-r", "R-0603", attrs)
    lines.append(_record("DOCHEAD", ticket=0, body={
        "docType": "SCH_PAGE", "uuid": "p1",
    }))
    lines += [
        _part("c1", 1),
        _attr("a11", "c1", "Designator", "R1", ticket=2),
        _attr("a12", "c1", "Device", "dev-r", ticket=3),
        _attr("a13", "c1", "Value", "10k", ticket=4),
        _part("c2", 5, x=50.0),
        _attr("a21", "c2", "Designator", "R1", ticket=6),
        _attr("a22", "c2", "Device", "dev-r", ticket=7),
        _attr("a23", "c2", "Value", "20k", ticket=8),
    ]
    if with_bom:
        lines += [
            _attr("a14", "c1", BOM, "no", ticket=9),
            _attr("a24", "c2", BOM, "yes", ticket=10),
        ]
    return _write_epro2(
        directory, f"sh1223_dup_{'bom' if with_bom else 'plain'}.epro2", lines
    )


def test_the_library_key_mirrors_the_public_contract():
    assert LIBRARY_BOM_KEY == "add_into_bom"
    assert BOM == "Add into BOM" and CONVERT == "Convert to PCB"


def test_instance_value_is_verbatim_and_overrides_the_library(tmp_path):
    components = _components(tmp_path, with_bom=True)
    assert components["R1"].props[BOM] == "yes"
    assert isinstance(components["R1"].props[BOM], str)
    assert components["R1"].props[CONVERT] == "yes"


def test_library_value_falls_back_only_when_the_instance_omits_it(tmp_path):
    components = _components(tmp_path, with_bom=True)
    assert components["R2"].props[BOM] == "no"
    assert isinstance(components["R2"].props[BOM], str)


def test_both_absent_keeps_the_old_props_shape_byte_for_byte(tmp_path):
    declared = _components(tmp_path, with_bom=True)
    baseline = _components(tmp_path, with_bom=False)
    assert BOM not in declared["R3"].props
    assert BOM not in baseline["R3"].props
    assert declared["R3"].props == baseline["R3"].props
    assert (
        json.dumps(declared["R3"].props, sort_keys=True, ensure_ascii=False)
        == json.dumps(baseline["R3"].props, sort_keys=True, ensure_ascii=False)
    )
    assert set(declared["R3"].props) == {
        CONVERT, "Supplier Footprint", "device_name", "device_uuid",
        "identity_provenance",
    }


def test_verbatim_values_do_not_alter_convert_to_pcb(tmp_path):
    declared = _components(tmp_path, with_bom=True)
    baseline = _components(tmp_path, with_bom=False)
    expected = {
        "R1": ("yes", "yes"),
        "R4": ("true", "False"),
        "R5": ("false", "yes"),
        "R6": ("no", "False"),
        "R7": ("yes", "False"),
    }
    for ref, (bom, convert) in expected.items():
        assert declared[ref].props[BOM] == bom, ref
        assert isinstance(declared[ref].props[BOM], str), ref
        assert declared[ref].props[CONVERT] == convert, ref
        assert baseline[ref].props[CONVERT] == convert, ref
        assert BOM not in baseline[ref].props, ref


def test_existing_convert_to_pcb_consumer_is_equivalent(tmp_path):
    declared = _components(tmp_path, with_bom=True)
    baseline = _components(tmp_path, with_bom=False)
    expected = {
        "R1": False, "R2": False, "R3": False, "R4": True,
        "R5": False, "R6": True, "R7": True,
    }
    for ref, value in expected.items():
        assert declares_not_for_pcb(declared[ref]) is value, ref
        assert declares_not_for_pcb(declared[ref]) == declares_not_for_pcb(baseline[ref]), ref

    rule = FootprintConsistency()
    rows_declared = rule.check(
        _pcb_ctx(DesignModel(components=dict(declared)))
    )
    rows_baseline = rule.check(
        _pcb_ctx(DesignModel(components=dict(baseline)))
    )

    def signature(rows):
        return [
            (row.severity, row.message, tuple(row.evidence),
             row.target.component_ref if row.target is not None else None)
            for row in rows
        ]

    assert signature(rows_declared) == signature(rows_baseline)


def test_component_props_serialization_reads_the_verbatim_key(tmp_path):
    declared = build_schematic_model(_synth(tmp_path, with_bom=True))
    baseline = build_schematic_model(_synth(tmp_path, with_bom=False))
    with_key = declared.components["R4"].props
    without_key = baseline.components["R4"].props
    assert with_key[BOM] == "true" and isinstance(with_key[BOM], str)
    assert BOM not in without_key
    assert set(with_key) - set(without_key) == {BOM}
    assert {k: v for k, v in with_key.items() if k != BOM} == without_key
    assert (
        json.dumps({k: v for k, v in with_key.items() if k != BOM},
                   sort_keys=True, ensure_ascii=False)
        == json.dumps(without_key, sort_keys=True, ensure_ascii=False)
    )


def test_two_public_read_only_fixtures_carry_verbatim_bom_values():
    model_a = build_project_model(REAL_A)
    assert len(model_a.boards) == 1
    comps_a = model_a.boards[0].components
    assert len(comps_a) == 17
    assert Counter(c.props.get(BOM, "<absent>") for c in comps_a.values()) == {
        "yes": 17,
    }
    assert all(isinstance(c.props[BOM], str) for c in comps_a.values())
    assert comps_a["U1"].props[BOM] == "yes"
    assert comps_a["U1"].props[CONVERT] == "yes"

    model_b = build_project_model(REAL_B)
    assert len(model_b.boards) == 1
    comps_b = model_b.boards[0].components
    assert len(comps_b) == 47
    assert Counter(c.props.get(BOM, "<absent>") for c in comps_b.values()) == {
        "yes": 20, "": 27,
    }
    assert comps_b["U1"].props[BOM] == "yes"
    assert comps_b["R1"].props[BOM] == ""
    assert comps_b["R1"].props[CONVERT] == ""


def test_duplicate_designator_findings_do_not_change_with_the_new_key(tmp_path):
    """1223: the new key is now consumed by the three-tier duplicate rule.

    The historical function name is kept, but the contract moved on: an
    undeclared pair (baseline) is still ERROR, a no/yes mixed pair (declared)
    is WARN, and all copies explicitly ``Add into BOM=no`` is INFO.
    """
    baseline_model = build_project_model(_duplicate(tmp_path, with_bom=False))
    declared_model = build_project_model(_duplicate(tmp_path, with_bom=True))

    def duplicate_findings(model):
        return [
            (finding.rule_id, finding.severity, finding.message,
             str(finding.target))
            for finding in run_review(model)
            if finding.rule_id == "conn-duplicate-designators"
        ]

    baseline = duplicate_findings(baseline_model)
    declared = duplicate_findings(declared_model)
    assert baseline, "paired fixture must exercise the duplicate rule"
    assert [row[1] for row in baseline] == ["ERROR"]
    assert [row[1] for row in declared] == ["WARN"]
    assert declared != baseline
    assert declared_model.components["R1"].props[BOM] == "no"
    assert BOM not in baseline_model.components["R1"].props

    board = declared_model.boards[0]
    placements = board.duplicate_placement_flags["R1"]
    assert [item["add_into_bom"] for item in placements] == ["no", "yes"]
    board.duplicate_placement_flags = {
        "R1": [{**item, "add_into_bom": "no"} for item in placements],
    }
    assert [row[1] for row in duplicate_findings(declared_model)] == ["INFO"]
