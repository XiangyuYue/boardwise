"""068Q2d CLI — `boardwise pcb net-clearance` is an adapter over engines.pcbspacing.

The judgement lives in ``boardwise.engines.pcbspacing`` and its own test file
owns it; every assertion here is about what only the assembly layer can get
wrong:

* **the inputs**: the container is checked once, the boards come from
  ``review_units``, ``_select_unit`` picks exactly one board, and the selected
  board is read once; the two net names reach the engine unchanged;
* **the two JSON files**: a repeated key, NaN/1e999, a non-object and a missing
  file are refused, and a table that is not ``boardwise.safetyGap/1`` is
  refused before the engine sees it;
* **the exit code**: 0 measured, 2 partial, 3 refused with one stderr line and
  no stdout, while argparse keeps its own 2 for a usage error;
* **the board**: two synthetic boards with different pad positions are measured
  separately, and the three unmergeable projects (duplicate board uuid,
  ambiguous title, conflicting library copy) are refused without a selection.

The boards are 068Q1e's own synthetic streams (``nominal``: the 2 mil pair,
``moved``: 8 mil) written as an ``.eprj3`` folder project; nothing here reads a
real project, the editor, the network or the holdout set.
"""

from __future__ import annotations

import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from boardwise import cli
from tools.review_quality_068_pcb import _footprint_document
from tools.review_quality_068_spacing_cases import (
    _board_document,
    _states,
    _write_archive,
)

PREFIX = "boardwise pcb net-clearance:"
SCHEMA = "boardwise.pcbNetClearance/1"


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


def _stream(case: str) -> str:
    """One 068Q1e synthetic board document plus its single-pad library."""
    pads, _data = _states()[case]
    return _board_document(pads) + _footprint_document()


def _second_board(case: str = "moved", *, title: str = "PCB2") -> str:
    """The same stream under its own document uuid and title."""
    return _stream(case).replace("pcb-068q1e", "pcb-alt").replace("PCB1", title)


@pytest.fixture()
def two_boards(tmp_path: Path) -> Path:
    """One ``.eprj3`` folder: PCB1 is the 2 mil pair, PCB2 the 8 mil pair."""
    return _project(
        tmp_path / "root",
        {
            "pcb/PCB1.epcb2": _stream("nominal"),
            "pcb/PCB2.epcb2": _second_board(),
        },
    )


def _json_file(directory: Path, payload: object, name: str) -> Path:
    path = directory / name
    text = payload if isinstance(payload, str) else json.dumps(payload)
    path.write_text(text, encoding="utf-8")
    return path


def _clearance(project: Path, *extra: object) -> tuple[int, str, str]:
    argv = [
        "pcb",
        "net-clearance",
        str(project),
        "--net-a",
        "HV",
        "--net-b",
        "LV",
    ]
    argv += [str(item) for item in extra]
    return _run(argv)


# ---------------------------------------------------------------------------
# the measured answer, through the real CLI
# ---------------------------------------------------------------------------
def test_a_nominal_pair_measures_and_exits_zero(two_boards: Path) -> None:
    code, out, err = _clearance(two_boards, "--board", "PCB1")

    assert code == 0, err
    assert err == ""
    payload = json.loads(out)
    assert payload["schema"] == SCHEMA
    assert payload["state"] == "measured"
    assert payload["source"] == {
        "container": ".eprj3",
        "boardCount": 2,
        "title": "PCB1",
        "uuid": None,
        "path": str(two_boards),
    }
    same = payload["same"]
    assert same["pair"] == ["J1.1", "J3.1"]
    assert same["points"] == [[30, 0], [32, 0]]
    assert same["layers"] == [[1], [1]]
    assert same["shared"] == [1]
    assert same["mil"] == 2
    assert same["overlap"] is False
    # The projection is the same measurement without the layer identity; on a
    # same-layer pair it must not silently replace `same`.
    assert payload["projection"] == same
    assert payload["screen"]["status"] == "not_requested"
    assert payload["ipc"]["status"] == "not_requested"
    assert "NaN" not in out and "Infinity" not in out


def test_board_selection_measures_each_board_on_its_own(two_boards: Path) -> None:
    measured: dict[str, tuple[int, list[str]]] = {}
    for title in ("PCB1", "PCB2"):
        code, out, err = _clearance(two_boards, "--board", title)
        assert code == 0, err
        payload = json.loads(out)
        assert payload["source"]["title"] == title
        measured[title] = (payload["same"]["mil"], payload["same"]["pair"])

    # `_select_unit` returning 0 (the first board) would make PCB2 report 2 mil
    # between J1.1 and J3.1 instead of 8 mil between J2.1 and J4.1.
    assert measured == {"PCB1": (2, ["J1.1", "J3.1"]), "PCB2": (8, ["J2.1", "J4.1"])}


# ---------------------------------------------------------------------------
# partial evidence
# ---------------------------------------------------------------------------
def test_a_missing_conditions_field_leaves_the_screen_pending(
    two_boards: Path, tmp_path: Path
) -> None:
    # The caller asked for the screen but left one required product condition
    # out: the measurement stands, the screening does not, so exit 2.
    conditions = _json_file(tmp_path, _states()["no_insulation"][1], "conditions.json")
    table = _json_file(tmp_path, {
        "schema": "boardwise.safetyGap/1", "source": "development only",
        "groupA": ["HV"], "groupB": ["LV"], "minimumMm": 0.127,
    }, "gap.json")

    code, out, err = _clearance(
        two_boards, "--board", "PCB1", "--conditions", conditions, "--safety-gap", table
    )

    assert code == 2, err
    payload = json.loads(out)
    assert payload["state"] == "partial"
    assert payload["screen"]["status"] == "pending"
    assert payload["screen"]["check"] is None
    assert payload["screen"]["minimumMm"] == 0.127
    assert payload["screen"]["source"] == "development only"
    assert payload["missing_conditions"] == ["insulationType"]
    assert payload["ipc"]["status"] == "WARN"
    # The measurement evidence still travels with the partial answer.
    assert payload["same"]["mil"] == 2


def test_a_table_without_conditions_cannot_issue_a_pass(two_boards: Path, tmp_path: Path) -> None:
    table = _json_file(tmp_path, {
        "schema": "boardwise.safetyGap/1", "source": "development only",
        "groupA": ["HV"], "groupB": ["LV"], "minimumMm": 0.127,
    }, "gap.json")
    code, out, err = _clearance(two_boards, "--board", "PCB2", "--safety-gap", table)
    assert code == 2 and not err
    payload = json.loads(out)
    assert payload["same"]["mil"] == 8
    assert payload["screen"]["status"] == "pending"
    assert payload["screen"]["check"] is None
    assert set(payload["missing_conditions"]) == {
        "workingVoltageV", "pollutionDegree", "altitudeM", "insulationType",
    }


def test_a_cross_layer_pair_has_no_same_layer_point(tmp_path: Path) -> None:
    # Both nets sit on different layers only: no same-layer edge exists, so the
    # answer is partial even though a projection can be measured.
    archive = tmp_path / "cross_only.epro2"
    _write_archive(archive, _states()["cross_only"][0])

    code, out, err = _clearance(archive)

    assert code == 2, err
    payload = json.loads(out)
    assert payload["state"] == "partial"
    assert payload["same"] is None
    assert payload["projection"]["mil"] == 0
    assert payload["projection"]["shared"] == []


def test_the_adapter_maps_a_partial_state_to_exit_two(
    two_boards: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Adapter contract only: the engine's own partial answers are the engine's
    # test. This pins that a `partial` state is not printed as exit 0 and that
    # the adapter passes the caller's nets and envelope through unchanged.
    from boardwise.engines import pcbspacing

    seen: dict[str, object] = {}

    def fake(board, net_a, net_b, *, conditions=None, table=None, source=None):
        seen.update(net_a=net_a, net_b=net_b, conditions=conditions, table=table)
        seen["source"] = dict(source or {})
        return {
            "schema": SCHEMA,
            "state": "partial",
            "same": None,
            "projection": None,
            "screen": {"status": "pending"},
            "ipc": {"status": "silent"},
            "source": source,
        }

    monkeypatch.setattr(pcbspacing, "analyze_net_clearance", fake)

    code, out, err = _clearance(two_boards, "--board", "PCB1")

    assert code == 2, err
    assert json.loads(out)["state"] == "partial"
    assert seen["net_a"] == "HV" and seen["net_b"] == "LV"
    assert seen["conditions"] is None and seen["table"] is None
    assert seen["source"]["boardCount"] == 2 and seen["source"]["title"] == "PCB1"


# ---------------------------------------------------------------------------
# board selection refusals
# ---------------------------------------------------------------------------
def test_several_boards_without_a_selection_are_refused(two_boards: Path) -> None:
    code, out, err = _clearance(two_boards)

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)
    assert "--board" in err
    assert "PCB1" in err and "PCB2" in err


def test_an_unknown_board_is_refused(two_boards: Path) -> None:
    code, out, err = _clearance(two_boards, "--board", "PCB9")

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)
    assert "matches no board" in err


def test_an_ambiguous_title_is_refused(tmp_path: Path) -> None:
    project = _project(
        tmp_path / "ambiguous",
        {
            "pcb/PCB1.epcb2": _stream("nominal"),
            "pcb/PCB2.epcb2": _second_board(title="PCB1"),
        },
    )

    code, out, err = _clearance(project, "--board", "PCB1")

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)
    assert "matches 2 boards" in err


def test_a_duplicate_board_uuid_is_refused(tmp_path: Path) -> None:
    # The same document exported twice is refused by the container reader
    # before any board is selected; nothing is measured twice.
    project = _project(
        tmp_path / "duplicate",
        {
            "pcb/PCB1.epcb2": _stream("nominal"),
            "pcb/PCB2.epcb2": _stream("moved"),
        },
    )

    code, out, err = _clearance(project)

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)
    assert "pcb-068q1e" in err


def test_a_conflicting_library_copy_is_refused(tmp_path: Path) -> None:
    # The second board carries the same footprint uuid with a different pad
    # width; merging would measure the first board with the second's library.
    conflicting = _second_board().replace('"width":60.0', '"width":40.0')
    assert '"width":40.0' in conflicting, "the frozen footprint must spell 60.0"
    project = _project(
        tmp_path / "conflicting",
        {"pcb/PCB1.epcb2": _stream("nominal"), "pcb/PCB2.epcb2": conflicting},
    )

    code, out, err = _clearance(project)

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)
    assert "fp-068q1" in err


# ---------------------------------------------------------------------------
# the two JSON inputs
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("label", "text"),
    [
        ("invalid-json", '{"workingVoltageV": 19,'),
        ("duplicate-key", '{"workingVoltageV": 19, "workingVoltageV": 24}'),
        ("not-an-object", "[19, 2]"),
        ("nan", '{"workingVoltageV": NaN}'),
    ],
)
def test_bad_conditions_are_refused_with_one_stderr_line(
    two_boards: Path, tmp_path: Path, label: str, text: str
) -> None:
    conditions = _json_file(tmp_path, text, f"{label}.json")

    code, out, err = _clearance(
        two_boards, "--board", "PCB1", "--conditions", conditions
    )

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)
    assert err.count("\n") == 1


@pytest.mark.parametrize(
    ("label", "payload"),
    [
        ("invalid-json", '{"schema": "boardwise.safetyGap/1",'),
        ("wrong-schema", {"schema": "boardwise.safetySelection/1", "minimumMm": 0.127}),
    ],
)
def test_a_bad_safety_gap_table_is_refused(
    two_boards: Path, tmp_path: Path, label: str, payload: object
) -> None:
    table = _json_file(tmp_path, payload, f"{label}.json")

    code, out, err = _clearance(
        two_boards, "--board", "PCB1", "--safety-gap", table
    )

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)


def test_a_missing_conditions_file_is_refused(two_boards: Path, tmp_path: Path) -> None:
    missing = tmp_path / "not-there.json"

    code, out, err = _clearance(
        two_boards, "--board", "PCB1", "--conditions", missing
    )

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)
    assert "cannot be read" in err


def test_an_explicitly_empty_option_is_refused(two_boards: Path) -> None:
    # `--conditions ""` is a caller error, not the same thing as omitting it.
    code, out, err = _clearance(two_boards, "--board", "PCB1", "--conditions", "")

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)
    assert "--conditions is empty" in err


def test_an_empty_net_name_is_refused(two_boards: Path) -> None:
    code, out, err = _run(
        [
            "pcb",
            "net-clearance",
            str(two_boards),
            "--net-a",
            "",
            "--net-b",
            "LV",
            "--board",
            "PCB1",
        ]
    )

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)
    assert "--net-a" in err


def test_an_eprj2_file_is_refused_by_name(tmp_path: Path) -> None:
    board = tmp_path / "board.eprj2"
    board.write_text("{}", encoding="utf-8")

    code, out, err = _clearance(board)

    assert code == 3
    assert out == ""
    assert err.startswith(PREFIX)
    assert ".eprj2" in err


def test_a_missing_net_flag_stays_a_usage_error(two_boards: Path) -> None:
    code, out, err = _run(["pcb", "net-clearance", str(two_boards), "--net-a", "HV"])

    assert code == 2
    assert out == ""
    assert "usage" in err.lower()
