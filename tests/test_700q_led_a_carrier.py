"""700Q: `LED_A`'s name on P5 is carried by a flat, two-leg wire out of `U5.1`.

Measured on 700N's rejected page (`evidence/700n/rejected.page.plan.json`): the
boundary stub for `LED_A` at `U5.1` ran **straight down** 94 units,
`(560,285) → (560,379)`, through `SEC_SW`'s name row, and the host printed the
name rotated — the page's two remaining hard findings were exactly that one wire:

* `[text-on-wire] labels[1] 'SEC_SW' ... crossed by segments[5] (net LED_A)`;
* `[name-row-vertical] segments[5] 'LED_A' ... printed along the vertical run`.

The cause was not a missing preference: **every straight candidate was refused**,
so `_name_one_net`'s `clear` list was empty and the S-20 bend repair (written to
run only on an answer the search already called clear) never ran.  On this pin the
walls are close: `SEC_GND`'s flag glyph is 25 units to the left, `U5.1`'s own lead
line is to the right (700P), `U5.2` sits 20 above, and `SEC_SW`'s name row starts
25 below — so the only clean carrier bends **before** that row, at 15, which the
30/62/94 rung ladder never visits.

700Q therefore lets the search start a bend from the least-damaging fallback when
no straight answer is clear, walking the corner along the **grid**, and keeps the
bend only when the whole two-leg path is clear on every key and ranks strictly
better than the fallback it replaces.

These tests are the readings, not the report text: the carrier itself, the row the
host prints for it, the label's own pin, and the page's netlist.  They are pinned
against `evidence/700n/synthetic.*` (read-only); nothing here edits that evidence.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from boardwise.core import textmetrics as tm
from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.engines import drawapply, drawcompiler, islandlayout as il, readability

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence" / "700n"

#: The two endpoints the rejected page's `LED_A` stub ran between.
REJECTED_STUB = ((560.0, 285.0), (560.0, 379.0))

#: `SEC_SW`'s own label on this page, before and after this batch: it is the net
#: this batch's wire used to cross, and it may not be moved to make a test pass.
SEC_SW_LABEL = {"x": 525.0, "y": 315.0, "bbox": (533.0, 310.0, 563.1874485165794, 320.0)}


def _load():
    circuit = CircuitSpec.load(EVIDENCE / "synthetic.circuit.json")
    spec = PresentationSpec.load(EVIDENCE / "synthetic.presentation.json")
    book = drawapply.load_library(EVIDENCE / "synthetic.profiles.json")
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


@pytest.fixture(scope="module")
def built():
    circuit, spec, book, budget = _load()
    page = _page(circuit, spec, book, budget)
    return page, circuit, spec, book, budget


def _labels_at(page, part_id: str):
    return [
        (block, label)
        for block in page.blocks
        for label in block.labels
        if label.net == "LED_A" and label.part_id == part_id
    ]


def _carrier(block, label) -> list[tuple[float, float]]:
    """The one segment of this label's net the label sits at an end of."""
    segments = [
        segment for segment in block.segments
        if segment.net == label.net
        and (tuple(segment.points[-1]) == (label.x, label.y)
             or tuple(segment.points[0]) == (label.x, label.y))
    ]
    assert len(segments) == 1, (label.net, label.part_id, (label.x, label.y))
    return [tuple(point) for point in segments[0].points]


def _flat(points) -> bool:
    """Does the host print this name flat?  Read off the run, not the box.

    `readability` and the render both use `wire_name_box`, which rows a wire's name
    along its **longest straight run**; `tm._straight_runs` is that splitter.  It is
    called here instead of `islandlayout._longest_run` so the code under test does
    not mark its own homework.
    """
    runs = tm._straight_runs([tuple(point) for point in points])
    if not runs:
        return False
    a, b = max(runs, key=lambda run: math.dist(run[0], run[1]))
    return abs(a[1] - b[1]) <= 1e-9


def _pins(page, circuit, book):
    plan = page.plan()
    poses = {
        part.part_id: il.SymbolPose(
            rotation=float(part.rotation), mirror=bool(part.mirror),
        )
        for part in plan.parts
    }
    origins = {part.part_id: (part.x, part.y) for part in plan.parts}
    return il._tips(book, circuit, poses, origins), plan


# ------------------------------------------------------------------- the tests


def test_led_a_is_carried_flat_by_a_bend_before_the_sec_sw_row(built) -> None:
    """The reading of the drawn carrier — a bend, not an upright stub.

    The vertical leg is 15 and stops at `y = 300`, i.e. **above** `SEC_SW`'s row
    (top edge 310); the horizontal leg is 20, so the host's longest run is the flat
    one.  Anything that drops the grid corner (or the whole fallback bend) takes the
    carrier back to the 94-long upright stub and this test goes red.
    """
    page, circuit, _spec, book, _budget = built
    labels = _labels_at(page, "U5")
    assert len(labels) == 1, [label.net for _b, label in labels]
    block, label = labels[0]

    tips, _plan = _pins(page, circuit, book)
    tip = tuple(tips[il.IslandPin("U5", "1")])
    points = _carrier(block, label)
    assert points[0] == tip == (560.0, 285.0), points
    assert points[-1] == (label.x, label.y), points
    assert len(points) == 3, (
        "LED_A is not on a two-leg carrier; the search fell back to a straight "
        f"stub: {points}"
    )
    assert _flat(points), (
        f"the host still rows LED_A's name upright: {points}, "
        f"row {tm.wire_name_box(points, label.net)}"
    )

    vertical = abs(points[1][1] - points[0][1])
    horizontal = abs(points[2][0] - points[1][0])
    assert points[0][0] == points[1][0] and points[1][1] == points[2][1], points
    assert vertical == 15.0 and horizontal == 20.0, (vertical, horizontal, points)
    assert horizontal > vertical, (
        "the flat leg must be strictly the longer run, or `max` keeps the vertical "
        f"one: {points}"
    )
    assert points[1][1] < SEC_SW_LABEL["bbox"][1], (
        "the corner must sit above SEC_SW's name row, which is what makes this a "
        f"bend *before* the wall: corner {points[1]}, row top {SEC_SW_LABEL['bbox'][1]}"
    )


def test_the_rejected_upright_stub_and_its_text_on_wire_are_gone(built) -> None:
    """The old 94-unit stub, and the crossing it caused, no longer exist.

    `SEC_SW`'s own label is pinned unchanged in the same test: the text-on-wire
    finding disappears because the **wire moved**, not because the text did.
    """
    page, circuit, spec, book, budget = built
    plan = _pins(page, circuit, book)[1]

    led_a = [
        [tuple(point) for point in segment.points]
        for segment in plan.segments if segment.net == "LED_A"
    ]
    assert [tuple(point) for point in REJECTED_STUB] not in led_a, led_a

    bbox = SEC_SW_LABEL["bbox"]
    crossing = []
    for segment in plan.segments:
        if segment.net == "SEC_SW":
            continue
        for a, b in zip(segment.points, segment.points[1:]):
            if _crosses(tuple(a), tuple(b), bbox):
                crossing.append((segment.net, (tuple(a), tuple(b))))
    assert crossing == [], (
        "a wire still runs through SEC_SW's name row: "
        f"{crossing} (SEC_SW's label is at {SEC_SW_LABEL})"
    )

    sec_sw = [(label.x, label.y) for label in plan.labels if label.net == "SEC_SW"]
    assert (SEC_SW_LABEL["x"], SEC_SW_LABEL["y"]) in sec_sw, sec_sw
    boxes = [
        tuple(round(value, 6) for value in label.bbox)
        for label in plan.labels if label.net == "SEC_SW"
    ]
    assert tuple(round(value, 6) for value in bbox) in boxes, boxes

    checked = readability.check(
        plan, circuit, spec, book, page_box=budget.page_box,
    )
    rendered = [finding.render() for finding in checked.hard_violations]
    assert [text for text in rendered if "name-row-vertical" in text] == [], rendered
    assert [text for text in rendered if "text-on-wire" in text] == [], rendered


def test_the_bend_does_not_join_or_split_a_net(built) -> None:
    """Same netlist as the source: the two known NC singletons, nothing else.

    A bent stub is still a stub of its own net; the reading is the derived groups,
    so a wire that accidentally landed on another net would show up here.
    """
    page, circuit, _spec, book, _budget = built
    plan = _pins(page, circuit, book)[1]
    derived = readability.derive_netlist(plan, book)
    expected = {frozenset(net.members) for net in circuit.nets}
    got = {frozenset(group) for group in derived.groups}
    assert got - expected == {frozenset({"T1.9"}), frozenset({"T1.10"})}, (
        "the page's groups changed beyond the two NC single-pin nets 700N already "
        f"reported: {sorted(sorted(g) for g in got - expected)}"
    )
    assert expected - got == set(), [sorted(g) for g in expected - got]


def _crosses(a, b, box) -> bool:
    """Does the Manhattan run `a-b` meet the **open interior** of `box`?"""
    x0, y0, x1, y1 = box
    if abs(a[0] - b[0]) <= 1e-9:                      # vertical run
        return (x0 + 1e-6 < a[0] < x1 - 1e-6
                and min(a[1], b[1]) + 1e-6 < y1
                and max(a[1], b[1]) - 1e-6 > y0)
    if abs(a[1] - b[1]) <= 1e-9:                      # horizontal run
        return (y0 + 1e-6 < a[1] < y1 - 1e-6
                and min(a[0], b[0]) + 1e-6 < x1
                and max(a[0], b[0]) - 1e-6 > x0)
    return False
