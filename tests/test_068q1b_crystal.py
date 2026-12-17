"""068Q1b: ``xtal-load-caps`` states its own per-crystal conclusion.

068Q1a measured the silent half of this rule: a normal ``X1`` produced no WARN,
which also meant the report could not say the rule had *looked* at ``X1`` at all.
This batch gives every candidate crystal one four-state row
(``Outcome.subject == designator``) while keeping the WARN it already produced
byte for byte on inputs the old rule could judge:

* an existing WARN keeps its message, evidence, level and ``target=None`` — a
  finding that suddenly grew a structured target would change what triage,
  mark and the repair flows see (068Q1a §4);
* a net the per-page merge welded, or whose membership a dropped placement
  truncated, is refused through ``unproven_outcome`` — a capacitor found by
  name on the page next door must never turn a cross-page crystal into OK;
* a crystal with no pins, no non-ground pin net, or a pin with no net is
  UNKNOWN, never a silent OK: "the reading did not carry the fact" is not "the
  board is fine";
* ground pins are skipped by **name** only (a 4-pad crystal's case pads live on
  GND and are not owed a load capacitor), and an OK row carries the crystal's
  own pin nets plus each grounded capacitor's real designator and pins.
"""

from __future__ import annotations

from boardwise.core.model import (
    TRUNCATED_BY_DESIGNATOR,
    WELDED_BY_NAME,
    Component,
    DesignModel,
    Net,
    Pin,
)
from boardwise.rules.connectivity import CrystalLoadCaps
from boardwise.rules.unproven import NET_MEMBERSHIP_RULES, UNPROVEN_BY_NAME


def _comp(designator: str, value: str = "", pins=()) -> Component:
    comp = Component(uid=designator.lower(), designator=designator, value=value)
    comp.pins = [Pin(str(number), str(number), net) for number, net in pins]
    return comp


def _model(components, nets, *, unproven=(), reasons=None) -> DesignModel:
    model = DesignModel()
    for comp in (
        components.values() if isinstance(components, dict) else components
    ):
        model.components[comp.designator] = comp
    model.nets = {name: Net(name, list(pins)) for name, pins in nets.items()}
    model.unproven_nets = {name: () for name in unproven}
    model.unproven_reasons = dict(reasons or {})
    return model


def _two_pad_crystal() -> Component:
    return _comp("X1", "12MHz", pins=[("1", "OSC_IN"), ("2", "OSC_OUT")])


def _caps(grounded: bool = True) -> list[Component]:
    far = "GND" if grounded else "SIG_OTHER"
    return [
        _comp("C1", "18pF", pins=[("1", "OSC_IN"), ("2", far)]),
        _comp("C2", "18pF", pins=[("1", "OSC_OUT"), ("2", far)]),
    ]


def _wired(grounded: bool = True) -> DesignModel:
    far = "GND" if grounded else "SIG_OTHER"
    return _model(
        [_two_pad_crystal(), *_caps(grounded)],
        {
            "OSC_IN": [("X1", "1"), ("C1", "1")],
            "OSC_OUT": [("X1", "2"), ("C2", "1")],
            far: [("C1", "2"), ("C2", "2")],
        },
    )


def _states(outcomes) -> set[str]:
    return {outcome.state for outcome in outcomes}


# ---------------------------------------------------------------- one row per crystal


def test_a_proven_crystal_with_two_grounded_caps_is_one_ok_row():
    rule = CrystalLoadCaps()
    outcomes = rule.outcomes(_wired())

    assert len(outcomes) == 1
    (row,) = outcomes
    assert row.state == "OK"
    assert row.subject == "X1"
    evidence = row.evidence
    # the crystal's own pin nets, then the capacitor's real designator + pins
    assert "X1 pin1 @ OSC_IN" in evidence
    assert "X1 pin2 @ OSC_OUT" in evidence
    assert "C1 pin1 @ OSC_IN" in evidence
    assert "C1 pin2 @ GND" in evidence
    assert "C2 pin1 @ OSC_OUT" in evidence
    assert "C2 pin2 @ GND" in evidence
    assert rule.check(_wired()) == []


def test_two_crystals_get_one_row_each_and_no_board_level_row():
    model = _model(
        [
            _two_pad_crystal(),
            _comp("X2", "8MHz", pins=[("1", "OSC2_IN"), ("2", "OSC2_OUT")]),
            *_caps(),
        ],
        {
            "OSC_IN": [("X1", "1"), ("C1", "1")],
            "OSC_OUT": [("X1", "2"), ("C2", "1")],
            "OSC2_IN": [("X2", "1")],
            "OSC2_OUT": [("X2", "2")],
            "GND": [("C1", "2"), ("C2", "2")],
        },
    )
    outcomes = CrystalLoadCaps().outcomes(model)

    assert [row.subject for row in outcomes] == ["X1", "X2"]
    assert [row.state for row in outcomes] == ["OK", "VIOLATION"]


def test_a_board_without_crystals_returns_no_rows_at_all():
    model = _model(
        [
            _comp("R1", "10k", pins=[("1", "A"), ("2", "GND")]),
            _comp("C1", "100nF", pins=[("1", "A"), ("2", "GND")]),
        ],
        {"A": [("R1", "1"), ("C1", "1")], "GND": [("R1", "2"), ("C1", "2")]},
    )
    rule = CrystalLoadCaps()

    assert rule.outcomes(model) == []
    assert rule.check(model) == []


def test_a_crystal_found_by_its_frequency_value_is_still_a_subject():
    """The old detection is kept: X/Y designator **or** a MHz/KHz value string."""
    model = _model(
        {"U9": _comp("U9", "8MHz", pins=[("1", "OSC_IN"), ("2", "OSC_OUT")])},
        {"OSC_IN": [("U9", "1")], "OSC_OUT": [("U9", "2")]},
    )
    outcomes = CrystalLoadCaps().outcomes(model)

    assert [(row.subject, row.state) for row in outcomes] == [("U9", "VIOLATION")]


# ------------------------------------------------------ the old WARN, byte for byte


def test_the_judgeable_warn_keeps_its_message_evidence_level_and_no_target():
    model = _model(
        [_two_pad_crystal()],
        {"OSC_IN": [("X1", "1")], "OSC_OUT": [("X1", "2")]},
    )
    findings = CrystalLoadCaps().check(model)

    assert len(findings) == 1
    (finding,) = findings
    assert finding.rule_id == "xtal-load-caps"
    assert finding.severity == "WARN"
    assert finding.level == "L1-connectivity"
    assert finding.target is None
    assert finding.message == (
        "X1: no grounded capacitor found on net(s) OSC_IN, OSC_OUT. Heuristic "
        "limits: crystals are detected by X/Y designator or a MHz/KHz value "
        "string; any C-prefixed part counts as a capacitor and its value is "
        "not checked."
    )
    assert finding.evidence == ["X1 pin1 @ OSC_IN", "X1 pin2 @ OSC_OUT"]


def test_extra_capacitor_evidence_does_not_change_the_warn():
    """A capacitor on one pin net says nothing about the other: same WARN."""
    model = _model(
        [
            _two_pad_crystal(),
            _comp("C1", "18pF", pins=[("1", "OSC_IN"), ("2", "GND")]),
        ],
        {
            "OSC_IN": [("X1", "1"), ("C1", "1")],
            "OSC_OUT": [("X1", "2")],
            "GND": [("C1", "2")],
        },
    )
    (finding,) = CrystalLoadCaps().check(model)

    assert "OSC_OUT" in finding.message
    assert "OSC_IN" not in finding.message
    assert finding.evidence == ["X1 pin1 @ OSC_IN", "X1 pin2 @ OSC_OUT"]


def test_a_proven_missing_net_still_warns_when_a_sibling_net_is_unproven():
    """A proven defect is not withheld because *another* net could not be read.

    063's single-net WARN must survive this conversion: the unproven net is the
    one the rule refuses to judge, and the proven one is the one it can still
    name.
    """
    model = _model(
        [
            _two_pad_crystal(),
            _comp("C1", "18pF", pins=[("1", "OSC_IN"), ("2", "GND")]),
        ],
        {
            "OSC_IN": [("X1", "1"), ("C1", "1")],
            "OSC_OUT": [("X1", "2")],
            "GND": [("C1", "2")],
        },
        unproven=("OSC_IN",),
    )
    (row,) = CrystalLoadCaps().outcomes(model)
    assert row.state == "VIOLATION"

    (finding,) = CrystalLoadCaps().check(model)
    assert finding.severity == "WARN"
    assert "OSC_OUT" in finding.message
    assert "OSC_IN" not in finding.message


def test_moving_only_the_load_caps_flips_the_verdict():
    """One net changed (the capacitor's far end leaves ground) flips OK→WARN."""
    good = CrystalLoadCaps().outcomes(_wired())
    bad = CrystalLoadCaps().outcomes(_wired(grounded=False))

    assert [row.state for row in good] == ["OK"]
    assert [row.state for row in bad] == ["VIOLATION"]


# ------------------------------------------- facts the reading does not carry


def test_a_crystal_with_no_pins_is_unknown_not_ok():
    model = _model({"X1": _comp("X1", "12MHz")}, {})
    outcomes = CrystalLoadCaps().outcomes(model)

    (row,) = outcomes
    assert row.state == "UNKNOWN"
    assert row.subject == "X1"
    assert row.missing_fact
    assert CrystalLoadCaps().check(model) == []


def test_a_crystal_with_no_non_ground_pin_net_is_unknown_not_ok():
    """Ground case pads do not need a load, but a ground-only part proves nothing."""
    model = _model(
        {"X1": _comp("X1", "12MHz", pins=[("1", "GND"), ("2", "GND")])},
        {"GND": [("X1", "1"), ("X1", "2")]},
    )
    outcomes = CrystalLoadCaps().outcomes(model)

    (row,) = outcomes
    assert row.state == "UNKNOWN"
    assert "NOT_APPLICABLE" not in _states(outcomes)


def test_a_pin_without_a_net_blocks_an_ok_row():
    """Resonator pin 2 is unconnected in the reading — never a silent pass."""
    model = _model(
        [
            _two_pad_crystal(),
            _comp("C1", "18pF", pins=[("1", "OSC_IN"), ("2", "GND")]),
        ],
        {
            "OSC_IN": [("X1", "1"), ("C1", "1")],
            "OSC_OUT": [("X1", "2")],
            "GND": [("C1", "2")],
        },
    )
    model.components["X1"].pins[1].net = None  # pin 2 lost its net
    outcomes = CrystalLoadCaps().outcomes(model)

    (row,) = outcomes
    assert row.state == "UNKNOWN"
    assert "2" in row.message


def test_ground_case_pins_are_skipped_not_owed_a_capacitor():
    """The 011a false positive: case pads on GND need no grounded capacitor."""
    model = _model(
        [
            _comp(
                "X1",
                "12MHz",
                pins=[
                    ("1", "OSC_IN"),
                    ("2", "GND"),
                    ("3", "OSC_OUT"),
                    ("4", "GND"),
                ],
            ),
            *_caps(),
        ],
        {
            "OSC_IN": [("X1", "1"), ("C1", "1")],
            "OSC_OUT": [("X1", "3"), ("C2", "1")],
            "GND": [("X1", "2"), ("X1", "4"), ("C1", "2"), ("C2", "2")],
        },
    )
    rule = CrystalLoadCaps()

    (row,) = rule.outcomes(model)
    assert row.state == "OK"
    assert rule.check(model) == []


# ------------------------------------------------------- the two unproven kinds


def test_one_welded_signal_net_forbids_an_ok_row():
    model = _wired()
    model.unproven_nets["OSC_OUT"] = ("aaaa1111", "bbbb2222")
    outcomes = CrystalLoadCaps().outcomes(model)

    (row,) = outcomes
    assert row.state == "UNKNOWN"
    assert row.subject == "X1"
    assert UNPROVEN_BY_NAME in row.missing_fact
    assert row.evidence == ["X1 pin1 @ OSC_IN", "X1 pin2 @ OSC_OUT"]
    assert CrystalLoadCaps().check(model) == []


def test_both_unproven_kinds_refuse_with_their_own_sentence():
    welded = _model(
        [
            _comp("X1", "12MHz", pins=[("1", "OSC_IN"), ("2", "OSC_OUT")]),
            _comp("C1", "18pF", pins=[("1", "OSC_OUT"), ("2", "GND")]),
        ],
        {
            "OSC_IN": [("X1", "1")],
            "OSC_OUT": [("X1", "2"), ("C1", "1")],
            "GND": [("C1", "2")],
        },
        unproven=("OSC_IN",),
    )
    truncated = _model(
        [
            _comp("X2", "8MHz", pins=[("1", "OSC2_IN"), ("2", "OSC2_OUT")]),
            _comp("C2", "18pF", pins=[("1", "OSC2_OUT"), ("2", "GND")]),
        ],
        {
            "OSC2_IN": [("X2", "1")],
            "OSC2_OUT": [("X2", "2"), ("C2", "1")],
            "GND": [("C2", "2")],
        },
        unproven=("OSC2_IN",),
        reasons={
            "OSC2_IN": (
                TRUNCATED_BY_DESIGNATOR,
                "C9 is placed twice; the model kept the first placement",
            )
        },
    )
    (welded_row,) = CrystalLoadCaps().outcomes(welded)
    (truncated_row,) = CrystalLoadCaps().outcomes(truncated)

    assert (welded_row.state, truncated_row.state) == ("UNKNOWN", "UNKNOWN")
    assert UNPROVEN_BY_NAME in welded_row.missing_fact
    assert "truncated by a duplicate designator" in truncated_row.missing_fact
    assert WELDED_BY_NAME not in truncated_row.missing_fact


def test_the_registry_lists_this_rule():
    assert "xtal-load-caps" in NET_MEMBERSHIP_RULES


def test_a_fully_welded_crystal_board_concludes_nothing_and_refuses():
    """The registry sweep's shape, asserted here as well as in test_checkup_cli."""
    model = _model(
        [_two_pad_crystal(), *_caps()],
        {
            "OSC_IN": [("X1", "1"), ("C1", "1")],
            "OSC_OUT": [("X1", "2"), ("C2", "1")],
            "GND": [("C1", "2"), ("C2", "2")],
        },
        unproven=("OSC_IN", "OSC_OUT", "GND"),
    )
    outcomes = CrystalLoadCaps().outcomes(model)

    assert not _states(outcomes) & {"OK", "VIOLATION"}
    assert any(UNPROVEN_BY_NAME in (row.missing_fact or "") for row in outcomes)


def test_one_unproven_net_does_not_hide_a_proven_missing_load():
    model = _wired(grounded=False)
    model.unproven_nets["OSC_OUT"] = ("a", "b")
    rule = CrystalLoadCaps()
    row, = rule.outcomes(model)
    warning, = rule.check(model)
    assert row.state == "VIOLATION" and warning.message == row.message
    assert "net(s) OSC_IN." in warning.message and "OSC_OUT" not in warning.message
