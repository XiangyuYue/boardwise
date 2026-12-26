"""The independent readability checker: 052 sec.6's hard half, executable.

052 sec.8 asks for a checker that works "from the plan and the specs alone, with
no access to the compiler's insides": the negative cases the whole drawing
pipeline rests on — a short, a wire on the wrong pin, an NC pin that got
connected, text printed on a component — have to be detectable **without**
trusting the generator's own bookkeeping. So this module imports no generator
and no compiler (there is none yet, and the import list is pinned by a test):
it consumes exactly a :class:`~boardwise.core.layoutplan.LayoutPlan`, a
:class:`~boardwise.core.circuitspec.CircuitSpec`, a
:class:`~boardwise.core.presentationspec.PresentationSpec` and the
:class:`~boardwise.core.symbolprofile.SymbolProfile` set those parts were drawn
with, and answers with findings.

**What it returns** (053 sec.2's declared shape)::

    CheckResult.hard_violations   list[HardViolation]   kind + objects + evidence
                  .grammar_findings list[Any]           empty unless injected
                  .soft_metrics     dict[str, float]    raw values, never a total
                  .soft_reasons     dict[str, list[str]] one line per deduction

`grammar_findings` is **always empty here**: executing a drawing grammar (is the
divider's tap visible, does the capacitor belong to the output node) is the
grammar module's job (053 sec.3, a different batch), and this file reaches it
only through the injected ``grammar_checker`` — the injection point exists and
is pinned by a test, so the two modules never have to import each other.
`soft_metrics` has no total by design (052 sec.6: "不能只报 aesthetics=4.2"),
and every key in `soft_reasons` is a key in `soft_metrics`.

**The eleven hard constraints**, each with its own kind — twelve kinds, because
147 split two of them off the fourth and fifth and 532 split one off the sixth
(the vocabulary is in :data:`HARD_KINDS`, and violations are emitted in this
order). 147 added the two the landed page showed were missing — a wire lying
*along* a symbol's own line, and a conductor printed through a text row — and
532 the one it showed was missing one level down, a symbol's **own pin text**
pressed against its own rows (`KIND_PIN_TEXT_PRESSED`):

======================================  ==========================================
kind                                    what it refuses
======================================  ==========================================
``netlist-partition-mismatch``          the netlist derived from the plan has a
                                        different member partition *or* states a
                                        net name `CircuitSpec.nets` does not (a
                                        short, a wire on the wrong pin, a node the
                                        spec never declared, a swapped flag)
``dangling-wire-end``                   a wire end lands on nothing at all
``undeclared-junction``                 a wire vertex tees into another wire's
                                        span and the plan declares no junction
``wire-through-body``                   a wire crosses some non-end part's **drawn
                                        extent** (its body, or a flag's glyph)
``wire-on-pin-line``                    a wire runs along a pin's own drawn lead,
                                        hiding it
``text-overlap``                        two text boxes intersect, or text lands on
                                        a foreign part's drawn extent — a power
                                        symbol's glyph box, a wire's own net name
                                        and a rail flag's own name all count as
                                        text
``text-on-wire``                        a conductor is printed through a text row
``out-of-page``                         something leaves the page, or enters a
                                        keep-out region
``user-lock-violated``                  the plan does not honour a user lock
``nc-pin-connected``                    an explicit NC pin got wired up
``required-pin-not-connected``          a declared net member is connected to nothing
======================================  ==========================================

**The page-level domain (056 sec.3), a second vocabulary beside the eleven.** Once
several modules are drawn on one page, four questions stop being answerable
inside a module, and :func:`check_page` asks them — the eleven constraints above
are unchanged and keep their names, their order and their meanings:

==================================  ==========================================
kind                                what it refuses
==================================  ==========================================
``module-frame-overflow``           a module frame leaves the stated page
``module-frame-overlap``            two module frames overlap, or are closer than
                                    the page's own module-gap constant
``geometry-outside-module-frames``  a part, a text, a name anchor or a wire end
                                    that lies in no module frame at all
``module-part-unassigned``          a placed part belongs to no module, or to
                                    two **and** the document did not declare it
                                    shared (688: the declaration is
                                    ``presentationSpec.sharedParts``, read through
                                    ``drawcompiler.declared_shared_part``)
``wire-through-module-frame``       a wire runs through a frame that is not one
                                    of the frames its own two ends are in, or
                                    leaves one of them and comes back
``shared-net-expression-split``     one shared net stated a wire in one place and
                                    a name in another, or a label in one module
                                    and a flag in the other
``cross-island-main-path``          a flow edge the presentation marks `mainPath`
                                    between two modules: a cross-island edge is
                                    joined by labels/flags, never by a conductor
``cross-module-wire``               the drawing itself carries a conductor whose
                                    outer ends land in two module frames, whether
                                    or not any `mainPath` mark says so
``page-keepout-conflict``           a stated keep-out lands on a module frame
==================================  ==========================================

Two of those deserve the reason they exist. ``wire-through-module-frame`` is
*not* the eleven's ``wire-through-body``: a wire may legally pass through the empty
part of a module's frame (between its bodies), and the rule the page owes is that
it does not — "绕行义务在线不在框" (056 sec.3) — except for the one escape run
between a port and its own frame's edge. And ``shared-net-expression-split`` is
the page's version of ``uniform-gnd``: two modules that name the same net must
name it the same way, because the join happens **by name**, and a net that is a
wire in one module and a label in the other is a drawing whose reader cannot tell
whether the two are one connection.

**700AN — the cross-island rule has no exception.** The two kinds above replace
the old ``main-path-edge-not-wired`` (which *required* a `mainPath` edge to be
drawn as one wire and refused only when that wire was missing). The handbook is
the other way round: 跨岛 0 导线，只凭标签/旗标，没有例外
(`docs/schematic-style-spec.md` S-15, `docs/multi-island-design.md` sec.7). So a
page-level `mainPath` mark is refused as an input (`cross-island-main-path`), and
any conductor the geometry actually runs between two frames is refused on its own
(`cross-module-wire`) — even with no mark at all, so a hand-built or stale
`LayoutPlan` cannot slip past the compiler's early refusal. A legal boundary is
still a label at each end or a flag at each end on the same net, and it passes.

What this domain deliberately does **not** do: it does not require the frames to
be *exactly* the module's bounding box. A frame is a stated page fact, and what
the checker tests is what makes it usable — that it holds its module's own
geometry, that it is clear of the other frames, that it is on the page, and that
the wires respect it. Recomputing the exact box would be re-running the
compiler's own bounding computation, which is the one thing an independent check
may not do.

**Object names.** Violations name what they are about, with the document area as
the prefix, so a reader can go straight to it: plan side ``parts[R1]``,
``segments[0]``, ``junctions[2]``, ``labels[3]``, ``powerSymbols[0]``,
``texts[1]``; spec side ``circuitSpec.nets[VIN]``, ``circuitSpec.nc[R1.2]``,
``presentationSpec.userLocks[R1]``; and ``pins[R1.2]`` for a pin, which is a
derived notion both sides share.

**Units and tolerances.** Every coordinate is in *canvas units* (0.01 in —
:data:`boardwise.core.symbolprofile.Box`'s unit, i.e. 10 mil), the same space
`LayoutPlan` and `SymbolProfile` use. Two coordinates are equal when they agree
to :data:`PRECISION` (6) decimals, i.e. within :data:`TOL` = 1e-6 canvas units:
the drawing world is a grid of integers, so *exact* equality is the rule, and
rounding to 1e-6 is what removes the float noise a rotation introduces
(``cos(90°)`` is 6.1e-17, not 0). Tolerance is never used to forgive a real
offset — a wire 0.5 units off a pin tip is a dangling end, not a rounding
difference.

**How the netlist is derived** (:func:`derive_netlist`, no generator state):

* every placed pin's tip is mapped into page coordinates with the **same**
  rigid transform the parser uses (:func:`boardwise.core.geometry.transform_point`
  — CCW rotation, then the mirror, then the part's origin). A symbol profile's tip
  is a *local* coordinate; forgetting the pose would silently move every pin of
  every rotated part;
* a wire vertex landing on another wire's span joins them (the editor
  junction-dots that; 053 sec.2 makes the missing dot its own finding), while
  two wires that merely cross stay separate — that is measured editor behaviour
  (`engines/layout.py`'s "two wires simply crossing continue through
  unconnected"), and it is why a crossing is a soft metric and not a connection;
* a pin, a net label or a power symbol touching a wire joins that wire's node,
  wherever along the span it sits;
* entities that share one point join (a label sitting exactly on a pin tip);
* label and power-symbol entries with the **same net id** join, wherever they
  are on the page — that is what a label *means*.

The comparison with `CircuitSpec.nets` is a comparison of **partitions** and of
the **names the drawing states**, never of segment net-id strings (052 sec.4):
a segment's own `net` is decoration, and two drawings of one circuit that name
their nodes differently must both pass. The partition carries the membership
(and a pin the spec never mentions counts, on the spec's side, as a node of its
own — a plan that joins it to something has invented a connection); the labels
and power symbols carry the naming, because a swapped flag on two one-pin nets
leaves both partitions looking identical.

**Two things it deliberately does not check**, so that a later reader does not
mistake silence for approval:

* whether the plan's ``symbol_hash`` / ``source`` digests still match the
  profiles and specs handed in — that is a *staleness* question about the plan
  and belongs to whoever binds a preview to it (052 sec.4);
* a junction dot that sits on nothing, and a pin whose tip lies mid-span on a
  foreign wire without a declared junction. The first is not a connection
  question, and the second does not change what the editor connects; both are
  visible in the derivation, which is why they are named here rather than
  silently assumed away.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Callable

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.geometry import transform_point
from boardwise.core.layoutplan import (
    TEXT_MODE_NATIVE,
    LayoutPlan,
    label_wire_indices,
)
from boardwise.core.pagelayoutplan import PageLayoutPlan
from boardwise.core.presentationspec import (
    TEXT_PLACEMENT_NATIVE,
    PresentationSpec,
)
from boardwise.core.symbolprofile import (
    FLAG_GLYPH_KIND_GND,
    PIN_LINE_OVERLAP,
    Box,
    SymbolProfile,
    check_box,
    flag_glyph_box,
    SymbolPose,
    flag_glyph_kind,
    pose_box,
    role_siblings,
)
from boardwise.core.textmetrics import (
    TEXT_WIRE_PENETRATION,
    flag_name_box,
    pin_rows,
    wire_name_box,
    wire_name_row,
)

__all__ = [
    "CHECKER_NAME",
    "DEFAULT_GRID",
    "FLAG_BODY_CLEARANCE",
    "HARD_KINDS",
    "KIND_COLLINEAR_WIRE_OVERLAP",
    "KIND_DANGLING_WIRE_END",
    "KIND_CROSS_ISLAND_MAIN_PATH",
    "KIND_CROSS_MODULE_WIRE",
    "KIND_GEOMETRY_OUTSIDE_FRAMES",
    "KIND_MODULE_FRAME_OVERFLOW",
    "KIND_NAME_ROW_VERTICAL",
    "KIND_NATIVE_LABEL_OFF_CARRIER",
    "KIND_PIN_TEXT_PRESSED",
    "KIND_MODULE_FRAME_OVERLAP",
    "KIND_MODULE_PART_UNASSIGNED",
    "KIND_NC_PIN_CONNECTED",
    "KIND_NETLIST_PARTITION",
    "KIND_OUT_OF_PAGE",
    "KIND_PAGE_KEEPOUT_CONFLICT",
    "KIND_REQUIRED_PIN_NOT_CONNECTED",
    "KIND_SHARED_NET_EXPRESSION_SPLIT",
    "KIND_TEXT_OVERLAP",
    "KIND_UNDECLARED_JUNCTION",
    "KIND_USER_LOCK_VIOLATED",
    "KIND_WIRE_THROUGH_BODY",
    "KIND_WIRE_THROUGH_MODULE_FRAME",
    "PAGE_CHECKER_NAME",
    "PAGE_KINDS",
    "PAGE_MODULE_GAP",
    "NATIVE_LABEL_CARRIER_LIMIT",
    "PRECISION",
    "TOL",
    "UNMEASURED",
    "CheckResult",
    "DerivedNetlist",
    "HardViolation",
    "ReadabilityError",
    "ReadabilityScope",
    "check",
    "check_page",
    "collinear_wire_overlaps",
    "derive_netlist",
]

#: What a caller writes into ``LayoutEvidence.checker`` so a report says which
#: checker produced its findings — the version is part of the name because a
#: later checker changes what "no findings" means.
CHECKER_NAME = "boardwise-readability/1"

#: Decimal places at which two coordinates count as equal (see the module
#: docstring). The drawing world is an integer grid, so the rule is *exact*
#: equality and this only absorbs float noise from a rotation.
PRECISION = 6

#: The tolerance in canvas units, i.e. ``10 ** -PRECISION``.
TOL = 10.0 ** -PRECISION

#: The routing lattice `engines/layout.py` measures (:data:`boardwise.engines.
#: layout.GRID`, echoed rather than imported so the unit rule here is visible in
#: one place). One grid unit is the "same column/row" slack the alignment metric
#: uses; a caller placing on another lattice passes its own.
DEFAULT_GRID = 5.0

#: The value a soft metric takes when the inputs cannot measure it (fewer than
#: two text boxes; no page box). Explicit rather than 0.0, because "0 units
#: apart" is a real, very bad answer that must not double as "cannot tell".
UNMEASURED = -1.0

KIND_NETLIST_PARTITION = "netlist-partition-mismatch"
KIND_DANGLING_WIRE_END = "dangling-wire-end"
KIND_UNDECLARED_JUNCTION = "undeclared-junction"
#: 700S2A: an **explicit after-gate** for the one conductor geometry the older
#: rules deliberately do not judge — two drawn wires sharing a positive-length
#: **collinear** run (180 degrees). A plain crossing at 90 degrees is readable
#: (the editor does not even connect it) and is not this sentence; a 180-degree
#: overlap is two wires printed on one another, so the reader cannot tell which
#: net each belongs to. It is its own kind rather than an extension of
#: ``wire-through-body`` (that check answers "a wire through a *symbol*") and
#: :func:`check` deliberately does **not** call :func:`collinear_wire_overlaps`:
#: a move-after stage calls it explicitly, so an old compile keeps every byte and
#: every finding it had (700S2B owns the integration; 700S2A only ships the
#: checker).
KIND_COLLINEAR_WIRE_OVERLAP = "collinear-wire-overlap"
KIND_WIRE_THROUGH_BODY = "wire-through-body"
KIND_WIRE_ON_PIN_LINE = "wire-on-pin-line"
KIND_TEXT_OVERLAP = "text-overlap"
KIND_TEXT_ON_WIRE = "text-on-wire"
#: 534 r18: a wire's own name row printed **along a vertical run** — the host
#: turns the text 90 degrees (`transform="rotate(-90 …)"` in the render) and the
#: page reads bottom-to-top. A direction defect, not a collision: the row can sit
#: in free space and still be unreadable, which is why `text-overlap`,
#: `text-on-wire` and every box test are blind to it.
KIND_NAME_ROW_VERTICAL = "name-row-vertical"
#: 532: a **symbol's own pin typography** pressed against that same symbol's own
#: rows. A distinct kind because it is a distinct sentence: `text-overlap` is about
#: a *foreign* text landing on a component — the contract's own words, see
#: :func:`text_overlap`'s docstring — while a pin's name landing on its own value
#: row is the library symbol's business, printed inside its own extent, and no
#: placement of ours can move either. Reported (the gate must *see* it: 531 found
#: four such collisions on the landed render and `_text_boxes` had no pin text in
#: it at all) and accounted, not silently dropped.
KIND_PIN_TEXT_PRESSED = "pin-text-press"
KIND_OUT_OF_PAGE = "out-of-page"
KIND_USER_LOCK_VIOLATED = "user-lock-violated"
KIND_NC_PIN_CONNECTED = "nc-pin-connected"
KIND_REQUIRED_PIN_NOT_CONNECTED = "required-pin-not-connected"

#: The kinds, in the order the constraints are checked and reported (053 sec.2's
#: list order, plus 147's two). A test pins the tuple so a kind cannot appear or
#: move without the contract being updated deliberately.
#:
#: 147 added ``wire-on-pin-line`` and ``text-on-wire``: 岳 caught three defects by
#: eye on a page every gate called clean, and both classes are "a conductor drawn
#: where the symbol's own artwork is" — the older
#: ``wire-through-body`` tests a *box*, which a wire lying **along** a pin bar or
#: a flag's glyph never enters, and ``text-overlap`` never looked at a conductor
#: at all. See `outputs/147/FINDINGS.md`.
#: 053W: a conductor drawn **through the measured glyph of a flag**. 147 put a
#: flag's glyph in `_drawn_extents`, so `wire-through-body` can already see a box
#: crossing — but that check answers a *part*'s question and skips a symbol the
#: placed-part table has no owner for only by accident. The flag is the one
#: symbol on the page whose own artwork the reader uses to name a rail, so a wire
#: printed across its pennant is its own sentence: reported with the flag's net,
#: its `symbolRef`, the box that was measured and the wire's net, so a gate can
#: say *which* flag and *which* conductor disagreed.
KIND_FLAG_BODY_ON_WIRE = "flag-body-on-wire"

#: 053Z: a **visible ``native`` label's text box** standing more than one
#: 10-unit lattice step away from the conductor that carries its name.
#:
#: Under `textPlacement: native-attr` the host prints the net name where the
#: attribute move puts it, which is the label box's centre — so a box reserved
#: 40–55 units off its own 5-unit lead is a name the page *prints on a
#: neighbour's wire*, not a name at all. P27 (`test V4`) measured exactly that:
#: `CTS` at (150, 480) with its carrier `110,485 → 110,480` (40 units) and `RI`
#: at (165, 460) with `105,460 → 110,460` (55), both of which `check_wire_
#: multiname` then reported as a *second* `RXD`/`DSR` name. The distance is
#: measured **box to polyline** (all runs, not the anchor and not the
#: lineGroup), so an attribute move that parks the row on another conductor can
#: never again be called a success. A hidden label prints nothing and is not
#: judged; a label with no carrier ink at all is not this sentence.
KIND_NATIVE_LABEL_OFF_CARRIER = "native-label-off-carrier"

#: 053Z's limit, in canvas units: one 10-unit lattice step. Stated here because
#: this check is the one that measures it, and the page compiler's re-seat
#: (`pagecompiler._native_label_seat`) reads the same number rather than
#: growing a second ruler.
NATIVE_LABEL_CARRIER_LIMIT = 10.0

#: How much clear space a flag's glyph keeps from any conductor that is not its
#: own lead, in canvas units (053W 续, 岳's ruling). It is **not a second
#: tolerance**: :data:`boardwise.engines.drawcompiler.FLAG_CLEARANCE` is the same
#: 5 — the distance at which grazing already reads as touching at the host's
#: stroke width — and this module states it under its own name because this check
#: is the one that measures it.
FLAG_BODY_CLEARANCE = 5.0

HARD_KINDS: tuple[str, ...] = (
    KIND_NETLIST_PARTITION,
    KIND_DANGLING_WIRE_END,
    KIND_UNDECLARED_JUNCTION,
    KIND_COLLINEAR_WIRE_OVERLAP,
    KIND_WIRE_THROUGH_BODY,
    KIND_WIRE_ON_PIN_LINE,
    KIND_FLAG_BODY_ON_WIRE,
    KIND_TEXT_OVERLAP,
    KIND_TEXT_ON_WIRE,
    KIND_NAME_ROW_VERTICAL,
    KIND_NATIVE_LABEL_OFF_CARRIER,
    KIND_PIN_TEXT_PRESSED,
    KIND_OUT_OF_PAGE,
    KIND_USER_LOCK_VIOLATED,
    KIND_NC_PIN_CONNECTED,
    KIND_REQUIRED_PIN_NOT_CONNECTED,
)

#: The object prefixes that say "the text in this violation is a row the **host**
#: prints, not one this generator places".
#:
#: Both hard kinds that a *text* participates in name their text as
#: ``objects[0]``, and both draw their text from :func:`_text_boxes`' list.  Two
#: of that list's five members are not ours: a wire's own net name
#: (:func:`_named_wire_rows`, anchored by the host at the midpoint of the wire's
#: longest run) and a rail flag's own name (`_flag_name_row`, printed ten units
#: past the glyph).  The other three — ``texts[i]``, ``labels[i]`` and the flag's
#: own ``powerSymbols[i]`` glyph — are boxes this generator positions, so a
#: violation among them is ours to fix.
#:
#: 530F reads this distinction to decide what an island page may be **delivered
#: with**: the layout can move a box it placed, and it cannot place a row the host
#: prints.  See `drawcompiler.ISLAND_GATE_TOLERATED_LIMITS`.
_HOST_ROW_PREFIX = "segments["
_HOST_ROW_FLAG_SUFFIX = " name"


def is_host_printed_row(object_name: str) -> bool:
    """Is this object a text row the **host** prints rather than one we place?"""
    if object_name.startswith(_HOST_ROW_PREFIX):
        return True
    if _is_pin_text(object_name):
        # 532: a placed part's pin name and number. Not a `_HOST_ROW_PREFIX` case
        # because the name is built in `_text_boxes` and carries the part, but it is
        # the same fact: the host draws it at the symbol's own offsets and the
        # compiler has no primitive for it.
        return True
    return (
        object_name.startswith("powerSymbols[")
        and object_name.endswith(_HOST_ROW_FLAG_SUFFIX)
    )


# ------------------------------------------------- the page-level domain (056)

#: What a caller writes into ``PageLayoutPlan.pageEvidence.checker``. A second
#: vocabulary, not a further constraint: the eleven above judge a drawing, these
#: judge a *page* made of drawings, and a report that merged the two would make
#: "which layer refused" unanswerable (052 sec.8).
PAGE_CHECKER_NAME = "boardwise-page-readability/1"

KIND_MODULE_FRAME_OVERFLOW = "module-frame-overflow"
KIND_MODULE_FRAME_OVERLAP = "module-frame-overlap"
KIND_GEOMETRY_OUTSIDE_FRAMES = "geometry-outside-module-frames"
KIND_MODULE_PART_UNASSIGNED = "module-part-unassigned"
KIND_WIRE_THROUGH_MODULE_FRAME = "wire-through-module-frame"
KIND_SHARED_NET_EXPRESSION_SPLIT = "shared-net-expression-split"
#: 700AN: a page-level ``flow[].mainPath`` edge is refused as a declaration, not
#: only when its wire fails. The drawing rules keep cross-island connections to
#: labels and flags — "跨岛 0 导线，没有例外" (`docs/schematic-style-spec.md` S-15,
#: `docs/multi-island-design.md` sec.7) — so a mainPath mark on a page of two
#: islands is an input that asks for a conductor the page may not draw.  Refused
#: even when the page carries a legal label/flag boundary: the mark itself is the
#: defect, and the fix is to merge the two modules (real copper) or to drop it.
KIND_CROSS_ISLAND_MAIN_PATH = "cross-island-main-path"
#: 700AN: the same rule read from the **geometry**, so a hand-built or old
#: ``LayoutPlan`` cannot bypass the compiler's own refusal: any conductor whose
#: two outer ends land in two module frames is a cross-island wire, whether or not
#: the presentation still says ``mainPath``.  A name (label / flag) at each end is
#: the only legal expression; the mark is not required for this to be a defect.
KIND_CROSS_MODULE_WIRE = "cross-module-wire"
KIND_PAGE_KEEPOUT_CONFLICT = "page-keepout-conflict"

#: The page kinds, in the order :func:`check_page` reports them.
PAGE_KINDS: tuple[str, ...] = (
    KIND_MODULE_FRAME_OVERFLOW,
    KIND_MODULE_FRAME_OVERLAP,
    KIND_GEOMETRY_OUTSIDE_FRAMES,
    KIND_MODULE_PART_UNASSIGNED,
    KIND_WIRE_THROUGH_MODULE_FRAME,
    KIND_SHARED_NET_EXPRESSION_SPLIT,
    KIND_CROSS_ISLAND_MAIN_PATH,
    KIND_CROSS_MODULE_WIRE,
    KIND_PAGE_KEEPOUT_CONFLICT,
)

#: The clear space two module frames must keep (056 sec.2's "模块间距 ≥ 页级
#: 常量"). Echoed here the way :data:`DEFAULT_GRID` is, so the number the rule is
#: applied with is visible where it is applied; `engines/pagecompiler.py` places
#: frames with it and passes its own if it uses another.
PAGE_MODULE_GAP = 40.0

# 097 removed ``PAGE_HIGH_FANOUT``: 069 sec.7 retired the member count at page
# scale ("a rail is a bus at any fan-out") and 096 moved the crossing net's
# wire-or-name decision to
# :func:`~boardwise.core.presentationspec.main_path_wire`, so the constant's only
# remaining reader was the ``check_page(high_fanout=...)`` parameter that was
# accepted and validated but consulted by no rule. Both went together — a number
# kept "for the caller" is a second way of saying what nothing reads.


class ReadabilityError(ValueError):
    """The checker cannot judge these inputs.

    Raised for a structural impossibility rather than for a violation: a plan
    whose part names a symbol no profile was given cannot have its pins
    derived, so constraints 1, 2, 4, 8 and 9 could not be checked at all.
    Reporting "no violations" in that state would be the one answer this
    checker may never give.
    """


@dataclass(frozen=True)
class HardViolation:
    """One failing hard constraint: its kind, the objects it names, the evidence.

    Frozen and self-describing for the same reason `engines/layout.Violation`
    is ("human-readable on every field"): a violation is a value that ends up in
    a report, and a report line that does not say *which* two segments overlap
    costs the reader a search.
    """

    kind: str
    objects: tuple[str, ...]
    evidence: str

    def render(self) -> str:
        """One line, the shape ``LayoutEvidence.hard_violations`` holds."""
        return f"[{self.kind}] {' + '.join(self.objects)}: {self.evidence}"


@dataclass(frozen=True)
class ReadabilityScope:
    """The parts one drawing claims to be a picture of, and nothing else (538A).

    A **block-level** scope, not a relaxation of the whole page: an island's local
    plan is judged against the whole specification, so every declared member whose
    part this island does not place looks unconnected — the measured LDO two-island
    split reports 4 and 3 such findings.  Passing a scope says *which* parts this
    drawing is allowed to be silent about, and the silence is then not a finding.

    What it may **not** do, and why the field is a part set rather than a flag:

    * a part the scope names is still checked — a missing in-scope part is a find;
    * an out-of-scope part that was drawn anyway is still checked by every rule,
      because it is *in* the picture and its pins owe their connections;
    * the two branches that consult it are exactly "the item sits on a part this
      plan does not place" — ``_check_required_pins``' ``placed_part is None`` and
      ``_check_locks``' ``part is None``.  Nothing else reads it: the netlist
      partition and NC checks are unchanged, and the whole page is checked by
      passing no scope at all.
    """

    #: The part ids this drawing draws. Never empty — an empty scope would allow
    #: every omission on the page, which is not a scope but a hole in the checker.
    parts: frozenset[str]
    #: Lock frames this drawing can actually judge.  The defaults preserve the
    #: whole-page / ordinary scoped-check behaviour.  An independent island turns
    #: page locks off because their coordinates are absolute page positions; a
    #: multi-island block also turns module locks off because a block is not
    #: necessarily the module drawing.  Unknown lock parts are still reported.
    check_page_locks: bool = True
    check_module_locks: bool = True


@dataclass
class CheckResult:
    """What one check found: findings and raw metrics, never a score."""
    hard_violations: list[HardViolation] = field(default_factory=list)
    #: Empty in this batch unless a `grammar_checker` was injected; the values
    #: are whatever that checker returned, stored verbatim.
    grammar_findings: list[Any] = field(default_factory=list)
    #: Raw values in canvas units (or counts / ratios, said per key below).
    soft_metrics: dict[str, float] = field(default_factory=dict)
    #: metric -> the lines that explain it; keys are always in `soft_metrics`.
    soft_reasons: dict[str, list[str]] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        """No hard violation, so the drawing is deliverable.

        Deliberately not "and no grammar finding": the grammar layer is a
        separate contract (053 sec.3), and a result could not be `ok` for the
        hard half while carrying findings the caller has chosen not to inject.
        """
        return not self.hard_violations


@dataclass(frozen=True)
class DerivedNetlist:
    """The netlist read off the drawing, independent of any generator state.

    `pin_group` is the *partition* (052 sec.4's comparison unit): every pin maps
    to the sorted tuple of pins it is one node with — itself alone when nothing
    touches it. Sorted and tuple-keyed so two runs and two dictionaries compare
    equal exactly.
    """

    #: ``"<partId>.<pin>"`` -> the tip's page coordinates.
    pin_points: dict[str, tuple[float, float]]
    #: pin -> the sorted group of pins that are one node with it.
    pin_group: dict[str, tuple[str, ...]]
    #: Pins with a conductor on them: a wire, a label or a power symbol. The
    #: question "is this pin attached to anything" is not the same as "is it
    #: alone on its node" (a pin can be wired to a dead end), and both are
    #: asked below.
    wired_pins: frozenset[str]
    #: node (the sorted pin tuple) -> the net ids the drawing states on it, by
    #: the labels and power symbols that hang on that node. Empty for a node
    #: the drawing does not name — which is fine, a net may be carried by wires
    #: alone — and absent for a node with no pin on it.
    node_names: dict[tuple[str, ...], tuple[str, ...]] = field(default_factory=dict)
    #: segment index -> the sorted segment indices it is **one conductor** with
    #: (606). The same union-find that makes `pin_group`, read from the segments'
    #: side: a wire cut at a junction is still one wire, and the page checker
    #: takes a conductor's outer ends rather than one segment's two vertices.
    segment_conductors: dict[int, tuple[int, ...]] = field(default_factory=dict)
    #: conductor (its sorted segment indices) -> the pins on it, sorted.
    conductor_pins: dict[tuple[int, ...], tuple[str, ...]] = field(default_factory=dict)
    #: conductor -> the net ids its labels / power symbols state, sorted. Empty
    #: for a conductor the drawing does not name, whatever it spans.
    conductor_names: dict[tuple[int, ...], tuple[str, ...]] = field(default_factory=dict)

    @property
    def groups(self) -> tuple[tuple[str, ...], ...]:
        """The distinct nodes, sorted — the partition itself."""
        return tuple(sorted(set(self.pin_group.values())))

    def group_of(self, pin: str) -> tuple[str, ...]:
        """The pins on `pin`'s node, sorted; empty for a pin that is not placed."""
        return self.pin_group.get(pin, ())

    def names_of(self, pin: str) -> tuple[str, ...]:
        """The net ids the drawing states on `pin`'s node, sorted (maybe empty)."""
        return self.node_names.get(self.pin_group.get(pin, ()), ())


# ------------------------------------------------------------------ derivation


@dataclass(frozen=True)
class _PlacedPart:
    """One plan part with its profile applied: pins in page coordinates.

    The pose travels with it (147) because constraint 4b asks about the pin's
    **drawn line**, which is a symbol-local fact only the pose turns into page
    coordinates — and it must be the same pose `_in_page` used for the tips, or a
    pin's line and its own tip would describe two different places.
    """

    part_id: str
    symbol_ref: str
    pins: dict[str, tuple[float, float]]
    body: Box | None
    x: float = 0.0
    y: float = 0.0
    rotation: float = 0.0
    mirror: bool = False


def derive_netlist(
    layout_plan: LayoutPlan,
    profiles: Mapping[str, SymbolProfile] | Iterable[SymbolProfile],
) -> DerivedNetlist:
    """Read the netlist the drawing actually makes (see the module docstring).

    Public because it is the single most checkable claim of this module and
    because a caller debugging "why does the checker think these are one node"
    wants it without re-running the whole check. Every rule it applies is
    listed in the module docstring; nothing here consults a spec, so the result
    is a fact about the picture.
    """
    profile_map = _profile_map(profiles)
    return _derive(layout_plan, _placed_parts(layout_plan, profile_map))


def _profile_map(
    profiles: Mapping[str, SymbolProfile] | Iterable[SymbolProfile],
) -> dict[str, SymbolProfile]:
    """Normalise the caller's profiles to ``symbolRef -> SymbolProfile``.

    Both spellings are accepted because both are natural at a call site: a
    mapping when the caller already keyed by symbol, an iterable when they are
    reading a directory of profiles. A mapping whose key disagrees with the
    profile's own ``symbol_ref`` is refused rather than trusted — silently
    checking a part against the wrong symbol's pins is the worst failure mode
    this module has.
    """
    out: dict[str, SymbolProfile] = {}
    if isinstance(profiles, Mapping):
        for key, profile in profiles.items():
            if not isinstance(profile, SymbolProfile):
                raise ReadabilityError(
                    f"profiles[{key!r}] is {type(profile).__name__}, expected a "
                    "SymbolProfile"
                )
            if str(key) != profile.symbol_ref:
                raise ReadabilityError(
                    f"profiles[{key!r}] holds the profile of "
                    f"{profile.symbol_ref!r} — a mapping is keyed by the symbol it "
                    "describes, or a part gets checked against another symbol's pins"
                )
            out[profile.symbol_ref] = profile
        return out
    try:
        items = list(profiles)
    except TypeError as exc:
        raise ReadabilityError(
            "profiles must be a mapping symbolRef -> SymbolProfile, or an iterable "
            f"of SymbolProfile, got {type(profiles).__name__}"
        ) from exc
    for index, profile in enumerate(items):
        if not isinstance(profile, SymbolProfile):
            raise ReadabilityError(
                f"profiles[{index}] is {type(profile).__name__}, expected a "
                "SymbolProfile"
            )
        if profile.symbol_ref in out:
            raise ReadabilityError(
                f"two profiles claim symbol {profile.symbol_ref!r} — one symbol has "
                "one geometry, or the pins of a part are ambiguous"
            )
        out[profile.symbol_ref] = profile
    return out


def _placed_parts(
    layout_plan: LayoutPlan, profile_map: Mapping[str, SymbolProfile]
) -> list[_PlacedPart]:
    """Map every plan part's profile into page coordinates."""
    out: list[_PlacedPart] = []
    for part in layout_plan.parts:
        profile = profile_map.get(part.symbol_ref)
        if profile is None:
            raise ReadabilityError(
                f"parts[{part.part_id}] is drawn with symbol {part.symbol_ref!r} and "
                "no profile for it was given — without the symbol's pin tips the "
                "netlist cannot be derived, and a check that skipped this part "
                "would report a circuit it never read"
            )
        pins = {
            str(pin.number): _in_page(pin.tip, part)
            for pin in profile.pins
        }
        out.append(_PlacedPart(
            part_id=part.part_id,
            symbol_ref=part.symbol_ref,
            pins=pins,
            body=_body_in_page(profile.body, part),
            x=part.x,
            y=part.y,
            rotation=part.rotation,
            mirror=part.mirror,
        ))
    return out


def _in_page(local: tuple[float, float], part: Any) -> tuple[float, float]:
    """A symbol-local point in page coordinates, through the part's pose.

    One function for pin tips and body corners so the two can never disagree
    about which rotation convention the drawing uses.
    """
    return transform_point(
        local[0], local[1],
        rotation=part.rotation, mirror=part.mirror, ox=part.x, oy=part.y,
    )


def _body_in_page(body: Box | None, part: Any) -> Box | None:
    """The drawn extent, transformed and re-bounded.

    Four corners through the pose and an axis-aligned bound of the result: a box
    rotated by 90 degrees is no longer the same rectangle, and a check that kept
    the local box would test a region the symbol does not occupy.

    147: the fold itself is :func:`~boardwise.core.symbolprofile.pose_box` — the
    compiler reserves, routes around, previews and *checks* one box, and it is
    this call that makes "what the checker tests" and "what the router avoided"
    the same rectangle by construction rather than by four agreeing copies.
    """
    return pose_box(
        body, rotation=part.rotation, mirror=part.mirror, ox=part.x, oy=part.y
    )


def _segment_links(
    segments: Sequence[Sequence[tuple[float, float]]],
) -> list[tuple[int, int]]:
    """The segment index pairs the editor joins — one function, both readers.

    A vertex of one wire on another wire's *span* is a tee: the editor joins it
    (that is why a missing junction is a finding of its own). Two wires that
    merely cross stay separate — measured editor behaviour. `_derive` unions
    these pairs into pin groups and :func:`_cross_module_wires` groups the same
    pairs into conductors, so the two can never answer "one wire?" differently.
    """
    links: list[tuple[int, int]] = []
    for index, points in enumerate(segments):
        for other, other_points in enumerate(segments):
            if index == other:
                continue
            if any(_on_polyline(point, other_points) for point in points):
                links.append((index, other))
    return links


def _derive(layout_plan: LayoutPlan, placed: list[_PlacedPart]) -> DerivedNetlist:
    """Union-find over every conductive element (see the module docstring)."""
    union = _UnionFind()
    pin_points: dict[str, tuple[float, float]] = {}
    for part in placed:
        for number, point in part.pins.items():
            pin_points[f"{part.part_id}.{number}"] = point

    segments = [segment.points for segment in layout_plan.segments]
    for index in range(len(segments)):
        union.find(f"seg:{index}")

    # See `_segment_links`: a vertex on another wire's span is a tee, a mere
    # crossing is not a connection.
    links = _segment_links(segments)
    for left, right in links:
        union.union(f"seg:{left}", f"seg:{right}")

    anchors: list[tuple[str, tuple[float, float]]] = [
        (f"lbl:{index}", (label.x, label.y))
        for index, label in enumerate(layout_plan.labels)
    ]
    anchors.extend(
        (f"pwr:{index}", (symbol.x, symbol.y))
        for index, symbol in enumerate(layout_plan.power_symbols)
    )
    # The net each label / power symbol *states*, by the ref that carries it.
    named: list[tuple[str, str]] = [
        (f"lbl:{index}", label.net)
        for index, label in enumerate(layout_plan.labels)
        if label.net
    ]
    named.extend(
        (f"pwr:{index}", symbol.net)
        for index, symbol in enumerate(layout_plan.power_symbols)
        if symbol.net
    )

    wired: set[str] = set()
    by_point: dict[tuple[float, float], list[str]] = {}
    for ref, point in anchors:
        by_point.setdefault(_key(point), []).append(ref)
    for pin, point in pin_points.items():
        ref = f"pin:{pin}"
        by_point.setdefault(_key(point), []).append(ref)
        for index, points in enumerate(segments):
            if _on_polyline(point, points):
                union.union(ref, f"seg:{index}")
                wired.add(pin)
        for anchor_ref, anchor_point in anchors:
            if _same_point(point, anchor_point):
                union.union(ref, anchor_ref)
                wired.add(pin)

    for ref, point in anchors:
        for index, points in enumerate(segments):
            if _on_polyline(point, points):
                union.union(ref, f"seg:{index}")

    # Anything sharing one point is one node: a label sitting on a pin tip, two
    # labels on one wire end, a power symbol dropped on a junction.
    for refs in by_point.values():
        for ref in refs[1:]:
            union.union(refs[0], ref)

    # Same net id over labels / power symbols: that is what a name means.
    by_name: dict[str, list[str]] = {}
    for ref, net_id in named:
        by_name.setdefault(net_id, []).append(ref)
    for refs in by_name.values():
        for ref in refs[1:]:
            union.union(refs[0], ref)

    nodes: dict[str, list[str]] = {}
    for pin in pin_points:
        nodes.setdefault(union.find(f"pin:{pin}"), []).append(pin)
    pin_group: dict[str, tuple[str, ...]] = {}
    group_of_root: dict[str, tuple[str, ...]] = {}
    for root, pins in nodes.items():
        group = tuple(sorted(pins))
        group_of_root[root] = group
        for pin in group:
            pin_group[pin] = group

    # The names each node carries: what the drawing *states* about which net a
    # node is (052 sec.4 compares naming semantics as well as partitions).
    # Nodes with no pin are not recorded — there is nothing to compare them to.
    names: dict[tuple[str, ...], set[str]] = {}
    for ref, net_id in named:
        group = group_of_root.get(union.find(ref))
        if group is not None:
            names.setdefault(group, set()).add(net_id)

    # 606: the same partition read from the segments' side, but only where the
    # drawing **joins metal**: a tee, a pin on a span, a label on a span. The
    # node partition above also merges by *name* (two `VIN` labels anywhere are
    # one node to the netlist); that is a statement about the net, not a
    # conductor, and grouping a conductor by it would call two separate `GND`
    # wires one wire with four outer ends. So this view uses the geometric links
    # only, and reads names / pins by "sits on this conductor's spans" — the
    # same `_on_polyline` the node derivation uses.
    conductor = _UnionFind()
    for index in range(len(segments)):
        conductor.find(f"seg:{index}")
    for left, right in links:
        conductor.union(f"seg:{left}", f"seg:{right}")
    segments_by_root: dict[str, list[int]] = {}
    for index in range(len(segments)):
        segments_by_root.setdefault(conductor.find(f"seg:{index}"), []).append(index)
    segment_conductors: dict[int, tuple[int, ...]] = {}
    conductor_pins: dict[tuple[int, ...], tuple[str, ...]] = {}
    conductor_names: dict[tuple[int, ...], tuple[str, ...]] = {}
    anchor_points = dict(anchors)
    for members in segments_by_root.values():
        group = tuple(sorted(members))
        for index in group:
            segment_conductors[index] = group
        conductor_pins[group] = tuple(sorted(
            pin for pin, point in pin_points.items()
            if any(_on_polyline(point, segments[index]) for index in group)
        ))
        conductor_names[group] = tuple(sorted({
            net_id for ref, net_id in named
            if any(_on_polyline(anchor_points[ref], segments[index]) for index in group)
        }))
    return DerivedNetlist(
        pin_points=pin_points,
        pin_group=pin_group,
        wired_pins=frozenset(wired),
        node_names={group: tuple(sorted(found)) for group, found in names.items()},
        segment_conductors=segment_conductors,
        conductor_pins=conductor_pins,
        conductor_names=conductor_names,
    )


# ------------------------------------------------------------------ the check


def check(
    layout_plan: LayoutPlan,
    circuit_spec: CircuitSpec,
    presentation_spec: PresentationSpec,
    profiles: Mapping[str, SymbolProfile] | Iterable[SymbolProfile],
    *,
    grammar_checker: Callable[..., Iterable[Any]] | None = None,
    page_box: Box | None = None,
    keepouts: Sequence[Box] = (),
    grid: float = DEFAULT_GRID,
    scope: ReadabilityScope | None = None,
) -> CheckResult:
    """Run the hard constraints and measure the soft metrics.

    ``profiles`` is the set of :class:`SymbolProfile` the plan's symbols were
    drawn with, as a mapping ``symbolRef -> SymbolProfile`` or any iterable of
    profiles. A plan part whose symbol is missing from it is a
    :class:`ReadabilityError`, not a silently skipped part.

    ``grammar_checker`` is the injection point for the *drawing grammar*
    (053 sec.3, another batch): when given, it is called as
    ``grammar_checker(layout_plan, circuit_spec, presentation_spec, profiles)``
    with the four inputs above — `profiles` already normalised to the mapping —
    and whatever iterable it returns is stored in `grammar_findings` verbatim,
    findings unread and unvalidated. When it is ``None`` (the default, and this
    batch), `grammar_findings` is empty. It is called even when hard violations
    are present: the two layers answer different questions and a caller that
    wants the grammar silenced can pass nothing.

    ``page_box`` is ``[minX, minY, maxX, maxY]`` in canvas units, because a
    :class:`LayoutPlan` deliberately carries no page size (a plan says where
    things are, not how big the sheet is) — the caller that knows the target
    sheet passes it. ``None`` means "the caller did not state a page", and the
    page half of constraint 6 is then **not evaluated** rather than guessed;
    ``keepouts`` (a title block, a reserved region) is still checked.
    ``grid`` is the lattice the alignment metric treats as "the same column or
    row" (:data:`DEFAULT_GRID` = :data:`boardwise.engines.layout.GRID`).

    ``scope`` (538A) is the optional, explicit set of parts this drawing is a
    picture of — an island's local plan. ``None`` (the default) is the whole page
    and changes nothing. When given, it suppresses a declared net member or user
    lock whose **part is not placed** only when that declared part is outside the
    scope. An in-scope part the plan fails to place is still reported, an
    out-of-scope part that was drawn anyway is checked by every rule as before,
    and the netlist / NC checks never consult it.  Its two lock-frame switches
    default to True; they let a block caller say that page or module coordinates
    are outside its frame, never that an unknown lock part may be ignored.  There
    is deliberately no "allow missing parts" switch for a whole page: a scope
    names parts, and an empty one is refused.

    Nothing here mutates an input, and the result is deterministic: violations
    come out in :data:`HARD_KINDS` order, and inside one constraint in the
    document order of the object that names them.
    """
    for value, expected in (
        (layout_plan, LayoutPlan),
        (circuit_spec, CircuitSpec),
        (presentation_spec, PresentationSpec),
    ):
        if not isinstance(value, expected):
            raise ReadabilityError(
                f"{expected.__name__} expected, got {type(value).__name__}"
            )
    if isinstance(grid, bool) or not isinstance(grid, (int, float)) or grid <= 0:
        raise ReadabilityError(
            f"grid must be a positive number of canvas units, got {grid!r}"
        )
    if scope is not None:
        if not isinstance(scope, ReadabilityScope):
            raise ReadabilityError(
                "scope must be a ReadabilityScope or None, got "
                f"{type(scope).__name__} — the whole page is checked by passing no "
                "scope at all"
            )
        if not scope.parts:
            raise ReadabilityError(
                "scope names no part — an empty scope would let every omission on "
                "the page pass, which is not a scope but a hole in the checker"
            )
        for name in ("check_page_locks", "check_module_locks"):
            if not isinstance(getattr(scope, name), bool):
                raise ReadabilityError(
                    f"scope.{name} must be bool, got "
                    f"{type(getattr(scope, name)).__name__}"
                )
    window = frozenset(scope.parts) if scope is not None else None
    page = check_box(page_box, "page_box", ReadabilityError)
    keep = []
    for index, item in enumerate(keepouts):
        box = check_box(item, f"keepouts[{index}]", ReadabilityError)
        if box is None:
            raise ReadabilityError(
                f"keepouts[{index}] is not a box — an absent keep-out is one the "
                "caller should not have listed"
            )
        keep.append(box)

    profile_map = _profile_map(profiles)
    placed = _placed_parts(layout_plan, profile_map)
    net = _derive(layout_plan, placed)

    violations: list[HardViolation] = []
    violations.extend(_check_netlist(circuit_spec, net, profile_map))
    violations.extend(_check_wire_ends(layout_plan, net))
    violations.extend(_check_junctions(layout_plan))
    violations.extend(_check_bodies(layout_plan, placed, profile_map))
    violations.extend(_check_wire_on_pin_line(layout_plan, placed, profile_map))
    # 053W's clearance rule belongs to the native text model: a page that did not
    # ask for `textPlacement: "native-attr"` keeps the old layout byte-for-byte,
    # glyph contact included. The specialised audit still measures any plan.
    if presentation_spec.text_placement == TEXT_PLACEMENT_NATIVE:
        violations.extend(_check_flag_body_on_wire(layout_plan, profile_map))
    violations.extend(_check_text(layout_plan, placed, profile_map))
    violations.extend(_check_text_on_wire(layout_plan, profile_map))
    violations.extend(_check_named_wire_rows(layout_plan))
    violations.extend(
        _check_native_label_carriers(layout_plan, placed, profile_map)
    )
    violations.extend(
        _check_page(layout_plan, placed, page, keep, profile_map)
    )
    violations.extend(
        _check_locks(presentation_spec, layout_plan, circuit_spec, scope=scope)
    )
    violations.extend(_check_nc(circuit_spec, net, profile_map))
    violations.extend(
        _check_required_pins(circuit_spec, net, placed, profile_map, scope=window)
    )

    findings: list[Any] = []
    if grammar_checker is not None:
        findings = list(
            grammar_checker(layout_plan, circuit_spec, presentation_spec, profile_map)
            or ()
        )

    metrics, reasons = _soft_metrics(
        layout_plan, presentation_spec, placed, page, grid, profile_map,
    )
    return CheckResult(
        hard_violations=violations,
        grammar_findings=findings,
        soft_metrics=metrics,
        soft_reasons=reasons,
    )


# ------------------------------------------------------- 1. netlist identity


def _check_netlist(
    circuit_spec: CircuitSpec,
    net: DerivedNetlist,
    profile_map: Mapping[str, SymbolProfile],
) -> list[HardViolation]:
    """Constraint 1: the plan's partition *and* naming are the spec's.

    Three directions, because the mistakes are not each other's negation:

    * **joined in the plan, not in the spec** — a wire merged two nodes the
      spec keeps apart, or attached a pin the spec never mentions (the
      "undeclared short", and the reason an unmentioned pin counts as a node of
      its own);
    * **declared as one node, split in the plan** — a wire is missing, or runs
      to the wrong pin;
    * **named as another net** — the membership is right but a label or power
      symbol on the node states a net id the spec does not use for those pins.
      052 sec.4 asks for naming semantics as well as the partition, and a
      membership-only comparison cannot see a swapped flag on two one-pin
      nets: both partitions are "each pin alone".

    Reported per merged group, per split net and per misnamed node, so one
    wiring mistake is one finding. A pin declared NC is out of the domain (and
    out of the naming check) because the spec's own schema already forbids it
    being a net member, and constraint 8 owns that mistake — reporting it twice
    would double-count.
    """
    out: list[HardViolation] = []
    # **One ruler, three uses** (see :func:`_canonical_nc_pins`): the exclusion
    # set, the naming check below and `_role_node_expectations`'s guard are the
    # same statement about the same pads, so a raw ``nc[].pin`` spelling may not
    # be compared against the netlist's profile-number keys here — that would put
    # the exclusion set out of reach of the drawing it is meant to exclude.
    nc_pins = _canonical_nc_pins(circuit_spec, profile_map)
    spec_net_of = _role_node_expectations(circuit_spec, profile_map)
    domain = {pin for pin in net.pin_points if pin not in nc_pins}
    merged: set[tuple[str, ...]] = set()

    for group in net.groups:
        pins = [pin for pin in group if pin in domain]
        if len(pins) < 2:
            continue
        net_ids = {spec_net_of.get(pin, "") for pin in pins}
        if len(net_ids) == 1 and "" not in net_ids:
            continue  # every pin of this node is on one declared net
        merged.add(group)
        described = ", ".join(
            f"{pin} on net {spec_net_of[pin]!r}"
            if spec_net_of.get(pin)
            else f"{pin} unmentioned"
            for pin in pins
        )
        out.append(HardViolation(
            KIND_NETLIST_PARTITION,
            tuple(f"pins[{pin}]" for pin in pins),
            f"the plan makes these pins one node ({described}), but the spec does "
            "not put them on one net — an undeclared connection the drawing added",
        ))

    for spec_net in circuit_spec.nets:
        present = sorted(
            pin for pin, net_id in spec_net_of.items()
            if net_id == spec_net.id and pin in domain
        )
        if len(present) < 2:
            continue
        nodes: dict[tuple[str, ...], list[str]] = {}
        for pin in present:
            nodes.setdefault(net.group_of(pin), []).append(pin)
        if len(nodes) == 1:
            continue
        split = " ; ".join(
            ", ".join(pins) for _, pins in sorted(nodes.items())
        )
        out.append(HardViolation(
            KIND_NETLIST_PARTITION,
            ("circuitSpec.nets[%s]" % spec_net.id,)
            + tuple(f"pins[{pin}]" for pin in present),
            f"net {spec_net.id!r} puts these pins on one node, but the plan has "
            f"them on {len(nodes)} separate node(s): {split}",
        ))

    for group in net.groups:
        if group in merged or any(pin in nc_pins for pin in group):
            continue
        drawn = net.node_names.get(group, ())
        if not drawn:
            continue
        declared = sorted({spec_net_of[pin] for pin in group if spec_net_of.get(pin)})
        if declared == list(drawn):
            continue
        what = (
            "the spec puts them on " + ", ".join(repr(name) for name in declared)
            if declared
            else "the spec does not put them on any net"
        )
        out.append(HardViolation(
            KIND_NETLIST_PARTITION,
            tuple(f"circuitSpec.nets[{name}]" for name in declared)
            + tuple(f"pins[{pin}]" for pin in group),
            "the drawing states the net name(s) "
            + ", ".join(repr(name) for name in drawn)
            + " on the node these pins share, but "
            + what
            + " — a name is a claim about which node this is (052 sec.4)",
        ))
    return out


def _role_node_expectations(
    circuit_spec: CircuitSpec, profile_map: Mapping[str, SymbolProfile]
) -> dict[str, str]:
    """``pin -> the net it is on``, a role's other pins included (060 sec.2).

    The pins of one role are **one node inside the symbol**
    (`core.symbolprofile.role_siblings`): the measured AMS1117 draws VOUT on both
    sides of its body, and a spec that puts one of them on a net puts the node
    there. So the expectation this checker grades the drawing against includes
    them — a drawing that leaves one of them floating is reported, and a drawing
    that wires it is not reported as an "undeclared connection".

    Two spec statements are never bent: a pin in ``nc[]`` is an explicit
    no-connect, and a pin the spec itself puts on *another* net is the one-role-
    two-nets contradiction `circuit-invalid` owns.
    """
    declared: dict[str, str] = {}
    for spec_net in circuit_spec.nets:
        for member in spec_net.members:
            declared[member] = spec_net.id
    # **115-②, one ruler.** A spec writes ``<partId>.<pin>`` with whatever token
    # the symbol uses: the flyback's ``D1`` declares ``A``/``K`` (names) while the
    # very same library profile numbers them ``1``/``2``, and the sibling ``D2``
    # in the same document writes ``1``/``2``. The derived netlist's keys come
    # from the **profile's numbers**, so a name-spelled member never matched one
    # and the comparison graded two different keys — ``D1.A`` was "a pin the
    # symbol has not got" while ``D1.1`` sat on the drawn node unmentioned.
    #
    # Both spellings are resolved to the profile's number here, through the same
    # "number first, then name" rule :func:`drawcompiler._pin_of_token` and
    # ``grammar.base.profile_pin_for`` apply. Keeping the **number** as the one
    # key is deliberate: giving ``pins`` a name key as well would put one pad on
    # its own node **twice**, which corrupts the partition this whole constraint
    # compares. One key space, one ruler — no second, disagreeing measure.
    canonical: dict[str, str] = {}
    for member, net_id in declared.items():
        canonical[_canonical_pin(circuit_spec, profile_map, member)] = net_id
    declared = canonical
    # The same ruler answers "which pads did the spec call NC" (:func:`_canonical_nc_pins`).
    nc_pins = _canonical_nc_pins(circuit_spec, profile_map)
    out = dict(declared)
    for member in sorted(declared):
        net_id = declared[member]
        part_id, _, token = member.partition(".")
        part = circuit_spec.part(part_id)
        profile = profile_map.get(part.symbol_ref) if part is not None else None
        if profile is None:
            continue
        for pin in role_siblings(profile, token):
            spelling = pin.number or pin.name
            if not spelling:
                continue
            # `role_siblings` hands back the profile's own pins, so `spelling`
            # is a bare **number** — the guard has to ask about the key the
            # netlist (and `nc_pins`) actually stores, `<partId>.<number>`.
            # Comparing the bare token against ``{"U1.2"}`` was always false, so
            # this "nc[] is the explicit exception" never fired and a correctly
            # drawn NC sibling was demanded to be wired anyway.
            if f"{part_id}.{spelling}" in nc_pins:
                continue
            siblings_net = (
                declared.get(f"{part_id}.{spelling}")
                or declared.get(f"{part_id}.{pin.name}")
            )
            if siblings_net and siblings_net != net_id:
                continue
            out.setdefault(f"{part_id}.{spelling}", net_id)
    return out


def _profile_of(
    circuit_spec: CircuitSpec, profile_map: Mapping[str, SymbolProfile], pin: str
) -> SymbolProfile | None:
    """The profile of the part `pin` names, or ``None``."""
    part = circuit_spec.part(pin.partition(".")[0])
    return profile_map.get(part.symbol_ref) if part is not None else None


def _profile_pin_ruler(profile: SymbolProfile | None, token: str) -> str:
    """The **one** spelling this module reads a pin by: number first, then name.

    The same rule `drawcompiler._pin_of_token` and `grammar.base.profile_pin_for`
    apply, for the same reason — a spec may name a pin either way, and the two
    must not become two rulers. A token the profile cannot resolve is returned
    unchanged, so a spec naming a pin the symbol genuinely lacks is still
    reported as such (constraint 9's "the symbol has no such pin") instead of
    being silently folded onto some other pad.
    """
    if profile is None or not token:
        return token
    pin = profile.pin(token)
    if pin is not None:
        return str(pin.number)
    for candidate in profile.pins:
        if candidate.name == token:
            return str(candidate.number)
    return token


def _canonical_pin(
    circuit_spec: CircuitSpec,
    profile_map: Mapping[str, SymbolProfile],
    pin: str,
) -> str:
    """A spec's ``<partId>.<token>`` written the way the derived netlist keys it.

    ``_placed_parts`` builds ``DerivedNetlist.pin_points`` from the **profile's
    numbers** (``str(pin.number)``), so every comparison of a spec pin against
    the drawing has to pass through :func:`_profile_pin_ruler` first — otherwise
    a spec that names a pad by its **name** (``D1.K``) grades against a key that
    does not exist (``D1.2`` is the real one) and the check reports a circuit it
    never read. **115-②** made that rule explicit for net members; this is the
    same ruler lifted to one place so the ``nc[]`` set, the net members and the
    constraint-8 lookup cannot drift apart again.
    """
    part_id, _, token = pin.partition(".")
    return f"{part_id}.{_profile_pin_ruler(_profile_of(circuit_spec, profile_map, pin), token)}"


def _canonical_nc_pins(
    circuit_spec: CircuitSpec, profile_map: Mapping[str, SymbolProfile]
) -> set[str]:
    """The ``nc[]`` pins in the netlist's own spelling — **one** ruler, three uses.

    ``circuitSpec.nc`` is written by the engineer (or an AI) with whatever token
    the symbol uses, so the raw ``item.pin`` string (``"D1.K"``) is *not* a key
    the derived netlist has; ``DerivedNetlist`` speaks the profile's numbers
    (``"D1.2"``). Constraint 1's exclusion set, constraint 8's lookup and
    :func:`_role_node_expectations`' "nc[] is the explicit exception" guard all
    mean this one set, so they read it from here instead of each normalising (or
    forgetting to normalise) on its own.
    """
    return {
        _canonical_pin(circuit_spec, profile_map, item.pin)
        for item in circuit_spec.nc
    }


# ------------------------------------------------------------- 2. wire ends


def _check_wire_ends(
    layout_plan: LayoutPlan, net: DerivedNetlist
) -> list[HardViolation]:
    """Constraint 2: every wire end lands on something real.

    052 sec.6 lets an *open interface* or an explicit NC be electrically
    dangling; it does not let a wire end in mid-air. The net is legitimised by
    the label or port that names it, which is a thing at the wire's end — so a
    bare end is reported and the message says what would have marked it.
    """
    out: list[HardViolation] = []
    for index, segment in enumerate(layout_plan.segments):
        for position, point in enumerate((segment.points[0], segment.points[-1])):
            landing = _landing(layout_plan, net, point, skip_segment=index)
            if landing is None:
                out.append(HardViolation(
                    KIND_DANGLING_WIRE_END,
                    (f"segments[{index}]",),
                    f"its {'start' if position == 0 else 'end'} "
                    f"({point[0]:g}, {point[1]:g}) lands on nothing — no pin tip, "
                    "wire, junction, label or power symbol is there; an open "
                    "interface still has to be named by a label or port at its end",
                ))
    return out


def _landing(
    layout_plan: LayoutPlan,
    net: DerivedNetlist,
    point: tuple[float, float],
    *,
    skip_segment: int,
) -> str | None:
    """What `point` touches, or ``None``: the constraint-2 vocabulary, named."""
    for pin, tip in net.pin_points.items():
        if _same_point(point, tip):
            return f"pins[{pin}]"
    for index, segment in enumerate(layout_plan.segments):
        if index == skip_segment:
            continue
        if _on_polyline(point, segment.points):
            return f"segments[{index}]"
    for index, junction in enumerate(layout_plan.junctions):
        if _same_point(point, (junction.x, junction.y)):
            return f"junctions[{index}]"
    for index, label in enumerate(layout_plan.labels):
        if _same_point(point, (label.x, label.y)):
            return f"labels[{index}]"
    for index, symbol in enumerate(layout_plan.power_symbols):
        if _same_point(point, (symbol.x, symbol.y)):
            return f"powerSymbols[{index}]"
    return None


# -------------------------------------------------------------- 3. junctions


def _check_junctions(layout_plan: LayoutPlan) -> list[HardViolation]:
    """Constraint 3: a tee into another wire's span needs its junction dot.

    "Tee" means a vertex of one wire lying strictly inside another wire's drawn
    span; two wires meeting end-to-end, or crossing straight through each other,
    need no dot (the second is measured editor behaviour: a plain crossing is
    not a connection at all). A junction declared at the point satisfies it; the
    finding names both segments so the reader can see which wire has to move or
    which dot has to be added.
    """
    out: list[HardViolation] = []
    junction_points = [(item.x, item.y) for item in layout_plan.junctions]
    reported: set[tuple[int, tuple[float, float]]] = set()
    for index, segment in enumerate(layout_plan.segments):
        for point in segment.points:
            for other_index, other in enumerate(layout_plan.segments):
                if other_index == index:
                    continue
                if not _on_polyline(point, other.points):
                    continue
                if _same_point(point, other.points[0]):
                    continue
                if _same_point(point, other.points[-1]):
                    continue
                key = (index, _key(point))
                if key in reported:
                    continue
                if any(_same_point(point, item) for item in junction_points):
                    continue
                reported.add(key)
                out.append(HardViolation(
                    KIND_UNDECLARED_JUNCTION,
                    (f"segments[{index}]", f"segments[{other_index}]"),
                    f"a vertex of segments[{index}] at ({point[0]:g}, "
                    f"{point[1]:g}) tees into the span of segments[{other_index}] "
                    "and no junction is declared there — the editor draws the dot "
                    "and joins the nets; declare the junction or route to the "
                    "other wire's end",
                ))
    return out


# --------------------------------------------------- 3b. collinear wire overlap


def collinear_wire_overlaps(layout_plan: LayoutPlan) -> list[HardViolation]:
    """Every **positive-length collinear overlap** between two drawn sub-edges.

    700S2A's explicit after-gate, and the one hard question the older
    constraints leave open: two wires drawn along the same line share a run, and
    the page cannot say which net each one carries. 岳's ruling is the
    boundary — a 90-degree crossing with no junction is acceptable (the editor
    does not connect it and the reader can follow both wires through the
    crossing), while a 180-degree collinear overlap is not.

    The ruler is the existing :func:`_collinear_overlap` with :data:`TOL`, reused
    rather than copied: it already answers "how many units do these two
    collinear pieces share", returns 0 for a crossing (not collinear), 0 for two
    pieces meeting end to end, and 0 for a zero-length piece.  So the whole rule
    is one comparison, and a caller that later changes the tolerance changes
    both the pin-line check and this one together.

    What is reported, in the order the plan draws it:

    * different segments, same net or different net, any direction — a
      **reversed** overlap and a **complete duplicate** are the same sentence;
    * one segment's own sub-edges when a folded polyline doubles back over a
      run it already drew (non-adjacent or folded-back pieces alike).

    What is **not** reported, because it is not this defect:

    * two pieces sharing exactly one endpoint (overlap 0) — the normal
      end-to-end join, and a shared endpoint with a corner;
    * parallel pieces, collinear but disjoint pieces, a 90-degree crossing with
      no junction, and an ordinary T where one wire merely *touches* another at
      a point.  The T is :func:`_check_junctions`' question (``undeclared-
      junction``), not this one.

    This function is **not** called by :func:`check`: an old compile's findings
    and bytes stay exactly as they were.  A move-after stage calls it directly,
    which is why it takes the plan alone and reads nothing else.

    Findings name both ``segments[i].edges[k]`` objects, both nets and the
    measured length, and are sorted by ``(segment, sub-edge)`` pairs so two runs
    over one plan agree line for line.
    """
    if not isinstance(layout_plan, LayoutPlan):
        raise ReadabilityError(
            f"LayoutPlan expected, got {type(layout_plan).__name__}"
        )
    edges = [
        (index, position, segment.net, start, end)
        for index, segment in enumerate(layout_plan.segments)
        for position, (start, end) in enumerate(_edges(list(segment.points)))
    ]
    found: list[tuple[tuple[int, int, int, int], HardViolation]] = []
    for left in range(len(edges)):
        a_index, a_position, a_net, a_start, a_end = edges[left]
        for right in range(left + 1, len(edges)):
            b_index, b_position, b_net, b_start, b_end = edges[right]
            overlap = _collinear_overlap(a_start, a_end, b_start, b_end)
            if overlap <= TOL:
                continue
            found.append((
                (a_index, a_position, b_index, b_position),
                HardViolation(
                    KIND_COLLINEAR_WIRE_OVERLAP,
                    (
                        f"segments[{a_index}].edges[{a_position}]",
                        f"segments[{b_index}].edges[{b_position}]",
                    ),
                    f"segments[{a_index}].edges[{a_position}] ({a_net or 'unnamed'}) "
                    f"and segments[{b_index}].edges[{b_position}] "
                    f"({b_net or 'unnamed'}) run collinear over the same "
                    f"{overlap:g} units — a 180-degree overlap prints two wires "
                    "on one line, so the reader cannot tell which net each one "
                    "carries; a plain crossing at 90 degrees is not this finding",
                ),
            ))
    found.sort(key=lambda item: item[0])
    return [item[1] for item in found]


# ----------------------------------------------------------------- 4. bodies


def _drawn_extents(
    layout_plan: LayoutPlan,
    placed: list[_PlacedPart],
    profile_map: Mapping[str, SymbolProfile],
) -> list[tuple[str, Box, str]]:
    """``(name, box, owner)`` for every drawn symbol extent on the canvas (147).

    A part's body and a **flag's glyph** in one set, because a wire crossing either
    is the same defect: the conductor is drawn where the symbol's own artwork is.
    147 added the flags after 岳 saw a rail flag's pennant printed *on* the trunk
    that feeds it (`outputs/147/17_wire_on_lines_146.txt`: three overlaps of five
    units each on `SEC_12V`). A flag's glyph had a box in the page/keep-out and
    text halves of this checker since 143c, but no constraint ever tested a
    **wire** against it.

    ``owner`` is what a text row is exempt from: a part's own designator may sit
    inside its own extent, and a flag's own name may sit inside its own glyph, but
    neither may reach into another object's.
    """
    out: list[tuple[str, Box, str]] = []
    for part in placed:
        if part.body is not None:
            out.append((f"parts[{part.part_id}]", part.body, part.part_id))
    for index, symbol in enumerate(layout_plan.power_symbols):
        glyph = _flag_glyph_box(profile_map, symbol)
        if glyph is not None:
            out.append((f"powerSymbols[{index}]", glyph, f"powerSymbols[{index}]"))
    return out


def _check_bodies(
    layout_plan: LayoutPlan,
    placed: list[_PlacedPart],
    profile_map: Mapping[str, SymbolProfile],
) -> list[HardViolation]:
    """Constraint 4: a wire may not cross a part or a flag it is not the end of.

    053 sec.2's wording is "非两端器件", so the exemption is exactly that: a part
    whose own pin tip sits at one end of the piece of wire under test. A part that
    merely has a pin somewhere along the wire is *not* exempt — a wire running
    through a symbol's drawn extent is unreadable whichever pin it touches.

    **571F: the exemption is per sub-edge, not per segment.** Until 571F it was
    `any(pin tip == segment.points[0] or segment.points[-1])` and then the whole
    polyline was skipped, so a rerouted conductor that leaves a part's own pin,
    loops back and crosses that same part's body was never tested against it
    (`outputs/hole571/f/REPRO.md`: a 16.0u chord through C1, `ok=True`). The
    exemption now belongs to the sub-edge that actually ends on the tip — the one
    that arrives through the part's own pin — and every other sub-edge of the
    same polyline is measured as usual. The ruler is the one
    :func:`_first_box_crossing` already uses; ``exempt_ends`` is that same clip
    with one sub-edge skipped, never a second copy of it.

    Since 147 the extents include every flag's glyph box. A flag has no pins, so
    nothing is exempt: a wire that reaches the flag's own anchor only touches that
    box's boundary (the box starts *at* the connection point), and a wire that
    runs on into the glyph or the pennant is drawn across the symbol — which is
    what a rail flag printed on its own rail looks like on the page.
    """
    out: list[HardViolation] = []
    extents = _drawn_extents(layout_plan, placed, profile_map)
    for index, segment in enumerate(layout_plan.segments):
        for name, box, owner in extents:
            if owner == "":
                continue
            part = next((p for p in placed if p.part_id == owner), None)
            tips = () if part is None else tuple(part.pins.values())
            hit = _first_box_crossing(segment.points, box, exempt_ends=tips)
            if hit is None:
                continue
            out.append(HardViolation(
                KIND_WIRE_THROUGH_BODY,
                (f"segments[{index}]", name),
                f"segments[{index}] crosses the drawn extent of {name} "
                f"(box {_box_text(box)}) near ({hit[0]:g}, {hit[1]:g}) — a "
                + ("wire may only reach a part through that part's own pin"
                   if part is not None else
                   "wire may only reach a flag at its connection point"),
            ))
    return out


#: How much of a part's drawn **pin line** a wire may cover before it is a defect
#: (147), in canvas units. The number itself lives in `core.symbolprofile` —
#: `drawcompiler._pin_walls` keeps the same lead as a routing obstacle from the
#: same distance inward, so "what the router avoided" and "what this refuses" are
#: the same length. Read there for why it is not zero.
PIN_LINE_OVERLAP = PIN_LINE_OVERLAP


def _pin_lines(
    placed: list[_PlacedPart], profile_map: Mapping[str, SymbolProfile]
) -> list[tuple[str, tuple[tuple[float, float], tuple[float, float]]]]:
    """Every pin's drawn line in page coordinates: ``(name, segment)``.

    A pin is drawn from its tip **inward**, ``length`` units along the direction
    the profile states, and the drawn lead is what a wire lying on it hides. Both
    ends go through :func:`_in_page`, so the line starts exactly on the tip the
    netlist derivation uses — a line computed with its own transform is how a
    checker and a drawing start disagreeing about where a pin is.
    """
    inward = {
        "left": (1.0, 0.0), "right": (-1.0, 0.0),
        "up": (0.0, -1.0), "down": (0.0, 1.0),
    }
    out = []
    for part in placed:
        profile = profile_map.get(part.symbol_ref)
        if profile is None:
            continue
        for pin in profile.pins:
            if not pin.length or pin.direction not in inward:
                continue
            dx, dy = inward[pin.direction]
            tip = _in_page(pin.tip, part)
            inner = _in_page(
                (pin.tip[0] + dx * pin.length, pin.tip[1] + dy * pin.length), part
            )
            out.append((f"parts[{part.part_id}].{pin.number}", (tip, inner)))
    return out


def _check_wire_on_pin_line(
    layout_plan: LayoutPlan,
    placed: list[_PlacedPart],
    profile_map: Mapping[str, SymbolProfile],
) -> list[HardViolation]:
    """Constraint 4b: a wire may not run **along** a pin's drawn line (147).

    The defect 岳 saw at `T1` (`outputs/147/17_wire_on_lines_146.txt`): the HVDC
    wire entering `T1.1` covers 15 of that pin's 20 drawn units, and `SW` covers 5
    of `T1.3`'s. Constraint 4 cannot see it — a pin's line is a *line*, and a wire
    lying on it enters no box except the part's own, whose pin-tip exemption then
    excuses it. What a reader loses is the pin: the wire and the lead are the same
    line on the page, so the symbol reads as if it had no lead there.

    A wire that arrives at a tip from **outside** the symbol overlaps nothing; one
    that reaches the tip from inside, or doubles back over the lead, overlaps it
    and is reported. ``PIN_LINE_OVERLAP`` is the slack: strictly more than the
    pin's own stroke.
    """
    out: list[HardViolation] = []
    for index, segment in enumerate(layout_plan.segments):
        for name, line in _pin_lines(placed, profile_map):
            for start, end in _edges(list(segment.points)):
                got = _collinear_overlap(start, end, line[0], line[1])
                if got <= PIN_LINE_OVERLAP:
                    continue
                out.append(HardViolation(
                    KIND_WIRE_ON_PIN_LINE,
                    (f"segments[{index}]", name),
                    f"segments[{index}] runs along the drawn pin line of {name} "
                    f"({line[0][0]:g},{line[0][1]:g})->({line[1][0]:g},{line[1][1]:g}) "
                    f"for {got:.0f} units — the wire hides the pin's own lead; the "
                    "wire should reach the tip from outside the symbol",
                ))
                break
    return out


def _collinear_overlap(a, b, c, d) -> float:
    """Positive length the collinear segments ``a-b`` and ``c-d`` share.

    Zero when they are not collinear (a crossing is constraint 4's question, not
    this one) and zero when they merely touch end to end.
    """
    if (abs(_cross(a, b, c)) > TOL or abs(_cross(a, b, d)) > TOL
            or abs(_cross(c, d, a)) > TOL or abs(_cross(c, d, b)) > TOL):
        return 0.0
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    if length <= TOL:
        return 0.0
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length

    def along(point):
        return (point[0] - a[0]) * ux + (point[1] - a[1]) * uy

    low, high = sorted((along(c), along(d)))
    return max(0.0, min(high, length) - max(low, 0.0))


def _first_box_crossing(
    points: Sequence[tuple[float, float]],
    box: Box,
    exempt_ends: Sequence[tuple[float, float]] = (),
) -> tuple[float, float] | None:
    """The midpoint of the first sub-edge with positive-length overlap, or None.

    The one ruler for "a polyline crosses this box", used by constraint 4 (a
    wire crossing a part's drawn body) and by the wire half of constraint 6 (a
    wire entering a keep-out): both ask the same question about the same two
    kinds of geometry, and two copies would be two tolerances.

    Strict interior: the box is inset by :data:`TOL`, so a wire running along
    the outline (or touching only a corner) has no positive-length interior
    overlap and does not count as crossing it. Measured per sub-edge — the
    bounding box of an L-shaped detour covers the box it went around, which is
    exactly the false positive this per-segment clip removes.

    ``exempt_ends`` (571F) names points where a sub-edge may **end** without
    being measured: constraint 4 passes the tested part's own pin tips, so the
    sub-edge that arrives through that part's pin is exempt while the rest of
    the same polyline is still clipped against the box. This is a per-sub-edge
    skip inside the one clip, not a second ruler; an empty sequence (the default,
    and what constraint 6 passes) measures every sub-edge.
    """
    for start, end in _edges(points):
        if any(
            _same_point(tip, start) or _same_point(tip, end) for tip in exempt_ends
        ):
            continue
        inside = _clip_to_box(start, end, box)
        if inside is None:
            continue
        t0, t1 = inside
        return (
            start[0] + (t0 + t1) / 2 * (end[0] - start[0]),
            start[1] + (t0 + t1) / 2 * (end[1] - start[1]),
        )
    return None


# ------------------------------------------------------------------ 5. text


def _check_text(
    layout_plan: LayoutPlan,
    placed: list[_PlacedPart],
    profile_map: Mapping[str, SymbolProfile],
) -> list[HardViolation]:
    """Constraint 5: no text box intersects another, and no foreign text on a body.

    Labels, plain texts **and a power symbol's glyph** are one set of boxes:
    each of them is a name printed on the canvas, so checking the kinds apart
    would miss a label printed over a value — or a rail flag printed over either
    of them (`_text_boxes` carries the flag's own glyph box, the one
    `core.symbolprofile.flag_glyph_box` states).

    A text that belongs to the part whose body it overlaps is **not** a
    violation: a symbol's designator, value and pin names are drawn by the symbol
    inside its own extent, and the contract here is about a *foreign* text
    landing on a component — including a note with no part at all, which is why
    the unowned case is reported.

    A **net label on a pin** is that pin's part's own text for this rule (099b):
    the label names the part's pin, so it belongs to it exactly as its value
    does, and printing it slightly across the symbol's edge is how a compact
    part is drawn — a 16-pin SOP-16 keeps its pin tips 9.5 units from the drawn
    body, less than half a label box, so the outward placement *is* an overlap
    and the alternative (a label centred on its own pin, half of it inside the
    symbol) is worse. `LayoutLabel.part_id` carries the owner; a label with no
    owner (a tap's stub end, a page boundary) keeps the strict rule, and every
    label is still checked against every *other* part's body.

    Since 147 the "foreign body" half tests the same extents constraint 4 does
    (`_drawn_extents`): every part's body **and every flag's glyph**, so a rail
    name printed over a component and a component's value printed over a flag's
    pennant are one check. A flag's glyph has no owner a text can match, so it is
    foreign to every row except the flag's own name — which the host prints in the
    band just past it, and which carries the flag as its owner
    (`_flag_name_row`).
    """
    out: list[HardViolation] = []
    boxes = _text_boxes(layout_plan, profile_map)
    for left in range(len(boxes)):
        for right in range(left + 1, len(boxes)):
            name_a, box_a, part_a, text_a = boxes[left]
            name_b, box_b, part_b, text_b = boxes[right]
            if _one_statement(name_a, text_a, name_b, text_b):
                continue
            if not _overlap(box_a, box_b):
                continue
            # 532: a **symbol's own pin typography** against that same symbol's own
            # rows is a different sentence from a foreign text landing on a part —
            # see `KIND_PIN_TEXT_PRESSED`. It is reported under its own kind so the
            # delivery policy can account for it without loosening `text-overlap`
            # (which is, and stays, the class the placement can answer).
            if (
                part_a
                and part_a == part_b
                and (_is_pin_text(name_a) or _is_pin_text(name_b))
            ):
                out.append(HardViolation(
                    KIND_PIN_TEXT_PRESSED,
                    (name_a, name_b),
                    f"{name_a} {text_a!r} {_box_text(box_a)} and {name_b} "
                    f"{text_b!r} {_box_text(box_b)} intersect — both belong to "
                    f"{part_a}, whose own artwork the host draws: a pin's name and "
                    "number are printed inside its symbol at the symbol's own "
                    "offsets, so no placement of this drawing can separate them",
                ))
                continue
            out.append(HardViolation(
                KIND_TEXT_OVERLAP,
                (name_a, name_b),
                f"{name_a} {text_a!r} {_box_text(box_a)} and {name_b} "
                f"{text_b!r} {_box_text(box_b)} intersect — overlapping text is "
                "unreadable whichever of the two it hides",
            ))
    extents = _drawn_extents(layout_plan, placed, profile_map)
    for name, box, owner, text in boxes:
        for extent_name, extent, extent_owner in extents:
            if extent_owner == owner:
                continue
            if not _overlap(box, extent):
                continue
            out.append(HardViolation(
                KIND_TEXT_OVERLAP,
                (name, extent_name),
                f"{name} {text!r} {_box_text(box)} lands on the drawn extent of "
                f"{extent_name} {_box_text(extent)}",
            ))
    return out


def _is_pin_text(name: str) -> bool:
    """Is this ``_text_boxes`` name one of a part's **pin** rows? (532)"""
    return ".pinName[" in name or ".pinNumber[" in name


def _check_text_on_wire(
    layout_plan: LayoutPlan,
    profile_map: Mapping[str, SymbolProfile],
) -> list[HardViolation]:
    """Constraint 5b: no conductor printed **through** a text row (147).

    The page-level lint has asked this since 111 (`L1-text-on-wire`); the
    compiler's gate never did, so a plan whose name row runs across a conductor
    was refused by nothing until the page had already been landed. 岳's second
    criticism is exactly this class: on the landed page the `SW` wire runs through
    the `HVDC` flag's name (`outputs/147/FINDINGS.md` sec.2).

    The threshold is `core.textmetrics.TEXT_WIRE_PENETRATION`, the same number the
    lint uses, so "the plan passed" and "the page lints clean" cannot disagree
    about the same two objects. A **grazing** conductor is not reported: at 10
    units a row is crossed, at 6.5 (the accepted pages' worst corner graze) it is
    not.

    147b closed the last gap between this rule and the lint's: a conductor that
    only runs **along** a row's outline is not printed through it either. The lint
    has asked that since 111 (`drawlint._segment_crosses_box`: "a segment running
    along the border, or touching a single corner, is a conductor drawn flush
    against a text row — tight, but readable") and this gate did not, so a *chord*
    as long as the row's whole width could be measured off a wire lying exactly on
    the row's edge, with zero penetration. Two shapes make that show up: a wire
    drawn along the bottom edge of a part's designator row, and a wire's own name
    row — the host anchors that text **at** the wire's midpoint, so the row's
    leading corner sits on the conductor by construction, and a foreign wire
    crossing there grazes both edges. The entry test is therefore
    :func:`_clip_to_box`'s strict interior, and the chord is taken only over the
    edges that pass it: the lint's own two steps
    (`_segment_crosses_box` then `_segment_box_chord`), which is what keeps "the
    gate passed it" and "the lint rejects it" from disagreeing about the same two
    objects in either direction.

    A row is exempt from the conductors of **its own net**: the host prints a
    wire's name *along* that wire and a flag's name at the end of its own rail, so
    the wire that carries the name always touches it. The exemption is by net,
    which is what the lint's `_own_net_text_exemption` does too — a name of net N
    names every conductor of N.
    """
    out: list[HardViolation] = []
    for name, box, owner, text in _text_boxes(layout_plan, profile_map):
        for index, segment in enumerate(layout_plan.segments):
            if segment.net and segment.net == text:
                continue  # the row names this wire's own net
            hit = max(
                (_box_chord(start, end, box)
                 for start, end in _edges(list(segment.points))
                 if _clip_to_box(start, end, box) is not None),
                default=0.0,
            )
            # 148: the threshold is the lint's own number, and the *comparison*
            # has to be the lint's own too. A chord three hundred-billionths under
            # the threshold (measured on `test/P1`: `CS_FILT`'s row against
            # `SEC_12V`'s trunk came out 9.999999999999998 here and 10 in
            # `drawlint`, which measures the same two objects off the render) is
            # the same crossing; reporting it as a pass on one side and a defect on
            # the other is the disagreement 147 said the shared constant prevents.
            # The slack is a hair, not a tolerance: it never moves the decision for
            # a chord the lint would genuinely call a graze (6.5 on the accepted
            # pages) or a crossing (21-38 on the refused ones).
            if hit < TEXT_WIRE_PENETRATION - 1e-9:
                continue
            out.append(HardViolation(
                KIND_TEXT_ON_WIRE,
                (name, f"segments[{index}]"),
                f"{name} {text!r} {_box_text(box)} is crossed by segments[{index}] "
                f"(net {segment.net or 'unnamed'}) for {hit:.0f} units — text "
                "printed through a conductor reads as the other net",
            ))
    return out


def _flag_glyph_box(
    profile_map: Mapping[str, SymbolProfile], symbol: Any
) -> Box | None:
    """The box a power symbol's **glyph** occupies, or ``None`` if unmeasurable.

    A flag is the one text on the canvas that is not a ``LayoutText``: it is a
    net name printed in a library glyph, and the glyph's extent is a stated
    profile fact (`core.symbolprofile.flag_glyph_box` — the one box the compiler
    reserves, the page's frames measure and the SVG preview draws). Recomputing
    it here, or estimating it from the net name's length, would be the second
    ruler 052 sec.7 rules out.

    ``None`` when the plan states a flag whose symbol has no profile or whose
    profile states no body: that is a box nobody can measure, and the checker
    would rather leave it out than invent a zero-area one that silently
    intersects nothing (the same choice `_check_page` makes for a part with no
    stated extent).
    """
    profile = profile_map.get(symbol.symbol_ref)
    if profile is None or profile.body is None:
        return None
    return flag_glyph_box(
        profile, rotation=symbol.rotation, anchor=(symbol.x, symbol.y)
    )


def _one_statement(name_a: str, text_a: str, name_b: str, text_b: str) -> bool:
    """Are these two boxes the **same name printed once**? (147)

    The host prints a net's name on the wire that carries it — a row this checker
    now models (`_named_wire_rows`). A plan that also carries a ``LayoutLabel`` for
    that net is not stating the name twice: since 029 the host cannot place a net
    label (``sch.place_netlabel`` is measured unusable), so a label is *downgraded*
    to a stub whose name the host draws along the stub. Reporting the label's own
    box against the row the host draws would be reporting one statement as two —
    measured on 053b scene 4, where it refused the whole multi-tap ladder.

    Only that pair: a plain ``LayoutText`` beside a wire's name *is* two texts on
    the canvas (a note and a name can collide), and two wires' names can too.
    """
    return (
        bool(text_a)
        and text_a == text_b
        and sorted((name_a.split("[")[0], name_b.split("[")[0])) == ["labels", "segments"]
    )


def _flag_name_row(
    layout_plan: LayoutPlan,
    profile_map: Mapping[str, SymbolProfile],
    index: int,
    symbol: Any,
    glyph: Box | None,
) -> Box | None:
    """The row a rail flag's **own name** is printed in, or ``None``.

    `core.textmetrics.flag_name_box` states the measurement; this half only
    decides *which* flags have one. A flag of the ground family prints no name at
    all (the ground symbol is its own name), a rail flag prints its net — measured
    on the flyback page's two rail flags and no others, because those are the only
    two flags this repo's landed renders carry a name for
    (`outputs/147/FINDINGS.md` sec.2).

    The row's owner is the flag itself, so the checker does not report the flag's
    own name against the flag's own glyph box: the host prints the name in the
    band immediately past the glyph, and for a flag whose glyph hangs below its
    connection that band is the ten units directly under the pennant — adjacent,
    not overlapping, and not something a drawing can change.
    """
    if glyph is None or not symbol.net:
        return None
    profile = profile_map.get(symbol.symbol_ref)
    if profile is None or flag_glyph_kind(profile) == FLAG_GLYPH_KIND_GND:
        return None
    up = glyph[3] > symbol.y
    return flag_name_box(
        glyph, (symbol.x, symbol.y), symbol.net, axis_up=up, rotation=symbol.rotation
    )


def _named_wire_rows(layout_plan: LayoutPlan) -> list[tuple[str, Box, str, str]]:
    """The rows the host prints a wire's **net name** in (147).

    A wire that carries a name is named by the *host*, not by the compiler: it
    anchors the text at the midpoint of the wire's longest straight run and grows
    it rightward (or downward). 146 measured that rule
    (`core.textmetrics.wire_name_box`) and used it offline; 147 puts the same box
    into this checker, because a name row is a text on the canvas like any other —
    it can land on a component body, on another row, or across a conductor.

    **Which** wires are named: 530D's rule, and it is the landing's own
    (`core.layoutplan.named_wire_nets`, the one statement both sides read).  岳's
    ruling A (2026-10-21) takes the net's name off the wire: a rail is named by its
    flag and an island-internal net is named by nothing, so those conductors carry
    no name and the host prints no row over them — which is what the 8 rows this
    model used to report were (every one of the flyback page's 8 hard violations).

    What is left is the wire that **is** the drawing's label — on this host a label
    has no primitive of its own (029: `sch.place_netlabel` cannot place one), so the
    name is carried by a wire and that wire is the label (`core.layoutplan.
    label_wire_indices`, the same statement the landing marks its wires by).  A
    *conductor* of a labelled net is not a label and carries nothing.  Those rows
    are still reported: they are texts on the canvas like any other, and a gate that
    stopped modelling them would report a page nobody will see.
    """
    carriers = label_wire_indices(layout_plan)
    native = _native_label_rows(layout_plan)
    hidden = _native_hidden_wires(layout_plan)
    out: list[tuple[str, Box, str, str]] = []
    for index, segment in enumerate(layout_plan.segments):
        if index not in carriers or not segment.net:
            continue
        # 053T: under `native-attr` the name is not printed along the wire at all
        # — the host draws the label's own attribute row at the **label's box**,
        # which the plan already measured. Modelling a midpoint row there would
        # be a ghost: a text nobody prints, measured against real ink.
        box = native.get(index)
        if box is None:
            if index in hidden:
                # 053V: this carrier's label is kept for the netlist and its text
                # is suppressed (`valueVisible: false`), so the page prints **no**
                # row here — modelling a midpoint row would be the same ghost, and
                # hiding the attribute would not remove what the gate measured.
                continue
            box = wire_name_box(list(segment.points), segment.net)
        if box is not None:
            out.append((f"segments[{index}]", box, "", segment.net))
    return out


def _native_label_rows(layout_plan: LayoutPlan) -> dict[int, Box]:
    """``segment index -> the label box the host prints its name at`` (053T).

    A label marked ``text_mode="native"`` names its net with the host's attribute
    API, at the box the layout reserved (``LayoutLabel.bbox``) — horizontal,
    whether the carrier runs that way or not. The segment that carries it is the
    one its anchor lies on, the same reading `label_wire_indices` uses, so the
    row is attached to a conductor the page has.
    """
    marks = [label for label in layout_plan.labels
             if getattr(label, "text_mode", "") == "native" and label.net]
    if not marks:
        return {}
    out: dict[int, Box] = {}
    for index, segment in enumerate(layout_plan.segments):
        if not segment.net or len(segment.points) < 2:
            continue
        for label in marks:
            if label.net != segment.net:
                continue
            anchor = (float(label.x), float(label.y))
            if _on_polyline(anchor, [tuple(point) for point in segment.points]):
                out[index] = tuple(float(value) for value in label.bbox)
                break
    return out


def _native_hidden_wires(layout_plan: LayoutPlan) -> set[int]:
    """``segment indices whose label the plan hides`` (053V).

    A label marked ``text_mode="native-hidden"`` is a duplicate name the plan
    keeps on its own disconnected run: the conductor still states the net (the
    editor's netlist merges same-named runs across the project) and the plan
    hides only that wire's ``Name`` row with a version-2 ``valueVisible: false``
    move. No text is printed there, so the page has no row to measure — the same
    argument 053T makes for a visible attribute row, read the other way.
    """
    marks = [label for label in layout_plan.labels
             if getattr(label, "text_mode", "") == "native-hidden" and label.net]
    if not marks:
        return set()
    out: set[int] = set()
    for index, segment in enumerate(layout_plan.segments):
        if not segment.net or len(segment.points) < 2:
            continue
        for label in marks:
            if label.net != segment.net:
                continue
            anchor = (float(label.x), float(label.y))
            if _on_polyline(anchor, [tuple(point) for point in segment.points]):
                out.add(index)
                break
    return out


def _check_named_wire_rows(layout_plan: LayoutPlan) -> list[HardViolation]:
    """Every wire's **name row must be horizontal** (534 r18, ``name-row-vertical``).

    The host prints a carrier's name *along the run it picks*, and a run can be
    vertical: on the CH343 sheet two local-label carriers printed `D+`/`D-` as
    `rotate(-90)` rows that every box test called fine — the row's box is 10 wide
    by 9.336 tall, i.e. **not** taller than wide, so no ratio test could see it.

    The direction therefore comes from the model that chose the run
    (`core.textmetrics.wire_name_row`), never from the box's aspect. This is the
    whole acceptance the drawing line has to meet ("every name row horizontal"),
    stated where the gate can enforce it: whichever run the host picks on a
    carrier above three runs is *not* established (534 r18,
    `textmetrics.wire_name_middle_run`), so a row this model calls vertical is
    refused rather than explained away, and a horizontal row is untouched.

    The check reads the same carriers `_named_wire_rows` does
    (`core.layoutplan.label_wire_indices`): a wire that is not the drawing's
    label carries no name, so it can print no row.
    """
    out: list[HardViolation] = []
    carriers = label_wire_indices(layout_plan)
    native = _native_label_rows(layout_plan)
    hidden = _native_hidden_wires(layout_plan)
    for index, segment in enumerate(layout_plan.segments):
        if index not in carriers or not segment.net:
            continue
        if index in native:
            # 053T: a `native` name is an attribute row at the label's box, printed
            # horizontally by the host whatever direction the conductor runs. The
            # direction of the run is not a fact about that row, so it is not
            # judged here — the row's own box is what `_named_wire_rows` measures.
            continue
        if index in hidden:
            # 053V: a hidden label prints nothing, so there is no row here whose
            # direction could be wrong (053U: the attribute row is still there,
            # with `valueVisible: false`).
            continue
        row = wire_name_row(list(segment.points), segment.net)
        if row is None or row.horizontal:
            continue
        name = f"segments[{index}]"
        (ax, ay), (bx, by) = row.run
        out.append(HardViolation(
            KIND_NAME_ROW_VERTICAL,
            (name,),
            f"{name} {segment.net!r} {_box_text(row.box)} is printed along the "
            f"vertical run ({ax:g}, {ay:g})-({bx:g}, {by:g}) — the host names a "
            "wire along the run it picks, so this name comes out rotated a "
            "quarter turn and reads bottom-to-top; give the carrier a horizontal "
            "run to be named on",
        ))
    return out


def native_label_carrier_gap(
    layout_plan: LayoutPlan,
    label: Any,
    placed: list[_PlacedPart],
    profile_map: Mapping[str, SymbolProfile],
) -> tuple[float, str] | None:
    """How far a visible label's box stands from the ink that carries its name.

    ``None`` when there is no carrier ink at all (a label whose net has no
    conductor: a different sentence, and one this rule must not swallow — a
    fabricated gap would read as a placement defect).

    The carrier is the ink the label's own **anchor** sits on, asked of the
    geometry rather than of a name: every run of the plan that reaches the
    anchor (own net first, then an unnamed lead — the page's merged plan keeps
    the pin leads that way), and every pin's drawn line whose tip *is* the
    anchor. A same-net run anywhere on the page is the fallback, because a run
    that states the net is the net's carrier even when the row was parked away
    from it. The measurement is :func:`_box_run_gap` against **every** run of
    that ink, so a name row that has drifted onto a neighbour's conductor is
    reported at the distance it actually drifted.
    """
    if getattr(label, "text_mode", "") != TEXT_MODE_NATIVE or not label.net:
        return None
    anchor = (float(label.x), float(label.y))
    box = tuple(float(value) for value in label.bbox)
    gap: float | None = None
    carrier = ""
    named: list[tuple[str, str, tuple[tuple[float, float], ...]]] = []
    for index, segment in enumerate(layout_plan.segments):
        if len(segment.points) < 2:
            continue
        named.append((
            f"segments[{index}]",
            str(segment.net or ""),
            tuple((float(point[0]), float(point[1])) for point in segment.points),
        ))
    # 1. the runs the anchor stands on, the label's own net first.
    for name, net, points in named:
        if net and net != label.net:
            continue
        if not _on_polyline(anchor, points):
            continue
        distance = _box_run_gap(box, points)
        if gap is None or distance < gap:
            gap, carrier = distance, f"{name} ({net or 'unnamed'})"
    # 2. a pin's own drawn lead whose tip is the anchor.
    for name, (tip, inner) in _pin_lines(placed, profile_map):
        if not _same_point(tip, anchor):
            continue
        distance = _box_run_gap(box, [tip, inner])
        if gap is None or distance < gap:
            gap, carrier = distance, name
    # 3. any other run of the same net (the row parked away from its conductor).
    if gap is None:
        for name, net, points in named:
            if net != label.net:
                continue
            distance = _box_run_gap(box, points)
            if gap is None or distance < gap:
                gap, carrier = distance, f"{name} ({net})"
    if gap is None:
        return None
    return gap, carrier


def _check_native_label_carriers(
    layout_plan: LayoutPlan,
    placed: list[_PlacedPart],
    profile_map: Mapping[str, SymbolProfile],
) -> list[HardViolation]:
    """A printed `native` name must live on its own conductor (053Z).

    ``native-attr`` moves a net's name to the label's box centre, so the box is
    where the row is printed — and a box reserved off its carrier prints the name
    on whatever ink is there. P27 parsed clean and was still wrong for exactly
    this reason: `CTS` 40 units and `RI` 55 from their 5-unit leads, and `_assign_
    annotation_nets` then read those rows as a second `RXD`/`DSR` name (see
    :data:`KIND_NATIVE_LABEL_OFF_CARRIER`).

    What is judged is the **stub**, because that is what carries the name out of
    its pin: a label is legal when the box centre is reachable from the anchor by
    one straight, axis-aligned run that no other net's conductor crosses. A
    compiler that reserves boxes on that same axis (`pagecompiler._label_box`,
    and the new re-seat) satisfies it by construction; a box nudged off the axis
    is a row the host prints beside its own lead, and the evidence quotes the
    measured box-to-carrier distance so the drift is a number, not an opinion.
    """
    visible = [
        label for label in layout_plan.labels
        if getattr(label, "text_mode", "") == TEXT_MODE_NATIVE and label.net
    ]
    if not visible:
        return []
    out: list[HardViolation] = []
    for position, label in enumerate(layout_plan.labels):
        measured = native_label_carrier_gap(layout_plan, label, placed, profile_map)
        if measured is None:
            continue
        gap, carrier = measured
        if gap <= NATIVE_LABEL_CARRIER_LIMIT + TOL:
            continue
        box = tuple(float(value) for value in label.bbox)
        anchor = (float(label.x), float(label.y))
        centre = ((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0)
        dx, dy = centre[0] - anchor[0], centre[1] - anchor[1]
        if abs(dx) <= TOL or abs(dy) <= TOL:
            # The box stands on the anchor's own row or column: the page reserved
            # that axis, and the straight stub `drawapply._label_stub` lands on it
            # reaches the box centre. Which direction and which rung the landing
            # then picks is the landing's question (099d/099f re-chooses a stub a
            # foreign conductor blocks) and is not re-judged here.
            continue
        name = f"labels[{position}]"
        out.append(HardViolation(
            KIND_NATIVE_LABEL_OFF_CARRIER,
            (name,),
            f"{name} net {label.net!r} {_box_text(box)} stands {gap:g} units from "
            f"its carrier {carrier}, and its centre ({centre[0]:g}, "
            f"{centre[1]:g}) is on neither the anchor's row nor its column, so no "
            f"straight stub reaches it from ({anchor[0]:g}, {anchor[1]:g}) — under "
            "`textPlacement: native-attr` the host prints the name at this box, so "
            "the row lands off its own conductor and on whatever ink is there; a "
            "name is not moved by moving its text",
        ))
    return out


def _run_on_polyline(
    start: tuple[float, float],
    stop: tuple[float, float],
    points: Sequence[tuple[float, float]],
) -> bool:
    """Does any run of `points` cross or lie on the straight run start-stop?"""
    for edge_start, edge_stop in _edges(points):
        if _proper_crossing(start, stop, edge_start, edge_stop) is not None:
            return True
        if _on_segment(edge_start, start, stop) or _on_segment(edge_stop, start, stop):
            return True
    return False



def _text_boxes(
    layout_plan: LayoutPlan,
    profile_map: Mapping[str, SymbolProfile],
) -> list[tuple[str, Box, str, str]]:
    """``(name, box, partId, text)`` for **every** text on the canvas.

    Five kinds, and the set is closed on all of them: a ``LayoutText`` (a
    reference, a value — owner ``LayoutText.part_id``), a ``LayoutLabel``
    (a net name, owner ``LayoutLabel.part_id`` since 099b: the part whose pin it
    names), — since 143c — a ``LayoutPowerSymbol``, whose glyph is a net name
    printed on the canvas just like a label's box, — and since 147 the two rows the
    *host* prints and the compiler never places: a wire's own net name
    (:func:`_named_wire_rows`) and a rail flag's own name
    (:func:`_flag_name_row`).

    The last two are the rows 146 left out (its own FINDINGS sec.8.4 named the gap
    and left it to the next batch). They matter because they are the rows 岳 found
    on the page: a wire's name printed across a diode's body, and a rail flag's
    name astride the conductor that feeds it. A row the host draws is a row this
    checker has to model, or the gate reports a page nobody will see.

    A part's own text and a flag's own name carry their owner, so they are not
    reported against their own drawn extent; a wire's name and a bare label carry
    ``""``, which is foreign to every object — a net name printed over *any*
    symbol is the defect.
    """
    boxes: list[tuple[str, Box, str, str]] = [
        (f"texts[{index}]", item.bbox, item.part_id, item.text)
        for index, item in enumerate(layout_plan.texts)
    ]
    # 532: every pin name/number row the **host** prints for a placed part — the
    # sixth kind, and the one this list was missing. 531 found four collisions on
    # the landed render between a part's own pin text and its own value row (`U5`'s
    # `ANODE` x `3`, the transformer's `2`/`5` x `EE16_3+3_V02`) and the gate could
    # not see any of them: none of the five kinds above is a pin's own typography.
    # The rows are the host's (`textmetrics.pin_rows` measures them off the same
    # landing the designator/value anchors came from), so their owner is their part
    # — a pin name printed over its own symbol's extent is that symbol's own text.
    for part in layout_plan.parts:
        profile = profile_map.get(part.symbol_ref)
        if profile is None:
            continue
        pose = SymbolPose(
            rotation=int(part.rotation), mirror=bool(part.mirror),
        )
        for kind, text, box in pin_rows(profile, (part.x, part.y), pose):
            boxes.append((
                f"parts[{part.part_id}].{kind}[{text}]", box,
                part.part_id, text,
            ))
    boxes.extend(
        (f"labels[{index}]", item.bbox, item.part_id, item.text)
        for index, item in enumerate(layout_plan.labels)
        # 053V: a hidden name prints nothing, so its reservation is not ink — the
        # box stays in the plan (the label is real: it names its wire) but it may
        # neither be reported over another text nor be dodged as if it were drawn.
        if getattr(item, "text_mode", "") != "native-hidden"
    )
    for index, symbol in enumerate(layout_plan.power_symbols):
        glyph = _flag_glyph_box(profile_map, symbol)
        if glyph is not None:
            # The glyph is the flag's own drawn extent, which constraint 4 tests
            # as a box too. Carrying the flag as its owner keeps the two halves
            # from reporting a flag's glyph against itself (147); it is still
            # foreign to every other object.
            boxes.append((f"powerSymbols[{index}]", glyph,
                          f"powerSymbols[{index}]", symbol.net))
        row = _flag_name_row(layout_plan, profile_map, index, symbol, glyph)
        if row is not None:
            boxes.append((f"powerSymbols[{index}] name", row, f"powerSymbols[{index}]",
                          symbol.net))
    boxes.extend(_named_wire_rows(layout_plan))
    return boxes


# ------------------------------------------------------------ 6. page and keep


def _check_page(
    layout_plan: LayoutPlan,
    placed: list[_PlacedPart],
    page: Box | None,
    keepouts: Sequence[Box],
    profile_map: Mapping[str, SymbolProfile],
) -> list[HardViolation]:
    """Constraint 6: nothing leaves the page, nothing enters a keep-out.

    One kind for both halves because they are one promise ("不越页/禁区",
    052 sec.6): the drawing stays in the area it is allowed to use. Objects are
    part bodies, wires and text boxes — and a power symbol's glyph, which is a
    box the page has to hold exactly as it holds a label's (`_text_boxes`); a
    body is only checked when the profile states one, and a flag likewise only
    when its profile states a glyph extent, since an unstated extent is not a
    measured zero.

    The keep-out half measures the two kinds of object differently, and
    deliberately so. A part's body and a text box **are** rectangles, so their
    own box is the object and the box test is the test. A wire is a *polyline*,
    and a polyline's bounding box is not the line: an L-shaped detour around a
    keep-out still has a box that covers it, so a box test would report a wire
    that never entered the region — the false positive that made "go around a
    keep-out" unsatisfiable. Wires are therefore clipped sub-segment by
    sub-segment with :func:`_first_box_crossing` (the same Liang–Barsky test
    constraint 4 uses, at the same :data:`TOL`), and the boundary semantics are
    that constraint's too: **positive-length overlap with the interior counts as
    entering**. A sub-segment running exactly along a keep-out edge, or touching
    only a corner, has no such overlap and is *not* reported — a keep-out states
    a region, and a wire on its outline is on the border of it, not inside it.

    The page half keeps the bounding box for every object, wires included: a
    page is an axis-aligned rectangle, and such a rectangle contains a set of
    points exactly when it contains their bounding box, so there the box *is*
    the line and the two tests cannot disagree.
    """
    out: list[HardViolation] = []
    # (name, bounding box, polyline) — the polyline is None for the object
    # kinds that really are boxes (bodies, every text box, a flag's glyph).
    objects: list[tuple[str, Box, list[tuple[float, float]] | None]] = []
    for part in placed:
        if part.body is not None:
            objects.append((f"parts[{part.part_id}]", part.body, None))
    for index, segment in enumerate(layout_plan.segments):
        objects.append((
            f"segments[{index}]", _bounds(segment.points), list(segment.points),
        ))
    objects.extend(
        (name, box, None)
        for name, box, _part, _text in _text_boxes(layout_plan, profile_map)
    )

    if page is not None:
        for name, box, _points in objects:
            escaped = _outside(box, page)
            if not escaped:
                continue
            out.append(HardViolation(
                KIND_OUT_OF_PAGE,
                (name,),
                f"{name} {_box_text(box)} leaves the page {_box_text(page)} on "
                f"{escaped}",
            ))
    for name, box, points in objects:
        for index, keep in enumerate(keepouts):
            if points is None:
                if not _overlap(box, keep):
                    continue
                out.append(HardViolation(
                    KIND_OUT_OF_PAGE,
                    (name,),
                    f"{name} {_box_text(box)} is inside keep-out "
                    f"keepouts[{index}] {_box_text(keep)}",
                ))
                continue
            hit = _first_box_crossing(points, keep)
            if hit is None:
                continue
            out.append(HardViolation(
                KIND_OUT_OF_PAGE,
                (name,),
                f"{name} {_box_text(box)} runs through keep-out "
                f"keepouts[{index}] {_box_text(keep)} near "
                f"({hit[0]:g}, {hit[1]:g})",
            ))
    return out


# --------------------------------------------------------------- 7. user locks


def _check_locks(
    presentation_spec: PresentationSpec,
    layout_plan: LayoutPlan,
    circuit_spec: CircuitSpec,
    *,
    scope: ReadabilityScope | None = None,
) -> list[HardViolation]:
    """Constraint 7: a lock the engineer set is honoured or reported, never bent.

    052 sec.6 and 053 sec.5 scenario 12: "报告冲突+可选动作，不静默忽略锁定".
    Coordinates compare exactly (to :data:`TOL`): a lock is a decision, so a
    plan that snapped it to the grid differs from the lock and says so.

    538A/539: scope can omit a **declared** lock part only when that part is both
    outside the drawing and unplaced.  A lock naming no circuit part is always a
    finding.  Page/module frame switches say which coordinate frames this plan
    can judge; they never make an unknown lock part acceptable.
    """
    out: list[HardViolation] = []
    for lock in presentation_spec.user_locks:
        part = layout_plan.part(lock.part_id)
        name = f"presentationSpec.userLocks[{lock.part_id}]"
        if circuit_spec.part(lock.part_id) is None:
            if scope is None:
                evidence = (
                    f"the engineer locked {lock.part_id} at "
                    f"({lock.x:g}, {lock.y:g}, {lock.rotation:g}°) but the plan "
                    "does not place that part at all"
                )
            else:
                evidence = (
                    f"the engineer locked {lock.part_id}, but the circuit "
                    "declares no such part; scope cannot make an unknown lock "
                    "disappear"
                )
            out.append(HardViolation(
                KIND_USER_LOCK_VIOLATED, (name,), evidence,
            ))
            continue
        if scope is not None:
            if lock.is_page and not scope.check_page_locks:
                continue
            if not lock.is_page and not scope.check_module_locks:
                continue
        if part is None:
            if scope is not None and lock.part_id not in scope.parts:
                continue
            out.append(HardViolation(
                KIND_USER_LOCK_VIOLATED,
                (name,),
                f"the engineer locked {lock.part_id} at "
                f"({lock.x:g}, {lock.y:g}, {lock.rotation:g}°) but the plan does "
                "not place that part at all",
            ))
            continue
        moved = [
            f"{axis}: locked {locked:g}, placed {found:g}"
            for axis, locked, found in (
                ("x", lock.x, part.x),
                ("y", lock.y, part.y),
                ("rotation", lock.rotation, part.rotation),
            )
            if abs(locked - found) > TOL
        ]
        if not moved:
            continue
        out.append(HardViolation(
            KIND_USER_LOCK_VIOLATED,
            (name, f"parts[{part.part_id}]"),
            "the plan does not honour the lock (" + "; ".join(moved) + ")",
        ))
    return out


# --------------------------------------------------------------------- 8. NC


def _check_nc(
    circuit_spec: CircuitSpec, net: DerivedNetlist,
    profile_map: Mapping[str, SymbolProfile],
) -> list[HardViolation]:
    """Constraint 8: an explicit NC pin is not connected to anything.

    053 sec.2: "没给连接" ≠ NC, and NC is explicit — so the drawing owes the pin
    nothing at all. Either form of attachment counts as connected: another pin
    on the same derived node, or a conductor (wire, label, power symbol) sitting
    on the tip. A pin whose part is not placed cannot be connected and is not
    reported here. **115-②**: the lookup goes through :func:`_canonical_pin`
    like every other spec-to-drawing comparison here, while the message keeps
    quoting the spec's own token — but the **object name** is the canonical key
    (``pins[R2.2]``), because a violation names the thing both documents share
    and a name-spelled ``pins[D1.K]`` is a key the derived netlist has not got.
    """
    out: list[HardViolation] = []
    for item in circuit_spec.nc:
        pin = item.pin
        key = _canonical_pin(circuit_spec, profile_map, pin)
        if key not in net.pin_points:
            continue
        group = net.group_of(key)
        others = [other for other in group if other != key]
        attached = key in net.wired_pins
        if not others and not attached:
            continue
        if others:
            how = (
                "the plan puts it on the same node as "
                + ", ".join(f"pins[{other}]" for other in others)
            )
        else:
            how = "a wire, label or power symbol sits on its tip"
        out.append(HardViolation(
            KIND_NC_PIN_CONNECTED,
            (f"circuitSpec.nc[{pin}]", f"pins[{key}]"),
            f"{pin} is declared NC but {how} — the drawing connects a pin the "
            "circuit says is deliberately unconnected",
        ))
    return out


# ---------------------------------------------------------- 9. required pins


def _check_required_pins(
    circuit_spec: CircuitSpec, net: DerivedNetlist, placed: list[_PlacedPart],
    profile_map: Mapping[str, SymbolProfile],
    *, scope: frozenset[str] | None = None,
) -> list[HardViolation]:
    """Constraint 9: every pin a spec net names is actually connected to something.

    The complement of constraint 1, kept separate on purpose (053 sec.2): 1 asks
    "is the partition the same", 9 asks "is this declared pin connected at all".
    A wire run to the wrong pin passes 9 and fails 1; a pin with no wire at all
    fails both, which is honest — there is nothing to pick between them.

    "Connected" means another pin on its node, or **any** conductor on its tip
    (a wire that leads nowhere is still a wire, and the wireless end is
    constraint 2's finding). A pin that cannot be present at all — its part is
    not placed, or the symbol profile has no such pin — is reported with that
    reason, because a declared connection the drawing cannot even show is the
    strongest failure of the eleven.

    538A: with an explicit ``scope`` (a local island plan), the one branch that
    reports "the part is not placed" is skipped for parts **outside** the scope —
    they are the other island's business. Everything else is unchanged: an
    in-scope part that is missing is still reported, and a part whose symbol lacks
    the pin is a finding whether or not it is in scope.
    """
    out: list[HardViolation] = []
    by_id = {part.part_id: part for part in placed}
    for spec_net in circuit_spec.nets:
        for pin in spec_net.members:
            name = f"circuitSpec.nets[{spec_net.id}]"
            # **115-②**: look the pad up under the one ruler's spelling
            # (:func:`_canonical_pin`), while every message still quotes the
            # spec's own token — a reader is answering to their document, not to
            # the library's numbering. The object name stays the spec's token
            # here because this finding is also emitted for a member the symbol
            # has not got at all, where there is no canonical number to name.
            part_id, _, token = pin.partition(".")
            placed_part = by_id.get(part_id)
            key = _canonical_pin(circuit_spec, profile_map, pin)
            if key not in net.pin_points:
                if placed_part is None:
                    # 538A: a local (island) plan is graded against the whole
                    # spec, so a member whose part this drawing never claims to
                    # draw is not an omission of *this* drawing. The skip is exactly
                    # "outside the scope and not placed"; an in-scope part that is
                    # missing is still reported, and an outside part that was drawn
                    # has a tip (so it never reaches this branch) and is checked.
                    if scope is not None and part_id not in scope:
                        continue
                    why = f"part {part_id} is not placed in the plan"
                else:
                    why = (
                        f"the profile of its symbol {placed_part.symbol_ref!r} has "
                        f"no pin {token}"
                    )
                out.append(HardViolation(
                    KIND_REQUIRED_PIN_NOT_CONNECTED,
                    (name, f"pins[{pin}]"),
                    f"{pin} is declared on net {spec_net.id!r} but it has no tip in "
                    f"the drawing — {why}",
                ))
                continue
            group = net.group_of(key)
            if len(group) > 1 or key in net.wired_pins:
                continue
            point = net.pin_points[key]
            out.append(HardViolation(
                KIND_REQUIRED_PIN_NOT_CONNECTED,
                (name, f"pins[{pin}]"),
                f"{pin} is declared on net {spec_net.id!r} but nothing is attached "
                f"to its tip ({point[0]:g}, {point[1]:g}) — no wire, label, power "
                "symbol or second pin on its node",
            ))
    return out


# ---------------------------------------------------------------- soft layer


def _soft_metrics(
    layout_plan: LayoutPlan,
    presentation_spec: PresentationSpec,
    placed: list[_PlacedPart],
    page: Box | None,
    grid: float,
    profile_map: Mapping[str, SymbolProfile],
) -> tuple[dict[str, float], dict[str, list[str]]]:
    """The raw optimization values of 052 sec.6, with one reason per deduction.

    No total, no weight (053 sec.7: "软指标无总分"): ranking candidates happens
    in the caller's layers, and a single number here would make "fewer
    millimetres of wire" trade against "the tap is unreadable".

    Keys, in canvas units unless said otherwise: ``crossings`` (count of
    intersecting segment *pairs*, one per pair), ``bends`` (count), ``wire_length``,
    ``unaligned_part_pairs`` (count), ``min_text_gap``, ``occupied_ratio`` (parts
    + text, of the page) and ``whitespace_ratio`` (its complement). A value of
    :data:`UNMEASURED` means the inputs cannot answer, and says so in the reason.
    """
    metrics: dict[str, float] = {}
    reasons: dict[str, list[str]] = {}

    crossings: list[str] = []
    for left, right, point in _crossings(layout_plan):
        crossings.append(
            f"segments[{left}] x segments[{right}] at "
            f"({point[0]:g}, {point[1]:g})"
        )
    metrics["crossings"] = float(len(crossings))
    if crossings:
        reasons["crossings"] = crossings

    bends: list[str] = []
    total_bends = 0
    for index, segment in enumerate(layout_plan.segments):
        count = _bend_count(segment.points)
        total_bends += count
        if count:
            bends.append(
                f"segments[{index}] (net {segment.net!r}): {count} bend(s)"
            )
    metrics["bends"] = float(total_bends)
    if bends:
        reasons["bends"] = bends

    lengths = [
        (index, _polyline_length(segment.points))
        for index, segment in enumerate(layout_plan.segments)
    ]
    metrics["wire_length"] = sum(length for _, length in lengths)
    reasons["wire_length"] = [
        f"{len(lengths)} segment(s); longest segments[{index}] = {length:g} units"
        for index, length in sorted(lengths, key=lambda item: (-item[1], item[0]))[:3]
    ] or ["no segments"]

    unaligned, unmoduled = _unaligned_pairs(layout_plan, presentation_spec, grid)
    metrics["unaligned_part_pairs"] = float(len(unaligned))
    if unaligned:
        reasons["unaligned_part_pairs"] = unaligned
    if unmoduled:
        reasons.setdefault("unaligned_part_pairs", []).append(
            f"{len(unmoduled)} part(s) belong to no module "
            f"({', '.join(unmoduled)}) — no pair involving them was compared"
        )

    boxes = _text_boxes(layout_plan, profile_map)
    gap, gap_reasons = _min_text_gap(boxes)
    metrics["min_text_gap"] = gap
    if gap_reasons:
        reasons["min_text_gap"] = gap_reasons

    occupied, area_reasons = _occupancy(layout_plan, placed, page, profile_map)
    metrics["occupied_ratio"] = occupied
    # `1.0 - occupied` is a ratio of a page, so it can only be a ratio while
    # `occupied` is in [0, 1] — which `_occupancy` guarantees (it clamps, and a
    # box leaving the page is out-of-page's finding rather than a ratio). Without
    # that, `occupied == 2.0` would make the complement **exactly** `-1.0`, i.e.
    # the same number as :data:`UNMEASURED`: a real measurement spelled as the
    # "cannot measure" sentinel, which no downstream reader could tell apart.
    metrics["whitespace_ratio"] = (
        UNMEASURED if occupied == UNMEASURED else 1.0 - occupied
    )
    reasons["whitespace_ratio"] = area_reasons
    return metrics, reasons


def _crossings(
    layout_plan: LayoutPlan,
) -> list[tuple[int, int, tuple[float, float]]]:
    """Every pair of segments crossing with no shared vertex, in order."""
    out: list[tuple[int, int, tuple[float, float]]] = []
    for left in range(len(layout_plan.segments)):
        for right in range(left + 1, len(layout_plan.segments)):
            for start_a, end_a in _edges(layout_plan.segments[left].points):
                for start_b, end_b in _edges(layout_plan.segments[right].points):
                    point = _proper_crossing(start_a, end_a, start_b, end_b)
                    if point is not None:
                        out.append((left, right, point))
                        break
                else:
                    continue
                break
    return out


#: **534 R5** — the style spec's soft numbers, as a floor instead of a reading.
#:
#: Until 534 the soft layer only *recorded*: `evidence/534/quality/REPORT.md`
#: measured a page whose `crossings` was 4 (8.6 % of its segments) and whose
#: `bends` averaged **1.32 per root** — three times the flyback's 0.43 — and the
#: compiler still called it `pass`, because nothing compared those numbers to
#: anything. These constants are the comparison, and every one of them is read off
#: `docs/schematic-style-spec.md` rather than off a lucky board:
#:
#: * **S-09** 「弯路目标 ≤1 弯/根，单根上限 2 弯」 — both halves, because a page can
#:   hold its average with one wire that wanders.
#: * **S-11** 「交叉上限 = 导线段数的 2%」 — the denominator is the **segments the
#:   drawing is made of**, i.e. every polyline edge, not every root: the flyback's
#:   one crossing sits in a 39-root page whose edges number in the dozens, and 2 %
#:   of *roots* would refuse the golden board over arithmetic. A page is never
#:   refused for its **first** crossing (`max(1, …)`) — a single crossing inside a
#:   dense drawing is not the defect S-11 describes, and the golden board has one.
#: * **S-21** 「文字不撞」 — a floor of :data:`SOFT_FLOOR_TEXT_GAP` canvas units,
#:   measured between **different statements**: a part's designator and its own
#:   value are one statement (S-20 puts them above/below the same body), and their
#:   edge-to-edge zero is the metric's own base case, not a collision.
#:
#: `unaligned_part_pairs` is deliberately **not** gated: S-01..S-21 state no number
#: for it, and the golden flyback leaves 135 of its 171 module pairs off any common
#: line — a floor taken from the spec would refuse the board the spec was derived
#: from. It stays a recorded reading (see the batch's report).
SOFT_FLOOR_BENDS_PER_ROOT = 1.0
SOFT_FLOOR_BENDS_MAX = 2.0
SOFT_FLOOR_CROSSING_SHARE = 0.02
SOFT_FLOOR_TEXT_GAP = 2.0


def soft_floor_violations(
    layout_plan: LayoutPlan,
    soft_metrics: Mapping[str, float],
    profile_map: Mapping[str, SymbolProfile],
) -> list[str]:
    """Where a finished plan breaks the spec's soft numbers, or ``[]`` (534 R5).

    One sentence per breach, in the same shape as the hard violations' lines, so
    a refusal can print it verbatim. A metric that could not be measured
    (:data:`UNMEASURED`) is skipped rather than read as zero — "nobody measured
    this" is not "this is perfect".
    """
    out: list[str] = []
    segments = list(getattr(layout_plan, "segments", ()))
    roots = len(segments)
    edges = sum(max(0, len(list(seg.points)) - 1) for seg in segments)

    crossings = soft_metrics.get("crossings", UNMEASURED)
    if crossings >= 0.0 and edges:
        allowed = max(1.0, math.ceil(SOFT_FLOOR_CROSSING_SHARE * edges))
        if crossings > allowed:
            out.append(
                f"S-11: {crossings:g} crossing(s) in {edges} wire segment(s) "
                f"({crossings / edges:.2%}) — the style spec allows "
                f"{SOFT_FLOOR_CROSSING_SHARE:.0%} ({allowed:g} here)"
            )

    if roots:
        per_root = [_bend_count(list(seg.points)) for seg in segments]
        total = sum(per_root)
        mean = total / roots
        worst = max(per_root) if per_root else 0
        if mean > SOFT_FLOOR_BENDS_PER_ROOT:
            out.append(
                f"S-09: {total} bend(s) over {roots} wire(s) = {mean:.2f} per root, "
                f"target is <= {SOFT_FLOOR_BENDS_PER_ROOT:g} per root"
            )
        if worst > SOFT_FLOOR_BENDS_MAX:
            out.append(
                f"S-09: one wire has {worst} bends, the spec's hard ceiling is "
                f"{SOFT_FLOOR_BENDS_MAX:g}"
            )

    gap = _interpart_text_gap(layout_plan, profile_map)
    if gap is not None and gap < SOFT_FLOOR_TEXT_GAP:
        out.append(
            f"S-21: two text statements are {gap:g} units apart, the style spec "
            f"keeps them at >= {SOFT_FLOOR_TEXT_GAP:g}"
        )
    return out


def _interpart_text_gap(
    layout_plan: LayoutPlan,
    profile_map: Mapping[str, SymbolProfile],
) -> float | None:
    """The smallest gap between two **different** statements' rows (534 R5).

    :func:`_min_text_gap` is the reported metric and keeps the part's own rows in
    its base case (they are why it reads 0 on a healthy page). The floor asks the
    other question — do two *statements* collide — so the same box set is walked
    with one more exclusion: both boxes owned by the same non-empty part id.
    """
    boxes = _text_boxes(layout_plan, profile_map)
    if len(boxes) < 2:
        return None
    best: float | None = None
    for left in range(len(boxes)):
        for right in range(left + 1, len(boxes)):
            name_a, box_a, part_a, text_a = boxes[left]
            name_b, box_b, part_b, text_b = boxes[right]
            if part_a and part_a == part_b:
                continue
            # The same net named twice at one place is **one** statement: a
            # `LayoutLabel` stands on the pin it names and the host prints that
            # wire's own name in the band beside it, so the flyback's `VFB_NF`
            # label touches its `VFB_NF` wire row at 0 units on a page the style
            # spec calls healthy (measured, 534 R5). Identity of the *text* is
            # what says so; two different statements never carry the same words.
            if text_a and text_a == text_b:
                continue
            # A row the **editor** draws is outside the compiler's reach — the same
            # clause `drawcompiler.island_gate_violations` applies to its tolerated
            # kinds. The flyback's `R9` designator touches the `LED_A` row the host
            # prints beside that wire on a page the spec calls healthy, and no
            # lever on this path can separate them, so a floor that counted them
            # would be refusing the golden board over its library.
            if is_host_printed_row(name_a) or is_host_printed_row(name_b):
                continue
            if name_a in {item[0] for item in boxes if _own_flag_name(item[0], boxes)}:
                if name_b == f"{name_a} name":
                    continue
            gap = _box_gap(box_a, box_b)
            if best is None or gap < best:
                best = gap
    return best


def _bend_count(points: list[tuple[float, float]]) -> int:
    """Interior vertices where the wire changes direction."""
    count = 0
    for before, corner, after in zip(points, points[1:], points[2:]):
        incoming = (corner[0] - before[0], corner[1] - before[1])
        outgoing = (after[0] - corner[0], after[1] - corner[1])
        cross = incoming[0] * outgoing[1] - incoming[1] * outgoing[0]
        dot = incoming[0] * outgoing[0] + incoming[1] * outgoing[1]
        if abs(cross) > TOL or dot <= 0:
            count += 1
    return count


def _unaligned_pairs(
    layout_plan: LayoutPlan, presentation_spec: PresentationSpec, grid: float
) -> tuple[list[str], list[str]]:
    """Modules' parts not sharing a column or a row (one grid unit of slack).

    052 sec.6 counts alignment among the optimization targets, and a module of
    parts on no common line is what makes a group read as scattered — so the
    pairs are counted per module (053 sec.2: "同模块内 x 或 y 差 ≤1 网格单位视为
    对齐"). Parts in no module are named as not compared, rather than silently
    dropped.
    """
    pairs: list[str] = []
    placed = {part.part_id: part for part in layout_plan.parts}
    in_module: set[str] = set()
    for module in presentation_spec.modules:
        members = [part_id for part_id in module.parts if part_id in placed]
        in_module.update(members)
        for left in range(len(members)):
            for right in range(left + 1, len(members)):
                a = placed[members[left]]
                b = placed[members[right]]
                if abs(a.x - b.x) <= grid or abs(a.y - b.y) <= grid:
                    continue
                pairs.append(
                    f"modules[{module.id}]: parts[{a.part_id}] and parts[{b.part_id}] "
                    f"share neither x nor y (dx={a.x - b.x:g}, dy={a.y - b.y:g}, "
                    f"grid={grid:g})"
                )
    unmoduled = sorted(part.part_id for part in layout_plan.parts
                       if part.part_id not in in_module)
    return pairs, unmoduled


def _own_flag_name(name: str, boxes: list[tuple[str, Box, str, str]]) -> bool:
    """Is ``name`` a flag's **glyph** box whose own name row is also in ``boxes``?

    147b's one exclusion from :func:`_min_text_gap`. The names are the ones
    :func:`_text_boxes` gives them — ``powerSymbols[i]`` for a flag's drawn extent
    and ``powerSymbols[i] name`` for the row the host prints beside it — so the
    predicate is the naming itself: a symbol and its own annotation are one
    statement, and their edge-to-edge contact is not a spacing measurement.
    """
    return any(
        other == f"{name} name" for other, _box, _part, _text in boxes
    )


def _min_text_gap(
    boxes: list[tuple[str, Box, str, str]],
) -> tuple[float, list[str]]:
    """The smallest gap between two text boxes, and why it is what it is.

    Two facts, two sentences. ``gap == 0`` is ambiguous by itself: :func:`_box_gap`
    answers 0.0 both for two boxes that are **touching** (edge to edge, no shared
    area) and for two that **overlap**, and the two are not the same claim — only
    the second is a `text-overlap` violation. So the touching/overlapping split
    is made with the *other* ruler (:func:`_overlap`, which needs more than
    :data:`TOL` on both axes), not with ``gap == 0``. Reporting "N pair(s)
    overlap — see this run's text-overlap violations" for a pair that merely
    touches points the reader at a violation that does not exist (121c's own
    delivery had exactly that: `min_text_gap = 0` with zero `text-overlap`).

    147b: one **pair** is not two statements and never counts — a flag and its own
    name. The host prints a rail flag's name in the band immediately beyond the
    glyph (`core.textmetrics.flag_name_box`, measured), so the two boxes touch edge
    to edge **by construction**: 147 put that row into this set, and the metric came
    out 0.0 on every page carrying a flag — a number about the host's typography,
    not about the drawing. Only that pair is dropped, not the boxes: a flag's glyph
    still has to keep its distance from every *other* statement on the page, and
    dropping the box would stop measuring those. The pair is named rather than
    derived from the owner, because a part's designator and its value share an owner
    and their gap is exactly this metric's base case.
    """
    annotations = {
        item[0] for item in boxes if _own_flag_name(item[0], boxes)
    }
    if len(boxes) < 2:
        return UNMEASURED, [
            f"{len(boxes)} text box(es) on the page — one gap needs two boxes; "
            f"{UNMEASURED:g} is the 'cannot measure' value, not a distance"
        ]
    best: tuple[float, str, str] | None = None
    touching = 0
    overlapping = 0
    for left in range(len(boxes)):
        for right in range(left + 1, len(boxes)):
            name_a, box_a, _pa, _ta = boxes[left]
            name_b, box_b, _pb, _tb = boxes[right]
            if name_a in annotations and name_b == f"{name_a} name":
                continue
            gap = _box_gap(box_a, box_b)
            if _overlap(box_a, box_b):
                overlapping += 1
            elif gap == 0.0:
                touching += 1
            if best is None or gap < best[0]:
                best = (gap, name_a, name_b)
    if best is None:
        # 570-A2-H1: nothing was left to measure because every pair was the one
        # 147b excludes — a flag's glyph and its own name row are one statement,
        # and a page carrying only that statement has no gap between two. Same
        # constant as the `len(boxes) < 2` exit above; the boxes are not dropped,
        # so a flag is still measured against every other row on the page.
        return UNMEASURED, [
            f"{len(boxes)} text box(es) on the page are one statement (a flag "
            f"and its own name) — no pair is left to measure; "
            f"{UNMEASURED:g} is the 'cannot measure' value, not a distance"
        ]
    reasons = [
        f"closest pair {best[1]} and {best[2]}: {best[0]:g} units apart "
        "(canvas units, edge to edge)"
    ]
    if touching:
        reasons.append(
            f"{touching} text box pair(s) touch edge to edge (gap 0, no shared "
            "area) — touching is not overlapping and is not a text-overlap "
            "violation"
        )
    if overlapping:
        reasons.append(
            f"{overlapping} text box pair(s) genuinely intersect — see this "
            "run's text-overlap violations"
        )
    return best[0], reasons


def _occupancy(
    layout_plan: LayoutPlan,
    placed: list[_PlacedPart],
    page: Box | None,
    profile_map: Mapping[str, SymbolProfile],
) -> tuple[float, list[str]]:
    """Parts + text + flag glyphs, as a fraction of the page; the union, not a sum.

    The ratio is a **ratio**: it is clamped to ``1.0`` when the boxes cover more
    area than the whole page (a box that leaves the sheet makes the union exceed
    the page). That is not a mathematical nicety — its complement
    ``whitespace_ratio = 1 - occupied`` would otherwise leave [0, 1] and, at
    ``occupied == 2.0``, land **exactly** on :data:`UNMEASURED`, so a real
    measurement would be spelled the same as "cannot measure". The overflow these
    boxes have is already a hard finding (constraint 6, out-of-page); a soft
    ratio does not get to be the second, ambiguous report of it.
    """
    if page is None:
        return UNMEASURED, [
            "no page_box was given, so the page area is unknown and neither "
            f"occupancy nor whitespace can be measured ({UNMEASURED:g} is the "
            "'cannot measure' value)"
        ]
    page_area = (page[2] - page[0]) * (page[3] - page[1])
    if page_area <= 0:
        return UNMEASURED, [
            f"page_box {_box_text(page)} encloses no area, so no ratio exists"
        ]
    boxes = [part.body for part in placed if part.body is not None]
    boxes.extend(
        box for _name, box, _part, _text in _text_boxes(layout_plan, profile_map)
    )
    occupied_area = _union_area(boxes)
    ratio = occupied_area / page_area
    area_line = (
        f"page {page[2] - page[0]:g} x {page[3] - page[1]:g} = {page_area:g} units^2; "
        f"{len(boxes)} box(es) cover {occupied_area:g} units^2 = {ratio * 100:.2f}%"
    )
    if ratio > 1.0:
        return 1.0, [
            area_line + " (more than the whole page — the ratio is clamped to "
            "1.0; geometry leaving the sheet is out-of-page's finding)",
            "whitespace = 1 - 1 = 0.0000",
        ]
    return ratio, [
        area_line,
        f"whitespace = 1 - {ratio:.4f} = {1.0 - ratio:.4f}",
    ]


def _union_area(boxes: Sequence[Box]) -> float:
    """Area covered by the union of `boxes`, by coordinate compression.

    A sum of areas would double-count two overlapping bodies and make a crowded
    drawing look emptier than it is; the union is the honest answer and the
    rectangle count here is small (tens).
    """
    if not boxes:
        return 0.0
    xs = sorted({box[0] for box in boxes} | {box[2] for box in boxes})
    ys = sorted({box[1] for box in boxes} | {box[3] for box in boxes})
    area = 0.0
    for left in range(len(xs) - 1):
        for bottom in range(len(ys) - 1):
            mid_x = (xs[left] + xs[left + 1]) / 2
            mid_y = (ys[bottom] + ys[bottom + 1]) / 2
            if any(
                box[0] <= mid_x <= box[2] and box[1] <= mid_y <= box[3]
                for box in boxes
            ):
                area += (xs[left + 1] - xs[left]) * (ys[bottom + 1] - ys[bottom])
    return area


# ------------------------------------------------------------------- geometry


def _key(point: tuple[float, float]) -> tuple[float, float]:
    """The identity of a point: rounded to :data:`PRECISION` (see the docstring)."""
    return (round(point[0], PRECISION), round(point[1], PRECISION))


def _same_point(a: tuple[float, float], b: tuple[float, float]) -> bool:
    """Points equal to :data:`TOL` — exact in a grid world, noise-tolerant in float."""
    return abs(a[0] - b[0]) <= TOL and abs(a[1] - b[1]) <= TOL


def _edges(
    points: Sequence[tuple[float, float]],
) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """The polyline's straight sub-edges."""
    return list(zip(points, points[1:]))


def _on_segment(
    point: tuple[float, float],
    start: tuple[float, float],
    end: tuple[float, float],
) -> bool:
    """Is `point` on the segment ``start``–``end``, within :data:`TOL`?

    Perpendicular distance and the projection parameter, both scaled by the
    segment's own length so the tolerance means a distance in canvas units and
    not an angle.
    """
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    if length <= TOL:
        return _same_point(point, start)
    px, py = point[0] - start[0], point[1] - start[1]
    if abs(px * dy - py * dx) > TOL * length:
        return False
    dot = px * dx + py * dy
    return -TOL * length <= dot <= length * length + TOL * length


def _on_polyline(
    point: tuple[float, float], points: Sequence[tuple[float, float]]
) -> bool:
    return any(_on_segment(point, start, end) for start, end in _edges(points))


def _proper_crossing(
    a: tuple[float, float],
    b: tuple[float, float],
    c: tuple[float, float],
    d: tuple[float, float],
) -> tuple[float, float] | None:
    """The point where two segments cross *through* each other, or ``None``.

    Strictly interior to both: a shared endpoint, a tee, and a collinear
    overlap are all excluded, because none of them is a crossing (and all of
    them are something else, checked elsewhere).
    """
    ab_len = math.hypot(b[0] - a[0], b[1] - a[1])
    cd_len = math.hypot(d[0] - c[0], d[1] - c[1])
    if ab_len <= TOL or cd_len <= TOL:
        return None
    abc = _cross(a, b, c)
    abd = _cross(a, b, d)
    cda = _cross(c, d, a)
    cdb = _cross(c, d, b)
    eps_ab = TOL * ab_len
    eps_cd = TOL * cd_len
    if not (
        ((abc > eps_ab and abd < -eps_ab) or (abc < -eps_ab and abd > eps_ab))
        and ((cda > eps_cd and cdb < -eps_cd) or (cda < -eps_cd and cdb > eps_cd))
    ):
        return None
    denominator = (b[0] - a[0]) * (d[1] - c[1]) - (b[1] - a[1]) * (d[0] - c[0])
    if abs(denominator) <= TOL:
        return None
    t = (
        (c[0] - a[0]) * (d[1] - c[1]) - (c[1] - a[1]) * (d[0] - c[0])
    ) / denominator
    return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))


def _cross(
    origin: tuple[float, float], a: tuple[float, float], b: tuple[float, float]
) -> float:
    return (a[0] - origin[0]) * (b[1] - origin[1]) - (
        a[1] - origin[1]
    ) * (b[0] - origin[0])


def _clip_to_box(
    start: tuple[float, float], end: tuple[float, float], box: Box, inset: float = TOL
) -> tuple[float, float] | None:
    """The parameter range of the segment strictly inside `box`, or ``None``.

    Liang–Barsky against the box inset by `inset` (:data:`TOL` by default): a wire
    lying exactly on the outline, or touching only a corner, has no positive-length
    interior and is not "crossing" the box. `inset=0.0` is the same clip against
    the box itself, which is what a *chord* is measured with
    (:func:`_box_chord`).
    """
    left, bottom, right, top = (
        box[0] + inset, box[1] + inset, box[2] - inset, box[3] - inset,
    )
    if right <= left or top <= bottom:
        return None
    dx, dy = end[0] - start[0], end[1] - start[1]
    low, high = 0.0, 1.0
    for p, q in (
        (-dx, start[0] - left),
        (dx, right - start[0]),
        (-dy, start[1] - bottom),
        (dy, top - start[1]),
    ):
        if p == 0:
            if q < 0:
                return None  # parallel to this slab and outside it
            continue
        ratio = q / p
        if p < 0:
            if ratio > high:
                return None
            low = max(low, ratio)
        else:
            if ratio < low:
                return None
            high = min(high, ratio)
    if high - low <= TOL:
        return None
    return (low, high)


def _box_chord(
    start: tuple[float, float], end: tuple[float, float], box: Box
) -> float:
    """How far the segment runs **inside** `box`, in canvas units (0 when it does not).

    The same measurement `drawlint`'s L1 makes of the landed page
    (``_segment_box_chord``). The two must agree: the compiler refuses at
    :data:`~boardwise.core.textmetrics.TEXT_WIRE_PENETRATION` and the lint reports
    at the same number, so a plan the gate passed cannot come back as a page the
    lint rejects for the same two objects.

    150 left this alone: the false report 岳 caught on `test/P22` was the *box*
    being 1.39893x too wide (`render_width`), not the chord — with the ruler
    corrected the conductor is 20 units outside the row and the lint is quiet
    (`outputs/150/t2_verdict.md`).
    """
    span = _clip_to_box(start, end, box, inset=0.0)
    if span is None:
        return 0.0
    low, high = span
    return math.hypot(end[0] - start[0], end[1] - start[1]) * (high - low)


def _overlap(a: Box, b: Box) -> bool:
    """Do the two boxes share area (strictly, by more than :data:`TOL`)?"""
    return (
        min(a[2], b[2]) - max(a[0], b[0]) > TOL
        and min(a[3], b[3]) - max(a[1], b[1]) > TOL
    )


def _box_gap(a: Box, b: Box) -> float:
    """Edge-to-edge distance between two boxes, 0 when they overlap."""
    dx = max(a[0] - b[2], b[0] - a[2], 0.0)
    dy = max(a[1] - b[3], b[1] - a[3], 0.0)
    return math.hypot(dx, dy)


def _point_box_gap(point: tuple[float, float], box: Box) -> float:
    """Distance from a point to a box's edge, 0 when the point is inside it."""
    dx = max(box[0] - point[0], point[0] - box[2], 0.0)
    dy = max(box[1] - point[1], point[1] - box[3], 0.0)
    return math.hypot(dx, dy)


def _point_run_gap(
    point: tuple[float, float],
    start: tuple[float, float],
    stop: tuple[float, float],
) -> float:
    """Distance from a point to the *finite* run ``start``-``stop``."""
    dx, dy = stop[0] - start[0], stop[1] - start[1]
    length = dx * dx + dy * dy
    if length <= TOL:
        return math.hypot(point[0] - start[0], point[1] - start[1])
    t = ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length
    t = max(0.0, min(1.0, t))
    return math.hypot(point[0] - (start[0] + t * dx), point[1] - (start[1] + t * dy))


def _box_run_gap(box: Box, points: Sequence[tuple[float, float]]) -> float:
    """Distance from a box to a polyline: 0 when any run enters the box.

    The closest pair between an axis-aligned box and a segment is always
    attained at one of two places: a segment endpoint projected onto the box,
    or a box corner projected onto the segment (a segment parallel to an edge
    can be slid until an endpoint takes over). So those two families of
    distances are the whole answer, and no clipping is needed.
    """
    corners = (
        (box[0], box[1]), (box[0], box[3]), (box[2], box[1]), (box[2], box[3]),
    )
    runs = list(_edges(points))
    best = math.inf
    for start, stop in runs:
        if _on_segment(corners[0], start, stop) or _run_crosses_box(box, start, stop):
            return 0.0
        for corner in corners:
            best = min(best, _point_run_gap(corner, start, stop))
        for point in (start, stop):
            best = min(best, _point_box_gap(point, box))
    return 0.0 if math.isinf(best) else best


def _run_crosses_box(
    box: Box,
    start: tuple[float, float],
    stop: tuple[float, float],
) -> bool:
    """Does the segment ``start``-``stop`` touch the box at all?"""
    if _inside(start, box) or _inside(stop, box):
        return True
    for edge in (
        ((box[0], box[1]), (box[2], box[1])),
        ((box[2], box[1]), (box[2], box[3])),
        ((box[2], box[3]), (box[0], box[3])),
        ((box[0], box[3]), (box[0], box[1])),
    ):
        if _proper_crossing(start, stop, edge[0], edge[1]) is not None:
            return True
        if _on_segment(edge[0], start, stop):
            return True
    return False


def _outside(box: Box, page: Box) -> str:
    """Which bounds of `page` the box leaves, in one phrase ("" when none)."""
    parts = []
    if box[0] < page[0] - TOL:
        parts.append(f"the left edge by {page[0] - box[0]:g} units")
    if box[1] < page[1] - TOL:
        parts.append(f"the bottom edge by {page[1] - box[1]:g} units")
    if box[2] > page[2] + TOL:
        parts.append(f"the right edge by {box[2] - page[2]:g} units")
    if box[3] > page[3] + TOL:
        parts.append(f"the top edge by {box[3] - page[3]:g} units")
    return " and ".join(parts)


def _bounds(points: Sequence[tuple[float, float]]) -> Box:
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return (min(xs), min(ys), max(xs), max(ys))


def _polyline_length(points: Sequence[tuple[float, float]]) -> float:
    return sum(
        math.hypot(end[0] - start[0], end[1] - start[1])
        for start, end in _edges(points)
    )


def _box_text(box: Box) -> str:
    return f"[{box[0]:g}, {box[1]:g}, {box[2]:g}, {box[3]:g}]"


class _UnionFind:
    """Minimal union-find over element names, with path compression.

    Local to this module rather than imported from
    `core.circuitspec._UnionFind`: a private name crossing a layer is what
    `tests/test_layer_rules.py` exists to forbid, and its canonical component
    order is a property of *specs*, not of a derivation.
    """

    def __init__(self) -> None:
        self._parent: dict[str, str] = {}

    def find(self, node: str) -> str:
        self._parent.setdefault(node, node)
        root = node
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[node] != root:
            self._parent[node], node = root, self._parent[node]
        return root

    def union(self, left: str, right: str) -> None:
        root_left, root_right = self.find(left), self.find(right)
        if root_left != root_right:
            self._parent[root_right] = root_left


# ============================================== the page-level domain (056 sec.3)
#
# The eleven constraints above judge one drawing. These eight judge a page made of
# several — where the frames sit, what happens to a wire when it leaves a module,
# and whether two modules say the same thing about a shared net. The two domains
# are separate functions on purpose: `check` is the 053 contract and keeps its
# inputs, its order and its meaning, and nothing here changes what it returns.


def module_frames(page_layout: PageLayoutPlan) -> dict[str, Box]:
    """``module id -> stated frame``, refusing a document with no module.

    A small reader rather than a policy: the frames are the *document's* facts,
    and :func:`check_page` verifies them against the geometry instead of
    recomputing them (see the module docstring).
    """
    return {module.id: module.frame for module in page_layout.modules}


def check_page(
    page_layout: PageLayoutPlan,
    circuit_spec: CircuitSpec,
    presentation_spec: PresentationSpec,
    profiles: Mapping[str, SymbolProfile] | Iterable[SymbolProfile],
    *,
    keepouts: Sequence[Box] = (),
    module_gap: float = PAGE_MODULE_GAP,
) -> CheckResult:
    """Run the eight page constraints and measure the page's soft metrics.

    ``page_layout`` is a :class:`~boardwise.core.pagelayoutplan.PageLayoutPlan`:
    the merged drawing plus the module placement facts. The *drawing* half of the
    contract is the eleven constraints, checked by :func:`check` on the merged plan
    — this function never re-judges it, and a caller that wants both runs both.
    The page box the frames are tested against is the document's own
    ``page_box`` (a page without one has nothing to be outside of).

    The module membership used here comes from the **presentation spec**, not from
    the document's own ``modules[*].parts``: the split is an input, and a document
    whose split disagrees with the spec it claims to come from is a
    :class:`ReadabilityError` rather than a page finding, because there is no
    reading of the page that makes both true.

    A part two modules claim is judged by the **declaration**, not by the count
    (688): when ``presentationSpec.sharedParts`` names it, the drawing is the
    document's stated intent and there is no finding; when it does not, the page
    reports ``module-part-unassigned`` exactly as before. The criterion is
    :func:`boardwise.engines.drawcompiler.declared_shared_part` — the same one
    both compiler entries ask — so the page gate has no second copy of the rule.

    ``keepouts`` are the page-level reserved regions (a title block, a reserved
    area). ``module_gap`` is the clear space two frames must keep — the caller
    passes the values it compiled with; the defaults are this module's own
    statement of the same rules. There is deliberately **no member-count
    parameter**: 069 sec.7 retired the count at this scale ("a rail is a bus at
    any fan-out"), and since 700AN a page draws **no** crossing net as a wire —
    a cross-island boundary is a label or a flag at each end, refused by
    ``cross-island-main-path`` when declared and by ``cross-module-wire`` when
    drawn — so a parameter for it is not stated at all (097 removed the one that
    was accepted and validated but never read). The lattice grid is
    deliberately *not* a parameter either: the page domain measures frames and
    wires, not lattice alignment.
    """
    for value, expected in (
        (page_layout, PageLayoutPlan),
        (circuit_spec, CircuitSpec),
        (presentation_spec, PresentationSpec),
    ):
        if not isinstance(value, expected):
            raise ReadabilityError(
                f"{expected.__name__} expected, got {type(value).__name__}"
            )
    if isinstance(module_gap, bool) or not isinstance(module_gap, (int, float)) or module_gap <= 0:
        raise ReadabilityError(
            f"module_gap must be a positive number of canvas units, got {module_gap!r}"
        )
    reserved: list[Box] = []
    for index, item in enumerate(keepouts):
        box = check_box(item, f"keepouts[{index}]", ReadabilityError)
        if box is None:
            raise ReadabilityError(
                f"keepouts[{index}] is not a box — an absent keep-out is one the "
                "caller should not have listed"
            )
        reserved.append(box)

    frames = _checked_frames(page_layout, presentation_spec)
    plan = page_layout.plan
    profile_map = _profile_map(profiles)
    placed = _placed_parts(plan, profile_map)
    derived = _derive(plan, placed)
    membership = _part_membership(plan, presentation_spec)
    nets_by_module = _nets_by_module(circuit_spec, presentation_spec)
    cross = _cross_module_wires(plan, frames, derived, circuit_spec)

    violations: list[HardViolation] = []
    violations.extend(_check_frames_on_the_page(frames, page_layout.page_box))
    violations.extend(_check_frame_separation(
        frames, module_gap, _attached_pairs(presentation_spec),
    ))
    violations.extend(_check_geometry_framed(
        plan, placed, frames, membership,
        nets_by_module,
        _attached_pairs(presentation_spec),
    ))
    violations.extend(_check_part_membership(plan, membership, presentation_spec))
    violations.extend(_check_wires_clear_of_frames(plan, frames))
    violations.extend(_check_shared_expressions(
        plan, circuit_spec, presentation_spec, frames, cross,
    ))
    violations.extend(_check_main_paths(presentation_spec, frames))
    violations.extend(_check_cross_module_wires(cross))
    violations.extend(_check_page_keepouts(frames, reserved))
    # One enumeration of what the page draws, shared by the keep-out rule and the
    # spatial audit (700AK) instead of two: the audited objects must be exactly the
    # objects the page gate tests, or the audit describes a page nobody checks.
    drawn = _page_drawn_objects(
        plan, placed, profile_map, frames, membership, nets_by_module,
    )
    violations.extend(_check_page_keepouts_on_objects(
        plan, placed, profile_map, frames, membership, nets_by_module, reserved,
        drawn=drawn,
    ))

    metrics, reasons = _page_metrics(
        plan, presentation_spec, frames, cross,
        page_box=page_layout.page_box, drawn=drawn,
    )
    return CheckResult(
        hard_violations=violations, soft_metrics=metrics, soft_reasons=reasons,
    )


# ------------------------------------------------------------- page: readers


def _checked_frames(
    page_layout: PageLayoutPlan, presentation_spec: PresentationSpec
) -> dict[str, Box]:
    """The frames, after checking the document and the spec agree on the split.

    Two documents describe the split — the presentation (what the author asked
    for) and the page (what the compiler placed). They are allowed to *further
    detail* it (a grammar per module) but not to disagree about which parts form
    a module: a page whose frames group different parts from the spec it names is
    a page about a different circuit, and no finding would say so.
    """
    wanted = {module.id: sorted(module.parts) for module in presentation_spec.modules}
    found = {module.id: sorted(module.parts) for module in page_layout.modules}
    if wanted != found:
        only_here = sorted(set(found) - set(wanted))
        only_there = sorted(set(wanted) - set(found))
        detail = []
        if only_here:
            detail.append(f"the page places {', '.join(only_here)}, the spec does not")
        if only_there:
            detail.append(f"the spec declares {', '.join(only_there)}, the page does not")
        for module_id in sorted(set(wanted) & set(found)):
            if wanted[module_id] != found[module_id]:
                detail.append(
                    f"module {module_id!r} holds {', '.join(found[module_id])} on "
                    f"the page and {', '.join(wanted[module_id])} in the spec"
                )
        raise ReadabilityError(
            "the page document's module split is not the presentation spec's ("
            + "; ".join(detail)
            + ") — the checker reads the membership from the spec, so a page that "
            "groups other parts is not the page this spec describes"
        )
    return module_frames(page_layout)


def _part_membership(
    layout_plan: LayoutPlan, presentation_spec: PresentationSpec
) -> dict[str, tuple[str, ...]]:
    """``placed part -> the modules that claim it``, sorted."""
    out: dict[str, tuple[str, ...]] = {}
    for part in layout_plan.parts:
        out[part.part_id] = tuple(
            sorted(module.id for module in presentation_spec.modules
                   if part.part_id in module.parts)
        )
    return out


def _part_extent(part: _PlacedPart) -> Box:
    """A placed part's own box: its body unioned with its pin tips.

    The tips are part of the part's extent — a symbol's pin usually reaches past
    its body — and text avoidance in the compiler treats them as occupied, so
    the frame has to hold them too.
    """
    xs: list[float] = []
    ys: list[float] = []
    if part.body is not None:
        xs.extend((part.body[0], part.body[2]))
        ys.extend((part.body[1], part.body[3]))
    for point in part.pins.values():
        xs.append(point[0])
        ys.append(point[1])
    if not xs:
        return (0.0, 0.0, 0.0, 0.0)
    return (min(xs), min(ys), max(xs), max(ys))


def _inside(point: tuple[float, float], box: Box) -> bool:
    return (
        box[0] - TOL <= point[0] <= box[2] + TOL
        and box[1] - TOL <= point[1] <= box[3] + TOL
    )


def _box_inside(inner: Box, outer: Box) -> bool:
    return (
        inner[0] >= outer[0] - TOL and inner[1] >= outer[1] - TOL
        and inner[2] <= outer[2] + TOL and inner[3] <= outer[3] + TOL
    )


def _frames_of(point: tuple[float, float], frames: Mapping[str, Box]) -> tuple[str, ...]:
    """Every frame the point lies in, in module-id order."""
    return tuple(
        name for name, box in sorted(frames.items()) if _inside(point, box)
    )


# ------------------------------------------------------- page: the eight rules


def _check_frames_on_the_page(
    frames: Mapping[str, Box], page: Box | None
) -> list[HardViolation]:
    """A frame that leaves the sheet is a page that does not fit."""
    if page is None:
        return []
    out = []
    for name, box in sorted(frames.items()):
        leaving = _outside(box, page)
        if not leaving:
            continue
        out.append(HardViolation(
            kind=KIND_MODULE_FRAME_OVERFLOW,
            objects=(f"pageLayout.modules[{name}]",),
            evidence=(
                f"the frame {_box_text(box)} leaves the page {_box_text(page)}: "
                f"{leaving} — the page layer is expected to enlarge the page, move "
                "the module or refuse, never to draw outside the sheet"
            ),
        ))
    return out


def _attached_pairs(presentation_spec: PresentationSpec) -> dict[str, str]:
    """``attached module id -> host id``, the relation the document states (053K).

    A reader, not a policy: `attach` already says which module belongs to which
    host (:class:`~boardwise.core.presentationspec.ModuleAttach`), and the check
    below asks whether that pair may sit closer than the page's own gap. The
    parser has already refused an open relation (unknown host, self, chain, two
    modules on one host), so this mapping is a subset of the frames.
    """
    return {
        module.id: module.attach.to
        for module in presentation_spec.modules
        if module.attach is not None
    }


def _check_frame_separation(
    frames: Mapping[str, Box],
    module_gap: float,
    attached: Mapping[str, str] | None = None,
) -> list[HardViolation]:
    """Frames must not overlap, and must keep the page's clear space.

    ``attached`` is the document's attach relation (053K): a pair it names states
    its **own** clear space (``attach.gap``), so the page's module gap does not
    apply to that pair — two frames 10 apart are the page saying "this block
    belongs to that IC", not a misplacement. An empty mapping is the old
    behaviour, pair for pair. What the exemption never covers is area overlap:
    a rigid body still cannot share canvas with another, so an attach pair that
    overlaps keeps the same finding any other pair would get.
    """
    attached = {} if attached is None else attached
    names = sorted(frames)
    out = []
    for index, left in enumerate(names):
        for right in names[index + 1:]:
            gap = _box_gap(frames[left], frames[right])
            overlap = _overlap(frames[left], frames[right])
            if overlap:
                out.append(HardViolation(
                    kind=KIND_MODULE_FRAME_OVERLAP,
                    objects=(
                        f"pageLayout.modules[{left}]",
                        f"pageLayout.modules[{right}]",
                    ),
                    evidence=(
                        f"the two frames overlap ({_box_text(frames[left])} and "
                        f"{_box_text(frames[right])}) — each frame is a rigid body "
                        "on the page, and two bodies cannot share canvas"
                    ),
                ))
                continue
            if attached.get(left) == right or attached.get(right) == left:
                continue
            if gap > module_gap - TOL:
                continue
            out.append(HardViolation(
                kind=KIND_MODULE_FRAME_OVERLAP,
                objects=(f"pageLayout.modules[{left}]", f"pageLayout.modules[{right}]"),
                evidence=(
                    f"the frames are {gap:g} canvas units apart, and the page's "
                    f"module gap is {module_gap:g} — the clear space is what "
                    "keeps two modules' annotations (a flag's stem, a label's "
                    "box) off each other"
                ),
            ))
    return out


def _check_geometry_framed(
    plan: LayoutPlan,
    placed: list[_PlacedPart],
    frames: Mapping[str, Box],
    membership: Mapping[str, tuple[str, ...]],
    nets_by_module: Mapping[str, tuple[str, ...]] | None = None,
    attached: Mapping[str, str] | None = None,
) -> list[HardViolation]:
    """Everything the page draws lies inside **its own module's** frame.

    The frames are the page's way of saying "this is where module M is", so a
    piece of geometry in no frame is either a frame that does not hold its own
    drawing or a drawing that the page does not account for; both make every
    other page constraint meaningless, which is why this is checked first.

    515A hole 8: "inside **some** frame" was only half the contract, and an
    anchor that sat in a *neighbour's* frame passed the old test — a module's
    own flag drawn into another module's box was geometry the gate could not
    see. So a **label**, a **power symbol** and a **wire end** must sit in a
    frame of a module that owns a member of the net they name (`nets_by_module`
    is that reading, from the circuit and the spec; a cross-module wire
    legitimately ends in either of its two modules, and a net the spec knows
    no module for keeps the old "some frame" answer). A **part** is the fourth
    object with an owner, and it is measured the same way (515A-⑧): the frame
    that holds it must be one of its own modules' frames, or the frame of the
    module its own module is **attached** to (`presentationSpec.modules[*].attach`
    says the block is drawn against the host's drawing). An unowned part keeps
    the old "some frame" answer here — :func:`_check_part_membership` is the
    finding for that defect, and one defect is reported once.
    """
    if not frames:
        return []
    out: list[HardViolation] = []
    attached = {} if attached is None else attached

    def framed(box: Box) -> bool:
        """Is this box held by some module frame? (containment, not overlap)"""
        return any(_box_inside(box, frame) for frame in frames.values())

    def own_frames(net_id: str, frames_here: tuple[str, ...]) -> bool:
        """Is one of `frames_here` a frame of a module the net belongs to?"""
        if not net_id or nets_by_module is None:
            return bool(frames_here)
        owners = nets_by_module.get(net_id, ())
        return not owners or bool(set(frames_here) & set(owners))

    def part_owners(part_id: str) -> set[str]:
        """The frames one part may be drawn in: own modules, plus their hosts."""
        owners = set(membership.get(part_id, ()))
        owners.update(
            attached[owner] for owner in list(owners) if owner in attached
        )
        return owners

    def anchor_evidence(
        sentence: str, frames_here: tuple[str, ...], net_id: str, tail: str = ""
    ) -> str:
        if not frames_here:
            return sentence + ", which is in no module frame" + tail
        return (
            sentence + ", which is in "
            + " and ".join(frames_here)
            + " — but the modules that own members of net " + f"{net_id!r} are "
            + (", ".join(nets_by_module.get(net_id, ())) or "none named by the spec")
            + tail
        )

    for part in sorted(placed, key=lambda item: item.part_id):
        box = _part_extent(part)
        here = tuple(
            name for name, frame in sorted(frames.items())
            if _box_inside(box, frame)
        )
        owners = membership.get(part.part_id, ())
        allowed = part_owners(part.part_id)
        if not owners and here:
            # `_check_part_membership` reports the unowned part; the frame
            # question stays "in some frame" so one defect is reported once.
            continue
        if here and set(here) & allowed:
            continue
        if here:
            own = "; ".join(
                f"{name} {_box_text(frames[name])}"
                for name in sorted(allowed) if name in frames
            ) or "none"
            out.append(HardViolation(
                kind=KIND_GEOMETRY_OUTSIDE_FRAMES,
                objects=(f"parts[{part.part_id}]",),
                evidence=(
                    f"the part {part.part_id}'s extent {_box_text(box)} is drawn in "
                    + " and ".join(here)
                    + f" — but the part belongs to {own}, and a module's part "
                    "belongs inside the frame that holds its drawing (an attached "
                    "module may also stand in the frame of its host)"
                ),
            ))
            continue
        out.append(HardViolation(
            kind=KIND_GEOMETRY_OUTSIDE_FRAMES,
            objects=(f"parts[{part.part_id}]",),
            evidence=(
                f"the part's extent {_box_text(box)} is in no module frame — the "
                "modules that claim it are "
                + (", ".join(membership.get(part.part_id, ())) or "none")
            ),
        ))
    for index, text in enumerate(plan.texts):
        if framed(text.bbox):
            continue
        out.append(HardViolation(
            kind=KIND_GEOMETRY_OUTSIDE_FRAMES,
            objects=(f"texts[{index}]",),
            evidence=(
                f"the text {text.text!r} occupies {_box_text(text.bbox)}, which is "
                "in no module frame — a text the page placed outside every module "
                "belongs to no group, and nothing keeps the next module off it"
            ),
        ))
    for index, label in enumerate(plan.labels):
        # The label's object in this rule is its **name anchor** — the page-domain
        # kind table reads "a part, a text, a name anchor or a wire end", and the
        # module docstring says the anchor "holds its module's own geometry".
        # Requiring the *box* to be inside the frame too made this rule stricter
        # than its own contract (a wide name beside a compact module was refused
        # although a module frame is not the module's exact bounding box), and the
        # evidence sentence — "and neither is inside a module frame" — was false
        # in both mixed cases it could fire on. One object, one test, one
        # sentence.
        frames_here = _frames_of((label.x, label.y), frames)
        if own_frames(label.net, frames_here):
            continue
        out.append(HardViolation(
            kind=KIND_GEOMETRY_OUTSIDE_FRAMES,
            objects=(f"labels[{index}]",),
            evidence=anchor_evidence(
                f"the label {label.text!r} anchors at ({label.x:g}, {label.y:g})",
                frames_here, label.net,
                " — a name belongs inside the module whose drawing it names "
                f"(its box is {_box_text(label.bbox)})",
            ),
        ))
    for index, symbol in enumerate(plan.power_symbols):
        frames_here = _frames_of((symbol.x, symbol.y), frames)
        if own_frames(symbol.net, frames_here):
            continue
        out.append(HardViolation(
            kind=KIND_GEOMETRY_OUTSIDE_FRAMES,
            objects=(f"powerSymbols[{index}]",),
            evidence=anchor_evidence(
                f"the flag for net {symbol.net!r} anchors at "
                f"({symbol.x:g}, {symbol.y:g})",
                frames_here, symbol.net,
            ),
        ))
    for index, segment in enumerate(plan.segments):
        for end, point in (("start", segment.points[0]), ("end", segment.points[-1])):
            frames_here = _frames_of(point, frames)
            if own_frames(segment.net, frames_here):
                continue
            out.append(HardViolation(
                kind=KIND_GEOMETRY_OUTSIDE_FRAMES,
                objects=(f"segments[{index}]",),
                evidence=anchor_evidence(
                    f"the wire's {end} ({point[0]:g}, {point[1]:g})",
                    frames_here, segment.net,
                    " — a wire end belongs inside the module whose drawing it "
                    f"is part of (net {segment.net!r})",
                ),
            ))
    return out


def _declared_shared_part(
    presentation_spec: PresentationSpec, part_id: str
) -> bool:
    """Ask the engine's **one** reading of `sharedParts`; do not restate it.

    688: a part claimed by two modules is the document's own stated intent when
    it is in ``presentationSpec.sharedParts``, and that reading lives in
    :func:`boardwise.engines.drawcompiler.declared_shared_part` — 685 made it the
    one criterion `drawcompiler._reference_failures` and
    `pagecompiler._reference_failures` both ask. This module asks the same
    function rather than looking at the key itself, so the page gate cannot
    drift from the two entry gates (053B: two layers may not disagree about one
    condition).

    The import is inside the call because :mod:`boardwise.engines.drawcompiler`
    imports this module at module scope (it runs the eleven constraints on every
    plan it builds), so a module-scope import here would be a cycle. The cost is
    one cached lookup per part-claim finding, and the benefit is that no second
    copy of the rule exists.
    """
    from . import drawcompiler

    return drawcompiler.declared_shared_part(presentation_spec, part_id)


def _check_part_membership(
    plan: LayoutPlan,
    membership: Mapping[str, tuple[str, ...]],
    presentation_spec: PresentationSpec,
) -> list[HardViolation]:
    """Every placed part belongs to exactly one module (056 sec.1).

    Except the case the document itself declared: a part two modules claim is a
    refusal — two frames claiming one drawing would draw it twice — **unless**
    ``presentationSpec.sharedParts`` names it (633B-05 / 682 / 685 / 688). The
    criterion is :func:`_declared_shared_part`, i.e. the draw entry's own
    function: the page gate reads the declaration, it does not judge it.

    A part that belongs to **no** module has no declaration to appeal to
    (`sharedParts` only legalises a *second* claim — 682 refuses a declaration
    only one module makes), so that half is unchanged.
    """
    out = []
    for part in plan.parts:
        owners = membership.get(part.part_id, ())
        if len(owners) == 1:
            continue
        if len(owners) > 1:
            if _declared_shared_part(presentation_spec, part.part_id):
                continue
            out.append(HardViolation(
                kind=KIND_MODULE_PART_UNASSIGNED,
                objects=(f"parts[{part.part_id}]",),
                evidence=(
                    f"the part is claimed by modules {', '.join(owners)} — a part "
                    "belongs to one group, and which one is what decides where its "
                    "branches hang and which frame holds it (a part that is shared "
                    "on purpose is stated in presentationSpec.sharedParts)"
                ),
            ))
            continue
        out.append(HardViolation(
            kind=KIND_MODULE_PART_UNASSIGNED,
            objects=(f"parts[{part.part_id}]",),
            evidence=(
                "the part is placed on the page but belongs to no module — the "
                "page compiler groups the circuit into modules, and a part outside "
                "every group has no frame that has to hold it"
            ),
        ))
    return out


def _interior_runs(
    points: Sequence[tuple[float, float]], box: Box
) -> list[tuple[int, int]]:
    """Contiguous runs of sub-segments with a positive-length interior in `box`.

    Contiguity is what makes "the wire entered this frame once" checkable: a wire
    that leaves a module and comes back has two runs, and a wire that only passes
    through has a run without either end of the wire in the frame.
    """
    runs: list[tuple[int, int]] = []
    for index, (start, end) in enumerate(_edges(points)):
        inside = _clip_to_box(start, end, box) is not None
        if not inside:
            continue
        if runs and runs[-1][1] == index - 1:
            runs[-1] = (runs[-1][0], index)
        else:
            runs.append((index, index))
    return runs


def _check_wires_clear_of_frames(
    plan: LayoutPlan, frames: Mapping[str, Box]
) -> list[HardViolation]:
    """A wire may only run inside the frames its own two ends are in — once each.

    The page's version of `wire-through-body`, and deliberately not the same
    rule: a module frame is mostly empty canvas, so a wire *may* legally pass
    through the space between two of a module's parts while breaking nothing the
    eleven constraints can see. 056 sec.3's rule is that it may not: the drawn
    connection leaves through one frame edge and arrives through the other's,
    and the wire's own module gets exactly one escape run.
    """
    if not frames:
        return []
    out: list[HardViolation] = []
    for index, segment in enumerate(plan.segments):
        points = segment.points
        ends = {_frames_of(points[0], frames), _frames_of(points[-1], frames)}
        allowed = {name for group in ends for name in group}
        for name, frame in sorted(frames.items()):
            runs = _interior_runs(points, frame)
            if not runs:
                continue
            if name not in allowed:
                out.append(HardViolation(
                    kind=KIND_WIRE_THROUGH_MODULE_FRAME,
                    objects=(f"segments[{index}]", f"pageLayout.modules[{name}]"),
                    evidence=(
                        f"net {segment.net!r} runs through module {name!r}'s frame "
                        f"{_box_text(frame)} although neither of the wire's ends is "
                        "in it — a neighbouring module's drawing is a body the page "
                        "routes around, and the detour is the wire's obligation "
                        "(056 sec.3)"
                    ),
                ))
                continue
            if len(runs) > 1:
                out.append(HardViolation(
                    kind=KIND_WIRE_THROUGH_MODULE_FRAME,
                    objects=(f"segments[{index}]", f"pageLayout.modules[{name}]"),
                    evidence=(
                        f"net {segment.net!r} has {len(runs)} separate runs inside "
                        f"module {name!r}'s frame — a wire leaves its own module "
                        "once and arrives at the other's once; a wire that re-enters "
                        "is one whose escape was not routed around the frame"
                    ),
                ))
    return out


def _cross_module_wires(
    plan: LayoutPlan,
    frames: Mapping[str, Box],
    derived: DerivedNetlist | None = None,
    circuit_spec: CircuitSpec | None = None,
) -> list[tuple[int, str, str, str]]:
    """``(representative segment index, net, module A, module B)`` per conductor.

    The unit is the **conductor** `_derive` already unions (606): one wire cut
    into segments at a junction in the island gap is one wire, and its outer
    ends are the vertices no other segment of the same conductor lies on. Taking
    one segment's ``points[0]`` / ``points[-1]`` — the 570-A2-H2 hole — read a
    junction as an end and reported "no wire joins the two modules" for a wire
    a reader sees from pin to pin.

    ``segment.net`` is a decoration and never the identity (the module docstring
    says so); the net is :func:`_conductor_name`'s evidence. The index is the
    conductor's smallest segment so a caller may index ``plan.segments`` and two
    runs compare equal; every pair of modules the outer ends land in is
    reported, never only the first.

    ``derived``/``circuit_spec`` are optional so a direct caller (a probe, a
    test handing in two segments) still gets the geometric answer: without
    them the conductor is grouped from the segments alone and named only by the
    non-empty ``segment.net`` its members agree on — no label evidence and no
    CircuitSpec fallback, because neither was handed in.
    """
    out: list[tuple[int, str, str, str]] = []
    for conductor in _conductors_of(plan, derived):
        modules: list[str] = []
        for point in _outer_ends(plan, conductor):
            for name in _frames_of(point, frames):
                if name not in modules:
                    modules.append(name)
        if len(modules) < 2:
            continue
        net = _conductor_name(plan, conductor, derived, circuit_spec)
        index = conductor[0]
        for position, left in enumerate(modules):
            for right in modules[position + 1:]:
                out.append((index, net, left, right))
    return out


def _conductors_of(
    plan: LayoutPlan, derived: DerivedNetlist | None
) -> list[tuple[int, ...]]:
    """The distinct conductors, each as its sorted segment indices."""
    if derived is not None:
        return sorted({group for group in derived.segment_conductors.values()})
    segments = [segment.points for segment in plan.segments]
    union = _UnionFind()
    for index in range(len(segments)):
        union.find(f"seg:{index}")
    for left, right in _segment_links(segments):
        union.union(f"seg:{left}", f"seg:{right}")
    groups: dict[str, list[int]] = {}
    for index in range(len(segments)):
        groups.setdefault(union.find(f"seg:{index}"), []).append(index)
    return sorted(tuple(sorted(members)) for members in groups.values())


def _outer_ends(
    plan: LayoutPlan, conductor: Sequence[int]
) -> list[tuple[float, float]]:
    """The conductor's true outer ends, in segment order.

    A vertex is inner when another segment of the same conductor lies on it —
    that is exactly the junction that made the run look like two wires. A stub
    in the gap is an outer end (it is measured; it just lands in no frame), and
    duplicates are dropped so a closed run is not counted twice.
    """
    ends: list[tuple[float, float]] = []
    for index in conductor:
        points = plan.segments[index].points
        for point in (points[0], points[-1]):
            if any(
                _on_polyline(point, plan.segments[other].points)
                for other in conductor if other != index
            ):
                continue
            if any(_same_point(point, seen) for seen in ends):
                continue
            ends.append(point)
    return ends


def _conductor_name(
    plan: LayoutPlan,
    conductor: Sequence[int],
    derived: DerivedNetlist | None,
    circuit_spec: CircuitSpec | None,
) -> str:
    """The net a conductor states, by evidence — never by where it runs.

    Priority (606): the labels / power symbols on the conductor; then a single
    non-empty ``segment.net`` its members agree on (a compatibility declaration,
    not the conductor's identity); then, on a full page check, a CircuitSpec
    net whose member set is **exactly** the conductor's pins. A conflict at any
    level names nothing — the checker may not pick a winner between two claims —
    and neither does "it crosses two frames": geometry is not a net name.
    """
    stated = derived.conductor_names.get(tuple(conductor), ()) if derived else ()
    if len(stated) == 1:
        return stated[0]
    if len(stated) > 1:
        return ""
    declared = {
        plan.segments[index].net for index in conductor if plan.segments[index].net
    }
    if len(declared) == 1:
        return next(iter(declared))
    if len(declared) > 1:
        return ""
    pins = derived.conductor_pins.get(tuple(conductor), ()) if derived else ()
    if pins and circuit_spec is not None:
        matches = [
            net.id for net in circuit_spec.nets
            if set(net.members) == set(pins)
        ]
        if len(matches) == 1:
            return matches[0]
    return ""


def _name_anchors(
    plan: LayoutPlan, frames: Mapping[str, Box]
) -> dict[tuple[str, str], set[str]]:
    """``(module, net) -> the kinds of name stated there``, inside a frame.

    A *set*, because a module may state one net twice (a label added beside the
    flag it already carries) and that is exactly the mix the consistency rule is
    about — recording only one kind per pair would let the second statement hide
    behind the first. Only the names *inside* a frame count: a label sitting in the
    page gap is already reported as geometry outside every frame, and reading it as
    one module's statement would be a guess about which module it belongs to.
    """
    out: dict[tuple[str, str], set[str]] = {}
    for label in plan.labels:
        for name in _frames_of((label.x, label.y), frames):
            out.setdefault((name, label.net), set()).add("label")
    for symbol in plan.power_symbols:
        for name in _frames_of((symbol.x, symbol.y), frames):
            out.setdefault((name, symbol.net), set()).add("flag")
    return out


def _nets_by_module(
    circuit_spec: CircuitSpec, presentation_spec: PresentationSpec
) -> dict[str, tuple[str, ...]]:
    """``net id -> the modules that own members of it``, sorted.

    The scoping question every shared-net rule starts from, answered from the two
    documents and the circuit's own membership — never from the page's port
    table, which is the compiler's account of the same thing.
    """
    out: dict[str, tuple[str, ...]] = {}
    for net in circuit_spec.nets:
        owners = {member.partition(".")[0] for member in net.members}
        found = sorted(
            module.id for module in presentation_spec.modules
            if owners & set(module.parts)
        )
        out[net.id] = tuple(found)
    return out


def _check_shared_expressions(
    plan: LayoutPlan,
    circuit_spec: CircuitSpec,
    presentation_spec: PresentationSpec,
    frames: Mapping[str, Box],
    cross: Sequence[tuple[int, str, str, str]],
) -> list[HardViolation]:
    """One shared net is stated one way on the page (056 sec.3's consistency).

    The join between two modules happens **by name** in the editor (054 C7: the
    netlist is project-level), so the page may not leave a shared net half-wired
    and half-named, and may not name it with a flag in one module and a label in
    the other. There is **no** wire exception here any more (700AN): a conductor
    between two frames is refused on its own evidence by
    :func:`_check_cross_module_wires`, so "joined" below can only describe a
    drawing that is already a violation of S-15 — this rule reports the naming
    disagreement it also carries.

    "the other" is load-bearing: the rule is about two **different** modules
    disagreeing about how to name one net. A single module that states a net both
    ways (a rail flag on the module's own drawing and a label the page added
    beside it) is one voice saying one net — `_name_anchors` keeps the two kinds
    in a set for exactly this reading — and comparing the two *lists* for
    non-emptiness instead reported it as "a label on a and a flag on a".
    """
    anchors = _name_anchors(plan, frames)
    wired: dict[str, set[str]] = {}
    for _index, net, left, right in cross:
        wired.setdefault(net, set()).update((left, right))
    out: list[HardViolation] = []
    for net_id, modules in sorted(_nets_by_module(circuit_spec, presentation_spec).items()):
        if len(modules) < 2:
            continue
        stated: dict[str, list[str]] = {"label": [], "flag": []}
        for module_id in modules:
            for kind in sorted(anchors.get((module_id, net_id), ())):
                stated[kind].append(module_id)
        label_only = sorted(set(stated["label"]) - set(stated["flag"]))
        flag_only = sorted(set(stated["flag"]) - set(stated["label"]))
        if label_only and flag_only:
            out.append(HardViolation(
                kind=KIND_SHARED_NET_EXPRESSION_SPLIT,
                objects=(f"circuitSpec.nets[{net_id}]",),
                evidence=(
                    "the net is a label on "
                    + ", ".join(label_only)
                    + " and a flag on "
                    + ", ".join(flag_only)
                    + " — two drawings that name one net must name it the same way "
                    "(056 sec.3): the join happens by name, and a reader cannot tell "
                    "a flag from a label without checking both"
                ),
            ))
        joined = wired.get(net_id, set())
        named = sorted(set(stated["label"]) | set(stated["flag"]))
        if joined and named:
            out.append(HardViolation(
                kind=KIND_SHARED_NET_EXPRESSION_SPLIT,
                objects=(f"circuitSpec.nets[{net_id}]",),
                evidence=(
                    "the net is drawn as a wire between "
                    + " and ".join(sorted(joined))
                    + " and stated by name on " + ", ".join(named)
                    + " — a connection is either a wire from end to end or a name "
                    "at every end (056 sec.3: '一段线接一半再变标签' is what this "
                    "refuses)"
                ),
            ))
        if len(joined) > 2:
            out.append(HardViolation(
                kind=KIND_SHARED_NET_EXPRESSION_SPLIT,
                objects=(f"circuitSpec.nets[{net_id}]",),
                evidence=(
                    "the net is wired across "
                    + ", ".join(sorted(joined))
                    + f" ({len(joined)} modules) — a cross-module wire is a whole "
                    "flow edge between two modules; a net that reaches more of them "
                    "is expressed by name at each (053 sec.7's high fan-out rule, and "
                    "056 sec.3's exception is one edge wide)"
                ),
            ))
    return out


def _shared_nets(
    nets_by_module: Mapping[str, tuple[str, ...]], left: str, right: str
) -> list[str]:
    """The circuit's nets that have members in both modules, sorted."""
    return sorted(
        net_id for net_id, modules in nets_by_module.items()
        if left in modules and right in modules
    )


def _check_main_paths(
    presentation_spec: PresentationSpec,
    frames: Mapping[str, Box],
) -> list[HardViolation]:
    """A page-level `mainPath` edge is refused as an **input** (700AN).

    The rule this replaces (`main-path-edge-not-wired`, retired here) required the
    edge to be drawn as one wire and reported the edge only when that wire was
    missing. The handbook is the other way round: 跨岛 0 导线，只凭标签/旗标，没有例外
    (`docs/schematic-style-spec.md` S-15, `docs/multi-island-design.md` sec.7), so
    the mark itself is the defect — there is no geometry in which a `mainPath`
    between two modules is legal, and no shared net that could make it so.

    Both ends must be placed on this page before the edge is judged (an edge that
    names a module this page does not place is the compiler's reference problem,
    not a page finding). The fix is written into the evidence: merge the two
    modules when they are one copper connection, or drop the mark — the existing
    labels/flags already express a real cross-island boundary.
    """
    out: list[HardViolation] = []
    for edge in presentation_spec.main_path_edges():
        if not {edge.from_module, edge.to_module} <= set(frames):
            continue  # a page that does not place both modules: nothing to judge
        out.append(HardViolation(
            kind=KIND_CROSS_ISLAND_MAIN_PATH,
            objects=(
                f"presentationSpec.flow[{edge.from_module}->{edge.to_module}]",
            ),
            evidence=(
                "the presentation marks this page-level flow edge mainPath, and two "
                "modules are two islands: a cross-island connection is stated by a "
                "label or a flag at each end, never by a conductor (S-15 / "
                "multi-island sec.7 — '跨岛 0 导线，没有例外'). If the two sides are "
                "one copper connection, merge them into one module/island; if they "
                "really are separate islands, drop the mainPath mark and let the "
                "labels/flags state the boundary"
            ),
        ))
    return out


def _check_cross_module_wires(
    cross: Sequence[tuple[int, str, str, str]],
) -> list[HardViolation]:
    """The same rule read from the **drawing** — a mark is not required (700AN).

    ``cross`` is :func:`_cross_module_wires`' answer: one entry per conductor whose
    outer ends land in two module frames. Such a conductor is exactly the
    cross-island wire S-15 forbids, so it is refused on its own evidence even when
    the presentation carries no ``mainPath`` mark at all — a hand-built or stale
    ``LayoutPlan`` cannot bypass the compiler's early refusal this way, and a page
    whose spec is silent about the two modules is not thereby allowed to draw one.
    """
    out: list[HardViolation] = []
    for index, net, left, right in cross:
        out.append(HardViolation(
            kind=KIND_CROSS_MODULE_WIRE,
            objects=(
                f"segments[{index}]",
                f"pageLayout.modules[{left}]",
                f"pageLayout.modules[{right}]",
            ),
            evidence=(
                f"a conductor of net {net!r} runs from module {left!r} into module "
                f"{right!r} — the page does not draw a wire between two islands "
                "(S-15 / multi-island sec.7: 跨岛 0 导线，只凭标签/旗标). A boundary "
                "is a label or a flag at each end; a connection that must be copper "
                "makes the two modules one module, so the split is what to change"
            ),
        ))
    return out


def _check_page_keepouts(
    frames: Mapping[str, Box], keepouts: Sequence[Box]
) -> list[HardViolation]:
    """A page-level keep-out may not land on a module."""
    out = []
    for index, keep in enumerate(keepouts):
        for name, frame in sorted(frames.items()):
            if not _overlap(keep, frame):
                continue
            out.append(HardViolation(
                kind=KIND_PAGE_KEEPOUT_CONFLICT,
                objects=(f"keepouts[{index}]", f"pageLayout.modules[{name}]"),
                evidence=(
                    f"the keep-out {_box_text(keep)} overlaps module {name!r}'s "
                    f"frame {_box_text(frame)} — a reserved region and a module "
                    "cannot share the canvas, and the page may not shrink the "
                    "module's own drawing to get out of the way"
                ),
            ))
    return out


#: How many object names one object-level keep-out finding lists before it
#: counts the rest. The list is for a reader ("which object is in the reserved
#: region"), not for the ledger: the *finding* is the keep-out, one per module.
_KEEPOUT_NAMED_OBJECTS = 4


def _page_drawn_objects(
    plan: LayoutPlan,
    placed: Sequence[_PlacedPart],
    profile_map: Mapping[str, SymbolProfile],
    frames: Mapping[str, Box],
    membership: Mapping[str, tuple[str, ...]],
    nets_by_module: Mapping[str, tuple[str, ...]],
) -> tuple[
    list[tuple[str, Box, frozenset[str]]],
    list[tuple[str, list[tuple[float, float]], frozenset[str]]],
    list[tuple[str, tuple[float, float], frozenset[str]]],
]:
    """Every object the page draws, with the modules it belongs to (633A-06).

    One enumeration, built from the readers this module already has, because
    the page's keep-out rule must test the same objects every other rule tests:

    - **bodies and pin tips** come from :func:`_placed_parts` — ``_PlacedPart``
      carries the pose-applied pin tips (``pins``) and the drawn body (``body``),
      the same two facts :func:`_check_geometry_framed` and :func:`_part_extent`
      read. A pin tip is a *point*, not a box: the tip's own extent is zero, and
      inventing a box around it would be the approximation this batch may not
      make, so the tips are returned as points and tested with
      :func:`_inside`;
    - **texts** are :func:`_text_boxes`' closed set — a ``LayoutText``, every
      pin name/number row, a ``LayoutLabel``, a flag's glyph and name row, and
      the name the host prints on a wire — i.e. the designators, values, net
      names and notes actually printed;
    - **conductors** are ``plan.segments``, each with its polyline, so the test
      can clip sub-segment by sub-segment instead of using a bounding box (a
      wire routed *around* a reserved region has a box that covers it, which is
      the false positive constraint 6 already refuses).

    ``owners`` is what a finding is filed against: a part's modules
    (``membership``) plus the frames its extent reaches into, a text's own
    part's modules plus the frames its box overlaps, a conductor's net's
    modules (``nets_by_module`` — a cross-module wire belongs to both ends)
    plus the frames it runs through. Only *some* attribution is possible for a
    text no part owns and no frame holds; such a text is left to
    :func:`_check_geometry_framed`, which reports a text in no frame.
    """
    boxed: list[tuple[str, Box, frozenset[str]]] = []
    wired: list[tuple[str, list[tuple[float, float]], frozenset[str]]] = []
    tipped: list[tuple[str, tuple[float, float], frozenset[str]]] = []

    def held_by(box: Box) -> frozenset[str]:
        """The module frames that hold some of this box."""
        return frozenset(
            name for name, frame in frames.items() if _overlap(box, frame)
        )

    def wire_held_by(points: Sequence[tuple[float, float]]) -> frozenset[str]:
        """The module frames a polyline runs into (a vertex in, or an edge through)."""
        return frozenset(
            name for name, frame in frames.items()
            if any(_inside(point, frame) for point in points)
            or any(
                _clip_to_box(start, end, frame) is not None
                for start, end in _edges(points)
            )
        )

    for part in sorted(placed, key=lambda item: item.part_id):
        own = frozenset(membership.get(part.part_id, ()))
        owners = own | held_by(_part_extent(part))
        if part.body is not None:
            boxed.append((f"parts[{part.part_id}]", part.body, owners))
        for number in sorted(part.pins):
            tipped.append((f"parts[{part.part_id}].pins[{number}]",
                           part.pins[number], owners))
    for name, box, owner, text in _text_boxes(plan, profile_map):
        owners = held_by(box)
        owners = owners | frozenset(membership.get(owner, ()))
        boxed.append((f"{name} {text!r}" if text else name, box, owners))
    for index, segment in enumerate(plan.segments):
        points = [tuple(point) for point in segment.points]
        if len(points) < 2:
            continue
        owners = wire_held_by(points) | frozenset(
            nets_by_module.get(segment.net, ())
        )
        wired.append((f"segments[{index}]", points, owners))
    return boxed, wired, tipped


def _check_page_keepouts_on_objects(
    plan: LayoutPlan,
    placed: Sequence[_PlacedPart],
    profile_map: Mapping[str, SymbolProfile],
    frames: Mapping[str, Box],
    membership: Mapping[str, tuple[str, ...]],
    nets_by_module: Mapping[str, tuple[str, ...]],
    keepouts: Sequence[Box],
    *,
    drawn: tuple[
        list[tuple[str, Box, frozenset[str]]],
        list[tuple[str, list[tuple[float, float]], frozenset[str]]],
        list[tuple[str, tuple[float, float], frozenset[str]]],
    ]
    | None = None,
) -> list[HardViolation]:
    """A page-level keep-out may not land on **any object the page draws**.

    633A-06: :func:`_check_page_keepouts` compares the keep-out against the
    module **frames**, and a frame is not a module's whole drawing. A pin tip
    that reaches past its frame's edge, a text row anchored at the edge, a wire
    that leaves the frame — each is drawn in the page, each is what a reader
    sees, and every one of them could sit in the title block while the frame
    that owns it stayed clear. "The frame does not overlap" is therefore only
    half the question, and this is the other half, asked of the same objects the
    drawing layer's constraint 6 tests (:func:`_check_page`): a box for a body
    and a text, the clipped polyline for a conductor, the point for a pin tip.

    One finding per (**keep-out, module**) — the object list is what makes it
    actionable, not a reason to file one finding per tip. A module whose own
    frame already overlaps the keep-out is **not** seen here: that defect is
    :func:`_check_page_keepouts`' sentence, and re-filing it per object would
    report one mistake as forty (rule 4 of 633A-06).
    """
    if not frames or not keepouts:
        return []
    if drawn is None:  # a caller checking one keep-out outside `check_page`
        drawn = _page_drawn_objects(
            plan, placed, profile_map, frames, membership, nets_by_module,
        )
    boxed, wired, tipped = drawn
    out: list[HardViolation] = []
    for index, keep in enumerate(keepouts):
        clear = {
            name for name, frame in frames.items() if not _overlap(keep, frame)
        }
        if not clear:
            continue
        landed: dict[str, set[str]] = {}

        def note(owners: frozenset[str], name: str) -> None:
            for owner in owners & clear:
                landed.setdefault(owner, set()).add(name)

        for name, box, owners in boxed:
            if _overlap(box, keep):
                note(owners, name)
        for name, points, owners in wired:
            if _first_box_crossing(points, keep) is not None:
                note(owners, name)
        for name, point, owners in tipped:
            if _inside(point, keep):
                note(owners, name)
        for name in sorted(landed):
            found = sorted(landed[name])
            listed = found[:_KEEPOUT_NAMED_OBJECTS]
            more = len(found) - len(listed)
            out.append(HardViolation(
                kind=KIND_PAGE_KEEPOUT_CONFLICT,
                objects=(
                    f"keepouts[{index}]", f"pageLayout.modules[{name}]", *listed,
                ),
                evidence=(
                    f"the keep-out {_box_text(keep)} is reserved, and module "
                    f"{name!r}'s frame {_box_text(frames[name])} clears it — but "
                    f"{len(found)} object(s) the module draws do not: "
                    + ", ".join(listed)
                    + (f" and {more} more" if more > 0 else "")
                    + ". A frame that clears a reserved region does not clear the "
                    "objects drawn past it: a pin tip, a text row or a wire that "
                    "reaches out of its frame lies in the reserved region all the "
                    "same, and no reading of the page recovers what it prints there"
                ),
            ))
    return out


# ------------------------------------------------------- page: soft metrics


def _page_metrics(
    plan: LayoutPlan,
    presentation_spec: PresentationSpec,
    frames: Mapping[str, Box],
    cross: Sequence[tuple[int, str, str, str]],
    *,
    page_box: Box | None = None,
    drawn: tuple[
        list[tuple[str, Box, frozenset[str]]],
        list[tuple[str, list[tuple[float, float]], frozenset[str]]],
        list[tuple[str, tuple[float, float], frozenset[str]]],
    ]
    | None = None,
) -> tuple[dict[str, float], dict[str, list[str]]]:
    """The page's raw optimization values, one reason per value (052 sec.6).

    ``page_cross_module_wire_length``, ``page_backflow_length``,
    ``page_crossings``, ``page_bends``, ``page_min_module_gap`` and ``page_area``
    — never a total, and never mixed with the drawing's own metrics: this is what
    the page layer ranks on, and a single number would let a shorter wire buy back
    a backwards reading order.

    ``page_min_module_gap`` measures the **stated frames**, and a frame is what the
    document claims, not what the page draws. 700AK adds six keys below it that
    measure the objects actually drawn (:func:`_page_spatial_metrics`):
    ``page_spatial_audit``, ``page_min_drawing_gap``, ``page_min_frame_margin``,
    ``page_min_drawing_margin``, ``page_frame_utilization`` and
    ``page_drawing_utilization``. Every key above keeps its name, its value and its
    meaning, and none of the new ones ranks, passes or fails anything.
    """
    metrics: dict[str, float] = {}
    reasons: dict[str, list[str]] = {}

    lengths = [
        (index, _polyline_length(plan.segments[index].points))
        for index, _net, _left, _right in cross
    ]
    metrics["page_cross_module_wire_length"] = sum(
        length for _index, length in lengths
    )
    reasons["page_cross_module_wire_length"] = [
        f"segments[{index}] (net {plan.segments[index].net!r}) crosses "
        f"{left} -> {right}: {length:g} units"
        for (index, length), (_i, _net, left, right) in zip(lengths, cross)
    ] or ["no wire crosses a module boundary on this page"]

    backflow: list[str] = []
    total_backflow = 0.0
    centres = {
        name: ((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0)
        for name, box in frames.items()
    }
    for edge in presentation_spec.flow:
        if edge.from_module not in centres or edge.to_module not in centres:
            continue
        left, right = frames[edge.from_module], frames[edge.to_module]
        if _overlap(left, right) or _share_a_column(left, right):
            continue  # the flow runs down the page between two stacked frames
        dx = centres[edge.to_module][0] - centres[edge.from_module][0]
        if dx >= 0.0:
            continue
        total_backflow += abs(dx)
        backflow.append(
            f"flow {edge.from_module} -> {edge.to_module} runs "
            f"{abs(dx):g} units against the page's reading direction"
            + (" (main-path)" if edge.main_path else "")
        )
    metrics["page_backflow_length"] = total_backflow
    reasons["page_backflow_length"] = backflow or [
        "every flow edge runs in the page's reading direction (left to right "
        "within a row, then the next row down)"
    ]

    crossings = [
        f"segments[{left}] x segments[{right}] at ({point[0]:g}, {point[1]:g})"
        for left, right, point in _crossings(plan)
        if {left, right} & {index for index, _net, _l, _r in cross}
    ]
    metrics["page_crossings"] = float(len(crossings))
    if crossings:
        reasons["page_crossings"] = crossings

    bends = [
        f"segments[{index}] (net {plan.segments[index].net!r}): "
        f"{_bend_count(plan.segments[index].points)} bend(s)"
        for index, _net, _left, _right in cross
        if _bend_count(plan.segments[index].points)
    ]
    metrics["page_bends"] = float(
        sum(
            _bend_count(plan.segments[index].points)
            for index, _net, _left, _right in cross
        )
    )
    if bends:
        reasons["page_bends"] = bends

    gaps = [
        (left, right, _box_gap(frames[left], frames[right]))
        for index, left in enumerate(sorted(frames))
        for right in sorted(frames)[index + 1:]
    ]
    metrics["page_min_module_gap"] = (
        min(gap for _l, _r, gap in gaps) if gaps else UNMEASURED
    )
    reasons["page_min_module_gap"] = [
        f"{left} to {right}: {gap:g} units" for left, right, gap in gaps
    ] or ["a single module on the page, so there is no gap to measure"]

    if frames:
        box = _frame_bounds(frames.values())
        metrics["page_area"] = (box[2] - box[0]) * (box[3] - box[1])
        reasons["page_area"] = [
            f"the module frames occupy {box[2] - box[0]:g} x "
            f"{box[3] - box[1]:g} = {metrics['page_area']:g} units^2"
        ]
    else:
        metrics["page_area"] = UNMEASURED
        reasons["page_area"] = ["no module on the page, so it occupies nothing"]

    if drawn is not None:
        spatial, spatial_reasons = _page_spatial_metrics(
            page_box, presentation_spec, frames, drawn,
        )
        metrics.update(spatial)
        reasons.update(spatial_reasons)
    return metrics, reasons


def _share_a_column(left: Box, right: Box) -> bool:
    """Do two frames sit one above the other (their x ranges overlap)?

    The reading order is left to right within a row and then the next row down, so
    a flow that runs between two stacked frames is *going the right way* however
    their centres happen to line up; only a flow that has to travel back to the
    left is what "backflow" names.
    """
    return min(left[2], right[2]) - max(left[0], right[0]) > TOL


def _frame_bounds(frames: Iterable[Box]) -> Box:
    boxes = list(frames)
    return (
        min(box[0] for box in boxes), min(box[1] for box in boxes),
        max(box[2] for box in boxes), max(box[3] for box in boxes),
    )


# ------------------------------------- page: the island spatial audit (700AK)
#
# The numbers above measure the *stated frames*. A frame is what the document
# claims a module occupies, and what a reader sees is the objects the page
# actually draws: bodies, pin tips, designator and value rows, pin rows, net
# names, flag glyphs and flag names, and wire polylines. Any of them may reach
# past its frame, stand in no frame at all, or ride a wire that leaves one module
# and enters another — and "the frames are 100 units apart" says nothing about a
# tip of one island being 12 units from a value row of the other.
#
# These six keys are that second reading. They are **additive**: every key and
# every hard gate above keeps its name, value and meaning, and no number here
# ranks, passes or fails a page (a soft metric that could pass a page would be a
# gate nobody declared). The frames still decide legality; this decides what an
# engineer can be told about one island at a time.

#: The four page sides, in the order their margins are reported.
_PAGE_SIDES = ("left", "bottom", "right", "top")

#: Why an object stands outside every island's local drawing, in two sentences
#: a reason line can use verbatim. A wire that leaves one frame and enters
#: another is *not* ambiguous: it is held whole by no single frame, which is the
#: first bucket, and it must never be pushed into one island's bounds.
_UNASSIGNED_NO_WHOLE = "that no single module frame holds whole"
_UNASSIGNED_AMBIGUOUS = "that more than one module frame holds whole"


@dataclass(frozen=True)
class _DrawnObject:
    """One final drawn object, in the one shape the spatial audit measures.

    :func:`_page_drawn_objects` returns three shapes because a body is a
    rectangle, a pin tip is a point and a conductor is a polyline; this keeps all
    three, with their kind, so the distance between two of them is the **exact**
    metric their geometry calls for (box-to-box, point-to-box, run-to-box,
    point-to-run, run-to-run) and never a bounding-box approximation. The box is
    a *pruning* device only — :func:`_drawn_gap` never returns it.
    """

    name: str
    kind: str  # "box" | "point" | "wire"
    box: Box | None
    points: tuple[tuple[float, float], ...]

    @property
    def bounds(self) -> Box:
        """The object's own extent — what the audit's bounds and pruning read."""
        if self.box is not None:
            return self.box
        return _bounds(self.points)


@dataclass(frozen=True)
class _SpatialAudit:
    """What the page draws, split into the islands that hold it whole.

    ``local`` is ``module id -> objects held wholly by exactly that frame``,
    ``bounds`` is the same modules' measured drawing extents (absent when a
    module holds nothing whole), and ``unassigned`` groups the leftovers by the
    reason they are leftovers — named, never dropped: an object the audit cannot
    place is the interesting one, and a metric that quietly left it out would
    report a cleaner page than exists.
    """

    objects: tuple[_DrawnObject, ...]
    local: dict[str, tuple[_DrawnObject, ...]]
    bounds: dict[str, Box]
    unassigned: dict[str, tuple[str, ...]]


def _segment_segment_gap(
    start: tuple[float, float],
    end: tuple[float, float],
    other_start: tuple[float, float],
    other_end: tuple[float, float],
) -> float:
    """Distance between two straight runs, 0 when they cross or touch.

    The one geometry this module did not already have: a box-to-run and a
    point-to-run gap exist (:func:`_box_run_gap`, :func:`_point_run_gap`), but two
    conductors need their own answer, and the bounding box of a polyline is not
    the polyline — two runs 5 units apart can have overlapping boxes. Two
    segments that cross or share a point are at distance 0; otherwise the closest
    pair of the two segments is attained at an endpoint of one of them (the
    distance function of two disjoint segments is convex on each and its minimum
    is on the boundary), so the four endpoint-to-other-run distances are the
    whole answer.
    """
    if _proper_crossing(start, end, other_start, other_end) is not None:
        return 0.0
    if (
        _on_segment(start, other_start, other_end)
        or _on_segment(end, other_start, other_end)
        or _on_segment(other_start, start, end)
        or _on_segment(other_end, start, end)
    ):
        return 0.0
    return min(
        _point_run_gap(start, other_start, other_end),
        _point_run_gap(end, other_start, other_end),
        _point_run_gap(other_start, start, end),
        _point_run_gap(other_end, start, end),
    )


def _run_run_gap(
    left: Sequence[tuple[float, float]],
    right: Sequence[tuple[float, float]],
) -> float:
    """Distance between two polylines: the worst of their straight sub-runs."""
    left_edges, right_edges = _edges(left), _edges(right)
    if not left_edges or not right_edges:
        first, other = left[0], (right[0] if right else left[0])
        return _point_run_gap(first, other, other)
    return min(
        _segment_segment_gap(a, b, c, d)
        for a, b in left_edges
        for c, d in right_edges
    )


def _point_object_gap(point: tuple[float, float], other: _DrawnObject) -> float:
    """Exact distance from a point to a box or a run (0 when it stands on it)."""
    if other.kind == "box":
        return _point_box_gap(point, other.box)
    edges = _edges(other.points)
    if not edges:
        return _point_run_gap(point, other.points[0], other.points[0])
    return min(_point_run_gap(point, start, end) for start, end in edges)


def _drawn_gap(left: _DrawnObject, right: _DrawnObject) -> float:
    """The **exact** distance between two drawn objects, 0 when they meet.

    The pair's kinds decide the metric, because each kind has its own closed form
    and a single box approximation is wrong in both directions: a text row's box
    can stand 40 units from a wire that passes 3 units from its glyph, and two
    conductors can have overlapping boxes while staying 5 units apart. This is
    the number the reason lines print.
    """
    if left.kind == "point" and right.kind != "point":
        return _point_object_gap(left.points[0], right)
    if right.kind == "point" and left.kind != "point":
        return _point_object_gap(right.points[0], left)
    if left.kind == "point":  # both ends are tips
        return _point_run_gap(left.points[0], right.points[0], right.points[0])
    if left.kind == "box" and right.kind == "box":
        return _box_gap(left.box, right.box)
    if left.kind == "box":
        return _polyline_box_gap(right.points, left.box)
    if right.kind == "box":
        return _polyline_box_gap(left.points, right.box)
    return _run_run_gap(left.points, right.points)


def _object_frames(obj: _DrawnObject, frames: Mapping[str, Box]) -> tuple[str, ...]:
    """Every module frame that holds the **whole** object, in module-id order.

    "Holds whole" is the local-attribution rule, and it is geometric on purpose:
    a box counts when its rectangle is inside the frame, a tip when the point is,
    a run when *every* vertex is (a rectangle is convex, so "all vertices inside"
    is "the whole polyline inside" — no clipping needed). Owners computed from
    nets or from frame *overlap* are deliberately not used here: a wire stated by
    two modules' nets would then enter both islands' bounds and manufacture an
    "the islands' drawings overlap" reading that nothing on the page shows.
    """
    if obj.kind == "box":
        return tuple(
            name for name, frame in sorted(frames.items())
            if _box_inside(obj.box, frame)
        )
    if obj.kind == "point":
        return _frames_of(obj.points[0], frames)
    return tuple(
        name for name, frame in sorted(frames.items())
        if all(_inside(point, frame) for point in obj.points)
    )


def _spatial_audit(
    drawn: tuple[
        Sequence[tuple[str, Box, frozenset[str]]],
        Sequence[tuple[str, list[tuple[float, float]], frozenset[str]]],
        Sequence[tuple[str, tuple[float, float], frozenset[str]]],
    ],
    frames: Mapping[str, Box],
) -> _SpatialAudit:
    """Split the page's final objects into per-island locals and the leftovers."""
    boxed, wired, tipped = drawn
    objects: list[_DrawnObject] = [
        _DrawnObject(name, "box", box, ()) for name, box, _owners in boxed
    ]
    objects.extend(
        _DrawnObject(name, "point", None, (tuple(point),))
        for name, point, _owners in tipped
    )
    objects.extend(
        _DrawnObject(name, "wire", None, tuple(tuple(point) for point in points))
        for name, points, _owners in wired
    )

    local: dict[str, list[_DrawnObject]] = {name: [] for name in frames}
    unassigned: dict[str, list[str]] = {}
    for obj in objects:
        holders = _object_frames(obj, frames)
        if len(holders) == 1:
            local[holders[0]].append(obj)
        else:
            reason = _UNASSIGNED_AMBIGUOUS if holders else _UNASSIGNED_NO_WHOLE
            unassigned.setdefault(reason, []).append(obj.name)

    return _SpatialAudit(
        objects=tuple(objects),
        local={name: tuple(held) for name, held in local.items()},
        bounds={
            name: _frame_bounds(item.bounds for item in held)
            for name, held in local.items()
            if held
        },
        unassigned={reason: tuple(names) for reason, names in unassigned.items()},
    )


def _page_margins(box: Box, page: Box) -> dict[str, float]:
    """The four clear margins of a box inside a page (negative when it leaves)."""
    return {
        "left": box[0] - page[0],
        "bottom": box[1] - page[1],
        "right": page[2] - box[2],
        "top": page[3] - box[3],
    }


def _extent_area(box: Box) -> float:
    """The area of an axis-aligned extent (a bounding box, never an object)."""
    return (box[2] - box[0]) * (box[3] - box[1])


def _nearest_object_gap(
    left: Sequence[_DrawnObject], right: Sequence[_DrawnObject]
) -> tuple[float, str, str] | None:
    """The exact closest two objects of two islands, ties broken by name.

    Both lists are read in object-name order, and every pair whose bounding boxes
    are already further apart than the best exact distance found so far is
    skipped — a bounding-box gap is a **lower bound** of the exact distance, so a
    skipped pair can never hold the answer, and this is what keeps the audit from
    an all-pairs distance sweep on a page with many text rows. Ties are broken by
    ``(object, object)`` names so the same page always names the same pair.
    """
    best: tuple[float, str, str] | None = None
    for one in sorted(left, key=lambda item: item.name):
        for other in sorted(right, key=lambda item: item.name):
            if best is not None and _box_gap(one.bounds, other.bounds) > best[0] + TOL:
                continue
            row = (_drawn_gap(one, other), one.name, other.name)
            if best is None or row < best:
                best = row
    return best


def _nearest_island_pair(
    audit: _SpatialAudit, module_ids: Sequence[str]
) -> tuple[float, str, str, str, str] | None:
    """``(distance, left, right, left object, right object)`` for the closest pair.

    ``module_ids`` are the islands with a measurable local drawing, in module-id
    order. The pair is chosen on the **exact** object distance: two frames can be
    100 units apart while a tip of one and a value row of the other are 12 apart,
    so the frame gaps (:func:`_page_metrics`' ``page_min_module_gap``) are not
    consulted at all. Each island pair's local-drawing box gap is only a lower
    bound used to skip pairs that cannot beat the running best.
    """
    best: tuple[float, str, str, str, str] | None = None
    for index, left in enumerate(module_ids):
        for right in module_ids[index + 1:]:
            if (
                best is not None
                and _box_gap(audit.bounds[left], audit.bounds[right]) > best[0] + TOL
            ):
                continue
            found = _nearest_object_gap(audit.local[left], audit.local[right])
            if found is None:
                continue
            row = (found[0], left, right, found[1], found[2])
            if best is None or row < best:
                best = row
    return best


def _page_spatial_metrics(
    page_box: Box | None,
    presentation_spec: PresentationSpec,
    frames: Mapping[str, Box],
    drawn: tuple[
        Sequence[tuple[str, Box, frozenset[str]]],
        Sequence[tuple[str, list[tuple[float, float]], frozenset[str]]],
        Sequence[tuple[str, tuple[float, float], frozenset[str]]],
    ],
) -> tuple[dict[str, float], dict[str, list[str]]]:
    """The six 700AK island-audit values, each with its own reasons.

    They answer, island by island, the question the frame metrics cannot: *what
    function, which parts, which declared frame, which final drawing extent,
    which neighbour, how far, how much page margin, how much of the sheet*. Every
    value is raw and additive — ``check_page.ok`` still reads the hard violations
    only, and a measured extent is never a statement that the picture is good.
    """
    audit = _spatial_audit(drawn, frames)
    modules = {module.id: module for module in presentation_spec.modules}
    metrics: dict[str, float] = {}
    reasons: dict[str, list[str]] = {}

    # -- page_spatial_audit: one line per island, then the page-level leftovers.
    measured = [name for name in sorted(frames) if audit.local.get(name)]
    metrics["page_spatial_audit"] = float(len(measured))
    lines: list[str] = []
    for name in sorted(frames):
        module = modules.get(name)
        role = module.role if module is not None and module.role else "(unstated)"
        parts = ", ".join(sorted(module.parts)) if module is not None else ""
        held = audit.local.get(name, ())
        extent = audit.bounds.get(name)
        lines.append(
            f"module {name!r}: role={role}, parts=[{parts}], stated frame "
            f"{_box_text(frames[name])}, final drawing bounds "
            + (_box_text(extent) if extent is not None else "UNMEASURED")
            + f", {len(held)} local object(s)"
        )
    if not frames:
        lines.append(
            "no module frame on the page, so there is no island to audit"
        )
    for reason, names in sorted(audit.unassigned.items()):
        ordered = sorted(names)
        lines.append(
            f"page-level: {len(ordered)} object(s) {reason}: "
            + ", ".join(ordered)
        )
    reasons["page_spatial_audit"] = lines

    # -- page_min_drawing_gap: the closest two islands' local drawings.
    nearest = _nearest_island_pair(audit, measured)
    if nearest is None:
        metrics["page_min_drawing_gap"] = UNMEASURED
        empty = [name for name in sorted(frames) if not audit.local.get(name)]
        note = (
            "no pair of islands has a measurable local drawing, so the value is "
            f"UNMEASURED (not 0): {len(measured)} of {len(frames)} module(s) hold at "
            "least one object whole"
        )
        if empty:
            note += (
                "; the module(s) holding nothing whole: " + ", ".join(empty)
            )
        reasons["page_min_drawing_gap"] = [note]
    else:
        distance, left, right, left_object, right_object = nearest
        metrics["page_min_drawing_gap"] = distance
        reasons["page_min_drawing_gap"] = [
            f"nearest island pair: {left} to {right}; nearest local objects "
            f"{left_object} and {right_object}; {distance:g} units apart — the exact "
            "object-to-object distance, which is not the frame gap "
            "page_min_module_gap reports"
        ]

    # -- page_min_frame_margin: the stated frames against the sheet.
    if page_box is None or not frames:
        metrics["page_min_frame_margin"] = UNMEASURED
        reasons["page_min_frame_margin"] = [
            "no page box on the document, so no frame margin can be measured"
            if page_box is None
            else "no module frame on the page, so there is no frame margin to measure"
        ]
    else:
        extent = _frame_bounds(frames.values())
        margins = _page_margins(extent, page_box)
        limiting = min(_PAGE_SIDES, key=lambda side: margins[side])
        metrics["page_min_frame_margin"] = margins[limiting]
        reasons["page_min_frame_margin"] = [
            f"frame bounds {_box_text(extent)} on page {_box_text(page_box)}: "
            + ", ".join(f"{side} {margins[side]:g}" for side in _PAGE_SIDES)
            + f" — the {limiting} side is the smallest at {margins[limiting]:g} units"
            + (" (negative: the frames leave the page)" if margins[limiting] < 0.0 else "")
        ]

    # -- page_min_drawing_margin: every final object against the sheet.
    if page_box is None or not audit.objects:
        metrics["page_min_drawing_margin"] = UNMEASURED
        reasons["page_min_drawing_margin"] = [
            "no page box on the document, so no drawing margin can be measured"
            if page_box is None
            else "the page draws no object, so there is no drawing margin to measure"
        ]
    else:
        extent = _frame_bounds(item.bounds for item in audit.objects)
        margins = _page_margins(extent, page_box)
        limiting = min(_PAGE_SIDES, key=lambda side: margins[side])
        metrics["page_min_drawing_margin"] = margins[limiting]
        reasons["page_min_drawing_margin"] = [
            f"all {len(audit.objects)} drawn object(s) — bodies, pin tips, every text "
            f"and flag row, wire vertices — lie in {_box_text(extent)}: "
            + ", ".join(f"{side} {margins[side]:g}" for side in _PAGE_SIDES)
            + f" — the {limiting} side is the smallest at {margins[limiting]:g} units"
            + (" (negative: an object leaves the page)" if margins[limiting] < 0.0 else "")
        ]

    # -- the two utilizations: bounding extents over the sheet, never ink coverage.
    page_area = None if page_box is None else _extent_area(page_box)
    frame_extent = _frame_bounds(frames.values()) if frames else None
    drawing_extent = (
        _frame_bounds(item.bounds for item in audit.objects) if audit.objects else None
    )
    usable = page_area is not None and page_area > 0.0

    frame_area = None if frame_extent is None else _extent_area(frame_extent)
    if frame_area is None or not usable:
        metrics["page_frame_utilization"] = UNMEASURED
        reasons["page_frame_utilization"] = [
            "no page box, so the frame extent has nothing to be a share of"
            if not usable
            else "no module frame on the page, so no frame extent can be measured"
        ]
    else:
        metrics["page_frame_utilization"] = frame_area / page_area
        reasons["page_frame_utilization"] = [
            f"frame bounds {frame_extent[2] - frame_extent[0]:g} x "
            f"{frame_extent[3] - frame_extent[1]:g} = {frame_area:g} units^2 / page "
            f"{page_box[2] - page_box[0]:g} x {page_box[3] - page_box[1]:g} = "
            f"{page_area:g} units^2 = {metrics['page_frame_utilization']:g} — "
            "frame-bounds utilization, NOT true occupied area or ink coverage: the "
            "bounding rectangle includes gaps between modules; no gate reads this value"
        ]

    drawing_area = None if drawing_extent is None else _extent_area(drawing_extent)
    if drawing_area is None or not usable:
        metrics["page_drawing_utilization"] = UNMEASURED
        reasons["page_drawing_utilization"] = [
            "no page box, so the drawing extent has nothing to be a share of"
            if not usable
            else "the page draws no object, so no drawing extent can be measured"
        ]
    else:
        metrics["page_drawing_utilization"] = drawing_area / page_area
        reasons["page_drawing_utilization"] = [
            f"drawing bounds {drawing_extent[2] - drawing_extent[0]:g} x "
            f"{drawing_extent[3] - drawing_extent[1]:g} = {drawing_area:g} units^2 / "
            f"page {page_box[2] - page_box[0]:g} x {page_box[3] - page_box[1]:g} = "
            f"{page_area:g} units^2 = {metrics['page_drawing_utilization']:g} — "
            "bounding-extent utilization, NOT ink coverage: a page that scatters a "
            "few objects across the sheet scores the same as one packed with them"
        ]
    return metrics, reasons


# ------------------------------------------------- 4c. a wire through a flag


def _point_segment_gap(
    point: tuple[float, float],
    start: tuple[float, float],
    end: tuple[float, float],
) -> float:
    """Distance from a point to one straight run (0 when it lies on it)."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    length2 = dx * dx + dy * dy
    if length2 <= TOL * TOL:
        return math.hypot(point[0] - start[0], point[1] - start[1])
    t = ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length2
    t = min(1.0, max(0.0, t))
    return math.hypot(point[0] - (start[0] + t * dx), point[1] - (start[1] + t * dy))


def _edge_box_gap(
    start: tuple[float, float], end: tuple[float, float], box: Box
) -> float:
    """Distance between one straight run and a box, 0 when they meet."""
    if _clip_to_box(start, end, box) is not None:
        return 0.0
    corners = (
        (box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3]),
    )
    best = min(_point_segment_gap(corner, start, end) for corner in corners)
    for index in range(4):
        a, b = corners[index], corners[(index + 1) % 4]
        best = min(best, _point_segment_gap(start, a, b), _point_segment_gap(end, a, b))
    return best


def _polyline_box_gap(points: Sequence[tuple[float, float]], box: Box) -> float:
    """How far a whole run stays from a box: the worst of its sub-edges."""
    if not points:
        return 0.0
    if len(points) == 1:
        return _edge_box_gap(points[0], points[0], box)
    return min(_edge_box_gap(start, end, box) for start, end in _edges(points))


def _polyline_box_nearest(
    points: Sequence[tuple[float, float]], box: Box
) -> tuple[float, tuple[float, float]]:
    """The run's smallest gap to `box` and a point on that sub-edge."""
    if not points:
        return 0.0, (box[0], box[1])
    edges = _edges(list(points)) or [(points[0], points[0])]
    best: tuple[float, tuple[float, float]] | None = None
    for start, end in edges:
        gap = _edge_box_gap(start, end, box)
        if best is None or gap < best[0]:
            best = (gap, ((start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0))
    return best if best is not None else (0.0, (box[0], box[1]))


_FLAG_KNOWN_OWN_NET = object()


def _flag_owns_run(net: str, wire_net: object) -> bool:
    """An actual segment needs a name; only known-own callers omit it."""
    return wire_net is _FLAG_KNOWN_OWN_NET or (
        isinstance(wire_net, str) and bool(wire_net) and wire_net == net
    )


def _flag_anchor_conflict(
    net: str, anchor: tuple[float, float],
    points: Sequence[tuple[float, float]], wire_net: object,
) -> bool:
    """A foreign terminal contact is electrical, not a glyph clearance issue."""
    return not _flag_owns_run(net, wire_net) and _on_polyline(anchor, points)


def _flag_lead_exempt(
    net: str,
    anchor: tuple[float, float],
    points: Sequence[tuple[float, float]],
    glyph: Box,
    clearance: float = FLAG_BODY_CLEARANCE,
    *,
    wire_net: object = _FLAG_KNOWN_OWN_NET,
) -> bool:
    """Is this run the flag's **own lead** leaving the anchor into open space?

    The one exemption of this check, and it is narrow on purpose: an actual
    conductor must state its own `wire_net` and it must equal the flag's non-empty
    net exactly.  The four-argument legacy form belongs only to a caller that
    already knows the run is the flag's own; an explicit empty/unknown name is
    not that form.  An endpoint must lie exactly on the anchor, the first step
    must leave the box through an outward boundary **and** still point away
    from the glyph's centre (the old centre-dot condition; an eccentric glyph
    cannot trade it for a boundary exit alone), and the rest of the run must
    stay at least `clearance` from the box. A run that heads outward and then
    comes back along the artwork fails the last clause and is reported like any
    other conductor; a trunk that merely passes near the anchor is not an
    endpoint there and is reported too.
    """
    if not net or not _flag_owns_run(net, wire_net) or not points:
        return False
    points = list(points)
    if len(points) < 2:
        return False
    if _same_point(points[0], anchor):
        rest, step = points[1:], (points[0], points[1])
    elif _same_point(points[-1], anchor):
        rest, step = points[:-1], (points[-1], points[-2])
    else:
        return False
    heading = (step[1][0] - step[0][0], step[1][1] - step[0][1])
    if abs(heading[0]) <= TOL and abs(heading[1]) <= TOL:
        return False
    x0, y0, x2, y2 = glyph
    if (
        x0 + TOL < anchor[0] < x2 - TOL
        and y0 + TOL < anchor[1] < y2 - TOL
    ):
        return False
    centre = ((x0 + x2) / 2.0, (y0 + y2) / 2.0)
    if (
        (anchor[0] - centre[0]) * heading[0]
        + (anchor[1] - centre[1]) * heading[1]
        <= 0.0
    ):
        return False
    leaves_box = False
    if anchor[0] <= x0 + TOL:
        leaves_box = leaves_box or heading[0] < -TOL
    elif anchor[0] >= x2 - TOL:
        leaves_box = leaves_box or heading[0] > TOL
    if anchor[1] <= y0 + TOL:
        leaves_box = leaves_box or heading[1] < -TOL
    elif anchor[1] >= y2 - TOL:
        leaves_box = leaves_box or heading[1] > TOL
    if not leaves_box:
        return False
    return _polyline_box_gap(rest, glyph) >= clearance


def _flag_body_offence(
    net: str,
    anchor: tuple[float, float],
    points: Sequence[tuple[float, float]],
    glyph: Box,
    clearance: float = FLAG_BODY_CLEARANCE,
    *,
    wire_net: object = _FLAG_KNOWN_OWN_NET,
) -> tuple[float, tuple[float, float]] | None:
    """The gap and a contact point when a run is too close to a flag, else None.

    The **single** decision this batch adds: `_check_flag_body_on_wire` reports
    it and `pagecompiler` both detects collisions and re-checks a candidate move
    with it, so a page can never be clear for the compiler and colliding for the
    gate.  Callers holding an actual segment pass its `wire_net`; omitting that
    keyword keeps the old four-argument meaning, a run already known to be the
    flag's own.  An explicit `None` or empty string is an unnamed run and never
    earns the exemption.  A foreign or unnamed run that occupies the anchor —
    endpoint or span, measured with `_on_polyline` — is an offence even when
    its glyph gap is at least `clearance`, so a pin-less bar anchored far from
    its artwork cannot be occupied by another net.
    """
    if _flag_lead_exempt(
        net, anchor, points, glyph, clearance, wire_net=wire_net,
    ):
        return None
    gap, near = _polyline_box_nearest(points, glyph)
    if gap < clearance or _flag_anchor_conflict(net, anchor, points, wire_net):
        return gap, near
    return None


def _check_flag_body_on_wire(
    layout_plan: LayoutPlan,
    profile_map: Mapping[str, SymbolProfile],
) -> list[HardViolation]:
    """Constraint 4c: no wire may be drawn **through a flag's own glyph** (053W).

    A flag is the one symbol whose whole meaning is its artwork: the reader takes
    `GND` from the bars, and a conductor printed across them reads as that
    conductor's net. 岳 saw it on a landed page every gate called clean (P20: the
    GND glyph pressed into the RXD / +5V wires), which is the class this check
    exists for.

    The ruler is the glyph box `core.symbolprofile.flag_glyph_box` measures —
    the one the compiler reserves, the page frames cover and the SVG preview
    draws — measured as **clear space**, not as a strict interior crossing. 岳
    rejected the first cut of this check for exactly that: on P20 the GND glyph's
    outline was pressed against a wire, every gate said "0 crossings", and the
    landed page showed a conductor through the flag. At the host's stroke width
    the outline is where the reader sees the wire. So a run has to keep
    :data:`FLAG_BODY_CLEARANCE` units from the glyph, and the violation reports
    the gap it actually leaves:

    * a **lead** that leaves the anchor away from the glyph is exempt — it is the
      flag's own connection, same net, with an endpoint on the anchor, and 5
      units of it are by construction beside the box it serves; the rest of that
      run must still stay a full clearance from the glyph;
    * a wire along an edge, a corner touch, or a run 2 units off the box is
      **reported** with the gap it leaves;
    * a flag whose profile or body is unknown is **left out**, not treated as a
      zero-area box: an unmeasurable glyph is not a measured clean one
      (:func:`_flag_glyph_box` makes the same choice for the text half).

    The flag's **own** trunk is not exempt. `drawcompiler._flag_room` already
    refuses to thread a flag's glyph with a conductor of the flag's own net, and
    a reader cannot tell the two nets apart on the page: reported with both nets
    so a gate can point at the drawing, not at the reader.
    """
    out: list[HardViolation] = []
    for index, symbol in enumerate(layout_plan.power_symbols):
        glyph = _flag_glyph_box(profile_map, symbol)
        if glyph is None:
            continue
        anchor = (symbol.x, symbol.y)
        for wire_index, segment in enumerate(layout_plan.segments):
            offence = _flag_body_offence(
                symbol.net, anchor, list(segment.points), glyph,
                wire_net=segment.net,
            )
            if offence is None:
                continue
            gap, hit = offence
            own = _flag_owns_run(symbol.net, segment.net)
            if gap >= FLAG_BODY_CLEARANCE:  # only a foreign anchor can fail here
                evidence = (
                    f"segments[{wire_index}] (net {segment.net or 'unnamed'}) "
                    f"occupies the anchor ({anchor[0]:g}, {anchor[1]:g}) of the "
                    f"{symbol.net or 'unnamed'} flag powerSymbols[{index}] "
                    f"({symbol.symbol_ref}, rotation {symbol.rotation:g}, box "
                    f"{_box_text(glyph)}) — a foreign or unnamed conductor "
                    "connected at the flag's terminal; the run stays "
                    f"{gap:g} units from the glyph (outside the "
                    f"{FLAG_BODY_CLEARANCE:g}-unit clearance), but only the "
                    "flag's own outward lead may occupy its anchor"
                )
            else:
                evidence = (
                    f"segments[{wire_index}] (net {segment.net or 'unnamed'}) "
                    f"passes {gap:g} units from the glyph of the "
                    f"{symbol.net or 'unnamed'} flag powerSymbols[{index}] "
                    f"({symbol.symbol_ref}, rotation {symbol.rotation:g}, box "
                    f"{_box_text(glyph)}) near ({hit[0]:g}, {hit[1]:g}) — "
                    f"inside the {FLAG_BODY_CLEARANCE:g}-unit clearance a "
                    "flag's artwork needs, which is what the reader sees as a "
                    "conductor across it"
                    + (
                        "; this is the flag's own net, which `_flag_room` "
                        "already refuses to thread"
                        if own else ""
                    )
                )
            out.append(HardViolation(
                KIND_FLAG_BODY_ON_WIRE,
                (f"powerSymbols[{index}]", f"segments[{wire_index}]"),
                evidence,
            ))
    return out
