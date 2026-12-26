"""AA2-LABEL：stub='straight' 全败时的 auto 短档/弯折回退与 blocker 区间起止打印。

只测 `drawapply._place_label_stub` 现有受守卫契约：
* 原 straight 阶梯有 `clear` 候选时输出逐字节不变；
* 原 straight 阶梯全败时退到既有 `auto` 阶梯（短档 + 弯折），不放宽任何导体/页框/文字硬闸；
* 真四向封死仍 `(None, blockers)` 拒画；blocker 打印真实线段起点与终点。
"""

from __future__ import annotations

import math
from types import SimpleNamespace

from boardwise.core.layoutplan import LayoutLabel
from boardwise.engines import drawapply


PAGE_BOX = (0.0, 0.0, 1170.0, 825.0)


def _narrow_gap_label(stub: str = "straight") -> LayoutLabel:
    """DEV-03 形状的通用缩小模型：锚点 (205,500)，左 9.5 为外件本体右界。"""
    return LayoutLabel(
        net="LBL",
        text="LBL",
        x=205.0,
        y=500.0,
        bbox=(185.5, 429.5, 224.5, 438.5),
        stub=stub,
        row_model="centered",
        text_mode="native",
    )


def _narrow_gap_scene():
    built = drawapply._Built()
    built.wires.append(drawapply.PlanDrawWire(
        net="OTHER_RIGHT", points=[(220.0, 490.0), (220.0, 525.0)],
    ))
    built.wires.append(drawapply.PlanDrawWire(
        net="OTHER_UP", points=[(205.0, 540.0), (235.0, 540.0)],
    ))
    built.wires.append(drawapply.PlanDrawWire(
        net="OTHER_DOWN", points=[(205.0, 440.0), (205.0, 470.0)],
    ))
    bodies = {"OTHER": (134.5, 459.5, 195.5, 550.5)}
    # 非起点他网引脚放在上方 5 单位处：贴住 up 短路径但不压选中的短桩。
    pins = [("FOREIGN", "3", (205.0, 505.0))]
    return built, bodies, pins


def _name_row_of(points, net: str = "LBL", row_model: str = "centered"):
    run = drawapply._StubRun(
        points=tuple(points), side=(1.0, 0.0), shape="probe", family="probe",
    )
    return drawapply._stub_name_row(run, net, row_model)


def _assert_clean_segments(stub, label, built, bodies, pins):
    assert stub is not None and len(stub) >= 2
    for head, tail in zip(stub, stub[1:]):
        assert drawapply._label_stub_blocked(
            label, head, tail, built, bodies, pins
        ) is None
    # 显式再核一次与每条别网导线零相交（不靠单一 helper 自证）。
    for wire in built.wires:
        if wire.net == label.net:
            continue
        for head, tail in zip(stub, stub[1:]):
            for a, b in zip(wire.points, wire.points[1:]):
                assert drawapply._segment_crossing(head, tail, a, b) is None


def test_straight_label_falls_back_to_short_rung_in_narrow_gap():
    label = _narrow_gap_label("straight")
    built, bodies, pins = _narrow_gap_scene()
    # 前置事实：该模型在原 straight 阶梯下确实全败（40/50/... 档全被挡）。
    straight_rungs = drawapply.LABEL_STUB_LENGTHS_STRAIGHT
    assert min(straight_rungs) >= 40.0

    stub, blockers = drawapply._place_label_stub(
        label, built, bodies, pins, (), PAGE_BOX,
    )

    assert stub is not None, blockers
    assert stub[0] == (205.0, 500.0)
    # 命中的是长度 <40 的短直段（或短弯折），不是 >=40 的 straight 档。
    total_len = sum(
        math.dist(a, b) for a, b in zip(stub, stub[1:])
    )
    assert len(stub) > 2 or math.dist(stub[0], stub[-1]) < 40.0
    assert total_len > 0.0
    assert stub == ((205.0, 500.0), (215.0, 500.0))
    _assert_clean_segments(stub, label, built, bodies, pins)
    # 不修改入参 label 自身的 stub 声明。
    assert label.stub == "straight"
    # 写入账本的仍是正常 name carrier / row，不伪造通过外的特殊状态。
    assert len(built.label_stub_rows) == 1
    assert len(built.name_carriers) == 1
    assert built.notes == []

    # 兼容非 dataclass 的 SimpleNamespace 入参，且同样不改写它的 stub 属性。
    ns = SimpleNamespace(
        net="LBL", text="LBL", x=205.0, y=500.0,
        bbox=(185.5, 429.5, 224.5, 438.5),
        stub="straight", stub_min=0.0, row_model="centered",
        text_mode="native", part_id="",
    )
    built_ns, bodies_ns, pins_ns = _narrow_gap_scene()
    stub_ns, blockers_ns = drawapply._place_label_stub(
        ns, built_ns, bodies_ns, pins_ns, (), PAGE_BOX,
    )
    assert stub_ns == stub, blockers_ns
    assert ns.stub == "straight"


def test_free_straight_label_result_is_byte_identical_to_before():
    label = LayoutLabel(
        net="SIG", text="SIG", x=300.0, y=300.0,
        bbox=(300.0, 310.0, 320.0, 319.5), stub="straight",
    )
    built = drawapply._Built()
    stub, blockers = drawapply._place_label_stub(label, built, {}, (), (), None)

    # 改前基线逐字节实测值：straight 首选水平名行桩 right 40，blockers 为空。
    assert stub == ((300.0, 300.0), (340.0, 300.0))
    assert blockers == []
    assert built.label_stub_rows == [(
        "the horizontal name row of the right 40 stub of SIG",
        (320.0, 300.0, 332.31659336823736, 310.0),
    )]
    assert built.name_carriers == [
        ("SIG", "stub[0]", (320.0, 300.0, 332.31659336823736, 310.0)),
    ]
    assert built.notes == []


def test_truly_walled_straight_label_still_refuses_without_crossing():
    """四向距锚点 2 单位的他网短铜皮封死所有首段（含 5/10 短档与全部弯折首段）。"""
    label = LayoutLabel(
        net="WALL", text="WALL", x=205.0, y=500.0,
        bbox=(185.0, 495.0, 204.0, 504.5),
        stub="straight", row_model="centered",
    )
    built = drawapply._Built()
    for points in (
        [(203.0, 500.0), (202.0, 500.0)],
        [(207.0, 500.0), (208.0, 500.0)],
        [(205.0, 502.0), (205.0, 503.0)],
        [(205.0, 498.0), (205.0, 497.0)],
    ):
        built.wires.append(drawapply.PlanDrawWire(net="FENCE", points=points))

    # 前置事实：所有候选首段在改前 ruler 下确实全被挡（shortest straight = 5、step >= 5 都跨过距离 2）。
    straight_cands = drawapply._label_stub_candidates(label)
    assert straight_cands
    for run in straight_cands:
        head, tail = run.points[0], run.points[1]
        assert drawapply._label_stub_blocked(
            label, head, tail, built, {}, ()
        ) is not None

    stub, blockers = drawapply._place_label_stub(label, built, {}, (), (), None)

    assert stub is None
    assert blockers
    assert all(": " in line for line in blockers)
    assert all("FENCE" in line for line in blockers)
    assert built.wires and all(w.net == "FENCE" for w in built.wires)


def test_blocker_pairs_print_true_segment_start_and_end():
    label = LayoutLabel(
        net="R40", text="R40", x=205.0, y=500.0,
        bbox=(215.0, 495.0, 235.0, 504.5), stub="straight",
    )
    built = drawapply._Built()
    built.wires.append(drawapply.PlanDrawWire(
        net="V220", points=[(220.0, 490.0), (220.0, 525.0)],
    ))
    stub, blockers = drawapply._place_label_stub(label, built, {}, (), (), None)

    assert stub is not None, blockers
    right_lines = [line for line in blockers if line.startswith("right 40 ")]
    assert len(right_lines) == 1, blockers
    line = right_lines[0]
    expected_pair = drawapply._point_pair((205.0, 500.0), (245.0, 500.0))
    typo_pair = drawapply._point_pair((245.0, 500.0), (245.0, 500.0))
    assert expected_pair in line, blockers
    assert typo_pair not in line, blockers

    # 弯折族 blocker 同样打真实起点 run.points[0] 与终点 far（不再起点=终点）。
    bend_lines = [ln for ln in blockers if ln.startswith("up 5 then right 40 ")]
    assert len(bend_lines) == 1, blockers
    assert drawapply._point_pair((205.0, 500.0), (245.0, 505.0)) in bend_lines[0]

    # 每一条 blocker 的括号区间都必须是起点 != 终点的真区间。
    for item in blockers:
        interval = item.split(" (")[1].split("):")[0]
        start_txt, end_txt = interval.split("-", 1)
        assert start_txt != end_txt, item


def test_fallback_respects_label_boxes_hard_gate():
    """回退候选同样过 label_boxes 的 name-row 重叠硬闸与导体穿墨硬闸。"""
    # right 10 短桩的实测 name row：把它作为别人的保留框传入。
    reserved_box = (210.0, 495.0, 222.7169005235602, 505.0)
    label_boxes = [("RESERVED", reserved_box)]

    label = _narrow_gap_label("straight")
    built, bodies, pins = _narrow_gap_scene()
    stub, blockers = drawapply._place_label_stub(
        label, built, bodies, pins, label_boxes, PAGE_BOX,
    )

    assert stub is not None, blockers
    _assert_clean_segments(stub, label, built, bodies, pins)
    row = _name_row_of(stub)
    assert row is not None
    hard_gap, why = drawapply._row_clearance(row, label_boxes, "centered")
    assert hard_gap >= 0.0, (hard_gap, why, blockers)
    assert drawapply._run_through_ink(stub, label_boxes) is None

    # 把回退可打印区域整片划入别人保留框：绝不退回压框候选，如实拒画。
    sealed = [("ALL_LOCAL_INK", (150.0, 420.0, 260.0, 545.0))]
    built2, bodies2, pins2 = _narrow_gap_scene()
    stub2, blockers2 = drawapply._place_label_stub(
        _narrow_gap_label("straight"), built2, bodies2, pins2, sealed, PAGE_BOX,
    )
    assert stub2 is None
    assert blockers2
