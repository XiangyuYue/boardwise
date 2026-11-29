"""671 — `island_subgraph`'s `crossing` is required, so the fail-open is gone.

`637B-01`: `island_subgraph(circuit, island, crossing: Iterable[str] = ())` had a
default that *looks* harmless and reads as a lie.  An omitted `crossing` does not
mean "no net crosses the islands" — it means "nobody asked the page" — and the
silent `()` then stamps every crossing net `crossing=False`, i.e. "this island
holds the whole net".  The drawing stays self-consistent (each island draws its
own segment) while the netlist says the net has feet two islands away, which is
exactly the class of error a picture cannot self-report.

What this file pins, and how each pin dies if the causality is mutated:

* ``test_the_default_is_gone`` / ``test_omitting_crossing_is_a_type_error`` —
  re-adding ``= ()`` turns both red (M1); the second one no longer raises.
* ``test_a_crossing_net_is_flagged_on_every_island_it_touches`` — forcing
  ``IslandNet.crossing=False`` in the projection turns it red (M2); the boundary
  name vanishes and the net starts claiming to be island-internal.
* ``test_the_batch_projection_agrees_with_the_page_question`` — handing
  ``set()`` from ``island_subgraphs`` turns it red (M3); the batch path and the
  page's own `cross_island_nets` stop agreeing.

The two direct callers this batch had to touch are `tests/test_536_*:552` and
`tests/test_538_island_scope.py:64` (both explicit `crossing=()`); reverting
either to two arguments turns *that* file red with the same `TypeError` (M4).
`islandcompile.py:425` already passed the set and was not changed.
"""

from __future__ import annotations

import inspect

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.islands import cross_island_nets
from boardwise.core.presentationspec import PresentationSpec
from boardwise.engines.islandlayout import (
    island_subgraph,
    island_subgraphs,
)

#: Two islands and two nets: `VDD` has one pin on each side (it crosses), `LOCAL`
#: has both of its pins inside `core`.  A projection that flags nothing therefore
#: contradicts the netlist on `VDD` alone — which is the whole crack.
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


def _island(presentation: PresentationSpec, island_id: str):
    return next(i for i in presentation.effective_islands() if i.id == island_id)


# --------------------------------------------------------------- the omission


def test_the_default_is_gone():
    """`crossing` is a parameter with no default — the signature states the duty."""
    parameters = inspect.signature(island_subgraph).parameters
    assert "crossing" in parameters
    assert parameters["crossing"].default is inspect.Parameter.empty


def test_omitting_crossing_is_a_type_error(circuit, presentation):
    """A caller that forgets the page's crossing set is refused, not answered.

    The old default answered it — with `()`, which reads as "no net crosses".
    """
    island = _island(presentation, "core")
    with pytest.raises(TypeError, match="crossing"):
        island_subgraph(circuit, island)  # type: ignore[call-arg]


def test_none_is_not_a_way_to_say_no_net_crosses(circuit, presentation):
    """`crossing=None` is a `TypeError` too: "not asked" and "asked" stay distinct.

    `()` remains the honest spelling of "this page has no crossing net" for the
    tests that ask about something else (536, 538), and `set()` is the same
    statement — the point is that a caller has to *write* it.
    """
    island = _island(presentation, "core")
    with pytest.raises(TypeError):
        island_subgraph(circuit, island, None)  # type: ignore[arg-type]


# ------------------------------------------------------- the picture it paints


def test_a_crossing_net_is_flagged_on_every_island_it_touches(circuit, presentation,
                                                              crossing):
    """`VDD` crosses: named on both sides, internal nowhere."""
    assert crossing == {"VDD"}

    for island_id in ("core", "damping"):
        subgraph = island_subgraph(circuit, _island(presentation, island_id), crossing)
        vdd = next(net for net in subgraph.nets if net.net_id == "VDD")
        assert vdd.crossing is True
        assert vdd.named is True
        assert [net.net_id for net in subgraph.named_nets] == ["VDD"]
        assert "VDD" not in [net.net_id for net in subgraph.internal_nets]

    core = island_subgraph(circuit, _island(presentation, "core"), crossing)
    local = next(net for net in core.nets if net.net_id == "LOCAL")
    assert (local.crossing, local.named) == (False, False)
    assert [net.net_id for net in core.internal_nets] == ["LOCAL"]


def test_the_old_fail_open_is_what_an_empty_set_paints(circuit, presentation):
    """Spelling `()` deliberately still says "no crossing net" — and then lies.

    This is the reading the removed default gave every forgotten call: `VDD`
    becomes island-internal on `core` while `C1.1` sits on `damping`, and no
    boundary name is ever placed.  Kept as a pin so nobody "restores" the
    default thinking the empty answer was correct.
    """
    subgraph = island_subgraph(circuit, _island(presentation, "core"), ())
    vdd = next(net for net in subgraph.nets if net.net_id == "VDD")
    assert vdd.crossing is False
    assert subgraph.named_nets == ()
    assert "VDD" in [net.net_id for net in subgraph.internal_nets]


# ------------------------------------------------------- the batch projection


def test_the_batch_projection_agrees_with_the_page_question(circuit, presentation,
                                                            crossing):
    """`island_subgraphs` must hand each island exactly `cross_island_nets`."""
    for subgraph in island_subgraphs(circuit, presentation):
        expected = island_subgraph(
            circuit, _island(presentation, subgraph.island_id), crossing
        )
        assert subgraph.nets == expected.nets
        assert subgraph.island_id == expected.island_id
