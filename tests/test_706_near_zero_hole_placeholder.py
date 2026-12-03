"""Tests for task 706: 近零占位孔不是钻孔.

真实样本 PCB-A 的多只贴片封装把 PAD 的 hole 块写成
``holeType=ROUND, width=height=0.03937`` mil（1 µm）——不是钻头能打的孔，
而是编辑器留下的**占位记录**。旧 ``_pad_hole()`` 接受任意正数，于是这些
贴片被 :func:`pad_effective_layers` 读成贯穿全铜层的孔，两个消费者跟着错：

* ``pad_copper_overlap``（``pcb-pad-overlap``）把顶×底的贴片判成铜面重叠；
* ``component_distance``（``pcb-component-spacing``）把顶×底的器件对
  测成 0.0 mil。

本文件钉的是**语义**而不是告警条数：占位孔必须归一化为「无孔」，而真实孔
（含微孔 ``0.03938``、真实 ROUND、SLOT）一条都不许被吞。两个消费者各有
因果断言——同一个几何、只改 hole 块，结论必须翻转；所以把占位分支或真实孔
正例改坏，下面的用例会红。
"""

from __future__ import annotations

import pytest

from boardwise.core.geometry import (
    BoardGeometry,
    MULTI_LAYER_ID,
    ComponentPlacement,
    LayerInfo,
    StackupEntry,
)
from boardwise.core.measure import component_distance, pad_copper_overlap
from boardwise.parsers.epru import (
    FOOTPRINT_DOC_TYPE,
    Document,
    EpruRecord,
    ParseStats,
    _pad_hole,
    build_pads,
    pad_effective_layers,
    pad_templates,
)
from boardwise.rules.pcb.base import PcbReviewContext
from boardwise.rules.pcb.distance import ComponentSpacing
from boardwise.rules.pcb.overlap import PadOverlap

#: 占位记录的孔径（mil，= 1 µm）。样本原值，非本测试自造。
PLACEHOLDER_MIL = 0.03937

#: 两层板：顶层 1、底层 2。
COPPER = [1, 2]


# ---------------------------------------------------------------------------
# 合成记录：一个 FOOTPRINT 文档、一只焊盘
# ---------------------------------------------------------------------------


def _body(
    *,
    pad_id: str = "e1",
    num: str = "1",
    layer_id: int = 1,
    hole: dict | None = None,
    width: float = 100.0,
    height: float = 100.0,
    pad_type: str = "RECT",
    plated: bool = True,
) -> dict:
    """一条 ``PAD`` 记录的 body。``hole`` 为 ``None`` 表示这一脚没有 hole 块。"""
    body: dict = {
        "num": num,
        "layerId": layer_id,
        "centerX": 0.0,
        "centerY": 0.0,
        "padAngle": 0.0,
        "defaultPad": {"padType": pad_type, "width": width, "height": height},
        "plated": plated,
    }
    if hole is not None:
        body["hole"] = hole
    return body


def _placeholder(width: float = PLACEHOLDER_MIL, height: float = PLACEHOLDER_MIL) -> dict:
    return {"holeType": "ROUND", "width": width, "height": height}


def _templates(*bodies: dict):
    """把若干 PAD body 组成一个 FOOTPRINT 文档并读成模板。"""
    records = [
        EpruRecord(line_no=index + 1, type="PAD", id=body.get("num") or "e1", body=body)
        for index, body in enumerate(bodies)
    ]
    document = Document(
        doc_type=FOOTPRINT_DOC_TYPE,
        uuid="706-synthetic",
        edit_version="1",
        records=records,
    )
    return pad_templates(document)


def _board(pads, components=()) -> BoardGeometry:
    return BoardGeometry(
        layers={
            1: LayerInfo(1, "Top Layer", "TOP"),
            2: LayerInfo(2, "Bottom Layer", "BOTTOM"),
        },
        stackup=[
            StackupEntry(1, 1000, "外层铜厚", 1.378),
            StackupEntry(2, 9000, "外层铜厚", 1.378),
        ],
        pads=list(pads),
        components=list(components),
    )


def _placed(*, hole: dict | None, faces=(1,)) -> tuple[list[ComponentPlacement], list]:
    """同一只封装，按 ``faces`` 分别摆在对应面，返回 (placements, pads)。"""
    templates = _templates(_body(hole=hole))
    placements = [
        ComponentPlacement(
            id=f"c{index}",
            designator=f"R{index}",
            layer_id=face,
            footprint="fp706",
        )
        for index, face in enumerate(faces, start=1)
    ]
    pads = build_pads(placements, {"fp706": templates}, {}, {}, ParseStats(), COPPER)
    return placements, pads


# ---------------------------------------------------------------------------
# 1. `_pad_hole()` 的输入归一化
# ---------------------------------------------------------------------------


def test_no_hole_block_is_still_no_hole():
    """旧行为不变：没有 hole 块、hole 不是对象 → 无孔。"""
    assert _pad_hole({}) == (None, None, None, "")
    assert _pad_hole({"hole": None}) == (None, None, None, "")
    assert _pad_hole({"hole": []}) == (None, None, None, "")
    assert _pad_hole({"hole": "ROUND"}) == (None, None, None, "")


def test_non_positive_width_is_still_no_hole():
    """旧行为不变：零宽、负宽孔 → 无孔（不是新分支做的）。"""
    assert _pad_hole({"hole": {"holeType": "ROUND", "width": 0.0, "height": 0.0}}) == (
        None,
        None,
        None,
        "",
    )
    assert _pad_hole({"hole": {"holeType": "ROUND", "width": -3.0, "height": 4.0}}) == (
        None,
        None,
        None,
        "",
    )


def test_near_zero_round_placeholder_is_not_a_drill():
    """样本原值：``ROUND`` + 0.03937 / 0.03937 → 占位记录，不是孔。

    注意 ``plated`` 不在 ``_pad_hole()`` 的返回值里——它由
    :func:`_plated_flag` 单独读，占位分支不许碰它（见下一条）。
    """
    assert _pad_hole({"hole": _placeholder()}) == (None, None, None, "")


@pytest.mark.parametrize("delta", [-5e-7, 0.0, 5e-7])
def test_placeholder_tolerates_float_noise(delta):
    """``±5e-7`` 是 1e-6 容差的一半：容差内的浮点噪声按占位读。"""
    """容差内（±1e-6 mil 的一半）仍按占位读——样本写的是浮点，不是整数。"""
    width = PLACEHOLDER_MIL + delta
    assert _pad_hole({"hole": _placeholder(width=width, height=width)}) == (None, None, None, "")


def test_0_03938_is_a_real_micro_hole_and_is_not_swallowed():
    """比占位大一档（0.03938 mil，差 1e-5）仍是真孔：不许被容差扩成占位。"""
    hole = _placeholder(width=0.03938, height=0.03938)
    assert _pad_hole({"hole": hole}) == (0.03938, 0.03938, 0.03938, "ROUND")


def test_a_round_hole_with_a_different_height_is_not_a_placeholder():
    """一边是 0.03937、另一边不是：两个 extent 不一致，不是那条占位记录。"""
    hole = _placeholder(width=PLACEHOLDER_MIL, height=40.0)
    assert _pad_hole({"hole": hole}) == (PLACEHOLDER_MIL, PLACEHOLDER_MIL, 40.0, "ROUND")


def test_a_slot_with_the_placeholder_extents_is_not_swallowed():
    """``SLOT`` 不在本批合同里：同尺寸的 SLOT 照旧读成槽（diameter 为 None）。"""
    hole = {"holeType": "SLOT", "width": PLACEHOLDER_MIL, "height": PLACEHOLDER_MIL}
    assert _pad_hole({"hole": hole}) == (None, PLACEHOLDER_MIL, PLACEHOLDER_MIL, "SLOT")


def test_a_real_round_hole_is_unchanged():
    """真实 ROUND 孔一个字都不变（162b 的读法）。"""
    hole = {"holeType": "ROUND", "width": 40.0, "height": 40.0}
    assert _pad_hole({"hole": hole}) == (40.0, 40.0, 40.0, "ROUND")


def test_a_real_slot_is_unchanged():
    """真实 SLOT 一个字都不变。"""
    hole = {"holeType": "SLOT", "width": 78.544, "height": 74.804}
    assert _pad_hole({"hole": hole}) == (None, 78.544, 74.804, "SLOT")


def test_the_untyped_hole_keeps_its_old_reading():
    """没有 ``holeType`` 的孔不是 ``ROUND``：合同只收 ROUND，这里照旧读。"""
    hole = {"width": PLACEHOLDER_MIL, "height": PLACEHOLDER_MIL}
    assert _pad_hole({"hole": hole}) == (PLACEHOLDER_MIL, PLACEHOLDER_MIL, PLACEHOLDER_MIL, "")


def test_placeholder_keeps_the_plated_flag_verbatim():
    """占位归一化只动 hole 字段：``plated`` 原值保留，NPTH 的读法不变。"""
    for plated in (True, False, None):
        (template,) = _templates(_body(hole=_placeholder(), plated=plated))
        assert template.plated is plated
        assert template.has_hole is False
        assert template.hole_width is None and template.hole_height is None
        assert template.hole_diameter is None and template.hole_type == ""


# ---------------------------------------------------------------------------
# 2. 层读法：占位贴片跟随 placement，真实孔仍跨铜层
# ---------------------------------------------------------------------------


def test_placeholder_pad_follows_its_placement_face():
    """``build_pads()`` 集成：placement 在 1 / 2 → 有效层 ``[1]`` / ``[2]``。"""
    top = pad_effective_layers(
        _templates(_body(hole=_placeholder()))[0],
        ComponentPlacement(id="c1", designator="R1", layer_id=1),
        COPPER,
    )
    bottom = pad_effective_layers(
        _templates(_body(hole=_placeholder()))[0],
        ComponentPlacement(id="c2", designator="R2", layer_id=2),
        COPPER,
    )
    assert top == [1]
    assert bottom == [2]


def test_built_placeholder_pads_are_smd_and_follow_the_face():
    placements, pads = _placed(hole=_placeholder(), faces=(1, 2))
    assert [pad.effective_layer_ids for pad in pads] == [[1], [2]]
    assert all(pad.is_smd for pad in pads), "占位孔必须读成贴片，不是贯穿孔"
    assert [pad.hole_type for pad in pads] == ["", ""]


def test_built_real_holes_still_span_every_copper_layer():
    """真实孔正例：两脚都不许跟着 face 收窄，仍得完整 copper set。"""
    placements, pads = _placed(
        hole={"holeType": "ROUND", "width": 40.0, "height": 40.0}, faces=(1, 2)
    )
    assert [pad.effective_layer_ids for pad in pads] == [COPPER, COPPER]
    assert all(pad.has_hole for pad in pads)


def test_a_multilayer_pad_without_a_hole_is_still_a_barrel():
    """``MULTI_LAYER_ID`` 那一支没被本批碰：无孔的多层焊盘仍跨铜层。"""
    template = _templates(_body(layer_id=MULTI_LAYER_ID, hole=None))[0]
    assert template.has_hole is False
    assert pad_effective_layers(template, ComponentPlacement(id="c1", layer_id=1), COPPER) == COPPER


# ---------------------------------------------------------------------------
# 3. 消费者一：`pad_copper_overlap` / `pcb-pad-overlap`
# ---------------------------------------------------------------------------


def _overlap(placements, pads) -> tuple[bool, list]:
    board = _board(pads, placements)
    return pad_copper_overlap(board, pads[0], pads[1]), PadOverlap().check(
        PcbReviewContext(board=board, board_title="PCB1")
    )


def test_cross_layer_placeholder_pads_do_not_overlap():
    """顶×底同坐标的贴片即使平面投影相交，也不共享铜层 → 不重叠、不报 ERROR。"""
    placements, pads = _placed(hole=_placeholder(), faces=(1, 2))
    assert pads[0].x == pads[1].x and pads[0].y == pads[1].y, "本用例要证明的是层判据，不是几何分离"
    overlaps, findings = _overlap(placements, pads)
    assert overlaps is False
    assert findings == []


def test_cross_layer_real_holes_still_overlap():
    """同一个几何、只把 hole 换成真孔：两个贯穿孔必然重叠 → ERROR 照报。"""
    placements, pads = _placed(
        hole={"holeType": "ROUND", "width": 40.0, "height": 40.0}, faces=(1, 2)
    )
    overlaps, findings = _overlap(placements, pads)
    assert overlaps is True
    assert len(findings) == 1
    assert findings[0].rule_id == "pcb-pad-overlap"
    assert findings[0].severity == "ERROR"


def test_same_face_placeholder_pads_still_overlap():
    """占位归一化不是「贴片不重叠」：同面两只贴片照样被判重叠。"""
    placements, pads = _placed(hole=_placeholder(), faces=(1, 1))
    overlaps, findings = _overlap(placements, pads)
    assert overlaps is True
    assert len(findings) == 1


# ---------------------------------------------------------------------------
# 4. 消费者二：`component_distance` / `pcb-component-spacing`
# ---------------------------------------------------------------------------


def test_cross_layer_placeholder_components_are_unmeasurable():
    """顶×底的器件对不可测（跨层），不是 0.0 mil 的「贴着」。"""
    placements, pads = _placed(hole=_placeholder(), faces=(1, 2))
    board = _board(pads, placements)
    assert component_distance(board, "R1", "R2") is None
    assert ComponentSpacing().check(PcbReviewContext(board=board, board_title="PCB1")) == []


def test_cross_layer_real_holes_are_measurable_and_reported():
    """同一个几何、换成真孔：贯穿孔跨层可比 → 0.0 mil，WARN 照报。"""
    placements, pads = _placed(
        hole={"holeType": "ROUND", "width": 40.0, "height": 40.0}, faces=(1, 2)
    )
    board = _board(pads, placements)
    distance = component_distance(board, "R1", "R2")
    assert distance is not None
    assert distance.edge_distance == 0.0
    findings = ComponentSpacing().check(PcbReviewContext(board=board, board_title="PCB1"))
    assert len(findings) == 1
    assert findings[0].rule_id == "pcb-component-spacing"
    assert findings[0].target.component_ref == "R1"
    assert findings[0].target.counterpart_ref == "R2"


def test_same_face_placeholder_components_are_still_measured():
    """同面贴片对仍可测——占位归一化不许把贴片对整体删出扫描。"""
    placements, pads = _placed(hole=_placeholder(), faces=(1, 1))
    board = _board(pads, placements)
    distance = component_distance(board, "R1", "R2")
    assert distance is not None
    assert distance.edge_distance == 0.0
    assert len(ComponentSpacing().check(PcbReviewContext(board=board, board_title="PCB1"))) == 1
