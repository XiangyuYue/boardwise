"""Offline move support for a net label that sits **directly on one pin tip**.

A label attached to a pin with no wire is not a wire attachment: it has no
``wireId`` a ``PlanAttachmentOp`` could honestly name.  The live lane keeps
refusing it.  This module is the one pure reader for the offline, explicitly
declared alternative introduced for the already-compiled-plan lane:

* a v2 work order may carry ``directLabelDecisions`` mapping
  ``layout:label:<i>`` to ``move-with-group`` or ``keep``;
* the decision is re-derived from the before layout, the circuit net list and
  the profile book — the label must sit on exactly one pin tip, with no wire
  on that point, no other label/flag on it, a matching owner and the circuit's
  own net name;
* a canonical digest of the full derived binding is recorded as one readable
  precondition line of the plan, so a changed before layout, profile, label or
  plan delta no longer matches the plan's declaration.

Nothing in this module edits a plan or a layout; :mod:`moveblock` applies the
re-derived rows to the after projection and its existing review still judges
the result.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

import hashlib
import json
import math

from ..core.layoutplan import LayoutPlan
from . import layoutgeometry

#: Key of the optional v2 work-order table.
DECISIONS_KEY = "directLabelDecisions"
#: The closed action vocabulary of one direct-label decision.
ACTIONS: tuple[str, ...] = ("move-with-group", "keep")
#: The only primitive-id shape a decision key may use.
LABEL_PREFIX = "layout:label:"
#: The one plan precondition line that carries the readable declaration.
NOTE_PREFIX = "offline direct labels: "
NOTE_SCHEMA = "boardwise.direct-label-decisions/1"

_TOL = 1e-6


class DirectLabelRefused(ValueError):
    """A direct-label declaration or its derived binding is not provable."""


def label_index(key: str) -> int:
    """The LayoutPlan.labels index of a canonical ``layout:label:<i>`` key."""
    if not isinstance(key, str) or not key.startswith(LABEL_PREFIX):
        raise DirectLabelRefused(
            f"directLabelDecisions key {key!r} is not 'layout:label:<index>'"
        )
    tail = key[len(LABEL_PREFIX):]
    if (
        not tail
        or any(ch not in "0123456789" for ch in tail)
        or (len(tail) > 1 and tail[0] == "0")
    ):
        raise DirectLabelRefused(
            f"directLabelDecisions key {key!r} is not a canonical label index"
        )
    return int(tail)


def parse_decisions(raw: Any) -> dict[int, str]:
    """Shape-only reader of one ``directLabelDecisions`` mapping."""
    if not isinstance(raw, Mapping) or not raw:
        raise DirectLabelRefused(
            "directLabelDecisions must be a non-empty object "
            "{layout:label:<i>: 'move-with-group'|'keep'}"
        )
    out: dict[int, str] = {}
    cleaned: dict[str, int] = {}
    for key, action in raw.items():
        if not isinstance(key, str) or not key.strip():
            raise DirectLabelRefused(
                f"a directLabelDecisions key is {key!r} — an empty id names no label"
            )
        clean = key.strip()
        if clean in cleaned:
            raise DirectLabelRefused(
                f"directLabelDecisions repeats {clean!r} once whitespace is stripped"
            )
        index = label_index(clean)
        if action not in ACTIONS:
            raise DirectLabelRefused(
                f"the direct-label decision for {clean!r} is {action!r}; "
                + ", ".join(ACTIONS) + " only"
            )
        cleaned[clean] = index
        if index in out:
            raise DirectLabelRefused(
                f"directLabelDecisions names layout label {index} twice"
            )
        out[index] = action
    return out


def _same_point(left: tuple[float, float], right: tuple[float, float]) -> bool:
    return abs(left[0] - right[0]) <= _TOL and abs(left[1] - right[1]) <= _TOL


def _on_segment(
    point: tuple[float, float],
    start: tuple[float, float],
    stop: tuple[float, float],
) -> bool:
    """Is a point on the closed axis-aligned (or general) segment start-stop?"""
    px, py = point
    ax, ay = start
    bx, by = stop
    cross = (px - ax) * (by - ay) - (py - ay) * (bx - ax)
    if abs(cross) > _TOL * max(1.0, math.hypot(bx - ax, by - ay)):
        return False
    if px < min(ax, bx) - _TOL or px > max(ax, bx) + _TOL:
        return False
    if py < min(ay, by) - _TOL or py > max(ay, by) + _TOL:
        return False
    return True


def _point_on_runs(
    point: tuple[float, float], points: Iterable[tuple[float, float]],
) -> bool:
    pts = list(points)
    if len(pts) == 1:
        return _same_point(point, pts[0])
    return any(_on_segment(point, pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def _circuit_pin_nets(
    plan: LayoutPlan, circuit: Any,
) -> tuple[dict[tuple[str, str], str], set[tuple[str, str]]]:
    """``(partId, pin) -> circuit net id`` read from the CircuitSpec itself."""
    out: dict[tuple[str, str], str] = {}
    ambiguous: set[tuple[str, str]] = set()
    for net in getattr(circuit, "nets", ()) or ():
        net_id = str(getattr(net, "id", "") or "")
        for member in getattr(net, "members", ()) or ():
            spec_id, sep, pin = str(member).rpartition(".")
            if not sep or not spec_id or not pin:
                continue
            hits = [
                part for part in plan.parts
                if part.part_id == spec_id
                or (part.reference and part.reference == spec_id)
                or layoutgeometry.designator_of(part) == spec_id
            ]
            keys = {(part.part_id, pin) for part in hits}
            if len(hits) != 1:
                ambiguous.update(keys)
                continue
            key = next(iter(keys))
            previous = out.get(key)
            if previous is not None and previous != net_id:
                raise DirectLabelRefused(
                    f"circuit names pin {key[0]}.{key[1]} in two nets "
                    f"({previous!r} and {net_id!r}) — the true net name is ambiguous"
                )
            out[key] = net_id
    return out, ambiguous


def _bbox(value: Any) -> list[float]:
    return [float(item) for item in value]


def derive(
    plan: LayoutPlan,
    circuit: Any,
    profiles: Iterable[Any],
    decisions: Mapping[int, str],
    dx: float,
    dy: float,
) -> list[dict[str, Any]]:
    """Re-derive the complete binding of every declared direct label.

    Every field a projection needs is read here from the before layout, the
    circuit net list and the profile-derived pin tips.  The caller never hands
    in a row: a modified pin tip, owner, net, text, pose, anchor, box, action
    or target is caught by this derivation or by the digest it produces.
    """
    if not isinstance(plan, LayoutPlan):
        raise DirectLabelRefused(
            f"the before layout is a {type(plan).__name__}, not a LayoutPlan"
        )
    if circuit is None:
        raise DirectLabelRefused(
            "directLabelDecisions needs the CircuitSpec: the true net name is "
            "read from the circuit, never from the label alone"
        )
    if profiles is None:
        raise DirectLabelRefused(
            "directLabelDecisions needs the profile book: a pin tip is derived "
            "from the symbol profile, never trusted from pinTips"
        )
    try:
        pins = layoutgeometry.pin_points(plan, profiles)
    except ValueError as exc:
        raise DirectLabelRefused(str(exc)) from exc
    pin_to_net, ambiguous_nets = _circuit_pin_nets(plan, circuit)
    by_designator = {layoutgeometry.designator_of(part): part for part in plan.parts}
    rows: list[dict[str, Any]] = []
    for index in sorted(decisions):
        action = decisions[index]
        if not isinstance(index, int) or isinstance(index, bool) or index < 0:
            raise DirectLabelRefused(f"label index {index!r} is not a non-negative integer")
        if index >= len(plan.labels):
            raise DirectLabelRefused(
                f"directLabelDecisions names layout:label:{index} but the before "
                f"layout has {len(plan.labels)} label(s)"
            )
        label = plan.labels[index]
        anchor = (float(label.x), float(label.y))
        # One unique real pin tip at the anchor — not a nearest pin, not a
        # guessed one.  Two coincident tips are an ambiguity, zero is not a pin.
        hits: list[tuple[str, Any, str, tuple[float, float]]] = []
        for designator, table in pins.items():
            part = by_designator.get(designator)
            if part is None:
                continue
            for number, tip in table.items():
                point = (float(tip[0]), float(tip[1]))
                if _same_point(anchor, point):
                    hits.append((part.part_id, part, str(number), point))
        if not hits:
            raise DirectLabelRefused(
                f"labels[{index}] ({label.net!r}) at ({anchor[0]:g}, {anchor[1]:g}) "
                "is not on any profile pin tip — not a direct pin attachment"
            )
        if len(hits) != 1:
            raise DirectLabelRefused(
                f"labels[{index}] ({label.net!r}) at ({anchor[0]:g}, {anchor[1]:g}) "
                f"lies on {len(hits)} pin tips ("
                + ", ".join(f"{h[0]}.{h[2]}" for h in hits)
                + ") — a direct label has one unique pin, never a guess among several"
            )
        part_id, part, pin, tip = hits[0]
        # No source wire: a label that already rides a conductor is an ordinary
        # wire attachment and is judged by attachmentDecisions, not here.
        for segment_index, segment in enumerate(plan.segments):
            if _point_on_runs(anchor, segment.points):
                raise DirectLabelRefused(
                    f"labels[{index}] ({label.net!r}) at ({anchor[0]:g}, {anchor[1]:g}) "
                    f"sits on wire segments[{segment_index}] ({segment.net!r}) — it is "
                    "not a wire-free direct pin attachment; declare it with wirePaths "
                    "and attachmentDecisions instead"
                )
        # Duplicate attachment on the same pin point is refused, never ordered.
        for other_index, other in enumerate(plan.labels):
            if other_index == index:
                continue
            if _same_point(anchor, (float(other.x), float(other.y))):
                raise DirectLabelRefused(
                    f"labels[{index}] and labels[{other_index}] both sit on the pin "
                    f"at ({anchor[0]:g}, {anchor[1]:g}) — duplicate attachments on one "
                    "pin are refused"
                )
        for flag_index, symbol in enumerate(plan.power_symbols):
            if _same_point(anchor, (float(symbol.x), float(symbol.y))):
                raise DirectLabelRefused(
                    f"labels[{index}] shares the pin at ({anchor[0]:g}, {anchor[1]:g}) "
                    f"with powerSymbols[{flag_index}] ({symbol.net!r}) — duplicate "
                    "attachment is refused"
                )
        # Ownership: the owner must be the part's own id, exactly — never empty,
        # never stripped, never merely the display reference of the part.
        owner = getattr(label, "part_id", "")
        if not isinstance(owner, str) or not owner or owner != part.part_id:
            raise DirectLabelRefused(
                f"labels[{index}] ({label.net!r}) claims owner {owner!r} but sits on "
                f"{part.part_id}.{pin} — wrong ownership (the owner must be exactly "
                "the part_id of the pin's only part)"
            )
        # The true net name comes from the CircuitSpec, not from the label.
        net = label.net
        if not isinstance(net, str) or not net:
            raise DirectLabelRefused(
                f"labels[{index}] at ({anchor[0]:g}, {anchor[1]:g}) states no net name"
            )
        circuit_key = (part_id, pin)
        if circuit_key in ambiguous_nets:
            raise DirectLabelRefused(
                f"circuit part for {part_id}.{pin} is ambiguous — cannot prove the "
                "true net name of this direct label"
            )
        expected = pin_to_net.get(circuit_key)
        if expected is None:
            raise DirectLabelRefused(
                f"the circuit names no net for {part_id}.{pin} — the true net name "
                f"of labels[{index}] ({net!r}) cannot be proven"
            )
        if expected != net:
            raise DirectLabelRefused(
                f"labels[{index}] says net {net!r} but the circuit states "
                f"{expected!r} on {part_id}.{pin} — conflicting net (neither side "
                "is stripped or aliased)"
            )
        if not isinstance(label.text, str) or not label.text:
            raise DirectLabelRefused(
                f"labels[{index}] at ({anchor[0]:g}, {anchor[1]:g}) has no text — "
                "an unnamed attachment has no identity to bind"
            )
        if label.text != expected:
            raise DirectLabelRefused(
                f"labels[{index}] says text {label.text!r} but the circuit states "
                f"{expected!r} on {part_id}.{pin} — conflicting text (the label "
                "must read exactly the pin's net)"
            )
        bbox = _bbox(label.bbox)
        rotation = float(label.rotation)
        if not math.isfinite(rotation) or not all(math.isfinite(v) for v in bbox):
            raise DirectLabelRefused(
                f"labels[{index}] has a non-finite pose or box — nothing can be projected"
            )
        if action == "move-with-group":
            target = [anchor[0] + float(dx), anchor[1] + float(dy)]
        elif action == "keep":
            if float(dx) != 0.0 and float(dy) != 0.0:
                raise DirectLabelRefused(
                    f"labels[{index}] is declared keep, but the move delta "
                    f"({float(dx):g}, {float(dy):g}) is diagonal: keeping the label at "
                    f"({anchor[0]:g}, {anchor[1]:g}) would need a bent wire to the moved "
                    f"pin {part_id}.{pin}; only a straight orthogonal same-net run is "
                    "allowed and no bend is guessed"
                )
            target = [anchor[0], anchor[1]]
        else:  # parse_decisions already closed this; keep the derivation total.
            raise DirectLabelRefused(
                f"labels[{index}] has unknown action {action!r}"
            )
        rows.append({
            "id": f"{LABEL_PREFIX}{index}",
            "partId": part_id,
            "pin": pin,
            "tip": [tip[0], tip[1]],
            "net": net,
            "text": label.text,
            "rotation": rotation,
            "anchor": [anchor[0], anchor[1]],
            "bbox": bbox,
            "action": action,
            "target": target,
        })
    return rows


def binding_digest(rows: Iterable[Mapping[str, Any]]) -> str:
    """sha256 of the canonical JSON of the complete derived binding rows."""
    text = json.dumps(
        list(rows), sort_keys=True, separators=(",", ":"), ensure_ascii=True,
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def plan_note(decisions: Mapping[int, str], rows: Iterable[Mapping[str, Any]]) -> str:
    """The one readable precondition line: decisions plus their binding digest."""
    payload = {
        "schema": NOTE_SCHEMA,
        "decisions": {
            f"{LABEL_PREFIX}{index}": decisions[index] for index in sorted(decisions)
        },
        "bindingDigest": binding_digest(rows),
    }
    text = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
    )
    return NOTE_PREFIX + text


def plan_decisions(plan: Any) -> tuple[dict[int, str], str] | None:
    """Read the plan's direct-label note, or ``None`` when it states none.

    Two notes, a malformed note or a key outside the note's closed shape are
    refusals.  The digest is returned, not trusted: the caller re-derives the
    rows and compares it.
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
        raise DirectLabelRefused(
            "the plan states directLabelDecisions but its source is not "
            "mode=offline-layout with idKind=layout-index — a direct-label "
            "declaration is only valid on that offline source"
        )
    if len(notes) != 1:
        raise DirectLabelRefused(
            f"the plan states {len(notes)} direct-label preconditions — one "
            "declaration per plan only"
        )
    try:
        payload = json.loads(notes[0])
    except ValueError as exc:
        raise DirectLabelRefused(
            f"the plan's direct-label precondition is not JSON ({exc})"
        ) from exc
    if not isinstance(payload, Mapping) or set(payload) != {
        "schema", "decisions", "bindingDigest",
    }:
        raise DirectLabelRefused(
            "the plan's direct-label precondition must hold exactly schema, "
            "decisions and bindingDigest"
        )
    if payload.get("schema") != NOTE_SCHEMA:
        raise DirectLabelRefused(
            f"the plan's direct-label precondition schema is "
            f"{payload.get('schema')!r}; expected {NOTE_SCHEMA!r}"
        )
    decisions = parse_decisions(payload.get("decisions"))
    digest = payload.get("bindingDigest")
    if not isinstance(digest, str) or len(digest) != 64 or any(
        ch not in "0123456789abcdef" for ch in digest
    ):
        raise DirectLabelRefused(
            "bindingDigest must be the lowercase sha256 of the derived rows"
        )
    return decisions, digest


def bindings_for_plan(
    plan: Any,
    before: LayoutPlan,
    circuit: Any,
    profiles: Iterable[Any] | None,
    *,
    dx: float | None = None,
    dy: float | None = None,
) -> list[dict[str, Any]] | None:
    """Re-derive a plan's direct-label rows and verify its recorded digest.

    ``profiles`` and ``circuit`` are mandatory whenever the plan states the
    declaration.  The delta is the plan's own (one translation); ``pinTips``
    is never consulted here.
    """
    parsed = plan_decisions(plan)
    if parsed is None:
        return None
    decisions, digest = parsed
    if profiles is None or circuit is None:
        raise DirectLabelRefused(
            "the plan states directLabelDecisions but no CircuitSpec/profiles were "
            "given — the binding cannot be re-derived from before+profiles+plan, "
            "and pinTips is not a source of pin tips"
        )
    if dx is None or dy is None:
        moves = list(getattr(getattr(plan, "change", None), "moves", ()) or ())
        if not moves:
            raise DirectLabelRefused(
                "the plan states directLabelDecisions but carries no move rows"
            )
        deltas: set[tuple[float, float]] = set()
        for row in moves:
            if (
                getattr(row, "move_version", 1) != 1
                or getattr(row, "to_rotation", None) is not None
                or getattr(row, "from_at", None) is None
                or getattr(row, "to_at", None) is None
            ):
                raise DirectLabelRefused(
                    "directLabelDecisions is a translation-only statement; the plan "
                    "carries a re-orientation or an incomplete move row"
                )
            deltas.add((
                round(float(row.to_at[0]) - float(row.from_at[0]), 6),
                round(float(row.to_at[1]) - float(row.from_at[1]), 6),
            ))
        if len(deltas) != 1:
            raise DirectLabelRefused(
                f"the plan states {len(deltas)} different move deltas — one group "
                "translation is required to bind a direct label"
            )
        dx, dy = next(iter(deltas))
    rows = derive(before, circuit, profiles, decisions, float(dx), float(dy))
    actual = binding_digest(rows)
    if actual != digest:
        raise DirectLabelRefused(
            f"bindingDigest is {digest!r} but the before layout + circuit + "
            f"profiles + plan delta derive {actual!r} — the declaration, label or "
            "its physical binding changed after the plan was written"
        )
    return rows
