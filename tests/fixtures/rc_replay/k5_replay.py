"""717K-K5 replay: fallback truth, recomputed P44 diagnostics and renders.

The script republishes nothing into production and never contacts an editor,
bridge or daemon.  It compiles the five frozen K1 inputs through the production
``drawcompiler.compile`` and records:

* narrow in-process spies for ``_try_local_seat_retry``, the targets helper and
  ``LabelFallback`` creation, plus every compiler list that can carry a
  ``LabelFallback``;
* an independent P44 recount of every candidate (never taken from
  ``CompileResult`` delivery fields or ``plan.evidence``);
* in-memory negative controls for P3/P4/P2;
* one preferred-candidate diagnostic render per arm through production
  ``svgpreview.write_preview`` and PyQt6 ``QSvgRenderer`` on the offscreen
  platform with Arial loaded from the Windows font directory.

The renders are synthetic/offline diagnostic previews.  Native symbol art,
measured text anchors and native editor write-back/read-back are not verified.
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import importlib.util
import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

EVIDENCE_DIR = Path(__file__).resolve().parent
INPUTS = EVIDENCE_DIR / "inputs"
READABILITY_PATH = SRC / "boardwise" / "engines" / "readability.py"
DRAWCOMPILER_PATH = SRC / "boardwise" / "engines" / "drawcompiler.py"
TEST_PATH = ROOT / "tests" / "test_717k_rc_mechanism_experiment.py"
K1_REPLAY_PATH = EVIDENCE_DIR / "k1_replay.py"
K1_REVIEW_PATH = EVIDENCE_DIR / "k1-review.json"
K2_REPLAY_PATH = EVIDENCE_DIR / "k2_replay.py"
K2_REVIEW_PATH = EVIDENCE_DIR / "k2-review.json"
K3_REPLAY_PATH = EVIDENCE_DIR / "k3_replay.py"
K3_REVIEW_PATH = EVIDENCE_DIR / "k3-review.json"
K4_REPLAY_PATH = EVIDENCE_DIR / "k4_replay.py"
K4_REVIEW_PATH = EVIDENCE_DIR / "k4-review.json"
REVIEW_PATH = EVIDENCE_DIR / "k5-review.json"
RENDERS_DIR = EVIDENCE_DIR / "renders"

K5_SCHEMA = "boardwise.717k-k5-review/1"
RENDER_SCHEMA = "boardwise.717k-k5-renders/1"
BASELINE_HEAD = "60e2276da096f942b0f9ff71919ce5f0c52eb73c"
ARMS = ("t0", "t1", "t2a", "t2b", "t3")
PAGE_BOX = (0.0, 0.0, 1170.0, 825.0)
RENDER_SCALE = 4.0

# Predeclared before any K5 distance is read.  These are diagnostic host
# pairings only; no reading below is allowed to rewrite this mapping.
HOST_MAP: tuple[tuple[str, str], ...] = (
    ("R1", "J1.3"),
    ("C2", "J1.3"),
    ("R2", "J1.1"),
    ("C1", "J1.1"),
)
HOST_PART = "J1"
P3_FORMULA = "path=sum_i(|dx_i|+|dy_i| over child edges), direct=|x_last-x_first|+|y_last-y_first|, excess=path-direct"
P4_FORMULA = "[maxX-minX, maxY-minY] over plan.parts origins [part.x, part.y]; [0,0] when no origins"
P1_FORMULA = "Euclidean=sqrt((part.x-hostPin.x)^2+(part.y-hostPin.y)^2); Manhattan=|part.x-hostPin.x|+|part.y-hostPin.y|; hostPin is the posed J1 pin tip"
P2_FORMULA = "shape tuple=(symbolRef, symbol_hash, rotation, mirror); same-net flags are same-shape iff all shape keys equal"

LIMITATIONS = [
    "synthetic/offline diagnostic preview only; no native symbol art",
    "host text anchors are not calibrated and renderer uses offline Arial",
    "no native editor apply/save/read-back was performed",
    "P44 readings are diagnostics for an independent visual reviewer, not a visual pass",
    "the flag schema has no mirror field; real flags record mirrorFieldPresent=false",
    "P3 excess is backtracking beyond endpoint Manhattan distance, not a bend count or threshold",
]


def _load_k1():
    name = "boardwise_717k_k1_replay_for_k5"
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, K1_REPLAY_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


k1 = _load_k1()

from boardwise.core.geometry import transform_point  # noqa: E402
from boardwise.engines import drawcompiler as dc  # noqa: E402


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _r6(value: Any) -> float:
    return round(float(value), 6)


def _point(point: Any) -> list[float]:
    return [_r6(point[0]), _r6(point[1])]


def _fallback_record(item: Any) -> dict[str, Any]:
    data = item.as_dict()
    data["note"] = str(getattr(item, "note", ""))
    return data


def _fallback_list(items: Sequence[Any]) -> list[dict[str, Any]]:
    return [_fallback_record(item) for item in items]


class LocalFallbackSpy:
    """Narrow spy: three production callables, no geometry or guard changes.

    * ``_try_local_seat_retry``: records before/after ranked count, new notes,
      return value and whether the call newly accepted a ranked candidate;
    * ``_local_seat_retry_targets``: records its returned target list;
    * ``_label_fallback``: records each call and the returned LabelFallback.

    Final ``result.label_fallbacks`` and each ranked/rejected candidate's
    ``label_fallbacks`` are read separately after compile.  The originals are
    restored in ``__exit__`` even when compilation raises.
    """

    def __init__(self) -> None:
        self.try_calls: list[dict[str, Any]] = []
        self.target_calls: list[dict[str, Any]] = []
        self.label_fallback_calls: list[dict[str, Any]] = []
        self._originals: dict[str, Any] = {}

    def __enter__(self) -> "LocalFallbackSpy":
        original_try = dc._try_local_seat_retry
        original_targets = dc._local_seat_retry_targets
        original_label_fallback = dc._label_fallback
        self._originals = {
            "try": original_try,
            "targets": original_targets,
            "label_fallback": original_label_fallback,
        }
        spy = self

        def wrapped_try(ctx, result, *args, **kwargs):
            ordinal = len(spy.try_calls)
            before_ranked = len(result.ranked)
            before_notes = list(result.notes)
            before_fallbacks = _fallback_list(result.label_fallbacks)
            record: dict[str, Any] = {
                "ordinal": ordinal,
                "beforeRankedCount": before_ranked,
                "beforeNotesCount": len(before_notes),
                "beforeLabelFallbacks": before_fallbacks,
            }
            try:
                outcome = original_try(ctx, result, *args, **kwargs)
            except BaseException as exc:
                record["returnedOutcome"] = "raised"
                record["error"] = f"{type(exc).__name__}: {exc}"
                record["status"] = "raised"
                record["afterRankedCount"] = len(result.ranked)
                record["newNotes"] = list(result.notes)[len(before_notes):]
                spy.try_calls.append(record)
                raise
            after_ranked = len(result.ranked)
            new_notes = list(result.notes)[len(before_notes):]
            new_ranked_hashes = [
                item.plan.geometry_sha256() for item in result.ranked[before_ranked:]
            ]
            accepted = after_ranked > before_ranked
            if before_ranked > 0 and not accepted:
                status = "called-but-returned-early-ranked-present"
            elif accepted:
                status = "accepted-seat-retry"
            else:
                status = "called-but-not-accepted"
            record.update({
                "returnedOutcome": "None" if outcome is None else repr(outcome),
                "returnedIsNone": outcome is None,
                "afterRankedCount": after_ranked,
                "newRankedGeometrySha256": new_ranked_hashes,
                "newNotes": new_notes,
                "afterLabelFallbacks": _fallback_list(result.label_fallbacks),
                "accepted": accepted,
                "status": status,
            })
            spy.try_calls.append(record)
            return outcome

        def wrapped_targets(ctx, placed, plan, violations):
            ordinal = len(spy.target_calls)
            try:
                returned = original_targets(ctx, placed, plan, violations)
            except BaseException as exc:
                spy.target_calls.append({
                    "ordinal": ordinal,
                    "returnedTargets": None,
                    "error": f"{type(exc).__name__}: {exc}",
                    "status": "raised",
                })
                raise
            spy.target_calls.append({
                "ordinal": ordinal,
                "planGeometrySha256": plan.geometry_sha256(),
                "violationCount": len(violations),
                "placedPartIds": sorted(str(item) for item in placed.origins),
                "returnedTargets": [
                    [str(part_id), [_r6(direction[0]), _r6(direction[1])]]
                    for part_id, direction in returned
                ],
                "returnedTargetCount": len(returned),
                "status": "returned",
            })
            return returned

        def wrapped_label_fallback(ctx, net_id, expression, unrouted):
            ordinal = len(spy.label_fallback_calls)
            record: dict[str, Any] = {
                "ordinal": ordinal,
                "net": str(net_id),
            }
            try:
                expression_after, fallback = original_label_fallback(
                    ctx, net_id, expression, unrouted
                )
            except BaseException as exc:
                record["status"] = "raised"
                record["error"] = f"{type(exc).__name__}: {exc}"
                spy.label_fallback_calls.append(record)
                raise
            record.update({
                "status": "returned",
                "isLabelFallback": isinstance(fallback, dc.LabelFallback),
                "fallback": _fallback_record(fallback),
            })
            spy.label_fallback_calls.append(record)
            return expression_after, fallback

        dc._try_local_seat_retry = wrapped_try
        dc._local_seat_retry_targets = wrapped_targets
        dc._label_fallback = wrapped_label_fallback
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        dc._try_local_seat_retry = self._originals["try"]
        dc._local_seat_retry_targets = self._originals["targets"]
        dc._label_fallback = self._originals["label_fallback"]


def collect_compiled(book: dict[str, Any] | None = None):
    book = book if book is not None else k1.load_profiles()
    out: dict[str, dict[str, Any]] = {}
    for arm in ARMS:
        loaded = k1.load_arm(arm)
        with LocalFallbackSpy() as spy:
            _loaded, result = k1.compile_arm(arm, book)
        out[arm] = {"loaded": loaded, "result": result, "spy": spy}
    return out


def seat_fallback_audit(spy: LocalFallbackSpy) -> dict[str, Any]:
    accepted = any(call["status"] == "accepted-seat-retry" for call in spy.try_calls)
    if not spy.try_calls:
        status = "not-triggered"
    elif accepted:
        status = "accepted-seat-retry"
    elif any(call["status"] == "raised" for call in spy.try_calls):
        status = "raised"
    elif all(
        call["status"] == "called-but-returned-early-ranked-present"
        for call in spy.try_calls
    ):
        status = "called-but-not-accepted"
    else:
        status = "called-but-not-accepted"
    return {
        "status": status,
        "notTriggered": not spy.try_calls,
        "functionCalled": bool(spy.try_calls),
        "acceptedSeatRetry": accepted,
        "tryLocalSeatRetryCallCount": len(spy.try_calls),
        "localSeatRetryTargetsCallCount": len(spy.target_calls),
        "tryLocalSeatRetryCalls": spy.try_calls,
        "localSeatRetryTargetsCalls": spy.target_calls,
    }


def label_fallback_audit(result: Any, spy: LocalFallbackSpy) -> dict[str, Any]:
    ranked_lists = [list(candidate.label_fallbacks) for candidate in result.ranked]
    rejected_lists = [list(candidate.label_fallbacks) for candidate in result.rejected]
    accepted_count = sum(len(items) for items in ranked_lists)
    rejected_count = sum(len(items) for items in rejected_lists)
    all_items = [
        *result.label_fallbacks,
        *[item for items in ranked_lists for item in items],
        *[item for items in rejected_lists for item in items],
        *[call["fallback"] for call in spy.label_fallback_calls if "fallback" in call],
    ]
    # Objects from spy calls are already dict snapshots; inspect object lists.
    object_items = [
        *result.label_fallbacks,
        *[item for items in ranked_lists for item in items],
        *[item for items in rejected_lists for item in items],
    ]
    if accepted_count:
        status = "accepted-expression-fallback"
    elif spy.label_fallback_calls or rejected_count or result.label_fallbacks:
        status = "triggered-but-not-accepted"
    else:
        status = "not-triggered"
    return {
        "status": status,
        "acceptedExpressionFallback": accepted_count > 0,
        "notTriggered": status == "not-triggered",
        "labelFallbackType": (
            f"{dc.LabelFallback.__module__}.{dc.LabelFallback.__qualname__}"
        ),
        "spyLabelFallbackCreationCallCount": len(spy.label_fallback_calls),
        "spyLabelFallbackCreationCalls": spy.label_fallback_calls,
        "resultLabelFallbackCount": len(result.label_fallbacks),
        "resultLabelFallbacks": _fallback_list(result.label_fallbacks),
        "resultSummmarizeCount": len(result.summarize_label_fallbacks()),
        "rankedCandidateLabelFallbackCounts": [len(items) for items in ranked_lists],
        "rankedCandidateLabelFallbacks": [
            [_fallback_record(item) for item in items] for items in ranked_lists
        ],
        "rejectedCandidateLabelFallbackCounts": [len(items) for items in rejected_lists],
        "rejectedCandidateLabelFallbacks": [
            [_fallback_record(item) for item in items] for items in rejected_lists
        ],
        "acceptedLabelFallbackCount": accepted_count,
        "rejectedLabelFallbackCount": rejected_count,
        "allObservedEntriesAreLabelFallback": all(
            isinstance(item, dc.LabelFallback) for item in object_items
        ),
        "observedListEntryCount": len(all_items),
        "note": (
            "LabelFallback without an accepted candidate list is not expression "
            "fallback acceptance"
        ),
    }


def _host_pin_point(plan: Any, host_pin: str, book: Mapping[str, Any]) -> tuple[list[float], Any]:
    host_part_id, pin_number = host_pin.rsplit(".", 1)
    part = next((item for item in plan.parts if item.part_id == host_part_id), None)
    if part is None:
        raise ValueError(f"host part {host_part_id} missing from plan")
    profile = book[part.symbol_ref]
    pin = next((item for item in profile.pins if str(item.number) == pin_number), None)
    if pin is None:
        raise ValueError(f"host pin {host_pin} missing from profile {part.symbol_ref}")
    tx, ty = transform_point(
        float(pin.tip[0]), float(pin.tip[1]),
        rotation=float(part.rotation), mirror=bool(part.mirror),
        ox=0.0, oy=0.0,
    )
    return [_r6(float(part.x) + tx), _r6(float(part.y) + ty)], part


def p1_summary(plan: Any, book: Mapping[str, Any]) -> dict[str, Any]:
    flags_by_net: dict[str, int] = {}
    for flag in plan.power_symbols:
        flags_by_net[str(flag.net)] = flags_by_net.get(str(flag.net), 0) + 1
    labels_by_net: dict[str, int] = {}
    for label in plan.labels:
        labels_by_net[str(label.net)] = labels_by_net.get(str(label.net), 0) + 1
    parts_by_id = {str(part.part_id): part for part in plan.parts}
    distances: list[dict[str, Any]] = []
    for part_id, host_pin in HOST_MAP:
        part = parts_by_id.get(part_id)
        if part is None:
            raise ValueError(f"mapped part {part_id} missing from plan")
        host_point, host_part = _host_pin_point(plan, host_pin, book)
        dx = float(part.x) - host_point[0]
        dy = float(part.y) - host_point[1]
        distances.append({
            "partId": part_id,
            "partSymbolRef": str(part.symbol_ref),
            "bodyOrigin": [float(part.x), float(part.y)],
            "hostPin": host_pin,
            "hostPartId": HOST_PART,
            "hostPartPose": {
                "x": float(host_part.x),
                "y": float(host_part.y),
                "rotation": float(host_part.rotation),
                "mirror": bool(host_part.mirror),
            },
            "hostPinPoint": host_point,
            "delta": [_r6(dx), _r6(dy)],
            "euclidean": _r6(math.hypot(dx, dy)),
            "manhattan": _r6(abs(dx) + abs(dy)),
        })
    return {
        "status": "diagnostic-only",
        "formula": P1_FORMULA,
        "predeclaredHostMap": [
            {"partId": part_id, "hostPin": host_pin} for part_id, host_pin in HOST_MAP
        ],
        "counts": {
            "parts": len(plan.parts),
            "segments": len(plan.segments),
            "labels": len(plan.labels),
            "powerSymbols": len(plan.power_symbols),
            "flagsByNet": dict(sorted(flags_by_net.items())),
            "labelsByNet": dict(sorted(labels_by_net.items())),
        },
        "hostDistances": distances,
        "countsProveNothing": (
            "counts and body-origin to host-pin distances do not prove functional "
            "membership; the mapping above is predeclared and is not derived from readings"
        ),
    }


def _flag_shape(flag: Any) -> tuple[dict[str, Any], str]:
    present = hasattr(flag, "mirror")
    shape = {
        "symbolRef": str(getattr(flag, "symbol_ref", "")),
        "symbolHash": str(getattr(flag, "symbol_hash", "")),
        "rotation": _r6(getattr(flag, "rotation", 0.0)),
        "mirror": bool(getattr(flag, "mirror")) if present else None,
    }
    key = json.dumps({
        **shape,
        "mirrorFieldPresent": present,
    }, sort_keys=True, ensure_ascii=False)
    return shape, key


def p2_summary(plan: Any, circuit: Any) -> dict[str, Any]:
    declared: dict[str, list[str]] = {
        str(net.id): sorted(str(pin) for pin in net.members) for net in circuit.nets
    }
    grouped: dict[str, list[dict[str, Any]]] = {}
    for index, flag in enumerate(plan.power_symbols):
        shape, shape_key = _flag_shape(flag)
        grouped.setdefault(str(flag.net), []).append({
            "flagIndex": index,
            "net": str(flag.net),
            "x": _r6(flag.x),
            "y": _r6(flag.y),
            "symbolRef": shape["symbolRef"],
            "symbolHash": shape["symbolHash"],
            "rotation": shape["rotation"],
            "mirror": shape["mirror"],
            "mirrorFieldPresent": hasattr(flag, "mirror"),
            "shapeKey": shape_key,
        })
    labelled_parts: dict[str, list[str]] = {}
    for label in plan.labels:
        if getattr(label, "part_id", ""):
            labelled_parts.setdefault(str(label.net), []).append(str(label.part_id))
    by_net: dict[str, dict[str, Any]] = {}
    for net in sorted(set(declared) | set(grouped)):
        flags = grouped.get(net, [])
        keys = {flag["shapeKey"] for flag in flags}
        by_net[net] = {
            "net": net,
            "membersDeclared": declared.get(net),
            "flagCount": len(flags),
            "flagIndices": [flag["flagIndex"] for flag in flags],
            "flags": flags,
            "distinctShapeCount": len(keys),
            "sameShape": (len(keys) == 1) if flags else None,
            "labelledPartsByNet": sorted(labelled_parts.get(net, [])),
        }
    return {
        "status": "diagnostic-only",
        "formula": P2_FORMULA,
        "byNet": by_net,
        "sameShapeByNet": {
            net: entry["sameShape"] for net, entry in sorted(by_net.items())
        },
        "flagsByNet": {
            net: entry["flagCount"] for net, entry in sorted(by_net.items())
            if entry["flagCount"]
        },
        "memberGrouping": [
            {
                "net": net,
                "members": declared[net],
                "flagCount": by_net[net]["flagCount"],
                "flagIndices": by_net[net]["flagIndices"],
            }
            for net in sorted(declared)
        ],
        "undeclaredFlagNets": sorted(
            {flag["net"] for flags in grouped.values() for flag in flags} - set(declared)
        ),
        "countsProveNothing": (
            "flag counts cannot prove that pins share a cluster or that a flag "
            "belongs to a functional group; members are the declared circuit nets"
        ),
    }


def _segment_metrics(segment: Any) -> dict[str, Any]:
    points = [(float(x), float(y)) for x, y in segment.points]
    path = sum(
        abs(points[i + 1][0] - points[i][0]) + abs(points[i + 1][1] - points[i][1])
        for i in range(len(points) - 1)
    )
    direct = (
        abs(points[-1][0] - points[0][0]) + abs(points[-1][1] - points[0][1])
        if len(points) >= 2 else 0.0
    )
    return {
        "path": _r6(path),
        "direct": _r6(direct),
        "excess": _r6(path - direct),
        "points": [_point(item) for item in points],
    }


def p3_summary(plan: Any) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    grouped: dict[str, list[dict[str, Any]]] = {}
    for index, segment in enumerate(plan.segments):
        metrics = _segment_metrics(segment)
        row = {
            "index": index,
            "net": str(segment.net),
            "pointCount": len(metrics["points"]),
            "points": metrics["points"],
            "path": metrics["path"],
            "direct": metrics["direct"],
            "excess": metrics["excess"],
        }
        rows.append(row)
        grouped.setdefault(str(segment.net), []).append(row)

    def _max_row(items: Sequence[dict[str, Any]], field: str) -> dict[str, Any] | None:
        if not items:
            return None
        winner = items[0]
        for row in items[1:]:
            if row[field] > winner[field]:
                winner = row
        return winner

    by_net: dict[str, dict[str, Any]] = {}
    for net, items in sorted(grouped.items()):
        by_net[net] = {
            "net": net,
            "segmentCount": len(items),
            "path": _r6(sum(item["path"] for item in items)),
            "direct": _r6(sum(item["direct"] for item in items)),
            "excess": _r6(sum(item["excess"] for item in items)),
            "maxPathSegment": _max_row(items, "path"),
            "maxExcessSegment": _max_row(items, "excess"),
        }
    return {
        "status": "diagnostic-only-no-threshold",
        "formula": P3_FORMULA,
        "reason": (
            "a detour can be a necessary route around an obstacle; excess is not "
            "judged against a threshold and does not establish a visual pass"
        ),
        "segments": rows,
        "byNet": by_net,
        "globalMaxPathSegment": _max_row(rows, "path"),
        "globalMaxExcessSegment": _max_row(rows, "excess"),
    }


def p4_summary(plan: Any, extra_origins: Sequence[Sequence[float]] = ()) -> dict[str, Any]:
    origins = [[float(part.x), float(part.y)] for part in plan.parts]
    origins.extend([[float(item[0]), float(item[1])] for item in extra_origins])
    if origins:
        xs = [item[0] for item in origins]
        ys = [item[1] for item in origins]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        span = [_r6(max_x - min_x), _r6(max_y - min_y)]
    else:
        min_x = max_x = min_y = max_y = None
        span = [0.0, 0.0]
    return {
        "status": "diagnostic-only-no-threshold",
        "formula": P4_FORMULA,
        "originCount": len(origins),
        "planPartCount": len(plan.parts),
        "extraOriginCount": len(extra_origins),
        "artificialOrigins": [[_r6(item[0]), _r6(item[1])] for item in extra_origins],
        "origins": [[_r6(item[0]), _r6(item[1])] for item in origins],
        "minX": None if min_x is None else _r6(min_x),
        "maxX": None if max_x is None else _r6(max_x),
        "minY": None if min_y is None else _r6(min_y),
        "maxY": None if max_y is None else _r6(max_y),
        "span": span,
    }


def p44_candidate(plan: Any, loaded: Mapping[str, Any], book: Mapping[str, Any]) -> dict[str, Any]:
    """Independently recomputed P1-P4 for one candidate plan."""
    return {
        "P1": p1_summary(plan, book),
        "P2": p2_summary(plan, loaded["circuit"]),
        "P3": p3_summary(plan),
        "P4": p4_summary(plan),
    }


def p2_negative_controls(plan: Any, circuit: Any) -> dict[str, Any]:
    baseline = p2_summary(plan, circuit)
    target_net: str | None = None
    flag_index: int | None = None
    for net, entry in baseline["byNet"].items():
        if entry["flagCount"] >= 2 and entry["sameShape"] is True:
            target_net = net
            flag_index = entry["flagIndices"][-1]
            break
    if target_net is None or flag_index is None:
        raise ValueError("no homogeneous multi-flag net available for P2 negative control")
    cases: dict[str, dict[str, Any]] = {}

    def _record(field: str, mutated: Any, before: Any, after: Any, extra: dict[str, Any]):
        summary = p2_summary(mutated, circuit)
        entry = summary["byNet"][target_net]
        flag_row = next(
            item for item in entry["flags"] if item["flagIndex"] == flag_index
        )
        cases[field] = {
            "field": field,
            "net": target_net,
            "flagIndex": flag_index,
            **extra,
            "before": before,
            "after": after,
            "shapeKeyAfter": flag_row["shapeKey"],
            "sameShapeAfter": entry["sameShape"],
            "flagMirrorAfter": flag_row["mirror"],
            "flagMirrorFieldPresentAfter": flag_row["mirrorFieldPresent"],
            "identified": entry["sameShape"] is False,
        }

    rotation_plan = copy.deepcopy(plan)
    rotation_flag = rotation_plan.power_symbols[flag_index]
    before_rotation = _r6(rotation_flag.rotation)
    rotation_flag.rotation = float((before_rotation + 90.0) % 360.0)
    _record(
        "rotation", rotation_plan, before_rotation, _r6(rotation_flag.rotation),
        {"mutation": "rotation := (rotation + 90) mod 360"},
    )

    mirror_plan = copy.deepcopy(plan)
    mirror_flag = mirror_plan.power_symbols[flag_index]
    mirror_present_before = hasattr(mirror_flag, "mirror")
    before_mirror = getattr(mirror_flag, "mirror", None)
    injected = not mirror_present_before
    setattr(mirror_flag, "mirror", not bool(before_mirror))
    _record(
        "mirror", mirror_plan, before_mirror, bool(getattr(mirror_flag, "mirror")),
        {
            "mutation": (
                "in-memory attribute injection: LayoutPowerSymbol has no mirror field "
                "in the production schema; helper reads optional mirror when present"
            ),
            "mirrorFieldPresentBefore": mirror_present_before,
            "injectedAttribute": injected,
        },
    )

    hash_plan = copy.deepcopy(plan)
    hash_flag = hash_plan.power_symbols[flag_index]
    before_hash = str(hash_flag.symbol_hash)
    replacement = "0" if before_hash[-1:] != "0" else "1"
    hash_flag.symbol_hash = (before_hash[:-1] + replacement) if before_hash else "mutated"
    _record(
        "symbolHash", hash_plan, before_hash, hash_flag.symbol_hash,
        {"mutation": "symbol_hash last hex digit changed by one"},
    )
    return {
        "net": target_net,
        "flagIndex": flag_index,
        "baselineSameShape": baseline["byNet"][target_net]["sameShape"],
        "baselineFlagCount": baseline["byNet"][target_net]["flagCount"],
        "mirrorFieldInProductionSchema": hasattr(
            plan.power_symbols[flag_index], "mirror"
        ),
        "cases": cases,
        "allCasesIdentified": all(item["identified"] for item in cases.values()),
    }


def p3_negative_extra_bend(plan: Any) -> dict[str, Any]:
    baseline = p3_summary(plan)
    chosen = None
    for row in baseline["segments"]:
        if row["excess"] != 0.0:
            continue
        points = [(float(x), float(y)) for x, y in row["points"]]
        if len(points) < 2:
            continue
        p0, p1 = points[0], points[1]
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        if dy == 0.0 and dx != 0.0:
            corner1 = [p0[0], p0[1] + 20.0]
            corner2 = [p1[0], p0[1] + 20.0]
        elif dx == 0.0 and dy != 0.0:
            corner1 = [p0[0] + 20.0, p0[1]]
            corner2 = [p0[0] + 20.0, p1[1]]
        else:
            continue
        chosen = (row, points, corner1, corner2)
        break
    if chosen is None:
        raise ValueError("no zero-excess axis-aligned segment for P3 negative control")
    row, points, corner1, corner2 = chosen
    mutated = copy.deepcopy(plan)
    segment = mutated.segments[row["index"]]
    mutated_points = [
        _point(points[0]), _point(corner1), _point(corner2), _point(points[1]),
        *[_point(item) for item in points[2:]],
    ]
    segment.points = [(item[0], item[1]) for item in mutated_points]
    after = p3_summary(mutated)
    after_row = after["segments"][row["index"]]
    return {
        "segmentIndex": row["index"],
        "net": row["net"],
        "offset": 20.0,
        "originalPointCount": row["pointCount"],
        "mutatedPointCount": after_row["pointCount"],
        "originalPoints": row["points"],
        "mutatedPoints": after_row["points"],
        "originalPath": row["path"],
        "originalDirect": row["direct"],
        "originalExcess": row["excess"],
        "mutatedPath": after_row["path"],
        "mutatedDirect": after_row["direct"],
        "mutatedExcess": after_row["excess"],
        "excessIncreased": after_row["excess"] > row["excess"],
        "showsPositiveExcess": after_row["excess"] > 0.0,
        "globalMaxExcessOriginal": baseline["globalMaxExcessSegment"]["excess"],
        "globalMaxExcessAfter": after["globalMaxExcessSegment"]["excess"],
    }


def translate_plan(plan: Any, dx: float, dy: float) -> Any:
    """Translate every geometry-bearing plan field in memory (diagnostic control)."""
    mutated = copy.deepcopy(plan)
    for part in mutated.parts:
        part.x = float(part.x) + dx
        part.y = float(part.y) + dy
    for segment in mutated.segments:
        segment.points = [
            (float(x) + dx, float(y) + dy) for x, y in segment.points
        ]
    for junction in mutated.junctions:
        junction.x = float(junction.x) + dx
        junction.y = float(junction.y) + dy
    for label in mutated.labels:
        label.x = float(label.x) + dx
        label.y = float(label.y) + dy
        if label.bbox is not None:
            label.bbox = (
                float(label.bbox[0]) + dx, float(label.bbox[1]) + dy,
                float(label.bbox[2]) + dx, float(label.bbox[3]) + dy,
            )
    for flag in mutated.power_symbols:
        flag.x = float(flag.x) + dx
        flag.y = float(flag.y) + dy
    for text in mutated.texts:
        if text.bbox is not None:
            text.bbox = (
                float(text.bbox[0]) + dx, float(text.bbox[1]) + dy,
                float(text.bbox[2]) + dx, float(text.bbox[3]) + dy,
            )
        if text.x is not None:
            text.x = float(text.x) + dx
        if text.y is not None:
            text.y = float(text.y) + dy
    return mutated


def p4_translation_control(plan: Any, delta: tuple[float, float] = (137.5, -81.25)) -> dict[str, Any]:
    before = p4_summary(plan)
    moved_plan = translate_plan(plan, delta[0], delta[1])
    after = p4_summary(moved_plan)
    expected_origins = [
        [_r6(float(part.x) + delta[0]), _r6(float(part.y) + delta[1])]
        for part in plan.parts
    ]
    return {
        "translation": [_r6(delta[0]), _r6(delta[1])],
        "beforeSpan": before["span"],
        "afterSpan": after["span"],
        "spanUnchanged": before["span"] == after["span"],
        "originsShiftedExactly": after["origins"] == expected_origins,
        "beforeOrigins": before["origins"],
        "afterOrigins": after["origins"],
    }


def p4_artificial_origin_control(plan: Any) -> dict[str, Any]:
    before = p4_summary(plan)
    if before["minX"] is None:
        raise ValueError("P4 artificial-origin control needs at least one real part")
    artificial = [before["minX"] - 50.0, before["maxY"] + 57.0]
    after = p4_summary(plan, extra_origins=[artificial])
    expected = [
        _r6((before["maxX"] - (before["minX"] - 50.0))),
        _r6(((before["maxY"] + 57.0) - before["minY"])),
    ]
    return {
        "mutation": "add one artificial origin outside the real part-origin bounds",
        "artificialOrigin": [_r6(item) for item in artificial],
        "beforeSpan": before["span"],
        "afterSpan": after["span"],
        "expectedAfterSpan": expected,
        "spanChanged": after["span"] != before["span"],
        "matchesExpected": after["span"] == expected,
    }


def baseline_summary() -> dict[str, Any]:
    return {
        "testSha256": file_sha256(TEST_PATH),
        "drawcompilerSha256": file_sha256(DRAWCOMPILER_PATH),
        "readabilitySha256": file_sha256(READABILITY_PATH),
        "inputsManifestSha256": file_sha256(INPUTS / "manifest.json"),
        "k1ReplaySha256": file_sha256(K1_REPLAY_PATH),
        "k1ReviewSha256": file_sha256(K1_REVIEW_PATH),
        "k2ReplaySha256": file_sha256(K2_REPLAY_PATH),
        "k2ReviewSha256": file_sha256(K2_REVIEW_PATH),
        "k3ReplaySha256": file_sha256(K3_REPLAY_PATH),
        "k3ReviewSha256": file_sha256(K3_REVIEW_PATH),
        "k4ReplaySha256": file_sha256(K4_REPLAY_PATH),
        "k4ReviewSha256": file_sha256(K4_REVIEW_PATH),
        "k5ReplaySha256": file_sha256(Path(__file__)),
    }


def build_review(compiled: dict[str, Any] | None = None) -> dict[str, Any]:
    compiled = compiled if compiled is not None else collect_compiled()
    arms: dict[str, Any] = {}
    for arm in ARMS:
        item = compiled[arm]
        loaded = item["loaded"]
        result = item["result"]
        spy = item["spy"]
        book = k1.load_profiles()
        candidates = []
        for index, plan in enumerate(result.candidates):
            candidates.append({
                "index": index,
                "geometrySha256": plan.geometry_sha256(),
                "P1": p1_summary(plan, book),
                "P2": p2_summary(plan, loaded["circuit"]),
                "P3": p3_summary(plan),
                "P4": p4_summary(plan),
            })
        arms[arm] = {
            "compileOk": bool(result.ok),
            "candidateCount": len(result.candidates),
            "rankedCount": len(result.ranked),
            "rejectedCount": len(result.rejected),
            "preferredIndex": 0 if result.candidates else None,
            "preferredGeometrySha256": (
                result.candidates[0].geometry_sha256() if result.candidates else None
            ),
            "candidates": candidates,
            "fallbackAudit": seat_fallback_audit(spy),
            "labelFallbackAudit": label_fallback_audit(result, spy),
        }
    t0_plan = compiled["t0"]["result"].candidates[0]
    t0_circuit = compiled["t0"]["loaded"]["circuit"]
    return {
        "schema": K5_SCHEMA,
        "recordedBaselineHead": BASELINE_HEAD,
        "baseline": baseline_summary(),
        "arms": arms,
        "negativeControls": {
            "P2SameShapeFlag": p2_negative_controls(t0_plan, t0_circuit),
            "P3ExtraBend": p3_negative_extra_bend(t0_plan),
            "P4Translation": p4_translation_control(t0_plan),
            "P4ArtificialOrigin": p4_artificial_origin_control(t0_plan),
        },
        "formulas": {
            "P1": P1_FORMULA,
            "P2": P2_FORMULA,
            "P3": P3_FORMULA,
            "P4": P4_FORMULA,
        },
        "limitations": LIMITATIONS,
    }


def render_preferred(
    compiled: dict[str, Any],
    book: Mapping[str, Any] | None = None,
    renders_dir: Path = RENDERS_DIR,
) -> dict[str, Any]:
    """Save preferred layout.json, offline SVG and Qt offscreen PNG + manifest."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtCore import QSize
    from PyQt6.QtGui import QFont, QFontDatabase, QGuiApplication, QImage, QPainter
    from PyQt6.QtSvg import QSvgRenderer
    from boardwise.engines.svgpreview import render_svg, write_preview

    book = book if book is not None else k1.load_profiles()
    renders_dir.mkdir(parents=True, exist_ok=True)
    app = QGuiApplication.instance()
    if app is None:
        app = QGuiApplication([])
    loaded_fonts = []
    for name in ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"):
        font_path = Path("C:/Windows/Fonts") / name
        assert font_path.is_file(), f"missing Arial font file {font_path}"
        font_id = QFontDatabase.addApplicationFont(str(font_path))
        assert font_id >= 0, f"Qt could not load {font_path}"
        loaded_fonts.append(str(font_path))
    app.setFont(QFont("Arial"))
    width = int(round((PAGE_BOX[2] - PAGE_BOX[0]) * RENDER_SCALE))
    height = int(round((PAGE_BOX[3] - PAGE_BOX[1]) * RENDER_SCALE))
    arms: dict[str, Any] = {}
    for arm in ARMS:
        result = compiled[arm]["result"]
        if not result.candidates:
            raise RuntimeError(f"{arm} has no preferred candidate to render")
        preferred_index = 0
        plan = result.candidates[preferred_index]
        arm_dir = renders_dir / arm
        arm_dir.mkdir(parents=True, exist_ok=True)
        layout_path = arm_dir / f"{arm}-preferred.layout.json"
        svg_path = arm_dir / f"{arm}-preferred.svg"
        png_path = arm_dir / f"{arm}-preferred.png"
        layout_payload = json.dumps(
            plan.to_jsonable(), ensure_ascii=False, indent=2
        ) + "\n"
        layout_path.write_text(layout_payload, encoding="utf-8")
        write_preview(
            svg_path, plan, book,
            page_box=PAGE_BOX, title="", scale=RENDER_SCALE,
        )
        # Confirm the saved SVG is what the independent fresh check will recompute.
        fresh_svg = render_svg(
            plan, book, page_box=PAGE_BOX, title="", scale=RENDER_SCALE
        )
        assert svg_path.read_text(encoding="utf-8") == fresh_svg
        renderer = QSvgRenderer(str(svg_path))
        assert renderer.isValid(), f"QSvgRenderer rejected {svg_path}"
        image = QImage(QSize(width, height), QImage.Format.Format_ARGB32)
        assert not image.isNull()
        image.fill(0xFFFFFFFF)
        painter = QPainter(image)
        try:
            renderer.render(painter)
        finally:
            painter.end()
        assert image.save(str(png_path)), f"Qt failed to save {png_path}"
        assert png_path.is_file() and png_path.stat().st_size > 0
        arms[arm] = {
            "preferredIndex": preferred_index,
            "geometrySha256": plan.geometry_sha256(),
            "files": {
                "layout": {
                    "path": f"{arm}/{layout_path.name}",
                    "sha256": file_sha256(layout_path),
                    "bytes": layout_path.stat().st_size,
                },
                "svg": {
                    "path": f"{arm}/{svg_path.name}",
                    "sha256": file_sha256(svg_path),
                    "bytes": svg_path.stat().st_size,
                },
                "png": {
                    "path": f"{arm}/{png_path.name}",
                    "sha256": file_sha256(png_path),
                    "bytes": png_path.stat().st_size,
                    "width": width,
                    "height": height,
                },
            },
        }
    manifest = {
        "schema": RENDER_SCHEMA,
        "diagnosticOnly": True,
        "status": "diagnostic-preview-unverified",
        "warning": (
            "synthetic/offline diagnostic preview; native symbol art, calibrated "
            "text anchors and native editor write-back/read-back are not verified"
        ),
        "renderSettings": {
            "svgWriter": "boardwise.engines.svgpreview.write_preview",
            "svgRenderer": "boardwise.engines.svgpreview.render_svg",
            "rasterizer": "PyQt6 QSvgRenderer on QImage ARGB32 via QPainter",
            "qtPlatform": "offscreen",
            "fontFamily": "Arial",
            "loadedFontFiles": loaded_fonts,
            "pageBox": list(PAGE_BOX),
            "scale": RENDER_SCALE,
            "pixelSize": [width, height],
            "background": "#FFFFFFFF",
        },
        "arms": arms,
        "limitations": LIMITATIONS,
    }
    (renders_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> None:
    book = k1.load_profiles()
    compiled = collect_compiled(book)
    review = build_review(compiled)
    REVIEW_PATH.write_text(
        json.dumps(review, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    manifest = render_preferred(compiled, book)
    print(f"review: {REVIEW_PATH}")
    print(f"renders: {RENDERS_DIR / 'manifest.json'}")
    for arm in ARMS:
        row = review["arms"][arm]
        fallback = row["fallbackAudit"]
        label_fallback = row["labelFallbackAudit"]
        print(
            f"{arm}: candidates={row['candidateCount']} rejected={row['rejectedCount']} "
            f"seatRetry={fallback['status']} "
            f"tryCalls={fallback['tryLocalSeatRetryCallCount']} "
            f"targetCalls={fallback['localSeatRetryTargetsCallCount']} "
            f"labelFallback={label_fallback['status']} "
            f"resultLabelFallbacks={label_fallback['resultLabelFallbackCount']}"
        )
        for cand in row["candidates"]:
            p1 = cand["P1"]
            p3 = cand["P3"]
            p4 = cand["P4"]
            distances = ", ".join(
                f"{item['partId']}->{item['hostPin']}={item['euclidean']:.3f}"
                for item in p1["hostDistances"]
            )
            print(
                f"  cand{cand['index']}: counts={p1['counts']} "
                f"distances=[{distances}] "
                f"P3maxPath={p3['globalMaxPathSegment']['path']} "
                f"(net={p3['globalMaxPathSegment']['net']},seg={p3['globalMaxPathSegment']['index']}) "
                f"P3maxExcess={p3['globalMaxExcessSegment']['excess']} "
                f"P4span={p4['span']} P2sameShape={cand['P2']['sameShapeByNet']}"
            )
    controls = review["negativeControls"]
    print(f"control P2 allCasesIdentified={controls['P2SameShapeFlag']['allCasesIdentified']}")
    print(
        "control P3 "
        f"originalExcess={controls['P3ExtraBend']['originalExcess']} "
        f"mutatedExcess={controls['P3ExtraBend']['mutatedExcess']} "
        f"showsPositiveExcess={controls['P3ExtraBend']['showsPositiveExcess']}"
    )
    print(
        "control P4 translation spanUnchanged="
        f"{controls['P4Translation']['spanUnchanged']} "
        "artificialOrigin spanChanged="
        f"{controls['P4ArtificialOrigin']['spanChanged']}"
    )
    print("renders:")
    for arm, entry in manifest["arms"].items():
        print(
            f"  {arm}: layout={entry['files']['layout']['sha256'][:16]} "
            f"svg={entry['files']['svg']['sha256'][:16]} "
            f"png={entry['files']['png']['sha256'][:16]} "
            f"pngBytes={entry['files']['png']['bytes']}"
        )


if __name__ == "__main__":
    main()
