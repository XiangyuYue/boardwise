"""Twelve synthetic ``.epro2`` controls for 068Q1e's cross-net spacing question.

One board, two nets (``HV``: J1 0, J2 200; ``LV``: J3 62, J4 268), four
single-pad SMD footprints on ``fp-068q1`` (60 x 60 mil RECT, rotation 0). Every
case after ``nominal`` changes **one field of its named parent**, so a gap that
moves is attributable to that field:

* ``moved`` J3.x=70; ``moved_tight`` (parent moved) J4.x=263;
* ``ipc_equal`` J3.x=64; ``diagonal`` (parent ipc_equal) J3.y=63;
* ``touch`` J3.x=60; ``masked`` (parent touch) J3.layerId=2;
* ``cross_only`` (parent masked) J4.layerId=2;
* ``no_insulation`` drops ``conditions.insulationType``; ``no_voltage`` drops
  ``rails.HV``;
* ``bottom_pair`` (parent cross_only) J1.layerId=2;
* ``masked_tight`` (parent masked) J4.x=263.

Only the ``COMPONENT`` record moves on a geometry case: the footprint keeps its
own ``layerId: 1``, because a flipped part's SMD land belongs to the placement's
face (127b). Fixed member date and order, stored entries and canonical JSON make
each case byte-identical in every directory. Unsigned development controls: no
real project, no holdout, no editor.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from tools.review_quality_068_pcb import (
    _FIXED_ZIP_DATE, _doc_head, _footprint_document, _json, _record,
)

__all__ = ["CASES", "write_cases"]

#: Parent-first: every parent is written before its child (no recursion needed).
CASES: tuple[str, ...] = (
    "nominal", "moved", "moved_tight", "ipc_equal", "diagonal", "touch",
    "masked", "cross_only", "no_insulation", "no_voltage", "bottom_pair",
    "masked_tight",
)

_ORDER = ("J1", "J2", "J3", "J4")
#: Base placements; ``layerId`` is the COMPONENT's face, never the footprint's.
_PADS = {
    "J1": {"x": 0.0, "y": 0.0, "layerId": 1, "net": "HV"},
    "J2": {"x": 200.0, "y": 0.0, "layerId": 1, "net": "HV"},
    "J3": {"x": 62.0, "y": 0.0, "layerId": 1, "net": "LV"},
    "J4": {"x": 268.0, "y": 0.0, "layerId": 1, "net": "LV"},
}
#: The product conditions, verbatim; the two ``drop`` cases remove one field.
_DATA = {
    "rails": {"HV": 24, "LV": 5},
    "conditions": {"workingVoltageV": 19, "pollutionDegree": 2,
                   "insulationType": "基本绝缘", "altitudeM": 1000},
}
#: ``name -> (parent, change)``: ``(designator, field, value)`` or a JSON drop.
_EDITS: dict[str, tuple[str, tuple]] = {
    "moved": ("nominal", ("J3", "x", 70.0)),
    "moved_tight": ("moved", ("J4", "x", 263.0)),
    "ipc_equal": ("nominal", ("J3", "x", 64.0)),
    "diagonal": ("ipc_equal", ("J3", "y", 63.0)),
    "touch": ("nominal", ("J3", "x", 60.0)),
    "masked": ("touch", ("J3", "layerId", 2)),
    "cross_only": ("masked", ("J4", "layerId", 2)),
    "no_insulation": ("nominal", ("drop", "conditions", "insulationType")),
    "no_voltage": ("nominal", ("drop", "rails", "HV")),
    "bottom_pair": ("cross_only", ("J1", "layerId", 2)),
    "masked_tight": ("masked", ("J4", "x", 263.0)),
}


def _states() -> dict[str, tuple[dict, dict]]:
    """Each case's ``(pads, data)``: a copy of its parent plus exactly one field."""
    states: dict[str, tuple[dict, dict]] = {}
    for name in CASES:
        if name == "nominal":
            states[name] = (_PADS, _DATA)
            continue
        pads, data = states[_EDITS[name][0]]
        change = _EDITS[name][1]
        if change[0] == "drop":
            data = {key: dict(value) for key, value in data.items()}
            data[change[1]].pop(change[2], None)
        else:
            pads = {key: dict(value) for key, value in pads.items()}
            pads[change[0]][change[1]] = change[2]
        states[name] = (pads, data)
    return states


def _board_document(pads: dict) -> str:
    """The PCB document: layer table plus four single-pad placements, no copper."""
    ticket = 1
    lines = [_doc_head("PCB", "pcb-068q1e")]

    def add(record_type: str, ident: str | None, body: dict) -> None:
        nonlocal ticket
        lines.append(_record(record_type, ident, body, ticket))
        ticket += 1

    add("META", "META", {"title": "PCB1", "docType": 3})
    add("LAYER", '["LAYER",1]', {"layerName": "Top Layer", "layerType": "TOP"})
    add("LAYER", '["LAYER",2]', {"layerName": "Bottom Layer", "layerType": "BOTTOM"})
    for layer_id in (1, 2):
        add("LAYER_PHYS", f'["LAYER_PHYS",{layer_id}]',
            {"zIndex": layer_id, "material": "FR4", "thickness": 1.6,
             "permittivity": 4.5, "lossTangent": 0.02})
    for position, designator in enumerate(_ORDER, 1):
        pad = pads[designator]
        component_id = f"comp-{designator.lower()}"
        add("COMPONENT", component_id,
            {"partId": component_id, "x": pad["x"], "y": pad["y"], "rotation": 0.0,
             "layerId": pad["layerId"], "zIndex": position})
        add("ATTR", f"attr-designator-{designator.lower()}",
            {"parentId": component_id, "key": "Designator", "value": designator})
        add("ATTR", f"attr-footprint-{designator.lower()}",
            {"parentId": component_id, "key": "Footprint", "value": "fp-068q1"})
        add("PAD_NET", f'["PAD_NET","{component_id}","1","e1"]',
            {"componentId": component_id, "padNum": "1", "padId": "e1",
             "padNet": pad["net"]})
    return "\n".join(lines) + "\n"


def _write_archive(path: Path, pads: dict) -> None:
    """One reproducible ``.epro2``: two stored members, fixed order and date."""
    project = _json({"name": "068Q1e cross-net spacing controls",
                     "editorVersion": "4.1.60", "format": "epro2"}).encode("utf-8")
    stream = (_board_document(pads) + _footprint_document()).encode("utf-8")
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, data in (("project2.json", project), ("board.epru", stream)):
            info = zipfile.ZipInfo(name, date_time=_FIXED_ZIP_DATE)
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 0
            info.external_attr = 0o600 << 16
            archive.writestr(info, data)


def write_cases(directory: Path) -> None:
    """Write ``<name>.epro2`` and ``<name>.json`` for every case into ``directory``.

    The directory (and any missing parent) is created; names and bytes do not
    depend on it, so each case has one SHA-256 in every run and directory.
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for name, (pads, data) in _states().items():
        _write_archive(directory / f"{name}.epro2", pads)
        (directory / f"{name}.json").write_bytes((_json(data) + "\n").encode("utf-8"))
