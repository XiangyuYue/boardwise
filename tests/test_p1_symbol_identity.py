"""Native bindings come from the placed symbol, never catalogue order or pin count."""

import copy
import json

import pytest

from boardwise import cli
from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.symbolprofile import SymbolPose, from_parsed_symbol
from boardwise.engines.v4circuitspec import circuit_spec_from_design_model, native_symbol_bindings
from boardwise.parsers.schematic import build_schematic_model, collect_symbol_details
from test_038_eprj3 import _index, _library_documents, _page_with_library, _record, _symbol


def _project(tmp_path, *, explicit="placed", library="sym-1", multi=False):
    page = tmp_path / "sch" / "P1.esch2"
    page.parent.mkdir()
    _index(tmp_path)
    rows = _library_documents(device_attributes={"Symbol": library})
    symbol = _symbol("placed", "P", [("1", -30, 0), ("2", 30, 0)], ["A", "B"])
    if multi:
        parts = iter(["inst-x", "other-unit"])
        for i, row in enumerate(symbol):
            head, body = row.split("||")
            if json.loads(head)["type"] == "PIN":
                symbol[i] = _record(json.loads(head), {**json.loads(body.rstrip("|")),
                                                        "partId": next(parts)})
    rows += symbol + [_record({"type": "RECT", "id": "body"},
                              {"dotX1": -10, "dotX2": 10, "dotY1": -5, "dotY2": 5})]
    for row in _page_with_library("x", "R1", library=False):
        head, body = row.split("||")
        value = json.loads(body.rstrip("|"))
        if value.get("key") == "Symbol":
            if not explicit:
                continue
            value["value"] = explicit
        rows.append(_record(json.loads(head), value))
    page.write_text("\n".join(rows) + "\n", encoding="utf-8")
    board = build_schematic_model(tmp_path)
    book = {key: from_parsed_symbol(detail) for key, detail in collect_symbol_details(tmp_path).items()}
    return board, book


def test_native_wins_over_different_device_and_ambiguous_supplier(tmp_path):
    board, book = _project(tmp_path)
    component = board.components["R1"]
    assert component.lcsc_part == "C25804" and component.props["library_symbol_uuid"] == "sym-1"
    assert {pin.number for pin in component.pins} == {"1", "2"}
    for ref in ("other-C25804", "second-C25804"):
        book[ref] = copy.deepcopy(book["sym-1"])
        book[ref].symbol_ref = ref
    for profiles in (book, dict(reversed(book.items()))):
        spec, report = circuit_spec_from_design_model(board, profiles)
        assert spec.parts[0].symbol_ref == "placed"
        binding = report["symbolBindings"]["R1"]
        assert binding["source"] == "instance" and binding["deviceSymbolUuid"] == "sym-1"
        assert binding["pageUuid"] == "page-x" and binding["recordId"] == "c-x"
        assert binding["partId"] == "inst-x" and not binding["poseCalibrated"]
        assert binding["pinMatch"] and not binding["refusal"]
    draft, _ = circuit_spec_from_design_model(board)
    assert draft.parts[0].symbol_ref == "dev-1"


def test_device_symbol_is_used_only_when_no_instance_reference_exists(tmp_path):
    board, book = _project(tmp_path, explicit="", library="placed")
    spec, report = circuit_spec_from_design_model(board, book)
    assert spec.parts[0].symbol_ref == "placed"
    assert report["symbolBindings"]["R1"]["source"] == "device"


def test_missing_explicit_symbol_never_falls_through_to_another_profile(tmp_path):
    board, book = _project(tmp_path, explicit="missing")
    book["external-C25804"] = book["placed"]
    with pytest.raises(ValueError, match="R1.*missing"):
        circuit_spec_from_design_model(board, book)


@pytest.mark.parametrize("error", ["reference", "source", "number", "name", "tip", "shared", "pose", "body"])
def test_wrong_profile_is_rejected_even_with_equal_pin_counts(tmp_path, error):
    board, book = _project(tmp_path)
    profile = book["placed"]
    if error == "reference":
        profile.symbol_ref = "sym-1"
    elif error == "source":
        profile.source = "parsed-symbol:sym-1"
    elif error == "number":
        profile.pins[1].number = "3"
    elif error == "name":
        profile.pins[1].name = "other"
    elif error == "tip":
        profile.pins[1].tip = (29, 0)
    elif error == "shared":
        profile.pins[1].tip = profile.pins[0].tip
    elif error == "pose":
        profile.poses = [SymbolPose(rotation=90)]
        profile.pose_source = "declared"
    else:
        profile.body = None
    with pytest.raises(ValueError, match=f"R1.*{error}"):
        circuit_spec_from_design_model(board, book)


def test_one_placed_unit_cannot_acquire_a_whole_symbol(tmp_path):
    board, book = _project(tmp_path, multi=True)
    assert [p.number for p in board.components["R1"].pins] == ["1"]
    assert len(book["placed"].pins) == 2
    with pytest.raises(ValueError, match="R1.*unit"):
        circuit_spec_from_design_model(board, book)


def test_merged_component_still_reports_each_placed_unit(tmp_path):
    from test_552_multi_unit_designators import _board_stream

    board = _board_stream(tmp_path)
    row = native_symbol_bindings(board, {})["U1"]
    assert row["refusal"] and not row["pinMatch"]
    assert {p["partId"]: p["pinNumbers"] for p in row["placements"]} == {
        "dev.1": ["1", "2", "3", "9"], "dev.2": ["5", "6", "7", "9"],
    }
    with pytest.raises(ValueError, match="U1.*separate unit"):
        circuit_spec_from_design_model(board, {})


def test_cli_exports_the_bound_native_reference_and_its_source(tmp_path):
    _, book = _project(tmp_path)
    profiles = tmp_path / "profiles.json"
    profiles.write_text(json.dumps({"profiles": [book["placed"].to_jsonable()]}), encoding="utf-8")
    spec, facts = tmp_path / "spec.json", tmp_path / "facts.json"
    assert cli.main(["draw", "v4-facts", "--file", str(tmp_path), "--profiles", str(profiles),
                     "--out-circuit", str(spec), "-o", str(facts)]) == 0
    assert CircuitSpec.load(spec).parts[0].symbol_ref == "placed"
    record = json.loads(facts.read_bytes())["circuitProduction"]["symbolBindings"]["R1"]
    assert record["source"] == "instance" and record["symbolUuid"] == "placed"
