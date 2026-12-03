"""700Q: a declared main chain turns its **anchor** to the rail it ends on.

The public consumption contract this file pins down (700Q main-path anchor):

* ``mainPaths`` may state the anchor's own main chain in the closed five-step
  shape ``net:from — part:first — net:middle — part:second — net:terminal``.
  When ``first`` **is** the island's anchor, ``second`` is on the same island,
  ``terminal``'s net class is a rail (``gnd`` / ``power``) and the document's
  merged ``sidePreferences`` states a side for that class, the anchor must be
  posed so that its one foot on ``middle`` points to that side.  The side word is
  the one the drawing already reads (`sidePreferences.gnd == "bottom"`), so this
  is a consumer of an existing statement — not a second placement vocabulary,
  not a coordinate/rotation lock, and not a search over candidates.
* The pose is selected from the symbol profile's own legal poses and must be
  **exact** (the foot's outward dot the wanted direction is 1).  An anchor with
  no single foot on ``middle``, a profile with no exact pose, or two declarations
  that would pose the anchor differently are **named refusals** — nothing here
  guesses a nearest pose.
* Every other document is unchanged: no such path, a signal terminal, a first
  part that is not the anchor, or no side preference for the terminal class all
  keep the historical ``profile.poses[0]`` anchor pose, byte for byte.
* The page path (:func:`islandlayout.island_blocks`) and the independent island
  compile (:func:`islandcompile.compile_island`) read the **same** merged side
  table through :func:`islandlayout.side_preferences_for`, so one document cannot
  turn the same anchor two ways.

These tests read ``evidence/700n/synthetic.*`` (read-only) plus the append-only
variant ``evidence/700q/main-path-anchor/p5-main-paths.presentation.json``, which
differs from the original document by exactly the one ``primary_switch_chain``
entry.  The 700Q statement-gap batch removed the page's last soft-floor finding
(the ``LED_A`` × ``SEC_GND`` text gap), so this file pins the crossing and pose
delta only and makes no quality claim about the page.
"""

from __future__ import annotations

import dataclasses
import inspect
from pathlib import Path

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.layoutplan import LayoutSource
from boardwise.core.presentationspec import PresentationSpec
from boardwise.engines import drawapply, drawcompiler, islandcompile
from boardwise.engines import islandlayout as il
from boardwise.engines import readability

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_700N = ROOT / "evidence" / "700n"
EVIDENCE_700Q = ROOT / "evidence" / "700q" / "main-path-anchor"
ORIGINAL = EVIDENCE_700N / "synthetic.presentation.json"
VARIANT = EVIDENCE_700Q / "p5-main-paths.presentation.json"

#: 700Q's own byte pin for the **original** document was removed by the
#: statement-gap batch: separating the ``LED_A`` name from the ``SEC_GND`` flag
#: legitimately moves that name, so a "nothing moved" hash would pin the S-21
#: defect.  The semantic negatives below (Q1 rot0, two crossings) are kept, and
#: no replacement hash is pinned.

CHAIN = {
    "id": "primary_switch_chain",
    "chain": ["net:SW", "part:Q1", "net:SRC", "part:R5", "net:PGND"],
    "note": "the main switch and its source-current return are one reading chain",
}


def _load(spec_path: Path = ORIGINAL):
    circuit = CircuitSpec.load(EVIDENCE_700N / "synthetic.circuit.json")
    spec = PresentationSpec.load(spec_path)
    book = drawapply.load_library(EVIDENCE_700N / "synthetic.profiles.json")
    budget = drawcompiler.CompileBudget(page_box=(0.0, 0.0, 1170.0, 825.0))
    return circuit, spec, book, budget


def _page(circuit, spec, book, budget):
    return il.island_page(
        circuit, spec, book,
        budget=il.IslandBudget(),
        page_budget=il.PageBudget(
            grid=budget.grid, page_box=budget.page_box,
            keepouts=drawcompiler._island_keepouts(budget),
            sheet_attrs=budget.sheet_attrs,
        ),
    )


def _page_with_check(spec_path: Path = ORIGINAL):
    circuit, spec, book, budget = _load(spec_path)
    page = _page(circuit, spec, book, budget)
    plan = page.plan(source=LayoutSource(
        circuit_sha256=circuit.sha256(), presentation_sha256=spec.sha256(),
    ))
    checked = readability.check(
        plan, circuit, spec, book, page_box=budget.page_box,
    )
    return plan, checked, circuit, spec, book


def _part(plan, part_id: str):
    for placed in plan.parts:
        if placed.part_id == part_id:
            return placed
    raise AssertionError(f"{part_id} is not on the plan")


def _pose(placed):
    return il.SymbolPose(rotation=placed.rotation, mirror=placed.mirror)


def _tip(book, circuit, placed, part_id: str, pin_number: str):
    profile = book[circuit.part(part_id).symbol_ref]
    pin = profile.pin(pin_number)
    assert pin is not None, f"{part_id}.{pin_number} is not in the profile"
    return il._posed_point(pin.tip, _pose(placed), (placed.x, placed.y))


def _ends(plan, net_id: str):
    """The endpoints of every drawn segment of one net (a list of pairs)."""
    found = []
    for segment in plan.segments:
        if segment.net != net_id:
            continue
        found.append((tuple(segment.points[0]), tuple(segment.points[-1])))
    return found


def _facts_for(spec, circuit, book, island_id: str):
    subgraph = next(
        item for item in il.island_subgraphs(circuit, spec)
        if item.island_id == island_id
    )
    return subgraph, il._facts(subgraph, circuit, book)


# ------------------------------------------------------- 1. nothing moved off-default


def test_the_original_p5_keeps_its_pose_and_crossings():
    """A document that declares no anchor chain keeps Q1's pose and its crossings."""
    plan, checked, _circuit, _spec, _book = _page_with_check(ORIGINAL)
    q1 = _part(plan, "Q1")
    assert (q1.rotation, q1.mirror) == (0.0, False), (
        "without the declaration Q1 keeps the profile's first legal pose, which "
        "is the old behaviour this batch must preserve"
    )
    assert len(checked.soft_reasons.get("crossings", [])) == 2


def test_only_the_one_appended_entry_differs_from_the_original():
    """The evidence variant is the read-only original plus one `mainPaths` entry."""
    import json

    original = json.loads(ORIGINAL.read_text(encoding="utf-8"))
    variant = json.loads(VARIANT.read_text(encoding="utf-8"))
    assert variant["mainPaths"][:-1] == original["mainPaths"]
    assert variant["mainPaths"][-1]["chain"] == CHAIN["chain"]
    for key in original:
        if key == "mainPaths":
            continue
        assert variant[key] == original[key], (
            f"{key!r} was changed; the variant must only append the chain"
        )


# ------------------------------------------- 2. the declared chain turns the anchor


def test_the_declared_chain_turns_the_anchor_to_its_rail_side():
    """`PGND` is a `gnd` rail, `sidePreferences.gnd` is `bottom` → Q1's SRC foot down.

    `_facing_pose(Q1, "3", (0, -1))` is profile pose `180`; the assertion is the
    semantic one (the foot's outward direction), and the profile order is not
    written into it.
    """
    plan, _checked, circuit, _spec, book = _page_with_check(VARIANT)
    q1 = _part(plan, "Q1")
    assert (q1.rotation, q1.mirror) == (180.0, False), (
        "the declared main chain ends on the gnd rail, which the document reads "
        "at the bottom, so Q1's SRC foot must point down"
    )
    profile = book[circuit.part("Q1").symbol_ref]
    outward = il._pin_outward(profile, "3", _pose(q1))
    assert outward[1] < -1 + 1e-9, (
        f"Q1.3 (the SRC foot) points {outward}, not down"
    )


def test_the_second_part_still_serves_the_anchor_middle_pin():
    """Turning the anchor must not break `R5`'s seat: `SRC` still joins both feet."""
    plan, _checked, circuit, _spec, book = _page_with_check(VARIANT)
    q1, r5 = _part(plan, "Q1"), _part(plan, "R5")
    src = _ends(plan, "SRC")
    assert len(src) == 1, f"SRC is drawn as one wire, got {src}"
    ends = {src[0][0], src[0][1]}
    assert _tip(book, circuit, q1, "Q1", "3") in ends, (
        "the SRC wire must land on Q1's source foot"
    )
    assert _tip(book, circuit, r5, "R5", "1") in ends, (
        "the SRC wire must land on R5's serving foot"
    )


# ---------------------------------- 3. the primary crossing and text gap are gone


def test_the_primary_crossing_is_gone_and_the_text_gap_with_it():
    """The variant's page has one crossing (feedback), no hard finding, no S-11.

    The statement-gap batch also removed the ``LED_A`` × ``SEC_GND`` S-21
    finding, so this page now has no soft-floor finding at all.  That is still
    **not** a pass: it has no visual review and no native art.
    """
    plan, checked, _circuit, _spec, book = _page_with_check(VARIANT)
    crossings = checked.soft_reasons.get("crossings", [])
    assert len(crossings) == 1, (
        f"SRC×SW must be gone and only the feedback crossing may remain: {crossings}"
    )
    assert "segments[10] x segments[11]" not in " ".join(crossings), (
        "the primary switch's SRC×SW crossing is still drawn"
    )
    assert checked.hard_violations == [], (
        "the anchor turn must not introduce a hard finding"
    )
    floor = readability.soft_floor_violations(plan, checked.soft_metrics, book)
    assert not any(item.startswith("S-11:") for item in floor), floor
    assert floor == [], f"the statement-gap batch should leave no S-21: {floor}"


# ------------------------------- 4. the independent island compile reads the same sides


def test_the_independent_island_compile_agrees_with_the_page():
    """One variant, two consumers: same anchor pose and same drawn main chain."""
    plan, checked, circuit, spec, book = _page_with_check(VARIANT)
    page_q1 = _part(plan, "Q1")
    result = islandcompile.compile_island(
        circuit, spec, "primary_switch", book,
    )
    assert result.ok, f"the island compile refused: {result.refusal}"
    assert result.block.anchor == "Q1"
    island_q1 = _part(result.plan, "Q1")
    assert (island_q1.rotation, island_q1.mirror) == (
        page_q1.rotation, page_q1.mirror,
    ), "the island compile and the page must turn Q1 the same way"
    assert (island_q1.rotation, island_q1.mirror) == (180.0, False)
    island_src = _ends(result.plan, "SRC")
    page_src = _ends(plan, "SRC")
    assert len(island_src) == 1 and len(page_src) == 1
    assert not result.gate.soft_reasons.get("crossings"), (
        "the primary island's own SRC×SW crossing must be gone too"
    )
    assert len(checked.soft_reasons.get("crossings", [])) == 1


def test_the_merged_side_table_is_one_definition_for_both_consumers():
    _circuit, spec, _book, _budget = _load(VARIANT)
    assert il.side_preferences_for(spec, "flyback") == spec.side_preferences
    assert il.side_preferences_for(spec, "") == spec.side_preferences
    # The two consumers call this same helper rather than reading their own map.
    document = inspect.getsource(islandcompile._compile_one)
    assert "side_preferences_for" in document
    blocks = inspect.getsource(il.island_blocks)
    assert "side_preferences_for" in blocks


# ------------------------------------- 5. boundaries: named refusals, never a guess


def test_no_declaration_keeps_the_first_legal_pose():
    _circuit, spec, book, _budget = _load(VARIANT)
    circuit = CircuitSpec.load(EVIDENCE_700N / "synthetic.circuit.json")
    subgraph, facts = _facts_for(spec, circuit, book, "primary_switch")
    profile = book[circuit.part("Q1").symbol_ref]
    sides = il.side_preferences_for(spec, subgraph.group)
    pose = il._declared_anchor_pose(
        (), subgraph, facts, "Q1", profile, sides,
    )
    assert pose == il._anchor_pose(profile)


def test_a_signal_terminal_keeps_the_old_pose():
    """`SW` is a signal net: a chain ending there states no rail side to face."""
    _circuit, spec, book, _budget = _load(VARIANT)
    circuit = CircuitSpec.load(EVIDENCE_700N / "synthetic.circuit.json")
    subgraph, facts = _facts_for(spec, circuit, book, "primary_switch")
    profile = book[circuit.part("Q1").symbol_ref]
    path = type(spec.main_paths[0])(
        id="signal_end",
        chain=["net:SW", "part:Q1", "net:SRC", "part:R5", "net:SW"],
    )
    pose = il._declared_anchor_pose(
        [path], subgraph, facts, "Q1", profile,
        il.side_preferences_for(spec, subgraph.group),
    )
    assert pose == il._anchor_pose(profile)


def test_a_first_part_that_is_not_the_anchor_keeps_the_old_pose():
    _circuit, spec, book, _budget = _load(VARIANT)
    circuit = CircuitSpec.load(EVIDENCE_700N / "synthetic.circuit.json")
    subgraph, facts = _facts_for(spec, circuit, book, "primary_switch")
    r5 = book[circuit.part("R5").symbol_ref]
    pose = il._declared_anchor_pose(
        spec.main_paths, subgraph, facts, "R5", r5,
        il.side_preferences_for(spec, subgraph.group),
    )
    assert pose == il._anchor_pose(r5), (
        "the chain's first part is Q1, not this island's anchor R5"
    )


def test_an_anchor_with_no_single_middle_foot_is_refused_by_name():
    """Two Q1 feet on the middle net would make the turn ambiguous — not a choice."""
    _circuit, spec, book, _budget = _load(VARIANT)
    circuit = CircuitSpec.load(EVIDENCE_700N / "synthetic.circuit.json")
    subgraph, facts = _facts_for(spec, circuit, book, "primary_switch")
    profile = book[circuit.part("Q1").symbol_ref]
    pins = facts.net_pins_here["SRC"]
    doubled = dataclasses.replace(
        facts,
        net_pins_here={
            **facts.net_pins_here,
            "SRC": (*pins, il.IslandPin(part_id="Q1", pin="2")),
        },
    )
    with pytest.raises(ValueError, match="exactly one foot"):
        il._declared_anchor_pose(
            spec.main_paths, subgraph, doubled, "Q1", profile,
            il.side_preferences_for(spec, subgraph.group),
        )


def test_a_profile_with_no_exact_pose_is_refused_by_name():
    """A nearest-but-wrong pose would point the part away from its rail."""
    _circuit, spec, book, _budget = _load(VARIANT)
    circuit = CircuitSpec.load(EVIDENCE_700N / "synthetic.circuit.json")
    subgraph, facts = _facts_for(spec, circuit, book, "primary_switch")
    profile = book[circuit.part("Q1").symbol_ref]
    only_first = dataclasses.replace(profile, poses=[profile.poses[0]])
    with pytest.raises(ValueError, match="no legal pose"):
        il._declared_anchor_pose(
            spec.main_paths, subgraph, facts, "Q1", only_first,
            il.side_preferences_for(spec, subgraph.group),
        )


def test_two_declarations_that_pose_the_anchor_differently_are_refused():
    """`SRC` reaching a gnd rail and a power rail cannot both decide Q1's pose."""
    _circuit, spec, book, _budget = _load(VARIANT)
    circuit = CircuitSpec.load(EVIDENCE_700N / "synthetic.circuit.json")
    subgraph, facts = _facts_for(spec, circuit, book, "primary_switch")
    profile = book[circuit.part("Q1").symbol_ref]
    power_end = type(spec.main_paths[0])(
        id="primary_power_end",
        chain=["net:SW", "part:Q1", "net:SRC", "part:R5", "net:HVDC"],
    )
    with pytest.raises(ValueError, match="two poses"):
        il._declared_anchor_pose(
            [*spec.main_paths, power_end], subgraph, facts, "Q1", profile,
            il.side_preferences_for(spec, subgraph.group),
        )


def test_layout_consumers_keep_an_optional_side_table():
    """No caller is forced to know the key exists; omitting it is the old answer."""
    for function in (il.layout_island, il.place_service_tree):
        parameter = inspect.signature(function).parameters["side_preferences"]
        assert parameter.default is None