"""700Q S-21: a boundary name keeps the style spec's text gap from another name.

The contract this file pins, and nothing else:

* A label/flag the island places is a **statement**.  Two *different* statements
  are not clear when their static boxes are closer than
  :data:`readability.SOFT_FLOOR_TEXT_GAP` (2 canvas units) — edge to edge, so a
  shared edge is gap 0, not "no overlap" (``_overlaps`` is strict-inward).
  Two names of the **same net** are one statement (the gate's own text-identity
  skip), so two blobs of one net may still touch.
* The new rule lives in the **existing** nine-key candidate cost (key index 7,
  the ``occupied`` key) and nowhere else: ``_overlaps`` keeps its strict meaning,
  the six ``_stub_leg_hits`` flags keep their order, and the host-row key (index
  8) is untouched, because the formal S-21 ruler excludes host-printed rows.
* ``_add_boundary_names`` records every placed statement in
  ``(net_id, Box)`` form and **truncates that list with the other seven lists**
  when a failed attempt is rolled back, so a refused anchor cannot wall in the
  next one.
* A net with no clear way out still takes the least-damaging answer and says so
  in a note — the floor is never "clear" by pretending.

Scope: ``islandlayout`` only.  No pose, feedback crossing, native art, netlist,
island ownership, page box, threshold or text content is changed here.

Measured page facts (evidence/700q/statement-gap/): the P5 main-path variant's
S-21 pair is ``LED_A``'s label box and the ``SEC_GND`` flag box, sharing the
edge at y=295.  This file asserts the pair is separated on both the original
700N document and the variant, while the variant keeps its single feedback
crossing and the original keeps S-11's two crossings.
"""

from __future__ import annotations

from pathlib import Path

from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.layoutplan import LayoutSource
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import (
    SymbolPin, SymbolPose, SymbolProfile, flag_glyph_box,
)
from boardwise.engines import drawapply, drawcompiler, islandlayout as il
from boardwise.engines import readability

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_700N = ROOT / "evidence" / "700n"
VARIANT = ROOT / "evidence" / "700q" / "main-path-anchor" / "p5-main-paths.presentation.json"

#: The S-21 pair measured on the rejected page: the label's static box ...
LED_A_BOX = (509.354, 295.0, 532.0, 305.0)
#: ... and the flag's static box.  They share y=295, i.e. ``box_gap == 0``.
SEC_GND_BOX = (514.5, 275.5, 535.5, 295.0)

#: A fixed name box for the direct unit cases: ``_name_box`` is monkeypatched to
#: it so the candidate's static box does not move with the compass direction and
#: the gap under test is the only variable.
FIXED_BOX = (100.0, 100.0, 120.0, 110.0)
TIP = (90.0, 105.0)
PIN = il.IslandPin("U1", "1")


# ------------------------------------------------------------ direct unit cases


def _unit_inputs():
    profile = SymbolProfile(
        symbol_ref="R_GAP",
        body=(95.0, 95.0, 110.0, 115.0),
        pins=[SymbolPin(number="1", tip=TIP, direction="left", length=10.0)],
    )
    circuit = CircuitSpec(
        parts=[SpecPart(id="U1", symbol_ref="R_GAP")],
        nets=[SpecNet(id="N_A", cls="signal", members=["U1.1"])],
    )
    field = il._Field(extents=(), bodies=(), pins=(), leads=())
    return {"R_GAP": profile}, circuit, field


def _name(monkeypatch, statements=(), gap=readability.SOFT_FLOOR_TEXT_GAP):
    """Run the production entry once, with the candidate box held fixed."""
    monkeypatch.setattr(il, "_name_box", lambda *args, **kwargs: FIXED_BOX)
    book, circuit, field = _unit_inputs()
    block = il.IslandBlock(island_id="gap", role="test", anchor="U1")
    clear = il._name_one_net(
        block, il.IslandNet("N_A", (PIN,), crossing=True), [PIN],
        tips={PIN: TIP}, poses={"U1": SymbolPose(rotation=0)}, book=book,
        circuit=circuit, field=field, others=(), budget=il.IslandBudget(),
        occupied=[], own_runs=[], hard_boxes=[], foreign_runs=[],
        ground_domains=frozenset(), single_pin=False, attach_hint=PIN,
        statement_boxes=list(statements), statement_gap=gap,
    )
    return clear, block


def test_a_foreign_statement_sharing_an_edge_is_not_clear(monkeypatch):
    """``LED_A`` × ``SEC_GND``: gap 0 was "clear" because ``_overlaps`` is strict."""
    touch = (100.0, 90.0, 120.0, 100.0)
    clear, block = _name(monkeypatch, [("SEC_GND", touch)])
    assert clear is False, (
        "a different net's statement touching this name's box is S-21's base case, "
        "not a clear candidate"
    )
    assert block.labels and block.labels[0].bbox == FIXED_BOX
    assert any("no clear way out" in note for note in block.notes), block.notes


def test_a_foreign_statement_inside_the_floor_is_not_clear(monkeypatch):
    """1.5 units is inside the spec's 2-unit floor."""
    near = (100.0, 88.5, 120.0, 98.5)
    clear, _block = _name(monkeypatch, [("SEC_GND", near)])
    assert clear is False


def test_a_foreign_statement_at_the_floor_is_clear(monkeypatch):
    """2 units is exactly the style spec's floor: legal, not a finding."""
    clear, block = _name(monkeypatch, [("SEC_GND", (100.0, 88.0, 120.0, 98.0))])
    assert clear is True, block.notes
    assert block.labels and block.labels[0].bbox == FIXED_BOX


def test_the_same_net_is_one_statement_and_may_touch(monkeypatch):
    """The gate skips two rows with the same text; a second blob may touch."""
    touch = (100.0, 90.0, 120.0, 100.0)
    clear, block = _name(monkeypatch, [("N_A", touch)])
    assert clear is True, block.notes


def test_a_failed_attempt_rolls_the_statement_list_back(monkeypatch):
    """The list grows only for names actually kept — the next anchor sees one."""
    book, circuit, field = _unit_inputs()
    pin2 = il.IslandPin("U2", "1")
    profile2 = SymbolProfile(
        symbol_ref="R_GAP2",
        body=(195.0, 95.0, 210.0, 115.0),
        pins=[SymbolPin(number="1", tip=(190.0, 105.0), direction="left", length=10.0)],
    )
    book["R_GAP2"] = profile2
    circuit = CircuitSpec(
        parts=[
            SpecPart(id="U1", symbol_ref="R_GAP"),
            SpecPart(id="U2", symbol_ref="R_GAP2"),
        ],
        nets=[
            SpecNet(id="N_A", cls="signal", members=["U1.1"]),
            SpecNet(id="N_B", cls="signal", members=["U2.1"]),
        ],
    )
    named = (
        il.IslandNet("N_A", (PIN,), crossing=True),
        il.IslandNet("N_B", (pin2,), crossing=True),
    )
    subgraph = il.IslandSubgraph(
        island_id="gap", role="test", parts=("U1", "U2"), nets=named,
    )
    block = il.IslandBlock(island_id="gap", role="test", anchor="U1")
    seen: list[tuple[str, tuple[tuple[str, tuple[float, ...]], ...]]] = []

    def fake(block, net, pins, **kwargs):
        boxes = kwargs["statement_boxes"]
        assert kwargs["statement_gap"] == readability.SOFT_FLOOR_TEXT_GAP
        seen.append((net.net_id, tuple(boxes)))
        boxes.append((net.net_id, (0.0, 0.0, 1.0, 1.0)))
        # First attempt is refused; the fallback and the second anchor succeed.
        return len(seen) >= 2

    monkeypatch.setattr(il, "_name_one_net", fake)
    il._add_boundary_names(
        block, subgraph,
        tips={PIN: TIP, pin2: (190.0, 105.0)},
        poses={"U1": SymbolPose(rotation=0), "U2": SymbolPose(rotation=0)},
        book=book, circuit=circuit, field=field, extents={},
        budget=il.IslandBudget(),
    )
    assert [name for name, _boxes in seen] == ["N_A", "N_A", "N_B"], seen
    assert seen[0][1] == (), "the first attempt starts with no statement"
    assert seen[1][1] == (), (
        "the refused attempt's own statement must be truncated before the fallback"
    )
    assert seen[2][1] == (("N_A", (0.0, 0.0, 1.0, 1.0)),), (
        "the next anchor sees exactly the one statement that was kept"
    )


# ------------------------------------------------------------- page-level facts


def _load(spec_path: Path):
    circuit = CircuitSpec.load(EVIDENCE_700N / "synthetic.circuit.json")
    spec = PresentationSpec.load(spec_path)
    book = drawapply.load_library(EVIDENCE_700N / "synthetic.profiles.json")
    budget = drawcompiler.CompileBudget(page_box=(0.0, 0.0, 1170.0, 825.0))
    return circuit, spec, book, budget


def _page_with_check(spec_path: Path):
    circuit, spec, book, budget = _load(spec_path)
    page = il.island_page(
        circuit, spec, book,
        budget=il.IslandBudget(),
        page_budget=il.PageBudget(
            grid=budget.grid, page_box=budget.page_box,
            keepouts=drawcompiler._island_keepouts(budget),
            sheet_attrs=budget.sheet_attrs,
        ),
    )
    plan = page.plan(source=LayoutSource(
        circuit_sha256=circuit.sha256(), presentation_sha256=spec.sha256(),
    ))
    checked = readability.check(
        plan, circuit, spec, book, page_box=budget.page_box,
    )
    return plan, checked, circuit, book


def _part(plan, part_id: str):
    return next(placed for placed in plan.parts if placed.part_id == part_id)


def _floor(plan, checked, book):
    return readability.soft_floor_violations(plan, checked.soft_metrics, book)


def test_the_variant_page_has_no_s21_text_gap():
    """The measured pair is separated; S-11 is already gone on this variant."""
    plan, checked, _circuit, book = _page_with_check(VARIANT)
    floor = _floor(plan, checked, book)
    assert checked.hard_violations == [], checked.hard_violations
    assert [item.split(":")[0] for item in floor] == [], floor
    labels = [label for label in plan.labels if label.net == "LED_A"]
    flags = [symbol for symbol in plan.power_symbols if symbol.net == "SEC_GND"]
    assert labels and flags, "the measured pair must still be on the page"
    for symbol in flags:
        profile = book[symbol.symbol_ref]
        glyph = flag_glyph_box(
            profile, rotation=symbol.rotation, anchor=(symbol.x, symbol.y),
        )
        assert glyph is not None
        for label in labels:
            assert il.box_gap(label.bbox, glyph) >= readability.SOFT_FLOOR_TEXT_GAP, (
                f"LED_A's name still touches SEC_GND's flag: {label.bbox} vs {glyph}"
            )
    assert len(checked.soft_reasons.get("crossings", [])) == 1, (
        "the variant keeps only the feedback crossing"
    )


def test_the_original_page_drops_s21_but_keeps_s11_and_q1_rot0():
    """The off-default document loses only the text gap, not its crossings."""
    plan, checked, _circuit, book = _page_with_check(
        EVIDENCE_700N / "synthetic.presentation.json"
    )
    floor = _floor(plan, checked, book)
    kinds = [item.split(":")[0] for item in floor]
    assert "S-21" not in kinds, floor
    assert "S-11" in kinds, floor
    assert checked.hard_violations == [], checked.hard_violations
    q1 = _part(plan, "Q1")
    assert (q1.rotation, q1.mirror) == (0.0, False), (
        "the original declares no chain; Q1 keeps its old pose"
    )
