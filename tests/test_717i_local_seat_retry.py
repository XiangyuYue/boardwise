"""717I: a flag whose own lead runs through its glyph backs one branch away.

The 717H stop was measured: with C5 at its ordinary seat, the explicit
``BOOT0_N`` label path has no legal VCC flag seat for ``C5.1`` inside
``FLAG_LEAD_LIMIT`` — the best the old ladder does is put the flag on the pin's
own row past R2, where the lead crosses a foreign pin wall and the flag's own
glyph. 717I lets the *seat* move: when the independent readability gate refuses
a finished plan with ``flag-body-on-wire``, the branch owning the pin at the
other end of that flag's lead is walked outward along its own row, one lattice
step at a time, and rebuilt through the same ``_build_one_variant``.

The generic tests pin the rule, not the MCU: only a violation whose flag lead
ends on a placed branch pin yields a target, and the walk moves only outward,
only in grid steps, stopping on the first complete build that passes.
"""

from dataclasses import dataclass, replace
import json
import math
from pathlib import Path
from types import SimpleNamespace

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile
from boardwise.engines import drawcompiler as dc
from boardwise.engines import readability
from boardwise.engines.drawapply import load_library

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ".tmp_068d1/inputs/mcu/boardwise"
FIXTURE = ROOT / "tests/fixtures/drawapply/library.json"


# ------------------------------------------------- generic seat retry


@dataclass
class _FakePlaced:
    origins: dict
    poses: dict


def _generic_state(
    *, kind="branch", tip=(20.0, 0.0), anchor=(40.0, 0.0),
    lead=((20.0, 0.0), (40.0, 0.0)), violation_kind=None, flag_index=0,
):
    own = SymbolProfile(
        symbol_ref="TC", title="TC", body=(-10.0, -10.0, 10.0, 10.0),
        pins=[SymbolPin(number="1", tip=tip, name="1",
                        direction="left", length=5.0)],
    )
    owner = SymbolProfile(
        symbol_ref="TU", title="TU", body=(-5.0, -5.0, 5.0, 5.0), pins=[],
    )
    profiles = {"P1": own, "U1": owner}
    placed = _FakePlaced(
        origins={"P1": (0.0, 0.0), "U1": (100.0, 0.0)},
        poses={"P1": SymbolPose(0, False), "U1": SymbolPose(0, False)},
    )
    plan = SimpleNamespace(
        power_symbols=[SimpleNamespace(net="SIG", x=anchor[0], y=anchor[1])],
        segments=[SimpleNamespace(net="SIG", points=list(lead))],
    )
    ctx = SimpleNamespace(
        profile=lambda part_id: profiles[part_id],
        slots={"P1": SimpleNamespace(part_id="P1", kind=kind, owner="U1")},
    )
    violations = [SimpleNamespace(
        kind=violation_kind or readability.KIND_FLAG_BODY_ON_WIRE,
        objects=(f"powerSymbols[{flag_index}]", "segments[0]"),
    )]
    return ctx, placed, plan, violations


def test_generic_seat_retry_targets_the_branches_row_not_the_flag(monkeypatch):
    # The direction is the placement's own branch axis (stubbed here); the
    # refusal names only a flag and a lead, never a designator to move.
    monkeypatch.setattr(dc, "_branch_offset_direction", lambda *a, **k: (-1.0, 0.0))
    ctx, placed, plan, violations = _generic_state()
    targets = dc._local_seat_retry_targets(ctx, placed, plan, violations)
    assert targets == [("P1", (-1.0, 0.0))]


@pytest.mark.parametrize("case", [
    {"kind": "core"},            # the part is not a branch of the placement
    {"tip": (25.0, 0.0)},        # the lead's far end is not a placed pin tip
    {"anchor": (45.0, 0.0)},     # the flag anchor is not an end of the lead
    {"violation_kind": "text-overlap"},   # not a flag-glyph refusal
    {"flag_index": 3},           # the violation names no flag the plan has
])
def test_generic_seat_retry_ignores_anything_but_a_branch_flag_lead(
    monkeypatch, case,
):
    monkeypatch.setattr(dc, "_branch_offset_direction", lambda *a, **k: (-1.0, 0.0))
    ctx, placed, plan, violations = _generic_state(**case)
    assert dc._local_seat_retry_targets(ctx, placed, plan, violations) == []


def test_generic_seat_retry_walks_outward_only_and_stops_on_first_accept(
    monkeypatch,
):
    ctx, placed, plan, violations = _generic_state()
    ctx.budget = SimpleNamespace(grid=5.0, time_budget_s=None)
    ctx.time_budget_started = None
    ctx.local_seat_retry_seed = (
        dc._Variant("spacing=1 pose-variant=0", 1.0, 0),
        placed, (), plan, violations,
    )
    monkeypatch.setattr(
        dc, "_local_seat_retry_targets", lambda *a, **k: [("P1", (-1.0, 0.0))],
    )
    calls = []

    def fake_build(ctx_, variant_, fallbacks, *, placement_override=None, **kw):
        calls.append(placement_override.origins["P1"])
        if len(calls) == 3:
            return SimpleNamespace(
                tolerated=(), checked=SimpleNamespace(hard_violations=[]),
                plan=plan,
            ), None, []
        return None, SimpleNamespace(detail="refused"), []

    monkeypatch.setattr(dc, "_build_one_variant", fake_build)
    recorded = []
    result = SimpleNamespace(ranked=[], notes=[])

    def fake_record(ctx_, result_, seen, variant, built, fallbacks, *rest):
        recorded.append(variant.label)
        result_.ranked.append(built)

    monkeypatch.setattr(dc, "_record_built_candidate", fake_record)
    dc._try_local_seat_retry(ctx, result, set(), None, None, None, None, None)
    # outward only (negative x direction from the branch), one grid step each,
    # and nothing is offered after the third build was accepted.
    assert calls == [(-5.0, 0.0), (-10.0, 0.0), (-15.0, 0.0)]
    assert len(recorded) == 1 and "local-seat-retry P1" in recorded[0]


def test_generic_seat_retry_builds_nothing_without_a_target(monkeypatch):
    ctx, placed, plan, violations = _generic_state()
    ctx.budget = SimpleNamespace(grid=5.0, time_budget_s=None)
    ctx.time_budget_started = None
    ctx.local_seat_retry_seed = (
        dc._Variant("spacing=1 pose-variant=0", 1.0, 0),
        placed, (), plan, violations,
    )
    monkeypatch.setattr(dc, "_local_seat_retry_targets", lambda *a, **k: [])
    calls = []
    monkeypatch.setattr(
        dc, "_build_one_variant",
        lambda *a, **k: calls.append(a) or (None, None, []),
    )
    result = SimpleNamespace(ranked=[], notes=[])
    dc._try_local_seat_retry(ctx, result, set(), None, None, None, None, None)
    assert calls == [] and result.ranked == []


def test_generic_seat_retry_checks_wall_clock_before_every_build(monkeypatch):
    ctx, placed, plan, violations = _generic_state()
    ctx.budget = SimpleNamespace(grid=5.0, time_budget_s=1.0)
    ctx.time_budget_started = 0.0
    ctx.local_seat_retry_seed = (
        dc._Variant("spacing=1 pose-variant=0", 1.0, 0),
        placed, (), plan, violations,
    )
    monkeypatch.setattr(
        dc, "_local_seat_retry_targets", lambda *a, **k: [("P1", (-1.0, 0.0))],
    )
    gates = []
    builds = []
    monkeypatch.setattr(
        dc, "_time_budget_gate",
        lambda ctx_, stage, done, planned: gates.append((stage, done, planned)),
    )

    def fake_build(ctx_, variant_, fallbacks, *, placement_override=None, **kw):
        builds.append(placement_override.origins["P1"])
        if len(builds) == 3:
            return SimpleNamespace(
                tolerated=(), checked=SimpleNamespace(hard_violations=[]), plan=plan,
            ), None, []
        return None, SimpleNamespace(detail="refused"), []

    monkeypatch.setattr(dc, "_build_one_variant", fake_build)
    monkeypatch.setattr(
        dc, "_record_built_candidate",
        lambda ctx_, result_, seen, variant, built, fallbacks, *rest: result_.ranked.append(built),
    )
    result = SimpleNamespace(ranked=[], notes=[])
    dc._try_local_seat_retry(ctx, result, set(), None, None, None, None, None)
    assert gates == [("local seat retry", 0, 8),
                     ("local seat retry", 1, 8),
                     ("local seat retry", 2, 8)]
    assert len(builds) == 3


# ------------------------------------------------- MCU integration


_CACHE = {}


def _mcu(explicit):
    if explicit in _CACHE:
        return _CACHE[explicit]
    circuit = CircuitSpec.load(SOURCE / "circuit.json")
    raw = json.loads((SOURCE / "presentation.json").read_text(encoding="utf-8-sig"))
    raw["textPlacement"] = "native-attr"
    if explicit:
        raw["localLabelObligations"] = list(raw.get("localLabelObligations", [])) + [{
            "nets": ["BOOT0_N"], "note": "paired labels for the long two-pin signal",
        }]
    source_raw = json.loads(
        (SOURCE / "presentation.json").read_text(encoding="utf-8-sig")
    )
    presentation = PresentationSpec.from_dict(raw)
    book = load_library(SOURCE / "profiles.json")
    fixture = load_library(FIXTURE)
    book["PWR-VCC_3V3"] = replace(
        fixture["PWR-OUT"], symbol_ref="PWR-VCC_3V3",
        source="tests/fixtures/drawapply/library.json::PWR-OUT fixture alias",
    )
    budget = dc.CompileBudget(page_box=(0, 0, 1170, 825))
    digest_before = presentation.sha256()
    result = dc.compile(circuit, presentation, book, budget)
    state = (circuit, presentation, book, budget, result, digest_before,
             raw, source_raw)
    _CACHE[explicit] = state
    return state


def _point_box_distance(point, box):
    dx = max(box[0] - point[0], 0.0, point[0] - box[2])
    dy = max(box[1] - point[1], 0.0, point[1] - box[3])
    return math.hypot(dx, dy)


def _point_segment_distance(point, start, end):
    dx, dy = end[0] - start[0], end[1] - start[1]
    length2 = dx * dx + dy * dy
    if not length2:
        return math.dist(point, start)
    t = max(0.0, min(1.0, (
        (point[0] - start[0]) * dx + (point[1] - start[1]) * dy
    ) / length2))
    return math.dist(point, (start[0] + t * dx, start[1] + t * dy))


def _segment_box_distance(start, end, box):
    if readability._first_box_crossing([start, end], box, exempt_ends=()) is not None:
        return 0.0
    corners = [(box[0], box[1]), (box[0], box[3]),
               (box[2], box[1]), (box[2], box[3])]
    return min(
        _point_box_distance(start, box), _point_box_distance(end, box),
        *(_point_segment_distance(point, start, end) for point in corners),
    )


def _on_straight_segment(point, start, end):
    if abs(start[0] - end[0]) <= 1e-9:
        return (abs(point[0] - start[0]) <= 1e-9
                and min(start[1], end[1]) - 1e-9 <= point[1]
                <= max(start[1], end[1]) + 1e-9)
    if abs(start[1] - end[1]) <= 1e-9:
        return (abs(point[1] - start[1]) <= 1e-9
                and min(start[0], end[0]) - 1e-9 <= point[0]
                <= max(start[0], end[0]) + 1e-9)
    return False


def _assert_mcu_candidate(explicit):
    (circuit, presentation, book, budget, result, digest_before,
     raw, source_raw) = _mcu(explicit)
    # The functional partition is the input's: nothing here rewrites modules
    # or islands, and the decoupling order is still C1..C5 on one row.
    assert raw["modules"] == source_raw["modules"]
    assert raw["islands"] == source_raw["islands"]
    assert {part.part_id for part in result.candidates[0].parts} == {
        "C1", "C2", "C3", "C4", "C5", "C6", "R1", "R2", "U1",
    }

    assert result.ok, [str(f) for f in result.failures]
    assert len(result.candidates) == 1
    plan = result.candidates[0]
    gate = readability.check(plan, circuit, presentation, book,
                             page_box=budget.page_box)
    assert not gate.hard_violations, [v.render() for v in gate.hard_violations]
    assert not gate.grammar_findings, [str(v) for v in gate.grammar_findings]
    assert not plan.evidence.hard_violations
    assert not plan.evidence.grammar_findings
    assert any("local_seat_retry_attempts=" in note for note in result.notes)

    netlist = readability.derive_netlist(plan, book)
    expected = {net.id: set(net.members) for net in circuit.nets}
    expected["GND"].add("U1.63")
    expected["VCC_3V3"].add("U1.64")
    joined = set().union(*expected.values())
    for net in circuit.nets:
        for pin in net.members:
            assert set(netlist.group_of(pin)) == expected[net.id], (net.id, pin)
    unmentioned = set(netlist.pin_points) - joined
    assert len(netlist.wired_pins) == 28
    assert len(unmentioned) == 52
    assert not circuit.nc

    placed = {part.part_id: part
              for part in readability._placed_parts(plan, book)}
    xs = [placed[part_id].x for part_id in ("C1", "C2", "C3", "C4", "C5")]
    assert xs == sorted(xs, reverse=True) and len(set(xs)) == len(xs)
    assert len({placed[part_id].y for part_id in ("C1", "C2", "C3", "C4")}) == 1

    # BOOT0_N: exactly two labels on two short same-axis carriers, one pin each.
    labels = [label for label in plan.labels if label.net == "BOOT0_N"]
    carriers = [segment for segment in plan.segments if segment.net == "BOOT0_N"]
    assert len(plan.labels) == 2 and len(labels) == 2 and len(carriers) == 2
    boot_tips = {dc._key(netlist.pin_points[name])
                 for name in ("R2.1", "U1.12")}
    anchor_keys = {dc._key((label.x, label.y)) for label in labels}
    touched = set()
    for segment in carriers:
        assert len(segment.points) == 2, segment.points
        ends = {dc._key(point) for point in segment.points}
        pin_hits = ends & boot_tips
        assert len(pin_hits) == 1, (segment.points, pin_hits)
        assert len(ends & anchor_keys) == 1, (segment.points, anchor_keys)
        stretch = (abs(segment.points[1][0] - segment.points[0][0])
                   + abs(segment.points[1][1] - segment.points[0][1]))
        assert 0.0 < stretch <= 2.0 * budget.grid, segment.points
        pin_key = next(iter(pin_hits))
        member = next(name for name in ("R2.1", "U1.12")
                      if dc._key(netlist.pin_points[name]) == pin_key)
        part_id, _, token = member.partition(".")
        part = placed[part_id]
        escape = dc._pin_escape(
            book[part.symbol_ref], token, SymbolPose(part.rotation, part.mirror),
        )
        tip = netlist.pin_points[member]
        other = (segment.points[1] if dc._key(segment.points[0]) == pin_key
                 else segment.points[0])
        leg = (other[0] - tip[0], other[1] - tip[1])
        assert abs(leg[0] * escape[1] - leg[1] * escape[0]) <= 1e-9
        assert leg[0] * escape[0] + leg[1] * escape[1] >= budget.grid - 1e-9
        touched.add(member)
    assert touched == {"R2.1", "U1.12"}
    assert not any(boot_tips <= {dc._key(point) for point in seg.points}
                   for seg in carriers)

    # NRST_N stays one continuous straight wire joining all three pins.
    nrst = [segment for segment in plan.segments if segment.net == "NRST_N"]
    assert len(nrst) == 1 and len(nrst[0].points) == 2, nrst
    start, end = nrst[0].points
    for name in ("R1.2", "C6.1", "U1.7"):
        assert _on_straight_segment(
            netlist.pin_points[name], start, end,
        ), (name, netlist.pin_points[name], nrst[0].points)

    # C5.1's own VCC flag: a near-end flag inside the budget, first leg on the
    # pin's outward axis, clear of every foreign pin wall, >= 2 from R2's body.
    tip = netlist.pin_points["C5.1"]
    c5 = placed["C5"]
    escape = dc._pin_escape(
        book[c5.symbol_ref], "1", SymbolPose(c5.rotation, c5.mirror),
    )
    flag_anchors = {(symbol.x, symbol.y) for symbol in plan.power_symbols}
    leads = [
        segment for segment in plan.segments
        if segment.net == "VCC_3V3" and len(segment.points) >= 2
        and dc._key(tip) in {dc._key(segment.points[0]),
                             dc._key(segment.points[-1])}
        and ({dc._key(segment.points[0]), dc._key(segment.points[-1])}
             & {dc._key(anchor) for anchor in flag_anchors})
    ]
    assert len(leads) == 1
    points = list(leads[0].points)
    if dc._key(points[0]) != dc._key(tip):
        points.reverse()
    assert dc._key(points[0]) == dc._key(tip)
    anchor = points[-1]
    assert anchor in flag_anchors
    assert abs(anchor[1] - tip[1]) <= budget.flag_lead_limit
    assert (abs(anchor[0] - tip[0]) + abs(anchor[1] - tip[1])
            <= budget.flag_lead_limit)
    assert max(abs(point[1] - tip[1]) for point in points) <= budget.flag_lead_limit
    first, second = points[0], points[1]
    leg = (second[0] - first[0], second[1] - first[1])
    along = leg[0] * escape[0] + leg[1] * escape[1]
    across = abs(leg[0] * escape[1] - leg[1] * escape[0])
    assert across <= 1e-9 and along >= budget.grid - 1e-9, (points, escape)

    foreign = []
    for part in plan.parts:
        if part.part_id == "C5":
            continue
        walls = dc._pin_walls(
            book[part.symbol_ref], SymbolPose(part.rotation, part.mirror),
            (part.x, part.y),
        )
        for a, b in zip(points, points[1:]):
            for wall in walls:
                if dc._segment_hits_box(a, b, wall):
                    foreign.append((part.part_id, wall, (a, b)))
    assert not foreign, foreign

    r2_body = placed["R2"].body
    gaps = [_segment_box_distance(a, b, r2_body)
            for a, b in zip(points, points[1:])]
    assert min(gaps) >= dc.LEAD_BODY_CLEARANCE, (gaps, points)

    if explicit:
        assert result.label_fallbacks == []
    else:
        assert plan.source.presentation_sha256 == digest_before
        assert [fallback.net for fallback in result.label_fallbacks] == ["BOOT0_N"]
        fallback = result.label_fallbacks[0]
        assert fallback.stage == dc.AUTO_LOCAL_LABEL_STAGE
        assert "needs 3 bends" in fallback.reason, fallback.reason
        assert any(
            note.startswith(dc.AUTO_LOCAL_LABEL_NOTE_PREFIX)
            and "BOOT0_N" in note for note in plan.notes
        )


def test_mcu_auto_path_derives_labels_and_accepts_the_seat_retry():
    _assert_mcu_candidate(explicit=False)


def test_mcu_explicit_boot0_labels_accept_the_same_seat_retry():
    _assert_mcu_candidate(explicit=True)
