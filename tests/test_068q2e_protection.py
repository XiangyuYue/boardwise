"""068Q2e — declared protection paths and single-open impacts.

Synthetic ENET documents only: the production parser builds the model and
``NetlistView.from_model`` is the same view the CLI adapter passes in. Every
assertion below is pinned to a named field so a regression names its cause.
"""

from __future__ import annotations

import pytest

from boardwise.core.netlist import NetlistView
from boardwise.engines.protection import analyze_protection
from boardwise.parsers.enet import enet_dict_to_model

STATES = {
    "F1": "closed",
    "R1": "closed",
    "R2": "closed",
    "R3": "closed",
    "R4": "closed",
    "JP1": "open",
    "C1": "open",
}

SPEC = {
    "source": "J1.1",
    "loads": ["U1.1", "U2.1"],
    "protection": "F1",
    "states": STATES,
}

OPENS = ["F1", "R1", "R2", "R3", "R4", "JP1"]


def _part(ref: str, nets: list[str]) -> dict:
    return {
        "props": {"Designator": ref},
        "pinInfoMap": {str(i): {"net": n} for i, n in enumerate(nets, 1)},
    }


def _pins(ref: str, mapping: dict[str, str]) -> dict:
    return {
        "props": {"Designator": ref},
        "pinInfoMap": {key: {"net": net} for key, net in mapping.items()},
    }


def _base() -> list[dict]:
    return [
        _part("J1", ["VIN", "GND"]),
        _part("U1", ["A", "GND"]),
        _part("U2", ["B", "GND"]),
        _part("F1", ["VIN", "BUS"]),
        _part("R1", ["BUS", "A"]),
        _part("R2", ["BUS", "B"]),
        _part("R3", ["VIN", "ALT"]),
        _part("R4", ["ALT", "MID"]),
        _part("JP1", ["MID", "BUS"]),
        _part("C1", ["VIN", "BUS"]),
    ]


def _replace(parts: list[dict], ref: str, part: dict) -> list[dict]:
    return [
        part if item["props"]["Designator"] == ref else item for item in parts
    ]


def _model(*parts: dict):
    return enet_dict_to_model(
        {
            "version": "1.0",
            "components": {
                part["props"]["Designator"]: part for part in parts
            },
        }
    )


def _view(*parts: dict) -> NetlistView:
    return NetlistView.from_model(_model(*parts))


def _run(parts=None, *, spec=None, states=None, opens=OPENS) -> dict:
    chosen = dict(SPEC if spec is None else spec)
    if states is not None:
        chosen["states"] = states
    return analyze_protection(
        _view(*(parts if parts is not None else _base())),
        chosen,
        single_opens=opens,
    )


def test_nominal_paths_match_declared_fields() -> None:
    result = _run()
    assert result["schema"] == "boardwise.protectionPaths/1"
    assert result["state"] == "assessed"
    assert result["singleOpens"] == OPENS
    assert result["gaps"] == []
    assert result["spec"]["source"] == "J1.1"

    u1 = result["loads"]["U1.1"]
    assert u1["before"] == {
        "status": "reachable",
        "nets": ["VIN", "BUS", "A"],
        "steps": [
            {"ref": "F1", "enter": "F1.1", "leave": "F1.2", "state": "closed"},
            {"ref": "R1", "enter": "R1.1", "leave": "R1.2", "state": "closed"},
        ],
        "gaps": [],
    }
    assert u1["coverage"] == "series"
    assert u1["gaps"] == []
    assert {ref: fault["impact"] for ref, fault in u1["faults"].items()} == {
        "F1": "lost",
        "R1": "lost",
        "R2": "retained",
        "R3": "retained",
        "R4": "retained",
        "JP1": "retained",
    }

    u2 = result["loads"]["U2.1"]
    assert u2["before"]["nets"] == ["VIN", "BUS", "B"]
    assert [step["ref"] for step in u2["before"]["steps"]] == ["F1", "R2"]
    assert u2["coverage"] == "series"
    assert u2["faults"]["F1"]["impact"] == "lost"
    assert u2["faults"]["R1"]["impact"] == "retained"
    assert u2["faults"]["R2"]["impact"] == "lost"


def test_reversed_link_is_walked_by_actual_pins() -> None:
    parts = _replace(_base(), "F1", _part("F1", ["BUS", "VIN"]))
    result = _run(parts)
    steps = result["loads"]["U1.1"]["before"]["steps"]
    assert len(steps) == 2
    assert steps[0] == {
        "ref": "F1",
        "enter": "F1.2",
        "leave": "F1.1",
        "state": "closed",
    }
    assert steps[1]["enter"] == "R1.1"
    assert result["loads"]["U1.1"]["coverage"] == "series"


def test_long_bypass_keeps_a_load_reachable() -> None:
    result = _run(states={**STATES, "JP1": "closed"})
    u1 = result["loads"]["U1.1"]
    after = u1["faults"]["F1"]["after"]
    assert after["status"] == "reachable"
    assert after["nets"] == ["VIN", "ALT", "MID", "BUS", "A"]
    assert [
        (step["ref"], step["enter"], step["leave"]) for step in after["steps"]
    ] == [
        ("R3", "R3.1", "R3.2"),
        ("R4", "R4.1", "R4.2"),
        ("JP1", "JP1.1", "JP1.2"),
        ("R1", "R1.1", "R1.2"),
    ]
    assert u1["coverage"] == "bypass"
    assert result["state"] == "assessed"


def test_undeclared_link_is_possible_only() -> None:
    states = {key: value for key, value in STATES.items() if key != "JP1"}
    result = _run(states=states)
    u1 = result["loads"]["U1.1"]
    assert u1["before"]["status"] == "reachable"
    after = u1["faults"]["F1"]["after"]
    assert after["status"] == "unknown"
    assert after["nets"] == ["VIN", "ALT", "MID", "BUS", "A"]
    assert [step["ref"] for step in after["steps"]] == [
        "R3",
        "R4",
        "JP1",
        "R1",
    ]
    assert after["steps"][2]["state"] == "unknown"
    assert after["gaps"] == ["states.JP1"]
    assert u1["coverage"] == "unknown"
    assert u1["gaps"] == ["states.JP1"]
    assert result["state"] == "partial"
    assert result["gaps"] == ["states.JP1"]


def test_missing_state_only_affects_requested_faults() -> None:
    states = {**STATES, "JP1": "closed"}
    del states["F1"]
    full = _run(states=states)
    assert all(v["coverage"] == "bypass" and not v["gaps"] for v in full["loads"].values())
    assert full["loads"]["U1.1"]["faults"]["JP1"]["impact"] == "unknown"
    assert full["gaps"] == ["states.F1"] and full["state"] == "partial"
    narrow = _run(states=states, opens=["F1"])
    assert narrow["gaps"] == [] and narrow["state"] == "assessed"


def test_already_open_part_is_never_a_new_loss() -> None:
    result = _run(states={**STATES, "F1": "open"})
    u1 = result["loads"]["U1.1"]
    assert u1["before"]["status"] == "absent"
    assert u1["coverage"] == "absent"
    assert {fault["impact"] for fault in u1["faults"].values()} == {"absent"}
    assert result["state"] == "assessed"


def test_missing_role_is_a_gap_independent_of_opens() -> None:
    spec = {key: value for key, value in SPEC.items() if key != "protection"}
    result = _run(spec=spec)
    u1 = result["loads"]["U1.1"]
    assert u1["coverage"] == "unknown"
    assert u1["gaps"] == ["protection"]
    assert u1["faults"]["F1"]["impact"] == "lost"
    assert u1["faults"]["F1"]["after"]["status"] == "absent"
    assert "protection" not in result["spec"]
    assert result["state"] == "partial"


def test_renamed_part_and_pins_are_used_verbatim() -> None:
    parts = _replace(_base(), "F1", _pins("FU1", {"7": "VIN", "9": "BUS"}))
    states = {key: value for key, value in STATES.items() if key != "F1"}
    states["FU1"] = "closed"
    spec = {
        "source": "J1.1",
        "loads": ["U1.1", "U2.1"],
        "protection": "FU1",
        "states": states,
    }
    result = _run(parts, spec=spec, opens=["FU1", "R1"])
    u1 = result["loads"]["U1.1"]
    assert u1["before"]["steps"][0] == {
        "ref": "FU1",
        "enter": "FU1.7",
        "leave": "FU1.9",
        "state": "closed",
    }
    assert u1["coverage"] == "series"
    assert list(u1["faults"]) == ["FU1", "R1"]
    assert result["singleOpens"] == ["FU1", "R1"]


def test_parallel_links_stay_distinct_edges() -> None:
    parts = [
        _part("J1", ["VIN", "GND"]),
        _part("U1", ["A", "GND"]),
        _part("F1", ["VIN", "BUS"]),
        _part("R1", ["VIN", "BUS"]),
        _part("R2", ["BUS", "A"]),
    ]
    spec = {
        "source": "J1.1",
        "loads": ["U1.1"],
        "protection": "F1",
        "states": {"F1": "closed", "R1": "closed", "R2": "closed"},
    }
    result = _run(parts, spec=spec, opens=["F1", "R1", "R2"])
    u1 = result["loads"]["U1.1"]
    assert u1["before"]["steps"][0]["ref"] == "F1"
    after = u1["faults"]["F1"]["after"]
    assert after["status"] == "reachable"
    assert after["steps"][0]["ref"] == "R1"
    assert u1["faults"]["F1"]["impact"] == "retained"
    assert u1["coverage"] == "bypass"


def test_explicit_single_opens_keep_the_declared_protection() -> None:
    result = _run(opens=["R2"])
    assert result["singleOpens"] == ["R2", "F1"]
    u1 = result["loads"]["U1.1"]
    assert list(u1["faults"]) == ["R2", "F1"]
    assert u1["coverage"] == "series"

    default = _run(opens=None)
    assert default["singleOpens"] == [
        "F1",
        "R1",
        "R2",
        "R3",
        "R4",
        "JP1",
        "C1",
    ]
    assert set(default["loads"]["U1.1"]["faults"]) == set(default["singleOpens"])


def test_non_two_terminal_part_is_refused() -> None:
    parts = [*_base(), _part("Q1", ["VIN", "A", "GND"])]
    with pytest.raises(ValueError, match="two-terminal"):
        _run(parts)


def test_ambiguous_designator_is_refused() -> None:
    model = _model(*_base())
    model.duplicate_designators.append("R4")
    view = NetlistView.from_model(model)
    with pytest.raises(ValueError, match="ambiguous"):
        analyze_protection(view, SPEC, single_opens=OPENS)


def test_unproven_net_is_not_a_proven_path() -> None:
    model = _model(*_base())
    model.unproven_nets["BUS"] = ("P1",)
    view = NetlistView.from_model(model)
    result = analyze_protection(view, SPEC, single_opens=OPENS)
    u1 = result["loads"]["U1.1"]
    assert u1["before"]["status"] == "unknown"
    assert u1["before"]["nets"] == []
    # Only declared-closed links are needed evidence; open parts are skipped.
    for pin in ("F1.2", "R1.1", "R2.1"):
        assert pin in u1["before"]["gaps"]
    assert result["state"] == "partial"


def test_undeclared_states_are_possibly_closed() -> None:
    spec = {
        "source": "J1.1",
        "loads": ["U1.1"],
        "protection": "F1",
        "states": {},
    }
    result = _run(spec=spec)
    u1 = result["loads"]["U1.1"]
    assert u1["before"]["status"] == "unknown"
    assert u1["before"]["steps"] == [
        {"ref": "F1", "enter": "F1.1", "leave": "F1.2", "state": "unknown"},
        {"ref": "R1", "enter": "R1.1", "leave": "R1.2", "state": "unknown"},
    ]
    assert u1["before"]["gaps"] == ["states.F1", "states.R1"]
    assert result["state"] == "partial"


def test_unknown_before_with_absent_after_is_not_a_loss() -> None:
    parts = [
        _part("J1", ["VIN", "GND"]),
        _part("U1", ["A", "GND"]),
        _part("F1", ["VIN", "BUS"]),
        _part("R9", ["BUS", "A"]),
    ]
    spec = {
        "source": "J1.1",
        "loads": ["U1.1"],
        "protection": "F1",
        "states": {"F1": "closed"},
    }
    result = analyze_protection(
        _view(*parts), spec, single_opens=["F1", "R9"]
    )
    u1 = result["loads"]["U1.1"]
    assert u1["before"]["status"] == "unknown"
    assert u1["before"]["gaps"] == ["states.R9"]
    assert u1["faults"]["R9"]["after"]["status"] == "absent"
    assert u1["faults"]["R9"]["impact"] == "unknown"
    assert result["state"] == "partial"


def test_missing_load_pin_makes_only_that_load_unknown() -> None:
    parts = _replace(
        _base(),
        "U2",
        {"props": {"Designator": "U2"}, "pinInfoMap": {"2": {"net": "GND"}}},
    )
    result = _run(parts)
    u2 = result["loads"]["U2.1"]
    assert u2["before"] == {
        "status": "unknown",
        "nets": [],
        "steps": [],
        "gaps": ["U2.1"],
    }
    assert u2["coverage"] == "unknown"
    assert result["loads"]["U1.1"]["coverage"] == "series"
    assert result["state"] == "partial"


def test_missing_source_pin_is_an_evidenced_gap() -> None:
    result = _run(spec={**SPEC, "source": "J1.3"})
    u1 = result["loads"]["U1.1"]
    assert u1["before"]["status"] == "unknown"
    assert u1["before"]["gaps"] == ["J1.3"]
    assert result["state"] == "partial"


_ILLEGAL_SPECS = [
    pytest.param({**SPEC, "states": {"U1": "closed"}}, id="endpoint-state"),
    pytest.param([], id="not-an-object"),
    pytest.param({**SPEC, "extra": 1}, id="unknown-field"),
    pytest.param(
        {key: value for key, value in SPEC.items() if key != "states"},
        id="missing-states",
    ),
    pytest.param({**SPEC, "loads": []}, id="empty-loads"),
    pytest.param(
        {**SPEC, "loads": ["U1.1", "U1.1"]}, id="duplicate-load"
    ),
    pytest.param({**SPEC, "loads": ["U1"]}, id="unparseable-load"),
    pytest.param({**SPEC, "source": "J1"}, id="unparseable-source"),
    pytest.param(
        {**SPEC, "states": {**STATES, "F1": "maybe"}}, id="bad-state"
    ),
    pytest.param(
        {**SPEC, "states": {**STATES, "ZZ": "open"}},
        id="unknown-state-part",
    ),
    pytest.param(
        {**SPEC, "protection": "U1"}, id="protection-is-load-part"
    ),
    pytest.param({**SPEC, "protection": "ZZ"}, id="protection-unknown"),
]


@pytest.mark.parametrize("spec", _ILLEGAL_SPECS)
def test_illegal_spec_is_refused(spec) -> None:
    with pytest.raises(ValueError):
        _run(spec=spec)


@pytest.mark.parametrize(
    "opens",
    [[], ["R1", "R1"], ["ZZ"], ["U1"], [3]],
    ids=["empty", "duplicate", "unknown", "endpoint", "not-a-name"],
)
def test_illegal_single_opens_are_refused(opens) -> None:
    with pytest.raises(ValueError):
        _run(opens=opens)
