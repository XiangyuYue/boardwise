"""Pure-Python (stdlib-only, zero subprocess) SVG rasterizer for boardwise offline preview SVGs.

Supports rect, line, circle, polyline, path (M/L/H/V/Z absolute & relative), text (5x7 ASCII bitmap font).
Writes uncompressed-scanline zlib PNG with proper CRC32 chunks. Deterministic.
"""
from __future__ import annotations
import math, re, struct, sys, zlib
import xml.etree.ElementTree as ET
from pathlib import Path

FONT_5X7 = {
    '0': ["01110","10001","10011","10101","11001","10001","01110"],
    '1': ["00100","01100","00100","00100","00100","00100","01110"],
    '2': ["01110","10001","00001","00010","00100","01000","11111"],
    '3': ["11110","00001","00001","01110","00001","00001","11110"],
    '4': ["00010","00110","01010","10010","11111","00010","00010"],
    '5': ["11111","10000","11110","00001","00001","10001","01110"],
    '6': ["00110","01000","10000","11110","10001","10001","01110"],
    '7': ["11111","00001","00010","00100","01000","01000","01000"],
    '8': ["01110","10001","10001","01110","10001","10001","01110"],
    '9': ["01110","10001","10001","01111","00001","00010","01100"],
    'A': ["01110","10001","10001","11111","10001","10001","10001"],
    'B': ["11110","10001","10001","11110","10001","10001","11110"],
    'C': ["01110","10001","10000","10000","10000","10001","01110"],
    'D': ["11100","10010","10001","10001","10001","10010","11100"],
    'E': ["11111","10000","10000","11110","10000","10000","11111"],
    'F': ["11111","10000","10000","11110","10000","10000","10000"],
    'G': ["01110","10001","10000","10111","10001","10001","01111"],
    'H': ["10001","10001","10001","11111","10001","10001","10001"],
    'I': ["01110","00100","00100","00100","00100","00100","01110"],
    'J': ["00111","00010","00010","00010","10010","10010","01100"],
    'K': ["10001","10010","10100","11000","10100","10010","10001"],
    'L': ["10000","10000","10000","10000","10000","10000","11111"],
    'M': ["10001","11011","10101","10101","10001","10001","10001"],
    'N': ["10001","11001","10101","10011","10001","10001","10001"],
    'O': ["01110","10001","10001","10001","10001","10001","01110"],
    'P': ["11110","10001","10001","11110","10000","10000","10000"],
    'Q': ["01110","10001","10001","10001","10101","10010","01101"],
    'R': ["11110","10001","10001","11110","10100","10010","10001"],
    'S': ["01111","10000","10000","01110","00001","00001","11110"],
    'T': ["11111","00100","00100","00100","00100","00100","00100"],
    'U': ["10001","10001","10001","10001","10001","10001","01110"],
    'V': ["10001","10001","10001","10001","10001","01010","00100"],
    'W': ["10001","10001","10001","10101","10101","10101","01010"],
    'X': ["10001","10001","01010","00100","01010","10001","10001"],
    'Y': ["10001","10001","01010","00100","00100","00100","00100"],
    'Z': ["11111","00001","00010","00100","01000","10000","11111"],
    'a': ["00000","00000","01110","00001","01111","10001","01111"],
    'b': ["10000","10000","10110","11001","10001","10001","11110"],
    'c': ["00000","00000","01110","10000","10000","10001","01110"],
    'd': ["00001","00001","01101","10011","10001","10001","01111"],
    'e': ["00000","00000","01110","10001","11111","10000","01110"],
    'f': ["00110","01001","01000","11100","01000","01000","01000"],
    'g': ["00000","01111","10001","10001","01111","00001","01110"],
    'h': ["10000","10000","10110","11001","10001","10001","10001"],
    'i': ["00100","00000","01100","00100","00100","00100","01110"],
    'j': ["00010","00000","00110","00010","00010","10010","01100"],
    'k': ["10000","10000","10010","10100","11000","10100","10010"],
    'l': ["01100","00100","00100","00100","00100","00100","01110"],
    'm': ["00000","00000","11010","10101","10101","10101","10101"],
    'n': ["00000","00000","10110","11001","10001","10001","10001"],
    'o': ["00000","00000","01110","10001","10001","10001","01110"],
    'p': ["00000","11110","10001","10001","11110","10000","10000"],
    'q': ["00000","01111","10001","10001","01111","00001","00001"],
    'r': ["00000","00000","10110","11001","10000","10000","10000"],
    's': ["00000","00000","01111","10000","01110","00001","11110"],
    't': ["01000","01000","11100","01000","01000","01001","00110"],
    'u': ["00000","00000","10001","10001","10001","10011","01101"],
    'v': ["00000","00000","10001","10001","10001","01010","00100"],
    'w': ["00000","00000","10001","10001","10101","10101","01010"],
    'x': ["00000","00000","10001","01010","00100","01010","10001"],
    'y': ["00000","10001","10001","10001","01111","00001","01110"],
    'z': ["00000","00000","11111","00010","00100","01000","11111"],
    ' ': ["00000"]*7, '-': ["00000","00000","00000","11111","00000","00000","00000"],
    '_': ["00000","00000","00000","00000","00000","00000","11111"],
    '.': ["00000","00000","00000","00000","00000","01100","01100"],
    ',': ["00000","00000","00000","00000","01100","00100","01000"],
    '/': ["00001","00010","00010","00100","01000","01000","10000"],
    ':': ["00000","01100","01100","00000","01100","01100","00000"],
    '(': ["00010","00100","01000","01000","01000","00100","00010"],
    ')': ["01000","00100","00010","00010","00010","00100","01000"],
    '[': ["01110","01000","01000","01000","01000","01000","01110"],
    ']': ["01110","00010","00010","00010","00010","00010","01110"],
    '+': ["00000","00100","00100","11111","00100","00100","00000"],
    '=': ["00000","00000","11111","00000","11111","00000","00000"],
    '%': ["11001","11010","00010","00100","01000","01011","10011"],
    '>': ["01000","00100","00010","00001","00010","00100","01000"],
    '<': ["00010","00100","01000","10000","01000","00100","00010"],
    '?': ["01110","10001","00001","00110","00100","00000","00100"],
    '#': ["01010","11111","01010","01010","11111","01010","00000"],
    '|': ["00100","00100","00100","00100","00100","00100","00100"],
    "'": ["00100","00100","01000","00000","00000","00000","00000"],
}

def parse_color(c, default=None):
    if not c or c == 'none': return default
    c = c.strip()
    if c.startswith('#') and len(c) == 7:
        try: return (int(c[1:3],16), int(c[3:5],16), int(c[5:7],16))
        except Exception: return default
    named = {'black': (0,0,0), 'white': (255,255,255), 'red': (220,0,0), 'blue': (0,0,220),
             'green': (0,128,0), 'gray': (128,128,128), 'grey': (128,128,128)}
    return named.get(c.lower(), default)

class Canvas:
    def __init__(self, w, h, bg=(255,255,255)):
        self.w, self.h = w, h
        self.buf = bytearray(bg * (w * h))
    def set_px(self, x, y, col):
        x, y = int(x), int(y)
        if 0 <= x < self.w and 0 <= y < self.h and col is not None:
            i = (y * self.w + x) * 3
            self.buf[i:i+3] = bytes(col)
    def draw_line(self, x1, y1, x2, y2, col, width=1.0):
        if col is None: return
        n = int(max(abs(x2 - x1), abs(y2 - y1))) + 1
        r = max(0, int(round(width / 2.0)) - (0 if width < 1.6 else 0))
        for i in range(n + 1):
            t = i / max(1, n)
            px, py = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
            if width <= 1.3:
                self.set_px(round(px), round(py), col)
            else:
                ir = int(math.ceil(width / 2.0))
                for dx in range(-ir, ir + 1):
                    for dy in range(-ir, ir + 1):
                        if dx*dx + dy*dy <= (width/2.0 + 0.3)**2:
                            self.set_px(int(round(px)) + dx, int(round(py)) + dy, col)
    def fill_rect(self, x0, y0, x1, y1, col):
        if col is None: return
        xa, xb = max(0, int(round(min(x0, x1)))), min(self.w - 1, int(round(max(x0, x1))))
        ya, yb = max(0, int(round(min(y0, y1)))), min(self.h - 1, int(round(max(y0, y1))))
        row = bytes(col) * max(0, xb - xa + 1)
        for y in range(ya, yb + 1):
            i = (y * self.w + xa) * 3
            self.buf[i:i + len(row)] = row
    def draw_rect(self, x0, y0, w, h, fill, stroke, sw):
        self.fill_rect(x0, y0, x0 + w, y0 + h, fill)
        if stroke:
            self.draw_line(x0, y0, x0 + w, y0, stroke, sw)
            self.draw_line(x0 + w, y0, x0 + w, y0 + h, stroke, sw)
            self.draw_line(x0 + w, y0 + h, x0, y0 + h, stroke, sw)
            self.draw_line(x0, y0 + h, x0, y0, stroke, sw)
    def draw_circle(self, cx, cy, r, fill, stroke, sw):
        if r <= 0: return
        ir = int(math.ceil(r)) + 2
        for y in range(int(cy) - ir, int(cy) + ir + 1):
            for x in range(int(cx) - ir, int(cx) + ir + 1):
                d2 = (x - cx)**2 + (y - cy)**2
                if fill and d2 <= r*r: self.set_px(x, y, fill)
                elif stroke and abs(math.sqrt(d2) - r) <= max(0.6, sw/2.0): self.set_px(x, y, stroke)
    def draw_text(self, x, y, text, col, fs, anchor='start'):
        if not text or col is None: return
        if 'E:/boardwise/src' not in sys.path: sys.path.insert(0, 'E:/boardwise/src')
        from boardwise.core import textmetrics
        em_px = max(4.0, fs / 0.9)
        advs = []
        for ch in text:
            em = textmetrics.TEXT_ADVANCE_EM.get(ch, 1.1 if ord(ch) > 127 else 0.9)
            advs.append(em * em_px)
        total_w = sum(advs)
        sx = x - (total_w / 2.0 if anchor == 'middle' else (total_w if anchor == 'end' else 0.0))
        top = y - fs * 0.85
        cursor = sx
        for ch, aw in zip(text, advs):
            g = FONT_5X7.get(ch, FONT_5X7.get(ch.upper(), FONT_5X7['?']))
            gw = max(1.0, aw * 0.85)
            gx_step = gw / 5.0
            gy_step = fs / 7.0
            for ry in range(7):
                for rx in range(5):
                    if g[ry][rx] == '1':
                        px0 = cursor + rx * gx_step; py0 = top + ry * gy_step
                        for ox in range(max(1, int(math.ceil(gx_step)))):
                            for oy in range(max(1, int(math.ceil(gy_step)))):
                                self.set_px(px0 + ox, py0 + oy, col)
            cursor += aw
    def save_png(self, path):
        raw = bytearray()
        stride = self.w * 3
        for y in range(self.h):
            raw.append(0)
            raw.extend(self.buf[y*stride:(y+1)*stride])
        def chunk(tag, data):
            return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
        out = bytearray(b'\x89PNG\r\n\x1a\n')
        out.extend(chunk(b'IHDR', struct.pack('>IIBBBBB', self.w, self.h, 8, 2, 0, 0, 0)))
        out.extend(chunk(b'IDAT', zlib.compress(bytes(raw), 6)))
        out.extend(chunk(b'IEND', b''))
        Path(path).write_bytes(bytes(out))

def parse_path_pts(d):
    # tokenize commands and floats; supports M, L, H, V, Z (upper/lower)
    tokens = re.findall(r'[MmLlHhVvZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?', d or '')
    pts, sub_start = [], None
    cx, cy = 0.0, 0.0
    i = 0; cmd = None
    while i < len(tokens):
        tok = tokens[i]
        if tok.isalpha():
            cmd = tok; i += 1
            if cmd in ('Z', 'z'):
                if sub_start is not None: pts.append(sub_start)
                cx, cy = (sub_start if sub_start else (cx, cy))
            continue
        if cmd in ('M', 'm'):
            x, y = float(tokens[i]), float(tokens[i+1]); i += 2
            if cmd == 'm': x, y = cx + x, cy + y
            cx, cy = x, y; sub_start = (cx, cy); pts.append((cx, cy))
            cmd = 'L' if cmd == 'M' else 'l'
        elif cmd in ('L', 'l'):
            x, y = float(tokens[i]), float(tokens[i+1]); i += 2
            if cmd == 'l': x, y = cx + x, cy + y
            cx, cy = x, y; pts.append((cx, cy))
        elif cmd in ('H', 'h'):
            x = float(tokens[i]); i += 1
            if cmd == 'h': x = cx + x
            cx = x; pts.append((cx, cy))
        elif cmd in ('V', 'v'):
            y = float(tokens[i]); i += 1
            if cmd == 'v': y = cy + y
            cy = y; pts.append((cx, cy))
        else:
            # unknown command argument: skip one token to avoid infinite loop
            i += 1
    return pts

def render_svg_to_png(svg_path, png_path, scale=1.5):
    root = ET.parse(svg_path).getroot()
    vb = (root.get('viewBox') or '').split()
    if len(vb) == 4:
        vx, vy, vw, vh = [float(x) for x in vb]
    else:
        vx, vy = 0.0, 0.0
        vw, vh = float(root.get('width', 1170)), float(root.get('height', 975))
    W, H = int(round(vw * scale)), int(round(vh * scale))
    cv = Canvas(W, H)
    unknown_path_cmds = set()
    def tx(x): return (x - vx) * scale
    def ty(y): return (y - vy) * scale
    for el in root.iter():
        tag = el.tag.split('}')[-1]
        a = el.attrib
        try:
            if tag == 'rect':
                x, y = float(a.get('x', 0)), float(a.get('y', 0))
                w, h = float(a.get('width', 0)), float(a.get('height', 0))
                fill = parse_color(a.get('fill'), (255,255,255) if 'fill' not in a else None)
                stroke = parse_color(a.get('stroke'))
                sw = float(a.get('stroke-width', 1)) * scale
                cv.draw_rect(tx(x), ty(y), w*scale, h*scale, fill, stroke, sw)
            elif tag == 'line':
                col = parse_color(a.get('stroke'), (0,0,0))
                sw = float(a.get('stroke-width', 1)) * scale
                cv.draw_line(tx(float(a.get('x1', 0))), ty(float(a.get('y1', 0))), tx(float(a.get('x2', 0))), ty(float(a.get('y2', 0))), col, sw)
            elif tag == 'polyline' or tag == 'polygon':
                nums = [float(v) for v in re.findall(r'[-+]?(?:\d+\.?\d*|\.\d+)', a.get('points', ''))]
                pts = [(tx(nums[i]), ty(nums[i+1])) for i in range(0, len(nums)-1, 2)]
                if tag == 'polygon' and len(pts) > 1:
                    fill = parse_color(a.get('fill'))
                    if fill:
                        for i in range(len(pts)):
                            j = (i + 1) % len(pts)
                            cv.draw_line(pts[i][0], pts[i][1], pts[j][0], pts[j][1], fill, max(2.0, float(a.get('stroke-width',1))*scale*3))
                col = parse_color(a.get('stroke'), (0,0,0))
                sw = float(a.get('stroke-width', 1)) * scale
                for i in range(len(pts) - 1):
                    cv.draw_line(pts[i][0], pts[i][1], pts[i+1][0], pts[i+1][1], col, sw)
            elif tag == 'circle':
                cx, cy, r = float(a.get('cx', 0)), float(a.get('cy', 0)), float(a.get('r', 0))
                fill = parse_color(a.get('fill'), (0,0,0) if 'fill' not in a else None)
                stroke = parse_color(a.get('stroke'))
                cv.draw_circle(tx(cx), ty(cy), r*scale, fill, stroke, float(a.get('stroke-width', 1))*scale)
            elif tag == 'path':
                d = a.get('d', '')
                for m in re.finditer(r'([A-Za-z])', d):
                    ch = m.group(1)
                    if ch not in 'MmLlHhVvZz': unknown_path_cmds.add(ch)
                col = parse_color(a.get('stroke'), (0,0,0) if a.get('fill') == 'none' else None)
                fillc = parse_color(a.get('fill')) if a.get('fill') != 'none' else None
                sw = float(a.get('stroke-width', 1)) * scale
                # split subpaths at M/m
                subs = re.split(r'(?=[Mm])', d)
                for sub in subs:
                    if not sub.strip(): continue
                    for c in re.findall(r'[A-Za-z]', sub):
                        if c not in 'MmLlHhVvZz':
                            # fallback: only draw M->L points for unusual commands
                            pass
                    pts = [(tx(x), ty(y)) for x, y in parse_path_pts(sub)]
                    if len(pts) >= 2:
                        for i in range(len(pts) - 1):
                            cv.draw_line(pts[i][0], pts[i][1], pts[i+1][0], pts[i+1][1], col, sw)
            elif tag == 'text':
                fs = float(a.get('font-size', 10)) * scale * 0.9
                col = parse_color(a.get('fill'), (40,40,40))
                anchor = a.get('text-anchor', 'start')
                txt = ''.join(el.itertext()).strip()
                cv.draw_text(tx(float(a.get('x', 0))), ty(float(a.get('y', 0))), txt, col, fs, anchor)
        except Exception:
            continue
    cv.save_png(png_path)
    return {'png': str(png_path), 'width': W, 'height': H, 'unhandledPathCmdLetters': sorted(unknown_path_cmds)}

if __name__ == '__main__':
    import json
    root = Path('E:/boardwise')
    renders = root / 'docs/verification/ref-calib-1226/renders'
    out = {}
    for case in ('ldo', 'mcu', 'opto_common', 'opto_iso', 'flyback'):
        svg = root / '.tmp_ref_calib/bw_compile' / case / 'cand1.svg'
        png = renders / f'bw_aux_{case}__cand1_offline_preview.png'
        out[case] = render_svg_to_png(svg, png, scale=1.5)
        print(case, json.dumps(out[case]))

