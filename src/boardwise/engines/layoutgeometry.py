"""Read-only projection of a :class:`LayoutPlan` onto the move planner's geometry.

The offline move chain has no editor and therefore no ``sch.geometry`` dump. The
existing move planner (:mod:`boardwise.engines.moveblock`) reads exactly one
shape, and this module is the one place that turns a compiled LayoutPlan into
it — it decides no coordinate, adds no obstacle and moves nothing.

**Every id this module invents is a layout index, never a host primitive id.**
A plan's parts, segments, labels and flags carry no canvas id (``LayoutPlan`` has
no such field), so the projection names them ``layout:part:<part_id>``,
``layout:seg:<index>``, ``layout:label:<index>`` and ``layout:flag:<index>``.
The consumer declares that in ``PlanSource.idKind = "layout-index"``; an id from
this module must never be sent to the host, and ``edit apply`` refuses such a
plan by that declaration.

What is projected, and why each part of it is load-bearing:

* **components** — every plan part with its pose, and every power symbol as a
  ``netflag`` component. The planner reads the part origins as occupancy and the
  attachments as things a redraw would drop; leaving the flags out would let a
  wire be redrawn under a flag nobody replaced.
* **wires** — each segment's ordered points and its net.
* **netlabels** — each label with its anchor. A label that sits on a wire the
  plan takes off is a refusal in the planner unless an attachment op accounts
  for it, which is exactly the honest answer for a v1 translation.
* **bboxes** — deliberately empty. A LayoutPlan states no measured body boxes,
  and inventing one would be a second geometry. The absence is disclosed by the
  work order's ``coverage.missing``, never reported as "nothing there".

Pin tips are not read here from ``LayoutPlan``: the one producer is
:func:`boardwise.engines.drawapply.posed_pin_offsets`, turned into page
coordinates by the part's own origin (the same ruler
:func:`boardwise.engines.readability.derive_netlist` uses).
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

from ..core.layoutplan import LayoutPlan
from ..core.symbolprofile import SymbolProfile
from . import readability
from .drawapply import posed_pin_offsets

#: The one id kind a projected coordinate here can mean. Written into
#: ``PlanSource.idKind`` so no reader mistakes it for a host primitive id.
ID_KIND = "layout-index"

PART_PREFIX = "layout:part:"
SEGMENT_PREFIX = "layout:seg:"
LABEL_PREFIX = "layout:label:"
FLAG_PREFIX = "layout:flag:"


class LayoutGeometryError(ValueError):
    """The LayoutPlan cannot be projected into a geometry the planner can read."""


def designator_of(part: Any) -> str:
    """The name a plan part answers to: its reference, else its spec id."""
    reference = str(getattr(part, "reference", "") or "").strip()
    if reference:
        return reference
    return str(getattr(part, "part_id", "") or "").strip()


def part_id(part: Any) -> str:
    return f"{PART_PREFIX}{part.part_id}"


def segment_id(index: int) -> str:
    return f"{SEGMENT_PREFIX}{index}"


def label_id(index: int) -> str:
    return f"{LABEL_PREFIX}{index}"


def flag_id(index: int) -> str:
    return f"{FLAG_PREFIX}{index}"


def _part_name_conflicts(plan: LayoutPlan) -> list[str]:
    """Designators this projection would make ambiguous.

    ``moveblock.resolve_group`` reads a designator from the geometry, so two
    plan parts that answer to one name would resolve to whichever came first.
    An empty designator is equally unusable: it names no part.
    """
    seen: dict[str, int] = {}
    for part in plan.parts:
        name = designator_of(part)
        seen[name] = seen.get(name, 0) + 1
    return sorted(name for name, count in seen.items() if count > 1 or not name)


def geometry(plan: LayoutPlan) -> dict[str, Any]:
    """The ``sch.geometry``-shaped view the move planner consumes.

    Read-only: the returned document is fresh, and nothing in ``plan`` is
    touched. Duplicate or empty designators are refused rather than resolved by
    list order.
    """
    if not isinstance(plan, LayoutPlan):
        raise LayoutGeometryError(
            f"layout must be a LayoutPlan, got {type(plan).__name__}"
        )
    conflicts = _part_name_conflicts(plan)
    if conflicts:
        raise LayoutGeometryError(
            "layout part(s) "
            + ", ".join(repr(name) for name in conflicts)
            + " carry a duplicate or empty designator — the planner resolves a "
            "group by name, so two parts answering to one name have no "
            "unambiguous pose"
        )
    components: list[dict[str, Any]] = []
    for part in plan.parts:
        components.append({
            "primitiveId": part_id(part),
            "state": {
                "ComponentType": "part",
                "Designator": designator_of(part),
                "X": float(part.x),
                "Y": float(part.y),
                "Rotation": float(part.rotation),
                "Mirror": bool(part.mirror),
            },
        })
    for index, symbol in enumerate(plan.power_symbols):
        components.append({
            "primitiveId": flag_id(index),
            "state": {
                "ComponentType": "netflag",
                "Net": symbol.net,
                "Name": symbol.net,
                "X": float(symbol.x),
                "Y": float(symbol.y),
                "Rotation": float(symbol.rotation),
            },
        })
    wires = [
        {
            "primitiveId": segment_id(index),
            "state": {
                "Net": segment.net,
                "Line": [
                    float(value)
                    for point in segment.points
                    for value in (point[0], point[1])
                ],
            },
        }
        for index, segment in enumerate(plan.segments)
    ]
    netlabels = [
        {
            "primitiveId": label_id(index),
            "state": {
                "Net": label.net,
                "X": float(label.x),
                "Y": float(label.y),
                "Rotation": float(label.rotation),
            },
        }
        for index, label in enumerate(plan.labels)
    ]
    return {
        "components": components,
        "wires": wires,
        "netlabels": netlabels,
        # A LayoutPlan states no measured body box; an empty table is the
        # absence of that fact, disclosed by the work order's coverage.
        "bboxes": {},
        "meta": {"available": {
            "components": True, "wires": True, "netlabels": True, "bboxes": False,
        }},
    }


def profile_map(
    profiles: Iterable[SymbolProfile] | Mapping[str, SymbolProfile],
) -> dict[str, SymbolProfile]:
    """``symbol_ref -> SymbolProfile``, refusing a duplicate or missing symbol."""
    out: dict[str, SymbolProfile] = {}
    items = profiles.values() if isinstance(profiles, Mapping) else profiles
    for profile in items:
        if not isinstance(profile, SymbolProfile):
            raise LayoutGeometryError(
                f"profiles holds a {type(profile).__name__}, expected a SymbolProfile"
            )
        ref = str(profile.symbol_ref or "").strip()
        if not ref:
            raise LayoutGeometryError("a profile states no symbolRef")
        if ref in out:
            raise LayoutGeometryError(
                f"two profiles claim symbol {ref!r} — one symbol has one geometry"
            )
        out[ref] = profile
    return out


def require_profiles(
    plan: LayoutPlan,
    profiles: Iterable[SymbolProfile] | Mapping[str, SymbolProfile],
) -> dict[str, SymbolProfile]:
    """Every plan part's symbol must be in the book, or the plan is refused.

    Without the profile there are no pin tips for that part: the wire planner
    could not tell which wires touch the group and the after netlist could not
    be derived. A check that skipped the part would report a circuit it never
    read, so this is a named refusal and never a silent omission.
    """
    book = profile_map(profiles)
    missing = sorted({
        str(part.symbol_ref or "").strip()
        for part in plan.parts
        if str(part.symbol_ref or "").strip() not in book
    })
    if missing:
        raise LayoutGeometryError(
            "no profile for symbol(s) " + ", ".join(repr(ref) for ref in missing)
            + " — without the symbol's pin tips neither the wire plan nor the "
            "after netlist can be read, and guessing is not an option"
        )
    return book


def pin_points(
    plan: LayoutPlan,
    profiles: Iterable[SymbolProfile] | Mapping[str, SymbolProfile],
) -> dict[str, dict[str, tuple[float, float]]]:
    """``designator -> {pin: (x, y)}`` in page coordinates, for every part.

    The offsets come from :func:`boardwise.engines.drawapply.posed_pin_offsets`
    — the one ruler — and the part's own origin places them. The part pose is a
    **file** angle, the same convention the readability checker projects with.
    """
    book = require_profiles(plan, profiles)
    out: dict[str, dict[str, tuple[float, float]]] = {}
    for part in plan.parts:
        profile = book[str(part.symbol_ref or "").strip()]
        offsets = posed_pin_offsets(
            profile, float(part.rotation), bool(part.mirror),
        )
        out[designator_of(part)] = {
            str(number): (float(part.x) + dx, float(part.y) + dy)
            for number, (dx, dy) in offsets.items()
        }
    return out


def wire_indices(plan: LayoutPlan) -> dict[str, int]:
    """``layout:seg:<i> -> i`` for every segment (the after map's only form)."""
    return {segment_id(index): index for index in range(len(plan.segments))}


def label_indices(plan: LayoutPlan) -> dict[str, int]:
    return {label_id(index): index for index in range(len(plan.labels))}


def flag_indices(plan: LayoutPlan) -> dict[str, int]:
    return {flag_id(index): index for index in range(len(plan.power_symbols))}


def segment_index(primitive_id: str) -> int | None:
    """The list index a ``layout:seg:<i>`` id names, or ``None``.

    The inverse of :func:`segment_id`, used to bind a planned wire row back to
    the ``wireIndices`` map the after-input states. A foreign id answers
    ``None`` rather than being guessed from its position.
    """
    text = str(primitive_id or "")
    if not text.startswith(SEGMENT_PREFIX):
        return None
    tail = text[len(SEGMENT_PREFIX):]
    if not tail.isdigit():
        return None
    return int(tail)


def pin_nets(
    plan: LayoutPlan,
    profiles: Iterable[SymbolProfile] | Mapping[str, SymbolProfile],
) -> dict[tuple[str, str], str]:
    """``(designator, pin) -> net id`` read off the drawing itself.

    The partition comes from :func:`boardwise.engines.readability.derive_netlist`
    — the drawing's own conductor reading, never a spec hand-fill. The *name* is
    this function's own stable label for the partition (``offline-net:<sorted
    pins>``) because the planner compares islands by name-keyed sets and a plan's
    segments carry no host net id; two pins share the name exactly when the
    drawing makes them one node. An unwired or alone pin reads ``""``.
    """
    derived = readability.derive_netlist(plan, require_profiles(plan, profiles))
    by_part = {part.part_id: designator_of(part) for part in plan.parts}
    out: dict[tuple[str, str], str] = {}
    for pin_ref, group in derived.pin_group.items():
        spec_id, _, number = pin_ref.rpartition(".")
        if not spec_id or not number:
            raise LayoutGeometryError(
                f"derive_netlist reported pin {pin_ref!r}, which is not "
                "'<partId>.<pin>'"
            )
        name = ""
        if len(group) > 1:
            name = "offline-net:" + "|".join(sorted(group))
        out[(by_part.get(spec_id, spec_id), number)] = name
    return out
