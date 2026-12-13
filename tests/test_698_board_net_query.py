"""698 — a named board of a multi-board project, queried like a single one.

652 refused a multi-board project by name because one netlist is one board and
picking board 0 is the silent loss 040b removed one level up. 698 adds the
missing noun: `--board UUID` names **which** board, matched verbatim against the
container's BOARD id (041's `BoardRef.uuid`), and the answer is then the ordinary
single-view answer plus one `board` block.

What this file pins:

1. one shared helper (`core.netlist.project_netlist_view`) and one refusal type:
   both commands dropped their own `_view_of` and answer through it, so the two
   front doors cannot disagree about which board was read; B02A lifts the
   uuid-to-board rule out of it into `core.netlist.resolve_board_uuid`, which the
   next consumer selects through and this file pins directly;
2. no flag, single board: the printed document is byte-identical to the pre-698
   one (the same `json.dumps` of the same payload, no `board` key);
3. no flag, several boards: still refused, kind `multi-board-project`;
4. a uuid alone addresses a board — a title, a page uuid or an ordinal does not,
   a blank value names nothing, and a uuid two boards carry is refused rather
   than first-won;
5. on the real MOTOR fixture (two boards, measured from the container): the
   same-named net `MOTA` has 2 members on 控制板 and 15 on 驱动板, `GND` exists
   only on 控制板, and neither board's answer carries the other's members;
6. a board asked for a net only the *other* board states is refused
   (`unknown-net`) and still discloses which board was read;
7. a selected board with no part and no net still exits 3 and names its uuid;
8. 563C's `partKind` and 697's per-end instance ids still answer when a board is
   named, and the two commands print identical JSON for the same board.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

import boardwise.cli as cli
from boardwise.commands import drawexplain, reviewnet
from boardwise.core.model import BoardModel, BoardRef, Component, DesignModel, Net, Pin, ProjectModel
from boardwise.core.netlist import (
    BoardSelectionError,
    project_netlist_view,
    resolve_board_uuid,
)

SCHEMA = "boardwise.netQuery/1"

ROBOT = "tests/fixtures/ProPrj_ROBOT ctrl FOC_2026-09-16.epro2"
MOTOR = "tests/fixtures/ProPrj_高速电机控制器_2026-09-16.epro2"

#: The MOTOR fixture's two boards, read from the container (never guessed):
#: 控制板 holds 114 parts / 96 nets / 44 GND members, 驱动板 49 / 43 / no `GND`
#: net at all, and the same name `MOTA` is 2 members on one and 15 on the other.
CONTROL_UUID = "d4e25055678bdfd7"
CONTROL_TITLE = "控制板"
CONTROL_PAGE = "4bf0bbc744593a2a"
DRIVER_UUID = "6e067d9e017e2d90"
DRIVER_TITLE = "驱动板"
DRIVER_PAGE = "e53f0aaaad1737ae"

#: The single-board ROBOT fixture's one board.
ROBOT_UUID = "258938d3e4719586"
ROBOT_PAGE = "1ebf0c23cf0903bb"

#: 697's measured instance ids on the ROBOT fixture.
C11_ID = "857ace24b23cf2e4"


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = cli.main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def board_model(
    uuid: str,
    title: str,
    components: dict[str, list[tuple[str, str, str]]] | None = None,
    *,
    pages: tuple[str, ...] = (),
) -> BoardModel:
    """One board of a project: its BOARD identity plus the parts drawn on it."""
    comps: dict[str, Component] = {}
    nets: dict[str, list[tuple[str, str]]] = {}
    for designator, pins in (components or {}).items():
        comps[designator] = Component(
            uid=f"u-{designator}",
            designator=designator,
            pins=[Pin(number=number, name=name, net=net or None) for number, name, net in pins],
        )
        for number, _name, net in pins:
            if net:
                nets.setdefault(net, []).append((designator, number))
    return BoardModel(
        board=BoardRef(uuid=uuid, title=title, page_uuids=pages),
        components=comps,
        nets={name: Net(name=name, pins=members) for name, members in nets.items()},
    )


def two_board_project() -> ProjectModel:
    """Board A states `GND` and `MOTA`; board B states `MOTA` and `VM` only."""
    return ProjectModel(
        boards=[
            board_model(
                "aaa", "Board A", {"RA": [("1", "1", "GND"), ("2", "2", "MOTA")]}, pages=("pa",)
            ),
            board_model(
                "bbb", "Board B", {"RB": [("1", "1", "MOTA"), ("2", "2", "VM")]}, pages=("pb",)
            ),
        ]
    )


# ------------------------------------------------------- the shared selection


def test_a_single_board_answers_without_a_board_block():
    board = board_model(
        "aaa", "Board A", {"RA": [("1", "1", "GND")]}, pages=("pa",)
    )
    view, named = project_netlist_view(ProjectModel(boards=[board]))
    assert named is None and view.net_names() == ("GND",)
    # A board model handed over on its own is the same one board, still unnamed.
    alone, alone_named = project_netlist_view(board)
    assert alone_named is None and alone.net_names() == ("GND",)


def test_several_boards_without_a_uuid_are_still_refused_by_name():
    with pytest.raises(BoardSelectionError) as refused:
        project_netlist_view(two_board_project())
    assert refused.value.kind == "multi-board-project"
    assert "Board A" in refused.value.message and "Board B" in refused.value.message
    assert "--board" in refused.value.message


def test_one_board_is_named_by_its_uuid_and_reports_what_it_is():
    view, named = project_netlist_view(two_board_project(), "bbb")
    assert named == {"uuid": "bbb", "title": "Board B", "pageUuids": ["pb"]}
    # Only the named board's members: `VM` is board B's, `GND` is board A's.
    assert view.net_names() == ("MOTA", "VM")
    assert [ref.ref for ref in view.members("MOTA")] == ["RB.1"]


@pytest.mark.parametrize(
    ("value", "kind"),
    [
        ("", "empty-board-flag"),
        ("   ", "empty-board-flag"),
        ("\t\n", "empty-board-flag"),
        ("Board B", "unknown-board"),  # the title is not the address
        ("pb", "unknown-board"),  # a page uuid is not the address
        ("1", "unknown-board"),  # an ordinal is not the address
        ("BBB", "unknown-board"),  # verbatim: no case folding
        (" bbb", "unknown-board"),  # verbatim: padding is not a uuid
    ],
)
def test_only_a_verbatim_uuid_selects_a_board(value: str, kind: str):
    with pytest.raises(BoardSelectionError) as refused:
        project_netlist_view(two_board_project(), value)
    assert refused.value.kind == kind
    # The refusal is a ValueError, so every pre-698 `except ValueError` holds.
    assert isinstance(refused.value, ValueError)


def test_a_uuid_two_boards_carry_is_refused_not_first_won():
    project = ProjectModel(
        boards=[
            board_model("same", "Board A", {"RA": [("1", "1", "GND")]}),
            board_model("same", "Board B", {"RB": [("1", "1", "MOTA")]}),
        ]
    )
    with pytest.raises(BoardSelectionError) as refused:
        project_netlist_view(project, "same")
    assert refused.value.kind == "ambiguous-board-uuid"
    assert "Board A" in refused.value.message and "Board B" in refused.value.message


@pytest.mark.parametrize("model", [DesignModel(), ProjectModel()])
def test_a_model_with_no_board_uuid_cannot_be_addressed(model):
    """041 §1: an implicit board has no uuid, and none is minted from a title."""
    with pytest.raises(BoardSelectionError) as refused:
        project_netlist_view(model, "aaa")
    assert refused.value.kind == "non-addressable-board"


def test_an_implicit_board_beside_a_named_one_states_the_uuid_it_has():
    project = ProjectModel(
        boards=[
            board_model("", "Unattached", {"RU": [("1", "1", "GND")]}),
            board_model("bbb", "Board B", {"RB": [("1", "1", "MOTA")]}),
        ]
    )
    with pytest.raises(BoardSelectionError) as refused:
        project_netlist_view(project, "aaa")
    assert refused.value.kind == "unknown-board"
    assert "bbb" in refused.value.message
    # The implicit board's empty uuid is not a wildcard: a blank value names nothing.
    with pytest.raises(BoardSelectionError) as blank:
        project_netlist_view(project, "")
    assert blank.value.kind == "empty-board-flag"


# ----------------------------------------------------- the resolver, on its own


def test_the_resolver_returns_the_one_board_a_verbatim_uuid_names():
    """B02A: the shared helper answers with the board model itself, no view."""
    project = two_board_project()
    board = resolve_board_uuid(project.boards, "bbb")
    assert board is project.boards[1]
    assert (board.board.uuid, board.board.title) == ("bbb", "Board B")
    # One board is addressed the same way; the no-value default is the caller's.
    alone = resolve_board_uuid(project.boards[:1], "aaa")
    assert alone is project.boards[0]


@pytest.mark.parametrize("value", ["", "   ", "\t\n"])
def test_the_resolver_refuses_a_blank_value_by_kind(value: str):
    with pytest.raises(BoardSelectionError) as refused:
        resolve_board_uuid(two_board_project().boards, value)
    assert refused.value.kind == "empty-board-flag"
    # Word for word what the two net query commands already printed (698).
    assert refused.value.message == (
        "--board names one board by its BOARD uuid; a blank value names "
        "nothing and is not read as the first board"
    )


@pytest.mark.parametrize("value", ["Board B", "pb", "1", "BBB", " bbb"])
def test_the_resolver_refuses_a_value_that_is_not_the_uuid(value: str):
    with pytest.raises(BoardSelectionError) as refused:
        resolve_board_uuid(two_board_project().boards, value)
    assert refused.value.kind == "unknown-board"
    assert repr(value) in refused.value.message
    # The refusal names every uuid the project does state, with its title.
    assert "aaa (Board A), bbb (Board B)" in refused.value.message


def test_the_resolver_refuses_a_uuid_two_boards_carry():
    boards = [board_model("same", "Board A"), board_model("same", "Board B")]
    with pytest.raises(BoardSelectionError) as refused:
        resolve_board_uuid(boards, "same")
    assert refused.value.kind == "ambiguous-board-uuid"
    assert "Board A" in refused.value.message and "Board B" in refused.value.message


@pytest.mark.parametrize(
    "boards",
    [
        [],
        [board_model("", "Implicit A")],
        [board_model("", "Implicit A"), board_model("", "Implicit B")],
    ],
)
def test_the_resolver_refuses_a_project_that_states_no_uuid(boards):
    """041 §1: no uuid is minted from a title, not even for a single board."""
    with pytest.raises(BoardSelectionError) as refused:
        resolve_board_uuid(boards, "aaa")
    assert refused.value.kind == "non-addressable-board"
    assert "no BOARD uuid" in refused.value.message
    assert "aaa" in refused.value.message


# ------------------------------------------------- the two commands, one answer


def test_a_single_board_without_the_flag_prints_what_it_printed_before(capsys):
    """Byte-identical to the pre-698 document: same payload, no `board` key."""
    code, out, _ = run(capsys, "review-net", ROBOT, "--summary")
    assert code == 0
    payload = json.loads(out)
    assert "board" not in payload
    model, _board = cli._load_model(Path(ROBOT), view="schematic")
    view, named = project_netlist_view(model)
    assert named is None
    expected, expected_code = reviewnet.answer_query(view, kind=reviewnet.KIND_SUMMARY)
    assert expected_code == 0
    assert out == json.dumps(expected, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def test_a_multi_board_project_without_the_flag_is_refused_by_both_doors(capsys):
    for argv in (("review-net", MOTOR, "--summary"), ("draw", "explain", MOTOR, "--summary")):
        code, out, err = run(capsys, *argv)
        assert code == 2 and out == ""
        assert "2 boards" in err and "--board" in err


def test_the_named_board_is_the_board_that_answers(capsys):
    code, out, _ = run(capsys, "review-net", MOTOR, "--summary", "--board", DRIVER_UUID)
    assert code == 0
    payload = json.loads(out)
    assert payload["board"] == {
        "uuid": DRIVER_UUID,
        "title": DRIVER_TITLE,
        "pageUuids": [DRIVER_PAGE],
    }
    assert payload["counts"] == {"parts": 49, "pins": 192, "nets": 43, "unconnected": 5}


def test_the_two_boards_keep_their_own_members(capsys):
    """`MOTA` is one name on two boards; the members are each board's own."""
    _, control_out, _ = run(capsys, "review-net", MOTOR, "--net", "MOTA", "--board", CONTROL_UUID)
    _, driver_out, _ = run(capsys, "review-net", MOTOR, "--net", "MOTA", "--board", DRIVER_UUID)
    control = json.loads(control_out)
    driver = json.loads(driver_out)
    assert control["board"]["title"] == CONTROL_TITLE
    assert driver["board"]["title"] == DRIVER_TITLE
    assert [member["ref"] for member in control["members"]] == ["R41.1", "U4.10"]
    assert driver["memberCount"] == 15
    driver_refs = {member["ref"] for member in driver["members"]}
    assert "R41.1" not in driver_refs, "the second board must not inherit the first's members"
    assert {"Q4.5", "CN2.3", "U1.1"} <= driver_refs
    # `GND` is 控制板's net only: 44 members there, and not a net at all on 驱动板.
    _, gnd_out, _ = run(capsys, "review-net", MOTOR, "--net", "GND", "--board", CONTROL_UUID)
    gnd = json.loads(gnd_out)
    assert gnd["memberCount"] == 44 and gnd["board"]["title"] == CONTROL_TITLE
    code, out, err = run(capsys, "review-net", MOTOR, "--net", "GND", "--board", DRIVER_UUID)
    assert code == 2
    refused = json.loads(out)
    assert refused["refusal"]["kind"] == "unknown-net"
    assert refused["board"]["uuid"] == DRIVER_UUID, "the board is still disclosed"
    assert "no net 'GND'" in err


@pytest.mark.parametrize(
    "value",
    ["", "  ", CONTROL_TITLE, CONTROL_PAGE, "0", "1", "D4E25055678BDFD7"],
)
def test_a_value_that_is_not_a_uuid_is_refused_by_both_doors(capsys, value: str):
    for argv in (
        ("review-net", MOTOR, "--summary", "--board", value),
        ("draw", "explain", MOTOR, "--summary", "--board", value),
    ):
        code, out, err = run(capsys, *argv)
        assert code == 2 and out == ""
        # Named refusal, and it says what the board *is* addressed by.
        assert "board" in err and ("names nothing" in err or "no board" in err)


def test_the_two_front_doors_print_the_same_json_for_the_same_board(capsys):
    for board in (CONTROL_UUID, DRIVER_UUID):
        _, review_out, _ = run(capsys, "review-net", MOTOR, "--summary", "--board", board)
        _, draw_out, _ = run(capsys, "draw", "explain", MOTOR, "--summary", "--board", board)
        assert review_out == draw_out
        assert json.loads(review_out)["board"]["uuid"] == board


def test_a_named_board_keeps_697_identity_and_563c_part_kind(capsys):
    code, out, _ = run(capsys, "review-net", ROBOT, "--summary", "--board", ROBOT_UUID)
    assert code == 0
    assert json.loads(out)["board"] == {
        "uuid": ROBOT_UUID,
        "title": "Board1",
        "pageUuids": [ROBOT_PAGE],
    }
    code, out, _ = run(
        capsys,
        "review-net",
        ROBOT,
        "--from",
        "C11.1",
        "--to",
        "R7.1",
        "--from-source-id",
        C11_ID,
        "--board",
        ROBOT_UUID,
    )
    assert code == 0
    payload = json.loads(out)
    assert payload["from"]["source_id"] == C11_ID
    assert payload["board"]["uuid"] == ROBOT_UUID
    code, out, _ = run(capsys, "review-net", ROBOT, "--part", "U1", "--board", ROBOT_UUID)
    assert code == 0
    assert json.loads(out)["partKind"]["designator"] == "U1"


# ------------------------------------------------- a selected board that is empty


def test_an_empty_named_board_exits_three_and_names_its_uuid(capsys):
    """A CBB source page can leave a board with no part and no net (§3.4)."""
    project = ProjectModel(
        boards=[
            board_model("full", "Full", {"R1": [("1", "1", "GND"), ("2", "2", "VM")]}),
            BoardModel(board=BoardRef(uuid="hollow", title="Hollow", page_uuids=("ph",))),
        ]
    )
    args = argparse.Namespace(
        file="two_boards.epro2",
        summary=True,
        net=None,
        part=None,
        from_pin=None,
        to_pin=None,
        source_id="",
        board="hollow",
    )
    for run_cli in (reviewnet.run_cli_review_net, drawexplain.run_cli_draw_explain):
        code = run_cli(args, load_model=lambda path, view: (project, None))
        captured = capsys.readouterr()
        assert code == 3
        payload = json.loads(captured.out)
        assert payload["refusal"]["kind"] == "empty-model"
        assert payload["board"]["uuid"] == "hollow"
        assert "hollow" in captured.err


def test_the_schema_and_kind_are_untouched_by_a_named_board(capsys):
    _, out, _ = run(capsys, "review-net", MOTOR, "--net", "VM", "--board", DRIVER_UUID)
    payload = json.loads(out)
    assert payload["schema"] == SCHEMA and payload["kind"] == "netDescription"
    assert set(payload) == {
        "schema",
        "kind",
        "ok",
        "net",
        "memberCount",
        "members",
        "unproven",
        "pages",
        "relations",
        "unknowns",
        "board",
    }
