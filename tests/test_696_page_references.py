"""696: page and standalone entries reject the same dangling declarations."""

from __future__ import annotations

from dataclasses import replace

from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.presentationspec import (
    DirectWiringObligation,
    PresentationModule,
    PresentationPath,
    PresentationSpec,
    UserLock,
)
from boardwise.engines import drawcompiler, pagecompiler


def _documents(**changes):
    circuit = CircuitSpec(
        parts=[SpecPart(id="P1"), SpecPart(id="P2")],
        nets=[SpecNet(id="N1", members=["P1.1", "P2.1"])],
    )
    presentation = PresentationSpec(
        modules=[
            PresentationModule(id="m1", parts=["P1"]),
            PresentationModule(id="m2", parts=["P2"]),
        ],
        main_paths=[PresentationPath(id="walk", chain=["net:NO_SUCH_NET"])],
        port_roles={"NO_SUCH_NET": "input"},
        direct_wiring_obligations=[DirectWiringObligation(nets=["NO_SUCH_NET"])],
        user_locks=[UserLock(part_id="NO_SUCH_PART")],
        grammar_ref="ldo",
    )
    return circuit, replace(presentation, **changes)


def test_page_reports_the_same_four_dangling_references_as_standalone():
    circuit, presentation = _documents()

    single = drawcompiler._reference_failures(circuit, presentation)
    page = pagecompiler._reference_failures(circuit, presentation)

    assert len(single) == 4
    assert len(page) == 4
    assert [item.subject for item in page] == [item.subject for item in single]
    assert [item.category for item in page] == ["facts-missing"] * 4
    text = " ".join(item.detail for item in page)
    assert "net:NO_SUCH_NET" in text
    assert "portRoles" in text
    assert "directWiringObligations" in text
    assert "NO_SUCH_PART" in text


def test_valid_declarations_add_no_page_reference_failure():
    circuit, presentation = _documents(
        main_paths=[PresentationPath(id="walk", chain=["net:N1"])],
        port_roles={"N1": "input"},
        direct_wiring_obligations=[DirectWiringObligation(nets=["N1"])],
        user_locks=[UserLock(part_id="P1")],
    )

    assert drawcompiler._reference_failures(circuit, presentation) == []
    assert pagecompiler._reference_failures(circuit, presentation) == []


def test_a_page_lock_is_not_reported_twice():
    circuit, presentation = _documents(
        main_paths=[], port_roles={}, direct_wiring_obligations=[],
        user_locks=[UserLock(part_id="NO_SUCH_PART", scope="page")],
    )
    budget = pagecompiler.PageCompileBudget(page_box=(0.0, 0.0, 1000.0, 1000.0))

    references = pagecompiler._reference_failures(circuit, presentation)
    locks = pagecompiler._page_lock_failures(circuit, presentation, budget)

    assert references == []
    assert len(locks) == 1
    assert "NO_SUCH_PART" in locks[0].detail


def test_a_module_lock_is_the_shared_reference_check_not_the_page_lock_check():
    circuit, presentation = _documents(
        main_paths=[], port_roles={}, direct_wiring_obligations=[],
    )
    budget = pagecompiler.PageCompileBudget(page_box=(0.0, 0.0, 1000.0, 1000.0))

    references = pagecompiler._reference_failures(circuit, presentation)
    locks = pagecompiler._page_lock_failures(circuit, presentation, budget)

    assert len(references) == 1
    assert references[0].subject == "NO_SUCH_PART"
    assert locks == []
