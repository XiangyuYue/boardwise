"""The optocoupler shared-return rule (``conn-optocoupler-shared-return``).

Every model here is built in memory. The positive cases pin the field shape,
the evidence and the structured target; the negative cases pin the boundaries
that must stay silent (a correct isolation topology, non-optocoupler parts,
open/NC pins, contradictory or lookalike identities).
"""

from __future__ import annotations

import json

import pytest

from boardwise import cli
from boardwise.core.model import Component, DesignModel, Net, Pin
from boardwise.rules.base import Rule
from boardwise.rules.connectivity import OptocouplerSharedReturn
from boardwise.rules.i18n import RULE_NAMES_ZH

RULE_ID = "conn-optocoupler-shared-return"


def _component(
    designator: str,
    pins: list[tuple[str, str, str | None]],
    *,
    value: str = "",
    mpn: str = "",
    lcsc_part: str = "",
    footprint: str = "SMD-4P",
    props: dict | None = None,
) -> Component:
    return Component(
        uid=f"uid-{designator}",
        designator=designator,
        value=value,
        mpn=mpn,
        lcsc_part=lcsc_part,
        footprint=footprint,
        props=props or {},
        pins=[Pin(str(number), name, net) for number, name, net in pins],
    )


def _model(*components: Component) -> DesignModel:
    model = DesignModel()
    for comp in components:
        model.components[comp.designator] = comp
    for comp in components:
        for pin in comp.pins:
            if pin.net is None:
                continue
            net = model.nets.setdefault(pin.net, Net(pin.net))
            net.pins.append((comp.designator, pin.number))
    return model


def _pc817_shape() -> Component:
    return _component(
        "U18",
        [("1", "AN", "IN"), ("2", "CAT", "GND"), ("3", "EM", "GND"), ("4", "COL", "OUT")],
        value="PC817",
        mpn="PC817X2NIP0F",
        lcsc_part="C7437",
        props={"device_name": "PC817X2NIP0F_C7437"},
    )


def _enet_document(component: Component) -> dict:
    return {
        "components": {
            component.uid: {
                "props": {
                    "Designator": component.designator,
                    "Value": component.value,
                    "Manufacturer Part": component.mpn,
                    "Supplier Part": component.lcsc_part,
                    "Footprint": component.footprint,
                    **component.props,
                },
                "pinInfoMap": {
                    pin.number: {
                        "number": pin.number,
                        "name": pin.name,
                        "net": pin.net,
                    }
                    for pin in component.pins
                },
            }
        }
    }


def _rule_findings(model: DesignModel) -> list:
    return OptocouplerSharedReturn().check(model)


def test_pc817_real_shape_shared_gnd_is_error():
    findings = _rule_findings(_model(_pc817_shape()))

    assert len(findings) == 1
    finding = findings[0]
    assert finding.rule_id == RULE_ID
    assert finding.severity == "ERROR"
    assert finding.level == "L1-connectivity"
    assert "U18" in finding.message
    assert "GND" in finding.message
    assert "pin2" in finding.message and "pin3" in finding.message
    assert finding.evidence == [
        "U18 pin2 (CAT) @ GND",
        "U18 pin3 (EM) @ GND",
    ]
    assert finding.target is not None
    assert finding.target.component_ref == "U18"
    assert finding.target.pin_refs == ["2", "3"]
    assert finding.target.net_refs == ["GND"]
    assert finding.target.expected_before == ""
    assert finding.target.suggested_after == ""


def test_pc817_numeric_fallback_when_pin_names_empty():
    comp = _component(
        "U2",
        [("1", "", "IN"), ("2", "", "PGND"), ("3", "", "PGND"), ("4", "", "OUT")],
        value="PC817",
    )

    findings = _rule_findings(_model(comp))

    assert len(findings) == 1
    assert findings[0].severity == "ERROR"
    assert findings[0].target.pin_refs == ["2", "3"]
    assert findings[0].target.net_refs == ["PGND"]
    assert "PGND" in findings[0].message


def test_tlp181_shared_return_on_non_ground_net_is_still_error():
    comp = _component(
        "U3",
        [
            ("1", "ANODE", "A_IN"),
            ("2", "CATHODE", "RET_X"),
            ("3", "EMITTER", "RET_X"),
            ("4", "COLLECTOR", "OUT"),
        ],
        mpn="TLP181",
    )

    findings = _rule_findings(_model(comp))

    assert len(findings) == 1
    assert findings[0].target.pin_refs == ["2", "3"]
    assert findings[0].target.net_refs == ["RET_X"]
    assert "RET_X" in findings[0].message


def test_unknown_mpn_with_four_named_roles_is_recognised():
    comp = _component(
        "U4",
        [("1", "AN", "A_IN"), ("2", "CAT", "GND"), ("3", "EM", "GND"), ("4", "COL", "OUT")],
        mpn="HOUSE-OPT",
    )

    findings = _rule_findings(_model(comp))

    assert len(findings) == 1
    assert findings[0].severity == "ERROR"
    assert findings[0].target.component_ref == "U4"
    assert findings[0].target.net_refs == ["GND"]


def test_two_violating_optocouplers_produce_two_errors_in_designator_order():
    first = _component(
        "U2",
        [("1", "AN", "A_IN"), ("2", "CAT", "GND"), ("3", "EM", "GND"), ("4", "COL", "OUT")],
        value="PC817",
    )
    second = _component(
        "U10",
        [("1", "AN", "A_IN2"), ("2", "CAT", "GND"), ("3", "EM", "GND"), ("4", "COL", "OUT2")],
        value="PC817",
    )

    findings = _rule_findings(_model(second, first))

    assert len(findings) == 2
    assert [finding.severity for finding in findings] == ["ERROR", "ERROR"]
    assert [finding.target.component_ref for finding in findings] == ["U10", "U2"]


def test_correctly_isolated_pc817_is_clean():
    comp = _component(
        "U18",
        [
            ("1", "AN", "LED_A"),
            ("2", "CAT", "PGND"),
            ("3", "EM", "GND"),
            ("4", "COL", "OUT_SIG"),
        ],
        value="PC817",
        mpn="PC817X2NIP0F",
        lcsc_part="C7437",
        props={"device_name": "PC817X2NIP0F_C7437"},
    )

    assert _rule_findings(_model(comp)) == []


def test_non_optocoupler_four_pin_parts_on_gnd_are_not_flagged():
    connector = _component(
        "J1",
        [("1", "P1", "A"), ("2", "P2", "GND"), ("3", "P3", "GND"), ("4", "P4", "B")],
        mpn="TJL1-2",
    )
    regulator = _component(
        "U5",
        [("1", "GND", "GND"), ("2", "GND", "GND"), ("3", "VIN", "VIN"), ("4", "VOUT", "VOUT")],
        mpn="AMS1117",
    )

    assert _rule_findings(_model(connector)) == []
    assert _rule_findings(_model(regulator)) == []


def test_opamp_pin_names_are_not_optocoupler_roles():
    comp = _component(
        "U6",
        [("1", "IN+", "INP"), ("2", "IN-", "GND"), ("3", "OUT", "OUT"), ("4", "V-", "GND")],
        value="LM358",
        mpn="LM358",
    )

    assert _rule_findings(_model(comp)) == []


def test_open_or_nc_cathode_emitter_are_clean():
    for cathode_net, emitter_net in (
        (None, "GND"),
        ("GND", None),
        ("", "GND"),
        ("GND", ""),
        ("NC", "NC"),
        ("N/C", "N/C"),
    ):
        comp = _component(
            "U7",
            [
                ("1", "AN", "A_IN"),
                ("2", "CAT", cathode_net),
                ("3", "EM", emitter_net),
                ("4", "COL", "OUT"),
            ],
            value="PC817",
        )
        assert _rule_findings(_model(comp)) == [], (cathode_net, emitter_net)


def test_pc817_with_contradictory_pin2_role_is_skipped():
    comp = _component(
        "U8",
        [("1", "AN", "A_IN"), ("2", "COL", "GND"), ("3", "EM", "GND"), ("4", "VCC", "OUT")],
        value="PC817",
    )

    assert _rule_findings(_model(comp)) == []


def test_pc817_named_roles_that_contradict_numeric_roles_are_skipped():
    # pin 2 is named as the anode, so it cannot be the cathode by number.
    anode_named = _component(
        "U8A",
        [("1", "AN", "A_IN"), ("2", "AN", "GND"), ("3", "EM", "GND"), ("4", "COL", "OUT")],
        value="PC817",
    )
    # two CAT names make the named cathode ambiguous, and pin 3 is named as
    # the cathode; neither pin may be read as the emitter by number.
    duplicated_cathode = _component(
        "U8B",
        [("1", "AN", "A_IN"), ("2", "CAT", "GND"), ("3", "CAT", "GND"), ("4", "COL", "OUT")],
        value="PC817",
    )

    assert _rule_findings(_model(anode_named)) == []
    assert _rule_findings(_model(duplicated_cathode)) == []


def test_lookalike_mpn_does_not_match():
    comp = _component(
        "U9",
        [("1", "", "IN"), ("2", "", "GND"), ("3", "", "GND"), ("4", "", "OUT")],
        mpn="XPC8170",
    )

    assert _rule_findings(_model(comp)) == []


def test_named_cathode_and_emitter_without_opto_identity_is_skipped():
    comp = _component(
        "U11",
        [("1", "VIN", "VIN"), ("2", "CAT", "GND"), ("3", "EM", "GND"), ("4", "VOUT", "OUT")],
        mpn="HOUSE-REG",
    )

    assert _rule_findings(_model(comp)) == []


@pytest.mark.parametrize(
    "identity",
    [
        "PC817",
        "LTV817",
        "LTV-817",
        "EL817",
        "TLP181",
        "TLP291",
        "PS2501",
        "CNY17",
        "4N25",
        "4N26",
        "4N28",
        "4N35",
        "4N37",
    ],
)
def test_whitelisted_families_are_recognised(identity):
    comp = _component(
        "U12",
        [("1", "AN", "A_IN"), ("2", "CAT", "GND"), ("3", "EM", "GND"), ("4", "COL", "OUT")],
        mpn=identity,
    )

    findings = _rule_findings(_model(comp))

    assert len(findings) == 1, identity
    assert findings[0].severity == "ERROR"


def test_rule_and_review_do_not_touch_the_shelf(monkeypatch):
    import boardwise.rules.connectivity as connectivity
    import boardwise.rules.facts as facts
    from boardwise.engines.review import run_review

    def fail_shelf_read(*args, **kwargs):
        raise AssertionError("the optocoupler rule must not read the shelf")

    monkeypatch.setattr(facts, "read_default_library", fail_shelf_read)
    monkeypatch.setattr(connectivity, "default_shelf", fail_shelf_read)
    model = _model(_pc817_shape())

    direct = _rule_findings(model)
    assert [(finding.rule_id, finding.severity) for finding in direct] == [
        (RULE_ID, "ERROR")
    ]

    # The collector is the partial-report path the CLI passes: unrelated
    # shelf-backed facts rules may error here, and the new rule must still
    # have decided from pins and nets alone.
    errored: list[str] = []
    findings = run_review(model, rules_errored=errored)
    assert RULE_ID not in errored
    assert any(
        finding.rule_id == RULE_ID and finding.severity == "ERROR"
        for finding in findings
    )


def test_builtin_registry_and_default_run_include_the_rule():
    from boardwise.engines.review import BUILTIN_RULES, INTENT_RULES, run_review

    ids = [rule.id for rule in BUILTIN_RULES]
    assert ids.count(RULE_ID) == 1
    assert ids[-1] == RULE_ID
    assert OptocouplerSharedReturn not in INTENT_RULES
    assert RULE_NAMES_ZH[RULE_ID].strip()
    assert any("\u4e00" <= char <= "\u9fff" for char in RULE_NAMES_ZH[RULE_ID])

    built_in = next(rule for rule in BUILTIN_RULES if rule.id == RULE_ID)
    assert isinstance(built_in, OptocouplerSharedReturn)
    assert OptocouplerSharedReturn.__bases__ == (Rule,)

    findings = run_review(_model(_pc817_shape()))
    hits = [finding for finding in findings if finding.rule_id == RULE_ID]
    assert len(hits) == 1
    assert hits[0].severity == "ERROR"


def test_cli_review_exit_code_and_json_follow_the_rule(tmp_path, capsys):
    bad = tmp_path / "shared_return.enet"
    bad.write_text(json.dumps(_enet_document(_pc817_shape())), encoding="utf-8")
    bad_json = tmp_path / "shared_return.json"
    assert cli.main(["review", str(bad), "--json", str(bad_json)]) == 1
    bad_payload = json.loads(bad_json.read_text(encoding="utf-8"))
    bad_hits = [
        finding for finding in bad_payload["findings"] if finding["rule_id"] == RULE_ID
    ]
    assert len(bad_hits) == 1
    assert bad_hits[0]["severity"] == "ERROR"
    assert bad_payload["summary"]["ERROR"] == 1

    isolated = _component(
        "U18",
        [
            ("1", "AN", "LED_A"),
            ("2", "CAT", "PGND"),
            ("3", "EM", "GND"),
            ("4", "COL", "OUT_SIG"),
        ],
        value="PC817",
        mpn="PC817X2NIP0F",
        lcsc_part="C7437",
        props={"device_name": "PC817X2NIP0F_C7437"},
    )
    good = tmp_path / "isolated.enet"
    good.write_text(json.dumps(_enet_document(isolated)), encoding="utf-8")
    good_json = tmp_path / "isolated.json"
    assert cli.main(["review", str(good), "--json", str(good_json)]) == 0
    good_payload = json.loads(good_json.read_text(encoding="utf-8"))
    assert [
        finding for finding in good_payload["findings"] if finding["rule_id"] == RULE_ID
    ] == []
    capsys.readouterr()
