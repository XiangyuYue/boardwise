"""711H — ``presentationSpec.userLocks`` are applied by the island that owns the part.

711E measured that ``islandlayout`` never read ``userLocks``, so a module-scope
lock could not pull C13 from page ``(580, 398)`` onto the 5-unit grid at
``(580, 400)``.  The lock is applied here where the island's own ``origins`` /
``poses`` are first used, so **every** later picture — extents, body boxes,
``LayoutPart``, pin tips, part rows, texts, segments and junctions — is derived
from the locked point instead of patching coordinates afterwards.

The spec below is composed for this test on the measured flyback circuit (the
711E page's own four islands, its three main paths and the ``U4`` bottom
attachment) and states **no** lock of its own, so the 398 baseline is the
unlocked drawing and every lock in these tests is the one under test.

Contract pinned here: a module lock's ``x``/``y`` are the **island's own**
coordinates.  ``island_page`` then moves the packed block whole, so the page
point is ``offset + lock`` — measured: the lock ``(-135, -45)`` on C13 is the
page point ``(580, 400)``.  A page-scope lock has no island frame here, and a
lock naming a part another island holds (or no part at all) is refused by name,
never dropped.
"""

from __future__ import annotations

import copy
import json

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec, UserLock
from boardwise.core.symbolprofile import SymbolPose, SymbolProfile
from boardwise.engines import islandlayout as il
from boardwise.engines import patchpin

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPECS = ROOT / "blocklib" / "specs"

#: The 711E page as this batch's own input: one module, four islands, three main
#: paths and the ``U4`` bottom attachment — and no ``userLocks``.
PRESENTATION = {
    "kind": "boardwise-presentation-spec",
    "specVersion": 1,
    "grammarRef": "flyback",
    "sidePreferences": {
        "input": "left", "output": "right", "power": "top", "gnd": "bottom",
    },
    "portRoles": {"HVDC": "input", "SEC_12V": "output"},
    "modules": [
        {
            "id": "flyback_core",
            "parts": [
                "T1", "Q1", "R3", "R15", "C5", "D1", "R5", "R4", "C6", "D3",
                "C11", "C13", "R7", "R8", "U4", "R9", "U5", "R10", "C10",
            ],
            "role": (
                "Isolated switch-mode power stage with primary clamp, current "
                "sense and secondary feedback"
            ),
            "core": "T1",
        }
    ],
    "islands": [
        {
            "id": "power_stage",
            "role": "bridge",
            "parts": [
                "T1", "Q1", "R5", "D3", "C11", "C13", "R7", "R8", "R9",
                "U4", "U5",
            ],
            "owner": "T1",
            "kind": "core",
            "group": "flyback_core",
        },
        {
            "id": "clamp",
            "role": "primary",
            "parts": ["C5", "R3", "R15", "D1"],
            "owner": "Q1",
            "kind": "functional",
            "group": "flyback_core",
            "side": "left",
        },
        {
            "id": "sense",
            "role": "control",
            "parts": ["R4", "C6"],
            "owner": "Q1",
            "kind": "functional",
            "group": "flyback_core",
            "side": "top",
        },
        {
            "id": "compensation",
            "role": "control",
            "parts": ["C10", "R10"],
            "owner": "U5",
            "kind": "functional",
            "group": "flyback_core",
            "side": "right",
        },
    ],
    "mainPaths": [
        {
            "id": "primary_on",
            "chain": ["net:HVDC", "part:T1", "net:SW", "part:Q1", "net:SRC",
                      "part:R5", "net:PGND"],
        },
        {
            "id": "secondary_off",
            "chain": ["net:SW", "part:T1", "net:SEC_SW", "part:D3",
                      "net:SEC_12V", "part:C11", "net:SEC_GND"],
        },
        {
            "id": "divider",
            "chain": ["net:SEC_12V", "part:R7", "net:FB_SENSE", "part:R8",
                      "net:SEC_GND"],
            "attachments": [{"part": "U4", "pin": "1", "side": "bottom"}],
        },
    ],
}

#: The page point 711E/711D measured for the unlocked drawing, and the grid
#: point the lock has to reach.
UNLOCKED_C13 = (580.0, 398.0)
LOCKED_C13 = (580.0, 400.0)
#: C13's island-frame point that lands the part on :data:`LOCKED_C13` (the
#: island's own origin is at ``(-715, -445)`` from the page).
C13_ISLAND_LOCK = (-135.0, -45.0)


def _spec() -> PresentationSpec:
    return PresentationSpec.from_dict(copy.deepcopy(PRESENTATION))


@pytest.fixture(scope="module")
def inputs():
    circuit = CircuitSpec.load(SPECS / "flyback_uc3845.circuit.json")
    payload = json.loads(
        (SPECS / "flyback_uc3845.library.json").read_text(encoding="utf-8")
    )
    book = {
        entry["symbolRef"]: SymbolProfile.from_dict(entry)
        for entry in payload["profiles"]
    }
    return circuit, book


def _page(circuit, spec, book):
    return il.island_page(
        circuit, spec, book,
        budget=il.IslandBudget(gnd_flag="", power_flag_prefix=""),
        page_budget=il.PageBudget(
            grid=5, page_box=(0.0, 0.0, 1170.0, 825.0),
            keepouts=(), sheet_attrs={},
        ),
    )


def _locked(spec, *locks):
    out = copy.deepcopy(spec)
    out.user_locks = list(locks)
    return out


def _part(plan, part_id):
    return next(part for part in plan.parts if part.part_id == part_id)


@pytest.fixture(scope="module")
def baseline(inputs):
    circuit, book = inputs
    return _page(circuit, _spec(), book)


@pytest.fixture(scope="module")
def locked_page(inputs):
    circuit, book = inputs
    return _page(
        circuit,
        _locked(_spec(), UserLock("C13", *C13_ISLAND_LOCK)),
        book,
    )


# ------------------------------------------------ 1. the point the lock names


def test_the_lock_is_applied_in_the_islands_own_frame(inputs):
    """The block's own part sits on the lock, so the injection point is the island.

    This is the difference 711E measured: reading the lock *after* the drawing
    (or not at all) leaves C13 where the placer put it.
    """
    circuit, book = inputs
    blocks = il.island_blocks(
        circuit, _locked(_spec(), UserLock("C13", *C13_ISLAND_LOCK)), book,
    )
    block = next(block for block in blocks if block.island_id == "power_stage")
    part = next(part for part in block.parts if part.part_id == "C13")
    assert (part.x, part.y) == C13_ISLAND_LOCK
    assert part.mirror is True, "a lock states a rotation; the mirroring is kept"
    assert part.rotation == 0.0


def test_c13_moves_from_398_to_400_on_the_five_unit_grid(
    inputs, baseline, locked_page
):
    """711D's grid refusal is what the lock has to repair, and it does."""
    circuit, _book = inputs
    before = _part(baseline.plan(), "C13")
    after = _part(locked_page.plan(), "C13")

    assert (before.x, before.y) == UNLOCKED_C13
    assert (after.x, after.y) == LOCKED_C13
    assert before.y % 5 != 0, "the unlocked point must be off the 5-unit grid"
    assert after.x % 5 == 0 and after.y % 5 == 0
    assert locked_page.offsets["power_stage"] == baseline.offsets["power_stage"], (
        "the lock moved the part inside its block, not the block"
    )


# ------------------------------------- 2. pins, rows, texts and wires follow


def test_pin_tips_texts_and_wire_ends_are_built_from_the_locked_point(
    inputs, baseline, locked_page
):
    """Everything read *after* the lock has to see the locked seating.

    This is the case 711H's mutation B breaks: a drawing that applies the lock
    and then still derives tips/rows from the unlocked origin keeps the part at
    400 while its wires and labels stay at 398.
    """
    circuit, book = inputs
    delta = (LOCKED_C13[0] - UNLOCKED_C13[0], LOCKED_C13[1] - UNLOCKED_C13[1])
    before = baseline.plan()
    after = locked_page.plan()

    # texts: same rows, moved with the part
    before_texts = {
        (text.kind, text.text): text.bbox for text in before.texts
        if text.part_id == "C13"
    }
    after_texts = {
        (text.kind, text.text): text.bbox for text in after.texts
        if text.part_id == "C13"
    }
    assert before_texts.keys() == after_texts.keys()
    for key, box in before_texts.items():
        assert tuple(round(value + shift, 6)
                     for value, shift in zip(box, delta + delta)) == tuple(
            round(value, 6) for value in after_texts[key]
        ), key

    # pins: every C13 pin tip is an endpoint of a wire, and it moved with it
    part = _part(after, "C13")
    pose = SymbolPose(rotation=part.rotation, mirror=part.mirror)
    tips = il._tips(
        book, circuit, {"C13": pose}, {"C13": (part.x, part.y)},
    )
    ends = {
        (round(point[0], 6), round(point[1], 6))
        for segment in after.segments
        for point in (segment.points[0], segment.points[-1])
    }
    c13_tips = {
        (round(point[0], 6), round(point[1], 6))
        for pin, point in tips.items()
        if pin.part_id == "C13"
    }
    assert c13_tips & ends, "no wire starts or ends on a locked C13 pin"
    for pin_tip in c13_tips:
        assert pin_tip in ends, (pin_tip, sorted(ends))

    # and the wire that used to reach the unlocked pin reaches the locked one
    assert (560.0, 398.0) in {
        point for segment in before.segments for point in segment.points
    }
    assert (560.0, 400.0) in {
        point for segment in after.segments for point in segment.points
    }
    assert (560.0, 398.0) not in {
        point for segment in after.segments for point in segment.points
    }


def test_the_island_notes_name_the_applied_lock(locked_page):
    block = next(
        block for block in locked_page.blocks if block.island_id == "power_stage"
    )
    assert any(
        "presentationSpec.userLocks[C13@module]" in note
        and "(-135, -45)" in note
        for note in block.notes
    ), block.notes


def test_lock_recomputes_hidden_values_in_both_directions(inputs):
    """A lock changes whether a value should exist, not only where an existing row goes."""
    circuit, book = inputs
    spec = _spec()
    island = next(item for item in spec.islands if item.id == "power_stage")
    subgraph = il.island_subgraph(circuit, island, crossing=())

    def value_is_visible(lock):
        block = il.layout_island(
            circuit, subgraph, book, main_paths=spec.main_paths, user_locks=[lock],
        )
        return any(
            text.part_id == "D3" and text.kind == "value" for text in block.texts
        )

    assert not value_is_visible(UserLock("D3", -245.0, -10.0)), (
        "locking D3 onto T1's body should hide its value, not keep the unlocked decision"
    )
    assert value_is_visible(UserLock("D3", 400.0, 400.0)), (
        "locking D3 into clear space must restore the value hidden by a crowded seat"
    )


# ------------------------------------------------------- 3. named refusals


@pytest.mark.parametrize(
    "locks, expected",
    [
        (
            [UserLock("C13", 580.0, 400.0, scope="page")],
            ("page-scoped", "scope 'module'"),
        ),
        (
            [UserLock("U9", 10.0, 10.0)],
            ("does not declare", "nothing to hold"),
        ),
        (
            [UserLock("C13", *C13_ISLAND_LOCK), UserLock("C13", *C13_ISLAND_LOCK)],
            ("stated twice", "keep one lock"),
        ),
        (
            [UserLock("C13", *C13_ISLAND_LOCK, rotation=45.0)],
            ("rotation 45", "does not allow in either mirroring"),
        ),
    ],
)
def test_a_lock_the_island_page_cannot_honour_is_refused_by_name(
    inputs, locks, expected
):
    circuit, book = inputs
    with pytest.raises(il.IslandUserLockError) as caught:
        _page(circuit, _locked(_spec(), *locks), book)
    message = str(caught.value)
    for fragment in expected:
        assert fragment in message, message
    assert "presentationSpec.userLocks[" in message


def test_another_islands_lock_is_refused_by_the_island_it_is_handed_to(inputs):
    """R4 sits in `sense`; handing its lock to `power_stage` must be an error."""
    circuit, book = inputs
    spec = _spec()
    island = next(item for item in spec.islands if item.id == "power_stage")
    subgraph = il.island_subgraph(circuit, island, crossing=())
    with pytest.raises(il.IslandUserLockError) as caught:
        il.layout_island(
            circuit, subgraph, book,
            user_locks=[UserLock("R4", 10.0, 10.0)],
        )
    message = str(caught.value)
    assert "island 'power_stage' does not hold" in message
    assert "refused rather than ignored" in message


# ------------------------------------- 4. no lock keeps the old drawing


def test_the_unlocked_page_is_unchanged(inputs):
    circuit, book = inputs
    empty = _locked(_spec(), *[])
    first = _page(circuit, _spec(), book)
    second = _page(circuit, empty, book)
    assert json.dumps(first.plan().to_jsonable(), sort_keys=True) == json.dumps(
        second.plan().to_jsonable(), sort_keys=True
    )
    assert all(
        "userLocks" not in note
        for block in first.blocks
        for note in block.notes
    )


def test_the_near_zero_guard_still_refuses_a_stub_on_the_router():
    """711C's guard is upstream of the lock and must not be relaxed by it.

    The same minimal field `test_530c_island_routing` measured: both L-shapes
    cross a body and the nearest detour spurs off a 0.4-unit run, which the
    after-proof reads as one point.  A locked page routes through this same
    helper, so the refusal has to survive.
    """
    field = il._Field(
        extents=(),
        bodies=((50.0, 8.0, 70.0, 12.0), (8.0, 70.0, 12.0, 90.0)),
        pins=(),
        leads=(),
    )
    start, end = (10.0, 10.0), (110.0, 110.0)
    assert patchpin.same_point(start, (10.4, 10.0))
    assert il._route(start, end, field, detours=(10.4,)) is None
    legal = il._route(start, end, field, detours=(40.0,))
    assert legal is not None and legal[1] == 1, legal
    for first, second in zip(legal[0], legal[0][1:]):
        assert not patchpin.same_point(first, second), (first, second)


def test_a_locked_pin_keeps_a_real_first_run(inputs, locked_page):
    """The wire leaving a locked pin is a run, not a 0.5-unit stub (711C)."""
    circuit, book = inputs
    plan = locked_page.plan()
    part = _part(plan, "C13")
    tips = il._tips(
        book, circuit,
        {"C13": SymbolPose(rotation=part.rotation, mirror=part.mirror)},
        {"C13": (part.x, part.y)},
    )
    ends = {
        (round(point[0], 6), round(point[1], 6))
        for segment in plan.segments
        for point in (segment.points[0], segment.points[-1])
    }
    checked = 0
    for pin, tip in tips.items():
        if pin.part_id != "C13":
            continue
        key = (round(tip[0], 6), round(tip[1], 6))
        if key not in ends:
            continue
        checked += 1
        for segment in plan.segments:
            points = segment.points
            if points and (round(points[0][0], 6), round(points[0][1], 6)) == key:
                assert not patchpin.same_point(points[0], points[1]), (
                    segment.net, points[:2]
                )
            if points and (round(points[-1][0], 6), round(points[-1][1], 6)) == key:
                assert not patchpin.same_point(points[-1], points[-2]), (
                    segment.net, points[-2:]
                )
    assert checked, "no C13 pin was wired at all"
