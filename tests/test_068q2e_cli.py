"""068Q2e CLI controls: the opt-in protection question, asked of the real command.

Every netlist and condition comes from
``tools.review_quality_068_protection_cases.write_cases`` (the Q1f sixteen
single-variable samples, written into ``tmp_path``), and every answer comes from
``boardwise.cli.main(["review-net", ...])`` — the public command, not the engine
helper. What is pinned:

1. The four old questions answer exactly as before: same schema, the same
   ``none`` reading from J1.1 to U1.1, and none of the protection keys leak
   into their document.
2. ``--protection`` alone is legal and answers ``boardwise.protectionPaths/1``;
   the requested ``--single-open`` roster comes back as given, order included.
3. An explicit open is not swallowed: asking for F1 must change U1.1's own
   reading, so a command that forwards nothing (or an engine that ignores the
   roster) is red.
4. A stated gap is ``partial`` and exit 2, never a clean ``assessed``.
5. Refusals — mixed questions, a stray ``--single-open``, a blank value, a
   non-``.enet`` file, repeated JSON keys, a repeated designator or pin number, a
   non-string net, and a malformed pin reference — exit without stdout: 3 for an
   input the command will not read, 2 for parameter misuse, never a traceback.

Nothing here reads a real project, the network, or the editor.
"""

from __future__ import annotations

import copy
import io
import json
from contextlib import redirect_stderr, redirect_stdout

import pytest

from boardwise import cli
from tools.review_quality_068_protection_cases import write_cases

#: The Q1f roster, in the order the six independent opens are stated.
SIX = ("F1", "R1", "R2", "R3", "R4", "JP1")
LOAD_PINS = {"U1.1", "U2.1"}
COVERAGES = frozenset(("series", "bypass", "absent", "unknown"))
PARTIAL_CASES = ("missing_role", "unknown_fuse", "missing_load", "bypass_unknown_fuse", "unknown_branch", "unknown_bypass")


# ---------------------------------------------------------------------------
# running the public command
# ---------------------------------------------------------------------------
def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


@pytest.fixture()
def cases(tmp_path):
    directory = tmp_path / "inputs"
    write_cases(directory)
    return directory


def _netlist(cases) -> dict:
    return json.loads((cases / "nominal.enet").read_text(encoding="utf-8"))


def _condition(cases) -> dict:
    return json.loads((cases / "nominal.json").read_text(encoding="utf-8"))


def _write(tmp_path, name: str, data) -> str:
    path = tmp_path / name
    if isinstance(data, str):
        path.write_text(data, encoding="utf-8")
    else:
        path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def _protect(cases, name: str, *extra: str) -> tuple[int, str, str]:
    return _run(
        [
            "review-net",
            str(cases / f"{name}.enet"),
            "--protection",
            str(cases / f"{name}.json"),
            *extra,
        ]
    )


def _six_opens() -> list[str]:
    return [flag for part in SIX for flag in ("--single-open", part)]


# ---------------------------------------------------------------------------
# the old four questions, unchanged
# ---------------------------------------------------------------------------
def test_four_queries_are_unchanged(cases):
    code, out, err = _run(
        ["review-net", str(cases / "nominal.enet"), "--from", "J1.1", "--to", "U1.1"]
    )
    assert code == 0 and not err
    body = json.loads(out)
    assert body["schema"] == "boardwise.netQuery/1"
    assert body["kind"] == "connectionExplanation"
    assert body["relation"] == "none"
    assert "loads" not in body and "singleOpens" not in body

    code, out, err = _run(["review-net", str(cases / "nominal.enet"), "--summary"])
    assert code == 0 and not err
    body = json.loads(out)
    assert body["schema"] == "boardwise.netQuery/1"
    assert body["kind"] == "circuitSummary"
    assert body["counts"]["parts"] == 10


# ---------------------------------------------------------------------------
# the protection question
# ---------------------------------------------------------------------------
def test_protection_without_selector_is_assessed(cases):
    code, out, err = _protect(cases, "nominal")
    assert code == 0, err
    assert not err
    body = json.loads(out)
    assert body["schema"] == "boardwise.protectionPaths/1"
    assert body["state"] == "assessed"
    assert body["spec"] == _condition(cases)
    assert body["singleOpens"] == [*SIX, "C1"]
    assert set(body["loads"]) == LOAD_PINS
    assert "gaps" in body and "limitations" in body
    for load in body["loads"].values():
        assert load["coverage"] in COVERAGES
        assert isinstance(load["gaps"], list)


def test_explicit_six_opens_are_kept(cases):
    code, out, err = _protect(cases, "nominal", *_six_opens())
    assert code == 0, err
    assert not err
    body = json.loads(out)
    assert body["schema"] == "boardwise.protectionPaths/1"
    assert body["state"] == "assessed"
    assert list(body["singleOpens"]) == list(SIX)
    assert set(body["loads"]) == LOAD_PINS


def test_explicit_open_changes_that_loads_reading(cases):
    code, plain_out, err = _protect(cases, "nominal")
    assert code == 0, err
    code, out, err = _protect(cases, "nominal", "--single-open", "F1")
    assert code == 0, err
    plain = json.loads(plain_out)["loads"]["U1.1"]
    opened = json.loads(out)["loads"]["U1.1"]
    # Opening F1 is not a bit of prose: it must reach this load's own reading.
    assert set(plain["faults"]) == {*SIX, "C1"}
    assert opened["faults"] == {"F1": plain["faults"]["F1"]}
    assert opened["faults"]["F1"]["impact"] == "lost"
    assert list(json.loads(out)["singleOpens"] or []) == ["F1"]


@pytest.mark.parametrize("case", PARTIAL_CASES)
def test_a_stated_gap_is_partial(cases, case):
    code, out, err = _protect(cases, case, *_six_opens())
    assert code == 2, err
    assert not err
    body = json.loads(out)
    assert body["schema"] == "boardwise.protectionPaths/1"
    assert body["state"] == "partial"
    assert list(body["singleOpens"]) == list(SIX)
    assert body["gaps"], "a partial document must state at least one gap"


# ---------------------------------------------------------------------------
# refusals: parameter misuse exits 2, an unreadable input exits 3
# ---------------------------------------------------------------------------
def test_stray_single_open_is_refused(cases):
    code, out, err = _run(
        ["review-net", str(cases / "nominal.enet"), "--single-open", "F1"]
    )
    assert code == 2
    assert not out
    assert "--protection" in err and "Traceback" not in err


def test_blank_single_open_is_refused(cases):
    code, out, err = _protect(cases, "nominal", "--single-open", "")
    assert code == 2
    assert not out
    assert "--single-open" in err and "Traceback" not in err


def test_blank_protection_path_is_refused(cases):
    code, out, err = _run(
        ["review-net", str(cases / "nominal.enet"), "--protection", ""]
    )
    assert code == 2
    assert not out
    assert "--protection" in err and "Traceback" not in err


@pytest.mark.parametrize(
    ("flags", "named"),
    [
        (("--summary",), "--summary"),
        (("--net", "A"), "--net"),
        (("--part", "F1"), "--part"),
        (("--from", "J1.1"), "--from/--to"),
        (("--source-id", "inst"), "--source-id"),
        (("--source-id", " "), "--source-id"),
        (("--to", "U2.1"), "--from/--to"),
        (("--from-source-id", "inst"), "--from-source-id"),
        (("--to-source-id", "inst"), "--to-source-id"),
        (("--board", "board-uuid"), "--board"),
    ],
)
def test_mixing_the_four_questions_is_refused(cases, flags, named):
    code, out, err = _run(
        ["review-net", str(cases / "nominal.enet"), "--protection",
         str(cases / "nominal.json"), *flags]
    )
    assert code == 2
    assert not out
    assert named in err and "cannot be combined" in err
    assert "Traceback" not in err


def test_a_non_enet_file_is_refused(tmp_path, cases):
    path = tmp_path / "netlist.json"
    path.write_bytes((cases / "nominal.enet").read_bytes())
    code, out, err = _run(
        ["review-net", str(path), "--protection", str(cases / "nominal.json")]
    )
    assert code == 3
    assert not out
    assert ".enet" in err and "Traceback" not in err


def test_repeated_designator_is_refused(tmp_path, cases):
    data = _netlist(cases)
    data["components"]["R1X"] = copy.deepcopy(data["components"]["R1"])
    netlist = _write(tmp_path, "dup-designator.enet", data)
    code, out, err = _run(
        ["review-net", netlist, "--protection", str(cases / "nominal.json")]
    )
    assert code == 3
    assert not out
    assert "designator" in err and "Traceback" not in err


def test_repeated_pin_number_is_refused(tmp_path, cases):
    data = _netlist(cases)
    data["components"]["R1"]["pinInfoMap"]["3"] = {
        "number": "1",
        "name": "extra",
        "net": "VIN",
    }
    netlist = _write(tmp_path, "dup-pin.enet", data)
    code, out, err = _run(
        ["review-net", netlist, "--protection", str(cases / "nominal.json")]
    )
    assert code == 3
    assert not out
    assert "pin number" in err and "Traceback" not in err


@pytest.mark.parametrize("number", [None, " ", True, 0.25, {}, []])
def test_invalid_pin_number_is_refused(tmp_path, cases, number):
    data = _netlist(cases)
    data["components"]["R1"]["pinInfoMap"]["1"]["number"] = number
    netlist = _write(tmp_path, "bad-pin.enet", data)
    code, out, err = _run(["review-net", netlist, "--protection", str(cases / "nominal.json")])
    assert code == 3 and not out and "pin number" in err and "Traceback" not in err


def test_a_net_that_is_not_a_name_is_refused(tmp_path, cases):
    data = _netlist(cases)
    data["components"]["R1"]["pinInfoMap"]["1"]["net"] = 7
    netlist = _write(tmp_path, "bad-net.enet", data)
    code, out, err = _run(
        ["review-net", netlist, "--protection", str(cases / "nominal.json")]
    )
    assert code == 3
    assert not out
    assert "net" in err and "Traceback" not in err


def test_a_repeated_json_key_is_refused(tmp_path, cases):
    spec = _write(
        tmp_path,
        "repeated-key.json",
        '{"source": "J1.1", "source": "J1.1", "loads": ["U1.1"], '
        '"protection": "F1", "states": {}}',
    )
    code, out, err = _run(
        ["review-net", str(cases / "nominal.enet"), "--protection", spec]
    )
    assert code == 3
    assert not out
    assert "twice" in err and "Traceback" not in err


@pytest.mark.parametrize("value", ["NaN", "1e400"])
def test_a_non_finite_value_is_refused(tmp_path, cases, value):
    spec = _write(
        tmp_path,
        "non-finite.json",
        '{"source": "J1.1", "loads": ["U1.1"], "protection": "F1", '
        '"states": {"F1": ' + value + '}}',
    )
    code, out, err = _run(
        ["review-net", str(cases / "nominal.enet"), "--protection", spec]
    )
    assert code == 3
    assert not out
    assert "non-finite" in err and "Traceback" not in err


def test_a_malformed_pin_reference_is_refused(tmp_path, cases):
    spec = _condition(cases)
    spec["loads"] = ["U1.1", "BOGUS"]
    condition = _write(tmp_path, "bad-pin.json", spec)
    code, out, err = _run(
        ["review-net", str(cases / "nominal.enet"), "--protection", condition]
    )
    assert code == 3
    assert not out
    assert "Traceback" not in err
