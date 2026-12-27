"""精确竖直射线材料区间干涉检测（局部自适应步长 + 空间哈希桶 + 法线定向防翻转）。"""

from __future__ import annotations

import math
from typing import Iterable

from .objio import PartObject, tri_bbox_from_indices

EPS_DEDUP_Z = 1e-4
EPS_BARY = 1e-7
EPS_SEG_MIN = 1e-3
EPS_OVERLAP = 1e-3


def material_intervals(hits: Iterable[tuple[float, int]]) -> list[tuple[float, float]]:
    """由竖直射线交点 (z, nz_sign) 构造实体材料 Z 区间。

    规则：
    - 相邻 |z 差| < 1e-4 mm 且同法线方向的交点合并去重（消除共边重复命中）；
      同平面一正一反的交点保持进入在前、穿出在后（厚度为 0 的薄片不会误生成实心段）。
    - 自下而上扫描：遇 nz_sign < 0（朝下外法线，射线进入实体）depth 加 1（depth==0 时记 seg_start）；
      遇 nz_sign > 0（朝上外法线，穿出实体）depth = max(0, depth-1)，回到 0 且段长 > 1e-3 输出区间。
    - 扫描结束仍未闭合的开口尾段直接丢弃（缺顶盖/非水密网格绝不把开放尾段翻成实心假重叠）。
    """
    items = sorted(hits, key=lambda h: (h[0], 0 if h[1] < 0 else 1))
    merged: list[tuple[float, int]] = []
    for z, s in items:
        sg = -1 if s < 0 else 1
        if merged and abs(z - merged[-1][0]) < EPS_DEDUP_Z and merged[-1][1] == sg:
            continue
        merged.append((float(z), sg))

    intervals: list[tuple[float, float]] = []
    depth = 0
    seg_start: float | None = None
    for z, sg in merged:
        if sg < 0:
            if depth == 0:
                seg_start = z
            depth += 1
        else:
            if depth > 0:
                depth -= 1
                if depth == 0:
                    if seg_start is not None and (z - seg_start) > EPS_SEG_MIN:
                        intervals.append((seg_start, z))
                    seg_start = None
    return intervals


class _TriGrid:
    """单个对象在候选对 XY 重叠矩形内的三角面投影空间哈希与预计算平面参数。"""

    __slots__ = ("cell", "patches", "buckets")

    def __init__(self, verts, tris, tri_indices, rect, step_mm: float):
        self.cell = max(1.0, step_mm * 8.0)
        self.patches: list[tuple] = []
        self.buckets: dict[tuple[int, int], list[int]] = {}
        rx0, ry0, rx1, ry1 = rect
        cell = self.cell
        inv_cell = 1.0 / cell
        for t in tri_indices:
            b = 3 * t
            i0 = 3 * tris[b]
            i1 = 3 * tris[b + 1]
            i2 = 3 * tris[b + 2]
            ax, ay, az = verts[i0], verts[i0 + 1], verts[i0 + 2]
            bx, by, bz = verts[i1], verts[i1 + 1], verts[i1 + 2]
            cx, cy, cz = verts[i2], verts[i2 + 1], verts[i2 + 2]
            tx0 = ax if ax < bx else bx
            if cx < tx0:
                tx0 = cx
            tx1 = ax if ax > bx else bx
            if cx > tx1:
                tx1 = cx
            if tx1 < rx0 or tx0 > rx1:
                continue
            ty0 = ay if ay < by else by
            if cy < ty0:
                ty0 = cy
            ty1 = ay if ay > by else by
            if cy > ty1:
                ty1 = cy
            if ty1 < ry0 or ty0 > ry1:
                continue
            ux, uy, uz = bx - ax, by - ay, bz - az
            vx, vy, vz = cx - ax, cy - ay, cz - az
            den = ux * vy - vx * uy
            if abs(den) < 1e-12:
                continue
            pi = len(self.patches)
            self.patches.append((ax, ay, az, ux, uy, uz, vx, vy, vz, 1.0 / den, -1 if den < 0 else 1))
            ix0 = int(math.floor(tx0 * inv_cell))
            ix1 = int(math.floor(tx1 * inv_cell))
            iy0 = int(math.floor(ty0 * inv_cell))
            iy1 = int(math.floor(ty1 * inv_cell))
            for ix in range(ix0, ix1 + 1):
                for iy in range(iy0, iy1 + 1):
                    key = (ix, iy)
                    lst = self.buckets.get(key)
                    if lst is None:
                        self.buckets[key] = [pi]
                    else:
                        lst.append(pi)

    def intervals_at(self, x: float, y: float) -> list[tuple[float, float]]:
        b = self.buckets.get((int(math.floor(x / self.cell)), int(math.floor(y / self.cell))))
        if not b:
            return []
        patches = self.patches
        hits: list[tuple[float, int]] = []
        for pi in b:
            ax, ay, az, ux, uy, uz, vx, vy, vz, inv_d, sgn = patches[pi]
            px = x - ax
            py = y - ay
            u = (px * vy - vx * py) * inv_d
            if u < -EPS_BARY:
                continue
            v = (ux * py - px * uy) * inv_d
            if v < -EPS_BARY or u + v > 1.0 + EPS_BARY:
                continue
            z = az + u * uz + v * vz
            hits.append((z, sgn))
        return material_intervals(hits)


def ray_material_intervals(verts, tris, tri_indices, x: float, y: float) -> list[tuple[float, float]]:
    """公开辅助：对指定三角面集合在 (x, y) 处求精确材料 Z 区间（用于单测/诊断）。"""
    g = _TriGrid(verts, tris, tri_indices, (-1e9, -1e9, 1e9, 1e9), 0.1)
    return g.intervals_at(x, y)


def suggested_min_shift(oa: PartObject, ob: PartObject) -> dict:
    ax0, ay0, _, ax1, ay1, _ = oa.bbox_world
    bx0, by0, _, bx1, by1, _ = ob.bbox_world
    opts = [
        ("+X", ax1 - bx0),
        ("-X", bx1 - ax0),
        ("+Y", ay1 - by0),
        ("-Y", by1 - ay0),
    ]
    opts_pos = [(ax, d) for ax, d in opts if d > 0]
    if not opts_pos:
        return {
            "movePart": ob.display_label, "axis": "+X", "deltaMm": 0.0,
            "note": "两对象 XY 包围盒无正宽度重叠或已分离；基于包围盒快速估算，最终以 3D 复核为准",
        }
    axis, d = min(opts_pos, key=lambda t: t[1])
    return {
        "movePart": ob.display_label,
        "axis": axis,
        "deltaMm": round(d, 4),
        "note": "基于两对象 XY 包围盒重叠区间的快速估算方向，供挪位参考，最终以 3D 复核为准",
    }


def _evaluate_pair(oa: PartObject, ob: PartObject, verts_a, tris_a, verts_b, tris_b,
                   step_mm: float, clearance_mm: float, gap_mm: float) -> dict | None:
    ax0, ay0, _, ax1, ay1, _ = oa.bbox_world
    bx0, by0, _, bx1, by1, _ = ob.bbox_world
    ix0 = max(ax0, bx0)
    ix1 = min(ax1, bx1)
    iy0 = max(ay0, by0)
    iy1 = min(ay1, by1)
    if ix1 - ix0 <= 1e-6 or iy1 - iy0 <= 1e-6:
        return None

    nx = max(1, int(math.ceil((ix1 - ix0) / step_mm - 1e-9)))
    ny = max(1, int(math.ceil((iy1 - iy0) / step_mm - 1e-9)))
    cw = (ix1 - ix0) / nx
    cd = (iy1 - iy0) / ny
    rect = (ix0, iy0, ix1, iy1)

    ga = _TriGrid(verts_a, tris_a, oa.tri_indices, rect, step_mm)
    gb = _TriGrid(verts_b, tris_b, ob.tri_indices, rect, step_mm)
    if not ga.patches or not gb.patches:
        return None

    hits: list[tuple] = []  # (x, y, z_mid, pen, z_lo, z_hi, a0, a1, b0, b1)
    min_clear_gap = math.inf
    min_clear_xy = (0.0, 0.0)

    for i in range(nx):
        x = ix0 + (i + 0.5) * cw
        for j in range(ny):
            y = iy0 + (j + 0.5) * cd
            ia = ga.intervals_at(x, y)
            if not ia:
                continue
            ib = gb.intervals_at(x, y)
            if not ib:
                continue
            total_ov = 0.0
            best_seg = 0.0
            best_mid = 0.0
            best_lo = best_hi = 0.0
            best_a = best_b = (0.0, 0.0)
            z_lo_all = math.inf
            z_hi_all = -math.inf
            for a0, a1 in ia:
                for b0, b1 in ib:
                    lo = a0 if a0 > b0 else b0
                    hi = a1 if a1 < b1 else b1
                    if hi > lo:
                        length = hi - lo
                        total_ov += length
                        if lo < z_lo_all:
                            z_lo_all = lo
                        if hi > z_hi_all:
                            z_hi_all = hi
                        if length > best_seg:
                            best_seg = length
                            best_mid = 0.5 * (lo + hi)
                            best_lo, best_hi = lo, hi
                            best_a, best_b = (a0, a1), (b0, b1)
            if total_ov > EPS_OVERLAP:
                hits.append((x, y, best_mid, best_seg, best_lo, best_hi, best_a[0], best_a[1], best_b[0], best_b[1]))
            elif clearance_mm > 0.0:
                # 计算该点竖向最近净隙（非重叠区间之间的最小垂向距离）
                g_here = math.inf
                for a0, a1 in ia:
                    for b0, b1 in ib:
                        if b0 >= a1:
                            g = b0 - a1
                        elif a0 >= b1:
                            g = a0 - b1
                        else:
                            g = 0.0
                        if g < g_here:
                            g_here = g
                if g_here < min_clear_gap:
                    min_clear_gap = g_here
                    min_clear_xy = (x, y)

    area_cell = cw * cd
    common_base = {
        "partA": oa.label,
        "partB": ob.label,
        "shortA": oa.display_label,
        "shortB": ob.display_label,
        "aIsSubstrate": oa.is_substrate,
        "bIsSubstrate": ob.is_substrate,
        "aMountSide": oa.mount_side,
        "bMountSide": ob.mount_side,
        "suggestedMinShiftMm": suggested_min_shift(oa, ob),
    }

    if hits:
        xs = [h[0] for h in hits]
        ys = [h[1] for h in hits]
        max_pen = max(h[3] for h in hits)
        worst = next(h for h in hits if abs(h[3] - max_pen) < 1e-9)
        wx, wy, wz = worst[0], worst[1], worst[2]
        span_w = max(step_mm, min(ix1, max(xs) + 0.5 * cw) - max(ix0, min(xs) - 0.5 * cw))
        span_d = max(step_mm, min(iy1, max(ys) + 0.5 * cd) - max(iy0, min(ys) - 0.5 * cd))
        area = len(hits) * area_cell
        cx = sum(xs) / len(xs)
        cy = sum(ys) / len(ys)
        cz = sum(h[2] for h in hits) / len(hits)
        deficit = max_pen + clearance_mm
        req_gap = gap_mm + deficit
        mil = 1.0 / 0.0254
        d = dict(common_base)
        d.update({
            "kind": "collision",
            "maxPenetrationMm": round(max_pen, 4),
            "overlapAreaMm2": round(area, 3),
            "overlapSpanMm": [round(span_w, 4), round(span_d, 4)],
            "bboxMm": {
                "min": [round(max(ix0, min(xs) - 0.5 * cw), 4), round(max(iy0, min(ys) - 0.5 * cd), 4), round(min(h[4] for h in hits), 4)],
                "max": [round(min(ix1, max(xs) + 0.5 * cw), 4), round(min(iy1, max(ys) + 0.5 * cd), 4), round(max(h[5] for h in hits), 4)],
            },
            "centroidMm": [round(cx, 4), round(cy, 4), round(cz, 4)],
            "worstPointMm": [round(wx, 4), round(wy, 4), round(wz, 4)],
            "worstPointMil": [round(wx * mil, 2), round(wy * mil, 2), round(wz * mil, 2)],
            "worstPointRelativeToAOriginMm": [round(wx, 4), round(wy, 4), round(wz, 4)],
            "overlapZRangeAtWorstMm": [round(best_lo, 4), round(best_hi, 4)],
            "aZRangeAtWorstMm": [round(worst[6], 4), round(worst[7], 4)],
            "bZRangeAtWorstMm": [round(worst[8], 4), round(worst[9], 4)],
            "clearanceDeficitMm": round(deficit, 4),
            "requiredGapMm": round(req_gap, 4),
            "samplePoints": len(hits),
            "footprintPointsMm": [[round(h[0], 3), round(h[1], 3)] for h in hits[::max(1, len(hits) // 8000)][:8000]],
            "footprintStepMm": [round(cw, 5), round(cd, 5)],
        })
        return d

    if clearance_mm > 0.0 and math.isfinite(min_clear_gap) and 1e-4 < min_clear_gap < clearance_mm - 1e-4:
        deficit = clearance_mm - min_clear_gap
        req_gap = gap_mm + deficit
        wx, wy = min_clear_xy
        mil = 1.0 / 0.0254
        d = dict(common_base)
        d.update({
            "kind": "clearance_deficit",
            "maxPenetrationMm": 0.0,
            "minVerticalClearanceMm": round(min_clear_gap, 4),
            "overlapAreaMm2": 0.0,
            "overlapSpanMm": [round(step_mm, 4), round(step_mm, 4)],
            "bboxMm": {"min": [round(wx, 4), round(wy, 4), 0.0], "max": [round(wx, 4), round(wy, 4), 0.0]},
            "centroidMm": [round(wx, 4), round(wy, 4), 0.0],
            "worstPointMm": [round(wx, 4), round(wy, 4), round(top_z_fallback(oa, ob), 4)],
            "worstPointMil": [round(wx * mil, 2), round(wy * mil, 2), 0.0],
            "overlapZRangeAtWorstMm": [round(top_z_fallback(oa, ob), 4), round(top_z_fallback(oa, ob) + min_clear_gap, 4)],
            "aZRangeAtWorstMm": [0.0, 0.0],
            "bZRangeAtWorstMm": [round(top_z_fallback(oa, ob) + min_clear_gap, 4), round(top_z_fallback(oa, ob) + min_clear_gap, 4)],
            "clearanceDeficitMm": round(deficit, 4),
            "requiredGapMm": round(req_gap, 4),
            "samplePoints": 0,
        })
        return d
    return None


def top_z_fallback(oa: PartObject, ob: PartObject) -> float:
    return min(oa.bbox_world[5], ob.bbox_world[2])


def detect_interferences(
    objs_a: list[PartObject],
    objs_b: list[PartObject],
    verts_a,
    tris_a,
    verts_b_world,
    tris_b,
    placement,
    step_mm: float = 0.1,
    clearance_mm: float = 0.0,
    self_mate: str | None = None,
    exclude_pairs: Iterable[str] = (),
) -> tuple[list[dict], list[dict]]:
    """粗筛（XY bbox 与 Z 区间同时相交）→ 局部 XY 重叠矩形步长精算。

    返回 (collisions, excluded_pairs)，按 maxPenetrationMm 降序排列。
    """
    if step_mm <= 0:
        raise ValueError("step_mm 必须 > 0")

    # 计算装配后世界 AABB（只作候选粗筛，不作干涉结论）
    for oa in objs_a:
        oa.bbox_world = tri_bbox_from_indices(verts_a, tris_a, oa.tri_indices)
    for ob in objs_b:
        ob.bbox_world = tri_bbox_from_indices(verts_b_world, tris_b, ob.tri_indices)

    ex_specs = set(exclude_pairs or ())

    def exclusion_reason(oa: PartObject, ob: PartObject) -> str | None:
        la, lb = oa.label, ob.label
        sa, sb = oa.display_label, ob.display_label
        if self_mate and (self_mate in (la, lb) or self_mate == oa.designator or self_mate == ob.designator):
            return f"用户指定 --self-mate {self_mate}（配合座自配对豁免）"
        for spec in ex_specs:
            parts = spec.split(":", 1)
            if len(parts) == 2:
                pa, pb = parts[0].strip(), parts[1].strip()
                if ((la == pa and lb == pb) or (la == pb and lb == pa)
                        or (sa == pa and sb == pb) or (sa == pb and sb == pa)):
                    return f"用户指定 --exclude-pair {spec}"
        return None

    collisions: list[dict] = []
    excluded: list[dict] = []
    gap_mm = placement.gap_mm
    z_margin = max(0.0, clearance_mm)

    for oa in objs_a:
        ax0, ay0, az0, ax1, ay1, az1 = oa.bbox_world
        for ob in objs_b:
            bx0, by0, bz0, bx1, by1, bz1 = ob.bbox_world
            if min(ax1, bx1) - max(ax0, bx0) <= 1e-6 or min(ay1, by1) - max(ay0, by0) <= 1e-6:
                continue
            z_ov = min(az1, bz1) - max(az0, bz0)
            if clearance_mm > 0.0:
                if z_ov < -z_margin:
                    continue
            elif z_ov <= 1e-4:
                continue
            reason = exclusion_reason(oa, ob)
            if reason is not None:
                ev = _evaluate_pair(oa, ob, verts_a, tris_a, verts_b_world, tris_b, step_mm, clearance_mm, gap_mm)
                item = {
                    "partA": oa.label,
                    "partB": ob.label,
                    "shortA": oa.display_label,
                    "shortB": ob.display_label,
                    "reason": reason,
                    "maxPenetrationMm": ev["maxPenetrationMm"] if ev else 0.0,
                    "kind": ev["kind"] if ev else "none",
                }
                excluded.append(item)
                continue
            ev = _evaluate_pair(oa, ob, verts_a, tris_a, verts_b_world, tris_b, step_mm, clearance_mm, gap_mm)
            if ev is not None:
                collisions.append(ev)

    collisions.sort(key=lambda d: (-d["maxPenetrationMm"], d["partA"], d["partB"]))
    excluded.sort(key=lambda d: (-d["maxPenetrationMm"], d["partA"], d["partB"]))
    return collisions, excluded
