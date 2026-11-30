"""690：`legacy is not an error` 只有一个例外，而它不算撒谎（636B-01）。

守的是 `boardwise.core.archipelago` **模块 docstring** 的总述句：公开函数是三个，
且「legacy 不是错误」这条规则**有例外**——`validate_archipelago_island_plan`
对 legacy 文档是按名拒绝的（538A），因为它问的问题在 legacy 文档上没有主语。

下面的表把三个函数的 legacy 答案钉死；表还必须覆盖整个公开面，少一行就红。
"""

from __future__ import annotations

from typing import Callable, NamedTuple

import pytest

from boardwise.core.circuitspec import CircuitSpec, SpecNet, SpecPart
from boardwise.core.layoutplan import LayoutPlan
from boardwise.core.presentationspec import PresentationSpec

#: 岛 id 用不上真岛：legacy 文档没有岛，最后一行只证明「按名拒绝」。
ABSENT_ISLAND = "mcu_core"


def _module():
    """536 模块，在用它的时候再导入（照 `test_536_archipelago_schema.py` 的写法）。"""
    from boardwise.core import archipelago

    return archipelago


class _Raises(NamedTuple):
    """这一行期望抛错；错误类按名取，免在收集期导入 536 模块。"""

    error_name: str
    fragments: tuple[str, ...]


@pytest.fixture()
def circuit() -> CircuitSpec:
    """最小电路：三个件、三类网，没有一个岛被声明。"""
    return CircuitSpec(
        parts=[
            SpecPart(id="U1", symbol_ref="GENERIC-MCU-6", value="MCU"),
            SpecPart(id="C1", symbol_ref="GENERIC-CAP-2", value="100nF"),
            SpecPart(id="R1", symbol_ref="GENERIC-RES-2", value="10k"),
        ],
        nets=[
            SpecNet(id="VCC", cls="power", members=["U1.1", "C1.1"]),
            SpecNet(id="GND", cls="gnd", members=["U1.2", "C1.2", "R1.2"]),
            SpecNet(id="SIG", cls="signal", members=["U1.3", "R1.1"]),
        ],
    )


@pytest.fixture()
def presentation() -> PresentationSpec:
    """520j 读数：只有 modules，四个新键一个都没写。"""
    return PresentationSpec.from_dict({
        "kind": "boardwise-presentation-spec",
        "specVersion": 1,
        "grammarRef": "ic-periphery",
        "modules": [
            {"id": "cluster", "role": "legacy cluster",
             "parts": ["U1", "C1", "R1"]},
        ],
    })


@pytest.fixture()
def plan() -> LayoutPlan:
    """未盖章的 plan = 520j 的 plan；legacy 分支在读它之前就返回了。"""
    return LayoutPlan()


#: 三个函数的 legacy 答案，一行一个。`call(module, circuit, presentation, plan)`。
LEGACY_ANSWERS: list[tuple[str, Callable, object]] = [
    (
        "validate_archipelago",
        lambda module, circuit, presentation, plan: module.validate_archipelago(
            circuit, presentation
        ),
        None,
    ),
    (
        "validate_archipelago_plan",
        lambda module, circuit, presentation, plan: module.validate_archipelago_plan(
            plan, presentation
        ),
        None,
    ),
    (
        # 有意的例外：它问的是「这份 plan 是不是这个岛的图」，legacy 没有岛。
        "validate_archipelago_island_plan",
        lambda module, circuit, presentation, plan: module.validate_archipelago_island_plan(
            plan, presentation, ABSENT_ISLAND
        ),
        _Raises(
            error_name="ArchipelagoError",
            fragments=(ABSENT_ISLAND, "declares no archipelago island"),
        ),
    ),
]


@pytest.mark.parametrize(
    ("name", "call", "expected"),
    LEGACY_ANSWERS,
    ids=[row[0] for row in LEGACY_ANSWERS],
)
def test_legacy_answer(circuit, presentation, plan, name, call, expected):
    """`name` 的 legacy 答案必须是 `expected`；三个函数共用一张表。"""
    module = _module()
    if isinstance(expected, _Raises):
        error = getattr(module, expected.error_name)
        with pytest.raises(error) as raised:
            call(module, circuit, presentation, plan)
        message = str(raised.value)
        for fragment in expected.fragments:
            assert fragment in message, (
                f"{name} must refuse {ABSENT_ISLAND!r} by name: {message}"
            )
        return
    assert call(module, circuit, presentation, plan) == expected


def test_the_table_covers_every_public_function():
    """Each public function has a legacy row; adding one without a row goes red."""
    module = _module()
    errors = {name for name in module.__all__ if name.endswith("Error")}
    assert {name for name, _, _ in LEGACY_ANSWERS} == set(module.__all__) - errors
