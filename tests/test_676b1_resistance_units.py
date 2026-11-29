"""676b1：封装**不是**阻值——但只在「是封装」的地方这么说。

676-1（65962a4）只修了电压侧：`find_voltage_volts('0603')` 从
`(603.0, '0603')` 变成 `None`，`read_value_quantity` 也长出了 `package` 态。
同一条 bug 的电阻侧留着，本批实测到的原文：

* `find_resistance_ohms('0603') -> (603.0, '0603')`、`('0402') -> (402.0, ...)`、
  `('0805') -> (805.0, ...)`、`('1206') -> (1206.0, ...)`；
* `find_resistance_ohms('SOT-23') -> None`（它是名字，本来就读不出阻值）——
  `SOT-23` 的 `23` 在复合域里能被读到，所以用例一并钉住；
* `2012`/`1005` 在**两侧都还读**：它们不在共享的 `_SIZE_CODE_RUNS` 里
  （度量制只有 105/160/188/201/321/322/451/453），是共享名单的缺口，不是两侧
  分叉——本批**不扩**那张名单（扩了会连带改 MPN 读数和电容码守卫）。

岳 2026-11-29 裁决 **(b)** 是本文件的判据（拒 (a) 字面、拒 (c) 回退）：

1. 电阻侧只拒两样：**封装名字**（`SOT-23`）与 `_SIZE_CODE_RUNS` 里**长度 ≥4 的
   裸数字**（`0402/0603/0805/1206`）；
2. 三位成员（`105 160 188 201 321 322 451 453`）**一律放行**——它们是合法
   E24/E96 阻值，整份照搬「额定值读者的名单」会让 160 Ω 读不出来，那是功能
   回归（`tests/test_016_edit_cli.py` 钉着 EIA 三位码空间的往返）；
3. 拒绝要**具名**：`0603` 落 `package` 态并给出可读 note，不许静默 `None`；
4. 「四位裸数按封装读」是**本批引入**的判据，依据是模块自己的 `value_tokens`
   早就对这些 token 返回 `()`（631A-04），反例 `1206` 也像个 1.206 kΩ——边界
   写在 `values.py` 的 docstring 里。

本批不改文法：裸数字（`999`）仍是 999 Ω（板语法「裸数即 Ω」的既有读数，拒它
要另立「电阻量级窗」，见 `evidence/676b1/REPORT.md` §6）。
"""

from __future__ import annotations

import pytest

from boardwise.core.values import (
    VALUE_ABSENT,
    VALUE_PACKAGE,
    VALUE_READ,
    VALUE_UNREADABLE,
    _SIZE_CODE_RUNS,
    find_resistance_ohms,
    find_voltage_volts,
    package_size_in,
    parse_resistance_ohms,
    parse_voltage_volts,
    read_value_quantity,
    states_package_size,
    value_tokens,
)

#: 共享白名单的全部分量（不是本文件另抄的表——M2 要打的就是第二张表）。
SIZE_CODES = tuple(sorted(_SIZE_CODE_RUNS))

#: ≥4 位：在电阻侧按封装拒（本批判据的形状半边）。
FOUR_FIGURE_SIZES = tuple(s for s in SIZE_CODES if len(s) >= 4)

#: 三位：同在白名单，但都是合法 E24/E96 阻值，电阻侧必须照旧读。
THREE_FIGURE_SIZES = tuple(s for s in SIZE_CODES if len(s) == 3)

#: 封装**名字**（`_PACKAGE_NAME_HEADS` 的成员，含 ``SOT23`` 无连字符写法）。
PACKAGE_NAMES = ("SOT-23", "SOT23", "TO-220", "QFN-32", "SOD-123", "SOIC-8",
                 "TSSOP-20", "DPAK-3")

#: 本批**不许**变一个字的合法阻值拼法（676b1 §④2）。
LEGAL_RESISTANCES = (
    ("10k", 10000.0, "10k"),
    ("4k7", 4700.0, "4k7"),
    ("0R", 0.0, "0R"),
    ("1M", 1000000.0, "1M"),
    ("470", 470.0, "470"),
    ("0805R", 805.0, "0805R"),
    ("0603R", 603.0, "0603R"),
    ("47R", 47.0, "47R"),
    ("4R7", 4.7, "4R7"),
    ("R010", 0.01, "R010"),
    ("10K0", 10000.0, "10K0"),
    ("4.7kΩ", 4700.0, "4.7kΩ"),
)


# ------------------------------------- 四位裸数是封装（M1 靶子，裁决 1(ii)） ----


def test_the_four_figure_corpus_is_not_empty() -> None:
    """语料来自模块自己的白名单；空语料会让下面几条假绿。"""
    assert FOUR_FIGURE_SIZES, SIZE_CODES
    assert THREE_FIGURE_SIZES, SIZE_CODES


@pytest.mark.parametrize("size", FOUR_FIGURE_SIZES)
def test_a_four_figure_package_size_is_not_a_resistance(size: str) -> None:
    """改前：`0603` → 603 Ω、`0402` → 402 Ω、`0805` → 805 Ω、`1206` → 1206 Ω。"""
    assert find_resistance_ohms(size) is None, (size, find_resistance_ohms(size))
    assert parse_resistance_ohms(size) is None, size
    # 依据（裁决 4）：同一 token 在模块的切分里早就不是量。
    assert value_tokens(size) == (), size


# --------------------------------- 三位成员是阻值（裁决 1，M2 的靶子在这一节） ----


@pytest.mark.parametrize("size", THREE_FIGURE_SIZES)
def test_a_three_figure_package_code_is_still_a_resistance(size: str) -> None:
    """`105`/`160`/`453` 既是度量制尺寸又是合法 E24/E96 阻值：电阻侧必须照读。

    M2 的靶子：把「额定值读者的名单」整份搬过来（或另抄一张含三位码的表），
    这条就红——而 `test_016_edit_cli` 的整段 EIA 码空间会跟着red，那是功能回归。
    """
    assert states_package_size(size) is True, size  # 电压侧的答案没变
    found = find_resistance_ohms(size)
    assert found is not None, size
    assert found == (float(size), size), (size, found)


def test_the_two_readers_may_disagree_on_a_three_figure_token_and_that_is_the_rule() -> None:
    """三位码两侧**故意不同**：`105 V` 不是 rail，`105 Ω` 是器件。"""
    for size in THREE_FIGURE_SIZES:
        assert find_voltage_volts(size) is None, size
        assert find_resistance_ohms(size) is not None, size


def test_the_refusal_set_is_exactly_the_names_and_the_four_figure_sizes() -> None:
    """电阻侧的拒绝集 = 封装名 ∪ (≥4 位 ∩ 白名单)，一个 token 不多不少。

    这是 M2 的另一半：只抄半张表（漏 `01005`/`2512`）或私自加宽（认 `2012`）
    都会让某一行不成立。
    """
    for token in SIZE_CODES:
        refused = find_resistance_ohms(token) is None
        assert refused == (len(token) >= 4), (token, refused)
    for name in PACKAGE_NAMES:
        assert find_resistance_ohms(name) is None, name
        assert package_size_in(name) == name


# --------------------------------------------------- 封装名字不是阻值（裁决 1(i)） ----


@pytest.mark.parametrize("name", PACKAGE_NAMES)
def test_a_package_name_is_not_a_resistance(name: str) -> None:
    """`SOT-23` 的 `23` 是可读的十进制，但那是封装的型号数字，不是阻值。"""
    assert find_resistance_ohms(name) is None, (name, find_resistance_ohms(name))
    assert parse_resistance_ohms(name) is None, name
    assert package_size_in(name) == name


def test_a_package_token_inside_a_compound_field_is_not_a_resistance() -> None:
    """`1k 1% 0805` 的阻值来自 `1k`；独立成域时 `0805` 不是 805 Ω。"""
    assert find_resistance_ohms("1k 1% 0805") == (1000.0, "1k")
    assert find_resistance_ohms("75k 1% 0603") == (75000.0, "75k")
    assert find_resistance_ohms("100nF/0402") is None
    assert find_resistance_ohms("0603") is None


def test_the_size_spelled_as_a_value_keeps_its_reading_on_both_sides() -> None:
    """`0603R`/`0805R` 是 108 裁决的「尺寸写法即数值」，守卫的形状不许碰它。"""
    assert states_package_size("0805R") is False
    assert package_size_in("0805R") is None
    assert find_resistance_ohms("0805R") == (805.0, "0805R")
    assert find_resistance_ohms("0603R") == (603.0, "0603R")


# ------------------------------ 拒绝必须具名（裁决 3，M3/M4 的靶子） ----


@pytest.mark.parametrize("size", ["0603", "0402", "0805", "1206", "01005", "2512"])
def test_the_package_state_is_named_and_not_a_silent_refusal(size: str) -> None:
    """裁决 3：`0603` 落 `package` 态 + 可读 note，不许静默 `None`、不许 `unreadable`。

    M4 的靶子：让拒绝「静默化」（解析器拒了，但 `read_value_quantity` 不再落
    `package` 态）——这条必红，因为 kind 会变成 `unreadable`、note 也变成
    「is not a resistance this build can read」。
    """
    reading = read_value_quantity(size, parse_resistance_ohms, quantity="resistance")
    assert reading.kind == VALUE_PACKAGE, (size, reading)
    assert reading.value is None
    assert reading.token == size
    assert size in reading.note
    assert "package size" in reading.note, reading.note
    assert "resistance" in reading.note, reading.note
    assert reading.note != (
        f"Value '{size}' is not a resistance this build can read"
    ), "the refusal must be named, not the generic unreadable sentence"


def test_the_package_state_is_also_named_for_a_package_name() -> None:
    reading = read_value_quantity("SOT-23", parse_resistance_ohms, quantity="resistance")
    assert reading.kind == VALUE_PACKAGE
    assert reading.token == "SOT-23"
    assert "'SOT-23'" in reading.note and "package size" in reading.note


def test_the_four_answers_stay_four_on_the_resistance_side() -> None:
    absent = read_value_quantity("", parse_resistance_ohms, quantity="resistance")
    unreadable = read_value_quantity("banana", parse_resistance_ohms,
                                     quantity="resistance")
    package = read_value_quantity("0603", parse_resistance_ohms,
                                  quantity="resistance")
    read = read_value_quantity("470", parse_resistance_ohms, quantity="resistance")
    assert absent.kind == VALUE_ABSENT
    assert unreadable.kind == VALUE_UNREADABLE
    assert package.kind == VALUE_PACKAGE
    assert read.kind == VALUE_READ
    assert len({absent.kind, unreadable.kind, package.kind, read.kind}) == 4
    assert read.value == pytest.approx(470.0)
    assert absent.value is None and unreadable.value is None and package.value is None
    assert len({absent.note, unreadable.note, package.note}) == 3


def test_a_three_figure_size_reads_instead_of_being_named_a_package() -> None:
    """裁决 3 的另一半：能读出来的字段不许被 `package` 态抢先吞掉。

    `read_value_quantity` 先问解析器——所以 `160` 是 160 Ω（`read`），
    不是「像封装」；这正是逐字照搬名单时会错的地方。
    """
    for size in THREE_FIGURE_SIZES:
        reading = read_value_quantity(size, parse_resistance_ohms,
                                      quantity="resistance")
        assert reading.kind == VALUE_READ, (size, reading)
        assert reading.value == pytest.approx(float(size)), (size, reading)


# ------------------------------------- 不许变一个字的合法拼法（回归护栏） ----


@pytest.mark.parametrize("text,ohms,token", LEGAL_RESISTANCES)
def test_the_legal_spellings_keep_their_exact_value(
    text: str, ohms: float, token: str
) -> None:
    found = find_resistance_ohms(text)
    assert found is not None, text
    assert found[0] == pytest.approx(ohms, rel=1e-12), (text, found)
    assert found[1] == token, (text, found)


def test_a_bare_number_is_still_a_resistance_and_that_is_deliberate() -> None:
    """裸数字没过量级窗是**既定板语法**（任意裸数＝Ω），本批只测不改。

    `999` 读 999 Ω 与 `0603` 读 603 Ω 不是同一条 bug：前者没有任何封装证据，
    后者是共享封装名单说了它是尺寸。改它需要裁决「999 Ω 是否合法阻值」，
    属另一议题（676b1 §④4 / 裁决 5）。
    """
    assert find_resistance_ohms("999") == (999.0, "999")
    assert find_resistance_ohms("1") == (1.0, "1")
    assert find_resistance_ohms("470") == (470.0, "470")
    assert states_package_size("999") is False
    assert package_size_in("999") is None


# ----------------------------------------------------- 未闭合：共享名单缺口 ----


def test_the_metric_four_figure_sizes_are_a_shared_list_gap_not_a_divergence() -> None:
    """`1005`/`2012` 两侧**都还读**：缺口在共享白名单，本批不扩（裁决 2）。

    `_SIZE_CODE_RUNS` 只收了一部分度量制尺寸，`1005`/`1608`/`2012`/`3216`/
    `3225`/`4532` 在电容四位码守卫自己的 `_METRIC_SIZE_CODES_4` 里。并进共享
    白名单会同时改 MPN 读数与电容码守卫（`_EIA_4DIGIT_SIZE_GUARD` 就建在它
    上面）——另一批的文件域。这里钉住的是**两侧一致**，不是「这是对的」。
    """
    for size in ("1005", "1608", "2012", "3216", "3225", "4532"):
        assert states_package_size(size) is False, size
        assert find_resistance_ohms(size) is not None, size
        assert find_resistance_ohms(size) == find_voltage_volts(size), size
