"""Multi-inlet continuity under declared supply states. Synthetic netlists only."""

import json

import pytest

from boardwise import cli
from boardwise.core.model import BoardModel, BoardRef, ProjectModel
from boardwise.engines.powerreview import render_power_paths
from test_power_m2b_direction import circuit, part, review, ti


def inlet(ref, net, state, future=None, name="VIN"):
    props = {}
    if state is not None:
        props["Boardwise.Source"] = state
    if future is not None:
        props["Boardwise.NextSource"] = future
    if ref.startswith("BT"):
        return part(ref, "Battery", ("+", net), ("-", "GND"), **props)
    if name == "VBUS":
        return part(ref, "USB-C", (name, net), ("D+", "DP"), ("D-", "DM"), ("GND", "GND"), **props)
    return part(ref, "Power", (name, net), ("GND", "GND"), **props)


def link(ref, a, b, value="Fuse", **props):
    return part(ref, value, ("1", a), ("2", b), **props)


def supply(*parts, load="OUT"):
    m = circuit(*parts, load=load, fuse=False)
    if not any(p.designator == "J8" for p in parts):
        m.components.pop("J8")
    return m


def dual(first="on", second="off", future=(None, None), *, device=None):
    return supply(inlet("J1", "USB", first, future[0], "VBUS"), inlet("J2", "EXT", second, future[1]),
                  device or link("F1", "USB", "OUT"), link("F2", "EXT", "OUT"))


def group(m):
    board, = review(m)["boards"]
    result, = board["multi_source"]
    return result


def load_reading(stage):
    return stage["loads"]["U5.1"]


def pairs(stage):
    return {(p["from"], p["to"]): p["status"] for p in stage["backfeed"]}


def test_connected_off_keeps_backfeed_but_unplugged_removes_it():
    g = group(dual())
    assert load_reading(g["before"]) == {"status": "reachable", "confirmed": ["J1.1"], "possible": []}
    assert pairs(g["before"]) == {("J1.1", "J2.1"): "reachable"}
    assert pairs(group(dual(second="disconnected"))["before"]) == {}
    assert g["routes"]["J1.1"]["J2.1"]["before"]["nets"] == ["USB", "OUT", "EXT"]
    assert pairs(g["faults"]["F2"]) == {} and pairs(g["faults"]["J2"]) == {}
    assert load_reading(g["faults"]["F2"])["status"] == "reachable"
    assert load_reading(g["faults"]["J1"])["status"] == "absent"
    assert load_reading(g["faults"]["F1"])["status"] == "absent"


def test_break_first_loses_supply_make_first_exposes_two_directions():
    g = group(dual("on", "disconnected", ("disconnected", "on")))
    assert load_reading(g["break_first"])["status"] == "absent"
    assert load_reading(g["make_first"])["confirmed"] == ["J1.1", "J2.1"]
    assert pairs(g["make_first"]) == {("J1.1", "J2.1"): "reachable", ("J2.1", "J1.1"): "reachable"}
    assert pairs(g["before"]) == pairs(g["after"]) == {}
    assert load_reading(g["after"])["confirmed"] == ["J2.1"]
    assert g["transfer"]["U5.1"] == {"gap": "lost", "overlap": "multiple"}


def test_three_sources_and_common_open():
    m = supply(inlet("J1", "USB", "on", "off", "VBUS"), inlet("J2", "EXT", "off", "on"),
               inlet("BT1", "BAT", "on"), link("F1", "USB", "BUS"), link("F2", "EXT", "BUS"),
               link("F3", "BAT", "BUS"), link("F4", "BUS", "OUT"))
    g = group(m)
    assert load_reading(g["break_first"])["confirmed"] == ["BT1.1"]
    assert g["transfer"]["U5.1"]["gap"] == "retained"
    assert load_reading(g["faults"]["F4"])["status"] == "absent"
    assert load_reading(g["faults"]["F1"])["confirmed"] == ["BT1.1"]
    assert len(pairs(g["faults"]["F4"])) == 4
    assert len(pairs(g["make_first"])) == 6
    assert load_reading(g["after"])["confirmed"] == ["BT1.1", "J2.1"]
    assert review(m)["summary"]["bypasses"] == 0


def test_actual_entry_pad_and_m2b_evidence_govern_each_direction():
    g = group(dual("on", "on", device=ti("USB", "OUT")))
    assert pairs(g["before"]) == {("J1.1", "J2.1"): "reachable", ("J2.1", "J1.1"): "unknown"}
    route = g["routes"]["J2.1"]["J1.1"]["before"]
    assert route["gaps"] == ["device.U2"] and route["steps"][-1]["enter"] == "U2.A1"
    assert pairs(g["faults"]["U2"]) == {}
    assert load_reading(g["faults"]["F2"])["confirmed"] == ["J1.1"]
    assert load_reading(g["faults"]["U2"])["confirmed"] == ["J2.1"]
    assert load_reading(group(dual(device=ti("USB", "OUT", on="0V")))["before"])["status"] == "absent"


def test_parallel_alternative_is_rediscovered_after_fault():
    m = dual()
    m.components["R7"] = link("R7", "USB", "OUT", "0R")
    g = group(m)
    assert pairs(g["faults"]["F1"]) == {("J1.1", "J2.1"): "reachable"}
    assert [s["ref"] for s in g["routes"]["J1.1"]["J2.1"]["faults"]["F1"]["after"]["steps"]] == ["R7", "F2"]


@pytest.mark.parametrize("value", [None, "unknown", "ONN", 1, True, ["on"], {"level": "on"}])
def test_missing_or_invalid_power_is_possible_only(value):
    m = dual("off", value)
    g = group(m)
    assert load_reading(g["before"]) == {"status": "unknown", "confirmed": [], "possible": ["J2.1"]}
    assert pairs(g["before"]) == {("J2.1", "J1.1"): "unknown"}
    assert any(q["key"] == "source.J2.1" for q in review(m)["boards"][0]["questions"])


def test_untagged_usb_is_only_possible_even_when_other_feed_is_off():
    assert load_reading(group(dual(None,"off"))["before"])["possible"] == ["J1.1"]
    m = dual(None, None)
    assert "multi_source" not in review(m)["boards"][0]
    assert review(m)["summary"]["sources"] == 1


def test_ambiguous_connector_is_not_promoted_by_a_state_label():
    m = dual("off", "on")
    m.components["J2"] = part("J2", "Port", ("P", "EXT"), ("GND", "GND"), **{"Boardwise.Source": "on"})
    assert load_reading(group(m)["before"]) == {"status": "unknown", "confirmed": [], "possible": ["J2.1"]}


def test_unknown_strap_and_conditional_overlap():
    m = dual("on", "off", ("off", "on"), device=link("JP1", "USB", "OUT", "Strap"))
    g = group(m)
    assert load_reading(g["before"])["status"] == "unknown"
    assert load_reading(g["make_first"])["possible"] == ["J1.1"]
    assert g["transfer"]["U5.1"] == {"gap": "unknown", "overlap": "unknown"}
    assert load_reading(g["faults"]["JP1"])["status"] == "absent"


def test_same_net_has_direct_witness_and_independent_pin_loss():
    g = group(supply(inlet("J2","OUT","on"), inlet("BT1","OUT","on")))
    assert g["routes"]["J2.1"]["BT1.1"]["before"] == {"status":"reachable","nets":["OUT"],"steps":[],"gaps":[]}
    assert load_reading(g["faults"]["BT1"])["confirmed"] == ["J2.1"]
    assert pairs(g["faults"]["BT1"]) == {}


def test_multiple_pads_of_one_inlet_do_not_fake_redundancy():
    m = dual()
    m.components["J1"].pins.append(type(m.components["J1"].pins[0])("7", "VBUS", "USB"))
    g = group(m)
    assert load_reading(g["before"])["confirmed"] == ["J1.1"]
    assert g["sources"]["J1.1"]["pads"] == ["J1.1", "J1.7"]
    assert load_reading(g["faults"]["J1"])["status"] == "absent"


def test_no_claim_under_duplicate_or_unproven_pins():
    for condition in ("repeated", "unproven"):
        m = dual()
        if condition == "repeated":
            m.duplicate_designators = ["F2"]
        else:
            m.unproven_nets = {"USB": ("ambiguous",)}
        board, = review(m)["boards"]
        assert not board.get("multi_source") and board["unresolved"]


def test_wrong_next_value_must_not_imply_a_safe_switch():
    m = dual("on", "off", ("off", "typo"))
    g = group(m)
    assert load_reading(g["after"])["status"] == "unknown"
    assert "break_first" not in g and "transfer" not in g


def test_unknown_contacts_and_oversize_suppressed_with_reason():
    m = dual()
    m.components["U8"] = part("U8", "Load Switch", ("VIN", "USB"), ("VOUT1", "OUT"), ("VOUT2", "EXT"), ("EN", "RUN"))
    b, = review(m)["boards"]
    assert not b.get("multi_source") and any("触点" in gap for gap in b["unresolved"])
    m = supply(*(inlet(f"J{i}", "OUT", "on") for i in range(100)))
    b, = review(m)["boards"]
    assert not b.get("multi_source") and any("上限" in gap for gap in b["unresolved"])


def test_identical_pin_names_on_different_boards_do_not_interact():
    units = [BoardModel(components=model.components, board=BoardRef(uuid=key, title=key, page_uuids=()))
             for key,model in [("A",dual()),("B",dual("off","on"))]]
    doc = review(ProjectModel(boards=units, source="synthetic"))
    assert [load_reading(b["multi_source"][0]["before"])["confirmed"] for b in doc["boards"]] == [["J1.1"],["J2.1"]]
    text = "\n".join(render_power_paths(doc))
    assert "不能按单源判断" in text and "入口间回供" in text


@pytest.mark.parametrize("fused", [False, True])
def test_cli_multi_source_keeps_raw_rejection_and_checkup_agrees(tmp_path, fused):
    m = dual("on", "off", ("off", "on")) if fused else supply(inlet("J1", "OUT", "on", "off"), inlet("BT1", "OUT", "off", "on"))
    f = tmp_path / "sources.enet"
    f.write_text(json.dumps(enet(m)),encoding="utf8")
    md, js, out = tmp_path/"r.md", tmp_path/"r.json", tmp_path/"all"
    assert cli.main(["review",str(f),"--md",str(md),"--json",str(js)]) in (0,1)
    assert cli.main(["checkup","--file",str(f),"--out",str(out)]) in (0,1,3)
    power = json.loads(js.read_text(encoding="utf8"))["power_paths"]
    summary = md.read_text(encoding="utf8").split("## 供电路径与单点开路")[0]
    assert "没有发现问题" not in summary and "请另核对" in summary
    assert power == json.loads((out/"report.json").read_text(encoding="utf8"))["power_paths"]
    assert power["summary"]["bypasses"] == 0
    assert power["boards"][0]["multi_source"][0]["transfer"]["U5.1"]["gap"] == "lost"
    for doc in (md,out/"report.md"):
        text = doc.read_text(encoding="utf8")
        assert all(term in text for term in ("先断后接", "先接后断", "入口间回供", "断供", "U5.1", "J1.1"))


@pytest.mark.parametrize("ref", ["J1", "U5"])
def test_dnp_conflict_never_confirms_power(ref):
    m = dual()
    m.components[ref].props["DNP"] = True
    assert load_reading(group(m)["before"]) == {"status": "unknown", "confirmed": [], "possible": ["J1.1"]}
    assert any(q["key"] == "assembly." + ref + ".1" for q in review(m)["boards"][0]["questions"])


def test_independent_loads_have_different_fault_outcomes():
    m = dual("on", "on")
    m.components["U6"] = part("U6", "MCU", ("VDD", "USB"), ("GND", "GND"), ("X", "SIG"))
    b, = review(m)["boards"]
    g, = b["multi_source"]
    assert g["faults"]["F1"]["loads"]["U5.1"]["confirmed"] == ["J2.1"]
    assert g["faults"]["F1"]["loads"]["U6.1"]["confirmed"] == ["J1.1"]
    assert not b["questions"] and all(p["state"] == "rejected" for p in b["paths"])


def test_without_load_only_ordered_pairs_are_reported():
    m = dual()
    del m.components["U5"]
    g = group(m)
    assert not g["before"]["loads"] and pairs(g["before"]) == {("J1.1", "J2.1"): "reachable"}


def test_absent_link_and_unplugged_inlet_are_not_faults():
    g = group(dual("on", "disconnected", device=link("F1", "USB", "OUT", DNP=True)))
    assert set(g["faults"]) == {"J1", "F2"}
    assert load_reading(g["before"])["status"] == "absent"


def test_unknown_backup_is_not_proven_hold_up():
    m = dual("on", "off", ("off", "on"))
    m.components["BT1"] = inlet("BT1", "OUT", None)
    g = group(m)
    assert g["transfer"]["U5.1"] == {"gap": "unknown", "overlap": "multiple"}
    assert load_reading(g["break_first"])["possible"] == ["BT1.1"]


def test_unrelated_open_keeps_same_net_path_and_unknown_does_not_hide_confirmed_feed():
    m = dual("on", None)
    g = group(m)
    assert load_reading(g["before"]) == {"status": "reachable", "confirmed": ["J1.1"], "possible": ["J2.1"]}
    assert pairs(g["before"]) == {("J1.1", "J2.1"): "unknown", ("J2.1", "J1.1"): "unknown"}
    assert load_reading(g["faults"]["F2"])["confirmed"] == ["J1.1"]


def test_conflicting_or_unmapped_inlets_do_not_silently_disappear():
    for kind in ("duplicate", "different", "unmapped"):
        m = dual("off", "on")
        if kind == "unmapped":
            m.components["J7"] = inlet("J7", "OUT", "on", name="VOUT")
        else:
            p = m.components["J2"].pins[0]
            m.components["J2"].pins.append(type(p)("1" if kind == "duplicate" else "7", "VIN", "USB"))
        b, = review(m)["boards"]
        assert not b.get("multi_source") and b["unresolved"]


def enet(model):
    return {"version":"1.0", "components": {ref: {
        "props": {"Designator":ref,"Value":c.value,"Manufacturer Part":c.mpn,"Manufacturer":c.manufacturer,
                  "Supplier Part":c.lcsc_part,**c.props},
        "pinInfoMap": {pin.number:{"name":pin.name,"net":pin.net} for pin in c.pins},
    } for ref,c in model.components.items()}}
