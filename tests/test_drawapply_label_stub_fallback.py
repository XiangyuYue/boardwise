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
    # AA3-NATIVE: native 标签打印的是导线 Name 属性行（label.bbox 或 543H-2 重落座框），
    # 不是中点行；同一 label_boxes 硬闸改对真实打印框衡量（所有断言原样保留）。
    native_row, _ = drawapply._native_stub_row(
        label, list(stub), list(label_boxes), PAGE_BOX, built.wires,
    )
    row = tuple(native_row) if native_row is not None else tuple(label.bbox)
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


def _preferred_with_phantom_midpoint_overlap(text_mode: str = "native"):
    """首选水平候选的中点行撞 label_boxes（导体与 label.bbox 均干净）的场景。"""
    label = LayoutLabel(
        net="NATROW", text="NATROW", x=300.0, y=300.0,
        bbox=(335.0, 265.0, 380.0, 274.5), stub="auto",
        row_model="centered", text_mode=text_mode, part_id="",
    )
    target = drawapply._label_stub_candidates(label)[0]
    assert target.points[0][1] == target.points[1][1]  # 首选是水平直桩
    mr = drawapply._stub_name_row(target, label.net, "centered")
    tip_x = target.points[1][0]
    left_edge = max(tip_x + 3.0, mr[0] + 2.0)
    rb = (left_edge, mr[1] + 1.5, mr[2] - 2.0, mr[3] - 1.5)
    label_boxes = [("RESERVED", rb)]
    # 前置事实：中点行确实被 label_boxes 压住，但首选导体不穿该框，label.bbox 也不撞。
    assert drawapply._row_clearance(mr, label_boxes, "centered")[0] < 0.0
    assert drawapply._run_through_ink(target.points, label_boxes) is None
    assert drawapply._row_clearance(label.bbox, label_boxes, "centered")[0] >= 0.0
    return label, target, label_boxes


def test_native_label_candidates_are_judged_by_real_printed_row_not_midpoint():
    label, target, label_boxes = _preferred_with_phantom_midpoint_overlap("native")
    built = drawapply._Built()

    stub, blockers = drawapply._place_label_stub(
        label, built, {}, (), label_boxes, PAGE_BOX,
    )

    assert stub is not None, blockers
    # 旧中点行口径会因假中点行压 RESERVED 淘汰首选；真实打印框为 label.bbox，干净可用。
    assert stub == target.points
    _assert_clean_segments(stub, label, built, bodies={}, pins=())
    row, _note = drawapply._native_stub_row(
        label, list(stub), list(label_boxes), PAGE_BOX, built.wires,
    )
    expected_box = tuple(label.bbox) if row is None else tuple(row)
    assert expected_box == tuple(label.bbox)
    assert len(built.label_stub_rows) == 1
    assert built.label_stub_rows[0][1] == expected_box
    assert drawapply._row_clearance(expected_box, label_boxes, "centered")[0] >= 0.0


def test_native_hidden_label_ignores_phantom_name_row_overlap():
    label, target, label_boxes = _preferred_with_phantom_midpoint_overlap("native-hidden")
    assert drawapply._label_is_hidden(label)
    built = drawapply._Built()

    stub, blockers = drawapply._place_label_stub(
        label, built, {}, (), label_boxes, PAGE_BOX,
    )

    assert stub is not None, blockers
    assert stub == target.points
    _assert_clean_segments(stub, label, built, bodies={}, pins=())
    # 隐藏行根本不打印：take 不往 label_stub_rows / name_carriers 写任何假名行。
    assert built.label_stub_rows == []
    assert built.name_carriers == []


def test_non_native_label_choice_unchanged():
    label = LayoutLabel(
        net="SIG", text="SIG", x=300.0, y=300.0,
        bbox=(320.0, 296.0, 345.0, 305.5), stub="auto",
        text_mode="", part_id="U1",
    )
    built = drawapply._Built()
    built.wires.append(drawapply.PlanDrawWire(
        net="FOREIGN", points=[(360.0, 290.0), (360.0, 330.0)],
    ))
    built.label_owner["U1"] = [("the drawn body of U1", (250.0, 270.0, 290.0, 330.0))]
    built.label_stub_rows.append(
        ("the horizontal name row of stub X of OTHER", (320.0, 330.0, 360.0, 340.0))
    )
    bodies = {"U1": (250.0, 270.0, 290.0, 330.0)}
    label_boxes = [("the layout label box of net OTHER", (320.0, 315.0, 350.0, 324.5))]

    stub, blockers = drawapply._place_label_stub(
        label, built, bodies, (), label_boxes, PAGE_BOX,
    )

    # 改代码前实测固定基准（逐字节相等）。
    assert stub == ((300.0, 300.0), (310.0, 300.0))
    assert len(blockers) > 0
    assert built.label_stub_rows == [
        ("the horizontal name row of stub X of OTHER", (320.0, 330.0, 360.0, 340.0)),
        ("the horizontal name row of the right 10 stub of SIG", (305.0, 300.0, 317.31659336823736, 310.0)),
    ]
    assert built.name_carriers == [
        ("SIG", "stub[0]", (305.0, 300.0, 317.31659336823736, 310.0)),
    ]
    assert built.notes == []


def test_native_stub_fallback_never_prints_on_foreign_wire_or_body():
    # 场景 A（DEV-03 BZ_EN 几何缩小模型）：导体干净但竖桩重落座全部 _native_stub_row 抛错，
    # 只剩真实打印框（label.bbox）合法的短桩可落。
    label_a = _narrow_gap_label("straight")
    built_a, bodies_a, pins_a = _narrow_gap_scene()
    label_boxes_a = [("FAR_INK", (400.0, 600.0, 450.0, 615.0))]
    stub_a, blockers_a = drawapply._place_label_stub(
        label_a, built_a, bodies_a, pins_a, label_boxes_a, PAGE_BOX,
    )
    assert stub_a is not None, blockers_a
    _assert_clean_segments(stub_a, label_a, built_a, bodies_a, pins_a)
    row_ink_a = list(label_boxes_a) + [
        (f"the drawn body of {pid}", body)
        for pid, body in bodies_a.items()
    ]
    try:
        nr_a, _ = drawapply._native_stub_row(
            label_a, list(stub_a), row_ink_a, PAGE_BOX, built_a.wires,
        )
    except drawapply.DrawPlanError as exc:
        raise AssertionError(f"chosen stub has no legal native row: {exc}") from exc
    box_a = tuple(label_a.bbox) if nr_a is None else tuple(nr_a)
    assert built_a.label_stub_rows[-1][1] == box_a
    assert drawapply._row_clearance(box_a, label_boxes_a, "centered")[0] >= 0.0
    assert drawapply._row_cut(box_a, label_a.net, built_a.wires) is None
    for pid, body in bodies_a.items():
        assert not (
            min(box_a[2], body[2]) - max(box_a[0], body[0]) > 0.0
            and min(box_a[3], body[3]) - max(box_a[1], body[1]) > 0.0
        ), pid
    # 与 module_plan 后补短桩导线后再算 543H-2 的结果完全一致。
    wires_after_a = list(built_a.wires) + [
        drawapply.PlanDrawWire(net=label_a.net, points=list(stub_a), purpose="name stub")
    ]
    nr_after_a, _ = drawapply._native_stub_row(
        label_a, list(stub_a), row_ink_a, PAGE_BOX, wires_after_a,
    )
    assert nr_after_a == (None if nr_a is None else tuple(nr_a))

    # 场景 B：label.bbox 本身压在 label_boxes 里，native 真实框仍必须过 label_boxes 硬闸。
    label_b = LayoutLabel(
        net="NB", text="NB", x=400.0, y=300.0,
        bbox=(380.0, 260.0, 420.0, 269.5), stub="auto",
        row_model="centered", text_mode="native", part_id="",
    )
    built_b = drawapply._Built()
    label_boxes_b = [("RES_B", (370.0, 252.0, 430.0, 278.0))]
    assert drawapply._row_clearance(label_b.bbox, label_boxes_b, "centered")[0] < 0.0

    stub_b, blockers_b = drawapply._place_label_stub(
        label_b, built_b, {}, (), label_boxes_b, PAGE_BOX,
    )
    assert stub_b is not None, blockers_b
    _assert_clean_segments(stub_b, label_b, built_b, bodies={}, pins=())
    nr_b, _ = drawapply._native_stub_row(
        label_b, list(stub_b), list(label_boxes_b), PAGE_BOX, built_b.wires,
    )
    assert nr_b is not None
    box_b = tuple(float(v) for v in nr_b)
    assert built_b.label_stub_rows[-1][1] == box_b
    assert drawapply._row_clearance(box_b, label_boxes_b, "centered")[0] >= 0.0
    assert drawapply._row_cut(box_b, label_b.net, built_b.wires) is None
    assert drawapply._run_through_ink(stub_b, label_boxes_b) is None



def test_straight_fallback_respects_explicit_stub_min_floor():
    label = _narrow_gap_label("straight")
    label.stub_min = 40.0
    built, bodies, pins = _narrow_gap_scene()

    stub, blockers = drawapply._place_label_stub(
        label, built, bodies, pins, (), PAGE_BOX,
    )

    assert stub is None, f"expected refusal under explicit stub_min=40, got {stub!r}"
    assert blockers, "expected non-empty blockers when explicit stub_min rejects fallback"
    assert label.stub == "straight"
    assert label.stub_min == 40.0


def test_straight_fallback_without_stub_min_allows_short_rung():
    label = _narrow_gap_label("straight")
    assert label.stub_min == 0.0
    built, bodies, pins = _narrow_gap_scene()

    stub, blockers = drawapply._place_label_stub(
        label, built, bodies, pins, (), PAGE_BOX,
    )

    assert stub is not None, blockers
    total_len = sum(
        math.dist(a, b) for a, b in zip(stub, stub[1:])
    )
    assert total_len < 40.0, f"expected short fallback rung < 40, got {total_len}"
    assert label.stub_min == 0.0
