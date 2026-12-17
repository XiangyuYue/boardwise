"""717K-K2 replay: reservation causality with a narrow in-process spy.

This script is evidence-only.  It does not edit production, route wires, build a
LayoutPlan, read a real project, or contact a bridge/daemon.  It wraps the
current production functions only for the duration of ``compile`` and calls the
originals with identical arguments/returns.  No production state is cached
across runs: every ``collect_arms`` re-reads the current module attributes and
restores them in ``finally``.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

EVIDENCE_DIR = Path(__file__).resolve().parent
INPUTS = EVIDENCE_DIR / "inputs"
REVIEW_PATH = EVIDENCE_DIR / "k2-review.json"
K1_REPLAY_PATH = EVIDENCE_DIR / "k1_replay.py"
K1_REVIEW_PATH = EVIDENCE_DIR / "k1-review.json"
DRAWCOMPILER_PATH = SRC / "boardwise" / "engines" / "drawcompiler.py"

K2_SCHEMA = "boardwise.717k-k2-review/1"
BASELINE_HEAD = "60e2276da096f942b0f9ff71919ce5f0c52eb73c"
ARMS = ("t0", "t1")
TARGET_NET = "HOST_OUT"

SPY_FUNCTIONS = (
    "_build_one_variant",
    "_pre_group_label_lanes",
    "_lead_lane_reservations",
    "_stub_lane_reserved",
    "_reserve_label_stubs",
    "_label_for",
    "_label_stub_lane",
    "_take_lane",
    "_flag_pin_lead",
    "_seat_wire_flags",
    "_reserve_local_label_box",
    "_reserve_pending_runs",
    "_reserve_service_returns",
)

CANDIDATE_LIMITATIONS = [
    "Candidates are the production compiler's own LayoutPlans from the frozen "
    "inputs; no candidate count or coordinate is pinned by K2.",
    "A plain single-foot label net is not a localLabelObligations/input-wire/"
    "plain multi-member carrier: _reserve_label_stubs takes _take_lane(point->far) "
    "at 29898-29903 and writes no plan[(net, point)] entry.  Its final plan may "
    "carry no LayoutSegment for that net; the delivery-side stub is then only an "
    "offline contract from drawapply._label_stub_candidates, not a native conductor.",
    "The spy records calls made inside _lead_lane_reservations during one "
    "_build_one_variant call.  It does not prove runtime/native/visual behavior.",
]


def _load_k1():
    name = "boardwise_717k_k1_replay_for_k2"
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

from boardwise.engines import drawapply as da  # noqa: E402
from boardwise.engines import drawcompiler as dc  # noqa: E402


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _r6(value: Any) -> float:
    return round(float(value), 6)


def _pt(point: Any) -> list[float]:
    return [_r6(point[0]), _r6(point[1])]


def _snapshot_label(label: Any) -> dict[str, Any]:
    return {
        "net": getattr(label, "net", None),
        "text": getattr(label, "text", None),
        "x": _r6(getattr(label, "x", 0.0)),
        "y": _r6(getattr(label, "y", 0.0)),
        "bbox": [_r6(value) for value in getattr(label, "bbox", ())],
        "rotation": _r6(getattr(label, "rotation", 0.0)),
        "part_id": getattr(label, "part_id", ""),
        "stub": getattr(label, "stub", "auto"),
        "stub_min": _r6(getattr(label, "stub_min", 0.0) or 0.0),
        "row_model": getattr(label, "row_model", "anchored"),
        "text_mode": getattr(label, "text_mode", ""),
    }


def _direction_from_box(snapshot: dict[str, Any], point: tuple[float, float]) -> list[float]:
    """Independent reading of the label box: same rule as _label_stub_lane."""
    box = snapshot["bbox"]
    centre_x = (box[0] + box[2]) / 2.0
    centre_y = (box[1] + box[3]) / 2.0
    dx, dy = centre_x - point[0], centre_y - point[1]
    if abs(dx) >= abs(dy) and abs(dx) > 1e-9:
        return [1.0 if dx > 0 else -1.0, 0.0]
    if abs(dy) > 1e-9:
        return [0.0, 1.0 if dy > 0 else -1.0]
    return [0.0, 1.0]


def _axis_cells(points: Any, grid: float) -> list[tuple[float, float]]:
    """Lattice cells of an axis-aligned run, sampled with the compiler grid."""
    cells: list[tuple[float, float]] = []
    for start, stop in zip(points, points[1:]):
        length = max(abs(stop[0] - start[0]), abs(stop[1] - start[1]))
        steps = max(1, int(round(length / grid)))
        for index in range(steps + 1):
            ratio = index / steps
            cells.append((
                _r6(start[0] + (stop[0] - start[0]) * ratio),
                _r6(start[1] + (stop[1] - start[1]) * ratio),
            ))
    return cells


def _failure_dict(failure: Any) -> dict[str, Any] | None:
    if failure is None:
        return None
    return {
        "category": getattr(failure, "category", None),
        "subject": getattr(failure, "subject", None),
        "detail": getattr(failure, "detail", None),
        "action": getattr(failure, "action", None),
    }


def collect_arm(arm: str, *, isolate_local_first: bool = False) -> dict[str, Any]:
    """Compile one frozen arm under the narrow spy and return a JSON-able trace."""
    loaded = k1.load_arm(arm)
    book = k1.load_profiles()
    raw_policy = loaded["presentation_raw"].get("labelPolicy") or {}
    input_switch = bool(raw_policy.get("stubLaneReserve", False))

    st: dict[str, Any] = {
        "seq": 0,
        "builds": [],
        "invocations": [],
        "unattributed": [],
        "fn_stack": [],
        "build_stack": [],
        "inv_stack": [],
        "last_flag_marker": None,
        "label_ctx": None,
    }

    def emit(kind: str, **fields: Any) -> dict[str, Any]:
        st["seq"] += 1
        event = {"seq": st["seq"], "kind": kind}
        event.update(fields)
        if st["inv_stack"]:
            inv = st["inv_stack"][-1]
            event["invocationId"] = inv["invocationId"]
            inv["events"].append(event)
        else:
            if st["build_stack"]:
                event["buildId"] = st["build_stack"][-1]["buildId"]
            st["unattributed"].append(event)
        return event

    originals: dict[str, Any] = {name: getattr(dc, name) for name in SPY_FUNCTIONS}
    lead_code = originals["_lead_lane_reservations"].__code__

    # ------------------------------------------------------------------ build
    def wrap_build(*args: Any, **kwargs: Any) -> Any:
        ctx = args[0] if args else kwargs.get("ctx")
        variant = args[1] if len(args) > 1 else kwargs.get("variant")
        presentation = getattr(ctx, "presentation", None)
        policy = getattr(presentation, "label_policy", None)
        parent = st["build_stack"][-1]["buildId"] if st["build_stack"] else None
        build = {
            "buildId": len(st["builds"]) + 1,
            "parentBuildId": parent,
            "variant": str(getattr(variant, "label", variant)),
            "stubLaneReserveAttr": bool(
                getattr(policy, "stub_lane_reserve", False)
            ),
            "stubLaneReserveReads": [],
            "preGroupReservedLabels": None,
            "preGroupDisabledForIsolation": bool(isolate_local_first),
            "invocationIds": [],
            "planProduced": False,
            "completed": False,
            "_planId": None,
        }
        st["builds"].append(build)
        st["build_stack"].append(build)
        try:
            out = originals["_build_one_variant"](*args, **kwargs)
        finally:
            st["build_stack"].pop()
        if (
            isinstance(out, tuple)
            and out
            and out[0] is not None
            and hasattr(out[0], "plan")
        ):
            build["planProduced"] = True
            build["_planId"] = id(out[0].plan)
        build["completed"] = True
        return out

    def wrap_pre_group(*args: Any, **kwargs: Any) -> Any:
        if isolate_local_first:
            out: Any = (None, None)
        else:
            out = originals["_pre_group_label_lanes"](*args, **kwargs)
        if st["build_stack"]:
            state = out[0] if isinstance(out, tuple) and out else None
            build = st["build_stack"][-1]
            build["preGroupReservedLabels"] = (
                sorted(getattr(state, "reserved_labels", ()) or ())
                if state is not None
                else None
            )
        return out

    # ------------------------------------------------------- lead reservations
    def wrap_lead(*args: Any, **kwargs: Any) -> Any:
        ctx = args[0]
        expressions = args[2]
        net_order = list(args[3])
        router = args[4]
        presentation = ctx.presentation
        build = st["build_stack"][-1] if st["build_stack"] else None
        inv: dict[str, Any] = {
            "invocationId": len(st["invocations"]) + 1,
            "buildId": build["buildId"] if build is not None else None,
            "variant": build["variant"] if build is not None else None,
            "stubLaneReserveAttr": bool(
                getattr(
                    getattr(presentation, "label_policy", None),
                    "stub_lane_reserve",
                    False,
                )
            ),
            "stubLaneReserveReads": [],
            "netOrder": net_order,
            "routerGrid": _r6(getattr(router, "grid", 0.0) or 0.0),
            "singleFootLabelNets": [],
            "singleFootLabelFacts": {},
            "baseLocalLabelNets": [],
            "localFirstObserved": None,
            "passesObserved": None,
            "events": [],
            "failure": None,
        }
        try:
            inv["baseLocalLabelNets"] = sorted(dc.local_label_nets(presentation))
        except Exception:  # pragma: no cover - the current provider defines it
            inv["baseLocalLabelNets"] = []
        single_foot: list[str] = []
        for net in net_order:
            expression = expressions[net]
            if getattr(expression, "style", None) != "label":
                continue
            points = list(getattr(expression, "points", ()) or ())
            if len(points) != 1:
                continue
            single_foot.append(net)
            inv["singleFootLabelFacts"][net] = {
                "style": "label",
                "pointCount": 1,
                "members": [member for member, _ in points],
                "points": [_pt(point) for _, point in points],
            }
        inv["singleFootLabelNets"] = sorted(single_foot)
        st["invocations"].append(inv)
        if build is not None:
            build["invocationIds"].append(inv["invocationId"])
        st["inv_stack"].append(inv)
        emit("lead_reservation_start", netOrder=list(net_order))
        def _line_tracer(frame: Any, event: str, arg: Any) -> Any:
            if frame.f_code is not lead_code:
                return None
            if event == "call":
                return _line_tracer
            if event == "line":
                local = frame.f_locals
                if "local_first" in local and "passes" in local:
                    # Narrow read of the two locals immediately after
                    # `passes` is built; this is the only way to observe
                    # membership of local_first without editing production.
                    inv["localFirstObserved"] = sorted(
                        str(net) for net in local["local_first"]
                    )
                    inv["passesObserved"] = [
                        [str(net) for net in pass_nets]
                        for pass_nets in local["passes"]
                    ]
            return _line_tracer
        previous_trace = sys.gettrace()
        sys.settrace(_line_tracer)
        try:
            out = originals["_lead_lane_reservations"](*args, **kwargs)
            if isinstance(out, tuple) and len(out) >= 2 and out[1] is not None:
                inv["failure"] = _failure_dict(out[1])
            emit("lead_reservation_return", failed=bool(inv["failure"]))
            return out
        finally:
            sys.settrace(previous_trace)
            st["inv_stack"].pop()

    def wrap_stub_lane_reserved(*args: Any, **kwargs: Any) -> Any:
        result = originals["_stub_lane_reserved"](*args, **kwargs)
        value = bool(result)
        if st["build_stack"]:
            st["build_stack"][-1]["stubLaneReserveReads"].append(value)
        if st["inv_stack"]:
            st["inv_stack"][-1]["stubLaneReserveReads"].append(value)
            emit("stub_lane_reserved_read", result=value)
        return result

    def wrap_reserve_label_stubs(*args: Any, **kwargs: Any) -> Any:
        net_id = args[2] if len(args) > 2 else kwargs.get("net_id")
        expression = args[3] if len(args) > 3 else kwargs.get("expression")
        router = args[4] if len(args) > 4 else kwargs.get("router")
        taken = args[7] if len(args) > 7 else kwargs.get("taken")
        points = list(getattr(expression, "points", ()) or ())
        emit(
            "reserve_label_stubs_call",
            net=net_id,
            style=getattr(expression, "style", None),
            points=[_pt(point) for _, point in points],
            routerGrid=_r6(getattr(router, "grid", 0.0) or 0.0),
            takenSize=len(taken) if isinstance(taken, dict) else None,
        )
        st["last_flag_marker"] = None
        st["fn_stack"].append("reserve_label_stubs")
        previous_grid = st.get("current_reserve_grid")
        st["current_reserve_grid"] = _r6(getattr(router, "grid", 5.0) or 5.0)
        try:
            out = originals["_reserve_label_stubs"](*args, **kwargs)
            plan, failure = out if isinstance(out, tuple) and len(out) == 2 else (None, None)
            entries: list[dict[str, Any]] = []
            if isinstance(plan, dict):
                for key, value in plan.items():
                    net, point = key
                    direction, far, path = value
                    entries.append({
                        "net": net,
                        "point": _pt(point),
                        "direction": _pt(direction),
                        "far": _pt(far),
                        "path": [_pt(item) for item in path],
                    })
            emit(
                "reserve_label_stubs_return",
                net=net_id,
                planEntryCount=len(entries),
                planEntries=entries,
                failure=_failure_dict(failure),
            )
            return out
        finally:
            st["fn_stack"].pop()
            st["current_reserve_grid"] = previous_grid

    def wrap_label_for(*args: Any, **kwargs: Any) -> Any:
        label = originals["_label_for"](*args, **kwargs)
        if (
            (st["inv_stack"] or st["build_stack"])
            and "reserve_label_stubs" in st["fn_stack"]
        ):
            net_id = args[1] if len(args) > 1 else kwargs.get("net_id")
            point = args[4] if len(args) > 4 else kwargs.get("point")
            emit(
                "reservation_preview_label",
                net=net_id,
                point=_pt(point),
                label=_snapshot_label(label),
            )
        return label

    def wrap_label_stub_lane(label: Any, point: Any) -> Any:
        direction = originals["_label_stub_lane"](label, point)
        if st["inv_stack"] or st["build_stack"]:
            snapshot = _snapshot_label(label)
            st["label_ctx"] = {
                "net": getattr(label, "net", None),
                "point": _pt(point),
                "direction": _pt(direction),
                "label": snapshot,
                "grid": st.get("current_reserve_grid"),
            }
            emit(
                "label_stub_lane",
                net=getattr(label, "net", None),
                point=_pt(point),
                direction=_pt(direction),
                label=snapshot,
                geometryDirection=_direction_from_box(snapshot, point),
            )
        return direction

    def wrap_take_lane(*args: Any, **kwargs: Any) -> Any:
        taken, cells, tips, own, net_id = args[0], args[1], args[2], args[3], args[4]
        cellset = set(cells)
        own_set = set(own)
        tip_conflicts = sorted((cellset & set(tips)) - own_set)
        foreign_owners = {
            str(_pt(cell)): taken[cell]
            for cell in cellset
            if cell in taken and taken[cell] != net_id
        }
        no_tip_conflict = not ((cellset & set(tips)) - own_set)
        no_foreign_owner = all(taken.get(cell, net_id) == net_id for cell in cellset)
        stack = st["fn_stack"]
        top = stack[-1] if stack else None
        if top == "reserve_label_stubs":
            phase = "label_stub"
        elif top == "_reserve_local_label_box":
            phase = "local_label_box_probe"
        elif top == "_seat_wire_flags":
            phase = "seat_wire_flags"
        elif top == "_reserve_pending_runs":
            phase = "pending_run"
        elif top == "_reserve_service_returns":
            phase = "service_return"
        elif top == "_lead_lane_reservations":
            phase = "flag_branch" if st["last_flag_marker"] else "planned_seat_or_other"
        elif top is None:
            phase = "flag_branch" if st["last_flag_marker"] else "planned_seat_or_other"
        else:
            phase = "other"
        result = originals["_take_lane"](*args, **kwargs)
        success = bool(result)
        if st["inv_stack"] or st["build_stack"]:
            owners_after = {cell: taken.get(cell) for cell in cellset}
            owner_counts: dict[str, int] = {}
            for owner in owners_after.values():
                key = "unowned" if owner is None else str(owner)
                owner_counts[key] = owner_counts.get(key, 0) + 1
            fields: dict[str, Any] = {
                "net": net_id,
                "phase": phase,
                "inLeadInvocation": bool(st["inv_stack"]),
                "success": success,
                "cells": sorted(_pt(cell) for cell in cellset),
                "cellCount": len(cellset),
                "tipConflictCells": sorted(_pt(cell) for cell in tip_conflicts),
                "foreignOwnerCellsBefore": sorted(foreign_owners),
                "ownersAfter": {str(_pt(cell)): owner for cell, owner in owners_after.items()},
                "ownerCountsAfter": owner_counts,
                "ownersAllTargetAfter": all(
                    taken.get(cell) == net_id for cell in cellset
                ),
                "rejection": None if success else {
                    "tipConflict": not no_tip_conflict,
                    "foreignPinTips": [str(value) for value in tip_conflicts],
                    "foreignOwners": {
                        str(_pt(cell)): taken.get(cell)
                        for cell in cellset
                        if taken.get(cell, net_id) != net_id
                    },
                    "tipConflictCells": sorted(_pt(cell) for cell in tip_conflicts),
                    "cellsBlockedByForeignOwner": sorted(
                        {
                            str(_pt(cell)): taken.get(cell)
                            for cell in cellset
                            if taken.get(cell, net_id) != net_id
                        }
                    ),
                },
            }
            ctx = st["label_ctx"]
            if phase == "label_stub" and ctx is not None and ctx["net"] == net_id:
                point = ctx["point"]
                direction = ctx["direction"]
                along = [
                    (cell[0] - point[0]) * direction[0]
                    + (cell[1] - point[1]) * direction[1]
                    for cell in cellset
                ]
                lateral = [
                    abs(-(cell[0] - point[0]) * direction[1]
                        + (cell[1] - point[1]) * direction[0])
                    for cell in cellset
                ]
                fields.update({
                    "labelPoint": point,
                    "labelDirection": direction,
                    "labelPreview": ctx["label"],
                    "reach": _r6(max(along)) if along else None,
                    "lateralDeviation": _r6(max(lateral)) if lateral else None,
                    "grid": ctx.get("grid"),
                })
            emit("take_lane", **fields)
        if st["last_flag_marker"] is not None:
            st["last_flag_marker"] = None
        return result

    def wrap_flag_pin_lead(*args: Any, **kwargs: Any) -> Any:
        out = originals["_flag_pin_lead"](*args, **kwargs)
        if st["inv_stack"]:
            net_id = args[2] if len(args) > 2 else kwargs.get("net_id")
            member = args[4] if len(args) > 4 else kwargs.get("member")
            anchor, lead, hang = out[0], out[1], out[2]
            emit(
                "flag_pin_lead",
                net=net_id,
                member=member,
                leadFound=lead is not None,
                anchor=_pt(anchor) if anchor is not None else None,
                lead=[_pt(point) for point in lead] if lead is not None else None,
                hang=_r6(hang) if isinstance(hang, (int, float)) else hang,
            )
            st["last_flag_marker"] = {"net": net_id, "member": member}
        return out

    def _phase_wrapper(name: str):
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            if not (st["inv_stack"] or st["build_stack"]):
                return originals[name](*args, **kwargs)
            st["last_flag_marker"] = None
            st["fn_stack"].append(name)
            try:
                return originals[name](*args, **kwargs)
            finally:
                st["fn_stack"].pop()
                st["last_flag_marker"] = None
        return wrapper

    wrappers: dict[str, Any] = {
        "_build_one_variant": wrap_build,
        "_pre_group_label_lanes": wrap_pre_group,
        "_lead_lane_reservations": wrap_lead,
        "_stub_lane_reserved": wrap_stub_lane_reserved,
        "_reserve_label_stubs": wrap_reserve_label_stubs,
        "_label_for": wrap_label_for,
        "_label_stub_lane": wrap_label_stub_lane,
        "_take_lane": wrap_take_lane,
        "_flag_pin_lead": wrap_flag_pin_lead,
        "_seat_wire_flags": _phase_wrapper("_seat_wire_flags"),
        "_reserve_local_label_box": _phase_wrapper("_reserve_local_label_box"),
        "_reserve_pending_runs": _phase_wrapper("_reserve_pending_runs"),
        "_reserve_service_returns": _phase_wrapper("_reserve_service_returns"),
    }
    for name, wrapper in wrappers.items():
        setattr(dc, name, wrapper)
    try:
        budget = dc.CompileBudget(page_box=k1.PAGE_BOX)
        result = dc.compile(
            loaded["circuit"], loaded["presentation"], book, budget
        )
    finally:
        for name, original in originals.items():
            setattr(dc, name, original)

    # ------------------------------------------------------------- candidates
    candidate_builds: dict[int, dict[str, Any]] = {}
    for index, plan in enumerate(result.candidates):
        matches = [b for b in st["builds"] if b["_planId"] == id(plan)]
        selected = matches[-1] if matches else None
        if selected is not None:
            selected["acceptedCandidateIndex"] = index
            candidate_builds[index] = selected

    public_builds: list[dict[str, Any]] = []
    for build in st["builds"]:
        public_builds.append({
            key: value for key, value in build.items() if not key.startswith("_")
        })

    invocations_by_build: dict[int, list[dict[str, Any]]] = {}
    for inv in st["invocations"]:
        invocations_by_build.setdefault(inv["buildId"], []).append(inv)

    candidates: list[dict[str, Any]] = []
    for index, plan in enumerate(result.candidates):
        build = candidate_builds.get(index)
        build_invocations = invocations_by_build.get(build["buildId"], []) if build else []
        build_events: list[dict[str, Any]] = []
        if build is not None:
            build_events = [
                event for event in st["unattributed"]
                if event.get("buildId") == build["buildId"]
            ]
            for inv in build_invocations:
                build_events.extend(inv["events"])
            build_events.sort(key=lambda event: event["seq"])
        labels = [label for label in plan.labels if label.net == TARGET_NET]
        target_segments = [seg for seg in plan.segments if seg.net == TARGET_NET]
        pin_audit = k1.audit_netlist(plan, loaded["circuit"], book)
        row: dict[str, Any] = {
            "index": index,
            "geometrySha256": plan.geometry_sha256(),
            "source": {
                "circuitSha256": plan.source.circuit_sha256,
                "presentationSha256": plan.source.presentation_sha256,
                "matchesParsedInputFiles": (
                    loaded["circuit"].sha256() == plan.source.circuit_sha256
                    and loaded["presentation"].sha256() == plan.source.presentation_sha256
                ),
            },
            "saved": {
                "hard": [str(value) for value in plan.evidence.hard_violations],
                "grammar": [str(value) for value in plan.evidence.grammar_findings],
            },
            "pinAudit": {
                "ok": pin_audit["ok"],
                "declaredPinCount": pin_audit["declaredPinCount"],
                "derivedPinCount": pin_audit["derivedPinCount"],
                "missing": pin_audit["missing"],
                "extra": pin_audit["extra"],
                "unwired": pin_audit["unwired"],
                "failures": pin_audit["failures"],
            },
            "build": None if build is None else {
                "buildId": build["buildId"],
                "variant": build["variant"],
                "binding": "plan-object-identity",
                "bindingCount": sum(
                    1 for b in st["builds"] if b["_planId"] == id(plan)
                ),
                "invocationIds": list(build["invocationIds"]),
            },
            "hostOut": _reconcile_host_out(
                plan, labels, target_segments, build_invocations, build_events,
                build, result.ok,
            ),
        }
        candidates.append(row)

    rejected = []
    for item in getattr(result, "rejected", []) or []:
        rejected.append({
            "variant": getattr(item, "variant", None),
            "reason": getattr(item, "reason", None),
            "violations": list(getattr(item, "violations", []) or []),
            "failure": _failure_dict(getattr(item, "failure", None)),
        })

    return {
        "arm": arm,
        "outNet": loaded["out_net"],
        "isolateLocalFirst": bool(isolate_local_first),
        "inputStubLaneReserve": input_switch,
        "compileOk": bool(result.ok),
        "candidateCount": len(result.candidates),
        "failures": [k1.finding_json(value) for value in result.failures],
        "rejected": rejected,
        "builds": public_builds,
        "invocations": st["invocations"],
        "unattributedEvents": st["unattributed"],
        "unattributedEventCount": len(st["unattributed"]),
        "candidates": candidates,
    }


def _reconcile_host_out(
    plan: Any,
    labels: list[Any],
    target_segments: list[Any],
    build_invocations: list[dict[str, Any]],
    build_events: list[dict[str, Any]],
    build: dict[str, Any] | None,
    compile_ok: bool,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "labelCount": len(labels),
        "labels": [_snapshot_label(label) for label in labels],
        "layoutSegmentCount": len(target_segments),
        "buildId": build["buildId"] if build else None,
        "variant": build["variant"] if build else None,
        "reservation": None,
        "checks": {},
        "earliestNonLabelTake": None,
        "labelStubTakeEvents": [],
        "carrierContract": (
            "Plain single-foot label net.  _reserve_label_stubs(local=False) calls "
            "_take_lane(point->far) and continues without a plan[(net,point)] "
            "entry; the delivery stub is drawapply._label_stub_candidates(label)[0]. "
            "Reservation/delivery agreement is an offline cell-contract check only; "
            "no native conductor or render was verified."
        ),
    }
    observed_local_first: list[str] = []
    observed_passes: list[Any] = []
    for inv in build_invocations:
        for net in inv.get("localFirstObserved") or []:
            if net not in observed_local_first:
                observed_local_first.append(net)
        if inv.get("passesObserved") is not None:
            observed_passes.append(inv["passesObserved"])
    out["localFirstObserved"] = sorted(observed_local_first)
    out["passesObserved"] = observed_passes
    out["preGroupReservedLabels"] = (
        build.get("preGroupReservedLabels") if build else None
    )
    out["preGroupDisabledForIsolation"] = bool(
        build.get("preGroupDisabledForIsolation") if build else False
    )
    out["localFirstObservedContainsHostOut"] = TARGET_NET in observed_local_first
    out["localFirstLineTraceCaptured"] = len(observed_passes) > 0
    if len(labels) != 1:
        out["checks"]["exactlyOneHostOutLabel"] = False
        return out
    label = labels[0]
    final_snapshot = _snapshot_label(label)
    anchor = [_r6(label.x), _r6(label.y)]
    anchor_tuple = (anchor[0], anchor[1])
    geometry_direction = _direction_from_box(final_snapshot, anchor_tuple)
    production_direction = [
        _r6(value) for value in dc._label_stub_lane(label, anchor_tuple)
    ]

    # Complete label_stub take_lane events for HOST_OUT in the build bound to
    # this accepted candidate (pre-group and lead-reservation phases included;
    # never another variant's trace).
    label_stub_events: list[dict[str, Any]] = []
    non_label_takes: list[dict[str, Any]] = []
    reads: list[bool] = [
        bool(value) for value in (build or {}).get("stubLaneReserveReads", [])
    ]
    for event in build_events:
        if event["kind"] != "take_lane":
            continue
        if event["phase"] == "label_stub" and event["net"] == TARGET_NET:
            label_stub_events.append({
                **{key: event.get(key) for key in (
                    "seq", "phase", "net", "success", "cells", "cellCount",
                    "tipConflictCells", "foreignOwnerCellsBefore",
                    "ownerCountsAfter", "ownersAllTargetAfter", "rejection",
                    "ownersAfter",
                    "labelPoint", "labelDirection", "labelPreview", "reach",
                    "lateralDeviation", "invocationId", "inLeadInvocation",
                    "grid",
                )},
            })
        if event["phase"] not in ("label_stub", "local_label_box_probe"):
            non_label_takes.append({
                "seq": event["seq"],
                "net": event["net"],
                "phase": event["phase"],
                "success": event["success"],
                "invocationId": event.get("invocationId"),
                "inLeadInvocation": event.get("inLeadInvocation"),
            })
    out["stubLaneReserveReadsOnBuild"] = reads
    out["labelStubTakeEvents"] = label_stub_events
    non_label_takes.sort(key=lambda item: item["seq"])
    out["earliestNonLabelTake"] = non_label_takes[0] if non_label_takes else None
    earliest_non_label_seq = non_label_takes[0]["seq"] if non_label_takes else None
    # "Flag/host branch" means the passes inside _lead_lane_reservations and
    # the flag seats it calls.  service_return and pending_run are earlier
    # promises made by _start_lead_lanes before any pass (543C/548L), so they
    # are disclosed separately and are not the branch this order claim is about.
    branch_phases = ("flag_branch", "planned_seat_or_other", "seat_wire_flags")
    branch_takes = [
        item for item in non_label_takes if item["phase"] in branch_phases
    ]
    earliest_branch_take = branch_takes[0] if branch_takes else None
    earliest_branch_seq = (
        earliest_branch_take["seq"] if earliest_branch_take else None
    )
    out["earliestFlagOrHostBranchTake"] = earliest_branch_take
    out["earlierNonLabelTakesBeforeLabel"] = []

    # Preferred delivery stub, computed from the production delivery ladder.
    runs = da._label_stub_candidates(label)
    delivery: dict[str, Any] = {"candidateCount": len(runs)}
    if runs:
        run = runs[0]
        points = [tuple(point) for point in run.points]
        delivery.update({
            "shape": getattr(run, "shape", None),
            "family": getattr(run, "family", None),
            "side": [_r6(value) for value in run.side],
            "points": [_pt(point) for point in points],
        })
    out["deliveryPreferredStub"] = delivery

    # A matching reservation: same variant/build invocation, same preview label,
    # same anchor and same box-derived direction.  Prefer a successful one.
    matched: list[dict[str, Any]] = []
    for event in label_stub_events:
        if event.get("labelPoint") != anchor:
            continue
        if event.get("labelDirection") != geometry_direction:
            continue
        matched.append(event)
    matched.sort(key=lambda item: (not item["success"], item["seq"]))
    reservation = matched[0] if matched else (label_stub_events[0] if label_stub_events else None)

    out["checks"] = {
        "exactlyOneHostOutLabel": True,
        "localFirstObservedContainsHostOut": TARGET_NET in observed_local_first,
        "localFirstLineTraceCaptured": len(observed_passes) > 0,
        "reservationMatchesFinalAnchorAndDirection": bool(matched),
        "previewAnchorMatchesFinal": bool(
            matched
            and all(
                [event["labelPreview"]["x"], event["labelPreview"]["y"]] == anchor
                for event in matched
            )
        ),
        "previewBboxMatchesFinal": bool(
            label_stub_events
            and all(
                event.get("labelPreview")
                and event["labelPreview"].get("bbox") == final_snapshot["bbox"]
                for event in label_stub_events
            )
        ),
        "previewLabelRecorded": {
            "final": final_snapshot,
            "reservationPreview": (
                label_stub_events[0].get("labelPreview")
                if label_stub_events else None
            ),
        },
        "stubLaneReserveReadsOnBuild": reads,
        "stubLaneReserveReadTrue": bool(reads) and all(reads),
        "reservationFound": reservation is not None,
        "reservationSuccess": bool(reservation and reservation["success"]),
        "anchorMatchesReservationPoint": bool(
            reservation and reservation.get("labelPoint") == anchor
        ),
        "reservationDirectionMatchesLabelBox": bool(
            reservation
            and reservation.get("labelDirection") == geometry_direction
        ),
        "productionLabelStubLaneMatchesBox": production_direction == geometry_direction,
        "labelStubLaneDirection": production_direction,
        "geometryDirection": geometry_direction,
        "reservationCellsOwnedByTarget": bool(
            reservation and reservation.get("ownersAllTargetAfter") is True
        ),
    }
    if reservation is not None:
        first_target_seq = min(
            event["seq"] for event in label_stub_events
        ) if label_stub_events else None
        out["firstLabelStubTakeSeq"] = first_target_seq
        out["order"] = {
            "firstLabelStubTakeSeq": first_target_seq,
            "earliestNonLabelTakeSeq": earliest_non_label_seq,
            "earliestFlagOrHostBranchTakeSeq": earliest_branch_seq,
            "labelReservationPrecedesFirstNonLabelTake": (
                first_target_seq is not None
                and (earliest_non_label_seq is None or first_target_seq < earliest_non_label_seq)
            ),
            "successfulReservationPrecedesFirstNonLabelTake": (
                bool(reservation["success"])
                and (
                    earliest_non_label_seq is None
                    or reservation["seq"] < earliest_non_label_seq
                )
            ),
            "labelReservationPrecedesFlagOrHostBranch": (
                first_target_seq is not None
                and (earliest_branch_seq is None or first_target_seq < earliest_branch_seq)
            ),
            "successfulReservationPrecedesFlagOrHostBranch": (
                bool(reservation["success"])
                and (
                    earliest_branch_seq is None
                    or reservation["seq"] < earliest_branch_seq
                )
            ),
        }
        out["earlierNonLabelTakesBeforeLabel"] = [
            item for item in non_label_takes
            if first_target_seq is not None and item["seq"] < first_target_seq
        ]
        out["reservation"] = {
            "seq": reservation["seq"],
            "success": reservation["success"],
            "reach": reservation.get("reach"),
            "cellCount": reservation["cellCount"],
            "cells": reservation["cells"],
            "labelPoint": reservation.get("labelPoint"),
            "labelDirection": reservation.get("labelDirection"),
            "ownerCountsAfter": reservation.get("ownerCountsAfter"),
            "ownersAllTargetAfter": reservation.get("ownersAllTargetAfter"),
            "ownersAfter": reservation.get("ownersAfter"),
            "rejection": reservation.get("rejection"),
            "invocationId": reservation.get("invocationId"),
            "inLeadInvocation": reservation.get("inLeadInvocation"),
            "grid": reservation.get("grid"),
            "precedesFirstNonLabelTake": out["order"][
                "successfulReservationPrecedesFirstNonLabelTake"
            ],
            "precedesFlagOrHostBranch": out["order"][
                "successfulReservationPrecedesFlagOrHostBranch"
            ],
        }
        reserved_cells = {tuple(cell) for cell in reservation["cells"]}
    else:
        out["order"] = {
            "firstLabelStubTakeSeq": None,
            "earliestNonLabelTakeSeq": earliest_non_label_seq,
            "earliestFlagOrHostBranchTakeSeq": earliest_branch_seq,
            "labelReservationPrecedesFirstNonLabelTake": False,
            "successfulReservationPrecedesFirstNonLabelTake": False,
            "labelReservationPrecedesFlagOrHostBranch": False,
            "successfulReservationPrecedesFlagOrHostBranch": False,
        }
        reserved_cells = set()

    # Delivery stub contract (only when the preferred run exists).
    if runs and reservation is not None:
        run = runs[0]
        points = [tuple(point) for point in run.points]
        grid = float(reservation.get("grid") or 5.0)
        delivery_cells = _axis_cells(points, grid)
        delivery_set = set(delivery_cells)
        out["checks"]["deliveryPreferredStartsAtAnchor"] = len(points) > 0 and [
            _r6(points[0][0]), _r6(points[0][1])
        ] == anchor
        out["checks"]["deliveryPreferredDirectionMatchesLabelBox"] = (
            [_r6(value) for value in run.side] == geometry_direction
        )
        out["checks"]["deliveryPreferredCellsSubsetOfReservationCells"] = (
            delivery_set <= reserved_cells
        )
        owners_after = reservation.get("ownersAfter") or {}
        out["checks"]["deliveryCellsUnownedByOtherNets"] = all(
            owners_after.get(str(_pt(cell))) == TARGET_NET for cell in delivery_set
        )
        out["deliveryCells"] = sorted(_pt(cell) for cell in delivery_set)
    else:
        out["checks"]["deliveryPreferredStartsAtAnchor"] = False
        out["checks"]["deliveryPreferredDirectionMatchesLabelBox"] = False
        out["checks"]["deliveryPreferredCellsSubsetOfReservationCells"] = False

    # No foreign planned LayoutSegment may use a reserved cell.
    violations: list[dict[str, Any]] = []
    if reservation is not None:
        grid = float(reservation.get("grid") or 5.0)
        for segment in plan.segments:
            if segment.net == TARGET_NET:
                continue
            for cell in _axis_cells(segment.points, grid):
                if cell in reserved_cells:
                    violations.append({"net": segment.net, "cell": _pt(cell)})
                    break
    out["checks"]["noForeignPlanSegmentOnReservation"] = not violations
    out["foreignPlanSegmentViolations"] = violations[:8]
    return out


def baseline() -> dict[str, Any]:
    return {
        "recordedBaselineHead": BASELINE_HEAD,
        "drawcompilerPath": "src/boardwise/engines/drawcompiler.py",
        "drawcompilerSha256": file_sha256(DRAWCOMPILER_PATH),
        "k1ReplaySha256": file_sha256(K1_REPLAY_PATH),
        "k1ReviewSha256": file_sha256(K1_REVIEW_PATH),
        "inputsManifestSha256": file_sha256(INPUTS / "manifest.json"),
        "pageBox": list(k1.PAGE_BOX),
        "productionCompile": (
            "boardwise.engines.drawcompiler.compile(CompileBudget("
            "page_box=(0,0,1170,825)))"
        ),
        "spyFunctions": list(SPY_FUNCTIONS),
        "spyMethod": (
            "Process-local wrappers installed on the current drawcompiler module "
            "attributes for the duration of one compile; originals are called with "
            "identical args/returns/objects and restored in finally.  Events are "
            "attached to one _lead_lane_reservations invocation, linked to its "
            "_build_one_variant variant, and an accepted candidate is linked by "
            "the identity of _Built.plan returned by _build_one_variant.  No "
            "production code, geometry, inputs or K1 evidence is modified."
        ),
    }


def collect_all() -> dict[str, Any]:
    return {
        "arms": {arm: collect_arm(arm) for arm in ARMS},
        "localFirstIsolation": collect_arm("t1", isolate_local_first=True),
    }


def build_review(arms: tuple[str, ...] = ARMS) -> dict[str, Any]:
    collected = collect_all()
    return {
        "schema": K2_SCHEMA,
        "recordedBaselineHead": BASELINE_HEAD,
        "baseline": baseline(),
        "targetNet": TARGET_NET,
        "arms": collected["arms"],
        "localFirstIsolation": collected["localFirstIsolation"],
        "isolationMethod": (
            "Same frozen T1 inputs and production compile, with only the "
            "process-local _pre_group_label_lanes wrapper returning (None, None). "
            "This is not the production T1 trace; it isolates the later "
            "_lead_lane_reservations local_first branch (29120-29124)."
        ),
        "limitations": list(CANDIDATE_LIMITATIONS),
        "notDone": [
            "K3 glyph/width rulers",
            "K4 separate-runs visibility semantics",
            "K5 local fallback/P44/visual/native/live review",
            "Production mutations (the main agent performs them independently)",
            "Native editor writeback, native render and host-font ink",
        ],
    }


def main() -> None:
    review = build_review()
    REVIEW_PATH.write_text(
        json.dumps(review, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    rows = list(review["arms"].items()) + [
        ("localFirstIsolation", review["localFirstIsolation"])
    ]
    for arm, row in rows:
        print(
            f"{arm}: inputStubLaneReserve={row['inputStubLaneReserve']} "
            f"compileOk={row['compileOk']} candidates={row['candidateCount']} "
            f"rejected={len(row['rejected'])} builds={len(row['builds'])}"
        )
        for build in row["builds"]:
            print(
                f"  build[{build['buildId']}] variant={build['variant']} "
                f"planProduced={build['planProduced']} "
                f"invocations={build['invocationIds']} "
                f"acceptedCandidate={build.get('acceptedCandidateIndex')}"
            )
        for candidate in row["candidates"]:
            host = candidate["hostOut"]
            print(
                f"  candidate[{candidate['index']}] variant={host['variant']} "
                f"geometry={candidate['geometrySha256'][:16]} "
                f"savedHard={len(candidate['saved']['hard'])} "
                f"savedGrammar={len(candidate['saved']['grammar'])} "
                f"pinOk={candidate['pinAudit']['ok']} "
                f"labels={host['labelCount']} segments={host['layoutSegmentCount']} "
                f"order={host.get('order')} checks={host['checks']}"
            )
            reservation = host.get("reservation")
            if reservation:
                print(
                    f"    reservation seq={reservation['seq']} "
                    f"success={reservation['success']} reach={reservation['reach']} "
                    f"cells={reservation['cells']} ownerCounts={reservation['ownerCountsAfter']}"
                )
                print(f"    rejection={reservation['rejection']}")
            print(f"    delivery={host.get('deliveryPreferredStub')}")
        for item in row["rejected"]:
            print(
                f"  rejected variant={item['variant']} category="
                f"{(item['failure'] or {}).get('category')} subject="
                f"{(item['failure'] or {}).get('subject')} reason="
                f"{(item['reason'] or '')[:220]}"
            )
    print(REVIEW_PATH)


if __name__ == "__main__":
    main()
