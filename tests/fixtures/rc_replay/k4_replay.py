"""717K-K4 replay: per-carrier visible OUT names under the production compiler.

This script calls the frozen T0/T3 inputs through the current production
``drawcompiler.compile`` on every invocation.  A narrow in-process spy binds
events to the ``plan`` object of each accepted ``_Built`` build; production
``readability.derive_netlist`` groups the OUT segments into conductors and
production ``readability._on_polyline`` binds every label anchor to the
conductor that carries it.  No production file is edited, no plan is built by
hand, and no bridge, daemon, editor or real project is contacted.
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

EVIDENCE_DIR = Path(__file__).resolve().parent
INPUTS = EVIDENCE_DIR / "inputs"
REVIEW_PATH = EVIDENCE_DIR / "k4-review.json"
DRAWCOMPILER_PATH = SRC / "boardwise" / "engines" / "drawcompiler.py"
READABILITY_PATH = SRC / "boardwise" / "engines" / "readability.py"
TEST_PATH = ROOT / "tests" / "test_717k_rc_mechanism_experiment.py"
K1_REPLAY_PATH = EVIDENCE_DIR / "k1_replay.py"
K1_REVIEW_PATH = EVIDENCE_DIR / "k1-review.json"
K2_REPLAY_PATH = EVIDENCE_DIR / "k2_replay.py"
K2_REVIEW_PATH = EVIDENCE_DIR / "k2-review.json"
K3_REPLAY_PATH = EVIDENCE_DIR / "k3_replay.py"
K3_REVIEW_PATH = EVIDENCE_DIR / "k3-review.json"

K4_SCHEMA = "boardwise.717k-k4-review/1"
BASELINE_HEAD = "60e2276da096f942b0f9ff71919ce5f0c52eb73c"
ARMS = ("t0", "t3")
EXPECTED_OUT_PINS = ("C1.1", "R1.2", "R2.1")
KEPT_NETS = ("VIN", "GND", "HOST_OUT")
TOL = 1e-9


def _load_k1():
    name = "boardwise_717k_k1_replay_for_k4"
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

from boardwise.core import layoutplan as lp  # noqa: E402
from boardwise.engines import drawcompiler as dc  # noqa: E402
from boardwise.engines import readability as rd  # noqa: E402


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _r6(value: Any) -> float:
    return round(float(value), 6)


def _point(point: Any) -> list[float]:
    return [_r6(point[0]), _r6(point[1])]


def _same_point(left: Any, right: Any, tolerance: float = 1e-6) -> bool:
    return (
        math.isclose(float(left[0]), float(right[0]), rel_tol=0.0, abs_tol=tolerance)
        and math.isclose(float(left[1]), float(right[1]), rel_tol=0.0, abs_tol=tolerance)
    )


def _cell_bounds(cells: set[tuple[float, float]]) -> list[list[float]] | None:
    if not cells:
        return None
    xs = [float(cell[0]) for cell in cells]
    ys = [float(cell[1]) for cell in cells]
    return [[_r6(min(xs)), _r6(min(ys))], [_r6(max(xs)), _r6(max(ys))]]


def _cell_bounds_equal_bbox(
    cell_bounds: Any, bbox: Any, tolerance: float = 1e-6
) -> bool:
    if not cell_bounds:
        return False
    flat = [
        float(cell_bounds[0][0]),
        float(cell_bounds[0][1]),
        float(cell_bounds[1][0]),
        float(cell_bounds[1][1]),
    ]
    return all(
        math.isclose(left, float(right), rel_tol=0.0, abs_tol=tolerance)
        for left, right in zip(flat, bbox)
    )


class BuildSpy:
    """Read-only spy for one compile, with optional in-process controls.

    Only three production callables are wrapped:

    * ``_Built.__init__`` attaches the events seen in the current build to
      ``built.plan`` by object identity (the plan is also kept strongly
      referenced, so an id cannot be recycled while recording);
    * ``_build_one_variant`` is only a scope marker: it opens/closes the event
      window of one real build so a refused attempt's calls cannot be attached
      to the next accepted plan;
    * ``_reserve_local_label_box`` records every argument and the cells that
      this build actually returned; ``empty_reservations=True`` is the M4
      control and returns an empty set;
    * ``_native_label_visibility`` records the arguments and the effective
      ``separate_runs`` value; ``force_separate_runs=False`` is the M3 control.

    All three originals are restored by :meth:`__exit__` in ``finally``.
    """

    def __init__(
        self,
        out_net: str,
        *,
        force_separate_runs: bool | None = None,
        empty_reservations: bool = False,
    ) -> None:
        self.out_net = out_net
        self.force_separate_runs = force_separate_runs
        self.empty_reservations = empty_reservations
        self.events: list[dict[str, Any]] = []
        self._frames: list[dict[str, Any]] = []
        self.builds: dict[int, dict[str, Any]] = {}
        self._originals: dict[str, Any] = {}

    def __enter__(self) -> "BuildSpy":
        self._originals = {
            "built_init": dc._Built.__init__,
            "build": dc._build_one_variant,
            "reserve": dc._reserve_local_label_box,
            "visibility": dc._native_label_visibility,
        }
        original_init = self._originals["built_init"]
        original_build = self._originals["build"]
        original_reserve = self._originals["reserve"]
        original_visibility = self._originals["visibility"]
        spy = self
        out_net = self.out_net

        def wrapped_build(*args, **kwargs):
            frame = {"start": len(spy.events), "record": None, "consumed": None}
            spy._frames.append(frame)
            try:
                return original_build(*args, **kwargs)
            finally:
                spy._frames.pop()
                record = frame["record"]
                if record is not None:
                    extra = spy.events[frame["consumed"]:]
                    record["reservations"].extend(
                        event for event in extra if event["kind"] == "reserve"
                    )
                    record["visibility"].extend(
                        event for event in extra if event["kind"] == "visibility"
                    )

        def wrapped_init(built, *args, **kwargs):
            original_init(built, *args, **kwargs)
            plan = built.plan
            frame = spy._frames[-1] if spy._frames else {
                "start": 0, "record": None, "consumed": None
            }
            pending = spy.events[frame["start"]:]
            record = {
                "plan": plan,
                "reservations": [
                    event for event in pending if event["kind"] == "reserve"
                ],
                "visibility": [
                    event for event in pending if event["kind"] == "visibility"
                ],
            }
            spy.builds[id(plan)] = record
            frame["record"] = record
            frame["consumed"] = len(spy.events)

        def wrapped_reserve(
            router, net_id, far, direction, point, part_id, occupied, taken, tips
        ):
            cells = original_reserve(
                router, net_id, far, direction, point, part_id, occupied, taken, tips
            )
            returned = set() if spy.empty_reservations else cells
            spy.events.append({
                "kind": "reserve",
                "net": str(net_id),
                "far": _point(far),
                "direction": _point(direction),
                "point": _point(point),
                "partId": str(part_id),
                "cellCount": len(returned),
                "cellBounds": _cell_bounds(returned),
                "cells": [
                    _point(cell) for cell in sorted(
                        (float(item[0]), float(item[1])) for item in returned
                    )
                ],
            })
            return returned

        def wrapped_visibility(
            labels, segments, flag_nets, sides=None, separate_runs=False
        ):
            before = [
                str(label.text_mode) for label in labels
                if str(label.net) == out_net
            ]
            effective = (
                spy.force_separate_runs
                if spy.force_separate_runs is not None
                else bool(separate_runs)
            )
            note = original_visibility(
                labels, segments, flag_nets, sides=sides,
                separate_runs=effective,
            )
            after = [
                {
                    "partId": str(getattr(label, "part_id", "")),
                    "x": _r6(label.x),
                    "y": _r6(label.y),
                    "text": str(label.text),
                    "textMode": str(getattr(label, "text_mode", "")),
                }
                for label in labels
                if str(label.net) == out_net
            ]
            spy.events.append({
                "kind": "visibility",
                "requestedSeparateRuns": bool(separate_runs),
                "effectiveSeparateRuns": bool(effective),
                "nativeOutBefore": sum(1 for mode in before if mode == lp.TEXT_MODE_NATIVE),
                "outLabelsAfter": after,
                "returnedNote": str(note),
            })
            return note

        dc._build_one_variant = wrapped_build
        dc._Built.__init__ = wrapped_init
        dc._reserve_local_label_box = wrapped_reserve
        dc._native_label_visibility = wrapped_visibility
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        dc._build_one_variant = self._originals["build"]
        dc._Built.__init__ = self._originals["built_init"]
        dc._reserve_local_label_box = self._originals["reserve"]
        dc._native_label_visibility = self._originals["visibility"]

    def record_for(self, plan: Any) -> dict[str, Any]:
        record = self.builds.get(id(plan))
        assert record is not None and record["plan"] is plan, (
            "accepted candidate plan has no _Built identity binding in this build"
        )
        return record


def run_spied(
    arm: str,
    book: dict[str, Any] | None = None,
    *,
    force_separate_runs: bool | None = None,
    empty_reservations: bool = False,
):
    loaded = k1.load_arm(arm)
    book = book if book is not None else k1.load_profiles()
    with BuildSpy(
        loaded["out_net"],
        force_separate_runs=force_separate_runs,
        empty_reservations=empty_reservations,
    ) as spy:
        _loaded, result = k1.compile_arm(arm, book)
    return loaded, result, spy


def collect_compiled(book: dict[str, Any] | None = None):
    book = book if book is not None else k1.load_profiles()
    return {arm: run_spied(arm, book) for arm in ARMS}


def _out_pins(loaded: dict[str, Any]) -> list[str]:
    net = loaded["circuit"].net(loaded["out_net"])
    assert net is not None
    return sorted(str(member) for member in net.members)


def _component_analysis(plan: Any, loaded: dict[str, Any], book: dict[str, Any]) -> dict[str, Any]:
    out_net = loaded["out_net"]
    derived = rd.derive_netlist(plan, book)
    groups: dict[tuple[int, ...], list[int]] = {}
    for index, group in derived.segment_conductors.items():
        if str(plan.segments[index].net) == out_net:
            groups.setdefault(tuple(int(item) for item in group), []).append(index)

    out_labels = []
    for label_index, label in enumerate(plan.labels):
        if str(label.net) != out_net:
            continue
        anchor = (float(label.x), float(label.y))
        bound = []
        for group, indices in groups.items():
            if any(
                rd._on_polyline(anchor, plan.segments[index].points)
                for index in indices
            ):
                bound.append(list(group))
        out_labels.append({
            "index": label_index,
            "net": str(label.net),
            "text": str(label.text),
            "partId": str(getattr(label, "part_id", "")),
            "anchor": _point(anchor),
            "bbox": [_r6(value) for value in label.bbox],
            "textMode": str(getattr(label, "text_mode", "")),
            "boundConductors": sorted(bound),
        })

    components = []
    for group, indices in sorted(groups.items()):
        pins = [str(pin) for pin in derived.conductor_pins.get(group, ())]
        names = [str(name) for name in derived.conductor_names.get(group, ())]
        label_indices = [
            label["index"] for label in out_labels
            if list(group) in label["boundConductors"]
        ]
        by_index = {label["index"]: label for label in out_labels}
        visible = [
            index for index in label_indices
            if by_index[index]["textMode"] == lp.TEXT_MODE_NATIVE
            and by_index[index]["text"] == out_net
        ]
        hidden = [
            index for index in label_indices
            if by_index[index]["textMode"] == lp.TEXT_MODE_NATIVE_HIDDEN
        ]
        other = [
            index for index in label_indices
            if by_index[index]["textMode"] not in (
                lp.TEXT_MODE_NATIVE, lp.TEXT_MODE_NATIVE_HIDDEN
            )
        ]
        components.append({
            "conductorKey": list(group),
            "segmentIndices": indices,
            "pins": sorted(pins),
            "names": names,
            "labelIndices": label_indices,
            "visibleLabelIndices": visible,
            "hiddenLabelIndices": hidden,
            "otherLabelIndices": other,
        })

    mode_counts = {
        lp.TEXT_MODE_NATIVE: 0,
        lp.TEXT_MODE_NATIVE_HIDDEN: 0,
        "other": 0,
    }
    for label in out_labels:
        mode = label["textMode"]
        if mode == lp.TEXT_MODE_NATIVE:
            mode_counts[lp.TEXT_MODE_NATIVE] += 1
        elif mode == lp.TEXT_MODE_NATIVE_HIDDEN:
            mode_counts[lp.TEXT_MODE_NATIVE_HIDDEN] += 1
        else:
            mode_counts["other"] += 1
    return {
        "derivedSegmentConductorCount": len(derived.segment_conductors),
        "derivedConductorNames": [
            {"conductor": list(group), "names": [str(name) for name in names]}
            for group, names in sorted(derived.conductor_names.items())
            if out_net in {str(name) for name in names}
        ],
        "components": components,
        "labels": out_labels,
        "labelSummary": {
            "total": len(out_labels),
            "native": mode_counts[lp.TEXT_MODE_NATIVE],
            "nativeHidden": mode_counts[lp.TEXT_MODE_NATIVE_HIDDEN],
            "other": mode_counts["other"],
            "visibleSameName": sum(
                1 for label in out_labels
                if label["textMode"] == lp.TEXT_MODE_NATIVE
                and label["text"] == out_net
            ),
        },
    }


def _reservation_matches(
    label: dict[str, Any], reservations: list[dict[str, Any]], out_net: str
) -> list[int]:
    return [
        index for index, reservation in enumerate(reservations)
        if reservation["net"] == out_net
        and reservation["partId"] == label["partId"]
        and _same_point(reservation["far"], label["anchor"])
        and int(reservation["cellCount"]) > 0
    ]


def assert_out_carrier_contract(arm: str, candidate: dict[str, Any]) -> None:
    """The positive K4 assertions, shared by the test and the M3/M4 controls."""
    out_net = candidate["outNet"]
    assert candidate["buildBinding"]["boundToAcceptedBuiltPlan"] is True, (
        "candidate payload is not bound to the accepted _Built.plan identity"
    )
    assert candidate["source"]["matchesParsedInputFiles"] is True, (
        "candidate source does not match the parsed frozen inputs"
    )
    assert candidate["sourceOutPins"] == list(EXPECTED_OUT_PINS), (
        f"OUT source pins changed: {candidate['sourceOutPins']}"
    )
    components = candidate["outComponents"]
    labels = {label["index"]: label for label in candidate["outLabels"]}
    reservations = candidate["outReservations"]
    expected_pins = set(candidate["sourceOutPins"])

    if arm == "t0":
        assert len(components) == 1, (
            f"T0 OUT must be one continuous conductor, got {len(components)} components"
        )
        component = components[0]
        assert set(component["pins"]) == expected_pins, (
            f"T0 single OUT component covers {component['pins']}, "
            f"expected {sorted(expected_pins)}"
        )
        assert component["labelIndices"] == [], (
            "T0 continuous OUT must not carry a local label"
        )
        assert candidate["outLabelSummary"]["total"] == 0, (
            "T0 OUT must be expressed as a continuous solid wire without labels"
        )
    elif arm == "t3":
        assert components, "T3 OUT has no conductor component"
        seen_pins: list[str] = []
        seen_labels: list[int] = []
        for component in components:
            assert len(component["pins"]) == 1, (
                f"T3 OUT component {component['conductorKey']} has pins "
                f"{component['pins']}; expected one pin per discontinuous carrier"
            )
            assert component["names"] and out_net in component["names"], (
                f"T3 OUT component {component['pins']} has derived names "
                f"{component['names']}"
            )
            component_labels = [
                labels[index] for index in component["labelIndices"]
            ]
            visible = [
                label for label in component_labels
                if label["textMode"] == lp.TEXT_MODE_NATIVE
                and label["text"] == out_net
            ]
            hidden = [
                label for label in component_labels
                if label["textMode"] == lp.TEXT_MODE_NATIVE_HIDDEN
            ]
            other = [
                label for label in component_labels
                if label["textMode"] not in (
                    lp.TEXT_MODE_NATIVE, lp.TEXT_MODE_NATIVE_HIDDEN
                )
            ]
            assert len(visible) == 1, (
                f"T3 OUT component pins={component['pins']} has "
                f"visible={len(visible)} hidden={len(hidden)}; expected one "
                "visible same-name native label per discontinuous carrier"
            )
            assert len(hidden) == 0, (
                f"T3 OUT component pins={component['pins']} has "
                f"{len(hidden)} native-hidden label(s)"
            )
            assert len(other) == 0, (
                f"T3 OUT component pins={component['pins']} has "
                f"{len(other)} label(s) outside native/native-hidden"
            )
            for label in visible:
                matches = _reservation_matches(label, reservations, out_net)
                assert matches, (
                    f"OUT label partId={label['partId']} anchor={label['anchor']} "
                    "has no same-build reservation with same net/partId, "
                    "far==anchor and cellCount>0"
                )
            seen_pins.extend(component["pins"])
            seen_labels.extend(component["labelIndices"])
        assert sorted(seen_pins) == sorted(expected_pins), (
            f"T3 OUT components cover pins {sorted(seen_pins)}, "
            f"expected {sorted(expected_pins)}"
        )
        assert len(seen_labels) == len(set(seen_labels)), (
            "a T3 OUT label anchor binds to more than one conductor component"
        )
        assert sorted(seen_labels) == sorted(labels), (
            "a T3 OUT label anchor does not bind to any conductor component"
        )
        summary = candidate["outLabelSummary"]
        assert summary["native"] == len(components), (
            f"T3 promised {len(components)} visible carriers, got "
            f"{summary['native']} native labels"
        )
        assert summary["visibleSameName"] == len(components), (
            f"T3 visible same-name labels={summary['visibleSameName']}, "
            f"components={len(components)}"
        )
        assert summary["nativeHidden"] == 0, (
            f"T3 has {summary['nativeHidden']} native-hidden OUT label(s)"
        )
        assert summary["other"] == 0, (
            f"T3 has {summary['other']} OUT label(s) outside native/native-hidden"
        )
        calls = [
            call for call in candidate["visibilityCalls"]
            if call["requestedSeparateRuns"] is True
        ]
        assert len(calls) == 1, (
            f"expected one production _native_label_visibility call in this build, "
            f"got {len(calls)}"
        )
        assert all(call["effectiveSeparateRuns"] is True for call in calls), (
            "the production visibility call ran with separate_runs=False"
        )
    else:
        raise AssertionError(f"unexpected K4 arm {arm!r}")

    assert candidate["saved"]["hard"] == [], candidate["saved"]["hard"]
    assert candidate["saved"]["grammar"] == [], candidate["saved"]["grammar"]
    assert candidate["independent"]["ok"] is True
    assert candidate["independent"]["hard"] == []
    assert candidate["independent"]["grammar"] == []
    assert candidate["pinAudit"]["ok"] is True
    assert candidate["pinAudit"]["declaredPinCount"] == 11
    assert len(candidate["pinAudit"]["perPin"]) == 11
    assert all(row["ok"] for row in candidate["pinAudit"]["perPin"])
    assert candidate["collisionLedger"]["collisionPairs"] == []


def candidate_payload(
    index: int,
    plan: Any,
    loaded: dict[str, Any],
    book: dict[str, Any],
    spy: BuildSpy,
) -> dict[str, Any]:
    out_net = loaded["out_net"]
    record = spy.record_for(plan)
    analysis = _component_analysis(plan, loaded, book)
    out_reservations = [
        {key: value for key, value in event.items() if key != "kind"}
        for event in record["reservations"]
        if event["net"] == out_net
    ]
    for label in analysis["labels"]:
        matches = _reservation_matches(label, out_reservations, out_net)
        label["reservationMatches"] = [
            {
                "reservationIndex": match,
                "far": out_reservations[match]["far"],
                "cellCount": out_reservations[match]["cellCount"],
                "cellBounds": out_reservations[match]["cellBounds"],
                "trialCellBoundsEqualsFinalBbox": _cell_bounds_equal_bbox(
                    out_reservations[match]["cellBounds"], label["bbox"]
                ),
            }
            for match in matches
        ]
    mode_counts: dict[str, int] = {}
    for label in plan.labels:
        mode = str(getattr(label, "text_mode", "") or "plain")
        mode_counts[mode] = mode_counts.get(mode, 0) + 1
    return {
        "index": index,
        "outNet": out_net,
        "sourceOutPins": _out_pins(loaded),
        "geometrySha256": plan.geometry_sha256(),
        "provenanceSha256": plan.provenance_sha256(),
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
        "independent": k1.independent_check(
            plan, loaded["circuit"], loaded["presentation"], book
        ),
        "pinAudit": k1.audit_netlist(plan, loaded["circuit"], book),
        "collisionLedger": k1.collision_ledger(plan, book),
        "buildBinding": {
            "boundToAcceptedBuiltPlan": True,
            "reservationEventsInBuild": len(record["reservations"]),
            "visibilityCallsInBuild": len(record["visibility"]),
            "reservationSource": "same _Built.plan object build",
        },
        "outComponents": analysis["components"],
        "outLabels": analysis["labels"],
        "outLabelSummary": analysis["labelSummary"],
        "derivedSegmentConductorCount": analysis["derivedSegmentConductorCount"],
        "derivedConductorNames": analysis["derivedConductorNames"],
        "outReservations": out_reservations,
        "visibilityCalls": [
            {key: value for key, value in event.items() if key != "kind"}
            for event in record["visibility"]
        ],
        "allLabelTextModes": dict(sorted(mode_counts.items())),
    }


def arm_payload(
    arm: str,
    loaded: dict[str, Any],
    result: Any,
    book: dict[str, Any],
    spy: BuildSpy,
) -> dict[str, Any]:
    return {
        "arm": arm,
        "outNet": loaded["out_net"],
        "sourceOutPins": _out_pins(loaded),
        "compileOk": bool(result.ok),
        "candidateCount": len(result.candidates),
        "failures": [k1.finding_json(value) for value in result.failures],
        "candidates": [
            candidate_payload(index, plan, loaded, book, spy)
            for index, plan in enumerate(result.candidates)
        ],
    }


def _declaration_comparison() -> dict[str, Any]:
    t0 = k1.load_arm("t0")
    t3 = k1.load_arm("t3")
    p0 = t0["presentation_raw"]
    p3 = t3["presentation_raw"]
    p0_with_t3_obligations = copy.deepcopy(p0)
    p0_with_t3_obligations["localLabelObligations"] = copy.deepcopy(
        p3.get("localLabelObligations")
    )
    other0 = {key: value for key, value in p0.items() if key != "localLabelObligations"}
    other3 = {key: value for key, value in p3.items() if key != "localLabelObligations"}
    return {
        "circuitFileDigestsEqual": (
            t0["circuit_file_sha256"] == t3["circuit_file_sha256"]
        ),
        "circuitNormalizedDigestsEqual": (
            t0["circuit_normalized_sha256"] == t3["circuit_normalized_sha256"]
        ),
        "circuitRawEqual": t0["circuit_raw"] == t3["circuit_raw"],
        "presentationOtherFieldsIdentical": other0 == other3,
        "t0PlusOutLocalLabelObligationsEqualsT3": (
            p0_with_t3_obligations == p3
        ),
        "t0LocalLabelObligations": p0.get("localLabelObligations"),
        "t3LocalLabelObligations": p3.get("localLabelObligations"),
        "labelPolicy": {"t0": p0.get("labelPolicy"), "t3": p3.get("labelPolicy")},
        "textPlacement": {
            "t0": p0.get("textPlacement"), "t3": p3.get("textPlacement")
        },
        "grammarRef": {"t0": p0.get("grammarRef"), "t3": p3.get("grammarRef")},
        "keptNets": list(KEPT_NETS),
    }


def _preserved_policy_summary(compiled: dict[str, Any]) -> dict[str, Any]:
    arms: dict[str, Any] = {}
    for arm in ARMS:
        loaded, result, _spy = compiled[arm]
        candidates = []
        for index, plan in enumerate(result.candidates):
            flags: dict[tuple[str, str], int] = {}
            labels: dict[tuple[str, str], int] = {}
            for symbol in plan.power_symbols:
                if str(symbol.net) not in KEPT_NETS:
                    continue
                key = (str(symbol.net), str(symbol.symbol_ref))
                flags[key] = flags.get(key, 0) + 1
            for label in plan.labels:
                if str(label.net) not in KEPT_NETS:
                    continue
                key = (str(label.net), str(getattr(label, "text_mode", "")))
                labels[key] = labels.get(key, 0) + 1
            candidates.append({
                "index": index,
                "flagsByNetAndSymbol": [
                    {"net": net, "symbolRef": ref, "count": count}
                    for (net, ref), count in sorted(flags.items())
                ],
                "labelsByNetAndTextMode": [
                    {"net": net, "textMode": mode, "count": count}
                    for (net, mode), count in sorted(labels.items())
                ],
            })
        arms[arm] = candidates
    signatures = {
        arm: [
            {key: value for key, value in candidate.items() if key != "index"}
            for candidate in rows
        ]
        for arm, rows in arms.items()
    }
    every_row = [row for rows in signatures.values() for row in rows]
    identical = bool(every_row) and all(row == every_row[0] for row in every_row)
    return {
        "comparison": "policy, count, symbolRef and textMode only; origins not compared",
        "byArm": arms,
        "identicalAcrossT0AndT3": identical,
    }


def _negative_candidate(
    arm: str, index: int, plan: Any, loaded: dict[str, Any], book: dict[str, Any],
    spy: BuildSpy,
) -> dict[str, Any]:
    payload = candidate_payload(index, plan, loaded, book, spy)
    rejected = False
    error = ""
    try:
        assert_out_carrier_contract(arm, payload)
    except AssertionError as exc:
        rejected = True
        error = str(exc)
    return {
        "index": index,
        "outLabelSummary": payload["outLabelSummary"],
        "outComponents": payload["outComponents"],
        "outLabels": payload["outLabels"],
        "outReservationCellCounts": [
            reservation["cellCount"] for reservation in payload["outReservations"]
        ],
        "outReservations": payload["outReservations"],
        "visibilityCalls": payload["visibilityCalls"],
        "positiveAssertionRejected": rejected,
        "positiveAssertionError": error,
    }


def _negative_control(
    book: dict[str, Any], arm: str, **spy_options: Any
) -> dict[str, Any]:
    loaded, result, spy = run_spied(arm, book, **spy_options)
    candidates = [
        _negative_candidate(arm, index, plan, loaded, book, spy)
        for index, plan in enumerate(result.candidates)
    ]
    return {
        "arm": arm,
        "compileOk": bool(result.ok),
        "candidateCount": len(result.candidates),
        "options": spy_options,
        "candidates": candidates,
        "allPositiveAssertionsRejected": bool(candidates) and all(
            row["positiveAssertionRejected"] for row in candidates
        ),
    }


def collect_negative_controls(book: dict[str, Any] | None = None) -> dict[str, Any]:
    book = book if book is not None else k1.load_profiles()
    return {
        "M3": _negative_control(book, "t3", force_separate_runs=False),
        "M4": _negative_control(book, "t3", empty_reservations=True),
    }


def baseline() -> dict[str, Any]:
    return {
        "recordedBaselineHead": BASELINE_HEAD,
        "drawcompilerPath": "src/boardwise/engines/drawcompiler.py",
        "drawcompilerSha256": file_sha256(DRAWCOMPILER_PATH),
        "readabilitySha256": file_sha256(READABILITY_PATH),
        "testSha256": file_sha256(TEST_PATH),
        "k4ReplaySha256": file_sha256(Path(__file__)),
        "k1ReplaySha256": file_sha256(K1_REPLAY_PATH),
        "k1ReviewSha256": file_sha256(K1_REVIEW_PATH),
        "k2ReplaySha256": file_sha256(K2_REPLAY_PATH),
        "k2ReviewSha256": file_sha256(K2_REVIEW_PATH),
        "k3ReplaySha256": file_sha256(K3_REPLAY_PATH),
        "k3ReviewSha256": file_sha256(K3_REVIEW_PATH),
        "inputsManifestSha256": file_sha256(k1.INPUTS / "manifest.json"),
        "pageBox": list(k1.PAGE_BOX),
        "productionCompile": (
            "boardwise.engines.drawcompiler.compile(CompileBudget("
            "page_box=(0,0,1170,825)))"
        ),
        "spyScope": (
            "narrow in-process wrappers around _Built.__init__ (identity binding "
            "only), _reserve_local_label_box and _native_label_visibility; "
            "restored in finally"
        ),
    }


def build_review(compiled: dict[str, Any] | None = None) -> dict[str, Any]:
    book = k1.load_profiles()
    compiled = compiled if compiled is not None else collect_compiled(book)
    return {
        "schema": K4_SCHEMA,
        "recordedBaselineHead": BASELINE_HEAD,
        "baseline": baseline(),
        "declarationComparison": _declaration_comparison(),
        "preservedPolicy": _preserved_policy_summary(compiled),
        "arms": {
            arm: arm_payload(
                arm, compiled[arm][0], compiled[arm][1], book, compiled[arm][2]
            )
            for arm in ARMS
        },
        "negativeControls": collect_negative_controls(book),
        "measurementScope": (
            "Every candidate returned by the production compiler is measured. "
            "OUT conductors come from production derive_netlist "
            "(segment_conductors/conductor_pins/conductor_names); every OUT "
            "label anchor is bound to a conductor with production _on_polyline; "
            "reservations and visibility calls come only from the in-process spy "
            "bound to that candidate's _Built.plan build."
        ),
        "notDone": [
            "K5 local fallback, P44, independent visual and native writeback",
            "Production on-disk mutations (the lead runs them independently) and "
            "restoration SHA checks",
            "Full/L3 suite, real project access, editor/bridge/daemon interaction",
            "Final native conductor geometry, host ink or rendered visual pass",
        ],
    }


def main() -> None:
    book = k1.load_profiles()
    compiled = collect_compiled(book)
    review = build_review(compiled)
    REVIEW_PATH.write_text(
        json.dumps(review, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    declarations = review["declarationComparison"]
    print(
        "declarations "
        f"circuitRawEqual={declarations['circuitRawEqual']} "
        "presentationOtherFieldsIdentical="
        f"{declarations['presentationOtherFieldsIdentical']} "
        "t0PlusOutLocalLabelObligationsEqualsT3="
        f"{declarations['t0PlusOutLocalLabelObligationsEqualsT3']}"
    )
    policy = review["preservedPolicy"]
    print(
        "preservedPolicy identicalAcrossT0AndT3="
        f"{policy['identicalAcrossT0AndT3']}"
    )
    for arm, row in review["arms"].items():
        print(
            f"{arm}: compileOk={row['compileOk']} "
            f"candidateCount={row['candidateCount']}"
        )
        for candidate in row["candidates"]:
            summary = candidate["outLabelSummary"]
            print(
                f"  candidate[{candidate['index']}] "
                f"OUTcomponents={len(candidate['outComponents'])} "
                f"native={summary['native']} "
                f"nativeHidden={summary['nativeHidden']} "
                f"sameNameVisible={summary['visibleSameName']} "
                f"outReservationCalls={len(candidate['outReservations'])} "
                f"visibilityCalls={len(candidate['visibilityCalls'])}"
            )
            for component in candidate["outComponents"]:
                print(
                    f"    component pins={component['pins']} "
                    f"names={component['names']} "
                    f"visible={len(component['visibleLabelIndices'])} "
                    f"hidden={len(component['hiddenLabelIndices'])}"
                )
            for label in candidate["outLabels"]:
                matches = [
                    {
                        "far": match["far"],
                        "cellCount": match["cellCount"],
                        "cellBounds": match["cellBounds"],
                        "trialCellBoundsEqualsFinalBbox": match[
                            "trialCellBoundsEqualsFinalBbox"
                        ],
                    }
                    for match in label["reservationMatches"]
                ]
                print(
                    f"    label partId={label['partId']} "
                    f"anchor={label['anchor']} textMode={label['textMode']!r} "
                    f"reservationMatches={matches}"
                )
    for name, control in review["negativeControls"].items():
        print(
            f"{name}: compileOk={control['compileOk']} "
            f"candidateCount={control['candidateCount']} "
            f"allPositiveAssertionsRejected="
            f"{control['allPositiveAssertionsRejected']}"
        )
        for candidate in control["candidates"]:
            summary = candidate["outLabelSummary"]
            visible = [
                len(component["visibleLabelIndices"])
                for component in candidate["outComponents"]
            ]
            print(
                f"  candidate[{candidate['index']}] native={summary['native']} "
                f"nativeHidden={summary['nativeHidden']} "
                f"visiblePerComponent={visible} "
                f"outReservationCellCounts="
                f"{candidate['outReservationCellCounts']} "
                f"rejected={candidate['positiveAssertionRejected']} "
                f"error={candidate['positiveAssertionError']}"
            )
    print(REVIEW_PATH)


if __name__ == "__main__":
    main()
