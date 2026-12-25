import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from indep_core import parse_esch2, compute_graphs, eval_against_source, on_seg, seg_touch, TOL

ROOT = Path("E:/boardwise")
B = ROOT / "docs/verification/ref-calib-1226"
WORK = ROOT / ".tmp_ref_calib"
OUT = Path(__file__).resolve().parent
man = json.loads((B / "baseline/manifest.json").read_text(encoding="utf-8"))
circ = json.loads((ROOT / man["cases"]["flyback"]["sourceCircuitPath"]).read_text(encoding="utf-8"))

def detail(arm):
    sdir = WORK / "runs" / "flyback" / arm / "sch"
    p = parse_esch2(sorted(sdir.rglob("*.esch2")), circ)
    g = compute_graphs(p)
    ev = eval_against_source(p, g, circ)
    nets = {n["id"]: set(n["members"]) for n in circ["nets"]}
    sec_pins = sorted(nets["SEC_12V"]); sw_pins = sorted(nets["SW"])
    # find elec clusters containing both SEC_12V and SW pins
    egs = g["elec_groups"]
    both_e = [sorted(s) for s in egs if (s & set(sec_pins)) and (s & set(sw_pins))]
    # phys clusters containing pins from both nets (or connected via segment overlap)
    pgs = [sorted(s) for s in g["phys_groups"] if (s & set(sec_pins)) and (s & set(sw_pins))]
    # pin tips for pins in those phys clusters + segments touching any pin of SEC_12V or SW in that phys cluster
    all_short_pins = sorted(set().union(*[set(x) for x in pgs])) if pgs else []
    # also include pins on segments touching C11.1 wire group? List all segments in the phys cluster(s) of interest:
    short_seg_idxs = set()
    for s in p["segs"]:
        # find pins touching s
        touched_pins = [pk for pk in all_short_pins if on_seg(p["pins"][pk]["tip"], s["s"], TOL)]
        if touched_pins:
            # include segments in same phys root as s (collect below)
            pass
    # collect segment ids belonging to phys roots of pgs pins
    target_proots = {g["dsu_p"].find(("pin", pk)) for pk in all_short_pins}
    seg_details = []
    for s in p["segs"]:
        if g["dsu_p"].find(("s", s["idx"])) in target_proots:
            touch_p = sorted([pk for pk in p["pins"] if on_seg(p["pins"][pk]["tip"], s["s"], TOL)])
            seg_details.append({"lid": s["lid"], "wid": s["wid"], "raw": list(s["raw"]), "touchingPinTips": [{"pin": tp, "tip": list(p["pins"][tp]["tip"])} for tp in touch_p]})
    return {"arm": arm, "secPins": sec_pins, "swPins": sw_pins,
            "elecClustersWithBoth": both_e, "physClustersWithBoth": pgs,
            "exactE": ev["exactElectricalNetCount"], "expNets": ev["expectedNetCount"], "partExact": ev["partitionExactGlobal"],
            "shortPairsCount": ev["shortedNetPairsCount"], "perNetExactC": {k: v["exactC"] for k,v in ev["perNet"].items() if v["exactC"]},
            "shortPhysSegs": seg_details, "pinsInShortPhysTips": {pk: list(p["pins"][pk]["tip"]) for pk in all_short_pins if pk in p["pins"]}}

res = {"buildpy": detail("buildpy_erc"), "pagesErc": detail("pages_erc")}
rp = OUT / "results_ref.json"
j = json.loads(rp.read_text(encoding="utf-8"))
j["cl04PinTrace"] = res
rp.write_text(json.dumps(j, ensure_ascii=False, indent=2), encoding="utf-8")
print("CL04_EXTRA_OK buildPhysPins=", res["buildpy"]["physClustersWithBoth"], "segsInCluster=", len(res["buildpy"]["shortPhysSegs"]))
