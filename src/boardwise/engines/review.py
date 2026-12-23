"""Review engine: run all built-in rules over a model and render reports."""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from typing import Any

from ..core.designintent import IntentSource
from ..core.model import (
    TRUNCATED_BY_BLOCK_PORT,
    TRUNCATED_BY_CROSS_PAGE_DESIGNATOR,
    TRUNCATED_BY_DESIGNATOR,
    WELDED_BY_NAME,
    DesignModel,
    ProjectModel,
)
from ..core.parts import DESIGNATOR_CATEGORIES
from ..rules.archclosure import (
    ArchRailVoltageClash,
    ArchSenseBiasClosure,
    NrstClosure,
    OpenDrainPullup,
)
from ..rules.base import SEVERITY_ORDER, Finding, Rule
from ..rules.connectivity import (
    CrystalLoadCaps,
    DuplicateDesignators,
    OptocouplerSharedReturn,
    ShuntSenseLink,
)
from ..rules.decap import DecapRequiredCaps
from ..rules.facts import (
    DomainVsRange,
    LdoDropout,
    LibraryPinConsistency,
    NcAndMustConnect,
    SupplyOnKnownDomain,
    UsbCcPulldown,
)
from ..rules.params import (
    DividerOutput,
    LedCurrent,
    RcCutoff,
    ValueMpnMatch,
)
from ..rules.paramspec import LdoFixedOutput, TvsStandoffRail
from ..rules.railratings import CapVoltageRating, LdoDissipation
from ..rules.sensebias import SamplingBias
# 041 S1 §3.2: the cross-board disclosure's one renderer lives in `checkup` (both
# reports print the same section; the checkup module already owns the report-level
# renderers and imports nothing from here, so this edge is one way).
from .checkup import render_cross_board_nets_markdown
from .powerreview import render_power_paths

#: Every rule applied by :func:`run_review`, in execution order. The 011c
#: facts rules sit after the L1 heuristics: they are slower (library loads)
#: and their subjects overlap the L1 IC scan. The 011d batch follows them.
#:
#: ``decoupling-per-ic`` is **retired here** (task 015 sec.2; oracle ruling
#: 011f B2 "L1 heuristic limitation, retire in M2"). The class and its tests
#: stay in ``rules/connectivity.py`` -- retirement is not deletion, and the
#: rule must stay runnable for review: re-add it to this list and
#: ``test_011d_rules.py::test_decoupling_per_ic_is_retired_from_the_builtin_rules``
#: goes red.
BUILTIN_RULES: list[Rule] = [
    CrystalLoadCaps(),
    ShuntSenseLink(),
    # 176 (issue #76, 岳 2026-10-12): the same subject as `shunt-sense-link`
    # one question further on — "does the node that shunt feeds carry a bias".
    # It sits beside its sibling because they read the same parts the same way.
    SamplingBias(),
    DuplicateDesignators(),
    NcAndMustConnect(),
    LibraryPinConsistency(),
    SupplyOnKnownDomain(),
    DomainVsRange(),
    LdoDropout(),
    DecapRequiredCaps(),
    LedCurrent(),
    DividerOutput(),
    RcCutoff(),
    ValueMpnMatch(),
    UsbCcPulldown(),
    CapVoltageRating(),
    LdoDissipation(),
    ArchRailVoltageClash(),
    OpenDrainPullup(),
    NrstClosure(),
    ArchSenseBiasClosure(),
    # 064 added the two selection rules: the shelf's own spec fields (a TVS's
    # stand-off voltage, a fixed LDO's output step) read as a **judgement**
    # against the rail they are used on — the specs #64 measured lying in
    # `parts.json` with nothing consuming them.
    TvsStandoffRail(),
    LdoFixedOutput(),
    OptocouplerSharedReturn(),
]

#: The rules that read a **DesignIntent** (091 A2a), by class. It is a table
#: rather than a name inside :func:`_rules_for` so that the next consumer (A3's
#: checker) joins by adding itself here and accepting the `intent=` keyword.
#:
#: 092 A2b added the two rail-rating rules: both are *driven* by the contract's
#: `requirements.rails[]` (a rail's `targetVoltage`, an output rail's
#: `continuousCurrent`), so without one they have no subject at all and file
#: nothing — which is what keeps a reading that names no intent unchanged.
#:
#: 093 A3a added two more carriers: `arch-rail-voltage-clash` is *driven* by the
#: same `requirements.rails[].targetVoltage` (and by its provenance, which now
#: decides the severity — the first time an intent moves a grade), and
#: `arch-opendrain-pullup` reads `decisions[]` for the one closure a drawing
#: cannot show (a pull-up the firmware enables). `arch-nrst-closure` is not here:
#: the shelf and the netlist are its whole subject.
#:
#: 094 A3b added `arch-sense-bias-closure`: the contract's `current-sense` /
#: `bidirectional` chains (and its new optional ``closure: "waived"`` waiver) are
#: the subject, and the drawing's own resistors are what the arithmetic is done on
#: — without a contract there is no chain to ask about.
#:
#: 064 added the two selection rules, and they are here for a **weaker** reason
#: than the first five: their subject is a part on the board, so a reading with
#: no contract still runs them — the contract only moves *which* document the
#: rail's voltage is read from (requirement first, the drawing's own inference
#: second). They are listed because they take the contract at construction for
#: the same leak reason the others do (`BUILTIN_RULES` outlives one run), not
#: because they need one to have a subject.
INTENT_RULES: tuple[type[Rule], ...] = (
    ValueMpnMatch,
    CapVoltageRating,
    LdoDissipation,
    ArchRailVoltageClash,
    OpenDrainPullup,
    ArchSenseBiasClosure,
    TvsStandoffRail,
    LdoFixedOutput,
)


def _rules_for(
    intent: IntentSource | None, strict_resistors: bool = False
) -> list[Rule]:
    """The rule list one reading runs.

    Without a contract this returns :data:`BUILTIN_RULES` **itself** — the same
    objects, in the same order, no copy — so a reading that names no intent stays
    byte-for-byte what it was before 091 A2a. With one, each rule that reads an
    intent gets a *fresh instance* carrying it: the module-level instances are
    shared by every run in the process, so setting the answer on one of them would
    leak this reading's contract into the next one (the same reason
    `LibraryPinConsistency` takes its resolver at construction).

    ``strict_resistors`` (068Q2f) is the explicit per-run opt-in for the strict
    nominal check of ordinary resistors; its default ``False`` keeps the
    no-intent list identity above and the default review byte-for-byte the same.
    When either the intent or the opt-in is named, ``ValueMpnMatch`` is a fresh
    instance carrying exactly these two values, so the choice cannot leak into
    the next reading; the module-level instance in :data:`BUILTIN_RULES` never
    takes either flag.
    """
    if intent is None and not strict_resistors:
        return BUILTIN_RULES
    rules: list[Rule] = []
    for rule in BUILTIN_RULES:
        if isinstance(rule, ValueMpnMatch):
            rules.append(
                ValueMpnMatch(intent=intent, strict_resistors=strict_resistors)
            )
        elif intent is not None and isinstance(rule, INTENT_RULES):
            rules.append(rule.__class__(intent=intent))
        else:
            rules.append(rule)
    return rules


def rules_for(
    intent: IntentSource | None, strict_resistors: bool = False
) -> list[Rule]:
    """:func:`_rules_for` under the name other layers may use.

    Issue #66 A2 needed the *same* rule list :func:`run_review` judged with, not
    a second derivation of it: counting withheld conclusions against the module
    registry misses every refusal a ``--intent`` instance filed, because those
    rules return ``[]`` with no contract. ``cli`` therefore asks for the list
    here — and it may only ask by a **public** name, because importing
    ``engines._rules_for`` across the layer boundary is exactly what
    ``tests/test_layer_rules.py`` forbids. The private name stays the internal
    spelling (it is referenced from the rules' own docstrings and from the 092
    tests); this is the same function, published.

    ``strict_resistors`` is the same optional per-run opt-in as
    :func:`_rules_for` (068Q2f); omitted or ``False`` keeps the old list.
    """
    return _rules_for(intent, strict_resistors=strict_resistors)


#: Stable, ordered reason keys of the additive unproven-truncation disclosure.
#: They are the model's own reason codes (``core.model``), not display text.
TRUNCATED_REASON_KEYS: tuple[str, ...] = (
    TRUNCATED_BY_DESIGNATOR,
    TRUNCATED_BY_CROSS_PAGE_DESIGNATOR,
    TRUNCATED_BY_BLOCK_PORT,
)
UNPROVEN_TRUNCATION_VERSION = 1


def unproven_truncation_summary(report: dict | None) -> dict[str, Any] | None:
    """Bucket ``source.unprovenNets`` by *why* a net is unproven (read-only).

    This is a disclosure, never a verdict input: it reads only the report's
    own ``source.unprovenNets`` section (``nets`` and ``reasons``) and returns
    a fresh JSON-native summary, or ``None`` when there is nothing to disclose.
    It never touches the model, the findings, ``summary``, ``completion`` or
    a rule; the original ``unprovenNets`` section stays byte-for-byte as the
    producer wrote it.

    Contract of the returned mapping (all counts are non-negative integers)::

        version            1
        totalUnproven      every unproven net name in ``nets`` ∪ ``reasons``
        truncatedTotal     sum of ``truncatedByReason`` values
        truncatedByReason  exactly the three stable keys of
                           :data:`TRUNCATED_REASON_KEYS`, zero-filled:
                           ``truncated-by-duplicate-designator`` /
                           ``truncated-by-cross-page-designator`` /
                           ``truncated-by-block-port``
        other              explicitly ``welded-by-name`` or no reason recorded
        unclassified       any other (unknown) reason code: counted in neither
                           truncation bucket; the honest fallback for a code
                           this build does not know

    Conservation is an invariant, never an estimate::

        truncatedTotal == sum(truncatedByReason.values())
        totalUnproven == truncatedTotal + other + unclassified

    Omission rule (same spirit as the optional board-endpoint section): a
    report with no ``source.unprovenNets`` section, with no names, or whose
    names are all non-truncating (``welded-by-name``/absent reason) with no
    unknown reason code gets ``None`` — callers add no key and render nothing,
    never a zero-filled placeholder.
    """
    if not isinstance(report, dict):
        return None
    source = report.get("source")
    section = source.get("unprovenNets") if isinstance(source, dict) else None
    if not isinstance(section, dict):
        return None
    nets = section.get("nets")
    reasons = section.get("reasons")
    names: set[str] = set()
    if isinstance(nets, (list, tuple)):
        names.update(name for name in nets if isinstance(name, str) and name)
    if isinstance(reasons, dict):
        names.update(name for name in reasons if isinstance(name, str) and name)
    if not names:
        return None
    reason_map = reasons if isinstance(reasons, dict) else {}
    buckets = {key: 0 for key in TRUNCATED_REASON_KEYS}
    other = 0
    unclassified = 0
    for name in sorted(names):
        reason = reason_map.get(name)
        if isinstance(reason, str) and reason in buckets:
            buckets[reason] += 1
        elif reason is None or reason == "" or reason == WELDED_BY_NAME:
            other += 1
        else:
            unclassified += 1
    truncated_total = sum(buckets.values())
    if truncated_total == 0 and unclassified == 0:
        return None
    return {
        "version": UNPROVEN_TRUNCATION_VERSION,
        "totalUnproven": len(names),
        "truncatedTotal": truncated_total,
        "truncatedByReason": buckets,
        "other": other,
        "unclassified": unclassified,
    }


#: R3 placement-level pin -> net side view (``boardwise.placementPinView/1``).
#: Facts-only disclosure: never read by any rule, verdict or gate.
PLACEMENT_PIN_VIEW_VERSION = 1
PLACEMENT_PIN_VIEW_CONTRACT = "boardwise.placementPinView/1"
PLACEMENT_PIN_VIEW_NOTE = (
    "并列事实披露：`net.pins` 仍只含首放置，相关网仍按截断判 UNKNOWN；"
    "此处列出各放置副本自身的引脚-网络归属供人工核对"
)


def _pin_view_sources(view_or_model: Any) -> list[tuple[str, Any]]:
    if isinstance(view_or_model, ProjectModel):
        return [
            (str(getattr(b.board, "uuid", "") or ""), getattr(b, "placement_pin_view", None))
            for b in view_or_model.boards
        ]
    if isinstance(view_or_model, DesignModel):
        return [("", getattr(view_or_model, "placement_pin_view", None))]
    if isinstance(view_or_model, dict):
        return [("", view_or_model)]
    return []


def placement_pin_view_summary(view_or_model: Any) -> dict[str, Any] | None:
    """Compact read-only projection of ``DesignModel.placement_pin_view`` (R3).

    Accepts a ``DesignModel``/``BoardModel``, a ``ProjectModel`` (per-board
    ``placement_pin_view`` maps summed by designator, with ``boardUuid`` kept
    on every ``pinRef``), or a raw ``placement_pin_view`` ``dict``. Returns
    ``None`` when nothing is there to disclose so callers omit the key, and
    returns a freshly built JSON-native structure that shares no mutable
    list/dict with the input. ``boardUuid`` in ``pinRef`` is ``""`` for
    ``DesignModel``/``dict`` inputs (already board-scoped) so they project
    identically, and the board uuid for ``ProjectModel`` aggregation.
    Never reads or mutates rules, ``net.pins``, ``unproven_nets`` or verdicts.
    """
    sources = _pin_view_sources(view_or_model)
    if not sources:
        return None
    grouped: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for board_uuid, view in sources:
        if not isinstance(view, dict):
            continue
        for designator, items in view.items():
            if (
                not isinstance(designator, str)
                or not isinstance(items, (list, tuple))
                or not items
            ):
                continue
            bucket = grouped.setdefault(designator, [])
            for item in items:
                if isinstance(item, dict):
                    bucket.append((board_uuid, item))

    entries: list[dict[str, Any]] = []
    total_placements = 0
    total_dropped_placements = 0
    total_pins = 0
    total_dropped_pins = 0
    for designator in sorted(grouped):
        instances = grouped[designator]
        if not instances:
            continue
        net_buckets: dict[str | None, tuple[list[dict[str, Any]], list[dict[str, Any]]]] = {}
        dropped_placements = 0
        pin_count = 0
        dropped_pin_count = 0
        for board_uuid, inst in instances:
            is_kept = bool(inst.get("inNetPins"))
            if not is_kept:
                dropped_placements += 1
            raw_key = inst.get("instanceKey")
            instance_key = "" if raw_key is None else str(raw_key)
            raw_page = inst.get("pageUuid")
            page_uuid = "" if raw_page is None else str(raw_page)
            pins = inst.get("pins")
            if not isinstance(pins, (list, tuple)):
                continue
            for pin in pins:
                if not isinstance(pin, dict):
                    continue
                raw_num = pin.get("number")
                number = "" if raw_num is None else str(raw_num)
                raw_name = pin.get("name")
                pin_name = "" if raw_name is None else str(raw_name)
                raw_net = pin.get("net")
                net_name = raw_net if isinstance(raw_net, str) and raw_net else None
                pair = net_buckets.setdefault(net_name, ([], []))
                ref = {
                    "instanceKey": instance_key,
                    "number": number,
                    "name": pin_name,
                    "pageUuid": page_uuid,
                    "boardUuid": board_uuid,
                }
                if is_kept:
                    pair[0].append(ref)
                else:
                    pair[1].append(ref)
                pin_count += 1
                if not is_kept:
                    dropped_pin_count += 1
        ordered_nets: list[str | None] = sorted(
            net for net in net_buckets if net is not None
        )
        if None in net_buckets:
            ordered_nets.append(None)
        by_net = [
            {
                "net": net,
                "keptPins": net_buckets[net][0],
                "droppedPins": net_buckets[net][1],
            }
            for net in ordered_nets
        ]
        placement_count = len(instances)
        entries.append({
            "designator": designator,
            "placementCount": placement_count,
            "droppedPlacementCount": dropped_placements,
            "totalPinCount": pin_count,
            "droppedPinCount": dropped_pin_count,
            "byNet": by_net,
        })
        total_placements += placement_count
        total_dropped_placements += dropped_placements
        total_pins += pin_count
        total_dropped_pins += dropped_pin_count

    if not entries:
        return None
    return {
        "version": PLACEMENT_PIN_VIEW_VERSION,
        "contract": PLACEMENT_PIN_VIEW_CONTRACT,
        "note": PLACEMENT_PIN_VIEW_NOTE,
        "designatorCount": len(entries),
        "placementCount": total_placements,
        "droppedPlacementCount": total_dropped_placements,
        "totalPinCount": total_pins,
        "droppedPinCount": total_dropped_pins,
        "designators": entries,
    }


def _placement_pin_view_cell(text: Any) -> str:
    return str("" if text is None else text).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _placement_pin_view_refs(rows: Any) -> str:
    if not isinstance(rows, list):
        return ""
    parts: list[str] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = _placement_pin_view_cell(row.get("instanceKey"))
        num = _placement_pin_view_cell(row.get("number"))
        parts.append(f"`{key}`.{num}")
    return "、".join(parts) if parts else "—"


def render_placement_pin_view_markdown(summary: dict | None) -> str:
    """Render the additive ``placementPinView`` Markdown section (``""`` when absent).

    Pure read of ``placement_pin_view_summary`` output; returns ``""`` for
    ``None`` or a summary with no ``designators`` so callers leave legacy
    Markdown byte-identical.
    """
    if not isinstance(summary, dict):
        return ""
    entries = summary.get("designators")
    if not isinstance(entries, list) or not entries:
        return ""
    lines = [
        "## 重复位号放置实例网络视图（并列事实披露）",
        "",
        f"> **{PLACEMENT_PIN_VIEW_NOTE}**。合同 `{PLACEMENT_PIN_VIEW_CONTRACT}`；"
        "本小节不改动 `net.pins`、网表成员、unproven 判定、规则结论或投板闸门。",
        "",
        (
            f"- 汇总：受影响重号位号 {summary.get('designatorCount', len(entries))} 个；"
            f"放置实例共 {summary.get('placementCount', 0)} 个（未进 `net.pins` 的副本 "
            f"{summary.get('droppedPlacementCount', 0)} 个）；引脚共 {summary.get('totalPinCount', 0)} 脚"
            f"（属于被排除副本的引脚 {summary.get('droppedPinCount', 0)} 脚）。"
        ),
    ]
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        designator = _placement_pin_view_cell(entry.get("designator"))
        lines.extend([
            "",
            (
                f"### 位号 `{designator}`（放置 {entry.get('placementCount', 0)} 个 / "
                f"被排除副本 {entry.get('droppedPlacementCount', 0)} 个；引脚 "
                f"{entry.get('totalPinCount', 0)} 脚 / 副本引脚 {entry.get('droppedPinCount', 0)} 脚）"
            ),
            "",
            "| 网名 | kept 首放置引脚（实例.脚） | 被截断副本引脚（实例.脚） |",
            "|---|---|---|",
        ])
        by_net = entry.get("byNet")
        if isinstance(by_net, list):
            for row in by_net:
                if not isinstance(row, dict):
                    continue
                net_label = "（NC/未命名）" if row.get("net") is None else _placement_pin_view_cell(row.get("net"))
                kept_cell = _placement_pin_view_refs(row.get("keptPins"))
                dropped_cell = _placement_pin_view_refs(row.get("droppedPins"))
                lines.append(f"| {net_label} | {kept_cell} | {dropped_cell} |")
    return "\n".join(lines) + "\n"


def run_review(
    model: DesignModel,
    *,
    rules_errored: list[str] | None = None,
    intent: IntentSource | None = None,
    strict_resistors: bool = False,
    on_board: Any = None,
    board_uuids: set[str] | None = None,
) -> list[Finding]:
    """Apply all built-in rules and return findings, most severe first.

    **Per board** (040b §WI-3): given a :class:`ProjectModel`, every rule runs on
    each board's own model and each finding carries that board's title. The rules
    themselves are untouched — a rule still judges one netlist, which is exactly
    why the boards must come to it separately. Given a plain
    :class:`DesignModel` (an ``.enet`` input, or one board's model on its own)
    the behaviour is what it always was, with ``board`` left empty.

    ``rules_errored`` is the collector :func:`_run_rules` writes broken rule ids
    into (#30 fork 2); a caller that hands one in gets a **partial report**
    instead of an exception.

    ``intent`` is the DesignIntent this reading was given (091 A2a) — the answer
    to "which side of a contradiction does the design stand behind?", which the
    rules that read one turn into a repair **direction**. It belongs to the
    reading, not to the process: a caller that names no contract gets the rule list
    unchanged (:func:`_rules_for`), and the contract's *file* is not read here —
    the caller resolves it (``IntentSource.load``), because which file a project's
    intent lives in is the caller's question, and a rule must not reach for a disk.

    ``strict_resistors`` is the explicit per-run opt-in (068Q2f) for a strict
    nominal check of ordinary resistors in ``param-value-mpn-match``; it reaches
    only the fresh ``ValueMpnMatch`` instance built for this call (alongside
    ``intent``). Omitting it, or passing ``False``, leaves the default 3x
    amplitude ruling, shunts, capacitors and the rule-list identity unchanged.
    """
    from ..core.model import ProjectModel

    rules = _rules_for(intent, strict_resistors=strict_resistors)
    if not isinstance(model, ProjectModel):
        findings = _run_rules(model, rules, rules_errored=rules_errored)
        _notify_board(on_board, "", findings)
        return findings

    findings: list[Finding] = []
    for board_model in model.boards:
        if (
            board_uuids is not None
            and str(getattr(board_model.board, "uuid", "") or "") not in board_uuids
        ):
            # B10A: `checkup --resume` re-walks only the boards whose units were
            # not completed. Default is ``None`` — every board, exactly as
            # before. A board this filter skips is *not* observed, so a partial
            # cannot claim it was walked by this run.
            continue
        board_findings = _run_rules(board_model, rules, rules_errored=rules_errored)
        title = board_model.board.title
        for finding in board_findings:
            finding.board = title
        findings.extend(board_findings)
        # B04: the per-unit report. Called **after** the board's rows have their
        # `board` stamped and before the next board runs, so an interrupted walk
        # leaves every completed board's evidence behind it and nothing after it.
        _notify_board(on_board, title, board_findings)
    findings.sort(key=lambda f: (SEVERITY_ORDER[f.severity], f.rule_id))
    return findings


def _notify_board(on_board: Any, title: str, findings: list[Finding]) -> None:
    """B04: hand one finished unit to the caller's observer, if it named one.

    ``None`` is the default and is a no-op: the findings, their order and the
    rule walk are exactly what they were before this seam existed. An observer
    that **raises** must not take the review down (it is observation, not a
    rule); ``KeyboardInterrupt`` is a ``BaseException`` and deliberately travels
    on, because an interrupt is the user stopping the run, not a bug in an
    observer.
    """
    if on_board is None:
        return
    try:
        on_board(title, findings)
    except Exception:  # noqa: BLE001 — an observer may not change the reading
        pass


def _run_rules(
    model: DesignModel, rules: list[Rule], *, rules_errored: list[str] | None = None
) -> list[Finding]:
    """One model, one rule list, sorted — the shape every caller of ``check`` uses.

    ``rules_errored`` is what decides how a **broken rule** is handled, and it is
    the caller's choice on purpose (#30 fork 2, the measured failure: a bare
    ``RuntimeError`` out of ``_run_rules`` aborted `checkup` and left a
    half-written ``--out``):

    * a caller that hands in a collector is asking for a *partial report* — each
      rule that raises is caught, its id is appended to the collector, and the
      remaining rules run to the end. The report says what is missing
      (`completion.coverage.rulesErrored`, and the verdict drops) instead of never
      being written.
    * a caller that passes nothing keeps the exception. That is `check_rules`,
      which serves `edit plan` and the repair flows: there, "the rule crashed" and
      "the rule found nothing" must not collapse into the same answer, so a bug
      stays a hard stop rather than a silent "nothing to plan".
    """
    findings: list[Finding] = []
    for rule in rules:
        try:
            findings.extend(rule.check(model))
        except Exception:  # noqa: BLE001 — one broken rule may not kill the whole report
            if rules_errored is None:
                raise
            rules_errored.append(rule.id)
    findings.sort(key=lambda f: (SEVERITY_ORDER[f.severity], f.rule_id))
    return findings


def refused_conclusions(
    model: object,
    *,
    rules: list[Rule] | None = None,
    rules_errored: list[str] | None = None,
) -> int:
    """How many conclusions this reading's unproven nets **actually** withheld (#19/#30).

    Not the same number as `source.unprovenNets.rulesRefused`, and the two are
    kept apart on purpose:

    * ``rulesRefused`` (the existing field) is the **length of the registry**:
      "how many rules are capable of refusing a net-shaped judgement" — 9 on every
      per-page reading, whether or not one of them had anything to refuse.
    * this counts **instances**: one per `(rule, subject)` whose UNKNOWN outcome
      is the unproven reading's own refusal — the verdicts this reading actually
      withheld. That is the number the coverage gate can act on.

    Zero by construction for every reading but the per-page tier, and the rule walk
    is skipped entirely there: a refusal is scoped to names the merge welded blind
    (``DesignModel.unproven_nets``), so a model with no such name cannot withhold
    anything — and running the listed rules' outcome walks is not free (each loads
    the shelf).

    ``rules`` is **the rule list this run judged with**, not the module-level
    registry (issue #66 A2). With ``--intent`` the three rules that read a
    contract run as per-run instances (:func:`_rules_for`) carrying it; those
    module-level objects have no contract and return ``[]``, so counting against
    them could never see the refusals of the run that actually had one. A caller
    with no such list hands none and gets :data:`BUILTIN_RULES`, which is what
    this did before and what the plain (no-intent) paths still mean.

    ``rules_errored`` is #30's fork applied to this **second** walk: a caller that
    hands in a collector gets a partial count and the ids of the rules that were
    not walked (the CLI folds them into the same ``coverage.rulesErrored`` field
    the main walk writes); a caller that passes nothing lets the exception out,
    which is exactly what :func:`_run_rules` does for the same reason.
    """
    from ..core.model import ProjectModel
    from ..rules.unproven import NET_MEMBERSHIP_RULES, is_unproven_refusal

    boards = model.boards if isinstance(model, ProjectModel) else [model]
    if not any(getattr(board, "unproven_nets", None) for board in boards):
        return 0
    # Issue #66: the refusal sentences live in ``rules.unproven``, and this
    # function used to restate one of them as a literal — so 107's two truncation
    # sentences were invisible here and a board whose every unproven net is
    # truncated reported ``rulesRefused: 0``, which is the field that keeps a
    # verdict from saying ``complete``. The predicate is asked instead, so the
    # next phrasing added to the family cannot open that hole a second time.
    walk = [
        rule
        for rule in (BUILTIN_RULES if rules is None else rules)
        if rule.id in NET_MEMBERSHIP_RULES and hasattr(rule, "outcomes")
    ]
    total = 0
    for board_model in boards:
        if not getattr(board_model, "unproven_nets", None):
            continue
        for rule in walk:
            # Issue #66 A3: this walk is not the one ``_run_rules`` protects, and
            # its caller (``cli._coverage_section``) is not inside an except, so a
            # rule raising here took ``checkup`` down with it — exactly what #30
            # made ``_run_rules`` survive. Same fork here: the count is partial
            # and ``rulesErrored`` names the rule that was not walked, rather than
            # the report not existing at all.
            try:
                outcomes = rule.outcomes(board_model)
            except Exception:  # noqa: BLE001 — one broken rule may not kill the report
                if rules_errored is None:
                    raise
                rules_errored.append(rule.id)
                continue
            for outcome in outcomes:
                if outcome.state != "UNKNOWN":
                    continue
                if is_unproven_refusal(outcome.missing_fact):
                    total += 1
    return total


def check_rules(model: object, rules: list[Rule] | None = None) -> list[Finding]:
    """``rule.check`` for a model that may be a project: per board, board stamped.

    The single-rule CLI paths (``review --rule``, ``edit plan``, the repair
    flows) used to call ``rule.check(model)`` directly, which since 040b can be
    handed a project. One function so they cannot disagree about how a project is
    reviewed — and so the board attribution is not re-implemented per command.
    """
    from ..core.model import ProjectModel

    rules = BUILTIN_RULES if rules is None else rules
    model_obj: object = model
    if not isinstance(model_obj, ProjectModel):
        return _run_rules(model_obj, rules)  # type: ignore[arg-type]
    findings: list[Finding] = []
    for board_model in model_obj.boards:
        board_findings = _run_rules(board_model, rules)
        for finding in board_findings:
            finding.board = board_model.board.title
        findings.extend(board_findings)
    findings.sort(key=lambda f: (SEVERITY_ORDER[f.severity], f.rule_id))
    return findings


def severity_counts(findings: list[Finding]) -> dict[str, int]:
    counts = {"ERROR": 0, "WARN": 0, "INFO": 0}
    for finding in findings:
        counts[finding.severity] = counts.get(finding.severity, 0) + 1
    return counts


def render_markdown(findings: list[Finding], model_meta: dict[str, Any]) -> str:
    """Render a human-readable report, findings grouped by severity.

    **Per board when the findings span more than one** (040b §WI-4): a project's
    report that mixes three boards' findings under one heading makes the reader
    check every ref's board to know which netlist a claim is about. A
    single-board report is byte-for-byte what it always was — no board heading,
    no change.

    ``model_meta["cross_board_nets"]``, when the caller supplies it (041 S1), is
    the cross-board disclosure and is rendered above the findings — including on
    the no-findings path. It is the *same* section object ``checkup``'s report.md
    prints, so the two products describe one reading one way; a caller that omits
    the key gets the pre-041 output.
    """
    counts = severity_counts(findings)
    lines = [
        "# boardwise review report",
        "",
        f"- Source: {model_meta.get('source', '(unknown)')}",
        f"- Components: {model_meta.get('components', '?')}",
        f"- Nets: {model_meta.get('nets', '?')}",
        f"- Findings: {counts['ERROR']} ERROR, {counts['WARN']} WARN, "
        f"{counts['INFO']} INFO",
        "",
    ]
    # 041 S1 §3.2: the cross-board disclosure, from the **same** derivation and the
    # same renderer `checkup`'s report.md uses (it comes in through ``model_meta``
    # rather than a second code path), so two reports cannot disagree about one
    # reading. It goes before the findings and above the no-findings line on
    # purpose: "No findings." is where a reader most needs to be told that a
    # same-named net on two boards proves nothing. Absent key (single board,
    # implicit board) renders nothing — 041's keys are additive.
    lines.extend(
        render_cross_board_nets_markdown(model_meta.get("cross_board_nets"))
    )
    if skipped := model_meta.get("product_exclusions"):
        lines.extend([f"产品审查已排除 {len(skipped)} 个同时声明不进 BOM 和 PCB 的实例。", ""])
    if not findings:
        lines.extend(render_power_paths(model_meta.get("power_paths")))
        power = (model_meta.get("power_paths") or {}).get("summary", {})
        if any(power.get(k) for k in ("fuses", "multi_source", "budget", "pcb", "modules")):
            lines.append("No rule findings. See the separate power path assessment above.")
        else:
            lines.append("No findings.")
        lines.append("")
        return "\n".join(lines)

    titles: list[str] = []
    for finding in findings:
        if finding.board and finding.board not in titles:
            titles.append(finding.board)
    if len(titles) > 1:
        for title in titles:
            lines.append(f"## {title}")
            lines.append("")
            _append_severity_groups(lines, [f for f in findings if f.board == title])
        unassigned = [f for f in findings if not f.board]
        if unassigned:
            lines.append("## (no board)")
            lines.append("")
            _append_severity_groups(lines, unassigned)
    else:
        _append_severity_groups(lines, findings)
    lines.extend(render_power_paths(model_meta.get("power_paths")))
    return "\n".join(lines)


def _append_severity_groups(lines: list[str], findings: list[Finding]) -> None:
    """Append the ERROR/WARN/INFO blocks of one severity sweep, in that order."""
    for severity in ("ERROR", "WARN", "INFO"):
        group = [f for f in findings if f.severity == severity]
        if not group:
            continue
        lines.append(f"## {severity} ({len(group)})")
        lines.append("")
        for finding in group:
            lines.append(f"- `{finding.rule_id}` [{finding.level}] {finding.message}")
            for item in finding.evidence:
                lines.append(f"  - {item}")
        lines.append("")


#: A designator standing alone in prose: a short alpha prefix then digits, not
#: glued to a longer word (`U1` yes, `PC14`/`3V3`/`FRC0805J471` no).
#:
#: The prefix is *up to five* letters because `SCREW1..4` — the mounting holes
#: on the thesis FOC board, measured in 017 — are real designators an allow-list
#: of at most four could never see, so the finding that names one lost its ref
#: and the canvas lost its mark. A wider *shape* is not a looser judgement:
#: every candidate this matches still has to appear in
#: :data:`DESIGNATOR_PREFIXES`, and that list is what keeps the part numbers out.
_DESIGNATOR_TOKEN = re.compile(r"(?<![A-Za-z0-9_])([A-Za-z]{1,5})(\d{1,4})(?![A-Za-z0-9_])")

#: The prefixes accepted as designators: the shelf table's own prefixes (the
#: project's existing statement of what a designator prefix means) plus the few
#: families it does not name. **An allow-list, not a heuristic on the shape** —
#: `AMS1117`, `SS34` and `CH340G` all *look* like designators, and a shape-only
#: rule would hand them to the canvas as refs that resolve to nothing. This same
#: list is why the five-letter shape above is safe: `SCREW` is named here and
#: `FRC0805J471` (`FRC` + `0805`, followed by `J`) is not.
#:
#: A missing prefix is a **silent** loss — the finding keeps its prose and loses
#: its ref, so `review-mark` loses the mark and (since 063) `triage_key` loses
#: the identity with it. `EC` (electrolytic capacitor) was missing exactly that
#: way (issue #13: the shelf's `C` does not cover the two-letter form); it is
#: added here, but the standing fix is :func:`finding_refs` reading the
#: structured ``target`` first rather than growing this list.
DESIGNATOR_PREFIXES: frozenset[str] = frozenset(DESIGNATOR_CATEGORIES) | frozenset(
    {
        "RV", "RP", "RT",   # potentiometer / preset
        "FB",               # ferrite bead
        "EC",               # electrolytic capacitor (`C` does not cover it)
        "NT", "ZD", "TVS",  # thermistor / zener / TVS
        "VR", "BT", "MK", "MIC", "TH", "ZZ",
        # Mounting hole / structural part: a designator the board really has,
        # in no shelf category (nothing to look up facts for) — named here so a
        # finding that mentions one still gets a mark on the canvas.
        "SCREW",
    }
)


#: A quoted value in a finding's prose: `C26 value 'C104'` / `value "10uF"`.
#: The quoted span is the *value* of the part named just before it, and a value
#: may look like a designator — `C104` is an EIA capacitance code that the token
#: shape reads as `C` + `104` (issue #16 measured exactly that line). Dropped
#: before the prose is scanned; the designator that precedes it is outside the
#: quotes and stays readable.
_VALUE_QUOTED = re.compile(r"\bvalues?\s+'[^']*'|\bvalues?\s+\"[^\"]*\"", re.IGNORECASE)


def finding_refs(finding: Finding) -> list[str]:
    """The designators a finding names, in first-seen order and deduplicated.

    The **structured** identity is read first, and — when it is there — *alone*:
    ``target.component_ref`` is the designator the rule itself put on the finding
    (task 016's :class:`~boardwise.rules.base.FindingTarget`, filled from the
    rule's own ``Outcome.subject`` since issue #16), in the model's own spelling.
    A rule that says what it is about is believed.

    Prose is a heuristic and it leaks in both directions, which is what the two
    issues measured. Issue #13 read the target too little: `EC` was not in
    :data:`DESIGNATOR_PREFIXES`, and a board whose designators are spelled `xR67`
    yields the prefix `xR`, which no allow-list of prefixes would ever name —
    both findings carried ``target.component_ref`` (``EC3`` / ``xR67``) and
    neither was read, so the finding *had* no ref: the canvas lost its mark and
    (063) the triage key degenerated to no identity at all. Issue #16 read it
    too loosely: the prose was scanned *as well*, so a finding about `U5 pin4`
    arrived with all 16 members of the net its message printed, a part number
    (`RT9013`, read as `RT` + `9013`, and `RT` is on the prefix allow-list) and a
    capacitor value (`C104`) came back as parts of the board. Both are the same
    reading, and it is the one :func:`boardwise.engines.checkup.triage_identity`
    already uses: the structured claim, or the text when there is none.

    The text is the fallback, and it stays for the rules that carry no target —
    evidence entries point at components by contract ("``C116 pin1 @ VM``"),
    while a message is prose and may mention a part number. One idiom is read as
    what it is: the quoted span in ``C26 value 'C104'`` is a value
    (:data:`_VALUE_QUOTED`), so `C104` is not a ref while `C26` still is. A
    finding may name several parts (a decoupling violation names the IC *and* the
    capacitor), so this returns a list; the caller decides how many marks that
    becomes — and a rule that wants an auxiliary part marked says so in its own
    target, rather than relying on this reader to guess it back out of a
    sentence.
    """
    target = getattr(finding, "target", None)
    component = str(getattr(target, "component_ref", "") or "").strip()
    if component:
        return [component]

    refs: list[str] = []
    seen: set[str] = set()

    def add(ref: str) -> None:
        ref = ref.strip()
        if ref and ref not in seen:
            seen.add(ref)
            refs.append(ref)

    for text in [*finding.evidence, finding.message]:
        for prefix, number in _DESIGNATOR_TOKEN.findall(
            _VALUE_QUOTED.sub("", text or "")
        ):
            if prefix.upper() not in DESIGNATOR_PREFIXES:
                continue
            add(f"{prefix.upper()}{number}")
    return refs


def product_exclusions(model) -> list[dict]:
    """Preserve board scope when exporting ignored placement evidence."""
    rows = []
    for unit in getattr(model, "boards", [model]):
        identity = getattr(unit, "board", None)
        for record in getattr(unit, "raw", {}).get("productExclusions", []):
            rows.append({**record, "board": getattr(identity, "title", ""),
                         "boardUuid": getattr(identity, "uuid", "")})
    return rows


def render_json(findings: list[Finding], *, power_paths: dict | None = None,
                product_exclusions: list[dict] | None = None) -> str:
    """Render a machine-readable report.

    Each finding also carries ``refs`` — the designators its target and its
    evidence name (see :func:`finding_refs`) — which is what `boardwise
    review-mark` marks on the live canvas and what 063's triage key is built
    from. Derived here rather than added to :class:`Finding`, so the rules (and
    their tests) are untouched: this is a reading of what a rule already wrote,
    not a new claim the rule makes.
    """
    payload = {
        "summary": severity_counts(findings),
        "findings": [
            {**asdict(finding), "refs": finding_refs(finding)} for finding in findings
        ],
    }
    if product_exclusions:
        payload["product_exclusions"] = product_exclusions
    # An explicit supply scenario is useful even on a board without fuses.
    if power_paths and any(power_paths["summary"].get(k) for k in ("fuses", "multi_source", "budget", "pcb", "modules")):
        payload["power_paths"] = power_paths
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
