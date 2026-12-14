"""Sixteen synthetic single-source/two-load protection cases for 068Q1f.

The fixture is one supply ``J1`` (VIN/GND), two loads ``U1`` on net A and
``U2`` on net B, a series fuse ``F1`` (VIN -> BUS), the branch resistors
``R1``/``R2`` (BUS -> A / BUS -> B), an alternative feed ``R3``/``R4``
(VIN -> ALT -> MID) with a strap ``JP1`` (MID -> BUS), and a decoupling
capacitor ``C1`` (VIN -> BUS) stated open in every case.

Every ``<name>.enet`` is canonical JSON ``{"version": "1.0", "components":
{...}}`` keyed by designator, and every ``<name>.json`` is the declared DC
work condition, verbatim:

.. code-block:: json

    {"source": "J1.1", "loads": ["U1.1", "U2.1"], "protection": "F1",
     "states": {"F1": "closed", "R1": "closed", "R2": "closed",
                "R3": "closed", "R4": "closed", "JP1": "open", "C1": "open"}}

``nominal`` is the reference. Every other case is **one leaf field** away from
its parent — the diff a test can attribute a verdict change to:

======================  ==============  =====================================
case                    parent          the one stated difference
======================  ==============  =====================================
``branch_bypass``       ``nominal``     R1.1 net BUS -> VIN
``direct``              ``nominal``     U1.1 net A -> VIN
``parallel``            ``nominal``     states.JP1 open -> closed
``backfeed``            ``parallel``    JP1.2 net BUS -> A
``partial``             ``backfeed``    states.R1 closed -> open
``unknown_bypass``      ``nominal``     states.JP1 removed
``unknown_branch``      ``nominal``     states.R2 removed
``missing_load``        ``nominal``     U2 pin 1 (net B) removed
``open_branch``         ``nominal``     states.R2 closed -> open
``open_fuse``           ``nominal``     states.F1 closed -> open
``unknown_fuse``        ``nominal``     states.F1 removed
``bypass_unknown_fuse`` ``parallel``    states.F1 removed
``missing_role``        ``nominal``     ``protection`` key removed
``same_net``            ``nominal``     F1.2 net BUS -> VIN
``strapped``            ``same_net``    F1.1 net VIN -> BUS
======================  ==============  =====================================

The two files of a case are one document pair: ``parallel`` differs from
``nominal`` in the condition only and ``branch_bypass`` in the netlist only.
Nothing here reads a real project, a holdout set, the network or the editor;
these are unsigned development controls.
"""

from __future__ import annotations

import copy
from pathlib import Path

from tools.review_quality_068_cases import _part, write_json

__all__ = ["CASES", "SCENARIO", "write_cases"]

#: The sixteen controls, reference first, then one variable each.
CASES: tuple[str, ...] = (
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

#: The declared DC work condition every case is measured against.
SCENARIO: dict = {
    "source": "J1.1",
    "loads": ["U1.1", "U2.1"],
    "protection": "F1",
    "states": {
        "F1": "closed",
        "R1": "closed",
        "R2": "closed",
        "R3": "closed",
        "R4": "closed",
        "JP1": "open",
        "C1": "open",
    },
}

#: ``(designator, value, [pin 1 net, pin 2 net])`` in the frozen fixture order.
_PARTS = (
    ("J1", "Supply", ("VIN", "GND")),
    ("U1", "Load A", ("A", "GND")),
    ("U2", "Load B", ("B", "GND")),
    ("F1", "Fuse", ("VIN", "BUS")),
    ("R1", "0R", ("BUS", "A")),
    ("R2", "0R", ("BUS", "B")),
    ("R3", "0R", ("VIN", "ALT")),
    ("R4", "0R", ("ALT", "MID")),
    ("JP1", "Strap", ("MID", "BUS")),
    ("C1", "100nF", ("VIN", "BUS")),
)

#: Each case's parent; the reference has none.
_PARENT = {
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

#: The single leaf each case changes relative to its parent. Ops are replayed
#: in chain order, so a grandchild carries its ancestors' edits too.
_DELTA = {
    "nominal": (),
    "branch_bypass": (("pin", "R1", "1", "VIN"),),
    "direct": (("pin", "U1", "1", "VIN"),),
    "parallel": (("state", "JP1", "closed"),),
    "backfeed": (("pin", "JP1", "2", "A"),),
    "partial": (("state", "R1", "open"),),
    "unknown_bypass": (("drop_state", "JP1"),),
    "unknown_branch": (("drop_state", "R2"),),
    "missing_load": (("drop_pin", "U2", "1"),),
    "open_branch": (("state", "R2", "open"),),
    "open_fuse": (("state", "F1", "open"),),
    "unknown_fuse": (("drop_state", "F1"),),
    "bypass_unknown_fuse": (("drop_state", "F1"),),
    "missing_role": (("drop_role",),),
    "same_net": (("pin", "F1", "2", "VIN"),),
    "strapped": (("pin", "F1", "1", "BUS"),),
}


def _base_netlist() -> dict:
    parts = [_part(ref, value, list(nets)) for ref, value, nets in _PARTS]
    return {"version": "1.0", "components": {p["props"]["Designator"]: p for p in parts}}


def _apply(netlist: dict, scenario: dict, op: tuple) -> None:
    """Replay one leaf edit on the pair. Unknown ops raise instead of passing."""
    kind = op[0]
    if kind == "pin":
        _, ref, number, net = op
        netlist["components"][ref]["pinInfoMap"][number]["net"] = net
    elif kind == "drop_pin":
        _, ref, number = op
        del netlist["components"][ref]["pinInfoMap"][number]
    elif kind == "state":
        _, ref, state = op
        scenario["states"][ref] = state
    elif kind == "drop_state":
        _, ref = op
        del scenario["states"][ref]
    elif kind == "drop_role":
        del scenario["protection"]
    else:  # pragma: no cover - a table typo must not pass silently
        raise ValueError(f"unknown delta op: {op!r}")


def _chain(name: str) -> list[str]:
    """``nominal`` .. ``name``, the order the deltas are replayed in."""
    steps = [name]
    while steps[-1] in _PARENT:
        steps.append(_PARENT[steps[-1]])
    return list(reversed(steps))


def case_pair(name: str) -> tuple[dict, dict]:
    """The ``(netlist, condition)`` pair for one case name."""
    netlist, scenario = _base_netlist(), copy.deepcopy(SCENARIO)
    for step in _chain(name):
        for op in _DELTA[step]:
            _apply(netlist, scenario, op)
    return netlist, scenario


def write_cases(directory: Path) -> list[Path]:
    """Write ``<name>.enet`` and ``<name>.json`` for all :data:`CASES`.

    Files land directly in ``directory`` (created if missing; an existing
    directory is filled in place). Each case is a pure function of its name,
    so the same case yields the same bytes in every run. The returned paths are
    the ``.enet`` netlists in :data:`CASES` order; each one's condition is the
    sibling ``.json``.
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for name in CASES:
        netlist, scenario = case_pair(name)
        source = directory / f"{name}.enet"
        write_json(source, netlist)
        write_json(directory / f"{name}.json", scenario)
        paths.append(source)
    return paths
