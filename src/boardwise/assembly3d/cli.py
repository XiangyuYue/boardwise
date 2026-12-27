"""命令行入口与端到端装配干涉检查流水线（纯标准库）。"""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys
import time

from . import __version__
from .assemble import compute_placement, transform_vertices
from .detect import detect_interferences
from .export3d import export_glb, export_html, export_obj_mtl
from .objio import build_part_objects, detect_substrate, load_board_summary, load_mesh, split_shells, tri_bbox_from_indices
from .render3d import closeup_filename, render_closeup, render_overview


def _load_parts_json(p: str | None) -> list[dict] | None:
    if not p:
        return None
    path = Path(p)
    if not path.is_file():
        raise FileNotFoundError(f"parts 位号清单文件不存在：{p}")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(data, dict):
        for key in ("parts", "items", "components"):
            if key in data and isinstance(data[key], list):
                data = data[key]
                break
    if not isinstance(data, list):
        raise ValueError(f"parts 清单必须是 JSON 数组（{p}）")
    return data


def _compute_s_table(objs_a, objs_b, verts_a, tris_a, verts_b_local, tris_b, placement, report_collisions,
                     step_mm: float, self_mate, exclude_pairs) -> list:
    """生成若干 S 档位的预计算干涉数对照表（供 HTML 滑块提示）。"""
    req_max = max((c["requiredGapMm"] for c in report_collisions), default=placement.gap_mm + 2.0)
    s0 = placement.gap_mm
    lo = max(0.0, s0 - max(3.0, req_max - s0) * 0.6 - 1.0)
    hi = max(s0 + 1.0, req_max + 0.8)
    vals = sorted({round(max(0.0, lo + (hi - lo) * i / 8.0), 3) for i in range(9)} | {round(s0, 3)})
    table = []
    total_tris = len(tris_a) // 3 + len(tris_b) // 3
    use_vals = vals if total_tris <= 120000 else vals[::2]
    for s_val in use_vals:
        dz_new = placement.top_z_a + s_val - placement.face_oriented_z
        pl_s = replace(placement, gap_mm=s_val, dz_mm=dz_new)
        vb = transform_vertices(verts_b_local, pl_s)
        cs, _ = detect_interferences(
            objs_a, objs_b, verts_a, tris_a, vb, tris_b, pl_s,
            step_mm=max(step_mm, 0.2) if total_tris > 80000 else step_mm,
            clearance_mm=0.0, self_mate=self_mate, exclude_pairs=exclude_pairs,
        )
        table.append([s_val, len(cs)])
    # 恢复主 bbox_world
    for oa in objs_a:
        oa.bbox_world = tri_bbox_from_indices(verts_a, tris_a, oa.tri_indices)
    vb_main = transform_vertices(verts_b_local, placement)
    for ob in objs_b:
        ob.bbox_world = tri_bbox_from_indices(vb_main, tris_b, ob.tri_indices)
    return table


def run_analysis(params: dict) -> dict:
    """执行完整装配干涉流水线并落盘全部产物，返回汇总报告字典。"""
    t_start = time.perf_counter()
    board_a_path = params["board_a"]
    board_b_path = params["board_b"]
    name_a = params.get("name_a") or "下板"
    name_b = params.get("name_b") or "上板"
    gap_mm = float(params.get("gap_mm", 5.0))
    clearance_mm = float(params.get("clearance_mm", 0.0))
    step_mm = float(params.get("step_mm", 0.1))
    match_radius_mm = float(params.get("match_radius_mm", 8.0))
    top_z_a = float(params.get("top_z_a", 0.0))
    dx_mm = float(params.get("dx_mm", 0.0))
    dy_mm = float(params.get("dy_mm", 0.0))
    rotate_b_deg = float(params.get("rotate_b_deg", 0.0))
    flip_b = bool(params.get("flip_b", False))
    z_bot_b = params.get("z_bot_b")
    z_bot_b = float(z_bot_b) if z_bot_b is not None else None
    out_dir = Path(params["out_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    no_html = bool(params.get("no_html", False))
    max_render_tris = int(params.get("max_render_tris", 60000))
    html_max_tris = int(params.get("html_max_tris", 120000))
    self_mate = params.get("self_mate")
    exclude_pairs = list(params.get("exclude_pair") or params.get("exclude_pairs") or [])

    if step_mm <= 0:
        raise ValueError("step_mm 必须大于 0")
    if clearance_mm < 0:
        raise ValueError("clearance_mm 不应小于 0")

    mesh_a = load_mesh(board_a_path)
    shells_a = split_shells(mesh_a)
    sub_a_idx, sub_a_zmin, sub_a_zmax = detect_substrate(mesh_a, shells_a, top_z_hint=top_z_a)
    parts_a = _load_parts_json(params.get("parts_a"))
    objs_a, warn_a = build_part_objects(mesh_a, shells_a, sub_a_idx, sub_a_zmin, sub_a_zmax,
                                        "A", name_a, parts_a, match_radius_mm, top_z_local=top_z_a)
    if sum(len(o.tri_indices) for o in objs_a) != mesh_a.tri_count:
        raise AssertionError("A 板对象面数不守恒")

    mesh_b = load_mesh(board_b_path)
    shells_b = split_shells(mesh_b)
    sub_b_idx, sub_b_zmin, sub_b_zmax = detect_substrate(mesh_b, shells_b, top_z_hint=0.0)
    parts_b = _load_parts_json(params.get("parts_b"))
    objs_b, warn_b = build_part_objects(mesh_b, shells_b, sub_b_idx, sub_b_zmin, sub_b_zmax,
                                        "B", name_b, parts_b, match_radius_mm, top_z_local=0.0)
    if sum(len(o.tri_indices) for o in objs_b) != mesh_b.tri_count:
        raise AssertionError("B 板对象面数不守恒")

    placement = compute_placement(sub_b_zmin, sub_b_zmax, gap_mm, top_z_a=top_z_a,
                                  dx_mm=dx_mm, dy_mm=dy_mm, rotate_b_deg=rotate_b_deg,
                                  flip_b=flip_b, z_bot_b=z_bot_b)
    verts_b_world = transform_vertices(mesh_b.verts, placement)

    t_det0 = time.perf_counter()
    collisions, excluded = detect_interferences(
        objs_a, objs_b, mesh_a.verts, mesh_a.tris, verts_b_world, mesh_b.tris,
        placement, step_mm=step_mm, clearance_mm=clearance_mm,
        self_mate=self_mate, exclude_pairs=exclude_pairs,
    )
    detect_seconds = time.perf_counter() - t_det0

    for oa in objs_a:
        oa.bbox_world = tri_bbox_from_indices(mesh_a.verts, mesh_a.tris, oa.tri_indices)
    for ob in objs_b:
        ob.bbox_world = tri_bbox_from_indices(verts_b_world, mesh_b.tris, ob.tri_indices)

    warnings = list(warn_a) + list(warn_b)
    if excluded:
        warnings.append(f"有 {len(excluded)} 对候选干涉被用户显式排除（--self-mate / --exclude-pair），已在 excludedPairs 中如实列出")

    verdict = "collision" if collisions else "clear"
    collision_only = sum(1 for c in collisions if c["kind"] == "collision")

    t_exp0 = time.perf_counter()
    obj_info = export_obj_mtl(str(out_dir), mesh_a, mesh_b, placement, objs_a, objs_b, collisions, verts_b_world)
    glb_info = export_glb(str(out_dir / "assembly.glb"), objs_a, objs_b, collisions,
                          mesh_a.verts, mesh_a.tris, mesh_b.tris, verts_b_world, mesh_a, mesh_b)

    overview_path = out_dir / "assembly-3d-interference.png"
    closeup_names = [closeup_filename(i, c) for i, c in enumerate(collisions[:6])]
    closeup_paths = [out_dir / nm for nm in closeup_names]

    json_path = out_dir / "assembly-interference.json"
    md_path = out_dir / "assembly-interference.md"
    html_path = out_dir / "assembly-viewer.html"

    s_table: list = []
    if not no_html:
        try:
            s_table = _compute_s_table(objs_a, objs_b, mesh_a.verts, mesh_a.tris, mesh_b.verts, mesh_b.tris,
                                       placement, collisions, step_mm, self_mate, exclude_pairs)
        except Exception:
            s_table = []

    all_bb = [o.bbox_world for o in list(objs_a) + list(objs_b)]
    scene_span = max(max(b[3] for b in all_bb) - min(b[0] for b in all_bb),
                     max(b[4] for b in all_bb) - min(b[1] for b in all_bb), 20.0)

    report = {
        "ok": True,
        "version": __version__,
        "verdict": verdict,
        "gapMm": gap_mm,
        "clearanceMm": clearance_mm,
        "stepMm": step_mm,
        "matchRadiusMm": match_radius_mm,
        "placement": placement.to_dict(),
        "topZA": top_z_a,
        "dxMm": dx_mm,
        "dyMm": dy_mm,
        "rotateBDeg": rotate_b_deg,
        "flipB": flip_b,
        "dzMm": round(placement.dz_mm, 6),
        "zBotB": round(placement.z_bot_b, 6),
        "meshInfo": {
            "a": {**load_board_summary(mesh_a, shells_a), "partObjects": len(objs_a),
                  "substrateZRangeLocal": [round(sub_a_zmin, 4), round(sub_a_zmax, 4)]},
            "b": {**load_board_summary(mesh_b, shells_b), "partObjects": len(objs_b),
                  "substrateZRangeLocal": [round(sub_b_zmin, 4), round(sub_b_zmax, 4)]},
        },
        "interferenceCount": len(collisions),
        "collisionCount": collision_only,
        "collisions": collisions,
        "excludedPairs": excluded,
        "warnings": warnings,
        "sTable": s_table,
        "sceneSpanMm": round(scene_span, 3),
        "files": {
            "json": str(json_path.resolve()),
            "markdown": str(md_path.resolve()),
            "overviewPng": str(overview_path.resolve()),
            "closeupPngs": [str(p.resolve()) for p in closeup_paths],
            "obj": obj_info["obj"],
            "mtl": obj_info["mtl"],
            "glb": glb_info["glb"],
            "html": None if no_html else str(html_path.resolve()),
        },
        "exportStats": {
            "objFacesWritten": obj_info["facesWritten"],
            "objFacesExpected": obj_info["facesExpected"],
            "objFaceConserved": obj_info["faceConserved"],
            "glbMeshes": glb_info["meshes"],
        },
        "timings": {
            "parseSeconds": round(mesh_a.parse_seconds + mesh_b.parse_seconds, 4),
            "detectSeconds": round(detect_seconds, 4),
            "renderExportSeconds": 0.0,
            "totalSeconds": 0.0,
        },
    }

    render_overview(str(overview_path), name_a, name_b, objs_a, objs_b,
                    mesh_a.verts, mesh_a.tris, verts_b_world, mesh_b.tris,
                    placement, report, max_render_tris=max_render_tris)
    for i, (c, p) in enumerate(zip(collisions[:6], closeup_paths)):
        render_closeup(str(p), i, c, objs_a, objs_b, mesh_a.verts, mesh_a.tris,
                       verts_b_world, mesh_b.tris, placement, name_a, name_b,
                       max_render_tris=max_render_tris)

    if not no_html:
        html_info = export_html(str(html_path), name_a, name_b, placement, report,
                                objs_a, objs_b, mesh_a.verts, mesh_a.tris, verts_b_world, mesh_b.tris,
                                collisions, html_max_tris=html_max_tris, s_table=s_table)
        report["exportStats"]["htmlEmbeddedTris"] = html_info["embeddedTriangles"]

    report["timings"]["renderExportSeconds"] = round(time.perf_counter() - t_exp0, 4)
    report["timings"]["totalSeconds"] = round(time.perf_counter() - t_start, 4)

    md_path.write_text(_render_markdown(report, name_a, name_b, placement), encoding="utf-8")
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def _render_markdown(report: dict, name_a: str, name_b: str, p) -> str:
    B = chr(96)
    lines = []
    verdict_cn = "发现结构干涉（装不上/会撞）" if report["verdict"] == "collision" else "未发现结构干涉"
    lines.append(f"# {name_a} × {name_b} 3D 装配干涉检查报告")
    lines.append("")
    lines.append(f"- **结论**：**{verdict_cn}**（{B}verdict = \"{report['verdict']}\"{B}）")
    lines.append(f"- **当前板间距 S**：{B}{report['gapMm']:.3f} mm{B}（下板顶面 Z = {B}{report['topZA']:.3f} mm{B} 到上板朝下面净距）")
    lines.append(f"- **安全净隙要求**：{B}{report['clearanceMm']:.3f} mm{B}；**检测步长精度**：{B}{report['stepMm']} mm{B}")
    lines.append(f"- **干涉对象对数量**：{B}{report['interferenceCount']}{B}（实体碰撞 {B}{report['collisionCount']}{B}，净隙预警 {B}{report['interferenceCount'] - report['collisionCount']}{B}）")
    lines.append(f"- **显式排除对数量**：{B}{len(report['excludedPairs'])}{B}")
    lines.append("")
    lines.append("## 1. 装配定义与变换参数")
    lines.append("")
    lines.append("下板 A 保持其局部坐标系不动（局部原点 (0,0) 即立创 CANVAS.origin）。上板 B 先做可选 X 轴 180° 翻面（flip_b），")
    lines.append("再绕 Z 旋转 rotate_b_deg，最后叠加平移 (dx_mm, dy_mm, dz_mm)。装配不变量：B 朝下的基板面全局 Z = top_z_a + S。")
    lines.append("")
    lines.append("| 参数 | 数值 |")
    lines.append("| --- | --- |")
    lines.append(f"| top_z_a（下板顶面局部 Z） | {p.top_z_a:.4f} mm |")
    lines.append(f"| z_bot_b（B 基板下表面局部 z） | {p.z_bot_b:.4f} mm |")
    lines.append(f"| dz_mm（B 的 Z 平移量） | {p.dz_mm:.6f} mm |")
    lines.append(f"| dx_mm / dy_mm | {p.dx_mm:.4f} / {p.dy_mm:.4f} mm |")
    lines.append(f"| rotate_b_deg（上板绕 Z 旋转） | {p.rotate_b_deg:.3f}° |")
    lines.append(f"| flip_b（上板绕 X 翻 180°） | {p.flip_b} |")
    lines.append("")
    lines.append("## 2. 输入模型与耗时")
    lines.append("")
    ma, mb = report["meshInfo"]["a"], report["meshInfo"]["b"]
    lines.append("| 板 | 输入文件 | 格式 | 三角面数 | 连通壳体数 | 干涉对象数 | 基板局部 Z 范围 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    lines.append(f"| 下板 A（{name_a}） | {ma['file']} | {ma['format']} | {ma['triangles']} | {ma['shells']} | {ma['partObjects']} | {ma['substrateZRangeLocal']} |")
    lines.append(f"| 上板 B（{name_b}） | {mb['file']} | {mb['format']} | {mb['triangles']} | {mb['shells']} | {mb['partObjects']} | {mb['substrateZRangeLocal']} |")
    t = report["timings"]
    lines.append("")
    lines.append(f"耗时：解析 {t['parseSeconds']:.3f}s，精确检测 {t['detectSeconds']:.3f}s，渲染与模型导出 {t['renderExportSeconds']:.3f}s，总计 {t['totalSeconds']:.3f}s。")
    lines.append("")
    lines.append("## 3. 干涉明细（按最大插入深度降序）")
    lines.append("")
    if report["collisions"]:
        lines.append("| # | 下板对象 A | 上板对象 B | 类型 | 插入深度 (mm) | 当前 S 净高缺口 (mm) | 建议最小 S (mm) | 重合宽×深 (mm) | 重合面积 (mm²) | 最深点坐标 mm（相对下板原点） | 最小挪位参考（快速估算） |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for i, c in enumerate(report["collisions"], 1):
            w = c["worstPointMm"]
            sh = c["suggestedMinShiftMm"]
            kind_cn = "实体碰撞" if c["kind"] == "collision" else "净隙预警"
            lines.append(
                f"| {i} | {c['shortA']} | {c['shortB']} | {kind_cn} | {c['maxPenetrationMm']:.3f} | "
                f"{c['clearanceDeficitMm']:.3f} | {c['requiredGapMm']:.3f} | "
                f"{c['overlapSpanMm'][0]:.2f} × {c['overlapSpanMm'][1]:.2f} | {c['overlapAreaMm2']:.2f} | "
                f"({w[0]:.2f}, {w[1]:.2f}, {w[2]:.2f}) | 移「{sh['movePart']}」沿 {sh['axis']} 约 {sh['deltaMm']:.2f} mm |"
            )
        lines.append("")
        lines.append("> 说明：当前 S 净高缺口 = 插入深度 + 安全净隙（即需要再加高多少毫米）；建议最小 S = 当前 S + 净高缺口。")
        lines.append("> 最小挪位参考基于两对象 XY 包围盒重叠区间的四条边快速估算，供挪位方向参考，挪动后请以 3D 模型 / HTML / 重跑本工具复核为准。")
    else:
        lines.append("当前板间距与安全净隙下未检测到结构干涉或净隙不足。")
    lines.append("")

    if report["excludedPairs"]:
        lines.append("## 4. 用户显式排除的候选对（诚实披露）")
        lines.append("")
        lines.append("| 下板对象 A | 上板对象 B | 排除原因 | 若不排除实测最大重叠 (mm) |")
        lines.append("| --- | --- | --- | --- |")
        for e in report["excludedPairs"]:
            lines.append(f"| {e['shortA']} | {e['shortB']} | {e['reason']} | {e['maxPenetrationMm']:.3f} |")
        lines.append("")

    if report["warnings"]:
        lines.append("## 5. 提示与注意事项")
        lines.append("")
        for w in report["warnings"]:
            lines.append(f"- {w}")
        lines.append("")

    lines.append("## 6. 产物清单与查看建议")
    lines.append("")
    f = report["files"]
    lines.append(f"- **3D 干涉总览图**：{B}{Path(f['overviewPng']).name}{B} —— 左：真 3D 斜轴测红块标注；右上：最大干涉处真实网格俯视叠合放大与宽/深尺寸；右下：侧视高度剖面（净距 S 与重叠 Δh）。")
    if f["closeupPngs"]:
        names = "、".join(f"{B}{Path(p).name}{B}" for p in f["closeupPngs"])
        lines.append(f"- **干涉局部 3D 特写图**（前 {len(f['closeupPngs'])} 对）：{names} —— 拉近看碰撞两器件怎么撞、怎么挪。")
    hname = Path(f["html"]).name if f["html"] else "（--no-html 未生成）"
    lines.append(f"- **交互 3D 查看器**：{B}{hname}{B} —— **双击用 Chrome/Edge 浏览器打开即可**，无需联网；左键旋转、滚轮缩放、右键平移；可开关下板/上板/碰撞高亮，拖动「板间距 S」滑块看两板实时分开/靠近。")
    lines.append(f"- **合并 3D 模型（外部软件复核）**：{B}assembly.obj{B} + {B}assembly.mtl{B}（碰撞三角面放在 o COLLISION_... 组并赋 usemtl collision_red 鲜红色，总面数 {report['exportStats']['objFacesWritten']} = 两输入之和），可用 FreeCAD / Blender / 立创 3D 预览打开。")
    lines.append(f"- **彩色 GLB 模型**：{B}assembly.glb{B}（glTF 2.0 二进制，下板绿、上板蓝灰、碰撞红，支持 PBR 材质查看器直接打开）。")
    lines.append(f"- **机器可读报告**：{B}assembly-interference.json{B}（含全部指标 mm 与 mil、变换参数、excludedPairs、产物绝对路径）。")
    lines.append("")
    return "\n".join(lines)


def build_arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="python -m boardwise.assembly3d",
        description="跨板 3D 模型装配匹配与结构干涉检查（纯 Python 标准库，离线，无需立创真机）",
    )
    ap.add_argument("--board-a", required=True, help="下板 A 的 .obj 或立创 .zip 模型路径")
    ap.add_argument("--board-b", required=True, help="上板 B 的 .obj 或立创 .zip 模型路径")
    ap.add_argument("--name-a", default="下板", help="下板名称（默认：下板）")
    ap.add_argument("--name-b", default="上板", help="上板名称（默认：上板）")
    ap.add_argument("--gap-mm", type=float, required=True, help="板间距 S（mm）：下板顶面 top_z_a 到上板朝下面净距")
    ap.add_argument("--clearance-mm", type=float, default=0.0, help="安全净隙 mm（默认 0；>0 时同时报告净隙不足预警）")
    ap.add_argument("--dx-mm", type=float, default=0.0, help="上板 X 偏移 mm（默认 0）")
    ap.add_argument("--dy-mm", type=float, default=0.0, help="上板 Y 偏移 mm（默认 0）")
    ap.add_argument("--rotate-b-deg", type=float, default=0.0, help="上板绕 Z 旋转角度 deg（默认 0）")
    ap.add_argument("--flip-b", action="store_true", help="上板绕 X 轴翻转 180° 后再叠合")
    ap.add_argument("--top-z-a", type=float, default=0.0, help="下板 A 顶面局部 Z（默认 0.0）")
    ap.add_argument("--z-bot-b", type=float, default=None, help="手动指定 B 基板下表面局部 z（默认自动从基板壳体实测）")
    ap.add_argument("--parts-a", default=None, help="下板器件位号 JSON：[{designator,x_mm,y_mm,rotation_deg,side}, ...]")
    ap.add_argument("--parts-b", default=None, help="上板器件位号 JSON")
    ap.add_argument("--self-mate", default=None, help="自配对豁免位号（如 CN2），被排除对记入 excludedPairs")
    ap.add_argument("--exclude-pair", action="append", default=[], help="显式排除某对 A:B（可多次），记入 excludedPairs")
    ap.add_argument("--step-mm", type=float, default=0.1, help="局部精算采样步长 mm（默认 0.1，可选 0.05）")
    ap.add_argument("--match-radius-mm", type=float, default=8.0, help="壳体归属位号的就近匹配半径 mm（默认 8.0）")
    ap.add_argument("--out-dir", required=True, help="输出目录")
    ap.add_argument("--max-render-tris", type=int, default=60000, help="单张 3D 图普通面渲染上限（默认 60000）")
    ap.add_argument("--html-max-tris", type=int, default=120000, help="HTML 内嵌三角面上限（默认 120000）")
    ap.add_argument("--no-html", action="store_true", help="不生成 HTML 交互查看器")
    ap.add_argument("--json", action="store_true", help="stdout 只输出 JSON 报告对象")
    ap.add_argument("--fail-on-collision", action="store_true", help="发现碰撞（verdict=collision）时退出码为 2")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_arg_parser()
    args = ap.parse_args(argv)
    try:
        report = run_analysis(vars(args))
    except Exception as exc:  # noqa: BLE001
        print(f"assembly3d 执行失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        verdict_cn = "发现结构干涉" if report["verdict"] == "collision" else "未发现结构干涉"
        print(f"[assembly3d] {args.name_a} × {args.name_b} 板间距 S={report['gapMm']:.2f} mm → {verdict_cn}（干涉对象对 {report['interferenceCount']} 处）")
        for i, c in enumerate(report["collisions"][:8], 1):
            print(f"  {i}. {c['shortA']} ↔ {c['shortB']}：插入 {c['maxPenetrationMm']:.2f} mm，超净高 {c['clearanceDeficitMm']:.2f} mm，"
                  f"建议 S ≥ {c['requiredGapMm']:.2f} mm，重合 {c['overlapSpanMm'][0]:.2f}×{c['overlapSpanMm'][1]:.2f} mm")
        if report["interferenceCount"] > 8:
            print(f"  … 其余 {report['interferenceCount'] - 8} 处详见 JSON / Markdown 报告")
        if report["excludedPairs"]:
            print(f"  显式排除候选对：{len(report['excludedPairs'])} 对（已在 excludedPairs 列出）")
        for w in report["warnings"]:
            print(f"  [提示] {w}")
        t = report["timings"]
        print(f"  耗时：解析 {t['parseSeconds']:.2f}s，检测 {t['detectSeconds']:.2f}s，总计 {t['totalSeconds']:.2f}s")
        print(f"  产物目录：{Path(args.out_dir).resolve()}")
        print("  - 3D 总览：assembly-3d-interference.png；特写：overlap-*.png")
        print("  - 组合模型：assembly.obj + assembly.mtl、assembly.glb")
        if report["files"]["html"]:
            print("  - 交互确认：双击 assembly-viewer.html 用浏览器旋转/调 S 滑块自查是否重合")

    if args.fail_on_collision and report["verdict"] == "collision":
        return 2
    return 0
