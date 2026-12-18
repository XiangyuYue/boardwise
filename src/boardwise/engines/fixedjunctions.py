"""Offline move support for an explicitly selected, **fixed** T.

The default move-block rule refuses a before junction that is carried both by a
wire the plan redraws and by a wire it does not: the after proof has no unique
way to re-derive that T.  This module is the one narrow, explicitly declared
alternative for the already-compiled-plan lane, and nothing else:

* a v2 offline work order may carry ``keepJunctions`` — a non-empty list of
  distinct non-negative junction indices, never bools — beside an explicit
  ``wirePaths``;
* one pure derivation reads the before layout + the plan's after wire points
  and proves, per selected junction, that exactly one moving and one fixed wire
  carry the point on one non-empty net, the fixed wire is unchanged, the
  moving wire changes only one endpoint and keeps every other point in order,
  the wires touch at exactly that point (no overlap, no second crossing), and
  the three orthogonal directions are the same before and after (one wire
  strictly through the point, the other ending there);
* a canonical digest of the complete derived rows is one readable plan
  precondition, and :mod:`moveblock` re-derives the rows and checks the digest
  before it lets the selected junction stay fixed.

Nothing here edits a layout; the existing move-block projection applies the
rows and its existing review still judges the result.  Every other junction
keeps the original all-affected migration / cross-boundary refusal semantics.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from typing import Any

from ..core.layoutplan import LayoutPlan

#: Key of the optional v2 work-order list.
DECISIONS_KEY = "keepJunctions"
#: The one plan precondition line that carries the readable declaration.
NOTE_PREFIX = "offline fixed junctions: "
NOTE_SCHEMA = "boardwise.fixed-junction-decisions/1"

_TOL = 1e-6


class FixedJunctionRefused(ValueError):
    """A fixed-junction declaration or its derived binding is not provable."""


def parse_decisions(raw: Any) -> dict[int, str]:
    """Shape-only reader of one ``keepJunctions`` list."""
    if not isinstance(raw, (list, tuple)) or not raw:
        raise FixedJunctionRefused(
            "keepJunctions must be a non-empty list of distinct non-negative "
            "junction indices"
        )
    out: dict[int, str] = {}
    for position, value in enumerate(raw):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise FixedJunctionRefused(
                f"keepJunctions[{position}] is {value!r}; a junction index is a "
                "non-negative integer, not a bool"
            )
        if value in out:
            raise FixedJunctionRefused(
                f"keepJunctions names junction {value} twice — one selection per "
                "junction"
            )
        out[value] = "keep-fixed"
    return out


def _same_point(left: tuple[float, float], right: tuple[float, float]) -> bool:
    return abs(left[0] - right[0]) <= _TOL and abs(left[1] - right[1]) <= _TOL


def _point_on_runs(point: tuple[float, float], points: Sequence[tuple[float, float]]) -> bool:
    """The move-block planner's own ruler, so both readers agree on contact."""
    from .moveblock import _point_on_runs as ruler
    return ruler(point, points)


def _clean_points(value: Any, what: str) -> list[tuple[float, float]]:
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        raise FixedJunctionRefused(
            f"{what} is {value!r} — a wire is at least two points"
        )
    out: list[tuple[float, float]] = []
    for index, point in enumerate(value):
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise FixedJunctionRefused(
                f"{what}[{index}] is {point!r}, not an (x, y) pair"
            )
        x, y = point
        if (
            isinstance(x, bool) or isinstance(y, bool)
            or not isinstance(x, (int, float)) or not isinstance(y, (int, float))
            or not math.isfinite(float(x)) or not math.isfinite(float(y))
        ):
            raise FixedJunctionRefused(
                f"{what}[{index}] is {point!r} — coordinates are finite numbers"
            )
        out.append((float(x), float(y)))
    for index in range(1, len(out)):
        for earlier in range(index):
            if not _same_point(out[earlier], out[index]):
                continue
            if earlier == index - 1:
                raise FixedJunctionRefused(
                    f"{what}[{index}] repeats the previous point — a zero-length "
                    "run is not a wire"
                )
            raise FixedJunctionRefused(
                f"{what}[{index}] repeats the point "
                f"({out[index][0]:g}, {out[index][1]:g}) already at [{earlier}] — "
                "a path may not visit one point twice"
            )
    return out


def _require_orthogonal(points: Sequence[tuple[float, float]], what: str) -> None:
    for index in range(len(points) - 1):
        left, right = points[index], points[index + 1]
        if not (
            abs(left[0] - right[0]) <= _TOL or abs(left[1] - right[1]) <= _TOL
        ):
            raise FixedJunctionRefused(
                f"{what} run {index} ({left[0]:g}, {left[1]:g}) → "
                f"({right[0]:g}, {right[1]:g}) is not horizontal or vertical — "
                "only orthogonal runs reach the host"
            )


def _role(
    points: Sequence[tuple[float, float]], point: tuple[float, float], what: str,
) -> tuple[str, tuple[tuple[int, int], ...]]:
    """``('interior', dirs)`` or ``('endpoint', dirs)`` at one point, or refuse."""
    end_hits = 0
    if _same_point(points[0], point):
        end_hits += 1
    if _same_point(points[-1], point):
        end_hits += 1
    strict: list[int] = []
    for index in range(len(points) - 1):
        left, right = points[index], points[index + 1]
        if _same_point(point, left) or _same_point(point, right):
            continue
        if _point_on_runs(point, (left, right)):
            strict.append(index)
    if end_hits == 1 and not strict:
        neighbour = points[1] if _same_point(points[0], point) else points[-2]
        vx = neighbour[0] - point[0]
        vy = neighbour[1] - point[1]
        if abs(vx) <= _TOL and abs(vy) > _TOL:
            return "endpoint", ((0, 1 if vy > 0 else -1),)
        if abs(vy) <= _TOL and abs(vx) > _TOL:
            return "endpoint", ((1 if vx > 0 else -1, 0),)
        raise FixedJunctionRefused(
            f"{what} does not leave ({point[0]:g}, {point[1]:g}) orthogonally"
        )
    if end_hits == 0 and len(strict) == 1:
        left, right = points[strict[0]], points[strict[0] + 1]
        if abs(left[1] - right[1]) <= _TOL:
            return "interior", ((-1, 0), (1, 0))
        if abs(left[0] - right[0]) <= _TOL:
            return "interior", ((0, -1), (0, 1))
    raise FixedJunctionRefused(
        f"{what} at ({point[0]:g}, {point[1]:g}) is neither strictly inside one "
        "straight run nor an endpoint — a T needs one strictly-through wire and "
        "one endpoint; a bend at the point is refused"
    )


def _tee_shape(
    moving: Sequence[tuple[float, float]],
    fixed: Sequence[tuple[float, float]],
    point: tuple[float, float],
    what: str,
) -> tuple[str, str, tuple[tuple[int, int], ...]]:
    """The three orthogonal directions and the two roles, or a named refusal."""
    _require_orthogonal(moving, f"{what} moving wire")
    _require_orthogonal(fixed, f"{what} fixed wire")
    m_role, m_dirs = _role(moving, point, f"{what} moving wire")
    f_role, f_dirs = _role(fixed, point, f"{what} fixed wire")
    if {m_role, f_role} != {"interior", "endpoint"}:
        raise FixedJunctionRefused(
            f"{what} at ({point[0]:g}, {point[1]:g}) must have one wire strictly "
            "through the point and the other ending there; the roles are "
            f"moving={m_role}, fixed={f_role}"
        )
    through = m_dirs if m_role == "interior" else f_dirs
    branch = f_dirs[0] if m_role == "interior" else m_dirs[0]
    if branch[0] * through[0][0] + branch[1] * through[0][1] != 0:
        raise FixedJunctionRefused(
            f"{what} at ({point[0]:g}, {point[1]:g}) has the branch parallel to "
            "the through run — the three directions must be perpendicular"
        )
    directions = tuple(sorted(set(through) | {branch}))
    if len(directions) != 3:
        raise FixedJunctionRefused(
            f"{what} at ({point[0]:g}, {point[1]:g}) does not have three distinct "
            "orthogonal directions"
        )
    return m_role, f_role, directions


def _contacts(
    moving: Sequence[tuple[float, float]],
    fixed: Sequence[tuple[float, float]],
    when: str,
    index: int,
) -> set[tuple[float, float]]:
    """Every point the two orthogonal polylines touch; an overlap is refused."""
    points: set[tuple[float, float]] = set()
    for i in range(len(moving) - 1):
        a0, a1 = moving[i], moving[i + 1]
        a_h = abs(a0[1] - a1[1]) <= _TOL
        a_v = abs(a0[0] - a1[0]) <= _TOL
        if not (a_h or a_v):
            raise FixedJunctionRefused(
                f"junctions[{index}] moving wire run {i} is not horizontal or "
                f"vertical {when} the move — only orthogonal runs reach the host"
            )
        for j in range(len(fixed) - 1):
            b0, b1 = fixed[j], fixed[j + 1]
            b_h = abs(b0[1] - b1[1]) <= _TOL
            b_v = abs(b0[0] - b1[0]) <= _TOL
            if not (b_h or b_v):
                raise FixedJunctionRefused(
                    f"junctions[{index}] fixed wire run {j} is not horizontal or "
                    f"vertical {when} the move — only orthogonal runs reach the host"
                )
            if a_h and b_h:
                if abs(a0[1] - b0[1]) > _TOL:
                    continue
                low = max(min(a0[0], a1[0]), min(b0[0], b1[0]))
                high = min(max(a0[0], a1[0]), max(b0[0], b1[0]))
                if low > high + _TOL:
                    continue
                if high - low > _TOL:
                    raise FixedJunctionRefused(
                        f"junctions[{index}] {when} the move has a positive-length "
                        f"overlap of {high - low:g} units on y={a0[1]:g} — a shared "
                        "run is not a unique contact"
                    )
                points.add((round(low, 6), round(a0[1], 6)))
            elif a_v and b_v:
                if abs(a0[0] - b0[0]) > _TOL:
                    continue
                low = max(min(a0[1], a1[1]), min(b0[1], b1[1]))
                high = min(max(a0[1], a1[1]), max(b0[1], b1[1]))
                if low > high + _TOL:
                    continue
                if high - low > _TOL:
                    raise FixedJunctionRefused(
                        f"junctions[{index}] {when} the move has a positive-length "
                        f"overlap of {high - low:g} units on x={a0[0]:g} — a shared "
                        "run is not a unique contact"
                    )
                points.add((round(a0[0], 6), round(low, 6)))
            else:
                if a_h:
                    h0, h1, v0, v1 = a0, a1, b0, b1
                else:
                    h0, h1, v0, v1 = b0, b1, a0, a1
                x, y = v0[0], h0[1]
                if (
                    min(h0[0], h1[0]) - _TOL <= x <= max(h0[0], h1[0]) + _TOL
                    and min(v0[1], v1[1]) - _TOL <= y <= max(v0[1], v1[1]) + _TOL
                ):
                    points.add((round(x, 6), round(y, 6)))
    return points


def _xy(points: Sequence[tuple[float, float]]) -> list[list[float]]:
    return [[float(x), float(y)] for x, y in points]


def derive(
    before: LayoutPlan,
    decisions: Mapping[int, str],
    after_wires: Mapping[int, Sequence[Sequence[float]]],
    *,
    point_on_runs: Any = None,
) -> list[dict[str, Any]]:
    """Derive the complete binding rows for the selected fixed junctions.

    ``after_wires`` is the after point list of every wire this plan redraws,
    keyed by its before-index; every other wire keeps its before points.  Any
    violation of the narrow fixed-T contract raises :class:`FixedJunctionRefused`.
    """
    if not isinstance(before, LayoutPlan):
        raise FixedJunctionRefused(
            f"before must be a LayoutPlan, got {type(before).__name__}"
        )
    if not isinstance(decisions, Mapping):
        raise FixedJunctionRefused("decisions must be a junction-index mapping")
    ruler = point_on_runs or _point_on_runs
    source_points: list[tuple[float, float]] = []
    for source_index, source in enumerate(before.junctions):
        source_point = (float(source.x), float(source.y))
        earlier = next(
            (
                seen_index for seen_index, seen in enumerate(source_points)
                if _same_point(seen, source_point)
            ),
            None,
        )
        if earlier is not None:
            raise FixedJunctionRefused(
                f"junctions[{source_index}] at ({source_point[0]:g}, "
                f"{source_point[1]:g}) and junctions[{earlier}] are two source "
                "T's at one point — one junction per point"
            )
        source_points.append(source_point)
    after_map: dict[int, list[tuple[float, float]]] = {}
    for key, value in after_wires.items():
        if isinstance(key, bool) or not isinstance(key, int):
            raise FixedJunctionRefused(
                f"an after wire index is {key!r}; an index is an integer"
            )
        if key < 0 or key >= len(before.segments):
            raise FixedJunctionRefused(
                f"after wire index {key} is outside 0..{len(before.segments) - 1} — "
                "the before plan has no such segment"
            )
        after_map[key] = _clean_points(value, f"after wire {key}")
    affected = set(after_map)
    after_points = {
        index: after_map.get(
            index, [(float(x), float(y)) for x, y in segment.points],
        )
        for index, segment in enumerate(before.segments)
    }

    rows: list[dict[str, Any]] = []
    for index in sorted(decisions):
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            raise FixedJunctionRefused(
                f"junction index {index!r} is not a non-negative integer"
            )
        if index >= len(before.junctions):
            raise FixedJunctionRefused(
                f"junctions[{index}] is outside 0..{len(before.junctions) - 1} — "
                "the before plan has no such junction"
            )
        junction = before.junctions[index]
        point = (float(junction.x), float(junction.y))
        net = junction.net
        if not isinstance(net, str) or not net.strip():
            raise FixedJunctionRefused(
                f"junctions[{index}] at ({point[0]:g}, {point[1]:g}) names no net "
                f"{net!r} — a fixed T needs one non-empty string net"
            )
        before_participants = {
            wire for wire, segment in enumerate(before.segments)
            if ruler(point, segment.points)
        }
        moving_before = before_participants & affected
        fixed_before = before_participants - affected
        if len(moving_before) != 1 or len(fixed_before) != 1:
            raise FixedJunctionRefused(
                f"junctions[{index}] at ({point[0]:g}, {point[1]:g}) is carried "
                f"before the move by moving wires {sorted(moving_before)} and fixed "
                f"wires {sorted(fixed_before)} — exactly one moving wire and one "
                "fixed wire must carry the point"
            )
        moving = next(iter(moving_before))
        fixed = next(iter(fixed_before))
        for wire in (moving, fixed):
            if before.segments[wire].net != net:
                raise FixedJunctionRefused(
                    f"junctions[{index}] at ({point[0]:g}, {point[1]:g}) names net "
                    f"{net!r} but wire {wire} carries "
                    f"{before.segments[wire].net!r} — the two wires and the junction "
                    "must share one non-empty net"
                )
        after_participants = {
            wire for wire, points in after_points.items() if ruler(point, points)
        }
        if after_participants != {moving, fixed}:
            raise FixedJunctionRefused(
                f"junctions[{index}] at ({point[0]:g}, {point[1]:g}) is carried "
                f"after the move by wires {sorted(after_participants)} — after the "
                f"move the same moving wire {moving} and fixed wire {fixed} must "
                "be the only participants"
            )

        moving_was = _clean_points(before.segments[moving].points, f"wire {moving}")
        fixed_was = _clean_points(before.segments[fixed].points, f"wire {fixed}")
        moving_is = after_map[moving]
        fixed_is = after_points[fixed]
        if not all(
            _same_point(left, right)
            for left, right in zip(fixed_was, fixed_is)
        ) or len(fixed_was) != len(fixed_is):
            raise FixedJunctionRefused(
                f"junctions[{index}] at ({point[0]:g}, {point[1]:g}) names fixed "
                f"wire {fixed} but its points changed — the fixed wire must stay "
                "point for point the same"
            )
        if len(moving_is) != len(moving_was):
            raise FixedJunctionRefused(
                f"junctions[{index}] at ({point[0]:g}, {point[1]:g}): moving wire "
                f"{moving} has {len(moving_is)} after points but "
                f"{len(moving_was)} before — the ordered points must be preserved "
                "(a lost bend is refused)"
            )
        changed = [
            position for position in range(len(moving_was))
            if not _same_point(moving_was[position], moving_is[position])
        ]
        if len(changed) != 1 or changed[0] not in (0, len(moving_was) - 1):
            raise FixedJunctionRefused(
                f"junctions[{index}] at ({point[0]:g}, {point[1]:g}): moving wire "
                f"{moving} changed points {changed} — a fixed T may change exactly "
                "one endpoint and keep every other point in order"
            )

        expected = {(round(point[0], 6), round(point[1], 6))}
        for when, moving_points, fixed_points in (
            ("before", moving_was, fixed_was),
            ("after", moving_is, fixed_is),
        ):
            contacts = _contacts(moving_points, fixed_points, when, index)
            if not contacts:
                raise FixedJunctionRefused(
                    f"junctions[{index}] at ({point[0]:g}, {point[1]:g}): the "
                    f"moving and fixed wires have no contact {when} the move — "
                    "a T cannot be disconnected"
                )
            if contacts != expected:
                raise FixedJunctionRefused(
                    f"junctions[{index}] at ({point[0]:g}, {point[1]:g}): the "
                    f"moving and fixed wires contact at {len(contacts)} points "
                    f"{when} the move ({sorted(contacts)}) — a T has exactly one "
                    "contact, the junction point"
                )
        shape_before = _tee_shape(moving_was, fixed_was, point, "before")
        shape_after = _tee_shape(moving_is, fixed_is, point, "after")
        if shape_before != shape_after:
            raise FixedJunctionRefused(
                f"junctions[{index}] at ({point[0]:g}, {point[1]:g}) is not the "
                f"same orthogonal three-direction T before and after the move "
                f"(before {shape_before!r}, after {shape_after!r})"
            )

        rows.append({
            "index": index,
            "point": [float(point[0]), float(point[1])],
            "net": net,
            "movingWire": moving,
            "fixedWire": fixed,
            "before": {
                "movingPoints": _xy(moving_was),
                "fixedPoints": _xy(fixed_was),
                "movingRole": shape_before[0],
                "fixedRole": shape_before[1],
                "directions": [list(item) for item in shape_before[2]],
            },
            "after": {
                "movingPoints": _xy(moving_is),
                "fixedPoints": _xy(fixed_is),
                "movingRole": shape_after[0],
                "fixedRole": shape_after[1],
                "directions": [list(item) for item in shape_after[2]],
            },
        })
    return rows


def binding_digest(rows: Sequence[Mapping[str, Any]]) -> str:
    """sha256 of the canonical JSON of the complete derived binding rows."""
    text = json.dumps(
        list(rows), sort_keys=True, separators=(",", ":"), ensure_ascii=True,
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def plan_note(decisions: Mapping[int, str], rows: Sequence[Mapping[str, Any]]) -> str:
    """The one readable precondition line: decisions plus their binding digest."""
    payload = {
        "schema": NOTE_SCHEMA,
        "decisions": sorted(decisions),
        "bindingDigest": binding_digest(rows),
    }
    text = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
    )
    return NOTE_PREFIX + text


def plan_decisions(plan: Any) -> tuple[dict[int, str], str] | None:
    """Read the plan's fixed-junction note, or ``None`` when it states none.

    The digest is returned, not trusted: the caller re-derives the rows and
    compares it.  A note on anything but the offline layout source is refused.
    """
    preconditions = getattr(plan, "preconditions", None) or []
    notes = [
        str(line)[len(NOTE_PREFIX):]
        for line in preconditions
        if isinstance(line, str) and line.startswith(NOTE_PREFIX)
    ]
    if not notes:
        return None
    source = getattr(plan, "source", None)
    if (
        getattr(source, "mode", None) != "offline-layout"
        or getattr(source, "id_kind", None) != "layout-index"
    ):
        raise FixedJunctionRefused(
            "the plan states keepJunctions but its source is not "
            "mode=offline-layout with idKind=layout-index — a fixed-T declaration "
            "is only valid on that offline source"
        )
    if len(notes) != 1:
        raise FixedJunctionRefused(
            f"the plan states {len(notes)} fixed-junction preconditions — one "
            "declaration per plan only"
        )
    try:
        payload = json.loads(notes[0])
    except ValueError as exc:
        raise FixedJunctionRefused(
            f"the plan's fixed-junction precondition is not JSON ({exc})"
        ) from exc
    if not isinstance(payload, Mapping) or set(payload) != {
        "schema", "decisions", "bindingDigest",
    }:
        raise FixedJunctionRefused(
            "the plan's fixed-junction precondition must hold exactly schema, "
            "decisions and bindingDigest"
        )
    if payload.get("schema") != NOTE_SCHEMA:
        raise FixedJunctionRefused(
            f"the plan's fixed-junction precondition schema is "
            f"{payload.get('schema')!r}; expected {NOTE_SCHEMA!r}"
        )
    decisions = parse_decisions(payload.get("decisions"))
    digest = payload.get("bindingDigest")
    if (
        not isinstance(digest, str) or len(digest) != 64
        or any(ch not in "0123456789abcdef" for ch in digest)
    ):
        raise FixedJunctionRefused(
            "bindingDigest must be the lowercase sha256 of the derived rows"
        )
    return decisions, digest


def bindings_for_plan(
    plan: Any,
    before: LayoutPlan,
    after_wires: Mapping[int, Sequence[Sequence[float]]],
    *,
    point_on_runs: Any = None,
) -> list[dict[str, Any]] | None:
    """Re-derive a plan's fixed-junction rows and verify its recorded digest."""
    parsed = plan_decisions(plan)
    if parsed is None:
        return None
    decisions, digest = parsed
    rows = derive(before, decisions, after_wires, point_on_runs=point_on_runs)
    actual = binding_digest(rows)
    if actual != digest:
        raise FixedJunctionRefused(
            f"bindingDigest is {digest!r} but the before layout + plan wire rows "
            f"derive {actual!r} — the declaration, junction or its physical binding "
            "changed after the plan was written"
        )
    return rows
