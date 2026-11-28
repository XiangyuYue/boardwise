"""The ``rule`` document: one process answers a whole rule, Python renders it (621D7).

``pcb-voltage-spacing`` used to ask the Rust core two batches per ``check`` — the
required spacings (621C's ``review-math``) and the four clearance variants of
every net pair (621D1's ``geometry``) — and then judge each pair itself. 621D7
collapses both into **one** ``boardwise-cli rule`` process whose rows carry the
whole §2 judgement:

```text
check()  → shapes from measuremath.clearance_document → one `rule` document
         ← one row per net pair: verdict, severity, judged volts, required mil,
           the selected reading and (for a footprint pitch) the external one
```

**Python keeps the pen.** The verdict order, the exemptions, the pitch reading
and every word of the Finding stay in :mod:`boardwise.rules.pcb.ipc`; this module
owns the **document** and the **answer's identity**: the closed field lists, the
``queryId`` correspondence in both directions, the verdict/severity vocabulary,
§3's three-null reading, the index ranges each pair's reading must fall in, and
the rebuild of a row's numbers as the
:class:`~boardwise.core.measure.ClearanceResult` the Python path would have
measured — read back from the row's own distance through
:func:`boardwise.core.measuremath._clearance_result`, never recomputed.

**The document is built from the geometry domain's own walk.** ``shapes`` and
``clearances`` are :func:`boardwise.core.measuremath.clearance_document`'s
arrays — the same records, the same index space, the same four variants — so the
two documents cannot disagree about what a shape is. The pairs' four
``queryId``s are written out explicitly (no positional convention), and ``nets``
carries ``isGround`` because the ground-net predicate is Python's
(:func:`boardwise.core.model.is_ground_net`) and not something a board file
answers.

**No fallback, ever.** Every refusal — a document the kernel rejects, a row out
of order, an unknown verdict or severity, a required spacing a verdict cannot
carry, a reading outside its pair's index range, a mixed null, a non-finite
distance — raises :class:`boardwise.core.reviewmath.ReviewMathBackendError`,
which the engine records as one *named* broken rule. A row is never repaired,
widened or re-judged in Python; ``off`` never reaches this module at all.

The process discipline (mode, binary, bytes, timeout, exit code, JSON) is
:mod:`boardwise.core.reviewmath`'s, as it is for every other subcommand; the
limits are §3's: at most :data:`MAX_OUTPUT_QUERIES` pairs, at most
:data:`MAX_CLEARANCES` clearance queries (four per pair — the geometry kernel's
own cap, refused here before the process starts), :data:`MAX_INPUT_BYTES` of
request and :data:`PROCESS_TIMEOUT_S` seconds.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import math
from typing import NamedTuple

from . import measuremath
from . import reviewmath as core
from .measuremath import ClearanceQuery
from .model import is_ground_net

#: The document's tag, both directions (§3).
RULE_SCHEMA = "boardwise.review-rule/1"
#: The internal subcommand that answers it (§3).
RULE_COMMAND = "rule"
#: The one ``name`` this build states (§3).
VOLTAGE_SPACING_NAME = "pcb-voltage-spacing"

#: The most net pairs one rule batch may carry (§3).
MAX_OUTPUT_QUERIES = core.MAX_ITEMS
#: The most clearance queries one rule batch may state (§3: four per pair).
MAX_CLEARANCES = core.MAX_ITEMS
#: The most request bytes one rule batch may carry (§3).
MAX_INPUT_BYTES = 64 * 1024 * 1024
#: How long one rule batch may take before it is refused (§3).
PROCESS_TIMEOUT_S = 60.0

#: The fields one answer row carries, and no others (§3).
PAIR_ROW_FIELDS = frozenset(
    {
        "queryId",
        "verdict",
        "severity",
        "sameNominal",
        "judgedVolts",
        "requiredMil",
        "measured",
        "pitch",
        "external",
    }
)
#: The fields one reading carries, and no others (§3, measuremath's own row).
READING_FIELDS = frozenset({"a", "b", "distance"})
#: The answer's root fields, and no others (§3).
RESULT_ROOT_FIELDS = frozenset({"schema", "name", "pairs"})

#: The five exits of §2's judgement order, and nothing else (§3).
VERDICTS = (
    "exempt_one_node",
    "unmeasurable",
    "band_unknown",
    "pass",
    "shortfall",
)
#: The verdicts that produce no Finding at all — §2.2/§2.3/§2.6's silences.
SILENT_VERDICTS = ("exempt_one_node", "unmeasurable", "pass")
#: The two severities a reported pair may carry.
SEVERITIES = ("WARN", "INFO")
#: The verdicts whose row must state the quantity the table was asked about.
JUDGED_VERDICTS = ("band_unknown", "pass", "shortfall")
#: The verdicts whose row must state the number the band gave.
REQUIRED_VERDICTS = ("pass", "shortfall")

#: The four clearances of one net pair, in the order the pair's ids name them.
VARIANTS: tuple[tuple[str, bool, bool], ...] = (
    ("sameLayer", True, False),
    ("sameLayerIgnore", True, True),
    ("planView", False, False),
    ("planViewIgnore", False, True),
)

#: The one refusal every backend failure travels as (shared, 621D1 §2).
ReviewMathBackendError = core.ReviewMathBackendError


class PairRow(NamedTuple):
    """One net pair's judgement, as the rule answered it and Python reads it back.

    ``verdict``/``severity``/``judged_volts``/``required_mil``/``pitch`` are the
    kernel's statement (§2's judgement order ending at one of five exits);
    ``measured``/``external`` are **rebuilt** here from the row's own distance and
    shape indices, so a renderer reads the same
    :class:`~boardwise.core.measure.ClearanceResult` in both modes.
    """

    query_id: str
    verdict: str
    severity: str | None
    same_nominal: bool
    judged_volts: float | None
    required_mil: float | None
    measured: object | None
    external: object | None
    pitch: bool


def voltage_spacing(
    board,
    priced: Mapping[str, tuple[float, str]],
    names: Sequence[str],
    *,
    environ: object | None = None,
    process: core.ProcessCall | None = None,
    resolver: core.Resolver | None = None,
) -> dict[tuple[str, str], PairRow]:
    """Every ``names`` pair's judgement, in **one** ``rule`` process.

    ``priced`` is the rule's own voltage table (``net -> (volts, where)``) and
    ``names`` its sorted keys: the document states both, because the kernel needs
    the volts to pick the band and the ground flag, and Python keeps the ``where``
    text for the message it will write. The answer is keyed by
    ``(first, second)`` in the order ``names`` is spelled — the same double loop
    ``check`` walks — and every row's readings are already
    :class:`~boardwise.core.measure.ClearanceResult` objects.

    One pair and no process: with fewer than two priced nets there is nothing to
    judge, and :func:`boardwise.core.reviewmath.run_document` starts no process
    for an empty batch (the caller does not even reach here — §3 keeps
    ``len(names) <= 1`` out of this module).
    """
    ordered = list(names)
    pairs = [
        (first, second)
        for index, first in enumerate(ordered)
        for second in ordered[index + 1 :]
    ]
    _refuse_batch_size(len(pairs))
    queries = [
        ClearanceQuery(first, second, same_layer, ignore)
        for first, second in pairs
        for _, same_layer, ignore in VARIANTS
    ]
    built = measuremath.clearance_document(board, queries)
    ids = {query: f"c{index}" for index, (query, _, _) in enumerate(built.plan)}
    ranges = {query: (a, b) for query, a, b in built.plan}
    document = {
        "schema": RULE_SCHEMA,
        "name": VOLTAGE_SPACING_NAME,
        "shapes": built.shapes,
        "clearances": built.clearances,
        "nets": [
            {
                "net": net,
                "volts": float(priced[net][0]),
                "isGround": is_ground_net(net),
            }
            for net in ordered
        ],
        "pairs": [
            {
                "queryId": f"p{index}",
                "netA": first,
                "netB": second,
                **{
                    field: ids[ClearanceQuery(first, second, same_layer, ignore)]
                    for field, same_layer, ignore in VARIANTS
                },
            }
            for index, (first, second) in enumerate(pairs)
        ],
    }
    answer = core.run_document(
        document,
        command=RULE_COMMAND,
        environ=environ,
        process=process,
        resolver=resolver,
        item_ids=[f"p{index}" for index in range(len(pairs))],
        max_items=MAX_OUTPUT_QUERIES,
        max_input_bytes=MAX_INPUT_BYTES,
        timeout=PROCESS_TIMEOUT_S,
    )
    rows = _rows(answer, len(pairs))
    source = measuremath._measure()
    results: dict[tuple[str, str], PairRow] = {}
    for index, (first, second) in enumerate(pairs):
        results[(first, second)] = _pair_row(
            rows[index],
            index=index,
            first=first,
            second=second,
            priced=priced,
            source=source,
            records=built.records,
            ranges=ranges,
        )
    return results


# ---------------------------------------------------------------------------
# the answer, row by row
# ---------------------------------------------------------------------------


def _refusal(message: str) -> ReviewMathBackendError:
    """One refusal sentence, naming the document that produced it."""
    return ReviewMathBackendError(f"the Rust {RULE_COMMAND} answer {message}")


def _refuse_batch_size(pairs: int) -> None:
    """Refuse a batch over the contract's limits, before it is serialised.

    A rule document states four clearances per net pair, and the geometry kernel's
    own cap is :data:`MAX_CLEARANCES` queries in one document — so the ceiling
    that binds here is ``pairs × 4``. Over it the batch is refused whole: never
    split into several processes (the whole point is one rule run, one batch),
    never truncated, and never judged in Python.
    """
    if pairs > MAX_OUTPUT_QUERIES or pairs * len(VARIANTS) > MAX_CLEARANCES:
        raise ReviewMathBackendError(
            f"a {RULE_COMMAND} {VOLTAGE_SPACING_NAME} batch states {pairs} net "
            f"pairs, which is {pairs * len(VARIANTS)} clearance queries, over the "
            f"{MAX_CLEARANCES} a document may carry ({MAX_OUTPUT_QUERIES} pairs at "
            f"most); the batch is refused whole rather than split, truncated or "
            f"answered in Python"
        )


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


def _rows(answer: object, count: int) -> list[Mapping[str, object]]:
    """The ``pairs`` rows of one answer, in the order the batch asked for them.

    The identity check is exact and positional: ``p0``…``p{n−1}`` in document
    order, each once. An answer that echoes the wrong ids, repeats one, answers a
    different number of rows or reorders them is a refusal — the caller looks its
    result up by net pair, so a set-level check would let one question answer with
    another's verdict.
    """
    root = _object(answer, "the document root")
    _only_fields(root, RESULT_ROOT_FIELDS, "the document root")
    if root["schema"] != RULE_SCHEMA:
        raise _refusal(
            f"states schema {root['schema']!r}, not the {RULE_SCHEMA!r} it was asked for"
        )
    if root["name"] != VOLTAGE_SPACING_NAME:
        raise _refusal(
            f"states name {root['name']!r}, not the {VOLTAGE_SPACING_NAME!r} the "
            "batch asked about"
        )
    raw = root["pairs"]
    if not isinstance(raw, list):
        raise _refusal(f"states pairs as {type(raw).__name__}, not an array")
    if len(raw) != count:
        raise _refusal(
            f"states {len(raw)} pair row(s) for the {count} queried; every pair "
            "must be answered exactly once"
        )
    rows: list[Mapping[str, object]] = []
    for index, value in enumerate(raw):
        row = _object(value, f"pairs[{index}]")
        _only_fields(row, PAIR_ROW_FIELDS, f"pairs[{index}]")
        expected = f"p{index}"
        if row["queryId"] != expected:
            raise _refusal(
                f"states pairs[{index}].queryId {row['queryId']!r}, not the "
                f"{expected!r} it was asked for"
            )
        rows.append(row)
    return rows


def _boolean(value: object, where: str) -> bool:
    if not isinstance(value, bool):
        raise _refusal(f"states {where} as {value!r} ({type(value).__name__}), not a boolean")
    return value


def _number(value: object, where: str) -> float:
    """One number: a **JSON float**, and a finite one (§3, measuremath's own test)."""
    if not isinstance(value, float) or isinstance(value, bool):
        raise _refusal(
            f"states {where} as {value!r} ({type(value).__name__}), not a JSON float"
        )
    if not math.isfinite(value):
        raise _refusal(f"states {where} = {value!r}, which is not finite")
    return value


def _verdict(value: object, where: str) -> str:
    if not isinstance(value, str) or value not in VERDICTS:
        raise _refusal(
            f"states {where} as {value!r}, which is not one of the five exits "
            f"({', '.join(VERDICTS)})"
        )
    return value


def _severity(verdict: str, value: object, where: str) -> str | None:
    """The severity a verdict may carry: ``null`` unless the pair is reported.

    §3: only ``shortfall`` and ``band_unknown`` name a severity — the first is
    WARN or INFO (the footprint-pitch reading decides), the second is always INFO.
    A silent verdict that named one would be a row whose severity nothing reads,
    and a ``shortfall`` without one would be a WARN nobody could act on.
    """
    if verdict in SILENT_VERDICTS:
        if value is not None:
            raise _refusal(
                f"states {where} {value!r} for a {verdict!r} row; a pair that is "
                "not reported carries no severity"
            )
        return None
    if not isinstance(value, str) or value not in SEVERITIES:
        raise _refusal(
            f"states {where} {value!r} for a {verdict!r} row, which is not one of "
            f"({', '.join(SEVERITIES)})"
        )
    if verdict == "band_unknown" and value != "INFO":
        raise _refusal(
            f"states {where} {value!r} for a 'band_unknown' row; a band the table "
            "cannot price is reported as INFO, never as a shortfall"
        )
    return value


def _reading(
    value: object,
    where: str,
    *,
    required: bool,
    query: ClearanceQuery,
    source,
    records: Mapping[str, list],
    ranges: Mapping[ClearanceQuery, tuple[Sequence[int], Sequence[int]]],
) -> object | None:
    """One reading, rebuilt as the ``ClearanceResult`` the Python path measures.

    ``required`` is the verdict's own statement about it: a pair judged against a
    band has a reading, an unmeasurable pair has none. The row's three fields go
    through :func:`boardwise.core.measuremath._clearance_result` — the geometry
    domain's own reader — so the index ranges, the three-null rule and the
    ``overlapping``/``within_one_footprint`` readings are one implementation for
    both documents.
    """
    reading = _object(value, where)
    _only_fields(reading, READING_FIELDS, where)
    nulls = [reading[field] is None for field in ("a", "b", "distance")]
    if all(nulls) and required:
        raise _refusal(
            f"states {where} with no reading at all for a pair it judged against a "
            "band; a judged pair has a measured gap"
        )
    indices = ranges[query]
    rebuilt = measuremath._clearance_result(
        source,
        query,
        records,
        indices[0],
        indices[1],
        {**reading, "queryId": where},
    )
    if rebuilt is None and required:
        raise _refusal(
            f"states {where} as unmeasurable for a pair it judged against a band"
        )
    return rebuilt


def _pair_row(
    row: Mapping[str, object],
    *,
    index: int,
    first: str,
    second: str,
    priced: Mapping[str, tuple[float, str]],
    source,
    records: Mapping[str, list],
    ranges: Mapping[ClearanceQuery, tuple[Sequence[int], Sequence[int]]],
) -> PairRow:
    """One row as a :class:`PairRow`, or a named refusal.

    Every field is checked against what the *verdict* says it means, in §2's own
    terms: ``judgedVolts`` only where the table was asked (band unknown, pass,
    shortfall), ``requiredMil`` only where the band answered (pass, shortfall) and
    never where it declined, ``measured`` present exactly when the pair was
    judged against a band, ``external`` only for a footprint pitch. On top of that
    three cross-checks tie the row to the request — ``sameNominal`` is about the
    priced volts, the reading rebuilds through the geometry reader, and a
    ``pass``/``shortfall`` verdict must agree with its own two numbers — so a
    kernel that reordered a verdict cannot slide a shortfall into silence.
    """
    where = f"pairs[{index}]"
    verdict = _verdict(row["verdict"], f"{where}.verdict")
    severity = _severity(verdict, row["severity"], f"{where}.severity")
    same_nominal = _boolean(row["sameNominal"], f"{where}.sameNominal")
    volts_a, volts_b = priced[first][0], priced[second][0]
    expected_same = abs(float(volts_a) - float(volts_b)) <= 1e-9
    if same_nominal != expected_same:
        raise _refusal(
            f"states {where}.sameNominal {same_nominal} for {first!r} ({volts_a:g} V) "
            f"and {second!r} ({volts_b:g} V), which are "
            f"{'one' if expected_same else 'two different'} nominal potentials"
        )
    judged: float | None = None
    if verdict in JUDGED_VERDICTS:
        judged = _number(row["judgedVolts"], f"{where}.judgedVolts")
    elif row["judgedVolts"] is not None:
        raise _refusal(
            f"states {where}.judgedVolts {row['judgedVolts']!r} for a {verdict!r} "
            "row; no band was asked about that pair"
        )
    required: float | None = None
    if verdict in REQUIRED_VERDICTS:
        required = _number(row["requiredMil"], f"{where}.requiredMil")
    elif verdict == "band_unknown":
        if row["requiredMil"] is not None:
            raise _refusal(
                f"states {where}.requiredMil {row['requiredMil']!r} for a "
                "'band_unknown' row; the table declined that band"
            )
    elif row["requiredMil"] is not None:
        _number(row["requiredMil"], f"{where}.requiredMil")
    pitch = _boolean(row["pitch"], f"{where}.pitch")
    measured_query, external_query = ClearanceQuery(first, second, True, False), (
        ClearanceQuery(first, second, True, True)
    )
    measured = _reading(
        row["measured"],
        f"{where}.measured",
        required=verdict not in ("unmeasurable", "exempt_one_node"),
        query=measured_query,
        source=source,
        records=records,
        ranges=ranges,
    )
    external = _reading(
        row["external"],
        f"{where}.external",
        required=False,
        query=external_query,
        source=source,
        records=records,
        ranges=ranges,
    )
    touching = (
        measured is not None
        and measured.overlapping
        and measured.distance <= 0.0
    )
    expected_pitch = measured is not None and measured.within_one_footprint and not touching
    if pitch != expected_pitch:
        raise _refusal(
            f"states {where}.pitch {pitch} for a closest pair that is "
            f"{'one footprint\'s own two pads' if expected_pitch else 'not a footprint pitch'}; "
            "the pitch reading is the closest pair's own identity"
        )
    if not pitch and external is not None:
        raise _refusal(
            f"states {where}.external for a pair whose closest reading is not a "
            "footprint pitch; only a pitch has an outside-the-footprint reading"
        )
    if required is not None and measured is not None:
        passes = measured.distance + 1e-9 >= required
        if verdict == "pass" and not passes:
            raise _refusal(
                f"states {where} as a pass, but its own numbers are "
                f"{measured.distance!r} mil against {required!r} required"
            )
        if verdict == "shortfall" and passes:
            raise _refusal(
                f"states {where} as a shortfall, but its own numbers are "
                f"{measured.distance!r} mil against {required!r} required"
            )
    return PairRow(
        query_id=str(row["queryId"]),
        verdict=verdict,
        severity=severity,
        same_nominal=same_nominal,
        judged_volts=judged,
        required_mil=required,
        measured=measured,
        external=external,
        pitch=pitch,
    )


__all__ = [
    "JUDGED_VERDICTS",
    "MAX_CLEARANCES",
    "MAX_INPUT_BYTES",
    "MAX_OUTPUT_QUERIES",
    "PAIR_ROW_FIELDS",
    "PROCESS_TIMEOUT_S",
    "PairRow",
    "READING_FIELDS",
    "REQUIRED_VERDICTS",
    "RESULT_ROOT_FIELDS",
    "RULE_COMMAND",
    "RULE_SCHEMA",
    "ReviewMathBackendError",
    "SEVERITIES",
    "SILENT_VERDICTS",
    "VARIANTS",
    "VERDICTS",
    "VOLTAGE_SPACING_NAME",
    "voltage_spacing",
]
