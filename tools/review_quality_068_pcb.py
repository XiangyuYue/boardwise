"""Three synthetic ``.epro2`` controls for 068Q1a's PCB net-path question.

The question this batch asks ``boardwise pcb net-path`` is narrow: two pads of
one net (**J1.1** and **J2.1**, both ``GND``) are joined by (**a**) a straight
track, (**b**) pour copper only, or (**c**) nothing the command's graph can
walk. The three archives here are one board with **one stated variable each**:

====================  =========  =================
case                  track      pour (region+result)
====================  =========  =================
``trace``             present    present
``pour``              removed    present
``missing``           removed    removed
====================  =========  =================

So ``trace -> pour`` removes **only** the straight bridge, and
``pour -> missing`` removes **only** the pour records. Everything else — the
board identity, the two placements, the pad nets — is byte-identical across
the three streams, which is what lets a test say 「this verdict moved because
this record moved」 instead of comparing two unrelated boards.

Why the pour does not make ``pour`` CONNECTED: ``pcb net-path`` supports pad,
straight track and via vertices only. ``POUR`` / ``POURED`` copper is excluded
by contract, disclosed in ``ignored`` and named in ``scope``; it is *not* an
``unknown`` and must never turn a negative answer into a positive one or into
「open circuit」. The archive therefore stores the pour twice, as the editor
does: a ``POUR`` region (board coordinates) and its ``POURED`` result (stored
1:10, see ``POURED_SCALE``). A separate reader below the CLI re-measures the
result polygon against the two pad centres, so a sample that silently lost its
copper cannot pass by producing an empty board.

Reproducibility: the archive is written with a fixed member date, fixed member
order, stored (uncompressed) entries and canonical JSON, and the content never
mentions the output directory. Two calls into different directories therefore
produce byte-identical files, which is what makes a SHA-256 a usable control.

Nothing here reads a real project, the network or the editor; these are
unsigned development controls, not a human-signed holdout.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

__all__ = ["CASE_NAMES", "write_pcb_cases"]

#: The three controls, in the order the one-variable chain walks them.
CASE_NAMES: tuple[str, ...] = ("trace", "pour", "missing")

#: Fixed member timestamp: a control's bytes may not depend on when it ran.
_FIXED_ZIP_DATE = (2020, 1, 1, 0, 0, 0)

#: The one net both pads and every copper record below belong to.
_NET = "GND"

#: The two SMD terminals, in board coordinates. The footprint below is one
#: 60 × 60 mil rectangular pad centred on its placement, so these are also the
#: pad centres, which is what the independent geometry check measures.
_PADS = (("J1", 0.0), ("J2", 300.0))
_PAD_SIZE = 60.0
_TRACK_WIDTH = 20.0

#: Pour geometry. The region is stored in board coordinates and the result in
#: ``POURED_SCALE`` local coordinates (a tenth of the board figure); both are
#: asserted against the pad centres by the test, not trusted from here.
_POUR_REGION = ["R", -60.0, 60.0, 420.0, 120.0, 0, 0]
_POUR_FILL_LOCAL = [
    -5.0, -5.0, "L", 35.0, -5.0, "L", 35.0, 5.0, "L", -5.0, 5.0, "L", -5.0, -5.0,
]


def _json(value: object) -> str:
    """Canonical JSON: sorted keys and no incidental whitespace."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _record(record_type: str, ident: str | None, body: dict, ticket: int) -> str:
    """One ``.epru`` line: ``{envelope}||{body}|``."""
    envelope: dict = {"type": record_type, "ticket": ticket}
    if ident is not None:
        envelope["id"] = ident
    return f"{_json(envelope)}||{_json(body)}|"


def _doc_head(doc_type: str, uuid: str) -> str:
    """The ``DOCHEAD`` introducing one document (it carries no record id)."""
    return _record(
        "DOCHEAD",
        None,
        {"docType": doc_type, "uuid": uuid, "editVersion": "4.1.60"},
        0,
    )


def _board_document(*, with_track: bool, with_pour: bool) -> str:
    """The PCB document: pads, nets, and the one or two copper variants."""
    ticket = 1
    lines = [_doc_head("PCB", "pcb-068q1")]

    def add(record_type: str, ident: str | None, body: dict) -> None:
        nonlocal ticket
        lines.append(_record(record_type, ident, body, ticket))
        ticket += 1

    add("META", "META", {"title": "PCB1", "docType": 3})
    add("LAYER", '["LAYER",1]', {"layerName": "Top Layer", "layerType": "TOP"})
    add("LAYER", '["LAYER",2]', {"layerName": "Bottom Layer", "layerType": "BOTTOM"})
    add(
        "LAYER_PHYS",
        '["LAYER_PHYS",1]',
        {
            "zIndex": 1,
            "material": "FR4",
            "thickness": 1.6,
            "permittivity": 4.5,
            "lossTangent": 0.02,
        },
    )
    add(
        "LAYER_PHYS",
        '["LAYER_PHYS",2]',
        {
            "zIndex": 2,
            "material": "FR4",
            "thickness": 1.6,
            "permittivity": 4.5,
            "lossTangent": 0.02,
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

    if with_track:
        add(
            "LINE",
            "track-bridge-1",
            {
                "netName": _NET,
                "layerId": 1,
                "startX": _PADS[0][1],
                "startY": 0.0,
                "endX": _PADS[1][1],
                "endY": 0.0,
                "width": _TRACK_WIDTH,
            },
        )

    if with_pour:
        add(
            "POUR",
            "pour-region-1",
            {"netName": _NET, "layerId": 1, "width": 8.0, "path": [_POUR_REGION]},
        )
        add(
            "POURED",
            '["POURED","pour-region-1"]',
            {
                "pourFill": [
                    {"fill": True, "strokeWidth": 0, "path": list(_POUR_FILL_LOCAL)}
                ]
            },
        )

    return "\n".join(lines) + "\n"


def _footprint_document() -> str:
    """One FOOTPRINT document: a single 60 × 60 mil rectangular SMD land."""
    return "\n".join(
        [
            _doc_head("FOOTPRINT", "fp-068q1"),
            _record("META", "META", {"title": "FP-068Q1-SMD-1P", "docType": 4}, 1),
            _record(
                "PAD",
                "e1",
                {
                    "num": "1",
                    "layerId": 1,
                    "centerX": 0.0,
                    "centerY": 0.0,
                    "defaultPad": {
                        "padType": "RECT",
                        "width": _PAD_SIZE,
                        "height": _PAD_SIZE,
                    },
                    "hole": None,
                    "plated": True,
                    "padAngle": 0.0,
                },
                2,
            ),
        ]
    ) + "\n"


def _stream(*, with_track: bool, with_pour: bool) -> str:
    """The archive's one ``.epru`` stream: the PCB document, then its library."""
    return _board_document(with_track=with_track, with_pour=with_pour) + _footprint_document()


def _write_archive(path: Path, *, with_track: bool, with_pour: bool) -> None:
    """Write one reproducible ``.epro2`` ZIP.

    ``ZIP_STORED`` is deliberate: the member bytes are already small and
    canonical, and storing them keeps the archive hash independent of the
    installed zlib. The member order and the member time are fixed for the
    same reason.
    """
    project = _json(
        {
            "name": "068Q1a PCB net-path controls",
            "editorVersion": "4.1.60",
            "format": "epro2",
        }
    ).encode("utf-8")
    stream = _stream(with_track=with_track, with_pour=with_pour).encode("utf-8")
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, data in (("project2.json", project), ("board.epru", stream)):
            info = zipfile.ZipInfo(name, date_time=_FIXED_ZIP_DATE)
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 0
            info.external_attr = 0o600 << 16
            archive.writestr(info, data)


def write_pcb_cases(directory: Path) -> dict[str, Path]:
    """Write the three PCB controls into ``directory`` and return their paths.

    The directory (and any missing parent) is created. The keys are exactly
    :data:`CASE_NAMES`; each value is the ``.epro2`` path just written. File
    names and bytes do not depend on ``directory``, so the same key yields the
    same SHA-256 in every run and in every parent directory.

    Each case is one board with **one** stated difference from its neighbour:
    ``trace`` has the straight bridge plus pour, ``pour`` has the pour with the
    bridge removed, ``missing`` has neither. See the module docstring.
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    variants = {
        "trace": (True, True),
        "pour": (False, True),
        "missing": (False, False),
    }
    paths: dict[str, Path] = {}
    for name in CASE_NAMES:
        with_track, with_pour = variants[name]
        target = directory / f"pcb_net_path_{name}.epro2"
        _write_archive(target, with_track=with_track, with_pour=with_pour)
        paths[name] = target
    return paths
