"""Independent geometric & netlist measurement for reference .esch2 pages (bing / ref-calib-1226).

Only reads .esch2 / source circuit JSON; writes metrics JSON to --out if given.
Coordinate convention:
  .esch2 stores page y negative upward (page y in [-Height, 0], origin bottom-left).
  Symbol symbolDoc offsets use the same stored y convention as extract.py:
    dx, dy = rot_xy(px, py, comp.rotation); ax_s = cx + dx; ay_s = cy + dy.
  We convert to canvas y-up once at the parser boundary: canvas = (x_stored, -y_stored).
  This matches boardwise.core.pageframe (Box = (x0, y0, x1, y1) canvas y-up) and
  boardwise.core.textmetrics.advance(text, font_px=...).

Connectivity:
  Physical copper graph: LINE segments unioned on shared endpoints (within 0.01),
  endpoint-on-segment T touches, or collinear overlap; pure interior-interior X crossings
  of different wires are NOT merged. Pin tips union with a segment if lying on it, or with
  a flag anchor if coincident. Flag anchors are COMPONENT.(x, -y) verified against LINE ends.
  Electrical partition: physical clusters further unioned if they touch flags of the same
  Global Net Name or carry a visible net label (ATTR key="NET" with valueVisible=True and
  non-null x/y and non-empty value). Hidden NET attrs (valueVisible=False / x=None) are NEVER
  used for label merging; they are only cross-checked in diagnostics.
Text boxes (clearly labelled estimated):
  width = textmetrics.advance(text, font_px=fs); height = 0.9*fs; fs = attr.fontSize if
  positive number else 10.0; align from attr.align (fallback LEFT_BOTTOM).
"""
from __future__ import annotations
import json, math, sys, collections
from pathlib import Path

REPO_SRC = Path("E:/boardwise/src")
if str(REPO_SRC) not in sys.path:
    sys.path.insert(0, str(REPO_SRC))
from boardwise.core import pageframe, textmetrics  # noqa: E402

TOL = 0.01

def rot_xy(px, py, deg):
    deg %= 360
    if deg == 0: return px, py
    if deg == 90: return -py, px
    if deg == 180: return -px, -py
    if deg == 270: return py, -px
    a = math.radians(deg)
    return px * math.cos(a) - py * math.sin(a), px * math.sin(a) + py * math.cos(a)

def dist(a, b): return math.hypot(a[0] - b[0], a[1] - b[1])

def point_seg_dist(pt, seg):
    x, y = pt; x1, y1, x2, y2 = seg
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 <= 1e-12: return math.hypot(x - x1, y - y1)
    t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / l2))
    return math.hypot(x - (x1 + t * dx), y - (y1 + t * dy))

def point_on_seg(pt, seg, tol=TOL):
    if pt[0] < min(seg[0], seg[2]) - tol or pt[0] > max(seg[0], seg[2]) + tol: return False
    if pt[1] < min(seg[1], seg[3]) - tol or pt[1] > max(seg[1], seg[3]) + tol: return False
    return point_seg_dist(pt, seg) <= tol

def collinear_overlap(s1, s2, tol=TOL):
    # both must be parallel
    dx1, dy1 = s1[2] - s1[0], s1[3] - s1[1]
    dx2, dy2 = s2[2] - s2[0], s2[3] - s2[1]
    l1 = math.hypot(dx1, dy1); l2 = math.hypot(dx2, dy2)
    if l1 < tol or l2 < tol: return False
    if abs(dx1 * dy2 - dy1 * dx2) / (l1 * l2) > 1e-4: return False
    # distance of s2 start to s1 line
    if point_seg_dist((s2[0], s2[1]), s1) > tol and not (
        min(s1[0], s1[2]) - tol <= s2[0] <= max(s1[0], s1[2]) + tol and
        min(s1[1], s1[3]) - tol <= s2[1] <= max(s1[1], s1[3]) + tol and
        point_seg_dist((s2[0], s2[1]), s1) <= tol
    ):
        # use line distance directly
        dline = abs((s2[0] - s1[0]) * (-dy1 / l1) + (s2[1] - s1[1]) * (dx1 / l1))
        if dline > tol: return False
    ux, uy = dx1 / l1, dy1 / l1
    a0, a1 = 0.0, l1
    b0 = (s2[0] - s1[0]) * ux + (s2[1] - s1[1]) * uy
    b1 = (s2[2] - s1[0]) * ux + (s2[3] - s1[1]) * uy
    lo, hi = max(a0, min(b0, b1)), min(a1, max(b0, b1))
    return (hi - lo) > tol

def seg_pair_connects(s1, s2, tol=TOL):
    for p1 in ((s1[0], s1[1]), (s1[2], s1[3])):
        if point_on_seg(p1, s2, tol): return True
    for p2 in ((s2[0], s2[1]), (s2[2], s2[3])):
        if point_on_seg(p2, s1, tol): return True
    return collinear_overlap(s1, s2, tol)

def strict_cross(s1, s2, tol=1e-6):
    # proper interior-interior intersection (no endpoint touch, no collinear)
    x1, y1, x2, y2 = s1; x3, y3, x4, y4 = s2
    den = (x2 - x1) * (y4 - y3) - (y2 - y1) * (x4 - x3)
    if abs(den) < tol: return None
    t = ((x3 - x1) * (y4 - y3) - (y3 - y1) * (x4 - x3)) / den
    u = ((x3 - x1) * (y2 - y1) - (y3 - y1) * (x2 - x1)) / den
    if tol < t < 1 - tol and tol < u < 1 - tol:
        return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))
    return None

class DSU:
    def __init__(self): self.p = {}
    def find(self, x):
        p = self.p
        if x not in p: p[x] = x; return x
        while p[x] != x:
            p[x] = p[p[x]]; x = p[x]
        return x
    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb: self.p[rb] = ra

def iter_records(path):
    txt = Path(path).read_text(encoding="utf-8")
    for raw in txt.split("\n"):
        line = raw.rstrip("\r")
        if not line or "||" not in line: continue
        a, b = line.split("||", 1)
        b = b[:-1] if b.endswith("|") else b
        meta = json.loads(a)
        pay = json.loads(b) if b.strip() else {}
        yield meta, pay

def load_symbol(recs):
    attrs = collections.defaultdict(dict)
    for m, pay in recs:
        if m.get("type") == "ATTR":
            pid, k = pay.get("parentId"), pay.get("key")
            if pid and k: attrs[pid][k] = pay
    pins, bbox = [], None
    for m, pay in recs:
        t = m.get("type")
        if t == "PART": bbox = pay.get("BBOX")
        elif t == "PIN":
            a = attrs.get(m.get("id"), {})
            np_ = a.get("Pin Number") or {}
            nm = a.get("Pin Name") or {}
            pins.append({
                "x": pay.get("x"), "y": pay.get("y"), "len": pay.get("length"),
                "rot": pay.get("rotation") or 0,
                "num": str(np_.get("value")) if np_.get("value") is not None else None,
                "name": nm.get("value"),
                "numAt": (np_.get("x"), np_.get("y")),
                "nameAt": (nm.get("x"), nm.get("y")),
                "numFs": np_.get("fontSize"), "nameFs": nm.get("fontSize"),
                "numAlign": np_.get("align"), "nameAlign": nm.get("align"),
                "numRot": np_.get("rotation") or 0, "nameRot": nm.get("rotation") or 0,
            })
    return {"bbox": bbox, "pins": pins}

def make_text_box(text, x, y, fs, align, rot, kind, tag):
    if text is None or str(text) == "": return None
    text = str(text)
    fs = float(fs) if isinstance(fs, (int, float)) and fs > 0 else 10.0
    w = textmetrics.advance(text, font_px=fs)
    h = 0.9 * fs
    al = str(align or "LEFT_BOTTOM").upper()
    if al.startswith("RIGHT"): x0, x1 = x - w, x
    elif "CENTER" in al: x0, x1 = x - w / 2.0, x + w / 2.0
    else: x0, x1 = x, x + w
    if "MIDDLE" in al: y0, y1 = y - h / 2.0, y + h / 2.0
    elif "TOP" in al: y0, y1 = y - h, y
    else: y0, y1 = y, y + h
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    rdeg = rot % 360 if isinstance(rot, (int, float)) else 0
    if rdeg:
        cs, sn = math.cos(math.radians(rdeg)), math.sin(math.radians(rdeg))
        corners = [(x + (cx - x) * cs - (cy - y) * sn, y + (cx - x) * sn + (cy - y) * cs) for cx, cy in corners]
    xs, ys = [c[0] for c in corners], [c[1] for c in corners]
    return {"kind": kind, "tag": tag, "text": text, "x0": min(xs), "y0": min(ys), "x1": max(xs), "y1": max(ys), "fs": fs, "rot": (rdeg % 360)}

def box_overlap_area(a, b):
    return max(0.0, min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])) * max(0.0, min(a["y1"], b["y1"]) - max(a["y0"], b["y0"]))

def seg_intersects_box_interior(seg, box, margin=0.1):
    x0, y0, x1, y1 = box["x0"] + margin, box["y0"] + margin, box["x1"] - margin, box["y1"] - margin
    if x1 <= x0 or y1 <= y0: return False
    sx1, sy1, sx2, sy2 = seg
    # Liang-Barsky
    dx, dy = sx2 - sx1, sy2 - sy1
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, sx1 - x0), (dx, x1 - sx1), (-dy, sy1 - y0), (dy, y1 - sy1)):
        if abs(p) < 1e-12:
            if q < 0: return False
        else:
            t = q / p
            if p < 0: t0 = max(t0, t)
            else: t1 = min(t1, t)
            if t0 > t1: return False
    return t1 > t0

def rect_gap(a, b):
    dx = max(0.0, max(a[0] - b[2], b[0] - a[2]))
    dy = max(0.0, max(a[1] - b[3], b[1] - a[3]))
    return math.hypot(dx, dy)

def analyze_project(esch2_paths, source_circuit, drop_largest_wire=False):
    docs_by_uuid = {}
    page_docs = []
    for p in sorted(esch2_paths, key=str):
        docs, cur = [], None
        for m, pay in iter_records(p):
            if m.get("type") == "DOCHEAD":
                cur = {"uuid": pay.get("uuid"), "docType": pay.get("docType"), "recs": []}
                docs.append(cur)
            elif cur is not None:
                cur["recs"].append((m, pay))
        for d in docs:
            if d["uuid"]: docs_by_uuid.setdefault(d["uuid"], d)
            if d["docType"] == "SCH_PAGE":
                page_docs.append((str(p), d))
    sym_cache = {}
    def get_sym(suuid):
        if suuid not in sym_cache:
            sym_cache[suuid] = load_symbol(docs_by_uuid[suuid]["recs"]) if suuid in docs_by_uuid else {"bbox": None, "pins": []}
        return sym_cache[suuid]

    # Global DSU over segment nodes ("seg", globalIdx), pin nodes ("pin", (ref, num)), flag nodes ("flag", flagId)
    dsu = DSU()
    phys_dsu = DSU()
    all_segs = []   # dicts with id, pageIdx, wid, coords canvas, etc.
    active_all_segs = []
    all_pins = {}   # (ref, num) -> pin info
    all_flags = []
    all_textboxes = []
    pages_metrics = []
    label_records = []
    page_boxes = []
    title_blocks = []
    page_rects = []
    page_texts = []
    disjoint_wire_groups = 0
    total_wire_groups = 0

    for pidx, (fpath, doc) in enumerate(page_docs):
        recs = doc["recs"]
        attrs_by_parent = collections.defaultdict(dict)
        attrs_list_by_parent = collections.defaultdict(list)
        for m, pay in recs:
            if m.get("type") == "ATTR" and pay.get("parentId"):
                attrs_by_parent[pay["parentId"]][pay.get("key")] = pay
                attrs_list_by_parent[pay["parentId"]].append(pay)

        # frame / sheet attrs
        sheet_attrs = {}
        for m, pay in recs:
            if m.get("type") != "COMPONENT": continue
            cid = m["id"]
            aa = attrs_by_parent.get(cid, {})
            devname_raw = (pay.get("attrs") or {}).get("DeviceName")
            devname = ""
            if isinstance(devname_raw, str) and devname_raw:
                try: devname = json.loads(devname_raw).get("name", "")
                except Exception: devname = devname_raw
            if devname.startswith("Drawing-Symbol") or ("Width" in aa and "Height" in aa):
                for k, v in aa.items():
                    if v.get("value") is not None: sheet_attrs[k] = str(v.get("value"))

        pbox = pageframe.page_box_from_sheet_attrs(sheet_attrs) if sheet_attrs else None
        tb = pageframe.title_block_from_sheet_attrs(sheet_attrs) if sheet_attrs else None
        page_boxes.append(pbox)
        title_blocks.append(tb)

        # local segment list for this page
        page_segs = []
        wire_segs = collections.defaultdict(list)
        for m, pay in recs:
            if m.get("type") == "LINE":
                sx, sy = pay.get("startX"), pay.get("startY")
                ex, ey = pay.get("endX"), pay.get("endY")
                if None in (sx, sy, ex, ey): continue
                gid = ("seg", len(all_segs))
                rec_s = {"id": gid, "pageIdx": pidx, "wid": pay.get("lineGroup"),
                         "seg": (float(sx), -float(sy), float(ex), -float(ey))}
                all_segs.append(rec_s)
                page_segs.append(rec_s)
                wire_segs[pay.get("lineGroup")].append(rec_s)

        # drop largest copper tree if negative control
        active_page_segs = page_segs
        if drop_largest_wire and wire_segs:
            biggest_wid = max(wire_segs, key=lambda w: sum(math.hypot(r["seg"][2]-r["seg"][0], r["seg"][3]-r["seg"][1]) for r in wire_segs[w]))
            drop_ids = {r["id"] for r in wire_segs[biggest_wid]}
            active_page_segs = [s for s in page_segs if s["id"] not in drop_ids]

        # spatial index of active segments by cell size 20
        cell_index = collections.defaultdict(list)
        for s in active_page_segs:
            x1, y1, x2, y2 = s["seg"]
            for gx in range(math.floor((min(x1, x2) - 1) / 20), math.floor((max(x1, x2) + 1) / 20) + 1):
                for gy in range(math.floor((min(y1, y2) - 1) / 20), math.floor((max(y1, y2) + 1) / 20) + 1):
                    cell_index[(gx, gy)].append(s)

        def nearby_segs(pt):
            gx, gy = math.floor(pt[0] / 20), math.floor(pt[1] / 20)
            out, seen = [], set()
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for s in cell_index.get((gx + dx, gy + dy), []):
                        if s["id"] not in seen:
                            seen.add(s["id"]); out.append(s)
            return out

        # union segments touching each other
        seen_pairs = set()
        for s in active_page_segs:
            x1, y1, x2, y2 = s["seg"]
            cand = {}
            for gx in range(math.floor((min(x1, x2) - 2) / 20), math.floor((max(x1, x2) + 2) / 20) + 1):
                for gy in range(math.floor((min(y1, y2) - 2) / 20), math.floor((max(y1, y2) + 2) / 20) + 1):
                    for t in cell_index.get((gx, gy), []):
                        if t["id"] != s["id"]: cand[t["id"]] = t
            for t in cand.values():
                key = tuple(sorted([s["id"][1], t["id"][1]]))
                if key in seen_pairs: continue
                seen_pairs.add(key)
                if seg_pair_connects(s["seg"], t["seg"]):
                    dsu.union(s["id"], t["id"])
                    phys_dsu.union(s["id"], t["id"])

        active_all_segs.extend(active_page_segs)
        # components: frame / flag / part
        page_parts = []
        page_flags = []
        hidden_des = 0
        hidden_val = 0
        des_val_same_row = 0
        parts_with_both_vis = 0
        des_val_texts = []
        for m, pay in recs:
            if m.get("type") != "COMPONENT": continue
            cid = m["id"]
            aa = attrs_by_parent.get(cid, {})
            attrs_all = attrs_list_by_parent.get(cid, [])
            devname_raw = (pay.get("attrs") or {}).get("DeviceName")
            devname = ""
            if isinstance(devname_raw, str) and devname_raw:
                try: devname = json.loads(devname_raw).get("name", "")
                except Exception: devname = devname_raw
            is_frame = devname.startswith("Drawing-Symbol") or ("Width" in aa and "Height" in aa)
            if is_frame: continue
            cx, cy_s = float(pay.get("x") or 0), float(pay.get("y") or 0)
            rot = pay.get("rotation") or 0
            mir = bool(pay.get("isMirror"))
            gnn = (aa.get("Global Net Name") or {}).get("value")
            if gnn:
                fid = ("flag", cid)
                frec = {"id": fid, "pageIdx": pidx, "net": str(gnn), "x": cx, "y": -cy_s, "rot": rot, "anchor": (cx, -cy_s)}
                all_flags.append(frec)
                page_flags.append(frec)
                for s in nearby_segs((cx, -cy_s)):
                    if point_on_seg((cx, -cy_s), s["seg"]):
                        dsu.union(fid, s["id"]); phys_dsu.union(fid, s["id"])
                fn_ = aa.get("Name") or {}
                ftxt = fn_.get("value") if fn_.get("value") not in (None, "") else str(gnn)
                if fn_.get("valueVisible") is True and fn_.get("x") is not None and fn_.get("y") is not None:
                    tb_ = make_text_box(ftxt, float(fn_["x"]), -float(fn_["y"]), fn_.get("fontSize"), fn_.get("align"), fn_.get("rotation") or 0, "flagText", f"flag:{gnn}")
                    if tb_: all_textboxes.append(tb_)
                continue
            # business part
            da = aa.get("Designator") or {}
            ref = str(da.get("value") or "")
            des_vis = (da.get("valueVisible") is not False and da.get("x") is not None and bool(da.get("value")))
            if not des_vis: hidden_des += 1
            na = aa.get("Name") or {}
            val_text = na.get("value") if na.get("value") not in (None, "") else devname
            val_vis = (na.get("valueVisible") is not False and na.get("x") is not None)
            if not val_vis: hidden_val += 1
            if des_vis and val_vis:
                parts_with_both_vis += 1
                if abs(-float(da["y"]) - (-float(na["y"]))) < 2.0: des_val_same_row += 1

            suuid = (aa.get("Symbol") or {}).get("value")
            sym = get_sym(suuid)
            bbox_c = None
            if sym["bbox"] and len(sym["bbox"]) == 4:
                bx1, by1, bx2, by2 = sym["bbox"]
                cs_ = []
                for lx, ly in ((bx1, by1), (bx2, by1), (bx2, by2), (bx1, by2)):
                    ddx, ddy = rot_xy(lx, ly, rot)
                    if mir: ddx = -ddx
                    cs_.append((cx + ddx, -(cy_s + ddy)))
                bbox_c = {"x0": min(c[0] for c in cs_), "y0": min(c[1] for c in cs_),
                          "x1": max(c[0] for c in cs_), "y1": max(c[1] for c in cs_)}

            npins = len(sym["pins"])
            part_pins = []
            for pin in sym["pins"]:
                px, py = pin["x"], pin["y"]
                ddx, ddy = rot_xy(px, py, rot)
                if mir: ddx = -ddx
                ax_s, ay_s = cx + ddx, cy_s + ddy
                ax, ay = ax_s, -ay_s
                th = math.radians(pin["rot"] or 0)
                ux_s, uy_s = -math.cos(th), math.sin(th)
                vx_s, vy_s = rot_xy(ux_s, uy_s, rot)
                if mir: vx_s = -vx_s
                vx, vy = vx_s, -vy_s
                vn = math.hypot(vx, vy) or 1.0
                vx, vy = vx / vn, vy / vn
                pnum = str(pin["num"])
                key = (ref, pnum)
                prec = {"ref": ref, "num": pnum, "pageIdx": pidx, "x": ax, "y": ay,
                        "outX": vx, "outY": vy, "pinName": pin["name"], "symbolUuid": suuid}
                # duplicate pin keys? only if multi-unit same ref duplicated on same page
                if key not in all_pins: all_pins[key] = prec
                part_pins.append(prec)
                # union pin with touching segments and coincident flags
                for s in nearby_segs((ax, ay)):
                    if point_on_seg((ax, ay), s["seg"]):
                        dsu.union(("pin", key), s["id"])
                        phys_dsu.union(("pin", key), s["id"])
                for f in page_flags:
                    if dist((ax, ay), f["anchor"]) <= TOL:
                        dsu.union(("pin", key), f["id"])
                        phys_dsu.union(("pin", key), f["id"])

            # text boxes for part
            if des_vis:
                tb_ = make_text_box(ref, float(da["x"]), -float(da["y"]), da.get("fontSize"), da.get("align"), da.get("rotation") or 0, "designator", ref)
                if tb_: all_textboxes.append(tb_)
            if val_vis and val_text:
                tb_ = make_text_box(val_text, float(na["x"]), -float(na["y"]), na.get("fontSize"), na.get("align"), na.get("rotation") or 0, "value", ref)
                if tb_: all_textboxes.append(tb_)
            for pin in sym["pins"]:
                if npins >= 3 and pin["numAt"][0] is not None and pin["numAt"][1] is not None:
                    ddx, ddy = rot_xy(pin["numAt"][0], pin["numAt"][1], rot)
                    if mir: ddx = -ddx
                    tb_ = make_text_box(pin["num"], cx + ddx, -(cy_s + ddy), pin["numFs"], pin["numAlign"], pin["numRot"], "pinNum", f"{ref}.{pin["num"]}")
                    if tb_: all_textboxes.append(tb_)
                if pin["name"] is not None and str(pin["name"]) != str(pin["num"]) and pin["nameAt"][0] is not None and pin["nameAt"][1] is not None:
                    ddx, ddy = rot_xy(pin["nameAt"][0], pin["nameAt"][1], rot)
                    if mir: ddx = -ddx
                    tb_ = make_text_box(pin["name"], cx + ddx, -(cy_s + ddy), pin["nameFs"], pin["nameAlign"], pin["nameRot"], "pinName", f"{ref}.{pin["num"]}")
                    if tb_: all_textboxes.append(tb_)

            page_parts.append({"ref": ref, "pageIdx": pidx, "x": cx, "y": -cy_s, "rot": rot, "mirror": mir, "bbox": bbox_c,
                               "pins": [(p["num"], p["x"], p["y"]) for p in part_pins], "desVis": des_vis, "valVis": val_vis,
                               "valText": val_text, "compId": cid})

        # Wires: labels (visible vs hidden) and line counts
        wire_net_attr = {}
        visible_labels = []
        hidden_labels_count = 0
        vis_incons = 0
        for wid, wrecs in wire_segs.items():
            # find NET attr with parentId == wid (may be in recs)
            nattrs = [pay for m, pay in recs if m.get("type") == "ATTR" and pay.get("parentId") == wid and pay.get("key") == "NET"]
            if nattrs:
                na = nattrs[0]
                val = na.get("value")
                wire_net_attr[wid] = val
                vis = (na.get("valueVisible") is True and na.get("x") is not None and na.get("y") is not None and val not in (None, ""))
                if na.get("valueVisible") is True and not vis: vis_incons += 1
                if vis:
                    lx, ly = float(na["x"]), -float(na["y"])
                    # nearest segment of this WIRE among all segments of this wire (not dropped?)
                    cand_segs = wrecs
                    best_s = min(cand_segs, key=lambda s: point_seg_dist((lx, ly), s["seg"]))
                    label_records.append({"pageIdx": pidx, "wid": wid, "net": str(val), "x": lx, "y": ly,
                                          "segId": best_s["id"], "allSegIds": [r["id"] for r in cand_segs],
                                          "fs": na.get("fontSize"), "align": na.get("align"), "rot": na.get("rotation") or 0})
                    visible_labels.append({"net": str(val), "x": lx, "y": ly})
                    tb_ = make_text_box(str(val), lx, ly, na.get("fontSize"), na.get("align"), na.get("rotation") or 0, "netLabel", str(val))
                    if tb_: all_textboxes.append(tb_)
                else:
                    hidden_labels_count += 1
        total_wire_groups += len(wire_segs)
        # check disconnected wire groups (within active wires)
        for wid, wrecs in wire_segs.items():
            act = [s for s in wrecs if s in active_page_segs]
            if len(act) > 1:
                roots = {dsu.find(s["id"]) for s in act}
                if len(roots) > 1: disjoint_wire_groups += 1

        # page RECTs (block frames) and TEXTs
        prects = []
        ptexts = []
        for m, pay in recs:
            if m.get("type") == "RECT":
                dx1, dy1, dx2, dy2 = pay.get("dotX1"), pay.get("dotY1"), pay.get("dotX2"), pay.get("dotY2")
                if None not in (dx1, dy1, dx2, dy2):
                    rbox = (min(dx1, dx2), min(-dy1, -dy2), max(dx1, dx2), max(-dy1, -dy2))
                    prects.append(rbox)
            elif m.get("type") == "TEXT":
                ptexts.append({"x": pay.get("x"), "y": -pay.get("y"), "value": pay.get("value"), "fs": pay.get("fontSize"), "align": pay.get("align")})
                tb_ = make_text_box(pay.get("value"), pay.get("x"), -pay.get("y"), pay.get("fontSize"), pay.get("align"), pay.get("rotation") or 0, "blockTitle", str(pay.get("value")))
                if tb_: all_textboxes.append(tb_)
        page_rects.append(prects)
        page_texts.append(ptexts)

        pages_metrics.append({
            "file": fpath, "pageIdx": pidx, "pageBox": list(pbox) if pbox else None,
            "titleBlock": list(tb) if tb else None,
            "partCount": len(page_parts), "flagCount": len(page_flags),
            "lineCount": len(page_segs), "wireGroupCount": len(wire_segs),
            "hiddenDesignatorCount": hidden_des, "hiddenValueCount": hidden_val,
            "partsWithBothTextsVisible": parts_with_both_vis, "designatorValueSameRowCount": des_val_same_row,
            "visibleNetLabelCount": len(visible_labels), "hiddenNetAttrCount": hidden_labels_count,
            "visibleFlagInconsistencyCount": vis_incons,
            "blockRects": prects, "blockTitles": ptexts,
            "_pageParts": page_parts,
        })

    # Bind visible labels to electrical DSU (and compute disjoint wire note)
    seg_by_id = {s["id"]: s for s in all_segs}
    for lr in label_records:
        dsu.union(("electric_net", lr["net"]), lr["segId"])
        # also union label net tag into phys_dsu? NO - phys_dsu stays pure copper

    # Electrical DSU: start from physical DSU equivalence by unioning all members of each physical cluster together in dsu
    # (Note: dsu already had all physical unions applied above, since every phys_dsu.union was paired with dsu.union.)
    # Merge electrical by flag net tags and visible label tags
    for f in all_flags:
        dsu.union(("electric_net", f["net"]), f["id"])
    # Also labels already unioned via ("label_net", net) key which is shared across all pages -> global net merging works!

    # Expected nets from source circuit
    exp_nets = {}
    net_classes = {}
    for n in source_circuit.get("nets", []):
        members = set()
        for mstr in n.get("members", []):
            r, pn = mstr.split(".", 1)
            members.add((r, str(pn)))
        exp_nets[n["id"]] = members
        net_classes[n["id"]] = n.get("class")

    all_expected_pins = set().union(*exp_nets.values()) if exp_nets else set()
    all_lib_pins = set(all_pins.keys())
    missing_refs = sorted({r for (r, _) in all_expected_pins} - {r for (r, _) in all_lib_pins})
    page_refs = {r for (r, _) in all_lib_pins}
    source_refs = {p["id"] for p in source_circuit.get("parts", [])}
    extra_refs = sorted(page_refs - source_refs)
    missing_pins_on_symbol = sorted(p for p in all_expected_pins if p not in all_lib_pins)
    unmentioned_pins = sorted(all_lib_pins - all_expected_pins)

    # Group pins by final electrical root and physical root
    elec_groups = collections.defaultdict(set)
    phys_groups = collections.defaultdict(set)
    for key in sorted(all_lib_pins):
        elec_groups[dsu.find(("pin", key))].add(key)
        phys_groups[phys_dsu.find(("pin", key))].add(key)

    # Pin -> root maps
    pin_eroot = {k: dsu.find(("pin", k)) for k in all_lib_pins}
    pin_proot = {k: phys_dsu.find(("pin", k)) for k in all_lib_pins}

    # Per-pin physical cluster properties (flags on physical cluster, labels on physical cluster)
    phys_cluster_flags = collections.defaultdict(set)
    for f in all_flags: phys_cluster_flags[phys_dsu.find(f["id"])].add(f["net"])
    phys_cluster_labels = collections.defaultdict(set)
    for lr in label_records:
        # label belongs to physical cluster of its segment
        phys_cluster_labels[phys_dsu.find(lr["segId"])].add(lr["net"])

    per_net = {}
    exact_nets = 0
    physical_exact_nets = 0
    for net, members in exp_nets.items():
        present = {p for p in members if p in all_lib_pins}
        missing_m = sorted(members - present)
        eroots = {pin_eroot[p] for p in present}
        proots = {pin_proot[p] for p in present}
        # union of actual pins sharing electrical roots with any present member
        actual_e = set().union(*(elec_groups[r] for r in eroots)) if eroots else set()
        # physical copper cluster memberships of members
        pcluster_sizes = [len(phys_groups[pin_proot[p]]) for p in present]
        largest_c = max(pcluster_sizes) if pcluster_sizes else 0
        # restrict largest copper cluster to this net's own members
        max_own_in_c = max((sum(1 for p in phys_groups[pin_proot[p]] if p in members) for p in present), default=0)
        max_total_in_c = max((len(phys_groups[pin_proot[p]]) for p in present), default=0)
        extra_in_c = max((len([p for p in phys_groups[pin_proot[p]] if p not in members]) for p in present), default=0)
        flags_on_e = sorted({f["net"] for f in all_flags if pin_eroot.get(("__dummy__", "")) is not None and dsu.find(f["id"]) in eroots})
        # members directly on physical cluster carrying a flag of this net vs label only
        m_flag_phys = sum(1 for p in present if net in phys_cluster_flags[pin_proot[p]])
        m_label_no_flag = sum(1 for p in present if net in phys_cluster_labels[pin_proot[p]] and net not in phys_cluster_flags[pin_proot[p]])
        extra_e = sorted(actual_e - members)
        missing_e = sorted(members - actual_e)
        exact = (not missing_m and not missing_e and not extra_e and len(eroots) == 1 and len(present) == len(members))
        # physical exact: all present members in single physical root and no foreign pins in that physical root
        phys_only_actual = phys_groups[pin_proot[next(iter(present))]] if len(proots) == 1 and present else set()
        p_exact = (len(proots) == 1 and len(present) == len(members) and phys_only_actual == members)
        if exact: exact_nets += 1
        if p_exact: physical_exact_nets += 1
        nflags_page = sum(1 for f in all_flags if f["net"] == net)
        nlabels_page = sum(1 for lr in label_records if lr["net"] == net)
        per_net[net] = {
            "class": net_classes.get(net), "expectedCount": len(members),
            "electricalGroupCountForMembers": len(eroots),
            "physicalClusterCountForMembers": len(proots),
            "maxOwnMembersInOneCopperCluster": max_own_in_c,
            "maxTotalPinsInThatCopperCluster": max_total_in_c,
            "copperOwnTraceRatio": (max_own_in_c / len(members)) if members else 1.0,
            "missingPinsElectrical": missing_e, "extraPinsElectrical": extra_e,
            "missingPinsOnPage": missing_m,
            "exactElectrical": exact, "exactCopperOnly": p_exact,
            "flagsPlacedOnNetPageTotal": nflags_page,
            "visibleLabelsOfNetPageTotal": nlabels_page,
            "memberPinsOnPhysicalClusterWithOwnFlag": m_flag_phys,
            "memberPinsOnLabelOnlyPhysicalClusterNoOwnFlag": m_label_no_flag,
        }

    # Shorts between different expected nets in electrical partition
    shorted_pairs = []
    net_ids = sorted(exp_nets.keys())
    net_e_roots = {n: {pin_eroot[p] for p in exp_nets[n] if p in pin_eroot} for n in net_ids}
    for i in range(len(net_ids)):
        for j in range(i + 1, len(net_ids)):
            if net_e_roots[net_ids[i]] & net_e_roots[net_ids[j]]:
                shorted_pairs.append((net_ids[i], net_ids[j]))

    # Unmentioned pins status
    unmentioned_with_wire = 0
    unmentioned_tied_to_mentioned = 0
    unmentioned_tied_to_unmentioned = 0
    # map phys root -> segments count
    phys_root_segs = collections.Counter()
    for s in all_segs: phys_root_segs[phys_dsu.find(s["id"])] += 1
    for up in unmentioned_pins:
        pr = pin_proot[up]; er = pin_eroot[up]
        if phys_root_segs[pr] > 0: unmentioned_with_wire += 1
        ep = elec_groups[er]
        if any(p in all_expected_pins for p in ep): unmentioned_tied_to_mentioned += 1
        if sum(1 for p in ep if p in unmentioned_pins) > 1: unmentioned_tied_to_unmentioned += 1

    # S-22 first segment from pin tip along outward axis
    s22_mentioned_total = 0
    s22_pass = 0
    s22_unwired = 0
    s22_violations = []
    for key in sorted(all_expected_pins & all_lib_pins):
        p = all_pins[key]
        tip = (p["x"], p["y"])
        inc = [s for s in active_all_segs if s["pageIdx"] == p["pageIdx"] and point_on_seg(tip, s["seg"])]
        s22_mentioned_total += 1
        if not inc:
            s22_unwired += 1
            s22_violations.append({"pin": f"{key[0]}.{key[1]}", "reason": "no incident wire segment"})
            continue
        ok_all = True
        any_pos_len = False
        seg_dirs = []
        for s in inc:
            x1, y1, x2, y2 = s["seg"]
            L = math.hypot(x2 - x1, y2 - y1)
            if L < TOL: continue
            # direction from tip along segment: if tip is endpoint, go to other end; if interior, ambiguous -> mark
            d1 = dist(tip, (x1, y1)); d2 = dist(tip, (x2, y2))
            if d1 <= TOL:
                vx, vy = (x2 - x1) / L, (y2 - y1) / L
            elif d2 <= TOL:
                vx, vy = (x1 - x2) / L, (y1 - y2) / L
            else:
                # pin lies in interior of wire (pass-through)
                vx, vy = (x2 - x1) / L, (y2 - y1) / L
            dot = vx * p["outX"] + vy * p["outY"]
            cross = abs(vx * p["outY"] - vy * p["outX"])
            seg_dirs.append({"dot": round(dot, 4), "cross": round(cross, 4), "len": round(L, 2), "interiorPin": d1 > TOL and d2 > TOL})
            if cross < 0.01 and dot > 0.99 and L >= 1.0 and (d1 <= TOL or d2 <= TOL):
                any_pos_len = True
            else:
                ok_all = False
        if ok_all and any_pos_len: s22_pass += 1
        else:
            s22_violations.append({"pin": f"{key[0]}.{key[1]}", "net": next((n for n, ms in exp_nets.items() if key in ms), None),
                                   "outDir": [round(p["outX"], 3), round(p["outY"], 3)], "incident": seg_dirs, "reason": "first leg off outward axis or too short"})

    # Crossings between different electrical nets & body intersections
    seg_e_root = {}
    for s in all_segs: seg_e_root[s["id"]] = dsu.find(s["id"])
    cross_net_cross = 0
    same_net_cross = 0
    # spatial bucketing of segments for crossing count
    sidx = collections.defaultdict(list)
    for s in all_segs:
        x1, y1, x2, y2 = s["seg"]
        for gx in range(math.floor((min(x1, x2) - 1) / 20), math.floor((max(x1, x2) + 1) / 20) + 1):
            for gy in range(math.floor((min(y1, y2) - 1) / 20), math.floor((max(y1, y2) + 1) / 20) + 1):
                sidx[(gx, gy)].append(s)
    checked_pairs = set()
    for s in all_segs:
        x1, y1, x2, y2 = s["seg"]
        cand = {}
        for gx in range(math.floor((min(x1, x2) - 1) / 20), math.floor((max(x1, x2) + 1) / 20) + 1):
            for gy in range(math.floor((min(y1, y2) - 1) / 20), math.floor((max(y1, y2) + 1) / 20) + 1):
                for t in sidx.get((gx, gy), []):
                    if t["pageIdx"] == s["pageIdx"] and t["id"] != s["id"]: cand[t["id"]] = t
        for t in cand.values():
            kp = tuple(sorted([s["id"][1], t["id"][1]]))
            if kp in checked_pairs: continue
            checked_pairs.add(kp)
            pt = strict_cross(s["seg"], t["seg"])
            if pt is not None:
                if seg_e_root[s["id"]] != seg_e_root[t["id"]]: cross_net_cross += 1
                else: same_net_cross += 1

    body_int_count = 0
    body_int_examples = []
    all_part_bboxes = []
    for pm in pages_metrics:
        for pp in pm["_pageParts"]:
            if pp["bbox"]: all_part_bboxes.append((pp["ref"], pp["pageIdx"], pp["bbox"]))
    for s in all_segs:
        for ref, pidx, bb in all_part_bboxes:
            if pidx != s["pageIdx"]: continue
            if seg_intersects_box_interior(s["seg"], bb, margin=0.5):
                body_int_count += 1
                if len(body_int_examples) < 20: body_int_examples.append({"wireSeg": list(s["seg"]), "part": ref})

    # Text collisions and text-wire intersections
    text_overlap_count = 0
    text_overlap_by_kind = collections.Counter()
    text_overlap_examples = []
    for i in range(len(all_textboxes)):
        a = all_textboxes[i]
        for j in range(i + 1, len(all_textboxes)):
            b = all_textboxes[j]
            ar = box_overlap_area(a, b)
            if ar > 0.01:
                text_overlap_count += 1
                kk = tuple(sorted([a["kind"], b["kind"]]))
                text_overlap_by_kind[f"{kk[0]}|{kk[1]}"] += 1
                if len(text_overlap_examples) < 30:
                    text_overlap_examples.append({"a": f"{a["kind"]}:{a["text"]}", "b": f"{b["kind"]}:{b["text"]}", "area": round(ar, 2)})
    text_wire_by_kind = collections.Counter()
    text_wire_by_kind = collections.Counter()
    for s in all_segs:
        seg_page_box = page_boxes[s["pageIdx"]]
        if not seg_page_box: continue
        for tb_ in all_textboxes:
            cxm, cym = (tb_["x0"] + tb_["x1"]) / 2.0, (tb_["y0"] + tb_["y1"]) / 2.0
            # only check text whose anchor box overlaps same page region
            if tb_.get("_pidx") is not None and tb_["_pidx"] != s["pageIdx"]: continue
            if tb_.get("_pidx") is None:
                # assign once by testing which page box contains its center (fallback page 0 if multi)
                found = None
                for pi, pb in enumerate(page_boxes):
                    if pb and pb[0] - 50 <= cxm <= pb[2] + 50 and pb[1] - 50 <= cym <= pb[3] + 50:
                        found = pi; break
                tb_["_pidx"] = found if found is not None else s["pageIdx"]
                if tb_["_pidx"] != s["pageIdx"]: continue
            if seg_intersects_box_interior(s["seg"], tb_, margin=0.8):
                text_wire_by_kind[tb_["kind"]] += 1

    # Block rect / title block / page bounds
    block_pairs_gap = []
    block_pairs_under_100 = 0
    min_block_gap = None
    block_title_overlap = 0
    block_outside_page = 0
    tb_violation_pins = 0
    tb_violation_segments = 0
    tb_violation_texts = 0
    for pi, prects in enumerate(page_rects):
        pbox = page_boxes[pi]
        tb = title_blocks[pi]
        for a in range(len(prects)):
            ra = prects[a]
            if pbox and (ra[0] < pbox[0] or ra[1] < pbox[1] or ra[2] > pbox[2] or ra[3] > pbox[3]):
                block_outside_page += 1
            if tb:
                oa = box_overlap_area({"x0": ra[0], "y0": ra[1], "x1": ra[2], "y1": ra[3]},
                                      {"x0": tb[0], "y0": tb[1], "x1": tb[2], "y1": tb[3]})
                if oa > 0.01: block_title_overlap += 1
            for b in range(a + 1, len(prects)):
                g = rect_gap(ra, prects[b])
                block_pairs_gap.append(round(g, 2))
                if g < 100.0: block_pairs_under_100 += 1
        for key in all_pins:
            p = all_pins[key]
            if p["pageIdx"] == pi and tb and tb[0] <= p["x"] <= tb[2] and tb[1] <= p["y"] <= tb[3]:
                tb_violation_pins += 1
        for s in all_segs:
            if s["pageIdx"] == pi and tb and seg_intersects_box_interior(s["seg"], {"x0": tb[0], "y0": tb[1], "x1": tb[2], "y1": tb[3]}, margin=0.0):
                tb_violation_segments += 1
    for tb_ in all_textboxes:
        pi = tb_.get("_pidx")
        if pi is not None and pi < len(title_blocks) and title_blocks[pi]:
            tb = title_blocks[pi]
            if box_overlap_area(tb_, {"x0": tb[0], "y0": tb[1], "x1": tb[2], "y1": tb[3]}) > 0.01:
                tb_violation_texts += 1

    # Physical trace of key nets summary
    total_expected_pins = len(all_expected_pins)
    mentioned_wired_phys = 0
    for key in all_expected_pins & all_lib_pins:
        if phys_root_segs[pin_proot[key]] > 0 or any(dist((all_pins[key]["x"], all_pins[key]["y"]), f["anchor"]) <= TOL for f in all_flags):
            mentioned_wired_phys += 1

    # partition equality over mentioned pins
    expected_partition = set()
    for n, ms in exp_nets.items():
        if ms: expected_partition.add(frozenset(ms))
    # actual partitions of mentioned pins only (exclude unmentioned-only roots unless merged)
    actual_mentioned_partition = set()
    for er, pins in elec_groups.items():
        mp = pins & all_expected_pins
        if mp: actual_mentioned_partition.add(frozenset(mp))
    partition_exact_global = (actual_mentioned_partition == expected_partition)

    for pm in pages_metrics: pm.pop("_pageParts", None)

    non_orth = sum(1 for s_ in all_segs if abs(s_['seg'][0] - s_['seg'][2]) > TOL and abs(s_['seg'][1] - s_['seg'][3]) > TOL)
    lbl_count_by_net = {}
    for lr in label_records:
        lbl_count_by_net[lr['net']] = lbl_count_by_net.get(lr['net'], 0) + 1
    single_label_nets = sorted([n for n, c in lbl_count_by_net.items() if c == 1])
    power_gnd_with_labels = sorted([n for n, cl in net_classes.items() if cl in ('power', 'gnd') and lbl_count_by_net.get(n, 0) > 0])
    power_gnd_zero_flag_nets = sorted([n for n, cl in net_classes.items() if cl in ('power', 'gnd') and sum(1 for f in all_flags if f['net'] == n) == 0])
    s16_s17_by_net = {n: {'class': cl, 'flags': sum(1 for f in all_flags if f['net'] == n), 'visibleLabels': lbl_count_by_net.get(n, 0)} for n, cl in net_classes.items()}

    rot_by_kind = collections.Counter()
    tot_by_kind = collections.Counter()
    for tb_ in all_textboxes:
        tot_by_kind[tb_["kind"]] += 1
        if int(tb_.get("rot") or 0) % 360 != 0: rot_by_kind[tb_["kind"]] += 1
    des_by_ref = {tb_["tag"]: tb_ for tb_ in all_textboxes if tb_["kind"] == "designator"}
    val_by_ref = {tb_["tag"]: tb_ for tb_ in all_textboxes if tb_["kind"] == "value"}
    s20_default_like = 0; s20_evaluated = 0; des_above_ratio = 0; val_below_ratio = 0
    for ref, pidx, bb in all_part_bboxes:
        db = des_by_ref.get(ref); vb = val_by_ref.get(ref)
        if not db or not vb: continue
        s20_evaluated += 1
        des_above = (db['y0'] >= bb['y1'] - 3.0)
        val_below = (vb['y1'] <= bb['y0'] + 3.0)
        if des_above: des_above_ratio += 1
        if val_below: val_below_ratio += 1
        if des_above and val_below and int(db.get('rot') or 0) % 360 == 0 and int(vb.get('rot') or 0) % 360 == 0:
            s20_default_like += 1
    multi_pin_single_label_nets = sorted([n for n in single_label_nets if len(exp_nets.get(n, set())) > 1])
    single_pin_source_nets = sorted([n for n, ms in exp_nets.items() if len(ms) == 1])

    return {
        "pageCount": len(pages_metrics),
        "pages": pages_metrics,
        "partsOnPageRefs": sorted(page_refs),
        "sourceRefsMissingOnPage": sorted(source_refs - page_refs),
        "extraRefsOnPage": extra_refs,
        "expectedPinCount": total_expected_pins,
        "symbolPinTotalCount": len(all_lib_pins),
        "unmentionedPinCount": len(unmentioned_pins),
        "missingExpectedPinsOnSymbol": missing_pins_on_symbol,
        "explicitNcCount": len(source_circuit.get("nc", []) or []),
        "partitionExactGlobal": partition_exact_global,
        "expectedNetCount": len(exp_nets),
        "exactElectricalNetCount": exact_nets,
        "exactCopperOnlyNetCount": physical_exact_nets,
        "shortedNetPairsCount": len(shorted_pairs),
        "shortedNetPairs": shorted_pairs[:20],
        "mentionedPinsWithPhysicalWireOrFlagTouch": mentioned_wired_phys,
        "unmentionedPinsWithWire": unmentioned_with_wire,
        "unmentionedPinsTiedToMentionedNet": unmentioned_tied_to_mentioned,
        "unmentionedPinsTiedTogether": unmentioned_tied_to_unmentioned,
        "perNet": per_net,
        "s22": {"mentionedWiredPinScope": s22_mentioned_total, "pass": s22_pass, "unwired": s22_unwired,
                "failCount": s22_mentioned_total - s22_pass, "violationsSample": s22_violations[:40]},
        "sSpecSummary": {
            "nonOrthogonalLineCount": non_orth,
            "singleLabelNetNamesCount": len(single_label_nets),
            "singleLabelNetNames": single_label_nets[:30],
            "powerOrGndNetsWithVisibleLabels": power_gnd_with_labels,
            "powerOrGndNetsWithoutAnyFlag": power_gnd_zero_flag_nets,
            "labelAndFlagCountBySourceNet": s16_s17_by_net,
            "textRotationNonZeroByKind": dict(rot_by_kind),
            "textVisibleBoxCountByKind": dict(tot_by_kind),
            "s20Anchor": {"evaluated": s20_evaluated, "desAboveTopCount": des_above_ratio, "valBelowBottomCount": val_below_ratio, "desAboveAndValBelowBothHorizontal": s20_default_like},
            "multiPinNetsWithOnlyOneVisibleLabel": multi_pin_single_label_nets,
            "singlePinSourceNetNames": single_pin_source_nets,
        },
        "geometry": {
            "crossNetStrictCrossings": cross_net_cross, "sameNetStrictCrossings": same_net_cross,
            "wireBodyInteriorIntersections": body_int_count, "wireBodyIntersectionExamples": body_int_examples,
            "disconnectedWireGroupCount": disjoint_wire_groups, "totalWireGroupCount": total_wire_groups,
            "textTextEstimatedOverlapCount": text_overlap_count,
            "textTextEstimatedOverlapByKind": dict(text_overlap_by_kind),
            "textTextOverlapExamples": text_overlap_examples,
            "textWireEstimatedIntersectionsByKind": dict(text_wire_by_kind),
            "minBlockRectGap": min(block_pairs_gap) if block_pairs_gap else None,
            "blockRectPairsUnder100": block_pairs_under_100, "blockRectPairCount": len(block_pairs_gap),
            "blockRectsOutsidePage": block_outside_page,
            "blockRectsOverlappingTitleBlock": block_title_overlap,
            "titleBlockKeepoutPinIntrusions": tb_violation_pins,
            "titleBlockKeepoutSegmentIntrusions": tb_violation_segments,
            "titleBlockKeepoutTextIntrusions": tb_violation_texts,
        },
        "_internal": {
            "dsu": dsu, "all_pins": all_pins, "all_lib_pins": all_lib_pins,
            "exp_nets": exp_nets, "exp_nets_order": net_ids,
        },
    }

def partition_symdiff_count(m_internal):
    dsu = m_internal['dsu']; all_lib = m_internal['all_lib_pins']; exp_nets = m_internal['exp_nets']
    all_exp_pins = set().union(*exp_nets.values()) if exp_nets else set()
    groups = {}
    for k in all_lib:
        groups.setdefault(dsu.find(('pin', k)), set()).add(k)
    actual_p = {frozenset(v & all_exp_pins) for v in groups.values() if (v & all_exp_pins)}
    expected_p = {frozenset(ms) for ms in exp_nets.values() if ms}
    return len(actual_p ^ expected_p)

def discrepancy_score(m, m_internal=None):
    s = 0
    for net, pn in m['perNet'].items():
        s += len(pn['missingPinsElectrical']) + len(pn['extraPinsElectrical'])
    s += 20 * m['shortedNetPairsCount'] + 20 * m['unmentionedPinsTiedToMentionedNet'] + 20 * m['unmentionedPinsTiedTogether']
    if m_internal is not None:
        s += 10 * partition_symdiff_count(m_internal)
    return s

def negative_controls(esch2_paths, source_circuit, clean_metrics):
    import copy
    out = {}
    internal = clean_metrics['_internal']
    sc0 = discrepancy_score(clean_metrics, internal)
    pin_eroot = {k: internal['dsu'].find(('pin', k)) for k in internal['all_lib_pins']}
    exp_nets = internal['exp_nets']
    net_ids = [n['id'] for n in source_circuit['nets']]
    chosen = None
    for na in net_ids:
        for moved in sorted(exp_nets.get(na, set())):
            if moved not in pin_eroot: continue
            for nb in net_ids:
                if nb == na: continue
                r_nb = {pin_eroot[pn] for pn in exp_nets.get(nb, set()) if pn in pin_eroot}
                if pin_eroot[moved] not in r_nb:
                    chosen = (na, nb, moved); break
            if chosen: break
        if chosen: break
    if chosen:
        na, nb, moved = chosen
        sc1 = copy.deepcopy(source_circuit)
        ms = moved[0] + '.' + moved[1]
        for n in sc1['nets']:
            if n['id'] == na: n['members'] = [x for x in n['members'] if x != ms]
            if n['id'] == nb: n['members'].append(ms)
        m1 = analyze_project(esch2_paths, sc1)
        sc1v = discrepancy_score(m1, m1['_internal'])
        out['NC1_reassign_one_expected_pin_to_other_net'] = {
            'description': f'expected net of {ms} moved {na}->{nb} in memory (actual geometry unchanged)',
            'cleanDiscrepancyScore': sc0, 'mutatedDiscrepancyScore': sc1v,
            'cleanPartitionExact': clean_metrics['partitionExactGlobal'], 'mutatedPartitionExact': m1['partitionExactGlobal'],
            'caught': sc1v > sc0,
        }
    m2 = analyze_project(esch2_paths, source_circuit, drop_largest_wire=True)
    out['NC2_drop_largest_wire_group'] = {
        'description': 'dropped the longest total-length LINE group from in-memory segment list',
        'cleanMentionedWiredPhys': clean_metrics['mentionedPinsWithPhysicalWireOrFlagTouch'],
        'mutatedMentionedWiredPhys': m2['mentionedPinsWithPhysicalWireOrFlagTouch'],
        'cleanS22Pass': clean_metrics['s22']['pass'], 'mutatedS22Pass': m2['s22']['pass'],
        'caught': (m2['mentionedPinsWithPhysicalWireOrFlagTouch'] < clean_metrics['mentionedPinsWithPhysicalWireOrFlagTouch']
                   or m2['s22']['pass'] < clean_metrics['s22']['pass']),
    }
    keys = sorted(k for k in pin_eroot)
    pair = None
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            if pin_eroot[keys[i]] != pin_eroot[keys[j]]:
                pair = (keys[i], keys[j]); break
        if pair: break
    if pair:
        pa, pb = pair
        sc3 = copy.deepcopy(source_circuit)
        sa = pa[0] + '.' + pa[1]; sb = pb[0] + '.' + pb[1]
        for n in sc3['nets']:
            n['members'] = [(sb if x == sa else (sa if x == sb else x)) for x in n['members']]
        m3 = analyze_project(esch2_paths, sc3)
        sc3v = discrepancy_score(m3, m3['_internal'])
        out['NC3_swap_two_cross_net_expected_members'] = {
            'description': f'swapped expected net membership of {sa} and {sb} in memory',
            'cleanDiscrepancyScore': sc0, 'mutatedDiscrepancyScore': sc3v,
            'caught': sc3v > sc0,
        }
    return out
def measure_run(out_dir, source_circuit_path, pads_stdout=None, run_negative=True,
                check_json_path=None, erc_json_path=None, erc_pins_json_path=None):
    out_dir = Path(out_dir)
    esch = sorted(out_dir.rglob('*.esch2'))
    sc = json.loads(Path(source_circuit_path).read_text(encoding='utf-8'))
    if not esch:
        return {'error': 'no .esch2 files found', 'outDir': str(out_dir)}
    m = analyze_project(esch, sc)
    if run_negative:
        m['negativeControls'] = negative_controls(esch, sc, m)
    m.pop('_internal', None)
    if pads_stdout is not None:
        m['referencePcbPadsCrossCheck'] = crosscheck_pads(m, esch, sc, pads_stdout)
    if check_json_path and Path(check_json_path).exists():
        cj = json.loads(Path(check_json_path).read_text(encoding='utf-8'))
        m['checkSummary'] = {
            'overlapsPcbCount': len(cj.get('overlaps', [])),
            'outsidePcbCount': len(cj.get('outside', [])),
            'schPins': cj.get('sch_pins'), 'pcbPads': cj.get('pcb_pads'),
            'schematicVsPcbPinDiffCount': len(cj.get('differences', [])),
            'differencesSample': cj.get('differences', [])[:20],
            'netConflictsCount': len(cj.get('conflicts', [])),
            'netConflicts': [str(x) for x in cj.get('conflicts', [])[:20]],
            'floatingWireCount': len(cj.get('floating_wires', [])),
            'touchingCount': len(cj.get('touching', [])),
            'unnamedWireCount': len(cj.get('unnamed_wires', [])),
            'singlePinNetCount': len(cj.get('single_pin_nets', [])),
            'singlePinNetsSample': cj.get('single_pin_nets', [])[:10],
        }
    def _erc_sum(path):
        if not path or not Path(path).exists(): return None
        ej = json.loads(Path(path).read_text(encoding='utf-8'))
        by_level = collections.Counter(it.get('level') for it in ej.get('items', []))
        by_rule = collections.Counter(it.get('rule') for it in ej.get('items', []))
        obj_count = sum(len(it.get('objects') or []) for it in ej.get('items', []))
        return {'itemCount': len(ej.get('items', [])), 'objectTotal': obj_count,
                'byLevel': dict(by_level), 'byRule': dict(by_rule), 'pinsChecked': ej.get('pins_checked')}
    es = _erc_sum(erc_json_path)
    if es is not None: m['ercSummary'] = es
    eps = _erc_sum(erc_pins_json_path)
    if eps is not None: m['ercPinsSummary'] = eps
    return m

def crosscheck_pads(m, esch_paths, sc, pads_stdout):
    import csv, io
    rows = [r for r in csv.DictReader(io.StringIO(pads_stdout)) if r.get("part") and r.get("num")]
    pads_net = {}
    for r in rows:
        net = (r.get("net") or "").strip()
        if net:
            pads_net[(str(r["part"]).strip(), str(r["num"]).strip())] = net
    exp_pin_net = {}
    for n in sc.get("nets", []):
        for mm in n.get("members", []):
            rr, pn = mm.split(".", 1)
            exp_pin_net[(rr, str(pn))] = n["id"]
    compared = [k for k in sorted(exp_pin_net) if k in pads_net]
    mismatches = [{"pin": f"{k[0]}.{k[1]}", "expectedNet": exp_pin_net[k], "referencePadsNet": pads_net[k]}
                  for k in compared if pads_net[k] != exp_pin_net[k]]
    missing_from_pads = [{"pin": f"{k[0]}.{k[1]}", "expectedNet": exp_pin_net[k]} for k in sorted(exp_pin_net) if k not in pads_net]
    full = analyze_project(esch_paths, sc)
    internal = full["_internal"]
    all_pins_map = internal["all_pins"]
    dsu = internal["dsu"]
    common_pins = sorted(k for k in pads_net if k in all_pins_map)
    by_pads_net = {}
    for k in common_pins: by_pads_net.setdefault(pads_net[k], set()).add(k)
    by_our_root = {}
    for k in common_pins: by_our_root.setdefault(dsu.find(("pin", k)), set()).add(k)
    part_pads = {frozenset(v) for v in by_pads_net.values()}
    part_ours = {frozenset(v) for v in by_our_root.values() if v}
    return {
        "padsNonEmptyPinCount": len(pads_net),
        "sourceMentionedPinsCompared": len(compared),
        "referenceOwnNetVsSourceMatchCount": len(compared) - len(mismatches),
        "referenceOwnNetVsSourceMismatchCount": len(mismatches),
        "referenceOwnNetVsSourceMismatches": mismatches[:40],
        "sourceMentionedPinsMissingNetInPadsCount": len(missing_from_pads),
        "sourceMentionedPinsMissingNetInPadsSample": missing_from_pads[:20],
        "ourGeometricElectricalPartitionEqualsPadsNetPartition": part_pads == part_ours,
    }

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir")
    ap.add_argument("--source-circuit", required=True)
    ap.add_argument("--out")
    args = ap.parse_args()
    res = measure_run(args.out_dir, args.source_circuit)
    txt = json.dumps(res, ensure_ascii=False, indent=2)
    if args.out: Path(args.out).write_bytes((txt + "\n").encode("utf-8"))
    else: print(txt)
