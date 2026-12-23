import boardwise, pathlib
_WT = str(pathlib.Path(__file__).resolve().parents[3])
_bp = str(pathlib.Path(boardwise.__file__).resolve()).replace("\\", "/").lower()
assert _bp.startswith((_WT.replace("\\", "/") + "/src").lower()), (boardwise.__file__, _WT)
"""wp-b-cross offline replay: V1/V2 draw compile + production rulers (before/after identical)."""
import os, sys, json, math, time, subprocess
from pathlib import Path
from functools import partial
from collections import Counter

WT = Path(__file__).resolve().parents[3]
WORK = Path(os.environ.get("WP_BCROSS_OUT", str(WT / ".tmp_wp_a")))
os.environ["BOARDWISE_NO_AUTO_DAEMON"] = "1"
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
os.environ["PYTHONPATH"] = str(WT / "src")
sys.path.insert(0, str(WT / "src"))
sys.path.insert(0, str(WT / "tests"))

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.layoutplan import LayoutPlan
from boardwise.core.pageframe import title_block_keepouts
from boardwise.engines import drawapply, readability as rd, drawcompiler as dc, islandlayout as il
from test_first_draft_spec_enrichment import _axis_expectations
from test_p3_rail_stems import _axis_stem_defects

BOX = (0.0, 0.0, 1170.0, 825.0)
PAIRS = {
    "primary switch": ("Q1.2","T1.3"), "secondary rectifier": ("T1.4","D3.2"),
    "bulk output": ("D3.1","C11.1"), "local output": ("D3.1","C13.1"),
    "secondary return": ("C11.2","T1.6"), "primary sense resistor": ("Q1.3","R5.1"),
    "sample at output": ("R7.1","C11.1"), "divider mid to reference": ("R7.2","U4.1"),
    "LED anode feed": ("R9.2","U5.1"), "LED cathode drive": ("U4.2","U5.2"),
    "opto to compensation": ("C10.1","U5.4"),
}
SP = Path(r"E:/boardwise/evidence/sch-parity-1220/modules/exact_run/inputs/flyback")
DSEC = Path(r"E:/boardwise/evidence/draw-sec-sw-row/inputs")
VARIANTS = {
    "V1": {
        "circuit": r"E:/boardwise/evidence/068d1c/fixed/flyback/base/circuit.json",
        "presentation": str(SP / "presentation.json"),
        "profiles": str(SP / "profiles.json"),
    },
    "V2": {
        "circuit": str(DSEC / "flyback_p11.circuit.json"),
        "presentation": r"E:/boardwise/evidence/712i/return.presentation.json",
        "profiles": str(DSEC / "profiles_merged.json"),
    },
}

def seg_box_hit(p1, p2, box, inset=0.05):
    x0, y0, x1, y1 = box[0] + inset, box[1] + inset, box[2] - inset, box[3] - inset
    if x1 <= x0 or y1 <= y0: return False
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    tmin, tmax = 0.0, 1.0
    for p, q in ((-dx, p1[0] - x0), (dx, x1 - p1[0]), (-dy, p1[1] - y0), (dy, y1 - p1[1])):
        if abs(p) < 1e-12:
            if q < 0: return False
        else:
            r = q / p
            if p < 0:
                if r > tmax: return False
                tmin = max(tmin, r)
            else:
                if r < tmin: return False
                tmax = min(tmax, r)
    return (tmax - tmin) * math.hypot(dx, dy) > 0.25

def measure_plan(layout_path, c, p, book, cost):
    plan = LayoutPlan.load(layout_path)
    keepouts = title_block_keepouts(BOX)
    gate = rd.check(plan, c, p, book, grammar_checker=partial(dc.check_grammar, budget=cost), page_box=BOX, keepouts=keepouts)
    hard, tol = dc.island_gate_violations(gate.hard_violations)
    hard_all = list(gate.hard_violations)
    hard_kind_counts = Counter(getattr(v, "kind", type(v).__name__) for v in hard_all)
    floor = rd.soft_floor_violations(plan, gate.soft_metrics, book)
    netlist = rd.derive_netlist(plan, book)
    declared = {pin for net in c.nets for pin in net.members}
    fails = [pin for net in c.nets for pin in net.members if set(netlist.group_of(pin)) != set(net.members) or pin not in netlist.wired_pins or set(netlist.names_of(pin)) - {net.id}]
    t12g = sorted(netlist.group_of("T1.2")) if "T1.2" in netlist.pin_points else None
    t15g = sorted(netlist.group_of("T1.5")) if "T1.5" in netlist.pin_points else None
    t12names = sorted(netlist.names_of("T1.2")) if "T1.2" in netlist.pin_points else None
    t15names = sorted(netlist.names_of("T1.5")) if "T1.5" in netlist.pin_points else None
    conductors = [set(g) for g in netlist.conductor_pins.values()]
    physical = {key: any(set(pair) <= g for g in conductors) for key, pair in PAIRS.items()}
    expectations, _ = _axis_expectations(c, plan, book)
    s22_defects = _axis_stem_defects(expectations, plan.segments)
    texts = list(plan.texts)
    t_strict_pairs = 0
    for i in range(len(texts)):
        bi = texts[i].bbox
        for j in range(i + 1, len(texts)):
            bj = texts[j].bbox
            if min(bi[2], bj[2]) - max(bi[0], bj[0]) > 1e-6 and min(bi[3], bj[3]) - max(bi[1], bj[1]) > 1e-6:
                t_strict_pairs += 1
    pin_press_strict = sum(1 for t in texts for pin, (px, py) in netlist.pin_points.items() if t.bbox[0] < px < t.bbox[2] and t.bbox[1] < py < t.bbox[3])
    seg_text_hits = {(si, i) for si, s in enumerate(plan.segments) for i, t in enumerate(texts) for a, b in zip(s.points, s.points[1:]) if seg_box_hit(a, b, t.bbox)}
    cross_details = []
    for left, right, point in rd._crossings(plan):
        sl, sr = plan.segments[left], plan.segments[right]
        pair_edges = []
        for a1, b1 in zip(sl.points, sl.points[1:]):
            for a2, b2 in zip(sr.points, sr.points[1:]):
                if il._true_crossing(a1, b1, a2, b2):
                    pair_edges.append({"left_edge": [list(a1), list(b1)], "right_edge": [list(a2), list(b2)]})
        cross_details.append({
            "left_idx": left, "right_idx": right, "at": list(point),
            "left_net": sl.net, "right_net": sr.net,
            "left_points": [list(x) for x in sl.points], "right_points": [list(x) for x in sr.points],
            "crossing_edges": pair_edges,
        })
    text_hard = {k: v for k, v in hard_kind_counts.items() if "text" in str(k) or "label" in str(k)}
    return {
        "geometry_sha256": plan.geometry_sha256(),
        "cross": int(gate.soft_metrics.get("crossings", -1)),
        "cross_details": cross_details,
        "cross_soft_reasons": [str(x) for x in gate.soft_reasons.get("crossings", [])],
        "bends": gate.soft_metrics.get("bends"),
        "wire_length": gate.soft_metrics.get("wire_length"),
        "soft_floor_violations_count": len(list(floor)),
        "hard_violations_count": len(hard_all),
        "hard_kind_counts": dict(hard_kind_counts),
        "text_hard_kinds": text_hard,
        "island_gate_hard_count": len(hard),
        "island_gate_tol_count": len(tol),
        "passed_pins": len(declared) - len(fails),
        "declared_pins": len(declared),
        "continuous_pairs_ok": sum(1 for v in physical.values() if v),
        "continuous_pairs_false": [k for k, v in physical.items() if not v],
        "s22_count": len(s22_defects),
        "s22_defects": list(s22_defects),
        "text_strict_overlap_pairs": t_strict_pairs,
        "text_pin_strict_press": pin_press_strict,
        "seg_text_hits": len(seg_text_hits),
        "min_text_gap_soft_count": len(gate.soft_reasons.get("min_text_gap", [])),
        "T1_2_independent": t12g == ["T1.2"] and not t12names,
        "T1_5_independent": t15g == ["T1.5"] and not t15names,
        "both_nc_independent": (t12g == ["T1.2"] and not t12names and t15g == ["T1.5"] and not t15names),
    }

def run_variant(name, spec, out_root):
    out_dir = Path(out_root) / name / "compile"
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = Path(out_root) / name / "compile.json"
    cmd = [sys.executable, "-X", "utf8", "-B", "-c", "import sys; from boardwise.cli import main; sys.exit(main(sys.argv[1:]))",
           "draw", "compile", "--circuit", spec["circuit"], "--presentation", spec["presentation"],
           "--profiles", spec["profiles"], "--page-box", "0,0,1170,825",
           "--out", str(out_dir), "--json", str(json_path)]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(WT / "src")
    env["BOARDWISE_NO_AUTO_DAEMON"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    t0 = time.time()
    proc = subprocess.run(cmd, cwd=str(WT), env=env, capture_output=True, timeout=180)
    dt = time.time() - t0
    (Path(out_root) / name / "compile.log").write_bytes(proc.stdout + b"\n--- STDERR ---\n" + proc.stderr)
    raw = json.loads(json_path.read_text("utf-8-sig"))
    c = CircuitSpec.load(spec["circuit"])
    p = PresentationSpec.load(spec["presentation"])
    book = drawapply.load_library(spec["profiles"])
    cost = dc.CompileBudget(page_box=BOX, grid=5)
    layouts = sorted(out_dir.glob("cand*.layout.json"))
    measured = [measure_plan(str(lp), c, p, book, cost) for lp in layouts]
    return {
        "rc": proc.returncode, "seconds": round(dt, 3),
        "ok": raw.get("ok"), "cand": len(raw.get("candidates") or []),
        "candidate_keys": [cd.get("key") for cd in (raw.get("candidates") or [])],
        "candidate_metrics": [cd.get("metrics") for cd in (raw.get("candidates") or [])],
        "measured": measured,
    }

if __name__ == "__main__":
    tag = sys.argv[1]
    only = sys.argv[2].split(",") if len(sys.argv) > 2 else ["V1", "V2"]
    out_root = WORK / tag
    summary = {}
    for name in only:
        summary[name] = run_variant(name, VARIANTS[name], out_root)
    (WORK / f"replay_{tag}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", "utf-8")
    for name, r in summary.items():
        print(f"== {name}: rc={r['rc']} ok={r['ok']} cand={r['cand']} sec={r['seconds']} ==")
        for m in r["measured"]:
            print(json.dumps({k: m[k] for k in ("cross","bends","wire_length","island_gate_hard_count","island_gate_tol_count","hard_violations_count","hard_kind_counts","text_hard_kinds","passed_pins","declared_pins","continuous_pairs_ok","continuous_pairs_false","s22_count","text_strict_overlap_pairs","text_pin_strict_press","seg_text_hits","min_text_gap_soft_count","both_nc_independent")}, ensure_ascii=False))
            print("cross_details:", json.dumps(m["cross_details"], ensure_ascii=False))
            print("cross_soft_reasons:", m["cross_soft_reasons"])
