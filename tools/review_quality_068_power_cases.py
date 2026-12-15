"""Nine synthetic ``.epro2`` controls for 068Q1d's large-current path question.

The board, in mils, is five single-pad top-layer footprints — ``J1`` (0, 0)
and ``J2`` (1200, 0) on ``VBUS``, ``TP1`` (400, 400) also on ``VBUS``, ``J3``
(1200, -500) and ``J4`` (0, -500) on ``GND`` — joined by five top-layer
``LINE`` records: ``feed-in`` (0,0)→(400,0) at 80, ``feed-neck``
(400,0)→(800,0) at 80, ``feed-out`` (800,0)→(1200,0) at 80, ``sense-tap``
(400,0)→(400,400) at 8, and ``return`` (1200,-500)→(0,-500) at 100.

Every archive carries the same work-condition JSON next to it:

.. code-block:: json

    {"supply":["J1.1","J2.1"],"sense":["J1.1","TP1.1"],
     "return":["J3.1","J4.1"],"sense_current_a":0,"current_a":3,
     "copper_um":35}

``nominal`` is the reference; each other case changes exactly **one** thing,
which is what lets a test attribute a verdict change to that field:

====================  ================================================
case                  the one stated difference from ``nominal``
====================  ================================================
``thin_tap``          ``sense-tap`` width 8 → 4
``main_neck``         ``feed-neck`` width 80 → 20
``moved_neck``        ``feed-out`` width 80 → 20
``return_neck``       ``return`` width 100 → 20
``no_current``        the scenario drops ``current_a``
``no_thickness``      the scenario drops ``copper_um``
``gap``               ``feed-neck`` endX 800 → 600 (breaks the supply path)
``return_gap``        ``return`` endX 0 → 200 (breaks the return path)
====================  ================================================

The paired JSON is written canonically (sorted keys, no incidental
whitespace) with a trailing newline. Archives reuse 068Q1a's exact format:
fixed member order and timestamp, stored entries and canonical JSON, so two
runs into different directories are byte-identical.

Nothing here reads a real project, the network or the editor; these are
unsigned development controls.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from tools.review_quality_068_pcb import (
    _FIXED_ZIP_DATE,
    _doc_head,
    _footprint_document,
    _json,
    _record,
)

__all__ = ["CASES", "SCENARIO", "write_cases"]

#: The nine controls, reference first, then one variable each.
CASES: tuple[str, ...] = (
    "nominal",
    "thin_tap",
    "main_neck",
    "moved_neck",
    "return_neck",
    "no_current",
    "no_thickness",
    "gap",
    "return_gap",
)

_PCB_UUID = "pcb-068q1d"
_FOOTPRINT_UUID = "fp-068q1"
_VBUS = "VBUS"
_GND = "GND"

#: The frozen work condition every archive is measured against.
SCENARIO: dict = {
    "supply": ["J1.1", "J2.1"],
    "sense": ["J1.1", "TP1.1"],
    "return": ["J3.1", "J4.1"],
    "sense_current_a": 0,
    "current_a": 3,
    "copper_um": 35,
}

#: ``(designator, x, y, net)`` in board mils; the shared footprint's single
#: pad is centred on its placement, so these are also the pad centres.
_PADS = (
    ("J1", 0.0, 0.0, _VBUS),
    ("J2", 1200.0, 0.0, _VBUS),
    ("TP1", 400.0, 400.0, _VBUS),
    ("J3", 1200.0, -500.0, _GND),
    ("J4", 0.0, -500.0, _GND),
)

#: ``(record id, net, startX, startY, endX, endY, width)`` on the top layer.
_LINES = (
    ("feed-in", _VBUS, 0.0, 0.0, 400.0, 0.0, 80.0),
    ("feed-neck", _VBUS, 400.0, 0.0, 800.0, 0.0, 80.0),
    ("feed-out", _VBUS, 800.0, 0.0, 1200.0, 0.0, 80.0),
    ("sense-tap", _VBUS, 400.0, 0.0, 400.0, 400.0, 8.0),
    ("return", _GND, 1200.0, -500.0, 0.0, -500.0, 100.0),
)

#: The single record field each copper case changes, keyed by record id.
_OVERRIDES: dict[str, dict[str, dict[str, float]]] = {
    "thin_tap": {"sense-tap": {"width": 4.0}},
    "main_neck": {"feed-neck": {"width": 20.0}},
    "moved_neck": {"feed-out": {"width": 20.0}},
    "return_neck": {"return": {"width": 20.0}},
    "gap": {"feed-neck": {"endX": 600.0}},
    "return_gap": {"return": {"endX": 200.0}},
}

#: The single scenario key each condition case drops.
_DROPPED_KEYS = {"no_current": "current_a", "no_thickness": "copper_um"}


def _line_bodies(name: str) -> list[dict]:
    """The five ``LINE`` bodies for ``name``, with its one override applied."""
    overrides = _OVERRIDES.get(name, {})
    bodies: list[dict] = []
    for ident, net, start_x, start_y, end_x, end_y, width in _LINES:
        body = {
            "netName": net,
            "layerId": 1,
            "startX": start_x,
            "startY": start_y,
            "endX": end_x,
            "endY": end_y,
            "width": width,
        }
        body.update(overrides.get(ident, {}))
        bodies.append(body)
    return bodies


def _scenario(name: str) -> dict:
    """The work condition for ``name``: the frozen one minus at most one key."""
    scenario = {
        "supply": list(SCENARIO["supply"]),
        "sense": list(SCENARIO["sense"]),
        "return": list(SCENARIO["return"]),
        "sense_current_a": SCENARIO["sense_current_a"],
        "current_a": SCENARIO["current_a"],
        "copper_um": SCENARIO["copper_um"],
    }
    dropped = _DROPPED_KEYS.get(name)
    if dropped is not None:
        del scenario[dropped]
    return scenario


def _board_document(name: str) -> str:
    """The PCB document: five single-pad parts and the five copper lines."""
    ticket = 1
    lines = [_doc_head("PCB", _PCB_UUID)]

    def add(record_type: str, ident: str | None, body: dict) -> None:
        nonlocal ticket
        lines.append(_record(record_type, ident, body, ticket))
        ticket += 1

    add("META", "META", {"title": "PCB1", "docType": 3})
    add("LAYER", '["LAYER",1]', {"layerName": "Top Layer", "layerType": "TOP"})
    add("LAYER", '["LAYER",2]', {"layerName": "Bottom Layer", "layerType": "BOTTOM"})
    for z_index in (1, 2):
        add(
            "LAYER_PHYS",
            f'["LAYER_PHYS",{z_index}]',
            {
                "zIndex": z_index,
                "material": "FR4",
                "thickness": 1.6,
                "permittivity": 4.5,
                "lossTangent": 0.02,
            },
        )

    for position, (designator, x, y, net) in enumerate(_PADS, 1):
        component_id = f"comp-{designator.lower()}"
        add(
            "COMPONENT",
            component_id,
            {
                "partId": component_id,
                "x": x,
                "y": y,
                "rotation": 0.0,
                "layerId": 1,
                "zIndex": position,
            },
        )
        add(
            "ATTR",
            f"attr-designator-{designator.lower()}",
            {"parentId": component_id, "key": "Designator", "value": designator},
        )
        add(
            "ATTR",
            f"attr-footprint-{designator.lower()}",
            {"parentId": component_id, "key": "Footprint", "value": _FOOTPRINT_UUID},
        )
        add(
            "PAD_NET",
            f'["PAD_NET","{component_id}","1","e1"]',
            {
                "componentId": component_id,
                "padNum": "1",
                "padId": "e1",
                "padNet": net,
            },
        )

    for (ident, *_), body in zip(_LINES, _line_bodies(name)):
        add("LINE", ident, body)

    return "\n".join(lines) + "\n"


def _stream(name: str) -> str:
    """The archive's one ``.epru`` stream: the PCB document, then its library."""
    return _board_document(name) + _footprint_document()


def _write_archive(path: Path, name: str) -> None:
    """Write one reproducible ``.epro2`` ZIP, exactly 068Q1a's container."""
    project = _json(
        {
            "name": "068Q1d power-path controls",
            "editorVersion": "4.1.60",
            "format": "epro2",
        }
    ).encode("utf-8")
    stream = _stream(name).encode("utf-8")
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
        for member, data in (("project2.json", project), ("board.epru", stream)):
            info = zipfile.ZipInfo(member, date_time=_FIXED_ZIP_DATE)
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 0
            info.external_attr = 0o600 << 16
            archive.writestr(info, data)


def write_cases(directory: Path) -> None:
    """Write ``<case>.epro2`` and ``<case>.json`` for all :data:`CASES`.

    Files land directly in ``directory`` (created if missing; an existing
    directory is filled in place). The written content never mentions the
    directory, so the same case yields the same SHA-256 in every run.
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for name in CASES:
        _write_archive(directory / f"{name}.epro2", name)
        (directory / f"{name}.json").write_text(
            _json(_scenario(name)) + "\n", encoding="utf-8"
        )
