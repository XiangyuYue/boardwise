"""B06: same-page duplicate designators, anonymously reproduced.

Why this file exists: an external 0.6.5 report says a large project placed two
``R2`` parts on one page (different values) and the review did not report them.
B06 does not assume either a defect or a fix. It reproduces the six shapes with
synthetic EPRU streams — the same ``_record`` / ``DOCHEAD`` idiom as 552 — and
pins what the **current** parser and rule actually say:

1. two different ``R2`` on one page, each with its own ``Unique ID``:
   ``duplicate_designators`` carries ``R2``, ``conn-duplicate-designators``
   raises ERROR, ``cross_page_designators`` stays empty; equal or different
   values change nothing.
2. one ``R2`` on each of two pages of one board: the cross-page path raises
   ERROR, and it is not reported as a same-page clash.
3. a legal multi-unit part (same non-empty ``Unique ID``/``Device``, different
   ``partId``): no duplicate, and both units' pins land on one component.
4. one ``R2`` on each of two boards: the cross-board fact survives, findings
   are zero (553's ruling).
5. two same-page ``R2`` units with a missing identity field: not eligible for
   the multi-unit exemption, still ERROR.
6. ``AddIntoPcb=false`` / ``AddIntoBom=false``: the schematic duplicate is still
   ERROR; a manufacturing-output flag is not a designator-uniqueness exemption.

Nothing here reads a real project, starts a daemon, or changes production code.
The private helpers imported from ``parsers.schematic`` are the same ones
040/552 already read in tests; the archive is built in ``tmp_path`` only.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from boardwise.core.geometry import ParseStats
from boardwise.parsers.epru_stream import load_epru_text
from boardwise.parsers.schematic import (
    _iter_schematic_records,
    _split_page,
    build_project_model,
)
from boardwise.rules.connectivity import DuplicateDesignators

RULE_ID = "conn-duplicate-designators"


# --------------------------------------------------------------------------
# the record stream: the same writer idiom as test_552_multi_unit_designators
# --------------------------------------------------------------------------


def _record(type_: str, body: dict | None = None, id_: str | None = None) -> str:
    envelope: dict = {"type": type_, "ticket": 1}
    if id_ is not None:
        envelope["id"] = id_
    payload = json.dumps(body, separators=(",", ":")) if body is not None else ""
    return json.dumps(envelope, separators=(",", ":")) + "||" + payload + "|"


def _doc_head(doc_type: str, uuid: str) -> str:
    return _record(
        "DOCHEAD",
        {"docType": doc_type, "uuid": uuid, "editVersion": "3.2.186"},
    )


def _resistor_symbol() -> list[str]:
    """A two-pin symbol: no ``partId`` partition, so every placement gets both
    pins — the ordinary part every duplicate in this file is made of."""
    out = [_doc_head("SYMBOL", "sym-r"), _record("META", {"title": "R"})]
    for number, y in (("1", 0.0), ("2", -10.0)):
        out.append(_record("PIN", {"x": 0.0, "y": y, "zIndex": len(out)}))
        out.append(
            _record(
                "ATTR",
                {"key": "Pin Number", "value": number, "parentId": f"e{len(out) - 1}"},
            )
        )
    return out


#: The multi-unit symbol: unit ``.1`` owns pins 1/2, unit ``.2`` owns 3/4. The
#: two units declare no shared number, so the merge question is decided by the
#: identity gate alone (552's contract §3).
_DUAL_UNITS = (
    ("dev.1", (("1", 0.0, 0.0), ("2", 0.0, -10.0))),
    ("dev.2", (("3", 40.0, 0.0), ("4", 40.0, -10.0))),
)


def _dual_unit_symbol() -> list[str]:
    out = [_doc_head("SYMBOL", "sym-dual"), _record("META", {"title": "OPA"})]
    for part_id, pins in _DUAL_UNITS:
        for number, x, y in pins:
            out.append(
                _record(
                    "PIN",
                    {"x": x, "y": y, "zIndex": len(out), "partId": part_id},
                )
            )
            out.append(
                _record(
                    "ATTR",
                    {"key": "Pin Number", "value": number,
                     "parentId": f"e{len(out) - 1}"},
                )
            )
    return out


def _placement(
    part_id: str,
    designator: str,
    attrs: dict[str, str],
    x: float,
    *,
    symbol: str = "sym-r",
) -> list[str]:
    out = [
        _record(
            "COMPONENT",
            {"partId": part_id, "x": x, "y": -0.0, "rotation": 0, "zIndex": 1},
            id_=f"c-{part_id}-{x}",
        )
    ]
    out.append(_record("ATTR", {"parentId": part_id, "key": "Symbol", "value": symbol}))
    out.append(
        _record("ATTR", {"parentId": part_id, "key": "Designator", "value": designator})
    )
    for key, value in attrs.items():
        out.append(_record("ATTR", {"parentId": part_id, "key": key, "value": value}))
    return out


def _board_doc(board_uuid: str, title: str, z_index: int) -> list[str]:
    return [
        _doc_head("BOARD", board_uuid),
        _record("META", {"title": title, "zIndex": z_index}),
    ]


def _sch_doc(schematic_uuid: str, board_uuid: str) -> list[str]:
    return [
        _doc_head("SCH", schematic_uuid),
        _record("META", {"board": board_uuid}),
    ]


def _page(page_uuid: str, schematic_uuid: str | None, lines: list[str]) -> list[str]:
    out = [_doc_head("SCH_PAGE", page_uuid)]
    if schematic_uuid is not None:
        out.append(_record("META", {"schematic": schematic_uuid}))
    return out + lines


def _archive(tmp_path: Path, lines: list[str], *, name: str = "b06.epro2") -> Path:
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("synth.epru", "\n".join(lines) + "\n")
        archive.writestr("project2.json", json.dumps({"title": "b06-synthetic"}))
    return path


def _single_board(tmp_path: Path, lines: list[str]):
    """The project's only board. No ``BOARD`` document means one implicit board
    (040b), which is exactly the single-board shape rows 1/3/5/6 need."""
    project = build_project_model(_archive(tmp_path, lines))
    assert len(project.boards) == 1
    return project.boards[0]


def _findings(board):
    return DuplicateDesignators().check(board)


# --------------------------------------------------------------------------
# 1. the reported shape: two different R2 on one page, distinct identities
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "values",
    [("10k", "4k7"), ("10k", "10k")],
    ids=["different-values", "same-values"],
)
def test_two_r2_on_one_page_with_their_own_unique_ids_are_one_error(
    tmp_path, values
):
    """The 0.6.5 report's shape, anonymously: two placements, one page, one
    name, a different ``Unique ID`` on each. A value is not an identity — equal
    and different values read the same — and the cross-page bucket must stay
    untouched."""
    lines = _resistor_symbol()
    lines += _page(
        "page-1",
        None,
        _placement(
            "res.1", "R2",
            {"Unique ID": "uid-a", "Device": "dev-r", "Value": values[0]}, 0.0,
        )
        + _placement(
            "res.1", "R2",
            {"Unique ID": "uid-b", "Device": "dev-r", "Value": values[1]}, 40.0,
        ),
    )
    board = _single_board(tmp_path, lines)

    assert board.duplicate_designators == ["R2"]
    assert board.cross_page_designators == {}
    assert "R2" not in board.cross_page_designators
    assert board.cross_board_designators == {}

    (finding,) = _findings(board)
    assert finding.rule_id == RULE_ID
    assert finding.severity == "ERROR"
    assert "R2" in finding.message and "one page" in finding.message
    # 049/105's fallback is visible, not hidden: the first placement is the one
    # the model keeps, and the second value is not the kept reading.
    assert board.components["R2"].value == values[0]


# --------------------------------------------------------------------------
# 2. one R2 on each page of one board: the cross-page path, not the same-page one
# --------------------------------------------------------------------------


def test_one_r2_on_each_page_of_one_board_is_a_cross_page_error(tmp_path):
    lines = _resistor_symbol()
    lines += _board_doc("b1", "Board1", 0) + _sch_doc("s1", "b1")
    lines += _page(
        "page-a", "s1",
        _placement("res.1", "R2", {"Unique ID": "uid-a", "Device": "dev-r"}, 0.0),
    )
    lines += _page(
        "page-b", "s1",
        _placement("res.1", "R2", {"Unique ID": "uid-b", "Device": "dev-r"}, 0.0),
    )
    board = _single_board(tmp_path, lines)

    assert board.duplicate_designators == []
    assert board.cross_page_designators == {"R2": ["page-a", "page-b"]}
    (finding,) = _findings(board)
    assert finding.rule_id == RULE_ID
    assert finding.severity == "ERROR"
    assert "R2" in finding.message and "pages of one board" in finding.message
    assert "one page" not in finding.message.split("pages of one board")[0]


# --------------------------------------------------------------------------
# 3. the legal multi-unit part (552) must not be swept up by this reproduction
# --------------------------------------------------------------------------


def test_a_legal_multi_unit_part_is_not_a_duplicate(tmp_path):
    """Same non-empty ``Unique ID``, same ``Device``, different ``partId``: one
    physical part. No finding, and both units' pins are on the kept component —
    the exemption is the identity gate, not a missing report."""
    lines = _dual_unit_symbol()
    lines += _page(
        "page-1",
        None,
        _placement(
            "dev.1", "R2", {"Unique ID": "uid-1", "Device": "dev-u"}, 0.0,
            symbol="sym-dual",
        )
        + _placement(
            "dev.2", "R2", {"Unique ID": "uid-1", "Device": "dev-u"}, 0.0,
            symbol="sym-dual",
        ),
    )
    board = _single_board(tmp_path, lines)

    assert board.duplicate_designators == []
    assert board.cross_page_designators == {}
    assert _findings(board) == []
    assert [pin.number for pin in board.components["R2"].pins] == ["1", "2", "3", "4"]
    assert board.unproven_nets == {}


# --------------------------------------------------------------------------
# 4. one R2 per board: a project fact, not a finding (553)
# --------------------------------------------------------------------------


def test_two_boards_each_with_their_own_r2_keeps_the_fact_and_reports_nothing(tmp_path):
    lines = _resistor_symbol()
    lines += _board_doc("b1", "Board1", 0) + _sch_doc("s1", "b1")
    lines += _page(
        "page-a", "s1",
        _placement("res.1", "R2", {"Unique ID": "uid-a", "Device": "dev-r"}, 0.0),
    )
    lines += _board_doc("b2", "Board2", 1) + _sch_doc("s2", "b2")
    lines += _page(
        "page-b", "s2",
        _placement("res.1", "R2", {"Unique ID": "uid-b", "Device": "dev-r"}, 0.0),
    )
    project = build_project_model(_archive(tmp_path, lines))

    assert len(project.boards) == 2
    assert project.multi_board_designators() == {"R2": ["Board1", "Board2"]}
    for board in project.boards:
        assert board.duplicate_designators == []
        assert board.cross_page_designators == {}
        # the fact survives on every board that carries the name...
        assert board.cross_board_designators == {"R2": ["Board1", "Board2"]}
        # ...and 553 says it is not a defect.
        assert _findings(board) == []


# --------------------------------------------------------------------------
# 5. a missing identity field is not the multi-unit exemption
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "attrs,parts",
    [
        ({"Device": "dev-u"}, ("dev.1", "dev.2")),
        ({"Unique ID": "", "Device": "dev-u"}, ("dev.1", "dev.2")),
        ({"Unique ID": "uid-1"}, ("dev.1", "dev.2")),
        ({"Unique ID": "uid-1", "Device": ""}, ("dev.1", "dev.2")),
        ({"Unique ID": "uid-1", "Device": "dev-u"}, ("dev.1", "dev.1")),
    ],
    ids=["no-unique-id", "empty-unique-id", "no-device", "empty-device",
         "same-part-id"],
)
def test_two_r2_units_without_a_full_identity_are_still_a_duplicate(tmp_path, attrs, parts):
    """The identity gate needs *all* of: one non-empty ``Unique ID``, one
    non-empty ``Device``, and different ``partId`` values. Any gap leaves two
    parts answering to one name, so the old ERROR stands and only the first
    placement's unit is in the model."""
    lines = _dual_unit_symbol()
    lines += _page(
        "page-1",
        None,
        _placement(parts[0], "R2", attrs, 0.0, symbol="sym-dual")
        + _placement(parts[1], "R2", attrs, 0.0, symbol="sym-dual"),
    )
    board = _single_board(tmp_path, lines)

    assert board.duplicate_designators == ["R2"]
    assert board.cross_page_designators == {}
    (finding,) = _findings(board)
    assert finding.rule_id == RULE_ID
    assert finding.severity == "ERROR"
    # the second unit is not merged: only the kept placement's own pins remain
    assert [pin.number for pin in board.components["R2"].pins] == ["1", "2"]


# --------------------------------------------------------------------------
# 6. manufacturing-output flags are not a designator exemption
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "flags",
    [
        {"AddIntoPcb": "false", "AddIntoBom": "false"},
        {"AddIntoPcb": "false"},
        {"AddIntoBom": "false"},
    ],
    ids=["both", "pcb-only", "bom-only"],
)
def test_manufacturing_output_flags_do_not_exempt_a_schematic_duplicate(tmp_path, flags):
    """A part excluded from PCB or BOM is still a part of the schematic
    netlist; two of them under one designator are still two parts under one
    name. The flags ride on the placements (asserted below from the parsed
    stream), and the ERROR is unchanged."""
    lines = _resistor_symbol()
    lines += _page(
        "page-1",
        None,
        _placement(
            "res.1", "R2",
            {"Unique ID": "uid-a", "Device": "dev-r", "Value": "10k", **flags}, 0.0,
        )
        + _placement(
            "res.1", "R2",
            {"Unique ID": "uid-b", "Device": "dev-r", "Value": "4k7", **flags}, 40.0,
        ),
    )
    path = _archive(tmp_path, lines)
    board = build_project_model(path).boards[0]

    assert board.duplicate_designators == ["R2"]
    (finding,) = _findings(board)
    assert finding.severity == "ERROR"
    assert "R2" in finding.message and "one page" in finding.message

    # The fixture really carried the flags on both placements; otherwise this
    # test would pass by testing nothing.
    text, _meta = load_epru_text(path)
    instances = _split_page(
        _iter_schematic_records(text, ParseStats(source=str(path)))
    ).instances
    assert len(instances) == 2
    for instance in instances:
        for key, value in flags.items():
            assert instance.attrs.get(key) == value, (key, instance.attrs)
