"""679：裸三位/四位数先按字面（标准 E24/E96），非标才按 EIA 倍率码读。

改前读数（本批阶段 A，`.tmp_679/probe_a.py`）：`find_resistance_ohms` 对
`103`/`104`/`4702`/`1001` 全部按字面返回 103/104/4702/1001 Ω —— 五位同批落地
的值进文法（`3bc7826` 分压器、`7430888` 反激、`63a94fa` 电源入口）用裸码算
`V_calc`，一张写 `103` 的真板会被算成 103 Ω，比例差 100 倍，**比不判更危险**。

本文件钉住的新规则（岳 2026-11-29 裁决，实现见
`core/values.py::parse_resistance_ohms` 与 `_eia_multiplier_ohms`）：

1. **字面优先**：裸三位/四位数字先问「它本身是不是一个标准 E24/E96 阻值」
   （`_LITERAL_OHM_CODES`）。是 → 按字面读：`220`=220 Ω、`470`=470 Ω、
   `330`=330 Ω、`4700`=4.7 kΩ —— 人写板子就是这么写的；
2. **非标才解码**：不是 → 按 EIA 倍率码读（两/三位有效数字 + 一位倍率）：
   `103`=10 kΩ、`104`=100 kΩ、`472`=4.7 kΩ、`4702`=47 kΩ、`1001`=1 kΩ；
3. **量级窗照 676-1**：`_EIA_SPAN_OHM = (0.1, 1e7)`，窗外 → `None`
   （`999` = 99×10⁹ Ω，不是器件）；
4. **逐字不变的拼法**：`10k`/`4k7`/`0R`/`1M`/`0805R` 与 676b1 的封装守卫
   （`0603`/`0402`/`0805`/`1206` 仍是 `None`）一个字节不动。

规则写在 docstring 里的代价也在这里钉死：真想要 103 Ω 的人写裸 `103` 会被读成
10 kΩ（反例），无歧义拼法是 `103R`（mid-letter，103 Ω）或 `103Ω`（显式单位）。
"""

from __future__ import annotations

import pytest

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.designintent import DesignIntent
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.values import (
    _EIA_SPAN_OHM,
    _LITERAL_OHM_CODES,
    find_resistance_ohms,
    parse_resistance_ohms,
)
from boardwise.engines.grammar import voltage_divider


# ------------------------------------------------------------ 逐 token 的新读数

#: 岳清单里点名的 11 个 token：改前读数 → 改后读数（Ω）。
NAMED_TOKENS: tuple[tuple[str, float, float], ...] = (
    ("103", 103.0, 10_000.0),
    ("104", 104.0, 100_000.0),
    ("4702", 4702.0, 47_000.0),
    ("1001", 1001.0, 1_000.0),
    ("220", 220.0, 220.0),
    ("470", 470.0, 470.0),
    ("10k", 10_000.0, 10_000.0),
    ("4k7", 4_700.0, 4_700.0),
    ("0R", 0.0, 0.0),
    ("1M", 1_000_000.0, 1_000_000.0),
    ("0805R", 805.0, 805.0),
)


@pytest.mark.parametrize("text,before,after", NAMED_TOKENS)
def test_each_named_token_reads_at_its_claimed_value(
    text: str, before: float, after: float
) -> None:
    """清单 11 个 token 逐条钉：三个读数入口（parse/find/值）必须同口。

    `before` 只作为本批改动的对照留在参数里——它**不是**断言：本用例只钉改后
    的 `after`，改前值由本文件头与 `evidence/679/REPORT.md` 记着。
    """
    parsed = parse_resistance_ohms(text)
    assert parsed is not None, text
    assert parsed == pytest.approx(after, rel=1e-12), (text, parsed)
    found = find_resistance_ohms(text)
    assert found is not None, text
    assert found[0] == pytest.approx(after, rel=1e-12), (text, found)
    assert found[1] == text, (text, found)


def test_the_three_named_eia_codes_are_no_longer_read_literally() -> None:
    """118 为何必须改：`103`/`104`/`4702` 按字面读出的是 100 倍小的数。

    这条用例是 M1 的靶子：把 `_eia_multiplier_ohms` 关掉（退回字面读）它必红。
    """
    assert parse_resistance_ohms("103") == pytest.approx(10_000.0)
    assert parse_resistance_ohms("104") == pytest.approx(100_000.0)
    assert parse_resistance_ohms("4702") == pytest.approx(47_000.0)
    # 字面读会给出的三个数，一个都不许出现。
    for code, literal in (("103", 103.0), ("104", 104.0), ("4702", 4702.0)):
        assert parse_resistance_ohms(code) != pytest.approx(literal), code


# --------------------------------------------------------- 字面优先的那一半


def test_a_standard_value_written_bare_is_its_own_value_not_its_code() -> None:
    """`220` 是 220 Ω，不是它的 EIA 码 22 Ω；`4700` 是 4.7 kΩ，不是 470 Ω。

    这是 M2 的靶子：让字面优先失效（`220` 读成 22 Ω）它必红。
    """
    for text, ohms in (
        ("220", 220.0),
        ("470", 470.0),
        ("330", 330.0),
        ("100", 100.0),
        ("2200", 2200.0),
        ("4700", 4700.0),
        ("1000", 1000.0),
        ("453", 453.0),
    ):
        assert parse_resistance_ohms(text) == pytest.approx(ohms), text
        assert int(text) in _LITERAL_OHM_CODES, text
    # 反例的另一面：`220` 的 EIA 码读法（22 Ω）不许出现。
    assert parse_resistance_ohms("220") != pytest.approx(22.0)


def test_the_literal_table_is_the_e24_e96_union_and_nothing_else() -> None:
    """字面表的边界：标准值在内，EIA 码形态但非标的四位数在外。"""
    assert 220 in _LITERAL_OHM_CODES and 4700 in _LITERAL_OHM_CODES
    for code in (103, 104, 1001, 4702, 320, 999):
        assert code not in _LITERAL_OHM_CODES, code


# ------------------------------------------------------------- 量级窗与边界


def test_a_code_outside_the_trade_span_states_nothing() -> None:
    """`999` = 99×10⁹ Ω、`188` = 18×10⁸ Ω：占位不是器件，窗外一律 None。

    M3 的靶子：把量级窗关掉，这两个数重新被读出，本用例必红。
    """
    assert _EIA_SPAN_OHM == (0.1, 1e7)
    assert parse_resistance_ohms("999") is None
    assert find_resistance_ohms("999") is None
    assert parse_resistance_ohms("188") is None


def test_the_boundaries_that_keep_the_precedence_narrow() -> None:
    """倍率字母、显式单位、前导零都不进 EIA 读法（它们是值本身的拼法）。"""
    # 倍率字母：`10k`/`4k7`/`1M` 是板级文法，逐字不变（已在上表钉过）。
    assert parse_resistance_ohms("103k") == pytest.approx(103_000.0)
    # 显式单位：作者写了单位就是写了值，`103Ω` 仍是 103 Ω。
    assert parse_resistance_ohms("103Ω") == pytest.approx(103.0)
    assert parse_resistance_ohms("103 ohm") == pytest.approx(103.0)
    # 前导零是封装拼法的补位，不是有效数字：`0806` 仍按字面 806 Ω。
    assert parse_resistance_ohms("0806") == pytest.approx(806.0)


def test_the_676b1_package_guard_does_not_step_back() -> None:
    """676b1 已裁定：四位裸封装尺寸不是阻值，本批一个字不动。"""
    for size in ("0402", "0603", "0805", "1206"):
        assert parse_resistance_ohms(size) is None, size
        assert find_resistance_ohms(size) is None, size
    assert parse_resistance_ohms("0805R") == pytest.approx(805.0)


# ------------------------------------------------------------- 反例（代价）


def test_the_cost_is_stated_a_bare_103_is_no_longer_103_ohms() -> None:
    """规则写进 docstring 的代价：真想要 103 Ω 的裸 `103` 会被读成 10 kΩ。

    所以反例必须给一条无歧义出口：`103R`（mid-letter）与 `1001R` 仍读本位值。
    这不是 bug 的遮掩，是裁决的一部分——本用例把代价钉成可执行的真话。
    """
    assert parse_resistance_ohms("103") == pytest.approx(10_000.0)
    assert parse_resistance_ohms("103R") == pytest.approx(103.0)
    assert parse_resistance_ohms("1001R") == pytest.approx(1001.0)
    assert parse_resistance_ohms("103") != pytest.approx(parse_resistance_ohms("103R"))


# ----------------------------------------------------------- 分压判据不吃错比例


def _divider(r_upper: str, r_lower: str):
    """VIN→R1→TAP→R2→GND，值只写在 Value 上（053 sec.3 的两臂分压器）。"""
    circuit = CircuitSpec.from_dict({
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
    intent = DesignIntent.from_dict({
        "requirements": {
            "rails": [
                {"net": "VIN", "voltage": "12V"},
                {"net": "TAP", "targetVoltage": "5V"},
            ],
            "signals": [],
            "buses": [],
        }
    })
    return voltage_divider.grammar().bind(
        circuit, PresentationSpec.from_dict({"grammarRef": "voltage-divider"}),
        intent=intent,
    )


def _note(result) -> str:
    found = result.bindings_for("upper_arm")
    assert found, "nothing was bound, so there is no note to read"
    return found[0].evidence


def test_a_divider_written_with_codes_computes_at_the_codes_scale() -> None:
    """`103`/`104` 必须按 10 kΩ / 100 kΩ 算：V_calc=10.9091 V。

    这条**替代**了 `test_676_divider_values` 里 `10k/10k` 的等价读数：那组是
    同值双臂（V_calc=6 V），证明不了「码被读成大 100 倍的数」。用 103/104 时，
    改前的字面读会给 V_calc = 12×104/(103+104) = 6.029 V —— 与 10.9091 V 差
    近一倍，所以本用例同时钉住「不是 6.029 V」这一面（M1 下必红）。
    """
    result = _divider("103", "104")
    assert result.ok is True and result.failures == ()
    note = _note(result)
    assert "R_upper=R1=10000 Ω" in note, note
    assert "R_lower=R2=100000 Ω" in note, note
    assert "V_calc=10.9091 V" in note, note
    # 字面读的数字一个都不许出现在判据里。
    assert "R_upper=R1=103 Ω" not in note
    assert "V_calc=6.029 V" not in note

    # 与手写的 10k/100k 是同一组读数（同一个 V_calc，同一条 note 文本）。
    same = _divider("10k", "100k")
    assert _note(same) == note
