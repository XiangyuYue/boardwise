"""R4 optocoupler common-ground blind spot and explicit non-isolated waiver.

Matrix pinned here (all through production entry points: the real rule object
from BUILTIN_RULES / OptocouplerSharedReturn.check and the production .enet
parser + run_review / cli review):

* single merged ground net name (GND or PGND) -> ERROR (already reported at
  the base commit; pinned here as the regression floor);
* two ground net names (PGND / GND) joined by explicit conductive tie
  components (zero-ohm resistor, net-tie, solder jumper, or a chain) -> ERROR;
* ordinary non-zero resistors are not treated as conductive ties (boundary);
* normal isolation (different nets, no tie) -> clean;
* plain LED / diode / phototransistor parts on the same rails -> not flagged;
* Boardwise.Isolation = "non-isolated" on the optocoupler -> no ERROR, one
  INFO waiver record (auditable); absent or "isolated" -> ERROR;
* malformed / empty / bool / wrong-type declaration -> rejected, never an
  exemption, disclosed as WARN; violation stays ERROR;
* declaration on a non-optocoupler / unrecognised part -> invalid target,
  waives nothing, disclosed as WARN.
"""

from __future__ import annotations

import json

import pytest

from boardwise import cli
from boardwise.core.model import Component, DesignModel, Net, Pin
from boardwise.engines.review import BUILTIN_RULES, INTENT_RULES, run_review
from boardwise.rules.connectivity import OptocouplerSharedReturn
from boardwise.rules.i18n import RULE_NAMES_ZH

RULE_ID = "conn-optocoupler-shared-return"
DECL_KEY = "Boardwise.Isolation"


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


def _opto(
    designator: str = "U18",
    *,
    cathode_net: str | None = "GND",
    emitter_net: str | None = "GND",
    anode_net: str | None = "LED_A",
    collector_net: str | None = "OUT",
    names: tuple[str, str, str, str] = ("AN", "CAT", "EM", "COL"),
    value: str = "PC817",
    mpn: str = "PC817X2NIP0F",
    lcsc_part: str = "C7437",
    props: dict | None = None,
) -> Component:
    return _component(
        designator,
        [
            ("1", names[0], anode_net),
            ("2", names[1], cathode_net),
            ("3", names[2], emitter_net),
            ("4", names[3], collector_net),
        ],
        value=value,
        mpn=mpn,
        lcsc_part=lcsc_part,
        props=props,
    )


def _tie(
    designator: str = "R90",
    *,
    first_net: str = "PGND",
    second_net: str = "GND",
    value: str = "0R",
    mpn: str = "",
    props: dict | None = None,
) -> Component:
    return _component(
        designator,
        [("1", "1", first_net), ("2", "2", second_net)],
        value=value,
        mpn=mpn,
        footprint="R0603",
        props=props,
    )


def _rule_findings(model: DesignModel) -> list:
    return OptocouplerSharedReturn().check(model)


def _opto_hits(model: DesignModel) -> list:
    """Production rule chain, filtered to this rule id."""
    return [finding for finding in run_review(model) if finding.rule_id == RULE_ID]


def _enet_document(*components: Component) -> dict:
    return {
        "components": {
            comp.uid: {
                "props": {
                    "Designator": comp.designator,
                    "Value": comp.value,
                    "Manufacturer Part": comp.mpn,
                    "Supplier Part": comp.lcsc_part,
                    "Footprint": comp.footprint,
                    **comp.props,
                },
                "pinInfoMap": {
                    pin.number: {"number": pin.number, "name": pin.name, "net": pin.net}
                    for pin in comp.pins
                },
            }
            for comp in components
        }
    }


def _from_enet(*components: Component) -> DesignModel:
    from boardwise.parsers.enet import enet_dict_to_model

    # Match the production review/checkup loaders (`product_only=True`): only
    # then do the Boardwise.* instance properties enter Component.props.
    return enet_dict_to_model(_enet_document(*components), product_only=True)


# ------------------------------------------------- single merged ground net


@pytest.mark.parametrize("ground", ["GND", "PGND"])
def test_single_merged_ground_net_is_error_through_production_review(ground):
    model = _from_enet(_opto(cathode_net=ground, emitter_net=ground))
    hits = _opto_hits(model)

    assert len(hits) == 1
    finding = hits[0]
    assert finding.rule_id == RULE_ID
    assert finding.severity == "ERROR"
    assert finding.level == "L1-connectivity"
    assert "U18" in finding.message and ground in finding.message
    assert finding.target is not None
    assert finding.target.component_ref == "U18"
    assert finding.target.pin_refs == ["2", "3"]
    assert finding.target.net_refs == [ground]


@pytest.mark.parametrize("ground", ["GND", "PGND"])
def test_cli_review_single_merged_ground_exits_1(tmp_path, monkeypatch, ground):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    src = tmp_path / f"merged_{ground}.enet"
    src.write_text(
        json.dumps(_enet_document(_opto(cathode_net=ground, emitter_net=ground))),
        encoding="utf-8",
    )
    out = tmp_path / f"merged_{ground}.json"

    assert cli.main(["review", str(src), "--json", str(out)]) == 1
    payload = json.loads(out.read_text(encoding="utf-8"))
    hits = [f for f in payload["findings"] if f["rule_id"] == RULE_ID]
    assert len(hits) == 1 and hits[0]["severity"] == "ERROR"
    assert payload["summary"]["ERROR"] == 1


def test_builtin_registry_count_order_and_i18n_are_unchanged():
    ids = [rule.id for rule in BUILTIN_RULES]
    assert len(BUILTIN_RULES) == 24
    assert ids.count(RULE_ID) == 1
    assert ids[-1] == RULE_ID
    assert OptocouplerSharedReturn not in INTENT_RULES
    assert RULE_NAMES_ZH[RULE_ID] == "光耦隔离两侧共地"
    built_in = next(rule for rule in BUILTIN_RULES if rule.id == RULE_ID)
    assert isinstance(built_in, OptocouplerSharedReturn)


# ------------------------------------ two names joined by explicit tie parts


@pytest.mark.parametrize("value", ["0R", "0Ω", "0", "0 ohm", "0.0R"])
def test_zero_ohm_tie_between_pgnd_and_gnd_is_error(value):
    model = _from_enet(
        _opto(cathode_net="PGND", emitter_net="GND"),
        _tie("R90", first_net="PGND", second_net="GND", value=value),
    )
    hits = _opto_hits(model)

    assert len(hits) == 1, value
    finding = hits[0]
    assert finding.severity == "ERROR"
    assert finding.rule_id == RULE_ID
    assert "U18" in finding.message and "R90" in finding.message
    assert "explicit conductive tie" in finding.message
    assert finding.evidence == [
        "U18 pin2 (CAT) @ PGND",
        "U18 pin3 (EM) @ GND",
        f"R90 ({value}) pin1 @ PGND <-> pin2 @ GND (explicit conductive tie)",
    ]
    assert finding.target is not None
    assert finding.target.component_ref == "U18"
    assert finding.target.pin_refs == ["2", "3"]
    assert finding.target.net_refs == ["PGND", "GND"]
    assert finding.target.expected_before == ""
    assert finding.target.suggested_after == ""


@pytest.mark.parametrize(
    "value,mpn",
    [
        ("Net-Tie", ""),
        ("SolderJumper", ""),
        ("SJ_NETTIE", ""),
        ("JUMPER", ""),
        ("TP", "NET-TIE-2P"),
    ],
)
def test_named_net_tie_or_jumper_between_pgnd_and_gnd_is_error(value, mpn):
    model = _model(
        _opto(cathode_net="PGND", emitter_net="GND"),
        _tie("JP1", first_net="PGND", second_net="GND", value=value, mpn=mpn),
    )
    hits = _rule_findings(model)

    assert len(hits) == 1, (value, mpn)
    assert hits[0].severity == "ERROR"
    assert "JP1" in hits[0].message
    assert any("JP1" in line for line in hits[0].evidence)


def test_chain_of_two_zero_ohm_jumpers_pgnd_mid_gnd_is_error():
    model = _model(
        _opto(cathode_net="PGND", emitter_net="GND"),
        _tie("R91", first_net="GND", second_net="MID", value="0R"),
        _tie("R90", first_net="PGND", second_net="MID", value="0R"),
    )
    hits = _rule_findings(model)

    assert len(hits) == 1
    finding = hits[0]
    assert finding.severity == "ERROR"
    assert "R90" in finding.message and "R91" in finding.message
    assert finding.evidence[2:] == [
        "R90 (0R) pin1 @ PGND <-> pin2 @ MID (explicit conductive tie)",
        "R91 (0R) pin1 @ GND <-> pin2 @ MID (explicit conductive tie)",
    ]


@pytest.mark.parametrize("value", ["10k", "1R", "100", "1M", "0.1R"])
def test_nonzero_resistor_between_pgnd_and_gnd_is_not_an_explicit_tie(value):
    model = _model(
        _opto(cathode_net="PGND", emitter_net="GND"),
        _tie("R90", first_net="PGND", second_net="GND", value=value),
    )

    assert _rule_findings(model) == [], value


def test_zero_ohm_tie_that_does_not_reach_emitter_net_is_clean():
    model = _model(
        _opto(cathode_net="PGND", emitter_net="GND"),
        _tie("R90", first_net="PGND", second_net="SEC_GND", value="0R"),
    )

    assert _rule_findings(model) == []
    assert _opto_hits(model) == []


def test_correct_isolation_with_two_ground_names_and_no_tie_is_clean():
    model = _from_enet(_opto(cathode_net="PGND", emitter_net="GND"))

    assert _opto_hits(model) == []


@pytest.mark.parametrize(
    "value,names,mpn",
    [
        ("TLP181", ("AN", "CAT", "EM", "COL"), "TLP181"),
        ("PC817", ("1", "2", "3", "4"), ""),
        ("HOUSE-OPT", ("AN", "CAT", "EM", "COL"), "HOUSE-OPT"),
    ],
)
def test_other_recognised_optocoupler_shapes_also_report_explicit_tie(
    value, names, mpn
):
    model = _model(
        _opto(
            cathode_net="PGND",
            emitter_net="GND",
            names=names,
            value=value,
            mpn=mpn,
        ),
        _tie("R90", first_net="PGND", second_net="GND", value="0R"),
    )
    hits = _rule_findings(model)

    assert len(hits) == 1 and hits[0].severity == "ERROR", (value, names)


def test_unrecognised_lookalike_without_role_names_and_tie_is_skipped():
    # Numeric pin names isolate the identity/family route: explicit AN/CAT/EM/COL
    # names are their own recognition route for this rule (pinned by
    # test_optocoupler_shared_return.py::test_unknown_mpn_with_four_named_roles_is_recognised).
    model = _model(
        _opto(
            cathode_net="PGND",
            emitter_net="GND",
            names=("1", "2", "3", "4"),
            value="XPC8170",
            mpn="XPC8170",
        ),
        _tie("R90", first_net="PGND", second_net="GND", value="0R"),
    )

    assert _rule_findings(model) == []


def test_plain_led_diode_and_phototransistor_on_shared_rails_are_not_flagged():
    led = _component(
        "D1",
        [("1", "A", "PGND"), ("2", "K", "GND")],
        value="LED",
        mpn="LTST-C190GKT",
    )
    diode = _component(
        "D2",
        [("1", "A", "PGND"), ("2", "K", "GND")],
        value="1N4148",
        mpn="1N4148W",
    )
    phototransistor = _component(
        "Q1",
        [("1", "E", "GND"), ("2", "C", "OUT")],
        value="PT",
        mpn="LTR-3208E",
    )
    model = _model(
        led,
        diode,
        phototransistor,
        _tie("R90", first_net="PGND", second_net="GND", value="0R"),
    )

    assert _rule_findings(model) == []
    assert _opto_hits(model) == []


# ------------------------------------------- explicit non-isolated exemption


def test_explicit_isolated_or_absent_declaration_still_reports_error():
    for props in ({}, {DECL_KEY: "isolated"}):
        direct = _rule_findings(
            _model(_opto(cathode_net="GND", emitter_net="GND", props=props))
        )
        assert [f.severity for f in direct] == ["ERROR"], props
        tied = _rule_findings(
            _model(
                _opto(cathode_net="PGND", emitter_net="GND", props=props),
                _tie("R90", first_net="PGND", second_net="GND", value="0R"),
            )
        )
        assert [f.severity for f in tied] == ["ERROR"], props


def test_enet_parser_passes_boardwise_isolation_property_through():
    model = _from_enet(
        _opto(
            cathode_net="GND",
            emitter_net="GND",
            props={DECL_KEY: "non-isolated"},
        )
    )

    assert model.components["U18"].props[DECL_KEY] == "non-isolated"


def test_valid_non_isolated_waives_direct_common_ground_with_info_record():
    model = _from_enet(
        _opto(
            cathode_net="GND",
            emitter_net="GND",
            props={DECL_KEY: "non-isolated"},
        )
    )
    hits = _opto_hits(model)

    assert [f.severity for f in hits] == ["INFO"]
    finding = hits[0]
    assert finding.rule_id == RULE_ID
    assert finding.level == "L1-connectivity"
    assert "U18" in finding.message
    assert "non-isolated" in finding.message and "WAIVED" in finding.message
    assert finding.evidence == [
        "U18 Boardwise.Isolation = 'non-isolated' (declared non-isolated application)",
        "U18 pin2 (CAT) @ GND",
        "U18 pin3 (EM) @ GND",
    ]
    assert finding.target is not None
    assert finding.target.component_ref == "U18"
    assert finding.target.pin_refs == ["2", "3"]
    assert finding.target.net_refs == ["GND"]


def test_valid_non_isolated_waives_explicit_tie_with_info_record():
    model = _model(
        _opto(
            cathode_net="PGND",
            emitter_net="GND",
            props={DECL_KEY: "non-isolated"},
        ),
        _tie("R90", first_net="PGND", second_net="GND", value="0R"),
    )
    hits = _rule_findings(model)

    assert [f.severity for f in hits] == ["INFO"]
    finding = hits[0]
    assert "WAIVED" in finding.message and "R90" in finding.message
    assert "PGND" in finding.message and "GND" in finding.message
    assert finding.evidence == [
        "U18 Boardwise.Isolation = 'non-isolated' (declared non-isolated application)",
        "U18 pin2 (CAT) @ PGND",
        "U18 pin3 (EM) @ GND",
        "R90 (0R) pin1 @ PGND <-> pin2 @ GND (explicit conductive tie)",
    ]
    assert finding.target.net_refs == ["PGND", "GND"]


def test_valid_non_isolated_on_clean_topology_records_declaration_only():
    model = _model(
        _opto(
            cathode_net="PGND",
            emitter_net="GND",
            props={DECL_KEY: "non-isolated"},
        )
    )
    hits = _rule_findings(model)

    assert [f.severity for f in hits] == ["INFO"]
    assert "nothing is waived" in hits[0].message
    assert hits[0].target.component_ref == "U18"


def test_valid_non_isolated_cli_review_exits_0_and_records_info(tmp_path, monkeypatch):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    src = tmp_path / "waived.enet"
    src.write_text(
        json.dumps(
            _enet_document(
                _opto(
                    cathode_net="GND",
                    emitter_net="GND",
                    props={DECL_KEY: "non-isolated"},
                )
            )
        ),
        encoding="utf-8",
    )
    out = tmp_path / "waived.json"

    assert cli.main(["review", str(src), "--json", str(out)]) == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    hits = [f for f in payload["findings"] if f["rule_id"] == RULE_ID]
    assert len(hits) == 1
    assert hits[0]["severity"] == "INFO"
    assert "non-isolated" in hits[0]["message"]
    assert payload["summary"]["ERROR"] == 0
    assert payload["summary"]["INFO"] >= 1


@pytest.mark.parametrize(
    "bad",
    [
        "",
        " ",
        "non_isolated",
        "nonisolated",
        "NON-ISOLATED",
        "non-isolated ",
        " true",
        "yes",
        "1",
        True,
        False,
        1,
        0,
        None,
        ["non-isolated"],
        {"value": "non-isolated"},
    ],
)
def test_invalid_declaration_is_rejected_disclosed_and_never_exempts(bad):
    props = {DECL_KEY: bad}
    direct = _rule_findings(
        _model(_opto(cathode_net="GND", emitter_net="GND", props=props))
    )
    by_severity = {f.severity: f for f in direct}
    assert sorted(f.severity for f in direct) == ["ERROR", "WARN"], bad
    assert "share net 'GND'" in by_severity["ERROR"].message
    assert any(
        "rejected invalid declaration" in line
        for line in by_severity["ERROR"].evidence
    )
    warn = by_severity["WARN"]
    assert "invalid" in warn.message and "rejected" in warn.message
    assert "NOT an exemption" in warn.message
    assert repr(bad) in warn.evidence[0]
    assert type(bad).__name__ in warn.evidence[0]

    clean = _rule_findings(
        _model(_opto(cathode_net="PGND", emitter_net="GND", props=props))
    )
    assert [f.severity for f in clean] == ["WARN"], bad
    assert clean[0].rule_id == RULE_ID


def test_invalid_declaration_does_not_waive_explicit_tie_either():
    model = _model(
        _opto(
            cathode_net="PGND",
            emitter_net="GND",
            props={DECL_KEY: "non_isolated"},
        ),
        _tie("R90", first_net="PGND", second_net="GND", value="0R"),
    )
    findings = _rule_findings(model)

    assert sorted(f.severity for f in findings) == ["ERROR", "WARN"]
    error = next(f for f in findings if f.severity == "ERROR")
    assert "explicit conductive tie" in error.message and "R90" in error.message


@pytest.mark.parametrize("valid_token", ["non-isolated", "isolated", "", True])
def test_declaration_on_other_part_or_unrecognised_target_waives_nothing(valid_token):
    other = _component(
        "U99",
        [("1", "VIN", "VIN"), ("2", "VOUT", "VOUT")],
        value="LDO",
        mpn="AMS1117",
        footprint="SOT-223",
        props={DECL_KEY: valid_token},
    )
    opto = _opto(cathode_net="GND", emitter_net="GND")
    model = _model(opto, other)
    findings = _rule_findings(model)

    assert sorted(f.severity for f in findings) == ["ERROR", "WARN"], valid_token
    error = next(f for f in findings if f.severity == "ERROR")
    warn = next(f for f in findings if f.severity == "WARN")
    assert "U18" in error.message and "share net 'GND'" in error.message
    assert "U99" in warn.message and "invalid target" in warn.message
    assert "not a recognised" in warn.message
    assert warn.target.component_ref == "U99"
    assert not any(f.severity == "INFO" for f in findings)


def test_declaration_on_unrecognised_opto_lookalike_is_invalid_target():
    lookalike = _opto(
        cathode_net="PGND",
        emitter_net="GND",
        names=("1", "2", "3", "4"),
        value="XPC8170",
        mpn="XPC8170",
        props={DECL_KEY: "non-isolated"},
    )
    tie = _tie("R90", first_net="PGND", second_net="GND", value="0R")
    findings = _rule_findings(_model(lookalike, tie))

    assert [f.severity for f in findings] == ["WARN"]
    assert "U18" in findings[0].message and "invalid target" in findings[0].message


def test_other_boardwise_properties_do_not_change_the_rule_verdict():
    props = {
        DECL_KEY: "non-isolated",
        "Boardwise.Source": "on",
        "Boardwise.Function": "LDO",
    }
    hits = _rule_findings(
        _model(_opto(cathode_net="GND", emitter_net="GND", props=props))
    )

    assert [f.severity for f in hits] == ["INFO"]
    assert "WAIVED" in hits[0].message
