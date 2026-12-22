"""Pins for the 2026-12 ``docs/epru-format.md`` cleanup (task doc-wave1-epru).

The cleanup moved reverse-engineering narratives and probe logs into the
tracked archive while keeping every specification table/sample and the two
facts the existing tests cite by comment: ``test_r2_2_plated.py`` §6.3's 3583
PAD census and ``test_cli.py`` §10's pre-retirement 0 ERROR / 7 WARN reading.
"""

from __future__ import annotations

import posixpath
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DOC = REPO / "docs" / "epru-format.md"
ARCHIVE = REPO / "docs" / "archive" / "epru-format-history-2026-12.md"
#: Files this task adds. They are not in ``git ls-files`` until the worker
#: stages them, and this suite must pass both before and after that stage.
NEW_DELIVERABLES = {
    "docs/archive/epru-format-history-2026-12.md",
    "tests/test_doc_wave1_epru_cleanup.py",
}
LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")

ALL_HEADINGS = [
    "## 1. Container",
    "## 2. Record framing",
    "## 3. The stream is a concatenation of documents",
    "### 3.1 A project can hold several boards, and the stream says which pages belong to which **[confirmed]**",
    "## 4. Units and coordinate frame",
    "## 5. Layers",
    "### 5.1 `LAYER_PHYS` — the fabricated stackup **[confirmed]**",
    "## 6. Records that carry board geometry",
    "### 6.1 `COMPONENT` — a placed instance **[confirmed]**",
    "### 6.2 `ATTR` — attributes hanging off another object **[confirmed]**",
    "### 6.3 `PAD` — pad shape, in a FOOTPRINT document, footprint-local **[confirmed]**",
    "### 6.4 `PAD_NET` — pad ↔ net association **[confirmed]**",
    "### 6.5 `VIA` **[confirmed]**",
    "### 6.6 `LINE` — a straight track **[confirmed]**",
    "### 6.7 `POLY` — polygon; two very different roles **[confirmed]**",
    "### 6.8 `FILL` — filled region, usually a real pour **[confirmed]**",
    "### 6.9 `POURED` — the result of pouring **[confirmed]**",
    "### 6.10 `NET` — net metadata, not geometry **[confirmed]** **[consumed since 182]**",
    "## 6.11 PCB `ARC` records (550A: data only)",
    "## 7. Records present but not consumed",
    "## 8. Parser behaviour",
    "### 8.1 Schematics: a SYMBOL pin attribute is owned by `parentId` **[confirmed]**",
    "## 9. Deviations from the earlier survey",
    "## 10. Library metadata: the DEVICE join → `DesignModel`",
    "### What differs from an `.enet`-sourced model",
    "## 11. Encrypted and unreadable backups",
    "## 12. Calibration against the official V3 documentation",
    "## 13. Record consistency and tombstones (038U1–U2)",
]

#: (load-bearing term / field / tag / constant, section prefix). 25 probes
#: across the whole format; each must live in its own normative section.
CORE_TERMS = [
    ("mils (1/1000 inch)", "## 4. "),
    ("VIA.viaDiameter", "## 4. "),
    ("SCH_PAGE.META.schematic", "### 3.1 "),
    ("project2.json", "## 1. "),
    ("empty_body_records", "## 2. "),
    ("DOCHEAD", "## 3. "),
    ("LAYER_PHYS", "### 5.1 "),
    ("permittivity", "### 5.1 "),
    ("holeType", "### 6.3 "),
    ("SLOT", "### 6.3 "),
    ("plated", "### 6.3 "),
    ("PAD_NET", "### 6.4 "),
    ("padNet", "### 6.4 "),
    ("R(angle) · (lx, −ly)", "### 6.1 "),
    ("polyType", "### 6.7 "),
    ("BOARD_OUTLINE", "### 6.7 "),
    ("pourFill", "### 6.9 "),
    ("board = 10 × local", "### 6.9 "),
    ("differentialName", "### 6.10 "),
    ("isPositiveNet", "### 6.10 "),
    ("ArcGeometry", "## 6.11 "),
    ("ADVANCE_BAND", "## 7. "),
    ("Pin.name", "## 10. "),
    ("aes-128-gcm", "## 11. "),
    ("consistency_unresolved", "## 13. "),
]

MOVED_HISTORY = [
    "Measured 2026-09-26 on six real exports",
    "The measurement is the board's own copper",
    "101 carry `width == height == 0`",
    "The official `TPadNet` type puts the same triple",
    "The raw framing reader counts it in",
]


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _squash(text: str) -> str:
    """Collapse line wrapping so prose/phrase pins match across wrap points."""
    return " ".join(text.split())


def _section(text: str, heading: str) -> str:
    """Text from a heading line up to the next heading at the same/higher level."""
    lines = text.splitlines()
    for start, line in enumerate(lines):
        if line.startswith(heading):
            break
    else:  # pragma: no cover - a missing heading must fail loudly
        raise AssertionError(f"heading not found: {heading!r}")
    level = len(lines[start]) - len(lines[start].lstrip("#"))
    end = len(lines)
    for i in range(start + 1, len(lines)):
        line = lines[i]
        if line.startswith("#"):
            this_level = len(line) - len(line.lstrip("#"))
            if this_level <= level:
                end = i
                break
    return "\n".join(lines[start:end])


def _relative_link_targets(path: Path) -> list[str]:
    """Relative Markdown link targets outside fenced/inline code."""
    raw = _text(path)
    text = re.sub(r"```.*?```", "", raw, flags=re.S)
    text = re.sub(r"`[^`\n]*`", "", text)
    targets: list[str] = []
    for match in LINK_RE.finditer(text):
        target = match.group(1).strip("<>")
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        part = target.split("#", 1)[0].strip()
        if not part or "\\" in part or re.match(r"^[A-Za-z]:", part):
            continue
        targets.append(part)
    return targets


def _tracked_files() -> set[str]:
    raw = subprocess.run(
        ["git", "ls-files", "-z"], cwd=str(REPO), capture_output=True, check=True
    ).stdout
    tracked = {x.decode("utf-8") for x in raw.split(b"\0") if x}
    for rel in NEW_DELIVERABLES:
        if (REPO / rel).is_file():
            tracked.add(rel)
    return tracked


def test_doc_line_budget_is_within_the_cleanup_target():
    body_lines = len(_text(DOC).splitlines())
    assert 350 <= body_lines <= 660, f"docs/epru-format.md has {body_lines} lines"


def test_spec_section_headings_are_all_preserved():
    body = _text(DOC)
    for heading in ALL_HEADINGS:
        assert heading in body, f"missing section heading: {heading}"


def test_core_format_terms_stay_in_their_own_sections():
    body = _text(DOC)
    for term, heading in CORE_TERMS:
        assert term in _squash(body), f"format term lost from the body: {term}"
        section = _squash(_section(body, heading))
        assert term in section, f"{term!r} left section {heading!r}"


def test_legacy_test_pins_remain_in_their_semantic_sections():
    body = _text(DOC)
    sec63 = _squash(_section(body, "### 6.3 "))
    assert "3583 PAD records" in sec63  # tests/test_r2_2_plated.py:187-188
    assert "plated" in sec63 and "tri-state" in sec63
    sec10 = _squash(_section(body, "## 10. "))
    for phrase in (
        "47 components / 25 nets / 0 ERROR / 7 WARN",  # tests/test_cli.py:101-106
        "decoupling-per-ic",
        "0 ERROR / 0 WARN / 0 INFO",
        "task 015",
    ):
        assert phrase in sec10, f"pre-retirement measurement lost from §10: {phrase!r}"


def test_source_cited_sections_keep_their_anchor_phrases():
    body = _text(DOC)
    assert "**y increases upwards**" in _squash(_section(body, "## 4. "))
    assert "`STRING` / `TEXT` — silkscreen text" in _squash(_section(body, "## 7. "))
    assert "SYMBOL pin attribute is owned by `parentId`" in _squash(_section(body, "### 8.1 "))
    assert "`Pin Name`" in _squash(_section(body, "### 8.1 "))


def test_parser_facts_corrected_against_source_are_present():
    body = _text(DOC)
    five = _squash(_section(body, "## 5. "))
    assert "{TOP, BOTTOM, SIGNAL, PLANE}" in five
    eight = _squash(_section(body, "## 8. "))
    assert "PCB, FOOTPRINT, DEVICE and SYMBOL" in eight
    ten = _squash(_section(body, "## 10. "))
    assert "Pin.name" in ten and "filled since 131a" in ten
    seven = _squash(_section(body, "## 7. "))
    assert "this census still counts them" in seven
    # the pre-131a / pre-fix statements must not survive anywhere.
    squashed = _squash(body)
    assert "No pin names" not in squashed
    assert "which are dropped at parse time" not in squashed


def test_archive_metadata_is_complete():
    assert ARCHIVE.is_file()
    text = _text(ARCHIVE)
    assert len(text.splitlines()) >= 500
    assert text.startswith("# `epru-format` 历史归档")
    assert "## 归档元数据" in text
    for needle in (
        "来源",
        "原行段",
        "目标路径",
        "归档日期",
        "敏感信息审查结论",
        "历史逆向记录非现行规范",
        "2026-12-22",
        "已跟踪公开文档",
        "不含密钥",
        "epru-format-history-2026-12",
        "docs/epru-format.md",
    ):
        assert needle in text, f"archive metadata missing: {needle!r}"


def test_moved_history_phrases_live_only_in_the_archive():
    archive = _squash(_text(ARCHIVE))
    body = _squash(_text(DOC))
    for phrase in MOVED_HISTORY:
        assert phrase in archive, f"archived history lost: {phrase!r}"
        assert phrase not in body, f"history phrase still in the doc: {phrase!r}"
    assert "原 §9：Deviations from the earlier survey" in archive
    assert "原 §12：官方 V3 校准对照表" in archive


def test_archive_excludes_the_forbidden_stale_phrase():
    assert "52 NC" not in _text(ARCHIVE)


def test_relative_markdown_links_resolve_to_tracked_files():
    tracked = _tracked_files()
    for path in (DOC, ARCHIVE):
        p_dir = posixpath.dirname(path.relative_to(REPO).as_posix())
        for part in _relative_link_targets(path):
            rel = posixpath.normpath(posixpath.join(p_dir, part))
            assert not rel.startswith(".."), f"{path.name}: link escapes the repo: {part}"
            ok = rel in tracked or any(x.startswith(rel.rstrip("/") + "/") for x in tracked)
            assert ok, f"{path.name}: relative link is not a tracked file: {part}"
    assert any(
        target.endswith("archive/epru-format-history-2026-12.md")
        for target in _relative_link_targets(DOC)
    )
    assert "../epru-format.md" in _text(ARCHIVE)
    assert "../api-survey.md" in _text(ARCHIVE)


def test_no_markdown_links_point_at_local_artifacts():
    for path in (DOC, ARCHIVE):
        p_dir = posixpath.dirname(path.relative_to(REPO).as_posix())
        for part in _relative_link_targets(path):
            rel = posixpath.normpath(posixpath.join(p_dir, part))
            top = rel.split("/", 1)[0]
            assert top not in {"evidence", "outputs", ".tmp"} and not top.startswith(".tmp_"), (
                f"{path.name}: local artifact must be inline code, not a link: {part}"
            )


def test_body_has_no_stale_worktree_state_sentences():
    body = _text(DOC)
    for phrase in ("工作树已是混合未提交", "工作树是混合未提交", "未 commit"):
        assert phrase not in body
