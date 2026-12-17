"""Synthetic input helpers for the 717C/717F/717G/717I MCU regressions.

The checked-in fixture under ``tests/fixtures/mcu_synthetic`` is a
deterministic, sanitized reduction of the former scratch MCU input.  It keeps
only generic electrical topology, the 64-pin symbol's geometry/numbering and
public pin names; project names, host identifiers, vendor part codes,
measurement notes, source paths and the real symbol name are removed.

The shared drawapply library still supplies ``PWR-OUT`` as the
``PWR-VCC_3V3`` flag alias, exactly as the original tests did.

Single-pin mutation contract: moving one pin out of ``BOOT0_N`` in the
fixture (for example, replacing ``U1.12`` with another U1 pin) must turn all
five MCU integration tests red: 717C, 717F, 717G and both 717I cases.  The
generic ruler/rule tests in those files do not read the fixture and must stay
green.  All other nets, parts and file domains stay unchanged.
"""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path

from boardwise.core.circuitspec import CircuitSpec
from boardwise.engines.drawapply import load_library

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "mcu_synthetic"
SHARED_LIBRARY = (
    Path(__file__).resolve().parents[1]
    / "tests"
    / "fixtures"
    / "drawapply"
    / "library.json"
)


def circuit() -> CircuitSpec:
    """Load a fresh synthetic circuit (the tests must be free to reuse it)."""
    return CircuitSpec.load(FIXTURE_DIR / "circuit.json")


def presentation_dict() -> dict:
    """Return a fresh raw presentation dict so callers can add obligations."""
    return json.loads(
        (FIXTURE_DIR / "presentation.json").read_text(encoding="utf-8")
    )


def book():
    """Return the synthetic symbol book with the shared VCC flag alias."""
    library = load_library(FIXTURE_DIR / "profiles.json")
    library["PWR-VCC_3V3"] = replace(
        load_library(SHARED_LIBRARY)["PWR-OUT"],
        symbol_ref="PWR-VCC_3V3",
        source="tests/fixtures/drawapply/library.json::PWR-OUT fixture alias",
    )
    return library
