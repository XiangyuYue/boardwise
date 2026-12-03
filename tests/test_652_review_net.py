"""652 — `boardwise review-net`: the review line's read-only netlist queries.

What this file pins, in the order the register states it:

1. the four kinds answer from the **shared** facts only — `NetlistView` for
   membership and `compile_semantics` for `relations`/`unknowns`; nothing here
   re-derives a relation the compiled program did not state;
2. exactly one question per run: argparse refuses two mutually exclusive flags
   outright, the command refuses zero questions, `--from` without `--to`, and
   `--source-id` on a question it cannot name an instance for;
3. exit codes: 0 answered, 2 the parameters or the queried **name** were
   refused, 3 the model states no part at all;
4. refusals are disclosed, never repaired: a designator two host entries answer
   to is refused by name (`--source-id` answers it), an unproven net derives no
   connection, and an ambiguous designator keeps its disclosure in `unknowns`;
5. the same question on the same file produces byte-identical JSON twice, and
   the ROBOT fixture's four kinds answer with the inventory the summary states.
"""

from __future__ import annotations

import json

import pytest

import boardwise.cli as cli
from boardwise.commands import reviewnet
from boardwise.core.model import Component, DesignModel, Net, Pin
from boardwise.core.netlist import NetlistView, read_netlist_document

SCHEMA = "boardwise.netQuery/1"

#: A small circuit that exercises every rung of the relation ladder:
#: R1–R2–R3 one series chain (A … B), C1/C2 one parallel pair between A and B,
#: U1 a three-pin part, R6 a designator the model *discloses* as ambiguous, and
#: WELD a net the model calls unproven (R4/R5 sit on it and derive nothing).
CIRCUIT: dict[str, list[tuple[str, str, str]]] = {
    "R1": [("1", "1", "A"), ("2", "2", "MID1")],
    "R2": [("1", "1", "MID1"), ("2", "2", "MID2")],
    "R3": [("1", "1", "MID2"), ("2", "2", "B")],
    "C1": [("1", "1", "A"), ("2", "2", "B")],
    "C2": [("1", "1", "A"), ("2", "2", "B")],
    "U1": [("1", "VIN", "A"), ("2", "GND", "B"), ("3", "NC", "")],
    "R4": [("1", "1", "WELD"), ("2", "2", "A")],
    "R5": [("1", "1", "WELD"), ("2", "2", "B")],
    "R6": [("1", "1", "A"), ("2", "2", "B")],
}

UNPROVEN = {"WELD": ("page-1", "page-2")}
DUPLICATES = ["R6"]


def model_of(
    components: dict[str, list[tuple[str, str, str]]],
    *,
    unproven: dict[str, tuple[str, ...]] | None = None,
    duplicates: list[str] | None = None,
) -> DesignModel:
    """One normalized model whose nets are exactly the pins' nets."""
    comps: dict[str, Component] = {}
    nets: dict[str, list[tuple[str, str]]] = {}
    for designator, pins in components.items():
        comps[designator] = Component(
            uid=f"u-{designator}",
            designator=designator,
            pins=[
                Pin(number=number, name=name, net=net or None)
                for number, name, net in pins
            ],
        )
        for number, _name, net in pins:
            if net:
                nets.setdefault(net, []).append((designator, number))
    return DesignModel(
        components=comps,
        nets={name: Net(name=name, pins=members) for name, members in nets.items()},
        unproven_nets=dict(unproven or {}),
        duplicate_designators=list(duplicates or []),
    )


def view_of(**kwargs: object) -> NetlistView:
    return NetlistView.from_model(
        model_of(CIRCUIT, unproven=UNPROVEN, duplicates=DUPLICATES, **kwargs)
    )


def duplicate_designator_view() -> NetlistView:
    """`U15` stated twice — two instances the name alone cannot tell apart."""
    def entry(designator: str, out: str) -> dict:
        return {
            "props": {"Designator": designator},
            "pinInfoMap": {
                "1": {"name": out, "number": "1", "net": "GND"},
                "8": {"name": "V+", "number": "8", "net": "VCC"},
            },
        }

    return NetlistView.from_netlist(
        read_netlist_document(
            {"version": "2.0.0", "components": {"p1": entry("U15", "OUT1"),
                                                "p2": entry("U15", "OUT2")}}
        )
    )


def endpoint_identity_view() -> NetlistView:
    """`U15` twice, with `p1`'s pin 1 and `p2`'s pin 8 on the one net `SHARED`.

    The two instances state different nets on the same pin numbers, so a pin
    reference alone cannot say which instance's net is meant — which is exactly
    the gap 697 closes. `R1` has a single instance, so a per-end id that names
    one end of a pair can be read against an unambiguous other end.
    """
    def entry(designator: str, nets: tuple[str, str]) -> dict:
        return {
            "props": {"Designator": designator},
            "pinInfoMap": {
                "1": {"name": "OUT", "number": "1", "net": nets[0]},
                "8": {"name": "V+", "number": "8", "net": nets[1]},
            },
        }

    return NetlistView.from_netlist(
        read_netlist_document(
            {
                "version": "2.0.0",
                "components": {
                    "p1": entry("U15", ("SHARED", "VCC")),
                    "p2": entry("U15", ("GND", "SHARED")),
                    "r1": entry("R1", ("SHARED", "GND")),
                },
            }
        )
    )


def answer(view: NetlistView, **question: object) -> tuple[dict, int]:
    return reviewnet.answer_query(view, **question)  # type: ignore[arg-type]


# --------------------------------------------------------------- the four kinds


def test_summary_states_the_inventory_and_discloses_what_it_cannot_resolve():
    payload, code = answer(view_of(), kind=reviewnet.KIND_SUMMARY)
    assert code == 0
    assert payload["schema"] == SCHEMA and payload["kind"] == "circuitSummary"
    assert payload["ok"] is True
    assert payload["counts"] == {"parts": 9, "pins": 19, "nets": 5, "unconnected": 1}
    assert [part["designator"] for part in payload["parts"]] == list(CIRCUIT)
    assert [net["name"] for net in payload["nets"]] == ["A", "MID1", "MID2", "B", "WELD"]
    # A one-pin net would be intent; U1.3 sits on nothing, so it is the one
    # empty-net pin (`NetlistView.unconnected` states exactly that).
    assert [pin["ref"] for pin in payload["unconnected"]] == ["U1.3"]
    # Disclosure, never repair: the duplicated designator stays stated, and it
    # reaches `unknowns` through the compiled program.
    assert payload["duplicateDesignators"] == ["R6"]
    assert payload["ambiguousDesignators"] == ["R6"]
    assert {"kind": "ambiguous_designator", "designator": "R6"} in payload["unknowns"]
    assert payload["unproven"] == {"WELD": ["page-1", "page-2"]}
    assert {"kind": "unproven_net", "net": "WELD", "pages": ["page-1", "page-2"]} in (
        payload["unknowns"]
    )
    # The three relation counters are the compiled program's own lengths.
    assert payload["relations"] == {"twoPin": 7, "parallel": 1, "series": 1}


def test_net_description_lists_members_and_the_compiled_relations_that_name_it():
    payload, code = answer(view_of(), kind=reviewnet.KIND_NET, net="MID1")
    assert code == 0 and payload["kind"] == "netDescription"
    assert [pin["ref"] for pin in payload["members"]] == ["R1.2", "R2.1"]
    assert payload["memberCount"] == 2
    assert payload["unproven"] is False and payload["pages"] == []
    assert [record["part"]["designator"] for record in payload["relations"]["twoPin"]] == [
        "R1", "R2"
    ]
    assert payload["relations"]["series"][0]["nets"] == ["A", "MID1", "MID2", "B"]
    assert payload["relations"]["parallel"] == []
    assert payload["unknowns"] == []


def test_an_unproven_net_is_disclosed_on_its_own_description():
    payload, code = answer(view_of(), kind=reviewnet.KIND_NET, net="WELD")
    assert code == 0
    assert payload["unproven"] is True and payload["pages"] == ["page-1", "page-2"]
    # `two_pin` is a raw fact and stays stated; the two *derivations* refuse a
    # welded net (563B's law), so no parallel group and no chain name WELD.
    assert [record["part"]["designator"] for record in payload["relations"]["twoPin"]] == [
        "R4", "R5"
    ]
    assert payload["relations"]["parallel"] == []
    assert payload["relations"]["series"] == []
    assert payload["unknowns"] == [
        {"kind": "unproven_net", "net": "WELD", "pages": ["page-1", "page-2"]}
    ]


def test_part_description_states_pins_nets_and_its_own_relations():
    payload, code = answer(view_of(), kind=reviewnet.KIND_PART, part="R2")
    assert code == 0 and payload["kind"] == "partDescription"
    assert payload["part"] == {"designator": "R2", "source_id": "u-R2"}
    assert [(pin["ref"], pin["net"]) for pin in payload["pins"]] == [
        ("R2.1", "MID1"), ("R2.2", "MID2")
    ]
    assert [net["name"] for net in payload["nets"]] == ["MID1", "MID2"]
    assert [record["part"]["designator"] for record in payload["relations"]["twoPin"]] == [
        "R2"
    ]
    assert payload["relations"]["series"][0]["parts"] == [
        {"designator": "R1", "source_id": "u-R1"},
        {"designator": "R2", "source_id": "u-R2"},
        {"designator": "R3", "source_id": "u-R3"},
    ]


@pytest.mark.parametrize(
    ("from_pin", "to_pin", "relation"),
    [
        ("R1.1", "U1.1", "same-net"),  # both on A
        ("R1.1", "R3.2", "series"),  # A and B, one chain apart
        ("C1.1", "C2.2", "parallel"),  # A and B, one parallel pair
        ("R1.1", "U1.3", "none"),  # U1.3 sits on no net at all
    ],
)
def test_the_connection_ladder_is_read_off_the_stated_facts(
    from_pin: str, to_pin: str, relation: str
):
    payload, code = answer(
        view_of(), kind=reviewnet.KIND_CONNECTION, from_pin=from_pin, to_pin=to_pin
    )
    assert (code, payload["relation"], payload["ok"]) == (0, relation, True)
    assert payload["kind"] == "connectionExplanation"
    assert payload["from"]["ref"] == from_pin and payload["to"]["ref"] == to_pin


def test_same_net_evidence_names_the_net_and_its_members():
    payload, _code = answer(
        view_of(), kind=reviewnet.KIND_CONNECTION, from_pin="R1.1", to_pin="U1.1"
    )
    assert payload["evidence"]["net"] == "A"
    assert [pin["ref"] for pin in payload["evidence"]["members"]] == [
        "R1.1", "C1.1", "C2.1", "U1.1", "R4.2", "R6.1"
    ]


def test_an_unproven_net_answers_unknown_instead_of_a_connection():
    payload, code = answer(
        view_of(), kind=reviewnet.KIND_CONNECTION, from_pin="R4.1", to_pin="R5.1"
    )
    assert code == 0 and payload["ok"] is True
    assert payload["relation"] == "unknown"
    assert payload["unproven"] == {"WELD": ["page-1", "page-2"]}
    assert "welded by name" in payload["reason"]


def test_a_designator_two_instances_answer_to_is_refused_by_name():
    view = duplicate_designator_view()
    payload, code = answer(view, kind=reviewnet.KIND_PART, part="U15")
    assert code == reviewnet.EXIT_REFUSED
    assert payload["ok"] is False and payload["refusal"]["kind"] == "ambiguous-designator"
    assert payload["kind"] == "partDescription"  # the question, not a verdict
    # Naming the instance answers through the same reading.
    answered, ok = answer(view, kind=reviewnet.KIND_PART, part="U15", source_id="p1")
    assert ok == 0
    assert answered["part"] == {"designator": "U15", "source_id": "p1"}
    assert [net["name"] for net in answered["nets"]] == ["GND", "VCC"]
    assert [pin["ref"] for pin in answered["pins"]] == ["U15.1", "U15.8"]


def test_an_ambiguous_designator_is_refused_as_a_pin_too():
    payload, code = answer(
        duplicate_designator_view(),
        kind=reviewnet.KIND_CONNECTION,
        from_pin="U15.1",
        to_pin="U15.8",
    )
    assert code == reviewnet.EXIT_REFUSED
    assert payload["relation"] == "unknown" and payload["ok"] is False
    assert payload["refusal"] == "ambiguous-pin"


# ------------------------------------------------- the per-end instance ids (697)


def test_the_legacy_source_id_still_constrains_both_ends():
    """697 keeps the old reading: one id, both ends, `p2.8` unreachable."""
    payload, code = answer(
        endpoint_identity_view(),
        kind=reviewnet.KIND_CONNECTION,
        from_pin="U15.1",
        to_pin="U15.8",
        source_id="p1",
    )
    assert code == 0
    # Both ends resolved inside `p1`, so the question asked about `p1.8` (VCC),
    # not about `p2.8` (SHARED) — a name-only reading cannot tell them apart.
    assert (payload["from"]["source_id"], payload["to"]["source_id"]) == ("p1", "p1")
    assert (payload["from"]["net"], payload["to"]["net"]) == ("SHARED", "VCC")
    assert payload["relation"] != "same-net"


def test_two_source_ids_address_one_end_each():
    """The positive anchor: `U15@p1.1` and `U15@p2.8` are one net."""
    payload, code = answer(
        endpoint_identity_view(),
        kind=reviewnet.KIND_CONNECTION,
        from_pin="U15.1",
        to_pin="U15.8",
        from_source_id="p1",
        to_source_id="p2",
    )
    assert (code, payload["ok"], payload["relation"]) == (0, True, "same-net")
    assert payload["from"] == {"ref": "U15.1", "source_id": "p1", "net": "SHARED"}
    assert payload["to"] == {"ref": "U15.8", "source_id": "p2", "net": "SHARED"}
    assert payload["evidence"]["net"] == "SHARED"


@pytest.mark.parametrize(
    ("from_pin", "to_pin", "question", "ends"),
    [
        # Only `from` is named: the other end keeps its own (unambiguous) reading.
        ("U15.1", "R1.1", {"from_source_id": "p1"}, ("p1", "r1")),
        # ...and only `to`.
        ("R1.1", "U15.8", {"to_source_id": "p2"}, ("r1", "p2")),
    ],
)
def test_one_new_source_id_filters_only_its_own_end(
    from_pin: str, to_pin: str, question: dict, ends: tuple[str, str]
):
    payload, code = answer(
        endpoint_identity_view(),
        kind=reviewnet.KIND_CONNECTION,
        from_pin=from_pin,
        to_pin=to_pin,
        **question,
    )
    assert (code, payload["relation"]) == (0, "same-net")
    assert (payload["from"]["source_id"], payload["to"]["source_id"]) == ends


def test_none_falls_back_to_the_legacy_id_and_an_explicit_value_overrides_one_end():
    view = endpoint_identity_view()
    fallback, _code = answer(
        view,
        kind=reviewnet.KIND_CONNECTION,
        from_pin="U15.1",
        to_pin="U15.8",
        source_id="p2",
        from_source_id=None,
        to_source_id=None,
    )
    assert (fallback["from"]["source_id"], fallback["to"]["source_id"]) == ("p2", "p2")
    # An explicit per-end id overrides only its own end of that fallback.
    mixed, _code = answer(
        view,
        kind=reviewnet.KIND_CONNECTION,
        from_pin="U15.1",
        to_pin="U15.8",
        source_id="p1",
        to_source_id="p2",
    )
    assert (mixed["from"]["source_id"], mixed["to"]["source_id"]) == ("p1", "p2")
    assert mixed["relation"] == "same-net"


@pytest.mark.parametrize(
    "kind",
    [reviewnet.KIND_SUMMARY, reviewnet.KIND_NET, reviewnet.KIND_PART],
)
def test_a_per_end_id_outside_from_to_is_a_parameter_error_not_a_silent_drop(kind: str):
    with pytest.raises(ValueError, match="no end to name"):
        answer(
            endpoint_identity_view(),
            kind=kind,
            net="SHARED",
            part="U15",
            from_source_id="p1",
        )


# ------------------------------------------------------------------ the command


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = cli.main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


ROBOT = "tests/fixtures/ProPrj_ROBOT ctrl FOC_2026-09-16.epro2"


def test_two_mutually_exclusive_flags_are_an_argparse_refusal():
    with pytest.raises(SystemExit) as refused:
        cli.main(["review-net", ROBOT, "--summary", "--net", "GND"])
    assert refused.value.code == 2


@pytest.mark.parametrize(
    "argv",
    [
        ["--from", "C11.1"],  # one end is half a question
        ["--to", "R7.2"],  # ...and so is the other
        ["--source-id", "x"],  # no question at all
        ["--summary", "--source-id", "x"],  # names an instance no question asks about
    ],
)
def test_a_question_that_is_not_exactly_one_is_refused(argv: list[str], capsys):
    code, out, err = run(capsys, "review-net", ROBOT, *argv)
    assert code == 2 and out == ""
    assert "review-net:" in err


def test_summary_on_the_robot_fixture_and_its_determinism(capsys):
    first_code, first, _err = run(capsys, "review-net", ROBOT, "--summary")
    second_code, second, _err = run(capsys, "review-net", ROBOT, "--summary")
    assert (first_code, second_code) == (0, 0)
    assert first == second, "one netlist must answer with one document"
    payload = json.loads(first)
    assert payload["schema"] == SCHEMA and payload["kind"] == "circuitSummary"
    assert payload["counts"] == {"parts": 49, "pins": 223, "nets": 64, "unconnected": 27}
    assert payload["duplicateDesignators"] == []
    assert payload["unknowns"] == []
    assert payload["relations"] == {"twoPin": 34, "parallel": 3, "series": 0}


def test_net_and_connection_on_the_robot_fixture(capsys):
    code, out, _err = run(capsys, "review-net", ROBOT, "--net", "GND")
    assert code == 0
    payload = json.loads(out)
    assert (payload["kind"], payload["net"], payload["memberCount"]) == (
        "netDescription", "GND", 48
    )
    assert payload["unproven"] is False
    code, out, _err = run(
        capsys, "review-net", ROBOT, "--from", "C11.1", "--to", "R7.2"
    )
    assert code == 0
    payload = json.loads(out)
    # C11 and R7 are the `between: [GND, VBUS]` pair the compiled program states.
    assert payload["relation"] == "parallel"
    assert payload["evidence"]["parallel"] == [
        {
            "parts": [
                {"designator": "C11", "source_id": "857ace24b23cf2e4"},
                {"designator": "R7", "source_id": "9a7bae9bddff3421"},
            ],
            "between": ["GND", "VBUS"],
        }
    ]


def test_part_on_the_robot_fixture(capsys):
    code, out, _err = run(capsys, "review-net", ROBOT, "--part", "U1")
    assert code == 0
    payload = json.loads(out)
    assert payload["kind"] == "partDescription"
    assert payload["part"]["designator"] == "U1"
    assert {"VCC", "GND", "VBUS"} <= {net["name"] for net in payload["nets"]}


#: The two robot-fixture instances the compiled program names between GND and
#: VBUS. Each designator has exactly one instance, so a per-end id can be named
#: for a real file too (697).
C11_ID = "857ace24b23cf2e4"
R7_ID = "9a7bae9bddff3421"

#: A path that does not exist: any refusal raised before the read must not
#: mention it, which is how "exit 2 and did not read the model" is proved.
MISSING = "tests/fixtures/NO_SUCH_697_MODEL.epro2"


def test_the_two_per_end_ids_on_the_robot_fixture(capsys):
    code, out, err = run(
        capsys,
        "review-net",
        ROBOT,
        "--from",
        "C11.1",
        "--to",
        "R7.2",
        "--from-source-id",
        C11_ID,
        "--to-source-id",
        R7_ID,
    )
    assert code == 0
    payload = json.loads(out)
    assert payload["relation"] == "parallel"
    assert (
        payload["from"]["source_id"],
        payload["to"]["source_id"],
    ) == (C11_ID, R7_ID)
    assert err == ""


@pytest.mark.parametrize(
    "argv",
    [
        # two identity sources for the same pair — even spelling the same id
        ["--from", "U15.1", "--to", "U15.8", "--source-id", "p1",
         "--from-source-id", "p1"],
        ["--from", "U15.1", "--to", "U15.8", "--source-id", "p1",
         "--to-source-id", "p2"],
        # a blank id names nothing
        ["--from", "U15.1", "--to", "U15.8", "--from-source-id", ""],
        ["--from", "U15.1", "--to", "U15.8", "--to-source-id", "   "],
        # one end each is a from/to question only
        ["--summary", "--from-source-id", "p1"],
        ["--net", "GND", "--to-source-id", "p2"],
        ["--part", "U15", "--from-source-id", "p1"],
        # ...and the half-given pair those flags belong to is still refused
        ["--from", "U15.1", "--from-source-id", "p1"],
    ],
)
def test_a_malformed_or_mixed_per_end_id_is_exit_two_before_the_read(argv, capsys):
    code, out, err = run(capsys, "review-net", MISSING, *argv)
    assert (code, out) == (2, "")
    # The refusal is the parameters', not the file's: nothing was read.
    assert "cannot read" not in err and "review-net:" in err


def test_the_legacy_source_id_still_answers_the_robot_fixture(capsys):
    code, out, _err = run(
        capsys, "review-net", ROBOT, "--from", "C11.1", "--to", "R7.2",
        "--source-id", C11_ID,
    )
    # `--source-id` constrains both ends: R7.2 is not on C11's instance, so the
    # old form cannot answer this pair — the gap 697 closes, refused as before.
    assert code == 2
    payload = json.loads(out)
    assert payload["relation"] == "unknown"
    assert payload["refusal"] == "unknown-pin"
    assert payload["ok"] is False


def test_an_unknown_net_is_refused_with_the_reason_and_exit_two(capsys):
    code, out, err = run(capsys, "review-net", ROBOT, "--net", "NO_SUCH_NET")
    assert code == 2
    payload = json.loads(out)
    assert payload["ok"] is False
    assert payload["refusal"]["kind"] == "unknown-net"
    assert "NO_SUCH_NET" in payload["refusal"]["message"] and "NO_SUCH_NET" in err


def test_an_empty_model_exits_three_and_is_never_a_clean_board(capsys):
    import argparse

    args = argparse.Namespace(
        file="empty.epro2",
        summary=True,
        net=None,
        part=None,
        from_pin=None,
        to_pin=None,
        source_id="",
    )
    code = reviewnet.run_cli_review_net(
        args, load_model=lambda path, view: (DesignModel(), None)
    )
    captured = capsys.readouterr()
    assert code == 3
    payload = json.loads(captured.out)
    assert payload["ok"] is False and payload["refusal"]["kind"] == "empty-model"
    assert "empty" in captured.err


# --------------------------------------------- 563C: the part-kind evidence


def test_part_description_carries_the_part_kind_evidence():
    """563C: `partDescription` states what the part **is**, and which signal said so."""
    from boardwise.core.circuitsemantics import part_kind_for

    view = view_of()
    payload, code = answer(view, kind=reviewnet.KIND_PART, part="U1")
    assert code == 0
    assert payload["partKind"] == part_kind_for(view, "U1", "u-U1")
    assert payload["partKind"] == {
        "designator": "U1",
        "source_id": "u-U1",
        "pin_count": 3,
        "kind": "ic",
        "basis": "prefix",
        "reason": payload["partKind"]["reason"],
    }
    # A two-pin part is read from its designator family, not asked to be an IC.
    r2, r2_code = answer(view, kind=reviewnet.KIND_PART, part="R2")
    assert r2_code == 0
    assert (r2["partKind"]["kind"], r2["partKind"]["basis"]) == (
        "resistor",
        "prefix",
    )
    # The other three answers stay as they were: no part reading rides along.
    for question in (
        {"kind": reviewnet.KIND_SUMMARY},
        {"kind": reviewnet.KIND_NET, "net": "A"},
        {
            "kind": reviewnet.KIND_CONNECTION,
            "from_pin": "R1.1",
            "to_pin": "C1.1",
        },
    ):
        other, other_code = answer(view, **question)
        assert other_code == 0 and "partKind" not in other
