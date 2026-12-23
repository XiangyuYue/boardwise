"""Tests for task 702: 「Convert to PCB = False」不是 PCB 缺件。

外部真实审查（DSH session-d484…）首轮报了 65 条 ``pcb-footprint-consistency``
ERROR，逐颗核对发现 65 颗全部带 ``Convert to PCB = "False"``：它们按设计不进
PCB，不是同步缺失。本文件钉住这条公开合同：

* **声明读法**（:func:`declares_not_for_pcb`）——只有布尔 ``False``、或字符串
  ``strip() + casefold()`` 后是 ``false`` / ``no`` 才算声明；``None``、空串、
  ``true``/``yes``/``1``/``0``/认不出的值都不算（UNKNOWN 纪律：不豁免）；
* **65 颗形态**——全部声明 ``"False"``、全部不在 PCB 上：0 条 ERROR，而 summary
  的 ``unplaced`` 仍是原始位号差（65，含声明件），``notForPcb`` 另外记 65，两者都在报告里
  说得清，不是无痕抹掉；
* **真缺件照报不变**——同一块板上真有件没摆，照样报 ERROR，且在两个数里对得上；
* **反向缺失不变**——PCB 有、原理图没有，照旧 ERROR；
* **不跨板**——声明只对它自己那块原理图板有效，同名位号在别的板上是另一颗件。

702B（shared parser 集成锁，``tasks/702_convert_to_pcb_missing.md`` §⑦）把规则
的输入接上：``parsers/schematic.py`` 只把**这一个**实例 ATTR 原值搬进
``Component.props``，缺键不造键。所以文件末尾那组测试走**真实的公开构建链**
（``build_project_model`` 读一个合成 ``.epro2`` 记录流），而不是手填
``Component``——规则那一侧再拿这个真模型跑一遍，两个消费者
（``declares_not_for_pcb`` / ``classify_part``）都钉住。

真实文件的邻域（``tests/test_151_footprint_consistency.py`` 的 151 锚点）在
``tests/test_151b_footprint_id_fallback.py`` / ``tests/test_155b_interpreter_audit.py``
里；本文件只在 1.1.0 的 PCB3 上把「新字段渲染出来且旧数字没动」钉一次。
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from boardwise.core.geometry import BoardGeometry, ComponentPlacement, PadGeometry
from boardwise.core.model import (
    BoardModel,
    BoardRef,
    Component,
    DesignModel,
    Pin,
    ProjectModel,
)
from boardwise.core.partkind import classify_part
from boardwise.engines.pcbreview import run_pcb_review
from boardwise.parsers.schematic import build_project_model
from boardwise.rules.pcb.base import PcbReviewContext
from boardwise.rules.pcb.footprint import (
    CONVERT_TO_PCB_KEY,
    NOT_FOR_PCB_VALUES,
    FootprintConsistency,
    declares_not_for_pcb,
)

FIXTURES = Path(__file__).parent / "fixtures"
FOC_110 = FIXTURES / "ProPrj_毕设FOC驱动板_2026-09-17.epro2"

KEY = CONVERT_TO_PCB_KEY


# ---------------------------------------------------------------------------
# synthetic helpers
# ---------------------------------------------------------------------------


def _component(ref: str, *, footprint: str = "0603", pins: int = 2,
               props: dict | None = None) -> Component:
    return Component(
        uid=f"s-{ref}", designator=ref, footprint=footprint,
        pins=[Pin(number=str(index + 1), name="", net=None) for index in range(pins)],
        props=dict(props or {}),
    )


def _sch(designator_props: dict[str, dict]) -> DesignModel:
    """One synthetic schematic model: 位号 → 它的 ``props``。"""
    return DesignModel(
        components={
            ref: _component(ref, props=props)
            for ref, props in designator_props.items()
        }
    )


def _board(uuid: str, title: str, designator_props: dict[str, dict]) -> BoardModel:
    """One board of a synthetic project (the ``BoardRef.uuid`` is the board link)."""
    return BoardModel(
        components={
            ref: _component(ref, props=props)
            for ref, props in designator_props.items()
        },
        board=BoardRef(uuid=uuid, title=title),
    )


def _pcb(designators: list[str]) -> tuple[BoardGeometry, DesignModel]:
    """A synthetic PCB placing exactly these designators, 2 pads each."""
    pads = [
        PadGeometry(
            id=f"{ref}.{pin}", component=ref, pin_number=str(pin), net="",
            footprint_layer_id=1, x=20.0 * (pin - 1), y=0.0,
            local_x=20.0 * (pin - 1), local_y=0.0, width=30.0, height=30.0,
            shape="RECT", angle=0.0,
        )
        for ref in designators
        for pin in (1, 2)
    ]
    board = BoardGeometry(
        source="synthetic",
        name="SYNTH",
        components=[
            ComponentPlacement(id=f"c-{ref}", designator=ref, x=0.0, y=0.0, layer_id=1)
            for ref in designators
        ],
        pads=pads,
    )
    pcb_model = DesignModel(
        components={
            ref: Component(
                uid=f"u-{ref}", designator=ref, footprint="C0603",
                props={"Footprint": f"fp-{ref}"},
            )
            for ref in designators
        }
    )
    return board, pcb_model


def _ctx(board, pcb_model, sch_model=None, board_uuid: str = "") -> PcbReviewContext:
    return PcbReviewContext(
        board=board, board_title="SYNTH", model=sch_model, pcb_model=pcb_model,
        board_uuid=board_uuid,
    )


def _errors(rows: list) -> list:
    return [row for row in rows if row.severity == "ERROR"]


def _targets(rows: list) -> set[str]:
    return {row.target.component_ref for row in rows if row.target is not None}


def _summary(rows: list[str]) -> str:
    """The per-board summary row (the last one: it is appended after the rows)."""
    return rows[-1]


# ---------------------------------------------------------------------------
# the declaration reader
# ---------------------------------------------------------------------------


def test_only_false_and_no_are_read_as_a_declaration():
    """两条写法：布尔 ``False``，或 trim+casefold 后 ``false``/``no``。"""
    assert NOT_FOR_PCB_VALUES == frozenset({"false", "no"})
    assert KEY == "Convert to PCB"
    for value in (False, "False", "false", "FALSE", " false ", "no", "No", "NO",
                  "\tno\n"):
        assert declares_not_for_pcb(
            Component(uid="u", designator="R1", props={KEY: value})
        ), value


def test_everything_else_is_not_a_declaration():
    """``None``/空串/``true``/``yes``/``1``/``0``/认不出的值——都不豁免。

    豁免会把一条真的「原理图有、PCB 没摆」从报告里抹掉，抹掉的东西没人再看得见，
    所以这一侧只能少认，不能多认。
    """
    for value in (None, "", "   ", True, "true", "True", "yes", "y", "1", "0",
                  "maybe", "disabled", "n/a", 0, 1, [], ["no"], {}):
        assert not declares_not_for_pcb(
            Component(uid="u", designator="R1", props={KEY: value})
        ), value


def test_a_component_without_the_property_has_not_declared_anything():
    """属性缺失 / ``props`` 为空 / 压根没有 ``props``——都不是声明。"""
    assert not declares_not_for_pcb(Component(uid="u", designator="R1"))
    assert not declares_not_for_pcb(
        Component(uid="u", designator="R1", props={"Value": "10k"})
    )
    assert not declares_not_for_pcb(object())


# ---------------------------------------------------------------------------
# the 65-part shape
# ---------------------------------------------------------------------------


def test_sixty_five_declared_out_parts_are_not_reported_missing():
    """65 颗 ``Convert to PCB = "False"``、全部不在 PCB 上 → 0 条 ERROR。

    真实审查的那 65 条就是这么来的。它们不许再报成缺件，但也不许消失：
    ``unplaced`` 仍是原始位号差（66，含一颗真缺的 ``R99`` 与 65 颗声明件），``notForPcb``
    单独记 65，summary 与证据把被排除的位号列出来。
    """
    declarations = {f"D{index}": {KEY: "False"} for index in range(1, 66)}
    sch = _sch({**declarations, "C1": {}, "C2": {}, "R99": {}})
    board, pcb = _pcb(["C1", "C2"])

    rows = FootprintConsistency().check(_ctx(board, pcb, sch))
    assert _targets(_errors(rows)) == {"R99"}
    assert all(row.severity != "ERROR" or "没摆" not in row.message
               for row in rows if row.target is not None
               and row.target.component_ref.startswith("D"))

    summary = _summary(rows)
    assert "原理图有而 PCB 没摆 66 个" in summary.message
    assert "没摆的里面有 65 个声明了" in summary.message
    assert "Convert to PCB" in summary.message and "False/No" in summary.message
    evidence = " ".join(summary.evidence)
    assert "声明不进 PCB、已从「没摆」ERROR 排除的器件（65 个）" in evidence
    assert "D1," in evidence and "D65" in evidence


def test_a_boolean_false_is_the_same_declaration():
    """导出里有时是布尔，不是字符串——两种都是同一个声明。"""
    sch = _sch({"D1": {KEY: False}})
    board, pcb = _pcb([])
    rows = FootprintConsistency().check(_ctx(board, pcb, sch))
    assert _errors(rows) == []
    summary = _summary(rows)
    assert "原理图有而 PCB 没摆 1 个" in summary.message
    assert "没摆的里面有 1 个声明了" in summary.message


def test_case_and_surrounding_whitespace_do_not_matter():
    """``" False "`` / ``"NO"`` / ``"no\n"`` 都是同一个声明（trim + casefold）。"""
    for value in (" False ", "NO", "No", "no\n", "fAlSe"):
        sch = _sch({"D1": {KEY: value}})
        board, pcb = _pcb([])
        rows = FootprintConsistency().check(_ctx(board, pcb, sch))
        assert _errors(rows) == [], value
        assert "没摆的里面有 1 个声明了" in _summary(rows).message, value


def test_unknown_values_still_report_the_missing_part():
    """``None``/空串/``true``/认不出的值 → 照旧 ERROR，且不记进 notForPcb。"""
    for value in (None, "", "true", "True", "yes", "1", "0", "maybe", True, 0):
        sch = _sch({"R1": {KEY: value}})
        board, pcb = _pcb([])
        rows = FootprintConsistency().check(_ctx(board, pcb, sch))
        assert _targets(_errors(rows)) == {"R1"}, value
        summary = _summary(rows)
        assert "原理图有而 PCB 没摆 1 个" in summary.message, value
        assert "没摆的里面有 0 个声明了" in summary.message, value
        assert "已从「没摆」ERROR 排除的器件" not in " ".join(summary.evidence), value


def test_an_undeclared_part_on_the_same_board_still_reports():
    """同一块板上：声明了的不报，没声明的照报——过滤是按件、不是按板。"""
    sch = _sch({"D1": {KEY: "no"}, "R2": {}, "D3": {KEY: "False"}})
    board, pcb = _pcb([])
    rows = FootprintConsistency().check(_ctx(board, pcb, sch))
    assert _targets(_errors(rows)) == {"R2"}
    summary = _summary(rows)
    assert "原理图有而 PCB 没摆 3 个" in summary.message
    assert "没摆的里面有 2 个声明了" in summary.message


# ---------------------------------------------------------------------------
# the shapes that must not change
# ---------------------------------------------------------------------------


def test_reverse_missing_is_unchanged():
    """PCB 有、原理图没有：照旧 ERROR，与声明过滤无关。"""
    sch = _sch({"D1": {KEY: "no"}})
    board, pcb = _pcb(["X1"])
    rows = FootprintConsistency().check(_ctx(board, pcb, sch))
    assert _targets(_errors(rows)) == {"X1"}
    summary = _summary(rows)
    assert "PCB 摆而原理图没有 1 个" in summary.message
    assert "没摆的里面有 1 个声明了" in summary.message


def test_a_declaration_does_not_leak_across_boards():
    """位号跨板同名（040b §WI-2）：声明只对它自己那块原理图板有效。

    ``Board1`` 的 ``R1`` 没声明、``Board2`` 的 ``R1`` 声明了不投板；PCB1 与
    Board1 配对时 ``R1`` 照样报缺，PCB2 与 Board2 配对时它被排除——两块板的
    同名位号不是同一颗件。
    """
    project = ProjectModel(boards=[
        _board("b1", "Board1", {"R1": {}, "C1": {}}),
        _board("b2", "Board2", {"R1": {KEY: "False"}}),
    ])

    board, pcb = _pcb(["C1"])
    rows = FootprintConsistency().check(_ctx(board, pcb, project, board_uuid="b1"))
    assert _targets(_errors(rows)) == {"R1"}
    assert "没摆的里面有 0 个声明了" in _summary(rows).message

    board, pcb = _pcb([])
    rows = FootprintConsistency().check(_ctx(board, pcb, project, board_uuid="b2"))
    assert _errors(rows) == []
    assert "没摆的里面有 1 个声明了" in _summary(rows).message


def test_the_per_part_reconciliation_is_untouched():
    """两边都在的件照旧逐件对账（尺寸码不符的 ERROR 一条不少）。"""
    sch = DesignModel(components={
        "C1": _component("C1", footprint="0805", props={KEY: "yes"}),
    })
    board = BoardGeometry(
        source="synthetic", name="SYNTH",
        components=[ComponentPlacement(id="c-C1", designator="C1", x=0.0, y=0.0,
                                       layer_id=1)],
        pads=[
            PadGeometry(id=f"C1.{pin}", component="C1", pin_number=str(pin), net="",
                        footprint_layer_id=1, x=20.0 * (pin - 1), y=0.0,
                        local_x=20.0 * (pin - 1), local_y=0.0, width=30.0,
                        height=30.0, shape="RECT", angle=0.0)
            for pin in (1, 2)
        ],
    )
    pcb = DesignModel(components={
        "C1": Component(uid="u-C1", designator="C1", footprint="C0603",
                        props={"Footprint": "fp-C1"}),
    })
    rows = FootprintConsistency().check(_ctx(board, pcb, sch))
    errors = _errors(rows)
    assert _targets(errors) == {"C1"}
    assert "尺寸码不符" in errors[0].message
    assert "没摆的里面有 0 个声明了" in _summary(rows).message


# ---------------------------------------------------------------------------
# the real file: the new field renders, the old numbers do not move
# ---------------------------------------------------------------------------


def test_the_summary_of_a_real_board_renders_the_new_field_without_moving_old_ones():
    """1.1.0 的 PCB3：``R1``…``R6`` 是真缺（6 条 ERROR），新字段如实记 0。

    这条钉的是「只加字段、不改 ``unplaced`` 原义」——151 的锚点数字一个不动，
    新字段在真文件上也渲染出来。
    """
    model = build_project_model(FOC_110)
    findings, section = run_pcb_review(
        FOC_110, model=model, rules=[FootprintConsistency()]
    )
    entry = next(item for item in section["boards"] if item["title"] == "PCB3")
    rows = [findings[index] for index in entry["findings"]]
    errors = _errors(rows)
    assert _targets(errors) == {"R1", "R2", "R3", "R4", "R5", "R6"}
    assert all("没摆" in row.message for row in errors)
    summary = _summary(rows)
    assert "原理图 Board3" in summary.message
    assert "原理图有而 PCB 没摆 6 个" in summary.message
    assert "没摆的里面有 0 个声明了" in summary.message


# ---------------------------------------------------------------------------
# 702B: the real parser chain carries the declaration (shared integration lock)
# ---------------------------------------------------------------------------


def _record(type_: str, *, ticket: int, id: str | None = None,
            body: dict | None = None) -> str:
    """One ``.epru`` record line (the shape ``parsers/epru_stream`` reads)."""
    envelope: dict = {"type": type_, "ticket": ticket}
    if id is not None:
        envelope["id"] = id
    text = json.dumps(envelope)
    return f"{text}|||" if body is None else f"{text}||{json.dumps(body)}|"


def _part(uid: str, ticket: int, *, x: float = 0.0) -> str:
    """A schematic ``COMPONENT``: a placement, so it carries a ``zIndex``."""
    return _record("COMPONENT", ticket=ticket, id=uid, body={
        "partId": "R0402.1", "x": x, "y": 0.0, "rotation": 0, "isMirror": False,
        "zIndex": 5,
    })


def _attr(uid: str, parent: str, key: str, value: str, *, ticket: int) -> str:
    return _record("ATTR", ticket=ticket, id=uid, body={
        "parentId": parent, "key": key, "value": value,
    })


def _synthetic_epro2(directory: Path, *, declare: bool = True) -> Path:
    """A one-page ``.epro2`` read by the **real** parser (no hand-built Component).

    Three parts on one page, differing only in what they declare:

    * ``D1`` — ``Convert to PCB = "False"`` (the 65-part shape);
    * ``R2`` — no such ATTR at all (the old props shape);
    * ``U3`` — ``Convert to PCB = "yes"`` (an unknown-to-the-rule value).

    ``D1`` also carries ``Add into BOM = "yes"``: since 1223 that one key is
    copied verbatim as well, while the rest of the attribute bag is still not
    copied.

    ``declare=False`` builds the *same* page without any ``Convert to PCB``
    ATTR — the negative control for 「props 与旧行为一致」.
    """
    lines = [
        _record("DOCHEAD", ticket=0, body={"docType": "SCH_PAGE", "uuid": "p1"}),
        _part("c1", 1),
        _attr("a11", "c1", "Designator", "D1", ticket=2),
        _attr("a12", "c1", "Supplier Footprint", "0603", ticket=3),
        _part("c2", 6, x=50.0),
        _attr("a21", "c2", "Designator", "R2", ticket=7),
        _attr("a22", "c2", "Supplier Footprint", "0603", ticket=8),
        _part("c3", 9, x=100.0),
        _attr("a31", "c3", "Designator", "U3", ticket=10),
        _attr("a32", "c3", "Supplier Footprint", "SOIC-8", ticket=11),
    ]
    if declare:
        lines += [
            _attr("a13", "c1", KEY, "False", ticket=4),
            _attr("a14", "c1", "Add into BOM", "yes", ticket=5),
            _attr("a33", "c3", KEY, "yes", ticket=12),
        ]
    path = directory / ("702b_synth.epro2" if declare else "702b_synth_undeclared.epro2")
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("synth.epru", "\n".join(lines) + "\n")
        archive.writestr("project2.json", json.dumps({"title": "synthetic"}))
    return path


def _parsed_components(directory: Path, *, declare: bool = True) -> dict:
    project = build_project_model(_synthetic_epro2(directory, declare=declare))
    assert len(project.boards) == 1
    return project.boards[0].components


def test_the_real_parser_copies_the_declaration_verbatim_and_nothing_else(tmp_path):
    """702B 的公开合同：原值搬过来；缺键不造键；其他 ATTR 不复制。"""
    components = _parsed_components(tmp_path)

    assert components["D1"].props[KEY] == "False"
    assert components["U3"].props[KEY] == "yes"
    # 缺键的那颗：没有这个键，也就没有默认值
    assert KEY not in components["R2"].props
    # 1223: Add into BOM 现在原样进 props；其余实例 ATTR 一个都不复制
    assert components["D1"].props["Add into BOM"] == "yes"
    assert "Designator" not in components["D1"].props
    assert "Supplier Footprint" not in components["D1"].props
    # 身份字段照旧解析（Supplier Footprint → footprint），身份溯源仍在
    assert components["D1"].footprint == "0603"
    assert components["R2"].footprint == "0603"
    assert "identity_provenance" in components["D1"].props
    # D1 相对 R2 只多这两个已公开的声明键
    assert set(components["D1"].props) - set(components["R2"].props) == {
        KEY, "Add into BOM",
    }
    assert set(components["R2"].props) <= set(components["D1"].props)


def test_the_parser_output_feeds_the_rule_end_to_end(tmp_path):
    """真 parser → ``Component.props`` → 规则的声明过滤：65 颗形态在真链上生效。"""
    components = _parsed_components(tmp_path)
    sch = DesignModel(components=dict(components))
    board, pcb = _pcb([])  # 一颗都没摆：三颗全在「没摆」候选里

    rows = FootprintConsistency().check(_ctx(board, pcb, sch))
    # D1 的声明生效；R2（无声明）与 U3（认不出的 "yes"）照旧报缺
    assert _targets(_errors(rows)) == {"R2", "U3"}
    summary = _summary(rows)
    assert "原理图有而 PCB 没摆 3 个" in summary.message
    assert "没摆的里面有 1 个声明了" in summary.message
    evidence = " ".join(summary.evidence)
    assert "声明不进 PCB、已从「没摆」ERROR 排除的器件（1 个）：D1" in evidence


def test_the_parser_output_does_not_change_the_part_classification(tmp_path):
    """第二个消费者：``classify_part`` 与身份读数都不受这一个键影响。

    负对照是同一张页面**去掉**那条 ATTR 的版本（同一位号、同一设备、同一
    ``Supplier Footprint``）：两边的分类、依据、身份字段逐项一致，且未声明的
    那份 props 里没有这个键——旧形状一字不差。
    """
    declared = _parsed_components(tmp_path)
    plain = _parsed_components(tmp_path, declare=False)

    for ref in ("D1", "R2", "U3"):
        with_key = classify_part(declared[ref])
        without_key = classify_part(plain[ref])
        assert (with_key.kind, with_key.basis) == (without_key.kind, without_key.basis), ref
        assert declared[ref].footprint == plain[ref].footprint, ref
        assert declared[ref].designator == plain[ref].designator, ref
        assert declared[ref].value == plain[ref].value, ref
        assert declared[ref].mpn == plain[ref].mpn, ref
        assert declared[ref].lcsc_part == plain[ref].lcsc_part, ref
        assert KEY not in plain[ref].props, ref
    # 声明那份只有 D1/U3 多出这个键，R2 仍是旧形状
    assert KEY in declared["D1"].props and KEY in declared["U3"].props
    assert set(plain["R2"].props) == set(declared["R2"].props)


# ---------------------------------------------------------------------------
# 702B2: the library (DEVICE) half of the declaration
# ---------------------------------------------------------------------------


def _device(uuid: str, title: str, attributes: dict) -> list[str]:
    """A ``DEVICE`` library document: its META carries the attributes."""
    return [
        _record("DOCHEAD", ticket=0, body={
            "docType": "DEVICE", "uuid": uuid, "editVersion": "3.2.186",
        }),
        _record("META", ticket=0, id=f"meta-{uuid}", body={
            "title": title, "docType": 20, "attributes": attributes,
        }),
    ]


def _library_epro2(directory: Path, *, library_value: str | None,
                   instance_value: str | None) -> Path:
    """One page whose ``D1`` links a DEVICE, plus a truly undeclared ``R2``.

    ``library_value`` is what the DEVICE's ``META.attributes`` declares (``None``
    = no such attribute at all); ``instance_value`` is what the page's own ATTR
    says (``None`` = the placement never repeated it). This is the shape the
    adversarial review measured: the flag lives in the library and the page may
    or may not carry it.
    """
    attributes = {"Designator": "D?", "Supplier Footprint": "0603",
                  "Name": "R-0603", "Supplier Part": "C000001"}
    if library_value is not None:
        attributes["Convert to PCB"] = library_value
    lines = _device("dev-r0603", "R-0603", attributes)
    lines += [
        _record("DOCHEAD", ticket=0, body={"docType": "SCH_PAGE", "uuid": "p1"}),
        _part("c1", 1),
        _attr("a11", "c1", "Designator", "D1", ticket=2),
        _attr("a12", "c1", "Device", "dev-r0603", ticket=3),
        _part("c2", 4, x=50.0),
        _attr("a21", "c2", "Designator", "R2", ticket=5),
        _attr("a22", "c2", "Device", "dev-r0603", ticket=6),
    ]
    if instance_value is not None:
        lines.append(_attr("a13", "c1", KEY, instance_value, ticket=7))
    name = f"702b2_lib_{library_value}_{instance_value}.epro2"
    path = directory / name
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("synth.epru", "\n".join(lines) + "\n")
        archive.writestr("project2.json", json.dumps({"title": "synthetic"}))
    return path


def _library_components(directory: Path, **kwargs) -> dict:
    project = build_project_model(_library_epro2(directory, **kwargs))
    assert len(project.boards) == 1
    return project.boards[0].components


def test_a_library_level_declaration_is_kept_and_falls_back_to_the_rule(tmp_path):
    """库级 ``Convert to PCB = "False"``、实例没重复这条 ATTR → 仍然豁免。

    真实归档把这条旗位放在 DEVICE 的 ``META.attributes`` 里，页面上的实例
    ATTR 只是库件的一份**部分拷贝**，不保证重复它。只读实例的读法会把这颗件
    当成「没有声明」，于是报出一条假缺件。
    """
    components = _library_components(tmp_path, library_value="False",
                                     instance_value=None)
    assert components["D1"].props[KEY] == "False"
    # 其他库属性仍不复制：只有这一个键多出来
    assert "Add into BOM" not in components["D1"].props
    assert components["R2"].props[KEY] == "False", "同一库件的另一颗也是这个声明"

    board, pcb = _pcb([])
    rows = FootprintConsistency().check(
        _ctx(board, pcb, DesignModel(components=dict(components)))
    )
    assert _errors(rows) == []
    summary = _summary(rows)
    assert "原理图有而 PCB 没摆 2 个" in summary.message
    assert "没摆的里面有 2 个声明了" in summary.message


def test_the_instance_declaration_wins_over_the_library_one(tmp_path):
    """实例优先，不反转：库说 False、实例说 yes → 以实例为准，照旧报缺。"""
    components = _library_components(tmp_path, library_value="False",
                                     instance_value="yes")
    assert components["D1"].props[KEY] == "yes"

    board, pcb = _pcb([])
    rows = FootprintConsistency().check(
        _ctx(board, pcb, DesignModel(components=dict(components)))
    )
    assert _targets(_errors(rows)) == {"D1"}
    # R2 没有实例 ATTR，回退到同一个库件的 False，所以被排除；D1 以实例为准
    summary = _summary(rows)
    assert "原理图有而 PCB 没摆 2 个" in summary.message
    assert "没摆的里面有 1 个声明了" in summary.message


def test_a_library_declaration_does_not_hide_a_truly_missing_part(tmp_path):
    """库级声明只罩住它自己那几颗件；另一颗没声明的一颗照旧报。

    ``R2`` 用的是同一份库件（也带 `False`），这里换成一颗**不声明**的件来钉
    「不误伤」：只有 ``D1`` 被豁免，``R2``（另一个库件的件）仍然是 ERROR。
    """
    undeclared = _device("dev-res", "RES-0603", {
        "Designator": "R?", "Supplier Footprint": "0603", "Name": "RES-0603",
    })
    declared = _device("dev-r0603", "R-0603", {
        "Designator": "D?", "Supplier Footprint": "0603", "Name": "R-0603",
        "Convert to PCB": "False",
    })
    lines = declared + undeclared + [
        _record("DOCHEAD", ticket=0, body={"docType": "SCH_PAGE", "uuid": "p1"}),
        _part("c1", 1),
        _attr("a11", "c1", "Designator", "D1", ticket=2),
        _attr("a12", "c1", "Device", "dev-r0603", ticket=3),
        _part("c2", 4, x=50.0),
        _attr("a21", "c2", "Designator", "R2", ticket=5),
        _attr("a22", "c2", "Device", "dev-res", ticket=6),
    ]
    path = tmp_path / "702b2_mixed.epro2"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("synth.epru", "\n".join(lines) + "\n")
        archive.writestr("project2.json", json.dumps({"title": "synthetic"}))
    project = build_project_model(path)
    components = project.boards[0].components
    assert components["D1"].props[KEY] == "False"
    assert KEY not in components["R2"].props

    board, pcb = _pcb([])
    rows = FootprintConsistency().check(
        _ctx(board, pcb, DesignModel(components=dict(components)))
    )
    assert _targets(_errors(rows)) == {"R2"}
    summary = _summary(rows)
    assert "原理图有而 PCB 没摆 2 个" in summary.message
    assert "没摆的里面有 1 个声明了" in summary.message


def test_a_part_declared_nowhere_keeps_the_old_props_shape(tmp_path):
    """库里没有这条属性、实例也没有 → 没有这个键，props 与旧行为一字不差。"""
    components = _library_components(tmp_path, library_value=None,
                                     instance_value=None)
    assert KEY not in components["D1"].props
    assert KEY not in components["R2"].props
    # 身份/溯源键照旧在位，且两颗粒子的 props 键集相同
    assert "identity_provenance" in components["D1"].props
    assert set(components["D1"].props) == set(components["R2"].props)
    assert components["D1"].footprint == "0603"
