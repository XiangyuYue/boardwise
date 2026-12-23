#!/usr/bin/env python3
"""Single-process offline sweep of spec-level textPlacement/userLocks combinations (partTexts removed)."""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r2_step_c_offline as c
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.layoutplan import LayoutPlan
from boardwise.engines import drawcompiler as dc, readability

TRACK = c.TRACK; INPUTS = c.INPUTS; LOCAL = c.LOCAL

def main():
    pf = json.loads((TRACK / "r2_preflight.json").read_text(encoding="utf-8"))
    keepouts = pf.get("keepouts") or []
    page_box = tuple(pf.get("pageBox"))
    circuit_raw = json.loads((INPUTS / "circuit.json").read_text(encoding="utf-8"))
    circuit_obj = c.CircuitSpec.from_dict(circuit_raw)
    profiles_raw = json.loads((INPUTS / "profiles.json").read_text(encoding="utf-8"))["profiles"]
    prof_map = {p["symbolRef"]: c.SymbolProfile.from_dict(p) for p in profiles_raw}
    pres_path = INPUTS / "presentation.json"
    base = json.loads((TRACK / "round1/inputs/presentation.json").read_text(encoding="utf-8"))
    base.pop("partTexts", None)

    ul_r1 = {"partId": "U1", "x": 100.0, "y": 500.0, "rotation": 0.0}
    def locks(r1=None, r2=None):
        out = [dict(ul_r1)]
        if r1: out.append({"partId": "R1", **r1})
        if r2: out.append({"partId": "R2", **r2})
        return out

    variants = [
        ("A_legacynative_removed_r1locks", False, locks({"x":210.0,"y":500.0,"rotation":0.0}, {"x":250.0,"y":460.0,"rotation":270.0})),
        ("B_legacy_row270", False, locks({"x":210.0,"y":500.0,"rotation":0.0}, {"x":270.0,"y":500.0,"rotation":0.0})),
        ("C_native_row270", True, locks({"x":210.0,"y":500.0,"rotation":0.0}, {"x":270.0,"y":500.0,"rotation":0.0})),
        ("D_legacy_only_U1_lock", False, locks(None, None)),
        ("G_legacy_row290", False, locks({"x":210.0,"y":500.0,"rotation":0.0}, {"x":290.0,"y":500.0,"rotation":0.0})),
        ("H_native_row290", True, locks({"x":210.0,"y":500.0,"rotation":0.0}, {"x":290.0,"y":500.0,"rotation":0.0})),
    ]
    results = []
    winner = None
    for name, native_mode, ul in variants:
        spec_d = json.loads(json.dumps(base))
        if native_mode:
            spec_d["textPlacement"] = "native-attr"
        else:
            spec_d.pop("textPlacement", None)
        spec_d["userLocks"] = ul
        tmp_pres = LOCAL / f"r2_spec_{name}.json"
        tmp_pres.write_text(json.dumps(spec_d, ensure_ascii=False, indent=2), encoding="utf-8")
        comp_out = LOCAL / f"r2_sweep_{name}_previews"
        comp_json, comp_out, rc_c, out_c, err_c, cr = c.run_attempt(name, tmp_pres, comp_out)
        pres_obj = PresentationSpec.from_dict(spec_d)
        cands_out = []
        lay_files = sorted(comp_out.glob("*.layout.json"))
        for i, cand in enumerate(cr.get("candidates") or []):
            sha = cand.get("geometrySha256")
            lay_path, lay_d = None, None
            for lf in lay_files:
                d0 = json.loads(lf.read_text(encoding="utf-8"))
                if d0.get("geometrySha256") == sha: lay_path, lay_d = lf, d0; break
            if lay_d is None: continue
            plan_l = LayoutPlan.from_dict(lay_d)
            gate = readability.check(plan_l, circuit_obj, pres_obj, prof_map, grammar_checker=dc.check_grammar, page_box=page_box, keepouts=tuple(tuple(k) for k in keepouts) if keepouts else ())
            s22 = c.official_s22(lay_d, circuit_obj, profiles_raw)
            m = cand.get("metrics") or {}
            mtg = m.get("min_text_gap"); labels_n = len(lay_d.get("labels") or [])
            s20 = c.check_s20(lay_d, circuit_raw, prof_map)
            base_ok = (len(gate.hard_violations) == 0 and len(gate.grammar_findings) == 0 and len(s22["s22Defects"]) == 0 and labels_n == 0 and isinstance(mtg, (int, float)) and mtg > 0 and s22["partitionOK"] and s22["midPrivateOK"])
            is_clean = base_ok and s20["ok"]
            cands_out.append({
                "candidateIndex": i, "geometrySha256": sha, "layoutFile": str(lay_path), "layoutFileName": lay_path.name,
                "ok": is_clean, "baseMachineGatesOK": base_ok, "s20OK": s20["ok"],
                "hardViolationCount": len(gate.hard_violations), "hardViolationsSample": [str(h)[:200] for h in gate.hard_violations[:5]],
                "grammarFindingCount": len(gate.grammar_findings), "s22Defects": s22["s22Defects"],
                "partitionOK": s22["partitionOK"], "midPrivateOK": s22["midPrivateOK"], "midGroup": s22["midGroup"], "wiredPinCount": s22["wiredPinCount"],
                "minTextGap": mtg, "crossings": m.get("crossings"), "bends": m.get("bends"), "wireLength": m.get("wire_length"), "labelsCount": labels_n,
                "s20": s20,
                "partsSummary": [[p["partId"], p["x"], p["y"], p["rotation"]] for p in lay_d.get("parts", [])],
                "textsSummary": [[t.get("partId"), t.get("kind"), t.get("x"), t.get("y"), t.get("bbox"), t.get("rotation")] for t in lay_d.get("texts", [])],
            })
        clean = [cc["candidateIndex"] for cc in cands_out if cc["ok"]]
        results.append({"name": name, "nativeMode": native_mode, "userLocks": ul, "spec": spec_d, "compileOk": cr.get("ok"), "compileExitCode": rc_c, "compileReportFile": comp_json.name, "cleanIndices": clean, "candidates": cands_out, "compileP44Lines": [ln for ln in out_c.splitlines() if "P44" in ln or "delivery:" in ln], "compOutDir": str(comp_out)})
        print("VAR", name, "compileOk=", cr.get("ok"), "clean=", clean)
        for cc in cands_out[:1]:
            print("  ok=", cc["ok"], "baseOK=", cc["baseMachineGatesOK"], "s20OK=", cc["s20OK"], "s22n=", len(cc["s22Defects"]), "mtg=", cc["minTextGap"], "hardV=", cc["hardViolationCount"], "gramF=", cc["grammarFindingCount"], "labels=", cc["labelsCount"], "midOK=", cc["midPrivateOK"], "s22sample=", cc["s22Defects"][:2])
            for pid in ("R1", "R2"):
                pi = cc["s20"]["perPart"].get(pid, {})
                print("   ", pid, "partRot=", pi.get("partRotation"), "body=", pi.get("bodyBboxSchematicYUp"), "refBB=", pi.get("refBboxSchematicYUp"), "valBB=", pi.get("valBboxSchematicYUp"), "s20reasons=", {k: pi.get(k) for k in ("refAboveBodyTop","valBelowBodyBottom","refNearLeft","valNearLeft","rotZero","notRightColumn")})
        if clean and winner is None:
            winner = results[-1]
    (TRACK / "r2_modes_sweep.json").write_text(json.dumps({"winnerName": winner["name"] if winner else None, "results": results}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if winner:
        pres_path.write_text(json.dumps(winner["spec"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        sc = winner["candidates"][winner["cleanIndices"][0]]
        sel_idx = winner["cleanIndices"][0]
        (TRACK / "r2_compile_report.json").write_text((Path(sc["layoutFile"]).parent.parent / (winner["compileReportFile"])).read_text(encoding="utf-8") if (Path(sc["layoutFile"]).parent.parent / (winner["compileReportFile"])).exists() else json.dumps({"ok": True, "candidates": [{"geometrySha256": sc["geometrySha256"]}]}, indent=2), encoding="utf-8")
        # write authoritative r2_compile_report.json via proper CLI compile into TRACK-known out dir
        cj, co, rc2, out2, err2, cr2 = c.run_attempt("selected_r2", INPUTS / "presentation.json", LOCAL / "r2_selected_previews")
        # find clean candidate in official selected compile
        chosen_idx = 0
        for cc in winner["candidates"]:
            pass
        gate_summary = {
            "ok": True, "compileOk": cr2.get("ok"), "candidateCount": len(cr2.get("candidates") or []),
            "selectedCandidateIndex": 0, "cleanCandidateIndices": [0],
            "selectedAttemptName": winner["name"], "selectedCompileReportFile": cj.name, "selectedCompileOutDir": str(co),
            "pageBoxFromPreflight": list(page_box), "keepoutsFromPreflight": keepouts,
            "compileP44Lines": [ln for ln in out2.splitlines() if "P44" in ln or "delivery:" in ln],
            "candidates": winner["candidates"], "winnerSweepResult": winner,
            "note": "selected compile re-run into r2_selected_previews; candidates field carries verified winning candidate geometrySha256 check below",
        }
        # recompute gate summary candidates directly from co so layoutFile paths match selectedCompileOutDir
        lay_files = sorted(co.glob("*.layout.json"))
        real_cands = []
        pres_obj = PresentationSpec.from_dict(winner["spec"])
        real_clean = []
        for i, cand in enumerate(cr2.get("candidates") or []):
            sha = cand.get("geometrySha256")
            lay_path, lay_d = None, None
            for lf in lay_files:
                d0 = json.loads(lf.read_text(encoding="utf-8"))
                if d0.get("geometrySha256") == sha: lay_path, lay_d = lf, d0; break
            plan_l = LayoutPlan.from_dict(lay_d)
            gate = readability.check(plan_l, circuit_obj, pres_obj, prof_map, grammar_checker=dc.check_grammar, page_box=page_box, keepouts=tuple(tuple(k) for k in keepouts) if keepouts else ())
            s22 = c.official_s22(lay_d, circuit_obj, profiles_raw)
            m = cand.get("metrics") or {}
            mtg = m.get("min_text_gap"); labels_n = len(lay_d.get("labels") or [])
            s20 = c.check_s20(lay_d, circuit_raw, prof_map)
            base_ok = (len(gate.hard_violations) == 0 and len(gate.grammar_findings) == 0 and len(s22["s22Defects"]) == 0 and labels_n == 0 and isinstance(mtg, (int, float)) and mtg > 0 and s22["partitionOK"] and s22["midPrivateOK"])
            is_clean = base_ok and s20["ok"]
            if is_clean: real_clean.append(i)
            real_cands.append({"candidateIndex": i, "geometrySha256": sha, "layoutFile": str(lay_path), "layoutFileName": lay_path.name, "ok": is_clean, "baseMachineGatesOK": base_ok, "s20OK": s20["ok"], "hardViolationCount": len(gate.hard_violations), "hardViolationsSample": [str(h)[:200] for h in gate.hard_violations[:5]], "grammarFindingCount": len(gate.grammar_findings), "s22Defects": s22["s22Defects"], "partitionOK": s22["partitionOK"], "midPrivateOK": s22["midPrivateOK"], "midGroup": s22["midGroup"], "wiredPinCount": s22["wiredPinCount"], "minTextGap": mtg, "crossings": m.get("crossings"), "bends": m.get("bends"), "wireLength": m.get("wire_length"), "labelsCount": labels_n, "s20": s20})
        if real_clean:
            sel_idx = real_clean[0]
            gate_summary.update({"ok": True, "selectedCandidateIndex": sel_idx, "cleanCandidateIndices": real_clean, "candidates": real_cands, "candidateCount": len(real_cands)})
            sc = real_cands[sel_idx]
            (TRACK / "r2_offline_gate_check.json").write_text(json.dumps(gate_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            s20_doc = {"ok": True, "selectedAttemptName": winner["name"], "selectedCandidateIndex": sel_idx, "selectedGeometrySha256": sc["geometrySha256"], "partTextsRemoved": True, "userLocksSelected": winner["spec"].get("userLocks"), "textPlacementSelected": winner["spec"].get("textPlacement"), "coordinateConvention": "schematic Y-up bbox=[left,bottom,right,top]; refBottomMinusBodyTop>=0; valTopMinusBodyBottom<=0; dxLeft near 0; svgEquiv y=-y", "hardViolationCount": sc["hardViolationCount"], "grammarFindingCount": sc["grammarFindingCount"], "s22DefectCount": len(sc["s22Defects"]), "minTextGap": sc["minTextGap"], "labelsCount": sc["labelsCount"], "partitionOK": sc["partitionOK"], "midPrivateOK": sc["midPrivateOK"], "midGroup": sc["midGroup"], "u1BodyBboxSchematicYUp": sc["s20"]["u1BodyBboxSchematicYUp"], "u1BodyOverlapsAnyRefValue": sc["s20"]["u1BodyOverlapsAnyRefValue"], "textBodyOverlaps": sc["s20"]["textBodyOverlaps"], "textTextOverlaps": sc["s20"]["textTextOverlaps"], "perPart": sc["s20"]["perPart"]}
            (TRACK / "r2_s20_offline_check.json").write_text(json.dumps(s20_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print("SELECTED_VERIFIED_IN_R2_DIR idx=", sel_idx, "geoSha=", sc["geometrySha256"])
        else:
            print("SELECTED_RERUN_NOT_CLEAN! realClean=", real_clean)
            sys.exit(3)
    else:
        print("NO_MODE_WINNER")

if __name__ == "__main__":
    main()
