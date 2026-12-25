# -*- coding: utf-8 -*-
"""Run isolated reference easyedatool matrix for ref-calib-1226 (bing).

Reads tracked source circuits + design-intent + baseline manifest.
Writes ALL TOML / engineering projects to gitignored .tmp_ref_calib/runs/.
Writes metrics JSON + selected render PNGs to tracked docs/verification/ref-calib-1226/.
Never invokes lib pull or any network command; never touches host EDA or /test v4.
"""
from __future__ import annotations
import json, os, shutil, subprocess, time, sys
from pathlib import Path

ROOT = Path("E:/boardwise")
sys.path.insert(0, str(ROOT / "docs/verification/ref-calib-1226/scripts"))
import ref_measure  # noqa: E402

OUTDOC = ROOT / "docs/verification/ref-calib-1226"
WORK = ROOT / ".tmp_ref_calib"
LIB = WORK / "lib"
LOGS = WORK / "logs"
RUNS = WORK / "runs"
RENDERS = OUTDOC / "renders"
METRICS = OUTDOC / "metrics"
for d in (LOGS, RUNS, RENDERS, METRICS): d.mkdir(parents=True, exist_ok=True)

EXE = r"D:\dsh\pcbclitool-re\tool\easyedatool\bin\easyedatool.exe"
MANIFEST = json.loads((OUTDOC / "baseline/manifest.json").read_text(encoding="utf-8"))

CASE_TO_BWPRES = {
    "ldo": ROOT / "evidence/sch-parity-1220/modules/exact_run/inputs/ldo/presentation.json",
    "mcu": ROOT / "evidence/sch-parity-1220/modules/exact_run/inputs/mcu/presentation.json",
    "opto_common": ROOT / "evidence/sch-parity-1220/modules/exact_run/inputs/opto/presentation.json",
    "opto_iso": ROOT / "docs/verification/parity-isolated-opto-1223/inputs/presentation.json",
    "flyback": ROOT / "evidence/sch-parity-1220/modules/exact_run/inputs/flyback/presentation.json",
}
CASE_PROJ_NAME = {
    "ldo": "CalLdo", "mcu": "CalMcu", "opto_common": "CalOptoCommon",
    "opto_iso": "CalOptoIso", "flyback": "CalFlyback",
}

# Self-built terminal symbol for opto_iso J1/J2 (2 pins, 3.96mm pitch, ic=true)
SELF_SYM_NAME = "TERM2P_396_SELF"
SELF_FP_NAME = "FP_TERM2P_396_SELF"

def build_toml(case, blocks_spec, lib_lcsc_map, part_overrides=None):
    info = MANIFEST["cases"][case]
    sc = json.loads((ROOT / info["sourceCircuitPath"]).read_text(encoding="utf-8"))
    part_ov = part_overrides or {}
    part_block = {}
    block_lines = []
    for bi, b in enumerate(blocks_spec):
        name, title, parts = b["name"], b["title"], b["parts"]
        # non-overlapping generous PCB regions inside [0,0,300,220] board
        col = bi % 3; row = bi // 3
        x0 = 5 + col * 98; y0 = 5 + row * 70
        reg = [x0, y0, x0 + 92, y0 + 64]
        block_lines += ["[[blocks]]", f'name = {json.dumps(name, ensure_ascii=False)}',
                        f'title = {json.dumps(title, ensure_ascii=False)}',
                        f"regions = [[{reg[0]}, {reg[1]}, {reg[2]}, {reg[3]}]]", ""]
        for r in parts: part_block[r] = name
    # Any part not in blocks_spec (defensive) -> first block
    default_block = blocks_spec[0]["name"]
    power = sorted({n["id"] for n in sc["nets"] if n.get("class") == "power"})
    ground = sorted({n["id"] for n in sc["nets"] if n.get("class") == "gnd"})
    lines = [
        "[project]",
        f'name = "{CASE_PROJ_NAME[case]}"',
        'time = "2026-01-01 00:00:00"',
        '',
        "[board]",
        "outline = [[0, 0], [300, 0], [300, 220], [0, 220]]",
        '',
        "[schematic]",
        'layout = "pages"',
        "power = [" + ", ".join(json.dumps(x) for x in power) + "]",
        "ground = [" + ", ".join(json.dumps(x) for x in ground) + "]",
        '',
    ]
    lines.extend(block_lines)
    # self-built symbols / footprints used
    used_self = set()
    for pt in sc["parts"]:
        lc = part_ov.get(pt["id"], lib_lcsc_map.get(pt["id"]))
        if isinstance(lc, str) and lc.startswith("SELF:"): used_self.add(lc.split(":", 1)[1])
    for sk in sorted(used_self):
        sd = MANIFEST["selfBuiltSymbols"][sk]
        lines += ["[[symbols]]", f'name = "{sd["name"]}"', f'designator = "{sd["designator"]}"', 'ic = true',
                  "pins = [" + ", ".join("[" + ", ".join([json.dumps(p[0]), json.dumps(p[1]), str(p[2]), str(p[3]), str(p[4])]) + "]" for p in sd["pins"]) + "]", ""]
        fp = sd["footprint"]
        lines += ["[[footprints]]", f'name = "{fp["name"]}"', f'designator = "{fp["designator"]}"',
                  "pads = [" + ", ".join("[" + ", ".join(json.dumps(v) if isinstance(v, str) else str(v) for v in p) + "]" for p in fp["pads"]) + "]",
                  "outline = [" + ", ".join(str(v) for v in fp["outline"]) + "]", ""]
    part_nets = {p["id"]: {} for p in sc["parts"]}
    for n in sc["nets"]:
        for m in n.get("members", []):
            r, pn = m.split(".", 1)
            part_nets[r][str(pn)] = n["id"]
    for pt in sc["parts"]:
        r = pt["id"]
        lc = part_ov.get(r, lib_lcsc_map.get(r))
        lines += ["[[parts]]", f'ref = "{r}"']
        if isinstance(lc, str) and lc.startswith("SELF:"):
            sd = MANIFEST["selfBuiltSymbols"][lc.split(":", 1)[1]]
            lines += [f'sym = "{sd["name"]}"', f'fp = "{sd["footprint"]["name"]}"']
        else:
            lines.append(f'lcsc = "{lc}"')
        val = pt.get("value") or ""
        lines.append(f'value = {json.dumps(val, ensure_ascii=False)}')
        nets = part_nets[r]
        nets_s = "{ " + ", ".join(f'"{k}" = "{v}"' for k, v in sorted(nets.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 999)) + " }"
        lines.append("nets = " + nets_s)
        lines.append(f'group = "{part_block.get(r, default_block)}"')
        lines.append("")
    return "\n".join(lines) + "\n", sc, blocks_spec

def blocks_from_presentation(case, mode="islands"):
    sc_path = Path(MANIFEST["cases"][case]["sourceCircuitPath"])
    sc = json.loads((ROOT / sc_path).read_text(encoding="utf-8"))
    all_ids = [p["id"] for p in sc["parts"]]
    pp = CASE_TO_BWPRES[case]
    if not pp.exists():
        return [{"name": "B0", "title": case, "parts": all_ids}]
    pres = json.loads(pp.read_text(encoding="utf-8"))
    items = pres.get("islands" if mode == "islands" else "modules", [])
    if not items:
        return [{"name": "B0", "title": case, "parts": all_ids}]
    out = []
    for i, it in enumerate(items):
        ps = list(it.get("parts") or [])
        ps = [p for p in ps if p in all_ids]
        if not ps: continue
        nm = str(it.get("id") or it.get("name") or f"B{i}").replace(" ", "_")
        out.append({"name": nm, "title": f"{it.get('role', mode)}: {nm}", "parts": ps})
    covered = {p for b in out for p in b["parts"]}
    missing = [p for p in all_ids if p not in covered]
    if missing: out[0]["parts"].extend(missing)
    # dedupe within each block preserving order
    for b in out: b["parts"] = list(dict.fromkeys(b["parts"]))
    return out

# Prepare isolated corrected-designator library copy for flyback pages_dq_erc arm ONLY
def prepare_dq_lib():
    dq = WORK / "lib_dq"
    if dq.exists():
        # remove by recycle bin? Instead do not delete; overwrite targeted files in place after verifying base copy
        pass
    else:
        shutil.copytree(LIB, dq, ignore=shutil.ignore_patterns("3d", "preview", "_lcsc", "render*"))
    # Load symbol->json mapping from part.toml
    changes = []
    # symbol names known: 749118105 (T?), 4N60 (U? -> Q?), 220UF_25V-SMT (U? -> C?)
    targets = [
        ("749118105.json", "T?", "U?", "T1 transformer core symbol treated as core (isolated control only)"),
        ("4N60.json", "U?", "Q?", "Q1 NMOS library symbol designator prefix metadata corrected U?->Q?"),
        ("220UF_25V-SMT.json", "U?", "C?", "C11 electrolytic capacitor library symbol designator prefix metadata corrected U?->C?"),
    ]
    for fn, exp_old, new, note in targets:
        f = dq / "symbols" / fn
        data = json.loads(f.read_text(encoding="utf-8"))
        old = data.get("designator")
        data["designator"] = new
        # also update symbolDoc Designator ATTR value so any reader sees consistent designator prefix
        new_doc = []
        for ln in data.get("symbolDoc", []):
            a, _, b = ln.partition("||")
            b = b[:-1] if b.endswith("|") else b
            meta = json.loads(a)
            if meta.get("type") == "ATTR":
                pay = json.loads(b) if b.strip() else {}
                if pay.get("key") == "Designator":
                    pay["value"] = new
                    ln = a + "||" + json.dumps(pay, ensure_ascii=False) + "|"
            new_doc.append(ln)
        if "symbolDoc" in data: data["symbolDoc"] = new_doc
        f.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        changes.append({"file": f"symbols/{fn}", "field": "designator", "before": old, "after": new, "note": note,
                        "symbolDocDesignatorAttrAlsoUpdated": True})
    (METRICS / "flyback_dq_library_delta.json").write_bytes((json.dumps({
        "note": "Control arm only: isolated copy .tmp_ref_calib/lib_dq; stock .tmp_ref_calib/lib untouched. Only designator prefix metadata of 3 symbols changed to match intended core/passive roles.",
        "changes": changes,
    }, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    return dq

def run_cmd(env, log_name, args, cwd, timeout=90):
    cmd = [EXE] + args
    t0 = time.time()
    try:
        p = subprocess.run(cmd, env=env, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        rc, so, se = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        rc, so, se = -999, "", "TIMEOUT after %ss" % timeout
    dt = round(time.time() - t0, 4)
    (LOGS / f"{log_name}.txt").write_text(f"$ {cmd}\nexit={rc} elapsed={dt}s\n--- stdout ---\n{so}\n--- stderr ---\n{se}\n", encoding="utf-8", newline="\n")
    return rc, dt, so, se

def copy_renders(case, arm, out_dir, log_stem):
    # find generated pngs in out_dir parent or logs matching stem
    copied = []
    cands = sorted(LOGS.glob(f"{log_stem}*.png"))
    for i, png in enumerate(cands):
        dst = RENDERS / f"{case}__{arm}__{png.name}"
        shutil.copy2(png, dst)
        copied.append(str(dst.relative_to(ROOT)))
    return copied

def main():
    receipt = {"exe": EXE, "matrix": [], "startedAt": time.time()}
    lib_lcsc_base = MANIFEST["symbolLcscMap"]
    # Build per-case part lcsc map directly from manifest cases.*.partLcsc (already part-specific)
    lib_dq = prepare_dq_lib()
    jobs = []
    for case in ["ldo", "mcu", "opto_common", "opto_iso", "flyback"]:
        blk = blocks_from_presentation(case, "islands")
        for arm, extra_gen, extra_desc in (
            ("pages_erc", [], "pages default with ERC on"),
            ("pages_nodrc", ["--no-drc"], "pages with --no-drc"),
            ("buildpy_erc", ["--layout", "build.py"], "build.py layout with ERC on"),
        ):
            jobs.append({"case": case, "arm": arm, "blocks": blk, "extra_gen": extra_gen, "desc": extra_desc,
                         "lib": LIB, "partOverrides": {}, "blockMode": "islands"})
    # flyback extra arms
    jobs.append({"case": "flyback", "arm": "pages_1blk_erc", "blocks": blocks_from_presentation("flyback", "modules"),
                 "extra_gen": [], "desc": "pages default, blocks from modules (single flyback module)", "lib": LIB, "partOverrides": {}, "blockMode": "modules"})
    jobs.append({"case": "flyback", "arm": "pages_dq_erc", "blocks": blocks_from_presentation("flyback", "islands"),
                 "extra_gen": [], "desc": "pages default, isolated lib_dq designator-prefix metadata control arm", "lib": lib_dq, "partOverrides": {}, "blockMode": "islands_dq"})

    for job in jobs:
        case, arm = job["case"], job["arm"]
        tag = f"{case}__{arm}"
        tdir = WORK / "toml"
        tdir.mkdir(parents=True, exist_ok=True)
        toml_text, sc, bspec = build_toml(case, job["blocks"], MANIFEST["cases"][case]["partLcsc"], job["partOverrides"])
        toml_path = tdir / f"{tag}.toml"
        toml_path.write_bytes(toml_text.encode("utf-8"))
        # byte-level sanity: LF only, no BOM, no CR
        raw_t = toml_path.read_bytes()
        assert b"\r" not in raw_t and not raw_t.startswith(b"\xef\xbb\xbf")
        out_dir = RUNS / case / arm
        env = dict(os.environ)
        env["EASYEDATOOL_LIB"] = str(job["lib"])
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        # Note: --no-drc and --layout are gen subcommand flags
        gen_args = ["gen", str(toml_path), "--out", str(out_dir), "--no-pour"] + job["extra_gen"]
        rc_g, dt_g, so_g, se_g = run_cmd(env, f"{tag}__gen", gen_args, WORK)
        rec = {
            "case": case, "arm": arm, "desc": job["desc"], "blockMode": job["blockMode"],
            "blocks": job["blocks"],
            "tomlPathLocal": str(toml_path.relative_to(ROOT)),
            "tomlSha256": __import__("hashlib").sha256(raw_t).hexdigest(),
            "libDir": str(job["lib"]),
            "genCommand": [EXE] + gen_args, "genReturncode": rc_g, "genElapsedS": dt_g,
            "genStdout": so_g, "genStderr": se_g,
            "subcommands": {},
        }
        print(f"[{tag}] gen rc={rc_g} {dt_g}s", flush=True)
        esch_files = list(out_dir.rglob("*.esch2")) if out_dir.exists() else []
        if rc_g == 0 and esch_files:
            for sname, sargs in (
                ("check", ["check", str(out_dir), "--json", str(LOGS / f"{tag}__check.json")]),
                ("erc", ["erc", str(out_dir), "--top", "0", "--json", str(LOGS / f"{tag}__erc.json")]),
                ("erc_pins", ["erc", str(out_dir), "--pins", "--top", "0", "--json", str(LOGS / f"{tag}__ercpins.json")]),
                ("hookup", ["hookup", str(out_dir)]),
                ("pads", ["pads", str(out_dir)]),
            ):
                r_rc, r_dt, r_so, r_se = run_cmd(env, f"{tag}__{sname}", sargs, WORK)
                rec["subcommands"][sname] = {"rc": r_rc, "elapsedS": r_dt, "stdout": r_so[-3000:], "stderr": r_se[-1000:]}
            # render sch: --out into LOGS first, then copy png(s)
            render_target = LOGS / f"{tag}__render.png"
            r_rc, r_dt, r_so, r_se = run_cmd(env, f"{tag}__render", ["render", str(out_dir), "--view", "sch", "-o", str(render_target)], WORK)
            rec["subcommands"]["render"] = {"rc": r_rc, "elapsedS": r_dt, "stdout": r_so[-1500:], "stderr": r_se[-800:]}
            rec["renderPngs"] = copy_renders(case, arm, out_dir, f"{tag}__render")
            # measure (skip NC1/NC3 deep recompute duplicates? keep full measure with NC, fast ~1-2s)
            pads_stdout = rec["subcommands"]["pads"]["stdout"] if rec["subcommands"]["pads"]["rc"] == 0 else None
            # Note: pads_stdout was sliced to [-3000:] above which truncates MCU 64 pins CSV! Re-read full pads from log file
            full_pads_log = (LOGS / f"{tag}__pads.txt").read_text(encoding="utf-8")
            full_pads = full_pads_log.split("--- stdout ---\n", 1)[-1].split("\n--- stderr ---", 1)[0]
            m = ref_measure.measure_run(out_dir, ROOT / MANIFEST["cases"][case]["sourceCircuitPath"],
                                        pads_stdout=full_pads if pads_stdout is not None else None, run_negative=True)
            (METRICS / f"{tag}__measure.json").write_bytes((json.dumps(m, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
            rec["measureSummary"] = {
                "pageCount": m.get("pageCount"), "partCountSum": sum(p["partCount"] for p in m.get("pages", [])),
                "partitionExactGlobal": m.get("partitionExactGlobal"),
                "exactElectricalNets": f"{m.get('exactElectricalNetCount')}/{m.get('expectedNetCount')}",
                "exactCopperOnlyNets": m.get("exactCopperOnlyNetCount"),
                "shortedNetPairsCount": m.get("shortedNetPairsCount"),
                "expectedPinCount": m.get("expectedPinCount"),
                "unmentionedPinCount": m.get("unmentionedPinCount"),
                "unmentionedPinsTiedToMentionedNet": m.get("unmentionedPinsTiedToMentionedNet"),
                "s22PassOverScope": f"{m.get('s22', {}).get('pass')}/{m.get('s22', {}).get('mentionedWiredPinScope')}",
                "missingExpectedPinsOnSymbolCount": len(m.get("missingExpectedPinsOnSymbol", [])),
                "allNegativeControlsCaught": all(v.get("caught") for v in m.get("negativeControls", {}).values()),
                "padsVsSourceMatch": (m.get("referenceOwnPadsCrossCheck") or {}).get("referenceOwnNetVsSourceMatchCount"),
                "padsVsSourceCompared": (m.get("referenceOwnPadsCrossCheck") or {}).get("sourceMentionedPinsCompared"),
                "ourPartitionEqualsPadsPartition": (m.get("referenceOwnPadsCrossCheck") or {}).get("ourGeometricElectricalPartitionEqualsPadsNetPartition"),
                "hiddenDesignatorSum": sum(p["hiddenDesignatorCount"] for p in m.get("pages", [])),
                "crossNetStrictCrossings": m.get("geometry", {}).get("crossNetStrictCrossings"),
                "wireBodyInteriorIntersections": m.get("geometry", {}).get("wireBodyInteriorIntersections"),
                "textTextEstimatedOverlapCount": m.get("geometry", {}).get("textTextEstimatedOverlapCount"),
                "titleBlockViolationsSum": sum(m.get("geometry", {}).get(k, 0) for k in ("titleBlockKeepoutPinIntrusions", "titleBlockKeepoutSegmentIntrusions", "titleBlockKeepoutTextIntrusions")),
            }
            print(f"  summary: {json.dumps(rec['measureSummary'], ensure_ascii=False)}", flush=True)
        receipt["matrix"].append(rec)
        # save partial receipt each iteration for crash resilience
        (METRICS / "reference_run_receipts.json").write_bytes((json.dumps(receipt, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    receipt["finishedAt"] = time.time()
    (METRICS / "reference_run_receipts.json").write_bytes((json.dumps(receipt, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print("MATRIX DONE, arms:", len(receipt["matrix"]))

if __name__ == "__main__":
    main()
