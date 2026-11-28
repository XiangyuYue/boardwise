"""The Rust copper-geometry backend, as the two consumers ask for it (621D1).

**One document, one process, two readings.** ``pcb-voltage-spacing`` asks 「how
close do these nets come」 and ``core.measure.pour_connectivity`` asks 「which of
this net's copper bodies meet」. Both questions are the *same* arithmetic — the
capsule distance, the solid containment and the touching test of
:mod:`boardwise.core.measure` — so 621D1 put that arithmetic behind one
``boardwise-cli geometry`` process instead of one process per net pair or per
shape pair:

```text
clearance_document  → every priced net pair × 4 variants → the `clearances` half
pour_connectivity   → the net's shape records              → one `connectivities` batch
```

621D7 took the first half one step further: the rule that asks the question now
sends its own ``rule`` document (:mod:`boardwise.core.rulejson`) built from
:func:`clearance_document`, so the shape walk below is still the one fact source
both documents read.

This module owns the **document** and the **answer's identity**: how a
:class:`~boardwise.core.measure._Shape` becomes a ``rings``/``radius`` record
(Rust rebuilds every box, witness and sorted edge from it — it trusts no
precomputed value), the closed root/row field lists, the two index directions,
the finite/null typing of every number, and how a row becomes a
:class:`~boardwise.core.measure.ClearanceResult`. The process discipline — the
mode switch, the binary, the byte/query limits, the timeout, the exit code and
the JSON — is :mod:`boardwise.core.reviewmath`'s (621D1 §2), the shared module
this one hands its own ``_run_process``/``resolve_binary`` equivalents.

**Python stays the authority for identity.** A clearance row answers with two
**document shape indices** and one distance; the labels, the shared layer
intersection, the placements and the ``overlapping`` reading are rebuilt here
from the same ``_Shape`` objects the document was built from, so the Rust kernel
never learns what a net, a pad or a footprint is. ``overlapping`` is the returned
distance read back (``0.0`` on a shared layer), which is the exact test
:func:`~boardwise.core.measure._overlapping` performs — recomputing it in Python
would re-run the very measurement the process was started to do.

**No fallback, ever.** Every refusal — a document the kernel rejects, a row with
the wrong ``queryId``, an index outside the list its query stated, a non-finite
or non-numeric distance, a pair that is not ``[i, j]`` with ``i < j``, a
``touching`` list out of the original double-loop's order — raises
:class:`~boardwise.core.reviewmath.ReviewMathBackendError`. The engine records
that as one *named* broken rule (``rules_errored``); it never gets a Python
number dressed as a Rust one.

**The limits are the contract's.** At most :data:`MAX_OUTPUT_QUERIES` output
queries, :data:`MAX_INPUT_BYTES` of request and :data:`PROCESS_TIMEOUT_S` seconds
of process — and, separately, at most :data:`MAX_INTERNAL_PAIRS` **candidate
pairs**, counted as ``len(a)·len(b)`` per clearance query plus ``n(n−1)/2`` per
connectivity query and refused here, in Python, *before* the process starts (the
kernel refuses the same sum on its side). ROBOT's four-variant batch is 172 476
candidates, well under the cap.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
import math
from typing import NamedTuple

from . import reviewmath as core

#: The document's schema tag, both directions (§3).
GEOMETRY_SCHEMA = "boardwise.review-geometry/1"
#: The internal subcommand that answers it (§4).
GEOMETRY_COMMAND = "geometry"
#: The most output queries one batch may carry (§4).
MAX_OUTPUT_QUERIES = core.MAX_ITEMS
#: The most request bytes one geometry batch may carry (§4).
MAX_INPUT_BYTES = 64 * 1024 * 1024
#: How long one geometry batch may take before it is refused (§4).
PROCESS_TIMEOUT_S = 60.0
#: The most candidate pairs one batch may ask about (§4).
MAX_INTERNAL_PAIRS = 16_000_000

#: The document `name` a clearance batch states (the rule that asked).
CLEARANCE_NAME = "pcb-voltage-spacing"
#: The document `name` a connectivity batch states.
CONNECTIVITY_NAME = "pcb-pour-connectivity"

#: The row fields a clearance answer may carry, and no others (§3).
CLEARANCE_ROW_FIELDS = frozenset({"queryId", "a", "b", "distance"})
#: The row fields a connectivity answer may carry, and no others (§3).
CONNECTIVITY_ROW_FIELDS = frozenset({"queryId", "touching"})
#: The answer's root fields, and no others (§3).
RESULT_ROOT_FIELDS = frozenset({"schema", "clearances", "connectivities"})

#: The one refusal every backend failure travels as (shared, 621D1 §2).
ReviewMathBackendError = core.ReviewMathBackendError


class ClearanceQuery(NamedTuple):
    """One clearance question: two nets and the two filters of §3.

    A ``NamedTuple`` on purpose — the tuple *is* the four fields in the order
    ``(netA, netB, sameLayerOnly, ignoreWithinComponent)`` the batch is keyed by,
    so a caller and its test can spell the same question either way and get one
    dictionary entry: the four variants of one net pair are four distinct,
    hashable keys.
    """

    net_a: str
    net_b: str
    same_layer_only: bool = False
    ignore_within_component: bool = False


class ClearanceDocument(NamedTuple):
    """One clearance batch's parts, before a consumer assembles its own root.

    ``shapes``/``clearances`` are the §3 arrays exactly as they travel;
    ``plan`` is the same questions beside the two index lists each one asked
    about (the range every returned shape index must fall in); ``records`` is the
    net → ``_Shape`` list those indices point into, so a row can be read back as
    a :class:`~boardwise.core.measure.ClearanceResult` without rebuilding a
    shape. 621D7's rule document is built from this and never from a second walk.
    """

    shapes: list[dict[str, object]]
    clearances: list[dict[str, object]]
    plan: list[tuple[ClearanceQuery, list[int], list[int]]]
    records: dict[str, list]


def backend_mode(environ: object | None = None) -> str:
    """``'off'``, ``'auto'`` or ``'require'`` — the shared switch, by alias."""
    return core.backend_mode(environ)


#: The shared ``auto`` fallback (621E2), by alias: a geometry slice falls back
#: exactly the way a review-math one does.
rust_or_python = core.rust_or_python


def resolve_binary(environ: object | None = None) -> object:
    """The binary the shared resolver picks, by this module's name."""
    return core.resolve_binary(environ)


def shape_payload(shape) -> dict[str, object]:
    """One ``_Shape`` as a §3 record, read through ``_shape_rings``.

    ``rings`` is the copper-presence view the measurement uses — ``[outline,
    void…]`` for a ringed pour, the single ``points`` outline for everything else
    (issue #88A) — so a pour is measured on its arcs-expanded rings and its voids
    without this module inventing a second reading of the same shape. The
    identity of the shape (label, kind, pin, placement) deliberately stays out:
    ``component`` is the one business fact the kernel needs
    (``ignoreWithinComponent``), and everything else is rebuilt from the Python
    side of the same objects.
    """
    source = _measure()
    rings = source._shape_rings(shape)
    return {
        "radius": float(shape.radius),
        "layers": sorted(int(layer) for layer in shape.layers),
        "component": str(shape.component),
        "isPour": bool(shape.is_pour),
        "rings": [[[float(point.x), float(point.y)] for point in ring] for ring in rings],
    }


def clearance_document(
    board, queries: Iterable[ClearanceQuery | Sequence]
) -> ClearanceDocument:
    """Every clearance ``queries`` states, as a §3 document's parts, and no process.

    This is the **shape-building half** of :func:`clearances`, split out by 621D7
    so that a second document over the same net pairs (the ``rule`` batch of
    :mod:`boardwise.core.rulejson`) is built from this one walk instead of a
    second copy of it: a net's records are built once (``_net_shapes``, the same
    records ``net_clearance`` reads), every query states the two index lists it
    measures between, and the document's shape array is the concatenation of
    those record lists.

    The caller assembles the root (the geometry domain adds ``connectivities``,
    the rule domain its ``nets``/``pairs``), runs it, and reads the answer back
    with :func:`_clearance_result` over the ``records`` returned here — the two
    consumers differ in what they *ask*, never in how a record is built or how a
    row is read. A net paired with itself asks for no measurement
    (``net_clearance`` refuses one too) and contributes no shapes, so it costs an
    empty row and no work.
    """
    source = _measure()
    wanted = _unique(queries)

    shapes: list[dict[str, object]] = []
    indices: dict[str, list[int]] = {}
    records: dict[str, list] = {}

    def shape_indices(net: str) -> list[int]:
        if net not in indices:
            built = [
                shape
                for shape in source._net_shapes(board, board.net(net))
                if _has_edges(shape)
            ]
            records[net] = built
            start = len(shapes)
            indices[net] = list(range(start, start + len(built)))
            shapes.extend(shape_payload(shape) for shape in built)
        return indices[net]

    plan: list[tuple[ClearanceQuery, list[int], list[int]]] = []
    for query in wanted:
        if query.net_a == query.net_b:
            plan.append((query, [], []))
        else:
            plan.append(
                (query, shape_indices(query.net_a), shape_indices(query.net_b))
            )
    _refuse_internal_pairs(
        [len(a) * len(b) for _, a, b in plan], "clearance"
    )
    return ClearanceDocument(
        shapes=shapes,
        clearances=[
            {
                "queryId": f"c{index}",
                "a": list(a),
                "b": list(b),
                "sameLayerOnly": bool(query.same_layer_only),
                "ignoreWithinComponent": bool(query.ignore_within_component),
            }
            for index, (query, a, b) in enumerate(plan)
        ],
        plan=plan,
        records=records,
    )


def clearances(
    board,
    queries: Iterable[ClearanceQuery | Sequence],
    *,
    environ: object | None = None,
    process: core.ProcessCall | None = None,
    resolver: core.Resolver | None = None,
) -> dict[ClearanceQuery, object | None]:
    """Every clearance ``queries`` states, in **one** process.

    Each net's shape records are built **once** (:func:`_net_shapes`, the same
    records ``net_clearance`` reads) and shared by every query that names the
    net, so the four variants of a net pair cost one document and one process,
    not four. The document's shape array is the concatenation of those record
    lists; every query states the two index lists it measures between.
    :func:`clearance_document` owns that half; this function owns the process and
    the reading.

    The answer is keyed by the query itself: ``None`` where the kernel measured
    nothing (an empty list, or a net pair whose every candidate is unmeasurable
    pour containment — §3's three nulls), a rebuilt
    :class:`~boardwise.core.measure.ClearanceResult` otherwise, carrying the
    closest pair's labels, placements, shared layers and ``overlapping`` read
    exactly as :func:`~boardwise.core.measure.net_clearance` reads them.

    A net paired with itself asks for no measurement (``net_clearance`` refuses
    one too) and contributes no shapes, so it costs an empty row and no work.
    """
    built = clearance_document(board, queries)
    if not built.plan:
        return {}

    plan = built.plan
    records = built.records
    document = {
        "schema": GEOMETRY_SCHEMA,
        "name": CLEARANCE_NAME,
        "shapes": built.shapes,
        "clearances": built.clearances,
        "connectivities": [],
    }
    answer = _run(
        document,
        item_ids=[f"c{index}" for index in range(len(plan))],
        environ=environ,
        process=process,
        resolver=resolver,
    )
    rows = _rows(answer, "clearances", "c", len(plan))
    results: dict[ClearanceQuery, object | None] = {}
    for (query, a, b), row in zip(plan, rows, strict=True):
        results[query] = _clearance_result(
            _measure(), query, records, a, b, row
        )
    return results


def touching_pairs(
    shapes_with_ids: Iterable,
    *,
    environ: object | None = None,
    process: core.ProcessCall | None = None,
    resolver: core.Resolver | None = None,
) -> list[tuple[int, int]]:
    """The touching pairs of these records, in **one** process.

    ``shapes_with_ids`` is ``pour_connectivity``'s own record list
    (``(element_id, _Shape, area)``), so the batch is built from the records the
    caller already has — never rebuilt, never one process per pair. The answer
    is ``(i, j)`` index pairs into that list, in the original double loop's
    order (``i`` ascending, then ``j``), which is exactly what replays into the
    same union-find: a pair the Python loop would not have unioned is refused
    rather than silently added, and a pair order the loop could not produce is
    refused rather than silently reordered.
    """
    records = list(shapes_with_ids)
    keep = [index for index, record in enumerate(records) if _has_edges(record[1])]
    count = len(keep)
    if count < 2:
        return []
    _refuse_internal_pairs([count * (count - 1) // 2], "connectivity")
    document = {
        "schema": GEOMETRY_SCHEMA,
        "name": CONNECTIVITY_NAME,
        "shapes": [shape_payload(records[index][1]) for index in keep],
        "clearances": [],
        "connectivities": [
            {"queryId": "u0", "shapes": list(range(count))},
        ],
    }
    answer = _run(
        document, item_ids=["u0"], environ=environ, process=process, resolver=resolver
    )
    rows = _rows(answer, "connectivities", "u", 1)
    return [(keep[i], keep[j]) for i, j in _touching_list(rows[0], count)]


# ---------------------------------------------------------------------------
# the answer, row by row
# ---------------------------------------------------------------------------


def _measure():
    """The geometry module this one documents, imported lazily.

    :mod:`boardwise.core.measure` imports this module, so the direction cannot be
    a module-level import on both sides; the dependency is real and one-way (this
    module reads ``_Shape``/``ClearanceResult``/``_element_identity`` from it) and
    resolving it at call time is what keeps the pair importable in either order.
    """
    from . import measure

    return measure


def _unique(queries: Iterable[ClearanceQuery | Sequence]) -> list[ClearanceQuery]:
    """The queries as :class:`ClearanceQuery`, first occurrence wins, order kept."""
    seen: dict[ClearanceQuery, None] = {}
    for query in queries:
        seen.setdefault(ClearanceQuery(*query), None)
    return list(seen)


def _has_edges(shape) -> bool:
    """Whether a shape has any copper to measure at all.

    A shape whose every ring is empty has no box and no edges: the Python pair
    loops skip it (``if bi is None or bj is None: continue``), so it takes part
    in no pair and is left out of the document rather than handed to a kernel
    that would be right to refuse an empty edge set. It keeps its place in the
    caller's record list either way — the indices this module returns are mapped
    back to those records.
    """
    return shape.bbox is not None


def _refuse_internal_pairs(counts: Sequence[int], kind: str) -> None:
    """Refuse a batch over :data:`MAX_INTERNAL_PAIRS` before it is serialised."""
    total = sum(int(count) for count in counts)
    if total > MAX_INTERNAL_PAIRS:
        raise ReviewMathBackendError(
            f"a {GEOMETRY_COMMAND} {kind} batch asks to measure {total} candidate "
            f"pairs, over the {MAX_INTERNAL_PAIRS} limit; the batch is refused "
            f"whole rather than split, truncated or answered in Python"
        )


def _run(
    document: Mapping[str, object],
    *,
    item_ids: Sequence[str],
    environ: object | None,
    process: core.ProcessCall | None,
    resolver: core.Resolver | None,
) -> object:
    """The one call: the shared discipline, this module's command and limits."""
    return core.run_document(
        document,
        command=GEOMETRY_COMMAND,
        environ=environ,
        process=core._run_process if process is None else process,
        resolver=core.resolve_binary if resolver is None else resolver,
        item_ids=item_ids,
        max_items=MAX_OUTPUT_QUERIES,
        max_input_bytes=MAX_INPUT_BYTES,
        timeout=PROCESS_TIMEOUT_S,
    )


def _refusal(message: str) -> ReviewMathBackendError:
    """One refusal sentence, naming the document that produced it."""
    return ReviewMathBackendError(f"the Rust {GEOMETRY_COMMAND} answer {message}")


def _object(value: object, where: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise _refusal(f"states {where} as {type(value).__name__}, not an object")
    return value


def _only_fields(row: Mapping[str, object], allowed: frozenset, where: str) -> None:
    extra = sorted(str(key) for key in row if key not in allowed)
    missing = sorted(str(key) for key in allowed if key not in row)
    if extra:
        raise _refusal(f"states {where} field(s) {extra}, which the schema does not carry")
    if missing:
        raise _refusal(f"states {where} without field(s) {missing}")


def _rows(answer: object, key: str, prefix: str, count: int) -> list[Mapping[str, object]]:
    """The ``key`` rows of one answer, in the order the batch asked for them.

    The identity check is exact and positional: ``c0``…``c{n−1}`` (or ``u0``) in
    document order, each once. An answer that echoes the wrong ids, repeats one,
    answers a different number of rows or reorders them is a refusal — the
    caller looks its result up by query, and a set-level check would let one
    question answer with another's number.

    **The other reading must be empty.** One batch asks one kind of question (a
    clearance batch sends ``connectivities: []``, a connectivity batch sends
    ``clearances: []``), so a non-empty answer in the array this call did not ask
    about is a refusal, not something to ignore: it is either an answer to
    questions nobody asked or a document/kernel mix-up, and both would leave the
    caller believing it had seen every number the kernel produced.
    """
    root = _object(answer, "the document root")
    _only_fields(root, RESULT_ROOT_FIELDS, "the document root")
    if root["schema"] != GEOMETRY_SCHEMA:
        raise _refusal(
            f"states schema {root['schema']!r}, not the {GEOMETRY_SCHEMA!r} it was asked for"
        )
    other = "connectivities" if key == "clearances" else "clearances"
    unasked = root[other]
    if not isinstance(unasked, list):
        raise _refusal(f"states {other} as {type(unasked).__name__}, not an array")
    if unasked:
        raise _refusal(
            f"states {len(unasked)} {other} row(s) for a batch that asked for none; "
            "one batch asks one kind of question"
        )
    raw = root[key]
    if not isinstance(raw, list):
        raise _refusal(f"states {key} as {type(raw).__name__}, not an array")
    if len(raw) != count:
        raise _refusal(
            f"states {len(raw)} {key} row(s) for the {count} queried; every question "
            "must be answered exactly once"
        )
    allowed = CLEARANCE_ROW_FIELDS if key == "clearances" else CONNECTIVITY_ROW_FIELDS
    where = "clearances" if key == "clearances" else "connectivities"
    rows: list[Mapping[str, object]] = []
    for index, value in enumerate(raw):
        row = _object(value, f"{where}[{index}]")
        _only_fields(row, allowed, f"{where}[{index}]")
        expected = f"{prefix}{index}"
        if row["queryId"] != expected:
            raise _refusal(
                f"states {where}[{index}].queryId {row['queryId']!r}, not the "
                f"{expected!r} it was asked for"
            )
        rows.append(row)
    return rows


def _index(value: object, allowed: Sequence[int] | range, where: str) -> int:
    """One shape index: an integer, and one of the indices its query stated."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise _refusal(f"states {where} as {value!r} ({type(value).__name__}), not an index")
    if value not in allowed:
        named = (
            f"0..{len(allowed) - 1}"
            if isinstance(allowed, range)
            else f"{list(allowed)}"
        )
        raise _refusal(
            f"states {where} = {value}, which is not one of the shape indices its "
            f"query named ({named})"
        )
    return value


def _distance(value: object, where: str) -> float:
    """One distance: a **JSON float**, and a finite one.

    ``isinstance(value, float)`` on purpose, not ``(int, float)``: §3's row states
    ``distance`` as a float, the kernel's every answer is one, and an integer here
    means the document or the kernel changed the number's type — which a caller
    (and a differential) would then be comparing across types. ``bool`` is not a
    float either, and a Python ``int`` that happens to equal the right number is
    still a refusal rather than a silent widening: ``null`` never reaches this
    function (it is §3's unmeasurable row) and a string or an array is refused by
    the same test.
    """
    if not isinstance(value, float) or isinstance(value, bool):
        raise _refusal(
            f"states {where} as {value!r} ({type(value).__name__}), not a JSON float"
        )
    if not math.isfinite(value):
        raise _refusal(f"states {where} = {value!r}, which is not a finite distance")
    return value


def _clearance_result(
    source,
    query: ClearanceQuery,
    records: Mapping[str, list],
    a_indices: Sequence[int],
    b_indices: Sequence[int],
    row: Mapping[str, object],
) -> object | None:
    """One row as a :class:`~boardwise.core.measure.ClearanceResult`, or ``None``.

    §3's three nulls are one answer: nothing measurable. Any other mixture —
    a null distance beside an index, an index beside a null distance — is a
    refusal, because a caller cannot tell which half of such a row to trust.
    """
    index_a, index_b, distance = row["a"], row["b"], row["distance"]
    if distance is None:
        if index_a is not None or index_b is not None:
            raise _refusal(
                f"states clearance {row['queryId']!r} with a null distance but a "
                f"shape index ({index_a!r}, {index_b!r}); an unmeasurable pair has all three null"
            )
        return None
    if index_a is None or index_b is None:
        raise _refusal(
            f"states clearance {row['queryId']!r} with a distance {distance!r} but "
            f"no closest pair ({index_a!r}, {index_b!r})"
        )
    found = _index(index_a, a_indices, f"clearances[{row['queryId']}].a")
    other = _index(index_b, b_indices, f"clearances[{row['queryId']}].b")
    gap = _distance(distance, f"clearances[{row['queryId']}].distance")
    shape_a = _shape_at(records, query.net_a, found, a_indices)
    shape_b = _shape_at(records, query.net_b, other, b_indices)
    shared = sorted(shape_a.layers & shape_b.layers)
    return source.ClearanceResult(
        net_a=query.net_a,
        net_b=query.net_b,
        distance=gap,
        element_a=shape_a.label,
        element_b=shape_b.label,
        # `_overlapping` is `shared layer and capsule distance == 0.0`; the row's
        # distance *is* that capsule distance for this pair, so reading it back
        # is the same test without re-running the measurement in Python.
        overlapping=bool(shared) and gap == 0.0,
        shared_layer_ids=shared,
        component_a=shape_a.component,
        component_b=shape_b.component,
        element_a_detail=source._element_identity(shape_a),
        element_b_detail=source._element_identity(shape_b),
    )


def _shape_at(records: Mapping[str, list], net: str, index: int, indices: Sequence[int]):
    """The ``_Shape`` a document index names, from the records built for it."""
    shapes = records.get(net)
    if shapes is None:  # pragma: no cover — every index came from a net's records
        raise _refusal(f"states an index {index} for net {net!r}, which has no shapes")
    return shapes[indices.index(index)]


def _touching_list(row: Mapping[str, object], count: int) -> list[tuple[int, int]]:
    """One connectivity row as ``(i, j)`` pairs in the original loop's order."""
    raw = row["touching"]
    if not isinstance(raw, list):
        raise _refusal(
            f"states connectivities[{row['queryId']}].touching as "
            f"{type(raw).__name__}, not an array"
        )
    pairs: list[tuple[int, int]] = []
    previous: tuple[int, int] | None = None
    for position, value in enumerate(raw):
        where = f"connectivities[{row['queryId']}].touching[{position}]"
        if not isinstance(value, list) or len(value) != 2:
            raise _refusal(f"states {where} as {value!r}, not a [i, j] pair")
        first = _index(value[0], range(count), f"{where}[0]")
        second = _index(value[1], range(count), f"{where}[1]")
        if first >= second:
            raise _refusal(
                f"states {where} as ({first}, {second}); the double loop this batch "
                "replays only ever asks i < j"
            )
        if previous is not None and (first, second) <= previous:
            raise _refusal(
                f"states {where} as ({first}, {second}) after {previous}; the pairs "
                "must keep the double loop's ascending order and appear once"
            )
        previous = (first, second)
        pairs.append((first, second))
    return pairs


__all__ = [
    "CLEARANCE_NAME",
    "CLEARANCE_ROW_FIELDS",
    "CONNECTIVITY_NAME",
    "CONNECTIVITY_ROW_FIELDS",
    "ClearanceDocument",
    "ClearanceQuery",
    "GEOMETRY_COMMAND",
    "GEOMETRY_SCHEMA",
    "MAX_INPUT_BYTES",
    "MAX_INTERNAL_PAIRS",
    "MAX_OUTPUT_QUERIES",
    "PROCESS_TIMEOUT_S",
    "RESULT_ROOT_FIELDS",
    "ReviewMathBackendError",
    "backend_mode",
    "clearance_document",
    "clearances",
    "resolve_binary",
    "rust_or_python",
    "shape_payload",
    "touching_pairs",
]
