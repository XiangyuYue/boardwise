"""`draw-module`: landing a compiled drawing on a page (054 stage C1).

The step the drawing compiler cannot take on its own. `compile()` (053 stage B)
produces a `LayoutPlan` **offline**: which symbol, at which pose, at which point,
with which wires — but no designators (a CircuitSpec id is not a number), no
library device (a symbol ref is not an orderable part), and no page. This module
supplies exactly those three, offline and pure, and hands the result to the
contract `boardwise edit` already uses: a `ChangePlan` of kind ``draw-module``.

Four decisions, each with a reason that is a measurement rather than a taste:

* **A designator is allocated from the page's *and* the project's pool.** Measured
  on 2026-09-25 (036b): the host honours a requested ``R2`` only when nothing in
  the *project* has it, and it renames the part **mid-run** when it does not — the
  plan's own postconditions then stop holding and a correct circuit is reported as
  `verification_disagrees`. So :func:`module_plan` allocates from
  `addcomponent.designator_pool` (page ∪ export) and apply re-checks that the
  numbers are still free.
* **The plan's expected pins are *offsets*, not page points.** The editor's own
  pin reading is the acceptance's third protection ("放置后回读实际引脚位置与 plan
  期望比对，不相信 API 返回值"), and an offset is the thing the plan and the placed
  part can be compared on without assuming the editor landed the part exactly
  where it was asked to. The tolerance is half a lattice step.
* **The profile geometry table is a guard, not a comment.** A plan is compiled
  against `SymbolProfile` geometry; if the library's geometry changed underneath
  it, every pin tip moves and no read-back can tell that from a routing bug. The
  plan therefore carries ``symbolRef -> geometry_hash`` and apply recomputes it
  **before** the first write (:func:`library_problems`).
* **A net label the host cannot place is a declared downgrade.** `place_netlabel`
  is measured unusable on this host (029), so a label the plan drew becomes a
  wire-carried net name and :func:`module_plan` says so in
  ``change.downgrades``. Silently dropping it would be a plan whose drawing is not
  the drawing that was authorised.

Nothing here talks to the bridge. The geometry and netlist shapes it reads are
`sch.geometry` / `sch.netlist` dumps the CLI fetches; the shapes it *writes* are
the ones 029/036/037 measured.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from ..core.changeplan import (
    DRAW_FLAG_GROUND,
    DRAW_FLAG_POWER,
    DRAW_GRID,
    DRAW_MODULE_KIND,
    DRAW_VALUE_KEY,
    ChangePlan,
    PlanAttributeMove,
    PlanChange,
    PlanDrawBaseline,
    PlanDrawFlag,
    PlanDrawPart,
    PlanDrawPin,
    PlanDrawWire,
    PlanIsland,
    PlanSource,
    PlanTarget,
    resolve_on_page,
)
from ..core.archipelago import ArchipelagoError, validate_archipelago_plan
from ..core.circuitspec import CircuitSpec
from ..core.geometry import transform_point
from ..core import textmetrics
from ..core.layoutplan import (
    DOWNGRADE_NOTE_PREFIX,
    ROUTE_AUTOMATIC,
    TEXT_MODE_NATIVE,
    TEXT_MODE_NATIVE_HIDDEN,
    LayoutPart,
    LayoutPlan,
    LayoutText,
    label_wire_indices,
)
from ..core.model import is_ground_net
from ..core.presentationspec import PresentationSpec, TEXT_PLACEMENT_NATIVE
from ..core.symbolprofile import (
    FLAG_GLYPH_KIND_GND, POSE_ROTATIONS, SymbolProfile, SymbolPose, flag_glyph_box,
    flag_glyph_kind, pose_box, role_siblings,
)
from . import addcomponent
#: 534 — one ruler for the two gates. `SOFT_FLOOR_TEXT_GAP` is S-21's number,
#: owned by `readability` (the gate that judges the finished page); the stub
#: chooser says the same thing while there is still a choice to make, so a plan
#: does not hand the page a row the page's own gate would refuse. Imported, not
#: copied: two numbers that must stay equal must be one number. No cycle —
#: `readability` imports `core` only, and `drawcompiler` already imports it.
from .readability import SOFT_FLOOR_TEXT_GAP

#: 534 r25 — the least clear space between a label's name row and **another
#: label's** row, as opposed to :data:`SOFT_FLOOR_TEXT_GAP` next to it.
#:
#: S-21's two units are measured between two **statements**: different notes on
#: the paper, which must not run together. Two net names stacked in one column
#: are not two statements — they are adjacent **rows of one table**, read row by
#: row, and the host leaves exactly one unit there itself: a 10-unit anchor pitch
#: with the measured 9-unit name row it draws (`net RXD (591,735.5)-(615,744.5)`
#: about its anchor at `y = 740`). One unit is the floor that reads; treating the
#: host's own table spacing as a violation would say the page failed to draw
#: something it draws everywhere. Everything else (a conductor, a part's own
#: text row, a flag's name) keeps S-21's number.
LABEL_ROW_FLOOR = 1.0

#: The two spellings :func:`_row_clearance`'s ``taken`` entries use for *another
#: label's* row — the plan's netlabel reservation (:func:`_hard_ink_boxes`) and
#: the row a stub already printed (``built.label_stub_rows``). Kept together, and
#: matched by prefix, because these are the only paths that write them and a
#: floor that applies to "a label row" must not fire on "a wire's name row".
_LABEL_ROW_PREFIXES: tuple[str, ...] = (
    "the layout label box of net ",
    "the horizontal name row of the ",
    "the vertical name row of the ",
)

__all__ = [
    "CENSUS_CLEARANCE",
    "CENSUS_FALLBACK_HALF",
    "DRAWING_SECTIONS",
    "DRAWING_SECTION_NOUNS",
    "GEOMETRY_SECTIONS",
    "DiscardSelection",
    "DrawPlanError",
    "HALF_GRID",
    "LABEL_STUB_LENGTH",
    "SOURCE_BASIS",
    "agent_direct_plan",
    "all_satisfied",
    "canvas_census",
    "census_changes",
    "census_digest",
    "census_items",
    "census_keepouts",
    "census_phrase",
    "discard_selection",
    "designator_problems",
    "drawing_section_counts",
    "expected_pin_points",
    "flag_kind",
    "guard_problems",
    "is_label_wire",
    "islands_from_circuit",
    "label_wire_nets",
    "library_problems",
    "live_islands",
    "live_partitions",
    "module_plan",
    "named_wire_nets",
    "net_name_problems",
    "netlabel_items",
    "page_is_not_empty",
    "page_phrase",
    "plan_pins",
    "planned_net_names",
    "placement_problems",
    "posed_pin_offsets",
    "postcondition_problems",
    "primitive_fingerprint",
    "profile_table",
    "source_digest",
    "validate_layout_partition",
    "validate_layout_parts",
    "value_problems",
]

#: The deviation a pin read-back may show and still be the plan's pin: half a
#: lattice step (054 §一 protection 3 says "容差半格"). The lattice is 029's and
#: the compiler's 5 units (`addcomponent.LANDING_GRID`), so this is 2.5.
HALF_GRID = DRAW_GRID / 2.0

#: The rail-flag convention 053B's compiler writes with
#: (`drawcompiler.CompileBudget.gnd_flag` / `.power_flag_prefix`, whose defaults
#: these are). Read here rather than imported from the compiler because a plan is
#: applied against the symbols it carries, not against whatever the compiler's
#: defaults are on the day of the run — see :func:`flag_kind`.
FLAG_SYMBOL_GROUND = "PWR-GND"
FLAG_SYMBOL_POWER_PREFIX = "PWR-"

#: How long the named stub is that stands in for a label this host cannot place
#: (057 sec.4): two lattice steps out of the label's anchor, towards its text box,
#: so it stays inside the room the compiler reserved for the label. Drawn where no
#: planned wire of the net already reaches the anchor — always on the page path, and
#: on a single-module plan for a net that has a name and no conductor at all (145d:
#: GATE/VFB_NF's shape). See :func:`module_plan`'s ``label_stubs``.
LABEL_STUB_LENGTH = 2 * DRAW_GRID

#: 534C: a ``stub="straight"`` label leaves its pin by the uniform minimum.
#: 536: raised from 40 to 60 on the measured shape 岳 sent on 2026-11-01 — the
#: host prints a net label's row **centred on the stub**, so a 40-unit stub
#: leaves only 4 units between the row's end and the pin's own number in the
#: tip-to-body band, and the page reads as `RI14`. At 60 the row ends 14 units
#: short of the number, which is the reference board's own spacing.
#: 537: it is a *default* again (40) — the 60-unit spacing is the drawing's
#: statement, not the compiler's, so the next batch carries it as
#: `labelPolicy.stubMin`.  The landed page that measured the improvement
#: (`evidence/534g/`) was drawn with 60; the tests that pin the ladder's first
#: rung stay at 40 until the key exists.
LABEL_STUB_MIN = 8 * DRAW_GRID

#: 053J: the step from the ladder's head to the **second column**'s rung — the
#: deeper stand-off a pin takes when its neighbour already owns the head's x
#: band. Twelve lattice steps (40 -> 100 at the 40 floor this batch measured),
#: wider than a two-character name plus its gap, so two adjacent rows print in
#: two visibly different bands instead of one wall of text. It is a pitch, not a
#: length: the rung is the head plus this, and the two-column lead is offered
#: only at :data:`LABEL_STUB_MIN` (40) — a document that states any other floor
#: keeps its old ladder, because no page has measured that a deeper column helps
#: there.
LABEL_STUB_COLUMN_PITCH = 12 * DRAW_GRID

LABEL_STUB_LENGTHS_STRAIGHT: tuple[float, ...] = (
    8 * DRAW_GRID, 10 * DRAW_GRID, 12 * DRAW_GRID,
    16 * DRAW_GRID, 20 * DRAW_GRID, 24 * DRAW_GRID,
    32 * DRAW_GRID, 40 * DRAW_GRID, 48 * DRAW_GRID,
)

#: The lengths a stub's far end is tried at, in order (099d): the preferred one
#: first (:data:`LABEL_STUB_LENGTH`, or the text box's own reach when that is
#: shorter — the rung 057 measured), then the lattice rungs a blocked stub steps
#: back to or out along before the drawing is refused.
LABEL_STUB_LENGTHS: tuple[float, ...] = (
    2 * DRAW_GRID, DRAW_GRID, 3 * DRAW_GRID, 4 * DRAW_GRID, 6 * DRAW_GRID,
    8 * DRAW_GRID,
)

#: The words a planned wire's ``purpose`` carries when the wire **is** the
#: drawing's label for its net — the marker :func:`label_wire_nets` reads.
#:
#: It is a marker on the wire rather than a field of its own because the plan's
#: ``purpose`` slot is exactly "why this conductor is here", and this is the
#: strongest answer a conductor can give: on this host a label has no primitive of
#: its own (`sch.place_netlabel` is measured unusable, 029), so the name is
#: carried by the wire and the wire *is* the label.  Two spellings, because 057's
#: stub and an island's boundary label are written by two different places and
#: both are labels; both contain the first word, which is why one marker covers
#: them.
LABEL_WIRE_PURPOSES: tuple[str, ...] = (
    "name stub",              # 057 sec.4 / 520f: the stub that stands in for a label
    "the wire that carries this net's label",  # 530D: an island's boundary label
)

#: 543I: the lengths a `native` carrier that is shorter than its own printed row
#: is grown to, in lattice order. The same ladder a 534 straight stub walks
#: (:data:`LABEL_STUB_LENGTHS_STRAIGHT`), so a grown carrier is the length this
#: compiler already draws for a name: the first rung that covers the row plus
#: :data:`~boardwise.engines.drawcompiler.TEXT_GAP` is 40 on the measured P32
#: `A6`/`A7` shape (5-unit lead, 14-unit row).
NATIVE_CARRIER_LENGTHS: tuple[float, ...] = LABEL_STUB_LENGTHS_STRAIGHT

#: The four runs a stub can leave its anchor along, before the preferred one.
_LABEL_STUB_DIRECTIONS: tuple[tuple[float, float], ...] = (
    (1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0),
)

#: The perpendicular steps a **bent** stub is tried at (099f), before the same
#: length ladder runs out along the label's own side. A straight run is blocked
#: when a foreign conductor sits one lattice step from the pin — 099e's RXD: the
#: V3 route's corner (285,720) hugged the pin tip at (290,720) for its whole
#: outward run — and the shape that gets out of there is the one a human draws:
#: **one step aside, then out to where the label's box is** (069 sec.10's flag
#: lead shape). Tried after every straight rung, so a drawing that had a clear
#: straight stub keeps it to the byte.
LABEL_STUB_STEPS: tuple[float, ...] = (DRAW_GRID, 2 * DRAW_GRID)


@dataclass(frozen=True)
class _StubRun:
    """One candidate run for a label's name stub (099d straight, 099f bent).

    ``points`` is the polyline the stub would be drawn as, anchor first; ``side``
    is the direction of its last leg (the label's own side), ``shape`` spells the
    rung out for the refusal text ("left 10" / "up 5 then left 10") and
    ``family`` is the coarser name one refusal line is written per ("straight
    left" / "bent up then left") — a refusal lists one line per family, not one
    per length rung.
    """

    points: tuple[tuple[float, float], ...]
    side: tuple[float, float]
    shape: str
    family: str

#: What the plan's ``source.inputSha256`` is a digest **of**. Spelled out because
#: a digest whose basis is not written down is a number nobody can reproduce.
SOURCE_BASIS = (
    "sha256 of the canonical JSON {circuitSha256, presentationSha256, "
    "layoutSha256, candidate, profiles} — every input this drawing was built "
    "from, in one string"
)


class DrawPlanError(ValueError):
    """The drawing cannot become an executable plan.

    One class for every way in: the CLI turns it into exit 5 with the message
    printed, and each message names what is missing and what would fix it —
    "cannot draw" alone sends the reader back to the specs with nothing to
    compare against.
    """


# --------------------------------------------------------------------- inputs


def load_library(path: str | Path) -> dict[str, SymbolProfile]:
    """Read a 054 library document: the `SymbolProfile`s a drawing is compiled with.

    Three shapes, because the three are the ones that exist on this machine and
    inventing a fourth would mean forcing an export through a conversion:

    * ``{"profiles": [<SymbolProfile>, …]}`` — the document this batch defines
      and `docs/architecture.md` describes;
    * a bare list of profiles (a dump of a library read);
    * a mapping ``symbolRef -> <SymbolProfile>``, where the key is allowed to
      supply ``symbolRef`` when the profile itself omits it.

    Every profile goes through `SymbolProfile.from_dict`, so the schema's own
    refusals (a pose outside the finite set, two pins on one tip, an unknown key)
    are the reader's refusals — the same ones the compiler would raise, at the
    same place, rather than a second validator written here.
    """
    source = Path(path)
    try:
        text = source.read_text(encoding="utf-8")
    except OSError as exc:
        raise DrawPlanError(f"{source}: cannot be read ({exc})") from exc
    try:
        payload = json.loads(text)
    except ValueError as exc:
        raise DrawPlanError(f"{source}: is not JSON ({exc})") from exc
    entries: list[tuple[str, Any]]
    if isinstance(payload, dict) and "profiles" in payload:
        raw = payload["profiles"]
        if not isinstance(raw, list) or not raw:
            raise DrawPlanError(
                f"{source}: profiles must be a non-empty list of SymbolProfile objects, "
                f"got {raw!r}"
            )
        entries = [("", item) for item in raw]
    elif isinstance(payload, list):
        if not payload:
            raise DrawPlanError(f"{source}: the library is empty")
        entries = [("", item) for item in payload]
    elif isinstance(payload, dict):
        if not payload:
            raise DrawPlanError(f"{source}: the library is empty")
        entries = [(str(key), item) for key, item in payload.items()]
    else:
        raise DrawPlanError(
            f"{source}: a library is a `{{\"profiles\": […]}}` document, a list of "
            f"SymbolProfile objects or a symbolRef -> SymbolProfile mapping, got "
            f"{type(payload).__name__}"
        )
    book: dict[str, SymbolProfile] = {}
    for key, item in entries:
        if not isinstance(item, dict):
            raise DrawPlanError(
                f"{source}: every library entry must be an object, got {item!r}"
            )
        body = dict(item)
        if key and not body.get("symbolRef"):
            body["symbolRef"] = key
        try:
            profile = SymbolProfile.from_dict(body)
        except ValueError as exc:
            raise DrawPlanError(f"{source}: {exc}") from exc
        if (not profile.pins and flag_glyph_kind(profile) == FLAG_GLYPH_KIND_GND
                and profile.body[1] < 0.0):
            raise DrawPlanError(
                f"{source}: {profile.symbol_ref!r} needs a canonical positive-y flag body; "
                "reflect the native ground bbox across y=0 before loading it "
                "(yMin, yMax) -> (-yMax, -yMin); preserve the raw measurement"
            )
        if profile.symbol_ref in book:
            raise DrawPlanError(
                f"{source}: {profile.symbol_ref!r} is described twice — one symbol has "
                "one geometry, and two entries would make the geometry guard a coin toss"
            )
        book[profile.symbol_ref] = profile
    return book


def profile_table(profiles: Mapping[str, SymbolProfile]) -> list[tuple[str, str]]:
    """``[(symbolRef, geometryHash)]``, sorted — the plan's library guard.

    Written into the plan so apply can re-compute it from the profiles document
    it is handed and refuse a library that moved underneath the drawing. The
    mapping is checked the way `drawcompiler._profile_book` checks it (a book
    keyed by anything but the symbol it describes is the silent wrong-symbol
    failure), but a plain mapping is accepted here because this function is also
    the guard's *reader*.
    """
    if not isinstance(profiles, Mapping):
        raise DrawPlanError(
            "profiles must be a mapping symbolRef -> SymbolProfile, got "
            f"{type(profiles).__name__}"
        )
    out: list[tuple[str, str]] = []
    for key, profile in profiles.items():
        if not isinstance(profile, SymbolProfile):
            raise DrawPlanError(
                f"profiles[{key!r}] is {type(profile).__name__}, expected a SymbolProfile"
            )
        if str(key) != profile.symbol_ref:
            raise DrawPlanError(
                f"profiles[{key!r}] holds the profile of {profile.symbol_ref!r} — a "
                "library is keyed by the symbol it describes"
            )
        out.append((profile.symbol_ref, profile.geometry_hash()))
    return sorted(out)


def source_digest(
    circuit_sha256: str,
    presentation_sha256: str,
    layout_sha256: str,
    candidate: int,
    profile_hashes: Sequence[tuple[str, str]],
) -> str:
    """The plan's own input digest: everything it was built from, in one string.

    Same convention as `core.changeplan.sha256_of`: the plan's ``inputSha256``
    answers "is what this plan was built against still what I have", and for a
    compiled drawing that is three documents plus the candidate index plus the
    library geometry. See :data:`SOURCE_BASIS` for the exact payload.
    """
    if isinstance(candidate, bool):
        # 632B-05: `int(True)` is 1, so a caller's typo would answer as
        # "candidate 1" and pass as the first candidate.
        raise ValueError(
            f"candidate {candidate!r} is a bool; a candidate index is an integer"
        )
    payload = json.dumps(
        {
            "circuitSha256": circuit_sha256,
            "presentationSha256": presentation_sha256,
            "layoutSha256": layout_sha256,
            "candidate": int(candidate),
            # Sorted: the digest's domain is the library, not the order the
            # caller happened to hand it over in (632B-05).
            "profiles": sorted([ref, digest] for ref, digest in profile_hashes),
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def posed_pin_offsets(
    profile: SymbolProfile, rotation: float, mirror: bool
) -> dict[str, tuple[float, float]]:
    """This symbol's pin tips as offsets from its origin, under a pose.

    One ruler for the reading and the writing: `core.geometry.transform_point`
    (CCW rotation, then mirror), which is the transform the readability checker
    derives the plan's netlist with and the one 053B's compiler posed the
    geometry with. A second transform here would be a second ruler for the same
    drawing.
    """
    # 632B-04: a symbol is drawn at a right angle. `int()` used to truncate
    # 90.7 into 90 — expected points for a pose the editor never drew — and a
    # NaN raised a bare ValueError the CLI cannot catch. Both refuse by name
    # now, before any point is computed.
    try:
        degrees = float(rotation)
    except (TypeError, ValueError):
        raise DrawPlanError(
            f"rotation {rotation!r} is not a number — a symbol is drawn at one of "
            f"{POSE_ROTATIONS}"
        ) from None
    # -90 and 270 are the same drawing: fold before the membership test so the
    # legal poses are the legal *orientations*, not two ways to spell one.
    if math.isfinite(degrees):
        degrees = degrees % 360
    if not math.isfinite(degrees) or degrees not in POSE_ROTATIONS:
        raise DrawPlanError(
            f"rotation {rotation!r} is not one of {POSE_ROTATIONS} — the pin "
            "read-back compares the editor's geometry against these offsets, so an "
            "angle the symbol is never drawn at would describe pins that are not there"
        )
    pose = SymbolPose(rotation=int(degrees), mirror=bool(mirror))
    out: dict[str, tuple[float, float]] = {}
    for pin in profile.pins:
        x, y = transform_point(
            pin.tip[0], pin.tip[1], rotation=pose.rotation, mirror=pose.mirror,
            ox=0.0, oy=0.0,
        )
        out[str(pin.number)] = (round(x, 6), round(y, 6))
    return out


def expected_pin_points(part: PlanDrawPart) -> dict[str, tuple[float, float]]:
    """``pinNumber -> (x, y)`` in page coordinates, from a plan part's own offsets."""
    return {
        pin.number: (round(part.x + pin.dx, 6), round(part.y + pin.dy, 6))
        for pin in part.pins
    }


def flag_kind(net: str, symbol_ref: str = "") -> str:
    """Which `sch.place_power` kind a rail net takes, or ``''``.

    Two judgements, in this order, because either one alone is wrong on a real
    drawing:

    1. **the net's name**, through `addcomponent.power_flag_kind` — which defers
       the ground half to `layout._net_kind` and through it to
       `core.model.is_ground_net`, the single place a name is called ground;
    2. **the symbol the drawing actually used**, when the name is not one the
       host's vocabulary recognises. Measured fact, not a taste:
       `power_flag_kind('VIN')` answers ``''`` (its regex knows ``+5V``, ``VCC``,
       ``VDD``, ``V5`` — not ``VIN``), while 053B's compiler writes a
       ``PWR-<net>`` flag for every rail by the `CompileBudget` convention. So a
       plan that drew ``PWR-VIN`` on a ``power``-class net is executable, and
       refusing it here would refuse every input rail this repo draws. The
       convention is :data:`FLAG_SYMBOL_GROUND` / :data:`FLAG_SYMBOL_POWER_PREFIX`:
       a symbol is a ground flag when the name it carries is a ground name
       (``PWR-GND``, ``PWR-PGND``) and a supply flag otherwise.

    A name and a symbol that disagree (a ground-named net drawn with a power
    symbol) raise rather than pick one: the flag's kind is what the editor's
    netlist carries (029-d), so picking would misname the net on the board.

    143d: that rule was only applied where **both** judgements spoke, so it was
    silent exactly where an unrecognised name meets a symbol that says *ground* —
    `flag_kind("VIN5", "PWR-GND")` answered ``Ground``, and apply put a ground flag
    on a rail. "Not in the host's vocabulary" is not a licence for the symbol to
    say anything: a ground symbol on a net whose name is not a ground name is the
    same disagreement as the one above, and the second half of this function
    refuses it. The cross-check is `is_ground_net` — the one place this repo calls
    a name ground — rather than a second reading of the symbol's text.
    """
    by_name = str(addcomponent.power_flag_kind(net) or "")
    reference = (symbol_ref or "").upper()
    # The name the flag *carries*: `PWR-GND` carries `GND`, and the host's own
    # ground symbol carries its name as written. 632B-03: the ground leg used to
    # demand the `PWR-` prefix, so a symbol spelled `GND` left `by_symbol=""`
    # and `flag_kind("VCC", "GND")` answered Power — the 143d failure mode with
    # one spelling changed.
    carries = (
        reference[len(FLAG_SYMBOL_POWER_PREFIX):]
        if reference.startswith(FLAG_SYMBOL_POWER_PREFIX)
        else reference
    )
    if reference and is_ground_net(carries):
        by_symbol = DRAW_FLAG_GROUND
    elif reference.startswith(FLAG_SYMBOL_POWER_PREFIX):
        by_symbol = DRAW_FLAG_POWER
    else:
        by_symbol = ""
    if by_name and by_symbol and by_name != by_symbol:
        raise DrawPlanError(
            f"net {net!r} is a {by_name} name but the drawing places a {symbol_ref!r} "
            f"symbol (a {by_symbol} flag by this repo's convention) — a flag's kind is "
            "what the editor's netlist carries, so the two have to agree"
        )
    if by_symbol == DRAW_FLAG_GROUND and not is_ground_net(net):
        raise DrawPlanError(
            f"net {net!r} is not a ground name, but the drawing places a "
            f"{symbol_ref!r} symbol — which is a {DRAW_FLAG_GROUND} flag by this repo's "
            "convention (053B writes `PWR-GND` for a ground and `PWR-<net>` for a "
            "rail). The name is not one the host's flag vocabulary recognises, so the "
            "symbol is the only thing saying what this flag is, and a ground flag on "
            f"net {net!r} would put that net on ground in the editor's own netlist "
            "(029-d): either draw the rail's own `PWR-{net}` symbol or say what this "
            "net is"
        )
    return by_name or by_symbol


# ------------------------------------------------------------ designators


def is_designator(name: str) -> bool:
    """Is this string a *designator*, by the allocator's own rule (143d)?

    ``<letters><digits>`` — the shape `addcomponent.allocate_designator` can
    produce and the shape every reader in this repo matches on
    (`addcomponent.component_origins`, `primitive_id_of`, `discard_selection`'s
    designator leg). The rule is *not* re-stated here: it is the allocator's own
    regex, imported the way `addcomponent.power_flag_kind` imports
    `layout._net_kind` — a second copy of "what a designator is" is how the
    allocator and its readers drift apart, and 143d is exactly a case of one
    reader (the allocator) having a rule the other (<--keep-names>) did not share.

    Needed because `--keep-names` lands a **spec id** as a designator, and a spec
    id is only checked for being non-empty, dot-free and unique
    (`core.circuitspec`) — nothing about it is a number. ``C10?`` in particular is
    the editor's own notation for "not numbered yet", so a part placed under it
    lands on the page and then cannot be read back by anything: the pin read-back
    reports `C10? is not on the page` after two parts are already down.
    """
    return bool(addcomponent._DESIGNATOR_RE.match(name or ""))


def _pool_match(names: Iterable[str], designator: str) -> str:
    """The name in ``names`` that ``designator`` collides with, or ``''`` (143d).

    Collision is judged the way the **allocator** judges occupancy rather than by
    string equality: `addcomponent.allocate_designator` folds the prefix, so a
    page's ``c10`` occupies ``C10``'s number, and `discard_selection` matches a
    page designator case-insensitively (`row["designator"].upper()`), so ``C10``
    beside a page's ``c10`` is one designator with two spellings: a rename mid-run
    *and* a name two readers would each resolve to the same primitive. The check
    this replaces was ``designator in used`` — case-sensitive, so exactly that pair
    went through.
    """
    match = addcomponent._DESIGNATOR_RE.match((designator or "").strip())
    if not match:
        # Not a designator at all: there is no prefix/number to fold, so only an
        # exact match is a collision.
        return designator if designator in list(names) else ""
    wanted = (match.group(1).upper(), int(match.group(2)))
    for name in names:
        other = addcomponent._DESIGNATOR_RE.match((name or "").strip())
        if other and (other.group(1).upper(), int(other.group(2))) == wanted:
            return str(name)
    return ""


_LEADING_LETTERS = re.compile(r"[A-Za-z]+")


def _prefix_of(spec_id: str, profile: SymbolProfile) -> str:
    """The designator prefix a part lands under.

    The spec id's own leading letters when it has any (``R1`` -> ``R``), because
    that is what the design says this part *is*; otherwise the symbol ref's
    leading letters (``R0402`` -> ``R``); otherwise empty, which the caller
    refuses — a part with no prefix cannot be numbered, and inventing one would
    put a resistor under ``U``.
    """
    # 632B-02/-06: **leading ASCII** letters — the same alphabet as
    # `_DESIGNATOR_RE`. The old rule glued every letter in the string into the
    # prefix (`Q1_b` -> `QB`, `R_EXT1` -> `REXT`) and let CJK through
    # `str.isalpha()`, which the allocator's `[A-Za-z]+` prefix check then
    # rejected with a bare ValueError the CLI cannot catch.
    lead = _LEADING_LETTERS.match(spec_id or "")
    if lead:
        return lead.group(0).upper()
    ref_lead = _LEADING_LETTERS.match(profile.symbol_ref or "")
    return ref_lead.group(0).upper() if ref_lead else ""


def assign_designators(
    parts: Sequence[LayoutPart],
    profiles: Mapping[str, SymbolProfile],
    pool: Iterable[str],
    *,
    keep_names: bool = False,
) -> list[tuple[str, str, str]]:
    """``[(partId, prefix, designator)]`` for a drawing, from the pool it avoids.

    The lowest free number per prefix, in plan order, with each allocation added
    to the pool as it is made — two resistors never get one number. The pool is
    `addcomponent.designator_pool`'s answer at the caller's boundary: the page's
    designators **and** the project export's (036b), because the host renames a
    collision mid-run.

    ``keep_names`` (121c, 岳-ruled 2026-10-06) lands every part under its **spec
    id** rather than a freshly allocated number: the ids are the designators the
    engineer reads (``C10`` is ``C10``, not a renumbered ``C3``), and a compiled
    drawing that renumbers them is a drawing nobody can match against the plan
    they approved. It is a *checked* preservation, not an override, and the checks
    are the allocation's own two (143d): the name must **be** a designator
    (:func:`is_designator` — a spec id is only checked for being non-empty,
    dot-free and unique, and ``C10?`` is the editor's "not numbered yet") and it
    must be **free** (a name already in the pool is refused by name, since the host
    would rename it mid-run, 036b). Both refusals are plan-time, naming the part:
    the alternative — a plan whose designators no reader can match — lands the
    parts, fails the pin read-back and leaves half a drawing on the page. A drawing
    that does not want it passes ``keep_names=False`` and gets exactly the old
    numbering.
    """
    used = [name for name in pool]
    out: list[tuple[str, str, str]] = []
    for part in parts:
        profile = profiles.get(part.symbol_ref)
        if profile is None:
            raise DrawPlanError(
                f"part {part.part_id!r} is drawn with symbol {part.symbol_ref!r}, which "
                "the library does not describe"
            )
        prefix = _prefix_of(part.part_id, profile)
        if not prefix:
            raise DrawPlanError(
                f"part {part.part_id!r} (symbol {part.symbol_ref!r}) has no designator "
                "prefix — neither the spec id nor the symbol ref carries one, and a part "
                "cannot be numbered without one"
            )
        if keep_names:
            designator = part.part_id
            # 143d: the two checks a kept name needs, and they are the *same two*
            # the allocator applies to a name it hands out — a kept name is an
            # allocation the spec made instead, so it gets the allocation's rules.
            # (1) it is a designator at all; (2) it is free. Without (1) the run
            # compiles a plan whose designators no reader can match, writes the
            # parts and dies in the pin read-back with a half-landed page.
            if not is_designator(designator):
                raise DrawPlanError(
                    f"part {part.part_id!r} was told to keep its spec id as its "
                    f"designator, but {designator!r} is not a designator — the shape is "
                    "<letters><number> (`R7`, `C10`), which is what "
                    "`addcomponent.allocate_designator` produces and what every reader "
                    "in this repo matches on. A `?`-suffixed name is the editor's own "
                    "'not numbered yet', so a part landed under one cannot be read back "
                    "(the pin read-back reports it missing *after* the parts are placed). "
                    "Give the spec part a designator-shaped id, or drop --keep-names"
                )
            taken = _pool_match(used, designator)
            if taken:
                raise DrawPlanError(
                    f"part {part.part_id!r} was told to keep its spec id as its "
                    f"designator, but {taken} is already on the page or in the "
                    "project export — a kept name that collides is a rename mid-run "
                    "(036b); free the name or drop --keep-names"
                )
            used.append(designator)
            out.append((part.part_id, prefix, designator))
            continue
        designator = addcomponent.allocate_designator(used, prefix)
        used.append(designator)
        out.append((part.part_id, prefix, designator))
    return out


def designator_problems(plan: ChangePlan, pool: Iterable[str]) -> list[str]:
    """Are the plan's numbers still the ones this pool allocates?

    The plan-time question is `module_plan`'s ("which numbers are free?"); this is
    apply's ("are they *still* free, and are they still the ones the pool gives?").
    A human who placed an ``R1`` by hand makes the second answer differ, and a run
    that wrote the plan's numbers anyway would be a run with two ``R1``s (or, worse,
    a part silently renamed mid-run, 036b).

    A **kept-name** plan (121c, ``change.keepNames``) is asked the first question
    only: its designators are the engineer's spec ids, which the pool would never
    *allocate*, so the allocation leg would reject every one of them for the wrong
    reason. What still has to hold is that the name is free — a kept ``C10`` that
    something else already owns is the same rename mid-run. 143d added the other
    half of the same question: a kept name also has to *be* a designator
    (:func:`is_designator`), because a plan whose designators no reader can match is
    a plan that lands half a drawing and then cannot find its own parts.
    """
    pool_list = [name for name in pool]
    # 632B-01: the plan's *own* designators get a second pool. The kept-name
    # branch returns before the allocation leg below, and that leg is the only
    # other place a plan's name joins a pool — so two parts under `C10` were
    # checked against the page and never against each other, and apply went on to
    # place both. The page's pool stays separate: a clash inside the plan is not
    # a clash with what was already there, and the two read differently.
    kept: list[tuple[str, str]] = []
    problems: list[str] = []
    for part in plan.change.draw_parts:
        if plan.change.draw_keep_names and not is_designator(part.designator):
            problems.append(
                f"{part.designator} is this kept-name plan's designator for "
                f"{part.spec_id}, and it is not a designator (<letters><number>): no "
                "reader in this repo can match it, so the run would place the part and "
                "then fail to read it back — re-plan without --keep-names, or give the "
                "spec part a designator-shaped id"
            )
            continue
        if plan.change.draw_keep_names:
            twin = _pool_match([name for name, _ in kept], part.designator)
            if twin:
                other = next(spec for name, spec in kept if name == twin)
                problems.append(
                    f"{twin} is this kept-name plan's designator for both "
                    f"{other!r} and {part.spec_id!r} — two parts under one "
                    "designator is the rename mid-run 036b describes, and the page "
                    "would already hold the first of them; give the spec parts "
                    "different ids"
                )
                continue
            kept.append((part.designator, part.spec_id))
        taken = _pool_match(pool_list, part.designator)
        if taken:
            problems.append(
                f"{part.designator} ({part.value}) is already on the page or in the "
                "project export — the plan's number was taken between plan and apply"
            )
    if problems:
        return problems
    if plan.change.draw_keep_names:
        return problems
    for part in plan.change.draw_parts:
        allocated = addcomponent.allocate_designator(pool_list, part.prefix)
        if allocated != part.designator:
            problems.append(
                f"the pool now allocates {allocated} for prefix {part.prefix!r}, but the "
                f"plan says {part.designator} — the page's numbering moved under the plan"
            )
            return problems
        pool_list.append(part.designator)
    return problems


# ------------------------------------------------------------------ the plan


@dataclass
class _Built:
    """What :func:`module_plan` collected while walking the layout."""

    parts: list[PlanDrawPart] = field(default_factory=list)
    wires: list[PlanDrawWire] = field(default_factory=list)
    flags: list[PlanDrawFlag] = field(default_factory=list)
    downgrades: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    #: 146 — ``spec id -> the boxes the host draws on that part``, as
    #: ``(what it is, box)``: its drawn body plus its own reference/value rows. A
    #: name stub is checked against *these* as well, because the row the host
    #: prints on the stub can land on the symbol the stub belongs to even when
    #: every foreign object is clear (:func:`_name_row_clash`).
    label_owner: dict[str, list[tuple[str, tuple[float, float, float, float]]]] = (
        field(default_factory=dict)
    )
    #: 534 — the **name rows this plan has already committed to**, as
    #: ``(what it is, box)``, one entry per stub drawn. The host prints each
    #: stub's name at the midpoint of its longest straight run, so two stubs can
    #: put two rows on the page not one of which any part owns — the CH340 page's
    #: `CTS` row overlapped `RXD`'s by 5 units while every object check passed
    #: (`evidence/534/label-stub-typography.md`). A stub chosen later avoids
    #: overlapping these rows and records rows still below the S-21 floor.
    #:
    #: **Every** chosen row is registered here, whatever direction it reads in,
    #: and the entry says which direction that is. The ink is on the paper either
    #: way: a vertical row is the very footprint a later label's horizontal
    #: candidate has to clear, and leaving it out means that candidate is measured
    #: against no row at all (gap ``inf``) and taken silently. Measured on the 534
    #: review's page: a vertical row at ``(0, 5)-(10, 111.45)`` and a later
    #: horizontal row at ``(-25, 60)-(77.08, 70)`` overlap by 10, and the chooser
    #: read the second as free (`gap = inf`) because the first had not been
    #: registered (:func:`_place_label_stub`).
    label_stub_rows: list[tuple[str, tuple[float, float, float, float]]] = (
        field(default_factory=list)
    )

    #: 534 final-name-clearance: **every** name carrier this plan will print a net's
    #: name on, as ``(net, row)`` -- the stub rows above plus the row of a wire a
    #: label rode instead of getting a stub of its own. The host prints one name per
    #: carrier, so two carriers of one net closer than
    #: ``drawlint.L5_DUPLICATE_NET_GAP`` are one statement printed twice;
    #: :func:`_duplicate_carrier_problems` refuses the plan for that at the end of
    #: :func:`module_plan`. Rows are deduplicated by box, so a wire carrying two
    #: **carriers, not boxes**: the rows are keyed by carrier identity (which wire
    #: the name is printed on), so one wire carrying two labels of its net is one
    #: carrier, while two different wires that happen to print on the same row are
    #: two carriers ``0`` units apart -- the worst case of the floor, never a
    #: dedupe.
    name_carriers: list[
        tuple[str, str, tuple[float, float, float, float]]
    ] = field(default_factory=list)

    #: 572-G-1 — where one label's own rows sit in the two books above, when
    #: :func:`_place_label_stub` wrote them in one breath:
    #: ``id(label) -> (index in name_carriers, index in label_stub_rows)``.
    #: Both books are keyed by **carrier**, never by label, so this is the one
    #: link back to the label whose row a later pass re-seats; without it
    #: :func:`_reseat_carrier_rows` would have to guess an entry (which is what
    #: it must not do).
    carrier_owner: dict[int, tuple[int, int]] = field(default_factory=dict)

    #: 572-G-2 — the **posed** body box of every placed part, ``spec_id -> box``,
    #: from the same ``pose_box(profile.body, rotation, mirror, ox, oy)`` fold the
    #: stub chooser already uses. The duplicate-carrier floor re-reads 543L's
    #: declared mirrored pin block from it (whose two pins of one net the drawing
    #: states to print as a pair), so the facts come from the placed geometry and
    #: no second ruler is invented. A part whose profile carries no body has no
    #: entry, and the floor then declines to exempt anything about it.
    posed_bodies: dict[
        str, tuple[float, float, float, float]
    ] = field(default_factory=dict)

    #: 543H-2 — where a visible ``native`` label's row is printed **after** its
    #: final stub was chosen, ``id(label) -> (the stub's own points, the row box)``.
    #: The layout's ``label.bbox`` is the reservation the compiler made, and a
    #: stub that the landing pass re-casts (``stubMin``, the page frame, the
    #: carrier ladder) can end short of it: the page's reserved box for `U1.RXD`
    #: stood 96 units out while the drawn stub was 40, so the row printed at
    #: `x = 539`, beside `C3`'s designator, on no conductor at all
    #: (`evidence/543g_skill_trial/README.md` sec.6.2). :func:`_native_stub_row`
    #: puts the row back on the stub the plan actually lands, and
    #: :func:`_native_attribute_moves` reads it from here. Keyed by the stub's
    #: points as well, because the two passes between them may drop or split a
    #: wire: a row is only used for the carrier whose geometry it was measured on.
    native_stub_rows: dict[
        int,
        tuple[tuple[tuple[float, float], ...], tuple[float, float, float, float]],
    ] = field(default_factory=dict)
    #: 543I: the box a visible `native` label's row was moved to when its carrier
    #: run was **already long enough** but the reserved box stood outside it. The
    #: carrier is the plan's (it may have grown for another label), so the row
    #: moves in by the smallest shift that puts it inside; the layout's box is
    #: left untouched, exactly as for a re-seated stub row above.
    native_carrier_rows: dict[int, tuple[float, float, float, float]] = (
        field(default_factory=dict)
    )


def islands_from_circuit(
    circuit: CircuitSpec,
    designators: Mapping[str, str],
    profiles: Mapping[str, SymbolProfile] | None = None,
) -> list[PlanIsland]:
    """The netlist expectation: every placed pin and the pins it is one with.

    Built from the **CircuitSpec's nets**, mapped onto the designators the plan
    allocated. Membership, never names: an auto-named net is renumbered by the
    editor whenever the wiring changes (measured 035/036), so "these pins are
    one" is the fact the acceptance can compare (037's main judgement shape).

    The mates list **includes the pin itself** — the island *is* that set — and a
    net whose only member is one pin yields a one-element island, which is a true
    statement about a rail carried by a flag.

    **The role-sibling pins are part of the expectation (143 F2).** 060 sec.2
    rules that a role carried on several pins is *one node inside the symbol*, so
    a spec that puts one of them on a net puts the role there — and the compiler
    draws the rest of them on that net, on their own stubs under the same name.
    121's plan-time expectation used to be read off ``net.members`` alone, so the
    plan declared a smaller net than the drawing it came from: `draw apply`'s
    read-back then reported *"U1.2 is on net 'Net2' with ['U1.2', 'U1.4'] …
    but the plan says ['U1.2']"* — a correct drawing judged a disagreement by its
    own plan, exit 3, never saved (the measured AMS1117 double-`VOUT` shape).
    Passing ``profiles`` (the same ``symbolRef -> SymbolProfile`` book the plan was
    built from) adds them, with the two exceptions the compiler's own
    ``_sibling_members`` and readability's ``_role_node_expectations`` apply: a
    pin listed in ``nc[]`` stays off the net, and a pin the spec puts on *another*
    net is left to the `circuit-invalid` refusal rather than silently joined.
    All three now read the one definition, ``core.symbolprofile.role_siblings``.

    Without ``profiles`` the answer is what it always was (the spec's own
    members), so a caller holding only the circuit is unchanged.
    """
    islands: list[PlanIsland] = []
    book = dict(profiles or {})
    for net in circuit.nets:
        spelled = sorted(
            member for member in net.members
            if member.partition(".")[0] in designators
        )
        members = sorted(
            _designator_pin(designators, member)
            for member in {
                # 547F: a name is a spelling of the pin, not a second pin. The
                # expectation is stated in numbers — the identity the plan's pin
                # table and the editor's read-back share — while a token the
                # profile cannot resolve keeps the spec's spelling so the plan
                # refuses it by name (nothing is guessed).
                _canonical_member(circuit, book, member)
                for member in _role_siblings_of_net(circuit, book, net, spelled)
            }
        )
        for member in members:
            islands.append(PlanIsland(pin=member, mates=list(members)))
    return islands


def _designator_pin(designators: Mapping[str, str], member: str) -> str:
    """``<specId>.<pin>`` -> ``<designator>.<pin>`` for the plan's own spelling."""
    part_id, _, pin = member.partition(".")
    return f"{designators[part_id]}.{pin}"


def pin_tokens(pin: Any) -> set[str]:
    """Every token that names this profile pin, by the tree's own ruler.

    A spec writes ``<partId>.<pin>`` with "whatever token the symbol uses"
    (`drawcompiler._pin_of_token`), and the symbol uses more than one: its
    number, its own ``Pin Name``, and — on a host library — the name's
    ``<port>-<function>`` segments.  The measured STM32G431RBT6 profile names
    pin 7 ``PG10-NRST`` and pin 61 ``PB8-BOOT0``
    (`evidence/547/g4/live/profiles/profiles.json`), so a spec that writes
    ``U1.NRST`` names the pin the profile numbers ``7``.

    The segments are only *extra* tokens; the full name and the number keep
    their places, and a token that two different pins answer is never resolved
    here (:func:`pin_number_for` refuses the ambiguity rather than guessing).
    """
    tokens = {str(pin.number)} if getattr(pin, "number", "") else set()
    name = str(getattr(pin, "name", "") or "")
    if name:
        tokens.add(name)
        tokens.update(part for part in name.split("-") if part and part != name)
    return tokens


def pin_number_for(profile: Any, token: str) -> str:
    """The profile pin *number* a spec token names — identity, not spelling.

    Same order as the tree's one ruler (`drawcompiler._pin_of_token`,
    ``grammar.base.profile_pin_for``, `core.symbolprofile.role_siblings`):
    **number first, then the symbol's own pin name.**  547F adds only what the
    measured profiles required: the name's ``<port>-<function>`` segments, and
    the answer is the pin's **number**, because the number is what the plan's
    own pin table and the editor's read-back are keyed by (a plan that expected
    ``U1.PA3`` would be judged against a read-back that spells the same pin
    ``17``).

    A name carried by **several** pins answers the id-sorted first of them: that
    set is one node inside the symbol (`role_siblings`, 060 sec.2), so any of
    its numbers names the same node, and the sibling pass adds the rest.
    An alias segment answered by two different pins stays unresolved (``""``) —
    the caller then keeps the spec's spelling and the plan refuses it as an
    unknown pin rather than silently picking one.
    """
    if not token:
        return ""
    found = profile.pin(token)
    if found is not None:
        return str(found.number)
    named = [pin for pin in profile.pins if pin.name == token]
    if named:
        return str(min(named, key=lambda pin: str(pin.number)).number)
    aliased = [
        pin for pin in profile.pins
        if token in pin_tokens(pin) and token not in ("", str(pin.number), pin.name)
    ]
    if len(aliased) == 1:
        return str(aliased[0].number)
    return ""


def _canonical_member(
    circuit: CircuitSpec,
    book: Mapping[str, SymbolProfile],
    member: str,
) -> str:
    """``<specId>.<token>`` with the token spelled as the pin's own number.

    The island expectation is a statement about **membership**, and its spelling
    is the one the plan's pin table and the live read-back share.  A token the
    profile cannot resolve is left exactly as the spec wrote it, so the plan's
    missing-pin refusal still names it.
    """
    part_id, _, token = member.partition(".")
    part = circuit.part(part_id)
    profile = book.get(part.symbol_ref) if part is not None else None
    if profile is None:
        return member
    number = pin_number_for(profile, token)
    return f"{part_id}.{number}" if number else member


def _named_pin(designators: Mapping[str, str], spelling: str) -> str:
    """The same translation for a sentence, tolerant of a bare pin or ``""``."""
    part_id, _, pin = spelling.partition(".")
    if not pin:
        return spelling
    return f"{designators.get(part_id, part_id)}.{pin}"


def _role_siblings_of_net(
    circuit: CircuitSpec,
    profiles: Mapping[str, SymbolProfile],
    net: Any,
    members: Sequence[str],
) -> list[str]:
    """``members`` plus the role-sibling pins the drawing puts on this net too.

    The rule and both exceptions are `drawcompiler._sibling_members`' own (and
    `readability._role_node_expectations`'): a pin in ``nc[]`` is an explicit
    no-connect and stays off the net, and a pin the spec itself puts on another
    net is the one-role-two-nets contradiction the grammar refuses — nothing is
    invented for it. The spelling of the exceptions is the **spec's**
    (``<partId>.<pin>``, which is what ``nc[]`` entries and ``net.members``
    carry; `grammar.base.nc_pins_of` reads them the same way).
    """
    declared = {member: item.id for item in circuit.nets for member in item.members}
    nc = {item.pin for item in circuit.nc}
    out: list[str] = list(members)
    for member in members:
        part_id, _, token = member.partition(".")
        part = circuit.part(part_id)
        profile = profiles.get(part.symbol_ref) if part is not None else None
        if profile is None:
            continue
        for pin in role_siblings(profile, token):
            spelling = pin.number or pin.name
            if not spelling or f"{part_id}.{spelling}" in nc:
                continue
            here = declared.get(f"{part_id}.{spelling}", declared.get(f"{part_id}.{pin.name}", ""))
            if here and here != net.id:
                continue
            sibling = f"{part_id}.{spelling}"
            if sibling not in out:
                out.append(sibling)
    return sorted(out)


def net_name_problems(layout: LayoutPlan) -> list[str]:
    """Does the drawing claim one conductor is two nets? (143 F5)

    A `LayoutPlan` states net names two ways: **declared** (a `LayoutLabel` or a
    `LayoutPowerSymbol` says "this point is net X") and **claimed** (a
    `LayoutSegment` carries ``net``, and 029-b measured that the host's wire
    carries its own name — which is why `sch.place_wire` is handed exactly this
    string at apply time). Both are statements about the same canvas, so where a
    segment touches a conductor on which another name is declared, one of the two
    is wrong: a node has one name.

    Neither judge the compiler runs sees this: `readability` derives the netlist
    from the **declared** names only (052 sec.4 says so in as many words) and
    `check_grammar` does not read ``segment.net`` at all. Measured 2026-10-10
    (143d): renaming a TAP segment to ``VIN`` in a compiled divider came back
    **hard=0, grammar=0** — a drawing the compiler would have produced happily, and
    one whose landing puts those pins on VIN.

    Connectivity is the same rule `readability._derive` uses (a vertex of one wire
    on another's span is a tee, 054's measured editor behaviour), read here over
    segments and name anchors — pins carry no name of their own, so they are not
    anchors and cannot create a name conflict. Measured against every layout
    document this repo has recorded (847 of them, 10 941 segments, 2026-10-10):
    **zero** conflicts, so the rule refuses a drawing that was edited and not one
    the compiler wrote.
    """
    segments = [segment for segment in layout.segments if len(segment.points) >= 2]
    points = [
        [(float(point[0]), float(point[1])) for point in segment.points]
        for segment in segments
    ]
    anchors: list[tuple[str, tuple[float, float]]] = [
        (str(label.net), (float(label.x), float(label.y)))
        for label in layout.labels if label.net
    ] + [
        (str(symbol.net), (float(symbol.x), float(symbol.y)))
        for symbol in layout.power_symbols if symbol.net
    ]
    parent = list(range(len(segments) + len(anchors)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        left, right = find(left), find(right)
        if left != right:
            parent[right] = left

    for index, own in enumerate(points):
        for other in range(index + 1, len(points)):
            if any(_on_polyline(point, points[other]) for point in own) or any(
                _on_polyline(point, own) for point in points[other]
            ):
                union(index, other)
    for offset, (_net, point) in enumerate(anchors):
        for index, own in enumerate(points):
            if _on_polyline(point, own):
                union(len(segments) + offset, index)

    names: dict[int, set[str]] = {}
    members: dict[int, list[str]] = {}
    for index, segment in enumerate(segments):
        root = find(index)
        names.setdefault(root, set()).add(str(segment.net or ""))
        members.setdefault(root, []).append(
            f"segments[{index}] (net {segment.net!r})"
        )
    for offset, (net, point) in enumerate(anchors):
        root = find(len(segments) + offset)
        names.setdefault(root, set()).add(net)
        members.setdefault(root, []).append(f"the name {net!r} at ({point[0]:g}, {point[1]:g})")

    problems: list[str] = []
    for root, found in names.items():
        claimed = sorted(name for name in found if name)
        if len(claimed) < 2:
            continue
        problems.append(
            "the drawing claims one conductor as "
            + " and ".join(repr(name) for name in claimed)
            + " — "
            + ", ".join(members[root])
            + " meet at a point (this host joins a wire's vertex that lands on "
            "another wire, 054), and a node has one name. `sch.place_wire` is handed "
            "the segment's own net (029-b: a wire's net *is* its name on the canvas), "
            "so whichever of these is not the node's real name lands as the net of a "
            "conductor it does not belong to; nothing else checks it (143 F5: the "
            "readability netlist reads declared names only, 052 sec.4, and "
            "`check_grammar` does not read `segment.net`)"
        )
    return problems


def validate_layout_partition(
    layout: LayoutPlan, presentation: PresentationSpec
) -> None:
    """Refuse a layout whose stamped partition is not the declared one (536 §2.3).

    The reading itself is `core.archipelago.validate_archipelago_plan` — one
    function, asked at every place a `LayoutPlan` becomes executable, so the
    compiler's plan, a page document's plan and an ordinary module plan cannot
    disagree about what the island document says. A legacy presentation states
    none of the four island keys and passes untouched: nothing here runs for it.

    Only the *translation* is this layer's job. An `ArchipelagoError` is a
    refusal to draw, so it becomes the `DrawPlanError` every caller of this
    module already turns into a named refusal, with the cause kept for anyone
    reading a traceback.
    """
    try:
        validate_archipelago_plan(layout, presentation)
    except ArchipelagoError as exc:
        raise DrawPlanError("archipelago plan partition: " + str(exc)) from exc


def validate_layout_parts(layout: LayoutPlan, circuit: CircuitSpec) -> None:
    """Refuse a layout whose parts are not the circuit's parts (691 / 636B-03).

    Landing is the only place a `LayoutPlan` becomes executable, and it is the
    one place that holds **both** documents — the plan and the `CircuitSpec` it
    is supposed to be a drawing of (``module_plan``). Until 691 nothing compared
    them: ``layout.source.circuit_sha256`` was only checked for being *non-empty*,
    and the per-part loop checked one direction only (a part the layout places
    that the spec does not declare), so "circuit A compiled, circuit B landed"
    passed for every part the plan happened to have in common.

    The question asked here is **identity, not attributes**: the set of
    ``part.part_id`` in the plan against ``circuit.part_ids()``, both directions,
    each named. It deliberately does **not** compare a whole-spec digest: a
    circuit whose ``lcsc``/``value`` was stripped still lands correctly against
    its own plan through ``lcsc_by_part``/``values_by_part`` (054 C3's documented
    remedy, pinned at ``tests/test_054_drawapply.py:703-729``), and a digest test
    would refuse that legitimate path before the ladder that fills it. Part ids
    do not depend on ``lcsc``/``value``, so the hole closes without breaking it.
    """
    planned = {part.part_id for part in layout.parts}
    declared = set(circuit.part_ids())
    if planned == declared:
        return
    undrawn = sorted(declared - planned)
    undeclared = sorted(planned - declared)
    reasons: list[str] = []
    if undeclared:
        reasons.append(
            "it draws "
            + ", ".join(repr(item) for item in undeclared)
            + " which the circuit does not declare"
        )
    if undrawn:
        reasons.append(
            "it leaves "
            + ", ".join(repr(item) for item in undrawn)
            + " with no part at all, though the circuit declares "
            + ("it" if len(undrawn) == 1 else "them")
        )
    raise DrawPlanError(
        "the plan is not a drawing of this circuit: "
        + "; and ".join(reasons)
        + " — every part of the circuit has exactly one part in the plan and no "
        "other (the plan's parts are what the landing step places, 053 sec.2), so "
        "these two documents were not compiled from each other"
    )


def _spec_device_identity(spec_part: Any, part_id: str) -> tuple[str, str]:
    """The library device pair a CircuitSpec part carries in its own ``params``.

    Not a new top-level field on `SpecPart`: a real V4 CircuitSpec states the
    verified pair the connector's `sch.place_component` accepts
    (``deviceUuid``+``libraryUuid``) beside the other device facts it already
    keeps in ``params``, and that is where this reads it.

    Four answers, and none of them guessed:

    * neither key present — ``("", "")``, the old spec, and the LCSC ladder below
      is used exactly as before;
    * both present and non-blank (after stripping) — the pair;
    * one present (or one blank) — refused by name: a device uuid belongs to
      exactly one library and the connector never guesses the second half;
    * a value that is not a string — refused: an identity the page's own
      `Component.uuid`/`libraryUuid` cannot be compared with is an identity
      nobody can check after placement.
    """
    params = getattr(spec_part, "params", None)
    if params is None:
        return "", ""
    if not isinstance(params, Mapping):
        raise DrawPlanError(
            f"{part_id}.params must be a mapping of device parameters, got "
            f"{type(params).__name__}"
        )
    pair: list[str] = []
    for field in ("deviceUuid", "libraryUuid"):
        raw = params.get(field)
        if raw is None:
            pair.append("")
            continue
        if not isinstance(raw, str):
            raise DrawPlanError(
                f"{part_id}.params.{field} must be a string (the library uuid "
                f"`sch.place_component` takes), got {raw!r}"
            )
        pair.append(raw.strip())
    device_uuid, library_uuid = pair
    if bool(device_uuid) != bool(library_uuid):
        half = "deviceUuid without libraryUuid" if device_uuid else (
            "libraryUuid without deviceUuid"
        )
        raise DrawPlanError(
            f"{part_id}.params states "
            + half
            + " — the pair is one identity (`sch.place_component` needs both: a device "
            "uuid belongs to exactly one library)"
        )
    return device_uuid, library_uuid


def module_plan(
    layout: LayoutPlan,
    circuit: CircuitSpec,
    presentation: PresentationSpec,
    profiles: Mapping[str, SymbolProfile],
    *,
    candidate_index: int = 0,
    lcsc_by_part: Mapping[str, str] | None = None,
    values_by_part: Mapping[str, str] | None = None,
    pool: Iterable[str] = (),
    baseline: PlanDrawBaseline | None = None,
    baseline_findings: Sequence[str] = (),
    notes: Sequence[str] = (),
    label_stubs: bool = False,
    module_label: str = "",
    keep_names: bool = False,
    page_box: tuple[float, float, float, float] | None = None,
) -> ChangePlan:
    """One compiled drawing, as the plan a human authorises (054 §四.1).

    Two 057 keywords, and the same reading of a label on either path:

    * ``label_stubs`` — a label this host cannot place is otherwise carried by
      the wire of its net; a page states a shared net with a label at a *pin tip*
      (056's port), and a pin no wire of that net reaches would land on an
      unnamed net, so the two modules' same-named nets would never merge in the
      editor's project-wide netlist (G4). With it, such a label becomes a short
      stub wire carrying the name (:data:`LABEL_STUB_LENGTH`, towards the label's
      own text box) — declared in ``downgrades`` like every other landing
      adaptation. 145d: a **single-module** plan stakes the same stub for a net
      that has a name and *no conductor at all* (GATE/VFB_NF's shape: one pin, one
      label, no wire), which the page path already covers — what it may not do is
      claim the wire carries the name while drawing none. 520f: "no conductor" is
      read off the **plan**, once, before the label pass — so *every* label of such
      a net gets its own stub, not just the first one to reach the branch;
    * ``module_label`` — how the plan's target names what it draws (a page names
      its modules; the default is the presentation's grammar, as 054 wrote it).

    145d, the last thing every plan does to its wires: a run another wire of the
    same net already covers is dropped, and the wires a flag attaches inside of are
    cut at that point — so no wire end is stated that the host's own collinear merge
    (pit 32) will not keep as a vertex. See :func:`_drop_covered_runs` and
    :func:`_cut_at_flag_attachments`.

    The three things the layout cannot know are settled here, in this order:
    the **recipe** (a symbol ref is not a part: every part needs an LCSC number and
    a value, or the plan is refused naming the parts), the **numbers** (allocated
    from ``pool``, see `assign_designators`; ``keep_names`` lands each part under
    its spec id when the pool is free of it — 121c) and the **flags** (a rail's symbol ref
    becomes the connector's own ``Ground``/``Power`` vocabulary, and a non-rail
    with a flag is refused rather than quietly drawn as something else).

    The library is checked twice on the way out, because two different things can
    be wrong: a symbol the library does not have at all (refused by name), and a
    symbol whose geometry differs from the one the layout was compiled against
    (refused with both hashes). Both are silent failures in the editor — the
    drawing simply comes out with its pins somewhere else.

    ``page_box`` is the sheet this plan is going to land on. The compiled drawing
    knows its own bounds but not the stub this pass adds, so 543F landed a page
    whose CC name stub ran five units off the left edge (`(-5, 440)` on
    `0,0,1170,825`: `draw lint` L10, host DRC `OBJECTOUTSIDESHEET`). Given the
    sheet, a stub run that would leave it is not a candidate — the ladder moves to
    the next direction/side that stays on the paper — and a label with no such run
    refuses the plan by name instead of drawing off the sheet. ``None`` keeps the
    pre-543F behaviour exactly (the ladder never reads a page).
    """
    if not isinstance(layout, LayoutPlan):
        raise DrawPlanError(f"layout must be a LayoutPlan, got {type(layout).__name__}")
    if not layout.parts:
        raise DrawPlanError(
            "the layout has no parts — a drawing with no parts is not a compilation of "
            "any circuit"
        )
    if not layout.source.circuit_sha256 or not layout.source.presentation_sha256:
        raise DrawPlanError(
            "the layout carries no source digests — a plan that cannot say which specs "
            "it was compiled from cannot be judged stale (053 sec.2)"
        )
    # 536 §2.3: an archipelago plan's stamped partition is the declared one, and
    # this is checked here — after the type/parts/source-digest checks and before
    # any net name, library device or `ChangePlan` is built from the layout — so
    # the refusal names the partition rather than a downstream symptom of it.
    # Legacy passes inside the core check and nothing changes for it.
    validate_layout_partition(layout, presentation)
    # 143 F5: the drawing's own names, read before anything is built from them.
    # A segment's `net` is not read by either judge the compiler runs
    # (`readability.derive_netlist` states netlist names from labels/symbols by
    # design, 052 sec.4, and `check_grammar` never reads it), while **apply writes
    # it straight onto the canvas** (`sch.place_wire`'s net, 029-b) — so a segment
    # renamed by hand compiles to hard=0 / grammar=0 and lands as a wire carrying a
    # name its own node does not have. This is the check that closes it, at the one
    # place a LayoutPlan becomes executable.
    name_problems = net_name_problems(layout)
    if name_problems:
        raise DrawPlanError("; ".join(name_problems))
    # 691 / 636B-03: the plan and the circuit are the same batch of parts. Asked
    # here — after the drawing's own names and before any library device or
    # `ChangePlan` is built — so "circuit A compiled, circuit B landed" is refused
    # by name instead of landing parts that belong to another design. 143 F5's
    # name check keeps its precedence on purpose: it is a statement about this
    # plan's conductors (the thing this module was already judging), while the
    # parts identity is a statement about which two documents met here, and a
    # plan built by hand in a test to prove the name rule carries only the parts
    # that test draws. Both refuse before anything is built either way.
    # Identity only: the LCSC/value remedy (054 C3) fills attributes the parts
    # already share, and is untouched by a set of ids.
    validate_layout_parts(layout, circuit)
    book = {str(key): value for key, value in dict(profiles).items()}
    table = profile_table(book)
    known = {ref for ref, _digest in table}
    lcsc = {str(key): str(value) for key, value in dict(lcsc_by_part or {}).items()}
    values = {str(key): str(value) for key, value in dict(values_by_part or {}).items()}

    built = _Built(notes=list(notes))
    # 143 F1: a degradation the *compiler* had to make is a degradation the
    # reader authorising this plan is entitled to see. `_build_candidate` marks
    # those notes with `DOWNGRADE_NOTE_PREFIX` (the one spelling both modules
    # import), and they are copied into `downgrades` — the list `draw plan`
    # prints as `downgrade:` — with the marker dropped. Notes that are not marked
    # describe the drawing and stay notes.
    built.downgrades.extend(
        note[len(DOWNGRADE_NOTE_PREFIX):]
        for note in layout.notes
        if note.startswith(DOWNGRADE_NOTE_PREFIX)
    )
    for ref in sorted({part.symbol_ref for part in layout.parts}):
        if ref not in known:
            # The compiler already refuses a library gap; this is the check that
            # the *plan* is not built from a different book than the layout was.
            raise DrawPlanError(
                f"the layout is drawn with symbol {ref!r}, which the library handed to "
                f"this plan does not describe (it holds {', '.join(sorted(known))}) — "
                "compile and land against the same library"
            )
        profile = book[ref]
        digest = profile.geometry_hash()
        recorded = {part.symbol_hash for part in layout.parts if part.symbol_ref == ref}
        if any(item != digest for item in recorded):
            raise DrawPlanError(
                f"the layout was compiled against a {ref!r} whose geometry hashes to "
                f"{sorted(recorded)[0]!r}, but the library here hashes it to {digest!r} "
                "— the pins would land somewhere nobody laid out"
            )

    assignments = assign_designators(
        list(layout.parts), book, pool, keep_names=keep_names
    )
    for part, (part_id, prefix, designator) in zip(layout.parts, assignments):
        profile = book[part.symbol_ref]
        spec_part = circuit.part(part_id)
        if spec_part is None:
            raise DrawPlanError(
                f"the layout places {part_id!r}, which the circuit spec does not "
                "declare — the two documents disagree"
            )
        number = lcsc.get(part_id) or spec_part.lcsc
        device_uuid, library_uuid = _spec_device_identity(spec_part, part_id)
        if not number and not (device_uuid and library_uuid):
            raise DrawPlanError(
                f"{part_id} has no LCSC number: the circuit spec states none and no "
                f"`--lcsc {part_id}=Cxxxxx` was given. A compiled drawing places library "
                "devices, and an unverified part is never placed silently (029 §二.2). "
                "A part with no Supplier Part must carry its verified "
                "`deviceUuid`+`libraryUuid` pair in `params`"
            )
        value = values.get(part_id) or spec_part.value
        if not value:
            raise DrawPlanError(
                f"{part_id} has no value: the circuit spec states none and no "
                f"`--value {part_id}=10k` was given — the value is what the read-back "
                "and the human reviewing the plan compare"
            )
        built.parts.append(PlanDrawPart(
            spec_id=part_id,
            designator=designator,
            prefix=prefix,
            lcsc=number,
            device_uuid=device_uuid,
            library_uuid=library_uuid,
            mpn=spec_part.mpn,
            value=value,
            # 055 G2: the design value is what lands in the editor's own `Value`
            # attribute. The CircuitSpec's value *is* the design intent — the MPN
            # is a part number, not a value — so a plan that only recorded it would
            # leave the placed part with the library device's name and an empty
            # Value (measured 054 C3), and every value-reading rule would have to
            # fall back to the MPN's EIA code.
            value_key=DRAW_VALUE_KEY,
            # 532: S-21's way out of a collision, carried to the paper. The layout
            # says which parts' value rows are not printed and the landing step
            # writes the host's own `valueVisible` from this field — without it the
            # plan only *omits a row from its text list*, and the host paints it
            # anyway (`evidence/532/report.md` §1).
            value_visible=part.value_visible,
            footprint=spec_part.params.get("footprint", "") if spec_part.params else "",
            symbol_ref=part.symbol_ref,
            symbol_hash=profile.geometry_hash(),
            x=part.x,
            y=part.y,
            rotation=part.rotation,
            mirror=part.mirror,
            pins=[
                PlanDrawPin(number=pin, dx=offset[0], dy=offset[1])
                for pin, offset in sorted(
                    posed_pin_offsets(profile, part.rotation, part.mirror).items()
                )
            ],
        ))

    tips = {
        item.spec_id: expected_pin_points(item) for item in built.parts
    }

    def pin_at(point: tuple[float, float]) -> str:
        """``<specId>.<pin>`` when a point is exactly one of the plan's pin tips."""
        for spec_id, table_for_part in sorted(tips.items()):
            for number, spot in sorted(table_for_part.items()):
                if abs(spot[0] - point[0]) < 1e-6 and abs(spot[1] - point[1]) < 1e-6:
                    return f"{spec_id}.{number}"
        return ""

    #: Which of the drawing's segments **are** its labels.  A `LayoutLabel` has no
    #: primitive of its own on this host (`sch.place_netlabel` is unusable, 029), so
    #: a label is drawn as a stub and named by the wire that carries it — and the
    #: wire the label sits at the end of is therefore the label, not a conductor
    #: that happens to be named.  530D needs to tell the two apart: what lands
    #: named is exactly this set, and everything else lands unnamed (岳's ruling A).
    #: The rule is stated in one place (`core.layoutplan.label_wire_indices`) and
    #: this is its landing half — the gate's half is `readability._named_wire_rows`.
    carriers = label_wire_indices(layout)

    for index, segment in enumerate(layout.segments):
        if len(segment.points) < 2:
            raise DrawPlanError(
                f"net {segment.net!r} has a segment with {len(segment.points)} point(s) "
                "— a segment is at least two, or it draws nothing"
            )
        carried = [(point[0], point[1]) for point in segment.points]
        built.wires.append(PlanDrawWire(
            net=segment.net,
            points=carried,
            from_pin=pin_at(segment.points[0]),
            purpose=(
                "the wire that carries this net's label (S-14's name at a boundary, "
                "and this host has no net-label primitive: 029)"
                if index in carriers else ""
            ),
        ))

    for symbol in layout.power_symbols:
        kind = flag_kind(symbol.net, symbol.symbol_ref)
        if not kind:
            raise DrawPlanError(
                f"the drawing places a {symbol.symbol_ref!r} flag on net {symbol.net!r}, "
                "which is neither a ground nor a supply name and is not one of this "
                "repo's rail-flag symbols — this host's flag vocabulary cannot name that "
                "net (029-d), and a flag of the wrong kind would misname the net in the "
                "editor's own netlist"
            )
        built.flags.append(PlanDrawFlag(
            net=symbol.net,
            kind=kind,
            symbol_ref=symbol.symbol_ref,
            symbol_hash=symbol.symbol_hash,
            x=symbol.x,
            y=symbol.y,
            rotation=symbol.rotation,
            on_pin=pin_at((symbol.x, symbol.y)),
        ))
        if symbol.symbol_hash:
            if symbol.symbol_ref not in known:
                raise DrawPlanError(
                    f"the drawing places a {symbol.symbol_ref!r} flag, which the library "
                    "handed to this plan does not describe — the flag's geometry would "
                    "be unverifiable at apply time"
                )
            expected = dict(table)[symbol.symbol_ref]
            if symbol.symbol_hash != expected:
                raise DrawPlanError(
                    f"the {symbol.symbol_ref!r} flag the drawing places was laid out "
                    f"against a symbol hashing to {symbol.symbol_hash!r}, but the library "
                    f"here hashes it to {expected!r}"
                )

    # 143 F3, the same namespace as the postconditions: `on_pin` is a spec id by
    # contract, and the note that lists it is read beside designators.
    designator_of = {part.spec_id: part.designator for part in built.parts}
    on_pins = {
        (_named_pin(designator_of, flag.on_pin) or flag.net)
        for flag in built.flags if flag.on_pin
    }
    #: What a name stub may not touch (099d): every placed part's drawn body and
    #: every one of its pins, computed once for the whole label pass. A stub is a
    #: wire, so a foreign pin under it is a connection and a foreign body under it
    #: is `readability`'s wire-through-body — neither is re-checked after this
    #: layer, which is why the check lives here.
    stub_bodies: dict[str, tuple[float, float, float, float]] = {}
    for part in built.parts:
        profile = profiles.get(part.symbol_ref)
        if profile is None or profile.body is None:
            continue
        # 147: the same `pose_box` fold the checker and the router use.
        stub_bodies[part.designator] = pose_box(
            profile.body,
            rotation=int(part.rotation) % 360, mirror=part.mirror,
            ox=part.x, oy=part.y,
        )
    # 572-G-2: the same posed body, keyed by the spec id the wires' `from_pin`
    # uses, so the floor can ask the part whose body it must mirror a pin about.
    built.posed_bodies = {
        part.spec_id: stub_bodies[part.designator]
        for part in built.parts
        if part.designator in stub_bodies
    }
    stub_pins: list[tuple[str, str, tuple[float, float]]] = [
        (part.designator, number, point)
        for part in built.parts
        for number, point in expected_pin_points(part).items()
    ]
    #: 146: the part each label names a pin of — its drawn body and its own text
    #: rows. Passed to the stub chooser because the **name the host draws** on the
    #: stub can land on that part even when every foreign object is clear: the run
    #: is checked against other nets and other parts, the glyphs were not checked
    #: against the symbol they belong to.
    for text in layout.texts:
        if text.part_id and text.bbox:
            built.label_owner.setdefault(text.part_id, []).append(
                (f"{text.kind} text {text.text!r} of {text.part_id}", text.bbox)
            )
    for part_id, owner in built.label_owner.items():
        body = stub_bodies.get(designator_of.get(part_id, part_id))
        if body is not None:
            owner.append((f"the drawn body of {part_id}", body))
    #: 520f: which nets the **plan** draws a conductor for, frozen before the label
    #: pass starts. `bare` below asks "does this net have no conductor?", and 145d
    #: meant the plan's own wires — but it read `built.wires` *while the loop was
    #: appending the stubs it draws into that same list*, so the first label of a
    #: no-conductor net flipped the answer for every later label of it: one pin got
    #: its stub, the rest were left unnamed and unconnected (520E's single-module
    #: measurement; the shape is one rail, four pins, four labels, one stub).
    #: The snapshot is the plan's conductors and nothing else: a net that already
    #: has one keeps exactly the behaviour it had (145d), and a net with none gets
    #: a stub on **every** label, which is what 057 sec.4's "each pin needs its own
    #: name" asks for.
    planned_conductor_nets = {wire.net for wire in built.wires}
    #: 548D3D-P1E — the clause a `native` downgrade owes about **where its row
    #: prints**. It used to name the layout's reserved box as if that were the
    #: printed coordinate, and after the carrier cover seats the row elsewhere
    #: (P43: reserved `408..439`, printed `369..400`) that sentence contradicted
    #: the plan's own `attributeMoves`. The carrier work is only this path's
    #: (`native_carrier_settings`), so the explicit page says who seats the row
    #: and both paths point the reader at the coordinates the plan itself states.
    explicit_native = native_carrier_settings(presentation)
    for label in layout.labels:
        covered = any(flag.net == label.net for flag in built.flags)
        if covered:
            built.notes.append(
                f"net {label.net}: the label the compiler drew is not placed separately — "
                "the rail flag carries the same name in the editor's netlist"
            )
            continue
        anchor = (label.x, label.y)
        carrier_index, carrier_wire = next(
            (
                (index, wire)
                for index, wire in enumerate(built.wires)
                if wire.net == label.net and _on_polyline(anchor, wire.points)
            ),
            (None, None),
        )
        from .drawlint import L5_DUPLICATE_NET_GAP

        # 053T: a `native` label's name is printed by the host at the label's own
        # **box** (the attribute row the plan moves), so that box is the ink this
        # pass measures — not the midpoint box a wire would print. Every other
        # label keeps the wire-midpoint row it has always been measured by.
        # 053V: `native-hidden` prints **nothing** (the row is still on the wire,
        # with `valueVisible: false`), so it is ink nowhere: no box, no carrier,
        # no owner collision — only its conductor and its straight stub are still
        # held to the drawing's rules.
        mode = getattr(label, "text_mode", "")
        native = mode == TEXT_MODE_NATIVE
        hidden = mode == TEXT_MODE_NATIVE_HIDDEN
        carrier_row = (
            None if carrier_wire is None or hidden else (
                tuple(float(value) for value in label.bbox) if native
                else textmetrics.wire_name_box(
                    [tuple(point) for point in carrier_wire.points], str(label.net)
                )
            )
        )
        # The sentence every downgrade below owes: on this host a label has no
        # primitive (029). Under `native-attr` that is no longer a shortfall —
        # the wire carries the name and the host's own attribute row prints it on
        # that conductor — so the text says *that* rather than claiming the V4
        # attribute API is unusable (053T). 548D3D-P1E: the row's **seat** is
        # named by what decides it, and the coordinate a reader checks is the
        # plan's own `attributeMoves`, never the layout's reservation.
        host_sentence = (
            "the planned wire carries the net's name (`sch.place_wire` net=…) and "
            "`textPlacement: native-attr` prints that attribute row on the wire "
            "itself: "
            + (
                "the row is seated inside the run that carries the name by the "
                "carrier cover (543I) or on the stub by the name stub's own "
                "re-seat (543H-2), and the position it lands is the one this "
                "plan's `attributeMoves` states — the layout's reserved label box "
                "is where the room was asked for, not a printed coordinate"
                if explicit_native else
                "the position it lands is the one this plan's `attributeMoves` "
                "states"
            )
            if native else
            "the planned wire carries the net's name (`sch.place_wire` net=…) and "
            "`textPlacement: native-attr` hides that attribute row's text "
            "(`valueVisible: false`) because this module view prints the net once"
            if hidden else
            "this host cannot place one (`sch.place_netlabel` is measured unusable, 029)"
        )
        carried = carrier_wire is not None
        # 534 stub-l5-selection: **riding a wire is a carrier choice too**, and it is
        # the choice that produced the two rows this page's gate refuses. A net's
        # name is one statement, so a wire whose own name row would print closer than
        # `L5_DUPLICATE_NET_GAP` to a carrier this plan already committed is not a
        # carrier this pass accepts: it stops riding and the stub ladder is asked for
        # a row that clears the floor (the ladder itself skips near rows, see
        # `_place_label_stub`). A label that cannot ride *and* cannot be stubbed keeps
        # the wire and says so, so the final `_duplicate_carrier_problems` names the
        # pair rather than the drawing hiding it.
        ride_gap, ride_nearest = (
            (math.inf, None) if carrier_row is None
            else _same_net_carrier_gap(built, str(label.net), carrier_row)
        )
        ride = carried and (
            carrier_row is None or not label_stubs
            or ride_gap >= L5_DUPLICATE_NET_GAP
        )
        if carrier_row is not None and ride:
            # The plan states that this conductor carries the name (the host cannot
            # place a separate label), so this wire's own name row is a carrier and
            # has to answer the same floor as a stub's.
            built.name_carriers.append(
                (str(label.net), f"wire[{carrier_index}]", carrier_row)
            )
        # 145d: a net that carries a name and **no conductor at all** is stubbed on
        # a single-module plan too, not only on the page path (057 sec.4). GATE
        # (Q1.1) and VFB_NF (R10.1) are the measured shape: one pin, one label, no
        # wire of the net anywhere — and the branch below used to *state* that the
        # wire carries the name while drawing no wire, so the editor's netlist held
        # neither the name nor the pin (`netlist_after_apply.json`: GATE and VFB_NF
        # appear zero times, 145c sec.5.3). `bare` is that fact and nothing wider: a
        # net that already has a conductor keeps exactly the behaviour it had (the
        # label's anchor is on one of its wires, or 057's own `label_stubs` decides).
        # 520f: it reads `planned_conductor_nets`, the plan's own conductors, not
        # `built.wires` — that list grows a stub per label, and asking it here made
        # the net's *first* label flip the answer for the rest of them.
        bare = label.net not in planned_conductor_nets
        if (label_stubs or bare) and not ride:
            stub_args = dict(
                # 534 r19 put every layout label box on this list; **r24 narrows it
                # to every *other* one**. A label's own `bbox` is the plan's
                # reservation of where a netlabel would go, and this host cannot
                # place one (029) — which is exactly why this pass draws the stub
                # whose wire row prints the net's single statement. Counting the
                # subject's own reservation as ink demands the row dodge a box
                # nobody draws (measured: `RI`/`RTS` kept a pre-534 rung whose row
                # crossed a real row). Every *other* label reservation, every part's
                # reference/value row and every flag's own name row stay hard.
                label_boxes=_hard_ink_boxes(
                    layout, profiles, built, subject=label,
                ),
            )
            if page_box is not None:
                # 543F-2: the sheet is an *extra* fact. A caller that states none
                # must see the pre-543F call surface exactly — a wrapper or probe
                # around `_place_label_stub` with the old five parameters still
                # works, and the keyword appears only when a page was stated.
                stub_args["page_box"] = page_box
            stub_rows_before = len(built.label_stub_rows)
            carriers_before = len(built.name_carriers)
            stub, blockers = _place_label_stub(
                label, built, stub_bodies, stub_pins, **stub_args,
            )
            if stub is None and carried and carrier_row is not None:
                # The wire was the only carrier left. Keep it, and state the pair the
                # final gate will refuse: a fallback is recorded, never presented as
                # a pass (534 stub-l5-selection).
                built.name_carriers.append(
                    (str(label.net), f"wire[{carrier_index}]", carrier_row)
                )
                built.notes.append(
                    f"net {label.net}: the label at ({label.x:g}, {label.y:g}) rides "
                    f"wire[{carrier_index}] whose name row {_box_text(carrier_row)} "
                    f"prints {ride_gap:g} units from another carrier of the same net "
                    f"({ride_nearest or 'unmeasured'}), under the "
                    f"{L5_DUPLICATE_NET_GAP:g}-unit duplicate-carrier floor; no stub "
                    "run was free either, so the wire keeps the name and the plan's "
                    "duplicate-carrier gate names the pair"
                )
                built.downgrades.append(
                    f"net {label.net}: the compiler drew a net label at "
                    f"({label.x:g}, {label.y:g}) — {host_sentence} — a planned wire "
                    f"of {label.net} runs through that point and carries the name "
                    "(`sch.place_wire` net=…); no stub was drawn because every rung "
                    "printed its name on another carrier of this net"
                )
                continue
            if stub is None:
                # 099d: a stub that lands on another net is a short in this host's
                # netlist (measured: the V3 wire merged into RXD and the live
                # netlist read the two as one). Drawing it anyway is exactly the
                # silent failure this refusal replaces.
                raise DrawPlanError(
                    f"net {label.net}: the label at ({label.x:g}, {label.y:g}) has no "
                    "free name stub (057 sec.4) — a stub that lands on or crosses "
                    "another net's conductor shorts the two in this host's netlist "
                    "(099d, measured on the CH340 page), so no run was drawn; every "
                    "candidate is blocked: " + "; ".join(blockers)
                )
            length = sum(
                math.dist(head, tail)
                for head, tail in zip(stub, stub[1:])
            )
            drawn = " → ".join(f"({point[0]:g}, {point[1]:g})" for point in stub)
            bent_note = (
                ""
                if len(stub) == 2 else
                " (bent: one lattice step aside first, 099f — every straight run "
                "out of this pin was blocked, and this puts the name back on the "
                "side the label's box is on)"
            )
            built.wires.append(PlanDrawWire(
                net=label.net,
                points=[anchor, *stub[1:]],
                from_pin=pin_at(anchor),
                purpose="name stub (057: stands in for a label this host cannot place)",
            ))
            # 543H-2: the row a **visible native** label prints is only decided now.
            # The layout reserved `label.bbox` before this pass existed, and the stub
            # this plan draws is what actually carries the name — a stub re-cast by
            # `stubMin`, the page frame or the carrier ladder can end short of the
            # reservation, and the attribute row would then print where the stub is
            # not (measured: `U1.RXD` at `x = 539` beside `C3`'s designator, on a
            # 40-unit stub that ends at 595). The row is put back on the stub here,
            # once, and both the plan's own sentence and `attributeMoves` read it.
            if native:
                row_ink = list(stub_args["label_boxes"])
                own = designator_of.get(label.part_id, label.part_id)
                row_ink.extend(
                    (f"the drawn body of {part_id}", body)
                    for part_id, body in stub_bodies.items() if part_id != own
                )
                row, row_note = _native_stub_row(
                    label, stub, row_ink, page_box, built.wires,
                )
                if row is not None:
                    built.native_stub_rows[id(label)] = (
                        tuple(
                            (float(point[0]), float(point[1]))
                            for point in (anchor, *stub[1:])
                        ),
                        row,
                    )
                    host_sentence = f"{host_sentence}{row_note}"
                    # 543H-6: the row the plan will print is the one the labels
                    # after this one must keep off, and it is the one the
                    # duplicate-carrier floor has to measure. Both books were
                    # written by `_place_label_stub` a moment ago with the row the
                    # **host** would print on the run (its midpoint), so a
                    # re-seated name was in neither: the next label could print on
                    # it, and two carriers of one net were compared on a row
                    # nobody prints. The entries this label just added are the
                    # ones rewritten — every other label keeps exactly the entry
                    # it had.
                    for index in range(stub_rows_before, len(built.label_stub_rows)):
                        what, _old = built.label_stub_rows[index]
                        built.label_stub_rows[index] = (what, row)
                    for index in range(carriers_before, len(built.name_carriers)):
                        net, identity, _old = built.name_carriers[index]
                        built.name_carriers[index] = (net, identity, row)
            built.downgrades.append(
                f"net {label.net}: the compiler drew a net label at "
                f"({label.x:g}, {label.y:g}) — {host_sentence}; no planned wire of "
                f"{label.net} reaches that point, so a {length:g}-unit stub "
                f"{drawn} carries the "
                "name instead — without it the pin would sit on an unnamed net and the "
                "page's same-named nets would never merge in the editor's project-wide "
                "netlist (057 sec.4)" + bent_note
            )
            continue
        # 145d: the two cases that reach here are *checked* ones, and the sentence
        # says which it is. `carried` means a planned wire of this net runs through
        # the label's own anchor — the name is on that conductor. The other case is
        # a net that keeps conductors elsewhere and a label whose anchor none of
        # them reaches: the name is on those wires, and this anchor is *not* stubbed
        # (that is what `bare` above decides for the no-conductor-at-all one), so
        # the sentence must not promise a stub the plan does not draw.
        built.downgrades.append(
            f"net {label.net}: the compiler drew a net label at "
            f"({label.x:g}, {label.y:g}) — {host_sentence} — "
            + (
                (
                    # 548D3D-P1E: a visible `native` row **is** text on the canvas,
                    # so the carried branch may not close on "the canvas shows the
                    # wire without a label text" — that is the 053T shortfall, not
                    # this page. The host prints the wire's own `Name` attribute row
                    # on the very conductor the anchor rides, and the plan states
                    # where in `attributeMoves`.
                    f"a planned wire of {label.net} runs through that point, and the "
                    "net is named on that conductor (`sch.place_wire` net=…): the "
                    "netlist carries the name, and so does the canvas — the host "
                    "prints that wire's own `Name` attribute row on the same "
                    "conductor, at the position `attributeMoves` states"
                    if native else
                    f"a planned wire of {label.net} runs through that point, and the net is "
                    "named on that conductor (`sch.place_wire` net=…), so the netlist "
                    "carries the name while the canvas shows the wire without a label text"
                )
                if carried else
                f"other planned wire(s) of {label.net} carry the name "
                "(`sch.place_wire` net=…), so the netlist carries it, while this "
                "anchor itself draws nothing: no wire of the net reaches it and "
                "this plan does not stub it (a net with conductors keeps the "
                "behaviour it had — 145d)"
            )
        )
    # 145d, after every wire the plan will draw is known (the label stubs above
    # included): drop the runs another wire of the same net already covers, then cut
    # the wires a flag attaches inside of, so every wire end the plan states is a
    # vertex the page keeps.
    _drop_covered_runs(built)
    _cut_at_flag_attachments(built, pin_at)
    # 543I: the explicit path's visible names are settled on the geometry the
    # plan will actually land (the carrier pass above may have moved the wires,
    # and `attributeMoves` is written from the boxes this pass leaves). A page
    # that states only `native-attr` — or none of the two keys — is untouched.
    if native_carrier_settings(presentation):
        carrier_problems = _native_carrier_cover(
            built, layout, profiles, stub_bodies, stub_pins, page_box,
        )
        carrier_problems.extend(
            native_carrier_problems(
                layout.labels, built.wires, page_box,
                {
                    **built.native_carrier_rows,
                    **{
                        key: value[1]
                        for key, value in built.native_stub_rows.items()
                    },
                },
            )
        )
        if carrier_problems:
            raise DrawPlanError(
                "543I: every visible `native` name must print on the conductor "
                "that carries it, and every non-continuous run of a named net "
                "must carry one visible name. Refused: "
                + "; ".join(carrier_problems)
            )
    # 053S: the document asked for `native-attr`, so the text boxes the layout
    # reserved become the page's own attribute positions. Read **after** the two
    # passes above, because they drop and split wires: the carrier of a label is
    # found on the list this plan will actually land, never on the indices the
    # layout had before those passes.
    attribute_moves = (
        _native_attribute_moves(layout, built, presentation, book)
        if getattr(presentation, "text_placement", "") == TEXT_PLACEMENT_NATIVE
        else _automatic_pad_moves(layout, circuit, built, presentation, book)
    )
    if layout.junctions:
        built.notes.append(
            f"{len(layout.junctions)} junction(s) are expected where the drawing tees; "
            "the editor draws those itself, and `sch.geometry` has no junction section, "
            "so this batch does not claim to verify them"
        )
    if layout.texts:
        built.notes.append(
            f"{len(layout.texts)} text box(es) in the layout are the editor's own "
            "annotations (designator and value are drawn by the host when a part is "
            "placed); C1 places no text primitive, so the drawn text is the host's"
        )
    if on_pins:
        built.notes.append(
            "flags sit on pins: " + ", ".join(sorted(on_pins))
        )

    islands = islands_from_circuit(
        circuit,
        {item.spec_id: item.designator for item in built.parts},
        book,
    )
    if not islands:
        raise DrawPlanError(
            "the circuit spec declares no nets with a pin of a placed part — there is "
            "nothing for the live netlist to be compared against, and 037's main "
            "judgement would have nothing to say"
        )
    placeholders = sorted({member for island in islands for member in island.mates})
    # 547F: the pin table states a pin by **number**, but a library symbol also
    # carries its own `Pin Name` — and on the measured host an STM32 pin is named
    # `PG10-NRST` (number 7) or `PB8-BOOT0` (61). A spec member written with any
    # token that names the same real pin is the same pin, so the expectation is
    # declared under every identity that resolves to exactly one of them. The
    # check is not skipped: a token no profile pin answers (`U1.PA4` against a
    # symbol without it) is still missing, and so is one two pins answer.
    declared = {
        f"{item.designator}.{pin.number}" for item in built.parts for pin in item.pins
    }
    for item in built.parts:
        profile = book.get(item.symbol_ref)
        if profile is None:
            continue
        for pin in profile.pins:
            declared.update(
                f"{item.designator}.{token}"
                for token in pin_tokens(pin)
                # A token two different pins answer is not an identity anyone can
                # check: leaving it undeclared makes the refusal name it, rather
                # than letting an unverifiable expectation through.
                if pin_number_for(profile, token)
            )
    missing = [member for member in placeholders if member not in declared]
    if missing:
        # A spec member the pin table does not carry is a fact about the *library*
        # (a pin number the profile does not have), and it would make an island
        # expectation apply can never satisfy.
        raise DrawPlanError(
            "the circuit spec connects pin(s) the library symbol does not carry: "
            + ", ".join(sorted(missing))
            + " — the drawing would have a net with a member that does not exist"
        )

    # 534 final-name-clearance: the floor the modules could only see one at a time,
    # stated once over the whole plan. A refusal here is the plan's own geometry,
    # named row by row -- never a note, never a lower threshold. 572-G-2: the
    # posed body of every part rides on `built` (the stub chooser computed it),
    # so a carrier pair 543L declared -- mirrored pins of one part -- is read as
    # the pair it is; a part with no body box stays unexempt, and so does every
    # carrier that names no pin.
    duplicate_carriers = _duplicate_carrier_problems(built)
    if duplicate_carriers:
        raise DrawPlanError("; ".join(duplicate_carriers))

    digest = source_digest(
        layout.source.circuit_sha256,
        layout.source.presentation_sha256,
        layout.geometry_sha256(),
        candidate_index,
        table,
    )
    recorded = baseline or PlanDrawBaseline()
    if baseline_findings:
        # A plan that carries the findings it was built against has read them —
        # said here rather than left to the caller, because "no baseline was read"
        # and "the baseline was empty" are different claims (036's rule) and only
        # this flag tells apply which one it is holding.
        recorded.findings_read = True
    module_line = ", ".join(sorted(net.id for net in circuit.nets))
    return ChangePlan(
        source=PlanSource(
            input_sha256=digest,
            page_uuid=(baseline.page_uuid if baseline is not None else ""),
        ),
        target=PlanTarget(
            module=f"{module_label or presentation.grammar_ref} "
            f"({len(built.parts)} part(s); nets {module_line})",
        ),
        change=PlanChange(
            kind=DRAW_MODULE_KIND,
            candidate=int(candidate_index),
            layout_sha256=layout.geometry_sha256(),
            circuit_sha256=layout.source.circuit_sha256,
            presentation_sha256=layout.source.presentation_sha256,
            profile_hashes=table,
            draw_parts=built.parts,
            draw_wires=built.wires,
            draw_flags=built.flags,
            islands=islands,
            draw_baseline=recorded,
            draw_downgrades=built.downgrades,
            draw_notes=built.notes,
            baseline_findings=[str(item) for item in baseline_findings],
            draw_keep_names=bool(keep_names),
            attribute_moves=attribute_moves,
        ),
        preconditions=_preconditions(built, baseline, baseline_findings),
        expected_postcondition=_postconditions(built, islands),
    )

def agent_direct_plan(
    layout: LayoutPlan,
    circuit: CircuitSpec,
    presentation: PresentationSpec,
    profiles: Mapping[str, SymbolProfile],
    *,
    lcsc_by_part: Mapping[str, str] | None = None,
    values_by_part: Mapping[str, str] | None = None,
    pool: Iterable[str] = (),
    baseline: PlanDrawBaseline | None = None,
    baseline_findings: Sequence[str] = (),
    notes: Sequence[str] = (),
    page_box: tuple[float, float, float, float] | None = None,
) -> ChangePlan:
    """Direct 1:1 ``draw-module`` translation of an agent-adjusted layout.

    Bypasses :func:`module_plan`'s carrier/stub/rewrite passes: segments map 1:1
    to ``PlanDrawWire`` (``net``/``points`` unchanged), with ``purpose`` set to
    ``LABEL_WIRE_PURPOSES[1]`` exactly for the indices ``label_wire_indices``
    marks as label carriers and ``""`` elsewhere. Parts/flags reuse the same
    small helpers as ``module_plan``, and ``notes`` pass straight into
    ``change.draw_notes``. Labels are named through the carrier wire's own
    ``Name`` attribute moves (plus horizontal ``Name`` moves for non-ground
    flags), and 543I ``native_carrier_problems`` refuses an off-carrier visible
    label box offline here rather than landing it on the live page.
    """
    if not isinstance(layout, LayoutPlan):
        raise DrawPlanError(f"layout must be a LayoutPlan, got {type(layout).__name__}")
    if not layout.parts:
        raise DrawPlanError("the layout has no parts")
    if not layout.source.circuit_sha256 or not layout.source.presentation_sha256:
        raise DrawPlanError("the layout carries no source digests")
    name_problems = net_name_problems(layout)
    if name_problems:
        raise DrawPlanError("; ".join(name_problems))
    validate_layout_parts(layout, circuit)
    book = {str(key): value for key, value in dict(profiles).items()}
    table = profile_table(book)
    known = {ref for ref, _digest in table}
    lcsc = {str(k): str(v) for k, v in dict(lcsc_by_part or {}).items()}
    values = {str(k): str(v) for k, v in dict(values_by_part or {}).items()}
    built = _Built(notes=list(notes))
    built.downgrades.extend(
        note[len(DOWNGRADE_NOTE_PREFIX):] for note in layout.notes
        if note.startswith(DOWNGRADE_NOTE_PREFIX)
    )
    for ref in sorted({part.symbol_ref for part in layout.parts}):
        if ref not in known:
            raise DrawPlanError(f"layout symbol {ref!r} is not described by the library handed to this plan")
        digest = book[ref].geometry_hash()
        if any(p.symbol_hash != digest for p in layout.parts if p.symbol_ref == ref):
            raise DrawPlanError(f"layout was laid out against a different geometry hash for symbol {ref!r}")
    assignments = assign_designators(list(layout.parts), book, pool)
    for part, (part_id, prefix, designator) in zip(layout.parts, assignments):
        profile = book[part.symbol_ref]
        spec_part = circuit.part(part_id)
        if spec_part is None:
            raise DrawPlanError(f"the layout places {part_id!r}, which the circuit spec does not declare")
        number = lcsc.get(part_id) or spec_part.lcsc
        device_uuid, library_uuid = _spec_device_identity(spec_part, part_id)
        if not number and not (device_uuid and library_uuid):
            raise DrawPlanError(f"{part_id} has no LCSC number or verified deviceUuid+libraryUuid pair")
        value = values.get(part_id) or spec_part.value
        if not value:
            raise DrawPlanError(f"{part_id} has no value")
        built.parts.append(PlanDrawPart(
            spec_id=part_id, designator=designator, prefix=prefix, lcsc=number,
            device_uuid=device_uuid, library_uuid=library_uuid,
            mpn=spec_part.mpn, value=value, value_key=DRAW_VALUE_KEY,
            value_visible=part.value_visible,
            footprint=spec_part.params.get("footprint", "") if spec_part.params else "",
            symbol_ref=part.symbol_ref, symbol_hash=profile.geometry_hash(),
            x=part.x, y=part.y, rotation=part.rotation, mirror=part.mirror,
            pins=[
                PlanDrawPin(number=pin, dx=offset[0], dy=offset[1])
                for pin, offset in sorted(posed_pin_offsets(profile, part.rotation, part.mirror).items())
            ],
        ))
    tips = {item.spec_id: expected_pin_points(item) for item in built.parts}

    def pin_at(point) -> str:
        for spec_id, table_for_part in sorted(tips.items()):
            for number, spot in sorted(table_for_part.items()):
                if abs(spot[0] - point[0]) < 1e-6 and abs(spot[1] - point[1]) < 1e-6:
                    return f"{spec_id}.{number}"
        return ""

    carrier_set = label_wire_indices(layout)
    for index, segment in enumerate(layout.segments):
        if len(segment.points) < 2:
            raise DrawPlanError(f"net {segment.net!r} has a segment with fewer than 2 points")
        built.wires.append(PlanDrawWire(
            net=segment.net,
            points=[(point[0], point[1]) for point in segment.points],
            from_pin=pin_at(segment.points[0]),
            purpose=LABEL_WIRE_PURPOSES[1] if index in carrier_set else "",
        ))
    for symbol in layout.power_symbols:
        kind = flag_kind(symbol.net, symbol.symbol_ref)
        if not kind:
            raise DrawPlanError(f"flag on {symbol.net!r} ({symbol.symbol_ref!r}) is neither ground nor supply")
        built.flags.append(PlanDrawFlag(
            net=symbol.net, kind=kind, symbol_ref=symbol.symbol_ref,
            symbol_hash=symbol.symbol_hash, x=symbol.x, y=symbol.y,
            rotation=symbol.rotation, on_pin=pin_at((symbol.x, symbol.y)),
        ))
        if symbol.symbol_hash:
            if symbol.symbol_ref not in known or dict(table)[symbol.symbol_ref] != symbol.symbol_hash:
                raise DrawPlanError(f"flag symbol {symbol.symbol_ref!r} geometry hash differs from the library")
    carrier_problems = native_carrier_problems(
        layout.labels, built.wires, page_box,
        dict(getattr(built, "native_carrier_rows", {}) or {}),
    )
    if carrier_problems:
        raise DrawPlanError(
            "543I native carrier check refused agent_direct_plan offline (label name box "
            "leaves its carrier or the page): " + "; ".join(carrier_problems)
        )
    attribute_moves = (
        _native_attribute_moves(layout, built, presentation, book)
        if getattr(presentation, "text_placement", "") == TEXT_PLACEMENT_NATIVE
        else _automatic_pad_moves(layout, circuit, built, presentation, book)
    )
    if getattr(presentation, "text_placement", "") == TEXT_PLACEMENT_NATIVE:
        attribute_moves = [
            replace(m, rotation=0)
            if m.owner_kind == "wire" and m.role == "net" and m.value_visible is not False else m
            for m in attribute_moves
        ]
    attribute_moves.extend(_flag_name_attribute_moves(built, book))
    label_wires = sum(1 for wire in built.wires if is_label_wire(wire))
    built.notes.append(
        f"agent_direct_plan: direct 1:1 draw-module translation ({len(built.wires)} wire(s), "
        f"{label_wires} label carrier(s), {len(built.flags)} flag(s)); no module_plan "
        "carrier/rewrite pass, with native label/flag Name moves"
    )
    islands = islands_from_circuit(circuit, {p.spec_id: p.designator for p in built.parts}, book)
    if not islands:
        raise DrawPlanError("the circuit spec declares no nets with a pin of a placed part")
    recorded = replace(baseline) if baseline is not None else PlanDrawBaseline()
    if baseline_findings:
        recorded.findings_read = True
    module_line = ", ".join(sorted(net.id for net in circuit.nets))
    return ChangePlan(
        source=PlanSource(
            input_sha256=source_digest(
                layout.source.circuit_sha256, layout.source.presentation_sha256,
                layout.geometry_sha256(), 0, table,
            ),
            page_uuid=(baseline.page_uuid if baseline is not None else ""),
        ),
        target=PlanTarget(module=f"{presentation.grammar_ref} ({len(built.parts)} part(s); nets {module_line})"),
        change=PlanChange(
            kind=DRAW_MODULE_KIND, candidate=0,
            layout_sha256=layout.geometry_sha256(),
            circuit_sha256=layout.source.circuit_sha256,
            presentation_sha256=layout.source.presentation_sha256,
            profile_hashes=table, draw_parts=built.parts, draw_wires=built.wires,
            draw_flags=built.flags, islands=islands, draw_baseline=recorded,
            draw_downgrades=built.downgrades, draw_notes=built.notes,
            baseline_findings=[str(item) for item in baseline_findings],
            draw_keep_names=False,
            attribute_moves=attribute_moves,
        ),
        preconditions=_preconditions(built, baseline, baseline_findings),
        expected_postcondition=_postconditions(built, islands),
    )


def _native_stub_row(
    label: Any,
    stub: Sequence[Any],
    ink: Sequence[tuple[str, tuple[float, float, float, float]]],
    page_box: tuple[float, float, float, float] | None,
    wires: Sequence[PlanDrawWire],
) -> tuple[tuple[float, float, float, float] | None, str]:
    """Where a visible `native` label's row prints, once its stub is drawn (543H-2).

    ``label.bbox`` is the box the compiler reserved for the name, and the passing
    assumes the stub reaches it. It need not: a stub re-cast at landing
    (``labelPolicy.stubMin``, `--page-box`, or a carrier ladder whose first free
    rung is shorter than the reserved reach) stops where it stops, and an
    attribute row moved to the reservation then prints **off its own conductor** —
    on whatever ink is there. The measured case is `U1.RXD`: reserved centre
    ``x = 539``, drawn 40-unit stub ``(635, 740) -> (595, 740)``, so the row read
    as `RXD C3` beside `C3`'s designator while every other left-going name (TXD,
    D+, D-) printed on its own stub.

    The rule here is the carrier's, not the box's: **a visible native row must
    print on the stub the plan lands.** The box keeps its own size and its row
    (a horizontal name stays horizontal), and only its centre moves; the seats
    tried are the stub's last run, from the standoff the compiler's first rung
    asks for outwards, nearest the reserved centre first — the row moves as
    little as the stub allows. A seat is legal when the box

    * stands inside the stated sheet (543F: a row off the paper is a lint L10 /
      host `OBJECTOUTSIDESHEET`),
    * overlaps no other ink — another label's reservation, a part's
      reference/value row, a flag's name row, or another part's drawn body
      (:func:`_hard_ink_boxes` plus the bodies this plan places), and
    * is crossed by no conductor of **another** net (a name printed on a
      foreign wire is the 053Z defect, one layer down).

    A box already **on** the run is left alone and answered with ``(None, "")``:
    "on" is the row's band, not its centre — a row that overhangs the conductor's
    end by at most one glyph row (:data:`textmetrics.WIRE_NAME_ROW`) is the shape
    the host itself draws, and this pass does not move a drawing it has nothing to
    say about. What it does re-seat is a name parked beside its stub, with more
    than a row of empty paper between box and conductor. No seat at all is a named
    ``DrawPlanError`` — every candidate's measured blocker is in the sentence,
    never a quiet `ok`.

    The second return value is the clause the plan's own downgrade grows for a
    re-seated row, so the sentence and the move cannot disagree.
    """
    from .drawcompiler import LABEL_STRAIGHT_STANDOFF, TEXT_GAP

    points = [(float(point[0]), float(point[1])) for point in stub]
    if len(points) < 2:
        return None, ""
    near, tip = points[-2], points[-1]
    box = tuple(float(value) for value in label.bbox)
    width, height = box[2] - box[0], box[3] - box[1]
    centre = ((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0)
    horizontal = abs(tip[1] - near[1]) <= 1e-9
    if horizontal:
        low, high = sorted((near[0], tip[0]))
        on_line = abs(centre[1] - near[1]) <= 1e-6
        clear = max(low - box[2], box[0] - high, 0.0)
    else:
        low, high = sorted((near[1], tip[1]))
        on_line = abs(centre[0] - near[0]) <= 1e-6
        clear = max(low - box[3], box[1] - high, 0.0)
    # "On the carrier" is the row's **band**, not its centre: the host prints a
    # wire's name from the run's midpoint start-anchored, so a row that overhangs
    # the run's end by less than one glyph row is the host's own drawing and is
    # left exactly as it is (534 r25 / 053Z's measured rows). A row whose gap to
    # the run is wider than that band is a name parked beside its stub — the
    # `RXD`/`C3` shape, 44 units of empty paper between box and conductor.
    #
    # A box on a **different side** of the pin than the run the plan drew is not
    # this pass's question: the two disagree about which way the name leaves the
    # pin, and turning the name in place would be re-deciding the label, not
    # landing it (the page layer's `_reseat_native_labels` owns that axis). Only
    # a box on the stub's own line, stranded past the stub's end, is re-seated.
    if not on_line or clear <= textmetrics.WIRE_NAME_ROW:
        return None, ""
    length = high - low
    half = (width if horizontal else height) / 2.0
    standoff = (
        LABEL_STRAIGHT_STANDOFF
        if getattr(label, "stub", "") == "straight" else 0.0
    )
    inner = half + TEXT_GAP + standoff
    outer = length - half
    reserved = centre[0] if horizontal else centre[1]
    if horizontal:
        sign = 1.0 if tip[0] > near[0] else -1.0
    else:
        sign = 1.0 if tip[1] > near[1] else -1.0
    near_along = near[0] if horizontal else near[1]
    if outer < inner:
        # the run is shorter than the name: the name prints from the stub's own
        # end outwards (the host's short-wire row overhangs its run the same way),
        # and the seats march out to the stated reservation — the farthest the
        # compiler's own drawing put it — so a row the run cannot contain lands
        # no farther than where the page reserved it.
        stop = max(inner, abs(reserved - near_along))
        seats = [inner]
        reach = inner + DRAW_GRID
        while reach < stop - 1e-9:
            seats.append(reach)
            reach += DRAW_GRID
        seats.append(stop)
    else:
        seats = [inner]
        reach = inner + DRAW_GRID
        while reach < outer - 1e-9:
            seats.append(reach)
            reach += DRAW_GRID
        seats.append(outer)
    ordered = sorted(
        (near_along + sign * seat for seat in seats),
        key=lambda seat: abs(seat - reserved),
    )
    blockers: list[str] = []
    for seat in ordered:
        candidate = (
            (seat - width / 2.0, near[1] - height / 2.0,
             seat + width / 2.0, near[1] + height / 2.0)
            if horizontal else
            (near[0] - width / 2.0, seat - height / 2.0,
             near[0] + width / 2.0, seat + height / 2.0)
        )
        if page_box is not None and (
            candidate[0] < float(page_box[0]) - 1e-9
            or candidate[1] < float(page_box[1]) - 1e-9
            or candidate[2] > float(page_box[2]) + 1e-9
            or candidate[3] > float(page_box[3]) + 1e-9
        ):
            blockers.append(
                f"at {_box_text(candidate)} it leaves the sheet "
                f"{_box_text(tuple(float(value) for value in page_box))}"
            )
            continue
        # 543H-6: **every** seat is asked the same question the reservation was,
        # and the answer is the carrier's, not the ladder's. The short-run ladder
        # marches out to the reserved reach, and a reach of 96 over a 30-unit stub
        # would otherwise "re-seat" the name 54 units past its own conductor with
        # a sentence promising it was put back on the stub. A name may hang off a
        # stub's end — the host's own short-wire row does — but by no more than
        # the glyph row :data:`textmetrics.WIRE_NAME_ROW`, so a seat wider than
        # that is not a seat at all.
        off = (
            max(low - candidate[2], candidate[0] - high, 0.0) if horizontal
            else max(low - candidate[3], candidate[1] - high, 0.0)
        )
        if off > textmetrics.WIRE_NAME_ROW + 1e-9:
            band = (
                f"x {low:g}..{high:g} at y {near[1]:g}" if horizontal
                else f"y {low:g}..{high:g} at x {near[0]:g}"
            )
            blockers.append(
                f"at {_box_text(candidate)} it prints {off:g} units off the stub's "
                f"own row ({band}), wider than the "
                f"{textmetrics.WIRE_NAME_ROW:g}-unit band a name may overhang its "
                "carrier by"
            )
            continue
        clash = next(
            (
                f"{what} {_box_text(other)}"
                for what, other in ink
                if min(candidate[2], other[2]) - max(candidate[0], other[0]) > 0.0
                and min(candidate[3], other[3]) - max(candidate[1], other[1]) > 0.0
            ),
            None,
        )
        if clash is not None:
            blockers.append(f"at {_box_text(candidate)} it lands on {clash}")
            continue
        cut = None
        for wire in wires:
            if str(wire.net) == str(label.net):
                continue
            for head, tail in zip(wire.points, wire.points[1:]):
                chord = _segment_box_chord(
                    (float(head[0]), float(head[1])),
                    (float(tail[0]), float(tail[1])),
                    candidate,
                )
                if chord > 0.0:
                    cut = (
                        f"net {wire.net}'s conductor "
                        f"{_point_pair(head, tail)} runs {chord:.3g} units inside it"
                    )
                    break
            if cut is not None:
                break
        if cut is not None:
            blockers.append(f"at {_box_text(candidate)} {cut}")
            continue
        drawn = " → ".join(
            f"({point[0]:g}, {point[1]:g})" for point in points
        )
        note = (
            f" — that box stands off the {length:g}-unit stub this plan draws "
            f"({drawn}), so the name would print on no conductor of its own; the "
            f"printed row is re-seated onto the stub at {_box_text(candidate)} "
            "(same size, same row) and that is the position the plan's attribute "
            "move states (543H-2)"
        )
        return candidate, note
    raise DrawPlanError(
        f"net {label.net}: the label at ({float(label.x):g}, {float(label.y):g}) "
        f"reserved its name row at {_box_text(box)}, which the {length:g}-unit stub "
        f"this plan draws does not reach, and no seat on that stub is legal — "
        "the row would print off its own conductor, on another net's ink or off "
        "the sheet. Every seat tried: " + "; ".join(blockers)
    )


def native_carrier_settings(presentation: Any) -> bool:
    """543I: is the explicit visible-carrier construction stated?

    Both halves are the document's own statements: ``textPlacement:
    native-attr`` says the host prints the name (so a box is ink), and
    ``serviceLayout`` is the explicit construction opt-in the 543D/543H passes
    already read. A page that states only one — or neither — keeps the bytes it
    had.
    """
    return (
        getattr(presentation, "text_placement", "") == TEXT_PLACEMENT_NATIVE
        and getattr(presentation, "service_layout", None) is not None
    )


def _visible_native_label(label: Any) -> bool:
    return bool(
        getattr(label, "text_mode", "") == TEXT_MODE_NATIVE
        and getattr(label, "net", "")
    )


def _run_touch(first: tuple[Any, Any], second: tuple[Any, Any]) -> bool:
    """Do two axis-aligned runs meet (touch, overlap or cross)?"""
    (a, b), (c, d) = first, second
    a = (float(a[0]), float(a[1]))
    b = (float(b[0]), float(b[1]))
    c = (float(c[0]), float(c[1]))
    d = (float(d[0]), float(d[1]))
    first_vertical = abs(a[0] - b[0]) <= 1e-9
    second_vertical = abs(c[0] - d[0]) <= 1e-9
    if first_vertical and second_vertical:
        if abs(a[0] - c[0]) > 1e-6:
            return False
        low, high = sorted((a[1], b[1]))
        other_low, other_high = sorted((c[1], d[1]))
        return min(high, other_high) - max(low, other_low) >= -1e-6
    first_horizontal = abs(a[1] - b[1]) <= 1e-9
    second_horizontal = abs(c[1] - d[1]) <= 1e-9
    if first_horizontal and second_horizontal:
        if abs(a[1] - c[1]) > 1e-6:
            return False
        low, high = sorted((a[0], b[0]))
        other_low, other_high = sorted((c[0], d[0]))
        return min(high, other_high) - max(low, other_low) >= -1e-6
    if first_horizontal:
        horizontal, vertical = (a, b), (c, d)
    else:
        horizontal, vertical = (c, d), (a, b)
    low, high = sorted((horizontal[0][0], horizontal[1][0]))
    return (
        low - 1e-6 <= vertical[0][0] <= high + 1e-6
        and min(vertical[0][1], vertical[1][1]) - 1e-6
        <= horizontal[0][1]
        <= max(vertical[0][1], vertical[1][1]) + 1e-6
    )


def _native_carrier_run(
    label: Any, wires: Sequence[Any]
) -> tuple[int, int, tuple[float, float], tuple[float, float]] | None:
    """The wire and run whose line carries this label's anchor.

    One label names one conductor, and the run that matters is the one pointing
    at the label's own box: a label at an L-shaped carrier's corner has two runs
    through its anchor, and only the run on the box's side can print the name.
    The return is ``(wire index, run index, head, tail)`` as floats.
    """
    anchor = (float(label.x), float(label.y))
    box = tuple(float(value) for value in label.bbox)
    centre = ((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0)
    best: tuple[tuple[float, float], int, int, tuple[float, float], tuple[float, float]] | None = None
    for index, wire in enumerate(wires):
        if str(getattr(wire, "net", "")) != str(label.net):
            continue
        points = [(float(point[0]), float(point[1])) for point in wire.points]
        for run_index, (head, tail) in enumerate(zip(points, points[1:])):
            if not _on_polyline(anchor, [head, tail]):
                continue
            vx, vy = tail[0] - head[0], tail[1] - head[1]
            length = math.hypot(vx, vy)
            if length <= 1e-9:
                continue
            toward = (
                vx * (centre[0] - anchor[0]) + vy * (centre[1] - anchor[1])
            ) / length
            # The run that **holds the row** is the carrier; direction only breaks
            # the tie between two collinear runs that both leave the anchor (the
            # grown carrier keeps the old endpoint as a vertex, so both runs
            # point the same way and score the same).
            horizontal = abs(vy) <= 1e-9
            axis = 0 if horizontal else 1
            low, high = sorted((head[axis], tail[axis]))
            holds = (
                1.0 if low - 1e-6 <= centre[axis] <= high + 1e-6 else 0.0
            )
            key = (holds, toward)
            if best is None or key > best[0]:
                best = (key, index, run_index, head, tail)
    if best is None:
        return None
    _score, index, run_index, head, tail = best
    return index, run_index, head, tail


def _native_carrier_leg_hits(
    start: tuple[float, float],
    stop: tuple[float, float],
    wires: Sequence[Any],
    bodies: Mapping[str, tuple[float, float, float, float]],
    pins: Sequence[tuple[str, str, tuple[float, float]]],
    ink: Sequence[tuple[str, tuple[float, float, float, float]]],
    ignore_wire: int,
) -> str | None:
    """Why a straight leg is not free, or ``None`` (543I).

    A leg may not touch another conductor (a T joins two nets in this host's
    netlist, and two runs of one reversible net must stay apart), print through
    a part's body or a text row, land on a pin, or leave the page. Touching a
    text box's edge is not a hit — the chord measures interior ink.
    """
    for index, wire in enumerate(wires):
        if index == ignore_wire or len(wire.points) < 2:
            continue
        points = [(float(point[0]), float(point[1])) for point in wire.points]
        for head, tail in zip(points, points[1:]):
            if _run_touch((start, stop), (head, tail)):
                return (
                    f"net {wire.net}'s run ({head[0]:g}, {head[1]:g})-"
                    f"({tail[0]:g}, {tail[1]:g}) is on it"
                )
    for what, box in ink:
        if _segment_box_chord(start, stop, box) > 1e-6:
            return f"it prints through {what}"
    for designator, box in bodies.items():
        if _segment_box_chord(start, stop, box) > 1e-6:
            return f"it crosses the drawn body of {designator}"
    for designator, number, point in pins:
        spot = (float(point[0]), float(point[1]))
        if abs(spot[0] - start[0]) < 1e-6 and abs(spot[1] - start[1]) < 1e-6:
            continue
        if _on_polyline(spot, [start, stop]):
            return f"it lands on pin {designator}.{number}"
    return None


def _native_printed_row(
    label: Any, built: "_Built"
) -> tuple[float, float, float, float]:
    """The box a visible native label's row actually prints in (543I).

    `543H-2` re-seats a row onto the stub the plan drew, and that box is what
    `attributeMoves` states; the layout's reservation is paper nobody writes on
    for those labels. The gate has to read the same box, or it would judge a name
    against a position no reader sees.
    """
    laid = built.native_stub_rows.get(id(label))
    if laid is not None:
        return tuple(float(value) for value in laid[1])
    settled = built.native_carrier_rows.get(id(label))
    if settled is not None:
        return tuple(float(value) for value in settled)
    return tuple(float(value) for value in label.bbox)


def _reseat_carrier_rows(
    built: "_Built", label: Any, row: tuple[float, float, float, float]
) -> None:
    """Move this label's row into the books the carrier floor reads (572-G-1).

    ``_native_carrier_cover`` re-seats a visible name onto its own conductor, and
    ``native_carrier_rows`` is only where ``attributeMoves`` reads it. The
    duplicate-carrier floor (:func:`_duplicate_carrier_problems`) and the ride
    test (:func:`_same_net_carrier_gap`) read ``name_carriers``, which the label
    pass wrote with the layout's **reserved** box (053T: a ``native`` label's
    ``carrier_row`` *is* ``LayoutLabel.bbox``). A re-seated row therefore left
    that book stating a box nobody prints -- measured on 572-G, the seat was
    ``[185, 0, 215, 7]`` while the reservation stood at ``[380, 0, 410, 7]``, so
    the floor read ``gate_gap_AB = 134`` between two names whose real rows were
    **1** apart and refused nothing (``FALSE_GREEN``). Two carriers of one net
    under the ``L5_DUPLICATE_NET_GAP`` floor are one statement printed twice, so
    the box the floor measures has to be the box the plan prints.

    The entries moved are this label's **own**, located by the identities the
    plan already has -- never by position in a list:

    * ``carrier_owner`` when :func:`_place_label_stub` wrote the stub row and the
      carrier entry together (the label whose stub row the cover re-seats: its
      names were both written with the stub's host row, and both move);
    * otherwise the entry the label pass recorded for a visible `native` label
      riding a wire: ``(this net, "wire[i]", label.bbox)``. Exactly one entry is
      expected; if two entries carry that same key the match is **ambiguous** and
      neither is moved -- the floor then names that pair itself, which is the
      statement owed, rather than this repair silently rewriting a carrier whose
      row it did not measure.

    A visible `native` label whose row is seated here did **not** take a stub in
    the label pass (that path is 543H-2's and :func:`_native_carrier_cover` skips
    it at its ``native_stub_rows`` guard), so it has no stub row of its own and
    only the carrier entry moves.
    """
    name_position: int | None = None
    stub_position: int | None = None
    owned = built.carrier_owner.get(id(label))
    if owned is not None:
        name_position, stub_position = owned
    else:
        key = tuple(float(value) for value in label.bbox)
        matches = [
            index
            for index, (net, identity, box) in enumerate(built.name_carriers)
            if str(net) == str(label.net)
            and str(identity).startswith("wire[")
            and tuple(float(value) for value in box) == key
        ]
        if len(matches) == 1:
            name_position = matches[0]
    if name_position is not None and 0 <= name_position < len(built.name_carriers):
        net, identity, _old = built.name_carriers[name_position]
        built.name_carriers[name_position] = (net, identity, row)
    if stub_position is not None and 0 <= stub_position < len(built.label_stub_rows):
        what, _old = built.label_stub_rows[stub_position]
        built.label_stub_rows[stub_position] = (what, row)



def _native_wire_components(
    wires: Sequence[Any],
) -> dict[str, list[list[int]]]:
    """Per net, the connected groups of its plan wires (543I).

    Two wires are one run when any of their straight runs meet — a shared
    vertex, a collinear overlap or a T. That is the geometric reading the host
    itself has until something joins them, and it is the unit 543I names.
    """
    by_net: dict[str, list[int]] = {}
    for index, wire in enumerate(wires):
        if len(wire.points) >= 2:
            by_net.setdefault(str(wire.net), []).append(index)
    out: dict[str, list[list[int]]] = {}
    for net, members in by_net.items():
        parent = {index: index for index in members}

        def find(item: int) -> int:
            while parent[item] != item:
                parent[item] = parent[parent[item]]
                item = parent[item]
            return item

        runs = {
            index: [
                (float(head[0]), float(head[1]), float(tail[0]), float(tail[1]))
                for head, tail in zip(wires[index].points, wires[index].points[1:])
            ]
            for index in members
        }
        for position, left in enumerate(members):
            for right in members[position + 1:]:
                if any(
                    _run_touch(((a, b), (c, d)), ((e, f), (g, h)))
                    for a, b, c, d in runs[left]
                    for e, f, g, h in runs[right]
                ):
                    a, b = find(left), find(right)
                    if a != b:
                        parent[b] = a
        groups: dict[int, list[int]] = {}
        for index in members:
            groups.setdefault(find(index), []).append(index)
        out[net] = [sorted(group) for group in groups.values()]
    return out


def _native_carrier_cover(
    built: "_Built",
    layout: LayoutPlan,
    profiles: Mapping[str, SymbolProfile],
    stub_bodies: Mapping[str, tuple[float, float, float, float]],
    stub_pins: Sequence[tuple[str, str, tuple[float, float]]],
    page_box: tuple[float, float, float, float] | None,
) -> list[str]:
    """Make every visible native name print **on** its own carrier run (543I).

    The page's reserved box is a name placed *beside* a stub tip, and the host
    prints the attribute row where the plan moves it. On a 5-unit lead the row
    therefore stands in open paper with no conductor under it (P32's `A6`/`A7`),
    while a 60/55-unit lead whose row was suppressed reads as a bare wire
    (`B6`/`B7`). Both are the same defect at two layers: the row and the run it
    claims do not touch.

    The rule here is the plan's final geometry, and it repairs in the order the
    drawing reads:

    * a run **long enough** to hold the row moves the row onto itself — the
      smallest shift that puts the box inside the run, so the name keeps its
      side and its reading;
    * a run **shorter than its own name** grows along the same axis to the first
      ladder length (:data:`NATIVE_CARRIER_LENGTHS`) whose extra leg is clear,
      which is what turns a 5-unit nub into the 40-unit carrier 534's own stubs
      use;
    * neither is legal: the names are returned as problems for the caller's
      refusal, never quietly left off their conductor.

    Only the explicit path calls this (:func:`native_carrier_settings`), and
    every candidate leg/box is measured against the plan's own ink, bodies,
    pins, foreign wires and the sheet. Every **visible** `native` name is the
    subject, whether its net has one run or several (548D3D-P1E): Statement 1 of
    :func:`native_carrier_problems` has no single-run exemption, so a single-run
    net whose row stands past the run's end is repaired here like any other —
    P43's six names ride 40-unit runs that are their nets' only runs, and the
    split test used to leave every one of them to the gate's refusal. The split
    book is Statement 2's alone (one name per non-continuous run), and that
    statement is read on the gate's own geometry, not here.
    """
    from .drawcompiler import TEXT_GAP

    problems: list[str] = []
    for label in layout.labels:
        if not _visible_native_label(label):
            continue
        found = _native_carrier_run(label, built.wires)
        if found is None:
            continue
        index, _run_index, head, tail = found
        wire = built.wires[index]
        anchor = (float(label.x), float(label.y))
        if id(label) in built.native_stub_rows:
            # Its row was settled on the stub this plan drew (543H-2); re-seating
            # the layout box would move a reservation nobody prints.
            continue
        box = [float(value) for value in _native_printed_row(label, built)]
        horizontal = abs(head[1] - tail[1]) <= 1e-9
        axis = 0 if horizontal else 1
        other = 1 - axis
        low, high = sorted((head[axis], tail[axis]))
        box_low, box_high = sorted((box[axis], box[axis + 2]))
        if box_low >= low - 1e-6 and box_high <= high + 1e-6:
            continue
        ink = _hard_ink_boxes(layout, profiles, built, subject=label)
        if box_low >= high - 1e-6:
            side, edge, base = 1.0, high, low
        elif box_high <= low + 1e-6:
            side, edge, base = -1.0, low, high
        else:
            # The box straddles the run's end but is not contained: it is wider
            # than the run on both sides. Growing is the only repair.
            side, edge, base = 1.0, high, low
        if (high - low) >= (box_high - box_low) - 1e-6:
            # The run can hold the row: shift it in by the smallest amount.
            shift = (high - box_high) if side > 0 else (low - box_low)
            centre = (low + high) / 2.0
            shift_mid = centre - (box_low + box_high) / 2.0
            deltas = [
                (shift if axis == 0 else 0.0, shift if axis == 1 else 0.0),
                (shift_mid if axis == 0 else 0.0, shift_mid if axis == 1 else 0.0),
            ]
            seated = None
            for dx, dy in deltas:
                moved = (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)
                if page_box is not None and (
                    moved[0] < page_box[0] - 1e-9 or moved[1] < page_box[1] - 1e-9
                    or moved[2] > page_box[2] + 1e-9 or moved[3] > page_box[3] + 1e-9
                ):
                    continue
                if any(
                    min(moved[2], near[2]) - max(moved[0], near[0]) > 0.0
                    and min(moved[3], near[3]) - max(moved[1], near[1]) > 0.0
                    for _what, near in ink
                ):
                    continue
                crossing = None
                for other_index, other_wire in enumerate(built.wires):
                    if str(other_wire.net) == str(label.net):
                        continue
                    points = [
                        (float(point[0]), float(point[1]))
                        for point in other_wire.points
                    ]
                    for start, stop in zip(points, points[1:]):
                        if _segment_box_chord(start, stop, moved) > 1e-6:
                            crossing = (
                                f"net {other_wire.net}'s conductor "
                                f"({start[0]:g}, {start[1]:g})-"
                                f"({stop[0]:g}, {stop[1]:g})"
                            )
                            break
                    if crossing is not None:
                        break
                if crossing is not None:
                    continue
                seated = moved
                break
            if seated is None:
                problems.append(
                    f"net {label.net}: the visible name at "
                    f"({float(label.x):g}, {float(label.y):g}) reserved its box "
                    f"{_box_text(tuple(box))}, which overhangs the "
                    f"{high - low:g}-unit carrier, and no seat inside that run is "
                    "free of the page's own ink"
                )
                continue
            built.native_carrier_rows[id(label)] = seated
            # 572-G-1: the row that prints is the row the duplicate-carrier floor
            # has to measure. `native_carrier_rows` is only what `attributeMoves`
            # reads; the floor reads `name_carriers`, which still held the
            # layout's reservation -- 134 units of "clearance" between two names
            # whose rows printed 1 unit apart.
            _reseat_carrier_rows(built, label, seated)
            continue
        # The run is shorter than its own name: grow it along its own axis.
        target = (box_high + TEXT_GAP) if side > 0 else (box_low - TEXT_GAP)
        needed = abs(target - base)
        grown = None
        for length in NATIVE_CARRIER_LENGTHS:
            if length < needed - 1e-9:
                continue
            far = base + side * length
            if page_box is not None and not (
                page_box[axis] - 1e-9 <= far <= page_box[axis + 2] + 1e-9
            ):
                continue
            start = (edge, anchor[other]) if horizontal else (anchor[other], edge)
            stop = (far, anchor[other]) if horizontal else (anchor[other], far)
            if _native_carrier_leg_hits(
                start, stop, built.wires, stub_bodies, stub_pins, ink, index,
            ) is not None:
                continue
            grown = far
            break
        if grown is None:
            problems.append(
                f"net {label.net}: the visible name at "
                f"({float(label.x):g}, {float(label.y):g}) needs a carrier "
                f"covering {_box_text(tuple(box))}, but the {high - low:g}-unit run "
                "it rides cannot grow to any free rung (another conductor, part "
                "body, text row, pin or the sheet blocks every one)"
            )
            continue
        # Keep the label's own anchor a **vertex** of the carrier: insert the new
        # far end after it instead of moving it, so the label still sits at a
        # point the plan states (and every reader of "anchor on a wire vertex"
        # keeps working). The vertex has to stay **in place**: the run it ends is
        # only one leg of the polyline, and moving the corner to the far end
        # would swing the next leg off its axis (543I-5's middle-run counter-
        # example). Growing is therefore an insertion between the corner and its
        # outward neighbour, and the insertion is only legal while that
        # neighbour keeps the polyline orthogonal — a corner that turns, or a
        # neighbour the grown end would pass, is refused by name.
        moved: list[tuple[float, float]] = []
        replaced = False
        refused = ""
        for position, point in enumerate(wire.points):
            spot = (float(point[0]), float(point[1]))
            moved.append(spot)
            if replaced or not (
                abs(spot[axis] - edge) < 1e-6
                and abs(spot[other] - anchor[other]) < 1e-6
            ):
                continue
            updated = [spot[0], spot[1]]
            updated[axis] = grown
            far_point = (updated[0], updated[1])
            if position == 0:
                moved.insert(0, far_point)
            elif position == len(wire.points) - 1:
                moved.append(far_point)
            else:
                mate = None
                for offset in (1, -1):
                    neighbour = position + offset
                    if not 0 <= neighbour < len(wire.points):
                        continue
                    axis_value = float(wire.points[neighbour][axis])
                    other_value = float(wire.points[neighbour][other])
                    if (
                        abs(other_value - anchor[other]) <= 1e-6
                        and abs(axis_value - base) <= 1e-6
                    ):
                        mate = neighbour
                        break
                outward = None
                if mate is not None:
                    candidate = position + (-1 if mate == position + 1 else 1)
                    if 0 <= candidate < len(wire.points):
                        outward = float(wire.points[candidate][axis]), float(
                            wire.points[candidate][other]
                        )
                if outward is None or abs(outward[1] - anchor[other]) > 1e-6:
                    refused = (
                        f"net {label.net}: the visible name at "
                        f"({float(label.x):g}, {float(label.y):g}) needs a carrier "
                        f"covering {_box_text(tuple(box))}, but its {high - low:g}-unit "
                        "run ends at a corner whose next leg turns off the "
                        f"{'x' if horizontal else 'y'} axis: growing the run there "
                        "would leave a diagonal segment"
                    )
                    replaced = False
                    break
                if (outward[0] - grown) * side < -1e-6:
                    refused = (
                        f"net {label.net}: the visible name at "
                        f"({float(label.x):g}, {float(label.y):g}) needs a carrier "
                        f"covering {_box_text(tuple(box))}, but its {high - low:g}-unit "
                        "run ends at a corner and the grown end would pass the next "
                        "vertex, doubling back over the wire"
                    )
                    replaced = False
                    break
                if abs(outward[0] - grown) <= 1e-6:
                    # The neighbour already stands at the grown end: the run
                    # reaches it, and re-adding the point would duplicate it.
                    replaced = True
                    continue
                moved.append(far_point)
            replaced = True
        if not replaced:
            if refused:
                problems.append(refused)
            continue
        if any(
            abs(start[0] - stop[0]) > 1e-6 and abs(start[1] - stop[1]) > 1e-6
            for start, stop in zip(moved, moved[1:])
        ):
            problems.append(
                f"net {label.net}: the visible name at "
                f"({float(label.x):g}, {float(label.y):g}) cannot ride a carrier "
                f"covering {_box_text(tuple(box))} without an off-axis segment"
            )
            continue
        wire.points[:] = moved
    return problems


def native_carrier_problems(
    labels: Sequence[Any],
    wires: Sequence[Any],
    page_box: tuple[float, float, float, float] | None = None,
    rows: Mapping[int, Sequence[float]] | None = None,
) -> list[str]:
    """543I's gate: every visible native name prints on its run, every run named.

    Two statements, both about the plan's final geometry:

    1. a visible `native` label's row box must lie **inside** the run its anchor
       rides (the row may not stand off in open paper — P32's `A6`/`A7` were 8
       units past a 5-unit lead, which the old 10-unit band forgave);
    2. every **non-continuous** run of a net that has visible native names must
       carry one of them (P32's `B6`/`B7` were 60/55-unit leads whose only name
       was suppressed, leaving bare wires).

    Statement 1 has **no single-run exemption** (543I): a name box that left its
    own carrier is the same defect whether the net has one run or two — P35's
    `LED_A` row stood 12 units past its 30-unit stub, and "the net has only one
    run" was the excuse that let it through. Statement 2 stays about the
    non-continuous net, because "every run carries a name" only has a subject
    when there is more than one run. Flags and ordinary (non-`native`) labels are
    not this gate's subject either way. A page that states neither `native-attr`
    nor `serviceLayout` never reaches this pass.
    """
    components = _native_wire_components(wires)
    split = {net for net, groups in components.items() if len(groups) > 1}
    problems: list[str] = []
    visible: list[Any] = []
    for label in labels:
        if not _visible_native_label(label):
            continue
        visible.append(label)
        found = _native_carrier_run(label, wires)
        if found is None:
            problems.append(
                f"net {label.net}: the visible name at "
                f"({float(label.x):g}, {float(label.y):g}) rides no conductor of "
                "its own — nothing prints it on a wire"
            )
            continue
        index, _run_index, head, tail = found
        horizontal = abs(head[1] - tail[1]) <= 1e-9
        axis = 0 if horizontal else 1
        low, high = sorted((head[axis], tail[axis]))
        stated = (rows or {}).get(id(label))
        box = [
            float(value) for value in (stated if stated is not None else label.bbox)
        ]
        box_low, box_high = sorted((box[axis], box[axis + 2]))
        if box_low < low - 1e-6 or box_high > high + 1e-6:
            problems.append(
                f"net {label.net}: the visible name at "
                f"({float(label.x):g}, {float(label.y):g}) prints at "
                f"{_box_text(tuple(box))}, which is not on the "
                f"{'x' if horizontal else 'y'} {low:g}..{high:g} run of "
                f"wire[{index}] that carries it"
            )
        if page_box is not None and (
            box[0] < page_box[0] - 1e-9 or box[1] < page_box[1] - 1e-9
            or box[2] > page_box[2] + 1e-9 or box[3] > page_box[3] + 1e-9
        ):
            problems.append(
                f"net {label.net}: the visible name at "
                f"({float(label.x):g}, {float(label.y):g}) leaves the sheet "
                f"({_box_text(tuple(box))})"
            )
    named = sorted({str(label.net) for label in visible if str(label.net) in split})
    for net in named:
        groups = components.get(net, [])
        for component in groups:
            anchors = [
                (float(label.x), float(label.y))
                for label in visible if str(label.net) == net
            ]
            covered = any(
                _on_polyline(anchor, [
                    (float(point[0]), float(point[1]))
                    for point in wires[index].points
                ])
                for anchor in anchors
                for index in component
            )
            if covered:
                continue
            described = ", ".join(
                "(" + " → ".join(
                    f"{float(point[0]):g}, {float(point[1]):g}"
                    for point in wires[index].points
                ) + ")"
                for index in sorted(component)
            )
            problems.append(
                f"net {net}: run {described} has no visible name — a suppressed "
                "duplicate leaves it a bare wire, and the runs do not meet"
            )
    return problems


def _declared_row_moved(
    profile: SymbolProfile,
    part: LayoutPart,
    text: LayoutText,
) -> bool:
    """Compare lower-left anchors at the placed part's actual rotation and mirror.

    A profile can declare anchors for only some poses. Keep the existing
    no-write behavior when the current row has no measured anchor.
    """
    for kind, _text, box in textmetrics.symbol_rows(
        profile, (part.x, part.y),
        reference=text.text if text.kind == "reference" else "",
        value=text.text if text.kind == "value" else "",
        pose=part,
    ):
        if kind != text.kind:
            continue
        return (
            abs(float(box[0]) - float(text.bbox[0])) > 1e-6
            or abs(float(box[1]) - float(text.bbox[1])) > 1e-6
        )
    return False


def _automatic_pad_moves(
    layout: LayoutPlan, circuit: CircuitSpec, built: "_Built",
    presentation: PresentationSpec, book: Mapping[str, SymbolProfile],
) -> list[PlanAttributeMove]:
    """Recheck the original two covered tips after layout serialization.

    Restrict the native pass to moved part attributes. This cannot introduce
    label moves or reinterpret a replayed drawing as a compiler repair.
    """
    from .drawcompiler import _allows_pad_repair, _both_pads_covered

    if not (layout.route_declared and layout.route == ROUTE_AUTOMATIC
            and _allows_pad_repair(presentation)):
        return []
    affected = set()
    for part in layout.parts:
        spec = circuit.part(part.part_id)
        profile = book.get(part.symbol_ref)
        if (spec and profile and _both_pads_covered(
                profile, part, (part.x, part.y), part.part_id, spec.value)):
            affected.add(part.part_id)
    if not affected:
        return []
    rows = [text for text in layout.texts if text.part_id in affected]
    return _native_attribute_moves(replace(layout, texts=rows, labels=[]), built, presentation, book)


def _flag_name_attribute_moves(
    built: "_Built",
    book: Mapping[str, SymbolProfile],
) -> list[PlanAttributeMove]:
    """Horizontal `Name` moves for non-ground flags (`owner_kind="flag"`, v1 pose).

    A rotated flag's child `Name` inherits the flag's rotation; `draw apply`
    moves it back to `rotation=0, alignMode=3` (`LEFT_BOTTOM`, so `x/y` is the
    row box's lower-left). Target x/y use the measured host contract
    (`docs/verification/draw-bb47-1228/contract/CONTRACT.md` §1: 12-unit gap from
    the bar, 5-grid snapping). Ground flags print no name and are skipped, and
    `built.flags` order is `draw_flags`/`layout.power_symbols` order 1:1.
    """
    def _r5(v: float) -> float:
        return float(round(v / 5.0) * 5)

    def _c5(v: float) -> float:
        return float(math.ceil(v / 5.0 - 1e-9) * 5)

    def _f5(v: float) -> float:
        return float(math.floor(v / 5.0 + 1e-9) * 5)

    moves: list[PlanAttributeMove] = []
    for index, flag in enumerate(built.flags):
        if flag.kind == DRAW_FLAG_GROUND or flag.kind == "Ground" or not flag.net:
            continue
        profile = book.get(flag.symbol_ref)
        if profile is None or profile.body is None:
            continue
        glyph = flag_glyph_box(
            profile, rotation=flag.rotation,
            anchor=(float(flag.x), float(flag.y)),
        )
        if glyph is None:
            continue
        gx0, gy0, gx1, gy1 = (float(v) for v in glyph)
        bcx, bcy = (gx0 + gx1) / 2.0, (gy0 + gy1) / 2.0
        dx, dy = bcx - float(flag.x), bcy - float(flag.y)
        w = float(textmetrics.render_width(flag.net))
        h = 11.0
        if abs(dx) >= abs(dy) and abs(dx) > 1e-9 and dx >= 0:
            tx, ty = _c5(gx1 + 12.0), _r5(bcy - 5.5)
        elif abs(dx) > abs(dy) and dx < 0:
            tx, ty = _f5(gx0 - 12.0 - w), _r5(bcy - 5.5)
        elif dy > 0:
            tx, ty = _r5(bcx - w / 2.0), _c5(gy1 + 12.0)
        else:
            tx, ty = _r5(bcx - w / 2.0), _f5(gy0 - 12.0 - h)
        moves.append(PlanAttributeMove(
            owner_kind="flag", flag_index=index, role="net",
            x=tx, y=ty, rotation=0, align_mode=3,
        ))
    return moves


def _native_attribute_moves(
    layout: LayoutPlan,
    built: "_Built",
    presentation: PresentationSpec,
    book: Mapping[str, SymbolProfile],
) -> list[PlanAttributeMove]:
    """The `attributeMoves` a `native-attr` page states (053S).

    Two kinds, both targets the layout already reserved:

    * a part's ``reference``/``value`` row on a stated side, a profile without
      declared rows, or a declared row moved off its measured anchor (068E).
    * a label's net name — the wire the plan lands as the label (`is_label_wire`)
      that the label's anchor lies on. The target is the reserved row box's
      lower-left corner with `alignMode` = `LEFT_BOTTOM` (3), matching how the
      host anchors an attribute row (`textmetrics.host_row_box`).

    053V adds the third kind: a label the compiler marked
    `text_mode="native-hidden"` (a duplicate name of a net whose runs do not
    meet) states a **version-2** move with `to.valueVisible: false` and no pose —
    the row stays where the host put it, and only its visibility changes. Its
    carrier is resolved exactly like a visible label's, so the row addressed is
    the wire's own `Name` attribute; the wire's net, the label and the conductors
    are untouched, which is what keeps the netlist byte-identical (053U).

    Ambiguity is a refusal, never a guess: a label whose anchor is on no label
    wire, on two of them, or two labels landing on one wire cannot say which
    attribute row the plan means. This pass does **not** call `createNetLabel`
    or bend anything; the caller keeps the plan and the page untouched.
    """
    stated = presentation.part_texts
    placed = {part.part_id: part for part in layout.parts}
    moves: list[PlanAttributeMove] = []
    for text in layout.texts:
        if text.kind not in ("reference", "value") or not text.part_id:
            continue
        part = placed.get(text.part_id)
        profile = book.get(part.symbol_ref) if part is not None else None
        if (part is not None and profile is not None and profile.texts
                and text.part_id not in stated
                and not _declared_row_moved(profile, part, text)):
            continue
        # 543I-6I: the host prints a part's row **from the ATTR's X/Y as the
        # row's lower-left corner** (`textmetrics.host_row_box`'s own contract,
        # and the box `readability`/`drawlint` measure the landed page with), so
        # the move this pass writes is the layout box's **lower-left**. It used to
        # write `text.x/text.y`, which `_part_texts` sets to the box *centre* — a
        # second anchor convention in the same row, half a row off the ink the
        # compiler reserved and the gate measures. Measured on the CH343 at
        # doubled pin pitch: the derived ink box covered `U1.4`, `V3`'s pad was
        # refused as a wall, and the stated service interval was lost.
        x = float(text.bbox[0])
        y = float(text.bbox[1])
        moves.append(PlanAttributeMove(
            owner_kind="part", spec_id=text.part_id, role=text.kind, x=x, y=y,
        ))
    claimed: dict[int, str] = {}
    for label in layout.labels:
        # A net carried by a flag has no label primitive on this host (the plan
        # says so in its own downgrades), so there is no name row to move.
        if any(flag.net == label.net for flag in built.flags):
            continue
        anchor = (label.x, label.y)
        hits = [
            index for index, wire in enumerate(built.wires)
            if is_label_wire(wire)
            and wire.net == label.net
            and _on_polyline(anchor, wire.points)
        ]
        if len(hits) > 1 and native_carrier_settings(presentation):
            # 543I: two islands name one net at the **shared port**, so their
            # carriers meet at the label's anchor and the anchor lies on both. On
            # the explicit path the row belongs to the carrier on its own box's
            # side (`_native_carrier_run`), not to "the only wire there is" — the
            # two module views keep one printed name each and no wire is joined.
            chosen = _native_carrier_run(
                label, [built.wires[index] for index in hits],
            )
            if chosen is not None:
                hits = [hits[chosen[0]]]
        if len(hits) != 1:
            found = (
                "no label wire of that net passes through it"
                if not hits else
                "it lies on " + ", ".join(f"wire[{index}]" for index in hits)
            )
            raise DrawPlanError(
                f"net {label.net}: the label at ({label.x:g}, {label.y:g}) cannot be "
                f"moved by native text placement — {found}. `textPlacement: "
                "native-attr` moves a net name only when exactly one label wire "
                "carries it, so this plan is refused rather than one carrier being "
                "picked (053S: native label ambiguity)"
            )
        index = hits[0]
        if index in claimed:
            raise DrawPlanError(
                f"net {label.net}: the label at ({label.x:g}, {label.y:g}) and the "
                f"label of net {claimed[index]!r} both land on wire[{index}] — two "
                "names on one conductor cannot say which attribute row "
                "`textPlacement: native-attr` moves, so the plan is refused "
                "(053S: native label ambiguity)"
            )
        claimed[index] = str(label.net)
        if _label_is_hidden(label):
            moves.append(PlanAttributeMove(
                owner_kind="wire", wire_index=index, role="net",
                move_version=2, value_visible=False,
            ))
            continue
        # 543H-2: a row the landing pass re-seated onto the stub it drew is taken
        # from that box, not from the layout's reservation — the two are the same
        # box for every label whose stub reaches it (that is why the pass answers
        # ``None`` there), and they differ exactly where the reservation would
        # have printed the name off its own conductor. The row is only used for
        # the carrier its geometry was measured on: `_drop_covered_runs` and
        # `_cut_at_flag_attachments` ran between that measurement and this index.
        laid = built.native_stub_rows.get(id(label))
        row = built.native_carrier_rows.get(id(label), label.bbox)
        if laid is not None and len(laid[0]) == len(built.wires[index].points):
            same = all(
                abs(float(a[0]) - float(b[0])) <= 1e-9
                and abs(float(a[1]) - float(b[1])) <= 1e-9
                for a, b in zip(laid[0], built.wires[index].points)
            )
            if same:
                row = laid[1]
        # The host anchors a `Name` row at its `(x, y)` under `alignMode`, not
        # by centring on it: `LEFT_BOTTOM` (3) plus the row box's lower-left
        # matches `textmetrics.host_row_box` (and the part rows above). Writing
        # the box centre with default alignment shifts the ink off the row.
        moves.append(PlanAttributeMove(
            owner_kind="wire", wire_index=index, role="net",
            x=float(row[0]),
            y=float(row[1]),
            align_mode=3,
        ))
    return moves


def _label_is_hidden(label: Any) -> bool:
    """Does this label keep its net but print **no** text (053V)?

    `text_mode="native-hidden"` is the duplicate name of a net whose runs do not
    meet: the label stays in the plan (its wire keeps the net, and the editor's
    project-wide netlist merges same-named runs), while a version-2 move sets
    `valueVisible: false` on that wire's own `Name` row. Nothing is deleted and
    no wire is added across the runs.
    """
    return getattr(label, "text_mode", "") == TEXT_MODE_NATIVE_HIDDEN


def _label_prints_native_text(label: Any) -> bool:
    """Is this label's name an **attribute row** rather than a wire-midpoint row?

    True for both 053T's visible `native` and 053V's `native-hidden`: the row lives
    at the label's own box (or is suppressed there), so the conductor's midpoint
    row is never the thing the host prints.
    """
    return getattr(label, "text_mode", "") in (
        TEXT_MODE_NATIVE, TEXT_MODE_NATIVE_HIDDEN,
    )


def _label_stub(label: Any) -> tuple[float, float]:
    """The far end of a label's name stub: out of the anchor, towards its text.

    The direction is the one the compiler put the text box in (the anchor is the
    electrical point, the box is where the room was reserved), read off the box's
    centre along its dominant axis; the length is :data:`LABEL_STUB_LENGTH`, or
    the box's own reach in that direction when that is shorter — never less than
    one lattice step, and always a whole number of them, so the stub's end stays
    on the lattice the anchor is on.

    099d: this is the **preferred** candidate only. A stub that lands on or
    crosses another net's conductor is a short in this host's netlist (measured:
    the V3 wire merged into RXD), so :func:`_place_label_stub` tries the other
    directions, the other lengths and 099f's bent runs, and refuses the drawing
    when none is free.
    """
    run = _label_stub_candidates(label)[0]
    return run.points[-1]


def _label_stub_candidates(
    label: Any, *, near_stagger: bool = False,
    ink: Sequence[tuple[str, tuple[float, float, float, float]]] = (),
) -> list[_StubRun]:
    """The runs a label's name stub is tried as, preferred and simplest first.

    Three rungs, and the order is the whole point of it:

    1. **straight, preferred first** — the label's own text side at
       :data:`LABEL_STUB_LENGTH` (or the box's reach when that is shorter), then
       the same length along the rest of the compass, then the
       :data:`LABEL_STUB_LENGTHS` rungs in all four directions. A drawing whose
       stub was free before lands on exactly the point 057 gave it (099d's
       zero-movement rule). 053J: on the page path, where the document states
       exactly this batch's floor (:data:`LABEL_STUB_MIN`, 40) and a centred row
       and the side is horizontal, that first loop opens with two **column
       leads** instead — the head and the head plus
       :data:`LABEL_STUB_COLUMN_PITCH`, alternated by the pin's own row so
       neighbours print in two x bands — and then repeats the old ladder
       unchanged. Any other stated floor keeps the old ladder point for point;
    2. **bent, towards the label** (099f) — one perpendicular step out
       (:data:`LABEL_STUB_STEPS`) and then the same length ladder along the
       preferred side, for the case a straight run cannot get out at all: 099e's
       RXD had a foreign wire one lattice step from its pin, every straight rung
       landed on it, and the only free straight run left pointed *into* the
       symbol. The bent run is the shape a human draws there (069 sec.10's flag
       lead), and it puts the name back on the side the label's box is on;
    3. nothing else: a stub that can take none of them is refused, never drawn
       across another net's conductor.

    Each segment of a bent run is checked on its own — a two-segment run that is
    clear at the corner and blocked on the far leg is blocked, not half-drawn.
    """
    x, y = float(label.x), float(label.y)
    box = label.bbox
    cx, cy = (box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0
    dx, dy = cx - x, cy - y
    if abs(dx) >= abs(dy) and abs(dx) > 1e-9:
        preferred = (1.0 if dx > 0 else -1.0, 0.0)
        reach = (box[2] - x) if dx > 0 else (x - box[0])
    elif abs(dy) > 1e-9:
        preferred = (0.0, 1.0 if dy > 0 else -1.0)
        reach = (box[3] - y) if dy > 0 else (y - box[1])
    else:
        preferred, reach = (0.0, 1.0), LABEL_STUB_LENGTH
    straight = getattr(label, "stub", "auto") == "straight"
    lead: list[float] = []
    if straight:
        lengths = list(LABEL_STUB_LENGTHS_STRAIGHT)
    else:
        # 536: a name must stand off the pin it names. The pin's own number is
        # printed in the 9.5-unit band between the tip and the drawn body
        # (`profile.pins[*].length`), so a stub under `LABEL_STUB_MIN` leaves the
        # row four units from that number and the page reads as `RI14` — the
        # measured shape 岳 sent on 2026-11-01. The box's own reach is honoured
        # when it is longer than the minimum; when it is shorter the minimum
        # wins, and a label that cannot leave its pin at the minimum is refused
        # rather than stamped onto the pin.
        # 053f: the floor is the **document's** statement, not the compiler's.
        # ``stub_min == 0`` is the reading every spec written before the key had,
        # and it is restored here exactly — `max(DRAW_GRID, ...)`, whose answer
        # for a short text box is DRAW_GRID (10), which is what 057 measured and
        # what 534's page was drawn with. A stated minimum raises the head of the
        # ladder (536's shape) without touching the rungs below it: the short
        # rungs stay as the fallback a crowded column needs.
        stub_min = float(getattr(label, "stub_min", 0.0) or 0.0)
        shortest = max(
            stub_min if stub_min > 0.0 else DRAW_GRID,
            (min(LABEL_STUB_LENGTH, max(DRAW_GRID, reach)) // DRAW_GRID) * DRAW_GRID,
        )
        lengths = []
        # 536 fix r1: the floor is the ladder's **head**, not a filter over every
        # rung — the short rungs stay as the fallback a crowded column needs
        # (the CH343's right side has no legal 40 for TXD in any direction: the
        # body, GND's lead and +5V's lead close the four sides at 40, and only
        # the short rung fits). Enforcing the floor over the whole ladder was
        # measured to refuse the page outright (2026-11-01), so a drawn short
        # stub is a page that could not be drawn otherwise, not a preference.
        for rung in (shortest, *LABEL_STUB_LENGTHS,
                     DRAW_GRID * 12, DRAW_GRID * 16):
            if rung not in lengths:
                lengths.append(rung)
        # 053J: **two columns**, taken alternately down a page. A column of
        # labels that all leave their pins by the same rung prints every name in
        # one x band, so six rows on a 10-unit pitch read as one wall of text
        # (the CH343's left side, measured 2026-11-03: six 40-unit stubs, all
        # names in the same band). A pin whose row is even on the printed row
        # pitch takes the deeper rung first, the next one takes the head, so
        # neighbours print in two bands. The switch is the pin's own row on the
        # printed row pitch — no net name, no part, no hard-coded coordinate is
        # read — and it is offered only where the document states exactly this
        # batch's floor (:data:`LABEL_STUB_MIN`, 40) and a centred row, only on
        # the page path, only on a horizontal side, and only when the deep rung
        # is one the ladder does not already have. Any other stated floor (10,
        # 30, 60, 80 …) keeps its old candidates in their old order: the ladder
        # head is the whole of that document's statement, and 053J measured a
        # second column at 40 only. Every old candidate stays, in its old order,
        # right after the two leads.
        if (
            near_stagger
            and stub_min == LABEL_STUB_MIN
            and _label_row_model(label) == "centered"
            and preferred[1] == 0.0
        ):
            deep = shortest + LABEL_STUB_COLUMN_PITCH
            # 053J/lint: the deep rung may not leave the sheet. The page's origin
            # is x = 0, so a left-hand column whose pin is closer to it than the
            # depth itself has no room for a second column — H3's pins at x = 60
            # would put the far end at -40 (`evidence/534j/lint.json`, L10) — and
            # the whole ladder stays exactly as it was. Nothing here names a
            # part, a net or a coordinate: only the room between the anchor and
            # the origin. A right-hand side is unchanged.
            if deep not in lengths and (preferred[0] > 0.0 or x >= deep):
                head = lengths[0]
                lead = (
                    [deep, head]
                    if not int(round(y / textmetrics.WIRE_NAME_ROW)) % 2
                    else [head, deep]
                )
    directions = [preferred] + [
        item for item in _LABEL_STUB_DIRECTIONS if item != preferred
    ]
    anchor = (x, y)
    out: list[_StubRun] = []
    # The label's own side, straight — 057's rung, and the *first* candidate, so
    # a drawing whose stub was free lands on exactly the point 057 gave it. 053J
    # puts the two column leads in front (empty off the page path).
    for length in lead + [rung for rung in lengths if rung not in lead]:
        far = (round(x + preferred[0] * length, 6),
               round(y + preferred[1] * length, 6))
        out.append(_StubRun(
            points=(anchor, far), side=preferred,
            shape=f"{_direction_text(preferred)} {length:g}",
            family=f"straight {_direction_text(preferred)}",
        ))
    if straight:
        # 534C: every straight direction at the uniform minimum before a bend.
        for direction in directions[1:]:
            for length in lengths:
                far = (round(x + direction[0] * length, 6),
                       round(y + direction[1] * length, 6))
                out.append(_StubRun(
                    points=(anchor, far), side=direction,
                    shape=f"{_direction_text(direction)} {length:g}",
                    family=f"straight {_direction_text(direction)}",
                ))
    # Then the bent runs, before any straight run that would carry the name to
    # another side of the pin (099f): "aside one step, then out to the label" is
    # where the label's box is, and 099e measured what the alternative looks
    # like — a 5-unit stub into the symbol, with the host drawing the name over
    # its own edge.
    across = (0.0, 1.0) if preferred[0] != 0.0 else (1.0, 0.0)
    for step in LABEL_STUB_STEPS:
        for sign in (1.0, -1.0):
            corner = (round(x + across[0] * sign * step, 6),
                      round(y + across[1] * sign * step, 6))
            for length in lengths:
                far = (round(corner[0] + preferred[0] * length, 6),
                       round(corner[1] + preferred[1] * length, 6))
                step_side = _direction_text((across[0] * sign, across[1] * sign))
                out.append(_StubRun(
                    points=(anchor, corner, far), side=preferred,
                    shape=(
                        f"{step_side} {step:g} then "
                        f"{_direction_text(preferred)} {length:g}"
                    ),
                    family=f"bent {step_side} then {_direction_text(preferred)}",
                ))
    # 534 r19: the **four-point** form -- a short run on the pin's own side, then the
    # perpendicular step, then the outward run that owns the longest segment. 099f's
    # three-point bend steps aside *at the pin*, so its row still starts on the pin's
    # band; keeping the near run first and stepping after it is what moves the row one
    # band over while the name still leaves by the side its box is on. Kept after every
    # existing shape, so a drawing whose stub was free cannot move.
    for step in LABEL_STUB_STEPS:
        for sign in (1.0, -1.0):
            stepped = (across[0] * sign, across[1] * sign)
            near = (round(x + preferred[0] * DRAW_GRID, 6),
                    round(y + preferred[1] * DRAW_GRID, 6))
            corner = (round(near[0] + stepped[0] * step, 6),
                      round(near[1] + stepped[1] * step, 6))
            for length in lengths:
                if length <= step:
                    continue          # the outward run must own the longest segment
                far = (round(corner[0] + preferred[0] * length, 6),
                       round(corner[1] + preferred[1] * length, 6))
                out.append(_StubRun(
                    points=(anchor, near, corner, far), side=preferred,
                    shape=(
                        f"{_direction_text(preferred)} {DRAW_GRID:g} then "
                        f"{_direction_text(stepped)} {step:g} then "
                        f"{_direction_text(preferred)} {length:g}"
                    ),
                    family=f"stagger {_direction_text(stepped)}",
                ))
    # Only then the rest of the compass: a stub on another side of the pin still
    # names the net, which is what the stub is for.
    for length in lengths:
        for direction in directions[1:]:
            far = (round(x + direction[0] * length, 6),
                   round(y + direction[1] * length, 6))
            out.append(_StubRun(
                points=(anchor, far), side=direction,
                shape=f"{_direction_text(direction)} {length:g}",
                family=f"straight {_direction_text(direction)}",
            ))
    # 534 r23: the **near-length stagger** — a long run on the pin's own side,
    # then the perpendicular step, then the outward run that owns the longest
    # segment. It is offered **after every shape above** and only on the page path
    # (`near_stagger`, set by the strict caller), so a drawing the old ladder
    # already served cannot move and the 099d/099f synthetic callers keep their
    # ladder byte for byte. r19's stagger steps aside after one lattice step, so
    # its corner never leaves the pin's own band and a sealed band is unescapable;
    # the near run carries the corner past a neighbouring row's x-range while the
    # printed row stays horizontal and outward. The rungs are the grid's own
    # multiples and nothing here reads a net, a part or a coordinate; every
    # candidate still walks the body/pin/foreign-wire checks and the strict text
    # floor in `_place_label_stub`.
    if near_stagger:
        for near in (4 * DRAW_GRID, 6 * DRAW_GRID, 8 * DRAW_GRID):
            for step in LABEL_STUB_STEPS:
                for sign in (1.0, -1.0):
                    stepped = (across[0] * sign, across[1] * sign)
                    base = (round(x + preferred[0] * near, 6),
                            round(y + preferred[1] * near, 6))
                    corner = (round(base[0] + stepped[0] * step, 6),
                              round(base[1] + stepped[1] * step, 6))
                    for length in lengths:
                        if length <= max(near, step):
                            continue    # the outward run must own the longest segment
                        far = (round(corner[0] + preferred[0] * length, 6),
                               round(corner[1] + preferred[1] * length, 6))
                        out.append(_StubRun(
                            points=(anchor, base, corner, far), side=preferred,
                            shape=(
                                f"{_direction_text(preferred)} {near:g} then "
                                f"{_direction_text(stepped)} {step:g} then "
                                f"{_direction_text(preferred)} {length:g}"
                            ),
                            family=f"near stagger {_direction_text(stepped)}",
                        ))
    if near_stagger and ink and preferred[1] == 0.0:
        # A fixed text row can seal every ladder above while leaving one narrow
        # escape: step out by one grid **before** its near edge, then move the
        # printed row just past its far edge.  The offset is derived from that
        # row, not added as another guessed length: an anchored horizontal name
        # occupies ``corner_y .. corner_y + WIRE_NAME_ROW`` (the centred model is
        # half a row either side), so clearing a reservation at ``box[1]`` needs
        # ``y + row_edge - box[1]`` units upwards.  Round *up* to the existing
        # drawing grid; boundary contact remains legal under the same hard-ink gate.
        # This is the last rung, so every page an earlier shape served is unchanged.
        steps: dict[float, set[float]] = {
            1.0: set(LABEL_STUB_STEPS), -1.0: set(LABEL_STUB_STEPS),
        }
        row_edge = (
            textmetrics.WIRE_NAME_ROW if _label_row_model(label) == "anchored"
            else textmetrics.WIRE_NAME_ROW / 2.0
        )
        for _what, box in ink:
            required = {
                -1.0: y + row_edge - box[1],
                1.0: box[3] - y + (
                    textmetrics.WIRE_NAME_ROW / 2.0
                    if _label_row_model(label) == "centered" else 0.0
                ),
            }
            for sign, distance in required.items():
                if distance <= 0.0:
                    continue
                step = math.ceil((distance - 1e-9) / DRAW_GRID) * DRAW_GRID
                if DRAW_GRID < step <= max(lengths):
                    steps[sign].add(step)
        near = DRAW_GRID
        # The escape may also have to carry its midpoint past a row already
        # taken.  Reuse the straight carrier's existing long rungs for this last
        # family only; the ordinary stub ladder keeps its original reach.
        detour_lengths = sorted({*lengths, *LABEL_STUB_LENGTHS_STRAIGHT})
        exit_start = len(out)
        for near_sign in (1.0, -1.0):
            lead = (preferred[0] * near_sign, preferred[1] * near_sign)
            base = (round(x + lead[0] * near, 6),
                    round(y + lead[1] * near, 6))
            for sign in (1.0, -1.0):
                stepped = (across[0] * sign, across[1] * sign)
                for step in sorted(steps[sign]):
                    corner = (round(base[0] + stepped[0] * step, 6),
                              round(base[1] + stepped[1] * step, 6))
                    for length in detour_lengths:
                        if length <= max(near, step):
                            continue
                        far = (round(corner[0] + preferred[0] * length, 6),
                               round(corner[1] + preferred[1] * length, 6))
                        family = "exit" if near_sign > 0.0 else "reverse exit"
                        out.append(_StubRun(
                            points=(anchor, base, corner, far), side=preferred,
                            shape=(
                                f"{_direction_text(lead)} {near:g} then "
                                f"{_direction_text(stepped)} {step:g} then "
                                f"{_direction_text(preferred)} {length:g}"
                            ),
                            family=f"{family} stagger {_direction_text(stepped)}",
                        ))
        # The first legal row is not necessarily the readable one here: a short
        # perpendicular step can force a very long outward run, while a later
        # derived step clears the same ink with far less conductor.  Only this
        # new suffix is reordered, by its measured polyline length; every older
        # candidate keeps its historical priority and every run still faces the
        # same gates below.
        out[exit_start:] = sorted(
            out[exit_start:],
            key=lambda run: (
                sum(math.dist(head, tail) for head, tail in zip(run.points, run.points[1:])),
                run.shape,
            ),
        )
    if _label_prints_native_text(label):
        # 053T: under `textPlacement: native-attr` the host prints the name at the
        # label's own box, not along the wire — so the bend that was there to buy
        # the *wire's midpoint row* a band is buying nothing, and a bent stub is a
        # different conductor than the drawing stated. Only straight runs are
        # offered; a pin with no free straight run is refused by the caller, never
        # bent into place. 053V: a `native-hidden` label is the same shape — its
        # row is the wire's own `Name` attribute (hidden, not absent), so its
        # conductor is still held to the straight-stub rule and its clearance.
        return [run for run in out if len(run.points) == 2]
    return out


def _stub_inside_body(
    start: tuple[float, float],
    end: tuple[float, float],
    body: tuple[float, float, float, float],
) -> bool:
    """Does the run pass **through** the box, rather than touch its outline?

    `readability`'s own ruler for a wire against a part: strictly interior on both
    axes, so a run along a body's edge (or starting on it) is not a crossing.
    """
    x0, y0, x1, y1 = body
    lo_x, hi_x = sorted((start[0], end[0]))
    lo_y, hi_y = sorted((start[1], end[1]))
    return hi_x > x0 and lo_x < x1 and hi_y > y0 and lo_y < y1


def _label_stub_blocked(
    label: Any,
    start: tuple[float, float],
    end: tuple[float, float],
    built: "_Built",
    bodies: Mapping[str, tuple[float, float, float, float]],
    pins: Sequence[tuple[str, str, tuple[float, float]]],
) -> str | None:
    """Why this stub run may not be drawn, or ``None`` when it is free.

    074's ruler for a lead, plus the *touching* cases 074 leaves to the router: a
    name stub exists only to carry a net's name, so **crossing** a foreign wire and
    **landing** on one are the same defect here — the editor merges either into one
    node (099c's measured short: the V3 route's corner sat on the RXD stub's span,
    and the live netlist joined V3 into RXD). Own net's wires and own anchor are
    not obstacles: a stub may share a point with its own net, that is a junction.

    Parts are checked as their drawn bodies (strict interior, the readability
    ruler) and as their **pin points**: a run through a foreign pin is a
    connection to that net, whichever machine drew it.
    """
    net = label.net
    for wire in built.wires:
        if wire.net == net:
            continue
        for a, b in zip(wire.points, wire.points[1:]):
            crossing = _segment_crossing(start, end, a, b)
            if crossing is not None:
                return (
                    f"it crosses net {wire.net}'s wire {_point_pair(a, b)} at "
                    f"{_point_pair(crossing, crossing)}"
                )
            if _on_polyline(end, [a, b]) or _on_polyline(start, [a, b]):
                return (
                    f"it lands on net {wire.net}'s wire {_point_pair(a, b)}"
                )
            for point in (a, b):
                if _on_polyline(point, [start, end]):
                    return (
                        f"it runs through net {wire.net}'s wire end "
                        f"{_point_pair(point, point)}"
                    )
    for part_id, pin, point in pins:
        if _near(point, start, 1e-6):
            continue
        if _on_polyline(point, [start, end]):
            return f"it runs through {part_id}.{pin}'s pin at {_point_pair(point, point)}"
    for part_id, body in bodies.items():
        if _stub_inside_body(start, end, body):
            return (
                f"it runs through the drawn body of {part_id} "
                f"{_point_pair((body[0], body[1]), (body[2], body[3]))}"
            )
    return None


def _name_row_clash(
    label: Any,
    run: "_StubRun",
    own: Sequence[tuple[str, tuple[float, float, float, float]]],
) -> str | None:
    """Does the run's own net-name row land on the part it names? (146)

    ``own`` is the part's drawn body and its own text rows, as
    ``(what, box)``. The host does not let this layer place a wire's net name —
    it anchors the text at the midpoint of the run's longest straight piece,
    start-anchored, so a short stub's name overhangs the stub's far end and a
    stub that leaves a pin *towards* its own symbol prints the name across that
    symbol. Measured on the 145e render: `Q1`'s GATE stub is 10 units long, the
    host draws `GATE` from (165, 540) to (192.2, 550), and Q1's own body starts
    at x = 180 — 12.2 x 10 units of glyph on the transistor
    (`outputs/145e/render_P1.svg`, the one defect of 岳's 146 round that the
    landed page shows and the compiler could not see).

    The rule is the *name row*, not the run: the run is already checked against
    every foreign body and pin by :func:`_label_stub_blocked`, and a stub whose
    conductor is free can still print its name over the part it belongs to. A
    candidate that clashes is not refused — the ladder tries the next rung, and a
    longer stub moves the row's start away from the symbol.
    """
    if not own:
        return None
    box = textmetrics.wire_name_box([tuple(run.points[0]), *run.points[1:]],
                                    str(label.net))
    if box is None:
        return None
    for what, other in own:
        if (
            min(box[2], other[2]) - max(box[0], other[0]) > 0.0
            and min(box[3], other[3]) - max(box[1], other[1]) > 0.0
        ):
            return (
                f"the host draws the name {label.net!r} in "
                f"{_box_text(box)} and that row lands on {what} "
                f"{_box_text(other)} — the stub's own conductor is free, the "
                "glyphs are not (146)"
            )
    return None


def _box_text(box: tuple[float, float, float, float]) -> str:
    return f"({box[0]:g}, {box[1]:g})-({box[2]:g}, {box[3]:g})"


def _label_row_model(label: Any) -> str:
    """The row model a label states (053f) — ``anchored`` unless it says otherwise.

    ``anchored`` is the historical reading and the default on
    :class:`~boardwise.core.layoutplan.LayoutLabel`, so a label built before this
    key existed — including every ``SimpleNamespace`` a test hands this module —
    reads as the drawing it was.
    """
    model = getattr(label, "row_model", "anchored")
    return model if model == "centered" else "anchored"


def _stub_name_row(
    run: "_StubRun", text: str, row_model: str = "anchored"
) -> tuple[float, float, float, float] | None:
    """The row the host will print for this stub — **centred on its anchor**.

    534: the stub's name is not the layout's `label.bbox` and not the stub's own
    box; it is the host's: the **midpoint of the longest straight run**, the row
    :data:`WIRE_NAME_ROW` tall and the name's measured width long, start-anchored
    along the run. That is why a 5-unit stub can print a 15-unit name past its
    own far end, and why the row must be measured rather than assumed.

    534 r25 — *centred*, and this is the one thing 534 got wrong. Re-measured on
    the CH343 sheet's own column, the text the host draws for a name sits
    **centred on the anchor** (its netlabel row is `(591,735.5)-(615,744.5)`
    about an anchor at `y = 740`), while :func:`textmetrics.wire_name_box` places
    its row **above** the midpoint (`y .. y + WIRE_NAME_ROW`). Half a row of
    phantom ink is what made a `10`-unit-pitch column read as a 4.5-unit overlap
    in the plan (`net V3` over `net RXD`'s box) while the host drew the two rows
    a unit apart — the plan refused a page the host can draw. So the row here is
    ``y - WIRE_NAME_ROW/2 .. y + WIRE_NAME_ROW/2``: no new number, the same
    constant, centred where the glyphs are.

    **Only this caller.** ``textmetrics.wire_name_box`` / ``wire_name_row`` keep
    their measured rule for every other reader (a conductor's own name is still
    read as start-anchored from the midpoint), and the plan's
    ``LayoutLabel.bbox`` is not touched: that box is the host's own netlabel
    reservation and already sits centred on its anchor. The reading axis is not
    recentred either — a name still *starts* at the midpoint and runs right
    (horizontal run) or down (vertical run) — the centring is on the row's
    **thickness** axis, `y` for a horizontal run and `x` for a vertical one, the
    axis the anchor is in the middle of.
    """
    row = textmetrics.wire_name_row([tuple(point) for point in run.points], text)
    if row is None:
        return None
    if row_model != "centered":
        # 053f: the pre-534r25 row, byte for byte — `wire_name_box`'s own measured
        # answer (`y .. y + WIRE_NAME_ROW` for a horizontal run). This is what
        # every label with no stated `rowModel` is judged by, so a plan that
        # states none reads exactly as it did before the key existed.
        return tuple(row.box)
    left, bottom, right, top = row.box
    half = textmetrics.WIRE_NAME_ROW / 2.0
    if row.horizontal:
        return (left, bottom - half, right, bottom + half)
    return (left - half, bottom, right - half, top)


def _stub_row_is_horizontal(run: "_StubRun") -> bool:
    """Is the stub's **longest** straight run horizontal? (534)

    The direction that decides how a name reads is the longest run's, because
    that is the run the host rows the name along — *not* the stub's bounding box.
    A bbox test is what makes short names lie: `TXD`'s 5-unit stub is taller than
    the name is wide, so "the box is taller than it is wide" would call a 5-unit
    horizontal run vertical, and `RI`'s 15-unit bent stub (5 across, 10 down) is
    genuinely vertical even though its net's name is only 9.6 units wide.

    `wire_name_row` is `wire_name_box`'s own merge and its own choice of run
    (collinear touching pieces joined — a run split by a pin is still one run),
    returned with the **axis** the host anchors the row in. Reading the direction
    off that one function instead of re-deriving it here is what keeps this
    chooser, the compiler's carrier filter and the readability gate on one
    statement: 534 r18 added the axis to `core.textmetrics` for exactly that
    (a private `_straight_runs` re-merge here would have been a second copy of
    the rule, and `tests/test_layer_rules.py` forbids reaching for the private
    name across the layer anyway). A stub with no run at all has no row and so
    no horizontal one: ``False``, as before.
    """
    row = textmetrics.wire_name_row([tuple(point) for point in run.points], "X")
    # the text only sets the row's *width*; the axis is a property of the run, so
    # a placeholder is enough here and keeps the name out of the decision.
    return bool(row is not None and row.horizontal)


def _row_gap(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
) -> float:
    """Two rows' edge-to-edge separation on S-21's ruler (+ overlap is negative)."""
    return max(
        max(a[0], b[0]) - min(a[2], b[2]),
        max(a[1], b[1]) - min(a[3], b[3]),
    )


def _same_net_carrier_gap(
    built: "_Built", net: str, box: tuple[float, float, float, float]
) -> tuple[float, str | None]:
    """The closest **other** carrier of ``net`` to this row, and how far it is.

    One net's name printed on two carriers is one statement; two carriers closer
    than :data:`drawlint.L5_DUPLICATE_NET_GAP` read as the same name printed twice
    (110's shape, measured on this page at 18.16 / 17.46 units **after** the
    modules merged). The rows compared are the carries this plan has committed to
    -- ``built.name_carriers``, one entry per carrier, so one wire carrying two
    labels of its net is one row here, not two.
    """
    closest, nearest = math.inf, None
    for carrier_net, identity, row in built.name_carriers:
        if str(carrier_net) != str(net):
            continue
        gap = _row_gap(box, row)
        if gap < closest:
            closest, nearest = gap, f"{identity} {_box_text(row)}"
    return closest, nearest


def _inside_length(
    start: tuple[float, float],
    end: tuple[float, float],
    box: tuple[float, float, float, float],
) -> float:
    """How much of this leg runs inside `box`'s **interior** (a graze is 0).

    Liang–Barsky against the box inset by a hair — the same reading
    :func:`boardwise.engines.router._segment_hits_box` makes, kept here as a length
    because 534 fix r1 has to *name* the depth it refuses a row for.
    """
    left, bottom = box[0] + 1e-6, box[1] + 1e-6
    right, top = box[2] - 1e-6, box[3] - 1e-6
    if right <= left or top <= bottom:
        return 0.0
    (ax, ay), (bx, by) = start, end
    dx, dy = bx - ax, by - ay
    low, high = 0.0, 1.0
    for position, delta, lo, hi in ((ax, dx, left, right), (ay, dy, bottom, top)):
        if abs(delta) < 1e-12:
            if position <= lo or position >= hi:
                return 0.0
            continue
        first, second = (lo - position) / delta, (hi - position) / delta
        if first > second:
            first, second = second, first
        low, high = max(low, first), min(high, second)
        if low >= high:
            return 0.0
    return (high - low) * math.hypot(dx, dy)


def _row_cut(
    box: tuple[float, float, float, float],
    net: str,
    wires: Sequence[Any],
) -> tuple[str, tuple[tuple[float, float], tuple[float, float]], float] | None:
    """The first **foreign** wire that cuts through this name row, with the depth.

    534 fix r1: the row is ink the plan does not place, and until now it was measured
    against other rows, the compiler's label boxes and its own symbol — never against a
    conductor. On the audited four-island page `RI`'s row (630, 745)-(637.15, 755) ran
    7.15 units through VCC's lead (625, 750)-(685, 750), and every existing check
    passed it: gap to the rows taken was 7.85 and to the label boxes 0.5.
    """
    best = None
    for wire in wires:
        if wire.net == net:
            continue
        points = [tuple(point) for point in wire.points]
        for start, end in zip(points, points[1:]):
            depth = _inside_length(start, end, box)
            if depth > 1e-9 and (best is None or depth > best[2]):
                best = (wire.net, (start, end), depth)
    return best


def _row_floor(what: str, row_model: str = "anchored") -> float:
    """The floor the taken row ``what`` demands of the candidate measured on it.

    A label's row is judged by :data:`LABEL_ROW_FLOOR`, everything else by
    :data:`SOFT_FLOOR_TEXT_GAP` (see the constant for why the two differ).

    053f: :data:`LABEL_ROW_FLOOR` is a property of the **centred** row model. It
    was measured on the host's own netlabel row, which sits centred on its anchor
    — that is why two adjacent rows of one column read exactly one unit apart. A
    label drawn with the ``anchored`` model has no such measurement behind it
    (its ink is half a row higher), so every object keeps S-21's two units and
    the historical gate is restored untouched.
    """
    return (
        LABEL_ROW_FLOOR
        if row_model == "centered" and what.startswith(_LABEL_ROW_PREFIXES)
        else SOFT_FLOOR_TEXT_GAP
    )


def _row_clearance(
    box: tuple[float, float, float, float],
    taken: Sequence[tuple[str, tuple[float, float, float, float]]],
    row_model: str = "anchored",
) -> tuple[float, str | None]:
    """The least separation from ``box`` to an already-taken row, and why it fails.

    ``inf`` when no row has been taken yet (so "nothing to avoid" reads as the
    best possible clearance rather than as a special case at each call site), and
    a sentence only when some row is closer than **its own** floor — a row that
    is *enough* clear of every other row has nothing to say.

    534 r25: the floor is a property of the **row being avoided**, not of this
    pass, so :func:`_row_floor` asks each entry for it — :data:`LABEL_ROW_FLOOR`
    against another label's row, :data:`SOFT_FLOOR_TEXT_GAP` against a conductor,
    a part's text row or a flag's name. The returned ``gap`` stays the **least**
    separation of all (the callers read its sign to refuse a real overlap), while
    the sentence names the row with the worst shortfall against its own floor and
    says which floor that is, so "0.5 units" never arrives attached to a rule that
    says 2.
    """
    best_gap = math.inf
    failing: (
        tuple[float, float, str, tuple[float, float, float, float], float] | None
    ) = None
    for what, other in taken:
        gap = _row_gap(box, other)
        if gap < best_gap:
            best_gap = gap
        floor = _row_floor(what, row_model)
        if gap < floor:
            shortfall = floor - gap
            if failing is None or shortfall > failing[0]:
                failing = (shortfall, gap, what, other, floor)
    if failing is None:
        return best_gap, None
    _shortfall, gap, what, other, floor = failing
    ruler = (
        f"two net names are adjacent rows of one table, so {floor:g} unit is the "
        "floor between them"
        if floor == LABEL_ROW_FLOOR
        else f"S-21 keeps two statements at least {floor:g} units apart"
    )
    return best_gap, (
        f"its name row {_box_text(box)} "
        + ("overlaps " if gap < 0.0
           else "touches " if gap <= 0.0
           else f"is {gap:g} units from ")
        + f"{what} {_box_text(other)} — {ruler}"
    )


def _carrier_pin_fact(
    built: "_Built", identity: str
) -> tuple[
    str, str, tuple[float, float], tuple[float, float]
] | None:
    """The part, pin and escape direction behind one riding carrier (572-G-2).

    A riding carrier's identity is ``wire[i]`` -- the conductor the label pass
    recorded the name on (053T/534) -- and ``built.wires[i].from_pin`` is the pin
    that conductor leaves, by the same ``<specId>.<pin>`` contract every
    ``PlanDrawWire`` states. The escape direction is the conductor's own first
    segment, so the whole fact is read off the placed geometry: no net name, no
    designator, no literal coordinate.

    ``None`` is the honest answer whenever the fact is not there: a stub carrier
    (``stub[k]``, which records no pin), a wire with no pin under it, a pin the
    part's own table does not carry, or an identity that no longer names a wire
    of this plan. No fact, no exemption.
    """
    if not (identity.startswith("wire[") and identity.endswith("]")):
        return None
    try:
        index = int(identity[5:-1])
    except ValueError:
        return None
    if not 0 <= index < len(built.wires):
        return None
    wire = built.wires[index]
    spec_id, _sep, number = str(wire.from_pin).partition(".")
    if not spec_id or not number:
        return None
    part = next((item for item in built.parts if item.spec_id == spec_id), None)
    if part is None:
        return None
    tip = expected_pin_points(part).get(number)
    if tip is None:
        return None
    points = [(float(point[0]), float(point[1])) for point in wire.points]
    if len(points) < 2:
        return None
    delta_x = points[1][0] - points[0][0]
    delta_y = points[1][1] - points[0][1]
    reach = math.hypot(delta_x, delta_y)
    if reach <= 1e-9:
        return None
    return (
        str(part.spec_id), str(number), tip, (delta_x / reach, delta_y / reach),
    )


def _carrier_pin_facts(
    built: "_Built",
) -> dict[
    str, tuple[str, str, str, tuple[float, float], tuple[float, float]]
]:
    """``carrier identity -> (net, part, pin, tip, escape)`` for the floor (572-G-2).

    One read of the whole plan, so every pair the floor compares is judged on the
    same facts. A carrier with no pin under it (a ``stub[k]`` row, a wire with no
    ``from_pin``) is simply absent: absence is "no fact", never a guess.
    """
    facts: dict[
        str, tuple[str, str, str, tuple[float, float], tuple[float, float]]
    ] = {}
    for net, identity, _row in built.name_carriers:
        if identity in facts:
            continue
        fact = _carrier_pin_fact(built, identity)
        if fact is not None:
            facts[str(identity)] = (str(net), *fact)
    return facts


def _declared_pair_carriers(
    first_id: str,
    second_id: str,
    bodies: Mapping[str, tuple[float, float, float, float]] | None,
    facts: Mapping[
        str, tuple[str, str, str, tuple[float, float], tuple[float, float]]
    ],
) -> bool:
    """Do these two carriers sit on one **declared** paired pin block? (572-G-2)

    543L declares that a two-net ``localLabelObligations`` entry on a part that
    draws both nets on **one side, at mirrored offsets from the body centre**, is
    one reading pair: ``drawcompiler._local_label_pin_pairs`` pairs the pins of
    the *two nets* by that mirror (measured on the CH343 connector: `A6`↔`A7`,
    `B6`↔`B7`), and ``_reserve_paired_carriers`` gives each pair one run length.
    Two rows the drawing **states** to print as a pair are not one statement
    printed twice, so the L5 floor may not read them as a duplicate; that is the
    one exemption this gate allows, and it is deliberately not "two carriers of
    one net".

    The floor compares carriers of one **net**, so the pair it holds is never the
    compiler's cross-net pair: on a 543L part the net prints on two rows of that
    one pin column (`D+` on `A6` and on `B6`), each row being one half of a
    declared mirrored pair. The exemption therefore asks for the declaration
    itself, re-read from the placed geometry and nothing else:

    * same part, same **horizontal** escape (the shape the compiler pairs);
    * the two tips are two rows of **one pin column**, on opposite sides of the
      body centre -- the wide "any two carriers of one net" rule is exactly what
      this refuses to be;
    * **each** tip's lateral mirror about that centre is itself printed by this
      plan, and the two mirrors are on one and the same **other** net: that is
      the two-net block 543L declared, present on the page, not inferred from a
      name or a designator.

    A pin whose mirror this plan does not print, two pins whose mirrors land on
    different nets, a same-net tip-to-tip mirror (the compiler never pairs those),
    a missing body box or a carrier with no pin under it are all *not* exempt:
    the floor then names the pair, which is the safe answer. The 572-G
    reproduction -- two carriers of one net, 1 unit apart, no pin under either --
    is refused by name, as before.
    """
    if not bodies:
        return False
    one = facts.get(first_id)
    other = facts.get(second_id)
    if one is None or other is None:
        return False
    net_one, part_one, pin_one, tip_one, direction_one = one
    net_two, part_two, pin_two, tip_two, direction_two = other
    if net_one != net_two or part_one != part_two or pin_one == pin_two:
        return False
    if (
        abs(direction_one[0] - direction_two[0]) > 1e-6
        or abs(direction_one[1] - direction_two[1]) > 1e-6
    ):
        return False
    if abs(direction_one[0]) <= 1e-6 or abs(direction_one[1]) > 1e-6:
        return False
    body = bodies.get(part_one)
    if body is None:
        return False
    centre_y = (float(body[1]) + float(body[3])) / 2.0
    if abs(tip_one[0] - tip_two[0]) > 1e-6:
        return False
    first_offset = tip_one[1] - centre_y
    second_offset = tip_two[1] - centre_y
    if first_offset == 0.0 or second_offset == 0.0:
        return False
    if first_offset * second_offset >= 0.0:
        return False

    def mirrored_net(pin: str, tip: tuple[float, float]) -> str | None:
        """The one net whose carrier prints this pin's lateral mirror, if any."""
        found: set[str] = set()
        for _identity, (
            net, spec_id, other_pin, other_tip, direction,
        ) in facts.items():
            if spec_id != part_one or other_pin == pin:
                continue
            if (
                abs(direction[0] - direction_one[0]) > 1e-6
                or abs(direction[1] - direction_one[1]) > 1e-6
            ):
                continue
            if abs(other_tip[0] - tip[0]) > 1e-6:
                continue
            if abs(other_tip[1] + tip[1] - 2.0 * centre_y) > 1e-6:
                continue
            found.add(net)
        return found.pop() if len(found) == 1 else None

    first_partner = mirrored_net(pin_one, tip_one)
    second_partner = mirrored_net(pin_two, tip_two)
    if first_partner is None or second_partner is None:
        return False
    return first_partner == second_partner and first_partner != net_one


def _duplicate_carrier_problems(built: "_Built") -> list[str]:
    """Every pair of one net's carriers printed closer than the L5 floor.

    A net's name is one statement. In the final plan it is printed once per
    **carrier** -- a stub run, or a conductor the label rode instead of getting a
    stub -- and two of those rows closer than
    :data:`drawlint.L5_DUPLICATE_NET_GAP` read as the same name printed twice,
    which is the defect 110 named and 534 measured (`D-` at 15 and 5 units while
    every module-local check passed).

    **One carrier, one statement**: the rows are keyed by carrier identity (which
    wire the name is printed on), never by box. Two different wires that happen to
    print their name on the same row are two statements ``0`` units apart -- the
    worst case of this rule -- while one wire carrying two labels of its net is one
    statement counted once. The threshold is drawlint's own constant: this
    pass states the same number the lint reports against, and never a second one.

    **The one exemption (572-G-2): a pair the drawing declares.** 543L gives a
    mirrored pin pair of one part one run length, so its two name rows are meant
    to print as a pair and are not "one statement printed twice"
    (:func:`_declared_pair_carriers` re-reads that pair from the placed
    geometry). Only that shape is skipped; two carriers of one net with no
    mirrored pin pair under them are exactly the duplicate this gate exists for,
    and are refused by name as before.
    """
    from .drawlint import L5_DUPLICATE_NET_GAP

    pair_facts = _carrier_pin_facts(built)
    pair_bodies = built.posed_bodies or None
    by_net: dict[str, dict[str, tuple[float, float, float, float]]] = {}
    for net, identity, box in built.name_carriers:
        # **By carrier, not by box.** Two different wires of one net can print
        # their name on the very same row; that is two statements 0 units apart,
        # the worst case of this rule, not one carrier counted twice. Only an
        # identical carrier (the same wire, carrying two labels of its net) is
        # one statement.
        by_net.setdefault(str(net), {}).setdefault(
            str(identity), tuple(float(value) for value in box)
        )
    problems: list[str] = []
    for net in sorted(by_net):
        rows = sorted(by_net[net].items())
        for index, (first_id, first) in enumerate(rows):
            for second_id, second in rows[index + 1:]:
                if _declared_pair_carriers(
                    first_id, second_id, pair_bodies, pair_facts,
                ):
                    # 572-G-2: a declared mirrored pin block prints as a pair on
                    # purpose -- 543L gave both runs one length -- so the floor
                    # does not read it as the same name printed twice.
                    continue
                gap = _row_gap(first, second)
                if gap < L5_DUPLICATE_NET_GAP:
                    problems.append(
                        f"net {net}: carriers {first_id} and {second_id} print its "
                        f"name {gap:g} units apart ({_row_text(first)} and "
                        f"{_row_text(second)}), under drawlint's "
                        f"{L5_DUPLICATE_NET_GAP:g}-unit duplicate-carrier floor -- one "
                        "net's name is one statement, and two rows this close read as "
                        "the same name printed twice"
                    )
    return problems


def _row_text(row) -> str:
    """A row as the plan states it: lower-left and upper-right, both rounded."""
    return (
        f"({row[0]:g}, {row[1]:g})-({row[2]:g}, {row[3]:g})"
    )


def _hard_ink_boxes(
    layout: LayoutPlan,
    profiles: Mapping[str, SymbolProfile],
    built: "_Built",
    *,
    subject: Any = None,
) -> list[tuple[str, tuple[float, float, float, float]]]:
    """Every **text** box a stub may neither print nor run inside (534 r23).

    r19 put the layout's own label boxes on this list; r23 adds the rest of the
    page's typography, read off the plan the compiler already fixed: every
    ``layout.texts`` row (a part's reference and value — the fresh CH343 plan
    printed `DSR`'s name row ``[550,435,565.09,445]`` through `H1`'s reference row
    ``[553,437.5,568,446.5]``, interior depth 7.5, because that row was only a
    **soft** demotion and the pre-534 fallback reinstated the clashing rung) and
    every rail flag's own name row (``textmetrics.flag_name_box`` at the glyph the
    plan places).

    Both halves of a candidate are measured against it — the row it prints and the
    conductor it draws (:func:`_run_through_ink`): a run through a part's value row
    is ink over ink even when its own row is elsewhere, and
    :func:`_label_stub_blocked` only knew bodies, pins and wires. Touching stays
    legal: the tests are the sign of the row gap and the length of the interior
    chord, never a threshold.

    **534 r24 — the *subject's own* box is not ink.** ``subject`` is the label this
    pass is placing. Its ``LayoutLabel.bbox`` is the plan's *reservation* of where a
    netlabel would go, and this host cannot place one (029: ``sch.place_netlabel``
    is measured unusable) — which is exactly why the pass is drawing this stub: the
    wire's own name row is the only printed statement of the net. Counting that
    reservation as a second text demands the row avoid a box nobody draws, and it
    was the reason the header column kept a pre-534 rung whose row crossed a real
    row (r23: `RI`, `RTS`). The exclusion is **by object identity**, the one
    subject this call places: every other label box, every part row and every flag
    name row stays hard, and no net is exempted anywhere.
    """
    out: list[tuple[str, tuple[float, float, float, float]]] = []
    for other in layout.labels:
        if other is subject or _label_is_hidden(other):
            continue
        # 543H-6: a label this pass already re-seated prints on its **final** row,
        # not on the box the layout reserved (543H-2). Its reservation is paper
        # nobody writes on any more, and keeping it on this list made the next
        # label step around a ghost while the row that is actually printed was
        # worth no clearance at all. Only labels the pass has re-seated carry this
        # entry; every other box is the layout's own, exactly as before.
        laid = built.native_stub_rows.get(id(other))
        if laid is not None:
            out.append((f"the printed row of net {other.net}", laid[1]))
        elif id(other) in built.native_carrier_rows:
            out.append((
                f"the printed row of net {other.net}",
                built.native_carrier_rows[id(other)],
            ))
        else:
            out.append((f"the layout label box of net {other.net}", tuple(other.bbox)))
    for text in layout.texts:
        if text.bbox:
            owner = text.part_id or "the page"
            out.append((
                f"the {text.kind} text {text.text!r} of {owner}", tuple(text.bbox),
            ))
    for flag in built.flags:
        profile = profiles.get(flag.symbol_ref)
        if profile is None:
            continue
        # A profile that states no glyph extent answers `None`; an *exception* is
        # a broken profile and must fail loudly here -- swallowing it would take a
        # text obstacle out of the floor without saying so.
        glyph = flag_glyph_box(
            profile, rotation=flag.rotation, anchor=(flag.x, flag.y),
        )
        if glyph is None:
            continue
        row = textmetrics.flag_name_box(
            glyph, (flag.x, flag.y), flag.net, axis_up=glyph[3] > flag.y, rotation=flag.rotation,
        )
        if row is not None:
            out.append((f"the name row of flag {flag.net}", tuple(row)))
    return out


def _segment_box_chord(start, end, box, eps: float = 1e-6) -> float:
    """How far the segment runs inside the box's **interior** (0 for a touch)."""
    inner = (box[0] + eps, box[1] + eps, box[2] - eps, box[3] - eps)
    if inner[0] >= inner[2] or inner[1] >= inner[3]:
        return 0.0
    (x0, y0), (x1, y1) = start, end
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in (
        (-dx, x0 - inner[0]), (dx, inner[2] - x0),
        (-dy, y0 - inner[1]), (dy, inner[3] - y0),
    ):
        if abs(p) < 1e-12:
            if q <= 0.0:
                return 0.0
            continue
        t = q / p
        if p < 0.0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
    if t1 - t0 <= 1e-9:
        return 0.0
    return (t1 - t0) * math.hypot(dx, dy)


def _run_through_ink(points, ink) -> str | None:
    """Why this run's **conductor** may not be drawn, or ``None`` (534 r23)."""
    for head, tail in zip(points, points[1:]):
        for what, box in ink:
            chord = _segment_box_chord(
                (float(head[0]), float(head[1])), (float(tail[0]), float(tail[1])),
                box,
            )
            if chord > 0.0:
                return (
                    f"its conductor {_point_pair(head, tail)} runs {chord:.3g} "
                    f"units through {what} {_box_text(box)}"
                )
    return None


def _place_label_stub(
    label: Any,
    built: "_Built",
    bodies: Mapping[str, tuple[float, float, float, float]],
    pins: Sequence[tuple[str, str, tuple[float, float]]],
    label_boxes: Sequence[tuple[str, tuple[float, float, float, float]]] = (),
    page_box: tuple[float, float, float, float] | None = None,
) -> tuple[tuple[tuple[float, float], ...] | None, list[str]]:
    """The first free stub run (anchor first), or ``(None, blockers)``.

    Every *segment* of a candidate is checked on its own (099f): a bent run that
    is clear at its corner and blocked on its far leg is blocked, never half
    drawn, and a straight run is the one-segment case of the same walk.

    ``built.label_owner`` is the part this label names a pin of — its drawn body
    and its own text rows — checked as the **name row** the host will draw (146,
    :func:`_name_row_clash`): a stub whose conductor is free of every foreign
    object can still print its name over its own symbol.

    534 adds the other half of the same fact: the rows of **two stubs** can land on
    each other, and nothing owns either one — the CH340 page's `CTS` row overlapped
    `RXD`'s by 5 units with every object check passing, and `RI`/U1-TXD read down
    the page because a bent run's longest leg was vertical. So among the clear
    runs, a run is preferred when its measured row (``wire_name_box``: direction
    from the longest straight run, box from the host's own anchor) is horizontal
    and does not overlap any row already taken (:func:`_row_clearance`); a remaining
    shortfall below :data:`SOFT_FLOOR_TEXT_GAP` is recorded, not called a pass.
    The row of the run chosen is then registered in ``built.label_stub_rows`` —
    **every** chosen row, with the direction it reads in — for the labels after
    it, so the next label measures its candidates against real ink rather than
    against nothing. A page where no rung gives that keeps the pre-534 choice and
    **says so**, naming the row it overlaps — a fallback is recorded, never
    presented as a pass and never silent.

    ``blockers`` names what stopped each rung's preferred run — one line per
    shape (the four straight directions, then the two bends towards the label) —
    so "it could not be drawn" arrives with the geometry that made it so
    (053 sec.4's four categories, at page scale).
    """
    start = (float(label.x), float(label.y))
    prints_native = _label_prints_native_text(label)
    hidden_label = _label_is_hidden(label)
    blockers: list[str] = []
    seen_shape: set[str] = set()
    clear: list["_StubRun"] = []

    def collect(candidates: Iterable["_StubRun"]) -> None:
        for run in candidates:
            reason = None
            for head, tail in zip(run.points, run.points[1:]):
                reason = _label_stub_blocked(label, head, tail, built, bodies, pins)
                if reason is not None:
                    break
            if reason is None and page_box is not None:
                # 543F: the sheet is a bound like any other. A run off the paper is a
                # lint L10 / host DRC `OBJECTOUTSIDESHEET` on the landed page, so it
                # is not a candidate — the ladder moves on to a direction that stays.
                outside = [
                    (float(x), float(y)) for x, y in run.points
                    if not (
                        page_box[0] - 1e-6 <= float(x) <= page_box[2] + 1e-6
                        and page_box[1] - 1e-6 <= float(y) <= page_box[3] + 1e-6
                    )
                ]
                if outside:
                    x, y = outside[0]
                    reason = (
                        f"it leaves the sheet {_box_text(page_box)} at ({x:g}, {y:g})"
                    )
            if reason is None:
                if len(run.points) > 2:
                    # A short perpendicular tail can tie with the first horizontal
                    # run, leaving the host's name on exactly the same row as that
                    # first segment alone.  The tail then buys no new lane and is
                    # just an unexplained bend.  The whole run has already passed
                    # the conductor and page gates, so its straight prefix is safe;
                    # the later row/ink gates still measure the simplified run.
                    first, second = run.points[:2]
                    dx, dy = second[0] - first[0], second[1] - first[1]
                    length = math.hypot(dx, dy)
                    if length > 1e-9:
                        direction = (dx / length, dy / length)
                        prefix = _StubRun(
                            points=(first, second), side=direction,
                            shape=f"{_direction_text(direction)} {length:g}",
                            family=f"straight {_direction_text(direction)}",
                        )
                        row_model = _label_row_model(label)
                        if (
                            _stub_row_is_horizontal(prefix) == _stub_row_is_horizontal(run)
                            and _stub_name_row(prefix, str(label.net), row_model)
                            == _stub_name_row(run, str(label.net), row_model)
                        ):
                            run = prefix
                clear.append(run)
            elif run.family not in seen_shape:
                seen_shape.add(run.family)
                far = run.points[-1]
                blockers.append(
                    f"{run.shape} ({_point_pair(run.points[0], far)}): {reason}"
                )

    collect(_label_stub_candidates(
        label, near_stagger=bool(label_boxes), ink=label_boxes,
    ))
    if (not clear or prints_native) and getattr(label, "stub", "auto") == "straight":
        # AA2-LABEL: the straight ladder's shortest rung is 40 units, while auto
        # already carries the short rungs and bends a crowded column needs. Only
        # when every straight candidate failed the conductor/page gates above do
        # we collect auto's ladder through those exact same gates; the row, ink
        # and tier selection below then runs once on the clear runs. A shallow
        # copy leaves the caller's label.stub untouched (namespace-safe).
        # AA3-NATIVE: native labels only take straight rungs, and a long rung can
        # pass the conductor gate while its real printed row fails (or its
        # conductor crosses text ink). Offer auto's remaining short straight
        # rungs after the straight ladder so a clean short rung is still found.
        import copy

        view = copy.copy(label)
        view.stub = "auto"
        extra_cands = _label_stub_candidates(
            view, near_stagger=bool(label_boxes), ink=label_boxes,
        )
        if prints_native:
            already = {run.points for run in clear}
            extra_cands = [r for r in extra_cands if r.points not in already]
        stub_min_floor = float(getattr(label, "stub_min", 0.0) or 0.0)
        if stub_min_floor > 0.0:
            extra_cands = [
                r for r in extra_cands
                if sum(math.dist(a, b) for a, b in zip(r.points, r.points[1:])) >= stub_min_floor - 1e-6
            ]
        collect(extra_cands)
    # 146: among the runs whose **conductor** is free, prefer one whose net-name
    # row is free too — the host prints the name at the run's own midpoint and a
    # short stub towards its own symbol puts the glyphs on that symbol (Q1's GATE
    # at 10 units: 12.2 x 10 units of `GATE` on the transistor, 145e). A clash is
    # a *worse drawing*, not a short, so a page where every clear run clashes
    # keeps the run the pre-146 code chose rather than refusing the plan: the
    # CH340 page's RXD pin sits 9.5 units from U1's body and had exactly that.
    own = built.label_owner.get(label.part_id, ())
    # 534: a clear conductor is necessary and not sufficient. Each clear run is
    # measured as the row the host will actually print on it — its direction (from
    # the longest straight run) and its box — against the part the stub names
    # (146, unchanged) **and** the rows the plan has already committed to for
    # other stubs. The order the candidate ladder built is kept inside each tier,
    # so "the simplest run that works" still means the same thing.
    # 534 r19: the boxes the compiler already placed are ink too. They are measured
    # on their own (below) and a run that would print over one leaves the ladder --
    # they are never absorbed into the tiers' soft `taken` list.
    taken = list(built.label_stub_rows)
    checked: list[
        tuple[
            _StubRun,
            tuple[float, float, float, float] | None,
            bool,
            str | None,
            float,
            str | None,
        ]
    ] = []
    native_row_ink: list[
        tuple[str, tuple[float, float, float, float]]
    ] = []
    if prints_native and not hidden_label:
        # Same ink module_plan hands _native_stub_row after this chooser (543H-2):
        # label_boxes plus every drawn body except this label's own part.
        own_des = label.part_id
        for _part in getattr(built, "parts", ()) or ():
            if getattr(_part, "spec_id", None) == label.part_id:
                own_des = getattr(_part, "designator", label.part_id)
                break
        native_row_ink = list(label_boxes)
        native_row_ink.extend(
            (f"the drawn body of {pid}", body)
            for pid, body in bodies.items() if pid != own_des
        )
    native_row_refused: set[str] = set()
    for run in clear:
        if not prints_native:
            box = _stub_name_row(run, str(label.net), _label_row_model(label))
            gap, row_clash = (
                (math.inf, None) if box is None else _row_clearance(
                    box, taken, _label_row_model(label)
                )
            )
            checked.append((
                run, box, _stub_row_is_horizontal(run),
                _name_row_clash(label, run, own), gap, row_clash,
            ))
            continue
        if hidden_label:
            # 053V: valueVisible is false, so nothing prints here. There is no
            # name-row box to clash with label ink or foreign wires; the conductor
            # itself still answered collect and still meets _run_through_ink below.
            checked.append((run, None, True, None, math.inf, None))
            continue
        try:
            native_row, _note = _native_stub_row(
                label, run.points, native_row_ink, page_box, built.wires,
            )
        except DrawPlanError as exc:
            # module_plan's 543H-2 pass raises this same refusal once handed this
            # rung, so it is not a stub this label can land: drop it here by name.
            if run.family not in native_row_refused:
                native_row_refused.add(run.family)
                detail = str(exc)
                if len(detail) > 260:
                    detail = detail[:257] + "..."
                blockers.append(
                    f"{run.shape} ({_point_pair(run.points[0], run.points[-1])}): "
                    f"native printed row has no legal seat ({detail})"
                )
            continue
        if native_row is not None:
            box = tuple(float(value) for value in native_row)
        else:
            # No re-seat: the attribute move prints label.bbox itself. The run's
            # own conductor is not foreign, so built.wires (without this stub yet)
            # measures the exact same foreign-wire chords module_plan will see.
            box = tuple(float(value) for value in label.bbox)
            refuse_box = None
            if page_box is not None and (
                box[0] < float(page_box[0]) - 1e-9
                or box[1] < float(page_box[1]) - 1e-9
                or box[2] > float(page_box[2]) + 1e-9
                or box[3] > float(page_box[3]) + 1e-9
            ):
                refuse_box = "it leaves the sheet"
            if refuse_box is None:
                for wire in built.wires:
                    if str(wire.net) == str(label.net):
                        continue
                    for head, tail in zip(wire.points, wire.points[1:]):
                        if _segment_box_chord(
                            (float(head[0]), float(head[1])),
                            (float(tail[0]), float(tail[1])),
                            box,
                        ) > 0.0:
                            refuse_box = (
                                f"net {wire.net}'s conductor "
                                f"{_point_pair(head, tail)} runs inside it"
                            )
                            break
                    if refuse_box is not None:
                        break
            if refuse_box is not None:
                if run.family not in native_row_refused:
                    native_row_refused.add(run.family)
                    blockers.append(
                        f"{run.shape} ({_point_pair(run.points[0], run.points[-1])}): "
                        f"its native printed row {_box_text(box)} {refuse_box}"
                    )
                continue
        gap, row_clash = _row_clearance(box, taken, _label_row_model(label))
        owner = None
        for what, other in own:
            if other is not None and (
                min(box[2], other[2]) - max(box[0], other[0]) > 0.0
                and min(box[3], other[3]) - max(box[1], other[1]) > 0.0
            ):
                owner = (
                    f"the printed row {_box_text(box)} lands on {what} "
                    f"{_box_text(other)}"
                )
                break
        horizontal = box[2] - box[0] >= box[3] - box[1]
        checked.append((run, box, horizontal, owner, gap, row_clash))

    # 534 r19: an overlap with a **layout label box** is not a fallback this pass may
    # take, so such a run leaves the ladder before the tiers and its reason is named.
    kept = []
    for item in checked:
        run, box, _horizontal, _owner, _gap, _row = item
        hard_gap, hard_what = (
            (math.inf, None) if box is None else _row_clearance(
                box, label_boxes, _label_row_model(label)
            )
        )
        if hard_gap < 0.0:
            blockers.append(
                f"{run.shape} ({_point_pair(run.points[0], run.points[-1])}): "
                f"{hard_what or 'its name row prints across a layout label box'}"
            )
            continue
        kept.append(item)
    checked = kept

    def take(
        run: "_StubRun",
        box: tuple[float, float, float, float] | None,
    ) -> tuple[tuple[tuple[float, float], ...] | None, list[str]]:
        """Commit the run, and the row it prints for the labels that follow.

        **Every** chosen row is committed as an obstacle, and the entry names the
        direction it reads in. The old code registered horizontal rows only, on
        the argument that a vertical row was already this chooser's recorded
        short; that argument is wrong about the paper. A vertical row is ink too
        — 10 units wide and as long as its net's name — and a later label whose
        horizontal candidate lands on it was measured against *no* row at all:
        :func:`_row_clearance` had nothing to compare with, so its gap came out
        ``inf`` and tier 1 accepted the overlap without a note. The 534 review's
        page had exactly that shape: the vertical row ``(0, 5)-(10, 111.45)``,
        then a horizontal row ``(-25, 60)-(77.08, 70)`` with
        ``_row_gap = -10`` taken as free. Steering the later label around the
        vertical row is right even when the vertical row is itself a short: the
        short is a fact about *one* label's choice, not permission for the next
        label to print over it. A page where avoiding every row leaves nothing
        keeps the pre-534 choice and the note names the row it overlaps
        (tier 3), so the short is stated rather than hidden.
        """
        if box is not None and not _label_is_hidden(label):
            direction = (
                "horizontal" if _stub_row_is_horizontal(run) else "vertical"
            )
            # 572-G-1: the two books are written together, so their indices are
            # recorded together -- a pass that re-seats this label's printed row
            # later (:func:`_reseat_carrier_rows`) moves exactly these entries.
            built.carrier_owner[id(label)] = (
                len(built.name_carriers), len(built.label_stub_rows),
            )
            built.label_stub_rows.append(
                (
                    f"the {direction} name row of the {run.shape} stub of "
                    f"{label.net}",
                    box,
                )
            )
            built.name_carriers.append(
                (str(label.net), f"stub[{len(built.name_carriers)}]", box)
            )
        return run.points, blockers

    def record_touch(run: "_StubRun", gap: float, row: str | None) -> None:
        """Say out loud that the kept row is under the floor that applies to it.

        534 r25: the trigger is the sentence, not a number — ``_row_clearance``
        returns one only when some row is closer than **its own** floor, and the
        sentence names that floor (:data:`LABEL_ROW_FLOOR` for another label's
        row, S-21's number for everything else). A row 1.5 units from a label row
        is clear under the 1-unit floor and must not be noted as a short.
        """
        if row is not None:
            built.notes.append(
                f"net {label.net}: the label at ({label.x:g}, {label.y:g}) keeps a "
                f"horizontal run ({run.shape}) whose name row is under the floor "
                "that applies to it — " + row
                + " (534: no overlap; this label's ladder and selection order did "
                "not yield a horizontal row clear of that floor)"
            )

    # 534 fix r1: a conductor is ink too, and this is the only pass that can see
    # them: `built.wires` holds every run already drawn, the page compiler's flag
    # leads included. A name row the host prints across a foreign wire reads as that
    # wire's name (the VCC lead through RI's row measured 7.15 units), so a run whose
    # row is cut is not a candidate at all — it leaves the ladder before the tiers and
    # names the wire and the depth. The gate is the strict caller's, the same condition
    # r19's label-box rule uses (`label_boxes` non-empty = the page path): the 099d /
    # 099f synthetic callers keep the pre-534 ladder and its fallback byte for byte.
    if label_boxes:
        kept = []
        for item in checked:
            run, box = item[0], item[1]
            cut = None if box is None else _row_cut(box, str(label.net), built.wires)
            if cut is not None:
                other_net, leg, depth = cut
                blockers.append(
                    f"{run.shape} ({_point_pair(run.points[0], run.points[-1])}): "
                    f"its name row {_box_text(box)} is cut {depth:g} units through by "
                    f"net {other_net}'s wire {_point_pair(leg[0], leg[1])}"
                )
                continue
            kept.append(item)
        checked = kept
        if not checked:
            # Every shape of the ladder prints its name through a conductor: the
            # drawing is refused with the reasons, never drawn with the crossing.
            return None, blockers

        # 534 stub-l5-selection: the floor this pass can still honour, because it
        # is the pass that picks the row. A candidate whose name row would print
        # its own net's name closer than `L5_DUPLICATE_NET_GAP` to a carrier this
        # plan already committed is **not a candidate** — it leaves the ladder
        # with the other carrier and the measured gap named, exactly like the
        # label-box and conductor rules above. The later
        # `_duplicate_carrier_problems` gate then has nothing left to refuse: a
        # post-hoc refusal is the last line, never the way this pass chooses.
        # `d()` avoids the module-level import the small self-contained readers
        # (099d/099f) do not need; the number is drawlint's own, never a second one.
        from .drawlint import L5_DUPLICATE_NET_GAP

        kept = []
        for item in checked:
            run, box = item[0], item[1]
            if box is None:
                kept.append(item)
                continue
            gap, nearest = _same_net_carrier_gap(built, str(label.net), box)
            if gap < L5_DUPLICATE_NET_GAP:
                blockers.append(
                    f"{run.shape} ({_point_pair(run.points[0], run.points[-1])}): "
                    f"its name row {_box_text(box)} would print net "
                    f"{label.net}'s name {gap:g} units from its other carrier "
                    f"{nearest or ''}, under the {L5_DUPLICATE_NET_GAP:g}-unit "
                    "duplicate-carrier floor"
                )
                continue
            kept.append(item)
        checked = kept

        # 534 r23/r24: two floors here, and they are different ones.
        #
        # (a) **ink over ink.** The conductor is inside the same floor as the row: a
        # run through a part's value row, another net's label reservation or a flag's
        # name row prints ink over ink even when its own name row is elsewhere, and
        # `_label_stub_blocked` only knew bodies, pins and foreign wires. Boundary
        # contact stays legal (`_segment_box_chord` measures the interior chord).
        #
        # (b) **a row inside a row.** ``item[4]`` is `_row_clearance` against the rows
        # this pass already committed. A **negative** value is an interior overlap of
        # two printed name rows — no note makes that readable — so the rung is refused
        # here instead of being kept as the pre-534 fallback. A gap of exactly 0 (a
        # shared boundary) and S-21's 2-unit floor are *not* this rule: the 2-unit
        # floor is a disclosure (`record_touch` / tier 3), never a hard gate.
        kept = []
        for item in checked:
            run, box = item[0], item[1]
            hit = _run_through_ink(run.points, label_boxes)
            if hit is not None:
                blockers.append(
                    f"{run.shape} ({_point_pair(run.points[0], run.points[-1])}): "
                    + hit
                )
                continue
            if box is not None and item[4] < 0.0:
                blockers.append(
                    f"{run.shape} ({_point_pair(run.points[0], run.points[-1])}): "
                    f"its name row {_box_text(box)} overlaps a name row already "
                    "taken"
                )
                continue
            kept.append(item)
        checked = kept
        if not checked:
            # Every remaining shape prints through a conductor, across a text or
            # label box, on a taken row, or on top of another carrier of its own
            # net: the drawing is refused with the reasons, never drawn with the
            # duplicate and never with a row this pass measured as a clash.
            return None, blockers

    # Tier 1 — a horizontal row, clear of its own symbol and **not overlapping**
    # any row already taken, first in the candidate ladder's own order (099d's
    # simplest-run-first rule, kept). The direction is the one the host will read
    # the name in: a vertical row is `RI`'s and U1-TXD's measured defect.
    #
    # The tier asks "no overlap" rather than "S-21's 2 units" because the two are
    # different pages' truths: on a header column whose pins are 10 units apart
    # (row height is 10) two horizontal rows are either exactly touching or
    # staggered by a 5/10-unit bent run, and the pre-534 shipping pages have the
    # straight one (`tests/test_145a_walls.py`, `tests/test_099f_*` freeze it).
    # A *touch* is therefore kept — with a note — while an **overlap** is not:
    # that is the defect this tier removes (the CH340 page's `CTS` row on `RXD`'s
    # by 5 units, `evidence/534/label-stub-typography.md`).
    for run, box, horizontal, owner, gap, row in checked:
        if horizontal and owner is None and gap >= -1e-6:
            record_touch(run, gap, row)
            return take(run, box)
    # Tier 2 — no horizontal row even avoids an overlap: a vertical row that does
    # is still better than a clash, and is recorded as the short it is.
    for run, box, horizontal, owner, gap, row in checked:
        if owner is None and gap >= -1e-6 and (horizontal or not label_boxes):
            built.notes.append(
                f"net {label.net}: the label at ({label.x:g}, {label.y:g}) has a "
                f"free name row but none that reads across the page — the clear run "
                f"({run.shape}) kept here rows its name "
                + ("vertically (the host starts a name down a vertical run)" if not horizontal
                   else "along a run the host anchors horizontally")
                + "; 534 asks for a horizontal row and no rung of the ladder gives "
                "one that is free and horizontal"
            )
            return take(run, box)
    # Tier 3 — the pre-534 choice, kept as the last resort so a page that has no
    # safe row at all still draws its stub rather than refusing (146's ruler: a
    # clash is a worse drawing, not a short). Recorded, never a pass.
    for run, box, horizontal, owner, gap, row in checked:
        if owner is None:
            if row is not None and gap < 0.0:
                # 534: the row this fallback keeps *is* an overlap, and the
                # sentence says which row and by how much. Silence here is what
                # let the review's page keep a 10-unit overlap and read it as a
                # pass (`_row_gap = -10` against a vertical row nobody had taken).
                detail = (
                    "its row overlaps an already-taken row, recorded as an "
                    "overlap and not as a pass: " + row
                )
            elif row is not None:
                detail = (
                    "its row is under the floor that applies to it: " + row
                )
            elif box is None:
                detail = "its name row could not be measured (the run has no straight piece)"
            elif not horizontal:
                detail = "its row is clear, but it reads vertically"
            else:
                detail = (
                    "its row is clear of every taken row, but it prints on its "
                    "own symbol (146)"
                )
            built.notes.append(
                f"net {label.net}: no clear run puts its name row clear of an "
                f"overlap — the pre-534 choice ({run.shape}) is kept as a fallback "
                "(146/534); " + detail
            )
            return take(run, box)
    if prints_native:
        # Native / native-hidden rows were measured on their printed box (or None
        # when hidden) into checked. Reaching here means every item left in
        # checked touches its own symbol (tiers 1-3 only take owner is None) —
        # keep the first such measured row, never an unvalidated clear rung on a
        # midpoint row module_plan would refuse or re-seat elsewhere.
        if not checked:
            return None, blockers
        run, box = checked[0][0], checked[0][1]
        built.notes.append(
            f"net {label.net}: every native rung clear of hard ink lands its "
            f"printed row on its own symbol — keeping ({run.shape}) whose "
            + ("row is hidden" if box is None else f"printed row is {_box_text(box)}")
            + " (native row measured on the stub, 543H-2)"
        )
        return take(run, box)
    if clear:
        # 534 r21: `clear` is the **conductor** verdict. r20 measured what taking
        # `clear[0]` here cost: five labels came back with a -4.5 row printed across
        # their own layout label box, because the box gate above had already emptied
        # `checked` and this branch never asked it. The same three gates are applied
        # here, and a pin that survives none of them refuses by name below instead of
        # printing over a box (the caller's DrawPlanError, 057 sec.4).
        survivors = []
        for run in clear:
            _box = _stub_name_row(run, str(label.net), _label_row_model(label))
            if _box is None:
                continue
            _hard_gap, _hard_what = _row_clearance(
                _box, label_boxes, _label_row_model(label)
            )
            if _hard_gap < 0.0:
                blockers.append(
                    f"{run.shape} ({_point_pair(run.points[0], run.points[-1])}): "
                    f"{_hard_what or 'its name row prints across a layout label box'}"
                )
                continue
            if label_boxes:
                # the same-net floor, asked again on this branch: it takes runs
                # out of `clear` (the conductor verdict), so a run the selector
                # above dropped would otherwise come back here.
                _same, _nearest = _same_net_carrier_gap(built, str(label.net), _box)
                from .drawlint import L5_DUPLICATE_NET_GAP as _L5
                if _same < _L5:
                    blockers.append(
                        f"{run.shape} ({_point_pair(run.points[0], run.points[-1])}): "
                        f"its name row {_box_text(_box)} would print net "
                        f"{label.net}'s name {_same:g} units from its other carrier "
                        f"{_nearest or ''}, under the {_L5:g}-unit duplicate-carrier floor"
                    )
                    continue
            if label_boxes and not _stub_row_is_horizontal(run):
                blockers.append(
                    f"{run.shape} ({_point_pair(run.points[0], run.points[-1])}): "
                    "its name row would read vertically, and every carrier of this "
                    "page must read across it (534 r21)"
                )
                continue
            if label_boxes:
                # 534 fix r1: the same row-x-conductor gate the candidates met above,
                # asked again here. This branch takes runs out of `clear` (the
                # *conductor* verdict), not out of the gated `checked` list, so a run
                # the gate removed above would otherwise come back whenever every
                # gated candidate clashes with its own symbol (tier 3 skips those).
                _cut = _row_cut(_box, str(label.net), built.wires)
                if _cut is not None:
                    _other_net, _leg, _depth = _cut
                    blockers.append(
                        f"{run.shape} ({_point_pair(run.points[0], run.points[-1])}): "
                        f"its name row {_box_text(_box)} is cut {_depth:g} units "
                        f"through by net {_other_net}'s wire "
                        f"{_point_pair(_leg[0], _leg[1])}"
                    )
                    continue
            survivors.append(run)
        if not survivors:
            return None, blockers
        first = survivors[0]
        far = first.points[-1]
        clash = _name_row_clash(label, first, own) or ""
        blockers.append(f"{first.shape} ({_point_pair(first.points[0], far)}): {clash}")
        built.notes.append(
            f"net {label.net}: every clear run of this label prints its name on its "
            f"own symbol or on another name row — the pre-534 fallback "
            f"({first.shape}) is kept, and this page's stub is not a 534 pass"
        )
        return take(
            first,
            _stub_name_row(first, str(label.net), _label_row_model(label)),
        )
    return None, blockers


def _direction_text(direction: tuple[float, float]) -> str:
    return {
        (1.0, 0.0): "right", (0.0, 1.0): "up", (-1.0, 0.0): "left",
        (0.0, -1.0): "down",
    }.get(direction, f"{direction[0]:g},{direction[1]:g}")


def _point_pair(a: tuple[float, float], b: tuple[float, float]) -> str:
    return f"({a[0]:g}, {a[1]:g})-({b[0]:g}, {b[1]:g})"


def _segment_crossing(
    a: tuple[float, float],
    b: tuple[float, float],
    c: tuple[float, float],
    d: tuple[float, float],
) -> tuple[float, float] | None:
    """Where the two runs cross **through** each other, or ``None``.

    :func:`boardwise.engines.drawcompiler._proper_crossing`'s ruler (074's), stated
    here because this layer is a different module: strictly interior to both runs,
    so a shared endpoint, a tee and a collinear overlap are *not* crossings — the
    caller tests those separately, because for a name stub they are connections.
    """
    ab_len = math.hypot(b[0] - a[0], b[1] - a[1])
    cd_len = math.hypot(d[0] - c[0], d[1] - c[1])
    if ab_len <= 1e-6 or cd_len <= 1e-6:
        return None
    abc = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    abd = (b[0] - a[0]) * (d[1] - a[1]) - (b[1] - a[1]) * (d[0] - a[0])
    cda = (d[0] - c[0]) * (a[1] - c[1]) - (d[1] - c[1]) * (a[0] - c[0])
    cdb = (d[0] - c[0]) * (b[1] - c[1]) - (d[1] - c[1]) * (b[0] - c[0])
    eps_ab = 1e-6 * ab_len
    eps_cd = 1e-6 * cd_len
    if not (
        ((abc > eps_ab and abd < -eps_ab) or (abc < -eps_ab and abd > eps_ab))
        and ((cda > eps_cd and cdb < -eps_cd) or (cda < -eps_cd and cdb > eps_cd))
    ):
        return None
    denominator = (b[0] - a[0]) * (d[1] - c[1]) - (b[1] - a[1]) * (d[0] - c[0])
    if abs(denominator) <= 1e-6:
        return None
    t = (
        (c[0] - a[0]) * (d[1] - c[1]) - (c[1] - a[1]) * (d[0] - c[0])
    ) / denominator
    return (round(a[0] + t * (b[0] - a[0]), 6), round(a[1] + t * (b[1] - a[1]), 6))


# ------------------------------------- 145d: the plan's own vertices are real ones
#
# Two adaptations a plan makes to the geometry the compiler drew, both about one
# measured fact: **the host merges collinear wires and keeps a vertex only where a
# run ends or something other than a straight run attaches** (pit 32 — touching wires
# come back as one primitive; measured again on 145c's landed page, where the SEC_12V
# flag's lead `(280,760) → (280,785)` was absorbed into the trunk it overlaps: the
# merged primitive lists the vertices 710/785/790 and *not* 760).
#
# The canvas leg asks exactly one thing of each planned wire (`_wire_problems`): that
# both of its ends are vertices of the page's own wiring for that net. So the plan may
# not promise a run the page will not hold, nor an end the host will merge away.
#
# * a run **another wire of the same net already covers** is not drawn: it adds no
#   conductor the page does not already have, and the host absorbs it (145c measured);
# * the points a **flag** attaches at — its own anchor, and the far end of its lead —
#   become genuine vertices by cutting the wire they land inside of in two (two wires,
#   one net, connected at the cut). Measured: the page keeps a node where a flag
#   attaches (145c's `(280,785)` survives the merge while `(280,760)`, attached to
#   nothing, does not), so the cut is a vertex the read-back finds.


def _covers(wire: PlanDrawWire, other: PlanDrawWire) -> bool:
    """Does ``other``'s polyline pass through **every** point of ``wire``?"""
    if len(other.points) < 2:
        return False
    return all(_on_polyline(point, other.points) for point in wire.points)


def _drop_covered_runs(built: "_Built") -> None:
    """145d: a planned run another wire of the same net already covers is dropped.

    Its geometry is already on the page, so dropping it draws nothing away — while
    keeping it would add a wire whose ends the host is measured not to keep: 145c's
    `SEC_12V (280,760) → (280,785)` was drawn on top of the rail's own run and came
    back merged into it, so `(280,760)` was no vertex of the page and the canvas leg
    refused the landing over a run that had drawn nothing at all.

    A flag's anchor is a conductor (the flag is placed *on* the wire that reaches
    it), so a drop may not take the last wire under one: such a wire is kept and the
    reason is said out loud. Two wires that cover each other (identical runs) drop
    the later one, never both.
    """
    wires = built.wires
    doomed: list[int] = []
    for index, wire in enumerate(wires):
        for other_index, other in enumerate(wires):
            if other_index == index or other.net != wire.net:
                continue
            if not _covers(wire, other):
                continue
            if other_index > index and _covers(other, wire):
                # Identical runs: the earlier one is the run, the later is the copy.
                continue
            doomed.append(index)
            break
    if doomed:
        anchors = [
            (flag.net, (round(flag.x, 6), round(flag.y, 6)))
            for flag in built.flags if flag.net and not flag.on_pin
        ]
        for index in list(doomed):
            wire = wires[index]
            under = [
                (net, spot) for net, spot in anchors
                if net == wire.net and _on_polyline(spot, wire.points)
            ]
            if not under:
                continue
            carried_elsewhere = all(
                any(
                    other_index != index and other_index not in doomed
                    and other.net == net
                    and _on_polyline(spot, other.points)
                    for other_index, other in enumerate(wires)
                )
                for net, spot in under
            )
            if carried_elsewhere:
                continue
            doomed.remove(index)
            built.notes.append(
                f"net {wire.net}: the run {_point_pair(wire.points[0], wire.points[-1])} "
                "is covered by another wire of the same net, but a flag of this net "
                "anchors on it and nowhere else — it is kept rather than dropped "
                "(145d: a flag is placed on the wire that reaches it)"
            )
        for index in sorted(doomed, reverse=True):
            wire = wires.pop(index)
            built.downgrades.append(
                f"net {wire.net}: the planned run "
                f"{_point_pair(wire.points[0], wire.points[-1])} is already covered by "
                "another wire of the same net, so it draws no conductor the page does "
                "not already have — and this host merges collinear wires, so its ends "
                "would not be vertices of the page (measured 145c: this very run "
                "vanished into the rail it overlaps); it is not drawn (145d)"
            )


def _strictly_inside(
    point: tuple[float, float], points: Sequence[tuple[float, float]]
) -> bool:
    """Is `point` on one of the polyline's segments, strictly between its ends?"""
    for start, end in zip(points, points[1:]):
        if _near(point, start, 1e-6) or _near(point, end, 1e-6):
            continue
        if _on_polyline(point, [start, end]):
            return True
    return False


def _cut_polyline(
    wire: PlanDrawWire,
    cuts: Sequence[tuple[float, float]],
    pin_at,
) -> list[PlanDrawWire]:
    """The wire as two or more pieces, cut at each point strictly inside a segment.

    The pieces carry the same net and share the cut point, so the drawing they
    describe is the drawing the wire described — the cut only names the point
    (145d: a vertex the read-back can find). ``from_pin`` is recomputed per piece,
    because a cut may land on one of the plan's own pin tips, and ``purpose`` is
    the run's: the first piece keeps it.
    """
    expanded: list[tuple[float, float]] = [wire.points[0]]
    cut_flags: list[bool] = [False]
    for start, end in zip(wire.points, wire.points[1:]):
        for point in sorted(
            (cut for cut in cuts if _strictly_inside(cut, [start, end])),
            key=lambda cut: math.dist(start, cut),
        ):
            expanded.append(point)
            cut_flags.append(True)
        expanded.append(end)
        cut_flags.append(False)
    pieces: list[list[tuple[float, float]]] = []
    current: list[tuple[float, float]] = [expanded[0]]
    for point, is_cut in zip(expanded[1:], cut_flags[1:]):
        current.append(point)
        if is_cut:
            pieces.append(current)
            current = [point]
    if current:
        pieces.append(current)
    return [
        PlanDrawWire(
            net=wire.net,
            points=points,
            from_pin=(wire.from_pin if index == 0 else pin_at(points[0])),
            purpose=(wire.purpose if index == 0 else ""),
        )
        for index, points in enumerate(pieces)
    ]


def _cut_at_flag_attachments(built: "_Built", pin_at) -> None:
    """145d: make every point a flag attaches at a vertex of the plan's own wires.

    Two points per flag: its **anchor** (where the flag stands) and the far end of
    its **lead** (the run the compiler drew out to that anchor) — the second only
    when the lead survives :func:`_drop_covered_runs`, i.e. when it is a real run
    perpendicular to the wire it leaves. Either point may land *inside* another wire
    of the net (the rail the flag hangs off, or the branch the lead leaves), and
    then the wire it lands inside is cut in two there, so the plan states the point
    the page will hold as a node (two wires, one net, connected — the same thing the
    compiler's own `junctions` list promises for a wire tee, 053 sec.2 constraint 3).
    """
    attachments: dict[str, set[tuple[float, float]]] = {}
    for flag in built.flags:
        if not flag.net:
            continue
        spot = (round(flag.x, 6), round(flag.y, 6))
        attachments.setdefault(flag.net, set()).add(spot)
        for wire in built.wires:
            if wire.net != flag.net or len(wire.points) < 2:
                continue
            if _near(wire.points[0], spot, 1e-6):
                attachments[flag.net].add(wire.points[-1])
            elif _near(wire.points[-1], spot, 1e-6):
                attachments[flag.net].add(wire.points[0])
    out: list[PlanDrawWire] = []
    for wire in built.wires:
        cuts = [
            spot for spot in sorted(attachments.get(wire.net, ()))
            if _strictly_inside(spot, wire.points)
        ]
        if not cuts:
            out.append(wire)
            continue
        out.extend(_cut_polyline(wire, cuts, pin_at))
        built.downgrades.append(
            f"net {wire.net}: the wire "
            f"{_point_pair(wire.points[0], wire.points[-1])} is cut at "
            + ", ".join(_point_pair(spot, spot) for spot in cuts)
            + " — a flag of this net attaches there, and this host merges collinear "
            "neighbours, keeping a node only where something attaches (measured 145c: "
            "the flag's own anchor `(280, 785)` survived that merge while the bare run "
            "end `(280, 760)` did not); the pieces are one net, connected at the cut "
            "(145d)"
        )
    built.wires = out


def _preconditions(
    built: _Built,
    baseline: PlanDrawBaseline | None,
    baseline_findings: Sequence[str],
) -> list[str]:
    """What apply re-checks before the first write, in the order it checks it."""
    lines = [
        "the circuit, presentation and layout digests are unchanged "
        "(the plan carries all three)",
        "every library symbol the drawing names still hashes to the plan's "
        "geometry table",
        "the designators " + ", ".join(item.designator for item in built.parts)
        + " are still free in the page *and* the project export",
    ]
    if baseline is not None and baseline.digest:
        lines.append(
            f"page {baseline.page_uuid or '(the page the plan lands on)'} still holds "
            f"exactly the census the plan was built against "
            f"({census_phrase(baseline)}; digest {baseline.digest[:12]}…)"
        )
    else:
        lines.append(
            "the page the plan lands on is empty — this plan records no census, so the "
            "landing has to be a fresh page (a page bound at plan time carries its own "
            "census instead)"
        )
    if baseline_findings:
        lines.append(
            f"the project reports the {len(baseline_findings)} finding(s) the plan "
            "recorded, and no more"
        )
    return lines


def _postconditions(built: _Built, islands: Sequence[PlanIsland]) -> list[str]:
    """Done, as a list a human reads and apply re-checks leg by leg.

    **One namespace: the designator (143 F3).** ``PlanDrawWire.from_pin`` and
    ``PlanDrawFlag.on_pin`` are ``<specId>.<pin>`` by contract — the read-back
    resolves that end through the placed part, so the plan's own field has to be
    the plan's own id (`changeplan.PlanDrawWire`'s docstring) — but the sentence
    a human reads is about a drawing, where the part is called by its
    **designator** and the next line ("``R3`` (10k, R0402) is on the page …") says
    so. Printed raw, the list read *"a wire carrying net VIN … starting on R1.1"*
    beside "R3 (10k, R0402) is on the page": `R1.1` does not exist on that page
    (121c's delivered plan carries the same shape — spec ids ``C10/C11/C13``
    landed as ``C1/C2/C3``). The field keeps the spec id; only the sentence is
    translated, through the plan's own ``spec_id -> designator`` table.
    """
    table = {item.spec_id: item.designator for item in built.parts}

    def named(spelling: str) -> str:
        """``<specId>.<pin>`` in the namespace the rest of the sentence uses."""
        return _named_pin(table, spelling)

    lines = [
        f"{item.designator} ({item.value}, {item.symbol_ref}) is on the page at "
        f"({item.x:g}, {item.y:g}) rotation {item.rotation:g}"
        + (" mirrored" if item.mirror else "")
        + ", its pins read back at "
        + ", ".join(f"{pin.number}=({pin.dx:+g}, {pin.dy:+g})" for pin in item.pins)
        + f" from its origin (tolerance {HALF_GRID:g} units, half a lattice step)"
        for item in built.parts
    ]
    lines.extend(
        f"{item.designator} carries {item.value_key}={item.value!r} on the page, read "
        "back through the editor's own attribute channel "
        "(sch.set_component_attribute)"
        for item in built.parts
        if item.value_key
    )
    lines.extend(
        f"a wire carrying net {item.net} is on the page from "
        f"({item.points[0][0]:g}, {item.points[0][1]:g}) to "
        f"({item.points[-1][0]:g}, {item.points[-1][1]:g})"
        + (f", starting on {named(item.from_pin)}" if item.from_pin else "")
        + (f" ({len(item.points)} point(s))" if len(item.points) > 2 else "")
        for item in built.wires
    )
    lines.extend(
        f"a {item.kind} flag named {item.net} is on the page at "
        f"({item.x:g}, {item.y:g})"
        + (f", on {named(item.on_pin)}" if item.on_pin else "")
        for item in built.flags
    )
    groups: dict[tuple[str, ...], list[str]] = {}
    for island in islands:
        groups.setdefault(tuple(island.mates), []).append(island.pin)
    lines.extend(
        "the editor's own netlist holds " + " + ".join(members) + " as one net "
        "(membership, not the name it auto-numbers)"
        for members in sorted(groups)
    )
    lines.append(
        "no finding the project reported before the run is joined by a new one "
        "(the set may shrink, never grow — 036's rule)"
    )
    return lines


# --------------------------------------------------------------- the guards


def census_phrase(census: PlanDrawBaseline) -> str:
    """A census in words: what a report prints and a refusal quotes.

    One function so every place that speaks about a census (the C5 refusals, the
    plan's preconditions, the apply report) names the same fields — 143d's defect
    was precisely a census that spoke about three of its five counters, and a
    printout that leaves a counter out is a reader told the guard looked at less
    than it did.
    """
    return (
        f"{len(census.components)} part(s), {census.wire_count} wire(s), "
        f"{census.netflag_count} flag(s), {census.netlabel_count} label(s), "
        f"{census.unnumbered_count} part(s) with no usable designator and "
        f"{census.pin_count} pin(s)"
    )


def _section_count(geometry: Any, key: str) -> int:
    """How many entries a `sch.geometry` section carries (0 for an absent one)."""
    items = geometry.get(key) if isinstance(geometry, dict) else None
    return len(items) if isinstance(items, list) else 0


def canvas_census(geometry: Any) -> PlanDrawBaseline:
    """The page's primitive census, from a `sch.geometry` dump (the C5 guard).

    Designators, wire count, flag count, label count and the count of parts the
    page holds without a usable designator (`R5?`): every kind of primitive a hand
    edit changes that a compiled drawing has an opinion about. `addcomponent`'s
    readers are reused rather than re-written — they already know that a flag is a
    component with ``ComponentType: netflag`` and an empty designator (which is why
    the designator set cannot see it) and that a ``?``-suffixed designator is a part
    the editor has not numbered.

    143d: the census counted `components` and `wires` and stopped, and the section
    it did not count was invisible to the digest — the same coin has two sides, so
    both are paid here. A *section* the dump carries but the census ignores is a
    change no guard can see (`netlabels`, `pins`; see :data:`GEOMETRY_SECTIONS`);
    a *part the designator set deliberately drops* (``R5?``, 036b's occupancy
    reading) is the same blindness inside a section the census does read, and it is
    why ``unnumbered_count`` exists rather than the count being folded into
    ``components`` — the designator set keeps 036's meaning, and the count carries
    the fact.

    The counters are still this function's return shape (`PlanDrawBaseline`'s
    public one); what the census *hashes* is now every primitive on the page, not
    the counters alone — see :func:`primitive_fingerprint` and
    :func:`census_digest` (574 / 567-E-1: with only counters, a part moved 30
    units, a re-routed wire, a moved flag and a changed value all hashed the
    same).
    """
    components = sorted(addcomponent.component_origins(geometry))
    counts = {key: _section_count(geometry, key) for key in GEOMETRY_SECTIONS}
    unnumbered = _unnumbered_part_count(geometry)
    census = PlanDrawBaseline(
        components=components,
        wire_count=int(counts["wires"]),
        netflag_count=addcomponent.netflag_count(geometry),
        netlabel_count=int(counts["netlabels"]),
        pin_count=int(counts["pins"]),
        unnumbered_count=int(unnumbered),
    )
    census.digest = census_digest(
        census, geometry if isinstance(geometry, dict) else {}
    )
    return census


def drawing_section_counts(geometry: Any) -> dict[str, int]:
    """How many primitives each :data:`DRAWING_SECTIONS` entry carries (0 if absent)."""
    return {key: _section_count(geometry, key) for key in DRAWING_SECTIONS}


def page_is_not_empty(census: PlanDrawBaseline, geometry: Any = None) -> bool:
    """Is there **anything** on the page — electrical counters *and* drawing sections?

    143d fixed a census that read three of five counters; 566-A-2 is the same hole
    one layer out: the census speaks for the electrical primitives only, so a page
    whose only content is a text, bus, circle, rectangle, arc or polygon looked
    exactly like a blank one. The scan and the pre-write guard both ask this one
    function, so "provably empty" and "still empty" cannot be two different
    judgements.

    ``geometry`` is optional only so an electrical-only assertion can be made
    against a census (143d does that); the empty-page proof always passes the dump.
    """
    if (
        census.components or census.wire_count or census.netflag_count
        or census.netlabel_count or census.unnumbered_count or census.pin_count
    ):
        return True
    return any(drawing_section_counts(geometry).values())


def page_phrase(census: PlanDrawBaseline, geometry: Any) -> str:
    """A whole page in words: the electrical census plus the six drawing sections.

    :func:`census_phrase` is the electrical half and stays the string every C5
    refusal quotes; this is the one a *page emptiness* refusal prints, so it can
    never say "0 part(s), 0 wire(s) …" about a page it just called non-empty.
    """
    counts = drawing_section_counts(geometry)
    return (
        census_phrase(census)
        + ", "
        + ", ".join(f"{counts[key]} {DRAWING_SECTION_NOUNS[key]}" for key in DRAWING_SECTIONS)
    )


def _unnumbered_part_count(geometry: Any) -> int:
    """Parts the page holds that no designator can speak for (`R5?`, or none).

    Exactly the components `addcomponent.component_origins` drops and that
    are not something else with a reason to have no designator: the sheet (the page,
    not a part) and net flags (counted by `addcomponent.netflag_count`). "Dropped"
    is asked of that reader's own answer — a name it does not carry is a part it
    could not speak for, whatever the reason it had (no name, a ``?`` name, no
    position in the dump) — rather than by re-stating its rule here, so the two
    cannot drift.

    Measured 2026-10-10 (143d): a page with an un-numbered part added by hand came
    back with the same `components` list *and* the same digest as the page without
    it, so C5 reported "the page is the one the plan was built against" while a part
    sat on it.
    """
    if not isinstance(geometry, dict):
        return 0
    spoken = addcomponent.component_origins(geometry)
    count = 0
    for entry in geometry.get("components") or []:
        state = _state(entry)
        kind = _text(state.get("ComponentType")) or "part"
        if kind in ("sheet", "netflag"):
            continue
        other = state.get("OtherProperty")
        other = other if isinstance(other, dict) else {}
        name = _text(state.get("Designator")) or _text(other.get("Designator"))
        if not name or name not in spoken:
            count += 1
    return count


def _counts_payload(census: PlanDrawBaseline) -> dict[str, Any]:
    """The counter payload a pre-574 digest hashed — kept byte-for-byte.

    Every counter in :class:`PlanDrawBaseline` is in it. A counter left out is a
    change the digest cannot see, which is the failure 143d reports (labels and
    un-numbered parts both had no entry here). It is no longer the digest a page
    gets (574): it is the *old* answer, kept so an old plan's recorded digest can
    be recognised rather than misread as a page somebody changed.
    """
    return {
        "components": sorted(census.components),
        "wireCount": int(census.wire_count),
        "netflagCount": int(census.netflag_count),
        "netlabelCount": int(census.netlabel_count),
        "pinCount": int(census.pin_count),
        "unnumberedCount": int(census.unnumbered_count),
    }


def _canonical_state(value: Any) -> Any:
    """``value`` as JSON-safe data, so a fingerprint can be hashed canonically.

    A ``sch.geometry`` dump is JSON by construction (the connector's `deepDump`
    reads `getState_*` scalars, lists and maps), so this is a guard rather than a
    conversion: a value that is none of those is named by its **type**, never
    stringified — `repr` of an object carries its memory address, which differs
    on every read and would turn "the page moved" into "the page was re-read".
    """
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return value
    if isinstance(value, (list, tuple)):
        return [_canonical_state(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _canonical_state(item) for key, item in value.items()}
    return f"<{type(value).__name__}>"


def primitive_fingerprint(geometry: Any, attributes: Any = None) -> list[dict[str, Any]]:
    """Every primitive the page holds, one canonical row each (574 / 567-E-1).

    The census's counters say *how many* things are on the page; this says *which*,
    *where* and *with what*. 567-E-1 measured why the difference matters: the
    counts-only digest was byte-identical for a part moved 30 units, an existing
    wire re-routed, a flag moved 20 units and a value changed, so C5 reported the
    page unchanged over four different pages.

    The rows are ``section`` + the page's own ``primitiveId`` + the primitive's
    stable state — designator, value, net, origin, pose, point list, text; every
    `getState_*` field the dump carries, because a field left out is the same
    blindness one level down. The rules, in order:

    * every section of :data:`GEOMETRY_SECTIONS` **and** :data:`DRAWING_SECTIONS`
      is walked (570's six drawing namespaces are content too, and a page whose
      only content is a note was already a hole once — 566-A-2);
    * the sheet is skipped: it is the page, not a primitive on it (`census_items`
      reads it the same way), so moving the frame is not "the drawing's page
      changed";
    * rows are ordered by ``(section, id)`` and hashed with sorted keys, so
      re-reading the same page — or a dump whose section/entry/key order drifted —
      hashes the same;
    * ``bboxes`` and ``meta`` are not read: they are measurements of the page, not
      the page's content (:func:`census_keepouts` consumes them separately);
    * ``attributes`` is the page's `sch.list_attributes` answer, when the caller
      has one: its rows are appended under ``section: "attributes"`` (571-H-1),
      because the attribute namespace is not a `sch.geometry` section and the
      primitives `attributeMoves` writes live only there. Omitted (the plan-time
      and old-plan calls), the fingerprint is the geometry-only one, byte for
      byte, so a recorded digest is still recognised.
    """
    rows: list[dict[str, Any]] = []
    if not isinstance(geometry, dict):
        return rows
    for section in GEOMETRY_SECTIONS + DRAWING_SECTIONS:
        items = geometry.get(section)
        if not isinstance(items, list):
            continue
        for entry in items:
            if not isinstance(entry, dict):
                rows.append({
                    "section": section,
                    "id": "",
                    "state": _canonical_state(entry),
                })
                continue
            state = _state(entry)
            if section == "components" and _text(state.get("ComponentType")) == "sheet":
                continue
            rows.append({
                "section": section,
                "id": str(entry.get("primitiveId") or state.get("PrimitiveId") or ""),
                "state": _canonical_state(state),
            })
    for row in attribute_items(attributes):
        rows.append({
            "section": "attributes",
            "id": row["id"],
            "state": _canonical_state(
                {key: value for key, value in row.items() if key != "id"}
            ),
        })
    return sorted(
        rows,
        key=lambda row: (
            row["section"],
            row["id"],
            json.dumps(row["state"], sort_keys=True, ensure_ascii=False),
        ),
    )


def census_digest(
    census: PlanDrawBaseline, geometry: Any = None, attributes: Any = None
) -> str:
    """One string for a census, so a report can quote it and a guard can compare.

    Two answers, one per kind of caller (574 / 567-E-1):

    * ``geometry`` given — the page's **every primitive** is in the payload
      (:func:`primitive_fingerprint`) beside the counters, so a moved part, a
      re-routed wire, a moved flag, a changed value, a new pin, a new text or a
      reshaped drawing primitive all move the digest. An `sch.list_attributes`
      answer passed as ``attributes`` puts its rows in the same payload
      (571-H-1), which is what lets an attribute-only edit move the digest. This
      is the answer :func:`canvas_census` records and the one C5 compares.
    * ``geometry`` omitted — the counts-only algorithm this module shipped before
      574, kept **byte-for-byte** (same payload, same hash). It is not a weaker
      guard to fall back on: it is how an old plan's recorded digest is
      *recognised*, so :func:`guard_problems` can refuse it with "this summary
      cannot prove the page unchanged, regenerate" instead of blaming a hand
      edit it never looked for.
    """
    if geometry is None:
        payload: dict[str, Any] = _counts_payload(census)
    else:
        payload = {
            "census": _counts_payload(census),
            "primitives": primitive_fingerprint(geometry, attributes),
        }
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _counts_only_refusal(role: str, stated: str) -> str:
    """The refusal an old, counts-only digest earns: recognised, never accepted.

    ``role`` is ``"plan"`` (the digest the plan recorded) or ``"expect"`` (the one
    a run was told to expect). Neither can be compared into "the page did not
    change": the digest never looked at position, pose, value or point list, so a
    match proves only that the counts agree. Saying "somebody changed the canvas"
    would be the opposite error — a definite accusation from a summary that cannot
    support one — and accepting it would restore 567-E-1.
    """
    if role == "plan":
        return (
            f"the plan's recorded page census ({stated[:12]}…) is a counts-only "
            "digest: it covers the designators and six counters, not each "
            "primitive's position, pose, value or point list, so it cannot show "
            "that the page is unchanged (a part moved, a wire re-routed, a flag "
            "moved or a value changed all leave it byte-identical). This plan was "
            "made before the per-primitive census (574 / 567-E-1): regenerate it "
            "(`boardwise draw plan`) so its baseline records a digest that covers "
            "the page's primitives"
        )
    return (
        f"the census digest this run was told to expect ({stated[:12]}…) is a "
        "counts-only digest: it covers the designators and six counters, not each "
        "primitive's position, pose, value or point list, so it cannot show that "
        "the page is unchanged. Re-read the page's census and pass the digest it "
        "reports now (`--expect-census`), or regenerate the plan — this run is "
        "refused, not accepted"
    )


def library_problems(
    plan: ChangePlan, profiles: Mapping[str, SymbolProfile] | None
) -> list[str]:
    """C6's pre-write leg: does the library still hash to the plan's table?

    The editor's library geometry is **not readable** through the bridge
    catalogue (`lib.symbol.get` returns metadata and its own declaration says "no
    geometry"), so the geometry this can check before any write is the profiles
    document the drawing was compiled from. That is a real guard and not a
    formality: a library file that moved (a symbol re-drawn, a pin added) makes
    every pin tip land somewhere else, silently. The editor-side half of the same
    question is answered *after* placement by the pin read-back, which is the only
    measurement that exists for it.

    ``None`` means the caller has no profiles document to hand over; that is
    reported as a problem-free "not checked" — never as a pass — by the caller.
    """
    if profiles is None:
        return []
    problems: list[str] = []
    try:
        current = dict(profile_table(profiles))
    except DrawPlanError as exc:
        return [f"the profiles document cannot be read: {exc}"]
    for ref, digest in plan.change.profile_hashes:
        if ref not in current:
            problems.append(
                f"{ref} is missing from the profiles document — the library this plan "
                "was compiled against is not the library it is being applied to"
            )
        elif current[ref] != digest:
            problems.append(
                f"{ref} hashes to {current[ref]!r} now, but the plan was compiled "
                f"against {digest!r} — the symbol's geometry changed, so every pin tip "
                "would land somewhere nobody laid out (054 C6)"
            )
    return problems


def _counter_problems(stated: PlanDrawBaseline, now: PlanDrawBaseline) -> list[str]:
    """The five counters, one by one, for the case the digest cannot separate (635B-06).

    Called only when the plan's recorded digest already *equals* the page's: the
    page is then exactly the one the plan was built against, so a counter that
    disagrees is a statement about the **document**, not about the canvas. The
    digest is taken from these numbers, which is why they can only disagree with a
    matching digest if the document was edited after it was written.
    """
    out: list[str] = []
    for label, before, after in (
        ("wireCount", stated.wire_count, now.wire_count),
        ("netflagCount", stated.netflag_count, now.netflag_count),
        ("netlabelCount", stated.netlabel_count, now.netlabel_count),
        ("unnumberedCount", stated.unnumbered_count, now.unnumbered_count),
        ("pinCount", stated.pin_count, now.pin_count),
    ):
        if before == after:
            continue
        out.append(
            f"the plan recorded {label} {before!r} and the page its own digest "
            f"matches holds {after!r} — the digest is taken from these counters, so a "
            "document where the two disagree was edited after it was written (635B-06)"
        )
    return out


def guard_problems(
    plan: ChangePlan,
    *,
    circuit_sha256: str = "",
    presentation_sha256: str = "",
    layout_sha256: str = "",
    profiles: Mapping[str, SymbolProfile] | None = None,
    page_uuid: str = "",
    geometry: Any = None,
    expect_census: str = "",
    plan_census: bool = True,
) -> list[str]:
    """Every guard 054 §四.1 names, as problems (empty list = all clear).

    One function so the order and the wording cannot drift between the plan-time
    print and the apply-time refusal:

    1. **the three digests** — the circuit spec, the presentation spec and the
       layout's own geometry (`LayoutPlan.geometry_sha256`). A caller that has no
       file to re-digest passes an empty string and gets no problem from that leg
       *plus* a caller-side "not checked" line; it never silently passes;
    2. **the library table** — see :func:`library_problems`;
    3. **the page** — the plan's page uuid against the one the caller resolved;
    4. **the census** — "someone changed the canvas by hand" (C5), the guard a
       local edit never needed. Two ways in, and they are the same comparison:
       the plan's own recorded census (a plan bound to a page at plan time, the
       ``plan_census`` leg) or ``expect_census``, the digest a previous run's
       report quoted — an **explicit demand**, which is checked whenever a
       geometry was handed over. An unbound plan with neither is not silently
       unguarded: the landing then has to be a *fresh* page, which apply checks by
       reading it. An **old counts-only digest** (the algorithm this module
       shipped before 574 / 567-E-1) is recognised on either leg and refused with
       its own reason — it never looked at pose, value or points, so it is never
       accepted and never reported as if it were evidence of a hand edit.

    ``plan_census=False`` defers the recorded-baseline leg, and apply does exactly
    that for its first pass: the plan's own postconditions have to be read first,
    because a page whose primitives *are* this drawing is not a page somebody
    changed, and refusing it would make a repeat apply (054 C4) impossible. The
    caller's ``expect_census`` is not deferred — it is a demand, not an inference.
    """
    problems: list[str] = []
    for label, stated, current in (
        ("circuitSha256", plan.change.circuit_sha256, circuit_sha256),
        ("presentationSha256", plan.change.presentation_sha256, presentation_sha256),
        ("layoutSha256", plan.change.layout_sha256, layout_sha256),
    ):
        if not current:
            continue
        if current != stated:
            problems.append(
                f"{label}: the plan was compiled against {stated!r} and the file now "
                f"hashes to {current!r} — recompile the drawing (054 §一 protection 1)"
            )
    problems.extend(library_problems(plan, profiles))
    if page_uuid and plan.source.page_uuid and page_uuid != plan.source.page_uuid:
        problems.append(
            f"the plan lands on page {plan.source.page_uuid}, but the run resolved page "
            f"{page_uuid} — a drawing must not land on a page nobody authorised"
        )
    if geometry is not None:
        now = canvas_census(geometry)
        if plan_census and plan.change.draw_baseline.digest:
            stated = plan.change.draw_baseline.digest
            if now.digest != stated:
                if stated == census_digest(plan.change.draw_baseline):
                    # 574: the baseline's digest is exactly what the counts-only
                    # algorithm answers for the counters the baseline itself
                    # recorded — so it *is* an old summary, whatever the page looks
                    # like now, and the refusal says so instead of accusing a hand
                    # edit the digest could never have seen.
                    problems.append(_counts_only_refusal("plan", stated))
                else:
                    problems.append(
                        "the page's primitives are not the ones the plan was built against: "
                        f"the plan recorded {census_phrase(plan.change.draw_baseline)} "
                        f"({plan.change.draw_baseline.digest[:12]}…), the page now has "
                        f"{census_phrase(now)} ({now.digest[:12]}…) — somebody changed "
                        "the canvas after the plan was made (054 C5)"
                    )
            else:
                # 635B-06: the digest is a hash of the counters *and* every
                # primitive, and it was the only thing compared — so a document
                # whose counters were edited after it was written still matched the
                # page, because nothing recomputed the numbers the digest was taken
                # from. Compared one by one only here: when the digest disagrees the
                # page is the story, and the counters would be a second accusation
                # about the same edit.
                problems.extend(_counter_problems(plan.change.draw_baseline, now))
        if expect_census and now.digest != expect_census:
            if expect_census == census_digest(now):
                problems.append(_counts_only_refusal("expect", expect_census))
            else:
                problems.append(
                    "the page's primitives are not the ones this run was told to expect: "
                    f"expected {expect_census[:12]}…, the page holds "
                    f"{census_phrase(now)} ({now.digest[:12]}…) — somebody changed the "
                    "canvas since the run that quoted that digest (054 C5)"
                )
    return problems


# --------------------------------------------------------- postconditions


def plan_pins(plan: ChangePlan) -> list[tuple[str, str]]:
    """Every ``(designator, pin)`` the plan places, in plan order."""
    out: list[tuple[str, str]] = []
    for part in plan.change.draw_parts:
        for pin in part.pins:
            out.append((part.designator, pin.number))
    return out


def _near(left: tuple[float, float], right: tuple[float, float], tol: float) -> bool:
    """Are these two readings the same point, within `tol`?

    At the page's own precision (`tol == PAGE_POINT_PRECISION / 2`) "the same
    point" is **the same 0.01 cell**, not `abs(...) <= tol`. Half a step is
    exactly the most the page's rounding can move a coordinate, so the
    difference between a planned point and the page's reading of it is *at most*
    0.005 — and in binary it can land a hair above: `-15.955` reads back as
    `-15.96` with a difference of `0.0050000000000008`, which `<=` calls a miss
    (measured, 567-E-3: 348 of the 4001 half-cent readings in `[-20, 20]`). A
    wider tolerance would answer it by swallowing the neighbouring grid step;
    comparing the cells says the page rounded the two readings onto the same
    step and cannot widen.
    """
    if tol == PAGE_POINT_PRECISION / 2.0:
        return round(left[0], 2) == round(right[0], 2) and round(left[1], 2) == round(
            right[1], 2
        )
    return abs(left[0] - right[0]) <= tol and abs(left[1] - right[1]) <= tol


def placement_problems(
    plan: ChangePlan,
    *,
    geometry: Any,
    pins: Mapping[tuple[str, str], tuple[float, float]],
) -> list[str]:
    """C1's protection 3, on its own: are the **parts** where the plan put them?

    Separate from :func:`postcondition_problems` because it runs in the middle of
    the run: after the parts are placed and their pins read back, and **before**
    any wire is drawn. The full canvas leg would fail there by construction (its
    wire half has nothing to find yet), and a check that is red until the next
    step is a check nobody can act on.
    """
    return _part_problems(plan, geometry, pins)


def value_problems(plan: ChangePlan, geometry: Any) -> list[str]:
    """Is every value the plan **writes** the value the page now states? (055 G2)

    The comparison the write needs and the plan's own postconditions promise:
    the design value goes into the editor's attribute channel, and the only
    honest way to say it landed is to read the part back. The reader is
    :func:`~boardwise.core.changeplan.resolve_on_page` — the same
    ``state.Designator || state.OtherProperty.Designator`` resolution and the
    same ``OtherProperty.Value`` precedence the 016 edit path reads, because
    ``OtherProperty`` *is* the channel ``sch.set_component_attribute`` writes and
    comparing against anywhere else would compare against a copy that cannot
    change.

    Three facts, three answers:

    * a part the plan does not claim a write for (``value_key`` empty) is not
      judged — that is what an empty key means, and it is how a pre-055 plan
      stays executable;
    * a part that is not on the page is **not** reported here: the parts leg owns
      "it did not land", and saying it twice would make one fault look like two;
    * a part that is there but states another value (or states no ``Value`` at
      all, which is a different fact and is said as such) is the problem this leg
      exists for.

    The comparison is exact, deliberately: the channel stores the string it was
    given and the connector's own ``applied`` is defined as an exact match against
    the same map, so a different string is a different value here. A drawing that
    needs ``4.7k`` == ``4.7kΩ`` semantics would be a *tolerance* decision, and
    this batch does not make it.
    """
    problems: list[str] = []
    for part in plan.change.draw_parts:
        if not part.value_key or not part.value:
            continue
        found = resolve_on_page(geometry, part.designator)
        if found.ambiguous:
            problems.append(
                f"{part.designator} resolves to {found.matching} primitives on the "
                f"page, so which one carries {part.value_key}={part.value!r} cannot "
                "be stated (the plan places one part per designator)"
            )
            continue
        component = found.component
        if component is None:
            continue
        if not component.value_key:
            problems.append(
                f"{part.designator} is on the page but states no {part.value_key} at "
                f"all, and the plan writes {part.value!r} into it — 'the value is "
                "empty' and 'the primitive has no such key' are different facts"
            )
            continue
        if component.value != part.value:
            problems.append(
                f"{part.designator}.{part.value_key} reads {component.value!r} on the "
                f"page and the plan writes {part.value!r} "
                f"(read from {component.value_key}) — the value did not land "
                "(055 G2: the design value is written through "
                "sch.set_component_attribute and read back)"
            )
    return problems


@dataclass(frozen=True)
class PageDeviceRecord:
    """What a ``sch.geometry`` dump says one placed part *is*, read tolerantly.

    Deliberately **not** ``state.Component.uuid``: a live V4 run measured that
    this field is the document's own device-record id (device
    ``b948db94476e4027ac8953235755ec96`` requested, ``state.Component.uuid``
    ``6fe130e2666a04e2`` on the page, and ``lib.device.get(6fe130…)`` answers
    ``found:false``), so comparing it with the library uuid refuses every
    legitimate placement. What identifies the device on the page is the
    **library symbol** it was drawn with plus the sub-part name and the
    properties the host copied from the library:

    * ``symbol_name`` — ``state.Symbol.name``, the library symbol's **name**;
      ``state.Symbol.uuid`` is deliberately **not** compared with anything: a live
      V4 page answered a document symbol-record id there (0/47 of the P1 page's
      symbol uuids matched the library's own ``association.symbolUuid``), so it is
      a document id, not a library id;
    * ``symbol_library_uuid`` — ``state.Symbol.libraryUuid``, or the same library
      as reported by the component record when the dump carries no Symbol;
    * ``sub_part_name`` — ``state.SubPartName`` (``state.SubPart`` is the one
      equivalent spelling the host has also answered);
    * ``manufacturer_id`` / ``supplier_id`` — ``state.ManufacturerId`` /
      ``state.SupplierId``.

    Every field is what the page says, never what the plan wants: the comparison
    lives in :func:`identity_problems`. A missing symbol name / library uuid /
    sub-part is a refusal there; an empty copied property (``ManufacturerId`` /
    ``SupplierId``) is *unavailable copied evidence* and is listed as such, never
    silently passed off as agreement.
    """

    designator: str = ""
    symbol_name: str = ""
    symbol_library_uuid: str = ""
    sub_part_name: str = ""
    manufacturer_id: str = ""
    supplier_id: str = ""


def page_device_record(geometry: Any, designator: str) -> PageDeviceRecord | None:
    """One placed part's page-side identity record, or ``None`` when not there."""
    wanted = designator.strip().upper()
    if not wanted or not isinstance(geometry, dict):
        return None
    for entry in geometry.get("components") or []:
        state = _state(entry)
        name = _text(state.get("Designator")) or _text(
            (state.get("OtherProperty") or {}).get("Designator")
            if isinstance(state.get("OtherProperty"), dict)
            else ""
        )
        if name.upper() != wanted:
            continue
        symbol = state.get("Symbol") if isinstance(state.get("Symbol"), dict) else {}
        component = state.get("Component") if isinstance(state.get("Component"), dict) else {}
        return PageDeviceRecord(
            designator=name,
            symbol_name=_text(symbol.get("name")) or _text(state.get("SymbolName")),
            symbol_library_uuid=(
                _text(symbol.get("libraryUuid")) or _text(component.get("libraryUuid"))
            ),
            sub_part_name=_text(state.get("SubPartName")) or _text(state.get("SubPart")),
            manufacturer_id=_text(state.get("ManufacturerId")),
            supplier_id=_text(state.get("SupplierId")),
        )
    return None


@dataclass(frozen=True)
class LibraryDeviceEvidence:
    """What ``lib.device.get`` says about the device a plan asked for.

    The evidence chain a page-side record is compared against, read from the
    host's own answer without inventing anything:

    * ``found`` — the library answers this uuid at all;
    * ``library_uuid`` — the library the device belongs to;
    * ``symbol_uuid`` — ``association.symbolUuid`` (or
      ``association.symbol.uuid`` when the host nests it). It is the **key**
      ``lib.symbol.get`` is asked about, never something compared with the page;
    * ``symbol_name`` — the name ``lib.symbol.get(symbol_uuid)`` answers, which is
      what the page's ``state.Symbol.name`` is compared with;
    * ``sub_part_names`` — ``subPartNames``;
    * ``manufacturer_id`` / ``supplier_id`` — ``item.property.manufacturerId`` /
      ``item.property.supplierId`` (the item's own top-level keys are accepted
      when the host puts them there instead).
    """

    found: bool = False
    library_uuid: str = ""
    symbol_uuid: str = ""
    symbol_name: str = ""
    sub_part_names: tuple[str, ...] = ()
    manufacturer_id: str = ""
    supplier_id: str = ""

    @property
    def sub_part_evidence(self) -> str:
        """``"available"`` / ``"unavailable"`` — what the library states.

        Measured on the live library (22/22 devices found): some devices answer
        ``subPartNames: ['']`` — the field exists but states nothing. That is not
        "the sub-part matches"; it is *no sub-part evidence*, and the identity
        then rests on the symbol, any copied properties the host actually
        returned, and the fresh geometry (all reported as such). A library that
        states neither sub-parts nor properties nor a symbol proves nothing and
        is refused.
        """
        return "available" if self.sub_part_names else "unavailable"


def library_symbol_name(answer: Any) -> str:
    """The library symbol's own name from one ``lib.symbol.get`` answer.

    Empty means the answer carries no name — an unresolvable symbol, never a
    reason to compare a document id instead.
    """
    if not isinstance(answer, dict):
        return ""
    item = answer.get("item") if isinstance(answer.get("item"), dict) else {}
    return _text(item.get("name")) or _text(item.get("title"))


def library_device_evidence(
    answer: Any, symbol_answer: Any = None
) -> LibraryDeviceEvidence:
    """Normalise one ``lib.device.get`` answer (the bridge's envelope).

    ``symbol_answer`` is the ``lib.symbol.get(association.symbolUuid)`` answer the
    caller made next; its own name is the only symbol fact the page is compared
    with (the page's ``Symbol.uuid`` is a document id — 0/47 matched live).
    """
    if not isinstance(answer, dict):
        return LibraryDeviceEvidence()
    item = answer.get("item") if isinstance(answer.get("item"), dict) else {}
    association = item.get("association") if isinstance(item.get("association"), dict) else {}
    property_map = item.get("property") if isinstance(item.get("property"), dict) else {}
    symbol = association.get("symbol") if isinstance(association.get("symbol"), dict) else {}
    raw_names = item.get("subPartNames")
    names = tuple(
        _text(name) for name in (raw_names if isinstance(raw_names, (list, tuple)) else [])
        if _text(name)
    )
    return LibraryDeviceEvidence(
        found=bool(answer.get("found", bool(item))),
        library_uuid=_text(answer.get("libraryUuid")) or _text(item.get("libraryUuid")),
        symbol_uuid=_text(association.get("symbolUuid")) or _text(symbol.get("uuid")),
        symbol_name=library_symbol_name(symbol_answer),
        sub_part_names=names,
        manufacturer_id=(
            _text(property_map.get("manufacturerId")) or _text(item.get("manufacturerId"))
        ),
        supplier_id=_text(property_map.get("supplierId")) or _text(item.get("supplierId")),
    )


def copied_property_evidence(
    part: PlanDrawPart,
    page: PageDeviceRecord | None,
    library: LibraryDeviceEvidence | None,
) -> tuple[list[str], list[str]]:
    """The copied-property leg, as ``(problems, unavailable)``.

    ``problems`` are disagreements: the library states a value and the page states
    a **different non-empty** value. ``unavailable`` lists the fields
    (``"<designator>.<label>"``) where the library states a value and the page
    states **nothing** — the host copied no property at all.

    The two are deliberately not the same claim. A live V4 measurement of the P1
    page found ``state.ManufacturerId`` / ``state.SupplierId`` left empty on 40 of
    47 placed parts (the other 7 carried copied properties), while
    ``state.Symbol.name`` and ``state.Symbol.libraryUuid`` matched the library
    exactly: for those 40, the host's ``sch.place_component`` copied neither
    property. Treating the empty field as a conflict refused a correct placement
    after 47 parts were already on the page; the evidence is simply *unavailable*,
    and the report says so. A
    non-empty value that differs is still a different device and still refused —
    this leg is not relaxed.
    """
    spot = part.designator or part.spec_id
    problems: list[str] = []
    unavailable: list[str] = []
    if library is None or not library.found or page is None:
        return problems, unavailable
    for label, library_value, page_value in (
        ("ManufacturerId", library.manufacturer_id, page.manufacturer_id),
        ("SupplierId", library.supplier_id, page.supplier_id),
    ):
        if not library_value:
            continue
        if not page_value:
            unavailable.append(f"{spot}.{label}")
            continue
        if page_value != library_value:
            problems.append(
                f"{spot}.{label} reads {page_value!r} on the page, and library device "
                f"{part.device_uuid} states {library_value!r} — a copied property that "
                "disagrees with the library is not the same device"
            )
    return problems, unavailable


def identity_problems(
    part: PlanDrawPart,
    page: PageDeviceRecord | None,
    library: LibraryDeviceEvidence | None,
    *,
    evidence_error: str = "",
) -> list[str]:
    """Is the part the page placed the device the library says the plan asked for?

    The identity is **evidence-based**, because the two documents name the same
    device by different ids: the plan names a library ``deviceUuid``, the page
    carries a ``Symbol`` uuid, a sub-part name and the properties the host copied
    from the library. The chain:

    1. the requested uuid must exist in the library (``found``), and that entry
       must belong to the library the plan states;
    2. the library's ``association.symbolUuid`` must resolve through
       ``lib.symbol.get`` to a **name**, and that name must be the page's
       ``state.Symbol.name``. No document id is compared with any library id:
       measured live, both ``state.Component.uuid`` and ``state.Symbol.uuid`` are
       the document's own record ids (0/47 of the P1 page's symbol uuids matched
       the library's ``association.symbolUuid``);
    3. the page's ``state.SubPartName`` must be one of the library's
       ``subPartNames``;
    4. when the library states a manufacturer id / Supplier Part, the page's own
       ``state.ManufacturerId`` / ``state.SupplierId`` must equal it **whenever the
       page states one at all** (a non-empty library fact is a fact to check, never
       one to skip). A page field the host left empty is *unavailable copied
       evidence* — measured live on V4, the host places by ``deviceUuid`` and
       leaves both fields blank while the symbol name / library uuid agree — and is
       reported as ``copiedPropertyEvidenceUnavailable`` instead of refused; a
       non-empty page value that differs is still a different device;
    5. the page's symbol must belong to the plan's library too.

    An unavailable evidence answer (``library is None``, ``found`` false, or a
    symbol uuid ``lib.symbol.get`` cannot name) is a refusal and **not** a
    fallback: both page ids are document records (``state.Component.uuid`` is not
    the library device uuid — ``lib.device.get`` does not resolve it — and
    ``state.Symbol.uuid`` is not ``association.symbolUuid``), so comparing either
    rejects a correct placement. Same coordinates and same pins are not the same
    claim either; the fresh pin/body read-back stays the geometry gate.
    """
    spot = part.designator or part.spec_id
    problems: list[str] = []
    if library is None or not library.found:
        why = evidence_error or "the library answered no such device"
        problems.append(
            f"{spot} is planned from library device {part.device_uuid}/"
            f"{part.library_uuid}, and `lib.device.get` cannot resolve it ({why}) — a "
            "device uuid nothing in the library resolves is not evidence that "
            "anything was placed, and the page's own Component.uuid is the document's "
            "device-record id, not the library id, so it is never used as a fallback"
        )
        return problems
    if library.library_uuid and library.library_uuid != part.library_uuid:
        problems.append(
            f"{spot}: the library answers device {part.device_uuid} in library "
            f"{library.library_uuid}, and the plan names library {part.library_uuid} — "
            "a device uuid belongs to exactly one library"
        )
    if page is None:
        problems.append(
            f"{spot} is not on the page: `sch.geometry` reports no component with that "
            f"designator, so the identity of a library device "
            f"{part.device_uuid}/{part.library_uuid} cannot be confirmed"
        )
        return problems
    if not library.symbol_uuid:
        problems.append(
            f"{spot}: the library entry for device {part.device_uuid} states no "
            "association.symbolUuid, so there is no library symbol to name the page's "
            "symbol with"
        )
    elif not library.symbol_name:
        problems.append(
            f"{spot}: `lib.symbol.get({library.symbol_uuid})` answers no name, so the "
            "page's Symbol.name cannot be judged — a document Symbol.uuid is not a "
            "library id and is never compared instead"
        )
    elif not page.symbol_name:
        problems.append(
            f"{spot} is on the page but its state.Symbol.name is empty — the symbol "
            f"library device {part.device_uuid} is drawn with cannot be read back"
        )
    elif page.symbol_name != library.symbol_name:
        problems.append(
            f"{spot} is drawn with symbol {page.symbol_name!r} on the page, and library "
            f"device {part.device_uuid} names its symbol {library.symbol_name!r} — a "
            "different library symbol is a different device, whatever the coordinates "
            "and pins say"
        )
    if not library.sub_part_names:
        # Measured live: `subPartNames: ['']` is a real answer (22/22 devices found,
        # one of them a C22P chip). An empty list is no sub-part evidence, not a
        # mismatch — the identity may rest on the symbol plus the copied
        # properties, and only if *those* are also absent is there nothing to
        # judge (the symbol problem above already covers a missing symbol).
        if not (
            library.symbol_name
            and (library.manufacturer_id or library.supplier_id)
        ):
            problems.append(
                f"{spot}: the library entry for device {part.device_uuid} states no "
                "subPartNames and no manufacturer/supplier property, so the page's "
                "identity has no evidence left to be judged against"
            )
    elif page.sub_part_name not in library.sub_part_names:
        problems.append(
            f"{spot} reads SubPartName {page.sub_part_name!r} on the page, and library "
            f"device {part.device_uuid} states "
            f"{', '.join(library.sub_part_names)} — a sub-part the device does not "
            "carry is a different device"
        )
    property_problems, _unavailable = copied_property_evidence(part, page, library)
    problems.extend(property_problems)
    if not page.symbol_library_uuid:
        problems.append(
            f"{spot}: the page states no library for its Symbol, so the library the "
            "device was placed from cannot be compared"
        )
    elif page.symbol_library_uuid != part.library_uuid:
        problems.append(
            f"{spot}'s symbol belongs to library {page.symbol_library_uuid} on the "
            f"page, and the plan names library {part.library_uuid}"
        )
    return problems


def device_identity_problems(
    plan: ChangePlan,
    pages: Mapping[str, PageDeviceRecord | None],
    library: Mapping[tuple[str, str], LibraryDeviceEvidence],
    errors: Mapping[tuple[str, str], str] | None = None,
) -> list[str]:
    """The identity leg over every part whose plan states the pair.

    A plan that names LCSC numbers only keeps exactly the checks it had: there is
    no pair to verify, and inventing one from the page would compare the page with
    itself.
    """
    problems: list[str] = []
    for part in plan.change.draw_parts:
        if not (part.device_uuid and part.library_uuid):
            continue
        key = (part.device_uuid, part.library_uuid)
        problems.extend(
            identity_problems(
                part,
                pages.get(part.designator),
                library.get(key),
                evidence_error=str((errors or {}).get(key) or ""),
            )
        )
    return problems


def unavailable_copied_properties(
    plan: ChangePlan,
    pages: Mapping[str, PageDeviceRecord | None],
    library: Mapping[tuple[str, str], LibraryDeviceEvidence],
) -> list[str]:
    """``["R1.ManufacturerId", ...]`` — library-stated properties the page left empty.

    The structured half of :func:`copied_property_evidence`, over the same parts
    :func:`device_identity_problems` judges. Reported in
    ``write.deviceIdentity.copiedPropertyEvidenceUnavailable`` so an apply that
    passes on the symbol / sub-part / geometry evidence still states which copied
    properties it could not read back, rather than claiming a comparison it never
    made.
    """
    unavailable: list[str] = []
    for part in plan.change.draw_parts:
        if not (part.device_uuid and part.library_uuid):
            continue
        _problems, fields = copied_property_evidence(
            part,
            pages.get(part.designator),
            library.get((part.device_uuid, part.library_uuid)),
        )
        unavailable.extend(fields)
    return unavailable


def postcondition_problems(
    plan: ChangePlan,
    *,
    live: Mapping[tuple[str, str], str] | None = None,
    geometry: Any = None,
    pins: Mapping[tuple[str, str], tuple[float, float]] | None = None,
    flags_before: int | None = None,
) -> dict[str, list[str]]:
    """Is what the plan promised actually on the page? Both legs, 036's shape.

    ``{"live": [...], "canvas": [...]}`` — the same dict
    `engines.subcircuit.postcondition_problems` returns, for the same reason
    (029/035/036's flow reads one of them per leg and
    `all_satisfied` is what decides), so apply can reuse the flow's shape
    verbatim and "already done" cannot disagree with "done":

    * **live** — the editor's own netlist (`sch.netlist`), pin by pin: for every
      pin the plan places, the other pins it is one net with. **Membership, never
      names**: an auto-numbered net name changes whenever the wiring changes
      (measured 035/036). This is the acceptance's main judgement (037);
    * **canvas** — `sch.geometry` plus the placed parts' own pin read-back: is
      each part at its planned point and pose, does each expected pin sit within
      half a lattice step of its expected offset (that is
      :func:`placement_problems`), is each planned wire's own endpoints on the
      page under that net, does every part the plan claims a value write for
      state that value (that is :func:`value_problems`, 055 G2), is each planned
      flag on its own point **under its own net** (that is :func:`_flag_problems`,
      163b), and (when the caller read the page before the writes) did exactly
      the promised number of flags appear.
    """
    state: dict[str, list[str]] = {"live": [], "canvas": []}
    if live is not None:
        state["live"].extend(_live_problems(plan, live))
    if geometry is not None:
        state["canvas"].extend(_part_problems(plan, geometry, pins or {}))
        state["canvas"].extend(_wire_problems(plan, geometry))
        state["canvas"].extend(value_problems(plan, geometry))
        # The identity leg is NOT here: it needs the library's own evidence
        # (`lib.device.get`) beside the page dump, and this function only has the
        # canvas. `draw apply` runs it as its own leg instead.
        state["canvas"].extend(_flag_problems(plan, geometry))
        if flags_before is not None:
            expected = len(plan.change.draw_flags)
            now = addcomponent.netflag_count(geometry)
            if now - flags_before != expected:
                state["canvas"].append(
                    f"the page carries {now - flags_before:+d} flag(s) more than before "
                    f"the run, and the plan places {expected} "
                    + (
                        "— a flag that did not land leaves a rail unconnected"
                        if now - flags_before < expected
                        else "— something else added a flag"
                    )
                )
    return state


def all_satisfied(state: Mapping[str, list[str]]) -> bool:
    """Both legs empty, the way `subcircuit.all_satisfied` reads the same dict."""
    return not state.get("live") and not state.get("canvas")


def _live_key(pin: str) -> tuple[str, str]:
    """``<designator>.<pin>`` as the ``sch.netlist`` mapping spells it."""
    designator, _sep, number = pin.partition(".")
    return designator, number


def _spec_nets(plan: ChangePlan) -> list[tuple[list[str], list[str]]]:
    """The plan's own pins, grouped the way the **spec** groups them (530D).

    One entry per spec net: its members as the plan states them, and the plan's
    pins that carry them.  The grouping is over ``change.islands`` (121's netlist
    expectation, one entry per pin, ``mates`` including the pin itself), so two
    pins of one net give one group rather than two identical ones.
    """
    groups: dict[tuple[str, ...], set[str]] = {}
    for island in plan.change.islands:
        groups.setdefault(tuple(sorted(island.mates)), set()).add(island.pin)
    return [(list(members), sorted(pins)) for members, pins in sorted(groups.items())]


def planned_net_names(plan: ChangePlan) -> dict[str, str]:
    """``<designator>.<pin>`` -> the name the plan puts on the page for that pin.

    Read off the plan's own conductors and flags (their ``from_pin`` / ``on_pin``
    are spelled in spec ids, which the pool maps to designators).  A pin the plan
    draws no named carrier for is simply absent — which is the ordinary case for
    an island-internal net, and the reason the partition half exists.
    """
    pool = {part.spec_id: part.designator for part in plan.change.draw_parts}
    out: dict[str, str] = {}
    for wire in plan.change.draw_wires:
        if not wire.net or not wire.from_pin:
            continue
        spec_id, _sep, number = wire.from_pin.partition(".")
        designator = pool.get(spec_id)
        if designator and number:
            out.setdefault(f"{designator}.{number}", wire.net)
    for flag in plan.change.draw_flags:
        if not flag.net or not flag.on_pin:
            continue
        spec_id, _sep, number = flag.on_pin.partition(".")
        designator = pool.get(spec_id)
        if designator and number:
            out.setdefault(f"{designator}.{number}", flag.net)
    return out


def live_partitions(
    plan: ChangePlan, live: Mapping[tuple[str, str], str]
) -> list[dict]:
    """One row per spec net: what the plan says, and what the editor's netlist says.

    This is 530D's **mapping**, and it is the evidence `draw apply` writes for the
    connectivity re-verification — 「同一组脚 ⇔ 同一条网」 made readable rather
    than only judged.  Each row carries:

    * ``pins`` / ``wanted`` — the spec net's pins, as the plan states them;
    * ``net`` — the name the plan puts on the page for them (``""`` when it puts
      none: 岳's ruling A leaves an island-internal net unnamed, `named_wire_nets`);
    * ``live`` — the editor's own name for the partition the pins landed on, and
      ``liveNames`` — every name the pins landed under (more than one is the
      "one spec net drawn as two" failure);
    * ``partition`` — every planned pin the editor puts on that live net, i.e. the
      live partition restricted to this plan (a pin of *another* spec net in here
      is the "two spec nets drawn as one" failure);
    * ``anchored`` — whether the page states this net's name with a flag or a
      label, which is what decides *how* it is checked (`_live_problems`);
    * ``others`` — company from outside the plan, which is reported and not judged
      (054 C7: the editor's netlist is project-wide);
    * ``siblings`` — the plan's pins sharing the live net, for the reader.
    """
    planned = {f"{designator}.{pin}" for designator, pin in plan_pins(plan)}
    names = planned_net_names(plan)
    anchored = named_wire_nets(plan) | {
        item.net for item in plan.change.draw_flags if item.net
    }
    live_of: dict[str, str] = {}
    for pin in planned:
        name = live.get(_live_key(pin))
        if name is not None:
            live_of[pin] = name
    rows: list[dict] = []
    for members, pins in _spec_nets(plan):
        landed = [live_of[pin] for pin in pins if pin in live_of]
        distinct = sorted({name for name in landed if name})
        here = distinct[0] if len(distinct) == 1 else ""
        stated = sorted({names[pin] for pin in pins if names.get(pin)})
        partition = sorted(
            pin for pin in planned if here and live_of.get(pin) == here
        )
        rows.append({
            "pins": pins,
            "wanted": sorted(members),
            "net": stated[0] if len(stated) == 1 else "",
            "live": here,
            "liveNames": distinct,
            "partition": partition,
            "anchored": bool(set(stated) & anchored),
            "others": sorted(pin for pin in partition if pin not in set(pins)),
            "siblings": sorted(pin for pin in planned - set(pins)
                               if live_of.get(pin) == here and here),
            "landed": len(landed),
        })
    return rows


def _live_problems(
    plan: ChangePlan, live: Mapping[tuple[str, str], str]
) -> list[str]:
    """The netlist leg: **the plan's own pins**, as one netlist or as partitions.

    Membership, never names (035 round 4): an auto-named net is renumbered
    whenever the wiring changes, so "which pins are together" is the fact.  Until
    530D the reading was one thing; 岳's ruling A takes the net's name off the
    wire, so a net the page gives no flag and no label to lands under the editor's
    own auto name (``NET1…``) and there is nothing to read by name — the reading
    therefore comes in two halves, and `live_partitions` says how each net is read:

    * a net the page **states the name of** (a flag, or a label — `named_wire_nets`)
      is read **by name**: every pin of it must sit under that one name, and the
      partition must be the spec net's pins;
    * every other net is read by **partition equivalence**: the live net holding
      its pins holds exactly its pins.  「同一组脚 ⇔ 同一条网」 — the geometry is
      all the editor has to say, and it says the same thing a name would.

    Both halves refuse the same two shapes, and they are named apart so the report
    says which one happened: one spec net **drawn as two** (a conductor missing, or
    a name that did not land) and two spec nets **drawn as one** (a short).

    The comparison is scoped to the plan's own pins, and **that scoping is a
    measurement, not a convenience** (054 C7, 2026-09-28): the editor's netlist is
    **project-wide**, so two pages that name a net ``VIN`` share one net — landing
    the divider on a second page made the running page's netlist answer ``R4.1 is
    on net 'VIN' with ['R1.1', 'R4.1']``, where ``R1.1`` sits on another page.
    The exact-membership reading then refused a drawing that was wired exactly as
    planned, and it would refuse every second module whose nets are named the way
    the first one's are. So **company from outside the plan is reported, not
    judged** — it is what the name means in a flat multi-page project, and whether
    that is wanted is a naming decision (052's labelPolicy) this batch does not make.
    """
    problems: list[str] = []
    for row in live_partitions(plan, live):
        pins = set(row["pins"])
        if row["landed"] < len(pins):
            absent = [
                pin for pin in row["pins"] if _live_key(pin) not in live
            ]
            problems.append(
                f"{absent[0]} is not in the editor's netlist at all "
                "(the part or the pin did not land)"
            )
            continue
        if len(row["liveNames"]) > 1:
            problems.append(
                f"the spec net {row['wanted'][0] if row['wanted'] else ''} is drawn as "
                f"{len(row['liveNames'])} partitions on the page "
                f"({', '.join(repr(name) for name in row['liveNames'])}) over "
                f"{sorted(pins)} — one spec net coming apart is a conductor that did "
                "not land, or a name that did"
            )
            continue
        if set(row["partition"]) != pins:
            problems.append(
                f"{row['pins'][0]} is on net {row['live']!r} with "
                f"{row['others'] or 'nothing'} among this plan's pins, but the plan "
                f"says {row['wanted']}"
            )
            continue
        if row["anchored"] and row["live"] != row["net"]:
            # The partition is right; the **name** is not.  Read only where the page
            # states one (ruling A): a net the page anchors with a flag or a label
            # whose pins land under a different name is a name that did not land —
            # and on a flat multi-page project that is also what two islands' halves
            # of one signal look like when the label is missing.
            problems.append(
                f"the plan states this net's name as {row['net']!r} with a flag or a "
                f"label, and the editor has {sorted(pins)} under {row['live']!r}"
            )
    return problems


def live_islands(
    plan: ChangePlan, live: Mapping[tuple[str, str], str]
) -> list[dict]:
    """Every planned pin, its live net name and who else is on it (054's evidence).

    ``others`` is the project-wide company :func:`_live_problems` deliberately
    does not judge: pins outside this plan that the editor puts on the same net,
    which in a flat multi-page project is what a shared net *name* means.

    Since 530D each row also carries the **partition reading** of its net — the
    plan's stated name for it, the editor's own name for the partition, every
    planned pin on that partition, and whether the page anchors the name with a
    flag or a label.  That is `live_partitions`' row for the same net, so a reader
    of the report can see the mapping the re-verification used rather than only
    its verdict.
    """
    planned = {f"{designator}.{pin}" for designator, pin in plan_pins(plan)}
    live_of: dict[str, str] = {}
    for pin in planned:
        name = live.get(_live_key(pin))
        if name is not None:
            live_of[pin] = name
    island_of: dict[str, set[str]] = {}
    for name in {net for net in live.values() if net}:
        island_of[name] = {
            f"{designator}.{pin}"
            for (designator, pin), net in live.items()
            if net == name
        }
    net_row: dict[tuple[str, ...], dict] = {
        tuple(row["wanted"]): row for row in live_partitions(plan, live)
    }
    rows: list[dict] = []
    for island in plan.change.islands:
        designator, _sep, pin = island.pin.partition(".")
        name = live.get((designator, pin), "")
        members = island_of.get(name, set())
        partition = net_row.get(tuple(sorted(island.mates)), {})
        rows.append({
            "pin": island.pin,
            "net": name,
            "mates": sorted(island.mates),
            "others": sorted(member for member in members if member not in planned),
            "plannedName": partition.get("net", ""),
            "anchored": partition.get("anchored", False),
            "livePartition": partition.get("partition", []),
            "liveNames": partition.get("liveNames", []),
        })
    return rows


def _part_problems(
    plan: ChangePlan,
    geometry: Any,
    pins: Mapping[tuple[str, str], tuple[float, float]],
) -> list[str]:
    """The parts and their pins: where they are, and where the editor says they are."""
    problems: list[str] = []
    origins = addcomponent.component_origins(geometry)
    for part in plan.change.draw_parts:
        spot = origins.get(part.designator)
        if spot is None:
            problems.append(
                f"{part.designator} is not on the page "
                f"(the plan places it at ({part.x:g}, {part.y:g}))"
            )
            continue
        if not _near(spot, (part.x, part.y), HALF_GRID):
            problems.append(
                f"{part.designator} is at ({spot[0]:g}, {spot[1]:g}) and the plan puts "
                f"it at ({part.x:g}, {part.y:g}) — further apart than the "
                f"{HALF_GRID:g}-unit tolerance"
            )
        read_for_part = {
            number: point
            for (designator, number), point in pins.items()
            if designator == part.designator
        }
        if part.pins and not read_for_part:
            problems.append(
                f"{part.designator}'s pin coordinates were not read back, so its "
                f"{len(part.pins)} pin(s) could not be compared with the plan"
            )
            continue
        for pin in part.pins:
            read = read_for_part.get(pin.number)
            if read is None:
                problems.append(
                    f"{part.designator} reports no pin {pin.number}, but the plan's "
                    f"{part.symbol_ref} has one"
                )
                continue
            want = (round(spot[0] + pin.dx, 6), round(spot[1] + pin.dy, 6))
            if not _near(read, want, HALF_GRID):
                problems.append(
                    f"{part.designator}.{pin.number} reads back at "
                    f"({read[0]:g}, {read[1]:g}) but the plan expects "
                    f"({want[0]:g}, {want[1]:g}) — off by "
                    f"({read[0] - want[0]:+.1f}, {read[1] - want[1]:+.1f}) units, more "
                    f"than the {HALF_GRID:g}-unit tolerance: the library symbol on this "
                    "host is not the one the drawing was laid out with (054 C6)"
                )
    return problems


def is_label_wire(wire: PlanDrawWire) -> bool:
    """Is this planned wire the drawing's **label** for its net? (530D)

    True when the plant that built it wrote one of :data:`LABEL_WIRE_PURPOSES` in
    its ``purpose`` — 057's name stub on the page path, an island's boundary label
    on 520m's.  A label on this host is a wire whose name the editor prints
    (`sch.place_netlabel` is measured unusable, 029), so this is also the answer
    to "does this wire carry the net's name".
    """
    purpose = wire.purpose or ""
    return any(marker in purpose for marker in LABEL_WIRE_PURPOSES)


def label_wire_nets(plan: ChangePlan) -> set[str]:
    """The nets this plan draws a **label** on: one of its wires is the label.

    Read off the wires rather than off a list of names, because that is where the
    landing keeps it (a plan's labels are its wires — see :func:`is_label_wire`).
    """
    return {wire.net for wire in plan.change.draw_wires if wire.net and is_label_wire(wire)}


def wire_carries_its_name(wire: PlanDrawWire) -> bool:
    """Does this wire land with its net's name?  Exactly when it **is** the label.

    The landing's whole half of 岳's ruling A: ``sch.place_wire`` takes ``net`` as an
    optional parameter, and this decides whether this plan passes it.  A named
    conductor is a name the host prints at the middle of a wire that is not the
    name — 8 of the flyback page's 8 hard violations were exactly that.
    """
    return bool(wire.net) and is_label_wire(wire)


def named_wire_nets(plan: ChangePlan) -> set[str]:
    """The nets this plan states a name for with a **label** (not with a flag).

    These are the netlist's name-anchored nets: the ones a reader — and
    `_live_problems` — can check by name rather than by partition alone.  The
    landing does not name *all* of their wires, only the label's own one
    (:func:`wire_carries_its_name`), but a net is named as soon as one wire of it
    carries the name, because the editor takes the name from that wire.
    """
    return set(label_wire_nets(plan)) - {
        item.net for item in plan.change.draw_flags if item.net
    }


def unnamed_nets(plan: ChangePlan) -> set[str]:
    """The nets **none** of whose wires land with a name (069 sec.9, widened by 530D).

    A net the plan states with a flag carries its name on the flag; naming its wires
    too prints the name twice, which is what 岳 sent the landed page back for
    (「有了旗标就不要反复标注网络标识了。看着很乱啊」). `draw apply` therefore places
    those wires unnamed — which is exactly what a hand-drawn rail looks like to the
    editor (岳's own P22: its wires answer ``Net: ""`` while its flags carry the
    names, and the netlist still joins them by geometry).

    **530D (岳's ruling A, 2026-10-21) widens this to every net the drawing gives
    no name of its own**, and to every wire of a net that is not the label itself:
    a rail flag's conductor and an island-internal net's conductor were both still
    drawn named, and the host printed a blue row at the middle of every one of
    those segments.  The set below is the net-level reading of the same rule
    (:func:`wire_carries_its_name` is the per-wire one, and the landing uses that).

    The places that read a landed wire back — the canvas leg and the discard —
    therefore match those wires by **geometry**: the page has no name to match them
    by, and the netlist leg is what says which net they are on.
    """
    return {
        wire.net for wire in plan.change.draw_wires
        if wire.net and not wire_carries_its_name(wire)
    }


def _flag_problems(plan: ChangePlan, geometry: Any) -> list[str]:
    """Each planned net flag, on its own point **and** under its own net (163b).

    The count check in :func:`postcondition_problems` says *how many* flags the
    page gained; it cannot say *which*. A flag placed on the wrong pin of the
    same page adds exactly one flag, so the census difference reads as
    satisfied — the rail the plan meant to name is unconnected and the report is
    green. The page states a flag's net and origin (`census_items`), so the
    plan's own claim is checkable item by item: exactly one flag of the planned
    net within half a lattice step of the planned point. This is the identity
    `discard_selection` recognises a plan's flag by, read in the other
    direction, and it means "not there yet" and "landed somewhere else" are
    different sentences.

    It runs on the pre-write read too (the idempotence probe), which is what
    makes a repeat run's `already_applied` mean "at these points under these
    nets" rather than "the page has as many flags as it should".
    """
    if not plan.change.draw_flags:
        return []
    rows = [row for row in census_items(geometry) if row["kind"] == "netflag"]
    problems: list[str] = []
    for flag in plan.change.draw_flags:
        spot = (flag.x, flag.y)
        label = (
            f"{flag.kind or 'net'} flag {flag.net or '(unnamed)'} at "
            f"({spot[0]:g}, {spot[1]:g})"
        )
        here = [
            row for row in rows
            if row["x"] is not None and row["y"] is not None
            and _near((row["x"], row["y"]), spot, HALF_GRID)
        ]
        mine = [row for row in here if (row["net"] or "") == flag.net]
        if len(mine) == 1:
            continue
        if not here:
            problems.append(
                f"{label}: no flag is on the page there — the rail it names is left "
                "unconnected unless something else reaches it"
            )
        elif not mine:
            problems.append(
                f"{label}: the page carries "
                + ", ".join(f"a {row['net'] or '(no net)'} flag {row['id']}" for row in here)
                + " there, and the plan's flag is not one of them"
            )
        else:
            problems.append(
                f"{label}: {len(mine)} flags answer to it "
                f"({', '.join(row['id'] for row in mine)}) — which one is the plan's "
                "cannot be stated"
            )
    return problems


def ground_family_observations(
    glyphs: Mapping[str, str], refs: Mapping[str, str] | None = None
) -> list[str]:
    """The 180 two-family observations: ≥2 ground families on **one** host glyph.

    ``glyphs`` maps a ground net to the host glyph its flag actually landed on —
    a library device uuid on the by-symbol path (180), or ``place_power
    <kind>`` on the fallback. 178b measured ``sch.place_power`` drawing every
    ground net as one ``Ground-GND``; two families a reader cannot tell apart
    are not an isolation statement at all, and a page with ≥2 ground families
    whose flags share a glyph is exactly that. One note per shared glyph, naming
    the families and the plan's symbol refs (``refs``).

    An **observation**, not a finding: no refusal, no severity, no exit code
    (the main agent ruled: the plan's notes channel, 168's rule). Returned as a
    list so the caller puts it through its own notes channel and the judgement
    itself is testable without a bridge.
    """
    refs = refs or {}
    by_glyph: dict[str, list[str]] = {}
    for net, glyph in glyphs.items():
        by_glyph.setdefault(glyph, []).append(net)
    notes: list[str] = []
    for glyph, nets in sorted(by_glyph.items()):
        if len(nets) < 2:
            continue
        detail = ", ".join(
            f"{net}→{refs.get(net) or '(无 ref)'}" for net in sorted(nets)
        )
        # 180 审计 LOW-c2/c3：只点名共享的族（不共享的不许列进来）；
        # place_power 回落的字形是 178b 实测的推定，措辞不许说「实际」。
        certainty = (
            "推定同形（place_power 恒落 Ground-GND，178b 实测，非本 run 回读）"
            if glyph.startswith("place_power") else "实际同形"
        )
        notes.append(
            "两族同形观察（180）：" + ", ".join(sorted(nets))
            + f" {certainty}，挂在同一个宿主字形（{glyph}；{detail}）—— "
            "它们在画布上读起来是一个地；不拦、不改严重度，仅登记"
        )
    return notes


#: The precision the page reports coordinates at. Measured on the P1 landing
#: (`.tmp_lock_p1/p1-final-geometry.json`): every one of its 576 wire coordinates
#: and all 100 component origins (47 parts, 52 flags, 1 sheet) is a multiple of
#: 0.01, while the
#: plan's own points carry full precision — `1031.6957661431065` comes back as
#: `1031.7`. Comparing the two for exact equality therefore calls a landing that
#: *did* land a miss (14 of them on that page), so "the same point" has to be
#: judged within the page's own rounding step. Half of it is the most that step
#: can move a coordinate; it is far below the drawing lattice, so it cannot turn
#: an off-path segment into an on-path one.
PAGE_POINT_PRECISION = 0.01


def _near_polyline(
    point: tuple[float, float],
    points: Sequence[tuple[float, float]],
    tolerance: float = PAGE_POINT_PRECISION / 2.0,
) -> bool:
    """`:func:`_on_polyline`` asked within `tolerance`.

    The same question — is `point` a vertex of the polyline or on one of its
    segments — but the page's coordinates are rounded readings (measured, see
    :data:`PAGE_POINT_PRECISION`), so a planned point and the page's reading of it
    are never exactly equal. At the page's own precision both readings are first
    quantized to that step and then handed to the exact :func:`_on_polyline`, so
    "on the line" means the page rounded them onto the same cells; comparing the
    real distance against half a step misses the readings whose binary difference
    lands just above it (567-E-3), and a wider tolerance would take the
    neighbouring cells. Any other `tolerance` keeps the real-distance reading:
    distance to the nearest point of each segment rather than an axis box plus a
    cross product, so a segment at an angle is judged by how far the point really
    is from it.
    """
    if not points:
        return False
    if tolerance == PAGE_POINT_PRECISION / 2.0:
        return _on_polyline(
            (round(point[0], 2), round(point[1], 2)),
            [(round(p[0], 2), round(p[1], 2)) for p in points],
        )
    segments = list(zip(points, points[1:])) if len(points) > 1 else [(points[0], points[0])]
    for start, end in segments:
        dx, dy = end[0] - start[0], end[1] - start[1]
        if dx == 0.0 and dy == 0.0:
            if _near(point, start, tolerance):
                return True
            continue
        t = ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / (dx * dx + dy * dy)
        t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
        if (
            (point[0] - (start[0] + t * dx)) ** 2
            + (point[1] - (start[1] + t * dy)) ** 2
            <= tolerance * tolerance
        ):
            return True
    return False


def _parallel_segments(
    first: tuple[tuple[float, float], tuple[float, float]],
    second: tuple[tuple[float, float], tuple[float, float]],
) -> bool:
    """Are two non-degenerate segments drawn along the same direction?

    A sine of 1e-3, not exact equality: the page reports coordinates at 0.01
    (:data:`PAGE_POINT_PRECISION`) while a planned line keeps full precision, so
    a merge of ten-odd units can differ in direction by a hair. A re-routed
    wire (the other shape a host merge shows) is off by tens of degrees.
    """
    ax = first[1][0] - first[0][0]
    ay = first[1][1] - first[0][1]
    bx = second[1][0] - second[0][0]
    by = second[1][1] - second[0][1]
    a_length = math.hypot(ax, ay)
    b_length = math.hypot(bx, by)
    if a_length == 0.0 or b_length == 0.0:
        return False
    return abs(ax * by - ay * bx) <= 1e-3 * a_length * b_length


def _page_segment_on_plan_line(
    start: tuple[float, float],
    stop: tuple[float, float],
    line: Sequence[tuple[float, float]],
    spot: tuple[float, float],
) -> bool:
    """Is a page segment through `spot` drawn along the planned line there?

    `spot` is a planned end of `line`, so one or two planned segments pass
    through it (one, at either end of a straight wire). The page segment has to
    be parallel to one of them — the page's copper continuing this wire, not
    another conductor of the same net crossing it.
    """
    segments = list(zip(line, line[1:])) or [(line[0], line[0])]
    for first, second in segments:
        if (
            _near_polyline(spot, (first, second))
            or _near(spot, first, 1e-6)
            or _near(spot, second, 1e-6)
        ) and _parallel_segments((start, stop), (first, second)):
            return True
    return False


def _page_segment_holds_end(
    net: str,
    named: bool,
    line: Sequence[tuple[float, float]],
    spot: tuple[float, float],
    page_segments: Sequence[tuple[str, tuple[float, float], tuple[float, float], float]],
) -> bool:
    """Is `spot` interior to a real page segment that lies on *this* wire's line?

    The strict form of "the end landed": one page segment, of non-zero length,
    whose **both** ends lie on the polyline the plan drew for this wire and which
    passes through `spot`. A segment reaching outside that polyline is another
    wire's copper (or an unplanned extension) and does not answer for this end; a
    page vertex somewhere else does not either. A named wire additionally requires
    the segment to carry its net — the condition the named branch has always had.

    567-E-2 (573): the host merges touching wires of one net into **one**
    primitive (pit 32), and a planned endpoint that was the joint between two
    collinear ones is then interior to a segment that reaches past this wire's
    own polyline — the strict form above refuses a landing that did land. A
    segment that carries *this* net and is drawn along this wire's own line is
    that merge, and answers for the end. Everything else keeps the strict
    reading: a foreign net, a segment with no net at all (nothing proves it is
    this wire's copper), a segment at an angle, and a vertex off the line are
    all still reported.
    """
    for seg_net, start, stop, length in page_segments:
        if length <= 0.0:
            continue
        if not _near_polyline(spot, (start, stop)):
            continue
        if named and seg_net != net:
            continue
        if _near_polyline(start, line) and _near_polyline(stop, line):
            return True
        if net and seg_net == net and _page_segment_on_plan_line(start, stop, line, spot):
            return True
    return False


def _unnamed_collinear_merge_holds_end(
    net: str,
    line: Sequence[tuple[float, float]],
    spot: tuple[float, float],
    page_segments: Sequence[tuple[str, tuple[float, float], tuple[float, float], float]],
) -> bool:
    """Is an unnamed wire's end held by merged collinear page copper?

    Since ruling A (530D) internal wires land unnamed, so the page holds their
    copper under ``Net == ""`` and the net-name witness of 534A/573 cannot fire.
    When the host merges two touching collinear plan wires into one longer
    segment (pit 32), their planned joint is interior to the merged segment. It
    answers for `spot` only if a real non-zero page segment carries no foreign
    net name, passes through `spot`, and is collinear (horizontal or vertical)
    with a leg of this wire's own polyline over a positive-length overlap that
    reaches `spot`. Crossings, point-only touches and foreign-named segments do
    not qualify.
    """
    for seg_net, start, stop, length in page_segments:
        if length <= 0.0:
            continue
        if seg_net and seg_net != net:
            continue
        if not _near_polyline(spot, (start, stop)):
            continue
        for first, second in list(zip(line, line[1:])):
            if not _near_polyline(spot, (first, second)):
                continue
            if math.dist(first, second) <= 1e-6:
                continue
            if abs(first[1] - second[1]) <= 1e-6:
                if (
                    abs(start[1] - first[1]) > 1e-6
                    or abs(stop[1] - first[1]) > 1e-6
                ):
                    continue
                leg_a, leg_b = first[0], second[0]
                seg_a, seg_b = start[0], stop[0]
                spot_axis = spot[0]
            elif abs(first[0] - second[0]) <= 1e-6:
                if (
                    abs(start[0] - first[0]) > 1e-6
                    or abs(stop[0] - first[0]) > 1e-6
                ):
                    continue
                leg_a, leg_b = first[1], second[1]
                seg_a, seg_b = start[1], stop[1]
                spot_axis = spot[1]
            else:
                continue
            ov_lo = max(min(leg_a, leg_b), min(seg_a, seg_b))
            ov_hi = min(max(leg_a, leg_b), max(seg_a, seg_b))
            if ov_hi - ov_lo > PAGE_POINT_PRECISION and (
                ov_lo - PAGE_POINT_PRECISION <= spot_axis <= ov_hi + PAGE_POINT_PRECISION
            ):
                return True
    return False


def _page_flag_lands(
    net: str,
    spot: tuple[float, float],
    page_flags: Sequence[tuple[str, float, float]],
) -> bool:
    """Does the page hold a flag of `net` at its own reading of `spot`?"""
    for flag_net, x, y in page_flags:
        if flag_net == net and _near(spot, (x, y), PAGE_POINT_PRECISION / 2.0):
            return True
    return False


def _collinear_union_length(polylines: list[list[tuple[float, float]]]) -> float:
    """Union length of orthogonal legs across planned polylines.

    The host merges touching and collinearly overlapping unnamed wires into one
    union of copper (pit 32).  Summing polyline legs double-counts the overlap;
    merging intervals per horizontal/vertical line matches the host's copper.
    """
    h_map: dict[float, list[tuple[float, float]]] = {}
    v_map: dict[float, list[tuple[float, float]]] = {}
    extra = 0.0
    for pts in polylines:
        for a, b in zip(pts, pts[1:]):
            ax, ay = float(a[0]), float(a[1])
            bx, by = float(b[0]), float(b[1])
            if abs(ax - bx) + abs(ay - by) <= 1e-9:
                continue
            if abs(ay - by) <= PAGE_POINT_PRECISION:
                h_map.setdefault(round((ay + by) / 2.0, 2), []).append(
                    (min(ax, bx), max(ax, bx))
                )
            elif abs(ax - bx) <= PAGE_POINT_PRECISION:
                v_map.setdefault(round((ax + bx) / 2.0, 2), []).append(
                    (min(ay, by), max(ay, by))
                )
            else:
                extra += abs(ax - bx) + abs(ay - by)
    total = 0.0
    for coord_map in (h_map, v_map):
        for intervals in coord_map.values():
            intervals.sort(key=lambda item: item[0])
            cur_lo, cur_hi = intervals[0]
            for lo, hi in intervals[1:]:
                if lo <= cur_hi + PAGE_POINT_PRECISION:
                    cur_hi = max(cur_hi, hi)
                else:
                    total += cur_hi - cur_lo
                    cur_lo, cur_hi = lo, hi
            total += cur_hi - cur_lo
    return total + extra


def _wire_problems(plan: ChangePlan, geometry: Any) -> list[str]:
    """Each planned wire's own endpoints, under the net it belongs to.

    A *lenient* reading on purpose, and the module says so: the host is free to
    split a polyline or to merge two collinear ones (measured: what comes back is
    a point list, not the segments that were sent — pit 26), and neither changes
    where the wire reaches. What must hold is that both ends of every planned wire
    are vertices of that net's own wiring on the page, and that the net's total
    length did not shrink. The netlist leg is the acceptance's main judgement;
    this one says "the drawn thing is on the canvas".

    A wire that lands with **no name** — since 530D every wire but a label's own
    (:func:`wire_carries_its_name`) — has no name on the page to be found under (069
    sec.9), so its wiring is recognised **by geometry** instead: the page's vertices
    that lie on the polyline the plan drew for that wire are the set its ends are
    measured against, and its length is compared against the plan's total — *which*
    net those wires belong to is the netlist leg's judgement, and the ends still have
    to be on the canvas. A wire whose unnamed geometry cannot be recognised that way
    is **reported**, not waved past (163b): this used to fall back to every vertex on
    the page, under which any other net's corner read as "the wire landed".
    """
    vertices: dict[str, set[tuple[float, float]]] = {}
    lengths: dict[str, float] = {}
    page_segments: list[
        tuple[str, tuple[float, float], tuple[float, float], float]
    ] = []
    for x, y, net in addcomponent.wire_vertices(geometry):
        vertices.setdefault(net, set()).add((round(x, 6), round(y, 6)))
    for entry in (geometry or {}).get("wires") or []:
        state = entry.get("state") or {}
        net = str(state.get("Net") or "")
        line = state.get("Line") or state.get("Points") or []
        if not isinstance(line, (list, tuple)) or len(line) < 4:
            continue
        if isinstance(line[0], (list, tuple)):
            pairs = [(float(pair[0]), float(pair[1])) for pair in line]
        else:
            pairs = [
                (float(line[index]), float(line[index + 1]))
                for index in range(0, len(line) - 1, 2)
            ]
        # Host Line lists with an even point count are disjoint endpoint pairs
        # (p0, p1), (p2, p3)... (146 / drawlint._wire_segments); odd counts are
        # a continuous polyline path.
        if len(pairs) % 2 == 1:
            segs = list(zip(pairs, pairs[1:]))
        else:
            segs = [(pairs[index], pairs[index + 1]) for index in range(0, len(pairs) - 1, 2)]
        total = 0.0
        for start, stop in segs:
            length = abs(stop[0] - start[0]) + abs(stop[1] - start[1])
            total += length
            page_segments.append((net, start, stop, length))
        lengths[net] = lengths.get(net, 0.0) + total
    # A planned end that is a flag's anchor has a second witness the page can be
    # asked for: the flag itself, under its own net (:func:`census_items`, 163b).
    # Read once here — a flag that is missing, renamed or moved is exactly what
    # the anchor condition below is for, and it must not be able to pass on the
    # wire's geometry alone.
    plan_flag_anchors: dict[tuple[float, float], str] = {}
    for flag in getattr(plan.change, "draw_flags", ()) or ():
        plan_flag_anchors[(round(float(flag.x), 6), round(float(flag.y), 6))] = flag.net
    page_flags: list[tuple[str, float, float]] = [
        (str(row.get("net") or ""), float(row["x"]), float(row["y"]))
        for row in census_items(geometry)
        if row.get("kind") == "netflag"
        and row.get("x") is not None
        and row.get("y") is not None
    ]
    problems: list[str] = []
    all_vertices = {spot for spots in vertices.values() for spot in spots}
    # 069 sec.9, tightened by 163b and made per-wire by 530D: an unnamed wire is
    # drawn with no name, so the page holds it under no name and matching by name
    # finds nothing. They used to fall back to **every vertex on the page**
    # (`all_vertices`), which is not an answer source: it says "some vertex of
    # *some* net is at this point" and calls that "the redrawn wire landed". The
    # set an unnamed wire's ends are measured against is its own geometry — the
    # page's vertices that lie on the polyline the plan drew — and a wire whose
    # geometry cannot be recognised at all is **reported** rather than answered
    # from the page's vertices in general.
    #
    # Deliberately still permissive about the *wire* a vertex came from (any page
    # wire passing through the plan's own geometry counts). The host merges wires
    # that touch into one primitive (pit 32), and 057 E2 depends on a merged
    # landing reaching the two later legs — the range leg names the existing wire
    # that changed — rather than being refused here with a blunter sentence;
    # `only permissive about touching, never about being elsewhere` is the line
    # this draws.
    unnamed_vertices: dict[str, set[tuple[float, float]]] = {}
    for wire in plan.change.draw_wires:
        if not wire.net or wire_carries_its_name(wire) or not wire.points:
            continue
        line = [(float(point[0]), float(point[1])) for point in wire.points]
        unnamed_vertices.setdefault(wire.net, set()).update(
            spot for spot in all_vertices if _on_polyline(spot, line)
        )
    planned_length: dict[str, float] = {}
    unnamed_length = 0.0
    unnamed_nets: set[str] = set()
    unnamed_wires: list[tuple[list[tuple[float, float]], float]] = []
    for wire in plan.change.draw_wires:
        named = wire_carries_its_name(wire)
        have = vertices.get(wire.net, set()) if wire.net else set()
        attributed = True
        if not named and wire.net:
            have = unnamed_vertices.get(wire.net) or set()
            attributed = bool(have)
        line = [(float(point[0]), float(point[1])) for point in wire.points]
        for end in (wire.points[0], wire.points[-1]):
            spot = (round(end[0], 6), round(end[1], 6))
            if spot in have:
                continue
            # 534A: the host merges two collinear wires of one net into a single
            # primitive (pit 32).  A planned endpoint that was the joint between
            # them is then **interior** to the merged page segment, not a vertex —
            # the wire still reaches it and is electrically one conductor.  Only
            # accept an interior point on a segment that already carries this
            # wire's net; a missing or foreign segment still fails below.
            if named and any(
                seg_net == wire.net and _on_polyline(spot, (start, stop))
                for seg_net, start, stop, _length in page_segments
            ):
                continue
            # The same shape, read at the page's own precision (530D/P1, and the
            # 14 points a correct landing was refused on): the page reports its
            # coordinates rounded (PAGE_POINT_PRECISION), so an end that *is* the
            # page's point is neither an exact vertex nor exactly on a segment —
            # 1031.695766 came back as 1031.7. Accept it only on the page's own
            # evidence: a real, non-zero segment that lies wholly on the polyline
            # this wire drew and passes through the end. A segment reaching
            # outside that polyline, a vertex somewhere else, or the same net name
            # alone is not this wire's landing and stays reported below.
            held = _page_segment_holds_end(
                wire.net, named, line, spot, page_segments
            )
            if not held and not named:
                held = _unnamed_collinear_merge_holds_end(
                    wire.net, line, spot, page_segments
                )
            if held:
                # A flag's anchor end additionally needs the flag itself on the
                # page, of the same net, at that point: the anchor point existing
                # as copper says the wire reached it, not that the flag landed.
                if plan_flag_anchors.get(spot) is None or _page_flag_lands(
                    wire.net, spot, page_flags
                ):
                    continue
            if attributed:
                problems.append(
                    f"net {wire.net}: no wire vertex at ({end[0]:g}, {end[1]:g}) on the "
                    "page, but the plan draws a wire reaching it"
                )
            else:
                problems.append(
                    f"net {wire.net}: no wire vertex on the page lies on the wiring the plan "
                    "drew for it — this is a wire the plan draws unnamed (069 sec.9, widened "
                    "by 530D), so it cannot be matched by name, and nothing confirms the end "
                    f"at ({end[0]:g}, {end[1]:g}) landed"
                )
        length = sum(
            abs(wire.points[index][0] - wire.points[index - 1][0])
            + abs(wire.points[index][1] - wire.points[index - 1][1])
            for index in range(1, len(wire.points))
        )
        if named:
            planned_length[wire.net] = planned_length.get(wire.net, 0.0) + length
        else:
            if wire.net:
                unnamed_nets.add(wire.net)
            unnamed_wires.append(
                (
                    [(float(point[0]), float(point[1])) for point in wire.points],
                    length,
                    wire.net,
                )
            )
    # The unnamed wires (069 sec.9) cannot be counted per net — the page holds them
    # under no name — so their lengths are compared as one bucket. They are still
    # counted: a segment that did not land is exactly as visible here.
    #
    # 038D2a: the host merges a named label carrier with an unnamed sibling on the
    # same net (pit 32). The merged primitive carries the net's name, so a
    # name-keyed length would either miss it or double-count the sibling. Add the
    # named coverage of a planned unnamed wire **only when no unnamed page
    # segment lies on that wire**; the pre-038D2a bucket already counts the latter.
    # This keeps 163b's deliberate permissiveness and still recognises the V4
    # merge without letting it mask a missing different segment.
    page_unnamed_length = lengths.get("", 0.0)
    for line, planned, wire_net in unnamed_wires:
        has_unnamed = any(
            not net and _on_polyline(start, line) and _on_polyline(end, line)
            for net, start, end, _segment in page_segments
        )
        if has_unnamed:
            continue
        inside = sum(
            segment
            for net, start, end, segment in page_segments
            if net and _on_polyline(start, line) and _on_polyline(end, line)
        )
        # 573 (567-E-2): the host merged this wire into a **longer** primitive of
        # the same net (pit 32), so the page segment no longer lies inside the
        # planned line — it contains it. Count the planned line when every planned
        # point is on that segment: the copper covers the wire even though the
        # wire does not cover the copper. The two readings are alternatives (a
        # segment cannot both contain and be contained without being the same
        # line), so the larger one is the coverage; a segment that covers only
        # part of the wire still fails below.
        covering = sum(
            segment
            for net, start, end, segment in page_segments
            if net and net == wire_net
            and all(_near_polyline(point, (start, end)) for point in line)
        )
        page_unnamed_length += min(max(inside, covering), planned)
    unnamed_length = _collinear_union_length([row[0] for row in unnamed_wires])
    if unnamed_length and page_unnamed_length + HALF_GRID < unnamed_length:
        problems.append(
            f"the plan draws {unnamed_length:g} units of unnamed wire (nets "
            + ", ".join(sorted(unnamed_nets))
            + f") and the page holds {page_unnamed_length:g} — a segment did not land"
        )
    for net, wanted in sorted(planned_length.items()):
        have = lengths.get(net, 0.0)
        if have + HALF_GRID < wanted:
            problems.append(
                f"net {net}: the plan draws {wanted:g} units of wire and the page holds "
                f"{have:g} — a segment did not land"
            )
    return problems


# ------------------------------------------ 057: the page that is already there
#
# Three questions a drawing landed on a *non-empty* page has to answer, and one a
# drawing taken *off* a page does:
#
# * what is already on the page, item by item (:func:`census_items`) — the
#   054 census counts designators, wires and flags, which is enough to notice a
#   page changed but not to say *what* changed, and 057 sec.2's acceptance is
#   "既有图元零改动 — 数量、坐标、值逐项";
# * where the new drawing may not go (:func:`census_keepouts`) — every existing
#   primitive becomes a keep-out the page compiler plans around;
# * did the landing leave everything it did not draw exactly as it was
#   (:func:`census_changes`);
# * which primitives on the page *are* this plan's, and only those
#   (:func:`discard_selection`, 057 sec.5).

#: The clear space kept around every existing primitive when it becomes a
#: keep-out: one lattice step. A module frame already carries its own padding
#: (`pagecompiler.FRAME_PADDING`), so this only has to make a zero-width wire a
#: box with area — the keep-out rule is "shares area", and a line has none.
CENSUS_CLEARANCE = DRAW_GRID

#: The half-size of the box an existing component gets when the page could not
#: measure it (`sch.geometry` reports a component's extent only when asked by id,
#: `bboxIds`). Ten lattice steps each way is the size of a small IC with its pin
#: stubs; the note that goes with it says the box is an assumption, not a reading.
CENSUS_FALLBACK_HALF = 10 * DRAW_GRID

#: The **electrical** primitive sections a `sch.geometry` dump is contracted to
#: carry — the four `bridge/protocol.py`'s `sch.geometry` promises and
#: `engines.draw.geometry_fingerprint` counts (the drawing primitives the dump
#: also carries are named separately in :data:`DRAWING_SECTIONS`; the census keeps
#: this electrical shape because that is `PlanDrawBaseline`'s public one). Named
#: once, here, because the census is the reader that has to see **every** one of
#: them: 143d found the census reading `components` and `wires` only, so a page
#: that gained a `netlabels` entry (or a `pins` one) had a byte-identical census
#: and a C5 guard that said "nobody touched this page" over a page somebody had
#: touched. Measured on this host (3.2.186, and every recorded dump — 142 of them,
#: `pins` and `netlabels` always empty): the two sections come back empty today, so
#: this is insurance against a host that fills them rather than a live refusal — but
#: a guard that covers three of four contracted sections is a guard whose "checked"
#: is a claim it cannot support, which is the whole defect 143d reports.
GEOMETRY_SECTIONS: tuple[str, ...] = ("components", "wires", "pins", "netlabels")

#: The **drawing** primitives a `sch.geometry` dump carries beside the electrical
#: census — text, bus, circle, rectangle, arc and polygon, keyed exactly as the
#: connector answers them. 566-A-2: `canvas_census` speaks for the electrical
#: four, so a page whose only content is a hand-written note (a text) or a frame
#: line was "provably empty" and got reused. These six are the host namespaces
#: that actually exist (`sch_PrimitiveText/Bus/Circle/Rectangle/Arc/Polygon`);
#: there is no `sch_PrimitiveLine`, and none is invented here. The noun is the
#: word a refusal prints, kept beside the key so a section cannot gain one without
#: the other.
DRAWING_SECTION_NOUNS: dict[str, str] = {
    "texts": "text(s)",
    "buses": "bus(es)",
    "circles": "circle(s)",
    "rectangles": "rectangle(s)",
    "arcs": "arc(s)",
    "polygons": "polygon(s)",
}

DRAWING_SECTIONS: tuple[str, ...] = tuple(DRAWING_SECTION_NOUNS)


def _state(entry: Any) -> dict[str, Any]:
    state = (entry or {}).get("state") if isinstance(entry, dict) else None
    return state if isinstance(state, dict) else {}


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _line_points(state: Mapping[str, Any]) -> list[tuple[float, float]]:
    """A wire's point list, in either shape the host has been seen to send."""
    line = state.get("Line") or state.get("Points") or state.get("points") or []
    if not isinstance(line, (list, tuple)) or not line:
        return []
    out: list[tuple[float, float]] = []
    if isinstance(line[0], (list, tuple)):
        for pair in line:
            if len(pair) >= 2 and _num(pair[0]) is not None and _num(pair[1]) is not None:
                out.append((float(pair[0]), float(pair[1])))
        return out
    coords = list(line)
    for index in range(0, len(coords) - 1, 2):
        x, y = _num(coords[index]), _num(coords[index + 1])
        if x is not None and y is not None:
            out.append((x, y))
    return out


def netlabel_items(geometry: Any) -> list[dict[str, Any]]:
    """Every net label the page reports, one row each (143d), with its identity.

    The section is one `sch.geometry` is contracted to carry (`netlabels`, and the
    one `addcomponent.net_label_names`, `patchpin` and `moveblock` already read),
    and the two shapes it arrives in are both handled: the flat one
    (``state.Net`` / ``state.Text`` / ``state.Name``) and the nested one
    (``state.Label.{Net,Text}``) that `addcomponent.net_label_names` carries a
    branch for. ``net`` is what the label *states*, ``text`` what it prints —
    they differ when a label shows one name and carries another, and a census
    that read only one of them would call that edit no change.

    Rows are keyed by the page's own primitive id, like every other census row.
    """
    rows: list[dict[str, Any]] = []
    if not isinstance(geometry, dict):
        return rows
    for entry in geometry.get("netlabels") or []:
        state = _state(entry)
        label = state.get("Label")
        label = label if isinstance(label, dict) else {}
        net = _text(state.get("Net")) or _text(state.get("Name")) or _text(label.get("Net"))
        text = _text(state.get("Text")) or _text(label.get("Text"))
        rows.append({
            "id": str((entry or {}).get("primitiveId") or state.get("PrimitiveId") or ""),
            "kind": "netlabel",
            "net": net,
            "text": text,
            "x": _num(state.get("X")),
            "y": _num(state.get("Y")),
            "rotation": _num(state.get("Rotation")),
        })
    return rows


def attribute_items(listing: Any) -> list[dict[str, Any]]:
    """Every attribute primitive a `sch.list_attributes` answer holds, one row (571-H-1).

    An attribute row (`ISCH_PrimitiveAttribute`: a part's Designator/Name text, a
    wire's own name) is a page primitive the **host** reports through
    `sch.list_attributes`, and `sch.geometry` does not carry that namespace at
    all. So the geometry census was blind to exactly the primitive
    `attributeMoves` writes: measured 571-H-1, the same page with one ATTR moved
    ``x 10 -> 40`` had a byte-identical digest and ``census_changes == 0``.

    The row keeps the fields the move can change — the parent primitive, the
    role (the host's ``key``), the text it prints and its pose — plus the
    visibility flag, which is a legitimate edit of its own (053U). ``id`` is the
    attribute's own page primitive id; rows are ordered by ``(id, role, parent)``
    so a re-read, or an answer whose rows arrived in another order, sorts the
    same.
    """
    rows: list[dict[str, Any]] = []
    raw = listing.get("attributes") if isinstance(listing, dict) else listing
    if not isinstance(raw, list):
        return rows
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        align = entry.get("alignMode")
        visible = entry.get("valueVisible")
        rows.append({
            "id": str(entry.get("primitiveId") or ""),
            "kind": "attribute",
            "parent": str(entry.get("parentPrimitiveId") or ""),
            "role": _text(entry.get("key")),
            "text": "" if entry.get("value") is None else str(entry.get("value")),
            "x": _num(entry.get("x")),
            "y": _num(entry.get("y")),
            "rotation": _num(entry.get("rotation")),
            "alignMode": (
                int(align) if isinstance(align, int) and not isinstance(align, bool) else None
            ),
            "valueVisible": visible if isinstance(visible, bool) else None,
        })
    return sorted(rows, key=lambda row: (row["id"], row["role"], row["parent"]))


def census_items(geometry: Any, attributes: Any = None) -> list[dict[str, Any]]:
    """Every primitive the page holds, one row each, with its identity fields.

    The rows are what "zero change" is judged on: a part's designator, value,
    LCSC number, origin and pose; a flag's net and origin; a wire's net and its
    point list; a net label's net, text, origin and angle; and — when the page's
    `sch.list_attributes` answer is handed in as ``attributes`` — one row per
    attribute primitive (:func:`attribute_items`, 571-H-1). Keyed by the page's
    own primitive id — the one identity the host keeps stable across reads. The
    sheet (the drawing frame) is the page, not an item on it, and is left out.

    Every section :data:`GEOMETRY_SECTIONS` names has a branch here. It did not
    until 143d: the ``netlabels`` section had none, so this function's own
    promise ("every primitive … one row each") was false for exactly the kind of
    edit 057 sec.2's "既有图元零改动" is meant to catch — a label somebody added,
    moved or renamed was a change with no row to be seen as one. The ``pins``
    section is deliberately not a row (a pin is drawn by the component that owns
    it and is counted with it, in `census_keepouts`' measured box); it is counted
    in the digest by :func:`canvas_census`, which is where "did anything on this
    page move" is answered.
    """
    rows: list[dict[str, Any]] = []
    if not isinstance(geometry, dict):
        return rows
    for entry in geometry.get("components") or []:
        state = _state(entry)
        kind = _text(state.get("ComponentType")) or "part"
        if kind == "sheet":
            continue
        other = state.get("OtherProperty")
        other = other if isinstance(other, dict) else {}
        rows.append({
            "id": str((entry or {}).get("primitiveId") or state.get("PrimitiveId") or ""),
            "kind": "netflag" if kind == "netflag" else "part",
            "designator": _text(state.get("Designator")) or _text(other.get("Designator")),
            "value": _text(other.get("Value")) if "Value" in other else _text(state.get("Value")),
            "lcsc": _text(state.get("SupplierId")),
            "net": _text(state.get("Net")),
            "x": _num(state.get("X")),
            "y": _num(state.get("Y")),
            "rotation": _num(state.get("Rotation")),
            "mirror": bool(state.get("Mirror")),
        })
    for entry in geometry.get("wires") or []:
        state = _state(entry)
        rows.append({
            "id": str((entry or {}).get("primitiveId") or state.get("PrimitiveId") or ""),
            "kind": "wire",
            "net": _text(state.get("Net")),
            "points": [list(point) for point in _line_points(state)],
        })
    rows.extend(netlabel_items(geometry))
    # 571-H-1: the attribute namespace is not in `sch.geometry`, so an
    # `attributeMoves` edit had no row to be seen as one. Given the page's
    # `sch.list_attributes` answer, its rows join the census with `kind`
    # `"attribute"` — see :func:`attribute_items`.
    rows.extend(attribute_items(attributes))
    return sorted(rows, key=lambda row: (row["kind"], row["id"]))


def census_keepouts(
    geometry: Any,
    *,
    clearance: float = CENSUS_CLEARANCE,
    fallback_half: float = CENSUS_FALLBACK_HALF,
) -> tuple[list[tuple[float, float, float, float]], list[str], list[str]]:
    """Every existing primitive as a keep-out: ``(boxes, labels, notes)`` (057 sec.2).

    ``labels[i]`` says which primitive ``boxes[i]`` came from, so a refusal that
    names ``keepouts[3]`` can be read back as "the existing R5". A component's or a
    label's box is its **measured** extent from the dump's ``bboxes`` map (the
    caller asks for it with ``bboxIds``); one the page did not measure gets a
    :data:`CENSUS_FALLBACK_HALF` box around its origin and a note saying so — an
    assumed box is a weaker keep-out, and the reader has to know which ones are.
    A wire is one box per segment. Every box is grown by ``clearance``.

    "Every existing primitive" is :func:`census_items`' own list, so a kind that
    function gains a row for becomes a keep-out in the same commit — 143d found a
    label could be drawn over because it was never a row.
    """
    boxes: list[tuple[float, float, float, float]] = []
    labels: list[str] = []
    notes: list[str] = []
    if not isinstance(geometry, dict):
        return boxes, labels, notes
    raw = geometry.get("bboxes")
    measured = raw if isinstance(raw, dict) else {}
    unmeasured: list[str] = []
    for row in census_items(geometry):
        if row["kind"] == "wire":
            points = [tuple(point) for point in row["points"]]
            for start, end in zip(points, points[1:]):
                boxes.append((
                    min(start[0], end[0]) - clearance, min(start[1], end[1]) - clearance,
                    max(start[0], end[0]) + clearance, max(start[1], end[1]) + clearance,
                ))
                labels.append(
                    f"existing wire {row['id']}" + (f" ({row['net']})" if row["net"] else "")
                )
            continue
        if row["kind"] == "netlabel":
            # 143d: a label is a name printed on the canvas and a keep-out like any
            # other primitive the page holds (057 sec.2: "每一个已存在图元都成为
            # keep-out"). Without this branch the page compiler could put a module
            # frame straight on top of somebody's label either.
            name = f"{row['net'] or 'netlabel'} label"
        else:
            name = row["designator"] or (
                f"{row['net']} flag" if row["kind"] == "netflag" and row["net"] else row["kind"]
            )
        box = measured.get(row["id"])
        values = (
            [_num(box.get(key)) for key in ("minX", "minY", "maxX", "maxY")]
            if isinstance(box, dict) else [None]
        )
        if None not in values:
            x0, y0, x1, y1 = (float(value) for value in values)  # type: ignore[arg-type]
            box_value = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        elif row["x"] is not None and row["y"] is not None:
            box_value = (
                row["x"] - fallback_half, row["y"] - fallback_half,
                row["x"] + fallback_half, row["y"] + fallback_half,
            )
            unmeasured.append(name)
        else:
            unmeasured.append(f"{name} (no position either — not a keep-out)")
            continue
        boxes.append((
            box_value[0] - clearance, box_value[1] - clearance,
            box_value[2] + clearance, box_value[3] + clearance,
        ))
        labels.append(f"existing {name} {row['id']}")
    if unmeasured:
        notes.append(
            f"{len(unmeasured)} existing primitive(s) had no measured extent, so each "
            f"is kept out with an assumed ±{fallback_half:g} box around its origin: "
            + ", ".join(sorted(unmeasured))
        )
    return boxes, labels, notes


def _stable_net(row: Mapping[str, Any]) -> str:
    """A wire's net as an identity: an editor-generated name is not one.

    Measured 2026-09-25 (036, pit 25): the host renumbers an auto net
    (``NET3`` → ``NET4``, ``$1N5`` …) when wiring changes *elsewhere*, so a wire
    nobody touched can come back with another auto name. A *named* net carries
    intent and stays in the comparison — the same rule the findings signature
    applies (`cli._finding_signature`).
    """
    from ..core.netdomains import is_auto_net

    net = row.get("net") or ""
    return "(auto)" if row.get("kind") == "wire" and is_auto_net(net) else net


def _identity(row: Mapping[str, Any]) -> tuple:
    if row["kind"] == "wire":
        return ("wire", _stable_net(row), tuple(tuple(point) for point in row["points"]))
    if row["kind"] == "attribute":
        # 571-H-1: what an attribute *is* = the primitive it belongs to, the role
        # (the host's `key`), the text it prints, where and how it prints it, and
        # whether that text is visible (053U's hide is an edit like a move).
        return (
            "attribute", row["parent"], row["role"], row["text"], row["x"], row["y"],
            row["rotation"], row["alignMode"], row["valueVisible"],
        )
    if row["kind"] == "netlabel":
        # 143d: what a label *is* = the net it states, the text it prints and where
        # it prints it. The two name fields are compared separately because a label
        # that shows one name and carries another is a change worth a line, and the
        # auto-net exemption is a *wire* rule (a label's name is a declaration, not
        # an editor-generated net id).
        return ("netlabel", row["net"], row["text"], row["x"], row["y"], row["rotation"])
    return (
        row["kind"], row["designator"], row["value"], row["lcsc"], row["net"],
        row["x"], row["y"], row["rotation"], row["mirror"],
    )


def census_changes(
    before: Sequence[Mapping[str, Any]],
    after: Sequence[Mapping[str, Any]],
    *,
    ignore_ids: Iterable[str] = (),
) -> list[str]:
    """What happened to the primitives that were on the page before (057 sec.2).

    Every row of ``before`` — except ``ignore_ids``, the ones the run itself was
    meant to touch (a discard's own targets) — must still be on the page, with
    the same identity fields (designator, value, LCSC number, net, origin, pose;
    a wire's net and point list; a label's net, text and pose — 143d). A row that
    is gone or that changed is one line. New rows are not judged here: what a run
    *adds* is the range check's business, and this function is the one that says
    "and nothing else moved".

    "Every row" is only as wide as :func:`census_items`; the two are one pair, and
    143d's hole was a kind of primitive that reached one of them and not the other.
    """
    skip = set(ignore_ids)
    now = {row["id"]: row for row in after if row.get("id")}
    problems: list[str] = []
    for row in before:
        ident = row.get("id") or ""
        if not ident or ident in skip:
            continue
        name = row.get("designator") or (
            f"{row.get('net')} {row['kind']}" if row.get("net") else row["kind"]
        )
        if row.get("kind") == "attribute":
            # 571-H-1: a line a reader can act on names the owner and the role —
            # "existing Name attribute on c-R1 (a1) changed: y 120.0 → 170.0".
            name = (
                f"{row.get('role') or 'unnamed'} attribute on "
                f"{row.get('parent') or '(no parent)'}"
            )
        found = now.get(ident)
        if found is None:
            problems.append(f"existing {name} ({ident}) is no longer on the page")
            continue
        if _identity(found) != _identity(row):
            fields = [
                key for key in ("designator", "value", "lcsc", "net", "text", "x", "y",
                                "rotation", "mirror", "points", "parent", "role",
                                "alignMode", "valueVisible")
                if (
                    _stable_net(row) != _stable_net(found) if key == "net"
                    else row.get(key) != found.get(key)
                )
            ]
            problems.append(
                f"existing {name} ({ident}) changed: "
                + ", ".join(f"{key} {row.get(key)!r} → {found.get(key)!r}" for key in fields)
            )
    return problems


def _one_straight_line(points: Sequence[tuple[float, float]]) -> bool:
    """Is this polyline one straight, non-degenerate segment (possibly more points)?"""
    if len(points) < 2:
        return False
    start, stop = points[0], points[-1]
    if _near(start, stop, 1e-6):
        return False
    return all(_on_polyline(point, (start, stop)) for point in points)


def _page_points(row: Mapping[str, Any]) -> list[tuple[float, float]]:
    return [(float(point[0]), float(point[1])) for point in row.get("points") or ()]


def host_merges(
    plan: ChangePlan,
    before: Sequence[Mapping[str, Any]],
    after: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Existing wires the host merged a planned wire of the same net into (573).

    567-E-2 shape 2: a plan wire lands onto copper that was already on the page,
    touching it and collinear with it. The host makes **one** primitive of the
    two (pit 32), so the existing wire's id comes back with a longer point list —
    `census_changes` reads that as "an existing primitive was changed" and the
    range gate refuses a landing that landed. This is the one exemption, and it
    has to be provable item by item, not "anything collinear changed":

    * the row is a **wire**, still on the page under the same id;
    * its net is the same before and after, is not an auto name, and is a net
      **the plan draws** — a wire whose name changed (`''` → `VIN`) is the host
      naming its primitive, which is a change to somebody's primitive;
    * the merged point list is **one straight line**, and the existing wire is
      completely contained in it (every point of it on the merged segment);
    * a planned wire of that net is likewise on the merged segment, reaches
      **beyond** the existing wire, and touches it — the extension the plan
      asked for is what the primitive grew by;
    * the merged primitive is exactly that: every point it reports lies on the
      hull of the existing wire plus that planned wire. Copper the plan did not
      draw is not covered by this exemption.

    The returned records are the evidence, one per merged wire, and their ``id``
    is what :func:`census_changes` is asked to ignore — the caller also prints
    them (`range.outOfScope.hostMerges`), because an exemption nobody can see is
    indistinguishable from a gate that stopped looking.
    """
    now = {row["id"]: row for row in after if row.get("id")}
    planned = [
        (wire.net, [(float(point[0]), float(point[1])) for point in wire.points])
        for wire in plan.change.draw_wires
        if wire.net and wire.points
    ]
    merges: list[dict[str, Any]] = []
    for row in before:
        ident = row.get("id") or ""
        if not ident or row.get("kind") != "wire":
            continue
        found = now.get(ident)
        if found is None or found.get("kind") != "wire":
            continue
        net = _stable_net(row)
        if not net or net != _stable_net(found):
            continue
        existing = _page_points(row)
        merged = _page_points(found)
        if not existing or existing == merged:
            continue
        if not _one_straight_line(merged):
            continue
        if not all(_on_polyline(point, merged) for point in existing):
            continue
        wire = next(
            (
                line for line_net, line in planned
                if line_net == net
                and all(_near_polyline(point, merged) for point in line)
                and any(not _near_polyline(point, existing) for point in line)
                and any(_near_polyline(point, existing) for point in line)
            ),
            None,
        )
        if wire is None:
            continue
        # The merged primitive may only be these two wires: the plan's line is
        # the far end, the existing wire the near one, and nothing else.
        corners = existing + wire
        dx = wire[-1][0] - wire[0][0]
        dy = wire[-1][1] - wire[0][1]
        first = min(corners, key=lambda point: point[0] * dx + point[1] * dy)
        second = max(corners, key=lambda point: point[0] * dx + point[1] * dy)
        if not all(_near_polyline(point, (first, second)) for point in merged):
            continue
        merges.append({
            "id": ident,
            "net": net,
            "before": [list(point) for point in existing],
            "after": [list(point) for point in merged],
            "planned": [list(point) for point in wire],
            "criterion": (
                "same net, merged points are one straight line, the existing wire is "
                "completely contained, and this planned wire lies on the merged "
                "segment, touches the existing wire and reaches beyond it"
            ),
        })
    return merges


@dataclass
class DiscardSelection:
    """Which primitives on the page are this plan's, and whether that is certain.

    ``parts``/``flags``/``wires`` are ``(primitive id, what)`` pairs the discard
    may delete. ``mismatches`` are the reasons the whole batch is refused — one
    is enough (057 sec.5: "任何一件身份不符 → 整批拒删"). ``absent`` are the
    plan's items the page does not hold at all, which is not a mismatch: a second
    discard finds everything absent (its idempotence).
    """

    parts: list[tuple[str, str]] = field(default_factory=list)
    flags: list[tuple[str, str]] = field(default_factory=list)
    wires: list[tuple[str, str]] = field(default_factory=list)
    mismatches: list[str] = field(default_factory=list)
    absent: list[str] = field(default_factory=list)
    matched: list[str] = field(default_factory=list)

    @property
    def ids(self) -> list[str]:
        """Every id to delete, lines before parts (057 sec.5's order)."""
        return [ident for ident, _what in self.wires + self.flags + self.parts]

    @property
    def empty(self) -> bool:
        return not (self.parts or self.flags or self.wires)


def _on_polyline(point: tuple[float, float], points: Sequence[tuple[float, float]]) -> bool:
    """Is `point` a vertex of the polyline or on one of its segments?"""
    if len(points) == 1:
        return _near(point, points[0], 1e-6)
    for start, end in zip(points, points[1:]):
        if (
            min(start[0], end[0]) - 1e-6 <= point[0] <= max(start[0], end[0]) + 1e-6
            and min(start[1], end[1]) - 1e-6 <= point[1] <= max(start[1], end[1]) + 1e-6
            and abs(
                (end[0] - start[0]) * (point[1] - start[1])
                - (end[1] - start[1]) * (point[0] - start[0])
            ) <= 1e-6
        ):
            return True
    return False


def discard_selection(plan: ChangePlan, geometry: Any) -> DiscardSelection:
    """The plan's own primitives on the page, identity checked (057 sec.5).

    Three identity legs for a part, and all three must hold before it may be
    deleted: the **designator** (exactly one component answers to it), the
    **position** (its origin within half a lattice step of the plan's), and the
    **value** — the `Value` the plan wrote (055 G2), or, for a plan that claims no
    value write, the LCSC number the part was placed from. A part whose
    designator the plan left empty (a page document discarded without its plan)
    is found **by position** instead, and then its designator prefix stands in
    for the designator leg.

    A flag is the plan's when exactly one net flag, of the plan's net, sits on the
    plan's point. A wire is the plan's when it carries the plan's net and **every**
    point it reports lies on the plan's own wiring of that net; a wire that
    touches the plan's wiring and reaches beyond it has been merged by the host
    with somebody else's (pit 32: touching wires become one primitive), and
    deleting it would delete their wire too — a mismatch, never a partial delete.
    """
    selection = DiscardSelection()
    rows = census_items(geometry)
    part_rows = [row for row in rows if row["kind"] == "part"]
    flag_rows = [row for row in rows if row["kind"] == "netflag"]
    wire_rows = [row for row in rows if row["kind"] == "wire"]

    for part in plan.change.draw_parts:
        spot = (part.x, part.y)
        if part.designator:
            named = [
                row for row in part_rows
                if row["designator"].upper() == part.designator.upper()
            ]
            label = part.designator
        else:
            named = [
                row for row in part_rows
                if row["x"] is not None and row["y"] is not None
                and _near((row["x"], row["y"]), spot, HALF_GRID)
                and row["designator"].upper().startswith(part.prefix.upper())
            ]
            label = f"{part.spec_id} (found by position ({spot[0]:g}, {spot[1]:g}))"
        if not named:
            selection.absent.append(f"part {label}")
            continue
        if len(named) > 1:
            selection.mismatches.append(
                f"part {label}: {len(named)} components answer to it "
                f"({', '.join(row['id'] for row in named)}) — which one is the plan's "
                "cannot be stated"
            )
            continue
        row = named[0]
        legs: list[str] = []
        if (
            row["x"] is None or row["y"] is None
            or not _near((row["x"], row["y"]), spot, HALF_GRID)
        ):
            legs.append(
                f"it is at ({row['x']}, {row['y']}), the plan put it at "
                f"({spot[0]:g}, {spot[1]:g})"
            )
        if part.value_key and part.value:
            if row["value"] != part.value:
                legs.append(f"its Value is {row['value']!r}, the plan wrote {part.value!r}")
        elif part.lcsc and row["lcsc"]:
            if row["lcsc"] != part.lcsc:
                legs.append(f"it was placed from {row['lcsc']}, the plan places {part.lcsc}")
        else:
            legs.append(
                "the plan claims no value write and the page reports no LCSC number, "
                "so the part's third identity leg cannot be read"
            )
        if legs:
            selection.mismatches.append(
                f"part {label} ({row['designator'] or 'no designator'}, {row['id']}): "
                + "; ".join(legs)
            )
            continue
        selection.parts.append((row["id"], row["designator"]))
        selection.matched.append(f"part {row['designator']} ({row['id']})")

    for flag in plan.change.draw_flags:
        spot = (flag.x, flag.y)
        here = [
            row for row in flag_rows
            if row["x"] is not None and row["y"] is not None
            and _near((row["x"], row["y"]), spot, HALF_GRID)
        ]
        label = f"{flag.kind} flag {flag.net} at ({spot[0]:g}, {spot[1]:g})"
        if not here:
            selection.absent.append(label)
            continue
        mine = [row for row in here if row["net"] == flag.net]
        if len(here) > 1 or not mine:
            selection.mismatches.append(
                f"{label}: the page has "
                + ", ".join(f"a {row['net'] or '(no net)'} flag {row['id']}" for row in here)
                + " there"
            )
            continue
        selection.flags.append((mine[0]["id"], flag.net))
        selection.matched.append(f"flag {flag.net} ({mine[0]['id']})")

    #: One entry per planned **wire**, not per net: since 530D a net may have both
    #: a named wire (the label) and unnamed ones (its conductors), so the identity
    #: a page wire is recognised by has to be the wire's own (岳's ruling A —
    #: `wire_carries_its_name`).
    planned: list[tuple[str, bool, list[tuple[float, float]]]] = [
        (
            wire.net,
            wire_carries_its_name(wire),
            [(float(point[0]), float(point[1])) for point in wire.points],
        )
        for wire in plan.change.draw_wires
    ]
    #: Every name the plan states anywhere — a label's wire, a flag.  An unnamed
    #: plan wire may answer to **any other** name (the host's own ``NET1…`` is what
    #: an unnamed conductor gets), but not to one of these: that name belongs to
    #: another of the plan's wires and claiming it here would delete that wire too.
    stated_names = {
        wire.net for wire in plan.change.draw_wires if wire_carries_its_name(wire)
    } | {item.net for item in plan.change.draw_flags if item.net}
    def belongs_to(row: dict[str, Any], wire: tuple) -> bool:
        """May this page row be the plan's ``wire``, before any geometry is read?

        069 sec.9, made per-wire by 530D: a wire the plan draws **named** is
        recognised by that name; a wire the plan draws *unnamed* has no name on the
        page (or carries the host's own auto name) and is recognised by geometry —
        but not against a name the plan states elsewhere, because that name belongs
        to another of the plan's wires and claiming the row here would delete it too.
        """
        net, named, _line = wire
        if row["net"] == net:
            # An unnamed planned wire may still be reported by the host under
            # the plan's own net name (measured on P5's seven GND wires). The
            # name only admits the row to the per-point containment check below;
            # it never lets a merged wire reach beyond the plan through it.
            return True
        if named:
            return False
        return not (row["net"] and row["net"] in stated_names)

    matched_by_net: dict[str, list[dict[str, Any]]] = {}
    for row in wire_rows:
        points = [(float(point[0]), float(point[1])) for point in row["points"]]
        if not points:
            continue
        touching: list[tuple] = []
        covering: list[tuple] = []
        for wire in planned:
            if not belongs_to(row, wire):
                continue
            on = [any(_on_polyline(point, line) for line in [wire[2]]) for point in points]
            if all(on):
                covering.append(wire)
            elif any(on):
                touching.append(wire)
        if not covering:
            if touching:
                net = touching[0][0]
                line = touching[0][2]
                stray = [
                    point for point in points
                    if not any(_on_polyline(point, other[2]) for other in touching)
                ]
                selection.mismatches.append(
                    f"wire {row['id']} ({net}) reaches the plan's wiring and also "
                    + ", ".join(f"({x:g}, {y:g})" for x, y in stray[:3])
                    + ", which the plan never drew — the host merged it with another "
                    "wire (pit 32), and deleting it would delete that wire too"
                )
            continue
        net = covering[0][0]
        matched_by_net.setdefault(net, []).append(row)
        selection.wires.append((row["id"], net))
        selection.matched.append(f"wire {net} ({row['id']})")
    for net, _named, line in planned:
        reached = [
            end for end in (line[0], line[-1])
            if any(
                _near(end, (float(point[0]), float(point[1])), 1e-6)
                for row in matched_by_net.get(net, []) for point in row["points"]
            )
        ]
        if len(reached) < 2:
            selection.absent.append(
                f"wire {net} ({line[0][0]:g}, {line[0][1]:g}) → "
                f"({line[-1][0]:g}, {line[-1][1]:g})"
            )
    return selection
