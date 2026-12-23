#!/usr/bin/env python3
"""Step C offline compile + official gates + explicit S-20 text placement hard check (no bridge)."""
import json, os, subprocess, sys, time
from pathlib import Path
os.environ["BOARDWISE_NO_AUTO_DAEMON"] = "1"
WT = Path(r"E:/boardwise/.tmp_wt/d2-p07-r2")
PY = r"E:/boardwise/.venv/Scripts/python.exe"
TRACK = WT / "docs/verification/d2-p07-native"
INPUTS = TRACK / "inputs"
LOCAL = Path(r"E:/boardwise/evidence/d2-p07-native")
sys.path.insert(0, str(WT / "src"))
sys.path.insert(0, str(WT / "tests"))
from boardwise.core.layoutplan import LayoutPlan
from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolProfile
from boardwise.core.geometry import transform_point
from boardwise.engines import drawcompiler as dc, readability
import test_p3_rail_stems as ruler

def rects_overlap(a, b, eps=1e-6):
    return min(a[2], b[2]) - max(a[0], b[0]) > eps and min(a[3], b[3]) - max(a[1], b[1]) > eps

def body_bbox(part, prof):
    b = prof.body
    corners = [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])]
    wc = [transform_point(cx, cy, rotation=part.rotation, mirror=bool(part.mirror), ox=part.x, oy=part.y) for cx, cy in corners]
    xs = [p[0] for p in wc]; ys = [p[1] for p in wc]
    return [round(min(xs), 3), round(min(ys), 3), round(max(xs), 3), round(max(ys), 3)]

def check_s20(lay_d, circuit, prof_map):
    plan = LayoutPlan.from_dict(lay_d)
    places = {p.part_id: p for p in plan.parts}
    texts = lay_d.get("texts") or []
    ref_prof = {p["id"]: p for p in circuit["parts"]}
    out = {"perPart": {}, "textBodyOverlaps": [], "textTextOverlaps": [], "ok": True, "failReasons": []}
    for t1_i, t1 in enumerate(texts):
        for t2 in texts[t1_i+1:]:
            if t1.get("bbox") and t2.get("bbox") and rects_overlap(t1["bbox"], t2["bbox"]):
                out["textTextOverlaps"].append([t1.get("text"), t2.get("text")])
    body_boxes = {}
    for pid, part in places.items():
        bb = body_bbox(part, prof_map[part.symbol_ref])
        body_boxes[pid] = bb
        for t in texts:
            if t.get("bbox") and rects_overlap(bb, t["bbox"]):
                # check whether it overlaps ANOTHER part body or its own body
                out["textBodyOverlaps"].append({"text": t.get("text"), "textPart": t.get("partId"), "bodyPart": pid, "ownBody": t.get("partId") == pid})
    own_body_hits = [h for h in out["textBodyOverlaps"] if h["ownBody"] or h["bodyPart"] != h["textPart"]]
    if out["textBodyOverlaps"]:
        # any overlap of ref/value with ANY body (own or neighbor) is bad
        pass
    if own_body_hits or out["textBodyOverlaps"] or out["textTextOverlaps"]:
        out["ok"] = False
        out["failReasons"].append("text overlaps body or another text")

    for pid in ("R1", "R2"):
        part = places[pid]
        bb = body_boxes[pid]
        bx0, by0, bx1, by1 = bb
        bcx = (bx0 + bx1) / 2.0
        refs = [t for t in texts if t.get("partId") == pid and t.get("kind") == "reference"]
        vals = [t for t in texts if t.get("partId") == pid and t.get("kind") == "value"]
        info = {"bodyBboxSchematicYUp": bb, "partOrigin": [part.x, part.y], "partRotation": part.rotation, "refCount": len(refs), "valCount": len(vals)}
        p_ok = (len(refs) == 1 and len(vals) == 1)
        if p_ok:
            rt, vt = refs[0], vals[0]
            rb = [round(float(x), 3) for x in rt["bbox"]]
            vb = [round(float(x), 3) for x in vt["bbox"]]
            ref_above = rb[1] >= by1 - 1e-6
            val_below = vb[3] <= by0 + 1e-6
            ref_near_left = abs(rb[0] - bx0) <= 12.0 and ((rb[0] + rb[2]) / 2.0) <= bcx + 8.0
            val_near_left = abs(vb[0] - bx0) <= 12.0 and ((vb[0] + vb[2]) / 2.0) <= bcx + 8.0
            rot_ok = (float(rt.get("rotation", 0)) == 0.0 and float(vt.get("rotation", 0)) == 0.0)
            not_right_col = (rb[0] < bx1 - 2.0 and vb[0] < bx1 - 2.0)
            p_ok = p_ok and ref_above and val_below and ref_near_left and val_near_left and rot_ok and not_right_col
            info.update({
                "refText": rt.get("text"), "refAnchorSchematicYUp": [rt.get("x"), rt.get("y")], "refBboxSchematicYUp": rb,
                "valText": vt.get("text"), "valAnchorSchematicYUp": [vt.get("x"), vt.get("y")], "valBboxSchematicYUp": vb,
                "refSvgEquiv": {"x": rt.get("x"), "y": -float(rt.get("y")), "bboxTopToBottom": [-rb[3], -rb[1]]},
                "valSvgEquiv": {"x": vt.get("x"), "y": -float(vt.get("y")), "bboxTopToBottom": [-vb[3], -vb[1]]},
                "bodyTopYUp": by1, "bodyBottomYUp": by0, "bodyLeftX": bx0, "bodyRightX": bx1,
                "refBottomMinusBodyTop": round(rb[1] - by1, 3), "valTopMinusBodyBottom": round(vb[3] - by0, 3),
                "refDxLeft": round(rb[0] - bx0, 3), "valDxLeft": round(vb[0] - bx0, 3),
                "refRotation": rt.get("rotation"), "valRotation": vt.get("rotation"),
                "refAboveBodyTop": ref_above, "valBelowBodyBottom": val_below,
                "refNearLeft": ref_near_left, "valNearLeft": val_near_left, "rotZero": rot_ok, "notRightColumn": not_right_col,
            })
        else:
            info["reason"] = "missing reference or value text"
        info["s20OK"] = bool(p_ok)
        if not p_ok:
            out["ok"] = False
            out["failReasons"].append(f"{pid} S-20 failed")
        out["perPart"][pid] = info
    u_bb = body_boxes["U1"]
    out["u1BodyBboxSchematicYUp"] = u_bb
    out["u1BodyOverlapsAnyRefValue"] = any(h["bodyPart"] == "U1" for h in out["textBodyOverlaps"])
    if out["u1BodyOverlapsAnyRefValue"]:
        out["ok"] = False
        out["failReasons"].append("U1 body overlaps ref/value")
    return out

def official_s22(lay_d, circuit_obj, profiles_raw):
    plan = LayoutPlan.from_dict(lay_d)
    profiles = {p["symbolRef"]: SymbolProfile.from_dict(p) for p in profiles_raw}
    netlist = readability.derive_netlist(plan, profiles)
    places = {p.part_id: p for p in plan.parts}
    exps = []
    for net in circuit_obj.nets:
        for member in net.members:
            pid, _, tok = member.partition(".")
            part = places[pid]
            prof = profiles[part.symbol_ref]
            pin = ruler._pin_for(prof, tok)
            dx, dy = ruler._DIRECTIONS[pin.direction]
            mx, my = transform_point(dx, dy, rotation=part.rotation, mirror=part.mirror, ox=0.0, oy=0.0)
            exps.append((member, net.id, netlist.pin_points[member], (mx, my)))
    defects = ruler._axis_stem_defects(exps, plan.segments)
    expected_groups = {frozenset(n.members) for n in circuit_obj.nets}
    live_groups = {}
    for m in netlist.wired_pins:
        live_groups.setdefault(frozenset(netlist.pin_group[m]), set()).add(m)
    partition_ok = (set(live_groups.keys()) == expected_groups and len(netlist.wired_pins) == sum(len(n.members) for n in circuit_obj.nets))
    mid_group = sorted(netlist.pin_group.get("R1.2", ()))
    return {"s22Defects": defects, "wiredPinCount": len(netlist.wired_pins), "partitionOK": partition_ok, "midGroup": mid_group, "midPrivateOK": mid_group == ["R1.2", "R2.1"]}

def run_attempt(attempt_name, pres_path, comp_out):
    comp_out.mkdir(parents=True, exist_ok=True)
    comp_json = TRACK / ("r2_compile_report.json" if attempt_name == "no_partTexts_default" else f"r2_compile_report_{attempt_name}.json")
    pf_path = TRACK / "r2_preflight.json"
    cmd = [PY, "-B", "-m", "boardwise.cli", "draw", "compile",
           "--circuit", str(INPUTS / "circuit.json"), "--presentation", str(pres_path),
           "--profiles", str(INPUTS / "profiles.json"), "--preflight", str(pf_path),
           "--out", str(comp_out), "--json", str(comp_json)]
    env = dict(os.environ, PYTHONPATH=str(WT / "src"), BOARDWISE_NO_AUTO_DAEMON="1")
    env.pop("BOARDWISE_WRITE_PROJECTS", None)
    p = subprocess.run(cmd, cwd=str(WT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    (LOCAL / f"r2_compile_{attempt_name}.log").write_text("STDOUT:\n" + p.stdout + "\nSTDERR:\n" + p.stderr, encoding="utf-8")
    cr = json.loads(comp_json.read_text(encoding="utf-8")) if comp_json.exists() else {"ok": False, "candidates": [], "failures": ["compile json missing"]}
    return comp_json, comp_out, p.returncode, p.stdout, p.stderr, cr

def main():
    pf = json.loads((TRACK / "r2_preflight.json").read_text(encoding="utf-8"))
    keepouts = pf.get("keepouts") or []
    page_box = tuple(pf.get("pageBox"))
    circuit_raw = json.loads((INPUTS / "circuit.json").read_text(encoding="utf-8"))
    circuit_obj = CircuitSpec.from_dict(circuit_raw)
    profiles_raw = json.loads((INPUTS / "profiles.json").read_text(encoding="utf-8"))["profiles"]
    prof_map = {p["symbolRef"]: SymbolProfile.from_dict(p) for p in profiles_raw}
    pres_path = INPUTS / "presentation.json"
    pres_orig = json.loads(pres_path.read_text(encoding="utf-8"))
    assert "partTexts" not in pres_orig, "partTexts must already be removed"
    assert "partTexts" not in json.loads((TRACK / "round1/inputs/presentation.json").read_text(encoding="utf-8")).get("_never_", {})

    attempts = []
    spec_variants = [("no_partTexts_default", pres_orig)]
    # bounded fallback variant if default fails S-20: relax R1/R2 rotation locks only (keep positions)
    pres_no_r_rot = json.loads(json.dumps(pres_orig))
    for lk in pres_no_r_rot.get("userLocks", []):
        if lk.get("partId") in ("R1", "R2") and "rotation" in lk:
            lk.pop("rotation")
    spec_variants.append(("no_partTexts_unlock_R_rotation", pres_no_r_rot))

    chosen = None
    for name, spec_d in spec_variants:
        pres_path.write_text(json.dumps(spec_d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        comp_json, comp_out, rc_c, out_c, err_c, cr = run_attempt(name, pres_path, LOCAL / f"r2_compile_{name}_previews")
        pres_obj = PresentationSpec.from_dict(spec_d)
        cands_out = []
        clean_indices = []
        lay_files = sorted(comp_out.glob("*.layout.json"))
        for i, cand in enumerate(cr.get("candidates") or []):
            sha = cand.get("geometrySha256")
            lay_path, lay_d = None, None
            for lf in lay_files:
                d0 = json.loads(lf.read_text(encoding="utf-8"))
                if d0.get("geometrySha256") == sha:
                    lay_path, lay_d = lf, d0; break
            if lay_d is None: continue
            plan_l = LayoutPlan.from_dict(lay_d)
            gate = readability.check(plan_l, circuit_obj, pres_obj, prof_map, grammar_checker=dc.check_grammar, page_box=page_box, keepouts=tuple(tuple(k) for k in keepouts) if keepouts else ())
            s22 = official_s22(lay_d, circuit_obj, profiles_raw)
            m = cand.get("metrics") or {}
            mtg = m.get("min_text_gap")
            labels_n = len(lay_d.get("labels") or [])
            s20 = check_s20(lay_d, circuit_raw, prof_map)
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
        att_rec = {
            "attemptName": name, "compileExitCode": rc_c, "compileOk": cr.get("ok"), "compileReportFile": comp_json.name,
            "candidateCount": len(cr.get("candidates") or []), "cleanCandidateIndices": clean_indices,
            "compileP44Lines": [ln for ln in out_c.splitlines() if "P44" in ln or "delivery:" in ln],
            "failures": cr.get("failures"), "candidates": cands_out,
            "specDiffFromRound1": "removed partTexts={\"R1\":\"above\",\"R2\":\"below\"}" + ("; ALSO removed rotation lock from userLocks R1/R2" if name != "no_partTexts_default" else " (all other fields unchanged from Round-1)"),
        }
        attempts.append(att_rec)
        if clean_indices and chosen is None:
            chosen = {"attempt": att_rec, "pres": spec_d, "selectedIndex": clean_indices[0], "comp_json": comp_json.name, "comp_out": str(comp_out)}
            break
    # restore best spec to inputs/presentation.json (the chosen one, or original no_partTexts for inspection)
    final_spec = chosen["pres"] if chosen else pres_orig
    pres_path.write_text(json.dumps(final_spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    gate_summary = {
        "ok": chosen is not None, "compileOk": chosen["attempt"]["compileOk"] if chosen else (attempts[0]["compileOk"] if attempts else False),
        "candidateCount": chosen["attempt"]["candidateCount"] if chosen else (attempts[0]["candidateCount"] if attempts else 0),
        "selectedCandidateIndex": chosen["selectedIndex"] if chosen else None,
        "cleanCandidateIndices": chosen["attempt"]["cleanCandidateIndices"] if chosen else [],
        "selectedAttemptName": chosen["attempt"]["attemptName"] if chosen else None,
        "selectedCompileReportFile": chosen["comp_json"] if chosen else None,
        "selectedCompileOutDir": chosen["comp_out"] if chosen else None,
        "pageBoxFromPreflight": list(page_box), "keepoutsFromPreflight": keepouts,
        "compileP44Lines": chosen["attempt"]["compileP44Lines"] if chosen else (attempts[0]["compileP44Lines"] if attempts else []),
        "attempts": attempts,
    }
    # also write top-level candidates = chosen attempt candidates for compatibility
    if chosen:
        gate_summary["candidates"] = chosen["attempt"]["candidates"]
    else:
        gate_summary["candidates"] = attempts[0]["candidates"] if attempts else []
    (TRACK / "r2_offline_gate_check.json").write_text(json.dumps(gate_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # write compact S-20 evidence file
    s20_doc = {
        "ok": gate_summary["ok"],
        "selectedAttemptName": gate_summary["selectedAttemptName"],
        "selectedCandidateIndex": gate_summary["selectedCandidateIndex"],
        "specDiff": attempts[0]["specDiffFromRound1"] if attempts else None,
        "partTextsRemoved": True,
        "coordinateConvention": "layout.json bbox=[left,bottom,right,top] in schematic Y-up; svgEquiv y = -y (smaller SVG y is higher on canvas); refBottomMinusBodyTop>=0 means reference above body; valTopMinusBodyBottom<=0 means value below body",
        "selectedCandidates": [{"candidateIndex": c["candidateIndex"], "ok": c["ok"], "s20OK": c["s20OK"], "hardViolationCount": c["hardViolationCount"], "grammarFindingCount": c["grammarFindingCount"], "s22DefectsCount": len(c["s22Defects"]), "minTextGap": c["minTextGap"], "labelsCount": c["labelsCount"], "partitionOK": c["partitionOK"], "midPrivateOK": c["midPrivateOK"], "midGroup": c["midGroup"], "s20": c["s20"]} for c in gate_summary["candidates"]],
    }
    (TRACK / "r2_s20_offline_check.json").write_text(json.dumps(s20_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("STEP_C_OK=", gate_summary["ok"], "selectedAttempt=", gate_summary["selectedAttemptName"], "selIdx=", gate_summary["selectedCandidateIndex"], "candCount=", gate_summary["candidateCount"])
    for a in attempts:
        print("ATTEMPT", a["attemptName"], "compileOk=", a["compileOk"], "cleanIdx=", a["cleanCandidateIndices"], "candCount=", a["candidateCount"])
        for c in a["candidates"]:
            s20p = c["s20"]["perPart"]
            print("  cand", c["candidateIndex"], "ok=", c["ok"], "baseOK=", c["baseMachineGatesOK"], "s20OK=", c["s20OK"], "hardV=", c["hardViolationCount"], "gramF=", c["grammarFindingCount"], "mtg=", c["minTextGap"], "s20fail=", c["s20"]["failReasons"])
            for pid in ("R1", "R2"):
                pi = s20p.get(pid, {})
                print("   ", pid, "body=", pi.get("bodyBboxSchematicYUp"), "rot=", pi.get("partRotation"), "refBB=", pi.get("refBboxSchematicYUp"), "valBB=", pi.get("valBboxSchematicYUp"), "refAbove=", pi.get("refAboveBodyTop"), "valBelow=", pi.get("valBelowBodyBottom"), "refNearL=", pi.get("refNearLeft"), "valNearL=", pi.get("valNearLeft"))
    if not gate_summary["ok"]: sys.exit(2)

if __name__ == "__main__":
    main()
