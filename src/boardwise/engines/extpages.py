"""Thin offline wrapper around an external EasyEdaTool CLI for page-based generation.

This module is intentionally independent from the frozen drawcompiler / agent-adjusted
chain. It never bundles the external executable and always marks reports with
`hostNativeChecked: False` (host Protel2 readback and native render remain separate).
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import time
import tomllib
from pathlib import Path
from typing import Any

_LCSC_RE = re.compile(r"^C\d+$")
_PROJECT_NAME_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_POWER_HINT_RE = re.compile(r"^(VCC|VDD|VIN|VBUS|\+|\d+V|HV|SEC_)")

_GEN_PATTERNS = {
    "partCount": r"器件\s*(\d+)",
    "sheetCount": r"原理图\s*(\d+)\s*页",
    "outOfFrame": r"出图框\s*(\d+)",
    "titleBarHits": r"压标题栏\s*(\d+)",
    "overlaps": r"重叠\s*(\d+)",
    "ercFatal": r"致命错误\s*(\d+)",
    "ercError": r"(?<!致命)错误\s*(\d+)",
    "ercWarn": r"警告\s*(\d+)",
    "ercInfo": r"提示\s*(\d+)",
}


def load_design(path) -> dict:
    p = Path(path)
    raw = p.read_bytes()
    if p.suffix.lower() == ".json":
        return json.loads(raw.decode("utf-8-sig"))
    return tomllib.loads(raw.decode("utf-8"))


def _is_nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and len(value) > 0


def _is_unsafe_lc_project(out_path: Path) -> bool:
    posix_low = out_path.as_posix().lower()
    return posix_low == "e:/lc project" or posix_low.startswith("e:/lc project/")


def validate_design(doc: dict, out_dir) -> list[str]:
    problems: list[str] = []
    if not isinstance(doc, dict):
        return ["design_not_a_table"]

    project = doc.get("project")
    name = project.get("name") if isinstance(project, dict) else None
    if not (_is_nonempty_str(name) and _PROJECT_NAME_RE.fullmatch(name)):
        problems.append("project_name_invalid")

    board = doc.get("board")
    outline = board.get("outline") if isinstance(board, dict) else None
    if not (isinstance(outline, list) and len(outline) > 0):
        problems.append("board_outline_invalid")

    blocks = doc.get("blocks")
    block_names: set[str] = set()
    if not (isinstance(blocks, list) and len(blocks) > 0):
        problems.append("blocks_empty")
    else:
        for blk in blocks:
            bname = blk.get("name") if isinstance(blk, dict) else None
            if not _is_nonempty_str(bname) or bname in block_names:
                problems.append("block_name_invalid_or_duplicate")
            else:
                block_names.add(bname)

    parts = doc.get("parts")
    seen_refs: set[str] = set()
    if not (isinstance(parts, list) and len(parts) > 0):
        problems.append("parts_empty")
    else:
        for p in parts:
            if not isinstance(p, dict):
                problems.append("part_not_a_table")
                continue
            ref = p.get("ref")
            if not _is_nonempty_str(ref) or ref in seen_refs:
                problems.append("part_ref_invalid_or_duplicate")
            else:
                seen_refs.add(ref)
            if p.get("group") not in block_names:
                problems.append(f"part_group_unknown:{ref}")
            has_lcsc_part = ("lcsc" in p or "part" in p)
            has_sym_fp = ("sym" in p or "fp" in p)
            if has_lcsc_part == has_sym_fp:
                problems.append(f"part_source_conflict:{ref}")
            if ("sym" in p or "fp" in p) and not ("sym" in p and "fp" in p):
                problems.append(f"part_sym_fp_unpaired:{ref}")
            if "lcsc" in p and not (_is_nonempty_str(p["lcsc"]) and _LCSC_RE.fullmatch(p["lcsc"])):
                problems.append(f"part_lcsc_invalid:{ref}")
            nets = p.get("nets")
            if "nets" in p and nets is not None:
                if not isinstance(nets, dict) or not all(_is_nonempty_str(v) for v in nets.values()):
                    problems.append(f"part_nets_invalid:{ref}")
            nets_dict = nets if isinstance(nets, dict) else {}
            if "nc" in p and p["nc"] is not None:
                nc = p["nc"]
                if not isinstance(nc, list):
                    problems.append(f"part_nc_invalid:{ref}")
                else:
                    nc_pins = {str(x) for x in nc}
                    net_pins = {str(k) for k in nets_dict.keys()}
                    if nc_pins & net_pins:
                        problems.append(f"part_nc_in_nets:{ref}")

    out_path = Path(out_dir).resolve()
    non_empty_out = False
    if out_path.exists():
        try:
            non_empty_out = (not out_path.is_dir()) or any(out_path.iterdir())
        except OSError:
            non_empty_out = True
    if non_empty_out:
        problems.append("out_dir_not_empty")

    unsafe = _is_unsafe_lc_project(out_path)
    if not unsafe:
        for anc in (out_path, *out_path.parents):
            try:
                if any(anc.glob("*.eprj3")):
                    unsafe = True
                    break
            except OSError:
                continue
    if unsafe:
        problems.append("unsafe_out_dir")

    return problems


def check_rails_and_values(doc: dict) -> dict:
    sch = doc.get("schematic") if isinstance(doc.get("schematic"), dict) else {}
    power_declared = list(sch.get("power") or [])
    ground_declared = list(sch.get("ground") or [])
    power_set = set(power_declared)
    ground_set = set(ground_declared)
    used_nets: set[str] = set()
    long_values: list[dict[str, Any]] = []
    for p in doc.get("parts") or []:
        if not isinstance(p, dict):
            continue
        nets = p.get("nets")
        if isinstance(nets, dict):
            used_nets.update(v for v in nets.values() if isinstance(v, str))
        val = p.get("value")
        if isinstance(val, str) and len(val) > 24:
            long_values.append({"ref": p.get("ref"), "value": val})
    return {
        "powerDeclared": power_declared,
        "groundDeclared": ground_declared,
        "powerNameHints": sorted(
            n for n in used_nets
            if _POWER_HINT_RE.match(n) and n not in power_set and n not in ground_set
        ),
        "groundMissingHints": sorted(
            n for n in used_nets if "GND" in n and n not in ground_set
        ),
        "longValueWarnings": long_values,
    }


def find_missing_lcsc(lib_dir, doc: dict) -> list[str]:
    declared = sorted({
        p["lcsc"] for p in (doc.get("parts") or [])
        if isinstance(p, dict) and _is_nonempty_str(p.get("lcsc"))
    })
    if not declared:
        return []
    db = Path(lib_dir) / "index.sqlite"
    if not db.is_file():
        return declared
    conn = None
    try:
        uri = "file:" + db.resolve().as_posix() + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        rows = conn.execute("SELECT lcsc FROM mpn").fetchall()
        have = {str(r[0]) for r in rows if r and r[0] is not None}
        return [c for c in declared if c not in have]
    except Exception:
        return declared
    finally:
        if conn is not None:
            conn.close()


def ensure_lcsc_available(
    exe,
    lib_dir,
    doc,
    *,
    allow_online_lcsc: bool = False,
    runner=subprocess.run,
    sleep_fn=time.sleep,
    env=None,
) -> dict:
    missing = find_missing_lcsc(lib_dir, doc)
    if not missing:
        return {"ok": True, "missing": [], "pulled": []}
    if not allow_online_lcsc:
        return {"ok": False, "missing": missing, "pulled": [], "error": "offline_missing_lcsc"}
    if not all(isinstance(c, str) and _LCSC_RE.fullmatch(c) for c in missing):
        return {"ok": False, "missing": missing, "pulled": [], "error": "invalid_lcsc_number"}

    Path(lib_dir).mkdir(parents=True, exist_ok=True)
    pulled: list[str] = []
    for idx, c in enumerate(missing):
        if idx > 0:
            sleep_fn(1.5)
        res = runner(
            [exe, "lib", "pull", "--lib", str(lib_dir), "--no-3d", c],
            cwd=str(lib_dir),
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        if getattr(res, "returncode", 1) != 0:
            return {
                "ok": False,
                "missing": missing[idx:],
                "pulled": pulled,
                "error": "lcsc_pull_failed",
                "failed": c,
            }
        pulled.append(c)

    still = find_missing_lcsc(lib_dir, doc)
    if still:
        return {
            "ok": False,
            "missing": still,
            "pulled": pulled,
            "error": "lcsc_still_missing_after_pull",
        }
    return {"ok": True, "missing": [], "pulled": pulled}


def compare_netlist_csv(csv_path, expected_spec: dict, ref_map: dict | None = None) -> dict:
    parts = expected_spec.get("parts") or []
    if ref_map is None:
        ref_map = {p["id"]: p["id"] for p in parts if isinstance(p, dict) and "id" in p}
    rev = {str(v): str(k) for k, v in dict(ref_map).items()}

    pin_to_net: dict[str, str] = {}
    net_to_pins: dict[str, set[str]] = {}
    duplicates: set[str] = set()
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            des = (row.get("Designator") or "").strip()
            if des not in rev:
                continue
            pin = str(row.get("Pin") if row.get("Pin") is not None else "").strip()
            net_name = (row.get("Net") or "").strip()
            pin_key = f"{rev[des]}.{pin}"
            if pin_key in pin_to_net:
                duplicates.add(pin_key)
            else:
                pin_to_net[pin_key] = net_name
            if net_name:
                net_to_pins.setdefault(net_name, set()).add(pin_key)

    duplicatePins = sorted(duplicates)
    nets = expected_spec.get("nets") or []
    netExactCount = 0
    mismatches: dict[str, dict[str, Any]] = {}
    per_net_owners: list[set[str]] = []
    for n in nets:
        name = n.get("name") or n.get("id") or n.get("net")
        es = {str(m) for m in (n.get("members") or [])}
        missing = sorted(m for m in es if not pin_to_net.get(m))
        owners = sorted({pin_to_net[m] for m in es if pin_to_net.get(m)})
        actual_pins: set[str] = set()
        for o in owners:
            actual_pins |= net_to_pins.get(o, set())
        extra = sorted(actual_pins - es)
        per_net_owners.append(set(owners))
        exact = (not missing and len(owners) == 1 and net_to_pins.get(owners[0], set()) == es)
        if exact:
            netExactCount += 1
        else:
            mismatches[str(name)] = {"missing": missing, "extra": extra, "owners": owners}

    seen_owners: set[str] = set()
    distinctNetsOk = True
    for owner_set in per_net_owners:
        if not owner_set:
            continue
        if seen_owners & owner_set:
            distinctNetsOk = False
        seen_owners |= owner_set

    nc_keys: set[str] = set()
    for item in expected_spec.get("nc") or []:
        pin_str = item.get("pin") if isinstance(item, dict) else item
        if pin_str:
            nc_keys.add(str(pin_str))
    ncViolationCount = 0
    for nc_key in sorted(nc_keys):
        nnet = pin_to_net.get(nc_key)
        if nnet:
            ncViolationCount += 1

    ok = (netExactCount == len(nets) and distinctNetsOk and ncViolationCount == 0 and not duplicatePins)
    return {
        "ok": ok,
        "netExactCount": netExactCount,
        "expectedNetCount": len(nets),
        "distinctNetsOk": distinctNetsOk,
        "ncViolationCount": ncViolationCount,
        "mismatches": mismatches,
        "duplicatePins": duplicatePins,
    }


def parse_gen_summary(text: str) -> dict[str, int | None]:
    summary: dict[str, int | None] = {}
    for key, pattern in _GEN_PATTERNS.items():
        m = re.search(pattern, text or "")
        summary[key] = int(m.group(1)) if m else None
    return summary


def _write_report(out_path: Path, report: dict, *, only_if_clean: bool = False) -> None:
    try:
        if only_if_clean and out_path.exists():
            if not out_path.is_dir() or any(out_path.iterdir()):
                return
        out_path.mkdir(parents=True, exist_ok=True)
        (out_path / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except OSError:
        pass


def _run_cmd(runner, argv, *, cwd: str, env: dict, timeout: float):
    return runner(
        argv,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def run_pages_gen(
    *,
    design_path,
    out_dir,
    exe,
    seed_lib=None,
    allow_online_lcsc=False,
    expect_path=None,
    ref_map=None,
    timeout=120,
    runner=subprocess.run,
    sleep_fn=time.sleep,
) -> dict:
    t0 = time.monotonic()
    out_path = Path(out_dir)
    lib_dir = out_path / "lib"
    proj_out = out_path / "proj"

    try:
        doc = load_design(design_path)
    except (OSError, ValueError) as exc:
        report = {
            "status": "refused",
            "problems": [f"design_load_error:{exc}"],
            "hostNativeChecked": False,
            "projectDir": str(proj_out),
            "elapsedSec": round(time.monotonic() - t0, 3),
        }
        _write_report(out_path, report, only_if_clean=True)
        return report

    problems = validate_design(doc, out_path)
    base_report: dict[str, Any] = {
        "hostNativeChecked": False,
        "designName": (doc.get("project") or {}).get("name"),
        "projectDir": str(proj_out),
        "outDir": str(out_path),
        "railsAndValues": check_rails_and_values(doc),
    }
    if problems:
        report = {
            **base_report,
            "status": "refused",
            "problems": problems,
            "elapsedSec": round(time.monotonic() - t0, 3),
        }
        _write_report(out_path, report, only_if_clean=True)
        return report

    lib_dir.mkdir(parents=True, exist_ok=True)
    if seed_lib is not None:
        seed_path = Path(seed_lib)
        if seed_path.resolve() != lib_dir.resolve():
            shutil.copytree(seed_path, lib_dir, dirs_exist_ok=True)
    lib_posix = lib_dir.resolve().as_posix()
    (out_path / "easyedatool.toml").write_bytes(
        f'[lib]\npath = "{lib_posix}"\n'.encode("utf-8")
    )

    env = dict(os.environ)
    env["EASYEDATOOL_LIB"] = str(lib_dir)
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    lcsc_res = ensure_lcsc_available(
        exe,
        lib_dir,
        doc,
        allow_online_lcsc=allow_online_lcsc,
        runner=runner,
        sleep_fn=sleep_fn,
        env=env,
    )
    if not lcsc_res["ok"]:
        report = {
            **base_report,
            "status": "lcsc_missing",
            "lcsc": lcsc_res,
            "elapsedSec": round(time.monotonic() - t0, 3),
        }
        _write_report(out_path, report)
        return report

    checks_dir = out_path / "checks"
    checks_dir.mkdir(parents=True, exist_ok=True)
    gen_res = _run_cmd(
        runner,
        [exe, "gen", str(design_path), "--out", str(proj_out), "--no-pour", "--layout", "pages"],
        cwd=str(out_path),
        env=env,
        timeout=timeout,
    )
    gen_summary = parse_gen_summary(getattr(gen_res, "stdout", "") or "")
    (checks_dir / "gen.log").write_text(
        (getattr(gen_res, "stdout", "") or "") + "\n" + (getattr(gen_res, "stderr", "") or ""),
        encoding="utf-8",
    )
    base_report["genSummary"] = gen_summary
    if gen_res.returncode != 0:
        report = {
            **base_report,
            "status": "gen_failed",
            "elapsedSec": round(time.monotonic() - t0, 3),
        }
        _write_report(out_path, report)
        return report

    csv_path = checks_dir / "netlist.csv"
    nl_res = _run_cmd(
        runner,
        [exe, "netlist", str(proj_out), "--format", "csv", "-o", str(csv_path)],
        cwd=str(out_path),
        env=env,
        timeout=timeout,
    )
    (checks_dir / "netlist.log").write_text(
        (getattr(nl_res, "stdout", "") or "") + "\n" + (getattr(nl_res, "stderr", "") or ""),
        encoding="utf-8",
    )
    if nl_res.returncode != 0:
        report = {
            **base_report,
            "status": "netlist_failed",
            "elapsedSec": round(time.monotonic() - t0, 3),
        }
        _write_report(out_path, report)
        return report

    electrical = None
    if expect_path is not None:
        expected_spec = json.loads(Path(expect_path).read_bytes().decode("utf-8-sig"))
        rm = (
            json.loads(Path(ref_map).read_bytes().decode("utf-8-sig"))
            if isinstance(ref_map, (str, os.PathLike)) else ref_map
        )
        electrical = compare_netlist_csv(csv_path, expected_spec, rm)
        (checks_dir / "electrical_check.json").write_text(
            json.dumps(electrical, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    sch_dir = proj_out / "sch"
    sheet_files = sorted(sch_dir.rglob("*.esch2")) if sch_dir.is_dir() else []
    renders_dir = out_path / "renders"
    renders_dir.mkdir(parents=True, exist_ok=True)
    renders: list[dict[str, Any]] = []
    render_logs: list[str] = []
    for page_no in range(1, len(sheet_files) + 1):
        png_path = renders_dir / f"page_{page_no}.png"
        r_res = _run_cmd(
            runner,
            [exe, "render", str(proj_out), "--view", "sch", "--page", str(page_no), "-o", str(png_path)],
            cwd=str(out_path),
            env=env,
            timeout=timeout,
        )
        render_logs.append(getattr(r_res, "stdout", "") or "")
        exists = png_path.is_file()
        sha = hashlib.sha256(png_path.read_bytes()).hexdigest() if exists else None
        renders.append({"page": page_no, "path": str(png_path), "exists": exists, "sha256": sha})
    (checks_dir / "render.log").write_text("\n".join(render_logs), encoding="utf-8")

    if expect_path is not None:
        status = "netlist_verified" if (electrical and electrical.get("ok") is True) else "netlist_mismatch"
    else:
        status = "generated_unverified_intent"

    report = {
        **base_report,
        "status": status,
        "electrical": electrical,
        "sheetCount": len(sheet_files),
        "renders": renders,
        "elapsedSec": round(time.monotonic() - t0, 3),
    }
    _write_report(out_path, report)
    return report


def build_pages_gen_parser() -> "Any":
    import argparse
    parser = argparse.ArgumentParser(prog="boardwise draw pages-gen")
    parser.add_argument("design")
    parser.add_argument("--out", required=True)
    parser.add_argument("--exe", default=os.environ.get("BOARDWISE_EASYEDA_TOOL_EXE"))
    parser.add_argument("--seed-lib", default=None)
    parser.add_argument("--allow-online-lcsc", action="store_true")
    parser.add_argument("--expect", default=None)
    parser.add_argument("--ref-map", default=None)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--json", action="store_true")
    return parser


def dispatch_pages_gen(argv: list[str]) -> int | None:
    """Dispatch `draw pages-gen` argv to extpages; return None for other commands (540 main contract)."""
    if len(argv) < 2 or argv[0] != "draw" or argv[1] != "pages-gen":
        return None
    parser = build_pages_gen_parser()
    args = parser.parse_args(argv[2:])
    if not args.exe:
        parser.error("draw pages-gen requires --exe or BOARDWISE_EASYEDA_TOOL_EXE")
    report = run_pages_gen(
        design_path=args.design,
        out_dir=args.out,
        exe=args.exe,
        seed_lib=args.seed_lib,
        allow_online_lcsc=args.allow_online_lcsc,
        expect_path=args.expect,
        ref_map=args.ref_map,
        timeout=args.timeout,
    )
    status = report.get("status")
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        elec = report.get("electrical") or {}
        if elec:
            elec_text = f"electrical {elec.get('netExactCount', 0)}/{elec.get('expectedNetCount', 0)}"
        else:
            elec_text = "electrical not compared"
        rpath = Path(args.out) / "report.json"
        pdir = report.get("projectDir", args.out)
        print(f"draw pages-gen: {status} | {pdir} | {elec_text} | report {rpath}")
    if status in ("netlist_verified", "generated_unverified_intent"):
        return 0
    if status in ("refused", "lcsc_missing"):
        return 2
    return 1
