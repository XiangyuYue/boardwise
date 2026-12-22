"""Offline, re-runnable verification of the live-measured PWR-VCC flag profiles.

Uses the exact 068D production ruler (drawcompiler.compile + readability.check with
drawcompiler.check_grammar, page_box=(0, 0, 1170, 825), time_budget_s=15) and
drawapply.flag_kind for live executability of every planned flag.

Pure offline: never connects to bridge/daemon, never mutates evidence/ inputs.
Writes verification_results.json (no wall timings -> byte-stable re-runs).
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))

from boardwise.core.circuitspec import CircuitSpec  # noqa: E402
from boardwise.core.presentationspec import PresentationSpec  # noqa: E402
from boardwise.engines import drawapply, drawcompiler as dc, readability as rd  # noqa: E402
from boardwise.engines.drawapply import load_library  # noqa: E402

from merge_profiles import merge_profiles  # noqa: E402

PAGE = (0.0, 0.0, 1170.0, 825.0)
INPUTS = ROOT / "evidence" / "sch-parity-1220" / "modules" / "exact_run" / "inputs"
TMP_OUT = ROOT / ".tmp_pwrcal_1222" / "merged_profiles"
OVERLAYS_PATH = HERE / "presentation_overlays.json"


def _deep_update(base: dict, patch: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_update(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def pin_audit(netlist, circuit) -> dict:
    source_pins = {m: n.id for n in circuit.nets for m in n.members}
    declared = set(source_pins)
    placed = set(netlist.pin_points)
    exact = scope = wired = 0
    for pin, src_net in source_pins.items():
        exp = set(circuit.net(src_net).members)
        act = set(netlist.group_of(pin))
        w = pin in netlist.wired_pins
        exact += act == exp
        scope += (act & declared) == exp
        wired += w
    return {
        "declared": len(declared),
        "placed": len(placed),
        "wired": wired,
        "exact": exact,
        "scope_match": scope,
        "unmentioned_count": len(placed - declared),
    }


def summarize(plan, book, circuit, presentation) -> dict:
    netlist = rd.derive_netlist(plan, book)
    gate = rd.check(
        plan, circuit, presentation, book,
        grammar_checker=dc.check_grammar, page_box=PAGE,
    )
    flags = []
    flag_kind_errors = []
    for p in plan.power_symbols:
        try:
            kind = drawapply.flag_kind(p.net, p.symbol_ref)
        except Exception as exc:  # noqa: BLE001
            kind = ""
            flag_kind_errors.append(f"{p.symbol_ref} on {p.net}: {exc}")
        flags.append({"net": p.net, "symbol_ref": p.symbol_ref, "x": p.x, "y": p.y, "kind": kind})
    return {
        "ok": not gate.hard_violations,
        "hard_count": len(gate.hard_violations),
        "hard_sample": [v.render() for v in gate.hard_violations[:4]],
        "grammar_count": len(gate.grammar_findings),
        "grammar_sample": [g.render() for g in gate.grammar_findings[:4]],
        "soft_metrics": gate.soft_metrics,
        "label_count": len(plan.labels),
        "label_nets": sorted({lb.net for lb in plan.labels}),
        "flag_count": len(plan.power_symbols),
        "flags": flags,
        "flag_kind_errors": flag_kind_errors,
        "pin_audit": pin_audit(netlist, circuit),
        "geometrySha256": plan.to_jsonable().get("geometrySha256"),
    }


def _compile_and_summarize(circuit, presentation, book) -> dict:
    budget = dc.CompileBudget(page_box=PAGE, time_budget_s=15.0)
    result = dc.compile(circuit, presentation, book, budget)
    if not result.candidates:
        reasons = []
        for r in result.rejected[:3]:
            reasons.append(str(getattr(r, "reason", r))[:300])
        for f in result.failures[:2]:
            reasons.append(str(getattr(f, "detail", f))[:300])
        return {
            "compiler_ok": bool(result.ok),
            "candidate_count": 0,
            "rejected_count": len(result.rejected),
            "refusal_sample": reasons,
        }
    s = summarize(result.candidates[0], book, circuit, presentation)
    s["compiler_ok"] = bool(result.ok)
    s["candidate_count"] = len(result.candidates)
    return s


def run_case(case: str, overlay: dict, *, base_variant: str = "default") -> dict:
    folder = INPUTS / case
    circuit = CircuitSpec.load(folder / "circuit.json")
    orig_p_json = json.loads((folder / "presentation.json").read_text(encoding="utf-8"))
    if base_variant == "three_fields":
        orig_p_json["textPlacement"] = "native-attr"
        orig_p_json["labelPolicy"] = {"highFanout": "wire"}
        orig_p_json["partTexts"] = {"U1": "above"}
    overlay_p_json = _deep_update(orig_p_json, overlay)

    TMP_OUT.mkdir(parents=True, exist_ok=True)
    tag = f"{case}_{base_variant}"
    orig_pres_path = TMP_OUT / f"{tag}.base.presentation.json"
    ov_pres_path = TMP_OUT / f"{tag}.overlay.presentation.json"
    orig_pres_path.write_text(json.dumps(orig_p_json, ensure_ascii=False), encoding="utf-8")
    ov_pres_path.write_text(json.dumps(overlay_p_json, ensure_ascii=False), encoding="utf-8")

    orig_presentation = PresentationSpec.load(orig_pres_path)
    ov_presentation = PresentationSpec.load(ov_pres_path)

    base_lib_path = folder / "profiles.json"
    base_doc = json.loads(base_lib_path.read_text(encoding="utf-8"))
    merged_doc = merge_profiles(base_doc)
    merged_path = TMP_OUT / f"{case}.merged.profiles.json"
    merged_path.write_text(json.dumps(merged_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    base_book = load_library(base_lib_path)
    merged_book = load_library(merged_path)
    assert "PWR-VCC_5V" in merged_book and "PWR-VCC_3V3" in merged_book

    out = {
        "overlay_applied": overlay,
        "baseline_orig_lib_orig_spec": _compile_and_summarize(circuit, orig_presentation, base_book),
        "merged_lib_orig_spec_only": _compile_and_summarize(circuit, orig_presentation, merged_book),
        "merged_lib_with_overlay": _compile_and_summarize(circuit, ov_presentation, merged_book),
    }
    return out


def main() -> int:
    overlay_doc = json.loads(OVERLAYS_PATH.read_text(encoding="utf-8"))["overlays"]
    results = {
        "kind": "pwr-vcc-measured-profiles-offline-verification",
        "ruler": {
            "page_box": list(PAGE),
            "time_budget_s": 15.0,
            "checker": "readability.check with grammar_checker=drawcompiler.check_grammar",
        },
        "profile_pack_sha256": hashlib.sha256(
            (HERE / "pwr_vcc_measured_profiles.json").read_bytes()
        ).hexdigest(),
        "cases": {
            "ldo": run_case("ldo", overlay_doc["ldo"]),
            "mcu": run_case("mcu", overlay_doc["mcu"]),
            "opto_default": run_case("opto", overlay_doc["opto"]),
            "opto_three_fields": run_case("opto", {}, base_variant="three_fields"),
        },
    }
    out_path = HERE / "verification_results.json"
    out_path.write_bytes((json.dumps(results, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    for name, sides in results["cases"].items():
        for side, rec in sides.items():
            if side == "overlay_applied":
                continue
            print(
                f"{name} [{side}]: compiler_ok={rec.get('compiler_ok')} cands={rec.get('candidate_count')} "
                f"ok={rec.get('ok')} hard={rec.get('hard_count')} grammar={rec.get('grammar_count')} "
                f"labels={rec.get('label_count')} flags={rec.get('flag_count')} "
                f"scope={rec.get('pin_audit', {}).get('scope_match')}/{rec.get('pin_audit', {}).get('declared')} "
                f"exact={rec.get('pin_audit', {}).get('exact')}",
                flush=True,
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
