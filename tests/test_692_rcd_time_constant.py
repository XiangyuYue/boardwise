"""692 (631A-07): the RCD clamp's RC time constant — computed, reported, not judged.

676 家族已经把「值进文法」铺好：``find_resistance_ohms`` / ``find_capacitance_farads``
能读 ``100k`` / ``1nF``，flyback 的 ``_clamp_split`` 也已经绑定了钳位的电容臂与泄放串。
本批把这两件事接起来：``R_total × C_total`` 算出来、每个件号与读数写清楚，然后**不判**——
因为本 build 全仓库没有声明的开关频率、也没有声明的泄放时间，τ 没有任何可比限额。

四条测试对应的正是三条硬要求加一条不发明阈值：

1. 算得对（τ 与 R×C 一致）；
2. 读不出值 → 既有 ``facts-missing`` 具名失败，点名件号与 Value 原文，不兜底；
3. 绑定不全（``_clamp_split`` 拒绝拆分的并联 C+泄放）→ 不算 τ，note 引用 ``clamp_note``；
4. 不判 —— note 里有 ``not judged``，且没有任何硬编码的秒数/周期倍数/电压阈值。

``power_entry`` 半边本批零改动：探针证明它只把 rail→gnd 的两端件统一绑成 ``shunt``，
**没有**泄放/放电电阻的件绑定（``bleeder`` 只出现在注释里），所以「那一半没有形状可读」，
按派单 4.3 在报告里披露，不在这里写 skip 遮缺口。
"""
from __future__ import annotations

import json
import re

import pytest

import test_113_flyback_grammar as t113

from boardwise.engines.grammar import flyback


def _circuit(values: dict[str, str] | None = None, *, parallel_bleeder: bool = False):
    """The 110 fixture, optionally valued, optionally with a second arm on the bus.

    ``parallel_bleeder`` adds a second two-terminal part straight across
    ``CLAMP`` and ``HVDC``: that is the shape ``_clamp_split`` refuses to split
    (a capacitor and a bleeder in parallel read identically), so the clamp
    capacitor and the discharge string both stay unbound.
    """
    doc = json.loads(json.dumps(t113.flyback_circuit().to_jsonable()))
    for part in doc["parts"]:
        if values and part["id"] in values:
            part["value"] = values[part["id"]]
    if parallel_bleeder:
        doc["parts"].append(
            {
                "id": "C99",
                "symbolRef": "C",
                "value": "1nF",
                "mpn": "",
                "lcsc": "",
                "params": {},
                "provenance": "engineer_confirmed",
            }
        )
        for net in doc["nets"]:
            if net["id"] == "CLAMP":
                net["members"].append("C99.1")
            elif net["id"] == "HVDC":
                net["members"].append("C99.2")
    return t113.CircuitSpec.from_dict(doc)


def _bind(circuit):
    return flyback.FlybackGrammar(t113.library()).bind(
        circuit, t113.flyback_presentation()
    )


def _clamp_evidence(result) -> str:
    """The clamp diode's binding evidence, or ``""`` when the bind refused."""
    return next(
        (item.evidence for item in result.bindings if item.role == "clamp-D"), ""
    )


def _own_note(note: str) -> str:
    """This batch's own sentence: from ``clamp RC time constant`` onwards.

    The rest of the clamp diode's evidence is older sentences (role, part
    clause, the reading, provenance, the stray-net read-out) and some of them
    name nets — ``SEC_12V`` is a net name, not a threshold — so the no-invented-
    constant scan has to see only what 692 wrote.
    """
    start = note.find("clamp RC time constant")
    if start < 0:
        return ""
    end = note.find("no declared limit, so not judged", start)
    return note[start : end + len("no declared limit, so not judged")] if end >= 0 else note[start:]


def _tau_microseconds(note: str) -> float | None:
    match = re.search(r"τ = R_total × C_total = ([0-9]+(?:\.[0-9]+)?) µs", note)
    return float(match.group(1)) if match else None


# ------------------------------------------------------------- 1. computed

def test_the_time_constant_is_r_total_times_c_total():
    """C5=1 nF in parallel with a 100k+100k discharge string: τ = 200 µs.

    The number is parsed out of the note and compared with the same R×C the
    note's own readings give, so a unit slip (M1's ``/ 1000``) lands outside
    ``pytest.approx`` instead of being hidden by a substring match.
    """
    result = _bind(
        _circuit({"C5": "1nF", "R3": "100k", "R15": "100k"})
    )
    assert result.ok is True
    assert result.failures == ()
    note = _clamp_evidence(result)
    assert "clamp RC time constant computed, not judged" in note
    # every designator with its own reading
    assert "C5=1 nF" in note
    assert "R3=100 kΩ" in note
    assert "R15=100 kΩ" in note
    assert "C_total=1 nF" in note
    assert "R_total=200 kΩ" in note
    assert _tau_microseconds(note) == pytest.approx(200_000.0 * 1e-9 * 1e6)


# --------------------------------------------------- 2. unreadable → named

def test_an_unreadable_value_is_a_named_facts_missing_failure():
    """R3 carries text no resistance parser reads: no default, named failure."""
    result = _bind(
        _circuit({"C5": "1nF", "R3": "not-a-value", "R15": "100k"})
    )
    assert result.ok is False
    assert len(result.failures) == 1
    failure = result.failures[0]
    assert failure.subject == "R3"
    assert failure.category == "facts-missing"
    assert "not-a-value" in failure.detail
    assert "R3" in failure.detail
    assert "resistance" in failure.action
    # nothing computed with a made-up 10k
    assert "τ" not in _clamp_evidence(result)


# ------------------------------------------- 3. unbound split → not computed

def test_a_refused_split_is_not_computed_and_quotes_the_reason():
    """Two arms straight to the bus: neither is bound, so no time constant.

    The note must quote ``clamp_note``'s own sentence — the refusal is the
    reading's, and this function does not restate it as a guess.
    """
    result = _bind(_circuit({"C5": "1nF", "R3": "100k", "R15": "100k"},
                            parallel_bleeder=True))
    assert result.ok is True
    assert result.failures == ()
    note = _clamp_evidence(result)
    assert "clamp RC time constant not computed" in note
    # the bound split's reason, quoted from clamp_note
    assert "a clamp capacitor and a bleeder in parallel have the same shape" in note
    assert "State the split in the presentation" in note
    assert "τ" not in note
    assert "computed, not judged" not in note


# --------------------------------------------------------- 4. nothing judged

def test_the_note_declares_no_limit_and_invents_no_threshold():
    """``not judged`` plus the explicit absence of a declared limit, no constants."""
    note = _own_note(
        _clamp_evidence(_bind(_circuit({"C5": "1nF", "R3": "100k", "R15": "100k"})))
    )
    assert "no declared limit, so not judged" in note
    assert "computed, not judged" in note
    assert "no declared switching frequency" in note
    assert "no declared bleeder time" in note
    for pattern in (r"\d+\s*(?:s|sec)\b", r"\d+\s*×", r"\d+\s*V\b"):
        assert re.search(pattern, note) is None, (pattern, note)
