"""合并 OBJ/MTL、彩色 GLB（glTF 2.0）与单文件可交互 WebGL HTML 导出（纯标准库）。"""

from __future__ import annotations

import base64
from array import array
import html
import json
import os
import struct
import sys

from .assemble import transform_vertices
from .render3d import _tri_normal


def _safe_o_name(s: str) -> str:
    return "".join(ch if (ch.isalnum() or ch in ("_", "-")) else "_" for ch in s)[:64]


def _partition_groups_exact(objs_a, objs_b, collisions, verts_a, tris_a, verts_b, tris_b):
    """精确划分（基板碰撞时仅取重叠 bbox 附近三角面为碰撞组，其它面留在基板组），面数严格守恒。"""
    col_labels = {}
    for c in collisions:
        col_labels.setdefault(c["partA"], []).append(c)
        col_labels.setdefault(c["partB"], []).append(c)
    groups = []
    for board, objs, verts, tris in (("A", objs_a, verts_a, tris_a), ("B", objs_b, verts_b, tris_b)):
        for o in objs:
            cs = col_labels.get(o.label)
            if not cs:
                groups.append((board, f"Board_{board}_{o.label}", list(o.tri_indices), False, o))
                continue
            if o.is_substrate:
                bbs = [c["bboxMm"] for c in cs]
                hi, rest = [], []
                for t in o.tri_indices:
                    b = 3 * t
                    i0, i1, i2 = 3 * tris[b], 3 * tris[b + 1], 3 * tris[b + 2]
                    cx = (verts[i0] + verts[i1] + verts[i2]) / 3.0
                    cy = (verts[i0 + 1] + verts[i1 + 1] + verts[i2 + 1]) / 3.0
                    cz = (verts[i0 + 2] + verts[i1 + 2] + verts[i2 + 2]) / 3.0
                    hit = False
                    for bb in bbs:
                        if (bb["min"][0] - 2.0 <= cx <= bb["max"][0] + 2.0
                                and bb["min"][1] - 2.0 <= cy <= bb["max"][1] + 2.0
                                and bb["min"][2] - 2.0 <= cz <= bb["max"][2] + 2.0):
                            hit = True
                            break
                    (hi if hit else rest).append(t)
                if rest:
                    groups.append((board, f"Board_{board}_{o.label}", rest, False, o))
                if hi:
                    gname = "COLLISION_" + _safe_o_name(o.label) + "_overlap"
                    groups.append((board, gname, hi, True, o))
            else:
                pair_names = []
                for c in cs:
                    nm = f"{_safe_o_name(c['shortA'])}_vs_{_safe_o_name(c['shortB'])}"
                    if nm not in pair_names:
                        pair_names.append(nm)
                gname = "COLLISION_" + "_".join(pair_names)[:90]
                groups.append((board, gname, list(o.tri_indices), True, o))
    return groups


def export_obj_mtl(out_dir: str, mesh_a, mesh_b, placement, objs_a, objs_b, collisions,
                   verts_b_world=None) -> dict:
    if verts_b_world is None:
        verts_b_world = transform_vertices(mesh_b.verts, placement)
    verts_a = mesh_a.verts
    tris_a = mesh_a.tris
    tris_b = mesh_b.tris
    nv_a = len(verts_a) // 3
    nv_b = len(verts_b_world) // 3
    total_expected = mesh_a.tri_count + mesh_b.tri_count

    groups = _partition_groups_exact(objs_a, objs_b, collisions, verts_a, tris_a, verts_b_world, tris_b)
    sum_group_tris = sum(len(g[2]) for g in groups)
    if sum_group_tris != total_expected:
        raise AssertionError(f"内部分组面数不守恒：{sum_group_tris} != {total_expected}")

    mtl_path = os.path.join(out_dir, "assembly.mtl")
    obj_path = os.path.join(out_dir, "assembly.obj")

    used_a = set()
    used_b = set()
    for g in groups:
        if g[0] == "A":
            used_a.update(int(mesh_a.tri_mat[t]) for t in g[2])
        else:
            used_b.update(int(mesh_b.tri_mat[t]) for t in g[2])

    mat_colors: dict[int, tuple[float, float, float]] = {}
    for mid in sorted(used_a | used_b):
        if mid < len(mesh_a.materials) and mesh_a.materials[mid][0] != "default":
            mat_colors[mid] = mesh_a.materials[mid][1]
        elif mid < len(mesh_b.materials):
            mat_colors[mid] = mesh_b.materials[mid][1]
        else:
            mat_colors[mid] = (0.74, 0.78, 0.82)

    with open(mtl_path, "w", encoding="utf-8", newline="\n") as mf:
        mf.write("# boardwise.assembly3d material library\n")
        mf.write("newmtl collision_red\nKa 0.30 0.02 0.02\nKd 0.9200 0.0800 0.0800\nKs 0.15 0.05 0.05\nNs 30.0\nd 1.0\nillum 2\n\n")
        for mid, (r, g, b) in sorted(mat_colors.items()):
            mf.write(f"newmtl mat_{mid}\nKa 0.20 0.20 0.20\nKd {r:.4f} {g:.4f} {b:.4f}\nKs 0.05 0.05 0.05\nNs 20.0\nd 1.0\nillum 2\n\n")

    faces_written = 0
    with open(obj_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("# boardwise.assembly3d combined assembly (Board A fixed, Board B transformed)\n")
        f.write("mtllib assembly.mtl\n")
        f.write(f"# vertices A={nv_a}, B={nv_b}; faces expected={total_expected}\n")
        for i in range(0, len(verts_a), 3):
            f.write(f"v {verts_a[i]:.5f} {verts_a[i + 1]:.5f} {verts_a[i + 2]:.5f}\n")
        for i in range(0, len(verts_b_world), 3):
            f.write(f"v {verts_b_world[i]:.5f} {verts_b_world[i + 1]:.5f} {verts_b_world[i + 2]:.5f}\n")

        for board, gname, tlist, is_col, o in groups:
            f.write(f"o {gname}\n")
            tris = tris_a if board == "A" else tris_b
            off = 0 if board == "A" else nv_a
            if is_col:
                f.write("usemtl collision_red\n")
                for t in tlist:
                    b = 3 * t
                    f.write(f"f {tris[b] + 1 + off} {tris[b + 1] + 1 + off} {tris[b + 2] + 1 + off}\n")
                    faces_written += 1
            else:
                tmat = mesh_a.tri_mat if board == "A" else mesh_b.tri_mat
                last_mid = None
                for t in tlist:
                    mid = int(tmat[t])
                    if mid != last_mid:
                        f.write(f"usemtl mat_{mid}\n")
                        last_mid = mid
                    b = 3 * t
                    f.write(f"f {tris[b] + 1 + off} {tris[b + 1] + 1 + off} {tris[b + 2] + 1 + off}\n")
                    faces_written += 1

    return {
        "obj": os.path.abspath(obj_path),
        "mtl": os.path.abspath(mtl_path),
        "facesWritten": faces_written,
        "facesExpected": total_expected,
        "faceConserved": faces_written == total_expected,
        "verticesWritten": nv_a + nv_b,
        "collisionGroupCount": sum(1 for g in groups if g[3]),
    }


def build_glb_bytes(objs_a, objs_b, collisions, verts_a, tris_a, tris_b, verts_b_world,
                    mesh_a, mesh_b) -> bytes:
    groups = _partition_groups_exact(objs_a, objs_b, collisions, verts_a, tris_a, verts_b_world, tris_b)
    nv_a = len(verts_a) // 3
    all_verts = array("f", verts_a)
    all_verts.extend(verts_b_world)
    if sys.byteorder != "little":
        all_verts.byteswap()
    pos_bytes = all_verts.tobytes()

    pmin = [float("inf")] * 3
    pmax = [float("-inf")] * 3
    total_nv = nv_a + len(verts_b_world) // 3
    for i in range(total_nv):
        for k in range(3):
            v = all_verts[3 * i + k]
            if v < pmin[k]:
                pmin[k] = v
            if v > pmax[k]:
                pmax[k] = v
    pmin = [round(v, 5) for v in pmin]
    pmax = [round(v, 5) for v in pmax]

    buffer_views = [{"buffer": 0, "byteOffset": 0, "byteLength": len(pos_bytes), "target": 34962}]
    accessors = [{"bufferView": 0, "byteOffset": 0, "componentType": 5126, "count": total_nv,
                  "type": "VEC3", "min": pmin, "max": pmax}]
    bin_parts = [pos_bytes]
    bin_len = len(pos_bytes)

    materials = []
    mat_lookup = {}
    meshes = []
    nodes = []

    def mat_index(rgba, name):
        key = tuple(round(float(x), 4) for x in rgba)
        if key in mat_lookup:
            return mat_lookup[key]
        mi = len(materials)
        mat_lookup[key] = mi
        materials.append({
            "name": name,
            "pbrMetallicRoughness": {
                "baseColorFactor": [round(float(x), 4) for x in rgba],
                "metallicFactor": 0.05,
                "roughnessFactor": 0.8,
            },
            "doubleSided": True,
        })
        return mi

    for board, gname, tlist, is_col, o in groups:
        if not tlist:
            continue
        arr = array("I")
        off = 0 if board == "A" else nv_a
        tris = tris_a if board == "A" else tris_b
        for t in tlist:
            b = 3 * t
            arr.append(tris[b] + off)
            arr.append(tris[b + 1] + off)
            arr.append(tris[b + 2] + off)
        if sys.byteorder != "little":
            arr.byteswap()
        raw = arr.tobytes()
        pad = (-bin_len) % 4
        if pad:
            bin_parts.append(b"\x00" * pad)
            bin_len += pad
        boff = bin_len
        bin_parts.append(raw)
        bin_len += len(raw)
        bvi = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": boff, "byteLength": len(raw), "target": 34963})
        ai = len(accessors)
        accessors.append({"bufferView": bvi, "byteOffset": 0, "componentType": 5125,
                          "count": len(arr), "type": "SCALAR"})

        if is_col:
            rgba, cname = [0.93, 0.08, 0.08, 1.0], "collision_red"
        elif o.is_substrate:
            rgba, cname = ([0.12, 0.50, 0.31, 1.0], "board_A_pcb") if board == "A" else ([0.66, 0.78, 0.88, 1.0], "board_B_pcb")
        else:
            rgba, cname = [o.rgb[0], o.rgb[1], o.rgb[2], 1.0], f"part_{gname[:20]}"
        mi = mat_index(rgba, cname)
        mshi = len(meshes)
        meshes.append({
            "name": gname,
            "primitives": [{"attributes": {"POSITION": 0}, "indices": ai, "material": mi}],
        })
        nodes.append({"name": gname, "mesh": mshi})

    bin_blob = b"".join(bin_parts)
    gltf = {
        "asset": {"version": "2.0", "generator": "boardwise.assembly3d (pure stdlib)"},
        "scene": 0,
        "scenes": [{"name": "Assembly", "nodes": list(range(len(nodes)))}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": materials,
        "accessors": accessors,
        "bufferViews": buffer_views,
        "buffers": [{"byteLength": len(bin_blob)}],
    }
    js = json.dumps(gltf, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    js_chunk = js + b" " * ((-len(js)) % 4)
    bin_chunk = bin_blob + b"\x00" * ((-len(bin_blob)) % 4)
    total_len = 12 + 8 + len(js_chunk) + 8 + len(bin_chunk)
    header = struct.pack("<4sII", b"glTF", 2, total_len)
    return (header
            + struct.pack("<II", len(js_chunk), 0x4E4F534A) + js_chunk
            + struct.pack("<II", len(bin_chunk), 0x004E4942) + bin_chunk)


def export_glb(path: str, objs_a, objs_b, collisions, verts_a, tris_a, tris_b, verts_b_world,
               mesh_a, mesh_b) -> dict:
    blob = build_glb_bytes(objs_a, objs_b, collisions, verts_a, tris_a, tris_b, verts_b_world, mesh_a, mesh_b)
    with open(path, "wb") as f:
        f.write(blob)
    parsed = read_glb(path)
    return {
        "glb": os.path.abspath(path),
        "bytes": len(blob),
        "meshes": len(parsed.get("meshes", [])),
        "materials": len(parsed.get("materials", [])),
    }


def read_glb(path: str) -> dict:
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 20:
        raise ValueError("GLB 文件过短")
    magic, version, length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2:
        raise ValueError(f"非法 GLB 头：magic={magic!r}, version={version}")
    if length != len(data):
        raise ValueError(f"GLB 声明长度 {length} 与实际 {len(data)} 不一致")
    jlen, jtype = struct.unpack_from("<II", data, 12)
    if jtype != 0x4E4F534A:
        raise ValueError("GLB 首 chunk 不是 JSON")
    js = json.loads(data[20:20 + jlen].decode("utf-8"))
    off = 20 + jlen
    if off < len(data):
        blen, btype = struct.unpack_from("<II", data, off)
        if btype != 0x004E4942 or off + 8 + blen != len(data):
            raise ValueError("GLB BIN chunk 长度不合法")
    return js


def _pack_group_tris(verts, tris, tlist):
    n = len(tlist) * 3
    buf = bytearray(n * 16)
    off = 0
    for t in tlist:
        b = 3 * t
        i0, i1, i2 = 3 * tris[b], 3 * tris[b + 1], 3 * tris[b + 2]
        nrm = _tri_normal(verts, i0, i1, i2) or (0.0, 0.0, 1.0)
        nix, niy, niz = int(round(nrm[0] * 127)), int(round(nrm[1] * 127)), int(round(nrm[2] * 127))
        for idx in (i0, i1, i2):
            struct.pack_into("<fff", buf, off, float(verts[idx]), float(verts[idx + 1]), float(verts[idx + 2]))
            struct.pack_into("<bbb", buf, off + 12, nix, niy, niz)
            buf[off + 15] = 0
            off += 16
    return buf


def export_html(path: str, name_a: str, name_b: str, placement, report: dict,
                objs_a, objs_b, verts_a, tris_a, verts_b_world, tris_b,
                collisions, html_max_tris: int = 120000, s_table: list | None = None) -> dict:
    groups = _partition_groups_exact(objs_a, objs_b, collisions, verts_a, tris_a, verts_b_world, tris_b)
    buckets = {"aBase": [], "bBase": [], "aCol": [], "bCol": []}
    for board, _gname, tlist, is_col, _o in groups:
        if board == "A":
            buckets["aCol" if is_col else "aBase"].extend(tlist)
        else:
            buckets["bCol" if is_col else "bBase"].extend(tlist)

    total_tris = sum(len(v) for v in buckets.values())
    budget = max(1000, int(html_max_tris))
    if total_tris > budget:
        col_count = len(buckets["aCol"]) + len(buckets["bCol"])
        remain = max(0, budget - min(col_count, budget))
        for key in ("aBase", "bBase"):
            lst = buckets[key]
            verts = verts_a if key == "aBase" else verts_b_world
            tris = tris_a if key == "aBase" else tris_b

            def score(t):
                b = 3 * t
                i0, i1, i2 = 3 * tris[b], 3 * tris[b + 1], 3 * tris[b + 2]
                ux = abs(verts[i0] - verts[i1]) + abs(verts[i1] - verts[i2])
                uy = abs(verts[i0 + 1] - verts[i1 + 1]) + abs(verts[i1 + 1] - verts[i2 + 1])
                return ux + uy

            lst.sort(key=score, reverse=True)
        each = remain // 2
        buckets["aBase"] = buckets["aBase"][:each]
        buckets["bBase"] = buckets["bBase"][:max(0, remain - len(buckets["aBase"]))]

    packed_b64 = {}
    tri_counts = {}
    for k, lst in buckets.items():
        raw = _pack_group_tris(verts_a if k.startswith("a") else verts_b_world,
                               tris_a if k.startswith("a") else tris_b, lst)
        packed_b64[k] = base64.b64encode(bytes(raw)).decode("ascii")
        tri_counts[k] = len(lst)

    s_max = max(30.0, placement.gap_mm * 2.0)
    embedded_tris = sum(tri_counts.values())
    s_table = s_table or []
    s_table_js = json.dumps(s_table, ensure_ascii=False)

    col_items_html = []
    for c in report["collisions"]:
        col_items_html.append(
            f"<li><b>{html.escape(c['shortA'])} ↔ {html.escape(c['shortB'])}</b><br>"
            f"插入深度 {c['maxPenetrationMm']:.2f} mm ｜ 超净高 {c['clearanceDeficitMm']:.2f} mm<br>"
            f"重合 {c['overlapSpanMm'][0]:.2f} × {c['overlapSpanMm'][1]:.2f} mm（{c['overlapAreaMm2']:.1f} mm²）<br>"
            f"<span class='req'>消除干涉建议 S ≥ {c['requiredGapMm']:.2f} mm</span></li>"
        )
    col_list_html = "".join(col_items_html) if col_items_html else "<li class='clear-item'>当前初始 S 下未检出碰撞（可拖动下方 S 滑块减小板间距观察靠近过程）。</li>"

    verdict_label = "发现结构干涉" if report["verdict"] == "collision" else "未发现结构干涉"
    banner_cls = "bad" if report["verdict"] == "collision" else "good"

    html_doc = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>__TITLE__</title>
<style>
* { box-sizing: border-box; }
html, body { margin: 0; height: 100%; font-family: "Microsoft YaHei", "PingFang SC", sans-serif; background: #eef2f6; color: #1d2633; overflow: hidden; }
#panel { position: fixed; left: 0; top: 0; bottom: 0; width: 368px; background: #ffffff; border-right: 1px solid #ccd5e0; display: flex; flex-direction: column; z-index: 5; }
#panel h1 { font-size: 16px; margin: 0; padding: 12px 14px; background: #1c2a3c; color: #fff; line-height: 1.4; }
.banner { margin: 10px 12px 6px; padding: 8px 10px; border-radius: 6px; font-weight: bold; font-size: 14px; }
.banner.bad { background: #fdeaea; color: #b51c1c; border: 1px solid #f0a8a8; }
.banner.good { background: #e8f7ee; color: #1d7a42; border: 1px solid #9fd8b4; }
.sec { padding: 8px 14px; font-size: 13px; border-bottom: 1px solid #eef1f5; }
.sec label { display: inline-flex; align-items: center; margin-right: 12px; cursor: pointer; }
#colBox { flex: 1; overflow-y: auto; padding: 6px 14px; font-size: 12.5px; line-height: 1.5; }
#colBox ul { margin: 0; padding-left: 18px; }
#colBox li { margin-bottom: 9px; padding-bottom: 7px; border-bottom: 1px dashed #e5eaf0; }
.req { color: #b51c1c; font-weight: bold; }
.clear-item { color: #1d7a42; font-weight: bold; }
#ctrl { padding: 10px 14px 12px; background: #f7f9fc; border-top: 1px solid #d8e0ea; font-size: 13px; }
#ctrl input[type=range] { width: 100%; margin: 6px 0; }
#ctrl input[type=number] { width: 84px; padding: 3px 6px; font-size: 13px; }
.btns { margin-top: 8px; display: flex; gap: 6px; flex-wrap: wrap; }
.btns button { flex: 1; padding: 6px 4px; font-size: 12.5px; cursor: pointer; border: 1px solid #b8c6d8; background: #fff; border-radius: 4px; color: #1d2f45; }
.btns button:hover { background: #e8f0fb; }
#sHint { margin-top: 6px; font-size: 12px; color: #b51c1c; font-weight: bold; line-height: 1.45; }
#sTableMini { margin-top: 6px; font-size: 11px; width: 100%; border-collapse: collapse; color: #445; }
#sTableMini td, #sTableMini th { border: 1px solid #dde4ee; padding: 2px 4px; text-align: center; }
#viewWrap { margin-left: 368px; height: 100%; position: relative; }
canvas { width: 100%; height: 100%; display: block; }
#tip { position: absolute; right: 14px; top: 12px; background: rgba(255,255,255,0.92); border: 1px solid #ccd5e0; border-radius: 6px; padding: 8px 12px; font-size: 12px; color: #445; pointer-events: none; line-height: 1.6; }
</style>
</head>
<body>
<div id="panel">
  <h1>__NAME_A__ × __NAME_B__<br>3D 装配交互确认器</h1>
  <div class="banner __BANNER_CLS__">初始 S = __S0__ mm：__VERDICT__（__NCOL__ 处）</div>
  <div class="sec">
    <label><input type="checkbox" id="cbA" checked> 显示下板</label>
    <label><input type="checkbox" id="cbB" checked> 显示上板</label>
    <label><input type="checkbox" id="cbHi" checked> 高亮碰撞部位</label>
  </div>
  <div id="colBox"><b style="font-size:13px">碰撞/净隙问题清单（初始 S）：</b><ul>__COL_ITEMS__</ul></div>
  <div id="ctrl">
    <div>板间距 S（mm）：<input type="number" id="sNum" min="0" max="__SMAX__" step="0.05" value="__S0__"></div>
    <input type="range" id="sRange" min="0" max="__SMAX__" step="0.05" value="__S0__">
    <div style="font-size:12px;color:#445">实时改变上板整体 Z 平移 dz（下板不动）</div>
    <div id="sHint"></div>
    <div class="btns">
      <button id="vIso">默认斜视</button>
      <button id="vTop">顶视</button>
      <button id="vFront">前视（看层间高度）</button>
    </div>
    <table id="sTableMini"><thead><tr><th>S (mm)</th><th>干涉处数</th></tr></thead><tbody></tbody></table>
  </div>
</div>
<div id="viewWrap">
  <canvas id="cv"></canvas>
  <div id="tip">左键拖动：旋转 3D 视角<br>滚轮：缩放 ｜ 右键拖动：平移<br>按钮切换预设视角与板间距 S<br>模型数据已内嵌本文件，无需联网</div>
</div>
<script>
(function() {
  var G = __GROUPS__;
  var S0 = __S0_NUM__;
  var TARGET = __TARGET__;
  var INIT_DIST = __DIST__;
  var STABLE = __STABLE__;

  var cv = document.getElementById('cv');
  var gl = cv.getContext('webgl') || cv.getContext('experimental-webgl');
  if (!gl) { alert('当前浏览器不支持 WebGL，请用 Chrome/Edge 打开'); return; }

  var vsSrc = [
    'attribute vec3 aPos;',
    'attribute vec3 aNrm;',
    'uniform mat4 uMVP;',
    'uniform mat4 uModel;',
    'uniform float uZShift;',
    'varying float vShade;',
    'void main() {',
    '  vec3 p = aPos; p.z += uZShift;',
    '  vec3 n = normalize(mat3(uModel[0].xyz, uModel[1].xyz, uModel[2].xyz) * aNrm);',
    '  vec3 L = normalize(vec3(-0.38, 0.52, 0.76));',
    '  float d = abs(dot(n, L));',
    '  vShade = 0.38 + 0.62 * d;',
    '  gl_Position = uMVP * vec4(p, 1.0);',
    '}'
  ].join('\\n');
  var fsSrc = [
    'precision mediump float;',
    'varying float vShade;',
    'uniform vec4 uColor;',
    'void main() { gl_FragColor = vec4(uColor.rgb * vShade, uColor.a); }'
  ].join('\\n');

  function compile(type, src) {
    var s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    return s;
  }
  var prog = gl.createProgram();
  gl.attachShader(prog, compile(gl.VERTEX_SHADER, vsSrc));
  gl.attachShader(prog, compile(gl.FRAGMENT_SHADER, fsSrc));
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));
  gl.useProgram(prog);

  var aPos = gl.getAttribLocation(prog, 'aPos');
  var aNrm = gl.getAttribLocation(prog, 'aNrm');
  var uMVP = gl.getUniformLocation(prog, 'uMVP');
  var uModel = gl.getUniformLocation(prog, 'uModel');
  var uZShift = gl.getUniformLocation(prog, 'uZShift');
  var uColor = gl.getUniformLocation(prog, 'uColor');

  function decodeGroup(b64) {
    var bin = atob(b64);
    var u8 = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
    var vbo = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bufferData(gl.ARRAY_BUFFER, u8, gl.STATIC_DRAW);
    return { vbo: vbo, count: Math.floor(u8.byteLength / 16) };
  }
  var meshes = { aBase: decodeGroup(G.aBase), bBase: decodeGroup(G.bBase), aCol: decodeGroup(G.aCol), bCol: decodeGroup(G.bCol) };

  var yaw = -52 * Math.PI / 180, pitch = 29 * Math.PI / 180, dist = INIT_DIST;
  var target = [TARGET[0], TARGET[1], TARGET[2]];

  function perspective(fovy, aspect, near, far) {
    var f = 1 / Math.tan(fovy / 2), nf = 1 / (near - far);
    return new Float32Array([f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0]);
  }
  function lookAt(ex, ey, ez, tx, ty, tz) {
    var zx = ex - tx, zy = ey - ty, zz = ez - tz;
    var zl = Math.sqrt(zx*zx + zy*zy + zz*zz); zx/=zl; zy/=zl; zz/=zl;
    var xx = 1 * zz - 0 * zy, xy = 0 * zx - 0 * zz, xz = 0 * zy - 1 * zx;
    var xl = Math.sqrt(xx*xx + xy*xy + xz*xz); xx/=xl; xy/=xl; xz/=xl;
    var yx = zy*xz - zz*xy, yy = zz*xx - zx*xz, yz = zx*xy - zy*xx;
    return new Float32Array([
      xx, yx, zx, 0,
      xy, yy, zy, 0,
      xz, yz, zz, 0,
      -(xx*ex + xy*ey + xz*ez), -(yx*ex + yy*ey + yz*ez), -(zx*ex + zy*ey + zz*ez), 1
    ]);
  }
  function mul(a, b) {
    var o = new Float32Array(16);
    for (var c = 0; c < 4; c++) for (var r = 0; r < 4; r++) {
      o[c*4+r] = a[r]*b[c*4] + a[4+r]*b[c*4+1] + a[8+r]*b[c*4+2] + a[12+r]*b[c*4+3];
    }
    return o;
  }

  function drawMesh(m, color, model, zShift) {
    if (m.count === 0) return;
    gl.bindBuffer(gl.ARRAY_BUFFER, m.vbo);
    gl.enableVertexAttribArray(aPos);
    gl.vertexAttribPointer(aPos, 3, gl.FLOAT, false, 16, 0);
    gl.enableVertexAttribArray(aNrm);
    gl.vertexAttribPointer(aNrm, 3, gl.BYTE, true, 16, 12);
    gl.uniform4f(uColor, color[0], color[1], color[2], 1.0);
    gl.uniformMatrix4fv(uModel, false, model);
    gl.uniform1f(uZShift, zShift);
    gl.drawArrays(gl.TRIANGLES, 0, m.count);
  }

  var I4 = new Float32Array([1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1]);

  function render() {
    var wrap = document.getElementById('viewWrap');
    var w = wrap.clientWidth, h = wrap.clientHeight;
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    gl.viewport(0, 0, w, h);
    gl.clearColor(0.95, 0.96, 0.98, 1.0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);

    var cp = Math.cos(pitch), sp = Math.sin(pitch);
    var ex = target[0] + dist * cp * Math.cos(yaw);
    var ey = target[1] + dist * cp * Math.sin(yaw);
    var ez = target[2] + dist * sp;
    var proj = perspective(38 * Math.PI / 180, w / Math.max(1, h), Math.max(0.5, dist * 0.01), dist * 40 + 2000);
    var view = lookAt(ex, ey, ez, target[0], target[1], target[2]);
    var vp = mul(proj, view);
    gl.uniformMatrix4fv(uMVP, false, vp);

    var sNow = parseFloat(document.getElementById('sNum').value);
    if (isNaN(sNow)) sNow = S0;
    var zShiftB = sNow - S0;

    var showA = document.getElementById('cbA').checked;
    var showB = document.getElementById('cbB').checked;
    var hi = document.getElementById('cbHi').checked;

    if (showA) {
      drawMesh(meshes.aBase, [0.45, 0.66, 0.54], I4, 0.0);
      drawMesh(meshes.aCol, hi ? [0.95, 0.12, 0.10] : [0.62, 0.74, 0.70], I4, 0.0);
    }
    if (showB) {
      drawMesh(meshes.bBase, [0.62, 0.76, 0.90], I4, zShiftB);
      drawMesh(meshes.bCol, hi ? [0.95, 0.10, 0.10] : [0.68, 0.80, 0.92], I4, zShiftB);
    }
  }

  var sRange = document.getElementById('sRange'), sNum = document.getElementById('sNum');
  function syncS(fromRange, val) {
    var v = parseFloat(val);
    if (isNaN(v)) v = S0;
    v = Math.max(0, Math.min(__SMAX_NUM__, v));
    if (fromRange) sNum.value = v.toFixed(2); else sRange.value = v;
    var dz = v - S0;
    var msg = '当前板间距 S = ' + v.toFixed(2) + ' mm（上板相对初始 Z 平移 ' + (dz >= 0 ? '+' : '') + dz.toFixed(2) + ' mm）';
    var best = null, bestDiff = 1e9;
    for (var i = 0; i < STABLE.length; i++) {
      var d = Math.abs(STABLE[i][0] - v);
      if (d < bestDiff) { bestDiff = d; best = STABLE[i]; }
    }
    if (best) {
      msg += '。邻近预计算档 S=' + best[0].toFixed(2) + ' mm 时干涉 ' + best[1] + ' 处';
    }
    document.getElementById('sHint').textContent = msg;
    render();
  }
  sRange.addEventListener('input', function() { syncS(true, sRange.value); });
  sNum.addEventListener('input', function() { syncS(false, sNum.value); });
  document.getElementById('cbA').addEventListener('change', render);
  document.getElementById('cbB').addEventListener('change', render);
  document.getElementById('cbHi').addEventListener('change', render);

  function setView(yDeg, pDeg, resetDist) {
    yaw = yDeg * Math.PI / 180; pitch = pDeg * Math.PI / 180;
    if (resetDist) { target = [TARGET[0], TARGET[1], TARGET[2]]; dist = INIT_DIST; }
    render();
  }
  document.getElementById('vIso').onclick = function() { setView(-52, 29, true); };
  document.getElementById('vTop').onclick = function() { setView(-90, 89.5, true); };
  document.getElementById('vFront').onclick = function() { setView(-90, 3.0, true); };

  var dragging = false, panning = false, lx = 0, ly = 0;
  cv.addEventListener('contextmenu', function(e) { e.preventDefault(); });
  cv.addEventListener('mousedown', function(e) {
    if (e.button === 0) { dragging = true; } else if (e.button === 2) { panning = true; }
    lx = e.clientX; ly = e.clientY;
  });
  window.addEventListener('mouseup', function() { dragging = false; panning = false; });
  window.addEventListener('mousemove', function(e) {
    if (!dragging && !panning) return;
    var dx = e.clientX - lx, dy = e.clientY - ly;
    lx = e.clientX; ly = e.clientY;
    if (dragging) {
      yaw -= dx * 0.0075;
      pitch += dy * 0.0075;
      if (pitch > 1.54) pitch = 1.54;
      if (pitch < -1.54) pitch = -1.54;
    } else if (panning) {
      var k = dist * 0.0014;
      var rx = -Math.sin(yaw), ry = Math.cos(yaw);
      target[0] -= (dx * rx) * k;
      target[1] -= (dx * ry) * k;
      target[2] += (dy * k);
    }
    render();
  });
  cv.addEventListener('wheel', function(e) {
    e.preventDefault();
    dist *= Math.exp(e.deltaY * 0.0012);
    if (dist < 3) dist = 3;
    if (dist > INIT_DIST * 12) dist = INIT_DIST * 12;
    render();
  }, { passive: false });
  window.addEventListener('resize', render);

  var tb = document.querySelector('#sTableMini tbody');
  for (var ti = 0; ti < STABLE.length; ti++) {
    var tr = document.createElement('tr');
    tr.innerHTML = '<td>' + STABLE[ti][0].toFixed(2) + '</td><td>' + STABLE[ti][1] + '</td>';
    tb.appendChild(tr);
  }
  window.__ASM3D_READY__ = true;
  window.__ASM3D_TRIS__ = __EMBEDDED_TRIS__;
  syncS(false, S0);
})();
</script>
</body>
</html>
"""

    xs0 = [o.bbox_world[0] for o in objs_a] + [o.bbox_world[0] for o in objs_b]
    xs1 = [o.bbox_world[3] for o in objs_a] + [o.bbox_world[3] for o in objs_b]
    ys0 = [o.bbox_world[1] for o in objs_a] + [o.bbox_world[1] for o in objs_b]
    ys1 = [o.bbox_world[4] for o in objs_a] + [o.bbox_world[4] for o in objs_b]
    z0 = min(o.bbox_world[2] for o in objs_a)
    z1 = max(o.bbox_world[5] for o in objs_b)
    tcx, tcy = 0.5 * (min(xs0) + max(xs1)), 0.5 * (min(ys0) + max(ys1))
    span = max(max(xs1) - min(xs0), max(ys1) - min(ys0), 20.0)

    replacements = {
        "__TITLE__": html.escape(f"{name_a} × {name_b} 3D 装配干涉交互查看器"),
        "__NAME_A__": html.escape(name_a),
        "__NAME_B__": html.escape(name_b),
        "__BANNER_CLS__": banner_cls,
        "__VERDICT__": verdict_label,
        "__NCOL__": str(report["interferenceCount"]),
        "__S0__": f"{placement.gap_mm:.2f}",
        "__S0_NUM__": repr(round(float(placement.gap_mm), 5)),
        "__SMAX__": f"{s_max:.2f}",
        "__SMAX_NUM__": repr(round(float(s_max), 5)),
        "__COL_ITEMS__": col_list_html,
        "__GROUPS__": json.dumps(packed_b64, separators=(",", ":")),
        "__TARGET__": json.dumps([round(tcx, 4), round(tcy, 4), round(0.5 * (z0 + z1), 4)]),
        "__DIST__": repr(round(float(max(50.0, span * 1.75)), 3)),
        "__STABLE__": s_table_js,
        "__EMBEDDED_TRIS__": str(embedded_tris),
    }
    for k, v in replacements.items():
        html_doc = html_doc.replace(k, v)
    if "http://" in html_doc or "https://" in html_doc:
        raise AssertionError("HTML 不应包含任何 http:// 或 https:// 外部引用")

    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(html_doc)
    return {
        "html": os.path.abspath(path),
        "bytes": len(html_doc.encode("utf-8")),
        "embeddedTriangles": embedded_tris,
        "triCountsByGroup": tri_counts,
    }
