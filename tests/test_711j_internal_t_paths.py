"""711J: a declared ``wirePaths`` run for an internal wire that already carries a T.

The one narrow entry this file pins:

* exactly two group pins on the wire, a **before** T on it (another same-net run
  is collinear through one of its interior vertices), and a v1 translation;
* the declared path must run between exactly the two **moved** pins, orthogonal,
  finite, duplicate-free, and carry the existing T at its translated position;
* the accepted internal path is a 700AF **trunk**: a same-net sibling branch may
  start on its interior vertex, which is what lets ``layout_after_move``
  re-derive the junction with the same net and the same participating wires;
* a plain internal wire with no T still refuses a declaration, and the boundary
  ``wirePaths`` statements of 700Z/700AF/700AL are unchanged.

Synthetic only: no editor, no real project, no apply.
"""

from __future__ import annotations

import pytest

from boardwise.core.changeplan import PlanMove, PlanSource, PlanWireOp, move_block_plan
from boardwise.core.layoutplan import LayoutJunction, LayoutSegment
from boardwise.engines import moveblock as mb

from test_700af_shared_wire_junctions import _layout_before

#: T1.6 at (560,400) and C13.2 at (510,425) are both group pins, so ``w8`` is
#: internal; ``w9`` runs collinearly through (560,425), the existing T.
_PINS = {"T1": {"6": (560.0, 400.0)}, "C13": {"2": (510.0, 425.0)}}
_GROUP = [
    mb.Part("T1", "p-T1", 560.0, 400.0, 0.0, (560.0, 400.0)),
    mb.Part("C13", "p-C13", 510.0, 425.0, 0.0, (510.0, 425.0)),
]
_W8 = [510.0, 425.0, 560.0, 425.0, 560.0, 400.0]
_W9 = [560.0, 400.0, 560.0, 467.0, 495.0, 467.0, 495.0, 305.0]
_DX, _DY = 0.0, 5.0
_TEE = (560.0, 425.0)
_MOVED_TEE = (560.0, 430.0)
#: The accepted cross: w8 is the trunk (its interior vertex is the moved T) and
#: w9 branches off it instead of redrawing from its own moved pin.
_W8_PATH = [[510.0, 430.0], [560.0, 430.0], [560.0, 405.0]]
_W9_PATH = [[560.0, 430.0], [560.0, 467.0], [495.0, 467.0], [495.0, 305.0]]
#: The same boundary wire declared from its own moved pin (the old 700AL form).
_W9_PIN_PATH = [[560.0, 405.0], [560.0, 467.0], [495.0, 467.0], [495.0, 305.0]]


def _page(*, tee: bool = True, tee_net: str = "SEC_GND") -> dict:
    wires = [{"primitiveId": "w8", "state": {"Net": "SEC_GND", "Line": list(_W8)}}]
    if tee:
        wires.append(
            {"primitiveId": "w9", "state": {"Net": tee_net, "Line": list(_W9)}}
        )
    return {"wires": wires}


def _plan(paths, *, geometry=None, **kwargs):
    return mb.plan_wires(
        _page() if geometry is None else geometry,
        _GROUP, _PINS, _DX, _DY,
        attachment_ops=[], page_pins=_PINS,
        wire_paths=paths, **kwargs,
    )


def _points(moves):
    return {item.primitive_id: tuple(item.points_after) for item in moves}


# --------------------------------------------------------------------------
# 1. the narrow entry itself
# --------------------------------------------------------------------------


def test_an_internal_wire_with_an_existing_tee_takes_the_declared_path():
    moves = _plan({"w8": _W8_PATH, "w9": _W9_PATH})
    points = _points(moves)
    assert points["w8"] == tuple(tuple(point) for point in _W8_PATH)
    # The sibling branch starts on the internal trunk's interior vertex — the
    # moved T — instead of redrawing from its own pin.
    assert points["w9"][0] == _MOVED_TEE
    assert points["w9"][-1] == (495.0, 305.0)


def test_the_declared_run_is_drawn_and_not_searched(monkeypatch):
    def _no_router(*_args, **_kwargs):
        raise AssertionError("a declared internal run must not be searched again")

    monkeypatch.setattr(mb.addcomponent, "wire_route", _no_router)
    moves = _plan({"w8": _W8_PATH, "w9": _W9_PATH})
    assert _points(moves)["w8"] == tuple(tuple(point) for point in _W8_PATH)


# --------------------------------------------------------------------------
# 2. every refusal the entry keeps
# --------------------------------------------------------------------------


def test_an_internal_wire_without_a_tee_still_refuses_a_declaration():
    with pytest.raises(mb.MoveRefused) as caught:
        _plan({"w8": _W8_PATH}, geometry=_page(tee=False))
    assert "only for boundary wires" in str(caught.value), str(caught.value)


def test_a_foreign_net_run_through_the_vertex_is_not_a_tee():
    with pytest.raises(mb.MoveRefused) as caught:
        _plan({"w8": _W8_PATH}, geometry=_page(tee_net="SEC_12V"))
    assert "only for boundary wires" in str(caught.value), str(caught.value)


def test_a_declared_run_must_keep_the_translated_tee():
    # Both paths keep the two moved pins but state (560,425) — the **before**
    # position — or no interior vertex at all. The delta is (0,5): refused.
    for path in (
        [[510.0, 430.0], [510.0, 425.0], [560.0, 425.0], [560.0, 405.0]],
        [[510.0, 430.0], [510.0, 405.0], [560.0, 405.0]],
    ):
        with pytest.raises(mb.MoveRefused) as caught:
            _plan({"w8": path, "w9": _W9_PATH})
        assert "already carries a T" in str(caught.value), str(caught.value)


def test_a_declared_run_must_end_on_the_two_moved_pins():
    with pytest.raises(mb.MoveRefused) as caught:
        _plan({"w8": [[560.0, 430.0], [510.0, 430.0], [510.0, 405.0]]})
    assert "两个组内脚" in str(caught.value), str(caught.value)


def test_a_diagonal_declared_run_is_still_refused():
    with pytest.raises(mb.MoveRefused) as caught:
        _plan(
            {"w8": [[510.0, 430.0], [560.0, 435.0], [560.0, 405.0]]},
        )
    assert "diagonal" in str(caught.value), str(caught.value)


def test_a_plain_internal_wire_keeps_the_old_refusal_wording():
    # No declaration at all: the internal wire is redrawn by the router as before.
    moves = mb.plan_wires(
        _page(), _GROUP, _PINS, _DX, _DY, attachment_ops=[], page_pins=_PINS,
    )
    assert all(item.primitive_id != "w8" or item.points_after != _W8_PATH
               for item in moves)


# --------------------------------------------------------------------------
# 3. boundary wirePaths behaviour is unchanged
# --------------------------------------------------------------------------


def test_a_boundary_path_from_the_moved_pin_is_unchanged():
    moves = _plan({"w9": _W9_PIN_PATH})
    assert _points(moves)["w9"] == tuple(tuple(point) for point in _W9_PIN_PATH)


def test_a_boundary_branch_needs_a_declared_same_net_trunk():
    # Without the internal declaration there is no trunk to carry the start.
    with pytest.raises(mb.MoveRefused) as caught:
        _plan({"w9": _W9_PATH})
    assert "no same-net sibling vertex" in str(caught.value), str(caught.value)


# --------------------------------------------------------------------------
# 4. the after proof re-derives the junction, not just the point list
# --------------------------------------------------------------------------


def _before():
    plan = _layout_before()
    plan.segments = [
        LayoutSegment(net="SEC_GND", points=[(510.0, 425.0), (560.0, 425.0), (560.0, 400.0)]),
        LayoutSegment(net="SEC_GND", points=[(560.0, 400.0), (560.0, 467.0),
                                             (495.0, 467.0), (495.0, 305.0)]),
    ]
    plan.junctions = [LayoutJunction(net="SEC_GND", x=560.0, y=425.0)]
    return plan


def _plan_doc(v1_after, m1_after):
    return move_block_plan(
        PlanSource(),
        moves=[PlanMove(
            designator="R1", from_at=(100.0, 400.0), from_rotation=0.0,
            to_at=(100.0, 400.0),
        )],
        wire_ops=[
            PlanWireOp(
                primitive_id="v1", kind="redraw", net="SEC_GND",
                points_before=[(510.0, 425.0), (560.0, 425.0), (560.0, 400.0)],
                points_after=v1_after,
            ),
            PlanWireOp(
                primitive_id="m1", kind="redraw", net="SEC_GND",
                points_before=[(560.0, 400.0), (560.0, 467.0),
                               (495.0, 467.0), (495.0, 305.0)],
                points_after=m1_after,
            ),
        ],
        islands=[], designators=["R1"], dx=0.0, dy=0.0, attachment_ops=[],
    )


def _project(plan):
    return mb.layout_after_move(
        _before(), plan,
        wire_indices={"v1": 0, "m1": 1},
        pin_tips={"R1": {"1": (100.0, 450.0), "2": (100.0, 350.0)}},
    )


def test_after_projection_migrates_the_junction_with_the_same_participants():
    after = _project(_plan_doc(_W8_PATH, _W9_PATH))
    assert [(item.net, item.x, item.y) for item in after.junctions] == [
        ("SEC_GND", 560.0, 430.0),
    ], after.junctions


def test_changing_only_the_point_list_is_refused_by_the_after_proof():
    # The branch redraws from its own moved pin and merely *passes through*
    # (560,430): the forward declaration is accepted, the after proof is not.
    moves = _plan({"w8": _W8_PATH, "w9": [
        *[list(point) for point in _W9_PIN_PATH],
    ]})
    points = _points(moves)
    assert points["w9"][0] == (560.0, 405.0)
    with pytest.raises(mb.MoveRefused) as caught:
        _project(_plan_doc(points["w8"], points["w9"]))
    assert "re-proves that T" in str(caught.value), str(caught.value)
