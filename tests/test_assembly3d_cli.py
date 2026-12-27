"""assembly3d CLI 子进程冒烟测试（python -m boardwise.assembly3d）。"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import boardwise.assembly3d as asm3d

WT = Path(__file__).resolve().parents[1]
assert Path(asm3d.__file__).resolve().is_relative_to(WT)


def _box_lines(cx, cy, z0, z1, w, d, off=0, name="b"):
    x0, x1 = cx - w / 2, cx + w / 2
    y0, y1 = cy - d / 2, cy + d / 2
    vs = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
          (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    qs = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    out = [f"o {name}"] + [f"v {x} {y} {z}" for x, y, z in vs]
    for a, b, c, d_ in qs:
        for t in ((a, b, c), (a, c, d_)):
            out.append("f " + " ".join(str(i + 1 + off) for i in t))
    return out


def _make_cli_inputs(tmp_path: Path):
    a = _box_lines(0, 0, -1.6, 0, 30, 30, 0, "pcbA") + _box_lines(2, 1, 0, 4.5, 8, 6, 8, "CN7")
    b = _box_lines(0, 0, -1.6, 0, 30, 30, 0, "pcbB") + _box_lines(2, 1, -3.4, -1.6, 5, 4, 8, "Q10")
    a_p = tmp_path / "cli_a.obj"
    b_p = tmp_path / "cli_b.obj"
    a_p.write_text("\n".join(a) + "\n", encoding="utf-8")
    b_p.write_text("\n".join(b) + "\n", encoding="utf-8")
    pa_p = tmp_path / "pa.json"
    pb_p = tmp_path / "pb.json"
    pa_p.write_text(json.dumps([{"designator": "CN7", "x_mm": 2, "y_mm": 1, "side": "top"}]), encoding="utf-8")
    pb_p.write_text(json.dumps([{"designator": "Q10", "x_mm": 2, "y_mm": 1, "side": "bottom"}]), encoding="utf-8")
    return str(a_p), str(b_p), str(pa_p), str(pb_p)


def _run_cli(args, cwd=WT):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(WT / "src") + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["BOARDWISE_NO_AUTO_DAEMON"] = "1"
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "boardwise.assembly3d", *args],
        cwd=str(cwd), env=env, capture_output=True, text=True, encoding="utf-8", timeout=120,
    )


def test_cli_collision_json_all_artifacts_and_fail_on_collision(tmp_path: Path):
    a_p, b_p, pa_p, pb_p = _make_cli_inputs(tmp_path)
    out = tmp_path / "out_cli_col"
    base_args = ["--board-a", a_p, "--board-b", b_p, "--name-a", "MCU控制板", "--name-b", "功率板",
                 "--gap-mm", "5.0", "--parts-a", pa_p, "--parts-b", pb_p, "--out-dir", str(out)]

    r = _run_cli([*base_args, "--json"])
    assert r.returncode == 0, f"stderr={r.stderr}\nstdout={r.stdout[:500]}"
    rep = json.loads(r.stdout)
    assert rep["ok"] is True and rep["verdict"] == "collision"
    assert rep["interferenceCount"] >= 1
    for key in ("gapMm", "clearanceMm", "placement", "meshInfo", "collisions", "excludedPairs", "warnings", "files", "timings"):
        assert key in rep, f"缺少字段 {key}"
    pair = next(c for c in rep["collisions"] if {c["shortA"], c["shortB"]} == {"CN7", "Q10"})
    assert abs(pair["maxPenetrationMm"] - 1.3) < 0.08

    for p in [rep["files"]["json"], rep["files"]["markdown"], rep["files"]["overviewPng"],
              rep["files"]["obj"], rep["files"]["mtl"], rep["files"]["glb"], rep["files"]["html"]]:
        assert Path(p).is_file() and Path(p).stat().st_size > 0, p
    assert rep["files"]["closeupPngs"] and Path(rep["files"]["closeupPngs"][0]).stat().st_size > 0

    out2 = tmp_path / "out_cli_fail2"
    r2 = _run_cli(["--board-a", a_p, "--board-b", b_p, "--gap-mm", "5.0", "--parts-a", pa_p, "--parts-b", pb_p,
                   "--out-dir", str(out2), "--fail-on-collision", "--no-html"])
    assert r2.returncode == 2, f"rc={r2.returncode}, stderr={r2.stderr}"
    assert (out2 / "assembly-interference.json").is_file()
    assert not (out2 / "assembly-viewer.html").exists()


def test_cli_clear_summary_exclude_and_bad_inputs(tmp_path: Path):
    a_p, b_p, pa_p, pb_p = _make_cli_inputs(tmp_path)
    out_clr = tmp_path / "out_cli_clear"
    r = _run_cli(["--board-a", a_p, "--board-b", b_p, "--gap-mm", "6.5", "--parts-a", pa_p, "--parts-b", pb_p,
                  "--out-dir", str(out_clr)])
    assert r.returncode == 0, r.stderr
    assert "未发现结构干涉" in r.stdout and "产物目录" in r.stdout
    rep = json.loads((out_clr / "assembly-interference.json").read_text(encoding="utf-8"))
    assert rep["verdict"] == "clear" and rep["interferenceCount"] == 0

    out_ex = tmp_path / "out_cli_ex"
    r_ex = _run_cli(["--board-a", a_p, "--board-b", b_p, "--gap-mm", "5.0", "--parts-a", pa_p, "--parts-b", pb_p,
                     "--exclude-pair", "CN7:Q10", "--out-dir", str(out_ex), "--no-html", "--json"])
    assert r_ex.returncode == 0, r_ex.stderr
    rep_ex = json.loads(r_ex.stdout)
    assert rep_ex["verdict"] == "clear"
    assert len(rep_ex["excludedPairs"]) == 1
    assert "exclude-pair" in rep_ex["excludedPairs"][0]["reason"]

    r_bad = _run_cli(["--board-a", str(tmp_path / "不存在.obj"), "--board-b", b_p,
                      "--gap-mm", "5.0", "--out-dir", str(tmp_path / "out_bad")])
    assert r_bad.returncode != 0
    assert r_bad.stderr.strip()

    bad_zip = tmp_path / "broken.zip"
    bad_zip.write_bytes(b"this is not a zip file")
    r_z = _run_cli(["--board-a", str(bad_zip), "--board-b", b_p, "--gap-mm", "5.0", "--out-dir", str(tmp_path / "out_z")])
    assert r_z.returncode != 0 and r_z.stderr.strip()
