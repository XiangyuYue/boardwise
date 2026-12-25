import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from indep_core import parse_esch2, compute_graphs, eval_against_source, on_seg, pt_seg_dist

ROOT = Path("E:/boardwise")
B = ROOT / "docs/verification/ref-calib-1226"
MET = B / "metrics"
WORK = ROOT / ".tmp_ref_calib"
OUT = Path(__file__).resolve().parent
man = json.loads((B / "baseline/manifest.json").read_text(encoding="utf-8"))

# 1) LDO outside-sheet exact recheck with proper min/max negation + raw esch2 check
ldo_aud = json.loads((WORK / "gate1_on_ref/ldo__pages_erc__bw_audit.json").read_text(encoding="utf-8"))
os_issues = [i for i in ldo_aud["issues"] if i.get("code") == "outside-sheet"]
fixed_cnt = 0
import re
fixed_cnt = 0
rows = []
for i in os_issues:
    msg = i.get("message", "")
    if i.get("where") == "LINE":
        m_ep = re.search(r"\(\(([0-9.\-]+),\s*([0-9.\-]+)\)\s*->\s*\(([0-9.\-]+),\s*([0-9.\-]+)\)\)", msg)
        x1, y1, x2, y2 = [float(m_ep.group(k)) for k in (1,2,3,4)]
        xs = [x1, x2]; ys_canvas = [-y1, -y2]
        nx0, nx1 = min(xs), max(xs); ny0, ny1 = min(ys_canvas), max(ys_canvas)
        raw_box = [x1, y1, x2, y2]
    else:
        raw_box = i.get("box")
        nx0, nx1 = raw_box[0], raw_box[2]
        ny0, ny1 = min(-raw_box[1], -raw_box[3]), max(-raw_box[1], -raw_box[3])
    ok = (nx0 >= -1e-6 and nx1 <= 1170 + 1e-6 and ny0 >= -1e-6 and ny1 <= 825 + 1e-6)
    if ok: fixed_cnt += 1
    rows.append({"where": i.get("where"), "objectId": i.get("objectId"), "rawGiven": raw_box, "canvasBox": [round(nx0,3), round(ny0,3), round(nx1,3), round(ny1,3)], "inSheetAfterYNeg": ok, "msg": msg[:100]})

# 2) LDO U1.1 physical cluster flags & labels
circ_ldo = json.loads((ROOT / man["cases"]["ldo"]["sourceCircuitPath"]).read_text(encoding="utf-8"))
p_ldo = parse_esch2(sorted((WORK / "runs/ldo/pages_erc/sch").rglob("*.esch2")), circ_ldo)
g_ldo = compute_graphs(p_ldo)
u11_root_p = g_ldo["dsu_p"].find(("pin", "U1.1"))
u11_seg_idxs = {s["idx"] for s in p_ldo["segs"] if g_ldo["dsu_p"].find(("s", s["idx"])) == u11_root_p}
# flags touching any segment of u11 physical root (or pin tip)
u11_flags = sorted({f["net"] for f in p_ldo["flags"] if any(on_seg(f["anchor"], s["s"]) for s in p_ldo["segs"] if s["idx"] in u11_seg_idxs) or any(on_seg(sp, s["s"]) for sp in f["symPins"] for s in p_ldo["segs"] if s["idx"] in u11_seg_idxs)})
u11_labels = sorted({lb["net"] for lb in p_ldo["labels"] if any(lb["wid"] == s["wid"] and abs(lb["pt"][0]-((s["s"][0]+s["s"][2])/2))<1e6 and min(s["s"][0],s["s"][2])-0.01<=lb["pt"][0]<=max(s["s"][0],s["s"][2])+0.01 and min(s["s"][1],s["s"][3])-0.01<=lb["pt"][1]<=max(s["s"][1],s["s"][3])+0.01 for s in p_ldo["segs"] if s["idx"] in u11_seg_idxs)})
u11_pins_in_cluster = sorted([pk for pk in p_ldo["pins"] if g_ldo["dsu_p"].find(("pin", pk)) == u11_root_p])

# 3) flyback build C11.1 physical cluster info
circ_fb = json.loads((ROOT / man["cases"]["flyback"]["sourceCircuitPath"]).read_text(encoding="utf-8"))
p_fb = parse_esch2(sorted((WORK / "runs/flyback/buildpy_erc/sch").rglob("*.esch2")), circ_fb)
g_fb = compute_graphs(p_fb)
c11_root = g_fb["dsu_p"].find(("pin", "C11.1"))
c11_pins_cluster = sorted([pk for pk in p_fb["pins"] if g_fb["dsu_p"].find(("pin", pk)) == c11_root])
c11_seg_idxs = {s["idx"] for s in p_fb["segs"] if g_fb["dsu_p"].find(("s", s["idx"])) == c11_root}
c11_segs = [{"raw": list(s["raw"]), "wid": s["wid"]} for s in p_fb["segs"] if s["idx"] in c11_seg_idxs]
c11_labels_on_cluster = sorted({lb["net"] for lb in p_fb["labels"] if any(lb["wid"] == s["wid"] and on_seg(lb["pt"], s["s"]) for s in p_fb["segs"] if s["idx"] in c11_seg_idxs)})
c11_flags_on_cluster = sorted({f["net"] for f in p_fb["flags"] if any(on_seg(f["anchor"], s["s"]) for s in p_fb["segs"] if s["idx"] in c11_seg_idxs)})

# 4) topology search notes & wall time for bare arms + overlay geometrySha compare + delivery.ok
bwa = json.loads((MET / "boardwise_aux_bare_and_overlay.json").read_text(encoding="utf-8"))
topo_info = {}
for case in ("ldo","mcu","opto_common","opto_iso","flyback"):
    cr = json.loads((WORK / f"bw_compile/{case}/compile_result.json").read_text(encoding="utf-8"))
    notes = cr.get("notes") or []
    has_topo = any("topology search" in n for n in notes)
    arms = bwa["cases"][case]["arms"]
    bare_key = "bare_orig" if "bare_orig" in arms else next(iter(arms))
    ov_keys = [k for k in arms if k != bare_key]
    ov_key = ov_keys[0] if ov_keys else None
    topo_info[case] = {
        "bareKey": bare_key, "ovKey": ov_key,
        "bareWall": arms[bare_key]["compileWallS"], "hasTopologySearchNote": has_topo,
        "topoNoteSample": next((n[:200] for n in notes if "topology search" in n), None),
        "bareRouteField": cr.get("route"), "delivery": cr.get("delivery"),
        "bareGS": arms[bare_key].get("geometrySha256"), "ovGS": arms[ov_key].get("geometrySha256") if ov_key else None,
        "flybackGramMinGap": {"bareGram": arms[bare_key]["grammar_count"], "bareMinGap": arms[bare_key]["soft_metrics"]["min_text_gap"], "ovGram": arms[ov_key]["grammar_count"] if ov_key else None, "ovMinGap": arms[ov_key]["soft_metrics"]["min_text_gap"] if ov_key else None} if case=="flyback" else None,
    }

# 5) containers scan in docs/verification/ref-calib-1226 and genElapsedS pages_erc + source MEMBER check
containers = []
for p in (B).rglob("*"):
    if p.is_file() and p.suffix.lower() in (".esch2", ".eprj3", ".epcb2"):
        containers.append(str(p.relative_to(B)))
mcu_circ = json.loads((ROOT / man["cases"]["mcu"]["sourceCircuitPath"]).read_text(encoding="utf-8"))
boot_net_members = {n["id"]: n["members"] for n in mcu_circ["nets"] if n["id"] == "BOOT0_N"}

rp = OUT / "results_ref.json"
j = json.loads(rp.read_text(encoding="utf-8"))
j["followup"] = {
    "ldoOutside16": {"total": len(os_issues), "fixedAfterNegationMinMax": fixed_cnt, "rows": rows},
    "ldoU11": {"u11TipCanvas": list(p_ldo["pins"]["U1.1"]["tip"]), "physClusterPins": u11_pins_in_cluster, "physClusterFlags": u11_flags, "physClusterLabels": u11_labels},
    "cl04C11_1": {"c11TipCanvas": list(p_fb["pins"]["C11.1"]["tip"]), "physClusterPins": c11_pins_cluster, "physClusterSegs": c11_segs[:10], "physClusterSegCount": len(c11_segs), "physClusterLabels": c11_labels_on_cluster, "physClusterFlags": c11_flags_on_cluster},
    "topoAndDelivery": topo_info,
    "containersInBatchDir": containers,
    "boot0NMembers": boot_net_members,
}
rp.write_text(json.dumps(j, ensure_ascii=False, indent=2), encoding="utf-8")
print("FOLLOWUP_OK ldoOutsideFixed=", fixed_cnt, "containers=", len(containers), "topoCount=", sum(1 for v in topo_info.values() if v["hasTopologySearchNote"]))
