"""700E: `functional` — a general functional satellite island in one group.

The gap 700A measured on P5: the archipelago's closed kind vocabulary was
``core`` / ``decoupling`` / ``bulk`` / ``clock`` / ``programming``, so a
single-group drawing whose honest blocks are "primary switch", "aux bias",
"output rectifier" and "feedback" had no legal kind for them; the only legal
escape was one module per function, which is not the single-group target.

700E adds **one** word to that closed vocabulary and nothing else:

* ``functional`` names an **ordinary functional satellite**: it may hold signal
  nets and multi-pin parts (unlike ``decoupling``/``bulk``), and it is still a
  satellite — its ``owner`` must sit in the group's one ``core`` island and it
  must share at least one net with that owner.  Those two rules already live in
  `core.islands.validate_archipelago_structure` and
  `core.archipelago.validate_archipelago`; this batch does not restate them, it
  proves the new word inherits them.
* ``role`` still says what the island *is* (primary/secondary/feedback/...);
  it is not copied into a second kind vocabulary.

Everything here is a synthesized, in-memory circuit/presentation: no ``.tmp``
container and no production fixture.  The negative cases are read from the
production parser and the production circuit contract, and the legacy digest is
pinned to the byte value measured **before** the vocabulary changed.
"""

from __future__ import annotations

import pytest

from boardwise.core.archipelago import ArchipelagoError, validate_archipelago
from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.islands import (
    ARCHIPELAGO_KINDS,
    ISLAND_ROLES,
    cross_island_nets,
)
from boardwise.core.presentationspec import PresentationSpec, PresentationSpecError

#: 700E's whole contract change: one word appended to the closed list.
EXPECTED_KINDS = ("core", "decoupling", "bulk", "clock", "programming", "functional")
#: `role` is untouched: functional is a *kind*, not a sixth role.
EXPECTED_ROLES = ("primary", "secondary", "feedback", "bridge", "control")

#: A legacy flyback presentation — no archipelago key anywhere.  Its digest was
#: measured on `islands.pre700e.py` (SHA-256 6020a772…a79073b) and must not move.
LEGACY_FLYBACK = {
    "kind": "boardwise-presentation-spec", "specVersion": 1,
    "grammarRef": "flyback",
    "modules": [
        {"id": "flyback", "role": "legacy flyback", "parts": ["Q1", "T1", "D3"]},
    ],
    "islands": [
        {"id": "primary", "parts": ["Q1"], "role": "primary"},
        {"id": "bridge", "parts": ["T1"], "role": "bridge"},
        {"id": "secondary", "parts": ["D3"], "role": "secondary"},
    ],
}
LEGACY_SHA256 = "89ec44ae09559dea323d5badbb6ce85b5f8360b48870dd1758b70440a9c44ca9"


def _circuit(*, feedback_part: bool = False) -> CircuitSpec:
    """A five-part single-group flyback slice: barrier, switch, aux, return."""
    parts = [
        {"id": "T1", "symbolRef": "T"},
        {"id": "Q1", "symbolRef": "Q"},
        {"id": "R5", "symbolRef": "R"},
        {"id": "D7", "symbolRef": "D"},
        {"id": "C7", "symbolRef": "C"},
    ]
    nets = [
        {"id": "HVDC", "class": "power", "members": ["T1.1"]},
        {"id": "SW", "class": "signal", "members": ["T1.2", "Q1.2"]},
        {"id": "SRC", "class": "signal", "members": ["Q1.1", "R5.1"]},
        {"id": "GATE", "class": "signal", "members": ["Q1.3"]},
        {"id": "PGND", "class": "gnd", "members": ["R5.2", "C7.2"]},
        {"id": "A15", "class": "power", "members": ["T1.3", "D7.2", "C7.1"]},
        {"id": "AUXSW", "class": "signal", "members": ["T1.4", "D7.1"]},
    ]
    if feedback_part:
        parts.append({"id": "R9", "symbolRef": "R"})
        nets.append({"id": "LED_K", "class": "signal", "members": ["R9.1"]})
        nets[4]["members"] = ["R5.2", "C7.2", "R9.2"]
    return CircuitSpec.from_dict({
        "kind": "boardwise-circuit-spec", "specVersion": 1,
        "parts": parts, "nets": nets,
    })


def _presentation(
    *,
    feedback_part: bool = False,
    aux_kind: str = "functional",
    aux_owner: str = "T1",
    primary_kind: str = "functional",
) -> PresentationSpec:
    parts = ["T1", "Q1", "R5", "D7", "C7"]
    islands = [
        {"id": "bridge", "parts": ["T1"], "role": "bridge", "name": "bridge",
         "group": "flyback", "owner": "T1", "kind": "core"},
        {"id": "primary_switch", "parts": ["Q1", "R5"], "role": "primary",
         "name": "primary_switch", "group": "flyback", "owner": "T1",
         "kind": primary_kind},
        {"id": "aux_bias", "parts": ["D7", "C7"], "role": "control",
         "name": "aux_bias", "group": "flyback", "owner": aux_owner,
         "kind": aux_kind},
    ]
    if feedback_part:
        parts.append("R9")
        islands.append(
            {"id": "feedback", "parts": ["R9"], "role": "feedback",
             "name": "feedback", "group": "flyback", "owner": "T1",
             "kind": "functional"})
    return PresentationSpec.from_dict({
        "kind": "boardwise-presentation-spec", "specVersion": 1,
        "grammarRef": "flyback",
        "modules": [{"id": "flyback", "parts": parts, "core": "T1"}],
        "islands": islands,
    })


# ------------------------------------------------------------------ the word


def test_the_closed_kind_vocabulary_gains_exactly_functional() -> None:
    """One new kind word; the role vocabulary is not touched."""
    assert ARCHIPELAGO_KINDS == EXPECTED_KINDS
    assert ISLAND_ROLES == EXPECTED_ROLES


def test_functional_accepts_a_signal_and_multipin_satellite() -> None:
    """The whole point: a functional island may hold signal nets and Q1's 3 pins."""
    circuit = _circuit()
    spec = _presentation()

    validate_archipelago(circuit, spec)  # the circuit-reading half passes

    by_id = {island.id: island for island in spec.effective_islands()}
    primary = by_id["primary_switch"]
    assert primary.kind == "functional"
    assert primary.role == "primary"
    assert primary.owner == "T1"
    assert primary.parts == ["Q1", "R5"]
    assert by_id["aux_bias"].kind == "functional"
    # Q1 sits on SW (shared with the owner T1), SRC and GATE, all signal nets.
    assert {"SW", "SRC", "GATE"} <= {
        net.id for net in circuit.nets
        if any(member.partition(".")[0] == "Q1" for member in net.members)
    }
    # The partition still computes crossing nets the same way.
    assert {"SW", "A15", "AUXSW"} <= set(
        cross_island_nets(circuit, spec.effective_islands())
    )


def test_unknown_kind_is_still_refused_and_names_the_vocabulary() -> None:
    with pytest.raises(PresentationSpecError, match="functional"):
        _presentation(aux_kind="power-stage")


# ------------------------------------------------- the inherited satellite rules


def test_functional_owner_outside_the_core_island_is_refused() -> None:
    """`owner` is a part of the group's one core island, whatever the kind is."""
    circuit = _circuit()
    with pytest.raises(PresentationSpecError, match="not in the core island"):
        spec = _presentation(aux_owner="Q1")
        validate_archipelago(circuit, spec)


def test_functional_without_a_shared_net_with_its_owner_is_refused() -> None:
    """R9's nets (PGND, LED_K) never reach T1, so the picture has no host."""
    circuit = _circuit(feedback_part=True)
    spec = _presentation(feedback_part=True)
    assert spec.effective_islands()[-1].kind == "functional"

    with pytest.raises(ArchipelagoError, match="shares no net with its owner"):
        validate_archipelago(circuit, spec)


def test_functional_cannot_be_the_group_core() -> None:
    """One core island per group; a `functional` island cannot stand in for it."""
    spec = _presentation(primary_kind="functional")
    # Rewrite the core island too: exactly one island may be `core`, and it must
    # hold the module's `core` part T1.
    with pytest.raises(PresentationSpecError, match="core island"):
        PresentationSpec.from_dict({
            "kind": "boardwise-presentation-spec", "specVersion": 1,
            "grammarRef": "flyback",
            "modules": [{"id": "flyback",
                         "parts": ["T1", "Q1", "R5", "D7", "C7"], "core": "T1"}],
            "islands": [
                {"id": "bridge", "parts": ["T1"], "role": "bridge",
                 "group": "flyback", "owner": "T1", "kind": "functional"},
                {"id": "primary_switch", "parts": ["Q1", "R5"], "role": "primary",
                 "group": "flyback", "owner": "T1", "kind": "functional"},
                {"id": "aux_bias", "parts": ["D7", "C7"], "role": "control",
                 "group": "flyback", "owner": "T1", "kind": "functional"},
            ],
        })
    assert spec.effective_islands()[0].kind == "core"


@pytest.mark.parametrize("kind", ["decoupling", "bulk"])
def test_rail_kinds_still_refuse_signal_nets(kind: str) -> None:
    """700E adds no exception for the rail kinds: signal nets stay refused."""
    circuit = _circuit()
    spec = _presentation(aux_kind=kind)
    with pytest.raises(ArchipelagoError, match="may not hold signal"):
        validate_archipelago(circuit, spec)


# ------------------------------------------------------------- legacy is a no-op


def test_legacy_document_keeps_its_digest_and_reading() -> None:
    spec = PresentationSpec.from_dict(LEGACY_FLYBACK)
    assert spec.sha256() == LEGACY_SHA256
    assert spec.is_archipelago is False
    assert [
        (island.id, island.parts, island.role, island.kind)
        for island in spec.effective_islands()
    ] == [
        ("primary", ["Q1"], "primary", ""),
        ("bridge", ["T1"], "bridge", ""),
        ("secondary", ["D3"], "secondary", ""),
    ]
