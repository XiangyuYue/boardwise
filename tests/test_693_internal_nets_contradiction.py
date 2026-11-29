"""693 (637B-02) — an ``internal_nets`` claim the netlist contradicts is refused.

`IslandNet.crossing` is the **caller's** judgement (671 made it required), so
``internal_nets`` = "every net this island was not told is crossing" is not
something the subgraph can be wrong about on its own — it can only be
*contradicted*.  The netlist states every net's full membership, and a net is
island-internal only if **every** member pin sits on a part the island declares.
A pin outside means the caller's crossing set was present but too narrow; the
drawing would then wire the net inside and place no boundary name, and every
later stage would judge that self-consistent picture instead of the netlist.

What this file pins, and how each pin dies if the causality is mutated:

* ``test_a_faithful_crossing_set_leaves_internal_nets_alone`` — a correct
  projection produces no contradiction, and the internal members really are all
  inside (so the check is not simply always-on).
* ``test_a_narrow_crossing_set_is_contradicted_by_name`` — dropping one net from
  the crossing set names that net, the pins the netlist puts outside, and the
  island; the message says the subgraph calls it internal while the netlist says
  it leaves.  M1 (criterion returns nothing) and M2 (compare names, not pins)
  both turn this red.
* ``test_the_island_compiler_refuses_the_narrow_set`` — the same narrow set
  through `islandcompile.compile_island`, on the measured LDO fixture: the
  production path refuses with the net as subject and no candidate.  M3 (the
  production reader stops calling the criterion) turns this red while the
  control — the page's own crossing set — still compiles.
* ``test_671_keeps_the_required_argument`` — 671's ruling is not rolled back.
"""

from __future__ import annotations

import inspect

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.islands import cross_island_nets
from boardwise.core.presentationspec import PresentationSpec
from boardwise.engines import islandcompile
from boardwise.engines.grammar.base import (
    FAILURE_FACTS_MISSING,
    FAILURE_PRESENTATION_POOR,
)
from boardwise.engines.islandcompile import compile_island
from boardwise.engines.islandlayout import island_subgraph

from test_536_archipelago_schema import LDO_TWO_ISLANDS, _ldo_real_spec

#: Two islands, two nets: `VDD` has one pin on each side (it crosses), `LOCAL`
#: has both of its pins inside `core`.  Spelling the crossing set without `VDD`
#: therefore makes `core` claim a net the netlist puts on `damping`.
CIRCUIT = {
    "kind": "boardwise-circuit-spec",
    "specVersion": 1,
    "parts": [
        {"id": "U1", "symbolRef": "GENERIC-MCU-6", "value": "MCU_CORE",
         "provenance": "ai_asserted"},
        {"id": "R1", "symbolRef": "GENERIC-R-2", "value": "10k",
         "provenance": "ai_asserted"},
        {"id": "C1", "symbolRef": "GENERIC-C-2", "value": "100nF",
         "provenance": "ai_asserted"},
    ],
    "nets": [
        {"id": "VDD", "class": "power", "members": ["U1.1", "C1.1"],
         "provenance": "ai_asserted"},
        {"id": "LOCAL", "class": "signal", "members": ["U1.2", "R1.1"],
         "provenance": "ai_asserted"},
    ],
}

PRESENTATION = {
    "kind": "boardwise-presentation-spec",
    "specVersion": 1,
    "modules": [{"id": "m", "role": "repro", "parts": ["U1", "R1", "C1"]}],
    "islands": [
        {"id": "core", "parts": ["U1", "R1"], "role": "primary"},
        {"id": "damping", "parts": ["C1"], "role": "secondary"},
    ],
}

CORE = "rail_core"


@pytest.fixture()
def circuit() -> CircuitSpec:
    return CircuitSpec.from_dict(CIRCUIT)


@pytest.fixture()
def presentation() -> PresentationSpec:
    return PresentationSpec.from_dict(PRESENTATION)


@pytest.fixture()
def crossing(circuit, presentation) -> set[str]:
    """The page's own answer, the one `island_subgraphs` hands to each island."""
    return set(cross_island_nets(circuit, presentation.effective_islands()))


@pytest.fixture(scope="module")
def ldo():
    """The measured LDO circuit, its two-island archipelago spec, its profiles."""
    return _ldo_real_spec(LDO_TWO_ISLANDS)


def _island(presentation: PresentationSpec, island_id: str):
    return next(i for i in presentation.effective_islands() if i.id == island_id)


def _members(circuit: CircuitSpec) -> dict[str, set[str]]:
    return {
        str(net.id): {member.partition(".")[0] for member in net.members}
        for net in circuit.nets
    }


# ----------------------------------------------- 1. the faithful projection


def test_a_faithful_crossing_set_leaves_internal_nets_alone(circuit, presentation,
                                                            crossing):
    """The page's own set: no contradiction, and `internal_nets` really is inside."""
    assert crossing == {"VDD"}
    members = _members(circuit)

    for island_id in ("core", "damping"):
        subgraph = island_subgraph(
            circuit, _island(presentation, island_id), crossing
        )
        assert subgraph.internal_net_contradictions(circuit) == ()
        assert subgraph.contradicted_internal_nets(circuit) == ()
        for net in subgraph.internal_nets:
            assert members[net.net_id] <= set(subgraph.parts)

    core = island_subgraph(circuit, _island(presentation, "core"), crossing)
    assert [net.net_id for net in core.internal_nets] == ["LOCAL"]


# ------------------------------------------- 2. a narrow set, named by the net


def test_a_narrow_crossing_set_is_contradicted_by_name(circuit, presentation):
    """`VDD` omitted: `core` claims it internal, the netlist puts `C1.1` outside."""
    narrow = set(cross_island_nets(circuit, presentation.effective_islands()))
    narrow.discard("VDD")
    subgraph = island_subgraph(circuit, _island(presentation, "core"), narrow)

    # The omission is exactly what makes the claim: `VDD` reads internal here.
    assert [net.net_id for net in subgraph.internal_nets] == ["VDD", "LOCAL"]
    assert subgraph.contradicted_internal_nets(circuit) == ("VDD",)

    (contradiction,) = subgraph.internal_net_contradictions(circuit)
    assert contradiction.net_id == "VDD"
    assert contradiction.island_id == "core"
    assert [(pin.part_id, pin.pin) for pin in contradiction.outside] == [("C1", "1")]

    message = contradiction.render()
    assert "VDD" in message
    assert "core" in message
    assert "C1.1" in message
    # The sentence a refusal can quote: the subgraph says internal, the netlist
    # says the net leaves.
    assert "island-internal" in message
    assert "the netlist says it leaves" in message


# --------------------------------------------- 3. the production path refuses


def _narrow_victim(circuit, island, crossing: set[str]) -> str:
    """A crossing net with a pin inside this island and a pin outside it."""
    inside = set(island.parts)
    members = _members(circuit)
    for net_id in sorted(crossing):
        if members[net_id] & inside and members[net_id] - inside:
            return net_id
    raise AssertionError(f"the fixture has no crossing net for {island.id!r}")


def test_the_island_compiler_refuses_the_narrow_set(ldo, monkeypatch):
    """`compile_island` is where `internal_nets` is read: the narrow set is refused."""
    circuit, spec, profiles = ldo
    page = set(cross_island_nets(circuit, spec.effective_islands()))
    core = _island(spec, CORE)
    victim = _narrow_victim(circuit, core, page)
    outside = sorted(_members(circuit)[victim] - set(core.parts))

    # Control: the page's own set compiles — the new criterion is not always-on.
    control = compile_island(circuit, spec, CORE, profiles)
    assert control.ok is True, control.refusal

    # The caller's set is present but too narrow: exactly the 671-adjacent hole.
    monkeypatch.setattr(
        islandcompile,
        "cross_island_nets",
        lambda circuit, islands: set(page) - {victim},
    )
    refused = compile_island(circuit, spec, CORE, profiles)

    assert refused.ok is False
    assert refused.block is None and refused.plan is None
    assert refused.refusal is not None
    failure = refused.refusal
    assert failure.category == FAILURE_PRESENTATION_POOR
    assert failure.subject == victim
    assert f"island {CORE!r}" in failure.detail
    assert "island-internal" in failure.detail
    assert "the netlist says it leaves" in failure.detail
    for part_id in outside:
        assert part_id in failure.detail
    assert "crossing set" in failure.action


def test_the_compiler_reads_the_criterion_before_any_layout(ldo, monkeypatch):
    """Even with the profile set empty, the projection's contradiction wins first.

    The netlist disagreement is a statement about the projection, not about a
    symbol library; refusing at the profile hole instead would hide it behind an
    unrelated fact and let the island look "almost drawable".
    """
    circuit, spec, _ = ldo
    page = set(cross_island_nets(circuit, spec.effective_islands()))
    core = _island(spec, CORE)
    victim = _narrow_victim(circuit, core, page)

    control = compile_island(circuit, spec, CORE, {})
    assert control.refusal is not None
    assert control.refusal.category == FAILURE_FACTS_MISSING
    assert "profile" in control.refusal.detail

    monkeypatch.setattr(
        islandcompile,
        "cross_island_nets",
        lambda circuit, islands: set(page) - {victim},
    )
    refused = compile_island(circuit, spec, CORE, {})
    assert refused.refusal is not None
    assert refused.refusal.category == FAILURE_PRESENTATION_POOR
    assert refused.refusal.subject == victim
    assert f"island {CORE!r}" in refused.refusal.detail


# ------------------------------------------------------ 4. 671 does not regress


def test_671_keeps_the_required_argument():
    """`crossing` has no default: the fail-open of 637B-01 stays closed."""
    parameters = inspect.signature(island_subgraph).parameters
    assert parameters["crossing"].default is inspect.Parameter.empty
