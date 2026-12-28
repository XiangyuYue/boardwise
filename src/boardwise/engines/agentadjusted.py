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



# ---------------------------------------------------------------------------
# Declarative agent-adjusted layout planning (AA1-CORE, route="agent-adjusted").
# Agent states part seats and net label/copper policies. Engine places guarded
# flags on rails (never labels, S-16), routes copper with addcomponent.router,
# and returns ok=True only when the 5 electrical/physical hard gate kinds, net-name check and rail-label check pass.
# ---------------------------------------------------------------------------

import time as _al_time
from dataclasses import field as _al_field

from ..core.geometry import transform_point as _al_transform_point
from ..core.layoutplan import (
    LayoutEvidence as _AlLayoutEvidence,
    LayoutJunction as _AlLayoutJunction,
    LayoutLabel as _AlLayoutLabel,
    LayoutPart as _AlLayoutPart,
    LayoutPlan as _AlLayoutPlan,
    LayoutPowerSymbol as _AlLayoutPowerSymbol,
    LayoutSegment as _AlLayoutSegment,
    LayoutSource as _AlLayoutSource,
    ROUTE_AGENT_ADJUSTED as _AL_ROUTE,
    label_wire_indices as _al_label_wire_indices,
)
from ..core.model import is_ground_net as _al_is_ground_net
from ..core.symbolprofile import (
    FLAG_GLYPH_KIND_GND as _AL_GLYPH_GND,
    flag_glyph_box as _al_flag_glyph_box,
    flag_glyph_kind as _al_flag_glyph_kind,
)
from . import addcomponent as _al_ac, readability as _al_rd
from .drawapply import (
    flag_kind as _al_flag_kind,
    net_name_problems as _al_net_name_problems,
    pose_box as _al_pose_box,
    posed_pin_offsets as _al_posed_pin_offsets,
)

AGENT_LAYOUT_SCHEMA = "boardwise.agent-adjusted-layout/1"

_AL_TOP_KEYS = frozenset({"schema", "parts", "railMode", "railClusterRadius", "netPolicies"})
_AL_PART_KEYS = frozenset({"partId", "x", "y", "rotation", "mirror", "valueVisible"})
_AL_ROTATIONS = (0, 90, 180, 270)
_AL_INWARD = {"left": (1.0, 0.0), "right": (-1.0, 0.0), "up": (0.0, -1.0), "down": (0.0, 1.0)}
_AL_TOL = 1e-6
_AL_TIME_BUDGET = 42.0


class AgentAdjustedLayoutError(ValueError):
    """The agent layout proposal is not a valid AGENT_LAYOUT_SCHEMA document."""


@dataclass
class AgentAdjustedLayoutResult:
    ok: bool
    layout: Any = None
    problems: list[str] = _al_field(default_factory=list)
    adjustments: list[str] = _al_field(default_factory=list)
    notes: list[str] = _al_field(default_factory=list)
    refusal_reason: str = ""


def _al_num(value: Any, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise AgentAdjustedLayoutError(f"{what} must be a finite number, got {value!r}")
    return float(value)


def _al_on_grid5(value: float) -> bool:
    return abs(value / 5.0 - round(value / 5.0)) < 1e-6


def _al_is_rail(net: Any) -> bool:
    return net.cls in ("gnd", "power") or bool(_al_ac.power_flag_kind(net.id))


def _al_validate_proposal(proposal, circuit, presentation):
    if not isinstance(proposal, Mapping):
        raise AgentAdjustedLayoutError(f"proposal must be a mapping, got {type(proposal).__name__}")
    unknown = sorted(set(proposal) - _AL_TOP_KEYS)
    if unknown:
        raise AgentAdjustedLayoutError(f"proposal has unknown key(s): {unknown}")
    if proposal.get("schema") != AGENT_LAYOUT_SCHEMA:
        raise AgentAdjustedLayoutError(
            f"proposal schema is {proposal.get('schema')!r}, expected {AGENT_LAYOUT_SCHEMA!r}"
        )
    raw_parts = proposal.get("parts")
    if not isinstance(raw_parts, list):
        raise AgentAdjustedLayoutError("proposal.parts must be a list of part placements")
    declared_ids = set(circuit.part_ids())
    by_id: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(raw_parts):
        if not isinstance(item, Mapping):
            raise AgentAdjustedLayoutError(f"proposal.parts[{index}] must be an object")
        extra = sorted(set(item) - _AL_PART_KEYS)
        if extra:
            raise AgentAdjustedLayoutError(f"proposal.parts[{index}] has unknown keys {extra}")
        pid = item.get("partId")
        if not isinstance(pid, str) or not pid:
            raise AgentAdjustedLayoutError(f"proposal.parts[{index}].partId must be a non-empty string")
        if pid in by_id:
            raise AgentAdjustedLayoutError(f"duplicate partId {pid!r} in proposal.parts")
        if "x" not in item or "y" not in item:
            raise AgentAdjustedLayoutError(f"{pid}: x and y are both required")
        x = _al_num(item["x"], f"{pid}.x")
        y = _al_num(item["y"], f"{pid}.y")
        if not _al_on_grid5(x) or not _al_on_grid5(y):
            raise AgentAdjustedLayoutError(f"{pid} coordinate ({x:g}, {y:g}) is off the 5-unit grid")
        rot = item.get("rotation", 0)
        if isinstance(rot, bool) or rot not in _AL_ROTATIONS:
            raise AgentAdjustedLayoutError(f"{pid}.rotation {rot!r} must be one of 0, 90, 180, 270")
        mirror = item.get("mirror", False)
        if not isinstance(mirror, bool):
            raise AgentAdjustedLayoutError(f"{pid}.mirror must be a bool, got {mirror!r}")
        vv = item.get("valueVisible", True)
        if not isinstance(vv, bool):
            raise AgentAdjustedLayoutError(f"{pid}.valueVisible must be a bool, got {vv!r}")
        by_id[pid] = {
            "partId": pid, "x": x, "y": y,
            "rotation": int(rot) % 360, "mirror": mirror, "valueVisible": vv,
        }
    seen = set(by_id)
    missing = sorted(declared_ids - seen)
    undeclared = sorted(seen - declared_ids)
    if missing or undeclared:
        bits = []
        if missing:
            bits.append("missing partId(s): " + ", ".join(missing))
        if undeclared:
            bits.append("undeclared partId(s): " + ", ".join(undeclared))
        raise AgentAdjustedLayoutError("proposal.parts does not match circuit parts — " + "; ".join(bits))

    rail_mode = proposal.get("railMode", "pin-flags")
    if rail_mode not in ("pin-flags", "cluster-flags"):
        raise AgentAdjustedLayoutError(f"railMode {rail_mode!r} must be pin-flags or cluster-flags")
    if "railClusterRadius" in proposal:
        radius = _al_num(proposal["railClusterRadius"], "railClusterRadius")
        if radius <= 0:
            raise AgentAdjustedLayoutError(f"railClusterRadius must be positive, got {radius:g}")
    else:
        base_radius = presentation.gnd_cluster_radius
        radius = float(base_radius) if base_radius is not None else 60.0
        if radius < 0:
            radius = 60.0

    raw_policies = proposal.get("netPolicies", {})
    if raw_policies is None:
        raw_policies = {}
    if not isinstance(raw_policies, Mapping):
        raise AgentAdjustedLayoutError("netPolicies must be an object netId -> copper|label|local-label")
    circuit_nets = {net.id: net for net in circuit.nets}
    policies: dict[str, str] = {}
    local_groups: dict[str, list[list[str]]] = {}
    local_exit_pins: dict[str, list[str | None]] = {}
    label_lengths: dict[str, float] = {}
    for net_id in sorted(raw_policies):
        value = raw_policies[net_id]
        if net_id not in circuit_nets:
            raise AgentAdjustedLayoutError(f"netPolicies names unknown net {net_id!r}")
        net = circuit_nets[net_id]
        is_rail = _al_is_rail(net)
        if isinstance(value, Mapping):
            policy = value.get("policy")
            if policy == "label":
                if is_rail:
                    raise AgentAdjustedLayoutError(
                        f"net {net_id!r} is a power/ground rail and may only use flags (S-16), not label"
                    )
                ll = value.get("labelLength")
                if ll is not None:
                    if isinstance(ll, bool) or not isinstance(ll, (int, float)) or ll <= 0:
                        raise AgentAdjustedLayoutError(
                            f"netPolicies[{net_id!r}] labelLength must be a positive number, got {ll!r}"
                        )
                    label_lengths[str(net_id)] = float(ll)
                policies[str(net_id)] = "label"
                continue
            if policy != "local-label":
                raise AgentAdjustedLayoutError(
                    f"netPolicies[{net_id!r}] must be copper or label or local-label, got {value!r}"
                )
            if is_rail:
                raise AgentAdjustedLayoutError(
                    f"net {net_id!r} is a power/ground rail and may only use flags (S-16), not local-label"
                )
            raw_groups = value.get("groups")
            if (
                not isinstance(raw_groups, Sequence) or isinstance(raw_groups, (str, bytes))
                or len(raw_groups) < 2
            ):
                raise AgentAdjustedLayoutError(
                    f"netPolicies[{net_id!r}] local-label groups must contain >=2 groups"
                )
            groups: list[list[str]] = []
            for grp in raw_groups:
                if not isinstance(grp, Sequence) or isinstance(grp, (str, bytes)) or not grp:
                    raise AgentAdjustedLayoutError(
                        f"netPolicies[{net_id!r}] local-label group must be non-empty"
                    )
                groups.append([str(k) for k in grp])
            flat = [k for grp in groups for k in grp]
            if sorted(flat) != sorted(str(m) for m in net.members):
                raise AgentAdjustedLayoutError(
                    f"netPolicies[{net_id!r}] local-label groups must partition net members without duplicates"
                )
            policies[str(net_id)] = "local-label"
            local_groups[str(net_id)] = groups
            if "exitPins" in value:
                raw_exit = value["exitPins"]
                if not isinstance(raw_exit, (list, tuple)) or len(raw_exit) != len(groups):
                    raise AgentAdjustedLayoutError(
                        f"netPolicies[{net_id!r}] exitPins must be a list of {len(groups)} entries (one per group), got {raw_exit!r}"
                    )
                exits: list[str | None] = []
                for g_idx, item in enumerate(raw_exit):
                    if item is None:
                        exits.append(None)
                        continue
                    if not isinstance(item, str) or item not in groups[g_idx]:
                        raise AgentAdjustedLayoutError(
                            f"netPolicies[{net_id!r}] exitPins[{g_idx}] {item!r} is not a pin key in group {g_idx} {groups[g_idx]}"
                        )
                    exits.append(item)
                local_exit_pins[str(net_id)] = exits
            continue
        if value not in ("copper", "label"):
            raise AgentAdjustedLayoutError(f"netPolicies[{net_id!r}] must be copper or label, got {value!r}")
        if is_rail and value == "label":
            raise AgentAdjustedLayoutError(
                f"net {net_id!r} is a power/ground rail and may only use flags (S-16), not label"
            )
        policies[str(net_id)] = str(value)
    return by_id, str(rail_mode), radius, policies, local_groups, local_exit_pins, label_lengths


def _al_pt_eq(a, b) -> bool:
    return abs(a[0] - b[0]) <= _AL_TOL and abs(a[1] - b[1]) <= _AL_TOL


def _al_overlap(a, b, tol: float = _AL_TOL) -> bool:
    return min(a[2], b[2]) - max(a[0], b[0]) > tol and min(a[3], b[3]) - max(a[1], b[1]) > tol


def _al_box_gap(a, b) -> float:
    dx = max(0.0, max(a[0] - b[2], b[0] - a[2]))
    dy = max(0.0, max(a[1] - b[3], b[1] - a[3]))
    return math.hypot(dx, dy)


def _al_outside(box, page) -> bool:
    if page is None:
        return False
    return box[0] < page[0] - _AL_TOL or box[1] < page[1] - _AL_TOL or box[2] > page[2] + _AL_TOL or box[3] > page[3] + _AL_TOL


def _al_on_seg(p, a, b) -> bool:
    cross = (p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])
    if abs(cross) > 1e-5 * max(1.0, math.hypot(b[0] - a[0], b[1] - a[1])):
        return False
    return (
        min(a[0], b[0]) - _AL_TOL <= p[0] <= max(a[0], b[0]) + _AL_TOL
        and min(a[1], b[1]) - _AL_TOL <= p[1] <= max(a[1], b[1]) + _AL_TOL
    )


def _al_on_polyline(p, pts) -> bool:
    return any(_al_on_seg(p, pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def _al_seg_intersect(p1, p2, q1, q2) -> bool:
    if (max(p1[0], p2[0]) < min(q1[0], q2[0]) - _AL_TOL
            or max(q1[0], q2[0]) < min(p1[0], p2[0]) - _AL_TOL
            or max(p1[1], p2[1]) < min(q1[1], q2[1]) - _AL_TOL
            or max(q1[1], q2[1]) < min(p1[1], p2[1]) - _AL_TOL):
        return False
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    ex, ey = q2[0] - q1[0], q2[1] - q1[1]
    den = dx * ey - dy * ex
    rx, ry = q1[0] - p1[0], q1[1] - p1[1]
    if abs(den) > 1e-9:
        t = (rx * ey - ry * ex) / den
        u = (rx * dy - ry * dx) / den
        return -1e-7 <= t <= 1.0 + 1e-7 and -1e-7 <= u <= 1.0 + 1e-7
    if abs(rx * dy - ry * dx) > 1e-4:
        return False
    if abs(dx) >= abs(dy):
        if abs(dx) < 1e-9:
            return abs(q1[0] - p1[0]) <= _AL_TOL and abs(q2[0] - p1[0]) <= _AL_TOL
        lo1, hi1 = sorted((p1[0], p2[0]))
        lo2, hi2 = sorted((q1[0], q2[0]))
        return min(hi1, hi2) >= max(lo1, lo2) - _AL_TOL
    lo1, hi1 = sorted((p1[1], p2[1]))
    lo2, hi2 = sorted((q1[1], q2[1]))
    return min(hi1, hi2) >= max(lo1, lo2) - _AL_TOL


def _al_polys_intersect(a, b) -> bool:
    for i in range(len(a) - 1):
        for j in range(len(b) - 1):
            if _al_seg_intersect(a[i], a[i + 1], b[j], b[j + 1]):
                return True
    return False


def _al_clip_chord(p1, p2, box, inset: float = 1e-4) -> float:
    x0, y0, x1, y1 = box[0] + inset, box[1] + inset, box[2] - inset, box[3] - inset
    if x1 <= x0 or y1 <= y0:
        return 0.0
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, p1[0] - x0), (dx, x1 - p1[0]), (-dy, p1[1] - y0), (dy, y1 - p1[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return 0.0
            continue
        r = q / p
        if p < 0:
            if r > t1:
                return 0.0
            if r > t0:
                t0 = r
        else:
            if r < t0:
                return 0.0
            if r < t1:
                t1 = r
    if t1 <= t0:
        return 0.0
    return (t1 - t0) * math.hypot(dx, dy)


def _al_seg_box_dist(p1, p2, box) -> float:
    if _al_clip_chord(p1, p2, box, inset=-1e-7) > 0 or any(
        box[0] - _AL_TOL <= p[0] <= box[2] + _AL_TOL and box[1] - _AL_TOL <= p[1] <= box[3] + _AL_TOL
        for p in (p1, p2)
    ):
        return 0.0
    def pt_seg(pt, a, b):
        vx, vy = b[0] - a[0], b[1] - a[1]
        vv = vx * vx + vy * vy
        t = 0.0 if vv <= 1e-12 else max(0.0, min(1.0, ((pt[0] - a[0]) * vx + (pt[1] - a[1]) * vy) / vv))
        return math.hypot(pt[0] - (a[0] + t * vx), pt[1] - (a[1] + t * vy))
    def pt_box(pt):
        dx = max(box[0] - pt[0], 0.0, pt[0] - box[2])
        dy = max(box[1] - pt[1], 0.0, pt[1] - box[3])
        return math.hypot(dx, dy)
    corners = [(box[0], box[1]), (box[2], box[1]), (box[0], box[3]), (box[2], box[3])]
    return min([pt_box(p1), pt_box(p2)] + [pt_seg(c, p1, p2) for c in corners])


def _al_collinear_overlap(a, b, l1, l2) -> float:
    cross = (b[0] - a[0]) * (l2[1] - l1[1]) - (b[1] - a[1]) * (l2[0] - l1[0])
    norm = max(1.0, math.hypot(b[0] - a[0], b[1] - a[1]))
    if abs(cross) > 1e-5 * norm:
        return 0.0
    if abs(l2[0] - l1[0]) >= abs(l2[1] - l1[1]):
        if abs(b[0] - a[0]) < 1e-9 or abs(l2[0] - l1[0]) < 1e-9:
            return 0.0
        if abs(l1[1] - a[1] - (b[1] - a[1]) * (l1[0] - a[0]) / (b[0] - a[0])) > 1e-4:
            return 0.0
        lo = max(min(a[0], b[0]), min(l1[0], l2[0]))
        hi = min(max(a[0], b[0]), max(l1[0], l2[0]))
    else:
        if abs(b[1] - a[1]) < 1e-9 or abs(l2[1] - l1[1]) < 1e-9:
            return 0.0
        if abs(l1[0] - a[0] - (b[0] - a[0]) * (l1[1] - a[1]) / (b[1] - a[1])) > 1e-4:
            return 0.0
        lo = max(min(a[1], b[1]), min(l1[1], l2[1]))
        hi = min(max(a[1], b[1]), max(l1[1], l2[1]))
    return max(0.0, hi - lo)


def _al_compress(pts):
    out: list[tuple[float, float]] = []
    for p in pts:
        q = (round(float(p[0]), 6), round(float(p[1]), 6))
        if out and _al_pt_eq(out[-1], q):
            continue
        if len(out) >= 2:
            a, b = out[-2], out[-1]
            v1 = (b[0] - a[0], b[1] - a[1])
            v2 = (q[0] - b[0], q[1] - b[1])
            if abs(v1[0] * v2[1] - v1[1] * v2[0]) < 1e-5 and (v1[0] * v2[0] + v1[1] * v2[1]) > 0:
                out[-1] = q
                continue
        out.append(q)
    return out


def _al_bounds(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def _al_one_statement(name_a, text_a, name_b, text_b) -> bool:
    return bool(
        text_a and text_a == text_b
        and sorted((name_a.split("[")[0], name_b.split("[")[0])) == ["labels", "segments"]
    )


def _al_flag_lead_exempt(net: str, anchor, pts, glyph, clearance: float = 5.0) -> bool:
    if not net or not pts or len(pts) < 2 or glyph is None:
        return False
    points = list(pts)
    if _al_pt_eq(points[0], anchor):
        rest, step = points[1:], (points[0], points[1])
    elif _al_pt_eq(points[-1], anchor):
        rest, step = points[:-1], (points[-1], points[-2])
    else:
        return False
    heading = (step[1][0] - step[0][0], step[1][1] - step[0][1])
    if abs(heading[0]) <= _AL_TOL and abs(heading[1]) <= _AL_TOL:
        return False
    x0, y0, x2, y2 = glyph
    if x0 + _AL_TOL < anchor[0] < x2 - _AL_TOL and y0 + _AL_TOL < anchor[1] < y2 - _AL_TOL:
        return False
    cx, cy = (x0 + x2) / 2.0, (y0 + y2) / 2.0
    if (anchor[0] - cx) * heading[0] + (anchor[1] - cy) * heading[1] <= 0.0:
        return False
    leaves = False
    if anchor[0] <= x0 + _AL_TOL:
        leaves = leaves or heading[0] < -_AL_TOL
    elif anchor[0] >= x2 - _AL_TOL:
        leaves = leaves or heading[0] > _AL_TOL
    if anchor[1] <= y0 + _AL_TOL:
        leaves = leaves or heading[1] < -_AL_TOL
    elif anchor[1] >= y2 - _AL_TOL:
        leaves = leaves or heading[1] > _AL_TOL
    if not leaves:
        return False
    if len(rest) < 2:
        rp = rest[0]
        gap = math.hypot(max(x0 - rp[0], 0.0, rp[0] - x2), max(y0 - rp[1], 0.0, rp[1] - y2))
        return gap >= clearance - _AL_TOL
    return min(
        _al_seg_box_dist(rest[i], rest[i + 1], glyph) for i in range(len(rest) - 1)
    ) >= clearance - _AL_TOL


def _al_flag_ok_kind(net_id: str, ref: str) -> bool:
    try:
        return bool(_al_flag_kind(net_id, ref))
    except Exception:
        return False


def _al_flag_symbol_candidates(net_id: str, cls: str, book: Mapping[str, SymbolProfile]) -> list[str]:
    refs: list[str] = []
    if cls == "gnd":
        own = f"PWR-{net_id}"
        if own != "PWR-GND" and own in book and _al_flag_ok_kind(net_id, own):
            refs.append(own)
        refs.append("PWR-GND")
        if own not in refs:
            refs.append(own)
    else:
        refs.append(f"PWR-{net_id}")
        if not net_id.startswith("+"):
            refs.append("PWR-+" + net_id)
    out: list[str] = []
    for ref in refs:
        if ref in out:
            continue
        if _al_flag_ok_kind(net_id, ref):
            out.append(ref)
    if not out:
        out.append("PWR-GND" if (cls == "gnd" or _al_is_ground_net(net_id)) else f"PWR-{net_id}")
    return sorted(out, key=lambda r: (0 if r in book and book[r].body is not None else 1, out.index(r)))


def _al_flag_geom_info(symbol, prof, flow_dir=(0.0, -1.0)):
    ax, ay = float(symbol.x), float(symbol.y)
    if prof is not None and prof.body is not None and prof.symbol_ref == symbol.symbol_ref:
        glyph = _al_flag_glyph_box(prof, rotation=symbol.rotation, anchor=(ax, ay))
        row = None
        if glyph is not None and _al_flag_glyph_kind(prof) != _AL_GLYPH_GND and symbol.net:
            row = textmetrics.flag_name_box(glyph, (ax, ay), symbol.net, axis_up=(glyph[3] > ay), rotation=symbol.rotation)
        return (symbol.net, (ax, ay), glyph, None if row is None else tuple(float(v) for v in row))
    ux, uy = flow_dir
    bx0 = ax + min(0.0, ux * 20.0) - abs(uy) * 10.0
    bx1 = ax + max(0.0, ux * 20.0) + abs(uy) * 10.0
    by0 = ay + min(0.0, uy * 20.0) - abs(ux) * 10.0
    by1 = ay + max(0.0, uy * 20.0) + abs(ux) * 10.0
    return (symbol.net, (ax, ay), (bx0, by0, bx1, by1), None)


def _al_tu_rot_map(prof):
    out: dict[tuple[float, float], int] = {}
    if prof is None or prof.body is None:
        return out
    for rot in _AL_ROTATIONS:
        g = _al_flag_glyph_box(prof, rotation=rot, anchor=(0.0, 0.0))
        if g is None:
            continue
        cx, cy = (g[0] + g[2]) / 2.0, (g[1] + g[3]) / 2.0
        dx, dy = -cx, -cy
        if abs(dx) >= abs(dy) and abs(dx) > 1e-6:
            tu = (1.0 if dx > 0 else -1.0, 0.0)
        elif abs(dy) > 1e-6:
            tu = (0.0, 1.0 if dy > 0 else -1.0)
        else:
            continue
        out[tu] = rot
    return out


class _AlContext:
    def __init__(self, circuit, presentation, profiles, page_box, keepouts, baseline_geometry):
        self.circuit = circuit
        self.presentation = presentation
        self.profiles = profiles
        self.page_box = page_box
        self.keepouts = [tuple(float(v) for v in k) for k in keepouts]
        self.baseline_geometry = baseline_geometry
        self.part_geoms: list[dict[str, Any]] = []
        self.segments: list[Any] = []
        self.power_symbols: list[Any] = []
        self.labels: list[Any] = []
        self.texts: list[Any] = []
        self.flag_info: list[tuple] = []
        self.extra_junctions: list[tuple[str, float, float]] = []
        self.detour_notes: list[str] = []
        base_boxes, base_pins = self._baseline_facts(baseline_geometry)
        self.baseline_boxes = base_boxes
        self.baseline_pins = base_pins
        self.all_pin_tips: dict[str, tuple[float, float]] = {}
        self.pin_lines: list[tuple] = []
        self.expected_net_of = _al_rd._role_node_expectations(circuit, dict(profiles))
        self.nc_pins = set(_al_rd._canonical_nc_pins(circuit, dict(profiles)))

    @staticmethod
    def _baseline_facts(geometry):
        boxes = []
        pins = []
        if not isinstance(geometry, Mapping):
            return boxes, pins
        def box_of(item):
            if not isinstance(item, Mapping):
                return None
            for key in ("box", "bbox", "extent", "rect"):
                raw = item.get(key)
                if isinstance(raw, (list, tuple)) and len(raw) == 4:
                    return tuple(float(v) for v in raw)
            if all(k in item for k in ("x0", "y0", "x1", "y1")):
                return (float(item["x0"]), float(item["y0"]), float(item["x1"]), float(item["y1"]))
            return None
        for key in ("parts", "components", "bodies", "boxes"):
            rows = geometry.get(key)
            if isinstance(rows, Mapping):
                rows = list(rows.values())
            if not isinstance(rows, list):
                continue
            for row in rows:
                b = box_of(row)
                if b is not None:
                    boxes.append(b)
                elif key == "boxes" and isinstance(row, (list, tuple)) and len(row) == 4:
                    boxes.append(tuple(float(v) for v in row))
                if isinstance(row, Mapping) and isinstance(row.get("pins"), Mapping):
                    for pv in row["pins"].values():
                        if isinstance(pv, (list, tuple)) and len(pv) == 2:
                            pins.append((float(pv[0]), float(pv[1])))
                        elif isinstance(pv, Mapping) and "x" in pv and "y" in pv:
                            pins.append((float(pv["x"]), float(pv["y"])))
        return boxes, pins

    def register_part_pins(self, geom):
        part_id = geom["part_id"]
        for num, tip in geom["pins"].items():
            self.all_pin_tips[f"{part_id}.{num}"] = tip
        for tip, inner in geom["pin_lines"]:
            self.pin_lines.append((tip, inner))

    def text_boxes(self, extra_texts=(), extra_labels=(), extra_symbols=(), extra_info=(), extra_segments=()):
        cache_key = (
            tuple((t.part_id, tuple(t.bbox), t.text) for t in self.texts),
            tuple((l.net, float(l.x), float(l.y), tuple(l.bbox) if getattr(l, "bbox", None) is not None else None) for l in self.labels),
            tuple((s.net, float(s.x), float(s.y), float(s.rotation)) for s in self.power_symbols),
            tuple((s.net, tuple(tuple(pt) for pt in s.points)) for s in self.segments),
            tuple((i[0], tuple(i[2]) if i[2] is not None else None, tuple(i[3]) if i[3] is not None else None) for i in self.flag_info),
        )
        if not (extra_texts or extra_labels or extra_symbols or extra_info or extra_segments):
            hit = getattr(self, "_tbox_cache", None)
            if hit is not None and hit[0] == cache_key:
                return hit[1], self.segments
        res_boxes, res_segs = self._compute_text_boxes(extra_texts, extra_labels, extra_symbols, extra_info, extra_segments)
        if not (extra_texts or extra_labels or extra_symbols or extra_info or extra_segments):
            self._tbox_cache = (cache_key, res_boxes)
        return res_boxes, res_segs

    def _compute_text_boxes(self, extra_texts=(), extra_labels=(), extra_symbols=(), extra_info=(), extra_segments=()):
        texts = list(self.texts) + list(extra_texts)
        labels = list(self.labels) + list(extra_labels)
        symbols = list(self.power_symbols) + list(extra_symbols)
        info = list(self.flag_info) + list(extra_info)
        segments = list(self.segments) + list(extra_segments)
        boxes = [(f"texts[{i}]", tuple(t.bbox), t.part_id, t.text) for i, t in enumerate(texts)]
        for geom in self.part_geoms:
            for text, box in geom["pin_texts"]:
                boxes.append((f"parts[{geom['part_id']}].pin[{text}]", box, geom["part_id"], text))
        for i, label in enumerate(labels):
            if getattr(label, "text_mode", "") != "native-hidden":
                boxes.append((f"labels[{i}]", tuple(label.bbox), label.part_id, label.text))
        for i, symbol in enumerate(symbols):
            glyph, row = info[i][2], info[i][3]
            owner = f"powerSymbols[{i}]"
            if glyph is not None:
                boxes.append((owner, glyph, owner, symbol.net))
            if row is not None:
                boxes.append((f"{owner} name", row, owner, symbol.net))
        native_map = {}
        hidden_idx = set()
        for label in labels:
            mode = getattr(label, "text_mode", "")
            if mode not in ("native", "native-hidden") or not label.net:
                continue
            for idx, seg in enumerate(segments):
                if idx in native_map or idx in hidden_idx:
                    continue
                if seg.net == label.net and len(seg.points) >= 2 and _al_on_polyline((float(label.x), float(label.y)), seg.points):
                    if mode == "native":
                        native_map[idx] = tuple(float(v) for v in label.bbox)
                    else:
                        hidden_idx.add(idx)
        for idx, seg in enumerate(segments):
            if idx in hidden_idx or not seg.net or len(seg.points) < 2:
                continue
            is_carrier = any(l.net == seg.net and _al_on_polyline((float(l.x), float(l.y)), seg.points) for l in labels if l.net)
            if not is_carrier:
                continue
            box = native_map.get(idx)
            if box is None:
                box = textmetrics.wire_name_box(list(seg.points), seg.net)
            if box is not None:
                boxes.append((f"segments[{idx}]", tuple(box), "", seg.net))
        return boxes, segments

    def extents(self, extra_symbols=(), extra_info=()):
        out = []
        for geom in self.part_geoms:
            if geom["body"] is not None:
                out.append((f"parts[{geom['part_id']}]", geom["body"], geom["part_id"]))
        info = list(self.flag_info) + list(extra_info)
        for i, (_net, _a, glyph, _row) in enumerate(info):
            if glyph is not None:
                out.append((f"powerSymbols[{i}]", glyph, f"powerSymbols[{i}]"))
        return out

    def text_consistency_problems(self, extra_texts=(), extra_labels=(), extra_symbols=(), extra_info=(), extra_segments=()):
        boxes, segments = self.text_boxes(
            extra_texts, extra_labels, extra_symbols, extra_info, extra_segments
        )
        bboxes = [b for _n, b, _o, _t in boxes]
        problems = []
        for left in range(len(boxes)):
            na, ba, oa, ta = boxes[left]
            for right in range(left + 1, len(boxes)):
                bb = bboxes[right]
                if min(ba[2], bb[2]) - max(ba[0], bb[0]) <= _AL_TOL:
                    continue
                if min(ba[3], bb[3]) - max(ba[1], bb[1]) <= _AL_TOL:
                    continue
                nb, _b2, ob, tb = boxes[right]
                if _al_one_statement(na, ta, nb, tb):
                    continue
                if oa and oa == ob and (".pin[" in na or ".pin[" in nb):
                    # Same-part pin text and own rows are host-printed at fixed symbol
                    # offsets; defer to the terminal gate's 532 pin-text-press policy
                    # rather than poisoning incremental commits globally.
                    continue
                else:
                    problems.append(f"text {na} {ba} overlaps {nb} {bb}")
        extents = self.extents(extra_symbols, extra_info)
        for name, box, owner, _text in boxes:
            for ename, ebox, eowner in extents:
                if eowner == owner:
                    continue
                if min(box[2], ebox[2]) - max(box[0], ebox[0]) <= _AL_TOL:
                    continue
                if min(box[3], ebox[3]) - max(box[1], ebox[1]) <= _AL_TOL:
                    continue
                problems.append(f"text {name} {box} lands on extent {ename} {ebox}")
        seg_bounds = [_al_bounds(s.points) for s in segments]
        for name, box, _owner, text in boxes:
            for sidx, seg in enumerate(segments):
                if seg.net and seg.net == text:
                    continue
                sb = seg_bounds[sidx]
                if sb[0] > box[2] or sb[2] < box[0] or sb[1] > box[3] or sb[3] < box[1]:
                    continue
                hit = max(
                    [
                        _al_clip_chord(seg.points[k], seg.points[k + 1], box, inset=0.0)
                        for k in range(len(seg.points) - 1)
                        if _al_clip_chord(seg.points[k], seg.points[k + 1], box, inset=_AL_TOL) > _AL_TOL
                    ],
                    default=0.0,
                )
                if hit >= textmetrics.TEXT_WIRE_PENETRATION - 1e-9:
                    problems.append(f"wire {sidx} (net {seg.net}) crosses text {name} {box} for {hit:.1f}")
        all_symbols = list(self.power_symbols) + list(extra_symbols)
        all_info = list(self.flag_info) + list(extra_info)
        native_mode = getattr(self.presentation, "text_placement", "") == "native-attr"
        for i, (fnet, fa, glyph, _row) in enumerate(all_info):
            if glyph is None:
                continue
            for sidx, seg in enumerate(segments):
                sb = seg_bounds[sidx]
                if sb[0] > glyph[2] or sb[2] < glyph[0] or sb[1] > glyph[3] or sb[3] < glyph[1]:
                    continue
                pts_list = list(seg.points)
                if native_mode and seg.net == fnet and _al_flag_lead_exempt(fnet, fa, pts_list, glyph):
                    continue
                if any(_al_clip_chord(pts_list[k], pts_list[k + 1], glyph) > _AL_TOL for k in range(len(pts_list) - 1)):
                    problems.append(f"wire {sidx} crosses flag glyph powerSymbols[{i}] {glyph}")
        return list(dict.fromkeys(problems))



    def segment_problems(self, net_id, pts, *, own_flag_index=None):
        problems = []
        if len(pts) < 2:
            return [f"net {net_id}: polyline has fewer than 2 points"]
        if _al_outside(_al_bounds(pts), self.page_box):
            problems.append(f"net {net_id} polyline {_al_bounds(pts)} leaves page {self.page_box}")
        foreign_tips = [(k, p) for k, p in self.all_pin_tips.items() if self.expected_net_of.get(k) != net_id]
        foreign_segs = [(i, s) for i, s in enumerate(self.segments) if s.net != net_id]
        for a, b in zip(pts, pts[1:]):
            if (abs(a[0] - b[0]) <= _AL_TOL) == (abs(a[1] - b[1]) <= _AL_TOL):
                problems.append(f"net {net_id} sub-edge {a}->{b} is not strictly orthogonal non-zero")
                continue
            for ki, keep in enumerate(self.keepouts):
                if _al_clip_chord(a, b, keep) > _AL_TOL:
                    problems.append(f"net {net_id} wire crosses keepout {ki} {keep}")
            for geom in self.part_geoms:
                body = geom["body"]
                if body is None:
                    continue
                if any(_al_pt_eq(a, tip) or _al_pt_eq(b, tip) for tip in geom["pins"].values()):
                    continue
                if _al_clip_chord(a, b, body) > _AL_TOL:
                    problems.append(f"net {net_id} wire crosses body of {geom['part_id']} {body}")
            for bb in self.baseline_boxes:
                if _al_clip_chord(a, b, bb) > _AL_TOL:
                    problems.append(f"net {net_id} wire crosses baseline body {bb}")
            for si, seg in foreign_segs:
                a_h = abs(a[1] - b[1]) <= _AL_TOL
                for c, d in zip(seg.points, seg.points[1:]):
                    c_h = abs(c[1] - d[1]) <= _AL_TOL
                    if a_h == c_h:
                        if any(_al_seg_intersect(a, b, c, d) for _ in (0,)):
                            problems.append(f"net {net_id} wire overlaps parallel foreign net {seg.net} wire")
                            break
                    else:
                        # orthogonal: find intersection point; forbid if touching endpoint (T/L join), allow pure interior crossing
                        h_a, h_b = (a, b) if a_h else (c, d)
                        v_a, v_b = (c, d) if a_h else (a, b)
                        hy = h_a[1]
                        vx = v_a[0]
                        hx0, hx1 = min(h_a[0], h_b[0]), max(h_a[0], h_b[0])
                        vy0, vy1 = min(v_a[1], v_b[1]), max(v_a[1], v_b[1])
                        if (hx0 - _AL_TOL <= vx <= hx1 + _AL_TOL) and (vy0 - _AL_TOL <= hy <= vy1 + _AL_TOL):
                            on_h_end = abs(vx - hx0) <= _AL_TOL or abs(vx - hx1) <= _AL_TOL
                            on_v_end = abs(hy - vy0) <= _AL_TOL or abs(hy - vy1) <= _AL_TOL
                            if on_h_end or on_v_end:
                                problems.append(f"net {net_id} wire touches endpoint of foreign net {seg.net} wire")
                                break
            for pk, pt in foreign_tips:
                if _al_on_seg(pt, a, b):
                    problems.append(f"net {net_id} wire {a}->{b} touches non-own pin {pk} at {pt}")
            for tip, inner in self.pin_lines:
                if _al_collinear_overlap(a, b, tip, inner) > 1.0 + _AL_TOL:
                    problems.append(f"net {net_id} wire {a}->{b} runs along pin line {tip}->{inner}")
                    break
            native_mode = getattr(self.presentation, "text_placement", "") == "native-attr"
            for fi, (fnet, fa, glyph, _row) in enumerate(self.flag_info):
                is_own_flag = own_flag_index is not None and fi == own_flag_index
                if is_own_flag:
                    continue
                if glyph is not None and _al_clip_chord(a, b, glyph) > _AL_TOL:
                    problems.append(f"net {net_id} wire crosses glyph interior of {fnet} flag at {fa}")
                if fnet != net_id and _al_on_seg(fa, a, b):
                    problems.append(f"net {net_id} wire touches foreign flag anchor of {fnet} at {fa}")
        return list(dict.fromkeys(problems))


def _al_part_geom(profile, x, y, rotation, mirror, part_id, value, value_visible, mpn: str = ""):
    body = _al_pose_box(profile.body, rotation=rotation, mirror=mirror, ox=x, oy=y)
    offsets = _al_posed_pin_offsets(profile, rotation, mirror)
    pins = {str(num): (round(x + dx, 6), round(y + dy, 6)) for num, (dx, dy) in offsets.items()}
    pose = SymbolPose(rotation=int(rotation), mirror=bool(mirror))
    pin_texts = [(str(text), tuple(float(v) for v in box)) for _k, text, box in textmetrics.pin_rows(profile, (x, y), pose)]
    texts = []
    text_boxes = []
    body_ref = body if body is not None else (x - 10.0, y - 10.0, x + 10.0, y + 10.0)
    for kind, text, box in textmetrics.symbol_rows(profile, (x, y), reference=part_id, value=value or "", pose=pose):
        if kind == "value" and not value_visible:
            continue
        b_tmp = tuple(float(v) for v in box)
        if _al_box_gap(body_ref, b_tmp) > 120.0:
            continue
        b = tuple(float(v) for v in box)
        if kind == "reference":
            # Cover the assigned two-digit designator (e.g. C1 -> C42); left/bottom fixed.
            min_w = textmetrics.render_width(str(part_id) + "0")
            b = (b[0], b[1], b[0] + max(b[2] - b[0], min_w), b[3])
        text_boxes.append(b)
        texts.append((kind, text, b))
    pin_lines = []
    out_dir = {}
    for num, pin in ((str(p.number), p) for p in profile.pins):
        tip = pins.get(num)
        if tip is None:
            continue
        inward = _AL_INWARD.get(pin.direction)
        if inward and pin.length:
            inner = _al_transform_point(
                pin.tip[0] + inward[0] * pin.length, pin.tip[1] + inward[1] * pin.length,
                rotation=rotation, mirror=mirror, ox=x, oy=y,
            )
            inner = (round(inner[0], 6), round(inner[1], 6))
            vx, vy = tip[0] - inner[0], tip[1] - inner[1]
            out_dir[num] = (
                0.0 if abs(vx) < 1e-6 else (1.0 if vx > 0 else -1.0),
                0.0 if abs(vy) < 1e-6 else (1.0 if vy > 0 else -1.0),
            )
            pin_lines.append((tip, inner))
        else:
            out_dir[num] = (0.0, 0.0)
    if body is not None:
        bcx, bcy = (body[0] + body[2]) / 2.0, (body[1] + body[3]) / 2.0
    else:
        bcx, bcy = x, y
    for num, u in list(out_dir.items()):
        if u != (0.0, 0.0):
            continue
        tip = pins[num]
        dx, dy = tip[0] - bcx, tip[1] - bcy
        if abs(dx) >= abs(dy) and abs(dx) > 1e-6:
            out_dir[num] = (1.0 if dx > 0 else -1.0, 0.0)
        elif abs(dy) > 1e-6:
            out_dir[num] = (0.0, 1.0 if dy > 0 else -1.0)
        else:
            out_dir[num] = (1.0, 0.0)
    return {
        "part_id": part_id, "x": float(x), "y": float(y),
        "rotation": float(rotation), "mirror": bool(mirror), "value_visible": bool(value_visible),
        "symbol_ref": profile.symbol_ref, "body": body, "pins": pins,
        "pin_texts": pin_texts, "pin_boxes": [b for _t, b in pin_texts],
        "texts": texts, "text_boxes": text_boxes, "pin_lines": pin_lines, "out_dir": out_dir,
    }


def _al_pin_line_items(geom, ctx):
    items = []
    pins = geom.get("pins", {}) or {}
    for tip, inner in geom.get("pin_lines", ()) or ():
        net = None
        for num, pt in pins.items():
            if _al_pt_eq(pt, tip):
                net = ctx.expected_net_of.get(f"{geom.get('part_id')}.{num}")
                break
        items.append((tip, inner, net))
    return items


def _al_part_conflicts(ctx, cand) -> list[str]:
    reasons = []
    c_plines = _al_pin_line_items(cand, ctx)
    body = cand["body"]
    if body is not None:
        if _al_outside(body, ctx.page_box):
            reasons.append(f"body {body} leaves page")
        for ki, keep in enumerate(ctx.keepouts):
            if _al_overlap(body, keep):
                reasons.append(f"body overlaps keepout {ki}")
        for bb in ctx.baseline_boxes:
            if _al_overlap(body, bb):
                reasons.append(f"body overlaps baseline box {bb}")
    for tip in cand["pins"].values():
        if ctx.page_box is not None and (
            tip[0] < ctx.page_box[0] - _AL_TOL or tip[0] > ctx.page_box[2] + _AL_TOL
            or tip[1] < ctx.page_box[1] - _AL_TOL or tip[1] > ctx.page_box[3] + _AL_TOL
        ):
            reasons.append(f"pin tip {tip} outside page")
        for bp in ctx.baseline_pins:
            if _al_pt_eq(tip, bp):
                reasons.append(f"pin tip {tip} coincides with baseline pin")
    for other in ctx.part_geoms:
        obody = other["body"]
        if body is not None and obody is not None and _al_box_gap(body, obody) < 8.0 - _AL_TOL:
            reasons.append(f"body too close to {other['part_id']} (gap {_al_box_gap(body, obody):.1f})")
        for tip in cand["pins"].values():
            for otp in other["pins"].values():
                if _al_pt_eq(tip, otp):
                    reasons.append(f"pin tip {tip} coincides with {other['part_id']} pin tip")
            if obody is not None and obody[0] + 1e-3 < tip[0] < obody[2] - 1e-3 and obody[1] + 1e-3 < tip[1] < obody[3] - 1e-3:
                reasons.append(f"pin tip {tip} inside body of {other['part_id']}")
        for otp in other["pins"].values():
            if body is not None and body[0] + 1e-3 < otp[0] < body[2] - 1e-3 and body[1] + 1e-3 < otp[1] < body[3] - 1e-3:
                reasons.append(f"{other['part_id']} pin tip {otp} inside candidate body")
        for ct, ci, cnet in c_plines:
            for ot, oi, onet in _al_pin_line_items(other, ctx):
                if _al_collinear_overlap(ct, ci, ot, oi) > 1.0 + _AL_TOL:
                    reasons.append(f"pin line {ct}->{ci} overlaps pin line of {other['part_id']} {ot}->{oi}")
                if cnet != onet and _al_on_seg(ct, ot, oi):
                    reasons.append(f"pin tip {ct} lies on foreign pin line {ot}->{oi} of {other['part_id']}")
    return list(dict.fromkeys(reasons))


def _al_offsets(radius: float):
    r = max(0.0, float(radius))
    n = int(math.floor(r / 5.0 + 1e-9))
    raw = []
    for ix in range(-n, n + 1):
        for iy in range(-n, n + 1):
            dx, dy = float(ix * 5), float(iy * 5)
            if math.hypot(dx, dy) <= r + 1e-6:
                raw.append((round(math.hypot(dx, dy), 6), dy, dx))
    raw.sort()
    return [(dx, dy) for _d, dy, dx in raw[:200]]


def _al_place_parts(proposal_parts, circuit, presentation, profiles, ctx, search_radius):
    locks = {lock.part_id: lock for lock in presentation.user_locks}
    offsets = _al_offsets(search_radius)
    adjustments, notes = [], []
    for pid in sorted(proposal_parts):
        spec = proposal_parts[pid]
        cpart = circuit.part(pid)
        profile = profiles.get(cpart.symbol_ref) if cpart is not None else None
        if profile is None:
            return [f"{pid}: symbol {getattr(cpart, 'symbol_ref', None)!r} has no SymbolProfile in profiles"], adjustments, notes
        value = (cpart.value if cpart is not None else "") or ""
        mpn = (getattr(cpart, "mpn", "") or "") if cpart is not None else ""
        rot, mir = float(spec["rotation"]), bool(spec["mirror"])
        if pid in locks:
            lock = locks[pid]
            tx, ty, lrot = float(lock.x), float(lock.y), float(lock.rotation)
            cand = _al_part_geom(profile, tx, ty, lrot, mir, pid, value, spec["valueVisible"], mpn=mpn)
            reasons = _al_part_conflicts(ctx, cand)
            if reasons:
                return [f"{pid}: locked seat ({tx:g}, {ty:g}) conflicts: " + "; ".join(reasons[:5])], adjustments, notes
            ctx.part_geoms.append(cand)
            ctx.register_part_pins(cand)
            if abs(spec["x"] - tx) > _AL_TOL or abs(spec["y"] - ty) > _AL_TOL or spec["rotation"] != lrot:
                notes.append(f"{pid}: placed at user lock ({tx:g}, {ty:g}, {lrot:g} deg)")
            continue
        px, py = float(spec["x"]), float(spec["y"])
        chosen = None
        first_reasons: list[str] = []
        for dx, dy in offsets:
            cand = _al_part_geom(profile, px + dx, py + dy, rot, mir, pid, value, spec["valueVisible"], mpn=mpn)
            reasons = _al_part_conflicts(ctx, cand)
            if dx == 0.0 and dy == 0.0:
                first_reasons = reasons
            if not reasons:
                chosen = cand
                break
        if chosen is None:
            why = "; ".join(first_reasons[:6]) or "no free 5-grid candidate in search radius"
            chosen = _al_part_geom(profile, px, py, rot, mir, pid, value, spec["valueVisible"], mpn=mpn)
            notes.append(f"soft: {pid} placed at proposed seat despite physical clearance ({why})")
        ctx.part_geoms.append(chosen)
        ctx.register_part_pins(chosen)
        if abs(chosen["x"] - px) > _AL_TOL or abs(chosen["y"] - py) > _AL_TOL:
            msg = (
                f"{pid}: ({px:g}, {py:g}) -> ({chosen['x']:g}, {chosen['y']:g}) "
                f"because proposed seat conflicted ({first_reasons[0] if first_reasons else 'occupied'})"
            )
            adjustments.append(msg)
    ctx.part_geoms.sort(key=lambda g: g["part_id"])
    return [], adjustments, notes


def _al_layout_texts_for(geom):
    return [
        LayoutText(
            kind=kind, text=text, bbox=box, part_id=geom["part_id"],
            x=(box[0] + box[2]) / 2.0, y=(box[1] + box[3]) / 2.0, rotation=0.0,
        )
        for kind, text, box in geom["texts"]
    ]


def _al_net_pin_keys(ctx, net_id: str):
    return sorted(k for k in ctx.all_pin_tips if ctx.expected_net_of.get(k) == net_id)


def _al_pin_out(ctx, pin_key: str):
    pid, _sep, num = pin_key.partition(".")
    for g in ctx.part_geoms:
        if g["part_id"] == pid:
            return g["out_dir"].get(num, (1.0, 0.0))
    return (1.0, 0.0)


def _al_flow_dirs(u):
    return list(dict.fromkeys([u, (-u[1], u[0]), (u[1], -u[0]), (-u[0], -u[1])]))


def _al_point_clear_for_net(ctx, net_id: str, pt) -> bool:
    if ctx.page_box is not None and (
        pt[0] < ctx.page_box[0] or pt[0] > ctx.page_box[2] or pt[1] < ctx.page_box[1] or pt[1] > ctx.page_box[3]
    ):
        return False
    for geom in ctx.part_geoms:
        b = geom["body"]
        if b is not None and b[0] + _AL_TOL < pt[0] < b[2] - _AL_TOL and b[1] + _AL_TOL < pt[1] < b[3] - _AL_TOL:
            return False
    for keep in ctx.keepouts:
        if keep[0] + _AL_TOL < pt[0] < keep[2] - _AL_TOL and keep[1] + _AL_TOL < pt[1] < keep[3] - _AL_TOL:
            return False
    for k, tip in ctx.all_pin_tips.items():
        if ctx.expected_net_of.get(k) != net_id and _al_pt_eq(tip, pt):
            return False
    for fnet, fa, glyph, _r in ctx.flag_info:
        if fnet != net_id and _al_pt_eq(fa, pt):
            return False
        if glyph is not None:
            gm_req = 5.5 if getattr(ctx.presentation, "text_placement", "") == "native-attr" else 0.5
            if _al_seg_box_dist(pt, pt, glyph) < gm_req - _AL_TOL:
                return False
    return True


def _al_build_field(ctx, net_id: str, extra_boxes=(), relaxed: bool = False):
    boxes = []
    for geom in ctx.part_geoms:
        if geom["body"] is not None:
            boxes.append(tuple(geom["body"]))
    boxes.extend(tuple(k) for k in ctx.keepouts)
    boxes.extend(tuple(b) for b in ctx.baseline_boxes)
    gm = 2.0 if getattr(ctx.presentation, "text_placement", "") == "native-attr" else 0.5
    for _net, _fa, glyph, _row in ctx.flag_info:
        if glyph is not None:
            boxes.append((glyph[0] - gm, glyph[1] - gm, glyph[2] + gm, glyph[3] + gm))
    # Model text and name-row boxes are NOT routing hard walls (lightweight ruling):
    # only bodies, keepouts, baseline boxes, flag glyphs and extra_boxes stay obstacles.
    if ctx.baseline_geometry is not None:
        try:
            avoid = _al_ac.avoid_from_geometry(ctx.baseline_geometry, net_id)
            boxes.extend(tuple(b) for b in avoid.boxes)
        except Exception:
            pass
    boxes.extend(tuple(b) for b in extra_boxes)
    blocked = [tip for k, tip in sorted(ctx.all_pin_tips.items()) if ctx.expected_net_of.get(k) != net_id]
    blocked.extend(ctx.baseline_pins)
    for fnet, fa, _g, _r in ctx.flag_info:
        if fnet != net_id:
            blocked.append(fa)
    edges = [(t[0], t[1], inn[0], inn[1]) for t, inn in ctx.pin_lines]
    for seg in ctx.segments:
        if seg.net != net_id:
            for a, b in zip(seg.points, seg.points[1:]):
                edges.append((a[0], a[1], b[0], b[1]))
            for pt in seg.points:
                blocked.append((round(pt[0], 6), round(pt[1], 6)))
    return _al_ac.ObstacleField(boxes=boxes, blocked=blocked, edges=edges)




def _al_commit_segments_tx(ctx, net_id, polylines, **kwargs):
    mark = len(ctx.segments)
    try:
        for raw in polylines:
            pts = _al_compress(raw)
            if len(pts) < 2:
                continue
            if any(s.net == net_id and list(s.points) == pts for s in ctx.segments):
                continue
            if kwargs.get("no_intersect_existing") and any(_al_polys_intersect(pts, s.points) for s in ctx.segments):
                del ctx.segments[mark:]
                return False, [f"net {net_id} candidate touches an existing conductor"]
            ctx.segments.append(_AlLayoutSegment(net=net_id, points=pts))
        own_flag_index = kwargs.get("own_flag_index")
        problems = []
        for idx in range(mark, len(ctx.segments)):
            problems.extend(ctx.segment_problems(
                ctx.segments[idx].net, ctx.segments[idx].points, own_flag_index=own_flag_index,
            ))
        # No global text_consistency_problems() poison: text overlap is a soft note and visual check.
        if problems:
            del ctx.segments[mark:]
            return False, list(dict.fromkeys(problems))
        return True, []
    except Exception as exc:
        del ctx.segments[mark:]
        return False, [f"segment check failed: {exc}"]


def _al_point_in_boxes(p, boxes):
    return any(b[0] - 1e-6 < p[0] < b[2] + 1e-6 and b[1] - 1e-6 < p[1] < b[3] + 1e-6 for b in boxes)


def _al_corridor(start, target, page_box, margin):
    x0 = min(start[0], target[0]) - margin
    y0 = min(start[1], target[1]) - margin
    x1 = max(start[0], target[0]) + margin
    y1 = max(start[1], target[1]) + margin
    if page_box is not None:
        x0, y0 = max(x0, page_box[0]), max(y0, page_box[1])
        x1, y1 = min(x1, page_box[2]), min(y1, page_box[3])
    return (x0, y0, x1, y1)


def _al_check_new_segments(ctx, net_id, polys):
    clean = [_al_compress(p) for p in polys if len(_al_compress(p)) >= 2]
    if not clean:
        return ["empty candidate segments"]
    problems = []
    for pts in clean:
        problems.extend(ctx.segment_problems(net_id, pts)[:4])
    return list(dict.fromkeys(problems))


def _al_manhattan_detour_ok(start, end, points, ratio=1.25, slack=15.0) -> bool:
    """True when polyline Manhattan length is within ratio * direct + slack (no direct=0 pass)."""
    if not points or len(points) < 2:
        return True
    length = sum(abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in zip(points, points[1:]))
    direct = abs(start[0] - end[0]) + abs(start[1] - end[1])
    if direct <= 1e-6:
        return length <= 1e-6
    return length <= direct * ratio + slack + 1e-6


def _al_concat_polys(*polys):
    out = []
    for poly in polys:
        if not poly:
            continue
        for p in poly:
            tp = (float(p[0]), float(p[1]))
            if not out or not _al_pt_eq(out[-1], tp):
                out.append(tp)
    return out


def _al_copper_cycle_rank(ctx, net_id) -> int:
    """Cycle rank E - V + C of a net's committed copper graph, split at T/end contacts."""
    segs = [s for s in ctx.segments if s.net == net_id and len(s.points) >= 2]
    split_pts = {
        (round(float(p[0]), 6), round(float(p[1]), 6))
        for s in segs for p in s.points
    }
    edges = set()
    for s in segs:
        pts = [(round(float(p[0]), 6), round(float(p[1]), 6)) for p in s.points]
        for a, b in zip(pts, pts[1:]):
            if _al_pt_eq(a, b):
                continue
            interior = [
                q for q in split_pts
                if not _al_pt_eq(q, a) and not _al_pt_eq(q, b) and _al_on_seg(q, a, b)
            ]
            ax = 0 if abs(a[0] - b[0]) <= _AL_TOL else 1
            interior.sort(key=lambda q: q[ax])
            seq = [a] + interior + [b]
            for u, v in zip(seq, seq[1:]):
                if not _al_pt_eq(u, v):
                    edges.add((u, v) if u <= v else (v, u))
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for u, v in edges:
        ru, rv = find(u), find(v)
        if ru != rv:
            parent[ru] = rv
    roots = {find(x) for x in parent}
    return len(edges) - len(parent) + len(roots)


def _al_find_route(ctx, net_id, pin_tip, start, target, *, max_retries=6, last_resort: bool = False):
    stem_polys = [] if _al_pt_eq(pin_tip, start) else [[pin_tip, start]]
    last_probs = []
    for ratio, slack in ((1.6, 40.0),):
        extra_boxes = []
        for attempt in range(max_retries):
            if getattr(ctx, "deadline", None) is not None and _al_time.monotonic() > ctx.deadline:
                return None, ["deadline exceeded"]
            field = _al_build_field(ctx, net_id, extra_boxes, relaxed=True)
            if _al_point_in_boxes(start, field.boxes):
                last_probs = [f"start {start} inside routing obstacle box"]
                continue
            cbounds = _al_corridor(start, target, ctx.page_box, 100.0 + 50.0 * attempt)
            try:
                routed = _al_ac.route_orthogonal(start, target, field, grid=5.0, bounds=cbounds)
            except Exception as exc:
                last_probs = [f"route_orthogonal raised {exc}"]
                continue
            if not routed:
                last_probs = [f"route_orthogonal no path {start}->{target}"]
                continue
            rpoly = _al_compress([start, *routed, target])
            full_poly = _al_concat_polys(*stem_polys, rpoly)
            if len(full_poly) < 2 or not _al_manhattan_detour_ok(full_poly[0], full_poly[-1], full_poly, ratio=ratio, slack=slack):
                last_probs = [f"detour ratio exceeded {start}->{target}"]
                break  # next candidate instead of wider corridor re-searching same path
            polys = stem_polys + [rpoly]
            probs = _al_check_new_segments(ctx, net_id, polys)
            if not probs:
                if ratio > 1.25 or slack > 15.0:
                    ctx.detour_notes.append(
                        f"detour-relaxed: net {net_id} route {start}->{target} accepted under ratio={ratio:g} slack={slack:g}"
                    )
                return polys, []
            last_probs = probs
            # Wall off foreign segments this candidate touched (collision retries only).
            for s in ctx.segments:
                if s.net == net_id:
                    continue
                hit_seg = any(
                    _al_seg_intersect(pa, pb, a, b)
                    for a, b in zip(s.points, s.points[1:])
                    for pts in polys for pa, pb in zip(pts, pts[1:])
                )
                if hit_seg:
                    for a, b in zip(s.points, s.points[1:]):
                        w = (min(a[0], b[0]) - 2.5, min(a[1], b[1]) - 2.5, max(a[0], b[0]) + 2.5, max(a[1], b[1]) + 2.5)
                        if w not in extra_boxes:
                            extra_boxes.append(w)
    return None, last_probs




def _al_clean_starts(ctx, net_id, tip, u_out):
    field = _al_build_field(ctx, net_id)
    out = []
    cand_s = []
    for d in _al_flow_dirs(u_out):
        lens = (5.0, 10.0, 15.0, 20.0, 25.0, 30.0) if d == u_out else (5.0, 10.0, 15.0, 20.0)
        for sl in lens:
            s_pt = (round(tip[0] + d[0] * sl, 6), round(tip[1] + d[1] * sl, 6))
            if s_pt not in cand_s:
                cand_s.append(s_pt)
    for s_pt in cand_s:
        if _al_point_in_boxes(s_pt, field.boxes):
            continue
        if _al_check_new_segments(ctx, net_id, [[tip, s_pt]]):
            continue
        out.append((s_pt, True))
        if len(out) >= 8:
            break
    return out
















def _al_pool_points(ctx, net_id, scope):
    pts = []
    for i in sorted(scope):
        if i < 0 or i >= len(ctx.segments):
            continue
        seg = ctx.segments[i]
        if seg.net != net_id:
            continue
        for a, b in zip(seg.points, seg.points[1:]):
            pts.append(a)
            length = abs(b[0] - a[0]) + abs(b[1] - a[1])
            steps = min(30, int(length // 5))
            for s in range(1, steps + 1):
                d = s * 5
                if length - d < 1.0:
                    continue
                t = d / length
                p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                gx, gy = round(p[0] / 5.0) * 5.0, round(p[1] / 5.0) * 5.0
                if abs(gx - a[0]) + abs(gy - a[1]) <= length + 1e-6:
                    if abs(gx - p[0]) + abs(gy - p[1]) < 1.0:
                        pts.append((gx, gy))
        if seg.points:
            pts.append(seg.points[-1])
    return sorted({(round(p[0], 6), round(p[1], 6)) for p in pts if _al_point_clear_for_net(ctx, net_id, p)})


def _al_tip_reaches_scope(ctx, net_id, tip, scope):
    segs = [(i, s) for i, s in enumerate(ctx.segments) if s.net == net_id]
    frontier = [i for i, s in segs if _al_on_polyline(tip, s.points)]
    seen = set(frontier)
    while frontier:
        cur = frontier.pop()
        if cur in scope:
            return True
        pts = next(s.points for i, s in segs if i == cur)
        for j, sj in segs:
            if j in seen:
                continue
            if any(_al_on_polyline(p, sj.points) for p in pts) or any(_al_on_polyline(p, pts) for p in sj.points):
                seen.add(j)
                frontier.append(j)
    return False


def _al_tip_reaches_indices(ctx, net_id, tip, indices):
    if not indices:
        return False
    all_net = [(i, s) for i, s in enumerate(ctx.segments) if s.net == net_id]
    goal_set = set(indices)
    frontier = [i for i, s in all_net if _al_on_polyline(tip, s.points)]
    seen = set(frontier)
    while frontier:
        cur = frontier.pop()
        if cur in goal_set:
            return True
        pts = next(s.points for i, s in all_net if i == cur)
        for j, sj in all_net:
            if j in seen:
                continue
            if any(_al_on_polyline(p, sj.points) for p in pts) or any(_al_on_polyline(p, pts) for p in sj.points):
                seen.add(j)
                frontier.append(j)
    return False


def _al_tip_reaches_indices(ctx, net_id, tip, indices):
    if not indices:
        return False
    all_net = [(i, s) for i, s in enumerate(ctx.segments) if s.net == net_id]
    goal_set = set(indices)
    frontier = [i for i, s in all_net if _al_on_polyline(tip, s.points)]
    seen = set(frontier)
    while frontier:
        cur = frontier.pop()
        if cur in goal_set:
            return True
        pts = next(s.points for i, s in all_net if i == cur)
        for j, sj in all_net:
            if j in seen:
                continue
            if any(_al_on_polyline(p, sj.points) for p in pts) or any(_al_on_polyline(p, pts) for p in sj.points):
                seen.add(j)
                frontier.append(j)
    return False


def _al_pin_stem_node(ctx, net_id, key, field_boxes):
    tip = ctx.all_pin_tips[key]
    u = _al_pin_out(ctx, key)
    cands = []
    for sl in (15.0, 10.0, 20.0, 25.0, 5.0):
        cands.append((tip[0] + u[0] * sl, tip[1] + u[1] * sl))
    for d in _al_flow_dirs(u)[1:]:
        for sl in (10.0, 15.0, 20.0, 5.0):
            cands.append((tip[0] + d[0] * sl, tip[1] + d[1] * sl))
    for s_pt in cands:
        s_pt = (round(s_pt[0], 6), round(s_pt[1], 6))
        if _al_point_in_boxes(s_pt, field_boxes):
            continue
        if _al_check_new_segments(ctx, net_id, [[tip, s_pt]]):
            continue
        return s_pt
    return None


def _al_stem_options(ctx, net_id, key, max_opts=6):
    tip = ctx.all_pin_tips[key]
    u = _al_pin_out(ctx, key)
    cands = []
    for sl in (15.0, 10.0, 20.0, 25.0, 5.0):
        cands.append((tip[0] + u[0] * sl, tip[1] + u[1] * sl))
    for d in _al_flow_dirs(u)[1:]:
        for sl in (5.0, 10.0, 15.0, 20.0):
            cands.append((tip[0] + d[0] * sl, tip[1] + d[1] * sl))
    out = []
    seen = set()
    for s_pt in cands:
        s_pt = (round(float(s_pt[0]), 6), round(float(s_pt[1]), 6))
        if s_pt in seen:
            continue
        seen.add(s_pt)
        poly = _al_compress([tip, s_pt])
        if len(poly) < 2:
            continue
        if _al_check_new_segments(ctx, net_id, [poly]):
            continue
        out.append((s_pt, poly))
        if len(out) >= max_opts:
            break
    return out


def _al_connect_options(ctx, net_id, key, start_opts, target_opts, join_scope, max_calls=10, *, last_resort: bool = False):
    last_err = []
    for ratio, slack in ((1.6, 40.0),):
        calls = 0
        extra_boxes = []
        for s_pt, s_poly in start_opts:
            for t_pt, t_poly in target_opts:
                if calls >= max_calls or _al_time.monotonic() > getattr(ctx, "deadline", float("inf")):
                    break
                for attempt in range(4):
                    if calls >= max_calls or _al_time.monotonic() > getattr(ctx, "deadline", float("inf")):
                        break
                    field = _al_build_field(ctx, net_id, extra_boxes, relaxed=True)
                    if _al_point_in_boxes(s_pt, field.boxes) or _al_point_in_boxes(t_pt, field.boxes):
                        last_err = ["start or target inside routing obstacle box"]
                        break
                    calls += 1
                    cb = _al_corridor(s_pt, t_pt, ctx.page_box, 120.0 + 80.0 * attempt)
                    try:
                        r = _al_ac.route_orthogonal(s_pt, t_pt, field, grid=5.0, bounds=cb)
                    except Exception as exc:
                        r = None
                        last_err = [f"route_orthogonal error {exc}"]
                    if not r:
                        last_err = [f"route_orthogonal no path {s_pt}->{t_pt}"]
                        continue
                    rpoly = _al_compress([s_pt, *r, t_pt])
                    full_poly = _al_concat_polys(s_poly, rpoly, t_poly)
                    if len(full_poly) < 2 or not _al_manhattan_detour_ok(full_poly[0], full_poly[-1], full_poly, ratio=ratio, slack=slack):
                        last_err = [f"detour ratio exceeded {s_pt}->{t_pt} (full pin-tip path)"]
                        break  # same field returns same shortest path on wider bounds; next anchor
                    polys = []
                    for cand in (s_poly, rpoly, t_poly):
                        if cand is None:
                            continue
                        cp = _al_compress(cand)
                        if len(cp) < 2:
                            continue
                        if any(s.net == net_id and list(s.points) == cp for s in ctx.segments):
                            continue
                        if not any(c == cp for c in polys):
                            polys.append(cp)
                    if not polys:
                        last_err = ["degenerate route"]
                        break
                    mark = len(ctx.segments)
                    rank_before = _al_copper_cycle_rank(ctx, net_id)
                    ok_all, cerrs = _al_commit_segments_tx(ctx, net_id, polys)
                    tail_guard = getattr(ctx, "_ll_tail_guard", None)
                    if ok_all and tail_guard:
                        new_polys = [s.points for s in ctx.segments[mark:] if s.net == net_id]
                        tail_boxes: list = []
                        tail_hit = False
                        for t_pts, g_mid, g_end in tail_guard:
                            if len(t_pts) < 2:
                                continue
                            for pts in new_polys:
                                if not (
                                    _al_on_polyline(g_end, pts)
                                    or any(not _al_pt_eq(p, g_mid) and _al_on_polyline(p, t_pts) for p in pts)
                                ):
                                    continue
                                tail_hit = True
                                for a, b in zip(pts, pts[1:]):
                                    seg_hits_tail = (
                                        _al_seg_intersect(a, b, t_pts[0], t_pts[-1])
                                        or _al_on_polyline(g_end, [a, b])
                                        or any(
                                            _al_pt_eq(p, g_end) or (not _al_pt_eq(p, g_mid) and _al_on_polyline(p, t_pts))
                                            for p in (a, b)
                                        )
                                    )
                                    if seg_hits_tail:
                                        w = (min(a[0], b[0]) - 2.5, min(a[1], b[1]) - 2.5, max(a[0], b[0]) + 2.5, max(a[1], b[1]) + 2.5)
                                        if w not in tail_boxes and w not in extra_boxes:
                                            tail_boxes.append(w)
                        if tail_hit:
                            del ctx.segments[mark:]
                            extra_boxes.extend(tail_boxes)
                            last_err = [f"tail-protection net {net_id} pin {key} touched protected label tail"]
                            continue
                    if ok_all and _al_copper_cycle_rank(ctx, net_id) > rank_before:
                        del ctx.segments[mark:]
                        last_err = [f"cycle-loop-rejected net {net_id} pin {key} route {s_pt}->{t_pt}"]
                        break
                    if not ok_all:
                        last_err = cerrs
                        for s in ctx.segments:
                            if s.net == net_id:
                                continue
                            for a, b in zip(s.points, s.points[1:]):
                                for pts in polys:
                                    for pa, pb in zip(pts, pts[1:]):
                                        if _al_seg_intersect(pa, pb, a, b):
                                            w = (min(a[0], b[0]) - 2.5, min(a[1], b[1]) - 2.5, max(a[0], b[0]) + 2.5, max(a[1], b[1]) + 2.5)
                                            if w not in extra_boxes:
                                                extra_boxes.append(w)
                        continue
                    tip = ctx.all_pin_tips[key]
                    if join_scope is not None:
                        joined = _al_tip_reaches_indices(ctx, net_id, tip, join_scope)
                    else:
                        joined = _al_on_any_committed(ctx, net_id, tip) and _al_on_any_committed(ctx, net_id, t_pt)
                    if joined:
                        if ratio > 1.25 or slack > 15.0:
                            ctx.detour_notes.append(
                                f"detour-relaxed: net {net_id} pin {key} route {s_pt}->{t_pt} accepted under ratio={ratio:g} slack={slack:g}"
                            )
                        return True, []
                    del ctx.segments[mark:]
                    last_err = [f"committed route for {key} did not connect to required copper"]
    return False, last_err or ["route call budget or deadline reached"]






def _al_on_any_committed(ctx, net_id, pt):
    return any(s.net == net_id and _al_on_polyline(pt, s.points) for s in ctx.segments)


def _al_projection_targets(tip, seg_points):
    """Interior orthogonal projections of pin tip onto polyline straight legs."""
    tx, ty = float(tip[0]), float(tip[1])
    out = []
    for a, b in zip(seg_points, seg_points[1:]):
        if abs(a[0] - b[0]) <= _AL_TOL and abs(a[1] - b[1]) > _AL_TOL:
            cand, coord, lo, hi = (round(float(a[0]), 6), round(ty, 6)), ty, min(a[1], b[1]), max(a[1], b[1])
        elif abs(a[1] - b[1]) <= _AL_TOL and abs(a[0] - b[0]) > _AL_TOL:
            cand, coord, lo, hi = (round(tx, 6), round(float(a[1]), 6)), tx, min(a[0], b[0]), max(a[0], b[0])
        else:
            continue
        if lo + _AL_TOL < coord < hi - _AL_TOL and cand not in out:
            out.append(cand)
    return out


def _al_route_copper_tree(ctx, net_id, keys, *, scope_indices=None, extra_pool=(), seed_offset=0, last_resort: bool = False):
    ordered = sorted(keys, key=lambda k: (ctx.all_pin_tips[k][0], ctx.all_pin_tips[k][1], k))
    if not ordered:
        return True, []
    scope = set() if scope_indices is None else set(scope_indices)
    extra_targets = sorted({(round(float(p[0]), 6), round(float(p[1]), 6)) for p in extra_pool})

    stem_cache = {}
    for k in ordered:
        stem_cache[k] = _al_stem_options(ctx, net_id, k, max_opts=6)

    remaining = list(ordered)
    connected_pins = set()
    if not scope and not extra_targets:
        pairs = []
        for i, ka in enumerate(ordered):
            for kb in ordered[i + 1:]:
                if not stem_cache[ka] or not stem_cache[kb]:
                    continue
                pa, pb = stem_cache[ka][0][0], stem_cache[kb][0][0]
                pairs.append((abs(pa[0] - pb[0]) + abs(pa[1] - pb[1]), ka, kb))
        pairs.sort()
        if int(seed_offset) and pairs:
            shift = int(seed_offset) % len(pairs)
            pairs = pairs[shift:] + pairs[:shift]
        seeded = False
        last_err = []
        for _d, ka, kb in pairs[:6]:
            t_opts = [(sp, poly) for sp, poly in stem_cache[kb]]
            ok_s, err_s = _al_connect_options(ctx, net_id, ka, stem_cache[ka], t_opts, None, max_calls=10, last_resort=last_resort)
            if ok_s:
                for i, s in enumerate(ctx.segments):
                    if s.net == net_id and i >= getattr(ctx, "_group_seg_start", 0):
                        scope.add(i)
                connected_pins.update((ka, kb))
                remaining = [k for k in ordered if k not in (ka, kb)]
                seeded = True
                break
            last_err = err_s
        if not seeded:
            return False, [f"net {net_id}: cannot connect seed pair: " + "; ".join(last_err[:3])]
    else:
        connected_pins = {k for k in ordered if _al_tip_reaches_indices(ctx, net_id, ctx.all_pin_tips[k], scope)}

    for pass_no in range(3):
        remaining = [k for k in ordered if k not in connected_pins and not _al_tip_reaches_indices(ctx, net_id, ctx.all_pin_tips[k], scope)]
        for k in list(remaining):
            if _al_tip_reaches_indices(ctx, net_id, ctx.all_pin_tips[k], scope):
                connected_pins.add(k)
        remaining = [k for k in remaining if k not in connected_pins]
        if not remaining:
            return True, []
        max_targets = (4, 6, 8)[pass_no]
        max_calls = (8, 14, 24)[pass_no]
        progress = False
        last_errors = []
        for k in list(remaining):
            if _al_time.monotonic() > getattr(ctx, "deadline", float("inf")):
                return False, [f"net {net_id}: round deadline reached during copper growth"]
            if not stem_cache.get(k):
                last_errors = [f"{k} has no clean stem exit"]
                continue
            tip = ctx.all_pin_tips[k]
            u_pin = _al_pin_out(ctx, k)
            scope_pts, proj_pts = [], []
            for i in sorted(scope):
                if i < 0 or i >= len(ctx.segments):
                    continue
                seg = ctx.segments[i]
                if seg.net != net_id:
                    continue
                for pr in _al_projection_targets(tip, seg.points):
                    if pr not in proj_pts:
                        proj_pts.append(pr)
                for a, b in zip(seg.points, seg.points[1:]):
                    mid5 = (float(round(((a[0] + b[0]) / 2.0) / 5.0) * 5.0), float(round(((a[1] + b[1]) / 2.0) / 5.0) * 5.0))
                    for cp in (a, b, mid5):
                        if _al_on_polyline(cp, [a, b]) and cp not in scope_pts:
                            scope_pts.append(cp)
            def _proj_key(p):
                along = (abs(p[0] - tip[0]) <= _AL_TOL and (p[1] - tip[1]) * u_pin[1] > 0) or (abs(p[1] - tip[1]) <= _AL_TOL and (p[0] - tip[0]) * u_pin[0] > 0)
                return (0 if along else 1, abs(p[0] - tip[0]) + abs(p[1] - tip[1]), p)
            proj_pts.sort(key=_proj_key)
            scope_pts.sort(key=lambda p: (abs(p[0] - tip[0]) + abs(p[1] - tip[1]), p))
            fboxes_now = _al_build_field(ctx, net_id, relaxed=True).boxes
            ordered_pts = proj_pts + [p for p in scope_pts if p not in proj_pts] + [a for a in extra_targets if a not in proj_pts and a not in scope_pts]
            t_opts = [(sp, None) for sp in ordered_pts if not _al_point_in_boxes(sp, fboxes_now)]
            ok_p, err_p = _al_connect_options(ctx, net_id, k, stem_cache[k], t_opts[:max_targets], scope, max_calls=max_calls, last_resort=last_resort)
            if ok_p:
                connected_pins.add(k)
                progress = True
            else:
                last_errors = err_p
        if all(_al_tip_reaches_indices(ctx, net_id, ctx.all_pin_tips[k], scope) or k in connected_pins for k in ordered):
            # Double-check every pin really reaches common scope component
            if all(_al_tip_reaches_indices(ctx, net_id, ctx.all_pin_tips[k], scope) for k in ordered):
                return True, []
        if not progress:
            left = [k for k in ordered if not _al_tip_reaches_indices(ctx, net_id, ctx.all_pin_tips[k], scope)]
            return False, [f"net {net_id}: unroutable to pin(s) {sorted(left)}: " + "; ".join(last_errors[:3])]
    left = [k for k in ordered if not _al_tip_reaches_indices(ctx, net_id, ctx.all_pin_tips[k], scope)]
    if left:
        return False, [f"net {net_id}: unconnected pins after growth passes: {sorted(left)}"]
    return True, []


















def _al_dense_first(ctx, keys):
    def score(k):
        tip = ctx.all_pin_tips[k]
        near = sum(
            1 for other_k, p in ctx.all_pin_tips.items()
            if other_k != k and abs(p[0] - tip[0]) + abs(p[1] - tip[1]) <= 40.0
        )
        return (-near, tip[0], tip[1], k)
    return sorted(keys, key=score)


def _al_flag_respects_pin_exits(ctx, net_id, info):
    boxes = [b for b in (info[2],) if b is not None]
    for bk, b in enumerate(boxes):
        if _al_outside(b, ctx.page_box) or any(_al_overlap(b, k) for k in ctx.keepouts):
            return False
    g = info[2]
    if g is not None:
        for s in ctx.segments:
            for a, b in zip(s.points, s.points[1:]):
                if abs(a[0] - b[0]) < 1e-6 and g[0] + 1e-3 < a[0] < g[2] - 1e-3:
                    if min(max(a[1], b[1]), g[3]) - max(min(a[1], b[1]), g[1]) > 1e-3:
                        return False
                elif abs(a[1] - b[1]) < 1e-6 and g[1] + 1e-3 < a[1] < g[3] - 1e-3:
                    if min(max(a[0], b[0]), g[2]) - max(min(a[0], b[0]), g[0]) > 1e-3:
                        return False
    for pk, ptip in ctx.all_pin_tips.items():
        if ctx.expected_net_of.get(pk) == net_id:
            continue
        u = _al_pin_out(ctx, pk)
        c0 = (ptip[0] + u[0] * 2.0, ptip[1] + u[1] * 2.0)
        c1 = (ptip[0] + u[0] * 20.0, ptip[1] + u[1] * 20.0)
        for b in boxes:
            if _al_seg_box_dist(c0, c1, b) < 4.0 - _AL_TOL:
                return False
            if ptip[0] > b[0] - 3.0 and ptip[0] < b[2] + 3.0 and ptip[1] > b[1] - 3.0 and ptip[1] < b[3] + 3.0:
                return False
    return True

def _al_place_flag_for_pin(ctx, net_id: str, cls: str, pin_key: str):
    refs = _al_flag_symbol_candidates(net_id, cls, ctx.profiles)
    u_out = _al_pin_out(ctx, pin_key)
    tip = ctx.all_pin_tips[pin_key]
    flows = _al_flow_dirs(u_out)
    perps = [f for f in flows if (f[0] * u_out[0] + f[1] * u_out[1]) == 0]
    body_boxes = [g["body"] for g in ctx.part_geoms if g.get("body") is not None]
    ref_boxes = [
        tuple(t.bbox) for t in ctx.texts
        if getattr(t, "kind", None) == "reference" and getattr(t, "bbox", None) is not None
    ]
    flag_clean_extra = bool(getattr(ctx, "flag_clean_extra", True))

    def _seat_page_and_row_clear(info):
        _n, _fa, glyph, row = info
        if glyph is not None and _al_outside(glyph, ctx.page_box):
            return False
        if row is not None and _al_outside(row, ctx.page_box):
            return False
        if row is not None and any(b is not None and _al_overlap_area(row, b) > 1.0 for b in body_boxes):
            return False
        return True

    def _search_flags(mode: str):
        def _flow_rank(f):
            r = tu_map.get((-f[0], -f[1]), 0) % 360
            return (0 if f == u_out else 1, 0 if r == 0 else (1 if r == 180 else 2), f[0], f[1])

        for ref in refs[:3]:
            prof = ctx.profiles.get(ref)
            if prof is not None and (prof.symbol_ref != ref or ref not in ctx.profiles):
                prof = None
            symbol_hash = prof.geometry_hash() if prof is not None else ""
            tu_map = _al_tu_rot_map(prof)
            ordered_flows = sorted(flows, key=_flow_rank)
            ordered_perps = [f for f in ordered_flows if f in perps]
            cands = []
            for flow in ordered_flows:
                for d in (10.0, 15.0, 20.0, 30.0, 40.0, 50.0, 60.0, 80.0):
                    anchor = (tip[0] + flow[0] * d, tip[1] + flow[1] * d)
                    cands.append((flow, [tip, anchor]))
                cands.append((flow, None))
            for flow in ordered_perps:
                for a in (10.0, 15.0, 20.0, 30.0):
                    mid = (tip[0] + u_out[0] * a, tip[1] + u_out[1] * a)
                    for b in (5.0, 15.0, 25.0, 10.0, 20.0, 30.0, 40.0):
                        anchor = (mid[0] + flow[0] * b, mid[1] + flow[1] * b)
                        cands.append((flow, [tip, mid, anchor]))
            for flow, poly in cands:
                anchor = (float(poly[-1][0]), float(poly[-1][1])) if poly is not None else (float(tip[0]), float(tip[1]))
                rot = tu_map.get((-flow[0], -flow[1]), 0)
                symbol = _AlLayoutPowerSymbol(
                    symbol_ref=ref, symbol_hash=symbol_hash, net=net_id,
                    x=anchor[0], y=anchor[1], rotation=float(rot),
                )
                info = _al_flag_geom_info(symbol, prof, flow)
                if not _seat_page_and_row_clear(info):
                    continue
                if not _al_flag_respects_pin_exits(ctx, net_id, info):
                    continue
                smark, pmark, imark = len(ctx.segments), len(ctx.power_symbols), len(ctx.flag_info)
                ctx.power_symbols.append(symbol)
                ctx.flag_info.append(info)
                if poly is None:
                    ok_flag = True
                else:
                    ok_flag, _ = _al_commit_segments_tx(ctx, net_id, [poly], own_flag_index=pmark)
                if ok_flag and _al_flag_box_conflicts(info, ctx.flag_info[:-1], body_boxes, mode, ref_boxes=ref_boxes, clean_extra=flag_clean_extra):
                    ok_flag = False
                if ok_flag:
                    return True, ""
                del ctx.segments[smark:]
                del ctx.power_symbols[pmark:]
                del ctx.flag_info[imark:]

        # Routed lead fallback: route to an approach point before anchor along flow.
        ref = refs[0]
        prof = ctx.profiles.get(ref)
        if prof is not None and (prof.symbol_ref != ref or ref not in ctx.profiles):
            prof = None
        symbol_hash = prof.geometry_hash() if prof is not None else ""
        tu_map = _al_tu_rot_map(prof)
        ordered_flows = sorted(flows, key=_flow_rank)
        clean_starts = _al_clean_starts(ctx, net_id, tip, u_out)
        targets = []
        for dx in (20.0, 30.0, 40.0, 50.0, 60.0, 80.0):
            for dy in (5.0, -5.0, 15.0, -15.0, 25.0, -25.0, 0.0, 10.0, -10.0, 20.0, -20.0, 40.0, -40.0):
                for sx in (1.0, -1.0):
                    p = (round(tip[0] + sx * dx, 6), round(tip[1] + dy, 6))
                    if p not in targets:
                        targets.append(p)
        targets.sort(key=lambda p: (abs(p[0] - tip[0]) + abs(p[1] - tip[1]), p[1], p[0]))
        for ratio, slack in ((1.25, 15.0), (1.6, 40.0)):
            tried = 0
            for flow in ordered_flows:
                rot = tu_map.get((-flow[0], -flow[1]), 0)
                for anchor in targets:
                    if tried >= 8 or _al_time.monotonic() > getattr(ctx, "deadline", float("inf")):
                        break
                    for lead_in in (20.0, 30.0):
                        approach = (anchor[0] - flow[0] * lead_in, anchor[1] - flow[1] * lead_in)
                        if not _al_point_clear_for_net(ctx, net_id, anchor) or not _al_point_clear_for_net(ctx, net_id, approach):
                            continue
                        symbol = _AlLayoutPowerSymbol(
                            symbol_ref=ref, symbol_hash=symbol_hash, net=net_id,
                            x=float(anchor[0]), y=float(anchor[1]), rotation=float(rot),
                        )
                        info = _al_flag_geom_info(symbol, prof, flow)
                        if not _seat_page_and_row_clear(info):
                            continue
                        glyph = info[2]

                        if glyph is not None and not _al_flag_lead_exempt(net_id, (float(anchor[0]), float(anchor[1])), [approach, anchor], glyph):
                            continue
                        for s_pt, _hs in clean_starts[:3]:
                            if tried >= 8:
                                break
                            field = _al_build_field(ctx, net_id)
                            if _al_point_in_boxes(s_pt, field.boxes) or _al_point_in_boxes(approach, field.boxes):
                                continue
                            tried += 1
                            cb = _al_corridor(s_pt, approach, ctx.page_box, 120.0)
                            try:
                                r = _al_ac.route_orthogonal(s_pt, approach, field, grid=5.0, bounds=cb)
                            except Exception:
                                r = None
                            if not r:
                                continue
                            if not _al_manhattan_detour_ok(s_pt, approach, r, ratio=ratio, slack=slack):
                                continue
                            rpoly = _al_compress([s_pt, *r, anchor])
                            polys = ([[tip, s_pt]] if not _al_pt_eq(s_pt, tip) else []) + [rpoly]
                            full_pts = _al_compress([tip, s_pt, *rpoly])
                            if glyph is not None and not _al_flag_lead_exempt(net_id, (float(anchor[0]), float(anchor[1])), full_pts, glyph):
                                continue
                            smark, pmark, imark = len(ctx.segments), len(ctx.power_symbols), len(ctx.flag_info)
                            ctx.power_symbols.append(symbol)
                            ctx.flag_info.append(info)
                            ok_flag, _ = _al_commit_segments_tx(ctx, net_id, polys, own_flag_index=pmark)
                            if ok_flag and _al_flag_box_conflicts(info, ctx.flag_info[:-1], body_boxes, mode, ref_boxes=ref_boxes, clean_extra=flag_clean_extra):
                                ok_flag = False
                            if ok_flag:
                                if ratio > 1.25:
                                    ctx.detour_notes.append(f"detour-relaxed: flag net {net_id} lead {s_pt}->{approach} accepted under ratio=1.6 slack=40")
                                return True, ""
                            del ctx.segments[smark:]
                            del ctx.power_symbols[pmark:]
                            del ctx.flag_info[imark:]

        return False, ""

    fail_msg = f"no free flag seat or lead for pin {pin_key} at {tip} on rail {net_id!r}"
    for mode in ("glyph_only",):
        s0, p0, i0 = len(ctx.segments), len(ctx.power_symbols), len(ctx.flag_info)
        try:
            ok_m, _msg_m = _search_flags(mode)
        except Exception:
            ok_m = False
        if ok_m:
            return True, ""
        del ctx.segments[s0:]
        del ctx.power_symbols[p0:]
        del ctx.flag_info[i0:]
        if mode != "original" and _al_time.monotonic() > getattr(ctx, "deadline", float("inf")):
            break
    return False, fail_msg


def _al_place_cluster_for_net(ctx, net_id, cls, keys, radius):
    if not keys:
        return True, []
    if radius <= 0:
        groups = [[k] for k in sorted(keys)]
    else:
        parent = {k: k for k in keys}
        def find_root(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        ordered = sorted(keys)
        for i, ka in enumerate(ordered):
            pa = ctx.all_pin_tips[ka]
            for kb in ordered[i + 1:]:
                pb = ctx.all_pin_tips[kb]
                if abs(pa[0] - pb[0]) + abs(pa[1] - pb[1]) <= radius + _AL_TOL:
                    ra, rb = find_root(ka), find_root(kb)
                    if ra != rb:
                        if ra < rb:
                            parent[rb] = ra
                        else:
                            parent[ra] = rb
        buckets = {}
        for k in ordered:
            buckets.setdefault(find_root(k), []).append(k)
        groups = [sorted(v) for _r, v in sorted(buckets.items())]

    def tap_one_pin(key):
        anchors = [(float(s.x), float(s.y)) for s in ctx.power_symbols if s.net == net_id]
        if not anchors:
            return False
        tip = ctx.all_pin_tips[key]
        if any(_al_pt_eq(anchor, tip) for anchor in anchors):
            return True
        u = _al_pin_out(ctx, key)
        starts = _al_clean_starts(ctx, net_id, tip, u)
        targets = sorted(anchors, key=lambda p: (abs(p[0] - tip[0]) + abs(p[1] - tip[1]), p))[:4]
        for s_pt, _hs in starts[:3]:
            for target in targets:
                polys, _ = _al_find_route(ctx, net_id, tip, s_pt, target, max_retries=2)
                if polys is None:
                    continue
                # Route must end on or touch an anchor/its conductor; anchor point itself lands on flag.
                ok_c, _ = _al_commit_segments_tx(ctx, net_id, polys)
                if ok_c:
                    return True
        return False

    def run_group(group):
        smark, pmark, imark = len(ctx.segments), len(ctx.power_symbols), len(ctx.flag_info)
        if len(group) == 1:
            ok, _msg = _al_place_flag_for_pin(ctx, net_id, cls, group[0])
            if ok:
                return True, []
            del ctx.segments[smark:]
            del ctx.power_symbols[pmark:]
            del ctx.flag_info[imark:]
            if tap_one_pin(group[0]):
                return True, []
            del ctx.segments[smark:]
            return False, [f"rail {net_id} pin {group[0]} could neither place flag nor join nearby flag copper"]
        flag_pin = None
        for cand_pin in _al_dense_first(ctx, group):
            ok_f, _m = _al_place_flag_for_pin(ctx, net_id, cls, cand_pin)
            if ok_f:
                flag_pin = cand_pin
                break
        if flag_pin is not None:
            scope = set(range(smark, len(ctx.segments)))
            sym = ctx.power_symbols[-1]
            extra = [(float(sym.x), float(sym.y)), ctx.all_pin_tips[flag_pin]]
            # Route all non-connected members to scope/flag copper via multi-pass tree helper.
            ok_t, _ = _al_route_copper_tree(ctx, net_id, group, scope_indices=scope, extra_pool=extra)
            if ok_t:
                return True, []
        del ctx.segments[smark:]
        del ctx.power_symbols[pmark:]
        del ctx.flag_info[imark:]
        mid = len(group) // 2
        for half in (group[:mid], group[mid:]):
            ok_h, eh = run_group(half)
            if not ok_h:
                return False, eh
        return True, []

    for g in groups:
        ok_g, eg = run_group(g)
        if not ok_g:
            return False, eg
    return True, []






def _al_label_candidates(net_id, pin_tip, u_out, text_mode, preferred_length=None):
    """Tier 1 straight along u_out; tier 2 L with first leg strictly along u_out. Never Z.

    Optional `preferred_length` (from opt-in netPolicies `labelLength`) puts that
    straight length first; remaining candidates stay unchanged as fallback.
    """
    out = []
    tip = (float(pin_tip[0]), float(pin_tip[1]))
    ux, uy = float(u_out[0]), float(u_out[1])
    norm = abs(ux) + abs(uy)
    if norm <= 1e-9:
        return out
    u = (ux / norm, uy / norm)
    w_text = float(textmetrics.render_width(net_id))
    row_h = 10.0

    pref_lengths = [float(preferred_length)] if preferred_length is not None else []
    lengths = list(dict.fromkeys(pref_lengths + [
        50.0, 60.0, 40.0, 70.0, 80.0, 90.0, 100.0,
        float(5 * int(math.ceil((w_text + 8.0 - 1e-6) / 5.0))),
    ]))
    for length in lengths:
        end = (round(tip[0] + u[0] * length, 6), round(tip[1] + u[1] * length, 6))
        pts = _al_compress([tip, end])
        if len(pts) != 2:
            continue
        if abs(u[1]) < 1e-6:
            box0 = textmetrics.wire_name_box(pts, net_id)
            if box0 is None:
                continue
            bw = float(box0[2] - box0[0])
            low, high = sorted((float(tip[0]), float(end[0])))
            if high - low < bw - _AL_TOL:
                continue
            bx0 = (high - bw) if u[0] > 0 else low
            box = (bx0, float(box0[1]), bx0 + bw, float(box0[3]))
        else:
            low, high = sorted((float(tip[1]), float(end[1])))
            if high - low < row_h - _AL_TOL:
                continue
            by = (high - row_h) if u[1] > 0 else low
            bx0 = float(end[0]) + 3.0
            box = (bx0, by, bx0 + w_text, by + row_h)
        out.append((pts, (float(end[0]), float(end[1])), tuple(float(v) for v in box)))

    l2_min = float(5 * int(math.ceil((w_text + 8.0 - 1e-6) / 5.0)))
    for d_out in (15.0, 20.0, 30.0, 40.0):
        p1 = (round(tip[0] + u[0] * d_out, 6), round(tip[1] + u[1] * d_out, 6))
        if abs(u[0]) > 0.5:
            for hdir in (1.0, -1.0):
                for l2 in (40.0, 30.0, 50.0, 60.0):
                    p2 = (p1[0], round(p1[1] + hdir * l2, 6))
                    pts = _al_compress([tip, p1, p2])
                    if len(pts) != 3:
                        continue
                    low_y, high_y = sorted((float(p1[1]), float(p2[1])))
                    if high_y - low_y < row_h - _AL_TOL:
                        continue
                    by = (high_y - row_h) if hdir > 0 else low_y
                    bx0 = float(p2[0]) + 3.0
                    box = (bx0, by, bx0 + w_text, by + row_h)
                    out.append((pts, (float(p2[0]), float(p2[1])), tuple(float(v) for v in box)))
        else:
            for hdir in (1.0, -1.0):
                for l2 in list(dict.fromkeys([50.0, 60.0, 40.0, 70.0, 80.0, l2_min])):
                    p2 = (round(p1[0] + hdir * l2, 6), p1[1])
                    pts = _al_compress([tip, p1, p2])
                    if len(pts) != 3:
                        continue
                    box0 = textmetrics.wire_name_box([p1, p2], net_id)
                    if box0 is None:
                        continue
                    bw = float(box0[2] - box0[0])
                    low_x, high_x = sorted((float(p1[0]), float(p2[0])))
                    if high_x - low_x < bw - _AL_TOL:
                        continue
                    bx0 = (high_x - bw) if hdir > 0 else low_x
                    box = (bx0, float(box0[1]), bx0 + bw, float(box0[3]))
                    out.append((pts, (float(p2[0]), float(p2[1])), tuple(float(v) for v in box)))
    return out


def _al_label_reason_kind(problem: str) -> str:
    for needle, kind in (
        ("touches non-own pin", "touches non-own pin"),
        ("overlaps parallel foreign net", "overlaps parallel foreign net"),
        ("touches endpoint of foreign net", "touches endpoint of foreign net"),
        ("crosses keepout", "crosses keepout"),
        ("crosses body of", "crosses body"),
        ("crosses baseline body", "crosses baseline body"),
        ("runs along pin line", "runs along pin line"),
        ("crosses glyph interior", "crosses glyph interior"),
        ("touches foreign flag anchor", "touches foreign flag anchor"),
        ("not strictly orthogonal", "not strictly orthogonal"),
        ("leaves page", "leaves page"),
        ("touches an existing conductor", "touches an existing conductor"),
    ):
        if needle in problem:
            return kind
    return problem[:60]


def _al_stubs_clear_of_same_net(ctx, net_id, key, polys):
    polylines = [list(p) for p in polys]
    flat = [pt for p in polylines for pt in p]
    for k2, t in ctx.all_pin_tips.items():
        if k2 == key or ctx.expected_net_of.get(k2) != net_id:
            continue
        if any(_al_on_polyline(t, p) for p in polylines):
            return False
    for s in ctx.segments:
        if s.net != net_id:
            continue
        for a, b in zip(s.points, s.points[1:]):
            for p in polylines:
                for c, d in zip(p, p[1:]):
                    if _al_seg_intersect(a, b, c, d):
                        return False
    return True


def _al_place_labels_for_net(ctx, net_id, text_mode, round_idx, pin_keys=None, label_length=None):
    keys = list(pin_keys) if pin_keys is not None else _al_net_pin_keys(ctx, net_id)
    used_boxes = [tuple(l.bbox) for l in ctx.labels if l.net == net_id]
    for key in keys:
        tip = ctx.all_pin_tips[key]
        u = _al_pin_out(ctx, key)
        cands = _al_label_candidates(net_id, tip, u, text_mode, preferred_length=label_length)
        if not cands:
            return False, [f"net {net_id}: no label candidate geometry for pin {key}"]
        offset = min(round_idx, len(cands) - 1)
        cands = cands[offset:] + cands[:offset]
        chosen = False
        attempted = 0
        reason_buckets: dict[str, tuple[int, str]] = {}
        for pts, (lx, ly), box in cands[:60]:
            if not _al_on_polyline((lx, ly), pts) or _al_outside(box, ctx.page_box):
                continue
            if any(_al_box_gap(box, ub) < 25.0 - _AL_TOL for ub in used_boxes):
                continue
            if not _al_stubs_clear_of_same_net(ctx, net_id, key, [pts]):
                continue
            label = _AlLayoutLabel(
                net=net_id, text=net_id, bbox=box, x=float(lx), y=float(ly),
                rotation=0.0, part_id=key.partition(".")[0], stub="auto",
                stub_min=0.0, row_model="anchored", text_mode=text_mode,
            )
            lmark, smark = len(ctx.labels), len(ctx.segments)
            ctx.labels.append(label)
            ok_s, sp = _al_commit_segments_tx(ctx, net_id, [pts])
            if ok_s:
                used_boxes.append(box)
                chosen = True
                break
            attempted += 1
            for problem in sp:
                kind = _al_label_reason_kind(problem)
                if kind in reason_buckets:
                    cnt, sample = reason_buckets[kind]
                    reason_buckets[kind] = (cnt + 1, sample)
                else:
                    reason_buckets[kind] = (1, problem)
            del ctx.segments[smark:]
            del ctx.labels[lmark:]
        if not chosen:
            if not reason_buckets:
                return False, [
                    f"net {net_id}: no free label stub/anchor for pin {key}: "
                    f"all {len(cands)} candidates skipped by label box/page geometry pre-checks (attempted={attempted})"
                ]
            ordered = sorted(reason_buckets.items(), key=lambda kv: -kv[1][0])
            summary = " | ".join(
                f"{kind} (x{cnt}): {sample}" for kind, (cnt, sample) in ordered[:4]
            )
            return False, [f"net {net_id}: no free label stub/anchor for pin {key}: {summary}"]
    return True, []


def _al_place_local_label_group_stubs(ctx, net_id, groups, text_mode, exit_pins=None):
    """Place one exit label stub per local-label group as [front stem 20u, tail carrier] segments."""
    used_boxes = [tuple(l.bbox) for l in ctx.labels if l.net == net_id]
    w_text = float(textmetrics.render_width(net_id))
    jobs = []
    for g_idx, gkeys in enumerate(groups):
        if exit_pins is not None and g_idx < len(exit_pins) and exit_pins[g_idx]:
            exit_order = [exit_pins[g_idx]]
        else:
            exit_order = sorted(gkeys, key=lambda k: (ctx.all_pin_tips[k][0], ctx.all_pin_tips[k][1], k))
        placed = False
        last_problems = []
        n_outside = 0
        n_gap = 0
        n_ray = 0
        for exit_key in exit_order:
            tip = ctx.all_pin_tips[exit_key]
            ux, uy = _al_pin_out(ctx, exit_key)
            norm = abs(ux) + abs(uy)
            if norm <= 1e-9:
                continue
            ux, uy = ux / norm, uy / norm
            horizontal = abs(uy) < 1e-6
            tail_lengths = [50.0, 60.0, 40.0, 70.0, 80.0, 90.0]
            for d_front in (20.0, 25.0, 15.0):
                mid = (round(tip[0] + ux * d_front, 6), round(tip[1] + uy * d_front, 6))
                for d_tail in tail_lengths:
                    if horizontal and d_tail < w_text - _AL_TOL:
                        continue
                    if not horizontal and d_tail < 20.0 - _AL_TOL:
                        continue
                    total = d_front + d_tail
                    end = (round(tip[0] + ux * total, 6), round(tip[1] + uy * total, 6))
                    front_poly = _al_compress([tip, mid])
                    tail_poly = _al_compress([mid, end])
                    if len(front_poly) != 2 or len(tail_poly) != 2:
                        continue
                    if horizontal:
                        box0 = textmetrics.wire_name_box(tail_poly, net_id)
                        if box0 is None:
                            continue
                        low, high = sorted((float(mid[0]), float(end[0])))
                        bx0 = (high - w_text) if ux > 0 else low
                        box = (bx0, float(box0[1]), bx0 + w_text, float(box0[3]))
                    else:
                        low, high = sorted((float(mid[1]), float(end[1])))
                        by = (high - 10.0) if uy > 0 else low
                        bx0 = float(end[0]) + 3.0
                        box = (bx0, by, bx0 + w_text, by + 10.0)
                    box = tuple(float(v) for v in box)
                    if _al_outside(box, ctx.page_box):
                        n_outside += 1
                        continue
                    if any(_al_box_gap(box, ub) < 25.0 - _AL_TOL for ub in used_boxes):
                        n_gap += 1
                        continue
                    if not _al_stubs_clear_of_same_net(ctx, net_id, exit_key, [front_poly, tail_poly]):
                        n_ray += 1
                        continue
                    label = _AlLayoutLabel(
                        net=net_id, text=net_id, bbox=box, x=float(end[0]), y=float(end[1]),
                        rotation=0.0, part_id=exit_key.partition(".")[0], stub="auto",
                        stub_min=0.0, row_model="anchored", text_mode=text_mode,
                    )
                    lmark, smark = len(ctx.labels), len(ctx.segments)
                    ctx.labels.append(label)
                    ok_s, sp = _al_commit_segments_tx(ctx, net_id, [front_poly, tail_poly])
                    if ok_s and len(ctx.segments) == smark + 2:
                        used_boxes.append(box)
                        jobs.append({
                            "keys": list(gkeys),
                            "exit_key": exit_key,
                            "front_indices": [smark],
                            "tail_index": smark + 1,
                            "mid": mid,
                            "end": end,
                            "label": label,
                        })
                        placed = True
                        break
                    last_problems = sp
                    del ctx.labels[lmark:]
                    del ctx.segments[smark:]
                if placed:
                    break
            if placed:
                break
        if not placed:
            if last_problems:
                return None, [
                    f"local-label net {net_id} group {g_idx} {list(gkeys)} could not place exit label stub: "
                    + "; ".join(last_problems[:3])
                ]
            return None, [
                f"local-label net {net_id} group {g_idx} {list(gkeys)} could not place exit label stub "
                f"(precheck rejects: outside={n_outside}, boxGap<25={n_gap}, sameNetRay={n_ray}; exit={exit_order[0]})"
            ]
    return jobs, []


def _al_net_component_indices(ctx, net_id, seed_indices):
    all_idx = [i for i, s in enumerate(ctx.segments) if s.net == net_id]
    seen = set(seed_indices)
    stack = list(seed_indices)
    while stack:
        i = stack.pop()
        pi = ctx.segments[i].points
        for j in all_idx:
            if j in seen:
                continue
            pj = ctx.segments[j].points
            if any(_al_on_polyline(p, pj) for p in pi) or any(_al_on_polyline(q, pi) for q in pj):
                seen.add(j)
                stack.append(j)
    return seen


def _al_local_label_job_ok(ctx, net_id, job):
    comp = _al_net_component_indices(ctx, net_id, job["front_indices"])
    labels_in_comp = [
        l for l in ctx.labels
        if l.net == net_id and any(_al_on_polyline((float(l.x), float(l.y)), ctx.segments[i].points) for i in comp)
    ]
    if len(labels_in_comp) != 1 or labels_in_comp[0] is not job["label"]:
        return False, "group component does not carry exactly its own single label"
    for k in job["keys"]:
        tip = ctx.all_pin_tips[k]
        if not any(_al_on_polyline(tip, ctx.segments[i].points) for i in comp):
            return False, f"group pin {k} not connected to its group copper"
    tail_seg = ctx.segments[job["tail_index"]]
    tail_pts = tail_seg.points
    mid, end = job["mid"], job["end"]
    for i in comp:
        if i == job["tail_index"]:
            continue
        pts = ctx.segments[i].points
        if _al_on_polyline(end, pts):
            return False, "label carrier leaf tip touched by extra segment"
        for p in pts:
            if not _al_pt_eq(p, mid) and _al_on_polyline(p, tail_pts):
                return False, "label carrier interior T-touched by copper"
    return True, ""


def _al_route_local_label_groups(ctx, net_id, jobs):
    ctx._ll_tail_guard = [
        (tuple(ctx.segments[j["tail_index"]].points), j["mid"], j["end"])
        for j in jobs
    ]
    try:
        for job in jobs:
            front_scope = set(job["front_indices"])
            ctx._group_seg_start = min(front_scope)
            ok_done = False
            last_err = []
            for attempt in range(3):
                gmark = len(ctx.segments)
                ok_c, p_c = _al_route_copper_tree(
                    ctx, net_id, job["keys"],
                    scope_indices=set(front_scope), seed_offset=attempt,
                )
                if ok_c:
                    ok_j, why_j = _al_local_label_job_ok(ctx, net_id, job)
                    if ok_j:
                        ok_done = True
                        break
                    last_err = [why_j]
                else:
                    last_err = list(p_c or [])
                del ctx.segments[gmark:]
            if not ok_done:
                return False, [
                    f"local-label net {net_id} group {job['keys']} copper failed: " + "; ".join(last_err[:3])
                ]
    finally:
        if hasattr(ctx, "_group_seg_start"):
            delattr(ctx, "_group_seg_start")
        if hasattr(ctx, "_ll_tail_guard"):
            delattr(ctx, "_ll_tail_guard")
    return True, []


def _al_compute_junctions(ctx):
    pts_set = {}
    segs = ctx.segments
    for i, seg in enumerate(segs):
        for p in seg.points:
            for j, other in enumerate(segs):
                if i == j or other.net != seg.net or len(other.points) < 2:
                    continue
                if _al_pt_eq(p, other.points[0]) or _al_pt_eq(p, other.points[-1]):
                    continue
                if _al_on_polyline(p, other.points):
                    key = (round(p[0], 6), round(p[1], 6))
                    pts_set.setdefault(key, key)
    for _net, x, y in ctx.extra_junctions:
        key = (round(float(x), 6), round(float(y), 6))
        pts_set.setdefault(key, key)
    out = []
    for key in sorted(pts_set):
        x, y = key
        net_name = ""
        for seg in segs:
            if _al_on_polyline((x, y), seg.points):
                net_name = seg.net
                break
        out.append(_AlLayoutJunction(net=net_name, x=x, y=y))
    return out


def _al_sanitize_evidence(chk, hard_texts, note_texts):
    metrics, reasons = {}, {}
    if chk is not None:
        for k, v in dict(chk.soft_metrics).items():
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                continue
            metrics[str(k)] = float(v)
        for k, vals in dict(chk.soft_reasons).items():
            if str(k) not in metrics:
                continue
            joined = " | ".join(str(item) for item in vals) if isinstance(vals, (list, tuple)) else str(vals)
            if joined:
                reasons[str(k)] = joined
    return _AlLayoutEvidence(
        checker=_al_rd.CHECKER_NAME, hard_violations=list(hard_texts), grammar_findings=[],
        soft_metrics=metrics, soft_reasons=reasons, notes=list(note_texts),
    )


_AL_HARD_GATE_KINDS = frozenset({
    _al_rd.KIND_NETLIST_PARTITION,
    _al_rd.KIND_NC_PIN_CONNECTED,
    _al_rd.KIND_WIRE_THROUGH_BODY,
    _al_rd.KIND_OUT_OF_PAGE,
    _al_rd.KIND_USER_LOCK_VIOLATED,
})


def _al_gate_violations_split(chk) -> tuple[list, list]:
    """Lightweight terminal gate: only netlist partition, NC, body, page and user-lock kinds refuse."""
    if chk is None:
        return [], []
    refusing, tolerated = [], []
    for item in chk.hard_violations:
        (refusing if item.kind in _AL_HARD_GATE_KINDS else tolerated).append(item)
    return refusing, tolerated


def _al_overlap_area(a, b) -> float:
    if a is None or b is None:
        return 0.0
    dx = min(a[2], b[2]) - max(a[0], b[0])
    dy = min(a[3], b[3]) - max(a[1], b[1])
    return float(dx * dy) if dx > 0.0 and dy > 0.0 else 0.0


def _al_flag_box_conflicts(cand_info, existing_infos, bodies, mode: str, ref_boxes=(), clean_extra: bool = True) -> bool:
    """Soft flag-seat overlap preference; clean adds ref/row and glyph-gap margins; original never rejects."""
    if mode == "original" or not cand_info:
        return False
    glyph, row = cand_info[2], cand_info[3]
    if glyph is not None:
        for _n, _fa, g, _r in existing_infos:
            if g is not None and _al_overlap_area(glyph, g) > 2.0:
                return True
        for body in bodies:
            if body is not None and _al_overlap_area(glyph, body) > 4.0:
                return True
    if mode != "clean":
        return False
    if clean_extra and glyph is not None:
        for _n, _fa, g, _r in existing_infos:
            if g is not None and _al_box_gap(glyph, g) < 3.0:
                return True
    if row is None:
        return False
    for _n, _fa, g, r in existing_infos:
        if r is not None and _al_box_gap(row, r) < 1.0:
            return True
        if g is not None and _al_overlap_area(row, g) > 0.5:
            return True
        if r is not None and glyph is not None and _al_overlap_area(r, glyph) > 0.5:
            return True
    if clean_extra:
        for rb in ref_boxes:
            if rb is not None and _al_box_gap(row, rb) < 4.0:
                return True
    return False


def _al_protected_partition(polylines, protected_pts):
    """Connected components of protected points under vertex-on-span tee semantics."""
    index_of = {}
    nodes = []

    def nid(p):
        key = (round(float(p[0]), 6), round(float(p[1]), 6))
        if key not in index_of:
            index_of[key] = len(nodes)
            nodes.append(key)
        return index_of[key]

    segs = []
    for pts in polylines:
        rpts = [(round(float(p[0]), 6), round(float(p[1]), 6)) for p in pts]
        for a, b in zip(rpts, rpts[1:]):
            if not _al_pt_eq(a, b):
                segs.append((a, b))
    for a, b in segs:
        nid(a)
        nid(b)
    prot_ids = [nid(p) for p in protected_pts]
    parent = list(range(len(nodes)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x, y):
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[ry] = rx

    node_items = list(index_of.items())
    for a, b in segs:
        ia, ib = index_of[a], index_of[b]
        union(ia, ib)
        for q, iq in node_items:
            if iq == ia or iq == ib:
                continue
            if _al_on_seg(q, a, b):
                union(iq, ia)
    groups = {}
    for pos, pid in enumerate(prot_ids):
        groups.setdefault(find(pid), set()).add(pos)
    return {pos: frozenset(groups[find(pid)]) for pos, pid in enumerate(prot_ids)}


def _al_clean_net_segments(ctx, net_id, segs, has_labels):
    polys = [list(s.points) for s in segs]
    protected = set()
    for k in _al_net_pin_keys(ctx, net_id):
        if k in ctx.all_pin_tips:
            protected.add((float(ctx.all_pin_tips[k][0]), float(ctx.all_pin_tips[k][1])))
    for fnet, fa, _g, _r in ctx.flag_info:
        if fnet == net_id and fa is not None:
            protected.add((float(fa[0]), float(fa[1])))
    for item in getattr(ctx, "extra_junctions", ()) or ():
        try:
            jn, jx, jy = item[0], item[1], item[2]
        except Exception:
            continue
        if jn == net_id:
            protected.add((float(jx), float(jy)))
    for l in getattr(ctx, "labels", ()) or ():
        if getattr(l, "net", None) == net_id:
            protected.add((float(l.x), float(l.y)))
    prot_list = sorted({(round(p[0], 6), round(p[1], 6)) for p in protected})
    before_part = _al_protected_partition(polys, prot_list)
    raw_edges = []
    split_pts = set(prot_list)
    for pts in polys:
        rpts = [(round(float(p[0]), 6), round(float(p[1]), 6)) for p in pts]
        split_pts.update(rpts)
        for a, b in zip(rpts, rpts[1:]):
            if _al_pt_eq(a, b):
                continue
            if (abs(a[0] - b[0]) <= _AL_TOL) == (abs(a[1] - b[1]) <= _AL_TOL):
                return segs, 0, False
            raw_edges.append((a, b))
    if not raw_edges:
        return segs, 0, False

    def canon(u, v):
        return (u, v) if u <= v else (v, u)

    sp_list = sorted(split_pts)
    edge_set = set()
    for a, b in raw_edges:
        horizontal = abs(a[1] - b[1]) <= _AL_TOL
        key_idx = 0 if horizontal else 1
        interior = [p for p in sp_list if not _al_pt_eq(p, a) and not _al_pt_eq(p, b) and _al_on_seg(p, a, b)]
        interior.sort(key=lambda p: p[key_idx])
        dedup = []
        for p in [a] + interior + [b]:
            if not dedup or not _al_pt_eq(dedup[-1], p):
                dedup.append(p)
        for u, v in zip(dedup, dedup[1:]):
            if not _al_pt_eq(u, v):
                edge_set.add(canon(u, v))
    if not edge_set:
        return segs, 0, False
    prot_set = set(prot_list)

    def build_adj(edges):
        adj = {}
        for u, v in edges:
            adj.setdefault(u, set()).add(v)
            adj.setdefault(v, set()).add(u)
        return adj

    if not has_labels:
        while True:
            adj = build_adj(edge_set)
            leaves = [p for p, ns in adj.items() if len(ns) == 1 and p not in prot_set]
            if not leaves:
                break
            for p in leaves:
                for nb in (adj.get(p) or ()):
                    edge_set.discard(canon(p, nb))

    while True:
        adj = build_adj(edge_set)
        merged_one = False
        for v in sorted(adj.keys()):
            if v in prot_set or len(adj[v]) != 2:
                continue
            u, w = sorted(adj[v])
            dx1, dy1 = v[0] - u[0], v[1] - u[1]
            dx2, dy2 = w[0] - v[0], w[1] - v[1]
            if abs(dx1 * dy2 - dy1 * dx2) <= 1e-6 and (dx1 * dx2 + dy1 * dy2) > 1e-9:
                edge_set.discard(canon(u, v))
                edge_set.discard(canon(v, w))
                edge_set.add(canon(u, w))
                merged_one = True
                break
        if not merged_one:
            break

    new_edges = sorted(edge_set)
    after_part = _al_protected_partition([[u, v] for u, v in new_edges], prot_list)
    if before_part != after_part:
        return segs, 0, False
    new_segs = [_AlLayoutSegment(net=net_id, points=[u, v]) for u, v in new_edges]
    orig_sub = sum(max(0, len(s.points) - 1) for s in segs)
    return new_segs, max(0, orig_sub - len(new_segs)), True


def _al_finalize_segments_graph(ctx) -> int:
    """Per-net atomic split, dedup, non-anchor tail prune and collinear merge with rollback."""
    snapshot = list(ctx.segments)
    try:
        by_net = {}
        order = []
        for s in ctx.segments:
            if s.net not in by_net:
                by_net[s.net] = []
                order.append(s.net)
            by_net[s.net].append(s)
        label_nets = {l.net for l in getattr(ctx, "labels", ()) or () if getattr(l, "net", None)}
        out = []
        removed_total = 0
        skipped = []
        for n in order:
            ns = by_net[n]
            try:
                cleaned, rem, ok_c = _al_clean_net_segments(ctx, n, ns, n in label_nets)
            except Exception:
                cleaned, rem, ok_c = ns, 0, False
            if ok_c:
                out.extend(cleaned)
                removed_total += rem
            else:
                out.extend(ns)
                skipped.append(n)
        ctx.segments[:] = out
        if removed_total:
            ctx.detour_notes.append(f"segment-clean: removed {removed_total} redundant sub-segments")
        for n in skipped:
            ctx.detour_notes.append(f"segment-clean-skip: {n}")
        return removed_total
    except Exception:
        ctx.segments[:] = snapshot
        return 0


def _al_nudge_text_crossings(ctx) -> int:
    """Bounded shift of internal bridge segments and anchor-fixed leads off text boxes (soft)."""
    snapshot = list(ctx.segments)
    t0 = _al_time.monotonic()
    try:
        tboxes = []
        for t in getattr(ctx, "texts", ()) or ():
            if getattr(t, "kind", None) in ("reference", "value"):
                b = t.bbox
                ib = (b[0] + 1.0, b[1] + 1.0, b[2] - 1.0, b[3] - 1.0)
                if (b[2] - b[0]) >= 2.0 and (b[3] - b[1]) >= 2.0 and ib[2] > ib[0] and ib[3] > ib[1]:
                    tboxes.append(ib)
        for _fnet, _fa, _g, r in getattr(ctx, "flag_info", ()) or ():
            if r is not None:
                tboxes.append(tuple(r))
        if not tboxes:
            return 0

        def poly_crossings(polylines):
            cnt = 0
            for pts in polylines:
                for a, b in zip(pts, pts[1:]):
                    for tb in tboxes:
                        if _al_clip_chord(a, b, tb) > 2.0:
                            cnt += 1
            return cnt

        before_total = poly_crossings([list(s.points) for s in ctx.segments])
        if before_total == 0:
            return 0
        pin_tips_by_net = {}
        for k, tip in ctx.all_pin_tips.items():
            pin_tips_by_net.setdefault(ctx.expected_net_of.get(k), []).append(tip)
        flag_anchors_by_net = {}
        for fnet, fa, _g, _r in ctx.flag_info:
            if fa is not None:
                flag_anchors_by_net.setdefault(fnet, []).append(fa)

        def near_pt(p, targets):
            return any(abs(p[0] - q[0]) <= 0.01 and abs(p[1] - q[1]) <= 0.01 for q in targets)

        examined = 0
        committed = 0
        for idx in range(len(ctx.segments)):
            if examined >= 30 or (_al_time.monotonic() - t0) > 1.0:
                break
            if _al_time.monotonic() > getattr(ctx, "deadline", float("inf")):
                break
            orig_seg = ctx.segments[idx]
            net_id = orig_seg.net
            pts = list(orig_seg.points)
            if len(pts) != 2:
                continue
            a, b = pts[0], pts[1]
            orig_len = math.hypot(b[0] - a[0], b[1] - a[1])
            if orig_len < 20.0 - _AL_TOL:
                continue
            horizontal = abs(a[1] - b[1]) <= _AL_TOL
            if horizontal == (abs(a[0] - b[0]) <= _AL_TOL):
                continue
            anchors = list(pin_tips_by_net.get(net_id, ())) + list(flag_anchors_by_net.get(net_id, ()))
            if near_pt(a, anchors) or near_pt(b, anchors):
                continue
            others = [s for j, s in enumerate(ctx.segments) if j != idx and s.net == net_id]

            def on_remaining(pt):
                for os in others:
                    op = list(os.points)
                    if any(_al_on_seg(pt, c, d) for c, d in zip(op, op[1:])):
                        return True
                    if any(_al_pt_eq(pt, c) for c in op):
                        return True
                return False

            if not (on_remaining(a) and on_remaining(b)):
                continue
            orig_cross = poly_crossings([pts])
            if orig_cross == 0:
                continue
            examined += 1
            prot_pts = [(float(p[0]), float(p[1])) for p in anchors]
            net_before_polys = [list(s.points) for s in ctx.segments if s.net == net_id]
            part_before = _al_protected_partition(net_before_polys, prot_pts)
            done_seg = False
            for delta in (5.0, -5.0, 10.0, -10.0, 15.0, -15.0, 20.0, -20.0):
                if (_al_time.monotonic() - t0) > 1.0 or _al_time.monotonic() > getattr(ctx, "deadline", float("inf")):
                    break
                dx, dy = (0.0, delta) if horizontal else (delta, 0.0)
                ap = (a[0] + dx, a[1] + dy)
                bp = (b[0] + dx, b[1] + dy)
                leg_a = _al_compress([a, (ap[0], a[1]), ap])
                leg_b = _al_compress([b, (bp[0], b[1]), bp])
                chain = _al_compress(list(leg_a) + list(reversed(leg_b)))
                ok_orth = len(chain) >= 2 and all(
                    (abs(p[0] - q[0]) <= _AL_TOL) != (abs(p[1] - q[1]) <= _AL_TOL)
                    for p, q in zip(chain, chain[1:])
                )
                if not ok_orth:
                    continue
                chain_len = sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(chain, chain[1:]))
                if chain_len > orig_len + 20.0 + 1e-6:
                    continue
                new_cross = poly_crossings([chain])
                if new_cross >= orig_cross:
                    continue
                cand_seg = _AlLayoutSegment(net=net_id, points=[tuple(p) for p in chain])
                ctx.segments[idx] = cand_seg
                if ctx.segment_problems(net_id, cand_seg.points):
                    ctx.segments[idx] = orig_seg
                    continue
                net_after_polys = [list(s.points) for s in ctx.segments if s.net == net_id]
                if _al_protected_partition(net_after_polys, prot_pts) != part_before:
                    ctx.segments[idx] = orig_seg
                    continue
                committed += 1
                done_seg = True
                break
            if not done_seg:
                ctx.segments[idx] = orig_seg
        # Phase 2: anchor-fixed lead nudge — one end pinned to a pin tip or flag anchor,
        # the free end landing on remaining same-net copper; purely soft position polish.
        t1 = _al_time.monotonic()
        examined_lead = 0
        lead_committed = 0
        cross_before_leads = poly_crossings([list(s.points) for s in ctx.segments])
        all_tips_flat = [tip for tip in ctx.all_pin_tips.values()]
        all_flags_flat = [fa for _fn, fa, _g, _r in (getattr(ctx, "flag_info", ()) or ()) if fa is not None]
        all_anchors_flat = list(all_tips_flat) + list(all_flags_flat)
        for idx in range(len(ctx.segments)):
            if examined_lead >= 20 or (_al_time.monotonic() - t1) > 0.8:
                break
            if _al_time.monotonic() > getattr(ctx, "deadline", float("inf")):
                break
            orig_seg = ctx.segments[idx]
            net_id = orig_seg.net
            pts = list(orig_seg.points)
            if len(pts) != 2:
                continue
            a, b = pts[0], pts[1]
            orig_len = math.hypot(b[0] - a[0], b[1] - a[1])
            if orig_len < 15.0 - _AL_TOL:
                continue
            horizontal = abs(a[1] - b[1]) <= _AL_TOL
            if horizontal == (abs(a[0] - b[0]) <= _AL_TOL):
                continue
            anchors = list(pin_tips_by_net.get(net_id, ())) + list(flag_anchors_by_net.get(net_id, ()))
            a_anchor = near_pt(a, anchors)
            b_anchor = near_pt(b, anchors)
            if a_anchor == b_anchor:
                continue
            p_fix = a if a_anchor else b
            p_free = b if a_anchor else a
            if near_pt(p_free, all_anchors_flat):
                continue
            others = [s for j, s in enumerate(ctx.segments) if j != idx and s.net == net_id]
            free_grounded = False
            for os in others:
                op = list(os.points)
                if any(_al_on_seg(p_free, c, d) for c, d in zip(op, op[1:])) or any(_al_pt_eq(p_free, c) for c in op):
                    free_grounded = True
                    break
            if not free_grounded:
                continue
            if not any(_al_clip_chord(a, b, tb) > 2.0 for tb in tboxes):
                continue
            examined_lead += 1
            prot_pts = [(float(p[0]), float(p[1])) for p in anchors]
            net_before_polys = [list(s.points) for s in ctx.segments if s.net == net_id]
            part_before = _al_protected_partition(net_before_polys, prot_pts)
            total_before_seg = poly_crossings([list(s.points) for s in ctx.segments])

            is_pin_fix = near_pt(p_fix, pin_tips_by_net.get(net_id, ()))
            u_out = None
            own_flag_idx = None
            if is_pin_fix:
                pin_key = None
                for key in _al_net_pin_keys(ctx, net_id):
                    if _al_pt_eq(ctx.all_pin_tips.get(key), p_fix):
                        pin_key = key
                        break
                if pin_key is None:
                    continue
                u_out = _al_pin_out(ctx, pin_key)
                ux, uy = float(u_out[0]), float(u_out[1])
                if abs(ux) <= _AL_TOL and abs(uy) <= _AL_TOL:
                    continue
                u_out = (ux, uy)
            else:
                for fi, (fnet, fa, _g, _r) in enumerate(getattr(ctx, "flag_info", ()) or ()):
                    if fnet == net_id and fa is not None and near_pt(fa, [p_fix]):
                        own_flag_idx = fi
                        break
                if own_flag_idx is None:
                    continue

            accepted_lead = False
            for delta in (5.0, -5.0, 10.0, -10.0, 15.0, -15.0, 20.0, -20.0):
                if (_al_time.monotonic() - t1) > 0.8 or _al_time.monotonic() > getattr(ctx, "deadline", float("inf")):
                    break
                pf = (p_free[0], p_free[1] + delta) if horizontal else (p_free[0] + delta, p_free[1])
                raw_cands = []
                manhattan = abs(pf[0] - p_fix[0]) + abs(pf[1] - p_fix[1])
                if u_out is not None:
                    ux, uy = u_out
                    for l0 in (10.0, 15.0, 20.0, 22.0, 25.0):
                        sx, sy = p_fix[0] + ux * l0, p_fix[1] + uy * l0
                        raw_cands.append((pf, [p_fix, (sx, sy), (sx, pf[1]), pf]))
                        raw_cands.append((pf, [p_fix, (sx, sy), (pf[0], sy), pf]))
                        raw_cands.append((pf, [p_fix, (sx, sy), pf]))
                        # Dogleg returning to P_free itself so the original copper junction stays on the path
                        raw_cands.append((p_free, [p_fix, (sx, sy), (sx, pf[1]), pf, p_free]))
                    raw_cands.append((p_free, [p_fix, (pf[0], p_fix[1]), pf, p_free]))
                else:
                    raw_cands.append((pf, [p_fix, (pf[0], p_fix[1]), pf]))
                    raw_cands.append((pf, [p_fix, (p_fix[0], pf[1]), pf]))
                    raw_cands.append((pf, [p_fix, pf]))
                    raw_cands.append((p_free, [p_fix, (pf[0], p_fix[1]), pf, p_free]))
                    raw_cands.append((p_free, [p_fix, (p_fix[0], pf[1]), pf, p_free]))
                shaped = []
                seen_keys = set()
                for _target, rc in raw_cands:
                    comp = _al_compress([(float(px), float(py)) for px, py in rc])
                    if len(comp) < 2:
                        continue
                    if not all(
                        (abs(p[0] - q[0]) <= _AL_TOL) != (abs(p[1] - q[1]) <= _AL_TOL)
                        for p, q in zip(comp, comp[1:])
                    ):
                        continue
                    clen = sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(comp, comp[1:]))
                    if clen > manhattan + 20.0 + 1e-6:
                        continue
                    key_c = tuple((round(p[0], 4), round(p[1], 4)) for p in comp)
                    if key_c in seen_keys:
                        continue
                    seen_keys.add(key_c)
                    shaped.append((len(comp), clen, comp))
                shaped.sort(key=lambda item: (item[0], item[1]))
                for _np, _clen, comp in shaped:
                    if (_al_time.monotonic() - t1) > 0.8 or _al_time.monotonic() > getattr(ctx, "deadline", float("inf")):
                        break
                    cand_seg = _AlLayoutSegment(net=net_id, points=[(float(px), float(py)) for px, py in comp])
                    ctx.segments[idx] = cand_seg
                    try:
                        probs = ctx.segment_problems(net_id, cand_seg.points, own_flag_index=own_flag_idx)
                    except Exception:
                        probs = ["segment_problems error"]
                    if probs:
                        ctx.segments[idx] = orig_seg
                        continue
                    net_after_polys = [list(s.points) for s in ctx.segments if s.net == net_id]
                    if _al_protected_partition(net_after_polys, prot_pts) != part_before:
                        ctx.segments[idx] = orig_seg
                        continue
                    total_after = poly_crossings([list(s.points) for s in ctx.segments])
                    if total_after >= total_before_seg:
                        ctx.segments[idx] = orig_seg
                        continue
                    lead_committed += 1
                    accepted_lead = True
                    break
                if accepted_lead:
                    break
            if not accepted_lead:
                ctx.segments[idx] = orig_seg
        cross_after_leads = poly_crossings([list(s.points) for s in ctx.segments])
        lead_reduced = max(0, cross_before_leads - cross_after_leads)

        _al_finalize_segments_graph(ctx)
        final_cross = poly_crossings([list(s.points) for s in ctx.segments])
        if final_cross > before_total:
            ctx.segments[:] = snapshot
            return 0
        reduced = before_total - final_cross
        if reduced > 0 or committed > 0 or lead_committed > 0:
            ctx.detour_notes.append(f"text-nudge: reduced {reduced} text crossings")
        if lead_reduced > 0 or lead_committed > 0:
            ctx.detour_notes.append(f"lead-nudge: reduced {lead_reduced} text crossings")
        return reduced
    except Exception:
        ctx.segments[:] = snapshot
        return 0

def _al_build_layout(ctx, circuit, presentation, profiles, notes, page_box, keepouts):
    try:
        _al_finalize_segments_graph(ctx)
    except Exception:
        pass
    try:
        _al_nudge_text_crossings(ctx)
    except Exception:
        pass
    parts = []
    for g in sorted(ctx.part_geoms, key=lambda item: item["part_id"]):
        prof = profiles[g["symbol_ref"]]
        parts.append(_AlLayoutPart(
            part_id=g["part_id"], symbol_ref=g["symbol_ref"],
            symbol_hash=prof.geometry_hash(), x=g["x"], y=g["y"],
            rotation=g["rotation"], mirror=g["mirror"],
            reference=g["part_id"], value_visible=g["value_visible"],
        ))
    all_notes = list(dict.fromkeys(list(notes) + list(getattr(ctx, "detour_notes", ())) + [
        "agent-adjusted layout: agent declared part seats and net policies; engine placed guarded flags and copper"
    ]))
    layout = _AlLayoutPlan(
        source=_AlLayoutSource(circuit_sha256=circuit.sha256(), presentation_sha256=presentation.sha256()),
        route=_AL_ROUTE, route_declared=True, parts=parts, segments=list(ctx.segments),
        junctions=_al_compute_junctions(ctx), labels=list(ctx.labels),
        power_symbols=list(ctx.power_symbols), texts=list(ctx.texts), notes=all_notes,
    )
    chk = None
    try:
        chk = _al_rd.check(layout, circuit, presentation, dict(profiles), page_box=page_box, keepouts=keepouts)
        refusing, tolerated = _al_gate_violations_split(chk)
        hard = [v.render() for v in refusing]
        if tolerated:
            tolerated_notes = [f"soft: {v.render()}" for v in tolerated]
            layout.notes = list(layout.notes) + tolerated_notes
            all_notes = list(all_notes) + tolerated_notes
    except Exception as exc:
        hard = [f"readability.check raised {type(exc).__name__}: {exc}"]
    layout.evidence = _al_sanitize_evidence(chk, hard, all_notes)
    return layout, chk


def _plan_agent_adjusted_layout_once(
    proposal: Mapping[str, Any],
    circuit: CircuitSpec,
    presentation: PresentationSpec,
    profiles: Mapping[str, SymbolProfile],
    *,
    page_box: tuple[float, float, float, float] | None = None,
    keepouts: Sequence[tuple[float, float, float, float]] = (),
    baseline_geometry: Mapping[str, Any] | None = None,
    search_radius: float = 80.0,
    flag_clean_extra: bool = True,
) -> AgentAdjustedLayoutResult:
    """Plan a full-circuit agent-adjusted LayoutPlan gated only by electrical/physical bottom lines.

    Raises AgentAdjustedLayoutError for invalid proposal JSON/schema; geometry,
    routing and gate refusals return ok=False with a stable refusal_reason.
    """
    by_id, rail_mode, cluster_radius, policies, local_groups, local_exit_pins, label_lengths = _al_validate_proposal(proposal, circuit, presentation)
    pb = tuple(float(v) for v in page_box) if page_box is not None else None
    keeps = tuple(tuple(float(v) for v in k) for k in keepouts)
    deadline = _al_time.monotonic() + _AL_TIME_BUDGET
    rail_nets = {net.id for net in circuit.nets if _al_is_rail(net)}
    net_cls = {net.id: net.cls for net in circuit.nets}
    last_result = None
    native_pref = "native" if getattr(presentation, "text_placement", "") == "native-attr" else ""

    t_start = _al_time.monotonic()
    for round_idx in range(1):
        if _al_time.monotonic() > deadline:
            return AgentAdjustedLayoutResult(
                ok=False, layout=last_result.layout if last_result else None,
                problems=(last_result.problems if last_result else []) or ["layout time budget exceeded"],
                adjustments=last_result.adjustments if last_result else [],
                refusal_reason="time_budget_exceeded",
            )
        ctx = _AlContext(circuit, presentation, dict(profiles), pb, keeps, baseline_geometry)
        ctx.flag_clean_extra = flag_clean_extra
        ctx.deadline = t_start + 35.0
        problems, adjustments, extra_notes = _al_place_parts(
            by_id, circuit, presentation, dict(profiles), ctx, search_radius
        )
        if problems:
            return AgentAdjustedLayoutResult(
                ok=False, layout=None, problems=problems, adjustments=adjustments,
                refusal_reason="unsat_placement",
            )
        for g in ctx.part_geoms:
            ctx.texts.extend(_al_layout_texts_for(g))
        base_notes = list(adjustments) + list(extra_notes)

        rail_failed = False
        for net_id in sorted(rail_nets):
            if _al_time.monotonic() > deadline:
                break
            keys = _al_net_pin_keys(ctx, net_id)
            cls = net_cls.get(net_id, "gnd")
            if rail_mode == "cluster-flags":
                ok_r, p_r = _al_place_cluster_for_net(ctx, net_id, cls, keys, cluster_radius)
            else:
                p_r, ok_r = [], True
                for key in _al_dense_first(ctx, keys):
                    ok_f, msg_f = _al_place_flag_for_pin(ctx, net_id, cls, key)
                    if not ok_f:
                        ok_r, p_r = False, [msg_f]
                        break
            if not ok_r:
                layout_diag, _ = _al_build_layout(ctx, circuit, presentation, dict(profiles), base_notes, pb, keeps)
                last_result = AgentAdjustedLayoutResult(
                    ok=False, layout=layout_diag,
                    problems=[f"rail {net_id} unroutable: {p}" for p in (p_r or ["flag placement failed"])],
                    adjustments=adjustments, notes=base_notes, refusal_reason="unroutable_net",
                )
                rail_failed = True
                break
        if rail_failed:
            continue

        label_net_ids = sorted(
            net.id for net in circuit.nets
            if net.id not in rail_nets and policies.get(net.id, "copper") == "label"
        )
        text_mode = native_pref if round_idx < 2 else ("native" if native_pref != "native" else "")
        label_failed = False
        for net_id in label_net_ids:
            ok_l, p_l = _al_place_labels_for_net(ctx, net_id, text_mode, round_idx, label_length=label_lengths.get(net_id))
            if not ok_l:
                layout_diag, _ = _al_build_layout(ctx, circuit, presentation, dict(profiles), base_notes, pb, keeps)
                last_result = AgentAdjustedLayoutResult(
                    ok=False, layout=layout_diag, problems=p_l,
                    adjustments=adjustments, notes=base_notes, refusal_reason="unroutable_net",
                )
                label_failed = True
                break
        local_jobs_by_net = {}
        if not label_failed:
            for net_id in sorted(local_groups):
                if _al_time.monotonic() > deadline:
                    label_failed = True
                    last_result = AgentAdjustedLayoutResult(
                        ok=False, layout=None, problems=[f"round {round_idx} local-label deadline before {net_id}"],
                        adjustments=adjustments, notes=base_notes, refusal_reason="unroutable_net",
                    )
                    break
                lmark_all, smark_all = len(ctx.labels), len(ctx.segments)
                jobs, p_ll = _al_place_local_label_group_stubs(ctx, net_id, local_groups[net_id], text_mode, exit_pins=local_exit_pins.get(net_id))
                if p_ll:
                    del ctx.labels[lmark_all:]
                    del ctx.segments[smark_all:]
                    layout_diag, _ = _al_build_layout(ctx, circuit, presentation, dict(profiles), base_notes, pb, keeps)
                    last_result = AgentAdjustedLayoutResult(
                        ok=False, layout=layout_diag, problems=p_ll,
                        adjustments=adjustments, notes=base_notes, refusal_reason="unroutable_net",
                    )
                    label_failed = True
                    break
                local_jobs_by_net[net_id] = jobs
        if label_failed:
            continue

        copper_failed = False
        for net_id in sorted(local_jobs_by_net):
            ok_g, p_g = _al_route_local_label_groups(ctx, net_id, local_jobs_by_net[net_id])
            if not ok_g:
                layout_diag, _ = _al_build_layout(ctx, circuit, presentation, dict(profiles), base_notes, pb, keeps)
                last_result = AgentAdjustedLayoutResult(
                    ok=False, layout=layout_diag, problems=p_g,
                    adjustments=adjustments, notes=base_notes, refusal_reason="unroutable_net",
                )
                copper_failed = True
                break
        if copper_failed:
            continue

        copper_nets = [n for n in circuit.nets if n.id not in rail_nets and policies.get(n.id, "copper") == "copper"]
        def net_span(n):
            pts = [ctx.all_pin_tips[k] for k in _al_net_pin_keys(ctx, n.id) if k in ctx.all_pin_tips]
            if not pts:
                return 0.0
            return (max(p[0] for p in pts) - min(p[0] for p in pts)) + (max(p[1] for p in pts) - min(p[1] for p in pts))
        copper_ordered = sorted(copper_nets, key=lambda n: (net_span(n), n.id))
        if copper_ordered:
            shift = round_idx % len(copper_ordered)
            copper_ordered = copper_ordered[shift:] + copper_ordered[:shift]
        for net in copper_ordered:
            if _al_time.monotonic() > ctx.deadline:
                copper_failed = True
                last_result = AgentAdjustedLayoutResult(
                    ok=False, layout=None, problems=[f"round {round_idx} copper deadline reached at net {net.id}"],
                    adjustments=adjustments, notes=base_notes, refusal_reason="unroutable_net",
                )
                break
            net_id = net.id
            keys = _al_net_pin_keys(ctx, net_id)
            ok_c, p_c = _al_route_copper_tree(ctx, net_id, keys, seed_offset=round_idx, last_resort=(round_idx == 2))
            if not ok_c:
                layout_diag, _ = _al_build_layout(ctx, circuit, presentation, dict(profiles), base_notes, pb, keeps)
                last_result = AgentAdjustedLayoutResult(
                    ok=False, layout=layout_diag, problems=p_c or [f"net {net_id} copper unroutable"],
                    adjustments=adjustments, notes=base_notes, refusal_reason="unroutable_net",
                )
                copper_failed = True
                break

        if copper_failed:
            continue

        layout, chk = _al_build_layout(ctx, circuit, presentation, dict(profiles), base_notes, pb, keeps)
        np_probs = _al_net_name_problems(layout)
        from ..core.layoutplan import label_wire_indices as _al_label_wire_indices
        leaked = sorted(rail_nets & {
            layout.segments[i].net for i in _al_label_wire_indices(layout)
            if 0 <= i < len(layout.segments)
        })
        rail_label_leak = f"rail net(s) {leaked} appeared on label wires (S-16)" if leaked else ""
        hard_list = [v.render() for v in _al_gate_violations_split(chk)[0]] if chk is not None else list(layout.evidence.hard_violations)
        if chk is not None and not hard_list and not np_probs and not rail_label_leak:
            return AgentAdjustedLayoutResult(
                ok=True, layout=layout, problems=[], adjustments=adjustments,
                notes=list(layout.notes), refusal_reason="",
            )
        all_probs = list(hard_list) + list(np_probs)
        if rail_label_leak:
            all_probs.append(rail_label_leak)
        if not all_probs:
            all_probs = ["offline electrical/physical gate did not accept candidate"]
        reason = "readability_refused" if hard_list else ("net_name_refused" if np_probs else "rail_label_leak")
        last_result = AgentAdjustedLayoutResult(
            ok=False, layout=layout, problems=list(dict.fromkeys(all_probs)),
            adjustments=adjustments, notes=list(layout.notes), refusal_reason=reason,
        )

    return last_result or AgentAdjustedLayoutResult(
        ok=False, problems=["planning produced no candidate"], refusal_reason="unroutable_net",
    )


def plan_agent_adjusted_layout(
    proposal: Mapping[str, Any],
    circuit: CircuitSpec,
    presentation: PresentationSpec,
    profiles: Mapping[str, SymbolProfile],
    *,
    page_box: tuple[float, float, float, float] | None = None,
    keepouts: Sequence[tuple[float, float, float, float]] = (),
    baseline_geometry: Mapping[str, Any] | None = None,
    search_radius: float = 80.0,
) -> AgentAdjustedLayoutResult:
    """Plan a full-circuit agent-adjusted LayoutPlan; LW8 clean soft margins fall back once on refusal.

    Raises AgentAdjustedLayoutError for invalid proposal JSON/schema; geometry,
    routing and gate refusals return ok=False with a stable refusal_reason.
    """
    first = _plan_agent_adjusted_layout_once(
        proposal, circuit, presentation, profiles,
        page_box=page_box, keepouts=keepouts, baseline_geometry=baseline_geometry,
        search_radius=search_radius, flag_clean_extra=False,
    )
    return first
    # Soft flag preferences must never cause a new refusal: rerun once with pre-LW8
    # clean margins (glyph_only/original passes are unchanged either way) and a fresh budget.
    second = _plan_agent_adjusted_layout_once(
        proposal, circuit, presentation, profiles,
        page_box=page_box, keepouts=keepouts, baseline_geometry=baseline_geometry,
        search_radius=search_radius, flag_clean_extra=False,
    )
    if second.ok and second.layout is not None:
        note = "flag-clean-soft fallback: legacy clean flag margins used after tightened-clean refusal"
        second.layout.notes = list(second.layout.notes) + [note]
        second.notes = list(second.layout.notes)
        if getattr(second.layout, "evidence", None) is not None:
            second.layout.evidence.notes = list(getattr(second.layout.evidence, "notes", []) or []) + [note]
        return second
    return first
