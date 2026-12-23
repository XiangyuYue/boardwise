#!/usr/bin/env python3
import json, math, os, subprocess, sys, time, traceback
from pathlib import Path
from types import SimpleNamespace
os.environ["BOARDWISE_NO_AUTO_DAEMON"] = "1"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r2_step_c_offline as c
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.layoutplan import LayoutPlan
from boardwise.core.geometry import transform_point
from boardwise.engines import drawcompiler as dc, readability

TRACK = c.TRACK; INPUTS = c.INPUTS; LOCAL = c.LOCAL; PY = c.PY; WT = c.WT
BAD_TERMS = ("\u667a\u80fd\u95e8\u9501", "\u95e8\u9501", "\u6bd5\u8bbe", "smart-door" + "-lock")
def clean_obj(o):
    if isinstance(o, str):
        for t in BAD_TERMS: o = o.replace(t, "<redacted>")
        return o
    if isinstance(o, list): return [clean_obj(x) for x in o]
    if isinstance(o, dict): return {k: clean_obj(v) for k, v in o.items()}
    return o
def write_json(p, obj):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(clean_obj(obj), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def run_compile_cli(spec_path, comp_out, comp_json):
    comp_out.mkdir(parents=True, exist_ok=True)
    cmd = [PY, "-B", "-m", "boardwise.cli", "draw", "compile",
           "--circuit", str(INPUTS / "circuit.json"), "--presentation", str(spec_path),
           "--profiles", str(INPUTS / "profiles.json"), "--preflight", str(TRACK / "r2_preflight.json"),
           "--out", str(comp_out), "--json", str(comp_json)]
    env = dict(os.environ, PYTHONPATH=str(WT / "src"), BOARDWISE_NO_AUTO_DAEMON="1")
    env.pop("BOARDWISE_WRITE_PROJECTS", None)
    p = subprocess.run(cmd, cwd=str(WT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45)
    cr = json.loads(comp_json.read_text(encoding="utf-8")) if comp_json.exists() else {"ok": False, "candidates": []}
    return p.returncode, p.stdout or "", p.stderr or "", cr

def eval_candidates(cr, comp_out, spec_d, circuit_obj, circuit_raw, prof_map, profiles_raw, page_box, keepouts):
    pres_obj = PresentationSpec.from_dict(spec_d)
    lay_files = sorted(comp_out.glob("*.layout.json"))
    out_c = []; clean = []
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
        if is_clean: clean.append(i)
        out_c.append({
            "candidateIndex": i, "geometrySha256": sha, "layoutFile": str(lay_path), "layoutFileName": lay_path.name,
            "ok": is_clean, "baseMachineGatesOK": base_ok, "s20OK": s20["ok"],
            "hardViolationCount": len(gate.hard_violations), "hardViolationsSample": [str(h)[:200] for h in gate.hard_violations[:5]],
            "grammarFindingCount": len(gate.grammar_findings), "s22Defects": s22["s22Defects"],
            "partitionOK": s22["partitionOK"], "midPrivateOK": s22["midPrivateOK"], "midGroup": s22["midGroup"], "wiredPinCount": s22["wiredPinCount"],
            "minTextGap": mtg, "crossings": m.get("crossings"), "bends": m.get("bends"), "wireLength": m.get("wire_length"), "labelsCount": labels_n,
            "s20": s20,
        })
    return out_c, clean

def main():
    t0 = time.time()
    pf = json.loads((TRACK / "r2_preflight.json").read_text(encoding="utf-8"))
    keepouts = pf.get("keepouts") or []
    page_box = tuple(pf.get("pageBox"))
    circuit_raw = json.loads((INPUTS / "circuit.json").read_text(encoding="utf-8"))
    circuit_obj = c.CircuitSpec.from_dict(circuit_raw)
    profiles_raw = json.loads((INPUTS / "profiles.json").read_text(encoding="utf-8"))["profiles"]
    prof_map = {p["symbolRef"]: c.SymbolProfile.from_dict(p) for p in profiles_raw}
    rprof = prof_map["R0603"]
    r1_base = json.loads((TRACK / "round1/inputs/presentation.json").read_text(encoding="utf-8"))
    base = json.loads(json.dumps(r1_base))
    base.pop("partTexts", None)
    u1_lock = {"partId": "U1", "x": 100.0, "y": 500.0, "rotation": 0.0}

    # log symbol_rows for all 8 poses to local evidence (diagnostic)
    pose_diag = {}
    for rot in (0, 90, 180, 270):
        for mir in (False, True):
            for mk in (lambda: SimpleNamespace(rotation=rot, mirror=mir), lambda: dc.SymbolPose(rot, mir), lambda: dc.SymbolPose(rotation=rot, mirror=mir)):
                try:
                    rows = dc.textmetrics.symbol_rows(rprof, (0.0, 0.0), reference="R1", value="1k", pose=mk())
                    pose_diag[f"{rot}_{mir}"] = [{"kind": r[0], "text": r[1], "box": [round(float(v),2) for v in r[2]]} for r in rows]
                    break
                except Exception as e:
                    pose_diag[f"{rot}_{mir}"] = "err:" + str(e)[:80]
    write_json(LOCAL / "r2_symbol_rows_diag.json", pose_diag)

    tried = []; clean_pool = []
    def try_one(tag, spec_d, change_note):
        if time.time() - t0 > 135: return
        try:
            sp = LOCAL / f"r2_cand_{tag}.json"
            co = LOCAL / f"r2_cand_{tag}_previews"
            cj = co / "compile_report.json"
            sp.write_text(json.dumps(spec_d, ensure_ascii=False, indent=2), encoding="utf-8")
            rc, outc, errc, cr = run_compile_cli(sp, co, cj)
            cands_out, clean = eval_candidates(cr, co, spec_d, circuit_obj, circuit_raw, prof_map, profiles_raw, page_box, keepouts)
            tried.append({"tag": tag, "compileOk": cr.get("ok"), "clean": clean, "note": change_note,
                          "c0": ({k: cands_out[0][k] for k in ("ok","baseMachineGatesOK","s20OK","s22Defects","minTextGap","hardViolationCount","bends","wireLength","crossings")} if cands_out else None),
                          "candSummaries": [{k: cc[k] for k in ("candidateIndex","ok","baseMachineGatesOK","s20OK")} for cc in cands_out]})
            for ci in clean: clean_pool.append((cands_out[ci], spec_d, tag, change_note))
            write_json(LOCAL / "r2_solve_progress.json", {"triedCount": len(tried), "cleanPoolCount": len(clean_pool), "tried": tried})
            print("TRY", tag, "compileOk=", cr.get("ok"), "clean=", clean, "c0=", json.dumps(tried[-1]["c0"], ensure_ascii=False)[:360], flush=True)
        except Exception as e:
            tried.append({"tag": tag, "error": str(e)[:300], "tb": traceback.format_exc()[-600:]})
            print("ERR_TRY", tag, str(e)[:200], flush=True)

    def mk_userlocks_r2(x1, y1, r1, x2, y2, r2, m2=False, m1=False):
        ul = [dict(u1_lock), {"partId": "R1", "x": float(x1), "y": float(y1), "rotation": float(r1)}]
        e2 = {"partId": "R2", "x": float(x2), "y": float(y2), "rotation": float(r2)}
        if m1: ul[1]["mirror"] = True
        if m2: e2["mirror"] = True
        ul.append(e2)
        return ul

    cands_plan = []
    # 1) sidePreferences.gnd variants with R2 horizontal rot0 on row
    for gs in ("right", "left", "top"):
        for (x2, y2) in ((270.0, 500.0), (290.0, 500.0)):
            s = json.loads(json.dumps(base)); sp_side = dict(s.get("sidePreferences") or {}); sp_side["gnd"] = gs; s["sidePreferences"] = sp_side
            s["userLocks"] = mk_userlocks_r2(210, 500, 0, x2, y2, 0)
            cands_plan.append((f"gnd_{gs}_{int(x2)}", s, f"removed partTexts; R2 rot=0 at ({x2},{y2}); sidePreferences.gnd bottom->{gs}"))
    # 2) shared GND flag via flagShareGroups
    for (x2, y2) in ((270.0, 500.0), (290.0, 500.0), (270.0, 470.0)):
        s = json.loads(json.dumps(base))
        s["flagShareGroups"] = [{"net": "GND", "groups": [["U1.2", "R2.2"]]}]
        s["userLocks"] = mk_userlocks_r2(210, 500, 0, x2, y2, 0)
        cands_plan.append((f"shareGND_{int(x2)}_{int(y2)}", s, f"removed partTexts; R2 rot=0 at ({x2},{y2}); flagShareGroups GND single group [U1.2,R2.2]"))
    # 3) userLocks positions to obstruct straight-down GND rungs (R2 above R1 or R1 moved so R2.2 x aligns over R1 stack)
    ul_variants = [
        (250, 480, 0, 230, 550, 0), (270, 480, 0, 250, 550, 0), (250, 500, 0, 230, 565, 0),
        (270, 520, 0, 250, 590, 0), (250, 470, 0, 230, 545, 0), (270, 470, 0, 250, 545, 0),
        (210, 500, 0, 260, 550, 0), (230, 500, 0, 280, 550, 0), (230, 490, 0, 270, 550, 0),
        (250, 500, 0, 270, 560, 0), (260, 500, 0, 280, 565, 0), (220, 500, 0, 240, 555, 0),
    ]
    for (x1, y1, r1, x2, y2, r2) in ul_variants:
        s = json.loads(json.dumps(base))
        s["userLocks"] = mk_userlocks_r2(x1, y1, r1, x2, y2, r2)
        cands_plan.append((f"ul_{int(x1)}_{int(y1)}_{int(x2)}_{int(y2)}", s, f"removed partTexts; userLocks R1=({x1},{y1},rot0), R2=({x2},{y2},rot{r2})"))
    # 4) legacy textPlacement removed with row/positional variants
    for (x2, y2) in ((270.0, 500.0), (290.0, 500.0)):
        s = json.loads(json.dumps(base)); s.pop("textPlacement", None)
        s["userLocks"] = mk_userlocks_r2(210, 500, 0, x2, y2, 0)
        cands_plan.append((f"legacy_row_{int(x2)}", s, f"removed partTexts and textPlacement native-attr (legacy text mode); R2 rot0 at ({x2},{y2})"))
    # 5) R2 rot180 positions (if symbol_rows/compile puts text left-above/left-below)
    for (x2, y2) in ((290.0, 500.0), (310.0, 500.0), (270.0, 500.0)):
        s = json.loads(json.dumps(base))
        s["userLocks"] = mk_userlocks_r2(210, 500, 0, x2, y2, 180)
        cands_plan.append((f"r2_rot180_{int(x2)}_{int(y2)}", s, f"removed partTexts; R2 rotation=180 at ({x2},{y2})"))

    for tag, s, note in cands_plan:
        if clean_pool and len(clean_pool) >= 2: break
        if time.time() - t0 > 135: break
        try_one(tag, s, note)

    if not clean_pool:
        write_json(TRACK / "r2_offline_gate_check.json", {"ok": False, "compileOk": any(t.get("compileOk") for t in tried), "triedCount": len(tried), "tried": tried, "elapsedSec": round(time.time()-t0,1)})
        print("OFFLINE_NO_WINNER tried=", len(tried), "elapsed=", round(time.time()-t0,1))
        sys.exit(2)

    clean_pool.sort(key=lambda item: (item[0].get("crossings") or 0, item[0].get("bends") or 0, item[0].get("wireLength") or 99999))
    best_cc, best_spec, best_tag, best_note = clean_pool[0]
    (INPUTS / "presentation.json").write_text(json.dumps(best_spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    final_out = LOCAL / "r2_selected_previews"
    comp_json = TRACK / "r2_compile_report.json"
    rc, outc, errc, cr = run_compile_cli(INPUTS / "presentation.json", final_out, comp_json)
    (LOCAL / "r2_compile_selected_cli.log").write_text("STDOUT:\n" + outc + "\nSTDERR:\n" + errc, encoding="utf-8")
    cands_out, clean = eval_candidates(cr, final_out, best_spec, circuit_obj, circuit_raw, prof_map, profiles_raw, page_box, keepouts)
    if not clean:
        write_json(TRACK / "r2_offline_gate_check.json", {"ok": False, "compileOk": cr.get("ok"), "reason": "final rerun not clean", "tried": tried})
        print("FINAL_RERUN_FAILED"); sys.exit(3)
    sel_idx = clean[0]
    p44_lines = [ln for ln in outc.splitlines() if "P44" in ln or "delivery:" in ln]
    spec_diff = {
        "partTexts": {"round1": r1_base.get("partTexts"), "r2": best_spec.get("partTexts", "<absent>")},
        "userLocks": {"round1": r1_base.get("userLocks"), "r2": best_spec.get("userLocks")},
        "sidePreferences": {"round1": r1_base.get("sidePreferences"), "r2": best_spec.get("sidePreferences")},
        "flagShareGroups": {"round1": r1_base.get("flagShareGroups"), "r2": best_spec.get("flagShareGroups")},
        "textPlacement": {"round1": r1_base.get("textPlacement"), "r2": best_spec.get("textPlacement", "<absent>")},
        "modulesSameAsRound1": best_spec.get("modules") == r1_base.get("modules"),
        "mainPathsSameAsRound1": best_spec.get("mainPaths") == r1_base.get("mainPaths"),
        "changeNote": best_note,
        "reason": "Round-1 partTexts pushed both ref and value to one side. Removing partTexts lets native profile anchors apply; R0603 rot90/270 native anchors sit on the right column so R2 needs a pose with left-above/left-below anchors (S-20), and GND flag routing must exit along pin outward axis (S-22). Minimal upstream spec adjustment above was selected purely offline before any plan/apply.",
    }
    write_json(TRACK / "r2_spec_diff.json", spec_diff)
    gate_summary = {
        "ok": True, "compileExitCode": rc, "compileOk": cr.get("ok"), "candidateCount": len(cands_out),
        "selectedCandidateIndex": sel_idx, "cleanCandidateIndices": clean,
        "selectedAttemptName": best_tag, "selectedCompileReportFile": comp_json.name, "selectedCompileOutDir": str(final_out),
        "selectedGeometrySha256": cands_out[sel_idx]["geometrySha256"],
        "pageBoxFromPreflight": list(page_box), "keepoutsFromPreflight": keepouts,
        "compileP44Lines": p44_lines, "candidates": cands_out,
        "triedCount": len(tried), "triedSummary": tried, "specDiff": spec_diff,
    }
    write_json(TRACK / "r2_offline_gate_check.json", gate_summary)
    sc = cands_out[sel_idx]
    s20_doc = {
        "ok": True, "selectedAttemptName": best_tag, "selectedCandidateIndex": sel_idx, "selectedGeometrySha256": sc["geometrySha256"],
        "partTextsRemoved": True, "specDiff": spec_diff,
        "coordinateConvention": "layout.json bbox=[left,bottom,right,top] in schematic Y-up (larger y higher on canvas); refBottomMinusBodyTop>=0 (ref above body top); valTopMinusBodyBottom<=0 (value below body bottom); svgEquiv y=-y",
        "hardViolationCount": sc["hardViolationCount"], "grammarFindingCount": sc["grammarFindingCount"],
        "s22DefectCount": len(sc["s22Defects"]), "minTextGap": sc["minTextGap"], "labelsCount": sc["labelsCount"],
        "partitionOK": sc["partitionOK"], "midPrivateOK": sc["midPrivateOK"], "midGroup": sc["midGroup"],
        "u1BodyBboxSchematicYUp": sc["s20"]["u1BodyBboxSchematicYUp"], "u1BodyOverlapsAnyRefValue": sc["s20"]["u1BodyOverlapsAnyRefValue"],
        "textBodyOverlaps": sc["s20"]["textBodyOverlaps"], "textTextOverlaps": sc["s20"]["textTextOverlaps"],
        "perPart": sc["s20"]["perPart"],
    }
    write_json(TRACK / "r2_s20_offline_check.json", s20_doc)
    print("OFFLINE_WINNER", best_tag, "selIdx=", sel_idx, "cleanInFinal=", clean, "tried=", len(tried))

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        write_json(TRACK / "r2_offline_gate_check.json", {"ok": False, "fatalError": str(e), "traceback": traceback.format_exc()[-2000:]})
        print("SOLVER_FATAL", e)
        traceback.print_exc()
        sys.exit(4)
