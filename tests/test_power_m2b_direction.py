"""Conditional direction evidence, using synthetic boards only."""

import pytest

from boardwise.core.model import Component, Pin
from boardwise.engines.powerreview import render_power_paths
from test_power_m2a_controls import circuit, part, review, switch


def ti(a="MID", b="OUT", *, variant="B", on="3.3V", vin="3.3V", gate="RUN", **props):
    mpn = f"TPS22916{variant}YFPR"
    if on is not None:
        props["Boardwise.ON"] = on
    if vin is not None:
        props["Boardwise.VIN"] = vin
    return Component("U2", "U2", mpn, mpn=mpn, manufacturer="Texas Instruments", props=props,
                     pins=[Pin("B2", "ON", gate), Pin("A1", "VOUT", b),
                           Pin("B1", "GND", "GND"), Pin("A2", "VIN", a)])


def mos(d="MID", s="OUT", gate="RUN", vgs=None):
    props = {} if vgs is None else {"Boardwise.VGS": vgs}
    return Component("Q1", "Q1", "2N7002K", mpn="2N7002K", lcsc_part="C22379475", props=props,
                     pins=[Pin("1", "G", gate), Pin("2", "S", s), Pin("3", "D", d)])


def path(m):
    board, = review(m)["boards"]
    p, = board["paths"]
    return p


def statuses(m):
    op = path(m)["operating"]
    return tuple(op[k]["before"]["status"] for k in ("forward", "reverse"))


def test_active_low_ground_strap_enables_only_low_variant():
    assert statuses(circuit(ti(variant="BL", gate="GND", on=None))) == ("reachable", "unknown")
    assert statuses(circuit(ti(gate="GND", on=None))) == ("absent", "unknown")


def test_gate_source_short_leaves_body_diode_candidate():
    m = circuit(mos(gate="OUT"))
    assert statuses(m) == ("absent", "unknown")
    op = path(m)["operating"]
    step = op["reverse"]["before"]["steps"][0]
    assert (step["enter"], step["leave"], step["state"]) == ("Q1.2", "Q1.3", "unknown")
    assert op["reverse"]["before"]["gaps"] == ["device.Q1"]
    assert op["reverse"]["faults"]["Q1"]["after"]["status"] == "absent"
    text = "\n".join(render_power_paths(review(m)))
    assert all(k in text for k in ("回供", "体二极管", "C22379475", "Q1.2", "Q1.3", "VGS"))


def test_reversed_installation_swaps_witness_direction():
    m = circuit(ti("OUT", "MID"))
    assert statuses(m) == ("unknown", "reachable")
    op = path(m)["operating"]
    reverse = op["reverse"]
    assert reverse["before"]["nets"] == ["OUT", "MID", "RAW"]
    assert [s["enter"] for s in reverse["before"]["steps"]] == ["U2.A2", "F1.2"]
    assert {k: f["impact"] for k, f in reverse["faults"].items()} == dict.fromkeys(["F1", "U2", "J8"], "lost")


def test_parallel_path_requires_opening_the_fuse_before_search():
    m = circuit(ti("RAW", "MID"), load="MID")
    p = path(m)
    assert p["protections"] == {"F1": "unknown"}
    op = p["operating"]
    assert op["forward"]["faults"]["F1"]["impact"] == "retained"
    assert op["reverse"]["faults"]["F1"]["impact"] == "unknown"
    for direction in ("forward", "reverse"):
        for opened, fault in op[direction]["faults"].items():
            assert opened not in [s["ref"] for s in fault["after"]["steps"]]


@pytest.mark.parametrize("variant", ["B", "C", "CN", "BL", "CL", "CNL"])
@pytest.mark.parametrize("on", ["0V", "0.35V", "1V", "5.5V"])
def test_function_table_and_threshold_boundaries(variant, on):
    enabled = (on in {"0V", "0.35V"}) == variant.endswith("L")
    m = circuit(ti(variant=variant, on=on))
    assert statuses(m) == ("reachable" if enabled else "absent", "unknown")
    p = path(m)
    assert p["before"]["status"] == "unknown" and p["state"] == "partial"
    assert p["operating"]["forward"]["faults"]["F1"]["impact"] == ("lost" if enabled else "absent")


@pytest.mark.parametrize("device", [ti(on="0.36V"), ti(on="5.51V"), ti(on="0.999V"), ti(on=True),
    ti(on="3.3"), ti(on="-1V"), ti(on="NaNV"), ti(on=None), ti(vin="0.99V"), ti(vin="5.6V"),
    ti(vin=None), ti(gate="GND"), ti(gate="MID", on="0V"), ti(**{"Boardwise.RCB": "held"}),
    ti(**{"Boardwise.RCB": "yes"}), ti(**{"Boardwise.VOUT": "6V"}), mos(vgs="2.5V"),
    mos(vgs="3.3V"), mos(vgs="4.5V", gate="OUT"), mos(vgs=None)])
def test_missing_or_conflicting_condition_is_not_a_drive(device):
    assert statuses(circuit(device)) == ("unknown", "unknown")


def test_reverse_voltage_alone_cannot_establish_blocking():
    reverse = {"Boardwise.VOUT": "5V"}
    assert statuses(circuit(ti(**reverse))) == ("unknown", "unknown")
    assert statuses(circuit(ti(**reverse, **{"Boardwise.RCB": "held"}))) == ("absent", "absent")
    assert statuses(circuit(ti(**{"Boardwise.VOUT": "3V", "Boardwise.RCB": "held"}))) == ("unknown", "unknown")


def test_mixed_directions_are_applied_per_step():
    m = circuit(ti(b="A"), mos("OUT", "A", vgs="0V"))
    assert statuses(m) == ("unknown", "absent")
    assert path(m)["operating"]["forward"]["before"]["gaps"] == ["device.Q1"]
    for vgs in ("4.5V", "10V"):
        assert statuses(circuit(ti(b="A"), mos("A", vgs=vgs))) == ("reachable", "unknown")


def test_identity_and_pin_conflicts_refuse_elevation():
    for device in (ti(), mos(vgs="4.5V")):
        device.manufacturer = "other"
        assert statuses(circuit(device)) == ("unknown", "unknown")
    device = ti()
    device.pins[1].number, device.pins[3].number = "A2", "A1"
    assert statuses(circuit(device)) == ("unknown", "unknown")
    device = mos(vgs="10V")
    device.lcsc_part = "C9999"
    assert statuses(circuit(device)) == ("unknown", "unknown")
    m = circuit(ti())
    m.unproven_nets = {"RUN": ("welded-by-name",)}
    assert statuses(m) == ("unknown", "unknown")


def test_legacy_dnp_and_competing_sources_do_not_get_a_scenario():
    assert "operating" not in path(circuit(switch()))
    assert "operating" not in path(circuit(ti(DNP="yes")))
    extra = part("J9", "Power", ("VIN", "MID"), ("GND", "GND"))
    paths = review(circuit(ti(), extra))["boards"][0]["paths"]
    assert len(paths) == 2 and all(p["state"] == "rejected" and "operating" not in p for p in paths)


def test_declared_same_net_levels_must_agree_across_devices():
    second = ti("A", on="0V")
    second.designator = second.uid = "U3"
    m = circuit(ti(b="A"), second)
    assert statuses(m) == ("unknown", "unknown")
    assert "同网电压声明冲突" in "\n".join(render_power_paths(review(m)))
    second.props["Boardwise.ON"] = "3.30V"
    assert statuses(m) == ("reachable", "unknown")


@pytest.mark.parametrize("level,ground,expected", [("5V", "GND", "unknown"), ("3.3V", "GND", "reachable"),
                                                   ("3.3V", "AGND", "unknown")])
def test_downstream_input_is_also_evidence_of_output_bias(level, ground, expected):
    second = ti("A", vin=level, gate="CTRL")
    second.designator = second.uid = "U3"
    second.pins[2].net = ground
    m = circuit(ti(b="A"), second)
    assert statuses(m) == (expected, "unknown")
    if expected == "unknown":
        assert path(m)["operating"]["forward"]["before"]["gaps"] == ["device.U2"]


def test_conflicting_catalogue_identity_does_not_override_the_pin_check():
    device = ti()
    device.lcsc_part = "C22379475"
    assert statuses(circuit(device)) == ("unknown", "unknown")


def test_reverse_witness_shared_tree_keeps_each_load_in_order():
    branch = part("U6", "MCU", ("VDD", "NEXT"), ("GND", "GND"), ("X", "CTRL"))
    doc = review(circuit(ti("OUT", "MID"), branch, part("R1", "0R", ("1", "OUT"), ("2", "NEXT"))))
    paths = {p["load"]: p["operating"]["reverse"] for p in doc["boards"][0]["paths"]}
    assert paths["U5.1"]["before"]["nets"] == ["OUT", "MID", "RAW"]
    assert paths["U6.1"]["before"]["nets"] == ["NEXT", "OUT", "MID", "RAW"]
    assert paths["U5.1"]["faults"]["R1"]["impact"] == "retained"
    assert paths["U6.1"]["faults"]["R1"]["impact"] == "lost"


def test_unrecognised_order_code_or_name_alone_is_not_a_profile():
    for mpn in ("TPS22916", "TPS22916B", "TPS22916BLYFPT", "", "TPS22916BYFPR-extra"):
        device = ti()
        device.mpn = mpn
        assert "operating" not in path(circuit(device))


def test_unmodelled_series_device_cannot_inherit_a_neighbours_drive():
    device = switch("A", "OUT")
    device.designator = device.uid = "U4"
    m = circuit(ti(b="A"), device)
    assert statuses(m) == ("unknown", "unknown")
    assert path(m)["operating"]["forward"]["before"]["gaps"] == ["device.U4"]


def test_wrong_control_ground_and_feedback_are_not_usable():
    device = ti()
    device.pins[2].net = "CTRL"
    for d in (device, ti(gate="OUT"), mos(gate="MID", vgs="10V")):
        assert statuses(circuit(d)) == ("unknown", "unknown")
