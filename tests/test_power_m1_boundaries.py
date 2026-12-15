"""Public DC report contract. These tests do not read the evaluation files."""

from copy import deepcopy
import json

from boardwise.core.model import Component, DesignModel, Pin
from boardwise.engines.checkup import review_questions
from boardwise.engines.powerreview import power_review, render_power_paths
from boardwise.engines.review import render_json


def part(ref, value, *connections, **props):
    pins = [Pin(str(i), label, net) for i, (label, net) in enumerate(connections, 1)]
    return Component(ref, ref, value, props=props, pins=pins)


def pair(ref, value, left="RAW", right="LINK", **props):
    return part(ref, value, ("1", left), ("2", right), **props)


def model(*other):
    parts = [part("CN9", "Power", ("PWR_IN", "RAW"), ("GND", "GND")),
             part("U8", "DSP", ("NRST", "rst"), ("VDD", "LINK"), ("GND", "GND")),
             pair("F9", "Fuse"), *other]
    return DesignModel({p.designator: p for p in parts})


def test_unknown_option_explains_both_outcomes_and_is_asked_once():
    m = model(pair("JP9", "Strap"), part("U4", "IC", ("VDD", "LINK"), ("GND", "GND"), ("X", "clock")))
    snapshot = deepcopy(m)
    result = power_review(m)
    assert m == snapshot
    assert [q["key"] for q in review_questions({"power_paths": result})] == ["states.JP9"]
    for path in result["boards"][0]["paths"]:
        trial = path["conditions"]["JP9"]
        assert trial["open"]["protections"] == {"F9": "series"}
        assert trial["closed"]["protections"] == {"F9": "bypass"}
        assert path["protections"] == {"F9": "unknown"}
    assert "若 JP9 断开" in "\n".join(render_power_paths(result))


def test_known_jumpers_and_resistors_read_only_dc_continuity():
    b = power_review(model(pair("SJ8", "0Ω")))["boards"][0]
    assert b["paths"][0]["protections"] == {"F9": "bypass"}
    assert not b["questions"]
    b = power_review(model(pair("SJ8", "0Ω", DNP="true")))["boards"][0]
    assert b["paths"][0]["protections"] == {"F9": "series"}
    m = model(pair("R73", "22R", "LINK", "FILTER"))
    m.components["U8"].pins[1].net = "FILTER"
    p = power_review(m)["boards"][0]["paths"][0]
    assert p["faults"]["R73"]["impact"] == "lost"
    assert p["protections"] == {"F9": "series"}


def test_mixed_source_refusal_is_distinct_from_unknown_assembly():
    result = power_review(model(part("J7", "Inlet", ("VIN", "LINK"), ("GND", "GND"))))
    assert result["summary"]["rejected"] == 2
    assert result["summary"]["bypasses"] == 0
    assert all(p["fuse_opens"] == {"F9": "reject"} for p in result["boards"][0]["paths"])
    assert "不能按单源判断" in "\n".join(render_power_paths(result))


def test_unmodelled_switch_is_not_a_proven_break():
    for sw in [part("Q5", "MOSFET", ("D", "RAW"), ("G", "enable"), ("S", "LINK")),
               part("U3", "Load switch", ("VIN", "RAW"), ("ON", "enable"),
                    ("VOUT", "LINK"), ("GND", "GND"))]:
        b = power_review(model(sw))["boards"][0]
        assert [x["pin"] for x in b["loads"]] == ["U8.2"]
        p, = b["paths"]
        assert p["protections"]["F9"] == "unknown"
        assert p["faults"]["F9"]["after"]["status"] == "unknown"
        assert [q["key"] for q in b["questions"]] == ["device." + sw.designator]


def test_upstream_tap_does_not_create_an_unfounded_warning():
    b = power_review(model(part("U2", "Monitor", ("VDD", "RAW"), ("GND", "GND"), ("IN", "sense"))))
    tap = next(p for p in b["boards"][0]["paths"] if p["load"] == "U2.1")
    assert tap["fuse_opens"] == {"F9": "bypass"}
    assert not tap["protections"] and b["summary"]["bypasses"] == 0


def test_controlled_switch_only_weakens_results_it_can_change():
    sw = part("Q5", "MOSFET", ("D", "RAW"), ("G", "enable"), ("S", "SIDE"))
    b = power_review(model(sw, pair("F8", "Fuse", "RAW", "SIDE")))['boards'][0]
    assert b["paths"][0]["protections"] == {"F9": "series"}
    assert not b["questions"]
    sw.pins[2].net = "LINK"
    b = power_review(model(sw, pair("R9", "0R")))["boards"][0]
    assert b["paths"][0]["protections"] == {"F9": "bypass"}
    assert not b["questions"]
    b = power_review(model(sw, pair("R9", "0R", "LINK", "STEP")))["boards"][0]
    assert b["paths"][0]["protections"] == {"F9": "unknown"}
    assert b["paths"][0]["faults"]["R9"]["impact"] == "retained"


def test_ground_conflict_has_no_invented_source():
    m = model()
    m.components["CN9"].pins[0] = Pin("1", "+12V", "GND")
    m.components["F9"].pins[0].net = "GND"
    b = power_review(m)["boards"][0]
    assert not b["sources"] and not b["paths"]
    assert "CN9.1" in b["conflicts"] and "GND" in b["conflicts"]["CN9.1"]
    assert b["unresolved_opens"] == {"F9": {"U8.2": "unknown"}}


def test_lightweight_json_without_fuse_keeps_its_shape_even_with_endpoints():
    m = model()
    del m.components["F9"]
    m.components["U8"].pins[1].net = "RAW"
    result = power_review(m)
    assert result["summary"]["paths"] == 1
    assert set(json.loads(render_json([], power_paths=result))) == {"summary", "findings"}


def test_two_pin_load_has_named_supply_and_ground_and_input_loss():
    m = model(part("U77", "Small IC", ("VDD", "LINK"), ("GND", "GND")))
    board = power_review(m)["boards"][0]
    assert all(e["certain"] for e in board["loads"])
    for p in board["paths"]:
        assert p["protections"] == {"F9": "series"}
        assert p["faults"]["CN9"]["impact"] == "lost"
        assert p["faults"]["CN9"]["after"]["status"] == "absent"


def test_unfitted_link_and_unspecified_link_have_distinct_fault_applicability():
    b = power_review(model(pair("JP4", "BRIDGE_DNP"), pair("JP7", "Strap")))["boards"][0]
    assert [q["key"] for q in b["questions"]] == ["states.JP7"]
    p, = b["paths"]
    assert p["faults"]["JP4"]["impact"] == "absent"
    assert p["faults"]["JP7"]["impact"] == "unknown"
    assert p["faults"]["JP7"]["after"]["status"] == "reachable"
    assert p["faults"]["F9"]["impact"] == "unknown"


def test_unproven_directions_are_not_confirmed_competing_supplies():
    m = model(part("J99", "Port", ("P", "LINK"), ("GND", "GND")))
    m.components["CN9"] = part("CN9", "Port", ("P", "RAW"), ("GND", "GND"))
    b = power_review(m)["boards"][0]
    assert len(b["paths"]) == 2
    for p in b["paths"]:
        assert p["state"] == "partial"
        assert p["fuse_opens"] == {"F9": "unknown"}
        assert p["faults"][p["source"].split('.')[0]]["impact"] == "unknown"


def test_controlled_bypass_open_leaves_known_fuse_route():
    sw = part("Q4", "MOSFET", ("D", "RAW"), ("G", "enable"), ("S", "LINK"))
    p, = power_review(model(sw))["boards"][0]["paths"]
    assert p["faults"]["Q4"]["impact"] == "retained"
    assert [s["ref"] for s in p["faults"]["Q4"]["after"]["steps"]] == ["F9"]
    assert p["faults"]["F9"]["impact"] == "unknown"
