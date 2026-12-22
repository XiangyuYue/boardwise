"""Opt-in upstream enrichment of an automatic first draft (``intentproposer``).

Every input here is embedded synthetic text; the tests read no evidence
directory and no external path.  Three representative end-to-end cases exercise
the official readability gate and ``test_p3_rail_stems``' independent pin-axis
ruler (``_axis_stem_defects``), with the un-enriched draft as the live control.
The remaining tests pin the narrow abstention contract, user-statement
priority, purity, idempotence, round-trip and order independence.
"""
from __future__ import annotations

import copy
import json
from dataclasses import replace

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.geometry import transform_point
from boardwise.core.layoutplan import LayoutSegment
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolProfile
from boardwise.engines import drawcompiler as dc
from boardwise.engines import intentproposer as ip
from boardwise.engines import readability
import test_p3_rail_stems as ruler

_PAGE_BOX = (0.0, 0.0, 1170.0, 825.0)
_SOURCE = "synthetic offline profile for opt-in auto first-draft enrichment"


def _budget():
    return dc.CompileBudget(
        page_box=_PAGE_BOX,
        min_candidates=1,
        max_candidates=1,
        spacing_ladder=(1.0,),
        time_budget_s=5.0,
    )


# --------------------------------------------------------------- raw profiles
def _res_doc():
    return {
        "symbolRef": "RES", "title": "RES", "body": [-10, -4, 10, 4],
        "pins": [
            {"number": "1", "name": "1", "tip": [-20, 0], "direction": "left",
             "length": 10},
            {"number": "2", "name": "2", "tip": [20, 0], "direction": "right",
             "length": 10},
        ],
        "source": _SOURCE,
    }


def _cap_doc():
    return {
        "symbolRef": "CAP", "title": "CAP", "body": [-10, -8, 10, 8],
        "pins": [
            {"number": "1", "name": "1", "tip": [-20, 0], "direction": "left",
             "length": 10},
            {"number": "2", "name": "2", "tip": [20, 0], "direction": "right",
             "length": 10},
        ],
        "source": _SOURCE,
    }


def _gnd_doc():
    return {
        "symbolRef": "PWR-GND", "title": "PWR-GND", "body": [-10, -19, 10, 0],
        "pins": [{"number": "1", "name": "Pin1", "tip": [0, 0],
                  "direction": "up"}],
        "source": _SOURCE,
    }


def _vcc_doc():
    return {
        "symbolRef": "PWR-VCC", "title": "PWR-VCC", "body": [-5, 0, 5, 10],
        "pins": [{"number": "1", "name": "Pin1", "tip": [0, 0],
                  "direction": "down"}],
        "source": _SOURCE,
    }


def _ic_1pin_doc():
    return {
        "symbolRef": "IC1", "title": "IC1", "body": [-10, -5, 40, 5],
        "pins": [{"number": "1", "name": "OUT", "tip": [50, 0],
                  "direction": "right", "length": 10}],
        "source": _SOURCE,
    }


def _host_4pin_doc():
    return {
        "symbolRef": "IC1", "title": "IC1", "body": [-10, -25, 40, 15],
        "pins": [
            {"number": str(n), "name": name, "tip": [50, y],
             "direction": "right", "length": 10}
            for n, name, y in ((1, "PA", 10), (2, "PB", 0),
                               (3, "PC", -10), (4, "PD", -20))
        ],
        "source": _SOURCE,
    }


def _led_doc():
    return {
        "symbolRef": "LED", "title": "LED", "body": [-10, -5, 10, 5],
        "pins": [
            {"number": "1", "name": "A", "tip": [-20, 0], "direction": "left",
             "length": 10},
            {"number": "2", "name": "K", "tip": [20, 0], "direction": "right",
             "length": 10},
        ],
        "source": _SOURCE,
    }


def _ind_doc():
    return {
        "symbolRef": "IND", "title": "IND",
        "body": [-17.399485289988565, -0.45000740899298464,
                 17.185445319907032, 4.859512194931049],
        "pins": [
            {"number": "1", "name": "1", "tip": [-20, 0], "direction": "left",
             "length": 2.600514710011435},
            {"number": "2", "name": "2", "tip": [20, 0], "direction": "right",
             "length": 2.814554680092968},
        ],
        "source": _SOURCE,
    }


# --------------------------------------------------------------- raw inputs
def _series_raw():
    circuit = {
        "parts": [
            {"id": "U1", "symbolRef": "IC1", "value": "X"},
            {"id": "R1", "symbolRef": "RES", "value": "1k"},
            {"id": "R2", "symbolRef": "RES", "value": "1k"},
        ],
        "nets": [
            {"id": "OUT", "class": "signal", "members": ["U1.1", "R1.1"]},
            {"id": "MID", "class": "signal", "members": ["R1.2", "R2.1"]},
            {"id": "GND", "class": "gnd", "members": ["R2.2"]},
        ],
    }
    presentation = {
        "grammarRef": "mixed-island",
        "modules": [{"id": "BLK", "core": "U1", "parts": ["U1", "R1", "R2"]}],
    }
    profiles = {
        "IC1": _ic_1pin_doc(), "RES": _res_doc(),
        "PWR-GND": _gnd_doc(), "PWR-VCC": _vcc_doc(),
    }
    return circuit, presentation, profiles


def _fanout_raw():
    circuit = {
        "parts": [
            {"id": "U1", "symbolRef": "IC1", "value": "X"},
            {"id": "R1", "symbolRef": "RES", "value": "R1"},
            {"id": "R2", "symbolRef": "RES", "value": "R2"},
            {"id": "C1", "symbolRef": "CAP", "value": "C1"},
        ],
        "nets": [
            {"id": "OUT", "class": "signal",
             "members": ["U1.1", "R1.1", "R2.1", "C1.1"]},
            {"id": "GND", "class": "gnd", "members": ["R1.2", "R2.2", "C1.2"]},
        ],
    }
    presentation = {
        "grammarRef": "mixed-island",
        "modules": [{"id": "BLK", "core": "U1",
                     "parts": ["U1", "R1", "R2", "C1"]}],
    }
    profiles = {
        "IC1": _ic_1pin_doc(), "RES": _res_doc(), "CAP": _cap_doc(),
        "PWR-GND": _gnd_doc(), "PWR-VCC": _vcc_doc(),
    }
    return circuit, presentation, profiles


def _host_raw():
    circuit = {
        "parts": [
            {"id": "U1", "symbolRef": "IC1", "value": "X"},
            {"id": "R1", "symbolRef": "RES", "value": "R1"},
            {"id": "C1", "symbolRef": "CAP", "value": "C1"},
            {"id": "L1", "symbolRef": "IND", "value": "L1"},
            {"id": "D1", "symbolRef": "LED", "value": "D1"},
        ],
        "nets": [
            {"id": "PA", "class": "signal", "members": ["U1.1", "R1.1"]},
            {"id": "PB", "class": "signal", "members": ["U1.2", "C1.1"]},
            {"id": "PC", "class": "signal", "members": ["U1.3", "L1.1"]},
            {"id": "PD", "class": "signal", "members": ["U1.4", "D1.1"]},
            {"id": "GND", "class": "gnd",
             "members": ["R1.2", "C1.2", "L1.2", "D1.2"]},
        ],
    }
    presentation = {
        "grammarRef": "mixed-island",
        "modules": [{"id": "BLK", "core": "U1",
                     "parts": ["U1", "R1", "C1", "L1", "D1"]}],
    }
    profiles = {
        "IC1": _host_4pin_doc(), "RES": _res_doc(), "CAP": _cap_doc(),
        "IND": _ind_doc(), "LED": _led_doc(),
        "PWR-GND": _gnd_doc(), "PWR-VCC": _vcc_doc(),
    }
    return circuit, presentation, profiles


def _parse(raw):
    circuit_json, presentation_json, profiles_json = raw
    return (
        CircuitSpec.from_dict(copy.deepcopy(circuit_json)),
        PresentationSpec.from_dict(copy.deepcopy(presentation_json)),
        {key: SymbolProfile.from_dict(copy.deepcopy(value))
         for key, value in profiles_json.items()},
    )


# --------------------------------------------------------------- gate helpers
def _axis_expectations(circuit, plan, profiles):
    """(member, net, tip from placed derivation, outward axis from profile)."""
    netlist = readability.derive_netlist(plan, profiles)
    places = {part.part_id: part for part in plan.parts}
    expectations = []
    for net in circuit.nets:
        for member in net.members:
            part_id, dot, token = member.partition(".")
            assert dot and part_id in places, member
            part = places[part_id]
            profile = profiles[part.symbol_ref]
            pin = ruler._pin_for(profile, token)
            dx, dy = ruler._DIRECTIONS[pin.direction]
            mx, my = transform_point(
                dx, dy, rotation=part.rotation, mirror=part.mirror,
                ox=0.0, oy=0.0,
            )
            expectations.append(
                (member, net.id, netlist.pin_points[member], (mx, my))
            )
    return expectations, netlist


def _assert_connected(circuit, plan, profiles):
    expected = sorted(member for net in circuit.nets for member in net.members)
    netlist = readability.derive_netlist(plan, profiles)
    assert sorted(netlist.wired_pins) == expected
    for net in circuit.nets:
        group = tuple(sorted(net.members))
        for member in net.members:
            assert netlist.pin_group.get(member) == group, member
    return netlist


def _compiled(circuit, presentation, profiles):
    compiled = dc.compile(circuit, presentation, profiles, _budget())
    assert compiled.ok is True
    assert len(compiled.candidates) == 1
    plan = compiled.candidates[0]
    gate = readability.check(
        plan, circuit, presentation, profiles,
        grammar_checker=dc.check_grammar, page_box=_PAGE_BOX,
    )
    grammar = dc.check_grammar(plan, circuit, presentation, profiles)
    assert plan.labels == []
    assert gate.hard_violations == []
    assert gate.grammar_findings == []
    assert grammar == []
    assert gate.soft_metrics["crossings"] == 0.0
    return plan, gate


def _assert_axis_clean(circuit, plan, profiles):
    expectations, netlist = _axis_expectations(circuit, plan, profiles)
    defects = ruler._axis_stem_defects(expectations, plan.segments)
    assert defects == []
    assert {member for member, _n, _tip, _axis in expectations} == set(
        netlist.wired_pins
    )
    return expectations, netlist


# --------------------------------------------------------------- end to end
def test_series_chain_enrichment_runs_inline_through_official_ruler():
    raw = _series_raw()
    circuit, first, profiles = _parse(raw)
    before = copy.deepcopy(first.to_jsonable())
    rich = ip.enrich_auto_first_draft(circuit, first, profiles)
    assert first.to_jsonable() == before

    # Rule B only: one serial arm; no fan-out policy and no host-text write.
    assert rich.part_texts == {}
    assert rich.label_policy == first.label_policy
    assert rich.label_policy.high_fanout == "label"
    assert len(rich.series_branches) == 1
    branch = rich.series_branches[0]
    assert branch.id == "series-OUT-GND"
    assert (branch.from_net, branch.middle_net, branch.to_net) == (
        "OUT", "MID", "GND"
    )
    assert branch.parts == ("R1", "R2")

    # Typed JSON round trip and stable digest.
    loaded = PresentationSpec.from_dict(copy.deepcopy(rich.to_jsonable()))
    assert loaded == rich
    assert loaded.to_jsonable() == rich.to_jsonable()
    assert loaded.sha256() == rich.sha256()
    assert rich.sha256() != first.sha256()

    plan, gate = _compiled(circuit, rich, profiles)
    assert gate.soft_metrics["bends"] == 1.0
    netlist = _assert_connected(circuit, plan, profiles)
    expectations, _netlist = _assert_axis_clean(circuit, plan, profiles)
    assert len(expectations) == 5

    # Chain order: all five pins share one y axis and run host -> GND in x.
    ordered = ("U1.1", "R1.1", "R1.2", "R2.1", "R2.2")
    tips = [netlist.pin_points[member] for member in ordered]
    assert len({round(tip[1], 6) for tip in tips}) == 1
    xs = [tip[0] for tip in tips]
    assert all(left < right for left, right in zip(xs, xs[1:])), xs
    segments = {}
    for segment in plan.segments:
        segments.setdefault(segment.net, []).append(
            [tuple(point) for point in segment.points]
        )
    for net_id in ("OUT", "MID"):
        assert len(segments[net_id]) == 1
        points = segments[net_id][0]
        assert len(points) == 2
        assert abs(points[0][1] - points[1][1]) <= 1e-6
        assert abs(points[0][0] - points[1][0]) > 1e-6

    # Live control: the undeclared draft bends at its pins (3 bends) and the
    # official ruler flags those perpendicular first legs.
    base = dc.compile(circuit, first, profiles, _budget())
    assert base.ok is True and len(base.candidates) == 1
    base_plan = base.candidates[0]
    assert base_plan.labels == []
    base_gate = readability.check(
        base_plan, circuit, first, profiles,
        grammar_checker=dc.check_grammar, page_box=_PAGE_BOX,
    )
    assert base_gate.soft_metrics["bends"] == 3.0
    base_exp, _ = _axis_expectations(circuit, base_plan, profiles)
    assert ruler._axis_stem_defects(base_exp, base_plan.segments) != []
    assert base_plan.geometry_sha256() != plan.geometry_sha256()


def test_high_fanout_enrichment_wires_the_parallel_ladder():
    raw = _fanout_raw()
    circuit, first, profiles = _parse(raw)
    before = copy.deepcopy(first.to_jsonable())
    rich = ip.enrich_auto_first_draft(circuit, first, profiles)
    assert first.to_jsonable() == before

    # Compile first: a wrong fan-out mode must show up as real labels on the
    # picture, not merely as a different field string.
    plan, gate = _compiled(circuit, rich, profiles)

    # Rule A only: fan-out becomes wire; series and host text stay absent.
    assert rich.label_policy.high_fanout == "wire"
    assert replace(rich.label_policy, high_fanout="label") == first.label_policy
    assert rich.series_branches == []
    assert rich.part_texts == {}
    loaded = PresentationSpec.from_dict(copy.deepcopy(rich.to_jsonable()))
    assert loaded == rich and loaded.sha256() == rich.sha256()

    assert gate.soft_metrics["bends"] == 1.0
    netlist = _assert_connected(circuit, plan, profiles)
    assert len(netlist.wired_pins) == 7
    expectations, _ = _assert_axis_clean(circuit, plan, profiles)
    assert len(expectations) == 7

    # Live control: default label policy really draws text labels here.
    base = dc.compile(circuit, first, profiles, _budget())
    assert base.ok is True and len(base.candidates) == 1
    assert len(base.candidates[0].labels) > 0
    assert base.candidates[0].labels != plan.labels
    assert base.candidates[0].geometry_sha256() != plan.geometry_sha256()


def test_same_side_multipin_host_text_moves_to_opposite_side():
    raw = _host_raw()
    circuit, first, profiles = _parse(raw)
    before = copy.deepcopy(first.to_jsonable())
    rich = ip.enrich_auto_first_draft(circuit, first, profiles)
    assert first.to_jsonable() == before

    # Rule C only: four right-facing pins get host text on the left.
    assert rich.part_texts == {"U1": "left"}
    assert rich.label_policy == first.label_policy
    assert rich.label_policy.high_fanout == "label"
    assert rich.series_branches == []
    loaded = PresentationSpec.from_dict(copy.deepcopy(rich.to_jsonable()))
    assert loaded == rich and loaded.sha256() == rich.sha256()

    plan, gate = _compiled(circuit, rich, profiles)
    assert gate.soft_metrics["bends"] == 5.0
    netlist = _assert_connected(circuit, plan, profiles)
    assert len(netlist.wired_pins) == 12
    expectations, _ = _assert_axis_clean(circuit, plan, profiles)
    assert len(expectations) == 12
    assert len([e for e in expectations if e[1] == "GND"]) == 4

    # Live control: without the host-side text rule the same input crosses.
    base = dc.compile(circuit, first, profiles, _budget())
    assert base.ok is True and len(base.candidates) == 1
    base_plan = base.candidates[0]
    base_gate = readability.check(
        base_plan, circuit, first, profiles,
        grammar_checker=dc.check_grammar, page_box=_PAGE_BOX,
    )
    assert base_gate.soft_metrics["crossings"] > 0.0
    base_exp, _ = _axis_expectations(circuit, base_plan, profiles)
    assert ruler._axis_stem_defects(base_exp, base_plan.segments) != []


# --------------------------------------------------------------- abstention
def test_user_stated_series_branches_are_never_overwritten():
    circuit, _first, profiles = _parse(_series_raw())
    user = PresentationSpec.from_dict({
        "grammarRef": "mixed-island",
        "modules": [{"id": "BLK", "core": "U1",
                     "parts": ["U1", "R1", "R2"]}],
        "seriesBranches": [{
            "id": "user-arm", "from": "GND", "to": "OUT",
            "parts": ["R2", "R1"], "middleNet": "MID",
        }],
    })
    rich = ip.enrich_auto_first_draft(circuit, user, profiles)
    assert rich.series_branches == user.series_branches
    assert len(rich.series_branches) == 1
    assert rich.series_branches[0].id == "user-arm"
    assert rich.series_branches[0].parts == ("R2", "R1")


def test_user_stated_host_part_text_is_preserved_and_other_keys_kept():
    raw = _host_raw()
    circuit, first, profiles = _parse(raw)
    with_core = replace(first, part_texts={"U1": "right", "R1": "above"})
    rich = ip.enrich_auto_first_draft(circuit, with_core, profiles)
    assert rich.part_texts == {"U1": "right", "R1": "above"}

    with_other = replace(first, part_texts={"R1": "above", "D1": "below"})
    rich = ip.enrich_auto_first_draft(circuit, with_other, profiles)
    assert rich.part_texts == {"R1": "above", "D1": "below", "U1": "left"}
    assert rich.label_policy == first.label_policy
    assert rich.series_branches == []


@pytest.mark.parametrize(
    "change",
    [
        lambda c, p, _pf: c["nets"][1]["members"].append("U1.2"),
        lambda c, p, _pf: c["nets"][1].update({"class": "gnd"}),
        lambda c, p, _pf: c["nets"][2].update({"class": "signal"}),
        lambda c, p, _pf: c["nets"][2]["members"].append("U1.2"),
        lambda c, p, _pf: c["nets"].append(
            {"id": "SPARE", "class": "signal", "members": ["R2.3"]}
        ),
        lambda c, p, _pf: c["nets"][0]["members"].append("R1.3"),
        lambda c, p, _pf: c["nets"][0].update({"class": "gnd"}),
        lambda c, p, _pf: p.update({"grammarRef": "power-entry"}),
        lambda c, p, _pf: p["modules"][0].update({"core": ""}),
        lambda c, p, _pf: p["modules"][0]["parts"].remove("R2"),
        lambda c, p, _pf: p["modules"][0]["parts"].append("D1"),
        lambda c, p, _pf: c["parts"].append(
            {"id": "D1", "symbolRef": "LED", "value": "D1"}
        ),
    ],
    ids=[
        "middle-third-member", "middle-not-signal", "terminal-not-gnd",
        "terminal-two-members", "part-three-pins", "from-net-three-members",
        "from-net-not-signal", "grammar-not-mixed-island", "empty-core",
        "module-omits-a-part", "module-four-parts", "circuit-four-parts",
    ],
)
def test_series_rule_abstains_outside_the_narrow_contract(change):
    circuit_json, presentation_json, profiles_json = _series_raw()
    change(circuit_json, presentation_json, profiles_json)
    circuit = CircuitSpec.from_dict(circuit_json)
    presentation = PresentationSpec.from_dict(presentation_json)
    profiles = {key: SymbolProfile.from_dict(value)
                for key, value in profiles_json.items()}
    rich = ip.enrich_auto_first_draft(circuit, presentation, profiles)
    assert rich.series_branches == []


def test_user_locks_keep_series_abstained():
    circuit_json, presentation_json, profiles_json = _series_raw()
    presentation_json["userLocks"] = [{"partId": "U1", "x": 10, "y": 20}]
    circuit = CircuitSpec.from_dict(circuit_json)
    presentation = PresentationSpec.from_dict(presentation_json)
    assert presentation.user_locks != []
    profiles = {key: SymbolProfile.from_dict(value)
                for key, value in profiles_json.items()}
    rich = ip.enrich_auto_first_draft(circuit, presentation, profiles)
    assert rich.series_branches == []
    assert rich.user_locks == presentation.user_locks


@pytest.mark.parametrize("member", ["R1", "Z9.1", ".2", "R1."])
def test_series_rule_abstains_on_unparsable_or_foreign_members(member):
    circuit, presentation, profiles = _parse(_series_raw())
    broken = copy.deepcopy(circuit)
    broken.nets[1].members[0] = member
    rich = ip.enrich_auto_first_draft(broken, presentation, profiles)
    assert rich.series_branches == []

    replaced = copy.deepcopy(circuit)
    replaced.nets[1].members[0] = "R1"
    rich = ip.enrich_auto_first_draft(replaced, presentation, profiles)
    assert rich.series_branches == []


def test_two_competing_chain_candidates_abstain(monkeypatch):
    # A natural two-chain circuit (five parts: core plus two disjoint arms)
    # yields two local candidates; the public rule abstains (also because it
    # is not the clean three-part circuit).
    circuit_json = {
        "parts": [{"id": pid, "symbolRef": "S", "value": pid}
                  for pid in ("U1", "A1", "B1", "A2", "B2")],
        "nets": [
            {"id": "F1", "class": "signal", "members": ["U1.1", "A1.1"]},
            {"id": "M1", "class": "signal", "members": ["A1.2", "B1.1"]},
            {"id": "T1", "class": "gnd", "members": ["B1.2"]},
            {"id": "F2", "class": "signal", "members": ["U1.2", "A2.1"]},
            {"id": "M2", "class": "signal", "members": ["A2.2", "B2.1"]},
            {"id": "T2", "class": "gnd", "members": ["B2.2"]},
        ],
    }
    circuit = CircuitSpec.from_dict(circuit_json)
    presentation = PresentationSpec.from_dict({
        "grammarRef": "mixed-island",
        "modules": [{"id": "BLK", "core": "U1",
                     "parts": ["U1", "A1", "B1", "A2", "B2"]}],
    })
    part_ids = {"U1", "A1", "B1", "A2", "B2"}
    candidates = ip._series_candidates(circuit, "U1", part_ids)
    assert candidates is not None and len(candidates) == 2
    assert {candidate[0].id for candidate in candidates} == {"M1", "M2"}
    rich = ip.enrich_auto_first_draft(circuit, presentation, None)
    assert rich.series_branches == []

    # On the clean three-part circuit the real candidate list has one item;
    # forcing two must abstain rather than pick the first (guards the
    # ``len(candidates) == 1`` condition).
    clean_circuit, clean_presentation, clean_profiles = _parse(_series_raw())
    real = ip._series_candidates(
        clean_circuit, "U1", {part.id for part in clean_circuit.parts}
    )
    assert real is not None and len(real) == 1
    twin = [real[0], real[0]]
    monkeypatch.setattr(ip, "_series_candidates", lambda *a, **k: twin)
    rich = ip.enrich_auto_first_draft(
        clean_circuit, clean_presentation, clean_profiles
    )
    assert rich.series_branches == []


def test_host_text_rule_requires_three_same_side_horizontal_pins():
    raw = _host_raw()
    circuit_json, presentation_json, profiles_json = raw
    circuit = CircuitSpec.from_dict(circuit_json)
    presentation = PresentationSpec.from_dict(presentation_json)

    # Plain mappings with a "pins" key are accepted too (no SymbolProfile needed).
    raw_profiles = copy.deepcopy(profiles_json)
    rich = ip.enrich_auto_first_draft(circuit, presentation, raw_profiles)
    assert rich.part_texts == {"U1": "left"}

    def with_pins(pins):
        mutated = copy.deepcopy(raw_profiles)
        mutated["IC1"]["pins"] = pins
        return ip.enrich_auto_first_draft(circuit, presentation, mutated).part_texts

    left_pins = [
        {"number": str(n), "tip": [-50, y], "direction": "left"}
        for n, y in ((1, 10), (2, 0), (3, -10))
    ]
    assert with_pins(left_pins) == {"U1": "right"}
    assert with_pins(left_pins[:2]) == {}
    assert with_pins(left_pins[:2] + [
        {"number": "3", "tip": [50, -10], "direction": "right"}
    ]) == {}
    assert with_pins([
        {"number": str(n), "tip": [0, 50], "direction": "up"}
        for n in (1, 2, 3)
    ]) == {}
    assert with_pins([
        {"number": str(n), "tip": [50, 0], "direction": "right"}
        for n in (1, 2, 3)
    ]) == {"U1": "left"}

    # Missing profile / missing symbolRef / profiles=None quietly skip rule C.
    missing = copy.deepcopy(raw_profiles)
    missing.pop("IC1")
    assert ip.enrich_auto_first_draft(
        circuit, presentation, missing
    ).part_texts == {}
    assert ip.enrich_auto_first_draft(
        circuit, presentation, None
    ).part_texts == {}
    stray_circuit = copy.deepcopy(circuit)
    stray_circuit.parts[0].symbol_ref = "UNKNOWN"
    assert ip.enrich_auto_first_draft(
        stray_circuit, presentation, raw_profiles
    ).part_texts == {}


# --------------------------------------------------------------- switches
def test_rule_switches_are_independent_and_profiles_none_is_safe():
    series_c, series_p, series_profiles = _parse(_series_raw())
    off = ip.enrich_auto_first_draft(
        series_c, series_p, series_profiles,
        fanout_wire=False, series=False, host_text=False,
    )
    assert off.to_jsonable() == series_p.to_jsonable()
    assert ip.enrich_auto_first_draft(
        series_c, series_p, series_profiles, series=False
    ).series_branches == []
    assert ip.enrich_auto_first_draft(
        series_c, series_p, series_profiles, fanout_wire=False
    ).series_branches != []

    fanout_c, fanout_p, fanout_profiles = _parse(_fanout_raw())
    bare = ip.enrich_auto_first_draft(
        fanout_c, fanout_p, None, fanout_wire=False
    )
    assert bare.label_policy == fanout_p.label_policy
    wired_without_profiles = ip.enrich_auto_first_draft(
        fanout_c, fanout_p, None
    )
    assert wired_without_profiles.label_policy.high_fanout == "wire"
    assert wired_without_profiles.series_branches == []
    assert wired_without_profiles.part_texts == {}

    host_c, host_p, host_profiles = _parse(_host_raw())
    no_text = ip.enrich_auto_first_draft(
        host_c, host_p, host_profiles, host_text=False
    )
    assert no_text.part_texts == {}
    assert ip.enrich_auto_first_draft(
        host_c, host_p, None
    ).part_texts == {}


def test_threshold_matches_compiler_and_boundary_is_strict():
    assert ip._LOCAL_FANOUT_THRESHOLD == 3
    assert ip._LOCAL_FANOUT_THRESHOLD == dc.HIGH_FANOUT

    circuit_json, presentation_json, profiles_json = _fanout_raw()
    # Exactly threshold members (3, not > 3) leaves the policy untouched.
    circuit_json["nets"][0]["members"] = ["U1.1", "R1.1", "R2.1"]
    circuit_json["parts"] = circuit_json["parts"][:3]
    circuit_json["nets"][1]["members"] = ["R1.2", "R2.2"]
    presentation_json["modules"][0]["parts"] = ["U1", "R1", "R2"]
    circuit = CircuitSpec.from_dict(circuit_json)
    presentation = PresentationSpec.from_dict(presentation_json)
    profiles = {key: SymbolProfile.from_dict(value)
                for key, value in profiles_json.items()}
    rich = ip.enrich_auto_first_draft(
        circuit, presentation, profiles, series=False
    )
    assert rich.label_policy == presentation.label_policy

    # Four members (one over threshold) switches high fan-out to wire.
    circuit_json, presentation_json, profiles_json = _fanout_raw()
    circuit = CircuitSpec.from_dict(circuit_json)
    presentation = PresentationSpec.from_dict(presentation_json)
    rich = ip.enrich_auto_first_draft(
        circuit, presentation, profiles, series=False
    )
    assert rich.label_policy.high_fanout == "wire"


# --------------------------------------------------------------- determinism
def test_deterministic_idempotent_and_order_independent():
    for raw in (_series_raw(), _fanout_raw(), _host_raw()):
        circuit, presentation, profiles = _parse(raw)
        first = ip.enrich_auto_first_draft(circuit, presentation, profiles)
        second = ip.enrich_auto_first_draft(circuit, presentation, profiles)
        assert first.to_jsonable() == second.to_jsonable()
        assert first.sha256() == second.sha256()
        again = ip.enrich_auto_first_draft(circuit, first, profiles)
        assert again.to_jsonable() == first.to_jsonable()
        assert again.sha256() == first.sha256()

    circuit, presentation, profiles = _parse(_series_raw())
    forward = ip.enrich_auto_first_draft(circuit, presentation, profiles)
    reversed_presentation = replace(
        presentation,
        modules=[replace(
            presentation.modules[0],
            parts=list(reversed(presentation.modules[0].parts)),
        )],
    )
    backward = ip.enrich_auto_first_draft(circuit, reversed_presentation, profiles)
    assert backward.series_branches == forward.series_branches
    assert backward.series_branches[0].id == "series-OUT-GND"
    assert backward.series_branches[0].parts == ("R1", "R2")
    assert backward.part_texts == forward.part_texts
    assert backward.label_policy == forward.label_policy

    # The only spec difference is the caller's modules[0].parts order; after
    # restoring just that declared list the two enriched documents are equal.
    restored = replace(
        backward,
        modules=[replace(
            backward.modules[0], parts=list(forward.modules[0].parts)
        )],
    )
    assert restored.to_jsonable() == forward.to_jsonable()
    assert backward.sha256() != forward.sha256()

    # Geometry is identical, while the plan's sealed picture digest differs
    # because it hashes the presentation source SHA (a pre-existing compiler
    # property; the enrichment itself writes no order-dependent field).
    forward_plan = dc.compile(circuit, forward, profiles, _budget()).candidates[0]
    backward_plan = dc.compile(circuit, backward, profiles, _budget()).candidates[0]
    poses = lambda plan: [
        (part.part_id, part.x, part.y, part.rotation, part.mirror)
        for part in plan.parts
    ]
    segments = lambda plan: [
        (segment.net, [tuple(point) for point in segment.points])
        for segment in plan.segments
    ]
    assert poses(backward_plan) == poses(forward_plan)
    assert segments(backward_plan) == segments(forward_plan)
    assert backward_plan.geometry_sha256() != forward_plan.geometry_sha256()


# --------------------------------------------------------------- ruler control
def test_official_ruler_negative_control_rejects_perpendicular_first_leg():
    tip = (10.0, 20.0)
    outward = (1.0, 0.0)
    expectation = [("U1.1", "OUT", tip, outward)]
    perpendicular = [LayoutSegment("OUT", [(10.0, 20.0), (10.0, 30.0)])]
    defects = ruler._axis_stem_defects(expectation, perpendicular)
    assert defects != []
    assert all(item.startswith("axis:") for item in defects)

    straight = [LayoutSegment("OUT", [(10.0, 20.0), (20.0, 20.0)])]
    assert ruler._axis_stem_defects(expectation, straight) == []


def test_enriched_serialization_round_trip_has_no_coordinates_or_locks():
    for raw in (_series_raw(), _fanout_raw(), _host_raw()):
        circuit, presentation, profiles = _parse(raw)
        rich = ip.enrich_auto_first_draft(circuit, presentation, profiles)
        data = rich.to_jsonable()
        again = PresentationSpec.from_dict(json.loads(json.dumps(data)))
        assert again == rich
        assert again.sha256() == rich.sha256()
        assert data.get("userLocks", []) == []
        assert "x" not in data and "y" not in data and "coordinates" not in data
