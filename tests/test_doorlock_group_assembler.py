"""701A — the page entry assembles a multi-group archipelago group by group.

The causal chain this file pins (the checked-in synthetic fixture under
``tests/fixtures/doorlock-group-assembler``): a presentation declares an
archipelago whose islands are children of
several modules; ``compile_page`` has to slice it per group, compile **each
group** through the existing single-group island path, merge the stamped group
pages onto one sheet, and then validate the merged partition against the whole
document. Before the assembler existed the entry refused the whole document
(``presentation-poor`` / ``islands``) before reading a budget, so every
assertion below is red on that baseline.

The two-group fixture is the recon's deterministic synthetic set (two LDO groups
of three parts, four child islands, ``islandPage``-legal when packed directly).
The single-group anchor is the recon's own CLI run — the path this batch must
leave byte-identical.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from boardwise import cli
from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.layoutplan import LayoutPlan
from boardwise.core.presentationspec import PresentationSpec
from boardwise.engines import drawapply, pagecompiler

ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC = ROOT / "tests" / "fixtures" / "doorlock-group-assembler"
SINGLE = SYNTHETIC / "single"

#: The doorlock sheet the recon ran the whole page on (REPORT.md §2.1).
PAGE_BOX = (0.0, 0.0, 1655.0, 1170.0)


def _budget() -> pagecompiler.PageCompileBudget:
    """The page budget these tests judge: the sheet, and a finite short search.

    ``max_variants`` is lowered only to keep the file cheap; nothing else is
    relaxed (the sheet, the title block, the gate and the ranking are the
    production ones).
    """
    return pagecompiler.PageCompileBudget(
        page_box=PAGE_BOX, min_candidates=1, max_candidates=2, max_variants=4,
    )


def _load(directory: Path) -> tuple[CircuitSpec, PresentationSpec, dict[str, Any]]:
    return (
        CircuitSpec.load(directory / "circuit.json"),
        PresentationSpec.load(directory / "presentation.json"),
        drawapply.load_library(directory / "profiles.json"),
    )


#: One compile of the two-group fixture, shared by every assertion that reads it
#: (and captured with the page-level validator wrapped, so the *page* validation
#: can be observed rather than inferred). One compile, many readings.
_CACHE: dict[str, Any] = {}


def _two_group() -> tuple[CircuitSpec, PresentationSpec, dict[str, Any], Any, list]:
    if not _CACHE:
        from boardwise.core import archipelago as core_archipelago

        circuit, spec, book = _load(SYNTHETIC)
        calls: list[tuple[LayoutPlan, PresentationSpec]] = []
        original = core_archipelago.validate_archipelago_plan

        def wrapped(plan, presentation):
            calls.append((plan, presentation))
            return original(plan, presentation)

        core_archipelago.validate_archipelago_plan = wrapped
        try:
            result = pagecompiler.compile_page(circuit, spec, book, _budget())
        finally:
            core_archipelago.validate_archipelago_plan = original
        _CACHE.update(circuit=circuit, spec=spec, book=book, result=result, calls=calls)
    return (
        _CACHE["circuit"], _CACHE["spec"], _CACHE["book"],
        _CACHE["result"], _CACHE["calls"],
    )


# ---------------------------------------------------------------- tiny geometry


def _overlaps(left, right) -> bool:
    return not (
        left[2] <= right[0] or right[2] <= left[0]
        or left[3] <= right[1] or right[3] <= left[1]
    )


def _union(one, other):
    return (
        min(one[0], other[0]), min(one[1], other[1]),
        max(one[2], other[2]), max(one[3], other[3]),
    )


def _points_box(points) -> tuple[float, float, float, float]:
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return (min(xs), min(ys), max(xs), max(ys))


def _holds(box, inner) -> bool:
    return (
        box[0] <= inner[0] and inner[2] <= box[2]
        and box[1] <= inner[1] and inner[3] <= box[3]
    )


# ------------------------------------------------------------------ the page


def test_every_part_is_placed_with_its_declared_group_and_island():
    """Coverage and identity: all six parts, each stamped as the document says."""
    circuit, spec, _book, result, _calls = _two_group()
    assert result.pages, result.render_failures()
    page = result.pages[0]
    plan = page.plan

    declared = {
        part_id: (island.group, island.id)
        for island in spec.islands
        for part_id in island.parts
    }
    stated = {
        part.part_id: (part.group, part.island) for part in plan.parts
    }
    assert set(stated) == {part.id for part in circuit.parts}, (
        "the page places exactly the circuit's parts — no island silently dropped"
    )
    assert stated == declared, "every part carries its declared (group, island)"
    assert [module.id for module in page.modules] == [
        module.id for module in spec.modules
    ], "one page module per declared group, in modules[] order"
    for module in page.modules:
        assert spec.module(module.id) is not None
        assert set(module.parts) == set(spec.module(module.id).parts)
    # the module's own frames are the page's placement, and the plan is the page
    assert plan.source.circuit_sha256 == circuit.sha256()
    assert plan.source.presentation_sha256 == spec.sha256()


def test_no_group_frame_or_island_box_overlaps_another():
    """The groups are regions: two frames on the sheet, islands inside them."""
    _circuit, _spec, book, result, _calls = _two_group()
    page = result.pages[0]
    frames = [module.frame for module in page.modules]
    assert len(frames) == 2
    for index, left in enumerate(frames):
        for right in frames[index + 1:]:
            assert not _overlaps(left, right), (left, right)

    boxes: dict[tuple[str, str], Any] = {}
    for part in page.plan.parts:
        body = pagecompiler._body_box(book[part.symbol_ref], part)
        assert body is not None, part.part_id
        key = (part.group, part.island)
        boxes[key] = body if key not in boxes else _union(boxes[key], body)
    assert len(boxes) == 4, "two groups, two child islands each"
    keys = sorted(boxes)
    for index, left in enumerate(keys):
        for right in keys[index + 1:]:
            assert not _overlaps(boxes[left], boxes[right]), (left, right)
    frame_of = {module.id: module.frame for module in page.modules}
    for (group, _island), box in boxes.items():
        assert _holds(frame_of[group], box), (group, box, frame_of[group])


def test_a_net_shared_by_two_groups_crosses_by_name_never_by_copper():
    """跨组零铜：the shared rail is drawn inside each group, stated at the edge."""
    payload = json.loads((SYNTHETIC / "circuit.json").read_text(encoding="utf-8"))
    payload["nets"] = [
        net for net in payload["nets"] if net["id"] != "3V3_B"
    ]
    for net in payload["nets"]:
        if net["id"] == "3V3":
            net["members"] = ["U1.2", "C2.1", "U2.2", "C4.1"]
    circuit = CircuitSpec.from_dict(payload)
    _c, spec, book = _load(SYNTHETIC)

    result = pagecompiler.compile_page(circuit, spec, book, _budget())
    assert result.pages, result.render_failures()
    page = result.pages[0]
    frames = {module.id: module.frame for module in page.modules}

    segments = [item for item in page.plan.segments if item.net == "3V3"]
    assert segments, "the shared rail is drawn inside the groups"
    for segment in segments:
        box = _points_box(segment.points)
        houses = [name for name, frame in frames.items() if _holds(frame, box)]
        assert len(houses) == 1, (
            "no segment of a cross-group net may leave one group's frame (S-15)",
            segment.points, houses,
        )

    ends = [item for item in page.plan.labels if item.net == "3V3"]
    ends += [item for item in page.plan.power_symbols if item.net == "3V3"]
    for name, frame in frames.items():
        assert any(
            frame[0] <= item.x <= frame[2] and frame[1] <= item.y <= frame[3]
            for item in ends
        ), (
            name,
            "each group states the shared net at its own boundary by name",
        )


def test_different_net_ids_with_the_same_name_stay_two_nets():
    """GND / GND_B: two ids, two drawings, never welded by their text."""
    circuit, _spec, _book, result, _calls = _two_group()
    page = result.pages[0]
    frames = {module.id: module.frame for module in page.modules}
    known = {net.id for net in circuit.nets}
    assert {item.net for item in page.plan.segments} <= known, (
        "the page states no net the circuit does not declare"
    )
    for net_id in ("GND", "GND_B"):
        drawn = [item for item in page.plan.segments if item.net == net_id]
        assert drawn, net_id
        for segment in drawn:
            box = _points_box(segment.points)
            houses = [name for name, frame in frames.items() if _holds(frame, box)]
            assert len(houses) == 1, (net_id, houses)


def test_the_merged_page_is_validated_against_the_whole_archipelago():
    """The page-level re-validation: the merged plan against the full document."""
    circuit, spec, _book, result, calls = _two_group()
    assert result.pages, result.render_failures()
    whole = [
        (plan, presentation) for plan, presentation in calls
        if len(presentation.modules) == 2
    ]
    assert whole, (
        "the page validated its merged partition against the whole presentation, "
        f"not only each group: {[len(p.modules) for _plan, p in calls]}"
    )
    plan, presentation = whole[0]
    assert presentation is spec
    assert {part.part_id for part in plan.parts} == {part.id for part in circuit.parts}
    assert plan.source.circuit_sha256 == circuit.sha256()


# ------------------------------------------------------------- named refusals


def _mutated(mutate) -> PresentationSpec:
    spec = PresentationSpec.load(SYNTHETIC / "presentation.json")
    mutate(spec)
    return spec


def test_a_group_naming_an_unknown_module_is_refused_by_name():
    spec = _mutated(lambda item: setattr(item.islands[0], "group", "ghost"))
    circuit = CircuitSpec.load(SYNTHETIC / "circuit.json")
    result = pagecompiler.compile_page(circuit, spec, profiles={})
    text = result.render_failures()
    assert result.pages == []
    assert "islands[rail_core]" in text, text
    assert "ghost" in text, text


def test_an_island_holding_another_groups_part_is_refused_by_name():
    spec = _mutated(
        lambda item: setattr(item.islands[0], "parts", ["U1", "U2"])
    )
    circuit = CircuitSpec.load(SYNTHETIC / "circuit.json")
    result = pagecompiler.compile_page(circuit, spec, profiles={})
    text = result.render_failures()
    assert result.pages == []
    assert "islands[rail_core]" in text and "U2" in text, text


def test_a_group_with_one_child_island_is_drawn_and_stamped():
    """A single-child-island group is legal: it takes the ordinary path, stamped.

    The single-group island path packs a group's child islands when there are two
    or more; a group that declares exactly **one** child island keeps the ordinary
    layout path, whose `_build_one_variant` stamps that declared island on every
    part (`drawcompiler.py`: `single_archipelago` / `group` / `island_id`). So the
    assembler must draw it, not refuse it — a refusal here would reject a legal
    document and force the spec to split an island that has nothing to split.
    """
    payload = json.loads(
        (SYNTHETIC / "presentation.json").read_text(encoding="utf-8")
    )
    core = next(item for item in payload["islands"] if item["id"] == "rail_core")
    core["parts"] = ["U1", "C1", "C2"]
    payload["islands"] = [
        item for item in payload["islands"] if item["id"] != "rail_decoupling"
    ]
    spec = PresentationSpec.from_dict(payload)
    circuit, book = (
        CircuitSpec.load(SYNTHETIC / "circuit.json"),
        drawapply.load_library(SYNTHETIC / "profiles.json"),
    )

    from boardwise.core import archipelago as core_archipelago

    calls: list[tuple[LayoutPlan, PresentationSpec]] = []
    original = core_archipelago.validate_archipelago_plan

    def wrapped(plan, presentation):
        calls.append((plan, presentation))
        return original(plan, presentation)

    core_archipelago.validate_archipelago_plan = wrapped
    try:
        result = pagecompiler.compile_page(circuit, spec, book, _budget())
    finally:
        core_archipelago.validate_archipelago_plan = original

    assert result.pages, result.render_failures()
    page = result.pages[0]
    declared = {
        part_id: (island.group, island.id)
        for island in spec.islands
        for part_id in island.parts
    }
    stated = {part.part_id: (part.group, part.island) for part in page.plan.parts}
    assert set(stated) == {part.id for part in circuit.parts}
    assert stated == declared, "the one-island group's parts carry its stamp too"
    assert [module.id for module in page.modules] == ["rail", "rail_b"]
    whole = [
        (plan, presentation) for plan, presentation in calls
        if len(presentation.modules) == 2
    ]
    assert whole, "the page-level validation still runs on the whole document"
    assert whole[0][1] is spec
    assert whole[0][0].source.presentation_sha256 == spec.sha256()


# ------------------------------------------------- the single-group anchor


def test_the_single_group_anchor_is_still_drawn_by_the_old_path(tmp_path):
    """单 group 旧几何不变: the island path's own page, byte-equal geometry."""
    single = SINGLE
    circuit = CircuitSpec.load(single / "circuit.json")
    spec = PresentationSpec.load(single / "presentation.json")
    assert pagecompiler.wants_page(spec) is False, (
        "a single-group archipelago is the island compiler's drawing, not a page"
    )
    out = tmp_path / "out1"
    out.mkdir()
    code = cli.main([
        "draw", "compile",
        "--circuit", str(single / "circuit.json"),
        "--presentation", str(single / "presentation.json"),
        "--profiles", str(single / "profiles.json"),
        "--page-box", "0,0,1655,1170",
        "--out", str(out),
    ])
    assert code == 0, f"draw compile exited {code}"
    written = sorted(out.glob("cand1.layout.json"))
    assert written, sorted(path.name for path in out.iterdir())
    fresh = LayoutPlan.load(written[0])
    anchor = LayoutPlan.load(single / "out1" / "cand1.layout.json")
    assert fresh.geometry_sha256() == anchor.geometry_sha256()
    assert (single / "out1" / "cand1.svg").stat().st_size == 10659
