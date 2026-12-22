"""ic-periphery: 098's fifth grammar — an IC and what hangs off its own pins.

The drawing it promises, from 岳's CH340 module (098 sec.1):

    | ic-periphery | core / bridge / shunt / rail / gnd |
    核心 IC 居中，挂脚件各贴自己那一脚：晶振（bridge）跨核心两脚、负载电容
    与去耦/V3 电容（shunt）从核心一脚网回到 rail/gnd；跨模块信号在核心自己的
    脚上出网络标签，朝声明的那一侧 |

**The one fact this grammar cannot derive is which part is the core.** It is the
088 `entry` lesson in a new shape: every part of a module is "a part with pins",
and nothing about the partition says which of them the periphery is *around*. So
the fact is stated, and saying where it has to be stated is half the grammar.
Three sources, read in this order (098 sec.1, A4's three-source discipline):

1. ``PresentationSpec.modules[].core`` — the sheet's own declaration (new
   optional key, 098 sec.5): "this group is drawn around this part".
2. the **intent** — the contract's ``blocks[].parts``: a block that names
   exactly one part of this drawing carrying more than two pins says "this is
   the block's own IC". The evidence names the block, the contract's path and
   the entry's own ``provenance``; an `ai_asserted` claim is carried out and
   **marked a draft** (052 sec.4: a guess may be drawn, never silently read as a
   requirement).
3. the **partition** — a *unique strict maximum* of stated pin counts, and that
   maximum above two pins: exactly one part here has more pins than every other.
   Two parts tied at the top, or no part above two pins, is **not** a core: the
   answer is `facts-missing`, naming the two places the fact may be written.

**Sources that speak and disagree are refused, not ranked.** The three are three
statements of one fact, so a declaration saying one part and a partition saying
another is a contradiction the grammar does not grade: both originals are quoted
in a `circuit-invalid` refusal and a person says which is wrong (the discipline
088 §一.3 / 095 §一.3 applied to the same kind of disagreement). A source that
says nothing is not a conflicting source — an undeclared core whose partition is
ambiguous is `facts-missing`, and a declared core whose partition is ambiguous
binds, with the evidence saying that the declaration is what bound it.

**rail and gnd are read from the core's own pins**; the two classes are worded as
`rc-lowpass` and `power-entry` word them (053 sec.3: a net that states nothing is
class `signal`, which is neither):

* the rail is the `power` net the core's own pins sit on — 岳's sample has the
  module's supply on VCC, and this grammar draws the supply as a *reference*
  (a flag or a label, 069's own rule), never as the trunk of the drawing, which
  is why it states no `direct-wire` promise here (the difference from
  `power-entry`, whose rails **are** the drawing);
* the ground is the `gnd` net the core's pins sit on;
* neither found is `facts-missing`, naming the class to write, and a class that
  exists but which the core does not touch is `facts-missing` too, naming the
  core's own pin — "the supply is on this page, but not on this part".

**The periphery is two shapes, both read from the partition (052 sec.5: no
designator, value or package is ever read).** Where the presentation declares
modules, the collection is scoped to the core's own module, as `rc-lowpass` and
`power-entry` scope theirs: a part belonging to the next module is that module's
business.

* ``bridge`` — a two-terminal part whose **both** nets are the core's own pin
  nets and neither is the rail or the ground: 岳's crystal across XI/XO. It is
  the shape that ties two of the core's pins together, and it is what makes a
  cluster (below).
* ``shunt`` — a two-terminal part with one pin on a core pin net and the other
  on the rail or the ground: the two load capacitors, the decoupling capacitor
  and the V3 capacitor are one shape here, and the grammar says so by binding
  them one way rather than by guessing which is which from a value.
* a two-terminal part of this module that touches **no** core pin net is
  `circuit-invalid`, naming what it is actually connected to (098 sec.三): it is
  not this IC's periphery, and a module that collects other modules' parts
  produces a drawing whose branches hang off nothing.

**One compiler table had to learn the word `bridge`.** It is named in
`drawcompiler.BRANCH_ROLES` (the same kind of addition 088 made to `CHAIN_ROLES`
for `entry`): a part across two of its core's own pins still *hangs off* the pin
the drawing reads it from — 岳's crystal hangs off XI and reaches XO from there —
and a role named in neither of the compiler's role tuples is laid out on the free
shelf instead of at its pin. Nothing else in the compiler is special-cased: the
side statements above act as filters over the poses the compiler already tries.

**A cluster is structural, not named.** Two periphery parts belong to one cluster
when they share a core pin net that is neither the rail nor the ground — the
crystal and its load capacitors share XI/XO, and a decoupling capacitor on VCC
shares nothing with them, so it is a cluster of its own. The signal nets are what
the grouping reads; the ground is explicitly not, because a shared return is a
statement about the whole module, not about belonging (the rule
`drawcompiler._shared_nets` already applies to a branch's own owner).

**The constraints.** Four statements, all from the vocabulary 053 sec.3 fixed:

* ``near`` (periphery, core): the part hangs off its own core pin and reads as
  this IC's local topology, not as a wire crossing into another module. Measured,
  and stated rather than papered over: this kind is measured between the two
  parts' **pins on the shared net that sorts first** (`_points_for_relation`), and
  for a shunt that net is the ground — so what it actually measures is that the
  whole group is compact (the sample's furthest load capacitor sits 231 units from
  the core's own ground pin, inside the 300-unit local limit). A drawing that
  fans its branches out past that limit is refused, which is the promise working,
  not a false alarm.
* ``adjacent`` (bridge, shunt) for the pair that shares the bridge's **anchor
  pin** — the net `drawcompiler._shared_nets` gives the bridge, which is the net
  its branch is hung on. Measured: the crystal's *second* load capacitor hangs off
  the bridge's other pin, one pin-pitch lower, and `adjacent`'s own definition
  ("nothing between them") is measured on the two origins — a pair one pin-pitch
  apart laterally is not adjacent, so that pair is stated in the binding's
  `cluster:` evidence instead of being asserted as something the gate would
  refuse. Which of the two it is comes from the partition, never from a
  designator, a value or a package.
* ``left-of`` / ``right-of`` (signal, core) for a **cross-module signal**: a net
  whose only member in this module is a pin of the core, and which the
  presentation declares a direction for (``portRoles[net]``). The side is the
  declared one — `sidePreferences` for that direction. A signal with no declared
  direction gets no orientation constraint: absence is not a statement (052
  sec.4), and the evidence says so in the same breath.
* ``left-of`` / ``right-of`` (periphery, core) for **the drawing's orientation**,
  and this is the statement the declaration actually travels on. Measured: the
  label of a one-pin net is put at its pin with the pin's own escape direction,
  and the compiler's ranking hands back either mirror of the symbol (the sample's
  two mirror variants differ only in the compactness layer, 185554 vs 188081
  units², and the mirrored one wins there). `_points_for_relation` resolves part
  origins and shared pins and **never a net**, so the signal's own kind cannot
  move anything: it is read for the drawing's axis and for the order it states.
  The parts can move something — so each hanging part states the side it reads on
  **in the orientation the declared signals pick** (`_orientation_reading`: for
  each declared signal, whether its own pin already leaves on the declared side),
  and the pose that puts them there is the only one the gate keeps. The two
  mirror poses of the sample's own symbol are the two sides the declaration can
  choose, and swapping the declared sides leaves only the mirrored pose.

What the orientation reading does **not** do is decide between two declarations
that cannot both hold (one signal's pin says left and its declaration says right,
while another says the opposite): that is said in the evidence, not refused — a
declared side is a statement about the *page*, and a module compiled on its own
has no page to check it against.

**The obligations** are two, and neither is a conductor: `owned-branch` (every
hanging part reads as owned by this core, not as a branch of somebody else's
node) and `uniform-gnd` (this module's ground is expressed one way throughout).
`direct-wire` is deliberately **not** stated: the rail here is a supply
*reference* — a flag or a label, 069's own rule — and promising it as a wire
would be promising a trunk this drawing does not have (098 sec.2). `gnd-outlet`
is `power-entry`'s promise about the far end of a rail that is a conductor, and
this drawing has no such rail.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from ...core.circuitspec import CircuitSpec, SpecPart
from ...core.designintent import DesignIntent, IntentSource
from ...core.presentationspec import PresentationSpec
from ...core.symbolprofile import SymbolProfile
from .base import (
    ADJACENT,
    FAILURE_CIRCUIT_INVALID,
    FAILURE_FACTS_MISSING,
    LEFT_OF,
    NEAR,
    OWNED_BRANCH,
    RIGHT_OF,
    UNIFORM_GND,
    GrammarError,
    GrammarFailure,
    GrammarObligation,
    GrammarResult,
    RelativeConstraint,
    RoleBinding,
    arm_note,
    bound_result,
    evidence,
    net_clause,
    net_provenance,
    nets_of_class,
    part_clause,
    part_provenance,
    pins_of_part,
    refused_result,
    two_terminal_parts,
    weakest_provenance,
)

__all__ = [
    "GRAMMAR",
    "NAME",
    "ROLES",
    "IcPeripheryGrammar",
    "grammar",
]

NAME = "ic-periphery"

#: The role table, verbatim from 098 §一: the core, the part that ties two of its
#: pins together, the part that hangs one of its pins on a supply, and the two
#: nets that give the hanging parts a place to return to.  ``out`` is the one role
#: this grammar binds and the table did not list: a group's signal net is the node
#: the block leaves by, and both the coreless bank (`_coreless_bank`'s docstring
#: states that vocabulary) and the branch pass have bound it since `a8613c5` /
#: `ba3fd2d`.  Since 628B `grammar.check_result_roles` reads this table as the
#: promise the module makes, so a role the module binds and the table omits is a
#: promise nobody keeps: it took `tests/test_054_drawapply.py`'s CH343 page to say
#: so, one batch later (629B).
ROLES: tuple[str, ...] = ("core", "bridge", "shunt", "rail", "gnd", "out")

#: How many pins a part must carry to be a candidate core at all (098 §一:
#: "脚数 > 2"). Two pins is the branch/bridge shape; the core is what they hang
#: off, so a circuit of two-terminal parts has no core in it.
MIN_CORE_PINS = 2

#: The two sides a single ``left-of``/``right-of`` can state. A declared side of
#: `top`/`bottom` says the signal leaves vertically, and neither kind carries it —
#: the evidence says so instead of inventing a horizontal statement.
_HORIZONTAL_SIDES: tuple[str, ...] = ("left", "right")

#: Where each fact came from, as the refusal and the evidence spell it.
_DECLARED_SOURCE = "modules[].core"
_INTENT_SOURCE = "intent blocks[]"
_PARTITION_SOURCE = "the partition"


class IcPeripheryGrammar:
    """098's ic-periphery grammar. Structural; the core comes from a stated fact."""

    name = NAME

    #: Whether the core must sit on both a stated power and a stated ground net.
    #: This is 098's reading and the default: a core with no supply has no rail
    #: to reference and no return to read, so the drawing is refused rather than
    #: drawn as if the fact were absent. `mixed-island` turns it off.
    require_core_supply: bool = True

    #: Whether a two-terminal part that touches no core pin net is refused.
    #: This is 098 sec.三 and the default: such a part is not this core's
    #: periphery. `mixed-island` turns it off and leaves the branch unbound —
    #: the compiler's free shelf is the honest place for a branch this grammar
    #: has no role for; it is never given an invented role.
    allow_unowned_branches: bool = False

    def __init__(self, profiles: Mapping[str, SymbolProfile] | None = None) -> None:
        # The profiles are read for one thing: the **drawing's orientation** — the
        # side a hanging part reads on is the side its core's own pin leaves in
        # (`_part_orientation`), and the symbol is where that direction is
        # written. Nothing else here reads the book: roles, clusters and the core
        # come from the partition and the documents. Taken as a construction input
        # for the same reason every grammar takes it (053 sec.3).
        self.profiles: dict[str, SymbolProfile] = dict(profiles or {})

    def free_parts(
        self, presentation: PresentationSpec, scope_id: str
    ) -> tuple[str, ...]:
        """Parts the scope module declares free (``modules[].freeParts``).

        The default is **none**: `ic-periphery` has no free branches, and a
        document that declares the key is read exactly as it was before the key
        existed. `mixed-island` overrides this to read the current scope
        module's declaration — the parts themselves are still in `parts`, still
        in the circuit and still drawn; they simply earn no role here.
        """
        return ()

    def accept_small_declared_core(
        self,
        circuit: CircuitSpec,
        presentation: PresentationSpec,
        core: str,
        scope_id: str,
        scope_parts: tuple[str, ...],
    ) -> bool:
        """Whether an explicitly declared small core has a positive proof.

        ``ic-periphery`` never takes this path: a stated core of two pins or
        fewer is the branch shape this grammar refuses. ``mixed-island``
        overrides it with the stricter evidence its own island shape needs.
        """
        return False

    # -------------------------------------------------------------- binding

    def bind(
        self,
        circuit: CircuitSpec,
        presentation: PresentationSpec,
        *,
        intent: IntentSource | DesignIntent | None = None,
    ) -> GrammarResult:
        """Bind the core, its periphery and its supply references.

        ``intent`` is **optional and absent by default** (095 A4's seam): a bind
        handed no contract reads the same two documents it read before, and the
        core then comes from the declaration or from the partition.
        """
        scope_id, scope_parts = _scope(presentation)
        free_parts = self.free_parts(presentation, scope_id)
        if free_parts:
            # 548L: a declared free part is *this module's own two-terminal
            # branch*, excused from a core role. A declaration naming a part of
            # another module, or a part that is not a two-terminal branch, is a
            # statement the grammar cannot honour — refused, never ignored.
            problems = _free_parts_problem(
                circuit, free_parts, scope_id, scope_parts
            )
            if problems:
                return refused_result(list(problems))
        claims, conflict = _core_claims(
            circuit, presentation, intent, scope_id, scope_parts
        )
        if not claims:
            # 534: a group of two-terminal parts that all hang between one node
            # and one ground is a **parallel-branch bank**, not a peripheral with
            # a missing core: nothing here is the part the others hang off, and
            # asking for a core would be asking the document to state a fact that
            # does not exist. The reading is taken only when the partition says
            # every part of the group is a two-terminal part and every one of
            # them reaches the same ground from a node of its own; anything else
            # falls through to the refusal this grammar has always given, or —
            # when the shape is close but wrong (a short, two grounds, no ground
            # end) — to the one that names what is wrong with it.
            coreless, problem = _coreless_bank(
                circuit, scope_id,
                # 548L: the bank reading is "the group's parts are all the
                # drawing's parts, every one a branch". A declared free part is
                # deliberately not a branch of that bank, so the filtered tuple
                # fails the completeness check and the honest no-core refusal
                # stands — a free part is never re-bound as a shunt here.
                tuple(part for part in scope_parts if part not in free_parts),
            )
            if coreless is not None:
                return coreless
            if problem is not None:
                return refused_result([problem])
            return refused_result([
                _no_core_failure(circuit, scope_id, scope_parts)
            ])
        # 098 §三: a source that names a part which cannot be a core is answered
        # *before* the sources are compared. "this name is not a part of this
        # circuit" and "the drawing and the partition name different parts" have
        # the same repair — fix the declaration — and the first one is the one a
        # reader can act on without weighing two statements.
        for part_id in sorted(claims):
            problem = _core_problem(circuit, part_id, scope_id, scope_parts)
            if problem is not None:
                if (
                    conflict is not None
                    or claims[part_id].source != _DECLARED_SOURCE
                    or not self.accept_small_declared_core(
                        circuit, presentation, part_id, scope_id, scope_parts
                    )
                ):
                    return refused_result([problem])
        if conflict is not None:
            return refused_result([conflict])
        core = sorted(claims)[0] if len(claims) == 1 else ""

        # 624B-03 / 624B-04 / 625B-06: the core is a claim about a **device**, and
        # until 676-5 this grammar read the claim and never the row. A row that
        # states an id and its pins and nothing else — every field that would name
        # the device empty — was accepted exactly like a part whose device is
        # written, so the island could be arranged around an empty shell. Refusing
        # is the honest reading: nothing in the spec says there is a device there,
        # and guessing one is what this grammar never does.
        shell = _shell_core_failure(circuit, core, scope_id)
        if shell is not None:
            return refused_result([shell])

        core_nets = {net for net in pins_of_part(circuit, core).values()}
        power = nets_of_class(circuit, "power")
        ground = nets_of_class(circuit, "gnd")
        if self.require_core_supply:
            rail, gnd, supply_failures = _supply(
                circuit, core, core_nets, power, ground
            )
            if supply_failures:
                return refused_result(supply_failures)
        else:
            # Mixed island: each reference is read on its own and a class this
            # core is not on is simply not bound. The classes are still the
            # stated ones (`_net_on_core`); nothing is invented to fill a gap.
            rail = _net_on_core(circuit, core, core_nets, power, "power") or ""
            gnd = _net_on_core(circuit, core, core_nets, ground, "gnd") or ""

        bridges, shunts, strays, unplaced = _periphery(
            circuit, core, core_nets, rail, gnd, scope_parts, free_parts
        )
        if strays and not self.allow_unowned_branches:
            return refused_result([
                _stray_failure(circuit, core, part_id) for part_id in strays[:1]
            ])
        return self._result(
            circuit, presentation, claims[core], core, core_nets, rail, gnd,
            bridges, shunts, strays, unplaced, scope_id, scope_parts,
        )

    # ------------------------------------------------------------- internals

    def _result(
        self,
        circuit: CircuitSpec,
        presentation: PresentationSpec,
        claim: "_Claim",
        core: str,
        core_nets: set[str],
        rail: str,
        gnd: str,
        bridges: tuple[str, ...],
        shunts: tuple[str, ...],
        strays: tuple[str, ...],
        unplaced: tuple[str, ...],
        scope_id: str,
        scope_parts: tuple[str, ...],
    ) -> GrammarResult:
        """Everything bound, in the order the drawing reads it."""
        periphery = tuple(sorted(bridges + shunts))
        signals = _signals(circuit, core, core_nets, rail, gnd)
        pin_signals = core_nets - {rail, gnd}
        cluster_pairs = _cluster_pairs(circuit, pin_signals, bridges, shunts)
        orientation = _orientation_reading(
            self.profiles, circuit, core, presentation, signals
        )
        supplied = [part_provenance(circuit.part(core))]
        if rail:
            supplied.append(net_provenance(circuit, rail))
        if gnd:
            supplied.append(net_provenance(circuit, gnd))
        supplied.extend(
            part_provenance(circuit.part(part_id)) for part_id in periphery
        )
        prov = weakest_provenance(*supplied)
        shape = _describe(rail, core, gnd, bridges, shunts)

        bindings: list[RoleBinding] = [
            RoleBinding(
                role="core",
                part_id=core,
                evidence=evidence(
                    "role=core: the part this drawing is arranged around — the "
                    "one fact this grammar cannot derive, because every part of a "
                    "module is a shape with pins and nothing about the partition "
                    "says which of them the others hang off",
                    claim.clause(),
                    part_clause(circuit, core),
                    _supply_note(circuit, core, rail, gnd),
                    _core_identity_note(circuit, core),
                    f"the group this bind read: {shape}",
                    _scope_note(scope_id, scope_parts),
                    _partition_note(circuit, core),
                    _signal_note(circuit, signals, presentation),
                    _extra_supply_note(circuit, core_nets, rail, gnd),
                    _unplaced_note(circuit, core_nets, unplaced),
                    _unbound_core_parts_note(circuit, core, core_nets, scope_parts),
                    _stray_note(circuit, core, strays),
                    arm_note(circuit, self.profiles, core_nets),
                    orientation.note,
                    f"provenance={_core_provenance(prov, claim)}",
                ),
            ),
        ]
        # A reference this core does not sit on is not bound: a net role names a
        # net, and there is no net here to name. `mixed-island` therefore states
        # no rail/gnd role instead of inventing one (the same absence the two
        # obligations below follow).
        if rail:
            bindings.append(
                RoleBinding(
                    role="rail",
                    part_id=rail,
                    evidence=evidence(
                        "role=rail: the net of class 'power' this core's own pins "
                        "sit on — the supply this drawing references, drawn as a "
                        "flag or a label (069's rule) and not as a conductor here",
                        _spec_net_clause(circuit, rail),
                        f"members: {', '.join(_members(circuit, rail))}",
                        f"provenance={net_provenance(circuit, rail)}",
                    ),
                )
            )
        if gnd:
            bindings.append(
                RoleBinding(
                    role="gnd",
                    part_id=gnd,
                    evidence=evidence(
                        "role=gnd: the net of class 'gnd' this core's own pins sit "
                        "on — every hanging part of this module returns to it",
                        _spec_net_clause(circuit, gnd),
                        f"members: {', '.join(_members(circuit, gnd))}",
                        f"provenance={net_provenance(circuit, gnd)}",
                    ),
                )
            )
        for part_id in periphery:
            role = "bridge" if part_id in bridges else "shunt"
            bindings.append(
                RoleBinding(
                    role=role,
                    part_id=part_id,
                    evidence=evidence(
                        _role_sentence(
                            circuit, role, part_id, core, pin_signals, rail, gnd
                        ),
                        part_clause(circuit, part_id),
                        f"core pins this part reads off: "
                        + (", ".join(sorted(
                            set(_part_nets(circuit, part_id).values()) & core_nets
                        )) or "none"),
                        "cluster: " + _cluster_note(
                            circuit, pin_signals, periphery, part_id
                        ),
                        f"provenance={_binding_provenance(circuit, part_id, prov, claim)}",
                    ),
                )
            )

        constraints: list[RelativeConstraint] = []
        for part_id in periphery:
            constraints.append(
                RelativeConstraint(
                    kind=NEAR,
                    subject=part_id,
                    object=core,
                    reason=(
                        f"098 sec.2: {part_id} hangs off its own pin of {core} and "
                        "reads as this IC's local topology — beside the part it "
                        "belongs to, not across a module boundary (052 sec.5)"
                    ),
                )
            )
            part_side = _part_orientation(
                self.profiles, circuit, core, part_id, pin_signals,
                orientation.flip,
            )
            if part_side is not None:
                kind, side, why = part_side
                constraints.append(
                    RelativeConstraint(
                        kind=kind,
                        subject=part_id,
                        object=core,
                        reason=(
                            f"098 sec.2: {part_id} hangs off its own pin of "
                            f"{core}, and the symbol draws that pin {side}-ward "
                            f"({why}) — the part reads on the side its pin leaves "
                            "by, which is also the drawing's orientation: the "
                            "cross-module signals of this group leave on their "
                            "declared sides, and a core turned round would carry "
                            "them to the other side. Measured: without this "
                            "statement the compiler's own two mirror variants both "
                            "survive (the label of a one-pin net is put at its pin, "
                            "and that side follows the pose)"
                        ),
                    )
                )
        for bridge_id in bridges:
            for shunt_id in cluster_pairs.get(bridge_id, ()):
                if _anchor(circuit, bridge_id, pin_signals) != _anchor(
                    circuit, shunt_id, pin_signals
                ):
                    # 098 §二, measured: the kind says "nothing stands between
                    # them on one line", and a pair that hangs off two different
                    # core pins is one pin-pitch apart laterally — which the
                    # check reads as *not* adjacent. The cluster's second load
                    # capacitor hangs off the bridge's other pin, and the
                    # evidence's `cluster:` clause is where that membership is
                    # stated (the compiler's `_points_for_relation` measures
                    # origins here, and the two origins are a pin pitch apart).
                    continue
                constraints.append(
                    RelativeConstraint(
                        kind=ADJACENT,
                        subject=bridge_id,
                        object=shunt_id,
                        reason=(
                            f"098 sec.2: {bridge_id} and {shunt_id} are one cluster "
                            "— they hang off one pin net of "
                            f"{core} (the net the partition gives the bridge as its "
                            "anchor), so they stand next to each other on that line "
                            f"and {bridge_id} is the one nearer the pin (a load "
                            "capacitor belongs on the pins its crystal reads, and "
                            "which part is which is read from the partition, never "
                            "from a designator or a value)"
                        ),
                    )
                )
        for net_id in signals:
            orientation = _orientation(presentation, net_id)
            if orientation is not None:
                kind, side, why = orientation
                constraints.append(
                    RelativeConstraint(
                        kind=kind,
                        subject=net_id,
                        object=core,
                        reason=(
                            f"098 sec.2: {net_id} is a cross-module signal of this "
                            f"drawing — the core {core} states it on its own pin and "
                            f"the presentation declares it leaves on the {side} side "
                            f"({why}), so the signal stands on the {side} of the "
                            "core. The side is the declared one: this grammar "
                            "invents no direction"
                        ),
                    )
                )

        obligations: list[GrammarObligation] = []
        # An obligation is about a named net; a reference this core does not sit
        # on has no net to name, so the obligation is not stated rather than
        # stated over an empty name (GrammarObligation refuses an empty net, and
        # `mixed-island` must not invent a rail or a return for the island).
        if rail:
            obligations.append(
                GrammarObligation(
                    kind=OWNED_BRANCH,
                    nets=(rail,),
                    reason=(
                        "098 sec.2: "
                        + (", ".join(periphery) if periphery else "no hanging part")
                        + f" read as parts owned by the core {core} — each attached "
                        "to the pin it belongs to, not crossing into another module"
                    ),
                )
            )
        if gnd:
            obligations.append(
                GrammarObligation(
                    kind=UNIFORM_GND,
                    nets=(gnd,),
                    reason=(
                        "098 sec.2: this module's ground is expressed one way "
                        "throughout — one symbol style or one label, never mixed"
                    ),
                )
            )
        return bound_result(bindings, constraints, obligations)


GRAMMAR = IcPeripheryGrammar


def grammar(
    profiles: Mapping[str, SymbolProfile] | None = None,
) -> IcPeripheryGrammar:
    """An ic-periphery grammar, optionally holding the library profiles."""
    return IcPeripheryGrammar(profiles)


# ------------------------------------------------------------- the core fact


@dataclass(frozen=True)
class _Claim:
    """One source saying which part is the core (098 sec.1).

    ``clause()`` is what the evidence prints and what a refusal quotes: the
    source, the place it was written, the statement **as written**, and who said
    it — the four things a reader needs to check the binding without opening the
    file (052 sec.4's discipline, and 095 §一.2's for a contract entry).
    """

    part_id: str
    source: str
    where: str
    text: str
    provenance: str
    path: str = ""

    def clause(self) -> str:
        """The original, quoted: 出处 + 原文 + 来源."""
        tail = f" (provenance={self.provenance})" if self.provenance else ""
        here = f", read from the contract {self.path}" if self.path else ""
        return f"{self.source} says the core is {self.part_id!r}: {self.text!r}{here}{tail}"


def _scope(
    presentation: PresentationSpec,
) -> tuple[str, tuple[str, ...]]:
    """``(module id, its parts)`` — the group this bind draws, or ``("", ())``.

    A drawing is one group (053 stage C compiles each module on its own), and the
    declaration that names the core is the strongest statement about which group
    it is: a presentation whose module states a core is drawing *that* module.
    With no such statement and exactly one declared module, the group is that
    module; otherwise the bind draws the whole circuit, which is what an
    undeclared presentation has always meant.
    """
    modules = [module for module in presentation.modules if module.parts]
    if not modules:
        return "", ()
    claimants = [module for module in modules if module.core]
    if len(claimants) == 1:
        return claimants[0].id, tuple(claimants[0].parts)
    if len(modules) == 1:
        return modules[0].id, tuple(modules[0].parts)
    return "", ()


def _core_claims(
    circuit: CircuitSpec,
    presentation: PresentationSpec,
    intent: IntentSource | DesignIntent | None,
    scope_id: str,
    scope_parts: tuple[str, ...],
) -> tuple[dict[str, _Claim], GrammarFailure | None]:
    """Every source that says which part is the core (098 sec.1).

    Returns the claims keyed by part id, and — when the sources disagree — the
    refusal that quotes all of them. A source that says nothing contributes
    nothing; two sources that say the same thing are one claim with two
    originals, and both are printed.
    """
    claims: dict[str, _Claim] = {}
    for module in presentation.modules:
        if not module.core:
            continue
        claims.setdefault(module.core, _Claim(
            part_id=module.core,
            source=_DECLARED_SOURCE,
            where=f"modules[{module.id}].core",
            text=f"modules[{module.id}].core = {module.core!r}",
            provenance="",
        ))
    document, path = _intent_document(intent)
    if document is not None:
        for block in document.blocks:
            multi = [
                part_id
                for part_id in sorted(set(block.parts))
                if _in_scope(part_id, scope_parts)
                and _pin_count(circuit, part_id) > MIN_CORE_PINS
            ]
            if len(multi) != 1:
                # A block that names two multi-pin parts names a group, not a
                # core: "which of these is the one the others hang off" is
                # exactly what it did not say.
                continue
            claims.setdefault(multi[0], _Claim(
                part_id=multi[0],
                source=_INTENT_SOURCE,
                where=f"blocks[id={block.id!r}].parts",
                text=(
                    f"blocks[id={block.id!r}].parts = {list(block.parts)!r}"
                    + (f", kind={block.kind!r}" if block.kind else "")
                ),
                provenance=block.provenance,
                path=path,
            ))
    structural, note = _structural_core(circuit, scope_parts)
    if structural:
        claims.setdefault(structural, _Claim(
            part_id=structural,
            source=_PARTITION_SOURCE,
            where="the partition (CircuitSpec.nets[].members)",
            text=note,
            provenance="",
        ))
    if len({claim.part_id for claim in claims.values()}) > 1:
        return claims, _conflict_failure(circuit, scope_id, claims)
    return claims, None


def _structural_core(
    circuit: CircuitSpec, scope_parts: tuple[str, ...]
) -> tuple[str, str]:
    """``(part id, its original)`` for a unique strict pin-count maximum.

    The reading is the stated pins of each part — what the `CircuitSpec` says
    about the part, never what a library symbol or a package name suggests — and
    the answer is a part that carries more pins than *every* other part here,
    with that maximum above :data:`MIN_CORE_PINS`. A tie, or a maximum of two
    pins, is not a core: it is the case the declaration channel exists for.
    """
    counts = {
        part_id: _pin_count(circuit, part_id)
        for part_id in _candidates(circuit, scope_parts)
    }
    if not counts:
        return "", ""
    best = max(counts.values())
    if best <= MIN_CORE_PINS:
        return "", ""
    top = sorted(part_id for part_id, count in counts.items() if count == best)
    if len(top) != 1:
        return "", ""
    others = ", ".join(
        f"{part_id}={counts[part_id]}" for part_id in sorted(counts)
        if part_id != top[0]
    )
    return top[0], (
        f"the partition gives {top[0]} {best} stated pins, more than every other "
        f"part here ({others or 'no other part'})"
    )


def _candidates(
    circuit: CircuitSpec, scope_parts: tuple[str, ...]
) -> tuple[str, ...]:
    """The parts the core may be read from, in id order."""
    if scope_parts:
        return tuple(sorted(scope_parts))
    return tuple(sorted(part.id for part in circuit.parts))


def _in_scope(part_id: str, scope_parts: tuple[str, ...]) -> bool:
    return not scope_parts or part_id in scope_parts


def _pin_count(circuit: CircuitSpec, part_id: str) -> int:
    """How many pins the spec states for this part (never a symbol's pin count)."""
    return len(pins_of_part(circuit, part_id))


def _free_parts_problem(
    circuit: CircuitSpec,
    free_parts: tuple[str, ...],
    scope_id: str,
    scope_parts: tuple[str, ...],
) -> tuple[GrammarFailure, ...]:
    """One refusal per declared free part this grammar cannot honour (548L).

    The declaration says "these two-terminal branches belong to this island but
    bind no core role". Two facts make it impossible to honour: the part is not
    one of **this** module's parts (the declaration would be about another
    drawing), or the part is not a two-terminal branch (a free part with no
    branch shape is not a branch this reading can excuse). Both are
    `circuit-invalid`, and neither is silently dropped — a silently ignored
    declaration would draw the part as something the engineer never said.
    """
    where = f"modules[{scope_id}].freeParts"
    failures: list[GrammarFailure] = []
    for part_id in free_parts:
        if scope_parts and part_id not in scope_parts:
            failures.append(GrammarFailure(
                category=FAILURE_CIRCUIT_INVALID,
                subject=part_id,
                detail=(
                    f"{where} names {part_id}, which is not a part of the module "
                    f"this bind draws (modules[{scope_id}].parts = "
                    f"{', '.join(scope_parts)}) — a free part is one of this "
                    "group's own branches, not another module's"
                ),
                action=(
                    f"remove {part_id} from {where}, or state the branch on the "
                    "module that really holds it"
                ),
            ))
            continue
        pins = pins_of_part(circuit, part_id)
        if len(pins) == 2:
            continue
        where_pins = ", ".join(f"{pin}→{net}" for pin, net in sorted(pins.items()))
        failures.append(GrammarFailure(
            category=FAILURE_CIRCUIT_INVALID,
            subject=part_id,
            detail=(
                f"{where} names {part_id}, but the spec gives it {len(pins)} "
                f"stated pin(s) ({where_pins or 'none'}) — a free part is a "
                "two-terminal branch of this island that is excused from a core "
                "role, and a part with another pin count is not a branch this "
                "declaration can excuse"
            ),
            action=(
                f"remove {part_id} from {where}, or name a two-terminal part of "
                "this module instead"
            ),
        ))
    return tuple(failures)


def _conflict_failure(
    circuit: CircuitSpec, scope_id: str, claims: dict[str, _Claim]
) -> GrammarFailure:
    """Three sources, more than one answer: quote them all, decide nothing."""
    originals = "; ".join(claims[part_id].clause() for part_id in sorted(claims))
    return GrammarFailure(
        category=FAILURE_CIRCUIT_INVALID,
        subject=sorted(claims)[0],
        detail=(
            "the sources of this drawing's core disagree: " + originals + ". Which "
            "part the drawing is arranged around is one fact, stated once — this "
            "grammar does not rank one source above another, because picking one "
            "would be it grading the sheet against the contract the sheet was "
            "written from (A3a R1's rule, on the drawing side). One of them is "
            "wrong and a person says which"
        ),
        action=(
            "reconcile them: write modules["
            + (scope_id or "<module>")
            + "].core as the part the group really hangs off, or correct the pin "
            "counts the partition reads in CircuitSpec.nets[].members, or change "
            "the intent block's parts — the grammar keeps every original above so "
            "the choice is made on the statements, not on this refusal"
        ),
    )


def _no_core_failure(
    circuit: CircuitSpec,
    scope_id: str,
    scope_parts: tuple[str, ...],
) -> GrammarFailure:
    """Nobody said, and the partition is ambiguous: name both places to write it."""
    counts = {
        part_id: _pin_count(circuit, part_id)
        for part_id in _candidates(circuit, scope_parts)
    }
    best = max(counts.values(), default=0)
    top = sorted(part_id for part_id, count in counts.items() if count == best)
    if best <= MIN_CORE_PINS:
        why = (
            "no part of this drawing carries more than "
            f"{MIN_CORE_PINS} pins ({_counts_text(counts)}) — every part here is "
            "the shape a peripheral has, and a peripheral is what hangs off a core"
        )
    else:
        why = (
            f"{len(top)} parts share the highest pin count of {best} "
            f"({_counts_text(counts)}), so which of them the others hang off is "
            "not in the partition"
        )
    module = scope_id or "<the module that draws this group>"
    return GrammarFailure(
        category=FAILURE_FACTS_MISSING,
        subject=top[0] if len(top) == 1 else "",
        detail=(
            "the core of this drawing is not stated and cannot be derived: "
            + why
        ),
        action=(
            f"state which part is the core — write modules[{module}].core = "
            "'<the part id>' in the PresentationSpec (or the same fact as an "
            "intent blocks[] entry whose parts list exactly this drawing's "
            "multi-pin part)"
        ),
    )


def _counts_text(counts: Mapping[str, int]) -> str:
    return ", ".join(f"{part_id}={counts[part_id]}" for part_id in sorted(counts))


# ------------------------------------------------------- the core as a device


def _identity_fields(part: SpecPart) -> tuple[tuple[str, str], ...]:
    """The five fields a part row uses to say **what device it is**, as written.

    Read in one place so the refusal, the shell test and the evidence clause can
    never disagree about which fields count as the device's identity. `params` is
    flattened to ``key=value`` pairs: it is a mapping, and "states nothing" has to
    be one string for the same reason the other four are.
    """
    params = ", ".join(
        f"{key}={value}" for key, value in sorted(part.params.items())
    )
    return (
        ("symbolRef", part.symbol_ref),
        ("Value", part.value),
        ("mpn", part.mpn),
        ("lcsc", part.lcsc),
        ("params", params),
    )


def _is_shell(part: SpecPart) -> bool:
    """True when the row states no device identity at all — an id and its pins.

    Not "no Value": the golden board leaves `Value` empty on most placed devices
    (that is a normal row, and `Value` is one field among five), so a rule keyed
    on the value alone would call a real board a shell. The shell is the row that
    states **nothing**: no symbol to instantiate, no name, no part number, no
    parameters.
    """
    return not any(value for _name, value in _identity_fields(part))


def _written_identity(part: SpecPart) -> str:
    """The identity fields the row does state, quoted; ``none`` when none."""
    written = [
        f"{name}={value!r}" for name, value in _identity_fields(part) if value
    ]
    return ", ".join(written) or "none"


def _core_identity_note(circuit: CircuitSpec, core: str) -> str:
    """What the core's own row says about the device, and what it leaves unsaid.

    The clause exists so "the row does not state a device" can never be read as
    "the device is a plain IC" (624B-03/625B-06's shape): every field the row
    leaves empty is named instead of being dropped from the reading. A row that
    states every field prints just what it states — there is nothing to warn
    about, and a warning on every drawing would be noise.
    """
    part = circuit.part(core)
    if part is None:
        return ""
    fields = _identity_fields(part)
    if _is_shell(part):
        # `bind` refuses this row before a result is built; the clause stays so a
        # caller that reasons about the note directly still reads the same fact.
        return (
            f"the core row states no device identity at all (id={part.id!r} with "
            "symbolRef, Value, mpn, lcsc and params all empty) — an empty shell"
        )
    # "Names a device" is not "has a symbolRef": the symbol is what the drawing
    # instantiates, and a symbol id is not a device name a reader can check. The
    # four name fields are read as one fact because that is how the hole reads —
    # a row carrying only a symbol was indistinguishable from a part whose device
    # is written (624B-03/625B-06).
    names = {
        name: value for name, value in fields
        if name in ("Value", "mpn", "lcsc", "params")
    }
    written = _written_identity(part)
    if not any(names.values()):
        return (
            f"the core row names no device: symbolRef={part.symbol_ref!r} is the "
            "only identity field it states, and Value, mpn, lcsc and params are "
            "all empty — a symbol id is what the drawing instantiates, not a "
            "device name, so what this island is arranged around is not stated "
            "anywhere on the row"
        )
    return f"the core row as written: {written}"


def _shell_core_failure(
    circuit: CircuitSpec,
    core: str,
    scope_id: str,
) -> GrammarFailure | None:
    """Refuse a core whose row says nothing about the device (624B-03 / 625B-06).

    ``facts-missing`` and not ``circuit-invalid``: nothing here contradicts the
    spec — the fact the drawing needs (which device the island is arranged
    around) is simply not written, and the two places it can be written are named.
    ``_core_problem`` already answers a different absence (a part that is not
    declared, not in the module, or too small to be a core); this one is about a
    part that is all of those things and still nameless.
    """
    part = circuit.part(core)
    if part is None or not _is_shell(part):
        return None
    return GrammarFailure(
        category=FAILURE_FACTS_MISSING,
        subject=core,
        detail=(
            f"the drawing states {core!r} as its core, and that part's row states "
            "nothing about the device it is: symbolRef, Value, mpn, lcsc and params "
            "are all empty, so the row is an id and its pins — an empty shell. A "
            "core is the device the peripherals hang off, and 'this row states no "
            "device' is not the same statement as 'the device is a plain IC': this "
            "grammar will not arrange an island around a shell"
        ),
        action=(
            f"write the device on {core!r} in the CircuitSpec — at least symbolRef "
            "(the symbol the drawing instantiates) and a Value or mpn (what a "
            f"reader can check) — or point modules[{scope_id or '<module>'}].core "
            "at the part that is really this island's device"
        ),
    )


def _core_problem(
    circuit: CircuitSpec,
    core: str,
    scope_id: str,
    scope_parts: tuple[str, ...],
) -> GrammarFailure | None:
    """Why the stated core cannot be one, or ``None`` when it can."""
    part = circuit.part(core)
    if part is None:
        return GrammarFailure(
            category=FAILURE_CIRCUIT_INVALID,
            subject=core,
            detail=(
                f"the drawing states {core!r} as its core, and this CircuitSpec "
                f"does not declare it ({_counts_text({p.id: _pin_count(circuit, p.id) for p in circuit.parts})}) "
                "— a core that does not exist is not a part the others hang off"
            ),
            action=(
                f"write {core!r} as a part of the circuit, or point the core at a "
                "part this circuit declares"
            ),
        )
    if scope_parts and core not in scope_parts:
        return GrammarFailure(
            category=FAILURE_CIRCUIT_INVALID,
            subject=core,
            detail=(
                f"the drawing states {core!r} as its core, and modules[{scope_id}]"
                f".parts does not list it ({', '.join(scope_parts)}) — the group "
                "that draws this core has to contain it, or the periphery is read "
                "from the wrong parts"
            ),
            action=(
                f"add {core!r} to modules[{scope_id}].parts, or point "
                f"modules[{scope_id}].core at a part this module lists"
            ),
        )
    pins = pins_of_part(circuit, core)
    if len(pins) <= MIN_CORE_PINS:
        where = ", ".join(f"{pin}→{net}" for pin, net in sorted(pins.items()))
        return GrammarFailure(
            category=FAILURE_CIRCUIT_INVALID,
            subject=core,
            detail=(
                f"the drawing states {core!r} as its core, but the spec gives it "
                f"{len(pins)} stated pin(s)"
                + (f" ({where})" if where else " (no connection stated)")
                + " — a core is what the peripherals hang off, and a part of two "
                "pins or fewer is itself a peripheral, not the part the drawing is "
                "arranged around"
            ),
            action=(
                f"state {core!r}'s pins in CircuitSpec.nets[].members, or name the "
                "part this drawing is really arranged around as the core"
            ),
        )
    return None


# ----------------------------------------------------------- supply / periphery


def _supply(
    circuit: CircuitSpec,
    core: str,
    core_nets: set[str],
    power: tuple[str, ...],
    ground: tuple[str, ...],
) -> tuple[str, str, list[GrammarFailure]]:
    """``(rail, gnd, failures)`` — the two supply references, from the core's pins.

    The classes are read the way `rc-lowpass` reads them (a net that states
    nothing is class `signal`), and *which* net of the class belongs to this
    drawing is read from the core's own pins: a page may carry several power
    nets, and the one that matters is the one this part is on. The id sorted
    first is a tie-break, not a claim, and the evidence prints the members.
    """
    failures: list[GrammarFailure] = []
    if not power:
        failures.append(
            GrammarFailure(
                category=FAILURE_FACTS_MISSING,
                detail=(
                    "no net of class 'power': this drawing references the supply "
                    "this core runs from, and the grammar has to be told which net "
                    "that is"
                ),
                action=(
                    "write the class in CircuitSpec.nets[].class — a net that "
                    "states nothing is class 'signal', which is not a supply"
                ),
            )
        )
    if not ground:
        failures.append(
            GrammarFailure(
                category=FAILURE_FACTS_MISSING,
                detail=(
                    "no net of class 'gnd': the hanging parts of this drawing "
                    "return to ground, and the grammar has to be told which net "
                    "that is"
                ),
                action=(
                    "write the class in CircuitSpec.nets[].class — a net that "
                    "states nothing is class 'signal', which is not ground"
                ),
            )
        )
    if failures:
        return "", "", failures
    rail = _net_on_core(circuit, core, core_nets, power, "power")
    gnd = _net_on_core(circuit, core, core_nets, ground, "gnd")
    if rail is None:
        failures.append(
            GrammarFailure(
                category=FAILURE_FACTS_MISSING,
                subject=core,
                detail=(
                    f"the core {core} sits on no net of class 'power' (its stated "
                    f"pins are on {_core_nets_text(circuit, core, core_nets)}) — "
                    "the supply exists on this page, but not on this part, so the "
                    "drawing has no rail to reference"
                ),
                action=(
                    f"state {core}'s supply pin on the power net it runs from in "
                    "CircuitSpec.nets[].members"
                ),
            )
        )
    if gnd is None:
        failures.append(
            GrammarFailure(
                category=FAILURE_FACTS_MISSING,
                subject=core,
                detail=(
                    f"the core {core} sits on no net of class 'gnd' (its stated "
                    f"pins are on {_core_nets_text(circuit, core, core_nets)}) — "
                    "the parts hanging off it have no return path to read"
                ),
                action=(
                    f"state {core}'s ground pin on the ground net in "
                    "CircuitSpec.nets[].members"
                ),
            )
        )
    return rail or "", gnd or "", failures


def _net_on_core(
    circuit: CircuitSpec,
    core: str,
    core_nets: set[str],
    nets: tuple[str, ...],
    cls: str,
) -> str | None:
    """The id-sorted first net of this class the core's own pins sit on."""
    found = [net_id for net_id in nets if net_id in core_nets]
    return found[0] if found else None


def _core_nets_text(
    circuit: CircuitSpec, core: str, core_nets: set[str]
) -> str:
    pins = pins_of_part(circuit, core)
    return ", ".join(
        f"{pin}→{net}" for pin, net in sorted(pins.items())
    ) or "no connection stated"


def _periphery(
    circuit: CircuitSpec,
    core: str,
    core_nets: set[str],
    rail: str,
    gnd: str,
    scope_parts: tuple[str, ...],
    free_parts: tuple[str, ...] = (),
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """``(bridges, shunts, strays, unplaced)`` — every two-terminal part here.

    Three shapes and nothing else (098 sec.1):

    * ``bridge`` — both nets are the core's own pin nets and neither is the rail
      or the ground: the part that ties two of the core's pins together;
    * ``shunt`` — one pin on a core pin net, the other on the rail or the ground;
    * ``stray`` — no pin on any core pin net at all: not this core's periphery,
      and a refusal rather than a silently unbound part (098 sec.三).

    A part that touches a core pin net but is neither shape — one pin on the core
    and the other on a net nothing else here shares, the series element of a
    signal path — is **left unbound**: this grammar's role table has no name for
    a signal path, and inventing one would be inventing a promise 053 sec.3 never
    made.

    ``free_parts`` are the module's own declared free branches (548L): they are
    skipped **before** any shape is read, so they get no role at all and no
    constraint is derived from one. They are still in the circuit and still
    drawn; only this grammar's role table declines to name them.
    """
    signals = core_nets - {rail, gnd}
    edges = two_terminal_parts(circuit)
    bridges: list[str] = []
    shunts: list[str] = []
    strays: list[str] = []
    unplaced: list[str] = []
    for part_id in sorted(edges):
        if part_id == core or part_id in free_parts:
            continue
        if not _in_scope(part_id, scope_parts):
            continue
        here = set(edges[part_id])
        if here and here <= signals:
            bridges.append(part_id)
        elif here & {rail, gnd} and (here - {rail, gnd}) <= signals:
            shunts.append(part_id)
        elif not (here & core_nets):
            strays.append(part_id)
        else:
            # On one of the core's own pin nets and still no shape: the case an
            # island with no rail or return produces when a branch returns to a
            # net of that class the core does not sit on (626A-01). It used to
            # fall through every branch above and disappear from the result.
            unplaced.append(part_id)
    return tuple(bridges), tuple(shunts), tuple(strays), tuple(unplaced)


def _stray_failure(
    circuit: CircuitSpec, core: str, part_id: str
) -> GrammarFailure:
    """A part of this module that touches none of the core's pins."""
    pins = pins_of_part(circuit, part_id)
    where = ", ".join(f"{pin}→{net}" for pin, net in sorted(pins.items()))
    return GrammarFailure(
        category=FAILURE_CIRCUIT_INVALID,
        subject=part_id,
        detail=(
            f"{part_id} is a two-terminal part of this drawing and it touches no "
            f"pin net of the core {core} (its connections: "
            f"{where or 'none stated'}) — it is not this core's periphery, so the "
            "drawing has no pin of the core to hang it off; another module's parts "
            "are that module's business"
        ),
        action=(
            f"state {part_id}'s connections so one end lands on a pin net of "
            f"{core} (or on its rail/ground), or leave {part_id} to the module it "
            "belongs to"
        ),
    )


def _signal_nets(
    circuit: CircuitSpec, part_id: str, signals: set[str]
) -> frozenset[str]:
    """This part's own nets that are core pin nets and not the rail/ground."""
    return frozenset(set(_part_nets(circuit, part_id).values()) & signals)


def _anchor(circuit: CircuitSpec, part_id: str, signals: set[str]) -> str:
    """The core pin net this part hangs off, as the compiler reads it.

    ``drawcompiler._shared_nets`` anchors a branch on the shared net that is not
    the return path, id-sorted first when there are two candidates — so a part
    across two of the core's pins (a crystal) hangs off the first of them, and a
    part with one pin on the core and one on the rail hangs off the core-side
    one. The grammar has to read the same rule for the two facts that depend on
    it: which parts stand on one line, and whether a pair can be *adjacent* at
    all (below).
    """
    found = sorted(_signal_nets(circuit, part_id, signals))
    return found[0] if found else ""


def _cluster_pairs(
    circuit: CircuitSpec,
    signals: set[str],
    bridges: tuple[str, ...],
    shunts: tuple[str, ...],
) -> dict[str, tuple[str, ...]]:
    """``bridge id -> the shunts it shares a core pin net with`` (098 sec.1).

    A cluster is a set of periphery parts tied together by shared core pin nets
    that are neither the rail nor the ground — the crystal and its two load
    capacitors. The pairing a constraint needs is narrower than the cluster: the
    parts that share a net with *this* bridge, which is the statement "they hang
    off the pins this part reads". A part that reaches the same cluster through
    another part is not paired with this one.
    """
    nets = {
        part_id: _signal_nets(circuit, part_id, signals)
        for part_id in (*bridges, *shunts)
    }
    return {
        bridge_id: tuple(
            shunt_id
            for shunt_id in shunts
            if nets[bridge_id] & nets[shunt_id]
        )
        for bridge_id in bridges
    }


def _signals(
    circuit: CircuitSpec, core: str, core_nets: set[str], rail: str, gnd: str
) -> tuple[str, ...]:
    """Every cross-module signal of this drawing, in id order.

    A signal here is a net the module carries at **one** pin and names at the
    boundary: the core states it on its own pin and nothing else in the drawing
    is on it. Power and ground are not signals (they are the supply references),
    and a net two parts share is a local connection, not a label.
    """
    out: list[str] = []
    for net in circuit.nets:
        if net.id in (rail, gnd) or net.cls in ("power", "gnd"):
            continue
        if len(net.members) != 1:
            continue
        owner, _, _pin = net.members[0].partition(".")
        if owner != core or net.id not in core_nets:
            continue
        out.append(net.id)
    return tuple(sorted(out))


def _orientation(
    presentation: PresentationSpec, net_id: str
) -> tuple[str, str, str] | None:
    """``(kind, side, why)`` for a declared cross-module signal, or ``None``.

    The direction is the presentation's own ``portRoles[net]`` (053 sec.2's
    vocabulary for what a net *is* at the boundary) and the side is its
    ``sidePreferences`` entry for that direction. Nothing is invented: a signal
    with no declared direction, and a direction whose side is vertical, get no
    horizontal kind — the evidence says what was declared and what was not.
    """
    direction = presentation.port_roles.get(net_id, "")
    if not direction:
        return None
    side = presentation.side_for(direction)
    if side not in _HORIZONTAL_SIDES:
        return None
    kind = LEFT_OF if side == "left" else RIGHT_OF
    return kind, side, f"portRoles[{net_id!r}]={direction!r}, sidePreferences[{direction!r}]={side!r}"


def _part_orientation(
    profiles: Mapping[str, SymbolProfile],
    circuit: CircuitSpec,
    core: str,
    part_id: str,
    signals: set[str],
    flip: int,
) -> tuple[str, str, str] | None:
    """``(kind, side, why)`` for the side a hanging part reads on, or ``None``.

    Read from the symbol the drawing uses: the **core's own pin** on the net this
    part hangs off, and that pin's escape direction — the branch is placed on the
    side the owner's pin leaves in (``drawcompiler._branch_offset_direction``) —
    **turned round when the drawing is** (``flip``, :func:`_orientation_reading`:
    the group's declared cross-module signals decide which of the two mirror
    poses the drawing takes).

    A pin that leaves left or right states a horizontal side; a pin that leaves
    up or down states none, because what the drawing can do is flip in x and a
    vertical pin is not moved by it (a decoupling capacitor stays above the pin
    it serves either way). No profile, no pin, or no direction is **not a
    statement** (052 sec.4): nothing is said and nothing is guessed.

    This is the drawing's *orientation*, and the statement is what carries it: a
    label of a one-pin net is put at its pin, and the branch is placed off its
    pin, so both follow the pose the compiler picks — and the compiler's own
    ranking will happily hand back the mirrored pose (measured on this batch's
    sample: the mirror variants differ only in the compactness layer, 185554 vs
    188081 units², and the mirrored one wins). A statement about a *part* is
    measurable — `_points_for_relation` resolves part origins and shared pins,
    and never a net — so the parts are where the declaration becomes a picture:
    the pose that puts them on the declared sides is the only one the gate keeps.
    """
    core_part = circuit.part(core)
    profile = profiles.get(core_part.symbol_ref) if core_part is not None else None
    if profile is None:
        return None
    anchor = _anchor(circuit, part_id, signals)
    token = _pin_on(circuit, core, anchor) if anchor else ""
    pin = _pin_of_token(profile, token)
    if pin is None or pin.direction not in _HORIZONTAL_SIDES:
        return None
    side = _turned(pin.direction) if flip else pin.direction
    kind = LEFT_OF if side == "left" else RIGHT_OF
    return kind, side, (
        f"SymbolProfile {profile.symbol_ref!r}: the core's pin "
        f"{pin.number or pin.name} ({token}→{anchor}) leaves {pin.direction}"
        + (" and the drawing is read turned round" if flip else "")
        + f", so {part_id} hangs off that pin on the {side}"
    )


def _turned(side: str) -> str:
    """The other horizontal side — what a mirrored core does to every pin."""
    return "right" if side == "left" else "left"


#: What a signal's declared side says about the drawing's own orientation.
_ORIENTATION_NOTE = (
    "the drawing's orientation, read from this group's declared cross-module "
    "signals: "
)
_ORIENTATION_CONFLICT = (
    "the drawing's orientation cannot be read from the declared cross-module "
    "signals — they do not agree on one, and a drawing has one orientation: "
)


@dataclass(frozen=True)
class _Orientation:
    """Which mirror of its own symbol this drawing is read in (098 §二).

    ``flip`` is 1 when the core is drawn turned round and 0 when it is drawn as
    the symbol has it. ``note`` is the evidence clause — including the case where
    the declarations contradict each other, which is said rather than refused:
    the declared side is a statement about the *page* (which module the signals
    talk to), and a module compiled on its own has no page to check it against.
    """

    flip: int
    note: str


def _orientation_reading(
    profiles: Mapping[str, SymbolProfile],
    circuit: CircuitSpec,
    core: str,
    presentation: PresentationSpec,
    signals: tuple[str, ...],
) -> _Orientation:
    """The mirror the group's declared signals ask for, or the symbol's own.

    Each declared signal states a side, and the symbol's own pin for that net
    stands on a side of its own: the two agree in one of the two mirror poses and
    disagree in the other, so the declaration *picks* the pose — the one thing a
    declaration can do about a drawing that is a mirror of itself. Measured: with
    the sample's sides the un-mirrored pose is the only one that survives the
    gate, and swapping the two declared sides leaves only the mirrored pose.
    """
    core_part = circuit.part(core)
    profile = profiles.get(core_part.symbol_ref) if core_part is not None else None
    wanted: dict[str, str] = {}
    for net_id in signals:
        declared = _orientation(presentation, net_id)
        if declared is not None:
            wanted[net_id] = declared[1]
    if not wanted or profile is None:
        return _Orientation(0, "")
    flips: dict[str, int] = {}
    for net_id in sorted(wanted):
        token = _member_token(circuit, net_id)
        pin = _pin_of_token(profile, token)
        if pin is None or pin.direction not in _HORIZONTAL_SIDES:
            continue
        flips[net_id] = 0 if pin.direction == wanted[net_id] else 1
    if not flips:
        return _Orientation(0, "")
    if len(set(flips.values())) > 1:
        stated = "; ".join(
            f"{net_id} is declared {wanted[net_id]} and the symbol's own pin "
            f"leaves {_pin_of_token(profile, _member_token(circuit, net_id)).direction}"
            for net_id in sorted(flips)
        )
        return _Orientation(
            0,
            _ORIENTATION_CONFLICT
            + stated
            + " — so the drawing keeps the orientation the symbol itself has, "
            "and which of the two statements is wrong is a person's call",
        )
    flip = sorted(flips.values())[0]
    stated = ", ".join(
        f"{net_id}: declared {wanted[net_id]}, the symbol's own pin leaves "
        f"{_pin_of_token(profile, _member_token(circuit, net_id)).direction}"
        for net_id in sorted(flips)
    )
    return _Orientation(
        flip,
        _ORIENTATION_NOTE
        + stated
        + (
            " — the declared sides are the symbol's own, so the core is drawn as "
            "the symbol has it"
            if not flip else
            " — so the core is drawn turned round, which is the pose that leaves "
            "them on the sides the presentation declares"
        ),
    )


def _member_token(circuit: CircuitSpec, net_id: str) -> str:
    """The spec pin token of a one-member net (its member is ``<part>.<pin>``)."""
    net = circuit.net(net_id)
    if net is None or len(net.members) != 1:
        return ""
    _part, _, token = net.members[0].partition(".")
    return token


def _pin_of_token(profile: SymbolProfile, token: str):
    """The profile pin a spec token names: by number first, then by name.

    The same rule `drawcompiler._pin_of_token` and `grammar.base.profile_pin_for`
    apply, for the same reason: a spec writes ``<partId>.<pin>`` with whatever
    token the symbol uses.
    """
    if not token:
        return None
    found = profile.pin(token)
    if found is not None:
        return found
    for pin in profile.pins:
        if pin.name == token:
            return pin
    return None


# ------------------------------------------------------------------- clauses


def _role_sentence(
    circuit: CircuitSpec,
    role: str,
    part_id: str,
    core: str,
    signals: set[str],
    rail: str,
    gnd: str,
) -> str:
    nets = sorted(_signal_nets(circuit, part_id, signals))
    if role == "bridge":
        return (
            f"role=bridge: a two-terminal part across two pin nets of the core "
            f"{core} ({', '.join(nets) or 'its own two nets'}) — neither of them "
            "the rail or the ground, so it ties two of the core's pins together"
        )
    return (
        f"role=shunt: a two-terminal part from one pin net of the core {core} to "
        f"{_supply_text(rail, gnd)}, read from the nets and not from a designator "
        "prefix, a value or a package name"
    )


def _scope_note(scope_id: str, scope_parts: tuple[str, ...]) -> str:
    if not scope_id:
        return ""
    return (
        f"the drawing's declared group: modules[{scope_id}].parts = "
        f"{list(scope_parts)}"
    )


def _partition_note(circuit: CircuitSpec, core: str) -> str:
    return (
        f"the partition gives {core} {_pin_count(circuit, core)} stated pin(s), "
        "which is what the structural reading compares"
    )


def _signal_note(
    circuit: CircuitSpec,
    signals: tuple[str, ...],
    presentation: PresentationSpec,
) -> str:
    """What this drawing's cross-module signals are, and what was declared of them.

    One clause, because it is the fact the drawing's *orientation* is read from:
    a signal with no declared direction is named as undeclared rather than left
    out — 052 sec.4's "absence is not a statement" reads as a fact a reader has
    to be able to see, or the missing side looks like a side nobody needed.
    """
    if not signals:
        return (
            "cross-module signals: none — every net this drawing carries is on a "
            "second pin of the group, so no boundary label is needed"
        )
    stated = []
    for net_id in signals:
        stated.append(_signal_clause(presentation, net_id))
    return "cross-module signals of this drawing: " + "; ".join(stated)


def _signal_clause(presentation: PresentationSpec, net_id: str) -> str:
    """One signal's clause: what the document declared, and what was read from it.

    Three different facts, three different sentences (626A-02):

    * no ``portRoles`` entry — the direction was never declared;
    * a direction whose ``sidePreferences`` is left/right — a horizontal side;
    * a direction whose side is top/bottom — declared, but not a horizontal
      side, so this grammar states no left/right kind for it. Reporting that as
      "nothing declared" made a vertical sheet and a silent one identical.
    """
    direction = presentation.port_roles.get(net_id, "")
    if not direction:
        return (
            f"{net_id} (no declared direction — portRoles states none, so this "
            "grammar states no side for it)"
        )
    declared = _orientation(presentation, net_id)
    if declared is not None:
        return f"{net_id} on the {declared[1]} ({declared[2]})"
    side = presentation.side_for(direction)
    return (
        f"{net_id} (portRoles[{net_id!r}]={direction!r} and "
        f"sidePreferences[{direction!r}]={side!r} — a vertical side states no "
        "left/right kind, so this grammar states no horizontal side for it)"
    )


def _extra_supply_note(
    circuit: CircuitSpec, core_nets: set[str], rail: str, gnd: str
) -> str:
    """Name the further nets of a class the core sits on.

    `_net_on_core` binds the id-sorted first one; a core on two power nets is a
    real drawing (an analog and a digital rail), and the second rail used to be
    absent from every binding, obligation and evidence (626A-06). One rail per
    drawing is still what is bound — the point is to say which one was not.
    """
    clauses: list[str] = []
    for cls, chosen in (("power", rail), ("gnd", gnd)):
        for net_id in nets_of_class(circuit, cls):
            if net_id not in core_nets or net_id == chosen:
                continue
            what = "rail" if cls == "power" else "return"
            clauses.append(
                f"the core also sits on {net_id} (class {cls}): one {what} per "
                f"drawing is bound and {chosen} is the id-sorted first"
            )
    return "; ".join(clauses)


def _unplaced_note(
    circuit: CircuitSpec, core_nets: set[str], unplaced: tuple[str, ...]
) -> str:
    """Name the parts on a core pin net that this role table gives no shape.

    They appear when the island binds no rail or return and a branch returns to a
    net of that class the core is not on: `_periphery` left them out of all three
    buckets, so they vanished while `ok` stayed true (626A-01). Naming the net and
    its class is what tells a reader the branch exists and why no role was bound.
    """
    if not unplaced:
        return ""
    named: list[str] = []
    for part_id in unplaced:
        pins = pins_of_part(circuit, part_id)
        outside = sorted({net for net in pins.values() if net not in core_nets})
        classes = sorted({
            circuit.net(net).cls for net in outside if circuit.net(net) is not None
        })
        named.append(
            f"{part_id} (its other end is net {', '.join(outside) or 'none'} of "
            f"class {'/'.join(classes) or 'unknown'} — a net this core does not "
            "sit on, so this grammar binds no rail or return for it, and it binds "
            "no role and states no obligation for this part either)"
        )
    return "parts on a core pin net with no role here: " + "; ".join(named)


def _unbound_core_parts_note(
    circuit: CircuitSpec,
    core: str,
    core_nets: set[str],
    scope_parts: tuple[str, ...],
) -> str:
    """Name every multi-pin part on a core pin net that no role here can bind.

    `two_terminal_parts` is the arm set, so a part with three or more stated pins
    is never a bridge and never a shunt. Before 676-5 the only sentence about
    such a part was `arm_note`'s "not usable as a branch", which says what the
    part is **not** and never that **no role binds it** — and the hole is exactly
    that silence: the same island with a different three-pin device (626A-03's
    `P6` and `P6b`) bound byte-identically, the part appearing in no role at all
    (626A-03), and the reading gave no obligation for it either (626A-01).

    Binding one would need a role this table does not carry — ``core`` /
    ``bridge`` / ``shunt`` / ``rail`` / ``gnd`` / ``out`` are 098's promises, and
    a new one would be a second vocabulary the compiler does not know. So the
    honest answer is the named absence: the nets of the core it sits on, how many
    pins it states, the device the row writes, and the fact that no role and no
    obligation covers it. A four-pin connector on a core pin net is a legitimate
    reading of this island (626A-03's own fixture), which is why this is a
    statement and not a refusal: which of the core's pins it reads is not
    something this grammar can judge.
    """
    named: list[str] = []
    for part in sorted(circuit.parts, key=lambda item: item.id):
        if part.id == core or not _in_scope(part.id, scope_parts):
            continue
        pins = pins_of_part(circuit, part.id)
        if len(pins) <= MIN_CORE_PINS:
            continue
        touched = sorted(set(pins.values()) & core_nets)
        if not touched:
            continue
        where = ", ".join(f"{pin}→{net}" for pin, net in sorted(pins.items()))
        named.append(
            f"{part.id} ({len(pins)} stated pins: {where}; row as written: "
            f"{_written_identity(part)}) sits on the core pin net(s) "
            f"{', '.join(touched)} and no role in this grammar's table "
            f"({', '.join(ROLES)}) names a part of that shape — it is left "
            "unbound: this grammar binds no role and states no obligation for it, "
            "and the drawing places it as the island's own free part"
        )
    if not named:
        return ""
    return (
        "a multi-pin part on a core pin net with no role here: " + "; ".join(named)
    )


def _stray_note(circuit: CircuitSpec, core: str, strays: tuple[str, ...]) -> str:
    """Name the parts the policy leaves unbound instead of swallowing them.

    `allow_unowned_branches` is a statement about what may stay off this core,
    not a licence to say nothing: with the policy on, `bind` skipped the strays
    and the result did not mention them at all (626A-05).
    """
    if not strays:
        return ""
    return (
        "unbound by allow_unowned_branches: "
        + ", ".join(strays)
        + f" — a two-terminal part that touches no pin of the core {core}; the "
        "policy leaves it to the compiler's free shelf, and it is named here so "
        "'left alone' does not read as 'absent'"
    )


def _cluster_note(
    circuit: CircuitSpec,
    signals: set[str],
    periphery: tuple[str, ...],
    part_id: str,
) -> str:
    """Which cluster this part stands in, spelled from the shared nets."""
    here = _signal_nets(circuit, part_id, signals)
    members = sorted(
        other for other in periphery
        if other == part_id or (here & _signal_nets(circuit, other, signals))
    )
    if len(members) < 2:
        return (
            f"{part_id} stands in a cluster of its own on "
            f"({', '.join(sorted(here)) or 'no pin net of its own'}) — no other "
            "hanging part of this drawing shares that pin net"
        )
    return (
        "{" + ", ".join(members) + "} share the pin net(s) "
        + (", ".join(sorted(here)) or "of this part")
    )


def _core_provenance(prov: str, claim: "_Claim") -> str:
    """The core binding's weakest fact, the contract's own entry included when there is one.

    Composed rather than passed unconditionally: `weakest_provenance` reads an
    empty value as `unstated`, which is weaker than every real provenance — so a
    claim that states none (a `modules[].core` line has no provenance of its own)
    would make every declared drawing look like a draft. The same composition
    `power_entry._binding_provenance` does for its branch claims.
    """
    if claim.provenance:
        return weakest_provenance(prov, claim.provenance)
    return prov


def _binding_provenance(
    circuit: CircuitSpec, part_id: str, prov: str, claim: _Claim
) -> str:
    """One part's weakest fact, the stated core included when it is a draft."""
    sources = [part_provenance(circuit.part(part_id)), prov]
    if claim.provenance:
        sources.append(claim.provenance)
    return weakest_provenance(*sources)


def _intent_document(
    intent: IntentSource | DesignIntent | None,
) -> tuple[DesignIntent | None, str]:
    """``(document, path)`` — the contract this bind reads, and where it came from.

    Both spellings are accepted because both reach a grammar naturally: the CLI
    hands over an :class:`IntentSource` (094's carrier — the document *and* the
    path a finding has to name), a test or an in-memory caller a bare
    :class:`DesignIntent`. A value that is neither is refused rather than
    ignored: a contract nothing can read would leave the drawing on its
    structural reading while the caller believes the contract was consumed.
    """
    if intent is None:
        return None, ""
    if isinstance(intent, IntentSource):
        return intent.document, str(intent.path or "")
    if isinstance(intent, DesignIntent):
        return intent, ""
    raise GrammarError(
        f"intent must be an IntentSource or a DesignIntent, got "
        f"{type(intent).__name__} — a contract this module cannot read is a "
        "contract it may not silently do without"
    )


def _pin_on(circuit: CircuitSpec, part_id: str, net_id: str) -> str:
    """The spec pin token of `part_id` that sits on `net_id`, or ``""``."""
    for pin, net in sorted(pins_of_part(circuit, part_id).items()):
        if net == net_id:
            return pin
    return ""


def _part_nets(circuit: CircuitSpec, part_id: str) -> dict[str, str]:
    """``spec pin token -> net id`` for this part (a reader, not a ruler)."""
    out: dict[str, str] = {}
    for net in circuit.nets:
        for member in net.members:
            owner, _, pin = member.partition(".")
            if owner == part_id and pin:
                out[pin] = net.id
    return out


def _members(circuit: CircuitSpec, net_id: str) -> tuple[str, ...]:
    net = circuit.net(net_id)
    return tuple(sorted(net.members)) if net is not None else ()


def _spec_net_clause(circuit: CircuitSpec, net_id: str) -> str:
    net = circuit.net(net_id)
    return net_clause(net) if net else f"net {net_id}: not declared in nets[]"


def _supply_text(rail: str, gnd: str) -> str:
    """The supply references as a noun phrase, naming only the ones that exist."""
    if rail and gnd:
        return f"the rail {rail} or the ground {gnd}"
    if rail:
        return f"the rail {rail}"
    if gnd:
        return f"the ground {gnd}"
    return "a supply reference this core states none of"


def _supply_note(
    circuit: CircuitSpec, core: str, rail: str, gnd: str
) -> str:
    """The core's supply clause, worded only over the references it really has.

    098's sample has both, and the evidence says "two supplies" — but the mixed
    island is the case where that sentence would be a claim about a net nobody
    stated. Each missing half is named as missing (and as the reason its role is
    not bound), never filled with a placeholder.
    """
    if rail and gnd:
        return (
            f"pins on this module's two supplies: "
            f"{_pin_on(circuit, core, rail) or '?'}→{rail}, "
            f"{_pin_on(circuit, core, gnd) or '?'}→{gnd}"
        )
    if rail:
        return (
            f"pin on this module's power net: "
            f"{_pin_on(circuit, core, rail) or '?'}→{rail}; the core states no "
            "ground net, so no gnd role is bound"
        )
    if gnd:
        return (
            f"pin on this module's ground net: "
            f"{_pin_on(circuit, core, gnd) or '?'}→{gnd}; the core states no "
            "power net, so no rail role is bound"
        )
    return (
        "no supply or ground net of this core is stated: the core is bound on "
        "its own pins, and no rail/gnd role or obligation is stated — a net "
        "nobody stated is not invented"
    )


def _describe(
    rail: str,
    core: str,
    gnd: str,
    bridges: tuple[str, ...],
    shunts: tuple[str, ...],
) -> str:
    """``VCC→U1‖X1‖C1,C2,C3→GND`` — the spelling a report prints.

    The two ends are printed only when the reference exists, so a mixed island
    reads ``U1⟷X1`` rather than carrying an arrow to a net nobody stated.
    """
    parts = [
        *[f"⟷{part_id}" for part_id in bridges],
        *[f"‖{part_id}" for part_id in shunts],
    ]
    left = f"{rail}→" if rail else ""
    right = f"→{gnd}" if gnd else ""
    return f"{left}{core}" + "".join(parts) + right


# ------------------------------- 534: the coreless parallel-branch group


def _net_class(circuit: CircuitSpec, net_id: str) -> str:
    """The class the partition states for this net, or ``""`` when it states none."""
    net = circuit.net(net_id)
    return net.cls if net is not None else ""


def _coreless_bank(
    circuit: CircuitSpec,
    scope_id: str,
    scope_parts: tuple[str, ...],
) -> tuple[GrammarResult | None, GrammarFailure | None]:
    """``(bound group, specific refusal)`` for a drawing that has no core at all.

    534 read one shape here: a bank of branches returning to one **ground**.
    548D3B7 adds the second shape the same reading covers — a bank returning to
    one **supply** (a key row: every key from its own signal to 3V3). The two
    readings are tried in that order and the ground one is asked **first and
    unchanged**, so every drawing 534 already bound or refused keeps its exact
    answer: the supply reading only speaks when the ground reading has nothing
    (it does not accept any node as a ground) and it invents nothing — the
    common node is bound as the `rail` it is stated to be, never as a ground.
    """
    bound, problem = _coreless_ground_bank(circuit, scope_id, scope_parts)
    if bound is not None:
        return bound, None
    supply, supply_problem = _coreless_supply_bank(circuit, scope_id, scope_parts)
    if supply is not None:
        return supply, None
    if supply_problem is not None:
        return None, supply_problem
    return None, problem


def _coreless_ground_bank(
    circuit: CircuitSpec,
    scope_id: str,
    scope_parts: tuple[str, ...],
) -> tuple[GrammarResult | None, GrammarFailure | None]:
    """``(bound group, specific refusal)`` for a drawing that has no core at all.

    A **parallel-branch bank** is the one drawing this grammar can read without a
    core, and it is read from the partition alone (534):

    * the drawing is one **declared** group — ``modules[].parts`` names it — so
      "which parts these are" is a stated fact and not the whole circuit;
    * every part of it is a two-terminal part (:func:`two_terminal_parts`: two
      stated pins on two **different** nets), which is what makes each one a
      branch rather than a body other parts hang off;
    * every part has **exactly one** pin on ground, and the group returns to
      **one** ground — the return path is one node, so the parts are parallel;
    * the other pin of each part is a net of class ``power`` or ``signal`` — the
      node the branch holds (a supply rail, or an internal rail the partition
      classes as a signal and this drawiing therefore does not re-class);
    * the group's parts are all the parts of the drawing, so no part is left
      unbound behind the bank.

    Anything that is not this shape is answered two ways, never silently: a part
    with more (or fewer) than two stated pins is not a branch at all and the
    **original** no-core refusal stands (``(None, None)``); a group that *is* all
    two-pin parts but is not a bank — a short, both ends on ground, no ground end,
    two different grounds — gets the refusal that names the measured fault.

    The roles are the grammar's existing vocabulary, and every one of them is
    read from the partition: each part is a ``shunt`` (it hangs off the node it
    holds, exactly as a shunt does off a core's pin), the group's return is
    ``gnd``, its power node is ``rail`` and its signal node is ``out``. No core
    role is bound, because there is no core: nothing here is the part the others
    are arranged around, and stating one would be stating a fact the circuit
    does not contain.
    """
    if not scope_id or not scope_parts:
        return None, None
    declared = {part.id for part in circuit.parts}
    # 534: the group's parts must **be** the drawing's parts, not merely be a subset
    # of them. The docstring's "the group's parts are all the parts of the drawing"
    # was enforced as "every named part exists", so a circuit holding one part the
    # module never names was accepted as a complete coreless bank and that part
    # escaped the module scope entirely. A subset is not the whole drawing: the
    # original no-core refusal is the honest answer, and the group's parts are then
    # left to the channels that ask about a core.
    if declared != set(scope_parts):
        return None, None
    pins = {part_id: pins_of_part(circuit, part_id) for part_id in scope_parts}
    if any(len(here) != 2 for here in pins.values()):
        # A multi-pin (or unconnected) part is a body, not a branch: the group
        # may still have a core, and this is the question the core channels
        # answer. The original refusal is the honest one.
        return None, None
    edges = two_terminal_parts(circuit)
    for part_id in scope_parts:
        if part_id not in edges:
            return None, _short_failure(circuit, part_id)

    grounds: dict[str, list[str]] = {}
    carriers: dict[str, list[str]] = {}
    for part_id in scope_parts:
        first, second = edges[part_id]
        here_ground = [
            net for net in (first, second) if _net_class(circuit, net) == "gnd"
        ]
        if len(here_ground) == 2:
            return None, _two_ground_ends_failure(circuit, part_id, first, second)
        if not here_ground:
            return None, _no_ground_end_failure(
                circuit, part_id, first, second, scope_id
            )
        ground = here_ground[0]
        carrier = second if first == ground else first
        grounds.setdefault(ground, []).append(part_id)
        carriers.setdefault(carrier, []).append(part_id)
    if len(grounds) != 1:
        return None, _many_grounds_failure(circuit, grounds)
    gnd = next(iter(grounds))
    unsupported = sorted(
        net for net in carriers
        if _net_class(circuit, net) not in ("power", "signal")
    )
    if unsupported:
        return None, _carrier_class_failure(circuit, unsupported[0])

    provenance = weakest_provenance(
        net_provenance(circuit, gnd),
        *(net_provenance(circuit, net) for net in sorted(carriers)),
        *(part_provenance(circuit.part(part_id)) for part_id in sorted(scope_parts)),
    )
    bindings: list[RoleBinding] = [
        RoleBinding(
            role="gnd",
            part_id=gnd,
            evidence=evidence(
                "role=gnd: the one net of class 'gnd' this group's branches "
                "return to — every part of the group has exactly one pin on it, "
                "so the branches are parallel and the drawing has one return path",
                _spec_net_clause(circuit, gnd),
                "parts returning here: "
                + ", ".join(f"{part_id}" for part_id in sorted(grounds[gnd])),
                f"members: {', '.join(_members(circuit, gnd))}",
                f"provenance={net_provenance(circuit, gnd)}",
            ),
        )
    ]
    for net_id in sorted(carriers):
        cls = _net_class(circuit, net_id)
        role = "rail" if cls == "power" else "out"
        bindings.append(
            RoleBinding(
                role=role,
                part_id=net_id,
                evidence=evidence(
                    (
                        f"role=rail: the net of class 'power' this group's "
                        "branches hold — a supply the parts decouple, drawn as a "
                        "flag and not as a conductor here"
                    ) if role == "rail" else (
                        f"role=out: the net of class 'signal' this group's "
                        "branches hold — the partition classes this node as a "
                        "signal (an internal rail is read as the signal it is "
                        "stated to be: this drawing does not re-class it) and it "
                        "leaves the group at the part that reads it"
                    ),
                    _spec_net_clause(circuit, net_id),
                    "branches on this node: "
                    + ", ".join(sorted(carriers[net_id])),
                    f"members: {', '.join(_members(circuit, net_id))}",
                    f"provenance={net_provenance(circuit, net_id)}",
                ),
            )
        )
    for part_id in sorted(scope_parts):
        carrier = next(
            net for net in edges[part_id] if net != gnd
        )
        bindings.append(
            RoleBinding(
                role="shunt",
                part_id=part_id,
                evidence=evidence(
                    "role=shunt: a two-terminal part from "
                    f"{carrier} to the group's ground {gnd} — the group is a bank "
                    "of parallel branches, so every part hangs off its own node "
                    "and none of them is the part the others are arranged around",
                    part_clause(circuit, part_id),
                    "read from the partition, not from a designator prefix, a "
                    "value or a package name: two stated pins on two different "
                    f"nets ({carrier}, {gnd})",
                    f"class of the held node: {_net_class(circuit, carrier)}",
                    _scope_note(scope_id, scope_parts),
                    "the core reading was tried and has nothing to read: "
                    "modules[].core states none, no contract block names one, and "
                    f"the pin counts tie or stay at two ({_counts_text({pid: 2 for pid in scope_parts})}) — "
                    "so this group is bound as the parallel bank it is, not around "
                    "an invented core",
                    f"provenance={provenance}",
                ),
            )
        )
    obligations: list[GrammarObligation] = [
        GrammarObligation(
            kind=UNIFORM_GND,
            nets=(gnd,),
            reason=(
                "534: this group's ground is expressed one way throughout — one "
                "symbol style or one label, never mixed. No OWNED_BRANCH is "
                "stated: nothing here is owned by a core, and a branch obligation "
                "would invent the electrical chain this drawing does not have"
            ),
        )
    ]
    return bound_result(bindings, (), obligations), None


def _short_failure(circuit: CircuitSpec, part_id: str) -> GrammarFailure:
    """A two-pin part whose two pins sit on one net: a short, not a branch."""
    pins = pins_of_part(circuit, part_id)
    where = ", ".join(f"{pin}→{net}" for pin, net in sorted(pins.items()))
    return GrammarFailure(
        category=FAILURE_CIRCUIT_INVALID,
        subject=part_id,
        detail=(
            f"{part_id} is a part of this drawing and both of its stated pins "
            f"sit on one net ({where}) — a part with both ends on one node is a "
            "short, not a branch of a parallel group, so it cannot be bound as "
            "one"
        ),
        action=(
            f"state {part_id}'s two pins on the two nets its part really joins in "
            "CircuitSpec.nets[].members"
        ),
    )


def _two_ground_ends_failure(
    circuit: CircuitSpec, part_id: str, first: str, second: str
) -> GrammarFailure:
    """Both pins of one part on ground-class nets: no branch, and no second node."""
    return GrammarFailure(
        category=FAILURE_CIRCUIT_INVALID,
        subject=part_id,
        detail=(
            f"{part_id} has both pins on nets of class 'gnd' ({first}, {second}) "
            "— a branch of a parallel group holds one node against the ground, "
            "and a part between two grounds holds nothing; binding it would join "
            "two ground domains that the partition keeps apart"
        ),
        action=(
            f"state {part_id}'s other pin on the node it really holds, or leave "
            "it out of this group"
        ),
    )


def _no_ground_end_failure(
    circuit: CircuitSpec,
    part_id: str,
    first: str,
    second: str,
    scope_id: str,
) -> GrammarFailure:
    """A two-terminal part with no ground end: a path between two nodes."""
    return GrammarFailure(
        category=FAILURE_CIRCUIT_INVALID,
        subject=part_id,
        detail=(
            f"{part_id} has no pin on a net of class 'gnd' (its two nets are "
            f"{first}, {second}) — this group has no core, so the only shape it "
            "can be read as is a bank of branches returning to one ground, and a "
            "part between two non-ground nodes is a series path this grammar has "
            "no role for (it would be drawn as if it hung off a node it does not "
            "reach)"
        ),
        action=(
            f"give modules[{scope_id}] a core if this group is an IC with its "
            "periphery, or state the part's ground end in "
            "CircuitSpec.nets[].members if it is a decoupling branch"
        ),
    )


def _many_grounds_failure(
    circuit: CircuitSpec, grounds: Mapping[str, list[str]]
) -> GrammarFailure:
    """The group's branches return to more than one ground."""
    spelled = "; ".join(
        f"{net} ({', '.join(sorted(grounds[net]))})" for net in sorted(grounds)
    )
    return GrammarFailure(
        category=FAILURE_CIRCUIT_INVALID,
        subject=sorted(grounds)[0],
        detail=(
            "the parts of this group return to more than one net of class 'gnd': "
            + spelled
            + " — one drawing expresses one ground, and binding these together "
            "would join two domains the partition keeps apart"
        ),
        action=(
            "state the group's parts on one ground net, or split the group so "
            "each drawing returns to a single ground"
        ),
    )


def _carrier_class_failure(
    circuit: CircuitSpec, net_id: str
) -> GrammarFailure:
    """The node a branch holds is neither a supply nor a stated signal."""
    return GrammarFailure(
        category=FAILURE_FACTS_MISSING,
        subject=net_id,
        detail=(
            f"the node {net_id} that a part of this group holds is not a net of "
            "class 'power' or 'signal' in this CircuitSpec, so there is nothing "
            "to read it as: a coreless group is branches between one ground and "
            "the nodes they hold, and the class of those nodes is the fact that "
            "says what they are"
        ),
        action=(
            f"declare net {net_id} in CircuitSpec.nets[] with its class "
            "('power' or 'signal')"
        ),
    )

# --------------------------------- 548D3B7: the bank returning to one supply


def _coreless_supply_bank(
    circuit: CircuitSpec,
    scope_id: str,
    scope_parts: tuple[str, ...],
) -> tuple[GrammarResult | None, GrammarFailure | None]:
    """``(bound group, specific refusal)`` for a bank returning to **one supply**.

    A key row is the drawing 534 could not read: every part is a two-terminal
    branch, but the node they all return to is 3V3 — a supply, not a ground.
    The shape is the same one the ground reading accepts, with the return node
    read for what the partition says it is:

    * the group is one **declared** group and is every part of the drawing,
      exactly as :func:`_coreless_ground_bank` requires;
    * every part is a two-terminal part with **exactly one** pin on a net of
      class ``power``, and all of them land on **one** such net — the return
      path is one node, so the branches are parallel;
    * every other end is a net of class ``signal`` — the node the branch holds,
      bound as ``out`` because that is what it is (the key reads it);
    * the common node is bound as ``rail``: the class the partition states, and
      never relabelled as a ground.

    A group that mixes a supply with a ground is never read as one bank: the
    reading declines ``(None, None)`` and the ground reading's own named refusal
    stands. That is deliberate — 534's refusals ("no pin on a net of class
    'gnd'", "more than one net of class 'gnd'", "series path") are the frozen
    contract for every shape the compiler already refused, and this reading is
    additive: it turns a refusal into a drawing, and only a supply bank with no
    ground anywhere and **two** supplies — the shape that has no ground reading
    to name it — gets a refusal of its own (:func:`_many_supplies_failure`).
    """
    if not scope_id or not scope_parts:
        return None, None
    declared = {part.id for part in circuit.parts}
    if declared != set(scope_parts):
        return None, None
    pins = {part_id: pins_of_part(circuit, part_id) for part_id in scope_parts}
    if any(len(here) != 2 for here in pins.values()):
        return None, None
    edges = two_terminal_parts(circuit)
    for part_id in scope_parts:
        if part_id not in edges:
            return None, _short_failure(circuit, part_id)

    supply_of: dict[str, str] = {}
    has_ground = False
    for part_id in scope_parts:
        first, second = edges[part_id]
        has_ground = has_ground or any(
            _net_class(circuit, net) == "gnd" for net in (first, second)
        )
        here = [
            net for net in (first, second) if _net_class(circuit, net) == "power"
        ]
        if len(here) == 1:
            supply_of[part_id] = here[0]
    if not supply_of:
        # No part returns to a supply: not this shape, and the ground reading
        # has already said whatever there is to say about it.
        return None, None
    supplies: dict[str, list[str]] = {}
    for part_id, net in supply_of.items():
        supplies.setdefault(net, []).append(part_id)
    if len(supplies) != 1:
        if has_ground:
            # A group that also has ground ends keeps 534's own refusal (a
            # group returning to two grounds is named as that, unchanged).
            return None, None
        # No ground anywhere and two supplies: a supply bank whose return was
        # split in two. That group is close enough to this shape to be refused
        # in its own terms, and the two nets are the repair.
        return None, _many_supplies_failure(circuit, supplies)
    supply = next(iter(supplies))
    if len(supply_of) != len(scope_parts):
        # A part with no supply end (or with both ends on supplies) is not a
        # branch of a bank returning to one supply, and 534's refusal for every
        # shape 534 knew is a frozen contract: it stands.
        return None, None

    carriers: dict[str, list[str]] = {}
    for part_id in scope_parts:
        first, second = edges[part_id]
        carrier = second if first == supply else first
        carriers.setdefault(carrier, []).append(part_id)
    if any(_net_class(circuit, net) != "signal" for net in carriers):
        # The held node is not a stated signal: there is nothing to read it as,
        # and the group keeps the refusal the ground reading gave it.
        return None, None

    provenance = weakest_provenance(
        net_provenance(circuit, supply),
        *(net_provenance(circuit, net) for net in sorted(carriers)),
        *(part_provenance(circuit.part(part_id)) for part_id in sorted(scope_parts)),
    )
    bindings: list[RoleBinding] = [
        RoleBinding(
            role="rail",
            part_id=supply,
            evidence=evidence(
                "role=rail: the one net of class 'power' this group's branches "
                "return to — every part of the group has exactly one pin on it, "
                "so the branches are parallel and the group has one return path. "
                "It is bound as the rail the partition states and never as a "
                "ground: a supply is not a return to earth",
                _spec_net_clause(circuit, supply),
                "parts returning here: "
                + ", ".join(f"{part_id}" for part_id in sorted(supplies[supply])),
                f"members: {', '.join(_members(circuit, supply))}",
                f"provenance={net_provenance(circuit, supply)}",
            ),
        )
    ]
    for net_id in sorted(carriers):
        bindings.append(
            RoleBinding(
                role="out",
                part_id=net_id,
                evidence=evidence(
                    "role=out: the net of class 'signal' a branch of this group "
                    "holds — each branch returns to the one supply and leaves "
                    "the node it reads to the rest of the drawing",
                    _spec_net_clause(circuit, net_id),
                    "branches on this node: "
                    + ", ".join(sorted(carriers[net_id])),
                    f"members: {', '.join(_members(circuit, net_id))}",
                    f"provenance={net_provenance(circuit, net_id)}",
                ),
            )
        )
    for part_id in sorted(scope_parts):
        first, second = edges[part_id]
        carrier = second if first == supply else first
        bindings.append(
            RoleBinding(
                role="shunt",
                part_id=part_id,
                evidence=evidence(
                    "role=shunt: a two-terminal part from its own signal "
                    f"{carrier} to the group's supply {supply} — the group is a "
                    "bank of parallel branches, so every part hangs off its own "
                    "node and none of them is the part the others are arranged "
                    "around",
                    part_clause(circuit, part_id),
                    "read from the partition, not from a designator prefix, a "
                    "value or a package name: two stated pins on two different "
                    f"nets ({carrier}, {supply})",
                    f"class of the held node: {_net_class(circuit, carrier)}",
                    _scope_note(scope_id, scope_parts),
                    "the core reading was tried and has nothing to read: "
                    "modules[].core states none, no contract block names one, and "
                    f"the pin counts tie or stay at two ({_counts_text({pid: 2 for pid in scope_parts})}) — "
                    "so this group is bound as the parallel bank it is, not around "
                    "an invented core",
                    f"provenance={provenance}",
                ),
            )
        )
    return bound_result(bindings, (), ()), None


def _many_supplies_failure(
    circuit: CircuitSpec, supplies: Mapping[str, list[str]]
) -> GrammarFailure:
    """A supply bank whose branches return to more than one supply."""
    spelled = "; ".join(
        f"{net} ({', '.join(sorted(supplies[net]))})" for net in sorted(supplies)
    )
    return GrammarFailure(
        category=FAILURE_CIRCUIT_INVALID,
        subject=sorted(supplies)[0],
        detail=(
            "the parts of this group return to more than one net of class "
            "'power': " + spelled + " — one parallel bank has one return node, "
            "so these are two banks, and binding them as one would join two "
            "supplies the partition keeps apart"
        ),
        action=(
            "state the group's parts on one supply net, or split the group so "
            "each drawing returns to a single supply"
        ),
    )
