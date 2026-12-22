"""Isolation holdout for the existing self-contained optocoupler grammar fixture."""

from boardwise.core.circuitspec import CircuitSpec
from boardwise.engines import drawcompiler as dc, readability
from test_068g_pullup_seat import _case


def _compile(c, p, book, budget):
    result = dc.compile(c, p, book, budget)
    assert result.ok, result.failures
    plan = result.candidates[0]
    gate = readability.check(plan, c, p, book, page_box=budget.page_box)
    assert not gate.hard_violations and not gate.grammar_findings
    graph = readability.derive_netlist(plan, book)
    for net in c.nets:
        for pin in net.members:
            assert set(graph.group_of(pin)) == set(net.members), (net.id, pin)
    return plan, graph


def _isolated_case():
    c, p, book, budget = _case("default")
    data = c.to_jsonable()
    ground = next(net for net in data["nets"] if net["id"] == "GND")
    ground["id"] = "GND_SEC"
    ground["members"] = ["U7.3", "C4.2", "R9.2"]
    data["nets"].insert(2, {"id": "GND_PRI", "class": "gnd", "members": ["U7.2"]})
    return CircuitSpec.from_dict(data), p, book, budget


def test_isolated_opto_keeps_two_ground_domains_and_flags_separate():
    c, p, book, budget = _isolated_case()
    plan, graph = _compile(c, p, book, budget)
    assert set(graph.group_of("U7.2")) == {"U7.2"}
    assert set(graph.group_of("U7.3")) == {"U7.3", "C4.2", "R9.2"}
    assert set(graph.group_of("U7.2")).isdisjoint(graph.group_of("U7.3"))
    ground_flags = {symbol.net for symbol in plan.power_symbols if symbol.net.startswith("GND")}
    assert ground_flags == {"GND_PRI", "GND_SEC"}


def test_common_ground_control_is_detected_by_the_same_netlist_reader():
    isolated = _compile(*_isolated_case())[1]
    shared = _compile(*_case("default"))[1]
    assert set(shared.group_of("U7.2")) == set(shared.group_of("U7.3"))
    assert set(isolated.group_of("U7.2")) != set(isolated.group_of("U7.3"))
    assert set(isolated.group_of("U7.2")).isdisjoint(isolated.group_of("U7.3"))
