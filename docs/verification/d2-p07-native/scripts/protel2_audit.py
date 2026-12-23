#!/usr/bin/env python3
"""Protel2 per-pin partition audit filtered by this page's Unique IDs.

Offline only (never touches bridge). Exit code is 0 iff audit result ``ok`` is True,
so clean runs exit 0 and tampered runs exit 1. Three modes:
- clean:          audit circuit expected partition vs real Protel2 text
- tamper-expect:  tamper an in-memory copy of expected circuit nets, audit real Protel2
- tamper-protel:  tamper an in-memory parsed Protel2 copy, audit real expected circuit
"""
import argparse, copy, hashlib, json, sys
from collections import defaultdict
from pathlib import Path


def parse_protel2(text):
    lines = [ln.strip() for ln in text.splitlines()]
    comps = []
    nets = {}
    i = 0
    n = len(lines)
    while i < n:
        if lines[i] == "[":
            i += 1
            des = None
            uid = None
            while i < n and lines[i] != "]":
                s = lines[i]
                if s in ("DESIGNATOR", "Unique ID"):
                    j = i + 1
                    while j < n and lines[j] == "" and lines[j] != "]":
                        j += 1
                    if j < n and lines[j] != "]":
                        if s == "DESIGNATOR":
                            des = lines[j].strip()
                        else:
                            uid = lines[j].strip()
                        i = j + 1
                        continue
                i += 1
            if des is not None:
                comps.append({"designator": des, "uid": uid})
        elif lines[i] == "(":
            i += 1
            net_name = None
            members = []
            while i < n and lines[i] != ")":
                s = lines[i]
                if s:
                    if net_name is None:
                        net_name = s
                    else:
                        tok = s.split()[0]
                        if tok != "*" and "-" in tok:
                            r, pin = tok.rsplit("-", 1)
                            members.append((r.strip(), pin.strip()))
                i += 1
            if net_name is not None:
                nets.setdefault(net_name, []).extend(members)
        i += 1
    return comps, nets


def _fmt(m):
    return f"{m[0]}.{m[1]}"


def run_audit(circuit, protel_text, mapping, mode="clean"):
    circuit = copy.deepcopy(circuit)
    spec_to_live = mapping["specToLive"]
    notes = []
    if mode == "tamper-expect":
        moved = None
        for net in circuit["nets"]:
            if net["id"] == "MID" and "R2.2" not in net["members"]:
                net["members"].append("R2.2")
            if net["id"] == "GND" and "R2.2" in net["members"]:
                net["members"].remove("R2.2")
                moved = "R2.2"
        assert moved == "R2.2", "tamper-expect failed to move R2.2"
        notes.append("TAMPERED expected circuit: moved R2.2 from GND to MID in memory")

    comps, nets = parse_protel2(protel_text)

    def to_live_pins(spec_members):
        out = set()
        for m in spec_members:
            sid, dot, pn = m.partition(".")
            assert dot, m
            ldes = spec_to_live[sid]["liveDesignator"]
            out.add((ldes, pn))
        return out

    if mode == "tamper-protel":
        target_ldes = spec_to_live["R2"]["liveDesignator"]
        target_pin = (target_ldes, "1")
        removed_from = []
        added_to = False
        for nn in list(nets.keys()):
            if target_pin in nets[nn] and nn != "GND":
                nets[nn] = [m for m in nets[nn] if m != target_pin]
                removed_from.append(nn)
        if "GND" in nets:
            if target_pin not in nets["GND"]:
                nets["GND"].append(target_pin)
            added_to = True
        else:
            nets["GND"] = [target_pin]
            added_to = True
        assert removed_from and added_to, (removed_from, added_to)
        notes.append(f"TAMPERED parsed Protel2 in memory: moved {target_ldes}.1 from {removed_from} to GND")

    # Unique ID -> live Protel2 designator cross-check
    uid_to_des = {}
    des_to_uid = {}
    for c in comps:
        d = c["designator"]
        u = c["uid"]
        if u:
            uid_to_des.setdefault(u, set()).add(d)
        des_to_uid.setdefault(d, set()).add(u)
    expected_des_set = {v["liveDesignator"] for v in spec_to_live.values()}
    page_uids = {v["uniqueId"] for v in spec_to_live.values()}
    uid_mapped_des = set()
    missing_uids_in_protel = []
    for u in sorted(page_uids):
        if u not in uid_to_des or not uid_to_des[u]:
            missing_uids_in_protel.append(u)
        else:
            uid_mapped_des |= uid_to_des[u]
    unique_id_des_match = (not missing_uids_in_protel) and (uid_mapped_des == expected_des_set)

    # Page pins = pins in Protel2 whose designator belongs to one of this page's Unique IDs
    page_des_set = uid_mapped_des if uid_mapped_des else expected_des_set
    page_nets = {}
    nonpage_on_same_net = {}
    for nn, ms in nets.items():
        pms = {m for m in ms if m[0] in page_des_set}
        if pms:
            page_nets[nn] = pms
        npm = {m for m in ms if m[0] not in page_des_set}
        if pms and npm:
            nonpage_on_same_net[nn] = sorted(_fmt(m) for m in npm)[:20]

    expected_members_by_net = {}
    all_expected_live_pins = set()
    src_group_of_live_pin = {}
    for net in circuit["nets"]:
        live_pins = to_live_pins(net["members"])
        expected_members_by_net[net["id"]] = live_pins
        all_expected_live_pins |= live_pins
        for lp in live_pins:
            src_group_of_live_pin[_fmt(lp)] = net["id"]

    nc_spec = []
    for item in circuit.get("nc") or []:
        p = item["pin"] if isinstance(item, dict) else str(item)
        sid, _, pn = p.partition(".")
        ldes = spec_to_live[sid]["liveDesignator"]
        nc_spec.append((ldes, pn))

    net_checks = []
    live_name_for_src = {}
    for net in circuit["nets"]:
        nn_id = net["id"]
        exp_set = expected_members_by_net[nn_id]
        cand_names = [name for name, ms in page_nets.items() if exp_set & ms]
        rows_ok = len(cand_names) == 1
        act_set = set()
        missing = sorted(_fmt(m) for m in (exp_set - act_set))
        extra = sorted(_fmt(m) for m in (act_set - exp_set))
        chosen = cand_names[0] if len(cand_names) == 1 else None
        union_act = set()
        for cn in cand_names:
            union_act |= set(page_nets[cn])
        act_set = set(page_nets[chosen]) if chosen is not None else union_act
        missing = sorted(_fmt(m) for m in (exp_set - union_act))
        extra = sorted(_fmt(m) for m in (union_act - exp_set))
        if chosen is not None:
            rows_ok = rows_ok and (not missing) and (not extra)
            live_name_for_src[nn_id] = chosen
        # rows_ok already False when len(cand_names) != 1 (split across nets or absent)
        rows = []
        for m in sorted(exp_set):
            s_pin = None
            for sm in net["members"]:
                ssid, _, spn = sm.partition(".")
                if spec_to_live[ssid]["liveDesignator"] == m[0] and spn == m[1]:
                    s_pin = sm
                    break
            rows.append({"specPin": s_pin, "livePin": _fmt(m), "inExpectedNetBlock": m in act_set, "inOnlyThisNetOnPage": sum(1 for ms in page_nets.values() if m in ms) == 1})
        net_checks.append({
            "srcNet": nn_id, "srcNetClass": net.get("class"),
            "expectedLiveGroup": sorted(_fmt(m) for m in exp_set),
            "candidateLiveNetNames": sorted(cand_names),
            "liveNetName": chosen,
            "pageMembersOnChosenNet": sorted(_fmt(m) for m in act_set),
            "missingOnPage": missing, "extraOnPage": extra,
            "namedNetExactMatch": (chosen == nn_id) if net.get("class") in ("power", "gnd") else None,
            "nonPageMembersOnSameProtelNet": nonpage_on_same_net.get(chosen or "", []),
            "ok": bool(rows_ok),
            "pins": rows,
        })
        if net.get("class") in ("power", "gnd") and chosen is not None and chosen != nn_id:
            net_checks[-1]["ok"] = False
            notes.append(f"flag net {nn_id} landed under Protel2 net name {chosen} instead of {nn_id}")

    pin_to_names = defaultdict(set)
    for name, ms in page_nets.items():
        for m in ms:
            pin_to_names[m].add(name)
    multi_net_pins = sorted(
        [{"pin": _fmt(m), "nets": sorted(ns)} for m, ns in pin_to_names.items() if len(ns) > 1 and _fmt(m) in src_group_of_live_pin],
        key=lambda r: r["pin"],
    )
    unwired_expected = sorted(_fmt(m) for m in all_expected_live_pins if m not in pin_to_names)
    nc_rows = []
    for m in nc_spec:
        ns = sorted(pin_to_names.get(m, []))
        solo = (not ns) or all(len(page_nets[nn]) <= 1 for nn in ns)
        nc_rows.append({"livePin": _fmt(m), "nets": ns, "ok": solo})

    distinct_live_groups = len({c["liveNetName"] for c in net_checks if c["liveNetName"] is not None})
    distinct_expected_groups = len({frozenset(v) for v in expected_members_by_net.values() if v})
    partition_distinct = (distinct_live_groups == distinct_expected_groups)

    all_nets_ok = all(c["ok"] for c in net_checks)
    ok = bool(all_nets_ok and unique_id_des_match and not multi_net_pins and not unwired_expected
              and all(r["ok"] for r in nc_rows) and partition_distinct)

    flat_pin_rows = []
    for c in net_checks:
        for r in c["pins"]:
            flat_pin_rows.append({
                "specPin": r["specPin"], "livePin": r["livePin"], "srcNet": c["srcNet"],
                "protelNetName": c["liveNetName"], "expectedLiveGroup": c["expectedLiveGroup"],
                "partitionOK": bool(r["inExpectedNetBlock"] and r["inOnlyThisNetOnPage"] and c["ok"]),
            })

    return {
        "mode": mode,
        "ok": ok,
        "notes": notes,
        "protelSha256": hashlib.sha256(protel_text.encode("utf-8")).hexdigest(),
        "protelTotalComponentBlocks": len(comps),
        "protelTotalNetBlocks": len(nets),
        "pageComponentCountExpected": len(expected_des_set),
        "uniqueIdDesMatch": unique_id_des_match,
        "uidMappedDesignators": sorted(uid_mapped_des),
        "missingUniqueIdsInProtel": missing_uids_in_protel,
        "netCountExpected": len(net_checks),
        "netCountOK": sum(1 for c in net_checks if c["ok"]),
        "pinCountExpected": len(all_expected_live_pins),
        "pinPartitionAllOK": sum(1 for r in flat_pin_rows if r["partitionOK"]),
        "netChecks": net_checks,
        "pinRows": flat_pin_rows,
        "distinctLiveGroups": distinct_live_groups,
        "distinctExpectedGroups": distinct_expected_groups,
        "partitionDistinct": partition_distinct,
        "multiNetPins": multi_net_pins,
        "unwiredExpectedPins": unwired_expected,
        "ncTotal": len(nc_rows), "ncOK": sum(1 for r in nc_rows if r["ok"]),
        "ncBad": [r for r in nc_rows if not r["ok"]],
        "ncRows": nc_rows,
        "nonPageMembersOnSameProtelNets": nonpage_on_same_net,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["clean", "tamper-expect", "tamper-protel"], default="clean")
    ap.add_argument("--protel2", required=True)
    ap.add_argument("--circuit", required=True)
    ap.add_argument("--mapping", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    protel_text = Path(args.protel2).read_text(encoding="utf-8")
    circuit = json.loads(Path(args.circuit).read_text(encoding="utf-8"))
    mapping = json.loads(Path(args.mapping).read_text(encoding="utf-8"))
    res = run_audit(circuit, protel_text, mapping, args.mode)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{args.mode}: ok={str(res['ok']).lower()} netsOK={res['netCountOK']}/{res['netCountExpected']} pinsPartitionOK={res['pinPartitionAllOK']}/{res['pinCountExpected']} uniqueIdDesMatch={res['uniqueIdDesMatch']} multiNetPins={len(res['multiNetPins'])} unwired={len(res['unwiredExpectedPins'])} ncOK={res['ncOK']}/{res['ncTotal']}")
    sys.exit(0 if res["ok"] else 1)


if __name__ == "__main__":
    main()
