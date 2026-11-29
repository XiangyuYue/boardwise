"""676-1（623A-07 / 623A-08）：值 → 数这一层说实话，不把封装/非法码读成数。

三条洞的原文（`evidence/676/DESIGN.md` §1 #18/#19 与 §2.2）：

* `decode_eia_3digit('999', 1e-12)` 读成 **0.099**（99 mF）——`NNX` 形状对，
  但量级不是任何真实器件，`999` 是业界的占位符；
* `parse_capacitance_farads('4702')` 是 **None**——四位 EIA 码（470×10² pF =
  47 nF）没有读者；
* `find_voltage_volts('0603') = (603.0, '0603')`，而同一个模块的
  `value_tokens('0603') = ()`：一个说这是 603 V，另一个说它不是量。封装尺寸
  被读成额定电压是**危险方向**（欠压的电容会通过，issue #72）。

岳已裁决的两条语义（本批照做）：不许发明工程默认值（读不懂就是读不懂，不给
「典型值」「1%」这类自造数）；读不懂必须具名——调用方要能把「没给值」「给了
但读不懂」「给了封装尺寸」三件事分开。所以 `read_value_quantity` 的三种
无数字答案各有名字与原文，本文件逐条钉住它们**互不相等**。

不碰文法判据：本文件只测 `core/values.py` 这一层。
"""

from __future__ import annotations

import pytest

from boardwise.core.values import (
    VALUE_ABSENT,
    VALUE_PACKAGE,
    VALUE_READ,
    VALUE_UNREADABLE,
    decode_eia_3digit,
    find_capacitance_farads,
    find_voltage_volts,
    package_size_in,
    parse_capacitance_farads,
    parse_voltage_volts,
    read_value_quantity,
    value_tokens,
)


# --------------------------------------------------------------- 623A-07 ----
# `999` 不是可读的 EIA 三位码：形状对，量级不是器件。


def test_the_placeholder_code_999_states_nothing_under_either_base():
    """改前读数：0.099 F（电容基）/ 99 GΩ（电阻基）。两条都是自造数。"""
    assert decode_eia_3digit("999", 1e-12) is None
    assert decode_eia_3digit("999", 1.0) is None


def test_the_eia_span_ceiling_is_the_trade_s_own():
    """上界是真实器件的上界，不是本批新造的阈值：10 mF 的 109 仍读（623A-07
    已钉），再往上一位的 999 不读；电阻侧 10 MΩ 的 106 读、99 GΩ 的 999 不读。"""
    assert decode_eia_3digit("109", 1e-12) == pytest.approx(1e-2)  # 10 mF
    assert decode_eia_3digit("108", 1e-12) == pytest.approx(1e-3)  # 1 mF
    assert decode_eia_3digit("106", 1.0) == pytest.approx(1e7)  # 10 MΩ
    # 399 = 39 x 10^9 pF = 39 mF，越界；639 = 63 x 10^9 ohm，越界。
    assert decode_eia_3digit("399", 1e-12) is None
    assert decode_eia_3digit("639", 1.0) is None


def test_the_readings_that_were_already_right_keep_their_values():
    assert decode_eia_3digit("471", 1.0) == pytest.approx(470.0)
    assert decode_eia_3digit("104", 1e-12) == pytest.approx(1e-7)
    assert decode_eia_3digit("225", 1e-12) == pytest.approx(2.2e-6)
    assert decode_eia_3digit("1002", 1.0) is None  # 四位码不是三位码的活
    assert decode_eia_3digit("9999", 1.0) is None


# --------------------------------------------------------------- 623A-08 ----
# 四位 EIA 码：470×10² pF = 47 nF。


def test_a_four_figure_eia_code_is_a_capacitance():
    """改前：`4702` 是 None，而同一容量写成 `4.7nF` 读得出。"""
    assert parse_capacitance_farads("4702") == pytest.approx(47e-9)
    assert parse_capacitance_farads("4.7nF") == pytest.approx(4.7e-9)


def test_a_four_figure_reading_that_names_no_part_is_refused():
    """四位码也守量级窗：9999 = 999 F 不是器件；0000 没有有效数字。"""
    assert parse_capacitance_farads("9999") is None
    assert parse_capacitance_farads("0000") is None


@pytest.mark.parametrize("size", ["0402", "0603", "0805", "1206", "1210",
                                  "1812", "2010", "2512", "1005", "1608",
                                  "2012", "3216", "3225", "4532"])
def test_a_package_size_is_never_a_capacitance(size):
    """封装尺寸与四位值码同形，必须按尺寸拒掉：0603 读成 60 nF 就是自造值。"""
    assert parse_capacitance_farads(size) is None, size


def test_a_four_figure_code_is_found_in_a_compound_field():
    found = find_capacitance_farads("4702 50V")
    assert found is not None
    assert found[0] == pytest.approx(47e-9)


# --------------------------------------------- 封装尺寸不是电压（631A-04） ----


def test_a_package_size_is_not_a_voltage_and_the_two_readers_agree():
    """改前：`find_voltage_volts('0603') = (603.0, '0603')` 而
    `value_tokens('0603') = ()`——同一模块两个答案。改后两边都说「不是量」。"""
    assert find_voltage_volts("0603") is None
    assert value_tokens("0603") == ()
    assert parse_voltage_volts("0603") is None


@pytest.mark.parametrize("size", ["0402", "0603", "0805", "1206", "1210"])
def test_no_imperial_size_becomes_a_rating(size):
    assert find_voltage_volts(size) is None, size
    assert parse_voltage_volts(size) is None, size


@pytest.mark.parametrize("name", ["SOT-23", "SOT23", "TO-220", "QFN-32",
                                  "SOD-123", "SOIC-8", "TSSOP-20"])
def test_a_package_name_is_not_a_voltage(name):
    """`SOT-23` 的 `23` 曾被读成 23 V——封装名不是量。"""
    assert find_voltage_volts(name) is None, name
    assert parse_voltage_volts(name) is None, name
    assert package_size_in(name) == name


def test_a_size_spelled_with_its_own_unit_is_still_a_size():
    assert parse_voltage_volts("0402V") is None
    assert parse_voltage_volts("1206V") is None


def test_a_package_token_inside_a_compound_field_is_not_a_rating():
    """`100nF/0402` 的 0402 一度能让欠压电容读到 402 V（issue #72）。"""
    assert find_voltage_volts("100nF/0402") is None
    assert find_voltage_volts("100nF/50V") == (50.0, "50V")


def test_package_size_in_does_not_swallow_names_that_are_not_packages():
    """守卫是封装族的白名单，不是「字母+数字」的泛型——网名不能中招。"""
    for text in ("A15", "3V3", "DC310", "V_310V", "12V", "310"):
        assert package_size_in(text) is None, text


def test_the_voltage_readings_this_batch_must_not_change_keep_their_values():
    assert parse_voltage_volts("310") == pytest.approx(310.0)
    assert parse_voltage_volts("3V3") == pytest.approx(3.3)
    assert parse_voltage_volts("V_310V") == pytest.approx(310.0)
    assert parse_voltage_volts("1kV") == pytest.approx(1000.0)
    assert find_voltage_volts("1nF/1kV") == (1000.0, "1kV")


# --------------------------------------------------- 三种来源必须可区分 ----


def test_absent_unreadable_and_package_are_three_different_answers():
    """M3 的靶子：把「读不懂」和「没给值」并成同一个返回值，这条必须红。"""
    absent = read_value_quantity("", parse_voltage_volts, quantity="voltage")
    unreadable = read_value_quantity("banana", parse_voltage_volts, quantity="voltage")
    package = read_value_quantity("0603", parse_voltage_volts, quantity="voltage")
    assert absent.kind == VALUE_ABSENT
    assert unreadable.kind == VALUE_UNREADABLE
    assert package.kind == VALUE_PACKAGE
    assert len({absent.kind, unreadable.kind, package.kind}) == 3
    # 三者的 number 都缺席，只有「为什么」在说话。
    assert absent.value is None and unreadable.value is None and package.value is None


def test_each_refusal_names_what_was_given():
    """读不懂必须具名：证据句要能引原文，不能只写「无法判断」。"""
    absent = read_value_quantity("   ", parse_voltage_volts, quantity="voltage")
    unreadable = read_value_quantity("banana", parse_voltage_volts, quantity="voltage")
    package = read_value_quantity("SOT-23", parse_voltage_volts, quantity="voltage")
    assert "empty" in absent.note and "voltage" in absent.note
    assert "'banana'" in unreadable.note
    assert "'SOT-23'" in package.note and "package" in package.note
    # 三种句子的原文互不相同——合并任何一种都会让这里相等。
    assert len({absent.note, unreadable.note, package.note}) == 3


def test_a_read_quantity_carries_the_number_and_the_token_it_came_from():
    reading = read_value_quantity("1nF/1kV", parse_voltage_volts, quantity="voltage")
    assert reading.kind == VALUE_READ
    assert reading.value == pytest.approx(1000.0)
    assert reading.token == "1kV"
    assert "'1kV'" in reading.note
    farads = read_value_quantity("4702", parse_capacitance_farads, quantity="capacitance")
    assert farads.kind == VALUE_READ
    assert farads.value == pytest.approx(47e-9)
    assert farads.token == "4702"


def test_no_engineering_default_is_invented_for_an_unreadable_field():
    """裁决一：读不懂就是读不懂——没有典型值、没有容差、没有 1:1 假设。"""
    for text in ("banana", "0603", ""):
        reading = read_value_quantity(text, parse_capacitance_farads,
                                      quantity="capacitance")
        assert reading.value is None, text
