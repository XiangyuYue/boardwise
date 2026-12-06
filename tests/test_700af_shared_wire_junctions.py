"""700AF: same-net shared trunk + explicit junction in declared ``wirePaths``.

One narrow contract, synthetic only:

* a declared boundary path may start on an **interior vertex** of exactly one
  same-net sibling declared path (the shared straight run), instead of on its
  own rotated pin — the dependency has to be rooted, acyclic and unambiguous;
* a declared boundary path may end on an existing endpoint of one **unaffected**
  same-net host wire instead of its original far endpoint — never a touched
  sibling's old endpoint, never a foreign-net endpoint, never an ambiguous one;
* either exemption is at most one per wire, only for declared ``wirePaths``;
  the final sibling gate still refuses every collinear overlap and every
  undeclared T, and only the exact branch-start/interior-vertex pair is let
  through;
* ``layout_after_move`` derives the matching existing ``LayoutJunction`` from
  the affected ``pointsAfter`` rows only (same net, start on an interior vertex),
  so ``_check_junctions`` and ``derive_netlist`` see the declared T — without
  laundering a foreign or an unrelated before tee into a declaration.

Synthetic only: no real project, no editor, no apply, no ChangePlan schema
change.
"""

from __future__ import annotations

import pytest

from boardwise.core.changeplan import (
    PlanMove,
    PlanSource,
    PlanWireOp,
    move_block_plan,
)
from boardwise.core.layoutplan import (
    LayoutPart,
    LayoutPlan,
    LayoutSegment,
    LayoutSource,
)
from boardwise.engines import moveblock as mb
from boardwise.engines import readability

from test_053b_readability import HASH, RESISTOR, _resistor_profile
from test_700v3_repose_live import _bare_page

PROFILES = {RESISTOR: _resistor_profile()}

#: R1 at file 0 (host 0): pin 1 (100,450), pin 2 (100,350). At host 270 they
#: rotate to (150,400) and (50,400) — the two anchors every path starts from.
_PINS = {"R1": {"1": (100.0, 450.0), "2": (100.0, 350.0)}}
_GROUP = [mb.Part("R1", "p-R1", 100.0, 400.0, 0.0, (100.0, 400.0))]

#: The shared trunk: REF-pin → bend (150,420) → R7-side far (150,450).
_TRUNK = [(150.0, 400.0), (150.0, 420.0), (150.0, 450.0)]
#: The branch departs the trunk at (150,420) and ends on its own far endpoint.
_BRANCH = [(150.0, 420.0), (50.0, 420.0), (50.0, 250.0)]


def _paths(**paths):
    return {wire_id: [list(point) for point in points]
            for wire_id, points in paths.items()}


def _trunk_page(*, reverse: bool = False, m1_net: str = "VIN",
                third_wire: bool = False) -> dict:
    """`_bare_page` with **two** boundary wires on one group pin and one net."""
    page = _bare_page(0.0)
    for entry in page["wires"]:
        if entry["primitiveId"] == "v1":
            entry["state"]["Net"] = "VIN"
        elif entry["primitiveId"] == "m1":
            entry["state"]["Net"] = m1_net
            entry["state"]["Line"] = [
                100.0, 450.0, 50.0, 450.0, 50.0, 250.0,
            ]
    if third_wire:
        page["wires"].append({
            "primitiveId": "m2",
            "state": {"Line": [100.0, 450.0, 200.0, 450.0], "Net": "VIN"},
        })
    if reverse:
        page["wires"].reverse()
    return page


def _plan(paths, *, page=None, rotation: float = 270.0):
    return mb.plan_wires(
        page if page is not None else _trunk_page(),
        _GROUP, _PINS, 0.0, 0.0,
        attachment_ops=[],
        page_pins={"R1": dict(_PINS["R1"])},
        wire_paths=paths,
        to_rotation=rotation,
    )


def _drawn(moves):
    return {item.primitive_id: tuple(item.points_after) for item in moves}


def _refused(paths, *fragments: str, page=None) -> str:
    with pytest.raises(mb.MoveRefused) as caught:
        _plan(paths, page=page)
    message = str(caught.value)
    for fragment in fragments:
        assert fragment in message, message
    return message


# --------------------------------------------------------------------------
# 1. the declared shared trunk is drawn exactly, in either order
# --------------------------------------------------------------------------


def test_same_net_sibling_trunk_is_drawn_point_for_point_without_a_router(
        monkeypatch):
    def _no_router(*_args, **_kwargs):
        raise AssertionError("a declared path must not be searched again")

    monkeypatch.setattr(mb.addcomponent, "wire_route", _no_router)
    moves = _plan(_paths(v1=_TRUNK, m1=_BRANCH))
    drawn = _drawn(moves)
    assert drawn == {"v1": tuple(_TRUNK), "m1": tuple(_BRANCH)}, drawn
    by_id = {item.primitive_id: item for item in moves}
    assert "shared straight run" in by_id["m1"].why, by_id["m1"].why
    # The exemption is real: the same pair is an undeclared T without it.
    assert mb._sibling_route_problems(moves), (
        "the branch start lies on the trunk, so the unsanctioned gate must "
        "still report it — otherwise the positive case proves nothing"
    )
    assert mb._sibling_route_problems(
        moves,
        sanctioned={("m1", "v1", 150.0, 420.0)},
    ) == []


def test_the_same_trunk_plans_identically_with_the_sibling_first(monkeypatch):
    def _no_router(*_args, **_kwargs):
        raise AssertionError("a declared path must not be searched again")

    monkeypatch.setattr(mb.addcomponent, "wire_route", _no_router)
    first = _drawn(_plan(_paths(v1=_TRUNK, m1=_BRANCH)))
    second = _drawn(_plan(
        _paths(m1=_BRANCH, v1=_TRUNK),
        page=_trunk_page(reverse=True),
    ))
    assert first == second, (first, second)


# --------------------------------------------------------------------------
# 2. the two anchor exemptions refuse everything they do not prove
# --------------------------------------------------------------------------


def test_a_foreign_net_sibling_vertex_does_not_excuse_the_start():
    _refused(
        _paths(v1=_TRUNK, m1=_BRANCH),
        "starts at", "same-net", "rotated",
        page=_trunk_page(m1_net="MID"),
    )


def test_a_start_in_the_middle_of_a_trunk_run_is_not_an_interior_vertex():
    _refused(
        _paths(v1=_TRUNK, m1=[(150.0, 430.0), (50.0, 430.0), (50.0, 250.0)]),
        "starts at", "interior vertex",
    )


def test_two_same_net_trunks_carrying_one_start_are_ambiguous():
    page = _trunk_page(third_wire=True)
    _refused(
        _paths(
            v1=_TRUNK,
            m2=[(150.0, 400.0), (150.0, 420.0), (200.0, 420.0), (200.0, 450.0)],
            m1=_BRANCH,
        ),
        "不唯一", "无法唯一解释",
        page=page,
    )


def test_changing_both_anchors_at_once_is_refused():
    _refused(
        _paths(v1=_TRUNK, m1=[(150.0, 420.0), (150.0, 250.0)]),
        "both anchors", "不能两端都改",
    )


def test_a_shared_trunk_dependency_cycle_is_refused():
    page = _trunk_page()
    for entry in page["wires"]:
        if entry["primitiveId"] == "m1":
            entry["state"]["Line"] = [100.0, 350.0, 50.0, 350.0, 50.0, 250.0]
    _refused(
        _paths(
            v1=[(50.0, 400.0), (150.0, 400.0), (150.0, 450.0)],
            m1=[(150.0, 400.0), (50.0, 400.0), (50.0, 250.0)],
        ),
        "cycle", "环",
        page=page,
    )


def test_a_start_on_the_paths_own_interior_vertex_is_a_self_reference():
    row = mb._DeclaredAnchor(
        wire_id="v1", net="VIN",
        points=((0.0, 10.0), (5.0, 10.0), (0.0, 10.0), (0.0, 20.0)),
        start_at=(99.0, 99.0), target_point=(0.0, 20.0), pin_label="R1.1",
    )
    with pytest.raises(mb.MoveRefused) as caught:
        mb._declared_anchor_problems(
            [row], host_endpoints=(), touched_ids=set(), touched_ends=(),
        )
    assert "自引用" in str(caught.value), str(caught.value)


# --------------------------------------------------------------------------
# 3. the end anchor: one untouched same-net endpoint, and nothing else
# --------------------------------------------------------------------------


def _endpoint_page(*, add_foreign: bool = False,
                   duplicate: bool = False, touched_old: bool = False) -> dict:
    page = _trunk_page()
    # Only v1 is a boundary wire here; m1's shared-trunk branch is not part of
    # this scenario and would otherwise need a declaration (or a route) of its
    # own.
    page["wires"] = [
        entry for entry in page["wires"] if entry["primitiveId"] != "m1"
    ]
    page["wires"].append({
        "primitiveId": "u1",
        "state": {"Line": [150.0, 420.0, 200.0, 420.0], "Net": "VIN"},
    })
    if add_foreign:
        page["wires"].append({
            "primitiveId": "u2",
            "state": {"Line": [150.0, 420.0, 200.0, 480.0], "Net": "GND"},
        })
    if duplicate:
        page["wires"].append({
            "primitiveId": "u3",
            "state": {"Line": [150.0, 420.0, 100.0, 420.0], "Net": "VIN"},
        })
    if touched_old:
        # A second boundary wire on pin 2 whose far endpoint is the same point.
        page["wires"].append({
            "primitiveId": "m3",
            "state": {
                "Line": [100.0, 350.0, 100.0, 420.0, 150.0, 420.0],
                "Net": "VIN",
            },
        })
    return page


def test_an_untouched_same_net_endpoint_can_carry_the_declared_end(monkeypatch):
    def _no_router(*_args, **_kwargs):
        raise AssertionError("a declared path must not be searched again")

    monkeypatch.setattr(mb.addcomponent, "wire_route", _no_router)
    moves = _plan(
        _paths(v1=[(150.0, 400.0), (150.0, 420.0)]),
        page=_endpoint_page(),
    )
    assert _drawn(moves)["v1"] == ((150.0, 400.0), (150.0, 420.0))
    assert "unaffected same-net" in moves[0].why, moves[0].why


def test_a_foreign_endpoint_at_the_new_end_is_refused():
    _refused(
        _paths(v1=[(150.0, 400.0), (150.0, 420.0)]),
        "ends at", "another net",
        page=_endpoint_page(add_foreign=True),
    )


def test_two_same_net_endpoint_candidates_are_refused():
    _refused(
        _paths(v1=[(150.0, 400.0), (150.0, 420.0)]),
        "ends at", "候选不唯一",
        page=_endpoint_page(duplicate=True),
    )


def test_a_touched_siblings_old_endpoint_is_not_an_unaffected_endpoint():
    _refused(
        _paths(v1=[(150.0, 400.0), (150.0, 420.0)]),
        "ends at", "touched sibling",
        page=_endpoint_page(touched_old=True),
    )


# --------------------------------------------------------------------------
# 4. the old sibling / collinear / crossing rules are unchanged
# --------------------------------------------------------------------------


def _wire(primitive_id: str, points, net: str = "N") -> mb.WireMove:
    return mb.WireMove(primitive_id, net, (), tuple(points), "fixture")


def test_a_same_net_positive_length_overlap_is_still_refused():
    _refused(
        _paths(
            v1=[(150.0, 400.0), (150.0, 450.0)],
            m1=[(150.0, 400.0), (150.0, 450.0), (50.0, 450.0), (50.0, 250.0)],
        ),
        "collinear",
    )


def test_a_foreign_net_positive_length_overlap_is_still_refused():
    _refused(
        _paths(
            v1=[(150.0, 400.0), (150.0, 450.0)],
            m1=[(150.0, 400.0), (150.0, 450.0), (50.0, 450.0), (50.0, 250.0)],
        ),
        "collinear",
        page=_trunk_page(m1_net="MID"),
    )


def test_an_unsanctioned_same_net_tee_is_still_refused():
    left = _wire("v1", [(0.0, 0.0), (50.0, 0.0), (100.0, 0.0)])
    right = _wire("m1", [(50.0, 0.0), (50.0, 50.0)])
    problems = mb._sibling_route_problems([left, right])
    assert problems and "shared endpoint" in problems[0], problems
    # The exact branch-start/interior-vertex pair is the only exemption.
    assert mb._sibling_route_problems(
        [left, right], sanctioned={("m1", "v1", 50.0, 0.0)},
    ) == []
    # ... and it never covers a foreign net.
    foreign = _wire("m1", [(50.0, 0.0), (50.0, 50.0)], net="M")
    assert mb._sibling_route_problems(
        [left, foreign], sanctioned={("m1", "v1", 50.0, 0.0)},
    ), "a foreign-net meeting must never be sanctioned"


def test_a_node_free_ninety_degree_crossing_stays_legal():
    assert mb._sibling_route_problems([
        _wire("v1", [(0.0, 0.0), (100.0, 0.0)]),
        _wire("m1", [(50.0, -50.0), (50.0, 50.0)]),
    ]) == []


# --------------------------------------------------------------------------
# 5. the after projection carries exactly the declared junction
# --------------------------------------------------------------------------


def _layout_before(*, m1_net: str = "VIN", extra_tee: bool = False) -> LayoutPlan:
    segments = [
        LayoutSegment(net="VIN", points=[(100.0, 450.0), (150.0, 450.0)]),
        LayoutSegment(net=m1_net, points=[(100.0, 450.0), (50.0, 450.0), (50.0, 250.0)]),
    ]
    if extra_tee:
        # Two untouched wires tee at (350,300) with no junction: an unrelated
        # before-page defect the projection must not turn into a declaration.
        segments.extend([
            LayoutSegment(net="OTHER", points=[(300.0, 300.0), (400.0, 300.0)]),
            LayoutSegment(net="OTHER", points=[(350.0, 300.0), (350.0, 400.0)]),
        ])
    return LayoutPlan(
        source=LayoutSource(circuit_sha256=HASH, presentation_sha256=HASH),
        parts=[
            LayoutPart(
                part_id="R1", symbol_ref=RESISTOR, symbol_hash=HASH,
                x=100.0, y=400.0, rotation=0.0, reference="R1",
            ),
            LayoutPart(
                part_id="R2", symbol_ref=RESISTOR, symbol_hash=HASH,
                x=50.0, y=300.0, rotation=0.0, reference="R2",
            ),
        ],
        segments=segments,
        junctions=[],
    )


def _branch_plan(*, m1_net: str = "VIN", v1_after=None, m1_after=None):
    return move_block_plan(
        PlanSource(),
        moves=[PlanMove(
            designator="R1", from_at=(100.0, 400.0), from_rotation=0.0,
            to_at=(100.0, 400.0),
        )],
        wire_ops=[
            PlanWireOp(
                primitive_id="v1", kind="redraw", net="VIN",
                points_before=[(100.0, 450.0), (150.0, 450.0)],
                points_after=v1_after or [
                    (100.0, 450.0), (100.0, 420.0), (150.0, 420.0),
                ],
            ),
            PlanWireOp(
                primitive_id="m1", kind="redraw", net=m1_net,
                points_before=[(100.0, 450.0), (50.0, 450.0), (50.0, 250.0)],
                points_after=m1_after or [
                    (100.0, 420.0), (50.0, 420.0), (50.0, 250.0),
                ],
            ),
        ],
        islands=[], designators=["R1"], dx=0.0, dy=0.0,
        attachment_ops=[],
    )


def _project(before, plan):
    return mb.layout_after_move(
        before, plan,
        wire_indices={"v1": 0, "m1": 1},
        pin_tips={"R1": {"1": (100.0, 450.0), "2": (100.0, 350.0)}},
    )


def test_after_projection_writes_exactly_one_junction_and_keeps_identity():
    before = _layout_before()
    after = _project(before, _branch_plan())

    assert len(after.junctions) == 1, after.junctions
    junction = after.junctions[0]
    assert (junction.net, junction.x, junction.y) == ("VIN", 100.0, 420.0)
    assert readability._check_junctions(after) == [], readability._check_junctions(after)

    before_net = readability.derive_netlist(before, PROFILES)
    after_net = readability.derive_netlist(after, PROFILES)
    assert mb._pin_differences(before_net, after_net) == []
    assert after_net.pin_group.get("R1.1") == before_net.pin_group.get("R1.1")
    assert "R2.2" in after_net.pin_group.get("R1.1", ())


def test_after_projection_does_not_derive_a_foreign_net_junction():
    before = _layout_before(m1_net="MID")
    after = _project(before, _branch_plan(m1_net="MID"))
    assert after.junctions == [], after.junctions
    # The geometry itself still tees; only the declaration is withheld.
    assert readability._check_junctions(after), (
        "a foreign-net tee with no junction must stay an undeclared-junction "
        "finding — the projection must not legalise it"
    )


def test_after_projection_does_not_derive_an_endpoint_only_junction():
    after = _project(
        _layout_before(),
        _branch_plan(
            v1_after=[(100.0, 450.0), (150.0, 450.0)],
            m1_after=[(150.0, 450.0), (50.0, 450.0), (50.0, 250.0)],
        ),
    )
    assert after.junctions == [], after.junctions


def test_after_projection_does_not_launder_an_unrelated_before_tee():
    before = _layout_before(extra_tee=True)
    after = _project(
        before,
        _branch_plan(
            v1_after=[(100.0, 450.0), (150.0, 450.0)],
            m1_after=[(100.0, 450.0), (50.0, 450.0), (50.0, 250.0)],
        ),
    )
    assert after.junctions == [], after.junctions


# --------------------------------------------------------------------------
# 6. a move-to target is the path's own end, not the 700AF endpoint exemption
# --------------------------------------------------------------------------


def test_the_shared_target_definition_reads_move_to_and_keep():
    class _Op:
        action = "move-to"
        to_at = (300.0, 250.0)

    assert mb._boundary_target_point((150.0, 250.0), None) == (150.0, 250.0)
    assert mb._boundary_target_point((150.0, 250.0), _Op()) == (300.0, 250.0)

    class _Keep:
        action = "keep"
        to_at = (140.0, 250.0)  # a wire-carried Name ATTR centre

    assert mb._boundary_target_point((150.0, 250.0), _Keep()) == (150.0, 250.0)


def test_a_legal_move_to_end_goes_through_the_anchor_precheck(
        tmp_path, monkeypatch):
    """700AB's stub label: the wire ends at the move-to target (300,250).

    Without one shared target definition the 700AF pre-check reads that end as
    an attempted 700AF endpoint exemption and refuses the plan before the
    bridge — which is exactly how this regression first went red.
    """
    from boardwise.core.changeplan import ChangePlan
    from test_700ab_attachment_move_to import _stub_plan

    _page, out = _stub_plan(tmp_path, monkeypatch)
    plan = ChangePlan.load(out)
    moved = next(
        op for op in plan.change.wire_ops if op.primitive_id == "m1"
    )
    attachment = next(
        op for op in plan.change.attachment_ops
        if op.primitive_id == "MIDLABEL"
    )
    assert attachment.action == "move-to"
    assert tuple(attachment.to_at) == (300.0, 250.0)
    assert tuple(moved.points_after[-1]) == (300.0, 250.0)
    # It is not the wire's own old far endpoint — this is the move-to anchor.
    assert tuple(moved.points_after[-1]) != (150.0, 250.0)
