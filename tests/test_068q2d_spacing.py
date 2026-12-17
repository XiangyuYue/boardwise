"""068Q2d core tests: one net pair, two witnesses, conditions, IPC and screen.

The tests build boards by hand so every number is arithmetic the reader can
redo: each pad is an unrotated ``width x height`` rectangle at ``(x, y)`` and
the distance is edge to edge. Each assertion block is chosen so a mutation of a
causal branch fails it: swapping the same-layer reading for the plan view,
skipping the condition gate, or distorting the corner points.
"""

from __future__ import annotations

import json
import math
from dataclasses import replace

import pytest

from boardwise.core.geometry import MIL_TO_MM, BoardGeometry, PadGeometry
from boardwise.engines.pcbspacing import analyze_net_clearance

SOURCE = {
    "title": "PCB1",
    "uuid": "board-uuid",
    "path": "synthetic.epro2",
    "container": "epro2",
    "boardCount": 1,
}

FACTS = {
    "workingVoltageV": 19,
    "pollutionDegree": 2,
    "insulationType": "基本绝缘",
    "altitudeM": 1000,
}


def _pad(net, comp, x, y, w=60.0, h=60.0, layer=1, angle=0.0, pin="1", shape="RECT"):
    return PadGeometry(
        id=f"{comp}.{pin}",
        component=comp,
        pin_number=pin,
        net=net,
        effective_layer_ids=[layer],
        x=x,
        y=y,
        width=w,
        height=h,
        shape=shape,
        angle=angle,
    )


def _board(*pads):
    return BoardGeometry(pads=list(pads))


def _conditions(rails=None, **overrides):
    facts = dict(FACTS)
    facts.update(overrides)
    return {"conditions": facts, "rails": {"A": 24, "B": 5} if rails is None else rails}


def _table(minimum=0.0508, a="A", b="B"):
    return {
        "schema": "boardwise.safetyGap/1",
        "source": "synthetic clause",
        "groupA": [a],
        "groupB": [b],
        "minimumMm": minimum,
    }


def _run(board, **kwargs):
    kwargs.setdefault("source", SOURCE)
    result = analyze_net_clearance(board, "A", "B", **kwargs)
    # A NaN must never survive serialization (068Q2d forbids it outright).
    json.dumps(result, allow_nan=False, sort_keys=True)
    return result


def test_q1e_shaped_pair_states_both_witnesses():
    result = _run(_board(_pad("A", "J1", 0, 0), _pad("B", "J2", 62, 0)))
    same = result["same"]
    assert result["state"] == "measured"
    assert result["measurements"]["same"]["distance"] == 2.0
    assert same["pair"] == ["J1.1", "J2.1"]
    assert same["points"] == [[30.0, 0.0], [32.0, 0.0]]
    assert same["layers"] == [[1], [1]]
    assert same["shared"] == [1]
    assert same["overlap"] is False
    assert same["mil"] == 2.0
    assert same["mm"] == pytest.approx(2.0 * MIL_TO_MM, abs=0)
    assert math.dist(*same["points"]) == same["mil"]
    assert result["projection"]["mil"] == 2.0
    assert result["schema"] == "boardwise.pcbNetClearance/1"
    assert result["nets"] == ["A", "B"]
    assert result["source"] == SOURCE


def test_diagonal_corner_pair_is_five_mil():
    result = _run(_board(_pad("A", "J1", 0, 0), _pad("B", "J2", 64, 63)))
    same = result["same"]
    assert same["mil"] == 5.0
    assert same["points"] == [[30.0, 30.0], [34.0, 33.0]]
    assert math.dist(*same["points"]) == 5.0


def test_same_layer_reading_is_not_replaced_by_the_projection():
    # B's top pad is 2 mil away; B's bottom pad sits exactly under A and makes
    # the plan-view projection 0. Mutating ``same_layer_only=True`` away turns
    # ``same.mil`` into 0.0 and this assertion red.
    board = _board(
        _pad("A", "J1", 0, 0),
        _pad("B", "J2", 62, 0),
        _pad("B", "J3", 0, 0, layer=2),
    )
    result = _run(board)
    assert result["same"]["mil"] == 2.0
    assert result["same"]["shared"] == [1]
    # The cross-layer pair is the same rectangle in plan view: measurable at 0,
    # but its interiors intersect, so no boundary witness is invented.
    assert result["measurements"]["projection"]["distance"] == 0.0
    assert result["projection"] is None
    assert result["measurements"]["projection"]["shared_layer_ids"] == []
    assert result["measurements"]["same"]["shared_layer_ids"] == [1]
    assert result["state"] == "partial"
    assert any("projection" in reason for reason in result["gaps"])


@pytest.mark.parametrize("layers", [[1, 2], [1, 99], [99]])
def test_a_surface_pad_requires_one_known_face(layers):
    pad = replace(_pad("A", "J1", 0, 0), effective_layer_ids=layers)
    result = _run(_board(pad, _pad("B", "J2", 62, 0, layer=layers[0])))
    assert result["measurements"]["projection"]["distance"] == 2
    assert result["same"] is None and result["projection"] is None
    assert result["state"] == "partial"
    assert any("layer" in reason for reason in result["gaps"])


def test_pin_identity_must_be_unique_across_the_board():
    result = _run(_board(_pad("A", "J1", 0, 0), _pad("B", "J2", 62, 0), _pad("C", "J1", 250, 0)))
    assert result["measurements"]["same"]["distance"] == 2
    assert result["same"] is None and result["state"] == "partial"


@pytest.mark.parametrize("field", ["malformed_records", "consistency_unresolved"])
def test_archive_gaps_also_affect_a_geometry_only_reading(field):
    board = _board(_pad("A", "J1", 0, 0), _pad("B", "J2", 62, 0))
    result = _run(replace(board, stats=replace(board.stats, **{field: 1})))
    assert result["same"]["mil"] == 2
    assert result["state"] == "partial"
    assert any(field in gap for gap in result["gaps"])


def test_non_sixty_pads_and_reversed_axis_are_supported():
    vertical = _run(
        _board(_pad("A", "J1", 0, 0, w=40, h=20), _pad("B", "J2", 0, 30, w=10, h=10))
    )
    assert vertical["same"]["mil"] == 15.0
    assert vertical["same"]["points"] == [[0.0, 10.0], [0.0, 25.0]]

    reversed_axis = _run(
        _board(_pad("A", "J1", 0, 0, w=40, h=20), _pad("B", "J2", -50, 0, w=20, h=20))
    )
    assert reversed_axis["same"]["mil"] == 20.0
    assert reversed_axis["same"]["points"] == [[-20.0, 0.0], [-40.0, 0.0]]


def test_rotated_pad_keeps_measurement_without_inventing_points():
    board = _board(_pad("A", "J1", 0, 0), _pad("B", "J2", 90, 0, angle=30.0))
    result = _run(board)
    assert result["same"] is None
    assert result["measurements"]["same"]["distance"] > 0
    assert result["state"] == "partial"
    assert any("unrotated" in gap for gap in result["gaps"])


def test_partial_identity_is_ambiguity_and_gets_no_coordinates():
    # Two pads claim the same component/pin: ``_pad_for`` must refuse rather
    # than pick the first one.
    board = _board(
        _pad("A", "J1", 0, 0),
        _pad("B", "J2", 62, 0),
        _pad("B", "J2", 62, 0, layer=2),
    )
    result = _run(board)
    assert result["same"] is None
    assert result["measurements"]["same"] is not None
    assert result["state"] == "partial"


def test_area_overlap_reports_no_boundary_witness():
    result = _run(
        _board(_pad("A", "J1", 0, 0), _pad("B", "J2", 20, 0)),
        conditions=_conditions(),
        table=_table(),
    )
    assert result["measurements"]["same"]["distance"] == 0.0
    assert result["measurements"]["same"]["overlapping"] is True
    assert result["same"] is None
    assert result["state"] == "partial"
    assert any("intersect in area" in gap for gap in result["gaps"])
    assert result["screen"]["status"] == "fail"
    assert result["screen"]["check"]["distanceMil"] == 0.0


def test_edge_touch_has_one_contact_point_and_zero_mil():
    result = _run(_board(_pad("A", "J1", 0, 0), _pad("B", "J2", 60, 0)))
    same = result["same"]
    assert same["mil"] == 0.0
    assert same["overlap"] is True
    assert same["points"] == [[30.0, 0.0], [30.0, 0.0]]
    assert result["state"] == "measured"


def test_screen_threshold_boundary_is_decimal():
    board = _board(_pad("A", "J1", 0, 0), _pad("B", "J2", 62, 0))
    at_limit = _run(board, conditions=_conditions(), table=_table(0.0508))
    assert at_limit["screen"]["status"] == "pass"
    assert at_limit["state"] == "measured"

    above = _run(board, conditions=_conditions(), table=_table(0.0508001))
    assert above["screen"]["status"] == "fail"
    assert above["state"] == "measured"


def test_missing_condition_suspends_table_but_keeps_it_reported():
    board = _board(_pad("A", "J1", 0, 0), _pad("B", "J2", 62, 0))
    conditions = _conditions()
    del conditions["conditions"]["insulationType"]
    result = _run(board, conditions=conditions, table=_table(0.127))
    assert result["missing_conditions"] == ["insulationType"]
    assert result["screen"] == {
        "status": "pending",
        "minimumMm": 0.127,
        "source": "synthetic clause",
        "check": None,
        "gaps": ["insulationType"],
    }
    assert result["state"] == "partial"
    assert any("missing conditions" in gap for gap in result["gaps"])


def test_table_without_conditions_is_pending_and_names_all_four():
    board = _board(_pad("A", "J1", 0, 0), _pad("B", "J2", 62, 0))
    result = _run(board, table=_table(0.127))
    assert result["missing_conditions"] == [
        "workingVoltageV",
        "pollutionDegree",
        "insulationType",
        "altitudeM",
    ]
    assert result["screen"]["status"] == "pending"
    assert result["screen"]["minimumMm"] == 0.127
    assert result["screen"]["source"] == "synthetic clause"
    assert result["state"] == "partial"


def test_no_table_is_not_requested_even_with_missing_conditions():
    board = _board(_pad("A", "J1", 0, 0), _pad("B", "J2", 62, 0))
    result = _run(board, conditions={"conditions": {"pollutionDegree": 2}, "rails": {}})
    assert result["screen"]["status"] == "not_requested"
    assert result["missing_conditions"] == ["workingVoltageV", "insulationType", "altitudeM"]
    assert result["state"] == "partial"


def test_missing_rail_is_separate_from_conditions_and_still_reports_ipc_info():
    board = _board(_pad("A", "J1", 0, 0), _pad("B", "J2", 62, 0))
    result = _run(board, conditions=_conditions(rails={"B": 5}), table=_table(0.127))
    assert result["missing_conditions"] == []
    assert result["gaps"].count("A.voltage") == 1
    assert result["ipc"]["status"] == "INFO"
    assert [row["severity"] for row in result["ipc"]["findings"]] == ["INFO"]
    assert result["screen"]["status"] == "fail"  # geometry is still read
    assert result["state"] == "partial"


def test_both_rails_missing_is_unknown_and_not_invented():
    board = _board(_pad("A", "J1", 0, 0), _pad("B", "J2", 62, 0))
    result = _run(board, conditions=_conditions(rails={}))
    assert result["ipc"] == {"status": "unknown", "findings": []}
    assert result["gaps"][:2] == ["A.voltage", "B.voltage"]
    assert result["state"] == "partial"


def test_negative_and_tiny_rails_are_accepted_and_plain_formatted():
    board = _board(_pad("A", "J1", 0, 0), _pad("B", "J2", 62, 0))
    negative = _run(board, conditions=_conditions(rails={"A": -24, "B": 5}))
    assert negative["conditions"]["rails"] == {"A": -24, "B": 5}
    assert negative["ipc"]["status"] == "WARN"

    tiny = _run(board, conditions=_conditions(rails={"A": 1e-07, "B": 5}))
    assert tiny["conditions"]["rails"] == {"A": 1e-07, "B": 5}
    # 1e-07 must reach the rule as ``0.0000001V``; if it were read as missing,
    # the A row would be the "unreadable" INFO and the pair could not be WARN.
    assert tiny["ipc"]["status"] == "WARN"
    assert all("not a voltage this build can read" not in row["message"]
               for row in tiny["ipc"]["findings"])


def test_ipc_ignores_a_third_net_and_warns_on_the_pair():
    board = _board(
        _pad("A", "J1", 0, 0),
        _pad("B", "J2", 62, 0),
        _pad("OTHER", "J9", 1000, 0),
    )
    result = _run(
        board,
        conditions=_conditions(rails={"A": 24, "B": 5, "OTHER": 12}),
        table=_table(0.0508),
    )
    assert result["ipc"]["status"] == "WARN"
    assert len(result["ipc"]["findings"]) == 1
    flattened = json.dumps(result["ipc"]["findings"], ensure_ascii=False)
    assert "OTHER" not in flattened
    assert result["state"] == "measured"


def test_pure_geometry_query_is_measured_and_not_requested():
    result = _run(_board(_pad("A", "J1", 0, 0), _pad("B", "J2", 62, 0)))
    assert result["state"] == "measured"
    assert result["ipc"] == {"status": "not_requested", "findings": []}
    assert result["screen"] == {
        "status": "not_requested",
        "minimumMm": None,
        "source": None,
        "check": None,
        "gaps": [],
    }
    assert result["conditions"] is None
    assert result["missing_conditions"] == []
    assert result["gaps"] == []


def test_cross_layer_only_pair_is_partial_projection_with_no_shared_layer():
    board = _board(_pad("A", "J1", 0, 0), _pad("B", "J2", 70, 0, layer=2))
    result = _run(board, conditions=_conditions(), table=_table(0.127))
    assert result["same"] is None
    assert result["measurements"]["same"] is None
    projection = result["projection"]
    assert projection["mil"] == 10.0
    assert projection["shared"] == []
    assert projection["layers"] == [[1], [2]]
    assert result["screen"]["status"] == "unknown"
    assert result["state"] == "partial"
    assert "no measurable same-layer pair" in result["gaps"]


def test_unknown_net_is_kept_as_missing_evidence():
    result = _run(_board(_pad("A", "J1", 0, 0)))
    assert result["state"] == "partial"
    assert result["same"] is None
    assert result["projection"] is None
    assert "net B: no copper" in result["gaps"]
    assert result["source"] == SOURCE


def test_empty_or_null_source_fields_are_preserved():
    source = dict(SOURCE, title="", uuid=None)
    result = _run(_board(_pad("A", "J1", 0, 0), _pad("B", "J2", 62, 0)), source=source)
    assert result["source"]["title"] == ""
    assert result["source"]["uuid"] is None


def test_invalid_inputs_raise_value_error():
    board = _board(_pad("A", "J1", 0, 0), _pad("B", "J2", 62, 0))
    cases = [
        {"conditions": {"conditions": {"nope": 1}}},
        {"conditions": {"conditions": {"pollutionDegree": True}}},
        {"conditions": {"conditions": {"workingVoltageV": float("nan")}}},
        {"conditions": {"conditions": {"workingVoltageV": 19}, "rails": {"A": float("inf")}}},
        {"conditions": {"conditions": {"workingVoltageV": 19}, "rails": {"A": True}}},
        {"source": {"title": "x", "uuid": "", "path": "", "container": "epro2"}},
        {"source": dict(SOURCE, boardCount=True)},
        {"table": _table(a="B", b="A")},
        {"table": dict(_table(), extra=1)},
    ]
    for kwargs in cases:
        with pytest.raises(ValueError):
            analyze_net_clearance(board, "A", "B", **kwargs)
    with pytest.raises(ValueError):
        analyze_net_clearance(board, "A", "A")
    with pytest.raises(ValueError):
        analyze_net_clearance(board, "", "B")
    with pytest.raises(ValueError):
        analyze_net_clearance(board, "A", "B", conditions=[])
    with pytest.raises(ValueError):
        analyze_net_clearance(board, "A", "B", table=[])


def test_output_is_byte_stable_json_without_nan():
    board = _board(_pad("A", "J1", 0, 0), _pad("B", "J2", 62, 0))
    first = json.dumps(_run(board, conditions=_conditions(), table=_table()), sort_keys=True)
    second = json.dumps(
        analyze_net_clearance(
            board, "A", "B", conditions=_conditions(), table=_table(), source=SOURCE
        ),
        sort_keys=True,
        allow_nan=False,
    )
    assert first == second
