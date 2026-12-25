"""Independent .esch2 parser & graph DSU for critic-b (does NOT import ref_measure)."""
import json, math, collections
from pathlib import Path

TOL = 1e-3

def rot_xy(px, py, deg):
    d = round(deg) % 360
    if d == 0: return px, py
    if d == 90: return -py, px
    if d == 180: return -px, -py
    if d == 270: return py, -px
    a = math.radians(deg)
    return px * math.cos(a) - py * math.sin(a), px * math.sin(a) + py * math.cos(a)

def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])

def pt_seg_dist(pt, s):
    x, y = pt; x1, y1, x2, y2 = s
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 <= 1e-18:
        return math.hypot(x - x1, y - y1)
    t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / l2))
    return math.hypot(x - (x1 + t * dx), y - (y1 + t * dy))

def on_seg(pt, s, tol=TOL):
    return (min(s[0], s[2]) - tol <= pt[0] <= max(s[0], s[2]) + tol
            and min(s[1], s[3]) - tol <= pt[1] <= max(s[1], s[3]) + tol
            and pt_seg_dist(pt, s) <= tol)

def seg_touch(s1, s2, tol=TOL):
    # endpoints on other segment (covers shared endpoints, T touches, collinear overlap with shared/overlapping ends)
    for p in ((s1[0], s1[1]), (s1[2], s1[3])):
        if on_seg(p, s2, tol): return True
    for p in ((s2[0], s2[1]), (s2[2], s2[3])):
        if on_seg(p, s1, tol): return True
    # pure collinear partial overlap where neither endpoint inside other is impossible for 1D intervals
    # EXCEPT interval overlap always contains at least one endpoint of one inside the other -> covered above.
    return False

def strict_cross(s1, s2, tol=1e-6):
    x1, y1, x2, y2 = s1; x3, y3, x4, y4 = s2
    den = (x2 - x1) * (y4 - y3) - (y2 - y1) * (x4 - x3)
    if abs(den) < tol: return None
    t = ((x3 - x1) * (y4 - y3) - (y3 - y1) * (x4 - x3)) / den
    u = ((x3 - x1) * (y2 - y1) - (y3 - y1) * (x2 - x1)) / den
    if tol < t < 1 - tol and tol < u < 1 - tol:
        return (round(x1 + t * (x2 - x1), 4), round(y1 + t * (y2 - y1), 4))
    return None

class DSU:
    def __init__(self):
        self.p = {}
    def find(self, x):
        p = self.p
        if x not in p:
            p[x] = x
            return x
        while p[x] != x:
            p[x] = p[p[x]]
            x = p[x]
        return x
    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra

def read_docs(esch_path):
    docs, cur = [], None
    txt = Path(esch_path).read_text(encoding="utf-8")
    for line in txt.split("\n"):
        line = line.rstrip("\r")
        if not line or "||" not in line:
            continue
        a, b = line.split("||", 1)
        if b.endswith("|"): b = b[:-1]
        m = json.loads(a)
        pay = json.loads(b) if b.strip() else {}
        if m.get("type") == "DOCHEAD":
            cur = {"uuid": pay.get("uuid"), "docType": pay.get("docType"), "recs": []}
            docs.append(cur)
        elif cur is not None:
            cur["recs"].append((m, pay))
    return docs

def load_sym_pins(sym_recs):
    attrs = collections.defaultdict(dict)
    for m, pay in sym_recs:
        if m.get("type") == "ATTR" and pay.get("parentId"):
            attrs[pay["parentId"]][pay.get("key")] = pay
    pins = []
    bbox = None
    for m, pay in sym_recs:
        t = m.get("type")
        if t == "PART" and pay.get("BBOX"):
            bbox = pay.get("BBOX")
        elif t == "PIN":
            a = attrs.get(m.get("id"), {})
            npay = a.get("Pin Number") or {}
            pins.append({
                "num": str(npay.get("value")) if npay.get("value") is not None else None,
                "x": float(pay.get("x") or 0), "y": float(pay.get("y") or 0),
                "rot": pay.get("rotation") or 0, "len": pay.get("length") or 0,
            })
    return pins, bbox

def parse_esch2(esch_paths, circuit):
    """Independent parser in canvas coords (x_stored, -y_stored).
    Returns dict with pins, segments, flags, labels, dsu_e, dsu_p, groups, etc.
    """
    by_uuid, pages = {}, []
    type_counts = collections.Counter()
    for p in esch_paths:
        for d in read_docs(p):
            if d["uuid"]: by_uuid.setdefault(d["uuid"], d)
            if d["docType"] == "SCH_PAGE":
                pages.append((str(p), d))
    sym_cache = {}
    def sym_of(suuid):
        if suuid not in sym_cache:
            d = by_uuid.get(suuid)
            sym_cache[suuid] = load_sym_pins(d["recs"]) if d else ([], None)
        return sym_cache[suuid]

    pins = {}          # pin_str -> {tip:(x,y), out:(ox,oy), page, ref, num}
    segs = []          # {idx, s:(x1,y1,x2,y2), wid, lid, page, raw}
    flags = []         # {id, net, anchor, page, symPinPositions, attrNameVis}
    labels = []        # visible NET attrs: {net, wid, pt, rot, page, attrId}
    frame_boxes = []
    sheet_boxes = []
    all_net_attrs = []

    for page_idx, (fpath, doc) in enumerate(pages):
        recs = doc["recs"]
        for m, _ in recs:
            type_counts[m.get("type")] += 1
        attrs = collections.defaultdict(dict)
        for m, pay in recs:
            if m.get("type") == "ATTR" and pay.get("parentId"):
                attrs[pay["parentId"]][pay.get("key")] = pay
        page_segs = []
        for m, pay in recs:
            if m.get("type") == "LINE" and None not in (pay.get("startX"), pay.get("startY"), pay.get("endX"), pay.get("endY")):
                sx, sy, ex, ey = float(pay["startX"]), float(pay["startY"]), float(pay["endX"]), float(pay["endY"])
                rec = {"idx": len(segs), "s": (sx, -sy, ex, -ey), "raw": (sx, sy, ex, ey),
                       "wid": pay.get("lineGroup"), "lid": m.get("id"), "page": page_idx}
                segs.append(rec)
                page_segs.append(rec)
        for m, pay in recs:
            if m.get("type") == "ATTR" and pay.get("key") == "NET":
                all_net_attrs.append({"net": pay.get("value"), "rot": pay.get("rotation") or 0,
                                      "vis": pay.get("valueVisible") is True and pay.get("x") is not None and pay.get("y") is not None and pay.get("value") not in (None, ""),
                                      "x": pay.get("x"), "y": pay.get("y"), "parentId": pay.get("parentId"), "page": page_idx})
            if m.get("type") == "RECT":
                vals = [pay.get(k) for k in ("dotX1", "dotY1", "dotX2", "dotY2")]
                if None not in vals:
                    x1, y1, x2, y2 = vals
                    frame_boxes.append((min(x1, x2), min(-y1, -y2), max(x1, x2), max(-y1, -y2)))

        for m, pay in recs:
            if m.get("type") != "COMPONENT":
                continue
            cid = m.get("id")
            aa = attrs.get(cid, {})
            dev_raw = (pay.get("attrs") or {}).get("DeviceName")
            devname = ""
            if isinstance(dev_raw, str) and dev_raw:
                try: devname = json.loads(dev_raw).get("name", "")
                except Exception: devname = dev_raw
            is_frame = devname.startswith("Drawing-Symbol") or ("Width" in aa and "Height" in aa)
            if is_frame:
                for k in ("Width", "Height"):
                    if k in aa:
                        pass
                w = (aa.get("Width") or {}).get("value")
                h = (aa.get("Height") or {}).get("value")
                try:
                    if w is not None and h is not None:
                        sheet_boxes.append((0.0, 0.0, float(w), float(h)))
                except Exception:
                    pass
                continue
            cx, cy_s = float(pay.get("x") or 0), float(pay.get("y") or 0)
            rot = pay.get("rotation") or 0
            mir = bool(pay.get("isMirror"))
            gnn = (aa.get("Global Net Name") or {}).get("value")
            if gnn:
                # flag pin positions in symbol (independent check of flag anchor)
                suuid = (aa.get("Symbol") or {}).get("value")
                sp, _ = sym_of(suuid)
                spos = []
                for pin in sp:
                    ddx, ddy = rot_xy(pin["x"], pin["y"], rot)
                    if mir: ddx = -ddx
                    spos.append((cx + ddx, -(cy_s + ddy)))
                na = aa.get("Name") or {}
                flags.append({"id": cid, "net": str(gnn), "anchor": (cx, -cy_s), "symPins": spos, "page": page_idx,
                              "nameVis": na.get("valueVisible") is True and na.get("x") is not None})
                continue
            da = aa.get("Designator") or {}
            ref = str(da.get("value") or "")
            suuid = (aa.get("Symbol") or {}).get("value")
            sp, _ = sym_of(suuid)
            for pin in sp:
                px, py = pin["x"], pin["y"]
                ddx, ddy = rot_xy(px, py, rot)
                if mir: ddx = -ddx
                ax, ay = cx + ddx, -(cy_s + ddy)
                th = math.radians(pin["rot"] or 0)
                # outward in stored coords (-cos(th), sin(th)) -> rotate comp -> mirror x -> canvas negate y
                ux_s, uy_s = -round(math.cos(th), 9), round(math.sin(th), 9)
                vx_s, vy_s = rot_xy(ux_s, uy_s, rot)
                if mir: vx_s = -vx_s
                ox, oy = vx_s, -vy_s
                nrm = math.hypot(ox, oy) or 1.0
                ox, oy = ox / nrm, oy / nrm
                key = f"{ref}.{pin['num']}"
                if key not in pins:  # first instance if duplicated ref
                    pins[key] = {"tip": (ax, ay), "out": (ox, oy), "page": page_idx, "ref": ref,
                                 "num": str(pin["num"]), "center": (cx, -cy_s), "rot": rot, "mir": mir}

    # labels visible
    for na in all_net_attrs:
        if na["vis"]:
            labels.append({"net": str(na["net"]), "wid": na["parentId"],
                           "pt": (float(na["x"]), -float(na["y"])), "rot": na["rot"], "page": na["page"]})

    return {
        "pages": pages, "pins": pins, "segs": segs, "flags": flags, "labels": labels,
        "all_net_attrs": all_net_attrs, "type_counts": dict(type_counts), "sheet_boxes": sheet_boxes,
        "frame_boxes": frame_boxes,
    }

def compute_graphs(parsed, drop_wid=None, drop_page=None, drop_lid=None, flag_mode='both'):
    segs = [s for s in parsed["segs"] if not (drop_wid is not None and s["wid"] == drop_wid and (drop_page is None or s["page"] == drop_page)) and s["lid"] != drop_lid]
    pins = parsed["pins"]
    flags = parsed["flags"]
    labels = parsed["labels"]
    dsu_p, dsu_e = DSU(), DSU()

    # union segments pairwise per page (pages small: <=~200 segs -> fast enough with bbox prefilter)
    by_pg = collections.defaultdict(list)
    for s in segs:
        by_pg[s["page"]].append(s)
    for pg, slist in by_pg.items():
        n = len(slist)
        for i in range(n):
            a = slist[i]; x1, y1, x2, y2 = a["s"]
            ax0, ax1 = min(x1, x2), max(x1, x2); ay0, ay1 = min(y1, y2), max(y1, y2)
            for j in range(i + 1, n):
                b = slist[j]; u1, v1, u2, v2 = b["s"]
                if max(u1, u2) < ax0 - TOL or min(u1, u2) > ax1 + TOL or max(v1, v2) < ay0 - TOL or min(v1, v2) > ay1 + TOL:
                    continue
                if seg_touch(a["s"], b["s"], TOL):
                    dsu_p.union(("s", a["idx"]), ("s", b["idx"]))
                    dsu_e.union(("s", a["idx"]), ("s", b["idx"]))

    seg_by_id = {s["idx"]: s for s in segs}
    # pin -> segments containing tip (only active segs)
    pin_touch_segs = {}
    for pk, pi in pins.items():
        tip = pi["tip"]
        touching = [s["idx"] for s in segs if s["page"] == pi["page"] and on_seg(tip, s["s"], TOL)]
        pin_touch_segs[pk] = touching
        for sid in touching:
            dsu_p.union(("pin", pk), ("s", sid))
            dsu_e.union(("pin", pk), ("s", sid))
        # unconnected pin still gets its own node
        dsu_p.find(("pin", pk)); dsu_e.find(("pin", pk))

    # flags: attach flag node to segments touching anchor or flag symbol pin position
    flag_anchor_hits = 0
    flag_pin_hits = 0
    pin_flag_direct_links = 0
    for f in flags:
        fid = ("flag", f["id"])
        a_hits = [s["idx"] for s in segs if s["page"] == f["page"] and on_seg(f["anchor"], s["s"], TOL)]
        p_hits = set()
        for sp in f["symPins"]:
            for s in segs:
                if s["page"] == f["page"] and on_seg(sp, s["s"], TOL):
                    p_hits.add(s["idx"])
        if a_hits: flag_anchor_hits += 1
        if p_hits: flag_pin_hits += 1
        f["physSegHits"] = len(a_hits)
        f["pinSegHits"] = len(p_hits)
        # flags NEVER enter pure-copper dsu_p (no bridge through flag body); dsu_p already has segment-pin unions
        dsu_e.find(fid)
        chosen_hits = a_hits if flag_mode == "anchor" else (list(p_hits) if flag_mode == "pin" else sorted(set(a_hits) | p_hits))
        for sid in chosen_hits:
            dsu_e.union(fid, ("s", sid))
        dsu_e.union(("netname", f["net"]), fid)
        for pk, pi in pins.items():
            if pi["page"] == f["page"] and dist(pi["tip"], f["anchor"]) <= TOL:
                dsu_e.union(fid, ("pin", pk))
                dsu_p.union(fid, ("pin", pk))
                pin_flag_direct_links += 1

    # labels: attach to nearest segment of matching wid/lineGroup (check anchor distance)
    label_max_dist = 0.0
    label_unmatched = []
    for lb in labels:
        cand = [s for s in segs if s["wid"] == lb["wid"] and s["page"] == lb["page"]]
        if not cand:
            # maybe parentId is WIRE id or lineGroup mismatch: search all page segments nearest
            cand_pg = [s for s in segs if s["page"] == lb["page"]]
            if cand_pg:
                best = min(cand_pg, key=lambda s: pt_seg_dist(lb["pt"], s["s"]))
                label_unmatched.append({"net": lb["net"], "wid": lb["wid"], "fallbackDist": round(pt_seg_dist(lb["pt"], best["s"]), 3)})
                dsu_e.union(("netname", lb["net"]), ("s", best["idx"]))
            continue
        best = min(cand, key=lambda s: pt_seg_dist(lb["pt"], s["s"]))
        d = pt_seg_dist(lb["pt"], best["s"])
        label_max_dist = max(label_max_dist, d)
        dsu_e.union(("netname", lb["net"]), ("s", best["idx"]))
        # also verify anchor touches best segment

    # groups over pins
    def groups_of(dsu):
        g = collections.defaultdict(set)
        for pk in pins:
            g[dsu.find(("pin", pk))].add(pk)
        return list(g.values())
    eg = groups_of(dsu_e)
    pg = groups_of(dsu_p)
    return {
        "dsu_p": dsu_p, "dsu_e": dsu_e, "elec_groups": eg, "phys_groups": pg,
        "pin_touch_segs": pin_touch_segs, "flag_anchor_hits": flag_anchor_hits,
        "flag_pin_hits": flag_pin_hits, "flag_total": len(flags),
        "label_max_dist": round(label_max_dist, 4), "label_unmatched": label_unmatched,
        "pin_flag_direct_links": pin_flag_direct_links,
    }

def eval_against_source(parsed, g, circuit):
    pins = parsed["pins"]
    exp_nets = {n["id"]: set(n["members"]) for n in circuit["nets"]}
    pin_to_nets = collections.defaultdict(set)
    for nid, ms in exp_nets.items():
        for m in ms: pin_to_nets[m].add(nid)
    exp_pins = set(pin_to_nets)
    all_pins = set(pins)
    unmentioned = all_pins - exp_pins
    pin_eroot = {pk: g["dsu_e"].find(("pin", pk)) for pk in pins}
    pin_proot = {pk: g["dsu_p"].find(("pin", pk)) for pk in pins}
    eg_map = collections.defaultdict(set)
    for pk in pins: eg_map[pin_eroot[pk]].add(pk)
    pg_map = collections.defaultdict(set)
    for pk in pins: pg_map[pin_proot[pk]].add(pk)

    per_net = {}
    exact_e = 0
    exact_c = 0
    exact_c_wired = 0
    for nid, ms in exp_nets.items():
        present = {p for p in ms if p in all_pins}
        eroots = {pin_eroot[p] for p in present}
        proots = {pin_proot[p] for p in present}
        actual_e = set().union(*(eg_map[r] for r in eroots)) if eroots else set()
        ex_e = bool(ms) and not (ms - present) and len(eroots) == 1 and actual_e == present
        if ex_e: exact_e += 1
        ex_c = bool(ms) and not (ms - present) and len(proots) == 1 and (pg_map[pin_proot[next(iter(present))]] == present if present else False)
        if ex_c: exact_c += 1
        any_wire = any(len(g["pin_touch_segs"].get(p, [])) > 0 for p in present)
        if ex_c and any_wire: exact_c_wired += 1
        per_net[nid] = {"exactE": ex_e, "exactC": ex_c, "anyWire": any_wire, "count": len(ms),
                        "missingE": sorted(present - actual_e), "extraE": sorted(actual_e - present),
                        "cGroupPins": sorted(pg_map[pin_proot[next(iter(present))]]) if present else []}
    short_pairs = []
    nids = sorted(exp_nets)
    for i in range(len(nids)):
        for j in range(i + 1, len(nids)):
            r1 = {pin_eroot[p] for p in exp_nets[nids[i]] if p in pin_eroot}
            r2 = {pin_eroot[p] for p in exp_nets[nids[j]] if p in pin_eroot}
            if r1 & r2:
                short_pairs.append([nids[i], nids[j]])
    un_tied_m = sum(1 for u in unmentioned if any(p in exp_pins for p in eg_map[pin_eroot[u]]))
    un_tied_u_pins = sum(1 for u in unmentioned if sum(1 for p in eg_map[pin_eroot[u]] if p in unmentioned) > 1)
    un_with_wire = sum(1 for u in unmentioned if len(g["pin_touch_segs"].get(u, [])) > 0)
    # partition exact on expected pins: set of frozensets of groups containing expected pins
    act_parts = {frozenset(eg_map[pin_eroot[p]] & exp_pins) for p in exp_pins}
    exp_parts = {frozenset(ms & all_pins) for ms in exp_nets.values() if ms & all_pins}
    part_exact_simple = (act_parts == exp_parts and len(exp_parts) == len(exp_nets) and not any(len(v)>1 for k,v in pin_to_nets.items()))
    return {
        "expectedNetCount": len(exp_nets), "expectedPinCount": len(exp_pins),
        "allLibPinCount": len(all_pins), "unmentionedPinCount": len(unmentioned),
        "exactElectricalNetCount": exact_e, "exactCopperOnlyNetCount": exact_c, "exactCopperWiredNetCount": exact_c_wired,
        "partitionExactGlobal": bool(part_exact_simple and exact_e == len(exp_nets)),
        "shortedNetPairsCount": len(short_pairs), "shortedPairsSample": short_pairs[:5],
        "unmentionedTiedToMentioned": un_tied_m, "unmentionedInSharedUnmentionedGroupCount": un_tied_u_pins,
        "unmentionedWithPhysicalWireTouch": un_with_wire,
        "unmentionedList": sorted(unmentioned)[:60],
        "perNet": per_net,
    }
