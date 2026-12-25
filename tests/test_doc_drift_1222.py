# -*- coding: utf-8 -*-
"""doc-drift-1222: 2026-12-22 dispatch priority, branch and merged-worktree cleanup rules."""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _read(relative: str) -> str:
    return (REPO / relative).read_text(encoding="utf-8")


def _section(text: str, start: str, end: str) -> str:
    i = text.index(start)
    j = text.index(end, i + len(start))
    return text[i:j]


def _numbered_items(section: str) -> list[str]:
    return [line for line in section.splitlines() if re.match(r"^\d+\. ", line)]


def test_draw_line_priority_follows_agent_adjusted_and_reference_study():
    draw_line = _read("tasks/draw-line.md")
    gap = _section(draw_line, "## 当前缺口与下一小批（按优先级）", "## 常用命令与证据路径")
    queue = _section(draw_line, "## 当前待派队列（按优先级）", "## 派单必写清单")

    gap_items = _numbered_items(gap)
    queue_items = _numbered_items(queue)
    assert gap_items, "当前缺口与下一小批 lost its numbered priority list"
    assert queue_items, "当前待派队列 lost its numbered priority list"

    # 2026-12-26 AGENTS.md §0 ruling: agent-adjusted / .eprj3 are the main chains;
    # automatic compiler expansion and 068D auto-first-draft are not default work.
    for first in (gap_items[0], queue_items[0]):
        assert "自动首稿" not in first, "auto first-draft expansion must not be priority 1"
        assert "P07_chain" not in first, "068D P07_chain auto draft must not be priority 1"
        assert "P7" not in first, "P7 must not be default priority 1"
    assert "参考项目" in queue_items[0] and "校准" in queue_items[0], (
        "current priority 1 must be the approved calibration batch against the reference project"
    )
    assert "agent-adjusted" in gap_items[1] and ".eprj3" in gap_items[1]
    assert len(queue_items) >= 2
    assert "不扩大已停止的 MCU 距离扫描" in draw_line, (
        "stopped MCU distance-scan boundary must be kept"
    )
    assert "agent-adjusted" in draw_line and 'recovery.route="agent-adjusted"' in draw_line
    assert "只碰任务书逐字点名的 `test`/`test2`" not in draw_line, (
        "V3 test/test2 must not be stated as default live write target"
    )
    assert "`test v4`" in draw_line, "draw-line lost the V4 test v4 write target"

    assert "未验收历史失败项" in draw_line, "P7 lost its unaccepted historical-failure label"
    assert "只在岳逐案专项授权时另立专项批处理" in draw_line, (
        "P7 lost the per-case explicit-authorization boundary"
    )
    assert "不占默认待派第 1 位" in draw_line, "P7 lost its non-default priority boundary"
    assert "也不得写成已验收" in draw_line, "P7 must never be written as accepted"

    for token in (
        "f22507d3d27273da",
        "布局视觉 **fail**",
        "native symbol art 未验收",
        "docs/pits.md` 54–60",
        "evidence/doorlock-a2-engineered/native-v2/",
        "2026-12-09",
        "0 candidates",
        "49→47",
        "reference-replay",
        "泛化",
        "boardwise-draw",
        "开工前必须加载",
        "指纹",
        "不得把「逐字节不变」写成通过",
        "8802d317cfae",
        "勘误",
        "无必要绕行仍是拒因",
        "均只作诊断，不设成新阈值",
    ):
        assert token in draw_line, f"tasks/draw-line.md lost {token!r}"
    assert "draw_lightweight_068.md" in draw_line, "draw-line lost the 068D route"


def test_shared_platform_defaults_to_task_worktrees_not_main():
    text = _read("tasks/shared-platform.md")
    assert "审查线后续在主仓 `main` 开发" not in text
    assert "审查线后续在主仓 main 开发" not in text
    section5 = _section(text, "## 5. worktree 与并行派单", "## 6. 053R")
    assert "非 `main` 分支" in section5, "§5 lost the non-main default branch rule"
    assert "worktree" in section5
    assert ".boardwise-task.json" in section5, "§5 lost the task-manifest whitelist source"
    assert "`allowed` 白名单" in section5, "§5 lost the allowed whitelist rule"
    assert "主仓 `main` 仅限岳逐字点名集成批" in section5, "§5 lost the main-only integration batch rule"
    assert "一次性令牌" in section5, "§5 lost the one-time main token rule"
    assert "旧\n`E:\\boardwise\\.tmp_review_line` 只标记废弃，不自动回收" in section5 or (
        "旧 `E:\\boardwise\\.tmp_review_line` 只标记废弃，不自动回收" in section5
    ), "§5 lost the retired review-line worktree boundary"
    assert "已合入 `main`" in section5 and "及时回收" in section5, (
        "§5 lost the merged-clean swarm worktree cleanup rule"
    )
    assert "删分支" in section5 and "逐次经岳批准" in section5, (
        "§5 lost the per-case approval boundary for branch deletion"
    )
    assert "绝不自动回收他人 worktree" in section5
    for token in (
        "兼容矩阵",
        "negative control",
        "未覆盖不得写",
        "分歧库",
        "重复PCB",
        "moveVersion: 2",
        "toRotation",
        "after-proof",
        "fake",
    ):
        assert token in text, f"tasks/shared-platform.md lost {token!r}"


def test_agents_worktree_lifecycle_has_the_dual_track_rule():
    text = _read("AGENTS.md")
    assert "已合入 `main`" in text, "AGENTS.md lost the merged-main precondition"
    assert "及时回收" in text, "AGENTS.md lost the timely cleanup rule"
    assert "git status --porcelain" in text, "AGENTS.md lost the clean-status check"
    assert "Windows 回收站" in text, "AGENTS.md lost the recycle-bin route"
    assert "git worktree prune" in text, "AGENTS.md lost the prune step"
    assert "git worktree remove" in text, "AGENTS.md lost the safe-remove alternative"
    assert "绝不 `--force` 强删" in text, "AGENTS.md lost the no-force-delete rule"
    assert "删分支" in text and "仍逐次经岳批准" in text, (
        "AGENTS.md lost the per-case approval boundary for branch deletion"
    )
    assert "未合入" in text, "AGENTS.md lost the unmerged-worktree approval boundary"
    assert "绝不自动回收他人 worktree" in text, (
        "AGENTS.md lost the never-auto-recycle-others rule"
    )


def test_workspace_conventions_worktree_lifecycle_has_the_dual_track_rule():
    text = _read("docs/workspace-conventions.md")
    assert "已合入 `main`" in text, "workspace-conventions lost the merged-main precondition"
    assert "及时回收" in text, "workspace-conventions lost the timely cleanup rule"
    assert "git status --porcelain" in text, "workspace-conventions lost the clean-status check"
    assert "Windows 回收站" in text, "workspace-conventions lost the recycle-bin route"
    assert "git worktree prune" in text, "workspace-conventions lost the prune step"
    assert "git worktree remove" in text, "workspace-conventions lost the safe-remove alternative"
    assert "绝不 `--force` 强删" in text, "workspace-conventions lost the no-force-delete rule"
    assert "删分支" in text and "仍逐次经岳批准" in text, (
        "workspace-conventions lost the per-case approval boundary for branch deletion"
    )
    assert "未合入" in text, "workspace-conventions lost the unmerged-worktree approval boundary"
    assert "绝不自动回收他人 worktree" in text, (
        "workspace-conventions lost the never-auto-recycle-others rule"
    )
    for token in (
        "evidence/<批号>/",
        "outputs/review/<批号>/",
        "experiments/<名称>/",
        "outputs/experiments/<名称>/",
        ".tmp_<批号>/",
        ".tmp_pt_<批号>",
        "保留 / 归档 / 可回收",
        "git worktree list --porcelain",
        "tests/test_workspace_conventions.py",
    ):
        assert token in text, f"docs/workspace-conventions.md lost {token!r}"
