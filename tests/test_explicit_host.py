"""Positive-proof path for an explicitly declared small mixed-island core."""

from __future__ import annotations

import pytest

from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPin, SymbolProfile
from boardwise.engines.grammar import ic_periphery, mixed_island


SMALL = "a part of two pins or fewer is itself a peripheral"


def _part(part_id: str, symbol: str, value: str = "X") -> dict:
    return {"id": part_id, "symbolRef": symbol, "value": value}


def _net(net_id: str, cls: str, members: list[str]) -> dict:
    return {"id": net_id, "class": cls, "members": members}


def _profile(symbol: str, numbers: tuple[str, ...]) -> dict:
    return {
        "symbolRef": symbol,
        "title": symbol,
        "body": [0.0, 0.0, 30.0, 10.0],
        "pins": [
            {
                "number": number,
                "name": f"P{number}",
                "tip": [50.0 + 20.0 * index, 0.0],
                "direction": "right",
                "length": 10.0,
            }
            for index, number in enumerate(numbers)
        ],
        "source": "independent hand-written test symbol",
    }


def _bind(
    parts: list[dict],
    nets: list[dict],
    symbols: dict[str, tuple[str, ...]],
    modules: list[dict] | None = None,
    *,
    mixed: bool = True,
):
    if modules is None:
        modules = [
            {"id": "BLK", "core": "U1", "parts": [part["id"] for part in parts]}
        ]
    circuit = CircuitSpec.from_dict({"parts": parts, "nets": nets})
    presentation = PresentationSpec.from_dict(
        {"grammarRef": "mixed-island" if mixed else "ic-periphery", "modules": modules}
    )
    profiles = {
        symbol: SymbolProfile.from_dict(_profile(symbol, numbers))
        for symbol, numbers in symbols.items()
    }
    factory = mixed_island.grammar if mixed else ic_periphery.grammar
    return factory(profiles).bind(circuit, presentation)


def _one_pin(**overrides):
    kwargs = {
        "parts": [_part("U1", "IC1"), _part("R1", "RES", "10k")],
        "nets": [
            _net("OUT", "signal", ["U1.1", "R1.1"]),
            _net("GND", "gnd", ["R1.2"]),
        ],
        "symbols": {"IC1": ("1",), "RES": ("1", "2")},
    }
    kwargs.update(overrides)
    return _bind(kwargs.pop("parts"), kwargs.pop("nets"), kwargs.pop("symbols"), **kwargs)


def _two_pin(**overrides):
    kwargs = {
        "parts": [
            _part("U1", "IC1"),
            _part("R1", "RES", "10k"),
            _part("R2", "RES", "10k"),
        ],
        "nets": [
            _net("PA", "signal", ["U1.1", "R1.1"]),
            _net("PB", "signal", ["U1.2", "R2.1"]),
            _net("GND", "gnd", ["R1.2", "R2.2"]),
        ],
        "symbols": {"IC1": ("1", "2"), "RES": ("1", "2")},
    }
    kwargs.update(overrides)
    return _bind(kwargs.pop("parts"), kwargs.pop("nets"), kwargs.pop("symbols"), **kwargs)


def _roles(result) -> list[tuple[str, str]]:
    return [(binding.role, binding.part_id) for binding in result.bindings]


def test_mixed_island_declared_one_pin_core_binds() -> None:
    result = _one_pin()
    assert result.ok is True
    assert ("core", "U1") in _roles(result)


def test_mixed_island_declared_two_pin_core_binds() -> None:
    result = _two_pin()
    assert result.ok is True
    assert ("core", "U1") in _roles(result)


def test_strict_ic_periphery_still_refuses_the_same_one_pin_core() -> None:
    result = _one_pin(mixed=False)
    assert result.ok is False
    assert SMALL in result.failures[0].detail


@pytest.mark.parametrize("profile_numbers", [("1", "2"), ("1", "2", "3")])
def test_core_profile_pins_must_match_declared_exactly(
    profile_numbers: tuple[str, ...],
) -> None:
    result = _one_pin(symbols={"IC1": profile_numbers, "RES": ("1", "2")})
    assert result.ok is False
    assert SMALL in result.failures[0].detail


def test_core_without_profile_is_refused() -> None:
    result = _one_pin(symbols={"RES": ("1", "2")})
    assert result.ok is False
    assert SMALL in result.failures[0].detail


def test_shell_core_is_refused() -> None:
    circuit = CircuitSpec(
        parts=[
            SpecPart(id="U1"),
            SpecPart(id="R1", symbol_ref="RES", value="10k"),
        ],
        nets=[
            SpecNet(id="OUT", cls="signal", members=["U1.1", "R1.1"]),
            SpecNet(id="GND", cls="gnd", members=["R1.2"]),
        ],
    )
    presentation = PresentationSpec.from_dict({
        "grammarRef": "mixed-island",
        "modules": [{"id": "BLK", "core": "U1", "parts": ["U1", "R1"]}],
    })
    profiles = {
        "": SymbolProfile(
            symbol_ref="",
            title="",
            body=(0.0, 0.0, 30.0, 10.0),
            pins=[SymbolPin(number="1", tip=(50.0, 0.0), name="P1", direction="right")],
        ),
        "RES": SymbolProfile.from_dict(_profile("RES", ("1", "2"))),
    }
    result = mixed_island.grammar(profiles).bind(circuit, presentation)
    assert result.ok is False


def test_undeclared_small_core_is_refused() -> None:
    result = _one_pin(
        modules=[{"id": "BLK", "parts": ["U1", "R1"]}],
    )
    assert result.ok is False
    assert "core" in " ".join(failure.detail for failure in result.failures)


def test_conflicting_core_is_refused() -> None:
    result = _one_pin(
        parts=[
            _part("U1", "IC1"),
            _part("R1", "RES", "10k"),
            _part("U2", "IC3"),
        ],
        nets=[
            _net("OUT", "signal", ["U1.1", "R1.1"]),
            _net("GND", "gnd", ["R1.2"]),
            _net("A", "signal", ["U2.1"]),
            _net("B", "signal", ["U2.2"]),
            _net("C", "signal", ["U2.3"]),
        ],
        symbols={"IC1": ("1",), "RES": ("1", "2"), "IC3": ("1", "2", "3")},
    )
    assert result.ok is False
    assert SMALL in result.failures[0].detail


def test_no_same_group_periphery_is_refused() -> None:
    result = _one_pin(
        parts=[_part("U1", "IC1")],
        nets=[_net("OUT", "signal", ["U1.1"])],
        symbols={"IC1": ("1",)},
    )
    assert result.ok is False
    assert SMALL in result.failures[0].detail


def test_cross_module_periphery_is_not_proof() -> None:
    result = _one_pin(
        modules=[
            {"id": "M1", "core": "U1", "parts": ["U1"]},
            {"id": "M2", "parts": ["R1"]},
        ],
    )
    assert result.ok is False
    assert SMALL in result.failures[0].detail


def test_ground_only_connection_is_not_proof() -> None:
    result = _one_pin(
        nets=[
            _net("GND", "gnd", ["U1.1", "R1.1"]),
            _net("VCC", "power", ["R1.2"]),
        ],
    )
    assert result.ok is False
    assert SMALL in result.failures[0].detail


def test_periphery_with_incomplete_profile_is_not_proof() -> None:
    result = _one_pin(symbols={"IC1": ("1",), "RES": ("1", "2", "3")})
    assert result.ok is False
    assert SMALL in result.failures[0].detail


def test_periphery_without_profile_is_not_proof() -> None:
    result = _one_pin(symbols={"IC1": ("1",)})
    assert result.ok is False
    assert SMALL in result.failures[0].detail
