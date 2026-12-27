#!/usr/bin/env python3
"""生成接近 LZGJ 几何关系（MCU 控制板 × 功率板，CN2 面对面叠插）的合成演示模型并运行 assembly3d CLI。

物理约定：
- 两板 TOP 铜面都朝上：A 基板局部 z ∈ [-1.566, 0]，顶面 z=0；B 基板局部 z ∈ [-1.662, 0]。
- B 朝下的下挂器件放在 z < -1.662 区间向下伸出；装配 dz = S - (-1.662) 使 B 基板下表面全局 z = S = 5.0。
- 所有实体盒/圆柱均按外法线 CCW 闭合绕序生成，附带 .mtl 工业配色、parts JSON、中文名 ZIP 包。
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
WT = HERE.parents[1]
DEMO = HERE / "demo"


class Builder:
    def __init__(self):
        self.lines = []
        self.nv = 0
        self.nt = 0

    def add_mesh(self, name, mat, verts, faces):
        self.lines.append(f"o {name}")
        self.lines.append(f"usemtl {mat}")
        for x, y, z in verts:
            self.lines.append(f"v {x:.5f} {y:.5f} {z:.5f}")
        for f in faces:
            ids = [i + self.nv + 1 for i in f]
            for k in range(1, len(ids) - 1):
                self.lines.append(f"f {ids[0]} {ids[k]} {ids[k + 1]}")
                self.nt += 1
        self.nv += len(verts)

    def box(self, cx, cy, z0, z1, w, d, name, mat, rot_deg=0.0):
        x0, x1 = cx - w / 2, cx + w / 2
        y0, y1 = cy - d / 2, cy + d / 2
        pts = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
               (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        if rot_deg:
            th = math.radians(rot_deg)
            c, s = math.cos(th), math.sin(th)
            pts = [(cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c, z) for x, y, z in pts]
        qs = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        self.add_mesh(name, mat, pts, qs)

    def cyl(self, cx, cy, z0, z1, r, name, mat, segs=48):
        verts = [(cx, cy, z0), (cx, cy, z1)]
        for k in range(segs):
            th = 2 * math.pi * k / segs
            verts.append((cx + r * math.cos(th), cy + r * math.sin(th), z0))
        for k in range(segs):
            th = 2 * math.pi * k / segs
            verts.append((cx + r * math.cos(th), cy + r * math.sin(th), z1))
        faces = []
        for k in range(segs):
            kn = (k + 1) % segs
            b0, b1 = 2 + k, 2 + kn
            t0, t1 = 2 + segs + k, 2 + segs + kn
            faces.append((b0, b1, t1, t0))
            faces.append((1, t0, t1))
            faces.append((0, b1, b0))
        self.add_mesh(name, mat, verts, faces)

    def write(self, obj_path: Path, mtl_name: str):
        obj_path.write_text(f"mtllib {mtl_name}\n" + "\n".join(self.lines) + "\n", encoding="utf-8")


MTL_TEXT = """# demo industrial materials
newmtl pcb_mcu
Kd 0.10 0.48 0.26
newmtl pcb_pwr
Kd 0.22 0.40 0.62
newmtl conn_ivory
Kd 0.88 0.86 0.78
newmtl chip_dark
Kd 0.24 0.26 0.30
newmtl ferrite
Kd 0.32 0.34 0.38
newmtl metal_pin
Kd 0.78 0.80 0.84
newmtl cap_blue
Kd 0.20 0.36 0.62
"""


def build_demo():
    DEMO.mkdir(parents=True, exist_ok=True)
    mtl_name = "demo_colors.mtl"
    (DEMO / mtl_name).write_text(MTL_TEXT, encoding="utf-8")

    a = Builder()
    a.cyl(0, 0, -1.566, 0.0, 41.0, "MCU_PCB", "pcb_mcu", segs=72)
    a.box(0.0, 0.0, 0.0, 4.2, 10.0, 8.0, "CN2_socket", "conn_ivory")
    cn7_cx, cn7_cy, cn7_rot = 13.6, 34.8, 158.0
    a.box(cn7_cx, cn7_cy, 0.0, 4.26, 18.0, 7.0, "CN7_body", "conn_ivory", rot_deg=cn7_rot)
    th = math.radians(cn7_rot)
    peg_x = cn7_cx - 6.8 * math.cos(th)
    peg_y = cn7_cy - 6.8 * math.sin(th)
    a.box(peg_x, peg_y, 0.0, 2.2, 2.4, 2.4, "CN7_latch", "conn_ivory", rot_deg=cn7_rot)

    a.cyl(-22.0, 12.0, 0.0, 1.75, 4.5, "L1_body", "ferrite", segs=36)
    a.box(-14.0, -20.0, 0.0, 3.2, 10.0, 10.0, "U10_chip", "chip_dark")
    a.cyl(0.0, -26.0, 0.0, 3.5, 4.0, "C21_cap", "cap_blue", segs=36)
    a.box(-8.0, 22.0, 0.0, 2.0, 12.0, 8.0, "U3_mcu", "chip_dark")

    a_obj = DEMO / "MCU控制板.obj"
    a_mtl = DEMO / mtl_name
    a.write(a_obj, mtl_name)

    b = Builder()
    b.cyl(0, 0, -1.662, 0.0, 41.0, "PWR_PCB", "pcb_pwr", segs=72)
    b.box(0.0, 0.0, -1.662 - 3.8, -1.662, 8.0, 6.0, "CN2_plug", "conn_ivory")

    # Q10 撞斜摆 158° 的 CN7：S=5.0 时 B 下表面全局 5.0，Q10 底端全局需 4.26-1.10=3.16 → p=1.84mm → 局部底 -3.502
    q_off = 3.0
    q_perp = 2.2  # 垂直长轴方向偏移 2.2mm，使 5×5 的 Q10 部分跨出 7mm 宽 CN7 边缘，形成非矩形斜交重叠区
    qx = cn7_cx + q_off * math.cos(th) + q_perp * math.cos(th + math.pi / 2)
    qy = cn7_cy + q_off * math.sin(th) + q_perp * math.sin(th + math.pi / 2)
    b.box(qx, qy, -1.662 - 1.84, -1.662, 5.0, 5.0, "Q10_body", "chip_dark")

    # U16 撞 U10：U10 顶面 3.2mm，目标插入 0.80mm → U16 底端全局 2.4 → p=2.6mm → 局部底 -4.262
    b.box(-14.0, -20.0, -1.662 - 2.6, -1.662, 8.0, 8.0, "U16_body", "chip_dark")

    # L8 与 L1 留 0.25mm 空气净隙的 0 干涉对照：L8 伸出 3.0mm → 全局底 2.0mm，L1 顶 1.75mm
    b.cyl(-22.0, 12.0, -1.662 - 3.0, -1.662, 4.5, "L8_body", "ferrite", segs=36)

    # P12 长引脚扎入下板基板：伸出 5.65mm → 全局尖 -0.65mm，插入基板（z∈[-1.566,0]）0.65mm
    b.box(24.0, -12.0, -1.662 - 5.65, -1.662, 2.2, 2.2, "P12_pin", "metal_pin")

    # B 板 TOP 面（朝上、不朝向 MCU 板）器件：向上凸出不与 A 碰撞
    b.cyl(-16.0, 18.0, 0.0, 8.5, 6.0, "L3_top_inductor", "ferrite", segs=36)
    b.box(18.0, -18.0, 0.0, 5.0, 10.0, 10.0, "Q1_top_mos", "chip_dark")
    b.cyl(20.0, 16.0, 0.0, 11.0, 5.0, "C5_top_cap", "cap_blue", segs=36)

    b_obj = DEMO / "功率板.obj"
    b.write(b_obj, mtl_name)

    # 立创 get3DFile 风格 ZIP：中文 OBJ 文件名 + 中文 MTL 文件名 + mtllib 引用中文名
    a_zip = DEMO / "MCU控制板_3D.zip"
    b_zip = DEMO / "功率板_3D.zip"
    a_txt_zh = a_obj.read_text(encoding="utf-8").replace(f"mtllib {mtl_name}", "mtllib 材质_工业配色.mtl", 1)
    b_txt_zh = b_obj.read_text(encoding="utf-8").replace(f"mtllib {mtl_name}", "mtllib 材质_工业配色.mtl", 1)
    with zipfile.ZipFile(a_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("3D模型_MCU控制板.obj", a_txt_zh.encode("utf-8"))
        zf.writestr("材质_工业配色.mtl", MTL_TEXT.encode("utf-8"))
    with zipfile.ZipFile(b_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("3D模型_功率板.obj", b_txt_zh.encode("utf-8"))
        zf.writestr("材质_工业配色.mtl", MTL_TEXT.encode("utf-8"))

    parts_mcu = [
        {"designator": "CN2", "x_mm": 0.0, "y_mm": 0.0, "rotation_deg": 0, "side": "top"},
        {"designator": "CN7", "x_mm": cn7_cx, "y_mm": cn7_cy, "rotation_deg": cn7_rot, "side": "top"},
        {"designator": "L1", "x_mm": -22.0, "y_mm": 12.0, "rotation_deg": 0, "side": "top"},
        {"designator": "U10", "x_mm": -14.0, "y_mm": -20.0, "rotation_deg": 0, "side": "top"},
        {"designator": "C21", "x_mm": 0.0, "y_mm": -26.0, "rotation_deg": 0, "side": "top"},
        {"designator": "U3", "x_mm": -8.0, "y_mm": 22.0, "rotation_deg": 0, "side": "top"},
    ]
    parts_pwr = [
        {"designator": "CN2", "x_mm": 0.0, "y_mm": 0.0, "rotation_deg": 0, "side": "bottom"},
        {"designator": "Q10", "x_mm": round(qx, 4), "y_mm": round(qy, 4), "rotation_deg": 0, "side": "bottom"},
        {"designator": "U16", "x_mm": -14.0, "y_mm": -20.0, "rotation_deg": 0, "side": "bottom"},
        {"designator": "L8", "x_mm": -22.0, "y_mm": 12.0, "rotation_deg": 0, "side": "bottom"},
        {"designator": "P12", "x_mm": 24.0, "y_mm": -12.0, "rotation_deg": 0, "side": "bottom"},
        {"designator": "L3", "x_mm": -16.0, "y_mm": 18.0, "rotation_deg": 0, "side": "top"},
        {"designator": "Q1", "x_mm": 18.0, "y_mm": -18.0, "rotation_deg": 0, "side": "top"},
        {"designator": "C5", "x_mm": 20.0, "y_mm": 16.0, "rotation_deg": 0, "side": "top"},
    ]
    pa_p = DEMO / "parts-mcu.json"
    pb_p = DEMO / "parts-pwr.json"
    pa_p.write_text(json.dumps(parts_mcu, ensure_ascii=False, indent=2), encoding="utf-8")
    pb_p.write_text(json.dumps(parts_pwr, ensure_ascii=False, indent=2), encoding="utf-8")

    out_dir = DEMO / "out"
    cmd = [
        sys.executable, "-X", "utf8", "-m", "boardwise.assembly3d",
        "--board-a", str(a_zip), "--board-b", str(b_zip),
        "--name-a", "MCU控制板", "--name-b", "功率板",
        "--gap-mm", "5.0", "--top-z-a", "0.0", "--clearance-mm", "0.0",
        "--parts-a", str(pa_p), "--parts-b", str(pb_p),
        "--self-mate", "CN2",
        "--step-mm", "0.1", "--out-dir", str(out_dir),
    ]
    env = os.environ.copy()
    env["PYTHONPATH"] = str(WT / "src") + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    r = subprocess.run(cmd, cwd=str(WT), env=env, capture_output=True, text=True, encoding="utf-8", timeout=180)

    log_lines = [
        "# assembly3d LZGJ-like 演示运行记录",
        "",
        "命令（等价于在仓库根用 python -m boardwise.assembly3d）：",
        "```",
        " ".join(cmd),
        "```",
        f"退出码：{r.returncode}",
        "",
        "stdout 原文：",
        "```",
        r.stdout.strip(),
        "```",
    ]
    if r.stderr.strip():
        log_lines += ["stderr 原文：", "```", r.stderr.strip(), "```"]
    (DEMO / "demo-run.log").write_text("\n".join(log_lines).replace("`", chr(96)) + "\n", encoding="utf-8")

    if r.returncode != 0:
        raise RuntimeError(f"演示 CLI 失败 rc={r.returncode}\n{r.stdout}\n{r.stderr}")

    rep = json.loads((out_dir / "assembly-interference.json").read_text(encoding="utf-8"))
    summary = {
        "verdict": rep["verdict"],
        "interferenceCount": rep["interferenceCount"],
        "collisions": [
            {
                "pair": f"{c['shortA']} ↔ {c['shortB']}",
                "maxPenetrationMm": c["maxPenetrationMm"],
                "clearanceDeficitMm": c["clearanceDeficitMm"],
                "requiredGapMm": c["requiredGapMm"],
                "overlapSpanMm": c["overlapSpanMm"],
                "overlapAreaMm2": c["overlapAreaMm2"],
                "centroidMm": c["centroidMm"],
            }
            for c in rep["collisions"]
        ],
        "excludedPairs": rep["excludedPairs"],
        "meshInfo": {
            "aTris": rep["meshInfo"]["a"]["triangles"], "aShells": rep["meshInfo"]["a"]["shells"],
            "bTris": rep["meshInfo"]["b"]["triangles"], "bShells": rep["meshInfo"]["b"]["shells"],
        },
        "timings": rep["timings"],
        "sTable": rep["sTable"],
        "files": rep["files"],
    }
    (DEMO / "demo-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


if __name__ == "__main__":
    build_demo()
