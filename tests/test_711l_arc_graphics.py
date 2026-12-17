"""711L: a SYMBOL document's ARC primitive survives as itself.

709E/711G projected ``RECT``/``POLY``/``CIRCLE`` but the reader folded an
``ARC`` into nothing: its source anchors had no per-primitive read-only
projection, so an inductor drawn as four arcs in ``CKCS4030-4.7UH_M.json`` could
not be checked against the source. This file pins the ARC half:

* an ``ARC`` row is ``kind="arc"`` with exactly the three source anchors in
  order — ``start``, ``refer``, ``end`` — x normalised and y negated exactly
  once through the same one negation every other coordinate uses;
* ``refer`` is the arc's own middle anchor, **not** a centre: no radius is
  inferred, invented or copied from it, so ``radius`` and ``closed`` stay
  ``None`` exactly as a ``RECT``/``POLY`` row's do;
* a malformed anchor stays exactly as written (never repaired to ``0``), and a
  missing anchor stays ``None``;
* only a record under a ``DOCHEAD`` whose ``docType`` is exactly ``SYMBOL`` is
  projected: a page's own arc and a footprint's arc are other documents;
* a repeated ``ARC`` row and the same SYMBOL uuid twice stay separate rows and
  separate documents, in source order;
* ``SymbolDetail.body`` is still the RECT/POLY/CIRCLE union only, so adding an
  ARC to a document does not move its bbox, and the old construction of
  :class:`SymbolGraphic` still defaults ``radius``/``closed`` to ``None``.

The 4 real arcs are read from the reference bundle's
``CKCS4030-4.7UH_M.json`` when it is installed (``BOARDWISE_REFERENCE_BUNDLE``
overrides the location, the same env var :mod:`tests.test_711k_unique_id`
reads); every other stream here is synthesised in ``tmp_path``, with no fixture
and no real project.
"""

from __future__ import annotations

import dataclasses
import json
import os
from pathlib import Path

import pytest

from boardwise.parsers.elibz import load_symbol_json
from boardwise.parsers.schematic import (
    SymbolGraphic,
    collect_symbol_details,
    collect_symbol_graphics,
)

BUNDLE = Path(
    os.environ.get("BOARDWISE_REFERENCE_BUNDLE", r"D:\dsh\easyedatool-re-bundle")
)
REAL_SYMBOL = (
    BUNDLE / "client-docs" / "examples" / "lib" / "symbols" / "CKCS4030-4.7UH_M.json"
)

needs_reference = pytest.mark.skipif(
    not REAL_SYMBOL.exists(),
    reason="the reference bundle (module ④) is not installed on this machine",
)


def _record(envelope: dict, body: dict | None = None) -> str:
    head = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))
    return head + "|||" if body is None else (
        head + "||" + json.dumps(body, ensure_ascii=False, separators=(",", ":")) + "|"
    )


def _write(path: Path, lines: list[str]) -> Path:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _arc_rows(*, with_arcs: bool = True) -> list[str]:
    """One SYMBOL (twice, same uuid) with arcs, plus other documents' arcs."""
    plain = {
        "partId": "pid-a",
        "startX": -10,
        "startY": -1,
        "referX": 0,
        "referY": -5,
        "endX": 10,
        "endY": -1,
    }
    lines = [
        _record({"type": "DOCHEAD"}, {"docType": "SYMBOL", "uuid": "sym-dup"}),
        _record({"type": "META", "id": "META"}, {"title": "DUP", "docType": "SYMBOL"}),
        _record({"type": "RECT", "id": "r-a"}, {
            "partId": "pid-a", "dotX1": -20, "dotY1": -10,
            "dotX2": 20, "dotY2": 10,
        }),
    ]
    if with_arcs:
        lines += [
            # A plain arc: the three anchors in order, y negated once.
            _record({"type": "ARC", "id": "a-a"}, dict(plain)),
            # Byte-for-byte the same primitive: source order keeps both rows.
            _record({"type": "ARC", "id": "a-dup"}, dict(plain)),
            # Numeric spellings are normalised like every other coordinate.
            _record({"type": "ARC", "id": "a-str"}, {
                "partId": "pid-a", "startX": "-12.5", "startY": "7",
                "referX": "3", "referY": "-2", "endX": 0, "endY": 0,
            }),
            # Malformed anchors: kept verbatim, never turned into 0.
            _record({"type": "ARC", "id": "a-mal"}, {
                "partId": "pid-a", "startX": "abc", "startY": "nope",
                "referX": None, "referY": None,
            }),
        ]
    lines += [
        # A DEVICE head between the two SYMBOL documents still occupies an
        # ordinal, so the second symbol document is not 1.
        _record({"type": "DOCHEAD"}, {"docType": "DEVICE", "uuid": "dev-1"}),
        _record({"type": "META", "id": "META"}, {"title": "R", "docType": "DEVICE"}),
        # FOOTPRINT: an arc that looks like a symbol primitive, but its
        # document is not a SYMBOL document.
        _record({"type": "DOCHEAD"}, {"docType": "FOOTPRINT", "uuid": "fp-1"}),
        _record({"type": "ARC", "id": "fp-arc"}, {
            "startX": 1, "startY": 2, "referX": 3,
            "referY": 4, "endX": 5, "endY": 6,
        }),
        # Page-level geometry is a page document, not a symbol.
        _record({"type": "DOCHEAD"}, {"docType": "SCH_PAGE", "uuid": "page-1"}),
        _record({"type": "ARC", "id": "page-arc"}, {
            "startX": 4, "startY": 5, "referX": 6,
            "referY": 7, "endX": 8, "endY": 9,
        }),
        # The same SYMBOL uuid again: a second document, not a continuation.
        _record({"type": "DOCHEAD"}, {"docType": "SYMBOL", "uuid": "sym-dup"}),
        _record({"type": "META", "id": "META"}, {"title": "DUP2", "docType": "SYMBOL"}),
        _record({"type": "ARC", "id": "a-b"}, {
            "partId": "pid-b", "startX": 100, "startY": 50,
            "referX": 0, "referY": 0, "endX": -100, "endY": -50,
        }),
    ]
    return lines


def _rows(records: list[SymbolGraphic]) -> list[tuple]:
    return [
        (record.symbol, record.document, record.record, record.kind,
         record.points, record.closed, record.radius)
        for record in records
    ]


#: The projection's complete answer, source order. Literal on purpose: a reader
#: that drops the ARC, negates any anchor's y twice (or not at all), negates x,
#: invents a radius from ``refer``, repairs a malformed value to 0, deduplicates
#: the repeated arc, folds the two same-uuid documents, or sweeps in a
#: page/footprint arc is a different list.
GRAPHICS = [
    ("sym-dup", 0, "r-a", "rect", ((-20.0, 10.0), (20.0, -10.0)), None, None),
    ("sym-dup", 0, "a-a", "arc",
     ((-10.0, 1.0), (0.0, 5.0), (10.0, 1.0)), None, None),
    ("sym-dup", 0, "a-dup", "arc",
     ((-10.0, 1.0), (0.0, 5.0), (10.0, 1.0)), None, None),
    ("sym-dup", 0, "a-str", "arc",
     ((-12.5, -7.0), (3.0, 2.0), (0.0, 0.0)), None, None),
    ("sym-dup", 0, "a-mal", "arc",
     (("abc", "nope"), (None, None), (None, None)), None, None),
    ("sym-dup", 4, "a-b", "arc",
     ((100.0, -50.0), (0.0, 0.0), (-100.0, 50.0)), None, None),
]


def test_the_arc_projection_keeps_source_order_three_anchors_and_no_radius(tmp_path):
    path = _write(tmp_path / "P1.esch2", _arc_rows())

    records = collect_symbol_graphics(path)

    assert all(isinstance(record, SymbolGraphic) for record in records)
    assert _rows(records) == GRAPHICS
    assert [record.kind for record in records if record.record.startswith("a-")] == [
        "arc", "arc", "arc", "arc", "arc",
    ]


def test_an_arc_keeps_three_anchors_and_treats_refer_as_an_anchor(tmp_path):
    path = _write(tmp_path / "P1.esch2", _arc_rows())
    arc = next(record for record in collect_symbol_graphics(path)
               if record.record == "a-a")

    assert arc.kind == "arc"
    # Exactly three source anchors, in source order: start, refer, end.
    assert arc.points == ((-10.0, 1.0), (0.0, 5.0), (10.0, 1.0))
    # ``refer`` is not a centre: no radius exists, so none is derived from it.
    assert arc.radius is None
    assert arc.closed is None


def test_a_malformed_arc_is_kept_verbatim(tmp_path):
    path = _write(tmp_path / "P1.esch2", _arc_rows())
    malformed = next(record for record in collect_symbol_graphics(path)
                     if record.record == "a-mal")

    assert malformed.points == (("abc", "nope"), (None, None), (None, None))
    assert all(value != 0 for point in malformed.points for value in point)
    assert malformed.radius is None


def test_the_same_symbol_uuid_stays_two_documents(tmp_path):
    path = _write(tmp_path / "P1.esch2", _arc_rows())
    arcs = [record for record in collect_symbol_graphics(path)
            if record.kind == "arc"]

    assert sorted({record.document for record in arcs}) == [0, 4]
    assert [record.document for record in arcs if record.record == "a-b"] == [4]


def test_page_and_footprint_arcs_are_not_symbol_graphics(tmp_path):
    path = _write(tmp_path / "P1.esch2", _arc_rows())
    record_ids = {record.record for record in collect_symbol_graphics(path)}

    assert "page-arc" not in record_ids
    assert "fp-arc" not in record_ids


def test_a_duplicate_arc_is_not_deduplicated(tmp_path):
    path = _write(tmp_path / "P1.esch2", _arc_rows())
    arcs = [record for record in collect_symbol_graphics(path)
            if record.record in ("a-a", "a-dup")]

    assert [record.record for record in arcs] == ["a-a", "a-dup"]
    assert arcs[0].points == arcs[1].points
    assert arcs[0].document == arcs[1].document == 0


def test_the_arc_projection_is_frozen(tmp_path):
    path = _write(tmp_path / "P1.esch2", _arc_rows())
    record = next(record for record in collect_symbol_graphics(path)
                  if record.kind == "arc")

    with pytest.raises(dataclasses.FrozenInstanceError):
        record.radius = 0  # type: ignore[misc]


def test_the_old_construction_still_defaults_radius_and_closed_to_none():
    old = SymbolGraphic("s", 0, "r", "rect", ((0.0, 0.0),))
    arc = SymbolGraphic(
        symbol="s", document=0, record="a", kind="arc",
        points=((0.0, 0.0), (1.0, 1.0), (2.0, 0.0)),
    )

    assert old.radius is None and old.closed is None
    assert arc.radius is None and arc.closed is None


# --------------------------------------------------------------------------
# SymbolDetail.body is still the RECT/POLY/CIRCLE union: an ARC never joins it
# --------------------------------------------------------------------------


def test_an_arc_does_not_move_the_symbol_body(tmp_path):
    with_arcs = _write(tmp_path / "with.esch2", _arc_rows(with_arcs=True))
    without = _write(tmp_path / "without.esch2", _arc_rows(with_arcs=False))

    before = {uuid: detail.body for uuid, detail in collect_symbol_details(without).items()}
    after = {uuid: detail.body for uuid, detail in collect_symbol_details(with_arcs).items()}

    # The arcs' anchors reach (-12.5, …) and out to (100, -50); the body is
    # still the RECT union alone, because ARC was never part of that merge.
    assert before == after
    assert after["sym-dup"] == (-20.0, -10.0, 20.0, 10.0)


# --------------------------------------------------------------------------
# the real CKCS4030-4.7UH_M symbol: four arcs, three anchors each, source order
# --------------------------------------------------------------------------


def _source_arcs(path: Path) -> list[tuple[str, tuple[tuple, ...]]]:
    """The JSON's own ARC rows, read with ``json`` only (no second parser)."""
    envelope = json.loads(path.read_text(encoding="utf-8"))
    arcs: list[tuple[str, tuple[tuple, ...]]] = []
    for line in envelope["symbolDoc"]:
        head_text, body_text = line.split("||", 1)
        head = json.loads(head_text)
        if head.get("type") != "ARC":
            continue
        body = json.loads(
            body_text[:-1] if body_text.endswith("|") else body_text
        )
        points = tuple(
            (body[f"{anchor}X"], -body[f"{anchor}Y"])
            for anchor in ("start", "refer", "end")
        )
        arcs.append((str(head.get("id")), points))
    return arcs


@needs_reference
def test_the_real_ckcs4030_symbol_projects_its_four_arcs_from_source():
    source_arcs = _source_arcs(REAL_SYMBOL)

    json_symbol = load_symbol_json(REAL_SYMBOL)
    arcs = [record for record in json_symbol.graphics if record.kind == "arc"]

    # The source really does carry four ARC rows; without this the "four arcs"
    # below could pass on an empty projection.
    assert len(source_arcs) == 4
    assert [(record.record, record.points) for record in arcs] == source_arcs
    assert len(arcs) == 4
    assert {record.symbol for record in arcs} == {json_symbol.symbol_uuid}
    assert {record.document for record in arcs} == {0}
    assert all(record.radius is None and record.closed is None for record in arcs)
    assert {record.kind for record in json_symbol.graphics} == {"arc"}
