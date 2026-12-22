"""068Q2c CLI — `boardwise pcb power-loop` is an adapter over core.pcbpower.

The judgement lives in ``boardwise.core.pcbpower`` and its own test file owns
it; every assertion here is about one of the four things only the assembly
layer can get wrong:

* **the inputs**: the container is checked once, the boards come from
  ``review_units``, ``_select_unit`` picks exactly one board, and the selected
  board is read once;
* **the conditions file**: UTF-8 JSON object only — a repeated key, NaN/1e999,
  a non-object and a nonexistent file are refused instead of being measured;
* **the exit code**: 0 estimated, 2 partial, 3 refused with one stderr line and
  no stdout, while argparse keeps its own 2 for a usage error;
* **the board**: two synthetic boards with different main-loop widths are
  measured separately, and the three unmergeable projects (duplicate board
  uuid, ambiguous title, conflicting library copy) are refused without a
  selection.

The boards are the frozen 068Q1d streams (``nominal`` = 80 mil main trunk,
``main_neck`` = 20 mil) written as an ``.eprj3`` folder project; nothing here
reads a real project, the editor or the network.
"""

from __future__ import annotations

import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from boardwise import cli
from tools.review_quality_068_power_cases import SCENARIO, _stream

PREFIX = "boardwise pcb power-loop:"

#: The one sentinel used to *drop* a scenario key without spelling `None`.
_DROP = object()


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = cli.main(argv)
        except SystemExit as exit_code:  # argparse's own usage exit
            code = exit_code.code
    return code, out.getvalue(), err.getvalue()


def _project(root: Path, boards: dict[str, str]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    index = {
        "name": root.name,
        "format": "folder",
        "profile": {"schematics": {}, "sheets": {}, "pcbs": {}},
    }
    (root / f"{root.name}.eprj3").write_text(
        json.dumps(index, ensure_ascii=False), encoding="utf-8"
    )
    for relative, text in boards.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return root


def _conditions(directory: Path, payload: object, name: str = "conditions.json") -> Path:
    path = directory / name
    text = payload if isinstance(payload, str) else json.dumps(payload)
    path.write_text(text, encoding="utf-8")
    return path


def _scenario(**changes: object) -> dict:
    payload = {
        key: list(value) if isinstance(value, list) else value
        for key, value in SCENARIO.items()
    }
    for key, value in changes.items():
        if value is _DROP:
            payload.pop(key, None)
        else:
            payload[key] = value
    return payload


def _second_board(case: str = "main_neck", *, title: str = "PCB2") -> str:
    """The 20 mil board under its own document uuid and title."""
    return (
        _stream(case)
        .replace("pcb-068q1d", "pcb-alt")
        .replace("PCB1", title)
    )


@pytest.fixture()
def two_boards(tmp_path: Path) -> Path:
    """One ``.eprj3`` folder: PCB1 is the 80 mil nominal trunk, PCB2 the 20 mil neck."""
    return _project(
        tmp_path / "root",
        {
            "pcb/PCB1.epcb2": _stream("nominal"),
            "pcb/PCB2.epcb2": _second_board(),
        },
    )


def _power(project: Path, conditions: Path, *extra: str) -> tuple[int, str, str]:
    return _run(
        [
            "pcb",
            "power-loop",
            str(project),
            "--conditions",
            str(conditions),
            *extra,
        ]
    )


# ---------------------------------------------------------------------------
# the estimated answer, through the real CLI
# ---------------------------------------------------------------------------
def test_a_nominal_loop_estimates_and_exits_zero(two_boards: Path, tmp_path: Path) -> None:
    conditions = _conditions(tmp_path, _scenario())

    code, out, err = _power(two_boards, conditions, "--board", "PCB1")

    assert code == 0, err
    assert err == ""
    payload = json.loads(out)
    assert payload["schema"] == "boardwise.pcbPowerLoop/1"
    assert payload["state"] == "estimated"
    assert payload["gaps"] == []
    assert payload["source"] == {
        "container": ".eprj3",
        "boardCount": 2,
        "title": "PCB1",
        "uuid": None,
        "path": str(two_boards),
    }
    assert payload["loop"]["width_mil"] == 80.0
    assert payload["branch"]["width_mil"] == 8.0
    assert payload["dc"]["resistance_mohm"] > 0
    assert payload["dc"]["drop_mv"] is not None
    # The model's own limits travel with the answer, not only in the help text.
    assumptions = " ".join(payload["assumptions"])
    assert "20 °C" in assumptions
    assert "1.724e-8" in assumptions
    assert "NaN" not in out and "Infinity" not in out


def test_board_selection_measures_each_board_on_its_own(two_boards: Path, tmp_path: Path) -> None:
    conditions = _conditions(tmp_path, _scenario())

    measured: dict[str, float] = {}
    for title in ("PCB1", "PCB2"):
        code, out, err = _power(two_boards, conditions, "--board", title)
        assert code == 0, err
        payload = json.loads(out)
        assert payload["source"]["title"] == title
        measured[title] = payload["loop"]["width_mil"]

    # `_select_unit` returning 0 (the first board) would make PCB2 report 80.
    assert measured == {"PCB1": 80.0, "PCB2": 20.0}


# ---------------------------------------------------------------------------
# board selection refusals
# ---------------------------------------------------------------------------
def test_several_boards_without_a_selection_are_refused(
    two_boards: Path, tmp_path: Path
) -> None:
    conditions = _conditions(tmp_path, _scenario())

    code, out, err = _power(two_boards, conditions)

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)
    assert "--board" in err
    assert "PCB1" in err and "PCB2" in err


def test_an_unknown_board_is_refused(two_boards: Path, tmp_path: Path) -> None:
    conditions = _conditions(tmp_path, _scenario())

    code, out, err = _power(two_boards, conditions, "--board", "PCB9")

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)
    assert "matches no board" in err


def test_an_ambiguous_title_is_refused(tmp_path: Path) -> None:
    # Two documents with distinct uuids but the same PCB1 title: the uuid is
    # empty in a folder project, so the title matches two boards and must be
    # refused rather than resolved by position.
    project = _project(
        tmp_path / "ambiguous",
        {
            "pcb/PCB1.epcb2": _stream("nominal"),
            "pcb/PCB2.epcb2": _second_board(title="PCB1"),
        },
    )
    conditions = _conditions(tmp_path, _scenario())

    code, out, err = _power(project, conditions, "--board", "PCB1")

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)
    assert "matches 2 boards" in err


def test_a_duplicate_board_uuid_is_refused(tmp_path: Path) -> None:
    # The same PCB document exported twice is refused by the container reader
    # before any board is selected; nothing is reviewed twice.
    project = _project(
        tmp_path / "duplicate",
        {
            "pcb/PCB1.epcb2": _stream("nominal"),
            "pcb/PCB2.epcb2": _stream("main_neck"),
        },
    )
    conditions = _conditions(tmp_path, _scenario())

    code, out, err = _power(project, conditions)

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)
    assert "pcb-068q1d" in err


def test_a_conflicting_library_copy_is_refused(tmp_path: Path) -> None:
    # The second board carries the same footprint uuid with a different pad
    # width; merging would lay the first board out with the second's library.
    conflicting = _second_board().replace('"width":60.0', '"width":40.0')
    assert '"width":40.0' in conflicting, "the frozen footprint must spell 60.0"
    project = _project(
        tmp_path / "conflicting",
        {
            "pcb/PCB1.epcb2": _stream("nominal"),
            "pcb/PCB2.epcb2": conflicting,
        },
    )
    conditions = _conditions(tmp_path, _scenario())

    code, out, err = _power(project, conditions)

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)
    assert "fp-068q1" in err


# ---------------------------------------------------------------------------
# partial estimates and input refusals
# ---------------------------------------------------------------------------
def test_missing_current_keeps_a_partial_resistance(
    two_boards: Path, tmp_path: Path
) -> None:
    conditions = _conditions(tmp_path, _scenario(current_a=_DROP))

    code, out, err = _power(two_boards, conditions, "--board", "PCB1")

    assert code == 2, err
    payload = json.loads(out)
    assert payload["state"] == "partial"
    assert "current_a" in payload["gaps"]
    assert payload["dc"]["resistance_mohm"] is not None
    assert payload["dc"]["drop_mv"] is None
    assert payload["dc"]["loss_mw"] is None


@pytest.mark.parametrize(
    ("label", "text"),
    [
        ("invalid-json", '{"supply": ["J1.1", '),
        ("duplicate-key", '{"current_a": 3, "current_a": 4}'),
        ("negative", json.dumps(_scenario(current_a=-1))),
        ("not-an-object", "[1, 2, 3]"),
        ("nan", '{"current_a": NaN}'),
        ("overflow", '{"current_a": 1e999}'),
        ("sense-underflow", '{"sense_current_a": 1e-999}'),
    ],
)
def test_bad_conditions_are_refused_with_one_stderr_line(
    two_boards: Path, tmp_path: Path, label: str, text: str
) -> None:
    conditions = _conditions(tmp_path, text, name=f"{label}.json")

    code, out, err = _power(two_boards, conditions, "--board", "PCB1")

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)
    assert err.count("\n") == 1


def test_a_missing_conditions_file_is_refused(two_boards: Path, tmp_path: Path) -> None:
    missing = tmp_path / "not-there.json"

    code, out, err = _power(two_boards, missing, "--board", "PCB1")

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)
    assert "cannot be read" in err


def test_an_eprj2_file_is_refused_by_name(tmp_path: Path) -> None:
    board = tmp_path / "board.eprj2"
    board.write_text("{}", encoding="utf-8")
    conditions = _conditions(tmp_path, _scenario())

    code, out, err = _power(board, conditions)

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)
    assert ".eprj2" in err


def test_a_missing_conditions_flag_stays_a_usage_error(two_boards: Path) -> None:
    code, out, err = _run(["pcb", "power-loop", str(two_boards)])

    assert code == 2
    assert out == ""
    assert "usage" in err.lower()
