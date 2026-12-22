"""717K-K3 replay: label boxes and glyph-aware widths, evidence only.

The script compiles the frozen T2a/T2b inputs through the current production
``drawcompiler.compile`` on every invocation.  It records every candidate's
OUT labels from the returned LayoutPlan, compares their boxes with live
``text_width``/``font_text_box`` calls, and records the independent Arial
``textmetrics.render_width`` reference.  It edits no production file, builds no
plan by hand, and does not contact a bridge, daemon, editor or real project.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

EVIDENCE_DIR = Path(__file__).resolve().parent
INPUTS = EVIDENCE_DIR / "inputs"
REVIEW_PATH = EVIDENCE_DIR / "k3-review.json"
K1_REPLAY_PATH = EVIDENCE_DIR / "k1_replay.py"
K1_REVIEW_PATH = EVIDENCE_DIR / "k1-review.json"
K2_REPLAY_PATH = EVIDENCE_DIR / "k2_replay.py"
K2_REVIEW_PATH = EVIDENCE_DIR / "k2-review.json"
DRAWCOMPILER_PATH = SRC / "boardwise" / "engines" / "drawcompiler.py"
TEST_PATH = ROOT / "tests" / "test_717k_rc_mechanism_experiment.py"

K3_SCHEMA = "boardwise.717k-k3-review/1"
BASELINE_HEAD = "60e2276da096f942b0f9ff71919ce5f0c52eb73c"
ARMS = ("t2a", "t2b")
OUT_LABEL_COUNT_FOR_MEASUREMENT = 3
# These are predictions for the two frozen OUT names, not a cache of a box.
PREDICTED_TEXT_WIDTHS = {"t2a": 21.0, "t2b": 48.0}
PREDICTED_RENDER_WIDTHS = {
    "t2a": 9.52159162303665,
    "t2b": 47.17905759162304,
}
TOL = 1e-9


def _load_k1():
    name = "boardwise_717k_k1_replay_for_k3"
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

from boardwise.core import textmetrics as tm  # noqa: E402
from boardwise.engines import drawcompiler as dc  # noqa: E402


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _r6(value: Any) -> float:
    return round(float(value), 6)


def _point(point: Any) -> list[float]:
    return [_r6(point[0]), _r6(point[1])]


def _box(box: Any) -> list[float]:
    return [_r6(value) for value in box]


def _close(left: float, right: float) -> bool:
    return math.isclose(float(left), float(right), rel_tol=0.0, abs_tol=TOL)


def _normalized_declaration(raw: Any, out_net: str) -> Any:
    """Replace only the declared OUT name, retaining every other declaration."""
    placeholder = "<717K-K3-OUT>"
    serialized = json.dumps(raw, ensure_ascii=False, sort_keys=True)
    if placeholder in serialized or out_net not in serialized:
        raise AssertionError(f"OUT name replacement is ambiguous for {out_net!r}")
    return json.loads(serialized.replace(out_net, placeholder))


def _canonical_sha(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def declaration_equivalence() -> dict[str, Any]:
    ascii_loaded = k1.load_arm("t2a")
    cjk_loaded = k1.load_arm("t2b")
    out_ascii = ascii_loaded["out_net"]
    out_cjk = cjk_loaded["out_net"]
    circuit_ascii = _normalized_declaration(ascii_loaded["circuit_raw"], out_ascii)
    circuit_cjk = _normalized_declaration(cjk_loaded["circuit_raw"], out_cjk)
    presentation_ascii = _normalized_declaration(
        ascii_loaded["presentation_raw"], out_ascii
    )
    presentation_cjk = _normalized_declaration(
        cjk_loaded["presentation_raw"], out_cjk
    )
    net_ascii = ascii_loaded["circuit"].net(out_ascii)
    net_cjk = cjk_loaded["circuit"].net(out_cjk)
    assert net_ascii is not None and net_cjk is not None
    members_ascii = list(net_ascii.members)
    members_cjk = list(net_cjk.members)
    return {
        "t2aOutNet": out_ascii,
        "t2bOutNet": out_cjk,
        "codePointCounts": {"t2a": len(out_ascii), "t2b": len(out_cjk)},
        "members": {"t2a": members_ascii, "t2b": members_cjk},
        "outMembersExactCharacterMatch": members_ascii == members_cjk,
        "outMemberCount": len(members_ascii),
        "normalizedCircuitSha256": {
            "t2a": _canonical_sha(circuit_ascii),
            "t2b": _canonical_sha(circuit_cjk),
        },
        "normalizedPresentationSha256": {
            "t2a": _canonical_sha(presentation_ascii),
            "t2b": _canonical_sha(presentation_cjk),
        },
        "circuitDeclarationsEqualIgnoringOutName": circuit_ascii == circuit_cjk,
        "presentationDeclarationsEqualIgnoringOutName": (
            presentation_ascii == presentation_cjk
        ),
        "fileDigests": {
            "t2a": {
                "circuit": ascii_loaded["circuit_file_sha256"],
                "presentation": ascii_loaded["presentation_file_sha256"],
            },
            "t2b": {
                "circuit": cjk_loaded["circuit_file_sha256"],
                "presentation": cjk_loaded["presentation_file_sha256"],
            },
        },
        "parsedNormalizedDigests": {
            "t2a": {
                "circuit": ascii_loaded["circuit_normalized_sha256"],
                "presentation": ascii_loaded["presentation_normalized_sha256"],
            },
            "t2b": {
                "circuit": cjk_loaded["circuit_normalized_sha256"],
                "presentation": cjk_loaded["presentation_normalized_sha256"],
            },
        },
    }


def _label_snapshot(label: Any, index: int) -> dict[str, Any]:
    """Read one production LayoutLabel, comparing with live ruler calls."""
    bbox = [float(value) for value in label.bbox]
    width = bbox[2] - bbox[0]
    height = bbox[3] - bbox[1]
    center = ((bbox[0] + bbox[2]) / 2.0, (bbox[1] + bbox[3]) / 2.0)
    text_width = float(dc.text_width(label.text))
    font_box = dc.font_text_box(label.text, x=center[0], y=center[1])
    render_width = float(tm.render_width(label.text))
    return {
        "labelIndex": index,
        "net": label.net,
        "text": label.text,
        "anchor": [_r6(label.x), _r6(label.y)],
        "bbox": _box(bbox),
        "bboxCenter": _point(center),
        "bboxCenterMinusAnchor": _point(
            (center[0] - float(label.x), center[1] - float(label.y))
        ),
        "width": _r6(width),
        "height": _r6(height),
        "textMode": getattr(label, "text_mode", ""),
        "rotation": _r6(getattr(label, "rotation", 0.0)),
        "partId": getattr(label, "part_id", ""),
        "stub": getattr(label, "stub", "auto"),
        "stubMin": _r6(getattr(label, "stub_min", 0.0) or 0.0),
        "rowModel": getattr(label, "row_model", "anchored"),
        "textWidthNow": _r6(text_width),
        "fontTextBoxNow": _box(font_box),
        "widthMatchesLiveTextWidth": _close(width, text_width),
        "boxMatchesLiveFontTextBox": all(
            _close(left, right) for left, right in zip(bbox, font_box)
        ),
        "heightMatchesTextSize": _close(height, float(dc.TEXT_SIZE)),
        "renderWidthNow": render_width,
        "boxMarginOverRenderWidth": width - render_width,
        "boxCoversRenderWidth": width >= render_width,
    }


def candidate_payload(
    index: int,
    plan: Any,
    loaded: dict[str, Any],
    book: dict[str, Any],
) -> dict[str, Any]:
    out_net = loaded["out_net"]
    measured = [
        _label_snapshot(label, label_index)
        for label_index, label in enumerate(plan.labels)
        if label.net == out_net
    ]
    mode_counts: dict[str, int] = {}
    for label in plan.labels:
        mode = getattr(label, "text_mode", "") or "plain"
        mode_counts[mode] = mode_counts.get(mode, 0) + 1
    matches_inputs = (
        loaded["circuit"].sha256() == plan.source.circuit_sha256
        and loaded["presentation"].sha256() == plan.source.presentation_sha256
    )
    return {
        "index": index,
        "geometrySha256": plan.geometry_sha256(),
        "provenanceSha256": plan.provenance_sha256(),
        "source": {
            "circuitSha256": plan.source.circuit_sha256,
            "presentationSha256": plan.source.presentation_sha256,
            "matchesParsedInputFiles": matches_inputs,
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
        "allLabelCount": len(plan.labels),
        "allLabelTextModes": dict(sorted(mode_counts.items())),
        "outLabelCount": len(measured),
        "outLabels": measured,
    }


def arm_payload(
    arm: str,
    loaded: dict[str, Any],
    result: Any,
    book: dict[str, Any],
) -> dict[str, Any]:
    return {
        "arm": arm,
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
        "failures": [k1.finding_json(value) for value in result.failures],
        "candidates": [
            candidate_payload(index, plan, loaded, book)
            for index, plan in enumerate(result.candidates)
        ],
    }


def collect_compiled(book: dict[str, Any] | None = None) -> dict[str, Any]:
    """Freshly call production compile for both arms on every invocation."""
    book = book if book is not None else k1.load_profiles()
    return {arm: k1.compile_arm(arm, book) for arm in ARMS}


def baseline() -> dict[str, Any]:
    return {
        "recordedBaselineHead": BASELINE_HEAD,
        "drawcompilerPath": "src/boardwise/engines/drawcompiler.py",
        "drawcompilerSha256": file_sha256(DRAWCOMPILER_PATH),
        "testSha256": file_sha256(TEST_PATH),
        "k1ReplaySha256": file_sha256(K1_REPLAY_PATH),
        "k1ReviewSha256": file_sha256(K1_REVIEW_PATH),
        "k2ReplaySha256": file_sha256(K2_REPLAY_PATH),
        "k2ReviewSha256": file_sha256(K2_REVIEW_PATH),
        "inputsManifestSha256": file_sha256(k1.INPUTS / "manifest.json"),
        "pageBox": list(k1.PAGE_BOX),
        "productionCompile": (
            "boardwise.engines.drawcompiler.compile(CompileBudget("
            "page_box=(0,0,1170,825)))"
        ),
        "expectedOutLabelCountForMeasurement": OUT_LABEL_COUNT_FOR_MEASUREMENT,
        "predictedTextWidths": dict(PREDICTED_TEXT_WIDTHS),
        "predictedRenderWidths": dict(PREDICTED_RENDER_WIDTHS),
    }


def rulers() -> dict[str, Any]:
    rows: dict[str, Any] = {}
    for arm in ARMS:
        loaded = k1.load_arm(arm)
        net = loaded["out_net"]
        rows[arm] = {
            "outNet": net,
            "codePointCount": len(net),
            "textWidthNow": float(dc.text_width(net)),
            "fontTextBoxWidthNow": float(
                dc.font_text_box(net, x=0.0, y=0.0)[2]
                - dc.font_text_box(net, x=0.0, y=0.0)[0]
            ),
            "renderWidthNow": float(tm.render_width(net)),
        }
    return rows


def build_review(compiled: dict[str, Any] | None = None) -> dict[str, Any]:
    book = k1.load_profiles()
    compiled = compiled if compiled is not None else collect_compiled(book)
    return {
        "schema": K3_SCHEMA,
        "recordedBaselineHead": BASELINE_HEAD,
        "baseline": baseline(),
        "declarationEquivalence": declaration_equivalence(),
        "rulers": rulers(),
        "arms": {
            arm: arm_payload(arm, compiled[arm][0], compiled[arm][1], book)
            for arm in ARMS
        },
        "measurementScope": (
            "Every production candidate and every OUT-net LayoutLabel returned by "
            "compile is read.  The three-label count is measurement coverage only, "
            "not the K4 visible-origin decision.  Compiler boxes are not host ink."
        ),
        "notDone": [
            "K4 separate-run visibility and per-carrier visible-origin decision",
            "K5 local fallback, P44, independent visual and native writeback",
            "Chinese host-font native ink or a host-rendered visual comparison",
            "Production mutations (the lead runs M2 independently)",
            "Full/L3 suite, real project access, editor/bridge/daemon interaction",
        ],
    }


def main() -> None:
    review = build_review()
    REVIEW_PATH.write_text(
        json.dumps(review, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    eq = review["declarationEquivalence"]
    print(
        f"equivalence circuit={eq['circuitDeclarationsEqualIgnoringOutName']} "
        f"presentation={eq['presentationDeclarationsEqualIgnoringOutName']} "
        f"members={eq['outMembersExactCharacterMatch']} "
        f"codePoints={eq['codePointCounts']}"
    )
    for arm, row in review["arms"].items():
        ruler = review["rulers"][arm]
        print(
            f"{arm}: compileOk={row['compileOk']} candidates={row['candidateCount']} "
            f"textWidth={ruler['textWidthNow']} "
            f"renderWidth={ruler['renderWidthNow']}"
        )
        for candidate in row["candidates"]:
            print(
                f"  candidate[{candidate['index']}] "
                f"geometry={candidate['geometrySha256']} "
                f"source={candidate['source']} "
                f"savedHard={len(candidate['saved']['hard'])} "
                f"savedGrammar={len(candidate['saved']['grammar'])} "
                f"independentHard={len(candidate['independent']['hard'])} "
                f"independentGrammar={len(candidate['independent']['grammar'])} "
                f"pinOk={candidate['pinAudit']['ok']} "
                f"collisionPairs={len(candidate['collisionLedger']['collisionPairs'])}"
            )
            for label in candidate["outLabels"]:
                print(
                    f"    label[{label['labelIndex']}] anchor={label['anchor']} "
                    f"bbox={label['bbox']} width={label['width']} "
                    f"textMode={label['textMode']!r} "
                    f"textWidthNow={label['textWidthNow']} "
                    f"renderWidth={label['renderWidthNow']} "
                    f"margin={label['boxMarginOverRenderWidth']}"
                )
    print(REVIEW_PATH)


if __name__ == "__main__":
    main()
