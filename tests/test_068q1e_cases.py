"""068Q1e: twelve cross-net spacing archives, one field apart, read for real.

Every non-base case is checked twice: against its parent's raw ``.epru`` and
``.json`` records (a second, tiny reader — **exactly one field** differs), and
through ``pcbreview.review_units`` + ``measure.net_clearance`` (the pad centres,
nets, effective layers and the gap they produce). ``moved`` shows the nearest
pair can migrate (J1-J3 -> J2-J4) instead of only widening; ``masked`` /
``masked_tight`` show a cross-layer plan-view ``0.0`` must not bury a same-layer
gap; ``cross_only`` shows the same board with no same-layer pair at all.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from boardwise.core import measure
from boardwise.engines.pcbreview import review_units
from tools import review_quality_068_spacing_cases as cases

#: case -> the parent it is one field away from.
PARENT = {"moved": "nominal", "moved_tight": "moved", "ipc_equal": "nominal",
          "diagonal": "ipc_equal", "touch": "nominal", "masked": "touch",
          "cross_only": "masked", "no_insulation": "nominal",
          "no_voltage": "nominal", "bottom_pair": "cross_only",
          "masked_tight": "masked"}
#: case -> (COMPONENT record id, the one body field that moves).
FIELD = {"moved": ("comp-j3", "x"), "moved_tight": ("comp-j4", "x"),
         "ipc_equal": ("comp-j3", "x"), "diagonal": ("comp-j3", "y"),
         "touch": ("comp-j3", "x"), "masked": ("comp-j3", "layerId"),
         "cross_only": ("comp-j4", "layerId"), "bottom_pair": ("comp-j1", "layerId"),
         "masked_tight": ("comp-j4", "x")}
#: case -> the one JSON field it removes (no geometry of its own).
DROP = {"no_insulation": ("conditions", "insulationType"), "no_voltage": ("rails", "HV")}
#: designator -> (x, y, effective copper layers, net); index order used by EDIT.
PADS = {"J1": (0.0, 0.0, [1], "HV"), "J2": (200.0, 0.0, [1], "HV"),
        "J3": (62.0, 0.0, [1], "LV"), "J4": (268.0, 0.0, [1], "LV")}
EDIT = {"moved": ("J3", 0, 70.0), "moved_tight": ("J4", 0, 263.0),
        "ipc_equal": ("J3", 0, 64.0), "diagonal": ("J3", 1, 63.0),
        "touch": ("J3", 0, 60.0), "masked": ("J3", 2, [2]),
        "cross_only": ("J4", 2, [2]), "bottom_pair": ("J1", 2, [2]),
        "masked_tight": ("J4", 0, 263.0)}
FIXED_DATE = (2020, 1, 1, 0, 0, 0)


def _rows(path: Path) -> list[tuple[dict, object]]:
    """``(envelope, body)`` per record, decoded here and not by boardwise."""
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        assert [i.filename for i in infos] == ["project2.json", "board.epru"]
        assert all(i.date_time == FIXED_DATE for i in infos), infos
        assert all(i.compress_type == zipfile.ZIP_STORED for i in infos), infos
        text = archive.read("board.epru").decode("utf-8")
    rows = []
    for line in text.split("\n"):
        if line:
            head, _, body = line.partition("||")
            rows.append((json.loads(head), json.loads(body[:-1] if body.endswith("|") else body)))
    return rows


def _board(path: Path):
    """The one PCB unit, parsed by the same reader the review uses."""
    units = review_units(path)
    assert len(units) == 1
    title, board_uuid, read, _model = units[0]
    assert (title, board_uuid) == ("PCB1", "")
    return read()


def _gap(board, *, same_layer: bool):
    return measure.net_clearance(board, "HV", "LV", same_layer_only=same_layer)


def _expected(name: str) -> dict[str, list]:
    """The pads this case must parse to: the base plus every ancestor's edit."""
    pads = {key: list(value) for key, value in PADS.items()}
    chain, step = [], name
    while step in EDIT:
        chain.append(step)
        step = PARENT[step]
    for step in reversed(chain):
        designator, index, value = EDIT[step]
        pads[designator][index] = value
    return pads


def test_writer_names_twelve_pairs_and_repeats_byte_for_byte(tmp_path):
    assert cases.write_cases(tmp_path / "in") is None
    cases.write_cases(tmp_path / "deeper" / "again")
    expected = sorted(f"{name}.{kind}" for name in cases.CASES for kind in ("epro2", "json"))
    assert sorted(p.name for p in (tmp_path / "in").iterdir()) == expected
    for name in expected:
        first = (tmp_path / "in" / name).read_bytes()
        second = (tmp_path / "deeper" / "again" / name).read_bytes()
        assert first == second, name


def test_every_case_is_one_field_away_from_its_parent(tmp_path):
    cases.write_cases(tmp_path)
    for name, parent in PARENT.items():
        rows = _rows(tmp_path / f"{name}.epro2")
        old_rows = _rows(tmp_path / f"{parent}.epro2")
        data = json.loads((tmp_path / f"{name}.json").read_bytes())
        old_data = json.loads((tmp_path / f"{parent}.json").read_bytes())
        assert rows[0][1] == {"docType": "PCB", "uuid": "pcb-068q1e", "editVersion": "4.1.60"}
        if name in DROP:
            assert rows == old_rows
            section, key = DROP[name]
            assert set(old_data[section]) - set(data[section]) == {key}
            assert {k: v for k, v in old_data.items() if k != section} == {
                k: v for k, v in data.items() if k != section}
            assert data[section] == {k: v for k, v in old_data[section].items() if k != key}
        else:
            assert data == old_data
            assert len(rows) == len(old_rows)
            changed = [(new, old) for new, old in zip(rows, old_rows) if new != old]
            assert len(changed) == 1, (name, changed)
            (envelope, body), (_, before) = changed[0]
            assert (envelope["type"], envelope["id"]) == ("COMPONENT", FIELD[name][0])
            assert {k for k in body if body[k] != before.get(k)} == {FIELD[name][1]}


@pytest.mark.parametrize("name", cases.CASES)
def test_the_parsed_pads_carry_the_stated_centre_layer_and_net(tmp_path, name):
    cases.write_cases(tmp_path)
    board = _board(tmp_path / f"{name}.epro2")
    assert not (board.tracks or board.vias or board.pours)
    expected = _expected(name)
    pads = {pad.component: pad for net in ("HV", "LV") for pad in board.net(net).pads}
    assert set(pads) == set(expected)
    for designator, (x, y, layers, net) in expected.items():
        pad = pads[designator]
        assert (pad.x, pad.y) == (x, y)
        assert pad.effective_layer_ids == layers
        assert (pad.net, pad.shape, pad.width, pad.height, pad.angle) == (
            net, "RECT", 60.0, 60.0, 0.0)


@pytest.mark.parametrize("name,mils,pair,layers", [
    ("nominal", 2.0, ("J1", "J3"), [1]),
    ("moved", 8.0, ("J2", "J4"), [1]),          # the nearest pair migrates
    ("moved_tight", 3.0, ("J2", "J4"), [1]),
    ("ipc_equal", 4.0, ("J1", "J3"), [1]),
    ("diagonal", 5.0, ("J1", "J3"), [1]),
    ("touch", 0.0, ("J1", "J3"), [1]),
    ("bottom_pair", 0.0, ("J1", "J3"), [2]),
    ("no_insulation", 2.0, ("J1", "J3"), [1]),
    ("no_voltage", 2.0, ("J1", "J3"), [1]),
])
def test_the_same_layer_gap_and_the_pair_it_belongs_to(tmp_path, name, mils, pair, layers):
    cases.write_cases(tmp_path)
    result = _gap(_board(tmp_path / f"{name}.epro2"), same_layer=True)
    assert result is not None
    assert (result.distance, result.shared_layer_ids) == (mils, layers)
    assert {result.element_a_detail["component"], result.element_b_detail["component"]} == set(pair)
    assert result.element_a_detail["kind"] == result.element_b_detail["kind"] == "pad"
    assert result.element_a_detail["layers"] == result.element_b_detail["layers"] == layers


def test_a_cross_layer_plan_view_zero_does_not_mask_the_same_layer_risk(tmp_path):
    cases.write_cases(tmp_path)
    for name, mils in (("masked", 8.0), ("masked_tight", 3.0)):
        board = _board(tmp_path / f"{name}.epro2")
        plan = _gap(board, same_layer=False)
        assert (plan.distance, plan.shared_layer_ids) == (0.0, [])
        assert plan.element_a_detail["layers"] != plan.element_b_detail["layers"]
        result = _gap(board, same_layer=True)
        assert (result.distance, result.shared_layer_ids) == (mils, [1])
        assert {result.element_a_detail["component"], result.element_b_detail["component"]} == {"J2", "J4"}
    assert _gap(_board(tmp_path / "cross_only.epro2"), same_layer=True) is None


def test_conditions_are_verbatim_and_the_two_drops_leave_the_geometry_alone(tmp_path):
    cases.write_cases(tmp_path)
    base = json.loads((tmp_path / "nominal.json").read_bytes())
    assert base == {
        "rails": {"HV": 24, "LV": 5},
        "conditions": {"workingVoltageV": 19, "pollutionDegree": 2,
                       "insulationType": "基本绝缘", "altitudeM": 1000},
    }
    for name, (section, key) in DROP.items():
        data = json.loads((tmp_path / f"{name}.json").read_bytes())
        assert key not in data[section]
        assert sum(len(value) for value in data.values()) == 5  # base 2 + 4, one gone
        assert _gap(_board(tmp_path / f"{name}.epro2"), same_layer=True).distance == 2.0
