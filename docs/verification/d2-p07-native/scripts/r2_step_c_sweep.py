#!/usr/bin/env python3
"""Bounded offline userLocks sweep after partTexts removal (brief-authorized spec-only adjustment)."""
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
    base_pres = json.loads((TRACK / "round1/inputs/presentation.json").read_text(encoding="utf-8"))
    base_pres.pop("partTexts", None)

    # ordered from minimal userLocks change to slightly broader resistor-lock relaxation
    def mk(spec_mod):
        d = json.loads(json.dumps(base_pres))
        return spec_mod(d)
    def m1(d):
        # R2 rotation->0 minimal seat keep? No: drop rotation only on R2 keeping R1 lock; plus adjust R2 y if needed not allowed blindly. Keep simple:
        for lk in d["userLocks"]:
            if lk["partId"] == "R2": lk["rotation"] = 0.0
        return d
    def m2(d):
        # drop R2 from userLocks entirely (engine chooses R2 seat & pose), keep U1 and R1 locks
        d["userLocks"] = [lk for lk in d["userLocks"] if lk.get("partId") != "R2"]
        return d
    def m3(d):
        # drop both R1 and R2 from userLocks (keep only U1 core lock)
        d["userLocks"] = [lk for lk in d["userLocks"] if lk.get("partId") == "U1"]
        return d

    variants = [("R2_rot0_keep_seat", m1(base_pres and mk(m1))), ("drop_R2_userLock", mk(m2)), ("drop_R1_R2_userLocks_keep_U1", mk(m3))]
    history = json.loads((TRACK / "r2_offline_gate_check.json").read_text(encoding="utf-8")).get("attempts", [])
    new_attempts = []
    chosen = None
    for name, spec_d in variants:
        pres_path.write_text(json.dumps(spec_d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        comp_out = LOCAL / f"r2_compile_{name}_previews"
        comp_json, comp_out, rc_c, out_c, err_c, cr = c.run_attempt(name, pres_path, comp_out)
        # move copy of compile report into TRACK for traceability
        (TRACK / comp_json.name).write_text(comp_json.read_text(encoding="utf-8"), encoding="utf-8")
        pres_obj = PresentationSpec.from_dict(spec_d)
        cands_out = []; clean_indices = []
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
            if is_clean: clean_indices.append(i)
            cands_out.append({
                "candidateIndex": i, "geometrySha256": sha, "layoutFile": str(lay_path), "layoutFileName": lay_path.name,
                "ok": is_clean, "baseMachineGatesOK": base_ok, "s20OK": s20["ok"],
                "hardViolationCount": len(gate.hard_violations), "hardViolationsSample": [str(h)[:200] for h in gate.hard_violations[:5]],
                "grammarFindingCount": len(gate.grammar_findings), "s22Defects": s22["s22Defects"],
                "partitionOK": s22["partitionOK"], "midPrivateOK": s22["midPrivateOK"], "midGroup": s22["midGroup"], "wiredPinCount": s22["wiredPinCount"],
                "minTextGap": mtg, "crossings": m.get("crossings"), "bends": m.get("bends"), "wireLength": m.get("wire_length"), "labelsCount": labels_n,
                "s20": s20,
            })
        rec = {
            "attemptName": name, "compileExitCode": rc_c, "compileOk": cr.get("ok"), "compileReportFile": comp_json.name,
            "candidateCount": len(cr.get("candidates") or []), "cleanCandidateIndices": clean_indices,
            "compileP44Lines": [ln for ln in out_c.splitlines() if "P44" in ln or "delivery:" in ln],
            "failures": cr.get("failures"), "candidates": cands_out,
            "userLocks": spec_d.get("userLocks"),
        }
        new_attempts.append(rec)
        print("TRIED", name, "compileOk=", rec["compileOk"], "clean=", clean_indices, [(cc["candidateIndex"], cc["baseMachineGatesOK"], cc["s20OK"], len(cc["s22Defects"]), cc["labelsCount"], cc["minTextGap"]) for cc in cands_out])
        if clean_indices:
            chosen = (name, spec_d, rec, clean_indices[0], comp_out, comp_json.name)
            break
    all_attempts = history + new_attempts
    if chosen:
        name, spec_d, rec, sel_idx, comp_out, comp_json_name = chosen
        pres_path.write_text(json.dumps(spec_d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        # also refresh primary r2_compile_report.json copy for selected attempt
        (TRACK / "r2_compile_report.json").write_text((TRACK / comp_json_name).read_text(encoding="utf-8"), encoding="utf-8")
        gate_summary = {
            "ok": True, "compileOk": rec["compileOk"], "candidateCount": rec["candidateCount"],
            "selectedCandidateIndex": sel_idx, "cleanCandidateIndices": rec["cleanCandidateIndices"],
            "selectedAttemptName": name, "selectedCompileReportFile": comp_json_name, "selectedCompileOutDir": str(comp_out),
            "pageBoxFromPreflight": list(page_box), "keepoutsFromPreflight": keepouts,
            "compileP44Lines": rec["compileP44Lines"], "candidates": rec["candidates"], "attempts": all_attempts,
            "partTextsRemovedDiff": "- \"partTexts\": {\"R1\": \"above\", \"R2\": \"below\"}",
            "userLocksDiffFromRound1": {"round1": base_pres and json.loads((TRACK / "round1/inputs/presentation.json").read_text(encoding="utf-8"))["userLocks"], "r2Selected": spec_d.get("userLocks")},
        }
        (TRACK / "r2_offline_gate_check.json").write_text(json.dumps(gate_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        sc = rec["candidates"][sel_idx]
        s20_doc = {
            "ok": True, "selectedAttemptName": name, "selectedCandidateIndex": sel_idx, "selectedGeometrySha256": sc["geometrySha256"],
            "partTextsRemoved": True, "userLocksSelected": spec_d.get("userLocks"),
            "coordinateConvention": "schematic Y-up bbox=[left,bottom,right,top]; refBottomMinusBodyTop>=0 (ref above body top); valTopMinusBodyBottom<=0 (value below body bottom); dxLeft near 0; svgEquiv y=-y",
            "hardViolationCount": sc["hardViolationCount"], "grammarFindingCount": sc["grammarFindingCount"],
            "s22DefectCount": len(sc["s22Defects"]), "minTextGap": sc["minTextGap"], "labelsCount": sc["labelsCount"],
            "partitionOK": sc["partitionOK"], "midPrivateOK": sc["midPrivateOK"], "midGroup": sc["midGroup"],
            "u1BodyBboxSchematicYUp": sc["s20"]["u1BodyBboxSchematicYUp"],
            "u1BodyOverlapsAnyRefValue": sc["s20"]["u1BodyOverlapsAnyRefValue"],
            "textBodyOverlaps": sc["s20"]["textBodyOverlaps"], "textTextOverlaps": sc["s20"]["textTextOverlaps"],
            "perPart": sc["s20"]["perPart"],
        }
        (TRACK / "r2_s20_offline_check.json").write_text(json.dumps(s20_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("SWEEP_WINNER", name, "selIdx=", sel_idx, "geoSha=", sc["geometrySha256"])
        for pid, pi in sc["s20"]["perPart"].items():
            print("  WIN", pid, "body=", pi["bodyBboxSchematicYUp"], "refBB=", pi["refBboxSchematicYUp"], "valBB=", pi["valBboxSchematicYUp"], "refDT=", pi["refBottomMinusBodyTop"], "valDT=", pi["valTopMinusBodyBottom"], "refDxL=", pi["refDxLeft"], "valDxL=", pi["valDxLeft"])
    else:
        (TRACK / "r2_offline_gate_check.json").write_text(json.dumps({"ok": False, "attempts": all_attempts, "candidates": []}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("SWEEP_NO_WINNER")
        sys.exit(2)

if __name__ == "__main__":
    main()
