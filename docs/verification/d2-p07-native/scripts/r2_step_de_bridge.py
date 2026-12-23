#!/usr/bin/env python3
"""Step D/E bridge part for d2-p07-r2. Run ONLY under bridge-real lock."""
import argparse, asyncio, base64, hashlib, json, math, os, subprocess, sys, time
from pathlib import Path
os.environ["BOARDWISE_NO_AUTO_DAEMON"] = "1"
WT = Path(r"E:/boardwise/.tmp_wt/d2-p07-r2")
MAIN = Path(r"E:/boardwise")
PY = r"E:/boardwise/.venv/Scripts/python.exe"
TRACK = WT / "docs/verification/d2-p07-native"
INPUTS = TRACK / "inputs"
LOCAL = MAIN / "evidence/d2-p07-native"
ALLOWED_TEST_PAGE = "2e2aa107ff1f4ba7"
EXPECTED_PROJECT_UUID = "1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b"
EXPECTED_PROJECT_NAMES = ("/test v4", "test v4")
FORBIDDEN_PAGE_UUIDS = frozenset({
    "d87d88fe7344edee", "ebcec80076a7659e", "a421cf35fc570343", "e324a56e98e5a653",
    "4de22e20fbe52bcb", "d67cc69a7e0c0a1e", "77e062b7f4aa9113", "e8516dcaf2bf1d34",
    "ae45e482ff90bcee", "e980ada0cfac9755", "4b4a637a79066b0d",
})
assert ALLOWED_TEST_PAGE not in FORBIDDEN_PAGE_UUIDS
assert len(FORBIDDEN_PAGE_UUIDS) == 11
sys.path.insert(0, str(WT / "src"))
from boardwise import cli as bwcli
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
def sha(b): return hashlib.sha256(b).hexdigest()
def geometry_census(snap):
    parts = [c for c in (snap.get("components") or []) if (c.get("state") or {}).get("ComponentType") == "part"]
    flags = [c for c in (snap.get("components") or []) if (c.get("state") or {}).get("ComponentType") == "netflag"]
    return {"parts": len(parts), "wires": len(snap.get("wires") or []), "flags": len(flags)}
def run_cli(args, timeout=300, log_name=None):
    env = dict(os.environ, PYTHONPATH=str(WT / "src"), BOARDWISE_NO_AUTO_DAEMON="1")
    env.pop("BOARDWISE_WRITE_PROJECTS", None)
    p = subprocess.run([PY, "-B", "-m", "boardwise.cli"] + [str(a) for a in args], cwd=str(WT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if log_name: (LOCAL / log_name).write_text("STDOUT:\n" + (p.stdout or "") + "\nSTDERR:\n" + (p.stderr or ""), encoding="utf-8")
    return p.returncode, p.stdout or "", p.stderr or ""

async def focus_allowed(client):
    assert ALLOWED_TEST_PAGE not in FORBIDDEN_PAGE_UUIDS
    await client.call("doc.open", {"uuid": ALLOWED_TEST_PAGE})
    deadline = time.time() + 25.0
    while time.time() < deadline:
        ident = await client.call("sys.identity", {})
        fp = ident.get("focusedProject") or {}
        ad = ident.get("activeDocument") or {}
        if ad.get("uuid") == ALLOWED_TEST_PAGE and ident.get("consistent") is True and fp.get("projectUuid") == EXPECTED_PROJECT_UUID and fp.get("name") in EXPECTED_PROJECT_NAMES:
            await asyncio.sleep(1.2)
            ident2 = await client.call("sys.identity", {})
            ad2 = ident2.get("activeDocument") or {}; fp2 = ident2.get("focusedProject") or {}
            if ad2.get("uuid") == ALLOWED_TEST_PAGE and ident2.get("consistent") is True and fp2.get("projectUuid") == EXPECTED_PROJECT_UUID:
                return ident2
        await asyncio.sleep(0.3)
    raise RuntimeError("focus did not settle on ALLOWED_TEST_PAGE")

async def main():
    gate = json.loads((TRACK / "r2_offline_gate_check.json").read_text(encoding="utf-8"))
    assert gate.get("ok") is True, "offline gate not ok; refusing plan/apply"
    sel_idx = int(gate["selectedCandidateIndex"])
    circuit_raw = json.loads((INPUTS / "circuit.json").read_text(encoding="utf-8"))
    out = {"ok": False, "pageUuid": ALLOWED_TEST_PAGE, "forceUsed": False, "startedAt": time.time()}
    BridgeClient, BridgeError, port, token = bwcli._open_cli(argparse.Namespace(port=61190))
    assert port == 61190
    client = await BridgeClient.open(bwcli._bridge_uri(port), token, "cli", client="boardwise-cli")
    try:
        ident0 = await client.call("sys.identity", {})
        dl0 = await client.call("doc.list", {})
        fp0 = ident0.get("focusedProject") or {}
        assert fp0.get("name") in EXPECTED_PROJECT_NAMES and fp0.get("projectUuid") == EXPECTED_PROJECT_UUID and ident0.get("consistent") is True
        docs0 = {d.get("uuid") for d in (dl0.get("documents") or []) if d.get("type") == "page"}
        assert FORBIDDEN_PAGE_UUIDS.issubset(docs0) and ALLOWED_TEST_PAGE in docs0
        exp_before = await client.call("sys.get_project_file", {"fileType": "epro2"})
        eb_bytes = bwcli._archive_bytes(exp_before, "sys.get_project_file")
        (LOCAL / "r2_export_before_apply.epro2").write_bytes(eb_bytes)
        out["exportBeforeApplySha256"] = sha(eb_bytes)

        ident_pre = await focus_allowed(client)
        out["identityBeforePlan"] = {"activeUuid": (ident_pre.get("activeDocument") or {}).get("uuid"), "consistent": ident_pre.get("consistent")}
        geo_pre = await client.call("sch.geometry", {"bboxIds": []})
        census_pre = geometry_census(geo_pre)
        out["censusBeforePlanLiveGeometry"] = census_pre
        assert census_pre == {"parts": 0, "wires": 0, "flags": 0}, f"page not empty before plan/apply: {census_pre}"

        # draw plan
        help_rc, help_out, _ = run_cli(["draw", "plan", "--help"], timeout=30)
        out_flag = "--out" if "--out" in help_out else "-o"
        plan_path = TRACK / "r2_plan.json"
        plan_res_local = LOCAL / "r2_plan_result.json"
        lcsc_args = []
        for p in circuit_raw["parts"]:
            if p.get("lcsc"): lcsc_args += ["--lcsc", f"{p["id"]}={p["lcsc"]}"]
        cmd_plan = ["draw", "plan", "--circuit", str(INPUTS / "circuit.json"), "--presentation", str(INPUTS / "presentation.json"),
                    "--profiles", str(INPUTS / "profiles.json"), "--preflight", str(TRACK / "r2_preflight.json"),
                    "--candidate", str(sel_idx), "--page", ALLOWED_TEST_PAGE, "--project", "test v4"] + lcsc_args + [out_flag, str(plan_path), "--json", str(plan_res_local)]
        rc_pl, out_pl, err_pl = run_cli(cmd_plan, timeout=300, log_name="r2_plan_cli.log")
        pr = json.loads(plan_res_local.read_text(encoding="utf-8")) if plan_res_local.exists() else {}
        plan_obj = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.exists() else {}
        tpage = (plan_obj.get("target") or {}).get("pageUuid")
        plan_sum = {"argv": ["boardwise"] + cmd_plan, "exitCode": rc_pl, "ok": pr.get("ok"), "planTargetPageUuid": tpage,
                    "partCount": len((plan_obj.get("change") or {}).get("parts") or []),
                    "wireCount": len((plan_obj.get("change") or {}).get("wires") or []),
                    "flagCount": len((plan_obj.get("change") or {}).get("flags") or []),
                    "attributeMoveCount": len((plan_obj.get("change") or {}).get("attributeMoves") or []),
                    "stdoutTail": out_pl[-1200:], "stderrTail": err_pl[-400:]}
        write_json(TRACK / "r2_plan_summary.json", plan_sum)
        out["plan"] = plan_sum
        assert rc_pl == 0 and pr.get("ok") is True and tpage == ALLOWED_TEST_PAGE, f"draw plan failed: {plan_sum}"
        assert tpage not in FORBIDDEN_PAGE_UUIDS

        # draw apply (no --force)
        ident_ap = await focus_allowed(client)
        dl_ap = await client.call("doc.list", {})
        assert ((dl_ap.get("active") or {}).get("uuid") == ALLOWED_TEST_PAGE)
        render_apply_png = LOCAL / "p07_r2_apply_render.png"
        apply_raw_path = LOCAL / "r2_apply_raw.json"
        cmd_ap = ["draw", "apply", str(plan_path), "--page", ALLOWED_TEST_PAGE,
                  "--circuit", str(INPUTS / "circuit.json"), "--presentation", str(INPUTS / "presentation.json"),
                  "--profiles", str(INPUTS / "profiles.json"), "--project", "test v4",
                  "--render", str(render_apply_png), "--json", str(apply_raw_path)]
        rc_a, out_a, err_a = run_cli(cmd_ap, timeout=400, log_name="r2_apply_cli.log")
        ar = json.loads(apply_raw_path.read_text(encoding="utf-8")) if apply_raw_path.exists() else {}
        v_block = ar.get("verification") or {}; save_block = ar.get("save") or {}; f_block = ar.get("findings") or {}
        ap_sum = {"argv": ["boardwise"] + cmd_ap + ["(no --force)"], "processExitCode": rc_a, "exitCode": ar.get("exitCode", rc_a),
                  "ok": ar.get("ok"), "outcome": ar.get("outcome"), "reason": str(ar.get("reason") or ""),
                  "verificationOk": v_block.get("ok"), "saveOk": save_block.get("ok"), "save": save_block,
                  "newBySeverity": f_block.get("newBySeverity"), "forcedWarns": f_block.get("forcedWarns"),
                  "applyRenderPngSha256": sha(render_apply_png.read_bytes()) if render_apply_png.exists() else None,
                  "consoleTail": out_a[-1800:], "stderrTail": err_a[-500:]}
        write_json(TRACK / "r2_apply_summary.json", ap_sum)
        out["apply"] = ap_sum
        assert rc_a == 0 and ar.get("ok") is True and ar.get("outcome") == "applied", f"apply failed: {json.dumps(ap_sum)[:800]}"
        assert v_block.get("ok") is True, "apply verification.ok != True"
        assert save_block.get("ok") is True, "apply save.ok != True"

        # post-save refocus + identity + 1.2s settle inside focus_allowed
        ident_post = await focus_allowed(client)
        out["identityAfterSave"] = {"activeUuid": (ident_post.get("activeDocument") or {}).get("uuid"), "consistent": ident_post.get("consistent"), "projectUuid": ((ident_post.get("focusedProject") or {}).get("projectUuid"))}

        geo0 = await client.call("sch.geometry", {"bboxIds": []})
        comp_ids = [c["primitiveId"] for c in (geo0.get("components") or []) if c.get("primitiveId")]
        snap = await client.call("sch.geometry", {"bboxIds": comp_ids})
        write_json(LOCAL / "r2_lint_snapshot.json", snap)
        parts_live = [cc for cc in (snap.get("components") or []) if (cc.get("state") or {}).get("ComponentType") == "part"]
        flags_live = [cc for cc in (snap.get("components") or []) if (cc.get("state") or {}).get("ComponentType") == "netflag"]
        out["censusAfterApplyLiveGeometry"] = geometry_census(snap)
        assert len(parts_live) == 3, f"expected 3 live parts on page, found {len(parts_live)}"
        part_bb = {}
        for cc in parts_live:
            b = (snap.get("bboxes") or {}).get(cc["primitiveId"])
            if b: part_bb[cc["primitiveId"]] = b
        write_json(LOCAL / "r2_lint_bodies.json", {"bboxes": part_bb})

        plan_parts = plan_obj["change"]["parts"]
        used_idx = set(); spec_to_live = {}
        for pp in plan_parts:
            best_j = None; best_d = None
            for j, lc in enumerate(parts_live):
                if j in used_idx: continue
                st = lc.get("state") or {}
                d = math.hypot(float(st.get("X") - pp["x"]), float(st.get("Y") - pp["y"]))
                if best_d is None or d < best_d: best_d, best_j = d, j
            assert best_j is not None and best_d < 2.0
            used_idx.add(best_j)
            lc = parts_live[best_j]; st = lc.get("state") or {}
            cinfo = st.get("Component") if isinstance(st.get("Component"), dict) else {}
            ldes = st.get("Designator")
            spec_to_live[pp["specId"]] = {
                "plannedDesignator": pp["designator"], "liveDesignator": ldes, "designator": ldes, "hostDesignator": ldes,
                "uniqueId": st.get("UniqueId"), "primitiveId": lc.get("primitiveId"),
                "x": st.get("X"), "y": st.get("Y"), "rotation": st.get("Rotation"), "mirror": st.get("Mirror"),
                "plannedX": pp["x"], "plannedY": pp["y"], "plannedRotation": pp["rotation"],
                "positionMatchDistance": round(best_d, 6), "symbolTitle": cinfo.get("name"),
            }
        uid_map = {v["uniqueId"]: v["liveDesignator"] for v in spec_to_live.values()}
        mapping_doc = {"pageUuid": ALLOWED_TEST_PAGE, "projectUuid": EXPECTED_PROJECT_UUID, "specToLive": spec_to_live,
                       "uniqueIdToLiveDesignator": uid_map, "liveDesignatorToUniqueId": {v["liveDesignator"]: v["uniqueId"] for v in spec_to_live.values()}}
        write_json(TRACK / "r2_mapping.json", mapping_doc)

        pins_live = {}
        for sid, info in spec_to_live.items():
            pins_live[sid] = await client.call("sch.component_pins", {"primitiveId": info["primitiveId"]})
        write_json(LOCAL / "r2_component_pins_live.json", pins_live)

        nl_p = await client.call("sch.netlist", {"type": "Protel2"})
        protel_text = nl_p.get("text") or ""
        protel_path = LOCAL / "r2_p07_protel2.net"
        protel_path.write_text(protel_text, encoding="utf-8")
        out["protel2Path"] = str(protel_path); out["protel2Sha256"] = sha(protel_text.encode("utf-8"))
        nl_e = await client.call("sch.netlist", {"type": "EasyEDA"})
        write_json(LOCAL / "r2_lint_netlist.json", nl_e)

        ren_svg = await client.call("export.render", {"format": "svg", "scope": "page", "pageUuid": ALLOWED_TEST_PAGE})
        svg_bytes = base64.b64decode(ren_svg["data"]) if ren_svg.get("encoding") == "base64" else ren_svg["data"].encode("utf-8")
        svg_path = LOCAL / "p07_r2_native_final.svg"
        svg_path.write_bytes(svg_bytes)
        ren_png = await client.call("export.render", {"format": "png", "scope": "page", "pageUuid": ALLOWED_TEST_PAGE})
        png_bytes = base64.b64decode(ren_png["data"]) if ren_png.get("encoding") == "base64" else ren_png["data"].encode("utf-8")
        png_path = LOCAL / "p07_r2_native_final.png"
        png_path.write_bytes(png_bytes)
        out["render"] = {"pngPath": str(png_path), "pngSha256": sha(png_bytes), "pngBytes": len(png_bytes),
                         "svgPath": str(svg_path), "svgSha256": sha(svg_bytes), "svgBytes": len(svg_bytes)}

        exp1 = await client.call("sys.get_project_file", {"fileType": "epro2"})
        exp1_bytes = bwcli._archive_bytes(exp1, "sys.get_project_file")
        (LOCAL / "r2_live_export_after.epro2").write_bytes(exp1_bytes)
        out["exportAfterSha256"] = sha(exp1_bytes)
        netflags_summary = []
        for cc in flags_live:
            st = cc.get("state") or {}; ci = st.get("Component") if isinstance(st.get("Component"), dict) else {}
            netflags_summary.append({"net": st.get("Net"), "x": st.get("X"), "y": st.get("Y"), "rotation": st.get("Rotation"), "symbolName": ci.get("name"), "primitiveId": cc.get("primitiveId")})
        write_json(LOCAL / "r2_live_readback_local.json", {"netflagsLive": netflags_summary, "bboxesForParts": part_bb, "censusLiveGeometry": out["censusAfterApplyLiveGeometry"]})
        out["ok"] = True
        out["accounting"] = "automatic"
        write_json(TRACK / "r2_bridge_readback.json", out)
        print("BRIDGE_STEP_DE_OK", "planOk=", plan_sum["ok"], "applyOk=", ap_sum["ok"], "verifOk=", ap_sum["verificationOk"], "saveOk=", ap_sum["saveOk"], "censusAfter=", out["censusAfterApplyLiveGeometry"], "pngSha=", out["render"]["pngSha256"][:16])
    finally:
        await client.close()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        print("BRIDGE_STEP_DE_FAIL:", e)
        print(tb[-2000:])
        sys.exit(2)
