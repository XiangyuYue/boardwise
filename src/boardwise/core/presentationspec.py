"""PresentationSpec: how a circuit should **read** (053 stage A, 052 sec.4).

The second contract. The same netlist has many electrically equivalent drawings,
and this is the one that says which expression the author wants: which parts
form a module, which chain is the main path, which ports the circuit exposes,
which drawing grammar applies, where labels are allowed instead of wires, and
where the engineer has already decided a part's place.

Two properties are enforced here rather than trusted:

* **The model entry point does not accept coordinates.** The only place a
  coordinate may appear in this document is :attr:`PresentationSpec.user_locks`
  (an engineer's decision). Anywhere else — a `parts` entry carrying an `x`, a
  `wirePoints` list, a connector action — is refused by :func:`_refuse_coordinates`
  **before** anything is parsed, so the answer is a refusal and not a silent
  clean-up (052 sec.4: "默认模型入口不接受原始坐标、wire points 和 connector
  动作；工程师显式锁定或手工编辑仍有合法入口").
* **The label policy's hard-coded half.** 053 sec.7: "标签策略硬编码：局部直连
  义务优先，跨模块/高扇出才许标签". So `local` may only be `wire`; the two
  outer cases may be `wire` (a stricter choice) or `label`.

**The one stated exception to "a local net is wired"** is
`localLabelObligations`: a net the author *names* is expressed by a name at each
of its pins even inside a single module. It is a per-net exemption, not a second
label policy — `labelPolicy.local` is still `wire` for every net nobody named —
and the reason it has to exist is physical: a reversible connector's pins are
mirrored, and a wire between two of them is the U-line crossing that makes the
drawing lie about which pin is which (the Type-C case). One entry lists the nets
(`nets`) and says why (`note`); duplicate declarations are refused because two
entries for one net would be two intents for one drawing. Like `flow`, the key
is written only when stated, so every document that says nothing about it keeps
its digest — and therefore every plan compiled from it.

**A module is a group on a page, and a page holds several of them.** The module
list is not decoration: the phase-C page compiler (056) compiles *each module on
its own* — as a call to the single-module pipeline — and places the resulting
frames on the page. So a module may state the two things that are true of one
group and not of the page:

* `grammar_ref` — which drawing grammar the module follows. A single-grammar
  page states it once at the top; a page that mixes an LDO with a divider states
  it per module, and a module that states none inherits the document's.
* `presentation` — the module's own overrides, of which this build reads
  `sidePreferences`: the sides a grammar should read along are a property of the
  *symbols in that group* (the repo's measured AMS1117 puts its input and output
  on the same side), and one page can hold a group whose symbols want the
  default sides and one whose symbols do not.

`flow` is the module-level main-flow partial order — "this group feeds that
one". It is a **soft** reading aid and never a hard constraint: the page
compiler places modules in an order that respects it, and a diagram that
contradicts it is a ranking loss rather than a refusal. The two forms are the
plain pair (``["pwr", "sense"]``) and the object
(``{"from": "pwr", "to": "sense", "mainPath": true}``); `mainPath` marks the
edge the reader is meant to follow, which is the one edge the page may draw as a
*whole wire* across the module boundary instead of naming it at both ends.

What this module deliberately does **not** check: that `modules[*].parts`,
`flow` endpoints, `mainPaths` steps and `userLocks[*].partId` name parts and
modules that exist. Those are CircuitSpec facts (and module-name facts), and the
cross-check belongs to whoever holds both documents — the phase-B compiler and,
for modules, the page compiler. Validating them here would either duplicate the
circuit schema in this file or accept a document that silently refers to nothing.

`islands` is the one group this file *does* check, and for the opposite reason:
its facts are **this document's own** (which of the parts the modules name sits
in which block) and nothing outside can decide them. The reading lives in
`islands.py` — this file holds the key, the field and the boundary — because a
block that a spec states as data is not a block the layout has to invent.

**Serialisation stays byte-stable for a document that says nothing new.** The
`grammarRef` / `presentation` / `branchOrder` keys of a module and the top-level
`flow` list are written **only when stated**, because a LayoutPlan's geometry
digest pins the presentation digest: an untouched 053 spec has to hash — and
therefore compile — to exactly the plan it did before this batch. The fields are
additions, not changes: absent reads as "this module inherits" (or, for the
order, "no order stated"), and a page that declares no flow is the page whose
modules are read in name order. `islands` (520j) is an addition on the same
terms: a spec that states none serialises exactly as it did before the key
existed, and is read as one implicit island holding every part.

`pageArrangement` (548D) is the page's own statement of **how the compiler is to
arrange the modules it has**, and it is deliberately one word wide:
``{"strategy": "compact"}``. It carries no box, no gap, no keep-out and no
coordinate — the reading order is still `moduleOrder` and `flow`, and the
strategy only says that the frames the page already has should sit as close as
the module gap allows instead of on the historical fixed-column grid. Every one
of those other numbers already has an owner (the compiler owns the frames, the
budget owns the gap), so a copy here would be a second source of truth. It is
opt-in and written only when stated. The page compiler consumes it by packing
real port-inclusive frames, replaying port directions to a fixed point and then
applying the ordinary route and readability gates; an unsettled or illegal
packing is refused rather than delivered as a drawing.

`panelGroups` (548D3X3A) is the one place the document states a **reading panel**
— repeated two-terminal branches on one side of their host: the keys of a keypad,
the arms of a status row. A group is the closed four keys `id` / `side` /
`columns` / `branches`, each branch the closed three `from` / `to` / `part`, and
`columns` is a **reading** count (a positive integer no larger than the group's
own branch count), never a canvas coordinate, a pitch or a scale: the row count
follows from the declared order, and the interpreter derives the seats. What the
document does not state is what a parser may not invent — whether the nets meet
that part's pins, which pin faces the host and how many arms the host really has
are `CircuitSpec` + profile facts. A part of a `seriesBranches` arm may not join
a panel (one part, one reading statement), and a spec that states no panels
writes no key, so every document compiled before this key exists keeps its
bytes, digest and drawing.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from .circuitspec import NET_CLASSES, PORT_DIRECTIONS
from .islands import (
    IslandError,
    LayoutIsland,
    declared_part_ids,
    implicit_island,
    parse_islands,
    validate_archipelago_structure,
)
from .symbolprofile import POSE_ROTATIONS

__all__ = [
    "DEFAULT_SIDE_PREFERENCES",
    "GRAMMARS",
    "LABEL_LABEL",
    "LABEL_MODES",
    "LABEL_ROW_MODELS",
    "LABEL_ROW_MODEL_ANCHORED",
    "LABEL_ROW_MODEL_CENTERED",
    "LABEL_STUB_AUTO",
    "LABEL_STUB_MODES",
    "LABEL_STUB_STRAIGHT",
    "LABEL_WIRE",
    "LOCK_SCOPES",
    "LOCK_SCOPE_MODULE",
    "LOCK_SCOPE_PAGE",
    "MODULE_PRESENTATION_KEYS",
    "PAGE_ARRANGEMENT_COMPACT",
    "PAGE_ARRANGEMENT_KEYS",
    "PAGE_ARRANGEMENT_STRATEGIES",
    "PANEL_BRANCH_KEYS",
    "PANEL_GROUP_KEYS",
    "PANEL_MIN_BRANCHES",
    "PATH_STEP_NET",
    "PATH_STEP_PART",
    "PRESENTATION_SPEC_KIND",
    "PRESENTATION_SPEC_VERSION",
    "SERVICE_BRANCH_KEYS",
    "SERVICE_GROUP_KEYS",
    "SERVICE_LAYOUT_KEYS",
    "SERVICE_MIN_BRANCHES",
    "SERIES_BRANCH_KEYS",
    "SIDES",
    "_FLOW_EDGE_KEYS",
    "DirectWiringObligation",
    "FlowEdge",
    "LabelPolicy",
    "LayoutIsland",
    "LocalLabelObligation",
    "PageArrangement",
    "PanelBranch",
    "PanelGroup",
    "PresentationModule",
    "PresentationPath",
    "PresentationSpec",
    "PresentationSpecError",
    "ServiceGroup",
    "ServiceLayout",
    "SeriesBranch",
    "UserLock",
    "main_path_wire",
    "presentation_sha256",
]

#: Identifies the document; see `circuitspec.CIRCUIT_SPEC_KIND` for the rule.
PRESENTATION_SPEC_KIND = "boardwise-presentation-spec"

#: Same rule as `changeplan.PLAN_VERSION`: a stated version this build does not
#: have is refused rather than guessed at.
PRESENTATION_SPEC_VERSION = 1

#: The drawing grammars this build knows (053 sec.2 — "本批只认这三个字面量", 088
#: adds the fourth, `power-entry`, and 098 the fifth, `ic-periphery`). Empty means
#: the spec does not choose one; a literal that is not in this tuple is a refusal,
#: not a fallback to a generic layout: a grammar is a set of promises about what
#: will be visible, and pretending to keep promises nobody wrote is worse than
#: saying the grammar is not known.
GRAMMARS: tuple[str, ...] = (
    "voltage-divider", "rc-lowpass", "ldo", "power-entry", "ic-periphery",
    "flyback", "mixed-island",
)

#: 565e: the only grammars that **consume** `modules[].freeParts`. The two
#: readers are `engines/grammar/ic_periphery.py` and `engines/grammar/
#: mixed_island.py` (`pagecompiler` only passes the declaration through), so a
#: document that states it under any other grammar would be accepted and then
#: silently dropped — `_modules_from` refuses that instead of reading it as a
#: request nobody honours. Adding a third grammar here means teaching that
#: grammar to read the key in the same batch.
_FREE_PART_GRAMMARS: tuple[str, ...] = ("ic-periphery", "mixed-island")

#: How a net may be expressed locally (052 sec.5: a key local topology is drawn
#: as wire; a label across modules or at high fan-out).
LABEL_WIRE = "wire"
LABEL_LABEL = "label"
LABEL_MODES: tuple[str, ...] = (LABEL_WIRE, LABEL_LABEL)

#: How a label's name stub leaves its pin. ``auto`` is the historical ladder
#: (straight, then a one-step-aside bend when every straight rung is blocked).
#: ``straight`` is the V4/534B policy: the text box is pushed out along the
#: pin's own escape direction first, and a bent carrier is not a substitute for
#: a straight one. It is opt-in so existing documents keep their geometry.
LABEL_STUB_AUTO = "auto"
LABEL_STUB_STRAIGHT = "straight"
LABEL_STUB_MODES: tuple[str, ...] = (LABEL_STUB_AUTO, LABEL_STUB_STRAIGHT)

#: Where the host prints a label's **name row** relative to the stub's anchor
#: (534 r25, 053f). ``anchored`` is the historical reading — the row buys its ink
#: above the anchor (``textmetrics.wire_name_box``: ``y .. y + WIRE_NAME_ROW``
#: for a horizontal run) — and it is the default precisely because it is what
#: every document written before this key was drawn with. ``centered`` is the
#: 534 r25 measurement (the host's own netlabel row sits centred on the anchor,
#: `(591,735.5)-(615,744.5)` about `y = 740`), opt-in so that a page which wants
#: the measured row states it instead of inheriting it.
LABEL_ROW_MODEL_ANCHORED = "anchored"
LABEL_ROW_MODEL_CENTERED = "centered"
LABEL_ROW_MODELS: tuple[str, ...] = (
    LABEL_ROW_MODEL_ANCHORED, LABEL_ROW_MODEL_CENTERED,
)

#: The one key `gndClustering` carries (053f): the neighbourhood radius a
#: ground's pads are grouped by. The object is closed for the same reason every
#: other schema here is — a key nobody reads is an intent nobody honours.
GND_CLUSTERING_KEYS: tuple[str, ...] = ("radius",)

#: The one key `railClustering` carries (548M): the same neighbourhood split
#: 053f gave grounds, stated for a **rail** (a ``power`` net) instead. Same
#: closed object, same single key, same validation — the drawing side has
#: always been class-agnostic, so this key is the only statement 548M adds:
#: a page that never writes it keeps every flag exactly where it was.
RAIL_CLUSTERING_KEYS: tuple[str, ...] = ("radius",)

#: The keys `serviceLayout` carries: 543B's interval (the distance a uniquely
#: served shunt keeps from the host pin it serves) and 548D3C2's explicit
#: `localSeats` switch. Closed like every other object here — an unknown key is
#: refused, and `localSeats` is written only when it is `true`.
SERVICE_LAYOUT_KEYS: tuple[str, ...] = ("pinGap", "localSeats")

#: The one key `pageArrangement` carries (548D), and the only strategy this
#: build knows. Closed like every other object here, and for the same reason: a
#: key nobody reads is an intent nobody honours, and a strategy word this build
#: cannot carry out would be a packing nobody promised. The value says **how**
#: the frames the page already has are packed, never where a module goes — that
#: is `moduleOrder` and `flow` — and never a page box, a gap or a keep-out.
PAGE_ARRANGEMENT_KEYS: tuple[str, ...] = ("strategy",)
PAGE_ARRANGEMENT_COMPACT = "compact"
PAGE_ARRANGEMENT_STRATEGIES: tuple[str, ...] = (PAGE_ARRANGEMENT_COMPACT,)

#: The four sides a preference may name. Preferences are defaults; a user lock
#: wins over them (053 sec.2: "默认可被锁定覆盖").
SIDES: tuple[str, ...] = ("left", "right", "top", "bottom")

#: The four sides a part's own reference/value rows may be declared on (053d).
#: The vocabulary is the compiler's, not :data:`SIDES`': it is handed straight to
#: `drawcompiler._line_boxes`, which names its sides ``above``/``below`` too. A
#: part's text is one **block** — the reference and the value move *together* —
#: so this names a side, never a place per line.
PART_TEXT_SIDES: tuple[str, ...] = ("above", "below", "left", "right")

#: The one non-default value of the top-level `textPlacement` switch (053S).
#: ``native-attr`` says "place this drawing's text with the host's attribute API
#: where the layout put it, instead of trusting the host's own anchors". Absent
#: means the historical reading — the key is not written at all and no plan
#: carries `attributeMoves`.
TEXT_PLACEMENT_NATIVE = "native-attr"
TEXT_PLACEMENTS: tuple[str, ...] = (TEXT_PLACEMENT_NATIVE,)

#: The book's defaults: an input enters from the left, an output leaves to the
#: right, a rail is above and ground below. Defaults, not rules — 052 sec.6 says
#: outright that "all signals left to right" is not a global law.
DEFAULT_SIDE_PREFERENCES: dict[str, str] = {
    "input": "left",
    "output": "right",
    "power": "top",
    "gnd": "bottom",
}

#: 633B-01 — the words a **key** of `sidePreferences` may be, closed.
#:
#: The map used to be an open dictionary: only the value was checked, so a key
#: nobody would ever ask for (`imput`) was stored, serialised and silently
#: ignored — `ca907f5` only made the *consumer* disclose it (`pagecompiler` names
#: keys that are neither a default nor a net class of the circuit). The reader's
#: intuition is that a typo is told about, so the boundary now names it.
#:
#: The vocabulary is not the four defaults alone, because the map has two kinds
#: of reader and both are closed in this build: `placement` asks by **net class**
#: (:data:`NET_CLASSES`, the same enumeration `CircuitSpec` refuses a net's
#: `class` against) and a grammar asks by **role word**
#: (:data:`PORT_DIRECTIONS` — `test_098` states a `load` side, and that must keep
#: loading). A key outside the three closed sets is a statement no reader asks
#: for; a `load`, a `signal` or one of the four defaults is untouched.
SIDE_PREFERENCE_ROLE_KEYS: tuple[str, ...] = tuple(
    dict.fromkeys((*DEFAULT_SIDE_PREFERENCES, *PORT_DIRECTIONS, *NET_CLASSES))
)

#: A path step names what it is: a chain mixes parts and nets, and an untyped
#: string would leave the reader guessing which of the two an id is.
PATH_STEP_PART = "part:"
PATH_STEP_NET = "net:"

_TOP_KEYS = (
    "kind",
    "specVersion",
    "modules",
    "islands",
    "flow",
    "sharedParts",
    "moduleOrder",
    "moduleColumns",
    "pageArrangement",
    "flagLeadLimit",
    "gndClustering",
    "railClustering",
    "serviceLayout",
    "mainPaths",
    "feedbackPaths",
    "portRoles",
    "grammarRef",
    "directWiringObligations",
    "localLabelObligations",
    "labelPolicy",
    "sidePreferences",
    "userLocks",
    "partTexts",
    "textPlacement",
    "seriesBranches",
    "panelGroups",
    "serviceGroups",
    "flagShareGroups",
)
_MODULE_KEYS = (
    "id", "parts", "role", "grammarRef", "presentation", "branchOrder", "core",
    "freeParts", "attach",
)
#: The sides a module may be attached to its host on (053c), and the two nested
#: defaults. `bottom` is the decoupling row's side — a block of capacitors under
#: the IC is what a reader expects — and 10 units is a visible but close gap.
#: An attach pair is placed at that declared `gap` and is **exempt** from the
#: page's own module gap; every other pair of frames keeps it, and two frames
#: that share area are still refused (053K; see
#: `pagecompiler._attach_shift` and `readability._check_frame_separation`).
ATTACH_SIDES: tuple[str, ...] = ("bottom", "top", "left", "right")
ATTACH_SIDE_DEFAULT = "bottom"
ATTACH_GAP_DEFAULT = 10.0
_ATTACH_KEYS = ("to", "side", "gap")
#: What a module's own `presentation` object may override. Closed for the same
#: reason every schema here is closed: a key this build does not read would be
#: an intent nobody honours. The side preferences are the ones a *group's
#: symbols* decide; `userLocks` and the label policy are page-wide facts.
MODULE_PRESENTATION_KEYS = ("sidePreferences",)
_PATH_KEYS = ("id", "chain", "note", "attachments")
#: 700H: the sides a chain attachment may name. The vocabulary is the reading
#: one (the four sides of the host's body), and it is *only* a side: an
#: attachment states on which side of the chain the host stands, never a
#: coordinate, an angle, a mirror or a gap. Absolute geometry stays the floor
#: plan's business; this key is a reading relation the partition cannot carry.
PATH_ATTACHMENT_SIDES: tuple[str, ...] = ("left", "right", "top", "bottom")
_ATTACHMENT_KEYS = ("part", "pin", "side")
_FLOW_EDGE_KEYS = ("from", "to", "mainPath")
_OBLIGATION_KEYS = ("nets", "note")
_LABEL_POLICY_KEYS = (
    "local", "crossModule", "highFanout", "stub", "stubMin", "stubLaneReserve",
    "rowModel",
)
_LOCK_KEYS = ("partId", "x", "y", "rotation", "scope")
#: The five keys one `seriesBranches` entry may carry (548B1), and no sixth: a
#: two-part series arm is a *reading* of the partition — end, end, and the node
#: between the two parts — and every extra key (a provenance, a module, a
#: coordinate, an ordinal) would be an intent nothing here honours.
SERIES_BRANCH_KEYS = ("id", "from", "to", "parts", "middleNet")

#: The closed four keys one `panelGroups` entry may carry (548D3X3A), the closed
#: three keys each of its branches carries, and the smallest number of branches a
#: panel may hold. Every extra key would be an intent nothing here honours: the
#: row count follows from the declared order (`columns` is the reading column
#: count, not a grid), the seats and their pitch are the interpreter's, and the
#: electrical truth of `from` / `to` / `part` is `CircuitSpec`'s to check.
PANEL_GROUP_KEYS: tuple[str, ...] = ("id", "side", "columns", "branches")
PANEL_BRANCH_KEYS: tuple[str, ...] = ("from", "to", "part")
PANEL_MIN_BRANCHES = 2

#: The closed two keys one `serviceGroups` entry may carry (548J), the closed
#: three keys each of its branches carries, and the smallest number of branches a
#: group may hold — one, because a single arm against a host is still a joint
#: seating statement. The group is deliberately the *smallest* shape that can
#: state the relationship: host side, pose, terminal row, pitch, flags, text and
#: frame are all derived by the interpreter from `CircuitSpec` + profile + the
#: candidate, so no `side` / `columns` / `gap` / `pitch` / `frame` / coordinate
#: key exists here to be misinterpreted as a place. `from` / `to` / `part` are
#: the same electrical shape a panel branch has, and their truth is
#: `CircuitSpec`'s to check.
SERVICE_GROUP_KEYS: tuple[str, ...] = ("id", "branches")
SERVICE_BRANCH_KEYS: tuple[str, ...] = ("part", "from", "to")
SERVICE_MIN_BRANCHES = 1
FLAG_SHARE_GROUP_KEYS: tuple[str, ...] = ("net", "groups")

#: What a lock's coordinates are relative to (057 sec.3). ``module`` — the
#: default, and the only reading before 057 — is the module's own drawing: the
#: page translates the lock with its module. ``page`` pins the part to a point
#: of the *page*: the page compiler derives the module's origin from it.
LOCK_SCOPE_MODULE = "module"
LOCK_SCOPE_PAGE = "page"
LOCK_SCOPES: tuple[str, ...] = (LOCK_SCOPE_MODULE, LOCK_SCOPE_PAGE)

#: Keys that mean "a place on the canvas" — refused everywhere except inside a
#: `userLocks` entry (052 sec.4).
_COORDINATE_KEYS = frozenset({
    "x", "y", "rotation", "angle", "mirror", "isMirror", "dx", "dy",
    "x1", "y1", "x2", "y2",
    "points", "point", "wirePoints", "polyline", "waypoints", "route",
    "segments", "junctions", "bbox", "at", "anchor",
    "connectorAction", "connectorActions", "actions", "primitiveId",
})


class PresentationSpecError(ValueError):
    """The presentation spec is not one this build can read."""


@dataclass
class PresentationModule:
    """One functional group: its parts, what the group is for, and how it draws.

    The module is what makes "电容归侧" decidable — a decoupling capacitor and
    the IC it belongs to are one group, and a group has one place on the page.
    It is also the unit the page compiler (056) compiles: each module goes
    through the single-module pipeline on its own, so the two fields below are
    *this group's* answers rather than the page's.

    ``grammar_ref`` empty means "the document's grammar"; ``side_preferences``
    empty means "the document's sides". Both are overrides, and both are
    per-group because both are properties of the symbols in the group (053
    sec.3's measured AMS1117 needs a non-default output side; a divider's
    default sides are fine) rather than of the page they sit on.

    ``branch_order`` is the group's own statement of the order its parallel
    branches are drawn in, **from the inlet end outwards** — 088b §二, 岳
    2026-10-02: a TVS belongs nearest the inlet so a spike is clamped before it
    reaches anything else, and *which* part is the TVS is a fact about values and
    packages, which no grammar may read (053 sec.6). So the order is declared
    here and the grammar only carries it out (see `power_entry`): the document
    states the intent, the grammar keeps the evidence. Empty means "no order
    stated" — the drawing then keeps 088's designator order, and a document that
    states nothing serialises exactly as it did before this field existed.

    ``core`` is the group's own statement of **which part the drawing is arranged
    around** (098 §一) — the one fact a grammar cannot derive from the partition,
    because every part of a module is a shape with pins and nothing about the
    connections says which of them the others hang off. It is an optional key for
    the same reason `branch_order` is: absent means "not stated" (the grammar then
    reads the intent, then the partition, and refuses when none of them answers), a
    key this build does not read would be an intent nobody honours, and a document
    that states nothing serialises exactly as it did before the field existed —
    same bytes, same digest, same plan.

    ``free_parts`` is the group's own statement that some of its two-terminal
    branches belong to this island but bind **no** core role: they are not the
    core's `bridge`, not a `shunt`, not a `stray`, and no `near`/`adjacent`
    constraint is derived from a role they do not have. It is an engineer's
    declaration, not a deletion: the parts stay in `parts` (and therefore in the
    circuit and on the page), the page compiler still places and connects them,
    and only `mixed-island` reads the key. The default is empty and the key is
    written only when stated, for the same reason every optional field here is:
    a document that declares no free part keeps its bytes, its digest and every
    plan compiled from it.
    """

    id: str
    parts: list[str] = field(default_factory=list)
    role: str = ""
    grammar_ref: str = ""
    side_preferences: dict[str, str] = field(default_factory=dict)
    branch_order: list[str] = field(default_factory=list)
    core: str = ""
    free_parts: list[str] = field(default_factory=list)
    attach: "ModuleAttach | None" = None
    #: 645-A-02 — whether this module's *document* said anything about `role`.
    #:
    #: 633B-02 made `role` optional so that a document may say nothing, but the
    #: writer still emitted `"role": ""` for it, so a round trip turned "this
    #: document does not discuss the module's role" into "this module's role is
    #: the empty string". Those are two statements and only one of them was made.
    #: The value stays a plain `str` (`""` here, exactly what the reader has
    #: always produced) — this trailing flag is the part the string cannot carry,
    #: and `_module_json` writes `role` only when it is true or the role is
    #: non-empty. Trailing by convention, and defaulting to ``True`` so a module
    #: built in code writes its role back exactly as it always did (the same
    #: "an absent key is not a refusal" stance 633B-06 records): only a parsed
    #: document that stayed silent can lose the key again.
    role_stated: bool = True


@dataclass(frozen=True)
class ModuleAttach:
    """Place this module **beside** its host on the page instead of on its own (053c).

    The page compiler places every module it is given on its own grid slot, which
    is right for a USB inlet and wrong for a decoupling block: the block belongs
    to the IC's island, and a grid slot far from the IC is exactly what makes the
    page read as two drawings. ``attach`` says so in the document: the page lays
    the host out first and puts this module against the named side of the host's
    *placed* frame, keeping ``gap`` canvas units between the two frames. It is a
    placement statement and nothing else — the two modules stay two modules
    (their own drawings, their own frames, their own entry in `page.modules`),
    and every net between them is still stated the way any cross-module net is
    (a flag or a label at each end), never as a page-drawn wire.

    ``to`` is required and must name another module of the same document; a
    module may not attach to itself, one host may carry at most one attached
    module, and an attached module may not itself be a host — the relation is one
    level deep, refused at parse time rather than drawn half-way.
    """

    to: str
    side: str = ATTACH_SIDE_DEFAULT
    gap: float = ATTACH_GAP_DEFAULT


@dataclass(frozen=True)
class FlowEdge:
    """One module-level flow direction: ``from`` feeds ``to`` (056 sec.1).

    A partial order, not a path: the page compiler places the modules in an
    order that respects every edge, and a page that states no edge is read in
    module-name order. ``main_path`` marks the edge the reader is meant to
    follow — the one case where the cross-module connection may be drawn as a
    whole wire instead of naming the net at both ends (056 sec.2).
    """

    from_module: str
    to_module: str
    main_path: bool = False


@dataclass(frozen=True)
class PathAttachment:
    """One part the chain serves, and the side of the chain its body stands on (700H).

    ``part`` is the sampling host, ``pin`` the foot that lands on the chain's
    middle node, and ``side`` the side of the reading chain the host's **body**
    occupies — ``left``/``right``/``top``/``bottom`` in the chain's own reading
    frame. The foot is the one that must reach the chain; the body stays on the
    declared side, so a three-foot part is read as a tap beside the divider
    instead of a link *through* it.

    This is a reading relation, not a pose: there is deliberately no x, y,
    rotation, mirror, offset or gap here. The compiler derives the legal pose
    from the profile, the origin from the chain's own feet, and the wire, text
    and flags from that — a coordinate entry would be a second floor plan that
    nothing in this document checks (`userLocks` is that entry, and stays the
    only one).
    """

    part: str
    pin: str
    side: str


@dataclass
class PresentationPath:
    """A chain the drawing must keep recognisable (main or feedback path).

    ``chain`` is ordered and typed: ``"net:VIN"``, ``"part:R1"``, ``"part:C1"``…
    The order is the electrical direction the reader should follow, which is the
    whole point of declaring it — 052 sec.6: a feedback channel stays visible,
    it is not flattened into an acyclic left-to-right picture.
    """

    id: str = ""
    chain: list[str] = field(default_factory=list)
    note: str = ""
    #: 700H: the parts this chain serves. Default empty, and an empty list is
    #: the same statement as no key at all — an old document keeps its bytes,
    #: its digest and its drawing, and only a document that writes an entry
    #: turns the attachment consumer on.
    attachments: list[PathAttachment] = field(default_factory=list)


@dataclass
class DirectWiringObligation:
    """A local topology that must be **wired**, not expressed with a label.

    052 sec.5: "关键局部拓扑优先直连". Stated per net because the label decision
    is made per net; a pin-level obligation would be a second way of saying it,
    checked against nothing this document carries.
    """

    nets: list[str] = field(default_factory=list)
    note: str = ""


@dataclass
class LocalLabelObligation:
    """A net that must be **named at each of its pins**, even inside one module.

    The exception 053 sec.7's hard-coded rule needs and cannot state: "a key
    local topology is drawn as a wire" is right for almost every local net, and
    wrong for the one the author *names* — a reversible connector's mirrored
    pins, where a wire between two of them is a U-line crossing that says the
    wrong pin is the right one. It is a per-net exemption, **not** a second
    label policy: `labelPolicy.local` stays `wire` for every net nobody named
    here, and a power or ground net may never be listed (a rail is a flag —
    069 sec.7).

    Stated per net for the same reason `DirectWiringObligation` is: the label
    decision is per net, and a pin-level obligation would be a second way of
    saying it that nothing in this document checks.
    """

    nets: list[str] = field(default_factory=list)
    note: str = ""


@dataclass
class LabelPolicy:
    """When a label may stand in for a wire (053 sec.2, hard-coded in sec.7).

    ``local`` is ``wire`` and stays ``wire``: a key local topology is drawn as a
    wire, and the label exceptions are the two outer cases plus the nets the
    document **names** in `localLabelObligations` — that key is where a stated
    local exception lives, not this policy (so a net nobody named cannot become
    a label by asking this object).
    """

    local: str = LABEL_WIRE
    cross_module: str = LABEL_LABEL
    high_fanout: str = LABEL_LABEL
    #: ``auto`` keeps 057/099f's straight-then-bent ladder; ``straight`` makes
    #: the compiler reserve the text box on the pin's own escape ray and refuse
    #: to fall back to a bent stub. Default ``auto`` preserves every existing
    #: document byte for byte.
    stub: str = LABEL_STUB_AUTO
    #: The shortest name stub a label may leave its pin on (053f). ``0`` is the
    #: historical ladder, whose first rung is 057's two-lattice-step run; a
    #: positive value raises that rung (536 measured 60 as the spacing the
    #: reference board reads at). It travels to
    #: :attr:`~boardwise.core.layoutplan.LayoutLabel.stub_min`, where
    #: `drawapply._label_stub_candidates` reads it.
    stub_min: float = 0.0
    #: 548K: the document asks the **name-stub lane** to be promised first (before
    #: any flag lead and before a host branch takes the band) and to be as long as
    #: :attr:`stub_min` states. It is the explicit switch 548K's reservation and
    #: single-foot-first pass sit behind: absent or ``false`` keeps the historical
    #: order (534 r15's declared carriers, then everything else), so a page written
    #: before this key draws byte for byte as it did. Written only when ``true``.
    stub_lane_reserve: bool = False
    #: ``anchored`` (default, the historical row above the anchor) or
    #: ``centered`` (534 r25's measured row). Travels to
    #: :attr:`~boardwise.core.layoutplan.LayoutLabel.row_model`.
    row_model: str = LABEL_ROW_MODEL_ANCHORED


@dataclass
class UserLock:
    """A part the engineer has already placed (052 sec.4).

    The one legitimate coordinate in this document, and the one input the
    compiler may not quietly ignore: 053 sec.5 scenario 12 requires a lock that
    conflicts with the grammar to be *reported*, never dropped.

    ``scope`` says what ``x``/``y`` are measured in (057 sec.3):

    * ``module`` (the default, and every lock written before 057) — the
      module's own drawing. The page translates the lock with its module;
      ``rotation`` is part of the lock.
    * ``page`` — the page itself. The part lands at exactly ``(x, y)`` in every
      page candidate, and the page compiler derives the module's origin from it
      (``origin = P − L(generation)``). A page lock pins a **position**: the
      part's pose is its module's drawing (a module lock states it), so a page
      lock carries no rotation.

    One part may carry one lock of each scope: the module lock arranges the part
    inside its module, the page lock puts that arrangement on the page.
    """

    part_id: str
    x: float = 0.0
    y: float = 0.0
    rotation: float = 0.0
    scope: str = LOCK_SCOPE_MODULE

    @property
    def is_page(self) -> bool:
        return self.scope == LOCK_SCOPE_PAGE


@dataclass(frozen=True)
class ServiceLayout:
    """How close a uniquely served shunt sits to its host's supply pin (543B).

    This is a **construction interval**, not a coordinate: the compiler still
    decides the side and the pose from the symbol, the relations and the net
    partition. ``pin_gap`` is the distance the shunt's service pin keeps from
    the host pin it serves, and it is read only when

    * the presentation states the key (an absent key keeps every old document's
      bytes, digest and drawing), and
    * the 543A service relation for that part is resolved, the host is the
      branch's owner, the served net is the branch's shared net, and the host
      has **exactly one** pin on it.

    An ambiguous relation, several hosts or several equivalent host pins are
    left alone: this key states a distance, not a licence to guess.
    """

    #: The service pin's distance from the host pin, in canvas units (> 0).
    pin_gap: float
    #: 548D3C2: does this page ask for the local service **seats** (the new
    #: branch seats, their host channels and their terminal flags)? Absent or
    #: `false` keeps exactly 543B's interval semantics, so every document that
    #: writes only `pinGap` keeps its bytes, digest and drawing. Only an explicit
    #: `true` opens the new construction; it is written only when true.
    local_seats: bool = False


@dataclass(frozen=True)
class PageArrangement:
    """How the page packs the frames it has compiled (548D).

    ``strategy="compact"`` says the modules should keep the module gap and sit
    as close as it allows, instead of on the historical fixed-column grid. It is
    a **packing** word and not a placement one: `moduleOrder` and `flow` still
    decide which group the reader meets first, and this key only decides how
    tightly that order is packed.

    It therefore carries no page box, no gap, no keep-out, no band and no
    coordinate — those are already owned elsewhere (the compiler owns the
    frames, `budget.module_gap` owns the gap), and a copy here would be a second
    source of truth. The page compiler replays clean port-inclusive frames to a
    fixed point and applies the ordinary gates; an illegal or unsettled packing
    is refused rather than delivered as a drawing.
    """

    #: The packing strategy; ``compact`` is the only value this build knows.
    strategy: str = PAGE_ARRANGEMENT_COMPACT


@dataclass(frozen=True)
class SeriesBranch:
    """A two-part series arm the drawing must read as one chain (548B1).

    The netlist states an undirected partition: it says ``R2`` and ``LED1``
    share ``LED_A``, and nothing about which of the two is the one the chain
    leaves from. The **order** is the one fact the partition cannot carry, so
    the document states it — ``from_net — parts[0] — middle_net — parts[1] —
    to_net`` — and ``parts[0]`` is the part against the host end while
    ``parts[1]`` is the one against the terminal end.

    The direction is the *reading* direction, not the current's and not
    polarity's: a low-active LED drawing still states ``from: GPIO`` even
    though the current runs from 3V3 through the LED into the pin.

    Everything a consumer needs to *check* these five fields lives in the
    circuit, not here: the entry names facts, and whether the arms really form
    that chain is decided by whoever holds both documents (`CircuitSpec`).
    That is why the entry carries no provenance, no module and no number — a
    second copy of an electrical fact would split the source of truth, the
    module is derivable from the two parts' common group, and how far apart to
    draw the two parts is a construction interval that would need its own
    opt-in key. ``userLocks`` stays this document's only coordinate entry.
    """

    #: The branch's name — what a refusal or a plan note points at.
    id: str
    #: The net the arm hangs from (the host end).
    from_net: str
    #: The net the arm terminates on. Not necessarily a ground: a rail or a
    #: signal net can be the end of a series arm just as well.
    to_net: str
    #: Exactly two part ids, in reading order: host end first.
    parts: tuple[str, str]
    #: The net between the two parts — what makes the stated order falsifiable.
    middle_net: str


@dataclass(frozen=True)
class PanelBranch:
    """One arm of a reading panel: a part between the host net and its terminal.

    The branch is the **electrical** shape of one panel cell — two nets and the
    two-terminal part between them — and nothing more: no pin, no pose, no
    coordinate. Which pin faces the host, and whether the part really has one
    pin on each of these nets, are facts only `CircuitSpec` + profile hold.
    """

    #: The net on the host side of the branch.
    from_net: str
    #: The net the branch terminates on (not necessarily a ground).
    to_net: str
    #: The two-terminal part that forms this arm.
    part: str


@dataclass(frozen=True)
class PanelGroup:
    """Repeated two-terminal branches read as one panel (548D3X3A).

    A keypad's keys and a status row's arms are the same reading fact: several
    equal branches against one side of their host, which a reader groups into
    columns and rows. No partition can state it — the modules say which parts
    are one group, the netlist says what each branch hangs between — so the
    document states the **reading relationship**: the side of the host the
    panel sits against, how many reading columns it has, and the branches in the
    order the reader meets them.

    ``columns`` is a reading count, not a place: it is a positive integer no
    larger than the group's branch count, the row count follows from the
    declared order, and the seats, pitch, text and flags are derived by the
    interpreter from real geometry. The group carries no coordinate, no gap and
    no origin, and it does not split islands or change any grammar — a part of a
    `seriesBranches` arm may not join a panel, and one part may sit in one group
    only, so the document keeps one reading statement per branch.
    """

    #: The group's name — what a refusal or a plan note points at.
    id: str
    #: The side of the host the panel is read against; one of :data:`SIDES`.
    side: str
    #: The number of reading columns (1 ≤ columns ≤ len(branches)).
    columns: int
    #: The branches, in the order the reader meets them.
    branches: tuple[PanelBranch, ...]


@dataclass(frozen=True)
class ServiceGroup:
    """A host's local branches that are seated and supplied as one unit (548J).

    An ESP-01S and its three pull-ups, a decoupling pair, an MCU and the shunts
    that serve it: the reader meets them as one **joint seating** — shared
    terminal row, one local supply flag per group, a ground that returns beside
    its own group — and no partition or netlist can state that grouping, because
    a local net says only what a part hangs between, never which parts a reader
    is meant to take in together.

    The group therefore carries the smallest shape that can state it: a name,
    and the electrical branches in the order the reader meets them. The branch
    shape is :class:`PanelBranch`'s — two different nets and the part between
    them — because a service branch *is* that same arm; a second, identical
    class would be a second copy of one fact. Everything else is derived: host
    side and pin side from the profile, pose and terminal row from the candidate,
    pitch, flag sites, text boxes and frame from real geometry. So there is no
    `side`, `columns`, `gap`, `pitch`, `frame` or coordinate key — a group is a
    relationship, never a place.

    The parts of one group must belong to one module (a joint seating is one
    host's neighbourhood), and a part may sit in one statement only — a
    `seriesBranches` arm, a `panelGroups` branch or a `serviceGroups` branch —
    so the compiler never holds two readings of the same arm. Whether the nets
    really meet that part's two pins and whether the host can carry the stated
    branches are `CircuitSpec` + profile facts, checked by the consumer.
    """

    #: The group's name — what a refusal or a plan note points at.
    id: str
    #: The branches in declared order: a stable traversal and the order a
    #: refusal names, **not** the terminal row's geometric order. Host side,
    #: member columns, pitch and rows are derived from the real pins and the
    #: candidate, so declaration order promises no place on the page.
    branches: tuple[PanelBranch, ...]


@dataclass(frozen=True)
class FlagShareGroups:
    """One rail's explicit partition into seats permitted to share a flag.

    The statement names only electrical pin membership. Route distance,
    obstacles, and whether one flag can serve a group remain the compiler's
    existing geometric decision.
    """

    net: str
    groups: tuple[tuple[str, ...], ...]


@dataclass
class PresentationSpec:
    """The whole presentation intent, in normal form."""

    #: 633B-06 — an omitted `modules` key, `{}`, and `{"modules": []}` are **one
    #: reading**: a spec that places nothing. It parses to no frames and the
    #: implicit empty island `all` (`effective_islands()`), and `to_jsonable()`
    #: writes `"modules": []` back, so all three inputs are the same document
    #: after one round trip — not "no document", and not a second kind of page.
    #: The key stays optional (the ruling this hole records is "an absent key is
    #: not a refusal", and 174 tests build their empty drawing without it); the
    #: meaning is the sentence above, not a silence.
    modules: list[PresentationModule] = field(default_factory=list)
    #: The layout islands the page is arranged in (520j,
    #: `docs/multi-island-design.md`). ``None`` means **the document states
    #: none**, which reads as one implicit island holding every part — a spec
    #: that says nothing about islands is a spec whose layout is what it always
    #: was, and that is a promise this field keeps rather than a convention
    #: downstream code has to remember (ask
    #: :meth:`effective_islands`, never test for `None`). Declaring islands is
    #: the only thing that switches multi-island layout on, and it is read by
    #: the layout layer only — `modules` keeps its own meaning (a
    #: grammar-binding scope) and is not a second way of stating this.
    islands: list[LayoutIsland] | None = None
    #: Module-level flow directions (056 sec.1). A partial order over module ids:
    #: the page compiler reads it to order the page and to find the edges it may
    #: wire as one whole connection. Empty = read the modules in name order.
    flow: list[FlowEdge] = field(default_factory=list)
    #: The page's module placement order, left-to-right / top-to-bottom. Empty
    #: means "derive it from `flow`, then module name" — the historical reading.
    #: Stating it is a layout statement, not a circuit one: decoupling islands can
    #: be placed beside the IC they serve without pretending they are a signal
    #: stage. Must be a permutation of `modules`.
    module_order: list[str] = field(default_factory=list)
    #: The number of module columns the page's placement search must use. ``0``
    #: keeps the historical auto-search (one column through N); a positive value
    #: states the grid shape, so a row of satellites can sit beside its core on
    #: the same row instead of being pushed to a second row.
    module_columns: int = 0
    #: How the page packs its compiled frames (548D). ``None`` — the default, and
    #: every document written before this key — is the historical fixed-column
    #: grid, so an old spec keeps its bytes, digest and drawing.
    #: :class:`PageArrangement` states a packing strategy and nothing else: it is
    #: not a module order, a page box, a gap, a band or a coordinate.
    page_arrangement: "PageArrangement | None" = None
    #: The farthest a power/ground flag lead may reach from its pad. ``0`` keeps
    #: the compiler's 60-unit default; a crowded core states a longer lead so its
    #: flag can leave the label lane without crossing a conductor.
    flag_lead_limit: float = 0.0
    #: The radius a **ground's** pads are grouped by, in canvas units (053f).
    #: ``0`` means the document states no clustering, and the compiler then draws
    #: every ground exactly as it did before 535 existed — one rail, one flag.
    #: A positive value switches `drawcompiler`'s neighbourhood split on and is
    #: what `gndClustering` writes.
    gnd_cluster_radius: float = 0.0
    #: 543B's construction interval for a **uniquely served** shunt: ``None``
    #: (every document written before this key, and the default) keeps the
    #: compiler's branch ladder exactly as it was. A stated value asks the
    #: branch that 543A resolved to place its service pin ``pin_gap`` away from
    #: the one host pin it serves; it is not written unless stated, so old
    #: digests and drawings do not move.
    service_layout: "ServiceLayout | None" = None
    main_paths: list[PresentationPath] = field(default_factory=list)
    feedback_paths: list[PresentationPath] = field(default_factory=list)
    #: net id -> one of :data:`PORT_DIRECTIONS`. The same vocabulary the
    #: CircuitSpec's `openInterfaces` uses, defined once in `circuitspec.py`.
    port_roles: dict[str, str] = field(default_factory=dict)
    #: Which grammar the drawing follows, or "" when the spec does not choose.
    grammar_ref: str = ""
    direct_wiring_obligations: list[DirectWiringObligation] = field(default_factory=list)
    #: The stated exception to "a local net is wired": nets named here are
    #: expressed by a label at each pin even inside one module
    #: (:class:`LocalLabelObligation`). Empty = the document states none, which
    #: is the rule every spec written before this key followed.
    local_label_obligations: list[LocalLabelObligation] = field(default_factory=list)
    #: The two-part series arms the drawing must read as chains (548B1). Empty —
    #: the default, and every document written before this key — is "the
    #: document states none", which means the compiler draws exactly what it drew
    #: before the key existed; it never looks for a same-shaped pair and calls it
    #: a chain. Stating one is an **intent** about how a pair is read; whether the
    #: circuit really has that chain is checked by whoever holds both documents,
    #: not by this parser.
    series_branches: list[SeriesBranch] = field(default_factory=list)
    #: The reading panels the page must keep readable (548D3X3A). Empty — the
    #: default, and every document written before this key — is "the document
    #: states none", so the compiler draws exactly what it drew before the key
    #: existed and never infers a panel from repeated shapes. A stated group
    #: contributes a reading relationship only (side, column count, branch order);
    #: seats, pitch, text and flags stay the interpreter's, and the electrical
    #: facts of each branch stay `CircuitSpec`'s.
    panel_groups: list[PanelGroup] = field(default_factory=list)
    label_policy: LabelPolicy = field(default_factory=LabelPolicy)
    side_preferences: dict[str, str] = field(
        default_factory=lambda: dict(DEFAULT_SIDE_PREFERENCES)
    )
    user_locks: list[UserLock] = field(default_factory=list)
    #: part id -> the side its reference/value rows are declared on (053d). The
    #: two rows are one block and move together; declaring a side only says
    #: *where to try first* — when every rung there is blocked the compiler
    #: falls back to its own ladder, so a stated side can never make a drawing
    #: worse than the one this key did not exist for. Empty = the historical
    #: reading, and the key is then not written at all.
    part_texts: dict[str, str] = field(default_factory=dict)
    #: How the drawing's text gets onto the canvas (053S). ``""`` — the default
    #: and the only reading before this key existed — leaves every text where the
    #: host draws it. :data:`TEXT_PLACEMENT_NATIVE` asks the landing to move each
    #: reference/value and each label wire's name to the box the layout reserved,
    #: through the host's attribute API (`attributeMoves`). A host or connector
    #: without that API refuses before writing a part, so stating it can never
    #: silently fall back to a drawing nobody asked for.
    text_placement: str = ""
    spec_version: int = PRESENTATION_SPEC_VERSION
    #: The host-side branch groups that are seated and supplied as one unit
    #: (548J). Empty — the default, and every document written before this key —
    #: is "the document states none": the compiler draws exactly what it drew
    #: before the key existed and never infers a joint seating from shapes that
    #: happen to share a host. A stated group contributes the grouping and the
    #: branch order only; host side, poses, terminal row, pitch, flags, text and
    #: frame are the interpreter's, the electrical facts are `CircuitSpec`'s, and
    #: whether the candidate can honour the grouping is decided when it is built.
    #:
    #: Appended **after** every pre-548J field on purpose: a document built by
    #: positional arguments keeps every old position, and the opt-in stays last
    #: so its absence can never shift a value into another field.
    service_groups: list[ServiceGroup] = field(default_factory=list)
    #: The radius a **rail's** pads are grouped by, in canvas units (548M).
    #: ``0`` means the document states no rail clustering, and the compiler then
    #: draws every rail exactly as it did before this key existed — one flag per
    #: pad. A positive value switches the same neighbourhood split `gndClustering`
    #: states on for ``power`` nets, and is what `railClustering` writes.
    #:
    #: Appended **after** every pre-548M field for the same reason `service_groups`
    #: is last: a spec built by positional arguments keeps every old position, so
    #: an opt-in can never shift a value into another field (548J-A's contract).
    rail_cluster_radius: float = 0.0
    #: Explicit pin membership for one net's local flag seats. Empty means no
    #: grouping intent was stated and preserves the existing automatic policy.
    #: Appended to preserve every historical positional constructor argument.
    flag_share_groups: list[FlagShareGroups] = field(default_factory=list)
    #: 633B-05 — the parts this document deliberately puts in more than one
    #: module. A shared part is a real shape (623 names it in its own report), but
    #: it is also the one statement whose two readers disagreed about: the
    #: declared set de-dupes it and `modules_of_part()` answers with both groups.
    #: Appended after every older field (the dataclass's own convention): the
    #: pre-633B positional constructor keeps every old slot, and the tail test
    #: records this field as the newest one.
    shared_parts: list[str] = field(default_factory=list)

    # ------------------------------------------------------------ derived

    @property
    def is_archipelago(self) -> bool:
        """Are these islands the 536 archipelago reading?

        Decided by the islands' own new fields (``group`` / ``owner`` / ``kind`` /
        ``side``) and nothing else: a list that states any of them is the reading
        :func:`boardwise.core.islands.parse_islands` accepted as an archipelago,
        and a list that states none of them is the 520j reading — the implicit
        single island, or old-style declared islands — exactly as before.

        It is **derived**, not a document key: nothing serialises it, so asking
        changes no byte of any spec (an old document keeps its digest, and with it
        every plan compiled from it), and a spec built by hand in memory answers
        the same way as one read from a file.
        """
        return any(
            island.group or island.owner or island.kind or island.side
            for island in (self.islands or ())
        )

    def locked_part_ids(self) -> list[str]:
        return [lock.part_id for lock in self.user_locks]

    def page_locks(self) -> list[UserLock]:
        """The locks measured on the page (057 sec.3), in document order."""
        return [lock for lock in self.user_locks if lock.is_page]

    def side_for(self, role: str) -> str:
        """The preferred side for a role, or "" when the spec has no preference."""
        return self.side_preferences.get(role, "")

    def module(self, module_id: str) -> PresentationModule | None:
        """The module with this id, or ``None``."""
        for item in self.modules:
            if item.id == module_id:
                return item
        return None

    def modules_of_part(self, part_id: str) -> list[str]:
        """Every module that claims this part — one, none, or the contradiction."""
        return [item.id for item in self.modules if part_id in item.parts]

    def declared_part_ids(self) -> list[str]:
        """Every part this document names, in first-mention order, no repeats.

        The parts come from the modules — that is where a presentation spec
        names its parts — and this is the reference set the island partition is
        checked against (520j). One definition, used by the parse
        (:func:`boardwise.core.islands.parse_islands`) and by
        :meth:`effective_islands`, so the implicit island and the rule that
        refuses an incomplete partition cannot disagree about which parts exist.
        """
        return declared_part_ids(module.parts for module in self.modules)

    def effective_islands(self) -> list[LayoutIsland]:
        """The islands the layout reads: the declared ones, or the implicit one.

        A spec that states no `islands` is a spec whose parts are **one block** —
        the default this batch exists to preserve. Returning that as a real
        island rather than as `None` is the whole point of the method: every
        consumer gets one shape, so no consumer can forget the case, and the
        single-island path is the same code as the multi-island one.
        """
        if self.islands is not None:
            return list(self.islands)
        return [implicit_island(self.declared_part_ids())]

    def island_of_part(self, part_id: str) -> str | None:
        """The island that owns this part, or ``None`` when none does."""
        for island in self.effective_islands():
            if part_id in island.parts:
                return island.id
        return None

    def sides_for_module(self, module: PresentationModule) -> dict[str, str]:
        """The sides a module draws with: the document's, overridden by its own."""
        merged = dict(self.side_preferences)
        merged.update(module.side_preferences)
        return merged

    @property
    def stated_side_preferences(self) -> dict[str, str]:
        """The `sidePreferences` entries the **document** wrote (670, 645-B-04).

        `side_preferences` is filled with :data:`DEFAULT_SIDE_PREFERENCES` at
        construction, so an entry carrying the default value may be a statement
        the author made or one the parser filled in — and only the first kind can
        be a *dead* preference (a line that asks for the side already used) that
        a reader needs told about. `from_dict` records what was actually written
        here.

        Deliberately **not** a dataclass field: it is provenance, not document
        content. `to_jsonable()` keeps writing the effective map byte for byte,
        dataclass equality and the pinned field tail (548J/653) do not move, and
        a spec built by hand answers `{}` — an unstored statement is not a
        statement this build can accuse anyone of.
        """
        return getattr(self, "_stated_side_preferences", {})

    def main_path_edges(self) -> list[FlowEdge]:
        """The flow edges marked `mainPath` (056 sec.2's whole-wire exception)."""
        return [edge for edge in self.flow if edge.main_path]

    # --------------------------------------------------------------- JSON

    def to_jsonable(self) -> dict[str, Any]:
        """Coordinates appear exactly once, under `userLocks`.

        The per-module `grammarRef` / `presentation` and the top-level `flow`
        are written **only when stated**: a document that says nothing new
        serialises exactly as it did before the page layer existed, which is what
        keeps an existing spec's digest (and therefore every plan compiled from
        it) byte-identical (053B's scene hashes are a contract). `islands`
        follows the same rule for the same reason (520j): a spec that states no
        islands hashes — and therefore compiles — to exactly what it did before
        this key existed.

        An **archipelago** is checked against
        :func:`boardwise.core.islands.validate_archipelago_structure` first, so a
        spec that only half-stamps its islands (or mixes the two readings) is
        refused here rather than written out as JSON its own
        :meth:`from_dict` would reject. Legacy specs get no new check: their
        islands are the 520j reading and this batch changes no byte of them.
        """
        if self.is_archipelago:
            try:
                validate_archipelago_structure(self.modules, self.islands or ())
            except IslandError as exc:
                raise PresentationSpecError(f"$.{exc}") from exc
        return {
            "kind": PRESENTATION_SPEC_KIND,
            "specVersion": self.spec_version,
            "modules": [_module_json(module) for module in self.modules],
            **(
                {"islands": [_island_json(island) for island in self.islands]}
                if self.islands is not None
                else {}
            ),
            **(
                {"flow": [
                    {"from": edge.from_module, "to": edge.to_module,
                     "mainPath": edge.main_path}
                    for edge in self.flow
                ]}
                if self.flow
                else {}
            ),
            # 633B-05: written only when stated — a document that shares nothing
            # serialises exactly as it did before the key existed.
            **(
                {"sharedParts": list(self.shared_parts)}
                if self.shared_parts
                else {}
            ),
            **(
                {"moduleOrder": list(self.module_order)}
                if self.module_order
                else {}
            ),
            **(
                {"moduleColumns": self.module_columns}
                if self.module_columns
                else {}
            ),
            # 548D: written only when stated, like every opt-in above — an old
            # document keeps its bytes, digest and drawing. The object carries
            # the strategy and no sixth key: the schema is closed.
            **(
                {"pageArrangement": {"strategy": self.page_arrangement.strategy}}
                if self.page_arrangement is not None
                else {}
            ),
            **(
                {"flagLeadLimit": self.flag_lead_limit}
                if self.flag_lead_limit
                else {}
            ),
            **(
                {"gndClustering": {"radius": self.gnd_cluster_radius}}
                if self.gnd_cluster_radius
                else {}
            ),
            # 548M: the rail statement is written only when it was stated, so a
            # document that does not write it keeps its bytes, digest and drawing.
            **(
                {"railClustering": {"radius": self.rail_cluster_radius}}
                if self.rail_cluster_radius
                else {}
            ),
            # 543B: written only when stated, like every opt-in switch above —
            # an old document keeps its bytes, digest and drawing.
            **(
                {
                    "serviceLayout": {
                        "pinGap": self.service_layout.pin_gap,
                        **(
                            {"localSeats": True}
                            if self.service_layout.local_seats
                            else {}
                        ),
                    }
                }
                if self.service_layout is not None
                else {}
            ),
            "mainPaths": [_path_json(path) for path in self.main_paths],
            "feedbackPaths": [_path_json(path) for path in self.feedback_paths],
            "portRoles": dict(self.port_roles),
            "grammarRef": self.grammar_ref,
            "directWiringObligations": [
                {"nets": list(item.nets), "note": item.note}
                for item in self.direct_wiring_obligations
            ],
            # Written only when stated: a spec that names no local-label
            # exception has to serialise exactly as it did before the key
            # existed, or the digest a plan pins would move under every
            # existing document.
            **(
                {"localLabelObligations": [
                    {"nets": list(item.nets), "note": item.note}
                    for item in self.local_label_obligations
                ]}
                if self.local_label_obligations
                else {}
            ),
            # 548B1: written only when stated, like every opt-in above — a
            # document that names no series arm keeps its bytes and digest, and
            # `[]` is the same statement as no key at all, so it is not written
            # either (a canonical JSON with `"seriesBranches": []` would move
            # every existing spec's digest for a document that says nothing new).
            **(
                {"seriesBranches": [
                    _series_branch_json(branch) for branch in self.series_branches
                ]}
                if self.series_branches
                else {}
            ),
            # 548D3X3A: written only when stated, on the same terms — a document
            # that names no panel keeps its bytes and digest, and `[]` is the
            # same statement as no key at all, so it is not written either.
            **(
                {"panelGroups": [
                    _panel_group_json(group) for group in self.panel_groups
                ]}
                if self.panel_groups
                else {}
            ),
            # 548J: written only when stated, on the same terms — a document that
            # names no service group keeps its bytes and digest, and `[]` is the
            # same statement as no key at all, so it is not written either.
            **(
                {"serviceGroups": [
                    _service_group_json(group) for group in self.service_groups
                ]}
                if self.service_groups
                else {}
            ),
            **(
                {"flagShareGroups": [
                    _flag_share_group_json(group)
                    for group in self.flag_share_groups
                ]}
                if self.flag_share_groups
                else {}
            ),
            "labelPolicy": {
                "local": self.label_policy.local,
                "crossModule": self.label_policy.cross_module,
                "highFanout": self.label_policy.high_fanout,
                **(
                    {"stub": self.label_policy.stub}
                    if self.label_policy.stub != LABEL_STUB_AUTO
                    else {}
                ),
                # 053f: the two label switches are written only when stated —
                # a document that names no stub minimum and no row model has to
                # serialise exactly as it did before these keys existed.
                **(
                    {"stubMin": self.label_policy.stub_min}
                    if self.label_policy.stub_min
                    else {}
                ),
                # 548K: the stub-lane switch is written only when true — a
                # document that does not ask for it has to serialise exactly as
                # it did before the key existed.
                **(
                    {"stubLaneReserve": True}
                    if self.label_policy.stub_lane_reserve
                    else {}
                ),
                **(
                    {"rowModel": self.label_policy.row_model}
                    if self.label_policy.row_model != LABEL_ROW_MODEL_ANCHORED
                    else {}
                ),
            },
            "sidePreferences": dict(self.side_preferences),
            "userLocks": [_lock_json(lock) for lock in self.user_locks],
            # Written only when stated (053d): a document that names no part text
            # side has to serialise exactly as it did before this key existed, or
            # the digest a plan pins would move under every existing document.
            **(
                {"partTexts": dict(self.part_texts)}
                if self.part_texts
                else {}
            ),
            # 053S: written only when stated, for the same reason every switch
            # above is — an old document keeps its digest, and with it every plan
            # compiled from it.
            **(
                {"textPlacement": self.text_placement}
                if self.text_placement
                else {}
            ),
        }

    @classmethod
    def from_dict(cls, payload: Any) -> PresentationSpec:
        _refuse_coordinates(payload, "$")
        root = _object(payload, "$")
        _check_keys(root, _TOP_KEYS, "$")
        kind = root.get("kind", PRESENTATION_SPEC_KIND)
        if kind != PRESENTATION_SPEC_KIND:
            # 633B-03: `kind` was read by nothing, so another document's label was
            # accepted and `to_jsonable()` rewrote it into this one's — a document
            # of one kind washed into a document of another.
            raise PresentationSpecError(
                f"$.kind is {kind!r}, this build reads {PRESENTATION_SPEC_KIND} — a "
                "document of another kind is not this document with a different label"
            )
        version = root.get("specVersion", PRESENTATION_SPEC_VERSION)
        if version != PRESENTATION_SPEC_VERSION:
            raise PresentationSpecError(
                f"$.specVersion is {version!r}, this build reads "
                f"{PRESENTATION_SPEC_VERSION} — regenerate the spec"
            )
        modules = _modules_from(root)
        # Islands after modules, and not merely in this order: an island's parts
        # are checked against the parts the modules name, so the modules have to
        # be read first. Nothing else in this parse depends on the order.
        # Panel groups are checked against the series arms' parts (one part may
        # not be both), so the arms are read first as well — and the service
        # groups are read after the panels, because a part may sit in one
        # statement only and the later reader is the one that names the clash.
        series_branches = _series_branches_from(root)
        panel_groups = _panel_groups_from(root, modules, series_branches)
        spec = cls(
            modules=modules,
            islands=_islands_from(root, modules),
            flow=_flow_from(root, modules),
            shared_parts=_shared_parts_from(root, modules),
            module_order=_module_order_from(root, modules),
            module_columns=_module_columns(root),
            page_arrangement=_page_arrangement(root),
            flag_lead_limit=_flag_lead_limit(root),
            gnd_cluster_radius=_gnd_clustering(root),
            rail_cluster_radius=_rail_clustering(root),
            service_layout=_service_layout(root),
            main_paths=_paths_from(root, "mainPaths"),
            feedback_paths=_paths_from(root, "feedbackPaths"),
            port_roles=_port_roles(root),
            grammar_ref=_grammar(root),
            direct_wiring_obligations=_obligations_from(root),
            local_label_obligations=_local_labels_from(root),
            label_policy=_label_policy(root),
            side_preferences=_side_preferences(root),
            user_locks=_locks_from(root),
            part_texts=_part_texts_from(root, modules),
            text_placement=_text_placement(root),
            series_branches=_series_branches_from(root),
            panel_groups=panel_groups,
            service_groups=_service_groups_from(
                root, modules, series_branches, panel_groups
            ),
            flag_share_groups=_flag_share_groups_from(root),
        )
        # 670 (645-B-04): `_side_preferences` filled the four defaults in above,
        # so the effective map cannot say which entries the author wrote. Record
        # that provenance beside it — as an instance attribute, not a field, for
        # the reasons the property gives.
        spec._stated_side_preferences = _stated_side_preferences(root)
        return spec

    def dump(self, path: str | Path) -> None:
        Path(path).write_text(
            json.dumps(self.to_jsonable(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path: str | Path) -> PresentationSpec:
        """Read a spec file. Every failure is a :class:`PresentationSpecError`."""
        source = Path(path)
        try:
            text = source.read_text(encoding="utf-8")
        except OSError as exc:
            raise PresentationSpecError(f"{source}: cannot be read ({exc})") from exc
        try:
            payload = json.loads(text)
        except ValueError as exc:
            raise PresentationSpecError(f"{source}: is not JSON ({exc})") from exc
        try:
            return cls.from_dict(payload)
        except PresentationSpecError as exc:
            raise PresentationSpecError(f"{source}: {exc}") from exc

    def sha256(self) -> str:
        """Digest of the canonical form — the second hash a LayoutPlan pins."""
        return presentation_sha256(self)


def presentation_sha256(spec: PresentationSpec) -> str:
    """sha256 of the spec's canonical JSON (see :func:`circuitspec.spec_sha256`)."""
    text = json.dumps(
        spec.to_jsonable(), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main_path_wire(
    spec: PresentationSpec, net_class: str | None, modules: Sequence[str]
) -> bool:
    """Is this crossing net **one whole wire** on the page, rather than a name?

    A net that crosses a module boundary is stated by its name at both ends — a
    flag for a ground or a rail, a label otherwise (:class:`LabelPolicy`'s
    ``crossModule``). The one exception is the flow edge the presentation itself
    marks ``mainPath``: that mark asks for **one run** from port to port
    (056 sec.2), which a name at each end cannot keep. 069 sec.7 keeps a *rail*
    on the same terms — "a rail is a bus at any fan-out": the member count that
    used to decide it is gone, and the flag is what 岳 reads. A **ground is never
    a wire**, so a `mainPath` mark on one is refused and named rather than
    quietly downgraded (056 sec.3).

    This function is the **single source** of that decision (096), and the two
    callers ask it instead of keeping a copy: the page compiler picks each
    port's style with it (`pagecompiler._net_style`), and the page checker
    decides with it which cross-module wire may satisfy a ``mainPath`` edge
    (`readability._check_main_paths`). The copy the checker used to keep —
    "`power` with more than `high_fanout` members is a bus" — is exactly what
    made the same net a wire to the compiler and a bus to the checker, so a
    four-member rail marked `mainPath` was drawn as a wire and refused in the
    same pass.

    ``modules`` are the modules that own the net (the rule needs exactly two),
    and ``net_class`` is the net's class in the circuit — ``None`` for a net the
    circuit does not state, which the compiler refuses elsewhere rather than
    here.
    """
    if net_class == "gnd":
        return False
    pair = set(modules)
    return len(pair) == 2 and any(
        edge.main_path and {edge.from_module, edge.to_module} == pair
        for edge in spec.flow
    )


# ------------------------------------------------------------------ readers


def _path_json(path: PresentationPath) -> dict[str, Any]:
    out: dict[str, Any] = {"id": path.id, "chain": list(path.chain), "note": path.note}
    # 700H: written only when stated, like every opt-in above — a document that
    # names no attachment keeps its bytes and digest, and `[]` is the same
    # statement as no key at all.
    if path.attachments:
        out["attachments"] = [
            {"part": item.part, "pin": item.pin, "side": item.side}
            for item in path.attachments
        ]
    return out


def _series_branch_json(branch: SeriesBranch) -> dict[str, Any]:
    """One series arm — exactly the five keys, in the reading order (548B1)."""
    return {
        "id": branch.id,
        "from": branch.from_net,
        "to": branch.to_net,
        "parts": list(branch.parts),
        "middleNet": branch.middle_net,
    }


def _panel_group_json(group: PanelGroup) -> dict[str, Any]:
    """One panel — the closed four keys, branches in the declared read order.

    The branch order is the statement (the row count is derived from it), so it
    is written in document order and never sorted; `columns` is written as
    stated because it is the reading count the document chose.
    """
    return {
        "id": group.id,
        "side": group.side,
        "columns": group.columns,
        "branches": [
            {"from": branch.from_net, "to": branch.to_net, "part": branch.part}
            for branch in group.branches
        ],
    }


def _service_group_json(group: ServiceGroup) -> dict[str, Any]:
    """One service group — the closed two keys, branches in declared order (548J).

    The branch order is the statement (the terminal row and every downstream
    seat are derived from it), so it is written in document order and never
    sorted. Each branch is exactly the three electrical keys, in the order the
    contract writes them.
    """
    return {
        "id": group.id,
        "branches": [
            {"part": branch.part, "from": branch.from_net, "to": branch.to_net}
            for branch in group.branches
        ],
    }


def _flag_share_group_json(group: FlagShareGroups) -> dict[str, Any]:
    """Pins constrained to share flags, in their declared group order.

    Unlisted pins keep the existing grouping strategy.
    """
    return {
        "net": group.net,
        "groups": [list(members) for members in group.groups],
    }


def _lock_json(lock: UserLock) -> dict[str, Any]:
    """One lock, in the shape its scope has.

    A module lock serialises exactly as every lock did before 057 (no `scope`
    key): a spec that says nothing new keeps its digest, and with it every plan
    compiled from it (the same rule the module overrides and `flow` follow). A
    page lock states its scope and no rotation — it pins a position.
    """
    if lock.is_page:
        return {"partId": lock.part_id, "x": lock.x, "y": lock.y, "scope": lock.scope}
    return {
        "partId": lock.part_id,
        "x": lock.x,
        "y": lock.y,
        "rotation": lock.rotation,
    }


def _module_json(module: PresentationModule) -> dict[str, Any]:
    """One module, with its overrides written only when it states them."""
    out: dict[str, Any] = {"id": module.id, "parts": list(module.parts)}
    # 645-A-02: a document that said nothing about `role` gets nothing written
    # back — an omitted key and `"role": ""` are two different statements and
    # only one of them was in the file. A role that says something is always
    # written (a `str` that holds text is never dropped silently, whatever the
    # flag says), and an explicitly stated `""` is written too: that module did
    # say "my role is the empty string".
    if module.role_stated or module.role:
        out["role"] = module.role
    if module.grammar_ref:
        out["grammarRef"] = module.grammar_ref
    if module.side_preferences:
        out["presentation"] = {"sidePreferences": dict(module.side_preferences)}
    if module.branch_order:
        out["branchOrder"] = list(module.branch_order)
    if module.core:
        out["core"] = module.core
    # 548L: written only when stated, so a document that declares no free part
    # keeps its bytes, digest and every plan compiled from it.
    if module.free_parts:
        out["freeParts"] = list(module.free_parts)
    if module.attach is not None:
        out["attach"] = _attach_json(module.attach)
    return out


def _attach_json(attach: ModuleAttach) -> dict[str, Any]:
    """One attach, with its two defaults written only when they are stated.

    Same rule every optional key here follows: a document that says `{"to":
    "ch343"}` asked for the default side and gap, and writing them back would be
    a statement it never made — while a document that states neither the whole
    `attach` key nor its defaults keeps every byte it had before 053c.
    """
    out: dict[str, Any] = {"to": attach.to}
    if attach.side != ATTACH_SIDE_DEFAULT:
        out["side"] = attach.side
    if attach.gap != ATTACH_GAP_DEFAULT:
        out["gap"] = attach.gap
    return out


def _island_json(island: LayoutIsland) -> dict[str, Any]:
    """One island, with its optional fields written only when it states them.

    Same rule as a module's overrides: `role`, `name` and 536's archipelago keys
    (`group` / `owner` / `kind` / `side`) are optional, so an island that states
    none of them writes none of them and reads back as `""` — an old spec's
    islands stay byte-shaped exactly as before the archipelago fields existed.
    (A spec that states no islands at all writes no `islands` key — see
    :meth:`PresentationSpec.to_jsonable`.)
    """
    out: dict[str, Any] = {"id": island.id, "parts": list(island.parts)}
    if island.role:
        out["role"] = island.role
    if island.name:
        out["name"] = island.name
    if island.group:
        out["group"] = island.group
    if island.owner:
        out["owner"] = island.owner
    if island.kind:
        out["kind"] = island.kind
    if island.side:
        out["side"] = island.side
    return out


def _islands_from(
    root: dict[str, Any], modules: Sequence[PresentationModule]
) -> list[LayoutIsland] | None:
    """Read `islands`, or ``None`` for "this document states none".

    All of the reading is :func:`boardwise.core.islands.parse_islands`' — this
    function is the boundary that hands it the reference set (the parts the
    modules name), the modules themselves (536's archipelago check reads a child
    island's group, owner and core off them), and translates its refusal into
    this module's error, so a caller of :meth:`PresentationSpec.load` sees one
    error type whatever part of the document was wrong. ``None`` means the
    *implicit* island downstream, and never reaches further than
    :meth:`PresentationSpec.effective_islands`.
    """
    try:
        return parse_islands(
            root.get("islands"),
            declared_part_ids(m.parts for m in modules),
            modules=modules,
        )
    except IslandError as exc:
        raise PresentationSpecError(f"$.{exc}") from exc


def _modules_from(root: dict[str, Any]) -> list[PresentationModule]:
    out: list[PresentationModule] = []
    seen: set[str] = set()
    # 565e S4-2: the document's grammar is the fallback for a module that states
    # none. Read once and only when a declared `freeParts` actually needs it, so
    # a document without that key keeps the refusal order it has always had.
    document_grammar: str | None = None
    # 633B-06: **reverted** (see the report). 岳's reading was (b) — a missing key
    # refused, `[]` accepted — but the measurement says "absent" is this repo's own
    # shorthand for an empty presentation: 174 of 2688 tests build one that way.
    # Making the distinction mean something is a repo-wide fixture sweep, not a
    # boundary check, so the status quo stands until it is paid deliberately.
    for index, item in enumerate(_list(root.get("modules"), "modules")):
        spot = f"modules[{index}]"
        body = _object(item, spot)
        _check_keys(body, _MODULE_KEYS, spot)
        module_id = _text(body.get("id"), f"{spot}.id", required=True)
        if module_id in seen:
            raise PresentationSpecError(
                f"{spot}.id is {module_id!r}, already used — one id is one module"
            )
        seen.add(module_id)
        parts = _text_list(body.get("parts"), f"{spot}.parts")
        repeats = sorted({name for name in parts if parts.count(name) > 1})
        if repeats:
            # 633B-08: `module.parts` kept both copies while `declared_part_ids`
            # kept one, so every consumer walking `module.parts` saw the part twice.
            raise PresentationSpecError(
                f"{spot}.parts repeats part(s) "
                f"{', '.join(repr(name) for name in repeats)} — a part named "
                "twice in one module is one part read twice"
            )
        if not parts:
            raise PresentationSpecError(
                f"{spot}.parts is empty — a module with no parts is a caption, "
                "not a group the layout can place"
            )
        # 645-A-02: `body.get` cannot tell an absent `role` from `"role": null`,
        # and both mean "this module does not discuss its role"; only a real
        # string (including `"role": ""`) is a statement. `_module_json` reads
        # this back as the difference between writing the key and leaving it out.
        stated_role = body.get("role")
        module = PresentationModule(
            id=module_id,
            parts=parts,
            # 633B-02, 岳 2026-11-28 (b): nothing in this build reads a module's
            # `role` — `pagecompiler.py` passes it through and `_module_json`
            # writes it back, and that is the whole reader set. A **required**
            # field nobody reads makes every document state something that cannot
            # be wrong and cannot be right, so it is optional free text now. A
            # misspelt value is still stored and still unread; what changed is
            # that a document may say nothing.
            role=_text(stated_role, f"{spot}.role"),
            role_stated=stated_role is not None,
            grammar_ref=_module_grammar(body.get("grammarRef"), f"{spot}.grammarRef"),
            side_preferences=_module_presentation(body.get("presentation"), spot),
            branch_order=_module_branch_order(body.get("branchOrder"), spot, parts),
            core=_module_core(body.get("core"), f"{spot}.core"),
            free_parts=_module_free_parts(
                body.get("freeParts"), f"{spot}.freeParts", parts
            ),
            attach=_module_attach(body.get("attach"), spot, module_id),
        )
        _check_declaration_roles(module, spot)
        if module.free_parts:
            if document_grammar is None:
                document_grammar = _grammar(root)
            grammar_name = module.grammar_ref or document_grammar
            source = (
                f"modules[{module_id}].grammarRef" if module.grammar_ref
                else "$.grammarRef"
            )
            consumers = " and ".join(repr(name) for name in _FREE_PART_GRAMMARS)
            if not grammar_name:
                raise PresentationSpecError(
                    f"{spot}.freeParts is declared, but no drawing grammar is "
                    f"stated ({source} is empty) — freeParts is only consumed by "
                    f"{consumers}; with no grammar it would be accepted and "
                    "silently dropped"
                )
            if grammar_name not in _FREE_PART_GRAMMARS:
                raise PresentationSpecError(
                    f"{spot}.freeParts is declared, but the effective grammar is "
                    f"{grammar_name!r} ({source}) — freeParts is only consumed by "
                    f"{consumers}; under {grammar_name!r} it would be accepted "
                    "and silently dropped, so state one of those two grammars or "
                    "remove freeParts"
                )
        out.append(module)
    _check_attachments(out)
    return out


def _check_declaration_roles(
    module: PresentationModule, spot: str
) -> None:
    """565e S4-1: one part has one role — ``core`` and ``freeParts`` are exclusive.

    Both keys are read from the *same* module, so the clash is a fact about this
    document alone and belongs here rather than in a grammar: ``core`` says the
    part is what the others hang off, ``freeParts`` says the part binds no core
    role, and the two readings cannot both be honoured. It used to surface only
    as an unrelated refusal (a two-terminal part cannot be a core) or not at all
    (a multi-pin part, or the page path), which is the silent face 565e closes.

    A part named twice in ``freeParts`` is already refused by
    :func:`_module_free_parts`; this is the cross-key half.
    """
    if not module.core or module.core not in module.free_parts:
        return
    free_index = module.free_parts.index(module.core)
    raise PresentationSpecError(
        f"{spot}.core is {module.core!r}, and {spot}.freeParts[{free_index}] names "
        f"the same part — one part has one role: modules[{module.id}].core makes it "
        f"the module's core, modules[{module.id}].freeParts[{free_index}] makes it "
        "a free branch, and a document cannot say both"
    )



def _module_attach(
    value: Any, where: str, module_id: str
) -> ModuleAttach | None:
    """One module's `attach`, or ``None`` for "the page places it on its own".

    Only what this document can decide is decided here: that `to` names a
    string, that `side` is one of the four sides and `gap` a positive finite
    number. Whether `to` names *another module of this document*, and whether the
    relation is one level deep, needs the whole module list — that half is
    :func:`_check_attachments`. Every refusal names the module and the key, so a
    caller does not have to guess which entry of a five-module list is wrong.
    """
    if value is None:
        return None
    body = _object(value, f"{where}.attach")
    _check_keys(body, _ATTACH_KEYS, f"{where}.attach")
    to = _text(body.get("to"), f"{where}.attach.to", required=True)
    side = ATTACH_SIDE_DEFAULT
    if "side" in body:
        side = _text(body.get("side"), f"{where}.attach.side", required=True)
        if side not in ATTACH_SIDES:
            raise PresentationSpecError(
                f"module {module_id!r}: attach.side is {side!r}; the sides are "
                + ", ".join(repr(item) for item in ATTACH_SIDES)
                + " — a side is one of the host's four edges, not a place"
            )
    gap = ATTACH_GAP_DEFAULT
    if "gap" in body:
        gap = _number(body.get("gap"), f"{where}.attach.gap")
        if gap <= 0:
            raise PresentationSpecError(
                f"module {module_id!r}: attach.gap is {gap:g}; the gap is the clear "
                "space between the host's frame and this module's, so it is a "
                "positive number of canvas units"
            )
    return ModuleAttach(to=to, side=side, gap=gap)


def _check_attachments(modules: Sequence[PresentationModule]) -> None:
    """The cross-module half of `attach`: one host, one level, no self, and real.

    Read after the whole list, because every rule here is a fact about the other
    entries. All four are refusals rather than repairs: a page compiler that
    silently dropped an attach (or silently re-pointed one) would draw a page the
    document does not describe.
    """
    known = {module.id for module in modules}
    attached = {module.id: module.attach for module in modules
                if module.attach is not None}
    hosts: dict[str, str] = {}
    for module in modules:
        attach = module.attach
        if attach is None:
            continue
        if attach.to not in known:
            raise PresentationSpecError(
                f"module {module.id!r}: attach.to is {attach.to!r}, and no module "
                "has that id — `to` names the host module of this same document"
            )
        if attach.to == module.id:
            raise PresentationSpecError(
                f"module {module.id!r}: attach.to is {module.id!r} — a module "
                "cannot be attached to itself"
            )
        if attach.to in attached:
            raise PresentationSpecError(
                f"module {module.id!r}: attach.to is {attach.to!r}, which is itself "
                f"attached (to {attached[attach.to].to!r}) — attach is one level "
                "deep: an attached module cannot be a host"
            )
        if attach.to in hosts:
            raise PresentationSpecError(
                f"module {module.id!r}: attach.to is {attach.to!r}, already the host "
                f"of module {hosts[attach.to]!r} — one host carries at most one "
                "attached module"
            )
        hosts[attach.to] = module.id


def _module_core(value: Any, where: str) -> str:
    """A module's stated core, or ``""`` for "not stated".

    098 §一: the core is the group's own part, so the only thing this document can
    decide about it is that it is a part id written down — whether the circuit
    declares it, and whether it carries enough pins to be the part the others hang
    off, are readings of the *circuit* and belong to the grammar (the same split
    `branchOrder` uses, and the same reason the module's `parts` are not
    cross-checked here).
    """
    if value is None or value == "":
        return ""
    return _text(value, where, required=True)


def _module_branch_order(
    value: Any, where: str, parts: Sequence[str]
) -> list[str]:
    """A module's stated branch order, checked against its own ``parts``.

    Two things are decidable from this document alone, and both are refused here
    rather than left to the grammar: a designator named twice ("one branch has
    one place in the order") and a designator the module's own ``parts`` does not
    list — the order is stated over *this* group, and a designator from outside
    it is a statement about somebody else's parts. Whether a named part is a
    *branch* at all is a reading of the circuit (the topology), so that half
    belongs to the grammar and is refused there (088b §二).
    """
    designators = _text_list(value, f"{where}.branchOrder")
    if not designators:
        return []
    seen: set[str] = set()
    for index, designator in enumerate(designators):
        spot = f"{where}.branchOrder[{index}]"
        if designator in seen:
            raise PresentationSpecError(
                f"{spot} is {designator!r}, already named — one branch has one "
                "place in the order, and a repeat says two different things "
                "about where it goes"
            )
        seen.add(designator)
        if designator not in parts:
            raise PresentationSpecError(
                f"{spot} is {designator!r}, which {where}.parts does not list "
                f"({', '.join(parts)}) — the order is stated over this group's "
                "own parts, and a designator outside it is a statement about "
                "another group's drawing"
            )
    return designators


def _module_free_parts(
    value: Any, where: str, parts: Sequence[str]
) -> list[str]:
    """A module's declared free parts, checked against its own ``parts`` (548L).

    ``freeParts`` is the engineer's statement that some of **this group's**
    two-terminal branches belong to the island but bind no core role. Two facts
    are decidable from the document alone and are refused here rather than left
    to the grammar: a part the module's own ``parts`` does not list (a free part
    of somebody else's group is a statement about another drawing) and the same
    part named twice ("one part is declared once"). Whether a named part is
    really two-terminal is a property of the circuit, so that half belongs to
    the grammar and is refused there as `circuit-invalid` (never silently
    ignored). An empty list is the default and is not serialised.
    """
    designators = _text_list(value, f"{where}")
    if not designators:
        return []
    seen: set[str] = set()
    for index, designator in enumerate(designators):
        spot = f"{where}[{index}]"
        if designator in seen:
            raise PresentationSpecError(
                f"{spot} is {designator!r}, already named — one part is declared "
                "free once, and a repeat says two different things about it"
            )
        seen.add(designator)
        if designator not in parts:
            raise PresentationSpecError(
                f"{spot} is {designator!r}, which this module's parts does not "
                f"list ({', '.join(parts)}) — freeParts is stated over this "
                "module's own parts, and a designator outside it is a statement "
                "about another module's branches"
            )
    return designators


def _module_grammar(value: Any, where: str) -> str:
    """A module's own grammar, or "" for "the document's"."""
    if value is None or value == "":
        return ""
    grammar = _text(value, where, required=True)
    if grammar not in GRAMMARS:
        raise PresentationSpecError(
            f"{where} is {grammar!r}; this build knows {', '.join(GRAMMARS)} — a "
            "module states one of them or states nothing and inherits the "
            "document's grammarRef"
        )
    return grammar


def _module_presentation(value: Any, where: str) -> dict[str, str]:
    """A module's `presentation` overrides: this build reads side preferences."""
    if value is None:
        return {}
    body = _object(value, f"{where}.presentation")
    _check_keys(body, MODULE_PRESENTATION_KEYS, f"{where}.presentation")
    raw = body.get("sidePreferences")
    if raw is None:
        return {}
    sides = _object(raw, f"{where}.presentation.sidePreferences")
    out: dict[str, str] = {}
    for role, side in sides.items():
        if role not in SIDE_PREFERENCE_ROLE_KEYS:
            # 633B-01: the module-level override is the same map and the same
            # vocabulary; a typo here was accepted for the same reason.
            raise PresentationSpecError(
                f"{where}.presentation.sidePreferences.{role} is not a key this "
                f"build asks for; expected one of "
                f"{', '.join(SIDE_PREFERENCE_ROLE_KEYS)} — a module override is "
                "read by role word or by net class, so a key outside that "
                "vocabulary would be stored and never asked for"
            )
        if side not in SIDES:
            raise PresentationSpecError(
                f"{where}.presentation.sidePreferences.{role} is {side!r}; "
                f"expected one of {', '.join(SIDES)}"
            )
        out[str(role)] = side
    return out


def _flow_from(
    root: dict[str, Any], modules: Sequence[PresentationModule]
) -> list[FlowEdge]:
    """The module-level flow edges, in the two forms the spec accepts.

    A plain pair (``["pwr", "sense"]``) states direction and nothing else, and
    the object form adds the one thing a pair cannot carry — `mainPath`. Both
    normalise to :class:`FlowEdge`, so the compiler reads one shape.
    """
    out: list[FlowEdge] = []
    known = {module.id for module in modules}
    seen: set[tuple[str, str, bool]] = set()
    for index, item in enumerate(_list(root.get("flow"), "flow")):
        spot = f"flow[{index}]"
        if isinstance(item, list):
            if len(item) != 2:
                raise PresentationSpecError(
                    f"{spot} is a list of {len(item)} entr(ies); the short form of "
                    "a flow edge is a pair ['<from module>', '<to module>'] — the "
                    "object form {'from': …, 'to': …, 'mainPath': …} carries the "
                    "main-path mark"
                )
            edge = FlowEdge(
                from_module=_text(item[0], f"{spot}[0]", required=True),
                to_module=_text(item[1], f"{spot}[1]", required=True),
            )
        else:
            body = _object(item, spot)
            _check_keys(body, _FLOW_EDGE_KEYS, spot)
            mark = body.get("mainPath", False)
            if not isinstance(mark, bool):
                raise PresentationSpecError(
                    f"{spot}.mainPath must be a boolean, got {mark!r}"
                )
            edge = FlowEdge(
                from_module=_text(body.get("from"), f"{spot}.from", required=True),
                to_module=_text(body.get("to"), f"{spot}.to", required=True),
                main_path=mark,
            )
        if edge.from_module == edge.to_module:
            raise PresentationSpecError(
                f"{spot} flows from {edge.from_module!r} to itself — a group does "
                "not feed itself, and an edge like this says nothing about order"
            )
        for name in (edge.from_module, edge.to_module):
            if name not in known:
                # 633B-04, 岳 2026-11-28 (a): an endpoint was never compared with
                # the modules this same document declares. The page path refused a
                # ghost edge by name and the single-module path skipped it, so one
                # document got two answers. It is a document defect: refuse it once,
                # here.
                raise PresentationSpecError(
                    f"{spot} names module {name!r}, which this presentation does not "
                    "declare — a flow edge is a statement about two of its own groups"
                )
        key = (edge.from_module, edge.to_module, edge.main_path)
        if key in seen:
            raise PresentationSpecError(
                f"{spot} repeats the edge "
                f"{edge.from_module!r} -> {edge.to_module!r}"
                + (" (mainPath)" if edge.main_path else "")
                + " — one direction is one edge"
            )
        seen.add(key)
        out.append(edge)
    return out


def _shared_parts_from(
    root: dict[str, Any], modules: Sequence[PresentationModule]
) -> list[str]:
    """The parts this document says it meant to place in more than one module.

    633B-05. A part named by two modules is not by itself a mistake on this repo's
    boards — 623's own report names exactly that shape — but it was the one
    statement with two readers: :meth:`PresentationSpec.declared_part_ids`
    de-dupes it on first mention while
    :meth:`PresentationSpec.modules_of_part` answers with both groups, and the
    page path only reported ``presentation-poor`` two stages later.

    So the document has to say it meant it, and this function refuses the
    statements that say nothing:

    * a listed part that is missing, or that only one module declares, is a
      declaration that says nothing — it would excuse a contradiction that does
      not exist;
    * 682: a **written** list that leaves out a part two or more modules claim.
      `[]` is a statement ("nothing is shared on purpose"), not a silence, so a
      partition that shares a part while the declaration says it shares nothing
      is one document with two answers about where that part sits. The refusal
      names the key, the part and every claiming group, because that pair of
      answers *is* the defect.

    The other direction — a part claimed by two or more modules and **not**
    listed, in a document whose `sharedParts` key is absent (or `null`, which
    633B-02 reads as "said nothing") — is *readable* here and refused later, by
    name: the boundary keeps the accept, and `drawcompiler._reference_failures`
    answers ``presentation-poor`` naming the part and both groups. That is the
    one ruling this key has (岳 J3): the document says which parts are shared
    **on purpose**, a reader that wants to tell "shared on purpose" from "two
    groups claim it" has this list plus `modules_of_part()`, and the diagnostic
    stays where eight tests construct the shape to prove it fires. A stated list
    is held to its own words above; silence is held by the compiler.
    """
    stated = root.get("sharedParts")
    listed = _text_list(stated, "sharedParts")
    repeats = sorted({name for name in listed if listed.count(name) > 1})
    if repeats:
        raise PresentationSpecError(
            f"$.sharedParts repeats part(s) "
            f"{', '.join(repr(name) for name in repeats)} — one part is named once"
        )
    claiming: dict[str, list[str]] = {}
    for module in modules:
        for part in module.parts:
            claiming.setdefault(part, []).append(module.id)
    for part in listed:
        owners = claiming.get(part)
        if not owners:
            raise PresentationSpecError(
                f"$.sharedParts names {part!r}, which no module declares — a shared "
                "part is still a part this document has to place"
            )
        if len(owners) < 2:
            raise PresentationSpecError(
                f"$.sharedParts names {part!r}, which only module {owners[0]!r} "
                "declares — a part in one group is not shared, and listing it would "
                "excuse a contradiction that does not exist"
            )
    # 633B-05, 岳 J3: an *undeclared* shared part is **not** refused here. Eight
    # tests in this repo build exactly that shape to prove the page compiler names
    # it (`presentation-poor`), and moving that diagnostic to the document boundary
    # would trade a named downstream failure for a load error in the middle of
    # someone's compile. So the key's job is the other direction: it says which
    # parts are shared *on purpose*, its own statements are checked strictly above,
    # and a reader that wants to tell "shared on purpose" from "two groups claim
    # it" has one place to ask instead of two guesses.
    #
    # 682: the exception above is for a **silent** key. A written list has made a
    # statement and cannot be read as silence: `"sharedParts": []` says "no part
    # is shared", so a part in two groups leaves `shared_parts == []` and
    # `modules_of_part(part) == [a, b]` both on the record — the two answers this
    # hole is about. Refusing here does not move the compiler's diagnostic: it
    # adds the half the compiler cannot see (whether the document *declared* the
    # sharing), and it fires only on a document whose own words contradict its own
    # partition. `null` keeps 633B-02's reading of "said nothing".
    if stated is not None:
        for part in sorted(claiming):
            owners = claiming[part]
            if len(owners) < 2 or part in listed:
                continue
            raise PresentationSpecError(
                f"$.sharedParts is {listed!r} but {part!r} is claimed by modules "
                + " and ".join(repr(name) for name in owners)
                + f" — one document, two answers about where {part!r} sits: the "
                "declaration omits it and the partition shares it. List it in "
                "$.sharedParts if the sharing is intended, or leave it in exactly "
                "one module; an absent key (or null) is a silence the compiler "
                "names later, a written list is held to its own words"
            )
    return listed


def _module_order_from(
    root: dict[str, Any], modules: Sequence[PresentationModule]
) -> list[str]:
    """The stated left-to-right / top-to-bottom module order, or ``[]``.

    A page order is a layout statement, not a circuit one: the decoupling islands
    of an IC can sit beside it without pretending they are a signal stage. When
    stated it must be a **permutation** of the modules — a short list would leave
    a module placed by a fallback the author did not state, and a typo would
    silently move the wrong group.
    """
    value = root.get("moduleOrder")
    if value is None:
        return []
    order = [
        _text(item, f"moduleOrder[{index}]", required=True)
        for index, item in enumerate(_list(value, "moduleOrder"))
    ]
    names = [module.id for module in modules]
    if len(order) != len(names) or sorted(order) != sorted(names):
        raise PresentationSpecError(
            "$.moduleOrder must list every module id exactly once: the modules "
            f"are {sorted(names)!r}, the order states {order!r}"
        )
    return order


def _part_texts_from(
    root: dict[str, Any], modules: Sequence[PresentationModule]
) -> dict[str, str]:
    """The stated side for each part's own text rows, or ``{}`` (053d).

    The set of parts a document may speak about is the set its **modules**
    declare — the same reference set `moduleOrder` and the islands are checked
    against — so a typo is a refusal that names the id rather than a side nobody
    reads. The sides are a closed vocabulary because the value travels straight
    into the compiler's line placer.
    """
    value = root.get("partTexts")
    if value is None:
        return {}
    body = _object(value, "partTexts")
    known = declared_part_ids(module.parts for module in modules)
    out: dict[str, str] = {}
    for part_id, side in body.items():
        spot = f"$.partTexts[{part_id!r}]"
        if part_id not in known:
            raise PresentationSpecError(
                f"{spot} names a part this document does not declare; the "
                f"modules declare {sorted(known)!r} — partTexts is checked "
                "against them, so a typo cannot silently move no text"
            )
        if side not in PART_TEXT_SIDES:
            raise PresentationSpecError(
                f"{spot} is {side!r}; expected one of "
                f"{', '.join(PART_TEXT_SIDES)} — a part's text side is a closed "
                "vocabulary and the two rows move together"
            )
        out[str(part_id)] = side
    return out


def _text_placement(root: dict[str, Any]) -> str:
    """The stated text-placement mode, or ``""`` (053S).

    Closed vocabulary on purpose: the value is a promise about **how** the page
    is written (the host's attribute API, `attributeMoves`), and a typo that was
    silently read as "default" would produce a drawing that looks fine and puts
    every text somewhere nobody declared. ``None``/absent is the historical
    reading and stays the only way to say nothing.
    """
    value = root.get("textPlacement")
    if value is None:
        return ""
    if not isinstance(value, str) or value not in TEXT_PLACEMENTS:
        raise PresentationSpecError(
            f"$.textPlacement is {value!r}; expected "
            f"{', '.join(repr(item) for item in TEXT_PLACEMENTS)} — the switch "
            "names how text lands, and an unknown mode is refused rather than "
            "read as the default"
        )
    return value


def _module_columns(root: dict[str, Any]) -> int:
    """The stated module-column count, or ``0`` (auto-search)."""
    value = root.get("moduleColumns")
    if value is None:
        return 0
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise PresentationSpecError(
            f"$.moduleColumns must be a positive integer, got {value!r}"
        )
    return value


def _flag_lead_limit(root: dict[str, Any]) -> float:
    """The stated flag-lead limit, or ``0`` (compiler default).

    053d fix r1: the value must be **finite** as well as positive. `NaN` and
    `Infinity` pass `value <= 0` (both comparisons are False) and would travel
    into `CompileBudget.flag_lead_limit`, where `_flag_anchor`'s
    `if length > limit` filter stops filtering — a document that says `NaN`
    would silently remove the 60-unit cap, while `to_jsonable`/`dump` wrote the
    bare literal back and the digest covered text that is not JSON.
    """
    value = root.get("flagLeadLimit")
    if value is None:
        return 0.0
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise PresentationSpecError(
            "$.flagLeadLimit must be a positive, finite number of canvas units, "
            f"got {value!r}"
        )
    return float(value)


def _clustering_radius(
    root: dict[str, Any], key: str, allowed: tuple[str, ...]
) -> float:
    """The stated clustering radius under ``key``, or ``0`` (none stated).

    Closed and strictly validated for the reason `_flag_lead_limit` is: the value
    travels into the compiler's budget, where a `NaN`/`Infinity` would make every
    pad-to-pad comparison false and silently put every pad in its own cluster. A
    document that states nothing gets ``0``, which is the reading every document
    written before the key existed had.

    053f's `gndClustering` and 548M's `railClustering` are the same statement
    about different net classes, so they are read by the same code; ``key`` is
    also what the refusal names, and the two key names are the whole difference
    between them.
    """
    value = root.get(key)
    if value is None:
        return 0.0
    body = _object(value, key)
    _check_keys(body, allowed, key)
    radius = body.get("radius")
    if (
        isinstance(radius, bool)
        or not isinstance(radius, (int, float))
        or not math.isfinite(radius)
        or radius <= 0
    ):
        raise PresentationSpecError(
            f"$.{key}.radius must be a positive, finite number of canvas "
            f"units, got {radius!r}"
        )
    return float(radius)


def _gnd_clustering(root: dict[str, Any]) -> float:
    """The stated ground-clustering radius, or ``0`` (no clustering, 053f)."""
    return _clustering_radius(root, "gndClustering", GND_CLUSTERING_KEYS)


def _rail_clustering(root: dict[str, Any]) -> float:
    """The stated rail-clustering radius, or ``0`` (no clustering, 548M).

    Byte-for-byte the same reading as :func:`_gnd_clustering`: one closed object,
    one positive finite `radius`, and nothing written when the key is absent.
    """
    return _clustering_radius(root, "railClustering", RAIL_CLUSTERING_KEYS)


def _service_layout(root: dict[str, Any]) -> ServiceLayout | None:
    """The stated service interval, or ``None`` when the document states none.

    A missing key is the historical reading and must stay a missing key: it is
    not written by :meth:`PresentationSpec.to_jsonable`, so every document
    compiled before 543B keeps its digest and its drawing. When stated, the
    object is closed and ``pinGap`` has to be a positive finite number of canvas
    units — a zero or negative gap would place the shunt on or through the host
    pin it serves, and a `NaN` would make the branch-distance comparison false.

    548D3C2: ``localSeats`` is a **boolean** or it is refused — ``0``/``1`` are
    integers that happen to be truthy, and a document that means "off" has to say
    so without relying on coercion. Omitting it means off, and off is not
    written back, so `{"pinGap": 30}` keeps its digest.
    """
    value = root.get("serviceLayout")
    if value is None:
        return None
    body = _object(value, "serviceLayout")
    _check_keys(body, SERVICE_LAYOUT_KEYS, "serviceLayout")
    gap = body.get("pinGap")
    if (
        isinstance(gap, bool)
        or not isinstance(gap, (int, float))
        or not math.isfinite(gap)
        or gap <= 0
    ):
        raise PresentationSpecError(
            "$.serviceLayout.pinGap must be a positive, finite number of canvas "
            f"units, got {gap!r}"
        )
    seats = body.get("localSeats", False)
    if not isinstance(seats, bool):
        raise PresentationSpecError(
            "$.serviceLayout.localSeats must be a boolean, got "
            f"{body.get('localSeats')!r}"
        )
    if seats and root.get("panelGroups"):
        # Both constructions ask for the same seats in two different ways, and
        # this build honours neither combination: a page that states both would
        # silently take the panel path and drop `localSeats` on the floor. It is
        # refused by name instead — the reader is told which two keys disagree,
        # not left to guess which one won.
        raise PresentationSpecError(
            "$.serviceLayout.localSeats: a page states either `panelGroups` or "
            "`serviceLayout.localSeats: true`, never both — the panel's own "
            "cells and the local service seats are two constructions, and this "
            "build does not merge them. Drop one of the two keys."
        )
    return ServiceLayout(pin_gap=float(gap), local_seats=seats)


def _page_arrangement(root: dict[str, Any]) -> PageArrangement | None:
    """The stated page arrangement, or ``None`` when the document states none.

    Closed on every side (548D): the object has one key, that key has one
    strategy, and anything else is refused with its path. A page box, a gap, a
    keep-out or a band would be geometry this document has no business carrying
    — the frames are the compiler's and the gap is ``budget.module_gap``'s — and
    an unknown strategy would promise a packing this build cannot carry out.
    Coordinates never reach this reader: :func:`_refuse_coordinates` runs on the
    raw payload before parsing, so an ``x`` smuggled in here is refused as a
    coordinate at ``$.pageArrangement.x``.

    Absent stays absent: :meth:`PresentationSpec.to_jsonable` does not write the
    key, so every document compiled before it existed keeps its digest, its plan
    and its drawing. Only a **missing** key means "the document states none": an
    explicit ``null`` is refused like any other non-object (§30B), because the
    object is what carries the strategy and `null` states neither "no strategy"
    nor one this build reads.
    """
    if "pageArrangement" not in root:
        return None
    value = root.get("pageArrangement")
    if value is None:
        raise PresentationSpecError(
            "$.pageArrangement is null; a stated page arrangement is an object "
            "{'strategy': 'compact'} — omit the key to state none, because null "
            "neither states a strategy nor leaves the document silent"
        )
    body = _object(value, "$.pageArrangement")
    _check_keys(body, PAGE_ARRANGEMENT_KEYS, "$.pageArrangement")
    strategy = _text(
        body.get("strategy"), "$.pageArrangement.strategy", required=True
    )
    if strategy not in PAGE_ARRANGEMENT_STRATEGIES:
        raise PresentationSpecError(
            f"$.pageArrangement.strategy is {strategy!r}; this build knows "
            f"{', '.join(repr(item) for item in PAGE_ARRANGEMENT_STRATEGIES)} — "
            "a strategy names a packing this build can carry out, and an "
            "unknown one is refused rather than read as the default"
        )
    return PageArrangement(strategy=strategy)


def _paths_from(root: dict[str, Any], key: str) -> list[PresentationPath]:
    out: list[PresentationPath] = []
    for index, item in enumerate(_list(root.get(key), key)):
        spot = f"{key}[{index}]"
        body = _object(item, spot)
        _check_keys(body, _PATH_KEYS, spot)
        chain = _text_list(body.get("chain"), f"{spot}.chain")
        if not chain:
            raise PresentationSpecError(
                f"{spot}.chain is empty — a path with no steps says nothing about "
                "what the reader should be able to follow"
            )
        for step_index, step in enumerate(chain):
            _path_step(step, f"{spot}.chain[{step_index}]")
        if len(set(chain)) != len(chain):
            raise PresentationSpecError(
                f"{spot}.chain names the same step twice ({', '.join(chain)}) — a "
                "path visits each element once"
            )
        out.append(PresentationPath(
            id=_text(body.get("id"), f"{spot}.id"),
            chain=chain,
            note=_text(body.get("note"), f"{spot}.note"),
            attachments=_attachments_from(body.get("attachments"), spot),
        ))
    return out


def _attachments_from(value: Any, spot: str) -> list[PathAttachment]:
    """The optional ``attachments`` list of one path (700H).

    Closed and side-only on purpose. Each entry is exactly ``part``/``pin``/
    ``side``: a key this build does not read (a coordinate, an angle, an
    offset) is refused rather than carried, because an intent nobody honours
    is worse than a refused document. Two entries for one host are refused
    too — a part stands on one side of a chain, and a second entry would be
    two readings of one body.
    """
    if value is None:
        return []
    out: list[PathAttachment] = []
    seen: dict[str, int] = {}
    for index, item in enumerate(_list(value, f"{spot}.attachments")):
        where = f"{spot}.attachments[{index}]"
        body = _object(item, where)
        _check_keys(body, _ATTACHMENT_KEYS, where)
        part = _text(body.get("part"), f"{where}.part")
        pin = _text(body.get("pin"), f"{where}.pin")
        side = _text(body.get("side"), f"{where}.side")
        if not part:
            raise PresentationSpecError(
                f"{where}.part is empty — an attachment names the host it "
                "attaches to the chain"
            )
        if not pin:
            raise PresentationSpecError(
                f"{where}.pin is empty — an attachment names the foot that "
                "lands on the chain"
            )
        if side not in PATH_ATTACHMENT_SIDES:
            raise PresentationSpecError(
                f"{where}.side is {side!r}; the sides are "
                + ", ".join(PATH_ATTACHMENT_SIDES)
                + " — an attachment states which side of the chain the host's "
                "body stands on, never a coordinate or an angle"
            )
        if part in seen:
            raise PresentationSpecError(
                f"{where}.part is {part!r}, but {spot}.attachments"
                f"[{seen[part]}] already attaches it — one host has one side of "
                "one chain, so a second entry is two readings of one body"
            )
        seen[part] = index
        out.append(PathAttachment(part=part, pin=pin, side=side))
    return out


def _path_step(step: str, where: str) -> None:
    for prefix in (PATH_STEP_PART, PATH_STEP_NET):
        if step.startswith(prefix):
            if not step[len(prefix):].strip():
                raise PresentationSpecError(
                    f"{where} is {step!r} with nothing after {prefix!r}"
                )
            return
    raise PresentationSpecError(
        f"{where} is {step!r}; a path step names what it is — "
        f"'{PATH_STEP_PART}<partId>' or '{PATH_STEP_NET}<netId>'"
    )


def _obligations_from(root: dict[str, Any]) -> list[DirectWiringObligation]:
    return _obligation_entries(
        root, "directWiringObligations", DirectWiringObligation,
        "an obligation with no net obliges nothing "
        "(the local connection it protects is named by a net)",
        refuse_duplicates=False,
    )


def _local_labels_from(root: dict[str, Any]) -> list[LocalLabelObligation]:
    return _obligation_entries(
        root, "localLabelObligations", LocalLabelObligation,
        "an exception with no net excepts nothing "
        "(the net drawn by a name at each pin is named by the net)",
        refuse_duplicates=True,
    )


def _series_branches_from(root: dict[str, Any]) -> list[SeriesBranch]:
    """The stated series arms, or none when the document states none (548B1).

    An absent key and ``[]`` are the same statement — "this document names no
    series arm" — and neither is written by
    :meth:`PresentationSpec.to_jsonable`, so every document compiled before this
    key existed keeps its bytes, its digest and its drawing.

    An entry is five keys and no sixth, read as
    ``from — parts[0] — middleNet — parts[1] — to``. The order is the one fact
    the net partition cannot state (a partition says the two parts share a node,
    not which of them the chain leaves from), so it is stated here; the pair
    must be two distinct parts, because an "arm" whose two parts are one part is
    a repeat and not a chain. Two entries under one id, or two entries stating
    the same arm under different ids, would leave "which one does a refusal
    point at" unanswered, so both are refused.

    Nothing here is checked against a circuit: whether both parts really have a
    pin on each of those three nets — and no pin on a fourth — is a fact only
    `CircuitSpec` holds, and it belongs to whoever holds both documents.
    """
    out: list[SeriesBranch] = []
    by_id: dict[str, str] = {}
    statements: dict[tuple[str, str, tuple[str, str]], str] = {}
    for index, item in enumerate(_list(root.get("seriesBranches"), "seriesBranches")):
        spot = f"$.seriesBranches[{index}]"
        body = _object(item, spot)
        _check_keys(body, SERIES_BRANCH_KEYS, spot)
        branch_id = _text(body.get("id"), f"{spot}.id", required=True)
        from_net = _text(body.get("from"), f"{spot}.from", required=True)
        to_net = _text(body.get("to"), f"{spot}.to", required=True)
        if body.get("middleNet") is None:
            raise PresentationSpecError(
                f"{spot}.middleNet is required and missing — the two ends are not "
                "enough to say which part sits against the host end: a series arm "
                "names the node between its two parts, and that node is what makes "
                "the stated order falsifiable"
            )
        middle_net = _text(body.get("middleNet"), f"{spot}.middleNet", required=True)
        parts = _series_parts(body.get("parts"), f"{spot}.parts")
        if branch_id in by_id:
            raise PresentationSpecError(
                f"{spot}.id is {branch_id!r} and {by_id[branch_id]} already carries "
                "that id — a refusal and a plan note point at an arm by its id, so "
                "two arms cannot share one"
            )
        by_id[branch_id] = spot
        statement = (from_net, to_net, parts)
        if statement in statements:
            raise PresentationSpecError(
                f"{spot} states the same arm as {statements[statement]}: "
                f"{from_net} — {parts[0]} — {middle_net} — {parts[1]} — {to_net}, "
                "and one arm is one statement — a second id for the same chain "
                "would give the compiler two names for one drawing"
            )
        statements[statement] = spot
        out.append(SeriesBranch(
            id=branch_id,
            from_net=from_net,
            to_net=to_net,
            parts=parts,
            middle_net=middle_net,
        ))
    return out


def _series_parts(value: Any, where: str) -> tuple[str, str]:
    """``parts`` — two distinct part ids, host end first (548B1).

    Locked at two on purpose: the schema is where "this build draws two-part
    arms" is stated, so a third part is refused as a schema error with its path
    rather than as a runtime surprise later. A three-part chain is a different
    contract (it would need a list of middle nodes), not a wider version of this
    one.
    """
    if not isinstance(value, list):
        raise PresentationSpecError(
            f"{where} must be a list of exactly two part ids in reading order "
            f"(host end first), got {value!r}"
        )
    if len(value) != 2:
        raise PresentationSpecError(
            f"{where} names {len(value)} part(s); a series arm is exactly two — "
            "a longer chain needs its own middle nodes and its own contract, and "
            "a one-part entry is a stub rather than an arm"
        )
    first = _text(value[0], f"{where}[0]", required=True)
    second = _text(value[1], f"{where}[1]", required=True)
    if first == second:
        raise PresentationSpecError(
            f"{where} names {first!r} twice; the two parts of a series arm are two "
            "distinct parts"
        )
    return (first, second)


def _panel_groups_from(
    root: dict[str, Any],
    modules: Sequence[PresentationModule],
    series_branches: Sequence[SeriesBranch],
) -> list[PanelGroup]:
    """The stated reading panels, or none when the document states none (548D3X3A).

    A panel is the **reading relationship** of repeated two-terminal branches on
    one side of their host — the keys of a keypad, the arms of a status row —
    which neither the partition nor the netlist can state: the modules only say
    which parts form a group, and the nets only say what each branch hangs
    between. So the document states the part, the host-side net, the terminal
    net, the side and the number of reading columns; the row count follows from
    the declared order, which is why no row key, gap, pitch or origin exists
    here.

    What this reader refuses, and why:

    * a group with fewer than two branches — one branch is not a panel, and the
      drawing it would ask for is the ordinary single arm;
    * a column count that is not a positive integer (a boolean is not a count),
      or that exceeds the group's own branch count — a third column for four
      arms would leave a column nobody can read;
    * a part the modules do not declare, a part named by two groups, and a part
      that already belongs to a `seriesBranches` arm — one part has one place in
      one reading statement, and two statements would give the compiler two
      truths about the same branch (548D3X3A keeps the series five-key contract
      untouched and does not silently join an LED arm to a panel);
    * a coordinate (refused upstream by :func:`_refuse_coordinates` with its
      path), an empty or missing field, and any key beyond the closed four or
      three.

    Nothing here is checked against a circuit: whether the two nets really meet
    that part's two pins, which pin faces the host, and whether the host has the
    stated number of arms are `CircuitSpec` + profile facts, and they belong to
    the consumer. An absent key and ``[]`` are the same statement — "no panel is
    stated" — and neither is written back, so every document compiled before
    this key existed keeps its bytes, digest and drawing.
    """
    declared = declared_part_ids(module.parts for module in modules)
    series_parts: dict[str, str] = {}
    for arm in series_branches:
        for part_id in arm.parts:
            series_parts[part_id] = arm.id
    out: list[PanelGroup] = []
    by_id: dict[str, str] = {}
    part_spots: dict[str, str] = {}
    for index, item in enumerate(_list(root.get("panelGroups"), "panelGroups")):
        spot = f"$.panelGroups[{index}]"
        body = _object(item, spot)
        _check_keys(body, PANEL_GROUP_KEYS, spot)
        group_id = _text(body.get("id"), f"{spot}.id", required=True)
        if group_id in by_id:
            raise PresentationSpecError(
                f"{spot}.id is {group_id!r} and {by_id[group_id]} already carries "
                "that id — a refusal and a plan note point at a panel by its id, "
                "so two groups cannot share one"
            )
        by_id[group_id] = spot
        side = _text(body.get("side"), f"{spot}.side", required=True)
        if side not in SIDES:
            raise PresentationSpecError(
                f"{spot}.side is {side!r}; the sides are "
                + ", ".join(repr(item) for item in SIDES)
                + " — a panel is read against one edge of its host, not at a place"
            )
        if body.get("branches") is None:
            raise PresentationSpecError(
                f"{spot}.branches is required and missing — a panel is the reading "
                "relationship of repeated branches, so it has to state them"
            )
        entries = _list(body.get("branches"), f"{spot}.branches")
        if len(entries) < PANEL_MIN_BRANCHES:
            raise PresentationSpecError(
                f"{spot}.branches names {len(entries)} branch(es); a panel is at "
                f"least {PANEL_MIN_BRANCHES} — one branch is the ordinary single "
                "arm, not a panel, and the drawing it asks for already exists"
            )
        branches: list[PanelBranch] = []
        for branch_index, entry in enumerate(entries):
            branch_spot = f"{spot}.branches[{branch_index}]"
            head = _object(entry, branch_spot)
            _check_keys(head, PANEL_BRANCH_KEYS, branch_spot)
            from_net = _text(head.get("from"), f"{branch_spot}.from", required=True)
            to_net = _text(head.get("to"), f"{branch_spot}.to", required=True)
            part = _text(head.get("part"), f"{branch_spot}.part", required=True)
            if part not in declared:
                raise PresentationSpecError(
                    f"{branch_spot}.part is {part!r}, which the modules do not "
                    f"declare (they declare {sorted(declared)!r}) — a panel is "
                    "stated over this document's own parts"
                )
            if part in series_parts:
                raise PresentationSpecError(
                    f"{branch_spot}.part is {part!r}, which seriesBranches arm "
                    f"{series_parts[part]!r} already names — one part has one "
                    "reading statement, and a part cannot be a series arm and a "
                    "panel branch at once"
                )
            if part in part_spots:
                raise PresentationSpecError(
                    f"{branch_spot}.part is {part!r}, which {part_spots[part]} "
                    "already names — one branch, one seat: a part named twice is "
                    "two panels claiming the same arm"
                )
            part_spots[part] = branch_spot
            branches.append(PanelBranch(
                from_net=from_net, to_net=to_net, part=part,
            ))
        columns = _panel_columns(
            body.get("columns"), f"{spot}.columns", len(branches)
        )
        out.append(PanelGroup(
            id=group_id, side=side, columns=columns, branches=tuple(branches),
        ))
    return out


def _panel_columns(value: Any, where: str, branches: int) -> int:
    """A panel's reading column count: a positive integer ≤ its branch count.

    A **reading** count and not a geometry: the row count is derived from the
    declared branch order, the seats and pitch come from real measurement, and
    the value is bounded by the group's own branches so a column can never be
    declared empty. Booleans are refused although Python counts them as ints —
    ``true`` is not a number of columns.
    """
    if value is None:
        raise PresentationSpecError(
            f"{where} is required and missing — a panel states how many reading "
            "columns its branches are grouped into"
        )
    if isinstance(value, bool) or not isinstance(value, int):
        raise PresentationSpecError(
            f"{where} must be a positive integer, got {value!r} — columns is a "
            "reading count, not a place, a pitch or a scale"
        )
    if value < 1:
        raise PresentationSpecError(
            f"{where} is {value}; a panel has at least one reading column"
        )
    if value > branches:
        raise PresentationSpecError(
            f"{where} is {value}, and the group names {branches} branch(es) — a "
            "column with no branch in it is a column nobody can read; the row "
            "count follows from the declared order"
        )
    return value


def _service_groups_from(
    root: dict[str, Any],
    modules: Sequence[PresentationModule],
    series_branches: Sequence[SeriesBranch],
    panel_groups: Sequence[PanelGroup],
) -> list[ServiceGroup]:
    """The stated service groups, or none when the document states none (548J).

    A service group is the **joint seating** of a host's local branches — the
    pull-ups that configure a pin, the pair that decouples a rail — which the
    modules cannot state (they say which parts form a functional group, not that
    a reader takes these branches in as one unit) and the netlist cannot state
    (a local net says only what a part hangs between). So the document states
    the group and its branches in reading order; host side, pose, terminal row,
    pitch, flags, text and frame are derived from real geometry by whoever
    compiles the candidate, and the two-terminal truth of each branch stays
    `CircuitSpec`'s.

    What this reader refuses, and why:

    * an empty branch list — a group with nothing to seat is a declaration with
      no content; a **single** branch is legal, because one arm against a host
      is still a seating statement;
    * ``from`` equal to ``to`` — a part with both ends on one net is not an arm;
    * a repeat of the group id, and a part named by another branch of this or
      any other service group, by a `panelGroups` branch or by a
      `seriesBranches` arm — one part has one reading statement, so no consumer
      can hold two truths about the same arm;
    * a part the modules do not declare, and a part that shares no module with
      the group's other parts — a joint seating is one host's neighbourhood, so
      a cross-module group is refused by name rather than split silently;
    * an empty or missing field, any key beyond the closed two or three, and a
      coordinate (refused upstream by :func:`_refuse_coordinates` with its path).

    Groups of *different* modules with different parts may coexist with each
    other and with `panelGroups`: the page is not made mutually exclusive, and
    a page slice carries a whole group or omits it whole (the slice is the
    caller's; this parser reads the whole document).

    Nothing here is checked against a circuit: whether the nets really meet the
    part's two pins, which pin faces the host, and whether the host can carry
    the stated branches are `CircuitSpec` + profile facts, and they belong to
    the consumer. An absent key and ``[]`` are the same statement — "no service
    group is stated" — and neither is written back, so every document compiled
    before this key existed keeps its bytes, digest and drawing.
    """
    module_parts: dict[str, set[str]] = {}
    for module in modules:
        for part_id in module.parts:
            module_parts.setdefault(part_id, set()).add(module.id)
    declared = declared_part_ids(module.parts for module in modules)
    series_parts: dict[str, str] = {}
    for arm in series_branches:
        for part_id in arm.parts:
            series_parts[part_id] = arm.id
    panel_parts: dict[str, str] = {}
    for group in panel_groups:
        for branch in group.branches:
            panel_parts[branch.part] = group.id
    out: list[ServiceGroup] = []
    by_id: dict[str, str] = {}
    part_spots: dict[str, str] = {}
    for index, item in enumerate(_list(root.get("serviceGroups"), "serviceGroups")):
        spot = f"$.serviceGroups[{index}]"
        body = _object(item, spot)
        _check_keys(body, SERVICE_GROUP_KEYS, spot)
        group_id = _text(body.get("id"), f"{spot}.id", required=True)
        if group_id in by_id:
            raise PresentationSpecError(
                f"{spot}.id is {group_id!r} and {by_id[group_id]} already carries "
                "that id — a refusal and a plan note point at a service group by "
                "its id, so two groups cannot share one"
            )
        by_id[group_id] = spot
        if body.get("branches") is None:
            raise PresentationSpecError(
                f"{spot}.branches is required and missing — a service group is "
                "the joint seating of its branches, so it has to state them"
            )
        entries = _list(body.get("branches"), f"{spot}.branches")
        if len(entries) < SERVICE_MIN_BRANCHES:
            raise PresentationSpecError(
                f"{spot}.branches names {len(entries)} branch(es); a service "
                f"group is at least {SERVICE_MIN_BRANCHES} — a group with no "
                "branch is a declaration with nothing to seat"
            )
        branches: list[PanelBranch] = []
        common: set[str] | None = None
        for branch_index, entry in enumerate(entries):
            branch_spot = f"{spot}.branches[{branch_index}]"
            head = _object(entry, branch_spot)
            _check_keys(head, SERVICE_BRANCH_KEYS, branch_spot)
            part = _text(head.get("part"), f"{branch_spot}.part", required=True)
            from_net = _text(head.get("from"), f"{branch_spot}.from", required=True)
            to_net = _text(head.get("to"), f"{branch_spot}.to", required=True)
            if from_net == to_net:
                raise PresentationSpecError(
                    f"{branch_spot}.to is {to_net!r}, the same net as .from — a "
                    "branch is one part between two different nets, and a part "
                    "with both ends on one net is not an arm"
                )
            if part not in declared:
                raise PresentationSpecError(
                    f"{branch_spot}.part is {part!r}, which the modules do not "
                    f"declare (they declare {sorted(declared)!r}) — a service "
                    "group is stated over this document's own parts"
                )
            if part in series_parts:
                raise PresentationSpecError(
                    f"{branch_spot}.part is {part!r}, which seriesBranches arm "
                    f"{series_parts[part]!r} already names — one part has one "
                    "reading statement, and a part cannot be a series arm and a "
                    "service branch at once"
                )
            if part in panel_parts:
                raise PresentationSpecError(
                    f"{branch_spot}.part is {part!r}, which panelGroups group "
                    f"{panel_parts[part]!r} already names — one part has one "
                    "reading statement, and a part cannot be a panel branch and "
                    "a service branch at once"
                )
            if part in part_spots:
                raise PresentationSpecError(
                    f"{branch_spot}.part is {part!r}, which {part_spots[part]} "
                    "already names — one branch, one seat: a part named twice is "
                    "two groups claiming the same arm"
                )
            part_modules = module_parts[part]
            if common is None:
                common = set(part_modules)
            else:
                shared = common & part_modules
                if not shared:
                    raise PresentationSpecError(
                        f"{branch_spot}.part is {part!r}, which shares no module "
                        f"with the group's other parts (modules so far: "
                        f"{sorted(common)!r}, this part: "
                        f"{sorted(part_modules)!r}) — a service group is one "
                        "host's neighbourhood, so its parts must belong to one "
                        "module rather than silently split across two"
                    )
                common = shared
            part_spots[part] = branch_spot
            branches.append(PanelBranch(
                from_net=from_net, to_net=to_net, part=part,
            ))
        out.append(ServiceGroup(id=group_id, branches=tuple(branches)))
    return out


def _flag_share_groups_from(root: dict[str, Any]) -> list[FlagShareGroups]:
    """Read local flag-sharing constraints; unlisted pins keep the old strategy.

    Geometric route feasibility is checked by the draw compiler after parsing.
    """
    out: list[FlagShareGroups] = []
    net_spots: dict[str, str] = {}
    member_spots: dict[str, str] = {}
    for index, item in enumerate(_list(root.get("flagShareGroups"), "flagShareGroups")):
        spot = f"flagShareGroups[{index}]"
        body = _object(item, spot)
        _check_keys(body, FLAG_SHARE_GROUP_KEYS, spot)
        net = _text(body.get("net"), f"{spot}.net", required=True)
        if net in net_spots:
            raise PresentationSpecError(
                f"$.{spot}.net is {net!r}, which $.{net_spots[net]} already "
                "names — one declaration per net"
            )
        net_spots[net] = spot
        raw_groups = body.get("groups")
        if raw_groups is None:
            raise PresentationSpecError(
                f"$.{spot}.groups is required and missing — a flag-sharing "
                "declaration must name at least one local group; omitted pins "
                "keep the existing grouping strategy"
            )
        entries = _list(raw_groups, f"$.{spot}.groups")
        if not entries:
            raise PresentationSpecError(
                f"$.{spot}.groups is empty — a flag partition must name at "
                "least one group"
            )
        groups: list[tuple[str, ...]] = []
        for group_index, entry in enumerate(entries):
            group_spot = f"{spot}.groups[{group_index}]"
            members = _text_list(entry, group_spot)
            if not members:
                raise PresentationSpecError(
                    f"$.{group_spot} is empty — a flag group must name at least "
                    "one electrical pin"
                )
            for member_index, member in enumerate(members):
                part, separator, pin = member.partition(".")
                if not separator or not part or not pin or "." in pin:
                    raise PresentationSpecError(
                        f"$.{group_spot}[{member_index}] is {member!r}; expected "
                        "one complete PART.PIN member"
                    )
                previous = member_spots.get(member)
                if previous:
                    raise PresentationSpecError(
                        f"$.{group_spot}[{member_index}] names {member!r}, which "
                        f"{previous} already names — one pin belongs to one "
                        "flag group"
                    )
                member_spots[member] = group_spot
            groups.append(tuple(members))
        out.append(FlagShareGroups(net=net, groups=tuple(groups)))
    return out


def _obligation_entries(
    root: dict[str, Any],
    key: str,
    entry_type: type,
    empty_nets: str,
    *,
    refuse_duplicates: bool,
) -> list[Any]:
    """One net-list obligation list, read the same way for both keys.

    The two obligations share their *shape* — ``nets`` plus a ``note`` — and
    nothing else, so the reader is shared and the two readings stay one rule
    each: `directWiringObligations` keeps the bytes and the leniency it always
    had (a net named twice is not this key's question), while
    `localLabelObligations` refuses a net named twice because two entries for
    one net are two intents for one drawing, and which one the compiler should
    honour is exactly what the document has to say.
    """
    out: list[Any] = []
    seen: dict[str, int] = {}
    for index, item in enumerate(_list(root.get(key), key)):
        spot = f"{key}[{index}]"
        body = _object(item, spot)
        _check_keys(body, _OBLIGATION_KEYS, spot)
        nets = _text_list(body.get("nets"), f"{spot}.nets")
        if not nets:
            raise PresentationSpecError(f"{spot}.nets is empty — {empty_nets}")
        if refuse_duplicates:
            for net_id in nets:
                if net_id in seen:
                    raise PresentationSpecError(
                        f"{spot}.nets names {net_id!r}, which {key}"
                        f"[{seen[net_id]}] already names — one net, one "
                        "statement: two entries would be two intents for one "
                        "drawing and this document has to say which"
                    )
                seen[net_id] = index
        out.append(entry_type(
            nets=nets, note=_text(body.get("note"), f"{spot}.note")
        ))
    return out


def _label_policy(root: dict[str, Any]) -> LabelPolicy:
    value = root.get("labelPolicy")
    if value is None:
        return LabelPolicy()
    body = _object(value, "labelPolicy")
    _check_keys(body, _LABEL_POLICY_KEYS, "labelPolicy")
    local = body.get("local", LABEL_WIRE)
    if local != LABEL_WIRE:
        raise PresentationSpecError(
            f"labelPolicy.local is {local!r}; it may only be {LABEL_WIRE!r} — a "
            "key local topology is drawn as a wire, and the label exceptions are "
            "a net the document names in localLabelObligations, a net that "
            "crosses modules, or a high-fan-out net (053 sec.7, 052 sec.5). A "
            "local exception is stated per net there, never by loosening this "
            "policy"
        )
    out = LabelPolicy(local=LABEL_WIRE)
    for key, attribute in (("crossModule", "cross_module"), ("highFanout", "high_fanout")):
        mode = body.get(key, getattr(out, attribute))
        if mode not in LABEL_MODES:
            raise PresentationSpecError(
                f"labelPolicy.{key} is {mode!r}; expected one of "
                f"{', '.join(LABEL_MODES)}"
            )
        setattr(out, attribute, mode)
    stub = body.get("stub", LABEL_STUB_AUTO)
    if stub not in LABEL_STUB_MODES:
        raise PresentationSpecError(
            f"labelPolicy.stub is {stub!r}; expected one of "
            f"{', '.join(LABEL_STUB_MODES)}"
        )
    out.stub = stub
    stub_min = body.get("stubMin")
    if stub_min is not None:
        if (
            isinstance(stub_min, bool)
            or not isinstance(stub_min, (int, float))
            or not math.isfinite(stub_min)
            or stub_min <= 0
        ):
            raise PresentationSpecError(
                "labelPolicy.stubMin must be a positive, finite number of canvas "
                f"units, got {stub_min!r}"
            )
        out.stub_min = float(stub_min)
    stub_lane_reserve = body.get("stubLaneReserve", False)
    if not isinstance(stub_lane_reserve, bool):
        raise PresentationSpecError(
            "$.labelPolicy.stubLaneReserve must be a boolean, got "
            f"{stub_lane_reserve!r}"
        )
    out.stub_lane_reserve = stub_lane_reserve
    row_model = body.get("rowModel", LABEL_ROW_MODEL_ANCHORED)
    if row_model not in LABEL_ROW_MODELS:
        raise PresentationSpecError(
            f"labelPolicy.rowModel is {row_model!r}; expected one of "
            f"{', '.join(LABEL_ROW_MODELS)}"
        )
    out.row_model = row_model
    return out


def _side_preferences(root: dict[str, Any]) -> dict[str, str]:
    out = dict(DEFAULT_SIDE_PREFERENCES)
    value = root.get("sidePreferences")
    if value is None:
        return out
    body = _object(value, "sidePreferences")
    for role, side in body.items():
        if role not in SIDE_PREFERENCE_ROLE_KEYS:
            # 633B-01: a key is named here, where it is written, instead of
            # being stored and disclosed two stages later. The four defaults,
            # the port directions and the net classes are the readers' whole
            # vocabulary (`side_for`, `placement` by net class).
            raise PresentationSpecError(
                f"$.sidePreferences.{role} is not a key this build asks for; "
                f"expected one of {', '.join(SIDE_PREFERENCE_ROLE_KEYS)} — a "
                "preference is read by role word or by net class, so a key "
                "outside that vocabulary would be stored and never asked for"
            )
        if side not in SIDES:
            raise PresentationSpecError(
                f"sidePreferences.{role} is {side!r}; expected one of "
                f"{', '.join(SIDES)}"
            )
        out[str(role)] = side
    return out


def _stated_side_preferences(root: dict[str, Any]) -> dict[str, str]:
    """The `sidePreferences` entries the document wrote, defaults excluded.

    Read after :func:`_side_preferences`, which validates the same object: this
    one only records what was there, so it repeats neither the key vocabulary
    nor the side check. The three empty shapes (`null`, `{}`, an absent key) all
    answer `{}` — 660's one reading: a document that states nothing states
    nothing, and a filled-in default is not a statement.
    """
    value = root.get("sidePreferences")
    if value is None:
        return {}
    body = _object(value, "sidePreferences")
    return {str(role): str(side) for role, side in body.items()}


def _port_roles(root: dict[str, Any]) -> dict[str, str]:
    value = root.get("portRoles")
    if value is None:
        return {}
    body = _object(value, "portRoles")
    out: dict[str, str] = {}
    for net_id, direction in body.items():
        if not str(net_id).strip():
            raise PresentationSpecError("portRoles has an empty net id")
        if direction not in PORT_DIRECTIONS:
            raise PresentationSpecError(
                f"portRoles[{net_id}] is {direction!r}; expected one of "
                f"{', '.join(PORT_DIRECTIONS)}"
            )
        out[str(net_id)] = direction
    return out


def _grammar(root: dict[str, Any]) -> str:
    value = root.get("grammarRef", "")
    if value not in ("", *GRAMMARS):
        raise PresentationSpecError(
            f"$.grammarRef is {value!r}; this build knows "
            f"{', '.join(GRAMMARS)} — a grammar is a promise about what the "
            "drawing will make visible, and an unknown one is refused rather "
            "than replaced with a generic layout"
        )
    return str(value)


def _locks_from(root: dict[str, Any]) -> list[UserLock]:
    out: list[UserLock] = []
    seen: set[tuple[str, str]] = set()
    for index, item in enumerate(_list(root.get("userLocks"), "userLocks")):
        spot = f"userLocks[{index}]"
        body = _object(item, spot)
        _check_keys(body, _LOCK_KEYS, spot)
        part_id = _text(body.get("partId"), f"{spot}.partId", required=True)
        scope = body.get("scope", LOCK_SCOPE_MODULE)
        if scope not in LOCK_SCOPES:
            raise PresentationSpecError(
                f"{spot}.scope is {scope!r}; expected one of {', '.join(LOCK_SCOPES)} "
                "— a lock is measured in its module's drawing or on the page"
            )
        if (part_id, scope) in seen:
            raise PresentationSpecError(
                f"{spot}.partId is {part_id!r}, already locked"
                + (" on the page" if scope == LOCK_SCOPE_PAGE else "")
                + " — two locks on one part are two answers to where it goes"
            )
        seen.add((part_id, scope))
        numbers = [_number(body.get(key), f"{spot}.{key}") for key in ("x", "y")]
        if scope == LOCK_SCOPE_PAGE:
            if "rotation" in body:
                raise PresentationSpecError(
                    f"{spot} is a page lock with a rotation — a page lock pins where "
                    "the part lands on the page, and its pose belongs to the module's "
                    "drawing: state the pose with a module lock on the same part "
                    "(the two scopes may be combined, 057 sec.3)"
                )
            out.append(UserLock(
                part_id=part_id, x=numbers[0], y=numbers[1], scope=LOCK_SCOPE_PAGE,
            ))
            continue
        rotation = _number(body.get("rotation", 0), f"{spot}.rotation")
        if rotation not in POSE_ROTATIONS:
            raise PresentationSpecError(
                f"{spot}.rotation is {rotation!r}; a lock names one of the poses "
                f"the symbols are drawn in ({', '.join(str(r) for r in POSE_ROTATIONS)} "
                "degrees, 052 sec.6's finite legal pose set)"
            )
        out.append(UserLock(
            part_id=part_id, x=numbers[0], y=numbers[1], rotation=rotation
        ))
    return out


# ------------------------------------------------------------------ helpers


def _refuse_coordinates(payload: Any, path: str, *, locked: bool = False) -> None:
    """Coordinates are refused everywhere except inside a `userLocks` entry.

    Runs on the raw payload before parsing (052 sec.4): the point is that the
    model entry point does not accept a coordinate at all, and a refusal that
    named the offending path is what teaches the next attempt. A lock is the
    engineer's own decision, so it is the one place the rule does not apply.
    """
    if isinstance(payload, dict):
        for key, value in payload.items():
            if not (locked and key in _LOCK_KEYS) and key in _COORDINATE_KEYS:
                raise PresentationSpecError(
                    f"{path}.{key} is a coordinate-shaped key ({key!r}); the model "
                    "entry point does not accept raw coordinates, wire points or "
                    "connector actions — coordinates are compiled from this spec "
                    "(053 sec.2), and the only legitimate coordinate entry is "
                    "userLocks"
                )
            # The exemption is the lock's own three keys, not its subtree:
            # `wirePoints` smuggled into a lock is still a coordinate-shaped key.
            _refuse_coordinates(value, f"{path}.{key}", locked=key == "userLocks")
    elif isinstance(payload, list):
        for index, value in enumerate(payload):
            _refuse_coordinates(value, f"{path}[{index}]", locked=locked)


def _object(value: Any, where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise PresentationSpecError(
            f"{where} must be a JSON object, got {type(value).__name__}"
        )
    return value


def _list(value: Any, where: str) -> list[Any]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise PresentationSpecError(f"$.{where} must be a list, got {value!r}")
    return value


def _text(value: Any, where: str, required: bool = False) -> str:
    if value is None:
        if required:
            raise PresentationSpecError(f"{where} is required and missing")
        return ""
    if not isinstance(value, str):
        raise PresentationSpecError(f"{where} must be a string, got {value!r}")
    if required and not value.strip():
        raise PresentationSpecError(f"{where} is empty")
    if value != value.strip():
        # 633B-07: an identity field was rewritten on the way in, so "the author
        # wrote `  pwr  `" was silently turned into `pwr` — and the duplicate,
        # flow and island checks then all agreed on a name the file does not hold.
        raise PresentationSpecError(
            f"{where} is {value!r} — leading or trailing whitespace is not part of "
            "a name, and stripping it silently would rewrite the document"
        )
    return value


def _text_list(value: Any, where: str) -> list[str]:
    raw = _list(value, where)
    out: list[str] = []
    for index, item in enumerate(raw):
        out.append(_text(item, f"{where}[{index}]", required=True))
    return out


def _number(value: Any, where: str) -> float:
    """One number out of the document, **finite** or refused.

    ``NaN`` and ``Infinity`` are numbers to :func:`float` and to `json.loads`
    (and `json.dumps` writes them back the same way, so a document carrying one
    can be produced by any Python toolchain). They are not places on a canvas:
    a lock coordinate of ``NaN`` travelled into the compiler's displacement
    arithmetic, and the final lattice snap raised ``round(NaN)`` out of
    :func:`drawcompiler._place` as a raw ``ValueError`` — a traceback and exit 1
    where the contract is a refusal and exit 5 ("Input problems never raise",
    `drawcompiler.CompileError`). The boundary is the right place to stop it:
    every number this document carries comes through here, so the refusal names
    the path and every consumer — single module and page alike — gets a
    :class:`PresentationSpecError` instead of an arithmetic surprise.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PresentationSpecError(
            f"{where} must be a number in canvas units, got {value!r}"
        )
    number = float(value)
    if not math.isfinite(number):
        raise PresentationSpecError(
            f"{where} is {value!r}; a coordinate is a place on a canvas and "
            f"{value!r} is not a place — write a finite number in canvas units "
            "(NaN and Infinity survive JSON, and a lock is honoured exactly, so "
            "a value the compiler cannot place must be refused here)"
        )
    return number


def _check_keys(body: dict[str, Any], allowed: tuple[str, ...], where: str) -> None:
    unknown = sorted(set(body) - set(allowed))
    if unknown:
        raise PresentationSpecError(
            f"{where}: unknown key(s) {', '.join(unknown)}; allowed: "
            f"{', '.join(allowed)} — the schema is closed on purpose: a key this "
            "build does not read would otherwise be an intent nobody honours"
        )
