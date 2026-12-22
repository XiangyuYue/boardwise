"""717K-K1 replay: frozen inputs, production compile/check evidence and negative controls.

This script is evidence-only.  It does not draw a LayoutPlan, route wires, change
geometry, load a real project or contact the bridge/daemon.  Every candidate is
produced by the production compiler from the JSON files in ``inputs/``.
"""
from __future__ import annotations

import hashlib
import json
import sys
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolProfile
from boardwise.engines import drawcompiler as dc
from boardwise.engines import readability
from boardwise.engines.drawapply import load_library

EVIDENCE_DIR = Path(__file__).resolve().parent
INPUTS = EVIDENCE_DIR / "inputs"
REVIEW_PATH = EVIDENCE_DIR / "k1-review.json"
PROFILES_PATH = INPUTS / "profiles.json"
MANIFEST_PATH = INPUTS / "manifest.json"
DRAWCOMPILER_PATH = ROOT / "src" / "boardwise" / "engines" / "drawcompiler.py"

# The workload's fixed diagnostic page, matching the 717K planning probe.  It is
# not tuned and is not a live page-size claim.
PAGE_BOX = (0.0, 0.0, 1170.0, 825.0)
BASELINE_HEAD = "60e2276da096f942b0f9ff71919ce5f0c52eb73c"

ARMS: dict[str, dict[str, str]] = {
    "t0": {"circuit": "out.circuit.json", "presentation": "t0.presentation.json", "outNet": "OUT"},
    "t1": {"circuit": "out.circuit.json", "presentation": "t1.presentation.json", "outNet": "OUT"},
    "t2a": {"circuit": "ascii.circuit.json", "presentation": "t2a.presentation.json", "outNet": "iiiiii"},
    "t2b": {"circuit": "cjk.circuit.json", "presentation": "t2b.presentation.json", "outNet": "隔离反馈节点"},
    "t3": {"circuit": "out.circuit.json", "presentation": "t3.presentation.json", "outNet": "OUT"},
}

REQUIRED_COLLISION_KINDS = (
    "placed-body",
    "pin-channel",
    "flag-glyph",
    "flag-name",
    "label",
    "layout-text",
)

COLLISION_LIMITATIONS = [
    "Box-pair account only: placed bodies, readability-derived pin-tip channel footprints, and readability._text_boxes (LayoutText, visible LayoutLabel, flag glyphs/names, measured pin rows, wire-name rows). Conductors, junctions and page keep-outs are not pairwise objects here; readability.check independently checks the production hard set.",
    "Profiles are synthetic/existing offline geometry. No calibrated text anchors, native symbol art or host-font ink identity is guaranteed; compiler text boxes are not a native landing render.",
    "The fixture profiles carry no drawn pin length or pinTexts. Pin-channel coverage is a square of half-extent drawcompiler.PIN_TEXT_WALL around each readability-derived pin tip, not a measured inward lead; pin-text rows are absent (0).",
    "Hidden labels ('native-hidden') print no ink and are excluded by readability._text_boxes; their count is reported separately.",
    "A wire-name row whose box and text are identical to a visible LayoutLabel row (the native-attribute alias of the same printed name) is folded into that label object, so one printed row is not compared with itself. The folded count is reported separately.",
    "Ground flags intentionally print no separate name row in the existing readability model; only non-ground flags contribute flag-name objects.",
    "Overlap means readability._overlap: a strictly positive shared area greater than readability.TOL. Touching edges are not collisions. This is not a visual, native, full-DRC or full-coverage verdict.",
]


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_manifest() -> dict[str, Any]:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def load_profiles(path: Path = PROFILES_PATH) -> dict[str, SymbolProfile]:
    return load_library(path)


def load_arm(arm: str) -> dict[str, Any]:
    """Parse one arm's specs from the frozen files on disk (never from memory)."""
    entry = ARMS[arm]
    circuit_path = INPUTS / entry["circuit"]
    presentation_path = INPUTS / entry["presentation"]
    circuit_raw = json.loads(circuit_path.read_text(encoding="utf-8"))
    presentation_raw = json.loads(presentation_path.read_text(encoding="utf-8"))
    circuit = CircuitSpec.from_dict(circuit_raw)
    presentation = PresentationSpec.from_dict(presentation_raw)
    return {
        "arm": arm,
        "out_net": entry["outNet"],
        "circuit_path": circuit_path,
        "presentation_path": presentation_path,
        "circuit_raw": circuit_raw,
        "presentation_raw": presentation_raw,
        "circuit_file_sha256": file_sha256(circuit_path),
        "presentation_file_sha256": file_sha256(presentation_path),
        "circuit": circuit,
        "presentation": presentation,
        "circuit_normalized_sha256": circuit.sha256(),
        "presentation_normalized_sha256": presentation.sha256(),
    }


def compile_arm(arm: str, book: dict[str, SymbolProfile] | None = None) -> tuple[dict[str, Any], Any]:
    loaded = load_arm(arm)
    book = book if book is not None else load_profiles()
    budget = dc.CompileBudget(page_box=PAGE_BOX)
    result = dc.compile(loaded["circuit"], loaded["presentation"], book, budget)
    return loaded, result


def finding_json(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        return {"kind": "rendered-text", "objects": [], "evidence": value}
    kind = getattr(value, "kind", type(value).__name__)
    objects = list(getattr(value, "objects", ()) or ())
    evidence = getattr(value, "evidence", None)
    if evidence is None:
        evidence = getattr(value, "detail", None)
    if evidence is None:
        evidence = getattr(value, "render", None)
        evidence = evidence() if callable(evidence) else str(value)
    return {"kind": str(kind), "objects": [str(item) for item in objects], "evidence": str(evidence)}


def independent_check(
    plan: Any,
    circuit: CircuitSpec,
    presentation: PresentationSpec,
    book: dict[str, SymbolProfile],
) -> dict[str, Any]:
    """Re-run production readability.check with production check_grammar injected."""
    checked = readability.check(
        plan,
        circuit,
        presentation,
        book,
        grammar_checker=dc.check_grammar,
        page_box=PAGE_BOX,
    )
    hard = [finding_json(value) for value in checked.hard_violations]
    grammar = [finding_json(value) for value in checked.grammar_findings]
    return {
        "ok": not hard and not grammar,
        "hard": hard,
        "grammar": grammar,
        "softMetrics": dict(checked.soft_metrics),
    }


def audit_netlist(
    plan: Any,
    circuit: CircuitSpec,
    book: dict[str, SymbolProfile],
) -> dict[str, Any]:
    """Independent per-pin audit of derive_netlist against the source partition.

    The same helper is used by the tests' negative controls.  It returns a
    report (never raises for a mismatch) so a rejected expectation is explicit.
    """
    derived = readability.derive_netlist(plan, book)
    expected: dict[str, str] = {}
    expected_groups: dict[str, tuple[str, ...]] = {}
    for net in circuit.nets:
        expected_groups[net.id] = tuple(sorted(net.members))
        for pin in net.members:
            expected[pin] = net.id
    declared = set(expected)
    derived_pins = set(derived.pin_points)
    missing = sorted(declared - derived_pins)
    extra = sorted(derived_pins - declared)
    unwired = sorted(
        pin for pin in declared
        if pin in derived.pin_points and pin not in derived.wired_pins
    )
    failures: list[dict[str, Any]] = []
    failures.extend({"kind": "missing-pin", "pin": pin} for pin in missing)
    failures.extend({"kind": "extra-pin", "pin": pin} for pin in extra)
    failures.extend({"kind": "unwired-pin", "pin": pin} for pin in unwired)

    per_pin: list[dict[str, Any]] = []
    for pin in sorted(declared):
        net_id = expected[pin]
        expected_group = expected_groups[net_id]
        actual_group = tuple(derived.group_of(pin))
        actual_names = tuple(sorted(derived.names_of(pin)))
        expected_names = (net_id,)
        group_ok = pin in derived.pin_points and actual_group == expected_group
        # K1 audits the source partition.  A wired node that prints no name is
        # legitimate (T0/T1 leave OUT unnamed); a non-empty name that disagrees
        # with the source net is wrong and is rejected.
        name_ok = not actual_names or actual_names == expected_names
        row = {
            "pin": pin,
            "expectedNet": net_id,
            "expectedGroup": list(expected_group),
            "actualGroup": list(actual_group),
            "expectedNames": list(expected_names),
            "actualNames": list(actual_names),
            "wired": pin in derived.wired_pins,
            "unnamed": not actual_names,
            "groupOk": group_ok,
            "nameOk": name_ok,
            "ok": group_ok and name_ok and pin in derived.wired_pins,
        }
        per_pin.append(row)
        if pin in derived.pin_points and not group_ok:
            failures.append({
                "kind": "group-mismatch",
                "pin": pin,
                "expectedNet": net_id,
                "expectedGroup": list(expected_group),
                "actualGroup": list(actual_group),
            })
        if not name_ok:
            failures.append({
                "kind": "name-mismatch",
                "pin": pin,
                "expectedNet": net_id,
                "expectedNames": list(expected_names),
                "actualNames": list(actual_names),
            })

    counts: dict[str, dict[str, int]] = {}
    for net_id, group in expected_groups.items():
        rows = [row for row in per_pin if row["expectedNet"] == net_id]
        counts[net_id] = {
            "expected": len(group),
            "declared": len(rows),
            "landedCorrectly": sum(1 for row in rows if row["ok"]),
        }
    return {
        "ok": not failures and not missing and not extra and not unwired,
        "nameCheck": "non-empty derived names must equal the source net id; an unnamed partition-correct node is allowed (K1 partition audit, not K4 visibility)",
        "declaredPinCount": len(declared),
        "derivedPinCount": len(derived_pins),
        "missing": missing,
        "extra": extra,
        "unwired": unwired,
        "counts": counts,
        "expectedGroups": {key: list(value) for key, value in expected_groups.items()},
        "derivedGroups": [list(group) for group in derived.groups],
        "perPin": per_pin,
        "failures": failures,
    }


def _text_kind(name: str) -> str:
    if name.startswith("texts["):
        return "layout-text"
    if name.startswith("parts["):
        return "pin-text-row"
    if name.startswith("labels["):
        return "label"
    if name.startswith("powerSymbols["):
        return "flag-name" if name.endswith("] name") else "flag-glyph"
    if name.startswith("segments["):
        return "wire-name"
    return "text"


def collision_objects(plan: Any, book: dict[str, SymbolProfile]) -> list[dict[str, Any]]:
    """Enumerate collision objects from existing readability geometry only."""
    objects: list[dict[str, Any]] = []
    visible_label_rows = {
        (tuple(float(value) for value in label.bbox), label.text)
        for label in plan.labels
        if getattr(label, "text_mode", "") != "native-hidden"
    }
    placed = readability._placed_parts(plan, book)
    half = float(getattr(dc, "PIN_TEXT_WALL", 1.0))
    for part in sorted(placed, key=lambda item: item.part_id):
        if part.body is not None:
            objects.append({
                "id": f"parts[{part.part_id}].body",
                "kind": "placed-body",
                "bbox": [float(value) for value in part.body],
                "partId": part.part_id,
            })
        for number in sorted(part.pins):
            x, y = part.pins[number]
            objects.append({
                "id": f"parts[{part.part_id}].pins[{number}].channel",
                "kind": "pin-channel",
                "bbox": [x - half, y - half, x + half, y + half],
                "partId": part.part_id,
                "pin": number,
                "tip": [x, y],
            })
    for name, box, owner, text in readability._text_boxes(plan, book):
        kind = _text_kind(name)
        if kind == "wire-name" and (
            tuple(float(value) for value in box), text
        ) in visible_label_rows:
            # Same printed native label, represented both as LayoutLabel and as
            # the host wire-name row; fold the alias instead of self-colliding.
            continue
        objects.append({
            "id": name,
            "kind": kind,
            "bbox": [float(value) for value in box],
            "owner": owner,
            "text": text,
        })
    return objects


def _folded_wire_alias_count(plan: Any, book: dict[str, SymbolProfile]) -> int:
    label_rows = {
        (tuple(float(value) for value in label.bbox), label.text)
        for label in plan.labels
        if getattr(label, "text_mode", "") != "native-hidden"
    }
    folded = 0
    for name, box, _owner, text in readability._text_boxes(plan, book):
        if _text_kind(name) == "wire-name" and (
            tuple(float(value) for value in box), text
        ) in label_rows:
            folded += 1
    return folded


def collision_ledger(
    plan: Any,
    book: dict[str, SymbolProfile],
    injected: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Pairwise box collision account; optional injected boxes are tested equally."""
    objects = collision_objects(plan, book)
    if injected:
        objects.extend(deepcopy(injected))
    pairs: list[dict[str, Any]] = []
    for left in range(len(objects)):
        for right in range(left + 1, len(objects)):
            first, second = objects[left], objects[right]
            a, b = first["bbox"], second["bbox"]
            if not readability._overlap(a, b):
                continue
            pairs.append({
                "a": first["id"],
                "aKind": first["kind"],
                "b": second["id"],
                "bKind": second["kind"],
                "intersection": [
                    max(a[0], b[0]), max(a[1], b[1]),
                    min(a[2], b[2]), min(a[3], b[3]),
                ],
            })
    by_kind: dict[str, int] = {}
    for item in objects:
        by_kind[item["kind"]] = by_kind.get(item["kind"], 0) + 1
    hidden_labels = sum(
        1 for label in plan.labels
        if getattr(label, "text_mode", "") == "native-hidden"
    )
    return {
        "coverage": {
            "objectCount": len(objects),
            "pairCount": len(objects) * (len(objects) - 1) // 2,
            "byKind": dict(sorted(by_kind.items())),
            "requiredKinds": {kind: by_kind.get(kind, 0) for kind in REQUIRED_COLLISION_KINDS},
            "hiddenLabelsExcludedFromInk": hidden_labels,
            "wireNameAliasesFolded": _folded_wire_alias_count(plan, book),
        },
        "objects": objects,
        "collisionPairs": pairs,
        "limitations": list(COLLISION_LIMITATIONS),
    }


def delete_one_out_label(plan: Any, out_net: str) -> tuple[Any, dict[str, Any]]:
    """Plan-only negative control: delete one named OUT carrier, keeping geometry."""
    removed = None
    kept = []
    for label in plan.labels:
        if removed is None and label.net == out_net:
            removed = label
            continue
        kept.append(label)
    if removed is None:
        raise AssertionError(f"no {out_net!r} label carrier exists to delete")
    record = {
        "net": removed.net,
        "text": removed.text,
        "partId": removed.part_id,
        "textMode": getattr(removed, "text_mode", ""),
        "bbox": list(removed.bbox),
    }
    return replace(plan, labels=kept), record


def move_pin_between_nets(circuit: CircuitSpec, pin: str, source_net: str, target_net: str) -> CircuitSpec:
    """Negative control: wrongly move one pin from source_net into target_net."""
    altered = deepcopy(circuit)
    source = altered.net(source_net)
    target = altered.net(target_net)
    if source is None or target is None or pin not in source.members:
        raise AssertionError(f"cannot move {pin} from {source_net} to {target_net}")
    source.members.remove(pin)
    target.members.append(pin)
    return altered


def swap_pins_between_nets(
    circuit: CircuitSpec,
    pin_a: str,
    net_a: str,
    pin_b: str,
    net_b: str,
) -> CircuitSpec:
    """Negative control: swap one pin between two nets, keeping per-net counts."""
    altered = deepcopy(circuit)
    first = altered.net(net_a)
    second = altered.net(net_b)
    if first is None or second is None or pin_a not in first.members or pin_b not in second.members:
        raise AssertionError(f"cannot swap {pin_a}/{pin_b} between {net_a}/{net_b}")
    first.members[first.members.index(pin_a)] = pin_b
    second.members[second.members.index(pin_b)] = pin_a
    return altered


def _label_counts(plan: Any) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for label in plan.labels:
        mode = getattr(label, "text_mode", "") or "plain"
        counts[mode] = counts.get(mode, 0) + 1
    return {"byTextMode": dict(sorted(counts.items())), "total": len(plan.labels)}


def _candidate_review(
    index: int,
    plan: Any,
    loaded: dict[str, Any],
    book: dict[str, SymbolProfile],
) -> dict[str, Any]:
    accepted = loaded["circuit"].sha256() == plan.source.circuit_sha256
    accepted = accepted and loaded["presentation"].sha256() == plan.source.presentation_sha256
    return {
        "index": index,
        "geometrySha256": plan.geometry_sha256(),
        "source": {
            "circuitSha256": plan.source.circuit_sha256,
            "presentationSha256": plan.source.presentation_sha256,
            "matchesParsedInputFiles": accepted,
        },
        "saved": {
            "hard": [str(value) for value in plan.evidence.hard_violations],
            "grammar": [str(value) for value in plan.evidence.grammar_findings],
        },
        "independent": independent_check(plan, loaded["circuit"], loaded["presentation"], book),
        "pinAudit": audit_netlist(plan, loaded["circuit"], book),
        "collisionLedger": collision_ledger(plan, book),
        "labels": _label_counts(plan),
    }


def run_arm(arm: str, book: dict[str, SymbolProfile] | None = None) -> dict[str, Any]:
    book = book if book is not None else load_profiles()
    loaded, result = compile_arm(arm, book)
    return {
        "circuitFile": ARMS[arm]["circuit"],
        "presentationFile": ARMS[arm]["presentation"],
        "outNet": loaded["out_net"],
        "inputFileDigests": {
            "circuit": loaded["circuit_file_sha256"],
            "presentation": loaded["presentation_file_sha256"],
        },
        "parsedNormalizedDigests": {
            "circuit": loaded["circuit_normalized_sha256"],
            "presentation": loaded["presentation_normalized_sha256"],
        },
        "compileOk": bool(result.ok),
        "candidateCount": len(result.candidates),
        "failures": [finding_json(value) for value in result.failures],
        "candidates": [
            _candidate_review(index, plan, loaded, book)
            for index, plan in enumerate(result.candidates)
        ],
    }


def build_review() -> dict[str, Any]:
    book = load_profiles()
    manifest = load_manifest()
    input_rows = []
    for row in manifest["files"]:
        path = INPUTS / row["path"]
        input_rows.append({
            **row,
            "currentFileSha256": file_sha256(path),
            "manifestFileSha256Matches": file_sha256(path) == row["fileSha256"],
        })
    return {
        "schema": "boardwise.717k-k1-review/1",
        "recordedBaselineHead": BASELINE_HEAD,
        "baseline": {
            "drawcompilerPath": "src/boardwise/engines/drawcompiler.py",
            "drawcompilerSha256": file_sha256(DRAWCOMPILER_PATH),
            "pageBox": list(PAGE_BOX),
            "productionCompile": "boardwise.engines.drawcompiler.compile(CompileBudget(page_box=(0,0,1170,825)))",
            "independentReadability": "readability.check(plan, parsed circuit, parsed presentation, parsed profiles, grammar_checker=drawcompiler.check_grammar, page_box=PAGE_BOX)",
            "pinAudit": "readability.derive_netlist(plan, profiles) compared to the parsed source partition",
        },
        "inputs": {
            "manifest": "inputs/manifest.json",
            "files": input_rows,
            "normalizationBoundary": "fileSha256 hashes the on-disk UTF-8 bytes; normalizedSpecSha256 hashes the production from_dict object. plan.source.presentation_sha256 is compared to the latter only.",
            "assetProvenance": json.loads(PROFILES_PATH.read_text(encoding="utf-8")).get("assetProvenance", {}),
        },
        "arms": {arm: run_arm(arm, book) for arm in ARMS},
        "collisionLimitations": list(COLLISION_LIMITATIONS),
        "notDone": [
            "K2 reservation traces/audits",
            "K3 glyph-width comparison and variant assertions",
            "K4 formal visible-carrier semantics or separate-runs mutation",
            "K5 local-fallback accounting, P44 metrics, rendering/visual review, native or live acceptance",
        ],
    }


def main() -> None:
    review = build_review()
    REVIEW_PATH.write_text(json.dumps(review, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for arm, row in review["arms"].items():
        print(f"{arm}: compileOk={row['compileOk']} candidates={row['candidateCount']}")
        for candidate in row["candidates"]:
            ledger = candidate["collisionLedger"]
            audit = candidate["pinAudit"]
            independent = candidate["independent"]
            print(
                f"  candidate[{candidate['index']}]: "
                f"savedHard={len(candidate['saved']['hard'])} savedGrammar={len(candidate['saved']['grammar'])} "
                f"checkerHard={len(independent['hard'])} checkerGrammar={len(independent['grammar'])} "
                f"pins={audit['declaredPinCount']}/{audit['derivedPinCount']} pinAuditOk={audit['ok']} "
                f"collisionObjects={ledger['coverage']['objectCount']} pairsChecked={ledger['coverage']['pairCount']} "
                f"collisionPairs={len(ledger['collisionPairs'])}"
            )
            if ledger["collisionPairs"]:
                for pair in ledger["collisionPairs"][:8]:
                    print(f"    COLLISION {pair['a']} <-> {pair['b']} intersection={pair['intersection']}")
    print(REVIEW_PATH)


if __name__ == "__main__":
    main()
