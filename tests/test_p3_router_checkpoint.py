"""P3-T2b: cooperative checkpoints inside the router's two real heaps.

The callback is optional and counts real ``heappop`` calls, stale entries
included.  It must not change a path or a field, must carry the original
exception object unchanged, and must not leave a router unusable after a stop.
"""

from __future__ import annotations

import pytest

from boardwise.engines import router as rt
from boardwise.engines.router import _Router

GRID = 5.0
FORWARD = "routing forward search"
FIELD = "routing cost field"
FENCE = [
    (32.0, 27.0, 38.0, 33.0),
    (22.0, 27.0, 28.0, 33.0),
    (27.0, 32.0, 33.0, 38.0),
    (27.0, 22.0, 33.0, 28.0),
]


def _router(*, checkpoint=None, **overrides):
    options = dict(
        grid=GRID,
        residue=(0.0, 0.0),
        boxes=[],
        bounds=(0.0, 0.0, 640.0, 640.0),
    )
    options.update(overrides)
    return _Router(checkpoint=checkpoint, **options)


def _busy_router(*, checkpoint=None):
    router = _router(checkpoint=checkpoint)
    router.boxes = [
        (180.0, 160.0, 260.0, 300.0),
        (360.0, 60.0, 460.0, 220.0),
    ]
    router.edges = [
        ((0.0, 320.0), (640.0, 320.0)),
        ((320.0, 0.0), (320.0, 640.0)),
        ((160.0, 480.0), (480.0, 480.0)),
    ]
    router.parallel_clearance = 40.0
    return router


def test_a_route_reaches_a_second_batch_in_both_real_heaps():
    records = []

    def checkpoint(stage, done, planned):
        records.append((stage, done, planned))

    router = _router(checkpoint=checkpoint)
    assert router.route((0.0, 0.0), (640.0, 640.0)) is not None
    assert {stage for stage, _, _ in records} == {FIELD, FORWARD}
    for stage in (FIELD, FORWARD):
        calls = [(done, planned) for name, done, planned in records if name == stage]
        assert len(calls) >= 2, f"{stage}: only {calls}; the second batch never fired"
        assert calls[0][0] == 0, f"{stage}: no zero check before the first pop"
        assert all(isinstance(done, int) and done >= 0 and planned is None
                   for done, planned in calls)
        steps = {b[0] - a[0] for a, b in zip(calls, calls[1:])}
        assert len(steps) == 1 and steps <= {128, 256}, f"{stage}: bad cadence {calls}"


class _HeapProbe:
    """Count every real heap operation and identify stale entries from pushes."""

    def __init__(self, monkeypatch):
        self._pop = rt.heappop
        self._push = rt.heappush
        self.best = {}
        self.pops = {}
        self.stale = {}
        self.stage = None
        self.records = []
        monkeypatch.setattr(rt, "heappush", self.push)
        monkeypatch.setattr(rt, "heappop", self.pop)

    @staticmethod
    def _key_cost(entry):
        if len(entry) == 2:
            return ("field", entry[1]), entry[0]
        return ("route", entry[2], entry[3]), entry[4]

    def push(self, heap, entry):
        key, cost = self._key_cost(entry)
        if cost < self.best.get(key, float("inf")):
            self.best[key] = cost
        return self._push(heap, entry)

    def pop(self, heap):
        entry = self._pop(heap)
        key, cost = self._key_cost(entry)
        if self.stage is not None:
            self.pops[self.stage] = self.pops.get(self.stage, 0) + 1
            if cost > self.best[key] + 1e-9:
                self.stale[self.stage] = self.stale.get(self.stage, 0) + 1
        return entry

    def checkpoint(self, stage, done, planned):
        if done == 0:
            self.stage = stage
            self.pops[stage] = 0
        assert done == self.pops.get(stage, 0), (
            f"{stage}: reported {done} pops but heappop really ran "
            f"{self.pops.get(stage, 0)} times (stale entries included)")
        assert planned is None
        assert isinstance(done, int) and done >= 0
        self.records.append((stage, done, planned))


def test_done_counts_every_real_pop_including_stale_heap_entries(monkeypatch):
    probe = _HeapProbe(monkeypatch)
    router = _busy_router(checkpoint=probe.checkpoint)
    assert router.route((5.0, 5.0), (635.0, 635.0)) is not None
    for stage in (FIELD, FORWARD):
        assert probe.pops.get(stage, 0) > 256, f"{stage}: fixture too small to prove cadence"
        assert probe.stale.get(stage, 0) > 0, f"{stage}: fixture contains no stale pop to count"


@pytest.mark.parametrize("case", ["open", "boxed", "wired"])
def test_none_and_empty_checkpoint_leave_results_exactly_unchanged(case):
    options = dict(boxes=[], bounds=(0.0, 0.0, 200.0, 200.0))
    if case == "boxed":
        options["boxes"] = [(80.0, 0.0, 100.0, 180.0)]
    if case == "wired":
        options["boxes"] = [(60.0, 40.0, 100.0, 120.0)]
        edges = [((20.0, 80.0), (60.0, 80.0)), ((120.0, 140.0), (180.0, 140.0))]
    start, goal = (5.0, 5.0), (195.0, 195.0)
    omitted = _Router(grid=GRID, residue=(0.0, 0.0), **options)
    explicit = _router(checkpoint=None, **options)
    calls = []

    def empty(stage, done, planned):
        calls.append((stage, done, planned))

    noop = _router(checkpoint=empty, **options)
    if case == "wired":
        for router in (omitted, explicit, noop):
            router.edges = list(edges)
    goals = {omitted.node(goal)}
    assert explicit._cost_field(goals) == omitted._cost_field(goals)
    assert noop._cost_field(goals) == omitted._cost_field(goals)
    assert omitted.route(start, goal) == explicit.route(start, goal) == noop.route(start, goal)
    assert calls, "the empty callback was never reached"


def test_unreachable_route_stays_none_with_and_without_a_checkpoint():
    records = []

    def checkpoint(stage, done, planned):
        records.append((stage, done, planned))

    options = dict(bounds=(0.0, 0.0, 60.0, 60.0), boxes=list(FENCE))
    router = _router(checkpoint=checkpoint, **options)
    assert router.route((5.0, 5.0), (30.0, 30.0)) is None
    assert any(stage == FIELD for stage, _, _ in records)
    assert not any(stage == FORWARD for stage, _, _ in records)
    assert _router(checkpoint=None, **options).route((5.0, 5.0), (30.0, 30.0)) is None


@pytest.mark.parametrize("failing_stage", [FIELD, FORWARD])
def test_checkpoint_exception_is_propagated_and_the_same_router_stays_usable(failing_stage):
    stop = RuntimeError("cooperative budget stop")
    armed = [True]
    records = []

    def checkpoint(stage, done, planned):
        records.append((stage, done, planned))
        if armed[0] and stage == failing_stage and done == 128:
            raise stop

    router = _router(checkpoint=checkpoint)
    start, goal = (0.0, 0.0), (640.0, 640.0)
    with pytest.raises(RuntimeError) as caught:
        router.route(start, goal)
    assert caught.value is stop
    before = len(records)
    armed[0] = False
    baseline = _router(checkpoint=None)
    assert router.route(start, goal) == baseline.route(start, goal)
    assert len(records) > before, "the same router stopped invoking its surviving callback"
    goals = {baseline.node(goal)}
    assert router._cost_field(goals) == baseline._cost_field(goals)


def test_checkpoints_are_per_instance_and_never_leak_to_another_router():
    first, second = [], []

    def one(stage, done, planned):
        first.append((stage, done, planned))

    def two(stage, done, planned):
        second.append((stage, done, planned))

    options = dict(bounds=(0.0, 0.0, 200.0, 200.0))
    a = _router(checkpoint=one, **options)
    b = _router(checkpoint=two, **options)
    c = _router(checkpoint=None, **options)
    start, goal = (5.0, 5.0), (195.0, 195.0)
    path_a = a.route(start, goal)
    assert first and not second
    held = len(first)
    path_b = b.route(start, goal)
    assert second and len(first) == held
    assert c.route(start, goal) == path_a == path_b
    assert len(first) == held
