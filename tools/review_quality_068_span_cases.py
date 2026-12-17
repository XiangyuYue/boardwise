"""068Q2b span cases: eleven synthetic ``.epro2`` controls for one via's reach.

Q2a closed on two ends of *one* return path and left the vertical dimension
open: its controls all sit on one copper layer, so nothing in them exercises
the question 「which layers does this via's barrel actually reach」.  Q2b asks
exactly that, and asks it the way the editor states it: ``unusedInnerLayers``
on a single ``VIA`` record.  The eleven archives below are **one board with one
stated variable each**, so 「this answer moved」 can be attributed to 「this
field moved」 rather than to two unrelated boards.

Geometry, in board mils (board coordinates, y up):

* ``J1.1`` at x=0 and ``J2.1`` at x=300, y=0, both ``GND``, 60 × 60 mil SMD
  lands (the Q1b footprint document, byte for byte);
* two straight top-layer tracks: J1 → V1 at x=100, V2 at x=200 → J2,
  20 mil wide;
* two through vias ``V1`` (100, 0) and ``V2`` (200, 0), 10 mil drill /
  24 mil pad, ``viaType`` ``THROUGH``, same net;
* four copper layers at physical order 1 / 15 / 16 / 2 (Top / Inner1 /
  Inner2 / Bottom), each with an explicit ``LAYER_PHYS`` ``zIndex``;
* the ``reach`` copper: one ``GND`` ``POUR`` region on layer **15** covering
  x 70…230, y −30…30, plus its ``POURED`` result (stored 1:10 local, the
  documented factor, i.e. x 7…23, y −3…3).

==================  =========================================================
case                the one variable against its stated baseline
==================  =========================================================
``reach``           baseline: both vias span every copper layer
``skip``            ``reach`` + V1 ``unusedInnerLayers`` ``[15]``
``skip_other``      ``reach`` + V1 ``unusedInnerLayers`` ``[16]``
``same``            ``skip`` + the fill moved to the top layer (layer 1)
``outer``           ``reach`` + V1 ``unusedInnerLayers`` ``[2]`` (an outer id)
``unknown``         ``reach`` + V1 ``unusedInnerLayers`` ``[99]`` (no such layer)
``no_phys``         ``reach`` − layer 15's ``LAYER_PHYS`` record
``region``          ``reach`` − the ``POURED`` result (intent, no copper)
``short``           ``reach`` with the result shortened to x 150…230
``track``           ``reach`` with a layer-15 straight track instead of pour
``track_skip``      ``track`` + V1 ``unusedInnerLayers`` ``[15]``
==================  =========================================================

So ``reach`` → ``skip`` removes exactly one inner layer from one via's barrel,
``skip`` → ``skip_other`` exchanges one id without changing the span, and
``skip`` → ``same`` moves exactly one ``POUR`` field's layer.  ``outer`` /
``unknown`` state an id the production reading refuses to subtract (it keeps
the layer and *discloses* the record instead — that is the 「缺证」 arm), and
``no_phys`` removes the stackup row that makes layer 15 copper at all.

**Copper layer type.**  The EasyEDA Pro ``LAYER`` table spells an inner copper
layer ``SIGNAL`` or ``PLANE`` — there is no ``INNER`` type: this repository's
copper set is ``{"TOP", "BOTTOM", "SIGNAL", "PLANE"}``
(:data:`boardwise.core.geometry.COPPER_LAYER_TYPES`), and a record typed
``INNER`` is *not* copper to any reader here.  Both inner layers are therefore
written ``SIGNAL``.  ``PLANE`` is also copper, but ``pcb net-path`` discloses
every ``PLANE`` layer as excluded-from-the-path copper, and injecting that
unrelated disclosure would confound a control about a via's barrel.

Nothing here reads a real project, the network or the editor; these are
unsigned development controls.  Every archive is written deterministically
(fixed member date and order, ``ZIP_STORED``, canonical JSON, no directory in
the content), so two calls yield identical bytes and the same SHA-256.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

from tools.review_quality_068_pcb import (
    _doc_head,
    _footprint_document,
    _json,
    _record,
)

__all__ = ["CASE_NAMES", "write_span_cases"]

#: The eleven controls, in the fixed order the batch walks them.
CASE_NAMES: tuple[str, ...] = (
    "reach",
    "skip",
    "skip_other",
    "same",
    "outer",
    "unknown",
    "no_phys",
    "region",
    "short",
    "track",
    "track_skip",
)

#: Fixed member timestamp: a control's bytes may not depend on when it ran.
_FIXED_ZIP_DATE = (2020, 1, 1, 0, 0, 0)

#: The one net every pad, track, via and pour below belongs to.
_NET = "GND"

#: Copper layer ids and their physical order.  EasyEDA Pro numbers the faces
#: 1/2 and the inner copper 15/16…, so id order is *not* stack order.
_TOP_LAYER = 1
_INNER1_LAYER = 15
_INNER2_LAYER = 16
_BOTTOM_LAYER = 2
_LAYERS: tuple[tuple[int, str, str], ...] = (
    (_TOP_LAYER, "Top Layer", "TOP"),
    (_INNER1_LAYER, "Inner1", "SIGNAL"),
    (_INNER2_LAYER, "Inner2", "SIGNAL"),
    (_BOTTOM_LAYER, "Bottom Layer", "BOTTOM"),
)
#: Explicit ``zIndex`` per copper layer: the fabrication order 1/15/16/2.
_Z_INDEX: dict[int, int] = {
    _TOP_LAYER: 1000,
    _INNER1_LAYER: 1002,
    _INNER2_LAYER: 1004,
    _BOTTOM_LAYER: 9000,
}

#: The two terminals, in board coordinates; the footprint document is Q1b's
#: single 60 × 60 mil rectangular land, so these are the pad centres too.
_PADS: tuple[tuple[str, float], ...] = (("J1", 0.0), ("J2", 300.0))

#: The two vias: id, x.  Both sit on the track line at y=0.
_V1 = ("via-v1", 100.0)
_V2 = ("via-v2", 200.0)
_HOLE_DIAMETER = 10.0
_VIA_DIAMETER = 24.0
_VIA_TYPE = "THROUGH"
_TRACK_WIDTH = 20.0

#: One rectangle in board coordinates: ``R x yTop width height`` — the height
#: runs toward −y, so this covers x 70…230, y −30…30.
_POUR_REGION = ["R", 70.0, 30.0, 160.0, 60.0, 0, 0]
#: The result stores local coordinates at 1:10 of the board figure.
_POUR_FILL_LOCAL = [
    7.0, -3.0, "L", 23.0, -3.0, "L", 23.0, 3.0, "L", 7.0, 3.0, "L", 7.0, -3.0,
]
#: ``short``: board x 150…230 — V2's end only, 50 mil short of V1.
_SHORT_FILL_LOCAL = [
    15.0, -3.0, "L", 23.0, -3.0, "L", 23.0, 3.0, "L", 15.0, 3.0, "L", 15.0, -3.0,
]


def _board_document(
    *,
    v1_unused: tuple[int, ...] = (),
    pour_layer: int = _INNER1_LAYER,
    with_pour_records: bool = True,
    with_poured_result: bool = True,
    with_layer15_phys: bool = True,
    short_result: bool = False,
    inner_track: bool = False,
) -> str:
    """The PCB document for one variant: pads, four layers, vias, copper.

    Every knob is one stated variable of one case (see the module docstring);
    the record *order* never changes, so a case's ``.epru`` diff against its
    baseline is exactly the records its knob touches.
    """
    ticket = 1
    lines = [
        _doc_head("PCB", "pcb-068q2b")
    ]

    def add(record_type: str, ident: str | None, body: dict) -> None:
        nonlocal ticket
        lines.append(_record(record_type, ident, body, ticket))
        ticket += 1

    add("META", "META", {"title": "PCB1", "docType": 3})

    for layer_id, name, layer_type in _LAYERS:
        add(
            "LAYER",
            f'["LAYER",{layer_id}]',
            {"layerName": name, "layerType": layer_type},
        )
    for layer_id, _name, _layer_type in _LAYERS:
        if layer_id == _INNER1_LAYER and not with_layer15_phys:
            continue
        add(
            "LAYER_PHYS",
            f'["LAYER_PHYS",{layer_id}]',
            {
                "zIndex": _Z_INDEX[layer_id],
                "material": "CU",
                "thickness": 1.378,
            },
        )

    for position, (designator, x) in enumerate(_PADS, 1):
        component_id = f"comp-{designator.lower()}"
        add(
            "COMPONENT",
            component_id,
            {
                "partId": component_id,
                "x": x,
                "y": 0.0,
                "rotation": 0.0,
                "layerId": _TOP_LAYER,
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
            {"parentId": component_id, "key": "Footprint", "value": "fp-068q1"},
        )
        add(
            "PAD_NET",
            f'["PAD_NET","{component_id}","1","e1"]',
            {
                "componentId": component_id,
                "padNum": "1",
                "padId": "e1",
                "padNet": _NET,
            },
        )

    # Top-layer stubs into each via.  The 100…200 mil gap between V1 and V2 is
    # the only thing every case has to bridge, and never by a top-layer track.
    add(
        "LINE",
        "track-j1-v1",
        {
            "netName": _NET,
            "layerId": _TOP_LAYER,
            "startX": _PADS[0][1],
            "startY": 0.0,
            "endX": _V1[1],
            "endY": 0.0,
            "width": _TRACK_WIDTH,
        },
    )
    add(
        "LINE",
        "track-v2-j2",
        {
            "netName": _NET,
            "layerId": _TOP_LAYER,
            "startX": _V2[1],
            "startY": 0.0,
            "endX": _PADS[1][1],
            "endY": 0.0,
            "width": _TRACK_WIDTH,
        },
    )

    for (via_id, x), unused in ((_V1, v1_unused), (_V2, ())):
        body: dict = {
            "netName": _NET,
            "centerX": x,
            "centerY": 0.0,
            "holeDiameter": _HOLE_DIAMETER,
            "viaDiameter": _VIA_DIAMETER,
            "viaType": _VIA_TYPE,
        }
        if unused:
            body["unusedInnerLayers"] = list(unused)
        add("VIA", via_id, body)

    if inner_track:
        # The same span bridged on layer 15 by a track instead of copper pour.
        add(
            "LINE",
            "track-v1-v2-inner1",
            {
                "netName": _NET,
                "layerId": _INNER1_LAYER,
                "startX": _V1[1],
                "startY": 0.0,
                "endX": _V2[1],
                "endY": 0.0,
                "width": _TRACK_WIDTH,
            },
        )
    elif with_pour_records:
        add(
            "POUR",
            "pour-region-1",
            {
                "netName": _NET,
                "layerId": pour_layer,
                "width": 8.0,
                "path": [list(_POUR_REGION)],
            },
        )
        if with_poured_result:
            add(
                "POURED",
                '["POURED","pour-region-1"]',
                {
                    "pourFill": [
                        {
                            "fill": True,
                            "strokeWidth": 0,
                            "path": list(
                                _SHORT_FILL_LOCAL if short_result else _POUR_FILL_LOCAL
                            ),
                        }
                    ]
                },
            )

    return "\n".join(lines) + "\n"


def _stream(**variant: object) -> str:
    """The archive's one ``.epru`` stream: the PCB document, then its library."""
    return _board_document(**variant) + _footprint_document()  # type: ignore[arg-type]


def _write_archive(path: Path, stream: str) -> None:
    """Write one reproducible ``.epro2`` ZIP.

    ``ZIP_STORED`` is deliberate (Q1b's reason): the member bytes are already
    small and canonical, and storing them keeps the archive hash independent of
    the installed zlib.  The member order and time are fixed for the same
    reason.
    """
    project = _json(
        {
            "name": "068Q2b via span controls",
            "editorVersion": "4.1.60",
            "format": "epro2",
        }
    ).encode("utf-8")
    data = stream.encode("utf-8")
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, payload in (("project2.json", project), ("board.epru", data)):
            info = zipfile.ZipInfo(name, date_time=_FIXED_ZIP_DATE)
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 0
            info.external_attr = 0o600 << 16
            archive.writestr(info, payload)


#: Each case's one stated difference from its baseline (see the docstring).
_VARIANTS: dict[str, dict[str, object]] = {
    "reach": {},
    "skip": {"v1_unused": (_INNER1_LAYER,)},
    "skip_other": {"v1_unused": (_INNER2_LAYER,)},
    "same": {"v1_unused": (_INNER1_LAYER,), "pour_layer": _TOP_LAYER},
    "outer": {"v1_unused": (_BOTTOM_LAYER,)},
    "unknown": {"v1_unused": (99,)},
    "no_phys": {"with_layer15_phys": False},
    "region": {"with_poured_result": False},
    "short": {"short_result": True},
    "track": {"inner_track": True},
    "track_skip": {"inner_track": True, "v1_unused": (_INNER1_LAYER,)},
}


def write_span_cases(directory: Path) -> dict[str, Path]:
    """Write the eleven 068Q2b span controls into ``directory``.

    The directory (and any missing parent) is created.  The keys are exactly
    :data:`CASE_NAMES`, in that order; each value is the ``.epro2`` path just
    written.  File names and bytes do not depend on ``directory``, so the same
    key yields the same SHA-256 in every run and in every parent directory.
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for name in CASE_NAMES:
        target = directory / f"pcb_span_{name}.epro2"
        _write_archive(target, _stream(**_VARIANTS[name]))
        paths[name] = target
    return paths
