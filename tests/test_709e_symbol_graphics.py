"""709E: a SYMBOL document's RECT/POLY primitives survive as themselves.

The reference reader keeps every primitive; Boardwise's ``SymbolDetail`` folds
them into one bbox, which cannot answer "is the diode triangle there, and does
its point order match the source". This file pins the read-only projection:

* only records under a ``DOCHEAD`` whose ``docType`` is exactly ``SYMBOL``;
  a page frame's rectangle and a footprint's polyline are different documents;
* ``document`` is the 0-based ordinal among **all** stream ``DOCHEAD``s, so a
  dropped ``FOOTPRINT`` head still occupies a slot;
* the same SYMBOL uuid may occur twice, and the two documents stay two
  documents (nothing is merged by uuid);
* RECT keeps exactly the two source corners in source order, with ``closed``
  ``None``; POLY keeps every source point in order and the source ``closed``;
* x is normalised and y is negated once; malformed coordinates stay verbatim;
* duplicate records are not deduplicated;
* ``collect_symbol_details``' bbox and ``build_schematic_model`` read exactly
  what they read before the projection exists.

Every file is synthesised in ``tmp_path`` — no fixture and no real project.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

from boardwise.parsers.schematic import (
    SymbolGraphic,
    build_schematic_model,
    collect_symbol_details,
    collect_symbol_graphics,
)


def _record(envelope: dict, body: dict | None = None) -> str:
    head = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))
    return head + "|||" if body is None else (
        head + "||" + json.dumps(body, ensure_ascii=False, separators=(",", ":")) + "|"
    )


def _poly_points(*pairs: tuple) -> list[dict]:
    return [{"x": x, "y": y} for x, y in pairs]


def _projection_lines() -> list[str]:
    """Two SYMBOL documents with the *same* uuid, separated by other docs."""
    poly = [
        {"x": 0, "y": 0},
        {"x": 10, "y": 0},
        {"x": 5, "y": 10},
    ]
    return [
        _record({"type": "DOCHEAD"}, {"docType": "SYMBOL", "uuid": "sym-dup"}),
        _record({"type": "META", "id": "META"}, {"title": "DUP", "docType": "SYMBOL"}),
        # Corners are written high/low on purpose: the projection must not sort
        # them into (min, min)/(max, max).
        _record({"type": "RECT", "id": "r-a"}, {
            "partId": "pid-a", "dotX1": 10, "dotY1": 4,
            "dotX2": -10, "dotY2": -4,
        }),
        _record({"type": "POLY", "id": "p-a"}, {
            "partId": "pid-a", "points": poly, "closed": True,
        }),
        # Byte-for-byte the same primitive: source order keeps both rows.
        _record({"type": "POLY", "id": "p-dup"}, {
            "partId": "pid-a", "points": poly, "closed": True,
        }),
        # Malformed coordinates: kept as written, and y is not negated into a
        # number it never was. The missing ``closed`` stays missing.
        _record({"type": "POLY", "id": "p-mal"}, {
            "partId": "pid-a",
            "points": [{"x": "abc", "y": "nope"}, {"x": "3.5", "y": "-2"}],
        }),
        # A DEVICE head between the two SYMBOL documents still occupies an
        # ordinal, so the second symbol document is not 1.
        _record({"type": "DOCHEAD"}, {"docType": "DEVICE", "uuid": "dev-1"}),
        _record({"type": "META", "id": "META"}, {"title": "R", "docType": "DEVICE"}),
        # FOOTPRINT: a POLY that looks exactly like a symbol primitive, but its
        # document is not a SYMBOL document.
        _record({"type": "DOCHEAD"}, {"docType": "FOOTPRINT", "uuid": "fp-1"}),
        _record({"type": "POLY", "id": "fp-poly"}, {
            "path": [0, 0, "L", 10, 0], "closed": True, "layerId": 3,
        }),
        # Page-level geometry is a page document, not a symbol.
        _record({"type": "DOCHEAD"}, {"docType": "SCH_PAGE", "uuid": "page-1"}),
        _record({"type": "RECT", "id": "page-rect"}, {
            "dotX1": 30, "dotY1": -800, "dotX2": 620, "dotY2": -620,
        }),
        # The same SYMBOL uuid again: a second document, not a continuation.
        _record({"type": "DOCHEAD"}, {"docType": "SYMBOL", "uuid": "sym-dup"}),
        _record({"type": "META", "id": "META"}, {"title": "DUP2", "docType": "SYMBOL"}),
        _record({"type": "RECT", "id": "r-b"}, {
            "partId": "pid-b", "dotX1": -100, "dotY1": -50,
            "dotX2": -120, "dotY2": -70,
        }),
        _record({"type": "POLY", "id": "p-false"}, {
            "partId": "pid-b", "points": _poly_points((1, 1), (2, 2)),
            "closed": False,
        }),
    ]


def _write(path: Path, lines: list[str]) -> Path:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _projection_file(tmp_path: Path) -> Path:
    return _write(tmp_path / "P1.esch2", _projection_lines())


def _rows(records: list[SymbolGraphic]) -> list[tuple]:
    return [
        (record.symbol, record.document, record.record, record.kind,
         record.points, record.closed)
        for record in records
    ]


#: The projection's complete answer, source order. Literal on purpose: a
#: reader that sorts RECT corners, negates y twice, decays malformed values to
#: 0, deduplicates the repeated poly or merges the two documents is a
#: different list.
GRAPHICS = [
    ("sym-dup", 0, "r-a", "rect", ((10.0, -4.0), (-10.0, 4.0)), None),
    ("sym-dup", 0, "p-a", "poly",
     ((0.0, 0.0), (10.0, 0.0), (5.0, -10.0)), True),
    ("sym-dup", 0, "p-dup", "poly",
     ((0.0, 0.0), (10.0, 0.0), (5.0, -10.0)), True),
    ("sym-dup", 0, "p-mal", "poly",
     (("abc", "nope"), (3.5, 2.0)), None),
    ("sym-dup", 4, "r-b", "rect", ((-100.0, 50.0), (-120.0, 70.0)), None),
    ("sym-dup", 4, "p-false", "poly", ((1.0, -1.0), (2.0, -2.0)), False),
]


def test_the_projection_keeps_source_order_identity_and_coordinates(tmp_path):
    path = _projection_file(tmp_path)

    records = collect_symbol_graphics(path)

    assert all(isinstance(record, SymbolGraphic) for record in records)
    assert _rows(records) == GRAPHICS


def test_the_same_symbol_uuid_stays_two_documents(tmp_path):
    path = _projection_file(tmp_path)

    records = collect_symbol_graphics(path)

    assert [record.symbol for record in records] == ["sym-dup"] * 6
    assert sorted({record.document for record in records}) == [0, 4]
    assert [record.document for record in records if record.record in ("r-a", "r-b")] == [0, 4]
    # Same uuid, different primitive envelope ids: neither document was
    # collapsed into the other (a first/last-wins merge would lose one pair).
    assert {record.record for record in records} == {
        "r-a", "p-a", "p-dup", "p-mal", "r-b", "p-false",
    }


def test_page_and_footprint_primitives_are_not_symbol_graphics(tmp_path):
    path = _projection_file(tmp_path)

    record_ids = {record.record for record in collect_symbol_graphics(path)}

    assert "page-rect" not in record_ids
    assert "fp-poly" not in record_ids


def test_a_rect_keeps_both_source_corners_in_order(tmp_path):
    path = _projection_file(tmp_path)
    rect = next(record for record in collect_symbol_graphics(path)
                if record.record == "r-a")

    # dotX1/dotY1 then dotX2/dotY2, y negated once -- not sorted, not rebuilt
    # from the bbox.
    assert rect.kind == "rect"
    assert rect.points == ((10.0, -4.0), (-10.0, 4.0))
    assert rect.closed is None


def test_a_poly_keeps_every_source_point_and_its_closed_value(tmp_path):
    path = _projection_file(tmp_path)
    polys = {record.record: record for record in collect_symbol_graphics(path)
             if record.kind == "poly"}

    assert polys["p-a"].points == ((0.0, 0.0), (10.0, 0.0), (5.0, -10.0))
    assert polys["p-a"].closed is True
    assert polys["p-false"].points == ((1.0, -1.0), (2.0, -2.0))
    assert polys["p-false"].closed is False
    # An absent ``closed`` is absent, not ``False``.
    assert polys["p-mal"].closed is None


def test_malformed_coordinates_are_kept_verbatim(tmp_path):
    path = _projection_file(tmp_path)
    poly = next(record for record in collect_symbol_graphics(path)
                if record.record == "p-mal")

    assert poly.points == (("abc", "nope"), (3.5, 2.0))
    assert all(value != 0 for point in poly.points for value in point)


def test_duplicate_primitives_are_not_deduplicated(tmp_path):
    path = _projection_file(tmp_path)
    polys = [record for record in collect_symbol_graphics(path)
             if record.record in ("p-a", "p-dup")]

    assert [record.record for record in polys] == ["p-a", "p-dup"]
    assert polys[0].points == polys[1].points
    assert polys[0].document == polys[1].document == 0


def test_the_projection_is_frozen(tmp_path):
    path = _projection_file(tmp_path)
    record = collect_symbol_graphics(path)[0]

    with pytest.raises(dataclasses.FrozenInstanceError):
        record.kind = "changed"  # type: ignore[misc]


# --------------------------------------------------------------------------
# the old readings do not move
# --------------------------------------------------------------------------


def _legacy_lines() -> list[str]:
    return [
        _record({"type": "DOCHEAD"}, {"docType": "SYMBOL", "uuid": "sym-old"}),
        _record({"type": "META", "id": "META"}, {"title": "R", "docType": "SYMBOL"}),
        _record({"type": "RECT", "id": "old-rect"}, {
            "dotX1": -10, "dotY1": -4, "dotX2": 10, "dotY2": 4,
        }),
        _record({"type": "POLY", "id": "old-poly"}, {
            "points": _poly_points((0, 0), (0, 10)), "closed": False,
        }),
        _record({"type": "PIN", "id": "e1"},
                {"x": 0, "y": 0, "length": 10, "rotation": 0, "zIndex": 1}),
        _record({"type": "ATTR", "id": "num-1"},
                {"parentId": "e1", "key": "Pin Number", "value": "1"}),
        _record({"type": "ATTR", "id": "name-1"},
                {"parentId": "e1", "key": "Pin Name", "value": "A"}),
        _record({"type": "DOCHEAD"}, {"docType": "SCH_PAGE", "uuid": "page-1"}),
        _record({"type": "COMPONENT", "id": "comp-1"},
                {"partId": "inst-1", "x": 300, "y": 500, "rotation": 0}),
        _record({"type": "ATTR", "id": "d1"},
                {"parentId": "inst-1", "key": "Designator", "value": "U1"}),
        _record({"type": "ATTR", "id": "s1"},
                {"parentId": "inst-1", "key": "Symbol", "value": "sym-old"}),
        _record({"type": "ATTR", "id": "v1"},
                {"parentId": "inst-1", "key": "Value", "value": "10k"}),
    ]


def _old_reading(path: Path) -> tuple:
    model = build_schematic_model(path)
    components = {
        name: (component.uid, component.value,
               [(pin.number, pin.name, pin.net) for pin in component.pins])
        for name, component in sorted(model.components.items())
    }
    details = {
        uuid: (detail.title, detail.body, dict(detail.offsets),
               dict(detail.pin_names))
        for uuid, detail in sorted(collect_symbol_details(path).items())
    }
    return components, details


def test_the_symbol_bbox_and_the_model_read_as_before(tmp_path):
    path = _write(tmp_path / "legacy.esch2", _legacy_lines())

    before = _old_reading(path)
    assert collect_symbol_graphics(path)  # the new projection runs
    after = _old_reading(path)

    assert after == before
    components, details = before
    assert sorted(components) == ["U1"]
    assert components["U1"][0] == "sym-old"
    assert components["U1"][1] == "10k"
    assert sorted(details) == ["sym-old"]
    title, body, offsets, pin_names = details["sym-old"]
    assert title == "R"
    assert body == (-10.0, -10.0, 10.0, 4.0)
    assert offsets == {"1": (0.0, 0.0)}
    assert pin_names == {"1": "A"}
