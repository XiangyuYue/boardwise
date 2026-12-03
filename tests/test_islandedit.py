"""Offline island edit: an agent's decided split, applied to the document.

The engine is `boardwise.engines.islandedit`.  It changes **island ownership**
in a `PresentationSpec` and nothing else: it returns a new spec, refuses an edit
it cannot make honestly, removes the stale host attachments of a moved part, and
lets `core.archipelago.validate_archipelago` decide the electric relations.

These tests use the real 700q P5 spec and the 700n synthetic circuit as
read-only fixtures, so the assertions are about a document this build actually
meets rather than about a hand-written partition.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import pytest

from boardwise.core.archipelago import validate_archipelago
from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.islands import LayoutIsland
from boardwise.core.presentationspec import (
    PresentationModule,
    PresentationSpec,
    SeriesBranch,
)
from boardwise.engines.islandedit import IslandEditError, attach_part, isolate_part

ROOT = Path(__file__).resolve().parents[1]
PRESENTATION = (
    ROOT / "evidence" / "700q" / "main-path-anchor" / "p5-main-paths.presentation.json"
)
CIRCUIT = ROOT / "evidence" / "700n" / "synthetic.circuit.json"


def _spec() -> PresentationSpec:
    return PresentationSpec.load(PRESENTATION)


def _circuit() -> CircuitSpec:
    return CircuitSpec.load(CIRCUIT)


def _island(spec: PresentationSpec, island_id: str) -> LayoutIsland:
    found = [island for island in spec.islands or () if island.id == island_id]
    assert len(found) == 1, f"island {island_id!r} declared {len(found)} times"
    return found[0]


def _owners(spec: PresentationSpec) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for island in spec.islands or ():
        out.setdefault(island.owner, []).append(island.id)
    return out


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _two_group() -> PresentationSpec:
    """The real spec plus a second module `sidecar` holding C7 and D7.

    The pair is moved out of `flyback` (module and `aux_bias` island) so the
    partition stays complete; the result is the smallest honest two-group
    document this fixture can make, and D7 is a satellite of sidecar's core so a
    cross-group *attach* can be asked for.
    """
    spec = copy.deepcopy(_spec())
    flyback = spec.module("flyback")
    assert flyback is not None
    flyback.parts.remove("C7")
    flyback.parts.remove("D7")
    spec.islands.remove(_island(spec, "aux_bias"))
    spec.modules.append(
        PresentationModule(id="sidecar", parts=["C7", "D7"], core="C7")
    )
    spec.islands.append(
        LayoutIsland(
            id="sidecar_core",
            parts=["C7"],
            group="sidecar",
            owner="C7",
            kind="core",
        )
    )
    spec.islands.append(
        LayoutIsland(
            id="sidecar_aux",
            parts=["D7"],
            role="control",
            group="sidecar",
            owner="C7",
            kind="functional",
        )
    )
    validate_archipelago(_circuit(), spec)
    return spec


def _one_part_island() -> PresentationSpec:
    """The real spec with U4 alone in an island of its own."""
    spec = copy.deepcopy(_spec())
    _island(spec, "feedback").parts.remove("U4")
    spec.islands.append(
        LayoutIsland(
            id="u4_only",
            parts=["U4"],
            role="feedback",
            group="flyback",
            owner="U5",
            kind="functional",
        )
    )
    validate_archipelago(_circuit(), spec)
    return spec


# ---------------------------------------------------------------- the edit


def test_isolate_u4_on_the_real_p5_spec() -> None:
    circuit = _circuit()
    spec = _spec()
    before_file = _sha(PRESENTATION)
    before_json = json.dumps(spec.to_jsonable(), sort_keys=True)

    moved = isolate_part(
        spec, "U4", "shunt_reference", owner="U5", role="feedback", circuit=circuit
    )

    # a new document, never the input object
    assert moved is not spec
    validate_archipelago(circuit, moved)

    source = _island(moved, "feedback")
    assert source.parts == ["R7", "R8", "R9"]
    new = _island(moved, "shunt_reference")
    assert new.parts == ["U4"]
    assert (new.group, new.owner, new.kind, new.role) == (
        "flyback",
        "U5",
        "functional",
        "feedback",
    )

    # the module keeps every part: only island ownership moved
    assert moved.module("flyback").parts == spec.module("flyback").parts

    # the moved part's stale host attachment is gone; nothing else moved
    assert [path.id for path in moved.main_paths] == [
        path.id for path in spec.main_paths
    ]
    assert all(
        attachment.part != "U4"
        for path in moved.main_paths
        for attachment in path.attachments
    )
    assert _island_path(moved, "feedback_divider").chain == _island_path(
        spec, "feedback_divider"
    ).chain

    # the input document (object and file) is untouched
    assert spec.island_of_part("U4") == "feedback"
    assert [a.part for a in spec.main_paths[0].attachments] == ["U4"]
    assert json.dumps(spec.to_jsonable(), sort_keys=True) == before_json
    assert _sha(PRESENTATION) == before_file


def _island_path(spec: PresentationSpec, path_id: str):
    return next(path for path in spec.main_paths if path.id == path_id)


def test_attach_u4_back_restores_the_declared_island() -> None:
    circuit = _circuit()
    moved = isolate_part(
        _spec(), "U4", "shunt_reference", owner="U5", role="feedback", circuit=circuit
    )
    original_ids = [island.id for island in _spec().islands]
    back = attach_part(moved, "U4", "feedback", circuit=circuit)

    validate_archipelago(circuit, back)
    assert back.island_of_part("U4") == "feedback"
    assert "shunt_reference" not in [island.id for island in back.islands]
    assert sorted(island.id for island in back.islands) == sorted(original_ids)
    assert all(island.parts for island in back.islands)

    held = [part for island in back.islands for part in island.parts]
    assert len(held) == len(set(held))
    assert set(held) == set(back.declared_part_ids())

    # attaching never invents the host relation back
    assert all(
        attachment.part != "U4"
        for path in back.main_paths
        for attachment in path.attachments
    )


def test_attach_a_lone_part_deletes_the_emptied_source_island() -> None:
    circuit = _circuit()
    spec = _one_part_island()
    back = attach_part(spec, "U4", "feedback", circuit=circuit)

    validate_archipelago(circuit, back)
    assert "u4_only" not in [island.id for island in back.islands]
    assert "U4" in _island(back, "feedback").parts
    assert all(island.parts for island in back.islands)


# ------------------------------------------------------------- refusals


def test_isolate_refuses_an_unknown_part() -> None:
    with pytest.raises(ValueError, match="U404"):
        isolate_part(_spec(), "U404", "shunt_reference", owner="U5", role="feedback")


def test_attach_refuses_an_unknown_part() -> None:
    with pytest.raises(ValueError, match="U404"):
        attach_part(_spec(), "U404", "feedback")


def test_a_duplicate_part_is_refused_by_name() -> None:
    spec = copy.deepcopy(_spec())
    _island(spec, "primary_switch").parts.append("R7")
    with pytest.raises(IslandEditError, match="R7") as excinfo:
        isolate_part(spec, "R7", "r7_aux", owner="U5", role="feedback")
    assert "feedback" in str(excinfo.value) and "primary_switch" in str(excinfo.value)


def test_a_core_source_island_is_refused() -> None:
    with pytest.raises(ValueError, match="core"):
        isolate_part(_spec(), "T1", "t1_aux", owner="U5", role="control")
    with pytest.raises(ValueError, match="core"):
        attach_part(_spec(), "T1", "primary_switch")


def test_moving_an_island_owner_needs_an_explicit_repoint() -> None:
    spec = copy.deepcopy(_spec())
    _island(spec, "primary_switch").owner = "Q1"
    with pytest.raises(ValueError, match="owner") as excinfo:
        isolate_part(spec, "Q1", "q1_aux", owner="T1", role="control")
    assert "primary_switch" in str(excinfo.value)


def test_a_repeated_island_id_is_refused() -> None:
    with pytest.raises(ValueError, match="feedback"):
        isolate_part(
            _spec(), "U4", "feedback", owner="U5", role="feedback"
        )


def test_attach_refuses_a_cross_group_target() -> None:
    spec = _two_group()
    with pytest.raises(ValueError, match="cross-group") as excinfo:
        attach_part(spec, "D7", "feedback")
    assert "sidecar" in str(excinfo.value) and "flyback" in str(excinfo.value)


def test_isolate_refuses_a_cross_group_owner() -> None:
    spec = _two_group()
    with pytest.raises(ValueError, match="sidecar") as excinfo:
        isolate_part(spec, "U4", "shunt_reference", owner="C7", role="feedback")
    assert "C7" in str(excinfo.value)


def test_a_series_branch_names_itself_in_the_refusal() -> None:
    spec = copy.deepcopy(_spec())
    spec.series_branches.append(
        SeriesBranch(
            id="led_arm",
            from_net="LED_A",
            to_net="SEC_GND",
            parts=("U4", "R9"),
            middle_net="LED_K",
        )
    )
    with pytest.raises(ValueError, match="led_arm") as excinfo:
        isolate_part(spec, "U4", "shunt_reference", owner="U5", role="feedback")
    assert "series" in str(excinfo.value).lower()


def test_attach_refuses_a_target_island_that_does_not_exist() -> None:
    with pytest.raises(ValueError, match="nope"):
        attach_part(_spec(), "U4", "nope")


def test_attach_refuses_its_own_source_island() -> None:
    with pytest.raises(ValueError, match="feedback"):
        attach_part(_spec(), "U4", "feedback")


def test_isolate_refuses_an_owner_without_a_shared_net() -> None:
    """Q1 is moved into the core island, so the owner check passes and only the
    net relation can refuse the edit."""
    spec = copy.deepcopy(_spec())
    bridge = _island(spec, "bridge")
    bridge.parts.append("Q1")
    _island(spec, "primary_switch").parts.remove("Q1")
    _island(spec, "primary_switch").owner = "Q1"
    validate_archipelago(_circuit(), spec)
    with pytest.raises(ValueError, match="shares no net") as excinfo:
        isolate_part(
            spec, "U4", "shunt_reference", owner="Q1", role="feedback",
            circuit=_circuit(),
        )
    assert "shunt_reference" in str(excinfo.value) and "U4" in str(excinfo.value)


def test_attach_refuses_a_target_whose_owner_shares_no_net() -> None:
    spec = copy.deepcopy(_spec())
    bridge = _island(spec, "bridge")
    bridge.parts.append("Q1")
    _island(spec, "primary_switch").parts.remove("Q1")
    # R5 shares SRC with Q1, so the target island itself is honest
    _island(spec, "primary_switch").owner = "Q1"
    validate_archipelago(_circuit(), spec)
    with pytest.raises(ValueError, match="shares no net") as excinfo:
        attach_part(spec, "U4", "primary_switch", circuit=_circuit())
    assert "U4" in str(excinfo.value) and "primary_switch" in str(excinfo.value)


def test_the_role_vocabulary_is_closed() -> None:
    with pytest.raises(ValueError, match="bogus"):
        isolate_part(_spec(), "U4", "shunt_reference", owner="U5", role="bogus")


def test_a_legacy_spec_without_islands_is_refused() -> None:
    spec = copy.deepcopy(_spec())
    spec.islands = None
    with pytest.raises(ValueError, match="island"):
        isolate_part(spec, "U4", "shunt_reference", owner="U5", role="feedback")