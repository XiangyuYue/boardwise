import json, math, sys, hashlib, collections, re
from pathlib import Path
from collections import Counter
sys.path.insert(0, str(Path(__file__).resolve().parent))
from indep_core import parse_esch2, compute_graphs, eval_against_source, read_docs, on_seg, seg_touch, strict_cross, dist, pt_seg_dist, TOL

ROOT = Path("E:/boardwise")
B = ROOT / "docs/verification/ref-calib-1226"
MET = B / "metrics"
WORK = ROOT / ".tmp_ref_calib"
OUT = Path(__file__).resolve().parent
man = json.loads((B / "baseline/manifest.json").read_text(encoding="utf-8"))
rec = json.loads((MET / "reference_run_receipts.json").read_text(encoding="utf-8"))

def sha(b): return hashlib.sha256(b).hexdigest()
def load_circ(case): return json.loads((ROOT / man["cases"][case]["sourceCircuitPath"]).read_text(encoding="utf-8"))
circs = {c: load_circ(c) for c in man["cases"]}

def s22_calc(parsed, g, exp_pins_present):
    s_by_idx = {s["idx"]: s for s in parsed["segs"]}
    pass_strict = 0; pass_any = 0; unwired = 0; interior_cnt = 0
    viols = []
    for pk in sorted(exp_pins_present):
        pi = parsed["pins"][pk]
        tip = pi["tip"]; ox, oy = pi["out"]
        inc = [s_by_idx[i] for i in g["pin_touch_segs"].get(pk, [])]
        if not inc:
            unwired += 1
            viols.append({"pin": pk, "reason": "no incident wire"})
            continue
        ok_all = True; any_pos = False; ok_any_dir = False
        details = []
        for s in inc:
            x1, y1, x2, y2 = s["s"]
            L = math.hypot(x2-x1, y2-y1)
            d1 = dist(tip, (x1, y1)); d2 = dist(tip, (x2, y2))
            interior = d1 > TOL and d2 > TOL
            if interior: interior_cnt += 1
            if d1 <= TOL: vx, vy = (x2-x1)/L, (y2-y1)/L
            elif d2 <= TOL: vx, vy = (x1-x2)/L, (y1-y2)/L
            else: vx, vy = (x2-x1)/L, (y2-y1)/L
            dot = vx*ox + vy*oy
            cross = abs(vx*oy - vy*ox)
            good = (cross < 0.01 and dot > 0.99 and L >= 1.0 and not interior)
            details.append({"len": round(L,2), "dot": round(dot,4), "cross": round(cross,4), "interior": interior})
            if good: any_pos = True
            else: ok_all = False
            if cross < 0.01 and L >= 1.0: ok_any_dir = True
        if ok_all and any_pos: pass_strict += 1
        else: viols.append({"pin": pk, "out": [round(ox,3), round(oy,3)], "details": details[:4]})
        if ok_any_dir: pass_any += 1
    return {"scope": len(exp_pins_present), "passStrict": pass_strict, "passAnyCollinear": pass_any,
            "unwired": unwired, "interiorPinSegTouches": interior_cnt, "violsSample": viols[:8]}

def toml_power_ground(toml_path):
    try:
        import tomllib
        d = tomllib.loads(Path(toml_path).read_text(encoding="utf-8"))
        sch = d.get("schematic", {})
        pw = sch.get("power", []); gr = sch.get("ground", [])
        return sorted(set(pw) | set(gr)), {"power": pw, "ground": gr}
    except Exception as e:
        return [], {"error": str(e)}

arms_out = {}
for r in rec["matrix"]:
    case, arm = r["case"], r["arm"]
    tag = f"{case}__{arm}"
    circ = circs[case]
    sdir = WORK / "runs" / case / arm / "sch"
    esch_files = sorted(sdir.rglob("*.esch2"))
    parsed = parse_esch2(esch_files, circ)
    g = compute_graphs(parsed, flag_mode="both")
    g_anchor = compute_graphs(parsed, flag_mode="anchor")
    g_pin = compute_graphs(parsed, flag_mode="pin")
    ev = eval_against_source(parsed, g, circ)
    ev_a = eval_against_source(parsed, g_anchor, circ)
    ev_p = eval_against_source(parsed, g_pin, circ)
    mjson = json.loads((MET / f"{tag}__measure.json").read_text(encoding="utf-8"))
    exp_pins_present = set(ev["perNet"].keys())  # placeholder replaced below
    exp_pin_set = {m for n in circ["nets"] for m in n["members"]}
    exp_present = exp_pin_set & set(parsed["pins"])
    s22 = s22_calc(parsed, g, exp_present)

    # power/ground from circuit class and from toml
    pg_class = sorted({n["id"] for n in circ["nets"] if n.get("class") in ("power", "gnd")})
    toml_p, toml_raw = toml_power_ground(WORK / "runs" / case / arm / ".easyedatool" / "source.toml")
    pg_set = sorted(set(pg_class) | set(toml_p))
    pg_detail = {}
    for nid in pg_set:
        vlabels = [lb for lb in parsed["labels"] if lb["net"] == nid]
        fl = [f for f in parsed["flags"] if f["net"] == nid]
        pg_detail[nid] = {"visibleLabelCount": len(vlabels), "flagCount": len(fl),
                          "labelRotations": sorted({lb["rot"] for lb in vlabels})}
    nonzero_vis_netlabels = [{"net": lb["net"], "rot": lb["rot"], "x": lb["pt"][0], "y": lb["pt"][1]} for lb in parsed["labels"] if lb["rot"] != 0]

    # non-orthogonal & strict crossings (total, and cross-elec-root)
    segs = parsed["segs"]
    non_orth = 0
    strict_all = 0; strict_xnet = 0
    s_eroot = {s["idx"]: g["dsu_e"].find(("s", s["idx"])) for s in segs}
    for i in range(len(segs)):
        a = segs[i]["s"]
        if abs(a[0]-a[2]) > 1e-6 and abs(a[1]-a[3]) > 1e-6: non_orth += 1
        for j in range(i+1, len(segs)):
            b = segs[j]["s"]
            if strict_cross(a, b):
                strict_all += 1
                if s_eroot[segs[i]["idx"]] != s_eroot[segs[j]["idx"]]:
                    strict_xnet += 1

    # independent physical NCs (in memory)
    wlen = collections.defaultdict(float)
    wpage = {}
    for s in segs:
        wlen[s["wid"]] += math.hypot(s["s"][2]-s["s"][0], s["s"][3]-s["s"][1])
        wpage[s["wid"]] = s["page"]
    big_wid = max(wlen, key=wlen.get) if wlen else None
    clean_wired_ment = sum(1 for pk in exp_present if len(g["pin_touch_segs"].get(pk, [])) > 0)
    ev_drop = None; s22_drop_pass = None
    if big_wid is not None:
        gd = compute_graphs(parsed, drop_wid=big_wid, drop_page=wpage[big_wid])
        evd = eval_against_source(parsed, gd, circ)
        sd = s22_calc(parsed, gd, exp_present)
        ev_drop = {"exactE": evd["exactElectricalNetCount"], "partExact": evd["partitionExactGlobal"]}
        s22_drop_pass = sd["passStrict"]
    wired_ment_drop = sum(1 for pk in exp_present if any(i in {s["idx"] for s in segs if not (s["wid"]==big_wid and s["page"]==wpage[big_wid])} for i in g["pin_touch_segs"].get(pk, []))) if big_wid is not None else None
    # single segment cut search over top 25 longest segments
    longest = sorted(segs, key=lambda s: -math.hypot(s["s"][2]-s["s"][0], s["s"][3]-s["s"][1]))[:25]
    single_cut_detected = None
    for cand in longest:
        gc = compute_graphs(parsed, drop_lid=cand["lid"])
        evc = eval_against_source(parsed, gc, circ)
        if evc["exactElectricalNetCount"] < ev["exactElectricalNetCount"]:
            single_cut_detected = {"removedRawSeg": list(cand["raw"]), "cleanExactE": ev["exactElectricalNetCount"], "cutExactE": evc["exactElectricalNetCount"]}
            break

    # raw check/erc jsons
    cj_path = WORK / "logs" / f"{tag}__check.json"
    cj = json.loads(cj_path.read_text(encoding="utf-8")) if cj_path.exists() else {}
    ej_path = WORK / "logs" / f"{tag}__erc.json"
    ej = json.loads(ej_path.read_text(encoding="utf-8")) if ej_path.exists() else {}
    erc_by_rule = {}
    erc_objs_by_rule = {}
    for it in ej.get("items", []):
        rl = it.get("rule")
        erc_by_rule[rl] = erc_by_rule.get(rl, 0) + 1
        erc_objs_by_rule[rl] = erc_objs_by_rule.get(rl, 0) + len(it.get("objects") or [])
    nc_rep = mjson.get("negativeControls", {})
    nc_summary = {k: {"caught": v.get("caught"), "cleanScore": v.get("cleanDiscrepancyScore"), "mutScore": v.get("mutatedDiscrepancyScore"),
                      "cleanWired": v.get("cleanMentionedWiredPhys"), "mutWired": v.get("mutatedMentionedWiredPhys"),
                      "cleanS22": v.get("cleanS22Pass"), "mutS22": v.get("mutS22")} for k, v in nc_rep.items()}

    arms_out[tag] = {
        "case": case, "arm": arm, "eschCount": len(esch_files), "pageCount": mjson.get("pageCount"),
        "indep": {k: ev[k] for k in ("expectedNetCount","expectedPinCount","allLibPinCount","unmentionedPinCount",
                                     "exactElectricalNetCount","exactCopperOnlyNetCount","exactCopperWiredNetCount",
                                     "partitionExactGlobal","shortedNetPairsCount","shortedPairsSample",
                                     "unmentionedTiedToMentioned","unmentionedInSharedUnmentionedGroupCount",
                                     "unmentionedWithPhysicalWireTouch")},
        "perNet": ev["perNet"],
        "flagModeExactE": {"both": ev["exactElectricalNetCount"], "anchorOnly": ev_a["exactElectricalNetCount"], "pinOnly": ev_p["exactElectricalNetCount"]},
        "flagsCount": len(parsed["flags"]),
        "flagAnchorVsPinHitsMismatch": sum(1 for f in parsed["flags"] if (f.get("physSegHits",0)>0) != (f.get("pinSegHits",0)>0)),
        "labelMaxAnchorDist": g["label_max_dist"], "labelUnmatchedCount": len(g["label_unmatched"]),
        "s22Indep": s22,
        "s22Reported": mjson.get("s22"),
        "pgClassNets": pg_class, "tomlPowerGroundNets": toml_p, "pgDetail": pg_detail,
        "nonzeroVisibleNetLabels": nonzero_vis_netlabels,
        "nonOrthogonalLines": non_orth, "strictCrossingsAll": strict_all, "strictCrossingsCrossNet": strict_xnet,
        "checkRaw": {"schPins": cj.get("sch_pins"), "pcbPads": cj.get("pcb_pads"),
                     "diffCount": len(cj.get("differences", [])), "conflictCount": len(cj.get("conflicts", [])),
                     "diffs": cj.get("differences", [])[:10], "conflicts": cj.get("conflicts", [])[:10],
                     "conflictObjects": cj.get("conflicts", []), "diffObjects": cj.get("differences", []),
                     "topKeys": list(cj.keys())},
        "checkSummaryReported": {k: mjson.get("checkSummary", {}).get(k) for k in ("schematicVsPcbPinDiffCount","netConflictsCount","schPins","pcbPads")},
        "ercRaw": {"byRuleItemCount": erc_by_rule, "byRuleObjectCount": erc_objs_by_rule,
                   "byLevel": (mjson.get("ercSummary") or {}).get("byLevel")},
        "padsCrossCheck": mjson.get("referencePcbPadsCrossCheck"),
        "ncReported": nc_summary,
        "ncIndepDropWid": {"cleanWiredMentioned": clean_wired_ment, "mutWiredMentioned": wired_ment_drop,
                           "cleanS22": s22["passStrict"], "mutS22": s22_drop_pass,
                           "cleanExactE": ev["exactElectricalNetCount"], "mutExactE": (ev_drop or {}).get("exactE")},
        "ncIndepSingleSegCut": single_cut_detected,
        "reportedSummaryFields": {k: mjson.get(k) for k in ("partitionExactGlobal","exactElectricalNetCount","expectedNetCount","shortedNetPairsCount","unmentionedPinCount","unmentionedPinsTiedToMentionedNet","exactCopperOnlyNetCount")},
        "reportedPageMetrics": [{k: p.get(k) for k in ("partCount","flagCount","lineCount","hiddenDesignatorCount","visibleNetLabelCount")} for p in mjson.get("pages", [])],
        "genElapsedS": r.get("genElapsedS"), "genReturncode": r.get("genReturncode"),
    }


field_map = {
  "partitionExactGlobal": "partitionExactGlobal",
  "exactElectricalNetCount": "exactElectricalNetCount",
  "expectedNetCount": "expectedNetCount",
  "shortedNetPairsCount": "shortedNetPairsCount",
  "unmentionedPinCount": "unmentionedPinCount",
  "unmentionedPinsTiedToMentionedNet": "unmentionedTiedToMentioned",
  "exactCopperOnlyNetCount": "exactCopperOnlyNetCount",
}
for t in arms_out:
    diffs = {}
    for rk, ik in field_map.items():
        rv = arms_out[t]["reportedSummaryFields"].get(rk)
        iv = arms_out[t]["indep"].get(ik)
        if rv != iv: diffs[rk] = {"reported": rv, "indep": iv}
    arms_out[t]["fieldDiffsVsReported"] = diffs
# CL02 determinism from raw bytes
det = {}
for case in ["ldo","mcu","opto_common","opto_iso","flyback"]:
    d1 = WORK / "runs" / case / "pages_erc" / "sch"
    d2 = WORK / "runs" / case / "pages_nodrc" / "sch"
    f1 = {str(p.relative_to(d1)): sha(p.read_bytes()) for p in sorted(d1.rglob("*.esch2"))}
    f2 = {str(p.relative_to(d2)): sha(p.read_bytes()) for p in sorted(d2.rglob("*.esch2"))}
    b1 = (d1 / "Schematic1" / "P1.esch2").read_bytes()
    b2 = (d2 / "Schematic1" / "P1.esch2").read_bytes()
    det[case] = {"fileMapsEqual": f1 == f2, "fileCount": len(f1), "p1ByteEqual": b1 == b2, "p1ShaEqual": sha(b1) == sha(b2)}
det_metric = json.loads((MET / "determinism_erc_on_off_bytes.json").read_text(encoding="utf-8"))

# CL03 official format validate + raw ps_lc out.json
ofv = json.loads((MET / "official_format_validate.json").read_text(encoding="utf-8"))
res = ofv["results"]
raw_val = []
for r in res:
    tag = r["tag"]
    of = WORK / "logs" / f"ps_lc_{tag}.out.json"
    ef = WORK / "logs" / f"ps_lc_{tag}.err.txt"
    j = json.loads(of.read_text(encoding="utf-8-sig")) if of.exists() else None
    val = j.get("value") if isinstance(j, dict) and "value" in j else j
    summ = (val or {}).get("summary")
    raw_val.append({"tag": tag, "metricRc": r.get("rc"), "metricOk": r.get("ok"), "metricSummary": r.get("summary"),
                    "rawExists": of.exists(), "rawOk": (val or {}).get("ok"), "rawSummary": summ,
                    "rawMatchesMetric": ((val or {}).get("ok") == r.get("ok") and summ == r.get("summary")),
                    "errSize": ef.stat().st_size if ef.exists() else None})
cl03 = {
    "resultsLen": len(res), "matrixLen": len(rec["matrix"]),
    "allMetricOk": all(x.get("ok") is True for x in res),
    "allSummaryErr0Warn1": all((x.get("summary") or {}).get("error") == 0 and (x.get("summary") or {}).get("warning") == 1 for x in res),
    "byCodeCounts": [ (x.get("summary") or {}).get("byCode") for x in res[:2] ],
    "allByCodeExpected": all((x.get("summary") or {}).get("byCode") == {"COMPANION_MISSING": 1, "REF_UNVERIFIABLE": 1} for x in res),
    "metricRcValues": sorted({str(x.get("rc")) for x in res}),
    "rawAllExist": all(x["rawExists"] for x in raw_val),
    "rawAllMatchMetric": all(x["rawMatchesMetric"] for x in raw_val),
    "rawAllOk0E1W": all(x["rawOk"] is True and (x["rawSummary"] or {}).get("error") == 0 and (x["rawSummary"] or {}).get("warning") == 1 for x in raw_val),
    "errNonEmptyCount": sum(1 for x in raw_val if x["errSize"]),
    "finalPidsInMetric": ofv.get("finalPids"), "lcOriginalPidsUnchangedInMetric": ofv.get("lcOriginalPidsUnchanged"),
}

# CL04 flyback build.py physical short path (BFS over touching segments)
def find_copper_path(arm):
    circ = circs["flyback"]
    sdir = WORK / "runs" / "flyback" / arm / "sch"
    parsed = parse_esch2(sorted(sdir.rglob("*.esch2")), circ)
    g = compute_graphs(parsed)
    ev = eval_against_source(parsed, g, circ)
    nets = {n["id"]: n["members"] for n in circ["nets"]}
    sec_pins = [p for p in nets.get("SEC_12V", []) if p in parsed["pins"]]
    sw_pins = [p for p in nets.get("SW", []) if p in parsed["pins"]]
    # adjacency among active segments by seg_touch
    segs = parsed["segs"]
    adj = {s["idx"]: [] for s in segs}
    for i in range(len(segs)):
        for j in range(i+1, len(segs)):
            if seg_touch(segs[i]["s"], segs[j]["s"]):
                adj[segs[i]["idx"]].append(segs[j]["idx"])
                adj[segs[j]["idx"]].append(segs[i]["idx"])
    start_segs = sorted({sid for p in sec_pins for sid in g["pin_touch_segs"].get(p, [])})
    target_segs = {sid for p in sw_pins for sid in g["pin_touch_segs"].get(p, [])}
    # BFS
    from collections import deque
    prev = {sid: None for sid in start_segs}
    dq = deque(start_segs)
    hit = None
    while dq and hit is None:
        cur = dq.popleft()
        if cur in target_segs and cur not in start_segs:
            hit = cur; break
        for nb in adj[cur]:
            if nb not in prev:
                prev[nb] = cur; dq.append(nb)
    path = []
    if hit is not None:
        c = hit
        while c is not None:
            s = next(x for x in segs if x["idx"] == c)
            path.append({"lid": s["lid"], "lineGroup": s["wid"], "rawStartEnd": list(s["raw"]), "canvasSeg": list(s["s"])})
            c = prev[c]
        path.reverse()
    # also find which specific pins of SEC_12V and SW are in the same phys cluster
    proot_pins = collections.defaultdict(list)
    for pk, pi in parsed["pins"].items():
        proot_pins[g["dsu_p"].find(("pin", pk))].append(pk)
    short_phys_clusters = [sorted(v) for v in proot_pins.values() if any(p in v for p in sec_pins) and any(p in v for p in sw_pins)]
    # check if C11.1 in those clusters
    return {"arm": arm, "secPins": sec_pins, "swPins": sw_pins, "exactCopperOnly": ev["exactCopperOnlyNetCount"],
            "exactE": ev["exactElectricalNetCount"], "shortPairs": ev["shortedNetPairsCount"],
            "shortPairsFull": ev["shortedPairsSample"], "shortPairsCount": ev["shortedNetPairsCount"],
            "shortPhysClusters": short_phys_clusters,
            "c11_1_pin": parsed["pins"].get("C11.1", {}).get("tip"),
            "pathLenSegs": len(path), "copperPathSample": path[:14], "pathFullCount": len(path),
            "pathAll": path}
cl04_build = find_copper_path("buildpy_erc")
cl04_pages = find_copper_path("pages_erc")

# CL07 audit-page + raw LINE geometry
def load_audit(name):
    p = WORK / "gate1_on_ref" / name
    j = json.loads(p.read_text(encoding="utf-8"))
    codes = Counter(i.get("code") for i in j.get("issues", []))
    out_where = Counter(i.get("where") for i in j.get("issues", []) if i.get("code") == "outside-sheet")
    os_issues = [i for i in j.get("issues", []) if i.get("code") == "outside-sheet"]
    # negate box y to canvas: box = [x1, y1_stored?, x2, y2_stored] -> check y inside 0..825 after negation
    os_fixed = 0
    for i in os_issues:
        b = i.get("box")
        if b and len(b) == 4:
            ny0, ny1 = -b[3], -b[1]
            if b[0] >= 0 and b[2] <= 1170 and ny0 >= -1e-6 and ny1 <= 825 + 1e-6:
                os_fixed += 1
    nmm = [i for i in j.get("issues", []) if "net" in str(i.get("code","")) or "NET1" in str(i)]
    return {"ok": j.get("ok"), "summary": j.get("summary"), "codeCounts": dict(codes),
            "outsideWhere": dict(out_where), "outsideSample": os_issues[:3], "outsideAllInSheetAfterYNegationCount": os_fixed,
            "outsideTotal": len(os_issues), "netIssuesSample": nmm[:12], "netIssuesCount": len(nmm),
            "allIssueCodesAndMsgSample": [{"code": i.get("code"), "message": i.get("message"), "objectId": i.get("objectId")} for i in j.get("issues", [])[:30]]}
mcu_aud = load_audit("mcu__pages_erc__bw_audit.json")
ldo_aud = load_audit("ldo__pages_erc__bw_audit.json")

mcu_circ = circs["mcu"]
mcu_p = parse_esch2(sorted((WORK / "runs/mcu/pages_erc/sch").rglob("*.esch2")), mcu_circ)
m_lines = [s for s in mcu_p["segs"] if str(s["wid"]).startswith("aa9044d4") or s["raw"] == (165,-575,165,-395) or s["raw"] == (165,-555,135,-555)]
def find_seg_by_endpoints(pts):
    out = []
    for s in mcu_p["segs"]:
        (x1,y1,x2,y2) = s["raw"]
        if ((x1,y1)==pts[0] and (x2,y2)==pts[1]) or ((x1,y1)==pts[1] and (x2,y2)==pts[0]):
            out.append(s)
    return out
l1s = find_seg_by_endpoints(((165,-575),(165,-395)))
l2s = find_seg_by_endpoints(((165,-555),(135,-555)))
l1 = l1s[0] if l1s else None
l2 = l2s[0] if l2s else None
c_pins = {pk: mcu_p["pins"][pk]["tip"] for pk in ("C1.1","C2.1","C3.1","C4.1") if pk in mcu_p["pins"]}
# elec/phys group of C1.1
g_mcu = compute_graphs(mcu_p)
ev_mcu = eval_against_source(mcu_p, g_mcu, mcu_circ)
c1_root_e = g_mcu["dsu_e"].find(("pin", "C1.1"))
c1_group_pins = sorted([pk for pk in mcu_p["pins"] if g_mcu["dsu_e"].find(("pin", pk)) == c1_root_e])
# count endpoint-shared vs interior T pairs within lineGroup aa9044d4
lg_segs = [s for s in mcu_p["segs"] if str(s["wid"]).startswith("aa9044d4")]
shared_end_pairs = 0; interior_t_pairs = 0; interior_examples = []
endpts = lambda s: [(s["raw"][0], s["raw"][1]), (s["raw"][2], s["raw"][3])]
for i in range(len(lg_segs)):
    for j in range(i+1, len(lg_segs)):
        a, b = lg_segs[i], lg_segs[j]
        ea, eb = endpts(a), endpts(b)
        common = any(dist(pa, pb) < 1e-6 for pa in ea for pb in eb)
        t_int = False
        for p in ea:
            if on_seg((p[0], -p[1]), b["s"]) and all(dist(p, q) > 1e-6 for q in eb): t_int = True
        for p in eb:
            if on_seg((p[0], -p[1]), a["s"]) and all(dist(p, q) > 1e-6 for q in ea): t_int = True
        if common: shared_end_pairs += 1
        if t_int:
            interior_t_pairs += 1
            if len(interior_examples) < 10:
                interior_examples.append({"aRaw": list(a["raw"]), "bRaw": list(b["raw"])})
l1_l2_checks = None
if l1 and l2:
    pt = (l2["s"][0], l2["s"][1])  # canvas of L2 start (165, 555)
    l1_l2_checks = {
        "l1Raw": list(l1["raw"]), "l2Raw": list(l2["raw"]), "sameLineGroup": l1["wid"] == l2["wid"],
        "lineGroup": l1["wid"], "l2StartCanvas": list(pt), "l2EndCanvas": list((l2["s"][2], l2["s"][3])),
        "l2StartEqualsL1Endpoint": any(dist(pt, e) < 1e-6 for e in [(l1["s"][0], l1["s"][1]), (l1["s"][2], l1["s"][3])]),
        "l2StartOnL1Interior": on_seg(pt, l1["s"]) and all(dist(pt, e) > 1e-6 for e in [(l1["s"][0], l1["s"][1]), (l1["s"][2], l1["s"][3])]),
    }

# Report checks: lines 31-36 exact, erc for mcu line 108, source BOOT0_N
rep_lines = (B / "REPORT.md").read_text(encoding="utf-8").split("\n")
report_21 = {str(i+1): rep_lines[i] for i in range(30, 36)}
rt = json.loads((WORK / "report_tables.json").read_text(encoding="utf-8"))
mcu_circuit = circs["mcu"]
boot_nets = [n["id"] for n in mcu_circuit["nets"] if "U1.12" in n["members"]]
boot60_nets = [n["id"] for n in mcu_circuit["nets"] if "U1.60" in n["members"]]
# single-pin exactCopperOnly nets in flyback pages_erc
fb_pg = arms_out["flyback__pages_erc"]["perNet"]
fb_exact_c_nets = {k: v for k, v in fb_pg.items() if v["exactC"]}

out_all = {
    "arms": arms_out,
    "cl02RawByteCompare": det, "cl02MetricJson": det_metric,
    "cl03": cl03, "cl03RawSample": raw_val[:2],
    "cl04Build": {k: v for k, v in cl04_build.items() if k != "pathAll"},
    "cl04BuildPathFull": cl04_build["pathAll"],
    "cl04Pages": {k: v for k, v in cl04_pages.items() if k != "pathAll" and k != "copperPathSample"},
    "cl07McuAudit": mcu_aud, "cl07LdoAudit": ldo_aud,
    "cl07LineGeom": {"l1Found": len(l1s), "l2Found": len(l2s), "l1L2": l1_l2_checks,
                     "lgSegCount": len(lg_segs), "lgSharedEndpointPairs": shared_end_pairs,
                     "lgInteriorTPairs": interior_t_pairs, "lgInteriorTExamples": interior_examples,
                     "cPinsCanvasTips": c_pins, "c1ElecGroupPins": c1_group_pins,
                     "mcuPagesExactE": ev_mcu["exactElectricalNetCount"], "mcuPagesExpectedNets": ev_mcu["expectedNetCount"]},
    "report21Lines": report_21, "reportTablesTRef": rt.get("tRef"),
    "mcuBootNetsForU1_12": boot_nets, "mcuNetsForU1_60": boot60_nets,
    "flybackExactCopperNetsDetail": fb_exact_c_nets,
}
(OUT / "results_ref.json").write_text(json.dumps(out_all, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

# Print compact summary
brief_summary = {
    "pagesErcIndep": {t: {k: arms_out[t]["indep"][k] for k in ("partitionExactGlobal","exactElectricalNetCount","expectedNetCount","shortedNetPairsCount","unmentionedPinCount","unmentionedTiedToMentioned","exactCopperOnlyNetCount","exactCopperWiredNetCount")} | {"s22": str(arms_out[t]["s22Indep"]["passStrict"]) + "/" + str(arms_out[t]["s22Indep"]["scope"]), "s22Rep": str(arms_out[t]["s22Reported"]["pass"]) + "/" + str(arms_out[t]["s22Reported"]["mentionedWiredPinScope"]), "pgLbl": [k for k,v in arms_out[t]["pgDetail"].items() if v["visibleLabelCount"]>0], "pgLblNoFlag": [k for k,v in arms_out[t]["pgDetail"].items() if v["visibleLabelCount"]>0 and v["flagCount"]==0]} for t in ["ldo__pages_erc","mcu__pages_erc","opto_common__pages_erc","opto_iso__pages_erc","flyback__pages_erc"]},
    "dqS22": arms_out["flyback__pages_dq_erc"]["s22Indep"]["passStrict"],
    "dqNonzeroVisLabels": arms_out["flyback__pages_dq_erc"]["nonzeroVisibleNetLabels"],
    "flagModeDiffs": {t: arms_out[t]["flagModeExactE"] for t in arms_out if arms_out[t]["flagModeExactE"]["both"] != arms_out[t]["flagModeExactE"]["anchorOnly"] or arms_out[t]["flagModeExactE"]["both"] != arms_out[t]["flagModeExactE"]["pinOnly"]},
    "flagAnchorPinMismatchTotal": {t: arms_out[t]["flagAnchorVsPinHitsMismatch"] for t in arms_out if arms_out[t]["flagAnchorVsPinHitsMismatch"]},
    "labelMaxAnchorDistAll": max(arms_out[t]["labelMaxAnchorDist"] for t in arms_out),
    "labelUnmatchedTotal": sum(arms_out[t]["labelUnmatchedCount"] for t in arms_out),
    "mismatchVsReported": [(t, k, arms_out[t]["indep"].get(k), arms_out[t]["reportedSummaryFields"].get(k)) for t in arms_out for k in arms_out[t]["reportedSummaryFields"] if k in arms_out[t]["indep"] and arms_out[t]["indep"][k] != arms_out[t]["reportedSummaryFields"][k]],
    "ncIndepDropFail": [t for t in arms_out if not (arms_out[t]["ncIndepDropWid"]["mutWiredMentioned"] < arms_out[t]["ncIndepDropWid"]["cleanWiredMentioned"] or arms_out[t]["ncIndepDropWid"]["mutExactE"] < arms_out[t]["ncIndepDropWid"]["cleanExactE"])],
    "ncIndepCutDetectedCount": sum(1 for t in arms_out if arms_out[t]["ncIndepSingleSegCut"]),
    "ncReportedAllCaught": all(all(v["caught"] for v in arms_out[t]["ncReported"].values()) for t in arms_out),
    "ncReportedCountPerArm": {t: len(arms_out[t]["ncReported"]) for t in list(arms_out)[:3]},
    "cl02": det, "cl02Metric": det_metric,
    "cl03": cl03,
    "cl04BuildShort": {k: cl04_build[k] for k in ("secPins","swPins","exactE","exactCopperOnly","shortPairsCount","shortPhysClusters","pathLenSegs")},
    "cl07Line": out_all["cl07LineGeom"],
    "mcuErc": arms_out["mcu__pages_erc"]["ercRaw"], "mcuBoot": [boot_nets, boot60_nets],
    "fbExactCDetail": fb_exact_c_nets,
    "report21": report_21,
};
(OUT / "summary_ref_print.json").write_text(json.dumps(brief_summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
print("REF_SCRIPT_OK arms=", len(arms_out), "mismatches=", len(brief_summary["mismatchVsReported"]))
