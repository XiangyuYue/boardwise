"""ChangePlan: the contract between a review finding and a local edit (016).

The M3 loop is *read -> find -> explain -> preview a local change -> the user
authorises it -> change only the parts involved -> read back -> review again*.
This module owns the middle of it: the plan a human authorises, its JSON form,
and the read-only helpers the three `boardwise edit` commands share.

Two decisions worth stating here, because everything else follows from them:

* **A model never writes an API call directly.** The plan is data — a
  designator, a before and an after — validated on load. An executable plan is
  therefore inspectable, diffable and refusable *before* anything touches the
  editor, which is what makes the four protections (016 sec.4) checkable.
* **The plan carries a designator, not a primitiveId.** Measured: the offline
  parser's ``Component.uid`` is the symbol uuid / part id
  (``parsers/schematic.py``), and a designator -> live primitiveId resolution
  only exists inside the connector (``actions.ts``, the review.mark geometry
  path). So the id is resolved **at apply time** from ``sch.geometry`` on the
  guarded page, and the plan admits it does not know it. This is the one
  deliberate deviation from the schema as first written, and it is a fact about
  the data rather than a preference.

Nothing here talks to the bridge: the module is offline and pure so the plan
format can be tested — and refused — without a daemon, an editor or a socket.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from .model import is_ground_net
from .symbolprofile import POSE_ROTATIONS

#: The three bookkeeping routes a plan can have been made by — the same closed
#: vocabulary 590 writes into a `LayoutPlan` (hole568 D-2), spelled here rather
#: than imported: `core/layoutplan.py` is the drawing line's module, and a shared
#: module importing it would be a new cross-owner edge (`test_owner_rules`).
#: `tests/test_591_work_order.py` pins the two lists equal, so neither can drift
#: without a red test.
PLAN_ROUTES: tuple[str, ...] = (
    "automatic",
    "reference-replay",
    "agent-adjusted",
)

__all__ = [
    "ADD_COMPONENT_KIND",
    "COMPONENT_VALUE_KIND",
    "CONNECTION_KINDS",
    "CONNECTION_LABEL",
    "CONNECTION_POWER_FLAG",
    "CONNECTION_WIRE",
    "DRAW_FLAG_GROUND",
    "DRAW_FLAG_KINDS",
    "DRAW_FLAG_POWER",
    "DRAW_GRID",
    "DRAW_MODULE_KIND",
    "DRAW_VALUE_KEY",
    "INSERT_SUBCIRCUIT_KIND",
    "INSERT_TEMPLATES",
    "MOVE_BLOCK_KIND",
    "MOVE_GRID",
    "PLAN_ROUTES",
    "PLAN_VERSION",
    "SUPPORTED_KINDS",
    "TEMPLATE_DIVIDER",
    "TEMPLATE_RC_LOWPASS",
    "ChangePlan",
    "ChangePlanError",
    "PageComponent",
    "PageLookup",
    "ATTACHMENT_KINDS",
    "ATTACHMENT_OP_ACTIONS",
    "ATTACHMENT_OP_KINDS",
    "PATCH_PIN_KIND",
    "PlanAttachment",
    "PlanAttachmentOp",
    "PlanAttributeMove",
    "PlanChange",
    "PlanConnection",
    "PlanDrawBaseline",
    "PlanDrawFlag",
    "PlanDrawPart",
    "PlanDrawPin",
    "PlanDrawWire",
    "PlanIsland",
    "PlanMove",
    "PlanPart",
    "PlanSource",
    "PlanTarget",
    "PlanWireOp",
    "add_component_plan",
    "component_value_plan",
    "insert_subcircuit_plan",
    "move_block_plan",
    "patch_pin_plan",
    "resolve_on_page",
    "sha256_of",
]

#: The plan schema version this build reads. A plan from a future build is
#: refused rather than half-understood: the fields are the contract.
PLAN_VERSION = 1

#: The change kinds this build executes. `add-component` joined in 029-a: it
#: creates a part (place + connect + designator) where `component-value` only
#: rewrote an attribute, which is why the plan grew a part/connection payload and
#: why apply grew a second flow (see `core/addcomponent.py`).
COMPONENT_VALUE_KIND = "component-value"
ADD_COMPONENT_KIND = "add-component"
#: 035: one pin's connection repaired — disconnect what should not be there,
#: connect what should be, or both (the shelf's NC / must_connect obligations).
PATCH_PIN_KIND = "patch-pin"
#: 036: a whole sub-circuit inserted — two parts, their wiring, and (for
#: `rc-lowpass`) the wire that has to come off first. The first kind with **no
#: driving rule**: the plan states its own postconditions and they are what the
#: idempotence probe and the read-back read (there is no rule to re-run).
INSERT_SUBCIRCUIT_KIND = "insert-subcircuit"
#: 037: a block moved locally — the last M3 slice, and the second kind with no
#: driving rule. The caller names the group and the delta; the plan records every
#: part's pose before it moves, the wires it will redraw, and its own
#: postconditions (the poses *and* the netlist identity).
MOVE_BLOCK_KIND = "move-block"
#: 054: a whole **compiled drawing** lands on a page — the first kind whose
#: payload is not "one change to what is there" but "this is what the page should
#: become": every part with its pose and its symbol, every wire, every rail flag.
#: Like `insert-subcircuit` and `move-block` it has no driving rule; unlike them
#: its input is a `LayoutPlan` (053 stage B) rather than a finding, a template or
#: a delta. What apply re-checks is therefore the plan's own postconditions plus
#: the guards a compiled drawing needs and a local edit does not: both spec
#: digests, the layout's geometry digest, the profile geometry table, the page's
#: identity and the page's primitive baseline (`engines/drawapply.py`).
DRAW_MODULE_KIND = "draw-module"
SUPPORTED_KINDS: tuple[str, ...] = (
    COMPONENT_VALUE_KIND,
    ADD_COMPONENT_KIND,
    PATCH_PIN_KIND,
    INSERT_SUBCIRCUIT_KIND,
    MOVE_BLOCK_KIND,
    DRAW_MODULE_KIND,
)

#: The attribute key a compiled drawing writes its design **values** into (055
#: G2). The value in a CircuitSpec is the design intent, so landing the drawing
#: means landing it: without this write the placed part carries the library
#: device's own name and an empty `Value` (measured 054 C3), and every rule that
#: reads a value has to fall back to the MPN. `Value` is the key the editor's own
#: attribute channel uses (`sch.set_component_attribute` writes `otherProperty`,
#: the only attribute namespace this host has — 016's edit path writes the same
#: key), and a plan that states no key writes nothing (a pre-055 `draw-module`
#: plan stays executable instead of silently gaining a write).
DRAW_VALUE_KEY = "Value"

#: The routing/landing grid a local move has to stay on (029's
#: `engines/layout.GRID`, echoed here because `core` may not import `engines`).
#: A delta off this grid leaves the moved pins off-grid, and the wire redrawn to
#: them can never join the old routing cleanly.
MOVE_GRID = 5.0

#: 036: the sub-circuit templates this build can insert. The vocabulary lives
#: beside the other kinds' vocabularies rather than in `engines/subcircuit.py`
#: because the *plan's validation* has to refuse a template this build cannot
#: execute, and `core` may not import `engines` (tests/test_layer_rules.py).
TEMPLATE_RC_LOWPASS = "rc-lowpass"
TEMPLATE_DIVIDER = "divider"
INSERT_TEMPLATES: tuple[str, ...] = (TEMPLATE_RC_LOWPASS, TEMPLATE_DIVIDER)

#: Where the *other* kinds belong, quoted in the refusal so the reader is not
#: left guessing whether the plan is broken or merely early. Empty since 037:
#: every M3 kind is executable now, and the refusal text says so without a hint
#: (an empty table must not print "one of the M3 follow-ups").
_LATER_KINDS = {}

#: What a `patch-pin` disconnect may take off a pin (035 §2). Two, and both have
#: to be *proven on the canvas*: a wire whose endpoint lands exactly on the pin,
#: or a net label sitting exactly on it. Anything else — a wire passing through
#: the pin mid-segment, a net flag, a second attachment — is a refusal, because a
#: repair that deletes the wrong thing is worse than no repair.
ATTACHMENT_WIRE = "wire"
ATTACHMENT_NETLABEL = "netlabel"
ATTACHMENT_KINDS: tuple[str, ...] = (ATTACHMENT_WIRE, ATTACHMENT_NETLABEL)

#: How an added part is connected to the net it decouples. Three, and each one
#: is a claim about what will be on the page:
#:
#: * `wire` draws a short segment from the part's own pin to an existing segment
#:   of that net;
#: * `label` puts the page's own name for that net on a stub (only where the page
#:   already names it that way — a name is a convention, not a connection);
#: * `power-flag` places a real ground/power symbol on the pin (029-d). It is the
#:   only mechanism that can *create* a rail connection where the page has none,
#:   and it is a library component, so the editor's own netlist carries it.
#:
#: There is no "whichever works" option: an all-pin label would *look* connected
#: while saying nothing about where the current goes (xianyuyijinban M2 red line), and a
#: dangling wire named after the net is the same lie in copper (029-d forbids it
#: by name).
CONNECTION_WIRE = "wire"
CONNECTION_LABEL = "label"
CONNECTION_POWER_FLAG = "power-flag"
CONNECTION_KINDS: tuple[str, ...] = (CONNECTION_WIRE, CONNECTION_LABEL, CONNECTION_POWER_FLAG)

#: The flag kinds `sch.place_power` takes (054): the connector's own vocabulary,
#: not a new one. A flag is a real library component and the only mechanism that
#: can *create* a rail connection where the page has none (029-d).
DRAW_FLAG_GROUND = "Ground"
DRAW_FLAG_POWER = "Power"
DRAW_FLAG_KINDS: tuple[str, ...] = (DRAW_FLAG_GROUND, DRAW_FLAG_POWER)

_SHA256_RE = re.compile(r"\A[0-9a-f]{64}\Z")


class ChangePlanError(Exception):
    """The plan is not a plan this build can execute.

    Every message names the field and the reason: this exception is what the
    CLI turns into exit code 5, and "invalid plan" alone would send the reader
    back to the schema with nothing to compare against.
    """


def sha256_of(path: str | Path) -> str:
    """Hex digest of a file's bytes, read in chunks.

    The plan's ``inputSha256`` is the *whole file*, not the parsed model: the
    protection it buys is "the snapshot this plan was built against is still
    the file on disk", and a byte-exact question has a byte-exact answer.
    """
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass
class PlanSource:
    """What the plan was built from, so a stale plan can be refused.

    ``input_sha256`` binds the snapshot an edit plan was measured against; for an
    **offline layout** plan it binds the ``LayoutPlan`` file's own bytes instead
    (there is no live export), and the five fields below say so. They are written
    only when the plan states them, so every plan that existed before this field
    keeps its exact bytes through ``load`` -> ``dump``:

    * ``mode`` — ``"offline-layout"``; the honest name of what was read.
    * ``evidence_schema`` — the input's real kind, ``"boardwise-layout-plan"``.
      Never the V4 evidence schema: an offline plan did not read a page.
    * ``layout_sha256`` — the layout file's sha256, the same fact
      ``input_sha256`` carries, spelled so a reader cannot mistake it for a host
      snapshot digest.
    * ``coverage_complete`` — ``False``: an offline plan never saw the host page,
      so identity, occupancy and the live netlist are unproven by construction.
    * ``id_kind`` — ``"layout-index"``: every ``primitiveId`` in the plan is a
      **layout list index** this build invented, not a host canvas id. A writer
      that ever sent one to the editor would be sending a coordinate of nothing.
    """

    input_sha256: str = ""
    project_uuid: str = ""
    page_uuid: str = ""
    host_version: str = ""
    connector_version: str = ""
    #: Offline-source disclosure; empty/absent on every host-measured plan.
    mode: str = ""
    evidence_schema: str = ""
    layout_sha256: str = ""
    coverage_complete: bool | None = None
    id_kind: str = ""


@dataclass
class PlanTarget:
    """The component the plan touches — for both kinds, with two readings.

    `component-value`: the one component whose attribute changes.
    `add-component`: the component the plan will *create* (`designator` is the
    assigned one) plus the anchor it hangs off — the missing decoupling
    capacitor and the IC whose supply pin needs it. The placement and connection
    fields are empty for `component-value`, so a value plan serialises exactly
    the shape it always did.

    ``primitive_id`` is empty offline by construction (see the module
    docstring) and is filled in by the apply report, never by the plan: for
    `add-component` the primitive does not exist yet, which is the 016 §二.3
    lesson in its purest form.
    """

    designator: str = ""
    primitive_id: str = ""
    expected_value: str = ""
    #: `patch-pin` only: **which pin** of `designator` the plan repairs. A pin
    #: is named by its component plus this number, which is the pair the findings
    #: and the netlist both speak (035 §二).
    pin: str = ""
    #: `add-component` only: the anchor this part is added for (the IC whose
    #: supply pin the finding named).
    anchor: str = ""
    #: `add-component` only: the designator the apply will *set* when it places
    #: the part. Equal to `designator` today; kept separate so a future slice can
    #: let the editor renumber without the meaning of `designator` drifting.
    assigned_designator: str = ""
    #: `add-component` only: the landing spot, in canvas units (the same grid
    #: `sch.place_component` and `sch.geometry` speak).
    x: float | None = None
    y: float | None = None
    #: `add-component` only: one of CONNECTION_KINDS. A summary of the first
    #: declared connection (the plan's oldest shape, kept so a reader of the
    #: target block alone still learns the mode); since 029-c the
    #: **per-connection** ``change.connections[*].kind`` is what apply executes,
    #: and the two differ whenever a plan mixes a wire with a flag.
    connection: str = ""
    #: Why that connection, in one line (the segment it reaches, the label it
    #: copies, or the flag it places). Written into the plan because "it
    #: connected somehow" is not a reviewable claim.
    connection_detail: str = ""
    #: `insert-subcircuit` only: the **net** a `divider` hangs off, when the
    #: anchor is not a component pin at all (036's second template starts from a
    #: net's own wire, not from a part). Exactly one of (designator, pin) /
    #: anchor_net is set, and the validation enforces it.
    anchor_net: str = ""
    #: `draw-module` only (054): what is being drawn, as the presentation spec
    #: named it — the module id plus the grammar it was bound to. There is no
    #: component to name here: a compiled drawing is many parts at once, and the
    #: human authorising it is authorising a *module*.
    module: str = ""


@dataclass
class PlanPart:
    """The part to place, as the shelf or the operator stated it (029 §二.2).

    `insert-subcircuit` places **two** of these at once, so the fields the
    single-part kinds could keep in the target block — which part, and where it
    lands — live here for that kind: ``designator`` (allocated from the page's
    own pool), ``role`` (which slot of the template this is) and the landing
    coordinates. The 029 shape is untouched: those keys are written only for the
    insert kind, and a 029 plan still serialises exactly what it always did.
    """

    lcsc: str = ""
    value: str = ""
    footprint: str = ""
    designator: str = ""
    role: str = ""
    x: float | None = None
    y: float | None = None
    #: `insert-subcircuit` only: the rotation the template asks for, in degrees.
    #: `divider`'s second resistor is turned 180° so the two pins that form the
    #: tap face each other; apply places the part with exactly this rotation.
    rotation: int = 0


@dataclass
class PlanConnection:
    """One pin of the new part, the net it must reach, **and how** (029-c §①).

    ``kind`` is not optional for an `add-component` plan: 029-b measured what a
    plan without it does — the ground end was left to "whatever the landing spot
    happened to touch", the netlist readback said `2→GND MISSING`, and the run
    failed after placing a part. Every declared connection now carries its own
    decision, its own evidence line and (for a wire) the point it reaches, so
    apply executes exactly what the human authorised — one connection at a time.
    """

    pin: str = ""
    net: str = ""
    kind: str = ""      # wire | label | power-flag; required by the validation
    detail: str = ""
    #: Where a `wire` connection ends (a vertex of that net's own wiring). A
    #: `power-flag` reaches a coordinate too — the *pin's own* — but that one is
    #: not known until the part is placed, so apply reads it there rather than
    #: pretending the plan could have known it.
    to: tuple[float, float] | None = None
    #: `insert-subcircuit` only: which of the plan's parts this pin belongs to.
    #: 029 had exactly one part, so `pin` alone was unambiguous; a two-part
    #: insert is not, and "1" meaning R1.1 or C1.1 depending on position is the
    #: kind of ambiguity that plans exist to remove.
    designator: str = ""
    #: `insert-subcircuit` only: the wire ends on **another plan part's pin**,
    #: named ``<designator>.<pin>``. Both ends of such a wire belong to parts this
    #: plan places, so neither coordinate exists until apply reads them back.
    to_pin: str = ""


@dataclass
class PlanMove:
    """One part of a `move-block`, as a pose before and a point after (037 §1).

    ``from_`` is the pose the plan was built on — x, y **and rotation** — because
    that is the stale judgement at apply time: a part somebody nudged by hand is
    no longer the part this plan measured, and moving it by the planned delta
    would land it somewhere nobody authorised. ``to`` is where it goes; the
    rotation does not change (a local move translates, it does not re-orient).
    """

    designator: str = ""
    primitive_id: str = ""
    from_at: tuple[float, float] | None = None
    from_rotation: float = 0.0
    to_at: tuple[float, float] | None = None
    #: 700V: the row's version. ``1`` (the default, and the only version a
    #: 037 document states) translates without re-orienting; ``2`` is written
    #: explicitly and adds ``to.rotation`` — a **LayoutPlan/file** angle, the
    #: same convention ``core.geometry.transform_point`` and the compiler use,
    #: never a host API angle. A v2 row is always a single unmirrored part
    #: (the contract this build can honour), so ``len(moves) == 1``.
    move_version: int = 1
    #: 700V: the file angle the part ends at (0/90/180/270, modulo 360). Empty
    #: means "no re-orientation claimed" — that is a v1 row, and a v1 row that
    #: states it is refused rather than silently upgraded.
    to_rotation: float | None = None


@dataclass
class PlanWireOp:
    """One wire a `move-block` takes off and draws again (037 §1, heavy path).

    Why redraw at all is measured, not assumed: on 3.2.186 ``sch.modify_primitive``
    moves the part and leaves the wire where it was (probe, `outputs/037_probe.txt`),
    so the connection would break. ``points_before`` is what the wire is today and
    ``points_after`` what it becomes — same shape shifted by the delta for a wire
    inside the group, an orthogonal route from the moved pin to the **original far
    point** for a wire that leaves the group. ``net`` is carried so the redrawn
    wire joins the same net it did (and an unnamed wire stays unnamed).
    """

    primitive_id: str = ""
    kind: str = "redraw"
    net: str = ""
    points_before: list[tuple[float, float]] = field(default_factory=list)
    points_after: list[tuple[float, float]] = field(default_factory=list)


#: 700R: what a `move-block` may say about the attachments that sit on the wires
#: it takes off. A closed vocabulary on purpose — a `netlabel`/`netflag` is the
#: two things the 037 move measured as attachments (`moveblock.plan_wires` refuses
#: a boundary wire that carries either), and the two actions are "leave it where
#: it is" and "carry it with the group". A third kind or action would be a new
#: execution claim this build cannot honour, so it is refused rather than carried
#: as an unread hint (the closed-schema rule at the top of this file).
ATTACHMENT_OP_KINDS: tuple[str, ...] = ("netlabel", "netflag")
ATTACHMENT_OP_ACTIONS: tuple[str, ...] = ("keep", "move-with-group", "move-to")

#: 700AB: the grid a `move-to` target has to land on. A label whose anchor
#: sits off the 5-unit grid cannot be connected to the redrawn wire, so the
#: row is refused rather than written one unit away from the conductor.
_ATTACHMENT_GRID: float = 5.0


@dataclass
class PlanAttachmentOp:
    """One attachment's fate in a `move-block` (700R), stated before any write.

    `PlanAttachment` (035) is a different thing: what a `patch-pin` disconnect
    **removes**. This row is what a group move **keeps or carries**, and it is
    separate because reusing that class would put "delete this" and "move this"
    in one field.

    Every field is an identity or a decision the plan must not leave implicit:

    * ``primitive_id`` — the netlabel/netflag's canvas id (one row per id);
    * ``wire_id`` — the ``wireOps`` primitive the attachment sits on, so apply
      can tell whether the wire it is about to redraw still carries it;
    * ``kind`` / ``net`` — what it is and which net name it displays. The net is
      part of the identity: a label with the wrong name is a different label;
    * ``action`` — ``keep`` (from and to coincident) or ``move-with-group`` (the
      displacement equals ``target.dx/dy``, and nothing re-orients);
    * ``from_at`` / ``from_rotation`` — the pose the plan measured, which is the
      stale judgement apply re-reads;
    * ``to_at`` — where it must be afterwards (the only thing a postcondition can
      compare against).

    ``move_version`` defaults to 1 for a row built in code; the JSON row must
    state ``moveVersion: 1`` explicitly, because a document is read by a build
    that may not be this one.
    """

    primitive_id: str = ""
    wire_id: str = ""
    kind: str = ""
    net: str = ""
    action: str = "keep"
    from_at: tuple[float, float] | None = None
    from_rotation: float = 0.0
    to_at: tuple[float, float] | None = None
    move_version: int = 1


@dataclass
class PlanIsland:
    """One moved pin and the pins it shared a net with (037's netlist identity).

    Stored as **pins**, never as net names: an auto-named net is renumbered by the
    editor whenever the wiring changes (measured 035/036), and equality of two
    meaningless names is not evidence. "Which pins are together" is the fact the
    move has to preserve, so that is what the plan records and what the probe
    re-reads.
    """

    pin: str = ""
    mates: list[str] = field(default_factory=list)


@dataclass
class PlanAttachment:
    """The thing a `patch-pin` disconnect takes off a pin (035 §2).

    ``primitive_id`` is the canvas id that will be deleted, and ``at`` is the
    coordinate that *proves* the attachment lands on the pin — recorded in the
    plan because "there was something attached" is not reviewable, and because
    apply re-checks it before deleting anything.
    """

    kind: str = ""          # wire | netlabel — see ATTACHMENT_KINDS
    primitive_id: str = ""
    detail: str = ""
    at: tuple[float, float] | None = None


@dataclass
class PlanDrawPin:
    """One pin of a planned part, as an **offset from the part's origin** (054).

    A relative offset rather than a page point, because that is the thing that is
    the same for the plan and for the editor after placement: the plan's absolute
    expectation is ``(part.x + dx, part.y + dy)``, and the comparison the
    acceptance asks for ("引脚回读=plan 期望，容差半格") is the part's own pin
    geometry seen through its pose. ``dx``/``dy`` are already posed by the
    compiler's own transform (`core.geometry.transform_point`, CCW rotation then
    mirror — 189A2 measured the order), so apply needs no second ruler.
    """

    number: str = ""
    dx: float = 0.0
    dy: float = 0.0


@dataclass
class PlanDrawPart:
    """One part of a compiled drawing: what it is, where it goes, how it is posed.

    Every field is load-bearing at apply time:

    * ``designator`` is what the plan **allocates** (the page's own pool decides
      it, 036b), and it is what the postconditions name;
    * ``symbol_ref``/``symbol_hash`` are the library symbol and its
      :meth:`~boardwise.core.symbolprofile.SymbolProfile.geometry_hash` — the
      plan refuses to be executed against a library whose symbol changed shape
      (the pin tips would land somewhere else, silently);
    * ``pins`` is the expected pin geometry, which is what the placement
      read-back is compared against;
    * ``spec_id`` is the CircuitSpec's own id, kept so a report can say which
      designed part this is when the designator differs from it;
    * ``value`` is the design value, and since 055 G2 ``value_key`` says the plan
      **writes** it: apply puts ``value`` into that attribute key of the placed
      part through the editor's own attribute channel and reads it back. Empty
      ``value_key`` means the plan claims no write (a pre-055 plan), and then the
      value is only what the read-back compares against — which is exactly what
      it was before this field existed.
    """

    spec_id: str = ""
    designator: str = ""
    prefix: str = ""
    lcsc: str = ""
    #: The library device **pair** `sch.place_component` also accepts
    #: (``deviceUuid`` + ``libraryUuid``), for a part whose identity is already
    #: verified in the library and which has no Supplier Part to be found by.
    #: Both empty is the old document: a plan written before this field existed
    #: carries neither key, and the serializer still omits both when they are
    #: empty, so an old plan's bytes do not change. A plan may state the pair
    #: *instead of* ``lcsc`` (that is the ladder this field exists for), and when
    #: it states both, the pair wins at apply — which is the connector's own
    #: order (`actions.ts` tests ``deviceUuid`` before ``lcsc``). Never one of
    #: the two on its own: a device uuid without its library names nothing.
    device_uuid: str = ""
    library_uuid: str = ""
    #: The manufacturer part number, when the CircuitSpec states one.  It is
    #: carried into the plan because a host library's LCSC index can miss a
    #: device its own search still finds by MPN (measured 2026-11-01 on V4
    #: 4.1.93: C2286 / KT-0603R); the apply fallback searches this string only
    #: after the exact Supplier Part search answered nothing.
    mpn: str = ""
    value: str = ""
    #: The attribute key ``value`` is written into (``"Value"``, see
    #: :data:`DRAW_VALUE_KEY`), or ``""`` when the plan claims no value write.
    value_key: str = ""
    #: Is this part's **value row** printed? ``False`` (532) means the plan states
    #: it is suppressed, and apply writes the host's own ``valueVisible`` on the
    #: placed part's value row — the only thing that stops the row being painted
    #: (measured, `evidence/532/report.md` §1: 531 left four values out of the
    #: plan's text list and the host printed all four).  ``True`` is written
    #: nowhere: a plan whose values are printed keeps the document it had.
    value_visible: bool = True
    footprint: str = ""
    symbol_ref: str = ""
    symbol_hash: str = ""
    x: float = 0.0
    y: float = 0.0
    rotation: float = 0.0
    mirror: bool = False
    pins: list[PlanDrawPin] = field(default_factory=list)


@dataclass
class PlanDrawWire:
    """One wire the drawing needs: its net, its polyline, and where it starts.

    ``from_pin`` is ``<specId>.<pin>`` when the wire leaves a pin this same plan
    places — recorded because such a wire's *first* point is a coordinate the
    editor only confirms after placement, so the read-back has to know which end
    is the plan's claim and which is the editor's own answer.
    """

    net: str = ""
    points: list[tuple[float, float]] = field(default_factory=list)
    from_pin: str = ""
    purpose: str = ""


@dataclass
class PlanAttributeMove:
    """One attribute's **text position**, addressed by what the plan places (053R).

    The owner is never an editor id: a plan is written before the page exists, so
    ``owner`` names either a part **this plan places** (``spec_id``) or a wire of
    ``draw_wires`` (``wire_index``), and apply resolves that to the id the host
    actually returned. ``role`` says which attribute of the owner moves, in the
    caller's vocabulary rather than the host's:

    * part ``reference`` — the ``Designator`` text (whose *value* is read back
      from the page, because the host may rename a kept name mid-run);
    * part ``value`` — the ``Name`` text, and only when the parent carries
      **exactly one** visible, positioned one (a second candidate is refused, not
      picked);
    * wire ``net`` — the ``Name`` attribute whose value is the wire's net;
    * flag ``net`` — a non-ground power flag's ``Name`` attribute, owned by
      `draw_flags[flag_index]` (version 1 horizontal pose only: x/y/rotation/alignMode).

    ``to`` is the same closed surface as `sch.move_attribute`: x / y / rotation /
    alignMode, at least one, ``None`` for "not requested" so the serializer can
    omit what the plan does not claim.

    053U adds a second, **explicit** version rather than widening the first:
    ``move_version`` defaults to 1, which is what a move built in code carries
    (``1`` keeps exactly the fields above); a plan row must state
    ``moveVersion`` explicitly and the reader does not fill it in. Only version
    2 may carry ``ValueVisible`` on a wire's ``net`` attribute, which is how a
    reversible Type-C pin keeps its own NET while the duplicate text is not
    shown. Version 2
    rows stay wire/``net``: part visibility is a different contract (532) and is
    refused here, and hiding never clears a wire's net, deletes an ATTR or draws
    a cross-pin wire.
    """

    owner_kind: str = "part"
    spec_id: str = ""
    wire_index: int = 0
    role: str = ""
    x: float | None = None
    y: float | None = None
    rotation: float | None = None
    align_mode: int | None = None
    #: The row's contract version. 1 is 053R's (pose only); 2 adds ``value_visible``.
    move_version: int = 1
    #: ``to.valueVisible`` for a version-2 wire/net row; ``None`` = not requested.
    value_visible: bool | None = None
    #: Index into `draw_flags` when `owner_kind="flag"` (ignored for part/wire,
    #: defaulted so existing part/wire construction and JSON stay byte-identical).
    flag_index: int = 0

    def to_fields(self) -> dict[str, float | int | bool]:
        """Only the fields this row actually requests."""
        fields: dict[str, float | int | bool] = {}
        for name, value in (
            ("x", self.x), ("y", self.y), ("rotation", self.rotation),
            ("alignMode", self.align_mode),
        ):
            if value is not None:
                fields[name] = value
        if self.value_visible is not None:
            fields["valueVisible"] = self.value_visible
        return fields


@dataclass
class PlanDrawFlag:
    """One rail flag placed on a pin (a real library component, 029-d).

    ``kind`` is the connector's own vocabulary (``Ground``/``Power``), decided by
    `engines.addcomponent.power_flag_kind` from the net's *name* — the same
    judgement the 029 family makes, not a second regex. ``symbol_ref``/``symbol_hash``
    are what the layout plan drew, checked the same way a part's symbol is.
    """

    net: str = ""
    kind: str = ""
    symbol_ref: str = ""
    symbol_hash: str = ""
    x: float = 0.0
    y: float = 0.0
    rotation: float = 0.0
    on_pin: str = ""


@dataclass
class PlanDrawBaseline:
    """The page's own primitive census, as the plan was built against it (054).

    The guard a *drawing* needs and a local edit does not: a compiled module lands
    on a page, and "somebody moved/added something by hand since the plan was
    made" has to be detectable **before** the first write (054's C5). Designators,
    wire count, flag count, label count and the count of not-yet-numbered parts are
    the census; ``digest`` is the same census hashed, so a report can quote one
    string. Since 574 / 567-E-1 the hash covers **every primitive** the page holds
    — each one's id, pose, value, net and point list, across the four electrical
    sections and the six drawing sections — not the counters alone; a digest
    written by the counts-only algorithm before that is *recognised* by
    `engines.drawapply.guard_problems` and refused as "cannot prove the page
    unchanged, regenerate", never accepted. An empty ``digest`` means the plan was
    built **offline** and records no baseline — a fact, not a missing guard,
    exactly as `core.layoutplan.LayoutTarget.snapshot_sha256` is.

    The electrical primitive kinds have counters here; the drawing primitives
    are covered by ``digest`` instead of adding public counter fields. A kind
    the census does not count or fingerprint is a change it cannot see (143d:
    labels and `?`-suffixed parts were both invisible, and both are things a hand
    edit adds).
    """

    page_uuid: str = ""
    components: list[str] = field(default_factory=list)
    wire_count: int = 0
    netflag_count: int = 0
    #: Net labels the page holds. The census had no label leg until 143d, and the
    #: hole that made it a defect was not abstract: a hand edit that only *adds a
    #: net label* left every number in this census and the whole digest unchanged,
    #: so 054 C5's guard reported "the page is the one the plan was built against"
    #: over a page somebody had changed. Measured 2026-10-10 (143d): `sch.geometry`
    #: really carries the section (`netlabels`, the one `addcomponent.net_label_names`
    #: and `patchpin` read), so the blindness was this census's alone.
    netlabel_count: int = 0
    #: Parts the page holds whose designator is still `?`-suffixed — the editor's
    #: own notation for "not numbered yet". They are deliberately **not** in
    #: ``components`` (`addcomponent.component_origins` skips them, 036b's
    #: occupancy reading), so without this count a part placed by hand on the page
    #: was invisible to the digest in exactly the same way a label was.
    unnumbered_count: int = 0
    #: The ``pins`` section, counted for the same reason as the label count: this
    #: versioned baseline's electrical contract names four sections and a census
    #: that reads three cannot answer "nothing on this page moved". The six
    #: drawing sections do not change this public shape; since 574 their primitives
    #: are in ``digest`` (and the empty-page proof requires them readable).
    #: Measured empty on this host (3.2.186) and in every recorded dump, so it is
    #: insurance, not a live refusal.
    pin_count: int = 0
    digest: str = ""
    #: Were the *findings* baseline read with the census? An offline plan cannot
    #: know the project's findings, and apply must report "unknown" rather than
    #: pretend zero is a baseline (036's rule, made explicit here).
    findings_read: bool = False


@dataclass
class PlanChange:
    """The change itself, in whichever shape its kind uses.

    `component-value` reads ``before``/``after``; `add-component` reads
    ``part``, ``connections`` and ``recipe_source``. Both are kept on one class
    because the *contract* is one class — a plan is one authorised change — and
    a second class would fork every reader (validation, serialisation, the
    refusal text, apply's dispatch) to save two empty fields.
    """

    kind: str = COMPONENT_VALUE_KIND
    before: str = ""
    after: str = ""
    part: PlanPart | None = None
    connections: list[PlanConnection] = field(default_factory=list)
    #: `insert-subcircuit` only: which template this is (036's vocabulary lives
    #: beside the other kind constants), and the parts it places — plural, which
    #: is why this kind carries its own ``parts`` rather than 029's single
    #: ``part``. A plan is readable as *what will be on the board afterwards*:
    #: template, parts with values and numbers and landing spots, connections,
    #: and whatever has to come off first.
    template: str = ""
    parts: list[PlanPart] = field(default_factory=list)
    #: `insert-subcircuit` only: the findings the project reported when the plan
    #: was built, as rule/subject/message signatures. apply re-runs every rule on
    #: a fresh export afterwards and refuses to save when the set **grew** — an
    #: insert may resolve findings or leave them, never create one (there is no
    #: rule for this kind, so "did it break something?" has to be answered by the
    #: rules that do exist).
    baseline_findings: list[str] = field(default_factory=list)
    #: `move-block` only: every part's pose before and after, in plan order, and
    #: the wires the run takes off and draws again. Together they are the whole
    #: change: "which parts move where, which wires follow".
    moves: list[PlanMove] = field(default_factory=list)
    wire_ops: list[PlanWireOp] = field(default_factory=list)
    #: 700R: `move-block` only — every netlabel/netflag that sits on a wire the
    #: run takes off, and whether it stays put or travels with the group. Empty
    #: is the ordinary 037 plan: no attachmentOp is written, no wire is asked to
    #: carry anything, and the document is byte-identical to the one this build
    #: wrote before the field existed. Non-empty is **readable but not
    #: executable** here: `edit apply` refuses it before opening the bridge
    #: (`cli._cmd_edit_apply`), because ignoring the rows would be worse than the
    #: named 037 refusal they exist to supersede.
    attachment_ops: list[PlanAttachmentOp] = field(default_factory=list)
    #: `move-block` only: for every pin of every moved part, the pins it shared a
    #: net with when the plan was built. This is the netlist-identity claim — a
    #: move must not change any connection (037 §一, the acceptance's main
    #: judgement) — and it is checkable before the writes too, which is how the
    #: probe answers `already_applied`.
    islands: list[PlanIsland] = field(default_factory=list)
    #: `patch-pin` only: the net the pin is on today ("" = it reaches none) and
    #: the net it must end up on ("" = the repair is to **disconnect** it). The
    #: two together are the plan's whole claim, and `before != after` is
    #: enforced — a plan that changes nothing is not a change.
    before_net: str = ""
    after_net: str = ""
    #: `patch-pin` only: what the disconnect leg removes. Required whenever
    #: `before_net` is non-empty: leaving a net means taking off the thing that
    #: attaches the pin to it, and adding a *new* connection while the old one is
    #: still there would short the two nets together.
    attachment: PlanAttachment | None = None
    #: Where the part came from: ``facts:<lcsc>`` when the shelf supplied it,
    #: ``operator:<lcsc>`` when ``--lcsc`` did. Recorded rather than implied,
    #: because the acceptance question "was this a verified recipe?" is
    #: unanswerable from the part fields alone.
    recipe_source: str = ""
    # ---- `draw-module` (054) ------------------------------------------------
    #: Which candidate of the compiled result this is, and the digests it was
    #: built from: the LayoutPlan's own geometry digest (which pins the picture,
    #: 052 sec.4) plus both spec digests. Held here rather than in `PlanSource`
    #: because `PlanSource` has one shape for every kind and its keys are pinned
    #: by 016's round-trip test; a draw plan's source question is "are these two
    #: specs and this drawing still the ones I compiled", which is three digests
    #: and not one file.
    candidate: int = 0
    layout_sha256: str = ""
    circuit_sha256: str = ""
    presentation_sha256: str = ""
    #: The library symbols' geometry, as ``[symbolRef, geometryHash]`` pairs,
    #: sorted. This is the table apply re-computes from the profiles document it
    #: is handed: a symbol whose geometry changed between plan and apply would put
    #: every pin tip somewhere else, and the hash is how that is caught **before**
    #: a single write (054 §四.1's "双 spec 哈希 / 图元基线" guard, one level down).
    profile_hashes: list[tuple[str, str]] = field(default_factory=list)
    draw_parts: list[PlanDrawPart] = field(default_factory=list)
    draw_wires: list[PlanDrawWire] = field(default_factory=list)
    draw_flags: list[PlanDrawFlag] = field(default_factory=list)
    draw_baseline: PlanDrawBaseline = field(default_factory=PlanDrawBaseline)
    #: What the landing gives up and says so (054 §三 step 6): a net label the
    #: plan drew but this host cannot place (`sch.place_netlabel` is measured
    #: unusable, 029) becomes a wire-carried net name, and the line here is the
    #: declaration. Never silent: "同一语义换个说法" is a downgrade, and a plan
    #: that performed one without saying so would be a plan whose drawing is not
    #: what was authorised.
    draw_downgrades: list[str] = field(default_factory=list)
    #: 053R: attribute **text** positions the plan asks for, addressed by spec id
    #: / wire index and resolved by apply to the ids the host returned. Empty
    #: means the plan claims none — and then `attributeMoves` is absent from the
    #: JSON, no attribute call is made, and the document is byte-identical to the
    #: one this build wrote before the field existed.
    attribute_moves: list[PlanAttributeMove] = field(default_factory=list)
    #: Free-form lines about the drawing that are not postconditions: which
    #: junctions the editor will draw itself, which texts it annotates, what the
    #: compiler's own notes said.
    draw_notes: list[str] = field(default_factory=list)
    #: 121c: the plan landed every part under its **spec id** rather than a
    #: freshly allocated number. Recorded because apply's designator guard has two
    #: different questions to ask: an allocated plan must still agree with what the
    #: pool would allocate now, while a kept-name plan must only still be *free* of
    #: the pool (the pool would never "allocate" C10, so the allocation check would
    #: reject every kept name for the wrong reason).
    draw_keep_names: bool = False


# ------------------------------------------------------- closed schema (583)
#
# Every key below is one `to_jsonable` writes and one of the per-kind readers
# consumes. The schema is closed for the same reason its two sibling plan
# modules' `_check_keys` are: an executable plan whose key this build does not
# read is an instruction nobody executes, and accepting it on load made `dump`
# drop it on the next write (569-E-01). The lists are per kind because the
# kinds' documents genuinely differ — a single wide set would let a
# `component-value` plan carry `attributeMoves` and look executable.

_SOURCE_KEYS: tuple[str, ...] = (
    "inputSha256",
    "projectUuid",
    "pageUuid",
    "hostVersion",
    "connectorVersion",
    # Offline-layout disclosure (optional; written only by a plan that states
    # it — a host-measured plan carries none of these keys and dumps byte for
    # byte as it always did). `mode`, `evidenceSchema` and `idKind` are read as
    # independent refusal anchors by the apply side: deleting one must not make
    # a layout-index plan look executable.
    "mode",
    "evidenceSchema",
    "layoutSha256",
    "coverageComplete",
    "idKind",
)

#: The one offline source vocabulary this build writes and reads.
OFFLINE_SOURCE_MODE = "offline-layout"
OFFLINE_EVIDENCE_SCHEMA = "boardwise-layout-plan"
OFFLINE_ID_KIND = "layout-index"

_TOP_KEYS: tuple[str, ...] = (
    "planVersion",
    # 591: optional, and written only by a plan that has one — see `_route_from`.
    "route",
    "source",
    "target",
    "change",
    "preconditions",
    "expectedPostcondition",
)

_TARGET_BASE_KEYS: tuple[str, ...] = ("primitiveId", "designator", "expectedValue")

_TARGET_KEYS: dict[str, tuple[str, ...]] = {
    COMPONENT_VALUE_KIND: _TARGET_BASE_KEYS,
    PATCH_PIN_KIND: _TARGET_BASE_KEYS + ("pin",),
    ADD_COMPONENT_KIND: _TARGET_BASE_KEYS + (
        "anchor", "assignedDesignator", "x", "y", "connection", "connectionDetail",
    ),
    INSERT_SUBCIRCUIT_KIND: _TARGET_BASE_KEYS + ("anchor", "anchorNet", "pin", "x", "y"),
    MOVE_BLOCK_KIND: _TARGET_BASE_KEYS + ("designators", "dx", "dy"),
    DRAW_MODULE_KIND: _TARGET_BASE_KEYS + ("module", "pageUuid"),
}

_CHANGE_KEYS: dict[str, tuple[str, ...]] = {
    COMPONENT_VALUE_KIND: ("kind", "before", "after"),
    PATCH_PIN_KIND: ("kind", "beforeNet", "afterNet", "connections", "attachment"),
    ADD_COMPONENT_KIND: ("kind", "part", "connections", "recipeSource"),
    INSERT_SUBCIRCUIT_KIND: (
        "kind", "template", "parts", "connections", "beforeNet", "attachment",
        "baselineFindings",
    ),
    MOVE_BLOCK_KIND: (
        "kind", "moves", "wireOps", "attachmentOps", "islands",
        "baselineFindings",
    ),
    DRAW_MODULE_KIND: (
        "kind", "candidate", "layoutSha256", "circuitSha256", "presentationSha256",
        "profiles", "parts", "wires", "flags", "islands", "attributeMoves",
        "baseline", "downgrades", "notes", "baselineFindings", "keepNames",
    ),
}

#: `change.connections[*]` — `insert-subcircuit` rows also name the part they
#: belong to and may end at another planned part's pin.
_CONNECTION_KEYS: dict[str, tuple[str, ...]] = {
    PATCH_PIN_KIND: ("pin", "net", "kind", "detail", "to"),
    ADD_COMPONENT_KIND: ("pin", "net", "kind", "detail", "to"),
    INSERT_SUBCIRCUIT_KIND: (
        "designator", "pin", "net", "kind", "detail", "to", "toPin",
    ),
}

_ATTACHMENT_KEYS: tuple[str, ...] = ("kind", "primitiveId", "detail", "at")
_ADD_PART_KEYS: tuple[str, ...] = ("lcsc", "value", "footprint")
_INSERT_PART_KEYS: tuple[str, ...] = (
    "designator", "role", "lcsc", "value", "footprint", "x", "y", "rotation",
)
_MOVE_KEYS: tuple[str, ...] = ("designator", "primitiveId", "from", "to", "moveVersion")
_MOVE_FROM_KEYS: tuple[str, ...] = ("x", "y", "rotation")
_MOVE_TO_KEYS: tuple[str, ...] = ("x", "y")
#: 700V: the only re-orientations this build can honour, as file angles. A
#: rotation of a part is a quarter-turn statement here: anything else is a pose
#: the pin/text projection was not measured against.
_MOVE_ANGLES: tuple[float, ...] = (0.0, 90.0, 180.0, 270.0)


def _move_angle(value: Any, where: str) -> float:
    """One file angle: a finite real that is a whole 90° step (700V).

    The value is returned **normalised** into ``[0, 360)`` so 360 and -90 mean
    the quarter turns they spell; the comparison that says "this re-orients"
    is between normalised angles, never between the raw spellings.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ChangePlanError(
            f"{where} must be a finite number of degrees, got {value!r} — a bool is "
            "not an angle and a string is not a pose"
        )
    number = float(value)
    if not math.isfinite(number):
        raise ChangePlanError(
            f"{where} must be a finite number of degrees, got {value!r} — NaN/inf "
            "cannot be held against the page's own reading"
        )
    normalised = number % 360.0
    if abs(normalised - round(normalised / 90.0) * 90.0) > 1e-6 or normalised not in _MOVE_ANGLES:
        raise ChangePlanError(
            f"{where} is {number:g}°, which is not a multiple of 90° — this build "
            "only re-orients a part by a quarter turn (0/90/180/270), and any other "
            "angle has no measured pin/text projection behind it"
        )
    return normalised


def _move_version_of(item: dict[str, Any], where: str) -> int:
    """The row's explicit version (700V): 1 when absent, 2 only when stated."""
    value = item.get("moveVersion")
    if value is None:
        return 1
    if isinstance(value, bool) or not isinstance(value, int):
        raise ChangePlanError(
            f"{where}.moveVersion must be the integer 1 or 2, got {value!r} — a "
            "document is read by a build that may not be this one, so a version "
            "is never inferred from the keys that happen to be present"
        )
    if value not in (1, 2):
        raise ChangePlanError(
            f"{where}.moveVersion is {value}, which this build does not know — "
            "only 1 (translate) and 2 (single unmirrored part re-orients) exist"
        )
    return value


def _check_move_rows(moves: Sequence["PlanMove"], dx: float, dy: float) -> None:
    """The v2 row contract, shared by the JSON reader and the builder (700V).

    One implementation for both, for the reason 700R's attachment rows share
    theirs: a plan built in code must not be able to state a row a loaded plan
    is refused for. Every check is a shape that would look executable:

    * the versions are stated, known, and never mixed in one plan;
    * v2 is **one** part, states ``to_rotation``, and that angle is a quarter
      turn that actually differs from ``from.rotation`` (both file angles);
    * v2's displacement is the row's own ``to - from`` (a zero displacement is
      allowed, but only because the rotation does the work);
    * a v1 row claims no target angle at all.
    """
    versions = {item.move_version for item in moves}
    if versions - {1, 2}:
        raise ChangePlanError(
            f"change.moves carries moveVersion {sorted(versions)}, which this build "
            "does not know — only 1 and 2 exist"
        )
    if len(versions) > 1:
        raise ChangePlanError(
            "change.moves mixes moveVersion 1 and 2 rows — a plan whose rows are "
            "read under two contracts is a plan with no single meaning"
        )
    for index, move in enumerate(moves):
        where = f"change.moves[{index}]"
        # 634B-05: the row's own displacement and the delta the target asks for
        # are two halves of one statement; every row states both, so every row
        # is checked — a v1 translation is exactly where the two once drifted
        # apart unseen. Each axis is compared on its own so a check that only
        # looked at x would still refuse a vertical disagreement.
        moved_x = move.to_at[0] - move.from_at[0]
        moved_y = move.to_at[1] - move.from_at[1]
        if abs(moved_x - dx) > 1e-6:
            raise ChangePlanError(
                f"{where} moves {move.designator} by ({moved_x:g}, {moved_y:g}) "
                f"but target.dx/target.dy ask for ({dx:g}, {dy:g}) — the x "
                "displacement disagrees with the delta the target states"
            )
        if abs(moved_y - dy) > 1e-6:
            raise ChangePlanError(
                f"{where} moves {move.designator} by ({moved_x:g}, {moved_y:g}) "
                f"but target.dx/target.dy ask for ({dx:g}, {dy:g}) — the y "
                "displacement disagrees with the delta the target states"
            )
        if move.move_version == 1:
            if move.to_rotation is not None:
                raise ChangePlanError(
                    f"{where} is moveVersion 1 but states to.rotation — a target "
                    "angle is the v2 contract and must be written with "
                    "`moveVersion: 2`; v1 translates and never re-orients"
                )
            continue
        if len(moves) != 1:
            raise ChangePlanError(
                f"{where} is a v2 rotation but the plan moves {len(moves)} parts — "
                "this build only re-orients a single unmirrored part (one row, one "
                "part); a multi-part repose is not supported and is refused rather "
                "than half-applied"
            )
        if move.to_rotation is None:
            raise ChangePlanError(
                f"{where} is moveVersion 2 but states no to.rotation — a version 2 "
                "row without a target angle is a translation pretending to be a "
                "re-orientation"
            )
        target = _move_angle(move.to_rotation, f"{where}.to.rotation")
        current = _move_angle(move.from_rotation, f"{where}.from.rotation")
        if abs(target - current) < 1e-6:
            raise ChangePlanError(
                f"{where} is moveVersion 2 but wants {target:g}° from {current:g}° — "
                "the pose does not change, so this is a translation with a version "
                "number, not a re-orientation"
            )
_WIRE_OP_KEYS: tuple[str, ...] = (
    "primitiveId", "kind", "net", "pointsBefore", "pointsAfter",
)
#: 700R: one attachment row. Closed at both levels — the row and the two points
#: it states — because every extra key would be a claim this build drops on the
#: next dump (the same reason `_WIRE_OP_KEYS` is closed).
_ATTACHMENT_OP_KEYS: tuple[str, ...] = (
    "moveVersion", "primitiveId", "wireId", "kind", "net", "action", "from", "to",
)
_ATTACHMENT_FROM_KEYS: tuple[str, ...] = ("x", "y", "rotation")
_ATTACHMENT_TO_KEYS: tuple[str, ...] = ("x", "y")
_ISLAND_KEYS: tuple[str, ...] = ("pin", "mates")
_PROFILE_KEYS: tuple[str, ...] = ("symbolRef", "geometryHash")
_BASELINE_KEYS: tuple[str, ...] = (
    "pageUuid", "components", "wireCount", "netflagCount", "netlabelCount",
    "unnumberedCount", "pinCount", "digest", "findingsRead",
)
_DRAW_PART_KEYS: tuple[str, ...] = (
    "specId", "designator", "prefix", "lcsc", "deviceUuid", "libraryUuid", "mpn",
    "value", "footprint", "symbolRef", "symbolHash", "x", "y", "rotation",
    "mirror", "valueKey", "valueVisible", "pins",
)
_DRAW_PIN_KEYS: tuple[str, ...] = ("number", "dx", "dy")
_DRAW_WIRE_KEYS: tuple[str, ...] = ("net", "points", "fromPin", "purpose")
_DRAW_FLAG_KEYS: tuple[str, ...] = (
    "net", "kind", "symbolRef", "symbolHash", "x", "y", "rotation", "onPin",
)

#: Documents written by the two sibling plan modules and mis-fed here. Named as
#: literals rather than imported: `changeplan` is shared, `layoutplan` and
#: `pagelayoutplan` are draw modules, and shared must not import draw.
_FOREIGN_PLAN_KINDS: tuple[str, ...] = (
    "boardwise-layout-plan",
    "boardwise-page-layout-plan",
)


def _check_keys(body: dict[str, Any], allowed: tuple[str, ...], where: str) -> None:
    unknown = sorted(set(body) - set(allowed))
    if unknown:
        raise ChangePlanError(
            f"{where}: unknown key(s) {', '.join(unknown)}; allowed: "
            f"{', '.join(allowed)} — the schema is closed on purpose: a key this "
            "build does not read would otherwise be accepted and dropped on the "
            "next dump, so the plan would not be the document it claims"
        )


def _plan_text(value: Any, where: str, *, numbers: bool = False) -> str:
    """One field the plan states as text, read without inventing the text (634B-12).

    Nine readers in this module said ``str(value or "")``, which turns *any*
    object into *some* string: a dict in ``change.part.lcsc`` became the orderable
    number ``"{'a': 1}"``, ``net: 5`` became a net called ``"5"``, and
    ``pageUuid: 7`` became a page nobody has. Nothing downstream can tell those
    from a value the document really stated — ``apply`` would search the number,
    or name the net, and fail at the wire instead of here.

    A whole number is the one exception, and only where the host itself spells the
    field numerically: ``outputs/035_plan_disconnect.json`` carries ``"pin": 4``,
    so reading that as ``"4"`` is faithful rather than inventive. ``numbers=True``
    says so per field; a dict or a list in the same slot is refused either way.
    """
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if numbers and isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    raise ChangePlanError(
        f"{where} must be a string, got {value!r} — this reader does not call "
        "str() on whatever arrives: a value it had to invent cannot be compared "
        "with the page afterwards"
    )


@dataclass
class ChangePlan:
    """One authorised local change, as data.

    ``preconditions`` and ``expected_postcondition`` are prose for the human
    who signs the plan; each one is re-checked by ``edit apply`` (016 sec.3)
    and reported with its own verdict, so a plan cannot quietly stop being
    true between preview and apply.
    """

    source: PlanSource = field(default_factory=PlanSource)
    target: PlanTarget = field(default_factory=PlanTarget)
    change: PlanChange = field(default_factory=PlanChange)
    preconditions: list[str] = field(default_factory=list)
    expected_postcondition: list[str] = field(default_factory=list)
    plan_version: int = PLAN_VERSION
    #: 591: which bookkeeping route proposed this change, when the plan knows.
    #: Empty on every plan written before the field and on every plan whose
    #: producer does not state one — and then nothing is written back, so those
    #: documents keep their exact bytes. It is a *source* label, not a quality
    #: proof: ``agent-adjusted`` says a human/agent edited the proposal, not that
    #: the edit is right, and no reader may treat it as an automatic result.
    route: str = ""

    # ---------------------------------------------------------------- JSON

    def to_jsonable(self) -> dict[str, Any]:
        """The schema as written (camelCase, 016 sec.2.2).

        Kind-aware on purpose: a `component-value` plan serialises **exactly** the
        five keys it always did (a round-trip test pins that equality), and the
        `add-component` keys appear only for that kind. Adding "empty" keys to
        every plan would have made every 016 plan a slightly different document
        than the one its own tests describe.
        """
        target: dict[str, Any] = {
            "primitiveId": self.target.primitive_id,
            "designator": self.target.designator,
            "expectedValue": self.target.expected_value,
        }
        change: dict[str, Any] = {
            "kind": self.change.kind,
            "before": self.change.before,
            "after": self.change.after,
        }
        if self.change.kind == PATCH_PIN_KIND:
            target.update({"pin": self.target.pin})
            change = {
                "kind": self.change.kind,
                "beforeNet": self.change.before_net,
                "afterNet": self.change.after_net,
                "connections": [
                    {
                        "pin": item.pin,
                        "net": item.net,
                        "kind": item.kind,
                        "detail": item.detail,
                        **({"to": list(item.to)} if item.to else {}),
                    }
                    for item in self.change.connections
                ],
                **(
                    {
                        "attachment": {
                            "kind": self.change.attachment.kind,
                            "primitiveId": self.change.attachment.primitive_id,
                            "detail": self.change.attachment.detail,
                            **(
                                {"at": list(self.change.attachment.at)}
                                if self.change.attachment.at
                                else {}
                            ),
                        }
                    }
                    if self.change.attachment
                    else {}
                ),
            }
        if self.change.kind == ADD_COMPONENT_KIND:
            target.update({
                "anchor": self.target.anchor,
                "assignedDesignator": self.target.assigned_designator,
                "x": self.target.x,
                "y": self.target.y,
                "connection": self.target.connection,
                "connectionDetail": self.target.connection_detail,
            })
            change = {
                "kind": self.change.kind,
                "part": {
                    "lcsc": (self.change.part or PlanPart()).lcsc,
                    "value": (self.change.part or PlanPart()).value,
                    "footprint": (self.change.part or PlanPart()).footprint,
                },
                "connections": [
                    {
                        "pin": item.pin,
                        "net": item.net,
                        "kind": item.kind,
                        "detail": item.detail,
                        **({"to": list(item.to)} if item.to else {}),
                    }
                    for item in self.change.connections
                ],
                "recipeSource": self.change.recipe_source,
            }
        if self.change.kind == INSERT_SUBCIRCUIT_KIND:
            target.update({
                "anchor": self.target.anchor,
                "anchorNet": self.target.anchor_net,
                "pin": self.target.pin,
                "x": self.target.x,
                "y": self.target.y,
            })
            change = {
                "kind": self.change.kind,
                "template": self.change.template,
                "parts": [
                    {
                        "designator": item.designator,
                        "role": item.role,
                        "lcsc": item.lcsc,
                        "value": item.value,
                        "footprint": item.footprint,
                        "x": item.x,
                        "y": item.y,
                        "rotation": item.rotation,
                    }
                    for item in self.change.parts
                ],
                "connections": [
                    {
                        "designator": item.designator,
                        "pin": item.pin,
                        "net": item.net,
                        "kind": item.kind,
                        "detail": item.detail,
                        **({"to": list(item.to)} if item.to else {}),
                        **({"toPin": item.to_pin} if item.to_pin else {}),
                    }
                    for item in self.change.connections
                ],
                "beforeNet": self.change.before_net,
                **(
                    {
                        "attachment": {
                            "kind": self.change.attachment.kind,
                            "primitiveId": self.change.attachment.primitive_id,
                            "detail": self.change.attachment.detail,
                            **(
                                {"at": list(self.change.attachment.at)}
                                if self.change.attachment.at
                                else {}
                            ),
                        }
                    }
                    if self.change.attachment
                    else {}
                ),
                "baselineFindings": list(self.change.baseline_findings),
            }
        if self.change.kind == MOVE_BLOCK_KIND:
            target.update({
                "designators": [item.designator for item in self.change.moves],
                "dx": self.target.x,
                "dy": self.target.y,
            })
            change = {
                "kind": self.change.kind,
                "moves": [
                    {
                        **({"moveVersion": item.move_version} if item.move_version == 2 else {}),
                        "designator": item.designator,
                        "primitiveId": item.primitive_id,
                        "from": {
                            "x": (item.from_at or (0.0, 0.0))[0],
                            "y": (item.from_at or (0.0, 0.0))[1],
                            "rotation": item.from_rotation,
                        },
                        "to": {
                            "x": (item.to_at or (0.0, 0.0))[0],
                            "y": (item.to_at or (0.0, 0.0))[1],
                            # 700V: only a v2 row carries the target angle, and its
                            # key order puts the pose first (x, y, rotation) — the
                            # 037 row's `to` bytes must not gain anything.
                            **(
                                {"rotation": item.to_rotation}
                                if item.move_version == 2 and item.to_rotation is not None
                                else {}
                            ),
                        },
                    }
                    for item in self.change.moves
                ],
                "wireOps": [
                    {
                        "primitiveId": item.primitive_id,
                        "kind": item.kind,
                        "net": item.net,
                        "pointsBefore": [list(point) for point in item.points_before],
                        "pointsAfter": [list(point) for point in item.points_after],
                    }
                    for item in self.change.wire_ops
                ],
                # 700R: written only when the plan accounts for at least one
                # attachment, so a 037 plan keeps the exact document it had. The
                # key order is the contract's own: moveVersion first because a
                # reader decides how to read the row from it.
                **(
                    {
                        "attachmentOps": [
                            {
                                "moveVersion": item.move_version,
                                "primitiveId": item.primitive_id,
                                "wireId": item.wire_id,
                                "kind": item.kind,
                                "net": item.net,
                                "action": item.action,
                                "from": {
                                    "x": (item.from_at or (0.0, 0.0))[0],
                                    "y": (item.from_at or (0.0, 0.0))[1],
                                    "rotation": item.from_rotation,
                                },
                                "to": {
                                    "x": (item.to_at or (0.0, 0.0))[0],
                                    "y": (item.to_at or (0.0, 0.0))[1],
                                },
                            }
                            for item in self.change.attachment_ops
                        ]
                    }
                    if self.change.attachment_ops
                    else {}
                ),
                "islands": [
                    {"pin": item.pin, "mates": list(item.mates)}
                    for item in self.change.islands
                ],
                "baselineFindings": list(self.change.baseline_findings),
            }
        if self.change.kind == DRAW_MODULE_KIND:
            target.update({
                "module": self.target.module,
                "pageUuid": self.source.page_uuid,
            })
            change = {
                "kind": self.change.kind,
                "candidate": int(self.change.candidate),
                "layoutSha256": self.change.layout_sha256,
                "circuitSha256": self.change.circuit_sha256,
                "presentationSha256": self.change.presentation_sha256,
                "profiles": [
                    {"symbolRef": ref, "geometryHash": digest}
                    for ref, digest in self.change.profile_hashes
                ],
                "parts": [
                    {
                        "specId": item.spec_id,
                        "designator": item.designator,
                        "prefix": item.prefix,
                        "lcsc": item.lcsc,
                        # Written only when the plan carries the pair, so a plan
                        # that has none keeps the exact document it had.
                        **(
                            {
                                "deviceUuid": item.device_uuid,
                                "libraryUuid": item.library_uuid,
                            }
                            if item.device_uuid and item.library_uuid
                            else {}
                        ),
                        **({"mpn": item.mpn} if item.mpn else {}),
                        "value": item.value,
                        "footprint": item.footprint,
                        "symbolRef": item.symbol_ref,
                        "symbolHash": item.symbol_hash,
                        "x": item.x,
                        "y": item.y,
                        "rotation": item.rotation,
                        "mirror": item.mirror,
                        # Written only when the plan claims the write, so a plan
                        # that claims nothing keeps the document it had (the
                        # kind-aware rule this method exists for).
                        **({"valueKey": item.value_key} if item.value_key else {}),
                        # 532: the same rule for the one field that says a row is
                        # **not** on the paper — a printed value writes nothing.
                        **({"valueVisible": False} if not item.value_visible else {}),
                        "pins": [
                            {"number": pin.number, "dx": pin.dx, "dy": pin.dy}
                            for pin in item.pins
                        ],
                    }
                    for item in self.change.draw_parts
                ],
                "wires": [
                    {
                        "net": item.net,
                        "points": [list(point) for point in item.points],
                        "fromPin": item.from_pin,
                        "purpose": item.purpose,
                    }
                    for item in self.change.draw_wires
                ],
                "flags": [
                    {
                        "net": item.net,
                        "kind": item.kind,
                        "symbolRef": item.symbol_ref,
                        "symbolHash": item.symbol_hash,
                        "x": item.x,
                        "y": item.y,
                        "rotation": item.rotation,
                        "onPin": item.on_pin,
                    }
                    for item in self.change.draw_flags
                ],
                "islands": [
                    {"pin": item.pin, "mates": list(item.mates)}
                    for item in self.change.islands
                ],
                # 053R: written only when the plan asks for at least one move, so
                # a plan that asks for none keeps the exact document it had.
                **(
                    {
                        "attributeMoves": [
                            {
                                "moveVersion": item.move_version,
                                "owner": (
                                    {"kind": "part", "specId": item.spec_id}
                                    if item.owner_kind == "part"
                                    else (
                                        {"kind": "flag", "index": int(item.flag_index)}
                                        if item.owner_kind == "flag"
                                        else {"kind": "wire", "index": int(item.wire_index)}
                                    )
                                ),
                                "role": item.role,
                                "to": item.to_fields(),
                            }
                            for item in self.change.attribute_moves
                        ]
                    }
                    if self.change.attribute_moves
                    else {}
                ),
                "baseline": {
                    "pageUuid": self.change.draw_baseline.page_uuid,
                    "components": list(self.change.draw_baseline.components),
                    "wireCount": int(self.change.draw_baseline.wire_count),
                    "netflagCount": int(self.change.draw_baseline.netflag_count),
                    "netlabelCount": int(self.change.draw_baseline.netlabel_count),
                    "unnumberedCount": int(self.change.draw_baseline.unnumbered_count),
                    "pinCount": int(self.change.draw_baseline.pin_count),
                    "digest": self.change.draw_baseline.digest,
                    "findingsRead": self.change.draw_baseline.findings_read,
                },
                "downgrades": list(self.change.draw_downgrades),
                "notes": list(self.change.draw_notes),
                "baselineFindings": list(self.change.baseline_findings),
                # Written only when true, so a plan that kept no names keeps the
                # document it always had (the kind-aware rule this method exists for).
                **({"keepNames": True} if self.change.draw_keep_names else {}),
            }
        return {
            "planVersion": self.plan_version,
            # 591: written only when the plan has one, so a document from before
            # the field (or from a producer that states no route) keeps the
            # exact document it had.
            **({"route": self.route} if self.route else {}),
            "source": {
                "inputSha256": self.source.input_sha256,
                "projectUuid": self.source.project_uuid,
                "pageUuid": self.source.page_uuid,
                "hostVersion": self.source.host_version,
                "connectorVersion": self.source.connector_version,
                # Written only when the plan states them, so a host-measured
                # plan keeps the exact document it always had.
                **(
                    {"mode": self.source.mode} if self.source.mode else {}
                ),
                **(
                    {"evidenceSchema": self.source.evidence_schema}
                    if self.source.evidence_schema else {}
                ),
                **(
                    {"layoutSha256": self.source.layout_sha256}
                    if self.source.layout_sha256 else {}
                ),
                **(
                    {"coverageComplete": self.source.coverage_complete}
                    if self.source.coverage_complete is not None else {}
                ),
                **(
                    {"idKind": self.source.id_kind} if self.source.id_kind else {}
                ),
            },
            "target": target,
            "change": change,
            "preconditions": list(self.preconditions),
            "expectedPostcondition": list(self.expected_postcondition),
        }

    @classmethod
    def from_jsonable(cls, payload: Any) -> ChangePlan:
        """Read a plan and refuse anything this build cannot execute.

        The validation is the whole point of the format: an executable plan is
        only safe if "what it means" is decidable before it runs.
        """
        if not isinstance(payload, dict):
            raise ChangePlanError(
                "the plan must be a JSON object, not "
                f"{type(payload).__name__}"
            )
        # Identity before shape: a LayoutPlan or PageLayoutPlan has none of the
        # three blocks this reader wants, so reading them first would report
        # "change must be a JSON object, got NoneType" about a document whose
        # identity is the one useful thing to say (569-E-08).
        foreign = payload.get("kind")
        if foreign in _FOREIGN_PLAN_KINDS:
            raise ChangePlanError(
                f"this is a {foreign} document, not a ChangePlan — a {foreign} "
                "describes geometry, and this reader only executes edit plans; "
                "feed the file to the reader that owns that kind"
            )
        _check_keys(payload, _TOP_KEYS, "$")
        if "planVersion" not in payload:
            raise ChangePlanError(
                "$.planVersion is missing — a plan states the schema it was "
                f"written against, and this build reads {PLAN_VERSION}"
            )
        version = payload["planVersion"]
        if isinstance(version, bool) or not isinstance(version, int):
            raise ChangePlanError(
                f"$.planVersion is {version!r}; expected the integer "
                f"{PLAN_VERSION} — a version is a schema number, and `True`/`1.0` "
                "only compare equal to 1 by accident"
            )
        if version != PLAN_VERSION:
            raise ChangePlanError(
                f"planVersion is {version!r}, this build reads {PLAN_VERSION} "
                "— regenerate the plan with `boardwise edit plan`"
            )
        source = _object(payload, "source")
        target = _object(payload, "target")
        change = _object(payload, "change")
        route = _route_from(payload)

        kind = change.get("kind")
        if kind not in SUPPORTED_KINDS:
            later = _LATER_KINDS.get(str(kind))
            hint = (
                f" — {kind!r} is one of the M3 follow-ups ({later}), not part "
                "of task 016's single-device slice"
                if later else ""
            )
            raise ChangePlanError(
                f"change.kind is {kind!r}; this build executes "
                f"{', '.join(SUPPORTED_KINDS)} only{hint}"
            )
        digest = source.get("inputSha256")
        if not isinstance(digest, str) or not _SHA256_RE.match(digest):
            raise ChangePlanError(
                "source.inputSha256 must be 64 hex characters (the sha256 of "
                f"the snapshot the plan was built from), got {digest!r}"
            )
        if kind == INSERT_SUBCIRCUIT_KIND:
            # No `target.designator` requirement here: a `divider` anchors on a
            # **net**, not on a component, so the insert reader checks the pair
            # (designator+pin) / anchorNet itself.
            return cls(
                source=_source_from(source, digest),
                target=_insert_target_from(target),
                change=_insert_change_from(change),
                preconditions=_string_list(payload, "preconditions"),
                expected_postcondition=_string_list(payload, "expectedPostcondition"),
                route=route,
            )
        if kind == MOVE_BLOCK_KIND:
            # Also no `target.designator`: a move is about a *group*, and the
            # group lives in `change.moves` (the target block names it for a
            # reader, and carries the delta the caller asked for). Both are read
            # before the change so the two halves can be held against each other.
            move_target, group = _move_target_from(target)
            return cls(
                source=_source_from(source, digest),
                target=move_target,
                change=_move_change_from(change, move_target, group),
                preconditions=_string_list(payload, "preconditions"),
                expected_postcondition=_string_list(payload, "expectedPostcondition"),
                route=route,
            )
        if kind == DRAW_MODULE_KIND:
            # Also no `target.designator`: 054's payload is a whole drawing, and
            # what it names is a module (the part list *is* the target). Its
            # `target.pageUuid` is read into `source.page_uuid`, where the page
            # guard every kind uses reads it from.
            return cls(
                source=_draw_source_from(source, target, digest),
                target=_draw_target_from(target),
                change=_draw_change_from(change),
                preconditions=_string_list(payload, "preconditions"),
                expected_postcondition=_string_list(payload, "expectedPostcondition"),
                route=route,
            )
        designator = target.get("designator")
        if not isinstance(designator, str) or not designator.strip():
            raise ChangePlanError(
                f"target.designator must name the component, got {designator!r}"
            )
        if kind == PATCH_PIN_KIND:
            patch_target = _patch_pin_target_from(target, designator.strip())
            return cls(
                source=_source_from(source, digest),
                target=patch_target,
                change=_patch_pin_change_from(change, patch_target.pin),
                preconditions=_string_list(payload, "preconditions"),
                expected_postcondition=_string_list(payload, "expectedPostcondition"),
                route=route,
            )
        if kind == ADD_COMPONENT_KIND:
            return cls(
                source=_source_from(source, digest),
                target=_add_target_from(target, designator.strip()),
                change=_add_change_from(change),
                preconditions=_string_list(payload, "preconditions"),
                expected_postcondition=_string_list(payload, "expectedPostcondition"),
                route=route,
            )
        _check_keys(target, _TARGET_KEYS[COMPONENT_VALUE_KIND], "target")
        _check_keys(change, _CHANGE_KEYS[COMPONENT_VALUE_KIND], "change")
        before, after = change.get("before"), change.get("after")
        if not isinstance(before, str) or not isinstance(after, str):
            raise ChangePlanError(
                "change.before and change.after must both be strings, got "
                f"{before!r} / {after!r}"
            )
        if before == after:
            raise ChangePlanError(
                f"change.before and change.after are both {before!r} — a plan "
                "that changes nothing is not a change"
            )
        if not after:
            # Measured (actions.ts, sch.set_component_attribute): the connector
            # drops empty attribute values, so this plan would report success
            # for a write it never sent. Refused here rather than at the wire.
            raise ChangePlanError(
                "change.after is empty — the connector skips empty attribute "
                "values, so this plan could not do what it says"
            )
        return cls(
            source=_source_from(source, digest),
            target=PlanTarget(
                designator=designator.strip(),
                primitive_id=_plan_text(target.get("primitiveId"), "target.primitiveId"),
                expected_value=str(target.get("expectedValue") or ""),
            ),
            change=PlanChange(
                kind=str(kind), before=before, after=after,
            ),
            preconditions=_string_list(payload, "preconditions"),
            expected_postcondition=_string_list(
                payload, "expectedPostcondition"
            ),
            route=route,
        )

    def dump(self, path: str | Path) -> None:
        """Write the plan as JSON. Every failure is a :class:`ChangePlanError`.

        569-G-05: this is the second writer of a plan — the CLI's preflight
        (584) is the first — so a caller that dumps directly is judged here
        too. An impossible target is refused by name before a byte is
        attempted, and a write that fails anyway (a volume that says no) is
        wrapped instead of escaping as an ``OSError``. The document goes
        through a sibling temporary file plus :func:`os.replace`, the same
        discipline as ``runmanifest`` and ``cli._write_json_atomic``: a reader
        never sees half a plan, and a failed write leaves the previous file
        alone.
        """
        target = Path(path)
        _check_dump_target(target)
        payload = json.dumps(self.to_jsonable(), ensure_ascii=False, indent=2) + "\n"
        _write_text_atomically(target, payload)

    @classmethod
    def load(cls, path: str | Path) -> ChangePlan:
        """Read a plan file. Every failure is a :class:`ChangePlanError`."""
        source_path = Path(path)
        try:
            text = source_path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            # A decode failure is a `ValueError`, not an `OSError`, so the
            # documented "every failure is a ChangePlanError" contract used to
            # leak here and turn `edit apply` into a traceback (569-E-03).
            raise ChangePlanError(
                f"{source_path}: is not UTF-8 ({exc})"
            ) from exc
        except OSError as exc:
            raise ChangePlanError(f"{source_path}: cannot be read ({exc})") from exc
        try:
            payload = json.loads(text)
        except ValueError as exc:
            raise ChangePlanError(f"{source_path}: is not JSON ({exc})") from exc
        try:
            return cls.from_jsonable(payload)
        except ChangePlanError as exc:
            raise ChangePlanError(f"{source_path}: {exc}") from exc


def _check_dump_target(target: Path) -> None:
    """Refuse a plan target `dump` cannot write, by name, before the write.

    The three shapes 569-G-05 measured are the same three a direct `dump` call
    can be handed: the parent directory is missing, the parent is a file, and
    the target itself is a directory. Judging them here rather than catching
    the write's `OSError` keeps the message about the *target* instead of about
    whatever `open` said, and keeps the temporary file from ever being created.
    A missing parent is refused, not created: the CLI refuses the same shape
    (`cli._draw_output_check`), and two entry points must not disagree.
    """
    if target.is_dir():
        raise ChangePlanError(
            f"{target}: is a directory — a plan is a single JSON file; give a "
            "file path"
        )
    parent = target.parent
    if not parent.exists():
        raise ChangePlanError(
            f"{target}: its directory {parent} does not exist — dump does not "
            "create output directories; give a path in a directory that exists"
        )
    if not parent.is_dir():
        raise ChangePlanError(
            f"{target}: cannot be written — {parent} is a file, not a directory"
        )


def _write_text_atomically(target: Path, text: str) -> None:
    """Write `text` through a sibling temporary file + :func:`os.replace`.

    A failed write must not leave half a plan where a whole one was, so the
    bytes land in `.<name>.<random>.tmp` in the target's own directory first.
    On failure the temporary file this call created is unlinked (the convention
    `cli._write_json_atomic` uses) and the `OSError` becomes a
    :class:`ChangePlanError` naming the target; a previous file at the target is
    untouched. The newline translation is deliberately left at the platform
    default, which is what `Path.write_text` did: the plans already on disk were
    written that way, and changing it would break their byte-for-byte round trip.
    """
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(target.parent),
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary = handle.name
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    except OSError as exc:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass
        raise ChangePlanError(f"{target}: cannot be written ({exc})") from exc


def _route_from(payload: dict[str, Any]) -> str:
    """The plan's optional bookkeeping route (591, closes hole568 D-4's downstream).

    A plan written before this field has none: silence returns ``""`` and
    :meth:`ChangePlan.to_jsonable` writes no key back, so those documents keep
    their exact bytes. A stated route must be one of the three the drawing line
    records (590's closed vocabulary, stated here as `PLAN_ROUTES` and pinned to
    that module's list by the tests); anything else — a trailing space,
    ``Automatic``, a number — is refused by name rather than coerced.

    The route says **who proposed** the change, never that the change is right:
    ``agent-adjusted`` means a human/agent edited a proposal and the live guards
    still had to pass, and ``automatic`` is not a quality proof either.
    """
    if "route" not in payload:
        return ""
    route = payload["route"]
    if not isinstance(route, str) or route not in PLAN_ROUTES:
        raise ChangePlanError(
            f"$.route is {route!r}; expected one of {', '.join(PLAN_ROUTES)} — "
            "a closed vocabulary, so a misspelling cannot pass as 'some route' "
            "and this plan cannot claim a fourth way of being made (591, the "
            "same three 590 records for drawing plans)"
        )
    return route


def _source_from(source: dict[str, Any], digest: str) -> PlanSource:
    """The `source` block both kinds share (016 §2.2).

    The five offline keys are read only when stated, and each stated value is
    checked against the one vocabulary this build can honour: an unrecognised
    ``mode``/``evidenceSchema``/``idKind`` would be a source label nobody can act
    on, and a non-boolean ``coverageComplete`` would be a coverage claim with no
    truth value. Their absence is the old document and stays byte-identical.
    """
    _check_keys(source, _SOURCE_KEYS, "source")
    mode = str(source.get("mode") or "")
    if mode and mode != OFFLINE_SOURCE_MODE:
        raise ChangePlanError(
            f"source.mode is {mode!r}; this build reads "
            f"{OFFLINE_SOURCE_MODE!r} when a source block states one — an "
            "offline plan that names its input is the only mode there is"
        )
    evidence_schema = str(source.get("evidenceSchema") or "")
    if evidence_schema and evidence_schema != OFFLINE_EVIDENCE_SCHEMA:
        raise ChangePlanError(
            f"source.evidenceSchema is {evidence_schema!r}; offline layout plans "
            f"state {OFFLINE_EVIDENCE_SCHEMA!r} — the real kind of what was read, "
            "never a page-evidence schema"
        )
    layout_sha256 = str(source.get("layoutSha256") or "")
    if layout_sha256 and not _SHA256_RE.match(layout_sha256):
        raise ChangePlanError(
            "source.layoutSha256 must be 64 hex characters (the sha256 of the "
            f"LayoutPlan file the plan was built from), got {layout_sha256!r}"
        )
    coverage: bool | None = None
    if "coverageComplete" in source:
        raw = source["coverageComplete"]
        if not isinstance(raw, bool):
            raise ChangePlanError(
                f"source.coverageComplete is {raw!r}; it is a boolean — an "
                "offline plan states false because it never saw the host page, "
                "and a string is not that fact"
            )
        coverage = raw
    id_kind = str(source.get("idKind") or "")
    if id_kind and id_kind != OFFLINE_ID_KIND:
        raise ChangePlanError(
            f"source.idKind is {id_kind!r}; this build reads "
            f"{OFFLINE_ID_KIND!r} — an id derived from a layout list is not a "
            "host canvas id, and no other kind is written here"
        )
    return PlanSource(
        input_sha256=digest,
        project_uuid=_plan_text(source.get("projectUuid"), "source.projectUuid"),
        page_uuid=_plan_text(source.get("pageUuid"), "source.pageUuid"),
        host_version=str(source.get("hostVersion") or ""),
        connector_version=str(source.get("connectorVersion") or ""),
        mode=mode,
        evidence_schema=evidence_schema,
        layout_sha256=layout_sha256,
        coverage_complete=coverage,
        id_kind=id_kind,
    )


def _add_target_from(target: dict[str, Any], designator: str) -> PlanTarget:
    """Read an `add-component` target, refusing anything apply cannot execute.

    Every field here is one apply *needs*: the anchor to hang the spot off, the
    connection mode so the write is a decision and not a choice made at the
    wire, and the landing coordinates so two runs land in the same place.
    """
    _check_keys(target, _TARGET_KEYS[ADD_COMPONENT_KIND], "target")
    anchor = target.get("anchor")
    if not isinstance(anchor, str) or not anchor.strip():
        raise ChangePlanError(
            "target.anchor must name the component this part is added for "
            f"(the IC whose pin the finding named), got {anchor!r}"
        )
    connection = target.get("connection")
    if connection not in CONNECTION_KINDS:
        raise ChangePlanError(
            "target.connection must be one of "
            f"{', '.join(CONNECTION_KINDS)}, got {connection!r} — the plan has "
            "to say how the part joins its net; \"whichever works\" is the "
            "silent choice this field exists to forbid (029 §二.4)"
        )
    numbers: dict[str, float] = {}
    for name in ("x", "y"):
        value = target.get(name)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ChangePlanError(
                f"target.{name} must be a number in canvas units, got {value!r}"
            )
        numbers[name] = float(value)
    return PlanTarget(
        designator=designator,
        primitive_id=str(target.get("primitiveId") or ""),
        expected_value=str(target.get("expectedValue") or ""),
        anchor=anchor.strip(),
        assigned_designator=str(target.get("assignedDesignator") or designator),
        x=numbers["x"],
        y=numbers["y"],
        connection=str(connection),
        connection_detail=str(target.get("connectionDetail") or ""),
    )


def _add_change_from(change: dict[str, Any]) -> PlanChange:
    """Read an `add-component` change: the part and the pins it must reach."""
    _check_keys(change, _CHANGE_KEYS[ADD_COMPONENT_KIND], "change")
    part = change.get("part")
    if not isinstance(part, dict):
        raise ChangePlanError(
            f"change.part must be a JSON object, got {type(part).__name__}"
        )
    _check_keys(part, _ADD_PART_KEYS, "change.part")
    lcsc = _plan_text(part.get("lcsc"), "change.part.lcsc").strip()
    if not lcsc:
        raise ChangePlanError(
            "change.part.lcsc is empty — a part with no orderable number is not "
            "a recipe, and \"we will work it out at the wire\" is how the wrong "
            "capacitor gets placed (029 §二.2)"
        )
    value = str(part.get("value") or "").strip()
    if not value:
        raise ChangePlanError(
            "change.part.value is empty — the recipe's value is what the "
            "read-back compares and what the re-review judges"
        )
    raw = change.get("connections")
    if not isinstance(raw, list) or len(raw) < 2:
        raise ChangePlanError(
            "change.connections must list at least the part's two pins (the "
            f"net it decouples and its ground), got {raw!r}"
        )
    connections: list[PlanConnection] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ChangePlanError(
                f"change.connections[{index}] must be an object, got {item!r}"
            )
        _check_keys(
            item, _CONNECTION_KEYS[ADD_COMPONENT_KIND], f"change.connections[{index}]"
        )
        pin = _plan_text(item.get("pin"), f"change.connections[{index}].pin", numbers=True).strip()
        net = _plan_text(item.get("net"), f"change.connections[{index}].net").strip()
        if not pin or not net:
            raise ChangePlanError(
                f"change.connections[{index}] needs both pin and net, got {item!r}"
            )
        kind = item.get("kind")
        if kind not in CONNECTION_KINDS:
            raise ChangePlanError(
                f"change.connections[{index}].kind must be one of "
                f"{', '.join(CONNECTION_KINDS)}, got {kind!r} — every declared "
                "connection says how it is made; leaving it to apply is the bug "
                "029-b measured (placement succeeded, GND never connected)"
            )
        target = item.get("to")
        point: tuple[float, float] | None = None
        if kind == CONNECTION_WIRE:
            if not (isinstance(target, (list, tuple)) and len(target) >= 2
                    and all(isinstance(value, (int, float)) and not isinstance(value, bool)
                            for value in target[:2])):
                raise ChangePlanError(
                    f"change.connections[{index}].to must be [x, y] for a wire "
                    f"connection (the vertex of that net it reaches), got {target!r}"
                )
            point = (float(target[0]), float(target[1]))
        connections.append(
            PlanConnection(pin=pin, net=net, kind=str(kind),
                           detail=str(item.get("detail") or ""), to=point)
        )
    return PlanChange(
        kind=ADD_COMPONENT_KIND,
        part=PlanPart(
            lcsc=lcsc,
            value=value,
            footprint=str(part.get("footprint") or ""),
        ),
        connections=connections,
        recipe_source=str(change.get("recipeSource") or ""),
    )


#: The connection kinds an `insert-subcircuit` may declare. The `label` option is
#: absent on purpose: the host's net-label API is measured unusable (SKILL pit 9,
#: ``sch_PrimitiveNetLabel: absent``), so a plan that leaned on it could not be
#: executed — and a kind the page cannot carry is not a decision, it is a hope.
INSERT_CONNECTION_KINDS: tuple[str, ...] = (CONNECTION_WIRE, CONNECTION_POWER_FLAG)


def _insert_independent_point(value: Any) -> tuple[float, float] | None:
    # 634B-13: a point is **two** numbers. `len(value) >= 2` read the first two and
    # dropped the rest, so a document saying `[0, 0, 7]` loaded as `(0.0, 0.0)` and
    # `dump` wrote back a shorter list than it read — the reader quietly rewriting
    # its own input, which is the one thing a closed schema exists to prevent.
    if (
        isinstance(value, (list, tuple))
        and len(value) == 2
        and all(isinstance(item, (int, float)) and not isinstance(item, bool) for item in value)
    ):
        return (float(value[0]), float(value[1]))
    return None


def _move_target_from(target: dict[str, Any]) -> tuple[PlanTarget, list[str]]:
    """Read a `move-block` target: the group as named, and the delta requested.

    The delta is part of the target because it is what the caller *asked for*
    (`--dx/--dy`), while `change.moves` is what the page said the parts are and
    where each one will be. Both are checked against the grid, and the two must
    agree — a plan whose delta does not match its moves is a plan whose two halves
    describe different changes. The group is handed back with the target for the
    same reason: `change.moves` and `change.islands` are claims *about* those
    parts, and neither half can be checked while only one of them is in view.
    """
    _check_keys(target, _TARGET_KEYS[MOVE_BLOCK_KIND], "target")
    raw = target.get("designators")
    if raw is not None and (
        not isinstance(raw, list)
        or any(not isinstance(item, str) for item in raw)
    ):
        raise ChangePlanError(
            f"target.designators must be a list of designator strings, got {raw!r} — "
            "an int is not a group, and a string is one designator rather than the "
            "letters it is spelled with"
        )
    names = [str(item).strip() for item in (raw or []) if str(item).strip()]
    if not names:
        raise ChangePlanError(
            "target.designators must name the group this move covers (the designators "
            f"the caller passed), got {raw!r}"
        )
    numbers = {}
    for key in ("dx", "dy"):
        value = target.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ChangePlanError(
                f"target.{key} must be a number in canvas units, got {value!r}"
            )
        numbers[key] = float(value)
    designator = str(target.get("designator") or "").strip()
    return (
        PlanTarget(
            designator=designator or ", ".join(names),
            primitive_id=str(target.get("primitiveId") or ""),
            expected_value=str(target.get("expectedValue") or ""),
            x=numbers["dx"],
            y=numbers["dy"],
        ),
        names,
    )


def _grid_aligned(value: float, grid: float = MOVE_GRID) -> bool:
    """Is this coordinate a whole number of grid steps? (037 §一: off-grid refuses.)"""
    return abs(round(value / grid) * grid - value) <= 1e-6


def _move_point(value: Any, where: str, allowed: tuple[str, ...]) -> tuple[float, float]:
    if not isinstance(value, dict):
        raise ChangePlanError(
            f"change.moves[*].{where} must be an object with x and y, got {value!r}"
        )
    _check_keys(value, allowed, f"change.moves[*].{where}")
    out = []
    for key in ("x", "y"):
        number = value.get(key)
        if isinstance(number, bool) or not isinstance(number, (int, float)):
            raise ChangePlanError(
                f"change.moves[*].{where}.{key} must be a number in canvas units, "
                f"got {number!r}"
            )
        if not _grid_aligned(float(number)):
            raise ChangePlanError(
                f"change.moves[*].{where}.{key} is {number!r}, which is not a multiple of "
                f"the {MOVE_GRID:g}-unit grid — a move off the grid leaves the pins off the "
                "grid and the wires can never join the old routing (037 §一)"
            )
        out.append(float(number))
    return (out[0], out[1])


def _attachment_number(value: Any, where: str) -> float:
    """One attachment coordinate: a real, finite number (700R)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ChangePlanError(
            f"{where} must be a finite number in canvas units, got {value!r}"
        )
    number = float(value)
    if not math.isfinite(number):
        raise ChangePlanError(
            f"{where} must be a finite number in canvas units, got {value!r} — "
            "NaN/inf cannot be held against the page's own reading"
        )
    return number


def _attachment_point(
    value: Any, where: str, allowed: tuple[str, ...]
) -> tuple[float, float]:
    if not isinstance(value, dict):
        raise ChangePlanError(f"{where} must be an object with x and y, got {value!r}")
    _check_keys(value, allowed, where)
    return (
        _attachment_number(value.get("x"), f"{where}.x"),
        _attachment_number(value.get("y"), f"{where}.y"),
    )


def _check_attachment_ops(
    ops: Sequence[PlanAttachmentOp],
    wire_ops: Sequence[PlanWireOp],
    dx: float,
    dy: float,
    *,
    where: str,
) -> None:
    """The invariants of a `move-block` attachment row (700R).

    One implementation for the two readers that can meet these rows: the JSON
    reader (`_attachment_ops_from`) and the plan builder (`move_block_plan`), so
    a plan built in code cannot state something a plan loaded from disk is
    refused for — or the other way round. Each check is a way the row could look
    executable and not be:

    * ``moveVersion`` is the integer 1 (a bool is an int in Python; a later
      version is not read by guessing);
    * the attachment and the wire are both named, the primitive id appears once,
      and ``wireId`` is one of **this plan's** ``wireOps`` — an attachment on a
      wire the plan does not touch has no change to travel with;
    * ``kind`` and ``action`` are the closed vocabulary;
    * ``from`` states x/y/rotation and ``to`` x/y, all finite (a keep row that
      moves, or a move row that does not move by the group's delta, is a plan
      whose two halves describe different attachments).
    """
    wire_ids = {item.primitive_id for item in wire_ops}
    seen: set[str] = set()
    for index, item in enumerate(ops):
        at = f"{where}[{index}]"
        if (
            isinstance(item.move_version, bool)
            or not isinstance(item.move_version, int)
            or item.move_version not in (1, 2)
        ):
            raise ChangePlanError(
                f"{at}.moveVersion is {item.move_version!r}; this build reads the "
                "integers 1 (keep / move-with-group) and 2 (move-to) — a row "
                "states the contract version it was written against, and a bool "
                "or a future version is not read by guessing"
            )
        if not isinstance(item.primitive_id, str) or not item.primitive_id.strip():
            raise ChangePlanError(
                f"{at}.primitiveId is empty — an attachment is named by its canvas "
                "id, and a row that does not say which one cannot be reviewed or "
                "re-checked"
            )
        primitive_id = item.primitive_id.strip()
        if primitive_id in seen:
            raise ChangePlanError(
                f"{where} lists {primitive_id!r} twice — one attachment is one row "
                "(two rows would fight over where it lands)"
            )
        seen.add(primitive_id)
        if not isinstance(item.wire_id, str) or not item.wire_id.strip():
            raise ChangePlanError(
                f"{at}.wireId is empty — the attachment sits on a wire, and the "
                "plan must name which wireOps row that is"
            )
        wire_id = item.wire_id.strip()
        if wire_id not in wire_ids:
            raise ChangePlanError(
                f"{at}.wireId is {wire_id!r}, which is not one of the wires this "
                "plan's change.wireOps names "
                f"({', '.join(sorted(wire_ids)) or '(none)'}) — an attachment the "
                "plan accounts for must be on a wire the same plan takes off"
            )
        if item.kind not in ATTACHMENT_OP_KINDS:
            raise ChangePlanError(
                f"{at}.kind is {item.kind!r}; this build reads "
                f"{', '.join(ATTACHMENT_OP_KINDS)} only"
            )
        if not isinstance(item.net, str) or not item.net.strip():
            raise ChangePlanError(
                f"{at}.net is empty — the net name the attachment displays is part "
                "of its identity, and an attachment with no name is not the one the "
                "plan measured"
            )
        if item.action not in ATTACHMENT_OP_ACTIONS:
            raise ChangePlanError(
                f"{at}.action is {item.action!r}; this build reads "
                f"{', '.join(ATTACHMENT_OP_ACTIONS)} only"
            )
        if item.action == "move-to":
            if item.move_version != 2:
                raise ChangePlanError(
                    f"{at} is action 'move-to' but moveVersion "
                    f"{item.move_version} — a move-to row states "
                    "`moveVersion: 2`; version 1 is the 700R keep / "
                    "move-with-group row"
                )
            if item.kind != "netlabel":
                raise ChangePlanError(
                    f"{at}.kind is {item.kind!r}; move-to 只允许 netlabel — a "
                    "net flag is its own placed symbol, not a name this row "
                    "can carry to a point"
                )
        elif item.move_version != 1:
            raise ChangePlanError(
                f"{at} is action {item.action!r} but moveVersion "
                f"{item.move_version} — version 2 is the move-to row; keep and "
                "move-with-group are version 1"
            )
        for side, point in (("from", item.from_at), ("to", item.to_at)):
            if not isinstance(point, (tuple, list)) or len(point) != 2:
                raise ChangePlanError(
                    f"{at}.{side} must state x and y as a point, got {point!r}"
                )
        from_x = _attachment_number(item.from_at[0], f"{at}.from.x")
        from_y = _attachment_number(item.from_at[1], f"{at}.from.y")
        _attachment_number(item.from_rotation, f"{at}.from.rotation")
        to_x = _attachment_number(item.to_at[0], f"{at}.to.x")
        to_y = _attachment_number(item.to_at[1], f"{at}.to.y")
        if item.action == "keep":
            if abs(to_x - from_x) > 1e-6 or abs(to_y - from_y) > 1e-6:
                raise ChangePlanError(
                    f"{at}.action is 'keep' but its to point ({to_x:g}, {to_y:g}) "
                    f"is not its from point ({from_x:g}, {from_y:g}) — keep means "
                    "the attachment stays exactly where the plan measured it"
                )
        elif item.action == "move-to":
            # 700AB: the target is the agent's own point, so it is judged on
            # its own terms and **not** against the group delta. What it owes:
            # the 5-unit grid, and a real displacement. The row has no target
            # angle at all (`to` is x/y), so a move-to never re-orients.
            for side, value in (("x", to_x), ("y", to_y)):
                if abs(value / _ATTACHMENT_GRID
                       - round(value / _ATTACHMENT_GRID)) > 1e-6:
                    raise ChangePlanError(
                        f"{at}.to.{side} is {value:g}, which is not a multiple "
                        f"of the {_ATTACHMENT_GRID:g}-unit grid — a moved label "
                        "lands on the grid or it does not land at all"
                    )
            if abs(to_x - from_x) <= 1e-6 and abs(to_y - from_y) <= 1e-6:
                raise ChangePlanError(
                    f"{at} is 'move-to' but its to point ({to_x:g}, {to_y:g}) "
                    f"is its from point ({from_x:g}, {from_y:g}) — a row that "
                    "moves nothing is not a move; state the point the label "
                    "must land on"
                )
        else:
            moved_x = to_x - from_x
            moved_y = to_y - from_y
            if abs(moved_x - dx) > 1e-6 or abs(moved_y - dy) > 1e-6:
                raise ChangePlanError(
                    f"{at} moves its attachment by ({moved_x:g}, {moved_y:g}) but "
                    f"target.dx/target.dy ask for ({dx:g}, {dy:g}) — "
                    "move-with-group means the attachment travels exactly with the "
                    "parts, and the row never re-orients"
                )


def _attachment_ops_from(
    change: dict[str, Any],
    wire_ops: Sequence[PlanWireOp],
    dx: float,
    dy: float,
) -> list[PlanAttachmentOp]:
    """Read `change.attachmentOps` — absent or empty is the old 037 plan.

    Presence is decided by the key, not by its value: an **absent** key is the
    037 document (no statement), and an empty list is the same nothing stated
    explicitly. An explicit ``null`` is neither — it is a value, and accepting
    it silently would drop the key on the next dump (the accept-then-drop shape
    the closed schema exists to prevent), so it is refused by name.
    """
    if "attachmentOps" not in change:
        return []
    raw = change.get("attachmentOps")
    if not isinstance(raw, list):
        raise ChangePlanError(
            f"change.attachmentOps must be a list, got {raw!r} — an absent key "
            "means the plan accounts for no attachment, and an explicit null is "
            "a value this reader does not silently drop"
        )
    ops: list[PlanAttachmentOp] = []
    for index, item in enumerate(raw):
        where = f"change.attachmentOps[{index}]"
        if not isinstance(item, dict):
            raise ChangePlanError(f"{where} must be an object, got {item!r}")
        _check_keys(item, _ATTACHMENT_OP_KEYS, where)
        # Required in JSON even though the dataclass defaults to 1: a document is
        # read by a build that may not be this one, so it has to say which row
        # contract it was written against (053U's rule for `attributeMoves`, same
        # reason).
        if "moveVersion" not in item:
            raise ChangePlanError(
                f"{where}.moveVersion is missing — every attachment row states "
                "the contract version it was written against, and this build "
                "reads only 1"
            )
        version = item["moveVersion"]
        if (isinstance(version, bool) or not isinstance(version, int)
                or version not in (1, 2)):
            raise ChangePlanError(
                f"{where}.moveVersion is {version!r}; this build reads the "
                "integers 1 and 2 — a version is a schema number, and "
                "True/2.0 only compare equal to 1 by accident"
            )
        before = item.get("from")
        after = item.get("to")
        rotation = before.get("rotation") if isinstance(before, dict) else None
        ops.append(PlanAttachmentOp(
            primitive_id=_plan_text(
                item.get("primitiveId"), f"{where}.primitiveId"
            ).strip(),
            wire_id=_plan_text(item.get("wireId"), f"{where}.wireId").strip(),
            kind=_plan_text(item.get("kind"), f"{where}.kind").strip(),
            net=_plan_text(item.get("net"), f"{where}.net").strip(),
            action=_plan_text(item.get("action"), f"{where}.action").strip(),
            from_at=_attachment_point(before, f"{where}.from", _ATTACHMENT_FROM_KEYS),
            from_rotation=_attachment_number(rotation, f"{where}.from.rotation"),
            to_at=_attachment_point(after, f"{where}.to", _ATTACHMENT_TO_KEYS),
            move_version=version,
        ))
    _check_attachment_ops(ops, wire_ops, dx, dy, where="change.attachmentOps")
    return ops


def _move_change_from(
    change: dict[str, Any], target: PlanTarget, group: Sequence[str]
) -> PlanChange:
    """Read a `move-block` change: the parts, the wires, and the identity claim.

    Seven invariants, each one a way for the plan to look executable and not be:

    * at least one move, each naming a part **the target names**, its canvas id, a
      **grid-aligned** pose before and a grid-aligned point after, with the
      rotation it had, and a displacement that equals the target's delta;
    * every wire op names a wire and says what it was and what it becomes;
    * the designators are pairwise distinct (one designator, one part);
    * the recorded islands name the moved pins and their mates — a pin is this
      move's (the islands exist to state *its* company), a mate is whoever shared
      the net, which is ordinarily **not** the group: a net that reaches nothing
      else has no company to record, and demanding otherwise would refuse the
      ordinary case;
    * the baseline findings are listed, because "no new findings" cannot be
      judged without them (036's rule, unchanged).
    """
    named = set(group)
    _check_keys(change, _CHANGE_KEYS[MOVE_BLOCK_KIND], "change")
    raw = change.get("moves")
    if not isinstance(raw, list) or not raw:
        raise ChangePlanError(
            f"change.moves must list the parts this plan moves, got {raw!r}"
        )
    moves: list[PlanMove] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ChangePlanError(f"change.moves[{index}] must be an object, got {item!r}")
        _check_keys(item, _MOVE_KEYS, f"change.moves[{index}]")
        version = _move_version_of(item, f"change.moves[{index}]")
        designator = str(item.get("designator") or "").strip()
        if not designator:
            raise ChangePlanError(
                f"change.moves[{index}].designator is empty — a move is named by the part "
                "it moves"
            )
        if designator not in named:
            raise ChangePlanError(
                f"change.moves[{index}].designator is {designator!r}, which is not one of "
                f"the parts target.designators names ({', '.join(group)}) — the plan would "
                "move a part its own target block does not cover (634B-06)"
            )
        if designator in seen:
            raise ChangePlanError(
                f"change.moves lists {designator!r} twice — one designator is one part "
                "(and two entries would fight over where it lands)"
            )
        seen.add(designator)
        primitive_id = _plan_text(
            item.get("primitiveId"), f"change.moves[{index}].primitiveId"
        ).strip()
        if not primitive_id:
            raise ChangePlanError(
                f"change.moves[{index}].primitiveId is empty — the write is by canvas id, "
                "so a move without one cannot say what it will touch"
            )
        before = item.get("from")
        after = item.get("to")
        rotation = (before or {}).get("rotation") if isinstance(before, dict) else None
        if isinstance(rotation, bool) or not isinstance(rotation, (int, float)):
            raise ChangePlanError(
                f"change.moves[{index}].from.rotation must be a number, got {rotation!r} — "
                "it is the pose the plan was built on, and apply re-reads it"
            )
        target_angle: float | None = None
        if version == 1:
            if isinstance(after, dict) and "rotation" in after:
                raise ChangePlanError(
                    f"change.moves[{index}] is moveVersion 1 but states to.rotation — "
                    "a target angle belongs to the v2 row and must be written with "
                    "`moveVersion: 2`; a v1 row is a translation and is read as one"
                )
            to_keys = _MOVE_TO_KEYS
        else:
            if not isinstance(after, dict):
                raise ChangePlanError(
                    f"change.moves[{index}].to must be an object with x, y and rotation, "
                    f"got {after!r}"
                )
            if "mirror" in after:
                raise ChangePlanError(
                    f"change.moves[{index}].to.mirror is not supported — this build "
                    "re-orients a single unmirrored part and claims nothing about a "
                    "mirrored pose"
                )
            if "rotation" not in after:
                raise ChangePlanError(
                    f"change.moves[{index}] is moveVersion 2 but its to block states no "
                    "rotation — the target angle is the whole version 2 claim"
                )
            target_angle = _move_angle(
                after.get("rotation"), f"change.moves[{index}].to.rotation"
            )
            to_keys = _MOVE_TO_KEYS + ("rotation",)
        moves.append(PlanMove(
            designator=designator, primitive_id=primitive_id,
            from_at=_move_point(before, "from", _MOVE_FROM_KEYS), from_rotation=float(rotation),
            to_at=_move_point(after, "to", to_keys),
            move_version=version, to_rotation=target_angle,
        ))
    _check_move_rows(moves, target.x, target.y)
    if any(item.move_version == 2 for item in moves) and len(named) != 1:
        raise ChangePlanError(
            f"a moveVersion 2 rotation names the group {', '.join(sorted(named))} — "
            "this build re-orients exactly one unmirrored part; a multi-part repose "
            "has no measured contract and is refused"
        )
    raw_ops = change.get("wireOps")
    if raw_ops is not None and not isinstance(raw_ops, list):
        raise ChangePlanError(
            f"change.wireOps must be a list, got {raw_ops!r}"
        )
    ops: list[PlanWireOp] = []
    for index, item in enumerate(raw_ops or []):
        if not isinstance(item, dict):
            raise ChangePlanError(f"change.wireOps[{index}] must be an object, got {item!r}")
        _check_keys(item, _WIRE_OP_KEYS, f"change.wireOps[{index}]")
        primitive_id = str(item.get("primitiveId") or "").strip()
        if not primitive_id:
            raise ChangePlanError(
                f"change.wireOps[{index}].primitiveId is empty — the wire this plan takes "
                "off is named by its canvas id (035 §2's rule, same reason)"
            )
        kind = str(item.get("kind") or "").strip()
        if kind != "redraw":
            raise ChangePlanError(
                f"change.wireOps[{index}].kind is {kind!r}; this build redraws wires "
                "(the host does not drag them — measured, `outputs/037_probe.txt`)"
            )
        before = _move_points_list(item.get("pointsBefore"), f"change.wireOps[{index}].pointsBefore")
        after = _move_points_list(item.get("pointsAfter"), f"change.wireOps[{index}].pointsAfter")
        if len(before) < 2 or len(after) < 2:
            raise ChangePlanError(
                f"change.wireOps[{index}] needs at least two points on each side, got "
                f"{len(before)} and {len(after)}"
            )
        ops.append(PlanWireOp(
            primitive_id=primitive_id, kind=kind,
            # 635B-01: this is the name the *page* gave the wire being taken off,
            # and the write hands it straight back to `sch.place_wire`
            # (`cli.py`'s `if item.net: params["net"] = item.net`). Reading it with
            # `str()` invented one for a dict; reading nothing at all was worse —
            # the read-back never looked at it, so a plan could redraw a conductor
            # under a net the page never carried.
            net=_plan_text(item.get("net"), f"change.wireOps[{index}].net"),
            points_before=before, points_after=after,
        ))
    # 700R: read after the wire ops, because every row's `wireId` has to name
    # one of them — the reader and the builder share the invariant check.
    attachments = _attachment_ops_from(change, ops, target.x, target.y)
    if any(item.move_version == 2 for item in moves):
        carried = [
            item for item in attachments
            if item.action not in ("keep", "move-to")
        ]
        if carried:
            raise ChangePlanError(
                "a moveVersion 2 rotation only carries attachments that `keep` — "
                f"{', '.join(item.primitive_id for item in carried)} says "
                "`move-with-group`, and an attachment travelling with a rotating "
                "part is a pose this build has not measured (700V)"
            )
    raw_islands = change.get("islands")
    if not isinstance(raw_islands, list) or not raw_islands:
        raise ChangePlanError(
            "change.islands must record, for every pin of every moved part, the pins it "
            f"shared a net with — that is the netlist-identity claim, got {raw_islands!r}"
        )
    islands: list[PlanIsland] = []
    for index, item in enumerate(raw_islands):
        if not isinstance(item, dict):
            raise ChangePlanError(
                f"change.islands[{index}] must be an object, got {item!r}"
            )
        _check_keys(item, _ISLAND_KEYS, f"change.islands[{index}]")
        pin = str(item.get("pin") or "").strip()
        if not _draw_pin_name(pin, named):
            raise ChangePlanError(
                f"change.islands[{index}].pin is {pin!r}; an island records the company "
                f"of a pin this move covers ({', '.join(group)}) as <designator>.<pin> — "
                "a pin outside the group is a pin the plan never said it would move "
                "(634B-06)"
            )
        mates = item.get("mates")
        if not isinstance(mates, list):
            raise ChangePlanError(
                f"change.islands[{index}].mates must be a list, got {mates!r}"
            )
        # A mate is *whoever shared the net* (`moveblock.plan_islands:546` reads
        # them off the whole live netlist), so the designators here are expected to
        # be outside the group. What is checked is that each one is spelled as a
        # pin: `str()` used to turn `5` into the mate `'5'`, and a list of those
        # compares unequal to the live reading for a reason the reader cannot see.
        for mate_index, mate in enumerate(mates):
            if not isinstance(mate, str) or not mate.strip():
                raise ChangePlanError(
                    f"change.islands[{index}].mates[{mate_index}] must be "
                    f"<designator>.<pin>, got {mate!r} (634B-06)"
                )
            if not _pin_spelling(mate.strip()):
                raise ChangePlanError(
                    f"change.islands[{index}].mates[{mate_index}] is {mate!r}; it must be "
                    "<designator>.<pin> — the apply read-back compares this list against "
                    "the editor's own mate set, verbatim"
                )
        islands.append(PlanIsland(pin=pin, mates=[mate.strip() for mate in mates]))
    baseline = change.get("baselineFindings")
    if not isinstance(baseline, list) or any(not isinstance(item, str) for item in baseline):
        raise ChangePlanError(
            "change.baselineFindings must be a list of the finding signatures the project "
            f"reported when this plan was built, got {baseline!r}"
        )
    return PlanChange(
        kind=MOVE_BLOCK_KIND,
        moves=moves,
        wire_ops=ops,
        attachment_ops=attachments,
        islands=islands,
        baseline_findings=[str(item) for item in baseline],
    )


def _move_points_list(value: Any, where: str) -> list[tuple[float, float]]:
    if not isinstance(value, list):
        raise ChangePlanError(f"{where} must be a list of [x, y] pairs, got {value!r}")
    out: list[tuple[float, float]] = []
    for index, pair in enumerate(value):
        if (
            not isinstance(pair, (list, tuple)) or len(pair) < 2
            or any(isinstance(item, bool) or not isinstance(item, (int, float))
                   for item in pair[:2])
        ):
            raise ChangePlanError(
                f"{where}[{index}] must be [x, y] in canvas units, got {pair!r}"
            )
        out.append((float(pair[0]), float(pair[1])))
    return out


def _insert_target_from(target: dict[str, Any]) -> PlanTarget:
    """Read an `insert-subcircuit` target: the **anchor**, which may be a pin or a net.

    `rc-lowpass` hangs off one pin of one component (the wire that joins that pin
    to its net is what comes off first), so its anchor is ``designator`` +
    ``pin``. `divider` hangs off a **net** — the stub the divider taps — because
    there is no component to name: the anchor is ``anchorNet`` plus the vertex the
    plan recorded. Exactly one of the two shapes, and the point is required either
    way: apply re-reads it before writing anything.
    """
    _check_keys(target, _TARGET_KEYS[INSERT_SUBCIRCUIT_KIND], "target")
    anchor = str(target.get("anchor") or "").strip()
    anchor_net = str(target.get("anchorNet") or "").strip()
    pin = str(target.get("pin") or "").strip()
    designator = str(target.get("designator") or "").strip()
    if bool(anchor_net) == bool(designator and pin):
        raise ChangePlanError(
            "an insert-subcircuit target anchors on exactly one thing: either a "
            "component pin (target.designator + target.pin, what rc-lowpass hangs "
            "off) or a net (target.anchorNet, what divider taps) — got "
            f"designator={designator!r} pin={pin!r} anchorNet={anchor_net!r}"
        )
    point = _insert_independent_point([target.get("x"), target.get("y")])
    if point is None:
        raise ChangePlanError(
            "target.x/target.y must be the anchor point in canvas units (the pin's "
            f"coordinates, or the net vertex the plan taps), got "
            f"{target.get('x')!r} / {target.get('y')!r}"
        )
    return PlanTarget(
        designator=designator,
        primitive_id=str(target.get("primitiveId") or ""),
        expected_value=str(target.get("expectedValue") or ""),
        pin=pin,
        anchor=anchor or designator,
        anchor_net=anchor_net,
        x=point[0],
        y=point[1],
    )


def _insert_change_from(change: dict[str, Any]) -> PlanChange:
    """Read an `insert-subcircuit` change, refusing anything apply cannot execute.

    Five invariants, each with a refusal of its own because each one is a way for
    the plan to *look* executable and not be:

    * the template is one this build has;
    * every part states its designator, its recipe (lcsc **and** value) and where
      it lands, and no two parts share a number;
    * every connection names one of those parts, a pin, a net, and a kind from
      :data:`INSERT_CONNECTION_KINDS` — a wire also says where it ends, either at
      a recorded point or at another planned part's pin;
    * `rc-lowpass` has exactly one attachment and a non-empty ``beforeNet`` (it
      removes a wire); `divider` has neither (it removes nothing);
    * the baseline findings are listed, because apply's "no new findings" check
      has nothing to compare against otherwise.
    """
    _check_keys(change, _CHANGE_KEYS[INSERT_SUBCIRCUIT_KIND], "change")
    template = str(change.get("template") or "").strip()
    if template not in INSERT_TEMPLATES:
        raise ChangePlanError(
            f"change.template is {template!r}; this build inserts "
            f"{', '.join(INSERT_TEMPLATES)} only"
        )
    raw_parts = change.get("parts")
    if not isinstance(raw_parts, list) or not raw_parts:
        raise ChangePlanError(
            f"change.parts must list the parts to place, got {raw_parts!r}"
        )
    parts: list[PlanPart] = []
    seen: set[str] = set()
    for index, item in enumerate(raw_parts):
        if not isinstance(item, dict):
            raise ChangePlanError(
                f"change.parts[{index}] must be an object, got {item!r}"
            )
        _check_keys(item, _INSERT_PART_KEYS, f"change.parts[{index}]")
        designator = str(item.get("designator") or "").strip()
        if not designator:
            raise ChangePlanError(
                f"change.parts[{index}].designator is empty — a template's parts are "
                "planned by number so two runs land the same ones (026/029's rule)"
            )
        if designator in seen:
            raise ChangePlanError(
                f"change.parts lists {designator!r} twice — two parts cannot share a "
                "designator, and one of them would silently not be placed"
            )
        seen.add(designator)
        lcsc = str(item.get("lcsc") or "").strip()
        if not lcsc:
            raise ChangePlanError(
                f"change.parts[{index}].lcsc is empty — a part with no orderable number "
                "is not a recipe (029 §二.2)"
            )
        value = str(item.get("value") or "").strip()
        if not value:
            raise ChangePlanError(
                f"change.parts[{index}].value is empty — the value is what the read-back "
                "and the human reviewing the plan compare"
            )
        point = _insert_independent_point([item.get("x"), item.get("y")])
        if point is None:
            raise ChangePlanError(
                f"change.parts[{index}].x/.y must be the landing point in canvas units, "
                f"got {item.get('x')!r} / {item.get('y')!r} — apply places the part there "
                "and the read-back checks it is still there"
            )
        parts.append(PlanPart(
            lcsc=lcsc, value=value, footprint=str(item.get("footprint") or ""),
            designator=designator, role=str(item.get("role") or ""),
            x=point[0], y=point[1],
            # 634B-11: the pose is part of where the part lands (052 §6's stance,
            # held for every other kind). `int(...)` truncated 90.7 to 90 and
            # parsed "90", so a plan could draw its parts at a pose it did not say.
            rotation=int(_draw_rotation(
                item.get("rotation", 0), f"change.parts[{index}].rotation"
            )),
        ))
    raw = change.get("connections")
    if not isinstance(raw, list) or not raw:
        raise ChangePlanError(
            f"change.connections must list the wires the template draws, got {raw!r}"
        )
    connections: list[PlanConnection] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ChangePlanError(
                f"change.connections[{index}] must be an object, got {item!r}"
            )
        _check_keys(
            item,
            _CONNECTION_KEYS[INSERT_SUBCIRCUIT_KIND],
            f"change.connections[{index}]",
        )
        designator = str(item.get("designator") or "").strip()
        if designator not in seen:
            raise ChangePlanError(
                f"change.connections[{index}].designator is {designator!r}, which is not "
                f"one of the parts this plan places ({', '.join(sorted(seen))}) — a "
                "connection to a part nobody planned is a connection to nothing"
            )
        pin = _plan_text(item.get("pin"), f"change.connections[{index}].pin", numbers=True).strip()
        net = _plan_text(item.get("net"), f"change.connections[{index}].net").strip()
        if not pin or not net:
            raise ChangePlanError(
                f"change.connections[{index}] needs both pin and net, got {item!r}"
            )
        kind = item.get("kind")
        if kind not in INSERT_CONNECTION_KINDS:
            raise ChangePlanError(
                f"change.connections[{index}].kind must be one of "
                f"{', '.join(INSERT_CONNECTION_KINDS)}, got {kind!r} — 本机 "
                "`sch.place_netlabel` 不可用（SKILL 坑 9），label 不作为连接手段"
            )
        point = _insert_independent_point(item.get("to"))
        to_pin = str(item.get("toPin") or "").strip()
        if kind == CONNECTION_WIRE:
            if point is None and not to_pin:
                raise ChangePlanError(
                    f"change.connections[{index}] is a wire with neither `to` (a point) "
                    "nor `toPin` (another planned part's pin) — where the wire ends is "
                    "the one thing apply cannot decide for itself"
                )
            if point is not None and to_pin:
                raise ChangePlanError(
                    f"change.connections[{index}] says both `to` and `toPin`; a wire has "
                    "one far end"
                )
            if to_pin:
                target_part, _, target_pin = to_pin.partition(".")
                if target_part not in seen or not target_pin:
                    raise ChangePlanError(
                        f"change.connections[{index}].toPin is {to_pin!r}, which does not "
                        f"name a pin of a planned part ({', '.join(sorted(seen))})"
                    )
                # 634B-08: 2051 above refuses "to and toPin both", because a wire
                # has one far end. A far end *equal to the near end* is not another
                # end either — it is a zero-length wire, which this host does not
                # draw (029-c measured that even a diagonal never returns).
                if (target_part, target_pin) == (designator, pin):
                    raise ChangePlanError(
                        f"change.connections[{index}].toPin is {to_pin!r}, the same pin "
                        "this connection starts from — one far end that is the near end "
                        "is a zero-length wire, not a connection (634B-08)"
                    )
        elif point is not None or to_pin:
            raise ChangePlanError(
                f"change.connections[{index}] is a {kind} connection with a far-end "
                "point; a rail flag is placed on the part's own pin (029-d)"
            )
        connections.append(PlanConnection(
            designator=designator, pin=pin, net=net, kind=str(kind),
            detail=str(item.get("detail") or ""), to=point, to_pin=to_pin,
        ))
    covered = {item.designator for item in connections}
    unconnected = sorted(seen - covered)
    if unconnected:
        raise ChangePlanError(
            f"change.parts lists {', '.join(unconnected)} but no connection mentions "
            "them — a part placed and left unconnected is the half-done state this "
            "kind exists to prevent"
        )
    before_net = str(change.get("beforeNet") or "").strip()
    attachment = _insert_attachment_from(change)
    if template == TEMPLATE_RC_LOWPASS:
        if attachment is None:
            raise ChangePlanError(
                "an rc-lowpass plan must name the attachment it removes "
                "(change.attachment) — the anchor pin is wired to its net by definition, "
                "and inserting the series resistor means taking that wire off first"
            )
        if not before_net:
            raise ChangePlanError(
                "an rc-lowpass plan must state change.beforeNet — the net the anchor pin "
                "is on today, which the series resistor's far side goes back to"
            )
    else:
        if attachment is not None:
            raise ChangePlanError(
                "a divider plan removes nothing, so it must not carry "
                "change.attachment — a plan that says it will delete something the "
                "template never removes is not what it claims to be"
            )
        if before_net:
            raise ChangePlanError(
                "a divider plan must leave change.beforeNet empty — nothing is being "
                f"disconnected, got {before_net!r}"
            )
    baseline = change.get("baselineFindings")
    if not isinstance(baseline, list) or any(not isinstance(item, str) for item in baseline):
        raise ChangePlanError(
            "change.baselineFindings must be a list of the finding signatures the "
            "project reported when this plan was built — apply re-runs every rule "
            "afterwards and refuses to save when the set grew, which it cannot do "
            f"without a baseline, got {baseline!r}"
        )
    return PlanChange(
        kind=INSERT_SUBCIRCUIT_KIND,
        template=template,
        parts=parts,
        connections=connections,
        before_net=before_net,
        attachment=attachment,
        baseline_findings=[str(item) for item in baseline],
    )


def _insert_attachment_from(change: dict[str, Any]) -> PlanAttachment | None:
    """The attachment an `insert-subcircuit` removes, if it declares one."""
    raw = change.get("attachment")
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ChangePlanError(
            f"change.attachment must be an object, got {type(raw).__name__}"
        )
    _check_keys(raw, _ATTACHMENT_KEYS, "change.attachment")
    kind = raw.get("kind")
    if kind not in ATTACHMENT_KINDS:
        raise ChangePlanError(
            f"change.attachment.kind must be one of {', '.join(ATTACHMENT_KINDS)}, "
            f"got {kind!r}"
        )
    primitive_id = str(raw.get("primitiveId") or "").strip()
    if not primitive_id:
        raise ChangePlanError(
            "change.attachment.primitiveId is empty — the removal is by canvas id, so a "
            "plan without one cannot say what it will delete (035 §2)"
        )
    point = _insert_independent_point(raw.get("at"))
    if point is None:
        raise ChangePlanError(
            f"change.attachment.at must be the coordinate that proves the attachment "
            f"lands on the pin, got {raw.get('at')!r}"
        )
    return PlanAttachment(
        kind=str(kind), primitive_id=primitive_id,
        detail=str(raw.get("detail") or ""), at=point,
    )


# ------------------------------------------------------- draw-module (054)

#: The floors of a compiled drawing, in canvas units. A wire may not be shorter
#: than this and a part may not be closer than this to a page point that is not
#: its own — the same 5-unit lattice the compiler routes on and 029's landing
#: ladder enforces (`engines.addcomponent.LANDING_GRID`). Read from here by the
#: CLI/apply side as well, so the number cannot live in two places and drift.
DRAW_GRID = 5.0


def _draw_source_from(
    source: dict[str, Any], target: dict[str, Any], digest: str
) -> PlanSource:
    """A draw plan's source block: the shared shape, with the page from ``target``.

    The page a drawing lands on is written in ``target.pageUuid`` (it is not "the
    file the plan was built from" — there is no such file for a compiled
    drawing), so it is read from there into :attr:`PlanSource.page_uuid`, which is
    where the guard code of every kind reads it. Reading it twice — once here and
    once in `_draw_target_from` — is deliberate: the guard is too important to be
    a field a later refactor can move without noticing.
    """
    read = _source_from(source, digest)
    read.page_uuid = (
        _plan_text(target.get("pageUuid"), "target.pageUuid") or read.page_uuid
    ).strip()
    return read


def _draw_target_from(target: dict[str, Any]) -> PlanTarget:
    """A draw plan's target: the module it draws (there is no single component)."""
    _check_keys(target, _TARGET_KEYS[DRAW_MODULE_KIND], "target")
    return PlanTarget(
        primitive_id=str(target.get("primitiveId") or ""),
        expected_value=str(target.get("expectedValue") or ""),
        module=str(target.get("module") or ""),
    )


def _draw_change_from(change: dict[str, Any]) -> PlanChange:
    """Read a `draw-module` change, refusing anything apply cannot execute.

    The invariants, each with its own refusal because each one is a way for the
    plan to *look* executable and not be:

    * the three digests are real sha256s and the profile table is a list of
      ``[symbolRef, geometryHash]`` pairs — the guards 054 §四.1 names;
    * at least one part, each naming a spec id, a designator, a recipe (lcsc with
      a value), a library symbol **with its geometry hash**, a landing point and
      its expected pins as offsets; no two share a designator, and no two spec
      ids collide;
    * a part may state the attribute key its value is written into
      (``valueKey``, 055 G2) — absent means it claims no write, which is not an
      error, because the write is a claim the plan makes rather than a rule apply
      invents;
    * every wire has at least two points, no repeated consecutive point, and each
      consecutive pair is axis-aligned (the orthogonal routing discipline 029-c
      measured the hard way: a diagonal `sch.place_wire` never returns);
    * every flag names a rail net and one of the two connector kinds, and the
      net/kind pair is internally consistent (``GND`` is not a ``Power`` flag);
    * the islands are pins of these parts (a netlist expectation about a pin the
      plan does not place would be unchecked in both directions).
    """
    _check_keys(change, _CHANGE_KEYS[DRAW_MODULE_KIND], "change")
    candidate = change.get("candidate", 0)
    if isinstance(candidate, bool) or not isinstance(candidate, int) or candidate < 0:
        raise ChangePlanError(
            f"change.candidate must be a non-negative integer (which compiled "
            f"candidate this is), got {candidate!r}"
        )
    digests = {}
    for key in ("layoutSha256", "circuitSha256", "presentationSha256"):
        value = change.get(key)
        if not isinstance(value, str) or not _SHA256_RE.match(value):
            raise ChangePlanError(
                f"change.{key} must be 64 hex characters (a sha256), got {value!r} — "
                "a drawing without the digests it was compiled from cannot be judged "
                "stale, which is the one guard 054 §四.1 puts before every write"
            )
        digests[key] = value
    profile_hashes = _draw_profile_hashes(change.get("profiles"))
    parts = _draw_parts_from(change.get("parts"), profile_hashes)
    wires = _draw_wires_from(change.get("wires"), parts)
    flags = _draw_flags_from(change.get("flags"), parts, profile_hashes)
    _draw_name_conflicts(wires, flags)
    islands = _draw_islands_from(change.get("islands"), parts)
    baseline = _draw_baseline_from(change.get("baseline"))
    attribute_moves = _draw_attribute_moves_from(change.get("attributeMoves"), parts, wires, flags)
    # 634B-09: every other boolean in this block is checked with `isinstance`;
    # this one was `bool(...)`, and `bool("false")` is True — a plan that says "do
    # not keep the host's numbers" executed with them kept.
    keep_names = change.get("keepNames", False)
    if not isinstance(keep_names, bool):
        raise ChangePlanError(
            f"change.keepNames must be a boolean, got {keep_names!r} — the field says "
            "whether the drawing keeps the designators the host allocated, and a "
            "string is an answer this build would have to guess at (634B-09)"
        )
    return PlanChange(
        kind=DRAW_MODULE_KIND,
        candidate=candidate,
        layout_sha256=digests["layoutSha256"],
        circuit_sha256=digests["circuitSha256"],
        presentation_sha256=digests["presentationSha256"],
        profile_hashes=profile_hashes,
        draw_parts=parts,
        draw_wires=wires,
        draw_flags=flags,
        islands=islands,
        draw_baseline=baseline,
        draw_downgrades=_string_list(change, "downgrades"),
        draw_notes=_string_list(change, "notes"),
        baseline_findings=_string_list(change, "baselineFindings"),
        draw_keep_names=keep_names,
        attribute_moves=attribute_moves,
    )


#: The only keys an `attributeMoves` row may carry (053R).
_ATTRIBUTE_MOVE_KEYS = frozenset({"moveVersion", "owner", "role", "to"})
#: The only keys `to` may carry — the same closed surface as `sch.move_attribute`.
#: Version 1 (053R) is pose only; 053U's version 2 adds `valueVisible`, and only
#: for a wire's `net` row.
_ATTRIBUTE_TO_KEYS = frozenset({"x", "y", "rotation", "alignMode"})
_ATTRIBUTE_TO_KEYS_V2 = _ATTRIBUTE_TO_KEYS | {"valueVisible"}
#: The row versions this build reads. A version it does not know is refused, not
#: guessed at: `to`'s surface differs per version, so half-reading one would be a
#: contract nobody stated.
_ATTRIBUTE_MOVE_VERSIONS = frozenset({1, 2})
#: `role` per owner kind: a part's reference/value, a wire or flag's net.
_ATTRIBUTE_ROLES = {
    "part": frozenset({"reference", "value"}),
    "wire": frozenset({"net"}),
    "flag": frozenset({"net"}),
}


def _draw_attribute_moves_from(
    value: Any, parts: Sequence[PlanDrawPart], wires: Sequence[PlanDrawWire],
    flags: Sequence[PlanDrawFlag] | None = None,
) -> list[PlanAttributeMove]:
    """Read `attributeMoves` (053R) — absent means none, anything odd is refused.

    The list is optional and **absent** when the plan asks for no move; that is
    what keeps every plan written before this batch byte-identical. When it is
    present every row is checked for the reasons the shared contract gives: the
    owner must be a part this plan places or a wire of this plan's `draw_wires`
    (an arbitrary `primitiveId` cannot be named), `role` must belong to that
    owner kind, and `to` is the closed pose surface — no `key`, `value`,
    font, colour or extra key can be smuggled in, because every row is rejected
    by name rather than forwarded to the host. 053U adds `moveVersion: 2`, whose
    only extra member is `to.valueVisible` and only on a wire's `net` row: a
    second copy of a net name can be hidden without clearing the wire's net or
    touching any part's visibility.
    """
    if value is None:
        return []
    if not isinstance(value, list):
        raise ChangePlanError(
            f"change.attributeMoves must be a list of moves, got {type(value).__name__}"
        )
    spec_ids = {part.spec_id for part in parts}
    moves: list[PlanAttributeMove] = []
    for index, item in enumerate(value):
        spot = f"change.attributeMoves[{index}]"
        if not isinstance(item, dict):
            raise ChangePlanError(
                f"{spot} must be an object, got {type(item).__name__}"
            )
        extra = sorted(set(item) - _ATTRIBUTE_MOVE_KEYS)
        if extra:
            raise ChangePlanError(
                f"{spot} carries {', '.join(extra)} — a move states moveVersion/owner/"
                "role/to only; key/value/visibility/font/colour and any primitiveId "
                "are not writable through this plan"
            )
        if "moveVersion" not in item:
            raise ChangePlanError(
                f"{spot} has no moveVersion — every row states its version "
                f"({', '.join(str(number) for number in sorted(_ATTRIBUTE_MOVE_VERSIONS))}); "
                "only a plan built in code defaults to 1"
            )
        version = item["moveVersion"]
        if (
            isinstance(version, bool)
            or not isinstance(version, int)
            or version not in _ATTRIBUTE_MOVE_VERSIONS
        ):
            raise ChangePlanError(
                f"{spot}.moveVersion is {version!r}, this build reads "
                f"{', '.join(str(number) for number in sorted(_ATTRIBUTE_MOVE_VERSIONS))}"
            )
        owner = item.get("owner")
        if not isinstance(owner, dict):
            raise ChangePlanError(f"{spot}.owner must be an object")
        kind = owner.get("kind")
        role = item.get("role")
        if kind == "part":
            extra = sorted(set(owner) - {"kind", "specId"})
            if extra:
                raise ChangePlanError(
                    f"{spot}.owner carries {', '.join(extra)} — a part owner is "
                    "kind/specId only"
                )
            spec_id = owner.get("specId")
            if not isinstance(spec_id, str) or not spec_id:
                raise ChangePlanError(f"{spot}.owner.specId must be a non-empty string")
            if spec_id not in spec_ids:
                raise ChangePlanError(
                    f"{spot}.owner.specId is {spec_id!r}, which this plan does not "
                    f"place (places: {', '.join(sorted(spec_ids)) or 'nothing'})"
                )
            if role not in _ATTRIBUTE_ROLES["part"]:
                raise ChangePlanError(
                    f"{spot}.role is {role!r}; a part owner moves 'reference' or 'value'"
                )
        elif kind == "wire":
            extra = sorted(set(owner) - {"kind", "index"})
            if extra:
                raise ChangePlanError(
                    f"{spot}.owner carries {', '.join(extra)} — a wire owner is "
                    "kind/index only"
                )
            wire_index = owner.get("index")
            if isinstance(wire_index, bool) or not isinstance(wire_index, int):
                raise ChangePlanError(f"{spot}.owner.index must be an integer")
            if wire_index < 0 or wire_index >= len(wires):
                raise ChangePlanError(
                    f"{spot}.owner.index is {wire_index}, outside this plan's "
                    f"{len(wires)} wire(s)"
                )
            if role not in _ATTRIBUTE_ROLES["wire"]:
                raise ChangePlanError(
                    f"{spot}.role is {role!r}; a wire owner moves 'net'"
                )
        elif kind == "flag":
            extra = sorted(set(owner) - {"kind", "index"})
            if extra:
                raise ChangePlanError(
                    f"{spot}.owner carries {', '.join(extra)} — a flag owner is "
                    "kind/index only"
                )
            flag_index = owner.get("index")
            if isinstance(flag_index, bool) or not isinstance(flag_index, int):
                raise ChangePlanError(f"{spot}.owner.index must be an integer")
            if flag_index < 0 or (flags is not None and flag_index >= len(flags)):
                raise ChangePlanError(
                    f"{spot}.owner.index is {flag_index}, outside this plan's "
                    + (
                        f"{len(flags)} flag(s)"
                        if flags is not None else "non-negative flag range"
                    )
                )
            if role not in _ATTRIBUTE_ROLES["flag"]:
                raise ChangePlanError(
                    f"{spot}.role is {role!r}; a flag owner moves 'net'"
                )
            if version != 1:
                raise ChangePlanError(
                    f"{spot}.moveVersion is {version}; a flag owner moves pose only "
                    "under moveVersion 1 (moveVersion 2 is wire/'net' only)"
                )
        else:
            raise ChangePlanError(
                f"{spot}.owner.kind is {kind!r}; a move names 'part', 'wire' or 'flag'"
            )
        to = item.get("to")
        allowed_to = _ATTRIBUTE_TO_KEYS_V2 if version == 2 else _ATTRIBUTE_TO_KEYS
        if not isinstance(to, dict) or not to:
            raise ChangePlanError(
                f"{spot}.to must be an object with at least one of "
                f"{', '.join(sorted(allowed_to))}"
            )
        extra = sorted(set(to) - allowed_to)
        if extra:
            if "valueVisible" in extra and version != 2:
                raise ChangePlanError(
                    f"{spot}.to carries valueVisible; a visibility write needs "
                    "moveVersion 2 — version 1 is pose only (053U)"
                )
            raise ChangePlanError(
                f"{spot}.to carries {', '.join(extra)}; only "
                f"{', '.join(sorted(allowed_to))} may be written by version {version}"
            )
        pose: dict[str, float | int] = {}
        visible: bool | None = None
        for key, raw in to.items():
            if key == "valueVisible":
                if not isinstance(raw, bool):
                    raise ChangePlanError(
                        f"{spot}.to.valueVisible is {raw!r}; it must be a boolean"
                    )
                if kind != "wire" or role != "net":
                    raise ChangePlanError(
                        f"{spot}.to.valueVisible is wire/'net' only; this row is "
                        f"{kind}/{role!r} — a part's visibility belongs to 532's "
                        "contract, not to an attribute move"
                    )
                visible = raw
                continue
            if key == "alignMode":
                if isinstance(raw, bool) or not isinstance(raw, int) or not 1 <= raw <= 9:
                    raise ChangePlanError(
                        f"{spot}.to.alignMode is {raw!r}; expected an "
                        "ESCH_PrimitiveTextAlignMode value (1..9)"
                    )
                pose["align_mode"] = raw
                continue
            if isinstance(raw, bool) or not isinstance(raw, (int, float)):
                raise ChangePlanError(
                    f"{spot}.to.{key} must be a finite number, got {raw!r}"
                )
            number = float(raw)
            if not math.isfinite(number):
                raise ChangePlanError(f"{spot}.to.{key} must be finite, got {raw!r}")
            pose[key] = number
        if kind == "part":
            moves.append(
                PlanAttributeMove(
                    owner_kind="part", spec_id=spec_id, role=role,
                    move_version=version, value_visible=visible, **pose
                )
            )
        elif kind == "flag":
            moves.append(
                PlanAttributeMove(
                    owner_kind="flag",
                    flag_index=flag_index,
                    role=role,
                    move_version=version,
                    value_visible=visible,
                    **pose,
                )
            )
        else:
            moves.append(
                PlanAttributeMove(
                    owner_kind="wire",
                    wire_index=wire_index,
                    role=role,
                    move_version=version,
                    value_visible=visible,
                    **pose,
                )
            )
    return moves


def _draw_name_conflicts(
    wires: Sequence[PlanDrawWire], flags: Sequence[PlanDrawFlag]
) -> None:
    """A flag standing on a wire has to carry that wire's net (143 F5).

    The plan-level half of the same rule `drawapply.net_name_problems` applies to a
    `LayoutPlan`. Both statements are about the same canvas and apply writes both
    of them: the flag's kind and net go to `sch.place_power` (029-d measured that
    the flag is what the editor's netlist carries for that node) and the wire's net
    goes to `sch.place_wire` (029-b: a wire's net *is* its name on the canvas). So a
    flag anchored on a wire of another name is one conductor claimed twice — which
    is exactly the shape a hand-written plan can have, and the shape no judge reads
    (`readability` derives names from declarations only, 052 sec.4; `check_grammar`
    does not read either string).

    Measured against every draw-module plan document this repo has recorded (37 of
    them, 367 wires, 130 flags, 2026-10-10): **zero** conflicts, so this refuses
    hand-edited documents and not compiler output. A flag on a *pin* (``onPin``) is
    not judged here: the pin's net is not stated in the plan, and the live netlist
    read-back is the leg that decides it.
    """
    for index, flag in enumerate(flags):
        for wire in wires:
            if len(wire.points) < 2 or wire.net == flag.net:
                continue
            if any((flag.x, flag.y) == (point[0], point[1]) for point in wire.points):
                raise ChangePlanError(
                    f"change.flags[{index}] places a {flag.kind} flag named {flag.net!r} "
                    f"at ({flag.x:g}, {flag.y:g}), which is an endpoint of a wire "
                    f"carrying net {wire.net!r} — the flag names the node it stands on "
                    "(029-d) and the wire's net names it too (029-b), so one of the two "
                    "would land as a net this drawing did not declare"
                )


def _draw_profile_hashes(value: Any) -> list[tuple[str, str]]:
    """The library geometry table: ``[symbolRef, geometryHash]`` pairs, sorted."""
    if not isinstance(value, list) or not value:
        raise ChangePlanError(
            "change.profiles must list the library symbols this drawing needs as "
            f"{{symbolRef, geometryHash}}, got {value!r}"
        )
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise ChangePlanError(
                f"change.profiles[{index}] must be an object, got {item!r}"
            )
        _check_keys(item, _PROFILE_KEYS, f"change.profiles[{index}]")
        ref = str(item.get("symbolRef") or "").strip()
        digest = item.get("geometryHash")
        if not ref:
            raise ChangePlanError(f"change.profiles[{index}].symbolRef is empty")
        if ref in seen:
            raise ChangePlanError(
                f"change.profiles lists {ref!r} twice — one symbol has one geometry"
            )
        if not isinstance(digest, str) or not _SHA256_RE.match(digest):
            raise ChangePlanError(
                f"change.profiles[{index}].geometryHash must be 64 hex characters "
                f"(the SymbolProfile's geometry hash), got {digest!r}"
            )
        seen.add(ref)
        out.append((ref, digest))
    return sorted(out)


def _draw_parts_from(value: Any, profile_hashes: list[tuple[str, str]]) -> list[PlanDrawPart]:
    if not isinstance(value, list) or not value:
        raise ChangePlanError(
            f"change.parts must list the parts this drawing places, got {value!r} — a "
            "drawing with no parts is not a compilation of any circuit"
        )
    known = {ref: digest for ref, digest in profile_hashes}
    out: list[PlanDrawPart] = []
    designators: set[str] = set()
    spec_ids: set[str] = set()
    for index, item in enumerate(value):
        spot = f"change.parts[{index}]"
        if not isinstance(item, dict):
            raise ChangePlanError(f"{spot} must be an object, got {item!r}")
        _check_keys(item, _DRAW_PART_KEYS, spot)
        spec_id = _plan_text(item.get("specId"), f"change.parts[{index}].specId").strip()
        designator = str(item.get("designator") or "").strip()
        if not spec_id:
            raise ChangePlanError(
                f"{spot}.specId is empty — the plan has to say which designed part "
                "this is when the designator differs from the spec's own id"
            )
        if spec_id in spec_ids:
            raise ChangePlanError(f"{spot}.specId is {spec_id!r}, already placed")
        spec_ids.add(spec_id)
        if not designator:
            raise ChangePlanError(
                f"{spot}.designator is empty — a compiled drawing allocates numbers "
                "when it lands (053/036b), and the postconditions name them"
            )
        if designator in designators:
            raise ChangePlanError(
                f"{spot}.designator is {designator!r}, already used — two parts cannot "
                "share a number, and one of them would silently not be placed"
            )
        designators.add(designator)
        lcsc = str(item.get("lcsc") or "").strip()
        device_uuid = _draw_identity(item.get("deviceUuid"), spot, "deviceUuid")
        library_uuid = _draw_identity(item.get("libraryUuid"), spot, "libraryUuid")
        if bool(device_uuid) != bool(library_uuid):
            half = "deviceUuid without libraryUuid" if device_uuid else (
                "libraryUuid without deviceUuid"
            )
            raise ChangePlanError(
                f"{spot} states "
                + half
                + " — the pair is one identity (`sch.place_component` needs both: a "
                "device uuid belongs to exactly one library, and the connector never "
                "guesses the second half)"
            )
        if not lcsc and not (device_uuid and library_uuid):
            raise ChangePlanError(
                f"{spot}.lcsc is empty — a compiled drawing places library devices, and "
                "`sch.place_component` needs the orderable number (029 §二.2; an "
                "unverified part is never placed silently). A part with no Supplier "
                "Part must state its verified `deviceUuid`+`libraryUuid` pair instead"
            )
        value = str(item.get("value") or "").strip()
        if not value:
            raise ChangePlanError(
                f"{spot}.value is empty — the value is what the read-back and the human "
                "reviewing the plan compare"
            )
        ref = str(item.get("symbolRef") or "").strip()
        if not ref:
            raise ChangePlanError(f"{spot}.symbolRef is empty — which library symbol?")
        if ref not in known:
            raise ChangePlanError(
                f"{spot}.symbolRef is {ref!r}, which change.profiles does not describe "
                f"(it holds {', '.join(sorted(known))}) — a part drawn with a symbol the "
                "plan has no geometry for cannot be checked after placement"
            )
        digest = item.get("symbolHash")
        if not isinstance(digest, str) or not _SHA256_RE.match(digest):
            raise ChangePlanError(
                f"{spot}.symbolHash must be 64 hex characters (the SymbolProfile's "
                f"geometry hash), got {digest!r}"
            )
        if digest != known[ref]:
            raise ChangePlanError(
                f"{spot}.symbolHash is {digest!r} but change.profiles says {ref!r} hashes "
                f"to {known[ref]!r} — the same drawing cannot be built from two "
                "geometries, and a part placed against the wrong one puts every pin "
                "somewhere nobody checked"
            )
        point = _insert_independent_point([item.get("x"), item.get("y")])
        if point is None:
            raise ChangePlanError(
                f"{spot}.x/.y must be the landing point in canvas units, got "
                f"{item.get('x')!r} / {item.get('y')!r}"
            )
        rotation = _draw_rotation(item.get("rotation", 0), f"{spot}.rotation")
        mirror = item.get("mirror", False)
        if not isinstance(mirror, bool):
            raise ChangePlanError(f"{spot}.mirror must be a boolean, got {mirror!r}")
        pins = _draw_pins_from(item.get("pins"), spot)
        value_visible = item.get("valueVisible", True)
        if not isinstance(value_visible, bool):
            raise ChangePlanError(
                f"{spot}.valueVisible must be a boolean, got {value_visible!r} — it is "
                "the plan's statement that the host must not print this part's value "
                "row (S-21's way out of a collision), and apply writes it verbatim"
            )
        out.append(PlanDrawPart(
            spec_id=spec_id,
            designator=designator,
            prefix=str(item.get("prefix") or "").strip(),
            lcsc=lcsc,
            device_uuid=device_uuid,
            library_uuid=library_uuid,
            mpn=str(item.get("mpn") or "").strip(),
            value=value,
            value_key=_draw_value_key(item.get("valueKey"), spot),
            value_visible=value_visible,
            footprint=str(item.get("footprint") or ""),
            symbol_ref=ref,
            symbol_hash=digest,
            x=point[0],
            y=point[1],
            rotation=rotation,
            mirror=mirror,
            pins=pins,
        ))
    return out


def _draw_identity(value: Any, spot: str, field: str) -> str:
    """One half of a part's library device identity (``deviceUuid``/``libraryUuid``).

    Absent (``None``) or an empty string means the plan states no half — the old
    document's shape, and the serializer will omit both keys again. Anything else
    must be a non-empty string: a number, a list or a dict in that slot is a
    document whose identity cannot be compared with the page's own
    ``Component.uuid``/``libraryUuid``, and skipping it silently would place a
    part nobody can check.
    """
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ChangePlanError(
            f"{spot}.{field} must be a string (the library uuid "
            f"`sch.place_component` takes), got {value!r}"
        )
    return value.strip()


def _draw_value_key(value: Any, spot: str) -> str:
    """``item.valueKey`` — which attribute key this part's value is written into.

    Absent or empty means the plan claims no write (a pre-055 plan, or a
    hand-written one), and apply then only compares the value it reads; a stated
    key must be a non-empty string, because "write into a key called ''" is not
    an instruction the editor's channel can carry out.
    """
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ChangePlanError(
            f"{spot}.valueKey must be the attribute key the part's value is written "
            f"into (a string), got {value!r}"
        )
    return value.strip()


def _draw_pins_from(value: Any, spot: str) -> list[PlanDrawPin]:
    """A part's expected pin geometry, as posed offsets from its origin."""
    if value is None:
        raise ChangePlanError(
            f"{spot}.pins is missing — the placement read-back compares the editor's "
            "pin coordinates against exactly these offsets, and a part with no expected "
            "pins is a part whose landing cannot be verified (054 §一 protection 3)"
        )
    if not isinstance(value, list):
        raise ChangePlanError(f"{spot}.pins must be a list, got {value!r}")
    if not value:
        # 634B-03: 054 §一 protection 3 *is* "compare the editor's pins against these
        # offsets". An empty list is not a smaller version of that check — it is the
        # check passing for every pin, which is why it is refused rather than read.
        raise ChangePlanError(
            f"{spot}.pins is empty — the placement read-back compares the editor's "
            "pin coordinates against exactly these offsets, and a part with no "
            "expected pins is a part whose landing cannot be verified (054 §一 "
            "protection 3)"
        )
    out: list[PlanDrawPin] = []
    seen: set[str] = set()
    for index, item in enumerate(value):
        where = f"{spot}.pins[{index}]"
        if not isinstance(item, dict):
            raise ChangePlanError(f"{where} must be an object, got {item!r}")
        _check_keys(item, _DRAW_PIN_KEYS, where)
        number = str(item.get("number") or "").strip()
        if not number:
            raise ChangePlanError(f"{where}.number is empty")
        if number in seen:
            raise ChangePlanError(f"{where}.number is {number!r}, already listed")
        seen.add(number)
        dx = _draw_number(item.get("dx"), f"{where}.dx")
        dy = _draw_number(item.get("dy"), f"{where}.dy")
        out.append(PlanDrawPin(number=number, dx=dx, dy=dy))
    return out


def _draw_wires_from(value: Any, parts: list[PlanDrawPart]) -> list[PlanDrawWire]:
    if not isinstance(value, list) or not value:
        raise ChangePlanError(
            f"change.wires must list the wiring this drawing needs, got {value!r} — 053's "
            "compiler always produces wiring for a circuit whose obligations are wired"
        )
    out: list[PlanDrawWire] = []
    pin_names = {
        f"{part.spec_id}.{pin.number}" for part in parts for pin in part.pins
    }
    for index, item in enumerate(value):
        spot = f"change.wires[{index}]"
        if not isinstance(item, dict):
            raise ChangePlanError(f"{spot} must be an object, got {item!r}")
        _check_keys(item, _DRAW_WIRE_KEYS, spot)
        net = _plan_text(item.get("net"), f"change.wires[{index}].net").strip()
        if not net:
            raise ChangePlanError(f"{spot}.net is empty — an unnamed wire is not a net")
        raw_points = item.get("points")
        if not isinstance(raw_points, list) or len(raw_points) < 2:
            raise ChangePlanError(
                f"{spot}.points must be at least two [x, y] pairs, got {raw_points!r}"
            )
        points: list[tuple[float, float]] = []
        for point_index, pair in enumerate(raw_points):
            point = _insert_independent_point(pair)
            if point is None:
                raise ChangePlanError(
                    f"{spot}.points[{point_index}] must be [x, y] in canvas units, got "
                    f"{pair!r}"
                )
            points.append(point)
        for point_index in range(1, len(points)):
            if points[point_index] == points[point_index - 1]:
                raise ChangePlanError(
                    f"{spot}.points[{point_index}] repeats the previous point — a "
                    "zero-length segment is not a wire"
                )
            if not _orthogonal(points[point_index - 1], points[point_index]):
                raise ChangePlanError(
                    f"{spot} runs diagonally from {points[point_index - 1]!r} to "
                    f"{points[point_index]!r} — measured on 3.2.186, a diagonal "
                    "`sch.place_wire` never returns (029-c), so a plan that asks for one "
                    "is a plan that hangs"
                )
        from_pin = str(item.get("fromPin") or "").strip()
        if from_pin and from_pin not in pin_names:
            raise ChangePlanError(
                f"{spot}.fromPin is {from_pin!r}, which is not a pin of this plan's "
                f"parts ({', '.join(sorted(pin_names))}) — the read-back resolves that "
                "end through the placed part, so it has to be one"
            )
        out.append(PlanDrawWire(
            net=net, points=points, from_pin=from_pin,
            purpose=str(item.get("purpose") or ""),
        ))
    return out


def _draw_flags_from(
    value: Any,
    parts: list[PlanDrawPart],
    profile_hashes: Sequence[tuple[str, str]] = (),
) -> list[PlanDrawFlag]:
    out: list[PlanDrawFlag] = []
    pin_names = {
        f"{part.spec_id}.{pin.number}" for part in parts for pin in part.pins
    }
    # 635B-03: where each of those pins lands, in canvas units — the same
    # origin-plus-posed-offset arithmetic the placement read-back uses
    # (`drawapply._part_problems`). `onPin` used to be prose: it went into the
    # purpose text and nothing compared it with the point the flag is written at.
    tips = {
        f"{part.spec_id}.{pin.number}": (part.x + pin.dx, part.y + pin.dy)
        for part in parts
        for pin in part.pins
    }
    # 634B-10 / 635B-02: a flag is a library symbol placed on the canvas, so its
    # two identity fields get the same treatment a part's do. The chain is one-way
    # on purpose — see the refusal below: the *builder* allows a flag with no hash
    # (`drawapply.py:1516-1543` checks the table only when the layout has one), and
    # a reader stricter than its writer would refuse documents this tool wrote.
    # `profile_hashes` defaults to the empty table so that a caller which forgets it
    # fails **closed** (every flag that names a symbol is refused) rather than open.
    known = {ref: digest for ref, digest in profile_hashes}
    # 635B-04: the read-back recognises a plan's flag by its point **and** its net
    # (`drawapply._flag_problems`), so two flags that agree on both cannot be told
    # apart — the run would write both, then fail its own canvas leg with "2 flags
    # answer to it", leaving them stacked on the page. Refused before the write.
    placed: set[tuple[str, tuple[float, float]]] = set()
    if value is None:
        return out
    if not isinstance(value, list):
        raise ChangePlanError(f"change.flags must be a list, got {value!r}")
    for index, item in enumerate(value):
        spot = f"change.flags[{index}]"
        if not isinstance(item, dict):
            raise ChangePlanError(f"{spot} must be an object, got {item!r}")
        _check_keys(item, _DRAW_FLAG_KEYS, spot)
        net = str(item.get("net") or "").strip()
        kind = str(item.get("kind") or "").strip()
        if not net:
            raise ChangePlanError(f"{spot}.net is empty")
        if kind not in DRAW_FLAG_KINDS:
            raise ChangePlanError(
                f"{spot}.kind is {kind!r}; this build places "
                f"{', '.join(DRAW_FLAG_KINDS)} flags only (the connector's own "
                "vocabulary for `sch.place_power`)"
            )
        if (kind == DRAW_FLAG_GROUND) != is_ground_net(net):
            raise ChangePlanError(
                f"{spot} places a {kind} flag on net {net!r} — a ground name takes a "
                f"{DRAW_FLAG_GROUND} flag and a supply name takes a {DRAW_FLAG_POWER} "
                "one (029-d measured that the flag's kind is what the editor's netlist "
                "carries, so the wrong one would name the net wrongly on the board)"
            )
        point = _insert_independent_point([item.get("x"), item.get("y")])
        if point is None:
            raise ChangePlanError(
                f"{spot}.x/.y must be the flag's own point in canvas units, got "
                f"{item.get('x')!r} / {item.get('y')!r}"
            )
        on_pin = str(item.get("onPin") or "").strip()
        if on_pin and on_pin not in pin_names:
            raise ChangePlanError(
                f"{spot}.onPin is {on_pin!r}, which is not a pin of this plan's parts"
            )
        if on_pin:
            # 635B-03: an empty `onPin` is the ordinary rail flag — 岳's pages put
            # one flag on a rail, not on a pin — so it stays accepted. A *stated*
            # pin is a claim that the flag lands on it, and the write only uses
            # x/y: the builder guarantees the equality (`drawapply.py:1524` derives
            # `on_pin` from a point that is exactly a pin tip), so a plan that
            # states one and lands elsewhere is one the reviewer cannot read.
            expected = tips[on_pin]
            if abs(point[0] - expected[0]) > 1e-6 or abs(point[1] - expected[1]) > 1e-6:
                raise ChangePlanError(
                    f"{spot}.onPin is {on_pin!r}, whose pin lands at "
                    f"({expected[0]:g}, {expected[1]:g}), but the flag is placed at "
                    f"({point[0]:g}, {point[1]:g}) — the write only uses the point, so "
                    "the plan would claim one pin and put the flag somewhere else "
                    "(635B-03)"
                )
        ref = str(item.get("symbolRef") or "").strip()
        raw_hash = item.get("symbolHash")
        digest = "" if raw_hash is None else raw_hash
        if digest != "":
            # The **hash is the claim**, and only it is checked — deliberately, and
            # this was narrowed after a real path proved the first version wrong
            # (`test_180_ground_flag_by_symbol`): a flag whose symbol the plan has
            # no geometry for is a *supported* state for flags, because apply falls
            # back to `sch.place_power` for it, and `drawapply.plan_from_layout`
            # checks the table only when the layout handed it a hash. A reader that
            # refused the ref alone would refuse the fallback the tool itself plans.
            if not isinstance(digest, str) or not _SHA256_RE.match(digest):
                raise ChangePlanError(
                    f"{spot}.symbolHash must be 64 hex characters (the SymbolProfile's "
                    f"geometry hash), got {digest!r}"
                )
            if not ref:
                raise ChangePlanError(
                    f"{spot}.symbolHash is stated but {spot}.symbolRef is empty — a hash "
                    "with no symbol to hash cannot be compared with anything (635B-02)"
                )
            if ref not in known:
                raise ChangePlanError(
                    f"{spot}.symbolHash is stated for a symbol change.profiles does not "
                    f"describe — {ref!r} is not one of "
                    f"{', '.join(sorted(known))}: the flag claims a geometry the plan "
                    "does not carry (634B-10)"
                )
            if digest != known[ref]:
                raise ChangePlanError(
                    f"{spot}.symbolHash is {digest!r} but change.profiles says {ref!r} "
                    f"hashes to {known[ref]!r} — the flag would land as a different glyph "
                    "than the drawing was checked against (635B-02)"
                )
        key = (net, point)
        if key in placed:
            raise ChangePlanError(
                f"{spot} is a second {kind} flag on net {net!r} at the same point "
                f"({point[0]:g}, {point[1]:g}) — the landing recognises a plan's flag by "
                "its point and its net, so two of them there are one flag the plan "
                "cannot tell apart from the other (635B-04)"
            )
        placed.add(key)
        out.append(PlanDrawFlag(
            net=net,
            kind=kind,
            symbol_ref=ref,
            symbol_hash=digest,
            x=point[0],
            y=point[1],
            rotation=_draw_rotation(item.get("rotation", 0), f"{spot}.rotation"),
            on_pin=on_pin,
        ))
    return out


def _draw_islands_from(value: Any, parts: list[PlanDrawPart]) -> list[PlanIsland]:
    """The netlist expectation: for every placed pin, the pins it is one net with."""
    if value is None:
        return []
    if not isinstance(value, list):
        raise ChangePlanError(f"change.islands must be a list, got {value!r}")
    designators = {part.designator for part in parts}
    out: list[PlanIsland] = []
    for index, item in enumerate(value):
        spot = f"change.islands[{index}]"
        if not isinstance(item, dict):
            raise ChangePlanError(f"{spot} must be an object, got {item!r}")
        _check_keys(item, _ISLAND_KEYS, spot)
        pin = str(item.get("pin") or "").strip()
        if not _draw_pin_name(pin, designators):
            raise ChangePlanError(
                f"{spot}.pin is {pin!r}; an island names a pin of a part this plan "
                f"places ({', '.join(sorted(designators))}) as <designator>.<pin>"
            )
        mates = item.get("mates")
        if not isinstance(mates, list) or not mates or not all(
            isinstance(mate, str) and mate.strip() for mate in mates
        ):
            raise ChangePlanError(
                f"{spot}.mates must be a non-empty list of <designator>.<pin>, got "
                f"{mates!r}"
            )
        out.append(PlanIsland(pin=pin, mates=[str(mate).strip() for mate in mates]))
    return out


def _pin_spelling(name: str) -> bool:
    """Is this spelled ``<designator>.<pin>``? *Whose* pin is a separate question."""
    _designator, separator, number = name.partition(".")
    return bool(separator and number)


def _draw_pin_name(name: str, designators: set[str]) -> bool:
    """Is ``name`` a ``<designator>.<pin>`` of one of these parts?"""
    designator, _separator, _number = name.partition(".")
    return _pin_spelling(name) and designator in designators


def _draw_baseline_from(value: Any) -> PlanDrawBaseline:
    if value is None:
        return PlanDrawBaseline()
    if not isinstance(value, dict):
        raise ChangePlanError(
            f"change.baseline must be an object, got {type(value).__name__}"
        )
    _check_keys(value, _BASELINE_KEYS, "change.baseline")
    digest = value.get("digest") or ""
    if digest and (not isinstance(digest, str) or not _SHA256_RE.match(digest)):
        raise ChangePlanError(
            f"change.baseline.digest must be 64 hex characters, got {digest!r}"
        )
    components = value.get("components", [])
    if not isinstance(components, list) or any(
        not isinstance(item, str) for item in components
    ):
        raise ChangePlanError(
            f"change.baseline.components must be a list of designators, got {components!r}"
        )
    # 635B-05: the census this field records is a *set* of designators —
    # `drawapply.canvas_census` reads `sorted(component_origins(...))`, the keys of
    # a dict, so the writer cannot produce a repeat. A document that carries one
    # was edited by hand, and the comparison downstream counts the list
    # (`len()` in `_counts_payload`), which no page can ever match.
    repeated: list[str] = []
    already: set[str] = set()
    for item in components:
        if item in already and item not in repeated:
            repeated.append(item)
        already.add(item)
    if repeated:
        raise ChangePlanError(
            f"change.baseline.components lists {', '.join(repeated)} more than once — "
            "the baseline is a set of designators, and a list that repeats one "
            "describes a page the census cannot describe (635B-05)"
        )
    wire_count = value.get("wireCount", 0)
    netflag_count = value.get("netflagCount", 0)
    netlabel_count = value.get("netlabelCount", 0)
    unnumbered_count = value.get("unnumberedCount", 0)
    pin_count = value.get("pinCount", 0)
    for key, number in (
        ("wireCount", wire_count),
        ("netflagCount", netflag_count),
        # 143d: the counters the census gained. A document written before them
        # simply has no key, and defaults to 0 — which is what an old plan's census
        # could see.
        ("netlabelCount", netlabel_count),
        ("unnumberedCount", unnumbered_count),
        ("pinCount", pin_count),
    ):
        if isinstance(number, bool) or not isinstance(number, int) or number < 0:
            raise ChangePlanError(
                f"change.baseline.{key} must be a non-negative integer, got {number!r}"
            )
    findings_read = value.get("findingsRead", False)
    if not isinstance(findings_read, bool):
        raise ChangePlanError(
            f"change.baseline.findingsRead must be a boolean, got {findings_read!r}"
        )
    return PlanDrawBaseline(
        page_uuid=str(value.get("pageUuid") or "").strip(),
        components=[str(item) for item in components],
        wire_count=int(wire_count),
        netflag_count=int(netflag_count),
        netlabel_count=int(netlabel_count),
        unnumbered_count=int(unnumbered_count),
        pin_count=int(pin_count),
        digest=str(digest),
        findings_read=findings_read,
    )


def _orthogonal(left: tuple[float, float], right: tuple[float, float]) -> bool:
    return left[0] == right[0] or left[1] == right[1]


def _draw_rotation(value: Any, where: str) -> float:
    """One of the finite pose set, and it is a *pose* not a free angle (052 §6)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ChangePlanError(f"{where} must be a number in degrees, got {value!r}")
    number = float(value)
    if number not in POSE_ROTATIONS:
        raise ChangePlanError(
            f"{where} is {value!r}; expected one of "
            f"{', '.join(str(item) for item in POSE_ROTATIONS)} degrees — the finite "
            "legal pose set, and a pose outside it is one no SymbolProfile can allow"
        )
    return number


def _draw_number(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ChangePlanError(f"{where} must be a number, got {value!r}")
    return float(value)


def add_component_plan(
    source: PlanSource,
    *,
    anchor: str,
    designator: str,
    part: PlanPart,
    connections: list[PlanConnection],
    x: float,
    y: float,
    recipe_source: str,
    connection: str = "",
    connection_detail: str = "",
) -> ChangePlan:
    """The second plan shape: a part that does not exist yet (029 §二.2).

    ``designator`` is the *assigned* one (see `PlanTarget`), and the
    preconditions are generated from the same values apply will re-read, so they
    cannot drift: the anchor, the designator pool, the landing spot and the
    recipe are exactly the four things apply checks before it writes anything.

    The expected postcondition states the *range* obligation in as many words
    ("exactly one component and its connections"), because that is the acceptance
    criterion (§一: a difference that is not +1 part +k connections is an
    accident, even when the board looks better).
    """
    if connection and connection not in CONNECTION_KINDS:
        raise ValueError(
            f"connection must be one of {', '.join(CONNECTION_KINDS)}, got {connection!r}"
        )
    if source.page_uuid:
        page_line = f"pageUuid {source.page_uuid} is still the focused page"
    else:
        page_line = (
            "the page the editor has focused is the plan's page (this plan "
            "carries no pageUuid, so there is no page guard to enforce)"
        )
    return ChangePlan(
        source=source,
        target=PlanTarget(
            designator=designator,
            expected_value=part.value,
            anchor=anchor,
            assigned_designator=designator,
            x=float(x),
            y=float(y),
            connection=connection or (connections[0].kind if connections else ""),
            connection_detail=connection_detail
            or (connections[0].detail if connections else ""),
        ),
        change=PlanChange(
            kind=ADD_COMPONENT_KIND,
            part=part,
            connections=list(connections),
            recipe_source=recipe_source,
        ),
        preconditions=[
            page_line,
            f"anchor {anchor} still resolves on the page",
            f"designator {designator} is still unused on the page",
            f"the landing spot ({x:g}, {y:g}) is still unoccupied",
            f"the recipe {part.value!r} ({part.lcsc}) is still the one this plan was built from",
        ],
        expected_postcondition=[
            f"{designator} exists on the page with value {part.value!r}",
            "its pins sit on "
            + "; ".join(
                f"{item.pin}→{item.net} via {item.kind}"
                + (f" to ({item.to[0]:g}, {item.to[1]:g})" if item.to else "")
                for item in connections
            ),
            "the page gained exactly one component and its connections — nothing else moved",
            "target review finding is resolved",
        ],
    )


def move_block_plan(
    source: PlanSource,
    *,
    moves: list[PlanMove],
    wire_ops: list[PlanWireOp],
    islands: list[PlanIsland],
    designators: list[str],
    dx: float,
    dy: float,
    baseline_findings: list[str] | None = None,
    attachment_ops: list[PlanAttachmentOp] | None = None,
    route: str = "",
) -> ChangePlan:
    """The fifth plan shape: a group of parts moves by a delta (037).

    No rule drives this one either, so the plan states what it will do and what
    "done" means:

    * every moved part's **target pose** (and the pose it was measured at — the
      stale judgement);
    * every wire it takes off and draws again, with both shapes;
    * the **netlist identity**: for each pin of each moved part, the pins it
      shared a net with. A move must not change a single connection — that is the
      acceptance's main judgement (037 §一) — and pin sets are the reading that
      survives the editor renaming an auto net (035/036's lesson).

    The preconditions apply re-checks are the poses, the wires' presence and the
    two designator/geometry facts; the postconditions are the target poses, the
    islands, the redrawn wires' endpoints and "no new findings".

    700R adds an optional fourth statement: ``attachment_ops`` names every
    netlabel/netflag that sits on a wire the run takes off and says whether it
    stays put (``keep``) or travels with the group (``move-with-group``). The
    builder enforces the same invariants the JSON reader does
    (:func:`_check_attachment_ops`), so a row refused on load cannot be built
    here either. An empty list is the old plan: no key, no extra prose, and the
    document keeps its exact bytes.
    """
    if not moves:
        raise ValueError("a move-block plan needs at least one move")
    # 700V: the same row contract the JSON reader enforces, run first so a plan
    # built in code cannot state a v2 shape a loaded plan is refused for.
    _check_move_rows(list(moves), float(dx), float(dy))
    for item in moves:
        if item.move_version == 2 and item.to_rotation is not None:
            item.to_rotation = _move_angle(item.to_rotation, "to_rotation")
    if route and route not in PLAN_ROUTES:
        raise ValueError(
            f"route must be one of {', '.join(PLAN_ROUTES)} when stated, "
            f"got {route!r}"
        )
    attachments = list(attachment_ops or [])
    if attachments:
        _check_attachment_ops(
            attachments, wire_ops, float(dx), float(dy), where="attachment_ops"
        )
        if any(item.move_version == 2 for item in moves):
            carried = [
            item for item in attachments
            if item.action not in ("keep", "move-to")
        ]
            if carried:
                raise ChangePlanError(
                    "a moveVersion 2 rotation only carries attachments that `keep` — "
                    f"{', '.join(item.primitive_id for item in carried)} says "
                    "`move-with-group`, and an attachment travelling with a rotating "
                    "part is a pose this build has not measured (700V)"
                )
    if source.page_uuid:
        page_line = f"pageUuid {source.page_uuid} is still the focused page"
    else:
        page_line = (
            "the page the editor has focused is the plan's page (this plan carries "
            "no pageUuid, so there is no page guard to enforce)"
        )
    names = ", ".join(item.designator for item in moves)
    preconditions = [
        page_line,
        f"every part of the group ({names}) is still where the plan measured it",
        "the wires the plan takes off are still on the page",
        f"the landing area {dx:g} right / {dy:g} down of the group is still free",
        "the recipes and designators are still the ones this plan was built from",
    ]
    postconditions = [
        "every part of the group is at its planned point: "
        + "; ".join(
            f"{item.designator} → ({item.to_at[0]:g}, {item.to_at[1]:g})"
            for item in moves
        ),
        f"the netlist is identical: {len(islands)} pin(s) keep exactly the mates they "
        "had (no connection changes)",
        (
            f"the {len(wire_ops)} wire(s) the plan redraws end where the plan says, and "
            "nothing else vanished"
            if wire_ops
            else "no wire changes: the host moved the parts without dragging them"
        ),
        "no rule reports a finding it did not report before",
    ]
    if attachments:
        # Only a plan that accounts for attachments adds these two lines: an
        # empty list must not change the 037 document's prose either.
        preconditions.append(
            f"the {len(attachments)} attachment(s) the plan accounts for are still "
            "on the wires it takes off, at the poses it measured: "
            + ", ".join(
                f"{item.kind} {item.primitive_id} ({item.net!r}) on wire "
                f"{item.wire_id} at ({item.from_at[0]:g}, {item.from_at[1]:g})"
                for item in attachments
            )
        )
        postconditions.append(
            "every attachment is where the plan states: "
            + "; ".join(
                (
                    f"{item.primitive_id} stays at "
                    f"({item.to_at[0]:g}, {item.to_at[1]:g})"
                    if item.action == "keep"
                    else f"{item.primitive_id} moved with the group to "
                    f"({item.to_at[0]:g}, {item.to_at[1]:g})"
                )
                for item in attachments
            )
        )
    reorients = [item for item in moves if item.move_version == 2]
    if reorients:
        # 700V: only a v2 plan states a rotation, so a 037 document keeps every
        # line it had. Both angles are file angles — the convention the compiler
        # and `core.geometry.transform_point` use, not the host API's.
        item = reorients[0]
        preconditions.append(
            f"{item.designator} is still at rotation {item.from_rotation:g}° (file angle)"
            " and its pins are where the plan measured them"
        )
        postconditions.append(
            f"{item.designator} is re-oriented to rotation {item.to_rotation:g}° "
            "(file angle) about its own origin, and its pins and part-owned text "
            "are projected by that quarter turn"
        )
    return ChangePlan(
        source=source,
        target=PlanTarget(
            designator=names,
            x=float(dx),
            y=float(dy),
        ),
        change=PlanChange(
            kind=MOVE_BLOCK_KIND,
            moves=list(moves),
            wire_ops=list(wire_ops),
            attachment_ops=attachments,
            islands=list(islands),
            baseline_findings=list(baseline_findings or []),
        ),
        preconditions=preconditions,
        expected_postcondition=postconditions,
        route=route,
    )


def insert_subcircuit_plan(
    source: PlanSource,
    *,
    template: str,
    parts: list[PlanPart],
    connections: list[PlanConnection],
    anchor: str = "",
    anchor_net: str = "",
    anchor_pin: str = "",
    anchor_at: tuple[float, float] | None = None,
    attachment: PlanAttachment | None = None,
    before_net: str = "",
    baseline_findings: list[str] | None = None,
) -> ChangePlan:
    """The fourth plan shape: a sub-circuit, with its own postconditions (036).

    There is no finding and no rule here, so the plan has to say *for itself*
    what "done" means — and the two lists below are that statement, generated from
    the same values apply will re-read so they cannot drift:

    * ``preconditions`` — the anchor, the thing to remove (if any), the two
      designators and the two landing spots. Apply re-checks every one of them
      against the live page before the first write.
    * ``expected_postcondition`` — the two parts on the page at their spots, the
      new node as **one island** in the editor's own netlist, the old net on the
      resistor's far side, the ground leg on its rail, nothing else moved, and no
      rule reporting anything it did not report before. Apply re-reads all of it
      afterwards, and the *same* function answers "already done" before the writes
      (`engines/subcircuit.postcondition_problems`).
    """
    if template not in INSERT_TEMPLATES:
        raise ValueError(
            f"template must be one of {', '.join(INSERT_TEMPLATES)}, got {template!r}"
        )
    if not parts:
        raise ValueError("an insert-subcircuit plan needs at least one part")
    if source.page_uuid:
        page_line = f"pageUuid {source.page_uuid} is still the focused page"
    else:
        page_line = (
            "the page the editor has focused is the plan's page (this plan "
            "carries no pageUuid, so there is no page guard to enforce)"
        )
    anchor_at = anchor_at or (0.0, 0.0)
    preconditions = [page_line]
    if template == TEMPLATE_RC_LOWPASS:
        preconditions.append(
            f"anchor {anchor} pin{anchor_pin} still resolves on the page"
        )
        preconditions.append(
            f"the anchor pin is still on net {before_net!r}"
        )
        if attachment is not None:
            preconditions.append(
                f"the attachment to remove ({attachment.kind} {attachment.primitive_id}) "
                f"is still on the pin at ({anchor_at[0]:g}, {anchor_at[1]:g})"
            )
    else:
        preconditions.append(
            f"the anchor net {anchor_net!r} still has a vertex at "
            f"({anchor_at[0]:g}, {anchor_at[1]:g})"
        )
    preconditions.append(
        "designators "
        + ", ".join(item.designator for item in parts)
        + " are still unused on the page"
    )
    preconditions.append(
        "the landing spots "
        + ", ".join(f"({float(item.x or 0.0):g}, {float(item.y or 0.0):g})" for item in parts)
        + " are still unoccupied"
    )
    preconditions.append(
        "the recipes "
        + ", ".join(f"{item.designator}={item.value!r} ({item.lcsc})" for item in parts)
        + " are still the ones this plan was built from"
    )
    node_pins = [
        f"{item.designator}.{item.pin}" for item in connections if item.net == "X"
    ]
    ground_pins = [
        f"{item.designator}.{item.pin}" for item in connections if item.net == "GND"
    ]
    far_side = [
        f"{item.designator}.{item.pin}→{item.net}" for item in connections
        if item.net not in ("X", "GND")
    ]
    return ChangePlan(
        source=source,
        target=PlanTarget(
            designator=anchor,
            anchor=anchor or anchor_net,
            anchor_net=anchor_net,
            pin=anchor_pin,
            x=anchor_at[0],
            y=anchor_at[1],
        ),
        change=PlanChange(
            kind=INSERT_SUBCIRCUIT_KIND,
            template=template,
            parts=list(parts),
            connections=list(connections),
            attachment=attachment,
            before_net=before_net,
            baseline_findings=list(baseline_findings or []),
        ),
        preconditions=preconditions,
        expected_postcondition=[
            ", ".join(
                f"{item.designator} ({item.value!r}, {item.lcsc}) at "
                f"({float(item.x or 0.0):g}, {float(item.y or 0.0):g})"
                for item in parts
            )
            + " are on the page",
            f"the new node 'X' is one island in the editor's own netlist: "
            + (", ".join(node_pins) or "(none declared)"),
            *(
                [f"the anchor pin left its old net and " + ", ".join(far_side) + " is on it"]
                if far_side
                else []
            ),
            f"the ground leg ({', '.join(ground_pins) or '(none declared)'}) is on 'GND'",
            "the page gained exactly the planned parts and their wires — nothing else moved",
            "no rule reports a finding it did not report before",
        ],
    )


def _patch_pin_target_from(target: dict[str, Any], designator: str) -> PlanTarget:
    """Read a `patch-pin` target: the component **and the pin** it repairs."""
    _check_keys(target, _TARGET_KEYS[PATCH_PIN_KIND], "target")
    # `numbers=True`: a pin number is one of the fields the host itself writes
    # numerically (`outputs/035_plan_disconnect.json` has `"pin": 4`), and pin 0
    # is a real pin — the old `str(pin or "")` read it as empty and refused it.
    pin = _plan_text(target.get("pin"), "target.pin", numbers=True).strip()
    if not pin:
        raise ChangePlanError(
            "target.pin is empty — patch-pin repairs one named pin, and a plan "
            "that does not say which one cannot be reviewed or re-checked "
            "(035 §二)"
        )
    return PlanTarget(
        designator=designator,
        primitive_id=str(target.get("primitiveId") or ""),
        expected_value=str(target.get("expectedValue") or ""),
        pin=pin,
    )


def _patch_pin_change_from(change: dict[str, Any], pin: str) -> PlanChange:
    """Read a `patch-pin` change, and refuse the shapes that cannot be executed.

    The invariants are the plan's meaning, so they are checked here rather than
    discovered at the wire:

    * ``beforeNet != afterNet`` — a plan that changes nothing is not a change;
    * a non-empty ``beforeNet`` **requires** an attachment: leaving a net means
      taking off what attaches the pin to it (and connecting the new net while
      the old attachment is still there would short the two together);
    * a non-empty ``afterNet`` requires exactly one connection, in
      `CONNECTION_KINDS`, with a destination for a `wire`, **on the pin the
      target names** — the net was already cross-checked against ``afterNet``
      (029 §二.4) and the pin is the same claim on the other end of the wire;
    * an empty ``afterNet`` (a pure disconnect) requires **no** connection —
      "disconnect, and also draw something" is not a shape this slice executes.
    """
    _check_keys(change, _CHANGE_KEYS[PATCH_PIN_KIND], "change")
    before = change.get("beforeNet", "")
    after = change.get("afterNet", "")
    if not isinstance(before, str) or not isinstance(after, str):
        raise ChangePlanError(
            f"change.beforeNet/change.afterNet must be strings, got {before!r} / {after!r}"
        )
    if before == after:
        raise ChangePlanError(
            f"change.beforeNet and change.afterNet are both {before!r} — a plan "
            "that changes nothing is not a change"
        )
    raw = change.get("connections", [])
    if not isinstance(raw, list):
        raise ChangePlanError(
            f"change.connections must be a list, got {raw!r}"
        )
    connections: list[PlanConnection] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ChangePlanError(
                f"change.connections[{index}] must be an object, got {item!r}"
            )
        _check_keys(
            item, _CONNECTION_KEYS[PATCH_PIN_KIND], f"change.connections[{index}]"
        )
        kind = item.get("kind")
        if kind not in CONNECTION_KINDS:
            raise ChangePlanError(
                f"change.connections[{index}].kind must be one of "
                f"{', '.join(CONNECTION_KINDS)}, got {kind!r} — the connect leg "
                "says how it is made, and \"whichever works\" is the silent "
                "choice this field exists to forbid (029 §二.4)"
            )
        target = item.get("to")
        point: tuple[float, float] | None = None
        if kind == CONNECTION_WIRE:
            if not (isinstance(target, (list, tuple)) and len(target) >= 2
                    and all(isinstance(value, (int, float)) and not isinstance(value, bool)
                            for value in target[:2])):
                raise ChangePlanError(
                    f"change.connections[{index}].to must be [x, y] for a wire "
                    f"connection (the vertex of that net it reaches), got {target!r}"
                )
            point = (float(target[0]), float(target[1]))
        net = _plan_text(item.get("net"), f"change.connections[{index}].net").strip()
        if not net:
            raise ChangePlanError(
                f"change.connections[{index}].net is empty — the connect leg must "
                "name the net the pin is being joined to"
            )
        connections.append(
            PlanConnection(
                pin=_plan_text(
                    item.get("pin"), f"change.connections[{index}].pin", numbers=True
                ),
                net=net,
                kind=str(kind),
                detail=str(item.get("detail") or ""),
                to=point,
            )
        )
    attachment_raw = change.get("attachment")
    attachment: PlanAttachment | None = None
    if attachment_raw is not None:
        if not isinstance(attachment_raw, dict):
            raise ChangePlanError(
                f"change.attachment must be an object, got {attachment_raw!r}"
            )
        _check_keys(attachment_raw, _ATTACHMENT_KEYS, "change.attachment")
        attachment_kind = attachment_raw.get("kind")
        if attachment_kind not in ATTACHMENT_KINDS:
            raise ChangePlanError(
                f"change.attachment.kind must be one of "
                f"{', '.join(ATTACHMENT_KINDS)}, got {attachment_kind!r} — only the "
                "two attachments that can be proven on the canvas are recognised "
                "(035 §2)"
            )
        attachment_id = str(attachment_raw.get("primitiveId") or "").strip()
        if not attachment_id:
            raise ChangePlanError(
                "change.attachment.primitiveId is empty — a disconnect without the "
                "id of the thing to delete cannot be executed, only guessed at"
            )
        at = attachment_raw.get("at")
        # 634B-01/-02: one reader for "a point a plan proves something with". The
        # insert path above has always used `_insert_independent_point`; this path
        # — the patch-pin one, the one that *moves* a pin — hand-rolled the same
        # read and got it wrong three ways: `float("a")` escaped as a bare
        # ValueError (the CLI catches `ChangePlanError`), `True` became the
        # coordinate 1, and a missing point was stored as `None` so the one fact
        # the attachment exists to prove was optional.
        point = _insert_independent_point(at)
        if point is None:
            raise ChangePlanError(
                "change.attachment.at must be the coordinate that proves the "
                f"attachment lands on the pin, got {at!r}"
            )
        attachment = PlanAttachment(
            kind=str(attachment_kind),
            primitive_id=attachment_id,
            detail=str(attachment_raw.get("detail") or ""),
            at=point,
        )
    if before and attachment is None:
        raise ChangePlanError(
            f"change.beforeNet is {before!r} but the plan carries no attachment — "
            "leaving a net means taking off the thing that attaches the pin to it "
            "(035 §2; connecting the new net alongside the old one would short them)"
        )
    if not after and connections:
        raise ChangePlanError(
            "change.afterNet is empty (a disconnect) but the plan also carries "
            f"{len(connections)} connection(s) — this slice executes one shape at a "
            "time; say what should happen with one of them"
        )
    if after:
        if len(connections) != 1:
            raise ChangePlanError(
                f"change.afterNet is {after!r}, so the plan must carry exactly one "
                f"connection making that true, got {len(connections)}"
            )
        if connections[0].net != after:
            raise ChangePlanError(
                f"the connection names net {connections[0].net!r} but "
                f"change.afterNet is {after!r} — they have to agree, or the plan "
                "would do one thing and claim another"
            )
        # 634B-07: the same claim on the other end of the wire. The net was
        # cross-checked and the pin never was, so a plan could say "repair U1's
        # pin 2" and carry "connect pin 5": apply follows the connection, and the
        # re-review follows the target, and neither would report the other.
        if connections[0].pin != pin:
            raise ChangePlanError(
                f"the connection names pin {connections[0].pin!r} but target.pin is "
                f"{pin!r} — a patch-pin repairs one named pin, and a connection to "
                "another one would land the wire somewhere the plan does not mention "
                "(634B-07)"
            )
    return PlanChange(
        kind=PATCH_PIN_KIND,
        before=before,
        after=after,
        before_net=before,
        after_net=after,
        connections=connections,
        attachment=attachment,
    )


def patch_pin_plan(
    source: PlanSource,
    *,
    designator: str,
    pin: str,
    before_net: str,
    after_net: str,
    connection: str = "",
    connection_detail: str = "",
    to: tuple[float, float] | None = None,
    attachment: PlanAttachment | None = None,
    attachment_detail: str = "",
) -> ChangePlan:
    """The third plan shape: **one pin's connection** repaired (035).

    Three forms come out of the same builder, because they are one claim with two
    ends: the net the pin is on now and the net it must be on.

    * ``before="" , after=T`` — **connect**: the pin reaches nothing and must
      reach ``T``;
    * ``before=N, after=""`` — **disconnect**: the pin sits on ``N`` and must
      reach nothing;
    * ``before=N, after=T`` — **reconnect**: both, in that order (off ``N``, onto
      ``T``).

    ``attachment`` is what a disconnect takes off the pin, and the two invariants
    `from_jsonable` enforces (an attachment whenever ``before`` is non-empty, no
    connection when ``after`` is empty) are enforced here too, so a plan built in
    process cannot be one the reader would refuse.
    """
    if not designator.strip():
        raise ValueError("designator is empty")
    if not str(pin).strip():
        raise ValueError("pin is empty — patch-pin repairs one named pin")
    if before_net == after_net:
        raise ValueError(
            f"before_net and after_net are both {before_net!r} — nothing to change"
        )
    if before_net and attachment is None:
        raise ValueError(
            f"before_net is {before_net!r} but no attachment was given — leaving a "
            "net means taking off what attaches the pin to it"
        )
    if connection and connection not in CONNECTION_KINDS:
        raise ValueError(
            f"connection must be one of {', '.join(CONNECTION_KINDS)}, got {connection!r}"
        )
    if after_net and not connection:
        raise ValueError(
            f"after_net is {after_net!r} but no connection mechanism was chosen"
        )
    if not after_net and connection:
        raise ValueError(
            "after_net is empty (a disconnect) but a connection mechanism was given"
        )
    connections = (
        [PlanConnection(pin=str(pin), net=after_net, kind=connection,
                        detail=connection_detail, to=to)]
        if after_net
        else []
    )
    if source.page_uuid:
        page_line = f"pageUuid {source.page_uuid} is still the focused page"
    else:
        page_line = (
            "the page the editor has focused is the plan's page (this plan "
            "carries no pageUuid, so there is no page guard to enforce)"
        )
    preconditions = [page_line, f"{designator} pin{pin} still resolves on the page"]
    postconditions: list[str] = []
    if before_net:
        preconditions.append(
            f"{designator} pin{pin} is still on net {before_net!r}"
        )
        preconditions.append(
            f"the attachment to remove ({attachment.kind if attachment else '?'} "
            f"{attachment.primitive_id if attachment else '?'}) is still on the pin"
            + (f" at ({attachment.at[0]:g}, {attachment.at[1]:g})" if attachment and attachment.at else "")
        )
        postconditions.append(
            f"{designator} pin{pin} no longer touches net {before_net!r}"
        )
    else:
        preconditions.append(
            f"{designator} pin{pin} still reaches no net"
        )
    if after_net:
        preconditions.append(
            f"the recipe this plan was built against still asks for {after_net!r}"
        )
        postconditions.append(
            f"{designator} pin{pin} sits on {after_net!r} via {connection}"
            + (f" to ({to[0]:g}, {to[1]:g})" if to else "")
        )
    postconditions.append(
        "the netlist changed exactly as promised and nowhere else"
    )
    postconditions.append("the target review finding is resolved")
    return ChangePlan(
        source=source,
        target=PlanTarget(designator=designator, expected_value=after_net, pin=str(pin)),
        change=PlanChange(
            kind=PATCH_PIN_KIND,
            before=before_net,
            after=after_net,
            before_net=before_net,
            after_net=after_net,
            connections=connections,
            attachment=attachment,
        ),
        preconditions=preconditions,
        expected_postcondition=postconditions,
    )


def _object(payload: dict[str, Any], key: str) -> dict[str, Any]:
    value = payload.get(key)
    if not isinstance(value, dict):
        raise ChangePlanError(
            f"{key} must be a JSON object, got {type(value).__name__}"
        )
    return value


def _string_list(payload: dict[str, Any], key: str) -> list[str]:
    value = payload.get(key, [])
    if not isinstance(value, list) or not all(
        isinstance(item, str) for item in value
    ):
        raise ChangePlanError(f"{key} must be a list of strings, got {value!r}")
    return list(value)


def component_value_plan(
    source: PlanSource,
    *,
    designator: str,
    before: str,
    after: str,
    primitive_id: str = "",
) -> ChangePlan:
    """The one plan shape this slice builds: one component, one value.

    The precondition lines are generated from the values rather than written by
    hand, so they cannot drift away from what ``edit apply`` will actually
    re-check. When the plan has no ``pageUuid`` the page precondition says so:
    the connector's page guard is skipped for an empty uuid (measured,
    ``actions.ts``: ``guardPage`` returns early), and a plan claiming a guard it
    does not have is exactly the dishonesty the guard exists to prevent.
    """
    if source.page_uuid:
        page_line = f"pageUuid {source.page_uuid} is still the focused page"
    else:
        page_line = (
            "the page the editor has focused is the plan's page (this plan "
            "carries no pageUuid, so there is no page guard to enforce)"
        )
    return ChangePlan(
        source=source,
        target=PlanTarget(
            designator=designator,
            primitive_id=primitive_id,
            expected_value=before,
        ),
        change=PlanChange(
            kind=COMPONENT_VALUE_KIND, before=before, after=after
        ),
        preconditions=[
            page_line,
            f"designator {designator} still resolves on the page",
            f"Value is still {before}",
        ],
        expected_postcondition=[
            f"Value reads back as {after}",
            "target review finding is resolved",
        ],
    )


# --------------------------------------------------------------------------
# reading a live page dump (`sch.geometry`), offline and pure
# --------------------------------------------------------------------------


@dataclass
class PageComponent:
    """One component as the live page states it."""

    primitive_id: str
    designator: str
    value: str
    #: Where ``value`` was read from (``"OtherProperty.Value"`` or
    #: ``"Value"``), or ``""`` when the page states no value at all. Reported
    #: rather than hidden: "the value is empty" and "this primitive has no
    #: Value key" are different facts, and only the second one means a plan
    #: cannot be checked against this page.
    value_key: str = ""


@dataclass
class PageLookup:
    """The result of a designator-to-primitive resolution."""

    component: PageComponent | None = None
    #: How many primitives on the page carry this designator. More than one is
    #: ambiguity, and ambiguity is refused by the callers rather than guessed
    #: away ("the two U3s" is a real board state — 011c's CONN-1).
    matching: int = 0

    @property
    def ambiguous(self) -> bool:
        return self.matching > 1


def _state_of(entry: Any) -> dict[str, Any]:
    state = (entry or {}).get("state") if isinstance(entry, dict) else None
    return state if isinstance(state, dict) else {}


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _other_property(state: dict[str, Any]) -> dict[str, Any]:
    other = state.get("OtherProperty")
    return other if isinstance(other, dict) else {}


def resolve_on_page(geometry: Any, designator: str) -> PageLookup:
    """Find ``designator`` in a ``sch.geometry`` dump.

    Read exactly the way the connector's own resolution does it
    (``actions.ts``: ``state.Designator || state.OtherProperty.Designator``,
    upper-cased, first match wins) so the id this returns is the id the host
    would act on. The *value* is then read from ``OtherProperty.Value`` — that
    is the channel ``sch.set_component_attribute`` writes to, so comparing
    against anywhere else would compare against a copy that cannot change.
    """
    wanted = designator.strip().upper()
    if not wanted or not isinstance(geometry, dict):
        return PageLookup()
    found: PageComponent | None = None
    matching = 0
    for entry in geometry.get("components") or []:
        state = _state_of(entry)
        name = _text(state.get("Designator")) or _text(
            _other_property(state).get("Designator")
        )
        if name.upper() != wanted:
            continue
        matching += 1
        if found is not None:
            continue
        other = _other_property(state)
        if "Value" in other:
            value, key = _text(other.get("Value")), "OtherProperty.Value"
        elif "Value" in state:
            value, key = _text(state.get("Value")), "Value"
        else:
            value, key = "", ""
        found = PageComponent(
            primitive_id=str(
                (entry or {}).get("primitiveId")
                if isinstance(entry, dict) and entry.get("primitiveId")
                else ""
            ),
            designator=name,
            value=value,
            value_key=key,
        )
    return PageLookup(component=found, matching=matching)


def connection_summary_conflict(plan: ChangePlan) -> str:
    """The note a report owes when `target.connection` is not what apply does (635B-07).

    `PlanTarget.connection` is documented as "a summary of the first declared
    connection", and `change.connections[*].kind` is what apply executes — so the
    two *are* allowed to differ whenever a plan mixes a wire with a flag. Allowed
    and unstated are different things: a reader who reads only the target block
    believes a mechanism the plan will not use, and nothing said so. A note rather
    than a refusal, because refusing would overturn a stated design; the sentence
    goes through the caller's own notes channel.
    """
    if not plan.change.connections:
        return ""
    first = plan.change.connections[0].kind
    stated = plan.target.connection
    if not stated or stated == first:
        return ""
    return (
        f"target.connection says {stated!r} but the connection it summarises is made "
        f"as {first!r} — apply follows each connection's own `kind`, so the summary "
        "is not what will happen (635B-07)"
    )
