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


def _part_base_color(obj, board, is_col):
    if obj.is_substrate:
        return (34, 124, 82) if board == "A" else (172, 196, 216)
    if is_col:
        return (235, 32, 32)
    if board == "A":
        return _blend_rgb(obj.rgb, (198, 212, 226), 0.72)
    return _blend_rgb(obj.rgb, (224, 215, 200), 0.72)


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
    hi_overlay = []
    glass_outline_pts: list[tuple[float, float]] = []

    def add_object(obj, board, verts, tris):
        is_col = obj.label in hi_labels and not obj.is_substrate
        if nearby_only and not in_focus(obj.bbox_world) and obj.label not in col_map:
            return
        base = _part_base_color(obj, board, is_col)
        if nearby_only and obj.label not in col_map:
            base = (226, 231, 236) if not obj.is_substrate else (212, 226, 216)

        sub_col_bbs = [c["bboxMm"] for c in col_map.get(obj.label, [])] if obj.is_substrate else []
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

            cbase = base
            if sub_col_bbs:
                cxm = (x0 + x1 + x2) / 3.0
                cym = (y0 + y1 + y2) / 3.0
                czm = (z0 + z1 + z2) / 3.0
                for bb in sub_col_bbs:
                    # 先用真实 bbox 快速排除，再把三角面按碰撞 XY 范围精确裁剪（杜绝圆心扇形长面涂满整块板）
                    if (bb["max"][0] >= min(x0, x1, x2) and bb["min"][0] <= max(x0, x1, x2)
                            and bb["max"][1] >= min(y0, y1, y2) and bb["min"][1] <= max(y0, y1, y2)
                            and bb["max"][2] + 2.5 >= min(z0, z1, z2) and bb["min"][2] - 2.5 <= max(z0, z1, z2)):
                        poly_w = _clip_tri_world_xy(verts, i0, i1, i2,
                                                    bb["min"][0], bb["max"][0], bb["min"][1], bb["max"][1])
                        if len(poly_w) >= 3:
                            sp = [cam.project(px_, py_, pz_) for (px_, py_, pz_) in poly_w]
                            spts = [(q[0], q[1]) for q in sp]
                            sdep = sum(q[2] for q in sp) / len(sp)
                            hi_overlay.append((sdep, area, spts, (245, 24, 24), (125, 14, 14), 1, True))
                col = _lambert_color(cbase, n, light)
                if obj.is_substrate and board == "A":
                    floor_items.append((depth, area, pts, col, None, 1, False))
                else:
                    outline = (135, 150, 166) if area > 26.0 and not nearby_only else None
                    normal_items.append((depth, area, pts, col, outline, 1, False))
                continue

            col = _lambert_color(cbase, n, light)
            if obj.is_substrate and board == "A" and not sub_col_bbs:
                # 下板 PCB 是层间底部地板平面（z<=top_z_a）：先铺地板，避免大扇形顶面按质心深度盖住站立其上的器件
                floor_items.append((depth, area, pts, col, (32, 96, 64) if area > 30.0 else None, 1, False))
                continue
            if is_col:
                normal_items.append((depth, area, pts, col, (120, 16, 16), 1, True))
                cz_tri = (z0 + z1 + z2) / 3.0
                for c in col_map[obj.label]:
                    if c.get("kind", "collision") != "collision":
                        continue
                    zr = c.get("overlapZRangeAtWorstMm", [c["bboxMm"]["min"][2], c["bboxMm"]["max"][2]])
                    if zr[0] - 0.18 <= cz_tri <= zr[1] + 0.18:
                        hi_overlay.append((depth, area, pts, (252, 20, 20), (108, 8, 8), 1, True))
                        break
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

    hi_overlay.sort(key=lambda it: it[0])
    for _, _, pts, col, outl, ow, _h in hi_overlay:
        cv.polygon(pts, col, outl, ow)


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
        cv.text(30, 86, "真 3D 斜轴测实体图（真实三角网格投影 · 红块=干涉部位 · 深色描边为最上层高亮）", 14, (60, 70, 85), True)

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
        _draw_axes_triad(cv, cam, ox=54, oy=1104, size=42)

        # 图例（左下角）
        cv.rect(110, 1064, 390, 1124, (248, 250, 252), (215, 222, 230), 1)
        cv.rect(120, 1074, 136, 1088, (34, 124, 82))
        cv.text(142, 1072, f"{name_a} PCB", 12, (40, 50, 60))
        cv.rect(120, 1096, 136, 1110, (255, 255, 255), (88, 124, 162), 1)
        cv.text(142, 1094, f"{name_b} PCB(透视)", 11, (40, 50, 60))
        cv.rect(258, 1074, 274, 1088, (238, 45, 38))
        cv.text(280, 1072, "碰撞器件/区", 12, (40, 50, 60))
        cv.text(258, 1096, f"共 {report['meshInfo']['a']['triangles'] + report['meshInfo']['b']['triangles']} 面", 12, (90, 100, 115))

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
            # 视野框：重叠区 + 周边上下文（约重叠跨度 2.2 倍，最小 10mm）
            half_view = max(5.0, max(wspan, dspan) * 1.35)
            plot_l, plot_t, plot_r, plot_b = px0 + 92, py0 + 86, px1 - 36, py1 - 96
            span_x = span_y = 2.0 * half_view
            sc = min((plot_r - plot_l) / span_x, (plot_b - plot_t) / span_y)
            scx = 0.5 * (plot_l + plot_r)
            scy = 0.5 * (plot_t + plot_b)

            def xy2s(x, y):
                return (scx + (x - cxm) * sc, scy - (y - cym) * sc)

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
                # 仅画 XY 包围盒与视野相交的三角面
                vx0 = cxm - half_view * 1.4
                vx1 = cxm + half_view * 1.4
                vy0 = cym - half_view * 1.4
                vy1 = cym + half_view * 1.4
                for t in obj.tri_indices:
                    b = 3 * t
                    i0, i1, i2 = 3 * tris[b], 3 * tris[b + 1], 3 * tris[b + 2]
                    x0, y0 = verts[i0], verts[i0 + 1]
                    x1, y1 = verts[i1], verts[i1 + 1]
                    x2, y2 = verts[i2], verts[i2 + 1]
                    if max(x0, x1, x2) < vx0 or min(x0, x1, x2) > vx1 or max(y0, y1, y2) < vy0 or min(y0, y1, y2) > vy1:
                        continue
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

            # 双向尺寸箭头：宽 W mm（下方）与 深 D mm（左方）
            ovx0, ovy0 = xy2s(cxm - wspan / 2, cym - dspan / 2)
            ovx1, ovy1 = xy2s(cxm + wspan / 2, cym + dspan / 2)
            dim_y = min(plot_b + 22, max(ovy1 + 18, plot_b - 4))
            _double_arrow(cv, ovx0, dim_y, ovx1, dim_y, (190, 30, 30), 2, 7)
            cv.text((ovx0 + ovx1) / 2 - 44, dim_y + 6, f"宽 {wspan:.2f} mm", 13, (180, 25, 25), True)

            dim_x = max(plot_l - 34, min(ovx0 - 18, plot_l + 6))
            _double_arrow(cv, dim_x, ovy1, dim_x, ovy0, (190, 30, 30), 2, 7)
            cv.text(px0 + 6, (ovy0 + ovy1) / 2 - 22, f"深", 13, (180, 25, 25), True)
            cv.text(px0 + 6, (ovy0 + ovy1) / 2 - 4, f"{dspan:.2f}", 12, (180, 25, 25), True)
            cv.text(px0 + 6, (ovy0 + ovy1) / 2 + 13, "mm", 11, (180, 25, 25))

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

            axis_x = sx0 + 86
            cv.line([(axis_x, py_top), (axis_x, py_bot)], (90, 100, 115), 1)
            for k in range(5):
                zz = zlo + (zhi - zlo) * k / 4.0
                yy = z2y(zz)
                cv.line([(axis_x - 4, yy), (axis_x, yy)], (90, 100, 115), 1)
                cv.text(axis_x - 40, yy - 7, f"{zz:.1f}", 10, (100, 110, 125))

            # 净距 S 双向箭头（左走廊）
            s_arrow_x = sx0 + 124
            _double_arrow(cv, s_arrow_x, z2y(z_b_bot), s_arrow_x, z2y(z_base), (30, 95, 160), 2, 7)
            s_mid_y = 0.5 * (z2y(z_base) + z2y(z_b_bot))
            cv.text(sx0 + 8, s_mid_y - 20, "净距 S", 11, (30, 95, 160), True)
            cv.text(sx0 + 8, s_mid_y - 3, f"{placement.gap_mm:.2f}", 11, (30, 95, 160), True)

            # 基板与两碰撞件 Z 区间条（A 蓝 / B 橙，中间交错处画交集红带）
            a_lane_l, a_lane_r = sx0 + 168, sx0 + 268
            b_lane_l, b_lane_r = sx0 + 298, sx0 + 398
            ov_l, ov_r = sx0 + 238, sx0 + 328

            # 基准线（画在走廊内，标签短两行不碰条）
            for zz, l1, l2, colr, dy_txt in (
                (z_base, "下板顶面", f"Z={z_base:.2f}", (25, 115, 68), -32),
                (z_b_bot, "上板底面", f"Z={z_b_bot:.2f}", (50, 100, 155), 5),
            ):
                yy = z2y(zz)
                xx = axis_x
                while xx < sx0 + 406:
                    cv.line([(xx, yy), (min(xx + 7, sx0 + 406), yy)], colr, 1)
                    xx += 13
                cv.text(sx0 + 136, yy + dy_txt, l1, 10, colr, True)
                cv.text(sx0 + 136, yy + dy_txt + 13, l2, 10, colr, True)

            cv.rect(a_lane_l, z2y(z_base), a_lane_r, z2y(a_pcb_bot), (34, 124, 82), (20, 85, 55), 1)
            cv.rect(b_lane_l, z2y(b_pcb_top), b_lane_r, z2y(z_b_bot), (172, 196, 216), (110, 140, 170), 1)
            cv.text(a_lane_l - 4, z2y(a_pcb_bot) + 6, "下板基板", 11, (25, 100, 62), True)
            cv.text(b_lane_l + 6, z2y(b_pcb_top) - 18, "上板基板", 11, (60, 100, 145), True)

            # A 碰撞件从左侧延伸到重叠区右缘，B 碰撞件从重叠区左缘延伸到右侧
            cv.rect(a_lane_l + 20, z2y(azr[1]), ov_r, z2y(azr[0]), (96, 160, 218), (40, 100, 160), 1)
            cv.rect(ov_l, z2y(bzr[1]), b_lane_r - 20, z2y(bzr[0]), (246, 186, 112), (185, 120, 35), 1)
            r_top, r_bot = z2y(ozr[1]), z2y(ozr[0])
            cv.rect(ov_l + 4, r_top, ov_r - 4, r_bot, (235, 28, 28), (140, 10, 10), 1)

            # 右侧 Δh 双向箭头与独立标签区（不与任何色条重叠）
            dh_x = sx0 + 428
            _double_arrow(cv, dh_x, r_bot, dh_x, r_top, (210, 25, 25), 3, 8)
            lbl_y = min(max(r_top - 8, py_top), py_bot - 66)
            cv.text(dh_x + 8, lbl_y, "重叠 Δh", 13, (205, 25, 25), True)
            cv.text(dh_x + 8, lbl_y + 20, f"{c0['maxPenetrationMm']:.2f} mm", 14, (205, 25, 25), True)
            cv.text(dh_x + 8, lbl_y + 46, f"需加高", 12, (95, 60, 60))
            cv.text(dh_x + 8, lbl_y + 64, f"{c0['clearanceDeficitMm']:.2f} mm", 13, (205, 25, 25), True)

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

        # 标记下板件与上板件各自位置小标签，避免两个红件分不清谁是谁
        objs_by_label = {o.label: o for o in list(objs_a) + list(objs_b)}
        oa = objs_by_label.get(c["partA"])
        ob = objs_by_label.get(c["partB"])
        tags = []
        if oa is not None:
            bb = oa.bbox_world
            if oa.is_substrate:
                p = cam.project(c["bboxMm"]["min"][0], c["bboxMm"]["min"][1], c["bboxMm"]["max"][2])
            else:
                p = cam.project(0.5 * (bb[0] + bb[3]), 0.5 * (bb[1] + bb[4]), bb[5])
            tags.append((p[0], p[1], f"{name_a}侧：{c['shortA']}", (35, 95, 175), (32, 88)))
        if ob is not None:
            bb = ob.bbox_world
            p = cam.project(0.5 * (bb[0] + bb[3]), 0.5 * (bb[1] + bb[4]), bb[2])
            tags.append((p[0], p[1], f"{name_b}侧：{c['shortB']}", (190, 105, 20), (32, 866)))
        for tx, ty, txt, colr, (lx0, ly0) in tags:
            cv.line([(tx, ty), (lx0 + 112, ly0 + 15)], colr, 2)
            cv.rect(lx0, ly0, lx0 + 240, ly0 + 30, (255, 255, 255), colr, 2)
            cv.text(lx0 + 8, ly0 + 5, txt, 13, colr, True)

        # 最深点大红圈锚点
        wx, wy, wz = c["worstPointMm"]
        px, py, _ = cam.project(wx, wy, wz)
        cv.circle(px, py, 9, None, (180, 10, 10), 3)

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

        cv.text(30, 952, "浅灰/淡绿 = 周边器件与板体轮廓（提供位置参照）；鲜红 = 碰撞两器件及其交集区三角面；红圈 = 最大插入深度点", 13, (75, 85, 100))
        cv.save_png(path)
    finally:
        cv.close()
