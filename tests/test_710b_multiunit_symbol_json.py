"""710B: one ``kind="symbol"`` JSON with several units (the STM32 four-unit shape).

710A read the one-unit reference JSON. The public corpus has exactly one
multi-unit symbol (``STM32MP157DAB1``: one ``SYMBOL`` ``DOCHEAD``, four ``PART``
records, four ``units``, every ``PIN``/``ATTR``/``RECT``/``CIRCLE`` naming its
PART through ``partId``). This file pins the read that shape needs: the combined
``detail``/``graphics`` stay the file's fidelity, and ``symbol_profile`` answers
only per unit — never a mixed or "first unit" profile.

Every stream is synthesised in ``tmp_path``; no fixture and no real file.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from boardwise.parsers.elibz import SymbolJsonError, load_symbol_json

UUID = "18dfbfd14e62ab7a"
U1 = "PARTX.1"
U2 = "PARTX.2"
TITLE = "MULTI"

#: ``(PART id, Pin Number, Pin Name, PIN id, tip x)`` — deliberately interleaved:
#: the per-unit order (1, 2) and (3, 4) is not the global PIN order (1, 3, 2, 4).
PINS = (
    (U1, "1", "A", "e1", 10.0),
    (U2, "3", "C", "e2", 20.0),
    (U1, "2", "B", "e3", 30.0),
    (U2, "4", "D", "e4", 40.0),
)


def _pin_attr(part: str, parent: str, key: str, value: str, *, x: float) -> dict:
    return {
        "partId": part,
        "parentId": parent,
        "key": key,
        "value": value,
        "zIndex": 0,
        "x": x,
        "y": 1,
        "rotation": 0,
        "align": "LEFT_BOTTOM",
        "version": "2.0",
    }


def _records() -> list[tuple[dict, dict | None]]:
    """``(head, body)`` in stream order — bodies are mutable for the refusals."""
    rows: list[tuple[dict, dict | None]] = [
        (
            {"type": "DOCHEAD"},
            {
                "docType": "SYMBOL",
                "uuid": UUID,
                "editVersion": "2.3.0",
                "version": "1791022639107",
            },
        ),
        ({"type": "CANVAS", "id": "CANVAS"}, {"originX": 0, "originY": 0}),
        ({"type": "PART", "id": U1}, {"BBOX": [-7, -8, 7, 8], "title": U1}),
        ({"type": "PART", "id": U2}, {"BBOX": [20, 20, 40, 40], "title": U2}),
        (
            {"type": "RECT", "id": "rect-u1"},
            {"partId": U1, "dotX1": -7, "dotY1": 8, "dotX2": 7, "dotY2": -8},
        ),
        (
            {"type": "RECT", "id": "rect-u2"},
            {"partId": U2, "dotX1": 20, "dotY1": 40, "dotX2": 40, "dotY2": 20},
        ),
        (
            {"type": "POLY", "id": "poly-u1"},
            {
                "partId": U1,
                "points": [{"x": 5, "y": -6}, {"x": -5, "y": 0}, {"x": 5, "y": 7}],
                "closed": True,
            },
        ),
    ]
    for index, (part, number, name, pin_id, x) in enumerate(PINS):
        rows.append(
            (
                {"type": "PIN", "id": pin_id},
                {
                    "partId": part,
                    "zIndex": index,
                    "display": True,
                    "x": x,
                    "y": 0,
                    "length": 10,
                    "rotation": 0,
                    "pinShape": "NONE",
                },
            )
        )
        rows.append(({"type": "ATTR", "id": pin_id + "-n"}, _pin_attr(part, pin_id, "Pin Number", number, x=x)))
        rows.append(({"type": "ATTR", "id": pin_id + "-name"}, _pin_attr(part, pin_id, "Pin Name", name, x=x)))
        rows.append(({"type": "ATTR", "id": pin_id + "-t"}, _pin_attr(part, pin_id, "Pin Type", "Passive", x=x)))
    rows.append(({"type": "META", "id": "META"}, {"title": TITLE, "description": TITLE, "docType": 2}))
    return rows


def _line(head: dict, body: dict | None) -> str:
    text = json.dumps(head, ensure_ascii=False, separators=(",", ":"))
    if body is None:
        return text + "|||"
    return text + "||" + json.dumps(body, ensure_ascii=False, separators=(",", ":")) + "|"


def _envelope(
    records: list[tuple[dict, dict | None]],
    *,
    units: list[dict] | None = None,
    name: str = TITLE,
) -> dict:
    if units is None:
        units = [
            {"id": U1, "name": U1, "title": None, "pins": ["1", "2"]},
            {"id": U2, "name": U2, "title": None, "pins": ["3", "4"]},
        ]
    return {
        "name": name,
        "kind": "symbol",
        "symbolUuid": UUID,
        "designator": "U?",
        "description": "",
        "units": units,
        "symbolDoc": [_line(head, body) for head, body in records],
    }


def _write(tmp_path: Path, envelope: dict) -> Path:
    path = tmp_path / "MULTI.json"
    path.write_text(json.dumps(envelope, ensure_ascii=False), encoding="utf-8")
    return path


def _load(tmp_path: Path, envelope: dict):
    return load_symbol_json(_write(tmp_path, envelope))


def _body(records, record_id: str) -> dict:
    for head, body in records:
        if head.get("id") == record_id and body is not None:
            return body
    raise AssertionError(f"no record {record_id!r} in the synthetic stream")


def test_each_unit_profile_comes_from_its_own_records(tmp_path: Path) -> None:
    envelope = _envelope(_records())
    loaded = _load(tmp_path, envelope)

    # The combined read is the file's own fidelity: every pin, one union body.
    assert loaded.symbol_uuid == UUID
    assert loaded.title == TITLE
    assert list(loaded.detail.offsets) == ["1", "3", "2", "4"]
    assert loaded.detail.body == (-7.0, -40.0, 40.0, 8.0)
    assert [(row.record, row.document) for row in loaded.graphics] == [
        ("rect-u1", 0),
        ("rect-u2", 0),
        ("poly-u1", 0),
    ]

    assert [unit_id for unit_id, _profile in loaded.unit_profiles] == [U1, U2]
    first = loaded.symbol_profile(U1)
    second = loaded.symbol_profile(U2)
    assert first.body == (-7.0, -8.0, 7.0, 8.0)
    assert second.body == (20.0, -40.0, 40.0, -20.0)
    assert first.pin_numbers() == ["1", "2"]
    assert second.pin_numbers() == ["3", "4"]
    assert {pin.number: pin.tip for pin in first.pins} == {
        "1": (10.0, 0.0),
        "2": (30.0, 0.0),
    }
    assert {pin.number: pin.tip for pin in second.pins} == {
        "3": (20.0, 0.0),
        "4": (40.0, 0.0),
    }
    assert first.geometry_hash() != second.geometry_hash()
    assert first.source == second.source == loaded.source
    assert first.title == second.title == TITLE
    assert first.to_jsonable()["pins"] and second.to_jsonable()["pins"]
    # The multi note says the profile is one unit, not the whole file.
    assert any("unit: this profile is unit 'PARTX.1' alone" in note for note in first.notes)
    assert any("unit: this profile is unit 'PARTX.2' alone" in note for note in second.notes)
    assert not any("unit: this profile" in note for note in first.notes[:2])


def test_interleaved_pin_stream_is_ordered_per_unit(tmp_path: Path) -> None:
    """A unit's list is checked against that unit's PIN order, not the global one."""
    records = _records()
    envelope = _envelope(records)
    loaded = _load(tmp_path, envelope)
    assert loaded.symbol_profile(U1).pin_numbers() == ["1", "2"]
    assert list(loaded.detail.offsets) != ["1", "2"]

    units = [
        {"id": U1, "name": U1, "title": None, "pins": ["1", "2"]},
        {"id": U2, "name": U2, "title": None, "pins": ["4", "3"]},
    ]
    with pytest.raises(SymbolJsonError, match="does not equal the PIN record order"):
        load_symbol_json(_write(tmp_path, _envelope(_records(), units=units)))


def test_multi_unit_profile_needs_explicit_unit(tmp_path: Path) -> None:
    loaded = _load(tmp_path, _envelope(_records()))
    with pytest.raises(SymbolJsonError, match="declares 2 units") as caught:
        loaded.symbol_profile()
    assert "not one drawable instance" in str(caught.value)
    assert U1 in str(caught.value) and U2 in str(caught.value)

    with pytest.raises(SymbolJsonError, match="unknown unit id 'NOPE'"):
        loaded.symbol_profile("NOPE")


def test_single_unit_explicit_and_implicit_profiles_agree(tmp_path: Path) -> None:
    records = _records()
    units = [{"id": U1, "name": U1, "title": None, "pins": ["1", "2"]}]
    kept = [
        (head, body)
        for head, body in records
        if head["type"] in ("DOCHEAD", "META")
        or (head["type"] == "PART" and head["id"] == U1)
        or str((body or {}).get("partId") or "") == U1
    ]
    loaded = _load(tmp_path, _envelope(kept, units=units))

    implicit = loaded.symbol_profile()
    assert implicit is loaded.symbol_profile(U1)
    assert implicit.to_jsonable() == loaded.symbol_profile(U1).to_jsonable()
    assert len(loaded.unit_profiles) == 1
    assert implicit.body == (-7.0, -8.0, 7.0, 8.0)
    assert implicit.pin_numbers() == ["1", "2"]
    assert not any("unit: this profile" in note for note in implicit.notes)
    assert any('kind="symbol" JSON' in note for note in implicit.notes)


# --------------------------------------------------------------- refusals


def _duplicate_unit(records, envelope: dict) -> None:
    envelope["units"].append({"id": U1, "name": U1, "title": None, "pins": []})


def _empty_unit_id(records, envelope: dict) -> None:
    envelope["units"][1]["id"] = "  "


def _no_units(records, envelope: dict) -> None:
    envelope["units"] = []


def _missing_part(records, envelope: dict) -> None:
    records[:] = [row for row in records if not (row[0]["type"] == "PART" and row[0]["id"] == U2)]


def _extra_part(records, envelope: dict) -> None:
    records.insert(4, ({"type": "PART", "id": "PARTX.3"}, {"BBOX": [0, 0, 1, 1]}))


def _swapped_parts(records, envelope: dict) -> None:
    first = next(i for i, row in enumerate(records) if row[0]["type"] == "PART")
    second = next(i for i, row in enumerate(records) if row[0]["type"] == "PART" and i != first)
    records[first], records[second] = records[second], records[first]


def _pin_unknown_part(records, envelope: dict) -> None:
    _body(records, "e1")["partId"] = "PARTX.9"


def _pin_without_part(records, envelope: dict) -> None:
    _body(records, "e1").pop("partId")


def _attr_cross_unit(records, envelope: dict) -> None:
    _body(records, "e1-n")["partId"] = U2


def _graphic_unknown_part(records, envelope: dict) -> None:
    _body(records, "rect-u2")["partId"] = "PARTX.9"


def _graphic_without_part(records, envelope: dict) -> None:
    _body(records, "rect-u1").pop("partId")


def _cross_unit_pin(records, envelope: dict) -> None:
    """Move pin "2" into U2 and move its declared number with it (totals equal)."""
    _body(records, "e3")["partId"] = U2
    for suffix in ("-n", "-name", "-t"):
        _body(records, "e3" + suffix)["partId"] = U2
    envelope["units"][0]["pins"] = ["1"]
    envelope["units"][1]["pins"] = ["3", "4", "2"]


def _cross_unit_duplicate_number(records, envelope: dict) -> None:
    """U2's pin "3" is renumbered "1", duplicating U1's pin — 4 pins, one number twice."""
    _body(records, "e2-n")["value"] = "1"


def _extra_dochead(records, envelope: dict) -> None:
    records.append(({"type": "DOCHEAD"}, {"docType": "SCH_PAGE", "uuid": "page-1"}))


@pytest.mark.parametrize(
    ("mutate", "match"),
    [
        (_duplicate_unit, f"unit id {U1!r} is declared twice"),
        (_empty_unit_id, r"units\[1\]\.id is empty"),
        (_no_units, "units is empty"),
        (_missing_part, r"carries 1 PART record\(s\) but the file declares 2 unit"),
        (_extra_part, r"carries 3 PART record\(s\) but the file declares 2 unit"),
        (_swapped_parts, "do not match the PART envelope ids"),
        (_pin_unknown_part, r"PIN record 'e1' declares partId 'PARTX\.9'"),
        (_pin_without_part, r"PIN record 'e1' declares no partId"),
        (_attr_cross_unit, "numbers never cross units"),
        (_graphic_unknown_part, "an orphan primitive has no unit"),
        (_graphic_without_part, "an orphan primitive has no unit"),
        (_cross_unit_pin, "does not equal the PIN record order"),
        (_cross_unit_duplicate_number, "used by two PIN records"),
        (_extra_dochead, "DOCHEAD"),
    ],
)
def test_refusals_name_the_concrete_reason(tmp_path: Path, mutate, match: str) -> None:
    records = _records()
    envelope = _envelope(records)
    mutate(records, envelope)
    envelope["symbolDoc"] = [_line(head, body) for head, body in records]
    with pytest.raises(SymbolJsonError, match=match):
        load_symbol_json(_write(tmp_path, envelope))
