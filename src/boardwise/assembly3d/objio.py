"""OBJ / ZIP 流式解析、连通壳体切分、PCB 基板识别与器件归属（纯标准库）。"""

from __future__ import annotations

from array import array
from dataclasses import dataclass, field
import math
import os
from pathlib import Path
import time
import zipfile

# 工业默认配色（0..1 RGB），无 MTL 或未知 usemtl 时按序分配
DEFAULT_PALETTE: list[tuple[float, float, float]] = [
    (0.74, 0.78, 0.82),
    (0.62, 0.68, 0.74),
    (0.80, 0.78, 0.72),
    (0.52, 0.60, 0.68),
    (0.86, 0.80, 0.62),
    (0.58, 0.66, 0.62),
    (0.76, 0.72, 0.78),
    (0.68, 0.72, 0.66),
]


@dataclass
class MeshData:
    verts: array  # array('f') 扁平 xyz
    tris: array  # array('i') 扁平三角形顶点索引（原始索引，未合并）
    tri_mat: array  # array('i') 每三角面材质索引
    tri_obj: array  # array('i') 每三角面对象名索引
    materials: list[tuple[str, tuple[float, float, float]]]
    obj_names: list[str]
    source: str
    source_kind: str  # "obj" | "zip"
    inner_obj_name: str
    mtl_name: str | None
    parse_seconds: float

    @property
    def tri_count(self) -> int:
        return len(self.tris) // 3

    @property
    def vertex_count(self) -> int:
        return len(self.verts) // 3


@dataclass
class Shell:
    index: int
    tri_indices: array
    bbox: tuple[float, float, float, float, float, float]
    centroid: tuple[float, float, float]
    xy_area: float
    z_thickness: float
    mat_id: int
    obj_name: str
    is_substrate: bool = False
    part_label: str = ""

    @property
    def xy_center(self) -> tuple[float, float]:
        return (0.5 * (self.bbox[0] + self.bbox[3]), 0.5 * (self.bbox[1] + self.bbox[4]))


@dataclass
class PartObject:
    label: str
    designator: str
    display_label: str
    board: str  # "A" | "B"
    mount_side: str  # "top" | "bottom" | "substrate"
    tri_indices: array
    bbox_local: tuple[float, float, float, float, float, float]
    centroid_local: tuple[float, float, float]
    rgb: tuple[float, float, float]
    is_substrate: bool = False
    is_unassigned: bool = False
    shell_count: int = 1
    bbox_world: tuple[float, float, float, float, float, float] = field(default=(0, 0, 0, 0, 0, 0))


def _parse_mtl_text(text: str) -> dict[str, tuple[float, float, float]]:
    mats: dict[str, tuple[float, float, float]] = {}
    cur: str | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        key = parts[0].lower()
        if key == "newmtl" and len(parts) >= 2:
            cur = parts[1]
            mats.setdefault(cur, (0.74, 0.78, 0.82))
        elif key == "kd" and cur is not None and len(parts) >= 4:
            try:
                r, g, b = float(parts[1]), float(parts[2]), float(parts[3])
                mats[cur] = (max(0.0, min(1.0, r)), max(0.0, min(1.0, g)), max(0.0, min(1.0, b)))
            except ValueError:
                pass
    return mats


def _decode_obj_bytes(raw: bytes) -> str:
    for enc in ("utf-8-sig", "gbk", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _parse_obj_stream(lines, source_label: str, source_kind: str, inner_name: str,
                      mtl_map: dict[str, dict[str, tuple[float, float, float]]],
                      default_mtl_text: str | None, t0: float) -> MeshData:
    verts = array("f")
    tris = array("i")
    tri_mat = array("i")
    tri_obj = array("i")
    v_append = verts.append
    t_append = tris.append
    tm_append = tri_mat.append
    to_append = tri_obj.append

    materials: list[tuple[str, tuple[float, float, float]]] = []
    mat_index_by_name: dict[str, int] = {}
    palette_cursor = 0

    def mat_id(name: str) -> int:
        nonlocal palette_cursor
        mid = mat_index_by_name.get(name)
        if mid is not None:
            return mid
        rgb = None
        for m in mtl_map.values():
            if name in m:
                rgb = m[name]
                break
        if rgb is None:
            rgb = DEFAULT_PALETTE[palette_cursor % len(DEFAULT_PALETTE)]
            palette_cursor += 1
        mid = len(materials)
        materials.append((name, rgb))
        mat_index_by_name[name] = mid
        return mid

    obj_names: list[str] = [inner_name or "default"]
    obj_index_by_name: dict[str, int] = {obj_names[0]: 0}
    cur_mat = mat_id("default")
    cur_obj = 0

    mtl_names: list[str] = []
    # 先收集 usemtl / mtllib 不行（mtllib 在首行），这里边解析边用延迟 MTL 表：先预扫首 200 行 mtllib
    # 由调用方保证 default_mtl_text / mtl_map 已尽量预载；首行 mtllib 在下方动态更新 mtl_map
    del mtl_names

    pending_mtllibs: list[str] = []

    for raw_line in lines:
        if not raw_line:
            continue
        c0 = raw_line[0]
        if c0 == "v":
            if len(raw_line) > 2 and raw_line[1] == " ":
                p = raw_line.split()
                if len(p) >= 4:
                    try:
                        v_append(float(p[1]))
                        v_append(float(p[2]))
                        v_append(float(p[3]))
                    except ValueError:
                        pass
        elif c0 == "f":
            if len(raw_line) > 2 and raw_line[1] == " ":
                p = raw_line.split()[1:]
                if len(p) >= 3:
                    nv3 = len(verts) // 3
                    idxs: list[int] = []
                    for tok in p:
                        if "/" in tok:
                            s = tok.split("/", 1)[0]
                        else:
                            s = tok
                        if not s:
                            continue
                        try:
                            vi = int(s)
                        except ValueError:
                            continue
                        if vi < 0:
                            vi = nv3 + vi
                        else:
                            vi -= 1
                        if vi < 0:
                            vi = 0
                        idxs.append(vi)
                    n = len(idxs)
                    if n >= 3:
                        i0 = idxs[0]
                        for k in range(1, n - 1):
                            t_append(i0)
                            t_append(idxs[k])
                            t_append(idxs[k + 1])
                            tm_append(cur_mat)
                            to_append(cur_obj)
        elif c0 == "u":
            if raw_line.startswith("usemtl"):
                parts = raw_line.split(None, 1)
                name = parts[1].strip() if len(parts) > 1 else "default"
                cur_mat = mat_id(name)
        elif c0 == "o" or c0 == "g":
            if (c0 == "o" and raw_line.startswith("o ")) or (c0 == "g" and raw_line.startswith("g ")):
                name = raw_line[2:].strip() or "default"
                oid = obj_index_by_name.get(name)
                if oid is None:
                    oid = len(obj_names)
                    obj_names.append(name)
                    obj_index_by_name[name] = oid
                cur_obj = oid
        elif c0 == "m":
            if raw_line.startswith("mtllib"):
                parts = raw_line.split()[1:]
                pending_mtllibs.extend(parts)

    # 若首行 mtllib 在预扫 64KB 之外或后续才遇到，这里补充载入的 mtl 颜色并回填已建材质
    for mname in pending_mtllibs:
        key = os.path.basename(mname.replace("\\", "/")).lower()
        if key not in mtl_map:
            continue
        for mname2, rgb2 in mtl_map[key].items():
            if mname2 in mat_index_by_name:
                mid2 = mat_index_by_name[mname2]
                materials[mid2] = (mname2, rgb2)
    # 回填 default 材质颜色（若 default 未在 mtl 中显式定义，给它工业浅灰蓝）
    if not materials:
        materials.append(("default", DEFAULT_PALETTE[0]))
    _ = default_mtl_text, t0
    return MeshData(
        verts=verts,
        tris=tris,
        tri_mat=tri_mat,
        tri_obj=tri_obj,
        materials=materials,
        obj_names=obj_names,
        source=source_label,
        source_kind=source_kind,
        inner_obj_name=inner_name,
        mtl_name=next(iter(mtl_map.keys()), None),
        parse_seconds=time.perf_counter() - t0,
    )


def load_mesh(path_str: str) -> MeshData:
    """读取 .obj 或立创 .zip（内部含 .obj 与可选 .mtl，支持非 ASCII 文件名）。"""
    t0 = time.perf_counter()
    p = Path(path_str)
    if not p.is_file():
        raise FileNotFoundError(f"输入模型文件不存在：{path_str}")
    ext = p.suffix.lower()
    if ext == ".obj":
        raw = p.read_bytes()
        mtl_map: dict[str, dict[str, tuple[float, float, float]]] = {}
        # 预扫描 mtllib 引用并从同目录读取 .mtl
        text_head = _decode_obj_bytes(raw[:65536])
        for line in text_head.splitlines():
            if line.startswith("mtllib"):
                for mname in line.split()[1:]:
                    cand = p.parent / mname
                    if not cand.is_file():
                        cand = p.parent / os.path.basename(mname)
                    if cand.is_file():
                        mtl_map[cand.name.lower()] = _parse_mtl_text(cand.read_text(encoding="utf-8", errors="replace"))
                        break
        mesh = _parse_obj_stream(_decode_obj_bytes(raw).splitlines(), str(p.resolve()), "obj", p.name, mtl_map, None, t0)
        mesh.parse_seconds = time.perf_counter() - t0
        return mesh
    if ext == ".zip":
        with zipfile.ZipFile(p, "r") as zf:
            infos = [zi for zi in zf.infolist() if not zi.is_dir()]
            obj_infos = [zi for zi in infos if zi.filename.lower().endswith(".obj")]
            if not obj_infos:
                raise ValueError(f"ZIP 内未找到 .obj 模型文件：{path_str}")
            obj_infos.sort(key=lambda zi: zi.file_size, reverse=True)
            chosen = obj_infos[0]
            mtl_texts: dict[str, str] = {}
            for zi in infos:
                if zi.filename.lower().endswith(".mtl"):
                    # ZipInfo 直传 zf.read 可正确处理非 ASCII 名
                    mtl_texts[zi.filename.lower()] = _decode_obj_bytes(zf.read(zi))
                    mtl_texts[os.path.basename(zi.filename.replace("\\", "/")).lower()] = mtl_texts[zi.filename.lower()]
            raw = zf.read(chosen)
        text = _decode_obj_bytes(raw)
        mtl_map: dict[str, dict[str, tuple[float, float, float]]] = {}
        for line in text.splitlines():
            if line.startswith("mtllib"):
                names = line.split()[1:]
                matched = False
                for mname in names:
                    key = os.path.basename(mname.replace("\\", "/")).lower()
                    if key in mtl_texts:
                        mtl_map[key] = _parse_mtl_text(mtl_texts[key])
                        matched = True
                if not matched and mtl_texts:
                    # 立创 ZIP 内只有一份 mtl 而 mtllib 名有编码差异时，直接采用唯一 mtl
                    first_txt = next(iter(mtl_texts.values()))
                    mtl_map["__zip_default__.mtl"] = _parse_mtl_text(first_txt)
        if not mtl_map and mtl_texts:
            mtl_map[next(iter(mtl_texts.keys()))] = _parse_mtl_text(next(iter(mtl_texts.values())))
        mesh = _parse_obj_stream(text.splitlines(), str(p.resolve()), "zip", chosen.filename, mtl_map, None, t0)
        mesh.parse_seconds = time.perf_counter() - t0
        return mesh
    raise ValueError(f"不支持的输入格式（仅支持 .obj / .zip）：{path_str}")


def split_shells(mesh: MeshData, quant_mm: float = 1e-3) -> list[Shell]:
    """按量化坐标合并重合顶点（1e-3 mm），并查集按共享顶点切分连通壳体。"""
    verts = mesh.verts
    tris = mesh.tris
    nv = len(verts) // 3
    nt = len(tris) // 3
    if nt == 0:
        return []
    inv_q = 1.0 / quant_mm
    raw_to_canon = array("i", [0]) * nv
    canon_lookup: dict[tuple[int, int, int], int] = {}
    canon_xyz = array("f")
    for i in range(nv):
        x, y, z = verts[3 * i], verts[3 * i + 1], verts[3 * i + 2]
        key = (int(round(x * inv_q)), int(round(y * inv_q)), int(round(z * inv_q)))
        cid = canon_lookup.get(key)
        if cid is None:
            cid = len(canon_xyz) // 3
            canon_lookup[key] = cid
            canon_xyz.append(x)
            canon_xyz.append(y)
            canon_xyz.append(z)
        raw_to_canon[i] = cid

    nc = len(canon_xyz) // 3
    parent = list(range(nc))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    # 先完成全部并查集合并，再按最终根分组（禁止边合并边按临时根分组，否则同一壳体被拆散）
    for t in range(nt):
        i0 = raw_to_canon[tris[3 * t]]
        i1 = raw_to_canon[tris[3 * t + 1]]
        i2 = raw_to_canon[tris[3 * t + 2]]
        r0 = find(i0)
        r1 = find(i1)
        if r0 != r1:
            parent[r1] = r0
        r01 = find(i0)
        r2 = find(i2)
        if r01 != r2:
            parent[r2] = r01

    groups: dict[int, list[int]] = {}
    for t in range(nt):
        root = find(raw_to_canon[tris[3 * t]])
        grp = groups.get(root)
        if grp is None:
            groups[root] = [t]
        else:
            grp.append(t)

    shells: list[Shell] = []
    for tri_list in groups.values():
        xmin = ymin = zmin = math.inf
        xmax = ymax = zmax = -math.inf
        sx = sy = sz = 0.0
        cnt = 0
        mat_first = mesh.tri_mat[tri_list[0]]
        obj_first = mesh.obj_names[mesh.tri_obj[tri_list[0]]]
        arr = array("i", tri_list)
        for t in tri_list:
            for k in range(3):
                vi = 3 * tris[3 * t + k]
                x, y, z = verts[vi], verts[vi + 1], verts[vi + 2]
                if x < xmin:
                    xmin = x
                if x > xmax:
                    xmax = x
                if y < ymin:
                    ymin = y
                if y > ymax:
                    ymax = y
                if z < zmin:
                    zmin = z
                if z > zmax:
                    zmax = z
                sx += x
                sy += y
                sz += z
                cnt += 1
        w = float(xmax - xmin)
        d = float(ymax - ymin)
        shells.append(Shell(
            index=len(shells),
            tri_indices=arr,
            bbox=(xmin, ymin, zmin, xmax, ymax, zmax),
            centroid=(sx / cnt if cnt else 0.0, sy / cnt if cnt else 0.0, sz / cnt if cnt else 0.0),
            xy_area=w * d,
            z_thickness=float(zmax - zmin),
            mat_id=mat_first,
            obj_name=obj_first,
        ))
    shells.sort(key=lambda s: (-s.xy_area, s.bbox[2], s.bbox[0]))
    for idx, s in enumerate(shells):
        s.index = idx
    return shells


def detect_substrate(mesh: MeshData, shells: list[Shell], top_z_hint: float = 0.0) -> tuple[set[int], float, float]:
    """识别 PCB 基板壳体集合（最大 XY 薄片壳体或槽分割大平板），返回 (壳体索引集, 基板最低z, 基板最高z)。"""
    if not shells:
        raise ValueError("模型没有任何三角面/壳体，无法识别 PCB 基板")
    max_xy = max(s.xy_area for s in shells)
    gx0 = min(s.bbox[0] for s in shells)
    gy0 = min(s.bbox[1] for s in shells)
    gx1 = max(s.bbox[3] for s in shells)
    gy1 = max(s.bbox[4] for s in shells)
    board_area = max(1e-9, (gx1 - gx0) * (gy1 - gy0))

    chosen: set[int] = set()
    for s in shells:
        is_big = s.xy_area >= 0.40 * max_xy
        near_top_flat = (
            s.xy_area >= 0.35 * board_area
            and s.z_thickness <= 5.0
            and abs(s.bbox[2] - top_z_hint) <= 6.0
        )
        if is_big or near_top_flat:
            chosen.add(s.index)
            s.is_substrate = True
    if not chosen:
        s0 = shells[0]
        chosen.add(s0.index)
        s0.is_substrate = True
    z_min = min(shells[i].bbox[2] for i in chosen)
    z_max = max(shells[i].bbox[5] for i in chosen)
    return chosen, z_min, z_max


def tri_bbox_from_indices(verts: array, tris: array, tri_indices) -> tuple[float, float, float, float, float, float]:
    xmin = ymin = zmin = math.inf
    xmax = ymax = zmax = -math.inf
    for t in tri_indices:
        b = 3 * t
        i0 = 3 * tris[b]
        i1 = 3 * tris[b + 1]
        i2 = 3 * tris[b + 2]
        x0, y0, z0 = verts[i0], verts[i0 + 1], verts[i0 + 2]
        x1, y1, z1 = verts[i1], verts[i1 + 1], verts[i1 + 2]
        x2, y2, z2 = verts[i2], verts[i2 + 1], verts[i2 + 2]
        if x0 < xmin:
            xmin = x0
        if x1 < xmin:
            xmin = x1
        if x2 < xmin:
            xmin = x2
        if x0 > xmax:
            xmax = x0
        if x1 > xmax:
            xmax = x1
        if x2 > xmax:
            xmax = x2
        if y0 < ymin:
            ymin = y0
        if y1 < ymin:
            ymin = y1
        if y2 < ymin:
            ymin = y2
        if y0 > ymax:
            ymax = y0
        if y1 > ymax:
            ymax = y1
        if y2 > ymax:
            ymax = y2
        if z0 < zmin:
            zmin = z0
        if z1 < zmin:
            zmin = z1
        if z2 < zmin:
            zmin = z2
        if z0 > zmax:
            zmax = z0
        if z1 > zmax:
            zmax = z1
        if z2 > zmax:
            zmax = z2
    return (xmin, ymin, zmin, xmax, ymax, zmax)


def build_part_objects(
    mesh: MeshData,
    shells: list[Shell],
    sub_indices: set[int],
    sub_z_min: float,
    sub_z_max: float,
    board: str,
    board_name: str,
    parts_list: list[dict] | None,
    match_radius_mm: float = 8.0,
    top_z_local: float = 0.0,
) -> tuple[list[PartObject], list[str]]:
    """基板合并为一个对象；非基板壳体就近贪心归属器件；未匹配壳体独立保留不丢弃。"""
    warnings: list[str] = []
    objects: list[PartObject] = []
    used_labels: set[str] = set()

    def uniq(label: str) -> str:
        if label not in used_labels:
            used_labels.add(label)
            return label
        k = 2
        while f"{label}#{k}" in used_labels:
            k += 1
        out = f"{label}#{k}"
        used_labels.add(out)
        return out

    def merge_shell_objects(label: str, designator: str, display: str, sh_list: list[Shell],
                            mount_side: str, is_sub: bool = False, is_un: bool = False) -> PartObject:
        tidx = array("i")
        for s in sh_list:
            tidx.extend(s.tri_indices)
        bb = tri_bbox_from_indices(mesh.verts, mesh.tris, tidx)
        cx = sum(s.centroid[0] for s in sh_list) / len(sh_list)
        cy = sum(s.centroid[1] for s in sh_list) / len(sh_list)
        cz = sum(s.centroid[2] for s in sh_list) / len(sh_list)
        rgb = mesh.materials[sh_list[0].mat_id][1] if sh_list and sh_list[0].mat_id < len(mesh.materials) else DEFAULT_PALETTE[0]
        for s in sh_list:
            s.part_label = label
        return PartObject(
            label=label, designator=designator, display_label=display, board=board,
            mount_side=mount_side, tri_indices=tidx, bbox_local=bb,
            centroid_local=(cx, cy, cz), rgb=rgb, is_substrate=is_sub,
            is_unassigned=is_un, shell_count=len(sh_list),
        )

    sub_shells = [s for s in shells if s.index in sub_indices]
    if sub_shells:
        sub_label = uniq(f"{board_name} PCB基板")
        sub_disp = "下板基板" if board_name == "下板" else ("上板基板" if board_name == "上板" else f"{board_name}基板")
        objects.append(merge_shell_objects(sub_label, "PCB", sub_disp, sub_shells, "substrate", is_sub=True))

    non_sub = [s for s in shells if s.index not in sub_indices]

    def shell_side(s: Shell) -> str:
        cz = s.centroid[2]
        if cz > max(sub_z_max, top_z_local) + 0.01:
            return "top"
        if cz < sub_z_min - 0.01:
            return "bottom"
        return "top" if cz >= 0.5 * (sub_z_min + sub_z_max) else "bottom"

    for s in non_sub:
        s_side = shell_side(s)
        s._side = s_side  # type: ignore[attr-defined]

    parts = list(parts_list or [])
    assigned: dict[int, list[Shell]] = {i: [] for i in range(len(parts))}
    shell_to_part: dict[int, int] = {}

    candidates: list[tuple[float, int, int]] = []
    for si, s in enumerate(non_sub):
        cx, cy = s.xy_center
        for pi, p in enumerate(parts):
            try:
                px, py = float(p["x_mm"]), float(p["y_mm"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"parts 清单第 {pi} 项缺少有效 x_mm/y_mm：{p!r}") from exc
            pside = str(p.get("side", "")).lower()
            if pside in ("top", "bottom") and pside != s._side:  # type: ignore[attr-defined]
                continue
            d = math.hypot(cx - px, cy - py)
            if d <= match_radius_mm:
                candidates.append((d, si, pi))
    candidates.sort(key=lambda c: (c[0], c[1], c[2]))
    for d, si, pi in candidates:
        if si in shell_to_part:
            continue
        shell_to_part[si] = pi
        assigned[pi].append(non_sub[si])

    if parts_list is None:
        warnings.append(f"{board} 板未提供 parts 位号清单，非基板壳体按位置标签命名（建议传 --parts-{board.lower()} 获得位号标注）")

    for pi, shs in sorted(assigned.items(), key=lambda kv: str(parts[kv[0]].get("designator", kv[0]))):
        if not shs:
            continue
        des = str(parts[pi].get("designator") or f"器件{pi}").strip() or f"器件{pi}"
        label = uniq(des)
        pside = str(parts[pi].get("side", "")).lower()
        mside = pside if pside in ("top", "bottom") else shs[0]._side  # type: ignore[attr-defined]
        objects.append(merge_shell_objects(label, des, label, shs, mside))

    unmatched = [s for si, s in enumerate(non_sub) if si not in shell_to_part]
    for s in unmatched:
        cx, cy = s.xy_center
        cz = s.centroid[2]
        label = uniq(f"未归属壳体@ ({cx:.1f},{cy:.1f},{cz:.1f})")
        objects.append(merge_shell_objects(label, "", label, [s], s._side, is_un=True))  # type: ignore[attr-defined]

    if unmatched:
        warnings.append(f"{board} 板有 {len(unmatched)} 个非基板壳体未匹配到器件位号（已保留为独立对象参与碰撞检测，未丢弃）")

    return objects, warnings


def load_board_summary(mesh: MeshData, shells: list[Shell]) -> dict:
    return {
        "file": mesh.source,
        "format": mesh.source_kind,
        "innerObj": mesh.inner_obj_name,
        "mtl": mesh.mtl_name,
        "triangles": mesh.tri_count,
        "vertices": mesh.vertex_count,
        "shells": len(shells),
        "parseSeconds": round(mesh.parse_seconds, 4),
    }
