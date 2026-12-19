"""P1b: per-unit native symbol projection, provenance and refusal boundaries."""

import copy
import json

import pytest

from boardwise.core.symbolprofile import (
    SymbolProfile,
    SymbolProfileError,
    from_parsed_symbol,
    unit_profiles_from_parsed_symbol,
)
from boardwise.engines.v4circuitspec import (
    circuit_spec_from_design_model,
    native_symbol_bindings,
    native_unit_bindings,
)
from boardwise.parsers.schematic import build_schematic_model, collect_symbol_details
from test_038_eprj3 import _index, _record, _symbol


def _tag_pins(rows, part_ids):
    """Give each PIN record in order the partId of the unit that owns it."""
    index = 0
    out = []
    for row in rows:
        head, _, body = row.partition("||")
        envelope = json.loads(head)
        if envelope["type"] == "PIN":
            payload = json.loads(body.rstrip("|"))
            payload["partId"] = part_ids[index]
            index += 1
            row = _record(envelope, payload)
        out.append(row)
    assert index == len(part_ids)
    return out


def _geom(kind, ident, part_id, **body):
    return _record({"type": kind, "id": ident}, {"partId": part_id, **body})


#: U70-shaped synthetic symbol: three units, 3 pins each, shared tips ONLY
#: across units, and unit-specific geometry (RECT/POLY/ARC/ELLIPSE).
_PINS = [("1", -40, -10), ("2", -40, 10), ("3", 40, 0),
         ("5", 40, 0), ("6", 40, 10), ("7", 40, -10),
         ("4", -40, 10), ("8", -40, -10), ("9", 0, 30)]
_NAMES = ["1", "2", "3", "5", "6", "7", "4", "8", "9"]
_OWNERS = ["U.1", "U.1", "U.1", "U.2", "U.2", "U.2", "U.3", "U.3", "U.3"]


def _multi_symbol(uuid="sym-u", *, drop=None, unowned=False):
    """Build three unit geometry groups; `drop` removes one group's records."""
    rows = _tag_pins(_symbol(uuid, "U", _PINS, _NAMES), _OWNERS)
    groups = {
        "U.1": [_geom("POLY", "g-u1", "U.1",
                      points=[{"x": -20, "y": -20}, {"x": 20, "y": 0},
                              {"x": 20, "y": 20}], closed=False)],
        "U.2": [_geom("ARC", "g-u2", "U.2", startX=-10, startY=0,
                      referX=0, referY=-10, endX=10, endY=0)],
        "U.3": [_geom("RECT", "g-u3r", "U.3", dotX1=-20, dotY1=-20,
                      dotX2=20, dotY2=20),
                _geom("ELLIPSE", "g-u3e", "U.3", centerX=-15, centerY=-15,
                      radiusX=1.5, radiusY=-1.5, rotation=0)],
    }
    for part_id, records in groups.items():
        if part_id == drop:
            continue
        rows += records
    if unowned:
        rows.append(_geom("CIRCLE", "g-none", "", centerX=0, centerY=0, radius=3))
    return rows


def _write_project(tmp_path, symbol_rows, placements, *, symbol="sym-u", device="dev-u"):
    page = tmp_path / "sch" / "P1.esch2"
    page.parent.mkdir(parents=True, exist_ok=True)
    _index(tmp_path)
    rows = [_record({"type": "DOCHEAD"},
                    {"docType": "DEVICE", "uuid": device, "editVersion": "2.3.0"}),
            _record({"type": "META"},
                    {"title": "U", "docType": "DEVICE",
                     "attributes": {"Symbol": symbol, "Name": "U?",
                                    "Supplier Part": "C25804"}})]
    rows += symbol_rows
    rows.append(_record({"type": "DOCHEAD"},
                        {"docType": "SCH_PAGE", "uuid": "page-p1"}))
    for index, (designator, part_id, x) in enumerate(placements):
        rows.append(_record(
            {"type": "COMPONENT", "id": f"c-{index}"},
            {"partId": part_id, "x": x, "y": -100.0, "rotation": 0,
             "isMirror": False, "zIndex": 10},
        ))
        for ident, key, value in (("d", "Designator", designator),
                                  ("s", "Symbol", symbol),
                                  ("v", "Device", device),
                                  ("u", "Unique ID", "uid-1")):
            rows.append(_record(
                {"type": "ATTR", "id": f"{ident}-{index}"},
                {"parentId": part_id, "key": key, "value": value},
            ))
    page.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return tmp_path


def _multi_project(tmp_path, **kwargs):
    placements = [("U1", "U.1", 100.0), ("U1", "U.2", 160.0), ("U1", "U.3", 220.0)]
    _write_project(tmp_path, _multi_symbol(**kwargs), placements)
    board = build_schematic_model(tmp_path)
    detail = collect_symbol_details(tmp_path)["sym-u"]
    return board, detail


def _unit_book(detail):
    profiles, errors = unit_profiles_from_parsed_symbol(detail)
    assert not errors, errors
    return {(detail.uuid, part_id): profile for part_id, profile in profiles.items()}


def test_units_partition_pins_geometry_and_provenance_by_part_id(tmp_path):
    board, detail = _multi_project(tmp_path)
    assert detail.units_refusal == ""
    assert {key: sorted(unit.offsets) for key, unit in detail.units.items()} == {
        "U.1": ["1", "2", "3"], "U.2": ["5", "6", "7"], "U.3": ["4", "8", "9"],
    }
    assert detail.units["U.1"].body == (-20.0, -20.0, 20.0, 20.0)
    # ARC apex is the unit's own body, in canvas coordinates (y negated once).
    assert detail.units["U.2"].body == (-10.0, 0.0, 10.0, 10.0)
    assert detail.units["U.3"].body == (-20.0, -20.0, 20.0, 20.0)
    for part_id, unit in detail.units.items():
        assert unit.primitives and all(p.part_id == part_id for p in unit.primitives)
        assert all(p.record_id and p.symbol == "sym-u" for p in unit.primitives)
        assert all(p.box is not None for p in unit.primitives)
    assert detail.units["U.2"].primitives[0].kind == "arc"
    assert [p.kind for p in detail.units["U.3"].primitives] == ["rect", "ellipse"]
    # Whole-symbol reading keeps all 9 pins; its shared tips are still refused.
    assert sorted(detail.offsets) == ["1", "2", "3", "4", "5", "6", "7", "8", "9"]
    with pytest.raises(SymbolProfileError, match="share the tip"):
        from_parsed_symbol(detail)
    book = _unit_book(detail)
    assert set(book) == {
        ("sym-u", "U.1"), ("sym-u", "U.2"), ("sym-u", "U.3"),
    }
    for (uuid, part_id), profile in book.items():
        assert profile.symbol_ref == uuid == "sym-u"
        assert profile.unit == part_id and profile.unit_count == 3
        assert profile.unit_source == profile.source == f"parsed-unit:sym-u:{part_id}"
        assert len(profile.pins) == 3 and profile.body is not None
        assert profile.primitive_count == len(detail.units[part_id].primitives)
        assert profile.pose_source == "unrestricted-default"
    assert book[("sym-u", "U.2")].primitive_kinds == {"arc": 1}
    assert book[("sym-u", "U.3")].primitive_kinds == {"rect": 1, "ellipse": 1}
    assert len(board.components["U1"].pins) == 9


def test_unit_evidence_succeeds_but_whole_board_with_three_placements_refuses(tmp_path):
    board, detail = _multi_project(tmp_path)
    book = _unit_book(detail)
    unit_rows = native_unit_bindings(board, book)["U1"]
    assert unit_rows["unitCount"] == 3 and unit_rows["unitAllBound"] is True
    assert unit_rows["wholeBoardBindable"] is False
    assert "multiple placements" in unit_rows["refusal"]
    for row in unit_rows["placements"]:
        assert row["pinMatch"] and not row["refusal"]
        assert row["unit"] == row["partId"]
        assert row["unitSource"] == f"parsed-unit:sym-u:{row['partId']}"
        assert row["poseCalibrated"] is False
        assert row["primitiveCount"] >= 1
    assert [p["pinNumbers"] for p in unit_rows["placements"]] == [
        ["1", "2", "3"], ["5", "6", "7"], ["4", "8", "9"],
    ]
    whole = {}  # whole profile is invalid here
    rows = native_symbol_bindings(board, whole, unit_profiles=book)["U1"]
    assert rows["refusal"] == "multiple placements require separate unit bindings"
    assert rows["unitAllBound"] is True and len(rows["unitBindings"]) == 3
    with pytest.raises(ValueError, match="U1.*separate unit"):
        circuit_spec_from_design_model(board, whole, unit_profiles=book)
    # P1a path without units is unchanged.
    with pytest.raises(ValueError, match="U1.*separate unit"):
        circuit_spec_from_design_model(board, {})
    assert native_symbol_bindings(board, {})["U1"]["refusal"].startswith("multiple placements")


def test_incomplete_partition_or_missing_unit_body_is_refused_without_guessing(tmp_path):
    # An unowned primitive makes the entire document's unit geometry unprovable.
    board, detail = _multi_project(tmp_path, unowned=True)
    assert "name no declared partId" in detail.units_refusal
    profiles, errors = unit_profiles_from_parsed_symbol(detail)
    assert profiles == {} and set(errors) == {"U.1", "U.2", "U.3"}
    with pytest.raises(SymbolProfileError, match="refused"):
        from_parsed_symbol(detail, unit="U.1")
    assert native_unit_bindings(board, {})["U1"]["unitAllBound"] is False

    # One unit lacking its own primitive refuses only that unit; others stand.
    other = tmp_path / "missing"
    board2, detail2 = _multi_project(other, drop="U.2")
    profiles2, errors2 = unit_profiles_from_parsed_symbol(detail2)
    assert set(profiles2) == {"U.1", "U.3"} and set(errors2) == {"U.2"}
    assert "no drawn primitive" in errors2["U.2"]
    assert detail2.units["U.2"].body is None
    with pytest.raises(SymbolProfileError, match="U.2"):
        from_parsed_symbol(detail2, unit="U.2")
    book2 = {(detail2.uuid, key): value for key, value in profiles2.items()}
    rows = native_unit_bindings(board2, book2)["U1"]
    verdicts = {row["unit"]: row["refusal"] for row in rows["placements"]}
    assert verdicts["U.1"] == "" and verdicts["U.3"] == ""
    assert "missing unit profile" in verdicts["U.2"]
    assert rows["unitAllBound"] is False and rows["wholeBoardBindable"] is False


def test_wrong_unit_wrong_source_and_equal_pin_count_symbol_are_refused(tmp_path):
    board, detail = _multi_project(tmp_path)
    good = _unit_book(detail)
    placement = board.symbol_placements["U1"][0]           # U.1
    good_u1 = good[("sym-u", "U.1")]

    # 1. another unit of the same symbol (same parent, same pin count) is wrong.
    swapped = dict(good)
    swapped[("sym-u", "U.1")] = good[("sym-u", "U.2")]
    row = native_unit_bindings(board, swapped)["U1"]["placements"][0]
    assert "profile unit differs" in row["refusal"] and not row["pinMatch"]

    # 2. right pins/body but a forged provenance (another symbol's source).
    forged = copy.deepcopy(good_u1)
    forged.unit_source = "parsed-unit:sym-other:U.1"
    forged.source = forged.unit_source
    book = dict(good)
    book[("sym-u", "U.1")] = forged
    row = native_unit_bindings(board, book)["U1"]["placements"][0]
    assert "unit source differs" in row["refusal"]
    forged2 = copy.deepcopy(good_u1)
    forged2.source = "parsed-unit:sym-other:U.1"
    book[("sym-u", "U.1")] = forged2
    row = native_unit_bindings(board, book)["U1"]["placements"][0]
    assert "source differs" in row["refusal"]

    # 3. a different symbol with the same pin count, names, tips and body.
    other_rows = _multi_symbol("sym-other")
    other = tmp_path / "other"
    _write_project(other, other_rows, [("U1", "U.1", 100.0),
                                       ("U1", "U.2", 160.0),
                                       ("U1", "U.3", 220.0)], symbol="sym-other")
    other_book = {
        ("sym-other", k): v
        for k, v in unit_profiles_from_parsed_symbol(
            collect_symbol_details(other)["sym-other"])[0].items()
    }
    other_profile = other_book[("sym-other", "U.1")]
    assert [p.number for p in other_profile.pins] == [p.number for p in good_u1.pins]
    assert other_profile.body == good_u1.body
    book = dict(good)
    book[("sym-u", "U.1")] = other_profile
    row = native_unit_bindings(board, book)["U1"]["placements"][0]
    assert row["refusal"] and "reference differs" in row["refusal"]
    # and the right reference cannot validate another symbol's unit
    assert _unit_book(detail)[("sym-u", "U.1")].unit_source != other_profile.unit_source
    assert placement.part_id == "U.1"


def test_wrong_pin_identity_or_pose_in_unit_profile_is_refused(tmp_path):
    board, detail = _multi_project(tmp_path)
    good = _unit_book(detail)
    errors = [
        ("number", lambda p: setattr(p.pins[0], "number", "99")),
        ("name", lambda p: setattr(p.pins[0], "name", "wrong")),
        ("tip", lambda p: setattr(p.pins[0], "tip", (0.0, 0.0))),
        ("shared", lambda p: setattr(p.pins[1], "tip", p.pins[0].tip)),
        ("pose", lambda p: (setattr(p, "poses", []))),
        ("body", lambda p: setattr(p, "body", None)),
        ("count", lambda p: setattr(p, "unit_count", 1)),
        ("primitives", lambda p: setattr(p, "primitive_count", 0)),
    ]
    for label, change in errors:
        profile = copy.deepcopy(good[("sym-u", "U.1")])
        change(profile)
        book = dict(good)
        book[("sym-u", "U.1")] = profile
        row = native_unit_bindings(board, book)["U1"]["placements"][0]
        assert row["refusal"] and not row["pinMatch"], label


def test_arc_only_single_unit_body_comes_from_its_native_arcs(tmp_path):
    """Root cause of P1a's 6 bodyless refusals: ARC primitives were not in body."""
    pins = [("1", -20, 0), ("2", 20, 0)]
    rows = _tag_pins(_symbol("sym-l", "L", pins, ["1", "2"]), ["L.1", "L.1"])
    for index, (start, refer, end) in enumerate((
        ((-10, 0), (0, -10), (10, 0)),
        ((10, 0), (0, -10), (-10, 0)),
    )):
        rows.append(_geom("ARC", f"arc-{index}", "L.1", startX=start[0],
                          startY=start[1], referX=refer[0], referY=refer[1],
                          endX=end[0], endY=end[1]))
    _write_project(tmp_path, rows, [("L1", "L.1", 100.0)], symbol="sym-l")
    board = build_schematic_model(tmp_path)
    detail = collect_symbol_details(tmp_path)["sym-l"]
    whole = from_parsed_symbol(detail)
    assert whole.body is None                    # old whole-symbol path untouched
    profiles, errors = unit_profiles_from_parsed_symbol(detail)
    assert not errors and set(profiles) == {"L.1"}
    unit = profiles["L.1"]
    assert unit.body == (-10.0, 0.0, 10.0, 10.0)
    assert unit.primitive_kinds == {"arc": 2} and unit.unit == "L.1"
    book = {("sym-l", "L.1"): unit}
    row = native_unit_bindings(board, book)["L1"]
    assert row["pinMatch"] and row["refusal"] == "" and row["wholeBoardBindable"]
    bound = native_symbol_bindings(board, {"sym-l": whole}, unit_profiles=book)["L1"]
    assert bound["pinMatch"] and not bound["refusal"]
    spec, facts = circuit_spec_from_design_model(board, {"sym-l": whole}, unit_profiles=book)
    assert spec.parts[0].symbol_ref == "sym-l"
    assert facts["symbolBindings"]["L1"]["unit"] == "L.1"
    # Without unit profiles the legacy body refusal is unchanged.
    with pytest.raises(ValueError, match="L1.*missing symbol body"):
        circuit_spec_from_design_model(board, {"sym-l": whole})
    whole.body = (-50, -50, 50, 50)
    with pytest.raises(ValueError, match='missing unit profile'):
        circuit_spec_from_design_model(board, {'sym-l': whole}, unit_profiles={})


def test_repeated_symbol_documents_do_not_pool_artwork(tmp_path):
    from boardwise.parsers import schematic as s
    source = _multi_symbol()
    def project(other):
        records = s._iter_schematic_records('\n'.join(source + other), s.ParseStats(source='copies'))
        return s._symbol_details_from_records(records)['sym-u']
    same = project(source)
    assert len(same.units['U.1'].primitives) == 1
    assert not same.units_refusal
    clash = project(_multi_symbol(drop='U.1'))
    assert 'conflicting primitive' in clash.units_refusal
    assert not unit_profiles_from_parsed_symbol(clash)[0]
    same.units['U.2'].primitives = same.units['U.1'].primitives
    with pytest.raises(SymbolProfileError, match='primitive source'):
        from_parsed_symbol(same, unit='U.2')


def test_unit_profile_json_roundtrip_keeps_old_shape_for_whole_symbol(tmp_path):
    _, detail = _multi_project(tmp_path)
    book = _unit_book(detail)
    unit = book[("sym-u", "U.3")]
    payload = unit.to_jsonable()
    assert payload["unit"] == "U.3" and payload["unitSource"] == "parsed-unit:sym-u:U.3"
    assert payload["primitiveKinds"] == {"ellipse": 1, "rect": 1}
    again = SymbolProfile.from_dict(payload)
    assert again.unit == unit.unit and again.unit_source == unit.unit_source
    assert again.primitive_count == 2
    assert again.primitive_kinds == unit.primitive_kinds
    assert again.geometry_hash() == unit.geometry_hash()
    assert again.to_jsonable() == payload
    # A hand-built whole-symbol profile's JSON gets no new keys at all.
    old = SymbolProfile(symbol_ref="x", body=(-1.0, -1.0, 1.0, 1.0))
    assert "unit" not in old.to_jsonable()
    assert "unit" not in json.loads(old.canonical_json())
