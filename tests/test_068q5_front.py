"""Synthetic contract tests for task 068 Q5: the result-derived one-minute front page."""

from __future__ import annotations

import copy
import re

from boardwise.engines import checkup as engine


BOARD_A = "BoardA"
BOARD_B = "BoardB"
HAN = re.compile(r"[\u4e00-\u9fff]")
EVIDENCE_LINK = re.compile(r"\[证据[^\]]*\]\(#review-finding-(\d+)\)")
RAW_ANCHOR = re.compile(r'id="review-finding-(\d+)"')


def _finding(
    rule_id: str,
    severity: str,
    *,
    board: str = BOARD_A,
    refs: tuple[str, ...] = (),
    message: str = "合成风险句。",
    **extra,
) -> dict:
    ref_list = list(refs)
    finding = {
        "rule_id": rule_id,
        "severity": severity,
        "message": message,
        "level": "L1-schematic",
        "refs": ref_list,
        "board": board,
        "target": {
            "component_ref": ref_list[0] if ref_list else "",
            "net_refs": [],
        },
    }
    finding.update(extra)
    return finding


def _report(
    findings: list[dict],
    *,
    pages_dropped: int = 0,
    pcb_checked: bool = True,
    selection_scope: dict | None = None,
) -> dict:
    """A two-board synthetic report, with no fixture or editor dependency."""
    counts = {"ERROR": 0, "WARN": 0, "INFO": 0}
    for finding in findings:
        severity = str(finding.get("severity") or "").upper()
        counts[severity] = counts.get(severity, 0) + 1
    return {
        "source": {"file": "synthetic.enet"},
        "model": {
            "boards": [
                {
                    "uuid": "ua",
                    "title": BOARD_A,
                    "pages": ["pa"],
                    "components": 10,
                    "nets": 5,
                },
                {
                    "uuid": "ub",
                    "title": BOARD_B,
                    "pages": ["pb"],
                    "components": 10,
                    "nets": 5,
                },
            ],
        },
        "pcb_review": {
            "boards": [
                {"title": "PCB-A", "boardUuid": "ua", "components": 10,
                 "copperLayers": 2, "checksRun": []},
                {"title": "PCB-B", "boardUuid": "ub", "components": 10,
                 "copperLayers": 2, "checksRun": []},
            ],
        },
        "modules": [],
        "summary": {
            "errorCount": counts["ERROR"],
            "warnCount": counts["WARN"],
            "infoCount": counts["INFO"],
            "errors": [],
        },
        "completion": {
            "verdict": "incomplete",
            "verdictWhy": ["合成样本保留未完成判定"],
            "unreviewedParts": 0,
            "warningsPendingTriage": 0,
            "coverage": {"pagesDropped": pages_dropped},
        },
        "drc": {
            "erc": {"checked": False, "reason": "synthetic"},
            "pcb": {
                "checked": pcb_checked,
                "summary": "已查" if pcb_checked else "未查",
            },
            "ruleset": {"checked": False, "reason": "synthetic"},
        },
        "selectionScope": selection_scope or {"decisions": []},
        "findings": findings,
        "needs_datasheet": [],
    }


def _assert_only_review_scope_added(before: dict, after: dict) -> None:
    """52b4810 documents `board_report_section` writing `report["reviewScope"]` in place
    before report.json is serialized (pinned by `test_rev1223_frontpage_scope.py`).
    Pin that exact contract without weakening the non-mutation check on every
    pre-existing key, and derive the added value independently.
    """
    assert set(after) - set(before) <= {engine.REVIEW_SCOPE_KEY}
    assert engine.REVIEW_SCOPE_KEY in after
    for key, value in before.items():
        assert after[key] == value, f"board_report_section mutated {key!r}"
    assert after[engine.REVIEW_SCOPE_KEY] == engine.review_scope_section(before)


def _front(report: dict) -> tuple[dict, dict, list[dict]]:
    section = engine.board_report_section(report)
    assert isinstance(section, dict)
    front = section["frontPage"]
    assert isinstance(front, dict)
    risks = front["risks"]
    assert isinstance(risks, list)
    assert len(risks) <= 5
    return section, front, risks


def _risk_at(risks: list[dict], index: int) -> dict:
    found = [risk for risk in risks if index in risk["indices"]]
    assert len(found) == 1, f"finding {index} should belong to exactly one front risk"
    return found[0]


def _assert_risk_shape(risk: dict, findings: list[dict]) -> None:
    for key in ("priority", "state", "owner", "action", "location", "summary"):
        assert isinstance(risk[key], str) and risk[key].strip(), key
    assert HAN.search(risk["action"]), "action must be non-empty Chinese"
    indices = risk["indices"]
    assert isinstance(indices, list) and indices
    assert all(type(index) is int for index in indices)
    assert len(indices) == len(set(indices))
    assert all(0 <= index < len(findings) for index in indices)
    assert type(risk["count"]) is int
    assert risk["count"] == len(indices)


def _raw_entries(markdown: str, count: int) -> dict[int, str]:
    matches = list(RAW_ANCHOR.finditer(markdown))
    assert len(matches) == count
    assert {int(match.group(1)) for match in matches} == set(range(count))
    entries: dict[int, str] = {}
    for position, match in enumerate(matches):
        end = matches[position + 1].start() if position + 1 < len(matches) else len(markdown)
        entries[int(match.group(1))] = markdown[match.end():end]
    return entries


def _assert_clickable(
    markdown: str, findings: list[dict], risks: list[dict], markers: dict[int, str]
) -> None:
    assert "[证据" in markdown
    entries = _raw_entries(markdown, len(findings))
    for index, marker in markers.items():
        assert marker in entries[index], f"raw anchor {index} must introduce findings[{index}]"
    targets = [int(value) for value in EVIDENCE_LINK.findall(markdown)]
    assert targets, "front risks need [证据](#review-finding-N) links"
    assert set(targets) <= set(range(len(findings)))
    for risk in risks:
        assert set(risk["indices"]) & set(targets), risk


def test_front_prioritizes_p0_unknown_p1_mappings_and_info_last():
    findings = [
        _finding("param-value-mpn-match", "WARN", refs=("R1",),
                 message="参数与料号不匹配。"),
        _finding("pcb-component-off-board", "WARN", refs=("J2",),
                 message="器件位于板框外。"),
        _finding("safety-insulation-open-question", "WARN", refs=("U3",),
                 message="安规证据待核。", priority="P0", status="UNKNOWN"),
        _finding("pcb-silk-designator", "INFO", refs=("R9",),
                 message="丝印提示。"),
    ]
    _, _, risks = _front(_report(findings))
    assert len(risks) == 4
    for risk in risks:
        _assert_risk_shape(risk, findings)

    p0 = _risk_at(risks, 2)
    assert p0["priority"] == "P0"
    assert p0["state"] == "UNKNOWN"
    assert BOARD_A in p0["location"] and "U3" in p0["location"]

    param = _risk_at(risks, 0)
    assert param["priority"] == "P1"
    assert param["state"] == "WARN"
    assert param["owner"] == "电路"
    assert BOARD_A in param["location"] and "R1" in param["location"]

    off_board = _risk_at(risks, 1)
    assert off_board["priority"] == "P1"
    assert off_board["state"] == "WARN"
    assert off_board["owner"] == "结构"
    assert BOARD_A in off_board["location"] and "J2" in off_board["location"]

    info = _risk_at(risks, 3)
    assert info["priority"] not in {"P0", "P1"}
    assert risks[0]["indices"] == [2]
    assert risks[-1]["indices"] == [3]
    assert {tuple(risk["indices"]) for risk in risks[1:3]} == {(0,), (1,)}
    assert all(risk["priority"] == "P1" for risk in risks[1:3])


def test_front_merges_exact_duplicates_not_other_boards_or_evidence():
    evidence_a = [{"kind": "measurement", "value": "10 mm"}]
    evidence_b = [{"kind": "measurement", "value": "11 mm"}]
    findings = [
        _finding("param-value-mpn-match", "WARN", refs=("R1",),
                 message="参数不一致。", evidence=evidence_a),
        _finding("param-value-mpn-match", "WARN", board=BOARD_B, refs=("R1",),
                 message="参数不一致。", evidence=evidence_a),
        _finding("param-value-mpn-match", "WARN", refs=("R1",),
                 message="参数不一致。", evidence=evidence_b),
        _finding("param-value-mpn-match", "WARN", refs=("R1",),
                 message="参数不一致。", evidence=evidence_a),
    ]
    findings[3] = copy.deepcopy(findings[0])
    _, _, risks = _front(_report(findings))
    assert len(risks) == 3
    for risk in risks:
        _assert_risk_shape(risk, findings)

    merged = _risk_at(risks, 0)
    assert merged["indices"] == [0, 3]
    assert merged["count"] == 2
    assert BOARD_A in merged["location"] and "R1" in merged["location"]

    other_board = _risk_at(risks, 1)
    assert other_board["indices"] == [1] and other_board["count"] == 1
    assert BOARD_B in other_board["location"] and "R1" in other_board["location"]

    other_evidence = _risk_at(risks, 2)
    assert other_evidence["indices"] == [2] and other_evidence["count"] == 1
    assert BOARD_A in other_evidence["location"] and "R1" in other_evidence["location"]


def test_front_caps_risks_at_five_and_keeps_all_raw_findings():
    findings = [
        _finding("param-value-mpn-match", "WARN", refs=(f"R{index}",),
                 message=f"风险明细-{index}。")
        for index in range(7)
    ]
    report = _report(findings)
    section, _, risks = _front(report)
    assert len(risks) == 5
    seen: set[int] = set()
    for risk in risks:
        _assert_risk_shape(risk, findings)
        assert len(risk["indices"]) == 1
        index = risk["indices"][0]
        assert index not in seen
        seen.add(index)
        assert BOARD_A in risk["location"]
        assert any(f"R{candidate}" in risk["location"] for candidate in range(7))
    assert seen <= set(range(7))

    markdown = engine.render_board_report(report, section)
    entries = _raw_entries(markdown, len(findings))
    for index in range(len(findings)):
        assert f"风险明细-{index}" in entries[index]


def test_front_shows_warn_location_owner_before_bulk_duplicates_and_jumps_zero_based():
    findings = [
        _finding("pcb-silk-designator", "INFO", refs=("R20",),
                 message="重复提示 MARKER-DUP-80。")
        for _ in range(80)
    ]
    findings.append(
        _finding("param-value-mpn-match", "WARN", refs=("R1",),
                 message="优先处理 MARKER-WARN-80。")
    )
    report = _report(findings)
    section, _, risks = _front(report)
    warn = _risk_at(risks, 80)
    duplicate = _risk_at(risks, 0)
    assert warn["priority"] == "P1"
    assert warn["state"] == "WARN"
    assert warn["owner"] == "电路"
    assert "R1" in warn["location"] and BOARD_A in warn["location"]
    assert HAN.search(warn["action"])
    assert duplicate["indices"] == list(range(80))
    assert duplicate["count"] == 80
    assert risks[0]["indices"] == [80]
    assert risks[-1]["indices"] == list(range(80))

    markdown = engine.render_board_report(report, section)
    assert "一分钟" in markdown
    minute = markdown.index("一分钟")
    first_raw_anchor = markdown.index('id="review-finding-')
    assert minute < first_raw_anchor
    first_screen = markdown[minute:first_raw_anchor]
    assert "R1" in first_screen and "电路" in first_screen

    markers = {index: "MARKER-DUP-80" for index in range(80)}
    markers[80] = "MARKER-WARN-80"
    _assert_clickable(markdown, findings, risks, markers)


def test_unattributed_finding_is_actionable_and_has_a_working_anchor():
    findings = [
        _finding("pcb-component-off-board", "WARN", board="BoardZ", refs=("U9",),
                 message="未归属明细 MARKER-UNASSIGNED。"),
    ]
    report = _report(findings)
    section, _, risks = _front(report)
    risk = _risk_at(risks, 0)
    _assert_risk_shape(risk, findings)
    assert risk["indices"] == [0]
    assert "U9" in risk["location"]
    assert HAN.search(risk["action"])

    markdown = engine.render_board_report(report, section)
    _assert_clickable(markdown, findings, risks, {0: "MARKER-UNASSIGNED"})


def test_gaps_disclose_dropped_pages_and_unchecked_pcb_drc_without_changing_verdict():
    gapped = _report([], pages_dropped=3, pcb_checked=False)
    base = _report([], pages_dropped=0, pcb_checked=True)
    snapshot = copy.deepcopy(gapped)
    section, front, risks = _front(gapped)
    _assert_only_review_scope_added(snapshot, gapped)
    assert risks == []
    gaps = front["gaps"]
    assert isinstance(gaps, list) and gaps
    assert all(isinstance(gap, str) and gap.strip() and HAN.search(gap) for gap in gaps)
    assert any("页" in gap for gap in gaps)
    assert any(
        "PCB" in gap and "DRC" in gap
        and re.search(r"未查|未执行|未运行|未检查", gap)
        for gap in gaps
    )
    assert section["verdict"]["completionVerdict"] == "incomplete"
    assert section["verdict"]["canShip"] is False
    assert section["verdict"] == engine.board_report_section(base)["verdict"]

    markdown = engine.render_board_report(gapped, section)
    assert all(gap in markdown for gap in gaps)


def test_applied_once_selection_waiver_is_not_a_finding_and_keeps_r1_warn():
    findings = [
        _finding("param-value-mpn-match", "WARN", refs=("R1",),
                 message="原警告仍在 MARKER-R1-WARN。"),
    ]
    selection_scope = {
        "decisions": [
            {
                "part": "R1",
                "board": BOARD_A,
                "scope": "once",
                "state": "applied",
                "reason": "仅选型",
                "who": "tester",
                "when": "today",
            },
        ],
    }
    report = _report(findings, selection_scope=selection_scope)
    snapshot = copy.deepcopy(report)
    section, _, risks = _front(report)
    assert len(risks) == 1
    risk = _risk_at(risks, 0)
    _assert_risk_shape(risk, findings)
    assert risk["indices"] == [0] and risk["count"] == 1
    assert risk["state"] == "WARN"
    assert risk["priority"] == "P1"
    assert risk["owner"] == "电路"
    assert "R1" in risk["location"] and BOARD_A in risk["location"]

    markdown = engine.render_board_report(report, section)
    minute = markdown.index("一分钟")
    first_raw_anchor = markdown.index('id="review-finding-')
    first_screen = markdown[minute:first_raw_anchor]
    assert "WAIVED" in first_screen
    assert "本次" in first_screen
    assert "R1" in first_screen
    assert "WARN" in first_screen
    assert "MARKER-R1-WARN" in first_screen
    assert 0 in [int(value) for value in EVIDENCE_LINK.findall(first_screen)]
    _assert_clickable(markdown, findings, risks, {0: "MARKER-R1-WARN"})

    _assert_only_review_scope_added(snapshot, report)
    base_section = engine.board_report_section(_report(findings))
    assert section["verdict"] == base_section["verdict"]
