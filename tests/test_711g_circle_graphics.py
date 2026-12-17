"""711G: a SYMBOL document's CIRCLE primitive survives as itself.

709E projected ``RECT``/``POLY`` but the reader still folded a ``CIRCLE`` into
``SymbolDetail.body``'s union box, so a circle's centre and radius had no
per-primitive read-only projection. This file pins the CIRCLE half:

* a ``CIRCLE`` row is ``kind="circle"`` with exactly one point, its source
  centre: x normalised, y negated exactly once through the same one negation
  every other coordinate uses;
* ``radius`` is the source length verbatim — never negated, never repaired; a
  malformed centre or radius stays exactly as written, and a missing radius is
  ``None`` rather than a guessed number;
* only a record under a ``DOCHEAD`` whose ``docType`` is exactly ``SYMBOL`` is
  projected: a page's own circle and a footprint's circle are other documents;
* a repeated ``CIRCLE`` row and the same SYMBOL uuid twice stay separate rows
  and separate documents, in source order;
* ``radius`` defaults to ``None``, so the old ``RECT``/``POLY`` construction and
  readings do not move, and ``SymbolDetail.body`` (the union box) is unchanged.

There is no CIRCLE sample in demo01, so every record here is synthesised in
``tmp_path`` — no fixture and no real project, and this claims no native
rendering.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

from boardwise.parsers.schematic import (
    SymbolGraphic,
    collect_symbol_details,
    collect_symbol_graphics,
)


def _record(envelope: dict, body: dict | None = None) -> str:
    head = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))
    return head + "|||" if body is None else (
        head + "||" + json.dumps(body, ensure_ascii=False, separators=(",", ":")) + "|"
    )


def _write(path: Path, lines: list[str]) -> Path:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _circle_lines() -> list[str]:
    """Two SYMBOL documents with the same uuid, plus other documents' circles."""
    circle = {"partId": "pid-a", "centerX": 30, "centerY": -60, "radius": 1.5}
    return [
        _record({"type": "DOCHEAD"}, {"docType": "SYMBOL", "uuid": "sym-dup"}),
        _record({"type": "META", "id": "META"}, {"title": "DUP", "docType": "SYMBOL"}),
        _record({"type": "RECT", "id": "r-a"}, {
            "partId": "pid-a", "dotX1": 10, "dotY1": 4,
            "dotX2": -10, "dotY2": -4,
        }),
        # A plain circle: x stays, y is negated once, radius is a length.
        _record({"type": "CIRCLE", "id": "c-a"}, dict(circle)),
        # Byte-for-byte the same primitive: source order keeps both rows.
        _record({"type": "CIRCLE", "id": "c-dup"}, dict(circle)),
        # Numeric spellings are normalised the same way as every coordinate.
        _record({"type": "CIRCLE", "id": "c-str"}, {
            "partId": "pid-a", "centerX": "-12.5", "centerY": "7", "radius": 2,
        }),
        # Malformed centre and radius: kept verbatim, never turned into 0.
        _record({"type": "CIRCLE", "id": "c-mal"}, {
            "partId": "pid-a", "centerX": "abc", "centerY": "nope", "radius": "big",
        }),
        # A missing radius stays absent (``None``), not guessed.
        _record({"type": "CIRCLE", "id": "c-norad"}, {
            "partId": "pid-a", "centerX": 0, "centerY": 0,
        }),
        # A DEVICE head between the two SYMBOL documents still occupies an
        # ordinal, so the second symbol document is not 1.
        _record({"type": "DOCHEAD"}, {"docType": "DEVICE", "uuid": "dev-1"}),
        _record({"type": "META", "id": "META"}, {"title": "R", "docType": "DEVICE"}),
        # FOOTPRINT: a circle that looks like a symbol primitive, but its
        # document is not a SYMBOL document.
        _record({"type": "DOCHEAD"}, {"docType": "FOOTPRINT", "uuid": "fp-1"}),
        _record({"type": "CIRCLE", "id": "fp-circle"}, {
            "centerX": 1, "centerY": 2, "radius": 3,
        }),
        # Page-level geometry is a page document, not a symbol.
        _record({"type": "DOCHEAD"}, {"docType": "SCH_PAGE", "uuid": "page-1"}),
        _record({"type": "CIRCLE", "id": "page-circle"}, {
            "centerX": 4, "centerY": 5, "radius": 6,
        }),
        # The same SYMBOL uuid again: a second document, not a continuation.
        _record({"type": "DOCHEAD"}, {"docType": "SYMBOL", "uuid": "sym-dup"}),
        _record({"type": "META", "id": "META"}, {"title": "DUP2", "docType": "SYMBOL"}),
        _record({"type": "CIRCLE", "id": "c-b"}, {
            "partId": "pid-b", "centerX": -100, "centerY": -50, "radius": 7,
        }),
    ]


def _rows(records: list[SymbolGraphic]) -> list[tuple]:
    return [
        (record.symbol, record.document, record.record, record.kind,
         record.points, record.closed, record.radius)
        for record in records
    ]


#: The projection's complete answer, source order. Literal on purpose: a
#: reader that negates the centre twice (or not at all), negates the radius,
#: repairs a malformed value to 0, deduplicates the repeated circle, folds the
#: two same-uuid documents, or sweeps in a page/footprint circle is a
#: different list.
GRAPHICS = [
    ("sym-dup", 0, "r-a", "rect", ((10.0, -4.0), (-10.0, 4.0)), None, None),
    ("sym-dup", 0, "c-a", "circle", ((30.0, 60.0),), None, 1.5),
    ("sym-dup", 0, "c-dup", "circle", ((30.0, 60.0),), None, 1.5),
    ("sym-dup", 0, "c-str", "circle", ((-12.5, -7.0),), None, 2),
    ("sym-dup", 0, "c-mal", "circle", (("abc", "nope"),), None, "big"),
    ("sym-dup", 0, "c-norad", "circle", ((0.0, 0.0),), None, None),
    ("sym-dup", 4, "c-b", "circle", ((-100.0, 50.0),), None, 7),
]


def test_the_circle_projection_keeps_source_order_centre_and_radius(tmp_path):
    path = _write(tmp_path / "P1.esch2", _circle_lines())

    records = collect_symbol_graphics(path)

    assert all(isinstance(record, SymbolGraphic) for record in records)
    assert _rows(records) == GRAPHICS


def test_a_circle_keeps_one_centre_point_and_the_source_radius(tmp_path):
    path = _write(tmp_path / "P1.esch2", _circle_lines())
    circle = next(record for record in collect_symbol_graphics(path)
                  if record.record == "c-a")

    assert circle.kind == "circle"
    # Exactly one point: the centre, x normalised, y negated once.
    assert circle.points == ((30.0, 60.0),)
    assert circle.radius == 1.5
    assert circle.closed is None


def test_a_malformed_circle_is_kept_verbatim(tmp_path):
    path = _write(tmp_path / "P1.esch2", _circle_lines())
    rows = {record.record: record for record in collect_symbol_graphics(path)
            if record.kind == "circle"}

    # x is not negated and y is not negated into a number it never was; the
    # radius is not repaired and not negated.
    assert rows["c-mal"].points == (("abc", "nope"),)
    assert rows["c-mal"].radius == "big"
    assert all(value != 0 for point in rows["c-mal"].points for value in point)
    assert rows["c-mal"].radius != 0
    # An absent radius is absent, not filled with a guess.
    assert rows["c-norad"].radius is None
    assert rows["c-norad"].points == ((0.0, 0.0),)


def test_the_same_symbol_uuid_stays_two_documents(tmp_path):
    path = _write(tmp_path / "P1.esch2", _circle_lines())
    records = collect_symbol_graphics(path)

    assert [record.symbol for record in records] == ["sym-dup"] * len(GRAPHICS)
    assert sorted({record.document for record in records}) == [0, 4]
    assert [record.document for record in records
            if record.record in ("c-a", "c-b")] == [0, 4]


def test_page_and_footprint_circles_are_not_symbol_graphics(tmp_path):
    path = _write(tmp_path / "P1.esch2", _circle_lines())
    record_ids = {record.record for record in collect_symbol_graphics(path)}

    assert "page-circle" not in record_ids
    assert "fp-circle" not in record_ids


def test_a_duplicate_circle_is_not_deduplicated(tmp_path):
    path = _write(tmp_path / "P1.esch2", _circle_lines())
    circles = [record for record in collect_symbol_graphics(path)
               if record.record in ("c-a", "c-dup")]

    assert [record.record for record in circles] == ["c-a", "c-dup"]
    assert circles[0].points == circles[1].points
    assert circles[0].radius == circles[1].radius
    assert circles[0].document == circles[1].document == 0


def test_the_circle_projection_is_frozen(tmp_path):
    path = _write(tmp_path / "P1.esch2", _circle_lines())
    record = next(record for record in collect_symbol_graphics(path)
                  if record.kind == "circle")

    with pytest.raises(dataclasses.FrozenInstanceError):
        record.radius = 0  # type: ignore[misc]


def test_the_old_construction_still_defaults_radius_to_none():
    # The pre-711G construction, positionally and by keyword: adding the field
    # last with a default keeps both call shapes working.
    old = SymbolGraphic("s", 0, "r", "rect", ((0.0, 0.0),))
    keyword = SymbolGraphic(
        symbol="s", document=0, record="p", kind="poly",
        points=((0.0, 0.0),), closed=True,
    )

    assert old.radius is None and old.closed is None
    assert keyword.radius is None and keyword.closed is True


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
            "points": [{"x": 0, "y": 0}, {"x": 0, "y": 10}], "closed": False,
        }),
        # The circle still contributes to the union box exactly as before; only
        # the per-primitive projection is new.
        _record({"type": "CIRCLE", "id": "old-circle"}, {
            "partId": "pid-a", "centerX": 30, "centerY": -60, "radius": 1.5,
        }),
        # One SCH_PAGE head makes this a readable standalone ``.esch2`` page
        # container (the same container 709E's legacy test rides in); it
        # contributes no SYMBOL primitive.
        _record({"type": "DOCHEAD"}, {"docType": "SCH_PAGE", "uuid": "page-1"}),
        _record({"type": "META", "id": "META"}, {"title": "P", "docType": "SCH_PAGE"}),
    ]


def test_the_symbol_body_and_old_rect_poly_read_as_before(tmp_path):
    path = _write(tmp_path / "legacy.esch2", _legacy_lines())

    before = collect_symbol_details(path)
    records = collect_symbol_graphics(path)
    after = collect_symbol_details(path)

    assert after == before
    # RECT/POLY keep exactly what 709E pinned, and gain no radius.
    rect = next(record for record in records if record.record == "old-rect")
    poly = next(record for record in records if record.record == "old-poly")
    assert (rect.kind, rect.points, rect.closed, rect.radius) == (
        "rect", ((-10.0, 4.0), (10.0, -4.0)), None, None,
    )
    assert (poly.kind, poly.points, poly.closed, poly.radius) == (
        "poly", ((0.0, 0.0), (0.0, -10.0)), False, None,
    )
    # The union box is still the RECT/POLY/CIRCLE union, in canvas space.
    detail = before["sym-old"]
    assert detail.body == (-10.0, -10.0, 31.5, 61.5)
