"""709D: a placed component ``ATTR``'s own geometry reaches a read-only view.

The reference bundle's ``placedAttrs`` keeps every ATTR row a page draws —
``Designator``/``Name``/``Global Net Name`` and the page frame's text — with
``parent``/``key``/``value``/``x``/``y``/``rot``. Boardwise's ``_Instance.attrs``
keeps only the string value, so the same page reads as text with no place to put
it. This file pins the projection that recovers that half **without** touching
the model:

* ``parent`` is the ``COMPONENT`` **record id** — a container id (the common
  ``parentId`` of the value ATTRs, which ``NO_CONNECT`` also spells) is a
  different identifier and must not be read as one;
* ``page`` is part of the fact: the same record id on two pages yields two rows,
  each filed to its own page;
* only ``x is not None`` is placed — a missing anchor is skipped, a zero anchor
  is kept, and a malformed ``x``/``y`` survives verbatim (y negated once when
  it is a number);
* every key, source order and duplicates are kept (no ``(parent, key)`` dict);
* ``NET``/``NO_CONNECT``/pin rows never appear, even when they carry geometry;
* ``build_schematic_model`` and ``collect_symbol_details`` read exactly what
  they read before the projection exists.

Every page is synthesised in ``tmp_path`` — no fixture, no reference sample, no
real project. ``record_id != container_id`` throughout: that difference is the
whole test, because a reader that used the container would still find every
placed row by accident on a page where the two ids happen to agree.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

from boardwise.parsers.schematic import (
    PlacedAttribute,
    build_schematic_model,
    collect_placed_attributes,
    collect_symbol_details,
)

PAGE_1 = "page-1"
PAGE_2 = "page-2"
#: The ``COMPONENT`` record id a placed ATTR names. Deliberately **not** the
#: container id below: the file writes both, and only this one means "this
#: component drew that text".
RECORD = "c-u1"
#: The common ``parentId`` of the value attributes (and the stem a
#: ``NO_CONNECT`` parent is spelled in front of). A placed row that names this
#: instead of :data:`RECORD` belongs to no component record and is not placed.
CONTAINER = "inst-u1"
FRAME = "frame-1"

#: ``number -> PIN row's own id``: the eprj3 family files a pin's attributes by
#: the row id, not by ``e<zIndex>`` (the rows below carry zIndex 5/6, so their
#: V3 spelling would be ``e5``/``e6``).
PIN_IDS = {"1": "e7", "2": "e9"}
#: ``number -> (x, y)`` in the file's stored frame (y grows down).
PIN_POINTS = {"1": (0.0, 0.0), "2": (20.0, 10.0)}
PIN_NAMES = {"1": "A", "2": "K"}


def _record(envelope: dict, body: dict | None = None) -> str:
    head = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))
    return head + "|||" if body is None else (
        head + "||" + json.dumps(body, ensure_ascii=False, separators=(",", ":")) + "|"
    )


def _symbol_records() -> list[str]:
    """One SYMBOL document; its pin text rows carry geometry on purpose."""
    out = [
        _record({"type": "DOCHEAD"}, {"docType": "SYMBOL", "uuid": "sym-1"}),
        _record({"type": "META", "id": "META"},
                {"title": "R", "docType": "SYMBOL"}),
    ]
    for number in ("1", "2"):
        x, y = PIN_POINTS[number]
        pin_id = PIN_IDS[number]
        out.append(_record(
            {"type": "PIN", "id": pin_id},
            {"x": x, "y": y, "zIndex": 4 + int(number)},
        ))
        out.append(_record(
            {"type": "ATTR", "id": f"num-{number}"},
            {"parentId": pin_id, "key": "Pin Number", "value": number},
        ))
        # A drawn pin text row: it has x/y *and* a parentId, but that parent is
        # a PIN row, never a COMPONENT record id — it must not be collected.
        out.append(_record(
            {"type": "ATTR", "id": f"name-{number}"},
            {"parentId": pin_id, "key": "Pin Name", "value": PIN_NAMES[number],
             "x": 99.0, "y": 99.0, "rotation": 0},
        ))
    return out


def _page_one_lines() -> list[str]:
    out = [
        _record({"type": "DOCHEAD"}, {"docType": "SCH_PAGE", "uuid": PAGE_1}),
    ]
    out += _symbol_records()
    out.append(_record(
        {"type": "COMPONENT", "id": RECORD},
        {"partId": CONTAINER, "x": 300.0, "y": 500.0, "rotation": 0,
         "isMirror": False, "zIndex": 10},
    ))
    # The value attributes: parented to the container, no geometry — this is
    # what ``_Instance.attrs`` has always kept, and what sets ``container_id``.
    for ident, key, value in (
        ("d-u1", "Designator", "U1"),
        ("s-u1", "Symbol", "sym-1"),
        ("v-u1", "Value", "10k"),
    ):
        out.append(_record(
            {"type": "ATTR", "id": ident},
            {"parentId": CONTAINER, "key": key, "value": value},
        ))
    # The placed rows: every one names the COMPONENT record id, in source order,
    # duplicates included.
    out += [
        _record({"type": "ATTR", "id": "p-name"}, {
            "parentId": RECORD, "key": "Name", "value": "R1",
            "x": 310.0, "y": 520.0, "rotation": 0,
            "fontSize": 9, "align": "left", "valueVisible": True}),
        _record({"type": "ATTR", "id": "p-name-dup"}, {
            "parentId": RECORD, "key": "Name", "value": "R1 alt",
            "x": 311.0, "y": 521.0, "rotation": 90}),
        # An empty value and an absent rotation are facts of the row.
        _record({"type": "ATTR", "id": "p-empty"}, {
            "parentId": RECORD, "key": "Name", "value": "",
            "x": 312.0, "y": 522.0}),
        # Malformed coordinates stay verbatim, and a blank value stays blank.
        _record({"type": "ATTR", "id": "p-malformed"}, {
            "parentId": RECORD, "key": "Name", "value": "  ",
            "x": "abc", "y": "nope", "rotation": 0}),
        _record({"type": "ATTR", "id": "p-global"}, {
            "parentId": RECORD, "key": "Global Net Name", "value": "GND",
            "x": 330.0, "y": 540.0, "rotation": 90}),
        # Missing x: not placed, even though the parent and y are right.
        _record({"type": "ATTR", "id": "p-missing-x"}, {
            "parentId": RECORD, "key": "Name", "value": "no x",
            "y": 550.0}),
        # Container-parented geometry: the classic wrong key, and it *is* what
        # the neighbouring value attributes name.
        _record({"type": "ATTR", "id": "p-container"}, {
            "parentId": CONTAINER, "key": "Name", "value": "container",
            "x": 320.0, "y": 530.0}),
        # Wire label and no-connect: page-level, positioned, and never placed.
        _record({"type": "ATTR", "id": "p-net"}, {
            "parentId": "wire-group-1", "key": "NET", "value": "N1",
            "x": 5.0, "y": 6.0}),
        _record({"type": "ATTR", "id": "p-nc"}, {
            "parentId": f"{CONTAINER}-{PIN_IDS['2']}", "key": "NO_CONNECT",
            "value": "true", "x": 7.0, "y": 8.0}),
        # Names a component record that exists **only on page 2**: the page half
        # of the key is what drops it, not any property of the row itself.
        _record({"type": "ATTR", "id": "p-other-page"}, {
            "parentId": "frame-2", "key": "Name", "value": "cross page",
            "x": 11.0, "y": 21.0, "rotation": 0}),
        # The page frame's own text is a placed attribute too.
        _record({"type": "COMPONENT", "id": FRAME}, {
            "x": 0.0, "y": 0.0, "rotation": 0, "isMirror": False}),
        _record({"type": "ATTR", "id": "frame-title"}, {
            "parentId": FRAME, "key": "Title", "value": "Sheet",
            "x": 10.0, "y": 20.0, "rotation": 0}),
    ]
    return out


def _page_two_lines() -> list[str]:
    """A second page that places a component with the **same record id**.

    Two pages are two coordinate systems (040 §WI-1): the row below must be
    filed to ``page-2`` and the six from page 1 must not move.
    """
    out = [
        _record({"type": "DOCHEAD"}, {"docType": "SCH_PAGE", "uuid": PAGE_2}),
    ]
    out += _symbol_records()
    out.append(_record(
        {"type": "COMPONENT", "id": RECORD},
        {"partId": "inst-u2", "x": 600.0, "y": 700.0, "rotation": 0,
         "isMirror": False, "zIndex": 11},
    ))
    out.append(_record(
        {"type": "ATTR", "id": "d-u2"},
        {"parentId": "inst-u2", "key": "Designator", "value": "U2"},
    ))
    out.append(_record(
        {"type": "ATTR", "id": "s-u2"},
        {"parentId": "inst-u2", "key": "Symbol", "value": "sym-1"},
    ))
    out.append(_record(
        {"type": "ATTR", "id": "p-two"}, {
            "parentId": RECORD, "key": "Name", "value": "R2",
            "x": 400.0, "y": 600.0, "rotation": 180},
    ))
    # A page frame on this page only; page 1 names its id and must not match.
    out.append(_record(
        {"type": "COMPONENT", "id": "frame-2"},
        {"x": 0.0, "y": 0.0, "rotation": 0, "isMirror": False},
    ))
    return out


def _write_page(path: Path, lines: list[str]) -> Path:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _write_folder(root: Path) -> Path:
    """The eprj3 folder: the one container that carries two pages."""
    (root / "sch" / "Schematic1").mkdir(parents=True)
    (root / "proj.eprj3").write_text(json.dumps({
        "name": "proj",
        "profile": {"schematics": {}, "sheets": {}, "pcbs": {}},
    }), encoding="utf-8")
    _write_page(root / "sch" / "Schematic1" / "P1.esch2", _page_one_lines())
    _write_page(root / "sch" / "Schematic1" / "P2.esch2", _page_two_lines())
    return root


def _rows(records: list[PlacedAttribute]) -> list[tuple]:
    return [
        (r.page, r.parent, r.key, r.value, r.x, r.y, r.rotation,
         r.font_size, r.align, r.value_visible)
        for r in records
    ]


#: Page 1's placed rows, source order. The answer is literal on purpose: a
#: projection that reorders, deduplicates, drops the blank/duplicate row or
#: rebuilds a coordinate from the instance is a different list.
PAGE_ONE_ROWS = [
    (PAGE_1, RECORD, "Name", "R1", 310.0, -520.0, 0, 9, "left", True),
    (PAGE_1, RECORD, "Name", "R1 alt", 311.0, -521.0, 90, None, None, None),
    (PAGE_1, RECORD, "Name", "", 312.0, -522.0, None, None, None, None),
    (PAGE_1, RECORD, "Name", "  ", "abc", "nope", 0, None, None, None),
    (PAGE_1, RECORD, "Global Net Name", "GND", 330.0, -540.0, 90, None, None, None),
    (PAGE_1, FRAME, "Title", "Sheet", 10.0, -20.0, 0, None, None, None),
]


# --------------------------------------------------------------------------
# 1. the projection itself
# --------------------------------------------------------------------------


def test_a_placed_row_keeps_its_record_parent_page_and_geometry(tmp_path):
    page = _write_page(tmp_path / "P1.esch2", _page_one_lines())

    records = collect_placed_attributes(page)

    assert all(isinstance(record, PlacedAttribute) for record in records)
    assert _rows(records) == PAGE_ONE_ROWS
    # The record id is not the container id, so the assertion above is only
    # reachable by the right key; this states the difference explicitly.
    assert RECORD != CONTAINER
    assert {record.parent for record in records} == {RECORD, FRAME}


def test_the_result_is_a_frozen_record_not_a_mutable_bag(tmp_path):
    page = _write_page(tmp_path / "P1.esch2", _page_one_lines())
    record = collect_placed_attributes(page)[0]

    with pytest.raises(dataclasses.FrozenInstanceError):
        record.value = "changed"  # type: ignore[misc]


def test_duplicates_keep_their_source_order_and_are_not_merged(tmp_path):
    page = _write_page(tmp_path / "P1.esch2", _page_one_lines())

    names = [record.value for record in collect_placed_attributes(page)
             if record.key == "Name"]

    # Three rows under one ``(parent, key)``, in stream order, with the blank
    # and the malformed row still present.
    assert names == ["R1", "R1 alt", "", "  "]


def test_only_an_anchor_counts_as_placed(tmp_path):
    page = _write_page(tmp_path / "P1.esch2", _page_one_lines())
    rows = _rows(collect_placed_attributes(page))

    assert ("no x" not in [row[3] for row in rows])
    # A missing x is not a zero: nothing here is filed at x=0.
    assert all(row[4] != 0 for row in rows)


# --------------------------------------------------------------------------
# 2. the negatives: wrong parent is not "close enough"
# --------------------------------------------------------------------------


def test_container_parented_geometry_is_not_a_placed_component_row(tmp_path):
    page = _write_page(tmp_path / "P1.esch2", _page_one_lines())

    values = [record.value for record in collect_placed_attributes(page)]

    # The row is right next to the component and carries x/y, but it names the
    # container — the id ``NO_CONNECT`` also builds on.
    assert "container" not in values


def test_pin_no_connect_and_wire_rows_never_mix_in(tmp_path):
    page = _write_page(tmp_path / "P1.esch2", _page_one_lines())

    keys = [record.key for record in collect_placed_attributes(page)]

    assert "Pin Name" not in keys  # pin text rows carry x/y too
    assert "NO_CONNECT" not in keys
    assert "NET" not in keys


# --------------------------------------------------------------------------
# 3. the page is part of the fact
# --------------------------------------------------------------------------


def test_the_same_record_id_on_two_pages_stays_two_rows(tmp_path):
    root = _write_folder(tmp_path / "proj")

    records = collect_placed_attributes(root)

    assert [record.page for record in records] == [
        PAGE_1, PAGE_1, PAGE_1, PAGE_1, PAGE_1, PAGE_1, PAGE_2]
    assert _rows(records)[:6] == PAGE_ONE_ROWS
    # Same component record id, same key — the second page's own value and its
    # own y sign, not page 1's.
    assert _rows(records)[6] == (
        PAGE_2, RECORD, "Name", "R2", 400.0, -600.0, 180, None, None, None)
    assert [record.page for record in records
            if record.value in ("R1", "R2")] == [PAGE_1, PAGE_2]
    assert "cross page" not in [record.value for record in records]


def test_a_folder_page_is_read_the_same_as_the_same_page_saved_alone(tmp_path):
    standalone = _write_page(tmp_path / "P1.esch2", _page_one_lines())
    root = _write_folder(tmp_path / "proj")

    from_folder = [row for row in _rows(collect_placed_attributes(root))
                   if row[0] == PAGE_1]

    assert from_folder == _rows(collect_placed_attributes(standalone)) == PAGE_ONE_ROWS


# --------------------------------------------------------------------------
# 4. the old readings do not move
# --------------------------------------------------------------------------


def _old_reading(path: Path) -> tuple:
    """What the two existing consumers answered, as one comparable value."""
    model = build_schematic_model(path)
    components = {
        name: (component.uid, component.value,
               [(pin.number, pin.name, pin.net) for pin in component.pins])
        for name, component in sorted(model.components.items())
    }
    nets = sorted((name, tuple(sorted(net.pins))) for name, net in model.nets.items())
    details = {
        uuid: (detail.title, dict(detail.offsets), dict(detail.pin_names),
               dict(detail.pin_types))
        for uuid, detail in sorted(collect_symbol_details(path).items())
    }
    return components, nets, details


def test_the_model_and_the_symbol_details_read_as_before(tmp_path):
    root = _write_folder(tmp_path / "proj")

    before = _old_reading(root)
    assert collect_placed_attributes(root)  # the new projection runs
    after = _old_reading(root)

    assert after == before
    components, nets, details = before
    assert sorted(components) == ["U1", "U2"]
    # The value attributes are still the only thing a component carries, and
    # the no-connect pin is still the no-connect pin (the placed rows add no
    # ``Value``/``Designator`` of their own).
    assert components["U1"][0] == "sym-1"
    assert components["U1"][1] == "10k"
    assert components["U1"][2][0][:2] == ("1", "A")
    assert components["U1"][2][1] == ("2", "K", None)
    assert components["U1"][2][0][2] is not None
    assert sorted(details) == ["sym-1"]
    assert details["sym-1"][0] == "R"
    assert details["sym-1"][2] == PIN_NAMES
    assert details["sym-1"][1] == {
        number: (PIN_POINTS[number][0], -PIN_POINTS[number][1])
        for number in PIN_IDS
    }
    assert nets  # the pins without a label still fall back to a net
