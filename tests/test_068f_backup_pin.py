"""068F: a backup supply is not another pad of the main supply.

068E refused a ``VCC_3V3`` flag net because the input's 10 pins came out as 12:
both supplies read as the coarse role ``VIN``, so :func:`role_siblings` handed
the drawer and the checker a ``VBAT`` pad the input never declared. A ``VBAT``
is the *backup* rail — tying it to ``VDD`` is a wiring decision, not a shape
fact — so it must not be auto-joined to a non-``VBAT`` ``VIN`` in either
direction. What stays as it was: duplicates of the *same* supply still fold (one
node inside the symbol), a dedicated non-``VIN`` explicit role keeps the old
rule, and a spec that declares a pin on a net of its own is still obeyed.

The last tests go through the production readers (`drawapply.
_role_siblings_of_net`, `readability._role_node_expectations`), because that is
where the undeclared pads became a refused drawing.
"""

from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import pytest

from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecNoConnect, SpecPart
from boardwise.core.symbolprofile import (
    SymbolPin,
    SymbolProfile,
    from_parsed_symbol,
    role_siblings,
)
from boardwise.engines import readability
from boardwise.engines.drawapply import _role_siblings_of_net
from boardwise.engines.drawcompiler import _sibling_members

DUPLEX = "BACKUP-DUPLEX"
PAIR = "BACKUP-PAIR"


def _pins(*rows):
    """``(number, name, electricalRole)`` rows, one tip each — order is not read."""
    return [
        SymbolPin(
            number=number,
            tip=(20.0 * index, 0.0),
            name=name,
            electrical_role=role,
        )
        for index, (number, name, role) in enumerate(rows)
    ]


def _duplex() -> SymbolProfile:
    """Two ``VBAT`` pads and two ``VDD`` pads: the repeats the rule must keep."""
    return SymbolProfile(symbol_ref=DUPLEX, pins=_pins(
        ("1", "VBAT", ""), ("2", "VBAT", ""),
        ("3", "VDD", ""), ("4", "VDD", ""),
    ))


def _pair() -> SymbolProfile:
    return SymbolProfile(symbol_ref=PAIR, pins=_pins(
        ("1", "VBAT", ""), ("2", "VDD", ""),
    ))


# ------------------------------------------------------- the rule, both ways


@pytest.mark.parametrize("token,expected", [
    ("1", {"2"}), ("2", {"1"}),   # duplicate VBAT pads are one node
    ("3", {"4"}), ("4", {"3"}),   # duplicate VDD pads are one node
])
def test_a_backup_supply_and_a_main_supply_are_never_siblings(token, expected):
    """Both directions: asking from the backup or from the main supply."""
    assert {pin.number for pin in role_siblings(_duplex(), token)} == expected


@pytest.mark.parametrize("backup", [" vbat ", "VbAt", "vBaT  "])
def test_the_backup_name_is_normalised_the_way_the_role_table_normalises_it(backup):
    """Case and surrounding space are not part of the identity (068F's own witness)."""
    profile = SymbolProfile(symbol_ref=PAIR, pins=_pins(
        ("1", backup, ""), ("2", " vdd ", ""),
    ))
    assert role_siblings(profile, "1") == ()
    assert role_siblings(profile, "2") == ()


@dataclasses.dataclass
class _Parsed:
    """`parsers.schematic.SymbolDetail`'s shape — what `from_parsed_symbol` reads."""

    uuid: str
    offsets: dict
    title: str = ""
    pin_names: dict = dataclasses.field(default_factory=dict)
    pin_types: dict = dataclasses.field(default_factory=dict)
    body: tuple | None = None


def test_a_role_inferred_from_the_pin_name_is_kept_apart_too():
    """`from_parsed_symbol` says ``VIN`` for both — the inference is not the split."""
    profile = from_parsed_symbol(_Parsed(
        uuid="sym-068f", offsets={"1": (-30.0, 0.0), "16": (30.0, 0.0)},
        pin_names={"1": "VBAT", "16": "VDD"},
    ))
    assert [pin.electrical_role for pin in profile.pins] == ["VIN", "VIN"]
    assert role_siblings(profile, "1") == ()
    assert role_siblings(profile, "16") == ()


def test_a_prefilled_coarse_vin_role_is_kept_apart_too():
    """A hand-built profile may prefill ``electricalRole=VIN`` on both pads."""
    profile = SymbolProfile(symbol_ref=PAIR, pins=_pins(
        ("1", "VBAT", "VIN"), ("2", "VDD", "VIN"),
    ))
    assert role_siblings(profile, "1") == ()
    assert role_siblings(profile, "2") == ()


# ------------------------------------------- what the old rule still answers


def test_a_dedicated_non_vin_role_still_folds_its_pins():
    """A role that is already specific (not the coarse ``VIN``) is untouched."""
    profile = SymbolProfile(symbol_ref="DEDICATED", pins=_pins(
        ("1", "VBAT", "VBAT"), ("2", "BAT", "VBAT"),
    ))
    assert role_siblings(profile, "1") == (profile.pin("2"),)


def test_a_repeated_vout_is_still_one_node():
    """060 sec.2's measured AMS1117 shape: one role, two pads, still one node."""
    profile = SymbolProfile(symbol_ref="VOUT-2P", pins=_pins(
        ("1", "VOUT", ""), ("2", "VOUT", ""),
    ))
    assert role_siblings(profile, "1") == (profile.pin("2"),)


# ------------------------------------------------ the production consumers


def _circuit(profile_ref: str, *nets) -> CircuitSpec:
    return CircuitSpec(
        parts=[SpecPart(id="U1", symbol_ref=profile_ref, value="")],
        nets=[
            SpecNet(id=net_id, cls="power", members=list(members))
            for net_id, members in nets
        ],
    )


def test_the_drawer_does_not_add_an_undeclared_backup_pin_to_a_rail():
    """068E's shape: only the VDD pads are declared, so the net keeps 2 pads."""
    circuit = _circuit(DUPLEX, ("VCC_3V3", ["U1.3", "U1.4"]))
    assert _role_siblings_of_net(
        circuit, {DUPLEX: _duplex()}, circuit.nets[0], ["U1.3", "U1.4"],
    ) == ["U1.3", "U1.4"]


def test_a_spec_that_declares_the_backup_on_the_rail_is_still_honoured():
    """Explicit same-net is the input's statement, not a guess: it stands."""
    circuit = _circuit(PAIR, ("VCC_3V3", ["U1.1", "U1.2"]))
    assert _role_siblings_of_net(
        circuit, {PAIR: _pair()}, circuit.nets[0], ["U1.2", "U1.1"],
    ) == ["U1.1", "U1.2"]


def test_readability_does_not_expect_an_undeclared_backup_on_the_rail():
    """The checker grades the drawing against the same one node rule."""
    circuit = _circuit(PAIR, ("VCC_3V3", ["U1.2"]))
    assert readability._role_node_expectations(circuit, {PAIR: _pair()}) == {
        "U1.2": "VCC_3V3"
    }


# ------------------------------- the compiler's own reader, on two real nets


def test_the_compiler_keeps_the_two_supplies_on_their_own_nets():
    """主网与后备网各自声明时，编译/计划/可读性只补**同类**的额外脚。

    068F 的真实形状：``U1.64`` 被旧编译同时加进主网和后备网。三个读者共用
    `role_siblings`，所以它们必须给出同一组额外脚，而不是各补各的。
    """
    circuit = _circuit(DUPLEX, ("VCC_3V3", ["U1.3"]), ("BACKUP", ["U1.1"]))
    book = {DUPLEX: _duplex()}
    ctx = SimpleNamespace(circuit=circuit, book=book)
    main, backup = circuit.nets
    assert _sibling_members(ctx, main) == {"U1.4"}, "VDD 只补另一只 VDD"
    assert _sibling_members(ctx, backup) == {"U1.2"}, "VBAT 只补另一只 VBAT"
    assert _role_siblings_of_net(circuit, book, main, ["U1.3"]) == ["U1.3", "U1.4"]
    assert _role_siblings_of_net(circuit, book, backup, ["U1.1"]) == ["U1.1", "U1.2"]
    assert readability._role_node_expectations(circuit, book) == {
        "U1.1": "BACKUP", "U1.2": "BACKUP",
        "U1.3": "VCC_3V3", "U1.4": "VCC_3V3",
    }


def test_the_compiler_still_skips_pins_the_spec_calls_no_connect():
    """``nc[]`` 是显式例外：两边额外脚都 NC 时，旧规则也应给出空集。"""
    circuit = CircuitSpec(
        parts=[SpecPart(id="U1", symbol_ref=DUPLEX, value="")],
        nets=[
            SpecNet(id="VCC_3V3", cls="power", members=["U1.3"]),
            SpecNet(id="BACKUP", cls="power", members=["U1.1"]),
        ],
        nc=[SpecNoConnect(pin="U1.2"), SpecNoConnect(pin="U1.4")],
    )
    book = {DUPLEX: _duplex()}
    ctx = SimpleNamespace(circuit=circuit, book=book)
    main, backup = circuit.nets
    assert _sibling_members(ctx, main) == set()
    assert _sibling_members(ctx, backup) == set()
    assert _role_siblings_of_net(circuit, book, main, ["U1.3"]) == ["U1.3"]
    assert _role_siblings_of_net(circuit, book, backup, ["U1.1"]) == ["U1.1"]
    assert readability._role_node_expectations(circuit, book) == {
        "U1.1": "BACKUP", "U1.3": "VCC_3V3",
    }
