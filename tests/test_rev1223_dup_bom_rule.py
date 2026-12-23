"""1223: duplicate-designator rule reads per-placement assembly flags.

``duplicate_placement_flags`` is a parser-produced fact keyed by designator.
When two or more placements are explicitly unmounted (``Add into BOM`` is a
negated value, or ``Convert to PCB`` is a negated value) the repeated
designator is a drawing/parking issue, not an assembly clash: all unmounted is
INFO, mixed is WARN, and fitted/unknown copies keep the legacy ERROR.

Neutral synthetic records only (``BRD_A`` / ``R1`` / ``C1``).
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from boardwise.core.model import BoardModel, DesignModel
from boardwise.engines.review import run_review
from boardwise.parsers.schematic import build_schematic_model
from boardwise.rules.connectivity import DuplicateDesignators

RULE_ID = "conn-duplicate-designators"
BOM = "Add into BOM"
CONVERT = "Convert to PCB"
LEGACY_SAME = (
    "{ref} is used by more than one placed part on one page; "
    "the model kept the first placement"
)
_ABSENT = object()


def _pl(page: str = "p1", *, bom: object = _ABSENT, pcb: object = _ABSENT) -> dict:
    """One parser-shaped placement fact item (five fixed keys)."""
    return {
        "page": page,
        "has_add_into_bom": bom is not _ABSENT,
        "add_into_bom": None if bom is _ABSENT else bom,
        "has_convert_to_pcb": pcb is not _ABSENT,
        "convert_to_pcb": None if pcb is _ABSENT else pcb,
    }


def _model(*, duplicates=(), cross: dict | None = None) -> DesignModel:
    model = DesignModel()
    model.duplicate_designators = list(duplicates)
    model.cross_page_designators = dict(cross or {})
    return model


def _same_page_legacy_error(ref: str = "R1") -> str:
    return LEGACY_SAME.format(ref=ref)


def test_without_flags_or_short_flag_list_keeps_legacy_error():
    for flags in (
        {},
        None,
        {"R1": []},
        {"R1": [_pl("p1", bom="no")]},
        {"R9": [_pl("p1", bom="no"), _pl("p1", bom="no")]},
    ):
        model = _model(duplicates=["R1"])
        model.duplicate_placement_flags = flags  # type: ignore[assignment]
        rows = DuplicateDesignators()._rows(model)
        assert [(o.subject, s) for o, s in rows] == [("R1", "ERROR")]
        outcome, severity = rows[0]
        assert severity == "ERROR" and outcome.state == "VIOLATION"
        assert outcome.subject == "R1"
        assert outcome.message == _same_page_legacy_error()
        assert outcome.evidence == ["duplicate designator R1"]


def test_cross_page_without_flags_keeps_legacy_error():
    model = _model(cross={"R24": ["pageA", "pageB"]})
    (finding,) = DuplicateDesignators().check(model)
    assert finding.severity == "ERROR"
    assert finding.message == (
        "R24 is placed once on each of 2 pages of one board (pageA、pageB); "
        "one netlist holds the name twice, so the model kept the first placement"
    )
    assert finding.evidence == ["designator R24 on 2 pages: pageA, pageB"]
    assert finding.target is not None and finding.target.component_ref == "R24"


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (_pl("p1", bom="no"), _pl("p1", bom="no", pcb="yes")),
        (_pl("p1", pcb=False), _pl("p1", pcb=" false ")),
        (_pl("p1", bom=" FALSE "), _pl("p1", bom="No")),
        (_pl("p1", bom=False), _pl("p1", bom="false")),
        (_pl("p1", bom="no"), _pl("p1", pcb=" false ")),
    ],
)
def test_all_explicitly_unmounted_is_info(first, second):
    model = _model(duplicates=["C1"])
    model.duplicate_placement_flags = {"C1": [first, second]}
    findings = DuplicateDesignators().check(model)
    assert len(findings) == 1
    (finding,) = findings
    assert finding.severity == "INFO"
    assert finding.target is not None and finding.target.component_ref == "C1"
    assert "has 2 placements" in finding.message
    assert "all of them explicitly declare" in finding.message
    assert "not in the BOM or not converted to PCB" in finding.message
    assert "parked / non-mounted" in finding.message
    assert "not a board-assembly clash" in finding.message
    # The parser's truncation fact stays disclosed: this is not full proof.
    assert "net.pins" in finding.message
    assert "unproven_nets" in finding.message
    assert "not fully proven" in finding.message
    assert len(finding.evidence) == 2
    assert all("Add into BOM=" in e and "Convert to PCB=" in e for e in finding.evidence)
    assert all("page p1" in e for e in finding.evidence)
    (outcome,) = DuplicateDesignators().outcomes(model)
    assert outcome.state == "VIOLATION"
    assert outcome.subject == "C1"
    assert outcome.message == finding.message
    assert outcome.evidence == finding.evidence


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (_pl("p1", bom="no"), _pl("p1", bom="yes")),
        (_pl("p1", bom="no"), _pl("p1")),
        (_pl("p1", pcb="false"), _pl("p1")),
        (_pl("p1", bom=""), _pl("p1", bom="no")),
        (_pl("p1", bom="no"), _pl("p1", bom="yes", pcb="no")),
    ],
)
def test_mixed_unmounted_is_warn(first, second):
    model = _model(duplicates=["C1"])
    model.duplicate_placement_flags = {"C1": [first, second]}
    (finding,) = DuplicateDesignators().check(model)
    assert finding.severity == "WARN"
    assert finding.severity != "ERROR" and finding.severity != "INFO"
    assert finding.target is not None and finding.target.component_ref == "C1"
    assert "has 2 placements" in finding.message
    assert "1 of 2 explicitly declare" in finding.message
    assert "non-mounted / parked" in finding.message
    assert "Add into BOM" in finding.message
    assert "net.pins" in finding.message and "unproven_nets" in finding.message
    assert len(finding.evidence) == 2
    (outcome,) = DuplicateDesignators().outcomes(model)
    assert outcome.state == "VIOLATION" and outcome.subject == "C1"


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (_pl("p1", bom="yes", pcb="yes"), _pl("p1", bom="yes", pcb="yes")),
        (_pl("p1", bom=True), _pl("p1", bom=True)),
        (_pl("p1", bom="true"), _pl("p1", bom="true")),
        (_pl("p1"), _pl("p1")),
        (_pl("p1", bom="yes"), _pl("p1")),
        (_pl("p1", bom=""), _pl("p1", bom="")),
        (_pl("p1", bom="yes", pcb="no"), _pl("p1", bom="yes", pcb="no")),
        (_pl("p1", bom=True, pcb=False), _pl("p1", bom=True, pcb=False)),
    ],
)
def test_all_fitted_unknown_or_conflicting_is_error(first, second):
    model = _model(duplicates=["R1"])
    model.duplicate_placement_flags = {"R1": [first, second]}
    (finding,) = DuplicateDesignators().check(model)
    assert finding.severity == "ERROR"
    assert finding.message == _same_page_legacy_error()
    assert finding.evidence == ["duplicate designator R1"]
    assert finding.target is not None and finding.target.component_ref == "R1"


def test_conflicting_flags_are_not_treated_as_explicitly_unmounted():
    # Add into BOM=yes together with Convert to PCB=no is contradictory: the
    # positive BOM declaration blocks "explicitly unmounted", so this copy is
    # not silently exempted. With one truly unmounted copy the pair is WARN.
    model = _model(duplicates=["C1"])
    model.duplicate_placement_flags = {
        "C1": [_pl("p1", bom="yes", pcb="no"), _pl("p1", bom="no")],
    }
    (finding,) = DuplicateDesignators().check(model)
    assert finding.severity == "WARN"
    assert finding.severity != "INFO"
    # Two contradictory copies are still the legacy ERROR.
    model.duplicate_placement_flags = {
        "C1": [
            _pl("p1", bom="yes", pcb="no"),
            _pl("p1", bom=True, pcb=False),
        ],
    }
    (finding,) = DuplicateDesignators().check(model)
    assert finding.severity == "ERROR"
    assert finding.message == (
        "C1 is used by more than one placed part on one page; "
        "the model kept the first placement"
    )


def test_empty_string_is_not_an_explicit_negative():
    model = _model(duplicates=["C1"])
    model.duplicate_placement_flags = {
        "C1": [_pl("p1", bom=""), _pl("p1", bom="no")],
    }
    (finding,) = DuplicateDesignators().check(model)
    assert finding.severity == "WARN"
    assert finding.severity != "INFO"
    model.duplicate_placement_flags = {
        "C1": [_pl("p1", bom=""), _pl("p1", bom="")],
    }
    (finding,) = DuplicateDesignators().check(model)
    assert finding.severity == "ERROR"


def test_cross_page_duplicate_uses_the_same_three_tiers():
    cases = (
        ([_pl("p1", bom="no"), _pl("p2", bom="no")], "INFO"),
        ([_pl("p1", bom="no"), _pl("p2", bom="yes")], "WARN"),
        ([_pl("p1", bom="yes"), _pl("p2", bom="yes")], "ERROR"),
    )
    for flags, expected in cases:
        model = _model(cross={"C1": ["p1", "p2"]})
        model.duplicate_placement_flags = {"C1": flags}
        (finding,) = DuplicateDesignators().check(model)
        assert finding.severity == expected
        assert finding.target is not None and finding.target.component_ref == "C1"
        if expected == "ERROR":
            assert "placed once on each of 2 pages of one board" in finding.message
            assert finding.evidence == ["designator C1 on 2 pages: p1, p2"]


def test_clean_board_still_returns_the_single_ok_row():
    model = _model()
    assert DuplicateDesignators().check(model) == []
    (outcome,) = DuplicateDesignators().outcomes(model)
    assert outcome.state == "OK"
    assert outcome.subject == "designator uniqueness"
    assert outcome.message == "all 0 designators are unique on this board"


def test_cross_board_names_are_ignored_even_when_flags_are_filled():
    board = BoardModel()
    board.cross_board_designators = {"C1": ["BoardA", "BoardB"]}
    board.duplicate_placement_flags = {
        "C1": [_pl("p1", bom="no"), _pl("p2", bom="no")],
    }
    assert board.duplicate_designators == []
    assert board.cross_page_designators == {}
    assert DuplicateDesignators().check(board) == []
    rows = DuplicateDesignators()._rows(board)
    assert [(o.subject, s) for o, s in rows] == [("designator uniqueness", None)]
    (outcome,) = DuplicateDesignators().outcomes(board)
    assert outcome.state == "OK"
    assert "on this board" in outcome.message
    assert "C1" not in outcome.message


# ------------------------------------------------------- parser -> rule e2e


def _record(
    type_: str,
    *,
    ticket: int,
    id: str | None = None,
    body: dict | None = None,
) -> str:
    envelope: dict = {"type": type_, "ticket": ticket}
    if id is not None:
        envelope["id"] = id
    text = json.dumps(envelope)
    return f"{text}|||" if body is None else f"{text}||{json.dumps(body)}|"


def _part(uid: str, ticket: int, *, x: float = 0.0) -> str:
    return _record(
        "COMPONENT",
        ticket=ticket,
        id=uid,
        body={
            "partId": "C0603.1",
            "x": x,
            "y": 0.0,
            "rotation": 0,
            "isMirror": False,
            "zIndex": 5,
        },
    )


def _attr(uid: str, parent: str, key: str, value: str, *, ticket: int) -> str:
    return _record(
        "ATTR",
        ticket=ticket,
        id=uid,
        body={"parentId": parent, "key": key, "value": value},
    )


def _device(uuid: str, title: str, attributes: dict) -> list[str]:
    return [
        _record(
            "DOCHEAD",
            ticket=0,
            body={"docType": "DEVICE", "uuid": uuid, "editVersion": "3.2.186"},
        ),
        _record(
            "META",
            ticket=0,
            id=f"meta-{uuid}",
            body={"title": title, "docType": 20, "attributes": attributes},
        ),
    ]


def _page_head(uuid: str) -> list[str]:
    return [
        _record("DOCHEAD", ticket=0, body={"docType": "SCH_PAGE", "uuid": uuid}),
        _record(
            "CANVAS",
            ticket=0,
            id=f"canvas-{uuid}",
            body={"originX": 0, "originY": 0, "unit": "0.01inch"},
        ),
    ]


def _placement(
    prefix: str,
    index: int,
    *,
    x: float,
    designator: str,
    device: str,
    ticket: int,
    value: str | None = None,
    extra: list[tuple[str, str]] | None = None,
) -> tuple[list[str], int]:
    uid = f"{prefix}-c{index}"
    lines = [_part(uid, ticket, x=x)]
    ticket += 1
    attrs: list[tuple[str, str]] = [
        ("Designator", designator),
        ("Device", device),
    ]
    if value is not None:
        attrs.append(("Value", value))
    attrs += list(extra or [])
    for pos, (key, val) in enumerate(attrs):
        lines.append(
            _attr(
                f"{prefix}-a{index}-{pos}-{key.replace(' ', '_')}",
                uid,
                key,
                val,
                ticket=ticket,
            )
        )
        ticket += 1
    return lines, ticket


def _write_epro2(directory: Path, name: str, lines: list[str]) -> Path:
    path = directory / name
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("synth.epru", "\n".join(lines) + "\n")
        archive.writestr("project2.json", json.dumps({"title": "BRD_A"}))
    return path


def _same_page_two_copies(
    directory: Path,
    name: str,
    first_extra: list[tuple[str, str]],
    second_extra: list[tuple[str, str]],
) -> Path:
    lines = _device(
        "dev-main",
        "C-0603",
        {"Designator": "C?", "Name": "C-0603"},
    )
    lines += _page_head("p1")
    ticket = 10
    for index, (x, value, extra) in enumerate(
        (
            (0.0, "1u", first_extra),
            (50.0, "2u", second_extra),
        )
    ):
        chunk, ticket = _placement(
            "c",
            index,
            x=x,
            designator="C1",
            device="dev-main",
            ticket=ticket,
            value=value,
            extra=extra,
        )
        lines += chunk
    return _write_epro2(directory, name, lines)


@pytest.mark.parametrize(
    ("first_extra", "second_extra", "expected", "file_name"),
    [
        (
            [(BOM, "yes")],
            [(BOM, "no"), (CONVERT, "no")],
            "WARN",
            "dup_warn.epro2",
        ),
        (
            [(BOM, "no"), (CONVERT, "yes")],
            [(BOM, "no"), (CONVERT, "yes")],
            "INFO",
            "dup_info.epro2",
        ),
        ([], [], "ERROR", "dup_error.epro2"),
    ],
    ids=["A-mixed", "B-all-no", "C-both-default"],
)
def test_real_parser_flags_reach_check_and_run_review(
    tmp_path, first_extra, second_extra, expected, file_name
):
    path = _same_page_two_copies(
        tmp_path, file_name, first_extra, second_extra
    )
    model = build_schematic_model(path)
    assert model.duplicate_designators == ["C1"]
    assert list(model.duplicate_placement_flags) == ["C1"]
    flags = model.duplicate_placement_flags["C1"]
    assert len(flags) == 2
    assert [item["page"] for item in flags] == ["p1", "p1"]
    if expected == "WARN":
        assert flags[0]["add_into_bom"] == "yes"
        assert flags[1]["add_into_bom"] == "no"
        assert flags[1]["convert_to_pcb"] == "no"
    elif expected == "INFO":
        assert [item["add_into_bom"] for item in flags] == ["no", "no"]
        assert all(item["has_add_into_bom"] for item in flags)
    else:
        assert all(item["has_add_into_bom"] is False for item in flags)
        assert all(item["has_convert_to_pcb"] is False for item in flags)

    findings = [
        finding
        for finding in DuplicateDesignators().check(model)
        if finding.rule_id == RULE_ID
    ]
    assert [finding.severity for finding in findings] == [expected]
    assert findings[0].target is not None
    assert findings[0].target.component_ref == "C1"
    reviewed = [
        finding
        for finding in run_review(model)
        if finding.rule_id == RULE_ID
    ]
    assert [finding.severity for finding in reviewed] == [expected]
    assert reviewed[0].message == findings[0].message
