"""653：圆/圆弧板框——**读得出来**的框，与**没读出来**的框，是两件事。

现场报告（岳 2026-11-29）：ROBOT ctrl FOC 的板框是一个 R=23 mm 的圆，编辑器把它
写成**一条** ``BOARD_OUTLINE`` 记录（``path: ["CIRCLE", 0, 0.3928, 905.5118]``，
905.5118 mil = 23 mm）。``CIRCLE`` 记录的点表只有**圆心**一点，于是 ``parse_epro2``
产出 1 个点、``closed=False``：圆板既量不出 ``board area``，出板框检查也没跑，
报告还说「板框未闭环」——把**读不出**说成了**没闭环**。两段半圆 ``ARC`` 缝出来的
整圆同病：每段点表只有起止两点，缝出的是直径。

本文件钉三件事（走真实读盘与真实规则，无真机、无 daemon）：

* **展开环优先**：``BOARD_OUTLINE`` 记录自身点表少于 3 点时，``_ring_points`` 的
  展开环顶替它（单记录与多记录缝合都走这条）；自身点表 ≥3 的记录一字节不变；
* **圆板量得出**：ROBOT 夹具的轮廓 ≥100 点、``closed=True``、包围盒直径 46 mm、
  多边形面积 ≈ π·23²（±1%），出板框检查**真的跑了**（49 个器件逐个量过）；
* **措辞分档**：0/1 点报「轮廓读取失败」（工具问题），真实开放折线仍报「未闭环」
  （板子问题）——负例不退化。
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from boardwise.engines.pcbreview import _board_entry, outline_read_failed_note
from boardwise.parsers.epru import parse_epro2, parse_epru_text
from boardwise.rules.pcb.base import PcbReviewContext
from boardwise.rules.pcb.distance import (
    MIN_OUTLINE_CORNERS,
    BoardOffEdge,
    _measurable_designators,
)

FIXTURE = Path(__file__).with_name("fixtures") / "ProPrj_ROBOT ctrl FOC_2026-09-16.epro2"

#: The fixture's own radius, in mils (23 mm), read off the record.
R_MIL = 905.5118
MIL_MM = 0.0254
#: 0.1 mm of slack on the 46 mm diameter, as the task book asks for.
DIAMETER_SLACK_MM = 0.1


# ---------------------------------------------------------------------------
# synthetic documents, as .epru text
# ---------------------------------------------------------------------------


def _line(type_: str, id_: str, body: dict) -> str:
    envelope = json.dumps({"type": type_, "ticket": 1, "id": id_}, separators=(",", ":"))
    return envelope + "||" + json.dumps(body, separators=(",", ":")) + "|"


def _text(paths: list) -> str:
    """A PCB document whose only content is one ``BOARD_OUTLINE`` per path."""
    lines = [
        _line("DOCHEAD", "h_pcb", {"docType": "PCB", "uuid": "pcb1", "editVersion": "3.2.186"}),
        _line("LAYER", '["LAYER",1]', {"layerName": "Top Layer", "layerType": "TOP"}),
        _line("LAYER", '["LAYER",2]', {"layerName": "Bottom Layer", "layerType": "BOTTOM"}),
    ]
    for index, path in enumerate(paths):
        lines.append(
            _line(
                "POLY",
                f"outline{index}",
                {"polyType": "BOARD_OUTLINE", "layerId": 11, "netName": "", "path": path},
            )
        )
    return "\n".join(lines)


def _outline_note(board) -> str:
    entry = _board_entry(
        title="B", board=board, board_uuid="", checks_run=[], finding_indexes=[]
    )
    return entry.get("outlineNote", "")


def _polygon_area_mm2(points) -> float:
    twice = 0.0
    for index, point in enumerate(points):
        following = points[(index + 1) % len(points)]
        twice += point.x * following.y - following.x * point.y
    return abs(twice) / 2.0 * MIL_MM * MIL_MM


# ---------------------------------------------------------------------------
# 1. the field shape: a single CIRCLE record is a frame
# ---------------------------------------------------------------------------


def test_the_robot_circle_frame_reads_as_a_ring():
    """ROBOT 夹具：一条 ``CIRCLE`` 记录 → 120 点的闭环，直径 46 mm。

    修前这里是 1 个点、``closed=False``；修后 ``_ring_points`` 的展开环顶替了
    一个只有圆心的点表，这才是编辑器画出来的那个圆。
    """
    board = parse_epro2(FIXTURE)
    outline = board.outline
    assert outline is not None
    assert len(outline.points) >= 100, len(outline.points)
    assert outline.closed is True
    assert outline.segments == 1
    assert board.outline_fragments == 0
    bbox = outline.bbox
    diameter_mm = 2 * R_MIL * MIL_MM
    assert diameter_mm == pytest.approx(46.0, abs=1e-6)
    assert bbox.width * MIL_MM == pytest.approx(diameter_mm, abs=DIAMETER_SLACK_MM)
    assert bbox.height * MIL_MM == pytest.approx(diameter_mm, abs=DIAMETER_SLACK_MM)


def test_the_robot_circle_area_is_measurable():
    """``board area`` 量得出来：多边形面积 ≈ π·23²（±1%），不是 UNMEASURABLE。

    面积走的是现有多边形口径（鞋带公式，mil² → mm²），与 ``outline.bbox`` 的
    宽高都是**读数**，不是为圆特设的公式；120 边的内接多边形比真圆少 0.05%，
    落在 1% 容差里。
    """
    board = parse_epro2(FIXTURE)
    area = _polygon_area_mm2(board.outline.points)
    circle = math.pi * 23.0 * 23.0
    assert area == pytest.approx(circle, rel=0.01), (area, circle)
    assert area == pytest.approx(1661.9, abs=6.0), area
    # `board area` 在报告里走的是 `outline.bbox` 的宽×高（rules/pcb/foc.py），
    # 圆板读出的是它的**外接方框** 46×46 mm²，不是 πR²——1 点时它是 (0,0)，
    # 那正是修前 UNMEASURABLE 的来源。两条读数都钉住，免得把「外接方框」当成面积。
    bbox = board.outline.bbox
    assert bbox.width > 0.0 and bbox.height > 0.0
    assert bbox.width * bbox.height * MIL_MM * MIL_MM == pytest.approx(
        46.0 * 46.0, rel=0.01
    )


def test_the_report_does_not_cry_about_the_circle_frame():
    """报告不再误报：既不说「未闭环」，也不说「读取失败」/「未运行」。"""
    note = _outline_note(parse_epro2(FIXTURE))
    assert "未闭环" not in note, note
    assert "读取失败" not in note, note
    assert "未运行" not in note, note


def test_the_off_board_check_really_runs_on_the_circle_frame():
    """出板框检查**真的跑了**：门（≥3 角点且闭环）通过，49 个器件逐个量过。

    「没跑」与「全过」在报告上必须分得开（bug98 立的规矩），所以这里不是断言
    「没有 finding」——那是沉默；断言的是规则的量尺按板的整环走了一遍，
    拿得到器件清单、且清单非空。
    """
    board = parse_epro2(FIXTURE)
    outline = board.outline
    assert len(outline.points) >= MIN_OUTLINE_CORNERS
    assert outline.closed is True
    rule = BoardOffEdge()
    designators = _measurable_designators(board)
    assert designators, "no part was measurable — the check would be a silent skip"
    assert rule._outside_outline(board, designators) == []
    assert rule.check(PcbReviewContext(board=board)) == []


# ---------------------------------------------------------------------------
# 2. a whole circle written as two half ARC records
# ---------------------------------------------------------------------------


def test_two_half_arcs_weld_into_one_circle():
    """整圆 = 两段半圆 ``ARC``：自身点表 2 点，展开环各 61 点，缝成 120 点闭环。

    修前两段各以自己的两点评判：链缝出来是一条直径（退化环），`_is_board_shaped_ring`
    拒收、轮廓为 None。展开环顶替之后，焊缝在半径两端逐字相等，缝出一个真圆。
    """
    half_a = [R_MIL, 0.0, "ARC", 180.0, -R_MIL, 0.0]
    half_b = [-R_MIL, 0.0, "ARC", 180.0, R_MIL, 0.0]
    board = parse_epru_text(_text([half_a, half_b]))
    outline = board.outline
    assert outline is not None
    assert outline.closed is True
    assert outline.stitched is True
    assert outline.segments == 2
    assert board.outline_fragments == 0
    assert len(outline.points) >= 100, len(outline.points)
    area = _polygon_area_mm2(outline.points)
    assert area == pytest.approx(math.pi * 23.0 * 23.0, rel=0.01), area
    bbox = outline.bbox
    assert bbox.width * MIL_MM == pytest.approx(46.0, abs=DIAMETER_SLACK_MM)
    assert bbox.height * MIL_MM == pytest.approx(46.0, abs=DIAMETER_SLACK_MM)
    assert "未闭环" not in _outline_note(board)


def test_a_frame_that_already_has_its_own_points_is_untouched():
    """自身点表 ≥3 的记录行为不变：四点圆角框照旧按自己的点表读。

    653 的顶替只发生在**读不出环**的点表上，所以一条本来就有 5 个点的记录
    读出来仍是这 5 个点（不是被展开环改写过的多边形）。
    """
    square = [0.0, 0.0, "L", 1000.0, 0.0, "L", 1000.0, -1000.0, "L", 0.0, -1000.0, "L", 0.0, 0.0]
    board = parse_epru_text(_text([square]))
    outline = board.outline
    assert outline is not None
    assert outline.closed is True
    assert len(outline.points) == 5
    assert (outline.points[0].x, outline.points[0].y) == (0.0, 0.0)
    assert (outline.points[2].x, outline.points[2].y) == (1000.0, -1000.0)


# ---------------------------------------------------------------------------
# 3. the negative cases: a drawn open line, and a table that is not a frame
# ---------------------------------------------------------------------------


def test_an_open_polyline_still_says_it_is_not_closed():
    """真实开放折线（3 个点，编辑器真的存了这条线）仍报「未闭环」。"""
    open_line = [0.0, 0.0, "L", 1000.0, 0.0, "L", 1000.0, -800.0]
    board = parse_epru_text(_text([open_line]))
    outline = board.outline
    assert outline is not None
    assert outline.closed is False
    assert len(outline.points) == 3
    note = _outline_note(board)
    assert "板框未闭环" in note, note
    assert "读取失败" not in note, note


@pytest.mark.parametrize(
    "path",
    [[123.0, 45.0], []],
    ids=["one-point", "no-point"],
)
def test_a_frame_read_as_zero_or_one_point_says_the_read_failed(path):
    """0/1 个点不是「没闭环」的框，是**没读出来**的框——措辞分给工具，不分给板子。"""
    board = parse_epru_text(_text([path]))
    outline = board.outline
    assert outline is not None
    assert outline.closed is False
    assert len(outline.points) < 2, len(outline.points)
    note = _outline_note(board)
    assert note == outline_read_failed_note(len(outline.points)), (note, len(outline.points))
    assert "轮廓读取失败" in note, note
    assert "未闭环" not in note, note
    assert "未运行" in note, note
