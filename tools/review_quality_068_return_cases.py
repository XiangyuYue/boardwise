"""068Q2a return-path cases: eight ``.epro2`` samples, five derived natively.

Q1b left one question open: ``pour`` and ``missing`` are both ``NOT_PROVEN``
because ``pcb net-path`` walks pads, straight tracks and vias only.  Q2a asks
whether pour copper participates in the *return path* judgement, and for that
it needs deterministic, falsifiable native inputs whose copper really exists
in the file — not a report that says so.

The first three cases are the Q1b originals, written by the **original**
generator (:func:`tools.review_quality_068_pcb.write_pcb_cases`), byte for
byte: ``trace`` (bridge + pour), ``pour`` (pour only), ``missing`` (neither).
The remaining five are derived from the native ``pour`` archive by rewriting
only the stated record in its ``board.epru`` member, so every one of them is
one stated variable away from that same board:

==================  ==========================================================
case                the one variable against ``pour``
==================  ==========================================================
``region_only``     the ``POURED`` result is deleted; the ``POUR`` region stays
``short``           the result is shortened to cover **J1 only**, not J2
``split``           one result, two disjoint filled islands, one end each
``other_layer``     the ``POUR`` region's ``layerId`` moves to the bottom layer
``extra_island``    the original copper, plus a same-net isolated island
==================  ==========================================================

Everything else — the archive members, the board document, both placements,
both pad nets, the region on ``pour`` — is byte-identical to the native
``pour`` archive, which is what makes a line-level diff a usable control.

The derived archives are written by copying each native member's
``ZipInfo`` fields (fixed 2020-01-01 timestamp, stored entries, member order)
back out, so ``write_return_cases`` into two directories yields identical
bytes and the same SHA-256, and re-writing an unedited member reproduces the
original archive exactly.

Geometry, in board mils (the ``POURED`` member stores 1:10 local coordinates;
the results below are the board figures after that documented factor):

* pad centres: J1 at x=0, J2 at x=300, y=0; each land is 60 × 60;
* original result: x −50…350, y −50…50 — covers both pad centres;
* ``short``: x −50…50 — covers J1, stops 220 mil short of J2's land;
* ``split``: x −50…50 and x 250…350 — one island per end, 200 mil apart;
* ``extra_island``: the original copper plus x 450…550, 100 mil clear of it.

Nothing here reads a real project, the network or the editor; these are
unsigned development controls.
"""

from __future__ import annotations

import json
import zipfile
from collections.abc import Callable
from pathlib import Path

from tools.review_quality_068_pcb import write_pcb_cases

__all__ = ["CASE_NAMES", "write_return_cases"]

#: The eight controls, in the fixed order the batch walks them.
CASE_NAMES: tuple[str, ...] = (
    "trace",
    "pour",
    "missing",
    "region_only",
    "short",
    "split",
    "other_layer",
    "extra_island",
)

#: The three Q1b cases the original generator owns.
_ORIGINAL_CASES: tuple[str, ...] = ("trace", "pour", "missing")

_BOARD_MEMBER = "board.epru"
_NET = "GND"
_TOP_LAYER = 1
_BOTTOM_LAYER = 2

#: A flat ``[x, y, "L", ...]`` pour path, in the stored 1:10 units.
def _rectangle_path(x0: float, x1: float, y0: float = -5.0, y1: float = 5.0) -> list:
    return [x0, y0, "L", x1, y0, "L", x1, y1, "L", x0, y1, "L", x0, y0]


#: ``short``: board x −50…50, y −50…50 — one end only (J1 at x=0).
_SHORT_PATH = _rectangle_path(-5.0, 5.0)
#: ``split`` left island: board x −50…50 (covers J1).
_SPLIT_LEFT = _rectangle_path(-5.0, 5.0)
#: ``split`` right island: board x 250…350 (covers J2 at x=300).
_SPLIT_RIGHT = _rectangle_path(25.0, 35.0)
#: ``extra_island`` result: board x 450…550, clear of both pads and of the
#: original copper (which ends at x=350).
_ISLAND_PATH = _rectangle_path(45.0, 55.0)
#: The island's own region: board x 440…560, y −60…60 (``R`` height runs −y).
_ISLAND_REGION = ["R", 440.0, 60.0, 120.0, 120.0, 0, 0]


def _json(value: object) -> str:
    """Canonical JSON, matching the original generator's record encoding."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _record(envelope: dict, body: dict | None) -> str:
    """One ``.epru`` line, exactly as the original writer spells it."""
    payload = "" if body is None else _json(body)
    return f"{_json(envelope)}||{payload}|"


def _parse_rows(text: str) -> list[tuple[dict, dict | None]]:
    """Decode a whole ``.epru`` stream into ``(envelope, body)`` rows."""
    rows: list[tuple[dict, dict | None]] = []
    for line in text.splitlines():
        if not line:
            continue
        head, separator, body_text = line.partition("||")
        assert separator, f"not an .epru record: {line!r}"
        assert body_text.endswith("|"), f"record does not end with '|': {line!r}"
        body_json = body_text[:-1]
        rows.append((json.loads(head), json.loads(body_json) if body_json else None))
    return rows


def _render_rows(rows: list[tuple[dict, dict | None]]) -> str:
    """Re-encode rows; canonical JSON means untouched rows keep their bytes."""
    return "\n".join(_record(envelope, body) for envelope, body in rows) + "\n"


def _find_row(rows: list[tuple[dict, dict | None]], record_type: str,
              record_id: str | None = None) -> int:
    hits = [
        index
        for index, (envelope, _body) in enumerate(rows)
        if envelope.get("type") == record_type
        and (record_id is None or envelope.get("id") == record_id)
    ]
    assert len(hits) == 1, (record_type, record_id, hits)
    return hits[0]


def _pour_fill(rows: list[tuple[dict, dict | None]]) -> dict:
    """The single native ``POURED`` row's body (the one all edits keep)."""
    index = _find_row(rows, "POURED")
    body = rows[index][1]
    assert isinstance(body, dict), body
    return body


def _fill_entry(path: list) -> dict:
    return {"fill": True, "strokeWidth": 0, "path": path}


def _edit_region_only(rows: list[tuple[dict, dict | None]]) -> None:
    """Delete the poured result, keep the region that states the intent."""
    del rows[_find_row(rows, "POURED")]


def _edit_short(rows: list[tuple[dict, dict | None]]) -> None:
    """Shorten the result to J1's end; J2 is never covered."""
    _pour_fill(rows)["pourFill"] = [_fill_entry(_SHORT_PATH)]


def _edit_split(rows: list[tuple[dict, dict | None]]) -> None:
    """One result, two disjoint islands — one end each."""
    _pour_fill(rows)["pourFill"] = [
        _fill_entry(_SPLIT_LEFT),
        _fill_entry(_SPLIT_RIGHT),
    ]


def _edit_other_layer(rows: list[tuple[dict, dict | None]]) -> None:
    """Move the region's layer to the bottom; the result follows its parent."""
    index = _find_row(rows, "POUR", "pour-region-1")
    body = rows[index][1]
    assert isinstance(body, dict), body
    assert body["layerId"] == _TOP_LAYER, body["layerId"]
    body["layerId"] = _BOTTOM_LAYER


def _edit_extra_island(rows: list[tuple[dict, dict | None]]) -> None:
    """Add a second same-net pour, its result 100 mil clear of the first."""
    pour = {
        "netName": _NET,
        "layerId": _TOP_LAYER,
        "width": 8.0,
        "path": [list(_ISLAND_REGION)],
    }
    poured = {"pourFill": [_fill_entry(_ISLAND_PATH)]}
    footprint_head = next(
        index
        for index, (envelope, body) in enumerate(rows)
        if envelope.get("type") == "DOCHEAD"
        and isinstance(body, dict)
        and body.get("docType") == "FOOTPRINT"
    )
    rows[footprint_head:footprint_head] = [
        ({"type": "POUR", "ticket": 16, "id": "pour-region-2"}, pour),
        (
            {"type": "POURED", "ticket": 17, "id": '["POURED","pour-region-2"]'},
            poured,
        ),
    ]


#: The five derived cases, in :data:`CASE_NAMES` order.
_EDITS: dict[str, Callable[[list[tuple[dict, dict | None]]], None]] = {
    "region_only": _edit_region_only,
    "short": _edit_short,
    "split": _edit_split,
    "other_layer": _edit_other_layer,
    "extra_island": _edit_extra_island,
}


def _members(source: Path) -> list[tuple[zipfile.ZipInfo, bytes]]:
    with zipfile.ZipFile(source) as archive:
        return [(info, archive.read(info.filename)) for info in archive.infolist()]


def _write_members(target: Path, members: list[tuple[zipfile.ZipInfo, bytes]]) -> None:
    """Rewrite every member, cloning the native ``ZipInfo`` byte for byte.

    Copying the timestamp, compression, creator and permission fields is what
    keeps an unedited member's archive identical to its source instead of
    merely equivalent: the hash stays comparable.
    """
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_STORED) as archive:
        for info, data in members:
            clone = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            clone.compress_type = info.compress_type
            clone.create_system = info.create_system
            clone.create_version = info.create_version
            clone.extract_version = info.extract_version
            clone.external_attr = info.external_attr
            clone.internal_attr = info.internal_attr
            archive.writestr(clone, data)


def _derive(source: Path, target: Path,
            edit: Callable[[list[tuple[dict, dict | None]]], None]) -> None:
    """Write ``source`` to ``target`` with ``edit`` applied to its board rows."""
    members = _members(source)
    rewritten: list[tuple[zipfile.ZipInfo, bytes]] = []
    for info, data in members:
        if info.filename == _BOARD_MEMBER:
            rows = _parse_rows(data.decode("utf-8"))
            edit(rows)
            data = _render_rows(rows).encode("utf-8")
        rewritten.append((info, data))
    _write_members(target, rewritten)


def write_return_cases(directory: Path) -> dict[str, Path]:
    """Write the eight 068Q2a controls into ``directory``.

    The directory (and any missing parent) is created.  The keys are exactly
    :data:`CASE_NAMES`, in that order; each value is the ``.epro2`` path just
    written.  ``trace``/``pour``/``missing`` are the Q1b originals (same
    generator, same bytes); the other five are the native ``pour`` archive with
    one stated record edited (see the module docstring).  File names and bytes
    do not depend on ``directory``.
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    originals = write_pcb_cases(directory)
    paths: dict[str, Path] = {name: originals[name] for name in _ORIGINAL_CASES}
    source = paths["pour"]
    for name, edit in _EDITS.items():
        target = directory / f"pcb_net_path_{name}.epro2"
        _derive(source, target, edit)
        paths[name] = target
    return {name: paths[name] for name in CASE_NAMES}
