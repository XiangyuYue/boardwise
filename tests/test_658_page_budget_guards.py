"""658：`pagecompiler` 预算校验的**残余**用例——不是 631B 的重复实现。

631B-01 / -04 / -05 的修复已在提交 `0559964`（"631B input half"）落地，HEAD `6d2e88e`
已包含它，同批提交的 `tests/test_631b_pagecompiler_inputs.py` 钉了四个 NaN 与
`3.5` / `True` / `"yes"` 的主干。本文件只补那次提交**没有**覆盖的同一族输入，
因为缺口的判据是「非有限值」而不只是 NaN：

* **631B-01（残余）**：`+inf` / `-inf` 在 `grid` / `module_gap` / `frame_padding` /
  `gap_ladder` 上。`inf` 不崩，但修前会走成 `ok=False pages=0` 的 2 条
  `layout-unsat`——静默错答，比崩溃更难发现。
* **631B-04（残余）**：`max_variants=True`（修前只是碰巧撞上 `< 1` 的 floor），
  以及字符串计数 `"8"` / `"24"`（`< 1` 直接 `TypeError`，不是具名拒绝）。
* **631B-05（残余）**：`1`（整数 1 与 `True` 同值但不同类）与 `None`。

断言钉的是**异常类型 + 消息里的字段名**，不钉「抛了就行」。
"""

from __future__ import annotations

import math

import pytest
import test_056_pagecompiler as base

import boardwise.engines.pagecompiler as pc


def budget(**over) -> pc.PageCompileBudget:
    values = {"page_box": (0.0, 0.0, 1170.0, 825.0)}
    values.update(over)
    return pc.PageCompileBudget(**values)


# ------------------------------------------------------------------ 631B-01


@pytest.mark.parametrize(
    "over,field",
    [
        ({"grid": 10**400}, "grid"),
        ({"module_gap": 10**400}, "module_gap"),
        ({"frame_padding": 10**400}, "frame_padding"),
        ({"gap_ladder": (1.0, 10**400)}, "gap_ladder"),
    ],
)
def test_b01_an_integer_too_large_for_a_float_is_refused_by_name(over, field):
    """645 的原始读数：`float(10**400)` 在 `isfinite` 之前就抛 `OverflowError`。"""
    with pytest.raises(pc.PageCompileError) as exc:
        pc._check_budget(budget(**over))
    message = str(exc.value)
    assert field in message, message
    assert "too large for a float" in message, message


def test_b01_an_integer_that_still_fits_a_float_is_not_refused():
    """对照组：`10**308` 转得成有限 float，守卫不许把它误拒。"""
    for field in ("grid", "module_gap", "frame_padding"):
        assert pc._check_budget(budget(**{field: 10**308})) is None
    assert pc._check_budget(budget(gap_ladder=(10**308,))) is None


def test_b01_a_giant_grid_never_escapes_as_overflow_error():
    scene = base.scenes()[1]
    with pytest.raises(pc.PageCompileError) as exc:
        pc.compile_page(
            scene.circuit,
            base.regulator_plus_divider_spec(),
            base.library(),
            budget(grid=10**400),
        )
    assert "grid" in str(exc.value), str(exc.value)


@pytest.mark.parametrize(
    "over,field",
    [
        ({"grid": math.inf}, "grid"),
        ({"grid": -math.inf}, "grid"),
        ({"module_gap": math.inf}, "module_gap"),
        ({"module_gap": -math.inf}, "module_gap"),
        ({"frame_padding": math.inf}, "frame_padding"),
        ({"gap_ladder": (1.0, -math.inf)}, "gap_ladder"),
    ],
)
def test_b01_an_infinite_budget_number_is_refused_by_name(over, field):
    with pytest.raises(pc.PageCompileError) as exc:
        pc._check_budget(budget(**over))
    message = str(exc.value)
    assert field in message, message
    value = over[field]
    assert repr(value) in message or "inf" in message, message


def test_b01_an_infinite_grid_never_becomes_a_silent_unsat():
    """修前 `grid=inf` 返回 `ok=False` 加两条 `layout-unsat`——一个「答案」。

    那不是输入被拒绝，是编译器拿着无意义的网格去排布然后失败；读者无法把它
    和「真的排不下」区分开。现在它在 `_check_budget` 就被挡住。
    """
    scene = base.scenes()[1]
    with pytest.raises(pc.PageCompileError) as exc:
        pc.compile_page(
            scene.circuit,
            base.regulator_plus_divider_spec(),
            base.library(),
            budget(grid=math.inf),
        )
    assert "grid" in str(exc.value), str(exc.value)


# ------------------------------------------------------------------ 631B-04


@pytest.mark.parametrize(
    "over,field",
    [
        ({"max_variants": True}, "max_variants"),
        ({"max_candidates": "8"}, "max_candidates"),
        ({"max_variants": "24"}, "max_variants"),
    ],
)
def test_b04_a_count_that_is_not_an_int_is_refused_by_name(over, field):
    with pytest.raises(pc.PageCompileError) as exc:
        pc._check_budget(budget(**over))
    message = str(exc.value)
    assert field in message, message
    assert "whole number" in message, message


# ------------------------------------------------------------------ 631B-05


@pytest.mark.parametrize("value", [1, 0, None])
def test_b05_a_switch_that_is_not_a_bool_is_refused_by_name(value):
    with pytest.raises(pc.PageCompileError) as exc:
        pc._check_budget(budget(relocate_around_keepouts=value))
    message = str(exc.value)
    assert "relocate_around_keepouts" in message, message
    assert "True or False" in message, message


def test_b05_the_string_yes_is_not_the_switch():
    """原缺口：`"yes"` 打开「绕过 keep-out 整体挪块」与 `True` 完全一样。"""
    with pytest.raises(pc.PageCompileError) as exc:
        pc._check_budget(budget(relocate_around_keepouts="yes"))
    assert "relocate_around_keepouts" in str(exc.value), str(exc.value)


# ------------------------------------------------------------------ 631B-07


def test_b07_the_note_names_the_inset_the_clamp_actually_produces():
    """645-B-02：inset 是 `max(0, 20 - padding)`，`padding=21` 时是 **0**，不是 20。"""
    scene = base.scenes()[1]
    result = pc.compile_page(
        scene.circuit,
        base.regulator_plus_divider_spec(),
        base.library(),
        budget(frame_padding=21),
    )
    text = " ".join(result.notes)
    assert pc._frame_inset(budget(frame_padding=21)) == 0.0
    assert "frame is inset by 0" in text, text
    assert "inset by 20" not in text, text


def test_b07_a_padding_the_page_cannot_honour_is_not_promised_free():
    """`1e6` 的读数就是反证：0 页、8 拒。note 不许说「剩下的没有效果」。"""
    scene = base.scenes()[1]
    result = pc.compile_page(
        scene.circuit,
        base.regulator_plus_divider_spec(),
        base.library(),
        budget(frame_padding=1e6),
    )
    text = " ".join(result.notes)
    assert len(result.pages) == 0, text
    assert "still grows every module's frame" in text, text
    assert "NOT dropped" in text, text
    assert "inset by 20 and the rest has no effect" not in text, text
