"""068d D3b: a stated ``partTexts`` side seats a native island's own rows.

068D3 measured the gap: the island path read a part's rows only from the
symbol's declared anchors (:func:`boardwise.core.textmetrics.symbol_rows`), so
the flyback transformer's ``EE16_3+3_V02`` value was drawn across its own pins,
:func:`islandlayout._drop_pressed_texts` hid it, and the page lost the type
number — while ``textPlacement: native-attr`` promised to move that row through
the host's attribute API.  The fix hands the document's ``partTexts`` map to
:func:`islandlayout.layout_island` and replaces the anchor rows on the stated
side once every obstacle is on the block. The layout uses the
single-module path's own ruler (``drawcompiler._line_boxes`` for the rung,
``textmetrics.host_row_box`` for the ink), so the box the landing writes is the
box the gate measures.

The reference document is the tracked ``blocklib/specs/flyback_uc3845`` the 068d
flag suite already uses: no page, fixture or evidence directory is read.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolProfile
from boardwise.engines import drawcompiler
from boardwise.engines import islandcompile
from boardwise.engines import islandlayout

SPECS = Path(__file__).resolve().parents[1] / "blocklib" / "specs"
NATIVE = "native-attr"


def _spec() -> tuple[CircuitSpec, PresentationSpec]:
    return (
        CircuitSpec.load(SPECS / "flyback_uc3845.circuit.json"),
        PresentationSpec.load(SPECS / "flyback_uc3845.presentation.json"),
    )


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


def _presentation(native: bool, sides: dict[str, str] | None = None):
    _circuit, presentation = _spec()
    if native:
        presentation = replace(presentation, text_placement=NATIVE)
    if sides:
        presentation = replace(presentation, part_texts=dict(sides))
    return presentation


def _page(native: bool, sides: dict[str, str] | None = None, book=None):
    circuit, _ = _spec()
    return islandlayout.island_blocks(
        circuit, _presentation(native, sides), book or _book()
    )


def _signature(blocks, *, drop_part: str = "") -> list:
    """Everything a block draws, rounded — the page's byte-level statement."""
    out = []
    for block in blocks:
        out.append((
            block.island_id,
            [
                (part.part_id, round(part.x, 4), round(part.y, 4),
                 round(part.rotation, 3), part.mirror)
                for part in block.parts
            ],
            [
                (segment.net, [[round(x, 4), round(y, 4)] for x, y in segment.points])
                for segment in block.segments
            ],
            [(label.net, round(label.x, 4), round(label.y, 4))
             for label in block.labels],
            [(symbol.net, symbol.symbol_ref, round(symbol.x, 4),
              round(symbol.y, 4), symbol.rotation)
             for symbol in block.power_symbols],
            [
                (text.part_id, text.kind, text.text,
                 tuple(round(value, 4) for value in text.bbox))
                for text in block.texts
                if text.part_id != drop_part
            ],
        ))
    return out


def _stated_block(blocks):
    for block in blocks:
        if any(text.part_id == "T1" for text in block.texts):
            return block
    raise AssertionError("no block carries T1's rows")


def test_the_stated_side_seats_the_rows_above_and_keeps_the_value():
    block = _stated_block(_page(True, {"T1": "above"}))
    rows = [text for text in block.texts if text.part_id == "T1"]
    # One seat per part: the anchor rows were replaced, never doubled.
    assert sorted(text.kind for text in rows) == ["reference", "value"]
    reference = next(text for text in rows if text.kind == "reference")
    value = next(text for text in rows if text.kind == "value")
    assert reference.text == "T1"
    assert value.text == "EE16_3+3_V02"
    # Above: the two rows share one left edge (the block is left-aligned on the
    # part's centre), one line apart, with the reference on top.
    assert reference.bbox[0] == pytest.approx(value.bbox[0])
    assert reference.bbox[1] - value.bbox[1] == pytest.approx(
        drawcompiler.TEXT_LINE_STEP
    )
    index = [part.part_id for part in block.parts].index("T1")
    part_box = block.part_boxes[index]
    assert value.bbox[1] > part_box[3]
    assert reference.bbox[3] > part_box[3]
    # The row the old pass hid is drawn again, and nothing claims otherwise.
    assert block.parts[index].value_visible is True
    assert not [note for note in block.notes if "is not drawn" in note]
    assert [note for note in block.notes if "partTexts states 'above'" in note]


def test_only_the_stated_part_rows_move():
    plain = _signature(_page(True), drop_part="T1")
    moved = _signature(_page(True, {"T1": "above"}), drop_part="T1")
    assert moved == plain


def test_a_stated_side_without_the_switch_changes_nothing():
    # `partTexts` is the landing's promise (`native-attr`); without the switch
    # the map must not move a single row of the page it does not describe.
    assert _signature(_page(False, {"T1": "above"})) == _signature(_page(False))


def test_a_symbol_with_no_row_to_move_is_refused():
    circuit, _ = _spec()
    book = _book()
    symbol_ref = circuit.part("T1").symbol_ref
    book[symbol_ref] = replace(book[symbol_ref], texts=())
    with pytest.raises(islandlayout.IslandTextSeatError) as caught:
        islandlayout.island_blocks(
            circuit, _presentation(True, {"T1": "above"}), book
        )
    assert "partTexts states 'above'" in str(caught.value)
    assert "no text anchors" in str(caught.value)


@pytest.mark.parametrize("missing", ["reference", "value"])
def test_a_partial_measurement_cannot_silently_drop_one_of_two_rows(missing):
    circuit, _ = _spec()
    book = _book()
    ref = circuit.part("T1").symbol_ref
    remaining = tuple(t for t in book[ref].texts if t.kind != missing)
    assert remaining
    book[ref] = replace(book[ref], texts=remaining)
    with pytest.raises(islandlayout.IslandTextSeatError, match=f"T1: .*missing {missing}"):
        _page(True, {"T1": "above"}, book=book)


def test_a_side_with_no_clear_rung_is_refused_by_name(monkeypatch):
    def _inside(ext, lines, side, rung, **kwargs):
        del side, rung, kwargs
        cx = (ext[0] + ext[2]) / 2.0
        cy = (ext[1] + ext[3]) / 2.0
        return [(cx, cy, cx + 1.0, cy + 1.0) for _line in lines]

    monkeypatch.setattr(drawcompiler, "_line_boxes", _inside)
    with pytest.raises(islandlayout.IslandTextSeatError) as caught:
        _page(True, {"T1": "above"})
    assert "partTexts states 'above'" in str(caught.value)
    assert "no rung within" in str(caught.value)
    # Structured, not bare: both existing catches (island compile's stage catch
    # and the compiler's island page) read `IslandAttachmentError`/`ValueError`.
    assert isinstance(caught.value, islandlayout.IslandAttachmentError)
    assert isinstance(caught.value, ValueError)
    assert islandlayout.IslandTextSeatError.subject == "partTexts"


def test_the_island_compiler_reports_the_refusal_instead_of_raising():
    circuit, _ = _spec()
    spec = _presentation(True, {"T1": "above"})
    module, = spec.modules
    # The tracked example uses legacy island declarations. Supply the ownership
    # required by the public single-island compiler, keeping the same parts/nets.
    spec = replace(
        spec, modules=[replace(module, core="T1")],
        islands=[replace(i, group=module.id,
                         owner="U5" if i.id == "control" else "T1",
                         kind="core" if i.id == "bridge" else "functional")
                 for i in spec.islands],
    )
    book = _book()
    ref = circuit.part("T1").symbol_ref
    book[ref] = replace(book[ref], texts=())
    result = islandcompile.compile_island(circuit, spec, "bridge", book)
    assert result.ok is False
    assert result.plan is None and result.block is None
    assert result.refusal is not None
    assert "partTexts states 'above'" in result.refusal.detail
    page = drawcompiler.compile(circuit, spec, book)
    assert not page.candidates
    failure, = page.failures
    assert failure.subject == "partTexts"
    for error in (failure, result.refusal):
        assert error.category == "presentation-poor"
        assert "T1" in error.detail and "no text anchors" in error.detail
        assert "partTexts" in error.action and "attachment" not in error.action
