"""621D1 — the shared geometry kernel behind its two real consumers.

What this file pins, in the task book's order:

* **the document** (§3/§5) — a shape is its ``rings`` plus ``radius`` and two
  indices, never a precomputed box; the four variants of one net pair are **one**
  document and **one** process; every answer row is closed, indexed inside the
  list its query named, finite-or-null and in query order.
* **the kernel against the Python functions** (§8) — hand-built segments, discs,
  stadiums, convex pours with voids, containment, cross-layer pairs, empty edges,
  the same-distance identity, ``ignoreWithinComponent`` and ``sameLayerOnly`` all
  answer exactly what ``_best_pair``/``_touching`` answer, through the **real
  binary**.
* **the public fixture** (§1/§8) — the six clearance variants keep the frozen
  numbers, ``pour_connectivity(GND)`` is one island of 295 members with the same
  area and layers, and ``pcb-voltage-spacing``'s Finding canonical SHA is still
  ``38256374…`` in both modes.
* **the process count** (§6/§8) — one geometry batch per ``check``, one per
  ``pour_connectivity`` call, and **zero** Rust processes in ``off``.
* **the refusals** (§3/§4) — a wrong id, an index outside its query, a
  non-finite or non-numeric number, a mixed null row, a duplicated query, an
  over-budget internal pair count and a broken process are all refusals, never a
  Python fallback.

The synthetic vocabulary is 126c's and the finding-level harness is 621C's, so
this file adds the geometry seam rather than a second fixture language.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from boardwise import cli
from boardwise.core import measure
from boardwise.core import measuremath
from boardwise.core import reviewmath as core_reviewmath
from boardwise.core.designintent import DesignIntent
from boardwise.core.geometry import Point
from boardwise.core.measure import (
    _best_pair,
    _touching,
    net_clearance,
    pour_connectivity,
)
from boardwise.engines.pcbreview import run_pcb_review
from boardwise.rules import reviewmath
from boardwise.rules.pcb import ipc
from boardwise.rules.pcb.ipc import VoltageSpacing
from tools.differential_compare import canonical_bytes

from test_126c_pcb_ipc_rules import _board, _ctx, _pad, _track  # noqa: E402
from test_621c_voltage_spacing_rust import (  # noqa: E402
    ROBOT_SHA256,
    _rails,
    _robot_payload,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/ProPrj_ROBOT ctrl FOC_2026-09-16.epro2"
INTENT_PATH = ROOT / "blocklib/intents/robot-ctrl-foc.intent.json"

#: The three same-layer gaps and the two plan-view crossings, frozen by §1.
SAME_LAYER = {
    ("GND", "VCC"): 5.984311154065651,
    ("GND", "+12V"): 11.589982279204524,
    ("VCC", "+12V"): 14.09516828215528,
}
PLAN_VIEW = {("GND", "VCC"): 0.0, ("GND", "+12V"): 0.0, ("VCC", "+12V"): 14.09516828215528}

#: ROBOT's ``GND``: one island, 295 members, this area and these layers (§1).
GND_MEMBERS = 295
GND_AREA = 2210304.22645474
GND_LAYERS = [1, 2, 15, 16]


def _rust_binary() -> Path | None:
    for candidate in core_reviewmath.binary_candidates({}):
        if candidate.is_file():
            return candidate
    return None


RUST = _rust_binary()
requires_rust = pytest.mark.skipif(
    RUST is None,
    reason="no rust/target/debug/boardwise-cli in this checkout (`cargo build -p boardwise-cli`)",
)


def _completed(stdout: bytes = b"", stderr: bytes = b"", returncode: int = 0):
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


class Stub:
    """A ``_run_process`` that records every call and answers with a payload."""

    def __init__(self, respond=None):
        self.calls: list[dict] = []
        self._respond = respond or (lambda argv, payload, timeout: _completed(b"{}"))

    def __call__(self, argv, payload, timeout):
        self.calls.append(
            {"argv": list(argv), "request": json.loads(payload.decode("utf-8"))}
        )
        return self._respond(list(argv), payload, timeout)

    def answer(self, document) -> bytes:
        return json.dumps(document).encode("utf-8")

    @property
    def only(self) -> dict:
        assert len(self.calls) == 1, self.calls
        return self.calls[0]["request"]


@pytest.fixture
def stub(monkeypatch):
    """The geometry batch's process, with a binary path that need not exist."""
    installed = Stub()
    monkeypatch.setattr(core_reviewmath, "_run_process", installed)
    monkeypatch.setattr(
        core_reviewmath, "resolve_binary", lambda environ=None: Path("boardwise-cli")
    )
    return installed


# ---------------------------------------------------------------------------
# synthetic shapes: the geometry seam, with no board and no fixture
# ---------------------------------------------------------------------------


def _shape(
    label: str,
    points,
    *,
    radius: float = 0.0,
    layers=(1,),
    component: str = "",
    is_pour: bool = False,
    rings=None,
):
    return measure._Shape(
        [Point(float(x), float(y)) for x, y in points],
        float(radius),
        set(layers),
        label,
        kind="pour" if is_pour else "track",
        component=component,
        is_pour=is_pour,
        rings=(
            None
            if rings is None
            else [[Point(float(x), float(y)) for x, y in ring] for ring in rings]
        ),
    )


def _square(label: str, x: float, y: float, size: float = 100.0, **kwargs):
    return _shape(
        label,
        [(x, y), (x + size, y), (x + size, y + size), (x, y + size)],
        **kwargs,
    )


class StubBoard:
    """A board that is only a mapping from net name to the shapes a test built."""

    def __init__(self, shapes: dict[str, list]):
        self.shapes = shapes

    def net(self, name: str):
        return SimpleNamespace(name=name, element_count=len(self.shapes.get(name, ())))


@pytest.fixture
def no_python_shapes(monkeypatch):
    """``_net_shapes`` answers from the stub board's own lists."""

    def net_shapes(board, geo):
        return list(board.shapes.get(geo.name, ()))

    monkeypatch.setattr(measure, "_net_shapes", net_shapes)


def _ask(monkeypatch, shapes_a, shapes_b, *, same=False, ignore=False):
    board = StubBoard({"A": shapes_a, "B": shapes_b})
    query = measuremath.ClearanceQuery("A", "B", same, ignore)
    return measuremath.clearances(board, [query])[query]


def _parity(monkeypatch, shapes_a, shapes_b, *, same=False, ignore=False):
    """The batch's answer against ``_best_pair``'s, distance **and** identity."""
    got = _ask(monkeypatch, shapes_a, shapes_b, same=same, ignore=ignore)
    want = _best_pair(
        shapes_a,
        shapes_b,
        same_layer_only=same,
        ignore_within_component=ignore,
    )
    if want is None:
        assert got is None, "the Python reading measures nothing, so the batch must not either"
        return None
    assert got is not None, "the Python reading has an answer the batch did not"
    assert got.distance == want[0], (got.distance, want[0])
    assert (got.element_a, got.element_b) == (want[1].label, want[2].label)
    assert got.shared_layer_ids == sorted(want[1].layers & want[2].layers)
    return got


# ---------------------------------------------------------------------------
# §3: the document — rings, not boxes; indices, not identities
# ---------------------------------------------------------------------------


def test_a_shape_record_is_the_rings_view_and_nothing_precomputed():
    pour = _square(
        "pour",
        0.0,
        0.0,
        is_pour=True,
        rings=[
            [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)],
            [(40.0, 40.0), (60.0, 40.0), (60.0, 60.0), (40.0, 60.0)],
        ],
        component="",
    )
    payload = measuremath.shape_payload(pour)
    assert set(payload) == {"radius", "layers", "component", "isPour", "rings"}
    assert payload["isPour"] is True
    assert len(payload["rings"]) == 2, "outline and the void, in that order"
    assert payload["rings"][1] == [[40.0, 40.0], [60.0, 40.0], [60.0, 60.0], [40.0, 60.0]]
    track = _shape("track", [(0.0, 0.0), (10.0, 0.0)], radius=5.0)
    assert measuremath.shape_payload(track)["rings"] == [
        [[0.0, 0.0], [10.0, 0.0]]
    ], "a non-pour is the single points ring"
    assert "bbox" not in payload and "points" not in payload and "label" not in payload


def test_the_four_variants_of_one_pair_are_one_document_and_one_process(
    monkeypatch, no_python_shapes, stub
):
    shapes_a = [_square("a", 0.0, 0.0)]
    shapes_b = [_square("b", 150.0, 0.0)]
    board = StubBoard({"A": shapes_a, "B": shapes_b})
    queries = [
        measuremath.ClearanceQuery("A", "B", same, ignore)
        for same in (False, True)
        for ignore in (False, True)
    ]
    stub._respond = lambda argv, payload, timeout: _completed(
        stub.answer(
            {
                "schema": measuremath.GEOMETRY_SCHEMA,
                "clearances": [
                    {"queryId": f"c{i}", "a": 0, "b": 1, "distance": 50.0}
                    for i in range(4)
                ],
                "connectivities": [],
            }
        )
    )
    results = measuremath.clearances(board, queries)
    request = stub.only
    assert len(request["shapes"]) == 2, "one record per shape, shared by all four variants"
    assert [row["sameLayerOnly"] for row in request["clearances"]] == [
        False,
        False,
        True,
        True,
    ]
    assert [row["ignoreWithinComponent"] for row in request["clearances"]] == [
        False,
        True,
        False,
        True,
    ]
    assert [row["a"] for row in request["clearances"]] == [[0]] * 4
    assert [row["b"] for row in request["clearances"]] == [[1]] * 4
    assert set(results) == set(queries)
    assert all(result.distance == 50.0 for result in results.values())
    assert all(result.element_a == "a" and result.element_b == "b" for result in results.values())


def test_a_repeated_query_is_asked_once(monkeypatch, no_python_shapes, stub):
    board = StubBoard({"A": [_square("a", 0.0, 0.0)], "B": [_square("b", 150.0, 0.0)]})
    stub._respond = lambda argv, payload, timeout: _completed(
        stub.answer(
            {
                "schema": measuremath.GEOMETRY_SCHEMA,
                "clearances": [{"queryId": "c0", "a": 0, "b": 1, "distance": 50.0}],
                "connectivities": [],
            }
        )
    )
    query = measuremath.ClearanceQuery("A", "B")
    results = measuremath.clearances(board, [query, query])
    assert len(stub.only["clearances"]) == 1
    assert results == {query: results[query]}


def test_a_net_against_itself_asks_nothing_and_answers_none(monkeypatch, stub):
    board = StubBoard({"A": [_square("a", 0.0, 0.0)]})
    stub._respond = lambda argv, payload, timeout: _completed(
        stub.answer(
            {
                "schema": measuremath.GEOMETRY_SCHEMA,
                "clearances": [
                    {"queryId": "c0", "a": None, "b": None, "distance": None}
                ],
                "connectivities": [],
            }
        )
    )
    query = measuremath.ClearanceQuery("A", "A")
    assert measuremath.clearances(board, [query])[query] is None
    request = stub.only
    assert request["shapes"] == [], "a self pair contributes no shapes"
    assert request["clearances"][0]["a"] == [] and request["clearances"][0]["b"] == []


def test_an_empty_batch_starts_nothing(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("an empty batch must not resolve a binary or start a process")

    monkeypatch.setattr(core_reviewmath, "_run_process", boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", boom)
    assert measuremath.clearances(StubBoard({}), []) == {}
    assert measuremath.touching_pairs([]) == []


def test_the_internal_pair_budget_is_refused_before_the_process(monkeypatch):
    count = 4001  # 4001 · 4001 = 16 008 001 > 16 M
    shapes = [_shape(f"s{i}", [(0.0, 0.0), (1.0, 0.0)]) for i in range(count)]

    def boom(*args, **kwargs):
        raise AssertionError("the budget is checked before anything is serialised")

    monkeypatch.setattr(core_reviewmath, "_run_process", boom)
    monkeypatch.setattr(measure, "_net_shapes", lambda board, geo: list(shapes))
    with pytest.raises(core_reviewmath.ReviewMathBackendError) as caught:
        measuremath.clearances(
            StubBoard({"A": shapes, "B": shapes}),
            [measuremath.ClearanceQuery("A", "B")],
        )
    assert "16008001" in str(caught.value)
    assert str(measuremath.MAX_INTERNAL_PAIRS) == "16000000"

    crowded = [(str(i), shapes[0], 0.0) for i in range(6000)]
    assert 6000 * 5999 // 2 > measuremath.MAX_INTERNAL_PAIRS
    with pytest.raises(core_reviewmath.ReviewMathBackendError):
        measuremath.touching_pairs(crowded)


def test_the_sixty_five_five_five_six_shape_count_stays_under_the_budget():
    """§1's 172 476 is the four-variant sum; the cap is 16 M, two orders above."""
    assert 4 * 295 * 97 + 4 * 295 * 37 + 4 * 97 * 37 == 172476
    assert 172476 < measuremath.MAX_INTERNAL_PAIRS


def test_a_batch_over_the_output_query_limit_is_refused(monkeypatch, no_python_shapes):
    nets = {f"n{i}": [_shape(f"s{i}", [(0.0, 0.0), (1.0, 0.0)])] for i in range(46)}
    names = sorted(nets)
    queries = [
        measuremath.ClearanceQuery(a, b, same, ignore)
        for i, a in enumerate(names)
        for b in names[i + 1:]
        for same in (False, True)
        for ignore in (False, True)
    ]
    assert len(queries) == 4 * 46 * 45 // 2 == 4140
    assert len(queries) > measuremath.MAX_OUTPUT_QUERIES == 4096
    with pytest.raises(core_reviewmath.ReviewMathBackendError) as caught:
        measuremath.clearances(StubBoard(nets), queries)
    assert "4096" in str(caught.value)


# ---------------------------------------------------------------------------
# §3: the answer — closed rows, ids in order, indices inside their query
# ---------------------------------------------------------------------------


def _answer_one(stub, *, clearances=None, schema=measuremath.GEOMETRY_SCHEMA):
    document = {
        "schema": schema,
        "clearances": [{"queryId": "c0", "a": 0, "b": 1, "distance": 50.0}]
        if clearances is None
        else clearances,
        "connectivities": [],
    }
    stub._respond = lambda argv, payload, timeout: _completed(stub.answer(document))


def _one_query(monkeypatch):
    board = StubBoard({"A": [_square("a", 0.0, 0.0)], "B": [_square("b", 150.0, 0.0)]})
    return board, measuremath.ClearanceQuery("A", "B")


@pytest.mark.parametrize(
    "row",
    [
        {"queryId": "c1", "a": 0, "b": 1, "distance": 50.0},
        {"queryId": "c0", "a": 0, "b": 1, "distance": 50.0, "extra": 1},
        {"queryId": "c0", "a": 0, "b": 1},
        {"queryId": "c0", "a": 1, "b": 0, "distance": 50.0},
        {"queryId": "c0", "a": 0, "b": 1, "distance": "50"},
        {"queryId": "c0", "a": 0, "b": 1, "distance": 50},
        {"queryId": "c0", "a": 0, "b": 1, "distance": True},
        {"queryId": "c0", "a": 0, "b": 1, "distance": float("inf")},
        {"queryId": "c0", "a": True, "b": 1, "distance": 50.0},
        {"queryId": "c0", "a": None, "b": None, "distance": 50.0},
        {"queryId": "c0", "a": 0, "b": None, "distance": None},
        {"queryId": "c0", "a": 0.0, "b": 1, "distance": 50.0},
    ],
    ids=[
        "wrong-id",
        "extra-field",
        "missing-field",
        "index-outside-its-query",
        "string-distance",
        "integer-distance",
        "boolean-distance",
        "infinite-distance",
        "boolean-index",
        "distance-without-a-pair",
        "half-null-row",
        "float-index",
    ],
)
def test_a_malformed_clearance_row_is_refused(monkeypatch, no_python_shapes, stub, row):
    board, query = _one_query(monkeypatch)
    _answer_one(stub, clearances=[row])
    with pytest.raises(core_reviewmath.ReviewMathBackendError):
        measuremath.clearances(board, [query])


def test_a_clearance_answer_may_not_carry_connectivity_rows(
    monkeypatch, no_python_shapes, stub
):
    board, query = _one_query(monkeypatch)
    stub._respond = lambda argv, payload, timeout: _completed(
        stub.answer(
            {
                "schema": measuremath.GEOMETRY_SCHEMA,
                "clearances": [{"queryId": "c0", "a": 0, "b": 1, "distance": 50.0}],
                "connectivities": [{"queryId": "u0", "touching": [[0, 1]]}],
            }
        )
    )
    with pytest.raises(core_reviewmath.ReviewMathBackendError) as caught:
        measuremath.clearances(board, [query])
    assert "connectivities" in str(caught.value)


def test_a_connectivity_answer_may_not_carry_clearance_rows(monkeypatch):
    records = [
        ("a", _shape("a", [(0.0, 0.0), (10.0, 0.0)]), 0.0),
        ("b", _shape("b", [(5.0, -1.0), (5.0, 1.0)]), 0.0),
    ]
    document = {
        "schema": measuremath.GEOMETRY_SCHEMA,
        "clearances": [{"queryId": "c0", "a": 0, "b": 1, "distance": 0.0}],
        "connectivities": [{"queryId": "u0", "touching": [[0, 1]]}],
    }
    real = core_reviewmath._run_process
    try:
        core_reviewmath._run_process = lambda argv, payload, timeout: _completed(
            json.dumps(document).encode("utf-8")
        )
        with pytest.raises(core_reviewmath.ReviewMathBackendError) as caught:
            measuremath.touching_pairs(records)
        assert "clearances" in str(caught.value)
        document["clearances"] = "none"
        with pytest.raises(core_reviewmath.ReviewMathBackendError) as caught:
            measuremath.touching_pairs(records)
        assert "not an array" in str(caught.value)
    finally:
        core_reviewmath._run_process = real


def test_the_answer_root_fields_are_closed(monkeypatch, no_python_shapes, stub):
    board, query = _one_query(monkeypatch)
    stub._respond = lambda argv, payload, timeout: _completed(
        stub.answer(
            {
                "schema": measuremath.GEOMETRY_SCHEMA,
                "clearances": [{"queryId": "c0", "a": 0, "b": 1, "distance": 50.0}],
                "connectivities": [],
                "boxes": [],
            }
        )
    )
    with pytest.raises(core_reviewmath.ReviewMathBackendError) as caught:
        measuremath.clearances(board, [query])
    assert "boxes" in str(caught.value)


def test_a_row_count_that_is_not_the_query_count_is_refused(
    monkeypatch, no_python_shapes, stub
):
    board, query = _one_query(monkeypatch)
    _answer_one(stub, clearances=[])
    with pytest.raises(core_reviewmath.ReviewMathBackendError):
        measuremath.clearances(board, [query])


def test_a_broken_batch_is_refused_not_answered_in_python(
    monkeypatch, no_python_shapes, stub
):
    board, query = _one_query(monkeypatch)

    def refuse(argv, payload, timeout):
        return _completed(b"", b'{"schema":"boardwise.cli-result/1","error":{"message":"no"}}', 2)

    stub._respond = refuse
    with pytest.raises(core_reviewmath.ReviewMathBackendError):
        measuremath.clearances(board, [query])

    def timed_out(argv, payload, timeout):
        raise subprocess.TimeoutExpired(argv, timeout)

    stub._respond = timed_out
    with pytest.raises(core_reviewmath.ReviewMathBackendError) as caught:
        measuremath.clearances(board, [query])
    assert "60" in str(caught.value)


def test_a_connectivity_answer_must_keep_the_double_loops_order():
    records = [
        ("a", _shape("a", [(0.0, 0.0), (10.0, 0.0)]), 0.0),
        ("b", _shape("b", [(5.0, -1.0), (5.0, 1.0)]), 0.0),
    ]
    document = {
        "schema": measuremath.GEOMETRY_SCHEMA,
        "connectivities": [{"queryId": "u0", "touching": [[1, 0]]}],
        "clearances": [],
    }
    original = core_reviewmath._run_process
    try:
        core_reviewmath._run_process = lambda argv, payload, timeout: _completed(
            json.dumps(document).encode("utf-8")
        )
        with pytest.raises(core_reviewmath.ReviewMathBackendError):
            measuremath.touching_pairs(records)
        document["connectivities"][0]["touching"] = [[0, 1], [0, 1]]
        with pytest.raises(core_reviewmath.ReviewMathBackendError):
            measuremath.touching_pairs(records)
        document["connectivities"][0]["touching"] = [[3, 4]]
        with pytest.raises(core_reviewmath.ReviewMathBackendError):
            measuremath.touching_pairs(records)
    finally:
        core_reviewmath._run_process = original


# ---------------------------------------------------------------------------
# §8: the kernel against the Python functions, on hand-built shapes
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "case",
    [
        "segment-against-segment",
        "disc-against-segment",
        "stadium-against-stadium",
        "convex-pour-against-track",
        "a-body-in-the-pours-solid-is-unmeasurable",
        "a-body-in-a-void-is-measured-against-the-void-edge",
        "a-cross-layer-pair-is-projected",
        "an-empty-edge-list-measures-nothing",
        "the-same-distance-keeps-the-first-in-b-order",
        "the-same-distance-flips-with-the-b-order",
        "ignore-within-component-drops-the-footprint-pitch",
        "same-layer-only-skips-the-plan-view-crossing",
    ],
)
@requires_rust
def test_hand_built_shapes_answer_exactly_what_the_python_functions_answer(
    monkeypatch, no_python_shapes, case
):
    monkeypatch.setenv("BOARDWISE_RUST_BIN", str(RUST))
    if case == "segment-against-segment":
        a = [_shape("a", [(0.0, 0.0), (100.0, 0.0)], radius=5.0)]
        b = [_shape("b", [(0.0, 30.0), (100.0, 30.0)], radius=5.0)]
    elif case == "disc-against-segment":
        a = [_shape("a", [(0.0, 0.0), (0.0, 0.0)], radius=8.0)]
        b = [_shape("b", [(20.0, 20.0), (120.0, 20.0)], radius=3.0)]
    elif case == "stadium-against-stadium":
        a = [_shape("a", [(-20.0, 0.0), (20.0, 0.0)], radius=20.0)]
        b = [_shape("b", [(-20.0, 70.0), (20.0, 70.0)], radius=20.0)]
    elif case == "convex-pour-against-track":
        a = [_square("a", 0.0, 0.0, is_pour=True)]
        b = [_shape("b", [(150.0, 40.0), (150.0, 60.0)], radius=4.0)]
    elif case == "a-body-in-the-pours-solid-is-unmeasurable":
        a = [_square("a", 0.0, 0.0, is_pour=True)]
        b = [_shape("b", [(50.0, 50.0), (50.0, 50.0)], radius=2.0)]
    elif case == "a-body-in-a-void-is-measured-against-the-void-edge":
        a = [
            _square(
                "a",
                0.0,
                0.0,
                is_pour=True,
                rings=[
                    [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)],
                    [(40.0, 40.0), (60.0, 40.0), (60.0, 60.0), (40.0, 60.0)],
                ],
            )
        ]
        b = [_shape("b", [(50.0, 50.0), (50.0, 50.0)], radius=1.0)]
    elif case == "a-cross-layer-pair-is-projected":
        a = [_shape("a", [(0.0, 0.0), (100.0, 0.0)], radius=2.0, layers=(1,))]
        b = [_shape("b", [(0.0, 25.0), (100.0, 25.0)], radius=2.0, layers=(2,))]
    elif case == "an-empty-edge-list-measures-nothing":
        a = [_shape("a", [(0.0, 0.0), (100.0, 0.0)], radius=1.0)]
        b = [_shape("b", [], radius=1.0)]
    elif case == "the-same-distance-keeps-the-first-in-b-order":
        a = [_shape("a", [(50.0, 50.0), (50.0, 50.0)], radius=1.0)]
        b = [
            _shape("b-left", [(-70.0, 50.0), (40.0, 50.0)], radius=1.0),
            _shape("b-right", [(60.0, 50.0), (170.0, 50.0)], radius=1.0),
        ]
    elif case == "the-same-distance-flips-with-the-b-order":
        a = [_shape("a", [(50.0, 50.0), (50.0, 50.0)], radius=1.0)]
        b = [
            _shape("b-right", [(60.0, 50.0), (170.0, 50.0)], radius=1.0),
            _shape("b-left", [(-70.0, 50.0), (40.0, 50.0)], radius=1.0),
        ]
    elif case == "ignore-within-component-drops-the-footprint-pitch":
        a = [_square("U1.1", 0.0, 0.0, component="U1")]
        b = [
            _square("U1.2", 60.0, 0.0, component="U1"),
            _square("U9.1", 400.0, 0.0, component="U9"),
        ]
        result = _parity(monkeypatch, a, b, ignore=True)
        assert (result.element_a, result.element_b) == ("U1.1", "U9.1")
        pitch = _parity(monkeypatch, a, b)
        assert (pitch.element_a, pitch.element_b) == ("U1.1", "U1.2")
        assert pitch.component_a == pitch.component_b == "U1"
        assert pitch.within_one_footprint and not result.within_one_footprint
        return
    elif case == "same-layer-only-skips-the-plan-view-crossing":
        a = [
            _shape("a-top", [(0.0, 0.0), (100.0, 0.0)], radius=2.0, layers=(2,)),
            _shape("a-side", [(0.0, 60.0), (100.0, 60.0)], radius=2.0, layers=(1,)),
        ]
        b = [_shape("b", [(0.0, 30.0), (100.0, 30.0)], radius=2.0, layers=(1,))]
        plan = _parity(monkeypatch, a, b)
        assert plan.element_a == "a-top" and plan.shared_layer_ids == []
        same = _parity(monkeypatch, a, b, same=True)
        assert same.element_a == "a-side" and same.shared_layer_ids == [1]
        assert same.distance == 26.0 and plan.distance == 26.0
        return
    else:  # pragma: no cover — every case is listed above
        raise AssertionError(case)
    _parity(monkeypatch, a, b)


@requires_rust
def test_a_body_inside_a_void_is_inside_no_solid(monkeypatch, no_python_shapes):
    """The containment disjunct, both ways: solid copper joins, a void does not."""
    monkeypatch.setenv("BOARDWISE_RUST_BIN", str(RUST))
    pour = _square(
        "pour",
        0.0,
        0.0,
        is_pour=True,
        rings=[
            [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)],
            [(40.0, 40.0), (60.0, 40.0), (60.0, 60.0), (40.0, 60.0)],
        ],
    )
    solid = _shape("in-solid", [(10.0, 10.0), (10.0, 10.0)], radius=1.0)
    in_void = _shape("in-void", [(50.0, 50.0), (50.0, 50.0)], radius=1.0)
    records = [("pour", pour, 0.0), ("solid", solid, 0.0), ("void", in_void, 0.0)]
    got = measuremath.touching_pairs(records)
    want = [
        (i, j)
        for i in range(len(records))
        for j in range(i + 1, len(records))
        if records[i][1].bbox is not None
        and records[j][1].bbox is not None
        and _touching(records[i][1], records[j][1])
    ]
    assert got == want == [(0, 1)], (got, want)


@pytest.mark.parametrize(
    "case", ["segments-cross", "pads-apart", "cross-layer", "contained", "empty"]
)
@requires_rust
def test_touching_pairs_answers_exactly_what_the_double_loop_answers(case):
    def records():
        if case == "segments-cross":
            return [
                ("a", _shape("a", [(0.0, 0.0), (100.0, 0.0)], radius=5.0), 0.0),
                ("b", _shape("b", [(50.0, -50.0), (50.0, 50.0)], radius=5.0), 0.0),
            ]
        if case == "pads-apart":
            return [
                ("a", _shape("a", [(-20.0, 0.0), (20.0, 0.0)], radius=20.0), 0.0),
                ("b", _shape("b", [(-20.0, 70.0), (20.0, 70.0)], radius=20.0), 0.0),
            ]
        if case == "cross-layer":
            return [
                ("a", _shape("a", [(0.0, 0.0), (100.0, 0.0)], radius=5.0, layers=(1,)), 0.0),
                ("b", _shape("b", [(0.0, 0.0), (100.0, 0.0)], radius=5.0, layers=(2,)), 0.0),
            ]
        if case == "contained":
            return [
                ("pour", _square("pour", 0.0, 0.0, is_pour=True), 100.0),
                ("pad", _shape("pad", [(50.0, 50.0), (50.0, 50.0)], radius=3.0), 0.0),
            ]
        return [("a", _shape("a", []), 0.0), ("b", _shape("b", []), 0.0)]

    records_ = records()
    got = measuremath.touching_pairs(records_)
    want = [
        (i, j)
        for i in range(len(records_))
        for j in range(i + 1, len(records_))
        if records_[i][1].bbox is not None
        and records_[j][1].bbox is not None
        and _touching(records_[i][1], records_[j][1])
    ]
    assert got == want


# ---------------------------------------------------------------------------
# §1/§8: the public fixture, in both modes
# ---------------------------------------------------------------------------


@requires_rust
def test_the_robot_fixture_keeps_the_six_frozen_clearance_variants(monkeypatch):
    monkeypatch.setenv("BOARDWISE_RUST_BIN", str(RUST))
    monkeypatch.setenv(reviewmath.MODE_ENV, "require")
    from boardwise.parsers.epru import parse_epro2

    board = parse_epro2(FIXTURE)
    queries = [
        measuremath.ClearanceQuery(a, b, same)
        for a, b in SAME_LAYER
        for same in (True, False)
    ]
    results = measuremath.clearances(board, queries)
    assert len(results) == 6
    for (a, b), same_layer in [(pair, same) for pair in SAME_LAYER for same in (True, False)]:
        query = measuremath.ClearanceQuery(a, b, same_layer)
        got = results[query]
        want = net_clearance(board, a, b, same_layer_only=same_layer)
        assert got is not None and want is not None
        assert got.distance == want.distance
        assert (got.element_a, got.element_b) == (want.element_a, want.element_b)
        assert got.overlapping == want.overlapping
        assert got.shared_layer_ids == want.shared_layer_ids
        assert got.element_a_detail == want.element_a_detail
        assert got.element_b_detail == want.element_b_detail
        assert got.distance == (SAME_LAYER if same_layer else PLAN_VIEW)[(a, b)]


@requires_rust
def test_the_robot_fixture_pours_one_island_of_295_members(monkeypatch):
    monkeypatch.setenv("BOARDWISE_RUST_BIN", str(RUST))
    from boardwise.parsers.epru import parse_epro2

    board = parse_epro2(FIXTURE)
    monkeypatch.setenv(reviewmath.MODE_ENV, "off")
    off = pour_connectivity(board, "GND")
    monkeypatch.setenv(reviewmath.MODE_ENV, "require")
    require = pour_connectivity(board, "GND")
    assert off == require
    assert require.island_count == 1
    assert len(require.islands[0].element_ids) == GND_MEMBERS
    assert require.islands[0].area == GND_AREA
    assert require.islands[0].layer_ids == GND_LAYERS


@requires_rust
def test_the_robot_fixture_keeps_the_frozen_finding_sha_with_off(monkeypatch):
    """The Finding+section digest, with the rules driven in Python (621D7 §5).

    The four-variant document assertions that used to ride on this run live in
    :func:`test_the_four_variants_of_the_three_pairs_are_one_document` below: since
    621D7 ``VoltageSpacing.check`` no longer asks the ``geometry`` command at all
    (its one ``rule`` batch carries those variants), so they are pinned where the
    geometry domain is still consumed directly.
    """
    intent = DesignIntent.load(INTENT_PATH)
    model, _ = cli._load_model(FIXTURE, view="schematic")
    monkeypatch.setenv(reviewmath.MODE_ENV, "off")
    monkeypatch.setenv("BOARDWISE_RUST_BIN", "/nonexistent/boardwise-cli")
    seen: list[str] = []

    def boom(argv, payload, timeout, _seen=seen):
        _seen.append(argv[1])
        raise AssertionError("off starts no Rust process at all")

    monkeypatch.setattr(core_reviewmath, "_run_process", boom)
    findings, section = run_pcb_review(
        FIXTURE, model=model, intent=intent, rules=[VoltageSpacing()]
    )
    digest = hashlib.sha256(
        canonical_bytes(_robot_payload(findings, section, model, intent))
    ).hexdigest()
    assert digest == ROBOT_SHA256, digest
    assert section["rules_errored"] == []
    assert seen == []


@requires_rust
def test_the_four_variants_of_the_three_pairs_are_one_document(monkeypatch):
    """Three net pairs × four variants, one ``geometry`` batch, 429 shape records."""
    monkeypatch.setenv("BOARDWISE_RUST_BIN", str(RUST))
    monkeypatch.setenv(reviewmath.MODE_ENV, "require")
    from boardwise.parsers.epru import parse_epro2

    board = parse_epro2(FIXTURE)
    queries = [
        measuremath.ClearanceQuery(a, b, same_layer, ignore)
        for a, b in SAME_LAYER
        for same_layer in (True, False)
        for ignore in (False, True)
    ]
    seen: list[dict] = []
    real_run = core_reviewmath._run_process

    def counting(argv, payload, timeout, _real=real_run, _seen=seen):
        _seen.append(
            {"argv": list(argv), "request": json.loads(payload.decode("utf-8"))}
        )
        return _real(argv, payload, timeout)

    monkeypatch.setattr(core_reviewmath, "_run_process", counting)
    try:
        results = measuremath.clearances(board, queries)
    finally:
        monkeypatch.setattr(core_reviewmath, "_run_process", real_run)
    assert len(results) == 12
    assert len(seen) == 1, seen
    assert seen[0]["argv"][1] == measuremath.GEOMETRY_COMMAND
    rows = seen[0]["request"]["clearances"]
    assert len(rows) == 12, "3 net pairs × 4 variants, one batch"
    assert {row["sameLayerOnly"] for row in rows} == {True, False}
    assert {row["ignoreWithinComponent"] for row in rows} == {True, False}
    assert len(seen[0]["request"]["shapes"]) == 295 + 97 + 37


# ---------------------------------------------------------------------------
# §6: one batch per call, and no batch at all when `off`
# ---------------------------------------------------------------------------


def _pitch_board():
    """``U1``'s own two pads 2 mil apart (a 4 mil band), and a far external pad."""
    return _board(
        [
            _pad("U1", "1", x=0.0, y=0.0, net="+24V"),
            _pad("U1", "2", x=42.0, y=0.0, net="GND"),
            _pad("U9", "1", x=400.0, y=0.0, net="GND"),
        ],
        [],
    )


def _pitch_ctx():
    return _ctx(_pitch_board(), None, _rails(("+24V", "24V")))




def test_off_starts_no_rust_process_for_either_consumer(monkeypatch):
    monkeypatch.setenv(reviewmath.MODE_ENV, "off")

    def boom(*args, **kwargs):
        raise AssertionError("off must not resolve a binary or start a process")

    monkeypatch.setattr(core_reviewmath, "_run_process", boom)
    monkeypatch.setattr(core_reviewmath, "resolve_binary", boom)
    findings = VoltageSpacing().check(_pitch_ctx())
    assert [finding.severity for finding in findings] == ["INFO"]
    board = _board(
        [
            _pad("J1", "1", x=0.0, y=0.0, net="GND"),
            _pad("J2", "1", x=30.0, y=0.0, net="GND"),
        ],
        [],
    )
    assert pour_connectivity(board, "GND").island_count == 1


def test_a_missing_binary_is_a_named_refusal_not_a_python_answer(monkeypatch):
    monkeypatch.setenv(reviewmath.MODE_ENV, "require")
    monkeypatch.setenv("BOARDWISE_RUST_BIN", "/nonexistent/boardwise-cli")
    board = _board(
        [
            _pad("J1", "1", x=0.0, y=0.0, net="GND"),
            _pad("J2", "1", x=42.0, y=0.0, net="GND"),
        ],
        [],
    )
    with pytest.raises(core_reviewmath.ReviewMathBackendError):
        pour_connectivity(board, "GND")


def test_pour_connectivity_propagates_a_backend_refusal(monkeypatch):
    monkeypatch.setenv(reviewmath.MODE_ENV, "require")

    def refuse(argv, payload, timeout):
        return _completed(b"", b'{"schema":"boardwise.cli-result/1","error":{"message":"no"}}', 2)

    monkeypatch.setattr(core_reviewmath, "_run_process", refuse)
    board = _board(
        [
            _pad("J1", "1", x=0.0, y=0.0, net="GND"),
            _pad("J2", "1", x=42.0, y=0.0, net="GND"),
        ],
        [],
    )
    with pytest.raises(core_reviewmath.ReviewMathBackendError):
        pour_connectivity(board, "GND")


def test_a_backend_failure_is_one_named_broken_rule(monkeypatch):
    from boardwise.engines.review import _run_rules

    monkeypatch.setenv(reviewmath.MODE_ENV, "require")

    def refuse(argv, payload, timeout):
        raise OSError("no such binary")

    monkeypatch.setattr(core_reviewmath, "_run_process", refuse)
    monkeypatch.setattr(
        core_reviewmath, "resolve_binary", lambda environ=None: Path("boardwise-cli")
    )
    collector: list[str] = []
    findings = _run_rules(_pitch_ctx(), [VoltageSpacing()], rules_errored=collector)
    assert findings == []
    assert collector == ["pcb-voltage-spacing"]
