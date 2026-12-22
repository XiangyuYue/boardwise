"""711K: a placement's own ``Unique ID`` survives the parse — and is not the uid.

Why this batch exists
---------------------
On the reference ``demo01`` page (module ④) the six real parts each carry a
``Unique ID`` ATTR (``gge1``…``gge6``). ``Component.uid`` is the **symbol**
uuid, so the model could not tell two placements of one library part apart:
measured on that page, ``C1`` and ``C2`` share ``uid=84d5bcea93c1d8f2`` while
their ``Unique ID`` s are ``gge2``/``gge3``. Page-level identity reconciliation
against the drawing was therefore impossible — nothing in the model held it.

What is pinned
--------------
* the real page: exactly the six parts, ``U1/C1/C2/R1/LED1/J1`` ↔
  ``gge1``…``gge6`` in declaration order (``J1`` is declared last and is
  ``gge6`` — the mapping is positional, **not** the ticket order), each ``uid``
  still the symbol uuid, and no other ``props`` key or value moved;
* the negative: a part that declares no ``Unique ID`` — or declares it empty —
  gets **no key at all**: nothing is defaulted, blanked or invented;
* verbatim: a non-empty value comes back byte for byte (no strip, no case fold)
  while ``uid`` keeps the symbol uuid.

The ``Unique ID`` is deliberately never read as a designator, as a net name, or
as ``uid``: each of the three would make identity wrong in a different way, and
the assertions below fail on all of them (see the two mutations recorded in
``evidence/711k/``).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from boardwise.parsers.schematic import build_schematic_model

#: Module ④'s reference bundle. ``BOARDWISE_REFERENCE_BUNDLE`` overrides the
#: location, the same env var :mod:`evidence.709a.probe_demo01` reads.
BUNDLE = Path(
    os.environ.get("BOARDWISE_REFERENCE_BUNDLE", r"D:\dsh\easyedatool-re-bundle")
)
REFERENCE_PAGE = BUNDLE / "evidence" / "models" / "demo01_P1.esch2"

needs_reference = pytest.mark.skipif(
    not REFERENCE_PAGE.exists(),
    reason="the reference bundle (module ④) is not installed on this machine",
)

#: ``designator -> (Unique ID, uid, device uuid, device title, footprint)``.
#: Measured on ``demo01_P1.esch2`` (12 ``COMPONENT`` records: these six parts
#: plus six nameless flag/frame placements). The order is the page's own
#: declaration order, so ``J1`` is last and still ``gge6``.
REFERENCE_PARTS = {
    "U1": ("gge1", "b1a0ad60c8f1bde3", "115abba5885906b3", "AMS1117-3.3", "SOT23_3"),
    "C1": ("gge2", "84d5bcea93c1d8f2", "9ccfb41f760c9e60", "1uF", "C0603"),
    "C2": ("gge3", "84d5bcea93c1d8f2", "261017406196ddab", "10uF", "C0603"),
    "R1": ("gge4", "dd106a1f05582744", "8db3ecf1f5b90198", "1k", "R0603"),
    "LED1": ("gge5", "bf65bd99e2012fff", "6b3882672ae0526c", "green", "LED0603"),
    "J1": ("gge6", "1662f5f82a5c4dd0", "285e74ced1e42db7", "5V in", "HDR2_2R54"),
}

#: The props a plain part carried before 711K; ``unique_id`` is the only
#: addition, and it is the only key 711K may ever add.
PRE_711K_PROPS = {
    "device_name",
    "device_uuid",
    "footprint_library_id",
    "identity_provenance",
    "library_symbol_uuid",
}


# --------------------------------------------------------------------------
# 1. the real page: six parts, gge1…gge6, uid untouched
# --------------------------------------------------------------------------


@needs_reference
def test_the_reference_page_keeps_the_six_unique_ids_in_place():
    model = build_schematic_model(REFERENCE_PAGE)

    # The page really does carry twelve placements and only six Unique IDs:
    # the other six are the power flags and the title-block frame, which are
    # not parts. Without this the "exactly six" below could pass on an empty
    # page. (The page is a plain record stream, so this is a text count, not a
    # second parser.)
    raw = REFERENCE_PAGE.read_text(encoding="utf-8", errors="replace")
    assert raw.count('"type":"COMPONENT"') == 12
    assert raw.count('"key":"Unique ID"') == 6

    # Exactly the six parts became components: the flag/frame placements have
    # no designator, so they neither appear here nor acquire a ``unique_id``.
    assert list(model.components) == list(REFERENCE_PARTS)
    assert len(model.components) == 6

    for designator, (unique_id, uid, device_uuid, device_name, footprint) in (
        REFERENCE_PARTS.items()
    ):
        component = model.components[designator]
        assert component.props.get("unique_id") == unique_id, designator
        # The symbol identity is untouched: ``uid`` is still the SYMBOL uuid,
        # never the Unique ID. On this page values are 16 hex digits vs
        # ``ggeN``, so a copy in either direction is visible.
        assert component.uid == uid, designator
        assert component.uid != component.props["unique_id"]
        assert component.props["device_uuid"] == device_uuid
        assert component.props["device_name"] == device_name
        assert component.props["library_symbol_uuid"] == uid
        assert component.footprint == footprint

    identifiers = [model.components[name].props["unique_id"] for name in REFERENCE_PARTS]
    assert identifiers == ["gge1", "gge2", "gge3", "gge4", "gge5", "gge6"]
    assert len(set(identifiers)) == 6


@needs_reference
def test_only_the_six_parts_gained_the_key_and_nothing_else_moved():
    model = build_schematic_model(REFERENCE_PAGE)

    for designator, component in model.components.items():
        assert set(component.props) == PRE_711K_PROPS | {"unique_id"}, designator

    # The measurement that motivated the batch, kept as a regression: one
    # library symbol, two placements. Only ``unique_id`` tells them apart.
    assert model.components["C1"].uid == model.components["C2"].uid
    assert model.components["C1"].props["device_uuid"] != (
        model.components["C2"].props["device_uuid"]
    )
    assert (
        model.components["C1"].props["unique_id"]
        != model.components["C2"].props["unique_id"]
    )


# --------------------------------------------------------------------------
# 2. synthetic pages: absent, empty, verbatim
# --------------------------------------------------------------------------


def _record(head: dict, body: dict) -> str:
    """One record of a page stream: ``{head}||{body}|``."""
    return (
        json.dumps(head, ensure_ascii=False, separators=(",", ":"))
        + "||"
        + json.dumps(body, ensure_ascii=False, separators=(",", ":"))
        + "|"
    )


SYMBOL_UUID = "sym-c"


def _synthetic_page(*placements: tuple[str, list[tuple[str, str]]]) -> str:
    """One ``SCH_PAGE`` holding one two-pin symbol and the given placements."""
    lines = [
        _record({"type": "DOCHEAD"}, {"docType": "SCH_PAGE", "uuid": "page-1"}),
        _record({"type": "DOCHEAD"}, {"docType": "SYMBOL", "uuid": SYMBOL_UUID}),
        _record({"type": "META", "id": "META"},
                {"title": "C", "docType": "SYMBOL"}),
        _record({"type": "PIN", "id": "e1"}, {"x": 0.0, "y": 0.0, "zIndex": 1}),
        _record({"type": "PIN", "id": "e2"}, {"x": 20.0, "y": 0.0, "zIndex": 2}),
        _record({"type": "ATTR", "id": "num-1"},
                {"parentId": "e1", "key": "Pin Number", "value": "1"}),
        _record({"type": "ATTR", "id": "num-2"},
                {"parentId": "e2", "key": "Pin Number", "value": "2"}),
    ]
    for index, (container, attrs) in enumerate(placements):
        lines.append(_record(
            {"type": "COMPONENT", "id": f"c-{index}"},
            {"partId": container, "x": 100.0 + index * 50.0, "y": 0.0,
             "rotation": 0, "isMirror": False, "zIndex": 10 + index},
        ))
        for key, value in attrs:
            lines.append(_record(
                {"type": "ATTR", "id": f"a-{index}-{key}"},
                {"parentId": container, "key": key, "value": value},
            ))
    return "\n".join(lines) + "\n"


def _write(path: Path, *placements: tuple[str, list[tuple[str, str]]]) -> Path:
    path.write_text(_synthetic_page(*placements), encoding="utf-8")
    return path


def _part(container: str, designator: str, unique_id: str | None = None):
    attrs: list[tuple[str, str]] = [
        ("Designator", designator),
        ("Symbol", SYMBOL_UUID),
    ]
    if unique_id is not None:
        attrs.append(("Unique ID", unique_id))
    return (container, attrs)


def test_a_part_without_the_attribute_gets_no_key(tmp_path):
    page = _write(tmp_path / "absent.esch2", _part("c-u1", "U1"))

    component = build_schematic_model(page).components["U1"]

    assert "unique_id" not in component.props
    assert not [key for key in component.props if "unique" in key.lower()]
    # The key is not reusing another field as a stand-in: uid is the symbol
    # uuid, exactly as before this batch existed.
    assert component.uid == SYMBOL_UUID


def test_a_declared_but_empty_attribute_also_gets_no_key(tmp_path):
    page = _write(tmp_path / "empty.esch2", _part("c-u1", "U1", unique_id=""))

    component = build_schematic_model(page).components["U1"]

    assert "unique_id" not in component.props
    assert component.uid == SYMBOL_UUID


def test_a_non_empty_attribute_is_kept_verbatim(tmp_path):
    # Deliberately awkward on both ends: a parser that strips, lower-cases or
    # re-derives the value is what this pins against.
    verbatim = " GgE-7 "
    page = _write(tmp_path / "verbatim.esch2",
                  _part("c-c1", "C1", unique_id=verbatim))

    component = build_schematic_model(page).components["C1"]

    assert component.props["unique_id"] == verbatim
    assert component.uid == SYMBOL_UUID


def test_two_placements_of_one_symbol_differ_only_by_that_key(tmp_path):
    page = _write(
        tmp_path / "pair.esch2",
        _part("c-c1", "C1", unique_id="gge2"),
        _part("c-c2", "C2", unique_id="gge3"),
    )

    model = build_schematic_model(page)

    assert model.components["C1"].uid == model.components["C2"].uid == SYMBOL_UUID
    assert model.components["C1"].props["unique_id"] == "gge2"
    assert model.components["C2"].props["unique_id"] == "gge3"
