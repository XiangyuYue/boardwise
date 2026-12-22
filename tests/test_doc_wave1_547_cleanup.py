# -*- coding: utf-8 -*-
"""Guards for the task-547 document cleanup (summary body + full-text archive)."""
import posixpath
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TASK = REPO / "tasks" / "547_smart_medicine_box.md"
ARCHIVE = REPO / "docs" / "archive" / "task-547-smart-medicine-box-history-2026-12.md"
ARCHIVE_REL_FROM_TASK = "../docs/archive/task-547-smart-medicine-box-history-2026-12.md"
ARCHIVE_LINK_IN_TASK = f"[整理前全文归档]({ARCHIVE_REL_FROM_TASK})"

LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HEADER_RE = re.compile(r"^## ", flags=re.MULTILINE)

EXPECTED_BATCHES = [
    "547",
    "547A",
    "547B",
    "547C1",
    "547C2",
    "547D",
    "547E",
    "547F",
    "547G",
    "547S",
    "547G1",
    "547G2",
    "547G3",
    "547G3A",
    "547G3B",
    "547G3C",
    "547G3D",
    "547G3E",
    "547G3F",
    "547G4",
    "547G4A",
    "547G4B",
    "547G4C",
    "547G4D",
    "547G4E0",
    "547G4E1",
    "547G4E1R",
    "547G4E1R2",
    "547G4E1R3",
    "547G4E1V",
    "547G4E2",
    "547G4E2R",
    "547G4E2R2",
    "547G4E2R3",
    "547G4E2V",
    "547G4E4",
    "547G4E4A",
    "547G4E4B",
    "547G4E4C",
    "547G4G",
    "547G4G1",
    "547G4G2",
    "547G4G3",
]


def _read(path):
    return path.read_text(encoding="utf-8")


def _strip_code(text):
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    return re.sub(r"`[^`\n]*`", "", text)


def _section(text, needle):
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith("## ") and needle in line]
    assert starts, f"missing section containing {needle!r}"
    start = starts[0]
    end = next((j for j in range(start + 1, len(lines)) if lines[j].startswith("## ")), len(lines))
    return "\n".join(lines[start:end])


def _table_rows(section):
    rows = []
    for line in section.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        rows.append(cells)
    return rows


def _batch_rows():
    section = _section(_read(TASK), "3. 子批结果总表")
    return _table_rows(section)


def _row_text(batch):
    matches = [row for row in _batch_rows() if row and row[0].strip("` ") == batch]
    assert len(matches) == 1, f"expected exactly one table row for {batch}, got {len(matches)}"
    return " | ".join(matches[0])


def _relative_targets(path):
    text = _strip_code(_read(path))
    targets = []
    for match in LINK_RE.finditer(text):
        target = match.group(1).strip("<>")
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        targets.append(target)
    return targets


def _resolve_link(path, target):
    part = target.split("#", 1)[0]
    assert part, f"empty link target in {path.name}: {target!r}"
    assert not part.startswith("/"), f"unexpected absolute repo-root link in {path.name}: {target!r}"
    assert "\\" not in part and not re.match(r"^[A-Za-z]:", part), f"non-posix/absolute target: {target!r}"
    base = posixpath.dirname(path.relative_to(REPO).as_posix())
    return posixpath.normpath(posixpath.join(base, part))


def test_task_body_line_budget_and_top_archive_pointer():
    body = _read(TASK)
    lines = body.splitlines()
    assert 120 <= len(lines) <= 280, f"task summary lines={len(lines)} outside 120..280"
    assert body.startswith("# 547：SmartMedicineBox 固件约束逻辑原理图")
    head = "\n".join(lines[:12])
    assert ARCHIVE_LINK_IN_TASK in head, "top of the task summary must link to the archive with the exact relative path"


def test_required_sections_and_table_columns():
    body = _read(TASK)
    for heading in (
        "## 1. 原始任务与硬约束",
        "## 2. 电路规模与最终口径",
        "## 3. 子批结果总表",
        "## 4. 当前停止状态与未闭环缺口",
        "## 5. 下一步从哪查（接手路线）",
        "## 6. 文档说明",
    ):
        assert heading in body, f"missing required heading: {heading}"
    section = _section(body, "3. 子批结果总表")
    rows = _table_rows(section)
    headers = [row for row in rows if row and row[0] == "批次"]
    assert len(headers) == 2, f"expected main and 547G detail tables, got {len(headers)}"
    for header in headers:
        assert header == ["批次", "主题", "最终裁决（原文时点）", "详情位置"], header
    for row in rows:
        assert len(row) == 4 and all(row), f"malformed table row: {row}"
    assert len(rows) >= 43, f"batch table rows too few: {len(rows)}"


def test_summary_keeps_original_goal_scale_and_hard_rules():
    body = _read(TASK)
    for phrase in (
        "固件约束驱动的逻辑重绘",
        "不是原板制造原理图还原，也不能据此做投板结论",
        "不得只凭 `.ioc` 的 HSE 字段画晶振",
        "BMP280 是可选件，必须标清可选身份",
        "30 件 / 31 网 / 5 NC / 8 岛",
        "14 件",
        "不能用机器全绿替代人的视觉验收",
        "automatic",
        "agent-adjusted",
        "saved_unverified",
    ):
        assert phrase in body, f"summary lost required fact/rule: {phrase!r}"


def test_sub_batch_table_covers_every_original_batch():
    ids = {row[0].strip("` ") for row in _batch_rows() if row and row[0] != "批次"}
    missing = [batch for batch in EXPECTED_BATCHES if batch not in ids]
    assert missing == [], f"batch result table is missing original sub-batch IDs: {missing}"
    for batch in ("547", "547S", "547D", "547E", "547F", "547G"):
        assert batch in ids


def test_paused_unpassed_and_unopened_batches_stay_negative():
    for batch in ("547B", "547C2", "547E"):
        row = _row_text(batch)
        assert "未开" in row, f"{batch} should remain 未开: {row}"
        assert "已通过" not in row, f"{batch} must not read as passed: {row}"
    row_c1 = _row_text("547C1")
    assert "未修通" in row_c1 and "xfail" in row_c1, row_c1
    assert "已通过" not in row_c1, row_c1
    row_d = _row_text("547D")
    assert "未修通" in row_d and "暂停" in row_d, row_d
    assert "已通过" not in row_d, row_d
    row_g = _row_text("547G")
    assert "未完成" in row_g and "暂停" in row_g, row_g
    assert "已通过" not in row_g, row_g
    row_g4g2 = _row_text("547G4G2")
    assert "接口失败" in row_g4g2 and "已通过" not in row_g4g2, row_g4g2
    row_e1r3 = _row_text("547G4E1R3")
    assert "视觉未签收" in row_e1r3, row_e1r3


def test_no_false_auto_or_full_page_pass_claim():
    body = _read(TASK)
    for claim in (
        "自动整页已通过",
        "全页验收通过",
        "自动整页通过",
        "自动编译整页通过",
        "自动整页三关通过",
    ):
        assert claim not in body, f"false whole-page pass claim: {claim!r}"
    assert "自动整页**未通过**" in body or "自动整页未通过" in body
    assert "0 候选" in body


def test_status_section_records_paused_state_and_gaps():
    section = _section(_read(TASK), "4. 当前停止状态与未闭环缺口")
    for phrase in (
        "paused",
        "547G 整体**未完成**",
        "自动整页**未通过**",
        "saved_unverified",
        "不是 `saved_verified`",
        "**DRC 未通过**",
        "0 error / 200 warn",
        "197 passed / 1 strict xfailed",
        "现在不要执行",
        "547B",
    ):
        assert phrase in section, f"status section lost fact: {phrase!r}"


def test_body_has_no_historical_mixed_worktree_claim():
    body = _read(TASK)
    forbidden_a = "工作树" + "已是混合未提交"
    forbidden_b = "工作树" + "是混合未提交"
    assert forbidden_a not in body
    assert forbidden_b not in body


def test_archive_metadata_and_line_floor():
    assert ARCHIVE.is_file(), f"missing archive: {ARCHIVE}"
    archive = _read(ARCHIVE)
    assert archive.startswith("# 547 SmartMedicineBox 任务书整理前全文归档（2026-12-22）")
    assert "## 归档元数据" in archive
    assert "**来源**：`tasks/547_smart_medicine_box.md` 2026-12-22 整理前 1,154 行全文" in archive
    for marker in ("**目标路径**", "**整理原因**", "**敏感信息审查结论**"):
        assert marker in archive, f"archive metadata missing {marker}"
    assert "未新增敏感信息、密钥或工程容器文件" in archive
    assert "历史时点快照非当前任务状态" in archive
    assert "（以下为整理前原文全文，逐字保留）" in archive
    assert len(archive.splitlines()) >= 1050, f"archive too short: {len(archive.splitlines())} lines"


def test_archive_keeps_late_original_phrases():
    archive = _read(ARCHIVE)
    for phrase in (
        "547G 整体**未完成**，长期目标保持 **paused**",
        "P41已替换为唯一A2 sheet",
        "`sch.modify_primitive` 不支持 netflag（宿主只允许元件）",
        "现在不要执行",
        "该生产修复未提交",
        "独立变异 `named=[...]`→`named=[]` 后 2 failed / 2 passed",
        "D1→D2、D2→D4",
    ):
        assert phrase in archive, f"archive lost late original phrase: {phrase!r}"


def test_archive_forbidden_substring_absent():
    forbidden = "52" + " NC"
    assert forbidden not in _read(ARCHIVE)
    assert forbidden not in _read(TASK)


def test_relative_markdown_links_resolve():
    for path in (TASK, ARCHIVE):
        targets = _relative_targets(path)
        assert targets, f"{path.name} has no relative markdown links to check"
        for target in targets:
            rel = _resolve_link(path, target)
            assert not rel.startswith(".."), f"link escapes repo: {target!r} in {path.name}"
            assert (REPO / rel).is_file(), f"broken relative markdown link {target!r} in {path.name} -> {rel}"


def test_no_markdown_links_to_local_artifacts():
    for path in (TASK, ARCHIVE):
        for target in _relative_targets(path):
            rel = _resolve_link(path, target)
            top = rel.split("/", 1)[0]
            assert top not in ("evidence", "outputs", ".tmp") and not top.startswith(".tmp_"), (
                f"local ignored artifact must be inline code, not a markdown link: {target!r} in {path.name}"
            )


def test_task_and_archive_link_targets_are_exact():
    task_targets = set(_relative_targets(TASK))
    archive_targets = set(_relative_targets(ARCHIVE))
    assert task_targets == {ARCHIVE_REL_FROM_TASK}, task_targets
    assert archive_targets == {"../../tasks/547_smart_medicine_box.md"}, archive_targets
    assert (TASK.parent / ARCHIVE_REL_FROM_TASK).resolve() == ARCHIVE.resolve()
    assert (ARCHIVE.parent / "../../tasks/547_smart_medicine_box.md").resolve() == TASK.resolve()
