"""628A-02: the optional winding declaration and the three reads that use it.

``CircuitSpec`` models a transformer as one multi-net part, so nothing in it says
which two pins are one winding. 628A-02's P5 showed what that costs: an auxiliary
rail named ``A15`` sorts before ``HVDC`` and takes the **bus** role, and the aux
chain disappears — the same circuit with the auxiliary rail named ``VCC`` reads
correctly. This batch states the missing fact as an optional, explicit
``windings`` list (ends + taps) and makes the flyback grammar's three winding
reads (bus, secondary cold end, aux) take the declaration **instead of** the
heuristic whenever a transformer is declared — never a mix of the two.

What is pinned here:

* the schema — what a declaration may say, what it must refuse, what it does
  **not** refuse (a pin the spec never wires is not a parser error), and that a
  spec without the key is byte-for-byte the spec it was (digest pinned);
* P5/P5b: the same declaration on both names gives the same shape, and the
  undeclared P5 still takes ``A15`` as the bus — the old path is unchanged;
* the real board (``blocklib/specs/flyback_uc3845``, T1.1/T1.3 + T1.4/T1.6):
  stating the two windings changes no binding, constraint, obligation or verdict;
* the negatives that make the declaration load-bearing: a partial declaration
  must **not** fall back to the old sec_gnd or aux search, and a secondary
  declaration whose hot end is not the rectifier's node must not produce the
  reading the old ``tx_nets`` test would.

No drawing is asserted: this batch has no page candidate (628A-02-draw owns the
geometry and the visual gate).
"""
from __future__ import annotations

import json
import pathlib

import pytest

import test_113_flyback_grammar as t113

from boardwise.core.circuitspec import CircuitSpec, CircuitSpecError
from boardwise.engines.grammar import flyback

SPECS = pathlib.Path(t113.__file__).resolve().parents[1] / "blocklib" / "specs"

PROV = "engineer_confirmed"

#: The 110 fixture's normal-form digest **without** a winding declaration. Pinned
#: so "an old document is unchanged" is a measurement rather than a promise: an
#: unconditional `windings: []` in the writer moves it.
BASE_110_SHA = "3263c46a29d0ba0dc1bdee06b86fc5d8c0a2cbca6691c25893ddc9b3f9ca2e26"

#: The declaration for the 110 fixture's transformer. The real board's winding
#: split: Np = 1-3, Ns = 4-6 (the part's own note), aux = A1-A2.
W110 = [
    {"ends": ["T1.P1", "T1.P2"], "provenance": PROV},
    {"ends": ["T1.S1", "T1.S2"], "provenance": PROV},
    {"ends": ["T1.A1", "T1.A2"], "provenance": PROV},
]


def _doc(circuit: CircuitSpec) -> dict:
    return json.loads(json.dumps(circuit.to_jsonable()))


def _with_windings(payload: dict, windings: list[dict]) -> dict:
    payload = json.loads(json.dumps(payload))
    payload["windings"] = windings
    # `draft` is derived, and the fixture's normal form states `false`: a
    # declaration that is `ai_asserted` or has no basis makes the spec a draft,
    # so the stated flag has to be re-derived rather than carried over.
    payload.pop("draft", None)
    return payload


def _roles(result) -> list[tuple[str, str]]:
    return [(item.role, item.part_id) for item in result.bindings]


def _role_names(result) -> list[str]:
    return [item.role for item in result.bindings]


def _nets_of(result, role: str) -> list[str]:
    return [item.part_id for item in result.bindings if item.role == role]


def _obligation_shape(result) -> list[tuple[str, list[str]]]:
    """Obligations with the auxiliary rail's two names normalised to one token.

    P5 and P5b differ in exactly that string; comparing the shape is the point.
    """
    return [
        (item.kind, ["<auxrail>" if net in ("A15", "VCC") else net for net in item.nets])
        for item in result.obligations
    ]


def _bus_note(result) -> str:
    return next(item.evidence for item in result.bindings if item.role == "bus")


def _bind(circuit: CircuitSpec, presentation=None):
    return flyback.FlybackGrammar(t113.library()).bind(
        circuit, presentation if presentation is not None else t113.flyback_presentation()
    )


# --------------------------------------------------------------- the P5 shape


def _p5_doc(aux_name: str) -> dict:
    """628A-02's P5/P5b: an aux winding whose rail is power-class.

    ``A15`` sorts before ``HVDC``; ``VCC`` sorts after. Otherwise the two docs
    are the same circuit, which is the point of the pair.
    """
    return {
        "kind": "boardwise-circuit-spec",
        "specVersion": 1,
        "parts": [
            {"id": part, "symbolRef": symbol, "provenance": PROV}
            for part, symbol in [
                ("T1", "T_3W"), ("Q1", "Q_NMOS"), ("R5", "R"),
                ("D3", "D"), ("C11", "C"), ("R7", "R"), ("R8", "R"),
                ("R9", "R"), ("U4", "U_TL431"), ("U5", "U_OPTO"),
                ("D7", "D"), ("C7", "C"),
            ]
        ],
        "nets": [
            {"id": "HVDC", "class": "power", "members": ["T1.P1"], "provenance": PROV},
            {"id": "SW", "class": "signal",
             "members": ["Q1.2", "T1.P2"], "provenance": PROV},
            {"id": "SRC", "class": "signal",
             "members": ["Q1.1", "R5.1"], "provenance": PROV},
            {"id": "GATE", "class": "signal", "members": ["Q1.3"], "provenance": PROV},
            {"id": "PGND", "class": "gnd",
             "members": ["R5.2", "U5.3", "C7.2"], "provenance": PROV},
            {"id": "SEC_SW", "class": "signal",
             "members": ["T1.S1", "D3.1"], "provenance": PROV},
            {"id": "VOUT", "class": "power",
             "members": ["D3.2", "C11.1", "R7.1", "R9.1"], "provenance": PROV},
            {"id": "SEC_GND", "class": "gnd",
             "members": ["T1.S2", "C11.2", "R8.2", "U4.A"], "provenance": PROV},
            {"id": "FB_SENSE", "class": "signal",
             "members": ["R7.2", "R8.1", "U4.REF"], "provenance": PROV},
            {"id": "LED_K", "class": "signal",
             "members": ["U4.K", "U5.2"], "provenance": PROV},
            {"id": "LED_A", "class": "signal",
             "members": ["R9.2", "U5.1"], "provenance": PROV},
            {"id": "COMP", "class": "signal", "members": ["U5.4"], "provenance": PROV},
            {"id": aux_name, "class": "power",
             "members": ["T1.A1", "D7.2", "C7.1"], "provenance": PROV},
            {"id": "AUXSW", "class": "signal",
             "members": ["T1.A2", "D7.1"], "provenance": PROV},
        ],
    }


P5_WINDINGS = [
    {"ends": ["T1.P1", "T1.P2"], "provenance": PROV},
    {"ends": ["T1.S1", "T1.S2"], "provenance": PROV},
    {"ends": ["T1.A1", "T1.A2"], "provenance": PROV},
]


def _p5(aux_name: str, windings: list[dict] | None) -> CircuitSpec:
    doc = _p5_doc(aux_name)
    if windings is not None:
        doc["windings"] = json.loads(json.dumps(windings))
    return CircuitSpec.from_dict(doc)


# =========================================================== A. the schema


def test_a_declaration_round_trips_and_reaches_the_normal_form():
    """ends + taps + both provenance channels survive JSON and the digest."""
    doc = _with_windings(
        _doc(t113.flyback_circuit()),
        [{
            "ends": ["T1.P1", "T1.P2"],
            "taps": ["T1.CT"],
            "provenance": "engineer_confirmed",
            "memberProvenance": {"T1.CT": "ai_asserted"},
        }],
    )
    spec = CircuitSpec.from_dict(doc)
    assert len(spec.windings) == 1
    winding = spec.windings[0]
    assert winding.ends == ["T1.P1", "T1.P2"]
    assert winding.taps == ["T1.CT"]
    assert winding.part == "T1"
    assert winding.provenance == "engineer_confirmed"
    assert winding.member_provenance == {"T1.CT": "ai_asserted"}

    again = CircuitSpec.from_dict(spec.to_jsonable())
    assert again.to_jsonable() == spec.to_jsonable()
    assert again.sha256() == spec.sha256()
    assert spec.to_jsonable()["specVersion"] == 1


def test_the_declaration_is_a_circuit_fact_so_it_moves_the_digest():
    circuit = t113.flyback_circuit()
    declared = CircuitSpec.from_dict(_with_windings(_doc(circuit), W110))
    assert declared.sha256() != circuit.sha256()


def test_without_the_key_an_old_document_is_byte_identical():
    """The compatibility half of the contract, measured on the 110 fixture."""
    circuit = t113.flyback_circuit()
    assert circuit.sha256() == BASE_110_SHA
    assert "windings" not in circuit.to_jsonable()
    # ...and a document that *says* `windings: []` normalises back to the same
    # absence: the empty list is not a fact, so it may not change the hash.
    empty = CircuitSpec.from_dict(_with_windings(_doc(circuit), []))
    assert empty.windings == []
    assert empty.to_jsonable() == circuit.to_jsonable()
    assert empty.sha256() == BASE_110_SHA


def test_a_partially_declared_transformer_is_accepted():
    """One winding is a fact about one winding — it is not a half-valid document."""
    doc = _with_windings(
        _doc(t113.flyback_circuit()),
        [{"ends": ["T1.P1", "T1.P2"], "provenance": PROV}],
    )
    spec = CircuitSpec.from_dict(doc)
    assert [w.ends for w in spec.windings] == [["T1.P1", "T1.P2"]]


def test_taps_may_be_absent_empty_or_many_and_round_trip():
    base = _doc(t113.flyback_circuit())
    absent = CircuitSpec.from_dict(_with_windings(
        base, [{"ends": ["T1.P1", "T1.P2"], "provenance": PROV}]))
    empty = CircuitSpec.from_dict(_with_windings(
        base, [{"ends": ["T1.P1", "T1.P2"], "taps": [], "provenance": PROV}]))
    many = CircuitSpec.from_dict(_with_windings(
        base, [{"ends": ["T1.P1", "T1.P2"], "taps": ["T1.CT", "T1.CT2"],
                "provenance": PROV}]))
    assert absent.to_jsonable() == empty.to_jsonable()
    assert "taps" not in absent.to_jsonable()["windings"][0]
    assert many.windings[0].taps == ["T1.CT", "T1.CT2"]
    assert many.to_jsonable()["windings"][0]["taps"] == ["T1.CT", "T1.CT2"]


def test_a_shared_pin_between_windings_is_allowed():
    """A centre tap / a common end is wired to two windings by definition."""
    doc = _with_windings(_doc(t113.flyback_circuit()), [
        {"ends": ["T1.P1", "T1.P2"], "provenance": PROV},
        {"ends": ["T1.P2", "T1.S1"], "provenance": PROV},
    ])
    assert len(CircuitSpec.from_dict(doc).windings) == 2


def test_the_dataclass_keeps_its_six_positional_fields():
    """The public contract as well as this tree: old positional calls still mean
    what they meant, so `windings` had to be declared last."""
    circuit = CircuitSpec([], [], [], [], {}, 1)
    assert circuit.spec_version == 1
    assert circuit.windings == []
    assert circuit.operating_conditions == {}


def test_a_declaration_adds_no_member_and_joins_no_net():
    """Windings answer "whose pin", never "what is connected to what"."""
    before = t113.flyback_circuit()
    doc = _with_windings(_doc(before), [
        {"ends": ["T1.P1", "T1.CT"], "provenance": PROV},
    ])
    after = CircuitSpec.from_dict(doc)
    assert [n.members for n in after.nets] == [n.members for n in before.nets]
    assert after.net_of_pin("T1.CT") is None
    assert after.net_ids() == before.net_ids()


def test_a_rail_shared_by_two_declarations_names_no_single_winding():
    """A shared end is legal, so a net can belong to more than one declaration.

    Then the read-out must name the *set*: taking the last declaration for the
    net would point at a winding the declaration never singled out.
    """
    shared = P5_WINDINGS + [{"ends": ["T1.A1", "T1.S1"], "provenance": PROV}]
    note = _bus_note(_bind(_p5("A15", shared)))
    assert "the bus role went to 'HVDC'" in note
    assert "declared winding windings[0]" in note
    assert "more than one declared winding" in note
    assert "windings[2], windings[3]" in note
    assert "is an end of the declared winding windings[2] and carries" not in note


def test_a_tap_is_a_winding_node_for_the_aux_read():
    """A tap is not decoration: the aux rectifier may hang off one.

    ``T1.A2`` (the aux hot node) is declared as a **tap** and the spare end
    ``T1.A9`` is never wired — both legal — and the aux chain still binds. The
    same declaration with no taps binds nothing, which is the negative control.
    """
    with_tap = P5_WINDINGS[:2] + [
        {"ends": ["T1.A1", "T1.A9"], "taps": ["T1.A2"], "provenance": PROV},
    ]
    result = _bind(_p5("A15", with_tap))
    assert result.ok is True
    assert _nets_of(result, "bus") == ["HVDC"]
    assert _nets_of(result, "aux-D") == ["D7"]
    assert _nets_of(result, "aux-C") == ["C7"]
    assert _nets_of(result, "aux") == ["AUXSW"]
    assert _nets_of(result, "vcc") == ["A15"]

    without_tap = P5_WINDINGS[:2] + [
        {"ends": ["T1.A1", "T1.A9"], "provenance": PROV},
    ]
    plain = _bind(_p5("A15", without_tap))
    assert _nets_of(plain, "aux-D") == []
    assert _nets_of(plain, "vcc") == []


def test_an_ai_asserted_winding_makes_the_spec_a_draft():
    spec = CircuitSpec.from_dict(_with_windings(
        _doc(t113.flyback_circuit()),
        [{"ends": ["T1.P1", "T1.P2"], "provenance": "ai_asserted"}],
    ))
    assert spec.draft is True
    assert any("windings[0]" in line for line in spec.draft_reasons)


def test_a_member_provenance_on_a_winding_makes_the_spec_a_draft():
    spec = CircuitSpec.from_dict(_with_windings(
        _doc(t113.flyback_circuit()),
        [{"ends": ["T1.P1", "T1.P2"], "provenance": PROV,
          "memberProvenance": {"T1.P2": "ai_asserted"}}],
    ))
    assert spec.draft is True
    assert any("windings[0]" in line for line in spec.draft_reasons)


def test_a_declaration_with_no_basis_stays_a_draft():
    """Unstated is not confirmed — the 052 sec.4 rule, unchanged."""
    spec = CircuitSpec.from_dict(_with_windings(
        _doc(t113.flyback_circuit()),
        [{"ends": ["T1.P1", "T1.P2"]}],
    ))
    assert spec.draft is True


# ------------------------------------------------------------- refusals


@pytest.mark.parametrize(
    ("windings", "needle"),
    [
        ([{"ends": ["T1.P1"], "provenance": PROV}], "two"),
        ([{"ends": ["T1.P1", "T1.P2", "T1.S1"], "provenance": PROV}], "two"),
        ([{"ends": ["T1.P1", "T1.P1"], "provenance": PROV}], "distinct"),
        ([{"ends": ["T1.P1", "Q1.2"], "provenance": PROV}], "part"),
        ([{"ends": ["Z9.P1", "Z9.P2"], "provenance": PROV}], "Z9"),
        ([{"ends": ["T1.P1", "T1.P2"], "taps": ["T1.P2"], "provenance": PROV}],
         "both"),
        ([{"ends": ["T1.P1", "T1.P2"], "taps": ["T1.CT", "T1.CT"], "provenance": PROV}],
         "twice"),
        ([{"ends": ["T1.P1", "T1.P2"], "provenance": PROV,
           "memberProvenance": {"T1.S1": "ai_asserted"}}], "not an end or a tap"),
        ([{"ends": ["T1.P1", "T1.P2"], "provenance": "guessed"}], "guessed"),
        ([{"ends": ["T1.P1", "T1.P2"], "part": "T1", "provenance": PROV}], "part"),
    ],
)
def test_an_impossible_declaration_is_refused(windings, needle):
    with pytest.raises(CircuitSpecError) as caught:
        CircuitSpec.from_dict(_with_windings(_doc(t113.flyback_circuit()), windings))
    assert needle in str(caught.value)


def test_a_winding_declared_twice_is_refused():
    """Same part, same unordered ends: two rows for one winding is a contradiction."""
    with pytest.raises(CircuitSpecError) as caught:
        CircuitSpec.from_dict(_with_windings(_doc(t113.flyback_circuit()), [
            {"ends": ["T1.P1", "T1.P2"], "provenance": PROV},
            {"ends": ["T1.P2", "T1.P1"], "provenance": PROV},
        ]))
    assert "already declared" in str(caught.value)


def test_a_winding_pin_that_is_also_nc_is_refused():
    """A pin cannot be one end of a winding and deliberately unconnected."""
    doc = _with_windings(_doc(t113.flyback_circuit()), [
        {"ends": ["T1.P1", "T1.CT"], "provenance": PROV},
    ])
    doc["nc"] = ["T1.CT"]
    with pytest.raises(CircuitSpecError) as caught:
        CircuitSpec.from_dict(doc)
    assert "T1.CT" in str(caught.value)


# ================================================== B. P5 / P5b, the two names


def test_p5_and_p5b_declared_read_the_same_obligation_shape():
    """Only the auxiliary rail's name differs; the structure must not."""
    a15 = _bind(_p5("A15", P5_WINDINGS))
    vcc = _bind(_p5("VCC", P5_WINDINGS))

    assert a15.ok is True and vcc.ok is True
    # The roles themselves are the shape; the vcc binding's subject *is* the rail
    # name, which is the one thing the pair is meant to differ in.
    assert _role_names(a15) == _role_names(vcc)
    assert _nets_of(a15, "bus") == ["HVDC"]
    assert _nets_of(a15, "aux-D") == ["D7"]
    assert _nets_of(a15, "aux-C") == ["C7"]
    assert _nets_of(a15, "aux") == ["AUXSW"]
    assert _nets_of(a15, "vcc") == ["A15"]
    assert _nets_of(vcc, "vcc") == ["VCC"]
    assert _obligation_shape(a15) == _obligation_shape(vcc)
    assert [item.kind for item in a15.constraints] == [
        item.kind for item in vcc.constraints
    ]


def test_p5_undeclared_still_takes_the_id_order_bus():
    """The old path, unchanged: nothing declared, so the read-out is the old one."""
    result = _bind(_p5("A15", None))
    assert result.ok is True
    assert _nets_of(result, "bus") == ["A15"]
    for role in ("aux-D", "aux-C", "aux", "vcc"):
        assert role not in [item.role for item in result.bindings]
    note = _bus_note(result)
    assert "records no winding boundary" in note
    assert "by net-id order" in note


def test_declaring_the_winding_repairs_what_the_name_broke():
    """The declared P5 must equal the *undeclared* P5b — the shape that works."""
    declared = _bind(_p5("A15", P5_WINDINGS))
    undeclared = _bind(_p5("VCC", None))
    assert _role_names(declared) == _role_names(undeclared)
    assert [(c.kind, c.subject, c.object) for c in declared.constraints] == [
        (c.kind, c.subject, c.object) for c in undeclared.constraints
    ]
    assert _obligation_shape(declared) == _obligation_shape(undeclared)


# ================================================== C. the real board, equal


def test_the_real_board_declared_binds_exactly_what_it_bound_undeclared():
    """T1.1/T1.3 + T1.4/T1.6 is the real board's two windings (the part's note).

    Declaring a fact the board already satisfied must change nothing: no role, no
    relation, no obligation, and not the verdict.
    """
    undeclared = CircuitSpec.load(SPECS / "flyback_uc3845.circuit.json")
    doc = _doc(undeclared)
    doc["windings"] = [
        {"ends": ["T1.1", "T1.3"], "provenance": PROV, "taps": ["T1.2"]},
        {"ends": ["T1.4", "T1.6"], "provenance": PROV, "taps": ["T1.5"]},
    ]
    declared = CircuitSpec.from_dict(doc)
    presentation = t113.flyback_presentation()

    plain = _bind(undeclared, presentation)
    stated = _bind(declared, presentation)

    assert stated.ok == plain.ok is True
    assert _roles(stated) == _roles(plain)
    assert [(c.kind, c.subject, c.object) for c in stated.constraints] == [
        (c.kind, c.subject, c.object) for c in plain.constraints
    ]
    assert [(o.kind, o.nets) for o in stated.obligations] == [
        (o.kind, o.nets) for o in plain.obligations
    ]
    assert _bus_note(stated).split("bus attribution read-out")[0] == \
        _bus_note(plain).split("bus attribution read-out")[0]


# ============================================ D. partial declarations, negative


def test_primary_only_does_not_fall_back_to_the_old_secondary_search():
    """Insufficient declaration yields no reading — not half a guessed one."""
    result = _bind(_p5("A15", P5_WINDINGS[:1]))
    assert result.ok is False
    assert result.bindings == ()
    assert result.failures
    assert "T1" in " ".join(item.subject + item.detail for item in result.failures)


def test_primary_and_secondary_without_aux_does_not_guess_the_third_winding():
    """The aux search is not allowed to run when the aux winding is not stated."""
    result = _bind(_p5("A15", P5_WINDINGS[:2]))
    roles = [item.role for item in result.bindings]
    assert result.ok is True
    assert _nets_of(result, "bus") == ["HVDC"]
    assert _nets_of(result, "sec-D") == ["D3"]
    assert _nets_of(result, "vout") == ["VOUT"]
    for role in ("aux-D", "aux-C", "aux", "vcc"):
        assert role not in roles
    assert "D7" not in [item.part_id for item in result.bindings]
    assert all("A15" not in item.nets for item in result.obligations)


def test_the_secondary_reading_requires_the_declared_hot_end():
    """Cold end is declared but points at the wrong hot: no fallback to tx_nets.

    The real board's secondary is T1.4 (SEC_SW) / T1.6 (SEC_GND). Declaring
    ``T1.6/T1.3`` pairs the cold end with the switch node, so the rectifier that
    the old ``tx_nets`` test would have found (D3, on T1.4) is **not** the other
    end of the declared winding — and no reading may be produced from it.
    """
    doc = _doc(CircuitSpec.load(SPECS / "flyback_uc3845.circuit.json"))
    doc["windings"] = [
        {"ends": ["T1.1", "T1.3"], "provenance": PROV},
        {"ends": ["T1.6", "T1.3"], "provenance": PROV},
    ]
    result = _bind(CircuitSpec.from_dict(doc), t113.flyback_presentation())
    assert result.ok is False
    assert result.bindings == ()
    assert "sec-D" not in [item.role for item in result.bindings]


def test_an_undeclared_neighbour_keeps_the_old_path():
    """The switch is per part: declaring T1 says nothing about another part."""
    circuit = t113.flyback_circuit()
    declared = CircuitSpec.from_dict(_with_windings(_doc(circuit), W110))
    plain = _bind(circuit)
    stated = _bind(declared)
    assert _roles(stated) == _roles(plain)
    assert [(o.kind, o.nets) for o in stated.obligations] == [
        (o.kind, o.nets) for o in plain.obligations
    ]
