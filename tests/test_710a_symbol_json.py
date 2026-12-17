"""710A: the reference library's ``kind="symbol"`` JSON, read directly.

SS34/BSS138 measured 2026-12-14: the outer JSON is one symbol — one unit, one
PART, one SYMBOL ``DOCHEAD`` — and its ``symbolUuid``, ``units[0].id``,
``units[0].pins`` order and ``name`` agree with that record stream. 709F proved
the stream itself was readable by appending a temporary ``SCH_PAGE``; this file
pins the production read that needs **no** page and builds **no** empty project.

Every stream here is synthesised in ``tmp_path`` — no fixture, no real file.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from boardwise.parsers.elibz import (
    Elibz2Error,
    SymbolJsonError,
    load_elibz2_symbol,
    load_symbol_json,
)
from boardwise.parsers.schematic import SymbolGraphic, collect_symbol_graphics

UUID = "18dfbfd14e62ab7a"
PART = "PARTX.1"


def _record(envelope: dict, body: dict | None = None) -> str:
    head = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))
    if body is None:
        return head + "|||"
    return (
        head
        + "||"
        + json.dumps(body, ensure_ascii=False, separators=(",", ":"))
        + "|"
    )


def _pin_attr(parent: str, key: str, value: str, *, x: float, y: float) -> dict:
    return {
        "partId": PART,
        "groupId": "",
        "locked": False,
        "zIndex": 0,
        "parentId": parent,
        "key": key,
        "value": value,
        "keyVisible": False,
        "valueVisible": False,
        "x": x,
        "y": y,
        "rotation": 0,
        "color": None,
        "fillColor": None,
        "fontFamily": None,
        "fontSize": None,
        "strikeout": False,
        "underline": False,
        "italic": False,
        "fontWeight": False,
        "align": "LEFT_BOTTOM",
        "version": "2.0",
    }


#: ``(Pin Number, Pin Name, tip x, rotation, PIN id)``, in PIN record order.
PINS = (
    ("2", "A", 10.0, 180, "e5"),
    ("1", "K", -10.0, 0, "e9"),
)


def _stream_lines(
    *,
    symbol_uuid: str = UUID,
    meta_title: str = "PARTX",
    part_id: str = PART,
    doc_type: str = "SYMBOL",
    pins: tuple = PINS,
) -> list[str]:
    """One synthetic symbol: the shape SS34 measures, small enough to read."""
    lines = [
        _record(
            {"type": "DOCHEAD"},
            {
                "docType": doc_type,
                "uuid": symbol_uuid,
                "editVersion": "4.1.93",
                "version": "1793247982191",
            },
        ),
        _record(
            {"type": "CANVAS", "ticket": 1, "id": "CANVAS"},
            {"originX": 0, "originY": 0},
        ),
        _record(
            {"type": "PART", "ticket": 2, "id": part_id},
            {"BBOX": [-7.5, -8.5, 5.5, 8.5], "title": part_id},
        ),
        _record(
            {"type": "ATTR", "ticket": 3, "id": "e0"},
            _pin_attr("", "Symbol", "PARTX", x=0, y=0),
        ),
        # Corners written high/low on purpose: RECT keeps both as stated.
        _record(
            {"type": "RECT", "ticket": 4, "id": "e2"},
            {"partId": part_id, "dotX1": -7, "dotY1": 8, "dotX2": 7, "dotY2": -8},
        ),
        _record(
            {"type": "POLY", "ticket": 5, "id": "e3"},
            {
                "partId": part_id,
                "points": [
                    {"x": 5, "y": -6},
                    {"x": -5, "y": 0},
                    {"x": 5, "y": 7},
                ],
                "closed": True,
            },
        ),
    ]
    for index, (number, name, x, rotation, parent) in enumerate(pins):
        ticket = 6 + index * 4
        lines.append(
            _record(
                {"type": "PIN", "ticket": ticket, "id": parent},
                {
                    "partId": part_id,
                    # Deliberately not ``e<zIndex>``: SS34 measures PIN id ``e5``
                    # with zIndex 6, so a reader that keyed pins by zIndex would
                    # silently build a different key space (the 710A mutation B).
                    "zIndex": 6 + index * 4,
                    "display": True,
                    "x": x,
                    "y": 0,
                    "length": 10,
                    "rotation": rotation,
                    "pinShape": "NONE",
                },
            )
        )
        lines.append(
            _record(
                {"type": "ATTR", "ticket": ticket + 1, "id": f"{parent}-name"},
                _pin_attr(parent, "Pin Name", name, x=x, y=1),
            )
        )
        lines.append(
            _record(
                {"type": "ATTR", "ticket": ticket + 2, "id": f"{parent}-number"},
                _pin_attr(parent, "Pin Number", number, x=x + 1, y=1),
            )
        )
        lines.append(
            _record(
                {"type": "ATTR", "ticket": ticket + 3, "id": f"{parent}-type"},
                _pin_attr(parent, "Pin Type", "Passive", x=x, y=0),
            )
        )
    lines.append(
        _record(
            {"type": "META", "ticket": 99, "id": "META"},
            {"title": meta_title, "description": meta_title, "docType": 2},
        )
    )
    return lines


def _envelope(
    lines: list[str],
    *,
    name: str = "PARTX",
    symbol_uuid: str = UUID,
    kind: str = "symbol",
    units: list | None = None,
) -> dict:
    if units is None:
        units = [{"id": PART, "name": PART, "title": None, "pins": ["2", "1"]}]
    return {
        "name": name,
        "kind": kind,
        "symbolUuid": symbol_uuid,
        "designator": "D?",
        "description": "",
        "units": units,
        "symbolDoc": lines,
    }


def _write(tmp_path: Path, envelope: dict, name: str = "SYM.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(envelope, ensure_ascii=False), encoding="utf-8")
    return path


def _rows(rows: list[SymbolGraphic] | tuple[SymbolGraphic, ...]) -> list[tuple]:
    return [
        (row.symbol, row.document, row.record, row.kind, row.points, row.closed)
        for row in rows
    ]


def test_reads_detail_graphics_and_profile_in_one_pass(tmp_path: Path) -> None:
    path = _write(tmp_path, _envelope(_stream_lines()))
    loaded = load_symbol_json(path)

    assert loaded.symbol_uuid == UUID
    assert loaded.title == "PARTX"
    assert loaded.editor_version == "4.1.93"
    assert loaded.file_sha256 == hashlib.sha256(path.read_bytes()).hexdigest()

    detail = loaded.detail
    assert detail.uuid == UUID
    assert detail.title == "PARTX"
    assert detail.offsets == {"2": (10.0, 0.0), "1": (-10.0, 0.0)}
    assert detail.pin_names == {"2": "A", "1": "K"}
    assert detail.pin_types == {"2": "Passive", "1": "Passive"}
    assert detail.pin_lengths == {"2": 10, "1": 10}
    assert detail.pin_rotations == {"2": 180, "1": 0}
    assert detail.pin_texts["2"]["name"]["value"] == "A"
    assert detail.pin_texts["1"]["number"]["value"] == "1"
    # The drawn extent is the union of RECT/POLY, in canvas space.
    assert detail.body == (-7.0, -8.0, 7.0, 8.0)

    assert _rows(loaded.graphics) == [
        (UUID, 0, "e2", "rect", ((-7.0, -8.0), (7.0, 8.0)), None),
        (UUID, 0, "e3", "poly", ((5.0, 6.0), (-5.0, 0.0), (5.0, -7.0)), True),
    ]

    profile = loaded.symbol_profile()
    assert profile.source == f"symbol-json:{UUID}:sha256:{loaded.file_sha256}"
    assert "\\" not in profile.source and "/" not in profile.source
    assert profile.title == "PARTX"
    assert profile.body == (-7.0, -8.0, 7.0, 8.0)
    assert {pin.number: pin.tip for pin in profile.pins} == {
        "2": (10.0, 0.0),
        "1": (-10.0, 0.0),
    }
    assert {pin.number: pin.name for pin in profile.pins} == {"2": "A", "1": "K"}
    assert {pin.number: pin.length for pin in profile.pins} == {"2": 10, "1": 10}
    assert any('kind="symbol" JSON' in note for note in profile.notes)


def test_no_page_is_appended_and_the_stream_hash_is_the_joined_lines(
    tmp_path: Path,
) -> None:
    lines = _stream_lines()
    envelope = _envelope(lines)
    path = _write(tmp_path, envelope)
    before = path.read_bytes()

    loaded = load_symbol_json(path)

    expected = "\n".join(lines)
    assert loaded.stream_sha256 == hashlib.sha256(expected.encode("utf-8")).hexdigest()
    # The stream has no SCH_PAGE and none was invented: every primitive still
    # belongs to document 0, the one SYMBOL head.
    assert {row.document for row in loaded.graphics} == {0}
    # And nothing was written back to the JSON — no page, no rewritten stream.
    assert path.read_bytes() == before


def test_symbol_uuid_must_equal_the_dochead_uuid(tmp_path: Path) -> None:
    path = _write(
        tmp_path, _envelope(_stream_lines(), symbol_uuid="ffffffffffffffff")
    )
    with pytest.raises(
        SymbolJsonError, match="does not match the stream's one DOCHEAD"
    ):
        load_symbol_json(path)


def test_units_pins_must_follow_the_pin_record_order(tmp_path: Path) -> None:
    units = [{"id": PART, "name": PART, "title": None, "pins": ["1", "2"]}]
    path = _write(tmp_path, _envelope(_stream_lines(), units=units))
    with pytest.raises(SymbolJsonError, match="does not equal the PIN record order"):
        load_symbol_json(path)


def _two_parts(envelope: dict) -> None:
    envelope["symbolDoc"].insert(
        3,
        _record(
            {"type": "PART", "ticket": 77, "id": "SECOND.2"},
            {"BBOX": [0, 0, 1, 1], "title": "SECOND.2"},
        ),
    )


def _two_units(envelope: dict) -> None:
    envelope["units"] = [
        {"id": PART, "name": PART, "title": None, "pins": ["2", "1"]},
        {"id": "PARTX.2", "name": "PARTX.2", "title": None, "pins": []},
    ]


def _extra_page_head(envelope: dict) -> None:
    envelope["symbolDoc"].append(
        _record({"type": "DOCHEAD"}, {"docType": "SCH_PAGE", "uuid": "page-1"})
    )


def _single_page_head(envelope: dict) -> None:
    head = _record({"type": "DOCHEAD"}, {"docType": "SCH_PAGE", "uuid": "page-1"})
    envelope["symbolDoc"][0] = head


def _no_dochead(envelope: dict) -> None:
    envelope["symbolDoc"].pop(0)


def _wrong_kind(envelope: dict) -> None:
    envelope["kind"] = "symbol-group"


def _empty_uuid(envelope: dict) -> None:
    envelope["symbolUuid"] = ""


def _other_unit_id(envelope: dict) -> None:
    envelope["units"][0]["id"] = "OTHER.1"


def _other_name(envelope: dict) -> None:
    envelope["name"] = "OTHER"


def _missing_symbol_doc(envelope: dict) -> None:
    envelope.pop("symbolDoc")


def _non_string_line(envelope: dict) -> None:
    envelope["symbolDoc"][1] = {"type": "CANVAS"}


def _line_break_line(envelope: dict) -> None:
    envelope["symbolDoc"][1] = envelope["symbolDoc"][1] + "\n" + envelope["symbolDoc"][2]


def _malformed_tail(envelope: dict) -> None:
    envelope["symbolDoc"].append('{"type":"PIN"')


def _empty_body_tail(envelope: dict) -> None:
    envelope["symbolDoc"].append(_record({"type": "ATTR"}))


def _duplicate_pin_number(envelope: dict) -> None:
    for line in envelope["symbolDoc"]:
        if '"Pin Number"' in line and '"value":"1"' in line:
            envelope["symbolDoc"][envelope["symbolDoc"].index(line)] = line.replace(
                '"value":"1"', '"value":"2"'
            )
            return
    raise AssertionError("the synthetic stream has no Pin Number 1 to duplicate")


def _missing_pin_number(envelope: dict) -> None:
    envelope["symbolDoc"][:] = [
        line for line in envelope["symbolDoc"] if '"Pin Number","value":"1"' not in line
    ]


def _dangling_pin_name(envelope: dict) -> None:
    envelope["symbolDoc"][:] = [
        line.replace('"parentId":"e5"', '"parentId":"e99"')
        if '"Pin Name"' in line and '"parentId":"e5"' in line
        else line
        for line in envelope["symbolDoc"]
    ]


@pytest.mark.parametrize(
    ("mutate", "match"),
    [
        (_wrong_kind, 'not "symbol"'),
        (_empty_uuid, "symbolUuid is empty"),
        # 710B: a multi-unit symbol is legal, so the two old blanket refusals are
        # now the concrete illegal shapes — a declared unit the stream gives no
        # PART, and a PART no unit declares. Total counts still have to agree.
        (_two_units, "carries 1 PART record\\(s\\) but the file declares 2 unit"),
        (_two_parts, "carries 2 PART record\\(s\\) but the file declares 1 unit"),
        (_extra_page_head, "DOCHEAD"),
        (_single_page_head, 'not "SYMBOL"'),
        (_no_dochead, "no DOCHEAD"),
        (_other_unit_id, "does not match the PART envelope id"),
        (_other_name, "does not match the stream's META.title"),
        (_missing_symbol_doc, "symbolDoc is missing or empty"),
        (_non_string_line, "is not a string"),
        (_line_break_line, "more than"),
        (_malformed_tail, "unparseable record"),
        (_empty_body_tail, "empty body"),
        (_duplicate_pin_number, "used by two PIN records"),
        (_missing_pin_number, "carry no Pin Number"),
        (_dangling_pin_name, "which is no PIN record"),
    ],
)
def test_refusals_name_the_concrete_reason(tmp_path: Path, mutate, match: str) -> None:
    envelope = _envelope(_stream_lines())
    mutate(envelope)
    path = _write(tmp_path, envelope)
    with pytest.raises(SymbolJsonError, match=match):
        load_symbol_json(path)


def test_empty_file_and_bad_json_are_refused_with_the_reason(tmp_path: Path) -> None:
    empty = tmp_path / "empty.json"
    empty.write_bytes(b"")
    with pytest.raises(SymbolJsonError, match="the file is empty"):
        load_symbol_json(empty)

    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    with pytest.raises(SymbolJsonError, match="not JSON"):
        load_symbol_json(broken)


def test_page_reader_and_json_reader_project_the_same_primitives(
    tmp_path: Path,
) -> None:
    """The 709E path and the JSON path share one projection loop."""
    lines = _stream_lines()
    loaded = load_symbol_json(_write(tmp_path, _envelope(lines)))

    page = tmp_path / "P1.esch2"
    page.write_text(
        "\n".join(
            [
                *lines,
                _record({"type": "DOCHEAD"}, {"docType": "SCH_PAGE", "uuid": "p-1"}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    assert _rows(collect_symbol_graphics(page)) == _rows(loaded.graphics)


def test_elibz2_reader_keeps_its_own_refusal_type(tmp_path: Path) -> None:
    """The 038Q4 container is untouched: its refusals stay ``Elibz2Error``."""
    assert not issubclass(SymbolJsonError, Elibz2Error)
    assert not issubclass(Elibz2Error, SymbolJsonError)

    path = tmp_path / "not-a-container.elibz2"
    path.write_bytes(b"not a zip")
    with pytest.raises(Elibz2Error, match="not a readable ZIP"):
        load_elibz2_symbol(path, symbol_uuid="u", library_uuid="l")
