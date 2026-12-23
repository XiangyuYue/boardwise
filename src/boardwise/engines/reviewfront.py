"""Read-only first page of a checkup. All indices are into the same report."""

from __future__ import annotations

import html
import json
import re

from ..core.model import (
    TRUNCATED_BY_BLOCK_PORT,
    TRUNCATED_BY_CROSS_PAGE_DESIGNATOR,
    TRUNCATED_BY_DESIGNATOR,
)


# Triage suggestions only. A rule's result and the completion gate are independent.
_GUIDANCE = {
    "param-value-mpn-match": ("P1", "电路", "对照设计值与订货料号，确认应修正哪一项"),
    "conn-nc-and-must-connect": ("P1", "电路", "对照引脚表核实必接脚与悬空脚"),
    "pwr-domain-vs-range": ("P1", "电路", "对照上下电工况核实供电范围"),
    "pwr-cap-voltage-rating": ("P1", "电路", "对照瞬态峰值复核耐压余量"),
    "pcb-component-off-board": ("P1", "结构", "核对板框、器件外形与装配位置"),
    "pcb-keepout-violation": ("P1", "结构", "核对禁布区与装配边界"),
    "pcb-mcu-reset-boot": ("P1", "固件", "与电路工程师复核启动配置和复位时序"),
    "pcb-track-ampacity": ("P1", "电路", "核实最窄段、铜厚和连续电流"),
    "pcb-voltage-spacing": ("P1", "电路", "确认工况与绝缘要求，复核间距"),
    "decap-required-caps": ("P2", "电路", "核对供电脚附近的去耦配置"),
    "conn-duplicate-designators": ("P3", "电路", "逐页核对位号与装配清单"),
}
_RANK = {"P0": 0, "P1": 1, "P2": 2, "P3": 3, "INFO": 4}


def _location(finding: dict, chain: dict) -> str:
    target = finding.get("target") or {}
    refs = finding.get("refs") or [target.get("component_ref") or chain.get("refs")]
    parts = [finding.get("board") or chain.get("board"), finding.get("page") or chain.get("page"),
             *refs, *(target.get("net_refs") or [])]
    return " / ".join(dict.fromkeys(str(v) for v in parts if v and v != "未标注")) or "位置待核"


def _risks(report: dict) -> list[dict]:
    chains = {c.get("index"): c for c in report.get("location_chains") or []}
    groups = {}
    for index, finding in enumerate(report.get("findings") or []):
        location = _location(finding, chains.get(index, {}))
        # Merge only identical readings. Different evidence, boards and locations
        # must remain independently addressable even for the same rule and ref.
        key = (location, json.dumps(finding, ensure_ascii=False, sort_keys=True))
        if key in groups:
            groups[key]["indices"].append(index)
            groups[key]["count"] += 1
            continue
        rule = str(finding.get("rule_id") or "")
        severity = str(finding.get("severity") or "UNKNOWN").upper()
        state = str(finding.get("status") or severity).upper()
        priority, owner, action = _GUIDANCE.get(rule, (
            "P1" if severity == "ERROR" else "P2", "电路", "核对规则依据与原始读数，记录处置决定",
        ))
        if finding.get("priority") in _RANK:
            priority = finding["priority"]
        elif state == "INFO":
            priority, action = "INFO", "按需查阅提示与原始记录"
        if state == "UNKNOWN":
            action = "先补齐证据，再" + action
        groups[key] = {
            "priority": priority, "severity": severity, "state": state,
            "owner": owner, "action": action, "location": location, "rule": rule,
            "indices": [index], "count": 1,
            "summary": str(finding.get("message") or rule or "原始记录未给出描述"),
        }
    return sorted(groups.values(), key=lambda row: (
        row["state"] == "WAIVED", _RANK[row["priority"]],
        {"ERROR": 0, "WARN": 1, "UNKNOWN": 2}.get(row["severity"], 3), row["indices"][0],
    ))


def _coverage_gaps(report: dict, drc: dict) -> list[str]:
    gaps = [label for key, label in (("erc", "原理图 ERC 未查"), ("pcb", "PCB DRC 未查"),
                                    ("ruleset", "DRC 规则集未读"))
            if not (drc.get(key) or {}).get("checked")]
    coverage = (report.get("completion") or {}).get("coverage") or {}
    for key, label in (("parseIncomplete", "解析不完整"), ("modelEmpty", "工程为空"),
                       ("boardsEmpty", "空板"), ("pagesDropped", "页面丢失"),
                       ("rulesRefused", "规则未执行"), ("recordsDropped", "记录丢失"),
                       ("rulesErrored", "规则异常"), ("pcbReviewMissing", "缺 PCB 审查")):
        if coverage.get(key):
            gaps.append(label)
    evidence = (report.get("evidence") or {}).get("coverage") or {}
    for key, label in (("liveSchematic", "在线原理图"), ("archivePcb", "归档 PCB"),
                       ("livePcb", "在线 PCB"), ("schematicImage", "原理图图像"),
                       ("pcbImage", "PCB 图像"), ("datasheets", "器件手册")):
        if evidence.get(key) in ("unavailable", "missing", "partial", "unknown"):
            gaps.append(label + "证据不足")
    return gaps


def front_page(report: dict, drc: dict) -> dict:
    risks = _risks(report)
    gaps = _coverage_gaps(report, drc)
    plan = report.get("safetyPlan") or {}
    items = plan.get("items") or []
    if plan.get("enabled") is False:
        safety = "本次关闭，基础检查仍保留"
        gaps.append("安规专题未执行")
    elif not items:
        safety = "待指定依据，尚未检查"
        gaps.append("缺本轮安规依据")
    else:
        labels = {"fail": "未满足", "unknown": "缺证", "pending": "待确认", "planned": "未测量",
                  "excluded": "范围外", "pass": "满足计划项"}
        counts = {key: sum(item.get("status") == key for item in items) for key in labels}
        safety = "、".join(f"{labels[k]} {v} 项" for k, v in counts.items() if v)
        if any(counts[k] for k in ("unknown", "pending", "planned", "excluded")):
            gaps.append("安规有未核实或范围外项目")
    # Keep at most one low-priority reminder above the fold.
    selected = [r for r in risks if r["priority"] != "INFO"][:5]
    if len(selected) < 5 and not any(item.get("status") == "fail" for item in items):
        selected.extend([r for r in risks if r["priority"] == "INFO"][:1])
    front = {
        "risks": selected, "groupCount": len(risks), "gaps": gaps,
        "safety": safety, "safetyScope": plan.get("scope"),
        "selections": (report.get("selectionScope") or {}).get("decisions") or [],
    }
    # 1223: additive disclosure only. ``unproven_truncation_summary`` is a pure
    # read of the report's own ``source.unprovenNets``; when there is nothing
    # truncated to disclose the key is absent, so old/welded-only reports keep
    # the exact front-page shape and wording. Imported lazily because
    # ``engines.review`` imports ``engines.checkup``, which imports this module.
    from .review import unproven_truncation_summary

    truncation = unproven_truncation_summary(report)
    if truncation is not None:
        front["unprovenTruncation"] = truncation
    return front


def _unproven_truncation_lines(summary: dict) -> list[str]:
    """One additive first-page line for the truncation buckets, facts only."""
    buckets = summary.get("truncatedByReason")
    buckets = buckets if isinstance(buckets, dict) else {}

    def _count(value: object) -> int:
        return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0

    labels = (
        (TRUNCATED_BY_DESIGNATOR, "位号重复截断"),
        (TRUNCATED_BY_CROSS_PAGE_DESIGNATOR, "跨页重复位号截断"),
        (TRUNCATED_BY_BLOCK_PORT, "CBB 块端口截断"),
    )
    parts = [
        f"{label} {_count(buckets.get(key))} 个"
        for key, label in labels
        if _count(buckets.get(key))
    ]
    total = _count(summary.get("totalUnproven"))
    truncated = _count(summary.get("truncatedTotal"))
    other = _count(summary.get("other"))
    unclassified = _count(summary.get("unclassified"))
    detail = "、".join(parts) if parts else "无已识别的截断原因"
    extras = []
    if other:
        extras.append(f"其余未标注截断原因 {other} 个")
    if unclassified:
        extras.append(f"未知原因代码 {unclassified} 个")
    line = f"**未证明网的截断披露**　共 {total} 个未证明网名，其中截断 {truncated} 个（{detail}）"
    if extras:
        line += "；" + "、".join(extras)
    line += (
        "。仅作分桶披露，原 `unprovenNets` 计数与结论未改；"
        "披露≠逐脚连通已证。详见 `report.json` 的 `board_report.frontPage.unprovenTruncation`。"
    )
    return [line, ""]


def _text(value, limit: int = 120) -> str:
    text = " ".join(str(value or "").split())
    if len(text) > limit:
        text = text[:limit - 1] + "…"
    return re.sub(r"([\\`*_[\]|~])", r"\\\1", html.escape(text, quote=False))


def render_front(section: dict, report: dict) -> list[str]:
    front = section.get("frontPage")
    if not front:
        return []
    lines = ["### 一分钟审查", ""]
    if not front["groupCount"]:
        lines.extend(["本轮未列出规则发现，请同时核对下方覆盖缺口。", ""])
    for row in front["risks"]:
        index = row["indices"][0]
        repeat = f" · 共 {row['count']} 条" if row["count"] > 1 else ""
        label = row["priority"]
        if row["state"] != label:
            label += " · " + _text(row["state"])
        lines.append(
            f"- **{label}**　{_text(row['location'])}"
            f"　[证据 {index}](#review-finding-{index}){repeat}  \n"
            f"  {_text(row['summary'], 105)}  \n"
            f"  **{row['owner']}**　{row['action']}"
        )
    remaining = front["groupCount"] - len(front["risks"])
    if remaining:
        lines.append(f"- 另有 {remaining} 组，详见下方分板明细。")
    risk_end = len(lines)
    lines.extend(["", "优先级和分工供复核安排使用。UNKNOWN 表示证据不足，WAIVED 仅限明示范围。", ""])
    if front["gaps"]:
        lines.extend(["**未覆盖或缺证**　" + "、".join(front["gaps"]), ""])
    truncation = front.get("unprovenTruncation")
    if isinstance(truncation, dict):
        lines.extend(_unproven_truncation_lines(truncation))
    plan = report.get("safetyPlan") or {}
    link = "　[专题证据](#review-safety)" if plan else ""
    lines.extend([f"**产品安规**　{front['safety']}{link}。整机试验与认证须另核。", ""])
    pending = [item for item in plan.get("items") or []
               if item.get("status") in ("fail", "unknown", "pending", "planned")]
    pending.sort(key=lambda item: item["status"] != "fail")
    for item in pending[:3]:
        action = "电路复核间距及依据" if item.get("gap") else "整机试验负责人补充记录"
        check = next((pair for pair in (item.get("result") or {}).get("checks", [])
                      if pair.get("status") == "fail"), None)
        detail = ""
        if check:
            detail = (f"　{_text(check.get('netA'))} ↔ {_text(check.get('netB'))} 同层铜距 "
                      f"{check.get('distanceMm')} mm，计划下限 {item['gap']['minimumMm']} mm。")
        lines.append(f"- {_text(item['id'])} · {_text(item['risk'])}（{item['status']}）{detail}　{action}")
    if any(item.get("status") == "fail" for item in pending):
        lines = lines[:2] + lines[risk_end:] + [""] + lines[2:risk_end]
    questions = section.get("questions") or []
    selections = front["selections"]
    if selections:
        lines.extend(["", f"**选型决定**　共 {len(selections)} 条，仅影响自动索取选型资料。", ""])
        for row in selections[:4]:
            state = {"applied": "WAIVED", "changed": "依据已变", "inactive": "未应用",
                     "absent": "本轮无匹配"}.get(row.get("state"), "待核")
            scope = "本次有效" if row.get("scope") == "once" else "本工程"
            lines.append(f"- {state} · {scope} · {_text(row.get('board'))} {_text(row.get('part'))}"
                         f"　{_text(row.get('reason'))}（{_text(row.get('who'))}）")
        lines.append("")
        lines.append("全部决定、时间和撤销条件见 `report.json` 的 `selectionScope.decisions`。")
    if questions:
        lines.extend(["", f"**请集中确认**　共 {len(questions)} 项", ""])
        for question in questions[:5]:
            lines.append(f"- {_text(question['target'])}　{_text(question['request'])} · `{question['source']}`")
        if len(questions) > 5:
            lines.append(f"- 其余 {len(questions) - 5} 项见 `report.json` 的 `board_report.questions`。")
    return [*lines, "", "### 整板阅读顺序", ""]


def evidence_line(entry: dict, report: dict) -> str:
    index = entry.get("index")
    findings = report.get("findings") or []
    if not isinstance(index, int) or not 0 <= index < len(findings):
        return ""
    evidence = findings[index].get("evidence") or []
    if isinstance(evidence, list):
        evidence = " · ".join(map(str, evidence))
    return (f'  \n  `report.json → findings[{index}]`　'
            + (_text(evidence, 240) or "未附额外证据"))
