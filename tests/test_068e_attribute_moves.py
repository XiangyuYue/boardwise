"""068E2: a declared row the layout **did** shift still gets its `attributeMove`.

068E landed a rotated part whose declared value box strictly covered its own pin
foot, so the compiler re-seats that row group through its text ladder — but only
on a `textPlacement: native-attr` page. `drawapply._native_attribute_moves` used
to read "the symbol declares rows and the document states no `partTexts`" as "the
host draws the row where the declaration says" and skipped the pair. After 068E
that premise is false for exactly the rows the layout moved: the landed page
would print the row at the declaration while the plan said nothing, which is the
offline/live disagreement 068E2 measured (`native []` against `stated
[('C1','reference',…),('C1','value',…)]` on the same shifted layout).

The rule this file pins, in order:

1. a declared row still at its native anchor writes **nothing** (the host prints
   it there — the historical silence is correct and must stay);
2. a declared row the layout moved away from that anchor writes one move at the
   layout box's lower-left (`host_row_box`'s own contract);
3. the anchor is read at the **part's own pose** (`textmetrics.symbol_rows(…,
   pose=part)`), not the pose-independent declaration: a row correctly drawn at
   a rotated pose is not "moved", and reading `pose=None` would call it moved;
4. a declaration the part's pose does not answer keeps the historical silence
   (nothing is proven moved, so nothing is written);
5. a stated `partTexts` side and a symbol with no declared rows keep the moves
   they had (053S), unchanged by this batch.

The end-to-end cases run the real `drawcompiler.compile` → `drawapply.module_plan`
path on 053d's synthetic divider; the two pose cases call the pure pass directly
because no permanent fixture draws a pose-qualified declaration.
"""

from __future__ import annotations

from dataclasses import replace

from boardwise.core.layoutplan import LayoutPart, LayoutPlan, LayoutText
from boardwise.core.symbolprofile import SymbolText
from boardwise.core import textmetrics
from boardwise.engines import drawapply, drawcompiler

LCSC = {"R1": "C1", "R2": "C1"}


# --------------------------------------------------------------------- helpers


def _declared_book():
    """053d's divider library, with R0402 stating its own two rows (no pose)."""
    import test_053d_part_texts as base

    book = base._book()
    book["R0402"].texts = [
        SymbolText(kind="reference", x=-10.0, y=5.0),
        SymbolText(kind="value", x=-10.0, y=-15.0),
    ]
    return book


def _native_presentation(**overrides):
    import test_053d_part_texts as base

    return base._divider_presentation(textPlacement="native-attr", **overrides)


def _compiled(presentation, book):
    import test_053d_part_texts as base

    result = drawcompiler.compile(
        base._divider_circuit(), presentation, book,
        drawcompiler.CompileBudget(page_box=base.PAGE),
    )
    assert result.ok, result.failures
    return result.candidates[0]


def _part_moves(plan) -> dict[tuple[str, str], tuple[float, float]]:
    return {
        (move.spec_id, move.role): (move.x, move.y)
        for move in plan.change.attribute_moves
        if move.owner_kind == "part"
    }


def _shift(layout, part_id: str, kind: str, dy: float):
    """The 068E landing: the layout re-seats one declared row, nothing else."""
    texts = []
    for text in layout.texts:
        if text.part_id == part_id and text.kind == kind:
            box = text.bbox
            text = replace(
                text, bbox=(box[0], box[1] + dy, box[2], box[3] + dy),
            )
        texts.append(text)
    return replace(layout, texts=texts)


def _plan(base, layout, presentation, book):
    return drawapply.module_plan(
        layout, base._divider_circuit(), presentation, book,
        lcsc_by_part=dict(LCSC),
    )


def _pose_case(value_dy: float, rows_rotation: float = 90.0):
    """A rotated R0402 whose own rows are declared for that pose only."""
    import test_053d_part_texts as base

    book = base._book()
    book["R0402"].texts = [
        SymbolText(kind="reference", x=-10.0, y=5.0, rotation=0.0),
        SymbolText(kind="value", x=-10.0, y=-15.0, rotation=0.0),
        SymbolText(kind="reference", x=15.0, y=-5.0, rotation=rows_rotation),
        SymbolText(kind="value", x=15.0, y=-15.0, rotation=rows_rotation),
    ]
    part = LayoutPart(
        part_id="R1", symbol_ref="R0402", x=100.0, y=100.0,
        rotation=90.0, mirror=False, reference="R1",
    )
    native = {
        kind: box
        for kind, _text, box in textmetrics.symbol_rows(
            book["R0402"], (100.0, 100.0),
            reference="R1", value="10k", pose=part,
        )
    }
    reference = native["reference"]
    value = native["value"]
    layout = LayoutPlan(
        parts=[part],
        texts=[
            LayoutText(
                kind="reference", text="R1", bbox=reference, part_id="R1",
            ),
            LayoutText(
                kind="value", text="10k",
                bbox=(value[0], value[1] + value_dy, value[2], value[3] + value_dy),
                part_id="R1",
            ),
        ],
    )
    return (
        layout, _native_presentation(), book, part, native,
    )


# --------------------------------------------------- 1/2. the 068E2 causal row


def test_a_shifted_declared_row_is_written_where_the_layout_put_it():
    import test_053d_part_texts as base

    book = _declared_book()
    presentation = _native_presentation()
    layout = _shift(_compiled(presentation, book), "R1", "value", -25.0)
    plan = _plan(base, layout, presentation, book)

    moved = _part_moves(plan)
    assert set(moved) == {("R1", "value")}
    row = next(
        text for text in layout.texts
        if text.part_id == "R1" and text.kind == "value"
    )
    # The move equals the row's actual lower-left corner, not its centre.
    assert moved[("R1", "value")] == (row.bbox[0], row.bbox[1])


def test_a_declared_row_still_at_its_anchor_writes_nothing():
    import test_053d_part_texts as base

    book = _declared_book()
    presentation = _native_presentation()
    layout = _compiled(presentation, book)
    plan = _plan(base, layout, presentation, book)

    assert _part_moves(plan) == {}


# ------------------------------------- 3. the anchor follows the part's pose


def test_a_row_at_its_own_pose_anchor_is_not_moved_by_float_noise():
    layout, presentation, book, part, native = _pose_case(value_dy=1e-7)
    assert set(native) == {"reference", "value"}
    assert drawapply._native_attribute_moves(
        layout, drawapply._Built(), presentation, book,
    ) == []


def test_a_pose_declared_row_moved_from_its_pose_anchor_is_written():
    layout, presentation, book, part, native = _pose_case(value_dy=-20.0)
    value = native["value"]
    moves = drawapply._native_attribute_moves(
        layout, drawapply._Built(), presentation, book,
    )
    assert [(move.spec_id, move.role, move.x, move.y) for move in moves] == [
        ("R1", "value", value[0], value[1] - 20.0),
    ]


# ------------------------- 4. a pose the declaration does not answer is silent


def test_a_declaration_the_pose_does_not_answer_keeps_the_historical_silence():
    import test_053d_part_texts as base

    book = _pose_case(value_dy=-20.0)[2]
    book["R0402"].texts = [
        SymbolText(kind="reference", x=-10.0, y=5.0, rotation=0.0),
        SymbolText(kind="value", x=-10.0, y=-15.0, rotation=0.0),
    ]
    part = LayoutPart(
        part_id="R1", symbol_ref="R0402", x=100.0, y=100.0,
        rotation=90.0, mirror=False, reference="R1",
    )
    # The precedent this pass reuses: the declaration answers nothing here.
    assert textmetrics.symbol_rows(
        book["R0402"], (100.0, 100.0),
        reference="R1", value="10k", pose=part,
    ) == []
    layout = LayoutPlan(
        parts=[part],
        texts=[
            LayoutText(
                kind="reference", text="R1",
                bbox=(50.0, 50.0, 60.0, 64.0), part_id="R1",
            ),
            LayoutText(
                kind="value", text="10k",
                bbox=(50.0, 30.0, 70.0, 44.0), part_id="R1",
            ),
        ],
    )
    assert drawapply._native_attribute_moves(
        layout, drawapply._Built(), _native_presentation(), book,
    ) == []


# ------------------------------- 5. the historical moves stay exactly as they were


def test_a_stated_side_still_writes_both_rows():
    import test_053d_part_texts as base

    book = _declared_book()
    presentation = _native_presentation(partTexts={"R1": "left"})
    layout = _compiled(presentation, book)
    plan = _plan(base, layout, presentation, book)

    moved = _part_moves(plan)
    assert set(moved) == {("R1", "reference"), ("R1", "value")}
    for text in layout.texts:
        if text.part_id != "R1":
            continue
        assert moved[("R1", text.kind)] == (text.bbox[0], text.bbox[1])


def test_a_symbol_with_no_declared_rows_keeps_its_moves():
    import test_053d_part_texts as base

    book = base._book()
    presentation = _native_presentation()
    layout = _compiled(presentation, book)
    plan = _plan(base, layout, presentation, book)

    moved = _part_moves(plan)
    # Every part on the page has no declaration to compare against, so both
    # rows of both resistors keep the moves 053S already wrote.
    assert {("R1", "reference"), ("R1", "value")} <= set(moved)
    for text in layout.texts:
        if text.part_id != "R1":
            continue
        assert moved[("R1", text.kind)] == (text.bbox[0], text.bbox[1])
