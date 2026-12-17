"""708A: a PIN row's own ``length`` / ``rotation`` reach the profile.

The reverse-engineering bundle's original ``.esch2`` rows carry
``x/y/length/rotation``; before this batch the parser kept only the tip, so
``SymbolPin.length`` was always ``None`` and the direction could only be derived
from the body box. The contract this file pins:

* ``SymbolDetail.pin_lengths`` / ``pin_rotations`` share the ``offsets`` key
  space, and a pin whose row states nothing has **no key** there;
* a stated rotation of 0/90/180/270 wins over the body box and the pin says
  ``directionSource="pin-record"`` (0 left, 90 down, 180 right, 270 up — the row
  points tip→body, the pin points body→outward);
* a stated but unusable value is **not** measured: it falls back and ``notes``
  says so;
* a repeated library document conflicts only when two **stated** values differ —
  one side missing is not a disagreement (three-state), and 1 == 1.0;
* the JSON keeps its existing keys, and ``geometry_hash`` ignores ``length`` /
  ``directionSource`` while still covering ``direction``.

Everything here is synthesised; no fixture file and no real project is read.
Two consumers are exercised — the ordinary ``.epro2`` project reader and the
single-symbol ``.elibz2`` reader — because both go through the one shared
``_symbol_details_from_records`` / ``from_parsed_symbol`` mapper.
"""

from __future__ import annotations

import dataclasses
import json
import zipfile
from pathlib import Path

from boardwise.core.symbolprofile import (
    DIRECTION_SOURCE_BODY,
    DIRECTION_SOURCE_PIN,
    PIN_ROTATION_DIRECTIONS,
    SymbolProfile,
    from_parsed_symbol,
)
from boardwise.parsers.epru_stream import ParseStats
from boardwise.parsers.schematic import (
    _collect_symbols,
    _iter_schematic_records,
    _symbol_details_from_records,
    _transform_point,
    collect_symbol_details,
)
from boardwise.parsers.elibz import load_elibz2_symbol

SYMBOL = "0a1b2c3d4e5f60718293a4b5c6d7e8f9"
LIBRARY = "f0e1d2c3b4a5968778695a4b3c2d1e0f"
TITLE = "DEMO-708A"
CLIENT = "test-client"
BODY = (-20.0, -10.0, 20.0, 10.0)

_OMIT = object()


# --------------------------------------------------------------- synthesis


def _line(kind: str, ticket: int, ident: str, body: dict | None) -> str:
    envelope = {"type": kind, "ticket": ticket, "id": ident, "client": CLIENT}
    payload = "" if body is None else json.dumps(body)
    return f"{json.dumps(envelope)}||{payload}|"


def _head(uuid: str = SYMBOL, edit_version: str = "3.2.149") -> str:
    body = {"docType": "SYMBOL", "client": CLIENT, "uuid": uuid,
            "updateTime": 1794382137948, "version": "1",
            "editVersion": edit_version, "user": {}}
    return f'{{"type":"DOCHEAD"}}||{json.dumps(body)}|'


def _pin_lines(
    rows, *, parent_of, base_z: int = 10, id_prefix: str = "p", ticket: int = 3,
) -> list[str]:
    """The PIN rows and their three naming attributes.

    ``parent_of(zindex)`` is the attribute ``parentId``: V3 (``.epro2``) files
    pins by the synthesised ``e<zIndex>`` while the eprj3/elibz2 shape files
    them by the PIN row's own ``id``. Keeping that a parameter is what lets the
    same rows prove both key spaces.
    """
    out: list[str] = []
    for index, row in enumerate(rows):
        z = base_z + index * 5
        ident = f"{id_prefix}{index}"
        payload = {"partId": row.get("partId", "pid1"), "zIndex": z,
                   "x": row["x"], "y": row["y"]}
        if row.get("length", _OMIT) is not _OMIT:
            payload["length"] = row["length"]
        if row.get("rotation", _OMIT) is not _OMIT:
            payload["rotation"] = row["rotation"]
        out.append(_line("PIN", ticket, ident, payload))
        for offset, (key, value) in enumerate((
            ("Pin Number", row["number"]),
            ("Pin Name", row.get("name", "")),
            ("Pin Type", row.get("type", "Undefined")),
        )):
            out.append(_line("ATTR", ticket + 1 + offset, f"{ident}a{offset}", {
                "partId": row.get("partId", "pid1"),
                "parentId": parent_of(z), "key": key, "value": value,
            }))
        ticket += 4
    return out


def _symbol_doc(
    rows, *, uuid: str = SYMBOL, title: str = TITLE, body=BODY,
    edit_version: str = "3.2.149", base_z: int = 10, id_prefix: str = "p",
    v4_pin_key: bool = False,
) -> list[str]:
    parent_of = (lambda z: f"{id_prefix}{_index_of(z, base_z)}") if (
        v4_pin_key) else (lambda z: f"e{z}")
    lines = [_head(uuid, edit_version),
             _line("META", 1, "META", {"title": title, "docType": 2, "source": ""})]
    lines.append(_line("RECT", 2, "r0", {
        "partId": "pid1", "zIndex": 1,
        "dotX1": body[0], "dotY1": body[1], "dotX2": body[2], "dotY2": body[3],
    }))
    lines.extend(_pin_lines(rows, parent_of=parent_of, base_z=base_z,
                            id_prefix=id_prefix))
    return lines


def _index_of(z: int, base_z: int) -> int:
    return (z - base_z) // 5


def _details(text: str):
    stats = ParseStats(source="synthetic", editor_version="3.2.149")
    records = _iter_schematic_records(text, stats)
    return _symbol_details_from_records(records, stats), stats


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


# ------------------------------------------------- 1. the file wins, exactly


def test_a_stated_rotation_beats_the_conflicting_body_box():
    """Pin 1 sits right of the body (box would say ``right``) and states 0.

    The row's 0 means "points right **toward** the body", i.e. the outward
    escape is left; the file must win over the derivation and say so.
    """
    lines = _symbol_doc([
        {"number": "1", "name": "VOUT", "x": 30.0, "y": 0.0,
         "length": 12.5, "rotation": 0},
    ])
    detail = _details("\n".join(lines))[0][SYMBOL]
    # The field arrives in the offsets key space, unchanged, and the tip itself
    # is not moved by the rotation (the pose is not this batch's business).
    assert detail.offsets == {"1": (30.0, 0.0)}
    assert detail.pin_lengths == {"1": 12.5}
    assert detail.pin_rotations == {"1": 0}

    profile = from_parsed_symbol(detail)
    pin = profile.pin("1")
    assert pin.direction == "left", "the raw rotation must win over the body box"
    assert pin.direction_source == DIRECTION_SOURCE_PIN
    assert pin.length == 12.5, "the stated length is carried exactly"
    assert pin.tip == (30.0, 0.0)


def test_the_four_raw_angles_map_one_by_one():
    """0/90/180/270 -> left/down/right/up, with the body box contradicting two.

    Pins 2 and 4 sit where the box would say the opposite direction, so this is
    the mapping asserted, not a coincidence with the derivation. The pin
    transform anchor is asserted in the same test: this batch may not have
    touched ``COMPONENT`` pose math.
    """
    rows = [
        {"number": "1", "x": -30.0, "y": 0.0, "rotation": 0},
        {"number": "2", "x": 0.0, "y": -30.0, "rotation": 90},
        {"number": "3", "x": 30.0, "y": 0.0, "rotation": 180},
        {"number": "4", "x": 0.0, "y": 30.0, "rotation": 270},
    ]
    detail = _details("\n".join(_symbol_doc(rows)))[0][SYMBOL]
    profile = from_parsed_symbol(detail)
    got = [(pin.number, pin.direction, pin.direction_source) for pin in profile.pins]
    assert got == [
        ("1", "left", DIRECTION_SOURCE_PIN),
        ("2", "down", DIRECTION_SOURCE_PIN),
        ("3", "right", DIRECTION_SOURCE_PIN),
        ("4", "up", DIRECTION_SOURCE_PIN),
    ]
    assert PIN_ROTATION_DIRECTIONS == {0: "left", 90: "down", 180: "right",
                                       270: "up"}
    # Stored y is negated once at the parser boundary; rotation changed nothing.
    assert profile.pin("2").tip == (0.0, 30.0)
    assert profile.pin("4").tip == (0.0, -30.0)

    # The placement transform is untouched by the new pin field.
    assert _transform_point(10.0, 0.0, rotation=0.0, mirror=False,
                            ox=0.0, oy=0.0) == (10.0, 0.0)
    assert _transform_point(10.0, 0.0, rotation=90.0, mirror=False,
                            ox=0.0, oy=0.0) == (0.0, 10.0)


# ------------------------------------- 2. silence, partial fields, bad values


def test_missing_fields_keep_the_old_body_box_fallback():
    """A hand-built symbol with no maps reads exactly as before 708A."""
    profile = from_parsed_symbol(_Parsed(
        uuid="sym-old",
        offsets={"1": (-30.0, 0.0), "2": (30.0, 0.0)},
        body=(-20.0, -10.0, 20.0, 10.0),
    ))
    assert [(pin.direction, pin.direction_source) for pin in profile.pins] == [
        ("left", DIRECTION_SOURCE_BODY), ("right", DIRECTION_SOURCE_BODY),
    ]
    assert all(pin.length is None for pin in profile.pins)
    # The gap is still stated (truthfully: this symbol's rows state none).
    assert any("pin length" in note for note in profile.notes), profile.notes


def test_partial_fields_are_independent():
    """A rotation without a length, and a length without a rotation."""
    profile = from_parsed_symbol(_Parsed(
        uuid="sym-partial",
        offsets={"1": (30.0, 0.0), "2": (-30.0, 0.0)},
        body=(-20.0, -10.0, 20.0, 10.0),
        pin_rotations={"1": 90},
        pin_lengths={"2": 7.0},
    ))
    one, two = profile.pins
    assert one.direction == "down" and one.direction_source == DIRECTION_SOURCE_PIN
    assert one.length is None, "no length was stated, so none is invented"
    assert two.direction == "left" and two.direction_source == DIRECTION_SOURCE_BODY
    assert two.length == 7.0


def test_unusable_values_are_reported_and_never_marked_pin_record():
    profile = from_parsed_symbol(_Parsed(
        uuid="sym-bad",
        offsets={"1": (30.0, 0.0)},
        body=(-20.0, -10.0, 20.0, 10.0),
        pin_rotations={"1": 45},
        pin_lengths={"1": "n/a"},
    ))
    pin = profile.pins[0]
    assert pin.direction == "right", "an unsupported angle falls back to the box"
    assert pin.direction_source == DIRECTION_SOURCE_BODY
    assert pin.length is None
    joined = " ".join(profile.notes)
    assert "not one of 0/90/180/270" in joined
    assert "not a finite number" in joined
    assert "falls back to the body-box reading" in joined


# ------------------------------- 3. repeated library documents, three-state


def _two_copies(first_rows, second_rows, **second_kwargs):
    first = _symbol_doc(first_rows)
    second = _symbol_doc(second_rows, **second_kwargs)
    return _details("\n".join(first + second))


def test_a_copy_that_only_renumbers_and_reorders_is_not_a_conflict():
    rows = [{"number": "1", "name": "A", "x": -30.0, "y": 0.0,
             "length": 10, "rotation": 0},
            {"number": "2", "name": "B", "x": 30.0, "y": 0.0,
             "length": 10, "rotation": 180}]
    detail, stats = _two_copies(
        rows, list(reversed(rows)), base_z=100, id_prefix="q",
    )
    assert stats.conflicting_library_documents == 0
    # First-wins still owns the reading; both copies say the same definition.
    assert detail[SYMBOL].pin_lengths == {"1": 10, "2": 10}
    assert detail[SYMBOL].pin_rotations == {"1": 0, "2": 180}


def test_a_length_disagreement_is_counted_and_the_first_copy_wins():
    first = [{"number": "1", "x": -30.0, "y": 0.0, "length": 10, "rotation": 0}]
    second = [{"number": "1", "x": -30.0, "y": 0.0, "length": 12, "rotation": 0}]
    detail, stats = _two_copies(first, second)
    assert stats.conflicting_library_documents == 1
    assert detail[SYMBOL].pin_lengths == {"1": 10}, "first-wins is unchanged"


def test_a_rotation_disagreement_is_counted():
    first = [{"number": "1", "x": -30.0, "y": 0.0, "length": 10, "rotation": 0}]
    second = [{"number": "1", "x": -30.0, "y": 0.0, "length": 10, "rotation": 180}]
    _detail, stats = _two_copies(first, second)
    assert stats.conflicting_library_documents == 1


def test_a_one_sided_missing_field_is_not_a_conflict():
    """Silence is not a disagreement about the definition."""
    first = [{"number": "1", "x": -30.0, "y": 0.0, "length": 10, "rotation": 0}]
    second = [{"number": "1", "x": -30.0, "y": 0.0}]
    _detail, stats = _two_copies(first, second)
    assert stats.conflicting_library_documents == 0


def test_a_missing_first_copy_keeps_fallback_when_the_second_has_fields():
    """The reverse order is also silent: first-wins does not merge the later copy."""
    first = [{"number": "1", "x": -30.0, "y": 0.0}]
    second = [{"number": "1", "x": -30.0, "y": 0.0, "length": 10, "rotation": 0}]
    detail, stats = _two_copies(first, second)
    assert stats.conflicting_library_documents == 0
    assert detail[SYMBOL].pin_lengths == {}
    assert detail[SYMBOL].pin_rotations == {}
    pin = from_parsed_symbol(detail[SYMBOL]).pins[0]
    assert pin.direction == "left"
    assert pin.direction_source == DIRECTION_SOURCE_BODY
    assert pin.length is None


def test_one_and_one_point_zero_are_the_same_measurement():
    first = [{"number": "1", "x": -30.0, "y": 0.0, "length": 1, "rotation": 0}]
    second = [{"number": "1", "x": -30.0, "y": 0.0, "length": 1.0, "rotation": 0.0}]
    _detail, stats = _two_copies(first, second)
    assert stats.conflicting_library_documents == 0


# ----------------------------------------- 4. both consumers, one shared mapper


def _rows_for_consumers():
    return [{"number": "1", "name": "VIN", "x": -30.0, "y": 0.0,
             "length": 12.5, "rotation": 0},
            {"number": "2", "name": "VOUT", "x": 30.0, "y": 0.0,
             "length": 8.0, "rotation": 180}]


def test_the_epro2_and_elibz2_readers_agree_through_the_one_mapper(tmp_path):
    rows = _rows_for_consumers()
    # V3 keys pin attributes by e<zIndex>; the elibz2 stream keys them by the
    # PIN row's own id. Same rows, two shapes, one mapper.
    project = _epro2(tmp_path, _symbol_doc(rows))
    archive = _elibz2(tmp_path, _symbol_doc(
        rows, edit_version="4.1.93", base_z=100, id_prefix="v", v4_pin_key=True,
    ))

    from_project = from_parsed_symbol(collect_symbol_details(project)[SYMBOL])
    from_archive = load_elibz2_symbol(
        archive, symbol_uuid=SYMBOL, library_uuid=LIBRARY,
    ).symbol_profile()

    grid = lambda profile: [  # noqa: E731 - a tiny projection, printed on failure
        (pin.number, pin.name, pin.length, pin.direction, pin.direction_source)
        for pin in profile.pins
    ]
    assert grid(from_project) == grid(from_archive) == [
        ("1", "VIN", 12.5, "left", DIRECTION_SOURCE_PIN),
        ("2", "VOUT", 8.0, "right", DIRECTION_SOURCE_PIN),
    ]


# ------------------------------------------------- 5. JSON and hash domain


def _jsonable_profile() -> SymbolProfile:
    return from_parsed_symbol(_Parsed(
        uuid="sym-json",
        offsets={"1": (30.0, 0.0)},
        body=(-20.0, -10.0, 20.0, 10.0),
        pin_lengths={"1": 12.5},
        pin_rotations={"1": 0},
    ))


def test_the_json_has_no_new_keys_and_the_round_trip_is_stable():
    profile = _jsonable_profile()
    payload = profile.to_jsonable()
    assert set(payload) == {
        "kind", "profileVersion", "symbolRef", "title", "body", "pins", "poses",
        "poseSource", "valueRow", "texts", "pinTexts", "source", "notes",
    }
    assert set(payload["pins"][0]) == {
        "number", "name", "tip", "direction", "directionSource",
        "electricalRole", "roleSource", "pinType", "length",
    }
    text = json.dumps(payload, sort_keys=True)
    assert "pin_lengths" not in text and "pin_rotations" not in text
    assert payload["pins"][0]["length"] == 12.5
    assert payload["pins"][0]["directionSource"] == DIRECTION_SOURCE_PIN

    reloaded = SymbolProfile.from_dict(payload)
    assert reloaded.geometry_hash() == profile.geometry_hash()
    assert reloaded.pins[0].length == 12.5
    assert reloaded.pins[0].direction_source == DIRECTION_SOURCE_PIN
    assert reloaded.pins[0].direction == "left"


def test_the_hash_ignores_length_and_direction_source_but_not_direction():
    profile = _jsonable_profile()
    baseline = profile.geometry_hash()

    length_only = profile.to_jsonable()
    length_only["pins"][0]["length"] = 99.0
    assert SymbolProfile.from_dict(length_only).geometry_hash() == baseline

    source_only = profile.to_jsonable()
    source_only["pins"][0]["directionSource"] = DIRECTION_SOURCE_BODY
    assert SymbolProfile.from_dict(source_only).geometry_hash() == baseline

    direction = profile.to_jsonable()
    direction["pins"][0]["direction"] = "right"
    assert SymbolProfile.from_dict(direction).geometry_hash() != baseline


# ----------------------- 6. refs / names / types / units / key space intact


def test_refs_names_types_and_unit_partitions_are_untouched():
    rows = [
        {"number": "1", "name": "A", "x": -30.0, "y": 0.0,
         "partId": "DEMO.1", "length": 10, "rotation": 0},
        {"number": "2", "name": "B", "x": 30.0, "y": 0.0,
         "partId": "DEMO.2"},
    ]
    text = "\n".join(_symbol_doc(rows))
    stats = ParseStats(source="synthetic", editor_version="3.2.149")
    symbol = _collect_symbols(_iter_schematic_records(text, stats), stats,
                              pin_key="zIndex")[SYMBOL]
    assert symbol.pins == {"1": ((-30.0, 0.0), "e10"),
                           "2": ((30.0, 0.0), "e15")}, "the refs did not move"
    assert symbol.pin_names == {"1": "A", "2": "B"}
    assert symbol.pin_types == {"1": "Undefined", "2": "Undefined"}
    assert sorted(symbol.parts) == ["DEMO.1", "DEMO.2"]
    assert symbol.parts["DEMO.1"].pins == {"1": ((-30.0, 0.0), "e10")}
    assert symbol.parts["DEMO.2"].pins == {"2": ((30.0, 0.0), "e15")}

    detail = _symbol_details_from_records(
        _iter_schematic_records(text, ParseStats(source="s", editor_version="3.2.149")),
        None,
    )[SYMBOL]
    assert set(detail.pin_lengths) == {"1"}, "pin 2 stated none: no key invented"
    assert set(detail.pin_rotations) == {"1"}
    assert set(detail.pin_lengths) <= set(detail.offsets)
    assert set(detail.pin_rotations) <= set(detail.offsets)
