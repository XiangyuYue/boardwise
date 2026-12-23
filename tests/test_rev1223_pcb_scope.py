"""Rev 1223: one BOARD linked by two PCB documents must not cross-blame parts.

Synthetic only (板A / PCB1 / PCB2 / R1 / R2). Two PCB documents carrying the
same ``META.board`` uuid each receive the whole schematic board today, so the
old whole-board subtraction reported every other PCB's parts as missing on both.
"""

from __future__ import annotations

from boardwise.core.geometry import BoardGeometry, ComponentPlacement, PadGeometry
from boardwise.core.model import Component, DesignModel, Pin
from boardwise.engines import pcbreview
from boardwise.rules.pcb.base import PcbReviewContext
from boardwise.rules.pcb.footprint import FootprintConsistency

RULE_ID = "pcb-footprint-consistency"


def _sch(extra_not_for_pcb: bool = False) -> DesignModel:
    components = {}
    for designator in ("R1", "R2") + (("R3",) if extra_not_for_pcb else ()):
        props = {"Convert to PCB": False} if designator == "R3" else {}
        components[designator] = Component(
            uid=f"s-{designator}", designator=designator, footprint="0402",
            pins=[Pin(number=str(i), name="", net=None) for i in (1, 2)],
            props=props,
        )
    return DesignModel(components=components)


def _pcb_side(designators: tuple[str, ...]):
    pads = []
    for designator in designators:
        for pin in ("1", "2"):
            pads.append(PadGeometry(
                id=f"{designator}.{pin}", component=designator, pin_number=pin,
                net="", footprint_layer_id=1, x=0.0, y=0.0, local_x=0.0, local_y=0.0,
                width=30.0, height=30.0, shape="RECT", angle=0.0,
            ))
    board = BoardGeometry(
        source="synthetic", name="SYNTH",
        components=[
            ComponentPlacement(id=f"c-{d}", designator=d, x=0.0, y=0.0, layer_id=1)
            for d in designators
        ],
        pads=pads,
    )
    pcb_model = DesignModel(components={
        d: Component(uid=f"p-{d}", designator=d, footprint="0402",
                     props={"Footprint": f"fp-{d}"})
        for d in designators
    })
    return board, pcb_model


def _unit(title: str, board_uuid: str, designators: tuple[str, ...], scope=None):
    board, pcb_model = _pcb_side(designators)
    unit = (
        title, board_uuid,
        lambda board=board: board,
        lambda _board, pcb_model=pcb_model: pcb_model,
    )
    # Optional fifth element: this PCB's explicit designator partition.
    return unit if scope is None else unit + (scope,)


def _two_pcbs(title1: str = "PCB1", title2: str = "PCB2"):
    return [
        _unit(title1, "board-a", ("R1",)),
        _unit(title2, "board-a", ("R2",)),
    ]


def _rows(section: dict, findings: list, title: str) -> list:
    for entry in section["boards"]:
        if entry["title"] == title:
            return [findings[i] for i in entry["findings"]]
    raise AssertionError(f"no board {title!r}")


def test_same_board_two_pcbs_do_not_invent_missing_parts():
    findings, section = pcbreview.run_pcb_review(
        "synthetic.epro2", model=_sch(), rules=[FootprintConsistency()],
        units=_two_pcbs(),
    )
    for entry in section["boards"]:
        rows = [r for r in _rows(section, findings, entry["title"]) if r.rule_id == RULE_ID]
        bad = [r for r in rows if r.severity in ("ERROR", "WARN")]
        assert bad == [], [r.message for r in bad]
        assert all("没摆" not in r.message and "缺失" not in r.message for r in bad)
        scope = entry["footprintScope"]
        assert scope["status"] == "ambiguous-partition"
        assert scope["checked"] is False
        assert scope["boardUuid"] == "board-a"
        assert scope["pcbDocuments"] == ["PCB1", "PCB2"]
        info = [r for r in rows if r.severity == "INFO"]
        text = " ".join(r.message for r in info)
        assert "同一 board 关联 2 份 PCB" in text
        assert "PCB1" in text and "PCB2" in text
        assert "未做器件缺失判定" in text
        assert "请勿据此判未摆/补摆" in text
        # Skipping reconciliation is not a pass: the rule must say so explicitly.
        assert "不等于检查通过" in text


def test_ambiguous_pcbs_with_the_same_title_still_do_not_blame_each_other():
    findings, section = pcbreview.run_pcb_review(
        "synthetic.epro2", model=_sch(), rules=[FootprintConsistency()],
        units=_two_pcbs("PCB", "PCB"),
    )
    assert [entry["title"] for entry in section["boards"]] == ["PCB", "PCB"]
    for entry in section["boards"]:
        assert entry["footprintScope"]["checked"] is False
        rows = _rows(section, findings, "PCB")
        assert [r for r in rows if r.rule_id == RULE_ID and r.severity == "ERROR"] == []
    assert len([r for r in findings if r.rule_id == RULE_ID and r.severity == "INFO"
                and "未做器件缺失判定" in r.message]) == 2


def test_pcb_resume_keys_are_unique_for_duplicate_board_links_and_stable():
    units = _two_pcbs()
    keys = pcbreview.pcb_resume_keys(units)
    assert len(keys) == 2 and len(set(keys)) == 2
    assert keys == pcbreview.pcb_resume_keys(_two_pcbs())
    # Two arguments alone are byte-for-byte the baseline contract.
    assert pcbreview.pcb_resume_key("board-a", "PCB1") == "board-a"
    assert pcbreview.pcb_resume_key("", "PCB1") == "title:PCB1"
    single = [_unit("PCB1", "board-only", ("R1",))]
    assert pcbreview.pcb_resume_keys(single) == [
        pcbreview.pcb_resume_key("board-only", "PCB1")
    ] == ["board-only"]
    # Same title, different BOARD uuid: distinct by uuid as before.
    two_boards = [_unit("PCB", "board-a", ("R1",)), _unit("PCB", "board-b", ("R1",))]
    assert pcbreview.pcb_resume_keys(two_boards) == ["board-a", "board-b"]


def test_ambiguous_pcbs_never_share_a_legacy_checkpoint():
    findings, section = pcbreview.run_pcb_review(
        "synthetic.epro2", model=_sch(), rules=[FootprintConsistency()],
        units=_two_pcbs(),
        resume_entries={"board-a": {
            "boardUuid": "board-a", "title": "PCB1",
            "entry": {"title": "PCB1", "checksRun": [RULE_ID]},
        }},
    )
    assert [e["title"] for e in section["boards"]] == ["PCB1", "PCB2"]
    assert all(e["footprintScope"]["checked"] is False for e in section["boards"])


def test_explicit_partition_restores_missing_check_within_scope_only():
    sch = _sch(extra_not_for_pcb=True)
    board, pcb_model = _pcb_side(())
    ctx = PcbReviewContext(
        board=board, board_title="PCB1", model=sch, pcb_model=pcb_model,
        board_uuid="board-a",
    )
    ctx.schematic_designator_scope = frozenset({"R1", "R3"})
    rows = FootprintConsistency().check(ctx)
    errors = [r for r in rows if r.severity == "ERROR"]
    assert {r.target.component_ref for r in errors} == {"R1"}
    assert not any("R2" in r.message for r in rows)
    # R3 is in the explicit scope but declares Convert to PCB = False.
    assert not any("R3" in r.message and "没摆：" in r.message for r in rows)


def test_runner_passes_explicit_partitions_and_keeps_single_pcb_positive_control():
    findings, section = pcbreview.run_pcb_review(
        "synthetic.epro2", model=_sch(), rules=[FootprintConsistency()],
        units=[
            # PCB1 places nothing in its declared subset: R1 is a real miss.
            _unit("PCB1", "board-a", (), frozenset({"R1"})),
            _unit("PCB2", "board-a", ("R2",), frozenset({"R2"})),
        ],
    )
    pcb1 = [r for r in _rows(section, findings, "PCB1") if r.severity == "ERROR"]
    pcb2 = [r for r in _rows(section, findings, "PCB2") if r.severity == "ERROR"]
    assert {r.target.component_ref for r in pcb1} == {"R1"}
    assert pcb2 == []
    assert all("R2" not in r.message for r in pcb1)
    assert all(e["footprintScope"]["status"] == "explicit-partition"
               and e["footprintScope"]["checked"] is True for e in section["boards"])

    # One BOARD, one PCB, no partition: the old whole-board subtraction still runs.
    findings, section = pcbreview.run_pcb_review(
        "synthetic.epro2", model=_sch(), rules=[FootprintConsistency()],
        units=[_unit("PCB1", "board-only", ("R1",))],
    )
    entry = section["boards"][0]
    assert "footprintScope" not in entry
    errors = [r for r in _rows(section, findings, "PCB1") if r.severity == "ERROR"]
    assert {r.target.component_ref for r in errors} == {"R2"}
    assert any(r.severity == "INFO" and "封装对账" in r.message
               for r in _rows(section, findings, "PCB1"))
