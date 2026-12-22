"""Offline SVG preview of a compiled plan (053 stage B: "岳不开编辑器即可看布局质量").

One function for the whole job — :func:`render_svg` — plus a writer that puts it
where a reviewer can open it. Pure standard library (string building, XML and
``html.escape``): the point of the preview is that a compiled drawing can be
*looked at* without a browser engine, a plotting library or the editor, and a new
dependency would be the one thing this path cannot carry.

What the picture shows, and why each element is there:

* the **page and the keep-outs**, the same boxes the readability checker tests
  against, so "it fits" is visible rather than asserted. When no page is stated
  the frame is the drawing's own extent — parts, texts, labels, wires,
  junctions, keep-outs and module frames together — because a keep-out that fell
  outside the picture would hide exactly the collision it exists to show. A plan
  with no geometry at all still gets a margin square: a zero-width document is a
  blank one — and, having nothing else to frame, it is widened to hold its own
  caption, because a caption clipped at the viewport edge is the same blank
  document one step later (572-F-1);
* every **part** as its symbol's body box, with its pins and the reference/value
  text at the boxes the *compiler* computed — the font-metric boxes, drawn dashed,
  because a reviewer who sees only glyphs cannot tell whether a text was measured
  or estimated;
* every **wire**, **junction**, **label** and **flag**, with a label's anchor dot
  separate from its text (they are different facts in `LayoutPlan`). A label's
  text is drawn in the row its carrier's longest run prints it in
  (`_label_carrier_row`), and in its static box only when no row exists — which
  is a diagnostic, not a claim that a name is printed there. A flag's box
  is the one `drawcompiler` reserves — the glyph hanging away from the pin
  (`core.symbolprofile.flag_glyph_box`, 060) — so the two cannot disagree about
  which side of the anchor the flag occupies, which is how 054-059's upside-down
  flags stayed invisible;
* a caption with the plan's geometry digest, the compiler's notes and the raw soft
  metrics — never a score (052 sec.6), just the numbers the ranking used.

The transform is a pure map from canvas to SVG pixels: SVG's y grows down and the
canvas' grows up (010c measured), so ``Y = top - y``. Diagnostic text uses that
map directly. Optional native symbol art is already captured in SVG coordinates
at its stated pose; only its outer origin and positive scale are transformed.

``scale`` magnifies the **drawing**: geometry, and with it every visual attribute
a reader measures the drawing by — font sizes, stroke widths, dash pitch and dot
radii. Shrinking only the coordinates left the glyphs at their 1:1 size inside
boxes twice as tall, which is precisely the font-to-box relationship the preview
exists to show. The caption strip stays in output pixels, so it reads at any
magnification, and captured native art keeps its own captured size (only its
origin and the one outer ``scale`` move it).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from html import escape
import math
from pathlib import Path
import re
from types import SimpleNamespace
from typing import TYPE_CHECKING, Callable, Mapping, Sequence
from xml.etree import ElementTree as ET

from boardwise.core.geometry import transform_point
from boardwise.core.layoutplan import TEXT_MODE_NATIVE, LayoutLabel, LayoutPlan
from boardwise.core.symbolprofile import (
    Box,
    FLAG_GLYPH_KIND_GND,
    SymbolPose,
    SymbolProfile,
    flag_glyph_box,
    flag_glyph_kind,
)
from boardwise.core.textmetrics import (
    RENDER_TEXT_FAMILY,
    RENDER_TEXT_PX,
    WireNameRow,
    advance,
    flag_name_box,
    pin_rows,
    wire_name_row,
)
from boardwise.parsers.elibz import SymbolJson
from boardwise.parsers.epru_stream import iter_epru_records, load_epru_text, resolve_records
from boardwise.parsers.schematic import (
    PlacedPart,
    PlacedFlag,
    SourceGlyph,
    SymbolDetail,
    SymbolGraphic,
    WireRun,
    build_schematic_model,
    collect_page_layout,
    collect_placed_attributes,
    collect_symbol_details,
    collect_symbol_graphics,
)

if TYPE_CHECKING:
    from boardwise.core.changeplan import PlanDrawWire

__all__ = [
    "LABEL_ROW_FONT_SIZE",
    "NATIVE_TEXT_FONT_SIZE",
    "PREVIEW_FONT_SIZE",
    "PREVIEW_KIND",
    "PREVIEW_MARGIN",
    "NativeSymbolArt",
    "render_svg",
    "render_symbol_svg",
    "render_schematic_svg",
    "write_preview",
]

#: Identifies the artefact, so a file on disk says what it is.
PREVIEW_KIND = "boardwise-plan-preview/1"

#: Canvas units of blank space around the drawing when no page is stated.
PREVIEW_MARGIN = 40.0

#: The caption's font size in SVG units (the drawing itself is 1:1).
PREVIEW_FONT_SIZE = 11.0

#: The host font size of a **native** placed text (:class:`LayoutText`), a flag's
#: net name, and a label's static box when no row is printed: the V4 native-text
#: measurement, ``font-size:7.006200555911909px`` (y173 export), stated to the
#: three decimals the renderer prints. This is a **different host text class** from
#: the render's canvas text (:data:`boardwise.core.textmetrics.RENDER_TEXT_PX`,
#: 7.148342…) and stays its own number: one class's measurement must not be
#: written into the other's box.
NATIVE_TEXT_FONT_SIZE = 7.006

#: The size a **printed label row** is painted at: the em its own dashed box was
#: measured with (:data:`boardwise.core.textmetrics.RENDER_TEXT_PX`). A row and the
#: box drawn around it are one fact, so they use one number — the host's
#: ``wire_name_row`` lays the row out with that em (565d S6-H1).
LABEL_ROW_FONT_SIZE = RENDER_TEXT_PX

#: The caption's own left margin, in output pixels. The strip is painted in
#: output pixels (not canvas units), so this and :data:`PREVIEW_FONT_SIZE` are
#: what its width is made of at every ``scale``.
CAPTION_LEFT = 8.0

#: The caption strip's own metrics, in canvas units: the first line's baseline
#: below the drawing, the line pitch, and the room a line needs under its own
#: baseline (descenders plus a little air).
CAPTION_TOP = 16.0
CAPTION_LINE_HEIGHT = 15.0
CAPTION_DESCENT = 14.0

#: What the strip reserved before it was derived from the line count: exactly the
#: five lines a plan with **at most one note** produces (four fixed lines plus up
#: to four notes). Those previews keep the height they had, byte for byte; from
#: the sixth line on the canvas grows, because a hardcoded strip clipped the tail
#: of the plan's own provenance footer (100 #16).
CAPTION_MIN_HEIGHT = CAPTION_TOP + 4 * CAPTION_LINE_HEIGHT + CAPTION_DESCENT

_COLOURS = {
    "background": "#ffffff",
    "page": "#f7f7f4",
    "grid": "#eeeeea",
    "border": "#cccccc",
    "body": "#e8e8e8",
    "bodyEdge": "#333333",
    "pin": "#888888",
    "wire": "#0b6b3a",
    "junction": "#0b6b3a",
    "label": "#1d4ed8",
    "flag": "#b45309",
    "text": "#444444",
    "textBox": "#e0a800",
    "keepout": "#cc3333",
    "frame": "#7c3aed",
    "caption": "#222222",
}


@dataclass(frozen=True)
class NativeSymbolArt:
    """Self-contained symbol SVG, already captured at this exact pose.

    ``svg`` uses local SVG coordinates (x right, y down). It contains body,
    pin lines and pin text only; reference/value rows remain in the plan.
    ``source`` identifies the measured extraction or an explicitly proved pose
    equivalence. The renderer does not load paths or infer other poses.
    """

    symbol_ref: str
    rotation: float
    mirror: bool
    svg: str
    source: str


#: The tolerance :func:`boardwise.core.layoutplan.label_wire_indices` uses to say
#: "this label's anchor lies on this run". The preview reads that fact the same
#: way, so the wire it prints a name on is the wire the readability gate measures.
_CARRIER_TOL = 1e-6

#: Code points XML 1.0 cannot carry at all: the C0 range minus tab, newline and
#: carriage return, which are legal. ``html.escape`` handles the markup characters
#: (``& < > " '``) but cannot help here — a C0 byte makes the document stop being
#: XML however it is written, and ``write_preview`` used to write such a file and
#: return its path (565d S6-H2).
_XML_FORBIDDEN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _text_safe(value: object) -> str:
    """``value`` as text with the C0 characters XML 1.0 forbids removed.

    Removed, not replaced: the preview has no glyph to stand in for them, and an
    unopenable file is worse than a name missing one invisible byte. ``\\t``,
    ``\\n`` and ``\\r`` are legal and kept.
    """
    return _XML_FORBIDDEN.sub("", "" if value is None else str(value))


def _text(value: object) -> str:
    """One drawn value: XML-representable first, then escaped."""
    return escape(_text_safe(value))


_Point = tuple[float, float]


def _finite(value: object) -> float:
    if type(value) in (int, float):
        try:
            if math.isfinite(value):
                return float(value)
        except OverflowError:
            pass
    raise ValueError("invalid drawing coordinate or dimension")


def _arc_geometry(a: _Point, b: _Point, c: _Point) -> tuple[_Point, float, int, int]:
    """Circle through start, refer and end in the final SVG coordinate frame."""
    ux, uy = b[0] - a[0], b[1] - a[1]
    vx, vy = c[0] - a[0], c[1] - a[1]
    det = ux * vy - uy * vx
    if not det:
        raise ValueError("arc requires three distinct non-collinear points")
    u2, v2 = ux * ux + uy * uy, vx * vx + vy * vy
    dx = (u2 * vy - v2 * uy) / (2 * det)
    dy = (v2 * ux - u2 * vx) / (2 * det)
    radius = _finite(math.hypot(dx, dy))
    # An acute angle at b intercepts the minor arc *opposite* b. Travel via b
    # on the major arc instead. Reflection changes winding, never arc length.
    large = int(ux * (ux - vx) + uy * (uy - vy) > 0)
    return (a[0] + dx, a[1] + dy), radius, large, int(det > 0)


def _graphic_svg(
    graphic: SymbolGraphic, project: Callable[[_Point], _Point],
    bounds: list[_Point] | None = None,
) -> str:
    """Project a parsed primitive isometrically. No host SVG or inferred glyphs."""
    kind = graphic.kind
    points = [project((_finite(x), _finite(y))) for x, y in graphic.points]
    for x, y in points:
        _finite(x)
        _finite(y)
    if bounds is not None:
        bounds.extend(points)
    if kind == 'arc' and len(points) == 3:
        (x, y), refer, (ex, ey) = points
        (cx, cy), radius, large, sweep = _arc_geometry((x, y), refer, (ex, ey))
        if bounds is not None:
            # Include only extrema on this branch, even for a very shallow arc.
            start = math.atan2(y-cy, x-cx)
            sign = 1 if sweep else -1
            span = (sign * (math.atan2(ey-cy, ex-cx) - start)) % math.tau
            for i, (dx, dy) in enumerate(_AXES):
                if (sign * (i * math.pi/2 - start)) % math.tau <= span:
                    bounds.append((cx + radius*dx, cy + radius*dy))
        return (f'<path d="M {x:.12g} {y:.12g} A {radius:.12g} {radius:.12g} '
                f'0 {large} {sweep} {ex:.12g} {ey:.12g}"/>')
    if kind == 'circle' and len(points) == 1:
        x, y = points[0]
        radius = _finite(graphic.radius)
        if radius > 0:
            if bounds is not None:
                bounds.extend(((x-radius, y-radius), (x+radius, y+radius)))
            return f'<circle cx="{x:.12g}" cy="{y:.12g}" r="{radius:.12g}"/>'
    if kind == 'rect' and len(points) == 2:
        (x, y), (ex, ey) = points
        return (f'<rect x="{min(x, ex):.12g}" y="{min(y, ey):.12g}" '
                f'width="{abs(x-ex):.12g}" height="{abs(y-ey):.12g}"/>')
    if kind == 'poly' and (graphic.closed is None or type(graphic.closed) is bool):
        if len(points) >= (3 if graphic.closed else 2):
            tag = 'polygon' if graphic.closed else 'polyline'
            pairs = ' '.join(f'{x:.12g},{y:.12g}' for x, y in points)
            return f'<{tag} points="{pairs}"/>'
    raise ValueError(f"unsupported or malformed {kind} graphic {graphic.record!r}")


_AXES = ((1, 0), (0, 1), (-1, 0), (0, -1))


def _quarter_turn(value: object) -> int:
    angle = _finite(value)
    if angle % 90:
        raise ValueError("source preview requires a cardinal rotation")
    return int(angle % 360) // 90


def _source_text(
    value: object, anchor: _Point, *, align: str, turns: int, mirror: bool,
    font_size: object, bounds: list[_Point], role: str,
) -> str:
    """Place source text by its stated anchor. Keep glyphs upright under reflection."""
    x, y = anchor
    horizontal, _, vertical = str(align).partition("_")
    sides = ("LEFT", "CENTER", "RIGHT")
    rows = ("TOP", "MIDDLE", "BOTTOM")
    if horizontal not in sides or vertical not in rows:
        raise ValueError(f"unknown source text alignment {align!r}")
    col, row = sides.index(horizontal), rows.index(vertical)
    # The text direction can be reversed on one axis or both. Preserve the
    # occupied side of the anchor while making the baseline read right or up.
    vertical_text = turns % 2
    if (turns % 4 >= 2) ^ (mirror and not vertical_text):
        col = 2 - col
    if (turns % 4 >= 2) ^ (mirror and bool(vertical_text)):
        row = 2 - row
    # At 2 px/unit the reference has a 24 px title em at size 12 and a
    # 13 px pin em at size 9.72. The two types of rows use different units.
    pin = role in ('name', 'number')
    size = 7 if font_size is None else _finite(font_size)
    if pin:
        size *= 2 / 3
    color = '#282828' if pin else '#1e1e1e'
    if role == 'net':
        color = '#1f55ad'
    if size <= 0:
        raise ValueError("invalid source font size")
    width = advance(_text_safe(value), font_px=size)
    for dx in (-col*width/2, (2-col)*width/2):
        for dy in (-row*size/2, (2-row)*size/2):
            bounds.append((x+dy, y-dx) if vertical_text else (x+dx, y+dy))
    placement = f'translate({x:.12g} {y:.12g})' + (' rotate(-90)' if vertical_text else '')
    side = ("start", "middle", "end")[col]
    baseline = (0.85-row/2)*size
    if role == 'title' and row == 2:
        baseline = 0
    elif pin and row == 2:
        baseline = -size * (0.5 if role == 'name' else 0.4)
    return (f'<text transform="{placement}" y="{baseline:.12g}" data-role="{role}" '
            f'text-anchor="{side}" font-family="Arial" '
            f'font-size="{size:.12g}" fill="{color}" stroke="none">{_text(value)}</text>')


def _symbol_fragment(
    detail: SymbolDetail, graphics: Sequence[SymbolGraphic], *, origin: _Point,
    rotation: float, mirror: bool, bounds: list[_Point],
) -> str:
    """Place one document at a canvas origin. Project to SVG exactly once."""
    turns = _quarter_turn(rotation)
    if type(mirror) is not bool:
        raise ValueError("mirror must be boolean")
    if not graphics or any(g.symbol != detail.uuid or g.document != graphics[0].document
                           for g in graphics):
        raise ValueError("expected graphics from one matching symbol document")
    ox, oy = map(_finite, origin)

    def project(point: _Point) -> _Point:
        x, y = transform_point(_finite(point[0]), _finite(point[1]), rotation=turns*90,
                               mirror=mirror, ox=ox, oy=oy)
        return _finite(x), -_finite(y)

    lines = [f'<g data-symbol="{_text(detail.uuid)}" fill="none" stroke="#8c1414" '
             'stroke-width="1" stroke-linecap="round" stroke-linejoin="round">']
    lines.extend(_graphic_svg(g, project, bounds) for g in graphics)
    for number, tip in detail.offsets.items():
        dx, dy = _AXES[_quarter_turn(detail.pin_rotations.get(number))]
        length = _finite(detail.pin_lengths.get(number))
        if length < 0:
            raise ValueError(f"negative length for pin {number}")
        x, y = project(tip)
        ex, ey = project((tip[0] + dx*length, tip[1] + dy*length))
        bounds.extend(((x, y), (ex, ey)))
        lines.append(f'<line data-pin="{_text(number)}" x1="{x:.12g}" y1="{y:.12g}" '
                     f'x2="{ex:.12g}" y2="{ey:.12g}" stroke="#282828"/>')
    for halves in detail.pin_texts.values():
        for role in ('name', 'number'):
            row = halves.get(role, {})
            if row.get('valueVisible') is not True or row.get('value') in (None, ''):
                continue
            lines.append(_source_text(
                row['value'], project((row.get('x'), row.get('y'))),
                align=row.get('align'), turns=turns + _quarter_turn(row.get('rotation')),
                mirror=mirror, font_size=row.get('fontSize'), bounds=bounds, role=role,
            ))
    return '\n'.join([*lines, '</g>'])


def render_symbol_svg(symbol: SymbolJson, *, rotation: float = 0, mirror: bool = False) -> str:
    """Preview one single-unit library symbol offline, with source pins and text.

    Diagnostic colours, stroke widths and fonts are local to this SVG. The
    output carries no native-art evidence and never enters plan verification.
    """
    symbol.symbol_profile()  # refuse combined multi-unit geometry
    if symbol.detail.uuid != symbol.symbol_uuid:
        raise ValueError("symbol identity mismatch")
    bounds: list[_Point] = []
    content = _symbol_fragment(symbol.detail, symbol.graphics, origin=(0, 0), rotation=rotation,
                               mirror=mirror, bounds=bounds)
    xs, ys = zip(*bounds)
    x, y = min(xs) - 6, min(ys) - 6
    w, h = _finite(max(xs)-x+6), _finite(max(ys)-y+6)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{2*w:.12g}" height="{2*h:.12g}" '
            f'viewBox="{x:.12g} {y:.12g} {w:.12g} {h:.12g}" data-kind="boardwise-symbol-preview/1">'
            f'<title>{_text(symbol.title)}</title>\n{content}\n</svg>\n')


def _source_sheet_size(attrs: Mapping[str, str]) -> _Point:
    try:
        w, h = (_finite(float(attrs[key])) for key in ('Width', 'Height'))
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('source sheet requires declared Width and Height') from exc
    if w <= 0 or h <= 0:
        raise ValueError('source sheet dimensions must be positive')
    return w, h


def _source_wires(wires: Sequence[WireRun]) -> list[str]:
    """Only explicit segment vertices contribute to junctions. Never join crossings."""
    degree: Counter[_Point] = Counter()
    lines = ['<g stroke="#006e00" stroke-width="1" fill="none" stroke-linejoin="round">']
    for wire in wires:
        points = [(_finite(x), -_finite(y)) for x, y in wire.points]
        for a, b in zip(points, points[1:]):
            if a != b:
                degree.update((a, b))
        pairs = ' '.join(f'{x:.12g},{y:.12g}' for x, y in points)
        lines.append(f'<polyline data-wire="{_text(wire.group)}" points="{pairs}"/>')
    for (x, y), count in degree.items():
        if count >= 3:
            lines.append(f'<circle data-junction="{count}" cx="{x:.12g}" cy="{y:.12g}" '
                         'r="1.6" fill="#006e00"/>')
    return [*lines, '</g>']


def _source_page_records(text: str, placements: Sequence[PlacedPart | PlacedFlag | SourceGlyph],
                         frame_id: str):
    # The public geometry collectors omit page annotations and unit counts.
    documents, units = Counter(), Counter()
    doc_type = uuid = None
    annotations = []
    visible_nets = []
    frames, placed = set(), set()
    for record in resolve_records(iter_epru_records(text)):
        body = record.body or {}
        if record.type == 'DOCHEAD':
            doc_type, uuid = body.get('docType'), body.get('uuid')
            if doc_type == 'SYMBOL':
                documents[uuid] += 1
        elif doc_type == 'SYMBOL' and record.type == 'PART':
            units[uuid] += 1
        elif doc_type == 'SCH_PAGE':
            if record.type in ('RECT', 'TEXT'):
                annotations.append((record.type, body))
            elif record.type == 'ATTR' and body.get('key') == 'NET':
                # NetLabelAnchor retains coordinates even on explicitly hidden
                # rows. Preserve one visibility bit per anchored row in order.
                if (body.get('x') is not None and body.get('y') is not None
                        and str(body.get('value') or '').strip()):
                    visible_nets.append(body.get('valueVisible') is not False)
            elif record.type == 'COMPONENT':
                # Attached frame declarations can belong to a component with
                # zIndex. It is the frame already drawn from Width/Height.
                is_frame = body.get('zIndex') is None or (frame_id and record.id == frame_id)
                (frames if is_frame else placed).add(record.id)
    if len(placed) != len(placements) or len(frames) > 1:
        raise ValueError('unresolved source placement or ambiguous sheet frame')
    for item in placements:
        key = item.symbol_uuid
        if not key or documents[key] != 1 or units[key] > 1:
            raise ValueError(f'missing, ambiguous or multi-unit symbol {key!r}')
    return annotations, frames, visible_nets


def _source_attributes(source: Path, frames: set, bounds: list[_Point]) -> list[str]:
    attributes = [a for a in collect_placed_attributes(source) if a.parent not in frames]
    owners = {a.parent: a.value for a in attributes if a.key == 'Designator'}
    model = build_schematic_model(source)
    lines = []
    for attr in attributes:
        if attr.value_visible is not True or attr.key not in ('Name', 'Designator', 'Global Net Name'):
            continue
        value = attr.value
        if attr.key == 'Name' and not str(value or '').strip():
            component = model.components.get(owners.get(attr.parent))
            if component is not None:
                value = component.props.get('device_name')
        if value is None or not str(value).strip():
            continue
        lines.append(_source_text(
            value, (_finite(attr.x), -_finite(attr.y)), align=attr.align or 'LEFT_BOTTOM',
            turns=_quarter_turn(attr.rotation or 0), mirror=False, font_size=attr.font_size,
            bounds=bounds, role='attribute',
        ))
    return lines


def render_schematic_svg(path: str | Path) -> str:
    """Replay one standalone .esch2 page in its declared frame for offline inspection.

    Shows single-unit symbols, pins, wires, labels, identifiers and values,
    page rectangles and text. Excludes title tables and editor paint styles.
    Never routes or verifies the circuit and never calls the host.
    """
    source = Path(path)
    text, meta = load_epru_text(source)
    if not meta.get('standalone'):
        raise ValueError('expected one standalone .esch2 page')
    layout = collect_page_layout(source)
    attrs = layout.sheet_attrs
    if len(layout.sheets) == 1:
        sheet = next(iter(layout.sheets.values()))
        if sheet.status == 'invalid':
            # Invalid declarations are withheld from sheet_attrs. Reuse the
            # dimension validator to report the original numeric error.
            attrs = {**sheet.loose, **sheet.attached}
    w, h = _source_sheet_size(attrs)
    ox, oy = map(_finite, layout.sheet_origin)
    # A verified zero segment has no ink or junction degree. Preserve its
    # exact location and diagnostic in the SVG, including mixed groups.
    zero_descriptions = []
    unresolved = Counter(layout.notes)
    for trace in layout.wire_evidence:
        if not trace.zero_points:
            continue
        points = ' '.join(f'{_finite(x):.12g},{-_finite(y):.12g}' for x, y in trace.zero_points)
        zero_descriptions.append(f'<desc data-zero-group="{_text(trace.group)}" data-points="{points}">'
                                 f'{_text(trace.diagnostic)}</desc>')
        if trace.state == 'zero-only' and len(trace.segments) == len(trace.zero_points):
            unresolved[trace.diagnostic] -= 1
    if any(v > 0 for v in unresolved.values()):
        raise ValueError('incomplete wire runs: ' + ', '.join(unresolved.elements()))
    placements = [*layout.parts, *layout.flags, *layout.source_glyphs]
    frame_id = next(iter(layout.sheets.values())).frame_id if layout.sheets else ''
    annotations, frames, visible_nets = _source_page_records(text, placements, frame_id)
    if len({p.designator for p in layout.parts}) != len(layout.parts):
        raise ValueError('ambiguous component designator')
    details = collect_symbol_details(source)
    graphics: dict[str, list[SymbolGraphic]] = defaultdict(list)
    for graphic in collect_symbol_graphics(source):
        graphics[graphic.symbol].append(graphic)
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" data-kind="boardwise-source-preview/1" '
        f'width="{2*(w+20):.12g}" height="{2*(h+20):.12g}" '
        f'viewBox="{ox-10:.12g} {-oy-h-10:.12g} {w+20:.12g} {h+20:.12g}">',
        f'<title>{_text(source.name)}</title>',
        f'<rect x="{ox:.12g}" y="{-oy-h:.12g}" width="{w:.12g}" height="{h:.12g}" '
        'fill="white" stroke="#404040" stroke-width="0.6"/>',
    ]
    bounds: list[_Point] = []
    for kind, body in annotations:
        if kind == 'RECT':
            if _quarter_turn(body.get('rotation') or 0):
                raise ValueError('rotated page rectangle is unsupported')
            x, y, ex, ey = (_finite(body.get('dot'+key)) for key in ('X1', 'Y1', 'X2', 'Y2'))
            lines.append(f'<rect data-page="rect" x="{min(x,ex):.12g}" y="{min(y,ey):.12g}" '
                         f'width="{abs(ex-x):.12g}" height="{abs(ey-y):.12g}" '
                         'stroke="#969696" stroke-width="1" fill="none"/>')
        elif body.get('value'):
            lines.append(_source_text(
                body['value'], (_finite(body.get('x')), _finite(body.get('y'))),
                align=body.get('align') or 'LEFT_BOTTOM', turns=_quarter_turn(body.get('rotation') or 0),
                mirror=False, font_size=body.get('fontSize'), bounds=bounds, role='title',
            ))
    lines.extend(zero_descriptions)
    lines.extend(_source_wires(layout.wires))
    for item in placements:
        key = item.symbol_uuid
        if key not in details:
            raise ValueError(f'missing symbol detail {key!r}')
        if isinstance(item, SourceGlyph):
            owner = item.record_id
        else:
            owner = item.designator if isinstance(item, PlacedPart) else item.net
        lines.append(f'<g data-owner="{_text(owner)}">')
        lines.append(_symbol_fragment(details[key], graphics[key], origin=(item.x, item.y),
                                      rotation=item.rotation, mirror=item.mirror, bounds=bounds))
        lines.append('</g>')
    lines.extend(_source_attributes(source, frames, bounds))
    for label, visible in zip(layout.labels, visible_nets, strict=True):
        if not visible:
            continue
        lines.append(_source_text(
            label.net, (_finite(label.x), -_finite(label.y)), align='CENTER_BOTTOM',
            turns=_quarter_turn(label.rotation), mirror=False, font_size=None, bounds=bounds,
            role='net',
        ))
    if load_epru_text(source)[0] != text:
        raise ValueError('source changed during preview')
    return '\n'.join([*lines, '</svg>', ''])


def _anchor_on_run(
    start: tuple[float, float],
    stop: tuple[float, float],
    point: tuple[float, float],
) -> bool:
    """Is ``point`` on the orthogonal run ``start``-``stop`` (ends included)?

    ``label_wire_indices``' own test, in behaviour: a carrier is a horizontal or a
    vertical wire and the anchor lies on the closed span. A diagonal run carries no
    name on this host and is not a carrier here either.
    """
    if abs(start[0] - stop[0]) < 1e-9:  # vertical
        return abs(point[0] - start[0]) < _CARRIER_TOL and (
            min(start[1], stop[1]) - _CARRIER_TOL
            <= point[1]
            <= max(start[1], stop[1]) + _CARRIER_TOL
        )
    if abs(start[1] - stop[1]) < 1e-9:  # horizontal
        return abs(point[1] - start[1]) < _CARRIER_TOL and (
            min(start[0], stop[0]) - _CARRIER_TOL
            <= point[0]
            <= max(start[0], stop[0]) + _CARRIER_TOL
        )
    return False


def _tip_contact(plan: LayoutPlan, tip: tuple[float, float]) -> str:
    """Describe visible wire contact only. A ring makes no NC or net claim."""
    if any(math.dist(tip, (s.x, s.y)) < _CARRIER_TOL
           for group in (plan.power_symbols, plan.labels) for s in group):
        return "anchor"
    contact = "clear"
    for segment in plan.segments:
        for a, b in zip(segment.points, segment.points[1:]):
            if not _anchor_on_run(a, b, tip):
                continue
            # Never add a junction dot at a crossing, shared vertex or bend.
            if contact != "clear" or math.dist(a, b) < _CARRIER_TOL:
                return "multiple"
            at_end = min(math.dist(tip, a), math.dist(tip, b)) < _CARRIER_TOL
            contact = "end" if at_end else "inline"
    return contact


_DeliveryCarrier = tuple[str, tuple[tuple[float, float], ...]]


def _delivery_sequence(delivery_wires: object) -> tuple[object, ...]:
    """Validate the caller's container of real delivery wires without changing it."""
    if isinstance(delivery_wires, (str, bytes, bytearray, Mapping)):
        raise ValueError(
            "delivery_wires must be a sequence of PlanDrawWire, "
            f"got {type(delivery_wires).__name__}"
        )
    try:
        return tuple(delivery_wires)  # type: ignore[arg-type]
    except TypeError as exc:
        raise ValueError(
            "delivery_wires must be a sequence of PlanDrawWire, "
            f"got {type(delivery_wires).__name__}"
        ) from exc


def _delivery_carriers(
    layout_plan: LayoutPlan, delivery_wires: object = ()
) -> list[_DeliveryCarrier]:
    """Validated delivery wires that are not already LayoutPlan segments.

    Only the supplied ``PlanDrawWire`` payload is consumed (its ``net`` and
    ``points``): the preview never derives a stub of its own.  A wire equal to
    a plan segment, or to an earlier delivery wire, by ``net`` + ``points`` is
    projected once; the original plan and the caller's objects are untouched.
    """
    supplied = _delivery_sequence(delivery_wires)
    seen: set[_DeliveryCarrier] = set()
    for segment in layout_plan.segments:
        points = tuple((float(point[0]), float(point[1])) for point in segment.points)
        seen.add((segment.net, points))
    extra: list[_DeliveryCarrier] = []
    for index, wire in enumerate(supplied):
        if not hasattr(wire, "net") or not hasattr(wire, "points"):
            raise ValueError(
                f"delivery_wires[{index}] must be a PlanDrawWire with net and points, "
                f"got {type(wire).__name__}"
            )
        net = wire.net
        if not isinstance(net, str) or not net.strip():
            raise ValueError(
                f"delivery_wires[{index}].net must be a non-empty string, got {net!r}"
            )
        raw_points = wire.points
        if isinstance(raw_points, (str, bytes, bytearray, Mapping)):
            raise ValueError(
                f"delivery_wires[{index}].points must be a sequence of at least 2 points"
            )
        try:
            items = tuple(raw_points)
        except TypeError as exc:
            raise ValueError(
                f"delivery_wires[{index}].points must be a sequence of at least 2 points"
            ) from exc
        if len(items) < 2:
            raise ValueError(
                f"delivery_wires[{index}].points must contain at least 2 points, "
                f"got {len(items)}"
            )
        points: list[tuple[float, float]] = []
        for point_index, point in enumerate(items):
            if isinstance(point, (str, bytes, bytearray, Mapping)):
                raise ValueError(
                    f"delivery_wires[{index}].points[{point_index}] must be a finite "
                    f"(x, y) pair, got {point!r}"
                )
            try:
                coords = tuple(point)
            except TypeError as exc:
                raise ValueError(
                    f"delivery_wires[{index}].points[{point_index}] must be a finite "
                    f"(x, y) pair, got {point!r}"
                ) from exc
            if len(coords) != 2:
                raise ValueError(
                    f"delivery_wires[{index}].points[{point_index}] must be a finite "
                    f"(x, y) pair, got {point!r}"
                )
            try:
                px = _finite(coords[0])
                py = _finite(coords[1])
            except ValueError as exc:
                raise ValueError(
                    f"delivery_wires[{index}].points[{point_index}] must be a finite "
                    f"(x, y) pair, got {point!r}"
                ) from exc
            points.append((px, py))
        key = (net, tuple(points))
        if key in seen:
            continue
        seen.add(key)
        extra.append(key)
    return extra


def _label_carrier_row(
    layout_plan: LayoutPlan,
    label: LayoutLabel,
    delivery_wires: Sequence[PlanDrawWire] = (),
) -> list[WireNameRow]:
    """Every row the host prints this label's **name** in — one per named carrier.

    A label on this host has no primitive of its own (029): the net's name is
    printed by a *wire*, at the midpoint of that wire's longest straight run and
    **start-anchored** from there (:func:`boardwise.core.textmetrics.wire_name_row`,
    measured on the 145e/147 renders). A carrier is a wire whose same-net
    orthogonal run the label's own anchor lies on — the fact
    ``core.layoutplan.label_wire_indices`` states for the landing, the readability
    gate and the connectivity re-verification, so the preview must not invent a
    second reading of it.

    A T junction reaches the anchor with **two** same-net segments and the landing
    names both: the host prints the name on each of them, so this returns a row for
    each, in plan order (565d S6-H4 — returning only the first painted one row
    where the landing named two).

    Nowhere does the name sit at the label's static ``bbox`` centre: on the y173
    page the four J7 RFID labels all anchor at ``x=827.75`` while their static boxes
    reach ``x=780``/``x=782.5``, and the native drawing prints ``RFID_MOSI``,
    ``RFID_SCK`` and ``RFID_NSS`` at ``x=822.75`` — the midpoint of each 10-unit
    name stub ``827.75 -> 817.75`` — and ``RFID_MISO`` at ``x=752.75``, the midpoint
    of *its* long detour run (``832.75 -> 672.75``). Centring every label in its
    static box is what made an independent visual review reject the preview as
    "the RFID names hang off their stubs".

    An **empty list** means no row may be drawn, and the caller keeps the old
    ``bbox``-centred text as a diagnostic:

    * ``text_mode="native"`` (:data:`TEXT_MODE_NATIVE`): the host prints the name
      with its attribute API at the label's own box, so the box *is* the row;
    * a label with no carrier on its net: nothing prints a name there, and no row
      is invented.

    A row whose ``axis`` is **vertical** is a real host case (534 r18, the CH343
    sheet) this preview does not model yet. It is returned rather than hidden, so
    the caller can draw every horizontal row and **disclose** each vertical one in
    the caption instead of quietly falling back to the static box — where the host
    prints no name at all.

    ``delivery_wires`` are the real ``PlanDrawWire`` rows a caller's
    ``module_plan`` returned (``change.draw_wires``).  They are carriers exactly
    as the plan's own segments are: an anchor on one gets its name row from the
    same :func:`wire_name_row`, deduplicated by net+points and row.  A label
    carrying ``row_model == "centered"`` uses ``drawapply._stub_name_row`` for
    the box instead of re-deriving the centring here.  With no delivery wires the
    historical path is left untouched, so old previews stay byte-identical.
    """
    if not label.net or getattr(label, "text_mode", "") == TEXT_MODE_NATIVE:
        return []
    anchor = (float(label.x), float(label.y))
    supplied = _delivery_sequence(delivery_wires)
    if not supplied:
        rows: list[WireNameRow] = []
        for segment in layout_plan.segments:
            points = [(float(point[0]), float(point[1])) for point in segment.points]
            if segment.net != label.net or len(points) < 2:
                continue
            if not any(
                _anchor_on_run(start, stop, anchor)
                for start, stop in zip(points, points[1:])
            ):
                continue
            row = wire_name_row(points, label.text)
            if row is not None:
                rows.append(row)
        return rows
    carriers: list[_DeliveryCarrier] = []
    seen_carriers: set[_DeliveryCarrier] = set()
    for segment in layout_plan.segments:
        key = (
            segment.net,
            tuple((float(point[0]), float(point[1])) for point in segment.points),
        )
        if len(key[1]) < 2 or key in seen_carriers:
            continue
        seen_carriers.add(key)
        carriers.append(key)
    for carrier in _delivery_carriers(layout_plan, supplied):
        if carrier not in seen_carriers:
            seen_carriers.add(carrier)
            carriers.append(carrier)
    centered = getattr(label, "row_model", "anchored") == "centered"
    rows: list[WireNameRow] = []
    seen_rows: set[tuple[tuple[float, float, float, float], str]] = set()
    for net, points in carriers:
        if net != label.net:
            continue
        if not any(
            _anchor_on_run(start, stop, anchor)
            for start, stop in zip(points, points[1:])
        ):
            continue
        row = wire_name_row(points, label.text)
        if row is None:
            continue
        if centered:
            from boardwise.engines import drawapply as drawapply_module

            stub = drawapply_module._StubRun(
                points=tuple(points), side=(0.0, 0.0), shape="", family="",
            )
            box = drawapply_module._stub_name_row(stub, label.text, "centered")
            if box is None:
                continue
            row = replace(row, box=box)
        key = (row.box, row.axis)
        if key in seen_rows:
            continue
        seen_rows.add(key)
        rows.append(row)
    return rows


def render_svg(
    layout_plan: LayoutPlan,
    profiles: Mapping[str, SymbolProfile] | Sequence[SymbolProfile],
    *,
    page_box: Box | None = None,
    keepouts: Sequence[Box] = (),
    frames: Sequence[tuple[str, Box]] = (),
    title: str = "",
    scale: float = 1.0,
    native_art: Sequence[NativeSymbolArt] = (),
    delivery_wires: Sequence[PlanDrawWire] = (),
) -> str:
    """One compiled plan as an SVG document.

    ``profiles`` are the library entries the plan was drawn with — they are what
    turns a placed origin into a visible body, a pin and a glyph. ``page_box``
    states the sheet the drawing is meant for; when it is ``None`` the drawing's
    own bounding box (plus :data:`PREVIEW_MARGIN`) becomes the frame, which is
    the same convention the compiler uses for "no page was stated". ``frames`` are
    the named module frames of a *page* (056), drawn as outlines so a reviewer can
    see which group owns which part of the sheet; the parameter defaults to empty,
    and a single drawing's preview is byte-identical whether or not it is used.
    ``native_art`` optionally replaces a part's diagnostic box/pin dots with
    captured symbol art at the exact stated pose. Other drawing layers remain
    diagnostic; this is not a native editor export.

    ``delivery_wires`` optionally projects the real ``PlanDrawWire`` rows a
    caller obtained from ``module_plan`` (``change.draw_wires``): they take part
    in wire drawing, label name-row carriers and the no-``page_box`` frame, and
    are deduplicated against the plan's own segments by net+points.  With the
    default empty sequence the output is byte-for-byte unchanged.
    """
    if scale <= 0:
        raise ValueError(f"scale must be positive, got {scale!r}")
    supplied_delivery = _delivery_sequence(delivery_wires)
    extra_delivery = _delivery_carriers(layout_plan, supplied_delivery)
    book = _book(profiles)
    art_by_pose: dict[tuple[str, float, bool], NativeSymbolArt] = {}
    for art in native_art:
        if not art.symbol_ref or not isinstance(art.source, str) or not art.source.strip():
            raise ValueError(f"native art {art.symbol_ref!r}: a measured source is required")
        if not math.isfinite(art.rotation) or not isinstance(art.mirror, bool):
            raise ValueError(f"native art {art.symbol_ref!r}: invalid captured pose")
        key = (art.symbol_ref, art.rotation, art.mirror)
        if key in art_by_pose:
            raise ValueError(f"native art {art.symbol_ref!r}: duplicate captured pose {key[1:]}")
        art_by_pose[key] = art
    if page_box is not None:
        box = _normalised_box(page_box)
        bare = False
    else:
        #: With no page the drawing frames itself out of every box it draws. A
        #: plan that draws nothing has nothing to frame: it keeps the margin
        #: square and is widened to its own caption below (``bare``).
        content = _content_boxes(
            layout_plan, book, keepouts=keepouts, frames=frames,
            delivery_wires=supplied_delivery,
        )
        box = _frame(content)
        bare = not content
    width = (box[2] - box[0]) * scale
    height = (box[3] - box[1]) * scale
    canvas_width = float(f"{width:.0f}")
    canvas_height = float(f"{height:.0f}")
    if canvas_width <= 0 or canvas_height <= 0:
        raise ValueError(
            f"preview canvas would be {canvas_width:.0f} x {canvas_height:.0f} pixels "
            f"at scale {scale:g}: the drawing's extent is {width:g} x {height:g} units"
        )

    def x(value: float) -> float:
        return (value - box[0]) * scale

    def y(value: float) -> float:
        return (box[3] - value) * scale

    #: A drawing attribute in output pixels. ``scale`` is a magnification of the
    #: whole drawing, so glyphs, strokes, dash pitch and dots grow with it.
    def px(value: float) -> float:
        return value * scale

    def rect(item: Box, **attributes: str) -> str:
        left, bottom, right, top = _normalised_box(item)
        return (
            f'<rect x="{x(left):.3f}" y="{y(top):.3f}" '
            f'width="{(right - left) * scale:.3f}" '
            f'height="{(top - bottom) * scale:.3f}" '
            + " ".join(f'{key}="{value}"' for key, value in attributes.items())
            + "/>"
        )

    #: Every row the landing names, decided before the caption is built: a
    #: carrier whose row is unmodelled has to be *said* in the strip, and the strip
    #: is sized from its own line count (565d S6-H4).
    label_rows: dict[int, list[WireNameRow]] = {
        index: _label_carrier_row(layout_plan, label, supplied_delivery)
        for index, label in enumerate(layout_plan.labels)
    }
    unmodelled: list[str] = []
    for index, label in enumerate(layout_plan.labels):
        for row in label_rows[index]:
            if row.horizontal:
                continue
            unmodelled.append(
                f"vertical carrier not modelled: {label.text!r} on "
                f"({row.run[0][0]:g},{row.run[0][1]:g})->({row.run[1][0]:g},{row.run[1][1]:g})"
            )

    #: 700AG: every pin whose name/number row the host prints at a **measured**
    #: box. `textmetrics.pin_rows` is the one model of that measurement (the
    #: readability gate reads the same rows), so the preview asks it per pin and
    #: keeps the measured box; a pin it answers nothing for keeps the old generic
    #: number, and a profile without `pinTexts` offsets adds nothing at all, which
    #: is what keeps an uncalibrated preview byte-identical.
    measured_pin_rows: dict[str, dict[str, list[tuple[str, str, Box]]]] = {}
    for part in layout_plan.parts:
        if (part.symbol_ref, part.rotation, part.mirror) in art_by_pose:
            continue
        profile = book.get(part.symbol_ref)
        if profile is None:
            continue
        offsets = getattr(profile, "pin_text_offsets", None) or {}
        kinds = getattr(profile, "pin_text_kinds", None) or {}
        if not offsets or not kinds:
            continue
        pose = SymbolPose(rotation=int(part.rotation), mirror=part.mirror)
        per_pin: dict[str, list[tuple[str, str, Box]]] = {}
        for pin in profile.pins:
            rows = pin_rows(
                SimpleNamespace(
                    pins=[pin],
                    pin_text_offsets=offsets,
                    pin_text_kinds=kinds,
                ),
                (part.x, part.y),
                pose,
            )
            if rows:
                per_pin[str(pin.number)] = rows
        if per_pin:
            measured_pin_rows[part.part_id] = per_pin

    #: The strip is derived from the caption it holds — the caption is four fixed
    #: lines plus up to four notes, and the hardcoded 90 it used to reserve clipped
    #: everything from the sixth line down: the plan's own provenance footer, the
    #: geometry digest and the verdict included (100 #16).
    caption = _caption_lines(layout_plan, title, box, scale)
    if supplied_delivery:
        caption.append(
            f"delivery projection: {len(extra_delivery)} delivery wire(s) from "
            "supplied PlanDrawWire; duplicate wires omitted, LayoutPlan unmodified."
        )
    if native_art:
        caption.append("Native symbol art only; wires, flags and planned text remain diagnostic.")
    if any(
        profile is not None and profile.body is not None
        and (profile.body[0] == profile.body[2] or profile.body[1] == profile.body[3])
        and (part.symbol_ref, part.rotation, part.mirror) not in art_by_pose
        for part in layout_plan.parts for profile in (book.get(part.symbol_ref),)
    ):
        caption.append("Dashed body outlines mark zero-extent library geometry. Their thickness is illustrative.")
    if measured_pin_rows:
        caption.append(
            "Pin name/number rows are drawn at their measured textmetrics.pin_rows "
            "boxes (measured box diagnostic); pins without a measured row keep the "
            "generic number."
        )
    caption.extend(note[:150] for note in unmodelled)

    #: A drawing frames itself, so a **self-framed** document (no stated sheet) is
    #: at least the drawing's width — but never less than the caption it draws.
    #: 572-F-1 widened only the geometry-free case (`bare`), so a narrow plan with
    #: real geometry still got a 100-unit document and every caption line past that
    #: width was clipped at the viewport edge (U-06: R1 with no page box, 404 px of
    #: caption in a 100-unit document).
    #:
    #: A **stated sheet** is the sheet: the caller gave the frame, so the document
    #: stays exactly it (`test_a_stated_page_is_not_enlarged_by_far_keepouts_or_
    #: frames`). 625B-04 measured what that ruling left half-done: a caption wider
    #: than a narrow sheet (439.52 px on a 200-unit page) was written straight past
    #: the viewport and **nothing said so**. The sheet does not grow — the caption
    #: is wrapped to it instead, so the two halves of the ruling hold at once: the
    #: frame is the caller's, and no character is clipped off it.
    document_width = width
    caption_width = _caption_pixel_width(caption)
    if page_box is None:
        document_width = max(width, float(math.ceil(caption_width)))
    elif caption_width > document_width:
        caption = _wrap_caption(caption, document_width - 2.0 * CAPTION_LEFT)
    strip = _caption_height(len(caption))

    # Resolve optional number moves once all foreground layers are known.
    # Native fragments have no reliable local ink bounds.
    can_move = not native_art and not art_by_pose
    number_moves: list[tuple[int, str, Box, Box]] = []
    obstacles: list[Box] = []

    def reserve(bounds: Box, pad: float = 0.0) -> None:
        if can_move:
            left, low, right, high = _normalised_box(bounds)
            obstacles.append((left - pad, low - pad, right + pad, high + pad))

    def reserve_outline(bounds: Box, width: float) -> None:
        left, bottom, right, top = bounds
        for side in (left, right):
            reserve((side, bottom, side, top), width / 2)
        for side in (bottom, top):
            reserve((left, side, right, side), width / 2)

    def reserve_text(text: str, cx: float, baseline: float, font: float, anchor: str) -> None:
        if can_move and text:
            width = advance(text, font_px=font)
            left = cx - (width / 2 if anchor == "middle" else width if anchor == "end" else 0)
            reserve((left, baseline - font * 0.25, left + width, baseline + font * 0.95))

    def number_svg(number: str, cx: float, cy: float, font: float) -> str:
        return (
            f'<text x="{x(cx):.3f}" y="{y(cy) + px(font * 0.35):.3f}" '
            f'fill="{_COLOURS["bodyEdge"]}" text-anchor="middle" '
            f'font-size="{px(font):g}" data-pin-number="{_text(number)}">'
            f'{_text(number)}</text>'
        )

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{document_width:.0f}" '
        f'height="{height + strip:.0f}" '
        f'viewBox="0 0 {document_width:.0f} {height + strip:.0f}" '
        f'font-family="{RENDER_TEXT_FAMILY}" '
        f'font-size="{PREVIEW_FONT_SIZE:g}">',
        f'<rect x="0" y="0" width="{document_width:.0f}" height="{height + strip:.0f}" '
        f'fill="{_COLOURS["background"]}"/>',
        rect(box, fill=_COLOURS["page"], stroke=_COLOURS["border"]),
    ]
    parts.extend(_grid(box, scale, x, y))
    for keep in keepouts:
        parts.append(rect(keep, fill="none", stroke=_COLOURS["keepout"],
                          **{"stroke-dasharray": f"{px(4):g} {px(3):g}"}))
        reserve_outline(keep, 1.0 / scale)
    for name, frame in frames:
        left, _, _, top = _normalised_box(frame)
        parts.append(rect(frame, fill="none", stroke=_COLOURS["frame"],
                          **{"stroke-dasharray": f"{px(6):g} {px(4):g}",
                             "stroke-width": f"{px(1.4):g}"}))
        reserve_outline(frame, 1.4)
        parts.append(
            f'<text x="{x(left) + px(5):.3f}" y="{y(top) + px(13):.3f}" '
            f'fill="{_COLOURS["frame"]}" font-size="{px(12):g}">{_text(name)}</text>'
        )
        reserve_text(name, left + 5.0, top - 13.0, 12.0, "start")

    # Paint names above opaque bodies. Keep flag glyphs below their wires.
    deferred_flag_names: list[str] = []
    for symbol in layout_plan.power_symbols:
        profile = book.get(symbol.symbol_ref)
        glyph = flag_glyph_box(
            profile, rotation=symbol.rotation, anchor=(symbol.x, symbol.y),
        ) if profile is not None else None
        if glyph is not None:
            reserve(glyph, 0.6)
            ground = (flag_glyph_kind(profile) == FLAG_GLYPH_KIND_GND
                      and symbol.rotation % 180 == 0 and glyph[3] > glyph[1])
            edge = {"stroke-width": f"{px(1.2):g}"}
            if ground:
                edge["stroke-opacity"] = "0.25"
            parts.append(rect(glyph, fill="none", stroke=_COLOURS["flag"], **edge))
            if ground:
                # The ground family hangs opposite the rail at the same pose.
                # Draw a diagnostic ground mark within the measured extent.
                far = glyph[3] if glyph[3] > symbol.y else glyph[1]
                mid = (symbol.y + far) / 2
                path = f'M{x(symbol.x):.3f} {y(symbol.y):.3f} V{y(mid):.3f}'
                for i in range(3):
                    half = (glyph[2] - glyph[0]) * (3 - i) / 6
                    path += (f' M{x(symbol.x - half):.3f} {y(mid + i * (far - mid) / 2):.3f}'
                             f' H{x(symbol.x + half):.3f}')
                parts.append(f'<path data-flag-glyph="ground" d="{path}" fill="none" '
                             f'stroke="{_COLOURS["flag"]}" stroke-width="{px(1.2):g}"/>')
        parts.append(
            f'<circle cx="{x(symbol.x):.3f}" cy="{y(symbol.y):.3f}" r="{px(2.5):g}" '
            f'fill="{_COLOURS["flag"]}"/>'
        )
        reserve((symbol.x, symbol.y, symbol.x, symbol.y), 2.5)
        measured_name = None
        if (
            profile is not None
            and glyph is not None
            and symbol.net
            and flag_glyph_kind(profile) != FLAG_GLYPH_KIND_GND
        ):
            measured_name = flag_name_box(
                glyph, (symbol.x, symbol.y), symbol.net,
                axis_up=glyph[3] > symbol.y,
            )
        if measured_name is not None:
            # Use the same row as drawcompiler, beyond the glyph.
            left, bottom, right, _top = measured_name
            deferred_flag_names.append(
                f'<text x="{x((left + right) / 2.0):.3f}" '
                f'y="{y(bottom) - px(3):.3f}" '
                f'fill="{_COLOURS["flag"]}" text-anchor="middle" '
                f'font-size="{px(NATIVE_TEXT_FONT_SIZE):g}" '
                f'data-flag-name="measured">'
                f"{_text(symbol.net)}</text>"
            )
            reserve_text(symbol.net, (left + right) / 2.0, bottom + 3.0,
                         NATIVE_TEXT_FONT_SIZE, "middle")
        else:
            # Ground flags print no net name on the host, and a profile without
            # a measurable glyph has no measured row. Keep the old diagnostic
            # offset for those two cases only.
            deferred_flag_names.append(
                f'<text x="{x(symbol.x) + px(6):.3f}" y="{y(symbol.y) - px(4):.3f}" '
                f'fill="{_COLOURS["flag"]}" font-size="{px(NATIVE_TEXT_FONT_SIZE):g}">'
                f"{_text(symbol.net)}</text>"
            )
            reserve_text(symbol.net, symbol.x + 6.0, symbol.y + 4.0,
                         NATIVE_TEXT_FONT_SIZE, "start")

    for part in layout_plan.parts:
        art = art_by_pose.get((part.symbol_ref, part.rotation, part.mirror))
        if art is not None:
            fragment = _native_fragment(art, part.part_id)
            fragment.set("transform", (
                f"translate({x(part.x):.3f},{y(part.y):.3f}) scale({scale:g})"
            ))
            parts.append(ET.tostring(fragment, encoding="unicode"))
            continue
        if any(key[0] == part.symbol_ref for key in art_by_pose):
            raise ValueError(
                f"native art for {part.part_id} ({part.symbol_ref}): no captured pose "
                f"rotation={part.rotation:g}, mirror={part.mirror}"
            )
        profile = book.get(part.symbol_ref)
        pose = SymbolPose(rotation=int(part.rotation), mirror=part.mirror)
        origin = (part.x, part.y)
        body = _body_box(profile, pose, origin)
        drawn_body: Box | None = None
        body_diagnostic = ""
        if body is not None:
            drawn_body, body_diagnostic = _diagnostic_body(body)
            reserve(drawn_body, 0.6)
            if body_diagnostic:
                # A zero-width/height rect is dropped by SVG and Qt, which is
                # how C5 (C0805, body width 0 after its pose) disappeared. Say
                # what the geometry is, and make the placeholder visibly
                # different from a measured body: dashed, never solid.
                parts.append(
                    rect(
                        drawn_body,
                        fill=_COLOURS["body"],
                        stroke=_COLOURS["bodyEdge"],
                        **{
                            "stroke-width": f"{px(1.2):g}",
                            "stroke-dasharray": f"{px(2.4):g} {px(1.6):g}",
                            "data-body-diagnostic": body_diagnostic,
                        },
                    )
                )
            else:
                parts.append(rect(drawn_body, fill=_COLOURS["body"],
                                  stroke=_COLOURS["bodyEdge"],
                                  **{"stroke-width": f"{px(1.2):g}"}))
        if profile is not None:
            measured = measured_pin_rows.get(part.part_id, {})
            located = [
                (_transform(pin.tip, pose, origin), pin) for pin in profile.pins
            ]
            # Preserve calibrated symbols and sparse, widely separated pins.
            # Use the compact rows where two ems no longer fit between pins
            # or a short lead has room for a digit but not the old offset.
            pitches = _compact_pin_pitches([tip for tip, _ in located], drawn_body,
                                           bool(body_diagnostic), bool(measured))
            contacts = [_tip_contact(layout_plan, tip) for tip, _ in located] if pitches else []
            if pitches and drawn_body is not None:
                # The pin-to-body lead is geometry already implied by the tip
                # and the body: tip -> nearest body point. It adds no pin, no
                # net and no electrical claim; without it a symbol whose pins
                # stand off its body is a row of disconnected dots.
                for (tip, pin), contact in zip(located, contacts):
                    join = _closest_on_box(tip, drawn_body)
                    if math.hypot(join[0] - tip[0], join[1] - tip[1]) <= 1e-9:
                        continue
                    opacity = 1.0 if contact == "inline" else 0.55
                    parts.append(
                        f'<line x1="{x(tip[0]):.3f}" y1="{y(tip[1]):.3f}" '
                        f'x2="{x(join[0]):.3f}" y2="{y(join[1]):.3f}" '
                        f'stroke="{_COLOURS["pin"]}" stroke-width="{px(0.9):g}" stroke-opacity="{opacity:g}" '
                        f'data-pin-lead="{_text(pin.number)}"/>'
                    )
                    reserve((*tip, *join), 0.45)
            for index, (tip, pin) in enumerate(located):
                rows = measured.get(str(pin.number), ())
                has_number = any(kind == "pinNumber" for kind, _text, _box in rows)
                has_name = any(kind == "pinName" for kind, _text, _box in rows)
                if not pitches or drawn_body is None:
                    parts.append(
                        f'<circle cx="{x(tip[0]):.3f}" cy="{y(tip[1]):.3f}" r="{px(2.2):g}" '
                        f'fill="{_COLOURS["pin"]}"/>'
                    )
                    reserve((*tip, *tip), 2.2)
                    if not has_number:
                        parts.append(
                            f'<text x="{x(tip[0]) + px(4):.3f}" y="{y(tip[1]) - px(3):.3f}" '
                            f'fill="{_COLOURS["pin"]}" font-size="{px(9):g}">'
                            f'{_text(pin.number)}</text>'
                        )
                        reserve_text(str(pin.number), tip[0] + 4.0, tip[1] + 3.0,
                                     9.0, "start")
                    continue
                nearest = pitches[index]
                pin_font = (
                    min(_PIN_NUMBER_FONT_SIZE, nearest * 0.85)
                    if nearest is not None
                    else _PIN_NUMBER_FONT_SIZE
                )
                join = _closest_on_box(tip, drawn_body)
                lead_dx, lead_dy = tip[0] - join[0], tip[1] - join[1]
                lead_length = abs(lead_dx) + abs(lead_dy)
                radius = 1.1 if 0 < lead_length <= 12 and not has_number else 2.2
                contact = contacts[index]
                paint = f'fill="{_COLOURS["pin"]}"'
                dot = radius
                if contact in ("inline", "end"):
                    dot = 2.25 if contact == "inline" else 1.6
                    paint = f'fill="{_COLOURS["wire"]}"'
                elif contact == "clear":
                    dot = 1.35
                    paint = (f'fill="{_COLOURS["page"]}" stroke="{_COLOURS["pin"]}" '
                             f'stroke-width="{px(0.75):g}"')
                if nearest is not None:
                    dot = min(dot, nearest * 0.35)
                parts.append(
                    f'<circle cx="{x(tip[0]):.3f}" cy="{y(tip[1]):.3f}" r="{px(dot):g}" '
                    f'{paint} data-pin-contact="{contact}"/>'
                )
                reserve((*tip, *tip), dot + (0.375 if contact == "clear" else 0.0))
                if lead_length > 1e-9:
                    label_x = (tip[0] + join[0]) / 2.0
                    label_y = (tip[1] + join[1]) / 2.0
                    if abs(lead_dy) > abs(lead_dx):
                        label_x += advance(str(pin.number), font_px=pin_font) / 2 + 1.0
                        if contact == "inline":
                            label_x += dot
                else:
                    # A tip already on the body edge still needs a row that is
                    # centred on its own pin: put it just outside the body
                    # along the pin's outward axis rather than 6.25 above it.
                    left, bottom, right, top = drawn_body
                    axis = min(((abs(tip[0] - left), (-1, 0)), (abs(tip[0] - right), (1, 0)),
                                (abs(tip[1] - bottom), (0, -1)), (abs(tip[1] - top), (0, 1))))[1]
                    label_x = tip[0] + axis[0] * (pin_font * 0.55 + 1.0)
                    label_y = tip[1] + axis[1] * (pin_font * 0.55 + 1.0)
                if not has_number:
                    number = str(pin.number)
                    # Multi-digit numbers stay on their lead: shrink to the
                    # visible lead when the default would overhang its ends.
                    if (
                        lead_length > 1e-9
                        and abs(lead_dx) >= abs(lead_dy)
                        and number
                    ):
                        width = advance(number, font_px=pin_font)
                        available = lead_length - 2 * radius
                        if width > available and width > 0:
                            pin_font *= max(available, 0) / width
                    # Never drop the pin number when the lead is very short.
                    pin_font = max(pin_font, 2.5)
                    parts.append(number_svg(number, label_x, label_y, pin_font))
                    if (
                        can_move
                        and not measured
                        and not body_diagnostic
                        and abs(lead_dy) < 1e-9
                        and (nearest is None or nearest > 2 * _PIN_NUMBER_FONT_SIZE)
                        and _PIN_NUMBER_FONT_SIZE <= lead_length <= 2 * _PIN_NUMBER_FONT_SIZE
                        and len(number) == 1
                        and number in "0123456789"
                        and pin_font == _PIN_NUMBER_FONT_SIZE
                    ):
                        # Clear the lead with one drawing unit below the digit.
                        half = pin_font / 2
                        above = label_y + half + 1.0
                        dx = advance(number, font_px=pin_font) / 2
                        left, right = label_x - dx, label_x + dx
                        number_moves.append((
                            len(parts) - 1, number_svg(number, label_x, above, pin_font),
                            (left, label_y - half, right, label_y + half),
                            (left, above - half, right, above + half),
                        ))
                    else:
                        reserve_text(number, label_x, label_y - pin_font * 0.35,
                                     pin_font, "middle")
                name = str(pin.name or "")
                if (
                    not has_name
                    and name
                    and name != str(pin.number)
                    and not body_diagnostic
                ):
                    # Real pin names (VSS / VDD / NRST and the like) make a
                    # default-diagnostic MCU readable. They go inside the body
                    # on the pin's own row, only when they fit in that half of
                    # the body -- a name that cannot fit is left out, never
                    # written over the opposite side.
                    left, bottom, right, top = drawn_body
                    middle = (left + right) / 2.0
                    name_font = min(NATIVE_TEXT_FONT_SIZE, pin_font)
                    if (name_font >= 4.0 and abs(lead_dy) <= 1e-9
                            and bottom + name_font / 2 <= tip[1] <= top - name_font / 2):
                        width = advance(name, font_px=name_font)
                        if tip[0] < middle:
                            anchor_x, anchor_mode = left + 0.5, "start"
                            fits = anchor_x + width <= middle
                        else:
                            anchor_x, anchor_mode = right - 0.5, "end"
                            fits = anchor_x - width >= middle
                        if fits:
                            parts.append(
                                f'<text x="{x(anchor_x):.3f}" '
                                f'y="{y(tip[1]) + px(name_font * 0.35):.3f}" '
                                f'fill="{_COLOURS["text"]}" text-anchor="{anchor_mode}" '
                                f'font-size="{px(name_font):g}" '
                                f'data-pin-name="{_text(name)}">'
                                f"{_text(name)}</text>"
                            )
                            reserve_text(name, anchor_x, tip[1] - name_font * 0.35,
                                         name_font, anchor_mode)
            for rows in measured.values():
                for kind, text, row_box in rows:
                    # The measured box is `textmetrics.pin_rows`' own fact, centred
                    # here and painted at the native text em; the caption says this
                    # is a measured-box diagnostic, not a native export.
                    centre_x = (row_box[0] + row_box[2]) / 2.0
                    centre_y = (row_box[1] + row_box[3]) / 2.0
                    parts.append(
                        f'<text x="{x(centre_x):.3f}" y="{y(centre_y) + px(3):.3f}" '
                        f'fill="{_COLOURS["pin"]}" text-anchor="middle" '
                        f'font-size="{px(NATIVE_TEXT_FONT_SIZE):g}" '
                        f'data-pin-text="{_text(kind)}">'
                        f"{_text(text)}</text>"
                    )
                    reserve(row_box)
                    reserve_text(str(text), centre_x, centre_y - 3.0,
                                 NATIVE_TEXT_FONT_SIZE, "middle")
        parts.append(
            f'<circle cx="{x(part.x):.3f}" cy="{y(part.y):.3f}" r="{px(1.6):g}" '
            f'fill="{_COLOURS["bodyEdge"]}"/>'
        )
        reserve((part.x, part.y, part.x, part.y), 1.6)

    # Wires and junctions after the bodies: a conductor crossing a symbol is a
    # readability finding, so the preview must show it rather than let the
    # opaque body box paint over it.
    for segment in layout_plan.segments:
        points = " ".join(
            f"{x(point[0]):.3f},{y(point[1]):.3f}" for point in segment.points
        )
        parts.append(
            f'<polyline points="{points}" fill="none" stroke="{_COLOURS["wire"]}" '
            f'stroke-width="{px(1.8):g}"/>'
        )
        for a, b in zip(segment.points, segment.points[1:]):
            reserve((*a, *b), 0.9)
    for net, carrier_points in extra_delivery:
        points = " ".join(
            f"{x(point[0]):.3f},{y(point[1]):.3f}" for point in carrier_points
        )
        parts.append(
            f'<polyline points="{points}" fill="none" stroke="{_COLOURS["wire"]}" '
            f'stroke-width="{px(1.8):g}" data-delivery-wire="{_text(net)}"/>'
        )
        for a, b in zip(carrier_points, carrier_points[1:]):
            reserve((*a, *b), 0.9)
    for junction in layout_plan.junctions:
        parts.append(
            f'<circle cx="{x(junction.x):.3f}" cy="{y(junction.y):.3f}" r="{px(3.2):g}" '
            f'fill="{_COLOURS["junction"]}"/>'
        )
        reserve((junction.x, junction.y, junction.x, junction.y), 3.2)
    parts.extend(deferred_flag_names)

    for text in layout_plan.texts:
        parts.append(rect(text.bbox, fill="none", stroke=_COLOURS["textBox"],
                          **{"stroke-dasharray": f"{px(2):g} {px(2):g}",
                             "stroke-width": f"{px(0.8):g}"}))
        reserve(text.bbox, 0.4)
        centre_x = (text.bbox[0] + text.bbox[2]) / 2.0
        centre_y = (text.bbox[1] + text.bbox[3]) / 2.0
        parts.append(
            f'<text x="{x(centre_x):.3f}" y="{y(centre_y) + px(3):.3f}" '
            f'fill="{_COLOURS["text"]}" text-anchor="middle" '
            f'font-size="{px(NATIVE_TEXT_FONT_SIZE):g}">'
            f"{_text(text.text)}</text>"
        )
        reserve_text(text.text, centre_x, centre_y - 3.0,
                     NATIVE_TEXT_FONT_SIZE, "middle")
    for index, label in enumerate(layout_plan.labels):
        rows = [row for row in label_rows[index] if row.horizontal]
        if not rows:
            # No printed row (native label, no carrier, or only vertical carriers,
            # which the caption names as unmodelled): the static box stays as the
            # diagnostic it always was — never a claim that a name is printed there.
            parts.append(rect(label.bbox, fill="none", stroke=_COLOURS["label"],
                              **{"stroke-dasharray": f"{px(2):g} {px(2):g}",
                                 "stroke-width": f"{px(0.8):g}"}))
            reserve(label.bbox, 0.4)
            centre_x = (label.bbox[0] + label.bbox[2]) / 2.0
            centre_y = (label.bbox[1] + label.bbox[3]) / 2.0
            parts.append(
                f'<text x="{x(centre_x):.3f}" y="{y(centre_y) + px(3):.3f}" '
                f'fill="{_COLOURS["label"]}" text-anchor="middle" '
                f'font-size="{px(NATIVE_TEXT_FONT_SIZE):g}">'
                f"{_text(label.text)}</text>"
            )
            reserve_text(label.text, centre_x, centre_y - 3.0,
                         NATIVE_TEXT_FONT_SIZE, "middle")
        for row in rows:
            # One row per carrier the landing names: the dashed box is that
            # measured row, and the glyphs are painted at the em that box was
            # measured with (:data:`LABEL_ROW_FONT_SIZE`), start-anchored from the
            # run's midpoint — a row and its own box are one fact.
            parts.append(rect(row.box, fill="none", stroke=_COLOURS["label"],
                              **{"stroke-dasharray": f"{px(2):g} {px(2):g}",
                                 "stroke-width": f"{px(0.8):g}"}))
            reserve(row.box, 0.4)
            parts.append(
                f'<text x="{x(row.box[0]):.3f}" y="{y(row.box[1]) - px(3):.3f}" '
                f'fill="{_COLOURS["label"]}" text-anchor="start" '
                f'font-size="{px(LABEL_ROW_FONT_SIZE):g}">'
                f"{_text(label.text)}</text>"
            )
            reserve_text(label.text, row.box[0], row.box[1] + 3.0,
                         LABEL_ROW_FONT_SIZE, "start")
        # The anchor is the label's own fact and does not move with its name's row.
        parts.append(
            f'<circle cx="{x(label.x):.3f}" cy="{y(label.y):.3f}" r="{px(2.0):g}" '
            f'fill="{_COLOURS["label"]}"/>'
        )
        reserve((label.x, label.y, label.x, label.y), 2.0)

    parts.extend(_caption(caption, height))
    if number_moves:
        def touches(a: Box, b: Box) -> bool:
            return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]

        left, bottom, right, top = _normalised_box(box)
        margin = max(0.5, 1.0 / scale)
        for slot, raised, _, target in number_moves:
            if (target[0] <= left + margin or target[2] >= right - margin
                    or target[1] <= bottom + margin or target[3] >= top - margin):
                continue
            if any(touches(target, bounds) for bounds in obstacles):
                continue
            # Reserve both possible rows of each peer, independent of part order.
            if any(other != slot and (touches(target, old) or touches(target, new))
                   for other, _, old, new in number_moves):
                continue
            parts[slot] = raised
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def write_preview(
    path: str | Path,
    layout_plan: LayoutPlan,
    profiles: Mapping[str, SymbolProfile] | Sequence[SymbolProfile],
    **options: object,
) -> Path:
    """Render and write one preview; returns where it went.

    The document is parsed **before** the disk sees it (565d S6-H2): a preview is
    something a reviewer opens, so writing a file that is not XML and returning
    its path is the one failure this writer must not have. A document that does
    not parse raises :class:`ValueError` and nothing is written — the same
    discipline ``_native_fragment`` already applies to captured art.
    """
    svg = render_svg(layout_plan, profiles, **options)  # type: ignore[arg-type]
    try:
        ET.fromstring(svg)
    except ET.ParseError as exc:
        raise ValueError(
            f"preview for {layout_plan.geometry_sha256()[:12]}: the rendered SVG is "
            f"not well-formed XML ({exc}); nothing was written to {path}"
        ) from exc
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(svg, encoding="utf-8")
    return target


# ------------------------------------------------------------------- drawing


def _native_fragment(art: NativeSymbolArt, part_id: str) -> ET.Element:
    """Inline extracted geometry only, with per-instance IDs and scoped CSS."""
    context = f"native art for {part_id} ({art.symbol_ref}, source {art.source!r})"
    if "<!DOCTYPE" in art.svg.upper() or "<!ENTITY" in art.svg.upper():
        raise ValueError(f"{context}: document declarations are not extracted art")
    try:
        root = ET.fromstring(art.svg)
    except ET.ParseError as exc:
        raise ValueError(f"{context}: invalid SVG ({exc})") from exc
    allowed = {"svg", "g", "path", "line", "polyline", "polygon", "rect",
               "circle", "ellipse", "text", "tspan", "style"}
    prefix = "native-" + part_id.encode("utf-8").hex()
    identifiers: dict[str, str] = {}

    def validate(node: ET.Element, inside_pin: bool = False) -> None:
        tag = node.tag.removeprefix("{http://www.w3.org/2000/svg}")
        if tag not in allowed:
            raise ValueError(f"{context}: unsupported SVG element {tag!r}")
        node.tag = tag
        if tag == "svg" and node is not root:
            raise ValueError(f"{context}: nested SVG viewports are not extracted groups")
        is_pin = inside_pin or node.get("c_partid") == "part_pin"
        if (tag in {"text", "tspan"} or node.get("c_partid") == "part_attr") and not is_pin:
            raise ValueError(f"{context}: non-pin ATTR/text must come from the plan")
        for name, value in node.attrib.items():
            local_name = name.rsplit("}", 1)[-1].lower()
            if local_name.startswith("on") or local_name in {"href", "src"}:
                raise ValueError(f"{context}: external or active attribute {name!r}")
            if re.search(r"url\s*\(|javascript:|expression\s*\(", value, re.I):
                raise ValueError(f"{context}: external or active SVG dependency")
        identifier = node.get("id")
        if identifier is not None:
            if not identifier or identifier in identifiers:
                raise ValueError(f"{context}: duplicate or empty SVG id {identifier!r}")
            identifiers[identifier] = prefix + "-" + identifier.encode("utf-8").hex()
        for child in node:
            validate(child, is_pin)

    validate(root)
    if root.tag != "svg":
        raise ValueError(f"{context}: expected a self-contained svg root")
    for node in root.iter():
        if node.get("id") is not None:
            node.set("id", identifiers[node.get("id")])
        if node.tag == "style":
            css = node.text or ""
            if re.search(r"@|url\s*\(|expression\s*\(|/\*|\\", css, re.I):
                raise ValueError(f"{context}: external or unsupported CSS dependency")
            blocks = list(re.finditer(r"([^{}]+)\{([^{}]*)\}", css))
            if re.sub(r"([^{}]+)\{([^{}]*)\}", "", css).strip():
                raise ValueError(f"{context}: unsupported CSS structure")

            def rename_id(match: re.Match[str]) -> str:
                identifier = match.group(1)
                if identifier not in identifiers:
                    raise ValueError(f"{context}: CSS refers to unknown id {identifier!r}")
                return "#" + identifiers[identifier]

            node.text = "".join(
                ",".join(
                    f"#{prefix} " + re.sub(r"#([\w-]+)", rename_id, selector.strip())
                    for selector in block.group(1).split(",")
                ) + "{" + block.group(2) + "}"
                for block in blocks
            )
    group = ET.Element("g", {
        "id": prefix, "data-native-part": part_id,
        "data-native-symbol": art.symbol_ref, "data-native-source": art.source,
    })
    # Root viewport dimensions describe the extraction, not a new clipping box.
    root.tag = "g"
    for name in ("viewBox", "width", "height"):
        root.attrib.pop(name, None)
    group.append(root)
    return group


def _grid(box: Box, scale: float, x, y) -> list[str]:
    """A faint every-50-units grid, so a reader can measure by eye."""
    out: list[str] = []
    step = 50.0
    stroke_width = f"{0.6 * scale:g}"
    start = step * int(box[0] // step)
    while start <= box[2]:
        if start >= box[0]:
            out.append(
                f'<line x1="{x(start):.3f}" y1="{y(box[3]):.3f}" '
                f'x2="{x(start):.3f}" y2="{y(box[1]):.3f}" '
                f'stroke="{_COLOURS["grid"]}" stroke-width="{stroke_width}"/>'
            )
        start += step
    start = step * int(box[1] // step)
    while start <= box[3]:
        if start >= box[1]:
            out.append(
                f'<line x1="{x(box[0]):.3f}" y1="{y(start):.3f}" '
                f'x2="{x(box[2]):.3f}" y2="{y(start):.3f}" '
                f'stroke="{_COLOURS["grid"]}" stroke-width="{stroke_width}"/>'
            )
        start += step
    return out


def _caption_lines(
    plan: LayoutPlan, title: str, box: Box, scale: float
) -> list[str]:
    """The strip's text: what this is, and the raw numbers.

    Four fixed lines plus at most four notes — the count :func:`_caption_height`
    is fed, so the canvas and the text can never disagree about how tall the
    strip has to be.
    """
    metrics = ", ".join(
        f"{key}={value:g}" for key, value in sorted(plan.evidence.soft_metrics.items())
    ) or "soft metrics: not measured"
    return [
        title or "boardwise compiled plan (offline preview)",
        f"{PREVIEW_KIND}  geometry {plan.geometry_sha256()[:12]}  "
        f"size {box[2] - box[0]:g} x {box[3] - box[1]:g} units  scale {scale:g}",
        f"verdict {plan.evidence.verdict}  checker {plan.evidence.checker or 'not run'}",
        f"soft metrics: {metrics}",
        *[note[:150] for note in plan.notes[:4]],
    ]


def _caption_height(count: int) -> float:
    """Canvas units the caption strip reserves for ``count`` text lines.

    Never less than :data:`CAPTION_MIN_HEIGHT`, which is what the strip reserved
    when it was the constant 90 — five lines, the most a plan with one note
    produces. Only a caption that did not fit grows the canvas.
    """
    needed = CAPTION_TOP + (count - 1) * CAPTION_LINE_HEIGHT + CAPTION_DESCENT
    return max(CAPTION_MIN_HEIGHT, needed)


def _caption(lines: list[str], height: float) -> list[str]:
    """The caption's ``<text>`` elements, laid out on the strip below the drawing."""
    out: list[str] = []
    for index, line in enumerate(lines):
        out.append(
            f'<text x="{CAPTION_LEFT:g}" '
            f'y="{height + CAPTION_TOP + index * CAPTION_LINE_HEIGHT:.3f}" '
            f'fill="{_COLOURS["caption"]}">{_text(line)}</text>'
        )
    return out


def _caption_pixel_width(lines: Sequence[str]) -> float:
    """The caption's widest line plus its margins, in output pixels.

    Measured with :func:`boardwise.core.textmetrics.advance` at the size and the
    family the document itself declares for the strip — the strip is output
    pixels, so this width is the same at every ``scale``. A character-count guess
    would put a canvas around text of a width the text does not have, which is
    the one thing this preview must not do.
    """
    widest = max(
        (advance(line, RENDER_TEXT_FAMILY, PREVIEW_FONT_SIZE) for line in lines),
        default=0.0,
    )
    return CAPTION_LEFT + widest + CAPTION_LEFT


def _wrap_caption(lines: Sequence[str], max_width: float) -> list[str]:
    """Split the caption lines that are wider than the text column (625B-04).

    A stated sheet is not enlarged, so a caption wider than a narrow sheet has
    nowhere to go; wrapping is the one answer that keeps both halves of the
    ruling (the sheet is the caller's, nothing is clipped off it). Lines that fit
    are returned untouched, which is why an unremarkable preview is byte-for-byte
    what it was.

    ``max_width`` is the room between the strip's two margins; a sheet too narrow
    to hold even that is left as it is rather than wrapped to nothing.
    """
    if max_width <= 1.0:
        return list(lines)
    out: list[str] = []
    for line in lines:
        if advance(line, RENDER_TEXT_FAMILY, PREVIEW_FONT_SIZE) <= max_width:
            out.append(line)
            continue
        out.extend(_wrap_line(line, max_width))
    return out


def _wrap_line(line: str, max_width: float) -> list[str]:
    """Greedy character wrap, breaking at the last space when there is one."""
    pieces: list[str] = []
    current = ""
    for char in line:
        if not current:
            current = char
            continue
        if advance(current + char, RENDER_TEXT_FAMILY, PREVIEW_FONT_SIZE) <= max_width:
            current += char
            continue
        cut = current.rfind(" ")
        if cut > 0:
            pieces.append(current[:cut])
            current = current[cut + 1:] + char
        else:
            pieces.append(current)
            current = char
    pieces.append(current)
    return pieces


# ------------------------------------------------------------------ geometry


def _book(
    profiles: Mapping[str, SymbolProfile] | Sequence[SymbolProfile],
) -> dict[str, SymbolProfile]:
    if isinstance(profiles, Mapping):
        return {str(key): value for key, value in profiles.items()}
    return {profile.symbol_ref: profile for profile in profiles}


def _transform(
    local: tuple[float, float], pose: SymbolPose, origin: tuple[float, float]
) -> tuple[float, float]:
    """The same rigid transform the compiler and the checker use.

    Imported from `core.geometry` rather than re-derived: a preview drawn with its
    own convention would show a *different* drawing from the one the checker
    measured, which is the one thing a preview must not do.
    """
    from boardwise.core.geometry import transform_point

    return transform_point(
        local[0], local[1], rotation=pose.rotation, mirror=pose.mirror,
        ox=origin[0], oy=origin[1],
    )


def _body_box(
    profile: SymbolProfile | None, pose: SymbolPose, origin: tuple[float, float]
) -> Box | None:
    if profile is None or profile.body is None:
        return None
    x0, y0, x1, y1 = profile.body
    corners = [
        _transform(corner, pose, origin)
        for corner in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    ]
    xs = [point[0] for point in corners]
    ys = [point[1] for point in corners]
    return (min(xs), min(ys), max(xs), max(ys))


def _normalised_box(item: Box) -> Box:
    """``item`` with its lower corner first — the one convention `_body_box` uses.

    A box read from a document may state either corner first; a ``rect`` written
    from a reversed box carries a negative ``width`` and SVG drops it entirely,
    which is how a text box used to vanish from the preview without a word.
    """
    left, right = sorted((float(item[0]), float(item[2])))
    bottom, top = sorted((float(item[1]), float(item[3])))
    return (left, bottom, right, top)


#: The smallest visible thickness of a diagnostic body placeholder. A measured
#: zero-area body is still a real fact the plan states; SVG/Qt simply drop a
#: zero-width/height ``rect``, so the preview states the zero extent by name and
#: draws a dashed box around it instead of pretending the body is not there.
_ZERO_BODY_MIN_EXTENT = 2.4

#: Fallback (diagnostic, not measured) pin typography.
_PIN_NUMBER_FONT_SIZE = 9.0


def _diagnostic_body(body: Box) -> tuple[Box, str]:
    """The box to paint for ``body`` plus a zero-extent diagnostic label."""
    left, bottom, right, top = _normalised_box(body)
    width, height = right - left, top - bottom
    if width > 0.0 and height > 0.0:
        return (left, bottom, right, top), ""
    centre_x, centre_y = (left + right) / 2.0, (bottom + top) / 2.0
    half_width = max(width, _ZERO_BODY_MIN_EXTENT) / 2.0
    half_height = max(height, _ZERO_BODY_MIN_EXTENT) / 2.0
    if width <= 0.0 and height <= 0.0:
        kind = "zero-area"
    elif width <= 0.0:
        kind = "zero-width"
    else:
        kind = "zero-height"
    return (
        centre_x - half_width,
        centre_y - half_height,
        centre_x + half_width,
        centre_y + half_height,
    ), kind


def _closest_on_box(point: tuple[float, float], box: Box) -> tuple[float, float]:
    """The point of ``box`` nearest ``point`` (clamped on both axes)."""
    return (
        min(max(point[0], box[0]), box[2]),
        min(max(point[1], box[1]), box[3]),
    )


def _compact_pin_pitches(
    tips: Sequence[_Point], body: Box | None, placeholder: bool, measured: bool,
) -> list[float | None]:
    """Local pitch for compact diagnostics. An empty list keeps the sparse marks."""
    if body is None or (measured and not placeholder):
        return []
    em = _PIN_NUMBER_FONT_SIZE
    pitches = [min((math.dist(p, q) for q in tips if p != q), default=None) for p in tips]
    if (placeholder or any(p is not None and p <= 2 * em for p in pitches)
            or any(em <= math.dist(tip, _closest_on_box(tip, body)) <= 2 * em for tip in tips)):
        return pitches
    return []


def _content_boxes(
    plan: LayoutPlan,
    book: Mapping[str, SymbolProfile],
    keepouts: Sequence[Box] = (),
    frames: Sequence[tuple[str, Box]] = (),
    delivery_wires: Sequence[PlanDrawWire] = (),
) -> list[Box]:
    """Every box the picture draws — the extent the frame is built from.

    Includes the keep-outs and module frames, which are exactly the boxes "does
    it fit" is answered with, and a lone junction, which can be the only thing
    outside a symbol's own extent.
    """
    boxes: list[Box] = []
    for part in plan.parts:
        profile = book.get(part.symbol_ref)
        body = _body_box(
            profile, SymbolPose(int(part.rotation), part.mirror), (part.x, part.y)
        )
        if body is not None:
            boxes.append(body)
        if profile is not None:
            for pin in profile.pins:
                tip = _transform(
                    pin.tip, SymbolPose(int(part.rotation), part.mirror),
                    (part.x, part.y),
                )
                boxes.append((tip[0], tip[1], tip[0], tip[1]))
    for symbol in plan.power_symbols:
        boxes.append((symbol.x, symbol.y, symbol.x, symbol.y))
    for text in plan.texts:
        boxes.append(_normalised_box(text.bbox))
    for label in plan.labels:
        boxes.append(_normalised_box(label.bbox))
    for segment in plan.segments:
        for point in segment.points:
            boxes.append((point[0], point[1], point[0], point[1]))
    for junction in plan.junctions:
        boxes.append((junction.x, junction.y, junction.x, junction.y))
    for _net, points in _delivery_carriers(plan, delivery_wires):
        for px, py in points:
            boxes.append((px, py, px, py))
    for keep in keepouts:
        boxes.append(_normalised_box(keep))
    for _, frame in frames:
        boxes.append(_normalised_box(frame))
    return boxes


def _frame(boxes: Sequence[Box]) -> Box:
    """The margin-padded frame around ``boxes``; the margin square when empty."""
    if not boxes:
        return (-PREVIEW_MARGIN, -PREVIEW_MARGIN, PREVIEW_MARGIN, PREVIEW_MARGIN)
    return (
        min(box[0] for box in boxes) - PREVIEW_MARGIN,
        min(box[1] for box in boxes) - PREVIEW_MARGIN,
        max(box[2] for box in boxes) + PREVIEW_MARGIN,
        max(box[3] for box in boxes) + PREVIEW_MARGIN,
    )


def _content_box(
    plan: LayoutPlan,
    book: Mapping[str, SymbolProfile],
    keepouts: Sequence[Box] = (),
    frames: Sequence[tuple[str, Box]] = (),
    delivery_wires: Sequence[PlanDrawWire] = (),
) -> Box:
    """The drawing's own extent, used as the frame when no page is stated."""
    return _frame(_content_boxes(
        plan, book, keepouts=keepouts, frames=frames, delivery_wires=delivery_wires,
    ))


@dataclass(frozen=True)
class PreviewNote:
    """What one preview file says, for a caller that lists them."""

    path: str
    geometry: str
    verdict: str
