"""P3-T2a：placement 退火循环的轻量协作检查点。

检查点只是调用者提供的同步回调，不读钟、不设截止，也不是服务承诺。
``done`` 是已完成的迭代尝试数；一次迭代可能提出多次代价评价，不能把
``done`` 当评价次数。回调必须同步返回到原随机轨迹，或原样抛异常离开 place。
"""

from __future__ import annotations

import dataclasses
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from boardwise.core.symbolprofile import SymbolPin, SymbolPose, SymbolProfile  # noqa: E402
from boardwise.engines import placement as pl  # noqa: E402


def _resistor(ref: str) -> SymbolProfile:
    return SymbolProfile(
        symbol_ref=ref, body=(-10.5, -4.5, 10.5, 4.5),
        pins=[
            SymbolPin(number="1", tip=(-20.0, 0.0), name="1", direction="left"),
            SymbolPin(number="2", tip=(20.0, 0.0), name="2", direction="right"),
        ],
    )


_POSE = SymbolPose(rotation=0, mirror=False)


def _request(*, iterations: int, restarts: int = 1) -> pl.PlacementInput:
    """两个自由、单姿态的合成电阻；够跑真实 place，不依赖其他引擎。"""
    return pl.PlacementInput(
        parts=(
            pl.PlacementPart("R1", _resistor("R1"), (_POSE,)),
            pl.PlacementPart("R2", _resistor("R2"), (_POSE,)),
        ),
        grid=5.0, iterations=iterations, restarts=restarts, seed=201,
    )


def _crowded_request(*, iterations: int, restarts: int = 1) -> pl.PlacementInput:
    """第一趟无法清掉异网针尖短路的真实 place 场景，必进二次修复。

    ``channel=0`` 使构造种子把两件紧贴：part_box 含两个针尖，各宽 40，
    两框在 x=40 相接而不重叠。窄页框与 5 的步长令除此以外没有不重叠的
    格点；此干净种子上两个异网针尖仍在同一点，故修复二趟一定会开始。
    两件各只有一种姿态，y 方向也被窄页框锁住。
    """
    return pl.PlacementInput(
        parts=(
            pl.PlacementPart("R1", _resistor("R1"), (_POSE,)),
            pl.PlacementPart("R2", _resistor("R2"), (_POSE,)),
        ),
        nets=(
            pl.PlacementNet("A", (("R1", "1"), ("R2", "1"))),
            pl.PlacementNet("B", (("R1", "2"), ("R2", "2"))),
        ),
        grid=5.0, channel=0.0, iterations=iterations, restarts=restarts, seed=201,
        page_box=(0.0, -4.6, 80.0, 4.6),
        pin_clearance=True,
    )


class _StopCheckpoint(Exception):
    """测试自己的停止信号；接收方不得换壳。"""


def test_checkpoint_is_optional_tail_replaceable_and_ignored_in_equality_repr():
    tail = dataclasses.fields(pl.PlacementInput)[-1]
    assert tail.name == "checkpoint"
    assert tail.type == "Callable[[str, int, int], None] | None"
    assert tail.default is None
    assert tail.compare is False
    assert tail.repr is False

    base = _request(iterations=1)
    assert base.checkpoint is None
    assert "checkpoint" not in repr(base)

    def checkpoint(stage: str, done: int, planned: int) -> None:
        pass

    hooked = dataclasses.replace(base, checkpoint=checkpoint)
    assert hooked.checkpoint is checkpoint
    assert hooked == base
    assert "checkpoint" not in repr(hooked)
    plain = dataclasses.replace(hooked, pin_clearance=False)
    assert plain.checkpoint is checkpoint, "replace 不得把尾字段丢掉"


def test_noop_checkpoint_keeps_place_result_trajectory_and_objects_isolated():
    base = _crowded_request(iterations=33, restarts=2)
    seen_a: list[tuple[str, int, int]] = []
    seen_b: list[tuple[str, int, int]] = []

    def record_into(seen: list[tuple[str, int, int]]):
        def checkpoint(stage: str, done: int, planned: int) -> None:
            seen.append((stage, done, planned))
        return checkpoint

    hooked_a = dataclasses.replace(base, checkpoint=record_into(seen_a))
    hooked_b = dataclasses.replace(base, checkpoint=record_into(seen_b))
    assert hooked_a is not hooked_b
    assert hooked_a.checkpoint is not hooked_b.checkpoint

    baseline = pl.place(base)
    assert baseline.term("pin-clearance").value > 0.0, (
        baseline.origins, baseline.poses, baseline.term("pin-clearance").render()
    )
    result_a = pl.place(hooked_a)
    result_b = pl.place(hooked_b)

    assert result_a == baseline
    assert result_b == baseline
    assert result_a.iterations == baseline.iterations
    assert result_a.accepted == baseline.accepted
    assert baseline.iterations > 0
    assert seen_a == seen_b
    assert seen_a == [
        ("anneal", 0, 33), ("anneal", 32, 33),
        ("anneal", 0, 33), ("anneal", 32, 33),
        ("repair", 0, 33), ("repair", 32, 33),
    ]
    assert base.checkpoint is None, "有回调的副本不得污染原请求"
    assert hooked_a.checkpoint is not None
    assert hooked_b.checkpoint is not None


def test_checkpoint_observes_first_and_every_later_32_iteration_batch():
    seen: list[tuple[str, int, int]] = []
    request = _request(iterations=65)
    result = pl.place(dataclasses.replace(
        request,
        checkpoint=lambda stage, done, planned: seen.append(
            (stage, done, planned)
        ),
    ))

    assert result.iterations == 65
    assert seen == [
        ("anneal", 0, 65),
        ("anneal", 32, 65),
        ("anneal", 64, 65),
    ]


def test_midloop_checkpoint_exception_propagates_by_identity():
    marker = _StopCheckpoint("mid-loop")

    def checkpoint(stage: str, done: int, planned: int) -> None:
        if (stage, done, planned) == ("anneal", 32, 65):
            raise marker

    with pytest.raises(_StopCheckpoint) as caught:
        pl.place(dataclasses.replace(
            _request(iterations=65), checkpoint=checkpoint,
        ))
    assert caught.value is marker
    assert not isinstance(caught.value, pl.PlacementResult)


def test_repair_pass_midloop_checkpoint_exception_propagates_by_identity():
    marker = _StopCheckpoint("repair")

    def checkpoint(stage: str, done: int, planned: int) -> None:
        if (stage, done, planned) == ("repair", 32, 33):
            raise marker

    with pytest.raises(_StopCheckpoint) as caught:
        pl.place(dataclasses.replace(
            _crowded_request(iterations=33), checkpoint=checkpoint,
        ))
    assert caught.value is marker


def test_each_restart_is_checked_and_second_restart_stop_keeps_identity():
    marker = _StopCheckpoint("second restart")
    seen: list[tuple[str, int, int]] = []

    def checkpoint(stage: str, done: int, planned: int) -> None:
        seen.append((stage, done, planned))
        if (stage, done, planned) == ("anneal", 0, 33) \
                and seen.count(("anneal", 0, 33)) == 2:
            raise marker

    with pytest.raises(_StopCheckpoint) as caught:
        pl.place(dataclasses.replace(
            _request(iterations=33, restarts=2), checkpoint=checkpoint,
        ))
    assert caught.value is marker
    assert seen == [
        ("anneal", 0, 33),
        ("anneal", 32, 33),
        ("anneal", 0, 33),
    ]
