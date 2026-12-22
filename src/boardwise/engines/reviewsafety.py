"""Agent-directed safety scope for the human review summary, never a board verdict."""

from __future__ import annotations

import csv
import hashlib
import math
import re
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

from ..core.measuremath import MAX_OUTPUT_QUERIES
from ..core.runmanifest import sha256_file
from . import hunt, pcbreview
from .checkup import SAFETY_DEFAULT, SAFETY_HEADING, _md_code
from .officialcli import payload_sha256
from .reviewfinalize import split_markdown_row


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _add_gap_pairs(pairs: int, gap: object) -> int:
    table = pcbreview.validate_safety_gap_table(gap)
    pairs += len(table["groupA"]) * len(table["groupB"])
    if pairs > MAX_OUTPUT_QUERIES:
        raise ValueError(f"plan exceeds {MAX_OUTPUT_QUERIES} net pairs")
    return pairs


def _validate(plan: object) -> None:
    if (not isinstance(plan, dict) or plan.get("schema") != "boardwise.safetyPlan/1"
            or plan.keys() - {"schema", "enabled", "items", "only"}
            or not isinstance(plan.get("enabled", True), bool)):
        raise ValueError("expected boardwise.safetyPlan/1 with optional enabled, items, only")
    items = plan.get("items", [])
    if not isinstance(items, list):
        raise ValueError("items must be an array")
    ids = set()
    pairs = 0
    for item in items:
        if (not isinstance(item, dict) or not _text(item.get("id"))
                or item["id"] in ids or not _text(item.get("risk"))):
            raise ValueError("each item needs a distinct id and a risk")
        ids.add(item["id"])
        if item.keys() == {"id", "risk", "pending"} and _text(item["pending"]):
            continue
        if (item.keys() != {"id", "risk", "gap", "confirmed"}
                or not isinstance(item["confirmed"], bool)):
            raise ValueError("each item needs either pending text or a gap and a boolean confirmed")
        pairs = _add_gap_pairs(pairs, item["gap"])
    if "only" in plan:
        only = plan["only"]
        if (not isinstance(only, list) or not only
                or any(not _text(key) or key not in ids for key in only) or len(set(only)) != len(only)):
            raise ValueError("only must name a non-empty subset of distinct item ids")


def _quote(value: str) -> str:
    # The summary reader also treats Unicode line separators as heading boundaries.
    return _md_code(" ".join(value.splitlines()))


# A candidate is a whole, positive lower-bound statement. Never infer the
# operator from a number elsewhere in a paragraph, or borrow a nearby condition.
_CSV_HEADER = ["clause", "condition", "metric", "operator", "value", "unit"]
_METRIC = r"同层铜间距|same-layer copper gap"
_MINIMUM = r">=|≥|不小于|不低于|至少|at least"
_CLAUSE_NUMBER = r"(?:[A-Z]\.)?[0-9]+(?:\.[0-9]+)*|第[0-9]+(?:\.[0-9]+)*条"
_PREFIX = (
    r"(?:#{1,6}\s+|[-*]\s+)?(?:条款\s*|Clause\s+)?"
    rf"(?P<clause>{_CLAUSE_NUMBER})"
    # Require a separator; never reinterpret the .2 of an incomplete 7.2 as a condition.
    r"(?:\s*[:：]\s*|\s+|(?=\[))"
)
_LIMIT = (
    rf"(?:{_METRIC})\s*(?:应|shall be\s+)?(?:{_MINIMUM})\s*"
    r"(?P<value>[0-9]+(?:\.[0-9]+)?)\s*(?-i:mm)[.。]?"
)
_STATEMENT = re.compile(
    _PREFIX + r"(?:\[(?P<bracket>[^\[\]]+)\]|(?P<when>[^\s\[\],，;；。:：][^\[\],，;；。]*)[,，])\s*"
    + _LIMIT, re.I,
)
_CLAUSE_ONLY = re.compile(_PREFIX + r"\[(?P<bracket>[^\[\]]+)\]", re.I)
_LIMIT_ONLY = re.compile(_LIMIT, re.I)
_CLUE = re.compile(r"间距|间隙|爬电|耐压|绝缘|温升|\b(?:gap|clearance|creepage|withstand|spacing|insulation|mm)\b", re.I)
_VALUE = re.compile(r"[0-9]+(?:\.[0-9]+)?")
_SAME_AS_ABOVE = re.compile(r"同上|same as above", re.I)
_PLACEHOLDER = re.compile(r"[-—–~/〃]+|n/?a|待定|未知|tbd|unknown|ditto|同上[。.]|same as above\.", re.I)
_FOOTNOTE = re.compile(r"[*＊†‡]|[①-⑳]|\[\s*\d+\s*\]|（\s*\d+\s*）|\(\s*\d+\s*\)")
_NEGATIVE = re.compile(r"不适用|除外|例外|不含|除[^，,。;；]*外|\bexcept(?:ion)?\b|not applicable|exclud(?:ed|ing)", re.I)
_NOTE_LINE = re.compile(
    r"^\s*(?:[-*]\s+)?(?:表注|注|备注|说明|Notes?|NB|例外|Except(?:ions?)?)\s*\d*\s*[:：]", re.I)
_LABELS = {
    "条款": "clause", "工况": "condition", "项目": "metric", "判据": "operator",
    "限值": "value", "单位": "unit", "备注": "note",
    **{name: name for name in _CSV_HEADER}, "note": "note",
}
_MATRIX_COND = re.compile(r"^(?:工况|condition)\s*[:：]\s*(?P<name>\S(?:.*\S)?)$", re.I)
_SEPARATOR = re.compile(r"^:?-{3,}:?$")
_REASON_BAD = "非明确的同层铜间距下限，或条款、工况、单位待核。"
_REASON_ORPHAN = "孤立“同上”：上一行没有明确工况，不能继承，待核。"
_REASON_ROW_NOTE = "该行带备注或脚注符号，不能作为候选，待核。"
_REASON_TABLE_NOTE = "表注或例外影响范围不明，整表不可选，请人工核对。"
_REASON_PROSE_NOTE = "后置表注或例外影响范围不明，该条文不可选，请人工核对。"
_REASON_HEADER = "表格缺少可识别的表头或列数不符，待核。"
_PdfText = Callable[[Path], tuple[str, str]]

# Ask in this order, and only from the candidate's own condition. A source
# threshold, a neighbouring column or appliesWhen never supplies an answer.
_CONDITION_SPECS = (
    ("workingVoltageV", "工作电压", "V", re.compile(
        r"工作电压|(?i:\b(?:working|operating)\s+voltage\b)")),
    ("pollutionDegree", "污染等级", "", re.compile(
        r"污染等级|污染度|\bpollution\s+degree\b|(?a:\bPD\s*[1-4]\b)", re.I)),
    ("insulationType", "绝缘类型", "", re.compile(
        r"(?:基本|附加|双重|加强|功能)绝缘|绝缘类型|绝缘种类|\binsulation\s+type\b"
        r"|\b(?:basic|supplementary|double|reinforced|functional)\s+insulation\b", re.I)),
    ("altitudeM", "海拔", "m", re.compile(r"海拔|(?i:\baltitude\b)")),
)
_CONDITION_PROMPTS = {
    "workingVoltageV": "该产品实际工作电压（working voltage）是多少？填写正数，单位 V（伏特）。",
    "pollutionDegree": "该产品实际污染等级（pollution degree）是多少？填写 1 到 4 的整数。",
    "insulationType": ("该产品实际绝缘类型是什么？填写基本、附加、双重、加强或功能绝缘"
                       "（basic/supplementary/double/reinforced/functional insulation）。"),
    "altitudeM": "该产品最高使用海拔是多少米？请填数值，单位 m，0 表示海平面。",
}
_INSULATION_VALUES = (
    {name for root in ("基本", "附加", "双重", "加强", "功能")
     for name in (root, root + "绝缘")}
    | {name for root in ("basic", "supplementary", "double", "reinforced", "functional")
       for name in (root, root + " insulation")}
)


def _loc(page: int, line: int, quote: str) -> dict:
    return {"id": f"P{page}L{line}", "page": page, "line": line, "quote": quote}


def _minimum(value: str) -> float | None:
    if len(value) > 64 or not _VALUE.fullmatch(value):
        return None
    # 068A compares Decimal(str(minimumMm)). A rounded JSON float must not
    # silently turn a stricter source limit into equality at that boundary.
    minimum = float(value)
    if minimum <= 0 or Decimal(str(minimum)) != Decimal(value):
        return None
    return minimum


def _condition_ok(condition: str) -> bool:
    """An explicit condition a human can read; never a reference or a placeholder."""
    return bool(condition and "\ufffd" not in condition and "\0" not in condition
                and not _SAME_AS_ABOVE.fullmatch(condition) and not _PLACEHOLDER.fullmatch(condition)
                and not _NEGATIVE.search(condition) and not _FOOTNOTE.search(condition)
                and not _NOTE_LINE.match(condition))


def _questions(row: dict, answers: object) -> list[dict]:
    """Check the answers against this row and ask once for each missing fact."""
    if not isinstance(answers, dict):
        raise ValueError("conditions must be an object")
    required = [field for field, _, _, pattern in _CONDITION_SPECS
                if pattern.search(row["condition"])]
    _validate_conditions(answers, required)
    return [{"id": row["id"], "field": field, "prompt": _CONDITION_PROMPTS[field]}
            for field in required if field not in answers]


def _conditions_text(conditions: dict) -> str:
    """Chinese labels, supplied value and unit; never a verdict about a match."""
    return "、".join(f"{label} {conditions[field]}" + (f" {unit}" if unit else "")
                    for field, label, unit, _ in _CONDITION_SPECS if field in conditions)


def _is_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return isinstance(value, int) or math.isfinite(value)


def _validate_conditions(value: dict, required: list[str]) -> None:
    """Missing keys are questions. Supplied keys must carry actual product values."""
    extra = value.keys() - set(required)
    if extra:
        raise ValueError("conditions may only carry what this candidate requires: "
                         + ", ".join(sorted(extra)))
    for field, actual in value.items():
        if field == "workingVoltageV":
            if not _is_number(actual) or actual <= 0:
                raise ValueError("workingVoltageV must be a positive finite number")
        elif field == "pollutionDegree":
            if (not isinstance(actual, int) or isinstance(actual, bool)
                    or not 1 <= actual <= 4):
                raise ValueError("pollutionDegree must be an integer from 1 to 4")
        elif field == "insulationType":
            if not _text(actual) or actual.casefold() not in _INSULATION_VALUES:
                raise ValueError("insulationType must be basic, supplementary, double, "
                                 "reinforced or functional insulation")
        elif field == "altitudeM" and not _is_number(actual):
            raise ValueError("altitudeM must be a finite number")


def _header_layout(cells: list[str]) -> tuple[dict[str, int], list[tuple[str, int]]] | None:
    """Map both layouts to original physical indices, never compacting a bad column."""
    mapping: dict[str, int] = {}
    conditions = []
    for index, cell in enumerate(cells):
        match = _MATRIX_COND.fullmatch(cell.strip())
        if match:
            conditions.append((match["name"], index))
            continue
        key = _LABELS.get(cell.strip().lower())
        if key is None or key in mapping:
            return None
        mapping[key] = index
    if conditions:
        if (mapping.keys() != {"clause", "metric", "operator", "unit"} or len(conditions) < 2
                or len({name.casefold() for name, _ in conditions}) != len(conditions)):
            return None
    elif mapping.keys() - {"note"} != set(_CSV_HEADER):
        return None
    return mapping, conditions


def _csv_cells(line: str, number: int) -> list[str]:
    try:
        return next(csv.reader([line], strict=True))
    except csv.Error as exc:
        raise ValueError(f"CSV line {number}: expected one record per line") from exc


def _standalone_note(line: str) -> bool:
    # A separate clause with its own exception does not qualify the previous clause.
    return bool(_NOTE_LINE.match(line) or (_NEGATIVE.search(line) and not re.match(_PREFIX, line.strip(), re.I)))


def _table_note(cells: list[str], mapping: dict[str, int]) -> bool:
    # A dedicated remarks cell qualifies just its data row, unlike a standalone note.
    content = [cell for cell in cells if cell.strip()]
    if len(content) == 1:
        return _standalone_note(content[0])
    local = ("note" in mapping and len(cells) == len(mapping)
             and re.fullmatch(_CLAUSE_NUMBER, cells[mapping["clause"]].strip()))
    return any(_NOTE_LINE.match(cell) for i, cell in enumerate(cells) if not local or i != mapping["note"])


def _extract_table(page: int, lines: list[str], start: int, records: list[list[str]],
                   candidates: list[dict], unresolved: list[dict], *, csv_file: bool = False) -> None:
    layout = _header_layout(records[0]) if records else None
    if layout is None:
        if csv_file:
            raise ValueError("expected CSV header: " + ",".join(_CSV_HEADER)
                             + " or 条款,工况,项目,判据,限值,单位（可带备注）"
                             + " or 条款,项目,判据,单位,工况:<名称>,…（至少两个工况）")
        for i in range(start, start + len(records)):
            unresolved.append({**_loc(page, i + 1, lines[i]), "reason": _REASON_HEADER})
        return

    mapping, matrix = layout
    header = _loc(page, start + 1, lines[start])
    legacy = csv_file and lines[start] == ",".join(_CSV_HEADER)
    # Decide scope before emitting anything, including conflicts and selectable ids.
    blocked = (not csv_file and _note_follows(lines, start + len(records))) or any(
        _table_note(cells, mapping) for cells in records[1:])
    previous = None
    for offset, cells in enumerate(records[1:], 1):
        prior, previous = previous, None  # even a rejected or blank row breaks inheritance
        index = start + offset
        if not lines[index].strip():
            continue
        loc = _loc(page, index + 1, lines[index])
        if (not csv_file and offset == 1 and len(cells) == len(records[0])
                and all(_SEPARATOR.fullmatch(c.strip()) for c in cells)):
            continue
        if blocked or len(cells) != len(records[0]):
            unresolved.append({**loc, "reason": _REASON_TABLE_NOTE if blocked else _REASON_HEADER})
            continue
        fields = {name: cells[i].strip() for name, i in mapping.items()}
        if fields.get("note"):
            unresolved.append({**loc, "reason": _REASON_ROW_NOTE})
            continue
        if (not re.fullmatch(_CLAUSE_NUMBER, fields["clause"])
                or not re.fullmatch(_METRIC, fields["metric"], re.I)
                or not re.fullmatch(_MINIMUM, fields["operator"], re.I) or fields["unit"] != "mm"):
            unresolved.append({**loc, "reason": _REASON_BAD})
            continue

        for condition, col in matrix or [(fields["condition"], mapping["value"])]:
            cell = dict(loc)
            support = [header]
            if matrix:
                cell["id"] += f"C{col + 1}"
            elif _SAME_AS_ABOVE.fullmatch(condition):
                if prior is None:
                    unresolved.append({**cell, "reason": _REASON_ORPHAN})
                    continue
                condition, origin = prior
                support.append(origin)
            minimum = _minimum(cells[col].strip())
            if minimum is None or not _condition_ok(condition):
                unresolved.append({**cell, "reason": _REASON_BAD})
                continue
            if not matrix and len(support) == 1:
                previous = condition, loc
            # Preserve the evidence hashed in existing six-column CSV approvals.
            if not legacy or len(support) > 1:
                cell.update(column=col + 1, support=support)
            candidates.append({**cell, "clause": fields["clause"], "condition": condition,
                               "minimumMm": minimum, "unit": "mm"})


def _source_pages(path: Path, pdf_text: _PdfText) -> tuple[str, list[str]]:
    suffix = path.suffix.lower()
    if (suffix not in {".pdf", ".txt", ".md", ".csv"} or path.as_posix().startswith("//")
            or not path.is_file()):
        raise ValueError("expected a local .pdf, .txt, .md or .csv source")
    if suffix != ".pdf":
        raw = path.read_bytes()
        text = raw.decode("utf-8-sig")
        if "\0" in text:
            raise ValueError("expected UTF-8 source text")
        return hashlib.sha256(raw).hexdigest(), [text]

    digest = sha256_file(path)
    marked, _ = pdf_text(path)
    if sha256_file(path) != digest:
        raise ValueError("PDF changed during extraction")
    pages = hunt.extract_pages(marked)
    markers = [line.strip() for line in marked.splitlines() if re.fullmatch(r"<<<page \d+>>>", line.strip())]
    if not pages or markers != [f"<<<page {n}>>>" for n in range(1, len(pages) + 1)]:
        raise ValueError("missing or ambiguous PDF page markers")
    return digest, pages


def _note_follows(lines: list[str], index: int) -> bool:
    while index < len(lines) and not lines[index].strip():
        index += 1
    if index == len(lines):
        return False
    cells = split_markdown_row(lines[index])
    return _standalone_note(lines[index]) if cells is None else _table_note(cells, {})


def _extract_text_page(page: int, lines: list[str], candidates: list[dict],
                       unresolved: list[dict]) -> None:
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if not line:
            index += 1
            continue
        start = index
        if line.startswith("|"):
            records = []
            while index < len(lines) and (cells := split_markdown_row(lines[index])) is not None:
                if records and _header_layout(cells) is not None:
                    break  # a repeated or reordered header starts a fresh table
                records.append(cells)
                index += 1
            _extract_table(page, lines, start, records, candidates, unresolved)
            continue
        location = _loc(page, index + 1, lines[index])
        index += 1
        if _standalone_note(line):
            unresolved.append({**location, "reason": "表注或例外，请人工核对适用范围。"})
            continue
        first = _CLAUSE_ONLY.fullmatch(line)
        if first and index < len(lines) and _LIMIT_ONLY.fullmatch(lines[index].strip()):
            location["support"] = [_loc(page, index + 1, lines[index])]
            line += " " + lines[index].strip()
            index += 1
        match = _STATEMENT.fullmatch(line)
        if not match:
            if first or _CLUE.search(line):
                unresolved.append({**location, "reason": _REASON_BAD})
            continue
        condition = (match["bracket"] or match["when"]).strip()
        minimum = _minimum(match["value"])
        if _note_follows(lines, index):
            unresolved.append({**location, "reason": _REASON_PROSE_NOTE})
        elif minimum is None or not _condition_ok(condition):
            unresolved.append({**location, "reason": _REASON_BAD})
        else:
            candidates.append({**location, "clause": match["clause"], "condition": condition,
                               "minimumMm": minimum, "unit": "mm"})


def _extract_source(path: Path, pdf_text: _PdfText) -> dict:
    digest, pages = _source_pages(path, pdf_text)
    table = path.suffix.lower() == ".csv"
    candidates, unresolved = [], []
    for page, text in enumerate(pages, 1):
        lines = text.splitlines()
        if table:
            records = [_csv_cells(line, n) for n, line in enumerate(lines, 1)]
            _extract_table(page, lines, 0, records, candidates, unresolved, csv_file=True)
            continue
        if not text.strip() or text.startswith(f"(page {page} failed to extract:"):
            unresolved.append({"page": page, "reason": "本页无可读正文，请人工核对原件。"})
            continue
        _extract_text_page(page, lines, candidates, unresolved)
    if not candidates and not unresolved:
        unresolved.append({"reason": "未识别可测条款，请人工核对原件和格式。"})
    # Flag only literal matches. Different wording may still describe the same
    # operating point, and a human must decide which requirement applies.
    conditions: dict[str, list[dict]] = {}
    for row in candidates:
        conditions.setdefault(row["condition"], []).append(row)
    conflicts = [
        {"condition": condition, "limits": {r["id"]: r["minimumMm"] for r in rows}}
        for condition, rows in conditions.items() if len({r["minimumMm"] for r in rows}) > 1
    ]
    result = {
        "schema": "boardwise.safetySource/1", "fileName": path.name, "sourceSha256": digest,
        "candidates": candidates, "unresolved": unresolved, "possibleConflicts": conflicts,
        "notice": "仅为候选，未确认适用性，未测量。请对照原件检查版本、工况、冲突、表注和遗漏。",
    }
    questions = [question for row in candidates for question in _questions(row, {})]
    if questions:
        result["questions"] = questions
    return result


_STATUS = {
    "planned": "拟核对，尚未执行", "pending": "待补证，尚未检查", "excluded": "范围外，未查",
    "off": "按要求未查", "pass": "达到所给下限", "fail": "存在不足", "unknown": "证据不足",
}


def _markdown(result: dict) -> str:
    if not result["enabled"]:
        intro = "本次按用户要求关闭产品安规审查，未执行专题检查。既有风险仍需处理。"
    elif not result["items"]:
        return SAFETY_DEFAULT
    elif result["scope"] == "selected":
        intro = "已开启，仅核对用户指定项目；其余项目不在本次范围内。"
    else:
        intro = "已开启，范围为本计划所列项目，不代表覆盖整部标准。"
    lines = [SAFETY_HEADING, "", intro]
    if result["phase"] == "preview":
        lines.append("这是执行前预览，尚未读取 PCB 或进行测量。")
    if result["archiveSha256"]:
        lines.append(f"\n本次测量的归档 SHA-256：`{result['archiveSha256']}`。")
    for item in result["items"]:
        status = item["status"]
        line = f"- {_quote(item['id'])} · {_quote(item['risk'])}：{_STATUS[status]}"
        if status in ("excluded", "off"):
            lines.append(line)
            continue
        if "pending" in item:
            lines.append(f"{line}；{_quote(item['pending'])}")
            continue
        gap = item["gap"]
        basis = "计划声明已确认" if item["confirmed"] else "依据待用户确认"
        lines.append(f"{line}；{_quote(gap['source'])}（{basis}），同层铜间距下限 {gap['minimumMm']} mm。")
        if "result" not in item:
            groups = ["、".join(map(_quote, gap[key])) for key in ("groupA", "groupB")]
            lines.append(f"  - 对象：{groups[0]} 与 {groups[1]}。")
            continue
        for pair in item["result"]["checks"]:
            reading = "无可测同层铜对" if pair["distanceMm"] is None else f"{pair['distanceMm']} mm"
            reasons = "；".join(map(_quote, pair["reasons"]))
            lines.append(f"  - {_quote(pair['netA'])} ↔ {_quote(pair['netB'])}：{reading}，"
                         f"{_STATUS[pair['status']]}" + (f"（{reasons}）" if reasons else ""))
    lines.extend(["", "同层铜间距不是空气间隙或爬电距离。本节不作整机合规结论。"])
    return "\n".join(lines) + "\n"


def run_safety_plan(source_path: str | Path | None, plan_path: str | Path) -> dict:
    """No archive means preview. Nothing selected and confirmed means no board access."""
    raw = Path(plan_path).read_bytes()
    plan = pcbreview.parse_safety_json(raw)
    return _run_plan(source_path, plan, hashlib.sha256(raw).hexdigest())


def _run_plan(source_path: str | Path | None, plan: dict, plan_digest: str) -> dict:
    _validate(plan)
    enabled = plan.get("enabled", True)
    selected = set(plan["only"]) if "only" in plan else None
    items = []
    board = None
    digest = None
    for spec in plan.get("items", []):
        item = spec.copy()
        if not enabled:
            status = "off"
        elif selected is not None and item["id"] not in selected:
            status = "excluded"
        elif not item.get("confirmed"):
            status = "pending"
        elif source_path is None:
            status = "planned"
        else:
            if board is None:
                path = Path(source_path)
                if not path.is_file() or path.suffix.lower() != ".epro2":
                    raise ValueError("expected an offline .epro2 file")
                digest = sha256_file(path)
                board = pcbreview.read_safety_board(path)
                if sha256_file(path) != digest:
                    raise ValueError("archive changed during measurement; run on a stable copy")
            item["result"] = pcbreview.screen_safety_gap(*board, item["gap"])
            counts = item["result"]["summary"]
            status = "fail" if counts["fail"] else "unknown" if counts["unknown"] else "pass"
        item["status"] = status
        items.append(item)

    states = {item["status"] for item in items}
    phase = "executed" if board is not None else "preview" if "planned" in states else "pending"
    result = {
        "schema": "boardwise.safetyPlanResult/1", "enabled": enabled,
        "scope": ("selected" if selected is not None else "all") if enabled else "off",
        "phase": phase if enabled else "off", "items": items,
        "planSha256": plan_digest, "archiveSha256": digest,
    }
    result["summaryMarkdown"] = _markdown(result)
    return result


def _select_source(source: dict, selection: object) -> dict:
    """Resolve every id against this reading, never against caller-supplied limits."""
    fields = ("schema", "sourceSha256", "document", "revision", "items")
    if (not isinstance(selection, dict) or selection.keys() - {"confirmation"} != set(fields)
            or selection["schema"] != "boardwise.safetySelection/1"
            or not _text(selection["document"]) or not _text(selection["revision"])
            or not isinstance(selection["items"], list) or not selection["items"]):
        raise ValueError("expected boardwise.safetySelection/1 with document, revision and selected items")
    if selection["sourceSha256"] != source["sourceSha256"]:
        raise ValueError("sourceSha256 mismatch; read the source and obtain confirmation again")
    available = {entry["id"]: entry for entry in source["candidates"]}
    selected = []
    pairs = 0
    questions = []
    for item in selection["items"]:
        if (not isinstance(item, dict)
                or item.keys() - {"conditions"} != {"id", "risk", "appliesWhen", "groupA", "groupB"}
                or not all(_text(item[k]) for k in ("id", "risk", "appliesWhen"))):
            raise ValueError("each selection needs id, risk, appliesWhen, groupA, groupB and optional conditions")
        row = available.pop(item["id"], None)
        if row is None:
            raise ValueError("unknown, unresolved or duplicate candidate id")
        questions.extend(_questions(row, item.get("conditions", {})))
        # Check net scope and the cumulative query budget before asking a human
        # to approve it. This is not a plan yet; no board is opened here.
        pairs = _add_gap_pairs(pairs, _source_gap(source, selection, item, row))
        selected.append({**item, "evidence": row})
    # Include the actual extracted text and positions as well as the file hash:
    # changing the PDF extraction backend must not silently retarget a selection.
    binding = {key: selection[key] for key in fields}
    binding["items"] = selected
    binding["fileName"] = source["fileName"]
    if questions:
        return {
            **binding, "schema": "boardwise.safetyQuestions/1", "questions": questions,
            "excluded": list(available.values()), "unresolved": source["unresolved"],
            "possibleConflicts": source["possibleConflicts"],
            "notice": "缺少产品实况，未生成提案或检查计划；请补齐所选条款要求的适用条件后重新确认。",
        }
    return {
        **binding, "schema": "boardwise.safetyProposal/1", "scope": "same-layer-copper-gap",
        "selectionSha256": payload_sha256(binding), "excluded": list(available.values()),
        "unresolved": source["unresolved"], "possibleConflicts": source["possibleConflicts"],
        "notice": "未确认，未生成检查计划。请核对原文、冲突、版本、工况及网络范围。",
    }


def _source_gap(source: dict, selection: dict, item: dict, row: dict) -> dict:
    location = f"第{row['page']}页第{row['line']}行"
    if "column" in row:
        location += f" · 列 {row['column']}"
    if row.get("support"):
        location += " · 支撑 " + "、".join(entry["id"] for entry in row["support"])
    origin = "原文要求" if item.get("conditions") else "原文工况"
    citation = (
        f"{selection['document']} {selection['revision']} · {source['fileName']} "
        f"{location} · 条款 {row['clause']} · "
        f"{origin}：{row['condition']}；本次适用条件：{item['appliesWhen']}"
    )
    if item.get("conditions"):
        citation += f"；产品实况：{_conditions_text(item['conditions'])}"
    return {
        "schema": "boardwise.safetyGap/1", "source": citation, "minimumMm": row["minimumMm"],
        "groupA": item["groupA"], "groupB": item["groupB"],
    }


def run_safety_source(archive: str | Path | None, document: str | Path,
                      choice: str | Path | None, pdf_text: _PdfText) -> dict:
    """Re-read the explicit local document for extraction, approval and execution."""
    if archive is not None and choice is None:
        raise ValueError("a board requires a confirmed --safety-plan selection")
    source = _extract_source(Path(document), pdf_text)
    if choice is None:
        return source
    selection = pcbreview.parse_safety_json(Path(choice).read_bytes())
    proposal = _select_source(source, selection)
    if proposal["schema"] == "boardwise.safetyQuestions/1":
        if archive is not None or "confirmation" in selection:
            raise ValueError("answer every required product condition before confirmation or a board")
        return proposal
    if "confirmation" not in selection:
        if archive is not None:
            raise ValueError("obtain confirmation before supplying a board")
        return proposal
    confirmation = selection["confirmation"]
    if (not isinstance(confirmation, dict) or confirmation.keys() != {"sha256", "record"}
            or not _text(confirmation["record"]) or confirmation["sha256"] != proposal["selectionSha256"]):
        raise ValueError("invalid or stale confirmation; preview and confirm the selection again")

    items = [{"id": row["id"], "risk": row["risk"], "confirmed": True,
              "gap": _source_gap(source, selection, row, row["evidence"])} for row in proposal["items"]]
    plan = {"schema": "boardwise.safetyPlan/1", "items": items, "only": [item["id"] for item in items]}
    result = _run_plan(archive, plan, payload_sha256(plan))
    for item, row in zip(result["items"], proposal["items"]):
        item["evidence"] = row["evidence"]
        item["appliesWhen"] = row["appliesWhen"]
        if "conditions" in row:
            item["conditions"] = row["conditions"]
    result.update({key: proposal[key] for key in (
        "document", "revision", "sourceSha256", "fileName", "selectionSha256", "excluded", "unresolved",
        "possibleConflicts",
    )})
    result["confirmation"] = confirmation
    excluded = "、".join(entry["id"] for entry in proposal["excluded"]) or "无"
    result["summaryMarkdown"] += (
        f"\n依据文件 SHA-256：`{source['sourceSha256']}`。确认记录（人工声明）：{_quote(confirmation['record'])}。\n"
        f"未选候选：{excluded}；未解析线索 {len(source['unresolved'])} 条，均未核查。"
        "工况由用户判定，工具不验证实际工况或整部标准。\n"
    )
    for conflict in source["possibleConflicts"]:
        limits = "、".join(f"{key}: {mm} mm" for key, mm in conflict["limits"].items())
        result["summaryMarkdown"] += f"- 工况文字相同、限值不同，请人工核对：{_quote(conflict['condition'])}（{limits}）。\n"
    return result
