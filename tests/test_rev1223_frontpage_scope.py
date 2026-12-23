"""1223: front-page review scope disclosure + manufacturability quick index.

These are pure report-presentation readings: they add a top-level
``report["reviewScope"]`` data section and two front-page Markdown subsections,
without changing any rule severity/verdict or the ``conclusion`` contract.
"""

from __future__ import annotations

import json

from boardwise.engines.checkup import (
    CONCLUSION_KEYS,
    MANUFACTURABILITY_HEADING,
    REVIEW_SCOPE_HEADING,
    REVIEW_SCOPE_KEY,
    board_report_section,
    board_report_verdict,
    conclusion_section,
    manufacturability_buckets,
    render_board_report,
    review_scope_section,
)


def _finding(
    rule_id: str,
    *,
    severity: str = "INFO",
    ref: str = "U1",
    board: str = "板A",
    message: str = "m",
    evidence: list[str] | None = None,
) -> dict:
    return {
        "rule_id": rule_id,
        "severity": severity,
        "level": "L1-pcb-geometry",
        "message": message,
        "evidence": list(evidence or []),
        "board": board,
        "refs": [ref] if ref else [],
        "target": {"component_ref": ref, "net_refs": []},
    }


def _report(
    findings: list[dict] | None = None,
    *,
    boards: list[dict] | None = None,
    pcbs: list[dict] | None = None,
    cross: dict | None = None,
) -> dict:
    findings = list(findings or [])
    boards = (
        boards
        if boards is not None
        else [
            {"uuid": "ba", "title": "板A", "components": 12, "pages": ["p1"],
             "nets": 8}
        ]
    )
    pcbs = (
        pcbs
        if pcbs is not None
        else [{"title": "PCB-A", "boardUuid": "ba", "components": 12}]
    )
    errors = sum(1 for row in findings if str(row.get("severity")).upper() == "ERROR")
    warns = sum(1 for row in findings if str(row.get("severity")).upper() == "WARN")
    infos = sum(1 for row in findings if str(row.get("severity")).upper() == "INFO")
    report = {
        "source": {"project": {"name": "工程X"}},
        "model": {
            "boards": boards,
            "components": sum(int(row.get("components") or 0) for row in boards),
            "nets": 8,
        },
        "pcb_review": {"boards": pcbs},
        "modules": [],
        "findings": findings,
        "summary": {
            "errorCount": errors,
            "warnCount": warns,
            "infoCount": infos,
            "errors": [{"section": "findings"}] * errors,
        },
        "completion": {
            "verdict": "incomplete" if errors else "complete",
            "verdictWhy": [f"{errors} 项 ERROR"] if errors else [],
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
    if cross is not None:
        report["source"]["crossBoardNets"] = cross
    return report


def _front_block(rendered: str) -> str:
    """Only the two 1223 front-page blocks (scope + buckets)."""
    start = rendered.index(f"### {REVIEW_SCOPE_HEADING}")
    bucket = rendered.index(f"### {MANUFACTURABILITY_HEADING}", start)
    end = rendered.index("\n### ", bucket + 5)
    return rendered[start:end]


def test_single_board_scope_and_conclusion_contract_are_additive():
    report = _report([
        _finding("pcb-derating-package", severity="WARN", ref="R2",
                 message="R2 降额读数。"),
    ])
    baseline = board_report_verdict(report)["line"]
    summary_before = json.dumps(report["summary"], ensure_ascii=False, sort_keys=True)
    completion_before = json.dumps(report["completion"], ensure_ascii=False, sort_keys=True)

    section = board_report_section(report)
    conclusion = conclusion_section(report, verdict=section["verdict"])
    assert tuple(conclusion) == CONCLUSION_KEYS
    assert conclusion["oneLiner"] == baseline
    assert REVIEW_SCOPE_KEY in report
    assert REVIEW_SCOPE_KEY not in conclusion
    assert json.dumps(report["summary"], ensure_ascii=False, sort_keys=True) == summary_before
    assert json.dumps(report["completion"], ensure_ascii=False, sort_keys=True) == completion_before
    # Deterministic: re-deriving the report section reads the same inputs.
    scope = review_scope_section(report)
    assert report[REVIEW_SCOPE_KEY] == scope
    assert scope["scopeNote"].startswith("本次结论仅覆盖所列板卡；")

    rendered = render_board_report(report, section)
    assert f"### 整工程能不能投板：{baseline}" in rendered
    assert rendered.index(f"### {REVIEW_SCOPE_HEADING}") < rendered.index("### 基线（ERC / DRC）")
    assert rendered.index(f"### {MANUFACTURABILITY_HEADING}") < rendered.index("### 板：")


def test_single_board_scope_section_lists_board_and_pcb():
    report = _report([_finding("pcb-derating-package", severity="WARN", ref="R2")])
    scope = review_scope_section(report)
    assert [row["title"] for row in scope["boards"]] == ["板A"]
    assert scope["boards"][0]["componentCount"] == 12
    assert [doc["title"] for doc in scope["boards"][0]["pcbDocuments"]] == ["PCB-A"]
    assert scope["boards"][0]["crossBoard"] is False
    assert [row["title"] for row in scope["reviewedPcbDocuments"]] == ["PCB-A"]
    assert scope["unmatchedPcbDocuments"] == []
    assert scope["uncheckedBoards"] == []
    assert scope["crossBoardUnresolvedCount"] == 0

    rendered = render_board_report(report, board_report_section(report))
    block = _front_block(rendered)
    assert "已读板卡（1 块）" in block
    assert "板A" in block and "PCB-A" in block
    assert "PCB/原理图未配对项：无" in block
    assert "跨板同名网未证明组数：0" in block
    assert "本次结论仅覆盖所列板卡；未列出/未匹配的板卡不在本次结论范围内" in block

    # All five buckets still exist when empty, with the explicit caveat.
    buckets = manufacturability_buckets(report)
    assert buckets["allZero"] is True
    assert [row["count"] for row in buckets["buckets"]] == [0, 0, 0, 0, 0]
    assert "本次未发现这五类前置问题（不代表未列出项合格）" in block
    for label in ("同位号多符号/重号", "schematic-only", "PCB-only",
                  "值不一致", "AddIntoBom/不贴未决"):
        assert label in block


def test_multi_board_scope_lists_unmatched_pcb_and_forbids_whole_machine_extrapolation():
    boards = [
        {"uuid": "ba", "title": "板A", "components": 10, "pages": ["p1"], "nets": 5},
        {"uuid": "bb", "title": "板B", "components": 20, "pages": ["p2"], "nets": 7},
    ]
    pcbs = [
        {"title": "PCB-A", "boardUuid": "ba", "components": 10},
        {"title": "PCB-B", "boardUuid": "bb", "components": 20},
        {"title": "PCB-X", "boardUuid": "ghost", "components": 3},
    ]
    cross = {
        "boards": [{"uuid": "ba", "title": "板A"}, {"uuid": "bb", "title": "板B"}],
        "count": 1,
        "nets": [{
            "name": "GND",
            "instances": [
                {"boardUuid": "ba", "boardTitle": "板A", "netName": "GND"},
                {"boardUuid": "bb", "boardTitle": "板B", "netName": "GND"},
            ],
            "evidenceLevel": "E0",
            "reason": "welded-by-name",
            "merged": False,
        }],
        "nonAddressablePages": [],
        "note": "1 个网名出现在多于一块板上：跨板连通性未证明",
    }
    report = _report([], boards=boards, pcbs=pcbs, cross=cross)
    baseline = board_report_verdict(report)["line"]
    scope = review_scope_section(report)
    assert [row["title"] for row in scope["boards"]] == ["板A", "板B"]
    assert all(row["crossBoard"] is True for row in scope["boards"])
    assert [row["title"] for row in scope["reviewedPcbDocuments"]] == ["PCB-A", "PCB-B"]
    assert [(row["kind"], row["title"]) for row in scope["unmatchedPcbDocuments"]] == [
        ("pcb", "PCB-X")
    ]
    assert scope["crossBoardUnresolvedCount"] == 1
    assert "不得将单板结论外推为整机结论" in scope["scopeNote"]

    section = board_report_section(report)
    rendered = render_board_report(report, section)
    block = _front_block(rendered)
    assert "已读板卡（2 块）" in block
    assert "板A" in block and "板B" in block
    assert "PCB/原理图未配对项（1）" in block and "PCB-X" in block
    assert "跨板同名网未证明组数：1" in block
    assert "merged:false" in block
    assert "merged:true" not in block
    assert "不得将单板结论外推为整机结论" in block
    assert conclusion_section(report, verdict=section["verdict"])["oneLiner"] == baseline


def test_bucket_classification_counts_truncation_and_unclear_direction():
    findings = [
        _finding("conn-duplicate-designators", severity="ERROR", ref=f"DUP{i}",
                 message=f"DUP{i} 位号重复。")
        for i in range(1, 13)
    ]
    # Exact message shapes from rules/pcb/footprint.py::FootprintConsistency.
    findings += [
        _finding(
            "pcb-footprint-consistency", severity="ERROR", ref="C17",
            message=(
                "C17 在原理图 板A 上有、PCB PCB-A 上没摆：这块板没有实现"
                "原理图的这颗件（conn-library-pins 的同一口径：板级对称漂移按 ERROR 报）"
            ),
            evidence=["C17 has no COMPONENT record in PCB document PCB-A"],
        ),
        _finding(
            "pcb-footprint-consistency", severity="ERROR", ref="C18",
            message=(
                "C18 在 PCB PCB-A 上、原理图 板A 上没有：板子摆了一颗原理图"
                "不认的件（conn-library-pins 的同一口径：板级对称漂移按 ERROR 报）"
            ),
            evidence=["C18 is not declared by the schematic board 板A"],
        ),
        _finding(
            "pcb-footprint-consistency", severity="INFO", ref="C19",
            message="板A：封装对账未做——PCB 文档的 META 没有 board 字段。",
        ),
        _finding(
            "param-value-mpn-match", severity="WARN", ref="R1",
            message="R1 板上值 10k 与 MPN 解码值不一致。",
        ),
        _finding("pcb-derating-package", severity="INFO", ref="R2",
                 message="不相关规则。"),
    ]
    report = _report(findings)
    buckets = manufacturability_buckets(report)
    counts = {row["label"]: row["count"] for row in buckets["buckets"]}
    assert list(counts) == [
        "同位号多符号/重号",
        "原理图有、PCB 无（schematic-only）",
        "PCB 有、原理图无（PCB-only）",
        "值不一致",
        "AddIntoBom/不贴未决",
    ]
    assert counts["同位号多符号/重号"] == 12
    assert counts["原理图有、PCB 无（schematic-only）"] == 1
    assert counts["PCB 有、原理图无（PCB-only）"] == 1
    assert counts["值不一致"] == 1
    assert counts["AddIntoBom/不贴未决"] == 0
    assert buckets["directionUnclear"]["count"] == 1
    by_label = {row["label"]: row for row in buckets["buckets"]}
    assert by_label["原理图有、PCB 无（schematic-only）"]["rows"][0]["ref"] == "C17"
    assert by_label["PCB 有、原理图无（PCB-only）"]["rows"][0]["ref"] == "C18"
    assert by_label["值不一致"]["rows"][0]["ref"] == "R1"
    assert buckets["directionUnclear"]["rows"][0]["ref"] == "C19"
    dup = by_label["同位号多符号/重号"]
    assert dup["shown"] == 10 and dup["remaining"] == 2
    assert "其余见 findings（共 12 条，此处列前 10 条）" in render_board_report(
        report, board_report_section(report)
    )

    block = _front_block(render_board_report(report, board_report_section(report)))
    assert "- 同位号多符号/重号：12 条" in block
    assert "- 原理图有、PCB 无（schematic-only）：1 条" in block
    assert "- PCB 有、原理图无（PCB-only）：1 条" in block
    assert "- 值不一致：1 条" in block
    assert "- AddIntoBom/不贴未决：0（当前规则未单独判定 AddIntoBom，见说明）" in block
    assert "DUP10" in block and "DUP11" not in block and "DUP12" not in block
    assert "方向待确认（未计入 schematic-only / PCB-only）：1 条" in block
    assert "param-value-mpn-match" in block and "跨视图值对账不在本桶计数内" in block


def test_front_page_escapes_html_links_and_newlines_in_board_and_finding_text():
    bad_board = "板A<script>alert(1)</script>"
    bad_pcb = "PCB[x](javascript:alert(1))\n## 伪标题"
    bad_ref = "<script>Ref()[x](javascript:alert(2))"
    bad_msg = "坏消息\n## 伪章节 [x](javascript:alert(3)) <img src=x onerror=alert(4)>"
    report = _report(
        [_finding("conn-duplicate-designators", severity="ERROR", ref=bad_ref,
                  message=bad_msg, board=bad_board)],
        boards=[{"uuid": "ba", "title": bad_board, "components": 2, "pages": ["p1"]}],
        pcbs=[{"title": bad_pcb, "boardUuid": "ba", "components": 2}],
    )
    block = _front_block(render_board_report(report, board_report_section(report)))
    assert "<script>" not in block
    assert "<img" not in block
    assert "[x](" not in block
    assert "\n## 伪标题" not in block and "\n## 伪章节" not in block
    assert "\\n## 伪标题" in block
    # _first_sentence flattens a finding message's newlines to a space first.
    assert "坏消息 ## 伪章节" in block
    assert "&lt;script&gt;" in block
    # Scope and bucket sections keep their headings even with hostile values.
    assert f"### {REVIEW_SCOPE_HEADING}" in block
    assert f"### {MANUFACTURABILITY_HEADING}" in block


def test_written_report_json_carries_review_scope_without_touching_conclusion(
    tmp_path,
):
    from boardwise import cli

    report = _report([_finding("conn-duplicate-designators", severity="ERROR",
                               ref="U1", message="U1 位号重复。")])
    baseline = board_report_verdict(report)["line"]
    out = tmp_path / "out"
    cli._write_checkup_report(out, report)
    written = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert REVIEW_SCOPE_KEY in written
    assert written[REVIEW_SCOPE_KEY] == review_scope_section(written)
    assert tuple(written["conclusion"]) == CONCLUSION_KEYS
    assert written["conclusion"]["oneLiner"] == baseline
    assert "conclusion" not in written[REVIEW_SCOPE_KEY]
