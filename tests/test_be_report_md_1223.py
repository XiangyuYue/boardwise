"""be-report-md-1223: boardEndpoints in human Markdown and resume recompute.

Synthetic identifiers only (PCB1, Board1, MECH_ONLY). These tests pin the
additive disclosure section, zero-endpoint byte compatibility, and the resume
branch's live recompute on its own display key (checkpoint untouched).
"""

from __future__ import annotations

import copy
import json
from dataclasses import asdict

from boardwise.core.geometry import BoardGeometry, ComponentPlacement, PadGeometry
from boardwise.core.model import Component, DesignModel
from boardwise.engines import pcbreview
from boardwise.engines.checkup import (
    BOARD_ENDPOINTS_HEADING,
    BOARD_ENDPOINTS_NOTE,
    MANUFACTURABILITY_HEADING,
    REVIEW_SCOPE_HEADING,
    render_board_report,
    render_report_markdown,
)
from boardwise.rules.base import Finding
from boardwise.rules.pcb.base import PcbRule

RULE_ID = "be-md-synthetic-finding"
RAISING_ID = "be-md-synthetic-raising"


class _SyntheticFindingRule(PcbRule):
    id = RULE_ID
    title = "synthetic finding rule"
    level = "WARN"
    source = "synthetic"

    def check(self, ctx):
        return [
            Finding(
                rule_id=self.id,
                severity="WARN",
                message="synthetic finding for the endpoint report",
                level="component",
            )
        ]


class _SyntheticRaisingRule(PcbRule):
    id = RAISING_ID
    title = "synthetic raising rule"
    level = "WARN"
    source = "synthetic"

    def check(self, ctx):
        raise RuntimeError("synthetic rule failure")


_MECH_ONLY_ROW = {
    "net": "MECH_ONLY",
    "endpointCount": 1,
    "hasComponentPins": False,
    "requiresExternalCircuitEvidence": True,
    "statusText": "板外端点，需外部电路证据",
}
_CONNECTED_ROW = {
    "net": "VCC",
    "endpointCount": 1,
    "hasComponentPins": True,
    "requiresExternalCircuitEvidence": False,
    "statusText": "已连接器件引脚",
}


def _endpoints(*, total, by_net, counts=None):
    return {
        "version": 1,
        "totalEndpoints": total,
        "endpoints": [],
        "byNet": list(by_net),
        "counts": counts
        or {
            "platedHoleEndpointCount": 0,
            "bareMechanicalHoleCount": 0,
            "unknownPlatedCount": 0,
            "noNetEndpointCount": 0,
            "copperLayerUnknownCount": 0,
        },
        "coverage": {"source": "offline-pcb-pads"},
    }


def _report(pcb_boards):
    return {
        "source": {"project": {"name": "ProjectX"}},
        "model": {
            "boards": [
                {
                    "uuid": "board-1",
                    "title": "Board1",
                    "components": 1,
                    "pages": ["p1"],
                    "nets": 2,
                }
            ],
            "components": 1,
            "nets": 2,
        },
        "pcb_review": {"boards": pcb_boards},
        "modules": [],
        "findings": [],
        "summary": {
            "errorCount": 0,
            "warnCount": 0,
            "infoCount": 0,
            "errors": [],
            "conclusion": "无 ERROR",
        },
        "completion": {
            "verdict": "complete",
            "verdictWhy": [],
            "unreviewedParts": 0,
            "warningsPendingTriage": 0,
        },
        "drc": {
            "schematic": {"checked": False, "reason": "no editor"},
            "pcb": {"checked": False, "reason": "no editor"},
            "ruleset": {"checked": False, "reason": "no editor"},
        },
        "needs_datasheet": [],
    }


def _headings(markdown):
    return [
        line
        for line in markdown.splitlines()
        if line.startswith(("## ", "### ", "#### "))
    ]


def _with_control_board():
    pcb_one = {
        "title": "PCB1",
        "boardUuid": "board-1",
        "components": 1,
        "boardEndpoints": _endpoints(
            total=2,
            by_net=[_MECH_ONLY_ROW, _CONNECTED_ROW],
            counts={
                "platedHoleEndpointCount": 1,
                "bareMechanicalHoleCount": 1,
                "unknownPlatedCount": 0,
                "noNetEndpointCount": 0,
                "copperLayerUnknownCount": 0,
            },
        ),
    }
    control = {
        "title": "PCB2",
        "boardUuid": "board-2",
        "components": 0,
        "boardEndpoints": _endpoints(total=0, by_net=[]),
    }
    return _report([pcb_one, control])


def test_markdown_shows_endpoint_disclosure_without_changing_front_page():
    report = _with_control_board()
    baseline_report = copy.deepcopy(report)
    for board in baseline_report["pcb_review"]["boards"]:
        board.pop("boardEndpoints", None)

    summary_before = json.dumps(report["summary"], sort_keys=True, ensure_ascii=False)
    completion_before = json.dumps(
        report["completion"], sort_keys=True, ensure_ascii=False
    )
    rendered = render_report_markdown(report)
    baseline = render_report_markdown(baseline_report)

    assert f"### {BOARD_ENDPOINTS_HEADING}" in rendered
    assert f"### {BOARD_ENDPOINTS_HEADING}" not in baseline
    assert "#### 板：PCB1" in rendered
    assert "boardUuid：`board-1`" in rendered
    assert "非普通器件脚端点总数：2" in rendered
    assert "镀铜孔端点 1" in rendered
    assert "裸机械孔 1" in rendered
    assert "无网端点 0" in rendered
    assert "`MECH_ONLY`" in rendered
    assert "1 个端点" in rendered
    assert "板外端点，需外部电路证据" in rendered
    assert "已连接器件引脚" not in rendered
    assert BOARD_ENDPOINTS_NOTE in rendered
    assert "#### 板：PCB2" not in rendered

    # The fixed front-page headings keep their order and their positions in the
    # heading sequence; the new section is the only added heading.
    fixed = [
        f"### {REVIEW_SCOPE_HEADING}",
        f"### {MANUFACTURABILITY_HEADING}",
        "### 基线（ERC / DRC）",
    ]
    fixed_positions = [rendered.index(heading) for heading in fixed]
    assert fixed_positions == sorted(fixed_positions)
    baseline_positions = [baseline.index(heading) for heading in fixed]
    assert baseline_positions == sorted(baseline_positions)
    assert [
        h
        for h in _headings(rendered)
        if h.startswith(("## ", "### ")) and h != f"### {BOARD_ENDPOINTS_HEADING}"
    ] == [h for h in _headings(baseline) if h.startswith(("## ", "### "))]
    assert rendered.index(f"### {BOARD_ENDPOINTS_HEADING}") > rendered.index(
        "### 基线（ERC / DRC）"
    )

    # Facts only: the conclusion-bearing sections are unchanged by rendering.
    assert json.dumps(report["summary"], sort_keys=True, ensure_ascii=False) == summary_before
    assert json.dumps(report["completion"], sort_keys=True, ensure_ascii=False) == completion_before
    assert "**结论：无 ERROR**" in rendered

    # The same renderer feeds standalone board-report.md.
    standalone = render_board_report(copy.deepcopy(report))
    assert f"### {BOARD_ENDPOINTS_HEADING}" in standalone
    assert "板外端点，需外部电路证据" in standalone
    start = standalone.index(f"### {BOARD_ENDPOINTS_HEADING}")
    next_heading = standalone.find("\n## ", start + 4)
    section_text = standalone[start:] if next_heading == -1 else standalone[start:next_heading]
    assert section_text.rstrip().endswith(BOARD_ENDPOINTS_NOTE)


def test_zero_endpoint_reports_render_byte_for_byte_identically():
    missing = _report(
        [{"title": "PCB1", "boardUuid": "board-1", "components": 1}]
    )
    with_zero = copy.deepcopy(missing)
    with_zero["pcb_review"]["boards"][0]["boardEndpoints"] = _endpoints(
        total=0,
        by_net=[
            {
                "net": "VCC",
                "endpointCount": 0,
                "hasComponentPins": True,
                "requiresExternalCircuitEvidence": False,
                "statusText": "已连接器件引脚",
            }
        ],
        counts={
            "platedHoleEndpointCount": 0,
            "bareMechanicalHoleCount": 0,
            "unknownPlatedCount": 0,
            "noNetEndpointCount": 0,
            "copperLayerUnknownCount": 0,
        },
    )
    explicit_none = copy.deepcopy(missing)
    explicit_none["pcb_review"]["boards"][0]["boardEndpoints"] = None

    missing_markdown = render_report_markdown(missing)
    zero_markdown = render_report_markdown(with_zero)
    none_markdown = render_report_markdown(explicit_none)
    assert missing_markdown == zero_markdown == none_markdown
    assert BOARD_ENDPOINTS_HEADING not in missing_markdown
    assert render_board_report(copy.deepcopy(missing)) == render_board_report(
        copy.deepcopy(with_zero)
    )


def _pad(
    pad_id,
    *,
    component=None,
    component_id=None,
    pin_number=None,
    net=None,
    **extra,
):
    return PadGeometry(
        id=pad_id,
        component=component,
        component_id=component_id,
        pin_number=pin_number,
        net=net,
        footprint_layer_id=1,
        x=0.0,
        y=0.0,
        local_x=0.0,
        local_y=0.0,
        width=30.0,
        height=30.0,
        shape="RECT",
        angle=0.0,
        **extra,
    )


def _board(name):
    return BoardGeometry(
        source="synthetic",
        name=name,
        components=[ComponentPlacement(id="c-R1", designator="R1", layer_id=1)],
        pads=[
            _pad(
                "p-r1-1",
                component="R1",
                component_id="c-R1",
                pin_number="1",
                net="VCC",
            ),
            _pad(
                "p-r1-2",
                component="R1",
                component_id="c-R1",
                pin_number="2",
                net="GND",
            ),
            _pad(
                "p-mech-only",
                net="MECH_ONLY",
                hole_type="ROUND",
                hole_width=40.0,
                hole_height=40.0,
                hole_diameter=40.0,
                plated=False,
                effective_layer_ids=[],
            ),
            _pad(
                "p-mech-vcc",
                net="VCC",
                hole_type="ROUND",
                hole_width=40.0,
                hole_height=40.0,
                hole_diameter=40.0,
                plated=True,
                effective_layer_ids=[1, 2],
            ),
        ],
    )


def _pcb_model():
    return DesignModel(
        components={
            "R1": Component(uid="p-R1", designator="R1", footprint="0402")
        }
    )


def _finding_dump(findings):
    return json.dumps(
        [asdict(finding) for finding in findings],
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )


def test_run_pcb_review_resume_recomputes_endpoints_without_mutating_checkpoint(
    monkeypatch,
):
    board_one = _board("SYNTH-A")
    board_two = _board("SYNTH-B")
    unit_one = ("PCB1", "board-1", lambda: board_one, lambda _board: _pcb_model())
    unit_two = ("Board1", "board-2", lambda: board_two, lambda _board: _pcb_model())
    rules = [_SyntheticFindingRule(), _SyntheticRaisingRule()]

    captured = {}

    def observer(entry, rows, errors):
        captured[entry["title"]] = {
            "entry": copy.deepcopy(entry),
            "errors": list(errors),
        }

    first_findings, first_section = pcbreview.run_pcb_review(
        "synthetic.epro2",
        rules=rules,
        units=[unit_one, unit_two],
        on_entry=observer,
    )
    assert set(captured) == {"PCB1", "Board1"}
    assert first_findings, "the synthetic rule should produce findings on a fresh run"
    assert first_section["boards"][0]["boardEndpoints"] == (
        pcbreview._offline_board_endpoints_summary(board_one)
    )

    first = captured["PCB1"]
    old_entry = copy.deepcopy(first["entry"])
    old_entry["boardEndpoints"] = _endpoints(total=0, by_net=[])
    checkpoint = {
        "title": "PCB1",
        "boardUuid": "board-1",
        "entry": old_entry,
        "ruleErrors": list(first["errors"]),
    }
    key = pcbreview.pcb_resume_keys([unit_one, unit_two])[0]
    assert key == "board-1"
    resume_input = {key: checkpoint}
    snapshot = copy.deepcopy(resume_input)

    resumed_findings, resumed_section = pcbreview.run_pcb_review(
        "synthetic.epro2",
        rules=rules,
        units=[unit_one, unit_two],
        resume_entries=resume_input,
    )
    assert resume_input == snapshot
    assert resume_input[key]["entry"]["boardEndpoints"] == _endpoints(
        total=0, by_net=[]
    )
    resumed_entry = resumed_section["boards"][0]
    live = pcbreview._offline_board_endpoints_summary(board_one)
    assert live["totalEndpoints"] > 0
    assert resumed_entry["boardEndpoints"] == live
    assert resumed_entry["boardEndpoints"] != snapshot[key]["entry"]["boardEndpoints"]
    assert {
        name: value
        for name, value in resumed_entry.items()
        if name != "boardEndpoints"
    } == {
        name: value
        for name, value in snapshot[key]["entry"].items()
        if name != "boardEndpoints"
    }
    assert resumed_entry["checksRun"] == first["entry"]["checksRun"] == [RULE_ID]
    assert len(resumed_section["boards"]) == 2

    # Baseline: the same resumed run with only the display recompute replaced.
    sentinel = {
        "version": 1,
        "totalEndpoints": 999,
        "endpoints": [],
        "byNet": [],
        "counts": {},
        "coverage": {},
    }
    monkeypatch.setattr(
        pcbreview,
        "_offline_board_endpoints_summary",
        lambda _board: copy.deepcopy(sentinel),
    )
    baseline_findings, baseline_section = pcbreview.run_pcb_review(
        "synthetic.epro2",
        rules=rules,
        units=[unit_one, unit_two],
        resume_entries={key: copy.deepcopy(checkpoint)},
    )
    baseline_entry = baseline_section["boards"][0]
    assert baseline_entry["boardEndpoints"] == sentinel
    assert resumed_findings and baseline_findings
    assert _finding_dump(resumed_findings) == _finding_dump(baseline_findings)
    assert resumed_section["rules_errored"] == baseline_section["rules_errored"]
    assert resumed_entry["checksRun"] == baseline_entry["checksRun"]
    assert {
        name: value
        for name, value in resumed_entry.items()
        if name != "boardEndpoints"
    } == {
        name: value
        for name, value in baseline_entry.items()
        if name != "boardEndpoints"
    }
