"""P2e: module and page locks are proved in their own coordinate frames.

The production page compiler is the positive control.  The small proof helper
only converts/checks a baseline point; it does not lay out a drawing.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

import test_056_pagecompiler as m056
import test_711h_island_user_locks as m711
from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import UserLock
from boardwise.core.symbolprofile import SymbolProfile
from boardwise.engines import islandlayout as il
from boardwise.engines import lockframes as lf
from boardwise.engines import pagecompiler as pc

ROOT = Path(__file__).resolve().parents[1]


def _inputs():
    circuit = m056.regulator_circuit()
    presentation = m056.spec(
        [m056.module("pwr", ["U1", "C1", "C2"], "regulator", "ldo")], []
    )
    return circuit, presentation, m056.library(), m056.PAGE


def _compile(presentation, *, circuit, book, budget):
    return pc.compile_page(circuit, presentation, book, budget)


def _with_locks(presentation, locks):
    out = copy.deepcopy(presentation)
    out.user_locks = list(locks)
    return out


def _picture(page):
    """Coordinates and module placement, without source hashes in the digest."""
    geometry = json.loads(page.plan.geometry_json())
    geometry.pop("source")
    return geometry, [(item.id, item.frame, item.origin) for item in page.modules]


@pytest.fixture(scope="module")
def inputs():
    return _inputs()


@pytest.fixture(scope="module")
def baseline(inputs):
    circuit, presentation, book, budget = inputs
    result = _compile(presentation, circuit=circuit, book=book, budget=budget)
    assert result.ok, result.render_failures()
    return result


@pytest.fixture(scope="module")
def point(inputs, baseline):
    _circuit, _presentation, _book, _budget = inputs
    page = baseline.pages[0]
    module = page.module("pwr")
    part = page.plan.part("C1")
    local = (part.x - module.origin[0], part.y - module.origin[1])
    return page, module, part, local


@pytest.fixture(scope="module")
def positive(inputs, point):
    circuit, presentation, book, budget = inputs
    _page, module, part, _local = point
    rows = {}
    for scope in ("module", "page"):
        lock = lf.lock_at_page_point(
            part.part_id,
            (part.x, part.y),
            scope=scope,
            frame_origin=module.origin,
            rotation=part.rotation,
        )
        lf.check_lock_matches_part(lock, part, module.origin)
        result = _compile(
            _with_locks(presentation, [lock]),
            circuit=circuit,
            book=book,
            budget=budget,
        )
        rows[scope] = (lock, result)
    return rows


def test_nonzero_frame_offset_makes_the_two_scopes_different_locks(point):
    page, module, part, local = point
    assert module.origin != (0.0, 0.0)
    assert (part.x, part.y) != local
    assert local == (-120.0, -40.0)
    assert (part.x, part.y) == (30.0, 700.0)
    assert (part.rotation, part.mirror) == (270.0, False)
    assert page.module("pwr").origin == (150.0, 740.0)


def test_both_scopes_recompile_the_baseline_pose_and_geometry(baseline, positive):
    base = baseline.pages[0]
    baseline_picture = _picture(base)
    for scope, (lock, result) in positive.items():
        assert result.ok, result.render_failures()
        assert result.pages[0].plan.part("C1") == base.plan.part("C1")
        assert _picture(result.pages[0]) == baseline_picture, scope
        assert lf.locked_page_point(lock, base.module("pwr").origin) == (
            base.plan.part("C1").x,
            base.plan.part("C1").y,
        )
        assert (lock.scope == "page") == (scope == "page")
        assert lock.rotation == (0.0 if scope == "page" else 270.0)


@pytest.mark.parametrize("invalid", [
    UserLock("C2", 30, 700, scope="page"),
    UserLock("C1", float("nan"), 700, scope="page"),
    UserLock("C1", -120, -40, 270, scope="other"),
    UserLock("C1", -120, -40, float("nan")),
    UserLock("C1", 30, 700, rotation=270, scope="page"),
])
def test_coincident_or_incomparable_points_are_not_an_identity_proof(point, invalid):
    _, module, part, _ = point
    with pytest.raises(lf.LockFrameError):
        lf.check_lock_matches_part(invalid, part, module.origin)


def test_wrong_coordinate_interpretation_is_refused_by_the_proof(point, inputs, baseline):
    circuit, presentation, book, budget = inputs
    _page, module, part, local = point
    wrong = {
        "module": UserLock("C1", part.x, part.y, part.rotation),
        "page": UserLock("C1", *local, scope="page"),
    }
    for scope, lock in wrong.items():
        with pytest.raises(lf.LockFrameError, match="frame origin"):
            lf.check_lock_matches_part(lock, part, module.origin)
    # The page compiler already refuses a page lock written in local coordinates.
    page_wrong = _compile(
        _with_locks(presentation, [wrong["page"]]),
        circuit=circuit,
        book=book,
        budget=budget,
    )
    assert not page_wrong.ok
    assert "userLocks[C1@page]" in page_wrong.render_failures()
    # A module lock at page coordinates is syntactically valid local coordinates:
    # acceptance alone is not proof that it names the baseline point.  The
    # helper rejects it before the compiler, and the accepted mutant picture is
    # demonstrably not the baseline picture.
    module_wrong = _compile(
        _with_locks(presentation, [wrong["module"]]),
        circuit=circuit,
        book=book,
        budget=budget,
    )
    if module_wrong.ok:
        assert _picture(module_wrong.pages[0]) != _picture(baseline.pages[0])


def test_conflicting_module_locks_are_refused(inputs):
    circuit, presentation, book, budget = inputs
    locks = [
        UserLock("U1", 0.0, 0.0, 0.0),
        UserLock("C1", 0.0, 0.0, 270.0),
    ]
    result = _compile(
        _with_locks(presentation, locks),
        circuit=circuit,
        book=book,
        budget=budget,
    )
    assert not result.ok
    rendered = result.render_failures()
    assert "presentation-poor" in result.categories()
    assert "userLocks[U1]" in rendered and "userLocks[C1]" in rendered


def test_conflicting_page_locks_are_refused_naming_both(inputs):
    circuit, presentation, book, budget = inputs
    locks = [
        UserLock("U1", 150.0, 740.0, scope="page"),
        UserLock("C1", 40.0, 700.0, scope="page"),
    ]
    result = _compile(
        _with_locks(presentation, locks),
        circuit=circuit,
        book=book,
        budget=budget,
    )
    assert not result.ok
    rendered = result.render_failures()
    assert "presentation-poor" in result.categories()
    assert "userLocks[U1@page]" in rendered and "userLocks[C1@page]" in rendered
    assert "disagree" in rendered


def test_island_path_refuses_a_page_lock_instead_of_changing_scope():
    circuit = CircuitSpec.load(ROOT / "blocklib" / "specs" / "flyback_uc3845.circuit.json")
    payload = json.loads(
        (ROOT / "blocklib" / "specs" / "flyback_uc3845.library.json").read_text(
            encoding="utf-8"
        )
    )
    book = {
        entry["symbolRef"]: SymbolProfile.from_dict(entry)
        for entry in payload["profiles"]
    }
    presentation = m711.PresentationSpec.from_dict(copy.deepcopy(m711.PRESENTATION))
    presentation.user_locks = [
        UserLock("C13", 580.0, 400.0, scope="page")
    ]
    with pytest.raises(il.IslandUserLockError) as caught:
        il.island_blocks(circuit, presentation, book)
    message = str(caught.value)
    assert "presentationSpec.userLocks[C13@page]" in message
    assert "page-scoped" in message
    assert "scope 'module'" in message
