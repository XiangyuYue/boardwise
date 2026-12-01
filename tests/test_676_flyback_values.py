"""676-3: the flyback divider's own values, and the bus read-out.

The 110 fixture carries no ``Value`` on any part, and before 676-3 the flyback
grammar read none of them: ``values`` verbatim / all ``1k`` / all empty bound to
the same 29 roles and ``ok=True`` (630A-03, 631A-01, 630A-04, 631A-05). These
tests pin the three outcomes the values now have — nothing to judge, cannot
judge (a named failure), judged against a **declared** tolerance — and pin the
628A-02 read-out that names the bus candidates without claiming a winding
boundary the ``CircuitSpec`` does not record.

None of these tests asks the drawing to change: the roles, constraints and
obligations are asserted identical to the ones the same fixture bound before the
judgment was added (see ``test_the_roles_do_not_move``), because 676-3 adds
notes and failures, not geometry.
"""
from __future__ import annotations

import json

import pytest

import test_113_flyback_grammar as t113

from boardwise.core import designintent as di
from boardwise.engines.grammar import flyback


def _contract(*, vout: str = "12V", vref: str = "2.5V", tol: str | None = None):
    """An in-memory contract: the output rail, the reference, and maybe a tolerance.

    The reference is a ``decisions[]`` row on the error amplifier (``U4``), the
    same channel ``voltage_divider`` reads its tolerance through — a part's own
    ``Value`` is never the authority for the number it is judged against.
    """
    body: dict = {"intentVersion": di.INTENT_VERSION}
    body["requirements"] = {
        "rails": [
            {"net": "SEC_12V", "voltage": vout, "provenance": "user_stated"}
        ]
    }
    decisions = [
        {
            "subject": "U4",
            "decision": "shunt reference",
            "value": vref,
            "provenance": "user_stated",
        }
    ]
    if tol is not None:
        decisions.append(
            {
                "subject": "SEC_12V",
                "decision": "output tolerance",
                "value": tol,
                "provenance": "user_stated",
            }
        )
    body["decisions"] = decisions
    return di.IntentSource(
        document=di.DesignIntent.from_dict(body), path="<mem>"
    )


def _valued(mapping: dict[str, str]):
    """The 110 fixture with some parts' ``Value`` fields changed."""
    doc = json.loads(json.dumps(t113.flyback_circuit().to_jsonable()))
    for part in doc["parts"]:
        if part["id"] in mapping:
            part["value"] = mapping[part["id"]]
    return t113.CircuitSpec.from_dict(doc)


def _bind(circuit, intent=None):
    return flyback.FlybackGrammar(t113.library()).bind(
        circuit, t113.flyback_presentation(), intent=intent
    )


def _evidence(result, role: str) -> str:
    return next(item.evidence for item in result.bindings if item.role == role)


def _divider_evidence(result) -> str:
    """The first feedback-divider binding's evidence, or ``""`` when refused."""
    return next(
        (
            item.evidence
            for item in result.bindings
            if item.role == "feedback-divider"
        ),
        "",
    )


def _subjects(result) -> list[str]:
    return [item.subject for item in result.failures]


# ------------------------------------------------ no requirement, no verdict


def test_without_a_contract_the_values_are_not_judged():
    """The 110 fixture's 36 empty Values stay green when nothing promises a value.

    095's rule: a caller who never promised a contract is not lectured, and a
    board whose contract asks for no output voltage carries no requirement this
    grammar could fail it against.
    """
    result = _bind(t113.flyback_circuit())
    assert result.ok is True
    assert result.failures == ()
    assert "feedback ratio" not in _divider_evidence(result)
    assert len(result.bindings) == 29


def test_a_contract_that_prices_no_reference_names_what_is_missing():
    """A priced output with no reference is not silently computed at 1:1."""
    body = {
        "intentVersion": di.INTENT_VERSION,
        "requirements": {
            "rails": [{"net": "SEC_12V", "voltage": "12V", "provenance": "user_stated"}]
        },
    }
    intent = di.IntentSource(
        document=di.DesignIntent.from_dict(body), path="<mem>"
    )
    result = _bind(t113.flyback_circuit(), intent)
    assert result.ok is True
    note = _divider_evidence(result)
    assert "feedback ratio unjudged" in note
    assert "the contract records no decision for 'U4'" in note


# --------------------------------------------- three values, three outcomes


def test_the_three_value_variants_are_distinguishable():
    """676-3's own acceptance: empty, 1k/1k and a real pair no longer collide."""
    contract = _contract()
    variants = {
        "empty": {},
        "all-1k": {part.id: "1k" for part in t113.flyback_circuit().parts},
        "priced": {"R7": "100k", "R8": "10k"},
    }
    outcomes = {}
    for label, mapping in variants.items():
        result = _bind(_valued(mapping), contract)
        outcomes[label] = (
            result.ok,
            tuple(_subjects(result)),
            _divider_evidence(result).split("role=feedback-divider")[-1],
        )
    assert len(set(outcomes.values())) == 3, outcomes
    assert outcomes["empty"][0] is False
    assert outcomes["all-1k"][0] is True
    assert "V_calc=V_ref × (1 + R_upper/R_lower)=5 V" in outcomes["all-1k"][2]
    assert "V_calc=V_ref × (1 + R_upper/R_lower)=27.5 V" in outcomes["priced"][2]


def test_empty_values_are_a_named_failure_quoting_the_field():
    """631A-05: a ratio this build could not compute is not a ratio that passed."""
    result = _bind(t113.flyback_circuit(), _contract())
    assert result.ok is False
    assert sorted(_subjects(result)) == ["R7", "R8"]
    failure = next(item for item in result.failures if item.subject == "R7")
    assert failure.category == "facts-missing"
    assert "an empty Value" in failure.detail
    assert "R7" in failure.detail
    assert "12 V at 'SEC_12V'" in failure.detail
    assert "2.5 V at U4" in failure.detail
    assert "Value" in failure.action


def test_an_unreadable_value_is_a_named_failure_quoting_the_text():
    result = _bind(_valued({"R7": "banana", "R8": "10k"}), _contract())
    assert result.ok is False
    assert _subjects(result) == ["R7"]
    failure = result.failures[0]
    assert failure.category == "facts-missing"
    assert "Value 'banana'" in failure.detail
    assert "cannot be checked" in failure.detail


# --------------------------------------------------- the declared tolerance


def test_no_declared_tolerance_reports_the_numbers_and_does_not_judge():
    """岳 676-3 (1): a threshold nobody stated is not this build's to invent."""
    result = _bind(_valued({"R7": "100k", "R8": "10k"}), _contract())
    assert result.ok is True
    assert result.failures == ()
    note = _divider_evidence(result)
    assert "feedback ratio computed, not judged" in note
    assert "V_calc=V_ref × (1 + R_upper/R_lower)=27.5 V" in note
    assert "err=15.5 V (129.167%)" in note
    assert "no declared tolerance, so not judged" in note


def test_a_declared_tolerance_outside_the_ratio_is_a_circuit_failure():
    result = _bind(
        _valued({"R7": "100k", "R8": "10k"}), _contract(tol="±1%")
    )
    assert result.ok is False
    failure = result.failures[0]
    assert failure.category == "circuit-invalid"
    assert failure.subject == "R7"
    assert "decisions[SEC_12V].value='±1%'" in failure.detail
    assert "outside it" in failure.detail
    assert "err=15.5 V (129.167%)" in failure.detail
    assert "within ±0.12 V of 12 V" in failure.action


def test_a_declared_tolerance_inside_the_ratio_passes_with_the_numbers():
    result = _bind(_valued({"R7": "38k", "R8": "10k"}), _contract(tol="±5%"))
    assert result.ok is True
    assert result.failures == ()
    note = _divider_evidence(result)
    assert "feedback ratio within the declared tolerance" in note
    assert "V_calc=V_ref × (1 + R_upper/R_lower)=12 V" in note
    assert "err=0 V" in note


# --------------------------------------------------------- the bus read-out


def test_the_bus_read_out_names_the_candidates_and_judges_no_ownership():
    """628A-02 / 628A-03: the set is named; the winding boundary is not claimed."""
    note = _evidence(_bind(t113.flyback_circuit()), "bus")
    assert "bus attribution read-out (628A-02/628A-03), not a verdict" in note
    assert "T1 touches the power-class net(s) HVDC" in note
    assert "the bus role went to 'HVDC'" in note
    assert "not judged" in note and "only the set is named" in note
    assert "records no winding boundary" in note


def test_a_power_class_auxiliary_rail_is_named_as_the_bus_winner_not_owned():
    """The 628A-02 shape: make the auxiliary rail power-class and id-first.

    ``A15`` sorts before ``HVDC``, so the build's own id order hands it the bus
    role. The read-out says exactly that and names ``HVDC`` as the net left
    without a bound role — it does **not** claim ``A15`` is the auxiliary
    winding, because no input records that.
    """
    doc = json.loads(json.dumps(t113.flyback_circuit().to_jsonable()))
    for net in doc["nets"]:
        if net["id"] == "AUX":
            net["id"] = "A15"
            net["class"] = "power"
    circuit = t113.CircuitSpec.from_dict(doc)
    result = _bind(circuit)
    note = _evidence(result, "bus")
    assert "the bus role went to 'A15'" in note
    assert "HVDC" in note
    assert "carries no bound role in this reading" in note
    assert "not judged" in note
    assert "auxiliary winding" not in note.split("carries no bound role")[0]


# ------------------------------------------- the drawing does not move


def test_the_roles_do_not_move():
    """Roles, constraints and obligations are what geometry is made of.

    676-3 reads values and writes notes/failures; the same fixture with and
    without a contract must bind the same 29 roles in the same order and state
    the same relations — otherwise "no drawing change" would be a claim.
    """
    plain = _bind(t113.flyback_circuit())
    judged = _bind(_valued({"R7": "38k", "R8": "10k"}), _contract(tol="±5%"))
    roles = [(item.role, item.part_id) for item in plain.bindings]
    assert roles == [(item.role, item.part_id) for item in judged.bindings]
    assert roles == [
        ("transformer", "T1"),
        ("switch", "Q1"),
        ("sense", "R5"),
        ("clamp-D", "D1"),
        ("clamp-R", "R15"),
        ("clamp-R", "R3"),
        ("clamp-C", "C5"),
        ("sec-D", "D3"),
        ("output-caps", "C11"),
        ("output-caps", "C13"),
        ("output-caps", "CN_OUT"),
        ("feedback-divider", "R7"),
        ("feedback-divider", "R8"),
        ("error-amp", "U4"),
        ("opto", "U5"),
        ("compensation", "C10"),
        ("aux-D", "D2"),
        ("aux-C", "C7"),
        ("bus", "HVDC"),
        ("switch-node", "SW"),
        ("secondary-node", "SEC_SW"),
        ("src", "SRC"),
        ("pgnd", "PGND"),
        ("aux", "AUX"),
        ("vcc", "VCC"),
        ("vout", "SEC_12V"),
        ("sec-gnd", "SEC_GND"),
        ("fb-sense", "FB_SENSE"),
        ("clamp", "CLAMP"),
    ]
    relations = [
        (item.kind, item.subject, item.object) for item in plain.constraints
    ]
    assert relations == [
        (item.kind, item.subject, item.object) for item in judged.constraints
    ]
    obligations = [(item.kind, item.nets) for item in plain.obligations]
    assert obligations == [
        (item.kind, item.nets) for item in judged.obligations
    ]


def test_a_mismatch_never_passes_without_a_declared_number():
    """The guard the 676-1 precedent asks for: no invented default 1:1 or 1%."""
    mismatched = _bind(_valued({"R7": "1k", "R8": "1k"}), _contract())
    assert mismatched.ok is True  # 5 V against 12 V, but no tolerance stated
    note = _divider_evidence(mismatched)
    assert "V_calc=V_ref × (1 + R_upper/R_lower)=5 V" in note
    assert "not judged" in note


# --------------------------------- the read-out once the windings are declared


def test_a_declaration_makes_the_read_out_name_the_declared_pair():
    """628A-02: with a declaration, "no winding boundary" is no longer true.

    The undeclared read-out above is not superseded — a transformer that states
    nothing keeps exactly that note. What changes is the declared case: the note
    names the declaration that gave the bus, and it may not keep claiming the
    CircuitSpec records no winding boundary, nor explain the same choice a
    second time by net-id order.
    """
    doc = json.loads(json.dumps(t113.flyback_circuit().to_jsonable()))
    doc.pop("draft", None)  # derived; the fixture's normal form states `false`
    doc["windings"] = [
        {"ends": ["T1.P1", "T1.P2"], "provenance": "engineer_confirmed"},
        {"ends": ["T1.S1", "T1.S2"], "provenance": "engineer_confirmed"},
        {"ends": ["T1.A1", "T1.A2"], "provenance": "engineer_confirmed"},
    ]
    result = _bind(t113.CircuitSpec.from_dict(doc))
    assert result.ok is True
    note = _evidence(result, "bus")
    assert "the bus role went to 'HVDC'" in note
    assert "declared winding windings[0]" in note
    assert "not an id order" in note
    assert "records no winding boundary" not in note
    assert "by net-id order" not in note
    # AUX is the aux winding's hot end and has no bound role in this reading:
    # the note names the declaration that owns it instead of calling it unowned.
    assert "end of the declared winding" in note
