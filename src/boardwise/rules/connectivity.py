"""L1 connectivity rules.

All rules in this module are heuristics over the normalized netlist model.
They look at value strings, declarations and net membership — no schematic
geometry, no datasheet knowledge. Each finding message states the heuristic's
limits so readers can judge how much to trust it.

**Which parts count as what is not this module's own table any more (190).**
The rules that have to decide 「is this an IC / a capacitor / a resistor?」
ask :func:`boardwise.core.partkind.classify_part`, the same entry point
``rules/facts``, ``rules/sensebias`` and the PCB rules read — 岳 2026-10-16 ⑦
was the measured cost of a `U`-prefix test disagreeing with what the part's own
declaration says (three 330 kΩ resistors at `U` designators each asked for a
decoupling capacitor).

**The shelf goes in with the reading** (192B ②): the rules that ask that
question now hand over the same
:func:`boardwise.rules.facts.read_default_library` shelf the PCB-side readers
use (:func:`default_shelf`), because *not* handing it over is what made this
module answer 「connector」 about a part the shelf had already classified
``ic.usb-uart`` — two readings of one question, one holding the shelf and one
not. What stays this module's own contract is the **evidence**: no geometry, no
datasheet, and each finding still says which basis decided which side.
"""

from __future__ import annotations

import re

from ..core.model import Component, DesignModel, is_ground_net
from ..core.partkind import KIND_CAPACITOR, KIND_IC, KIND_RESISTOR, classify_part
from .base import Finding, FindingTarget, Outcome, OutcomeRule, Rule
from .unproven import unproven_nets, unproven_outcome

LEVEL = "L1-connectivity"


def parse_resistance_ohms(value: str) -> float | None:
    """Re-exported: the one ohm parser lives in ``rules/values.py`` (071 §2).

    It used to live here, with the trade's mid-letter notation (``4K7``)
    missing — so a board value written that way was None, and every rule reading
    a resistance skipped the part instead of judging it. The grammar now sits
    beside the MPN decoder that already knew the notation, and this function
    stays as the import path every caller already uses.
    """
    from .values import parse_resistance_ohms as _parse

    return _parse(value)


def default_shelf():
    """The project's own shelf, for this module's 判型 reads (192B ②).

    Read at **call time** from :func:`boardwise.rules.facts.read_default_library`
    (the one resolver every facts-reading rule shares: the user shelf when the
    tool is frozen, ``blocklib/parts.json`` in a checkout), and returned as
    ``None`` when it cannot be read — a shelfless reading is a narrower one, never
    an exception raised out of a rule.

    Why the L1 rules read a shelf at all: 190 put every 「what is this part?」 on
    one entry point, and an entry point whose strongest input is missing at two of
    its call sites answers a different question there. ``DecouplingPerIC`` was the
    measured case (see its docstring).
    """
    from .facts import read_default_library

    try:
        return read_default_library()
    except Exception:  # noqa: BLE001 — a shelfless reading is a narrower one
        return None


def _pin_net_evidence(comp: Component) -> list[str]:
    return [
        f"{comp.designator} pin{pin.number} @ {pin.net}"
        for pin in comp.pins
        if pin.net is not None
    ]


def _flag_negative(value: object) -> bool:
    """Explicit negative, in the same spelling ``output_exclusions`` uses."""
    return value is False or (
        isinstance(value, str) and value.strip().casefold() in {"no", "false"}
    )


def _flag_positive(value: object) -> bool:
    """Explicit positive (the BOM side of a contradictory flag pair)."""
    return value is True or (
        isinstance(value, str) and value.strip().casefold() in {"yes", "true"}
    )


class DecouplingPerIC(Rule):
    """Every IC should share at least one pin net with a capacitor.

    **Both halves of the sentence are judged by the shared 判型 entry point**
    (:func:`boardwise.core.partkind.classify_part`), not by a designator letter
    (190, 岳 2026-10-16 ⑦). Until 190 this rule was the ``U``/``C`` prefix test
    its own message apologised for — 「matches designator prefixes only (U*/C*),
    any C-prefixed part (including connectors) counts as a capacitor」 — and the
    measured cost was on 实板A: three ``U``-designated 330 kΩ chip resistors
    (``FRC1206J334 TS``) were each asked for a decoupling capacitor because
    nothing else could be read about them. What decides now:

    * **an IC** is a part the reading calls one (:data:`KIND_IC`) — a
      declaration (shelf category, 立创 metadata, the part's own name/footprint
      words) when there is one, and otherwise the designator's own family with
      the 3-pin floor applied (a two-pin part is never asked for a bypass
      capacitor — 127b's necessary condition, reused rather than re-argued);
    * **a capacitor** is a part the same reading calls one (:data:`KIND_CAPACITOR`),
      so a ``C``-designated connector stops counting and a capacitor declared by
      metadata counts wherever it is placed.

    **The shelf goes in** (192B ②). Until this batch the two reads above were
    made **without** a library — 「this module's contract is the netlist」 — and
    the measured cost was that this rule and the PCB facts rules answered
    differently about *one* part: ``超声波``'s ``U2`` (``USB2.0芯片CH340``, shelf
    category ``ic.usb-uart``) was an IC to ``rules/pcb/distance`` and to
    ``rules/facts``, and a **connector** here, so 「no decoupling capacitor near
    this IC」 was never asked about the one part on that board the shelf knew.
    Two readers of the same question, one of them holding the shelf and one not,
    is the 口径 split 190 exists to collapse; the shelf is the same
    :func:`boardwise.rules.facts.read_default_library` every other facts reader
    uses, and it is read **once** per rule run. A shelf that cannot be read
    degrades to the old shelfless reading rather than raising (the same
    discipline ``rules/pcb/distance.device_facts`` applies), and the finding still
    names the basis each side was read on.
    """

    id = "decoupling-per-ic"
    title = "Each IC should share at least one net with a decoupling capacitor"
    level = LEVEL
    source = ""

    def check(self, model: DesignModel) -> list[Finding]:
        findings: list[Finding] = []
        library = default_shelf()
        cap_nets: set[str] = set()
        capacitor_count = 0
        for comp in model.components.values():
            if classify_part(comp, library=library).kind != KIND_CAPACITOR:
                continue
            capacitor_count += 1
            cap_nets |= {
                pin.net for pin in comp.pins if pin.net is not None
            }
        for comp in model.components.values():
            read = classify_part(comp, library=library)
            if read.kind != KIND_IC:
                continue
            pin_nets = {
                pin.net
                for pin in comp.pins
                if pin.net is not None and not is_ground_net(pin.net)
            }
            if pin_nets & cap_nets:
                continue
            findings.append(
                Finding(
                    rule_id=self.id,
                    severity="WARN",
                    level=self.level,
                    message=(
                        f"{comp.designator}: none of its pin nets contains a "
                        "capacitor. Heuristic limits: both halves of the "
                        "judgement are the shared part-kind reading — an IC is "
                        "a part that reading calls one, a capacitor is a part it "
                        "calls one — so a two-pin part is never asked (127b's "
                        "pin floor) and a declaration wins over the designator "
                        "letter in both directions (a 330 kΩ resistor at a U "
                        "designator is not an IC; a connector at a C designator "
                        "is not a capacitor). Supply pins still cannot be told "
                        "from signal pins here."
                    ),
                    evidence=_pin_net_evidence(comp)
                    + [
                        f"part-kind reading: {read.kind} (basis {read.basis or 'none'}"
                        f" — {read.reason})",
                        f"capacitors counted on this board: {capacitor_count}",
                    ],
                )
            )
        return findings


class DuplicateDesignators(OutcomeRule):
    """CONN-1 (task 011c): one designator must mean exactly one part per board.

    Two kinds of repeat are defects:

    * **twice on one page** — two parts answer to one name inside one netlist.
      ``model.duplicate_designators``.
    * **once on each of two pages of one board** — one design drawn across
      sheets, so the name still resolves to two parts in one netlist.
      ``model.cross_page_designators``.

    Without per-placement facts both remain ERROR. The original A1 project-wide
    ruling is narrowed by 553: only the cross-board defect class is retired, not
    either same-board class. When the parser supplies
    ``duplicate_placement_flags`` for a repeated name, the rule reads each
    copy's own ``Add into BOM`` / ``Convert to PCB`` declaration instead of
    treating every repeated name as an assembly clash: all copies explicitly
    unmounted is INFO (parked/drawing-only copies), a mix is WARN, and fitted or
    undeclared copies keep the legacy ERROR. An empty or absent flags map, a
    short list, or a name with no list is the unchanged legacy path.

    **A name on another board is not a defect (553).** Each board numbers its
    own parts. ``model.cross_board_designators`` and
    ``ProjectModel.multi_board_designators()`` stay exactly as the parser records
    them, so board-aware BOMs, reports and edit plans can still resolve project-
    scoped ambiguity. 岳 ruled on 2026-11-19 that sharing a name across boards is
    normal; those facts no longer produce findings.

    **Unresolved duplicate placements (049/105).** The model keeps the first
    placement deterministically, leaves later copies out of net membership and
    records the resulting uncertainty. This fallback does not apply to 552's
    multi-unit parts: a shared non-empty Unique ID and Device plus distinct
    partIds prove one physical part, whose units all contribute their own pins
    and nets instead of being duplicates.
    """

    id = "conn-duplicate-designators"
    title = "Designators must be unique on each board"
    level = LEVEL
    source = "house rule; the parser records the clashes (011c sec.3.2, 040 §WI-3)"

    @staticmethod
    def _placements_for(
        model: DesignModel, designator: str
    ) -> list[dict[str, object]] | None:
        """Per-placement facts for one repeated name, or ``None`` for legacy."""
        flags_map = getattr(model, "duplicate_placement_flags", None)
        if not isinstance(flags_map, dict) or not flags_map:
            return None
        placements = flags_map.get(designator)
        if not isinstance(placements, list) or len(placements) < 2:
            return None
        if not all(isinstance(item, dict) for item in placements):
            return None
        return placements

    @staticmethod
    def _explicitly_unmounted(placement: dict[str, object]) -> bool:
        """A declared non-BOM/non-PCB copy, unless BOM says it is fitted.

        ``Add into BOM=yes`` together with ``Convert to PCB=no`` is a
        contradictory flag pair: it is conservatively not treated as an
        explicitly unmounted copy, so it cannot quietly drop the ERROR to INFO.
        """
        has_bom = bool(placement.get("has_add_into_bom"))
        has_pcb = bool(placement.get("has_convert_to_pcb"))
        bom = placement.get("add_into_bom")
        pcb = placement.get("convert_to_pcb")
        bom_neg = has_bom and _flag_negative(bom)
        pcb_neg = has_pcb and _flag_negative(pcb)
        bom_pos = has_bom and _flag_positive(bom)
        return (bom_neg or pcb_neg) and not bom_pos

    @staticmethod
    def _flag_text(
        placement: dict[str, object], has_key: str, value_key: str
    ) -> str:
        if not placement.get(has_key):
            return "<not declared>"
        return repr(placement.get(value_key))

    def _placement_evidence(
        self, designator: str, placements: list[dict[str, object]]
    ) -> list[str]:
        total = len(placements)
        evidence: list[str] = []
        for index, placement in enumerate(placements, start=1):
            page = placement.get("page")
            where = str(page) if page not in (None, "") else "<page unknown>"
            evidence.append(
                f"{designator} placement {index}/{total} on page {where}: "
                "Add into BOM="
                + self._flag_text(placement, "has_add_into_bom", "add_into_bom")
                + ", Convert to PCB="
                + self._flag_text(
                    placement, "has_convert_to_pcb", "convert_to_pcb"
                )
            )
        return evidence

    def _flagged_row(
        self,
        designator: str,
        placements: list[dict[str, object]],
        *,
        legacy_message: str,
        legacy_evidence: list[str],
    ) -> tuple[Outcome, str]:
        total = len(placements)
        unmounted = sum(
            1 for placement in placements if self._explicitly_unmounted(placement)
        )
        if unmounted == total:
            message = (
                f"{designator} has {total} placements and all of them explicitly "
                "declare not in the BOM or not converted to PCB (parked / "
                "non-mounted copies on the drawing); this is not a board-assembly "
                "clash. The repeated designator is still a drawing and netlist-"
                "reading issue: the parser keeps only the first placement in "
                "net.pins and records the later copies' nets in unproven_nets, "
                "so net membership is not fully proven."
            )
            evidence = self._placement_evidence(designator, placements)
            return (
                Outcome(
                    rule_id=self.id,
                    state="VIOLATION",
                    subject=designator,
                    message=message,
                    evidence=evidence,
                ),
                "INFO",
            )
        if unmounted:
            message = (
                f"{designator} has {total} placements and {unmounted} of {total} "
                "explicitly declare not in the BOM or not converted to PCB "
                "(non-mounted / parked copies), while the remaining placements do "
                "not; suspected mixed old or mutually exclusive symbols, or "
                "inconsistent BOM flags. Check each copy's value and nets and "
                "confirm Add into BOM. The parser keeps only the first placement "
                "in net.pins and records the later copies' nets in unproven_nets, "
                "so net membership is not fully proven."
            )
            evidence = self._placement_evidence(designator, placements)
            return (
                Outcome(
                    rule_id=self.id,
                    state="VIOLATION",
                    subject=designator,
                    message=message,
                    evidence=evidence,
                ),
                "WARN",
            )
        return (
            Outcome(
                rule_id=self.id,
                state="VIOLATION",
                subject=designator,
                message=legacy_message,
                evidence=list(legacy_evidence),
            ),
            "ERROR",
        )

    def outcomes(self, model: DesignModel) -> list[Outcome]:
        return [outcome for outcome, _severity in self._rows(model)]

    def check(self, model: DesignModel) -> list[Finding]:
        findings: list[Finding] = []
        for outcome, severity in self._rows(model):
            # The severity hint is the row's kind marker (same idiom as
            # RcCutoff): None means "this row is not a report" -- the clean
            # board's single OK row.
            if severity is None:
                continue
            findings.append(self.finding_from_row(outcome, severity))
        return findings

    def _rows(self, model: DesignModel) -> list[tuple[Outcome, str | None]]:
        rows: list[tuple[Outcome, str | None]] = []
        for designator in model.duplicate_designators:
            legacy_message = (
                f"{designator} is used by more than one placed part on "
                "one page; the model kept the first placement"
            )
            legacy_evidence = [f"duplicate designator {designator}"]
            placements = self._placements_for(model, designator)
            if placements is None:
                rows.append((
                    Outcome(
                        rule_id=self.id,
                        state="VIOLATION",
                        subject=designator,
                        message=legacy_message,
                        evidence=legacy_evidence,
                    ),
                    "ERROR",
                ))
            else:
                rows.append(self._flagged_row(
                    designator,
                    placements,
                    legacy_message=legacy_message,
                    legacy_evidence=legacy_evidence,
                ))
        for designator, pages in sorted(model.cross_page_designators.items()):
            # An empty page list is what a consumer states when it knows a name
            # is on more than one page but cannot name them (the per-page tier
            # merging hand-built models). Say that, rather than "0 pages".
            where = "、".join(page[:8] for page in pages)
            if pages:
                message = (
                    f"{designator} is placed once on each of {len(pages)} pages "
                    f"of one board ({where}); one netlist holds the name twice, "
                    "so the model kept the first placement"
                )
                evidence = [
                    f"designator {designator} on {len(pages)} pages: "
                    + ", ".join(pages)
                ]
            else:
                message = (
                    f"{designator} is placed on more than one page of one board "
                    "(page ids unavailable in this reading); one netlist holds "
                    "the name twice"
                )
                evidence = [f"designator {designator} on more than one page"]
            placements = self._placements_for(model, designator)
            if placements is None:
                rows.append((
                    Outcome(
                        rule_id=self.id,
                        state="VIOLATION",
                        subject=designator,
                        message=message,
                        evidence=evidence,
                    ),
                    "ERROR",
                ))
            else:
                rows.append(self._flagged_row(
                    designator,
                    placements,
                    legacy_message=message,
                    legacy_evidence=evidence,
                ))
        # 553: `cross_board_designators` is deliberately not read here. It is a
        # project fact (``ProjectModel.multi_board_designators()``), not a repeat
        # inside any one netlist -- see the class docstring.
        if not rows:
            rows.append((
                Outcome(
                    rule_id=self.id,
                    state="OK",
                    subject="designator uniqueness",
                    message=(
                        f"all {len(model.components)} designators are unique "
                        "on this board"
                    ),
                ),
                None,
            ))
        return rows


class CrystalLoadCaps(OutcomeRule):
    """Check each crystal's signal nets for a capacitor to ground.

    The ground test uses the pin's net name. Grounded case pads on four-pad
    crystals are skipped. Unknown signal-net membership cannot prove a load
    present or absent. An independent defect on a proven net still warrants
    a warning for that net.
    """

    id = "xtal-load-caps"
    title = "Crystal pins should each see a load capacitor to ground"
    level = LEVEL
    source = ""

    crystal_prefixes = ("X", "Y")
    capacitor_prefix = "C"
    frequency_pattern = re.compile(r"(mhz|khz)", re.IGNORECASE)

    def _is_crystal(self, comp: Component) -> bool:
        if comp.designator[:1] in self.crystal_prefixes:
            return True
        return bool(self.frequency_pattern.search(comp.value or ""))

    _WARN_MESSAGE = (
        "{designator}: no grounded capacitor found on net(s) {nets}. "
        "Heuristic limits: crystals are detected by X/Y designator or a "
        "MHz/KHz value string; any C-prefixed part counts as a capacitor and "
        "its value is not checked."
    )

    def _grounded_caps(self, model: DesignModel, net_name: str) -> list[str]:
        """Name both ends of each load once, in designator order."""
        net = model.nets.get(net_name)
        if net is None:
            return []
        evidence: list[str] = []
        for ref in sorted({ref for ref, _ in net.pins if ref.startswith(self.capacitor_prefix)}):
            cap = model.components.get(ref)
            if cap is None:
                continue
            signal = [pin for pin in cap.pins if pin.net == net_name]
            ground = [pin for pin in cap.pins if is_ground_net(pin.net)]
            if signal and ground:
                evidence.extend(f"{ref} pin{pin.number} @ {pin.net}" for pin in signal + ground)
        return evidence

    def outcomes(self, model: DesignModel) -> list[Outcome]:
        return [self._row(model, comp) for comp in model.components.values()
                if self._is_crystal(comp)]

    def check(self, model: DesignModel) -> list[Finding]:
        # The existing WARN has a null target. Preserve its triage identity
        # and pin evidence while exposing the subject through outcomes().
        return [
            Finding(rule_id=self.id, severity="WARN", level=self.level,
                    message=row.message, evidence=list(row.evidence))
            for row in self.outcomes(model) if row.state == "VIOLATION"
        ]

    def _row(self, model: DesignModel, comp: Component) -> Outcome:
        ref = comp.designator
        names = sorted({pin.net for pin in comp.pins if pin.net and not is_ground_net(pin.net)})
        refused = unproven_nets(model, names)
        refused_names = {name for name, _ in refused}
        loads = {name: self._grounded_caps(model, name) for name in names
                 if name not in refused_names}
        missing = [name for name, pins in loads.items() if not pins]
        evidence = _pin_net_evidence(comp)
        if missing:
            return Outcome(
                self.id, "VIOLATION", ref,
                message=self._WARN_MESSAGE.format(designator=ref, nets=", ".join(missing)),
                evidence=evidence,
            )
        if refused:
            return unproven_outcome(
                self.id, ref, refused, what="whether a grounded load capacitor sits on it",
                evidence=evidence,
            )
        unconnected = [pin.number for pin in comp.pins if not pin.net]
        if not names or unconnected:
            if not comp.pins:
                fact = f"pin membership for {ref} in this reading"
            elif unconnected:
                fact = f"net membership for {ref} pin(s) {', '.join(unconnected)} in this reading"
            else:
                fact = f"a non-ground pin net for {ref} in this reading"
            return Outcome(
                self.id, "UNKNOWN", ref, missing_fact=fact, evidence=evidence,
                message=f"{ref}: cannot establish load capacitors without {fact}",
            )
        for pins in loads.values():
            evidence.extend(pins)
        return Outcome(
            self.id, "OK", ref, evidence=evidence,
            message=f"{ref}: grounded load capacitor found on net(s) {', '.join(names)}",
        )


class ShuntSenseLink(Rule):
    """Milliohm shunt resistors should connect to an IC's sense pins.

    Smoke check only: passes if *some* IC-classified component has pins on both
    terminal nets of the shunt. Series resistors / filter networks between
    shunt and IC are invisible at L1 and produce an INFO, not a WARN.

    **Both halves are the shared part-kind reading** (190): the shunt is a part
    :func:`boardwise.core.partkind.classify_part` calls a resistor, and the IC is
    one it calls an IC — not an ``R``/``U`` designator letter. The ohms test
    below is a different question and stays here: whether a *resistor* is a
    milliohm **shunt** is what its value says.

    The 50 mΩ ceiling names the *differential* shunt domain, and its distance
    from ``path-sampling-bias``'s 0.5 Ω (176) is a boundary between two
    questions, not a hole: a milliohm shunt in a high-current path is read by
    a sense amplifier across both terminals — the architecture the
    both-terminal-nets check above smokes for — while a larger series resistor
    (ROBOT's 100 mΩ phase shunts are the measured case) is read single-ended
    into an ADC pin, which is ``path-sampling-bias``'s territory, and that
    rule does file those. Raising this ceiling to meet that one would sweep
    every low-value series resistor into a differential question it is not
    asking, as INFO noise.
    """

    id = "shunt-sense-link"
    title = "Shunt resistors should reach a current-sense input on an IC"
    level = LEVEL
    source = ""

    #: Upper bound for "milliohm-level" shunts, in milliohms.
    max_shunt_milliohms = 50.0

    def _is_shunt(self, comp: Component) -> bool:
        if classify_part(comp).kind != KIND_RESISTOR:
            return False
        ohms = parse_resistance_ohms(comp.value or "")
        if ohms is None or ohms <= 0:  # 0Ω jumpers are not sense shunts
            return False
        return ohms * 1000.0 <= self.max_shunt_milliohms

    def check(self, model: DesignModel) -> list[Finding]:
        findings: list[Finding] = []
        ics = [
            comp
            for comp in model.components.values()
            if classify_part(comp).kind == KIND_IC
        ]
        for comp in model.components.values():
            if not self._is_shunt(comp):
                continue
            terminals = sorted(
                {pin.net for pin in comp.pins if pin.net is not None}
            )
            if len(terminals) != 2:
                continue
            linked = any(
                all(
                    any(pin.net == net for pin in ic.pins)
                    for net in terminals
                )
                for ic in ics
            )
            if not linked:
                findings.append(
                    Finding(
                        rule_id=self.id,
                        severity="INFO",
                        level=self.level,
                        message=(
                            f"{comp.designator} ({comp.value}): no IC has pins on "
                            f"**both** of its terminal nets {terminals[0]} / "
                            f"{terminals[1]} — an IC pin on one end alone is not "
                            "the sense link this rule smokes for. L1 capability "
                            "boundary: the link may run through series resistors "
                            "or a filter network, which a connectivity-only check "
                            "cannot see."
                        ),
                        evidence=_pin_net_evidence(comp),
                    )
                )
        return findings


#: Pin names an optocoupler's input LED anode may carry, after normalisation
#: (uppercase, letters and digits only).
_OPTO_ANODE_NAMES = frozenset({"AN", "ANODE", "A"})
_OPTO_CATHODE_NAMES = frozenset({"CAT", "CATHODE", "K"})
_OPTO_EMITTER_NAMES = frozenset({"EM", "EMITTER", "E"})
_OPTO_COLLECTOR_NAMES = frozenset({"COL", "COLLECTOR", "C"})

#: Four-pin transistor-output optocoupler families read from a part's own
#: identity strings. Each pattern is anchored on the left (a prefix letter
#: cannot turn another part into a match) and refuses an immediately following
#: digit (a longer number such as ``PC8170`` is not ``PC817``); a letter suffix
#: such as ``PC817X2NIP0F`` is accepted. Families with different pin logic
#: (triac drivers, logic-output parts) are deliberately not in this list.
_OPTO_FAMILY_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"(?<![A-Z0-9])PC[- ]?817(?!\d)",
        r"(?<![A-Z0-9])LTV[- ]?817(?!\d)",
        r"(?<![A-Z0-9])EL[- ]?817(?!\d)",
        r"(?<![A-Z0-9])TLP(?:181|291)(?!\d)",
        r"(?<![A-Z0-9])PS2501(?!\d)",
        r"(?<![A-Z0-9])CNY[- ]?17(?!\d)",
        r"(?<![A-Z0-9])4N(?:25|26|28|35|37)(?!\d)",
    )
)


class OptocouplerSharedReturn(Rule):
    """A 4-pin optocoupler's LED cathode and transistor emitter must not share a return.

    Pins 1/2 of a transistor-output optocoupler are the input LED's anode and
    cathode; pins 3/4 are the output phototransistor's emitter and collector.
    Wiring the LED cathode to the phototransistor emitter puts a DC conductor
    across the isolation barrier and defeats the part's purpose. The rule judges
    that pin/net topology in two shapes, with one ERROR per part for each:

    * direct common net -- cathode and emitter sit on the same non-empty net
      (whatever its name; no ground-name whitelist is involved);
    * explicit conductive tie -- cathode and emitter sit on two different nets
      that are joined by a chain of two-terminal conductive tie parts: a part
      whose value parses as zero ohms (``0R``/``0``/``0Ω``/``0 ohm``), or a
      part whose own value/MPN/device name says net-tie, solder jumper or
      jumper. The tie graph is walked breadth-first with parts in designator
      order. Ordinary non-zero resistors and unnamed parts are not ties.

    **Recognition needs no shelf or datasheet.** A part qualifies either by a
    known 4-pin transistor-output optocoupler family in its MPN, value or
    property names, or by pin names that unambiguously spell out all four
    roles (anode, cathode, emitter, collector) on four different pins.
    Cathode/emitter pin roles come from those explicit pin-name sets first;
    only when that is not decisive and the family matched may the standard
    pins 2/3 be used, and only if their names do not contradict that reading.
    A part whose pins cannot be resolved is skipped rather than guessed.

    **Non-isolated applications are exempt only explicitly.** The instance
    property ``Boardwise.Isolation`` is read from the component itself; no
    other Boardwise property changes the verdict. Absent declaration and the
    exact string ``'isolated'`` keep the isolation-safe ERROR. Only the exact
    plain string ``'non-isolated'`` on a recognised optocoupler replaces that
    part's ERROR with one INFO waiver record (``nothing is waived`` when the
    topology is clean). Any other value -- empty/whitespace, bool, number,
    NULL, list, dict, wrong case/spacing -- is rejected as invalid, disclosed
    as WARN, and never exempts. A declaration on a part that is not a
    recognised optocoupler is an invalid target, disclosed as WARN, and waives
    nothing. ``check`` holds no per-run state, so the shared BUILTIN_RULES
    instance cannot leak a waiver or a warning from one board into the next.

    The rule states no repair direction: which side should move to another
    return net is a design decision, so ``expected_before`` and
    ``suggested_after`` stay empty.
    """

    id = "conn-optocoupler-shared-return"
    title = "Optocoupler LED cathode and transistor emitter share a net"
    level = LEVEL
    source = (
        "Optocoupler package pin convention: pin 1/2 are the input LED "
        "anode/cathode and pin 3/4 the output phototransistor emitter/collector. "
        "A direct net, or a chain of explicit conductive tie parts, between "
        "the LED cathode and the phototransistor emitter conducts across the "
        "isolation barrier. Pure pin/net topology; no shelf or datasheet facts "
        "are read. Explicit Boardwise.Isolation='non-isolated' is the only waiver."
    )

    _ISOLATION_PROPERTY = "Boardwise.Isolation"
    _NON_ISOLATED = "non-isolated"
    _ISOLATED = "isolated"
    _TIE_IDENTITY_MARKERS = ("NETTIE", "SOLDERJUMPER", "JUMPER")

    @staticmethod
    def _role_name(name: str) -> str:
        return re.sub(r"[^A-Z0-9]", "", (name or "").upper())

    @classmethod
    def _unique_named_pin(cls, pins: list, names: frozenset[str]):
        matched = [pin for pin in pins if cls._role_name(pin.name) in names]
        return matched[0] if len(matched) == 1 else None

    @staticmethod
    def _family_matches(comp: Component) -> bool:
        props = comp.props or {}
        identities = (
            comp.mpn,
            comp.value,
            props.get("device_name", ""),
            props.get("LCSC Part Name", ""),
        )
        return any(
            pattern.search(str(identity or "").upper())
            for identity in identities
            for pattern in _OPTO_FAMILY_PATTERNS
        )

    def _roles(self, comp: Component):
        pins = list(comp.pins)
        anode = self._unique_named_pin(pins, _OPTO_ANODE_NAMES)
        cathode = self._unique_named_pin(pins, _OPTO_CATHODE_NAMES)
        emitter = self._unique_named_pin(pins, _OPTO_EMITTER_NAMES)
        collector = self._unique_named_pin(pins, _OPTO_COLLECTOR_NAMES)
        named = (anode, cathode, emitter, collector)
        four_named = all(pin is not None for pin in named) and len(
            {id(pin) for pin in named}
        ) == 4
        family = self._family_matches(comp)
        if not (family or four_named):
            return None
        # 1. Explicit cathode/emitter names win whenever they are unambiguous.
        if cathode is not None and emitter is not None and cathode is not emitter:
            return anode, cathode, emitter, collector
        if not family:
            return None
        # 2. Standard pins 2/3, only for a matched family and only when neither
        #    name contradicts the roles those numbers would receive.
        pin2 = [pin for pin in pins if pin.number == "2"]
        pin3 = [pin for pin in pins if pin.number == "3"]
        if len(pin2) != 1 or len(pin3) != 1 or pin2[0] is pin3[0]:
            return None
        name2 = self._role_name(pin2[0].name)
        name3 = self._role_name(pin3[0].name)
        if (
            name2 in _OPTO_ANODE_NAMES
            or name2 in _OPTO_EMITTER_NAMES
            or name2 in _OPTO_COLLECTOR_NAMES
        ):
            return None
        if (
            name3 in _OPTO_ANODE_NAMES
            or name3 in _OPTO_CATHODE_NAMES
            or name3 in _OPTO_COLLECTOR_NAMES
        ):
            return None
        return anode, pin2[0], pin3[0], collector

    @staticmethod
    def _connected_net(pin) -> str | None:
        net = pin.net
        if not isinstance(net, str):
            return None
        label = net.strip()
        if not label or label.upper() in {"NC", "N/C"}:
            return None
        return net

    @staticmethod
    def _reads_zero_ohms(value: str) -> bool:
        """True for the shared grammar's zero reading and its decimal-zero forms.

        ``parse_resistance_ohms`` already reads ``0``, ``0R``, ``0Ω`` and
        ``0 ohm``. A decimal zero mantissa in front of R/ohm (for example
        ``0.0R``, which a schematic value field can carry) is not in that
        board grammar, so accept it here only when every mantissa digit is zero;
        ``0.1R`` stays a non-zero resistor. No non-zero value matches.
        """
        ohms = parse_resistance_ohms(value)
        if isinstance(ohms, (int, float)):
            return ohms == 0.0
        return re.fullmatch(r"(?i)0(?:\.0+)?\s*(?:r|ohms?|Ω)", value.strip()) is not None

    @classmethod
    def _explicit_tie(cls, comp: Component):
        """Return ``(pin_a, pin_b, net_a, net_b)`` for a conductive tie part.

        A tie is a part with exactly two connected pins on two different nets
        whose own value reads as zero ohms through the shared resistance
        grammar, or whose value/MPN/device identity names a net-tie, solder
        jumper or jumper. Pin order stays the component's own pin order so
        the evidence reads the same whichever direction a path is walked.
        """
        connected = []
        for pin in comp.pins:
            net = cls._connected_net(pin)
            if net is not None:
                connected.append((pin, net))
        if len(connected) != 2 or connected[0][1] == connected[1][1]:
            return None
        value = comp.value if isinstance(comp.value, str) else ""
        zero_ohm = cls._reads_zero_ohms(value)
        named_tie = False
        if not zero_ohm:
            props = comp.props if isinstance(comp.props, dict) else {}
            identities = (
                value,
                comp.mpn,
                props.get("device_name", ""),
                props.get("LCSC Part Name", ""),
            )
            for identity in identities:
                token = re.sub(r"[^A-Z0-9]", "", str(identity or "").upper())
                if any(marker in token for marker in cls._TIE_IDENTITY_MARKERS):
                    named_tie = True
                    break
        if not (zero_ohm or named_tie):
            return None
        first_pin, first_net = connected[0]
        second_pin, second_net = connected[1]
        return first_pin, second_pin, first_net, second_net

    @classmethod
    def _tie_adjacency(cls, model: DesignModel):
        """Undirected tie graph, keyed by net; adjacency follows designators."""
        adjacency: dict[str, list] = {}
        for comp in sorted(model.components.values(), key=lambda item: item.designator):
            tie = cls._explicit_tie(comp)
            if tie is None:
                continue
            pin_a, pin_b, net_a, net_b = tie
            edge = (comp, pin_a, pin_b, net_a, net_b)
            adjacency.setdefault(net_a, []).append((net_b, edge))
            adjacency.setdefault(net_b, []).append((net_a, edge))
        return adjacency

    @staticmethod
    def _tie_path(adjacency, start: str, goal: str):
        """Shortest tie chain from ``start`` to ``goal``, or None.

        Breadth-first search over nets; both the starting order and every
        adjacency list are in designator order, so the chosen shortest chain
        and its evidence are deterministic when several paths exist.
        """
        queue = [start]
        parents: dict[str, tuple[str, tuple] | None] = {start: None}
        index = 0
        while index < len(queue):
            net = queue[index]
            index += 1
            for neighbour, edge in adjacency.get(net, ()):
                if neighbour in parents:
                    continue
                parents[neighbour] = (net, edge)
                if neighbour == goal:
                    path = []
                    cursor = goal
                    while parents[cursor] is not None:
                        prior, step = parents[cursor]
                        path.append(step)
                        cursor = prior
                    path.reverse()
                    return path
                queue.append(neighbour)
        return None

    @staticmethod
    def _tie_evidence(edge) -> str:
        comp, pin_a, pin_b, net_a, net_b = edge
        return (
            f"{comp.designator} ({comp.value}) pin{pin_a.number} @ {net_a} "
            f"<-> pin{pin_b.number} @ {net_b} (explicit conductive tie)"
        )

    @classmethod
    def _invalid_note(cls, comp: Component, value: object) -> str:
        return (
            f"{comp.designator} {cls._ISOLATION_PROPERTY} = {value!r} "
            f"({type(value).__name__}) — rejected invalid declaration; "
            "expected exactly 'non-isolated' or 'isolated' as a plain string"
        )

    def check(self, model: DesignModel) -> list[Finding]:
        findings: list[Finding] = []
        adjacency = self._tie_adjacency(model)
        for comp in sorted(model.components.values(), key=lambda item: item.designator):
            props = comp.props if isinstance(comp.props, dict) else {}
            declared = self._ISOLATION_PROPERTY in props
            value = props.get(self._ISOLATION_PROPERTY) if declared else None
            roles = self._roles(comp)
            if roles is None:
                if declared:
                    findings.append(
                        Finding(
                            rule_id=self.id,
                            severity="WARN",
                            level=self.level,
                            message=(
                                f"{comp.designator}: {self._ISOLATION_PROPERTY} "
                                f"declaration is an invalid target: {comp.designator} "
                                "is not a recognised 4-pin optocoupler for this rule, "
                                "so the declaration waives nothing."
                            ),
                            evidence=[
                                f"{comp.designator} {self._ISOLATION_PROPERTY} = {value!r} "
                                f"({type(value).__name__}) — invalid target: not a recognised "
                                "4-pin optocoupler; waives nothing"
                            ],
                            target=FindingTarget(component_ref=comp.designator),
                        )
                    )
                continue

            _, cathode, emitter, _ = roles
            waiver = False
            invalid = False
            if declared:
                if isinstance(value, str) and value == self._NON_ISOLATED:
                    waiver = True
                elif isinstance(value, str) and value == self._ISOLATED:
                    pass
                else:
                    invalid = True

            cathode_net = self._connected_net(cathode)
            emitter_net = self._connected_net(emitter)
            direct = False
            tie_path = None
            if cathode_net is not None and emitter_net is not None:
                if cathode_net == emitter_net:
                    direct = True
                else:
                    tie_path = self._tie_path(adjacency, cathode_net, emitter_net)
            pin_evidence = []
            if cathode_net is not None:
                pin_evidence.append(
                    f"{comp.designator} pin{cathode.number} ({cathode.name}) @ {cathode_net}"
                )
            if emitter_net is not None:
                pin_evidence.append(
                    f"{comp.designator} pin{emitter.number} ({emitter.name}) @ {emitter_net}"
                )
            tie_evidence = [self._tie_evidence(edge) for edge in (tie_path or [])]
            tie_refs = ", ".join(str(edge[0].designator) for edge in (tie_path or []))

            if waiver:
                declaration_line = (
                    f"{comp.designator} {self._ISOLATION_PROPERTY} = {value!r} "
                    "(declared non-isolated application)"
                )
                if direct:
                    message = (
                        f"{comp.designator}: optocoupler LED cathode "
                        f"pin{cathode.number} ({cathode.name}) and phototransistor "
                        f"emitter pin{emitter.number} ({emitter.name}) share net "
                        f"'{cathode.net}'. WAIVED by explicit {self._ISOLATION_PROPERTY} "
                        "= 'non-isolated' declaration: the design declares a "
                        "non-isolated application, so this common return is recorded "
                        "here instead of reported as an isolation ERROR."
                    )
                    evidence = [declaration_line, *pin_evidence]
                    target = FindingTarget(
                        component_ref=comp.designator,
                        pin_refs=[cathode.number, emitter.number],
                        net_refs=[cathode_net],
                    )
                elif tie_path:
                    message = (
                        f"{comp.designator}: optocoupler LED cathode "
                        f"pin{cathode.number} ({cathode.name}) on net '{cathode_net}' and "
                        f"phototransistor emitter pin{emitter.number} ({emitter.name}) on "
                        f"net '{emitter_net}' are joined through explicit conductive tie "
                        f"{tie_refs}. WAIVED by explicit {self._ISOLATION_PROPERTY} = "
                        "'non-isolated' declaration: the design declares a non-isolated "
                        "application, so this common return is recorded here instead of "
                        "reported as an isolation ERROR."
                    )
                    evidence = [declaration_line, *pin_evidence, *tie_evidence]
                    target = FindingTarget(
                        component_ref=comp.designator,
                        pin_refs=[cathode.number, emitter.number],
                        net_refs=[cathode_net, emitter_net],
                    )
                else:
                    message = (
                        f"{comp.designator}: explicit {self._ISOLATION_PROPERTY} = "
                        "'non-isolated' declaration recorded; the optocoupler returns do "
                        "not share a net or an explicit conductive tie, so nothing is "
                        "waived by this rule."
                    )
                    evidence = [declaration_line, *pin_evidence]
                    target = FindingTarget(
                        component_ref=comp.designator,
                        pin_refs=[cathode.number, emitter.number],
                        net_refs=[n for n in (cathode_net, emitter_net) if n is not None],
                    )
                findings.append(
                    Finding(
                        rule_id=self.id,
                        severity="INFO",
                        level=self.level,
                        message=message,
                        evidence=evidence,
                        target=target,
                    )
                )
                continue

            if direct:
                evidence = [
                    f"{comp.designator} pin{cathode.number} ({cathode.name}) @ {cathode.net}",
                    f"{comp.designator} pin{emitter.number} ({emitter.name}) @ {emitter.net}",
                ]
                if invalid:
                    evidence.append(self._invalid_note(comp, value))
                findings.append(
                    Finding(
                        rule_id=self.id,
                        severity="ERROR",
                        level=self.level,
                        message=(
                            f"{comp.designator}: optocoupler LED cathode "
                            f"pin{cathode.number} ({cathode.name}) and phototransistor "
                            f"emitter pin{emitter.number} ({emitter.name}) share net "
                            f"'{cathode.net}'. That net is a direct conductor between "
                            "the LED-side and transistor-side reference returns, "
                            "bridging the optocoupler isolation barrier. This is a "
                            "pure pin/net topology judgement: no shelf entry or "
                            "datasheet is read, and no repair direction is assumed."
                        ),
                        evidence=evidence,
                        target=FindingTarget(
                            component_ref=comp.designator,
                            pin_refs=[cathode.number, emitter.number],
                            net_refs=[cathode.net],
                        ),
                    )
                )
            elif tie_path:
                evidence = [*pin_evidence, *tie_evidence]
                if invalid:
                    evidence.append(self._invalid_note(comp, value))
                findings.append(
                    Finding(
                        rule_id=self.id,
                        severity="ERROR",
                        level=self.level,
                        message=(
                            f"{comp.designator}: optocoupler LED cathode "
                            f"pin{cathode.number} ({cathode.name}) on net '{cathode_net}' "
                            f"and phototransistor emitter pin{emitter.number} "
                            f"({emitter.name}) on net '{emitter_net}' are joined through "
                            f"explicit conductive tie {tie_refs}. That path is a direct "
                            "conductor between the LED-side and transistor-side reference "
                            "returns, bridging the optocoupler isolation barrier. This is "
                            "a pure pin/net topology judgement: no shelf entry or datasheet "
                            "is read, and no repair direction is assumed."
                        ),
                        evidence=evidence,
                        target=FindingTarget(
                            component_ref=comp.designator,
                            pin_refs=[cathode.number, emitter.number],
                            net_refs=[cathode_net, emitter_net],
                        ),
                    )
                )

            if invalid:
                findings.append(
                    Finding(
                        rule_id=self.id,
                        severity="WARN",
                        level=self.level,
                        message=(
                            f"{comp.designator}: {self._ISOLATION_PROPERTY} declaration "
                            f"{value!r} is invalid and rejected; it is NOT an exemption. "
                            "Use exactly 'non-isolated' for a declared non-isolated "
                            "application (or 'isolated'); the optocoupler isolation check "
                            "remains in force."
                        ),
                        evidence=[self._invalid_note(comp, value)],
                        target=FindingTarget(component_ref=comp.designator),
                    )
                )
        return findings
