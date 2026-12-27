"""两板叠合装配几何变换（纯标准库，坐标单位 mm）。"""

from __future__ import annotations

from dataclasses import dataclass, asdict
import math


@dataclass(frozen=True)
class Placement:
    dx_mm: float
    dy_mm: float
    gap_mm: float
    dz_mm: float
    rotate_b_deg: float
    flip_b: bool
    top_z_a: float
    z_bot_b: float  # 未翻面时 B 基板下表面局部 z（--z-bot-b 可覆盖）
    face_oriented_z: float  # 翻转/取向后、加 dz 之前朝下的基板面在取向坐标系中的 z

    def to_dict(self) -> dict:
        d = asdict(self)
        d["formula"] = "B 全局点 = rotZ(rotate_b_deg) * flipX(flip_b) * P_local + (dx_mm, dy_mm, dz_mm)"
        return d


def compute_placement(
    sub_z_min: float,
    sub_z_max: float,
    gap_mm: float,
    top_z_a: float = 0.0,
    dx_mm: float = 0.0,
    dy_mm: float = 0.0,
    rotate_b_deg: float = 0.0,
    flip_b: bool = False,
    z_bot_b: float | None = None,
) -> Placement:
    """计算上板 B 的装配平移 dz，保证变换后 B 朝下面（基板下表面）全局 z = top_z_a + gap_mm。

    - 未翻面：朝下面局部 z = z_bot_b（默认实测基板最低 z），dz = top_z_a + gap_mm - z_bot_b；
    - --flip-b（绕 X 轴翻 180°，z -> -z）：原基板最高 z（TOP 面）转到朝下，朝向 A 的面为 -sub_z_max；
      若显式传了 --z-bot-b 且 flip_b，则朝下面取向 z 取 -z_bot_b。
    """
    zb = float(z_bot_b) if z_bot_b is not None else float(sub_z_min)
    if flip_b:
        face_z = -zb if z_bot_b is not None else -float(sub_z_max)
    else:
        face_z = zb
    dz = float(top_z_a) + float(gap_mm) - face_z
    return Placement(
        dx_mm=float(dx_mm), dy_mm=float(dy_mm), gap_mm=float(gap_mm),
        dz_mm=float(dz), rotate_b_deg=float(rotate_b_deg), flip_b=bool(flip_b),
        top_z_a=float(top_z_a), z_bot_b=zb, face_oriented_z=float(face_z),
    )


def transform_point(x: float, y: float, z: float, p: Placement) -> tuple[float, float, float]:
    yy = -y if p.flip_b else y
    zz = -z if p.flip_b else z
    th = math.radians(p.rotate_b_deg)
    c = math.cos(th)
    s = math.sin(th)
    xr = x * c - yy * s
    yr = x * s + yy * c
    return (xr + p.dx_mm, yr + p.dy_mm, zz + p.dz_mm)


def transform_vertices(verts, p: Placement) -> "array":
    from array import array

    out = array("f", [0.0]) * len(verts)
    th = math.radians(p.rotate_b_deg)
    c = math.cos(th)
    s = math.sin(th)
    dx, dy, dz = p.dx_mm, p.dy_mm, p.dz_mm
    flip = p.flip_b
    n = len(verts) // 3
    for i in range(n):
        b = 3 * i
        x = verts[b]
        y = verts[b + 1]
        z = verts[b + 2]
        if flip:
            y = -y
            z = -z
        out[b] = x * c - y * s + dx
        out[b + 1] = x * s + y * c + dy
        out[b + 2] = z + dz
    return out
