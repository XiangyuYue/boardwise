"""doc-wave1-548: 548 能力阶梯账本重构后的结构与归档完整性钉。

只读机器事实：精简正文必须保持可读结构并覆盖真实子批；停止/未通过项不得
被洗白；整理前 2,487 行原文必须逐字留在归档，链接不得产生死链或指向本地
gitignored 产物。
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LEDGER = REPO / "tasks" / "548_drawing_capability_ladder.md"
ARCHIVE = REPO / "docs" / "archive" / "task-548-ladder-history-2026-12.md"

ARCHIVE_LINK = "[整理前全文归档](../docs/archive/task-548-ladder-history-2026-12.md)"

# 2026-12-22 整理前工作树的原始字节（CRLF）与 SHA-256。
ORIGINAL_SHA256 = "15522618d520501eb7e0133d3cc1eb213529da58db520802306eb27867dcf63d"
ORIGINAL_BYTES = 220254
ORIGINAL_LINES = 2487

# 覆盖 A/B/C 合同、D 线各层与 S/B/C 子批、审查整改、后续 548J–548N2、547S/547G。
# 其中 548D3B6/B7、548D3C1/C2、H5/H6 在原文章节标题里以
# 「548D3B5–B7」「548D3C0–C2」「548D3D-H4–H6」的区间写法出现，这里展开为全编号。
REQUIRED_IDS = (
    "548A", "548A-R", "548B", "548B1", "548B2", "548B3", "548B3-R",
    "548C", "548C2", "548C3", "548C4", "548C5", "548C6", "548C6R",
    "548C7", "548C7A", "548C7B", "548R",
    "548D0", "548D1", "548D2", "548D2R", "548D3A", "548D3F", "548D3G",
    "548D3D-H", "548D3D-H2", "548D3D-H3", "548D3D-H4", "548D3D-H5", "548D3D-H6",
    "548D3D-L", "548D3D-R", "548D3D-A",
    "548D3S1", "548D3S2", "548D3S3", "548D3S4", "548D3S5", "548D3S6", "548D3S7",
    "548D3X", "548D3X3A", "548D3X3B", "548D3X3C",
    "548D3B3", "548D3B4", "548D3B5", "548D3B6", "548D3B7",
    "548D3C0", "548D3C1", "548D3C2",
    "548J", "548K", "548K-R", "548L", "548M", "548M2", "548N", "548N2",
    "547S", "547G", "547D", "547E", "548E", "P1", "T1", "F1A", "P43", "Board2",
)

LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _table_rows(text: str) -> list[str]:
    rows = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        if re.fullmatch(r"\|[\s:|-]+\|", line.strip()):
            continue
        rows.append(line)
    return rows


def _contains_id(text: str, ident: str) -> bool:
    """亚批编号按 ASCII 词边界匹配，避免 548C 误命中 548C7、548D2 误命中 548D2R。"""
    return re.search(rf"(?<![0-9A-Za-z-]){re.escape(ident)}(?![0-9A-Za-z-])", text) is not None


def _theme_rows(rows: list[str], ident: str) -> list[str]:
    """返回第一列（批号/主题）含该编号的表格行。"""
    return [row for row in rows if row.count("|") >= 4 and _contains_id(row.split("|")[1], ident)]


def _strip_code(text: str) -> str:
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    return re.sub(r"`[^`\n]*`", "", text)


def _markdown_links(text: str) -> list[str]:
    return [match.group(1).strip("<>") for match in LINK_RE.finditer(_strip_code(text))]


def test_ledger_is_compact_and_structured() -> None:
    text = _read_text(LEDGER)
    lines = text.splitlines()
    assert 150 <= len(lines) <= 400, f"精简正文 {len(lines)} 行，超出 150–400 行预算"
    assert len([line for line in lines if line.strip()]) >= 120, "正文不能是空壳或单行堆砌"
    assert "## 1. 阶梯总目标与分层定义" in lines
    assert "## 3. 子批与专题索引" in lines
    assert "五段能力出口" in text
    rows = _table_rows(text)
    assert len(rows) >= 60, f"索引/分层表行数过少：{len(rows)}"
    assert "| 批号/主题 | 当时最终裁决 | 原文位置（归档） |" in text


def test_required_sub_batch_ids_are_in_index_table_rows() -> None:
    rows = _table_rows(_read_text(LEDGER))
    assert len(REQUIRED_IDS) >= 25
    assert len(set(REQUIRED_IDS)) == len(REQUIRED_IDS)
    missing = [
        ident for ident in REQUIRED_IDS
        if not any(_contains_id(row.split("|")[1], ident) for row in rows if row.count("|") >= 4)
    ]
    assert not missing, f"正文索引表缺少真实子批编号：{missing}"


def test_stopped_or_unverified_batches_keep_boundary_language() -> None:
    rows = _table_rows(_read_text(LEDGER))
    expected = {
        "548C2": ("未通过",),
        "548C5": ("未通过",),
        "548C7": ("未通过",),
        "548C7A": ("未通过",),
        "548C7B": ("未通过",),
        "548D2": ("未通过", "暂停"),
        "548D3G": ("未闭环", "视觉未签"),
        "548D3D-R": ("未通过",),
        "548D3D-A": ("未保留", "还原"),
        "548D3S6": ("拒收", "回滚"),
        "548D3B3": ("视觉拒收",),
        "548D3B4": ("未签收",),
        "548J": ("未通过", "停止"),
        "548N2": ("未通过",),
        "548E": ("未进入",),
        "547G": ("暂停",),
    }
    for ident, terms in expected.items():
        matching = _theme_rows(rows, ident)
        assert matching, f"索引表缺少停止/未验收代表项：{ident}"
        assert any(all(term in row for term in terms) for row in matching), (
            f"{ident} 的裁决缺少边界词 {terms}；对应行：{matching}"
        )


def test_ledger_does_not_claim_whole_ladder_completed() -> None:
    text = _read_text(LEDGER)
    forbidden_slogans = (
        "548 全阶梯已完成",
        "548 全阶梯全通过",
        "548 阶梯已完成",
        "548 阶梯全通过",
        "548 全部完成",
        "548 全部通过",
        "548D 自动整页完成",
    )
    for slogan in forbidden_slogans:
        assert slogan not in text, f"正文出现把全阶梯写成一揽子完成的过强口号：{slogan}"
    assert "自动整页未完成" in text
    assert "548E 未进入" in text


def test_archive_has_required_metadata_and_snapshot_notice() -> None:
    text = _read_text(ARCHIVE)
    lines = text.splitlines()
    assert lines and lines[0] == "# 548 绘制能力阶梯历史全文归档（整理前原文）"
    required = (
        "## 归档元数据",
        "来源文件：`tasks/548_drawing_capability_ladder.md`",
        "2026-12-22 整理前 2,487 行原文全文",
        "目标路径：`docs/archive/task-548-ladder-history-2026-12.md`",
        "原文件为 2,487 行 append 流水账",
        "内容全部来自原本已公开跟踪的仓库任务文档，未引入外部材料、密钥、个人隐私或工程容器文件",
        "以下为整理前历史快照，其中未提交/在途/当时状态只代表当时时点，当前状态以精简后索引与仓库 git 历史为准",
    )
    missing = [item for item in required if item not in text]
    assert not missing, f"归档元数据缺少必需项：{missing}"


def test_archive_tail_is_original_file_byte_for_byte() -> None:
    archive = ARCHIVE.read_bytes()
    marker = "# 548：原理图自动绘制能力阶梯（分批实施，自动整页未完成）\r\n".encode("utf-8")
    assert archive.count(marker) == 1, "归档应恰好包含一次原始一级标题"
    tail = archive[archive.index(marker):]
    assert len(tail) == ORIGINAL_BYTES, f"原文尾部字节数 {len(tail)} != {ORIGINAL_BYTES}"
    assert hashlib.sha256(tail).hexdigest() == ORIGINAL_SHA256, "归档尾部不是整理前原文字节"
    assert len(tail.decode("utf-8").splitlines()) == ORIGINAL_LINES


def test_archive_line_count_and_deep_detail_markers() -> None:
    text = _read_text(ARCHIVE)
    assert len(text.splitlines()) >= 2350, "归档行数不足，原文可能被截断/删节"
    markers = (
        "548D3D-H3：真实64脚MCU离线三关",
        "J2.GND has no clear upright hang",
        "_same_return_bank()",
        "wired route not found",
        "panelGroups",
    )
    missing = [marker for marker in markers if marker not in text]
    assert not missing, f"归档缺少原文独特细节标记：{missing}"


def test_all_relative_markdown_links_resolve_in_repo() -> None:
    for path in (LEDGER, ARCHIVE):
        for target in _markdown_links(_read_text(path)):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            part = target.split("#", 1)[0].strip()
            if not part or "\\" in part or re.match(r"^[A-Za-z]:", part):
                continue
            resolved = (path.parent / part).resolve()
            assert resolved == REPO or REPO in resolved.parents, (
                f"{path.relative_to(REPO).as_posix()} 的相对链接越出仓库：{target}"
            )
            assert resolved.is_file(), f"{path.relative_to(REPO).as_posix()} 存在死链：{target}"


def test_no_markdown_links_to_ignored_local_artifacts() -> None:
    for path in (LEDGER, ARCHIVE):
        for target in _markdown_links(_read_text(path)):
            part = target.split("#", 1)[0].replace("\\", "/")
            assert "evidence/" not in part and "outputs/" not in part and ".tmp_" not in part, (
                f"{path.relative_to(REPO).as_posix()} 不得用 Markdown 链接指向本地证据/临时产物：{target}"
            )


def test_ledger_links_archive_at_top_and_bottom() -> None:
    text = _read_text(LEDGER)
    lines = text.splitlines()
    nonempty = [index for index, line in enumerate(lines) if line.strip()]
    occurrences = [index for index, line in enumerate(lines) if ARCHIVE_LINK in line]
    assert len(occurrences) >= 2, "正文顶部与底部都应链接整理前全文归档"
    assert occurrences[0] <= 12, f"归档链接不在正文顶部附近：行 {occurrences[0] + 1}"
    assert occurrences[-1] >= nonempty[-1] - 4, "归档链接不在正文底部"
    assert (REPO / "docs/archive/task-548-ladder-history-2026-12.md").is_file()


def test_ledger_has_no_stale_current_worktree_claims() -> None:
    text = _read_text(LEDGER)
    stale_claims = (
        "工作树是混合未提交",
        "工作树已是混合未提交",
        "当前工作树混合未提交",
        "当前 HEAD",
        "git status --porcelain",
    )
    for claim in stale_claims:
        assert claim not in text, f"正文仍保留过时工作树/HEAD 状态为当前断言：{claim}"
    assert "历史各批当时提交/未提交细节见归档" in text


def test_archive_and_ledger_have_no_52_nc_substring() -> None:
    # 原文与归档头都不含该子串；若未来引入须保持原意改写，不能默默混入。
    assert "52 NC" not in _read_text(LEDGER)
    assert "52 NC" not in _read_text(ARCHIVE)
