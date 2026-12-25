import json, math, sys, hashlib, collections, subprocess, os, time, re, shutil, inspect
from pathlib import Path
from collections import Counter, deque

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, "E:/boardwise/src")
from indep_core import parse_esch2, compute_graphs, eval_against_source, read_docs, on_seg, seg_touch, pt_seg_dist, dist, TOL
from boardwise.core.symbolprofile import SymbolProfile
from boardwise.engines.drawapply import posed_pin_offsets
from boardwise.core.geometry import transform_point

ROOT = Path("E:/boardwise")
B = ROOT / "docs/verification/ref-calib-1226"
MET = B / "metrics"
WORK = ROOT / ".tmp_ref_calib"
OUT = Path(__file__).resolve().parent
GEN_ROOT = (OUT / "gen_repro").resolve()
GEN_ROOT.mkdir(parents=True, exist_ok=True)
man = json.loads((B / "baseline/manifest.json").read_text(encoding="utf-8"))
rec = json.loads((MET / "reference_run_receipts.json").read_text(encoding="utf-8"))
bwa = json.loads((MET / "boardwise_aux_bare_and_overlay.json").read_text(encoding="utf-8"))
s22j = json.loads((MET / "boardwise_layoutplan_s22.json").read_text(encoding="utf-8"))
c2s = json.loads((MET / "c2_supplementary_probes.json").read_text(encoding="utf-8"))
c2r = json.loads((MET / "c2_reference_edit_probes.json").read_text(encoding="utf-8"))

CASE_INPUTS = {
    "ldo": "evidence/sch-parity-1220/modules/exact_run/inputs/ldo",
    "mcu": "evidence/sch-parity-1220/modules/exact_run/inputs/mcu",
    "opto_common": "evidence/sch-parity-1220/modules/exact_run/inputs/opto",
    "opto_iso": "docs/verification/parity-isolated-opto-1223/inputs",
    "flyback": "evidence/sch-parity-1220/modules/exact_run/inputs/flyback",
}
def sha(b): return hashlib.sha256(b).hexdigest()
def load_circ(case): return json.loads((ROOT / man["cases"][case]["sourceCircuitPath"]).read_text(encoding="utf-8"))
circs = {c: load_circ(c) for c in CASE_INPUTS}

# ---------- CL06 LayoutPlan independent connectivity & S-22 ----------
vec_map = {"left": (-1.0,0.0), "right": (1.0,0.0), "up": (0.0,1.0), "down": (0.0,-1.0), "top": (0.0,1.0), "bottom": (0.0,-1.0)}

def analyze_lp(lp_path, prof_path, circ):
    lp = json.loads(Path(lp_path).read_text(encoding="utf-8"))
    pdoc = json.loads(Path(prof_path).read_text(encoding="utf-8"))
    profs = {p["symbolRef"]: p for p in pdoc["profiles"]}
    subs = []  # {id, segIdx, p0, p1, segNet}
    for si, seg in enumerate(lp.get("segments", [])):
        pts = seg.get("points") or []
        for k in range(len(pts) - 1):
            x1, y1 = float(pts[k][0]), float(pts[k][1])
            x2, y2 = float(pts[k+1][0]), float(pts[k+1][1])
            if math.hypot(x2-x1, y2-y1) > 1e-6:
                subs.append({"id": len(subs), "segIdx": si, "p0": (x1, y1), "p1": (x2, y2), "s": (x1, y1, x2, y2), "segNet": seg.get("net")})
    labels = lp.get("labels") or []
    powers = lp.get("powerSymbols") or []
    # all placed pins
    all_pins = {}
    for part in lp.get("parts", []):
        ref = part["partId"]
        rp_raw = profs.get(part["symbolRef"])
        if not rp_raw: continue
        pr_obj = SymbolProfile.from_dict(rp_raw)
        posed = posed_pin_offsets(pr_obj, float(part["rotation"]), bool(part.get("mirror", False)))
        for p in rp_raw["pins"]:
            num = str(p["number"])
            full = f"{ref}.{num}"
            dx, dy = posed[num]
            tip = (round(float(part["x"]) + float(dx), 6), round(float(part["y"]) + float(dy), 6))
            all_pins[full] = {"tip": tip, "pinRaw": p, "part": part, "pr_obj": pr_obj}

    # pure wire DSU over subsegments + pins (NO use of seg.net for connectivity)
    parent = {}
    def find(x):
        if x not in parent: parent[x] = x
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb: parent[rb] = ra

    for i in range(len(subs)):
        a = subs[i]
        for j in range(i+1, len(subs)):
            b = subs[j]
            if seg_touch(a["s"], b["s"], 1e-3):
                union(("s", a["id"]), ("s", b["id"]))
    pin_touch_subs = {}
    for full, pi in all_pins.items():
        t = pi["tip"]
        inc = [s["id"] for s in subs if on_seg(t, s["s"], 1e-3)]
        pin_touch_subs[full] = inc
        for sid in inc:
            union(("pin", full), ("s", sid))

    # pure wire groups of pins
    pgroups = collections.defaultdict(set)
    for full in all_pins:
        pgroups[find(("pin", full))].add(full)

    # electrical DSU adds labels & power flags (label at pin tip or label anchor on subsegment; flag at pin tip or anchor on subsegment)
    for lb in labels:
        lx, ly = float(lb["x"]), float(lb["y"])
        lnet = lb.get("net") or lb.get("text") or lb.get("value") or lb.get("label")
        node = ("lbnet", str(lnet))
        for s in subs:
            if pt_seg_dist((lx, ly), s["s"]) <= 0.5:
                union(node, ("s", s["id"]))
        for full, pi in all_pins.items():
            if dist((lx, ly), pi["tip"]) <= 1e-3:
                union(node, ("pin", full))
    for ps in powers:
        px, py = float(ps["x"]), float(ps["y"])
        pnet = ps.get("net") or ps.get("name") or ps.get("text")
        node = ("lbnet", str(pnet))
        for s in subs:
            if pt_seg_dist((px, py), s["s"]) <= 0.5:
                union(node, ("s", s["id"]))
        for full, pi in all_pins.items():
            if dist((px, py), pi["tip"]) <= 1e-3:
                union(node, ("pin", full))

    egroups = collections.defaultdict(set)
    for full in all_pins:
        egroups[find(("pin", full))].add(full)

    exp_nets = {n["id"]: set(n["members"]) for n in circ["nets"]}
    exp_pins = set().union(*exp_nets.values())
    declared_pins_present = sorted(exp_pins & set(all_pins))
    unment_pins = sorted(set(all_pins) - exp_pins)
    # pin_audit style counts (all pins in actual group vs exp)
    exact_cnt = 0; scope_match_cnt = 0; wired_decl_lp = 0
    for full in declared_pins_present:
        exp = next(ms for nid, ms in exp_nets.items() if full in ms for ms in [exp_nets[nid]])
        act_all = egroups[find(("pin", full))]
        if act_all == exp: exact_cnt += 1
        if exp.issubset(act_all): scope_match_cnt += 1
        if pin_touch_subs.get(full) or any(abs(float(lb["x"])-all_pins[full]["tip"][0])<=1e-3 and abs(float(lb["y"])-all_pins[full]["tip"][1])<=1e-3 for lb in labels) or any(abs(float(ps["x"])-all_pins[full]["tip"][0])<=1e-3 and abs(float(ps["y"])-all_pins[full]["tip"][1])<=1e-3 for ps in powers):
            wired_decl_lp += 1
    # exact where act only compares mentioned pins in group
    exact_mentioned_only = 0
    for full in declared_pins_present:
        exp = next(exp_nets[nid] for nid in exp_nets if full in nid or full in exp_nets[nid])
        act_m = egroups[find(("pin", full))] & exp_pins
        if act_m == exp: exact_mentioned_only += 1

    # S-22 independent on LP (strict all incident outward, denominator wire_scope vs all declared)
    s22_wire_scope = 0; s22_pass_wire_scope = 0; s22_pass_all_decl = 0
    s22_viol = []
    for full in declared_pins_present:
        pi = all_pins[full]
        part = pi["part"]; rp = pi["pinRaw"]
        od = rp.get("direction")
        if od in vec_map: vx0, vy0 = vec_map[od]
        else:
            dx0, dy0 = posed_pin_offsets(pi["pr_obj"], 0.0, False)[str(rp["number"])]
            n0 = math.hypot(dx0, dy0) or 1.0; vx0, vy0 = dx0/n0, dy0/n0
        ox, oy = transform_point(vx0, vy0, rotation=float(part["rotation"]), mirror=bool(part.get("mirror", False)), ox=0.0, oy=0.0)
        on = math.hypot(ox, oy) or 1.0; ox, oy = ox/on, oy/on
        inc_ids = pin_touch_subs.get(full, [])
        details = []
        ok_all = True; ok_any = False
        for sid in inc_ids:
            s = next(x for x in subs if x["id"] == sid)
            x1, y1, x2, y2 = s["s"]
            L = math.hypot(x2-x1, y2-y1)
            d1 = dist(pi["tip"], (x1, y1)); d2 = dist(pi["tip"], (x2, y2))
            interior = d1 > 1e-3 and d2 > 1e-3
            if d1 <= 1e-3: ux, uy = (x2-x1)/L, (y2-y1)/L
            elif d2 <= 1e-3: ux, uy = (x1-x2)/L, (y1-y2)/L
            else: ux, uy = (x2-x1)/L, (y2-y1)/L
            dot = ux*ox + uy*oy; cross = abs(ux*oy - uy*ox)
            good = (cross < 0.01 and dot > 0.99 and L >= 1.0 and not interior)
            details.append({"len": round(L,2), "dot": round(dot,3), "interior": interior, "ok": good})
            if good: ok_any = True
            else: ok_all = False
        if inc_ids:
            s22_wire_scope += 1
            if ok_all and ok_any: s22_pass_wire_scope += 1
            else: s22_viol.append({"pin": full, "details": details[:3]})
        # over all declared: unwired fails; wired follows ok_all
        if inc_ids and ok_all and ok_any: s22_pass_all_decl += 1

    # trace extra pins paths (for MCU)
    extra_trace = {}
    for full in sorted(set(all_pins) - exp_pins):
        if not pin_touch_subs.get(full) and full not in ("U1.63", "U1.64"):
            continue
        pure_g = sorted(pgroups[find(("pin", full))])
        # BFS over subs to nearest mentioned pin of same pure-wire group
        start_ids = pin_touch_subs.get(full, [])
        ment_in_g = [p for p in pure_g if p in exp_pins]
        target_subs = {sid for p in ment_in_g for sid in pin_touch_subs.get(p, [])}
        prev = {sid: None for sid in start_ids}
        dq = deque(start_ids)
        hit = None
        while dq and hit is None:
            c = dq.popleft()
            if c in target_subs and c not in start_ids:
                hit = c; break
            cs = next(x for x in subs if x["id"] == c)
            for nb_s in subs:
                if nb_s["id"] not in prev and seg_touch(cs["s"], nb_s["s"], 1e-3):
                    prev[nb_s["id"]] = c; dq.append(nb_s["id"])
        path_pts = []
        if hit is not None:
            chain = []
            c = hit
            while c is not None:
                chain.append(c); c = prev[c]
            chain.reverse()
            for sid in chain:
                ss = next(x for x in subs if x["id"] == sid)
                path_pts.append({"segIdx": ss["segIdx"], "from": list(ss["p0"]), "to": list(ss["p1"]), "segNetProp": ss["segNet"]})
        tip = all_pins[full]["tip"]
        touching_direct = [{"segIdx": next(x for x in subs if x["id"] == sid)["segIdx"],
                            "sub": list(next(x for x in subs if x["id"] == sid)["s"]),
                            "segNetProp": next(x for x in subs if x["id"] == sid)["segNet"]} for sid in start_ids]
        extra_trace[full] = {"tip": list(tip), "pureWireGroupPins": pure_g, "elecGroupPins": sorted(egroups[find(("pin", full))]),
                             "directTouchingSubs": touching_direct, "bfsPathToMentioned": path_pts, "mentionedReached": ment_in_g}

    return {
        "lpPath": str(lp_path), "segPolylineCount": len(lp.get("segments", [])), "subSegCount": len(subs),
        "labelCount": len(labels), "powerCount": len(powers),
        "labelSample": labels[:2], "powerSample": powers[:2],
        "declaredTotal": len(exp_pins), "placedDeclaredCount": len(declared_pins_present), "allPlacedPinCount": len(all_pins),
        "unmentionedPlacedCount": len(unment_pins), "unmentionedWithWireTouch": sum(1 for u in unment_pins if pin_touch_subs.get(u)),
        "pinAuditIndep": {"exactAllPins": exact_cnt, "exactMentionedOnly": exact_mentioned_only, "scopeMatchSuperset": scope_match_cnt, "wired": wired_decl_lp},
        "s22Indep": {"wireScope": s22_wire_scope, "passOverWireScope": s22_pass_wire_scope, "passOverAllDeclared": s22_pass_all_decl, "mentionedTotal": len(exp_pins), "violSample": s22_viol[:6]},
        "extraPinTraces": extra_trace,
    }

lp_results = {}
for case in CASE_INPUTS:
    circ = circs[case]
    prof_bare = ROOT / CASE_INPUTS[case] / "profiles.json"
    lp_bare = WORK / f"bw_compile/{case}/cand1.layout.json"
    cr_bare_p = WORK / f"bw_compile/{case}/compile_result.json"
    cr_bare = json.loads(cr_bare_p.read_text(encoding="utf-8")) if cr_bare_p.exists() else {}
    lp_results[case] = {"bareCli": analyze_lp(lp_bare, prof_bare, circ)}
    for arm_name, lp_rel, prof_p in [
        ("overlay_bare_orig", WORK / f"bw_overlay_arm/{case}/bare_orig/cand1.layout.json", WORK / f"bw_overlay_arm/{case}.base.profiles.json"),
        ("overlay_declared", WORK / f"bw_overlay_arm/{case}/declared_overlay/cand1.layout.json", WORK / f"bw_overlay_arm/{case}.merged.profiles.json"),
    ]:
        if Path(lp_rel).exists() and Path(prof_p).exists():
            lp_results[case][arm_name] = analyze_lp(lp_rel, prof_p, circ)
    # metrics bwa summary for all arms in bwa.cases[case]['arms']
    arms_b = {}
    for aname, av in (bwa.get("cases", {}).get(case, {}).get("arms") or {}).items():
        arms_b[aname] = {k: av.get(k) for k in ("compilerOk","ok","compileWallS","hard_count","grammar_count","soft_metrics","label_count","flag_count","pin_audit","geometrySha256","rejectedCount","failureCount")}
        arms_b[aname]["pin_audit"] = av.get("pin_audit")
        arms_b[aname]["grammar_sample_first"] = (av.get("grammar_sample") or [])[:2]
    lp_results[case]["bwaArmsSummary"] = arms_b
    lp_results[case]["bwaCasesKeys"] = list((bwa.get("cases", {}).get(case, {}).keys()))
    lp_results[case]["bwaOtherCaseFields"] = {k: v for k, v in (bwa.get("cases", {}).get(case, {}) or {}).items() if k != "arms"}
    lp_results[case]["s22JsonBare"] = s22j.get(case, {}).get("bareCli")
    lp_results[case]["compileResultBare"] = {
        "ok": cr_bare.get("ok"), "route": cr_bare.get("route"), "mode": cr_bare.get("mode"),
        "candidate0": (cr_bare.get("candidates") or [None])[0],
        "rejectedCount": len(cr_bare.get("rejected") or []),
        "failureRoundsCount": len(cr_bare.get("failureRounds") or []),
        "failureRoundsSample": (cr_bare.get("failureRounds") or [])[:2],
        "delivery": cr_bare.get("delivery"),
    }

# Extract how bwa pin_audit and boardwise route/topology search were computed from runner scripts
runner_snippets = {}
for fn in ["run_bw_compile.py", "run_bw_arms.py"]:
    p = WORK / fn
    if p.exists():
        txt = p.read_text(encoding="utf-8")
        idx = txt.find("pin_audit")
        runner_snippets[fn] = txt[max(0, idx-1800):idx+900] if idx >= 0 else txt[:1200]

# CL08 / CL09 fresh gen + on-disk comparisons
exe = man.get("referenceBinary")
if isinstance(exe, dict):
    exe = exe.get("path") or exe.get("exe") or next(iter(exe.values()))
exe = str(exe)
if not Path(exe).exists():
    v4t = (WORK / "run_supplementary_c2_v4.py").read_text(encoding="utf-8")
    m_exe = re.search(r'EXE\s*=\s*(?:Path\()?\s*[\'"]([^\'"]+)[\'"]', v4t)
    if m_exe: exe = m_exe.group(1)
lib_dir = str((WORK / "lib").resolve())

def safe_inside(p):
    rp = Path(p).resolve()
    assert str(rp).startswith(str(OUT.resolve()) + os.sep) or rp == OUT.resolve(), f"unsafe path outside writeScope: {rp}"
    return rp

gen_calls = []
def run_ref_gen(args, cwd, timeout=20):
    cwd_r = safe_inside(cwd)
    cwd_r.mkdir(parents=True, exist_ok=True)
    for a in args:
        pa = Path(a)
        if pa.is_absolute():
            safe_inside(pa)
    env = dict(os.environ)
    env["EASYEDATOOL_LIB"] = lib_dir
    t0 = time.time()
    p = subprocess.run([exe] + [str(a) for a in args], env=env, cwd=str(cwd_r), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    dt = round(time.time() - t0, 3)
    rec_g = {"args": [str(a) for a in args], "rc": p.returncode, "wallS": dt,
             "keyStdout": [l for l in p.stdout.splitlines() if any(k in l for k in ("注意", "原理图", "布局", "PCB", "只写", "改过", "出图框"))][:8],
             "stderrTail": p.stderr[-300:]}
    gen_calls.append(rec_g)
    return rec_g

def proj_state(proj_dir):
    proj_dir = Path(proj_dir)
    esch_files = sorted(proj_dir.rglob("*.esch2"))
    pos, tpos = {}, {}
    segs_directed = Counter()
    segs_undir = Counter()
    for ep in esch_files:
        for d in read_docs(ep):
            if d["docType"] != "SCH_PAGE": continue
            attrs = collections.defaultdict(dict)
            for m, pay in d["recs"]:
                if m.get("type") == "ATTR" and pay.get("parentId"):
                    attrs[pay["parentId"]][pay.get("key")] = pay
            for m, pay in d["recs"]:
                if m.get("type") == "COMPONENT":
                    a = attrs.get(m["id"], {})
                    if (a.get("Global Net Name") or {}).get("value") or ("Width" in a and "Height" in a): continue
                    ref = str((a.get("Designator") or {}).get("value") or "")
                    pos[ref] = [pay.get("x"), pay.get("y"), pay.get("rotation") or 0, bool(pay.get("isMirror"))]
                    da, na = a.get("Designator") or {}, a.get("Name") or {}
                    tpos[ref] = [da.get("x"), da.get("y"), na.get("x"), na.get("y")]
                elif m.get("type") == "LINE":
                    t = (pay["startX"], pay["startY"], pay["endX"], pay["endY"])
                    segs_directed[t] += 1
                    segs_undir[tuple(sorted([(t[0], t[1]), (t[2], t[3])]))] += 1
    pcbs = sorted(proj_dir.rglob("*.epcb2"))
    pcb_bytes = pcbs[0].read_bytes() if pcbs else b""
    parsed = parse_esch2(esch_files, {})
    return {"pos": pos, "tpos": tpos, "segsD": segs_directed, "segsU": segs_undir,
            "pcbSha": sha(pcb_bytes), "eschSha": sha(esch_files[0].read_bytes()) if esch_files else None,
            "eschFiles": [str(p) for p in esch_files], "parsedObj": parsed}

def multiset_unchanged(c0, c1):
    return sum((c0 & c1).values())

def reverse_parts_toml(txt):
    import tomllib
    orig_parts = tomllib.loads(txt)["parts"]
    matches = list(re.finditer(r"(?m)^\[\[parts\]\]", txt))
    if not matches:
        raise RuntimeError("no [[parts]]")
    # find end of each parts block: next line starting with '[' that is not '[[parts]]'
    spans = []
    for i, m in enumerate(matches):
        start = m.start()
        nxt = re.search(r"(?m)^\[", txt[m.end():])
        end = (m.end() + nxt.start()) if nxt else len(txt)
        spans.append((start, end))
    first_s = spans[0][0]
    last_e = spans[-1][1]
    # verify all between first_s and last_e belongs to parts blocks (only whitespace/comments between)
    between = txt[first_s:last_e]
    blocks_txt = between[spans[0][0]-first_s:]
    # split by [[parts]] headers
    raw_blocks = re.split(r"(?m)(?=^\[\[parts\]\])", between)
    raw_blocks = [b for b in raw_blocks if b.strip()]
    assert len(raw_blocks) == len(orig_parts), (len(raw_blocks), len(orig_parts))
    rev_blocks = list(reversed(raw_blocks))
    new_txt = txt[:first_s] + "".join(rev_blocks) + txt[last_e:]
    assert tomllib.loads(new_txt)["parts"] == list(reversed(orig_parts))
    return new_txt

c2_fresh = {}
base_tomls = {f"{r['case']}__{r['arm']}": (ROOT / r["tomlPathLocal"]).read_text(encoding="utf-8") for r in rec["matrix"]}

for case in ("ldo", "flyback", "mcu"):
    sdir = GEN_ROOT / f"base_{case}"
    sdir.mkdir(parents=True, exist_ok=True)
    tpath = sdir / "design.toml"
    tpath.write_bytes(base_tomls[f"{case}__pages_erc"].encode("utf-8"))
    proj = sdir / "proj"
    g0 = run_ref_gen(["gen", str(tpath), "--out", str(proj), "--no-pour"], sdir)
    st0 = proj_state(proj)
    parsed0 = st0["parsedObj"]
    ev0 = eval_against_source(parsed0, compute_graphs(parsed0), circs[case])
    disk_p1 = (WORK / "runs" / case / "pages_erc" / "sch" / "Schematic1" / "P1.esch2")
    c2_fresh[f"base_{case}"] = {
        "genRc": g0["rc"], "exactE": ev0["exactElectricalNetCount"], "expNets": ev0["expectedNetCount"],
        "partitionExact": ev0["partitionExactGlobal"], "partCount": len(st0["pos"]), "segCount": sum(st0["segsD"].values()),
        "freshP1Sha": st0["eschSha"], "runsDirP1Sha": sha(disk_p1.read_bytes()), "freshEqualsRunsDirP1": st0["eschSha"] == sha(disk_p1.read_bytes()),
        "pcbSha": st0["pcbSha"], "designLayoutTomlExistsAfterGen": (sdir / "design.layout.toml").exists(),
        "r1Des": st0["tpos"].get("R1"),
        "_state": st0,
    }

# 1) --schematic-only fresh reproduction
sc_only = []
for case, tref, nv in (("ldo", "R1", "4.7k"), ("flyback", "R3", "100k")):
    sdir = GEN_ROOT / f"sc_only_{case}"
    sdir.mkdir(parents=True, exist_ok=True)
    tpath = sdir / "design.toml"
    tpath.write_bytes(base_tomls[f"{case}__pages_erc"].encode("utf-8"))
    proj = sdir / "proj"
    g0 = run_ref_gen(["gen", str(tpath), "--out", str(proj), "--no-pour"], sdir)
    s0 = proj_state(proj)
    txt = tpath.read_text(encoding="utf-8")
    pat = re.compile(r'(ref = "' + tref + r'"\n(?:[^\n]*\n)*?value = )"(?:[^"\\]|\\.)*"')
    txt2 = pat.sub(lambda m: m.group(1) + json.dumps(nv, ensure_ascii=False), txt, count=1)
    assert txt2 != txt
    tpath.write_bytes(txt2.encode("utf-8"))
    g1 = run_ref_gen(["gen", str(tpath), "--out", str(proj), "--schematic-only"], sdir)
    s1 = proj_state(proj)
    others_moved = [r for r in s0["pos"] if r != tref and s0["pos"][r] != s1["pos"].get(r)]
    inv_text_changed = [r for r in s0["tpos"] if r != tref and s0["tpos"][r] != s1["tpos"].get(r)]
    p1 = s1["parsedObj"]
    ev1 = eval_against_source(p1, compute_graphs(p1), circs[case])
    ondisk_sc_pcb = WORK / f"c2/sc_only_v4_{case}/proj/pcb/PCB1.epcb2"
    ondisk_sc_parsed = parse_esch2(sorted((WORK / f"c2/sc_only_v4_{case}/proj").rglob("*.esch2")), circs[case])
    ev_ondisk = eval_against_source(ondisk_sc_parsed, compute_graphs(ondisk_sc_parsed), circs[case])
    sc_only.append({
        "case": case, "target": tref, "freshInitRc": g0["rc"], "freshScOnlyRc": g1["rc"],
        "freshPcbByteIdentical": s0["pcbSha"] == s1["pcbSha"],
        "freshPcbShaEqualsRunsBasePcb": s0["pcbSha"] == c2_fresh[f"base_{case}"]["pcbSha"],
        "ondiskScOnlyPcbShaEqualsFreshBasePcb": sha(ondisk_sc_pcb.read_bytes()) == s0["pcbSha"],
        "otherPartsMoved": others_moved, "uninvolvedTextAnchorsChanged": inv_text_changed,
        "targetTextBefore": s0["tpos"].get(tref), "targetTextAfter": s1["tpos"].get(tref),
        "segsUnchangedDirectedMultiset": multiset_unchanged(s0["segsD"], s1["segsD"]),
        "segsUnchangedUndirMultiset": multiset_unchanged(s0["segsU"], s1["segsU"]),
        "segsBefore": sum(s0["segsD"].values()), "segsAfter": sum(s1["segsD"].values()),
        "freshElecExactE": ev1["exactElectricalNetCount"], "freshExpNets": ev1["expectedNetCount"], "freshPartExact": ev1["partitionExactGlobal"],
        "ondiskElecExactE": ev_ondisk["exactElectricalNetCount"], "ondiskPartExact": ev_ondisk["partitionExactGlobal"],
        "stdoutKeyLines": g1["keyStdout"],
    })
c2_fresh["schematicOnlyFresh"] = sc_only

# 2) reverse parts fresh reproduction
rev_out = []
for case in ("ldo", "mcu", "flyback"):
    sdir = GEN_ROOT / f"rev_{case}"
    sdir.mkdir(parents=True, exist_ok=True)
    tpath = sdir / "design.toml"
    tpath.write_bytes(reverse_parts_toml(base_tomls[f"{case}__pages_erc"]).encode("utf-8"))
    proj = sdir / "out"
    g = run_ref_gen(["gen", str(tpath), "--out", str(proj), "--no-pour"], sdir)
    s1 = proj_state(proj)
    s0 = c2_fresh[f"base_{case}"]["_state"]
    moved_old = [r for r in s0["pos"] if s0["pos"][r] != s1["pos"].get(r)]
    p1 = s1["parsedObj"]
    ev1 = eval_against_source(p1, compute_graphs(p1), circs[case])
    ond_dir = WORK / f"c2/ref_rev_{case}/out"
    if ond_dir.exists():
        ond_st = proj_state(ond_dir)
        ond_moved = sum(1 for r in s0["pos"] if s0["pos"][r] != ond_st["pos"].get(r))
        ond_p = ond_st["parsedObj"]
        ond_ev = eval_against_source(ond_p, compute_graphs(ond_p), circs[case])
        ond_exact = ond_ev["partitionExactGlobal"]
        ond_unch = multiset_unchanged(s0["segsD"], ond_st["segsD"])
    else:
        ond_moved = ond_exact = ond_unch = None
    rev_out.append({
        "case": case, "freshGenRc": g["rc"], "oldPartsTotal": len(s0["pos"]), "freshOldPartsMoved": len(moved_old),
        "freshSegsUnchangedDirected": multiset_unchanged(s0["segsD"], s1["segsD"]), "segsTotal": sum(s0["segsD"].values()),
        "freshExactE": ev1["exactElectricalNetCount"], "freshExpNets": ev1["expectedNetCount"], "freshPartExact": ev1["partitionExactGlobal"],
        "ondiskMoved": ond_moved, "ondiskSegsUnchanged": ond_unch, "ondiskPartExact": ond_exact,
    })
c2_fresh["reverseFresh"] = rev_out

# 3) insert C99 at front fresh reproduction
ins_out = []
for case, grp, n1, n2 in (("ldo", "ldo", "VCC_5V", "GND"), ("flyback", "power_stage", "SEC_12V", "SEC_GND")):
    sdir = GEN_ROOT / f"ins_{case}"
    sdir.mkdir(parents=True, exist_ok=True)
    base_txt = base_tomls[f"{case}__pages_erc"]
    bnames = re.findall(r'(?m)^name = "([^"]+)"', base_txt.split("[[parts]]")[0].split("[[blocks]]")[-1])
    grp_use = grp if f'name = "{grp}"' in base_txt else (bnames[0] if bnames else grp)
    new_part = f'[[parts]]\nref = "C99"\nlcsc = "C14858"\nvalue = "100nF"\nnets = {{ "1" = "{n1}", "2" = "{n2}" }}\ngroup = "{grp_use}"\n\n'
    idx = base_txt.index("[[parts]]")
    txt2 = base_txt[:idx] + new_part + base_txt[idx:]
    tpath = sdir / "design.toml"
    tpath.write_bytes(txt2.encode("utf-8"))
    proj = sdir / "out"
    g = run_ref_gen(["gen", str(tpath), "--out", str(proj), "--no-pour"], sdir)
    s1 = proj_state(proj)
    s0 = c2_fresh[f"base_{case}"]["_state"]
    moved_old = [r for r in s0["pos"] if s0["pos"][r] != s1["pos"].get(r)]
    ext_circ = json.loads(json.dumps(circs[case]))
    for n in ext_circ["nets"]:
        if n["id"] == n1 and "C99.1" not in n["members"]: n["members"].append("C99.1")
        if n["id"] == n2 and "C99.2" not in n["members"]: n["members"].append("C99.2")
    def eval_ins(parsed_i):
        gi = compute_graphs(parsed_i)
        evi = eval_against_source(parsed_i, gi, ext_circ)
        # find actual nets of C99.1 and C99.2: which source net members share elec group with C99.1
        res_c99 = {}
        for cp in ("C99.1", "C99.2"):
            grp_pins = next((s for s in gi["elec_groups"] if cp in s), set())
            match_nets = [nid for nid, ms in exp_sets(ext_circ).items() if (ms & grp_pins) and len((grp_pins & set().union(*exp_sets(ext_circ).values())) - ms) == 0 and (ms - grp_pins)==set()]
            # simpler: report mentioned pins sharing group with cp
            exp_set = set().union(*exp_sets(ext_circ).values())
            res_c99[cp] = sorted(grp_pins & exp_set)
        return {"exactE": evi["exactElectricalNetCount"], "expNets": evi["expectedNetCount"], "partExact": evi["partitionExactGlobal"],
                "shorts": evi["shortedNetPairsCount"], "unmTiedM": evi["unmentionedTiedToMentioned"], "c99GroupMentionedPins": res_c99}
    def exp_sets(c): return {n["id"]: set(n["members"]) for n in c["nets"]}
    fresh_ev = eval_ins(s1["parsedObj"])
    ond_parsed = parse_esch2(sorted((WORK / f"c2/insert_front_v4_{case}/out").rglob("*.esch2")), circs[case])
    ond_ev = eval_ins(ond_parsed)
    ond_st = proj_state(WORK / f"c2/insert_front_v4_{case}/out")
    ins_out.append({
        "case": case, "n1": n1, "n2": n2, "groupUsed": grp_use, "freshGenRc": g["rc"],
        "oldPartsTotal": len(s0["pos"]), "freshOldPartsMoved": len(moved_old), "freshMovedList": moved_old,
        "freshSegsUnchanged": multiset_unchanged(s0["segsD"], s1["segsD"]), "segsBefore": sum(s0["segsD"].values()),
        "freshExtendedEval": fresh_ev, "ondiskExtendedEval": ond_ev,
        "ondiskOldMoved": sum(1 for r in s0["pos"] if s0["pos"][r] != ond_st["pos"].get(r)),
        "ondiskSegsUnchanged": multiset_unchanged(s0["segsD"], ond_st["segsD"]),
        "ondiskLineCount": sum(ond_st["segsD"].values()),
    })
c2_fresh["insertFrontFresh"] = ins_out

# 4) CL09 external .esch2 edit -> plain gen (no layout --forget-sch, no layout.toml removal) + on-disk inspection
rp_sdir = GEN_ROOT / "replay_plain_gen"
rp_sdir.mkdir(parents=True, exist_ok=True)
rp_toml = rp_sdir / "design.toml"
rp_toml.write_bytes(base_tomls["ldo__pages_erc"].encode("utf-8"))
rp_proj = rp_sdir / "proj"
run_ref_gen(["gen", str(rp_toml), "--out", str(rp_proj), "--no-pour"], rp_sdir)
rp_ep = next(rp_proj.rglob("*.esch2"))
raw_lines = rp_ep.read_bytes().decode("utf-8").split("\n")
changed = 0
for i, ln in enumerate(raw_lines):
    if not ln or "||" not in ln: continue
    a, b = ln.split("||", 1)
    b_end = b[:-1] if b.endswith("|") else b
    meta = json.loads(a)
    if meta.get("type") == "ATTR":
        pay = json.loads(b_end) if b_end.strip() else {}
        if pay.get("key") == "Designator" and pay.get("value") == "R1" and pay.get("x") is not None:
            pay["x"] = round(pay["x"] + 20, 4); pay["y"] = round(pay["y"] + 5, 4)
            suffix = "|" if b.endswith("|") else ""
            raw_lines[i] = a + "||" + json.dumps(pay, ensure_ascii=False) + suffix
            changed += 1
assert changed == 1
rp_ep.write_bytes("\n".join(raw_lines).encode("utf-8"))
st_before_g = proj_state(rp_proj)
r1_before = st_before_g["tpos"]["R1"]
layout_toml_before = (rp_sdir / "design.layout.toml").exists()
g_after = run_ref_gen(["gen", str(rp_toml), "--out", str(rp_proj), "--no-pour"], rp_sdir)
st_after_g = proj_state(rp_proj)

# on-disk sch_replay_sim_v4 state
s4 = WORK / "c2/sch_replay_sim_v4"
ltoml4 = (s4 / "design.layout.toml").read_text(encoding="utf-8") if (s4 / "design.layout.toml").exists() else ""
bak1 = s4 / "design.layout.toml.bak1"
bak1_txt = bak1.read_text(encoding="utf-8") if bak1.exists() else None
def first_parts_block(t):
    m = re.search(r"(?m)^\[\[parts\]\]", t)
    if not m: return None
    rest = t[m.start():]
    lines = rest.splitlines()[:12]
    return lines
t4toml = (s4 / "design.toml").read_text(encoding="utf-8")
import tomllib
r1_val_in_t4 = [p.get("value") for p in tomllib.loads(t4toml)["parts"] if p.get("ref") == "R1"]
st_s4_now = proj_state(s4 / "proj")

c2_fresh["cl09Replay"] = {
    "plainGenAfterExternalEdit": {
        "changedRows": changed, "layoutTomlExistedInFreshDir": layout_toml_before,
        "r1DesBefore": r1_before, "r1DesAfter": st_after_g["tpos"].get("R1"),
        "stdoutKeyLines": g_after["keyStdout"], "genRc": g_after["rc"],
    },
    "ondiskSchReplaySimV4": {
        "layoutTomlSections": re.findall(r"(?m)^\[.*\]", ltoml4),
        "layoutTomlHasSchSection": bool(re.search(r"(?m)^\[sch", ltoml4)),
        "layoutTomlFirstPartsLines": first_parts_block(ltoml4),
        "bak1Exists": bak1.exists(),
        "bak1Sections": re.findall(r"(?m)^\[.*\]", bak1_txt) if bak1_txt is not None else None,
        "bak1EqualsLayoutToml": (bak1_txt == ltoml4) if bak1_txt is not None else None,
        "r1ValueInCurrentDesignToml": r1_val_in_t4,
        "r1CurrentPos": st_s4_now["pos"].get("R1"),
        "r1CurrentDesAnchor": st_s4_now["tpos"].get("R1"),
        "filesInSdir": sorted(p.name for p in s4.iterdir()),
    },
}

# clean _state non-serializable out of c2_fresh base entries
for k in list(c2_fresh.keys()):
    if isinstance(c2_fresh[k], dict) and "_state" in c2_fresh[k]:
        del c2_fresh[k]["_state"]

# CL10 counts from two JSONs + raw workorder/changeplan files
b1 = json.loads((MET / "c2_boardwise_offline_move_probes.json").read_text(encoding="utf-8"))
b2 = c2s["boardwiseMoveScan"]
reached1 = [x for x in b1 if x.get("editPlanRc") is not None]
reached2 = [x for x in b2 if x.get("epRc") is not None]
all_reached = [("b1", x["case"], x["target"], x["dx"], x["dy"], x.get("editPlanRc")) for x in reached1] + \
              [("b2", x["case"], x["target"], x["dx"], x["dy"], x.get("epRc")) for x in reached2]
non5 = [x for x in all_reached if x[5] != 5]
non_grid = [x for x in b1 if x.get("moveProposeRc") != 0 or x.get("dx", 0) % 5 != 0 or x.get("dy", 0) % 5 != 0]
wo_c2_bw = sorted(p.name for p in (WORK / "c2_bw").glob("*")) if (WORK / "c2_bw").exists() else []
wo_scan = sorted(p.name for p in (WORK / "c2_bw_scan_v4").glob("*")) if (WORK / "c2_bw_scan_v4").exists() else []
chplan_p = WORK / "c2_bw/flyback_C11_-20_0.changeplan.json"
chplan_info = None
if chplan_p.exists():
    cj = json.loads(chplan_p.read_text(encoding="utf-8"))
    chplan_info = {"exists": True, "size": chplan_p.stat().st_size, "keys": list(cj.keys()) if isinstance(cj, dict) else type(cj).__name__,
                   "woMtime": (WORK / "c2_bw/flyback_C11_-20_0.wo.json").stat().st_mtime, "chMtime": chplan_p.stat().st_mtime,
                   "titleOrKind": cj.get("kind") or cj.get("schema") or cj.get("command")}
# non-grid propose stderr tail
ng = next((x for x in b1 if x.get("dx") == 13), None)
cl10 = {
    "b1Total": len(b1), "b1ReachedEditPlan": len(reached1), "b1EpRcCounts": dict(Counter(str(x.get("editPlanRc")) for x in b1)),
    "b2Total": len(b2), "b2ReachedEditPlan": len(reached2), "b2EpRcCounts": dict(Counter(str(x.get("epRc")) for x in b2)),
    "totalReached": len(all_reached), "totalExit5": sum(1 for x in all_reached if x[5] == 5), "non5ExitAmongReached": non5,
    "distinctTuplesReached": len({(x[1], x[2], x[3], x[4]) for x in all_reached}),
    "casesCoveredBy16": sorted({x[1] for x in all_reached}),
    "nonGridItem": {"dx": ng.get("dx") if ng else None, "mpRc": ng.get("moveProposeRc") if ng else None,
                    "hasEditPlanRcKey": ("editPlanRc" in ng) if ng else None, "editPlanRcVal": ng.get("editPlanRc") if ng else None,
                    "mpStderrTail": ng.get("moveProposeStderrTail") if ng else None},
    "c2bwFiles": wo_c2_bw, "scanV4Files": wo_scan, "scanV4WoCount": sum(1 for f in wo_scan if f.endswith(".wo.json")),
    "flybackC11ChangeplanInfo": chplan_info,
    "nonGridWoFileExists": (WORK / "c2_bw/ldo_R1_13_0.wo.json").exists(),
}

# CL08 non-schematic-only value change on-disk verification vs fresh baseline
c2_val_ondisk = []
for case, tref in (("ldo", "R1"), ("flyback", "R3")):
    st0_base = proj_state(GEN_ROOT / f"base_{case}/proj")
    st_out = proj_state(WORK / f"c2/ref_value_{case}/out")
    moved_uninv = [r for r in st0_base["pos"] if r != tref and st0_base["pos"][r] != st_out["pos"].get(r)]
    inv_text = [r for r in st0_base["tpos"] if r != tref and st0_base["tpos"][r] != st_out["tpos"].get(r)]
    p = st_out["parsedObj"]
    ev = eval_against_source(p, compute_graphs(p), circs[case])
    c2_val_ondisk.append({"case": case, "uninvolvedPartsMoved": len(moved_uninv), "uninvolvedTextChanged": len(inv_text),
                          "segUnchanged": multiset_unchanged(st0_base["segsD"], st_out["segsD"]), "segTotal": sum(st0_base["segsD"].values()),
                          "pcbByteIdenticalToFreshBase": st_out["pcbSha"] == st0_base["pcbSha"], "exactE": ev["exactElectricalNetCount"], "expNets": ev["expectedNetCount"]})

# CL11 serve details + raw logs
srv_obj = c2r.get("C2_ref_serve_caption_and_layout_replay")
serve_logs = {}
for f in sorted((WORK / "logs").glob("*serve*")):
    raw = f.read_bytes()
    try: txt = raw.decode("utf-8")
    except UnicodeDecodeError:
        try: txt = raw.decode("gbk")
        except Exception: txt = raw.decode("utf-8", errors="replace")
    serve_logs[f.name] = {"size": len(raw), "textReprFirst400": repr(txt[:400]), "hasAccessDeniedOs5": ("os error 5" in txt and ("拒绝访问" in txt or "denied" in txt.lower()))}

# pin audit negative control in bwa and cliBareCand1PinAudit
bwa_nc = {"pinAuditNegativeControl": bwa.get("pinAuditNegativeControl"), "cliBareCand1PinAudit": bwa.get("cliBareCand1PinAudit")}

out_bw = {
    "cl06": lp_results, "runnerPinAuditSnippets": runner_snippets,
    "bwaNcAndCli": bwa_nc,
    "c2Fresh": c2_fresh, "c2ValOnDisk": c2_val_ondisk,
    "cl10": cl10, "cl11ServeObj": srv_obj, "cl11ServeLogs": serve_logs,
    "genCallsCount": len(gen_calls), "genCallsAllRc0": all(g["rc"] == 0 for g in gen_calls),
}
(OUT / "results_bw_c2.json").write_text(json.dumps(out_bw, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

print("BW_SCRIPT_OK genCalls=", len(gen_calls), "allRc0=", all(g["rc"] == 0 for g in gen_calls),
      "cl10Reached=", cl10["totalReached"], "cl10Exit5=", cl10["totalExit5"])
