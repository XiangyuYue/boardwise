"""708B: a PIN's drawn ``Pin Name``/``Pin Number`` ATTR reaches the profile.

The reverse-engineering bundle's original LDO3 symbol proves the two text ATTRs
carry a value **and** their own geometry (``x``/``y``/``rotation``/``fontSize``/
``align``/``valueVisible``); the parser used to keep only the string, so the
profile could state neither which rows the host draws nor where. The contract
this file pins:

* ``SymbolDetail.pin_texts`` keeps the raw record, y negated exactly once like
  the pin tip, malformed coordinates verbatim;
* ``pin_text_kinds`` claims a row only for an explicit ``valueVisible: true``
  with non-empty text — ``false``, an absent flag and a non-boolean do not;
* ``pin_text_offsets`` is claimed per kind only when **every** visible pin of
  that kind is horizontal and the measured ``(|dx|, dy)`` agrees; a missing
  coordinate, a vertical/unknown pin or two disagreeing rows leaves it empty
  with a note, and the kinds are still returned;
* two copies of one library symbol conflict only when both state usable values
  that differ (single-side silence is not a disagreement, ``1 == 1.0``), and the
  merge stays first-wins;
* the ``pinTexts`` JSON keeps its two keys, ``geometry_hash`` is unchanged, and
  a hand-built symbol without the ATTR map reads exactly as before.

Everything here is synthesised from the recorded LDO3 shape; no fixture file and
no real project is read.
"""

from __future__ import annotations

import dataclasses
import json
import zipfile
from pathlib import Path

import pytest

from boardwise.core.symbolprofile import (
    DIRECTION_SOURCE_PIN,
    SymbolProfile,
    from_parsed_symbol,
)
from boardwise.parsers.epru_stream import ParseStats
from boardwise.parsers.schematic import (
    _collect_symbols,
    _iter_schematic_records,
    _symbol_details_from_records,
    collect_symbol_details,
)
from boardwise.parsers.elibz import load_elibz2_symbol

SYMBOL = "b1a0ad60c8f1bde3"
LIBRARY = "64aa68546c0409268d966eaccac2b6b8"
TITLE = "LDO3"
CLIENT = "test-client"
#: The recorded LDO3 body, in stored (file) coordinates.
BODY = (-40.0, -15.0, 40.0, 5.0)


# --------------------------------------------------------------- synthesis


def _line(kind: str, ticket: int, ident: str, body: dict | None) -> str:
    envelope = {"type": kind, "ticket": ticket, "id": ident, "client": CLIENT}
    payload = "" if body is None else json.dumps(body)
    return f"{json.dumps(envelope)}||{payload}|"


def _head(uuid: str = SYMBOL, edit_version: str = "2.3.0") -> str:
    body = {"docType": "SYMBOL", "client": CLIENT, "uuid": uuid,
            "updateTime": 1790308800000, "version": "1790308800000",
            "editVersion": edit_version, "user": {}}
    return f'{{"type":"DOCHEAD"}}||{json.dumps(body)}|'


def _rows_with_ids(rows, *, base_z: int, id_prefix: str, v4_pin_key: bool):
    """``(row, pin record id, parentId)`` for every row.

    V3 (``.epro2``) files a pin's attributes by the synthesised ``e<zIndex>``;
    the eprj3/elibz2 shape files them by the PIN row's own ``id``. Keeping that a
    parameter is what lets the same rows prove both key spaces.
    """
    out = []
    for index, row in enumerate(rows):
        z = base_z + index * 5
        ident = f"{id_prefix}{index}"
        parent = ident if v4_pin_key else f"e{z}"
        out.append((row, z, ident, parent))
    return out


def _symbol_doc(
    rows, *, uuid: str = SYMBOL, title: str = TITLE, body=BODY,
    edit_version: str = "2.3.0", base_z: int = 2, id_prefix: str = "p",
    v4_pin_key: bool = False,
) -> list[str]:
    lines = [
        _head(uuid, edit_version),
        _line("META", 1, "META", {"title": title, "docType": 2, "source": ""}),
        _line("RECT", 2, "r0", {
            "partId": "pid1", "zIndex": 1,
            "dotX1": body[0], "dotY1": body[1], "dotX2": body[2], "dotY2": body[3],
            "rotation": 0,
        }),
    ]
    ticket = 3
    for row, z, ident, parent in _rows_with_ids(
        rows, base_z=base_z, id_prefix=id_prefix, v4_pin_key=v4_pin_key,
    ):
        payload = {"partId": "pid1", "zIndex": z, "x": row["x"], "y": row["y"],
                   "length": row.get("length", 10.0)}
        if row.get("rotation", 0) is not None:
            payload["rotation"] = row.get("rotation", 0)
        if row.get("partId"):
            payload["partId"] = row["partId"]
        lines.append(_line("PIN", ticket, ident, payload))
        specs = dict(row.get("texts") or {})
        # A PIN without a number is dropped by the parser (there is no key to
        # file it under), so every synthesised row states one unless the test is
        # deliberately proving the absence of that ATTR.
        specs.setdefault("Pin Number", {"value": row["number"],
                                        "valueVisible": False})
        for spec_key, spec in specs.items():
            extra = {key: value for key, value in spec.items() if key != "value"}
            lines.append(_line("ATTR", ticket + 1, f"{ident}t{len(lines)}", {
                "partId": payload["partId"], "parentId": parent,
                "key": spec_key, "value": spec["value"], **extra,
            }))
        lines.append(_line("ATTR", ticket + 2, f"{ident}y", {
            "partId": payload["partId"], "parentId": parent,
            "key": "Pin Type", "value": row.get("type", "Undefined"),
        }))
        ticket += 3
    return lines


def _text(value: str, **geometry) -> dict:
    """One text ATTR spec: the value plus whatever geometry is being proven."""
    return {"value": value, **geometry}


def _ldo3_rows(*, side_geometry: bool = True) -> list[dict]:
    """The recorded LDO3 rows, coordinates exactly as the reverse bundle has them.

    Stored y is negated once at the parser boundary, so the profile's canvas
    offsets are ``name=(13.7, -5.91502)`` and ``number=(9.5, -0.91502)`` on all
    three horizontal pins. ``side_geometry=False`` keeps the same values and
    definitions but drops every coordinate — the one-sided-silence shape.
    """
    geometry = {
        "name": {"x": -36.3, "y": 5.91502, "rotation": 0, "fontSize": 9.72222,
                 "align": "LEFT_BOTTOM", "valueVisible": True},
        "number": {"x": -40.5, "y": 0.91502, "rotation": 0, "fontSize": 9.72222,
                   "align": "RIGHT_BOTTOM", "valueVisible": True},
    }
    left_name = {"x": -36.3, "y": -4.08498, "rotation": 0, "fontSize": 9.72222,
                 "align": "LEFT_BOTTOM", "valueVisible": True}
    left_number = {"x": -40.5, "y": -9.08498, "rotation": 0, "fontSize": 9.72222,
                   "align": "RIGHT_BOTTOM", "valueVisible": True}
    right_name = {"x": 36.3, "y": 5.91502, "rotation": 0, "fontSize": 9.72222,
                  "align": "RIGHT_BOTTOM", "valueVisible": True}
    right_number = {"x": 40.5, "y": 0.91502, "rotation": 0, "fontSize": 9.72222,
                    "align": "LEFT_BOTTOM", "valueVisible": True}
    rows = [
        {"number": "3", "name": "IN", "x": -50.0, "y": 0.0, "rotation": 0,
         "texts": {"Pin Name": _text("IN", **geometry["name"]),
                   "Pin Number": _text("3", **geometry["number"])}},
        {"number": "1", "name": "GND", "x": -50.0, "y": -10.0, "rotation": 0,
         "texts": {"Pin Name": _text("GND", **left_name),
                   "Pin Number": _text("1", **left_number)}},
        {"number": "2", "name": "OUT", "x": 50.0, "y": 0.0, "rotation": 180,
         "texts": {"Pin Name": _text("OUT", **right_name),
                   "Pin Number": _text("2", **right_number)}},
    ]
    if not side_geometry:
        for row in rows:
            row["texts"] = {
                key: {"value": spec["value"], "valueVisible": True}
                for key, spec in row["texts"].items()
            }
    return rows


def _details(text: str, pin_key: str = "zIndex"):
    stats = ParseStats(source="synthetic", editor_version="2.3.0")
    records = _iter_schematic_records(text, stats)
    return _symbol_details_from_records(records, stats, pin_key=pin_key), stats


def _two_copies(first_rows, second_rows, **second_kwargs):
    first = _symbol_doc(first_rows)
    second = _symbol_doc(second_rows, **second_kwargs)
    return _details("\n".join(first + second))


def _epro2(tmp_path: Path, lines: list[str], name: str = "demo.epro2") -> Path:
    path = tmp_path / name
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("demo.epru", "\n".join(lines) + "\n")
    return path


def _elibz2(tmp_path: Path, lines: list[str], name: str = "demo.elibz2") -> Path:
    path = tmp_path / name
    manifest = json.dumps({
        "devices": {},
        "symbols": {SYMBOL: {"uuid": SYMBOL, "path": LIBRARY, "ticket": 8,
                             "title": TITLE.lower(), "display_title": TITLE,
                             "docType": 2}},
        "footprints": {}, "panelLibs": {},
    })
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("ProLib_pc_test.elibu", "\n".join(lines) + "\n")
        archive.writestr("symbol2.json", manifest)
    return path


@dataclasses.dataclass
class _Parsed:
    """`SymbolDetail`'s shape, hand-built — the fields the mapper reads."""

    uuid: str
    offsets: dict
    title: str = ""
    pin_names: dict = dataclasses.field(default_factory=dict)
    pin_types: dict = dataclasses.field(default_factory=dict)
    body: tuple | None = None
    pin_lengths: dict = dataclasses.field(default_factory=dict)
    pin_rotations: dict = dataclasses.field(default_factory=dict)
    pin_texts: dict | None = None


# ------------------------------------- 1. the recorded LDO3 numbers, in full


def test_ldo3_text_geometry_is_kept_and_projects_to_one_offset():
    """The recorded rows, verbatim: detail keeps them, profile states the offset."""
    detail = _details("\n".join(_symbol_doc(_ldo3_rows())))[0][SYMBOL]

    name = detail.pin_texts["3"]["name"]
    number = detail.pin_texts["3"]["number"]
    assert name == {
        "value": "IN", "x": -36.3, "y": -5.91502, "rotation": 0,
        "fontSize": 9.72222, "align": "LEFT_BOTTOM", "valueVisible": True,
    }, "the y is negated once (page_y), every other field verbatim"
    assert number == {
        "value": "3", "x": -40.5, "y": -0.91502, "rotation": 0,
        "fontSize": 9.72222, "align": "RIGHT_BOTTOM", "valueVisible": True,
    }
    # Both left pins and the right pin keep their own anchors — the projection
    # below is what has to agree, not the raw x values.
    assert detail.pin_texts["1"]["name"]["y"] == 4.08498
    assert detail.pin_texts["2"]["number"]["x"] == 40.5

    profile = from_parsed_symbol(detail)
    assert profile.pin_text_offsets == {
        "name": (13.7, -5.91502), "number": (9.5, -0.91502),
    }
    assert profile.pin_text_kinds == {
        "1": ("name", "number"), "2": ("name", "number"),
        "3": ("name", "number"),
    }
    assert profile.texts == [], "ref/value text is still not claimed"
    assert profile.pin("3").direction == "left"
    assert profile.pin("3").direction_source == DIRECTION_SOURCE_PIN
    assert [pin.number for pin in profile.pins] == ["1", "2", "3"]


def test_refs_names_types_and_partition_are_untouched_by_the_text_records():
    rows = _ldo3_rows()
    text = "\n".join(_symbol_doc(rows))
    stats = ParseStats(source="synthetic", editor_version="2.3.0")
    symbol = _collect_symbols(_iter_schematic_records(text, stats), stats,
                              pin_key="zIndex")[SYMBOL]
    assert symbol.pins == {
        "3": ((-50.0, 0.0), "e2"), "1": ((-50.0, 10.0), "e7"),
        "2": ((50.0, 0.0), "e12"),
    }, "the refs did not move"
    assert symbol.pin_names == {"3": "IN", "1": "GND", "2": "OUT"}
    assert set(symbol.pin_types) == {"1", "2", "3"}
    assert symbol.parts_complete
    assert sorted(symbol.parts) == ["pid1"], "the text rows are not a second part"
    assert symbol.parts["pid1"].pin_names == symbol.pin_names
    assert set(symbol.pin_texts) == {"1", "2", "3"}


# --------------------------------------------------- 2. visibility is stated


def test_only_explicitly_visible_non_empty_rows_become_kinds():
    rows = [
        {"number": "1", "name": "A", "x": -50.0, "y": 0.0, "rotation": 0,
         "texts": {"Pin Name": _text("A", valueVisible=True, x=-36.3, y=5.0),
                   "Pin Number": _text("1", valueVisible=True, x=-40.5, y=1.0)}},
        {"number": "2", "name": "B", "x": -50.0, "y": -10.0, "rotation": 0,
         "texts": {"Pin Name": _text("B", valueVisible=False, x=-36.3, y=-5.0),
                   "Pin Number": _text("2", valueVisible=True, x=-40.5, y=-9.0)}},
        {"number": "3", "name": "C", "x": -50.0, "y": -20.0, "rotation": 0,
         "texts": {"Pin Name": _text("C", x=-36.3, y=-15.0),
                   "Pin Number": _text("3", valueVisible=True, x=-40.5, y=-19.0)}},
        {"number": "4", "name": "", "x": -50.0, "y": -30.0, "rotation": 0,
         "texts": {"Pin Name": _text("", valueVisible=True, x=-36.3, y=-25.0),
                   "Pin Number": _text("4", valueVisible=True, x=-40.5, y=-29.0)}},
    ]
    detail = _details("\n".join(_symbol_doc(rows, body=(-20.0, -35.0, 20.0, 10.0))))[0][SYMBOL]
    profile = from_parsed_symbol(detail)

    assert profile.pin_text_kinds == {
        "1": ("name", "number"),
        "2": ("number",),   # false is hidden
        "3": ("number",),   # absent flag is not visible
        "4": ("number",),   # an empty text is nothing to draw
    }
    # The visibility bit never leaks into the pin's own maps.
    assert profile.pin_numbers() == ["1", "2", "3", "4"]
    assert [pin.name for pin in profile.pins] == ["A", "B", "C", ""]
    assert {pin.pin_type for pin in profile.pins} == {"Undefined"}
    # Every visible row is horizontal and agrees: one offset survives.
    assert profile.pin_text_offsets["number"] == (9.5, -1.0)
    assert profile.pin_text_offsets["name"] == (13.7, -5.0), (
        "only pin 1 states a visible name, and one pin is trivially consistent"
    )


def test_a_non_boolean_visible_flag_is_not_visible():
    rows = [
        {"number": "1", "name": "A", "x": -50.0, "y": 0.0, "rotation": 0,
         "texts": {"Pin Name": _text("A", valueVisible="true", x=-36.3, y=5.0),
                   "Pin Number": _text("1", valueVisible=1, x=-40.5, y=1.0)}},
    ]
    detail = _details("\n".join(_symbol_doc(rows)))[0][SYMBOL]
    assert detail.pin_texts["1"]["name"]["valueVisible"] == "true"
    profile = from_parsed_symbol(detail)
    assert profile.pin_text_kinds == {}
    assert profile.pin_text_offsets == {}


# ------------------------- 3. every ambiguity leaves the kind empty, with why


def _text_rows(x, y, *, rotation=0, body=BODY):
    return [{"number": "1", "name": "N", "x": x, "y": y, "rotation": rotation,
             "texts": {"Pin Name": _text("N", valueVisible=True,
                                         x=x - 13.7, y=y + 5.91502)}}]


def test_a_vertical_pin_leaves_the_offset_empty_but_keeps_the_kind():
    rows = _text_rows(0.0, 30.0, rotation=270)
    detail = _details("\n".join(_symbol_doc(rows)))[0][SYMBOL]
    profile = from_parsed_symbol(detail)
    assert profile.pin_text_kinds == {"1": ("name",)}
    assert profile.pin_text_offsets == {}
    joined = " ".join(profile.notes)
    assert "not horizontal" in joined and "offsets.name" in joined


def test_an_unknown_direction_leaves_the_offset_empty():
    # A tip inside the body with no stated rotation: the geometry says nothing.
    rows = [{"number": "1", "name": "N", "x": 0.0, "y": 0.0, "rotation": None,
             "texts": {"Pin Name": _text("N", valueVisible=True, x=-13.7, y=5.0)}}]
    detail = _details("\n".join(_symbol_doc(rows)))[0][SYMBOL]
    profile = from_parsed_symbol(detail)
    assert profile.pin("1").direction == ""
    assert profile.pin_text_kinds == {"1": ("name",)}
    assert profile.pin_text_offsets == {}
    assert "direction unknown" in " ".join(profile.notes)


def test_a_missing_coordinate_is_not_invented():
    rows = [{"number": "1", "name": "N", "x": -50.0, "y": 0.0, "rotation": 0,
             "texts": {"Pin Name": _text("N", valueVisible=True)}}]
    detail = _details("\n".join(_symbol_doc(rows)))[0][SYMBOL]
    assert detail.pin_texts["1"]["name"]["x"] is None
    profile = from_parsed_symbol(detail)
    assert profile.pin_text_kinds == {"1": ("name",)}
    assert profile.pin_text_offsets == {}
    assert "no usable x/y" in " ".join(profile.notes)


def test_a_malformed_coordinate_is_kept_verbatim_and_named():
    rows = [{"number": "1", "name": "N", "x": -50.0, "y": 0.0, "rotation": 0,
             "texts": {"Pin Name": _text("N", valueVisible=True, x="n/a", y=5.0)}}]
    detail = _details("\n".join(_symbol_doc(rows)))[0][SYMBOL]
    assert detail.pin_texts["1"]["name"]["x"] == "n/a", (
        "an unreadable coordinate stays as written so the profile can name it"
    )
    profile = from_parsed_symbol(detail)
    assert profile.pin_text_offsets == {}
    assert "no usable x/y" in " ".join(profile.notes)


def test_two_pins_that_disagree_leave_the_kind_empty_without_picking_one():
    rows = [
        {"number": "1", "name": "A", "x": -50.0, "y": 0.0, "rotation": 0,
         "texts": {"Pin Name": _text("A", valueVisible=True, x=-36.3, y=5.91502)}},
        {"number": "2", "name": "B", "x": 50.0, "y": 0.0, "rotation": 180,
         "texts": {"Pin Name": _text("B", valueVisible=True, x=20.0, y=5.91502)}},
    ]
    detail = _details("\n".join(_symbol_doc(rows)))[0][SYMBOL]
    profile = from_parsed_symbol(detail)
    assert profile.pin_text_kinds == {"1": ("name",), "2": ("name",)}
    assert profile.pin_text_offsets == {}, (
        "30 and 13.7 are different measurements; neither may be promoted"
    )
    assert "differs across" in " ".join(profile.notes)


# ----------------------------- 4. repeated library documents: three-state


def test_reordered_and_renumbered_copies_are_not_a_text_conflict():
    rows = _ldo3_rows()
    reversed_rows = list(reversed(rows))
    _detail, stats = _two_copies(
        rows, reversed_rows, base_z=100, id_prefix="q",
    )
    assert stats.conflicting_library_documents == 0


@pytest.mark.parametrize("field,bad", [
    ("x", -30.0),
    ("y", 4.0),
    ("rotation", 90),
    ("fontSize", 12.0),
    ("align", "RIGHT_TOP"),
    ("valueVisible", False),
])
def test_a_stated_text_geometry_disagreement_is_counted(field, bad):
    first = _ldo3_rows()
    second = _ldo3_rows()
    second[0]["texts"]["Pin Name"][field] = bad
    detail, stats = _two_copies(first, second)
    assert stats.conflicting_library_documents == 1, field
    # First-wins: the surviving record is still the first copy's.
    alone = _details("\n".join(_symbol_doc(first)))[0][SYMBOL]
    assert detail[SYMBOL].pin_texts["3"]["name"] == alone.pin_texts["3"]["name"]


def test_numeric_spellings_are_the_same_measurement():
    first = _ldo3_rows()
    second = _ldo3_rows()
    # A text row's own rotation/fontSize are not validated by this build: they
    # are geometry, so 1 and 1.0 are one measurement.
    first[0]["texts"]["Pin Name"]["rotation"] = 1
    second[0]["texts"]["Pin Name"]["rotation"] = 1.0
    first[0]["texts"]["Pin Name"]["fontSize"] = 10
    second[0]["texts"]["Pin Name"]["fontSize"] = 10.0
    _detail, stats = _two_copies(first, second)
    assert stats.conflicting_library_documents == 0, "1 and 1.0 are one value"


def test_one_sided_silence_is_not_a_conflict_in_either_order():
    """The same definitions, but only one copy states the text geometry."""
    full = _ldo3_rows()
    silent = _ldo3_rows(side_geometry=False)

    _detail, stats = _two_copies(full, silent)
    assert stats.conflicting_library_documents == 0

    detail, stats = _two_copies(silent, full)
    assert stats.conflicting_library_documents == 0
    assert detail[SYMBOL].pin_texts["3"]["name"]["x"] is None, (
        "first-wins does not merge the later copy's coordinates in"
    )
    profile = from_parsed_symbol(detail[SYMBOL])
    assert profile.pin_text_kinds == {
        "1": ("name", "number"), "2": ("name", "number"),
        "3": ("name", "number"),
    }
    assert profile.pin_text_offsets == {}, (
        "the first copy states no coordinate, so no offset is claimed"
    )


# ----------------------------------- 5. both containers, one shared mapper


def test_the_epro2_and_elibz2_readers_agree_through_the_one_mapper(tmp_path):
    rows = _ldo3_rows()
    project = _epro2(tmp_path, _symbol_doc(rows))
    archive = _elibz2(tmp_path, _symbol_doc(
        rows, base_z=100, id_prefix="v", v4_pin_key=True,
        edit_version="4.1.93",
    ))

    from_project = from_parsed_symbol(collect_symbol_details(project)[SYMBOL])
    from_archive = load_elibz2_symbol(
        archive, symbol_uuid=SYMBOL, library_uuid=LIBRARY,
    ).symbol_profile()

    grid = lambda profile: (  # noqa: E731 - a tiny projection, printed on failure
        profile.pin_text_offsets,
        profile.pin_text_kinds,
        [(pin.number, pin.name, pin.direction) for pin in profile.pins],
    )
    assert grid(from_project) == grid(from_archive) == (
        {"name": (13.7, -5.91502), "number": (9.5, -0.91502)},
        {"1": ("name", "number"), "2": ("name", "number"),
         "3": ("name", "number")},
        [("1", "GND", "left"), ("2", "OUT", "right"), ("3", "IN", "left")],
    )


# ------------------------------------- 6. JSON keys, hash domain, hand-built


def test_the_json_keeps_its_two_pintext_keys_and_no_geometry_fields():
    profile = from_parsed_symbol(_details("\n".join(_symbol_doc(_ldo3_rows())))[0][SYMBOL])
    payload = profile.to_jsonable()
    assert set(payload) == {
        "kind", "profileVersion", "symbolRef", "title", "body", "pins", "poses",
        "poseSource", "valueRow", "texts", "pinTexts", "source", "notes",
    }
    assert set(payload["pins"][0]) == {
        "number", "name", "tip", "direction", "directionSource",
        "electricalRole", "roleSource", "pinType", "length",
    }
    assert set(payload["pinTexts"]) == {"offsets", "pins"}
    assert payload["pinTexts"]["offsets"] == {
        "name": [13.7, -5.91502], "number": [9.5, -0.91502],
    }
    assert payload["texts"] == []
    dumped = json.dumps(payload, sort_keys=True)
    for leaked in ("fontSize", "align", "valueVisible", "pin_texts"):
        assert leaked not in dumped, leaked

    reloaded = SymbolProfile.from_dict(payload)
    assert reloaded.pin_text_offsets == profile.pin_text_offsets
    assert reloaded.pin_text_kinds == profile.pin_text_kinds


def test_the_hash_ignores_the_pintext_projection_and_direction_source():
    profile = from_parsed_symbol(_details("\n".join(_symbol_doc(_ldo3_rows())))[0][SYMBOL])
    baseline = profile.geometry_hash()

    texts_only = profile.to_jsonable()
    texts_only["pinTexts"]["offsets"]["name"] = [99.0, 99.0]
    texts_only["pinTexts"]["pins"]["1"] = ["name"]
    assert SymbolProfile.from_dict(texts_only).geometry_hash() == baseline

    source_only = profile.to_jsonable()
    source_only["pins"][0]["directionSource"] = ""
    assert SymbolProfile.from_dict(source_only).geometry_hash() == baseline

    moved = profile.to_jsonable()
    moved["pins"][0]["tip"] = [0.0, 0.0]
    assert SymbolProfile.from_dict(moved).geometry_hash() != baseline


def test_a_hand_built_symbol_without_text_attrs_reads_as_before():
    profile = from_parsed_symbol(_Parsed(
        uuid="sym-old",
        offsets={"1": (-30.0, 0.0), "2": (30.0, 0.0)},
        body=(-20.0, -10.0, 20.0, 10.0),
    ))
    assert profile.pin_text_kinds == {}
    assert profile.pin_text_offsets == {}
    assert profile.to_jsonable()["pinTexts"] == {"offsets": {}, "pins": {}}
    assert all(pin.direction for pin in profile.pins), "the old reading is intact"
