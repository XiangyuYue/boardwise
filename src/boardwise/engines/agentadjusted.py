"""Agent-adjusted work orders, never a second live move planner.

The semantic layer names *why* a part should move and which V4 evidence owns the
part. The existing :mod:`boardwise.engines.moveblock` planner/apply path remains
the only judge of target occupancy, wire redraw, netlist identity and findings.
A work order is therefore always ``status=proposed`` with both proofs false.

When the direct move is refused for an *attachment* (a flag or label the
move-block planner will not re-attach), ``strategy="recompile-with-locks"`` adds
the same group's **page** locks for the existing PresentationSpec compiler. That
segment is data for the existing guards — not a planner, not an automatic step,
and the direct move stays the order's named ``nextCommand``.

The locks are page locks because the pose the evidence carries is a page pose:
``pagecompiler.page_presentation_view`` translates a *module* lock by its
module's offset before the page's checks see it, so a module-scope segment would
land every part at pose + delta + offset on any page whose module is not at the
origin. A page lock (057 sec.3) is already in page coordinates and is passed as
it is, and the pose it may not state stays the module drawing's.

A page lock is also why this segment cannot be trusted with a subset of a module:
the page compiler derives a module's **origin** from a page lock point
(``pagecompiler._page_origins``), so locking one part moves every companion in
that module, and the page packer re-places the modules the group does not name.
Nothing in the evidence sidecar proves module membership — pages are attribution
boundaries — so the caller supplies the page's ``PresentationSpec`` and the
group is refused unless every member of each module it touches is named. And a
page lock pins a position, never a pose: a measured rotation that is not a
multiple of 360, or a mirror, is refused rather than silently re-posed.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..core.circuitspec import CircuitSpec
from ..core.changeplan import (
    OFFLINE_EVIDENCE_SCHEMA,
    OFFLINE_ID_KIND,
    OFFLINE_SOURCE_MODE,
    ChangePlan,
    ChangePlanError,
    PlanMove,
    PlanSource,
    move_block_plan,
)
from ..core.layoutplan import LayoutPlan, LayoutText
from ..core.presentationspec import PresentationSpec
from ..core.symbolprofile import SymbolPose, SymbolProfile
from ..core import textmetrics
from . import directlabels, fixedjunctions, layoutgeometry, moveblock
from .drawapply import load_library as load_profile_library

SCHEMA = "boardwise.agent-adjusted-move/1"
#: The offline work order (see :func:`propose_layout_move`). A v1 consumer
#: dispatches on this value, and the live branch never writes it.
LAYOUT_SCHEMA = "boardwise.agent-adjusted-move/2"
EVIDENCE_SCHEMA = "boardwise.v4-presentation-evidence/1"
AFTER_INPUT_SCHEMA = "boardwise.move-after-input/1"
AFTER_PROOF_SCHEMA = "boardwise.move-after-proof/1"

#: The closed vocabulary a work order's `attachmentDecisions` may state. The
#: coordinates are never stated: `moveblock.plan_attachments` re-derives the row
#: and the live planner decides where it can honour it.
ATTACHMENT_DECISION_ACTIONS: tuple[str, ...] = (
    "keep", "move-with-group", "move-to",
)

#: The direct move the work order has always named (`edit plan --move`).
STRATEGY_DIRECT = "direct-move"
#: The opt-in alternative for when that direct move is *refused* for an
#: attachment, because a lock cannot re-attach anything by itself: the group is
#: recompiled under page locks instead.
STRATEGY_RECOMPILE_WITH_LOCKS = "recompile-with-locks"
STRATEGIES: tuple[str, ...] = (STRATEGY_DIRECT, STRATEGY_RECOMPILE_WITH_LOCKS)

#: A page lock's closed key set (057 sec.3): `scope` says the coordinates are the
#: page's and a page lock carries no rotation — the pose stays the module
#: drawing's. This segment states page locks only: a module lock states a
#: rotation and is translated by its module's offset on the page
#: (``pagecompiler.page_presentation_view``), which would move a measured page
#: pose a second time.
PAGE_LOCK_KEYS: tuple[str, ...] = ("partId", "x", "y", "scope")


def _number(value: Any) -> float:
    return f"{float(value):g}"


def _measured_pose(instance: dict[str, Any]) -> tuple[float, float] | None:
    """The instance's declared page pose, or ``None`` when the evidence has none.

    ``v4facts.presentation_evidence`` copies a COMPONENT record's x/y when the
    record declares them and never infers them, so evidence whose records state
    no pose has no coordinates to lock. Nothing here invents one: an unposed
    part refuses below.
    """
    x, y = instance.get("x"), instance.get("y")
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
    return float(x), float(y)


def _module_members(module: Any) -> list[str]:
    """A module's parts, in the spec's order, normalised for comparison."""
    return [str(part).strip().upper() for part in module.parts if str(part).strip()]


def _member_proof(spec: PresentationSpec, names: list[str]) -> tuple[list[str], list[str]]:
    """The modules the group touches, and the ones it leaves alone.

    A page lock derives its module's origin, so the module is a rigid body: the
    group is only honest when every member of every module it touches is named.
    Raises a :class:`ValueError` that names each missing companion, and refuses
    a named part no module claims — an unproven part is not "probably alone".
    """
    member_of: dict[str, list[str]] = {}
    members_of: dict[str, list[str]] = {}
    order: list[str] = []
    for module in spec.modules:
        members = _module_members(module)
        members_of[module.id] = members
        order.append(module.id)
        for member in members:
            member_of.setdefault(member, []).append(module.id)
    unowned = [name for name in names if name not in member_of]
    if unowned:
        raise ValueError(
            "the PresentationSpec gives no module for " + ", ".join(unowned)
            + ": a recompile-with-locks group must be the members of a module, "
            "and a part no module claims has no member proof to offer (name its "
            "module in the spec, or use the direct move)"
        )
    chosen = set(names)
    claimed = [mid for mid in order if any(member in chosen for member in members_of[mid])]
    incomplete = [
        (mid, [member for member in members_of[mid] if member not in chosen])
        for mid in claimed
    ]
    incomplete = [(mid, missing) for mid, missing in incomplete if missing]
    if incomplete:
        detail = "; ".join(
            f"module {mid!r} also contains " + ", ".join(missing)
            for mid, missing in incomplete
        )
        raise ValueError(
            "the group names only part of a rigid module: " + detail
            + ". A page lock pins one part's position and the page compiler "
            "derives the whole module's origin from it, so the recompile would "
            "move every member while the work order names only "
            + ", ".join(names)
            + ". Name every member of the module(s) it touches, or use the "
            "direct move, which moves exactly the named parts"
        )
    claimed_set = set(claimed)
    return claimed, [mid for mid in order if mid not in claimed_set]


def _pose_refusal(name: str, detail: str) -> ValueError:
    return ValueError(
        f"{name} {detail}: a page lock pins a position, not a pose, so a "
        "recompile would land the part in the module drawing's pose and the "
        "page-level lock check would not see the change — it reads a page "
        "lock's rotation off the drawing it is checking. Use the direct move "
        "(`boardwise edit plan --move`), which moves the part as it stands, or "
        "state the pose in the module drawing."
    )


def _refuse_a_pose_a_lock_cannot_keep(
    names: list[str], selected: list[dict[str, Any]],
) -> None:
    """A page lock cannot state rotation or mirror: refuse rather than re-pose.

    ``rotation`` must be a finite number and a multiple of 360 to be the same
    pose a page lock can keep; NaN, inf, a string, a bool and a missing value
    are all unreadable and refuse rather than pass through. ``isMirror`` true
    is refused outright. The direct move is untouched by this: it moves the
    part as it stands.
    """
    for name, part in zip(names, selected):
        if bool(part.get("isMirror", False)):
            raise _pose_refusal(name, "is measured mirrored (isMirror=true)")
        rotation = part.get("rotation", 0)
        if isinstance(rotation, bool) or not isinstance(rotation, (int, float)):
            raise _pose_refusal(
                name, f"has no finite measured rotation ({rotation!r})"
            )
        if not math.isfinite(float(rotation)):
            raise _pose_refusal(
                name, f"has no finite measured rotation ({rotation!r})"
            )
        if float(rotation) % 360:
            raise _pose_refusal(name, f"is measured at rotation {_number(rotation)}")


def _recompile_with_locks(
    selected: list[dict[str, Any]],
    sources: list[dict[str, Any]],
    names: list[str],
    dx: float,
    dy: float,
    presentation: PresentationSpec | Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The locks for recompiling this whole group, or a refusal saying why not.

    The segment is data, never a plan: it hands the moved parts' target poses to
    the existing PresentationSpec compiler, whose own layout/readability/flag
    guards judge them. It states no new device and no narrower group — the
    caller's designators *are* the group, and its modules must prove it.

    Each lock is a **page** lock: the measured page pose plus the delta, in page
    coordinates, exactly as ``presentation_evidence`` read them off the COMPONENT
    record. A module lock would be the same numbers read in its module's drawing,
    and the page would then translate them by the module's offset — the part
    would land one module offset away from where it was measured. No rotation is
    stated: a page lock pins a position, and the pose it lands in is the module
    drawing's (057 sec.3).

    ``sources`` are the evidence instances the poses are read from: the work
    order's own ``instances`` keep the identity-and-rotation shape they always
    had and are never widened with coordinates.

    ``presentation`` is the page's PresentationSpec, and it is **required**: it
    is the only document that says which parts form a module, and a page lock
    moves a whole module. Its members prove the group (no subset, no unclaimed
    part), and the measured pose must be one a page lock can keep.
    """
    if presentation is None:
        raise ValueError(
            "recompile-with-locks needs the page's PresentationSpec to prove the "
            "group: a page lock pins one part's position and the page compiler "
            "derives that part's whole module origin from it, so every member the "
            "group does not name still moves. Pass `--presentation "
            "<presentation.json>` (CLI) or `presentation=` (this API); without it "
            "the work order could name one part and move its companions."
        )
    if isinstance(presentation, PresentationSpec):
        spec = presentation
    elif isinstance(presentation, Mapping):
        spec = PresentationSpec.from_dict(presentation)
    else:
        raise TypeError(
            "presentation must be a PresentationSpec or its JSON object, not "
            f"{type(presentation).__name__}"
        )
    claimed_ids, other_ids = _member_proof(spec, names)
    _refuse_a_pose_a_lock_cannot_keep(names, selected)
    unposed = [name for name, part in zip(names, sources) if _measured_pose(part) is None]
    if unposed:
        raise ValueError(
            "the evidence carries no x/y pose for "
            + ", ".join(unposed)
            + ": a page lock without a measured pose would be fabricated (the "
            "v4-facts sidecar copies x/y only when the COMPONENT record declares "
            "them and never infers them); supply evidence that states the "
            "instance poses"
        )
    pages = sorted({part["pageUuid"] for part in selected if part["pageUuid"]})
    if len(pages) > 1:
        raise ValueError(
            "the selected designators span pages ("
            + ", ".join(pages)
            + "); a recompile lands on one page, so pass one page's group"
        )
    locks = []
    for part, source in zip(selected, sources):
        pose_x, pose_y = _measured_pose(source)  # type: ignore[misc]
        locks.append({
            "partId": part["designator"],
            "x": pose_x + float(dx),
            "y": pose_y + float(dy),
            "scope": "page",
        })
    page_uuid = pages[0] if pages else ""
    return {
        "strategy": STRATEGY_RECOMPILE_WITH_LOCKS,
        "automatic": False,
        "appliesOnlyWhen": (
            "the direct move was refused: `boardwise edit plan --move` reports a "
            "moved part whose flag/label or wire attachment the move-block "
            "planner will not re-attach. This is an alternative somebody "
            "chooses, never a step that runs by itself."
        ),
        "designators": list(names),
        "partIds": [part["partId"] for part in selected],
        "pageUuid": page_uuid,
        "locks": locks,
        "lockScope": "page",
        "lockContract": (
            "Every lock is a PresentationSpec.userLocks page lock (057 sec.3): "
            "partId/x/y/scope=page and no rotation — a page lock pins a position, "
            "and the pose it lands in is the module drawing's, so this segment "
            "never writes one and refuses a measured pose it cannot keep (a "
            "rotation that is not a multiple of 360, a mirror, or no readable "
            "rotation). x/y are the measured page pose plus the delta, already in "
            "page coordinates: the page compiler passes a page lock through "
            "untranslated, derives the module's origin from it, and the nine "
            "re-check it on the merged drawing. A module lock would be translated "
            "by its module's offset and land one offset away. Because the origin "
            "is derived from the lock, a page lock moves the part's whole module."
        ),
        "presentationSpecReview": [
            "Add these locks to presentationSpec.userLocks of the PresentationSpec "
            "that already describes this page. They are page locks: the page "
            "passes them through untranslated and re-checks them on the merged "
            "drawing.",
            "The group, not the MCU alone, is the unit: every service part, flag "
            "attachment and label relationship this group has goes through the "
            "recompile with it. `designators` is that whole group and no other "
            "part may be added on its behalf.",
            (
                "The member proof is the PresentationSpec supplied with this "
                "order: module(s) " + ", ".join(claimed_ids) + " claim exactly "
                "the parts in `designators`, and every member of each claimed "
                "module is named — a page lock derives the whole module's "
                "origin, so a subset would move unnamed companions."
            ),
            "Only the module(s) named above are proven complete, not the page: the "
            "page packer also re-packs "
            + (
                "module(s) " + ", ".join(other_ids) + ", which this group does not name, "
                if other_ids
                else "every module the spec does not put in this group "
                "(this spec declares none outside it), "
            )
            + "so read the whole recompiled plan before applying it. This work "
            "order does not claim that only " + ", ".join(names) + " move.",
        ],
        "followUp": [
            {
                "command": [
                    "boardwise", "draw", "compile",
                    "--circuit", "<circuit.json>",
                    "--presentation", "<presentation.json>",
                    "--profiles", "<profiles.json>",
                ],
                "when": "after the locks are in the PresentationSpec",
            },
            {
                "command": [
                    "boardwise", "draw", "plan",
                    "--circuit", "<circuit.json>",
                    "--presentation", "<presentation.json>",
                    "--profiles", "<profiles.json>",
                ],
                "when": "the regenerated plan is what apply then checks",
            },
            {
                "command": [
                    "boardwise", "draw", "apply", "<plan.json>",
                    "--page", page_uuid,
                    "--circuit", "<circuit.json>",
                    "--presentation", "<presentation.json>",
                    "--profiles", "<profiles.json>",
                ],
                "when": (
                    "lands on the original pageUuid and reuses that page; the page "
                    "is never created for this and the same guarded apply path runs"
                ),
            },
        ],
        "guards": [
            "The move-block attachment refusal stays exactly as it is: this "
            "segment never asks for a flag or wire to be re-attached.",
            "The compiler's own layout and readability checks still decide whether "
            "the locked group draws, and a lock that conflicts with the grammar is "
            "reported, never dropped.",
        ],
        "doesNotProve": [
            "targetFreeProven", "netlistIdentityProven",
        ],
    }


def _after_input_error(where: str, message: str) -> ValueError:
    return ValueError(f"after-input {where}: {message}")


_AFTER_INPUT_KEYS = frozenset({
    "schema", "beforeLayout", "circuit", "presentation", "profiles",
    "wireIndices", "labelIndices", "flagIndices", "pinTips", "pageBox",
    "keepouts",
})

#: Optional after-input key (P2b): the complete derived binding of a declared
#: offline direct-pin label decision.  A reader re-derives these rows from
#: before + circuit + profiles + the plan; the carried copy is compared, never
#: trusted.
_AFTER_INPUT_OPTIONAL_KEYS = frozenset({"directLabels"})


@dataclass(frozen=True)
class AfterInput:
    """One validated ``boardwise.move-after-input/1`` document.

    The four parsed objects are the repository's own specs — this is not a
    second model. ``document`` is the JSON as read, and it is what a proof
    carries: re-verifying reads it back through the same parser, so the proof's
    input is the whole input and nothing is re-derived from a side channel.
    """

    document: dict[str, Any]
    before: LayoutPlan
    circuit: CircuitSpec
    presentation: PresentationSpec
    profiles: tuple[SymbolProfile, ...]
    wire_indices: dict[str, int]
    label_indices: dict[str, int]
    flag_indices: dict[str, int]
    pin_tips: dict[str, dict[str, tuple[float, float]]]
    page_box: tuple[float, float, float, float]
    keepouts: tuple[Any, ...]
    direct_labels: tuple[dict[str, Any], ...] = ()


def _finite_point(value: Any, where: str) -> tuple[float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise _after_input_error(where, f"is {value!r}, not an (x, y) pair")
    x, y = value
    if (
        isinstance(x, bool) or isinstance(y, bool)
        or not isinstance(x, (int, float)) or not isinstance(y, (int, float))
        or not math.isfinite(float(x)) or not math.isfinite(float(y))
    ):
        raise _after_input_error(where, f"is {value!r}, not two finite numbers")
    return float(x), float(y)


def _index_map(value: Any, where: str) -> dict[str, int]:
    if not isinstance(value, Mapping):
        raise _after_input_error(
            where, f"is a JSON {type(value).__name__}, not an object of canvas id -> index"
        )
    out: dict[str, int] = {}
    for key, index in value.items():
        if not isinstance(key, str) or not key.strip():
            raise _after_input_error(where, f"is keyed {key!r}; an empty canvas id is not an index")
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            raise _after_input_error(
                where, f"[{key!r}] is {index!r}, not a non-negative integer"
            )
        out[key.strip()] = index
    return out


def parse_after_input(payload: Any) -> AfterInput:
    """Parse and validate one after-input document, or refuse it by name.

    Unknown or missing top-level keys, a wrong schema, an unreadable nested
    spec, a duplicate profile and any malformed index/pin table are refusals —
    a proof built from a guess would be a proof of nothing.
    """
    if not isinstance(payload, Mapping):
        raise _after_input_error("$", f"is a JSON {type(payload).__name__}, not an object")
    unknown = sorted(set(payload) - _AFTER_INPUT_KEYS - _AFTER_INPUT_OPTIONAL_KEYS)
    missing = sorted(_AFTER_INPUT_KEYS - set(payload))
    if unknown:
        raise _after_input_error(
            "$", "has unknown key(s) " + ", ".join(unknown)
            + " — the document is closed, and a key this reader ignores could be "
            "load-bearing input nobody checked"
        )
    if missing:
        raise _after_input_error("$", "is missing key(s) " + ", ".join(missing))
    if payload.get("schema") != AFTER_INPUT_SCHEMA:
        raise _after_input_error(
            "schema", f"is {payload.get('schema')!r}; expected {AFTER_INPUT_SCHEMA!r}"
        )

    try:
        before = LayoutPlan.from_dict(payload["beforeLayout"])
    except (ValueError, TypeError) as exc:
        raise _after_input_error("beforeLayout", str(exc)) from exc
    try:
        circuit = CircuitSpec.from_dict(payload["circuit"])
    except (ValueError, TypeError) as exc:
        raise _after_input_error("circuit", str(exc)) from exc
    try:
        presentation = PresentationSpec.from_dict(payload["presentation"])
    except (ValueError, TypeError) as exc:
        raise _after_input_error("presentation", str(exc)) from exc

    raw_profiles = payload["profiles"]
    if not isinstance(raw_profiles, list):
        raise _after_input_error(
            "profiles", f"is a JSON {type(raw_profiles).__name__}, not a list of SymbolProfile"
        )
    profiles: list[SymbolProfile] = []
    seen_symbols: set[str] = set()
    for index, item in enumerate(raw_profiles):
        if not isinstance(item, Mapping):
            raise _after_input_error(
                f"profiles[{index}]", f"is a JSON {type(item).__name__}, not an object"
            )
        try:
            profile = SymbolProfile.from_dict(item)
        except (ValueError, TypeError) as exc:
            raise _after_input_error(f"profiles[{index}]", str(exc)) from exc
        if profile.symbol_ref in seen_symbols:
            raise _after_input_error(
                f"profiles[{index}]", f"repeats symbol {profile.symbol_ref!r}"
            )
        seen_symbols.add(profile.symbol_ref)
        profiles.append(profile)

    wire_indices = _index_map(payload["wireIndices"], "wireIndices")
    label_indices = _index_map(payload["labelIndices"], "labelIndices")
    flag_indices = _index_map(payload["flagIndices"], "flagIndices")

    raw_tips = payload["pinTips"]
    if not isinstance(raw_tips, Mapping):
        raise _after_input_error(
            "pinTips", f"is a JSON {type(raw_tips).__name__}, not {{designator: {{pin: (x, y)}}}}"
        )
    pin_tips: dict[str, dict[str, tuple[float, float]]] = {}
    for designator, table in raw_tips.items():
        if not isinstance(designator, str) or not designator.strip():
            raise _after_input_error("pinTips", f"is keyed {designator!r}")
        if not isinstance(table, Mapping):
            raise _after_input_error(
                f"pinTips[{designator!r}]",
                f"is a JSON {type(table).__name__}, not {{pin: (x, y)}}",
            )
        row: dict[str, tuple[float, float]] = {}
        for number, point in table.items():
            if not isinstance(number, str) or not number.strip():
                raise _after_input_error(f"pinTips[{designator!r}]", f"is keyed {number!r}")
            row[number.strip()] = _finite_point(
                point, f"pinTips[{designator!r}][{number!r}]"
            )
        pin_tips[designator.strip()] = row

    raw_box = payload["pageBox"]
    if not isinstance(raw_box, (list, tuple)) or len(raw_box) != 4:
        raise _after_input_error(
            "pageBox", f"is {raw_box!r}, not a four-number page box"
        )
    page_box = (
        _finite_point([raw_box[0], raw_box[1]], "pageBox")[0],
        _finite_point([raw_box[0], raw_box[1]], "pageBox")[1],
        _finite_point([raw_box[2], raw_box[3]], "pageBox")[0],
        _finite_point([raw_box[2], raw_box[3]], "pageBox")[1],
    )
    if page_box[2] <= page_box[0] or page_box[3] <= page_box[1]:
        raise _after_input_error("pageBox", f"is {page_box!r}, not a positive page box")

    raw_keepouts = payload["keepouts"]
    if not isinstance(raw_keepouts, list):
        raise _after_input_error(
            "keepouts", f"is a JSON {type(raw_keepouts).__name__}, not a list"
        )

    raw_direct = payload.get("directLabels", [])
    if not isinstance(raw_direct, list):
        raise _after_input_error(
            "directLabels", f"is a JSON {type(raw_direct).__name__}, not a list"
        )
    direct_labels: list[dict[str, Any]] = []
    for index, item in enumerate(raw_direct):
        if not isinstance(item, Mapping):
            raise _after_input_error(
                f"directLabels[{index}]",
                f"is a JSON {type(item).__name__}, not an object",
            )
        direct_labels.append(copy.deepcopy(dict(item)))

    return AfterInput(
        document=copy.deepcopy(dict(payload)),
        before=before,
        circuit=circuit,
        presentation=presentation,
        profiles=tuple(profiles),
        wire_indices=wire_indices,
        label_indices=label_indices,
        flag_indices=flag_indices,
        pin_tips=pin_tips,
        page_box=page_box,  # type: ignore[arg-type]
        keepouts=tuple(raw_keepouts),
        direct_labels=tuple(direct_labels),
    )


def load_after_input(path: str | Path) -> AfterInput:
    """Read one after-input file, or refuse it without a traceback."""
    source = Path(path)
    try:
        text = source.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"after-input {path} is not UTF-8 ({exc})") from exc
    except OSError as exc:
        raise ValueError(f"after-input {path} cannot be read ({exc})") from exc
    try:
        payload = json.loads(text)
    except ValueError as exc:
        raise ValueError(f"after-input {path} is not JSON ({exc})") from exc
    return parse_after_input(payload)


def _as_after_input(value: Any) -> AfterInput:
    if isinstance(value, AfterInput):
        return value
    if isinstance(value, Mapping):
        return parse_after_input(value)
    raise ValueError(
        "after-input must be an AfterInput or its JSON object, got "
        f"{type(value).__name__}"
    )


def _after_proof_refusal(message: str) -> ValueError:
    return ValueError(f"move-after proof: {message}")


def _target_text_rows(parsed: AfterInput, plan: Any) -> tuple[LayoutText, ...]:
    """Already-**measured** reference/value rows at the plan's target pose (700AG).

    Only a v2 re-orientation has a target pose with no before measurement, so
    this answers rows for exactly that shape and nothing else: a translation's
    rows are the moved ones the projection already follows, and the old document
    has no target pose to read.

    The rows come from :func:`boardwise.core.textmetrics.symbol_rows` — the one
    existing model of where the host prints a part's own text — with the part's
    target origin and pose. Its own rule decides whether the pose was measured:
    a profile whose table states no anchor for it returns no row, and this
    function then contributes nothing rather than a guessed box. A missing
    profile or circuit part is treated the same way (no fact, no text).
    """
    rows = [
        row for row in plan.change.moves
        if getattr(row, "move_version", 1) == 2
    ]
    if len(rows) != 1 or len(plan.change.moves) != 1:
        return ()
    row = rows[0]
    if row.to_rotation is None or row.to_at is None:
        return ()
    target = float(row.to_rotation)
    if target % 90.0 != 0.0:
        return ()
    name = (row.designator or "").strip()
    part = next(
        (
            item for item in parsed.before.parts
            if item.reference == name or item.part_id == name
        ),
        None,
    )
    if part is None or part.mirror:
        return ()
    profile = next(
        (item for item in parsed.profiles if item.symbol_ref == part.symbol_ref),
        None,
    )
    spec = next(
        (
            item for item in parsed.circuit.parts
            if item.id == part.part_id or item.id == (part.reference or "")
        ),
        None,
    )
    if profile is None or spec is None:
        return ()
    measured = textmetrics.symbol_rows(
        profile,
        (float(row.to_at[0]), float(row.to_at[1])),
        reference=part.reference or spec.id,
        value=spec.value,
        pose=SymbolPose(rotation=int(target) % 360, mirror=False),
    )
    out: list[LayoutText] = []
    for kind, text, box in measured:
        if not text:
            continue
        out.append(LayoutText(
            kind=kind,
            text=text,
            bbox=(box[0], box[1], box[2], box[3]),
            part_id=part.part_id,
            x=float(box[0]),
            y=float(box[1]),
            rotation=0.0,
        ))
    return tuple(out)


def build_after_proof(
    plan: Any, input_doc: Any, plan_path: str | Path,
) -> dict[str, Any]:
    """Build the recomputable after proof for one ChangePlan file.

    The plan file's **actual** bytes give ``planSha256``; ``layout_after_move``
    projects the plan onto the input's before layout, and ``review_move_after``
    is the only judge of the result. The proof carries the whole input and the
    reviewed after layout, so ``verify_after_proof`` can rebuild every byte from
    the input instead of trusting a stored verdict. A review that says ``ok:
    false`` still produces a proof — for diagnosis — and the caller must refuse
    to deliver it as a candidate.
    """
    from ..core.changeplan import ChangePlan

    if not isinstance(plan, ChangePlan):
        raise _after_proof_refusal(
            f"plan must be a ChangePlan, got {type(plan).__name__}"
        )
    path = Path(plan_path)
    try:
        raw_plan = path.read_bytes()
    except OSError as exc:
        raise _after_proof_refusal(
            f"the plan file {plan_path} cannot be read, so its sha256 cannot bind "
            f"the proof ({exc})"
        ) from exc
    parsed = _as_after_input(input_doc)
    try:
        direct_rows = directlabels.bindings_for_plan(
            plan, parsed.before, parsed.circuit, parsed.profiles,
        )
    except directlabels.DirectLabelRefused as exc:
        raise _after_proof_refusal(f"direct labels: {exc}") from exc
    if direct_rows is not None:
        if not parsed.direct_labels:
            raise _after_proof_refusal(
                "the plan states directLabelDecisions but the after-input carries "
                "no directLabels — the complete derived binding is required"
            )
        carried = json.dumps(
            list(parsed.direct_labels), sort_keys=True, separators=(",", ":"),
            ensure_ascii=True,
        )
        derived = json.dumps(
            direct_rows, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
        )
        if carried != derived:
            raise _after_proof_refusal(
                "after-input directLabels differ from the binding re-derived from "
                "before + circuit + profiles + the plan — a carried row is never "
                "trusted over the derivation, and its JSON field types must match "
                "exactly"
            )
    elif parsed.direct_labels:
        raise _after_proof_refusal(
            "after-input carries directLabels but the plan states no "
            "directLabelDecisions — the carried rows have no declaration"
        )
    target_texts = _target_text_rows(parsed, plan)
    after = moveblock.layout_after_move(
        parsed.before,
        plan,
        wire_indices=parsed.wire_indices,
        pin_tips=parsed.pin_tips,
        label_indices=parsed.label_indices,
        flag_indices=parsed.flag_indices,
        target_texts=target_texts or None,
        profiles=parsed.profiles,
        circuit=parsed.circuit,
    )
    plan_page = str(plan.source.page_uuid or "")
    after_page = str(after.target.page_uuid or "")
    if after_page != plan_page:
        raise _after_proof_refusal(
            f"the after layout is for page {after_page!r} but the plan names page "
            f"{plan_page!r} — the proof would be about a different page"
        )
    review = moveblock.review_move_after(
        parsed.before,
        after,
        parsed.circuit,
        parsed.presentation,
        parsed.profiles,
        page_box=parsed.page_box,
        keepouts=parsed.keepouts,
    )
    return {
        "schema": AFTER_PROOF_SCHEMA,
        "planSha256": hashlib.sha256(raw_plan).hexdigest(),
        "sourceSha256": str(plan.source.input_sha256 or ""),
        "input": parsed.document,
        "afterLayout": review.plan.to_jsonable(),
        "review": {
            "checker": moveblock.MOVE_AFTER_CHECKER,
            "ok": bool(review.ok),
            "identityDifferences": list(review.identity_differences),
            "hardViolations": [item.render() for item in review.check.hard_violations],
        },
    }


def verify_after_proof(
    plan: Any, proof: Any, plan_path: str | Path,
) -> None:
    """Recompute the whole proof from its input, or refuse it by name.

    Nothing stored is trusted: the expected document is rebuilt with
    :func:`build_after_proof` from ``proof["input"]`` and the plan file, and the
    **entire JSON document** must be equal. A changed plan byte, a changed
    input, a changed after layout, a review that is not ``ok`` and a page that
    is not the plan's page are all refusals. The proof's own verdict is never
    read as a pass without that recomputation.
    """
    if not isinstance(proof, Mapping):
        raise _after_proof_refusal(
            f"proof is a JSON {type(proof).__name__}, not an object"
        )
    if proof.get("schema") != AFTER_PROOF_SCHEMA:
        raise _after_proof_refusal(
            f"schema is {proof.get('schema')!r}; expected {AFTER_PROOF_SCHEMA!r}"
        )
    if "input" not in proof:
        raise _after_proof_refusal(
            "proof has no input — without it the expected document cannot be "
            "recomputed, and a stored verdict is not evidence"
        )
    expected = build_after_proof(plan, proof["input"], plan_path)
    if expected["review"]["ok"] is not True:
        raise _after_proof_refusal(
            "the recomputed review is not ok: "
            + "; ".join(expected["review"]["identityDifferences"])
            + ("; " if expected["review"]["identityDifferences"] else "")
            + "; ".join(expected["review"]["hardViolations"])
        )
    if proof.get("planSha256") != expected["planSha256"]:
        raise _after_proof_refusal(
            f"planSha256 is {proof.get('planSha256')!r}; the plan file now hashes "
            f"to {expected['planSha256']!r} — the plan changed after the proof"
        )
    if proof.get("sourceSha256") != expected["sourceSha256"]:
        raise _after_proof_refusal(
            f"sourceSha256 is {proof.get('sourceSha256')!r}; the plan's source "
            f"sha256 is {expected['sourceSha256']!r}"
        )
    stated = proof.get("review")
    if not isinstance(stated, Mapping) or stated.get("ok") is not True:
        raise _after_proof_refusal(
            "review.ok is not true — a proof whose own review says the after "
            "layout is not ok cannot be delivered as a candidate"
        )
    plan_page = str(plan.source.page_uuid or "")
    after_layout = proof.get("afterLayout")
    proof_page = ""
    if isinstance(after_layout, Mapping):
        target = after_layout.get("target")
        if isinstance(target, Mapping):
            proof_page = str(target.get("pageUuid") or "")
    if proof_page != plan_page:
        raise _after_proof_refusal(
            f"afterLayout pageUuid is {proof_page!r}; the plan names page "
            f"{plan_page!r} — the proof is about a different page"
        )
    if dict(proof) != expected:
        keys = list(expected) + sorted(set(proof) - set(expected))
        first = next(
            key for key in keys
            if key not in proof or key not in expected or proof.get(key) != expected[key]
        )
        raise _after_proof_refusal(
            f"{first} differs from the recomputed document — the proof is not "
            "the one this plan and input produce (the whole JSON must be equal)"
        )


def _attachment_decisions_of(
    raw_decisions: Any, work: Mapping[str, Any], *, allow_empty: bool,
) -> dict[str, str]:
    """The validated decision table of a work order, without its after-input.

    The shape gates live here once so the live pair reader
    (:func:`attachment_input_of`) and the offline reader
    (:func:`offline_attachment_decisions_of`) cannot drift: a non-object, an
    empty id, an action outside the closed vocabulary, a ``move-to`` with no
    stated target and an id repeated after stripping are each refused by name.
    ``allow_empty`` is the rotation order's "no affected attachment" answer
    (700V3); every other order must state at least one decision.
    """
    if not isinstance(raw_decisions, Mapping) or (not raw_decisions and not allow_empty):
        raise ValueError(
            "attachmentDecisions must be a non-empty object "
            "{attachmentPrimitiveId: 'keep'|'move-with-group'}"
        )
    decisions: dict[str, str] = {}
    for key, action in raw_decisions.items():
        if not isinstance(key, str) or not key.strip():
            raise ValueError(
                f"an attachment decision is keyed {key!r} — an empty id cannot be "
                "matched to a planned attachment"
            )
        if not isinstance(action, str) or action not in ATTACHMENT_DECISION_ACTIONS:
            raise ValueError(
                f"the decision for {key!r} is {action!r}; this build reads "
                + ", ".join(ATTACHMENT_DECISION_ACTIONS) + " only"
            )
        decisions[key.strip()] = action
    if "move-to" in decisions.values() and "attachmentTargets" not in work:
        raise ValueError(
            "attachmentDecisions states a move-to but the order carries no "
            "attachmentTargets — a move-to target has to be stated by the "
            "agent, never guessed by the executor"
        )
    if len(decisions) != len(raw_decisions):
        raise ValueError(
            "attachmentDecisions repeats an id once surrounding whitespace is "
            "stripped — two decisions for one attachment would fight"
        )
    return decisions


def offline_attachment_decisions_of(
    work: Mapping[str, Any],
) -> dict[str, str] | None:
    """The optional ``attachmentDecisions`` of an **offline** v2 order (711A).

    An attachment's fate is the agent's semantic decision, not a proof: it is
    read here and handed to the existing :func:`moveblock.plan_attachments`,
    which re-derives every row and refuses a missing, extra or impossible one.
    Unlike the live pair the **after-input** is generated by
    :func:`plan_layout_move`, so it stays refused by name — the pair is not
    demanded, and stating one is still not this order's proof.

    A table without declared ``wirePaths`` is refused: a decision names the fate
    of a wire this move takes off, and an offline order has no other statement
    that says which wire that is (the live lane's page provides it). ``move-to``
    is refused too — it re-orients an attachment against a host page this order
    never saw. The empty table, an unknown id, an action outside the vocabulary
    and an attachment left out of the table are judged by ``plan_attachments``.
    """
    if not isinstance(work, Mapping):
        raise ValueError(
            f"the work order is a JSON {type(work).__name__}, not an object"
        )
    if "attachmentDecisions" not in work:
        return None
    if "wirePaths" not in work:
        raise ValueError(
            "attachmentDecisions needs wirePaths in a v2 offline order: a "
            "decision names the fate of a wire this move takes off, and without "
            "the declared path there is nothing offline that says which wire "
            "it is"
        )
    decisions = _attachment_decisions_of(
        work["attachmentDecisions"], work, allow_empty=False,
    )
    moved = sorted(key for key, action in decisions.items() if action == "move-to")
    if moved:
        raise ValueError(
            "attachmentDecisions names move-to for " + ", ".join(moved)
            + " — a move-to target re-orients an attachment against the host "
            "page, which an offline order never saw (attachmentTargets stays a "
            "later batch)"
        )
    return decisions


def attachment_input_of(work: Mapping[str, Any]) -> tuple[dict[str, str] | None, str]:
    """The validated ``(attachmentDecisions, afterInput)`` of a work order.

    Absent on both sides is the old document and returns ``(None, "")``. The two
    keys are a pair: stating one without the other, an empty decision table, an
    empty id or an action outside the closed vocabulary refuses by name. This is
    the same judgement the engine makes when it writes the order, repeated so a
    hand-edited file cannot get past it.

    A re-orientation (``toRotation``, 700V3) is the one order whose decision
    table may be **empty**: a rotated part moves its pins, but it need not sit on
    a wire with an attachment, so "no affected attachment" is a real answer. The
    pair is still a pair, and the old empty-table refusal is unchanged for every
    order that does not state a target angle.
    """
    if not isinstance(work, Mapping):
        raise ValueError(
            f"the work order is a JSON {type(work).__name__}, not an object"
        )
    has_decisions = "attachmentDecisions" in work
    has_input = "afterInput" in work
    if not has_decisions and not has_input:
        return None, ""
    if has_decisions != has_input:
        raise ValueError(
            "attachmentDecisions and afterInput must be stated together: a "
            "decision table without its after-input names no before layout, and "
            "an afterInput without decisions has nothing to prove"
        )
    # 700V3: an empty table is legal for a **rotation** order only — a
    # re-orientation with no affected attachment says so in as many words. The
    # old (v1) refusal keeps its wording for every order without `toRotation`,
    # because there an empty table is still a half statement. The shape gates
    # themselves live in `_attachment_decisions_of`, shared with the offline
    # reader so the two cannot drift (711A).
    decisions = _attachment_decisions_of(
        work["attachmentDecisions"], work, allow_empty="toRotation" in work,
    )
    raw_input = work["afterInput"]
    if not isinstance(raw_input, str) or not raw_input.strip():
        raise ValueError(
            "afterInput must be a non-empty path to a boardwise.move-after-input/1 "
            f"document, got {raw_input!r}"
        )
    return decisions, raw_input.strip()


def attachment_targets_of(
    work: Mapping[str, Any],
) -> dict[str, tuple[float, float]] | None:
    """The validated ``attachmentTargets`` of a work order (700AB).

    Absent is the old document and returns ``None``. Present, it is a
    non-empty ``{primitiveId: [x, y]}`` read **beside** the
    ``attachmentDecisions`` + ``afterInput`` pair and a v2 ``toRotation``
    (a moved label belongs to a stated re-orientation this build measured),
    and it must name **exactly** the ids whose decision is ``move-to``:
    a target for a keep/carry decision, a move-to with no target and an
    unknown id are each refused by name. Every point is two finite numbers
    on the 5-unit grid; nothing here searches for a safe place.
    """
    if not isinstance(work, Mapping):
        raise ValueError(
            f"the work order is a JSON {type(work).__name__}, not an object"
        )
    if "attachmentTargets" not in work:
        return None
    raw = work["attachmentTargets"]
    if not isinstance(raw, Mapping) or not raw:
        raise ValueError(
            "attachmentTargets must be a non-empty object "
            "{attachmentPrimitiveId: [x, y]} — a move-to states where the "
            "label lands"
        )
    if "toRotation" not in work:
        raise ValueError(
            "attachmentTargets is only read beside a v2 toRotation: a moved "
            "label belongs to a re-orientation this build measured"
        )
    decisions, _after = attachment_input_of(work)
    if decisions is None:
        raise ValueError(
            "attachmentTargets needs attachmentDecisions and afterInput: a "
            "target without its decision table names nothing to move"
        )
    targets: dict[str, tuple[float, float]] = {}
    for key, point in raw.items():
        if not isinstance(key, str) or not key.strip():
            raise ValueError(
                f"an attachment target is keyed {key!r} — 空 id 无法回读"
            )
        clean = key.strip()
        if clean in targets:
            raise ValueError(
                f"attachmentTargets repeats {clean!r} once whitespace is "
                "stripped — two targets for one label would fight"
            )
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise ValueError(
                f"attachmentTargets[{clean!r}] is {point!r}, not an [x, y] "
                "pair"
            )
        x, y = point
        if (
            isinstance(x, bool) or isinstance(y, bool)
            or not isinstance(x, (int, float))
            or not isinstance(y, (int, float))
            or not math.isfinite(float(x)) or not math.isfinite(float(y))
        ):
            raise ValueError(
                f"attachmentTargets[{clean!r}] is {point!r} — a target is "
                "two finite numbers"
            )
        for axis, value in (("x", float(x)), ("y", float(y))):
            if abs(value / moveblock.GRID
                   - round(value / moveblock.GRID)) > 1e-6:
                raise ValueError(
                    f"attachmentTargets[{clean!r}].{axis} is {value:g}, not "
                    f"a multiple of the {moveblock.GRID:g}-unit grid — "
                    "目标落在网格外就接不上"
                )
        targets[clean] = (float(x), float(y))
    move_to = sorted(
        key for key, action in decisions.items() if action == "move-to"
    )
    if sorted(targets) != move_to:
        raise ValueError(
            "attachmentTargets must name exactly the ids whose decision is "
            f"'move-to' (decisions: {move_to or '(none)'}, targets: "
            f"{sorted(targets)}) — 目标与决策一一对应（one-to-one），多/少都不猜"
        )
    return targets


def _validated_attachment_input(
    attachment_decisions: Any, after_input: Any, *, reorients: bool = False,
    attachment_targets: Any = None,
) -> tuple[dict[str, str], str] | None:
    if attachment_decisions is None and not str(after_input or "").strip():
        return None
    if attachment_decisions is None or not str(after_input or "").strip():
        raise ValueError(
            "attachment_decisions and after_input must be given together: a "
            "decision table without its after-input names no before layout, and "
            "an afterInput without decisions has nothing to prove"
        )
    document: dict[str, Any] = {
        "attachmentDecisions": attachment_decisions,
        "afterInput": after_input,
    }
    if reorients:
        # 700V3: only a rotation order may state the empty table; the marker key
        # is read by `attachment_input_of` and never leaks into the document.
        document["toRotation"] = True
    if attachment_targets is not None:
        # 700AB: the builder must validate the same target table it later writes;
        # omitting it here would reject every legitimate move-to before the order
        # is even produced.
        document["attachmentTargets"] = attachment_targets
    return attachment_input_of(document)


def _rotation_angle(value: Any, where: str = "to_rotation") -> float:
    """One file angle a work order asks for: finite, a whole quarter turn (700V3)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(
            f"{where} must be a finite number of degrees, got {value!r} — a bool is "
            "not an angle and a string is not a pose"
        )
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{where} must be finite, got {value!r}")
    normalised = number % 360.0
    if abs(normalised - round(normalised / 90.0) * 90.0) > 1e-6:
        raise ValueError(
            f"{where} is {number:g}°, which is not a multiple of 90° — a rotation "
            "work order turns a part by a quarter turn only"
        )
    return normalised


def _rotation_refusals(names: Sequence[str], instances: Sequence[Mapping[str, Any]]) -> None:
    """The work order's rotation guards, shared by the writer and the reader.

    A rotation is one part, unmirrored: two parts would be a repose nobody has
    measured, and a mirrored pose has no projection behind it at all.
    """
    if len(names) != 1:
        raise ValueError(
            "a rotation work order names exactly one part, got "
            + (", ".join(names) or "(none)")
            + " — a multi-part repose is not supported"
        )
    for instance in instances:
        if bool(instance.get("isMirror", False)):
            raise ValueError(
                f"{instance.get('designator', '')!r} is mirrored — a rotation work "
                "order re-orients an unmirrored part only; the mirrored projection "
                "has no measured contract"
            )


def rotation_of(work: Mapping[str, Any]) -> float | None:
    """The work order's optional **file-angle** rotation, or ``None`` (700V3).

    Absent is every 570/591/700T order and means "translate" — the returned
    document and the plan built from it are unchanged. A stated ``toRotation`` is
    judged here, before a bridge opens: a finite number of whole 90° steps, one
    part, unmirrored, and the after-input pair (the proof every rotation needs —
    with no attachment affected the decision table is the empty object).
    """
    if not isinstance(work, Mapping):
        raise ValueError(
            f"the work order is a JSON {type(work).__name__}, not an object"
        )
    if "toRotation" not in work:
        return None
    angle = _rotation_angle(work["toRotation"])
    declared = work.get("designators")
    names = (
        [str(item).strip().upper() for item in declared if str(item).strip()]
        if isinstance(declared, list) else []
    )
    instances = work.get("instances")
    _rotation_refusals(
        names,
        [row for row in instances or [] if isinstance(row, Mapping)],
    )
    decisions, _after_input = attachment_input_of(work)
    if decisions is None:
        raise ValueError(
            "a rotation work order states its afterInput: the after proof is the "
            "only statement that a rotation landed, and a rotation without one "
            "would be applied unchecked"
        )
    return angle


#: 700Z: the optional agent-decided wire paths of a v2 work order. Two points
#: closer than this on both axes are the same point — the same reading
#: `patchpin.same_point` uses for every other endpoint comparison.
WIRE_PATHS_TOLERANCE = 1e-6


def _wire_path_point(value: Any, where: str) -> tuple[float, float]:
    """One ``[x, y]`` of a declared path: finite numbers, a bool is not one."""
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"{where} must be an [x, y] pair, got {value!r}")
    numbers: list[float] = []
    for axis, number in zip(("x", "y"), value):
        if isinstance(number, bool) or not isinstance(number, (int, float)):
            raise ValueError(
                f"{where}.{axis} must be a finite number, got {number!r} — a bool "
                "is not a coordinate"
            )
        written = float(number)
        if not math.isfinite(written):
            raise ValueError(f"{where}.{axis} must be finite, got {number!r}")
        numbers.append(written)
    return (numbers[0], numbers[1])


def _same_xy(left: tuple[float, float], right: tuple[float, float]) -> bool:
    return (
        abs(left[0] - right[0]) <= WIRE_PATHS_TOLERANCE
        and abs(left[1] - right[1]) <= WIRE_PATHS_TOLERANCE
    )


def wire_paths_of(
    work: Mapping[str, Any],
) -> dict[str, tuple[tuple[float, float], ...]] | None:
    """The optional ``wirePaths`` of a work order, or ``None`` (700Z / 700AL).

    Absent is every 570/591/700T/700V order and returns ``None``: the old
    document is read exactly as before. A stated ``wirePaths`` is the agent's
    own orthogonal path for boundary wires this move takes off, and it is
    judged here, before any bridge opens:

    * it is only read beside the ``attachmentDecisions`` + ``afterInput`` pair —
      an order without that after-proof has nothing to prove the path against.
      700AL accepts it for a v1 translation too: the path then starts on the
      **moved** pin (or on 700AF's same-net trunk vertex), and the planner that
      can read the page judges which of those two it is;
    * a **v2 offline** order (711A) is the one exception to that pair: its
      after-input is built by :func:`plan_layout_move` from the layout itself,
      so it states neither key by construction and must never spell one. The
      shape gates below are unchanged, and the anchors are judged by the same
      ``plan_wires`` against the projected page;
    * the key is a wire primitive id, the value a point list of at least two
      ``[x, y]`` pairs: finite numbers (a bool is not one), adjacent points
      horizontal or vertical, no point repeated;
    * two statements for one wire (a ``wireRoutes`` strategy and a
      ``wirePaths`` point list) are refused rather than ordered by precedence.

    Shape only: whether the id is a boundary wire of this move, and whether its
    ends keep the rotated-pin / far-or-keep anchors or use 700AF's two narrow
    junction exceptions (a same-net sibling interior vertex, or an unaffected
    same-net existing endpoint), is judged by the planner that can read the page.
    """
    if not isinstance(work, Mapping):
        raise ValueError(
            f"the work order is a JSON {type(work).__name__}, not an object"
        )
    if "wirePaths" not in work:
        return None
    offline = work.get("schema") == LAYOUT_SCHEMA
    if offline:
        # The offline order's after-input is generated, never handed in: a v2
        # document that spells one is stating a proof it does not own. The
        # decision table, by contrast, **is** the agent's to state (711A).
        if "afterInput" in work:
            raise ValueError(
                "a v2 offline work order states afterInput — its after-input is "
                "built by the planner from the layout, so one handed in is not "
                "this order's proof"
            )
    elif "attachmentDecisions" not in work or "afterInput" not in work:
        raise ValueError(
            "wirePaths is only read beside attachmentDecisions and afterInput: "
            "a declared path without the after-proof pair is a claim nothing "
            "recomputes"
        )
    # 700AL: a v1 translation states no ``toRotation`` and is read here all the
    # same. Which pin the path must start from is decided by `plan_wires`
    # (`moved(pin_point)` for a translation, the rotated tip for a v2), so this
    # reader keeps only the shape gate it can judge without the page.
    raw = work["wirePaths"]
    if not isinstance(raw, Mapping) or not raw:
        raise ValueError(
            "wirePaths must be a non-empty object {wirePrimitiveId: [[x, y], ...]}"
        )
    routes = work.get("wireRoutes")
    declared_routes = routes if isinstance(routes, Mapping) else {}
    paths: dict[str, tuple[tuple[float, float], ...]] = {}
    for key, entry in raw.items():
        if not isinstance(key, str) or not key.strip():
            raise ValueError(
                f"wirePaths is keyed {key!r} — an empty id cannot be matched to "
                "a planned wire"
            )
        wire_id = key.strip()
        if wire_id in declared_routes:
            raise ValueError(
                f"wirePaths[{wire_id}] and wireRoutes[{wire_id}] both state a route "
                "for the same wire — one of them must go, the plan does not choose "
                "between two statements"
            )
        if wire_id in paths:
            raise ValueError(
                f"wirePaths repeats {wire_id!r} once surrounding whitespace is "
                "stripped"
            )
        if not isinstance(entry, (list, tuple)):
            raise ValueError(
                f"wirePaths[{wire_id}] must be a list of [x, y] points, got "
                f"{type(entry).__name__}"
            )
        if len(entry) < 2:
            raise ValueError(
                f"wirePaths[{wire_id}] states {len(entry)} point(s); a path needs at "
                "least 2 — a wire is a run, not a dot"
            )
        points = tuple(
            _wire_path_point(point, f"wirePaths[{wire_id}][{index}]")
            for index, point in enumerate(entry)
        )
        for index in range(1, len(points)):
            start, end = points[index - 1], points[index]
            if _same_xy(start, end):
                raise ValueError(
                    f"wirePaths[{wire_id}] repeats the point "
                    f"({start[0]:g}, {start[1]:g}) — a zero-length run is not a segment"
                )
            if (start[0] == end[0]) == (start[1] == end[1]):
                raise ValueError(
                    f"wirePaths[{wire_id}] segment {index} "
                    f"({start[0]:g},{start[1]:g}) → ({end[0]:g},{end[1]:g}) is "
                    "diagonal; only horizontal or vertical runs reach the host"
                )
        for index, point in enumerate(points):
            if any(_same_xy(point, other) for other in points[:index]):
                raise ValueError(
                    f"wirePaths[{wire_id}] visits ({point[0]:g}, {point[1]:g}) twice — "
                    "a path that crosses its own point is not a simple run"
                )
        paths[wire_id] = points
    return paths


def propose_agent_adjusted_move(
    evidence: dict[str, Any],
    designators: list[str] | tuple[str, ...],
    dx: float,
    dy: float,
    reason: str,
    *,
    strategy: str = STRATEGY_DIRECT,
    presentation: PresentationSpec | Mapping[str, Any] | None = None,
    attachment_decisions: Mapping[str, str] | None = None,
    after_input: str = "",
    to_rotation: float | None = None,
    attachment_targets: Mapping[str, tuple[float, float]] | None = None,
) -> dict[str, Any]:
    """Validate semantic move input and return an ``agent-adjusted`` work order.

    Unknown/duplicate designators, off-grid deltas, a no-op and an empty reason
    are refused. Nothing here claims the target is free or the netlist is equal;
    those judgements belong only to the existing live move-block path.

    ``strategy`` selects the work order's alternative. It defaults to the direct
    move that the order has always named, and the returned document is then
    unchanged field for field. ``recompile-with-locks`` *adds* one segment
    (``recompileWithLocks``) for the case where the direct move is refused for an
    attachment: the same designators, as page locks for the existing
    PresentationSpec compiler. It never replaces ``nextCommand``, is marked
    ``automatic: False`` and proves neither live guard.

    ``presentation`` is only read by that alternative, and only there is it
    required: a page lock moves the named part's whole module, so the group's
    members and a keepable pose must be proven before a lock is written. A
    direct move never consults it and its document is unchanged.

    ``attachment_decisions`` and ``after_input`` are an optional pair (700T1):
    the first names each attachment's fate in the closed ``keep`` /
    ``move-with-group`` vocabulary, the second is the path of the
    ``boardwise.move-after-input/1`` document the after proof will be built
    from. Omitting both leaves the returned document field-for-field the one
    570/591 froze; stating only one, an empty table, an empty id or an unknown
    action is refused here, before a bridge is ever opened.
    """
    if evidence.get("schema") != EVIDENCE_SCHEMA:
        raise ValueError(
            f"evidence.schema is {evidence.get('schema')!r}; expected {EVIDENCE_SCHEMA!r}"
        )
    chosen = str(strategy or STRATEGY_DIRECT).strip()
    if chosen not in STRATEGIES:
        raise ValueError(
            f"strategy is {strategy!r}; expected one of {', '.join(STRATEGIES)}"
        )
    names = [str(name).strip().upper() for name in designators if str(name).strip()]
    if not names:
        raise ValueError("designators must name at least one part")
    if len(set(names)) != len(names):
        raise ValueError("designators contains a duplicate part")
    # 700V3: a rotation is a **file angle** and is judged before anything else
    # that a translation order is judged by, because it is the one statement
    # that makes an otherwise empty move (`(0, 0)`) a real change.
    rotation: float | None = None
    if to_rotation is not None:
        rotation = _rotation_angle(to_rotation)
        if len(names) != 1:
            raise ValueError(
                "a rotation work order names exactly one part, got "
                + ", ".join(names)
                + " — a multi-part repose is not supported"
            )
    if not moveblock.on_grid(dx) or not moveblock.on_grid(dy):
        raise ValueError(
            f"the delta ({dx:g}, {dy:g}) is not a multiple of the "
            f"{moveblock.GRID:g}-unit grid"
        )
    if float(dx) == 0.0 and float(dy) == 0.0 and rotation is None:
        raise ValueError("a move needs a non-zero delta")
    semantic_reason = str(reason).strip()
    if not semantic_reason:
        raise ValueError("an agent-adjusted move needs a semantic reason")
    attachment_pair = _validated_attachment_input(
        attachment_decisions, after_input, reorients=rotation is not None,
        attachment_targets=attachment_targets,
    )
    if rotation is not None and attachment_pair is None:
        raise ValueError(
            "a rotation work order states its afterInput: a rotation with no "
            "attachment affected still owes the after proof, and an order that "
            "names no before layout has nothing to prove"
        )

    instances: dict[str, list[dict[str, Any]]] = {}
    for group in evidence.get("pageGroups", []):
        for instance in group.get("instances", []):
            if instance.get("designator"):
                name = str(instance["designator"]).upper()
                instances.setdefault(name, []).append(instance)
    ambiguous = sorted(name for name in names if len(instances.get(name, [])) > 1)
    if ambiguous:
        raise ValueError(
            "ambiguous designator(s) in the V4 evidence: " + ", ".join(ambiguous)
        )
    missing = [name for name in names if name not in instances]
    if missing:
        raise ValueError(
            "designator(s) absent from the V4 evidence: " + ", ".join(missing)
        )

    selected = []
    sources = []
    for name in names:
        instance = instances[name][0]
        sources.append(instance)
        selected.append({
            "partId": instance.get("partId", ""),
            "designator": name,
            "symbolUuid": instance.get("symbolUuid", ""),
            "symbolTitle": instance.get("symbolTitle", ""),
            "pageUuid": instance.get("pageUuid", ""),
            "page": instance.get("page", ""),
            "rotation": instance.get("rotation", 0),
            "isMirror": bool(instance.get("isMirror", False)),
        })
    if rotation is not None:
        # The order's own declaration must still name one unmirrored part; the
        # live page is re-read in the plan, this only keeps a bad document from
        # ever being written.
        _rotation_refusals(names, sources)
    next_command = [
        "boardwise", "edit", "plan", "--move",
        "--designators", ",".join(names),
        "--dx", _number(dx), "--dy", _number(dy),
    ]
    work: dict[str, Any] = {
        "schema": SCHEMA,
        "mode": "agent-adjusted",
        "status": "proposed",
        "source": evidence.get("source", ""),
        "evidenceSchema": EVIDENCE_SCHEMA,
        "designators": names,
        "delta": {"dx": float(dx), "dy": float(dy)},
        "semanticReason": semantic_reason,
        "instances": selected,
        "targetFreeProven": False,
        "netlistIdentityProven": False,
        "openQuestions": copy.deepcopy(evidence.get("openQuestions") or []),
        "guards": [
            "The live move-block planner must still prove the target is free.",
            "Attached wires are deleted and redrawn orthogonally; the host does not drag them.",
            "The live per-pin net partition must be identical after the move.",
            "Stale plans, changed findings and unreadable postconditions refuse the write.",
        ],
        "nextCommand": next_command,
    }
    if attachment_pair is not None:
        work["attachmentDecisions"] = attachment_pair[0]
        work["afterInput"] = attachment_pair[1]
    if rotation is not None:
        # 700V3: only a rotation order carries the key, and it is a **file**
        # angle — the host's raw angle is never stored here (the plan converts
        # through `editor_pose` at exactly one boundary).
        work["toRotation"] = rotation
    if attachment_targets is not None:
        # 700AB: the targets are read back through the same reader the plan
        # path uses, so an order this builder writes is one the plan accepts.
        if attachment_pair is None or rotation is None:
            raise ValueError(
                "attachmentTargets needs attachmentDecisions, afterInput and "
                "a toRotation — a moved label belongs to a stated "
                "re-orientation"
            )
        document = {
            "attachmentDecisions": attachment_pair[0],
            "afterInput": attachment_pair[1],
            "toRotation": rotation,
            "attachmentTargets": {
                str(key): [float(value[0]), float(value[1])]
                for key, value in attachment_targets.items()
            },
        }
        validated = attachment_targets_of(document) or {}
        work["attachmentTargets"] = {
            key: [value[0], value[1]] for key, value in validated.items()
        }
    if chosen == STRATEGY_RECOMPILE_WITH_LOCKS:
        work["recompileWithLocks"] = _recompile_with_locks(
            selected, sources, names, dx, dy, presentation,
        )
    return work


# --------------------------------------------------------------- offline layout
#
# `draw move-propose` used to accept only V4 page evidence, and `edit plan
# --move` only had a live branch, so "the agent's own compiled drawing" had no
# honest way into the agent-adjusted chain. The three functions below are that
# way, and they are **not** a second planner:
#
# * `load_layout_move_input` reads the four inputs and hashes their **bytes**
#   (plus the canonical page-box text), so a work order binds the files it was
#   written from instead of whatever an argument list happened to say;
# * `propose_layout_move` writes the v2 work order — a semantic statement, with
#   both live guards false and every host identity `null`;
# * `plan_layout_move` projects the layout into the geometry the **existing**
#   move planner reads, and then calls the existing `plan_wires` /
#   `check_target_free` / `plan_islands` / `wire_op_from` / `layout_after_move` /
#   `review_move_after` / `build_after_proof`. Every wire row and every after
#   coordinate is produced by those functions; nothing here decides a point.
#
# The first version is a **v1 translation of plain parts**: a re-orientation, a
# CBB instance and a stated board are all refused by name rather than
# half-honoured. 711A adds the two statements that need no host identity to
# judge: an optional ``wirePaths`` (700Z/700AL's declared run, forwarded point
# for point to the existing ``plan_wires``) and an optional
# ``attachmentDecisions`` table (keep / move-with-group, re-derived row by row
# by the existing ``plan_attachments``). The after-input is still generated by
# the planner, never handed in.

#: The five inputs a v2 work order binds, in the order it writes them.
OFFLINE_HASH_KEYS: tuple[str, ...] = (
    "layout", "circuit", "presentation", "profiles", "pageBox",
)

#: What an offline work order — and the plan built from it — does **not** prove.
OFFLINE_COVERAGE_MISSING: tuple[str, ...] = (
    "host-page-identity", "target-free", "netlist-identity",
)

_LAYOUT_WORK_REQUIRED: frozenset[str] = frozenset({
    "schema", "mode", "status", "source", "evidenceSchema", "sourceKind",
    "inputHashes", "identity", "coverage", "designators", "delta",
    "semanticReason", "instances", "targetFreeProven", "netlistIdentityProven",
    "openQuestions", "guards", "nextCommand",
})

#: Keys a v2 order may **not** carry in this first version, each refused with
#: the reason it is a later batch rather than silently dropped.
_LAYOUT_WORK_FORBIDDEN: dict[str, str] = {
    "afterInput": "the after-input is built by the planner from the layout, not handed in",
    "attachmentTargets": "a moved attachment target is a re-orientation statement, so it is a later batch",
    "toRotation": "a re-orientation (v2) is a later batch",
    "wireRoutes": "a declared wire route needs host attachment ids, so it is a later batch",
    "recompileWithLocks": "page locks belong to the live compiler branch, so they are a later batch",
}

#: Optional keys a v2 order may state without changing the required shape
#: (711A). ``wirePaths`` is the agent's own orthogonal run for a boundary wire
#: this move takes off — 700Z/700AL's statement, read by :func:`wire_paths_of`
#: and forwarded to the existing ``moveblock.plan_wires``; the plan never takes
#: a point from it except by that function's judgement of the projected page.
#: ``attachmentDecisions`` is the agent's keep / move-with-group fate for the
#: attachments on those wires, re-derived by the existing ``plan_attachments``.
_LAYOUT_WORK_OPTIONAL: frozenset[str] = frozenset({
    "wirePaths", "attachmentDecisions", "directLabelDecisions",
    "keepJunctions",
})

#: A work order that names a board is refused: offline v1 has no `--board` and
#: cannot tell a multi-board target from a single-board one.
_LAYOUT_WORK_BOARD_KEYS: tuple[str, ...] = ("boards", "boardUuid", "board")

_IDENTITY_KEYS: tuple[str, ...] = (
    "projectUuid", "boardUuid", "pageUuid", "hostVersion", "connectorVersion",
)

#: CircuitSpec `params` that would make a part a CBB/template instance. A
#: LayoutPlan states no CBB marker at all, so this is the only offline-visible
#: statement that a part is not a plain symbol — a refusal guard, not a claim
#: that every CBB can be detected.
_CBB_PARAM_KEYS: frozenset[str] = frozenset({
    "cbb", "block", "blocksymbol", "blockid", "template",
})


def _offline_refusal(message: str) -> ValueError:
    return ValueError(f"offline layout move: {message}")


@dataclass(frozen=True)
class LayoutMoveInput:
    """The four parsed inputs, their five byte hashes, and the page box.

    ``hashes`` is what the v2 work order binds and what
    :func:`validate_layout_work_order` re-checks. A caller that builds this
    through :func:`load_layout_move_input` cannot hand-fill a hash: each one is
    the sha256 of the file's own bytes (``pageBox`` is the sha256 of its
    canonical ``X0,Y0,X1,Y1`` UTF-8 text, not of a file path).
    """

    layout: LayoutPlan
    circuit: CircuitSpec
    presentation: PresentationSpec
    profiles: tuple[SymbolProfile, ...]
    page_box: tuple[float, float, float, float]
    hashes: dict[str, str]
    layout_path: str


def _canonical_number(value: Any, where: str) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _offline_refusal(f"{where} is {value!r}; a page box is four numbers")
    number = float(value)
    if not math.isfinite(number):
        raise _offline_refusal(f"{where} is {value!r}; a page box coordinate is finite")
    if number == 0.0:
        number = 0.0          # fold -0.0, so the digest has one spelling
    return f"{number:g}"


def page_box_text(page_box: Any) -> str:
    """The canonical text a page box hashes as: ``X0,Y0,X1,Y1``.

    A page box is not a file, so hashing "the path" would be a digest of
    nothing. This is the one spelling: the four numbers in ``:g`` form, comma
    separated, no spaces, ``-0`` folded to ``0``. Two boxes that are the same
    rectangle hash the same.
    """
    if not isinstance(page_box, (list, tuple)) or len(page_box) != 4:
        raise _offline_refusal(
            f"pageBox is {page_box!r}, not a four-number page box"
        )
    numbers = tuple(
        _canonical_number(value, f"pageBox[{index}]")
        for index, value in enumerate(page_box)
    )
    floats = tuple(float(value) for value in page_box)
    if floats[2] <= floats[0] or floats[3] <= floats[1]:
        raise _offline_refusal(
            f"pageBox {numbers!r} is not a positive box (X1 must exceed X0 and "
            "Y1 must exceed Y0)"
        )
    return ",".join(numbers)


def page_box_sha256(page_box: Any) -> str:
    """sha256 of the canonical page-box text's UTF-8 bytes."""
    return hashlib.sha256(page_box_text(page_box).encode("utf-8")).hexdigest()


def _input_sha256(path: str | Path, what: str) -> str:
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        raise _offline_refusal(f"the {what} input {path} cannot be read ({exc})") from exc
    return hashlib.sha256(raw).hexdigest()


def load_layout_move_input(
    *,
    layout: str | Path,
    circuit: str | Path,
    presentation: str | Path,
    profiles: str | Path,
    page_box: Any,
) -> LayoutMoveInput:
    """Read the four files, hash their bytes, and parse them with their owners.

    Nothing is re-derived: the LayoutPlan, CircuitSpec, PresentationSpec and the
    profile book go through the readers that already own those formats, so an
    offline move input is the same document the drawing chain wrote. A missing
    profile for any placed part is refused here, before any planning.
    """
    hashes = {
        "layout": _input_sha256(layout, "layout"),
        "circuit": _input_sha256(circuit, "circuit"),
        "presentation": _input_sha256(presentation, "presentation"),
        "profiles": _input_sha256(profiles, "profiles"),
        "pageBox": page_box_sha256(page_box),
    }
    try:
        plan = LayoutPlan.load(layout)
    except (ValueError, TypeError) as exc:
        raise _offline_refusal(f"the layout {layout} cannot be read: {exc}") from exc
    try:
        circuit_spec = CircuitSpec.load(circuit)
    except (ValueError, TypeError) as exc:
        raise _offline_refusal(f"the circuit {circuit} cannot be read: {exc}") from exc
    try:
        presentation_spec = PresentationSpec.load(presentation)
    except (ValueError, TypeError) as exc:
        raise _offline_refusal(
            f"the presentation {presentation} cannot be read: {exc}"
        ) from exc
    try:
        book = load_profile_library(profiles)
    except (ValueError, TypeError, OSError) as exc:
        raise _offline_refusal(f"the profile book {profiles} cannot be read: {exc}") from exc
    book = layoutgeometry.require_profiles(plan, book)
    box = layoutgeometry_page_box(page_box)
    return LayoutMoveInput(
        layout=plan,
        circuit=circuit_spec,
        presentation=presentation_spec,
        profiles=tuple(book[ref] for ref in sorted(book)),
        page_box=box,
        hashes=hashes,
        layout_path=str(layout),
    )


def layoutgeometry_page_box(page_box: Any) -> tuple[float, float, float, float]:
    """The page box as four floats, refusing a shape the after-input cannot hold."""
    page_box_text(page_box)          # shape/positivity refusal, by name
    return tuple(float(value) for value in page_box)  # type: ignore[return-value]


def _refuse_cbb(circuit: CircuitSpec) -> None:
    """Refuse a part whose CircuitSpec states a CBB/template parameter.

    A LayoutPlan has no CBB marker and no host container is read offline, so
    this is the one statement in the four inputs that says "this is a block".
    The check is a guard: it refuses what it can see and never claims a block it
    cannot.
    """
    for part in circuit.parts:
        for key in part.params:
            if str(key).strip().lower() in _CBB_PARAM_KEYS:
                raise _offline_refusal(
                    f"part {part.id!r} states CBB parameter {key!r} — a CBB "
                    "instance's parts and ports exist only on the host page, and "
                    "this first version translates plain parts; refusing rather "
                    "than moving a block the layout cannot describe"
                )


def _layout_part(plan: LayoutPlan, designator: str) -> Any:
    hits = [
        part for part in plan.parts
        if layoutgeometry.designator_of(part).upper() == designator.upper()
    ]
    if len(hits) != 1:
        raise _offline_refusal(
            f"designator {designator!r} resolves to {len(hits)} layout parts — a "
            "move has to name one part it can tell apart"
        )
    return hits[0]


def propose_layout_move(
    inputs: LayoutMoveInput,
    designators: Sequence[str],
    dx: float,
    dy: float,
    reason: str,
    *,
    direct_label_decisions: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """The v2 work order for one offline translation.

    The semantic checks are the v1 ones (a real designator, an on-grid delta, a
    non-zero move, a non-empty reason); the document adds the offline
    disclosure instead of the V4 one: ``evidenceSchema`` is the input's real
    kind, ``sourceKind`` says it is not host evidence, ``identity`` is five
    nulls and ``coverage.complete`` is false with the three gaps named. Both
    live guards stay false — the after proof is what may later prove them.
    """
    if not isinstance(inputs, LayoutMoveInput):
        raise _offline_refusal(f"inputs must be a LayoutMoveInput, got {type(inputs).__name__}")
    _refuse_cbb(inputs.circuit)
    names = [str(name).strip().upper() for name in designators if str(name).strip()]
    if not names:
        raise ValueError("designators must name at least one part")
    if len(set(names)) != len(names):
        raise ValueError("designators contains a duplicate part")
    if not moveblock.on_grid(dx) or not moveblock.on_grid(dy):
        raise ValueError(
            f"the delta ({dx:g}, {dy:g}) is not a multiple of the "
            f"{moveblock.GRID:g}-unit grid"
        )
    if float(dx) == 0.0 and float(dy) == 0.0:
        raise ValueError("a move needs a non-zero delta")
    semantic_reason = str(reason).strip()
    if not semantic_reason:
        raise ValueError("an agent-adjusted move needs a semantic reason")
    # The projection is also the ambiguity check: two parts answering to one
    # designator cannot be moved as a group.
    layoutgeometry.geometry(inputs.layout)
    selected = []
    for name in names:
        part = _layout_part(inputs.layout, name)
        selected.append({
            "partId": part.part_id,
            "designator": layoutgeometry.designator_of(part),
            "symbolUuid": part.symbol_ref,
            "symbolHash": part.symbol_hash,
            "pageUuid": "",
            "page": "",
            "rotation": float(part.rotation),
            "isMirror": bool(part.mirror),
        })
    order: dict[str, Any] = {
        "schema": LAYOUT_SCHEMA,
        "mode": "agent-adjusted",
        "status": "proposed",
        "source": inputs.layout_path,
        "evidenceSchema": OFFLINE_EVIDENCE_SCHEMA,
        "sourceKind": OFFLINE_SOURCE_MODE,
        "inputHashes": dict(inputs.hashes),
        "identity": {key: None for key in _IDENTITY_KEYS},
        "coverage": {
            "complete": False,
            "missing": list(OFFLINE_COVERAGE_MISSING),
        },
        "designators": names,
        "delta": {"dx": float(dx), "dy": float(dy)},
        "semanticReason": semantic_reason,
        "instances": selected,
        "targetFreeProven": False,
        "netlistIdentityProven": False,
        "openQuestions": [
            "the layout states no host page identity, so target occupancy and "
            "netlist identity are proven only by the after proof",
            "the layout states no measured body boxes, so the target-free reading "
            "covers origins and wire vertices and no box",
            "`boardwise edit plan --move --layout <layout> --work-order <this order>` "
            "is the reader: it re-checks these five hashes before planning and writes "
            "the plan plus its after proof; `edit apply` refuses that plan by name, "
            "because every primitiveId in it is a layout index, not a host canvas id",
        ],
        "guards": [
            "The existing move-block planner must still prove the target is free.",
            "Attached wires are deleted and redrawn orthogonally; the host does not drag them.",
            "The live per-pin net partition must be identical after the move.",
            "Stale plans, changed findings and unreadable postconditions refuse the write.",
            "Every primitiveId in the plan is a layout index, not a host canvas id.",
        ],
        "nextCommand": [],
    }
    if direct_label_decisions is not None:
        try:
            direct = directlabels.parse_decisions(direct_label_decisions)
        except directlabels.DirectLabelRefused as exc:
            raise _offline_refusal(str(exc)) from exc
        order["directLabelDecisions"] = {
            f"layout:label:{index}": direct[index] for index in sorted(direct)
        }
    return order


def validate_layout_work_order(
    work: Any, inputs: LayoutMoveInput,
) -> tuple[list[str], float, float]:
    """Re-check one v2 work order against the inputs it binds, or refuse by name.

    This is the one reader of a saved work order: it refuses a foreign schema, a
    V4 evidence claim, a host identity (even ``null`` spelled as a string), a
    hash that does not match the input bytes, a delta that is off-grid, and any
    capability this version does not have. Nothing is corrected: a stale order
    is refused, not re-stamped.
    """
    if not isinstance(work, Mapping):
        raise _offline_refusal(
            f"the work order is a JSON {type(work).__name__}, not an object"
        )
    boards = sorted(key for key in work if key in _LAYOUT_WORK_BOARD_KEYS)
    if boards:
        raise _offline_refusal(
            "the work order names board scope (" + ", ".join(boards)
            + ") — offline v1 has no --board and cannot tell a multi-board target "
            "from a single-board one, so it refuses rather than guessing which "
            "board a layout belongs to"
        )
    unknown = sorted(
        set(work) - _LAYOUT_WORK_REQUIRED - set(_LAYOUT_WORK_FORBIDDEN)
        - _LAYOUT_WORK_OPTIONAL
    )
    if unknown:
        raise _offline_refusal(
            "the work order has unknown key(s) " + ", ".join(unknown)
            + " — the v2 document is closed"
        )
    missing = sorted(_LAYOUT_WORK_REQUIRED - set(work))
    if missing:
        raise _offline_refusal("the work order is missing key(s) " + ", ".join(missing))
    present = sorted(set(work) & set(_LAYOUT_WORK_FORBIDDEN))
    if present:
        raise _offline_refusal(
            "this first version translates plain parts only; the work order "
            "states " + ", ".join(present) + " — "
            + "; ".join(_LAYOUT_WORK_FORBIDDEN[key] for key in present)
        )
    if work["schema"] != LAYOUT_SCHEMA:
        raise _offline_refusal(
            f"work-order schema is {work['schema']!r}; expected {LAYOUT_SCHEMA!r} "
            "— the offline order is a versioned document, and a v1 order names "
            "V4 evidence this reader did not see"
        )
    # 711A: a declared wire path is judged with the rest of the order, before
    # the layout is projected — by the same reader the live lane uses, whose
    # pair requirement is the live order's (a v2 order's after-input is built
    # by `plan_layout_move`, so it carries none). Shape only: the anchors are
    # judged by `plan_wires` against the projected page.
    wire_paths_of(work)
    # ... and an explicit fixed-T selection is only read beside those declared
    # paths: the selection names a junction, the paths name the redrawn run it
    # must be re-derived on. Shape only here; the geometry is judged by
    # `fixedjunctions.derive` against the projected page.
    if "keepJunctions" in work:
        if "wirePaths" not in work:
            raise _offline_refusal(
                "keepJunctions needs wirePaths — a fixed T is only an explicit "
                "selection beside a declared redraw, never a standalone claim"
            )
        try:
            fixedjunctions.parse_decisions(work["keepJunctions"])
        except fixedjunctions.FixedJunctionRefused as exc:
            raise _offline_refusal(str(exc)) from exc
    # ... and so is the attachment decision table: the agent's fate, with the
    # same closed vocabulary the live order reads; whether a row can be honoured
    # is judged by `plan_attachments` against the projected page.
    offline_attachment_decisions_of(work)
    if "directLabelDecisions" in work:
        try:
            directlabels.parse_decisions(work["directLabelDecisions"])
        except directlabels.DirectLabelRefused as exc:
            raise _offline_refusal(str(exc)) from exc
    if work["evidenceSchema"] != OFFLINE_EVIDENCE_SCHEMA:
        raise _offline_refusal(
            f"evidenceSchema is {work['evidenceSchema']!r}; expected "
            f"{OFFLINE_EVIDENCE_SCHEMA!r} — the real kind of the input, never the "
            "V4 page-evidence schema"
        )
    if work["sourceKind"] != OFFLINE_SOURCE_MODE:
        raise _offline_refusal(
            f"sourceKind is {work['sourceKind']!r}; expected "
            f"{OFFLINE_SOURCE_MODE!r} — this order was not built from host evidence"
        )
    if work["mode"] != "agent-adjusted":
        raise _offline_refusal(f"mode is {work['mode']!r}; expected 'agent-adjusted'")
    if work["status"] != "proposed":
        raise _offline_refusal(f"status is {work['status']!r}; expected 'proposed'")

    identity = work["identity"]
    if not isinstance(identity, Mapping) or set(identity) != set(_IDENTITY_KEYS):
        raise _offline_refusal(
            "identity must be an object with exactly " + ", ".join(_IDENTITY_KEYS)
        )
    for key in _IDENTITY_KEYS:
        if identity[key] is not None:
            raise _offline_refusal(
                f"identity.{key} is {identity[key]!r}; an offline layout states no "
                "host identity, and a guessed page or board is a lie the apply step "
                "would act on"
            )

    coverage = work["coverage"]
    if not isinstance(coverage, Mapping) or set(coverage) != {"complete", "missing"}:
        raise _offline_refusal("coverage must be an object with complete and missing")
    if coverage["complete"] is not False:
        raise _offline_refusal(
            f"coverage.complete is {coverage['complete']!r}; an offline plan never "
            "saw the host page, so it is false — and a false coverage is not a "
            "licence to guess the gaps"
        )
    stated_missing = coverage["missing"]
    if not isinstance(stated_missing, list) or not all(
        isinstance(item, str) for item in stated_missing
    ):
        raise _offline_refusal("coverage.missing must be a list of strings")
    absent = [item for item in OFFLINE_COVERAGE_MISSING if item not in stated_missing]
    if absent:
        raise _offline_refusal(
            "coverage.missing does not disclose " + ", ".join(absent)
            + " — an offline order that hides a gap is claiming it"
        )

    stated_hashes = work["inputHashes"]
    if not isinstance(stated_hashes, Mapping):
        raise _offline_refusal("inputHashes must be an object of five sha256 digests")
    unknown_hashes = sorted(set(stated_hashes) - set(OFFLINE_HASH_KEYS))
    missing_hashes = sorted(set(OFFLINE_HASH_KEYS) - set(stated_hashes))
    if unknown_hashes or missing_hashes:
        raise _offline_refusal(
            "inputHashes must name exactly " + ", ".join(OFFLINE_HASH_KEYS)
            + "; unknown: " + (", ".join(unknown_hashes) or "none")
            + "; missing: " + (", ".join(missing_hashes) or "none")
        )
    for key in OFFLINE_HASH_KEYS:
        if str(stated_hashes[key]) != inputs.hashes[key]:
            raise _offline_refusal(
                f"inputHashes.{key} is {stated_hashes[key]!r} but the {key} input "
                f"hashes to {inputs.hashes[key]!r} — the work order was written "
                "for another file, and a plan built now would not be about it"
            )

    raw_source = str(work["source"] or "").strip()
    if raw_source and Path(raw_source).resolve() != Path(inputs.layout_path).resolve():
        raise _offline_refusal(
            f"the work order names layout {raw_source!r} but the input is "
            f"{inputs.layout_path!r} — a stale order is refused, not re-bound"
        )

    raw_names = work["designators"]
    if not isinstance(raw_names, list) or not raw_names:
        raise _offline_refusal("designators must be a non-empty list")
    names = [str(name).strip().upper() for name in raw_names if str(name).strip()]
    if len(names) != len(raw_names) or not names:
        raise _offline_refusal("designators must be non-empty names")
    if len(set(names)) != len(names):
        raise _offline_refusal("designators contains a duplicate part")
    for name in names:
        _layout_part(inputs.layout, name)

    delta = work["delta"]
    if not isinstance(delta, Mapping) or set(delta) != {"dx", "dy"}:
        raise _offline_refusal("delta must be an object with dx and dy")
    numbers = {}
    for key in ("dx", "dy"):
        value = delta[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise _offline_refusal(f"delta.{key} is {value!r}; a delta is a number")
        numbers[key] = float(value)
        if not moveblock.on_grid(numbers[key]):
            raise _offline_refusal(
                f"delta.{key} is {numbers[key]:g}, off the "
                f"{moveblock.GRID:g}-unit grid"
            )
    if numbers["dx"] == 0.0 and numbers["dy"] == 0.0:
        raise _offline_refusal("a move needs a non-zero delta")
    if not str(work["semanticReason"] or "").strip():
        raise _offline_refusal("an agent-adjusted move needs a semantic reason")
    if work["targetFreeProven"] is not False or work["netlistIdentityProven"] is not False:
        raise _offline_refusal(
            "targetFreeProven and netlistIdentityProven must both be false — a "
            "proposal proves neither guard, and the after proof is the only reader "
            "that may later prove a shape"
        )
    return names, numbers["dx"], numbers["dy"]


@dataclass(frozen=True)
class OfflineLayoutMove:
    """One offline plan, its after layout and the recomputable proof.

    ``after_proof`` is only returned after :func:`verify_after_proof` rebuilt it
    from its own input and its review said ``ok``; a not-ok review is a refusal
    here, never an object a caller could mistake for success.
    """

    plan: ChangePlan
    after: LayoutPlan
    after_input: dict[str, Any]
    after_proof: dict[str, Any]
    wire_moves: tuple[Any, ...]


def _offline_after_input(
    inputs: LayoutMoveInput,
    designators: Sequence[str],
    pins: Mapping[str, Mapping[str, tuple[float, float]]],
    wire_indices: Mapping[str, int],
    *,
    label_indices: Mapping[str, int] | None = None,
    flag_indices: Mapping[str, int] | None = None,
    direct_labels: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """The ``boardwise.move-after-input/1`` document the proof is built from.

    Every field is a fact of the same four inputs: the before layout, the two
    specs, the profile book, the pin tips the offsets produced, and the page box
    the caller stated, plus the two attachment tables the order's decisions
    produced (711A) — empty for every order that states none.
    """
    tips = {
        name: {
            str(number): [float(point[0]), float(point[1])]
            for number, point in sorted(pins[name].items())
        }
        for name in designators
    }
    document: dict[str, Any] = {
        "schema": AFTER_INPUT_SCHEMA,
        "beforeLayout": inputs.layout.to_jsonable(),
        "circuit": inputs.circuit.to_jsonable(),
        "presentation": inputs.presentation.to_jsonable(),
        "profiles": [profile.to_jsonable() for profile in inputs.profiles],
        "wireIndices": dict(wire_indices),
        "labelIndices": dict(label_indices or {}),
        "flagIndices": dict(flag_indices or {}),
        "pinTips": tips,
        "pageBox": [float(value) for value in inputs.page_box],
        "keepouts": [],
    }
    if direct_labels is not None:
        document["directLabels"] = [copy.deepcopy(dict(row)) for row in direct_labels]
    return document


def _offline_page_pins(inputs: LayoutMoveInput) -> dict[str, dict[str, tuple[float, float]]]:
    """Require every profile tip, including unconnected pins of fixed parts."""
    pins = layoutgeometry.pin_points(inputs.layout, inputs.profiles)
    book = layoutgeometry.profile_map(inputs.profiles)
    for part in inputs.layout.parts:
        name = layoutgeometry.designator_of(part)
        row = pins.get(name)
        if not isinstance(row, Mapping) or not row:
            raise _offline_refusal(f"page_pins is missing the pin data of {name}")
        expected = book[part.symbol_ref.strip()].pin_numbers()
        if len(row) != len(expected) or row.keys() != set(expected):
            raise _offline_refusal(
                f"page_pins for {name} does not match the profile: "
                f"expected {expected!r}, got {list(row)!r}"
            )
        for number, tip in row.items():
            try:
                _wire_path_point(tip, f"page_pins {name}.{number}")
            except ValueError as exc:
                raise _offline_refusal(str(exc)) from exc
    return pins


def plan_layout_move(
    inputs: LayoutMoveInput,
    work: Any,
    plan_path: str | Path,
) -> OfflineLayoutMove:
    """Plan one offline translation, write the plan, and build its after proof.

    The planning sequence is the live one, minus the bridge: ``resolve_group`` ->
    ``check_grid`` -> ``plan_wires`` -> ``check_target_free`` -> ``plan_islands``
    -> ``wire_op_from`` -> ``move_block_plan``, and then the existing after
    projection/review/proof. ``route`` is **agent-adjusted** because an agent
    (not a compiler rule) stated the move; the copied ``LayoutPlan.route`` is
    left where it is, as the input's own history.

    Exit-side honesty: the plan file is written **before** the proof, because
    the proof binds the file's bytes; a not-ok review or a proof that does not
    recompute is a named refusal, and the returned object only exists when both
    checks passed.
    """
    if not isinstance(inputs, LayoutMoveInput):
        raise _offline_refusal(f"inputs must be a LayoutMoveInput, got {type(inputs).__name__}")
    names, dx, dy = validate_layout_work_order(work, inputs)
    # 711A: the value forwarded below, read through the same reader the order
    # was validated with — the two cannot disagree about the points.
    paths = wire_paths_of(work)
    keep_decisions: dict[int, str] | None = None
    if "keepJunctions" in work:
        try:
            keep_decisions = fixedjunctions.parse_decisions(work["keepJunctions"])
        except fixedjunctions.FixedJunctionRefused as exc:
            raise _offline_refusal(str(exc)) from exc
    # ... and the agent's own attachment fates, with the live vocabulary.
    decisions = offline_attachment_decisions_of(work)
    direct_decisions: dict[int, str] | None = None
    if "directLabelDecisions" in work:
        try:
            direct_decisions = directlabels.parse_decisions(
                work["directLabelDecisions"],
            )
        except directlabels.DirectLabelRefused as exc:
            raise _offline_refusal(str(exc)) from exc
        if decisions:
            overlap = sorted(
                f"layout:label:{index}" for index in direct_decisions
                if f"layout:label:{index}" in decisions
            )
            if overlap:
                raise _offline_refusal(
                    "labels named by both directLabelDecisions and "
                    "attachmentDecisions: " + ", ".join(overlap)
                    + " — duplicate attachment is refused"
                )
    _refuse_cbb(inputs.circuit)
    direct_bindings: list[dict[str, Any]] | None = None
    if direct_decisions is not None:
        try:
            direct_bindings = directlabels.derive(
                inputs.layout, inputs.circuit, inputs.profiles,
                direct_decisions, dx, dy,
            )
        except directlabels.DirectLabelRefused as exc:
            raise _offline_refusal(str(exc)) from exc
        moved_ids = {_layout_part(inputs.layout, name).part_id for name in names}
        for row in direct_bindings:
            if row["partId"] not in moved_ids:
                raise _offline_refusal(
                    f"direct labels: {row['id']} sits on {row['partId']}.{row['pin']}, "
                    "which is not a pin of the moved group — a direct label decision "
                    "names an attachment this move takes off, not a fixed pin"
                )

    geometry = layoutgeometry.geometry(inputs.layout)
    # The initial attachment decision and its independent recheck in plan_wires
    # both need the full page. Only the after projection takes moved-only tips.
    pins = _offline_page_pins(inputs)
    try:
        group = moveblock.resolve_group(geometry, names, pins)
        moveblock.check_grid(group, dx, dy)
        # `plan_wires` only reads declared paths beside the agent-adjusted
        # attachment path, so the planner's own derivation is asked what the
        # order's decision table produces: the agent's rows for a stated table,
        # and none for a layout that states only paths (where the empty table
        # must prove itself — an attachment on a taken-off wire then refuses by
        # name). Either way the rows are re-derived here, never invented.
        if decisions is not None or paths is not None:
            attachments = moveblock.plan_attachments(
                geometry, group, pins, dx, dy, decisions or {}, page_pins=pins,
            )
        else:
            attachments = None
        wires = moveblock.plan_wires(
            geometry, group, pins, dx, dy,
            attachment_ops=attachments,
            page_pins=pins,
            wire_paths=paths,
        )
        moveblock.check_target_free(geometry, group, dx, dy, wire_ops=wires)
    except moveblock.MoveRefused as exc:
        raise _offline_refusal(str(exc)) from exc
    live = layoutgeometry.pin_nets(inputs.layout, inputs.profiles)
    islands = moveblock.plan_islands(live, group, pins)

    # The rows are read off the **projected** group, not re-read from the
    # layout: the planner judged this pose, so the plan must state this pose.
    # A projection that disagreed with the layout by one unit then shows up as a
    # stale-pose refusal in the after proof instead of a plan nobody checked.
    moves = [
        PlanMove(
            designator=item.designator,
            primitive_id=item.primitive_id,
            from_at=(float(item.x), float(item.y)),
            from_rotation=float(item.rotation),
            to_at=(float(item.x) + dx, float(item.y) + dy),
        )
        for item in group
    ]
    wire_ops = [moveblock.wire_op_from(item) for item in wires]
    used_indices: dict[str, int] = {}
    for op in wire_ops:
        index = layoutgeometry.segment_index(op.primitive_id)
        if index is None or index >= len(inputs.layout.segments):
            raise _offline_refusal(
                f"planned wire {op.primitive_id!r} is not a layout segment index — "
                "the after map has no way to name it"
            )
        used_indices[op.primitive_id] = index

    # 711A: an attachment row is an id the after map must be able to name, the
    # same way a wire row is — the index tables come from `layoutgeometry`, not
    # from a count of the rows.
    labels_by_id = layoutgeometry.label_indices(inputs.layout)
    flags_by_id = layoutgeometry.flag_indices(inputs.layout)
    used_labels: dict[str, int] = {}
    used_flags: dict[str, int] = {}
    for op in attachments or ():
        if op.primitive_id in labels_by_id:
            used_labels[op.primitive_id] = labels_by_id[op.primitive_id]
        elif op.primitive_id in flags_by_id:
            used_flags[op.primitive_id] = flags_by_id[op.primitive_id]
        else:
            raise _offline_refusal(
                f"planned attachment {op.primitive_id!r} is not a layout label or "
                "flag index — the after map has no way to name it"
            )

    source = PlanSource(
        input_sha256=inputs.hashes["layout"],
        project_uuid="",
        page_uuid="",
        mode=OFFLINE_SOURCE_MODE,
        evidence_schema=OFFLINE_EVIDENCE_SCHEMA,
        layout_sha256=inputs.hashes["layout"],
        coverage_complete=False,
        id_kind=OFFLINE_ID_KIND,
    )
    try:
        plan = move_block_plan(
            source,
            moves=moves,
            wire_ops=wire_ops,
            attachment_ops=tuple(attachments or ()),
            islands=islands,
            designators=names,
            dx=dx,
            dy=dy,
            route="agent-adjusted",
        )
    except ChangePlanError as exc:
        raise _offline_refusal(f"the plan cannot be built: {exc}") from exc
    if direct_bindings is not None:
        plan.preconditions.append(
            directlabels.plan_note(direct_decisions or {}, direct_bindings)
        )
    if keep_decisions is not None:
        # P2c: the selected fixed T is re-derived by the same pure reader the
        # after projection uses; the digest binds the decision to the point,
        # net, wire indices and before/after points.
        after_wires = {
            used_indices[op.primitive_id]: [
                tuple(float(value) for value in point) for point in op.points_after
            ]
            for op in wire_ops
        }
        try:
            fixed_rows = fixedjunctions.derive(
                inputs.layout, keep_decisions, after_wires,
            )
        except fixedjunctions.FixedJunctionRefused as exc:
            raise _offline_refusal(str(exc)) from exc
        moving_wires = sorted({
            layoutgeometry.segment_id(row["movingWire"]) for row in fixed_rows
        })
        undeclared = [
            wire_id for wire_id in moving_wires
            if wire_id not in (paths or {})
        ]
        if undeclared:
            raise _offline_refusal(
                "keepJunctions selects a fixed T whose moving wire "
                + ", ".join(undeclared)
                + " is not declared in wirePaths — the selected T's redrawn run "
                "must be the agent's explicit path, not a default route"
            )
        plan.preconditions.append(
            fixedjunctions.plan_note(keep_decisions, fixed_rows)
        )

    # 711A: the after layout is projected **before** the plan file exists, so an
    # attachment the order left undecided refuses by name without leaving a
    # plan behind (the projection needs the plan object, not the file).
    try:
        after = moveblock.layout_after_move(
            inputs.layout,
            plan,
            wire_indices=used_indices,
            label_indices=used_labels,
            flag_indices=used_flags,
            pin_tips={name: pins[name] for name in names},
            profiles=inputs.profiles,
            circuit=inputs.circuit,
        )
    except moveblock.MoveRefused as exc:
        raise _offline_refusal(str(exc)) from exc

    document = _offline_after_input(
        inputs, names, pins, used_indices,
        label_indices=used_labels, flag_indices=used_flags,
        direct_labels=direct_bindings,
    )
    path = Path(plan_path)
    try:
        plan.dump(path)
    except ChangePlanError as exc:
        raise _offline_refusal(f"the plan cannot be written to {path}: {exc}") from exc
    proof = build_after_proof(plan, document, path)
    review = proof["review"]
    if review.get("ok") is not True:
        problems = list(review.get("identityDifferences") or []) + list(
            review.get("hardViolations") or []
        )
        raise _offline_refusal(
            "the after review is not ok: " + ("; ".join(problems) or "no detail")
        )
    verify_after_proof(plan, proof, path)
    return OfflineLayoutMove(
        plan=plan,
        after=after,
        after_input=document,
        after_proof=proof,
        wire_moves=tuple(wires),
    )
