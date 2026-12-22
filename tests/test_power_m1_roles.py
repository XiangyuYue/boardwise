"""电源审查第一里程碑：角色识别的显式证据与保守边界。"""

from __future__ import annotations

from boardwise.core.model import BoardModel, Component, DesignModel, Net, Pin
from boardwise.core.parts import PartEntry, PartLibrary
from boardwise.engines.powerroles import PowerRoles, controlled_terminals, discover_power


def comp(
    ref: str,
    value: str = "",
    pins: tuple[tuple[str, str, str | None], ...] = (),
    *,
    mpn: str = "",
    footprint: str = "",
    props: dict[str, str] | None = None,
    manufacturer: str = "",
) -> Component:
    return Component(
        uid=ref,
        designator=ref,
        value=value,
        mpn=mpn,
        footprint=footprint,
        manufacturer=manufacturer,
        props=dict(props or {}),
        pins=[Pin(str(number), str(name), net) for number, name, net in pins],
    )


def model(*components: Component, cls=DesignModel, **kwargs) -> DesignModel:
    parts = {component.designator: component for component in components}
    nets: dict[str, Net] = {}
    for component in components:
        for pin in component.pins:
            if pin.net:
                nets.setdefault(pin.net, Net(pin.net)).pins.append((component.designator, pin.number))
    return cls(components=parts, nets=nets, **kwargs)


def empty_library() -> PartLibrary:
    return PartLibrary(parts=[])


def ldo_entry(
    mpn: str = "REG-X",
    *,
    facts_trust: str = "verified",
    category_trust: str = "verified",
    output_pin: str = "2",
    facts: dict | None = None,
) -> PartEntry:
    if facts is None:
        facts = {
            "required_caps": [{"pin": output_pin}],
            "supply_pins": [{"pins": ["1"]}],
        }
    return PartEntry(
        key=mpn,
        value="LDO",
        mpn=mpn,
        category="ic.ldo",
        category_trust=category_trust,
        facts_trust=facts_trust,
        facts=facts,
    )


def test_verified_regulator_facts_and_ic_supply_are_certain() -> None:
    library = PartLibrary(parts=[ldo_entry()])
    m = model(
        comp(
            "U1", "LDO", [("1", "VIN", "+5V"), ("2", "VOUT", "+3V3"), ("3", "GND", "GND")],
            mpn="REG-X",
        ),
        comp(
            "U2", "MCU",
            [("1", "VDD", "+3V3"), ("2", "GND", "GND"), ("3", "OUT", "SIG"), ("4", "IN", "SENSE")],
        ),
        comp("J1", "Supply", [("1", "1", "+3V3"), ("2", "2", "GND")]),
    )
    roles = discover_power(m, library=library)
    assert [(e.pin, e.net, e.certain) for e in roles.sources] == [("U1.2", "+3V3", True)]
    loads = {(e.pin, e.net, e.certain) for e in roles.loads}
    assert ("U1.1", "+5V", True) in loads
    assert ("U2.1", "+3V3", True) in loads
    assert {e.pin for e in roles.loads} == {"U1.1", "U2.1"}
    assert "U2.3" not in {e.pin for e in roles.sources}


def test_weak_text_regulator_without_a_verified_shelf_entry() -> None:
    m = model(
        comp("U7", "AMS1117-3.3", [("1", "VIN", "+5V"), ("2", "VOUT", "+3V3"), ("3", "GND", "GND")]),
    )
    roles = discover_power(m, library=empty_library())
    assert [(e.pin, e.net, e.certain) for e in roles.sources] == [("U7.2", "+3V3", True)]
    assert ("U7.1", "+5V", True) in {(e.pin, e.net, e.certain) for e in roles.loads}


def test_unverified_shelf_category_is_not_a_regulator() -> None:
    for tier in ("machine_verified", "candidate"):
        library = PartLibrary(parts=[ldo_entry(facts_trust=tier, category_trust=tier)])
        m = model(
            comp(
                "U1", "X", [("1", "VIN", "+5V"), ("2", "VOUT", "+3V3"), ("3", "GND", "GND")],
                mpn="REG-X",
            ),
        )
        roles = discover_power(m, library=library)
        assert roles.sources == []
        assert "U1.2" not in {e.pin for e in roles.loads}
        # the plain supply-input pin of the IC is still readable
        assert "U1.1" in {e.pin for e in roles.loads}


def test_wrong_declared_output_pin_is_a_gap_not_a_pin_name_guess() -> None:
    library = PartLibrary(parts=[ldo_entry(output_pin="9")])
    m = model(
        comp(
            "U1", "稳压器", [("1", "VIN", "+5V"), ("2", "VOUT", "+3V3"), ("3", "GND", "GND")],
            mpn="REG-X",
        ),
    )
    roles = discover_power(m, library=library)
    assert roles.sources == []
    assert any("U1" in gap and "9" in gap for gap in roles.gaps)
    assert "U1.2" not in {e.pin for e in roles.loads}


def test_avdd_supply_is_a_load_and_vout_connector_is_not_an_inlet() -> None:
    m = model(
        comp("U1", "MCU", [("1", "AVDD", "+3V3"), ("2", "VSS", "GND"), ("3", "OUT", "SIG")]),
        comp("J1", "Header", [("1", "VOUT", "NETX"), ("2", "2", "GND")]),
        comp("R1", "0R", [("1", "1", "NETX"), ("2", "2", "BUS")]),
    )
    roles = discover_power(m, library=empty_library())
    assert ("U1.1", "+3V3", True) in {(e.pin, e.net, e.certain) for e in roles.loads}
    assert roles.sources == []


def test_value_labels_ports_and_connector_direction() -> None:
    m = model(
        comp("X7", "Supply", [("1", "1", "VIN"), ("2", "2", "GND")]),
        comp("U9", "Load A", [("1", "1", "BUS"), ("2", "2", "GND")]),
        comp("J2", "Header", [("1", "VCC", "VCC"), ("2", "2", "GND")]),
        comp("J3", "Header", [("1", "VIN", "+5V"), ("2", "2", "GND")]),
        comp("J4", "Header", [("1", "VBUS", "VBUS"), ("2", "2", "GND")]),
        comp("J5", "Header", [("1", "OUT", "+5V"), ("2", "2", "GND")]),
        comp("J6", "Header", [("1", "1", "+5V_OUT"), ("2", "2", "GND")]),
    )
    roles = discover_power(m, library=empty_library())
    sources = {(e.pin, e.net, e.certain) for e in roles.sources}
    assert ("X7.1", "VIN", True) in sources
    assert ("U9.1", "BUS", True) in {(e.pin, e.net, e.certain) for e in roles.loads}
    assert ("J3.1", "+5V", True) in sources  # VIN is explicit input evidence
    assert ("J2.1", "VCC", False) in sources  # VCC is only a candidate direction
    assert ("J4.1", "VBUS", False) in sources
    assert all(e.pin not in {"J5.1", "J6.1"} for e in roles.sources)


def test_battery_pin_and_renamed_designator() -> None:
    m = model(
        comp("X9", "18650", [("1", "+", "VBAT"), ("2", "-", "GND")]),
        comp("BT2", "", [("1", "1", "NET1"), ("2", "2", "GND")]),
    )
    roles = discover_power(m, library=empty_library())
    sources = {(e.pin, e.net, e.certain) for e in roles.sources}
    assert ("X9.1", "VBAT", True) in sources
    assert ("BT2.1", "NET1", False) in sources


def test_two_pin_grounded_ic_is_only_a_load_candidate() -> None:
    m = model(
        comp("U1", "Mystery", [("1", "1", "A"), ("2", "2", "GND")]),
        comp("J1", "Header", [("1", "1", "A"), ("2", "2", "GND")]),
        comp("R1", "0R", [("1", "1", "A"), ("2", "2", "BUS")]),
    )
    roles = discover_power(m, library=empty_library())
    sources = {e.pin: e for e in roles.sources}
    loads = {e.pin: e for e in roles.loads}
    assert "U1.1" not in sources
    assert "J1.1" in sources and sources["J1.1"].certain is False
    assert "U1.1" in loads and loads["U1.1"].certain is False
    assert "J1.1" not in loads


def test_links_kinds_states_assumptions_and_exclusions() -> None:
    m = model(
        comp("F1", "Fuse", [("1", "1", "VIN"), ("2", "2", "BUS")]),
        comp("F2", "Fuse", [("1", "1", "VIN"), ("2", "2", "VIN")]),
        comp("R1", "0R", [("1", "1", "BUS"), ("2", "2", "A")]),
        comp("FB1", "磁珠", [("1", "1", "BUS"), ("2", "2", "B")]),
        comp("JP1", "Strap", [("1", "1", "MID"), ("2", "2", "BUS")]),
        comp("JP2", "short", [("1", "1", "MID"), ("2", "2", "BUS")]),
        comp("JP3", "Open", [("1", "1", "MID"), ("2", "2", "BUS")]),
        comp("JP4", "short", [("1", "1", "MID"), ("2", "2", "BUS")], props={"DNP": "true"}),
        comp("D1", "1N4148", [("1", "1", "A"), ("2", "2", "B")]),
        comp("R5", "10k", [("1", "1", "A"), ("2", "2", "B")]),
        comp("SW1", "Switch", [("1", "1", "A"), ("2", "2", "B")]),
        comp("C1", "100nF", [("1", "1", "VIN"), ("2", "2", "GND")]),
        comp("R6", "0R", [("1", "1", "VIN"), ("2", "2", "GND")]),
        comp("R7", "0R", [("1", "1", "A"), ("2", "2", "B")], props={"DNP": "true"}),
        comp("F3", "Fuse", [("1", "1", "A"), ("2", "2", "B")], props={"Add into BOM": "no"}),
    )
    roles = discover_power(m, library=empty_library())
    by_ref = {link.ref: link for link in roles.links}
    assert by_ref["F1"].kind == "fuse" and by_ref["F1"].state == "closed"
    assert by_ref["F2"].kind == "fuse" and by_ref["F2"].state == "closed"
    assert by_ref["R1"].kind == "zero" and by_ref["R1"].state == "closed"
    assert by_ref["FB1"].kind == "bead" and by_ref["FB1"].state == "closed"
    assert by_ref["JP1"].kind == "jumper" and by_ref["JP1"].state == "unknown"
    assert by_ref["JP2"].state == "closed"
    assert by_ref["JP3"].state == "open"
    assert by_ref["JP4"].state == "unknown"
    assert by_ref["D1"].kind == "unknown" and by_ref["D1"].state == "unknown"
    assert by_ref["R5"].kind == "unknown" and by_ref["R5"].state == "unknown"
    assert by_ref["SW1"].kind == "unknown" and by_ref["SW1"].state == "unknown"
    assert "C1" not in by_ref and "R6" not in by_ref
    assert by_ref["R7"].kind == "zero" and by_ref["R7"].state == "open"
    assert by_ref["F3"].kind == "fuse" and by_ref["F3"].state == "open"
    assert {link.kind for link in roles.links} <= {"fuse", "zero", "jumper", "bead", "unknown"}


def test_manufacturer_and_fuse_holder_are_not_a_fuse() -> None:
    m = model(
        comp(
            "J1", "EST026", [("1", "1", "VIN"), ("2", "2", "BUS")],
            mpn="EST026", props={"Type": "Connector"}, manufacturer="xcfuse(旭程)",
        ),
        comp("X2", "Fuse Holder", [("1", "1", "VIN"), ("2", "2", "BUS")], mpn="FUSE-HOLDER"),
        comp("F9", "FUSE HOLDER", [("1", "1", "VIN"), ("2", "2", "BUS")]),
        comp("J8", "Fuse", [("1", "1", "VIN"), ("2", "2", "BUS")]),
        comp("F10", "Fuse", [("1", "1", "VIN"), ("2", "2", "BUS")]),
    )
    roles = discover_power(m, library=empty_library())
    by_ref = {link.ref: link for link in roles.links}
    assert not any(link.kind == "fuse" and link.ref in {"J1", "X2", "F9", "J8"} for link in roles.links)
    assert by_ref["F10"].kind == "fuse"


def test_missing_duplicate_and_unproven_evidence_are_gaps_not_endpoints() -> None:
    m = model(
        comp("J1", "Supply", [("1", "1", "VIN"), ("2", "2", "GND")]),
        comp("U1", "MCU", [("1", "VDD", "+3V3"), ("2", "GND", "GND")]),
        comp("U2", "MCU", [("", "VDD", "+3V3"), ("2", "GND", "GND")]),
        comp("U3", "MCU", [("1", "VDD", "+3V3"), ("1", "GND", "GND")]),
        comp("U4", "MCU", [("1", "VDD", "UNP"), ("2", "GND", "GND")]),
        unproven_nets={"UNP": ()},
    )
    roles = discover_power(m, library=empty_library())
    assert "J1.1" in {e.pin for e in roles.sources}
    assert "U1.1" in {e.pin for e in roles.loads}
    assert {e.pin for e in roles.loads} == {"U1.1"}
    joined = " | ".join(roles.gaps)
    assert "U2" in joined and "缺脚号" in joined
    assert "U3" in joined and "重复" in joined
    assert "U4.1" in joined and "未证" in joined


def test_duplicate_designators_and_board_model_cross_board_identities() -> None:
    u1 = comp("U1", "MCU", [("1", "VDD", "+3V3"), ("2", "GND", "GND")])
    u2 = comp("U2", "MCU", [("1", "VDD", "+3V3"), ("2", "GND", "GND")])

    duplicate = model(u1, u2, duplicate_designators=["U1"])
    dup_roles = discover_power(duplicate, library=empty_library())
    assert "U1.1" not in {e.pin for e in dup_roles.loads}
    assert "U2.1" in {e.pin for e in dup_roles.loads}
    assert any("U1 重复" in gap for gap in dup_roles.gaps)

    cross_page = model(u1, u2, cross_page_designators={"U2": ["p1", "p2"]})
    page_roles = discover_power(cross_page, library=empty_library())
    assert "U2.1" not in {e.pin for e in page_roles.loads}
    assert "U1.1" in {e.pin for e in page_roles.loads}

    parts = {u1.designator: u1, u2.designator: u2}
    nets = {name: Net(name) for name in ("+3V3", "GND")}
    board = BoardModel(
        components=parts,
        nets=nets,
        cross_board_designators={"U1": ["other-board"], "U2": ["other-board"]},
    )
    board_roles = discover_power(board, library=empty_library())
    assert {e.pin for e in board_roles.loads} == {"U1.1", "U2.1"}
    assert not any("重复" in gap for gap in board_roles.gaps)


def test_omitted_library_reads_the_default_shelf(monkeypatch) -> None:
    library = PartLibrary(parts=[ldo_entry()])
    called = {"read": 0}

    def fake_default():
        called["read"] += 1
        return library

    monkeypatch.setattr("boardwise.rules.facts.read_default_library", fake_default)
    m = model(
        comp(
            "U1", "X", [("1", "VIN", "+5V"), ("2", "VOUT", "+3V3"), ("3", "GND", "GND")],
            mpn="REG-X",
        ),
    )
    roles = discover_power(m)
    assert called["read"] == 1
    assert [(e.pin, e.net, e.certain) for e in roles.sources] == [("U1.2", "+3V3", True)]


def test_nominal_development_shape() -> None:
    m = model(
        comp("J1", "Supply", [("1", "1", "VIN"), ("2", "2", "GND")]),
        comp("U1", "Load A", [("1", "1", "A"), ("2", "2", "GND")]),
        comp("U2", "Load B", [("1", "1", "B"), ("2", "2", "GND")]),
        comp("F1", "Fuse", [("1", "1", "VIN"), ("2", "2", "BUS")]),
        comp("R1", "0R", [("1", "1", "BUS"), ("2", "2", "A")]),
        comp("R2", "0R", [("1", "1", "BUS"), ("2", "2", "B")]),
        comp("R3", "0R", [("1", "1", "VIN"), ("2", "2", "ALT")]),
        comp("R4", "0R", [("1", "1", "ALT"), ("2", "2", "MID")]),
        comp("JP1", "Strap", [("1", "1", "MID"), ("2", "2", "BUS")]),
        comp("C1", "100nF", [("1", "1", "VIN"), ("2", "2", "BUS")]),
    )
    roles = discover_power(m, library=empty_library())
    assert [(e.pin, e.net, e.certain) for e in roles.sources] == [("J1.1", "VIN", True)]
    assert [(e.pin, e.net, e.certain) for e in roles.loads] == [
        ("U1.1", "A", True), ("U2.1", "B", True),
    ]
    assert [(link.ref, link.kind, link.state) for link in roles.links] == [
        ("F1", "fuse", "closed"),
        ("JP1", "jumper", "unknown"),
        ("R1", "zero", "closed"),
        ("R2", "zero", "closed"),
        ("R3", "zero", "closed"),
        ("R4", "zero", "closed"),
    ]
    assert roles.gaps == []


def test_endpoint_indexes_keep_first_evidence_and_distinct_pins() -> None:
    regulator = comp(
        "U1", "LDO",
        [("1", "VIN", "VIN"), ("2", "VOUT", "3V3"), ("3", "GND", "GND")],
        mpn="REG-X",
    )
    inlet = comp("J1", "Supply", [("1", "VIN", "VIN"), ("2", "GND", "GND")])
    output_header = comp(
        "J2", "Supply", [("1", "VIN", "3V3"), ("2", "GND", "GND")]
    )
    load = comp(
        "U2", "MCU",
        [("1", "VCC", "3V3"), ("2", "VDD", "3V3"), ("3", "GND", "GND")],
    )

    roles = discover_power(
        model(output_header, load, inlet, regulator),
        library=PartLibrary(parts=[ldo_entry()]),
    )

    assert [(item.pin, item.net) for item in roles.sources] == [
        ("J1.1", "VIN"), ("U1.2", "3V3"),
    ]
    assert "连接器 J1" in roles.sources[0].basis
    assert [(item.pin, item.net) for item in roles.loads] == [
        ("U1.1", "VIN"), ("U2.1", "3V3"), ("U2.2", "3V3"),
    ]


def test_positive_supply_named_ground_port_is_evidence_not_inlet() -> None:
    m = model(
        comp(
            "J4", "Header",
            [("1", "+24V", "GND"), ("2", "VCC", "GND"), ("3", "OUT", "GND")],
        ),
        comp("J5", "Supply", [("1", "VIN", "+24V"), ("2", "GND", "GND")]),
        comp("U8", "MCU", [("1", "VIN", "GND"), ("2", "GND", "GND")]),
        comp("JP1", "Strap", [("1", "1", "A"), ("2", "2", "B")]),
    )
    roles = discover_power(m, library=empty_library())
    conflicts = getattr(roles, "conflicts", {})
    assert set(conflicts) == {"J4.1", "J4.2", "U8.1"}
    assert "+24V" in conflicts["J4.1"] and "GND" in conflicts["J4.1"]
    assert "VCC" in conflicts["J4.2"] and "GND" in conflicts["J4.2"]
    assert "VIN" in conflicts["U8.1"] and "GND" in conflicts["U8.1"]
    assert all("不作为供电入口" in evidence for evidence in conflicts.values())
    assert all(e.pin not in {"J4.1", "J4.2"} for e in roles.sources)
    assert ("J5.1", "+24V", True) in {
        (e.pin, e.net, e.certain) for e in roles.sources
    }


def test_unmarked_jumper_control_stays_unknown_without_conflict_evidence() -> None:
    m = model(
        comp("JP1", "Strap", [("1", "1", "A"), ("2", "2", "B")]),
        comp("J1", "Header", [("1", "VIN", "VIN"), ("2", "2", "GND")]),
    )
    roles = discover_power(m, library=empty_library())
    assert [(link.ref, link.kind, link.state) for link in roles.links] == [
        ("JP1", "jumper", "unknown"),
    ]
    assert getattr(roles, "conflicts", {}) == {}
    assert "J1.1" in {e.pin for e in roles.sources}


def test_grounded_fuse_is_an_unknown_link_only() -> None:
    m = model(
        comp("F1", "Fuse", [("1", "1", "NODE"), ("2", "2", "GND")]),
        comp("FU2", "Fuse", [("1", "1", "GND"), ("2", "2", "BUS")]),
        comp("F3", "Fuse", [("1", "1", "BUS"), ("2", "2", "VIN")]),
        comp("J9", "Header", [("1", "1", "NODE"), ("2", "2", "GND")]),
    )
    roles = discover_power(m, library=empty_library())
    by_ref = {link.ref: link for link in roles.links}
    assert (by_ref["F1"].kind, by_ref["F1"].state) == ("fuse", "unknown")
    assert (by_ref["FU2"].kind, by_ref["FU2"].state) == ("fuse", "unknown")
    assert "接地异常" in by_ref["F1"].basis
    assert "接地异常" in by_ref["FU2"].basis
    assert (by_ref["F3"].kind, by_ref["F3"].state) == ("fuse", "closed")
    assert "J9.1" not in {e.pin for e in roles.sources}
    assert roles.loads == [] and roles.gaps == []


def test_zero_ohm_jumper_states_and_explicit_dnp_priority() -> None:
    m = model(
        comp("JP10", "0R", [("1", "1", "A"), ("2", "2", "B")]),
        comp("JP11", "0Ω", [("1", "1", "A"), ("2", "2", "B")]),
        comp("JP12", "0R", [("1", "1", "A"), ("2", "2", "B")], props={"DNP": "true"}),
        comp("JP13", "0Ω", [("1", "1", "A"), ("2", "2", "B")], props={"DNP": "yes"}),
        comp("JP14", "10k", [("1", "1", "A"), ("2", "2", "B")]),
        comp("JP15", "0R", [("1", "1", "A"), ("2", "2", "B")], props={"DNP": "false"}),
    )
    roles = discover_power(m, library=empty_library())
    state = {link.ref: link.state for link in roles.links}
    assert state == {
        "JP10": "closed",
        "JP11": "closed",
        "JP12": "open",
        "JP13": "open",
        "JP14": "unknown",
        "JP15": "closed",
    }


def test_controlled_path_terminals_are_not_ordinary_loads() -> None:
    load_switch = comp(
        "U1", "Load Switch",
        [("1", "VIN", "+5V"), ("2", "VOUT", "+5V_SW"), ("3", "EN", "EN"), ("4", "GND", "GND")],
        props={"Description": "integrated load switch"},
    )
    mux = comp(
        "U2", "Mux",
        [("1", "VIN", "+5V"), ("2", "VOUT", "+5V_MUX"), ("3", "CTRL", "CTRL"), ("4", "GND", "GND")],
    )
    regulator = comp(
        "U3", "LDO",
        [("1", "VIN", "+5V"), ("2", "VOUT", "+3V3"), ("3", "CTRL", "CTRL"), ("4", "GND", "GND")],
    )
    m = model(load_switch, mux, regulator)
    roles = discover_power(m, library=empty_library())
    assert controlled_terminals(load_switch) == ("1", "2")
    assert controlled_terminals(mux) == ("1", "2")
    assert controlled_terminals(regulator) is None
    assert {e.pin for e in roles.loads} == {"U3.1"}
    assert {e.pin for e in roles.sources} == {"U3.2"}


def test_controlled_terminals_require_one_verified_pin_per_side() -> None:
    explicit_enable = comp(
        "U10", "Load Switch",
        [("1", "VIN", "A"), ("2", "VOUT", "B"), ("3", "EN", "EN")],
    )
    explicit_aliases = comp(
        "U11", "Load Switch",
        [("1", "IN", "A"), ("2", "OUT", "B"), ("3", "EN", "EN")],
    )
    ambiguous_input = comp(
        "U12", "Mux",
        [("1", "VIN", "A"), ("2", "VIN", "A2"), ("3", "VOUT", "B"), ("4", "ON", "EN")],
    )
    missing_number = comp(
        "U13", "Mux",
        [("", "VIN", "A"), ("2", "VOUT", "B"), ("3", "ON", "EN")],
    )
    duplicate_number = comp(
        "U14", "Mux",
        [("1", "VIN", "A"), ("2", "VOUT", "B"), ("2", "ON", "EN")],
    )
    no_control = comp(
        "U15", "Mux",
        [("1", "VIN", "A"), ("2", "VOUT", "B"), ("3", "GND", "GND")],
    )
    regulator = comp(
        "U16", "Buck converter",
        [("1", "VIN", "A"), ("2", "VOUT", "B"), ("3", "CTRL", "EN")],
    )
    assert controlled_terminals(explicit_enable) == ("1", "2")
    assert controlled_terminals(explicit_aliases) == ("1", "2")
    for component in (
        ambiguous_input, missing_number, duplicate_number, no_control, regulator
    ):
        assert controlled_terminals(component) is None
    roles = discover_power(model(ambiguous_input), library=empty_library())
    assert not any(e.pin in {"U12.1", "U12.2"} for e in roles.loads)


def test_incomplete_explicit_load_switch_is_not_an_ordinary_load() -> None:
    incomplete = comp(
        "U17", "Load Switch",
        [("1", "VIN", "+5V"), ("2", "GND", "GND")],
    )
    roles = discover_power(model(incomplete), library=empty_library())
    assert controlled_terminals(incomplete) is None
    assert roles.loads == []
    assert roles.sources == []


def test_power_roles_conflicts_default_preserves_positional_api() -> None:
    roles = PowerRoles([], [], [], [])
    assert roles.conflicts == {}
