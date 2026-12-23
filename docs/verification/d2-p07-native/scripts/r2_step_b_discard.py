#!/usr/bin/env python3
"""Step B for d2-p07-r2: atomic draw discard of Round-1 plan on ALLOWED_TEST_PAGE + preflight.
Run ONLY inside: swarm_task.py lock-run --repo E:/boardwise --name bridge-real -- ...
Never creates pages, never passes --force, never touches any page other than ALLOWED_TEST_PAGE.
"""
import argparse, asyncio, hashlib, json, os, subprocess, sys, time
from pathlib import Path
os.environ["BOARDWISE_NO_AUTO_DAEMON"] = "1"
WT = Path(r"E:/boardwise/.tmp_wt/d2-p07-r2")
MAIN = Path(r"E:/boardwise")
PY = r"E:/boardwise/.venv/Scripts/python.exe"
TRACK = WT / "docs/verification/d2-p07-native"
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

def sha256_bytes(b): return hashlib.sha256(b).hexdigest()

def geometry_census(snap):
    parts = [c for c in (snap.get("components") or []) if (c.get("state") or {}).get("ComponentType") == "part"]
    flags = [c for c in (snap.get("components") or []) if (c.get("state") or {}).get("ComponentType") == "netflag"]
    return {"parts": len(parts), "wires": len(snap.get("wires") or []), "flags": len(flags)}

def run_cli(args, timeout=240, log_name=None):
    env = dict(os.environ, PYTHONPATH=str(WT / "src"), BOARDWISE_NO_AUTO_DAEMON="1")
    env.pop("BOARDWISE_WRITE_PROJECTS", None)
    p = subprocess.run([PY, "-B", "-m", "boardwise.cli"] + [str(a) for a in args], cwd=str(WT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if log_name:
        (LOCAL / log_name).write_text("CMD: " + " ".join(str(a) for a in args) + "\nEXIT: " + str(p.returncode) + "\nSTDOUT:\n" + (p.stdout or "") + "\nSTDERR:\n" + (p.stderr or ""), encoding="utf-8")
    return p.returncode, p.stdout or "", p.stderr or ""

async def focus_allowed(client):
    assert ALLOWED_TEST_PAGE not in FORBIDDEN_PAGE_UUIDS
    await client.call("doc.open", {"uuid": ALLOWED_TEST_PAGE})
    deadline = time.time() + 25.0
    last = None
    while time.time() < deadline:
        ident = await client.call("sys.identity", {})
        last = ident
        fp = ident.get("focusedProject") or {}
        ad = ident.get("activeDocument") or {}
        if (ad.get("uuid") == ALLOWED_TEST_PAGE and ident.get("consistent") is True
                and fp.get("projectUuid") == EXPECTED_PROJECT_UUID and fp.get("name") in EXPECTED_PROJECT_NAMES):
            await asyncio.sleep(1.2)
            ident2 = await client.call("sys.identity", {})
            ad2 = ident2.get("activeDocument") or {}
            fp2 = ident2.get("focusedProject") or {}
            if ad2.get("uuid") == ALLOWED_TEST_PAGE and ident2.get("consistent") is True and fp2.get("projectUuid") == EXPECTED_PROJECT_UUID:
                return ident2
        await asyncio.sleep(0.3)
    raise RuntimeError("focus did not settle on ALLOWED_TEST_PAGE")

async def main():
    out = {"allowedTestPage": ALLOWED_TEST_PAGE, "ok": False, "startedAt": time.time()}
    BridgeClient, BridgeError, port, token = bwcli._open_cli(argparse.Namespace(port=61190))
    assert port == 61190
    client = await BridgeClient.open(bwcli._bridge_uri(port), token, "cli", client="boardwise-cli")
    try:
        ident0 = await client.call("sys.identity", {})
        dl0 = await client.call("doc.list", {})
        fp0 = ident0.get("focusedProject") or {}
        assert fp0.get("name") in EXPECTED_PROJECT_NAMES and fp0.get("projectUuid") == EXPECTED_PROJECT_UUID, f"bad project identity {fp0}"
        assert ident0.get("consistent") is True
        out["identityBefore"] = {"focusedProjectName": fp0.get("name"), "projectUuid": fp0.get("projectUuid"), "activeDocumentUuid": (ident0.get("activeDocument") or {}).get("uuid"), "consistent": ident0.get("consistent")}
        docs0 = [d for d in (dl0.get("documents") or []) if d.get("type") == "page"]
        assert FORBIDDEN_PAGE_UUIDS.issubset({d.get("uuid") for d in docs0}), "missing forbidden pages in doc.list"
        assert ALLOWED_TEST_PAGE in {d.get("uuid") for d in docs0}, "ALLOWED_TEST_PAGE not in doc.list"
        exp0 = await client.call("sys.get_project_file", {"fileType": "epro2"})
        exp0_bytes = bwcli._archive_bytes(exp0, "sys.get_project_file")
        exp0_path = LOCAL / "r2_before_discard_export.epro2"
        exp0_path.write_bytes(exp0_bytes)
        model0, _ = bwcli._parse_archive(exp0_path)
        fp0_pages = {}
        for u in sorted(FORBIDDEN_PAGE_UUIDS):
            rows = []
            for b in model0.boards:
                vals = list(b.components.values()) if isinstance(b.components, dict) else list(b.components)
                by_des = {getattr(c, "designator", None): c for c in vals}
                for des, placements in (getattr(b, "symbol_placements", None) or {}).items():
                    items = placements if isinstance(placements, (list, tuple)) else [placements]
                    for pl in items:
                        if getattr(pl, "page", None) == u:
                            c = by_des.get(des)
                            pins = sorted([str(getattr(p, "number", "")) for p in (c.pins or [])]) if c is not None else []
                            rows.append([str(des), str(getattr(pl, "record_id", "")), pins, float(getattr(pl, "rotation", 0.0) or 0.0), bool(getattr(pl, "mirror", False))])
            fp0_pages[u] = {"count": len(rows), "sha256": sha256_bytes(json.dumps(sorted(rows), sort_keys=True).encode("utf-8"))}
        out["forbiddenBeforeExport"] = str(exp0_path)
        out["forbiddenBeforeSha256"] = sha256_bytes(exp0_bytes)
        (LOCAL / "r2_forbidden_before.json").write_text(json.dumps(fp0_pages, indent=2), encoding="utf-8")

        ident_pre = await focus_allowed(client)
        out["focusBeforeDiscard"] = {"activeUuid": (ident_pre.get("activeDocument") or {}).get("uuid"), "consistent": ident_pre.get("consistent")}
        geo_pre = await client.call("sch.geometry", {"bboxIds": []})
        census_pre = geometry_census(geo_pre)
        out["censusBeforeDiscardLiveGeometry"] = census_pre

        discard_json = TRACK / "r2_discard.json"
        plan_r1 = TRACK / "round1/plan.json"
        cmd_discard = ["draw", "discard", str(plan_r1), "--page", ALLOWED_TEST_PAGE, "--project", "test v4", "--save", "--json", str(discard_json)]
        rc_d, out_d, err_d = run_cli(cmd_discard, timeout=240, log_name="r2_discard_cli.log")
        dj = json.loads(discard_json.read_text(encoding="utf-8")) if discard_json.exists() else None
        out["discard"] = {"argv": ["boardwise"] + cmd_discard + ["(no --force)"], "processExitCode": rc_d, "stdoutTail": out_d[-1500:], "stderrTail": err_d[-800:], "json": dj}
        if rc_d == 4 or (isinstance(dj, dict) and dj.get("exitCode") == 4):
            (TRACK / "r2_discard_and_census.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print("DISCARD_GUARD_REFUSED_EXIT4_STOP")
            sys.exit(4)
        assert rc_d == 0, f"draw discard failed rc={rc_d} out={out_d[-500:]} err={err_d[-500:]}"

        ident_post = await focus_allowed(client)
        out["focusAfterDiscard"] = {"activeUuid": (ident_post.get("activeDocument") or {}).get("uuid"), "consistent": ident_post.get("consistent")}
        geo_post = await client.call("sch.geometry", {"bboxIds": []})
        census_post = geometry_census(geo_post)
        out["censusAfterDiscardLiveGeometry"] = census_post

        pf_path = TRACK / "r2_preflight.json"
        cmd_pf = ["draw", "preflight", "--project", "test v4", "--page", ALLOWED_TEST_PAGE, "--json", str(pf_path)]
        rc_pf, out_pf, err_pf = run_cli(cmd_pf, timeout=180, log_name="r2_preflight_cli.log")
        pf = json.loads(pf_path.read_text(encoding="utf-8")) if pf_path.exists() else {}
        out["preflight"] = {"argv": ["boardwise"] + cmd_pf, "processExitCode": rc_pf, "ok": pf.get("ok"), "pageUuid": pf.get("pageUuid"), "pageBox": pf.get("pageBox"), "keepouts": pf.get("keepouts"), "problems": pf.get("problems"), "stdoutTail": out_pf[-600:]}
        out["ok"] = (rc_d == 0 and census_post == {"parts": 0, "wires": 0, "flags": 0} and rc_pf == 0 and pf.get("ok") is True and pf.get("pageUuid") == ALLOWED_TEST_PAGE)
        (TRACK / "r2_discard_and_census.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("STEP_B_OK=" + str(out["ok"]), "censusBefore=", census_pre, "censusAfter=", census_post, "discardRc=", rc_d, "preflightOk=", pf.get("ok"), "pageBox=", pf.get("pageBox"))
        if not out["ok"]: sys.exit(2)
    finally:
        await client.close()

if __name__ == "__main__":
    asyncio.run(main())
