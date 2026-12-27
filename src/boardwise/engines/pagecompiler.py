"""The page compiler: several modules in, one placed page out (056 sec.2).

The layer above 053's single-drawing compiler, and the offline half of 052 route
stage D. Where `engines/drawcompiler.py` turns *one* circuit and *one* grammar
into a drawing, this module takes the same two documents with a **module split**
and produces a **page**: every module compiled on its own, the resulting frames
placed in a reading order, and the nets the modules share connected across their
boundaries.

The data flow, in the order it runs (056 sec.6 asks for this picture):

    CircuitSpec + PresentationSpec (modules, flow, page box)
      -> 1. the page's own reference checks   (a part in no module, a flow edge
                                              naming no module, a cyclic flow …)
      -> 2. per module: the module-local view of both documents
      -> 3. per module: drawcompiler.compile()      <-- the single-module path,
                                                         *called*, never forked
      -> 4. per variant: ports  (how each module states each shared net)
      -> 5. per variant: frames (each module's extent, a rigid body)
      -> 6. per variant: placement (flow-respecting order, grid shape, gaps)
      -> 7. per variant: the merged drawing (names only — a page has no
                             cross-module wire; 700AN refuses the `mainPath`
                             mark as an input before any geometry)
      -> 8. per variant: the gate — readability.check on the merged drawing and
                              readability.check_page on the page
      -> 9. layered ranking, then the first `max_candidates` (8 by default)
              geometry-distinct pages, best first

**Four decisions worth stating** (each of them is a place where the obvious
alternative is worse):

* **The module compile is a call.** Each module is compiled by handing
  `drawcompiler.compile` a *module-local view* of the two documents: the circuit
  restricted to the module's parts (a shared net keeps its id and class and keeps
  the members that are inside), and a presentation with exactly one module, the
  module's own grammar and the module's own side preferences. Nothing in the
  single-module pipeline is special-cased for a page, and the module's own
  `CompileResult` is kept in the answer (`PageCompileResult.modules`) so a reader
  can see what each group's drawing was and what it cost.
* **A module's frame is a rigid body, and the page's placement moves it.** A
  module is compiled *without* a page (`page_box=None`), so its drawing defines
  its own frame; the page then translates the whole thing onto its slot. That is
  what makes "the module gap is a page constant" checkable, and it is why a lock
  inside a module is honoured *inside that module* (the page translates the lock
  with the module rather than pretending the engineer placed a part on a page
  that did not exist when the lock was written — 057 owns page-level locks).
* **The page's own expression rule is decided per net, and it rewrites the module
  drawings where it has to.** The join between two modules happens by *name* in
  an editor whose netlist is project-level (054 C7, measured). So for every net
  that spans modules the page states it the same way everywhere: a label at each
  end or a flag at each end — and nothing else. A page never draws a conductor
  between two islands ("跨岛 0 导线，只凭标签/旗标，没有例外": `docs/
  schematic-style-spec.md` S-15, `docs/multi-island-design.md` sec.7), so a
  page-level `flow[].mainPath` mark is refused **as an input**, before any
  geometry is placed (700AN); the old whole-wire exception and its
  `main_path_wire` path are gone. A module that already drew a flag (or a label)
  for that net has it *replaced*, not duplicated: two modules naming one net in
  different ways is a drawing whose reader cannot tell whether the two are one
  connection at all, and `readability.check_page` refuses it. `mainPaths[]` (the
  intra-island chain) is a different field and is untouched.
* **No arrangement is invented.** Candidates are grid shapes over orders that
  respect the presentation's flow (a topological order derived deterministically,
  name order when no flow is stated), each module using its own ranked best
  drawing and, on the second generation, its runner-up. Frames are placed on the
  compilation lattice, aligned to the page's top-left corner; the flow is a soft
  reading aid, and an arrangement that fights it loses on the ranking rather than
  being refused. A document that states ``pageArrangement.strategy='compact'``
  (548D3X) asks for the frames to be **packed** instead: those variants are tried
  first, :mod:`boardwise.engines.pagepacking` computes the origins from the real
  frames, the ports are rebuilt from the placement they got until the two agree,
  and the grid variants stay in the list as the fallback. A document that states
  nothing new is placed exactly as it was.

**The four failure categories** are 053 sec.4's vocabulary, read at page scale,
and a page-level failure names the module it belongs to:

=========================  ==================================================
``facts-missing``          a flow edge or a module names something the circuit
                           does not have, a module states no grammar, a part has
                           no profile
``circuit-invalid``        a module's own connections contradict its grammar —
                           reported against **that module**, and the modules that
                           are fine are not blamed for it
``layout-unsat``           the page geometry cannot be produced: a shared net's
                           ports are not on one lattice, a frame cannot be placed
``presentation-poor``      the intent cannot be honoured: the page is smaller than
                           the smallest arrangement (measured, with the size it
                           needed), a keep-out sits on a module, a `mainPath`
                           edge between two modules, a part in no module or in two
=========================  ==================================================

Every refusal carries a measured number and an action that changes the answer —
a page that does not fit says what it needed, a keep-out conflict names the box,
a `mainPath` edge names the edge and the two ways to resolve it. None of them
says "no solution".

**Guards** (the same list 053 sec.7 fixes for the module compiler): offline only
— no bridge, no connector, no editor, no rules; no total score anywhere (the
layers of :func:`page_layered_key` are compared in order and never summed); no
scenario-specific constant (the tile grid, the gaps and the thresholds are
budget constants); and no CLI action, bridge action or user-visible document —
this is an internal engine and its preview is a file an operator opens.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from boardwise.core.circuitspec import (
    CircuitSpec,
    SpecNet,
    SpecNoConnect,
    SpecOpenInterface,
)
from boardwise.core.islands import LayoutIsland
from boardwise.core.layoutplan import (
    LayoutEvidence,
    LayoutLabel,
    LayoutPart,
    LayoutPlan,
    LayoutPowerSymbol,
    LayoutSegment,
    LayoutSource,
    LayoutText,
    TEXT_MODE_NATIVE,
    TEXT_MODE_NATIVE_HIDDEN,
)
from boardwise.core.pagelayoutplan import (
    PAGE_PORT_FLAG,
    PAGE_PORT_LABEL,
    PAGE_PORT_WIRE,
    PageLayoutPlan,
    PageModule,
    PagePort,
)
from boardwise.core.presentationspec import (
    DEFAULT_SIDE_PREFERENCES,
    DirectWiringObligation,
    FlagShareGroups,
    FlowEdge,
    LocalLabelObligation,
    PanelBranch,
    PanelGroup,
    PresentationModule,
    PresentationPath,
    PresentationSpec,
    ServiceGroup,
    TEXT_PLACEMENT_NATIVE,
    UserLock,
    main_path_wire,
)
from boardwise.core.symbolprofile import (
    FLAG_GLYPH_KIND_GND,
    Box,
    SymbolPose,
    SymbolProfile,
    check_box,
    flag_glyph_box,
    flag_glyph_kind,
    pose_box,
)
from boardwise.core.textmetrics import flag_name_box
from boardwise.core.geometry import transform_point

from . import drawcompiler, pagepacking, readability
from .grammar.base import (
    FAILURE_FACTS_MISSING,
    FAILURE_LAYOUT_UNSAT,
    FAILURE_PRESENTATION_POOR,
    GrammarFailure,
)

__all__ = [
    "FRAME_PADDING",
    "GAP_LADDER",
    "KIND_PACKING_LOCKED",
    "KIND_PACKING_NO_FIXED_POINT",
    "KIND_PACKING_OSCILLATION",
    "KIND_PACKING_REJECTED",
    "KIND_PACKING_TRUNCATED",
    "KIND_PACKING_UNSAT",
    "KIND_PAGE_LOCK_CONFLICT",
    "KIND_PAGE_LOCK_CONTRADICTION",
    "MAX_COMPACT_REPLAY",
    "PAGE_COMPILER_NAME",
    "PageCandidate",
    "PageCompileBudget",
    "PageCompileResult",
    "PageRejection",
    "compile_page",
    "page_layered_key",
    "page_presentation_view",
    "wants_page",
]

#: What a caller writes into the page's notes and its evidence. The compiler is
#: the page's author; the *checker* names stay what they are
#: (`readability.CHECKER_NAME`, `readability.PAGE_CHECKER_NAME`).
PAGE_COMPILER_NAME = "boardwise-pagecompiler/1"

#: Clear space between the arrangement and the page's edge — the same constant the
#: module compiler uses for its own anchoring, because "inside the sheet" has to
#: mean one thing.
PAGE_MARGIN = drawcompiler.PAGE_MARGIN

#: The clear space two module frames must keep. Taken from the checker
#: (`readability.PAGE_MODULE_GAP`) rather than re-stated, so the number the page
#: places with and the number the page domain refuses with cannot drift.
MODULE_GAP = readability.PAGE_MODULE_GAP

#: How far a module's frame reaches beyond its own drawing. A frame is a rigid
#: body and the page keeps bodies apart; this is the room its own annotation
#: allowance is measured with, so a neighbouring module's flag stem or label box
#: does not land on it. It is a budget constant, not a magic number, and it
#: enters the page document as part of the stated frame.
FRAME_PADDING = 20.0

#: The radius of the box put around a foreign pin tip, label anchor or flag
#: anchor, so a wire step cannot slip *between* two lattice nodes and land on one.
BLOCKED_POINT_RADIUS = 1.0

#: How far past the two modules a page wire's search may look. A corridor rather
#: than the whole sheet: a wire between two modules stays in their neighbourhood,
#: and a search over every lattice node of an A4 page spends its time proving that
#: a route does not exist.
PAGE_SEARCH_MARGIN = 60.0

#: The gap ladder: multipliers of :data:`MODULE_GAP` the placement is tried at, so
#: a crowded page can be given more room without ever squeezing text (the same
#: idea as the module compiler's spacing ladder).
GAP_LADDER: tuple[float, ...] = (1.0, 1.6)

#: The two page-lock refusals (057 sec.3). Page-compiler kinds, not checker
#: kinds: a lock that cannot be honoured is decided while the frames are being
#: placed, before there is a page for `readability.check_page` to read — and the
#: nine's own `user-lock-violated` still re-checks every honoured lock on the
#: merged drawing, independently.
#:
#: ``page-lock-contradiction`` — two page locks in one module ask for two
#: different module origins (the module's own drawing puts the two parts at a
#: distance the two lock points do not have).
#: ``page-lock-conflict`` — the origin a lock derives puts the module's frame off
#: the page, on a keep-out, on another locked module, or leaves the unlocked
#: modules no room.
KIND_PAGE_LOCK_CONTRADICTION = "page-lock-contradiction"
KIND_PAGE_LOCK_CONFLICT = "page-lock-conflict"

#: The compact-arrangement refusals (548D3X §30C). The packer's three answers are
#: kept apart on purpose: ``unsat`` is "this discrete corner space has no packing",
#: ``truncated`` is "the search budget ran out before the space was exhausted", and
#: ``rejected`` is "the packer refused its own input". A caller that read all three
#: as "does not fit" would enlarge a page that was never proven too small.
KIND_PACKING_UNSAT = "packing-unsat"
KIND_PACKING_TRUNCATED = "packing-truncated"
KIND_PACKING_REJECTED = "packing-rejected"
#: A compact page whose ports change the frames they are derived from, so that the
#: replay returns to an earlier answer instead of settling. Named, never delivered
#: from one of the two states — the two states state different drawings of one net.
KIND_PACKING_OSCILLATION = "packing-port-oscillation"
KIND_PACKING_NO_FIXED_POINT = "packing-port-replay-exhausted"
#: A compact page that also states a page lock. The packer computes every origin
#: from the frames it places, so there is no stated origin for a lock to keep.
KIND_PACKING_LOCKED = "packing-page-lock"

#: How many times a compact page may rebuild its ports from its own packed frames
#: before the replay is declared non-convergent. Each round is one build + one
#: packing; four rounds is far more than the two a page needs to settle (the
#: direction of a port is derived from frames whose size it barely changes), and
#: the bound is what makes the search finite.
MAX_COMPACT_REPLAY = 4


def wants_page(presentation_spec: PresentationSpec) -> bool:
    """Does this presentation ask for a *page* rather than a single drawing?

    057 sec.1's rule ("PresentationSpec 有 modules[] 即走页级"), read so that the
    single-module documents that exist keep their path: 053/054's specs group
    their parts into **one** module and have always been compiled as one
    drawing (the divider fixture 054 lands is exactly that). What only a page can
    mean is: two or more modules, a module-level ``flow``, a module that states
    its own grammar, or a lock measured on the page. Any one of them routes the
    document to :func:`compile_page`; none of them keeps it on
    `drawcompiler.compile`, whose output is then byte-for-byte what it was.

    700Q adds one exception, and only one shape: a **single-group** archipelago
    (536 reading) with no flow and no page lock. Its islands are child pictures
    *inside* one group, which is exactly what ``drawcompiler``'s single-group
    island path draws; a module-level ``grammar_ref`` there is the grammar of
    that group's drawing, not a request for a sheet of several groups. So the
    grammar trigger does not apply and the drawing keeps the island path. Every
    other archipelago statement — two or more modules, a flow, a page lock —
    still answers ``True`` and is refused by :func:`compile_page` by name: those
    are page-level constraints, and dropping them into one drawing would lose
    them silently.
    """
    single_group_island = (
        presentation_spec.is_archipelago
        and len(presentation_spec.modules) == 1
        and not presentation_spec.flow
        and not presentation_spec.page_locks()
    )
    if single_group_island:
        return False
    return (
        len(presentation_spec.modules) >= 2
        or bool(presentation_spec.flow)
        or any(module.grammar_ref for module in presentation_spec.modules)
        or bool(presentation_spec.page_locks())
    )


class PageCompileError(ValueError):
    """The page compiler was called wrongly — a programming error, not bad input.

    Input problems never raise: they come back as a
    :class:`PageCompileResult` whose `failures` carry one of 053 sec.4's four
    categories with a reason and an action.
    """


@dataclass
class PageCompileBudget:
    """What the page may use, and how hard it may try.

    ``page_box`` is the sheet the page must fit in. Unlike the module compiler it
    is **required**: a page-level compile is a statement about a sheet (the
    placements, the gaps and the keep-outs are all absolute), and a page without
    one would have nothing to be outside of.

    ``module_budget`` is the budget every module compile runs under. Its
    ``page_box`` and ``keepouts`` are *overridden* to "no page, no keep-outs": a
    module's drawing defines its own frame, and the page's keep-outs are the page
    layer's business (the module compiler would clip its search to a region the
    page has not placed it in yet).
    """

    page_box: Box | None = None
    keepouts: tuple[Box, ...] = ()
    grid: float = drawcompiler.GRID
    min_candidates: int = 3
    max_candidates: int = 8
    #: How many (order, grid shape, ladder rung, module-generation) variants the
    #: finite search builds. The variants are generated in a fixed order, so two
    #: runs of one input search the same points in the same sequence.
    max_variants: int = 24
    module_gap: float = MODULE_GAP
    frame_padding: float = FRAME_PADDING
    gap_ladder: tuple[float, ...] = GAP_LADDER
    module_budget: drawcompiler.CompileBudget = field(
        default_factory=drawcompiler.CompileBudget
    )
    #: 057 sec.2: may the arrangement be *moved* off the keep-outs, as a rigid
    #: body, when its anchored position lands on one? Off by default, and the
    #: default is 056's contract: a keep-out is a reserved region the anchored
    #: arrangement must not touch (056 scene 6 refuses exactly that). A page drawn
    #: onto a sheet that already holds a drawing is the other reading: the
    #: keep-outs are the census of what is there (`drawapply.census_keepouts`),
    #: and the new drawing belongs in the room that is left — so `draw plan` on a
    #: live page turns this on. Nothing is squeezed either way: the frames, gaps
    #: and texts stay what they are, only the arrangement's translation changes.
    relocate_around_keepouts: bool = False
    #: 680: is this page a **real sheet**? A page that is a synthetic test paper
    #: (548d's measured 606x566 fixture, or a scene whose page box is a canvas
    #: rather than a delivery sheet) has no title block to reserve: the table is a
    #: property of a *sheet*, and a paper nobody prints does not carry one.
    #: ``True`` (the default) is 648/637A-01's behaviour, byte for byte: the block
    #: is derived from ``page_box``, it is a keep-out the packer and the gate read,
    #: and a page too small to hold it is refused before any module is compiled.
    #: ``False`` says "this call is not drawing a sheet": no derivation, no
    #: keep-out, no early refusal — and, because an exemption nobody can see is
    #: the thing this batch exists to prevent, the compile says so by name in
    #: ``result.notes``. It exempts **this call only**; it does not relax S-01 for
    #: a page drawn onto a real sheet (the default stays ``True``).
    title_block_required: bool = True
    #: 687: the packing search's two bounds, forwarded verbatim to
    #: :func:`pagepacking.pack_frames`. ``None`` (the default) forwards
    #: **nothing** — the packer's own defaults apply (``DEFAULT_MAX_NODES``,
    #: ``DEFAULT_TIME_BUDGET_S``) — so a caller that states neither gets exactly
    #: the page 686 shipped, byte for byte. Stating a number is how a page-level
    #: compile asks for a bound; the packer's own answer then says *which* bound
    #: stopped it, and :func:`_packing_failure` quotes that answer instead of
    #: naming a node budget the page layer never set.
    packing_max_nodes: int | None = None
    packing_time_budget_s: float | None = None


@dataclass
class PageRejection:
    """A variant that lost — so "why is there no page" stays answerable."""

    variant: str
    reason: str
    failure: GrammarFailure | None = None
    violations: list[str] = field(default_factory=list)
    #: The area this variant needed, when the reason was "it does not fit" —
    #: carried structurally so the refusal can report the *smallest* measured
    #: need rather than whichever variant happened to be tried first.
    need: tuple[float, float] | None = None
    #: The page-domain violation kind that caused the refusal, when one did. The
    #: two kinds a caller can act on (a keep-out on a module, a `mainPath` edge
    #: that cannot be a wire) are reported ahead of a generic geometry refusal,
    #: and this is how the no-candidate answer tells them apart.
    kind: str = ""


@dataclass
class PageCandidate:
    """One legal page, with the numbers the ranking was made from."""

    page: PageLayoutPlan
    metrics: dict[str, float]
    reasons: dict[str, list[str]]
    key: tuple[Any, ...]
    findings: list[str] = field(default_factory=list)

    def describe_key(self) -> str:
        """``legality=0, findings=0, backflow=0, …`` — the layers, in order."""
        names = (
            "legality", "findings", "backflow", "crossings", "bends",
            "cross_wire_length", "area",
        )
        return ", ".join(f"{name}={value:g}" for name, value in zip(names, self.key))


@dataclass
class PageCompileResult:
    """The compiler's whole answer: pages, refusals, and what each module cost.

    ``pages`` is what a caller draws or lands: 1 to ``budget.max_candidates``
    (8 by default) geometry-distinct pages, best first. ``ranked`` keeps every
    page that passed the gate and ``pages`` is that list's first
    ``max_candidates``, so a short list means the gate refused variants or two
    arrangements drew the same page — there is no promised minimum, and the
    twenty-four offline scenarios measure 3, 4, 5, 6 and 8 (056's own shapes
    reach the ceiling, 057's two reach four). Zero pages is a refusal that names
    its category and action, never an empty success;
    ``failures`` is why there is none, in 053 sec.4's categories, each
    naming the module it belongs to where one does; ``rejected`` is the audit
    trail of the variants that were built and lost; and ``modules`` keeps every
    module's own `CompileResult`, because "which group is the problem" is the
    first question a page-level refusal raises.
    """

    pages: list[PageLayoutPlan] = field(default_factory=list)
    ranked: list[PageCandidate] = field(default_factory=list)
    failures: list[GrammarFailure] = field(default_factory=list)
    rejected: list[PageRejection] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    modules: dict[str, drawcompiler.CompileResult] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        """At least one legal page came out."""
        return bool(self.pages)

    def best(self) -> PageLayoutPlan | None:
        return self.pages[0] if self.pages else None

    def categories(self) -> list[str]:
        """The distinct failure categories, in 053 sec.4's order."""
        order = ("facts-missing", "circuit-invalid", "layout-unsat",
                 "presentation-poor")
        found = {item.category for item in self.failures}
        return [name for name in order if name in found]

    def render_failures(self) -> str:
        """One line per failure: ``[category] detail — try: action``."""
        lines = []
        for item in self.failures:
            line = f"[{item.category}] {item.subject}: {item.detail}"
            if item.action:
                line += f" — try: {item.action}"
            lines.append(line)
        return "\n".join(lines)


def page_layered_key(
    legality: int,
    findings: int,
    backflow: float,
    crossings: float,
    bends: float,
    cross_wire_length: float,
    compactness: float,
) -> tuple[int, int, float, float, float, float, float]:
    """The page ranking key: four layers, compared in order and never summed.

    052 sec.6 and 053 sec.7 forbid a total, and the page adds two metrics that
    have to land in the right layer rather than in a score:

    1. **legality** — the page domain's hard violations (0 for a candidate, kept
       in the key so the layer exists rather than being implicit);
    2. **circuit expression** — how well the page reads as the circuit's flow: the
       modules' grammar findings, then the **backflow length** (how far the
       connections run against the page's reading direction). A drawing whose
       signal walks backwards costs readability, but it is still a drawing of the
       right circuit, so it may not be bought back by a shorter wire *nor* allowed
       to outrank a broken relation;
    3. **readability** — crossings, bends, then the length of the wires that cross
       a module boundary;
    4. **compactness** — the area the module frames occupy.

    A layer whose metric was not measured must not be won: the key is compared
    ascending, so a caller hands in the **worst** value for "there is no value".
    `readability.UNMEASURED` is a negative number and would read as the smallest
    area of all, ranking an unmeasured page first — the caller's job is
    :func:`_rankable`, which is where that sentinel is kept out of the key.

    The label/line consistency of 056 sec.3 is **not** here: a page that mixes a
    wire with a name for one net is a hard violation, not a soft metric, because
    it is ambiguous rather than merely ugly.
    """
    return (
        int(legality),
        int(findings),
        float(backflow),
        float(crossings),
        float(bends),
        float(cross_wire_length),
        float(compactness),
    )


def _as_float(value: float, label: str) -> float:
    """``float(value)``, with the one failure this contract must never raise.

    631B-01, in 645's own numbers: ``10**400`` is a legal Python ``int``, so the
    type checks above let it through, and ``float(10**400)`` raises
    ``OverflowError: int too large to convert to float`` **before**
    ``math.isfinite`` can refuse it.  Every budget field is a number of canvas
    units, so "this integer is too large to be a float" is an input problem and
    gets the engine's one refusal, named, instead of an uncaught ``OverflowError``.
    """
    try:
        return float(value)
    except OverflowError:
        if isinstance(value, int):
            shape = f"an integer with {len(str(abs(value)))} digits"
        else:
            shape = repr(value)
        raise PageCompileError(
            f"budget.{label} is {shape} — the value is too large for a float, and "
            "the budget is measured in canvas units (a float tops out near 1.8e308)"
        ) from None


def _check_budget(budget: PageCompileBudget) -> None:
    if budget.page_box is None:
        raise PageCompileError(
            "budget.page_box is required: a page-level compile places modules on a "
            "sheet, and a page with no sheet has nothing to fit, no margin to keep "
            "and no keep-out frame to test against"
        )
    check_box(budget.page_box, "budget.page_box", PageCompileError)
    if (
        budget.page_box[2] - budget.page_box[0] <= 0
        or budget.page_box[3] - budget.page_box[1] <= 0
    ):
        raise PageCompileError(
            f"budget.page_box {budget.page_box!r} encloses no area"
        )
    for index, item in enumerate(budget.keepouts):
        if check_box(item, f"budget.keepouts[{index}]", PageCompileError) is None:
            raise PageCompileError(
                f"budget.keepouts[{index}] is not a box — an absent keep-out is one "
                "the caller should not have listed"
            )
    if isinstance(budget.grid, bool) or not isinstance(budget.grid, (int, float)):
        raise PageCompileError(f"grid must be a number, got {budget.grid!r}")
    grid = _as_float(budget.grid, "grid")
    if not math.isfinite(grid):
        # 631B-01: NaN compares False to everything, so `<= 0` let it through and
        # `_snap` raised a bare ValueError — the one thing this compiler's
        # contract says never happens on an input problem.
        raise PageCompileError(f"grid must be a finite number, got {budget.grid!r}")
    if grid <= 0:
        raise PageCompileError(f"grid must be positive, got {budget.grid!r}")
    # 631B-04: a count of pages is a whole number. `3.5` passed the `< 1` test and
    # then indexed a slice; `True` was only caught by accident, through the floor.
    for value, where in (
        (budget.max_candidates, "max_candidates"),
        (budget.max_variants, "max_variants"),
    ):
        if isinstance(value, bool) or not isinstance(value, int):
            raise PageCompileError(
                f"budget.{where} is {value!r}; it counts pages and variants, so it "
                "has to be a whole number"
            )
    if budget.max_candidates < 1:
        raise PageCompileError(
            f"budget.max_candidates is {budget.max_candidates!r}; a budget that "
            "allows no candidate cannot answer"
        )
    if budget.max_variants < 1:
        raise PageCompileError(
            f"budget.max_variants is {budget.max_variants!r}; the search is finite "
            "and its size has to be positive"
        )
    # 571-B-H1: the floor was declared and copied into the module budget, and
    # read nowhere else — so `min_candidates=0` and `min_candidates > max` were
    # accepted and the answer silently ignored them. A floor is a demand on the
    # answer: one below a single page can never be honoured, and one above the
    # ceiling is a contradiction the ceiling truncates away.
    if budget.min_candidates < 1:
        raise PageCompileError(
            f"budget.min_candidates is {budget.min_candidates!r}; a floor below "
            "one page cannot be honoured by any answer"
        )
    if budget.min_candidates > budget.max_candidates:
        raise PageCompileError(
            f"budget.min_candidates is {budget.min_candidates!r} but "
            f"budget.max_candidates is {budget.max_candidates!r}; the ceiling "
            "truncates the pages the floor asks for, so no result could satisfy "
            "both"
        )
    if not budget.gap_ladder:
        raise PageCompileError(
            "budget.gap_ladder is empty — the ladder is the whole reason a page can "
            "be retried with more room between its modules"
        )
    for value in budget.gap_ladder:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise PageCompileError(
                f"budget.gap_ladder holds {value!r}; every rung is a positive "
                "multiplier of the module gap"
            )
        rung = _as_float(value, "gap_ladder")
        if rung <= 0 or not math.isfinite(rung):
            raise PageCompileError(
                f"budget.gap_ladder holds {value!r}; every rung is a positive "
                "multiplier of the module gap"
            )
    for value, where in (
        (budget.module_gap, "module_gap"), (budget.frame_padding, "frame_padding"),
    ):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or value < 0
        ):
            raise PageCompileError(
                f"budget.{where} must be a non-negative number of canvas units, "
                f"got {value!r}"
            )
        if not math.isfinite(_as_float(value, where)):
            raise PageCompileError(
                f"budget.{where} must be a non-negative number of canvas units, "
                f"got {value!r}"
            )
    if not isinstance(budget.relocate_around_keepouts, bool):
        # 631B-05: the only field of the budget with no type check at all — `"yes"`
        # opened "move the whole block around a keep-out" exactly like `True`.
        raise PageCompileError(
            f"budget.relocate_around_keepouts is "
            f"{budget.relocate_around_keepouts!r}; it is a switch, so it is True or "
            "False"
        )
    if not isinstance(budget.module_budget, drawcompiler.CompileBudget):
        raise PageCompileError(
            "budget.module_budget must be a drawcompiler.CompileBudget — the module "
            "compile runs the single-module pipeline with it"
        )


# ---------------------------------------------------------------- the sheet


def _same_keepout(left: Box, right: Box, tolerance: float = 1e-9) -> bool:
    """Whether two keep-out boxes are the same rectangle (see `_page_keepouts`)."""
    return all(abs(float(a) - float(b)) <= tolerance for a, b in zip(left, right))


def _page_keepouts(
    budget: PageCompileBudget, notes: list[str]
) -> tuple[Box, ...]:
    """The keep-outs this page is packed and gated against (648, 633A-01).

    A page that states the sheet and **no** keep-out of its own is stating a page
    with a title block: the block is a property of the sheet
    (:func:`boardwise.core.pageframe.title_block_keepouts`), not a second field
    the caller has to remember.  It is derived from ``budget.page_box`` here —
    the same function on the same box the island and ordinary drawcompiler paths
    call — and becomes the keep-out set the packer and the page gate read, so
    S-01's 禁地 is geometry and not a sentence.  A caller that states regions of
    its own keeps them **as stated**: the derivation does not add a second
    rectangle to a page whose regions the caller chose.

    ``notes`` takes the derivation's own account (the assumed corner, a sheet too
    small to hold the block) and, whenever the final set does not hold the
    sheet's block, a disclosure.  That branch is keyed on the block being absent,
    never on "the caller stated no keep-out": an unrelated region on the page used
    to silence the sentence while the block stayed unprotected (645-B-03), and a
    caller that hands over its own regions still has to be told the sheet's table
    is not one of them.
    """
    from boardwise.core import pageframe

    if not budget.title_block_required:
        # 680: the caller stated this page is not a real sheet. Nothing is
        # derived, nothing is added, and the caller's own regions (if any) are
        # kept as stated. The exemption is **named** in the notes: a page that
        # quietly stops protecting S-01's block is exactly the silence 645-B-03
        # removed one branch of, and this branch may not re-open it.
        notes.append(
            f"{PAGE_COMPILER_NAME}: this call states the page is not a real "
            "sheet: no title block is required, so none was reserved "
            "(title_block_required=False) — the caller's own keep-outs, if any, "
            "are used as stated, and S-01's block is NOT protected on this page"
        )
        return tuple(budget.keepouts)

    if budget.keepouts:
        effective = list(budget.keepouts)
        sheet_block = pageframe.title_block_keepouts(budget.page_box)
    else:
        effective = list(
            pageframe.title_block_keepouts(budget.page_box, notes=notes)
        )
        sheet_block = tuple(effective)
    if not any(
        _same_keepout(item, block) for item in effective for block in sheet_block
    ):
        notes.append(
            f"{PAGE_COMPILER_NAME}: this page holds no title-block keep-out — the "
            "sheet's own block was not reserved, so S-01's block is NOT protected "
            "on this page; it is derived from budget.page_box only for a page that "
            "states no keep-out of its own"
        )
    return tuple(effective)


# ---------------------------------------------------------------- the entry


def compile_page(
    circuit_spec: CircuitSpec,
    presentation_spec: PresentationSpec,
    profiles: Mapping[str, SymbolProfile] | None = None,
    budget: PageCompileBudget | None = None,
) -> PageCompileResult:
    """Compile a page, or say why there is none.

    The stages are in the module docstring: the page's own reference checks, then
    the sheet's own minimum (637A-01), then one call to
    :func:`boardwise.engines.drawcompiler.compile` per module, then the variant
    search (ports, frames, placement, cross-module wires), then the gate (the
    merged drawing against the nine, the page against its own domain) and the
    layered ranking.
    """
    for value, expected in (
        (circuit_spec, CircuitSpec),
        (presentation_spec, PresentationSpec),
    ):
        if not isinstance(value, expected):
            raise PageCompileError(
                f"{expected.__name__} expected, got {type(value).__name__}"
            )
    # 701A: an archipelago is a page of groups whose islands are **child
    # pictures** inside each group, and this compiler assembles it one group at a
    # time: `_module_view` now carries a group's own child islands, the group is
    # compiled by the *existing* single-group island path
    # (`drawcompiler._try_island_variants` -> `islandlayout.island_page`), and the
    # merge below puts the stamped group pages on one sheet
    # (`evidence/doorlock-assembler-recon/REPORT.md` §5A). What is refused here is
    # only a document that cannot be cut into its groups at all — an island of no
    # group, a part the group does not draw, a group with no child island — and
    # the refusal names it. A page that sliced around such an island would draw a
    # document nobody wrote while both halves still looked legal, which is the one
    # failure mode 536's schema exists to prevent.
    if presentation_spec.is_archipelago:
        uncuttable = _archipelago_slice_failures(presentation_spec)
        if uncuttable:
            result = PageCompileResult()
            result.notes.append(
                f"{PAGE_COMPILER_NAME}: refused an archipelago "
                f"({len(presentation_spec.modules)} group(s), "
                f"{len(presentation_spec.islands or ())} island(s)) before reading "
                "a budget or a symbol library — it cannot be cut into the groups "
                "its islands declare, so no group drawing could state them"
            )
            result.failures = uncuttable
            return result

    # 700AN: a page-level `flow[].mainPath` edge is refused **before any geometry**.
    # The old contract let such an edge be one whole wire from port to port across
    # the module gap (and only refused when that wire could not be routed), which
    # is how a 380-unit conductor between two modules reached a candidate that
    # every machine gate called legal. The drawing rules allow no such conductor:
    # 跨岛 0 导线，只凭标签/旗标，没有例外 (`docs/schematic-style-spec.md` S-15,
    # `docs/multi-island-design.md` sec.7). Refusing here rather than after the
    # search is the point — a compiler that *built* the wire first and refused it
    # later would still have invented the geometry the rule forbids. One named
    # failure per marked edge, so the caller sees every edge to fix. Ordinary flow
    # edges (mainPath=False) and `mainPaths[]` (the intra-island chain, a different
    # field) are untouched.
    marked = [edge for edge in presentation_spec.flow if edge.main_path]
    if marked:
        result = PageCompileResult()
        result.notes.append(
            f"{PAGE_COMPILER_NAME}: refused {len(marked)} page-level mainPath "
            "edge(s) before any geometry was placed — a page joins two modules by "
            "label or flag only, never by a conductor (S-15 / multi-island sec.7)"
        )
        result.failures = [
            GrammarFailure(
                category=FAILURE_PRESENTATION_POOR,
                subject=(
                    f"presentationSpec.flow[{edge.from_module}->{edge.to_module}]"
                ),
                detail=(
                    f"the flow edge {edge.from_module} -> {edge.to_module} is "
                    "marked mainPath, and a cross-island connection is never a "
                    "wire: the page draws each module as an island and states the "
                    "boundary by a label or a flag at each end (S-15 / "
                    "multi-island sec.7: 跨岛 0 导线，没有例外). A mainPath mark "
                    "asks for exactly the whole-wire conductor this compiler may "
                    "not draw, so the page is refused rather than drawn and "
                    "refused afterwards"
                ),
                action=(
                    "if the two modules are one copper connection, merge them "
                    "into one module/island and drop the mark; if they really are "
                    "separate islands, drop the mainPath mark and let the "
                    "existing labels/flags express the boundary — the mark is the "
                    "input to change, not the wire to route"
                ),
            )
            for edge in marked
        ]
        return result

    budget = budget or PageCompileBudget()
    _check_budget(budget)
    if presentation_spec.flag_lead_limit:
        budget = replace(
            budget,
            module_budget=replace(
                budget.module_budget,
                flag_lead_limit=presentation_spec.flag_lead_limit,
            ),
        )
    # 053f: the same one-line promise for `gndClustering.radius` — stated on the
    # document, carried into every module's budget, never defaulted on.
    if presentation_spec.gnd_cluster_radius:
        budget = replace(
            budget,
            module_budget=replace(
                budget.module_budget,
                gnd_cluster_radius=presentation_spec.gnd_cluster_radius,
            ),
        )
    # 548M: `railClustering.radius` is the same statement for the power/gnd
    # rails, and it travels the same way. The single-module entry already fills
    # it in from the document (`drawcompiler.compile`), but a module's budget is
    # rebuilt field by field here and in `_module_budget_for`; leaving the rail
    # out of both made the page path draw per-pin flags while a standalone
    # compile of the same document clustered — one document, two drawings.
    if presentation_spec.rail_cluster_radius:
        budget = replace(
            budget,
            module_budget=replace(
                budget.module_budget,
                rail_cluster_radius=presentation_spec.rail_cluster_radius,
            ),
        )
    book = drawcompiler.profile_book(profiles)

    result = PageCompileResult()
    if presentation_spec.is_archipelago:
        # 701A: the reader is told which drawing this is. One group is one module
        # frame, its child islands are packed inside it by the single-group island
        # path, and every page-level rule (the sheet, the title block's keep-out,
        # the bottom blank band, the gate) stays where it was — on the page.
        islands_of: dict[str, int] = {}
        for island in presentation_spec.islands or ():
            islands_of[island.group] = islands_of.get(island.group, 0) + 1
        result.notes.append(
            f"{PAGE_COMPILER_NAME}: assembling an archipelago as "
            f"{len(presentation_spec.modules)} group drawing(s) — "
            + ", ".join(
                f"{module.id} ({islands_of.get(module.id, 0)} island(s))"
                for module in presentation_spec.modules
            )
            + "; each group is compiled by the single-group island path and the "
            "groups are packed onto this one sheet, so the frame, the title block "
            "and the bottom blank band stay page-level statements"
        )
    result.notes.append(
        f"{PAGE_COMPILER_NAME}: lattice {budget.grid:g} units, module gap "
        f"{budget.module_gap:g} (ladder "
        + ", ".join(f"{value:g}x" for value in budget.gap_ladder)
        + f"), frame padding {budget.frame_padding:g}"
    )
    if budget.frame_padding > PAGE_MARGIN:
        # 631B-07 / 645-B-02: 534's clamp stays — a frame may not borrow more than
        # the sheet keeps at its edge — but the sentence that stood here was the
        # opposite of what the numbers do.  `_frame_inset` is
        # `max(0, PAGE_MARGIN - frame_padding)`, so padding beyond PAGE_MARGIN is
        # already fully spent on the inset (inset 0), and the *frame* is still grown
        # by the whole padding in `_module_frame`: at 21 the inset is 0 and the page
        # still fits (8 pages), at 1e6 the same rule refuses every variant (0 pages,
        # 8 rejected).  So the note names the inset the clamp actually produces and
        # says what the rest still does, instead of promising it is free.
        result.notes.append(
            f"{PAGE_COMPILER_NAME}: frame padding {budget.frame_padding:g} is more "
            f"than the {PAGE_MARGIN:g} units the sheet keeps at its edge, so the "
            f"frame is inset by {_frame_inset(budget):g} instead of going negative — "
            "the excess has no effect on the inset beyond that clamp, but it still "
            "grows every module's frame, so it is NOT dropped: it can make a page "
            "that would fit at the default padding not fit"
        )
    # 648 (633A-01/632A-01, 645-B-03): the sheet's title block is derived from
    # `budget.page_box` right here and merged into the very tuple the packer
    # (`_pack_modules` -> `pagepacking.pack_frames`) and the page gate read, so
    # S-01's 禁地 is geometry and not a sentence.  Before this the page path only
    # disclosed it: `compile_page(..., keepouts=())` returned `ok=True pages=8`
    # while 4 objects sat inside the block.  The module compiles below are *not*
    # given this box (`_module_budget_for` states why), which is the one place the
    # derivation must not travel: a module is compiled without a page.
    block_notes: list[str] = []
    budget = replace(budget, keepouts=_page_keepouts(budget, block_notes))
    result.notes.extend(block_notes)
    # 633B-01, 岳 2026-11-28 (b): the vocabulary a `sidePreferences` key has to come
    # from is the net classes this drawing actually has — `placement` reads that map
    # with `_net_class(...)`, so a key no net carries is stored and never asked for.
    # The four the engine always asks are not reported: a page with no ground net is
    # a page with no ground net, not a typo.
    net_classes = {net.cls for net in circuit_spec.nets if net.cls}
    unused_roles = sorted(
        role
        for role in presentation_spec.side_preferences
        if role not in DEFAULT_SIDE_PREFERENCES and role not in net_classes
    )
    if unused_roles:
        result.notes.append(
            f"{PAGE_COMPILER_NAME}: sidePreferences names "
            + ", ".join(repr(role) for role in unused_roles)
            + " and no net in this circuit has that class — placement reads the map "
            "by net class, so that preference is stored and never asked for"
        )
    # 670 (645-B-04): the four default roles used to be skipped outright, and that
    # also hid a *dead* default: `sidePreferences.input = "left"` names the side
    # `DEFAULT_SIDE_PREFERENCES` already lays that role out on, so it asks for no
    # change and nothing in the drawing adopts it — the author's line vanished
    # without a word. It is disclosed now, **by name**, but only when the document
    # actually wrote the entry (`stated_side_preferences`): `side_preferences`
    # always carries the four defaults, so its presence alone says nothing, and a
    # filled-in default is not a statement. A role whose name is also a net class
    # this circuit carries stays exempt, on the same ground as above: `power` and
    # `gnd` are net classes, and `placement` really reads `power = "top"` there,
    # so that entry is asked for and calling it dead would be false.
    dead_defaults = [
        (role, side)
        for role, side in sorted(presentation_spec.stated_side_preferences.items())
        if role in DEFAULT_SIDE_PREFERENCES
        and side == DEFAULT_SIDE_PREFERENCES[role]
        and role not in net_classes
    ]
    for role, side in dead_defaults:
        result.notes.append(
            f"{PAGE_COMPILER_NAME}: sidePreferences.{role}={side!r} states the "
            "side DEFAULT_SIDE_PREFERENCES already lays that role out on, so "
            "nothing adopts it and the drawing does not change — state a "
            "different side for that role, or a key naming a net class this "
            "circuit carries, to turn it"
        )

    # 0. 548B2: the declared series arms are checked on the **whole** documents,
    #    before any module is compiled. `_module_view` can only carry an arm whose
    #    two parts the module owns, so an arm spanning two modules would be
    #    dropped there and the page drawn as if it had never been declared —
    #    refused here, by name, from the documents the author actually wrote.
    arms = drawcompiler.validate_series_branches(circuit_spec, presentation_spec)
    if arms:
        result.failures = arms
        return result

    # 0b. 548D3X3B: the reading panels are a statement about the circuit too, and
    #    the page is where a group could be split across modules — so the whole
    #    documents are checked here, before any module is compiled or sliced. A
    #    cross-module group is refused by name rather than sliced in half.
    panels = drawcompiler.validate_panel_groups(circuit_spec, presentation_spec)
    if panels:
        result.failures = panels
        return result

    flag_groups = drawcompiler.validate_flag_share_groups(
        circuit_spec, presentation_spec)
    if flag_groups:
        result.failures = flag_groups
        return result

    # 1. the page's own facts: who owns which part, where the flow points, and
    #    whether every page lock names a placed part at a point of this page.
    blockers = _reference_failures(circuit_spec, presentation_spec)
    blockers.extend(_page_lock_failures(circuit_spec, presentation_spec, budget))
    if blockers:
        result.failures = blockers
        return result

    # 637A-01 (646 §2.1): whether the sheet can hold its **own** title block is
    # a fact about the page, not about the circuit, and it is known before a
    # single module is compiled. A page 60x40 used to pay the whole module
    # compilation and the twelve-variant search before the arrangement failed
    # with 「the smallest of them needs 780 x 329.5」 — 17-19 s on a real circuit
    # to be told the sheet never had room for its own table. It is refused here,
    # before `_compile_modules`: the refusal is a property of `budget.page_box`
    # (`pageframe.title_block_fits`, the same expression 656 put on the minimum
    # 710x190), so nothing about the circuit can make it cheaper or more
    # accurate. The module compiles below are the expensive step and are *not*
    # run: a block wider or taller than its sheet is not a keep-out, it is a
    # rectangle that reaches outside the drawing (634A-02/03).
    #
    # It stays after the document-level facts above on purpose: a missing part,
    # a cross-module series arm or a page lock naming nothing are facts about
    # the author's input and are named without depending on the sheet. When a
    # **module itself is invalid** and the sheet is too small, this page refusal
    # is the one reported — the modules were never compiled, so nothing could
    # have found that module error. `test_673_fail_fast_page.py` pins that
    # ordering, so it is a decision and not an accident.
    from boardwise.core import pageframe

    if budget.title_block_required and not pageframe.title_block_fits(budget.page_box):
        width = budget.page_box[2] - budget.page_box[0]
        height = budget.page_box[3] - budget.page_box[1]
        block_width, block_height = pageframe.TITLE_BLOCK_SIZE
        minimum_width, minimum_height = pageframe.MINIMUM_TITLE_BLOCK_PAGE
        result.failures = [GrammarFailure(
            category=FAILURE_PRESENTATION_POOR,
            subject="page",
            detail=(
                f"the stated page is {width:g} x {height:g} canvas units and "
                "cannot hold its own title block: the block is "
                f"{block_width:g} x {block_height:g} plus the frame inset "
                f"{pageframe.BLADE_WIDTH_DEFAULT:g}, and it is anchored to a "
                f"corner, so the smallest page is {minimum_width:g} x "
                f"{minimum_height:g} — the page was refused before any module "
                "was compiled; a block wider or taller than its sheet is not a "
                "keep-out, it is a rectangle that reaches outside the drawing"
            ),
            action=(
                f"state a page of at least {minimum_width:g} x "
                f"{minimum_height:g} canvas units — the modules were never "
                "compiled, so this refusal says nothing about whether they fit"
            ),
        )]
        return result

    # 2. every module, compiled by the single-module pipeline (a call).
    ctx = _Context(
        circuit=circuit_spec,
        presentation=presentation_spec,
        book=book,
        budget=budget,
        modules=list(presentation_spec.modules),
        results={},
        views={},
        # 689b: filled in by `_compile_modules` — the division is over the parts
        # each module **actually draws**, and who draws a declared shared part can
        # only be decided after the first pass has read every grammar's bindings.
        nets_by_module={},
    )
    failures = _compile_modules(ctx, result)
    if failures:
        # U-05: a module that cannot be drawn ends the call **before** the
        # variant search, so `rejected` and `ranked` are both empty for a reason
        # that is not "no candidate failed" — no candidate was ever built. The
        # counters alone read as "nothing was refused and nothing fit", while
        # the refusals in `result.failures` belong to the modules. Said here, on
        # the only branch that can hand back `0/0/0`, and **after**
        # `_compile_modules`' own notes so the disclosure is an appendix to them
        # and cannot reorder or overwrite one. The count is the refusal list's
        # own length, never a guessed number of modules.
        result.notes.append(
            f"{PAGE_COMPILER_NAME}: {len(failures)} module compilation "
            "refusal(s) terminated this call before the page was assembled — the "
            "module compiles are the step that feeds the variant search, so no "
            "page variant was tried at all (orders x grid shapes x gap rungs x "
            "generations never ran). rejected=0 on this result therefore means "
            "untried, not 'no candidate failed': the page counters describe a "
            "search that never happened, and the refusals above are the whole "
            "reason there is no page"
        )
        result.failures = failures
        return result

    # 3. the variant search: orders x grid shapes x gap rungs x generations, with
    #    the packed variants first when the document states pageArrangement
    #    (548D3X §30C). A document that states nothing new gets exactly the list
    #    it had, in the same order.
    compact = ctx.presentation.page_arrangement is not None
    if compact:
        result.notes.append(
            f"{PAGE_COMPILER_NAME}: pageArrangement.strategy="
            f"{ctx.presentation.page_arrangement.strategy!r} — compact candidates "
            "are packed from the ports' own frames first, and the grid variants "
            "follow as the fallback they always were"
        )
    orders = _placement_orders(ctx)
    seen: set[str] = set()
    for variant in _variants(
        orders, len(ctx.modules), budget,
        columns_hint=ctx.presentation.module_columns or None,
        reading_bands=bool(ctx.presentation.module_columns)
        and _flow_fills_every_module(ctx.presentation),
        compact=compact,
    ):
        page, failure, violations, need, kind = _assemble(ctx, variant)
        if page is None:
            result.rejected.append(PageRejection(
                variant=variant.label,
                reason=failure.detail if failure is not None else "no legal page",
                failure=failure,
                violations=violations,
                need=need,
                kind=kind,
            ))
            continue
        digest = page.page_geometry_sha256()
        if digest in seen:
            # Two variants with the same page are one page: the digest is over
            # the module frames, origins and ports *and* the merged drawing, so
            # it says exactly this (052 sec.4's "预览绑定具体计划" rule, at page
            # scale).
            result.rejected.append(PageRejection(
                variant=variant.label,
                reason="the same page as an earlier variant",
            ))
            continue
        seen.add(digest)
        result.ranked.append(_measure(page))

    if not result.ranked:
        result.failures = _no_candidate_failures(result)
        return result

    result.ranked.sort(key=lambda item: item.key)
    result.pages = [
        item.page for item in result.ranked[: budget.max_candidates]
    ]
    # 695 (637A-03): the soft floor is evidence about a page the caller
    # **receives**, so it is measured here, once per listed page, rather than in
    # `_gate` once per candidate the search gated and then mostly discarded. What
    # changes for a caller is exactly this: a `ranked` entry beyond
    # `max_candidates` no longer carries the soft-floor note (it never reached
    # `pages` to be read); every page in `result.pages` carries the line it always
    # carried, byte for byte, and `readability.soft_floor_violations` is untouched.
    for page in result.pages:
        _record_soft_floor(page, ctx.book)
    # 631B-02, 岳 J3.1 (do not drop it, make it visible): the gate is the only thing
    # that refuses a page — `_measure` counts legality into the sorting key and
    # never filters — so a page carrying a hard violation would otherwise sit in
    # `pages` (possibly first) with nothing saying so.
    illegal = [
        item for item in result.ranked[: budget.max_candidates] if item.key[0]
    ]
    if illegal:
        result.notes.append(
            f"{PAGE_COMPILER_NAME}: {len(illegal)} of the {len(result.pages)} listed "
            "page(s) carries hard readability violation(s); legality is the first "
            "key of the ranking, so they sort last, but they are listed rather than "
            "removed — read that page's own readability before using it"
        )
    result.notes.append(
        f"{len(result.pages)} legal page(s) from "
        f"{len(result.pages) + len(result.rejected)} variant(s) built; the gate "
        "was the independent readability checker (the nine on the merged drawing, "
        "the page domain on the frames), and the ranking compares its layers "
        "without summing them"
    )
    # 571-B-H1: the floor does not invent pages — it is *reported*. `max_candidates`
    # has already taken every page the gate passed (`min_candidates <= max_candidates`
    # was checked), so a short answer means the finite search itself found fewer
    # legal pages than the caller asked for, and saying so is the only honest
    # answer: the alternatives would be a second search or a padded list.
    if len(result.pages) < budget.min_candidates:
        result.notes.append(
            f"{PAGE_COMPILER_NAME}: {len(result.pages)} legal page(s) is fewer "
            f"than budget.min_candidates={budget.min_candidates}; the finite "
            f"search built {len(result.ranked)} distinct legal page(s) and no "
            "variant beyond those exists to be shown, so the shortfall is "
            "reported rather than filled"
        )
    return result


#: What a metric takes in the ranking key when it cannot be measured.
#:
#: `readability.UNMEASURED` is a **negative** number, and the ranking key is
#: compared ascending: a compactness of ``-1`` outranks every real page area, so
#: a page whose frames do not exist would win the compactness layer. A *missing*
#: key defaulting to ``0.0`` has the same disease from the other side — it claims
#: "zero crossings" for a page nobody measured. Both are absence spelled as a
#: value, so absence is spelled as the **worst** value instead: a page may not
#: win a layer it has no number for.
_UNRANKED = float("inf")


def _rankable(metrics: Mapping[str, float], key: str) -> float:
    """One soft metric as a value the ascending ranking key may compare.

    Absent, NaN and the "cannot measure" sentinel (any negative number — every
    metric this key reads is a length, a count or an area, so a negative one is
    never a measurement) all become :data:`_UNRANKED`. Keeping the sentinel out
    of the key is the point: a comparison is a decision, and no decision may be
    made on a value that says "there is no value".
    """
    value = metrics.get(key)
    if value is None or value != value or value < 0.0:
        return _UNRANKED
    return float(value)


def _measure(page: PageLayoutPlan) -> PageCandidate:
    """One gated page -> the numbers the ranking compares."""
    metrics = dict(page.page_evidence.soft_metrics)
    reasons = {key: [value] for key, value in page.page_evidence.soft_reasons.items()}
    findings = list(page.plan.evidence.grammar_findings)
    return PageCandidate(
        page=page,
        metrics=metrics,
        reasons=reasons,
        findings=findings,
        key=page_layered_key(
            len(page.plan.evidence.hard_violations)
            + len(page.page_evidence.hard_violations),
            len(findings),
            _rankable(metrics, "page_backflow_length"),
            _rankable(metrics, "page_crossings"),
            _rankable(metrics, "page_bends"),
            _rankable(metrics, "page_cross_module_wire_length"),
            _rankable(metrics, "page_area"),
        ),
    )


# ------------------------------------------------------ stage 1: the page's facts


def _reference_failures(
    circuit_spec: CircuitSpec, presentation_spec: PresentationSpec
) -> list[GrammarFailure]:
    """The page-level facts neither document can check about itself.

    Four questions, and each has one right answer:

    * which module owns each part — **the page has no reading of "no module"**:
      this layer compiles groups and places their frames, so a part that belongs
      to none has no frame that has to hold it. A part in two is
      `presentation-poor` too — two frames claiming it would draw it twice —
      unless the document declared it in `sharedParts` (633B-05 / 682 / 685): the
      criterion is :func:`boardwise.engines.drawcompiler.declared_shared_part`,
      the same one the single-module entry asks, so one document gets one answer
      from both entries (053B pins the shared vocabulary, and two layers may not
      disagree about one condition);
    * that a module's parts exist in the circuit — `facts-missing`;
    * that a flow edge names modules the page has, and that the flow is a partial
      order rather than a cycle — a cycle has no reading order, which is what the
      placement needs from it;
    * that every module resolves to a grammar — the module's own or the
      document's, `facts-missing` when neither is stated;
    * that a stated local-label exception has a drawing on this page —
      `localLabelObligations` is read by the module pipeline, so the page is the
      layer that can see the whole board: a net no module holds with two or more
      members would be dropped by every module view and the page drawn as if the
      entry were never written. That verdict is **not** written twice: the page
      asks the same draw-owned checker the single-module entry runs
      (:func:`boardwise.engines.drawcompiler.local_label_failures`), so one
      document gets one answer from both entries.
    """
    out: list[GrammarFailure] = []
    parts = set(circuit_spec.part_ids())
    modules = list(presentation_spec.modules)
    if not modules:
        return [GrammarFailure(
            category=FAILURE_PRESENTATION_POOR,
            subject="PresentationSpec.modules",
            detail=(
                "the presentation declares no module — the page layer compiles "
                "groups and places their frames, so a page with no group is a page "
                "with no unit of placement"
            ),
            action=(
                "group the circuit's parts into PresentationSpec.modules[] entries "
                "(each part in exactly one), or compile it as a single drawing with "
                "the single-module compiler"
            ),
        )]

    for module in modules:
        unknown = sorted(part_id for part_id in module.parts if part_id not in parts)
        if unknown:
            out.append(GrammarFailure(
                category=FAILURE_FACTS_MISSING,
                subject=f"modules[{module.id}]",
                detail=(
                    f"module {module.id!r} groups {', '.join(unknown)}, which "
                    "CircuitSpec.parts does not declare — the module groups a part "
                    "that does not exist"
                ),
                action=(
                    "add the part to CircuitSpec.parts[] (or fix the id), or remove "
                    "it from the module"
                ),
            ))

    claims: dict[str, list[str]] = {}
    for module in modules:
        for part_id in module.parts:
            claims.setdefault(part_id, []).append(module.id)
    for part_id in sorted(claims):
        owners = claims[part_id]
        if len(owners) < 2 or drawcompiler.declared_shared_part(
            presentation_spec, part_id
        ):
            continue
        out.append(GrammarFailure(
            category=FAILURE_PRESENTATION_POOR,
            subject=part_id,
            detail=(
                f"{part_id} is claimed by modules "
                + " and ".join(repr(name) for name in owners)
                + " — a part belongs to one group on a page, and two frames "
                "claiming it would draw it twice"
            ),
            action=(
                f"list {part_id} in exactly one PresentationSpec.modules[] entry; "
                "a part that is shared on purpose is stated in "
                "PresentationSpec.sharedParts"
            ),
        ))
    for part_id in sorted(parts):
        if part_id in claims:
            continue
        out.append(GrammarFailure(
            category=FAILURE_PRESENTATION_POOR,
            subject=part_id,
            detail=(
                f"{part_id} belongs to no module — the page compiles module by "
                "module, so a part outside every group is a part the page never "
                "draws"
            ),
            action=(
                "add it to the module it belongs to, or drop it from the circuit "
                "if the page should not draw it"
            ),
        ))

    module_ids = {module.id for module in modules}
    for index, edge in enumerate(presentation_spec.flow):
        for name in (edge.from_module, edge.to_module):
            if name in module_ids:
                continue
            out.append(GrammarFailure(
                category=FAILURE_FACTS_MISSING,
                subject=f"flow[{index}]",
                detail=(
                    f"the flow edge {edge.from_module!r} -> {edge.to_module!r} names "
                    f"module {name!r}, which the presentation does not declare "
                    f"({', '.join(sorted(module_ids))})"
                ),
                action=(
                    "fix the module id — a flow edge orders two groups the page has"
                ),
            ))
    cycle = _flow_cycle(presentation_spec.flow, module_ids)
    if cycle:
        out.append(GrammarFailure(
            category=FAILURE_PRESENTATION_POOR,
            subject="PresentationSpec.flow",
            detail=(
                "the flow is cyclic ("
                + ", ".join(cycle)
                + ") — the placement orders the modules by it, and a cycle has no "
                "reading order"
            ),
            action=(
                "remove the edge that closes the loop, or state the return path as "
                "a feedback path rather than as flow — a page is read along a "
                "partial order"
            ),
        ))

    for module in modules:
        grammar = module.grammar_ref or presentation_spec.grammar_ref
        if grammar:
            continue
        out.append(GrammarFailure(
            category=FAILURE_FACTS_MISSING,
            subject=f"modules[{module.id}]",
            detail=(
                f"module {module.id!r} states no grammar and the document states "
                "none either, so nothing says what this group's drawing must make "
                "visible"
            ),
            action=(
                "set modules[].grammarRef for this group, or set the document's "
                "grammarRef if every module follows the same grammar"
            ),
        ))
    out.extend(drawcompiler.local_label_failures(circuit_spec, presentation_spec))
    # 696: these declarations must be checked before `_module_view` filters them.
    # Page-scope locks stay with `_page_lock_failures`; adding them here too would
    # report one missing part twice with two different messages.
    out.extend(drawcompiler.declaration_reference_failures(
        circuit_spec, presentation_spec,
    ))
    out.extend(drawcompiler.user_lock_reference_failures(
        circuit_spec,
        (lock for lock in presentation_spec.user_locks if not lock.is_page),
    ))
    return out


def _lock_name(lock: UserLock) -> str:
    """How a refusal names a lock: the path an author finds it under."""
    scope = "page" if lock.is_page else "module"
    return f"presentationSpec.userLocks[{lock.part_id}@{scope}]"


def _page_lock_failures(
    circuit_spec: CircuitSpec,
    presentation_spec: PresentationSpec,
    budget: PageCompileBudget,
) -> list[GrammarFailure]:
    """The facts about a page lock that no arrangement can change (057 sec.3).

    A page lock names a part (it has to exist and sit in a module — the lock
    moves *that module*) and a point (it has to be on the page: "锁点必须落页内").
    Both are input facts, checked once, before any module is compiled; what a
    lock does to a particular arrangement is the placement's question.
    """
    out: list[GrammarFailure] = []
    parts = set(circuit_spec.part_ids())
    page = budget.page_box
    assert page is not None  # `_check_budget` refuses a page without one
    for lock in presentation_spec.page_locks():
        name = _lock_name(lock)
        if lock.part_id not in parts:
            out.append(GrammarFailure(
                category=FAILURE_FACTS_MISSING,
                subject=name,
                detail=(
                    f"the page lock names {lock.part_id}, which CircuitSpec.parts "
                    "does not declare — a lock moves a part's module, and there is "
                    "no part to move"
                ),
                action="fix the lock's partId, or drop the lock",
            ))
            continue
        if not presentation_spec.modules_of_part(lock.part_id):
            # The part-in-no-module refusal of `_reference_failures` names it
            # already; a second line here would be the same fact twice.
            continue
        if not (
            page[0] - 1e-6 <= lock.x <= page[2] + 1e-6
            and page[1] - 1e-6 <= lock.y <= page[3] + 1e-6
        ):
            out.append(GrammarFailure(
                category=FAILURE_PRESENTATION_POOR,
                subject=name,
                detail=(
                    f"the page lock puts {lock.part_id} at "
                    f"{_point_text((lock.x, lock.y))}, which is outside the page "
                    f"{page[0]:g},{page[1]:g}–{page[2]:g},{page[3]:g} — a lock point "
                    "is a point of the page (057 sec.3)"
                ),
                action=(
                    "move the lock point onto the page, or state the page the lock "
                    "was measured on (--page-box)"
                ),
            ))
    return out


def _flow_cycle(
    flow: Sequence[FlowEdge], module_ids: Iterable[str]
) -> list[str]:
    """The modules left over when the flow's own order cannot be built.

    Kahn's algorithm, deterministically: what remains unprocessed is exactly the
    set that is on or behind a cycle, and naming it is more useful than naming
    one edge of it (which edge closed the loop is a judgement the reader makes).
    """
    nodes = sorted(module_ids)
    edges = [
        (edge.from_module, edge.to_module) for edge in flow
        if edge.from_module in set(nodes) and edge.to_module in set(nodes)
    ]
    remaining = {name: 0 for name in nodes}
    for _source, target in edges:
        remaining[target] += 1
    queue = sorted(name for name in nodes if remaining[name] == 0)
    processed: list[str] = []
    while queue:
        here = queue.pop(0)
        processed.append(here)
        for source, target in edges:
            if source != here:
                continue
            remaining[target] -= 1
            if remaining[target] == 0:
                queue.append(target)
                queue.sort()
    if len(processed) == len(nodes):
        return []
    return sorted(set(nodes) - set(processed))


# ------------------------------------------- stage 2: the module-local views


@dataclass
class _Context:
    """Everything a variant needs, built once per compile."""

    circuit: CircuitSpec
    presentation: PresentationSpec
    book: dict[str, SymbolProfile]
    budget: PageCompileBudget
    modules: list[PresentationModule]
    #: module id -> its own `CompileResult` (the single-module pipeline's answer).
    results: dict[str, drawcompiler.CompileResult]
    #: module id -> the module-local view of both documents it was compiled from.
    views: dict[str, tuple[CircuitSpec, PresentationSpec]]
    #: net id -> the modules that have members of it, sorted.
    nets_by_module: dict[str, tuple[str, ...]]

    def module(self, module_id: str) -> PresentationModule | None:
        for item in self.modules:
            if item.id == module_id:
                return item
        return None

    def shared_nets(self, module_id: str) -> list[str]:
        """The nets this module states to the page, sorted (spans two modules)."""
        return sorted(
            net_id for net_id, modules in self.nets_by_module.items()
            if module_id in modules and len(modules) > 1
        )

@dataclass(frozen=True)
class _SharedPartDecision:
    """Who draws one declared shared part, and the sentence that decides it (689b).

    `role` is the role the owner's **own** grammar binds the part to, or `None`
    when no holder binds it at all and `modules[]` order decided. Those are two
    different readings of the same document, and a note has to say which one was
    used, so the reason travels with the answer instead of being re-derived
    beside it (one judgement, one place: :func:`_shared_part_decisions`).
    """

    part_id: str
    owner: str
    claimants: tuple[str, ...]
    role: str | None

    def reason(self) -> str:
        if self.role is not None:
            return (
                f"module {self.owner!r} binds {self.part_id} to the role "
                f"{self.role!r} in its own grammar, so it is the holder that reads "
                "this part as its own"
            )
        return (
            "no holder binds it to a role in its own grammar (holding modules: "
            + ", ".join(repr(name) for name in self.claimants)
            + f"), so the declaration falls back to PresentationSpec.modules[] "
            f"order and {self.owner!r} is first"
        )


def _shared_part_claims(
    presentation_spec: PresentationSpec,
) -> dict[str, tuple[str, ...]]:
    """``part id -> every module listing it``, for declared shared parts only.

    A part two modules claim is legal only when the document says so
    (`sharedParts`, 633B-05/682, held to its own words by
    :func:`drawcompiler.declared_shared_part`); everything else is 688's
    "declared by nobody" refusal, which this map does not answer.
    """
    claimed: dict[str, list[str]] = {}
    for module in presentation_spec.modules:
        for part_id in module.parts:
            claimed.setdefault(part_id, []).append(module.id)
    return {
        part_id: tuple(modules) for part_id, modules in claimed.items()
        if len(modules) > 1
        and drawcompiler.declared_shared_part(presentation_spec, part_id)
    }


def _shared_part_decisions(
    presentation_spec: PresentationSpec,
    results: Mapping[str, drawcompiler.CompileResult] | None = None,
) -> dict[str, _SharedPartDecision]:
    """The owner of every declared shared part, decided by syntax first (689b).

    A module's own grammar *is* the syntax of its own drawing, so a module that
    binds the part to one of its roles (`upper_arm`, `core`, `in`, ...) has read
    that part as its own; the other holder has only named the designator. The
    first claimant in `modules[]` order that binds it wins, and only when no
    claimant binds it does the rule fall back to `modules[]` order.

    A module whose compile **failed**, or that produced **no grammar at all**,
    cannot win on a binding: a grammar that refused, or never ran, has not read
    the part as anything, and taking a missing answer for an answer is how a page
    gets assembled from a reading nobody made. `results is None` is the
    document-only callers' case (`_module_view`, `_nets_by_module`,
    :func:`page_presentation_view` called on their own) — it reads as "no grammar
    was run", i.e. the pre-689b `modules[]`-order answer.
    """
    out: dict[str, _SharedPartDecision] = {}
    for part_id, claimants in _shared_part_claims(presentation_spec).items():
        owner, role = claimants[0], None
        for module_id in claimants:
            compiled = (results or {}).get(module_id)
            if compiled is None or not compiled.ok or compiled.grammar is None:
                continue
            grammar = compiled.grammar
            if not grammar.ok:
                continue
            bound = next(
                (item for item in grammar.bindings if item.part_id == part_id),
                None,
            )
            if bound is not None:
                owner, role = module_id, bound.role
                break
        out[part_id] = _SharedPartDecision(part_id, owner, claimants, role)
    return out


def _shared_part_owner(
    presentation_spec: PresentationSpec,
    results: Mapping[str, drawcompiler.CompileResult] | None = None,
) -> dict[str, str]:
    """``part id -> the module that draws it``, for the parts a page shares (689).

    A part two modules claim is legal only when the document says so
    (`sharedParts`, 633B-05/682, held to its own words by
    :func:`drawcompiler.declared_shared_part`), and then the document has said
    *that* it is shared but never *who draws it*. 689 did answer that with the
    first module in `PresentationSpec.modules[]` order, and 689b replaced the
    answer: the holder whose **own grammar binds the part to a role**
    (`upper_arm`, `core`, `in`, ...) is the one that reads it as its own, and
    `modules[]` order only breaks a tie or answers "no holder binds it"
    (:func:`_shared_part_decisions`). Either way the page draws the part once and
    every other claim is a reference: the other side states the connection by name
    (:func:`_net_style`'s label/flag/wire), never a second copy of the part.

    This is the only place the ownership rule lives. Its three readers are
    :func:`_module_view` (the module's part set), :func:`_nets_by_module` (the
    page's effective division) and :func:`page_presentation_view` (which module's
    offset translates a module lock), so a page cannot be assembled from three
    different answers to "who owns this part".

    689b: with syntax deciding the owner, the map has to be *the page's* one and
    not a second reading of the document — hence `results`: the compiled modules
    whose grammars bind a shared part are what the page already decided with,
    and a lock on such a part travels by that same module's offset.
    """
    return {
        part_id: decision.owner
        for part_id, decision in _shared_part_decisions(
            presentation_spec, results).items()
    }


def _effective_parts(
    presentation_spec: PresentationSpec, owner: Mapping[str, str]
) -> dict[str, set[str]]:
    """``module id -> the parts that module actually draws`` (after the pruning).

    The rule is the owner map's, read once here so the module view and the page's
    net division cannot drift apart: a part is this module's when the module lists
    it and no other module owns it.
    """
    return {
        module.id: {
            part_id for part_id in module.parts
            if owner.get(part_id, module.id) == module.id
        }
        for module in presentation_spec.modules
    }


def _nets_by_module(
    circuit_spec: CircuitSpec,
    presentation_spec: PresentationSpec,
    owner: Mapping[str, str] | None = None,
) -> dict[str, tuple[str, ...]]:
    """``net id -> the modules owning members of it``, sorted (the page's scoping).

    The same derivation `readability.check_page` makes: a net is shared when two
    modules have members of it, and the page may not be told otherwise — the
    shared-net list is *derived* from the circuit (056 sec.1: "声明会撒谎，推导
    不会").

    689: the division is computed over the parts each module **actually draws**
    (:func:`_effective_parts`), not over the raw `modules[].parts`. A pruned
    shared part leaves its non-owning module with no member of that net, so the
    net stops being shared for it — and `_module_ports` stops demanding a port on
    that module for a pin it no longer has (which was a `layout-unsat`).

    689b: `owner` is the caller's **already-decided** map
    (:func:`_shared_part_decisions`) — the page hands the same one to the module
    views and to this division, so the two cannot answer "who draws this part"
    differently. Omitted (this helper's own callers), it is the document-order
    reading, i.e. 689's answer.
    """
    if owner is None:
        owner = _shared_part_owner(presentation_spec)
    effective = _effective_parts(presentation_spec, owner)
    out: dict[str, tuple[str, ...]] = {}
    for net in circuit_spec.nets:
        owners = {member.partition(".")[0] for member in net.members}
        out[net.id] = tuple(sorted(
            module.id for module in presentation_spec.modules
            if owners & effective[module.id]
        ))
    return out


def _archipelago_slice_failures(
    presentation_spec: PresentationSpec,
) -> list[GrammarFailure]:
    """Every reason this archipelago cannot be cut into its groups, by name (701A).

    The page assembles a multi-group archipelago by compiling **each group**
    through the single-group island path and merging the stamped group pages.
    That is an assembly only if the declared partition is one: an island belongs
    to a declared module, its parts are that module's parts, and a group's child
    islands are the module's part list verbatim. A document that breaks one of
    these is refused here, before any module is compiled, with the island and the
    group named — it is never sliced around.

    `PresentationSpec.__post_init__` already runs
    :func:`boardwise.core.islands.validate_archipelago_structure`, so a document
    read from JSON cannot reach this function half-stamped. This is the page
    entry's own guard for a spec assembled or mutated in memory, and it is what
    keeps the refusal **named** instead of an exception thrown from inside the
    slice. A group with **one** child island is legal and is not refused: the
    ordinary layout path draws it and `drawcompiler._build_one_variant` stamps
    that declared island on every part (`single_archipelago` / `group` /
    `island_id`), so a one-island group is a group the page can state. Only a
    group with **no** child island is refused — it has no partition to draw.
    """
    modules = {module.id: module for module in presentation_spec.modules}
    islands = list(presentation_spec.islands or ())
    failures: list[GrammarFailure] = []
    for island in islands:
        if island.group not in modules:
            failures.append(GrammarFailure(
                category=FAILURE_PRESENTATION_POOR,
                subject=f"islands[{island.id}]",
                detail=(
                    f"island {island.id!r} is a child of group {island.group!r}, "
                    "which is not a module of this page (the groups are "
                    + (", ".join(repr(name) for name in modules) or "none")
                    + ") — a group is one module's drawing, and an island whose "
                    "group names nothing has no drawing to be a piece of"
                ),
                action=(
                    "name a declared module as this island's group, or declare the "
                    "module the island belongs to — the page slices the archipelago "
                    "by group, so a group nobody declares is one island that would "
                    "be dropped"
                ),
            ))
            continue
        foreign = [
            part_id for part_id in island.parts
            if part_id not in modules[island.group].parts
        ]
        if foreign:
            failures.append(GrammarFailure(
                category=FAILURE_PRESENTATION_POOR,
                subject=f"islands[{island.id}]",
                detail=(
                    f"island {island.id!r} holds part(s) "
                    f"{', '.join(foreign)} that its group {island.group!r} does not "
                    f"claim ({', '.join(modules[island.group].parts)}) — an island "
                    "is a piece of its own group's drawing, and a part from outside "
                    "it is a statement about another group"
                ),
                action=(
                    "move the part into the island of the group that draws it, or "
                    "state the group that actually holds it — the page compiles one "
                    "group at a time, so a part from outside would be drawn twice or "
                    "not at all"
                ),
            ))
    if failures:
        return failures
    for module in presentation_spec.modules:
        kids = [island for island in islands if island.group == module.id]
        if not kids:
            failures.append(GrammarFailure(
                category=FAILURE_PRESENTATION_POOR,
                subject=f"modules[{module.id}]",
                detail=(
                    f"module {module.id!r} declares no child island — a group the "
                    "page arranges is laid out as its child islands, so a module "
                    "with no child island would be a group with nowhere to go"
                ),
                action=(
                    "declare the group's child islands (a core island, plus any "
                    "satellites: decoupling, bulk, clock, programming or functional) "
                    "— an archipelago module's parts are exactly the union of its "
                    "islands (§2.3)"
                ),
            ))
            continue
        union = {part_id for kid in kids for part_id in kid.parts}
        unplaced = [part_id for part_id in module.parts if part_id not in union]
        if unplaced:
            failures.append(GrammarFailure(
                category=FAILURE_PRESENTATION_POOR,
                subject=f"modules[{module.id}]",
                detail=(
                    f"module {module.id!r}.parts holds part(s) "
                    f"{', '.join(unplaced)} that no child island places — the child "
                    "islands' union is the module's part list, verbatim"
                ),
                action=(
                    "put every part of the group in exactly one of its child "
                    "islands — a part left out would be laid out against the "
                    "partition with nobody having said where"
                ),
            ))
    shared = set(presentation_spec.shared_parts)
    shared_islands = [
        island.id for island in islands if shared.intersection(island.parts)
    ]
    if shared_islands:
        failures.append(GrammarFailure(
            category=FAILURE_PRESENTATION_POOR,
            subject="islands",
            detail=(
                "island(s) " + ", ".join(repr(name) for name in shared_islands)
                + " hold a declared shared part (sharedParts: "
                + ", ".join(sorted(shared))
                + ") — a shared part is drawn by exactly one group, and an island "
                "of another group would then be a piece with a hole in it"
            ),
            action=(
                "drop the shared part from the island list of the groups that do "
                "not draw it, and state its cross-group connection by label or flag "
                "at the page boundary — shared parts and archipelago islands are two "
                "different statements about one part"
            ),
        ))
    return failures


def _module_view(
    circuit_spec: CircuitSpec, presentation_spec: PresentationSpec, module: PresentationModule,
    owner: Mapping[str, str] | None = None,
) -> tuple[CircuitSpec, PresentationSpec]:
    """The module-local view of both documents, as a *filtered* pair.

    The circuit keeps the module's parts and, for every net, the members that are
    inside: a shared net keeps its id and its class and loses the members that
    belong to other modules, which is exactly what "this drawing only draws these
    parts" means. The presentation keeps one module (this one), the module's own
    grammar and side preferences, and the page-wide facts that still make sense
    inside one group — its port roles, its wiring obligations, its locks.

    An obligation is kept **only for a net this module has two or more members
    of**: "a local topology is wired" (052 sec.5) is a statement about a local
    connection, and a module holding one pin of a shared net has none to protect.
    The cross-module connection of that net is the page's own decision
    (:func:`_net_style`), and the obligation does not decide it — a page-level
    wire is what the `mainPath` mark asks for.

    Filtering is not optional: the grammar binders scope themselves by
    `presentation.modules` (053 sec.3), so a module compiled with the page's whole
    module list would see the chain it is drawing as *split across modules* and
    refuse.

    689: a **declared shared part** is drawn by the one module that owns it
    (:func:`_shared_part_owner` — the first in `modules[]` order), so every other
    module's slice drops it. Before this, both modules drew their own copy of the
    same designator and each wired it into the half it needed; the merge then put
    two `R1`s on the page and the reader's pin table, indexed by designator, kept
    one — the other module's wire ended in air (`dangling-wire-end`, 688's
    reading). The part is pruned here, the other side's connection is the page's
    own (`_net_style`), and `_compile_modules` names the decision in `notes`.
    """
    owner = _shared_part_owner(presentation_spec) if owner is None else owner
    part_ids = {
        part_id for part_id in module.parts
        if owner.get(part_id, module.id) == module.id
    }
    parts = [part for part in circuit_spec.parts if part.id in part_ids]
    nets: list[SpecNet] = []
    for net in circuit_spec.nets:
        members = [member for member in net.members
                   if member.partition(".")[0] in part_ids]
        if not members:
            continue
        nets.append(SpecNet(
            id=net.id,
            cls=net.cls,
            members=members,
            provenance=net.provenance,
            member_provenance={
                member: label for member, label in net.member_provenance.items()
                if member in members
            },
            scope=net.scope,
        ))
    net_ids = {net.id for net in nets}
    sub_circuit = CircuitSpec(
        parts=parts,
        nets=nets,
        nc=[
            SpecNoConnect(pin=item.pin, provenance=item.provenance)
            for item in circuit_spec.nc
            if item.pin.partition(".")[0] in part_ids
        ],
        open_interfaces=[
            SpecOpenInterface(
                net=item.net, direction=item.direction, role=item.role,
                provenance=item.provenance,
                # 088's optional key travels with the interface: the fact "this
                # open end is realised by CN1" is about the module's own
                # connector, and dropping it here would strip exactly the
                # evidence `power-entry` binds its `entry` role from.
                part=item.part,
            )
            for item in circuit_spec.open_interfaces
            if item.net in net_ids
        ],
        operating_conditions=dict(circuit_spec.operating_conditions),
    )
    sub_presentation = PresentationSpec(
        modules=[PresentationModule(
            id=module.id,
            # 689: the module draws only its own parts — a shared part it does not
            # own is a reference, not a second copy (see this function's docstring).
            parts=[part_id for part_id in module.parts if part_id in part_ids],
            role=module.role,
            # 088b's optional `branchOrder` travels with the group for the same
            # reason 088's `openInterfaces[].part` travels with the circuit: the
            # order is this group's own statement about its own branches, and a
            # slice that dropped it would draw the page's inlet in designator
            # order while the standalone module used the stated one. 098's
            # `core` travels for the same reason again: it is the group's own
            # statement of which part the drawing is arranged around, and a page
            # whose module has two multi-pin parts would otherwise come back
            # `facts-missing` about a fact the document states.
            # 689b: a part this module no longer draws leaves its own branch
            # order too — an order naming a branch the drawing does not have
            # would be carried to nobody, and `_compile_modules` names the
            # removal in `notes` rather than doing it silently.
            branch_order=[
                item for item in module.branch_order if item in part_ids
            ],
            core=module.core,
            # 548L: the engineer's free-part declaration is the group's own
            # statement about its own branches (like `branchOrder` and `core`),
            # so a slice that dropped it would draw the page with the strict
            # reading while the standalone module used the declared one.
            # 689b: same rule as `branchOrder` for the engineer's free-part
            # declaration — a pruned part is filtered out and named in `notes`.
            free_parts=[
                item for item in module.free_parts if item in part_ids
            ],
        )],
        main_paths=_module_paths(presentation_spec.main_paths, part_ids, net_ids),
        feedback_paths=_module_paths(
            presentation_spec.feedback_paths, part_ids, net_ids
        ),
        port_roles={
            net_id: role for net_id, role in presentation_spec.port_roles.items()
            if net_id in net_ids
        },
        grammar_ref=module.grammar_ref or presentation_spec.grammar_ref,
        direct_wiring_obligations=[
            DirectWiringObligation(
                nets=[
                    net_id for net_id in item.nets
                    if net_id in net_ids and len(sub_circuit.net(net_id).members) > 1
                ],
                note=item.note,
            )
            for item in presentation_spec.direct_wiring_obligations
            if any(net_id in net_ids for net_id in item.nets)
        ],
        # The stated local exception travels on exactly the same terms (and is
        # filtered by the same member count): a net this module holds one pin of
        # has no local connection for per-pin labels to state, and keeping the
        # entry would make the module's own reference gate refuse a fact that is
        # true of the page, not of this drawing.
        local_label_obligations=[
            LocalLabelObligation(
                nets=[
                    net_id for net_id in item.nets
                    if net_id in net_ids and len(sub_circuit.net(net_id).members) > 1
                ],
                note=item.note,
            )
            for item in presentation_spec.local_label_obligations
            if any(net_id in net_ids for net_id in item.nets)
        ],
        # 053d: a stated text side travels the way every other per-part statement
        # does — only for the parts this module holds. Dropping it here left the
        # page drawing exactly as it drew before the key existed, which made the
        # key a promise only the standalone compile kept.
        part_texts={
            pid: side for pid, side in presentation_spec.part_texts.items()
            if pid in part_ids
        },
        # 053S: the page switch is a property of the page's landing, not of a
        # module's circuit, so it travels to every module's sub-spec unchanged.
        text_placement=presentation_spec.text_placement,
        # 548M: the cluster radii are page-level construction statements, like
        # `textPlacement` — a slice that dropped them handed the module compiler
        # 0/0 while the page stated 120, so the page drew per-pin flags and a
        # standalone compile of the same document drew one flag per cluster.
        # They travel unchanged, and 0.0 (no declaration) stays 0.0.
        rail_cluster_radius=presentation_spec.rail_cluster_radius,
        gnd_cluster_radius=presentation_spec.gnd_cluster_radius,
        # 543B: the service interval is a page-level construction statement, like
        # `textPlacement`. A slice that dropped it would draw the page's shunt at
        # the old ladder distance while a standalone compile used the stated
        # interval — the page and the module would disagree about one document.
        service_layout=presentation_spec.service_layout,
        label_policy=presentation_spec.label_policy,
        side_preferences=presentation_spec.sides_for_module(module),
        # 701A: an archipelago island is a child picture **inside** its group, so
        # the slice carries the group's own child islands and nothing else. The
        # group is then compiled by the existing single-group island path
        # (`drawcompiler._try_island_variants` -> `islandlayout.island_page`), and
        # `compile_page` merges the stamped group pages onto the sheet — the page
        # is still the one drawing, and the group's islands are still the group's.
        # A legacy `islands[]` (520j: no group / owner / kind) is deliberately not
        # carried: the page has always drawn those as one flat group, and this
        # batch changes no byte of that path (536's two readings stay two).
        # A group with one child island is carried like any other, and the
        # ordinary layout path stamps that one declared island on every part
        # (`drawcompiler._build_one_variant`: `single_archipelago` / `group` /
        # `island_id`); a group with two or more islands is packed by
        # `drawcompiler._try_island_variants` -> `islandlayout.island_page`, which
        # stamps each block's island. Either way the group's plan arrives at the
        # page stamped, so the merge below can state the declared partition.
        # `compile_page` refuses a group that cannot be sliced at all (no child
        # island, a foreign group, a part the group does not draw) before any
        # module is compiled; a part pruned by `sharedParts` never reaches an
        # island either (refused for the same reason).
        islands=(
            [
                LayoutIsland(
                    id=island.id,
                    parts=[part for part in island.parts if part in part_ids],
                    role=island.role, name=island.name,
                    group=module.id, owner=island.owner,
                    kind=island.kind, side=island.side,
                )
                for island in presentation_spec.islands or ()
                if island.group == module.id
                and any(part in part_ids for part in island.parts)
            ]
            if presentation_spec.is_archipelago
            else None
        ),
        # Module locks only: a page lock is measured on a page the module
        # compile does not have, and it is honoured by the placement (the
        # module's origin), never by bending the module's own drawing (057 sec.3).
        user_locks=[
            lock for lock in presentation_spec.user_locks
            if lock.part_id in part_ids and not lock.is_page
        ],
        # 548B2: an arm travels only when this module owns **both** of its parts.
        # A slice that carried half an arm would hand the module compiler an arm
        # whose other part it never draws; a slice that dropped a same-module arm
        # would draw the module as if the document had not named it. The
        # cross-module case never reaches a slice: `compile_page` refuses it by
        # name (V7) on the whole documents before any module is compiled.
        series_branches=[
            branch for branch in presentation_spec.series_branches
            if set(branch.parts) <= part_ids
        ],
        # 548D3X3B: a panel group travels **whole or not at all**. `compile_page`
        # refuses a cross-module group by name before any module is compiled
        # (P2), so a slice that sees only some of its branches is a page that
        # was never validated — and half a panel handed to a module compiler is
        # a group the document did not declare. The test is the group's own
        # branch parts, so a module holding none of them drops the group too.
        panel_groups=[
            PanelGroup(
                id=group.id, side=group.side, columns=group.columns,
                branches=tuple(
                    PanelBranch(
                        from_net=branch.from_net, to_net=branch.to_net,
                        part=branch.part,
                    )
                    for branch in group.branches
                ),
            )
            for group in getattr(presentation_spec, "panel_groups", ())
            if all(branch.part in part_ids for branch in group.branches)
        ],
        # 548J-A: a service group is a **joint seat and flag domain** — its
        # hosts, poses, terminal rows, flags and text are solved together — so
        # it travels whole or not at all, on exactly the terms a panel group
        # does. The page's own checks refuse a cross-module group by name
        # before any module is compiled, so a slice that saw only some of a
        # group's branches is a page that was never validated, and half a group
        # is a group the document did not declare. The test is the group's own
        # branch parts, so a module holding none of them drops the group too.
        #
        # Nothing else travels: side, pose, terminal row, pitch, flag sites,
        # text and frame are the interpreter's, derived from `CircuitSpec` +
        # profile + the candidate, and a slice has no coordinate to carry.
        service_groups=[
            ServiceGroup(
                id=group.id,
                branches=tuple(
                    PanelBranch(
                        from_net=branch.from_net, to_net=branch.to_net,
                        part=branch.part,
                    )
                    for branch in group.branches
                ),
            )
            for group in getattr(presentation_spec, "service_groups", ())
            if all(branch.part in part_ids for branch in group.branches)
        ],
        # 548P104: each explicit pin group is validated against the whole page
        # before slicing, then carried whole to the one module that owns it.
        flag_share_groups=[
            FlagShareGroups(
                net=declaration.net,
                groups=tuple(
                    members for members in declaration.groups
                    if all(member.partition(".")[0] in part_ids
                           for member in members)
                ),
            )
            for declaration in getattr(
                presentation_spec, "flag_share_groups", ())
            if declaration.net in net_ids and any(
                all(member.partition(".")[0] in part_ids for member in members)
                for members in declaration.groups
            )
        ],
    )
    return sub_circuit, sub_presentation


def _module_paths(
    paths: Sequence[PresentationPath], part_ids: set[str], net_ids: set[str]
) -> list[PresentationPath]:
    """Paths cut down to the steps this module holds (a path may span modules).

    A step outside the module is dropped rather than passed on: the module
    compiler checks every path step against its own circuit, and a step naming
    another module's part would come back as `facts-missing` about a part the
    module legitimately does not draw.
    """
    out: list[PresentationPath] = []
    for path in paths:
        chain = [
            step for step in path.chain
            if (step.partition(":")[2] in part_ids
                if step.startswith("part:") else step.partition(":")[2] in net_ids)
        ]
        if not chain:
            continue
        out.append(PresentationPath(id=path.id, chain=chain, note=path.note))
    return out


def _dropped_declaration_notes(
    presentation_spec: PresentationSpec, owner: Mapping[str, str]
) -> list[str]:
    """Declarations that stop travelling once a shared part is pruned (689).

    `seriesBranches`, `panelGroups` and `serviceGroups` are carried to a module
    **whole or not at all** (`_module_view`), and the page's own validators accept
    them on the documents as written — a claim spanning two modules would be
    refused there by name. When one of the claim's parts is a shared part drawn by
    the other module, the written claim still spans two modules while the drawn one
    no longer does, so the group travels to no module: nothing is drawn and nothing
    was said. Named here rather than silently dropped; only claims that actually
    name a shared part are reported (an unrelated claim is unaffected).
    """
    effective = _effective_parts(presentation_spec, owner)
    drawn_sets = list(effective.values())
    out: list[str] = []

    def dropped(label: str, parts: Sequence[str]) -> None:
        if not any(part_id in owner for part_id in parts):
            return
        if any(set(parts) <= drawn for drawn in drawn_sets):
            return
        out.append(
            f"{PAGE_COMPILER_NAME}: {label} names {', '.join(parts)} and the "
            f"declared shared part ({', '.join(sorted(part for part in parts if part in owner))}) "
            "is drawn once by its owning module, so no module holds all of them any "
            "more — the declaration is dropped for this page instead of being "
            "carried to the module that no longer draws it"
        )

    for branch in presentation_spec.series_branches:
        dropped(f"seriesBranches[{'+'.join(branch.parts)}]", list(branch.parts))
    for group in getattr(presentation_spec, "panel_groups", ()):
        dropped(
            f"panelGroups[{group.id}]",
            [branch.part for branch in group.branches],
        )
    for group in getattr(presentation_spec, "service_groups", ()):
        dropped(
            f"serviceGroups[{group.id}]",
            [branch.part for branch in group.branches],
        )
    # 689b (audit 4.3): `branchOrder` and `freeParts` are the module's **own**
    # statements and `_module_view` carries them with the group, so a part the
    # module no longer draws is filtered out of them there. Named here rather than
    # silently: an order that lost an entry is a different drawing than the one
    # the document wrote, and the reader has to be able to see which part left and
    # who draws it now.
    for module in presentation_spec.modules:
        pruned = sorted(
            part_id for part_id in set(module.parts)
            if owner.get(part_id, module.id) != module.id
        )
        if not pruned:
            continue
        for label, listed in (
            ("branchOrder", list(module.branch_order)),
            ("freeParts", list(module.free_parts)),
        ):
            removed = [part_id for part_id in listed if part_id in pruned]
            if not removed:
                continue
            out.append(
                f"{PAGE_COMPILER_NAME}: modules[{module.id}].{label} names "
                + ", ".join(removed)
                + f" and module {owner[removed[0]]!r} draws "
                + ("it" if len(removed) == 1 else "them")
                + f", so the entry is filtered out of module {module.id!r}'s slice "
                "and the rest of the order is kept as written"
            )
    # 689b (audit 4.3): an explicit flag share group is validated on the page and
    # then carried to the one module holding **every** member of it, so pruning a
    # shared part narrows it, and can empty it. Both are named, per module: a group
    # that lost a member states a share the drawing no longer has, and a group with
    # no member left would be dropped without a word.
    for declaration in getattr(presentation_spec, "flag_share_groups", ()):
        for module in presentation_spec.modules:
            drawn = effective[module.id]
            kept = [
                members for members in declaration.groups
                if all(member.partition(".")[0] in drawn for member in members)
            ]
            if len(kept) == len(declaration.groups):
                continue
            lost = sorted({
                member for members in declaration.groups
                for member in members
                if member.partition(".")[0] not in drawn
            })
            if not kept:
                out.append(
                    f"{PAGE_COMPILER_NAME}: flagShareGroups[{declaration.net}] is "
                    f"dropped for module {module.id!r}: every member of its "
                    f"{len(declaration.groups)} group(s) is outside this module "
                    f"after the pruning ({', '.join(lost)}), and a flag share with "
                    "no member left would state a connection the drawing does not "
                    "have"
                )
            else:
                out.append(
                    f"{PAGE_COMPILER_NAME}: flagShareGroups[{declaration.net}] is "
                    f"narrowed on module {module.id!r}: "
                    f"{len(declaration.groups) - len(kept)} of its "
                    f"{len(declaration.groups)} group(s) name {', '.join(lost)}, "
                    "which this module does not draw — the kept group(s) flag only "
                    "the members this module has"
                )
    return out


def _compile_modules(
    ctx: _Context, result: PageCompileResult
) -> list[GrammarFailure]:
    """Compile every module with a call into the single-module pipeline.

    A module that cannot be drawn is reported **against that module** and the
    modules that are fine are not blamed (056 sec.5): the failure carries the
    module's own category — its grammar's `circuit-invalid`, or the geometry
    pipeline's `layout-unsat` — with the module named in the subject and in the
    first line of the detail.
    """
    module_budget = ctx.budget.module_budget
    # 515A hole 1: the flag gate counts ground domains on the **page**, so the
    # set is derived once here from the page's whole circuit and handed to every
    # module compile — a module-local circuit keeps only its own grounds (the
    # view filters the nets), and a module with a single ground would otherwise
    # always see one domain and draw its SEC_GND with the shared PWR-GND glyph
    # (see ``drawcompiler._ground_domains``).
    ground_domains = frozenset(
        drawcompiler._ground_domain(net.id)
        for net in ctx.circuit.nets if net.cls == "gnd"
    )
    # 689b pass 1: every module drawn exactly as it declares itself — one
    # `drawcompiler.compile` call per module, in `modules[]` order, the same call
    # the pre-689b page made. The owners of the declared shared parts can only be
    # decided *after* this, because the rule reads each holder's own grammar
    # bindings (:func:`_shared_part_decisions`).
    for module in ctx.modules:
        _compile_one(ctx, result, module, {}, ground_domains)
    decisions = _shared_part_decisions(ctx.presentation, ctx.results)
    owner = {part_id: item.owner for part_id, item in decisions.items()}
    # The page's effective division is over the parts each module **actually
    # draws** — the same owner map the module views are cut with — so it is filled
    # in here and not in `_Context`'s constructor.
    ctx.nets_by_module = _nets_by_module(ctx.circuit, ctx.presentation, owner)
    if not owner:
        # No declared shared part: pass 1 *was* the page. No second compilation of
        # any module and no extra `drawcompiler.compile` call, so the default
        # path's cost (and its answer) is unchanged, byte for byte.
        return _module_failures(ctx, {})
    # 689: the page draws a declared shared part **once**. The decision is named —
    # part, owner, why it is the owner (689b: its own grammar's binding, else
    # `modules[]` order), and every module it was pruned from.
    result.notes.extend(_shared_part_notes(ctx, decisions, owner))
    refused: dict[str, GrammarFailure] = {}
    # 689b pass 2: only the modules that must **lose** a pruned part are compiled
    # again, with the owner map the rest of the page uses — never with their own
    # reading of "who draws this".
    for module in ctx.modules:
        if not any(owner.get(part_id, module.id) != module.id
                   for part_id in module.parts):
            continue
        # 689: `core` is the group's own statement of the part its drawing is
        # arranged around. A shared part pruned from this module makes that
        # statement self-contradictory ("arranged around it" but "does not draw
        # it"), so it is refused by name instead of being dropped in silence.
        if module.core is not None and owner.get(module.core) not in (None, module.id):
            decision = decisions[module.core]
            refused[module.id] = GrammarFailure(
                category=FAILURE_PRESENTATION_POOR,
                subject=module.core,
                detail=(
                    f"modules[{module.id}].core names {module.core}, which is a "
                    "declared shared part (sharedParts) drawn by module "
                    f"{decision.owner!r} — {decision.reason()}, so module "
                    f"{module.id!r} does not draw {module.core} and cannot be "
                    "arranged around it"
                ),
                action=(
                    f"drop {module.core} from modules[{module.id}].parts, or state "
                    "a `core` this module actually draws — the owner is the module "
                    "whose own grammar binds the part, so merely listing it first "
                    "no longer decides the drawing"
                ),
            )
            ctx.results.pop(module.id, None)
            result.modules.pop(module.id, None)
            ctx.views.pop(module.id, None)
            continue
        _compile_one(ctx, result, module, owner, ground_domains)
    return _module_failures(ctx, refused)


def _compile_one(
    ctx: _Context,
    result: PageCompileResult,
    module: PresentationModule,
    owner: Mapping[str, str],
    ground_domains: frozenset[str],
) -> None:
    """Compile one module through the single-module pipeline, in place (689b).

    `owner` is the shared-part map the slice must be cut with: `{}` for pass 1 (the
    module draws everything it declares, exactly as before 689) and the page's
    decided map for pass 2 (a part another module owns is not drawn here). The
    result is stored in `ctx.views`, `ctx.results` and `result.modules` together,
    so a re-compiled module cannot leave a stale view or a stale result behind.
    """
    sub_circuit, sub_presentation = _module_view(
        ctx.circuit, ctx.presentation, module, owner
    )
    ctx.views[module.id] = (sub_circuit, sub_presentation)
    compiled = drawcompiler.compile(
        sub_circuit,
        sub_presentation,
        ctx.book,
        _module_budget_for(ctx.budget.module_budget, ctx.budget),
        page_ground_domains=ground_domains,
        page_net_members={net.id: len(net.members) for net in ctx.circuit.nets},
    )
    ctx.results[module.id] = compiled
    result.modules[module.id] = compiled


def _module_failures(
    ctx: _Context, refused: Mapping[str, GrammarFailure]
) -> list[GrammarFailure]:
    """Every module's refusal, in `modules[]` order, read from the final results.

    A module that could not be drawn is reported **against that module** and the
    modules that are fine are not blamed (056 sec.5): the failure carries the
    module's own category — its grammar's `circuit-invalid`, or the geometry
    pipeline's `layout-unsat` — with the module named in the subject and in the
    first line of the detail.

    689b: the list is built *after* both passes, from what the page ended up with.
    Pass 2 may replace a module's result and a `core` refusal removes it, so a
    module that was re-compiled successfully cannot leave its pass-1 failure
    behind, and a refused one cannot be listed as drawn.
    """
    failures: list[GrammarFailure] = []
    for module in ctx.modules:
        if module.id in refused:
            failures.append(refused[module.id])
            continue
        compiled = ctx.results.get(module.id)
        if compiled is None or compiled.ok:
            continue
        first = compiled.failures[0] if compiled.failures else None
        grammar = module.grammar_ref or ctx.presentation.grammar_ref
        failures.append(GrammarFailure(
            category=first.category if first is not None else FAILURE_LAYOUT_UNSAT,
            subject=f"modules[{module.id}]",
            detail=(
                f"module {module.id!r} (grammar {grammar!r}) could not be drawn: "
                + (first.detail if first is not None else "no reason was recorded")
                + f" [{compiled.categories() or 'no category'} · "
                f"{len(compiled.failures)} failure(s), {len(compiled.rejected)} "
                "variant(s) refused inside the module]"
            ),
            action=(
                first.action if first is not None and first.action else
                "fix this module's own circuit or presentation; the other modules "
                "are not involved in this refusal"
            ),
        ))
    return failures


def _shared_part_notes(
    ctx: _Context,
    decisions: Mapping[str, _SharedPartDecision],
    owner: Mapping[str, str],
) -> list[str]:
    """Name every declared shared part, its owner, why, and where it was pruned.

    One note per (part, pruned module) — the reader is entitled to see which
    reading decided the drawing (689b: the owner's own grammar binding, or the
    `modules[]` order fallback) — plus :func:`_dropped_declaration_notes` for the
    page-level declarations that stop travelling once the part is pruned.
    """
    notes: list[str] = []
    for part_id in sorted(decisions):
        decision = decisions[part_id]
        claimants = decision.claimants
        for module_id in claimants:
            if module_id == decision.owner:
                continue
            notes.append(
                f"{PAGE_COMPILER_NAME}: {part_id} is declared shared in sharedParts "
                f"and is claimed by modules "
                + ", ".join(repr(name) for name in claimants)
                + f"; {decision.reason()} — so {decision.owner!r} draws {part_id} "
                f"once on the page and module {module_id!r} pruned it, stating the "
                "connection by name (label/flag/wire), never a second copy of the "
                "part"
            )
    notes.extend(_dropped_declaration_notes(ctx.presentation, owner))
    return notes



def _module_budget_for(
    module_budget: drawcompiler.CompileBudget, page_budget: PageCompileBudget
) -> drawcompiler.CompileBudget:
    """The module compile's budget: the caller's, with the page taken out of it.

    A module is compiled *without* a page and *without* keep-outs. It has to be:
    the module's frame is what the page places, so the module's drawing must
    define its own extent — compiled against the sheet it would be anchored to
    the sheet's corner, every module on top of every other. The grid is the
    page's, because the placement and the cross-module wires run on that lattice.
    """
    return drawcompiler.CompileBudget(
        page_box=None,
        keepouts=(),
        grid=page_budget.grid,
        min_candidates=module_budget.min_candidates,
        max_candidates=module_budget.max_candidates,
        spacing_ladder=module_budget.spacing_ladder,
        channel=module_budget.channel,
        lane=module_budget.lane,
        stub=module_budget.stub,
        high_fanout=module_budget.high_fanout,
        near_limit=module_budget.near_limit,
        gnd_flag=module_budget.gnd_flag,
        power_flag_prefix=module_budget.power_flag_prefix,
        # 053d fix r1: `compile_page` states the document's flag lead limit on
        # `module_budget`, and this builder rebuilds the budget field by field.
        # Leaving this one out made `flagLeadLimit` a promise kept only on paper:
        # every module still searched inside the 60-unit default while the
        # plan's digest named the larger value.
        flag_lead_limit=module_budget.flag_lead_limit,
        # 053f: the ground-clustering radius travels with the other switches —
        # a page that states it must not lose it when a module's budget is
        # rebuilt field by field.
        gnd_cluster_radius=module_budget.gnd_cluster_radius,
        # 548M: the rail radius is the same kind of switch and is rebuilt by the
        # same field-by-field loop — leaving it out of this builder put the
        # declared 120 back to 0 one frame before the module compile.
        rail_cluster_radius=module_budget.rail_cluster_radius,
    )


# ------------------------------------------------ stage 3: orders and variants


def _flow_fills_every_module(presentation: PresentationSpec) -> bool:
    """Whether the stated flow is **one chain over every module** of the page.

    543G-7: a flow is an ordering hint until it names the whole page. When every
    module is on it, has at most one predecessor and at most one successor, and
    the edges number one fewer than the modules, the document has stated the
    page's **reading order** outright — and then the grid follows it down a
    column (:func:`_arrange`, ``reading_bands``), instead of walking left to
    right and putting the last module back under the first one.

    A page whose flow leaves modules off (an attached decoupling pair, a lamp,
    a header that is not on the path) is *not* this case: its sequence is a
    partial order among others and keeps 056's fill, so its frames do not move.
    """
    ids = [module.id for module in presentation.modules]
    if len(ids) < 2 or not presentation.flow:
        return False
    edges = [
        (edge.from_module, edge.to_module) for edge in presentation.flow
    ]
    named = {name for edge in edges for name in edge}
    if named != set(ids) or len(edges) != len(ids) - 1:
        return False
    out_degree: dict[str, int] = {}
    in_degree: dict[str, int] = {}
    for source, target in edges:
        out_degree[source] = out_degree.get(source, 0) + 1
        in_degree[target] = in_degree.get(target, 0) + 1
    return (
        all(value <= 1 for value in out_degree.values())
        and all(value <= 1 for value in in_degree.values())
    )


def _placement_orders(ctx: _Context) -> list[tuple[str, ...]]:
    """The module sequences the page may be placed in, deterministically.

    Every sequence that respects the flow (056 sec.2: "flow 给出偏序，不做全排列
    爆炸"), enumerated in a fixed order and cut at :data:`MAX_ORDERS`; a page that
    states no flow is read in module-name order, which is the fallback the task
    book fixes ("无 flow 边时按模块名排序兜底"). A page that states
    ``moduleOrder`` uses that one sequence — it is the author's placement
    statement, not a second flow, and the parser has already checked it is a
    permutation of the modules.
    """
    if ctx.presentation.module_order:
        return [tuple(ctx.presentation.module_order)]
    names = sorted(module.id for module in ctx.modules)
    edges = [
        (edge.from_module, edge.to_module) for edge in ctx.presentation.flow
        if edge.from_module in set(names) and edge.to_module in set(names)
    ]
    if not edges:
        return [tuple(names)]
    out: list[tuple[str, ...]] = []

    def walk(done: tuple[str, ...], left: tuple[str, ...]) -> None:
        if len(out) >= MAX_ORDERS:
            return
        if not left:
            out.append(done)
            return
        for name in left:
            blocked = any(
                target == name and source in left for source, target in edges
            )
            if blocked:
                continue
            walk(done + (name,), tuple(item for item in left if item != name))
            if len(out) >= MAX_ORDERS:
                return

    walk((), tuple(names))
    return out or [tuple(names)]


#: How many topological orders of the flow are enumerated. Six is far more than
#: the candidate window (8 pages at most) needs, and the cut keeps a page with
#: many modules from
#: enumerating factorially many orders (056 sec.2's "不做全排列爆炸").
MAX_ORDERS = 6


@dataclass(frozen=True)
class _Variant:
    """One point of the finite page search.

    ``reading_bands`` says how the grid is filled: **down a column, then the next
    column** (543G-7) instead of left to right, row by row. Both fills put the
    same modules in the same grid; only the slot the *sequence* walks through
    changes, so it is a property of the page (its stated reading direction), not
    of one module.

    ``compact`` (548D3X §30C) says the page's frames are packed by
    :mod:`boardwise.engines.pagepacking` instead of arranged on the grid. The
    order is still the document's priority sequence, and ``columns``/``rung``
    carry no meaning for it: a compact page reads its directions from the frames
    it actually placed, not from a grid shape. The flag is what makes the
    variant's label distinguishable in the rejection trail, and what tells the
    port stage that no grid adjacency exists to be read.
    """

    generation: int
    order: tuple[str, ...]
    columns: int
    rung: float
    reading_bands: bool = False
    compact: bool = False

    @property
    def label(self) -> str:
        if self.compact:
            return (
                f"arrangement=compact generation={self.generation} "
                f"order={'/'.join(self.order)}"
            )
        return (
            f"generation={self.generation} columns={self.columns} "
            f"gap={self.rung:g}x order={'/'.join(self.order)}"
            + (" reading=down-columns" if self.reading_bands else "")
        )


def _variants(
    orders: Sequence[tuple[str, ...]], count: int, budget: PageCompileBudget,
    *, columns_hint: int | None = None, reading_bands: bool = False,
    compact: bool = False,
) -> list[_Variant]:
    """The finite search space, in a fixed order and cut at `max_variants`.

    Generation is the outer loop: the first variants use every module's own best
    drawing, and the second generation uses each module's runner-up, so "the page
    needs a different module drawing" is reachable without a product over
    modules. Columns then run from one to the module count (a stack, a row, and
    everything between), and the gap ladder gives a crowded page more room.
    A stated ``moduleColumns`` replaces that column sweep with the one grid shape
    the author asked for.

    ``reading_bands`` is set by the caller for a page that states both
    ``moduleColumns`` and a ``flow``: the columns are then the page's reading
    bands, and the flow's own sequence is walked **down** one band and on into
    the next (:func:`_arrange`). A page that states neither keeps the row-major
    fill it has always had, so old inputs are placed byte for byte as before.

    ``compact`` prepends one packed variant per (generation, order) to the same
    finite list — the document asked for a packed page, so a packed page is what
    is tried first — and the historical grid variants follow it as the fallback.
    The list is still cut at ``budget.max_variants`` and still generated in a
    fixed sequence, so the search stays finite and deterministic. A document
    that does not state the strategy never enters this branch, and its variant
    list, labels and order are exactly the ones it had.
    """
    variants: list[_Variant] = []
    if compact:
        for generation in (0, 1):
            for order in orders:
                variants.append(_Variant(
                    generation=generation, order=order,
                    columns=max(1, len(order)), rung=1.0, compact=True,
                ))
                if len(variants) >= budget.max_variants:
                    return variants
    column_choices = (
        (min(columns_hint, count),) if columns_hint else range(1, count + 1)
    )
    for generation in (0, 1):
        for order in orders:
            for columns in column_choices:
                for rung in budget.gap_ladder:
                    variants.append(_Variant(
                        generation=generation, order=order, columns=columns,
                        rung=float(rung), reading_bands=reading_bands,
                    ))
                    if len(variants) >= budget.max_variants:
                        return variants
    return variants


# --------------------------------------------- stage 4: ports, frames, places


@dataclass
class _Assembled:
    """One module assembled for one variant: its ports and the box it occupies."""

    module: PresentationModule
    #: The module's own drawing, with the page's port work applied to it. All
    #: coordinates are still module-local; the placement translates it.
    plan: LayoutPlan
    #: The digest of the module's own compiled drawing *before* the page
    #: re-expressed its boundary nets — what the page document records as the
    #: internal plan it came from.
    internal_sha256: str
    ports: list[PagePort]
    frame: Box


@dataclass(frozen=True)
class _Attachment:
    """One module the page must place beside its host instead of on its own (053c).

    ``gap`` is the document's requested clear space. The pair it names is exempt
    from the page's module gap (053K): the document already says how close the
    two frames belong, so the placement keeps ``gap`` and no floor is applied —
    every *other* pair of frames keeps the page's gap, which is why the host is
    arranged with its attached side reserved.
    """

    module: str
    host: str
    side: str
    gap: float


def _attachments(presentation: PresentationSpec) -> list[_Attachment]:
    """The document's attach statements, in module order (empty for most pages)."""
    out: list[_Attachment] = []
    for module in presentation.modules:
        attach = module.attach
        if attach is None:
            continue
        out.append(_Attachment(
            module=module.id, host=attach.to, side=attach.side, gap=attach.gap,
        ))
    return out


def _shift_box(box: Box, dx: float, dy: float) -> Box:
    return (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)


def _frame_gap(left: Box, right: Box) -> float:
    """Edge-to-edge distance, the number :mod:`readability` compares to the gap.

    The same measure as `readability._box_gap` (hypot of the two axis gaps, 0
    when they overlap), because the arithmetic is not the point — the threshold
    it is compared to is the checker's, and this compiler has to keep the frame
    it places *above* that threshold rather than trust the rounding.
    """
    dx = max(left[0] - right[2], right[0] - left[2], 0.0)
    dy = max(left[1] - right[3], right[1] - left[3], 0.0)
    return math.hypot(dx, dy)


def _attach_shift(
    host: Box, module: Box, side: str, gap: float, grid: float
) -> tuple[float, float]:
    """Module-local translation putting ``module``'s frame on ``side`` of ``host``.

    y grows upwards, so "below" is the host's ``y0`` and the attached frame's top
    edge (``y2``) lands ``separation`` under it. ``separation`` is the document's
    own ``gap``: an attach pair states its clear space, and that is the space the
    page keeps (053K) — a document asking for 10 gets 10 even on a page whose
    module gap is 40, because the checker exempts this one pair and no other
    (`readability._check_frame_separation` reads the same relation). Area overlap
    is still refused, and the separation below only ever grows to clear the
    lattice, never shrinks.

    The coordinates are snapped to the compilation lattice, then the axis that
    carries the separation is re-checked: rounding a frame coordinate can move
    the two frames a step *closer*, and the fix is one lattice step further away,
    never a narrower gap.
    """
    separation = float(gap)
    if side == "bottom":
        dx = (host[0] + host[2]) / 2 - (module[0] + module[2]) / 2
        dy = host[1] - separation - module[3]
        dx, dy = _snap(dx, grid), _snap(dy, grid)
        while host[1] - (module[3] + dy) < separation - 1e-9:
            dy -= grid
    elif side == "top":
        dx = (host[0] + host[2]) / 2 - (module[0] + module[2]) / 2
        dy = host[3] + separation - module[1]
        dx, dy = _snap(dx, grid), _snap(dy, grid)
        while (module[1] + dy) - host[3] < separation - 1e-9:
            dy += grid
    elif side == "left":
        dy = (host[1] + host[3]) / 2 - (module[1] + module[3]) / 2
        dx = host[0] - separation - module[2]
        dx, dy = _snap(dx, grid), _snap(dy, grid)
        while host[0] - (module[2] + dx) < separation - 1e-9:
            dx -= grid
    else:  # "right" — the parser has already refused every other side
        dy = (host[1] + host[3]) / 2 - (module[1] + module[3]) / 2
        dx = host[2] + separation - module[0]
        dx, dy = _snap(dx, grid), _snap(dy, grid)
        while (module[0] + dx) - host[2] < separation - 1e-9:
            dx += grid
    return dx, dy


def _attached_placement(
    ctx: _Context,
    assembled: Sequence[_Assembled],
    variant: _Variant,
    attachments: Sequence[_Attachment],
) -> tuple[
    list[_Assembled], _Variant, dict[str, tuple[float, float]], dict[str, str]
]:
    """Which modules the grid arranges, and how the attached ones sit beside them.

    The host is arranged with a frame that already **covers** its attached
    module (the union of the two local frames at their attached offset): the grid
    reserves the space once, for both, so the attached module cannot land on a
    neighbour or off the sheet because the grid was computed without it. The
    frames that end up in the page document are still the two real ones — see
    :func:`_settle_attached`, which derives the attached origin from the host's
    placed origin with the same offset and stores each module's own frame.
    """
    by_id = {item.module.id: item for item in assembled}
    shifts: dict[str, tuple[float, float]] = {}
    hosts: dict[str, str] = {}
    widened: dict[str, Box] = {}
    for attach in attachments:
        host = by_id[attach.host]
        module = by_id[attach.module]
        shift = _attach_shift(
            host.frame, module.frame, attach.side, attach.gap, ctx.budget.grid,
        )
        shifts[attach.module] = shift
        hosts[attach.module] = attach.host
        widened[attach.host] = _union([
            host.frame, _shift_box(module.frame, shift[0], shift[1]),
        ])
    placement = [
        _Assembled(
            module=item.module, plan=item.plan, internal_sha256=item.internal_sha256,
            ports=item.ports, frame=widened.get(item.module.id, item.frame),
        )
        for item in assembled
        if item.module.id not in shifts
    ]
    order = tuple(name for name in variant.order if name not in shifts)
    return placement, replace(
        variant, order=order, columns=max(1, min(variant.columns, len(order))),
    ), shifts, hosts


def _settle_attached(
    ctx: _Context,
    by_id: Mapping[str, _Assembled],
    attachments: Sequence[_Attachment],
    shifts: Mapping[str, tuple[float, float]],
    hosts: Mapping[str, str],
    offsets: dict[str, tuple[float, float]],
    placed_frames: dict[str, Box],
) -> GrammarFailure | None:
    """Give every attached module its page origin, then verify the pair fits.

    The origin is the host's placed origin plus the module-local offset the
    attach computed — one translation, the same one that widened the host's
    arrangement frame — so the gap the placement promises is the gap the checker
    measures. Two things are then *reported*, never repaired by a silent move: a
    frame off the page (the attach asks for room the sheet does not have) and a
    frame closer than the page's module gap to a module the grid placed (the
    neighbour has to move, not the attached module's stated side). Both name the
    attached module, its host and the module it collides with.

    053K: the host is *not* one of those neighbours. The attach pair states its
    own clear space, so the page's module gap does not police it — the pair is
    admitted however close the document asked to put it, as long as the two
    frames do not share area. Area overlap stays a refusal, reported against the
    host like any other collision; every other module keeps the page gap.
    """
    page = ctx.budget.page_box
    assert page is not None  # `_check_budget` refuses a page without one
    inner = _page_inner(page, ctx.budget)
    sides = {item.module: item.side for item in attachments}
    for name in sorted(shifts):
        origin = (
            offsets[hosts[name]][0] + shifts[name][0],
            offsets[hosts[name]][1] + shifts[name][1],
        )
        offsets[name] = origin
        placed_frames[name] = _shift_box(by_id[name].frame, origin[0], origin[1])
    # The grid arranged the host with the *widened* frame (host plus the side the
    # attached module occupies), so the frame it hands back is that reservation
    # box, not the host's own. The page document states each module's real frame —
    # the two frames the checker then measures against each other — so the host is
    # restored to its own drawing here, at the origin the grid gave it.
    for name in sorted(set(hosts.values())):
        host_frame = by_id[name].frame
        placed_frames[name] = _shift_box(
            host_frame, offsets[name][0], offsets[name][1],
        )
    for name in sorted(shifts):
        host = hosts[name]
        frame = placed_frames[name]
        if (
            frame[0] < inner[0] - 1e-6 or frame[1] < inner[1] - 1e-6
            or frame[2] > inner[2] + 1e-6 or frame[3] > inner[3] + 1e-6
        ):
            return GrammarFailure(
                category=FAILURE_LAYOUT_UNSAT,
                subject=f"modules[{name}] + modules[{host}]",
                detail=(
                    f"module {name!r} is attached to {host!r} on its "
                    f"{sides[name]!r} side, and the frame that placement gives it "
                    f"{_box_text(frame)} leaves the page's drawing area "
                    f"{_box_text(inner)} — the attached module is placed beside "
                    "its host, so the host has to leave room for it on that side"
                ),
                action=(
                    "move the host (a page lock or a larger page), attach on the "
                    "other side, or state a gap the page can keep — the module is "
                    "not moved onto the page silently"
                ),
            )
        for other in sorted(placed_frames):
            if other == name:
                continue
            if other == host:
                # The attach pair states its own gap, so only area overlap is
                # refused here — the same strict test the grid uses elsewhere.
                if not _overlaps(frame, placed_frames[other]):
                    continue
                return GrammarFailure(
                    category=FAILURE_LAYOUT_UNSAT,
                    subject=f"modules[{name}] + modules[{host}]",
                    detail=(
                        f"module {name!r} is attached to {host!r} on its "
                        f"{sides[name]!r} side, and that placement puts its frame "
                        f"{_box_text(frame)} on the host's own frame "
                        f"{_box_text(placed_frames[other])} — the pair states its "
                        "own gap, but two frames still cannot share canvas"
                    ),
                    action=(
                        "attach the module on another side, or state a gap and a "
                        "module drawing that do not overlap — the frames are not "
                        "untangled silently"
                    ),
                )
            gap = _frame_gap(frame, placed_frames[other])
            if gap <= ctx.budget.module_gap - 1e-6:
                return GrammarFailure(
                    category=FAILURE_LAYOUT_UNSAT,
                    subject=f"modules[{name}] + modules[{other}]",
                    detail=(
                        f"module {name!r} is attached to {host!r} on its "
                        f"{sides[name]!r} side, and that placement puts its frame "
                        f"{_box_text(frame)} {gap:g} canvas units from module "
                        f"{other!r}'s {_box_text(placed_frames[other])}; the page's "
                        f"module gap is {ctx.budget.module_gap:g}, and two modules' "
                        "annotations need that clear space"
                    ),
                    action=(
                        "attach the module on another side, state a larger page, "
                        "or move the module it collides with — the attached frame "
                        "is not nudged off the side the document asked for"
                    ),
                )
    return None


def _assemble(
    ctx: _Context, variant: _Variant
) -> tuple[
    PageLayoutPlan | None, GrammarFailure | None, list[str],
    tuple[float, float] | None, str,
]:
    """One variant -> one gated page, or the measured reason there is none.

    The stages after the placement are shared by both arrangements and live in
    :func:`_finish`; the placement itself is the one thing the two do differently.
    A grid variant (:func:`_place`) reads a slot from the sequence and a column
    count; a compact variant (:func:`_compact_assembly`) asks
    :func:`pagepacking.pack_frames` where the frames go, and rebuilds the ports
    from the frames that answer produced until the two agree. Nothing below the
    placement — the attach settle, the merge, the wires, the two gates — knows
    which arrangement put the frames where they are.
    """
    if variant.compact:
        placed = _compact_assembly(ctx, variant)
        if placed.failure is not None:
            return None, placed.failure, [], placed.need, placed.kind
        return _finish(ctx, variant, placed)

    index = {name: position for position, name in enumerate(variant.order)}
    assembled: list[_Assembled] = []
    sources: dict[str, LayoutPlan] = {}
    for module in ctx.modules:
        candidates = ctx.results[module.id].candidates
        source = candidates[min(variant.generation, len(candidates) - 1)]
        sources[module.id] = source
        plan = _copy_plan(source)
        ports, failure = _module_ports(ctx, module, plan, variant, index)
        if failure is not None:
            return None, failure, [], None, ""
        assembled.append(_Assembled(
            module=module,
            plan=plan,
            internal_sha256=source.geometry_sha256(),
            ports=ports,
            frame=_module_frame(plan, ctx.book, ctx.budget.frame_padding),
        ))
    by_id = {item.module.id: item for item in assembled}

    # 053c: an `attach` module is placed by its host, not by the grid. The grid
    # arranges the host with a frame that already reserves the attached module's
    # side (so nothing lands on it), and the attached origin is derived from the
    # host's placed origin afterwards.
    attachments = _attachments(ctx.presentation)
    shifts: dict[str, tuple[float, float]] = {}
    hosts: dict[str, str] = {}
    placement: list[_Assembled] = list(assembled)
    place_variant = variant
    if attachments:
        placement, place_variant, shifts, hosts = _attached_placement(
            ctx, assembled, variant, attachments
        )

    locked, failure = _lock_origins(ctx, variant, sources)
    if failure is not None:
        return None, failure, [], None, KIND_PAGE_LOCK_CONTRADICTION
    if shifts:
        # An attached module's place is its host's side, so a page lock on the
        # module itself cannot also derive its origin. It is not dropped from the
        # page's checks: `_page_presentation_view` still translates it with the
        # offset this placement gives the module, and the nine report a lock the
        # attach does not honour.
        locked = {name: value for name, value in locked.items() if name not in shifts}

    offsets, placed_frames, failure, need, kind = _place(
        placement, place_variant, ctx.budget, locked
    )
    if failure is not None:
        return None, failure, [], need, kind
    if shifts:
        failure = _settle_attached(
            ctx, by_id, attachments, shifts, hosts, offsets, placed_frames,
        )
        if failure is not None:
            return None, failure, [], need, ""
    return _finish(
        ctx, variant,
        _Placed(
            assembled=assembled, by_id=by_id, offsets=offsets,
            frames=placed_frames, attachments=attachments, shifts=shifts,
            hosts=hosts,
        ),
    )


@dataclass
class _Placed:
    """One arrangement's answer: where each module's frame and drawing sit.

    The modules carry their own (already copied) plans and ports; the frames are
    in page coordinates; an attached module's origin is derived from its host's,
    and ``shifts``/``hosts`` say which module is placed by which. Both
    arrangements hand the rest of the pipeline this one object, so the stages
    that judge the page read one shape rather than two.
    """

    assembled: list[_Assembled]
    by_id: dict[str, _Assembled]
    offsets: dict[str, tuple[float, float]]
    frames: dict[str, Box]
    attachments: list[_Attachment]
    shifts: dict[str, tuple[float, float]]
    hosts: dict[str, str]
    failure: GrammarFailure | None = None
    need: tuple[float, float] | None = None
    kind: str = ""


def _finish(
    ctx: _Context, variant: _Variant, placed: _Placed
) -> tuple[
    PageLayoutPlan | None, GrammarFailure | None, list[str], None, str,
]:
    """Everything after the placement: wires, relocation, the plan, the two gates.

    Extracted unchanged (548D3X §30C) so the compact arrangement can share it:
    two copies of this stage would be two places where a page could be built one
    way for the grid and another way for the packer.
    """
    assembled = placed.assembled
    by_id = placed.by_id
    offsets = placed.offsets
    placed_frames = placed.frames
    attachments = placed.attachments
    index = {name: position for position, name in enumerate(variant.order)}
    drawn = _merge(by_id, variant.order, offsets)
    wired = _wire_shared_nets(ctx, variant, index, by_id, drawn, placed_frames)
    if isinstance(wired, GrammarFailure):
        return None, wired, [], None, ""
    drawn = wired

    # 053W: a native-mode page must not deliver a flag with a conductor drawn
    # through its glyph. The whole page is assembled here, so this is the first
    # point at which the question "is any wire through this flag" can be asked
    # about the *final* drawing; a flag that cannot be placed legally refuses the
    # page rather than being left on the wire (`_relocate_native_flags`).
    relocation_notes: list[str] = []
    frames = dict(placed_frames)
    moved = _relocate_native_flags(ctx, drawn, frames, by_id)
    if isinstance(moved, GrammarFailure):
        return None, moved, [], None, ""
    relocation_notes = moved
    placed_frames = frames

    # 053Z: a visible `native` name is printed at its box, so the box must stand
    # on its own carrier's axis. Same place in the pipeline, same reason: the
    # page exists here, and the gate below plus `_native_attribute_moves` must
    # measure the box this pass leaves — not an earlier reservation.
    reseated, failure = _reseat_native_labels(ctx, drawn)
    if failure is not None:
        return None, failure, [], None, FAILURE_LAYOUT_UNSAT
    relocation_notes = relocation_notes + list(reseated or ())

    merged = LayoutPlan(
        source=LayoutSource(
            circuit_sha256=ctx.circuit.sha256(),
            presentation_sha256=ctx.presentation.sha256(),
        ),
        parts=drawn.parts,
        segments=drawn.segments,
        junctions=drawcompiler.wire_junctions(drawn.segments),
        labels=drawn.labels,
        power_symbols=drawn.symbols,
        texts=drawn.texts,
        notes=[
            f"merged by {PAGE_COMPILER_NAME} from {len(assembled)} module "
            "drawing(s), each compiled by the single-module compiler",
            "module origins are the page's placement; the frames are in the page "
            "document, not in the drawing the editor sees",
            "the page states each net that spans modules the same way at every "
            "end: a label, a flag, or one whole wire on a main-path edge",
            *relocation_notes,
        ],
    )
    # 701A: the merged page's declared partition has to **be** the document's.
    # 536 put this check on one group's island page (`drawcompiler`), because a
    # group is where the stamps are first made; a page that assembles one group
    # per module is the first drawing where all of them meet, so the same check
    # runs here on the merged plan and the **whole** presentation. The group
    # compiles cannot see each other: a merge that lost a group's island, doubled
    # a part or re-derived a stamp would leave every group legal and the page
    # wrong — which is the failure mode the declaration exists to prevent. It sits
    # before the gate because it is not a readability finding: identity is not
    # graded, it is either the declared one or the page is not this document's.
    from boardwise.core.archipelago import validate_archipelago_plan

    try:
        validate_archipelago_plan(merged, ctx.presentation)
    except ValueError as exc:
        return None, GrammarFailure(
            category=FAILURE_PRESENTATION_POOR,
            subject="islands",
            detail=(
                "the assembled page does not carry the declared archipelago "
                f"partition: {exc}"
            ),
            action=(
                "the group compiles and the merge are what produce the stamps, so a "
                "mismatch means the slices and the presentation's islands[] "
                "disagree — fix the group slicing or the declaration, and never "
                "re-stamp a part to make the page validate (§2.3)"
            ),
        ), [], None, ""

    page = PageLayoutPlan(
        plan=merged,
        modules=[
            PageModule(
                id=item.module.id,
                grammar_ref=(
                    item.module.grammar_ref or ctx.presentation.grammar_ref
                ),
                parts=list(item.module.parts),
                origin=offsets[item.module.id],
                frame=placed_frames[item.module.id],
                internal_geometry_sha256=item.internal_sha256,
                ports=sorted(
                    drawn.ports[item.module.id], key=lambda port: port.net
                ),
            )
            for item in assembled
        ],
        flow=list(ctx.presentation.flow),
        page_box=ctx.budget.page_box,
        notes=[
            f"{PAGE_COMPILER_NAME} variant {variant.label}",
            "one port per shared net per module; ports are the points at which a "
            "module states a net to the page (a label's anchor, a flag's anchor, "
            "or a whole cross-module wire's end)",
            *[
                f"module {attach.module} is attached to {attach.host} on its "
                f"{attach.side} side: the page places it beside the host's placed "
                f"frame, keeping the document's {attach.gap:g} canvas units of "
                f"clear space (attach pair exempt from the page's module gap of "
                f"{ctx.budget.module_gap:g}; every other pair keeps it, and an "
                "overlap is still refused)"
                for attach in attachments
            ],
        ],
    )
    return _gate(ctx, variant, page, assembled, offsets)


def _compact_assembly(ctx: _Context, variant: _Variant) -> _Placed:
    """A packed page: real frames, real ports, replayed until they agree.

    The order of work is the one 548D3X §30C states, and each step exists because
    the previous one is wrong without it:

    1. **Ports first, from clean copies.** Every round starts from the module's own
       compiled candidate again (:func:`_copy_plan`), so a round never inherits a
       label or a flag an earlier round added — no accumulated port tables.
    2. **Frames from those ports.** A page port adds a label or a flag to the
       module's drawing, and that changes the module's frame; the packer must see
       the frame *with* its ports, not the candidate's own.
    3. **Attach, then pack.** An attached module is not packed — its host is packed
       with a frame that already reserves the attach side (:func:`_attached_placement`),
       and its origin is derived from the host's afterwards (:func:`_settle_attached`).
       The packer therefore sees one placeholder box per attach pair, never two.
    4. **Direction from the placed frames.** ``_module_ports``' historical
       direction reads a *grid* slot; a packed page has no grid, so the direction
       of each port is derived from the frames the packer actually placed —
       towards its unique partner, or towards the nearest one when a net reaches
       more than two modules.
    5. **Replay until the ports follow the placement.** Changing a direction can
       move a label, which moves a frame, which can change a direction. The round
       is accepted only when the directions derived from the placement are the
       ones that produced it — a fixed point. A cycle is refused by name
       (:data:`KIND_PACKING_OSCILLATION`) and an unsettled replay at
       :data:`MAX_COMPACT_REPLAY` by another (:data:`KIND_PACKING_NO_FIXED_POINT`);
       neither state is delivered, because the two states state one net two ways.
    """
    attachments = _attachments(ctx.presentation)
    locks = ctx.presentation.page_locks()
    if locks:
        # The packer's whole answer is the origin it computed. A page lock states
        # an origin, so the two cannot both be honoured — and honouring the lock
        # by moving the frame afterwards is exactly the "事后挪 frame" §30C forbids.
        return _Placed(
            assembled=[], by_id={}, offsets={}, frames={},
            attachments=attachments, shifts={}, hosts={},
            failure=GrammarFailure(
                category=FAILURE_PRESENTATION_POOR,
                subject=_lock_name(locks[0]),
                detail=(
                    f"{variant.label}: the page states both a page lock and "
                    "pageArrangement.strategy='compact'. A compact page derives "
                    "every module origin from the frames it packs, so there is no "
                    "stated origin the lock could keep, and moving a frame onto the "
                    "lock point after the packing would be a coordinate this page "
                    "did not compute"
                ),
                action=(
                    "drop pageArrangement (the grid honours page locks), or drop "
                    "the page lock — a compact page is packed, not pinned"
                ),
            ),
            kind=KIND_PACKING_LOCKED,
        )
    sources: dict[str, LayoutPlan] = {}
    for module in ctx.modules:
        candidates = ctx.results[module.id].candidates
        sources[module.id] = candidates[min(variant.generation, len(candidates) - 1)]

    directions = _seed_directions(ctx, variant)
    replay: list[dict[tuple[str, str], tuple[float, float]]] = []
    need: tuple[float, float] | None = None
    for _round in range(MAX_COMPACT_REPLAY):
        assembled, by_id, failure = _compact_modules(
            ctx, variant, sources, directions,
        )
        if failure is not None:
            return _Placed(
                assembled=assembled, by_id=by_id, offsets={}, frames={},
                attachments=attachments, shifts={}, hosts={}, failure=failure,
            )
        placement, place_variant, shifts, hosts = (
            _attached_placement(ctx, assembled, variant, attachments)
            if attachments else (list(assembled), variant, {}, {})
        )
        offsets, frames, failure, need, kind = _compact_place(
            placement, place_variant, ctx.budget,
        )
        if failure is not None:
            return _Placed(
                assembled=assembled, by_id=by_id, offsets=offsets, frames=frames,
                attachments=attachments, shifts=shifts, hosts=hosts,
                failure=failure, need=need, kind=kind,
            )
        if shifts:
            failure = _settle_attached(
                ctx, by_id, attachments, shifts, hosts, offsets, frames,
            )
            if failure is not None:
                return _Placed(
                    assembled=assembled, by_id=by_id, offsets=offsets, frames=frames,
                    attachments=attachments, shifts=shifts, hosts=hosts,
                    failure=failure, need=need,
                )
        derived = _placed_directions(ctx, frames)
        if derived == directions:
            return _Placed(
                assembled=assembled, by_id=by_id, offsets=offsets, frames=frames,
                attachments=attachments, shifts=shifts, hosts=hosts, need=need,
            )
        if any(previous == derived for previous in replay):
            return _Placed(
                assembled=assembled, by_id=by_id, offsets=offsets, frames=frames,
                attachments=attachments, shifts=shifts, hosts=hosts, need=need,
                failure=_unsettled_ports(
                    variant, "oscillates", _moved_ports(derived, directions),
                ),
                kind=KIND_PACKING_OSCILLATION,
            )
        replay.append(derived)
        directions = derived
    return _Placed(
        assembled=[], by_id={}, offsets={}, frames={},
        attachments=attachments, shifts={}, hosts={}, need=need,
        failure=_unsettled_ports(
            variant, "has not settled",
            _moved_ports(replay[-1], replay[-2]) if len(replay) > 1 else [],
        ),
        kind=KIND_PACKING_NO_FIXED_POINT,
    )


def _compact_modules(
    ctx: _Context,
    variant: _Variant,
    sources: Mapping[str, LayoutPlan],
    directions: Mapping[tuple[str, str], tuple[float, float]],
) -> tuple[list[_Assembled], dict[str, _Assembled], GrammarFailure | None]:
    """One replay round: clean module copies, their ports, their frames.

    ``sources`` is the module candidates this variant's generation chose — never
    a plan an earlier round edited — so the round's frames are the candidate's
    drawing plus **this** round's ports and nothing else.
    """
    index = {name: position for position, name in enumerate(variant.order)}
    assembled: list[_Assembled] = []
    for module in ctx.modules:
        source = sources[module.id]
        plan = _copy_plan(source)
        ports, failure = _module_ports(
            ctx, module, plan, variant, index, directions=directions,
        )
        if failure is not None:
            return assembled, {}, failure
        assembled.append(_Assembled(
            module=module,
            plan=plan,
            internal_sha256=source.geometry_sha256(),
            ports=ports,
            frame=_module_frame(plan, ctx.book, ctx.budget.frame_padding),
        ))
    return assembled, {item.module.id: item for item in assembled}, None


def _compact_place(
    placement: Sequence[_Assembled],
    variant: _Variant,
    budget: PageCompileBudget,
) -> tuple[
    dict[str, tuple[float, float]], dict[str, Box], GrammarFailure | None,
    tuple[float, float] | None, str,
]:
    """Where the packer puts these frames, translated back into module origins.

    The packer is asked with the **page's own** numbers — ``budget.module_gap``,
    ``budget.grid``, ``budget.keepouts`` and :func:`_page_inner` — and never with a
    smaller gap invented here. The one addition is the lattice step the grid
    arrangement also adds (``rung * module_gap + grid`` at rung 1): every module
    origin is snapped to the compilation lattice so a module's pin tips stay on
    one lattice, and snapping can move two frames at most half a step closer, so
    packing at ``module_gap + grid`` is what keeps the *delivered* pair at or above
    ``module_gap`` — the checker's threshold, not a relaxed one.

    ``unsat``, ``truncated`` and ``rejected`` keep their own names: the first says
    this discrete corner space holds no packing, the second says the search ran out
    of its node or time budget (687: whichever bound the caller stated, or the
    packer's own default when the caller stated neither), the third says the packer
    refused its input. None of them is delivered as a partial or overlapping page —
    the packer returns no placements on a refusal, and this function returns no
    offsets.

    The answer is *checked*, not trusted (548D3X §30C: the packer's answer is not
    a hint). A packed frame that leaves the page it was asked about is refused by
    name (:data:`KIND_PACKING_REJECTED`) rather than pulled back inside: pulling
    would turn a broken answer into a page the packer never computed. Frames that
    touch each other are *not* pre-refused here — :func:`_gate`'s page checker owns
    that judgement (`module-frame-overlap`), and it is the one place a page is
    allowed to be refused for it.
    """
    page = budget.page_box
    assert page is not None  # `_check_budget` refuses a page without one
    inner = _page_inner(page, budget)
    local = {item.module.id: item.frame for item in placement}
    order = tuple(name for name in variant.order if name in local)
    gap = budget.module_gap + budget.grid
    packed = pagepacking.pack_frames(
        local, order, inner,
        gap=gap, grid=budget.grid, keepouts=budget.keepouts,
        **_packing_bounds(budget),
    )
    if not packed.ok:
        return {}, {}, _packing_failure(variant, packed, budget, inner, local), None, (
            _PACKING_KINDS.get(packed.status, KIND_PACKING_REJECTED)
        )
    missing = sorted(set(local) - set(packed.frames))
    outside = sorted(
        name for name, box in packed.frames.items()
        if (
            box[0] < inner[0] - 1e-6 or box[1] < inner[1] - 1e-6
            or box[2] > inner[2] + 1e-6 or box[3] > inner[3] + 1e-6
        )
    )
    if missing or outside:
        named = outside or missing
        return {}, {}, GrammarFailure(
            category=FAILURE_LAYOUT_UNSAT,
            subject=f"modules[{named[0]}]",
            detail=(
                f"{variant.label}: the packer answered `packed` but its answer "
                "leaves the page it was asked about — "
                + (
                    f"module(s) {', '.join(repr(name) for name in outside)} placed at "
                    + ", ".join(
                        f"{name} {_box_text(packed.frames[name])}" for name in outside
                    )
                    + f", outside the usable area {_box_text(inner)}"
                    if outside else
                    f"it stated no frame for module(s) "
                    + ", ".join(repr(name) for name in missing)
                )
                + " — a packed frame is not pulled back onto the page silently, "
                "because that would deliver a page the packer never computed"
            ),
            action=(
                "report this run: the packer broke its own contract and the page "
                "compiler refuses the answer rather than repairing it"
            ),
        ), None, KIND_PACKING_REJECTED
    offsets: dict[str, tuple[float, float]] = {}
    frames: dict[str, Box] = {}
    for item in placement:
        box = packed.frames[item.module.id]
        dx = _snap(box[0] - item.frame[0], budget.grid)
        dy = _snap(box[1] - item.frame[1], budget.grid)
        offsets[item.module.id] = (dx, dy)
        frames[item.module.id] = _shift_box(item.frame, dx, dy)
    offsets, frames = _pull_inside(offsets, frames, inner, budget.grid)
    # Snapping and the rigid pull can each touch paper the packer avoided; both
    # are reported rather than repaired by narrowing a gap or moving one frame.
    for kept, keepout in enumerate(budget.keepouts):
        for name in sorted(frames):
            if _overlaps(frames[name], keepout):
                return {}, {}, GrammarFailure(
                    category=FAILURE_LAYOUT_UNSAT,
                    subject=f"modules[{name}] + keepouts[{kept}]",
                    detail=(
                        f"{variant.label}: the packing put module {name!r} clear of "
                        f"keepouts[{kept}] {_box_text(keepout)}, and snapping the "
                        f"module origin to the {budget.grid:g}-unit lattice moved its "
                        f"frame to {_box_text(frames[name])} onto it — the module is "
                        "not nudged off the keep-out silently"
                    ),
                    action=(
                        "move the keep-out, state a page whose free area has room "
                        "for the frame beside it, or state a page grid the frame's "
                        "own drawing sits on"
                    ),
                ), None, KIND_PACKING_UNSAT
    occupied = _union(frames.values())
    inset = _frame_inset(budget)
    need = (
        occupied[2] - occupied[0] + 2 * inset,
        occupied[3] - occupied[1] + 2 * inset,
    )
    return offsets, frames, None, need, ""


#: The packer's statuses as the page compiler's own refusal kinds.
_PACKING_KINDS = {
    pagepacking.STATUS_UNSAT: KIND_PACKING_UNSAT,
    pagepacking.STATUS_TRUNCATED: KIND_PACKING_TRUNCATED,
    pagepacking.STATUS_REJECTED: KIND_PACKING_REJECTED,
}


def _packing_bounds(budget: PageCompileBudget) -> dict[str, object]:
    """The two packing bounds a caller may state, forwarded only when stated (687).

    ``pagepacking.pack_frames`` has bounded its search by ``max_nodes`` since
    before 686 and by ``time_budget_s`` since 686, but the page layer forwarded
    neither, so a page-level compile could not be bounded at all. The defaults
    stay the packer's own: a bound left ``None`` is **not passed**, which is what
    keeps ``PageCompileBudget()`` byte-identical to the pre-687 page instead of
    restating 20000 here (a second copy of the default would drift).

    A stated value is handed over unchecked on purpose — the packer validates its
    own arguments and refuses an unusable one as ``rejected`` / ``invalid-argument``,
    which is the same refusal every other bad input gets.
    """
    bounds: dict[str, object] = {}
    if budget.packing_max_nodes is not None:
        bounds["max_nodes"] = budget.packing_max_nodes
    if budget.packing_time_budget_s is not None:
        bounds["time_budget_s"] = budget.packing_time_budget_s
    return bounds


def _packing_failure(
    variant: _Variant,
    packed: pagepacking.PackingResult,
    budget: PageCompileBudget,
    inner: Box,
    local: Mapping[str, Box],
) -> GrammarFailure:
    """One packer refusal, in words that keep its three answers apart.

    A truncated search is *not* a proof of unsat: the message says so, and asks for
    the run to be reported rather than for a smaller page. An ``unsat`` names the
    frames and the area it tried them in, so a caller can change one of the two.

    687: *which* bound stopped a truncated search is the packer's own reading — 686
    made its ``detail`` say "stopped on time" or "within max_nodes", both under the
    one ``budget-exhausted`` code. The page layer therefore quotes the packer's
    action line for a truncated answer instead of asserting a node budget: before
    687 it said "the node budget ran out" even when the stop was the clock, which is
    a claim this layer cannot check.
    """
    shapes = ", ".join(
        f"{name} {_box_text(box)}" for name, box in sorted(local.items())
    )
    reason = packed.failure.detail if packed.failure is not None else "no detail"
    code = packed.failure.code if packed.failure is not None else packed.status
    # 636A-03: the packer is the only layer that knows *which input* it refused, so
    # a `rejected` answer carries the packer's own author-facing sentence (a reversed
    # keep-out is the author's typo, not our defect — telling them to report a bug
    # points the fix at the wrong address). ``unsat`` is about the sheet rather than
    # an input, and the page layer owns the sheet's knobs, so it keeps its own
    # wording there. A truncated search (687) is the third case: the bound is the
    # packer's and so is the sentence.
    if packed.status == pagepacking.STATUS_TRUNCATED:
        # 687: 686 made the detail say *which* bound stopped the search ("stopped
        # on time" vs "within max_nodes"), under one `budget-exhausted` code. The
        # action is the packer's too, so the page layer quotes it instead of
        # asserting a node budget it cannot check — before 687 this branch said
        # "the node budget ran out" even when the clock was what stopped it.
        # Nothing below names a bound: this fallback is reached only by a packer
        # answer that carries no usable failure at all.
        action = (
            packed.failure.action
            if packed.failure is not None and packed.failure.action
            else "report this run: the packing search stopped before it proved "
            "anything, which is not a proof that no packing exists — or state a "
            "larger page and fewer modules, which shrinks the space searched"
        )
    elif packed.status == pagepacking.STATUS_UNSAT:
        action = (
            "shrink the module that carries the most drawing, enlarge the page, "
            "move the keep-out that takes the room, or split the page — the frames "
            "are rigid bodies and no gap is narrowed to make them fit"
        )
    else:
        action = (
            packed.failure.action
            if packed.failure is not None and packed.failure.action
            else "the packer refused an input it did not name: report this run"
        )
    return GrammarFailure(
        category=(
            FAILURE_PRESENTATION_POOR
            if packed.status == pagepacking.STATUS_TRUNCATED
            else FAILURE_LAYOUT_UNSAT
        ),
        subject="page",
        detail=(
            f"{variant.label}: pageArrangement.strategy='compact' could not pack "
            f"{len(local)} frame(s) ({shapes}) into the page's usable area "
            f"{_box_text(inner)} at a {budget.module_gap:g}-unit module gap on the "
            f"{budget.grid:g}-unit lattice — packer status {packed.status!r} "
            f"(code {code!r}): {reason}"
        ),
        action=action,
    )


def _seed_directions(
    ctx: _Context, variant: _Variant
) -> dict[tuple[str, str], tuple[float, float]]:
    """The first round's port directions, from the document's order alone.

    A packed page has no grid to read, and the first round has no placement
    either. The seed therefore uses only what the document states — the priority
    sequence — and the replay replaces it with directions derived from real
    frames. It is a *seed*, not an arrangement: no frame is placed from it, and a
    seed that the first packing contradicts is simply replaced (and the page is
    built again from clean copies until the two agree).
    """
    rank = {name: position for position, name in enumerate(variant.order)}
    out: dict[tuple[str, str], tuple[float, float]] = {}
    for net_id in sorted(ctx.nets_by_module):
        owners = ctx.nets_by_module[net_id]
        if len(owners) < 2:
            continue
        for name in owners:
            later = any(
                rank.get(other, -1) > rank.get(name, -1)
                for other in owners if other != name
            )
            out[(name, net_id)] = (1.0, 0.0) if later else (-1.0, 0.0)
    return out


def _placed_directions(
    ctx: _Context, frames: Mapping[str, Box]
) -> dict[tuple[str, str], tuple[float, float]]:
    """Each port's direction, read from the frames the page actually placed.

    A shared net's port faces its partner: the unique other module when the net
    reaches exactly two, and otherwise the nearest of them (ties broken by name,
    so the answer does not depend on mapping order). The direction is the dominant
    axis of the two frames' centre distance, which is what a leader drawn from
    inside one frame to the other one actually follows — not a slot in a grid that
    this page never used.
    """
    out: dict[tuple[str, str], tuple[float, float]] = {}
    for net_id in sorted(ctx.nets_by_module):
        owners = ctx.nets_by_module[net_id]
        if len(owners) < 2:
            continue
        for name in owners:
            partners = [other for other in owners if other != name]
            chosen = min(
                partners,
                key=lambda other: (
                    pagepacking.frame_gap(frames[name], frames[other]), other,
                ),
            )
            out[(name, net_id)] = _towards(frames[name], frames[chosen])
    return out


def _towards(source: Box, target: Box) -> tuple[float, float]:
    """The cardinal direction from one placed frame's centre to another's."""
    dx = ((target[0] + target[2]) - (source[0] + source[2])) / 2.0
    dy = ((target[1] + target[3]) - (source[1] + source[3])) / 2.0
    if abs(dx) >= abs(dy):
        return (1.0, 0.0) if dx >= 0.0 else (-1.0, 0.0)
    return (0.0, 1.0) if dy >= 0.0 else (0.0, -1.0)


def _moved_ports(
    derived: Mapping[tuple[str, str], tuple[float, float]],
    used: Mapping[tuple[str, str], tuple[float, float]],
) -> list[tuple[str, str]]:
    """The ports whose direction the next round asked for and the last did not."""
    return sorted(
        (module, net)
        for (module, net), direction in derived.items()
        if used.get((module, net)) != direction
    )


def _unsettled_ports(
    variant: _Variant,
    behaviour: str,
    moved: Sequence[tuple[str, str]],
) -> GrammarFailure:
    """The named refusal for a compact page whose ports do not hold still.

    ``moved`` lists the ports whose direction the last round asked for and the
    next round did not keep: the concrete evidence that the replay is cycling,
    rather than a claim that "the page did not converge".
    """
    named = ""
    if moved:
        shown = ", ".join(f"{module}.{net}" for module, net in moved[:4])
        named = (
            f" The port(s) that changed sides: {shown}"
            + (", …" if len(moved) > 4 else "")
        )
    return GrammarFailure(
        category=FAILURE_PRESENTATION_POOR,
        subject="pageArrangement.strategy=compact",
        detail=(
            f"{variant.label}: the compact page {behaviour} where its ports face. "
            "A port's statement moves the frame it is drawn in, and that frame is "
            "what the direction is read from, so the round after it asks for another "
            "side." + named + " — the page is refused rather than delivered from one "
            "of the two states, because the two state one net two different ways"
        ),
        action=(
            "drop pageArrangement (the grid states one direction) or remove the "
            "shared net that makes the port move — a page whose ports oscillate is "
            "not a page that was packed"
        ),
    )


def _copy_plan(plan: LayoutPlan) -> LayoutPlan:
    """A working copy of a module's drawing.

    The page re-expresses a module's boundary net on the way to the page (a flag
    becomes a label, a label gives way to a whole wire), and it must not touch the
    `CompileResult` the caller may still be holding: the module compile's answer
    is evidence about one group, and the page's edits are the page's.
    """
    return LayoutPlan(
        source=LayoutSource(
            circuit_sha256=plan.source.circuit_sha256,
            presentation_sha256=plan.source.presentation_sha256,
        ),
        parts=[
            LayoutPart(
                part_id=item.part_id, symbol_ref=item.symbol_ref,
                symbol_hash=item.symbol_hash, x=item.x, y=item.y,
                rotation=item.rotation, mirror=item.mirror, reference=item.reference,
                # 536: the copy is the module's own drawing, so a part's group and
                # island travel with it — a page made from a stamped plan must not
                # be the place where the ownership is dropped.  Nothing is filled
                # in: an unstamped part copies as unstamped.
                group=item.group, island=item.island,
            )
            for item in plan.parts
        ],
        segments=[
            LayoutSegment(net=item.net, points=list(item.points))
            for item in plan.segments
        ],
        junctions=[],
        labels=[
            LayoutLabel(
                net=item.net, text=item.text, bbox=item.bbox, x=item.x, y=item.y,
                rotation=item.rotation, part_id=item.part_id, stub=item.stub,
                stub_min=item.stub_min, row_model=item.row_model,
                # 053T: a module's label text mode travels with the copy — dropping
                # it here made a native page silently read as the old wire-name
                # drawing, which is the one thing the switch must not degrade to.
                text_mode=item.text_mode,
            )
            for item in plan.labels
        ],
        power_symbols=[
            LayoutPowerSymbol(
                symbol_ref=item.symbol_ref, symbol_hash=item.symbol_hash,
                net=item.net, x=item.x, y=item.y, rotation=item.rotation,
            )
            for item in plan.power_symbols
        ],
        texts=[
            LayoutText(
                kind=item.kind, text=item.text, bbox=item.bbox,
                part_id=item.part_id, x=item.x, y=item.y, rotation=item.rotation,
            )
            for item in plan.texts
        ],
        notes=list(plan.notes),
    )


# ----------------------------------------------------------- stage 4a: ports


def _module_ports(
    ctx: _Context,
    module: PresentationModule,
    plan: LayoutPlan,
    variant: _Variant,
    index: Mapping[str, int],
    *,
    directions: Mapping[tuple[str, str], tuple[float, float]] | None = None,
) -> tuple[list[PagePort], GrammarFailure | None]:
    """How this module states each shared net to the page.

    One port per shared net, and the port is what the *page* needs: the point at
    which the module's own drawing carries that net (a pin tip, a label's anchor,
    a flag's anchor), plus the kind of statement the page decided for the net
    globally. Where the module's drawing already says something of the other kind
    for that net, the page rewrites it at the same point — see the module
    docstring's third decision.

    ``directions`` (548D3X §30C) is the compact arrangement's own answer:
    ``(module, net) -> which way that port faces``, derived from the frames the
    packer placed. When it is given, the grid formula is not consulted at all —
    a packed page has no columns to read a direction from, and inventing one
    would be the fake adjacency §30C refuses. When it is ``None`` (every page
    that does not state `pageArrangement`) the historical formula runs untouched.
    """
    occupied = _module_boxes(plan, ctx.book)
    pins = _pin_points(plan, ctx.book)
    out: list[PagePort] = []
    for net_id in ctx.shared_nets(module.id):
        style, reason = _net_style(ctx, variant, net_id, index)
        plan.notes.append(f"net {net_id}: {reason}")
        if directions is not None:
            direction = directions[(module.id, net_id)]
        else:
            direction = _port_direction(
                index[module.id], variant.columns, len(variant.order),
                _has_later_partner(ctx, net_id, module.id, index),
            )
        members, member_failure = _port_members(ctx, plan, module, net_id)
        if member_failure is not None:
            return [], member_failure
        point = _port_point(members, pins, direction)
        if point is None:
            return [], GrammarFailure(
                category=FAILURE_LAYOUT_UNSAT,
                subject=f"modules[{module.id}]",
                detail=(
                    f"module {module.id!r} holds net {net_id!r} but its drawing has "
                    "no placed pin of that net, so the page has nothing to state the "
                    "net at"
                ),
                action=(
                    "report this run: a module that draws a net without its pins is "
                    "a compiler defect"
                ),
            )
        preferred = direction
        if style == PAGE_PORT_LABEL and not any(
            item.net == net_id for item in plan.labels
        ):
            point, preferred = _label_port_point(
                plan, net_id, members, pins, point, direction, occupied
            )
        port, failure = _port(
            ctx, module, plan, net_id, style, point, preferred, occupied, pins
        )
        if failure is not None:
            return [], failure
        assert port is not None
        # Which module this port talks to. One partner when the net reaches exactly
        # two modules (the case a page-level connection is drawn for); empty when
        # it reaches more, because then there is no single other side and a
        # fabricated one would be a fact the page cannot support.
        owners = ctx.nets_by_module[net_id]
        partner = (
            next((name for name in owners if name != module.id), "")
            if len(owners) == 2
            else ""
        )
        out.append(PagePort(
            module=port.module, net=port.net, kind=port.kind, x=port.x, y=port.y,
            partner=partner,
        ))
    return sorted(out, key=lambda item: item.net), None


def _net_style(
    ctx: _Context, variant: _Variant, net_id: str, index: Mapping[str, int]
) -> tuple[str, str]:
    """``(label | flag, why)`` for one shared net, for this arrangement.

    Two questions, both 056 sec.2's, with 069 sec.7's edit to the first:

    1. a **bus** — a ground, and now *any* power net — is expressed by its flag at
       every end (053 sec.7: it may never grow into a page-wide wire tree). 岳
       reads a rail by its flag (「P23 5V部分为什么不给旗标？」: a rail the page states
       by text alone is the defect), and the fan-out threshold that used to let a
       small rail be named is gone.
    2. otherwise the two ends are **named**, and the page's own consistency rule
       makes them both labels or both flags.

    **No net is a wire any more (700AN).** The old third answer — a `mainPath`
    edge between two adjacent modules drawn end to end — is gone: a page never
    draws a conductor between two islands (S-15 / multi-island sec.7), and
    :func:`compile_page` now refuses a page-level `mainPath` mark before any
    geometry is placed. Keeping a branch here that could still return
    :data:`PAGE_PORT_WIRE` would leave the forbidden conductor one code path away
    from a drawing, so the branch and its `main_path_wire` question were removed
    together. :data:`PAGE_PORT_WIRE` stays in the vocabulary only because the port
    record and its callers still name the three styles a page can carry in older
    layout plans.

    This function adds only what is *this arrangement's* — the flag the library
    actually carries.
    """
    net = ctx.circuit.net(net_id)
    if net is not None and _is_bus(net):
        profile, ref = _flag_profile(ctx, net)
        if profile is None:
            return (
                PAGE_PORT_LABEL,
                f"the library carries no flag symbol {ref!r}, so this bus is "
                "named by labels at both ends (one style throughout)",
            )
        return (
            PAGE_PORT_FLAG,
            f"a bus of {len(net.members)} member(s) is expressed by its flag at "
            "every end (053 sec.7: it may never become a page-wide wire tree; "
            "069 sec.7: a rail is a bus at any fan-out)",
        )
    return (
        PAGE_PORT_LABEL,
        "a net that crosses a module boundary is named at each end "
        "(labelPolicy.crossModule is 'label'; 700AN: a page never draws a "
        "cross-island conductor, so no mark can make it a wire)",
    )


def _port(
    ctx: _Context,
    module: PresentationModule,
    plan: LayoutPlan,
    net_id: str,
    style: str,
    point: tuple[float, float],
    direction: tuple[float, float],
    occupied: list[Box],
    pins: Mapping[str, tuple[float, float]],
) -> tuple[PagePort | None, GrammarFailure | None]:
    """State one net on the page, rewriting the module's own statement if needed.

    ``point`` is the port's conductor (a pin tip of one of the net's members).
    Whenever the module's current statement has to give way, the page's new one is
    put at a point the module's wiring still holds *afterwards* — never at a flag's
    anchor or a tap stub's end whose wire the rewrite takes away, because a name
    that touches no conductor is a name that connects nothing.
    """
    tips = {_round(candidate) for candidate in pins.values()}
    labels = [item for item in plan.labels if item.net == net_id]
    symbols = [item for item in plan.power_symbols if item.net == net_id]

    if style in (PAGE_PORT_WIRE, PAGE_PORT_FLAG):
        stray = [
            item for item in labels if _round((item.x, item.y)) not in tips
        ]
        if stray:
            return None, GrammarFailure(
                category=FAILURE_PRESENTATION_POOR,
                subject=f"modules[{module.id}]",
                detail=(
                    f"net {net_id!r} is stated inside module {module.id!r} at "
                    f"{_point_text((stray[0].x, stray[0].y))}, which is not one of "
                    "the net's pin tips — the statement sits at the end of the "
                    "module's own wire (a tap stub), so restating the boundary "
                    "connection there would either drop the wire the grammar "
                    "promises or leave a wire the name no longer holds"
                ),
                action=(
                    "drop the mainPath mark for this edge (a name is then the "
                    "connection), or restate this module's own tap so its label is "
                    "not the only thing holding its stub — the page neither "
                    "downgrades a main-path edge quietly nor drops a promised wire"
                ),
            )

    if style == PAGE_PORT_WIRE:
        _drop_statements(plan, net_id)
        return PagePort(
            module=module.id, net=net_id, kind=PAGE_PORT_WIRE,
            x=point[0], y=point[1],
        ), None

    if style == PAGE_PORT_LABEL:
        if labels:
            # 543D-2: the page states the net at a label the reader can **see**.
            # A module may hold a hidden duplicate (`native-hidden`, 053V) at the
            # extreme point the port used to pick; naming the port there left the
            # printed statement nowhere. Visible labels are preferred; a module
            # with no visible one keeps the old choice.
            shown = [
                item for item in labels
                if item.text_mode != TEXT_MODE_NATIVE_HIDDEN
            ]
            pool = shown or labels
            anchor = _extreme_anchor([(item.x, item.y) for item in pool], direction)
            # 053X: the label this port names is the module's statement of the net,
            # so under `native-attr` the host must print **its** row at that box.
            # A label the module already marked keeps its reading — including
            # `native-hidden`, which this page may not turn visible.
            chosen = next(
                item for item in pool
                if _round((item.x, item.y)) == _round(anchor)
            )
            _native_text_mode(ctx, chosen)
            return PagePort(
                module=module.id, net=net_id, kind=PAGE_PORT_LABEL,
                x=anchor[0], y=anchor[1],
            ), None
        if symbols:
            _drop_statements(plan, net_id)
        label, failure = _add_label(
            plan, net_id, point, direction, occupied,
            native=_native_text_placement(ctx),
        )
        if failure is not None:
            return None, failure
        assert label is not None
        return PagePort(
            module=module.id, net=net_id, kind=PAGE_PORT_LABEL,
            x=label.x, y=label.y,
        ), None

    # PAGE_PORT_FLAG
    if symbols:
        anchor = _extreme_anchor([(item.x, item.y) for item in symbols], direction)
        return PagePort(
            module=module.id, net=net_id, kind=PAGE_PORT_FLAG,
            x=anchor[0], y=anchor[1],
        ), None
    symbol, failure = _add_flag(ctx, plan, net_id, point, direction, occupied)
    if failure is not None:
        return None, failure
    assert symbol is not None
    return PagePort(
        module=module.id, net=net_id, kind=PAGE_PORT_FLAG,
        x=symbol.x, y=symbol.y,
    ), None


def _add_label(
    plan: LayoutPlan,
    net_id: str,
    point: tuple[float, float],
    preferred: tuple[float, float],
    occupied: list[Box],
    *,
    native: bool = False,
) -> tuple[LayoutLabel | None, GrammarFailure | None]:
    """State a net with a label at `point`, and put it in the drawing.

    The label is appended to the module's own plan, because that is what the page
    lands: the port table is the page's record, and the *drawing* has to carry the
    label or the name is a fact of the document and not of the page.

    ``native`` (053X) is the page's statement, not a decision taken here: the
    label the page invents is the *only* name this net has at this end, so under
    `native-attr` the host must print it at the box just reserved
    (:data:`~boardwise.core.layoutplan.TEXT_MODE_NATIVE`) rather than at the
    midpoint of a conductor that may not even run that way — the cross-module
    `V3` came back as a folded name row exactly because this label was left
    unmarked.

    053Z: a **native** box is chosen by :func:`_native_label_seat` instead of
    :func:`_label_box` — the seat ladder asks that the box stand on the anchor's
    own row or column (so one straight stub reaches its centre) and keep
    :data:`readability.NATIVE_LABEL_CARRIER_LIMIT` clear of every other net's
    conductor. No legal seat is a refusal (`layout-unsat`): the old fallback
    would have kept a box the host prints 40 units off its lead, which is the
    P27 defect this batch exists to stop, not a shorter stub. The historical
    path (`native=False`) is untouched, byte for byte.
    """
    if native:
        box = _native_label_seat(
            net_id, point, preferred, occupied, _plan_wires(plan),
        )
        if box is None:
            return None, GrammarFailure(
                category=FAILURE_LAYOUT_UNSAT,
                subject=net_id,
                detail=(
                    f"net {net_id!r} is named by a label at "
                    f"({point[0]:g}, {point[1]:g}), and none of the fixed seats "
                    f"({', '.join(f'{ring:g}x' for ring in _NATIVE_LABEL_SEATS)}) "
                    "around that anchor can hold the text: every candidate either "
                    f"overlaps a reserved box, stands under "
                    f"{readability.NATIVE_LABEL_CARRIER_LIMIT:g} units from another "
                    "net's conductor, or would need a stub that crosses one"
                ),
                action=(
                    "give this net room at the port (the label's own lead needs a "
                    "free side), or state the net with a flag/report the run — "
                    "`native-attr` refuses to print a name on another net's wire, "
                    "and does not fall back to a box off its own carrier"
                ),
            )
    else:
        box = _label_box(net_id, point, preferred, occupied)
    occupied.append(box)
    label = LayoutLabel(
        net=net_id, text=net_id, bbox=box, x=point[0], y=point[1],
        text_mode=TEXT_MODE_NATIVE if native else "",
    )
    plan.labels.append(label)
    _note_name_rows(plan, occupied)
    return label, None


def _reseat_native_labels(
    ctx: _Context, plan: LayoutPlan
) -> tuple[list[str] | None, GrammarFailure | None]:
    """Re-seat a **visible native** label whose box left its anchor's axis (053Z).

    The whole page is assembled at this point, so this is the first place the
    question "is this printed name on its own carrier" can be asked about the
    geometry that will be written — the same position in the pipeline as 053W's
    flag relocation, and for the same reason. A box on the anchor's row or
    column is left exactly where it is (`drawapply._label_stub` lands the run
    that reaches it); a box off the axis is moved to the first legal seat of
    :func:`_native_label_seat`, and a label with no legal seat refuses the page:
    the name would otherwise be printed on another net's conductor, which is what
    P27's `CTS`/`RI` did. The chosen box is the one the readability gate measures
    and the one `_native_attribute_moves` targets, because both read
    `LayoutLabel.bbox` afterwards — one position, not three.

    617D: being on the axis is necessary, not sufficient. A box **past the seat
    ladder's own reach** was not chosen by this search — it is the module
    compiler's reservation, made against that module's coarse part boxes. When
    such a box also stands inside another part's text band
    (:func:`_in_foreign_text_band`, S-21's floor) the name is read as that
    neighbour's own row: the 543d page printed U1.3 `RXD` 84 units from its pin
    and one unit from C3's reference, so the pin read as C3's. Those boxes go
    back on the ladder like any off-carrier box; if no rung is legal the
    reservation is kept and said so in the notes (the page drew it before this
    pass, and refusing it would take a legal page away without a nearer seat to
    offer). A far box outside a foreign text band — a module's own rung, a
    same-net label band — is not this sentence and does not move.
    """
    if not _native_text_placement(ctx):
        return [], None
    notes: list[str] = []
    wires = _plan_wires(plan)
    occupied: list[Box] = [
        tuple(float(value) for value in item.bbox) for item in plan.texts
    ]
    occupied.extend(
        tuple(float(value) for value in label.bbox) for label in plan.labels
    )
    for index, label in enumerate(plan.labels):
        if getattr(label, "text_mode", "") != TEXT_MODE_NATIVE or not label.net:
            continue
        box = tuple(float(value) for value in label.bbox)
        anchor = (float(label.x), float(label.y))
        centre = ((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0)
        on_row = abs(centre[1] - anchor[1]) <= readability.TOL
        on_column = abs(centre[0] - anchor[0]) <= readability.TOL
        stranded = False
        if on_row or on_column:
            # 617D: on the carrier's axis is necessary, not sufficient. A box the
            # seat ladder could not have produced *and* that stands in another
            # part's own text band prints this net's name where a reader reads
            # the neighbour's designator — U1.3 `RXD` 84 units left of its pin,
            # one unit from C3's reference row. That box is re-seated on the same
            # ladder as any off-carrier box; a far box that is *not* in a foreign
            # text band (a module's own rung, a label band) is left alone, so the
            # batch's only move is the misattributed name.
            stranded = (
                not _within_seat_reach(label.net, box, anchor, on_row)
                and _in_foreign_text_band(box, label, plan.texts)
            )
            if not stranded:
                continue
        dx, dy = centre[0] - anchor[0], centre[1] - anchor[1]
        if abs(dx) >= abs(dy):
            preferred = (1.0 if dx > 0 else -1.0, 0.0)
        else:
            preferred = (0.0, 1.0 if dy > 0 else -1.0)
        if box in occupied:
            occupied.remove(box)
        seat = _native_label_seat(
            label.net, anchor, preferred, occupied, wires,
            owned_pin_sites=_owned_pin_sites(
                plan, label, ctx.book, ctx.circuit,
            ),
        )
        if seat is None:
            if stranded:
                # The ladder has no legal rung either; keeping the module's own
                # reservation is not a repair but it is not a new refusal either:
                # the page would have drawn this box before this pass, and the
                # carrier check judges the axis it stands on.
                occupied.append(box)
                notes.append(
                    f"net {label.net!r}: its name box {_box_text(box)} stands in "
                    "another part's text band and off this page's seat ladder, "
                    "and no rung around the anchor is legal — kept as reserved"
                )
                continue
            return None, GrammarFailure(
                category=FAILURE_LAYOUT_UNSAT,
                subject=f"labels[{index}]",
                detail=(
                    f"net {label.net!r}'s name was reserved at "
                    f"{_box_text(box)} with its anchor at ({anchor[0]:g}, "
                    f"{anchor[1]:g}) — a box on neither the anchor's row nor its "
                    "column, so no straight stub reaches it — and none of the "
                    "fixed seats around the anchor is legal either"
                ),
                action=(
                    "give the net room at this end (a free side for its own lead) "
                    "or state it another way; a printed name may not be left off "
                    "its carrier, and the off-carrier box is not kept as a fallback"
                ),
            )
        occupied.append(seat)
        label.bbox = seat
        if stranded:
            notes.append(
                f"net {label.net!r}: label box {_box_text(box)} stood "
                f"{abs(centre[0] - anchor[0]) + abs(centre[1] - anchor[1]):g} "
                "units from its anchor in another part's text band, past this "
                f"page's seat ladder, and is re-seated at {_box_text(seat)}"
            )
        else:
            notes.append(
                f"net {label.net!r}: label box {_box_text(box)} was off its "
                f"carrier and is re-seated at {_box_text(seat)}"
            )
    return notes, None


def _within_seat_reach(
    net_id: str, box: Box, anchor: tuple[float, float], on_row: bool
) -> bool:
    """Is this box no farther out than the ladder's own last rung? (617D)

    The ladder in :func:`_native_label_seat` tries rings
    :data:`_NATIVE_LABEL_SEATS` only, so a box past the last ring was not chosen
    by this page's search — it is the module compiler's reservation, made without
    the page's own occupancy. Whether that matters is the next question
    (:func:`_in_foreign_text_band`); this one only measures the distance, on the
    axis the stub runs along, against the ladder's own reach.
    """
    half = (
        drawcompiler.text_width(net_id) / 2.0 + drawcompiler.TEXT_GAP if on_row
        else drawcompiler.TEXT_SIZE / 2.0 + drawcompiler.TEXT_GAP
    )
    distance = abs(
        (box[0] + box[2]) / 2.0 - anchor[0] if on_row
        else (box[1] + box[3]) / 2.0 - anchor[1]
    )
    return distance <= max(_NATIVE_LABEL_SEATS) * half + readability.TOL


def _in_foreign_text_band(
    box: Box, label: Any, texts: Sequence[Any]
) -> bool:
    """Does this name's box stand inside **another part's** own text band? (617D)

    S-21's floor: two text rows keep at least
    :data:`readability.SOFT_FLOOR_TEXT_GAP` units between them. A net name inside
    that band is read as the neighbour's own row — the U1.3 `RXD` one unit from
    C3's reference made the reader attribute the pin to C3. Rows of the label's
    own part are its own typography and are not this question.
    """
    own = getattr(label, "part_id", "")
    for text in texts:
        if getattr(text, "part_id", "") == own:
            continue
        other = tuple(float(value) for value in text.bbox)
        if readability._box_gap(box, other) < readability.SOFT_FLOOR_TEXT_GAP:
            return True
    return False


def _plan_wires(
    plan: LayoutPlan,
) -> list[tuple[str, tuple[tuple[float, float], ...]]]:
    """``(net, points)`` for every run in `plan` — what a seat must clear."""
    return [
        (
            str(segment.net or ""),
            tuple((float(point[0]), float(point[1])) for point in segment.points),
        )
        for segment in plan.segments
        if len(segment.points) >= 2
    ]


def _owned_pin_sites(
    plan: LayoutPlan,
    label: Any,
    book: Mapping[str, SymbolProfile],
    circuit: Any,
) -> list[tuple[str, tuple[float, float]]]:
    """``(net, posed tip)`` for the pins of the part **this label belongs to** (620D).

    A net name printed on a part's pin is that part's own text
    (:func:`readability._check_text`, 099b), and the same reading covers the lead
    that leaves that pin: the pin pitch and the symbol's own rows are the
    part's typography, not a wire the page chose to run there. That is the
    **only** class a native label's seat may stand closer than
    :data:`readability.NATIVE_LABEL_CARRIER_LIMIT` to — everything else keeps
    the 10-unit clearance 534z pins.

    The proof is the drawing's own geometry plus the circuit's membership, never
    the label's ``part_id`` alone:

    1. the label names a part that is **placed** in this plan and whose symbol
       states its pins in `book`;
    2. each pin's tip is the page's own posed point (:func:`_posed_pin`);
    3. the circuit puts that pin on a **named net**
       (:meth:`CircuitSpec.net_of_pin`), which is what the lead's own net has to
       match.

    Anything missing — no owner, no placed part, no profile, no pin, no net —
    returns no site, so the seat keeps the strict limit. A caller that hands the
    seat a run which merely *contains* one of these nets but does not terminate
    on the tip gets nothing: the termination test is made on the run itself in
    :func:`_native_label_seat`.
    """
    part_id = getattr(label, "part_id", "")
    if not part_id or not book or circuit is None:
        return []
    placed = [part for part in plan.parts if part.part_id == part_id]
    if not placed:
        return []
    sites: list[tuple[str, tuple[float, float]]] = []
    for part in placed:
        profile = book.get(part.symbol_ref)
        if profile is None:
            continue
        for pin in profile.pins:
            net = circuit.net_of_pin(f"{part_id}.{pin.number}")
            if net:
                sites.append((str(net), _posed_pin(profile, part, pin)))
    return sites


def _ends_on_pin(
    points: Sequence[tuple[float, float]],
    net: str,
    sites: Sequence[tuple[str, tuple[float, float]]],
) -> bool:
    """Does this run terminate on a pin of `net` (620D's ownership test)?

    Both ends are compared with :func:`_round` — the fold :func:`_posed_pin` and
    the module compiler's own points share — so "the run ends on the pin" is the
    drawing's statement and not a proximity guess.
    """
    ends = (_round(points[0]), _round(points[-1]))
    return any(other == net and tip in ends for other, tip in sites)


def _native_text_placement(ctx: _Context) -> bool:
    """Does this page ask for the host's attribute API (053X)?

    The same reading `drawcompiler._native_text_placement` makes, and the same
    guard: a spec that states nothing is the historical drawing, and nothing
    about it may change.
    """
    return (
        getattr(getattr(ctx, "presentation", None), "text_placement", "")
        == TEXT_PLACEMENT_NATIVE
    )


def _native_text_mode(ctx: _Context, label: LayoutLabel) -> None:
    """Mark a label the page **re-states** as its own visible name (053X).

    Only an unstated mode is filled in. A label the module already read as
    `native` is that run's one visible name and stays it; a `native-hidden` label
    is a duplicate the module chose to keep for the netlist and suppress on the
    canvas (053V), and making it visible here would print the net twice.
    """
    if not _native_text_placement(ctx):
        return
    if label.text_mode in (TEXT_MODE_NATIVE, TEXT_MODE_NATIVE_HIDDEN):
        return
    label.text_mode = TEXT_MODE_NATIVE


def _note_name_rows(plan: LayoutPlan, occupied: list[Box]) -> None:
    """Add the name rows the plan's labels **now** summon to the avoid list (534).

    A page label can make a wire a *name carrier*: `core.layoutplan.
    label_wire_indices` calls a segment a label when a label's anchor lies on it, and
    the host then prints the net's name at the midpoint of that wire's longest run.
    The row is ink from the moment the label is placed, and it is not the run's box
    (the same gap :func:`_module_boxes` closes for the rows that already existed).
    The table `_module_boxes` built cannot hold it — the label that summons it did not
    exist yet — so the four-island page's D- label landed on the D+ row the D+ label
    had just created, `labels[2] 'D-' [543, 698, 557, 707]` against
    `segments[5] 'D+' [545, 690, 555, 699.336]`.

    Which wires are named is asked of the one statement that says so, never copied.
    """
    for _name, box, _owner, _text in readability._named_wire_rows(plan):
        if box not in occupied:
            occupied.append(box)


def _add_flag(
    ctx: _Context,
    plan: LayoutPlan,
    net_id: str,
    point: tuple[float, float],
    direction: tuple[float, float],
    occupied: list[Box],
) -> tuple[LayoutPowerSymbol | None, GrammarFailure | None]:
    """A rail/ground flag at `point`, or the reason the library has none."""
    net = ctx.circuit.net(net_id)
    profile, ref = _flag_profile(ctx, net)
    if profile is None:
        return None, GrammarFailure(
            category=FAILURE_FACTS_MISSING,
            subject=net_id,
            detail=(
                f"net {net_id!r} is expressed with a flag, and the library carries "
                f"no symbol {ref!r} with pins to place"
            ),
            action=(
                f"add {ref!r} to the SymbolProfile book, or state "
                "labelPolicy.highFanout as 'label' and let the net be named by "
                "labels at both ends"
            ),
        )
    rotation = drawcompiler.flag_rotation(direction, flag_glyph_kind(profile))
    symbol = LayoutPowerSymbol(
        symbol_ref=profile.symbol_ref,
        symbol_hash=profile.geometry_hash(),
        net=net_id,
        x=point[0], y=point[1],
        rotation=rotation,
    )
    glyph = _glyph_box(profile, rotation, point)
    if glyph is not None:
        occupied.append(glyph)
    plan.power_symbols.append(symbol)
    return symbol, None


def _drop_statements(plan: LayoutPlan, net_id: str) -> None:
    """Remove every name this module states for the net, and the leads to them.

    Only the *boundary* statement goes: the wires the module drew for that net
    stay (they carry the module's own local topology, which may itself be a
    promise). A lead wire drawn solely to reach a removed anchor would then be a
    wire end in mid-air, so a two-point segment that ends at a removed anchor is
    removed with it — the page checker's `dangling-wire-end` is what catches a
    mistake here, which is why the removal is done by point rather than by hope.

    A *stub* (the tap's, whose label is dropped with it) is removed the same way,
    which is exactly why the callers refuse a rewrite when the dropped name is the
    only thing holding that wire (see `_port`).
    """
    anchors = {
        _round((item.x, item.y)) for item in plan.labels if item.net == net_id
    } | {
        _round((item.x, item.y)) for item in plan.power_symbols if item.net == net_id
    }
    plan.labels = [item for item in plan.labels if item.net != net_id]
    plan.power_symbols = [item for item in plan.power_symbols if item.net != net_id]
    for anchor in anchors:
        plan.segments = [
            item for item in plan.segments
            if not (
                item.net == net_id
                and anchor in {_round(item.points[0]), _round(item.points[-1])}
                and _is_lead(item.points, anchor)
            )
        ]


def _is_lead(points: Sequence[tuple[float, float]], anchor: tuple[float, float]) -> bool:
    """Is this segment just a flag's lead — a run to the anchor, straight or bent?

    A lead is what `_flag_anchor` draws: the pin, at most one corner, and the
    anchor. 069 sec.10 made the corner the normal shape (岳's own VIN runs out 40 and
    turns 20 up, his left VOUT pad 60 then 30), so a bent lead counts — what still
    does not is a longer polyline that merely *ends* at the anchor: that is the
    module's own wiring, and removing it would take a local topology with it.
    """
    at_anchor = [
        index for index, point in enumerate(points)
        if _round(point) == _round(anchor)
    ]
    if not at_anchor:
        return False
    if len(points) <= 3:
        return True
    return False


def _rail_flag_ref(
    book: Mapping[str, SymbolProfile], prefix: str, net_id: str
) -> str:
    """The ref a **rail** is looked up under — `drawcompiler._flag_ref`'s rule.

    The rail's own ``prefix + net`` is asked for first, and only when the book does
    not carry it is 548D3's exact alias ``prefix + "+" + net`` tried (the
    schematic's ``PWR-+3V3`` spelling of a ``3V3`` net).  The alias never overrides
    an own name the book has — a book carrying both may state two glyphs for one
    symbol name, and silently drawing the other one would move geometry the
    document never asked to move — it is never built for a net id that already
    carries the ``+`` (``+5V`` is ``PWR-+5V``, not ``PWR-++5V``), and a net whose
    symbol is under neither ref keeps its own ref so the caller still names the
    spelling the rule asked for.

    548D 24A: `drawcompiler._flag_ref` gained this alias in 548D3 and the page and
    island copies did not, so the same library and the same net were answered two
    ways — the reason the 548D full page's `3V3` ports were named with labels while
    its island flags carried `PWR-+3V3` (`evidence/548D/full-page/mcu-current.json`).
    """
    own = f"{prefix}{net_id}"
    if book.get(own) is not None:
        return own
    alias = f"{prefix}+{net_id}"
    if "+" not in net_id and book.get(alias) is not None:
        return alias
    return own


def _flag_profile(
    ctx: _Context, net: SpecNet | None
) -> tuple[SymbolProfile | None, str]:
    """``(flag profile, symbol ref)`` — the library's flag for this net.

    The ref is derived from the net, never from a scenario: the ground flag is the
    module budget's `gnd_flag`, a rail's is :func:`_rail_flag_ref`'s answer — its
    own ``power_flag_prefix + net``, or the ``PWR-+<net>`` alias when the book
    carries only that.  The same rule the module compiler applies, so a page and
    the drawings on it cannot disagree about which symbol means "VIN".
    """
    cls = net.cls if net is not None else "gnd"
    net_id = net.id if net is not None else ""
    ref = (
        ctx.budget.module_budget.gnd_flag
        if cls == "gnd"
        else _rail_flag_ref(
            ctx.book, ctx.budget.module_budget.power_flag_prefix, net_id,
        )
    )
    profile = ctx.book.get(ref)
    if profile is None:
        return None, ref
    return profile, ref


# ------------------------------------------------------ stage 4b: frames


def _module_frame(plan: LayoutPlan, book: Mapping[str, SymbolProfile], padding: float) -> Box:
    """The box a module occupies on the page: its own drawing, plus padding.

    The rules are the module compiler's own (`_plan_bbox`): parts including their
    pin tips, texts, labels with their boxes and anchors, flags with their glyphs,
    and the wires — everything a reader sees. Nothing here *verifies* the module's
    drawing (the module's own gate did that); the frame is the rigid body the page
    places, and `readability.check_page` verifies the stated frame against the
    geometry rather than trusting this computation.
    """
    boxes: list[Box] = []
    for part in plan.parts:
        profile = book.get(part.symbol_ref)
        if profile is None:
            boxes.append((part.x, part.y, part.x, part.y))
            continue
        boxes.append(_part_extent(profile, part))
    for text in plan.texts:
        boxes.append(text.bbox)
    for label in plan.labels:
        boxes.append(label.bbox)
        boxes.append((label.x, label.y, label.x, label.y))
    for symbol in plan.power_symbols:
        boxes.append((symbol.x, symbol.y, symbol.x, symbol.y))
        profile = book.get(symbol.symbol_ref)
        if profile is not None:
            glyph = _glyph_box(profile, symbol.rotation, (symbol.x, symbol.y))
            if glyph is not None:
                boxes.append(glyph)
    for segment in plan.segments:
        boxes.append(_bounds(segment.points))
    if not boxes:
        return (0.0, 0.0, 0.0, 0.0)
    frame = (
        min(box[0] for box in boxes), min(box[1] for box in boxes),
        max(box[2] for box in boxes), max(box[3] for box in boxes),
    )
    return (
        frame[0] - padding, frame[1] - padding,
        frame[2] + padding, frame[3] + padding,
    )


_RUN_PAD = 0.5


def _module_boxes(plan: LayoutPlan, book: Mapping[str, SymbolProfile]) -> list[Box]:
    """The boxes a new label must avoid: what the module's drawing already occupies.

    The same set the module compiler keeps for its own text placement (part
    extents, texts, labels, flags), recomputed for a page-added port because the
    page places the label and it must land in a free spot of *this* module.

    Two of these boxes are 534's corrections, both measured on the three-island
    USB page whose D+/D- port labels landed on top of the connector pair's own
    sibling stubs (`evidence/534/compile_flow_repro.log`):

    * a wire contributes one box per **run**, not one per polyline. A meander's
      outer rectangle is mostly empty paper — this page's CC2 walks round the
      connector's left flank and its rectangle covers the whole west side, so no
      west candidate could ever pass although the labels fit beside the runs — and
      a run that is a straight horizontal or vertical line has zero height or
      width, which :func:`_overlaps` (strict) never lets overlap anything at all.
      :data:`_RUN_PAD` gives each run its own thickness back.
    * a rail flag's **name row** is drawn by the host past the glyph, so it is
      occupied paper as much as the glyph is (once the runs were right, ``+5V``'s
      name row was what the D+ label still landed on). The measurement is
      :func:`~boardwise.core.textmetrics.flag_name_box` — the same one the
      readability checker uses — and a ground flag prints no name at all.

    A third name row is neither of those, and missing it is what left the
    four-island page with no candidate at all (534): a wire that **is** the
    drawing's label carries a net name the host prints at the midpoint of its
    longest straight run, so the paper under that name is occupied by typography
    the run's own box does not cover (the row sits a text gap past the conductor,
    or astride it). `_run_boxes` models the ink, not the name. The set of named
    wires is not a second rule to keep in step: :func:`readability._named_wire_rows`
    states it from ``core.layoutplan.label_wire_indices`` — the one statement the
    landing and the gate both read — and only the wires that *are* a label are
    named, so a conductor of a labelled net stays unnamed and contributes no row.
    """
    boxes: list[Box] = []
    for part in plan.parts:
        profile = book.get(part.symbol_ref)
        if profile is None:
            continue
        # 534: the part's avoidable paper is what it is **drawn as**, not the hull
        # of ``body ∪ every pin tip``. A pin tip is a *point* — the pin itself is a
        # short lead off the body edge — so the hull claims the paper beside a
        # connector's whole pin row as forbidden, and a page label anchored on one
        # of those pins could not be placed anywhere the ladder reaches: this is
        # what left the four-island page's D+/D- ports with no legal spot (every
        # candidate at rings 1..3 overlapped the hull, so the unchecked fallback
        # was used and landed inside the D+ name row). The same doctrine the run
        # boxes already follow: a polyline's bounding rectangle is not its ink.
        # The rest of the ink is still here and still avoided — the texts (which
        # carry designator/value **and**, since 532, the host's pin rows), the
        # runs, the flag glyphs and name rows, and the named-wire rows below.
        # A profile that states no body keeps the old extent: an unstated extent is
        # not a measured zero, so it is not a measured *nothing to avoid* either.
        body = _body_box(profile, part)
        if body is None:
            boxes.append(_part_extent(profile, part))
            continue
        # 534 F2: the body is not the whole of a part's ink. Between the body edge
        # and a pin tip the pin draws a **lead**, and a page label printed on that
        # lead covers the one thing that says which pin is which: the review's
        # R0402 (body ``[-10,-20,10,20]``, tip ``(0,50)``, lead ``y 20..50``) had
        # a label box ``(-19.5,33,19.5,42)`` accepted here, because only the body
        # was avoided and nothing in the occupied set crosses those pins' lead.
        # `drawcompiler._text_walls` is the ruler the module compiler already gives
        # its own neighbouring texts (099b): the body plus each pin as the thin
        # segment it is drawn as, :data:`drawcompiler.PIN_TEXT_WALL` thick — never
        # the box around them. Reading it here is one ruler, not a second one, and
        # it is deliberately *not* the ``body ∪ pin tip`` hull: that hull would
        # take back the corner paper 534 just returned (a label beside a lead, out
        # past the body edge but inside the hull, is legal). Two stated fallbacks
        # come with that ruler and stay: a profile with no body keeps
        # `_part_extent` (above), and one whose pin states no length makes
        # `_text_walls` return the whole part box — an unstated extent is not a
        # measured zero.
        boxes.extend(
            drawcompiler._text_walls(  # noqa: SLF001 - same layer, one ruler (099b)
                profile,
                SymbolPose(rotation=int(part.rotation), mirror=part.mirror),
                (part.x, part.y),
            )
        )
    boxes.extend(text.bbox for text in plan.texts)
    boxes.extend(label.bbox for label in plan.labels)
    boxes.extend(
        (label.x, label.y, label.x, label.y) for label in plan.labels
    )
    for symbol in plan.power_symbols:
        profile = book.get(symbol.symbol_ref)
        if profile is None:
            continue
        glyph = _glyph_box(profile, symbol.rotation, (symbol.x, symbol.y))
        if glyph is None:
            continue
        boxes.append(glyph)
        row = _flag_name_row(profile, symbol, glyph)
        if row is not None:
            boxes.append(row)
    for item in plan.segments:
        boxes.extend(_run_boxes(item.points))
    # The host's own name rows, for the wires that are this drawing's labels.
    # `readability._named_wire_rows` is called rather than re-derived: a page that
    # decided "which wires are named" for itself could drift from the gate, and the
    # gate is what refuses the sheet.
    boxes.extend(
        box for _name, box, _owner, _text in readability._named_wire_rows(plan)
    )
    return boxes


def _run_boxes(points: Sequence[tuple[float, float]]) -> list[Box]:
    """One avoidable box per **run** of a wire, padded by :data:`_RUN_PAD` (534).

    A run is what the host and the reader both treat as a conductor; the polyline
    around it is the compiler's routing, and a meander's rectangle is not its
    ink. The padding is what keeps a straight run from being a zero-area box that
    the strict overlap test can never see.
    """
    boxes: list[Box] = []
    for start, stop in zip(points, points[1:]):
        boxes.append((
            min(start[0], stop[0]) - _RUN_PAD,
            min(start[1], stop[1]) - _RUN_PAD,
            max(start[0], stop[0]) + _RUN_PAD,
            max(start[1], stop[1]) + _RUN_PAD,
        ))
    return boxes


def _flag_name_row(
    profile: SymbolProfile, symbol: LayoutPowerSymbol, glyph: Box
) -> Box | None:
    """The row a rail flag's name is printed in, or ``None`` when it prints none.

    `readability._flag_name_row` is the authority on *which* flags carry a name and
    :func:`~boardwise.core.textmetrics.flag_name_box` on where the row is; this is
    the page's copy of the first half only (the page needs the box before the
    checker ever looks at the sheet).
    """
    if not symbol.net or flag_glyph_kind(profile) == FLAG_GLYPH_KIND_GND:
        return None
    return flag_name_box(
        glyph, (symbol.x, symbol.y), symbol.net, axis_up=glyph[3] > symbol.y
    )


# ----------------------------------------------------- stage 4c: the placement


def _frame_inset(budget: PageCompileBudget) -> float:
    """How far a module *frame* is kept from the sheet's edge (534).

    :data:`PAGE_MARGIN` states one thing — the clear space between the drawing and
    the paper — and a frame is not the drawing: :func:`_module_frame` grows a
    module's own drawing by ``frame_padding`` on every side, and that padding is
    the clear space the page keeps *between two modules* (a neighbouring module's
    flag stem or label box may not land on its neighbour). At the sheet's edge
    there is no neighbouring module, so the padding is already the margin; the
    frame may reach that far into it and the visible drawing lands exactly
    :data:`PAGE_MARGIN` inside the paper.

    534's defect, in the numbers it was found with: measuring the padded frame
    against ``page ∓ PAGE_MARGIN`` counted the padding twice, so a three-module
    row drawn 1125.5 units wide was reported as "needs 1205.5" on a 1170-unit page
    (a constant page+38 at 1300: 1165.5-wide frames asked for a 1205.5 sheet) and
    every three-island page was refused by arithmetic nothing could satisfy. The
    room a frame may take in the margin is bounded by its padding, so an
    over-large padding cannot eat the margin the drawing is promised.
    """
    return max(0.0, PAGE_MARGIN - budget.frame_padding)


def _page_inner(page: Box, budget: PageCompileBudget) -> Box:
    """The area a module *frame* may occupy on `page` (534).

    ``page`` shrunk by :func:`_frame_inset` — the margin less the room a frame may
    take in it — so that a frame anchored at this box's corner draws its module's
    own geometry exactly :data:`PAGE_MARGIN` inside the paper. It is the same box
    the keep-out search and the page locks are tested against, so "inside the
    page" cannot mean two things in one compile.
    """
    inset = _frame_inset(budget)
    return (
        page[0] + inset, page[1] + inset, page[2] - inset, page[3] - inset,
    )


def _place(
    assembled: Sequence[_Assembled],
    variant: _Variant,
    budget: PageCompileBudget,
    locked: Mapping[str, tuple[tuple[float, float], tuple[UserLock, ...]]] | None = None,
) -> tuple[
    dict[str, tuple[float, float]], dict[str, Box], GrammarFailure | None,
    tuple[float, float] | None, str,
]:
    """Frames on the page's grid, flow order respected, gaps kept.

    The arrangement is anchored to the page's top-left corner (the same anchoring
    the module compiler applies to its own drawing), because a keep-out and a page
    are absolute boxes and a page that floated would make them meaningless. Inside
    that anchor the variant chooses the grid shape: modules fill the rows
    left to right, top to bottom, in the flow order, and each row/column is as
    wide/tall as the widest/tallest frame in it.

    The gap the *layout* keeps is one lattice step wider than the gap the checker
    enforces, because every module's offset is snapped to the compilation lattice
    (a module's pin tips have to stay on one lattice for the cross-module wires to
    exist at all) and snapping can move two frames up to a step closer together.

    Two 057 additions, each a no-op when it does not apply (so a page with no page
    lock and no relocation is placed exactly as 056 placed it):

    * **page locks** (``locked``: module -> the origin its locks derive): a locked
      module sits at that origin, exactly (never snapped — the locked part has to
      land *on* the lock point), and the unlocked modules are arranged in the
      variant's grid shape around it: the locked frames are obstacles, kept a
      module gap away;
    * **relocation around keep-outs** (``budget.relocate_around_keepouts``): an
      arrangement whose anchored position lands on a keep-out is translated, as a
      rigid body, to the nearest lattice position where it does not
      (:func:`_relocate`). When there is none it stays where the anchor put it,
      and the gate refuses it with 056's own `page-keepout-conflict` — the
      refusal a caller reads is the same one, now meaning "nowhere on the page".
    """
    page = budget.page_box
    assert page is not None  # `_check_budget` refuses a page without one
    inner = _page_inner(page, budget)
    relocate = budget.relocate_around_keepouts and bool(budget.keepouts)
    if not locked:
        offsets, frames, failure, need = _arrange(
            assembled, variant.order, variant.columns, variant.rung, budget,
            reading_bands=variant.reading_bands,
        )
        if failure is None and relocate:
            moved = _relocate(offsets, frames, list(budget.keepouts), inner, budget.grid)
            if moved is not None:
                offsets, frames = moved
        return offsets, frames, failure, need, ""

    by_id = {item.module.id: item for item in assembled}
    offsets = {}
    frames = {}
    for name in sorted(locked):
        origin, _locks = locked[name]
        frame = by_id[name].frame
        offsets[name] = origin
        frames[name] = (
            frame[0] + origin[0], frame[1] + origin[1],
            frame[2] + origin[0], frame[3] + origin[1],
        )
    failure = _locked_frame_failure(frames, locked, inner, budget)
    if failure is not None:
        return offsets, frames, failure, None, KIND_PAGE_LOCK_CONFLICT

    free = [item for item in assembled if item.module.id not in locked]
    if free:
        order = tuple(name for name in variant.order if name not in locked)
        free_offsets, free_frames, failure, need = _arrange(
            free, order, min(variant.columns, len(order)), variant.rung, budget,
            reading_bands=variant.reading_bands,
        )
        if failure is not None:
            return offsets, frames, failure, need, ""
        walls = [
            _grow(box, budget.module_gap + budget.grid)
            for _name, box in sorted(frames.items())
        ]
        obstacles = walls + (list(budget.keepouts) if relocate else [])
        moved = _relocate(free_offsets, free_frames, obstacles, inner, budget.grid)
        if moved is None:
            names = sorted({
                name for name, box in frames.items()
                for placed in free_frames.values()
                if _overlaps(_grow(box, budget.module_gap), placed)
            }) or sorted(frames)
            return offsets, frames, _lock_failure(
                [lock for name in names for lock in locked[name][1]],
                (
                    f"{variant.label}: the unlocked module(s) "
                    + ", ".join(sorted(free_frames))
                    + " find no position on the page that keeps a "
                    f"{budget.module_gap:g}-unit gap from the locked module(s) "
                    + ", ".join(names)
                    + (" and stays clear of the keep-outs" if relocate else "")
                    + " — the locks leave no room for the rest of the page"
                ),
                "move the lock point so the locked module leaves room for the "
                "others, state a larger page, or lock the other modules too",
            ), None, KIND_PAGE_LOCK_CONFLICT
        free_offsets, free_frames = moved
        offsets.update(free_offsets)
        frames.update(free_frames)
    occupied = _union(frames.values())
    inset = _frame_inset(budget)
    need = (
        occupied[2] - occupied[0] + 2 * inset,
        occupied[3] - occupied[1] + 2 * inset,
    )
    return offsets, frames, None, need, ""


def _arrange(
    assembled: Sequence[_Assembled],
    order: Sequence[str],
    columns_wanted: int,
    rung: float,
    budget: PageCompileBudget,
    *,
    reading_bands: bool = False,
) -> tuple[
    dict[str, tuple[float, float]], dict[str, Box], GrammarFailure | None,
    tuple[float, float] | None,
]:
    """056's grid arrangement of `assembled` in `order`, anchored top-left.

    Split out of :func:`_place` unchanged, so the modules a page lock does not
    pin are arranged exactly the way every module was before 057.

    ``reading_bands`` (543G-7) changes only **which slot the sequence walks into
    next**: with it, the grid is filled down one column and on into the next, so
    the page's columns are reading bands and a stated flow runs with the reader's
    eye. Without it the grid keeps 056's fill — left to right, row by row — and
    the geometry of every page that does not state the reading direction is
    unchanged to the unit.
    """
    columns = max(1, min(columns_wanted, len(order)))
    rows = math.ceil(len(order) / columns)

    def _slot(position: int) -> tuple[int, int]:
        """``(row, column)`` of one position in the sequence."""
        if reading_bands:
            return position % rows, position // rows
        return divmod(position, columns)

    gap = rung * budget.module_gap + budget.grid
    by_id = {item.module.id: item for item in assembled}
    widths: list[float] = []
    heights: list[float] = []
    for column in range(columns):
        members = [order[position] for position in range(len(order))
                   if _slot(position)[1] == column]
        widths.append(max((
            by_id[name].frame[2] - by_id[name].frame[0] for name in members
        ), default=0.0))
    for row in range(rows):
        members = [order[position] for position in range(len(order))
                   if _slot(position)[0] == row]
        heights.append(max((
            by_id[name].frame[3] - by_id[name].frame[1] for name in members
        ), default=0.0))
    page = budget.page_box
    assert page is not None  # `_check_budget` refuses a page without one
    inner = _page_inner(page, budget)
    left = inner[0]
    top = inner[3]
    offsets: dict[str, tuple[float, float]] = {}
    frames: dict[str, Box] = {}
    for position, name in enumerate(order):
        row, column = _slot(position)
        slot_left = left + sum(widths[:column]) + gap * column
        slot_top = top - sum(heights[:row]) - gap * row
        frame = by_id[name].frame
        dx = _snap(slot_left - frame[0], budget.grid)
        dy = _snap(slot_top - frame[3], budget.grid)
        offsets[name] = (dx, dy)
        frames[name] = (
            frame[0] + dx, frame[1] + dy, frame[2] + dx, frame[3] + dy,
        )
    offsets, frames = _pull_inside(offsets, frames, inner, budget.grid)
    occupied = _union(frames.values())
    inset = _frame_inset(budget)
    need = (
        occupied[2] - occupied[0] + 2 * inset,
        occupied[3] - occupied[1] + 2 * inset,
    )
    if (
        occupied[0] < inner[0] - 1e-6 or occupied[1] < inner[1] - 1e-6
        or occupied[2] > inner[2] + 1e-6 or occupied[3] > inner[3] + 1e-6
    ):
        return offsets, frames, GrammarFailure(
            category=FAILURE_PRESENTATION_POOR,
            subject="page",
            detail=(
                f"the arrangement of {len(order)} module(s) in {columns} column(s) "
                f"draws {occupied[2] - occupied[0] - 2 * budget.frame_padding:g} x "
                f"{occupied[3] - occupied[1] - 2 * budget.frame_padding:g} canvas "
                f"units, and the stated page is {page[2] - page[0]:g} x "
                f"{page[3] - page[1]:g} with a {PAGE_MARGIN:g}-unit margin on each "
                "side — the modules are rigid bodies and the page is not squeezed: "
                "no text is shrunk and no gap is narrowed to make it fit"
            ),
            action=(
                f"enlarge the page to at least {need[0]:g} x {need[1]:g} canvas "
                "units, or move the keep-out that takes the room, or split the page"
            ),
        ), need
    return offsets, frames, None, need


def _lock_origins(
    ctx: _Context, variant: _Variant, sources: Mapping[str, LayoutPlan]
) -> tuple[
    dict[str, tuple[tuple[float, float], tuple[UserLock, ...]]], GrammarFailure | None
]:
    """``module -> (origin, locks)`` for every module a page lock pins (057 sec.3).

    For this variant's generation the module's own drawing puts the locked part
    at L (module-local); the page puts the module at ``P − L``, so the part lands
    on the lock point P in every candidate — different generations, different
    origins, which is the lock doing its job (it constrains the part, not the
    frame). Two locks in one module that derive two origins cannot both hold in
    this generation: that is a contradiction, named with both locks.
    """
    owner: dict[str, str] = {}
    for module in ctx.modules:
        for part_id in module.parts:
            owner[part_id] = module.id
    derived: dict[str, list[tuple[tuple[float, float], UserLock]]] = {}
    for lock in ctx.presentation.page_locks():
        module_id = owner.get(lock.part_id)
        if module_id is None:
            continue
        part = sources[module_id].part(lock.part_id)
        if part is None:
            continue
        origin = (round(lock.x - part.x, 6), round(lock.y - part.y, 6))
        derived.setdefault(module_id, []).append((origin, lock))
    out: dict[str, tuple[tuple[float, float], tuple[UserLock, ...]]] = {}
    for module_id in sorted(derived):
        rows = derived[module_id]
        first_origin, first_lock = rows[0]
        for origin, lock in rows[1:]:
            if abs(origin[0] - first_origin[0]) > 1e-6 or abs(
                origin[1] - first_origin[1]
            ) > 1e-6:
                return {}, GrammarFailure(
                    category=FAILURE_PRESENTATION_POOR,
                    subject=f"{_lock_name(first_lock)} + {_lock_name(lock)}",
                    detail=(
                        f"{variant.label}: module {module_id!r} is pinned by two page "
                        f"locks that disagree — {first_lock.part_id} at "
                        f"{_point_text((first_lock.x, first_lock.y))} puts the "
                        f"module's origin at {_point_text(first_origin)}, "
                        f"{lock.part_id} at {_point_text((lock.x, lock.y))} puts it "
                        f"at {_point_text(origin)}: the module's own drawing keeps "
                        "the two parts at a distance the two lock points do not have"
                    ),
                    action=(
                        "keep one of the two page locks, or move a lock point so "
                        "the two agree with the module's drawing (or lock the "
                        "module's inner arrangement with module locks too)"
                    ),
                )
        out[module_id] = (first_origin, tuple(lock for _origin, lock in rows))
    return out, None


def _locked_frame_failure(
    frames: Mapping[str, Box],
    locked: Mapping[str, tuple[tuple[float, float], tuple[UserLock, ...]]],
    inner: Box,
    budget: PageCompileBudget,
) -> GrammarFailure | None:
    """Can the locked frames stand where their locks put them? (057 sec.3)

    Three ways they cannot, each naming the lock(s) that caused it — the lock
    takes part in the ranking with no privilege, so a candidate it makes illegal
    is refused rather than bent: a frame off the page, a frame on a keep-out,
    two locked frames closer than the module gap.
    """
    for name in sorted(frames):
        box = frames[name]
        locks = locked[name][1]
        if (
            box[0] < inner[0] - 1e-6 or box[1] < inner[1] - 1e-6
            or box[2] > inner[2] + 1e-6 or box[3] > inner[3] + 1e-6
        ):
            return _lock_failure(
                list(locks),
                (
                    f"the page lock(s) put module {name!r}'s frame at "
                    f"{_box_text(box)}, which leaves the page's usable area "
                    f"{_box_text(inner)} (the sheet less the "
                    f"{PAGE_MARGIN:g}-unit margin its drawing keeps, into which a "
                    "frame may reach by its own padding) — the module is a rigid "
                    "body and is not cut to fit"
                ),
                "move the lock point further inside the page, or state a larger page",
            )
        for index, keep in enumerate(budget.keepouts):
            if _overlaps(box, keep):
                return _lock_failure(
                    list(locks),
                    (
                        f"the page lock(s) put module {name!r}'s frame "
                        f"{_box_text(box)} on keepouts[{index}] {_box_text(keep)} — "
                        "a reserved region and a module cannot share the canvas"
                    ),
                    "move the lock point off the keep-out, or move the keep-out",
                )
    names = sorted(frames)
    for position, left in enumerate(names):
        for right in names[position + 1:]:
            if _overlaps(_grow(frames[left], budget.module_gap), frames[right]):
                return _lock_failure(
                    list(locked[left][1]) + list(locked[right][1]),
                    (
                        f"the page locks put module {left!r} at "
                        f"{_box_text(frames[left])} and module {right!r} at "
                        f"{_box_text(frames[right])} — closer than the "
                        f"{budget.module_gap:g}-unit module gap (or on top of each "
                        "other)"
                    ),
                    "move one of the lock points so the two frames keep the module gap",
                )
    return None


def _lock_failure(locks: Sequence[UserLock], detail: str, action: str) -> GrammarFailure:
    names = sorted({_lock_name(lock) for lock in locks})
    return GrammarFailure(
        category=FAILURE_PRESENTATION_POOR,
        subject=" + ".join(names),
        detail=detail,
        action=action,
    )


def _relocate(
    offsets: Mapping[str, tuple[float, float]],
    frames: Mapping[str, Box],
    obstacles: Sequence[Box],
    inner: Box,
    grid: float,
) -> tuple[dict[str, tuple[float, float]], dict[str, Box]] | None:
    """The nearest lattice translation that takes the frames off every obstacle.

    ``None`` when there is none inside the page; the frames unchanged when they
    were clear already (so an arrangement that fits is left exactly where it was).
    The group moves as one rigid body — a gap, a frame or a text size never
    changes — and the candidate translations are the ones that put the group's
    edge flush against an obstacle's edge (or leave it where it is, or push it to
    the page's own edge), each snapped *away* from the obstacle onto the lattice:
    those are the positions a rigid box can come to rest at. Ties are broken by
    the smallest displacement, then the smallest vertical move, then left before
    right, so two runs pick the same.
    """
    boxes = list(obstacles)
    if not _collides(list(frames.values()), boxes):
        return dict(offsets), dict(frames)
    union = _union(frames.values())
    low_x, high_x = inner[0] - union[0], inner[2] - union[2]
    low_y, high_y = inner[1] - union[1], inner[3] - union[3]
    xs = {0.0}
    ys = {0.0}
    for box in boxes:
        xs.add(math.ceil((box[2] - union[0]) / grid - 1e-9) * grid)
        xs.add(math.floor((box[0] - union[2]) / grid + 1e-9) * grid)
        ys.add(math.ceil((box[3] - union[1]) / grid - 1e-9) * grid)
        ys.add(math.floor((box[1] - union[3]) / grid + 1e-9) * grid)
    xs.add(math.ceil(low_x / grid - 1e-9) * grid)
    xs.add(math.floor(high_x / grid + 1e-9) * grid)
    ys.add(math.ceil(low_y / grid - 1e-9) * grid)
    ys.add(math.floor(high_y / grid + 1e-9) * grid)
    shifts = sorted(
        (
            (dx, dy) for dx in xs for dy in ys
            if low_x - 1e-6 <= dx <= high_x + 1e-6
            and low_y - 1e-6 <= dy <= high_y + 1e-6
        ),
        key=lambda item: (abs(item[0]) + abs(item[1]), abs(item[1]), item[0], item[1]),
    )
    placed = list(frames.items())
    for dx, dy in shifts:
        moved = [
            (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)
            for _name, box in placed
        ]
        if _collides(moved, boxes):
            continue
        return (
            {name: (offset[0] + dx, offset[1] + dy) for name, offset in offsets.items()},
            {name: box for (name, _old), box in zip(placed, moved)},
        )
    return None


def _collides(frames: Sequence[Box], obstacles: Sequence[Box]) -> bool:
    """Does any frame share area with any obstacle? (the keep-out rule's own test)"""
    if not frames:
        return False
    union = _union(frames)
    for box in obstacles:
        if not _overlaps(union, box):
            continue
        if any(_overlaps(frame, box) for frame in frames):
            return True
    return False


def _box_text(box: Box) -> str:
    return f"({box[0]:g}, {box[1]:g})–({box[2]:g}, {box[3]:g})"


def _pull_inside(
    offsets: dict[str, tuple[float, float]],
    frames: dict[str, Box],
    inner: Box,
    grid: float,
) -> tuple[dict[str, tuple[float, float]], dict[str, Box]]:
    """Bring an arrangement that snapping pushed out back inside, as a rigid body.

    Every module's offset is snapped to the compilation lattice (its pin tips have
    to stay on one lattice), so an arrangement anchored exactly at the page's
    margin can end up a lattice step outside it. The fix is a translation of the
    whole arrangement — never a change to a gap, a frame or a text size — and it is
    applied only when the arrangement is outside; an arrangement that fits is left
    exactly where the anchoring put it.
    """
    occupied = _union(frames.values())
    dx = 0.0
    dy = 0.0
    if occupied[2] > inner[2] + 1e-6:
        dx = -math.ceil((occupied[2] - inner[2]) / grid) * grid
    elif occupied[0] < inner[0] - 1e-6:
        dx = math.ceil((inner[0] - occupied[0]) / grid) * grid
    if occupied[3] > inner[3] + 1e-6:
        dy = -math.ceil((occupied[3] - inner[3]) / grid) * grid
    elif occupied[1] < inner[1] - 1e-6:
        dy = math.ceil((inner[1] - occupied[1]) / grid) * grid
    if dx == 0.0 and dy == 0.0:
        return offsets, frames
    moved = {
        name: (offset[0] + dx, offset[1] + dy) for name, offset in offsets.items()
    }
    shifted = {
        name: (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)
        for name, box in frames.items()
    }
    return moved, shifted


# --------------------------------------------------------- stage 4d: the merge


@dataclass
class _Drawn:
    """The merged page drawing, in *page* coordinates.

    One object for the four lists the page places plus the wire list the page is
    about to add, because everything downstream — the obstacle set a wire is
    routed against, the ports, the plan — has to be in the same coordinate space.
    Mixing a module-local body box into a page-coordinate search is exactly the
    defect that lets a wire cross a part: it was written once and the checker
    caught it, which is the reason the drawing is built before anything reads it.
    """

    parts: list[LayoutPart] = field(default_factory=list)
    segments: list[LayoutSegment] = field(default_factory=list)
    labels: list[LayoutLabel] = field(default_factory=list)
    symbols: list[LayoutPowerSymbol] = field(default_factory=list)
    texts: list[LayoutText] = field(default_factory=list)
    ports: dict[str, list[PagePort]] = field(default_factory=dict)


def _merge(
    by_id: Mapping[str, _Assembled],
    order: Sequence[str],
    offsets: Mapping[str, tuple[float, float]],
) -> _Drawn:
    """Translate every module's drawing onto its slot and concatenate.

    Deterministic in everything: the module order is the placement order, each
    module's own objects keep the module compiler's order, and the page's ports
    are re-stated in page coordinates.
    """
    drawn = _Drawn()
    for name in order:
        item = by_id[name]
        dx, dy = offsets[name]
        for part in item.plan.parts:
            drawn.parts.append(LayoutPart(
                part_id=part.part_id, reference=part.reference,
                symbol_ref=part.symbol_ref, symbol_hash=part.symbol_hash,
                x=part.x + dx, y=part.y + dy, rotation=part.rotation,
                mirror=part.mirror,
                # 536: only the pose moves.  A part's group/island is what it was
                # placed in, so the translation copies it verbatim rather than
                # re-deriving it from the module the page happened to pack it in.
                group=part.group, island=part.island,
            ))
        for segment in item.plan.segments:
            drawn.segments.append(LayoutSegment(
                net=segment.net,
                points=[(x + dx, y + dy) for x, y in segment.points],
            ))
        for label in item.plan.labels:
            drawn.labels.append(LayoutLabel(
                net=label.net, text=label.text,
                bbox=(label.bbox[0] + dx, label.bbox[1] + dy,
                      label.bbox[2] + dx, label.bbox[3] + dy),
                x=label.x + dx, y=label.y + dy, rotation=label.rotation,
                part_id=label.part_id, stub=label.stub,
                stub_min=label.stub_min, row_model=label.row_model,
                text_mode=label.text_mode,
            ))
        for symbol in item.plan.power_symbols:
            drawn.symbols.append(LayoutPowerSymbol(
                symbol_ref=symbol.symbol_ref, symbol_hash=symbol.symbol_hash,
                net=symbol.net, x=symbol.x + dx, y=symbol.y + dy,
                rotation=symbol.rotation,
            ))
        for text in item.plan.texts:
            drawn.texts.append(LayoutText(
                kind=text.kind, text=text.text,
                bbox=(text.bbox[0] + dx, text.bbox[1] + dy,
                      text.bbox[2] + dx, text.bbox[3] + dy),
                part_id=text.part_id,
                x=None if text.x is None else text.x + dx,
                y=None if text.y is None else text.y + dy,
                rotation=text.rotation,
            ))
        drawn.ports[name] = [
            PagePort(
                module=port.module, net=port.net, kind=port.kind,
                x=port.x + dx, y=port.y + dy, partner=port.partner,
            )
            for port in item.ports
        ]
    return drawn


# ------------------------------------------------- stage 4e: cross-module wires


def _wire_shared_nets(
    ctx: _Context,
    variant: _Variant,
    index: Mapping[str, int],
    by_id: Mapping[str, _Assembled],
    drawn: _Drawn,
    frames: Mapping[str, Box],
) -> _Drawn | GrammarFailure:
    """Draw every wire the page decided a main-path edge needs, or say why not.

    **Retired as a drawing stage (700AN).** A page draws no conductor between two
    islands (S-15 / multi-island sec.7), so :func:`_net_style` never answers
    :data:`PAGE_PORT_WIRE` and this stage returns the merged drawing unchanged.
    It is kept as the named stage — and as a tripwire — rather than deleted so a
    future caller that puts ``PAGE_PORT_WIRE`` back into the port table refuses
    the page here instead of silently drawing the forbidden conductor.
    """
    for net_id in sorted(ctx.nets_by_module):
        style, _reason = _net_style(ctx, variant, net_id, index)
        if style != PAGE_PORT_WIRE:
            continue
        return GrammarFailure(
            category=FAILURE_PRESENTATION_POOR,
            subject=f"circuitSpec.nets[{net_id}]",
            detail=(
                f"net {net_id!r} was styled as one cross-module wire, and a page "
                "never draws a conductor between two islands (S-15 / "
                "multi-island sec.7: 跨岛 0 导线，只凭标签/旗标，没有例外)"
            ),
            action=(
                "report this run: the port table must state labels or flags only — "
                "a page that would wire two islands is refused, not routed"
            ),
        )
    del by_id, frames
    return drawn


def _route(
    ctx: _Context,
    net_id: str,
    start: tuple[float, float],
    end: tuple[float, float],
    by_id: Mapping[str, _Assembled],
    frames: Mapping[str, Box],
    existing: Sequence[LayoutSegment],
    reason: str,
    parts: Sequence[LayoutPart],
    labels: Sequence[LayoutLabel],
    symbols: Sequence[LayoutPowerSymbol],
    texts: Sequence[LayoutText],
) -> tuple[LayoutSegment | None, GrammarFailure | None]:
    """One orthogonal wire between two ports, around everything in the way.

    The search is the module compiler's own (`drawcompiler.lattice_router`): the
    same lattice, the same obstacle rules, the same one-bend shortcut first. The
    obstacles are the page's, in page coordinates — every module frame except the
    two this wire joins, every text box, every foreign part body, the page's
    keep-outs, the foreign pin tips and names — plus the foreign wires, so a page
    wire cannot land on another net's pin, name or wire vertex.
    """
    page = ctx.budget.page_box
    assert page is not None
    grid = ctx.budget.grid
    residue = _lattice_residue([start, end], grid)
    if residue is None:
        return None, GrammarFailure(
            category=FAILURE_LAYOUT_UNSAT,
            subject=net_id,
            detail=(
                f"the two ends of the main-path connection for net {net_id!r} "
                f"({_point_text(start)} and {_point_text(end)}) are not on one "
                f"compilation lattice of {grid:g} units, so no grid search can "
                "reach both"
            ),
            action=(
                "move the lock that put one module's pins off the page's lattice, "
                "or lower the page budget's grid to a divisor of the coordinates "
                "involved"
            ),
        )
    joined = {_frame_of(start, frames), _frame_of(end, frames)}
    corridor = _corridor(start, end, frames, joined, page)
    boxes: list[Box] = [
        box for name, box in sorted(frames.items()) if name not in joined
    ]
    boxes.extend(text.bbox for text in texts)
    boxes.extend(_foreign_bodies(parts, ctx.book, start, end))
    boxes.extend(ctx.budget.keepouts)
    # Only the obstacles the search can reach: an obstacle outside the corridor is
    # never stepped into, and the per-node cost of this search is the number of
    # boxes it scans (a page with three modules has tens of them).
    boxes = [box for box in boxes if _overlaps(box, corridor)]
    blocked = _foreign_anchors(ctx, parts, labels, symbols, net_id)
    # A foreign pin, name or flag is a wall *and* the space around it is one: the
    # lattice search rejects a step into a walled node, but a step that passes
    # between two nodes would slip through a point obstacle — and a wire over a
    # foreign pin tip is a connection the editor makes, i.e. the short 053 sec.2
    # refuses. A box narrower than one lattice step closes that.
    boxes.extend(
        (point[0] - BLOCKED_POINT_RADIUS, point[1] - BLOCKED_POINT_RADIUS,
         point[0] + BLOCKED_POINT_RADIUS, point[1] + BLOCKED_POINT_RADIUS)
        for point in sorted(blocked)
        if corridor[0] <= point[0] <= corridor[2]
        and corridor[1] <= point[1] <= corridor[3]
    )
    router = _PageRouter(
        grid=grid,
        residue=residue,
        boxes=boxes,
        bounds=corridor,
    )
    router.blocked = set(blocked)
    # Only the foreign wires the corridor holds: a step between two lattice nodes
    # inside the corridor can only run along, turn on or cross a segment that
    # reaches the corridor, so the rest is dead weight for every node's scan
    # (the same filtering the obstacle boxes get above — 057 sec.7.2).
    router.edges = [
        (item.points[index], item.points[index + 1])
        for item in existing if item.net != net_id
        for index in range(len(item.points) - 1)
        if _touches(_bounds(item.points[index:index + 2]), corridor)
    ]
    elbow = drawcompiler.one_bend_route(router, start, end, blocked)
    points = elbow
    if points is None:
        path = router.route(start, end)
        if path is None:
            return None, GrammarFailure(
                category=FAILURE_PRESENTATION_POOR,
                subject=(
                    f"presentationSpec.flow[{_edge_label(ctx, net_id)}]"
                ),
                detail=(
                    f"the main-path edge for net {net_id!r} ({reason}) could not be "
                    "routed: the corridor between the two modules on this page is "
                    "closed by a module frame, a text box, a body, a keep-out or a "
                    "foreign connection, and the edge is not downgraded to a name"
                ),
                action=(
                    "widen the module gap (a larger budget gap ladder rung), move "
                    "the keep-out that closes the corridor, place the two modules "
                    "adjacent in the flow order, or drop the mainPath mark if a "
                    "label is acceptable here"
                ),
            )
        points = drawcompiler.compress_path(path)
    assert points is not None
    # The two ends are the ports, exactly: a wire that stopped a lattice step
    # short of the pin tip would be a wire end in mid-air and a net the editor
    # never joins (the checker's `dangling-wire-end` and the merged netlist both
    # say so).
    points = [start, *points[1:-1], end]
    del by_id
    return LayoutSegment(net=net_id, points=points), None


class _PageRouter(drawcompiler.lattice_router):
    """The module compiler's lattice search, with its per-node answers remembered.

    057 sec.7.2 (the 10–14 s/variant hot spot): profiling scene 7's shape put the
    whole cost in the search's per-step questions — "is this node a wall", "is
    this step free", "is this node inside a foreign wire" — each of which scans
    every obstacle box and every foreign edge, and each of which the Dijkstra asks
    again for every arrival direction of the same node. The answers depend only
    on the node (or the ordered pair of nodes) and on the furniture, which does
    not change once the search starts, so they are remembered. **The rules are the
    parent's own** (this class only caches their answers): the search visits the
    same nodes in the same order and returns the same path, which is why the
    module compiler's router is untouched and the page's wires are unchanged.
    """

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._walls: dict[tuple[int, int], bool] = {}
        self._steps: dict[tuple[tuple[int, int], tuple[int, int]], bool] = {}
        self._crossings: dict[tuple[int, int], tuple[int, int] | None] = {}

    def _wall(self, node: tuple[int, int]) -> bool:
        known = self._walls.get(node)
        if known is None:
            known = self._walls[node] = super()._wall(node)
        return known

    def _step_free(self, node: tuple[int, int], other: tuple[int, int]) -> bool:
        key = (node, other)
        known = self._steps.get(key)
        if known is None:
            known = self._steps[key] = super()._step_free(node, other)
        return known

    def _crossing(self, node: tuple[int, int]) -> tuple[int, int] | None:
        if node in self._crossings:
            return self._crossings[node]
        found = self._crossings[node] = super()._crossing(node)
        return found


def _touches(left: Box, right: Box) -> bool:
    """Do two boxes share a point (edges included)? A segment is a thin box."""
    return (
        left[0] <= right[2] + 1e-6 and right[0] <= left[2] + 1e-6
        and left[1] <= right[3] + 1e-6 and right[1] <= left[3] + 1e-6
    )


def _corridor(
    start: tuple[float, float],
    end: tuple[float, float],
    frames: Mapping[str, Box],
    joined: set[str],
    page: Box,
) -> Box:
    """Where a page wire's search may look: around the two modules it joins.

    The page's own version of the module compiler's search corridor. It is not the
    whole sheet: a filter that had to consider every lattice node of an A4 page
    spends its time proving that a route does not exist, and a route between two
    modules stays in their neighbourhood. The corridor is their two frames grown by
    :data:`PAGE_SEARCH_MARGIN` and clipped to the sheet less :data:`PAGE_MARGIN` —
    which is where *drawn* geometry stops, while a module's frame may reach into
    that margin by its own padding (534) — so a wire can still detour around a
    keep-out that sits between the modules, and a wire that would have to leave the
    neighbourhood is one the page would rather refuse (056 sec.3's "the detour
    obligation is on the wire", read with 053's corridor).
    """
    boxes = [box for name, box in sorted(frames.items()) if name in joined]
    if not boxes:
        boxes = [_bounds([start, end])]
    grown = _grow(_union(boxes), PAGE_SEARCH_MARGIN)
    inner = (
        page[0] + PAGE_MARGIN, page[1] + PAGE_MARGIN,
        page[2] - PAGE_MARGIN, page[3] - PAGE_MARGIN,
    )
    return (
        max(grown[0], inner[0]), max(grown[1], inner[1]),
        min(grown[2], inner[2]), min(grown[3], inner[3]),
    )


def _grow(box: Box, margin: float) -> Box:
    return (box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin)


def _foreign_bodies(
    parts: Sequence[LayoutPart],
    book: Mapping[str, SymbolProfile],
    start: tuple[float, float],
    end: tuple[float, float],
) -> list[Box]:
    """The bodies a wire may not cross: every part's body but its own two ends'.

    The same rule `readability`'s `wire-through-body` applies ("a wire between its
    own two pins may enter its own body"), so the search and the checker agree
    about what a legal wire is — in *page* coordinates, which is where the wire is.
    """
    ends = {_round(start), _round(end)}
    out: list[Box] = []
    for part in parts:
        profile = book.get(part.symbol_ref)
        if profile is None or profile.body is None:
            continue
        tips = {_round(_posed_pin(profile, part, pin)) for pin in profile.pins}
        if ends & tips:
            continue
        body = _body_box(profile, part)
        if body is not None:
            out.append(body)
    return out


def _foreign_anchors(
    ctx: _Context,
    parts: Sequence[LayoutPart],
    labels: Sequence[LayoutLabel],
    symbols: Sequence[LayoutPowerSymbol],
    net_id: str,
) -> set[tuple[float, float]]:
    """Pin tips, label anchors and flag anchors that are **not** this net's.

    A wire vertex landing on one of these is a connection in the editor's model
    (053 sec.2's short), so they are walls to the search. Membership comes from the
    circuit — ``<partId>.<pin>`` on a net the spec declares — rather than from
    guessing at the drawing, so a pin the drawing leaves unnamed is still its own
    node's.
    """
    mine = set(ctx.circuit.net(net_id).members) if ctx.circuit.net(net_id) else set()
    blocked: set[tuple[float, float]] = set()
    for part in parts:
        profile = ctx.book.get(part.symbol_ref)
        if profile is None:
            continue
        for pin in profile.pins:
            if f"{part.part_id}.{pin.number}" in mine:
                continue
            blocked.add(_round(_posed_pin(profile, part, pin)))
    for label in labels:
        if label.net != net_id:
            blocked.add(_round((label.x, label.y)))
    for symbol in symbols:
        if symbol.net != net_id:
            blocked.add(_round((symbol.x, symbol.y)))
    return blocked


# -------------------------------------------------------- stage 5: the gate


_PAGE_GATE_PHYSICAL_KEEPS = frozenset({
    readability.KIND_MODULE_FRAME_OVERFLOW,
    readability.KIND_PAGE_KEEPOUT_CONFLICT,
    readability.KIND_MODULE_PART_UNASSIGNED,
})


def _page_gate_keeps(page: PageLayoutPlan, item: readability.HardViolation) -> bool:
    """Whether a page-domain finding still refuses a lightweight draft candidate.

    Kept hard: sheet overflow, true module-frame area overlap (distinct from the
    clear-space ``module_gap`` spacing that shares ``module-frame-overlap``), title
    block / keep-out conflicts and module part-ownership facts.  Frame-line, mainPath
    and expression-style findings and gap-only spacing become ``notes``.
    """
    if item.kind in _PAGE_GATE_PHYSICAL_KEEPS:
        return True
    if item.kind != readability.KIND_MODULE_FRAME_OVERLAP:
        return False
    frames = {f"pageLayout.modules[{m.id}]": m.frame for m in page.modules}
    boxes = [frames[name] for name in item.objects if name in frames]
    if len(boxes) != 2:
        return True
    a, b = boxes
    return (
        a[0] < b[2] - 1e-6 and b[0] < a[2] - 1e-6
        and a[1] < b[3] - 1e-6 and b[1] < a[3] - 1e-6
    )


def _gate(
    ctx: _Context,
    variant: _Variant,
    page: PageLayoutPlan,
    assembled: Sequence[_Assembled],
    offsets: Mapping[str, tuple[float, float]],
) -> tuple[PageLayoutPlan | None, GrammarFailure | None, list[str], None, str]:
    """Both checkers, in the order that gives the most useful refusal first.

    The page domain runs first, then the merged drawing's readability check.
    Lightweight draft policy: refuse only physical page overflow, true module-frame
    overlap, keep-out / part-ownership keeps and the five ``GATE_HARD_KINDS``;
    other page-domain and readability findings are carried in ``notes``.
    """
    keepouts = list(ctx.budget.keepouts)
    page_check = readability.check_page(
        page,
        ctx.circuit,
        ctx.presentation,
        ctx.book,
        keepouts=keepouts,
        module_gap=ctx.budget.module_gap,
    )
    page_refusing = [
        item for item in page_check.hard_violations
        if _page_gate_keeps(page, item)
    ]
    page_tolerated = [
        item for item in page_check.hard_violations
        if not _page_gate_keeps(page, item)
    ]
    if page_refusing:
        page_check_hard = readability.CheckResult(
            hard_violations=page_refusing,
            soft_metrics=page_check.soft_metrics,
            soft_reasons=page_check.soft_reasons,
        )
        return None, _page_failure(variant, page_check_hard), [
            item.render() for item in page_refusing
        ], None, page_refusing[0].kind
    view = _page_presentation_view(ctx, offsets, page.plan)
    drawing_check = readability.check(
        page.plan,
        ctx.circuit,
        view,
        ctx.book,
        page_box=ctx.budget.page_box,
        keepouts=keepouts,
        grid=ctx.budget.grid,
    )
    drawing_refusing, drawing_tolerated = drawcompiler.island_gate_violations(
        drawing_check.hard_violations
    )
    if drawing_refusing:
        return None, GrammarFailure(
            category=FAILURE_LAYOUT_UNSAT,
            subject="page",
            detail=(
                f"{variant.label}: the independent readability checker refused "
                f"{len(drawing_refusing)} hard violation(s) on the "
                "merged page drawing — "
                + drawing_refusing[0].render()
            ),
            action=(
                "this is a page-compiler geometry problem, not a spec problem: the "
                "page box, the gap ladder or the module set has to change before "
                "this arrangement can be drawn"
            ),
        ), [item.render() for item in drawing_refusing], None, drawing_refusing[0].kind
    tolerance_notes = list(
        drawcompiler.island_gate_tolerance_notes(list(drawing_tolerated))
    )
    if page_tolerated:
        shown = "; ".join(item.render() for item in page_tolerated[:8])
        more = len(page_tolerated) - min(8, len(page_tolerated))
        tolerance_notes.append(
            f"lightweight page gate kept {len(page_tolerated)} non-hard page-domain "
            f"finding(s) in notes: {shown}"
            + (f" (+{more} more)" if more else "")
        )
    # 534 R5: the same floor the island gate refuses on, read here as a **named
    # breach** rather than a refusal. The reason is which compiler draws the parts:
    # a page's module interiors come from :func:`drawcompiler._place_chain_and_shelf`,
    # whose own pitch is ``channel``-driven (`drawcompiler.py:` the chain walk), so
    # refusing on the page's merged drawing would take every 534-class page out of
    # production with no drawer able to replace it — the ordering key reads the
    # breach, the evidence states it, and a reader sees it without opening a probe.
    #
    # 695 (637A-03): the floor is **not** measured here any more. It is a note on a
    # page the caller receives, and the ranking does not read it (`_measure` reads
    # the metrics, the findings and the two evidence violation lists — never the
    # note), so measuring it per *gated* candidate meant judging the same kind of
    # page once for every variant the search built and then throwing most of those
    # readings away when `ranked` was cut to `max_candidates`. It is measured once
    # per **listed** page, after the ranking, in :func:`_record_soft_floor`. The
    # measurement (695 probe, eight offline scenes) is why this is a deferral and
    # not a cache: every call's `geometry_sha256()` was a different page, so a
    # memo keyed on the geometry would have answered exactly as many times as it
    # was asked.
    findings = _module_findings(ctx, variant)
    page.plan.evidence = LayoutEvidence(
        checker=readability.CHECKER_NAME,
        hard_violations=[],
        grammar_findings=findings,
        soft_metrics=dict(drawing_check.soft_metrics),
        soft_reasons={
            key: " | ".join(value)
            for key, value in drawing_check.soft_reasons.items()
        },
        notes=[
            f"the merged page drawing, compiled by {PAGE_COMPILER_NAME}; every "
            "module was drawn by the single-module compiler and then translated",
            f"checked by {readability.CHECKER_NAME} on the merged drawing and by "
            f"{readability.PAGE_CHECKER_NAME} on the page",
            "the grammar findings are the modules' own, each prefixed with the "
            "module it belongs to: a page has no single grammar to bind",
            *tolerance_notes,
        ],
    )
    page.page_evidence = LayoutEvidence(
        checker=readability.PAGE_CHECKER_NAME,
        hard_violations=[],
        grammar_findings=[],
        soft_metrics=dict(page_check.soft_metrics),
        soft_reasons={
            key: " | ".join(value)
            for key, value in page_check.soft_reasons.items()
        },
        notes=[
            f"page domain checked by {readability.PAGE_CHECKER_NAME}: the eight "
            "page constraints, against the frames the page states",
            *tolerance_notes,
        ],
    )
    if tolerance_notes:
        page.plan.notes.extend(tolerance_notes)
    if variant.compact:
        page.notes.append(
            f"page of {len(assembled)} module(s) packed compact "
            f"(pageArrangement.strategy='compact', module gap "
            f"{ctx.budget.module_gap:g}, origins from pagepacking.pack_frames): "
            + ", ".join(f"{item.module.id}@{offsets[item.module.id][0]:g}"
                        for item in assembled)
        )
    else:
        page.notes.append(
            f"page of {len(assembled)} module(s) in "
            f"{max(1, min(variant.columns, len(variant.order)))} column(s): "
            + ", ".join(f"{item.module.id}@{offsets[item.module.id][0]:g}"
                        for item in assembled)
        )
    return page, None, [], None, ""


def _record_soft_floor(
    page: PageLayoutPlan, book: Mapping[str, SymbolProfile]
) -> None:
    """Append the style spec's soft floor reading to one **listed** page (695).

    534 R5's reading, unchanged in wording and in inputs: the same
    :func:`readability.soft_floor_violations`, the same page's plan and the same
    ``soft_metrics`` :func:`_gate` recorded on its evidence. What moved is *when*
    and *how often* — 637A-03 measured the floor once for every candidate the
    search gated, and a candidate beyond ``budget.max_candidates`` never reaches a
    caller, so its note was a reading nobody could read. This runs on
    ``result.pages`` after the ranking instead, so the number of calls is bounded
    by the number of pages the caller is handed rather than by the number of
    variants the search built.
    """
    soft_floor = readability.soft_floor_violations(
        page.plan, page.plan.evidence.soft_metrics, book,
    )
    if soft_floor:
        line = (
            "style spec soft floor — "
            + f"{len(soft_floor)} breach(es), recorded not refused "
            "(534 R5; the island gate refuses on the same numbers): "
            + "; ".join(soft_floor)
        )
    else:
        line = "style spec soft floor (534 R5): no breach"
    page.plan.evidence.notes.append(line)


def _module_findings(ctx: _Context, variant: _Variant) -> list[str]:
    """Every module's own grammar findings, prefixed with the module they belong to.

    The page has no single grammar to bind (a page mixes an LDO with a divider), so
    the expression layer of the ranking reads the findings the *modules* made about
    their own drawings — which is also why a page-level grammar finding would be
    the wrong thing to invent.
    """
    out: list[str] = []
    for module in ctx.modules:
        compiled = ctx.results.get(module.id)
        if compiled is None or not compiled.ok:
            continue
        candidates = compiled.candidates
        plan = candidates[min(variant.generation, len(candidates) - 1)]
        out.extend(
            f"modules[{module.id}]: {finding}"
            for finding in plan.evidence.grammar_findings
        )
    return out


def _page_failure(variant: _Variant, checked: readability.CheckResult) -> GrammarFailure:
    """Map a page-domain violation to one of 053 sec.4's four categories.

    Two of the eight kinds name something the *caller* can change, and they are
    reported as `presentation-poor` with an action: a keep-out sitting on a module,
    and a main-path edge that could not be a wire. The rest (frames overlapping,
    a wire through a frame, one net stated two ways) are this compiler's own
    geometry problems on a page whose input is not contradictory — `layout-unsat`,
    and the action says so.
    """
    first = checked.hard_violations[0]
    rendered = [item.render() for item in checked.hard_violations]
    if first.kind == readability.KIND_PAGE_KEEPOUT_CONFLICT:
        return GrammarFailure(
            category=FAILURE_PRESENTATION_POOR,
            subject=first.objects[0],
            detail=(
                f"{variant.label}: {first.evidence}. Every arrangement the page "
                "tried puts a module frame there, so there is no placement left to "
                "choose"
            ),
            action=(
                "move the keep-out off the module's positions (make it smaller, or "
                "move it to the margin the modules are not using), state a larger "
                "page, or ungroup the modules so the crowded part is not a rigid "
                "body — the page does not shrink a module's drawing to get out of "
                "the way"
            ),
        )
    if first.kind == readability.KIND_CROSS_ISLAND_MAIN_PATH:
        return GrammarFailure(
            category=FAILURE_PRESENTATION_POOR,
            subject=first.objects[0],
            detail=f"{variant.label}: {first.evidence}",
            action=(
                "if the two modules are one copper connection, merge them into one "
                "module/island and drop the mark; if they really are separate "
                "islands, drop the mainPath mark and let the existing labels/flags "
                "express the boundary — the page never draws a cross-island wire"
            ),
        )
    if first.kind == readability.KIND_CROSS_MODULE_WIRE:
        return GrammarFailure(
            category=FAILURE_LAYOUT_UNSAT,
            subject=first.objects[0],
            detail=f"{variant.label}: {first.evidence}",
            action=(
                "this compiler does not draw a cross-module conductor; report this "
                "run, and check that no module's own drawing reaches into another "
                "module's frame"
            ),
        )
    return GrammarFailure(
        category=FAILURE_LAYOUT_UNSAT,
        subject="page",
        detail=f"{variant.label}: {first.evidence}",
        action=(
            "this is a page-compiler geometry problem on a consistent input, not a "
            "spec problem: report it, or change the page box, the module gap or the "
            "module set. The full page-domain report is: " + " | ".join(rendered[:3])
        ),
    )


def _page_presentation_view(
    ctx: _Context,
    offsets: Mapping[str, tuple[float, float]],
    merged: LayoutPlan | None = None,
) -> PresentationSpec:
    return page_presentation_view(
        ctx.presentation, ctx.modules, offsets, merged, ctx.results)


def page_presentation_view(
    presentation: PresentationSpec,
    modules: Sequence[PresentationModule | PageModule],
    offsets: Mapping[str, tuple[float, float]],
    merged: LayoutPlan | None = None,
    results: Mapping[str, drawcompiler.CompileResult] | None = None,
) -> PresentationSpec:
    """The presentation as the *page* reads it: the locks translated with their modules.

    A lock inside a module is honoured inside that module (the module compile
    places the part exactly there, and the page translates the whole frame), so the
    page's version of the lock is the module-local one plus the module's own
    offset. Passing the untranslated locks to the nine would report every lock in
    the drawing as violated — the page would be measuring an engineer's coordinates
    against a frame that did not exist when they were written.

    A **page** lock (057 sec.3) is already in page coordinates and is passed as it
    is — the nine's own `user-lock-violated` then checks, independently of the
    placement that derived the origin, that the part really is on the lock point.
    It pins a position, so its rotation is read from the drawing (the pose is the
    module's, and a module lock on the same part still checks it).

    Which module's offset a module lock travels by is :func:`_shared_part_owner`'s
    answer, not the last module that happens to list the part: 689 made a shared
    part have exactly one owner, and a lock on it has to be translated by the same
    module the page drew it in — otherwise the lock is measured against the wrong
    frame. A part in one module is unchanged (the loop's first occurrence is its
    only occurrence).
    """
    owner: dict[str, str] = _shared_part_owner(presentation, results)
    for module in modules:
        for part_id in module.parts:
            owner.setdefault(part_id, module.id)
    locks: list[UserLock] = []
    for lock in presentation.user_locks:
        if lock.is_page:
            part = merged.part(lock.part_id) if merged is not None else None
            locks.append(UserLock(
                part_id=lock.part_id, x=lock.x, y=lock.y,
                rotation=part.rotation if part is not None else 0.0,
                scope=lock.scope,
            ))
            continue
        dx, dy = offsets.get(owner.get(lock.part_id, ""), (0.0, 0.0))
        locks.append(UserLock(
            part_id=lock.part_id, x=lock.x + dx, y=lock.y + dy,
            rotation=lock.rotation,
        ))
    return dataclasses.replace(presentation, user_locks=locks)


def _no_candidate_failures(result: PageCompileResult) -> list[GrammarFailure]:
    """Why no variant produced a page — every measured cause a caller can act on.

    A finite search that found nothing says so: the count of variants tried is
    always in the line. Two causes are reported together when both occurred,
    because they are two different things to change: a keep-out sitting on every
    arrangement (move it) and a page smaller than the smallest arrangement (enlarge
    the page). When neither applies, the first variant's own failure is the answer,
    and each one carries its measured numbers and an action.
    """
    with_failure = [item for item in result.rejected if item.failure is not None]
    tried = len(result.rejected)
    if not with_failure:
        return [GrammarFailure(
            category=FAILURE_LAYOUT_UNSAT,
            subject="page",
            detail=(
                f"{tried} variant(s) were built and none produced a page, and none "
                "recorded a reason (report this: a refusal without a reason is what "
                "053 sec.4 forbids)"
            ),
            action="report this run; the page compiler is expected to name its reason",
        )]
    out: list[GrammarFailure] = []
    named: dict[tuple[str, str], PageRejection] = {}
    for item in with_failure:
        if not item.kind:
            continue
        key = (item.kind, item.failure.subject if item.failure else "")
        named.setdefault(key, item)
    # The causes a caller can act on, most concrete first: a keep-out to move, a
    # packing search that answered, a main-path edge whose mark has to be dropped.
    # Each is measured and named, and reporting only one of them would send the
    # caller back with half the answer — a named cause no longer hides the rest.
    for kind in (
        # 057 sec.3: a lock that makes every candidate illegal is named first —
        # it is the input the author wrote to pin the page, so it is the first
        # thing to reconsider ("全部非法 → presentation-poor 点名锁").
        KIND_PAGE_LOCK_CONTRADICTION,
        KIND_PAGE_LOCK_CONFLICT,
        readability.KIND_PAGE_KEEPOUT_CONFLICT,
        # 636A-03 (the half left after 97c2f13): the packer's three answers are
        # the packer's *own* reading — 687 made the detail say "stopped on time"
        # or "within max_nodes", and the kind is the one label that tells the
        # three apart at a glance ("packing-unsat" / "-truncated" / "-rejected").
        # Listed after a keep-out on purpose: the keep-out is an input the author
        # can edit directly, while a packing refusal is the *result* of the page
        # the author wrote, so the input comes first and the result after it.
        KIND_PACKING_UNSAT,
        KIND_PACKING_TRUNCATED,
        KIND_PACKING_REJECTED,
        readability.KIND_CROSS_ISLAND_MAIN_PATH,
        readability.KIND_CROSS_MODULE_WIRE,
    ):
        for (found, _subject), item in sorted(named.items()):
            if found == kind:
                out.append(_counted(item, tried, "variant(s)"))
    needing = [item for item in with_failure if item.need is not None]
    if needing:
        best = min(needing, key=lambda item: (item.need[0] * item.need[1], item.need))
        assert best.failure is not None and best.need is not None
        out.append(GrammarFailure(
            category=best.failure.category,
            subject=best.failure.subject,
            detail=(
                f"{best.failure.detail} — {tried} arrangement(s) were built and "
                "refused inside the stated page, and the smallest of them needs "
                f"{best.need[0]:g} x {best.need[1]:g} canvas units (a finite search "
                "says 'not found inside the page', never 'no solution')"
            ),
            action=best.failure.action,
        ))
    if not out:
        out.append(_counted(with_failure[0], tried, "variant(s)"))
    return out


def _counted(item: PageRejection, tried: int, noun: str) -> GrammarFailure:
    assert item.failure is not None
    return GrammarFailure(
        category=item.failure.category,
        subject=item.failure.subject,
        detail=(
            f"{item.failure.detail} — {tried} {noun} were built and refused"
        ),
        action=item.failure.action,
    )


# ------------------------------------------------------------------ geometry


def _part_extent(profile: SymbolProfile, part: LayoutPart) -> Box:
    """A placed part's extent: its body and every pin tip (the compiler's rule)."""
    xs: list[float] = []
    ys: list[float] = []
    body = _body_box(profile, part)
    if body is not None:
        xs.extend([body[0], body[2]])
        ys.extend([body[1], body[3]])
    for pin in profile.pins:
        point = _posed_pin(profile, part, pin)
        xs.append(point[0])
        ys.append(point[1])
    if not xs:
        return (part.x, part.y, part.x, part.y)
    return (min(xs), min(ys), max(xs), max(ys))


def _body_box(profile: SymbolProfile, part: LayoutPart) -> Box | None:
    """A placed part's drawn body — through the one :func:`pose_box` fold (147)."""
    return pose_box(
        profile.body,
        rotation=int(part.rotation), mirror=part.mirror, ox=part.x, oy=part.y,
    )


def _glyph_box(
    profile: SymbolProfile, rotation: float, origin: tuple[float, float]
) -> Box | None:
    """A flag's glyph box: the one box `drawcompiler.flag_box` reserves (060).

    A flag profile states its glyph *away from the pin*; the number in the plan
    is the rotation the editor is given. Deriving the box here from the plan's
    own rotation would put the page's keep-outs on the other side of the flag
    from the glyph the compiler reserved room for.
    """
    return flag_glyph_box(profile, rotation=rotation, anchor=origin)


def _posed_pin(profile: SymbolProfile, part: LayoutPart, pin: Any) -> tuple[float, float]:
    point = transform_point(
        pin.tip[0], pin.tip[1], rotation=int(part.rotation), mirror=part.mirror,
        ox=part.x, oy=part.y,
    )
    return _round(point)


def _pin_points(
    plan: LayoutPlan, book: Mapping[str, SymbolProfile]
) -> dict[str, tuple[float, float]]:
    """``"<partId>.<pin>" -> page (module-local) coordinates`` for every pin."""
    out: dict[str, tuple[float, float]] = {}
    for part in plan.parts:
        profile = book.get(part.symbol_ref)
        if profile is None:
            continue
        for pin in profile.pins:
            out[f"{part.part_id}.{pin.number}"] = _posed_pin(profile, part, pin)
    return out


def _port_point(
    members: Iterable[str],
    pins: Mapping[str, tuple[float, float]],
    direction: tuple[float, float],
) -> tuple[float, float] | None:
    """The member pin tip of this net that faces `direction` (056 sec.2's rule).

    "端口点 = 模块内该共享网已放置的引脚尖端或旗标点": the port is a point at
    which the module's own drawing *already carries the net as a conductor* — a
    pin tip of one of its members. The facing tip is chosen so the label or the
    wire leaves towards the module it talks to; ties break on the member name, so
    two runs pick the same one.

    A flag's own anchor is deliberately not a candidate here: a flag may sit a
    lead-wire's length away from its pin, and a port that has to survive the flag
    being re-stated (as a label, or as a whole wire) has to be a point the net's
    *wiring* still holds afterwards. The flag branch of :func:`_port` reads the
    anchors it keeps directly from the plan.

    The membership comes from the module-local circuit, so a pin the drawing leaves
    unnamed is still known to be (or not to be) this net's.
    """
    wanted = set(members)
    candidates = [
        (point[0], point[1], member)
        for member, point in pins.items()
        if member in wanted
    ]
    if not candidates:
        return None
    axis = 0 if direction[0] != 0 else 1
    sign = direction[0] if axis == 0 else direction[1]
    ranked = sorted(
        candidates, key=lambda item: (-sign * item[axis], item[2], item[0], item[1])
    )
    return _round((ranked[0][0], ranked[0][1]))


def _port_members(
    ctx: _Context,
    plan: LayoutPlan,
    module: PresentationModule,
    net_id: str,
) -> tuple[list[str], GrammarFailure | None]:
    """This net's members in the drawing's own pin spelling (548C3-②).

    A spec names a pin either way: ``U1.VSS`` is the **number** the MCU profile
    gives that pad, ``J1.VCC`` is a **name** on the LCD one, while
    :func:`_pin_points` is keyed by the profile's numbers only. The one ruler
    that maps a token to that number is
    :func:`readability._profile_pin_ruler` ("number first, then name"), so the
    page asks it instead of comparing spellings — a second table here would be
    the two-rulers defect (115-②/548C2 C3). A member the symbol genuinely lacks
    is a named refusal, never a silent ``None`` and never a near match.
    """
    local = ctx.views[module.id][0].net(net_id)
    if local is None:
        return [], None
    # Local import: readability owns the ruler, and importing it at module level
    # would make the page compiler depend on the gate it is judged by.
    from boardwise.engines.readability import _profile_pin_ruler

    parts = {part.part_id: part for part in plan.parts}
    out: list[str] = []
    for member in sorted(local.members):
        part_id, _, token = member.partition(".")
        part = parts.get(part_id)
        profile = ctx.book.get(part.symbol_ref) if part is not None else None
        number = _profile_pin_ruler(profile, token)
        if profile is None or not any(
            str(pin.number) == number for pin in profile.pins
        ):
            numbers = (
                [
                    f"{pin.number}/{pin.name}" if pin.name and pin.name != pin.number
                    else str(pin.number)
                    for pin in profile.pins
                ]
                if profile
                else []
            )
            where = (
                f"this module's drawing holds no part {part_id!r}"
                if part is None
                else f"symbol {profile.symbol_ref!r} carries no pin {token!r}"
            )
            return [], GrammarFailure(
                category=FAILURE_FACTS_MISSING,
                subject=f"modules[{module.id}]",
                detail=(
                    f"net {net_id!r} names member {member!r}, but {where} "
                    f"(the symbol's pins are "
                    f"{', '.join(numbers) if numbers else 'none'})"
                ),
                action=(
                    "name the member with a pin the symbol carries (number or "
                    "name), or fix the symbol; the page resolves a member through "
                    "the profile's own ruler and does not guess a near match"
                ),
            )
        out.append(f"{part_id}.{number}")
    return out, None


def _label_port_point(
    plan: LayoutPlan,
    net_id: str,
    members: Sequence[str],
    pins: Mapping[str, tuple[float, float]],
    point: tuple[float, float],
    direction: tuple[float, float],
    occupied: list[Box],
) -> tuple[tuple[float, float], tuple[float, float]]:
    """Where a page-added fallback label stands **and which way its box faces**.

    The host names a label's net on the **conductor the label's anchor lies on**
    (:func:`core.layoutplan.label_wire_indices`): every run through that point
    becomes a name carrier, and the name is printed at the midpoint of each
    carrier's longest run. A fallback label put straight on a module pin tip
    therefore turns the module's own wiring into printed rows — the E2 page got
    ``texts[7] 'LED'`` pressed by the GND name row and a vertical GND row on the
    LCD connector's 50-unit vertical run.

    So when the port point already lies on the module's conductor, the page
    gives the label a short **lead of its own** instead: the only carrier is then
    the lead, and the lead is chosen horizontal (S-20: text is always horizontal,
    `readability`'s ``name-row-vertical``) with its body, name row and box all
    clear of the module's existing ink. The lead length is the compiler's own
    straight-stub ladder (:data:`drawapply.LABEL_STUB_LENGTHS_STRAIGHT`), not a
    new threshold. When no lead is legal the old anchor is kept — the
    readability gate then refuses the page by name instead of hiding the row.
    """
    if not _rides_conductor(plan, net_id, point):
        # A bare pin tip (no conductor under it) is not a name carrier at all —
        # that is how the module draws its own local labels, and it needs no lead.
        return point, direction
    lead = _own_label_lead(plan, net_id, members, pins, direction, occupied)
    if lead is None:
        plan.notes.append(
            f"net {net_id}: the page's label at {_point_text(point)} would ride "
            "the module's own conductor and no legal horizontal lead was found; "
            "the anchor is kept and the readability gate refuses it by name"
        )
        return point, direction
    origin, end, step = lead
    plan.segments.append(LayoutSegment(net=net_id, points=[origin, end]))
    occupied.append(
        (min(origin[0], end[0]) - 1.0, origin[1] - 1.0,
         max(origin[0], end[0]) + 1.0, origin[1] + 1.0)
    )
    plan.notes.append(
        f"net {net_id}: the page's label is carried by its own lead "
        f"{_point_text(origin)} -> {_point_text(end)} (548C3: a page label must "
        "not turn the module's existing conductor into a name carrier)"
    )
    return end, step


def _rides_conductor(
    plan: LayoutPlan, net_id: str, point: tuple[float, float]
) -> bool:
    """Does `point` lie on a conductor of `net_id` (a name carrier if labelled)?"""
    for segment in plan.segments:
        if segment.net != net_id:
            continue
        points = [(float(x), float(y)) for x, y in segment.points]
        for start, stop in zip(points, points[1:]):
            if _on_run(point, start, stop):
                return True
    return False


def _on_run(
    point: tuple[float, float],
    start: tuple[float, float],
    stop: tuple[float, float],
) -> bool:
    """Is `point` on the axis-aligned run ``start``-``stop`` (ends included)?"""
    if abs(start[0] - stop[0]) <= 1e-9:
        return abs(point[0] - start[0]) <= 1e-6 and (
            min(start[1], stop[1]) - 1e-6
            <= point[1]
            <= max(start[1], stop[1]) + 1e-6
        )
    if abs(start[1] - stop[1]) <= 1e-9:
        return abs(point[1] - start[1]) <= 1e-6 and (
            min(start[0], stop[0]) - 1e-6
            <= point[0]
            <= max(start[0], stop[0]) + 1e-6
        )
    return False


def _own_label_lead(
    plan: LayoutPlan,
    net_id: str,
    members: Sequence[str],
    pins: Mapping[str, tuple[float, float]],
    direction: tuple[float, float],
    occupied: Sequence[Box],
) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float]] | None:
    """The first legal horizontal lead ``(pin tip, far end, direction)``.

    Order: the compiler's straight-stub ladder shortest first (a name stub is as
    short as the picture allows), then the net's member pins in the port's own
    facing order (:func:`_port_point`'s key), then the two horizontal directions
    with the port's preferred side first. A candidate is legal only when its
    body, the name row the host would print on it, and the label's box are all
    clear of the module's existing ink. A lead that would duplicate a conductor
    of its own net is refused, unless the pin's own run already leaves in that
    direction: then the lead starts at that run's **far end**, so the straight
    line is drawn once and the label's anchor stands beyond it.
    """
    from boardwise.core.textmetrics import wire_name_row
    from boardwise.engines.drawapply import LABEL_STUB_LENGTHS_STRAIGHT

    tips: list[tuple[tuple[float, float], str]] = []
    for member in members:
        tip = pins.get(member)
        if tip is not None:
            tips.append((tip, member))
    if not tips:
        return None
    axis = 0 if direction[0] != 0 else 1
    sign = direction[0] if axis == 0 else direction[1]
    tips.sort(
        key=lambda item: (-sign * item[0][axis], item[1], item[0][0], item[0][1])
    )
    horizontal = [(1.0, 0.0), (-1.0, 0.0)]
    if direction[0] < 0:
        horizontal.reverse()
    runs = [
        tuple((float(x), float(y)) for x, y in segment.points)
        for segment in plan.segments
        if segment.net == net_id
    ]
    for length in LABEL_STUB_LENGTHS_STRAIGHT:
        for tip, _member in tips:
            for step in horizontal:
                for origin in _lead_origins(tip, step, runs):
                    end = (
                        origin[0] + step[0] * length,
                        origin[1] + step[1] * length,
                    )
                    body = (
                        min(origin[0], end[0]) - 1.0, origin[1] - 1.0,
                        max(origin[0], end[0]) + 1.0, origin[1] + 1.0,
                    )
                    if any(
                        _overlaps(body, box)
                        for box in occupied
                        if not _holds(box, origin)
                    ):
                        continue
                    if any(
                        _collinear_overlap(origin, end, points) for points in runs
                    ):
                        continue
                    row = wire_name_row([origin, end], net_id)
                    if row is None or not row.horizontal:
                        continue
                    if any(_overlaps(row.box, box) for box in occupied):
                        continue
                    box = _label_box(net_id, end, step, occupied)
                    if any(_overlaps(box, other) for other in occupied):
                        continue
                    return origin, end, step
    return None


def _lead_origins(
    tip: tuple[float, float],
    step: tuple[float, float],
    runs: Sequence[Sequence[tuple[float, float]]],
) -> list[tuple[float, float]]:
    """Where a lead may leave the pin: the tip, then its own run's far end.

    A connector's pin often already has a short conductor of that net running
    straight away from it (the LCD's GND stubs are 15 units west of each pin), so
    a lead drawn from the *tip* would duplicate that run. Extending from the
    run's **far end** is the same straight line drawn once: the label anchor sits
    beyond the existing conductor, and the only carrier is the new lead. The
    existing run is not a second carrier — the anchor is not on it.
    """
    origins = [tip]
    for points in runs:
        for first, second in zip(points, points[1:]):
            if abs(first[1] - tip[1]) > 1e-6 or abs(second[1] - tip[1]) > 1e-6:
                continue
            if not (_near(first, tip) or _near(second, tip)):
                continue
            far = second if _near(first, tip) else first
            along = far[0] - tip[0]
            if step[0] * along > 0.5:
                origins.append(far)
    return origins


def _near(a: tuple[float, float], b: tuple[float, float]) -> bool:
    return abs(a[0] - b[0]) <= 1e-6 and abs(a[1] - b[1]) <= 1e-6



def _holds(box: Box, point: tuple[float, float]) -> bool:
    """Does the box hold the point (its closed area)?"""
    return box[0] - 1e-6 <= point[0] <= box[2] + 1e-6 and (
        box[1] - 1e-6 <= point[1] <= box[3] + 1e-6
    )


def _collinear_overlap(
    start: tuple[float, float],
    stop: tuple[float, float],
    points: Sequence[tuple[float, float]],
) -> bool:
    """Does the horizontal lead ``start``-``stop`` duplicate an existing run?"""
    if abs(start[1] - stop[1]) > 1e-9:
        return False
    low, high = min(start[0], stop[0]), max(start[0], stop[0])
    for first, second in zip(points, points[1:]):
        if abs(first[1] - start[1]) > 1e-6 or abs(second[1] - start[1]) > 1e-6:
            continue
        a, b = min(first[0], second[0]), max(first[0], second[0])
        if min(high, b) - max(low, a) > 0.5:
            return True
    return False


def _port_direction(
    position: int, columns: int, count: int, has_later_partner: bool
) -> tuple[float, float]:
    """Which way a module faces: towards the next module the reader reaches.

    The reading order is the placement order (left to right within a row, then the
    next row down), so a module's "onward" side is east while its row has room and
    south when the next module starts the following row. A net that only has
    partners *behind* it faces backwards instead, so its name sits on the side the
    connection comes from.
    """
    columns = max(1, min(columns, count))
    row, column = divmod(position, columns)
    has_next = position + 1 < count
    if not has_later_partner:
        return (-1.0, 0.0) if column == 0 and row > 0 else (0.0, 1.0)
    if has_next and column < columns - 1:
        return (1.0, 0.0)
    if has_next:
        return (0.0, -1.0)
    return (1.0, 0.0)


def _has_later_partner(
    ctx: _Context, net_id: str, module_id: str, index: Mapping[str, int]
) -> bool:
    position = index.get(module_id, 0)
    return any(
        index.get(name, -1) > position for name in ctx.nets_by_module[net_id]
    )


def _main_path_edges(ctx: _Context, pair: set[str]) -> list[FlowEdge]:
    return [
        edge for edge in ctx.presentation.flow
        if edge.main_path and {edge.from_module, edge.to_module} == pair
    ]


def _edge_label(ctx: _Context, net_id: str) -> str:
    """The flow edge a wired net belongs to, for a failure's object name."""
    pair = set(ctx.nets_by_module[net_id])
    edges = _main_path_edges(ctx, pair)
    if not edges:
        return f"{net_id}"
    return f"{edges[0].from_module}->{edges[0].to_module}"


def _is_bus(net: SpecNet | None) -> bool:
    """Is this net always expressed by name (053 sec.7, 069 sec.7)?

    A ground and a rail at any fan-out — 069 sec.7 retired the member count, so
    there is no threshold to state or to pass: 097 took the leftover parameter
    off the signature (it was accepted and never consulted). There is no
    exception: a `mainPath` mark never turns a bus into a wire (700AN — a page
    draws no cross-island conductor at all, and the mark itself is refused).
    """
    if net is None:
        return False
    return net.cls in ("gnd", "power")


def _adjacent(left: int, right: int, columns: int, count: int) -> bool:
    """Are two modules side by side in the grid — east/west or north/south?"""
    columns = max(1, min(columns, count))
    left_row, left_column = divmod(left, columns)
    right_row, right_column = divmod(right, columns)
    return (
        left_row == right_row and abs(left_column - right_column) == 1
    ) or (
        left_column == right_column and abs(left_row - right_row) == 1
    )


def _frame_of(point: tuple[float, float], frames: Mapping[str, Box]) -> str:
    """The module whose frame holds this point (module-id order, "" if none)."""
    for name, box in sorted(frames.items()):
        if (
            box[0] - 1e-6 <= point[0] <= box[2] + 1e-6
            and box[1] - 1e-6 <= point[1] <= box[3] + 1e-6
        ):
            return name
    return ""


def _extreme_anchor(
    points: Sequence[tuple[float, float]], direction: tuple[float, float]
) -> tuple[float, float]:
    """The anchor furthest along `direction`, with a stable tie-break."""
    axis = 0 if direction[0] != 0 else 1
    sign = direction[0] if axis == 0 else direction[1]
    ranked = sorted(points, key=lambda item: (-sign * item[axis], item))
    return _round((ranked[0][0], ranked[0][1]))


_LABEL_RINGS = (1.0, 2.0, 3.0)


def _label_box(
    net_id: str, point: tuple[float, float], preferred: tuple[float, float],
    occupied: Sequence[Box],
) -> Box:
    """Where a page-placed label's box goes: the anchor stays, the box finds room.

    The same rule the module compiler applies to its own labels (the anchor is the
    electrical fact and the box is typography, tried in four directions, with the
    preferred direction first), written here on the public font metrics because the
    page's avoidance list also holds boxes the module compiler never saw — the
    other ports of this page.

    534 adds the distance ladder :data:`_LABEL_RINGS`. Four directions at one text
    gap were not enough to be *free*, only enough to be blocked four times: a pin
    on a large part's edge has its body on three sides within a label's half-box,
    and the fourth side can hold a tap stub. When every direction at one ring is
    occupied the old code fell through to a fallback that checked nothing — the
    box the checker then reported as `[text-overlap]`. Walking the same four
    directions further out is still the same rule (the anchor does not move, and
    the name does not stop being the name), and it is the smallest step that makes
    the fallback unreachable in the geometry 534 found. The fallback stays for the
    case where even the last ring is full, and the readability gate is what
    refuses such a page rather than a silent overlap.
    """
    half_x = drawcompiler.text_width(net_id) / 2.0 + drawcompiler.TEXT_GAP
    half_y = drawcompiler.TEXT_SIZE / 2.0 + drawcompiler.TEXT_GAP
    for ring in _LABEL_RINGS:
        for direction in _directions(preferred):
            offset = (
                (direction[0] * half_x, 0.0) if direction[0] != 0.0
                else (0.0, direction[1] * half_y)
            )
            candidate = drawcompiler.font_text_box(
                net_id,
                x=point[0] + offset[0] * ring,
                y=point[1] + offset[1] * ring,
            )
            if all(not _overlaps(candidate, box) for box in occupied):
                return candidate
    return drawcompiler.font_text_box(
        net_id, x=point[0], y=point[1] + drawcompiler.TEXT_SIZE / 2.0 + drawcompiler.TEXT_GAP
    )


#: 053Z: the fixed seat ladder a **visible native** label's box is re-chosen
#: from — the near seat (box flush with the anchor, one text gap out) and the
#: second column rung, so neighbouring rows print in two x bands instead of one
#: wall. Nothing else is tried: a candidate that is not on the ladder is not a
#: smaller move, it is a different design.
_NATIVE_LABEL_SEATS = (1.0, 2.0)


def _native_label_seat(
    net_id: str,
    anchor: tuple[float, float],
    preferred: tuple[float, float],
    occupied: Sequence[Box],
    wires: Sequence[tuple[str, tuple[tuple[float, float], ...]]],
    *,
    owned_pin_sites: Sequence[tuple[str, tuple[float, float]]] = (),
) -> Box | None:
    """The first legal box for a **visible native** label, or ``None`` (053Z).

    Under `textPlacement: native-attr` the box *is* the printed row, so a box the
    compiler reserved off its own lead prints the name on a neighbour's
    conductor — P27's `CTS` (40 units) and `RI` (55). Three things are asked of a
    candidate, and all three are the same statement read three ways:

    1. it keeps the box's own size and horizontal reading — the text is unchanged,
       so :func:`drawcompiler.font_text_box` is the only box this can be;
    2. its **centre** stands on the anchor's row or column, so one straight,
       axis-aligned stub reaches it (:func:`drawapply._label_stub` lands exactly
       that run, and `readability._check_native_label_carriers` measures it);
    3. it is not printed on another net's conductor — no run of another net
       enters the box, and the stub that reaches it crosses none
       (:data:`readability.NATIVE_LABEL_CARRIER_LIMIT`). 617D read
       :data:`readability.FLAG_BODY_CLEARANCE` here so the 543d page's `RXD`
       could take its near rung; 053Z's contract
       (`tests/test_534z_label_carriers.py`, "a seat under one grid step from
       another net's conductor is skipped") pins the 10 back. 620C: with 10
       restored, **no** seat on that page's `RXD` row is legal — the box's near
       edge stands :data:`drawcompiler.TEXT_GAP` (8) from the pin and its top
       edge :data:`drawcompiler.TEXT_SIZE`/2 (4.5) below the neighbouring lead of
       a 10-unit pin pitch, so the farthest a 20-unit rung can ever stand is
       ``hypot(8, 5.5) = 9.71``; 617E pins that rung's stub at 20. The two
       contracts are measured incompatible on this pitch — the adjudication is in
       `tasks/620c_rxd_clearance_repair.md`, and this constant must not go back
       to 5 without it.

    620D: the 10-unit limit is kept for every conductor **except** a run that is
    the label's own part's pin lead. The proof of that exception is
    :func:`_owned_pin_sites`: a placed part with a profile, a posed pin tip, and
    a named net the circuit puts that pin on; the run must *terminate* on that
    tip (:func:`_ends_on_pin`) and carry that net. Such a lead is the part's own
    typography (a net name on a pin is the part's own text, 099b), and its
    distance is the symbol's own pitch, so the seat reads it at
    :data:`readability.FLAG_BODY_CLEARANCE` — the grazing distance — while a run
    that is foreign, cross-island, same-named-but-not-terminating, or unknown
    keeps :data:`readability.NATIVE_LABEL_CARRIER_LIMIT`. The default is the
    strict list: an old caller that passes no sites gets the 10-unit seat 053Z
    and 534z measured, and a stub still may not cross any run at either limit.

    ``None`` is the measured answer "no seat on this ladder is legal": the caller
    refuses the page (`layout-unsat`) rather than keeping the off-carrier box, so
    a name is never printed on a wire it does not name.
    """
    if not net_id:
        return None
    gap_limit = readability.NATIVE_LABEL_CARRIER_LIMIT
    sites = tuple(
        (str(net), (float(point[0]), float(point[1])))
        for net, point in owned_pin_sites
        if net
    )
    half_x = drawcompiler.text_width(net_id) / 2.0 + drawcompiler.TEXT_GAP
    half_y = drawcompiler.TEXT_SIZE / 2.0 + drawcompiler.TEXT_GAP
    foreign = [
        (
            name,
            points,
            readability.FLAG_BODY_CLEARANCE
            if sites and _ends_on_pin(points, name, sites)
            else gap_limit,
        )
        for name, points in wires if name and name != net_id
    ]
    for ring in _NATIVE_LABEL_SEATS:
        for direction in _directions(preferred):
            offset = (
                (direction[0] * half_x, 0.0) if direction[0] != 0.0
                else (0.0, direction[1] * half_y)
            )
            candidate = drawcompiler.font_text_box(
                net_id,
                x=anchor[0] + offset[0] * ring,
                y=anchor[1] + offset[1] * ring,
            )
            if any(_overlaps(candidate, box) for box in occupied):
                continue
            centre = (
                (candidate[0] + candidate[2]) / 2.0,
                (candidate[1] + candidate[3]) / 2.0,
            )
            if any(
                readability._box_run_gap(candidate, points) < limit
                or readability._run_on_polyline(anchor, centre, points)
                for _name, points, limit in foreign
            ):
                continue
            return candidate
    return None


def _directions(preferred: tuple[float, float]) -> list[tuple[float, float]]:
    """The preferred direction first, then the rest of the compass."""
    all_directions = [(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0)]
    return [preferred] + [item for item in all_directions if item != preferred]


def _lattice_residue(
    points: Sequence[tuple[float, float]], grid: float
) -> tuple[float, float] | None:
    """The lattice offset every point shares, or ``None`` when they disagree.

    The page's own copy of the module compiler's rule: two port points have to sit
    on one grid before any grid search can join them, and "they do not" is a
    measured refusal rather than a snapped wire.
    """
    residue: list[float | None] = [None, None]
    for point in points:
        for axis in (0, 1):
            value = point[axis] % grid
            if residue[axis] is None:
                residue[axis] = value
                continue
            base = residue[axis]
            assert base is not None
            if any(abs(value + shift - base) <= 1e-6 for shift in (-grid, 0.0, grid)):
                continue
            return None
    return (residue[0] or 0.0, residue[1] or 0.0)


def _snap(value: float, grid: float) -> float:
    return round(value / grid) * grid


def _round(point: tuple[float, float]) -> tuple[float, float]:
    return (round(point[0], 6), round(point[1], 6))


def _bounds(points: Sequence[tuple[float, float]]) -> Box:
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return (min(xs), min(ys), max(xs), max(ys))


def _union(boxes: Iterable[Box]) -> Box:
    items = list(boxes)
    return (
        min(box[0] for box in items), min(box[1] for box in items),
        max(box[2] for box in items), max(box[3] for box in items),
    )


def _overlaps(left: Box, right: Box) -> bool:
    """Do two boxes share area? Strict, so touching edges are not an overlap."""
    return (
        min(left[2], right[2]) - max(left[0], right[0]) > 1e-6
        and min(left[3], right[3]) - max(left[1], right[1]) > 1e-6
    )


def _point_text(point: tuple[float, float]) -> str:
    return f"({point[0]:g}, {point[1]:g})"


# ------------------------------------------- 053W: native flags off the wires

#: How far, in grid steps, a native-mode flag may be walked to find a position
#: whose glyph no conductor is drawn through. Twenty steps is one module gap: a
#: flag that cannot clear a wire within it has no *near* position, and a page
#: that moved it further would be drawing a lead the reader cannot follow. The
#: bound is a stop line, not a target — the search tries the nearest step first.
FLAG_RELOCATION_GRID_STEPS = 20

#: The directions one step is tried in, in this fixed order. Page coordinates
#: grow down and right; the first two move the flag *away from* the reader's
#: trunk in the two vertical senses, the last two sideways. Fixed so two runs of
#: one page try the same positions in the same sequence.
_FLAG_STEP_DIRECTIONS: tuple[tuple[float, float], ...] = (
    (0.0, -1.0), (0.0, 1.0), (-1.0, 0.0), (1.0, 0.0),
)


def _box_holds(box: Box, point: tuple[float, float]) -> bool:
    """Is `point` inside `box` (boundary included, `readability.TOL` slack)?"""
    return (
        box[0] - readability.TOL <= point[0] <= box[2] + readability.TOL
        and box[1] - readability.TOL <= point[1] <= box[3] + readability.TOL
    )


def _box_union(one: Box, other: Box) -> Box:
    return (
        min(one[0], other[0]), min(one[1], other[1]),
        max(one[2], other[2]), max(one[3], other[3]),
    )


def _points_box(points: Sequence[tuple[float, float]]) -> Box:
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return (min(xs), min(ys), max(xs), max(ys))


def _collinear(
    a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]
) -> bool:
    """Do `a`, `b`, `c` continue one straight line (053W's lead extension)?"""
    return (
        abs((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]))
        <= readability.TOL
        and (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) > 0
    )


def _relocate_native_flags(
    ctx: _Context,
    drawn: _Drawn,
    frames: dict[str, Box],
    by_id: Mapping[str, _Assembled],
) -> list[str] | GrammarFailure:
    """Move a native-mode flag whose glyph a conductor is drawn through (053W).

    Runs **before** the merged plan is handed to `readability.check`, on the
    whole page drawing, because that is the only place the question can be asked:
    `pagecompiler._add_flag` records a module's own glyph in that module's
    occupied set, and a page-level flag is only one of the 17 — the trunk that
    runs through it belongs to the module drawing the page placed. A module-local
    search cannot see it.

    What is preserved: the `symbolRef`, the net and the **upright posture** (the
    rotation is never turned to dodge — a flag read sideways is a different
    defect). What changes: the anchor, and therefore the lead — the old anchor is
    reached from the candidate with a straight run of the same net, by *extending*
    the lead that already ends there when the run continues it, and by adding one
    two-point segment otherwise. Nothing is left dangling and no foreign net is
    used, because every candidate is validated against the page's own geometry
    (wires, parts, texts, the other flags' glyphs, the sheet, the module frames).

    No candidate -> :class:`GrammarFailure`: the page is refused rather than
    delivered with the glyph on the wire or with the flag deleted. Non-native
    pages never call this at all, so their drawing is byte-identical.
    """
    page_box = ctx.budget.page_box
    if page_box is None:
        return []
    if ctx.presentation.text_placement != "native-attr":
        # A spec that never asked for native placement is a different drawing:
        # 053W must not move a single flag of it (the checker still reports the
        # collision — that is a fact about the drawing, not a layout option).
        return []
    grid = ctx.budget.grid if ctx.budget.grid else 5.0
    book = ctx.book
    profile_map = dict(book)
    notes: list[str] = []

    for index, symbol in enumerate(drawn.symbols):
        profile = book.get(symbol.symbol_ref)
        if profile is None or profile.body is None:
            # An unmeasurable flag is not moved: the checker will not pretend it
            # has a box either (`readability._flag_glyph_box`).
            continue
        glyph = _glyph_box(profile, symbol.rotation, (symbol.x, symbol.y))
        if glyph is None:
            continue
        crossed: list[tuple[int, float]] = []
        for wire_index, segment in enumerate(drawn.segments):
            offence = readability._flag_body_offence(
                symbol.net, (symbol.x, symbol.y), list(segment.points), glyph,
                wire_net=segment.net,
            )
            if offence is not None:
                # Moving artwork cannot decide how to split an existing short.
                if readability._flag_anchor_conflict(
                    symbol.net, (symbol.x, symbol.y), segment.points, segment.net,
                ):
                    return GrammarFailure(
                        category=FAILURE_LAYOUT_UNSAT, subject=symbol.net,
                        detail=(
                            f"segments[{wire_index}] ({segment.net or 'unnamed'}) "
                            f"occupies the anchor ({symbol.x:g}, {symbol.y:g}) of "
                            f"flag powerSymbols[{index}] ({symbol.net}, {symbol.symbol_ref}); "
                            f"the wire passes {offence[0]:g} units from the glyph"
                        ),
                        action="route the foreign conductor clear of the flag terminal",
                    )
                crossed.append((wire_index, offence[0]))
        if not crossed:
            continue
        module_id = next(
            (
                name for name, frame in frames.items()
                if _box_holds(frame, (symbol.x, symbol.y))
            ),
            "",
        )
        if not module_id:
            return GrammarFailure(
                category=FAILURE_LAYOUT_UNSAT,
                subject=symbol.net,
                detail=(
                    f"flag powerSymbols[{index}] ({symbol.net}, "
                    f"{symbol.symbol_ref}) at ({symbol.x:g}, {symbol.y:g}) has a "
                    "conductor drawn through its glyph and lies in no module "
                    "frame, so the page cannot say whose place it is to move"
                ),
                action=(
                    "place the flag inside its module's frame, or state the flag "
                    "on a module that owns that point"
                ),
            )

        static: list[tuple[str, Box]] = []
        for part in drawn.parts:
            part_profile = book.get(part.symbol_ref)
            if part_profile is None:
                continue
            static.append((f"parts[{part.part_id}]", _part_extent(part_profile, part)))
        for text in drawn.texts:
            static.append(("texts", text.bbox))
        for label in drawn.labels:
            static.append(("labels", label.bbox))

        old = (symbol.x, symbol.y)
        placed = None
        for step in range(1, FLAG_RELOCATION_GRID_STEPS + 1):
            for dx, dy in _FLAG_STEP_DIRECTIONS:
                candidate = (old[0] + dx * grid * step, old[1] + dy * grid * step)
                got = _flag_candidate(
                    ctx, drawn, frames, static, index, symbol, profile,
                    module_id, candidate, page_box,
                )
                if got is not None:
                    placed = got
                    break
            if placed is not None:
                break
        if placed is None:
            return GrammarFailure(
                category=FAILURE_LAYOUT_UNSAT,
                subject=symbol.net,
                detail=(
                    f"flag powerSymbols[{index}] ({symbol.net}, "
                    f"{symbol.symbol_ref}) at ({symbol.x:g}, {symbol.y:g}) has "
                    f"segments {[wire_index for wire_index, _gap in crossed]} "
                    f"inside the {readability.FLAG_BODY_CLEARANCE:g}-unit clearance "
                    f"of its glyph {_box_text(glyph)}, and no position within "
                    f"{FLAG_RELOCATION_GRID_STEPS} grid steps of "
                    f"{grid:g} units clears every wire, part, text, flag and the "
                    "sheet — the page is refused rather than delivered with the "
                    "glyph on the conductor"
                ),
                action=(
                    "give the flag room (a wider module gap or a shorter lead), "
                    "or route the flag's own lead clear of every foreign net — "
                    "the one thing this compiler will not do is delete the "
                    "flag, clear its net, or leave it printed on the wire"
                ),
            )

        candidate, lead_index, lead_points, new_frame = placed
        distance = math.hypot(candidate[0] - old[0], candidate[1] - old[1])
        symbol.x, symbol.y = candidate
        if lead_index is None:
            drawn.segments.append(LayoutSegment(net=symbol.net, points=[old, candidate]))
            lead_note = (
                f"added a {math.hypot(candidate[0] - old[0], candidate[1] - old[1]):g}"
                "-unit straight lead from the old anchor"
            )
        else:
            before = list(drawn.segments[lead_index].points)
            drawn.segments[lead_index].points = lead_points
            lead_note = (
                f"extended the existing lead {before} to {lead_points}"
            )
        frames[module_id] = new_frame
        for port in drawn.ports.get(module_id, ()):  # type: ignore[union-attr]
            if (
                port.net == symbol.net
                and port.kind == PAGE_PORT_FLAG
                and abs(port.x - old[0]) <= readability.TOL
                and abs(port.y - old[1]) <= readability.TOL
            ):
                port.x, port.y = candidate
        notes.append(
            f"053W: flag powerSymbols[{index}] ({symbol.net}, "
            f"{symbol.symbol_ref}) was {min(gap for _index, gap in crossed):g} "
            f"units from segments "
            f"{[wire_index for wire_index, _gap in crossed]}; moved from "
            f"({old[0]:g}, {old[1]:g}) to ({candidate[0]:g}, {candidate[1]:g}) "
            f"({distance:g} units, {distance / grid:g} grid steps), rotation "
            f"{symbol.rotation:g} kept upright; {lead_note}; module "
            f"{module_id} frame -> {_box_text(new_frame)}"
        )
    return notes


def _flag_candidate(
    ctx: _Context,
    drawn: _Drawn,
    frames: Mapping[str, Box],
    static: Sequence[tuple[str, Box]],
    index: int,
    symbol: LayoutPowerSymbol,
    profile: Any,
    module_id: str,
    candidate: tuple[float, float],
    page_box: Box,
) -> tuple[tuple[float, float], int | None, list[tuple[float, float]], Box] | None:
    """The lead (and the frame) a move to `candidate` would produce, or ``None``.

    A position is legal only when **everything** the page draws is clear of the
    glyph and the run to it: the glyph inside the sheet, no part, no text, no
    other flag's glyph and no conductor through it; the new anchor on no foreign
    net's wire and on no ink; and the extended/added lead crossing neither. The
    frame check is the module's own: the frame is expanded to hold the new glyph
    and the moving lead, and that expansion may not reach into another module.
    """
    old = (symbol.x, symbol.y)
    glyph = _glyph_box(profile, symbol.rotation, candidate)
    if glyph is None:
        return None
    if not (
        page_box[0] <= glyph[0] and page_box[1] <= glyph[1]
        and glyph[2] <= page_box[2] and glyph[3] <= page_box[3]
    ):
        return None
    for _name, box in static:
        if readability._overlap(glyph, box):
            return None
    for other_index, other in enumerate(drawn.symbols):
        if other_index == index:
            continue
        other_profile = ctx.book.get(other.symbol_ref)
        if other_profile is None:
            continue
        other_glyph = _glyph_box(
            other_profile, other.rotation, (other.x, other.y)
        )
        if other_glyph is not None and readability._overlap(glyph, other_glyph):
            return None
        if _box_holds(other_glyph or glyph, candidate):
            return None
    # The lead: extend the one that already ends at the old anchor, else add one.
    leads = [
        wire_index for wire_index, segment in enumerate(drawn.segments)
        if segment.net == symbol.net
        and len(segment.points) <= 3
        and (
            readability._same_point(segment.points[-1], old)
            or readability._same_point(segment.points[0], old)
        )
    ]
    lead_index = leads[0] if len(leads) == 1 else None

    # The anchor may not land on a foreign net's conductor (that is a short, not
    # a placement), and no run may come inside a flag's clearance of the new
    # glyph — the **same** ruler `readability._check_flag_body_on_wire` applies to
    # the finished page, so a candidate this search accepts cannot be a collision
    # the gate then reports. The flag's own lead is validated as the run that will
    # replace it (`lead_points` below), not as the one still pointing at the old
    # anchor.
    for wire_index, segment in enumerate(drawn.segments):
        if lead_index is not None and wire_index == lead_index:
            continue
        if readability._flag_body_offence(
            symbol.net, candidate, list(segment.points), glyph,
            wire_net=segment.net,
        ) is not None:
            return None

    if len(leads) == 1:
        points = list(drawn.segments[lead_index].points)
        if readability._same_point(points[-1], old):
            if _collinear(points[-2], old, candidate):
                lead_points = points[:-1] + [candidate]
            else:
                lead_points = points + [candidate]
        else:
            if _collinear(points[1], old, candidate):
                lead_points = [candidate] + points[1:]
            else:
                lead_points = [candidate] + points
    else:
        lead_index = None
        lead_points = [old, candidate]
    added = lead_points
    # The run this move adds or replaces is the moving flag's own lead.  A
    # vertex touch with any foreign or unnamed conductor in either direction
    # would land the short on the moved lead instead of clearing it; use the
    # editor's own connection rule so a vertex-free orthogonal crossing stays
    # legal, as it did before.
    for wire_index, segment in enumerate(drawn.segments):
        if wire_index == lead_index:
            continue
        if symbol.net and segment.net == symbol.net:
            continue
        if readability._segment_links([lead_points, list(segment.points)]):
            return None
    if readability._flag_body_offence(
        symbol.net, candidate, lead_points, glyph, wire_net=symbol.net,
    ) is not None:
        return None
    for _name, box in static:
        if readability._first_box_crossing(added, box) is not None:
            return None
    for other_index, other in enumerate(drawn.symbols):
        if other_index == index:
            continue
        other_profile = ctx.book.get(other.symbol_ref)
        if other_profile is None:
            continue
        other_glyph = _glyph_box(
            other_profile, other.rotation, (other.x, other.y)
        )
        if other_glyph is None:
            continue
        if readability._first_box_crossing(added, other_glyph) is not None:
            return None
        # The lead this move adds/replaces belongs to the moving flag.  Every
        # other glyph measures it with the same clearance and ownership ruler
        # the finished-page gate will apply to that same added run.
        if readability._flag_body_offence(
            other.net, (other.x, other.y), added, other_glyph,
            wire_net=symbol.net,
        ) is not None:
            return None

    frame = frames[module_id]
    new_frame = _box_union(_box_union(frame, glyph), _points_box(lead_points))
    for name, other_frame in frames.items():
        if name == module_id:
            continue
        if readability._overlap(new_frame, other_frame):
            return None
    if not (
        page_box[0] <= new_frame[0] and page_box[1] <= new_frame[1]
        and new_frame[2] <= page_box[2] and new_frame[3] <= page_box[3]
    ):
        return None
    return candidate, lead_index, lead_points, new_frame
