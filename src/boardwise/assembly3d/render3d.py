"""真 3D 斜轴测渲染与报告图绘制（Windows GDI ctypes + 纯 Python 像素兜底，PNG 标准库编码）。"""

from __future__ import annotations

from array import array
import ctypes
from ctypes import wintypes
import math
import os
import struct
import zlib

# ---------------------------------------------------------------------------
# 2D 投影/几何公开工具（斜摆件真实投影轮廓，非 AABB 方框）
# ---------------------------------------------------------------------------


def polygon_area(poly: list[tuple[float, float]]) -> float:
    n = len(poly)
    if n < 3:
        return 0.0
    s = 0.0
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        s += x0 * y1 - x1 * y0
    return abs(s) * 0.5


def convex_hull(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    pts = sorted(set((round(float(x), 6), round(float(y), 6)) for x, y in points))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list[tuple[float, float]] = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper: list[tuple[float, float]] = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def project_xy_convex_hull(verts, tris, tri_indices=None, transform_fn=None) -> list[tuple[float, float]]:
    """把三角面网格投影到板平面 XY，返回真实投影凸包多边形（斜件为斜多边形而非水平矩形）。"""
    idxs = tri_indices if tri_indices is not None else range(len(tris) // 3)
    pts: list[tuple[float, float]] = []
    for t in idxs:
        b = 3 * t
        for k in (0, 3, 6):
            vi = 3 * tris[b + (k // 3)]
            x, y, z = verts[vi], verts[vi + 1], verts[vi + 2]
            if transform_fn is not None:
                x, y, z = transform_fn(x, y, z)
            pts.append((x, y))
    return convex_hull(pts)


# ---------------------------------------------------------------------------
# PNG 编码（IHDR + IDAT + IEND）
# ---------------------------------------------------------------------------


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def write_png_rgb(path: str, width: int, height: int, rgb: bytes) -> None:
    stride = width * 3
    scan = b"".join(b"\x00" + rgb[y * stride:(y + 1) * stride] for y in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    blob = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", zlib.compress(scan, 6)) + _png_chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(blob)


# ---------------------------------------------------------------------------
# 相机（正交斜轴测投影）
# ---------------------------------------------------------------------------


class Camera:
    def __init__(self, az_deg: float = -52.0, el_deg: float = 29.0, scale: float = 5.0,
                 cx: float = 450.0, cy: float = 500.0, u_off: float = 0.0, w_off: float = 0.0):
        self.az_deg = az_deg
        self.el_deg = el_deg
        az = math.radians(az_deg)
        el = math.radians(el_deg)
        # 视线方向（场景指向相机）
        vx, vy, vz = math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)
        # 右方向 = normalize((0,0,1) x v) = (-vy, vx, 0) 归一化
        rx, ry = -vy, vx
        rl = math.hypot(rx, ry)
        rx, ry = rx / rl, ry / rl
        rz = 0.0
        # 上方向 = v x right
        ux = vy * rz - vz * ry
        uy = vz * rx - vx * rz
        uz = vx * ry - vy * rx
        self.v = (vx, vy, vz)
        self.r = (rx, ry, rz)
        self.u = (ux, uy, uz)
        self.scale = scale
        self.cx = cx
        self.cy = cy
        self.u_off = u_off
        self.w_off = w_off
        # 相机空间光源方向（左上前方）转到世界系
        lx, ly, lz = -0.38, 0.52, 0.765
        ll = math.sqrt(lx * lx + ly * ly + lz * lz)
        lx, ly, lz = lx / ll, ly / ll, lz / ll
        self.light = (
            lx * rx + ly * ux + lz * vx,
            lx * ry + ly * uy + lz * vy,
            lx * rz + ly * uz + lz * vz,
        )

    def project(self, x: float, y: float, z: float) -> tuple[float, float, float]:
        u = x * self.r[0] + y * self.r[1] + z * self.r[2]
        w = x * self.u[0] + y * self.u[1] + z * self.u[2]
        d = x * self.v[0] + y * self.v[1] + z * self.v[2]
        return (self.cx + (u - self.u_off) * self.scale, self.cy - (w - self.w_off) * self.scale, d)

    def fit(self, sample_xyz: list[tuple[float, float, float]], box: tuple[float, float, float, float],
            margin: float = 0.90, fixed_target: tuple[float, float, float] | None = None,
            fixed_span: float | None = None) -> None:
        x0, y0, x1, y1 = box
        self.cx = 0.5 * (x0 + x1)
        self.cy = 0.5 * (y0 + y1)
        if fixed_target is not None and fixed_span:
            self.u_off = fixed_target[0] * self.r[0] + fixed_target[1] * self.r[1] + fixed_target[2] * self.r[2]
            self.w_off = fixed_target[0] * self.u[0] + fixed_target[1] * self.u[1] + fixed_target[2] * self.u[2]
            self.scale = min((x1 - x0) * margin / fixed_span, (y1 - y0) * margin / fixed_span)
            return
        us = []
        ws = []
        for x, y, z in sample_xyz:
            us.append(x * self.r[0] + y * self.r[1] + z * self.r[2])
            ws.append(x * self.u[0] + y * self.u[1] + z * self.u[2])
        if not us:
            self.scale = 1.0
            return
        umin, umax = min(us), max(us)
        wmin, wmax = min(ws), max(ws)
        self.u_off = 0.5 * (umin + umax)
        self.w_off = 0.5 * (wmin + wmax)
        span_u = max(1e-3, umax - umin)
        span_w = max(1e-3, wmax - wmin)
        self.scale = min((x1 - x0) * margin / span_u, (y1 - y0) * margin / span_w)


# ---------------------------------------------------------------------------
# 绘图后端：Windows GDI（64 位句柄安全） / 纯 Python 像素兜底
# ---------------------------------------------------------------------------

_IS_WIN = os.name == "nt"


class _GdiCanvas:
    def __init__(self, width: int, height: int, bg=(246, 248, 250)):
        self.w = width
        self.h = height
        gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.gdi = gdi32
        self.user = user32
        HDC_T = getattr(wintypes, "HDC", wintypes.HANDLE)
        HBMP_T = getattr(wintypes, "HBITMAP", wintypes.HANDLE)
        HOBJ_T = wintypes.HANDLE

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [
                ("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
                ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32), ("biYPelsPerMeter", ctypes.c_int32),
                ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32),
            ]

        class RGBQUAD(ctypes.Structure):
            _fields_ = [("b", ctypes.c_ubyte), ("g", ctypes.c_ubyte), ("r", ctypes.c_ubyte), ("a", ctypes.c_ubyte)]

        class BITMAPINFO(ctypes.Structure):
            _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", RGBQUAD * 1)]

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        class SIZE(ctypes.Structure):
            _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]

        self._BMI = BITMAPINFO
        self._PT = POINT
        self._SZ = SIZE
        self._HDC = HDC_T
        self._HBMP = HBMP_T

        gdi32.CreateCompatibleDC.argtypes = [HDC_T]
        gdi32.CreateCompatibleDC.restype = HDC_T
        gdi32.CreateDIBSection.argtypes = [HDC_T, ctypes.POINTER(BITMAPINFO), ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, ctypes.c_uint32]
        gdi32.CreateDIBSection.restype = HBMP_T
        gdi32.SelectObject.argtypes = [HDC_T, HOBJ_T]
        gdi32.SelectObject.restype = HOBJ_T
        gdi32.DeleteObject.argtypes = [HOBJ_T]
        gdi32.DeleteObject.restype = wintypes.BOOL
        gdi32.DeleteDC.argtypes = [HDC_T]
        gdi32.DeleteDC.restype = wintypes.BOOL
        gdi32.GetDIBits.argtypes = [HDC_T, HBMP_T, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(BITMAPINFO), ctypes.c_uint32]
        gdi32.GetDIBits.restype = ctypes.c_int
        gdi32.CreateSolidBrush.argtypes = [ctypes.c_uint32]
        gdi32.CreateSolidBrush.restype = HOBJ_T
        gdi32.CreatePen.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint32]
        gdi32.CreatePen.restype = HOBJ_T
        gdi32.GetStockObject.argtypes = [ctypes.c_int]
        gdi32.GetStockObject.restype = HOBJ_T
        gdi32.Polygon.argtypes = [HDC_T, ctypes.POINTER(POINT), ctypes.c_int]
        gdi32.Polygon.restype = wintypes.BOOL
        gdi32.Rectangle.argtypes = [HDC_T, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        gdi32.Rectangle.restype = wintypes.BOOL
        gdi32.Ellipse.argtypes = [HDC_T, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        gdi32.Ellipse.restype = wintypes.BOOL
        gdi32.MoveToEx.argtypes = [HDC_T, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
        gdi32.MoveToEx.restype = wintypes.BOOL
        gdi32.LineTo.argtypes = [HDC_T, ctypes.c_int, ctypes.c_int]
        gdi32.LineTo.restype = wintypes.BOOL
        gdi32.SetPolyFillMode.argtypes = [HDC_T, ctypes.c_int]
        gdi32.SetPolyFillMode.restype = ctypes.c_int
        gdi32.CreateFontW.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
                                     ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_wchar_p]
        gdi32.CreateFontW.restype = HOBJ_T
        gdi32.SetBkMode.argtypes = [HDC_T, ctypes.c_int]
        gdi32.SetBkMode.restype = ctypes.c_int
        gdi32.SetTextColor.argtypes = [HDC_T, ctypes.c_uint32]
        gdi32.SetTextColor.restype = ctypes.c_uint32
        gdi32.TextOutW.argtypes = [HDC_T, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p, ctypes.c_int]
        gdi32.TextOutW.restype = wintypes.BOOL
        gdi32.GetTextExtentPoint32W.argtypes = [HDC_T, ctypes.c_wchar_p, ctypes.c_int, ctypes.POINTER(SIZE)]
        gdi32.GetTextExtentPoint32W.restype = wintypes.BOOL
        gdi32.GdiFlush.argtypes = []
        gdi32.GdiFlush.restype = wintypes.BOOL

        self.hdc = gdi32.CreateCompatibleDC(None)
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = width
        bmi.bmiHeader.biHeight = -height  # top-down
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0
        bits_ptr = ctypes.c_void_p()
        self.hbmp = gdi32.CreateDIBSection(self.hdc, ctypes.byref(bmi), 0, ctypes.byref(bits_ptr), None, 0)
        self._dib = ctypes.cast(bits_ptr, ctypes.POINTER(ctypes.c_uint32))
        if not self.hbmp:
            raise RuntimeError("CreateDIBSection 失败")
        self.old_bmp = gdi32.SelectObject(self.hdc, self.hbmp)
        gdi32.SetPolyFillMode(self.hdc, 2)  # WINDING
        gdi32.SetBkMode(self.hdc, 1)  # TRANSPARENT

        self._brushes: dict[tuple, int] = {}
        self._pens: dict[tuple, int] = {}
        self._fonts: dict[tuple, int] = {}
        self.null_pen = gdi32.GetStockObject(8)
        self.null_brush = gdi32.GetStockObject(5)
        self.rect(int(width), int(height), bg)  # dummy guard replaced below

    @staticmethod
    def _cr(c) -> int:
        r, g, b = int(c[0]) & 255, int(c[1]) & 255, int(c[2]) & 255
        return r | (g << 8) | (b << 16)

    def _brush(self, c):
        if c is None:
            return self.null_brush
        c = (int(c[0]), int(c[1]), int(c[2]))
        b = self._brushes.get(c)
        if b is None:
            b = self.gdi.CreateSolidBrush(self._cr(c))
            self._brushes[c] = b
        return b

    def _pen(self, c, width=1):
        if c is None:
            return self.null_pen
        c = (int(c[0]), int(c[1]), int(c[2]))
        key = (c, max(1, int(round(width))))
        p = self._pens.get(key)
        if p is None:
            p = self.gdi.CreatePen(0, key[1], self._cr(c))
            self._pens[key] = p
        return p

    def _font(self, size: int, bold: bool):
        key = (int(size), bool(bold))
        f = self._fonts.get(key)
        if f is None:
            f = self.gdi.CreateFontW(-int(size), 0, 0, 0, 700 if bold else 400, 0, 0, 0, 1,
                                     0, 0, 4, 0, "Microsoft YaHei")
            self._fonts[key] = f
        return f

    def rect(self, x0, y0, x1, y1, fill, outline=None, width=1):
        # 用 Polygon 画精确像素矩形，避免 Rectangle 右下边界多 1px
        self.polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], fill, outline, width)

    def fill_rect_px(self, x0, y0, x1, y1, color):
        import math as _m
        l = int(_m.floor(min(x0, x1)))
        rr = int(_m.ceil(max(x0, x1)))
        t = int(_m.floor(min(y0, y1)))
        bb = int(_m.ceil(max(y0, y1)))
        if rr <= l or bb <= t:
            return
        g = self.gdi
        g.SelectObject(self.hdc, self._brush(color))
        g.SelectObject(self.hdc, self.null_pen)
        g.Rectangle(self.hdc, l, t, rr, bb)

    def polygon(self, pts, fill, outline=None, width=1):
        n = len(pts)
        if n < 2:
            return
        arr = (self._PT * n)(*[(int(round(x)), int(round(y))) for x, y in pts])
        g = self.gdi
        g.SelectObject(self.hdc, self._brush(fill))
        g.SelectObject(self.hdc, self._pen(outline, width))
        if n >= 3:
            g.Polygon(self.hdc, arr, n)
        else:
            g.MoveToEx(self.hdc, arr[0].x, arr[0].y, None)
            g.LineTo(self.hdc, arr[1].x, arr[1].y)

    def line(self, pts, color=(0, 0, 0), width=1):
        g = self.gdi
        g.SelectObject(self.hdc, g.GetStockObject(5))
        g.SelectObject(self.hdc, self._pen(color, width))
        for i in range(len(pts) - 1):
            g.MoveToEx(self.hdc, int(round(pts[i][0])), int(round(pts[i][1])), None)
            g.LineTo(self.hdc, int(round(pts[i + 1][0])), int(round(pts[i + 1][1])))

    def circle(self, cx, cy, r, fill, outline=None, width=1):
        g = self.gdi
        g.SelectObject(self.hdc, self._brush(fill))
        g.SelectObject(self.hdc, self._pen(outline, width))
        g.Ellipse(self.hdc, int(round(cx - r)), int(round(cy - r)), int(round(cx + r)), int(round(cy + r)))

    def text(self, x, y, s, size=14, color=(25, 30, 40), bold=False):
        g = self.gdi
        g.SetBkMode(self.hdc, 1)
        g.SetTextColor(self.hdc, self._cr(color))
        g.SelectObject(self.hdc, self._font(size, bold))
        g.TextOutW(self.hdc, int(round(x)), int(round(y)), s, len(s))

    def text_width(self, s: str, size=14, bold=False) -> int:
        g = self.gdi
        g.SelectObject(self.hdc, self._font(size, bold))
        sz = self._SZ()
        g.GetTextExtentPoint32W(self.hdc, s, len(s), ctypes.byref(sz))
        return int(sz.cx)

    def flush_draw(self) -> None:
        self.gdi.GdiFlush()

    def pixel_rgb(self, x, y) -> tuple[int, int, int]:
        xi, yi = int(round(x)), int(round(y))
        if not (0 <= xi < self.w and 0 <= yi < self.h):
            return (255, 255, 255)
        v = self._dib[yi * self.w + xi]
        return ((v >> 16) & 255, (v >> 8) & 255, v & 255)

    def to_rgb_bytes(self) -> bytes:
        self.gdi.GdiFlush()
        bmi = self._BMI()
        bmi.bmiHeader.biSize = 40
        bmi.bmiHeader.biWidth = self.w
        bmi.bmiHeader.biHeight = -self.h
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0
        buf = ctypes.create_string_buffer(self.w * self.h * 4)
        got = self.gdi.GetDIBits(self.hdc, self.hbmp, 0, self.h, buf, ctypes.byref(bmi), 0)
        if got != self.h:
            raise RuntimeError(f"GetDIBits 行数异常：{got} != {self.h}")
        raw = buf.raw
        rgb = bytearray(3 * self.w * self.h)
        rgb[0::3] = raw[2::4]
        rgb[1::3] = raw[1::4]
        rgb[2::3] = raw[0::4]
        return bytes(rgb)

    def save_png(self, path: str) -> None:
        write_png_rgb(path, self.w, self.h, self.to_rgb_bytes())

    def close(self):
        g = self.gdi
        for b in self._brushes.values():
            g.DeleteObject(b)
        for p in self._pens.values():
            g.DeleteObject(p)
        for f in self._fonts.values():
            g.DeleteObject(f)
        self._brushes.clear()
        self._pens.clear()
        self._fonts.clear()
        if self.hdc and self.old_bmp:
            g.SelectObject(self.hdc, self.old_bmp)
        if self.hbmp:
            g.DeleteObject(self.hbmp)
            self.hbmp = None
        if self.hdc:
            g.DeleteDC(self.hdc)
            self.hdc = None


class _PyCanvas:
    """非 Windows 纯 Python 像素兜底（多边形扫描线填充 + 线段 + ASCII 简字）。"""

    def __init__(self, width: int, height: int, bg=(246, 248, 250)):
        self.w, self.h = width, height
        self.buf = bytearray(bytes(bg) * (width * height))

    def rect(self, x0, y0, x1, y1, fill, outline=None, width=1):
        self.polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], fill, outline, width)

    def _px(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.buf[i:i + 3] = bytes((int(c[0]), int(c[1]), int(c[2])))

    def line(self, pts, color=(0, 0, 0), width=1):
        for i in range(len(pts) - 1):
            x0, y0 = int(pts[i][0]), int(pts[i][1])
            x1, y1 = int(pts[i + 1][0]), int(pts[i + 1][1])
            steps = max(1, abs(x1 - x0), abs(y1 - y0))
            for k in range(steps + 1):
                x = x0 + (x1 - x0) * k // steps
                y = y0 + (y1 - y0) * k // steps
                for dx in range(-width // 2, width // 2 + 1):
                    self._px(x + dx, y, color)

    def polygon(self, pts, fill, outline=None, width=1):
        n = len(pts)
        if n < 3:
            if fill:
                self.line(pts, fill, width)
            return
        ys = [p[1] for p in pts]
        y0 = max(0, int(min(ys)))
        y1 = min(self.h - 1, int(max(ys)) + 1)
        if fill is not None:
            fb = bytes((int(fill[0]), int(fill[1]), int(fill[2])))
            for y in range(y0, y1 + 1):
                yc = y + 0.5
                xs = []
                for i in range(n):
                    ax, ay = pts[i]
                    bx, by = pts[(i + 1) % n]
                    if (ay <= yc < by) or (by <= yc < ay):
                        xs.append(ax + (yc - ay) * (bx - ax) / (by - ay))
                xs.sort()
                for k in range(0, len(xs) - 1, 2):
                    xa = max(0, int(round(xs[k])))
                    xb = min(self.w - 1, int(round(xs[k + 1])) - 1)
                    if xb >= xa:
                        s = (y * self.w + xa) * 3
                        self.buf[s:s + (xb - xa + 1) * 3] = fb * (xb - xa + 1)
        if outline is not None:
            self.line(list(pts) + [pts[0]], outline, width)

    def set_clip(self, x0, y0, x1, y1):
        self._clip = (x0, y0, x1, y1)

    def clear_clip(self):
        self._clip = None

    def fill_rect_px(self, x0, y0, x1, y1, color):
        self.rect(x0, y0, x1 + 1, y1 + 1, color)

    def circle(self, cx, cy, r, fill, outline=None, width=1):
        pts = [(cx + r * math.cos(a * math.pi / 12), cy + r * math.sin(a * math.pi / 12)) for a in range(24)]
        self.polygon(pts, fill, outline, width)

    def text(self, x, y, s, size=14, color=(25, 30, 40), bold=False):
        # 兜底后端以块字符近似非 ASCII（Windows 主路径走微软雅黑 ClearType/抗锯齿）
        for ch in s:
            if ord(ch) < 128 and ch != " ":
                self.rect(x, y + 2, x + max(2, size // 3), y + size - 2, color)
            elif ord(ch) >= 128:
                self.rect(x, y + 1, x + size - 2, y + size - 1, color, outline=(255, 255, 255), width=1)
            x += size - 1 if ord(ch) >= 128 else max(4, size // 2)

    def text_width(self, s: str, size=14, bold=False) -> int:
        return sum(size - 1 if ord(ch) >= 128 else max(4, size // 2) for ch in s)

    def flush_draw(self) -> None:
        pass

    def pixel_rgb(self, x, y) -> tuple[int, int, int]:
        xi, yi = int(round(x)), int(round(y))
        if not (0 <= xi < self.w and 0 <= yi < self.h):
            return (255, 255, 255)
        i = (yi * self.w + xi) * 3
        return (self.buf[i], self.buf[i + 1], self.buf[i + 2])

    def to_rgb_bytes(self) -> bytes:
        return bytes(self.buf)

    def save_png(self, path: str) -> None:
        write_png_rgb(path, self.w, self.h, bytes(self.buf))

    def close(self):
        pass


def make_canvas(w: int, h: int, bg=(246, 248, 250)):
    if _IS_WIN:
        # _GdiCanvas.__init__ 内 rect 调用在 brush 初始化后执行；先初始化缓存再清背景
        c = _GdiCanvas.__new__(_GdiCanvas)
        _gdi_init(c, w, h, bg)
        return c
    return _PyCanvas(w, h, bg)


def _gdi_init(self, width, height, bg):
    # 复用 _GdiCanvas 初始化逻辑（避免 __init__ 尾部 rect 在缓存未建时调用）
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    self.gdi = gdi32
    self.user = user32
    HDC_T = getattr(wintypes, "HDC", wintypes.HANDLE)
    HBMP_T = getattr(wintypes, "HBITMAP", wintypes.HANDLE)
    HOBJ_T = wintypes.HANDLE

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
            ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
            ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32), ("biYPelsPerMeter", ctypes.c_int32),
            ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32),
        ]

    class RGBQUAD(ctypes.Structure):
        _fields_ = [("b", ctypes.c_ubyte), ("g", ctypes.c_ubyte), ("r", ctypes.c_ubyte), ("a", ctypes.c_ubyte)]

    class BITMAPINFO(ctypes.Structure):
        _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", RGBQUAD * 1)]

    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    class SIZE(ctypes.Structure):
        _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]

    self._BMI = BITMAPINFO
    self._PT = POINT
    self._SZ = SIZE

    gdi32.CreateCompatibleDC.argtypes = [HDC_T]
    gdi32.CreateCompatibleDC.restype = HDC_T
    gdi32.CreateDIBSection.argtypes = [HDC_T, ctypes.POINTER(BITMAPINFO), ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, ctypes.c_uint32]
    gdi32.CreateDIBSection.restype = HBMP_T
    gdi32.SelectObject.argtypes = [HDC_T, HOBJ_T]
    gdi32.SelectObject.restype = HOBJ_T
    gdi32.DeleteObject.argtypes = [HOBJ_T]
    gdi32.DeleteObject.restype = wintypes.BOOL
    gdi32.DeleteDC.argtypes = [HDC_T]
    gdi32.DeleteDC.restype = wintypes.BOOL
    gdi32.GetDIBits.argtypes = [HDC_T, HBMP_T, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(BITMAPINFO), ctypes.c_uint32]
    gdi32.GetDIBits.restype = ctypes.c_int
    gdi32.CreateSolidBrush.argtypes = [ctypes.c_uint32]
    gdi32.CreateSolidBrush.restype = HOBJ_T
    gdi32.CreatePen.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint32]
    gdi32.CreatePen.restype = HOBJ_T
    gdi32.GetStockObject.argtypes = [ctypes.c_int]
    gdi32.GetStockObject.restype = HOBJ_T
    gdi32.Polygon.argtypes = [HDC_T, ctypes.POINTER(POINT), ctypes.c_int]
    gdi32.Polygon.restype = wintypes.BOOL
    gdi32.Rectangle.argtypes = [HDC_T, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    gdi32.Rectangle.restype = wintypes.BOOL
    gdi32.Ellipse.argtypes = [HDC_T, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    gdi32.Ellipse.restype = wintypes.BOOL
    gdi32.MoveToEx.argtypes = [HDC_T, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
    gdi32.MoveToEx.restype = wintypes.BOOL
    gdi32.LineTo.argtypes = [HDC_T, ctypes.c_int, ctypes.c_int]
    gdi32.LineTo.restype = wintypes.BOOL
    gdi32.SetPolyFillMode.argtypes = [HDC_T, ctypes.c_int]
    gdi32.SetPolyFillMode.restype = ctypes.c_int
    gdi32.CreateFontW.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                 ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
                                 ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_wchar_p]
    gdi32.CreateFontW.restype = HOBJ_T
    gdi32.SetBkMode.argtypes = [HDC_T, ctypes.c_int]
    gdi32.SetBkMode.restype = ctypes.c_int
    gdi32.SetTextColor.argtypes = [HDC_T, ctypes.c_uint32]
    gdi32.SetTextColor.restype = ctypes.c_uint32
    gdi32.TextOutW.argtypes = [HDC_T, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p, ctypes.c_int]
    gdi32.TextOutW.restype = wintypes.BOOL
    gdi32.GetTextExtentPoint32W.argtypes = [HDC_T, ctypes.c_wchar_p, ctypes.c_int, ctypes.POINTER(SIZE)]
    gdi32.GetTextExtentPoint32W.restype = wintypes.BOOL
    gdi32.GdiFlush.argtypes = []
    gdi32.GdiFlush.restype = wintypes.BOOL
    gdi32.IntersectClipRect.argtypes = [HDC_T, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    gdi32.IntersectClipRect.restype = wintypes.BOOL
    gdi32.SelectClipRgn.argtypes = [HDC_T, HOBJ_T]
    gdi32.SelectClipRgn.restype = ctypes.c_int

    self.hdc = gdi32.CreateCompatibleDC(None)
    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = width
    bmi.bmiHeader.biHeight = -height
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = 0
    bits_ptr = ctypes.c_void_p()
    self.hbmp = gdi32.CreateDIBSection(self.hdc, ctypes.byref(bmi), 0, ctypes.byref(bits_ptr), None, 0)
    self._dib = ctypes.cast(bits_ptr, ctypes.POINTER(ctypes.c_uint32))
    if not self.hbmp:
        raise RuntimeError("CreateDIBSection 失败")
    self.old_bmp = gdi32.SelectObject(self.hdc, self.hbmp)
    gdi32.SetPolyFillMode(self.hdc, 2)
    gdi32.SetBkMode(self.hdc, 1)
    self._brushes = {}
    self._pens = {}
    self._fonts = {}
    self.null_pen = gdi32.GetStockObject(8)
    self.null_brush = gdi32.GetStockObject(5)
    self.w = width
    self.h = height
    self.rect(0, 0, width, height, bg)


# 修正 _GdiCanvas.__init__ 直接构造路径也走 _gdi_init，避免重复维护
def _gdi_cinit(self, width, height, bg=(246, 248, 250)):
    _gdi_init(self, width, height, bg)


_GdiCanvas.__init__ = _gdi_cinit


def _gdi_set_clip(self, x0, y0, x1, y1):
    self.gdi.IntersectClipRect(self.hdc, int(x0), int(y0), int(x1), int(y1))


def _gdi_clear_clip(self):
    # SelectClipRgn(hdc, NULL) 真正解除 DC 裁剪区（签名在 _gdi_init 已显式声明）
    self.gdi.SelectClipRgn(self.hdc, None)


_GdiCanvas.set_clip = _gdi_set_clip
_GdiCanvas.clear_clip = _gdi_clear_clip


# ---------------------------------------------------------------------------
# 三角面准备与绘制
# ---------------------------------------------------------------------------


def _lambert_color(base, n, light, ambient=0.40):
    ndl = n[0] * light[0] + n[1] * light[1] + n[2] * light[2]
    k = ambient + (1.05 - ambient) * max(0.0, ndl)
    return (
        min(255, max(0, int(base[0] * k))),
        min(255, max(0, int(base[1] * k))),
        min(255, max(0, int(base[2] * k))),
    )


def _tri_normal(verts, i0, i1, i2):
    ax, ay, az = verts[i0], verts[i0 + 1], verts[i0 + 2]
    bx, by, bz = verts[i1], verts[i1 + 1], verts[i1 + 2]
    cx, cy, cz = verts[i2], verts[i2 + 1], verts[i2 + 2]
    ux, uy, uz = bx - ax, by - ay, bz - az
    vx, vy, vz = cx - ax, cy - ay, cz - az
    nx = uy * vz - uz * vy
    ny = uz * vx - ux * vz
    nz = ux * vy - uy * vx
    ln = math.sqrt(nx * nx + ny * ny + nz * nz)
    if ln < 1e-12:
        return None
    return (nx / ln, ny / ln, nz / ln)


def _clip_poly_plane(poly_xyz, edge_idx, bound, keep_ge):
    """Sutherland-Hodgman：按 poly 顶点的 edge_idx 坐标与 bound 比较裁剪，线性插值其它坐标。"""
    if not poly_xyz:
        return []
    out = []

    def inside(p):
        v = p[edge_idx]
        return v >= bound if keep_ge else v <= bound

    def inter(a, b):
        va, vb = a[edge_idx], b[edge_idx]
        t = (bound - va) / ((vb - va) if abs(vb - va) > 1e-12 else 1e-12)
        return tuple(a[k] + t * (b[k] - a[k]) for k in range(3))

    prev = poly_xyz[-1]
    for cur in poly_xyz:
        if inside(cur):
            if not inside(prev):
                out.append(inter(prev, cur))
            out.append(cur)
        elif inside(prev):
            out.append(inter(prev, cur))
        prev = cur
    return out


def _clip_tri_world_xy(verts, i0, i1, i2, x0, x1, y0, y1):
    p = [
        (verts[i0], verts[i0 + 1], verts[i0 + 2]),
        (verts[i1], verts[i1 + 1], verts[i1 + 2]),
        (verts[i2], verts[i2 + 1], verts[i2 + 2]),
    ]
    p = _clip_poly_plane(p, 0, x0, True)
    p = _clip_poly_plane(p, 0, x1, False)
    p = _clip_poly_plane(p, 1, y0, True)
    p = _clip_poly_plane(p, 1, y1, False)
    return p


def _blend_rgb(a, b, t):
    return tuple(int(round(a[i] * (1 - t) + b[i] * t)) for i in range(3))


A_COLLISION_BASE = (90, 165, 235)
B_COLLISION_BASE = (242, 176, 72)
OVERLAP_RED = (235, 28, 28)
OVERLAP_DARK = (124, 10, 10)


def _part_base_color(obj, board, is_col):
    if obj.is_substrate:
        return (34, 124, 82) if board == "A" else (172, 196, 216)
    if is_col:
        # A 侧碰撞器件本体浅蓝、B 侧碰撞器件本体浅橙；鲜红只画真实重叠区
        return A_COLLISION_BASE if board == "A" else B_COLLISION_BASE
    if board == "A":
        return _blend_rgb(obj.rgb, (198, 212, 226), 0.72)
    return _blend_rgb(obj.rgb, (224, 215, 200), 0.72)


def _overlap_z_range(c: dict) -> tuple[float, float]:
    """真实重叠高度区间（检测器最深点重叠 Z 区间，即 [max(a_bot,b_bot), min(a_top,b_top)]）。"""
    zr = c.get("overlapZRangeAtWorstMm")
    if zr and len(zr) >= 2:
        lo, hi = float(min(zr[0], zr[1])), float(max(zr[0], zr[1]))
        if hi - lo >= 1e-3:
            return lo, hi
    bx = c["bboxMm"]
    lo, hi = float(bx["min"][2]), float(bx["max"][2])
    return (lo, hi) if hi - lo >= 1e-3 else (lo, lo + 0.05)


def _overlap_lattice(c: dict):
    """按采样点真实半格偏移还原整数网格 (cells, cw, cd, x_ref, y_ref)，避免 round(x/cw) 半格错位。"""
    fps = c.get("footprintPointsMm") or []
    fstep = c.get("footprintStepMm") or [0.1, 0.1]
    cw = max(1e-3, float(fstep[0]))
    cd = max(1e-3, float(fstep[1]))
    if fps:
        x_ref, y_ref = float(fps[0][0]), float(fps[0][1])
        cells = set()
        for fx, fy in fps:
            cells.add((int(round((float(fx) - x_ref) / cw)), int(round((float(fy) - y_ref) / cd))))
        return cells, cw, cd, x_ref, y_ref
    bx = c["bboxMm"]
    x0, x1 = float(bx["min"][0]), float(bx["max"][0])
    y0, y1 = float(bx["min"][1]), float(bx["max"][1])
    cw = max(cw, (x1 - x0) / 8.0)
    cd = max(cd, (y1 - y0) / 8.0)
    x_ref, y_ref = x0 + 0.5 * cw, y0 + 0.5 * cd
    nx = max(1, int(round((x1 - x0) / cw)))
    ny = max(1, int(round((y1 - y0) / cd)))
    return {(i, j) for i in range(nx) for j in range(ny)}, cw, cd, x_ref, y_ref


def _overlap_rects(cells, x_ref, y_ref, cw, cd):
    """把占用网格无重叠贪心合并为若干世界 XY 矩形 (x0, x1, y0, y1)。"""
    remaining = set(cells)
    rects = []
    for seed in sorted(cells):
        if seed not in remaining:
            continue
        sx, sy = seed
        ex = sx
        while (ex + 1, sy) in remaining:
            ex += 1
        ey = sy
        while all((x, ey + 1) in remaining for x in range(sx, ex + 1)):
            ey += 1
        for yy in range(sy, ey + 1):
            for xx in range(sx, ex + 1):
                remaining.discard((xx, yy))
        rects.append((
            x_ref + (sx - 0.5) * cw, x_ref + (ex + 0.5) * cw,
            y_ref + (sy - 0.5) * cd, y_ref + (ey + 0.5) * cd,
        ))
    return rects


def _overlap_outline_segments(cells, x_ref, y_ref, cw, cd):
    """共线合并外边界网格边，返回 ((xa,ya),(xb,yb),(nx,ny))（外法线朝外，无内部网格线）。"""
    h_lines = {}
    v_lines = {}
    for ix, iy in cells:
        if (ix, iy - 1) not in cells:
            h_lines.setdefault((2 * iy - 1, -1), []).append(ix)
        if (ix, iy + 1) not in cells:
            h_lines.setdefault((2 * iy + 1, 1), []).append(ix)
        if (ix - 1, iy) not in cells:
            v_lines.setdefault((2 * ix - 1, -1), []).append(iy)
        if (ix + 1, iy) not in cells:
            v_lines.setdefault((2 * ix + 1, 1), []).append(iy)
    segs = []
    for (y2, sgn), ixs in sorted(h_lines.items()):
        ixs = sorted(set(ixs))
        rs = re_ = ixs[0]
        for v in ixs[1:] + [None]:
            if v is not None and v == re_ + 1:
                re_ = v
                continue
            wy = y_ref + 0.5 * y2 * cd
            segs.append(((x_ref + (rs - 0.5) * cw, wy), (x_ref + (re_ + 0.5) * cw, wy), (0.0, float(sgn))))
            if v is not None:
                rs = re_ = v
    for (x2, sgn), iys in sorted(v_lines.items()):
        iys = sorted(set(iys))
        rs = re_ = iys[0]
        for v in iys[1:] + [None]:
            if v is not None and v == re_ + 1:
                re_ = v
                continue
            wx = x_ref + 0.5 * x2 * cw
            segs.append(((wx, y_ref + (rs - 0.5) * cd), (wx, y_ref + (re_ + 0.5) * cd), (float(sgn), 0.0)))
            if v is not None:
                rs = re_ = v
    return segs


def _draw_overlap_solids(cv, cam: Camera, collisions) -> None:
    """把真实重叠 XY 网格在真实重叠 Z 区间内画成鲜红立体棱柱（顶面按矩形铺、侧壁只沿外边界拉伸，零内部隔面）。"""
    faces = []
    line_segs = []
    vdir = cam.v
    for c in collisions:
        if c.get("kind", "collision") != "collision":
            continue
        z_lo, z_hi = _overlap_z_range(c)
        cells, cw, cd, x_ref, y_ref = _overlap_lattice(c)
        if not cells:
            continue
        rects = _overlap_rects(cells, x_ref, y_ref, cw, cd)
        segs = _overlap_outline_segments(cells, x_ref, y_ref, cw, cd)

        def add_quad(p0, p1, p2, p3, n, shade):
            ndv = n[0] * vdir[0] + n[1] * vdir[1] + n[2] * vdir[2]
            if ndv <= 1e-4:
                return
            pp = [cam.project(*p) for p in (p0, p1, p2, p3)]
            depth = sum(q[2] for q in pp) / 4.0
            base = (int(round(246 * shade)), int(round(32 * shade)), int(round(32 * shade)))
            col = _lambert_color(base, n, cam.light, ambient=0.80)
            faces.append((depth, [(q[0], q[1]) for q in pp], col))

        for (x0, x1, y0, y1) in rects:
            add_quad((x0, y0, z_hi), (x1, y0, z_hi), (x1, y1, z_hi), (x0, y1, z_hi), (0.0, 0.0, 1.0), 1.0)

        for (ax, ay), (bx_, by_), (nx, ny) in segs:
            ndv_xy = nx * vdir[0] + ny * vdir[1]
            if ndv_xy > 1e-4:
                add_quad((ax, ay, z_lo), (bx_, by_, z_lo), (bx_, by_, z_hi), (ax, ay, z_hi), (nx, ny, 0.0), 0.86)
                line_segs.append((cam.project(ax, ay, z_lo)[:2], cam.project(bx_, by_, z_lo)[:2], 1))
            line_segs.append((cam.project(ax, ay, z_hi)[:2], cam.project(bx_, by_, z_hi)[:2], 2))

        # 可见竖直外轮廓棱：仅画 XY 凸包上至少相邻一侧朝镜头的角点，避免斜阶梯内部竖纹
        pts_xy = []
        for (x0, x1, y0, y1) in rects:
            pts_xy.extend(((x0, y0), (x1, y0), (x1, y1), (x0, y1)))
        hull = convex_hull(pts_xy)
        if len(hull) >= 3:
            area2 = sum(hull[i][0] * hull[(i + 1) % len(hull)][1] - hull[(i + 1) % len(hull)][0] * hull[i][1]
                        for i in range(len(hull)))
            if area2 < 0:
                hull = list(reversed(hull))
            nh = len(hull)
            normals = []
            for i in range(nh):
                ax, ay = hull[i]
                bx_, by_ = hull[(i + 1) % nh]
                ln = math.hypot(bx_ - ax, by_ - ay) or 1.0
                normals.append(((by_ - ay) / ln, -(bx_ - ax) / ln))
            for i in range(nh):
                n_prev = normals[(i - 1) % nh]
                n_cur = normals[i]
                if max(n_prev[0] * vdir[0] + n_prev[1] * vdir[1],
                       n_cur[0] * vdir[0] + n_cur[1] * vdir[1]) > 1e-4:
                    vx, vy = hull[i]
                    line_segs.append((cam.project(vx, vy, z_lo)[:2], cam.project(vx, vy, z_hi)[:2], 2))

    faces.sort(key=lambda it: it[0])
    for _, pts, col in faces:
        cv.polygon(pts, col, None, 1)
    # 顶面外轮廓最后画，盖住所有接缝；底边/竖棱宽 1~2 清晰立体
    for p0, p1, w in sorted(line_segs, key=lambda it: it[2]):
        cv.line([p0, p1], OVERLAP_DARK, w)


def fit_xy_view_transform(points_xy, plot_box, margin_ratio: float = 0.15):
    """按全部 XY 投影点 min/max 等比居中映射到 plot_box，四周外扩留白 >= margin_ratio*原始跨度。

    返回 (project_fn, (cx, cy, scale, (xmin, xmax, ymin, ymax)))，project_fn(x, y) -> 像素 (sx, sy)。
    """
    l, t, r, b = (float(v) for v in plot_box)
    xs = [float(p[0]) for p in points_xy]
    ys = [float(p[1]) for p in points_xy]
    xmin, xmax = (min(xs), max(xs)) if xs else (0.0, 1.0)
    ymin, ymax = (min(ys), max(ys)) if ys else (0.0, 1.0)
    cx, cy = 0.5 * (xmin + xmax), 0.5 * (ymin + ymax)
    span_x = max(1e-3, (xmax - xmin) * (1.0 + 2.0 * margin_ratio))
    span_y = max(1e-3, (ymax - ymin) * (1.0 + 2.0 * margin_ratio))
    sc = min((r - l) / span_x, (b - t) / span_y)
    scx, scy = 0.5 * (l + r), 0.5 * (t + b)

    def project(x, y):
        return (scx + (x - cx) * sc, scy - (y - cy) * sc)

    return project, (cx, cy, sc, (xmin, xmax, ymin, ymax))


def _point_in_poly(x, y, poly) -> bool:
    n = len(poly)
    if n < 3:
        return False
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y):
            if x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
                inside = not inside
        j = i
    return inside


def _seg_hits_convex(p0, p1, hull) -> bool:
    """线段（两端各留 4% 余量避开端点相接）是否与凸多边形内部相交（Liang-Barsky）。"""
    n = len(hull)
    if n < 3:
        return False
    area2 = sum(hull[i][0] * hull[(i + 1) % n][1] - hull[(i + 1) % n][0] * hull[i][1] for i in range(n))
    pts = hull if area2 >= 0 else list(reversed(hull))
    x0, y0 = p0[0] + (p1[0] - p0[0]) * 0.04, p0[1] + (p1[1] - p0[1]) * 0.04
    x1, y1 = p1[0] - (p1[0] - p0[0]) * 0.04, p1[1] - (p1[1] - p0[1]) * 0.04
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for i in range(n):
        ax, ay = pts[i]
        bx, by = pts[(i + 1) % n]
        ex, ey = bx - ax, by - ay
        num0 = ex * (y0 - ay) - ey * (x0 - ax)
        den = ex * dy - ey * dx
        if abs(den) < 1e-12:
            if num0 < 0:
                return False
            continue
        t = -num0 / den
        if den > 0:
            if t > t0:
                t0 = t
        elif t < t1:
            t1 = t
        if t0 > t1:
            return False
    return True


def _rect_corners(box):
    return [(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])]


def _segs_cross(a, b, c, d) -> bool:
    def cross(o, p, q):
        return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])
    d1, d2 = cross(c, d, a), cross(c, d, b)
    d3, d4 = cross(a, b, c), cross(a, b, d)
    return ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0))


def _obj_screen_hull(obj, verts, tris, cam):
    if obj is None:
        return []
    pts = []
    tis = obj.tri_indices
    step = max(1, len(tis) // 300)
    for t in tis[::step]:
        b = 3 * t
        for k in (0, 1, 2):
            vi = 3 * tris[b + k]
            p = cam.project(verts[vi], verts[vi + 1], verts[vi + 2])
            pts.append((p[0], p[1]))
    return convex_hull(pts)


def _is_blue_body_px(c) -> bool:
    r, g, b = c
    return b - r >= 40 and b - g >= 12 and b >= 85


def _is_orange_body_px(c) -> bool:
    r, g, b = c
    return r - b >= 50 and g - b >= 20 and r >= 95


def _is_green_board_px(c) -> bool:
    r, g, b = c
    return g - r >= 35 and g - b >= 20 and g >= 70


def _is_red_ov_px(c) -> bool:
    r, g, b = c
    return r >= 150 and r - g >= 110 and r - b >= 110


def _px_patch_match(cv, x, y, pred, need=4) -> bool:
    xi, yi = int(round(x)), int(round(y))
    offsets = ((0, 0), (-4, 0), (4, 0), (0, -4), (0, 4))
    hits = 0
    for dx, dy in offsets:
        if pred(cv.pixel_rgb(xi + dx, yi + dy)):
            hits += 1
    return hits >= need


def _body_anchor_candidates(obj, verts, tris, cam, panel_box):
    """在朝向镜头的碰撞件三角面内部均匀撒三维点并投影（后续用真实渲染像素颜色校验落在可见本体上）。"""
    out = []
    tis = obj.tri_indices
    step = max(1, len(tis) // 500)
    vdir = cam.v
    grid = [(i / 4.0, j / 4.0) for i in range(5) for j in range(5) if i + j <= 4]
    for t in tis[::step]:
        b = 3 * t
        i0, i1, i2 = 3 * tris[b], 3 * tris[b + 1], 3 * tris[b + 2]
        n = _tri_normal(verts, i0, i1, i2)
        if n is None or (n[0] * vdir[0] + n[1] * vdir[1] + n[2] * vdir[2]) < 0.05:
            continue
        x0, y0, z0 = verts[i0], verts[i0 + 1], verts[i0 + 2]
        x1, y1, z1 = verts[i1], verts[i1 + 1], verts[i1 + 2]
        x2, y2, z2 = verts[i2], verts[i2 + 1], verts[i2 + 2]
        for u, v in grid:
            w = 1.0 - u - v
            p = cam.project(u * x1 + v * x2 + w * x0, u * y1 + v * y2 + w * y0, u * z1 + v * z2 + w * z0)
            if panel_box[0] <= p[0] <= panel_box[2] and panel_box[1] <= p[1] <= panel_box[3]:
                out.append((p[0], p[1]))
    return sorted(set((round(x, 1), round(y, 1)) for x, y in out))


def _seg_pred_hits(cv, p0, p1, pred, n: int = 36) -> int:
    hits = 0
    for i in range(3, n - 4):
        t = i / float(n)
        x = p0[0] + (p1[0] - p0[0]) * t
        y = p0[1] + (p1[1] - p0[1]) * t
        if pred(cv.pixel_rgb(x, y)):
            hits += 1
    return hits


def _seg_red_hits(cv, p0, p1, n: int = 36) -> int:
    return _seg_pred_hits(cv, p0, p1, _is_red_ov_px, n)


def _box_nonbg_hits(cv, box) -> int:
    bx0, by0, bx1, by1 = box
    non_bg = 0
    for gx in range(1, 6):
        for gy in range(1, 4):
            x = bx0 + (bx1 - bx0) * gx / 6.0
            y = by0 + (by1 - by0) * gy / 4.0
            r, g, b = cv.pixel_rgb(x, y)
            if r < 236 or g < 236 or b < 236:
                non_bg += 1
    return non_bg


def _layout_closeup_tags(cv, cam, c, oa, ob, objs_a, objs_b, verts_a, tris_a, verts_b, tris_b,
                         name_a, name_b, panel_box=(28, 86, 1020, 930)):
    """特写引线布局：先按真实渲染像素筛出可见浅蓝/浅橙本体表面锚点，再选不横穿红块、灰柱与彼此标签框的引线。"""
    cv.flush_draw()
    cx, cy, _cz = c["centroidMm"]
    z_lo, z_hi = _overlap_z_range(c)
    bx = c["bboxMm"]
    wx, wy, wz = c["worstPointMm"]
    wp_s = cam.project(wx, wy, wz)[:2]

    # 周边参照轮廓（几何快速排除横穿灰色圆柱等）
    hull_a = _obj_screen_hull(oa, verts_a, tris_a, cam) if (oa is not None and not oa.is_substrate) else []
    hull_b = _obj_screen_hull(ob, verts_b, tris_b, cam) if (ob is not None and not ob.is_substrate) else []
    focus_hulls = []
    a_bb = oa.bbox_world if oa is not None else (bx["min"][0], bx["min"][1], 0.0, bx["max"][0], bx["max"][1], 1.0)
    b_bb = ob.bbox_world if ob is not None else a_bb
    sx_span = max(a_bb[3] - a_bb[0], b_bb[3] - b_bb[0], 18.0)
    sy_span = max(a_bb[4] - a_bb[1], b_bb[4] - b_bb[1], 18.0)
    gx0 = min(a_bb[0], b_bb[0]) - 0.7 * sx_span
    gx1 = max(a_bb[3], b_bb[3]) + 0.7 * sx_span
    gy0 = min(a_bb[1], b_bb[1]) - 0.7 * sy_span
    gy1 = max(a_bb[4], b_bb[4]) + 0.7 * sy_span
    b_gap_z = next((o.bbox_world[2] for o in objs_b if o.is_substrate), None)
    a_gap_z = next((o.bbox_world[5] for o in objs_a if o.is_substrate), None)
    for lst, verts, tris, bd in ((objs_a, verts_a, tris_a, "A"), (objs_b, verts_b, tris_b, "B")):
        for o in lst:
            if o.is_substrate or o is oa or o is ob or o.label in (c["partA"], c["partB"]):
                continue
            if bd == "B" and b_gap_z is not None and o.bbox_world[2] >= b_gap_z - 0.05:
                continue
            if bd == "A" and a_gap_z is not None and o.bbox_world[5] <= a_gap_z + 0.05:
                continue
            bb = o.bbox_world
            if bb[3] < gx0 or bb[0] > gx1 or bb[4] < gy0 or bb[1] > gy1:
                continue
            h = _obj_screen_hull(o, verts, tris, cam)
            if len(h) >= 3:
                focus_hulls.append(h)

    def visible_anchors(obj, verts, tris, pred):
        if obj is None:
            return []
        polys = []
        tis = obj.tri_indices
        step = max(1, len(tis) // 1500)
        vdir = cam.v
        xmin, ymin, xmax, ymax = 1e9, 1e9, -1e9, -1e9
        for t in tis[::step]:
            b = 3 * t
            i0, i1, i2 = 3 * tris[b], 3 * tris[b + 1], 3 * tris[b + 2]
            n = _tri_normal(verts, i0, i1, i2)
            if n is None or (n[0] * vdir[0] + n[1] * vdir[1] + n[2] * vdir[2]) < 0.0:
                continue
            p0 = cam.project(verts[i0], verts[i0 + 1], verts[i0 + 2])[:2]
            p1 = cam.project(verts[i1], verts[i1 + 1], verts[i1 + 2])[:2]
            p2 = cam.project(verts[i2], verts[i2 + 1], verts[i2 + 2])[:2]
            polys.append((p0, p1, p2))
            for px_, py_ in (p0, p1, p2):
                xmin, xmax = min(xmin, px_), max(xmax, px_)
                ymin, ymax = min(ymin, py_), max(ymax, py_)
        if obj.is_substrate or not polys:
            cxs, cys = cam.project(0.5 * (bx["min"][0] + bx["max"][0]), 0.5 * (bx["min"][1] + bx["max"][1]), obj.bbox_world[5])[:2]
            xmin, xmax = max(panel_box[0], cxs - 95.0), min(panel_box[2], cxs + 95.0)
            ymin, ymax = max(panel_box[1], cys - 95.0), min(panel_box[3], cys + 95.0)
            check_poly = False
        else:
            xmin, xmax = max(panel_box[0], int(xmin)), min(panel_box[2], int(xmax) + 1)
            ymin, ymax = max(panel_box[1], int(ymin)), min(panel_box[3], int(ymax) + 1)
            check_poly = len(polys) <= 300

        def in_any_tri(x, y):
            for (ax, ay), (bx_, by_), (cx_, cy_) in polys:
                d1 = (bx_ - ax) * (y - ay) - (by_ - ay) * (x - ax)
                d2 = (cx_ - bx_) * (y - by_) - (cy_ - by_) * (x - bx_)
                d3 = (ax - cx_) * (y - cy_) - (ay - cy_) * (x - cx_)
                if (d1 >= -0.5 and d2 >= -0.5 and d3 >= -0.5) or (d1 <= 0.5 and d2 <= 0.5 and d3 <= 0.5):
                    return True
            return False

        # 直接在最终渲染图上密扫属于该器件投影的可见本体色像素，窄橙边/窄蓝角也不漏
        out = []
        for yi in range(int(ymin), int(ymax) + 1, 3):
            for xi in range(int(xmin), int(xmax) + 1, 3):
                if math.hypot(xi - wp_s[0], yi - wp_s[1]) < 22.0:
                    continue
                if not pred(cv.pixel_rgb(xi, yi)):
                    continue
                if not _px_patch_match(cv, xi, yi, pred, need=4):
                    continue
                if check_poly and not in_any_tri(xi, yi):
                    continue
                out.append((float(xi), float(yi)))
        if len(out) > 220:
            stp = len(out) / 220.0
            out = [out[int(i * stp)] for i in range(220)]
        return out

    anc_a = visible_anchors(oa, verts_a, tris_a, _is_green_board_px if (oa is not None and oa.is_substrate) else _is_blue_body_px)
    anc_b = visible_anchors(ob, verts_b, tris_b, _is_orange_body_px)

    # 兜底：万一某方向本体全部被遮挡无同色像素，退回包围盒投影点（仍尽力避开障碍）
    if not anc_a:
        bb = oa.bbox_world if oa is not None else (bx["min"][0], bx["min"][1], 0.0, bx["max"][0], bx["max"][1], 1.0)
        pa = cam.project(0.5 * (bb[0] + bb[3]), 0.5 * (bb[1] + bb[4]), bb[5])
        anc_a = [(pa[0], pa[1])]
    if not anc_b:
        bb = ob.bbox_world if ob is not None else (bx["min"][0], bx["min"][1], 3.0, bx["max"][0], bx["max"][1], 5.0)
        pb = cam.project(0.5 * (bb[0] + bb[3]), 0.5 * (bb[1] + bb[4]), bb[2])
        anc_b = [(pb[0], pb[1])]

    def candidates_for(anchors, txt, colr, slots, other_body_pred):
        bw = max(196, min(400, cv.text_width(txt, 13, True) + 22))
        bh = 32
        cand = []
        for si, (sx, sy) in enumerate(slots):
            bx0 = max(24.0, min(float(sx), 1024.0 - bw))
            by0 = max(82.0, min(float(sy), 930.0 - bh))
            box = (bx0, by0, bx0 + bw, by0 + bh)
            bcorners = _rect_corners(box)
            box_pen = _box_nonbg_hits(cv, box) * 26.0
            for h in focus_hulls:
                for cxp, cyp in bcorners:
                    if _point_in_poly(cxp, cyp, h):
                        box_pen += 160.0
                        break
            best = None
            for a in anchors:
                lx = min(max(a[0], box[0]), box[2])
                ly = min(max(a[1], box[1]), box[3])
                p0, p1 = (lx, ly), a
                cost = math.hypot(a[0] - lx, a[1] - ly) * 0.018 + si * 1.5 + box_pen
                cost += _seg_red_hits(cv, p0, p1) * 34.0
                cost += _seg_pred_hits(cv, p0, p1, other_body_pred) * 9.0
                for h in focus_hulls:
                    if _seg_hits_convex(p0, p1, h):
                        cost += 700.0
                if math.hypot(a[0] - wp_s[0], a[1] - wp_s[1]) < 30.0:
                    cost += 140.0
                if best is None or cost < best[0]:
                    best = (cost, box, a)
            cand.append(best)
        cand.sort(key=lambda it: it[0])
        picked = []
        for it in cand:
            if all(math.hypot(it[2][0] - p[2][0], it[2][1] - p[2][1]) > 18.0 or abs(it[1][0] - p[1][0]) > 1 for p in picked):
                picked.append(it)
            if len(picked) >= 12:
                break
        return picked

    slots_a = [(28, 86), (272, 86), (516, 86), (756, 86), (756, 240), (756, 380), (756, 600), (28, 830), (480, 888), (28, 260)]
    slots_b = [(28, 888), (272, 888), (516, 86), (756, 86), (756, 220), (516, 888), (28, 120), (756, 760), (272, 86), (480, 260)]
    col_a = (28, 98, 186)
    col_b = (212, 118, 18)
    txt_a = f"{name_a}：{c['shortA']}"
    txt_b = f"{name_b}：{c['shortB']}"
    cand_a = candidates_for(anc_a, txt_a, col_a, slots_a, _is_orange_body_px)
    cand_b = candidates_for(anc_b, txt_b, col_b, slots_b, _is_blue_body_px)

    best_pair = None
    best_cost = None
    for ca in cand_a:
        for cb in cand_b:
            ba, bb_ = ca[1], cb[1]
            cost = ca[0] + cb[0]
            if not (ba[2] < bb_[0] or ba[0] > bb_[2] or ba[3] < bb_[1] or ba[1] > bb_[3]):
                cost += 5000.0
            la0 = (min(max(ca[2][0], ba[0]), ba[2]), min(max(ca[2][1], ba[1]), ba[3]))
            lb0 = (min(max(cb[2][0], bb_[0]), bb_[2]), min(max(cb[2][1], bb_[1]), bb_[3]))
            if _seg_hits_convex(la0, ca[2], _rect_corners(bb_)):
                cost += 2000.0
            if _seg_hits_convex(lb0, cb[2], _rect_corners(ba)):
                cost += 2000.0
            if math.hypot(ca[2][0] - cb[2][0], ca[2][1] - cb[2][1]) < 42.0:
                cost += 900.0
            if _segs_cross(la0, ca[2], lb0, cb[2]):
                cost += 3000.0
            if best_cost is None or cost < best_cost:
                best_cost = cost
                best_pair = (ca, cb)

    ca, cb = best_pair
    tags = [
        ("A", ca[1], txt_a, col_a, ca[2]),
        ("B", cb[1], txt_b, col_b, cb[2]),
    ]

    # 小红标签指鲜红重叠区：放在空白底面上，短红线指向重叠区顶面中心（避开本体与 A/B 框）
    o_anchor = cam.project(cx, cy, z_hi)[:2]
    txt_r = "实测重叠区"
    bw_r = max(118, cv.text_width(txt_r, 12, True) + 20)
    bh_r = 28
    best_r = None
    for rad in (95.0, 135.0, 178.0, 222.0):
        for k in range(12):
            ang = math.radians(30.0 * k + 15.0)
            cx_b = o_anchor[0] + rad * math.cos(ang)
            cy_b = o_anchor[1] + rad * math.sin(ang)
            bx0 = max(28.0, min(cx_b - 0.5 * bw_r, 1018.0 - bw_r))
            by0 = max(86.0, min(cy_b - 0.5 * bh_r, 928.0 - bh_r))
            box = (bx0, by0, bx0 + bw_r, by0 + bh_r)
            lx = min(max(o_anchor[0], box[0]), box[2])
            ly = min(max(o_anchor[1], box[1]), box[3])
            p0, p1 = (lx, ly), o_anchor
            cost = math.hypot(o_anchor[0] - lx, o_anchor[1] - ly) * 0.03 + _box_nonbg_hits(cv, box) * 40.0
            la0 = (min(max(ca[2][0], ca[1][0]), ca[1][2]), min(max(ca[2][1], ca[1][1]), ca[1][3]))
            lb0 = (min(max(cb[2][0], cb[1][0]), cb[1][2]), min(max(cb[2][1], cb[1][1]), cb[1][3]))
            for tb in (ca[1], cb[1]):
                if not (box[2] < tb[0] or box[0] > tb[2] or box[3] < tb[1] or box[1] > tb[3]):
                    cost += 4000.0
                if _seg_hits_convex(p0, p1, _rect_corners(tb)):
                    cost += 1200.0
            if _seg_hits_convex(la0, ca[2], _rect_corners(box)) or _seg_hits_convex(lb0, cb[2], _rect_corners(box)):
                cost += 3000.0
            for h in focus_hulls:
                if _seg_hits_convex(p0, p1, h):
                    cost += 350.0
            if math.hypot(o_anchor[0] - wp_s[0], o_anchor[1] - wp_s[1]) < 24.0 and rad > 120.0:
                cost += 40.0
            if best_r is None or cost < best_r[0]:
                best_r = (cost, box, (210, 28, 28), o_anchor)
    tags.append(("ov", best_r[1], txt_r, best_r[2], best_r[3]))
    return tags


def _draw_3d_scene(cv, cam: Camera, objs_a, objs_b, verts_a, tris_a, verts_b, tris_b,
                   collisions, max_render_tris=60000, focus_box=None, nearby_only=False,
                   cull=True, glass_b_pcb=True):
    col_map = {}
    for c in collisions:
        col_map.setdefault(c["partA"], []).append(c)
        col_map.setdefault(c["partB"], []).append(c)
    hi_labels = set(col_map.keys())

    def in_focus(bb):
        if focus_box is None:
            return True
        fx0, fy0, fz0, fx1, fy1, fz1 = focus_box
        return not (bb[3] < fx0 or bb[0] > fx1 or bb[1] > fy1 or bb[4] < fy0 or bb[5] < fz0 or bb[2] > fz1)

    # item: (depth, area2d, pts2d, fill_color_or_None, outline_or_None, ow, is_hi)
    floor_items = []
    normal_items = []
    glass_outline_pts: list[tuple[float, float]] = []

    sub_a_obj = next((o for o in objs_a if o.is_substrate), None)
    sub_b_obj = next((o for o in objs_b if o.is_substrate), None)
    a_gap_z = sub_a_obj.bbox_world[5] if sub_a_obj is not None else None
    b_gap_z = sub_b_obj.bbox_world[2] if sub_b_obj is not None else None

    def add_object(obj, board, verts, tris):
        is_col = obj.label in hi_labels and not obj.is_substrate
        if nearby_only and not obj.is_substrate and obj.label not in col_map:
            # 特写聚焦层间间隙：不画上板 TOP 外侧（高于 B 底面）或下板底面外侧的非碰撞器件，避免高悬前景圆柱遮挡碰撞件本体
            if board == "B" and b_gap_z is not None and obj.bbox_world[2] >= b_gap_z - 0.05:
                return
            if board == "A" and a_gap_z is not None and obj.bbox_world[5] <= a_gap_z + 0.05:
                return
        if nearby_only and not in_focus(obj.bbox_world) and obj.label not in col_map:
            return
        base = _part_base_color(obj, board, is_col)
        if nearby_only and obj.label not in col_map:
            base = (226, 231, 236) if not obj.is_substrate else (212, 226, 216)

        is_glass_pcb = (board == "B" and obj.is_substrate and glass_b_pcb)

        light = cam.light
        vdir = cam.v
        for t in obj.tri_indices:
            b = 3 * t
            i0 = 3 * tris[b]
            i1 = 3 * tris[b + 1]
            i2 = 3 * tris[b + 2]
            n = _tri_normal(verts, i0, i1, i2)
            if n is None:
                continue
            ndv = n[0] * vdir[0] + n[1] * vdir[1] + n[2] * vdir[2]
            if cull and ndv <= 0.0:
                continue
            x0, y0, z0 = verts[i0], verts[i0 + 1], verts[i0 + 2]
            x1, y1, z1 = verts[i1], verts[i1 + 1], verts[i1 + 2]
            x2, y2, z2 = verts[i2], verts[i2 + 1], verts[i2 + 2]
            p0 = cam.project(x0, y0, z0)
            p1 = cam.project(x1, y1, z1)
            p2 = cam.project(x2, y2, z2)
            area = abs((p1[0] - p0[0]) * (p2[1] - p0[1]) - (p2[0] - p0[0]) * (p1[1] - p0[1])) * 0.5
            if area < 0.35 and not is_col:
                continue
            pts = [(p0[0], p0[1]), (p1[0], p1[1]), (p2[0], p2[1])]
            depth = (p0[2] + p1[2] + p2[2]) / 3.0

            if is_glass_pcb:
                # 上板 PCB 作玻璃透视：侧壁实体浅蓝灰，水平面只画轻网格线不填实色，避免遮挡层间碰撞件
                glass_outline_pts.extend([(p0[0], p0[1]), (p1[0], p1[1]), (p2[0], p2[1])])
                if abs(n[2]) < 0.45:
                    col = _lambert_color((176, 200, 220), n, light)
                    normal_items.append((depth, area, pts, col, (110, 142, 174), 1, False))
                else:
                    if area >= 5.0:
                        normal_items.append((depth, area, pts, None, (186, 206, 224), 1, False))
                continue

            col = _lambert_color(base, n, light)
            if obj.is_substrate and board == "A":
                # 下板 PCB 是层间底部地板平面（z<=top_z_a）：先铺地板，避免大扇形顶面按质心深度盖住站立其上的器件
                floor_items.append((depth, area, pts, col, (32, 96, 64) if area > 30.0 else None, 1, False))
                continue
            if is_col:
                # 本体只涂浅蓝/浅橙并配同色系细描边，鲜红只由 _draw_overlap_solids 画真实重叠区
                body_out = (36, 92, 158) if board == "A" else (172, 104, 20)
                normal_items.append((depth, area, pts, col, body_out if area > 4.0 else None, 1, True))
            else:
                outline = (132, 148, 164) if area > 24.0 and not nearby_only else None
                normal_items.append((depth, area, pts, col, outline, 1, False))

    for oa in objs_a:
        add_object(oa, "A", verts_a, tris_a)
    for ob in objs_b:
        add_object(ob, "B", verts_b, tris_b)

    floor_items.sort(key=lambda it: it[0])
    for _, _, pts, col, outl, ow, _h in floor_items:
        cv.polygon(pts, col, outl, ow)

    if len(normal_items) > max_render_tris:
        hi_set = [it for it in normal_items if it[6]]
        hi_ids = {id(it) for it in hi_set}
        others = [it for it in normal_items if id(it) not in hi_ids]
        budget_others = max(0, max_render_tris - len(hi_set))
        others.sort(key=lambda it: -it[1])
        chosen = hi_set + others[:budget_others]
    else:
        chosen = normal_items
    chosen.sort(key=lambda it: it[0])
    for _, _, pts, col, outl, ow, _h in chosen:
        cv.polygon(pts, col, outl, ow)

    # 玻璃上板的外轮廓凸包（一眼看出上板真实外形与厚度位置，又不是方框遮挡）
    if glass_outline_pts and len(glass_outline_pts) >= 3:
        hull = convex_hull(glass_outline_pts)
        if len(hull) >= 3:
            cv.polygon(hull, None, (88, 124, 162), 2)

    # 最后叠画真实重叠区立体红块：Z 严格取重叠区间、XY 取真实命中网格，鲜红只出现在重叠处
    _draw_overlap_solids(cv, cam, collisions)


def _double_arrow(cv, x0, y0, x1, y1, color, width=2, head=7):
    cv.line([(x0, y0), (x1, y1)], color, width)
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 1e-6:
        return
    ux, uy = dx / L, dy / L
    px, py = -uy, ux
    for sx, sy, sign in ((x0, y0, 1), (x1, y1, -1)):
        bx, by = sx + sign * ux * head, sy + sign * uy * head
        cv.polygon([(sx, sy), (bx + px * head * 0.55, by + py * head * 0.55),
                    (bx - px * head * 0.55, by - py * head * 0.55)], color)


def _draw_axes_triad(cv, cam: Camera, ox=64, oy=1080, size=44):
    for vec, col, name in (((1, 0, 0), (200, 50, 50), "X"), ((0, 1, 0), (40, 145, 70), "Y"), ((0, 0, 1), (45, 90, 210), "Z")):
        dx = vec[0] * cam.r[0] + vec[1] * cam.r[1] + vec[2] * cam.r[2]
        dy = vec[0] * cam.u[0] + vec[1] * cam.u[1] + vec[2] * cam.u[2]
        ex, ey = ox + dx * size, oy - dy * size
        _double_arrow(cv, ox, oy, ex, ey, col, width=2, head=6)
        cv.text(ex + 4, ey - 10, name, 13, col, True)


def render_overview(path: str, name_a: str, name_b: str, objs_a, objs_b, verts_a, tris_a, verts_b, tris_b,
                    placement, report: dict, max_render_tris: int = 60000,
                    az_deg: float = -52.0, el_deg: float = 25.0) -> None:
    import time as _time
    _t_r0 = _time.perf_counter()
    W, H = 1800, 1250
    cv = make_canvas(W, H, (241, 244, 248))
    try:
        cols = report["collisions"]
        n_col = report["interferenceCount"]
        verdict_txt = f"发现 {n_col} 处结构干涉" if report["verdict"] == "collision" else "未发现结构干涉"
        if report["verdict"] != "collision" and n_col:
            verdict_txt = f"发现 {n_col} 处净隙预警"

        # 顶部标题条
        cv.rect(0, 0, W, 66, (25, 36, 50))
        title = f"{name_a} × {name_b} 3D 装配干涉报告  |  板间距 S = {placement.gap_mm:.2f} mm  |  结论：{verdict_txt}"
        tsize = 23
        while cv.text_width(title, tsize, True) > W - 60 and tsize > 15:
            tsize -= 1
        cv.text(24, 18, title, tsize, (255, 255, 255), True)

        # 左侧 3D 主视图面板（约 62%）
        cv.rect(16, 78, 1136, 1136, (255, 255, 255), (206, 214, 224), 1)
        cv.text(30, 86, "真 3D 斜轴测实体图（浅蓝=A侧碰撞件本体 · 浅橙=B侧碰撞件本体 · 鲜红=真实重叠区域）", 14, (60, 70, 85), True)

        objs_by_label = {o.label: o for o in list(objs_a) + list(objs_b)}
        cam = Camera(az_deg=az_deg, el_deg=el_deg)
        sample = []
        for verts in (verts_a, verts_b):
            nv = len(verts) // 3
            step_v = max(1, nv // 12000)
            for i in range(0, nv, step_v):
                sample.append((verts[3 * i], verts[3 * i + 1], verts[3 * i + 2]))
        has_cards = len(cols) > 0
        fit_box = (28, 112, 864, 1122) if has_cards else (34, 112, 1122, 1122)
        cam.fit(sample, fit_box, margin=0.90)

        cv.set_clip(20, 108, 872 if has_cards else 1132, 1132)
        _draw_3d_scene(cv, cam, objs_a, objs_b, verts_a, tris_a, verts_b, tris_b,
                       cols, max_render_tris=max_render_tris)
        cv.clear_clip()
        _draw_axes_triad(cv, cam, ox=50, oy=1100, size=34)

        # 图例（左下角，蓝/橙本体 + 鲜红重叠区分离，按实测字宽排布防重叠）
        cv.rect(116, 1048, 512, 1126, (248, 250, 252), (215, 222, 230), 1)
        cv.rect(126, 1058, 142, 1072, A_COLLISION_BASE, (36, 92, 158), 1)
        t1 = "A侧碰撞件"
        cv.text(148, 1056, t1, 12, (40, 50, 60))
        x2 = 148 + cv.text_width(t1, 12, False) + 18
        cv.rect(x2, 1058, x2 + 16, 1072, B_COLLISION_BASE, (172, 104, 20), 1)
        t2 = "B侧碰撞件"
        cv.text(x2 + 22, 1056, t2, 12, (40, 50, 60))
        x3 = x2 + 22 + cv.text_width(t2, 12, False) + 18
        cv.rect(x3, 1058, x3 + 16, 1072, OVERLAP_RED, OVERLAP_DARK, 1)
        cv.text(x3 + 22, 1056, "真实重叠区", 12, (160, 25, 25), True)
        cv.rect(126, 1092, 142, 1106, (34, 124, 82))
        t3 = f"{name_a} PCB"
        cv.text(148, 1090, t3, 12, (40, 50, 60))
        x4 = 148 + cv.text_width(t3, 12, False) + 18
        cv.rect(x4, 1092, x4 + 16, 1106, (255, 255, 255), (88, 124, 162), 1)
        cv.text(x4 + 22, 1090, f"{name_b} PCB(透视)", 11, (40, 50, 60))

        # 前 6 对碰撞引线 + 右侧白底红框标注卡
        top_cards = cols[:6]
        card_x, card_w, card_h, pitch = 876, 252, 134, 144
        placed = []
        for idx, c in enumerate(top_cards):
            cy_card = 100 + idx * pitch
            cxp = c["centroidMm"][0]
            cyp = c["centroidMm"][1]
            czp = c["centroidMm"][2]
            ax, ay, _ = cam.project(cxp, cyp, czp)
            ay_clamped = max(120, min(1115, ay))
            # 引线先画在卡下层，避免压住卡框
            cv.line([(ax, ay), (card_x, cy_card + card_h / 2)], (210, 35, 35), 2)
            placed.append((ax, ay, idx, c, cy_card))

        for ax, ay, idx, c, cy_card in placed:
            cv.circle(ax, ay, 7, (235, 30, 30), (255, 255, 255), 2)
            # 白底红框卡
            cv.rect(card_x, cy_card, card_x + card_w, cy_card + card_h, (255, 255, 255), (220, 42, 42), 2)
            cv.rect(card_x, cy_card, card_x + card_w, cy_card + 28, (252, 234, 234))
            cv.circle(card_x + 15, cy_card + 14, 10, (220, 35, 35))
            cv.text(card_x + 11 if idx < 9 else card_x + 7, cy_card + 5, str(idx + 1), 13, (255, 255, 255), True)
            pair_title = f"{c['shortA']} ↔ {c['shortB']}"
            tsz = 14
            while cv.text_width(pair_title, tsz, True) > card_w - 46 and tsz > 10:
                tsz -= 1
            cv.text(card_x + 31, cy_card + 5, pair_title, tsz, (165, 20, 20), True)

            pen = c["maxPenetrationMm"]
            pen_s = f"插入深度：{pen:.2f} mm" + (f"（{pen / 10:.2f} cm）" if pen >= 10 else "")
            if c["kind"] == "clearance_deficit":
                pen_s = f"净隙不足：差 {c['clearanceDeficitMm']:.2f} mm"
            lines = [
                (pen_s, (25, 30, 40), True),
                (f"超净高：{c['clearanceDeficitMm']:.2f} mm", (190, 30, 30), True),
                (f"S 需调至 {c['requiredGapMm']:.2f} mm", (40, 50, 70), False),
                (f"重合 {c['overlapSpanMm'][0]:.1f}×{c['overlapSpanMm'][1]:.1f}mm", (40, 50, 70), False),
                (f"面积 {c['overlapAreaMm2']:.1f} mm²", (80, 90, 105), False),
            ]
            # 5 行压缩在 100px 内：行距 19
            for li, (txt, colr, bld) in enumerate(lines):
                fsz = 13
                while cv.text_width(txt, fsz, bld) > card_w - 14 and fsz > 10:
                    fsz -= 1
                cv.text(card_x + 8, cy_card + 31 + li * 20, txt, fsz, colr, bld)

        if len(cols) > 6:
            ny = 100 + 6 * pitch
            cv.rect(card_x, ny, card_x + card_w, ny + 56, (245, 247, 250), (190, 200, 212), 1)
            cv.text(card_x + 10, ny + 6, f"其余 {len(cols) - 6} 处干涉未在主图标注", 12, (60, 70, 85), True)
            cv.text(card_x + 10, ny + 28, "详见 JSON / MD 清单与 HTML 交互页", 12, (90, 100, 115))

        if not cols:
            cv.rect(300, 500, 850, 610, (238, 250, 240), (50, 155, 85), 2)
            cv.text(330, 518, "当前板间距下未发现结构干涉", 26, (30, 125, 60), True)
            cv.text(330, 564, "附组合 3D 模型与 HTML 交互页可旋转复核", 17, (60, 90, 70))

        # ---------------- 右上：最大干涉处俯视叠合放大图 ----------------
        px0, py0, px1, py1 = 1152, 78, 1784, 656
        cv.rect(px0, py0, px1, py1, (255, 255, 255), (206, 214, 224), 1)
        cv.text(px0 + 16, py0 + 10, "最大干涉处俯视叠合放大图（真实网格投影，非方框）", 16, (25, 35, 50), True)

        if cols:
            c0 = cols[0]
            oa = objs_by_label.get(c0["partA"])
            ob = objs_by_label.get(c0["partB"])
            wspan, dspan = c0["overlapSpanMm"]
            cxm = 0.5 * (c0["bboxMm"]["min"][0] + c0["bboxMm"]["max"][0])
            cym = 0.5 * (c0["bboxMm"]["min"][1] + c0["bboxMm"]["max"][1])
            plot_l, plot_t, plot_r, plot_b = px0 + 104, py0 + 64, px1 - 24, py1 - 92

            # 参与绘制的 A、B 碰撞器件全部三角面 XY 顶点 + 重叠网格点，按实际 min/max 外扩 15% 留白
            all_xy = []
            for obj, verts, tris in ((oa, verts_a, tris_a), (ob, verts_b, tris_b)):
                if obj is None:
                    continue
                for t in obj.tri_indices:
                    b = 3 * t
                    for k in (0, 1, 2):
                        vi = 3 * tris[b + k]
                        all_xy.append((verts[vi], verts[vi + 1]))
            for fx, fy in (c0.get("footprintPointsMm") or []):
                all_xy.append((fx, fy))
            if not all_xy:
                bx0 = c0["bboxMm"]
                all_xy = [(bx0["min"][0], bx0["min"][1]), (bx0["max"][0], bx0["max"][1])]
            xy2s, _view_info = fit_xy_view_transform(all_xy, (plot_l, plot_t, plot_r, plot_b), margin_ratio=0.15)
            view_cx, view_cy, view_sc, view_bounds = _view_info

            # 裁剪绘制范围到 plot 子矩形（多边形裁剪到视野内避免画出面板外）
            def clip_poly_to_box(poly, bx0, by0, bx1, by1):
                out = list(poly)
                for edge in range(4):
                    if not out:
                        return []
                    inp = out
                    out = []

                    def inside(p):
                        if edge == 0:
                            return p[0] >= bx0
                        if edge == 1:
                            return p[0] <= bx1
                        if edge == 2:
                            return p[1] >= by0
                        return p[1] <= by1

                    def inter(a, b):
                        if edge == 0:
                            t = (bx0 - a[0]) / ((b[0] - a[0]) or 1e-12)
                        elif edge == 1:
                            t = (bx1 - a[0]) / ((b[0] - a[0]) or 1e-12)
                        elif edge == 2:
                            t = (by0 - a[1]) / ((b[1] - a[1]) or 1e-12)
                        else:
                            t = (by1 - a[1]) / ((b[1] - a[1]) or 1e-12)
                        return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))

                    prev = inp[-1]
                    for cur in inp:
                        if inside(cur):
                            if not inside(prev):
                                out.append(inter(prev, cur))
                            out.append(cur)
                        elif inside(prev):
                            out.append(inter(prev, cur))
                        prev = cur
                return out

            def draw_xy_part(obj, verts, tris, fill_c, out_c, ow):
                # 全部三角面按 fit 后的全器件视野投影（所有顶点已在留白框内，不会裁掉斜件伸出角）
                for t in obj.tri_indices:
                    b = 3 * t
                    i0, i1, i2 = 3 * tris[b], 3 * tris[b + 1], 3 * tris[b + 2]
                    x0, y0 = verts[i0], verts[i0 + 1]
                    x1, y1 = verts[i1], verts[i1 + 1]
                    x2, y2 = verts[i2], verts[i2 + 1]
                    poly = [xy2s(x0, y0), xy2s(x1, y1), xy2s(x2, y2)]
                    poly = clip_poly_to_box(poly, plot_l, plot_t, plot_r, plot_b)
                    if len(poly) >= 3:
                        cv.polygon(poly, fill_c, out_c, ow)

            # B 浅橙垫底，A 浅蓝叠加并保留网格轮廓，B 橙色网格描边最上层保证双方轮廓可见
            if ob is not None:
                draw_xy_part(ob, verts_b, tris_b, (255, 220, 176), None, 1)
            if oa is not None:
                draw_xy_part(oa, verts_a, tris_a, (166, 210, 244), (118, 172, 218), 1)
            if ob is not None:
                draw_xy_part(ob, verts_b, tris_b, None, (226, 136, 28), 2)

            # 重叠区：按 footprintPointsMm 的真实命中网格画鲜红小格（行内相邻合并）
            fps = c0.get("footprintPointsMm") or []
            fstep = c0.get("footprintStepMm") or [0.1, 0.1]
            if fps:
                cells = set()
                inv_cx, inv_cy = 1.0 / fstep[0], 1.0 / fstep[1]
                for fx, fy in fps:
                    cells.add((int(round(fx * inv_cx)), int(round(fy * inv_cy))))
                rows: dict[int, list[int]] = {}
                for ix, iy in cells:
                    rows.setdefault(iy, []).append(ix)
                for iy, ixs in sorted(rows.items()):
                    ixs.sort()
                    runs = []
                    rs = re_ = ixs[0]
                    for v in ixs[1:]:
                        if v == re_ + 1:
                            re_ = v
                        else:
                            runs.append((rs, re_))
                            rs = re_ = v
                    runs.append((rs, re_))
                    yw = (iy / inv_cy)
                    for a, b in runs:
                        xwa = (a - 0.55) * fstep[0]
                        xwb = (b + 0.55) * fstep[0]
                        s_l_top = xy2s(xwa, yw + 0.55 * fstep[1])
                        s_r_bot = xy2s(xwb, yw - 0.55 * fstep[1])
                        cv.fill_rect_px(s_l_top[0], s_l_top[1], s_r_bot[0], s_r_bot[1], (232, 28, 28))
            else:
                bx = c0["bboxMm"]
                s0 = xy2s(bx["min"][0], bx["max"][1])
                s1 = xy2s(bx["max"][0], bx["min"][1])
                cv.rect(min(s0[0], s1[0]), min(s0[1], s1[1]), max(s0[0], s1[0]), max(s0[1], s1[1]), (232, 28, 28))

            cv.rect(plot_l, plot_t, plot_r, plot_b, None, (160, 170, 184), 1)

            # 双向尺寸箭头：紧挨鲜红重叠块标注宽 W 与深 D（不再拉在整个斜件视野边缘）
            ovx0, ovy1 = xy2s(c0["bboxMm"]["min"][0], c0["bboxMm"]["min"][1])
            ovx1, ovy0 = xy2s(c0["bboxMm"]["max"][0], c0["bboxMm"]["max"][1])
            dim_y = max(plot_t + 24.0, min(plot_b - 24.0, max(ovy0, ovy1) + 22.0))
            _double_arrow(cv, ovx0, dim_y, ovx1, dim_y, (190, 30, 30), 2, 7)
            cv.line([(ovx0, max(ovy0, ovy1) + 3), (ovx0, dim_y)], (215, 110, 110), 1)
            cv.line([(ovx1, max(ovy0, ovy1) + 3), (ovx1, dim_y)], (215, 110, 110), 1)
            cv.text((ovx0 + ovx1) / 2 - 34, dim_y + 5, f"宽 {wspan:.2f} mm", 12, (180, 25, 25), True)

            dim_x = max(plot_l + 12.0, min(ovx0, ovx1) - 26.0)
            _double_arrow(cv, dim_x, ovy0, dim_x, ovy1, (190, 30, 30), 2, 7)
            mid_dy = 0.5 * (ovy0 + ovy1)
            cv.text(px0 + 6, mid_dy - 24, "深", 12, (180, 25, 25), True)
            cv.text(px0 + 6, mid_dy - 7, f"{dspan:.2f}", 12, (180, 25, 25), True)
            cv.text(px0 + 6, mid_dy + 10, "mm", 11, (180, 25, 25))

            cv.text(px0 + 16, py1 - 50, f"重叠中心坐标 (x, y) = ({c0['centroidMm'][0]:.2f}, {c0['centroidMm'][1]:.2f}) mm（相对下板原点）", 13, (35, 45, 60), True)
            cv.rect(px0 + 16, py1 - 27, px0 + 30, py1 - 15, (166, 210, 244))
            cv.text(px0 + 34, py1 - 30, f"{c0['shortA']}", 12, (50, 60, 75))
            cv.rect(px0 + 140, py1 - 27, px0 + 154, py1 - 15, (255, 220, 176), (226, 136, 28), 1)
            cv.text(px0 + 158, py1 - 30, f"{c0['shortB']}", 12, (50, 60, 75))
            cv.rect(px0 + 284, py1 - 27, px0 + 298, py1 - 15, (232, 28, 28))
            cv.text(px0 + 302, py1 - 30, "实测干涉重叠区", 12, (160, 30, 30), True)
        else:
            cv.text(px0 + 60, py0 + 180, "无干涉重叠区域可放大展示", 20, (60, 120, 80), True)

        # ---------------- 右下：干涉处侧视高度剖面图 ----------------
        sx0, sy0, sx1, sy1 = 1152, 670, 1784, 1136
        cv.rect(sx0, sy0, sx1, sy1, (255, 255, 255), (206, 214, 224), 1)
        cv.text(sx0 + 16, sy0 + 10, "干涉处侧视高度剖面图（沿最大插入点真实 Z 区间）", 16, (25, 35, 50), True)

        sub_a = next((o for o in objs_a if o.is_substrate), None)
        sub_b = next((o for o in objs_b if o.is_substrate), None)
        a_pcb_bot = sub_a.bbox_world[2] if sub_a else placement.top_z_a - 1.6
        b_pcb_top = sub_b.bbox_world[5] if sub_b else placement.top_z_a + placement.gap_mm + 1.6
        z_base = placement.top_z_a
        z_b_bot = placement.top_z_a + placement.gap_mm

        if cols:
            c0 = cols[0]
            azr = c0["aZRangeAtWorstMm"]
            bzr = c0["bZRangeAtWorstMm"]
            ozr = c0["overlapZRangeAtWorstMm"]
            zlo = min(a_pcb_bot, azr[0]) - max(1.0, placement.gap_mm * 0.35)
            zhi = max(b_pcb_top, bzr[1]) + max(1.2, placement.gap_mm * 0.30)
            py_top = sy0 + 66
            py_bot = sy1 - 58

            def z2y(z):
                return py_bot - (z - zlo) / (zhi - zlo) * (py_bot - py_top)

            # 只画两条干净的基准水平虚线配独立行文字标签（彻底去掉左侧自动刻度数字，消除叠字）
            lbl_a = f"下板顶面 Z={z_base:.2f}"
            lbl_b = f"上板底面 Z=S={placement.gap_mm:.2f}"
            fs_lbl = 12
            wa = cv.text_width(lbl_a, fs_lbl, True)
            wb = cv.text_width(lbl_b, fs_lbl, True)
            axis_x = sx0 + 22 + max(wa, wb)
            s_arrow_x = sx0 + 428
            dash_right = s_arrow_x + 4

            def draw_h_dash(yy, colr):
                xx = axis_x
                while xx < dash_right:
                    cv.line([(xx, yy), (min(xx + 7, dash_right), yy)], colr, 1)
                    xx += 13

            y_a, y_b = z2y(z_base), z2y(z_b_bot)
            draw_h_dash(y_a, (40, 135, 82))
            draw_h_dash(y_b, (60, 115, 175))

            # 标签默认与虚线垂直居中，垂直间距不足时上下错开并用短横线指明对应线
            ty_a, ty_b = y_a - 8.0, y_b - 8.0
            if ty_a - ty_b < 26.0:
                mid_t = 0.5 * (ty_a + ty_b)
                ty_b = max(float(py_top), mid_t - 14.0)
                ty_a = min(float(py_bot - 16), ty_b + 28.0)
            for txt, w_t, yy, ty, colr in (
                (lbl_a, wa, y_a, ty_a, (25, 115, 68)),
                (lbl_b, wb, y_b, ty_b, (45, 100, 160)),
            ):
                cv.text(sx0 + 12, ty, txt, fs_lbl, colr, True)
                tx_end = sx0 + 12 + w_t + 3
                cv.line([(tx_end, ty + 7), (axis_x - 2, ty + 7), (axis_x + 4, yy)], colr, 1)

            # 基板与两碰撞件 Z 区间条（画在虚线之上，A 浅蓝 / B 浅橙 / 重叠鲜红，与 3D 图一致）
            a_lane_l, a_lane_r = sx0 + 188, sx0 + 268
            b_lane_l, b_lane_r = sx0 + 298, sx0 + 378
            ov_l, ov_r = sx0 + 238, sx0 + 328
            cv.rect(a_lane_l, z2y(z_base), a_lane_r, z2y(a_pcb_bot), (34, 124, 82), (20, 85, 55), 1)
            cv.rect(b_lane_l, z2y(b_pcb_top), b_lane_r, z2y(z_b_bot), (172, 196, 216), (110, 140, 170), 1)
            cv.text(a_lane_l - 4, z2y(a_pcb_bot) + 6, "下板基板", 11, (25, 100, 62), True)
            cv.text(b_lane_l - 2, z2y(b_pcb_top) - 20, "上板基板", 11, (60, 100, 145), True)

            cv.rect(a_lane_l, z2y(azr[1]), ov_r, z2y(azr[0]), A_COLLISION_BASE, (36, 92, 158), 1)
            cv.rect(ov_l, z2y(bzr[1]), b_lane_r, z2y(bzr[0]), B_COLLISION_BASE, (172, 104, 20), 1)
            r_top, r_bot = z2y(ozr[1]), z2y(ozr[0])
            cv.rect(ov_l + 4, r_top, ov_r - 4, r_bot, OVERLAP_RED, OVERLAP_DARK, 1)

            # 右侧净距 S 与重叠 Δh 双向尺寸箭头（独立右走廊，标签互不重叠也不碰箭头）
            _double_arrow(cv, s_arrow_x, z2y(z_b_bot), s_arrow_x, z2y(z_base), (200, 35, 35), 2, 7)
            s_mid_y = 0.5 * (z2y(z_base) + z2y(z_b_bot))
            s_top_txt = min(max(s_mid_y - 11.0, float(py_top)), float(py_bot - 36))
            cv.text(s_arrow_x + 8, s_top_txt, "净距 S", 12, (190, 28, 28), True)
            cv.text(s_arrow_x + 8, s_top_txt + 16, f"{placement.gap_mm:.2f} mm", 12, (190, 28, 28), True)

            dh_x = sx0 + 516
            _double_arrow(cv, dh_x, r_bot, dh_x, r_top, (205, 25, 25), 3, 8)
            d_top_txt = min(max(0.5 * (r_top + r_bot) - 11.0, float(py_top)), float(py_bot - 36))
            cv.text(dh_x + 8, d_top_txt, "重叠 Δh", 12, (205, 25, 25), True)
            cv.text(dh_x + 8, d_top_txt + 16, f"{c0['maxPenetrationMm']:.2f} mm", 12, (205, 25, 25), True)

            cv.text(sx0 + 18, sy1 - 46,
                    f"A 碰撞件 Z∈[{azr[0]:.2f}, {azr[1]:.2f}]  |  B 碰撞件 Z∈[{bzr[0]:.2f}, {bzr[1]:.2f}]",
                    11, (45, 55, 70))
            cv.text(sx0 + 18, sy1 - 26,
                    f"当前 S={placement.gap_mm:.2f} mm，消除干涉需调至 S≥{c0['requiredGapMm']:.2f} mm（加高 {c0['clearanceDeficitMm']:.2f} mm）",
                    11, (185, 30, 30), True)
        else:
            axis_x = sx0 + 92
            zlo, zhi = a_pcb_bot - 2.0, b_pcb_top + 3.0
            py_top, py_bot = sy0 + 70, sy1 - 70

            def z2y_clear(z):
                return py_bot - (z - zlo) / (zhi - zlo) * (py_bot - py_top)

            cv.line([(axis_x, py_top), (axis_x, py_bot)], (90, 100, 115), 1)
            cv.rect(sx0 + 210, z2y_clear(z_base), sx0 + 390, z2y_clear(a_pcb_bot), (34, 124, 82), (20, 85, 55), 1)
            cv.rect(sx0 + 210, z2y_clear(b_pcb_top), sx0 + 390, z2y_clear(z_b_bot), (172, 196, 216), (110, 140, 170), 1)
            _double_arrow(cv, sx0 + 460, z2y_clear(z_b_bot), sx0 + 460, z2y_clear(z_base), (30, 95, 160), 2, 8)
            cv.text(sx0 + 470, z2y_clear(0.5 * (z_base + z_b_bot)) - 10, f"S={placement.gap_mm:.2f} mm", 13, (30, 95, 160), True)
            cv.text(sx0 + 24, sy1 - 34, "当前 S 下层间无实体碰撞；可结合 HTML 调 S 滑块自查临界间距。", 12, (45, 100, 65))

        # 底部脚注
        t_info = report["timings"]
        foot1 = (f"装配参数：原点对齐 + dx={placement.dx_mm:.3f} mm, dy={placement.dy_mm:.3f} mm, "
                 f"绕Z旋转={placement.rotate_b_deg:.2f}°, 翻面={'是' if placement.flip_b else '否'}, dz={placement.dz_mm:.4f} mm  |  "
                 f"安全净隙 clearance={report['clearanceMm']:.2f} mm，检测步长 {report['stepMm']} mm")
        foot2 = (f"耗时：解析 {t_info['parseSeconds']:.2f}s + 检测 {t_info['detectSeconds']:.2f}s + 本张渲染 {_time.perf_counter() - _t_r0:.2f}s  |  "
                 f"附组合 3D 模型（assembly.obj/.mtl、assembly.glb）与单文件 HTML 交互查看器（assembly-viewer.html），可旋转、调板间距 S 亲自复核是否重合。")
        cv.text(22, 1146, foot1, 13, (55, 65, 80))
        cv.text(22, 1172, foot2, 13, (55, 65, 80))
        cv.text(22, 1200, "注：红色为实测重叠区域（真实网格/材料区间交集），未把斜摆件画成水平方框；主图标注最多前 6 对，完整清单见 assembly-interference.md / .json。", 12, (105, 115, 130))
        cv.save_png(path)
    finally:
        cv.close()


def _safe_filename_label(s: str) -> str:
    out = []
    for ch in s:
        if ch.isalnum() or ch in ("_", "-", "."):
            out.append(ch)
        else:
            out.append("_")
    res = "".join(out).strip("_") or "part"
    return res[:48]


def closeup_filename(index: int, c: dict) -> str:
    _ = index
    la = c.get("shortA") or c.get("partA", "A")
    lb = c.get("shortB") or c.get("partB", "B")
    return f"overlap-{_safe_filename_label(la)}-vs-{_safe_filename_label(lb)}.png"


def render_closeup(path: str, idx: int, c: dict, objs_a, objs_b, verts_a, tris_a, verts_b, tris_b,
                   placement, name_a: str, name_b: str, max_render_tris: int = 60000) -> None:
    W, H = 1400, 1000
    cv = make_canvas(W, H, (243, 245, 249))
    try:
        cv.rect(0, 0, W, 62, (25, 36, 50))
        title = f"干涉特写 #{idx + 1}：{c['shortA']} ↔ {c['shortB']}   |   当前板间距 S = {placement.gap_mm:.2f} mm"
        cv.text(22, 17, title, 22, (255, 255, 255), True)

        cv.rect(16, 74, 1032, 976, (255, 255, 255), (206, 214, 224), 1)
        cv.rect(1046, 74, 1384, 976, (255, 255, 255), (206, 214, 224), 1)

        cx, cy, cz = c["centroidMm"]
        wsp, dsp = c["overlapSpanMm"]
        half_span = max(14.0, 0.5 * max(wsp, dsp) + 15.0)
        focus_box = (cx - half_span, cy - half_span, cz - half_span * 0.8,
                     cx + half_span, cy + half_span, cz + half_span * 0.8)

        cam = Camera(az_deg=-52.0, el_deg=23.0)
        sample = []
        for verts in (verts_a, verts_b):
            nv = len(verts) // 3
            st = max(1, nv // 25000)
            for i in range(0, nv, st):
                x, y, z = verts[3 * i], verts[3 * i + 1], verts[3 * i + 2]
                if (focus_box[0] <= x <= focus_box[3] and focus_box[1] <= y <= focus_box[4]
                        and focus_box[2] - 10 <= z <= focus_box[5] + 10):
                    sample.append((x, y, z))
        if len(sample) < 8:
            sample = [(cx + dx, cy + dy, cz + dz) for dx in (-10, 10) for dy in (-10, 10) for dz in (-5, 5)]
        cam.fit(sample, (34, 92, 1014, 956), margin=0.94, fixed_target=(cx, cy, cz), fixed_span=2.0 * half_span * 1.15)

        cv.set_clip(20, 78, 1028, 942)
        _draw_3d_scene(cv, cam, objs_a, objs_b, verts_a, tris_a, verts_b, tris_b,
                       [c], max_render_tris=max_render_tris, focus_box=focus_box, nearby_only=True)
        cv.clear_clip()

        # 三色分离标注：蓝框引线指浅蓝 A 本体表面、橙框引线指浅橙 B 本体表面、小红框指鲜红重叠区（自动避开灰色参照圆柱）
        objs_by_label = {o.label: o for o in list(objs_a) + list(objs_b)}
        oa = objs_by_label.get(c["partA"])
        ob = objs_by_label.get(c["partB"])
        tags_layout = _layout_closeup_tags(cv, cam, c, oa, ob, objs_a, objs_b, verts_a, tris_a, verts_b, tris_b,
                                           name_a, name_b)
        for kind, box, txt, colr, anc in tags_layout:
            lx = min(max(anc[0], box[0]), box[2])
            ly = min(max(anc[1], box[1]), box[3])
            cv.line([(lx, ly), (anc[0], anc[1])], colr, 2)
        for kind, box, txt, colr, anc in tags_layout:
            cv.rect(box[0], box[1], box[2], box[3], (255, 255, 255), colr, 2)
            fsz = 13 if kind != "ov" else 12
            while cv.text_width(txt, fsz, True) > (box[2] - box[0]) - 12 and fsz > 10:
                fsz -= 1
            cv.text(box[0] + 9, box[1] + (6 if kind != "ov" else 5), txt, fsz, colr, True)
        for kind, box, txt, colr, anc in tags_layout:
            if kind == "A":
                cv.circle(anc[0], anc[1], 5, (16, 68, 168), (255, 255, 255), 2)
            elif kind == "B":
                cv.circle(anc[0], anc[1], 5, (186, 88, 8), (255, 255, 255), 2)
            else:
                cv.circle(anc[0], anc[1], 3, (150, 12, 12), (255, 220, 220), 1)

        # 最深点大红圈锚点（白色衬底外圈让红圈在鲜红块上也醒目）
        wx, wy, wz = c["worstPointMm"]
        px, py, _ = cam.project(wx, wy, wz)
        cv.circle(px, py, 10, None, (255, 255, 255), 5)
        cv.circle(px, py, 9, None, (200, 14, 14), 3)
        # 右侧说明卡
        X = 1066
        cv.text(X, 92, "怎么撞的 / 差几毫米", 20, (175, 25, 25), True)
        cv.line([(X, 126), (1364, 126)], (225, 80, 80), 2)

        rows = [
            ("碰撞双方", f"{c['shortA']} ↔ {c['shortB']}", (25, 35, 50)),
            ("插入深度", f"{c['maxPenetrationMm']:.2f} mm", (205, 25, 25)),
            ("超出当前净高", f"{c['clearanceDeficitMm']:.2f} mm", (205, 25, 25)),
            ("当前板距 S", f"{placement.gap_mm:.2f} mm", (25, 35, 50)),
            ("建议调至 S ≥", f"{c['requiredGapMm']:.2f} mm", (25, 105, 65)),
            ("重合范围", f"{wsp:.2f} × {dsp:.2f} mm", (25, 35, 50)),
            ("重合面积", f"{c['overlapAreaMm2']:.2f} mm²", (25, 35, 50)),
        ]
        yy = 142
        for label, val, colr in rows:
            cv.text(X, yy, label, 14, (95, 105, 120))
            vsz = 20 if len(val) < 22 else 16
            while cv.text_width(val, vsz, True) > 296 and vsz > 12:
                vsz -= 1
            cv.text(X, yy + 20, val, vsz, colr, True)
            yy += 60

        cv.line([(X, yy + 2), (1364, yy + 2)], (215, 222, 232), 1)
        yy += 14
        cv.text(X, yy, "干涉中心与最深点坐标（mm）", 14, (95, 105, 120))
        cv.text(X, yy + 22, f"中心：({cx:.2f}, {cy:.2f}, {cz:.2f})", 14, (25, 35, 50), True)
        cv.text(X, yy + 44, f"最深：({wx:.2f}, {wy:.2f}, {wz:.2f})", 14, (25, 35, 50), True)
        m = c.get("worstPointMil", [0, 0, 0])
        cv.text(X, yy + 66, f"最深 mil：({m[0]:.1f}, {m[1]:.1f})", 12, (90, 100, 115))
        yy += 98

        cv.text(X, yy, "最小挪位方向（快速估算）", 14, (95, 105, 120))
        sh = c["suggestedMinShiftMm"]
        cv.text(X, yy + 24, f"移动「{sh['movePart']}」", 15, (25, 35, 50), True)
        cv.text(X, yy + 48, f"沿 {sh['axis']} 挪 {sh['deltaMm']:.2f} mm", 19, (30, 95, 175), True)
        # 手动换行写注释
        cv.text(X, yy + 82, "注：基于 XY 包围盒估算方向，", 12, (105, 112, 125))
        cv.text(X, yy + 102, "挪位后请用 HTML/CLI 3D 复核。", 12, (105, 112, 125))

        cv.text(30, 952, "浅蓝 = A侧碰撞器件本体  浅橙 = B侧碰撞器件本体  鲜红 = 实测重叠区域  红圈 = 最大插入深度点", 13, (75, 85, 100), True)
        cv.save_png(path)
    finally:
        cv.close()
