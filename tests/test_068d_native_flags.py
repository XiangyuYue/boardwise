"""068d: a ``native-attr`` flag may not be seated across its own lead.

712I measured the gap: `islandlayout._name_one_net` compared a candidate flag
seat with every *other* thing on the island, never with the lead that candidate
itself would draw, so a horizontal stub into an upright glyph passed the search
and the independent gate refused the island (`flag-body-on-wire`: "segments[n]
passes 0 units from the glyph of the … flag").  The fix asks the gate's own ruler
(`readability._flag_body_offence`, the one `drawcompiler._flag_wire_ruler` already
uses) before a seat is called a way out, and only when the document states
``textPlacement == "native-attr"``.

The synthetic flag below is the measured geometry: a rail glyph hanging **above**
its connection point, and a lead running along the glyph's bottom edge.  The
reference document is `blocklib/specs/flyback_uc3845` — the same spec the island
suite uses; no fixture and no page is read.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolProfile, flag_glyph_box
from boardwise.engines import islandlayout as il
from boardwise.engines import readability

SPECS = Path(__file__).resolve().parents[1] / "blocklib" / "specs"
NATIVE = "native-attr"

#: The default page's whole signature, measured on the pre-068d sources.  Pinned
#: so "the switch is off" stays a byte-level statement, not a reading of the code.
DEFAULT_SHA = "21106b87d0417fe988691365e1ed5a583a7ec3dcc7f46e914da275155f754c30"


def _rail() -> SymbolProfile:
    """A pin-less rail flag whose glyph sits above its connection point."""
    return SymbolProfile(
        symbol_ref="PWR-HVDC", title="PWR-HVDC",
        body=(-5.0, 0.0, 5.0, 10.0), pins=[],
    )


def test_the_gate_refuses_a_horizontal_lead_through_an_upright_flag():
    glyph = flag_glyph_box(_rail(), rotation=0.0, anchor=(0.0, 0.0))
    assert glyph == (-5.0, 0.0, 5.0, 10.0)
    offence = readability._flag_body_offence(
        "HVDC", (0.0, 0.0), [(-30.0, 0.0), (0.0, 0.0)], glyph,
    )
    assert offence is not None and offence[0] == 0.0


def test_the_island_placer_asks_that_same_ruler_before_seating_a_flag():
    profile = _rail()
    # The measured failure: the lead leaves along the glyph's own bottom edge.
    assert il._flag_lead_offends(
        profile, 0.0, (0.0, 0.0), "HVDC", [(-30.0, 0.0), (0.0, 0.0)],
    ) is True
    # The legal twin: the same seat reached along the axis the glyph hangs on.
    assert il._flag_lead_offends(
        profile, 0.0, (0.0, 0.0), "HVDC", [(0.0, -30.0), (0.0, 0.0)],
    ) is False


def _book() -> dict[str, SymbolProfile]:
    payload = json.loads(
        (SPECS / "flyback_uc3845.library.json").read_text(encoding="utf-8")
    )
    return {
        profile.symbol_ref: profile
        for profile in (
            SymbolProfile.from_dict(entry) for entry in payload["profiles"]
        )
    }


def _blocks(native: bool) -> tuple[list[il.IslandBlock], dict[str, SymbolProfile]]:
    circuit = CircuitSpec.load(SPECS / "flyback_uc3845.circuit.json")
    presentation = PresentationSpec.load(
        SPECS / "flyback_uc3845.presentation.json"
    )
    if native:
        presentation = replace(presentation, text_placement=NATIVE)
    book = _book()
    return il.island_blocks(circuit, presentation, book), book


def _signature(blocks: list[il.IslandBlock]) -> str:
    rows = [
        {
            "id": block.island_id,
            "flags": [
                [s.net, s.symbol_ref, round(s.x, 3), round(s.y, 3), s.rotation]
                for s in block.power_symbols
            ],
            "labels": [[l.net, round(l.x, 3), round(l.y, 3)] for l in block.labels],
            "segs": [
                [g.net, [[round(x, 3), round(y, 3)] for x, y in g.points]]
                for g in block.segments
            ],
        }
        for block in blocks
    ]
    payload = json.dumps(rows, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _self_offences(
    blocks: list[il.IslandBlock], book: dict[str, SymbolProfile],
) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for block in blocks:
        for symbol in block.power_symbols:
            glyph = flag_glyph_box(
                book[symbol.symbol_ref], rotation=symbol.rotation,
                anchor=(symbol.x, symbol.y),
            )
            if glyph is None:
                continue
            for segment in block.segments:
                if segment.net != symbol.net:
                    continue
                if readability._flag_body_offence(
                    symbol.net, (symbol.x, symbol.y), list(segment.points), glyph,
                ) is not None:
                    out.append((block.island_id, symbol.net))
    return out


def test_the_switch_is_what_moves_the_flags_and_the_default_does_not_move():
    default, _ = _blocks(False)
    native, _ = _blocks(True)
    assert _signature(default) == DEFAULT_SHA
    # The reference document really contains seats the native ruler refuses, so
    # this comparison is the wiring's own witness and not a tautology.
    assert _signature(native) != DEFAULT_SHA


def test_no_native_flag_is_seated_across_its_own_lead():
    blocks, book = _blocks(True)
    assert _self_offences(blocks, book) == []
