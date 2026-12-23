"""1223: per-placement assembly flags for duplicated designators.

``DesignModel.duplicate_placement_flags`` is a facts-only extension: for every
designator a board places at least twice (same page or across pages of one
board) it records each placement's own assembly-related ``Component.props``
facts, in placement traversal order. It never includes single placements or a
552 merged multi-unit part, and it is consumed by the duplicate-designators
three-tier assembly triage (1223).

All synthetic records use neutral names (``BRD_A``/``R1`` ...). Public
``.epro2`` fixtures are read-only and selected by sorted glob, never by a
hard-coded real name.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from boardwise.core.model import BoardModel, DesignModel
from boardwise.engines.review import run_review
from boardwise.parsers.schematic import build_project_model, build_schematic_model
from boardwise.rules.connectivity import DuplicateDesignators

FIXTURES = Path(__file__).parent / "fixtures"
BOM = "Add into BOM"
CONVERT = "Convert to PCB"
FLAG_KEYS = {
    "page", "has_add_into_bom", "add_into_bom",
    "has_convert_to_pcb", "convert_to_pcb",
}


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


def _page_head(uuid: str) -> list[str]:
    return [
        _record("DOCHEAD", ticket=0, body={"docType": "SCH_PAGE", "uuid": uuid}),
        _record("CANVAS", ticket=0, id=f"canvas-{uuid}", body={
            "originX": 0, "originY": 0, "unit": "0.01inch",
        }),
    ]


def _placement(prefix: str, index: int, *, x: float, designator: str,
               device: str, ticket: int, value: str | None = None,
               extra: list[tuple[str, str]] | None = None) -> tuple[list[str], int]:
    uid = f"{prefix}-c{index}"
    lines = [_part(uid, ticket, x=x)]
    ticket += 1
    attrs: list[tuple[str, str]] = [
        ("Designator", designator), ("Device", device),
    ]
    if value is not None:
        attrs.append(("Value", value))
    attrs += list(extra or [])
    for pos, (key, val) in enumerate(attrs):
        lines.append(_attr(
            f"{prefix}-a{index}-{pos}-{key.replace(' ', '_')}",
            uid, key, val, ticket=ticket,
        ))
        ticket += 1
    return lines, ticket


def _write_epro2(directory: Path, name: str, lines: list[str]) -> Path:
    path = directory / name
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("synth.epru", "\n".join(lines) + "\n")
        archive.writestr("project2.json", json.dumps({"title": "BRD_A"}))
    return path


def _same_page_duplicate(directory: Path, *, with_bom: bool = True) -> Path:
    lines = _device("dev-main", "R-0603", {"Designator": "R?", "Name": "R-0603"})
    lines += _page_head("p1")
    ticket = 10
    extra1 = [(BOM, "yes"), (CONVERT, "yes")] if with_bom else []
    extra2 = [(BOM, "no"), (CONVERT, "False")] if with_bom else []
    for args in (
        dict(x=0.0, designator="R1", device="dev-main", value="10k", extra=extra1),
        dict(x=50.0, designator="R1", device="dev-main", value="1k", extra=extra2),
        dict(x=100.0, designator="R2", device="dev-main", value="2k", extra=[]),
    ):
        chunk, ticket = _placement("c", ticket, ticket=ticket, **args)
        lines += chunk
    return _write_epro2(
        directory, f"sh1223_same_{'bom' if with_bom else 'plain'}.epro2", lines
    )


def _cross_page_duplicate(directory: Path) -> Path:
    lines = _device("dev-main", "R-0603", {"Designator": "R?", "Name": "R-0603"})
    ticket = 10
    for page, x, bom, convert in (
        ("p1", 0.0, "no", "yes"),
        ("p2", 50.0, "yes", "False"),
    ):
        lines += _page_head(page)
        chunk, ticket = _placement(
            f"x-{page}", 0, x=x, designator="R1", device="dev-main",
            ticket=ticket, value=f"v-{page}",
            extra=[(BOM, bom), (CONVERT, convert)],
        )
        lines += chunk
    return _write_epro2(directory, "sh1223_cross_page.epro2", lines)


def _library_fallback_duplicate(directory: Path) -> Path:
    lines = _device("dev-lib", "R-0603", {
        "Designator": "R?", "Name": "R-0603", BOM: "no", CONVERT: "yes",
    })
    lines += _device("dev-plain", "R-0603", {"Designator": "R?", "Name": "R-0603"})
    lines += _page_head("p1")
    ticket = 10
    cases = (
        ("R1", "dev-lib", None, "1k"),
        ("R1", "dev-lib", [(BOM, "yes"), (CONVERT, "False")], "2k"),
        ("R2", "dev-plain", None, "3k"),
        ("R2", "dev-plain", None, "4k"),
    )
    for index, (ref, device, extra, value) in enumerate(cases):
        chunk, ticket = _placement(
            "lib", index, x=50.0 * index, designator=ref, device=device,
            ticket=ticket, value=value, extra=extra,
        )
        lines += chunk
    return _write_epro2(directory, "sh1223_library.epro2", lines)


def _model(directory: Path, path: Path) -> BoardModel:
    del directory
    return build_schematic_model(path)


def test_same_page_duplicate_keeps_each_placement_own_flags(tmp_path):
    model = _model(tmp_path, _same_page_duplicate(tmp_path, with_bom=True))
    assert model.duplicate_designators == ["R1"]
    assert model.cross_page_designators == {}
    assert list(model.duplicate_placement_flags) == ["R1"]
    flags = model.duplicate_placement_flags["R1"]
    assert len(flags) == 2
    assert set(flags[0]) == FLAG_KEYS and set(flags[1]) == FLAG_KEYS
    assert flags[0] == {
        "page": "p1", "has_add_into_bom": True, "add_into_bom": "yes",
        "has_convert_to_pcb": True, "convert_to_pcb": "yes",
    }
    assert flags[1] == {
        "page": "p1", "has_add_into_bom": True, "add_into_bom": "no",
        "has_convert_to_pcb": True, "convert_to_pcb": "False",
    }
    # The model still keeps the first placement only; the kept component's
    # props are untouched while the second copy's different flags survive on
    # the new field.
    assert model.components["R1"].value == "10k"
    assert model.components["R1"].props[BOM] == "yes"
    assert "R2" not in model.duplicate_placement_flags


def test_cross_page_duplicate_flags_carry_each_page(tmp_path):
    model = _model(tmp_path, _cross_page_duplicate(tmp_path))
    assert model.duplicate_designators == []
    assert model.cross_page_designators == {"R1": ["p1", "p2"]}
    flags = model.duplicate_placement_flags["R1"]
    assert [item["page"] for item in flags] == ["p1", "p2"]
    assert [item["add_into_bom"] for item in flags] == ["no", "yes"]
    assert [item["convert_to_pcb"] for item in flags] == ["yes", "False"]
    assert all(item["has_add_into_bom"] for item in flags)
    assert all(item["has_convert_to_pcb"] for item in flags)
    assert model.components["R1"].value == "v-p1"


def test_library_fallback_is_per_copy_and_instance_overrides(tmp_path):
    model = _model(tmp_path, _library_fallback_duplicate(tmp_path))
    assert model.duplicate_designators == ["R1", "R2"]
    first, second = model.duplicate_placement_flags["R1"]
    assert first == {
        "page": "p1", "has_add_into_bom": True, "add_into_bom": "no",
        "has_convert_to_pcb": True, "convert_to_pcb": "yes",
    }
    assert second == {
        "page": "p1", "has_add_into_bom": True, "add_into_bom": "yes",
        "has_convert_to_pcb": True, "convert_to_pcb": "False",
    }
    # A duplicate that declares nothing anywhere keeps absent as absent.
    for item in model.duplicate_placement_flags["R2"]:
        assert item["has_add_into_bom"] is False
        assert item["add_into_bom"] is None
        assert item["has_convert_to_pcb"] is False
        assert item["convert_to_pcb"] is None


def test_no_duplicates_means_empty_and_default_models_are_empty(tmp_path):
    lines = _device("dev-main", "R-0603", {"Designator": "R?", "Name": "R-0603"})
    lines += _page_head("p1")
    chunk, _ = _placement("single", 0, x=0.0, designator="R1",
                          device="dev-main", ticket=10, value="1k")
    lines += chunk
    model = _model(tmp_path, _write_epro2(tmp_path, "sh1223_single.epro2", lines))
    assert model.duplicate_designators == [] and model.cross_page_designators == {}
    assert model.duplicate_placement_flags == {}
    assert DesignModel().duplicate_placement_flags == {}
    board = BoardModel()
    assert board.duplicate_placement_flags == {}
    # Inherited field, still a fresh dict per instance.
    board.duplicate_placement_flags["R1"] = []
    assert DesignModel().duplicate_placement_flags == {}


def test_verbatim_values_and_json_serialization(tmp_path):
    model = _model(tmp_path, _same_page_duplicate(tmp_path, with_bom=True))
    flags = model.duplicate_placement_flags
    assert isinstance(flags["R1"][0]["add_into_bom"], str)
    assert flags["R1"][0]["add_into_bom"] == "yes"
    assert flags["R1"][1]["add_into_bom"] == "no"
    encoded = json.dumps(flags, sort_keys=True, ensure_ascii=False)
    decoded = json.loads(encoded)
    assert decoded == flags
    assert '"add_into_bom": "yes"' in encoded and '"add_into_bom": "no"' in encoded
    # Boolean values already on a props mapping are copied as-is (the field
    # does no normalisation); the dataclass attachment stays JSON-serialisable.
    manual = DesignModel()
    manual.duplicate_placement_flags["R1"] = [{
        "page": "p1", "has_add_into_bom": True, "add_into_bom": True,
        "has_convert_to_pcb": True, "convert_to_pcb": False,
    }]
    assert manual.duplicate_placement_flags["R1"][0]["add_into_bom"] is True
    assert manual.duplicate_placement_flags["R1"][0]["convert_to_pcb"] is False
    assert json.loads(json.dumps(manual.duplicate_placement_flags))[
        "R1"
    ][0]["convert_to_pcb"] is False


def test_duplicate_rule_output_follows_the_three_tiers_with_the_field(tmp_path):
    """The parser batch exposed the flags without a ruling; 1223 consumes them.

    A mixed pair (one fitted copy, one explicitly unmounted copy) is WARN;
    all copies explicitly unmounted is INFO; fitted or undeclared copies keep
    the legacy ERROR. Clearing the field restores the legacy ERROR, so the
    default no-facts path is unchanged.
    """
    path_bom = _same_page_duplicate(tmp_path, with_bom=True)
    path_plain = _same_page_duplicate(tmp_path, with_bom=False)

    def signature(rows):
        return [
            (row.rule_id, row.severity, row.message, str(row.target))
            for row in rows
        ]

    def review_signature(model):
        return [
            (finding.rule_id, finding.severity, finding.message, str(finding.target))
            for finding in run_review(model)
            if finding.rule_id == "conn-duplicate-designators"
        ]

    model = build_project_model(path_bom)
    board = model.boards[0]
    assert [item["add_into_bom"] for item in board.duplicate_placement_flags["R1"]] == [
        "yes", "no",
    ]
    mixed_rows = DuplicateDesignators().check(board)
    mixed_project = review_signature(model)
    assert [row.severity for row in mixed_rows] == ["WARN"]
    assert [row[1] for row in mixed_project] == ["WARN"]

    board.duplicate_placement_flags = {}
    without_field = DuplicateDesignators().check(board)
    project_without_field = review_signature(model)
    assert [row.severity for row in without_field] == ["ERROR"]
    assert [row[1] for row in project_without_field] == ["ERROR"]

    baseline = build_project_model(path_plain)
    baseline_board = baseline.boards[0]
    assert baseline_board.duplicate_designators == ["R1"]
    assert len(baseline_board.duplicate_placement_flags["R1"]) == 2
    assert all(
        item["has_add_into_bom"] is False and item["add_into_bom"] is None
        for item in baseline_board.duplicate_placement_flags["R1"]
    )
    baseline_rows = DuplicateDesignators().check(baseline_board)
    baseline_project = review_signature(baseline)
    assert [row.severity for row in baseline_rows] == ["ERROR"]
    assert [row[1] for row in baseline_project] == ["ERROR"]
    assert signature(without_field) == signature(baseline_rows)
    assert project_without_field == baseline_project

    lines = _device("dev-main", "R-0603", {"Designator": "R?", "Name": "R-0603"})
    lines += _page_head("p1")
    ticket = 10
    for index in range(2):
        chunk, ticket = _placement(
            "allno", index, x=50.0 * index, designator="R1",
            device="dev-main", ticket=ticket, value=f"v{index}",
            extra=[(BOM, "no"), (CONVERT, "yes")],
        )
        lines += chunk
    all_no = build_project_model(
        _write_epro2(tmp_path, "sh1223_all_no.epro2", lines)
    )
    all_no_board = all_no.boards[0]
    assert [item["add_into_bom"] for item in all_no_board.duplicate_placement_flags["R1"]] == [
        "no", "no",
    ]
    all_no_rows = DuplicateDesignators().check(all_no_board)
    all_no_project = review_signature(all_no)
    assert [row.severity for row in all_no_rows] == ["INFO"]
    assert [row[1] for row in all_no_project] == ["INFO"]


def test_public_fixtures_flags_are_a_subset_of_repeated_designators():
    paths = sorted(FIXTURES.glob("*.epro2"))
    assert paths
    for path in paths:
        project = build_project_model(path)
        for board in project.boards:
            flags = board.duplicate_placement_flags
            assert set(flags) <= set(board.repeated_designators()), (path.name, flags)
            for designator, items in flags.items():
                assert len(items) >= 2, (path.name, designator)
                for item in items:
                    assert set(item) == FLAG_KEYS, (path.name, designator)
                assert designator in board.duplicate_designators or (
                    designator in board.cross_page_designators
                ), (path.name, designator)
            if not board.duplicate_designators and not board.cross_page_designators:
                assert flags == {}, (path.name, flags)
            # The new field never changes the netlist/component maps' shape.
            assert len(board.components) == len(set(board.components))
            assert all(isinstance(name, str) for name in board.nets)
