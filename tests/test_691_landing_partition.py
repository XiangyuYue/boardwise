"""691 (636B-03): landing refuses a plan that is not a drawing of *this* circuit.

`module_plan` is the one place a `LayoutPlan` becomes executable and the only
place that holds both documents. Until 691 nothing compared their parts: the
per-part loop checked one direction only (a part the layout places that the spec
does not declare), so a plan compiled from circuit **A** landed against circuit
**B** for every part the two happen to have in common — and the editor got parts
that do not belong to B.

The口径 here is **parts identity, both directions**, not a whole-spec digest:
a circuit whose `lcsc`/`value` was stripped still lands against its own plan
through `lcsc_by_part`/`values_by_part` (054 C3's documented remedy, pinned at
`tests/test_054_drawapply.py:703-729`). The last two tests are exactly that path:
they were green before 691 and must still be green after it. The naming
assertions ("is not a drawing of this circuit") are what the mutations below
turn red — an assertion that only expected *some* `DrawPlanError` would stay
green when the check is removed, because the downstream per-part refusal catches
the "plan draws an undeclared part" case on its own.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.layoutplan import LayoutPlan
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolProfile
from boardwise.engines import drawapply, drawcompiler

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "drawapply"
CIRCUIT = FIXTURES / "divider.circuit.json"
PRESENTATION = FIXTURES / "divider.presentation.json"
LIBRARY = FIXTURES / "library.json"
PAGE_BOX = (0.0, -1000.0, 1200.0, 0.0)
LCSC = {"R1": "C25744", "R2": "C25744"}
VALUES = {"R1": "10k", "R2": "1k"}

#: The sentence only the new check says. Every refusal test names it, so
#: removing (or narrowing) the check cannot be absorbed by a downstream error.
NOT_A_DRAWING = "is not a drawing of this circuit"


@pytest.fixture(scope="module")
def circuit() -> CircuitSpec:
    return CircuitSpec.load(CIRCUIT)


@pytest.fixture(scope="module")
def presentation() -> PresentationSpec:
    return PresentationSpec.load(PRESENTATION)


@pytest.fixture(scope="module")
def profiles() -> dict[str, SymbolProfile]:
    return drawapply.load_library(LIBRARY)


@pytest.fixture(scope="module")
def compiled(circuit, presentation, profiles):
    return drawcompiler.compile(
        circuit, presentation, profiles, drawcompiler.CompileBudget(page_box=PAGE_BOX)
    )


@pytest.fixture(scope="module")
def layout(compiled) -> LayoutPlan:
    return compiled.candidates[0]


def _land(layout, circuit, presentation, profiles, **kwargs):
    return drawapply.module_plan(
        layout, circuit, presentation, profiles, lcsc_by_part=LCSC, **kwargs
    )


# ---------------------------------------------------- 1. a part the plan lacks


def test_a_plan_that_leaves_one_part_undrawn_is_refused(
    layout, circuit, presentation, profiles
) -> None:
    """The direction nothing checked at all: the circuit declares R2, the plan has no R2."""
    assert "R2" in {part.part_id for part in layout.parts}
    short = replace(layout, parts=[p for p in layout.parts if p.part_id != "R2"])
    with pytest.raises(drawapply.DrawPlanError) as caught:
        _land(short, circuit, presentation, profiles)
    message = str(caught.value)
    assert NOT_A_DRAWING in message
    assert "'R2'" in message
    # …and the sentence says what is wrong from the *plan's* side, not R2's own.
    assert "no part at all" in message


# -------------------------------------------------- 2. a part the plan invents


def test_a_plan_that_draws_a_part_the_circuit_lacks_is_refused(
    layout, circuit, presentation, profiles
) -> None:
    """A part that exists in no circuit document — 636B-03's actual shape.

    The old per-part refusal also fires on this one, but only *after*
    `assign_designators` has numbered the invented part and with a message about
    the circuit's declaration rather than the plan being the wrong drawing. This
    test names the new sentence for that reason.
    """
    invented = replace(layout.parts[0], part_id="R9", x=layout.parts[0].x + 40.0)
    taller = replace(layout, parts=[*layout.parts, invented])
    with pytest.raises(drawapply.DrawPlanError) as caught:
        _land(taller, circuit, presentation, profiles)
    message = str(caught.value)
    assert NOT_A_DRAWING in message
    assert "'R9'" in message
    assert "which the circuit does not declare" in message


def test_both_sides_are_named_in_one_refusal(
    layout, circuit, presentation, profiles
) -> None:
    """Dropping R2 and adding R9 in one plan: one refusal, both names, both reasons."""
    mixed = replace(
        layout,
        parts=[
            part for part in layout.parts if part.part_id != "R2"
        ]
        + [replace(layout.parts[0], part_id="R9", x=layout.parts[0].x + 40.0)],
    )
    with pytest.raises(drawapply.DrawPlanError) as caught:
        _land(mixed, circuit, presentation, profiles)
    message = str(caught.value)
    assert "'R9'" in message and "'R2'" in message
    assert "which the circuit does not declare" in message
    assert "no part at all" in message


# ------------------------------------- 3. the same plan + same circuit still lands


def test_the_same_plan_and_circuit_still_build(layout, circuit, presentation, profiles) -> None:
    plan = _land(layout, circuit, presentation, profiles)
    assert [part.spec_id for part in plan.change.draw_parts] == ["R1", "R2"]
    assert {part.lcsc for part in plan.change.draw_parts} == {"C25744"}


def test_identity_is_the_ids_not_the_attributes(
    layout, circuit, presentation, profiles
) -> None:
    """A circuit whose values changed is still *this* drawing — no digest is compared.

    Stated as a positive: the plan lands (with the new values), because 691's
    question is which parts, not whether the two documents are byte-identical.
    """
    payload = json.loads(CIRCUIT.read_text(encoding="utf-8"))
    for part in payload["parts"]:
        part["value"] = "22k"
    retuned = CircuitSpec.from_dict(payload)
    plan = _land(layout, retuned, presentation, profiles)
    assert {part.value for part in plan.change.draw_parts} == {"22k"}


# ----------------------------- 4. the remedy paths 691 must not break (054 C3)


def test_a_circuit_without_an_lcsc_still_lands_through_the_flag(
    layout, compiled, presentation, profiles
) -> None:
    payload = json.loads(CIRCUIT.read_text(encoding="utf-8"))
    payload["parts"][0].pop("lcsc")
    stripped = CircuitSpec.from_dict(payload)
    plan = drawapply.module_plan(
        layout, stripped, presentation, profiles, lcsc_by_part=LCSC
    )
    assert plan.change.draw_parts[0].lcsc == "C25744"


def test_a_circuit_without_a_value_still_lands_through_the_flag(
    layout, presentation, profiles
) -> None:
    payload = json.loads(CIRCUIT.read_text(encoding="utf-8"))
    payload["parts"][0].pop("value")
    stripped = CircuitSpec.from_dict(payload)
    plan = drawapply.module_plan(
        layout, stripped, presentation, profiles,
        lcsc_by_part=LCSC, values_by_part=VALUES,
    )
    assert plan.change.draw_parts[0].value == "10k"
