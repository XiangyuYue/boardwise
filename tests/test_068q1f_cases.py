"""068Q1f: sixteen synthetic protection cases, one leaf field apart, read for real.

Every non-base case is checked against its parent's written pair through a
second, tiny reader that asserts **exactly one leaf** differs and which one —
so a verdict change downstream can be attributed to that field. The netlist
side is then read by the production ``parse_enet`` + ``NetlistView``, pin by
pin, against nets recomputed here from the same change table.

``nominal`` is the reference. ``branch_bypass``/``direct`` state a bypass on
the netlist side, ``parallel``/``backfeed``/``partial`` on the condition side,
and ``strapped`` reverses ``F1`` after ``same_net`` already put both its pins
on VIN.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from boardwise.core.netlist import NetlistView, UnknownPinError
from boardwise.parsers.enet import parse_enet
from tools import review_quality_068_protection_cases as cases

#: The documented order, reference first, then one variable each.
ORDER = (
    "nominal",
    "branch_bypass",
    "direct",
    "parallel",
    "backfeed",
    "partial",
    "unknown_bypass",
    "unknown_branch",
    "missing_load",
    "open_branch",
    "open_fuse",
    "unknown_fuse",
    "bypass_unknown_fuse",
    "missing_role",
    "same_net",
    "strapped",
)

#: case -> the parent it is one leaf away from (the reference has none).
PARENT = {
    "branch_bypass": "nominal",
    "direct": "nominal",
    "parallel": "nominal",
    "backfeed": "parallel",
    "partial": "backfeed",
    "unknown_bypass": "nominal",
    "unknown_branch": "nominal",
    "missing_load": "nominal",
    "open_branch": "nominal",
    "open_fuse": "nominal",
    "unknown_fuse": "nominal",
    "bypass_unknown_fuse": "parallel",
    "missing_role": "nominal",
    "same_net": "nominal",
    "strapped": "same_net",
}

#: Marks a leaf the child removes; every other entry is the exact new value.
GONE = object()

#: case -> (the one leaf that moves, its new value). Paths address the written
#: document pair: ``("enet", ...)`` is the netlist, ``("json", ...)`` the
#: declared DC work condition.
CHANGE = {
    "branch_bypass": (("enet", "components", "R1", "pinInfoMap", "1", "net"), "VIN"),
    "direct": (("enet", "components", "U1", "pinInfoMap", "1", "net"), "VIN"),
    "parallel": (("json", "states", "JP1"), "closed"),
    "backfeed": (("enet", "components", "JP1", "pinInfoMap", "2", "net"), "A"),
    "partial": (("json", "states", "R1"), "open"),
    "unknown_bypass": (("json", "states", "JP1"), GONE),
    "unknown_branch": (("json", "states", "R2"), GONE),
    "missing_load": (("enet", "components", "U2", "pinInfoMap", "1"), GONE),
    "open_branch": (("json", "states", "R2"), "open"),
    "open_fuse": (("json", "states", "F1"), "open"),
    "unknown_fuse": (("json", "states", "F1"), GONE),
    "bypass_unknown_fuse": (("json", "states", "F1"), GONE),
    "missing_role": (("json", "protection"), GONE),
    "same_net": (("enet", "components", "F1", "pinInfoMap", "2", "net"), "VIN"),
    "strapped": (("enet", "components", "F1", "pinInfoMap", "1", "net"), "BUS"),
}

#: designator -> {pin: net}; the frozen fixture, stated here independently of
#: the generator's own ``_PARTS`` table.
BASE_NETS = {
    "J1": {"1": "VIN", "2": "GND"},
    "U1": {"1": "A", "2": "GND"},
    "U2": {"1": "B", "2": "GND"},
    "F1": {"1": "VIN", "2": "BUS"},
    "R1": {"1": "BUS", "2": "A"},
    "R2": {"1": "BUS", "2": "B"},
    "R3": {"1": "VIN", "2": "ALT"},
    "R4": {"1": "ALT", "2": "MID"},
    "JP1": {"1": "MID", "2": "BUS"},
    "C1": {"1": "VIN", "2": "BUS"},
}

#: designator -> value.
BASE_VALUES = {
    "J1": "Supply",
    "U1": "Load A",
    "U2": "Load B",
    "F1": "Fuse",
    "R1": "0R",
    "R2": "0R",
    "R3": "0R",
    "R4": "0R",
    "JP1": "Strap",
    "C1": "100nF",
}

#: The declared DC work condition of the reference, verbatim.
BASE_STATES = {
    "F1": "closed",
    "R1": "closed",
    "R2": "closed",
    "R3": "closed",
    "R4": "closed",
    "JP1": "open",
    "C1": "open",
}


def _ancestors(name: str) -> list[str]:
    """``nominal`` .. ``name``, the order the single leaves are applied in."""
    steps = [name]
    while steps[-1] in PARENT:
        steps.append(PARENT[steps[-1]])
    return list(reversed(steps))


def _diff(before: object, after: object, path: tuple[str, ...] = ()) -> list[tuple]:
    """``(path, old, new)`` per leaf; a missing key is one whole-leaf change."""
    changes: list[tuple] = []
    if isinstance(before, dict) and isinstance(after, dict):
        for key in sorted(set(before) | set(after)):
            if key not in before:
                changes.append((path + (key,), GONE, after[key]))
            elif key not in after:
                changes.append((path + (key,), before[key], GONE))
            else:
                changes.extend(_diff(before[key], after[key], path + (key,)))
    elif before != after:
        changes.append((path, before, after))
    return changes


def _pair(directory: Path, name: str) -> dict:
    """One case as the two files say it, decoded here and not by boardwise."""
    return {
        "enet": json.loads((directory / f"{name}.enet").read_bytes()),
        "json": json.loads((directory / f"{name}.json").read_bytes()),
    }


def _expected_nets(name: str) -> dict[str, dict[str, str]]:
    nets = {ref: dict(pins) for ref, pins in BASE_NETS.items()}
    for step in _ancestors(name):
        if step == "nominal":
            continue
        path, value = CHANGE[step]
        if path[:2] != ("enet", "components"):
            continue
        ref, section, number = path[2], path[3], path[4]
        assert section == "pinInfoMap"
        if len(path) == 6:
            assert path[5] == "net"
            nets[ref][number] = value
        else:
            assert len(path) == 5
            del nets[ref][number]
    return nets


def test_the_sixteen_cases_are_the_documented_order():
    assert isinstance(cases.CASES, tuple)
    assert cases.CASES == ORDER
    assert len(set(cases.CASES)) == 16
    for name, parent in PARENT.items():
        assert ORDER.index(parent) < ORDER.index(name), name


def test_writer_names_sixteen_pairs_and_repeats_byte_for_byte(tmp_path):
    paths = cases.write_cases(tmp_path / "in")
    assert [path.name for path in paths] == [f"{name}.enet" for name in ORDER]
    expected = sorted(f"{name}.{kind}" for name in ORDER for kind in ("enet", "json"))
    assert sorted(p.name for p in (tmp_path / "in").iterdir()) == expected
    cases.write_cases(tmp_path / "deeper" / "again")
    for name in expected:
        first = (tmp_path / "in" / name).read_bytes()
        second = (tmp_path / "deeper" / "again" / name).read_bytes()
        assert first == second, name


def test_nominal_is_the_declared_fixture(tmp_path):
    cases.write_cases(tmp_path)
    netlist = json.loads((tmp_path / "nominal.enet").read_bytes())
    assert netlist == {
        "version": "1.0",
        "components": {
            ref: {
                "props": {"Designator": ref, "Value": BASE_VALUES[ref]},
                "pinInfoMap": {pin: {"net": net} for pin, net in pins.items()},
            }
            for ref, pins in BASE_NETS.items()
        },
    }
    assert json.loads((tmp_path / "nominal.json").read_bytes()) == {
        "source": "J1.1",
        "loads": ["U1.1", "U2.1"],
        "protection": "F1",
        "states": dict(BASE_STATES),
    }


@pytest.mark.parametrize("name", ORDER[1:])
def test_every_other_case_is_one_leaf_away_from_its_parent(tmp_path, name):
    cases.write_cases(tmp_path)
    parent = PARENT[name]
    changes = _diff(_pair(tmp_path, parent), _pair(tmp_path, name))
    assert len(changes) == 1, (name, changes)
    path, before, after = changes[0]
    expected_path, expected = CHANGE[name]
    assert path == expected_path
    assert after == expected


def test_every_condition_keeps_the_declared_shape(tmp_path):
    cases.write_cases(tmp_path)
    keys = {"source", "loads", "protection", "states"}
    for name in ORDER:
        data = json.loads((tmp_path / f"{name}.json").read_bytes())
        expected_keys = keys - {"protection"} if name == "missing_role" else keys
        assert set(data) == expected_keys, name
        assert data["source"] == "J1.1"
        assert data["loads"] == ["U1.1", "U2.1"]
        if "protection" in data:
            assert data["protection"] == "F1"
        assert data["states"]["C1"] == "open"
        assert set(data["states"]) <= set(BASE_STATES)
        assert set(data["states"].values()) <= {"closed", "open"}
        states = dict(BASE_STATES)
        for step in _ancestors(name):
            if step == "nominal":
                continue
            path, value = CHANGE[step]
            if path[:2] != ("json", "states"):
                continue
            if value is GONE:
                del states[path[2]]
            else:
                states[path[2]] = value
        assert data["states"] == states, name


@pytest.mark.parametrize("name", ORDER)
def test_every_pin_reads_back_from_the_written_netlist(tmp_path, name):
    cases.write_cases(tmp_path)
    expected = _expected_nets(name)
    model = parse_enet(tmp_path / f"{name}.enet")
    view = NetlistView.from_model(model)
    assert view.ambiguous_designators() == ()
    assert {ref.designator for ref in view.pin_refs()} == set(expected)
    for designator, pins in expected.items():
        ordered = tuple(dict.fromkeys(pins[number] for number in sorted(pins)))
        assert view.nets_of(designator) == ordered
        for number, net in pins.items():
            assert view.net_of(designator, number) == net
    removed = [
        (designator, number)
        for designator, pins in BASE_NETS.items()
        for number in pins
        if number not in expected[designator]
    ]
    assert removed == ([("U2", "1")] if name == "missing_load" else [])
    present = {(ref.designator, ref.number) for ref in view.pin_refs()}
    for designator, number in removed:
        assert (designator, number) not in present
        with pytest.raises(UnknownPinError):
            view.net_of(designator, number)
