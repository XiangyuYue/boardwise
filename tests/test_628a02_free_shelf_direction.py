"""628A-02-layout / G2: a free part's shelf stands on the chain's **signed** end.

Before this batch ``_chain_and_shelf_layout`` wrote ``shelf_y = axial`` — the
chain's *length*, which is always positive — while the chain itself is laid out
at ``progress * axial``.  On the real P5 documents (``progress=(0, -1)``, tail
``U5`` at ``(0, -640)``) that mirrored the shelf to the **top** of the page: the
only free part, ``R9``, landed at ``(50, +540)`` and ``LED_A`` had to run 1560
units for a one-resistor branch.  The docstrings already said "past the chain"
and "the row shelf **below**"; the arithmetic said otherwise.

The contract pinned here is one line of mechanism, measured on the finished
layout rather than on any return value:

* ``shelf_y`` is the **y of** ``progress * axial`` — negative down the page,
  positive up, zero along a row — so the free part stays past the chain's end in
  every reading, and never at ``+axial`` again;
* every other origin is untouched (the shelf is the only thing that moves);
* ``R9`` keeps the grammar's own verdict (``kind == "free"``), the flag census
  keeps the P5 numbers, and ``LED_A`` stops being the page's longest wire.

The P5 input is rebuilt from the repo's own fixtures — the same recipe
``.tmp_628a02_draw/build_inputs.py`` used — so no ignored directory is a test
dependency.
"""

from __future__ import annotations

import dataclasses
import functools
import pathlib

import pytest

from boardwise.core.circuitspec import CircuitSpec  # noqa: F401  (typing/documentation)
from boardwise.core.symbolprofile import SymbolProfile
from boardwise.engines import drawcompiler as dc
from boardwise.engines.grammar import bind as bind_grammar

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPECS = ROOT / "blocklib" / "specs"

#: The rung the P5 reconnaissance measured (spacing 2.2, second pose).  Pinned by
#: construction: the assertions are about direction, not about which rung wins.
VARIANT = dc._Variant(label="spacing=2.2 pose-variant=1", scale=2.2, pose_index=1)

#: Origins after ``_chain_and_shelf_layout`` on the buggy baseline, P5, rung
#: above.  ``R9`` is deliberately absent: it is the one origin this batch may
#: move, and it is asserted separately.
BASELINE_ORIGINS = {
    "C11": (20.0, -290.0),
    "C7": (-315.0, -30.0),
    "D3": (0.0, -210.0),
    "D7": (-180.0, 30.0),
    "Q1": (0.0, -380.0),
    "R5": (0.0, -520.0),
    "R7": (20.0, -430.0),
    "R8": (20.0, -660.0),
    "T1": (0.0, 0.0),
    "U4": (150.0, -520.0),
    "U5": (0.0, -640.0),
}


def _p5_documents():
    """The declared-P5 circuit, presentation and measured book.

    Same three documents the 628A-02-draw batch compiled: ``test_113``'s flyback
    presentation, ``test_628a02_winding_declaration``'s P5 circuit (the batch's
    winding declaration) and the flag glyphs of the repo's own library.  Only the
    two P5-specific rail names are renamed; nothing is measured here.
    """
    import test_113_flyback_grammar as t113
    import test_628a02_winding_declaration as case
    from boardwise.core.presentationspec import PresentationSpec
    from boardwise.engines import drawapply

    circuit = case._p5("A15", case.P5_WINDINGS)
    doc = t113.flyback_presentation().to_jsonable()
    doc["portRoles"] = {"VOUT": "output", "HVDC": "input"}
    presentation = PresentationSpec.from_dict(doc)
    profile_docs = [profile.to_jsonable() for profile in t113.library().values()]
    flag_book = drawapply.load_library(SPECS / "flyback_uc3845.library.json")
    for ref in ("PWR-GND", "PWR-PGND", "PWR-SEC_GND", "PWR-HVDC"):
        profile_docs.append(flag_book[ref].to_jsonable())
    for ref in ("PWR-VOUT", "PWR-A15"):
        flag_doc = flag_book["PWR-SEC_12V"].to_jsonable()
        flag_doc["symbolRef"] = ref  # one measured glyph, a P5 net name
        profile_docs.append(flag_doc)
    book = {}
    for entry in profile_docs:
        profile = SymbolProfile.from_dict(entry)
        book[profile.symbol_ref] = profile
    return circuit, presentation, dc._profile_book(book)


@functools.lru_cache(maxsize=1)
def _p5_context():
    """P5 through the production ``_prepare`` — the stage the shelf lives after."""
    circuit, presentation, book = _p5_documents()
    binding = bind_grammar(circuit, presentation, book)
    assert binding.ok, [item.detail for item in binding.failures]
    prepared = dc._prepare(circuit, presentation, binding, book, dc.CompileBudget())
    assert prepared.context is not None, [f.detail for f in prepared.failures]
    return prepared.context


def _origins(progress=None):
    """P5's origins after the shelf layout, optionally with the chain re-pointed.

    ``progress`` is the direction the chain runs; ``None`` keeps the documents'
    own reading.  Re-pointing it on the real context runs the **same** production
    function over the same slots, boxes and poses, which is the only way to state
    "down/up/along-a-row" without a second, hand-built layout fixture.
    """
    ctx = _p5_context()
    if progress is not None:
        ctx = dataclasses.replace(ctx, progress=progress)
    layout = dc._chain_and_shelf_layout(ctx, VARIANT)
    assert not isinstance(layout, dc.GrammarFailure), layout.detail
    return layout[0]


# ============================================ the defect, measured on the page


def test_p5_free_part_stands_past_the_chain_tail():
    """``R9`` must end up **below** the chain's last part, not mirrored above it.

    Baseline: ``R9`` at ``(50, +540)`` while the chain ends at ``U5 (0, -640)`` —
    the free part sat on the opposite end of the page, which is what made
    ``LED_A`` 1560 units long.  The shelf is the only thing this batch moves, so
    the assertion is the relation between two finished origins.
    """
    ctx = _p5_context()
    origins = _origins()
    assert ctx.progress == (0.0, -1.0), ctx.progress
    tail = origins[ctx.chain[-1]]
    assert origins["R9"][1] < tail[1], (
        "the free shelf must stand past the chain's end: R9 is at "
        f"{origins['R9']} and the chain tail {ctx.chain[-1]} at {tail}"
    )
    assert origins["R9"][1] < min(origins[part][1] for part in ctx.chain), (
        "R9 is not past the whole chain: "
        f"{[(part, origins[part]) for part in ctx.chain]}"
    )
    # The column the shelf starts in is not part of this defect: x is unchanged.
    assert origins["R9"][0] == 50.0, origins["R9"]


def test_p5_shelf_moves_nothing_but_the_free_part():
    """Every other origin is byte-identical to the baseline this batch inherited."""
    origins = _origins()
    assert set(origins) == set(BASELINE_ORIGINS) | {"R9"}, sorted(origins)
    moved = {
        part_id: (origins[part_id], baseline)
        for part_id, baseline in BASELINE_ORIGINS.items()
        if origins[part_id] != baseline
    }
    assert not moved, f"the shelf moved parts that are not free: {moved}"


def test_the_shelf_line_takes_the_signed_end_in_all_three_readings():
    """Down is negative, up is positive, along a row is zero — never ``+axial``.

    The same P5 slots, boxes and poses, with the chain re-pointed.  On the
    baseline every reading returned ``+axial``, so a row chain (``progress=(1,0)``)
    still dropped its free part 540 units *below* the row: ``shelf_y`` was read
    as a length instead of a line coordinate.
    """
    down = _origins((0.0, -1.0))["R9"][1]
    up = _origins((0.0, 1.0))["R9"][1]
    along = _origins((1.0, 0.0))["R9"][1]
    assert down < 0.0, down
    assert up > 0.0, up
    assert abs(along) < 200.0, (
        "a row chain's shelf stands on the row, so the free part sits one box and "
        f"one channel off it — measured {along}"
    )
    assert along != down, (along, down)


def test_p5_r9_keeps_the_grammars_verdict():
    """No role was invented here: the grammar still calls ``R9`` free.

    Pinning it stops a future pass from closing the semantic gap (G1: no
    "opto LED series resistor" role) by quietly re-labelling the part.
    """
    ctx = _p5_context()
    assert ctx.chain == ["T1", "D3", "Q1", "R5", "U5"], ctx.chain
    free = [part for part in sorted(ctx.slots) if ctx.slots[part].kind == "free"]
    assert free == ["R9"], free
    assert ctx.slots["R9"].role == "", ctx.slots["R9"].role


# ================================== the same defect on the finished, compiled page


@functools.lru_cache(maxsize=1)
def _p5_candidates():
    """The real compile of P5 — the page a reader would be handed."""
    circuit, presentation, book = _p5_documents()
    compiled = dc.compile(
        circuit, presentation, book, dc.CompileBudget(max_candidates=64)
    )
    assert compiled.ok, [item.detail for item in compiled.failures]
    assert compiled.candidates, "no page came back, so nothing is measured"
    return compiled.candidates


def _runs(plan, net):
    out = []
    for segment in plan.segments:
        if segment.net != net:
            continue
        length = 0.0
        for start, end in zip(segment.points, segment.points[1:]):
            length += abs(end[0] - start[0]) + abs(end[1] - start[1])
        out.append(length)
    return out


def test_p5_led_a_is_no_longer_the_page_wire():
    """``LED_A`` is one resistor away from the opto: ≤ 300 units on the page handed out.

    Baseline: 1560 / 1210 / 1010 / 1110 units across the four candidates — the
    whole distance from ``R9`` on the mirrored shelf back down to ``U5``.  The
    chosen page (the best-ranked candidate) must land under 300, and **no** rung
    may keep the old reading: the worst candidate still has to beat the best
    pre-fix rung (1010).  The fix must not trade the wire for a fallback either —
    the net stays drawn, not named.
    """
    totals = []
    for plan in _p5_candidates():
        lengths = _runs(plan, "LED_A")
        assert lengths, "LED_A was demoted to a name instead of being drawn"
        totals.append(sum(lengths))
    assert min(totals) <= 300.0, totals
    assert max(totals) < 1010.0, totals


def test_p5_flag_census_does_not_move():
    """The flag contract the reconnaissance measured still holds on every page.

    The census is read off the finished plans: at least the five flags P5 drew
    before, and the same four named rails.  A candidate's own count may differ —
    which rung ranks first is the ranking's business, not this batch's — but a
    page may not lose a flag or rename a rail.
    """
    counts = [len(plan.power_symbols) for plan in _p5_candidates()]
    assert min(counts) >= 5, counts
    named = {item.net for plan in _p5_candidates() for item in plan.power_symbols}
    assert {"PGND", "SEC_GND", "A15", "VOUT"} <= named, sorted(named)
