"""676-2：分压器的阻值进判据（630A-02 / 631A-02 / 631A-05）。

改前读数（`.tmp_676b/before.txt`）：同一拓扑换 `10k/10k`、`10k/5k`、`12k/3k`、
`100/1` 四组值，绑定结果 sha16 **全为 `4f5ecd86b780eb21`**，编译几何
`dff4a365c0ce1865`，`ok=True`、`failures=0` —— 阻值只被印在图上，从未进判据。

本文件钉住改后的三条语义与两条反例：

1. **容差不发明**：合同没声明容差 → 只报 `V_calc` 与 `err`，具名说「没有声明的
   容差，所以不判」，不报红；
2. **值缺失分档**：只有合同**同时**声明了分压器两端（`in` 网与 `tap` 网）的电压，
   这个模块才有值要求；没提要求就没有要求；
3. **不许把「查不了」当「通过」**：合同要求值而 Value 为空/读不懂 → `ok=False` 且
   `facts-missing` 具名（`631A-05`）。

以及 630A-02 的图约束：四组值必须**判得出可区分的读数**，而候选的几何（逐 float
的器件位姿与线段点）**逐字节不变**。
"""

from __future__ import annotations

import hashlib
import json

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.designintent import DesignIntent
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPin, SymbolProfile
from boardwise.engines import drawcompiler
from boardwise.engines.grammar import voltage_divider

#: 630A-02 的四组绑定：`(R_upper, R_lower)`，同一 `VIN=12 V → TAP=5 V` 合同。
GROUPS: tuple[tuple[str, str], ...] = (
    ("10k", "10k"),
    ("10k", "5k"),
    ("12k", "3k"),
    ("100", "1"),
)


def _circuit(r_upper: str = "10k", r_lower: str = "10k") -> CircuitSpec:
    """VIN→R1→TAP→R2→GND：053 sec.3 的两臂分压器，值只写在 Value 上。"""
    return CircuitSpec.from_dict({
        "parts": [
            {"id": "R1", "symbolRef": "R0402", "value": r_upper},
            {"id": "R2", "symbolRef": "R0402", "value": r_lower},
        ],
        "nets": [
            {"id": "VIN", "class": "power", "members": ["R1.1"]},
            {"id": "TAP", "class": "signal", "members": ["R1.2", "R2.1"]},
            {"id": "GND", "class": "gnd", "members": ["R2.2"]},
        ],
    })


def _ladder_circuit() -> CircuitSpec:
    """R1→TAP1→R2→TAP2→R3：多抽头，没有唯一的分压输出。"""
    return CircuitSpec.from_dict({
        "parts": [
            {"id": "R1", "symbolRef": "R0402", "value": "10k"},
            {"id": "R2", "symbolRef": "R0402", "value": "10k"},
            {"id": "R3", "symbolRef": "R0402", "value": "10k"},
        ],
        "nets": [
            {"id": "VIN", "class": "power", "members": ["R1.1"]},
            {"id": "TAP1", "class": "signal", "members": ["R1.2", "R2.1"]},
            {"id": "TAP2", "class": "signal", "members": ["R2.2", "R3.1"]},
            {"id": "GND", "class": "gnd", "members": ["R3.2"]},
        ],
    })


def _presentation() -> PresentationSpec:
    return PresentationSpec.from_dict({"grammarRef": "voltage-divider"})


def _profiles() -> dict[str, SymbolProfile]:
    return {
        "R0402": SymbolProfile(
            symbol_ref="R0402",
            title="R0402",
            body=(-20.0, -40.0, 20.0, 40.0),
            pins=[
                SymbolPin(number="1", name="1", tip=(0.0, -50.0), direction="up"),
                SymbolPin(number="2", name="2", tip=(0.0, 50.0), direction="down"),
            ],
        )
    }


def _intent(
    *,
    vin: str | None = "12V",
    vout: str | None = "5V",
    tolerance: str | None = None,
) -> DesignIntent:
    """合同：两端电压各自可选，容差只写在 `decisions[TAP].value` 上。

    合同的 rail 条目是闭集键，没有容差槽（`ENTRY_KEYS[rails]`）；它唯一带身份
    的机读字符串是 `decisions[].value`，所以容差走这条已存在的路，不新造槽位。
    """
    rails = []
    if vin is not None:
        rails.append({"net": "VIN", "voltage": vin})
    if vout is not None:
        rails.append({"net": "TAP", "targetVoltage": vout})
    payload: dict = {"requirements": {"rails": rails, "signals": [], "buses": []}}
    if tolerance is not None:
        payload["decisions"] = [{
            "subject": "TAP",
            "decision": "分压输出 TAP 的容差",
            "value": tolerance,
        }]
    return DesignIntent.from_dict(payload)


def _bind(circuit: CircuitSpec, intent: DesignIntent | None = None):
    return voltage_divider.grammar().bind(circuit, _presentation(), intent=intent)


def _note(result) -> str:
    """分压判据落点的可读句子（`upper_arm` 绑定的 evidence）。"""
    found = result.bindings_for("upper_arm")
    assert found, "nothing was bound, so there is no note to read"
    return found[0].evidence


def _sha16(payload: object) -> str:
    text = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _geometry(result) -> list[dict]:
    """候选的**几何**：逐 float 的器件位姿与线段点，不含任何文字/证据。"""
    rows: list[dict] = []
    for candidate in result.candidates:
        plan = candidate.plan if hasattr(candidate, "plan") else candidate
        rows.append({
            "parts": [
                (p.part_id, p.symbol_ref, float(p.x), float(p.y),
                 float(p.rotation), bool(p.mirror))
                for p in plan.parts
            ],
            "segments": [
                (s.net, tuple((float(x), float(y)) for x, y in s.points))
                for s in plan.segments
            ],
            "junctions": [
                tuple((float(x), float(y)) for x, y in j.points)
                if hasattr(j, "points") else repr(j)
                for j in plan.junctions
            ],
        })
    return rows


# ------------------------------------------------ 630A-02 / 631A-02：值进判据


def test_the_four_value_groups_bind_to_four_different_readings():
    """改前同一 sha16；改后四组各自的 `V_calc` 必须不同且都算出数来。"""
    readings = [_bind(_circuit(upper, lower), _intent()) for upper, lower in GROUPS]
    assert [item.ok for item in readings] == [True] * 4
    assert [len(item.failures) for item in readings] == [0] * 4
    digests = [_sha16(item.to_jsonable()) for item in readings]
    assert len(set(digests)) == 4, f"four value groups must not read the same: {digests}"
    expected = ("V_calc=6 V", "V_calc=4 V", "V_calc=2.4 V", "V_calc=0.118812 V")
    notes = [_note(item) for item in readings]
    for note, needle in zip(notes, expected):
        assert needle in note, note
    # 每条 note 都必须把两端电压来源与偏差一并写出来（不是只换个数字）。
    for note in notes:
        assert "V_in=12 V" in note and "V_out declared=5 V" in note
        assert "err=" in note and "no declared tolerance, so not judged" in note


def test_the_four_value_groups_compile_to_the_same_geometry():
    """图不变：判据只碰 evidence，四组的器件位姿/线段点逐 float 相同。"""
    compiled = [
        drawcompiler.compile(
            _circuit(upper, lower), _presentation(), _profiles(), intent=_intent()
        )
        for upper, lower in GROUPS
    ]
    assert [len(item.candidates) for item in compiled] == [3, 3, 3, 3]
    baseline = _geometry(compiled[0])
    assert baseline, "no candidate geometry to compare"
    for item in compiled[1:]:
        assert _geometry(item) == baseline
    # 几何输入（角色/约束/义务）也逐项相同：变的只有 note 里的数。
    bound = [_bind(_circuit(upper, lower), _intent()) for upper, lower in GROUPS]
    shapes = [
        (
            [(item.role, item.part_id) for item in result.bindings],
            [(item.kind, item.subject, item.object) for item in result.constraints],
            [(item.kind, item.nets) for item in result.obligations],
        )
        for result in bound
    ]
    for shape in shapes[1:]:
        assert shape == shapes[0]
    assert len({_note(result) for result in bound}) == 4


# --------------------------------------------- 语义一：容差不发明，只报不判


def test_without_a_declared_tolerance_the_ratio_is_reported_not_judged():
    """`10k/10k` 对 12 V→5 V 是 6 V、err=20%：合同没给 tol，就不许判红。"""
    result = _bind(_circuit("10k", "10k"), _intent())
    assert result.ok is True
    assert result.failures == ()
    note = _note(result)
    assert "R_upper=R1=10000 Ω" in note and "R_lower=R2=10000 Ω" in note
    assert "V_calc=6 V" in note
    assert "err=1 V (20%)" in note
    assert "no declared tolerance, so not judged" in note
    # 也不许把 1%/5% 之类自造阈值写进判据或证据。
    assert "1%" not in note and "5%" not in note


def test_a_contract_that_prices_no_rail_imposes_no_value_requirement():
    """值缺失分档：合同没说两端电压，就没有值要求——不判红，但要说出为什么没判。"""
    no_contract = _bind(_circuit("10k", "10k"))
    assert no_contract.ok is True and no_contract.failures == ()
    assert "divider ratio" not in _note(no_contract), "no contract, nothing to lecture"

    one_end = _bind(_circuit("10k", "10k"), _intent(vout=None))
    assert one_end.ok is True and one_end.failures == ()
    note = _note(one_end)
    assert "divider ratio unjudged" in note
    assert "the contract declares no voltage for rail 'TAP'" in note
    assert "no value requirement to check" in note


# ------------------------------- 语义二：合同要求值而值缺失 → 具名判红（非通过）


def test_a_missing_value_is_refused_and_named_when_the_contract_requires_one():
    """合同两端都声明了电压，R1 的 Value 为空 → `facts-missing` 具名 R1。"""
    result = _bind(_circuit("", "10k"), _intent())
    assert result.ok is False
    assert len(result.failures) == 1
    failure = result.failures[0]
    assert failure.category == "facts-missing"
    assert failure.subject == "R1"
    assert "empty Value" in failure.detail
    assert "VIN" in failure.detail and "TAP" in failure.detail
    assert "R1" in failure.action


# ----------------------------- 语义三：读不懂（非法码）→ facts-missing，不是通过


@pytest.mark.parametrize("illegal", ["banana", "TH", "apple"])
def test_an_unreadable_value_is_facts_missing_and_quotes_it(illegal: str):
    """631A-05：读不懂的 Value 必须引用原文并判红，静默通过就是旧缺陷本身。"""
    result = _bind(_circuit(illegal, "10k"), _intent())
    assert result.ok is False
    assert len(result.failures) == 1
    failure = result.failures[0]
    assert failure.category == "facts-missing"
    assert failure.subject == "R1"
    assert repr(illegal) in failure.detail
    assert "cannot read as a resistance" in failure.detail


def test_a_ladder_with_no_single_tap_is_reported_as_unjudged():
    """多抽头没有唯一的分压输出：说出没判，而不是挑一个抽头当输出。"""
    result = _bind(_ladder_circuit(), _intent())
    assert result.ok is True and result.failures == ()
    note = _note(result)
    assert "divider ratio unjudged" in note
    assert "3 arms" in note and "2 tap(s)" in note


# ------------------------------------------------ 反例：给了 tol 才允许判红/判绿


def test_a_ratio_inside_a_declared_tolerance_is_not_a_failure():
    """`9k/5k` 把 12 V 分到 4.285714 V，声明 5 V：err=14.29%，容差 20% 内 → 不报红。"""
    result = _bind(_circuit("9k", "5k"), _intent(tolerance="20%"))
    assert result.ok is True
    assert result.failures == ()
    note = _note(result)
    assert "within the declared tolerance" in note
    assert "decisions[TAP].value='20%'" in note
    assert "±1 V" in note


def test_a_ratio_outside_a_declared_tolerance_is_a_failure_with_the_numbers():
    """同一对阻值、容差收紧到 10%（±0.5 V）→ 必须报红，且四个数字对得上。"""
    v_in, v_out = 12.0, 5.0
    r_upper, r_lower = 9000.0, 5000.0
    v_calc = v_in * r_lower / (r_upper + r_lower)
    err = abs(v_calc - v_out)
    assert v_calc == pytest.approx(4.285714285714286)
    assert err == pytest.approx(0.7142857142857144)

    result = _bind(_circuit("9k", "5k"), _intent(tolerance="10%"))
    assert result.ok is False
    assert len(result.failures) == 1
    failure = result.failures[0]
    assert failure.category == "circuit-invalid"
    assert failure.subject == "R1"
    for needle in (
        f"V_calc={v_calc:g} V",
        f"err={err:g} V",
        "±0.5 V",
        "decisions[TAP].value='10%'",
        "outside it",
    ):
        assert needle in failure.detail, failure.detail
    assert "±0.5 V" in failure.action


def test_a_tolerance_stated_as_a_voltage_is_read_as_an_absolute_bound():
    """容差也可以写成绝对电压：`0.3V` 比 `0.714286 V` 小 → 报红；`0.8V` 大 → 通过。"""
    inside = _bind(_circuit("9k", "5k"), _intent(tolerance="0.8V"))
    assert inside.ok is True and "±0.8 V" in _note(inside)
    outside = _bind(_circuit("9k", "5k"), _intent(tolerance="0.3V"))
    assert outside.ok is False
    assert "±0.3 V" in outside.failures[0].detail


def test_an_unreadable_tolerance_is_named_and_not_turned_into_a_threshold():
    """容差写了却不是百分比/电压：说出读不懂，且不判红（更不能自造阈值）。"""
    result = _bind(_circuit("9k", "5k"), _intent(tolerance="看情况"))
    assert result.ok is True and result.failures == ()
    note = _note(result)
    assert "cannot read as a tolerance" in note
    assert "'看情况'" in note
    assert "no declared tolerance, so not judged" in note
