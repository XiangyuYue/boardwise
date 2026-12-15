"""Board-local controlled power paths. No external designs or labelled fixtures."""

from copy import deepcopy
import json

import pytest

from boardwise import cli
from boardwise.core.model import Component, DesignModel, Pin
from boardwise.core.parts import PartLibrary
from boardwise.engines.checkup import review_questions
from boardwise.engines.powerreview import power_review, render_power_paths


def part(ref, value, *pins, **props):
    return Component(ref, ref, value, props=props,
                     pins=[Pin(str(i), name, net) for i, (name, net) in enumerate(pins, 1)])


def switch(a="MID", b="OUT", **props):
    return part("U2", "Load Switch", ("EN", "RUN"), ("VOUT", b), ("GND", "GND"), ("VIN", a), **props)


def fet(a="MID", b="OUT", gate="RUN"):
    return part("Q1", "MOSFET", ("G", gate), ("D", a), ("S", b))


def circuit(*extra, load="OUT", fuse=True):
    parts = [part("J8", "Power", ("VIN", "RAW"), ("GND", "GND")),
             part("U5", "MCU", ("VDD", load), ("GND", "GND"), ("X", "SIG")), *extra]
    if fuse:
        parts.append(part("F1", "Fuse", ("1", "RAW"), ("2", "MID")))
    return DesignModel({x.designator: x for x in parts})


def review(m):
    original = deepcopy(m)
    result = power_review(m, library=PartLibrary())
    assert m == original
    return result


@pytest.mark.parametrize("device,enter,leave", [(switch(), "U2.4", "U2.2"), (fet(), "Q1.2", "Q1.3")])
def test_series_is_traceable_but_never_assumed_on(device, enter, leave):
    doc = review(circuit(device))
    board, = doc["boards"]
    p, = board["paths"]
    key = "device." + device.designator
    assert (p["source"], p["load"], p["state"]) == ("J8.1", "U5.1", "partial")
    assert not board["unresolved"] and p["gaps"] == [key]
    assert p["before"]["nets"] == ["RAW", "MID", "OUT"]
    assert p["before"]["status"] == "unknown" and p["before"]["gaps"] == [key]
    step = p["before"]["steps"][1]
    assert (step["enter"], step["leave"], step["state"]) == (enter, leave, "unknown")
    assert p["protections"] == {"F1": "unknown"} and doc["summary"]["bypasses"] == 0
    for ref in ("F1", device.designator):
        fault = p["faults"][ref]
        assert fault["impact"] == "unknown"
        assert fault["after"] == {"status": "absent", "steps": [], "nets": [], "gaps": []}
    assert p["conditions"][device.designator] == {
        "open": {"before": "absent", "protections": {"F1": "absent"}},
        "closed": {"before": "reachable", "protections": {"F1": "series"}},
    }
    q, = review_questions({"power_paths": doc})
    assert q["key"] == key and enter in q["request"] and leave in q["request"]
    text = "\n".join(render_power_paths(doc))
    assert "完全隔离" in text and "允许通流" in text and "RUN" in text


def test_gate_cannot_carry_power_or_cast_doubt_on_a_fuse():
    doc = review(circuit(fet("SIDE", "MID", gate="RAW"), load="MID"))
    board, = doc["boards"]
    p, = board["paths"]
    assert p["protections"] == {"F1": "series"} and not board["questions"]
    assert p["faults"]["F1"]["after"]["status"] == "absent"


def test_parallel_switch_can_change_coverage_and_open_removes_only_it():
    doc = review(circuit(switch("RAW", "MID"), load="MID"))
    p, = doc["boards"][0]["paths"]
    assert p["before"]["status"] == "reachable"
    assert p["protections"] == {"F1": "unknown"}
    assert p["faults"]["U2"]["impact"] == "retained"
    assert [x["ref"] for x in p["faults"]["U2"]["after"]["steps"]] == ["F1"]
    assert p["faults"]["F1"]["after"]["gaps"] == ["device.U2"]
    assert p["conditions"]["U2"]["open"]["protections"] == {"F1": "series"}
    assert p["conditions"]["U2"]["closed"]["protections"] == {"F1": "bypass"}
    assert doc["summary"]["bypasses"] == 0


def test_fuse_in_conditional_branch_is_not_a_confirmed_bypass():
    m = circuit(switch(), part("R1", "0R", ("1", "RAW"), ("2", "OUT")))
    doc = review(m)
    p, = doc["boards"][0]["paths"]
    assert p["before"]["status"] == "reachable" and p["faults"]["F1"]["impact"] == "retained"
    assert p["protections"] == {"F1": "unknown"} and doc["summary"]["bypasses"] == 0
    assert p["gaps"] == ["device.U2"]
    assert p["conditions"]["U2"]["open"]["protections"]["F1"] == "off_route"
    assert p["conditions"]["U2"]["closed"]["protections"]["F1"] == "bypass"
    assert "不在此负载供电路径上，开路后" not in "\n".join(render_power_paths(doc))


def test_one_allowed_device_does_not_enable_an_unrelated_device():
    doc = review(circuit(switch(), fet("RAW", "OUT")))
    p, = doc["boards"][0]["paths"]
    assert p["protections"] == {"F1": "unknown"}
    assert p["conditions"]["Q1"]["closed"]["protections"]["F1"] == "unknown"
    assert doc["summary"]["bypasses"] == 0


@pytest.mark.parametrize("shunt", [False, True])
def test_redundant_supply_does_not_hide_a_conditional_fuse_branch(shunt):
    m = circuit(switch(), part("R1", "0R", ("1", "RAW"), ("2", "OUT")),
                part("R2", "0R", ("1", "RAW"), ("2", "OUT")), fet("RAW", "OUT"))
    if shunt:
        m.components["R3"] = part("R3", "0R", ("1", "RAW"), ("2", "MID"))
    p, = review(m)["boards"][0]["paths"]
    assert p["gaps"] == ["device.U2"] and p["state"] == "partial"
    assert p["protections"] == {"F1": "unknown"}


def test_large_conditional_branch_keeps_uncertainty_without_guessing_control_states():
    branches = [part(f"Q{i}", "MOSFET", ("D", "MID"), ("G", "RUN"), ("S", "OUT")) for i in range(9)]
    m = circuit(*branches, part("R1", "0R", ("1", "RAW"), ("2", "OUT")),
                part("R2", "0R", ("1", "RAW"), ("2", "OUT")))
    b, = review(m)["boards"]
    p, = b["paths"]
    assert p["gaps"] == ["branch.F1.U5.1"] and not p["conditions"]
    assert p["state"] == "partial" and p["protections"] == {"F1": "unknown"}
    assert "F1" in b["questions"][0]["request"] and "U5.1" in b["questions"][0]["request"]


@pytest.mark.parametrize("field", ["Add into BOM", "Convert to PCB"])
def test_export_metadata_alone_cannot_prove_isolation(field):
    sw = switch(**{field: "no"})
    sw.pins[0].name = "ON_1"
    b, = review(circuit(sw))["boards"]
    assert b["paths"][0]["before"]["status"] == "unknown"
    assert next(x for x in b["links"] if x["ref"] == "U2")["controls"][0]["pin"] == "U2.1"


@pytest.mark.parametrize("extra", [Pin("5", "VCC", "RAW"), Pin("5", "VIN", "OTHER")])
def test_unprojectable_switch_is_not_proof_of_series_coverage(extra):
    sw = switch("RAW", "MID")
    sw.pins.append(extra)
    b, = review(circuit(sw, load="MID"))["boards"]
    p, = [p for p in b["paths"] if p["load"] == "U5.1"]
    assert p["protections"] == {"F1": "unknown"} and p["gaps"] == ["device.U2"]
    assert not p["conditions"] and not p["faults"]["F1"]["after"]["steps"]
    assert b["unresolved"] and all(link["ref"] != "U2" for link in b["links"])


def test_extra_supply_is_never_a_channel_terminal():
    sw = switch("SIDE", "MID")
    sw.pins.append(Pin("5", "VCC", "RAW"))
    b, = review(circuit(sw, load="MID"))["boards"]
    p, = [p for p in b["paths"] if p["load"] == "U5.1"]
    assert p["protections"] == {"F1": "series"} and not p["gaps"]


def test_reverse_candidate_records_the_actual_pin_order():
    doc = review(circuit(switch("OUT", "MID", State="OFF")))
    p, = doc["boards"][0]["paths"]
    step = p["before"]["steps"][-1]
    assert (step["enter"], step["leave"]) == ("U2.2", "U2.4")
    assert p["before"]["status"] == "unknown" and p["gaps"] == ["device.U2"]
    assert "反向" in doc["boards"][0]["questions"][0]["request"]


def test_explicitly_unfitted_is_different_from_a_control_level():
    doc = review(circuit(switch("RAW", "MID", DNP="true"), load="MID"))
    board, = doc["boards"]
    p, = board["paths"]
    assert not board["questions"] and p["protections"] == {"F1": "series"}
    assert p["faults"]["U2"]["assembly"] == "open"
    doc = review(circuit(switch(State="closed")))
    assert doc["boards"][0]["paths"][0]["before"]["status"] == "unknown"


def test_parallel_pads_on_one_net_keep_all_pin_identities():
    q = part("Q1", "MOSFET", ("S", "OUT"), ("G", "RUN"), ("S", "OUT"), ("D", "MID"), ("D", "MID"))
    doc = review(circuit(q))
    b, = doc["boards"]
    controlled, = [link for link in b["links"] if link["ref"] == "Q1"]
    assert controlled["terminals"] == [["Q1.4", "Q1.5"], ["Q1.1", "Q1.3"]]
    assert controlled["pins"] == ["Q1.4", "Q1.1"]
    assert controlled["controls"] == [{"pin": "Q1.2", "name": "G", "net": "RUN"}]
    assert b["paths"][0]["before"]["nets"] == ["RAW", "MID", "OUT"]
    q.pins[-1].net = "OTHER"
    b, = review(circuit(q))["boards"]
    assert not b["paths"] and any("Q1" in g for g in b["unresolved"])


@pytest.mark.parametrize("why", ["duplicate", "pin", "missing", "unproven", "ground", "ambiguous", "regulator"])
def test_ambiguous_evidence_never_merges_regions(why):
    sw = switch()
    m = circuit(sw)
    if why == "duplicate":
        m.duplicate_designators = ["U2"]
    elif why == "pin":
        sw.pins[0].number = "4"
    elif why == "missing":
        sw.pins[1].net = None
    elif why == "unproven":
        m.unproven_nets = {"MID": ("welded-by-name",)}
    elif why == "ground":
        sw.pins[1].net = "GND"
    elif why == "ambiguous":
        sw.pins.append(Pin("5", "VIN", "OTHER"))
    else:
        sw.value = "LDO"
    b, = review(m)["boards"]
    assert not any(p["source"] == "J8.1" and p["load"] == "U5.1" for p in b["paths"])
    assert not any(link["ref"] == "U2" for link in b["links"])


def test_cascade_and_alternative_have_exact_questions_and_no_self_witness():
    m = circuit(switch("MID", "HOP"), fet("HOP", "OUT"),
                part("JP1", "Strap", ("1", "MID"), ("2", "OUT")))
    b, = review(m)["boards"]
    p, = b["paths"]
    assert set(p["gaps"]) == {"device.Q1", "device.U2", "states.JP1"}
    assert {q["key"] for q in b["questions"]} == set(p["gaps"])
    for ref, fault in p["faults"].items():
        assert all(step["ref"] != ref for step in fault["after"]["steps"])
    assert p["faults"]["JP1"]["after"]["gaps"] == ["device.U2", "device.Q1"]
    assert p["faults"]["Q1"]["after"]["gaps"] == ["states.JP1"]


def test_two_loads_share_one_question_and_unrelated_sibling_stays_known():
    m = circuit(switch(), part("U6", "MCU", ("VDD", "OUT"), ("GND", "GND")),
                part("U7", "MCU", ("VDD", "MID"), ("GND", "GND")))
    b, = review(m)["boards"]
    assert [q["key"] for q in b["questions"]] == ["device.U2"]
    assert {p["load"]: p["state"] for p in b["paths"]} == {
        "U5.1": "partial", "U6.1": "partial", "U7.1": "assessed"}


def test_possible_second_feed_disables_single_source_claims():
    m = circuit(switch(), part("J2", "Power", ("VIN", "OUT"), ("GND", "GND")))
    doc = review(m)
    assert doc["summary"]["rejected"] == 2 and doc["summary"]["bypasses"] == 0
    assert all(p["conditions"] == {} for p in doc["boards"][0]["paths"])


def test_unfused_controlled_route_still_has_operating_scenarios():
    doc = review(circuit(switch("RAW"), fuse=False))
    assert doc["summary"]["fuses"] == 0 and doc["summary"]["unknown"] == 1
    text = "\n".join(render_power_paths(doc))
    assert "完全隔离" in text and "允许通流" in text


def test_cli_reports_share_the_same_control_evidence(tmp_path):
    f = tmp_path / "controlled.enet"
    parts = circuit(switch()).components
    doc = {"version": "1.0", "components": {ref: {
        "props": {"Designator": ref, "Value": x.value},
        "pinInfoMap": {p.number: {"name": p.name, "net": p.net} for p in x.pins},
    } for ref, x in parts.items()}}
    f.write_text(json.dumps(doc), encoding="utf-8")
    md, js, out = tmp_path / "review.md", tmp_path / "review.json", tmp_path / "checkup"
    assert cli.main(["review", str(f), "--md", str(md), "--json", str(js)]) in (0, 1)
    assert cli.main(["checkup", "--file", str(f), "--out", str(out)]) in (0, 1, 3)
    light = json.loads(js.read_text(encoding="utf-8"))["power_paths"]
    full = json.loads((out / "report.json").read_text(encoding="utf-8"))["power_paths"]
    assert light == full and full["summary"]["unknown"] == 1
    for path in [md, out / "report.md"]:
        text = path.read_text(encoding="utf-8")
        assert "U2.4" in text and "U2.2" in text and "完全隔离" in text
