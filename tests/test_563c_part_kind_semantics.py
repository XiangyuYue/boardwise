"""563C — the device-kind evidence projection (``boardwise.partKindProjection/1``).

What this file pins:

1. every **instance** gets one record — a designator two entries answer to is
   two rows, and a repeated one is neither merged nor picked between;
2. ``kind`` / ``basis`` / ``reason`` are ``partkind.classify_part``'s own answer,
   so an ``unknown`` with an empty basis stays exactly that and no reason is
   composed here;
3. the raw-netlist adapter reads only the four fields
   ``core.candidate.candidate_from_netlist`` already maps (``Value``,
   ``Supplier Footprint``/``Footprint``, ``Manufacturer Part``, ``DeviceName``),
   and the ``U``-designated 330 kΩ resistor is a **resistor**, not an IC;
4. no shelf is read when the caller hands none over;
5. ``to_c`` is deterministic, escaped and one line per instance, and
   ``verify_part_kinds`` refuses any edited record;
6. ``boardwise.circuitSemantics/1`` is untouched, and the two 652 exits state
   the same ``partKind`` for the same instance while summary/net/connection and
   the exit codes stay as they were.
"""

from __future__ import annotations

import json

import pytest

from boardwise.commands import drawexplain, reviewnet
from boardwise.core import parts as core_parts
from boardwise.core.circuitsemantics import (
    PART_KIND_HEADER,
    PART_KIND_SCHEMA,
    SCHEMA,
    compile_part_kinds,
    compile_semantics,
    part_kind_for,
    part_kinds_to_c,
    verify_part_kinds,
    verify_semantics,
)
from boardwise.core.model import Component, DesignModel, Net, Pin
from boardwise.core.netlist import (
    Netlist,
    NetlistPart,
    NetlistPin,
    NetlistView,
    read_netlist_document,
)
from boardwise.core.partkind import PartDeclarations, classify_part

THREE_PINS = ("VCC", "GND", "")


def _pin(number: str, net: str) -> dict:
    return {"name": number, "number": number, "net": net}


def _entry(designator: str, nets: tuple[str, ...], **props: str) -> dict:
    return {
        "props": {"Designator": designator, **props},
        "pinInfoMap": {
            f"{index}": _pin(f"{index}", net)
            for index, net in enumerate(nets, start=1)
        },
    }


#: A raw netlist stating one ordinary part of each family, the `U`-designated
#: resistor 190 was opened for, and one part nobody declares anything about.
RAW = {
    "r1": _entry(
        "R1", ("A", "B"), Value="10kΩ", **{"Supplier Footprint": "RES-TH_L9.5W12.5"}
    ),
    "c1": _entry(
        "C1", ("A", "B"), Value="100nF", **{"Supplier Footprint": "CAP-TH_L5.0W2.5"}
    ),
    "u3": _entry("U3", ("VCC", "GND", "", "", "", "", "", ""), Value="STM32F103C8T6 单片机"),
    "u4": _entry(
        "U4",
        THREE_PINS,
        Value="330kΩ ±1% 1/4W 厚膜电阻",
        **{"Manufacturer Part": "FRC1206J334TS"},
    ),
    "z9": _entry("Z9", ("A", "")),
}

#: The same board as a normalized model, declared through the component fields
#: ``partkind.declarations_of`` reads.
MODEL = {
    "R1": Component(
        uid="u-R1", designator="R1", value="10kΩ", footprint="RES-TH_L9.5W12.5"
    ),
    "C1": Component(
        uid="u-C1", designator="C1", value="100nF", footprint="CAP-TH_L5.0W2.5"
    ),
    "U3": Component(uid="u-U3", designator="U3", value="STM32F103C8T6 单片机"),
    "U4": Component(
        uid="u-U4",
        designator="U4",
        value="330kΩ ±1% 1/4W 厚膜电阻",
        mpn="FRC1206J334TS",
    ),
    "Z9": Component(uid="u-Z9", designator="Z9"),
}


def _with_pins(components: dict[str, Component]) -> dict[str, Component]:
    """Give every component the pins its designator's raw entry states."""
    out: dict[str, Component] = {}
    for designator, component in components.items():
        nets = next(
            entry["pinInfoMap"]
            for entry in RAW.values()
            if entry["props"]["Designator"] == designator
        )
        component.pins = [
            Pin(number=number, name=number, net=info["net"] or None)
            for number, info in nets.items()
        ]
        out[designator] = component
    return out


def _raw_view(components: dict[str, dict]) -> NetlistView:
    return NetlistView.from_netlist(
        read_netlist_document({"version": "2.0.0", "components": components})
    )


class _ModelView:
    """NetlistView over a model built from ``components`` (one Net per net name)."""

    @staticmethod
    def of(components: dict[str, Component]) -> NetlistView:
        nets: dict[str, list[tuple[str, str]]] = {}
        for designator, component in components.items():
            for pin in component.pins:
                if pin.net:
                    nets.setdefault(str(pin.net), []).append(
                        (designator, str(pin.number))
                    )
        return NetlistView.from_model(
            DesignModel(
                components=dict(components),
                nets={
                    name: Net(name=name, pins=members)
                    for name, members in nets.items()
                },
            )
        )


def raw_view() -> NetlistView:
    return _raw_view(RAW)


def model_view() -> NetlistView:
    return _ModelView.of(_with_pins(MODEL))


def kinds(view: NetlistView) -> dict[tuple[str, str], str]:
    return {
        (part["designator"], part["source_id"]): part["kind"]
        for part in compile_part_kinds(view)["parts"]
    }


# ------------------------------------------------------------- the projection


def test_the_projection_states_one_record_per_instance_with_its_evidence():
    projection = compile_part_kinds(raw_view())
    assert projection["schema"] == PART_KIND_SCHEMA
    assert [(part["designator"], part["source_id"], part["pin_count"])
            for part in projection["parts"]] == [
        ("R1", "r1", 2),
        ("C1", "c1", 2),
        ("U3", "u3", 8),
        ("U4", "u4", 3),
        ("Z9", "z9", 2),
    ]
    assert [part["kind"] for part in projection["parts"]] == [
        "resistor",
        "capacitor",
        "ic",
        "resistor",
        "unknown",
    ]
    assert [part["basis"] for part in projection["parts"]] == [
        "metadata",
        "metadata",
        "metadata",
        "metadata",
        "",
    ]
    # The reason is `classify_part`'s own sentence, quoting the word that won.
    u4 = next(part for part in projection["parts"] if part["designator"] == "U4")
    assert "resistor" in u4["reason"] and "电阻" in u4["reason"]


def test_the_model_source_reads_the_same_answers_off_the_component():
    assert kinds(model_view()) == {
        (name, f"u-{name}"): kind
        for (name, _sid), kind in kinds(raw_view()).items()
    }


def test_a_u_designated_resistor_is_a_resistor_not_an_ic():
    """190's reported part: the letter must not decide against the metadata."""
    raw = part_kind_for(raw_view(), "U4", "u4")
    model = part_kind_for(model_view(), "U4", "u-U4")
    for record in (raw, model):
        assert record is not None
        assert record["kind"] == "resistor"
        assert record["basis"] == "metadata"
        assert "ic" not in record["reason"].lower()
    # The same 330 kΩ part without its declarations *is* read as an IC by the
    # designator fallback — which is exactly the hole the metadata read closes.
    bare = classify_part(None, PartDeclarations(designator="U4", pins=3))
    assert (bare.kind, bare.basis) == ("ic", "prefix")


def test_same_name_instances_are_two_rows_and_are_never_merged():
    view = _raw_view(
        {
            "p1": _entry("U15", THREE_PINS, Value="LM358 运算放大器"),
            "p2": _entry("U15", THREE_PINS, Value="330kΩ 电阻"),
        }
    )
    projection = compile_part_kinds(view)
    assert [(part["designator"], part["source_id"], part["kind"])
            for part in projection["parts"]] == [
        ("U15", "p1", "ic"),
        ("U15", "p2", "resistor"),
    ]
    text = part_kinds_to_c(projection)
    assert 'part_kind("U15@p1", "ic", "metadata");' in text
    assert 'part_kind("U15@p2", "resistor", "metadata");' in text
    # A per-instance read: the pair the exit resolved is the one answered.
    assert part_kind_for(view, "U15", "p2")["kind"] == "resistor"
    assert part_kind_for(view, "U15", "p3") is None


def test_an_undeclared_part_is_unknown_with_no_invented_reason():
    record = part_kind_for(raw_view(), "Z9", "z9")
    assert record == {
        "designator": "Z9",
        "source_id": "z9",
        "pin_count": 2,
        "kind": "unknown",
        "basis": "",
        "reason": classify_part(None, PartDeclarations(designator="Z9")).reason,
    }
    assert record["reason"]  # the honest sentence, not silence and not a guess
    assert "IC" in record["reason"]


def test_no_shelf_is_read_when_the_caller_hands_none_over(monkeypatch):
    def _refuse(*_args, **_kwargs):
        raise AssertionError("the part-kind projection read the shelf")

    monkeypatch.setattr(core_parts, "resolve_component_facts", _refuse)
    monkeypatch.setattr(core_parts, "load_libraries", _refuse)
    assert kinds(raw_view()) != {}
    assert kinds(model_view()) != {}


def test_each_call_compiles_a_fresh_document():
    first = compile_part_kinds(raw_view())
    second = compile_part_kinds(raw_view())
    assert json.dumps(first, ensure_ascii=False, sort_keys=True) == json.dumps(
        second, ensure_ascii=False, sort_keys=True
    )
    first["parts"].clear()
    assert len(compile_part_kinds(raw_view())["parts"]) == 5


# --------------------------------------------------------------- the C text


def test_the_c_text_is_one_escaped_line_per_instance():
    view = _raw_view(
        {
            'p"1': _entry('R"1', ("A", "B"), Value="10kΩ"),
            "源1": _entry("C2", ("A", "B"), Value="100nF"),
        }
    )
    text = part_kinds_to_c(compile_part_kinds(view))
    assert text.splitlines() == [
        PART_KIND_HEADER,
        'part_kind("R\\"1@p\\"1", "resistor", "prefix");',
        'part_kind("C2@\\u6e901", "capacitor", "prefix");',
    ]
    # Escaped, so a hostile name cannot forge a statement: exactly two
    # `part_kind(` starts and no line break smuggled in by the name itself.
    assert text.count("part_kind(") == 2
    assert text == part_kinds_to_c(compile_part_kinds(_raw_view({
        'p"1': _entry('R"1', ("A", "B"), Value="10kΩ"),
        "源1": _entry("C2", ("A", "B"), Value="100nF"),
    })))


def test_part_kinds_to_c_refuses_something_that_is_not_a_projection():
    with pytest.raises(TypeError):
        part_kinds_to_c([{"designator": "R1"}])  # type: ignore[arg-type]


# -------------------------------------------------------------- verification


def test_verify_accepts_the_compiled_projection_and_refuses_every_edit():
    view = raw_view()
    projection = compile_part_kinds(view)
    assert verify_part_kinds(view, projection) is True
    assert verify_part_kinds(view, {"schema": PART_KIND_SCHEMA, "parts": []}) is False
    assert verify_part_kinds(view, None) is False  # type: ignore[arg-type]

    edits = {
        "kind": ("R1", "kind", "capacitor"),
        "basis": ("R1", "basis", "prefix"),
        "reason": ("R1", "reason", "the part's own name or footprint says resistor"),
        "pin_count": ("R1", "pin_count", 3),
        "pin_count-type": ("R1", "pin_count", True),
        "source_id": ("R1", "source_id", "other"),
    }
    for name, (designator, field, value) in edits.items():
        edited = compile_part_kinds(view)
        record = next(p for p in edited["parts"] if p["designator"] == designator)
        record[field] = value
        assert verify_part_kinds(view, edited) is False, name

    dropped = compile_part_kinds(view)
    dropped["parts"].pop()
    assert verify_part_kinds(view, dropped) is False

    reordered = compile_part_kinds(view)
    reordered["parts"].reverse()
    assert verify_part_kinds(view, reordered) is False


# ------------------------------------------------- the topology program stays


def test_circuit_semantics_is_untouched_by_the_part_kind_projection():
    view = raw_view()
    program = compile_semantics(view).as_dict()
    assert program["schema"] == SCHEMA
    assert set(program) == {
        "schema", "parts", "pins", "nets", "unconnected", "relations", "unknowns"
    }
    dumped = json.dumps(program, ensure_ascii=False)
    assert "partKind" not in dumped and "part_kind" not in dumped
    assert "part_kind(" not in compile_semantics(view).to_c()
    assert verify_semantics(view, program) is True
    assert set(program["relations"]) == {"two_pin", "parallel", "series"}


# ------------------------------------------------------- the two 652 exports


def test_both_exits_state_the_same_part_kind_and_nothing_else_changes():
    view = model_view()
    reviewed, review_code = reviewnet.answer_query(
        view, kind=reviewnet.KIND_PART, part="U4"
    )
    explained, draw_code = drawexplain.answer(
        view, kind=drawexplain.KIND_PART, part="U4"
    )
    assert (review_code, draw_code) == (0, 0)
    assert reviewed["partKind"] == explained["partKind"]
    assert reviewed["partKind"] == part_kind_for(view, "U4", "u-U4")
    assert reviewed["partKind"]["kind"] == "resistor"

    # The other three answers carry no part reading at all.
    for module in (reviewnet, drawexplain):
        asked = (
            module.answer_query
            if module is reviewnet
            else module.answer
        )
        other_summary, code = asked(view, kind=module.KIND_SUMMARY)
        assert code == 0 and "partKind" not in other_summary
        other_net, code = asked(view, kind=module.KIND_NET, net="VCC")
        assert code == 0 and "partKind" not in other_net
        connection, code = asked(
            view, kind=module.KIND_CONNECTION, from_pin="R1.1", to_pin="C1.1"
        )
        assert code == 0 and "partKind" not in connection

    # A refused name keeps its refusal kind and exit code.
    refused, refused_code = reviewnet.answer_query(
        view, kind=reviewnet.KIND_PART, part="NO_SUCH_PART"
    )
    assert refused_code == 2 and refused["refusal"]["kind"] == "unknown-designator"
    assert "partKind" not in refused


# ------------------------------- the same identity stated twice, and the shelf


def _duplicate_identity_view() -> NetlistView:
    """Two entries with **both** fields equal, declaring different kinds.

    A raw document cannot spell this (its component keys are unique), but the
    view's own contract is "keep repeated instances": the two rows are two
    sources, and each must be read from **its own** object — a name lookup would
    hand the second entry the first one's declarations.
    """
    def _part(value: str) -> NetlistPart:
        return NetlistPart(
            designator="U7",
            pins=[
                NetlistPin(number=number, name=number, net=net, key=number)
                for number, net in (("1", "VCC"), ("2", "GND"), ("3", ""))
            ],
            source_id="same",
            props={"Designator": "U7", "Value": value},
        )

    return NetlistView.from_netlist(
        Netlist(parts=[_part("330kΩ 厚膜电阻"), _part("STM32F103 单片机")])
    )


def test_two_entries_sharing_designator_and_source_id_are_read_separately():
    view = _duplicate_identity_view()
    projection = compile_part_kinds(view)
    assert [(part["designator"], part["source_id"], part["kind"])
            for part in projection["parts"]] == [
        ("U7", "same", "resistor"),
        ("U7", "same", "ic"),
    ]
    # The pair is not one instance, so there is no record to hand back.
    assert part_kind_for(view, "U7", "same") is None


class _FakeEntry:
    """The three fields `partkind`'s 039 gate and category read."""

    mpn = "FAKE-MPN"
    lcsc = ""
    category = "ic"
    facts_trust = "verified"
    category_trust = "verified"


class _FakeShelf:
    parts = [_FakeEntry()]


def test_an_explicit_library_is_actually_consulted():
    view = _raw_view(
        {"z8": _entry("Z8", THREE_PINS, **{"Manufacturer Part": "FAKE-MPN"})}
    )
    bare = compile_part_kinds(view)["parts"][0]
    assert (bare["kind"], bare["basis"]) == ("unknown", "")
    shelved = compile_part_kinds(view, library=_FakeShelf())["parts"][0]
    assert (shelved["kind"], shelved["basis"]) == ("ic", "shelf")
    assert "shelf category 'ic'" in shelved["reason"]
    assert verify_part_kinds(view, compile_part_kinds(view, library=_FakeShelf()),
                            library=_FakeShelf()) is True
    assert verify_part_kinds(view, compile_part_kinds(view)) is True
    # The shelf-less and the shelved readings are different documents.
    assert shelved != bare
