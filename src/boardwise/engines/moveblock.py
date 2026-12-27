"""`move-block`: translating a group of parts without breaking a connection (037).

The last M3 slice, and the second with **no driving rule**: the caller names the
group and the delta, and the harness has to move it safely, keep every connection,
be able to read the result back, and know when the work is already done.

One measurement decides the whole shape of this module (`outputs/037_probe.txt`):
**the host does not drag a wire when a part is moved.** On 3.2.186
``sch.modify_primitive`` moves the part and leaves the wire exactly where it was —
the part's pins leave the copper and the connection is gone. So a move that keeps
its connections has to:

1. move every part (``sch.modify_primitive``, the only pose write there is),
2. take off the wires that were attached to the group,
3. draw them again — the group's own wires **shifted by the same delta**, the wires
   that leave the group redrawn orthogonally from the moved pin back to their
   **original far point** (029's `wire_route`, which is also why a diagonal is
   never emitted: it hangs the host).

Two rules the rest of the slice leans on, both inherited rather than re-invented:

* **The acceptance's main judgement is netlist identity.** A move must not change
  any connection, and the reading that survives the editor renaming its own nets
  is the *partition of pins* (035/036's lesson): for every pin of every moved part
  the set of pins it shares a net with must be exactly what the plan recorded.
  Names are never compared.
* **The plan states its own postconditions**, and one function answers both "is
  this already done?" (before the writes) and "is it done?" (after them) — the
  pattern 036 established, because there is no rule to ask.

Refusals, and they are all of this module's guesses removed:

* a designator that is not there, or is there twice;
* a delta that is not a whole number of grid steps (a move off the grid leaves the
  pins off the grid, and no wire can join them to the old routing);
* a part that is currently off the grid (its pose could not be re-checked);
* a wire that ends on a group pin but is attached to a **label** or something this
  slice cannot name — a **net flag** on a reported wire vertex is supported by
  keeping the flag primitive in place and threading its fixed anchor into the
  redrawn orthogonal route (or by explicit 700S ``keep`` / ``move-with-group``
  attachment rows); labels and unknown primitives are still refused;
* a wire that passes **through** a group pin mid-segment (a T): deleting it would
  take away whatever else it carries;
* a target area that hits another primitive (029's `is_free` plus the geometry's
  own bounding boxes, with the page frame excluded).

Nothing here talks to the bridge: the geometry is a `sch.geometry` dump, the pins
come from `sch.component_pins`, the netlist from `sch.netlist`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
import copy
from dataclasses import dataclass
import math
from typing import Any

from ..core.changeplan import (
    ATTACHMENT_OP_ACTIONS,
    ATTACHMENT_OP_KINDS,
    MOVE_BLOCK_KIND,
    MOVE_GRID,
    ChangePlan,
    PlanAttachmentOp,
    PlanIsland,
    PlanMove,
    PlanWireOp,
)
from ..core.geometry import transform_point
from ..core.layoutplan import (
    TEXT_MODE_NATIVE,
    ROUTE_AGENT_ADJUSTED,
    LayoutEvidence,
    LayoutJunction,
    LayoutPlan,
    LayoutSegment,
    LayoutText,
)
from . import (
    addcomponent, directlabels, drawlint, fixedjunctions, layoutgeometry,
    patchpin, readability,
)
from .subcircuit import blocked_boxes, inside_any, sheet_ids

#: The grid a move has to stay on. 029's landing grid and 037's move grid are the
#: same 5 units — 029 places on it, this slice keeps parts on it.
GRID = MOVE_GRID


class MoveRefused(Exception):
    """The group cannot be moved as asked, and the message names why.

    One exception for every refusal (unknown designator, ambiguous designator,
    off-grid pose, an attachment this slice cannot take off, a target that is not
    free): the CLI turns it into exit 5 with the message verbatim, because "the
    move was refused" without the reason is a refusal nobody can act on.
    """


@dataclass(frozen=True)
class Part:
    """One part of the group, as the live page states it."""

    designator: str
    primitive_id: str
    x: float
    y: float
    rotation: float
    at: tuple[float, float]


@dataclass(frozen=True)
class WireMove:
    """One wire the move takes off and draws again."""

    primitive_id: str
    net: str
    points_before: tuple[tuple[float, float], ...]
    points_after: tuple[tuple[float, float], ...]
    why: str


@dataclass(frozen=True)
class Attachment:
    """One netlabel/netflag the page reports (700S1).

    ``primitive_id`` is the canvas id a plan has to name; it is empty when the
    geometry dump does not carry one, and then **no decision can be made** for
    it: an attachment the plan cannot name is one it cannot re-check, so it is a
    refusal rather than a row with a blank identity.
    """

    primitive_id: str
    kind: str
    net: str
    at: tuple[float, float]
    rotation: float
    #: 700T3: the wire a V4 ``Attribute + Key=Name`` belongs to. Empty on the old
    #: netlabel/netflag shapes, whose owner is proven by a reported wire point.
    parent_id: str = ""
    #: ``"wire-attr"`` for the V4 wire-carried Name ATTR; empty on primitives.
    carrier: str = ""
    #: The measured flag glyph kind (Power/Ground), preserved across replacement.
    power_kind: str = ""


def attachments(geometry: Any) -> list[Attachment]:
    """Every netlabel/netflag on the page, in the two shapes `sch.geometry` uses.

    A net label is a ``netlabels[]`` row; a net flag is a **component** whose
    ``ComponentType`` is ``netflag``. The flag's net name is read from ``Net``,
    ``Name`` or ``Global Net Name`` — never from ``Designator``, which is the
    glyph name (坑 51) and reading it as the net is how a flag looks like it did
    not land.
    """
    out: list[Attachment] = []
    for entry in (geometry or {}).get("netlabels") or []:
        state = _state_of(entry)
        x, y = _number(state.get("X")), _number(state.get("Y"))
        if x is None or y is None:
            continue
        primitive_id = str(entry.get("primitiveId") or state.get("PrimitiveId") or "")
        # 700T3: V4 carries a wire's name as an **Attribute** row
        # (`PrimitiveType=Attribute, Key=Name, Value=<net>,
        # ParentPrimitiveId=<wire>`), not as a far-end netlabel primitive. The
        # parent is the wire; the displayed net is the **Value**, never `Net`
        # (a wire-carried ATTR has no `Net` field at all). An ATTR without a
        # parent is not a wire-attr and falls through to the old reading.
        parent_id = _text(state.get("ParentPrimitiveId"))
        if _text(state.get("PrimitiveType")) == "Attribute" and parent_id:
            if _text(state.get("Key")) == "Name":
                out.append(Attachment(
                    primitive_id=primitive_id, kind="netlabel",
                    net=_text(state.get("Value")), at=(x, y),
                    rotation=_number(state.get("Rotation")) or 0.0,
                    parent_id=parent_id, carrier="wire-attr",
                ))
            continue
        out.append(Attachment(
            primitive_id=primitive_id,
            kind="netlabel",
            net=(_text(state.get("Net")) or _text(state.get("Text"))),
            at=(x, y), rotation=_number(state.get("Rotation")) or 0.0,
        ))
    for entry in (geometry or {}).get("components") or []:
        state = _state_of(entry)
        if _text(state.get("ComponentType")) != "netflag":
            continue
        x, y = _number(state.get("X")), _number(state.get("Y"))
        if x is None or y is None:
            continue
        net = (_text(state.get("Net")) or _text(state.get("Name"))
               or _text(state.get("Global Net Name")))
        component = state.get("Component") if isinstance(state.get("Component"), dict) else {}
        symbol = state.get("Symbol") if isinstance(state.get("Symbol"), dict) else {}
        glyph = _text(component.get("name")) or _text(symbol.get("name"))
        power_kind = (
            "Power" if glyph.startswith("Power-")
            else "Ground" if glyph.startswith("Ground-")
            else addcomponent.power_flag_kind(net)
        )
        out.append(Attachment(
            primitive_id=str(entry.get("primitiveId") or state.get("PrimitiveId") or ""),
            kind="netflag", net=net, at=(x, y),
            rotation=_number(state.get("Rotation")) or 0.0,
            power_kind=power_kind,
        ))
    return out


def attachment_by_id(geometry: Any, primitive_id: str) -> Attachment | None:
    """The page's one attachment with this canvas id, or ``None`` (700T2).

    The read-back half of an attachment carry: "did it land where the plan put
    it" has to be answered from the page by the same identity ``sch.geometry``
    reports, never from the write's own answer.
    """
    for item in attachments(geometry):
        if item.primitive_id == primitive_id:
            return item
    return None


def attachment_preconditions(plan: Any, *, geometry: Any) -> list[str]:
    """Do the page's attachments still match what this plan measured? (700T2)

    Every row the plan carries is re-read **by canvas id** and compared with the
    four facts it states: ``kind``, displayed ``net``, the ``from_at`` anchor and
    the ``from_rotation`` the move must not change. The anchor additionally has
    to still be one of the plan's ``wireId`` **reported points** — the same
    reading rule 700S1 planned with (a point set repeats and reorders, so
    position in the list proves nothing), so a wire re-drawn around a different
    bend is a stale plan even when the label did not move.

    Empty list = every precondition holds. A non-empty list is a refusal before
    the first write; nothing here repairs or re-plans a stale row.
    """
    page: dict[str, list[Attachment]] = {}
    for item in attachments(geometry):
        page.setdefault(item.primitive_id, []).append(item)
    wires = {segment.primitive_id: segment for segment in patchpin.wire_segments(geometry)}
    problems: list[str] = []
    for op in plan.change.attachment_ops:
        rows = page.get(op.primitive_id) or []
        where = f"{op.kind} {op.primitive_id} ({op.net!r})"
        if not rows:
            problems.append(
                f"the {where} is not on the page any more — the plan's attachment is "
                "gone, so the move cannot keep or carry it"
            )
            continue
        if len(rows) > 1:
            problems.append(
                f"{len(rows)} attachments report the id {op.primitive_id!r} — two "
                "rows with one id cannot be told apart on the read-back"
            )
            continue
        item = rows[0]
        if item.kind != op.kind:
            problems.append(
                f"{op.primitive_id} is a {item.kind!r} on the page but the plan rows a "
                f"{op.kind!r} — kind is part of the attachment's identity"
            )
        if item.net != op.net:
            problems.append(
                f"{op.primitive_id} displays net {item.net!r} but the plan says "
                f"{op.net!r} — 网名是附件身份的一部分，改名即另一个附件"
            )
        if abs(item.rotation - float(op.from_rotation)) > 1e-6:
            problems.append(
                f"{op.primitive_id} is rotated {item.rotation:g}° but the plan measured "
                f"{float(op.from_rotation):g}° — a group move does not re-orient an "
                "attachment"
            )
        if not _same_points(item.at, op.from_at):
            problems.append(
                f"{op.primitive_id} is at {item.at!r} but the plan measured "
                f"{op.from_at!r} — 快照已失效，不接着搬一个被手挪过的附件"
            )
            continue
        segment = wires.get(op.wire_id)
        if segment is None:
            problems.append(
                f"the wire {op.wire_id} the attachment {op.primitive_id} belongs to is "
                "not on the page any more — the plan's precondition is broken"
            )
            continue
        if item.carrier == "wire-attr":
            # 700T3: a wire-carried Name ATTR has no reported point of its own;
            # its ownership is the **parent** the host recorded, and a keep only
            # requires the text to sit somewhere on the wire's actual drawn run —
            # never a far endpoint, never a phantom diagonal.
            if item.parent_id != op.wire_id:
                problems.append(
                    f"{op.primitive_id} belongs to wire {item.parent_id!r} but the "
                    f"plan rows {op.wire_id!r} — the ATTR's parent is its identity"
                )
            if not _point_on_runs(item.at, segment):
                problems.append(
                    f"{op.primitive_id} sits at {op.from_at!r}, which is not on the "
                    f"drawn run of {op.wire_id} — 文字已不在载体线上，keep 保不住"
                )
            continue
        if not any(patchpin.same_point(point, op.from_at) for point in segment.points):
            problems.append(
                f"{op.primitive_id} sits at {op.from_at!r}, which is no longer one of "
                f"the reported points of {op.wire_id} — the wire was re-drawn around it"
            )
    return problems


@dataclass(frozen=True)
class _TouchedWire:
    """A wire that reports at least one group pin, with those pins kept (700S1).

    The reading rule is 037's: "touches a group pin" means the pin is one of the
    wire's **reported points**, never "one of its first/last points" — the host
    reports a point set that repeats and reorders what was drawn around a
    junction, so position in the list says nothing.
    """

    primitive_id: str
    net: str
    points: tuple[tuple[float, float], ...]
    hits: tuple[tuple[tuple[str, str], tuple[float, float]], ...]


def _group_pin_index(
    group: Sequence[Part],
    pins: Mapping[str, Mapping[str, tuple[float, float]]],
) -> dict[tuple[float, float], tuple[str, str]]:
    out: dict[tuple[float, float], tuple[str, str]] = {}
    for part in group:
        for number, point in (pins.get(part.designator) or {}).items():
            out[(round(point[0], 3), round(point[1], 3))] = (part.designator, number)
    return out


def _touched_wires(
    geometry: Any,
    group: Sequence[Part],
    pins: Mapping[str, Mapping[str, tuple[float, float]]],
) -> list[_TouchedWire]:
    """Every wire reporting a group pin, classified as internal or boundary.

    One definition for both the wire planner and the attachment planner, so the
    two cannot disagree about which wires carry a group pin (the disagreement
    would be a decision made for a wire the move never takes off).
    """
    group_pins = _group_pin_index(group, pins)
    out: list[_TouchedWire] = []
    for segment in patchpin.wire_segments(geometry):
        points = [(float(x), float(y)) for x, y in segment.points]
        if not points:
            continue
        hits: list[tuple[tuple[str, str], tuple[float, float]]] = []
        for point in points:
            key = (round(point[0], 3), round(point[1], 3))
            if key in group_pins:
                entry = (group_pins[key], point)
                if entry not in hits:
                    hits.append(entry)
        if hits:
            out.append(_TouchedWire(
                primitive_id=segment.primitive_id, net=segment.net,
                points=tuple(points), hits=tuple(hits),
            ))
    return out


def _far_endpoint(
    points: Sequence[tuple[float, float]], pin_point: tuple[float, float]
) -> tuple[float, float]:
    """The other **endpoint** of a boundary wire (never a more distant bend)."""
    return max(
        (points[0], points[-1]),
        key=lambda item: (item[0] - pin_point[0]) ** 2 + (item[1] - pin_point[1]) ** 2,
    )


def _runs_collinear_at(
    point: tuple[float, float],
    left: tuple[tuple[float, float], tuple[float, float]],
    right: tuple[tuple[float, float], tuple[float, float]],
) -> bool:
    """Do these two axis-aligned runs lie on **one** line through ``point``?"""
    (ax, ay), (bx, by) = left
    (cx, cy), (dx, dy) = right
    vertical_left = abs(ax - bx) <= 1e-6
    vertical_right = abs(cx - dx) <= 1e-6
    if vertical_left != vertical_right:
        return False
    if vertical_left:
        return abs(point[0] - ax) <= 1e-6 and abs(point[0] - cx) <= 1e-6
    return abs(point[1] - ay) <= 1e-6 and abs(point[1] - cy) <= 1e-6


def _internal_tee_points(
    geometry: Any, wire: _TouchedWire,
) -> tuple[tuple[float, float], ...]:
    """Interior points of an **internal** wire an existing same-net run sits on.

    711J: the host exposes no junction primitive here (`sch_PrimitiveJunction`
    is not readable), so "before already carries a T on this wire" is read from
    what it does state: one of the wire's own **vertices**, away from its two
    group pins, lies on another wire's run of the same non-empty net **and the
    two runs are collinear there**. A 90° crossing derives nothing — the editor
    draws no junction for it — so it can never excuse a declared path.

    Only an internal declared path needs this reading: a boundary path's own T
    is the 700AF sibling-vertex relation, judged elsewhere.
    """
    ends = tuple(point for _hit, point in wire.hits)
    all_segments = list(patchpin.wire_segments(geometry))
    own_segment = next(
        (s for s in all_segments if s.primitive_id == wire.primitive_id), None,
    )
    others = [
        segment for segment in all_segments
        if segment.primitive_id != wire.primitive_id
        and segment.net and segment.net == wire.net
    ]
    # LW7-MOVE-NETFLAG: judge T membership on drawn sub-edges (``runs``), never
    # on consecutive ``points`` pairs bridging two separate flat Line runs.
    own_runs = own_segment.runs if own_segment is not None else ()
    out: list[tuple[float, float]] = []
    for point in wire.points:
        if any(patchpin.same_point(point, end) for end in ends):
            continue
        if any(patchpin.same_point(point, known) for known in out):
            continue
        touching = [run for run in own_runs if _on_stub(point, *run)]
        for other in others:
            if not any(
                _on_stub(point, start, end)
                and any(
                    _runs_collinear_at(point, mine, (start, end))
                    for mine in touching
                )
                for start, end in other.runs
            ):
                continue
            out.append(point)
            break
    return tuple(out)


def _ordinary_parts(geometry: Any) -> list[str]:
    """Designators of every ordinary part (a sheet or a net flag is not one)."""
    out: set[str] = set()
    for entry in (geometry or {}).get("components") or []:
        state = _state_of(entry)
        if _text(state.get("ComponentType")).lower() in {"sheet", "netflag"}:
            continue
        other = state.get("OtherProperty")
        name = _text(state.get("Designator")) or _text(
            other.get("Designator") if isinstance(other, dict) else ""
        )
        if not name or name.endswith("?"):
            continue
        out.add(name)
    return sorted(out)


def _on_stub(
    point: tuple[float, float], a: tuple[float, float], b: tuple[float, float]
) -> bool:
    """Does this point lie on the segment a..b (endpoints included)?"""
    cross = (b[0] - a[0]) * (point[1] - a[1]) - (b[1] - a[1]) * (point[0] - a[0])
    if abs(cross) > 1e-6:
        return False
    return (
        min(a[0], b[0]) - 1e-6 <= point[0] <= max(a[0], b[0]) + 1e-6
        and min(a[1], b[1]) - 1e-6 <= point[1] <= max(a[1], b[1]) + 1e-6
    )


def _wires_at(geometry: Any, point: tuple[float, float], wire_id: str) -> list[str]:
    """Ids of the **other** wires reporting this exact point."""
    out: list[str] = []
    for segment in patchpin.wire_segments(geometry):
        if segment.primitive_id == wire_id:
            continue
        if any(patchpin.same_point(item, point) for item in segment.points):
            out.append(segment.primitive_id)
    return out


def _stub_offenders(
    geometry: Any,
    group: Sequence[Part],
    pins: Mapping[str, Mapping[str, tuple[float, float]]],
    page_pins: Mapping[str, Mapping[str, tuple[float, float]]],
    *,
    wire_id: str,
    pin_point: tuple[float, float],
    attach_at: tuple[float, float],
    attachment_id: str,
    pin_owner: tuple[str, str],
) -> list[str]:
    """Everything other than the one group pin that sits on the stub (700S1).

    A two-point point table has no interior *reported* points, but a pin, a body
    origin, another attachment or another wire's vertex can still lie on the
    straight leg between the two ends — and a stub that is translated would
    leave it behind. This is where "no other pin / bend / T / second attachment"
    is actually proven, from the pins the caller supplied plus what the page
    itself reports.
    """
    offenders: list[str] = []

    def judge(point: tuple[float, float], what: str, owner: tuple[str, str] | None = None) -> None:
        if owner == pin_owner:
            return
        if _on_stub(point, pin_point, attach_at):
            text = f"{what} at ({point[0]:g}, {point[1]:g})"
            if text not in offenders:
                offenders.append(text)

    seen: set[tuple[str, str]] = set()
    for designator, table in (page_pins or {}).items():
        for number, point in (table or {}).items():
            key = (designator, number)
            if key in seen:
                continue
            seen.add(key)
            judge(point, f"pin {designator}.{number}", key)
    group_ids = {item.primitive_id for item in group}
    for entry in (geometry or {}).get("components") or []:
        state = _state_of(entry)
        primitive_id = str(entry.get("primitiveId") or "")
        if primitive_id in group_ids or primitive_id == attachment_id:
            continue
        x, y = _number(state.get("X")), _number(state.get("Y"))
        if x is None or y is None:
            continue
        kind = _text(state.get("ComponentType")) or "component"
        name = _text(state.get("Designator")) or _text(state.get("Net")) or kind
        judge((x, y), f"{kind} {name}")
    for entry in (geometry or {}).get("netlabels") or []:
        state = _state_of(entry)
        if str(entry.get("primitiveId") or state.get("PrimitiveId") or "") == attachment_id:
            continue
        x, y = _number(state.get("X")), _number(state.get("Y"))
        if x is None or y is None:
            continue
        judge((x, y), f"netlabel {_text(state.get('Net')) or 'label'}")
    for segment in patchpin.wire_segments(geometry):
        if segment.primitive_id == wire_id:
            continue
        for item in segment.points:
            judge((float(item[0]), float(item[1])), f"wire {segment.primitive_id}")
    return offenders


def plan_attachments(
    geometry: Any,
    group: Sequence[Part],
    pins: Mapping[str, Mapping[str, tuple[float, float]]],
    dx: float,
    dy: float,
    decisions: Mapping[str, str],
    *,
    page_pins: Mapping[str, Mapping[str, tuple[float, float]]] | None = None,
    to_rotation: float | None = None,
    targets: Mapping[str, tuple[float, float]] | None = None,
) -> list[PlanAttachmentOp]:
    """The attachment plan for one group move, reusing the 700R row (700S1).

    ``decisions`` is ``{attachmentPrimitiveId: "keep"|"move-with-group"}`` — the
    **agent decides the fate, never the coordinates**. Every attachment that sits
    on a wire this move takes off needs exactly one decision; a missing, extra,
    unknown or empty one is a named refusal. The two shapes this build can honour:

    * ``keep`` — a boundary wire (exactly one group pin) carrying exactly one
      known attachment at the wire's **far endpoint**, not on the pin, a bend or
      a T; a ``netflag`` (non-``wire-attr``) may also be kept at another reported
      vertex of the wire (not on the moved pin and not at a junction), and the
      redraw is routed through that fixed anchor. The attachment does not move;
    * ``move-with-group`` — a boundary **straight stub of exactly two reported
      points**, one end the unique group pin and the other the unique attachment,
      with nothing else on the leg. ``page_pins`` must cover every ordinary part
      on the page (a sheet or a net flag is not a part) so that "no non-moving
      pin sits on this stub" is a proof and not a hope; a missing part is named.

    The row states identity (id, wire, kind, net), the pose it measured and the
    pose it must hold afterwards; nothing here invents a coordinate or searches
    for one.
    """
    if not isinstance(decisions, Mapping):
        raise MoveRefused(
            "decisions must be a mapping {attachmentPrimitiveId: 'keep'|"
            "'move-with-group'} — the agent decides the fate, never the coordinates"
        )
    wanted: dict[str, str] = {}
    for key, action in decisions.items():
        if not isinstance(key, str) or not key.strip():
            raise MoveRefused(
                f"an attachment decision is keyed {key!r} — a decision is keyed by the "
                "attachment's canvas primitiveId, and an empty id cannot be re-checked"
            )
        if not isinstance(action, str) or action not in ATTACHMENT_OP_ACTIONS:
            raise MoveRefused(
                f"the decision for {key!r} is {action!r}; this build reads "
                f"{', '.join(ATTACHMENT_OP_ACTIONS)} only — 动作是封闭词表，不猜"
            )
        wanted[key.strip()] = action

    # 700AB: `move-to` is the one action that states a **coordinate**, so it
    # arrives through its own table and the two are judged as a pair: every
    # move-to decision has exactly one target, and a target for any other
    # decision is a row that would move something nobody decided to move.
    target_rows: dict[str, tuple[float, float]] = {}
    if targets is not None:
        if not isinstance(targets, Mapping):
            raise MoveRefused(
                "attachmentTargets must be a mapping {attachmentPrimitiveId: "
                f"[x, y]}}, got {type(targets).__name__}"
            )
        for key, point in targets.items():
            if not isinstance(key, str) or not key.strip():
                raise MoveRefused(
                    f"an attachment target is keyed {key!r} — a target is "
                    "keyed by the attachment's canvas primitiveId"
                )
            clean = key.strip()
            if clean not in wanted:
                raise MoveRefused(
                    f"attachmentTargets names {clean!r}, which has no "
                    "attachment decision — 目标与决策必须一一对应"
                )
            if wanted[clean] != "move-to":
                raise MoveRefused(
                    f"attachmentTargets names {clean!r} whose decision is "
                    f"{wanted[clean]!r} — only a move-to decision states a "
                    "target coordinate; keep / move-with-group 的目标由合同"
                    "自己决定"
                )
            target_rows[clean] = _declared_target(clean, point)
    for key, action in wanted.items():
        if action == "move-to" and key not in target_rows:
            raise MoveRefused(
                f"the decision for {key!r} is 'move-to' but "
                "attachmentTargets states no point for it — move-to 的目标必须"
                "由 agent 显式给出，执行器不猜"
            )

    group = list(group)
    repose = _repose_rotation(geometry, group, to_rotation)
    if repose is not None:
        carried = sorted(
            key for key, action in wanted.items()
            if action not in ("keep", "move-to")
        )
        if carried:
            raise MoveRefused(
                "a v2 re-orientation only keeps attachments — "
                + ", ".join(repr(item) for item in carried)
                + " says move-with-group, and an attachment travelling with a "
                "rotating part is a pose this build has not measured"
            )
    wires = _touched_wires(geometry, group, pins)
    for wire in wires:
        if len(wire.hits) > 2:
            raise MoveRefused(
                f"the wire {wire.primitive_id} reports {len(wire.hits)} group pins on "
                "one primitive ("
                + ", ".join(f"{name}.{number}" for (name, number), _point in wire.hits)
                + ") — v1 不猜：把这条线拆成一条一段再移动"
            )
    touched = {wire.primitive_id for wire in wires}
    by_id = {wire.primitive_id: wire for wire in wires}

    page = attachments(geometry)
    all_segments = patchpin.wire_segments(geometry)
    carriers: dict[int, list[str]] = {}
    for index, item in enumerate(page):
        if item.carrier == "wire-attr":
            # 700T3: the host's ParentPrimitiveId **is** the ownership proof; the
            # text sits in the middle of the run, not on a reported point, so a
            # coordinate carrier search would find nothing (or, worse, a
            # different wire crossing the text box).
            carriers[index] = [item.parent_id] if item.parent_id else []
        else:
            carriers[index] = [
                segment.primitive_id
                for segment in all_segments
                if any(patchpin.same_point(point, item.at) for point in segment.points)
            ]

    expected: list[tuple[int, _TouchedWire]] = []
    seen_ids: set[str] = set()
    for index, item in enumerate(page):
        ids = carriers[index]
        if not any(wire_id in touched for wire_id in ids):
            continue
        where = (
            f"{item.kind} {item.primitive_id} at ({item.at[0]:g}, {item.at[1]:g})"
            if item.primitive_id
            else f"{item.kind} at ({item.at[0]:g}, {item.at[1]:g})"
        )
        if not item.primitive_id:
            raise MoveRefused(
                f"{where} has no canvas primitiveId in this geometry dump — 附件无稳定 id "
                "就无法被计划、被决定或被回读，拒绝而不是写一行空白身份"
            )
        if item.kind not in ATTACHMENT_OP_KINDS:
            raise MoveRefused(
                f"{where} is a {item.kind!r}; this build plans "
                f"{', '.join(ATTACHMENT_OP_KINDS)} only"
            )
        if not item.net:
            raise MoveRefused(
                f"{where} displays no net name — 网名是附件身份的一部分，没有名字的"
                "附件不是计划测量的那一个"
            )
        if item.primitive_id in seen_ids:
            raise MoveRefused(
                f"{where} shares its canvas id {item.primitive_id!r} with another "
                "attachment — two rows with one id would fight over where it lands"
            )
        seen_ids.add(item.primitive_id)
        if len(ids) > 1:
            raise MoveRefused(
                f"{where} sits on {len(ids)} wires ({', '.join(sorted(ids))}) — 一条附件"
                "只能归一条 wire，否则重画后它到底跟着谁无法判定"
            )
        expected.append((index, by_id[ids[0]]))

    per_wire: dict[str, list[int]] = {}
    for index, wire in expected:
        per_wire.setdefault(wire.primitive_id, []).append(index)

    expected_ids = sorted(page[index].primitive_id for index, _wire in expected)
    missing = [item for item in expected_ids if item not in wanted]
    if missing:
        raise MoveRefused(
            "no decision for "
            + ", ".join(repr(item) for item in missing)
            + " — every attachment on a wire this move takes off has to be decided "
            "(keep / move-with-group); 缺决策就是让执行器替 agent 猜"
        )
    extra = [item for item in wanted if item not in set(expected_ids)]
    if extra:
        raise MoveRefused(
            "the decision names "
            + ", ".join(repr(item) for item in extra)
            + ", which is not an attachment on a wire this move takes off — "
            "多余/未知的决策不猜（附件不在移动范围内，或 id 根本不存在）"
        )

    seg_by_id = {s.primitive_id: s for s in all_segments}
    ops: list[PlanAttachmentOp] = []
    for index, wire in sorted(expected, key=lambda pair: page[pair[0]].primitive_id):
        item = page[index]
        action = wanted[item.primitive_id]
        where = f"{item.kind} {item.primitive_id} ({item.net!r})"
        if len(wire.hits) != 1:
            raise MoveRefused(
                f"the wire {wire.primitive_id} is internal (both ends on group pins) "
                f"but carries {where} — 内部线整体平移，附件没有固定锚点可以留，也不"
                "在两端点之一上"
            )
        same_wire = per_wire.get(wire.primitive_id) or []
        if len(same_wire) > 1:
            raise MoveRefused(
                f"the wire {wire.primitive_id} carries {len(same_wire)} attachments ("
                + ", ".join(page[i].primitive_id for i in sorted(same_wire))
                + ") — 一线多附件不猜：一次移动只能决定一个附件的去向"
            )
        (pin_name, pin_number), pin_point = wire.hits[0]
        points = list(wire.points)
        if action == "keep":
            if item.carrier == "wire-attr":
                # 700T3: the text is a **center** label on the wire, not a
                # far-end primitive. A keep only requires it to lie on the run
                # the redraw will actually draw (the drawn-segment reading, not
                # the reported point list and never a phantom diagonal).
                if not _point_on_runs(item.at, seg_by_id.get(wire.primitive_id, points)):
                    raise MoveRefused(
                        f"{where} sits at ({item.at[0]:g}, {item.at[1]:g}), which is "
                        f"not on the drawn run of {wire.primitive_id} — wire-attr keep "
                        "只保留真正贴着载体的文字；弯折外的文字保不住"
                    )
                at_attachment = _wires_at(geometry, item.at, wire.primitive_id)
                if at_attachment:
                    raise MoveRefused(
                        f"{where} sits at a junction with "
                        f"{', '.join(sorted(at_attachment))} — T 上不是单一载体，keep 保不住"
                    )
                ops.append(PlanAttachmentOp(
                    primitive_id=item.primitive_id, wire_id=wire.primitive_id,
                    kind=item.kind, net=item.net, action="keep",
                    from_at=item.at, from_rotation=item.rotation, to_at=item.at,
                    move_version=1,
                ))
                continue
            if item.kind == "netflag":
                # LW7-MOVE-NETFLAG: a netflag keep leaves the flag primitive
                # untouched on the canvas (no delete / place_power, same id) and
                # obliges plan_wires to thread this fixed anchor into the redraw.
                # Unlike netlabel keep it need not be the far endpoint — any
                # reported vertex other than the moved pin itself works because
                # the redraw is guaranteed to pass through it.
                if not any(patchpin.same_point(p, item.at) for p in points):
                    raise MoveRefused(
                        f"{where} sits at ({item.at[0]:g}, {item.at[1]:g}), which is "
                        f"no reported point of {wire.primitive_id} — netflag keep "
                        "只能保留在原线 reported point 上"
                    )
                if patchpin.same_point(item.at, pin_point):
                    raise MoveRefused(
                        f"{where} sits directly on {pin_name}.{pin_number} — 旗直接"
                        "压在移动脚上时 keep 会把它留在旧脚位；直 stub 请用 "
                        "move-with-group"
                    )
                at_attachment = _wires_at(geometry, item.at, wire.primitive_id)
                if at_attachment:
                    raise MoveRefused(
                        f"{where} sits at a junction with "
                        + ", ".join(sorted(at_attachment))
                        + " — T 上的附件不是这条线独有的，keep 保留它会把两条线接在一起"
                    )
                ops.append(PlanAttachmentOp(
                    primitive_id=item.primitive_id, wire_id=wire.primitive_id,
                    kind=item.kind, net=item.net, action="keep",
                    from_at=item.at, from_rotation=item.rotation, to_at=item.at,
                    move_version=1,
                ))
                continue
            far = _far_endpoint(points, pin_point)
            if patchpin.same_point(far, pin_point):
                raise MoveRefused(
                    f"the wire {wire.primitive_id} on {pin_name}.{pin_number} reports no "
                    f"other endpoint, so {where} has nowhere to be kept — v1 不猜"
                )
            if not patchpin.same_point(item.at, far):
                raise MoveRefused(
                    f"{where} sits at ({item.at[0]:g}, {item.at[1]:g}) but the wire's far "
                    f"endpoint is ({far[0]:g}, {far[1]:g}) — keep 只能保留在原 far "
                    "endpoint；bend / T 上的附件重画后不在原处，不能算 keep"
                )
            if not (
                patchpin.same_point(points[0], item.at)
                or patchpin.same_point(points[-1], item.at)
            ):
                raise MoveRefused(
                    f"{where} is not one of the wire's two reported ends — 它在一个弯折"
                    "或 T 上，重画不经过那里，keep 保不住"
                )
            at_attachment = _wires_at(geometry, item.at, wire.primitive_id)
            if at_attachment:
                raise MoveRefused(
                    f"{where} sits at a junction with {', '.join(sorted(at_attachment))} "
                    "— T 上的附件不是这条线独有的，keep 保留它会把两条线接在一起"
                )
            ops.append(PlanAttachmentOp(
                primitive_id=item.primitive_id, wire_id=wire.primitive_id,
                kind=item.kind, net=item.net, action="keep",
                from_at=item.at, from_rotation=item.rotation, to_at=item.at,
                move_version=1,
            ))
            continue
        if action == "move-to":
            # 700AB: the one action that states a target. It only ever moves a
            # **netlabel** that already sits on the wire's far endpoint: the
            # name keeps its id, net and rotation, the wire is redrawn to the
            # new point, and nothing here searches for a safe place.
            if item.kind != "netlabel":
                raise MoveRefused(
                    f"{where} is a {item.kind!r}; move-to 只允许 netlabel —— "
                    "旗标是自己的符号，本批不支持"
                )
            if item.carrier == "wire-attr":
                raise MoveRefused(
                    f"{where} is a wire-carried Name ATTR; move-to 第一版具名"
                    "拒绝 — 文字没有独立 primitive 可以平移"
                )
            if patchpin.same_point(item.at, pin_point):
                raise MoveRefused(
                    f"{where} sits directly on {pin_name}.{pin_number} — 直接脚"
                    "附件不能 move-to：它没有导线可以重画到新目标"
                )
            far = _far_endpoint(points, pin_point)
            if not patchpin.same_point(item.at, far):
                raise MoveRefused(
                    f"{where} sits at ({item.at[0]:g}, {item.at[1]:g}) but the "
                    f"wire's far endpoint is ({far[0]:g}, {far[1]:g}) — "
                    "move-to 只移动原 far endpoint 上的标签；弯折/T 上的标签"
                    "不在重画终点"
                )
            at_attachment = _wires_at(geometry, item.at, wire.primitive_id)
            if at_attachment:
                raise MoveRefused(
                    f"{where} sits at a junction with "
                    f"{", ".join(sorted(at_attachment))} — T 上的标签移走后"
                    "两条线仍相接，身份就不再是计划测量的那一个"
                )
            target = target_rows[item.primitive_id]
            if patchpin.same_point(target, item.at):
                raise MoveRefused(
                    f"the move-to target for {where} is its own point "
                    f"({target[0]:g}, {target[1]:g}) — 目标必须与现状不同"
                )
            ops.append(PlanAttachmentOp(
                primitive_id=item.primitive_id, wire_id=wire.primitive_id,
                kind=item.kind, net=item.net, action="move-to",
                from_at=item.at, from_rotation=item.rotation, to_at=target,
                move_version=2,
            ))
            continue
        # move-with-group
        if item.carrier == "wire-attr":
            raise MoveRefused(
                f"{where} is a wire-carried Name ATTR; move-with-group 第一版具名拒绝 — "
                "文字没有独立 primitive 可以平移，本批只实现 keep"
            )
        if len(points) != 2:
            raise MoveRefused(
                f"the wire {wire.primitive_id} reports {len(points)} points; "
                "move-with-group 只接受点表恰好两点的直线 stub —— 有弯折、T 或重复点"
                "时整条线的两端不全是「唯一 group pin + 唯一附件」，不猜"
            )
        if patchpin.same_point(points[0], points[1]):
            raise MoveRefused(
                f"the wire {wire.primitive_id} reports the same point twice "
                f"({points[0][0]:g}, {points[0][1]:g}) — 这不是一段 stub，点表重复"
            )
        if not (
            patchpin.same_point(points[0], pin_point)
            or patchpin.same_point(points[1], pin_point)
        ):
            raise MoveRefused(
                f"the wire {wire.primitive_id} does not report the group pin "
                f"{pin_name}.{pin_number} as one of its two points — 点表重排/没接在脚上"
            )
        other = points[1] if patchpin.same_point(points[0], pin_point) else points[0]
        if not patchpin.same_point(other, item.at):
            raise MoveRefused(
                f"{where} is at ({item.at[0]:g}, {item.at[1]:g}) but the stub's other end "
                f"is ({other[0]:g}, {other[1]:g}) — stub 另一端必须就是这一个附件，"
                "有第二个点即不是直 stub"
            )
        if not (points[0][0] == points[1][0] or points[0][1] == points[1][1]):
            raise MoveRefused(
                f"the wire {wire.primitive_id} is not axis-aligned "
                f"({points[0][0]:g},{points[0][1]:g}) → ({points[1][0]:g},"
                f"{points[1][1]:g}) — 斜线在宿主上画不出来，也不是直 stub"
            )
        at_attachment = _wires_at(geometry, item.at, wire.primitive_id)
        if at_attachment:
            raise MoveRefused(
                f"{where} sits at a junction with {', '.join(sorted(at_attachment))} — "
                "附件点上有 T，stub 平移后另一条线仍留在旧点，连接就断了"
            )
        if page_pins is None:
            raise MoveRefused(
                f"move-with-group for {where} needs page_pins covering every ordinary "
                "part — 不给出页面全部普通 part 的 pin，就无法证明这段 stub 上没有"
                "别的（不移动的）脚"
            )
        if not isinstance(page_pins, Mapping):
            raise MoveRefused(
                "page_pins must be a mapping {designator: {pin: point}} "
                f"({type(page_pins).__name__} given)"
            )
        uncovered = [
            name for name in _ordinary_parts(geometry)
            if not isinstance(page_pins.get(name), Mapping) or not page_pins.get(name)
        ]
        if uncovered:
            raise MoveRefused(
                "page_pins is missing the pin data of "
                + ", ".join(uncovered)
                + " — 缺任何一个普通 part 的 pin，就没法证明 stub 上没有它的脚"
            )
        offenders = _stub_offenders(
            geometry, group, pins, page_pins,
            wire_id=wire.primitive_id, pin_point=pin_point, attach_at=item.at,
            attachment_id=item.primitive_id,
            pin_owner=(pin_name, pin_number),
        )
        if offenders:
            raise MoveRefused(
                f"the stub {wire.primitive_id} carrying {where} has other things on it: "
                + "; ".join(offenders)
                + " — 直 stub 平移会把这些留在旧位置（其它脚 / 弯折 / T / 第二个附件），"
                "v1 不猜"
            )
        ops.append(PlanAttachmentOp(
            primitive_id=item.primitive_id, wire_id=wire.primitive_id,
            kind=item.kind, net=item.net, action="move-with-group",
            from_at=item.at, from_rotation=item.rotation,
            to_at=(item.at[0] + dx, item.at[1] + dy),
            move_version=1,
        ))
    return ops


def _declared_target(
    primitive_id: str, point: Any,
) -> tuple[float, float]:
    """One `move-to` target: two finite numbers on the 5-unit grid (700AB)."""
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise MoveRefused(
            f"attachmentTargets[{primitive_id!r}] is {point!r}, not an [x, y] pair"
        )
    x, y = point
    if (
        isinstance(x, bool) or isinstance(y, bool)
        or not isinstance(x, (int, float)) or not isinstance(y, (int, float))
        or not math.isfinite(float(x)) or not math.isfinite(float(y))
    ):
        raise MoveRefused(
            f"attachmentTargets[{primitive_id!r}] is {point!r} — a target is two "
            "finite numbers"
        )
    for axis, value in (("x", float(x)), ("y", float(y))):
        if not on_grid(value):
            raise MoveRefused(
                f"attachmentTargets[{primitive_id!r}].{axis} is {value:g}, not a "
                f"multiple of the {GRID:g}-unit grid — 目标落在网格外就接不上"
            )
    return (float(x), float(y))


def _same_points(
    a: tuple[float, float] | None, b: tuple[float, float] | None
) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return patchpin.same_point(a, b)


def _same_wire_points(
    measured: Sequence[tuple[float, float]],
    actual: Sequence[tuple[float, float]],
) -> bool:
    """Exact ordered points, or a whole two-point wire read end-for-end.

    The host commonly returns a two-point wire reversed; that is the same drawn
    segment, not the reordered/junction point set 037 refuses to replay. Three or
    more points still require the exact order, so no phantom path is accepted.
    """
    if len(measured) != len(actual):
        return False
    if all(_same_points(measured[index], actual[index]) for index in range(len(measured))):
        return True
    return len(measured) == 2 and all(
        _same_points(measured[index], actual[1 - index]) for index in range(2)
    )


def _verify_attachment_ops(
    geometry: Any,
    group: Sequence[Part],
    pins: Mapping[str, Mapping[str, tuple[float, float]]],
    dx: float,
    dy: float,
    supplied: Sequence[PlanAttachmentOp],
    page_pins: Mapping[str, Mapping[str, tuple[float, float]]] | None,
) -> list[PlanAttachmentOp]:
    """Prove the supplied rows are the rows this geometry produces (700S1).

    The caller may hand ``plan_wires`` any rows it likes; they are **input, not
    authority**. The expected set is re-derived from the current geometry, group,
    pins and the actions the rows name — through the same :func:`plan_attachments`
    that a caller would have used — and every supplied row must equal its
    re-derived counterpart field by field. A row for an attachment that is not
    on a taken-off wire, a row whose topology the geometry no longer supports, or
    a row with the right id and wrong coordinates all fail here. So a hand-made
    "legal-looking" row cannot skip the other-pin / T / page_pins checks: those
    live in :func:`plan_attachments`, which is what produced the expected row.
    """
    rows = list(supplied)
    seen: set[str] = set()
    for index, item in enumerate(rows):
        if not isinstance(item, PlanAttachmentOp):
            raise MoveRefused(
                f"attachment_ops[{index}] is a {type(item).__name__}, not a "
                "PlanAttachmentOp — 附件行复用 700R 合同，不另造第二套行"
            )
        if isinstance(item.move_version, bool) or not isinstance(item.move_version, int):
            raise MoveRefused(
                f"attachment_ops {item.primitive_id}.moveVersion is "
                f"{item.move_version!r} — expected the integer 1 for keep / "
                "move-with-group or the integer 2 for move-to, not a float or a string"
            )
        if not isinstance(item.primitive_id, str) or not item.primitive_id.strip():
            raise MoveRefused(
                f"attachment_ops[{index}].primitiveId is empty — 一行附件必须点名它是哪一个"
            )
        if item.primitive_id in seen:
            raise MoveRefused(
                f"attachment_ops lists {item.primitive_id!r} twice — 一个附件一行"
            )
        seen.add(item.primitive_id)
    targets = {
        item.primitive_id: (float(item.to_at[0]), float(item.to_at[1]))
        for item in rows
        if item.action == "move-to" and item.to_at is not None
    }
    expected = plan_attachments(
        geometry, group, pins, dx, dy,
        {item.primitive_id: item.action for item in rows},
        page_pins=page_pins,
        targets=targets or None,
    )
    expected_by_id = {item.primitive_id: item for item in expected}
    for item in rows:
        want = expected_by_id.get(item.primitive_id)
        if want is None:
            raise MoveRefused(
                f"attachment_ops names {item.primitive_id!r}, which is not an attachment "
                "the current geometry puts on a wire this move takes off — 手造的附件行"
                "不能绕过拓扑、身份或覆盖检查"
            )
        for field in ("wire_id", "kind", "net", "action"):
            mine = getattr(item, field)
            theirs = getattr(want, field)
            if str(mine) != str(theirs):
                raise MoveRefused(
                    f"attachment_ops {item.primitive_id}.{field} is {mine!r} but the "
                    f"current geometry re-derives {theirs!r} — 传入的行必须与按当前 "
                    "geometry 重新计算的结果逐项相等"
                )
        if item.move_version != want.move_version:
            raise MoveRefused(
                f"attachment_ops {item.primitive_id}.moveVersion is "
                f"{item.move_version!r} but the current geometry re-derives "
                f"{want.move_version!r} — a move-to row is version 2, keep and "
                "move-with-group are version 1"
            )
        if abs(float(item.from_rotation) - float(want.from_rotation)) > 1e-6:
            raise MoveRefused(
                f"attachment_ops {item.primitive_id}.from_rotation is "
                f"{item.from_rotation!r} but the geometry re-derives "
                f"{want.from_rotation!r} — 附件不重定姿态"
            )
        for field in ("from_at", "to_at"):
            if not _same_points(getattr(item, field), getattr(want, field)):
                raise MoveRefused(
                    f"attachment_ops {item.primitive_id}.{field} is "
                    f"{getattr(item, field)!r} but the current geometry re-derives "
                    f"{getattr(want, field)!r} — 手造坐标不能替换附件的实际位置或"
                    "它的 delta 平移"
                )
    return expected


def _state_of(entry: Any) -> dict[str, Any]:
    state = (entry or {}).get("state") if isinstance(entry, dict) else None
    return state if isinstance(state, dict) else {}


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


#: 700V2: the quarter turns a v2 re-orientation may state (LayoutPlan/file angles).
_REPOSE_ANGLES: tuple[float, ...] = (0.0, 90.0, 180.0, 270.0)


def _repose_angle(value: Any, what: str) -> float:
    """One file angle: a finite number of whole 90° steps (700V2)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise MoveRefused(
            f"{what} must be a finite number of degrees, got {value!r} — a bool is "
            "not an angle and a string is not a pose"
        )
    number = float(value)
    if not math.isfinite(number):
        raise MoveRefused(f"{what} must be finite, got {value!r}")
    normalised = number % 360.0
    if abs(normalised - round(normalised / 90.0) * 90.0) > 1e-6:
        raise MoveRefused(
            f"{what} is {number:g}°, which is not a multiple of 90° — a v2 move "
            "re-orients a part by a quarter turn only"
        )
    return normalised


def _mirrored(geometry: Any, designator: str) -> bool:
    """Is the page component with this designator mirrored? (700V2 guard)"""
    for entry in (geometry or {}).get("components") or []:
        state = _state_of(entry)
        other = state.get("OtherProperty")
        name = _text(state.get("Designator")) or _text(
            other.get("Designator") if isinstance(other, dict) else ""
        )
        if name == designator:
            return bool(state.get("Mirror"))
    return False


def _repose_rotation(
    geometry: Any,
    group: Sequence[Part],
    to_rotation: float | None,
) -> tuple[Part, float] | None:
    """The v2 rotation a planner call carries, or ``None`` for the v1 path.

    Re-orienting is one **unmirrored** part by a quarter turn (700V2's public
    slice). Anything else is a named refusal here, before a coordinate is
    produced: a mirrored pose has no measured projection, and a multi-part
    repose is not the contract this build states.
    """
    if to_rotation is None:
        return None
    if len(group) != 1:
        raise MoveRefused(
            f"a v2 re-orientation names {len(group)} parts — this build rotates "
            "exactly one unmirrored part; a multi-part repose is not supported"
        )
    part = group[0]
    if _mirrored(geometry, part.designator):
        raise MoveRefused(
            f"{part.designator} is mirrored — a v2 move re-orients an unmirrored "
            "part only; the mirrored projection has no measured contract"
        )
    target = _repose_angle(to_rotation, "to_rotation")
    current = _repose_angle(part.rotation, f"{part.designator}'s rotation")
    if abs(target - current) < 1e-6:
        raise MoveRefused(
            f"{part.designator} is already at {current:g}° — a v2 row that wants "
            f"{target:g}° does not rotate it, so it is not a re-orientation"
        )
    return part, target - current


def _repose_point(
    point: tuple[float, float],
    origin: tuple[float, float],
    delta_rotation: float,
    dx: float,
    dy: float,
) -> tuple[float, float]:
    """One page point: rotate about the part origin, then translate (700V2).

    The rotation is ``core.geometry.transform_point`` itself — the file's own
    CCW convention, the same call the parser and the readability reader use —
    never a second matrix. The origin travels by the row's ``dx/dy``; the
    rotation moves only the offset from it.
    """
    return transform_point(
        point[0] - origin[0], point[1] - origin[1],
        rotation=delta_rotation, mirror=False,
        ox=origin[0] + dx, oy=origin[1] + dy,
    )


def _repose_box(
    box: Sequence[float],
    origin: tuple[float, float],
    delta_rotation: float,
    dx: float,
    dy: float,
) -> tuple[float, float, float, float]:
    """A box under the same rigid transform: four corners, axis-aligned bound."""
    min_x, min_y, max_x, max_y = box
    corners = [
        _repose_point(point, origin, delta_rotation, dx, dy)
        for point in (
            (min_x, min_y), (min_x, max_y), (max_x, min_y), (max_x, max_y),
        )
    ]
    xs = [point[0] for point in corners]
    ys = [point[1] for point in corners]
    return (min(xs), min(ys), max(xs), max(ys))


def _boxes_overlap(
    a: Sequence[float], b: Sequence[float], clearance: float = 0.0,
) -> bool:
    """Do two axis-aligned boxes (grown by ``clearance``) overlap?"""
    return not (
        a[2] + clearance < b[0] or b[2] + clearance < a[0]
        or a[3] + clearance < b[1] or b[3] + clearance < a[1]
    )


def _geometry_box(
    geometry: Any, primitive_id: str,
) -> tuple[float, float, float, float] | None:
    """One component's own body box from ``sch.geometry``'s ``bboxes`` map."""
    raw = (geometry or {}).get("bboxes") if isinstance(geometry, dict) else None
    box = raw.get(primitive_id) if isinstance(raw, dict) else None
    if not isinstance(box, dict):
        return None
    values = [box.get(key) for key in ("minX", "minY", "maxX", "maxY")]
    if any(
        isinstance(value, bool) or not isinstance(value, (int, float))
        for value in values
    ):
        return None
    return tuple(float(value) for value in values)  # type: ignore[return-value]


def on_grid(value: float, grid: float = GRID) -> bool:
    """Is this coordinate a whole number of grid steps?

    A non-finite coordinate, a non-finite grid or a non-positive grid is not: the
    plain division used to answer with ``ValueError`` (NaN), ``OverflowError``
    (inf) or ``ZeroDivisionError`` (zero grid), and a maths exception is not the
    named refusal this module promises (570-D4).
    """
    if not math.isfinite(value) or not math.isfinite(grid) or grid <= 0:
        return False
    return abs(round(value / grid) * grid - value) <= 1e-6


def poses(geometry: Any) -> dict[str, Part]:
    """``designator -> Part`` from a `sch.geometry` dump.

    Read the same way the rest of the harness reads a page (029's
    `component_origins`, plus the rotation this slice has to re-check): a part
    whose designator ends in ``?`` has not been numbered yet and is not a part of
    any group.
    """
    found: dict[str, Part] = {}
    for entry in (geometry or {}).get("components") or []:
        state = _state_of(entry)
        name = _text(state.get("Designator")) or _text(
            (state.get("OtherProperty") or {}).get("Designator")
            if isinstance(state.get("OtherProperty"), dict)
            else ""
        )
        x, y = _number(state.get("X")), _number(state.get("Y"))
        if not name or name.endswith("?") or x is None or y is None:
            continue
        found.setdefault(name, Part(
            designator=name,
            primitive_id=str(entry.get("primitiveId") or state.get("PrimitiveId") or ""),
            x=x, y=y, rotation=_number(state.get("Rotation")) or 0.0, at=(x, y),
        ))
    return found


def matching(geometry: Any, designator: str) -> int:
    """How many primitives on this page carry that designator (011c's CONN-1)."""
    wanted = designator.strip().upper()
    count = 0
    for entry in (geometry or {}).get("components") or []:
        state = _state_of(entry)
        name = _text(state.get("Designator")) or _text(
            (state.get("OtherProperty") or {}).get("Designator")
            if isinstance(state.get("OtherProperty"), dict)
            else ""
        )
        if name.upper() == wanted:
            count += 1
    return count


def resolve_group(
    geometry: Any,
    designators: Sequence[str],
    pins_by_designator: Mapping[str, Mapping[str, tuple[float, float]]],
) -> list[Part]:
    """The parts the caller named, or a refusal that says which one failed.

    Three ways to fail and each is named: the designator is not on the page, it is
    there **twice** (one designator, two parts — "the two U3s" is a real board
    state, 011c's CONN-1), or it is there but reports no pins (a sheet frame or a
    text primitive is not a part, and a group of non-parts is not a block).
    """
    page = poses(geometry)
    group: list[Part] = []
    for name in designators:
        seen = matching(geometry, name)
        if seen > 1:
            raise MoveRefused(
                f"{name} is on the page {seen} times — one designator, two parts is "
                "ambiguity, and a move has to name parts it can tell apart (011c's CONN-1)"
            )
        part = page.get(name)
        if part is None:
            raise MoveRefused(
                f"{name} is not on the focused page ({len(page)} designators there) — "
                "a group has to name parts that exist"
            )
        if not part.primitive_id:
            raise MoveRefused(f"{name} has no canvas id in this geometry dump")
        if not pins_by_designator.get(name):
            raise MoveRefused(
                f"{name} reports no pins, so it is not a part this slice can move "
                "(a sheet frame or a text primitive is not a block)"
            )
        group.append(part)
    return group


def check_grid(group: Sequence[Part], dx: float, dy: float) -> None:
    """Refuse a delta (or a current pose) that is off the grid (037 §一)."""
    if not on_grid(dx) or not on_grid(dy):
        raise MoveRefused(
            f"the delta ({dx:g}, {dy:g}) is not a multiple of the {GRID:g}-unit grid — "
            "网格歪了线就再也接不上：移动后的脚不在网格上，重画的线接不回原来的走线"
        )
    off = [item.designator for item in group if not on_grid(item.x) or not on_grid(item.y)]
    if off:
        raise MoveRefused(
            f"{', '.join(off)} is not on the {GRID:g}-unit grid, so its pose cannot be "
            "re-checked against a grid-aligned plan — 先把器件摆回网格（或手工搬正）"
        )


def _far_points(geometry: Any, exclude: Iterable[str]) -> list[tuple[str, str]]:
    """``(kind, what)`` for every non-wire primitive sitting on the page.

    Used to refuse a wire (internal or boundary) that has one of these attached to
    **any** of its reported points: a net label, a net flag, or another part's
    origin. A wire's point that lands on another component's *pin* is the ordinary
    case and is allowed — that pin is not moving, so the redrawn wire simply
    reaches it again.
    """
    out: list[tuple[str, str]] = []
    skip = set(exclude)
    for entry in (geometry or {}).get("components") or []:
        state = _state_of(entry)
        if str(entry.get("primitiveId") or "") in skip:
            continue
        x, y = _number(state.get("X")), _number(state.get("Y"))
        if x is None or y is None:
            continue
        kind = _text(state.get("ComponentType")) or "component"
        name = _text(state.get("Designator")) or _text(state.get("Net")) or kind
        out.append((kind, f"{name} at ({x:g}, {y:g})"))
    for entry in (geometry or {}).get("netlabels") or []:
        state = _state_of(entry)
        if str(entry.get("primitiveId") or state.get("PrimitiveId") or "") in skip:
            # 700S1: an attachment the plan accounts for is not a stray. The id
            # is what the decision names, so the exclusion is by id — a label
            # that merely looks like the decided one is still a stray.
            continue
        x, y = _number(state.get("X")), _number(state.get("Y"))
        if x is not None and y is not None:
            out.append(("netlabel", f"{_text(state.get('Net')) or 'label'} at ({x:g}, {y:g})"))
    return out


def _lead_run(
    point: tuple[float, float], box: tuple[float, float, float, float],
) -> tuple[float, float, float, float]:
    """One pin lead: the tip, then the point of the body box it faces (700X).

    The run stops at the **nearest point of the box**, so it is collinear with
    the drawn lead; a run to the origin would be diagonal for a pin that does
    not point at it, and a diagonal lead is no wall — the router only knows
    axis-aligned foreign runs.
    """
    return (
        point[0], point[1],
        min(max(point[0], box[0]), box[2]),
        min(max(point[1], box[1]), box[3]),
    )


def _non_moving_obstacles(
    geometry: Any,
    group: Sequence[Part],
    page_pins: Mapping[str, Mapping[str, tuple[float, float]]] | None,
) -> tuple[
    tuple[tuple[float, float, float, float], ...],
    tuple[tuple[float, float, float, float], ...],
]:
    """700X2: the parts a re-orientation leaves in place, as boxes and leads.

    The stock field carries component **origins** only (``avoid_from_geometry``
    states that boundary itself), so a stationary neighbour's real body and its
    drawn pin leads were never obstacles: on the 700W page the redraw then cut
    R7's body and ran along R7.2's lead even though the group's own rotated body
    and leads were already walled off (700X).

    Three rules, each of them an **absence** rather than a guess:

    * the group's own parts are skipped entirely — their current pose is the one
      being left, so its box or lead read as an obstacle would be the vacated
      pose coming back (the rotated reading is added separately);
    * only ordinary parts get a box (a sheet or a net flag is not one), and a
      part with no measured ``bboxes`` entry adds **neither** box nor lead — no
      body means no measured direction for a lead;
    * a part ``page_pins`` does not cover adds its box but **no** lead: without
      its pin data "no lead lies there" is not proven, and an unproven lead is
      exactly the invented obstacle ``addcomponent.ObstacleField`` forbids.

    Both lists are read from the page, never from a designator: no R7/U4 name
    and no second matrix lives here.
    """
    boxes: list[tuple[float, float, float, float]] = []
    leads: list[tuple[float, float, float, float]] = []
    skip = {part.primitive_id for part in group} | {part.designator for part in group}
    for entry in (geometry or {}).get("components") or []:
        state = _state_of(entry)
        if _text(state.get("ComponentType")).lower() in {"sheet", "netflag"}:
            continue
        other = state.get("OtherProperty")
        name = _text(state.get("Designator")) or _text(
            other.get("Designator") if isinstance(other, dict) else ""
        )
        if not name or name.endswith("?"):
            continue
        primitive_id = str(entry.get("primitiveId") or "")
        if primitive_id in skip or name in skip:
            continue
        box = _geometry_box(geometry, primitive_id)
        if box is None:
            continue
        boxes.append(box)
        table = (page_pins or {}).get(name)
        if not isinstance(table, Mapping):
            continue
        for point in table.values():
            if not isinstance(point, (tuple, list)) or len(point) < 2:
                continue
            run = _lead_run((float(point[0]), float(point[1])), box)
            if (run[0], run[1]) != (run[2], run[3]):
                leads.append(run)
    return tuple(boxes), tuple(leads)


def _redraw_field(
    geometry: Any,
    group: Sequence[Part],
    net: str,
    *exclude: tuple[float, float],
    pins: Mapping[str, Mapping[str, tuple[float, float]]] | None = None,
    vacated: Iterable[tuple[float, float]] = (),
    occupied: Iterable[tuple[float, float]] = (),
    body: tuple[float, float, float, float] | None = None,
    bodies: Iterable[tuple[float, float, float, float]] = (),
    leads: Iterable[tuple[float, float, float, float]] = (),
    text_boxes: Iterable[tuple[float, float, float, float]] = (),
) -> addcomponent.ObstacleField:
    """The obstacle field a redrawn wire is routed against (112).

    The stock field from :func:`addcomponent.avoid_from_geometry` treats **every**
    component origin as a wall, and after a move the group's own parts are no
    longer where the snapshot says they are — their *old* origins would send the
    redrawn wire round where the part used to be, and their new positions are not
    in the snapshot at all. So the group's origins come out of the walls.

    ``exclude`` is the wire's own new endpoints, and they come out too: a wire
    that starts (or must arrive) inside a wall is unroutable by definition, so
    leaving a pin in the blocked set would refuse every internal wire outright.

    Everything else stands: another net's wire vertices, another net's runs, and
    every part that is **not** moving. That is the whole reason a redrawn wire is
    allowed to bend now — before 112 it always took the L and could land on a
    neighbour.

    ``occupied`` is 700V3's own wall: the pins a **re-orientation is about to
    put** on the page. A v2 plan moves pins without moving the part's origin, so
    nothing in the snapshot says where they will be, and a redraw that crosses
    one of them does not look like a short — it *is* one (the same part's other
    pin, edited onto the wire's net). They are therefore blocked rather than
    freed: only a wire that legitimately ends on one may reach it, through
    ``exclude``.

    ``body``/``bodies``/``leads`` are 700X/700X2's half of the same v2 reading,
    and the two the stock field cannot supply: `sch.geometry` carries the body
    box per part, but it is the **current** pose's box, and it carries no pin
    lead at all. A re-orientation would otherwise hand the router a field that
    still says the part is only its origin — the redraw may then cut the rotated
    body or run along one of its pins' drawn leads (measured on the 700W U4
    90°→0° page: FB_SENSE crossed the body, a REF-session run covered 5 units of
    the lead). ``body`` is that box under the same rigid transform
    (``_geometry_box`` + ``_repose_box``), a solid extent; ``leads`` are the
    runs from each rotated pin tip to the body edge it faces, foreign edges the
    router may cross but never run along.

    ``bodies`` is 700X2's addition: the measured boxes of the parts the move
    does **not** touch, read from the same ``bboxes`` map. They are solid
    extents, not transformed — a stationary part stays where the page says —
    and their pin leads come from the caller through ``leads`` as well. On the
    700W page those two were the last walls missing (R7's body, R7.2's lead),
    and the field only knows what it is handed: :func:`_non_moving_obstacles`
    is the reader, and a part with no measured box contributes nothing.

    ``text_boxes`` is 700X3's addition: the measured text extents the caller
    read off the page (``readability._text_boxes`` measures a part's reference,
    value and pin rows, every net label, and a flag's glyph and own name row).
    A text box is a solid extent exactly like a body — a wire printed through a
    name reads as connected to it — and the field only knows what it is handed:
    no caller-supplied box means the text is **not covered**, never that it was
    avoided.

    All of it is caller-computed and absent by default, so v1 — and every caller
    that has no re-orientation — keeps the stock field byte for byte. A part
    with no measured box contributes **no** box and **no** lead: absence is the
    honest reading (the same rule `addcomponent.ObstacleField` states), never a
    designator-sized or origin-pointing guess.
    """
    field = addcomponent.avoid_from_geometry(geometry, net)
    free = {(round(point[0], 3), round(point[1], 3)) for point in exclude}
    free |= {(round(part.x, 3), round(part.y, 3)) for part in group}
    # A repose vacates the measured pins as well as the old origins. Without
    # this v2-only exclusion the router still treats the old pin as a wall even
    # though the affected wire and that pose are being replaced.
    free |= {(round(point[0], 3), round(point[1], 3)) for point in vacated}
    pin_points = {
        (round(point[0], 3), round(point[1], 3))
        for part in group for point in (pins or {}).get(part.designator, {}).values()
    }
    kept = tuple(
        point for point in (
            *field.blocked, *sorted(pin_points),
            *((round(point[0], 3), round(point[1], 3)) for point in occupied),
        )
        if (round(point[0], 3), round(point[1], 3)) not in free
    )
    return addcomponent.ObstacleField(
        boxes=(
            tuple(field.boxes) + ((body,) if body is not None else ())
            + tuple((float(box[0]), float(box[1]), float(box[2]), float(box[3]))
                    for box in bodies)
            + tuple((float(box[0]), float(box[1]), float(box[2]), float(box[3]))
                    for box in text_boxes)
        ),
        blocked=kept,
        edges=tuple(field.edges) + tuple(
            (float(edge[0]), float(edge[1]), float(edge[2]), float(edge[3]))
            for edge in leads
        ),
        own_vertices=field.own_vertices,
        own_edges=field.own_edges,
    )


#: 700V3A: how far off a run a planned point may sit and still be *on* it.
#: The planner's own coordinates are exact lattice points; this only absorbs
#: float arithmetic, never a real gap between two wires.
_SIBLING_TOLERANCE = 1e-6


def _on_run(
    point: tuple[float, float],
    start: tuple[float, float],
    end: tuple[float, float],
    tolerance: float = _SIBLING_TOLERANCE,
) -> bool:
    cross = (end[0] - start[0]) * (point[1] - start[1]) - (
        end[1] - start[1]
    ) * (point[0] - start[0])
    if abs(cross) > tolerance:
        return False
    return (
        min(start[0], end[0]) - tolerance <= point[0] <= max(start[0], end[0]) + tolerance
        and min(start[1], end[1]) - tolerance <= point[1] <= max(start[1], end[1]) + tolerance
    )


def _same_place(
    left: tuple[float, float],
    right: tuple[float, float],
    tolerance: float = _SIBLING_TOLERANCE,
) -> bool:
    return abs(left[0] - right[0]) <= tolerance and abs(left[1] - right[1]) <= tolerance


def _collinear_overlap(
    start_a: tuple[float, float],
    end_a: tuple[float, float],
    start_b: tuple[float, float],
    end_b: tuple[float, float],
    tolerance: float = _SIBLING_TOLERANCE,
) -> tuple[float, float] | None:
    """The middle of a 180° overlap between two runs, or ``None``.

    Two runs on the same line that share **more than one point** are drawn on top
    of each other: the editor merges them, so the plan is a short even when the
    nets agree. A single common endpoint (a wire continuing from another's end) is
    not an overlap — it is one junction, and that is what a shared pin looks like.
    """
    span_a = (end_a[0] - start_a[0], end_a[1] - start_a[1])
    span_b = (end_b[0] - start_b[0], end_b[1] - start_b[1])
    if span_a == (0.0, 0.0) or span_b == (0.0, 0.0):
        return None
    for point in (start_b, end_b):
        if abs(
            span_a[0] * (point[1] - start_a[1])
            - span_a[1] * (point[0] - start_a[0])
        ) > tolerance:
            return None
    length = (span_a[0] ** 2 + span_a[1] ** 2) ** 0.5
    unit = (span_a[0] / length, span_a[1] / length)
    positions = [
        start_a[0] * unit[0] + start_a[1] * unit[1],
        end_a[0] * unit[0] + end_a[1] * unit[1],
    ]
    others = [
        start_b[0] * unit[0] + start_b[1] * unit[1],
        end_b[0] * unit[0] + end_b[1] * unit[1],
    ]
    low = max(min(positions), min(others))
    high = min(max(positions), max(others))
    if high - low <= tolerance:
        return None
    middle = (low + high) / 2.0
    # Back to canvas coordinates from the run's own parameterisation.
    origin = start_a[0] * unit[0] + start_a[1] * unit[1]
    shift = middle - origin
    return (start_a[0] + unit[0] * shift, start_a[1] + unit[1] * shift)


def _interior_vertex(
    points: Sequence[tuple[float, float]], point: tuple[float, float]
) -> bool:
    """Is ``point`` a **listed** bend between the two ends of this path?"""
    if len(points) < 3:
        return False
    return any(
        patchpin.same_point(point, item) for item in points[1:-1]
    )


def _undeclared_meeting(
    left: Sequence[tuple[float, float]],
    right: Sequence[tuple[float, float]],
    tolerance: float = _SIBLING_TOLERANCE,
    *,
    allowed: Any = None,
) -> tuple[float, float] | None:
    """The first point where one planned path meets the other undeclared.

    A point that ends **both** paths is a shared pin/attachment endpoint and is
    legal; a bend or a mid-run point of either is the junction the editor would
    create — an undeclared T. A node-free 90° crossing is not a meeting: neither
    path has a *vertex* there, so no junction exists to declare.

    ``allowed`` (700AF) is the caller's **already verified** exemption: it is
    asked about every meeting this loop would report, and a ``True`` answer is
    skipped so a later, still-undeclared meeting can be found. It is passed the
    orientation, the position and the point, never a bare coordinate, so the
    caller can prove which path branches and which one carries the trunk.
    """
    for points, other in ((left, right), (right, left)):
        last = len(points) - 1
        for position, point in enumerate(points):
            for start, end in zip(other, other[1:]):
                if not _on_run(point, start, end, tolerance):
                    continue
                if position in (0, last) and (
                    _same_place(point, start, tolerance)
                    or _same_place(point, end, tolerance)
                ):
                    continue
                if allowed is not None and allowed(points, other, position, point):
                    continue
                return point
    return None


def _sibling_route_problems(
    moves: Sequence[WireMove],
    *,
    sanctioned: Any = (),
) -> list[str]:
    """Every pair of this plan's own redraws that would join on the page.

    The after-proof refuses such a page, but only *after* the plan has been
    written: this is the same judgement taken before ``plan_wires`` returns, on
    the paths the plan itself chose. Both nets are judged — a T between two nets
    is a short, and a T inside one net is a junction nobody declared — and
    ``straight``/``keep`` rows are ordinary moves here, so they are covered too.

    ``sanctioned`` (700AF) is the one exemption ``plan_wires`` has already
    proven: a set of ``(branch id, trunk id, x, y)`` rows whose branch starts on
    that trunk's **interior vertex**. A same-net meeting there is exactly the
    declared junction, so it is skipped; every other meeting is still reported.
    """
    problems: list[str] = []
    allowed_set = set(sanctioned)
    for index, left in enumerate(moves):
        points_a = tuple(left.points_after)
        for right in moves[index + 1:]:
            points_b = tuple(right.points_after)

            def _allowed(points, other, position, point,
                         _a=points_a, _b=points_b, _left=left, _right=right):
                if not (_left.net and _left.net == _right.net):
                    return False
                if position == 0 and _interior_vertex(other, point):
                    branch, trunk = (
                        (_left, _right) if points is _a else (_right, _left)
                    )
                elif (
                    _interior_vertex(points, point)
                    and _same_place(other[0], point)
                ):
                    branch, trunk = (
                        (_right, _left) if points is _a else (_left, _right)
                    )
                else:
                    return False
                key = (round(point[0], 3), round(point[1], 3))
                return (
                    branch.primitive_id, trunk.primitive_id, key[0], key[1]
                ) in allowed_set

            overlap = None
            for start_a, end_a in zip(points_a, points_a[1:]):
                for start_b, end_b in zip(points_b, points_b[1:]):
                    overlap = _collinear_overlap(start_a, end_a, start_b, end_b)
                    if overlap is not None:
                        break
                if overlap is not None:
                    break
            if overlap is not None:
                problems.append(
                    f"{left.primitive_id} and {right.primitive_id} run collinear "
                    f"over ({overlap[0]:g}, {overlap[1]:g}) — 180° 共线重叠，"
                    "编辑器会把两条线并成一条"
                )
                continue
            meeting = _undeclared_meeting(
                points_a, points_b, allowed=_allowed,
            )
            if meeting is not None:
                problems.append(
                    f"{left.primitive_id} and {right.primitive_id} meet at "
                    f"({meeting[0]:g}, {meeting[1]:g}) without a shared endpoint — "
                    "非共享端点的 T 会被编辑器接成结点"
                )
    return problems


def _with_sibling_runs(
    field: addcomponent.ObstacleField,
    moves: Sequence[WireMove],
    exclude: Sequence[tuple[float, float]] = (),
) -> addcomponent.ObstacleField:
    """``field`` plus the paths this plan has already drawn (700V3A).

    The earlier redraws are not on the page during planning, so without this the
    second wire is routed as if it were alone. Their **vertices** join to a later
    wire, so they are ``blocked``; their **runs** are ``edges``, which the router
    may cross perpendicularly but never run along or turn on. ``exclude`` is the
    current wire's own two ends: a point this wire legitimately shares with a
    sibling (the same pin or attachment anchor) must stay reachable, and refusing
    it would turn a legal shared endpoint into a refusal.
    """
    free = {(round(point[0], 3), round(point[1], 3)) for point in exclude}
    blocked = list(field.blocked)
    edges = list(field.edges)
    for move in moves:
        points = tuple(move.points_after)
        for point in points:
            if (round(point[0], 3), round(point[1], 3)) in free:
                continue
            blocked.append((float(point[0]), float(point[1])))
        for start, end in zip(points, points[1:]):
            edges.append(
                (float(start[0]), float(start[1]), float(end[0]), float(end[1]))
            )
    return addcomponent.ObstacleField(
        boxes=field.boxes,
        blocked=blocked,
        edges=edges,
        own_vertices=field.own_vertices,
        own_edges=field.own_edges,
    )


def _declared_wire_path(
    wire_id: str, entry: Sequence[Sequence[float]],
) -> tuple[tuple[float, float], ...]:
    """700Z: re-judge one agent-declared path in the engine that draws it.

    The work order's reader (`agentadjusted.wire_paths_of`) judges the same
    shape before a bridge opens; this is the second gate, so a caller that
    reaches `plan_wires` directly (tests, scripts) cannot hand a diagonal or a
    doubled point to the host. Refusals name the wire and the index.
    """
    if not isinstance(entry, (list, tuple)):
        raise MoveRefused(
            f"wire_paths[{wire_id}] must be a list of [x, y] points, got "
            f"{type(entry).__name__}"
        )
    if len(entry) < 2:
        raise MoveRefused(
            f"wire_paths[{wire_id}] states {len(entry)} point(s); a path needs at "
            "least 2"
        )
    points: list[tuple[float, float]] = []
    for index, point in enumerate(entry):
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise MoveRefused(
                f"wire_paths[{wire_id}][{index}] must be an [x, y] pair, got {point!r}"
            )
        numbers: list[float] = []
        for axis, number in zip(("x", "y"), point):
            if isinstance(number, bool) or not isinstance(number, (int, float)):
                raise MoveRefused(
                    f"wire_paths[{wire_id}][{index}].{axis} must be a finite number, "
                    f"got {number!r}"
                )
            written = float(number)
            if not math.isfinite(written):
                raise MoveRefused(
                    f"wire_paths[{wire_id}][{index}].{axis} must be finite, got {number!r}"
                )
            numbers.append(written)
        points.append((numbers[0], numbers[1]))
    for index in range(1, len(points)):
        start, end = points[index - 1], points[index]
        if patchpin.same_point(start, end):
            raise MoveRefused(
                f"wire_paths[{wire_id}] repeats the point "
                f"({start[0]:g}, {start[1]:g}) — a zero-length run is not a segment"
            )
        if (start[0] == end[0]) == (start[1] == end[1]):
            raise MoveRefused(
                f"wire_paths[{wire_id}] segment {index} "
                f"({start[0]:g},{start[1]:g}) → ({end[0]:g},{end[1]:g}) is diagonal; "
                "only horizontal or vertical runs reach the host"
            )
    for index, point in enumerate(points):
        if any(patchpin.same_point(point, other) for other in points[:index]):
            raise MoveRefused(
                f"wire_paths[{wire_id}] visits ({point[0]:g}, {point[1]:g}) twice — "
                "a path that crosses its own point is not a simple run"
            )
    return tuple(points)


@dataclass(frozen=True)
class _DeclaredAnchor:
    """One declared boundary path and the anchors the engine re-derived (700AF)."""

    wire_id: str
    net: str
    points: tuple[tuple[float, float], ...]
    start_at: tuple[float, float]
    target_point: tuple[float, float]
    pin_label: str


def _host_wire_endpoints(geometry: Any) -> list[tuple[str, str, tuple[float, float]]]:
    """Every reported end pair of every host wire: ``(id, net, point)`` (700AF).

    Only the two ends of each primitive's reported list count. A bend in the
    middle is not an end, so a declared path cannot claim it as a trunk anchor.
    """
    out: list[tuple[str, str, tuple[float, float]]] = []
    for segment in patchpin.wire_segments(geometry):
        if len(segment.points) < 2:
            continue
        first, last = segment.points[0], segment.points[-1]
        out.append((segment.primitive_id, segment.net,
                    (float(first[0]), float(first[1]))))
        if not patchpin.same_point(first, last):
            out.append((segment.primitive_id, segment.net,
                        (float(last[0]), float(last[1]))))
    return out


def _declared_anchor_problems(
    rows: Sequence[_DeclaredAnchor],
    *,
    host_endpoints: Sequence[tuple[str, str, tuple[float, float]]],
    touched_ids: set[str],
    touched_ends: Sequence[tuple[float, float]],
    trunk_rows: Sequence[_DeclaredAnchor] = (),
) -> dict[str, str]:
    """Re-judge the two 700AF anchor exemptions on declared paths only.

    A declared path's two ends are its moved pin and the wire's original far
    point (or keep anchor). Exactly one of them may be replaced:

    * the **start** by an interior vertex of one same-net sibling declared path
      — the shared straight trunk. The dependency must be unambiguous and
      rooted, with no self-reference and no cycle. ``trunk_rows`` (711J) are
      declared **internal** paths: they are trunks only, never branches, because
      both of their anchors are the two moved group pins;
    * the **end** by an existing endpoint of one unaffected same-net host wire.
      A touched wire's old endpoint is vacated, so it never qualifies; a foreign
      endpoint at the point, or more than one candidate, is refused.

    Returns ``{branch id: trunk id}`` for the first kind (the caller turns those
    into the only T the final sibling gate may let through).
    """
    deps: dict[str, str] = {}
    for row in rows:
        start_ok = patchpin.same_point(row.points[0], row.start_at)
        end_ok = patchpin.same_point(row.points[-1], row.target_point)
        if not start_ok and not end_ok:
            raise MoveRefused(
                f"wire_paths[{row.wire_id}] moves both anchors — starts at "
                f"({row.points[0][0]:g}, {row.points[0][1]:g}) (the rotated "
                f"{row.pin_label} pin is at ({row.start_at[0]:g}, "
                f"{row.start_at[1]:g})) and ends at "
                f"({row.points[-1][0]:g}, {row.points[-1][1]:g}) (the wire's own "
                f"endpoint is ({row.target_point[0]:g}, "
                f"{row.target_point[1]:g})) — 一根声明路径最多改一个锚："
                "分支起点或干线终点，不能两端都改"
            )
        if start_ok and end_ok:
            continue
        if not start_ok:
            if _interior_vertex(row.points, row.points[0]):
                raise MoveRefused(
                    f"wire_paths[{row.wire_id}] starts at "
                    f"({row.points[0][0]:g}, {row.points[0][1]:g}), which is one of "
                    "its own interior vertices — 自引用：一根线不能以自身为共享干线"
                )
            candidates = [
                other for other in (*rows, *trunk_rows)
                if other.wire_id != row.wire_id
                and row.net and other.net == row.net
                and _interior_vertex(other.points, row.points[0])
            ]
            if not candidates:
                raise MoveRefused(
                    f"wire_paths[{row.wire_id}] starts at "
                    f"({row.points[0][0]:g}, {row.points[0][1]:g}); the rotated "
                    f"{row.pin_label} pin is at ({row.start_at[0]:g}, "
                    f"{row.start_at[1]:g}) — a declared path must start on the pin "
                    "the re-orientation creates, unless its start is an interior "
                    "vertex of exactly one same-net sibling declared path (the "
                    "shared straight trunk); no same-net sibling vertex carries it"
                )
            if len(candidates) > 1:
                raise MoveRefused(
                    f"wire_paths[{row.wire_id}] starts at "
                    f"({row.points[0][0]:g}, {row.points[0][1]:g}), an interior "
                    "vertex of "
                    + ", ".join(sorted(item.wire_id for item in candidates))
                    + " — 同网 sibling 主干不唯一，无法唯一解释这个结点；"
                    "一根分支只能挂在一根声明干线上"
                )
            deps[row.wire_id] = candidates[0].wire_id
            continue
        # The end is the one anchor that moved: an existing unaffected endpoint.
        point = row.points[-1]
        if not row.net:
            raise MoveRefused(
                f"wire_paths[{row.wire_id}] ends at "
                f"({point[0]:g}, {point[1]:g}), but the wire's net name is empty — "
                "同网既有端点无法在无名导线上证明，不猜"
            )
        if any(patchpin.same_point(point, item) for item in touched_ends):
            raise MoveRefused(
                f"wire_paths[{row.wire_id}] ends at "
                f"({point[0]:g}, {point[1]:g}), which is the old endpoint of a wire "
                "this move redraws — touched sibling 的旧端点不是未受影响的既有"
                "端点（它会被重画带走）"
            )
        at_point = [
            item for item in host_endpoints
            if patchpin.same_point(item[2], point)
        ]
        foreign = [item for item in at_point if item[1] != row.net]
        if foreign:
            raise MoveRefused(
                f"wire_paths[{row.wire_id}] ends at "
                f"({point[0]:g}, {point[1]:g}); an existing endpoint of another "
                f"net ({', '.join(sorted({item[1] or '<unnamed>' for item in foreign}))}"
                ") sits there — 异网既有端点就是短接，不能当同网干线终点"
            )
        candidates = [
            item for item in at_point if item[0] not in touched_ids
        ]
        if not candidates:
            raise MoveRefused(
                f"wire_paths[{row.wire_id}] ends at "
                f"({point[0]:g}, {point[1]:g}); the wire's own endpoint is "
                f"({row.target_point[0]:g}, {row.target_point[1]:g}) — a declared "
                "path must end where the wire ended (or on its keep anchor), or on "
                "the existing endpoint of one unaffected same-net wire; no such "
                "endpoint carries it"
            )
        if len({item[0] for item in candidates}) > 1:
            raise MoveRefused(
                f"wire_paths[{row.wire_id}] ends at "
                f"({point[0]:g}, {point[1]:g}), an endpoint shared by "
                + ", ".join(sorted({item[0] for item in candidates}))
                + " — 同网既有端点候选不唯一，无法证明接的是哪一条"
            )
    # Rooted, acyclic, unambiguous: walk every branch back to a rotated pin.
    state: dict[str, int] = {}

    def visit(wire_id: str, trail: list[str]) -> None:
        if state.get(wire_id) == 2:
            return
        if state.get(wire_id) == 1:
            raise MoveRefused(
                "the declared paths' shared-trunk dependencies form a cycle: "
                + " → ".join(trail + [wire_id])
                + " — 分支起点互相落在对方的内部顶点上，依赖无根（环）"
            )
        state[wire_id] = 1
        trunk = deps.get(wire_id)
        if trunk is not None:
            if trunk == wire_id:
                raise MoveRefused(
                    f"wire_paths[{wire_id}] depends on itself — 自引用"
                )
            visit(trunk, trail + [wire_id])
        state[wire_id] = 2

    for wire_id in list(deps):
        visit(wire_id, [])
    return deps


def _boundary_target_point(
    far_point: tuple[float, float], action_op: Any
) -> tuple[float, float]:
    """The anchor a boundary redraw must still reach (**one** definition).

    The 700AF anchor pre-check and the drawing loop must not drift: without an
    attachment op the anchor is the wire's original far endpoint; a ``move-to``
    row moves the wire's own end to the row's target (700AB); a ``keep`` row
    falls back to the far endpoint when its anchor is the wire-carried Name ATTR
    centre (700T3), and otherwise states the far endpoint anyway.
    """
    if action_op is None:
        return far_point
    target = (float(action_op.to_at[0]), float(action_op.to_at[1]))
    if action_op.action == "keep" and not patchpin.same_point(target, far_point):
        return far_point
    return target


def _require_anchors_on_declared(
    wire_id: str,
    route: Sequence[tuple[float, float]],
    anchors: Sequence[tuple[float, float]],
) -> None:
    """A declared redraw path must still carry every fixed flag anchor as a vertex."""
    for anchor in anchors:
        if not any(patchpin.same_point(point, anchor) for point in route):
            raise MoveRefused(
                f"wire {wire_id} declared route does not pass through the "
                f"stationary netflag anchor ({anchor[0]:g}, {anchor[1]:g}) — "
                "声明路径绕开了原地保留的旗锚点，不画断旗线"
            )


def _route_via_flags(
    start: tuple[float, float],
    target: tuple[float, float],
    anchors: Sequence[tuple[float, float]],
    net: str,
    route_field: Any,
    *,
    wire_id: str,
) -> tuple[tuple[float, float], ...]:
    """Orthogonal redraw from ``start`` to ``target`` visiting every flag anchor.

    Each anchor is a fixed point on the canvas (the netflag itself is neither
    moved nor deleted/recreated). The returned polyline's consecutive pairs are
    its real drawn runs and every anchor is an **explicit vertex** of that
    polyline, so the host's redrawn wire reports that anchor point and both the
    netlist union-find and the attachment postcondition can re-prove it. Any
    unroutable leg or missed anchor is a named ``MoveRefused``.
    """
    wanted: list[tuple[float, float]] = []
    for anchor in anchors:
        point = (float(anchor[0]), float(anchor[1]))
        if patchpin.same_point(point, start) or patchpin.same_point(point, target):
            continue
        if not any(patchpin.same_point(point, known) for known in wanted):
            wanted.append(point)
    if not wanted:
        direct = addcomponent.wire_route(
            start, target, avoid=route_field(net, start, target),
        )
        if direct is None:
            raise MoveRefused(
                f"wire {wire_id} has no clean orthogonal path from "
                f"({start[0]:g}, {start[1]:g}) to ({target[0]:g}, {target[1]:g}) — 没有净通路就不画"
            )
        return tuple((float(x), float(y)) for x, y in direct)

    def cleaned(
        chunks: Iterable[Sequence[tuple[float, float]]],
    ) -> tuple[tuple[float, float], ...]:
        flat: list[tuple[float, float]] = []
        for chunk in chunks:
            for item in chunk:
                point = (float(item[0]), float(item[1]))
                if flat and patchpin.same_point(flat[-1], point):
                    continue
                flat.append(point)
        out: list[tuple[float, float]] = []
        for index, point in enumerate(flat):
            if (
                out and index < len(flat) - 1
                and not any(patchpin.same_point(point, w) for w in wanted)
            ):
                prev = out[-1]
                nxt = flat[index + 1]
                if (
                    (abs(prev[0] - point[0]) <= 1e-6 and abs(point[0] - nxt[0]) <= 1e-6)
                    or (abs(prev[1] - point[1]) <= 1e-6 and abs(point[1] - nxt[1]) <= 1e-6)
                ):
                    continue
            out.append(point)
        return tuple(out)

    def finish(
        candidate: tuple[tuple[float, float], ...],
    ) -> tuple[tuple[float, float], ...]:
        for a, b in zip(candidate, candidate[1:]):
            if abs(a[0] - b[0]) > 1e-6 and abs(a[1] - b[1]) > 1e-6:
                raise MoveRefused(
                    f"wire {wire_id} flag-threaded route contains a non-orthogonal "
                    f"leg ({a[0]:g},{a[1]:g}) -> ({b[0]:g},{b[1]:g})"
                )
        _require_anchors_on_declared(wire_id, candidate, wanted)
        return candidate

    base = addcomponent.wire_route(
        start, target, avoid=route_field(net, start, target, *wanted),
    )
    if base is not None:
        augmented = list(base)
        placed_all = True
        for point in wanted:
            if any(patchpin.same_point(item, point) for item in augmented):
                continue
            hit_index = next(
                (
                    index for index in range(len(augmented) - 1)
                    if _on_stub(point, augmented[index], augmented[index + 1])
                ),
                None,
            )
            if hit_index is None:
                placed_all = False
                break
            augmented.insert(hit_index + 1, point)
        if placed_all:
            return finish(cleaned([augmented]))

    ordered = sorted(
        wanted,
        key=lambda p: (abs(p[0] - start[0]) + abs(p[1] - start[1]), p[0], p[1]),
    )
    legs: list[Sequence[tuple[float, float]]] = []
    current = start
    for destination in (*ordered, target):
        if patchpin.same_point(current, destination):
            continue
        leg = addcomponent.wire_route(
            current, destination,
            avoid=route_field(net, current, destination, *wanted),
        )
        if leg is None:
            raise MoveRefused(
                f"the wire {wire_id} carrying a stationary netflag has no clean "
                f"orthogonal path from ({current[0]:g}, {current[1]:g}) to its "
                f"flag anchor ({destination[0]:g}, {destination[1]:g}) — "
                "没有保住旗锚点的净通路就不画"
            )
        legs.append(leg)
        current = destination
    candidate = cleaned(legs)
    if (
        not candidate
        or not patchpin.same_point(candidate[0], start)
        or not patchpin.same_point(candidate[-1], target)
    ):
        raise MoveRefused(
            f"the wire {wire_id} flag-threaded redraw does not span its endpoints"
        )
    return finish(candidate)


def plan_wires(
    geometry: Any,
    group: Sequence[Part],
    pins: Mapping[str, Mapping[str, tuple[float, float]]],
    dx: float,
    dy: float,
    *,
    attachment_ops: Sequence[PlanAttachmentOp] | None = None,
    page_pins: Mapping[str, Mapping[str, tuple[float, float]]] | None = None,
    wire_routes: Mapping[str, str] | None = None,
    wire_paths: Mapping[str, Sequence[Sequence[float]]] | None = None,
    to_rotation: float | None = None,
    text_boxes: Iterable[tuple[float, float, float, float]] = (),
) -> list[WireMove]:
    """Classify every wire that touches the group and say what happens to it.

    Internal (both ends on group pins) → shifted by the delta, same shape.
    Boundary (one end on a group pin) → redrawn orthogonally from the moved pin to
    the **original far point**. Anything else that touches a group pin — a T
    through the pin, more than one wire ending on the same pin — is a refusal that
    names it (v1 does not guess, 037 §一). A label or another part's origin sitting on
    **any** reported point of the wire is likewise a refusal: a redraw is an
    orthogonal rebuild that would drop it (047), so it is refused before either route
    is attempted. A **netflag** is the one exception (LW7): the flag primitive stays
    on the page and its fixed anchor is threaded into the redrawn orthogonal route
    as an explicit vertex (or a ``move-with-group`` op relocates it to the stub end).

    700S1 adds the optional attachment path. **Without** ``attachment_ops`` only
    netflag-carrying wires gain that anchor-threaded protection; labels and other
    stray primitives keep 037's refusal. **With** it, the
    supplied rows are not trusted: :func:`plan_attachments` re-derives the
    expected rows from the current geometry/group/pins and every supplied row
    must equal its re-derived one field by field, so a hand-made row cannot skip
    the topology, identity or coverage checks. Then a ``keep`` row redraws the
    boundary wire back to the attachment's fixed anchor, and a
    ``move-with-group`` row translates a two-point straight stub by the delta.

    ``to_rotation`` (700V2) switches every group pin to the **rotated** tip: the
    rotation is about the part origin by ``to_rotation - part.rotation`` and the
    row's ``dx/dy`` is applied afterwards. The old group origin/pin points no
    longer stand in for the new position: they are the vacated pose, and the
    redraw starts where the rotation actually put the pin.

    ``text_boxes`` (700X3) is the caller's measured text extents — the rows
    :func:`readability._text_boxes` reads off the before layout and profiles.
    Under a re-orientation they join ``ObstacleField.boxes``, so the redraw may
    not print itself through a name or a value. They are only consulted in v2:
    without ``to_rotation`` this function is 037's sequence and stock field,
    and a caller that hands no boxes has measured none — the absence is the
    uncovered disclosure, never a claim the text was avoided.
    """
    repose = _repose_rotation(geometry, group, to_rotation)

    def moved(point: tuple[float, float]) -> tuple[float, float]:
        if repose is None:
            return (point[0] + dx, point[1] + dy)
        part, delta_rotation = repose
        return _repose_point(
            point, (part.x, part.y), delta_rotation, dx, dy,
        )

    #: 700V3A: the paths this same plan has already drawn. A re-orientation
    #: redraws each boundary wire against the page, but the page does not yet
    #: carry the sibling's new run — two wires that only meet *after* the
    #: rotation would be planned as if each were alone, and the second one could
    #: land a vertex on the first (an undeclared T = a short). They are therefore
    #: obstacles for every later route. v1 (no repose) keeps the old sequence
    #: byte for byte: the list is only consulted when a re-orientation is planned.
    planned: list[WireMove] = []

    def redraw_field(
        net: str, *exclude: tuple[float, float],
    ) -> addcomponent.ObstacleField:
        extras = {}
        if repose is not None:
            part, delta_rotation = repose
            measured = tuple(
                point for member in group
                for point in (pins.get(member.designator) or {}).values()
            )
            extras["vacated"] = measured
            # 700V3: the tips the rotation is about to create are walls too — a
            # redraw is planned against the page as it will be, not as it was.
            extras["occupied"] = tuple(moved(point) for point in measured)
            # 700X: the room the rotated part actually takes is not just its pin
            # tips. The measured body box goes through the same rigid transform
            # (the part's own `_geometry_box`, then `_repose_box`; no second
            # rotation matrix), and each rotated pin gets the lead run from its
            # tip to the body edge it points at — the nearest point on that box,
            # so the run is collinear with the drawn lead (a run to the origin
            # would be diagonal for a pin that does not point at it, and a
            # diagonal lead is no wall: the router only knows axis-aligned
            # foreign runs).
            #
            # **No measured box → neither box nor lead.** Without the body there
            # is no measured direction for a lead, and a lead guessed from the
            # origin would be exactly the invented obstacle
            # `addcomponent.ObstacleField` forbids; the absence is the honest
            # disclosure (the same boundary `check_target_free` refuses a v2
            # target on).
            own_box = _geometry_box(geometry, part.primitive_id)
            # 700X2: the parts this move leaves in place are walls too — their
            # measured boxes and the leads of their covered pins. Without them
            # the redraw only moves its problem onto the nearest neighbour (on
            # the 700W page: R7's body and R7.2's lead). The group is skipped by
            # designator, so no vacated pose comes back through this path.
            static_bodies, static_leads = _non_moving_obstacles(
                geometry, group, page_pins,
            )
            extras["bodies"] = static_bodies
            leads: list[tuple[float, float, float, float]] = list(static_leads)
            if own_box is not None:
                target_body = _repose_box(
                    own_box, (part.x, part.y), delta_rotation, dx, dy,
                )
                extras["body"] = target_body
                leads[:0] = [
                    _lead_run(point, target_body)
                    for point in (moved(item) for item in measured)
                ]
            extras["leads"] = tuple(leads)
            # 700X3: the measured text is the last wall the page draws and the
            # field did not carry. The caller read it (`readability._text_boxes`)
            # and handed it in; without that read nothing is walled, and the
            # plan must not claim a text it never measured was avoided.
            extras["text_boxes"] = tuple(text_boxes)
        return _redraw_field(geometry, group, net, *exclude, pins=pins, **extras)

    def route_field(net: str, *exclude: tuple[float, float]) -> addcomponent.ObstacleField:
        field = redraw_field(net, *exclude)
        if repose is None or not planned:
            return field
        return _with_sibling_runs(field, planned, exclude)

    touched_wires = list(_touched_wires(geometry, group, pins))
    if wire_routes is not None:
        if attachment_ops is None:
            raise MoveRefused(
                "wire_routes requires the agent-adjusted attachment path; 无附件计划不接收路线声明"
            )
        if not isinstance(wire_routes, Mapping):
            raise MoveRefused("wire_routes must be a mapping {wirePrimitiveId: 'straight'}")
        touched_ids = {item.primitive_id for item in touched_wires}
        unknown = sorted(set(wire_routes) - touched_ids)
        if unknown:
            raise MoveRefused(
                "wire_routes names wires not touched by this move: "
                + ", ".join(unknown)
            )
        for wire_id, strategy in wire_routes.items():
            if strategy != "straight":
                raise MoveRefused(
                    f"wire_routes[{wire_id}] is {strategy!r}; only 'straight' is allowed"
                )
    declared_paths: dict[str, tuple[tuple[float, float], ...]] = {}
    #: 711J: the internal wires whose declared path was accepted, with the T
    #: points the **before** wire already carries (see `_internal_tee_points`).
    internal_declared: dict[str, tuple[_TouchedWire, tuple[tuple[float, float], ...]]] = {}
    if wire_paths is not None:
        if attachment_ops is None:
            raise MoveRefused(
                "wire_paths requires the agent-adjusted attachment path; "
                "无附件计划不接收路径声明"
            )
        # 700AL: a v1 translation may declare these too. The anchors are judged
        # below by the same rows: `moved(pin_point)` is the translation's start
        # and the 700AF trunk-vertex exemption is unchanged.
        if not isinstance(wire_paths, Mapping):
            raise MoveRefused(
                "wire_paths must be a mapping {wirePrimitiveId: [[x, y], ...]}"
            )
        touched_by_id = {item.primitive_id: item for item in touched_wires}
        for wire_id, entry in wire_paths.items():
            if wire_routes is not None and wire_id in wire_routes:
                raise MoveRefused(
                    f"wire_paths[{wire_id}] and wire_routes[{wire_id}] both state a "
                    "route for the same wire — one statement must go"
                )
            if wire_id not in touched_by_id:
                raise MoveRefused(
                    "wire_paths names wires not touched by this move: "
                    + str(wire_id)
                )
            touched = touched_by_id[wire_id]
            if len(touched.hits) > 2:
                raise MoveRefused(
                    f"wire_paths[{wire_id}] is only for boundary wires, not internal wires"
                )
            if len(touched.hits) == 2:
                # 711J: the one internal-wire entry. Both ends are group pins,
                # both travel by the same delta, and the before run already
                # carries an existing T; the declared path must take that T
                # with it, or the after proof cannot re-derive the junction
                # with the same net and the same participating wires. A plain
                # internal wire (no T) keeps the old refusal by name.
                tees = () if repose is not None else _internal_tee_points(
                    geometry, touched,
                )
                if not tees:
                    raise MoveRefused(
                        f"wire_paths[{wire_id}] is only for boundary wires, not internal wires"
                        + (
                            " — 内部线的窄入口只给 before 已带 junction、两端都是组内脚"
                            "且本批是一次平移的线；其余内部线仍不接受声明路径"
                        )
                    )
                internal_declared[wire_id] = (touched, tees)
            declared_paths[wire_id] = _declared_wire_path(wire_id, entry)

    # 711J: an accepted internal declaration is judged here, before any sibling
    # anchor is read off it. The run must be the two **moved** pins' own path and
    # must carry every existing T at its translated position; a path that drops
    # or ignores the T would leave the after proof unable to re-derive the
    # junction, so it is refused by name rather than used as a trunk.
    for wire_id, (wire, tees) in internal_declared.items():
        declared = declared_paths[wire_id]
        start_a = moved(wire.hits[0][1])
        start_b = moved(wire.hits[1][1])
        forward = (
            patchpin.same_point(declared[0], start_a)
            and patchpin.same_point(declared[-1], start_b)
        )
        backward = (
            patchpin.same_point(declared[0], start_b)
            and patchpin.same_point(declared[-1], start_a)
        )
        if not (forward or backward):
            raise MoveRefused(
                f"wire_paths[{wire_id}] runs "
                f"({declared[0][0]:g}, {declared[0][1]:g}) → "
                f"({declared[-1][0]:g}, {declared[-1][1]:g}); the internal wire "
                f"({wire.hits[0][0][0]}.{wire.hits[0][0][1]} ↔ "
                f"{wire.hits[1][0][0]}.{wire.hits[1][0][1]}) moves its two pins to "
                f"({start_a[0]:g}, {start_a[1]:g}) and ({start_b[0]:g}, "
                f"{start_b[1]:g}) — 内部线的声明路径必须正好在平移后的两个组内脚之间"
            )
        shifted = [(point[0] + dx, point[1] + dy) for point in tees]
        missing = [
            point for point in shifted if not _interior_vertex(declared, point)
        ]
        if missing:
            raise MoveRefused(
                f"wire_paths[{wire_id}] states no interior vertex at "
                + ", ".join(f"({point[0]:g}, {point[1]:g})" for point in missing)
                + " — the before wire already carries a T there, and this move "
                f"translates it by ({dx:g}, {dy:g}); 只改点列不搬 T 会让 after 的"
                "同网、同参与导线关系无法重证"
            )

    attachment_ids: set[str] = set()
    ops_by_wire: dict[str, PlanAttachmentOp] = {}
    if attachment_ops is not None:
        verified = _verify_attachment_ops(
            geometry, group, pins, dx, dy, attachment_ops, page_pins,
        )
        ops_by_wire = {item.wire_id: item for item in verified}
        attachment_ids = {item.primitive_id for item in verified}
    group_ids = {item.primitive_id for item in group}
    # 700AF: the declared paths' two anchor exemptions are judged **together**
    # before any wire is drawn. A branch'start depends on a sibling trunk's
    # interior vertex, and a trunk may itself branch off another, so neither a
    # per-wire check nor the order the moves happen to be planned in can decide
    # it: the dependency graph is rooted or the whole statement is refused.
    touched_ids = {item.primitive_id for item in touched_wires}
    touched_ends: list[tuple[float, float]] = []
    for item in touched_wires:
        if item.points:
            touched_ends.append(item.points[0])
            touched_ends.append(item.points[-1])
    anchor_rows: list[_DeclaredAnchor] = []
    anchors_by_id: dict[str, _DeclaredAnchor] = {}
    for touched in touched_wires:
        declared_points = declared_paths.get(touched.primitive_id)
        if declared_points is None:
            continue
        distinct = list(touched.hits)
        if len(distinct) != 1:
            # An internal wire has no boundary start/end pair to judge here; a
            # 711J declared internal path is judged in the internal branch.
            continue
        action_op = ops_by_wire.get(touched.primitive_id)
        if action_op is not None and action_op.action == "move-with-group":
            # The loop refuses a declared path over a translated stub; leave the
            # refusal (and its existing wording) where it is.
            continue
        (name, number), pin_point = distinct[0]
        far_point = _far_endpoint(touched.points, pin_point)
        if patchpin.same_point(far_point, pin_point):
            continue
        target_point = _boundary_target_point(far_point, action_op)
        row = _DeclaredAnchor(
            wire_id=touched.primitive_id,
            net=touched.net,
            points=declared_points,
            start_at=moved(pin_point),
            target_point=target_point,
            pin_label=f"{name}.{number}",
        )
        anchor_rows.append(row)
        anchors_by_id[touched.primitive_id] = row
    #: 711J: an accepted internal declared path is a **trunk** for the 700AF
    #: branch-start exemption — the sibling branch may start on its interior
    #: vertex, which is exactly how the after proof re-derives the junction.
    trunk_rows: list[_DeclaredAnchor] = [
        _DeclaredAnchor(
            wire_id=wire_id,
            net=wire.net,
            points=declared_paths[wire_id],
            start_at=moved(wire.hits[0][1]),
            target_point=moved(wire.hits[1][1]),
            pin_label=(
                f"{wire.hits[0][0][0]}.{wire.hits[0][0][1]} ↔ "
                f"{wire.hits[1][0][0]}.{wire.hits[1][0][1]}"
            ),
        )
        for wire_id, (wire, _tees) in internal_declared.items()
    ]
    branch_deps = (
        _declared_anchor_problems(
            anchor_rows,
            host_endpoints=_host_wire_endpoints(geometry),
            touched_ids=touched_ids,
            touched_ends=touched_ends,
            trunk_rows=trunk_rows,
        )
        if anchor_rows else {}
    )
    sanctioned: set[tuple[str, str, float, float]] = {
        (
            branch,
            trunk,
            round(anchors_by_id[branch].points[0][0], 3),
            round(anchors_by_id[branch].points[0][1], 3),
        )
        for branch, trunk in branch_deps.items()
    }
    strays = _far_points(geometry, exclude=group_ids | attachment_ids)
    netflag_items = [item for item in attachments(geometry) if item.kind == "netflag"]
    moving_flag_ids = {
        item.primitive_id for item in (attachment_ops or ())
        if item.action in ("move-with-group", "move-to")
    }
    # There is deliberately **no** segment-based T test here. 035's
    # `wires_through_pin` asks whether a pin sits strictly inside one of a wire's
    # reported segments, and that reading is unsound on this host's point lists:
    # measured 2026-09-25, a legitimate one-part move was refused because the
    # reported list's *consecutive pairs* are not the drawn segments
    # (`[445,320, 445,310, 655,320, 445,320]` — the middle pair is a diagonal that
    # was never drawn), and pin 5, five units to the side of it, "lay on" that
    # diagonal within tolerance. What the instrument *can* say soundly is: a pin
    # that is one of the reported points is a junction on that wire. A wire that
    # merely crosses a group pin without a junction is therefore left alone — and
    # if that leaves a connection broken, the identity judgement catches it by
    # name (exit 2), which is the honest place for it.

    moves: list[WireMove] = planned
    for touched in touched_wires:
        segment = touched
        points = list(touched.points)
        # "Touches a group pin" means the pin is one of the wire's **reported
        # points** — never "one of its first/last points": measured 035, the host
        # reports a wire's geometry as a point list that repeats and reorders what
        # was drawn around its junctions (a two-leg wire came back with its far
        # junction listed twice and the pin *interior*). The same measurement also
        # says the list is a **set, not a path** — its consecutive pairs can even
        # be diagonal (`[345,320, 345,310, 555,320, 345,320]`) — so a redraw can
        # never replay it: the new route is reconstructed orthogonally instead
        # (029's `wire_route`), which is also why a diagonal can never reach the
        # host (a diagonal `sch.place_wire` hangs the editor, measured 029-c).
        # 700S1: the pin/junction reading now lives in `_touched_wires`, so the
        # attachment planner and the wire planner cannot disagree about which
        # wires carry a group pin. The judgement itself is 037's unchanged one.
        distinct = list(touched.hits)
        if len(distinct) > 2:
            raise MoveRefused(
                f"the wire {segment.primitive_id} reports "
                f"{len(distinct)} group pins on one primitive ("
                + ", ".join(f"{name}.{number}" for (name, number), _point in distinct)
                + ") — v1 不猜：把这条线拆成一条一段再移动"
            )
        # 047: the attachment test is about **every** reported point, not only the
        # far end a boundary redraw happens to pick. The host reports a wire as a
        # point *set* (see above), so a flag or a label sitting on a T or a bend is
        # as real a connection as one at the end — and the redraw is an orthogonal
        # rebuild, not a replay, so nothing off the two legs survives. The group's
        # own primitives are already out of `strays`. Both branches redraw, so this
        # is judged here, before either route is attempted.
        attached: list[tuple[str, str, tuple[float, float]]] = []
        for kind, what in strays:
            point = next((item for item in points if _at_point(what, item)), None)
            if point is not None:
                attached.append((kind, f"{kind} {what}", point))
        non_flag_attached = [row for row in attached if row[0] != "netflag"]
        if non_flag_attached:
            raise MoveRefused(
                f"the wire {segment.primitive_id} carries a non-group attachment on "
                "one of its reported points: "
                + "; ".join(
                    f"{what} on ({point[0]:g},{point[1]:g})"
                    for _kind, what, point in non_flag_attached
                )
                + " — 线点上的附着不会被重画保留（重画是正交重建，不是原路径回放）；"
                "netlabel / 认不出的图元 v1 一律拒绝（本机 sch_PrimitiveNetLabel "
                "连读都不存在，SKILL 坑 9）"
            )
        # LW7-MOVE-NETFLAG: netflags on this wire stay on the canvas (unless a
        # move-with-group op moves them with the stub). Their fixed anchors must
        # be explicit vertices of the redrawn polyline so copper contact and
        # after-proof both re-find them. Flags directly on a group pin have no
        # fixed leg of their own in v1 without an explicit move-with-group row.
        stationary_flag_anchors: list[tuple[float, float]] = []
        for item in netflag_items:
            if item.primitive_id in moving_flag_ids:
                continue
            if not any(patchpin.same_point(p, item.at) for p in points):
                continue
            if not item.net or (segment.net and item.net != segment.net):
                raise MoveRefused(
                    f"the wire {segment.primitive_id} (net {segment.net!r}) carries "
                    f"netflag {item.primitive_id} displaying net {item.net!r} — "
                    "旗网名与导线网名不一致或为空，不猜电气归属"
                )
            if any(patchpin.same_point(item.at, hp) for _hit, hp in touched.hits):
                raise MoveRefused(
                    f"netflag {item.primitive_id} ({item.net!r}) at "
                    f"({item.at[0]:g}, {item.at[1]:g}) sits directly on a group pin "
                    "that is moving — 直压移动脚的旗请用 move-with-group 附件决策，不猜留点"
                )
            anchor_pt = (float(item.at[0]), float(item.at[1]))
            if not any(patchpin.same_point(a, anchor_pt) for a in stationary_flag_anchors):
                stationary_flag_anchors.append(anchor_pt)
        if len(distinct) == 2:
            if wire_routes is not None and segment.primitive_id in wire_routes:
                raise MoveRefused(
                    f"wire_routes[{segment.primitive_id}] is only for boundary wires, not internal wires"
                )
            (name_a, pin_a), point_a = distinct[0]
            (name_b, pin_b), point_b = distinct[1]
            start_a = moved(point_a)
            start_b = moved(point_b)
            declared = declared_paths.get(segment.primitive_id)
            if declared is not None:
                # 711J: the run was judged (moved pins + translated T) before any
                # sibling anchor was read off it; here it is drawn exactly as
                # declared — never searched for, never repaired.
                moves.append(WireMove(
                    primitive_id=segment.primitive_id, net=segment.net,
                    points_before=tuple(points), points_after=declared,
                    why=(
                        f"internal wire ({name_a}.{pin_a} ↔ {name_b}.{pin_b}): the "
                        "run is the agent's declared wirePaths, point for point, and "
                        "it keeps the existing T at its translated position "
                        + ", ".join(
                            f"({point[0] + dx:g}, {point[1] + dy:g})"
                            for point in internal_declared[segment.primitive_id][1]
                        )
                    ),
                ))
                continue
            # 112: both ends move, so the wire is still redrawn rather than
            # replayed — but now against the page instead of blindly. The group's
            # own origins and both new pin points are excluded, so the search is
            # about the rest of the page: a body it slid onto, or a neighbour's.
            route = (
                _route_via_flags(
                    start_a, start_b, stationary_flag_anchors,
                    segment.net, route_field, wire_id=segment.primitive_id,
                )
                if stationary_flag_anchors
                else addcomponent.wire_route(
                    start_a, start_b,
                    avoid=route_field(segment.net, start_a, start_b),
                )
            )
            if route is None:
                raise MoveRefused(
                    f"the internal wire {segment.primitive_id} ({name_a}.{pin_a} ↔ "
                    f"{name_b}.{pin_b}) has no clean path between its moved pins that "
                    "avoids what the page already carries — 没有净通路就不画"
                )
            moves.append(WireMove(
                primitive_id=segment.primitive_id, net=segment.net,
                points_before=tuple(points), points_after=tuple(route),
                why=(
                    f"internal wire ({name_a}.{pin_a} ↔ {name_b}.{pin_b}): both ends are on "
                    "the group, so it is redrawn orthogonally between the moved pins"
                ),
            ))
            continue
        (name, number), pin_point = distinct[0]
        # Only a real endpoint can be the far end of this boundary wire. Taking
        # the Euclidean-farthest *point* can select a bend and leave the actual
        # far pin dangling (measured on the V4 LED_A bent carrier).
        far_point = _far_endpoint(points, pin_point)
        if patchpin.same_point(far_point, pin_point):
            raise MoveRefused(
                f"the wire {segment.primitive_id} on {name}.{number} reports no other point, "
                "so there is nowhere to redraw it to — v1 不猜"
            )
        action_op = ops_by_wire.get(segment.primitive_id)
        # 700T3: a wire-carried Name ATTR is a **centre** text, not a far-end
        # primitive. Its keep anchor is where the text stays, while the wire is
        # still redrawn to its original far endpoint (the redraw must not stop at
        # the text or the far pin dangles). The one definition lives in
        # `_boundary_target_point`, shared with the 700AF anchor pre-check.
        target_point = _boundary_target_point(far_point, action_op)
        start_at = moved(pin_point)
        if action_op is not None and action_op.action == "move-with-group":
            if repose is not None:
                raise MoveRefused(
                    f"the wire {segment.primitive_id} carries "
                    f"{action_op.kind} {action_op.primitive_id} as move-with-group, "
                    "but a v2 re-orientation only keeps attachments — an attachment "
                    "travelling with a rotating part is not measured"
                )
            # 700S1: the verified row says this boundary wire is a two-point
            # straight stub whose other end is the attachment, so both ends
            # travel by the group's delta. No route search is allowed here —
            # looking for another position is exactly what the task forbids.
            moves.append(WireMove(
                primitive_id=segment.primitive_id, net=segment.net,
                points_before=tuple(points),
                points_after=(start_at, target_point),
                why=(
                    f"boundary stub carrying {action_op.kind} "
                    f"{action_op.primitive_id}: both ends move by the group's delta "
                    f"({dx:g}, {dy:g}) — the stub is translated, not re-routed"
                ),
            ))
            continue
        declared = declared_paths.get(segment.primitive_id)
        if declared is not None:
            # 700Z: the agent already decided this path. The planner judges it
            # against the page it can read — start on the pin the rotation
            # creates, end on the original far endpoint (or the keep anchor) —
            # and then draws **exactly** those points. It never searches, never
            # inserts a bend and never falls back to `wire_route`: a silent
            # correction would make the plan disagree with the order that was
            # accepted, and the after-proof would be proving a different run.
            if action_op is not None and action_op.action == "move-with-group":
                raise MoveRefused(
                    f"wire_paths[{segment.primitive_id}] cannot replace a "
                    "translated attachment stub"
                )
            anchor = anchors_by_id.get(segment.primitive_id)
            if anchor is None:
                # No derived anchor row: the shape is one the loop refuses
                # elsewhere (internal / translated stub / degenerate). Keep the
                # historical strict pair so nothing is drawn unverified.
                if not patchpin.same_point(declared[0], start_at):
                    raise MoveRefused(
                        f"wire_paths[{segment.primitive_id}] starts at "
                        f"({declared[0][0]:g}, {declared[0][1]:g}); the rotated "
                        f"{name}.{number} pin is at ({start_at[0]:g}, "
                        f"{start_at[1]:g}) — a declared path must start on the pin "
                        "the re-orientation creates"
                    )
                if not patchpin.same_point(declared[-1], target_point):
                    raise MoveRefused(
                        f"wire_paths[{segment.primitive_id}] ends at "
                        f"({declared[-1][0]:g}, {declared[-1][1]:g}); the wire's own "
                        f"endpoint is ({target_point[0]:g}, {target_point[1]:g}) — a "
                        "declared path must end where the wire ended (or on its keep "
                        "anchor), or it redraws the connection onto nothing"
                    )
            # Otherwise `_declared_anchor_problems` already proved the two ends:
            # the rotated pin and the original far endpoint (or keep anchor), or
            # exactly one of the two 700AF exemptions for that one end. The
            # strict pair above would refuse the exemption it just accepted.
            _require_anchors_on_declared(
                segment.primitive_id, declared, stationary_flag_anchors,
            )
            route = declared
        elif wire_routes is not None and segment.primitive_id in wire_routes:
            if action_op is not None and action_op.action == "move-with-group":
                raise MoveRefused(
                    f"wire_routes[{segment.primitive_id}] cannot replace a translated attachment stub"
                )
            if start_at[0] != target_point[0] and start_at[1] != target_point[1]:
                raise MoveRefused(
                    f"wire_routes[{segment.primitive_id}] asks for a straight wire but "
                    f"({start_at[0]:g},{start_at[1]:g}) → ({target_point[0]:g},{target_point[1]:g}) "
                    "is not axis-aligned"
                )
            _require_anchors_on_declared(
                segment.primitive_id, (start_at, target_point), stationary_flag_anchors,
            )
            route = (start_at, target_point)
        elif stationary_flag_anchors:
            route = _route_via_flags(
                start_at, target_point, stationary_flag_anchors,
                segment.net, route_field, wire_id=segment.primitive_id,
            )
        else:
            route = addcomponent.wire_route(
                start_at, target_point,
                avoid=route_field(segment.net, start_at),
            )
        if route is None:
            raise MoveRefused(
                f"the boundary wire {segment.primitive_id} on {name}.{number} has no "
                f"clean path from its moved pin ({start_at[0]:g}, {start_at[1]:g}) back "
                f"to ({target_point[0]:g}, {target_point[1]:g}) that avoids what the page "
                "already carries — 没有净通路就不画：一条穿体的线看着像接上了，其实没有"
            )
        why = (
            f"boundary wire: redrawn orthogonally from the moved {name}.{number} pin to "
            f"its original far point ({target_point[0]:g}, {target_point[1]:g})"
        )
        if action_op is not None:
            why += (
                f"; keeps {action_op.kind} {action_op.primitive_id} at its fixed anchor"
            )
        if declared is not None:
            why += "; the run is the agent's declared wirePaths, point for point"
            anchor = anchors_by_id.get(segment.primitive_id)
            if anchor is not None:
                if not patchpin.same_point(declared[0], start_at):
                    why += (
                        "; its first point is the declared same-net trunk's "
                        "interior vertex (the shared straight run)"
                    )
                if not patchpin.same_point(declared[-1], target_point):
                    why += (
                        "; its last point is an existing endpoint of an "
                        "unaffected same-net wire"
                    )
        moves.append(WireMove(
            primitive_id=segment.primitive_id, net=segment.net,
            points_before=tuple(points), points_after=tuple(route),
            why=why,
        ))
    if repose is not None:
        problems = _sibling_route_problems(moves, sanctioned=sanctioned)
        if problems:
            raise MoveRefused(
                "the re-orientation's own redraws would join each other on the "
                "page: " + "; ".join(problems)
                + " — 兄弟导线在非共享端点相遇就是未声明的 T（编辑器会接上），"
                "180° 共线重叠同样算短接；没有合法路就不画"
            )
    return moves


def _numbers_of(text: str) -> list[float]:
    """The numbers in a ``"... at (x, y)"`` description (diagnostic only)."""
    out: list[float] = []
    for chunk in text.replace("(", " ").replace(")", " ").replace(",", " ").split():
        try:
            out.append(float(chunk))
        except ValueError:
            continue
    return out


def _at_point(what: str, point: tuple[float, float]) -> bool:
    numbers = _numbers_of(what)
    if len(numbers) < 2:
        return False
    return patchpin.same_point((numbers[-2], numbers[-1]), point)


def _point_on_host_run(
    geometry: Any, primitive_id: str, point: tuple[float, float]
) -> bool:
    """Is point on the actual drawn run of one host wire (not a point-set diagonal)?"""
    for entry in (geometry or {}).get("wires") or []:
        state = _state_of(entry)
        if str(entry.get("primitiveId") or state.get("PrimitiveId") or "") != primitive_id:
            continue
        segments = drawlint.Wire(primitive_id, state).segments
        return any(_on_stub(point, start, end) for start, end in segments)
    return False


def check_target_free(
    geometry: Any,
    group: Sequence[Part],
    dx: float,
    dy: float,
    *,
    attachment_ops: Sequence[Any] = (),
    wire_ops: Sequence[Any] = (),
    to_rotation: float | None = None,
) -> None:
    """Refuse a target area that overlaps something (029's rules, same reason).

    Two legs, both measured elsewhere: 029's `is_free` (clear of every *origin* and
    wire vertex, with the group's own taken out), and the geometry's own bounding
    boxes with the page frame excluded — the frame covers the whole sheet and
    honouring it would refuse every move (036's lesson).

    ``attachment_ops`` (700T2) adds the attachments that ride with the group: each
    ``move-with-group`` target is checked by the same two legs, and the group's
    **own** old poses plus those attachments' old poses are excluded from the
    occupied set — they are vacating those points with the move. A ``keep`` row
    moves nothing and is not checked as a target. The current live page is judged
    here on its own; the after-proof is never a substitute for this read.
    """
    moving = [
        item for item in attachment_ops
        if item.action in ("move-with-group", "move-to")
    ]
    repose = _repose_rotation(geometry, group, to_rotation)
    group_ids = {item.primitive_id for item in group}
    own_ids = group_ids | {item.primitive_id for item in moving}
    own_points = {item.at for item in group} | {
        tuple(item.from_at) for item in moving if item.from_at is not None
    }
    if attachment_ops:
        # A point on a wire this very plan deletes is vacated, not foreign
        # occupancy. Without attachment rows the 037 reading stays unchanged.
        own_points |= {
            tuple(point)
            for operation in wire_ops
            for point in operation.points_before
        }
    occupied = [
        point for point in addcomponent.occupied_points(geometry)
        if point not in own_points
        and not any(
            _point_on_host_run(geometry, operation.primitive_id, point)
            for operation in (wire_ops if attachment_ops else [])
        )
    ]
    boxes = blocked_boxes(geometry, skip_ids=sheet_ids(geometry) | own_ids)
    for part in group:
        target = (part.x + dx, part.y + dy)
        if not addcomponent.is_free(target[0], target[1], occupied):
            raise MoveRefused(
                f"{part.designator}'s target ({target[0]:g}, {target[1]:g}) is occupied — "
                "目标位压着既有图元；v1 不猜，挪开或换 delta"
            )
        if inside_any(target, boxes):
            raise MoveRefused(
                f"{part.designator}'s target ({target[0]:g}, {target[1]:g}) falls inside "
                "another primitive's bounding box — 目标位压图元（geometry bbox 干涉）"
            )
        if repose is not None:
            own_box = _geometry_box(geometry, part.primitive_id)
            if own_box is None:
                raise MoveRefused(
                    f"{part.designator}'s own body box is not in this geometry dump — "
                    "without it the rotated target body/bbox cannot be checked, and "
                    "checking only the origin is exactly the gap a v2 move must not "
                    "repeat"
                )
            target_box = _repose_box(
                own_box, (part.x, part.y), repose[1], dx, dy,
            )
            hit = next(
                (
                    box for box in boxes
                    if _boxes_overlap(
                        target_box, box, addcomponent.LANDING_CLEARANCE,
                    )
                ),
                None,
            )
            if hit is not None:
                raise MoveRefused(
                    f"{part.designator}'s rotated body box {target_box!r} overlaps "
                    f"another primitive's bounding box {hit!r} — 旋转后的目标 body "
                    "压图元（bbox 干涉）；只检查原点会漏掉旋转后的占据范围"
                )
    for item in moving:
        target = item.to_at or (0.0, 0.0)
        if not addcomponent.is_free(target[0], target[1], occupied):
            raise MoveRefused(
                f"the {item.kind} {item.primitive_id}'s target "
                f"({target[0]:g}, {target[1]:g}) is occupied — 附件目标位压着别的件、"
                "附件或导线点；v1 不猜"
            )
        if inside_any(target, boxes):
            raise MoveRefused(
                f"the {item.kind} {item.primitive_id}'s target "
                f"({target[0]:g}, {target[1]:g}) falls inside another primitive's "
                "bounding box — 附件目标位压图元（geometry bbox 干涉）"
            )


def islands(live: Mapping[tuple[str, str], str]) -> dict[tuple[str, str], frozenset[tuple[str, str]]]:
    """``pin -> the pins it shares a net with`` from the editor's own netlist.

    Read by **name** and stored as **pins**: two pins on an unnamed net read the
    same ``$61N2``-style name, a pin that reaches nothing reads ``""``, and an
    empty reading means "no mates" rather than "in an island with every other
    unattached pin" (the whole reason 035/036 compare islands, not names).
    """
    by_name: dict[str, set[tuple[str, str]]] = {}
    for pin, name in live.items():
        if name:
            by_name.setdefault(str(name), set()).add(pin)
    out: dict[tuple[str, str], frozenset[tuple[str, str]]] = {}
    for pin, name in live.items():
        mates = by_name.get(str(name), set()) if name else set()
        out[pin] = frozenset(mate for mate in mates if mate != pin)
    return out


def pin_key(text: str) -> tuple[str, str]:
    """``"DESIGNATOR.NUMBER"`` -> ``(designator, number)`` — the draw line's one ruler.

    Delegates to :func:`boardwise.engines.patchpin.split_pin_ref` so a plan's
    island pin, a plan's ``toPin`` and a subcircuit's node member are read the
    same way: split on the **last** dot (``"U1.1.2"`` is ``U1.1``/``2``, never
    ``U1``/``1.2``) and the pin number re-spelled (``"01"`` is ``"1"``). This
    used to split on the first dot and hand back whatever followed, which read a
    dotted designator as a pin number (571-D-3).
    """
    return patchpin.split_pin_ref(text)


def plan_islands(
    live: Mapping[tuple[str, str], str],
    group: Sequence[Part],
    pins: Mapping[str, Mapping[str, tuple[float, float]]],
) -> list[PlanIsland]:
    """The identity claim: every group pin and the mates it has right now."""
    reading = islands(live)
    out: list[PlanIsland] = []
    for part in group:
        for number in sorted(pins.get(part.designator) or {}):
            key = (part.designator, number)
            mates = sorted(".".join(mate) for mate in reading.get(key, frozenset()))
            out.append(PlanIsland(pin=f"{part.designator}.{number}", mates=mates))
    return out


def wire_attr_replacements(
    geometry: Any, wire_ops: Sequence[Any], op: Any
) -> list[Attachment]:
    """The after-page Name ATTR candidates for one planned wire-attr keep (700T3).

    A wire-carried Name ATTR is deleted with its wire and the redraw hands back
    a **new** primitive id, so the old id is not an identity the postcondition
    can demand. What it can demand is one, and only one, ATTR that still says the
    same thing — same kind/net, at the row's ``to`` point, same rotation, parented
    by a wire whose ordered points are exactly one of the plan's redrawn wires,
    and with its text actually on that wire's drawn run. Zero candidates or two
    are a refusal; the caller never picks.
    """
    redrawn: dict[str, Any] = {}
    for wire_op in wire_ops:
        if wire_op.net != op.net:
            continue
        for segment in patchpin.wire_segments(geometry):
            if segment.net != op.net:
                continue
            if not _same_wire_points(segment.points, wire_op.points_after):
                continue
            redrawn[segment.primitive_id] = segment
    out: list[Attachment] = []
    for item in attachments(geometry):
        if item.carrier != "wire-attr" or item.kind != op.kind or item.net != op.net:
            continue
        if not _same_points(item.at, op.to_at):
            continue
        if abs(item.rotation - float(op.from_rotation)) > 1e-6:
            continue
        segment = redrawn.get(item.parent_id)
        if segment is None or not _point_on_runs(item.at, segment):
            continue
        out.append(item)
    return out


def netflag_replacements(
    geometry: Any, wire_ops: Sequence[Any], op: Any, *, power_kind: str = ""
) -> list[Attachment]:
    """The after-page flags a planned netflag ``move-with-group`` may become.

    The host refuses ``sch.modify_primitive`` on a net flag, so the supported
    write is ``sch.delete_primitives`` + ``sch.place_power`` and the page hands
    back a **new** primitive id. That is not a free-form id change: the
    replacement must be the one flag with

    * the same kind (``netflag``) and the same displayed net;
    * its point exactly at the row's ``to``, with the recorded rotation;
    * that point on an **endpoint** of the wire this plan redrew (the wire is
      named by ``op.wire_id``; its ``points_after`` may be read end-for-end).

    Zero or several candidates is a refusal — the caller never picks one.
    """
    wire = next((item for item in wire_ops if item.primitive_id == op.wire_id), None)
    if wire is None or op.to_at is None or not wire.points_after:
        return []
    runs = [
        segment for segment in patchpin.wire_segments(geometry)
        if _same_wire_points(segment.points, wire.points_after)
    ]
    if not runs:
        return []
    out: list[Attachment] = []
    for item in attachments(geometry):
        if item.kind != "netflag" or item.kind != op.kind or item.net != op.net:
            continue
        if power_kind and item.power_kind != power_kind:
            continue
        # 700T4: the old id is not a replacement. The delete has to have taken,
        # otherwise the page holds two flags and the range guard must see it.
        if item.primitive_id == op.primitive_id:
            continue
        if not _same_points(item.at, op.to_at):
            continue
        if abs(item.rotation - float(op.from_rotation)) > 1e-6:
            continue
        if not any(
            _same_points(item.at, segment.points[0])
            or _same_points(item.at, segment.points[-1])
            for segment in runs
        ):
            continue
        out.append(item)
    return out


def postcondition_problems(
    plan: Any,
    *,
    geometry: Any,
    live: Mapping[tuple[str, str], str],
    before_geometry: Any = None,
    to_host_rotation: Mapping[str, float] | None = None,
) -> dict[str, list[str]]:
    """Is the group where the plan says, with the connections it promised?

    One function, called twice: **before** the writes (a repeat run answers
    `already_applied`) and **after** them (the read-back). Two legs, both
    required (036's rule):

    * ``canvas`` — every moved part is at its planned point with the rotation it
      had, every redrawn wire has an endpoint at both ends it promised, and every
      wire the plan took off is **gone** — the original primitive id may not
      still be on the page beside its redrawn copy (坑 46, the check `draw
      discard` does in its `discard_incomplete` read-back); when the plan carries
      attachment rows (700T2) it additionally requires every one of them to still
      be on the page with its kind/net/rotation unchanged, at its ``to`` point,
      with a wire of that net ending on it (the keep's fixed far endpoint and the
      move's stub end answer to the same check);
    * ``live`` — for every pin the plan recorded, the editor's own netlist still
      shows exactly the mates it had. This is the acceptance's main judgement: a
      move must not change a single connection.
    """
    canvas: list[str] = []
    live_problems: list[str] = []
    page = poses(geometry)
    for item in plan.change.moves:
        part = page.get(item.designator)
        if part is None:
            canvas.append(f"{item.designator} is not on the page")
            continue
        target = item.to_at or (0.0, 0.0)
        if (part.x, part.y) != target:
            canvas.append(
                f"{item.designator} is at ({part.x:g}, {part.y:g}), not where the plan put "
                f"it ({target[0]:g}, {target[1]:g})"
            )
        if item.move_version == 2:
            # 700V3: a v2 row states **file** angles; the page reports the host's
            # raw angle. The caller converts once (`editor_pose`) and hands the
            # result in, because this module never imports the drawing engine —
            # a missing entry is a stated problem, never a silent pass.
            host_target = (
                None if to_host_rotation is None
                else to_host_rotation.get(item.designator)
            )
            if host_target is None:
                canvas.append(
                    f"{item.designator} is a moveVersion 2 row and the caller states "
                    "no host angle for it — the page's raw angle cannot be compared "
                    "to a file angle, so the re-orientation is unproven"
                )
            elif abs(part.rotation - float(host_target)) > 1e-6:
                canvas.append(
                    f"{item.designator} is rotated {part.rotation:g}° on the page, not "
                    f"the {float(host_target):g}° its file angle "
                    f"{float(item.to_rotation):g}° is handed to the host as — the "
                    "re-orientation did not land or landed at another angle"
                )
        elif abs(part.rotation - item.from_rotation) > 1e-6:
            canvas.append(
                f"{item.designator} is rotated {part.rotation:g}°, not the "
                f"{item.from_rotation:g}° the plan recorded — a local move does not "
                "re-orient"
            )
    for op in plan.change.wire_ops:
        if op.primitive_id and patchpin.primitive_present(geometry, op.primitive_id):
            # 坑 46, the half `draw discard` already enforces (cli.py's
            # `discard_incomplete` read-back): the plan takes the original wire
            # **off** the page before drawing its replacement, so the original id
            # must not be there any more. A delete that did not take leaves the
            # old wire beside its redrawn copy — the two carry the same net and
            # run next to each other, which is a short, and the canvas leg used
            # to answer this plan satisfied while the page held both.
            canvas.append(
                f"the wire {op.primitive_id} the plan takes off the page is still on it — "
                "the delete did not take, and the old wire plus the redrawn copy is a "
                "short (坑 46)"
            )
        if not op.points_after:
            continue
        for point in (op.points_after[0], op.points_after[-1]):
            # 635B-01: the plan states the net the redrawn conductor carries, and
            # the write hands that name to `sch.place_wire`. Until now this leg
            # asked only "is there a wire ending here", so a page holding the right
            # geometry under the **wrong** net answered satisfied — and the netlist
            # leg reads pins, not wires, so nothing else could see it either.
            if patchpin.wire_endpoints_on_pin(geometry, point, op.net):
                continue
            under_another_name = (
                patchpin.wire_endpoints_on_pin(geometry, point, "") if op.net else []
            )
            if under_another_name:
                # Name the nets the page actually carries, not just the wire ids:
                # "some wire of another name is here" is the fact, and the wrong
                # name is what the reader has to see to believe it.
                named = {name for name in under_another_name}
                carried = ", ".join(
                    f"{segment.primitive_id} ({segment.net!r})"
                    for segment in patchpin.wire_segments(geometry)
                    if segment.primitive_id in named
                )
                canvas.append(
                    f"a wire ends at ({point[0]:g}, {point[1]:g}) but none of it is net "
                    f"{op.net!r}: the page carries {carried} there, and the plan redraws "
                    f"{op.primitive_id} as a {op.net!r} conductor (635B-01)"
                )
            else:
                canvas.append(
                    f"no wire ends at ({point[0]:g}, {point[1]:g}) — the plan redraws "
                    f"{op.primitive_id} to there"
                )
    # 700T2: every attachment row the plan carries, read back by id. `keep` and
    # `move-with-group` answer to the same four facts — the id is still there,
    # kind/net did not change, the rotation did not change, and the pose is the
    # row's `to` (the same point as `from` for a keep) — plus the connection the
    # redrawn wire owes it: a wire of that net has to end **on** the attachment's
    # point, which is the keep's fixed far endpoint and the move's stub end alike.
    before_rows: dict[str, Attachment] = {}
    if before_geometry is not None:
        for item in attachments(before_geometry):
            before_rows.setdefault(item.primitive_id, item)
    for op in plan.change.attachment_ops:
        # 700T3: a wire-attr keep may change id with the redraw the plan itself
        # ordered. It is recognised from the **pre-write** page (the caller hands
        # it in as `before_geometry`); a repeat run whose old id is already gone
        # still answers through the unique-replacement proof below.
        planned = before_rows.get(op.primitive_id)
        wire_attr = bool(planned and planned.carrier == "wire-attr")
        if not wire_attr and before_geometry is not None and op.action == "keep":
            wire_attr = bool(
                op.primitive_id not in before_rows
                and wire_attr_replacements(geometry, plan.change.wire_ops, op)
            )
        if wire_attr:
            candidates = wire_attr_replacements(geometry, plan.change.wire_ops, op)
            if len(candidates) != 1:
                canvas.append(
                    f"the wire-carried Name ATTR {op.primitive_id} ({op.net!r}) needs "
                    f"exactly one ATTR of the same kind/net at the plan's point, on the "
                    f"redrawn wire's run, with rotation {float(op.from_rotation):g}° — "
                    f"found {len(candidates)}; 换 id 只允许这一种唯一替换"
                )
            continue
        rows = [item for item in attachments(geometry)
                if item.primitive_id == op.primitive_id]
        if not rows and op.action == "move-with-group" and op.kind == "netflag":
            # 700T4: a netflag move-with-group is delete + `sch.place_power`, so
            # the id is expected to change. Only the unique same-kind/net point/
            # rotation flag ending the redrawn wire may stand in for it; a
            # `keep` row never gets this door and still requires its old id.
            target = op.to_at or (0.0, 0.0)
            candidates = netflag_replacements(
                geometry, plan.change.wire_ops, op,
                power_kind=planned.power_kind if planned else "",
            )
            if len(candidates) != 1:
                canvas.append(
                    f"the netflag {op.primitive_id} ({op.net!r}) was replaced by "
                    "delete + place_power, so it needs exactly one netflag of the same "
                    f"kind/net at ({target[0]:g}, {target[1]:g}) with rotation "
                    f"{float(op.from_rotation):g}° ending the redrawn wire "
                    f"{op.wire_id} — found {len(candidates)}; 换 id 只允许这一种唯一替换"
                )
            continue
        if not rows:
            canvas.append(
                f"the {op.kind} {op.primitive_id} ({op.net!r}) the plan keeps or carries is "
                "not on the page — the attachment vanished"
            )
            continue
        if len(rows) > 1:
            canvas.append(
                f"{len(rows)} attachments report the id {op.primitive_id!r} — the row "
                "cannot name which of them is the planned one"
            )
            continue
        item = rows[0]
        if item.kind != op.kind:
            canvas.append(
                f"{op.primitive_id} reads as a {item.kind!r}, not the planned {op.kind!r}"
            )
        if item.net != op.net:
            canvas.append(
                f"{op.primitive_id} displays net {item.net!r}, not the planned {op.net!r}"
            )
        if abs(item.rotation - float(op.from_rotation)) > 1e-6:
            canvas.append(
                f"{op.primitive_id} is rotated {item.rotation:g}°, not the "
                f"{float(op.from_rotation):g}° the plan recorded — a local move does not "
                "re-orient an attachment"
            )
        target = op.to_at or (0.0, 0.0)
        if not _same_points(item.at, target):
            canvas.append(
                f"{op.primitive_id} is at ({item.at[0]:g}, {item.at[1]:g}), not where the "
                f"plan puts it ({target[0]:g}, {target[1]:g})"
            )
            continue
        if patchpin.wire_endpoints_on_pin(geometry, target, op.net):
            continue
        if op.kind == "netflag" and patchpin.wire_endpoints_on_pin(geometry, target, ""):
            # 700T3: V4 reports a VIN/GND conductor as ``Net=""``; the flag's own
            # displayed name is the net (the same reading the plan's empty wire
            # row uses). The flag still has to be the planned id at the planned
            # point — only the "which name does the copper print" half is
            # answered by the flag, never by inventing a wire name.
            continue
        canvas.append(
            f"no wire of net {op.net!r} ends at ({target[0]:g}, {target[1]:g}) — the "
            f"attachment {op.primitive_id} was {'kept' if op.action == 'keep' else 'carried'}"
            " but the redrawn conductor did not land on it"
        )
    reading = islands(live)
    for island in plan.change.islands:
        key = pin_key(island.pin)
        now = sorted(".".join(mate) for mate in reading.get(key, frozenset()))
        if now != sorted(island.mates):
            live_problems.append(
                f"{island.pin}'s net changed company: it had {island.mates or 'no mates'}, "
                f"now {now or 'no mates'} — 移动不许改任何连接"
            )
    return {"canvas": canvas, "live": live_problems}


def all_satisfied(problems: Mapping[str, Sequence[str]]) -> bool:
    return not any(problems.get(leg) for leg in ("live", "canvas"))


def netlist_differences(
    before: Mapping[tuple[str, str], str],
    after: Mapping[tuple[str, str], str],
) -> list[str]:
    """Did any pin's company change between two readings? (the in-run check)

    The whole-project version of the identity claim: every pin that appears in
    both readings must share its net with exactly the same pins. The move changes
    *positions*, never connections, so a difference here is the accident this
    slice exists to catch — reported pin by pin, not as a count.
    """
    before_islands = islands(before)
    after_islands = islands(after)
    problems: list[str] = []
    for pin in sorted(set(before_islands) & set(after_islands)):
        if before_islands[pin] != after_islands[pin]:
            problems.append(
                f"{'.'.join(pin)}: had {sorted('.'.join(m) for m in before_islands[pin]) or 'no mates'}"
                f", now {sorted('.'.join(m) for m in after_islands[pin]) or 'no mates'}"
            )
    for pin in sorted(set(before_islands) - set(after_islands)):
        problems.append(f"{'.'.join(pin)} disappeared from the editor's own netlist")
    for pin in sorted(set(after_islands) - set(before_islands)):
        problems.append(f"{'.'.join(pin)} appeared in the editor's own netlist")
    return problems


def wire_op_from(move: WireMove) -> PlanWireOp:
    return PlanWireOp(
        primitive_id=move.primitive_id, kind="redraw", net=move.net,
        points_before=list(move.points_before), points_after=list(move.points_after),
    )


# ------------------------------------------------------- move-after (700S2B)
#
# The layer between "a move-block ChangePlan was verified" and "the drawing it
# produces can be checked offline": a projection, not a second model.  Every
# coordinate after the move comes from exactly one place — a plan row that was
# checked against the before plan field by field — and every identity the plan
# does not account for is a named refusal, never an exception to the rule.

#: What :func:`review_move_after` writes into the plan's evidence slot.  The
#: name says which question was answered (readability hard constraints + the
#: 700S2A collinear gate + pin identity); it deliberately does not say "the
#: picture is right", because no offline check can claim that.
MOVE_AFTER_CHECKER = "boardwise-move-after/1"


@dataclass(frozen=True)
class MoveAfterReview:
    """One review of a projected after plan (700S2B).

    ``plan`` is a **copy** of the after plan carrying this review's evidence;
    ``check`` is the merged readability result (700S2A's collinear gate added,
    stable-sorted by :data:`readability.HARD_KINDS`); ``identity_differences``
    names every pin whose company, presence or wired state changed, plus any
    part-owned text that did not follow its part.  ``ok`` is the only verdict,
    and it is exactly ``not identity_differences and check.ok``.
    """

    plan: LayoutPlan
    check: readability.CheckResult
    identity_differences: tuple[str, ...]
    ok: bool


def _plane_points(name: str, value: Any) -> list[tuple[float, float]]:
    """A finite, >=2-point polyline with no zero-length run, or a named refusal."""
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        raise MoveRefused(
            f"{name} is {value!r} — a redrawn wire is at least two points"
        )
    out: list[tuple[float, float]] = []
    for index, point in enumerate(value):
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise MoveRefused(f"{name}[{index}] is {point!r}, not an (x, y) pair")
        x, y = point
        if (
            isinstance(x, bool) or isinstance(y, bool)
            or not isinstance(x, (int, float)) or not isinstance(y, (int, float))
            or not math.isfinite(float(x)) or not math.isfinite(float(y))
        ):
            raise MoveRefused(f"{name}[{index}] is {point!r} — coordinates are finite numbers")
        out.append((float(x), float(y)))
    for index in range(1, len(out)):
        if patchpin.same_point(out[index - 1], out[index]):
            raise MoveRefused(
                f"{name}[{index}] repeats the previous point "
                f"({out[index][0]:g}, {out[index][1]:g}) — a zero-length run is not a wire"
            )
    return out


def _layout_index_map(
    name: str, mapping: Mapping[str, int] | None, length: int
) -> dict[str, int]:
    """``primitiveId -> index`` as the caller stated it, checked for the obvious rot.

    The mapping is the **only** correspondence between a plan row's canvas id and
    a :class:`LayoutPlan` list index (a LayoutPlan label/power symbol carries no
    canvas id), so every way it can be wrong is named: not a mapping, an empty
    id, a non-integer index, an out-of-range index, two ids on one index.
    """
    if mapping is None:
        return {}
    if not isinstance(mapping, Mapping):
        raise MoveRefused(
            f"{name} must be a mapping primitiveId -> index, got "
            f"{type(mapping).__name__}"
        )
    out: dict[str, int] = {}
    claimed: dict[int, str] = {}
    for key, value in mapping.items():
        if not isinstance(key, str) or not key.strip():
            raise MoveRefused(
                f"{name} is keyed {key!r} — an empty primitiveId cannot be resolved"
            )
        if isinstance(value, bool) or not isinstance(value, int):
            raise MoveRefused(
                f"{name}[{key!r}] is {value!r}; an index is an integer"
            )
        if value < 0 or value >= length:
            raise MoveRefused(
                f"{name}[{key!r}] is {value}, outside 0..{length - 1} — "
                "the before plan has no such entry"
            )
        if value in claimed:
            raise MoveRefused(
                f"{name} maps both {claimed[value]!r} and {key!r} to index {value} — "
                "two plan rows cannot name one drawing object"
            )
        claimed[value] = key
        out[key.strip()] = value
    return out


def _point_on_runs(
    point: tuple[float, float],
    source: Any,
) -> bool:
    """Does this point lie on a drawn straight run (ends included)?

    ``source`` may be a ``patchpin.WireSegment`` (its ``.runs`` drawn sub-edges
    are used — never the between-run phantom diagonals a flat ``Line`` point
    list creates under consecutive pairing), an explicit sequence of
    ``(start, end)`` runs (such as ``segment.runs``), or a polyline's ordered
    point sequence (``LayoutSegment.points`` / declared ``points_after``),
    whose drawn edges are consecutive pairs.
    """
    if isinstance(source, patchpin.WireSegment):
        runs = source.runs
    else:
        items = list(source or ())
        if not items:
            return False
        first = items[0]
        if (
            isinstance(first, (list, tuple)) and len(first) == 2
            and isinstance(first[0], (list, tuple))
        ):
            runs = items
        else:
            runs = zip(items, items[1:])
    for start, end in runs:
        if _on_stub(point, start, end):
            return True
    return False


def _unnamed_host_wire_proved(before: LayoutPlan, segment: Any) -> bool:
    """Is an empty live wire name provably the after plan's logical net? (700T3)

    V4 reports a VIN/GND wire as ``Net=""``: the name is carried by the flag on
    it, not by the conductor. ``LayoutSegment.net`` is required non-empty, so the
    after input keeps the logical name and the live ``PlanWireOp.net`` is empty.
    The only admissible mapping is a power symbol **on this segment's drawn run**
    whose net is exactly the segment's logical net; no symbol (or a symbol of a
    different name) refuses. This is a per-row proof, never a global "empty means
    anything" rule, and the after segment keeps its logical net.
    """
    names = {
        symbol.net for symbol in before.power_symbols
        if _point_on_runs((symbol.x, symbol.y), segment.points)
    }
    return bool(segment.net) and names == {segment.net}


def _shift_box(box: Sequence[float], dx: float, dy: float) -> tuple[float, float, float, float]:
    return (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)


def _resolved_moves(
    before: LayoutPlan, plan: ChangePlan
) -> dict[int, tuple[PlanMove, Any]]:
    """``part index -> (row, before part)``, with the stale pose judged here.

    A part is resolved by ``reference or part_id`` **uniquely** (the plan uses a
    designator; a plan part's reference is the designator the page shows and its
    part id is the designator the spec assigned).  Two matches are ambiguity, no
    match is a part the plan measured somewhere else, a second row for the same
    part is two moves for one pose, and x/y/rotation that disagree with the
    before plan are stale — a move that was planned against another page.
    """
    out: dict[int, tuple[PlanMove, Any]] = {}
    for index, row in enumerate(plan.change.moves):
        if not isinstance(row, PlanMove):
            raise MoveRefused(
                f"change.moves[{index}] is a {type(row).__name__}, not a PlanMove"
            )
        name = (row.designator or "").strip()
        if not name:
            raise MoveRefused(f"change.moves[{index}] names no part")
        hits = [
            position for position, part in enumerate(before.parts)
            if part.reference == name or part.part_id == name
        ]
        if len(hits) > 1:
            raise MoveRefused(
                f"{name} resolves to {len(hits)} parts in the before plan — "
                "a move has to name one part it can tell apart"
            )
        if not hits:
            raise MoveRefused(
                f"{name} is not in the before plan — a move cannot be projected "
                "onto a part the plan does not place"
            )
        position = hits[0]
        if position in out:
            raise MoveRefused(
                f"{name} is moved by two rows — one part has one pose after the move"
            )
        part = before.parts[position]
        if row.from_at is None or row.to_at is None:
            raise MoveRefused(f"the move of {name} has no from/to point")
        if not _same_points(row.from_at, (part.x, part.y)):
            raise MoveRefused(
                f"{name} is at ({part.x:g}, {part.y:g}) in the before plan but the "
                f"move measured it at ({row.from_at[0]:g}, {row.from_at[1]:g}) — "
                "stale part pose"
            )
        if abs(float(part.rotation) - float(row.from_rotation)) > 1e-6:
            raise MoveRefused(
                f"{name} is rotated {part.rotation:g}° but the move measured "
                f"{row.from_rotation:g}° — stale part pose; a local move does not "
                "re-orient"
            )
        out[position] = (row, part)
    if not out:
        raise MoveRefused("a move-block ChangePlan with no moves projects nothing")
    return out


def layout_after_move(
    before: LayoutPlan,
    plan: ChangePlan,
    *,
    wire_indices: Mapping[str, int],
    pin_tips: Mapping[str, Mapping[str, tuple[float, float]]],
    label_indices: Mapping[str, int] | None = None,
    flag_indices: Mapping[str, int] | None = None,
    target_texts: Sequence[LayoutText] | None = None,
    profiles: Iterable[Any] | None = None,
    circuit: Any = None,
) -> LayoutPlan:
    """Project a verified move-block ChangePlan onto a LayoutPlan (700S2B).

    ``before`` is read, never written: every list on the returned plan is a deep
    copy, and only the rows the plan names are changed.  ``wire_indices`` /
    ``label_indices`` / ``flag_indices`` are the explicit canvas-id to
    LayoutPlan-index maps (the only correspondence there is), and ``pin_tips``
    supplies the before pin coordinates of every moved part — without them a
    power symbol or a label sitting **directly on a moved pin** has no wire to
    travel with and would silently be left at its old point, so such an
    attachment is a named refusal unless an attachment op accounts for it.

    What is checked, in order:

    * the plan is a move-block plan, and every move names one before part whose
      x/y/rotation are the pose the row measured;
    * every wire row's id is mapped once, the segment still carries the row's net
      and its **ordered** points (same-point tolerance, no reordering, no
      phantom diagonal), and no junction already sits on that wire — v1 does not
      guess how a T migrates;
    * every attachment row's kind selects the matching collection, the id is
      mapped there, net + anchor + rotation are the before ones, and the row's
      action is a closed-vocabulary ``keep`` / ``move-with-group`` (the latter
      only translates, by the group delta);
    * every part-owned text follows its part by the same delta, and a moved
      part's text whose anchor (x/y) is absent is refused: its box alone cannot
      prove where the row lands;
    * a label owned by a moved part needs its attachment op — an orphan name is
      a refusal, not a leftover.

    On success the result carries ``route = agent-adjusted``, ``routeDeclared``
    and an **empty** evidence slot (``not-run``); no before evidence is
    inherited.

    ``target_texts`` is optional and belongs to a v2 re-orientation only: rows the
    caller already measured at the target pose (``textmetrics.symbol_rows``) are
    appended for the kinds the before plan does **not** state for that part, and
    an existing row is never replaced. Left out, the projection is exactly the
    old one.
    """
    if not isinstance(before, LayoutPlan):
        raise MoveRefused(
            f"before must be a LayoutPlan, got {type(before).__name__}"
        )
    if not isinstance(plan, ChangePlan):
        raise MoveRefused(
            f"plan must be a ChangePlan, got {type(plan).__name__}"
        )
    if plan.change.kind != MOVE_BLOCK_KIND:
        raise MoveRefused(
            f"the ChangePlan is {plan.change.kind!r}; move-after reads "
            f"{MOVE_BLOCK_KIND!r} only — 别的 kind 没有可投影的 moves/wireOps"
        )
    v2_rows = [
        row for row in plan.change.moves
        if isinstance(row, PlanMove) and getattr(row, "move_version", 1) == 2
    ]
    if v2_rows and len(plan.change.moves) != 1:
        raise MoveRefused(
            f"a v2 rotation names {len(plan.change.moves)} move rows — this build "
            "re-orients a single unmirrored part (one row, one part); a multi-part "
            "repose is not supported and is refused rather than half-projected"
        )
    if not isinstance(pin_tips, Mapping):
        raise MoveRefused(
            "pin_tips must be a mapping {designator: {pin: (x, y)}} covering every "
            f"moved part, got {type(pin_tips).__name__}"
        )

    moves = _resolved_moves(before, plan)
    deltas = {
        (round(row.to_at[0] - row.from_at[0], 6), round(row.to_at[1] - row.from_at[1], 6))
        for row, _part in moves.values()
    }
    if len(deltas) != 1:
        raise MoveRefused(
            f"the move rows state {len(deltas)} different deltas "
            f"({sorted(deltas)}) — a move-block is one group translating by one delta"
        )
    dx, dy = deltas.pop()

    # Direct-pin net labels (offline v2 only).  The plan's readable
    # precondition carries the declared decisions and one digest of their full
    # binding.  The binding is **re-derived** here from before + circuit +
    # profiles + the plan delta; pinTips is not consulted.  No declaration
    # means no direct label is handled, and the old named refusal below stays.
    try:
        direct_rows = directlabels.bindings_for_plan(
            plan, before, circuit, profiles, dx=dx, dy=dy,
        )
    except directlabels.DirectLabelRefused as exc:
        raise MoveRefused(f"direct labels: {exc}") from exc
    direct_index: dict[int, dict[str, Any]] = {}
    if direct_rows is not None:
        if any(
            isinstance(row, PlanMove)
            and (row.move_version == 2 or row.to_rotation is not None)
            for row in plan.change.moves
        ):
            raise MoveRefused(
                "direct labels: directLabelDecisions is a translation-only "
                "statement; a re-orientation is not bound by this projection"
            )
        for row in direct_rows:
            try:
                direct_index[directlabels.label_index(row["id"])] = row
            except (KeyError, directlabels.DirectLabelRefused) as exc:
                raise MoveRefused(f"direct labels: unusable derived row ({exc})") from exc

    moved_part_ids: set[str] = set()
    for _row, part in moves.values():
        moved_part_ids.add(part.part_id)
        if part.reference:
            moved_part_ids.add(part.reference)
    for row in direct_index.values():
        if row["partId"] not in moved_part_ids:
            raise MoveRefused(
                f"direct labels: {row['id']} sits on {row['partId']}.{row['pin']}, "
                "which is not a pin of the moved group — a direct label decision "
                "names the fate of an attachment this move takes off, not a fixed pin"
            )

    # 700V2: one row is a re-orientation only when it says so (version 2 + a
    # quarter-turn target angle). Every other version/angle shape is a refusal
    # here, not a silently translated pose.
    repose: tuple[Any, float] | None = None
    for row, part in moves.values():
        if isinstance(row.move_version, bool) or row.move_version not in (1, 2):
            raise MoveRefused(
                f"change.moves states moveVersion {row.move_version!r}; this build "
                "reads 1 (translate) and 2 (one unmirrored part re-orients) only"
            )
        if row.move_version == 1:
            if row.to_rotation is not None:
                raise MoveRefused(
                    f"the move of {part.reference or part.part_id} is moveVersion 1 "
                    "but states a target angle — a v1 row translates and never "
                    "re-orients"
                )
            continue
        if part.mirror:
            raise MoveRefused(
                f"{part.reference or part.part_id} is mirrored — this build "
                "re-orients an unmirrored part only; a mirrored projection has no "
                "measured contract"
            )
        if row.to_rotation is None:
            raise MoveRefused(
                f"the move of {part.reference or part.part_id} is moveVersion 2 but "
                "states no target angle — the target angle is the whole v2 claim"
            )
        target = _repose_angle(row.to_rotation, "to_rotation")
        current = _repose_angle(
            part.rotation, f"{part.reference or part.part_id}'s rotation",
        )
        if abs(target - current) < 1e-6:
            raise MoveRefused(
                f"the move of {part.reference or part.part_id} wants {target:g}° from "
                f"{current:g}° — the pose does not change, so this is a translation "
                "with a version number, not a re-orientation"
            )
        if (
            abs(row.to_at[0] - row.from_at[0] - dx) > 1e-6
            or abs(row.to_at[1] - row.from_at[1] - dy) > 1e-6
        ):
            raise MoveRefused(
                f"the move of {part.reference or part.part_id} travels "
                f"({row.to_at[0] - row.from_at[0]:g}, "
                f"{row.to_at[1] - row.from_at[1]:g}) but the group delta is "
                f"({dx:g}, {dy:g}) — a rotation turns about the part origin"
            )
        repose = (part, target - current)

    # pin_tips is a guard, not a decoration: it has to cover the moved parts.
    tips: list[tuple[tuple[float, float], str]] = []
    for _position, (row, part) in moves.items():
        table = None
        for key in (row.designator, part.reference, part.part_id):
            if key and key in pin_tips:
                table = pin_tips[key]
                break
        if table is None:
            raise MoveRefused(
                f"pin_tips does not cover {part.part_id!r} (reference {part.reference!r}) "
                "— without the before pin coordinates a direct pin attachment cannot "
                "be detected, and this build refuses to guess"
            )
        if not isinstance(table, Mapping) or not table:
            raise MoveRefused(
                f"pin_tips[{part.part_id!r}] is {table!r}; the before pins of every "
                "moved part are required"
            )
        for number, point in table.items():
            if not isinstance(point, (list, tuple)) or len(point) != 2:
                raise MoveRefused(
                    f"pin_tips[{part.part_id!r}][{number!r}] is {point!r}, not an (x, y) pair"
                )
            x, y = point
            if (
                isinstance(x, bool) or isinstance(y, bool)
                or not isinstance(x, (int, float)) or not isinstance(y, (int, float))
            ):
                raise MoveRefused(
                    f"pin_tips[{part.part_id!r}][{number!r}] is {point!r}, not a point"
                )
            tips.append(((float(x), float(y)), f"{part.part_id}.{number}"))

    # The moved-pin guard uses tips derived from the profiles whenever they are
    # supplied (the offline proof always supplies them): a forged or stale
    # pinTips cannot hide a direct label from this check.
    guard_tips = tips
    if profiles is not None:
        try:
            derived_pins = layoutgeometry.pin_points(before, profiles)
        except ValueError as exc:
            raise MoveRefused(f"direct labels: profile pin tips cannot be derived ({exc})") from exc
        derived_tips: list[tuple[tuple[float, float], str]] = []
        for _row, part in moves.values():
            name = layoutgeometry.designator_of(part)
            for number, point in (derived_pins.get(name) or {}).items():
                derived_tips.append((
                    (float(point[0]), float(point[1])),
                    f"{part.part_id}.{number}",
                ))
        if not derived_tips:
            raise MoveRefused(
                "direct labels: the profiles derive no pin tip for any moved part"
            )
        guard_tips = derived_tips

    wire_map = _layout_index_map("wire_indices", wire_indices, len(before.segments))
    label_map = _layout_index_map("label_indices", label_indices, len(before.labels))
    flag_map = _layout_index_map("flag_indices", flag_indices, len(before.power_symbols))
    both = set(label_map) & set(flag_map)
    if both:
        raise MoveRefused(
            "label_indices and flag_indices both claim "
            + ", ".join(sorted(repr(item) for item in both))
            + " — one canvas id cannot be a label and a flag at once"
        )

    used_wires: dict[int, str] = {}
    wire_points: dict[int, list[tuple[float, float]]] = {}
    for position, row in enumerate(plan.change.wire_ops):
        if not isinstance(row, PlanWireOp):
            raise MoveRefused(
                f"change.wireOps[{position}] is a {type(row).__name__}, not a PlanWireOp"
            )
        if row.kind != "redraw":
            raise MoveRefused(
                f"change.wireOps[{position}].kind is {row.kind!r}; this build reads "
                "'redraw' only"
            )
        primitive_id = (row.primitive_id or "").strip()
        if not primitive_id:
            raise MoveRefused(f"change.wireOps[{position}] names no wire")
        if primitive_id not in wire_map:
            raise MoveRefused(
                f"wire_indices has no index for {primitive_id!r} — 缺映射，"
                "不按顺序猜它是哪一段"
            )
        index = wire_map[primitive_id]
        if index in used_wires:
            raise MoveRefused(
                f"wire_indices maps both {used_wires[index]!r} and {primitive_id!r} "
                f"to segments[{index}] — one wire, one row"
            )
        used_wires[index] = primitive_id
        segment = before.segments[index]
        if row.net != segment.net:
            if row.net == "" and _unnamed_host_wire_proved(before, segment):
                # 700T3: the live conductor is unnamed (V4 VIN/GND) while the
                # after plan keeps the logical name; the flag on this very run
                # proves the mapping. The after segment keeps the logical net.
                pass
            else:
                raise MoveRefused(
                    f"the wire {primitive_id!r} at segments[{index}] carries net "
                    f"{segment.net!r} but the row says {row.net!r} — stale wire"
                )
        measured = _plane_points(
            f"change.wireOps[{position}].pointsBefore", row.points_before
        )
        if not _same_wire_points(measured, segment.points):
            raise MoveRefused(
                f"segments[{index}] is {[tuple(point) for point in segment.points]!r} "
                f"but the row measured {measured!r} — the ordered point set must be "
                "the same, point for point (a whole two-point wire may be reversed; "
                "no other reordering or phantom diagonal): "
                "stale wire points"
            )
        # 700AL: a junction on this run is judged **after** every wireOp is read,
        # against the after rows that re-prove it; see the migration block below.
        wire_points[index] = _plane_points(
            f"change.wireOps[{position}].pointsAfter", row.points_after
        )
    extra_wires = sorted(set(wire_map) - set(used_wires.values()))
    if extra_wires:
        raise MoveRefused(
            "wire_indices names " + ", ".join(repr(item) for item in extra_wires)
            + ", which no wireOp uses — 多映射不猜（它到底该改哪一段没有计划行）"
        )

    used_labels: dict[int, str] = {}
    used_flags: dict[int, str] = {}
    label_action: dict[int, str] = {}
    label_to: dict[int, tuple[float, float]] = {}
    flag_action: dict[int, str] = {}
    for position, row in enumerate(plan.change.attachment_ops):
        if not isinstance(row, PlanAttachmentOp):
            raise MoveRefused(
                f"change.attachmentOps[{position}] is a {type(row).__name__}, "
                "not a PlanAttachmentOp"
            )
        if row.kind not in ATTACHMENT_OP_KINDS:
            raise MoveRefused(
                f"change.attachmentOps[{position}].kind is {row.kind!r}; this build "
                f"reads {', '.join(ATTACHMENT_OP_KINDS)} only"
            )
        if row.action not in ATTACHMENT_OP_ACTIONS:
            raise MoveRefused(
                f"change.attachmentOps[{position}].action is {row.action!r}; this "
                f"build reads {', '.join(ATTACHMENT_OP_ACTIONS)} only"
            )
        primitive_id = (row.primitive_id or "").strip()
        if not primitive_id:
            raise MoveRefused(f"change.attachmentOps[{position}] names no attachment")
        if row.from_at is None or row.to_at is None:
            raise MoveRefused(
                f"the attachment {primitive_id!r} has no from/to anchor"
            )
        if row.kind == "netlabel":
            table, other, used = label_map, flag_map, used_labels
        else:
            table, other, used = flag_map, label_map, used_flags
        if primitive_id not in table:
            if primitive_id in other:
                raise MoveRefused(
                    f"the attachment {primitive_id!r} is a {row.kind!r} but the "
                    "explicit mapping puts it in the other collection — wrong kind"
                )
            raise MoveRefused(
                f"no index for the {row.kind} {primitive_id!r} in "
                f"{'label_indices' if row.kind == 'netlabel' else 'flag_indices'} — "
                "缺映射，不按顺序猜它是哪一个"
            )
        index = table[primitive_id]
        if index in used:
            raise MoveRefused(
                f"{primitive_id!r} is named by two attachment rows"
            )
        used[index] = primitive_id
        if row.kind == "netlabel":
            item = before.labels[index]
            anchor, rotation, label_action[index] = (
                (item.x, item.y), item.rotation, row.action,
            )
            if row.action == "move-to":
                label_to[index] = (float(row.to_at[0]), float(row.to_at[1]))
        else:
            item = before.power_symbols[index]
            anchor, rotation, flag_action[index] = (
                (item.x, item.y), item.rotation, row.action,
            )
        if row.net != item.net:
            raise MoveRefused(
                f"the {row.kind} {primitive_id!r} displays net {item.net!r} but the "
                f"row says {row.net!r} — stale attachment net"
            )
        if not _same_points(row.from_at, anchor):
            raise MoveRefused(
                f"the {row.kind} {primitive_id!r} is at ({anchor[0]:g}, {anchor[1]:g}) "
                f"but the row measured ({row.from_at[0]:g}, {row.from_at[1]:g}) — "
                "stale attachment anchor"
            )
        if abs(float(row.from_rotation) - float(rotation)) > 1e-6:
            raise MoveRefused(
                f"the {row.kind} {primitive_id!r} is rotated {rotation:g}° but the "
                f"row measured {row.from_rotation:g}° — stale attachment rotation"
            )
        if row.action == "keep":
            expected_to = anchor
        elif row.action == "move-to":
            expected_to = (float(row.to_at[0]), float(row.to_at[1]))
        else:
            expected_to = (anchor[0] + dx, anchor[1] + dy)
        if not _same_points(row.to_at, expected_to):
            raise MoveRefused(
                f"the {row.kind} {primitive_id!r} would land at "
                f"({row.to_at[0]:g}, {row.to_at[1]:g}) but {row.action!r} with the "
                f"group delta ({dx:g}, {dy:g}) puts it at "
                f"({expected_to[0]:g}, {expected_to[1]:g}) — 附件不重定姿态、"
                "不按计划外的位移落地"
            )
    for name, table, used in (
        ("label_indices", label_map, used_labels),
        ("flag_indices", flag_map, used_flags),
    ):
        extra = sorted(set(table) - set(used.values()))
        if extra:
            raise MoveRefused(
                f"{name} names " + ", ".join(repr(item) for item in extra)
                + ", which no attachmentOp uses — 多映射不猜"
            )

    # A direct pin attachment has no wire to travel with: if the plan does not
    # say where it goes, moving the part leaves it at the old point.  Detected by
    # coordinate, so an empty `partId` cannot hide it.
    for index, symbol in enumerate(before.power_symbols):
        point = (symbol.x, symbol.y)
        if not any(_same_points(point, tip) for tip, _name in guard_tips):
            continue
        if index not in flag_action:
            raise MoveRefused(
                f"powerSymbols[{index}] ({symbol.net!r}) sits directly on a moved pin "
                f"at ({point[0]:g}, {point[1]:g}) and no attachment op accounts for "
                "it — direct pin attachment without wire 第一版不支持："
                "移动后它会留在旧点"
            )
        if flag_action[index] != "move-with-group":
            raise MoveRefused(
                f"powerSymbols[{index}] sits on a moved pin but its op says "
                f"{flag_action[index]!r} — an attachment on the pin itself travels "
                "with the group or the pin leaves it behind"
            )
    for index, label in enumerate(before.labels):
        point = (label.x, label.y)
        if not any(_same_points(point, tip) for tip, _name in guard_tips):
            continue
        if index in direct_index:
            if index in label_action:
                raise MoveRefused(
                    f"labels[{index}] is named by both a direct-label declaration "
                    "and an attachmentOp — duplicate attachment is refused"
                )
            continue
        if index not in label_action:
            raise MoveRefused(
                f"labels[{index}] ({label.net!r}) sits directly on a moved pin at "
                f"({point[0]:g}, {point[1]:g}) and no attachment op accounts for it "
                "— direct pin attachment without wire 第一版不支持"
            )
        if label_action[index] != "move-with-group":
            raise MoveRefused(
                f"labels[{index}] sits on a moved pin but its op says "
                f"{label_action[index]!r} — the name would be left at the old pin"
            )

    text_indices: list[int] = []
    for index, text in enumerate(before.texts):
        if text.part_id not in moved_part_ids:
            continue
        if text.x is None or text.y is None:
            raise MoveRefused(
                f"texts[{index}] ({text.kind} {text.text!r}) belongs to moved part "
                f"{text.part_id!r} but has no x/y anchor — 无法证明文字落点，不猜"
            )
        text_indices.append(index)
    accounted_labels = set(used_labels) | set(direct_index)
    for index, label in enumerate(before.labels):
        if label.part_id and label.part_id in moved_part_ids and index not in accounted_labels:
            raise MoveRefused(
                f"labels[{index}] ({label.net!r}) belongs to moved part "
                f"{label.part_id!r} but no attachment op names it — 留下孤儿名字"
            )

    # Coverage runs in both directions: the ops above must be real, and every
    # attachment on a wire being redrawn must have an op.  This comes after the
    # more specific direct-pin and orphan-owner refusals so their reasons stay
    # visible; deleting an op and its mapping together must never leave an
    # attachment behind while its wire moves.
    for wire_index, primitive_id in used_wires.items():
        segment = before.segments[wire_index]
        for index, label in enumerate(before.labels):
            if index not in used_labels and _point_on_runs(
                (label.x, label.y), segment.points
            ):
                raise MoveRefused(
                    f"labels[{index}] ({label.net!r}) sits on affected wire "
                    f"{primitive_id!r} but no attachment op accounts for it — "
                    "受影响线附件必须全覆盖，不能把标签留在旧几何上"
                )
        for index, symbol in enumerate(before.power_symbols):
            if index in used_flags or not _point_on_runs(
                (symbol.x, symbol.y), segment.points
            ):
                continue
            # LW7-MOVE-NETFLAG: a stationary flag is not left behind when the
            # projected after copper still runs through its anchor on the same
            # net (plan_wires threads that anchor into points_after). The
            # independent review_move_after netlist proof still runs after this.
            point = (float(symbol.x), float(symbol.y))
            still_carried = any(
                seg.net and seg.net == symbol.net and _point_on_runs(
                    point, list(wire_points[idx] if idx in wire_points else seg.points),
                )
                for idx, seg in enumerate(before.segments)
            )
            if still_carried:
                continue
            raise MoveRefused(
                f"powerSymbols[{index}] ({symbol.net!r}) sits on affected wire "
                f"{primitive_id!r} but no attachment op accounts for it — "
                "受影响线附件必须全覆盖，不能把旗标留在旧几何上"
            )

    after = copy.deepcopy(before)
    after.route = ROUTE_AGENT_ADJUSTED
    after.route_declared = True
    after.evidence = LayoutEvidence()
    for position, (row, _part) in moves.items():
        after.parts[position].x = float(row.to_at[0])
        after.parts[position].y = float(row.to_at[1])
        if row.move_version == 2 and row.to_rotation is not None:
            after.parts[position].rotation = _repose_angle(
                row.to_rotation, "to_rotation",
            )
    for index, points in wire_points.items():
        after.segments[index] = LayoutSegment(net=after.segments[index].net, points=points)
    # 700AL: a before junction on an affected wire is neither refused outright
    # (700S2's blanket refusal) nor relocated by "point + delta". It migrates
    # only when the after rows re-prove it: every wire that carried the point
    # before must be one this plan redraws, and exactly one after T — read from
    # the declared branch-start / interior-vertex relation below, same non-empty
    # net — must carry the same participating wire set. Everything else refuses.
    affected = set(used_wires)

    # P2c: an explicitly selected fixed T is re-derived from the before layout
    # and this plan's own after wire rows; the readable plan precondition only
    # carries the decisions and their binding digest.  No note -> the original
    # migrate / cross-boundary refusal below runs unchanged.
    try:
        fixed_rows = fixedjunctions.bindings_for_plan(
            plan, before, wire_points, point_on_runs=_point_on_runs,
        )
    except fixedjunctions.FixedJunctionRefused as exc:
        raise MoveRefused(f"fixed junctions: {exc}") from exc
    fixed_index = {row["index"]: row for row in (fixed_rows or ())}

    def _participants(
        points_by_index: Mapping[int, Sequence[tuple[float, float]]],
        point: tuple[float, float],
    ) -> frozenset[int]:
        return frozenset(
            index for index, points in points_by_index.items()
            if _point_on_runs(point, points)
        )

    before_points_by_index = {
        index: segment.points for index, segment in enumerate(before.segments)
    }
    affected_junctions: list[tuple[int, LayoutJunction, frozenset[int]]] = []
    for junction_index, junction in enumerate(before.junctions):
        point = (float(junction.x), float(junction.y))
        carried = _participants(before_points_by_index, point)
        if not (carried & affected):
            continue
        if junction_index in fixed_index:
            # Explicitly selected and re-proved above (one moving + one fixed
            # wire, same net, unique unchanged contact): this junction stays.
            continue
        if not carried <= affected:
            raise MoveRefused(
                f"junctions[{junction_index}] at ({point[0]:g}, {point[1]:g}) is "
                "carried both by a wire this plan redraws and by wire(s) it does "
                "not (" + ", ".join(
                    str(index) for index in sorted(carried - affected)
                ) + ") — 跨到未受影响线的 T 无法在 after 唯一重证，本版拒绝迁移"
            )
        if not junction.net:
            raise MoveRefused(
                f"junctions[{junction_index}] at ({point[0]:g}, {point[1]:g}) names "
                "no net — 同网关系无法证明，不猜 T 的迁移"
            )
        affected_junctions.append((junction_index, junction, carried))

    # 700AF: the same-net "branch starts on a sibling's interior vertex" relation
    # is the one T a declared wirePaths run is allowed to make, so the after plan
    # must carry its junction dot. Only **affected** rows are scanned (a before
    # page's unrelated tee is never laundered into a declaration), the two nets
    # must be equal and non-empty, and the vertex must be strictly interior —
    # a foreign-net, mid-run or endpoint-only meeting derives nothing. 700AL
    # records the participating affected wire set with every derived T.
    after_points_by_index = {
        index: tuple(points) for index, points in wire_points.items()
    }
    derived: list[tuple[str, tuple[float, float], frozenset[int]]] = []
    seen_tees: set[tuple[str, int, int]] = set()
    for index, points in wire_points.items():
        if len(points) < 2:
            continue
        net = after.segments[index].net
        if not net:
            continue
        start = points[0]
        for other_index, other_points in wire_points.items():
            if other_index == index or len(other_points) < 3:
                continue
            if after.segments[other_index].net != net:
                continue
            if not any(
                patchpin.same_point(start, item) for item in other_points[1:-1]
            ):
                continue
            key = (net, round(float(start[0]), 3), round(float(start[1]), 3))
            if key in seen_tees:
                continue
            seen_tees.add(key)
            derived.append((
                net, (float(start[0]), float(start[1])),
                _participants(after_points_by_index, start),
            ))

    migrated: dict[int, LayoutJunction] = {}
    claimed: dict[tuple[str, int, int], int] = {}
    for junction_index, junction, participants in affected_junctions:
        candidates = [
            entry for entry in derived
            if entry[0] == junction.net and entry[2] == participants
        ]
        if not candidates:
            raise MoveRefused(
                f"junctions[{junction_index}] at ({junction.x:g}, {junction.y:g}) "
                "sits on a wire this plan redraws, but no after wireOp re-proves "
                "that T (same non-empty net, same participating wires) — 受影响线"
                "上的既有 T 只有 after wireOps 以同网、同参与导线关系唯一重证时才"
                "迁移"
            )
        if len(candidates) > 1:
            raise MoveRefused(
                f"junctions[{junction_index}] at ({junction.x:g}, {junction.y:g}) "
                f"matches {len(candidates)} after T candidates — 唯一重证不成立"
                "（歧义候选）：不猜它该落到哪一个"
            )
        net, point, _parts = candidates[0]
        key = (net, round(point[0], 3), round(point[1], 3))
        if key in claimed:
            raise MoveRefused(
                f"junctions[{junction_index}] and junctions[{claimed[key]}] both "
                f"claim the after T at ({point[0]:g}, {point[1]:g}) — 一个 after T "
                "只能由一个 before T 重证"
            )
        claimed[key] = junction_index
        migrated[junction_index] = LayoutJunction(
            net=net, x=float(point[0]), y=float(point[1]),
        )
    after.junctions = [
        migrated.get(index, junction)
        for index, junction in enumerate(before.junctions)
    ]
    existing = {
        (junction.net, round(float(junction.x), 3), round(float(junction.y), 3))
        for junction in after.junctions
    }
    new_tees: dict[tuple[str, int, int], LayoutJunction] = {}
    for net, point, _parts in derived:
        key = (net, round(point[0], 3), round(point[1], 3))
        if key in existing:
            continue
        new_tees.setdefault(
            key, LayoutJunction(net=net, x=point[0], y=point[1]),
        )
    for key in sorted(new_tees):
        after.junctions.append(new_tees[key])
    for index in used_labels:
        label = after.labels[index]
        if label_action[index] == "move-with-group":
            label.x = label.x + dx
            label.y = label.y + dy
            label.bbox = _shift_box(label.bbox, dx, dy)
        elif index in label_to:
            # 700AB: a move-to label lands on the row's own point, and its box
            # follows by exactly that displacement — never the group delta.
            target_x, target_y = label_to[index]
            label.bbox = _shift_box(
                label.bbox, target_x - label.x, target_y - label.y,
            )
            label.x = target_x
            label.y = target_y
    for index in used_flags:
        if flag_action[index] == "move-with-group":
            after.power_symbols[index].x = after.power_symbols[index].x + dx
            after.power_symbols[index].y = after.power_symbols[index].y + dy
    for index in sorted(direct_index):
        row = direct_index[index]
        label = after.labels[index]
        if row["action"] == "move-with-group":
            label.x = float(label.x) + dx
            label.y = float(label.y) + dy
            label.bbox = _shift_box(label.bbox, dx, dy)
        elif row["action"] == "keep":
            # The label stays at its original pin point.  In this guarded,
            # originally wire-free case it gets one explicit straight,
            # orthogonal, same-net wire to the moved pin.  The shape gate in
            # directlabels.derive refuses a diagonal delta; no bend is guessed.
            # Default wire text would move to the new run's midpoint, away
            # from the box we proved. Keep native-hidden rows hidden, too.
            if not label.text_mode:
                label.text_mode = TEXT_MODE_NATIVE
            tip = row["tip"]
            after.segments.append(LayoutSegment(
                net=row["net"],
                points=[
                    (float(row["anchor"][0]), float(row["anchor"][1])),
                    (float(tip[0]) + dx, float(tip[1]) + dy),
                ],
            ))
    part_poses: dict[str, tuple[Any, float]] = {}
    for _position, (row, part) in moves.items():
        delta_rotation = (
            repose[1]
            if row.move_version == 2 and repose is not None and repose[0] is part
            else 0.0
        )
        for key in (part.part_id, part.reference):
            if key:
                part_poses[key] = (part, delta_rotation)
    for index in text_indices:
        text = after.texts[index]
        old = before.texts[index]
        owner, delta_rotation = part_poses.get(
            old.part_id, (None, 0.0),
        )
        if owner is not None and abs(delta_rotation) > 1e-6:
            text.bbox = _repose_box(
                old.bbox, (owner.x, owner.y), delta_rotation, dx, dy,
            )
            if old.x is not None and old.y is not None:
                ax, ay = _repose_point(
                    (float(old.x), float(old.y)),
                    (owner.x, owner.y), delta_rotation, dx, dy,
                )
                text.x, text.y = ax, ay
            text.rotation = float(old.rotation) + delta_rotation
        else:
            text.bbox = _shift_box(text.bbox, dx, dy)
            text.x = float(text.x) + dx
            text.y = float(text.y) + dy
    # 700AG: **measured** target-pose reference/value rows, computed by the
    # caller from the after-input's own profiles (`textmetrics.symbol_rows`) and
    # offered here for a v2 re-orientation only. They fill a kind the before
    # page never stated (the host still prints it) and never replace a row the
    # before page already has: existing reference/value anchors stay exactly as
    # the projection put them. No row is invented here — an unmeasured pose
    # yields no row from `symbol_rows`, so nothing reaches this loop.
    added_target_rows = 0
    if target_texts is not None:
        if repose is None:
            raise MoveRefused(
                "target_texts were offered but the plan is not a v2 re-orientation "
                "— measured target-pose rows belong to a pose that changes, not to "
                "a translation"
            )
        owner = repose[0]
        for row in target_texts:
            if not isinstance(row, LayoutText):
                raise MoveRefused(
                    f"a target text row is a {type(row).__name__}, not a LayoutText"
                )
            if row.part_id not in (owner.part_id, owner.reference or ""):
                raise MoveRefused(
                    f"target text {row.kind} {row.text!r} names part {row.part_id!r} "
                    f"but the v2 row re-orients {owner.part_id!r}"
                )
            if any(
                text.part_id == row.part_id and text.kind == row.kind
                for text in before.texts
            ):
                continue
            after.texts.append(copy.deepcopy(row))
            added_target_rows += 1
    after.notes = list(before.notes) + [
        "move-after: projected from a move-block ChangePlan; route=agent-adjusted; "
        "the evidence slot is reset to not-run (no check has seen this picture yet)"
    ]
    if added_target_rows:
        after.notes.append(
            f"move-after: added {added_target_rows} measured target-pose text row(s) "
            "from the after-input profiles (only kinds the before plan lacked; no "
            "existing row replaced)"
        )
    # P2b direct-label ink: a declaration binds the attachment, not a right to
    # print a visible name with a foreign conductor through its box.  The
    # generic text-on-wire gate measures a chord against 10 units, so a
    # 9-unit-high row slips through.  Judge only the declared direct labels,
    # on the final boxes and all final wires (a keep row has already added
    # its own wire above), with readability's strict-interior clip: a wire
    # touching the border is not inside.  Same-net conductors and native-hidden
    # rows are exempt, as in the generic gate; no shared threshold changes.
    for index in sorted(direct_index):
        label = after.labels[index]
        if getattr(label, "text_mode", "") == "native-hidden":
            continue
        box = label.bbox
        for segment_index, segment in enumerate(after.segments):
            if label.net and segment.net == label.net:
                continue
            if any(
                readability._clip_to_box(start, end, box) is not None
                for start, end in readability._edges(list(segment.points))
            ):
                raise MoveRefused(
                    f"direct label labels[{index}] ({label.net!r}) box "
                    f"{tuple(float(value) for value in box)} is crossed inside by "
                    f"foreign wire segment segments[{segment_index}] "
                    f"(net {segment.net or 'unnamed'}) — a foreign conductor "
                    "printed through the row reads as the other net"
                )
    return after


def _pin_differences(
    before: readability.DerivedNetlist,
    after: readability.DerivedNetlist,
) -> list[str]:
    """Every pin whose presence, partition or wired state changed, by name."""
    out: list[str] = []
    for pin in sorted(set(before.pin_points) | set(after.pin_points)):
        if pin not in before.pin_points:
            out.append(f"{pin} appeared in the drawing's netlist")
            continue
        if pin not in after.pin_points:
            out.append(f"{pin} disappeared from the drawing's netlist")
            continue
        old_group = before.pin_group.get(pin, ())
        new_group = after.pin_group.get(pin, ())
        if old_group != new_group:
            out.append(
                f"{pin} changed company: was with "
                f"{', '.join(old_group) or 'no mates'}, now with "
                f"{', '.join(new_group) or 'no mates'}"
            )
        was_wired = pin in before.wired_pins
        is_wired = pin in after.wired_pins
        if was_wired != is_wired:
            out.append(
                f"{pin} went from {'wired' if was_wired else 'unwired'} to "
                f"{'wired' if is_wired else 'unwired'} — a move may not change whether "
                "a pin carries a conductor"
            )
    return out


def _text_differences(before: LayoutPlan, after: LayoutPlan) -> list[str]:
    """Part-owned text that did not travel with its part's own rigid move.

    v1 shifts every box and anchor by the part's ``dx/dy``. A v2 part also
    **rotates**, so the expected box is the rotated one (four corners about the
    old origin, axis-aligned bound) and the expected anchor is the same point
    through the same transform — judging a rotated text by ``dx/dy`` alone would
    call the correct picture wrong and a translated one right.
    """
    out: list[str] = []
    for old in before.parts:
        part_id = old.part_id
        if not part_id:
            continue
        new = next((item for item in after.parts if item.part_id == part_id), None)
        if new is None:
            continue
        dx = float(new.x) - float(old.x)
        dy = float(new.y) - float(old.y)
        delta_rotation = float(new.rotation) - float(old.rotation)
        if (
            abs(dx) <= 1e-6
            and abs(dy) <= 1e-6
            and abs(delta_rotation) <= 1e-6
        ):
            continue
        pool: dict[tuple[str, str], list[Any]] = {}
        for text in after.texts:
            if text.part_id == part_id:
                pool.setdefault((text.kind, text.text), []).append(text)
        for text in before.texts:
            if text.part_id != part_id:
                continue
            bucket = pool.get((text.kind, text.text)) or []
            if not bucket:
                out.append(
                    f"text {text.kind} {text.text!r} of {part_id} is missing after the move"
                )
                continue
            now = bucket.pop(0)
            if abs(delta_rotation) > 1e-6:
                origin = (float(old.x), float(old.y))
                want = _repose_box(
                    text.bbox, origin, delta_rotation, dx, dy,
                )
            else:
                want = _shift_box(text.bbox, dx, dy)
            if any(abs(now.bbox[index] - want[index]) > 1e-6 for index in range(4)):
                out.append(
                    f"text {now.kind} {now.text!r} of {part_id} did not follow the part: "
                    f"box is {tuple(now.bbox)!r}, expected {want!r} (delta "
                    f"({dx:g}, {dy:g}), rotation {delta_rotation:g}°)"
                )
            want_rotation = float(text.rotation) + delta_rotation
            if abs(float(now.rotation) - want_rotation) > 1e-6:
                out.append(
                    f"text {now.kind} {now.text!r} of {part_id} kept its rotation "
                    f"{now.rotation:g}° instead of following the part to "
                    f"{want_rotation:g}°"
                )
            if text.x is not None and text.y is not None:
                if abs(delta_rotation) > 1e-6:
                    want_x, want_y = _repose_point(
                        (float(text.x), float(text.y)),
                        (float(old.x), float(old.y)), delta_rotation, dx, dy,
                    )
                else:
                    want_x, want_y = float(text.x) + dx, float(text.y) + dy
                if (
                    now.x is None or now.y is None
                    or abs(float(now.x) - want_x) > 1e-6
                    or abs(float(now.y) - want_y) > 1e-6
                ):
                    out.append(
                        f"text {now.kind} {now.text!r} of {part_id} kept its anchor "
                        "instead of following the part"
                    )
            elif now.x is not None or now.y is not None:
                out.append(
                    f"text {now.kind} {now.text!r} of {part_id} gained an anchor the "
                    "before plan did not state"
                )
    return out


def review_move_after(
    before: LayoutPlan,
    after: LayoutPlan,
    circuit: Any,
    presentation: Any,
    profiles: Any,
    *,
    page_box: Any = None,
    keepouts: Sequence[Any] = (),
) -> MoveAfterReview:
    """Check a projected after plan offline, with identity as the main judgement.

    Three layers, all required and none of them a visual opinion:

    * :func:`readability.derive_netlist` read on **both** plans; every pin's
      partition, presence and wired/unwired state is compared by name, so a move
      that changed a connection cannot hide behind "the coordinates are new";
    * :func:`readability.check` on the after plan — CircuitSpec partition, NC
      pins, required pins, undeclared tees, bodies, pin lines, text and page
      constraints;
    * :func:`readability.collinear_wire_overlaps` (700S2A) merged into the hard
      rows and stable-sorted by :data:`readability.HARD_KINDS`; a 90-degree
      crossing is not this finding and stays clean.

    The returned ``plan`` is a copy of ``after`` with this review's evidence;
    ``ok`` is ``not identity_differences and check.ok`` and is never called a
    visual pass.
    """
    for value, expected in ((before, LayoutPlan), (after, LayoutPlan)):
        if not isinstance(value, expected):
            raise MoveRefused(
                f"{expected.__name__} expected, got {type(value).__name__}"
            )
    if circuit is None or presentation is None:
        raise MoveRefused("review_move_after needs the CircuitSpec and PresentationSpec")
    keep = tuple(keepouts)

    before_netlist = readability.derive_netlist(before, profiles)
    after_netlist = readability.derive_netlist(after, profiles)
    differences = _pin_differences(before_netlist, after_netlist)
    differences.extend(_text_differences(before, after))

    result = readability.check(
        after, circuit, presentation, profiles,
        page_box=page_box, keepouts=keep,
    )
    merged = list(result.hard_violations)
    # A kept name that was on its carrier before must not be left off it after.
    # Judge the delta, not every legacy free label: only a carrier that existed
    # in the before plan can be lost by this move.
    for index, label in enumerate(after.labels):
        before_label = before.labels[index]
        was_on_carrier = any(
            segment.net == before_label.net
            and _point_on_runs((before_label.x, before_label.y), segment.points)
            for segment in before.segments
        )
        if not was_on_carrier:
            continue
        still_on_carrier = any(
            segment.net == label.net and _point_on_runs((label.x, label.y), segment.points)
            for segment in after.segments
        )
        if not still_on_carrier:
            merged.append(readability.HardViolation(
                readability.KIND_NATIVE_LABEL_OFF_CARRIER,
                (f"labels[{index}]",),
                f"label {label.net!r} was on a {label.net!r} wire before the move but "
                f"its anchor ({label.x:g}, {label.y:g}) is on no such wire after it — "
                "the name was left off its carrier",
            ))
    merged.extend(readability.collinear_wire_overlaps(after))
    order = {kind: index for index, kind in enumerate(readability.HARD_KINDS)}
    merged.sort(key=lambda item: order.get(item.kind, len(readability.HARD_KINDS)))
    checked = readability.CheckResult(
        hard_violations=merged,
        grammar_findings=list(result.grammar_findings),
        soft_metrics=dict(result.soft_metrics),
        soft_reasons=dict(result.soft_reasons),
    )

    plan = copy.deepcopy(after)
    plan.evidence = LayoutEvidence(
        checker=MOVE_AFTER_CHECKER,
        hard_violations=[item.render() for item in merged]
        + [f"[move-after-identity] {line}" for line in differences],
        grammar_findings=[str(item) for item in result.grammar_findings],
        soft_metrics=dict(result.soft_metrics),
        soft_reasons={
            key: "; ".join(reason) for key, reason in result.soft_reasons.items()
        },
        notes=[
            "machine check only: readability hard constraints + collinear wire "
            "overlaps + pin identity; this is not a visual approval and nothing "
            "here has been applied to an editor"
        ],
    )
    return MoveAfterReview(
        plan=plan,
        check=checked,
        identity_differences=tuple(differences),
        ok=not differences and checked.ok,
    )
