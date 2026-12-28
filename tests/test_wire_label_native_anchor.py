"""Wire `net` visible label `Name` `native-attr` moves anchor at the row lower-left.

Host contract (measured on live V4 pages and `textmetrics.host_row_box`):
an attribute row is drawn from its `(x, y)` as the row's lower-left corner when
`alignMode` is `LEFT_BOTTOM` (3). Writing the reservation row's centre with
`alignMode` left unset makes the host start the ink at the box centre and drift
half a glyph row / line off the reserved row. Part `reference`/`value` lower-left
moves and version-2 hidden-label `valueVisible: false` moves are unchanged.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from boardwise.core.layoutplan import LayoutLabel, LayoutPart, LayoutPlan, LayoutText
from boardwise.core import textmetrics
from boardwise.engines import drawapply


def _label(net: str, anchor: tuple[float, float], bbox, text_mode: str = "native") -> LayoutLabel:
    return LayoutLabel(
        net=net, text=net, bbox=bbox, x=anchor[0], y=anchor[1], text_mode=text_mode,
    )


def _wire(net: str, points: list[tuple[float, float]]) -> drawapply.PlanDrawWire:
    return drawapply.PlanDrawWire(net=net, points=points, purpose="name stub (test label carrier)")


def _built(wires, *, flags=(), stub_rows=None, carrier_rows=None):
    return SimpleNamespace(
        wires=list(wires),
        flags=list(flags),
        native_stub_rows=dict(stub_rows or {}),
        native_carrier_rows=dict(carrier_rows or {}),
    )


def _presentation():
    return SimpleNamespace(part_texts={})


def test_p22_like_visible_label_uses_row_lower_left_and_align_mode_3():
    # Mirrors the measured P22 PWM_AH case: wire y=425, reserved/stub row bottom y=425,
    # while the centre (770.7, 430) used to be written and drift the ink right/up.
    points = [(795.0, 425.0), (715.0, 425.0)]
    row = (740.0, 425.0, 801.4, 435.0)
    label = _label("PWM_AH", (780.0, 425.0), (740.0, 420.0, 801.4, 430.0))
    wire = _wire("PWM_AH", points)
    built = _built(
        [wire],
        stub_rows={id(label): (tuple(points), row)},
    )
    moves = drawapply._native_attribute_moves(
        LayoutPlan(labels=[label]), built, _presentation(), {},
    )
    assert len(moves) == 1
    move = moves[0]
    assert move.owner_kind == "wire" and move.wire_index == 0 and move.role == "net"
    assert move.x == pytest.approx(row[0])
    assert move.y == pytest.approx(row[1])
    assert move.rotation is None
    assert move.to_fields().get("alignMode") == 3
    assert move.to_fields() == {"x": pytest.approx(row[0]), "y": pytest.approx(row[1]), "alignMode": 3}

    host_box = textmetrics.host_row_box((move.x, move.y), label.net)
    assert (host_box[0], host_box[1]) == pytest.approx((row[0], row[1]))
    assert host_box[2] == pytest.approx(row[0] + textmetrics.render_width(label.net))


def test_visible_label_uses_carrier_row_then_label_bbox_and_skips_flagged_nets():
    wa = _wire("NET_A", [(200.0, 100.0), (120.0, 100.0)])
    wb = _wire("NET_B", [(200.0, 200.0), (120.0, 200.0)])
    wf = _wire("GND", [(40.0, 0.0), (20.0, 0.0)])
    la = _label("NET_A", (180.0, 100.0), (130.0, 95.0, 170.0, 105.0))
    lb = _label("NET_B", (180.0, 200.0), (300.0, 120.0, 350.0, 130.0))
    lf = _label("GND", (30.0, 0.0), (22.0, -5.0, 38.0, 5.0))
    carrier_row = (105.0, 100.0, 145.0, 110.0)
    built = _built(
        [wa, wb, wf],
        flags=[SimpleNamespace(net="GND")],
        carrier_rows={id(la): carrier_row},
    )
    moves = drawapply._native_attribute_moves(
        LayoutPlan(labels=[la, lb, lf]), built, _presentation(), {},
    )
    by_index = {move.wire_index: move for move in moves}
    assert set(by_index) == {0, 1}, "a net carried by a flag has no label Name move"
    assert (by_index[0].x, by_index[0].y) == pytest.approx((carrier_row[0], carrier_row[1]))
    assert (by_index[1].x, by_index[1].y) == pytest.approx((lb.bbox[0], lb.bbox[1]))
    for move in moves:
        assert move.to_fields().get("alignMode") == 3
        assert "rotation" not in move.to_fields()


def test_part_reference_value_and_hidden_v2_moves_keep_their_contract():
    part = LayoutPart(
        part_id="R1", symbol_ref="R0402", x=100.0, y=100.0,
        rotation=0.0, mirror=False, reference="R1",
    )
    texts = [
        LayoutText(kind="reference", text="R1", bbox=(110.0, 112.0, 128.0, 122.0), part_id="R1"),
        LayoutText(kind="value", text="10k", bbox=(110.0, 96.0, 134.0, 106.0), part_id="R1"),
    ]
    wire = _wire("HIDE_ME", [(300.0, 50.0), (350.0, 50.0)])
    hidden = _label("HIDE_ME", (320.0, 50.0), (310.0, 45.0, 340.0, 55.0), text_mode="native-hidden")
    built = _built([wire])
    moves = drawapply._native_attribute_moves(
        LayoutPlan(parts=[part], texts=texts, labels=[hidden]), built, _presentation(), {},
    )
    part_moves = [m for m in moves if m.owner_kind == "part"]
    assert {(m.role, m.x, m.y) for m in part_moves} == {
        ("reference", 110.0, 112.0), ("value", 110.0, 96.0),
    }
    for m in part_moves:
        assert m.to_fields() == {"x": m.x, "y": m.y}
    wire_moves = [m for m in moves if m.owner_kind == "wire"]
    assert len(wire_moves) == 1
    hm = wire_moves[0]
    assert hm.move_version == 2 and hm.value_visible is False
    assert hm.x is None and hm.y is None
    assert hm.to_fields() == {"valueVisible": False}
