"""652 — `boardwise draw explain`: the draw line's read-only netlist queries.

652's ruling is **functions shared, interfaces not shared**. This file pins the
half that makes that ruling executable:

1. the subcommand is a real draw subcommand — registered on the draw parser's
   own subparsers action and dispatched through `cli.DRAW_COMMANDS`, so the
   historical `draw --spec …` argv still parses with no subcommand at all;
2. the document is the **same contract** as the review line's: for every kind,
   `drawexplain.answer` and `reviewnet.answer_query` produce the same JSON from
   the same view, because both project the same two 563 modules;
3. the module reaches nothing but those two shared modules — a draw-owned file
   may not import another command module or a new query/semantics layer, and the
   import list is asserted rather than trusted;
4. the exit codes (0 answered / 2 refused / 3 empty model) behave as on the
   review side, including the named refusal of a designator two instances
   answer to.
"""

from __future__ import annotations

import argparse
import json

import pytest

import boardwise.cli as cli
from boardwise.commands import drawexplain, reviewnet
from boardwise.core.model import DesignModel

import test_owner_rules
from test_652_review_net import (
    C11_ID,
    MISSING,
    R7_ID,
    ROBOT,
    duplicate_designator_view,
    endpoint_identity_view,
    view_of,
)

SCHEMA = "boardwise.netQuery/1"

#: The draw line's own projection — the equivalence test below is what ties it to
#: the review line's, so every other case here exercises *this* module.
answer = drawexplain.answer

QUESTIONS = [
    {"kind": "circuitSummary"},
    {"kind": "netDescription", "net": "MID1"},
    {"kind": "partDescription", "part": "R2"},
    {"kind": "connectionExplanation", "from_pin": "C1.1", "to_pin": "C2.2"},
    {"kind": "connectionExplanation", "from_pin": "R1.1", "to_pin": "R3.2"},
    {"kind": "connectionExplanation", "from_pin": "R4.1", "to_pin": "R5.1"},
]


def _subparsers(parser: argparse.ArgumentParser) -> argparse._SubParsersAction:
    return next(
        action for action in parser._actions
        if isinstance(action, argparse._SubParsersAction)
    )


# -------------------------------------------------------------- registration


def test_explain_is_a_real_draw_subcommand_in_the_frozen_order():
    top = _subparsers(cli.build_parser())
    draw = _subparsers(top.choices["draw"])
    assert list(draw.choices)[-3:] == ["explain", "preflight", "eprj3"]
    # The registry and parser agree: 700AI appended preflight after explain,
    # so every historical subcommand kept its position.
    assert list(cli.DRAW_COMMANDS)[-3:] == ["explain", "preflight", "eprj3"]
    assert set(cli.DRAW_COMMANDS) == set(draw.choices)


def test_the_legacy_draw_argv_still_parses_without_a_subcommand():
    args = cli.build_parser().parse_args(["draw", "--spec", "board.json"])
    assert args.draw_command is None and args.spec == "board.json"
    args = cli.build_parser().parse_args(
        ["draw", "explain", ROBOT, "--summary"]
    )
    assert args.draw_command == "explain" and args.summary is True


def test_main_dispatches_explain_through_the_live_draw_registry(monkeypatch):
    seen = []

    def fake_explain(args):
        seen.append(args)
        return 0

    monkeypatch.setitem(cli.DRAW_COMMANDS, "explain", fake_explain)
    assert cli.main(["draw", "explain", "some.epro2", "--summary"]) == 0
    assert [item.file for item in seen] == ["some.epro2"]


# --------------------------------------------------------------- the contract


@pytest.mark.parametrize("question", QUESTIONS)
def test_both_front_doors_serve_one_document(question: dict):
    """The same view and the same question, byte-identical JSON on both lines."""
    view = view_of()
    review_payload, review_code = reviewnet.answer_query(view, **question)
    draw_payload, draw_code = drawexplain.answer(view, **question)
    assert (draw_code, draw_payload) == (review_code, review_payload)
    assert draw_payload["schema"] == SCHEMA
    assert json.dumps(draw_payload, sort_keys=True) == json.dumps(
        review_payload, sort_keys=True
    )


def test_the_draw_module_imports_only_the_shared_two():
    """No second query/semantics module and no command-module import (652)."""
    assert test_owner_rules._imports_of("commands/drawexplain.py") == {
        "core/circuitsemantics.py",
        "core/netlist.py",
    }
    assert test_owner_rules._imports_of("commands/reviewnet.py") == {
        "core/circuitsemantics.py",
        "core/netlist.py",
        # 26c3b75 review-net --protection imports the .enet parser and protection engine;
        # keep exact-set equality so any extra or command-module import still fails.
        "engines/protection.py",
        "parsers/enet.py",
    }
    owners = test_owner_rules._owners()
    assert owners["commands/drawexplain.py"] == "draw"
    assert owners["commands/reviewnet.py"] == "review"


# --------------------------------------------------------------- the answers


def test_part_description_on_the_synthetic_view():
    payload, code = answer(view_of(), kind=drawexplain.KIND_PART, part="C1")
    assert (code, payload["kind"]) == (0, "partDescription")
    assert [(pin["ref"], pin["net"]) for pin in payload["pins"]] == [
        ("C1.1", "A"), ("C1.2", "B")
    ]
    assert [part["designator"] for part in payload["relations"]["parallel"][0]["parts"]] == [
        "C1", "C2"
    ]


def test_a_refused_name_keeps_its_kind_and_exits_two():
    payload, code = answer(view_of(), kind=drawexplain.KIND_NET, net="NO_SUCH_NET")
    assert code == 2 and payload["ok"] is False
    assert payload["kind"] == "netDescription"
    assert payload["refusal"]["kind"] == "unknown-net"


def test_a_duplicated_designator_is_refused_by_name():
    payload, code = answer(duplicate_designator_view(), kind=drawexplain.KIND_PART,
                           part="U15")
    assert code == 2 and payload["refusal"]["kind"] == "ambiguous-designator"
    answered, ok = answer(
        duplicate_designator_view(), kind=drawexplain.KIND_PART, part="U15",
        source_id="p2",
    )
    assert ok == 0 and answered["part"]["source_id"] == "p2"


@pytest.mark.parametrize(
    "question",
    [
        # The positive anchor of 697: one end per instance, one net.
        {"kind": "connectionExplanation", "from_pin": "U15.1", "to_pin": "U15.8",
         "from_source_id": "p1", "to_source_id": "p2"},
        # One end named only, and the old both-ends form still answers.
        {"kind": "connectionExplanation", "from_pin": "U15.1", "to_pin": "R1.1",
         "from_source_id": "p1"},
        {"kind": "connectionExplanation", "from_pin": "U15.1", "to_pin": "U15.8",
         "source_id": "p1"},
    ],
)
def test_both_front_doors_serve_the_per_end_identity_the_same_way(question: dict):
    """697: same view, same question, same document — on both lines."""
    view = endpoint_identity_view()
    review_payload, review_code = reviewnet.answer_query(view, **question)
    draw_payload, draw_code = drawexplain.answer(view, **question)
    assert (draw_code, draw_payload) == (review_code, review_payload)
    assert json.dumps(draw_payload, sort_keys=True) == json.dumps(
        review_payload, sort_keys=True
    )
    assert draw_payload["schema"] == SCHEMA


def test_the_draw_side_reads_one_end_per_instance_too():
    payload, code = answer(
        endpoint_identity_view(),
        kind=drawexplain.KIND_CONNECTION,
        from_pin="U15.1",
        to_pin="U15.8",
        from_source_id="p1",
        to_source_id="p2",
    )
    assert (code, payload["relation"]) == (0, "same-net")
    assert (payload["from"]["source_id"], payload["to"]["source_id"]) == ("p1", "p2")


# ----------------------------------------------------------------- the command


def _run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = cli.main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_explain_summary_on_the_robot_fixture(capsys):
    code, out, _err = _run(capsys, "draw", "explain", ROBOT, "--summary")
    assert code == 0
    payload = json.loads(out)
    assert payload["schema"] == SCHEMA and payload["kind"] == "circuitSummary"
    assert payload["counts"] == {"parts": 49, "pins": 223, "nets": 64, "unconnected": 27}


def test_explain_net_matches_the_review_line_on_the_same_file(capsys):
    code, out, _err = _run(capsys, "draw", "explain", ROBOT, "--net", "GND")
    assert code == 0
    draw_payload = json.loads(out)
    review_code, review_out, _err = _run(capsys, "review-net", ROBOT, "--net", "GND")
    assert review_code == 0
    assert draw_payload == json.loads(review_out)
    assert draw_payload["memberCount"] == 48


def test_explain_with_no_question_is_refused(capsys):
    code, out, err = _run(capsys, "draw", "explain", ROBOT)
    assert (code, out) == (2, "")
    assert "exactly one question" in err


def test_explain_answers_the_two_per_end_ids_like_review_net(capsys):
    """697: the same argv on both doors prints the same document, byte for byte."""
    argv = ("--from", "C11.1", "--to", "R7.2",
            "--from-source-id", C11_ID, "--to-source-id", R7_ID)
    draw_code, draw_out, _err = _run(capsys, "draw", "explain", ROBOT, *argv)
    review_code, review_out, _err = _run(capsys, "review-net", ROBOT, *argv)
    assert (draw_code, review_code) == (0, 0)
    assert draw_out == review_out
    payload = json.loads(draw_out)
    assert payload["relation"] == "parallel"
    assert (payload["from"]["source_id"], payload["to"]["source_id"]) == (
        C11_ID, R7_ID
    )


@pytest.mark.parametrize(
    "argv",
    [
        ["--from", "U15.1", "--to", "U15.8", "--source-id", "p1",
         "--from-source-id", "p1"],
        ["--from", "U15.1", "--to", "U15.8", "--to-source-id", "  "],
        ["--part", "U15", "--to-source-id", "p2"],
    ],
)
def test_explain_refuses_a_mixed_or_blank_per_end_id_before_the_read(argv, capsys):
    code, out, err = _run(capsys, "draw", "explain", MISSING, *argv)
    assert (code, out) == (2, "")
    assert "cannot read" not in err and "draw explain:" in err


def test_explain_empty_model_exits_three(capsys):
    args = argparse.Namespace(
        file="empty.epro2",
        summary=True,
        net=None,
        part=None,
        from_pin=None,
        to_pin=None,
        source_id="",
    )
    code = drawexplain.run_cli_draw_explain(
        args, load_model=lambda path, view: (DesignModel(), None)
    )
    captured = capsys.readouterr()
    assert code == 3
    assert json.loads(captured.out)["refusal"]["kind"] == "empty-model"


# --------------------------------------------- 563C: the part-kind evidence


def test_the_part_answer_carries_the_same_part_kind_the_review_line_states():
    """563C: one projection behind both exits, so the records must be identical."""
    from boardwise.core.circuitsemantics import part_kind_for

    view = view_of()
    explained, code = answer(view, kind=drawexplain.KIND_PART, part="C1")
    reviewed, review_code = reviewnet.answer_query(
        view, kind=reviewnet.KIND_PART, part="C1"
    )
    assert (code, review_code) == (0, 0)
    assert explained["partKind"] == reviewed["partKind"]
    assert explained["partKind"] == part_kind_for(view, "C1", "u-C1")
    assert (explained["partKind"]["kind"], explained["partKind"]["basis"]) == (
        "capacitor",
        "prefix",
    )
    # `each part instance is stated once`, and the other answers stay untouched.
    for question in (
        {"kind": drawexplain.KIND_SUMMARY},
        {"kind": drawexplain.KIND_NET, "net": "A"},
    ):
        other, other_code = answer(view, **question)
        assert other_code == 0 and "partKind" not in other
