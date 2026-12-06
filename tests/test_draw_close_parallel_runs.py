from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest

import test_mixed_island_free_parts as mixed
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile
from boardwise.engines import drawcompiler as dc
from boardwise.engines.grammar import bind

from boardwise.engines.drawcompiler import _Expression, _elbow_route, _net_order
from boardwise.engines.router import _Router


def _router(*, clearance: float) -> _Router:
    router = _Router(
        grid=5.0,
        residue=(0.0, 0.0),
        boxes=[],
        bounds=(-50.0, -50.0, 100.0, 100.0),
    )
    router.parallel_clearance = clearance
    router.edges = [((0.0, 5.0), (40.0, 5.0))]
    return router


def test_close_parallel_foreign_run_is_avoided() -> None:
    router = _router(clearance=15.0)

    path = router.route((0.0, 0.0), (40.0, 0.0))

    assert path is not None
    along_foreign = [
        a[1] for a, b in zip(path, path[1:]) if a[1] == b[1]
        and min(max(a[0], b[0]), 40.0) > max(min(a[0], b[0]), 0.0)
    ]
    assert along_foreign and min(abs(y - 5.0) for y in along_foreign) >= 15.0


def test_parallel_clearance_is_opt_in() -> None:
    router = _router(clearance=0.0)

    path = router.route((0.0, 0.0), (40.0, 0.0))

    assert path == [(float(x), 0.0) for x in range(0, 41, 5)]


def test_elbow_shortcut_does_not_take_close_parallel_leg() -> None:
    router = _router(clearance=15.0)

    assert _elbow_route(router, (-5.0, 0.0), (45.0, -25.0), set()) == [
        (-5.0, 0.0), (-5.0, -25.0), (45.0, -25.0),
    ]


def test_short_signal_corridors_precede_fanout_but_keep_rail_and_promised_slots() -> None:
    wire_lengths = {"bus": [0, 40, 100], "rail": [0, 20, 40], "short": [0, 10], "trunk": [0, 200]}
    expressions = {
        net: _Expression(net, "wire", tuple((str(i), (x, 0)) for i, x in enumerate(xs)), "")
        for net, xs in wire_lengths.items()
    }
    spec = SimpleNamespace(grammar_ref="mixed-island", direct_wiring_obligations=[SimpleNamespace(nets=["trunk"])])
    nets = {n: SimpleNamespace(cls="power" if n == "rail" else "signal") for n in expressions}
    ctx = SimpleNamespace(binding=SimpleNamespace(obligations=[]), presentation=spec, circuit=SimpleNamespace(net=nets.get))
    assert _net_order(ctx, expressions) == ["trunk", "short", "rail", "bus"]
    spec.grammar_ref = "ic-periphery"
    assert _net_order(ctx, expressions) == ["trunk", "bus", "rail", "short"]


def _socket_context(stated=False, opposite=False):
    # Datasheet terminal rows leave one face. The other branch is a capacitor
    # on the very same side of the host and would otherwise take the inner seat.
    host = SymbolProfile(
        symbol_ref="HOST", body=(-20, -20, 20, 20), poses=[SymbolPose()],
        pins=[
            SymbolPin(number=str(i), tip=(-30, y), direction="left")
            for i, y in enumerate((5, -5, 15, -15), 1)
        ],
    )
    if opposite:
        host.pins[1] = replace(host.pins[1], tip=(30, -5), direction="right")
    socket = SymbolProfile(
        symbol_ref="PAIR", body=(-10, -10, 10, 10),
        poses=[SymbolPose(), SymbolPose(mirror=True)],
        pins=[SymbolPin(number=str(i), tip=(-20, y), direction="left")
              for i, y in enumerate((5, -5), 1)],
    )
    book = mixed.library(HOST=host, PAIR=socket)
    circuit = mixed.circuit(
        [mixed.part("U", "HOST"), mixed.part("A", "C0402"), mixed.part("Z", "PAIR")],
        [mixed.net("OUT_A", "signal", ["U.1", "Z.1"]), mixed.net("OUT_B", "signal", ["U.2", "Z.2"]),
         mixed.net("VCC", "power", ["U.3", "A.1"]), mixed.net("GND", "gnd", ["U.4", "A.2"])],
    )
    doc = mixed.sheet(("U", "A", "Z"), core="U").to_jsonable()
    if stated:
        doc["modules"][0]["branchOrder"] = ["A", "Z"]
    sheet = PresentationSpec.from_dict(doc)
    binding = bind(circuit, sheet, book)
    assert binding.ok, binding.failures
    prepared = dc._prepare(circuit, sheet, binding, book, dc.CompileBudget())
    assert prepared.context is not None and not prepared.failures, prepared.failures
    return prepared.context


@pytest.mark.parametrize("stated", [False, True])
def test_two_signal_socket_faces_owner_and_respects_stated_branch_order(stated) -> None:
    ctx = _socket_context(stated)
    assert not dc._two_signal_bridge(ctx, ctx.slots["A"])
    assert dc._branch_order(ctx) == (["A", "Z"] if stated else ["Z", "A"])
    geometry = dc._chain_and_shelf_layout(ctx, dc._Variant("base", 1.0, 0))
    assert not isinstance(geometry, dc.GrammarFailure), geometry
    origins, poses, _ = geometry
    assert origins["Z"][0] < origins["U"][0]
    assert dc._pin_direction(ctx, "Z", "1", poses) == (1, 0)
    alternate = dc._chain_and_shelf_layout(ctx, dc._Variant("alternate", 1.0, 1))
    assert not isinstance(alternate, dc.GrammarFailure), alternate
    assert {poses["Z"], alternate[1]["Z"]} == set(ctx.accepted["Z"])



def test_socket_keeps_original_seat_when_host_pins_face_opposite_sides() -> None:
    ctx = _socket_context(opposite=True)
    assert dc._branch_order(ctx) == ["A", "Z"]
    geometry = dc._chain_and_shelf_layout(ctx, dc._Variant("base", 1.0, 0))
    assert not isinstance(geometry, dc.GrammarFailure), geometry
    assert geometry[1]["Z"] == ctx.accepted["Z"][0]
