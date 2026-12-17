"""The declared series path and its two parallel output returns (712F)."""

from __future__ import annotations

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.presentationspec import PresentationPath
from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile
from boardwise.engines import islandlayout as il

def _profile(ref: str, body, pins) -> SymbolProfile:
    return SymbolProfile(
        symbol_ref=ref, title=ref, body=body,
        pins=[
            SymbolPin(number=number, tip=tip, name=number, direction=direction)
            for number, tip, direction in pins
        ],
    )


def _profiles() -> dict[str, SymbolProfile]:
    return {
        # The anchor: 4 pins, vertical, its serving foot (+y is up in symbol
        # space) points up.  The extra signal nets are what make it the island's
        # centre under `anchor_of` rather than the transformer.
        "A": _profile("A", (-30.0, -30.0, 30.0, 30.0), (
            ("1", (0.0, 50.0), "up"),
            ("2", (0.0, -50.0), "down"),
            ("3", (-50.0, 0.0), "left"),
            ("4", (50.0, 0.0), "right"),
        )),
        # Secondary and return share a side. The input faces the opposite way.
        "X": _profile("X", (-40.0, -40.0, 40.0, 40.0), (
            ("IN", (-60.0, 40.0), "left"),
            ("AC", (60.0, 40.0), "right"),
            ("RET", (60.0, -40.0), "right"),
        )),
        # The series rectifier: AC in on the left, V out on the right.
        "Y": _profile("Y", (-20.0, -10.0, 20.0, 10.0), (
            ("IN", (-50.0, 0.0), "left"),
            ("OUT", (50.0, 0.0), "right"),
        )),
        # The output capacitor: + up (the power rail), - down (the return).
        "C": _profile("C", (-12.0, -20.0, 12.0, 20.0), (
            ("1", (0.0, 40.0), "up"),
            ("2", (0.0, -40.0), "down"),
        )),
    }


def _circuit(*, c_return: str = "GND") -> CircuitSpec:
    nets = [
        ("DRIVE", "signal", ("A.1", "X.IN")),
        ("AUX", "signal", ("A.2",)),
        ("SENSE", "signal", ("A.3",)),
        ("SPARE", "signal", ("A.4",)),
        ("AC", "signal", ("X.AC", "Y.IN")),
        ("V", "power", ("Y.OUT", "B.1", "C.1")),
        ("GND", "gnd", ("X.RET", "B.2", "C.2") if c_return == "GND" else ("X.RET", "B.2")),
    ]
    if c_return != "GND":
        nets.append((c_return, "gnd", ("C.2",)))
    return CircuitSpec.from_dict({
        "kind": "boardwise-circuit-spec", "specVersion": 1,
        "parts": [
            {"id": part_id, "symbolRef": symbol_ref, "value": value}
            for part_id, symbol_ref, value in (
                ("A", "A", "SW"), ("X", "X", "EE25"), ("Y", "Y", "1N5819"),
                ("B", "C", "220uF"), ("C", "C", "100nF"),
            )
        ],
        "nets": [
            {"id": net_id, "class": cls, "members": list(members)}
            for net_id, cls, members in nets
        ],
        "nc": [],
    })


def _subgraph(circuit: CircuitSpec) -> il.IslandSubgraph:
    return il.IslandSubgraph(
        island_id="power_stage",
        role="secondary",
        parts=tuple(part.id for part in circuit.parts),
        nets=tuple(
            il.IslandNet(
                net_id=net.id,
                pins=tuple(
                    il.IslandPin(
                        part_id=member.partition(".")[0],
                        pin=member.partition(".")[2],
                    )
                    for member in net.members
                ),
                crossing=False,
            )
            for net in circuit.nets
        ),
        group="flyback",
    )


def _declared_path() -> PresentationPath:
    return PresentationPath(
        id="output_branch",
        chain=["part:X", "net:AC", "part:Y", "net:V", "part:B"],
    )


SIDES = {"output": "right", "power": "top", "gnd": "bottom"}


def _layout(main_paths=(), *, c_return: str = "GND", sides=None):
    circuit = _circuit(c_return=c_return)
    return il.layout_island(
        circuit, _subgraph(circuit), _profiles(),
        main_paths=tuple(main_paths),
        side_preferences=SIDES if sides is None else sides,
    )



def _part(block, part_id: str):
    return next(part for part in block.parts if part.part_id == part_id)


def _tip(block, book, part_id: str, pin_number: str) -> tuple[float, float]:
    part = _part(block, part_id)
    profile = book[part.symbol_ref]
    pin = profile.pin(pin_number)
    assert pin is not None, f"{part_id} has no pin {pin_number}"
    return il._posed_point(
        pin.tip,
        SymbolPose(rotation=int(part.rotation), mirror=bool(part.mirror)),
        (part.x, part.y),
    )


#: The rail's five feet, in reading order.
RAIL = (
    ("X", "AC"), ("Y", "IN"), ("Y", "OUT"), ("B", "1"), ("C", "1"),
)


def test_declared_output_rail_reads_left_to_right():
    block = _layout([_declared_path()])
    assert block.anchor == "A"
    book = _profiles()
    tips = [_tip(block, book, *pin) for pin in RAIL]
    assert all(x < nx for (x, _), (nx, _) in zip(tips, tips[1:])), tips
    assert all(y == pytest.approx(tips[0][1]) for _, y in tips), tips


def test_both_branches_drop_to_the_source_return():
    block = _layout([_declared_path()])
    book = _profiles()
    _, return_y = _tip(block, book, "X", "RET")
    for part in ("B", "C"):
        x, supply_y = _tip(block, book, part, "1")
        xx, y = _tip(block, book, part, "2")
        assert y < supply_y  # Positive y points up in the layout plan.
        assert (xx, y) == pytest.approx((x, return_y))


@pytest.mark.parametrize("declared, kwargs", [
    (False, {}),
    (True, {"c_return": "GND2"}),
    (True, {"sides": {}}),
], ids=["no-path", "different-return", "no-sides"])
def test_unrelated_cases_keep_the_existing_service_axis(declared, kwargs):
    block = _layout([_declared_path()] if declared else [], **kwargs)
    book = _profiles()
    src = _tip(block, book, "X", "IN")
    out = _tip(block, book, "X", "AC")
    assert out[0] == pytest.approx(src[0]) and out[1] > src[1]
    assert _tip(block, book, "Y", "IN")[0] == pytest.approx(out[0])
    assert _tip(block, book, "B", "2")[1] > _tip(block, book, "B", "1")[1]
