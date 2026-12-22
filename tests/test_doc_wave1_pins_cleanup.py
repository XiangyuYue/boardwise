# -*- coding: utf-8 -*-
"""Wave-1 pin cleanup: five core docs are slim, history lives in one tracked archive.

These pins are deliberately narrow and structural: they do not weaken any existing
contract assertion.  They lock the new shape (line budgets, archive metadata and
links, section-local claims) and the removal of the 715A–717K batch loops from
SCHEDULE / draw.md / draw-line where those docs no longer carry the history.
"""
from __future__ import annotations

import ast
import posixpath
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ARCHIVE = "docs/archive/draw-manual-and-index-history-2026-12.md"
DOCS = {
    "docs/draw.md": (40, 600),
    "docs/draw-agent-assets.md": (40, 320),
    "tasks/SCHEDULE.md": (30, 200),
    "tasks/TASKMAP.md": (60, 650),
    "tasks/draw-line.md": (30, 140),
}
BATCH_TOKENS = ("713A", "713B", "715A", "715B", "715C", "715D", "715E", "715F",
                "716A", "716B", "717A", "717B", "717C", "717D", "717E", "717F",
                "717G", "717H", "717I", "717J", "717K", "K6B")
LINK = re.compile(r"!?\[[^\]]+\]\(([^)\s]+)\)")


def _text(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def _tracked() -> set[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=str(REPO), capture_output=True, check=True)
    return {p for p in out.stdout.decode("utf-8", errors="replace").split("\0") if p}


def _section(text: str, start: str, end: str) -> str:
    i = text.index(start)
    j = text.index(end, i + len(start))
    return text[i:j]


def test_five_docs_stay_inside_their_slim_line_ranges():
    for rel, (lo, hi) in DOCS.items():
        n = len(_text(rel).splitlines())
        assert lo <= n <= hi, f"{rel} has {n} lines, outside its anti-stub/anti-bloat range [{lo}, {hi}]"


def test_schedule_has_no_batch_history_sections_and_keeps_the_068d_route():
    sch = _text("tasks/SCHEDULE.md")
    for banned in ("## 历史主攻", "当前主攻（2026-11-24", "**715A ", "**717G "):
        assert banned not in sch, f"tasks/SCHEDULE.md still carries historical section prose: {banned!r}"
    assert "draw_lightweight_068.md" in sch, "SCHEDULE lost the 068D route link"
    assert "## 0.6.8 审查线开发重点" in sch and "review_quality_068.md" in sch


def test_taskmap_keeps_its_pinned_index_rows_and_status_budget():
    tm = _text("tasks/TASKMAP.md")
    for key in ("543", "201C", "201D", "201E", "700AN", "700AO", "700AP", "LCEDA-CLI"):
        rows = [ln for ln in tm.splitlines() if re.match(rf"^\|\s*{re.escape(key)}\s*\|", ln)]
        assert len(rows) == 1, f"TASKMAP row {key} must exist exactly once, got {len(rows)}"
    row = next(ln for ln in tm.splitlines() if ln.startswith("| 543 |"))
    for token in ("P38=`0ec4dc022ef38563`", "P39=`62e4828acc56a307`", "P39持久化未重开验证",
                  "agent 语义分岛", "解释器负责几何", "saved_verified"):
        assert token in row, f"TASKMAP 543 row lost {token!r}"
    for key, verdict in (("201C", "不复活"), ("201D", "不复活"), ("201E", "已落")):
        row = next(ln for ln in tm.splitlines() if ln.startswith(f"| {key} |"))
        assert verdict in row, f"TASKMAP {key} row lost {verdict!r}"
    lceda = next(ln for ln in tm.splitlines() if ln.startswith("| LCEDA-CLI |"))
    for token in ("fake runner", "不是真 session 验收", "boardwise_lceda_netlist", "260f9f1388330f3c"):
        assert token in lceda, f"TASKMAP LCEDA-CLI row lost {token!r}"
    assert "outputs/beta/700an-20261205/INSTALL.md" in tm
    long_rows = [ln.split("|")[1].strip() for ln in tm.splitlines()
                 if ln.startswith("| ") and len(ln.split("|")) >= 6
                 and ln.split("|")[1].strip() not in
                 ("LCEDA-CLI", "543", "201C", "201D", "201E", "700AN", "700AO", "700AP")
                 and len(ln.split("|")[3].strip()) > 140]
    assert not long_rows, f"TASKMAP status cells are still prose-long (>140): {long_rows[:8]}"


def test_archive_has_metadata_history_and_no_unmentioned_count_phrase():
    arc = _text(ARCHIVE)
    for token in ("## 归档元数据", "敏感信息审查", "历史快照", "2026-12-22",
                  "docs/draw.md", "docs/draw-agent-assets.md", "tasks/SCHEDULE.md",
                  "tasks/draw-line.md", "tasks/TASKMAP.md",
                  "715A", "715F", "717I", "717J", "717K", "K6B", "713A", "543B", "700H"):
        assert token in arc, f"archive lost {token!r}"
    assert "52 NC" not in arc, "archive must not carry the retired 52 NC phrase"
    assert "历史时点" in arc or "带时间点" in arc


def test_each_shrunk_doc_links_to_the_archive_and_it_resolves():
    tracked = _tracked()
    assert ARCHIVE in tracked, "the new archive must be staged/tracked before this pin runs"
    for rel in list(DOCS) + [ARCHIVE]:
        text = _text(rel)
        base = posixpath.dirname(rel)
        targets = []
        for m in LINK.finditer(text):
            target = m.group(1).split("#", 1)[0]
            if not target or target.startswith(("http://", "https://", "mailto:")):
                continue
            targets.append(posixpath.normpath(posixpath.join(base, target)))
        if rel != ARCHIVE:
            assert ARCHIVE in targets, f"{rel} has no relative Markdown link to {ARCHIVE}"
        for target in targets:
            assert not target.startswith(("evidence/", "outputs/", ".tmp")), (
                f"{rel} still has a Markdown link to a local artifact: {target}"
            )
            assert target in tracked, f"{rel} links to a file not tracked by git: {target}"


def test_draw_semantic_sections_keep_their_pinned_contract_sentences():
    draw = _text("docs/draw.md")
    preflight = _section(draw, "## Preflight", "## The flow")
    for token in ("boardwise draw preflight", "page-size-unreadable", "page-size-mismatch",
                  "project-level", "nextCommand", "read-only"):
        assert token in preflight, f"preflight section lost {token!r}"
    baseline = _section(draw, "### Baseline:", "#### Delivery status")
    for token in ("a fingerprint is not a quality reference", "It never proves the drawing is readable",
                  "is not a pass", "8802d317cfae", "81557467",
                  "diagnostics, not universal acceptance thresholds",
                  "以 P44 样例为准，按功能关系修正机械指标"):
        assert token in baseline, f"Baseline section lost {token!r}"
    p7 = _section(draw, "#### Native-apply reconciliation and visual acceptance", "## Persistence")
    for token in ("plan.target.pageUuid", "createNetLabel", "UniqueId",
                  "wrong-net negative control", "zero-part continuation", "independent-visual.md",
                  "layout visual fail", "303 warning groups", "Historical boundary",
                  "0 candidates", "49→47", "reference-replay"):
        assert token in p7, f"Native-apply section lost {token!r}"
    joint = _section(draw, "### Joint service groups (", "\n### ")
    for token in ("modules[].branchOrder", "serviceGroups[].branches",
                  "not acceptance of an automatic real WiFi drawing, the complete page or a live editor result",
                  "tests/test_548p54_service_columns.py::test_one_outward_column_reaches_the_complete_builder"):
        assert token in joint, f"Joint service section lost {token!r}"
    sop = draw[draw.index("## 落图 SOP 与机器闸"):]
    for token in ("同时严格超过 3 处和 2%", "evidence/589/P24_s11_conflict.txt", "几何闸（", "仅网表闸（",
                  "普通信号布线穿越不硬化"):
        assert token in sop, f"落图 SOP section lost {token!r}"
    offline = _section(draw, "### Offline layout:", "### move-block v2")
    for token in ("draw move-propose --layout", "edit plan --move --layout", "boardwise-layout-plan",
                  "readable, not executable"):
        assert token in offline, f"Offline layout section lost {token!r}"
    ak = _section(draw, "### Island spatial audit (700AK)", "\n### ")
    for token in ("pages[].metrics", "bounding-extent utilization", "None of these new", "moves an island"):
        assert token in ak, f"700AK section lost {token!r}"
    af = _section(draw, "### Declared wire paths and shared-trunk junctions", "### Measured target-pose")
    for token in ("at most one per wire", "No ChangePlan", "Shared-trunk live apply", "700Z / 700AB / 700AF / 700AL"):
        assert token in af, f"700AF/700AL section lost {token!r}"
    ag = _section(draw, "### Measured target-pose text and pin typography", "### Moving a functional island")
    for token in ("178 passed", "only a `(part_id, kind)` missing", "keeps the generic number",
                  "whole-page proof is still refused"):
        assert token in ag, f"700AG section lost {token!r}"
    ah = _section(draw, "### Moving a functional island to make direct stubs", "\n## ")
    for token in ("reviewOk=true", "30-unit horizontal", "seven production refusals", "not whole-page visual"):
        assert token in ah, f"700AH section lost {token!r}"


def test_current_draw_commands_are_all_documented():
    cli = _text("src/boardwise/cli.py")
    tree = ast.parse(cli)
    commands = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "DRAW_COMMANDS" for t in node.targets):
            commands = [k.value for k in node.value.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)]
    assert commands, "DRAW_COMMANDS not found in cli.py"
    draw = _text("docs/draw.md")
    for name in commands:
        assert f"`draw {name}" in draw or f"draw {name}" in draw, f"docs/draw.md does not document registered `draw {name}`"
    for sub in ("draw islands propose", "draw islands apply"):
        assert sub in draw, f"docs/draw.md does not document {sub}"


def test_715_717_batch_loops_no_longer_pin_schedule_draw_or_draw_line():
    src = _text("tests/test_doc_claims.py")
    tree = ast.parse(src)
    loops = 0
    for fn in [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]:
        seg = ast.get_source_segment(src, fn) or ""
        if not any(f'"{tok}"' in seg for tok in BATCH_TOKENS):
            continue
        for node in ast.walk(fn):
            if not isinstance(node, ast.For) or not isinstance(node.iter, (ast.Tuple, ast.List)):
                continue
            vals = [e.value for e in node.iter.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
            if sum(1 for v in vals if v.endswith(".md")) < 3:
                continue
            loops += 1
            for banned in ("tasks/SCHEDULE.md", "docs/draw.md", "tasks/draw-line.md"):
                assert banned not in vals, f"{fn.name} still pins {banned} in its batch tuple"
            assert ARCHIVE in vals, f"{fn.name} does not point its batch-history check at the archive"
            assert vals.count(ARCHIVE) == 1, f"{fn.name} repeats the archive path in its batch tuple"
    assert loops >= 20, f"expected >=20 batch loops checked, got {loops}"
