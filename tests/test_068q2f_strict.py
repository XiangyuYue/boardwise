"""068Q2f: explicit strict nominal check for ordinary resistors.

The 015 ruling keeps 3x as the default resistor band.  ``strict_resistors`` is
only a per-run opt-in on ``ValueMpnMatch``, routed by ``engines.review`` and by
the real offline CLI ``review FILE.enet --strict-resistors --json PATH``.
Everything here is a minimal synthetic model/netlist -- no existing fixture,
project or holdout is read.
"""

from __future__ import annotations

import json

from boardwise import cli
from boardwise.core.model import Component, DesignModel, Pin
from boardwise.engines.review import run_review
from boardwise.rules.params import ValueMpnMatch

# 1000 / 470 = 2.1276...x -- the measured development-set shape.
DIFF_213 = ("1kΩ", "FRC0805J471 TS")
MATCH_470 = ("470Ω", "FRC0805J471 TS")
# Same 2.13x disagreement, but the bare EIA code carries no syntactic anchor.
UNANCHORED_213 = ("1kΩ", "XYZ471")
# Shunt: 0.0745 / 0.05 = 1.49x, still strictly below its own 1.5x band.
SHUNT_149 = ("0.05Ω", "WSL2512R0745FEA")
# Capacitor: 100nF against 10nF = 10x, still strictly below its own 25x band.
CAP_10 = ("100nF", "CC0603KRX7R9BB103")
THREE_X = ("3kΩ", "FRC0805J102 TS")           # 3000 / 1000 = 3.00x
JUST_BELOW_THREE = ("2.99kΩ", "FRC0805J102 TS")


def _model(**parts: tuple[str, str]) -> DesignModel:
    """One tiny synthetic board: every part is a two-pin resistor or capacitor."""
    model = DesignModel()
    for designator, (value, mpn) in parts.items():
        model.components[designator] = Component(
            uid=designator.lower(),
            designator=designator,
            value=value,
            mpn=mpn,
            pins=[Pin("1", "A", "N1"), Pin("2", "B", "N2")],
        )
    return model


def _outcome(rule: ValueMpnMatch, model: DesignModel, ref: str):
    rows = [o for o in rule.outcomes(model) if o.subject == ref]
    assert len(rows) == 1, rows
    return rows[0]


def _findings(rule: ValueMpnMatch, model: DesignModel) -> list:
    return [
        f for f in rule.check(model)
        if f.target is not None and f.target.component_ref == "R1"
    ]


def test_multiple_plausible_codes_are_not_a_unique_nominal_value():
    model = _model(R1=("100kΩ", "RC0603FR-074K7L"))
    assert _outcome(ValueMpnMatch(), model, "R1").state == "OK"
    strict = ValueMpnMatch(strict_resistors=True)
    row = _outcome(strict, model, "R1")
    assert row.state == "UNKNOWN" and row.missing_fact
    assert "4K7" in row.message and "74K7" in row.message
    assert strict.check(model) == []


def test_strict_rejects_non_review_routes_before_loading_anything():
    assert cli.main(["review", "finalize", "--strict-resistors"]) == 2
    assert cli.main(["review", "--live", "--strict-resistors"]) == 2


def test_213x_resistor_is_default_ok_and_only_explicit_strict_warns():
    model = _model(R1=DIFF_213)

    for rule in (ValueMpnMatch(), ValueMpnMatch(strict_resistors=False)):
        outcome = _outcome(rule, model, "R1")
        assert outcome.state == "OK"
        assert "2.13x" in outcome.message
        assert rule.check(model) == []

    rule = ValueMpnMatch(strict_resistors=True)
    outcome = _outcome(rule, model, "R1")
    assert outcome.state == "VIOLATION"
    assert "2.13x" in outcome.message
    assert "470" in outcome.message
    # This row is a strict nominal comparison, not a 3x-threshold hit.
    assert "at or above the 3x tolerance" not in outcome.message
    assert "below the 3x tolerance" not in outcome.message
    assert "R1 value '1kΩ'" in outcome.evidence
    assert "R1 mpn 'FRC0805J471 TS'" in outcome.evidence

    findings = rule.check(model)
    assert len(findings) == 1
    finding = findings[0]
    assert finding.rule_id == "param-value-mpn-match"
    assert finding.severity == "WARN"
    assert finding.target is not None
    assert finding.target.component_ref == "R1"
    assert finding.target.expected_before == "1kΩ"
    assert finding.target.suggested_after == ""
    assert "2.13x" in finding.message


def test_strict_leaves_matches_and_missing_mpn_alone():
    model = _model(R1=MATCH_470, R2=("470Ω", ""))
    for strict in (False, True):
        rule = ValueMpnMatch(strict_resistors=strict)
        assert _outcome(rule, model, "R1").state == "OK"
        missing = _outcome(rule, model, "R2")
        assert missing.state == "UNKNOWN"
        assert missing.missing_fact
        assert rule.check(model) == []


def test_strict_still_withholds_an_unanchored_reading_as_unknown():
    model = _model(R1=UNANCHORED_213)
    assert _outcome(ValueMpnMatch(strict_resistors=False), model, "R1").state == "OK"

    rule = ValueMpnMatch(strict_resistors=True)
    unknown = _outcome(rule, model, "R1")
    assert unknown.state == "UNKNOWN"
    assert "2.13x" in unknown.message
    assert "字符串解码无锚点，低置信" in unknown.message
    assert unknown.missing_fact
    assert rule.check(model) == [], "strict must not turn an unanchored reading into WARN"


def test_strict_does_not_tighten_shunt_or_capacitor_bands():
    model = _model(R1=SHUNT_149, C1=CAP_10)
    for strict in (False, True):
        rule = ValueMpnMatch(strict_resistors=strict)
        shunt = _outcome(rule, model, "R1")
        assert shunt.state == "OK"
        assert "1.49x" in shunt.message and "1.5x tolerance" in shunt.message
        cap = _outcome(rule, model, "C1")
        assert cap.state == "OK"
        assert "10.00x" in cap.message and "25x tolerance" in cap.message
        assert rule.check(model) == []


def test_default_3x_boundary_is_unchanged_and_strict_also_reports_at_3x():
    default = ValueMpnMatch(strict_resistors=False)
    assert _outcome(default, _model(R1=JUST_BELOW_THREE), "R1").state == "OK"
    at_three = _outcome(default, _model(R1=THREE_X), "R1")
    assert at_three.state == "VIOLATION"
    assert "3.00x" in at_three.message
    assert "at or above the 3x tolerance" in at_three.message

    strict = ValueMpnMatch(strict_resistors=True)
    assert _outcome(strict, _model(R1=JUST_BELOW_THREE), "R1").state == "VIOLATION"
    strict_three = _outcome(strict, _model(R1=THREE_X), "R1")
    assert strict_three.state == "VIOLATION"
    assert "3.00x" in strict_three.message


def _param_findings(findings: list) -> list:
    return [
        f for f in findings
        if f.rule_id == "param-value-mpn-match"
        and f.target is not None
        and f.target.component_ref == "R1"
    ]


def test_run_review_passes_strict_per_call_and_does_not_leak_to_default():
    model = _model(R1=DIFF_213)

    assert _param_findings(run_review(model)) == []
    assert _param_findings(run_review(model, strict_resistors=False)) == []

    strict = _param_findings(run_review(model, strict_resistors=True))
    assert len(strict) == 1
    finding = strict[0]
    assert finding.severity == "WARN"
    assert "2.13x" in finding.message
    assert finding.target is not None
    assert finding.target.component_ref == "R1"
    assert finding.target.expected_before == "1kΩ"
    assert "at or above the 3x tolerance" not in finding.message

    # A later default call and an explicit-False call must see the old 3x band.
    assert _param_findings(run_review(model)) == []
    assert _param_findings(run_review(model, strict_resistors=False)) == []
    # Repeating the opt-in is stable as well.
    assert len(_param_findings(run_review(model, strict_resistors=True))) == 1


def _write_enet(path) -> None:
    """The smallest offline-export shape: two synthetic resistors on two nets."""
    path.write_text(
        json.dumps(
            {
                "version": "2.0.0",
                "components": {
                    "r1uid": {
                        "props": {
                            "Designator": "R1",
                            "Value": "1kΩ",
                            "Manufacturer Part": "FRC0805J471 TS",
                        },
                        "pinInfoMap": {
                            "1": {"name": "1", "number": "1", "net": "N1"},
                            "2": {"name": "2", "number": "2", "net": "N2"},
                        },
                    },
                    "r2uid": {
                        "props": {
                            "Designator": "R2",
                            "Value": "470Ω",
                            "Manufacturer Part": "FRC0805J471 TS",
                        },
                        "pinInfoMap": {
                            "1": {"name": "1", "number": "1", "net": "N1"},
                            "2": {"name": "2", "number": "2", "net": "N2"},
                        },
                    },
                },
                "designRule": {},
                "differentialPair": {},
                "netClass": {},
                "equalLengthNetGroup": {},
            }
        ),
        encoding="utf-8",
    )


def _cli_param_findings(payload: dict) -> list:
    return [
        item for item in payload["findings"]
        if item["rule_id"] == "param-value-mpn-match"
    ]


def test_review_cli_file_route_only_warns_when_strict_is_passed(tmp_path):
    enet = tmp_path / "strict.enet"
    _write_enet(enet)

    default_json = tmp_path / "default.json"
    assert cli.main(
        ["review", str(enet), "--json", str(default_json)]
    ) == 0
    default_payload = json.loads(default_json.read_text(encoding="utf-8"))
    assert _cli_param_findings(default_payload) == []

    strict_json = tmp_path / "strict.json"
    assert cli.main(
        [
            "review", str(enet), "--strict-resistors",
            "--json", str(strict_json),
        ]
    ) == 0
    strict_payload = json.loads(strict_json.read_text(encoding="utf-8"))
    findings = _cli_param_findings(strict_payload)
    assert len(findings) == 1
    finding = findings[0]
    assert finding["severity"] == "WARN"
    assert "2.13x" in finding["message"]
    assert "at or above the 3x tolerance" not in finding["message"]
    assert "below the 3x tolerance" not in finding["message"]
    assert finding["target"]["component_ref"] == "R1"
    assert finding["target"]["expected_before"] == "1kΩ"
    assert finding["target"]["suggested_after"] == ""
    assert "R1 value '1kΩ'" in finding["evidence"]
    assert "R1 mpn 'FRC0805J471 TS'" in finding["evidence"]

    # The CLI choice belongs to that one run: the next default file review is
    # back on the 3x ruling and emits no resistor finding.
    after_json = tmp_path / "after.json"
    assert cli.main(
        ["review", str(enet), "--json", str(after_json)]
    ) == 0
    after_payload = json.loads(after_json.read_text(encoding="utf-8"))
    assert _cli_param_findings(after_payload) == []
