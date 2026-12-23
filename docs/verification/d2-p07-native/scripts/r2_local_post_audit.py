#!/usr/bin/env python3
"""Local post-audit for d2-p07-r2 (offline from locked-session captures)."""
import heapq, json, math, os, re, subprocess, sys
from pathlib import Path
from types import SimpleNamespace
os.environ["BOARDWISE_NO_AUTO_DAEMON"] = "1"
WT = Path(r"E:/boardwise/.tmp_wt/d2-p07-r2")
PY = r"E:/boardwise/.venv/Scripts/python.exe"
TRACK = WT / "docs/verification/d2-p07-native"
INPUTS = TRACK / "inputs"
LOCAL = Path(r"E:/boardwise/evidence/d2-p07-native")
sys.path.insert(0, str(WT / "src")); sys.path.insert(0, str(WT / "tests"))
from boardwise import cli as bwcli
from boardwise.core.layoutplan import LayoutPlan
from boardwise.core.symbolprofile import SymbolProfile
from boardwise.core.geometry import transform_point
import test_p3_rail_stems as ruler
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
import hashlib
def sha_file(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def parse_svg_wire_polylines(svg_text):
    polys = []
    for tag in re.findall(r"<polyline\b[^>]*>", svg_text):
        if "c_partid=" + chr(34) + "wire" + chr(34) not in tag: continue
        m = re.search(r"\bpoints=" + chr(34) + "([^" + chr(34) + "]+)" + chr(34), tag)
        if not m: continue
        nums = [float(x) for x in m.group(1).replace(",", " ").split()]
        pts = [(nums[i], -nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
        if len(pts) >= 2: polys.append(pts)
    return polys
def on_seg(p, a, b, eps=1e-4):
    px, py = p; ax, ay = a; bx, by = b
    cross = (px - ax) * (by - ay) - (py - ay) * (bx - ax)
    L = math.hypot(bx - ax, by - ay)
    if L < eps: return math.hypot(px - ax, py - ay) < eps
    if abs(cross) / L > eps: return False
    dot = (px - ax) * (bx - ax) + (py - ay) * (by - ay)
    return -eps <= dot <= L * L + eps
def poly_len(pts): return sum(math.hypot(b[0]-a[0], b[1]-a[1]) for a, b in zip(pts, pts[1:]))
def count_bends(pts):
    bends = 0; prev = None
    for a, b in zip(pts, pts[1:]):
        dx, dy = b[0]-a[0], b[1]-a[1]
        if abs(dx) < 1e-6 and abs(dy) < 1e-6: continue
        d = "h" if abs(dy) < 1e-6 else "v"
        if prev is not None and d != prev: bends += 1
        prev = d
    return bends
class DSU:
    def __init__(self): self.p = {}
    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x: self.p[x] = self.p[self.p[x]]; x = self.p[x]
        return x
    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb: self.p[rb] = ra

def model_fp(model, page_uuids):
    raw = {u: {"rows": [], "flags": []} for u in page_uuids}
    for b in model.boards:
        vals = list(b.components.values()) if isinstance(b.components, dict) else list(b.components)
        by_des = {getattr(c, "designator", None): c for c in vals}
        for des, placements in (getattr(b, "symbol_placements", None) or {}).items():
            items = placements if isinstance(placements, (list, tuple)) else [placements]
            for pl in items:
                pg = getattr(pl, "page", None)
                if pg in raw:
                    c = by_des.get(des); pins = []; base = None
                    if c is not None:
                        base = [getattr(c, "value", None), getattr(c, "lcsc_part", None), getattr(c, "mpn", None)]
                        pins = sorted([[str(getattr(p, "number", "")), str(getattr(p, "net", ""))] for p in (c.pins or [])])
                    raw[pg]["rows"].append({"des": str(des), "rid": str(getattr(pl, "record_id", "")), "pid": str(getattr(pl, "part_id", "")), "base": base, "pins": pins, "rot": float(getattr(pl, "rotation", 0.0) or 0.0), "mir": bool(getattr(pl, "mirror", False))})
        for ff in (getattr(b, "flag_facts", None) or []):
            for e in (ff.get("evidence") or []):
                pg = e.get("pageUuid")
                if pg in raw: raw[pg]["flags"].append([ff.get("net"), ff.get("class"), e.get("x"), e.get("y"), e.get("rotation")])
    out = {}
    for u, d in raw.items():
        rows = sorted(d["rows"], key=lambda r: (r["des"], r["rid"]))
        recs = [[r["des"], r["rid"], r["pid"], r["base"], [p[0] for p in r["pins"]], r["rot"], r["mir"]] for r in rows]
        groups = {}; named = {}
        for r in rows:
            for pn, nn in r["pins"]:
                groups.setdefault(nn, set()).add(r["des"] + "." + pn)
                if not re.fullmatch(r"NET[0-9]+", str(nn)): named[r["des"] + "." + pn] = nn
        part = sorted([sorted(v) for v in groups.values()])
        fl = sorted(d["flags"], key=lambda x: str(x))
        blob = json.dumps({"r": recs, "p": part, "n": named, "f": fl}, sort_keys=True, ensure_ascii=False).encode("utf-8")
        out[u] = {"componentCount": len(rows), "flagEvidenceCount": len(fl), "sha": hashlib.sha256(blob).hexdigest(), "named": named}
    return out

def main():
    TRACK_FILES = TRACK
    mapping = json.loads((TRACK / "r2_mapping.json").read_text(encoding="utf-8"))
    spec_to_live = mapping["specToLive"]
    page_uuid = mapping["pageUuid"]
    circuit = json.loads((INPUTS / "circuit.json").read_text(encoding="utf-8"))
    pf = json.loads((TRACK / "r2_preflight.json").read_text(encoding="utf-8"))
    gate_check = json.loads((TRACK / "r2_offline_gate_check.json").read_text(encoding="utf-8"))
    live_local = json.loads((LOCAL / "r2_live_readback_local.json").read_text(encoding="utf-8"))
    render_info = json.loads((TRACK / "r2_bridge_readback.json").read_text(encoding="utf-8"))["render"]
    protel_local = LOCAL / "r2_p07_protel2.net"
    circ_sha0 = sha_file(INPUTS / "circuit.json"); protel_sha0 = sha_file(protel_local)

    pa_script = TRACK / "scripts/protel2_audit.py"
    runs_spec = [("clean_initial", "clean", LOCAL / "r2_pa_clean_initial.json"), ("mutate_expect", "tamper-expect", LOCAL / "r2_pa_tamper_expect.json"), ("mutate_protel", "tamper-protel", LOCAL / "r2_pa_tamper_protel.json"), ("clean_restore", "clean", TRACK / "r2_protel2_audit.json")]
    nc_rows = []
    for label, mode, out_path in runs_spec:
        argv = [PY, "-B", str(pa_script), "--mode", mode, "--protel2", str(protel_local), "--circuit", str(INPUTS / "circuit.json"), "--mapping", str(TRACK / "r2_mapping.json"), "--out", str(out_path)]
        p = subprocess.run(argv, cwd=str(WT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        res = json.loads(out_path.read_text(encoding="utf-8"))
        failed_nets = [{"srcNet": cc["srcNet"], "missingOnPage": cc.get("missingOnPage"), "extraOnPage": cc.get("extraOnPage")} for cc in res.get("netChecks", []) if not cc.get("ok")]
        nc_rows.append({"label": label, "mode": mode, "command": " ".join(argv[1:]), "exitCode": p.returncode, "ok": res.get("ok"),
                        "stdoutVerbatim": p.stdout.strip(), "summaryLine": p.stdout.strip(), "stderrTail": p.stderr.strip()[-200:],
                        "netCountOK": res.get("netCountOK"), "netCountExpected": res.get("netCountExpected"), "netCountOKCount": (sum(1 for cc in res.get("netChecks", []) if cc.get("ok"))),
                        "pinPartitionAllOK": res.get("pinPartitionAllOK"), "pinCountExpected": res.get("pinCountExpected"), "uniqueIdDesMatch": res.get("uniqueIdDesMatch"),
                        "failedNets": failed_nets, "outputJson": str(out_path)})
    nc_ok = (nc_rows[0]["exitCode"] == 0 and nc_rows[0]["ok"] is True and nc_rows[1]["exitCode"] == 1 and nc_rows[1]["ok"] is False and nc_rows[2]["exitCode"] == 1 and nc_rows[2]["ok"] is False and nc_rows[3]["exitCode"] == 0 and nc_rows[3]["ok"] is True)
    nc_doc = {"allExpectationsMet": nc_ok, "expectPattern": "0,1,1,0 exit codes with ok True,False,False,True", "inputFilesUnchanged": (sha_file(INPUTS / "circuit.json") == circ_sha0 and sha_file(protel_local) == protel_sha0), "runs": nc_rows}
    write_json(TRACK / "r2_negative_controls.json", nc_doc)
    pclean = json.loads((TRACK / "r2_protel2_audit.json").read_text(encoding="utf-8"))

    # lint scoped + unscoped
    lint_env = dict(os.environ, PYTHONPATH=str(WT / "src"), BOARDWISE_NO_AUTO_DAEMON="1")
    lint_env.pop("BOARDWISE_WRITE_PROJECTS", None)
    page_uids = sorted({v["uniqueId"] for v in spec_to_live.values()})
    full_nl = json.loads((LOCAL / "r2_lint_netlist.json").read_text(encoding="utf-8"))
    nl_obj = json.loads(full_nl["text"])
    comps_all = nl_obj["components"]
    nl_filtered = dict(nl_obj); nl_filtered["components"] = {u: comps_all[u] for u in page_uids if u in comps_all}
    ftext = json.dumps(nl_filtered, ensure_ascii=False, indent=2)
    page_nl_doc = {"type": "EasyEDA", "source": full_nl.get("source"), "size": len(ftext), "text": ftext}
    page_nl_path = TRACK / "r2_lint_netlist_page_scoped.json"
    write_json(page_nl_path, page_nl_doc)
    def run_lint(nl_path, out_json, log_name):
        lp = subprocess.run([PY, "-B", "-m", "boardwise.cli", "draw", "lint", "--snapshot", str(LOCAL / "r2_lint_snapshot.json"), "--render", str(LOCAL / "p07_r2_native_final.svg"), "--bodies", str(LOCAL / "r2_lint_bodies.json"), "--netlist", str(nl_path), "--json", str(out_json)], cwd=str(WT), env=lint_env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        (LOCAL / log_name).write_text(lp.stdout + "\n" + lp.stderr, encoding="utf-8")
        return lp.returncode, json.loads(Path(out_json).read_text(encoding="utf-8"))
    uns_path = TRACK / "r2_lint_report_unscoped_fullschematic.json"
    rc_uf, lj_full = run_lint(LOCAL / "r2_lint_netlist.json", uns_path, "r2_lint_unscoped_stdout.log")
    lint_path = TRACK / "r2_lint_report.json"
    rc_pg, lj = run_lint(page_nl_path, lint_path, "r2_lint_pagescoped_stdout.log")
    def sev_counts(lj):
        c = {"ERROR": 0, "WARN": 0, "INFO": 0}
        for f in (lj.get("findings") or []):
            s = str(f.get("severity") or f.get("level") or "").upper()
            if "ERR" in s: c["ERROR"] += 1
            elif "WARN" in s: c["WARN"] += 1
            else: c["INFO"] += 1
        return c
    lint_sum = {"exitCode": rc_pg, "reportExitCode": lj.get("exitCode"), "counts": lj.get("counts"), "bySeverityComputed": sev_counts(lj), "skipped": lj.get("skipped"), "skippedCount": len(lj.get("skipped") or []), "findingCount": len(lj.get("findings") or []), "netlistStats": lj.get("netlist"), "findings": lj.get("findings"), "reportPath": str(lint_path)}
    lint_uns_sum = {"exitCode": rc_uf, "reportExitCode": lj_full.get("exitCode"), "counts": lj_full.get("counts"), "bySeverityComputed": sev_counts(lj_full), "skipped": lj_full.get("skipped"), "findingCount": len(lj_full.get("findings") or []), "netlistStats": lj_full.get("netlist"), "findings": lj_full.get("findings"), "reportPath": str(uns_path), "note": "Unfiltered host EasyEDA netlist covers other pages of multi-page Schematic2 too; L12 loops all netlist components so it can flag pre-existing components on other existing pages, not on ALLOWED_TEST_PAGE. Page-scoped report filters components to this page 3 UniqueIds without altering any pin net."}

    # SVG copper union-find + S-22 + orthogonality
    svg_text = (LOCAL / "p07_r2_native_final.svg").read_text(encoding="utf-8")
    polys = parse_svg_wire_polylines(svg_text)
    svg_segs = [SimpleNamespace(net=None, points=pts) for pts in polys]
    prof_list = json.loads((INPUTS / "profiles.json").read_text(encoding="utf-8"))["profiles"]
    pmap = {p["symbolRef"]: SymbolProfile.from_dict(p) for p in prof_list}
    circ_parts_sym = {p["id"]: p["symbolRef"] for p in circuit["parts"]}
    pin_net_src = {m: n["id"] for n in circuit["nets"] for m in n["members"]}
    pin_tips = {}; exps = []
    for net in circuit["nets"]:
        for member in net["members"]:
            pid, _, pn = member.partition(".")
            info = spec_to_live[pid]; prof = pmap[circ_parts_sym[pid]]
            pin = ruler._pin_for(prof, pn)
            tx, ty = transform_point(pin.tip[0], pin.tip[1], rotation=info["rotation"], mirror=bool(info["mirror"]), ox=info["x"], oy=info["y"])
            dx0, dy0 = ruler._DIRECTIONS[pin.direction]
            ax, ay = transform_point(dx0, dy0, rotation=info["rotation"], mirror=bool(info["mirror"]), ox=0.0, oy=0.0)
            pin_tips[member] = (tx, ty)
            exps.append((member, None, (tx, ty), (ax, ay)))
    s22_def = ruler._axis_stem_defects(exps, svg_segs)
    s22_rows = [{"specPin": e[0], "tip": [round(e[2][0],3), round(e[2][1],3)], "s22OK": len(ruler._axis_stem_defects([e], svg_segs)) == 0} for e in exps]
    s22_live = {"allOK": len(s22_def) == 0, "pinCount": len(exps), "passCount": sum(1 for r in s22_rows if r["s22OK"]), "defectCount": len(s22_def), "defects": s22_def, "rows": s22_rows}
    dsu = DSU(); edges = []
    for pi, pts in enumerate(polys):
        for a, b in zip(pts, pts[1:]):
            eid = "e" + str(len(edges)); edges.append((eid, a, b))
            ka = ("pt", round(a[0],3), round(a[1],3)); kb = ("pt", round(b[0],3), round(b[1],3))
            dsu.union(ka, eid); dsu.union(kb, eid); dsu.union(ka, kb)
    verts = list({(round(x,3), round(y,3)) for pts in polys for x, y in pts})
    for (vx, vy) in verts:
        for eid, a, b in edges:
            if on_seg((vx, vy), a, b): dsu.union(("pt", vx, vy), eid)
    comp_to_pins = {}; net_to_roots = {}
    for member, tip in pin_tips.items():
        root = dsu.find(("pt", round(tip[0],3), round(tip[1],3)))
        comp_to_pins.setdefault(root, set()).add(member)
        net_to_roots.setdefault(pin_net_src[member], set()).add(root)
    cross_roots = {str(k): sorted(v) for k, v in comp_to_pins.items() if len({pin_net_src[m] for m in v}) > 1}
    signal_pure = {n["id"]: (len(net_to_roots.get(n["id"], ())) == 1) for n in circuit["nets"] if n.get("class") == "signal"}
    non_orth = 0; cross_sites = set()
    hedges = []; vedges = []
    for _, a, b in edges:
        if abs(a[0]-b[0]) > 1e-6 and abs(a[1]-b[1]) > 1e-6: non_orth += 1
        if abs(a[1]-b[1]) < 1e-6 and abs(a[0]-b[0]) > 1e-6: hedges.append((a, b))
        if abs(a[0]-b[0]) < 1e-6 and abs(a[1]-b[1]) > 1e-6: vedges.append((a, b))
    for ha, hb in hedges:
        x1, x2 = sorted((ha[0], hb[0])); y = ha[1]
        for va, vb in vedges:
            y1, y2 = sorted((va[1], vb[1])); x = va[0]
            if x1 + 1e-4 < x < x2 - 1e-4 and y1 + 1e-4 < y < y2 - 1e-4: cross_sites.add((round(x,2), round(y,2)))

    # _parse_archive model audit
    model_after, _ = bwcli._parse_archive(LOCAL / "r2_live_export_after.epro2")
    des_expected = {v["liveDesignator"] for v in spec_to_live.values()}
    expected_spec = {m: n["id"] for n in circuit["nets"] for m in n["members"]}
    candidate_models = []
    for b in model_after.boards:
        vals = list(b.components.values()) if isinstance(b.components, dict) else list(b.components)
        matched = [cc for cc in vals if getattr(cc, "designator", None) in des_expected]
        if len(matched) == 3: candidate_models.append((page_uuid in (getattr(b.board, "page_uuids", ()) or ()), b, matched))
    candidate_models.sort(key=lambda t: 0 if t[0] else 1)
    model_audit = None
    if candidate_models:
        _, b, matched = candidate_models[0]
        pin_net = {}
        for spec_id in sorted(spec_to_live):
            ldes = spec_to_live[spec_id]["liveDesignator"]
            cc = [x for x in matched if x.designator == ldes][0]
            for pm in (cc.pins or []): pin_net[f"{spec_id}.{pm.number}"] = pm.net
        rows = []; all_ok = True
        for spec_pin, src_net in sorted(expected_spec.items()):
            live_net = pin_net.get(spec_pin)
            mates_src = sorted(m for m in expected_spec if expected_spec[m] == src_net)
            mates_live = sorted(m for m, ln in pin_net.items() if live_net is not None and ln == live_net)
            okp = (mates_live == mates_src and live_net is not None); all_ok = all_ok and okp
            rows.append({"pin": spec_pin, "srcNet": src_net, "liveNet": live_net, "partitionOK": okp, "liveMates": mates_live})
        model_audit = {"matchedComponentCount": len(matched), "pinCount": len(expected_spec), "pinPartitionAllOK": all_ok, "pin_net_keys_match_expected": sorted(pin_net.keys()) == sorted(expected_spec.keys()), "pinRows": rows}

    # forbidden pages fingerprints before discard vs after apply
    FORB = ["d87d88fe7344edee", "ebcec80076a7659e", "a421cf35fc570343", "e324a56e98e5a653", "4de22e20fbe52bcb", "d67cc69a7e0c0a1e", "77e062b7f4aa9113", "e8516dcaf2bf1d34", "ae45e482ff90bcee", "e980ada0cfac9755", "4b4a637a79066b0d"]
    m_before, _ = bwcli._parse_archive(LOCAL / "r2_before_discard_export.epro2")
    fp_b = model_fp(m_before, FORB); fp_a = model_fp(model_after, FORB)
    pages_b = {u for bb in m_before.boards for u in (getattr(bb.board, "page_uuids", ()) or ())}
    pages_a = {u for bb in model_after.boards for u in (getattr(bb.board, "page_uuids", ()) or ())}
    forb_rows = [{"pageUuid": u, "componentCountBefore": fp_b[u]["componentCount"], "componentCountAfter": fp_a[u]["componentCount"], "structShaSame": fp_b[u]["sha"] == fp_a[u]["sha"], "namedNetDiffCount": sum(1 for k in set(fp_b[u]["named"]) | set(fp_a[u]["named"]) if fp_b[u]["named"].get(k) != fp_a[u]["named"].get(k))} for u in FORB]
    census_audit = {"allForbiddenStructuralFingerprintsUnchanged": all(r["structShaSame"] for r in forb_rows), "allForbiddenComponentCountsUnchanged": all(r["componentCountBefore"] == r["componentCountAfter"] for r in forb_rows), "allForbiddenNamedNetAssignmentsUnchanged": all(r["namedNetDiffCount"] == 0 for r in forb_rows), "addedPageUuidsVsBeforeDiscard": sorted(pages_a - pages_b), "removedPageUuidsVsBeforeDiscard": sorted(pages_b - pages_a), "pageCountBefore": len(pages_b), "pageCountAfter": len(pages_a), "forbiddenRows": forb_rows}
    write_json(TRACK / "r2_census_audit.json", census_audit)

    # P44
    sel_idx = gate_check["selectedCandidateIndex"]
    lay_entry = gate_check["candidates"][sel_idx]
    lay_d = json.loads(Path(lay_entry["layoutFile"]).read_text(encoding="utf-8"))
    plan_l = LayoutPlan.from_dict(lay_d)
    official_p44 = {"P1": bwcli._draw_p44_p1(plan_l), "P2": bwcli._draw_p44_p2(plan_l), "P3": bwcli._draw_p44_p3(plan_l), "P4": bwcli._draw_p44_p4(plan_l)}
    def dist(a, b): return math.hypot(a[0]-b[0], a[1]-b[1])
    def manhattan(a, b): return abs(a[0]-b[0]) + abs(a[1]-b[1])
    p1_diag = {"R1_1_to_U1_3_pin_tip_euclid": round(dist(pin_tips["R1.1"], pin_tips["U1.3"]), 3), "R1_origin_to_U1_3_pin_tip_euclid": round(dist((spec_to_live["R1"]["x"], spec_to_live["R1"]["y"]), pin_tips["U1.3"]), 3), "R1_2_to_R2_1_pin_tip_euclid": round(dist(pin_tips["R1.2"], pin_tips["R2.1"]), 3), "thresholdNote": "diagnostic only; retired 30-65 mechanical body-distance threshold NOT applied (docs/draw.md)"}
    p2_diag = {}
    for f in live_local["netflagsLive"]:
        d = p2_diag.setdefault(f["net"], {"count": 0, "symbolNames": set(), "rotations": set()})
        d["count"] += 1; d["symbolNames"].add(str(f.get("symbolName"))); d["rotations"].add(str(f.get("rotation")))
    for nn, d in p2_diag.items(): d["symbolNames"] = sorted(d["symbolNames"]); d["rotations"] = sorted(d["rotations"]); d["uniformSymbolName"] = len(d["symbolNames"]) == 1
    lay_segs = lay_d.get("segments") or []
    p3_diag = {"layoutSegmentCountsByNet": {}, "layoutBendsByNet": {}, "layoutDrawnLengthByNet": {}, "svgNonOrthogonalEdges": non_orth, "svgCrossingSites": len(cross_sites), "crossNetCopperShortCount": len(cross_roots), "s22LiveDefectCount": len(s22_def)}
    for s in lay_segs: p3_diag["layoutSegmentCountsByNet"].setdefault(s["net"], 0); p3_diag["layoutSegmentCountsByNet"][s["net"]] += 1
    for nn in sorted(p3_diag["layoutSegmentCountsByNet"]):
        pts_list = [s["points"] for s in lay_segs if s["net"] == nn]
        p3_diag["layoutBendsByNet"][nn] = sum(count_bends(pts) for pts in pts_list)
        p3_diag["layoutDrawnLengthByNet"][nn] = round(sum(poly_len(pts) for pts in pts_list), 3)
    ox = [spec_to_live[s]["x"] for s in ("U1", "R1", "R2")]; oy = [spec_to_live[s]["y"] for s in ("U1", "R1", "R2")]
    p4_diag = {"originSpanX": round(max(ox)-min(ox), 3), "originSpanY": round(max(oy)-min(oy), 3), "originXYList": [[spec_to_live[s]["x"], spec_to_live[s]["y"]] for s in ("U1", "R1", "R2")], "thresholdNote": "diagnostic only; origin span is not an acceptance threshold"}
    p44_doc = {"officialCliFunctions": official_p44, "officialCompileStdoutP44Lines": gate_check.get("compileP44Lines"), "liveFourDiagnostics": {"P1_hostPinDistances": p1_diag, "P2_flagDomainHomogeneity": p2_diag, "P3_noDetour": p3_diag, "P4_islandSpan": p4_diag}, "nonMechanicalNote": "P44 四条均为功能关系诊断读数，不作机械阈值裁决（机闸与视觉闸互不替代）"}
    write_json(TRACK / "r2_p44_report.json", p44_doc)

    post = {
        "ok": (nc_ok and pclean.get("ok") is True and model_audit and model_audit["pinPartitionAllOK"] and len(cross_roots) == 0 and s22_live["allOK"] and census_audit["allForbiddenStructuralFingerprintsUnchanged"] and len(census_audit["addedPageUuidsVsBeforeDiscard"]) == 0),
        "gate2Connectivity": {"protel2Ok": pclean.get("ok"), "pinPartitionAllOK": pclean.get("pinPartitionAllOK"), "pinCountExpected": pclean.get("pinCountExpected"), "netCountOK": pclean.get("netCountOK"), "netCountExpected": pclean.get("netCountExpected"), "uniqueIdDesMatch": pclean.get("uniqueIdDesMatch"), "ncAllMet": nc_ok, "ncExitPattern": [r["exitCode"] for r in nc_rows], "modelPinPartitionAllOK": model_audit["pinPartitionAllOK"] if model_audit else None, "crossNetCopperShortCount": len(cross_roots), "signalSingleCopper": signal_pure},
        "s22LiveSvg": s22_live, "lintPageScoped": lint_sum, "lintUnscoped": lint_uns_sum, "p44": p44_doc, "census": census_audit,
        "accounting": "automatic", "forceUsed": False, "gate3Visual": {"status": "PENDING_INDEPENDENT_CRITIC_AND_LEAD", "note": "本 builder 不代签视觉关"},
    }
    write_json(TRACK / "r2_post_audit.json", post)
    print("POST_AUDIT_OK=" + str(post["ok"]), "protel2=", pclean.get("pinPartitionAllOK"), "/", pclean.get("pinCountExpected"), "nets=", pclean.get("netCountOK"), "/", pclean.get("netCountExpected"), "ncExits=", [r["exitCode"] for r in nc_rows], "modelOK=", post["gate2Connectivity"]["modelPinPartitionAllOK"], "shorts=", len(cross_roots), "s22=", s22_live["passCount"], "/", s22_live["pinCount"], "lintCounts=", lint_sum["bySeverityComputed"], "skipped=", lint_sum["skipped"], "lintExit=", lint_sum["exitCode"], "censusFpUnchanged=", census_audit["allForbiddenStructuralFingerprintsUnchanged"])

if __name__ == "__main__":
    main()
