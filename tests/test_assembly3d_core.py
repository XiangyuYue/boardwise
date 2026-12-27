"""assembly3d 核心契约测试：解析/壳体、装配不变量、解析真值、缺顶盖防翻转、斜件非 AABB、基板干涉与产物格式。"""

from __future__ import annotations

from array import array
import base64
import json
import math
from pathlib import Path
import re
import struct
import zipfile
import zlib

import boardwise.assembly3d as asm3d
from boardwise.assembly3d.assemble import compute_placement, transform_point, transform_vertices
from boardwise.assembly3d.cli import run_analysis
from boardwise.assembly3d.detect import material_intervals, ray_material_intervals
from boardwise.assembly3d.export3d import read_glb
from boardwise.assembly3d.objio import detect_substrate, load_mesh, split_shells
from boardwise.assembly3d.render3d import polygon_area, project_xy_convex_hull

# 确保导入的是本任务 worktree 的 assembly3d，而不是主仓 .pth 指向的同名包
WT_ROOT = Path(__file__).resolve().parents[1]
assert Path(asm3d.__file__).resolve().is_relative_to(WT_ROOT), f"导错了包：{asm3d.__file__}"


def quad_faces_outward():
    return [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]


def box_obj_lines(cx, cy, z0, z1, w, d, offset=0, name="part", rot_deg=0.0, use_shared=True, slash_fmt=False):
    x0, x1 = cx - w / 2.0, cx + w / 2.0
    y0, y1 = cy - d / 2.0, cy + d / 2.0
    pts = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    if rot_deg:
        th = math.radians(rot_deg)
        c, s = math.cos(th), math.sin(th)
        rot_pts = []
        for x, y, z in pts:
            dx, dy = x - cx, y - cy
            rot_pts.append((cx + dx * c - dy * s, cy + dx * s + dy * c, z))
        pts = rot_pts
    quads = quad_faces_outward()
    lines = [f"o {name}"]
    if use_shared:
        for x, y, z in pts:
            lines.append(f"v {x:.5f} {y:.5f} {z:.5f}")
        for a, b, c, d_ in quads:
            ia, ib, ic, id_ = a + 1 + offset, b + 1 + offset, c + 1 + offset, d_ + 1 + offset
            if slash_fmt:
                lines.append(f"f {ia}/1/1 {ib}/2/1 {ic}/3/1 {id_}/4/1")
            else:
                lines.append(f"f {ia} {ib} {ic} {id_}")
        nv = 8
    else:
        nv = 0
        for a, b, c, d_ in quads:
            for tri in ((a, b, c), (a, c, d_)):
                idx = []
                for vi in tri:
                    x, y, z = pts[vi]
                    lines.append(f"v {x:.5f} {y:.5f} {z:.5f}")
                    nv += 1
                    idx.append(nv + offset)
                lines.append(f"f {idx[0]} {idx[1]} {idx[2]}")
    return lines, nv, len(quads) * 2


def write_pair_files(tmp_path: Path, a_objs, b_objs, pa=None, pb=None):
    la, lb = [], []
    na, nb, ta, tb = 0, 0, 0, 0
    for spec in a_objs:
        lines, nv, nt = box_obj_lines(**spec, offset=na)
        la.extend(lines)
        na += nv
        ta += nt
    for spec in b_objs:
        lines, nv, nt = box_obj_lines(**spec, offset=nb)
        lb.extend(lines)
        nb += nv
        tb += nt
    a_p = tmp_path / "board_a.obj"
    b_p = tmp_path / "board_b.obj"
    a_p.write_text("\n".join(la) + "\n", encoding="utf-8")
    b_p.write_text("\n".join(lb) + "\n", encoding="utf-8")
    pa_p = pb_p = None
    if pa is not None:
        pa_p = tmp_path / "parts_a.json"
        pa_p.write_text(json.dumps(pa, ensure_ascii=False), encoding="utf-8")
    if pb is not None:
        pb_p = tmp_path / "parts_b.json"
        pb_p.write_text(json.dumps(pb, ensure_ascii=False), encoding="utf-8")
    return str(a_p), str(b_p), str(pa_p) if pa_p else None, str(pb_p) if pb_p else None, ta, tb


def test_shared_unshared_obj_zip_and_shells(tmp_path: Path):
    boxes = [
        dict(cx=0, cy=0, z0=-1.6, z1=0.0, w=40, d=40, name="PCB"),
        dict(cx=5, cy=5, z0=0.0, z1=3.0, w=4, d=4, name="U1"),
        dict(cx=-10, cy=10, z0=0.0, z1=2.5, w=3, d=6, name="R2"),
    ]
    l1, n1, t1 = box_obj_lines(**boxes[0], offset=0)
    l2s, n2, t2 = box_obj_lines(**boxes[1], offset=n1, use_shared=True, slash_fmt=True)
    l3, n3, t3 = box_obj_lines(**boxes[2], offset=n1 + n2, rot_deg=158.0, use_shared=False)

    p_shared = tmp_path / "shared.obj"
    p_shared.write_text("\n".join(l1 + l2s + l3) + "\n", encoding="utf-8")
    m1 = load_mesh(str(p_shared))
    assert m1.tri_count == t1 + t2 + t3
    s1 = split_shells(m1)
    assert len(s1) == 3, f"连通壳体应为 3 个，实得 {len(s1)}"

    all_unshared = []
    off = 0
    for b in boxes:
        ll, nv_box, _ = box_obj_lines(**b, offset=off, use_shared=False)
        off += nv_box
        all_unshared.extend(ll)
    p_un = tmp_path / "unshared.obj"
    p_un.write_text("\n".join(all_unshared) + "\n", encoding="utf-8")
    m2 = load_mesh(str(p_un))
    assert m2.tri_count == 36
    s2 = split_shells(m2)
    assert len(s2) == 3

    zpath = tmp_path / "立创导出_模型.zip"
    mtl_txt = "newmtl red_plastic\nKd 0.80 0.20 0.10\nKa 0.1 0.1 0.1\n"
    obj_txt = "mtllib 材质_红.mtl\nusemtl red_plastic\n" + "\n".join(l1) + "\n"
    with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("说明_中文.txt", "立创 3D 导出说明")
        zf.writestr("材质_红.mtl", mtl_txt.encode("utf-8"))
        zf.writestr("目录/控制板_三维模型.obj", obj_txt.encode("utf-8"))
    mz = load_mesh(str(zpath))
    assert mz.source_kind == "zip"
    assert mz.tri_count == t1
    assert any(abs(rgb[0] - 0.8) < 1e-6 and abs(rgb[1] - 0.2) < 1e-6 for _n, rgb in mz.materials), mz.materials
    sz = split_shells(mz)
    sub_idx, zmin, zmax = detect_substrate(mz, sz)
    assert len(sub_idx) == 1 and abs(zmin - (-1.6)) < 1e-4 and abs(zmax) < 1e-4


def test_placement_gap_invariant_normal_and_flip():
    top_z_a = 0.7
    gap = 5.25
    verts_local = array("f", [0.0, 0.0, -1.6, 10.0, 0.0, 0.0, 0.0, 10.0, 0.0, 0.0, 0.0, 0.0])

    p = compute_placement(sub_z_min=-1.6, sub_z_max=0.0, gap_mm=gap, top_z_a=top_z_a,
                          dx_mm=3.2, dy_mm=-2.1, rotate_b_deg=37.0, flip_b=False)
    assert abs(p.dz_mm - (top_z_a + gap - (-1.6))) < 1e-12
    vw = transform_vertices(verts_local, p)
    assert abs(min(vw[2::3]) - (top_z_a + gap)) < 1e-5

    pf = compute_placement(sub_z_min=-1.6, sub_z_max=0.0, gap_mm=gap, top_z_a=top_z_a,
                           dx_mm=3.2, dy_mm=-2.1, rotate_b_deg=37.0, flip_b=True)
    vwf = transform_vertices(verts_local, pf)
    assert abs(min(vwf[2::3]) - (top_z_a + gap)) < 1e-5
    min_z_exact = min(transform_point(1.0, 2.0, z, pf)[2] for z in (-1.6, -0.8, 0.0))
    assert abs((min_z_exact - top_z_a) - gap) < 1e-6

    p2 = compute_placement(-1.662, 0.0, 5.0, top_z_a=0.0, flip_b=False)
    dzs = [transform_point(3.0, -4.0, z, p2)[2] for z in (-1.662, -1.0, 0.0)]
    assert abs(min(dzs) - 5.0) < 1e-6


def test_analytic_box_truth_and_clear(tmp_path: Path):
    a_objs = [
        dict(cx=0, cy=0, z0=-1.6, z1=0.0, w=40, d=40, name="pcbA"),
        dict(cx=0, cy=0, z0=0.0, z1=4.0, w=12.0, d=12.0, name="PA"),
    ]
    b_objs = [
        dict(cx=0, cy=0, z0=-1.6, z1=0.0, w=40, d=40, name="pcbB"),
        dict(cx=0.3, cy=-0.2, z0=-3.85, z1=-1.6, w=6.4, d=4.8, name="PB"),
    ]
    pa = [{"designator": "J_A", "x_mm": 0, "y_mm": 0, "side": "top"}]
    pb = [{"designator": "Q_B", "x_mm": 0.3, "y_mm": -0.2, "side": "bottom"}]
    a_p, b_p, pa_p, pb_p, ta, tb = write_pair_files(tmp_path, a_objs, b_objs, pa, pb)

    rep = run_analysis({
        "board_a": a_p, "board_b": b_p, "name_a": "下板", "name_b": "上板",
        "gap_mm": 5.0, "clearance_mm": 0.0, "step_mm": 0.1,
        "parts_a": pa_p, "parts_b": pb_p, "out_dir": str(tmp_path / "out_col"),
    })
    assert rep["verdict"] == "collision"
    pair = next(c for c in rep["collisions"] if {c["partA"], c["partB"]} == {"J_A", "Q_B"})
    assert abs(pair["maxPenetrationMm"] - 1.25) < 0.08
    assert abs(pair["overlapSpanMm"][0] - 6.4) < 0.2
    assert abs(pair["overlapSpanMm"][1] - 4.8) < 0.2
    assert abs(pair["overlapAreaMm2"] - 6.4 * 4.8) / (6.4 * 4.8) < 0.15
    assert abs(pair["clearanceDeficitMm"] - pair["maxPenetrationMm"]) < 1e-3
    assert abs(pair["requiredGapMm"] - (5.0 + pair["clearanceDeficitMm"])) < 1e-3
    assert pair["kind"] == "collision"
    assert pair["suggestedMinShiftMm"]["axis"] in ("+X", "-X", "+Y", "-Y")
    assert pair["suggestedMinShiftMm"]["deltaMm"] > 0
    assert len(pair["worstPointMil"]) == 3

    rep2 = run_analysis({
        "board_a": a_p, "board_b": b_p, "gap_mm": 6.5, "step_mm": 0.1,
        "parts_a": pa_p, "parts_b": pb_p, "out_dir": str(tmp_path / "out_clr"), "no_html": True,
    })
    assert rep2["verdict"] == "clear"
    assert rep2["interferenceCount"] == 0

    rep3 = run_analysis({
        "board_a": a_p, "board_b": b_p, "gap_mm": 6.5, "clearance_mm": 0.6, "step_mm": 0.1,
        "parts_a": pa_p, "parts_b": pb_p, "out_dir": str(tmp_path / "out_clr_def"), "no_html": True,
    })
    defs = [c for c in rep3["collisions"] if c["kind"] == "clearance_deficit" and {c["partA"], c["partB"]} == {"J_A", "Q_B"}]
    assert len(defs) == 1, rep3["collisions"]
    assert abs(defs[0]["clearanceDeficitMm"] - 0.35) < 0.05


def _open_top_cup_lines(cx, cy, z_floor0, z_floor1, z_rim, inner_half=6.6, wall=0.4, draft=0.25):
    lines, _, _ = box_obj_lines(cx, cy, z_floor0, z_floor1, 2 * (inner_half + wall), 2 * (inner_half + wall), name="cup_base")
    v_extra = []
    f_extra = []
    nv_base = 8
    z0 = z_floor1 - 0.05
    for sign in (-1, 1):
        x_in0 = cx + sign * inner_half
        x_out0 = cx + sign * (inner_half + wall)
        x_in1 = x_in0 + sign * draft
        x_out1 = x_out0 + sign * draft
        y0, y1 = cy - (inner_half + wall), cy + (inner_half + wall)
        vs = [(x_in0, y0, z0), (x_out0, y0, z0), (x_out0, y1, z0), (x_in0, y1, z0),
              (x_in1, y0, z_rim), (x_out1, y0, z_rim), (x_out1, y1, z_rim), (x_in1, y1, z_rim)]
        base_idx = len(v_extra)
        v_extra.extend(vs)
        for a, b, c, d in quad_faces_outward():
            f_extra.append((a + base_idx, b + base_idx, c + base_idx, d + base_idx))
    for sign in (-1, 1):
        y_in0 = cy + sign * inner_half
        y_out0 = cy + sign * (inner_half + wall)
        y_in1 = y_in0 + sign * draft
        y_out1 = y_out0 + sign * draft
        x0, x1 = cx - inner_half, cx + inner_half
        vs = [(x0, y_in0, z0), (x1, y_in0, z0), (x1, y_out0, z0), (x0, y_out0, z0),
              (x0, y_in1, z_rim), (x1, y_in1, z_rim), (x1, y_out1, z_rim), (x0, y_out1, z_rim)]
        base_idx = len(v_extra)
        v_extra.extend(vs)
        for a, b, c, d in quad_faces_outward():
            f_extra.append((a + base_idx, b + base_idx, c + base_idx, d + base_idx))

    vs_lines = [l for l in lines if l.startswith("v ")]
    o_lines = [l for l in lines if l.startswith("o ")]
    f_lines = [l for l in lines if l.startswith("f ")]
    final = list(o_lines) + vs_lines
    for vx, vy, vz in v_extra:
        final.append(f"v {vx:.5f} {vy:.5f} {vz:.5f}")
    final.extend(f_lines)
    for a, b, c, d in f_extra:
        # 输出三角形避免四边形歧义
        final.append(f"f {a + nv_base + 1} {b + nv_base + 1} {c + nv_base + 1}")
        final.append(f"f {a + nv_base + 1} {c + nv_base + 1} {d + nv_base + 1}")
    return final


def test_missing_top_cap_no_fake_overlap(tmp_path: Path):
    assert material_intervals([(0.0, -1), (5.0, 1)]) == [(0.0, 5.0)]
    open_iv = material_intervals([(2.0, -1), (2.4, 1), (10.5, -1)])
    assert open_iv == [(2.0, 2.4)], f"开口尾段泄漏成实心区间：{open_iv}"
    assert material_intervals([(8.0, -1)]) == []
    assert material_intervals([(1.0, -1), (1.00002, -1), (3.0, 1), (3.00002, 1)]) == [(1.0, 3.0)]
    assert material_intervals([(2.0, -1), (2.0, 1)]) == []

    cup_lines = _open_top_cup_lines(0, 0, 0.6, 1.0, 7.0)
    cup_p = tmp_path / "cup_only.obj"
    cup_p.write_text("\n".join(cup_lines) + "\n", encoding="utf-8")
    cm = load_mesh(str(cup_p))
    iv_center = ray_material_intervals(cm.verts, cm.tris, range(cm.tri_count), 0.0, 0.0)
    assert len(iv_center) == 1 and abs(iv_center[0][0] - 0.6) < 1e-3 and abs(iv_center[0][1] - 1.0) < 1e-3

    # 端到端：B 杯底板全局 [0.6, 1.0]、开口沿全局 4.8（低于 B 基板底 5.0，不插 B 自身基板），内腔中空 z∈[1.0, 4.8]；
    # A 小柱体 z∈[1.0, 3.6]（顶 3.6 在杯内中空高度以下），与杯底内表面恰好相切于 z=1.0、距四壁 4.1mm，实体零重叠。
    base_a, _, _ = box_obj_lines(0, 0, -1.6, 0.0, 40, 40, offset=0, name="pcbA")
    ap_l, _, _ = box_obj_lines(0, 0, 1.0, 3.6, 5.0, 5.0, offset=8, name="pillarA")
    a_p = tmp_path / "a_cup.obj"
    a_p.write_text("\n".join(base_a + ap_l) + "\n", encoding="utf-8")

    b_local_lines = _open_top_cup_lines(0, 0, 0.6 - 6.6, 1.0 - 6.6, 4.8 - 6.6)
    b_sub_l, b_nv, _ = box_obj_lines(0, 0, -1.6, 0.0, 40, 40, offset=0, name="pcbB")
    b_cup_vs = [l for l in b_local_lines if l.startswith("v ")]
    b_cup_fs = []
    for l in b_local_lines:
        if l.startswith("f "):
            ids = [int(t) + b_nv for t in l.split()[1:]]
            b_cup_fs.append("f " + " ".join(map(str, ids)))
        elif l.startswith("o "):
            b_cup_fs.append(l)
    b_p = tmp_path / "b_cup.obj"
    b_p.write_text("\n".join(b_sub_l + b_cup_vs + b_cup_fs) + "\n", encoding="utf-8")

    pa_p = tmp_path / "pa.json"
    pb_p = tmp_path / "pb.json"
    pa_p.write_text(json.dumps([{"designator": "PILLAR", "x_mm": 0, "y_mm": 0, "side": "top"}]))
    pb_p.write_text(json.dumps([{"designator": "CUP", "x_mm": 0, "y_mm": 0, "side": "bottom"}]))

    rep = run_analysis({
        "board_a": str(a_p), "board_b": str(b_p), "gap_mm": 5.0, "step_mm": 0.1,
        "parts_a": str(pa_p), "parts_b": str(pb_p), "out_dir": str(tmp_path / "out_cup"), "no_html": True,
    })
    assert rep["verdict"] == "clear", f"缺顶盖空腔被误报干涉：{rep['collisions']}"
    assert rep["interferenceCount"] == 0


def test_rotated_bar_projection_not_aabb(tmp_path: Path):
    for ang in (158.0, 35.0):
        lines, nv, nt = box_obj_lines(0, 0, 0.0, 4.0, 20.0, 3.0, name="bar", rot_deg=ang)
        p = tmp_path / f"bar_{ang}.obj"
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        m = load_mesh(str(p))
        shells = split_shells(m)
        hull = project_xy_convex_hull(m.verts, m.tris, shells[0].tri_indices)
        pa = polygon_area(hull)
        xs = [pt[0] for pt in hull]
        ys = [pt[1] for pt in hull]
        aabb_area = (max(xs) - min(xs)) * (max(ys) - min(ys))
        ratio = aabb_area / pa
        assert ratio > 1.5, f"角度 {ang} 投影退化成了水平矩形：ratio={ratio}"
        assert abs(pa - 20.0 * 3.0) < 0.2
        edges = sorted(math.hypot(hull[(i + 1) % len(hull)][0] - hull[i][0], hull[(i + 1) % len(hull)][1] - hull[i][1])
                       for i in range(len(hull)))
        assert len(edges) == 4
        assert abs(edges[0] - 3.0) < 0.02 and abs(edges[1] - 3.0) < 0.02
        assert abs(edges[2] - 20.0) < 0.02 and abs(edges[3] - 20.0) < 0.02


def test_pin_into_lower_pcb_substrate_and_exclusions(tmp_path: Path):
    a_objs = [dict(cx=0, cy=0, z0=-1.6, z1=0.0, w=30, d=30, name="pcbA")]
    b_objs = [
        dict(cx=0, cy=0, z0=-1.6, z1=0.0, w=30, d=30, name="pcbB"),
        dict(cx=5.0, cy=5.0, z0=-7.4, z1=-1.6, w=2.0, d=2.0, name="LONG1"),
    ]
    pb = [{"designator": "LONG1", "x_mm": 5.0, "y_mm": 5.0, "side": "bottom"}]
    a_p, b_p, _, pb_p, ta, tb = write_pair_files(tmp_path, a_objs, b_objs, [], pb)

    rep = run_analysis({
        "board_a": a_p, "board_b": b_p, "name_a": "下板", "name_b": "上板",
        "gap_mm": 5.0, "parts_b": pb_p, "out_dir": str(tmp_path / "out_pin"), "no_html": True,
    })
    assert rep["verdict"] == "collision"
    sub_hits = [c for c in rep["collisions"] if c["partB"] == "LONG1" and c["aIsSubstrate"]]
    assert len(sub_hits) == 1, rep["collisions"]
    assert abs(sub_hits[0]["maxPenetrationMm"] - 0.8) < 0.08
    assert sub_hits[0]["partA"] == "下板 PCB基板"
    assert any("parts" in w for w in rep["warnings"])

    rep_ex = run_analysis({
        "board_a": a_p, "board_b": b_p, "gap_mm": 5.0, "parts_b": pb_p,
        "exclude_pair": ["下板 PCB基板:LONG1"], "out_dir": str(tmp_path / "out_ex"), "no_html": True,
    })
    assert rep_ex["interferenceCount"] == 0 and rep_ex["verdict"] == "clear"
    assert len(rep_ex["excludedPairs"]) == 1
    assert rep_ex["excludedPairs"][0]["maxPenetrationMm"] > 0.7

    rep_sm = run_analysis({
        "board_a": a_p, "board_b": b_p, "gap_mm": 5.0, "parts_b": pb_p,
        "self_mate": "LONG1", "out_dir": str(tmp_path / "out_sm"), "no_html": True,
    })
    assert rep_sm["interferenceCount"] == 0
    assert any("self-mate" in e["reason"] for e in rep_sm["excludedPairs"])


def _read_png_rgb(path: Path):
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    off = 8
    w = h = None
    idat = []
    while off < len(data):
        ln = struct.unpack_from(">I", data, off)[0]
        tag = data[off + 4:off + 8]
        body = data[off + 8:off + 8 + ln]
        off += 12 + ln
        if tag == b"IHDR":
            w, h, bd, ct, comp, filt, inter = struct.unpack(">IIBBBBB", body)
            assert bd == 8 and ct == 2 and inter == 0
        elif tag == b"IDAT":
            idat.append(body)
        elif tag == b"IEND":
            break
    raw = zlib.decompress(b"".join(idat))
    stride = w * 3
    assert len(raw) == h * (stride + 1)
    pixels = bytearray()
    for y in range(h):
        row_start = y * (stride + 1)
        assert raw[row_start] == 0
        pixels.extend(raw[row_start + 1:row_start + 1 + stride])
    colors = set()
    lums = []
    for idx in range(0, w * h, 23):
        p = 3 * idx
        r, g, b = pixels[p], pixels[p + 1], pixels[p + 2]
        colors.add((r, g, b))
        lums.append(0.299 * r + 0.587 * g + 0.114 * b)
    mean = sum(lums) / len(lums)
    var = sum((v - mean) ** 2 for v in lums) / len(lums)
    return w, h, colors, var


def test_artifact_formats_png_obj_mtl_glb_html(tmp_path: Path):
    a_objs = [
        dict(cx=0, cy=0, z0=-1.6, z1=0.0, w=30, d=30, name="pcbA"),
        dict(cx=0, cy=0, z0=0.0, z1=4.2, w=10.0, d=8.0, name="CN7"),
    ]
    b_objs = [
        dict(cx=0, cy=0, z0=-1.6, z1=0.0, w=30, d=30, name="pcbB"),
        dict(cx=0, cy=0, z0=-3.5, z1=-1.6, w=5.0, d=4.0, name="Q10"),
    ]
    pa = [{"designator": "CN7", "x_mm": 0, "y_mm": 0, "side": "top"}]
    pb = [{"designator": "Q10", "x_mm": 0, "y_mm": 0, "side": "bottom"}]
    a_p, b_p, pa_p, pb_p, ta, tb = write_pair_files(tmp_path, a_objs, b_objs, pa, pb)

    out = tmp_path / "artifacts"
    rep = run_analysis({
        "board_a": a_p, "board_b": b_p, "name_a": "MCU控制板", "name_b": "功率板",
        "gap_mm": 5.0, "parts_a": pa_p, "parts_b": pb_p, "out_dir": str(out), "step_mm": 0.1,
    })
    assert rep["verdict"] == "collision"

    w, h, cols, var = _read_png_rgb(Path(rep["files"]["overviewPng"]))
    assert (w, h) == (1800, 1250)
    assert len(cols) > 10 and var > 100.0, f"总览图像素疑似纯色/空白：colors={len(cols)}, var={var}"
    assert len(rep["files"]["closeupPngs"]) >= 1
    cw, ch, ccols, cvar = _read_png_rgb(Path(rep["files"]["closeupPngs"][0]))
    assert (cw, ch) == (1400, 1000)
    assert len(ccols) > 10 and cvar > 100.0

    obj_lines = Path(rep["files"]["obj"]).read_text(encoding="utf-8").splitlines()
    nv = sum(1 for l in obj_lines if l.startswith("v "))
    nf = sum(1 for l in obj_lines if l.startswith("f "))
    assert nv == rep["meshInfo"]["a"]["vertices"] + rep["meshInfo"]["b"]["vertices"]
    assert nf == ta + tb
    assert rep["exportStats"]["objFaceConserved"] is True
    assert any(l.startswith("o COLLISION_") for l in obj_lines)
    assert "usemtl collision_red" in obj_lines
    max_idx = 0
    min_idx = 10**9
    for l in obj_lines:
        if l.startswith("f "):
            for tok in l.split()[1:]:
                vi = int(tok.split("/")[0])
                max_idx = max(max_idx, vi)
                min_idx = min(min_idx, vi)
    assert 1 <= min_idx and max_idx <= nv

    mtl_txt = Path(rep["files"]["mtl"]).read_text(encoding="utf-8")
    assert "newmtl collision_red" in mtl_txt and "Kd 0.9200" in mtl_txt

    glb_p = Path(rep["files"]["glb"])
    raw_glb = glb_p.read_bytes()
    magic, ver, length = struct.unpack_from("<4sII", raw_glb, 0)
    assert magic == b"glTF" and ver == 2 and length == len(raw_glb)
    jlen, jtype = struct.unpack_from("<II", raw_glb, 12)
    assert jtype == 0x4E4F534A
    assert 20 + jlen + 8 <= len(raw_glb)
    blen, btype = struct.unpack_from("<II", raw_glb, 20 + jlen)
    assert btype == 0x004E4942 and 20 + jlen + 8 + blen == len(raw_glb)
    gltf = read_glb(str(glb_p))
    assert gltf["asset"]["version"] == "2.0"
    assert len(gltf["meshes"]) >= 2 and len(gltf["accessors"]) >= 2
    assert any(m["pbrMetallicRoughness"]["baseColorFactor"][0] > 0.8 and m["pbrMetallicRoughness"]["baseColorFactor"][1] < 0.2
               for m in gltf["materials"])
    for bv in gltf["bufferViews"]:
        assert bv.get("byteOffset", 0) + bv["byteLength"] <= blen

    htxt = Path(rep["files"]["html"]).read_text(encoding="utf-8")
    assert "<canvas" in htxt and "getContext('webgl')" in htxt and "atob(" in htxt
    for token in ("显示下板", "显示上板", "高亮碰撞部位", "默认斜视", "顶视", "前视", "板间距 S"):
        assert token in htxt
    assert "http://" not in htxt and "https://" not in htxt
    m = re.search(r"var G = (\{.*?\});", htxt)
    assert m is not None
    gdict = json.loads(m.group(1))
    total_bytes = sum(len(base64.b64decode(v)) for v in gdict.values())
    assert total_bytes > 0 and total_bytes % 16 == 0
    assert total_bytes // 16 == rep["exportStats"]["htmlEmbeddedTris"] * 3

    md = Path(rep["files"]["markdown"]).read_text(encoding="utf-8")
    for token in ("插入深度", "建议最小 S", "重合宽×深", "最小挪位", "产物清单"):
        assert token in md

def test_collision_body_colors_and_true_overlap_prism():
    from types import SimpleNamespace
    from boardwise.assembly3d.render3d import (
        OVERLAP_RED, _overlap_lattice, _overlap_rects, _overlap_z_range, _part_base_color,
    )

    pa = SimpleNamespace(label="CN7", is_substrate=False, rgb=(120, 120, 120))
    pb = SimpleNamespace(label="Q10", is_substrate=False, rgb=(80, 80, 80))
    sub = SimpleNamespace(label="PCB", is_substrate=True, rgb=(30, 120, 80))

    ca = _part_base_color(pa, "A", True)
    cb = _part_base_color(pb, "B", True)
    assert ca[2] > ca[0] + 50 and ca[2] > 150, f"A 侧碰撞本体应为浅蓝，实际 {ca}"
    assert cb[0] > cb[2] + 50 and cb[0] > 180, f"B 侧碰撞本体应为浅橙，实际 {cb}"
    assert ca != OVERLAP_RED and cb != OVERLAP_RED and ca != (235, 32, 32) and cb != (235, 32, 32)
    assert _part_base_color(sub, "A", True)[1] > _part_base_color(sub, "A", True)[0] + 40

    c_fake = {
        "overlapZRangeAtWorstMm": [3.16, 4.26],
        "aZRangeAtWorstMm": [0.0, 4.26],
        "bZRangeAtWorstMm": [3.16, 5.0],
        "bboxMm": {"min": [7.4943, 31.4821, 3.16], "max": [12.4943, 36.384, 4.26]},
        "footprintStepMm": [0.1, 0.1],
    }
    zlo, zhi = _overlap_z_range(c_fake)
    azr, bzr = c_fake["aZRangeAtWorstMm"], c_fake["bZRangeAtWorstMm"]
    assert abs(zlo - max(azr[0], bzr[0])) < 1e-9 and abs(zhi - min(azr[1], bzr[1])) < 1e-9

    ix0, iy0, cw, cd = 7.4943, 31.4821, 0.1, 0.1
    pts = [(ix0 + (i + 0.5) * cw, iy0 + (j + 0.5) * cd) for i in range(50) for j in range(49)
           if not (i < 10 and j > 30)]
    c_fake["footprintPointsMm"] = [[round(x, 3), round(y, 3)] for x, y in pts]
    c_fake["footprintStepMm"] = [cw, cd]
    cells, cw_r, cd_r, xr, yr = _overlap_lattice(c_fake)
    rects = _overlap_rects(cells, xr, yr, cw_r, cd_r)
    area_rects = sum((x1 - x0) * (y1 - y0) for x0, x1, y0, y1 in rects)
    assert abs(area_rects - len(cells) * cw * cd) < 1e-3
    assert len(rects) < len(cells) / 5
    for i, ra in enumerate(rects):
        for rb in rects[i + 1:]:
            assert ra[1] <= rb[0] + 1e-6 or rb[1] <= ra[0] + 1e-6 or ra[3] <= rb[2] + 1e-6 or rb[3] <= ra[2] + 1e-6
    xs_p = [p[0] for p in pts]
    ys_p = [p[1] for p in pts]
    rx0 = min(r[0] for r in rects)
    rx1 = max(r[1] for r in rects)
    assert abs(rx0 - (min(xs_p) - 0.5 * cw)) < 0.01 and abs(rx1 - (max(xs_p) + 0.5 * cw)) < 0.01


def test_overview_xy_view_fit_15pct_margin_rotated_158(tmp_path: Path):
    from boardwise.assembly3d.render3d import fit_xy_view_transform

    lines, nv, _ = box_obj_lines(13.6, 34.8, 0.0, 4.26, 18.0, 7.0, name="CN7", rot_deg=158.0)
    b_lines, _b_nv, _ = box_obj_lines(10.0, 34.0, 3.16, 5.0, 5.2, 5.0, name="Q10")
    bar_p = tmp_path / "bar.obj"
    bar_p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    b_p = tmp_path / "q10.obj"
    b_p.write_text("\n".join(b_lines) + "\n", encoding="utf-8")
    ma = load_mesh(str(bar_p))
    mb = load_mesh(str(b_p))

    px0, py0, px1, py1 = 1152, 78, 1784, 656
    plot_box = (px0 + 104, py0 + 64, px1 - 24, py1 - 92)
    pts = []
    for m in (ma, mb):
        for i in range(m.tri_count):
            for k in range(3):
                vi = 3 * m.tris[3 * i + k]
                pts.append((m.verts[vi], m.verts[vi + 1]))
    proj, info = fit_xy_view_transform(pts, plot_box, margin_ratio=0.15)
    xs = [q[0] for q in pts]
    ys = [q[1] for q in pts]
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    sc = info[2]
    sxs = [proj(x, y)[0] for x, y in pts]
    sys_ = [proj(x, y)[1] for x, y in pts]
    assert min(sxs) - plot_box[0] >= 0.145 * (xmax - xmin) * sc, (min(sxs), plot_box)
    assert plot_box[2] - max(sxs) >= 0.145 * (xmax - xmin) * sc, (max(sxs), plot_box)
    assert min(sys_) - plot_box[1] >= 0.145 * (ymax - ymin) * sc, (min(sys_), plot_box)
    assert plot_box[3] - max(sys_) >= 0.145 * (ymax - ymin) * sc, (max(sys_), plot_box)
    hull = project_xy_convex_hull(ma.verts, ma.tris)
    assert len(hull) == 4
    ph = [proj(x, y) for x, y in hull]
    assert all(plot_box[0] + 12 < x < plot_box[2] - 12 and plot_box[1] + 12 < y < plot_box[3] - 12 for x, y in ph)
