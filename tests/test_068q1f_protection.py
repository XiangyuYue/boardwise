"""Hand-derived witnesses for the 068Q1f positive-feed controls."""

from __future__ import annotations

import json

import pytest

from boardwise.commands import reviewnet
from tools import review_quality_068_protection as p

CASES = (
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

FAULTS = ("F1", "R1", "R2", "R3", "R4", "JP1")
COVERAGES = frozenset(("series", "bypass", "absent", "unknown"))
STATUSES = frozenset(("reachable", "unknown", "absent"))
IMPACTS = frozenset(("lost", "retained", "absent", "unknown"))

#: The declared pin map of the first sample, typed out from the task statement.
NOMINAL_PINS = {
    "J1.2": "GND", "U1.2": "GND", "U2.2": "GND",
    "F1.1": "VIN",
    "F1.2": "BUS",
    "R1.1": "BUS",
    "R1.2": "A",
    "R2.1": "BUS",
    "R2.2": "B",
    "R3.1": "VIN",
    "R3.2": "ALT",
    "R4.1": "ALT",
    "R4.2": "MID",
    "JP1.1": "MID",
    "JP1.2": "BUS",
    "C1.1": "VIN",
    "C1.2": "BUS",
    "J1.1": "VIN",
    "U1.1": "A",
    "U2.1": "B",
}

#: One variant changes pins, another only the declared states, a third neither.
CASE_PINS = {
    "nominal": NOMINAL_PINS,
    "branch_bypass": {**NOMINAL_PINS, "R1.1": "VIN"},
    "direct": {**NOMINAL_PINS, "U1.1": "VIN"},
    "parallel": NOMINAL_PINS,
    "backfeed": {**NOMINAL_PINS, "JP1.2": "A"},
    "partial": {**NOMINAL_PINS, "JP1.2": "A"},
    "unknown_bypass": NOMINAL_PINS,
    "unknown_branch": NOMINAL_PINS,
    "missing_load": {k: v for k, v in NOMINAL_PINS.items() if k != "U2.1"},
    "open_branch": NOMINAL_PINS,
    "open_fuse": NOMINAL_PINS,
    "unknown_fuse": NOMINAL_PINS,
    "bypass_unknown_fuse": NOMINAL_PINS,
    "missing_role": NOMINAL_PINS,
    "same_net": {**NOMINAL_PINS, "F1.2": "VIN"},
    "strapped": {**NOMINAL_PINS, "F1.1": "BUS", "F1.2": "VIN"},
}

#: review-net only answers same-net / series / parallel / none from the declared
#: nets; it must not invent a connection from a conducting state. These are the
#: relations the fixture's own pins give (``direct`` is the one same-net load).
RELATIONS = {
    case: {"U1.1": "none", "U2.1": "none"} for case in CASES
}
RELATIONS["direct"] = {"U1.1": "same-net", "U2.1": "none"}

#: Cases whose ``states`` map is complete (a traversed part is declared closed).
KNOWN_STATES = {
    case: case not in {"unknown_bypass", "unknown_branch", "unknown_fuse", "bypass_unknown_fuse"}
    for case in CASES
}

_SERIES, _BYPASS, _ABSENT, _UNKNOWN = "series", "bypass", "absent", "unknown"
_LOST, _RET, _ABS, _UNK = "lost", "retained", "absent", "unknown"


def _load(coverage, status, impacts, path=None):
    assert set(impacts) == set(FAULTS), impacts
    return {"coverage": coverage, "status": status, "impacts": impacts, "path": path}


NOM_U1 = {"F1": _LOST, "R1": _LOST, "R2": _RET, "R3": _RET, "R4": _RET, "JP1": _RET}
NOM_U2 = {"F1": _LOST, "R1": _RET, "R2": _LOST, "R3": _RET, "R4": _RET, "JP1": _RET}
ALL_RET = {name: _RET for name in FAULTS}
ALL_ABS = {name: _ABS for name in FAULTS}
ALL_UNK = {name: _UNK for name in FAULTS}

#: The hand-derived expectation, one entry per (sample, load).
EXPECT = {
    # VIN -F1- BUS -R1/R2- loads; JP1 and C1 open, so no path avoids F1.
    "nominal": {
        "U1.1": _load(
            _SERIES, "reachable",
            NOM_U1,
            (("F1", "R1"), ("VIN", "BUS", "A")),
        ),
        "U2.1": _load(
            _SERIES, "reachable",
            NOM_U2,
            (("F1", "R2"), ("VIN", "BUS", "B")),
        ),
    },
    # R1.1 moved onto VIN: R1 alone feeds A, so U1.1 has a one-hop bypass.
    "branch_bypass": {
        "U1.1": _load(
            _BYPASS, "reachable",
            {"F1": _RET, "R1": _LOST, "R2": _RET, "R3": _RET, "R4": _RET, "JP1": _RET},
            (("R1",), ("VIN", "A")),
        ),
        "U2.1": _load(
            _SERIES, "reachable",
            NOM_U2,
            (("F1", "R2"), ("VIN", "BUS", "B")),
        ),
    },
    # U1.1 moved onto VIN: zero hops, nothing between source and load.
    "direct": {
        "U1.1": _load(
            _BYPASS, "reachable",
            ALL_RET,
            ((), ("VIN",)),
        ),
        "U2.1": _load(
            _SERIES, "reachable",
            NOM_U2,
            (("F1", "R2"), ("VIN", "BUS", "B")),
        ),
    },
    # JP1 closed: the long VIN -R3- ALT -R4- MID -JP1- BUS route bypasses F1.
    "parallel": {
        "U1.1": _load(
            _BYPASS, "reachable",
            {"F1": _RET, "R1": _LOST, "R2": _RET, "R3": _RET, "R4": _RET, "JP1": _RET},
            (("R3", "R4", "JP1", "R1"), ("VIN", "ALT", "MID", "BUS", "A")),
        ),
        "U2.1": _load(
            _BYPASS, "reachable",
            {"F1": _RET, "R1": _RET, "R2": _LOST, "R3": _RET, "R4": _RET, "JP1": _RET},
            (("R3", "R4", "JP1", "R2"), ("VIN", "ALT", "MID", "BUS", "B")),
        ),
    },
    # JP1.2 moved onto A: MID feeds A, and A -R1- BUS feeds B. Both loads keep a
    # path when F1 opens, and U2.1's zone is reached by walking R1 backwards.
    "backfeed": {
        "U1.1": _load(
            _BYPASS, "reachable",
            ALL_RET,
            (("R3", "R4", "JP1"), ("VIN", "ALT", "MID", "A")),
        ),
        "U2.1": _load(
            _BYPASS, "reachable",
            {"F1": _RET, "R1": _RET, "R2": _LOST, "R3": _RET, "R4": _RET, "JP1": _RET},
            (("R3", "R4", "JP1", "R1", "R2"), ("VIN", "ALT", "MID", "A", "BUS", "B")),
        ),
    },
    # backfeed with R1 open: U1.1 keeps the MID->A route, U2.1 falls back to F1.
    "partial": {
        "U1.1": _load(
            _BYPASS, "reachable",
            {"F1": _RET, "R1": _RET, "R2": _RET, "R3": _LOST, "R4": _LOST, "JP1": _LOST},
            (("R3", "R4", "JP1"), ("VIN", "ALT", "MID", "A")),
        ),
        "U2.1": _load(
            _SERIES, "reachable",
            NOM_U2,
            (("F1", "R2"), ("VIN", "BUS", "B")),
        ),
    },
    # Missing JP1 affects only the alternate route. An unknown initial feed
    # cannot be counted as lost or retained after another component opens.
    "unknown_bypass": {
        "U1.1": _load(_UNKNOWN, "reachable", {**NOM_U1, "F1": _UNK}),
        "U2.1": _load(_UNKNOWN, "reachable", {**NOM_U2, "F1": _UNK}),
    },
    "unknown_branch": {
        "U1.1": _load(_SERIES, "reachable", NOM_U1, (("F1", "R1"), ("VIN", "BUS", "A"))),
        "U2.1": _load(_UNKNOWN, "unknown", ALL_UNK),
    },
    # Only U2.1 is deleted: that load is unknown, U1.1 is untouched,
    # and no fault may borrow the missing evidence to claim reachability.
    "missing_load": {
        "U1.1": _load(
            _SERIES, "reachable",
            NOM_U1,
            (("F1", "R1"), ("VIN", "BUS", "A")),
        ),
        "U2.1": _load(_UNKNOWN, "unknown", ALL_UNK),
    },
    # R2 open: U2.1's zone is cut, U1.1 still reaches A through R1.
    "open_branch": {
        "U1.1": _load(
            _SERIES, "reachable",
            NOM_U1,
            (("F1", "R1"), ("VIN", "BUS", "A")),
        ),
        "U2.1": _load(_ABSENT, "absent", ALL_ABS),
    },
    # F1 open: BUS is stranded, so both loads are absent.
    "open_fuse": {
        "U1.1": _load(_ABSENT, "absent", ALL_ABS),
        "U2.1": _load(_ABSENT, "absent", ALL_ABS),
    },
    # Either load could already be without a feed in the original state.
    "unknown_fuse": {
        "U1.1": _load(_UNKNOWN, "unknown", ALL_UNK),
        "U2.1": _load(_UNKNOWN, "unknown", ALL_UNK),
    },
    # parallel with the fuse state deleted: the bypass stands on its own, so
    # coverage stays bypass and opening F1 stays retained.
    "bypass_unknown_fuse": {
        "U1.1": _load(
            _BYPASS, "reachable",
            {"F1": _RET, "R1": _LOST, "R2": _RET, "R3": _UNK, "R4": _UNK, "JP1": _UNK},
            (("R3", "R4", "JP1", "R1"), ("VIN", "ALT", "MID", "BUS", "A")),
        ),
        "U2.1": _load(
            _BYPASS, "reachable",
            {"F1": _RET, "R1": _RET, "R2": _LOST, "R3": _UNK, "R4": _UNK, "JP1": _UNK},
            (("R3", "R4", "JP1", "R2"), ("VIN", "ALT", "MID", "BUS", "B")),
        ),
    },
    # protection key deleted: coverage is unknown, but the per-part open
    # experiments are still run and still show which part the load needs.
    "missing_role": {
        "U1.1": _load(_UNKNOWN, "reachable", NOM_U1),
        "U2.1": _load(_UNKNOWN, "reachable", NOM_U2),
    },
    # F1.2 moved onto VIN shorts the fuse across VIN and strands BUS: no path.
    "same_net": {
        "U1.1": _load(_ABSENT, "absent", ALL_ABS),
        "U2.1": _load(_ABSENT, "absent", ALL_ABS),
    },
    # same_net with F1.1 moved onto BUS: the fuse is merely turned around, so
    # the series chain is back — and its one hop is walked pin 2 -> pin 1.
    "strapped": {
        "U1.1": _load(
            _SERIES, "reachable",
            NOM_U1,
            (("F1", "R1"), ("VIN", "BUS", "A")),
        ),
        "U2.1": _load(
            _SERIES, "reachable",
            NOM_U2,
            (("F1", "R2"), ("VIN", "BUS", "B")),
        ),
    },
}


@pytest.fixture(scope="module")
def batch(tmp_path_factory):
    out = tmp_path_factory.mktemp("068q1f_protection") / "run"
    return out, p.run(out)


def _rows(summary):
    return {row["case"]: row for row in summary["rows"]}


def _raw(out, row):
    return json.loads((out / row["evidence"]).read_bytes())


def _check_reading(reading, *, pins, load, where, states_known):
    assert isinstance(reading, dict), where
    for key in ("status", "nets", "steps"):
        assert key in reading, (where, key)
    status = reading["status"]
    assert status in STATUSES, (where, status)
    nets, steps = reading["nets"], reading["steps"]
    assert isinstance(nets, list) and all(isinstance(name, str) for name in nets), where
    assert isinstance(steps, list), where
    for step in steps:
        assert isinstance(step, dict) and {"ref", "enter", "leave", "state"} <= set(step), (
            where,
            step,
        )
        assert {step["enter"], step["leave"]} == {step["ref"] + ".1", step["ref"] + ".2"}
        assert step["enter"] in pins and step["leave"] in pins, (where, step)
        assert step["ref"] in {"F1", "R1", "R2", "R3", "R4", "JP1", "C1"}, (where, step)
        assert step["state"] in ({"closed"} if states_known else {"closed", "unknown"}), (
            where,
            step,
        )
    if status == "reachable":
        assert all(step["state"] == "closed" for step in steps)
    if status == "unknown" and nets:
        assert any(step["state"] == "unknown" for step in steps)
    if status == "reachable" or nets:
        assert nets and len(nets) == len(steps) + 1, (where, nets, steps)
        assert nets[0] == pins["J1.1"], (where, nets)
        assert nets[-1] == pins[load], (where, nets)
        for index, step in enumerate(steps):
            assert pins[step["enter"]] == nets[index], (where, index, step)
            assert pins[step["leave"]] == nets[index + 1], (where, index, step)
    elif status == "absent":
        assert steps == [] and nets == [], (where, steps, nets)


def _check_load(case, load, value, pins):
    where = f"{case}/{load}"
    assert isinstance(value, dict), where
    for key in ("coverage", "gaps", "before", "faults"):
        assert key in value, (where, key)
    expected = EXPECT[case][load]

    coverage = value["coverage"]
    assert coverage in COVERAGES, (where, coverage)
    assert coverage == expected["coverage"], (where, coverage)

    gaps = value["gaps"]
    assert isinstance(gaps, list) and all(isinstance(gap, str) for gap in gaps), (where, gaps)
    if coverage == _UNKNOWN:
        assert gaps and all(gap.strip() for gap in gaps), (where, "unknown needs a named gap")

    before = value["before"]
    _check_reading(before, pins=pins, load=load, where=where + "/before",
                   states_known=KNOWN_STATES[case])
    assert before["status"] == expected["status"], (where, before["status"])
    witness = value["faults"]["F1"]["after"] if coverage == _BYPASS else before
    if case in ("parallel", "backfeed"):
        assert [step["ref"] for step in before["steps"]] == ["F1", "R1" if load == "U1.1" else "R2"]
    refs = [step["ref"] for step in witness["steps"]]
    if coverage in (_SERIES, _BYPASS):
        assert before["status"] == "reachable", (where, "a claimed path must be reachable")
    elif coverage == _ABSENT:
        assert before["status"] == "absent", (where, "absent coverage must read absent")
    if coverage == _SERIES:
        assert "F1" in refs, (where, "a series path must pass F1", refs)
    elif coverage == _BYPASS:
        assert "F1" not in refs, (where, "a bypass path must avoid F1", refs)
    if expected["path"] is not None:
        want_refs, want_nets = expected["path"]
        assert before["status"] == "reachable", (where, before["status"])
        assert tuple(refs) == want_refs, (where, refs, want_refs)
        assert tuple(witness["nets"]) == want_nets, (where, witness["nets"], want_nets)
    return value


def _check_faults(case, load, value, pins):
    where = f"{case}/{load}/faults"
    faults = value["faults"]
    assert set(faults) == set(FAULTS), (where, sorted(faults))
    for name in FAULTS:
        entry = faults[name]
        assert isinstance(entry, dict), (where, name)
        assert "after" in entry and "impact" in entry, (where, name, sorted(entry))
        impact = entry["impact"]
        assert impact in IMPACTS, (where, name, impact)
        assert impact == EXPECT[case][load]["impacts"][name], (
            where,
            name,
            impact,
            EXPECT[case][load]["impacts"][name],
        )
        after = entry["after"]
        _check_reading(after, pins=pins, load=load, where=f"{where}/{name}/after",
                       states_known=KNOWN_STATES[case])
        assert name not in [step["ref"] for step in after["steps"]], (
            where, name, "a removed part is still walked")
        if impact == _RET:
            assert after["status"] == "reachable", (where, name, after["status"])
        elif impact in (_LOST, _ABS):
            assert after["status"] == "absent", (where, name, after["status"])
        else:
            assert after["status"] in {"unknown", "absent"}, (where, name, after["status"])


def test_summary_rows_metrics_and_evidence_files(batch):
    out, summary = batch
    assert (out / "summary.json").is_file()
    assert json.loads((out / "summary.json").read_bytes()) == summary

    rows = summary["rows"]
    assert [row["case"] for row in rows] == list(CASES)
    assert len({row["evidence"] for row in rows}) == len(CASES)
    assert sum(len(row["loads"]) for row in rows) == 32

    metrics = summary["metrics"]
    for key, value in (
        ("controls", 16),
        ("matches", 16),
        ("loads", 32),
        ("simulations", 192),
    ):
        assert metrics[key] == value, (key, metrics.get(key))

    for row in rows:
        assert row["agrees"] is True, row["case"]
        assert row["evidence"] == row["case"] + ".json", row["evidence"]
        assert set(row["loads"]) == {"U1.1", "U2.1"}, row["case"]


@pytest.mark.parametrize("case", CASES)
def test_each_group_states_one_unique_fixture(batch, case):
    out, summary = batch
    row = _rows(summary)[case]
    raw = _raw(out, row)
    assert "spec" in raw, case
    pins = raw["pins"]
    assert isinstance(pins, dict) and all(
        isinstance(key, str) and isinstance(net, str) for key, net in pins.items()
    ), case
    assert pins == CASE_PINS[case], case
    if case == "missing_load":
        assert "U2.1" not in pins and pins["U2.2"] == "GND"

    queries = raw["queries"]
    assert set(queries) == {"U1.1", "U2.1"}, case
    for load in ("U1.1", "U2.1"):
        query = queries[load]
        assert isinstance(query, dict) and "exit" in query, (case, load, query)
        if load in pins:
            assert query["exit"] == 0, (case, load)
            answer = query["answer"]
            assert isinstance(answer, dict), (case, load)
            assert answer["schema"] == reviewnet.SCHEMA, (case, load)
            assert answer["kind"] == reviewnet.KIND_CONNECTION, (case, load)
            assert answer["ok"] is True, (case, load, answer.get("refusal"))
            assert answer["from"]["ref"] == "J1.1", (case, load)
            assert answer["to"]["ref"] == load, (case, load)
            assert answer["from"]["net"] == pins["J1.1"], (case, load)
            assert answer["to"]["net"] == pins[load], (case, load)
            assert answer["relation"] == RELATIONS[case][load], (case, load)
        else:
            assert query["exit"] == 2, (case, load)
            assert query["answer"]["ok"] is False
            assert query["answer"]["refusal"] == "unknown-pin"


@pytest.mark.parametrize("case", CASES)
def test_assess_restates_the_row_and_the_path_is_pin_by_pin(batch, case):
    out, summary = batch
    row = _rows(summary)[case]
    raw = _raw(out, row)
    loads = p.assess(raw)
    assert loads == row["loads"], case
    assert set(loads) == {"U1.1", "U2.1"}, case
    for load in ("U1.1", "U2.1"):
        _check_load(case, load, loads[load], raw["pins"])


@pytest.mark.parametrize("case", CASES)
def test_one_part_open_impact_is_exact(batch, case):
    out, summary = batch
    row = _rows(summary)[case]
    raw = _raw(out, row)
    for load in ("U1.1", "U2.1"):
        _check_faults(case, load, row["loads"][load], raw["pins"])


def test_reverse_paths_are_walked(batch):
    """A path may enter a part at pin 2; both mutants of that rule must redden."""
    _, summary = batch
    rows = _rows(summary)

    backfeed = {
        step["ref"]: step for step in rows["backfeed"]["loads"]["U2.1"]["faults"]["F1"]["after"]["steps"]
    }
    assert backfeed["R1"]["enter"] == "R1.2", backfeed["R1"]
    assert backfeed["R1"]["leave"] == "R1.1", backfeed["R1"]
    assert rows["backfeed"]["loads"]["U2.1"]["coverage"] == "bypass"

    strapped = {
        step["ref"]: step for step in rows["strapped"]["loads"]["U1.1"]["before"]["steps"]
    }
    assert strapped["F1"]["enter"] == "F1.2", strapped["F1"]
    assert strapped["F1"]["leave"] == "F1.1", strapped["F1"]
    assert rows["strapped"]["loads"]["U1.1"]["coverage"] == "series"


def test_missing_state_is_not_read_as_open(batch):
    """Deleting a state must never turn a possible path into ``absent``."""
    _, summary = batch
    rows = _rows(summary)

    for case, load in (
        ("unknown_branch", "U2.1"),
        ("unknown_fuse", "U1.1"),
        ("unknown_fuse", "U2.1"),
    ):
        value = rows[case]["loads"][load]
        assert value["coverage"] == "unknown", (case, load)
        assert value["before"]["status"] == "unknown", (case, load)

    for load in ("U1.1", "U2.1"):
        value = rows["bypass_unknown_fuse"]["loads"][load]
        assert value["coverage"] == "bypass", (load, "an independent bypass survives a missing fuse state")
        assert value["faults"]["F1"]["impact"] == "retained", (load, value["faults"]["F1"])

    value = rows["missing_load"]["loads"]["U2.1"]
    assert value["coverage"] == "unknown" and value["before"]["status"] == "unknown", value
    assert value["gaps"], "an unknown pin must name its gap"


def test_missing_evidence_is_not_borrowed_and_role_loss_keeps_the_experiments(batch):
    _, summary = batch
    rows = _rows(summary)

    # missing_load may not disturb U1.1, which is fully stated.
    missing = rows["missing_load"]["loads"]["U1.1"]
    nominal = rows["nominal"]["loads"]["U1.1"]
    assert missing["coverage"] == nominal["coverage"] == "series"
    assert missing["before"]["status"] == nominal["before"]["status"] == "reachable"
    assert missing["faults"] == nominal["faults"]

    # No protection role: coverage is unknown, yet every part is still opened.
    loads = rows["missing_role"]["loads"]
    for load in ("U1.1", "U2.1"):
        value = loads[load]
        assert value["coverage"] == "unknown" and value["gaps"], (load, value)
        assert set(value["faults"]) == set(FAULTS), load
    assert loads["U1.1"]["faults"]["F1"]["impact"] == "lost"
    assert loads["U2.1"]["faults"]["R2"]["impact"] == "lost"
