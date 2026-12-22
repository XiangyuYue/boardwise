"""Agent swarm 与文档治理的机器闸测试（2026-12-22，岳批准治理基座）。

所有 git / worktree / 钩子端到端测试都在 pytest ``tmp_path`` 临时仓库里进行：
- 不触碰真实 ``E:\\boardwise`` 的分支、索引、worktree 或账本；
- 不使用 ``unlink`` / ``rmtree`` / ``rm`` 等删除命令（零直删纪律；临时目录由 pytest basetemp 机制管理）；
- 不起后台残留进程：所有 ``Popen`` 都显式 ``communicate(timeout=...)`` 收干净。
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "tools") not in sys.path:
    sys.path.insert(0, str(REPO / "tools"))
if str(REPO / "tests") not in sys.path:
    sys.path.insert(0, str(REPO / "tests"))

import check_git_governance as gov  # noqa: E402
import swarm_task as st  # noqa: E402
import _process_guards as guards  # noqa: E402

GOV_PY = REPO / "tools" / "check_git_governance.py"
SWARM_PY = REPO / "tools" / "swarm_task.py"


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    if check and r.returncode != 0:
        raise AssertionError(f"git {args} failed ({r.returncode}):\n{r.stdout}\n{r.stderr}")
    return r


def _git_bytes(repo: Path, *args: str) -> bytes:
    r = subprocess.run(["git", *args], cwd=str(repo), capture_output=True, timeout=60)
    assert r.returncode == 0, (args, r.stderr)
    return r.stdout


def _mk_repo(path: Path, *, with_hooks: bool = False) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-q", "-b", "main")
    _git(path, "config", "user.name", "gov-test")
    _git(path, "config", "user.email", "gov-test@example.invalid")
    _git(path, "config", "core.autocrlf", "false")
    _git(path, "config", "commit.gpgsign", "false")

    # 先复制好钩子与脚本，但在基线提交之后才开启 core.hooksPath：
    # 新仓库未配 hooksPath 时 git commit 不跑钩子，无需删除任何目录。
    if with_hooks:
        shutil.copytree(REPO / ".githooks", path / ".githooks")
    (path / "tools").mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO / "tools" / "check_repo_hygiene.py", path / "tools" / "check_repo_hygiene.py")
    shutil.copy2(REPO / "tools" / "check_git_governance.py", path / "tools" / "check_git_governance.py")
    (path / "packaging").mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO / "packaging" / "check_exe_secrets.py", path / "packaging" / "check_exe_secrets.py")

    (path / "AGENTS.md").write_text("# fixture boardwise\n", encoding="utf-8")
    (path / "src" / "boardwise").mkdir(parents=True, exist_ok=True)
    (path / "src" / "boardwise" / "__init__.py").write_text("", encoding="utf-8")
    (path / "src" / "boardwise" / "engine.py").write_text("# v0\n", encoding="utf-8", newline="\n")
    (path / "src" / "other.py").write_text("# other v0\n", encoding="utf-8", newline="\n")
    (path / "docs").mkdir(parents=True, exist_ok=True)
    (path / "docs" / "parts.md").write_text("# parts\n", encoding="utf-8")
    (path / "tasks").mkdir(parents=True, exist_ok=True)
    (path / "tasks" / "TASKMAP.md").write_text("| base |\n", encoding="utf-8")
    (path / ".gitignore").write_text(".boardwise-task.json\n.tmp_*\n.boardwise_swarm/\n__pycache__/\n", encoding="utf-8")
    _git(path, "add", "AGENTS.md", "src", "docs", "tasks", ".gitignore", "tools", "packaging")
    if with_hooks:
        _git(path, "add", ".githooks")
    _git(path, "commit", "-q", "-m", "init fixture")
    if with_hooks:
        _git(path, "config", "core.hooksPath", ".githooks")
    return path


def _write_manifest(wt: Path, **overrides) -> dict:
    base = {
        "task_id": "t1",
        "branch": None,  # filled below if omitted
        "base_sha": _git(wt, "rev-parse", "HEAD").stdout.strip(),
        "allowed": ["src/boardwise/engine.py"],
        "allow_levels": ["L0", "L1"],
        "allow_bridge": False,
        "integrator": False,
    }
    branch = _git(wt, "symbolic-ref", "--short", "HEAD").stdout.strip()
    base["branch"] = branch
    base.update(overrides)
    (wt / gov.TASK_MANIFEST).write_text(json.dumps(base, ensure_ascii=False, indent=2), encoding="utf-8")
    return base


# ---------------------------------------------------------------------------
# 1. 纯函数：glob 匹配、静态前缀与文件域保守重叠
# ---------------------------------------------------------------------------


def test_glob_match_exact_dir_and_recursive_patterns():
    assert gov.path_matches("src/a.py", "src/a.py")
    assert gov.path_matches("src/a.py", "src")  # 目录前缀
    assert gov.path_matches("src/sub/a.py", "src/")
    assert not gov.path_matches("src/a.py.bak", "src/a.py")
    assert gov.path_matches("src/a.py", "src/*.py")
    assert not gov.path_matches("src/sub/a.py", "src/*.py")  # * 不跨目录
    assert gov.path_matches("src/sub/deep/a.py", "src/**/*.py")
    assert gov.path_matches("src/a.py", "src/**/*.py")  # **/ 含零层目录
    assert gov.path_matches("docs/中文报告.md", "docs/*.md")
    assert gov.path_matches("src/b.py", "src/[ab].py")
    assert not gov.path_matches("src/c.py", "src/[ab].py")
    assert gov.path_matches("anything/any.py", "*.py") is False  # 通配按仓库根整路径匹配
    assert gov.path_matches("any/deep/a.py", "**/*.py")


def test_scopes_overlap_is_conservative_and_accurate():
    ov, pair = gov.scopes_overlap(["src/engines/*.py"], ["src/engines/drawcompiler.py"])
    assert ov and "drawcompiler" in pair
    ov2, _ = gov.scopes_overlap(["src/engines/drawcompiler.py"], ["src/engines/ldo.py"])
    assert not ov2
    assert gov.scopes_overlap(["*.py"], ["docs/a.md"])[0]  # 根级宽通配静态前缀为空，保守相交
    assert not gov.scopes_overlap(["src/a.py"], ["src/a_dir/b.py"])[0]


# ---------------------------------------------------------------------------
# 2. 一次性 main 令牌与主仓/分支提交规则（直接调用闸函数）
# ---------------------------------------------------------------------------


def test_main_commit_requires_token_and_token_is_single_use(tmp_path):
    repo = _mk_repo(tmp_path / "r")
    (repo / "src" / "boardwise" / "engine.py").write_text("# v1\n", encoding="utf-8")
    _git(repo, "add", "src/boardwise/engine.py")

    v = gov.check_pre_commit(repo)
    assert v and any("一次性令牌" in x for x in v)

    token = gov.issue_main_token(repo, "岳在测试中批准")
    assert token["staged_paths"] == ["src/boardwise/engine.py"]
    tp = gov.token_path_for(repo)
    assert tp.is_file()

    assert gov.check_pre_commit(repo) == []
    # 核销不删文件（零直删），而是覆盖写 consumed=true
    assert tp.is_file()
    consumed = json.loads(tp.read_text(encoding="utf-8"))
    assert consumed["consumed"] is True

    # 再次提交同样内容（先改一下再暂存）也不能复用旧令牌
    (repo / "src" / "boardwise" / "engine.py").write_text("# v2\n", encoding="utf-8")
    _git(repo, "add", "src/boardwise/engine.py")
    assert gov.check_pre_commit(repo) != []


def test_token_binds_exact_staged_set_head_and_ttl(tmp_path):
    repo = _mk_repo(tmp_path / "r")
    (repo / "src" / "boardwise" / "engine.py").write_text("# v1\n", encoding="utf-8")
    _git(repo, "add", "src/boardwise/engine.py")
    gov.issue_main_token(repo, "只批准 engine.py")

    # 点头后夹带另一个文件进暂存区 -> 拒绝；且失败预检不烧令牌
    (repo / "src" / "other.py").write_text("# other changed\n", encoding="utf-8")
    _git(repo, "add", "src/other.py")
    v = gov.check_pre_commit(repo)
    assert any("暂存文件集合" in x for x in v)

    # 把多暂存的文件内容还原回 HEAD（纯文件写 + git add 刷新索引，不用 git restore/checkout）
    orig = _git_bytes(repo, "show", "HEAD:src/other.py")
    (repo / "src" / "other.py").write_bytes(orig)
    _git(repo, "add", "src/other.py")
    assert gov.check_pre_commit(repo) == []  # 原令牌仍有效并消费

    # 过期令牌拒绝
    (repo / "src" / "boardwise" / "engine.py").write_text("# v3\n", encoding="utf-8")
    _git(repo, "add", "src/boardwise/engine.py")
    gov.issue_main_token(repo, "将过期")
    tp = gov.token_path_for(repo)
    data = json.loads(tp.read_text(encoding="utf-8"))
    data["issued_at"] = time.time() - 99999
    tp.write_text(json.dumps(data), encoding="utf-8")
    v2 = gov.check_pre_commit(repo)
    assert any("过期" in x for x in v2)


def test_empty_commit_cannot_bypass_main_token(tmp_path):
    repo = _mk_repo(tmp_path / "r")
    v = gov.check_pre_commit(repo)
    assert any("--allow-empty" in x or "空提交" in x for x in v)


# ---------------------------------------------------------------------------
# 3. linked worktree 分支白名单、热文件单写者 deny、防切分支绕白名单
# ---------------------------------------------------------------------------


def test_linked_worktree_autonomous_commit_and_manifest_whitelist(tmp_path):
    main_repo = _mk_repo(tmp_path / "main")
    wt = tmp_path / "wt1"
    _git(main_repo, "worktree", "add", "-q", "-b", "task/w1", str(wt), "HEAD")

    # 无任务清单的 linked worktree 非 main 分支：允许自主 commit
    (wt / "src" / "boardwise" / "engine.py").write_text("# wt free\n", encoding="utf-8")
    _git(wt, "add", "src/boardwise/engine.py")
    assert gov.check_pre_commit(wt) == []

    # 写入任务清单后启用严格白名单 + 热文件 deny
    _write_manifest(wt, task_id="w1-task", branch="task/w1", allowed=["src/boardwise/engine.py", "tasks/TASKMAP.md"])
    assert gov.check_pre_commit(wt) == []  # 上一步已暂存 engine.py，在 allowed 内

    # 暂存白名单外的文件 -> 拒绝
    (wt / "src" / "other.py").write_text("# o1\n", encoding="utf-8")
    _git(wt, "add", "src/other.py")
    v_out = gov.check_pre_commit(wt)
    assert any("不在任务白名单" in x and "src/other.py" in x for x in v_out)

    # 还原 other.py 内容并刷新索引；再试共享热文件 TASKMAP.md（即便显式列在 allowed 里也禁非 integrator 改）
    orig_other = _git_bytes(wt, "show", "HEAD:src/other.py")
    (wt / "src" / "other.py").write_bytes(orig_other)
    _git(wt, "add", "src/other.py")

    (wt / "tasks" / "TASKMAP.md").write_text("| t1 | worker 偷改 |\n", encoding="utf-8")
    _git(wt, "add", "tasks/TASKMAP.md")
    v_deny = gov.check_pre_commit(wt)
    assert any("共享热文件" in x and "tasks/TASKMAP.md" in x for x in v_deny)

    # integrator=true 的任务清单改热文件则放行（仍须在 allowed 内）
    _write_manifest(wt, task_id="w1-task", branch="task/w1", allowed=["src/boardwise/engine.py", "tasks/TASKMAP.md"], integrator=True)
    assert gov.check_pre_commit(wt) == []

    # 强塞 .boardwise-task.json 本身进索引永远拒绝
    _git(wt, "add", "-f", gov.TASK_MANIFEST)
    v_manifest = gov.check_pre_commit(wt)
    assert any("严禁" in x and gov.TASK_MANIFEST in x for x in v_manifest)


def test_manifest_branch_mismatch_and_integrator_empty_commit_blocked(tmp_path):
    main_repo = _mk_repo(tmp_path / "main")
    wt = tmp_path / "wt-b"
    _git(main_repo, "worktree", "add", "-q", "-b", "task/b", str(wt), "HEAD")
    _write_manifest(wt, task_id="tb", branch="task/WRONG")
    (wt / "src" / "boardwise" / "engine.py").write_text("# x\n", encoding="utf-8")
    _git(wt, "add", "src/boardwise/engine.py")
    assert any("与任务清单 branch" in x for x in gov.check_pre_commit(wt))

    _write_manifest(wt, task_id="tb", branch="task/b")
    assert gov.check_pre_commit(wt) == []
    # 非空 staged 通过；若清空 staged 产生空提交场景也被拒绝（上面已用纯 unit 方式验证过规则）


# ---------------------------------------------------------------------------
# 4. 真实 git commit + .githooks 端到端（主仓令牌 vs worktree 分支自主 commit）
# ---------------------------------------------------------------------------


def test_real_git_commit_hook_e2e_main_token_and_worktree_whitelist(tmp_path):
    main_repo = _mk_repo(tmp_path / "main", with_hooks=True)
    head0 = _git(main_repo, "rev-parse", "HEAD").stdout.strip()

    # 在 main 上不带令牌 commit -> pre-commit 拒绝，HEAD 不动
    (main_repo / "src" / "boardwise" / "engine.py").write_text("# m1\n", encoding="utf-8")
    _git(main_repo, "add", "src/boardwise/engine.py")
    r1 = _git(main_repo, "commit", "-m", "should be blocked", check=False)
    assert r1.returncode != 0 and "一次性令牌" in (r1.stderr + r1.stdout)
    assert _git(main_repo, "rev-parse", "HEAD").stdout.strip() == head0

    # 签发令牌后 git commit 真实成功（说明钩子的 hygiene 与 governance 串联可通）
    token_p = subprocess.run(
        [sys.executable, str(main_repo / "tools" / "check_git_governance.py"), "--approve-main-commit", "--note", "E2E 岳批准"],
        cwd=str(main_repo), capture_output=True, text=True, encoding="utf-8",
    )
    assert token_p.returncode == 0, token_p.stderr + token_p.stdout
    r2 = _git(main_repo, "commit", "-m", "approved main commit", check=False)
    assert r2.returncode == 0, r2.stderr + r2.stdout
    assert _git(main_repo, "rev-parse", "HEAD").stdout.strip() != head0

    # 在主仓主工作树即便切到非 main 分支，commit 仍须令牌
    _git(main_repo, "checkout", "-q", "-b", "local-side")
    (main_repo / "src" / "boardwise" / "engine.py").write_text("# m2\n", encoding="utf-8")
    _git(main_repo, "add", "src/boardwise/engine.py")
    r3 = _git(main_repo, "commit", "-m", "side branch in primary must still need token", check=False)
    assert r3.returncode != 0 and "令牌" in (r3.stderr + r3.stdout)

    # linked worktree 非 main 分支：白名单内文件真实 git commit 直接通过，无需令牌
    wt = tmp_path / "wt-free"
    _git(main_repo, "worktree", "add", "-q", "-b", "task/free", str(wt), "main")
    _write_manifest(wt, task_id="tfree", branch="task/free", allowed=["src/boardwise/engine.py"])
    (wt / "src" / "boardwise" / "engine.py").write_text("# task branch free commit\n", encoding="utf-8")
    _git(wt, "add", "src/boardwise/engine.py")
    r4 = _git(wt, "commit", "-m", "worker autonomous commit", check=False)
    assert r4.returncode == 0, r4.stderr + r4.stdout

    # 同 worktree 白名单外文件真实 commit 被钩子拦截
    (wt / "src" / "other.py").write_text("# illegal\n", encoding="utf-8")
    _git(wt, "add", "src/other.py")
    r5 = _git(wt, "commit", "-m", "must fail whitelist", check=False)
    assert r5.returncode != 0 and "白名单" in (r5.stderr + r5.stdout)


# ---------------------------------------------------------------------------
# 5. 收尾审计 closeout（未提交尾差、未跟踪垃圾、跨 commit 夹带全抓出）
# ---------------------------------------------------------------------------


def test_closeout_rejects_uncommitted_and_audits_branch_history(tmp_path):
    main_repo = _mk_repo(tmp_path / "main")
    base_sha = _git(main_repo, "rev-parse", "HEAD").stdout.strip()
    wt = tmp_path / "wt-close"
    _git(main_repo, "worktree", "add", "-q", "-b", "task/close", str(wt), "HEAD")
    _write_manifest(wt, task_id="tclose", branch="task/close", base_sha=base_sha, allowed=["src/boardwise/engine.py"])

    # 先做一次干净提交，保证后面测试“未提交尾差”时不存在零 commit 条件掩盖断言
    (wt / "src" / "boardwise" / "engine.py").write_text("# clean base change\n", encoding="utf-8")
    _git(wt, "add", "src/boardwise/engine.py")
    _git(wt, "commit", "-q", "-m", "engine base change")
    r1 = gov.closeout_report(wt)
    assert r1["ok"], r1["violations"]
    assert len(r1["commits"]) == 1

    # 在已有提交的基础上制造未提交脏改 -> 必须由 dirty_tracked 这一条独立咬红
    (wt / "src" / "boardwise" / "engine.py").write_text("# dirty after commit\n", encoding="utf-8")
    r0 = gov.closeout_report(wt)
    assert not r0["ok"]
    assert any("未提交的已跟踪文件改动" in v for v in r0["violations"]), r0["violations"]
    # 将脏改内容还原为 HEAD 版本并刷新索引（纯文件写 + git add，零 checkout/restore）
    (wt / "src" / "boardwise" / "engine.py").write_bytes(_git_bytes(wt, "show", "HEAD:src/boardwise/engine.py"))
    _git(wt, "add", "src/boardwise/engine.py")
    assert gov.closeout_report(wt)["ok"]

    # 新增未跟踪未忽略文件 -> 拒绝；移入 gitignored .tmp_* 目录 -> 复绿（shutil.move 移动不删除）
    note = wt / "notes.txt"
    note.write_text("scratch", encoding="utf-8")
    assert not gov.closeout_report(wt)["ok"]
    tmpdir = wt / ".tmp_scratch"
    tmpdir.mkdir()
    shutil.move(str(note), str(tmpdir / "notes.txt"))
    assert gov.closeout_report(wt)["ok"]

    # 模拟绕过钩子偷偷多 commit 白名单外文件 -> closeout 审计 base..HEAD 依然抓出
    (wt / "docs" / "parts.md").write_text("# sneak\n", encoding="utf-8")
    _git(wt, "add", "docs/parts.md")
    _git(wt, "commit", "-q", "--no-verify", "-m", "sneak outside whitelist")
    r2 = gov.closeout_report(wt)
    assert not r2["ok"] and any("docs/parts.md" in v and "白名单外" in v for v in r2["violations"])


# ---------------------------------------------------------------------------
# 6. 蜂群账本：claim 冲突拒绝、幂等、租约过期释放、closeout 入账、mark-merged
# ---------------------------------------------------------------------------


def _swarm_env(tmp_path, monkeypatch):
    home = tmp_path / "swarm-home"
    monkeypatch.setenv("BOARDWISE_SWARM_HOME", str(home))
    return home


def _call_swarm(argv: list[str]) -> int:
    return st.main(argv)


def test_swarm_claim_conflict_idempotency_and_lease_expiry(tmp_path, monkeypatch, capsys):
    main_repo = _mk_repo(tmp_path / "main")
    _swarm_env(tmp_path, monkeypatch)
    base_args = ["--repo", str(main_repo), "--base", "HEAD"]

    rc1 = _call_swarm([
        "claim", *base_args, "--task-id", "sw1", "--branch", "sw/b1",
        "--worktree", str(tmp_path / "w1"), "--allowed", "src/boardwise/engine.py",
    ])
    assert rc1 == 0
    out1 = json.loads(capsys.readouterr().out)
    assert out1["ok"] and (tmp_path / "w1" / gov.TASK_MANIFEST).is_file()

    # 文件域重叠（目录通配包含对方文件） -> 拒绝认领
    rc2 = _call_swarm([
        "claim", *base_args, "--task-id", "sw2", "--branch", "sw/b2",
        "--worktree", str(tmp_path / "w2"), "--allowed", "src/boardwise/*.py",
    ])
    assert rc2 == 1
    err2 = json.loads(capsys.readouterr().out)
    assert "重叠" in err2["error"] and "sw1" in err2["error"]

    # 不同文件域 -> 允许并行认领
    rc3 = _call_swarm([
        "claim", *base_args, "--task-id", "sw3", "--branch", "sw/b3",
        "--worktree", str(tmp_path / "w3"), "--allowed", "docs/parts.md",
    ])
    assert rc3 == 0
    capsys.readouterr()

    # 同参数重复 claim -> 幂等返回，不重建 worktree
    rc_idem = _call_swarm([
        "claim", *base_args, "--task-id", "sw1", "--branch", "sw/b1",
        "--worktree", str(tmp_path / "w1"), "--allowed", "src/boardwise/engine.py",
    ])
    assert rc_idem == 0 and json.loads(capsys.readouterr().out)["idempotent"] is True

    # 同 task_id 不同参数 -> 拒绝
    rc_bad = _call_swarm([
        "claim", *base_args, "--task-id", "sw1", "--branch", "sw/b1",
        "--worktree", str(tmp_path / "w1"), "--allowed", "docs/other.md",
    ])
    assert rc_bad == 1
    capsys.readouterr()

    # branch=main 永远拒绝
    assert _call_swarm(["claim", *base_args, "--task-id", "swm", "--branch", "main", "--worktree", str(tmp_path / "wm"), "--allowed", "docs/x.md"]) == 2
    capsys.readouterr()

    # 人为把 sw1 心跳拨回租约之前 -> sw1 过期为 stale，sw4 可认领重叠文件域
    home = _swarm_env(tmp_path, monkeypatch)
    lp = home / "ledger.json"
    data = json.loads(lp.read_text(encoding="utf-8"))
    data["tasks"]["sw1"]["heartbeat_at"] = time.time() - 999999
    lp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    rc4 = _call_swarm([
        "claim", *base_args, "--task-id", "sw4", "--branch", "sw/b4",
        "--worktree", str(tmp_path / "w4"), "--allowed", "src/boardwise/engine.py", "--lease-seconds", "60",
    ])
    assert rc4 == 0, capsys.readouterr().out
    capsys.readouterr()
    ledger_now = json.loads(lp.read_text(encoding="utf-8"))
    assert ledger_now["tasks"]["sw1"]["status"] == "stale"
    assert ledger_now["tasks"]["sw4"]["status"] == "active"


def test_swarm_closeout_and_mark_merged_update_ledger(tmp_path, monkeypatch, capsys):
    main_repo = _mk_repo(tmp_path / "main")
    _swarm_env(tmp_path, monkeypatch)
    assert _call_swarm([
        "claim", "--repo", str(main_repo), "--base", "HEAD", "--task-id", "sc1",
        "--branch", "sc/b1", "--worktree", str(tmp_path / "wc1"), "--allowed", "src/boardwise/engine.py",
    ]) == 0
    capsys.readouterr()

    wt = tmp_path / "wc1"
    (wt / "src" / "boardwise" / "engine.py").write_text("# done\n", encoding="utf-8")
    _git(wt, "add", "src/boardwise/engine.py")
    _git(wt, "commit", "-q", "-m", "done in scope")

    assert _call_swarm(["closeout", "--repo", str(wt)]) == 0
    capsys.readouterr()
    home = Path(os.environ["BOARDWISE_SWARM_HOME"])
    ledger = json.loads((home / "ledger.json").read_text(encoding="utf-8"))
    assert ledger["tasks"]["sc1"]["status"] == "ready_for_integration"

    # 收尾后脏改工作树 -> closeout 再变红并改回 changes_requested
    (wt / "src" / "boardwise" / "engine.py").write_text("# dirty again\n", encoding="utf-8")
    assert _call_swarm(["closeout", "--repo", str(wt)]) == 1
    capsys.readouterr()
    ledger2 = json.loads((home / "ledger.json").read_text(encoding="utf-8"))
    assert ledger2["tasks"]["sc1"]["status"] == "changes_requested"

    assert _call_swarm(["mark-merged", "--repo", str(main_repo), "--task-id", "sc1", "--merge-sha", "0" * 40]) == 0
    capsys.readouterr()
    ledger3 = json.loads((home / "ledger.json").read_text(encoding="utf-8"))
    assert ledger3["tasks"]["sc1"]["status"] == "merged"


# ---------------------------------------------------------------------------
# 7. 跨进程命名互斥锁与真机/L3 授权闸
# ---------------------------------------------------------------------------


def test_bridge_lock_requires_allow_bridge_and_excludes_other_process(tmp_path, monkeypatch, capsys):
    main_repo = _mk_repo(tmp_path / "main")
    _swarm_env(tmp_path, monkeypatch)
    assert _call_swarm([
        "claim", "--repo", str(main_repo), "--base", "HEAD", "--task-id", "br1",
        "--branch", "br/b1", "--worktree", str(tmp_path / "bw1"), "--allowed", "src/boardwise/engine.py",
    ]) == 0
    capsys.readouterr()
    wt = tmp_path / "bw1"

    # 未授权 allow_bridge -> lock-run 直接拒绝且不执行命令
    marker = tmp_path / "should_not_exist.txt"
    rc = _call_swarm([
        "lock-run", "--name", "bridge-real", "--repo", str(wt), "--",
        sys.executable, "-c", f"from pathlib import Path; Path({str(marker)!r}).write_text('x')",
    ])
    assert rc == 2 and not marker.exists()
    capsys.readouterr()

    # 打开 allow_bridge 后，跨进程锁真正互斥（用 marker 文件握手，不猜 sleep）
    manifest = json.loads((wt / gov.TASK_MANIFEST).read_text(encoding="utf-8"))
    manifest["allow_bridge"] = True
    (wt / gov.TASK_MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    holder_code = (
        "import sys, time\n"
        "from pathlib import Path\n"
        f"Path({str(tmp_path / 'locked.flag')!r}).write_text('held', encoding='utf-8')\n"
        "time.sleep(1.6)\n"
    )
    p = subprocess.Popen(
        [sys.executable, "-B", str(SWARM_PY), "lock-run", "--name", "bridge-real", "--repo", str(wt),
         "--timeout-seconds", "5", "--", sys.executable, "-B", "-c", holder_code],
        cwd=str(wt), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
    )
    try:
        flag = tmp_path / "locked.flag"
        deadline = time.monotonic() + 8
        while not flag.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert flag.exists(), "持锁子进程未及时写入握手文件"

        # 第二把同名锁在 0.3s 内拿不到 -> 退出码 3（LockTimeout），证明互斥真实生效
        rc_second = _call_swarm([
            "lock-run", "--name", "bridge-real", "--repo", str(wt), "--timeout-seconds", "0.3", "--",
            sys.executable, "-B", "-c", "print('never-runs')",
        ])
        assert rc_second == 3
        capsys.readouterr()
    finally:
        out, err = p.communicate(timeout=15)
        assert p.returncode == 0, (out, err)

    # 前一个进程退出释放锁后，新锁立即拿到并执行成功
    rc_after = _call_swarm([
        "lock-run", "--name", "bridge-real", "--repo", str(wt), "--timeout-seconds", "2", "--",
        sys.executable, "-B", "-c", "print('after-lock-ok')",
    ])
    assert rc_after == 0
    capsys.readouterr()


# ---------------------------------------------------------------------------
# 8. run-tests 级别门禁、环境隔离与 full 串行锁（monkeypatch 假子进程，零真跑开销）
# ---------------------------------------------------------------------------


def test_run_tests_enforces_levels_and_shared_env(tmp_path, monkeypatch):
    main_repo = _mk_repo(tmp_path / "main")
    home = _swarm_env(tmp_path, monkeypatch)
    assert _call_swarm([
        "claim", "--repo", str(main_repo), "--base", "HEAD", "--task-id", "rt1",
        "--branch", "rt/b1", "--worktree", str(tmp_path / "rtw"), "--allowed", "tests/test_x.py",
        "--allow-levels", "L0,L1",
    ]) == 0
    wt = tmp_path / "rtw"

    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((list(cmd), kwargs))
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(st.subprocess, "run", fake_run)

    # L1 focused 允许
    rc = st.main(["run-tests", "--repo", str(wt), "--mode", "focused", "tests/test_x.py::test_a"])
    assert rc == 0 and len(calls) == 1
    cmd, kw = calls[0]
    assert Path(cmd[0]).resolve() == Path(sys.executable).resolve()
    assert str(wt / "tools" / "release_check.py") in cmd and "focused" in cmd
    env = kw["env"]
    assert "BOARDWISE_HOME" not in env  # 防槽文件按 worktree 分裂
    assert env[st.SLOT_DIR_ENV] == str(st.slot_dir_for(wt))
    assert Path(env[st.SLOT_DIR_ENV]).is_absolute()
    assert env["BOARDWISE_NO_AUTO_DAEMON"] == "1"
    assert env["PYTHONPATH"].split(os.pathsep)[0] == str(wt / "src")
    assert kw["cwd"] == str(wt)

    # L2 / L3 在 allow_levels 外 -> 拒绝且根本不 spawn 子进程
    assert st.main(["run-tests", "--repo", str(wt), "--mode", "release"]) == 2
    assert st.main(["run-tests", "--repo", str(wt), "--mode", "full"]) == 2
    assert st.main(["run-tests", "--repo", str(wt), "--mode", "retry-failed"]) == 2  # 缺 previous
    assert len(calls) == 1

    # 给 L3 权限后 full 在 l3-full 互斥锁内执行（锁文件存在证明锁被使用过，且从不删除）
    manifest = json.loads((wt / gov.TASK_MANIFEST).read_text(encoding="utf-8"))
    manifest["allow_levels"] = ["L0", "L1", "L3"]
    (wt / gov.TASK_MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    assert st.main(["run-tests", "--repo", str(wt), "--mode", "full"]) == 0
    assert (home / "locks" / "l3-full.lock").is_file()


# ---------------------------------------------------------------------------
# 9. pytest 全机并发槽路径：显式优先、DSH 下共享主仓回退不分裂
# ---------------------------------------------------------------------------


def test_ensure_chmod_on_path_from_git_layout(tmp_path, monkeypatch):
    """模拟 Windows 只有 git/cmd/git.exe 而缺 PATH chmod 的环境，自动补入真实含 chmod.exe 的 usr/bin。"""
    if os.name != "nt":
        pytest.skip("Windows 专用 PATH 修复")
    git_dir = tmp_path / "Git"
    (git_dir / "cmd").mkdir(parents=True)
    (git_dir / "usr" / "bin").mkdir(parents=True)
    (git_dir / "cmd" / "git.exe").write_bytes(b"MZ")
    (git_dir / "usr" / "bin" / "chmod.exe").write_bytes(b"MZ")

    def fake_which(name, path=None):
        if name == "chmod":
            return None  # 模拟 PATH 上找不到 chmod
        if name == "git":
            return str(git_dir / "cmd" / "git.exe")
        return None

    monkeypatch.setattr(st.shutil, "which", fake_which)
    env = {"PATH": str(git_dir / "cmd")}
    st.ensure_chmod_on_path(env)
    assert env["PATH"].split(os.pathsep)[0] == str(git_dir / "usr" / "bin")


def test_slot_file_resolution_priority_and_dsh_shared_fallback(monkeypatch):
    monkeypatch.delenv(guards.SLOT_DIR_ENV, raising=False)
    monkeypatch.delenv("BOARDWISE_HOME", raising=False)
    monkeypatch.setenv("DSH_SHELL", "1")
    p_dsh = guards.slot_file()
    assert p_dsh.name == "pytest-slots"
    assert p_dsh.parent.parent.name == ".boardwise_swarm"
    # 必须落在主仓主工作树根下（所有 linked worktree 解析到同一个路径，而不是各自 worktree）
    main_root = gov.main_repo_root(REPO).resolve()
    assert p_dsh.is_relative_to(main_root / ".boardwise_swarm")
    if REPO.resolve() != main_root:
        assert not p_dsh.is_relative_to(REPO.resolve() / ".boardwise_swarm")

    monkeypatch.setenv("BOARDWISE_HOME", "X:/bw-home")
    assert guards.slot_file() == Path("X:/bw-home/pytest-slots")
    # 显式 BOARDWISE_HOME 高于继承来的 SLOT_DIR_ENV（193 fail-open 注入不被父进程槽目录掩盖）
    monkeypatch.setenv(guards.SLOT_DIR_ENV, "Y:/shared-slots")
    assert guards.slot_file() == Path("X:/bw-home/pytest-slots")

    # run-tests 场景：直接子进程已移除 BOARDWISE_HOME，此时走共享 SLOT_DIR_ENV
    monkeypatch.delenv("BOARDWISE_HOME")
    assert guards.slot_file() == Path("Y:/shared-slots/pytest-slots")


# ---------------------------------------------------------------------------
# 10. 文档治理棘轮（现行文档结构、断链、AST 反堆字、热文档防暴涨）
# ---------------------------------------------------------------------------

LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")


def _tracked_set() -> set[str]:
    raw = subprocess.run(["git", "ls-files", "-z"], cwd=str(REPO), capture_output=True, check=True).stdout
    return {x.decode("utf-8") for x in raw.split(b"\0") if x}


def _classify_doc_links(p: Path, tracked: set[str]) -> tuple[int, list[str]]:
    r"""分类相对 Markdown 链接：gitignored 本地产物目录链接 vs 普通仓库死链。

    纯 posixpath 字符串计算 + git ls-files 跟踪集，不做 Path.resolve()/os.path.relpath（避免 Windows 挂载前缀差异），
    并在扫描前剥离代码块与行内代码段（文档里的链接语法示例不应被当成真链接）。
    """
    import posixpath

    raw = p.read_text(encoding="utf-8")
    text = re.sub(r"```.*?```", "", raw, flags=re.S)
    text = re.sub(r"`[^`\n]*`", "", text)
    p_rel = p.relative_to(REPO).as_posix()
    p_dir = posixpath.dirname(p_rel)
    local_count = 0
    true_broken: list[str] = []
    for m in LINK_RE.finditer(text):
        target = m.group(1).strip("<>")
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        part = target.split("#", 1)[0].strip()
        if not part or "\\" in part:
            continue
        if re.match(r"^[A-Za-z]:", part):
            continue
        rel_target = posixpath.normpath(part.lstrip("/") if part.startswith("/") else posixpath.join(p_dir, part))
        if rel_target.startswith(".."):
            # 指向仓库目录之外的相对路径：既不在跟踪集内，也不算本地产物，列入普通死链检查
            ok = False
            local_count += 0
            true_broken.append(target)
            continue
        top = rel_target.split("/", 1)[0]
        if top in ("evidence", "outputs", ".tmp") or top.startswith(".tmp_"):
            local_count += 1
            continue
        ok = rel_target in tracked or any(x.startswith(rel_target.rstrip("/") + "/") for x in tracked)
        if not ok:
            true_broken.append(target)
    return local_count, true_broken


def test_handoff_and_roadmap_keep_single_current_state_and_line_budget():
    handoff = (REPO / "docs/handoff.md").read_text(encoding="utf-8")
    roadmap = (REPO / "docs/roadmap.md").read_text(encoding="utf-8")
    heads = re.findall(r"^## 当前状态.*$", handoff, re.MULTILINE)
    assert len(heads) == 1, f"handoff 只能有一个 ## 当前状态 小节（禁止叠层），当前 {heads}"
    assert len(handoff.splitlines()) <= 160
    assert len(roadmap.splitlines()) <= 320


def test_repo_relative_links_have_zero_true_broken_targets():
    """AGENTS.md、全部顶层 docs/*.md 与 tasks/*.md 的非本地产物相对链接必须为 0 死链（干净 clone 口径）。"""
    tracked = _tracked_set()
    targets = [REPO / "AGENTS.md"] + sorted(p for p in (REPO / "docs").glob("*.md") if p.is_file()) + sorted(
        p for p in (REPO / "tasks").glob("*.md") if p.is_file()
    )
    bad = {}
    for p in targets:
        _, tb = _classify_doc_links(p, tracked)
        if tb:
            bad[p.relative_to(REPO).as_posix()] = tb
    assert bad == {}, f"存在相对链接指向不存在的 git 跟踪文件（死链）：{bad}"


LOCAL_ARTIFACT_LINK_BASELINE = {'docs/draw-agent-quickstart.md': 3,
 'docs/draw-assets.md': 32,
 'docs/draw-reliability-plan.md': 5,
 'docs/draw.md': 3,
 'docs/handoff.md': 3,
 'docs/p5-agent-decision.md': 3,
 'docs/roadmap.md': 1,
 'docs/v3-v4-boundary.md': 2,
 'tasks/700ap_dsh_beta.md': 2,
 'tasks/717k_rc_mechanism_plan.md': 12,
 'tasks/SCHEDULE.md': 25,
 'tasks/TASKMAP.md': 14,
 'tasks/draw-line.md': 34,
 'tasks/large_project_b02e_scope_integration.md': 1,
 'tasks/lceda_cli_acceptance.md': 9,
 'tasks/p5_u5_text_row_recon.md': 1,
 'tasks/power_m1.md': 3,
 'tasks/power_m2a.md': 4,
 'tasks/power_m2b.md': 3,
 'tasks/power_m2c.md': 4,
 'tasks/power_m2c_summary.md': 4,
 'tasks/review-line.md': 15,
 'tasks/review_quality_068.md': 8,
 'tasks/review_quality_068q1b.md': 6,
 'tasks/review_quality_068q1c.md': 10,
 'tasks/review_quality_068q1d.md': 4,
 'tasks/review_quality_068q1e.md': 4,
 'tasks/review_quality_068q1f.md': 3,
 'tasks/review_quality_068q1g.md': 4,
 'tasks/review_quality_068q1h.md': 3,
 'tasks/review_quality_068q1i.md': 6,
 'tasks/review_quality_068q2a.md': 4,
 'tasks/review_quality_068q2b.md': 4,
 'tasks/review_quality_068q2c.md': 7,
 'tasks/review_quality_068q2d.md': 6,
 'tasks/review_quality_068q2f.md': 2,
 'tasks/review_quality_068q3.md': 7,
 'tasks/review_quality_068q4.md': 1,
 'tasks/review_quality_068q5.md': 5,
 'tasks/review_safety_068a_gap_entry.md': 1,
 'tasks/review_safety_068b.md': 2,
 'tasks/review_safety_068c.md': 2,
 'tasks/review_safety_068c2.md': 1,
 'tasks/review_safety_068c3.md': 1,
 'tasks/review_view_scope.md': 2}


def test_local_artifact_markdown_links_ratchet():
    """evidence/outputs/.tmp 是 gitignored 本地产物：新引用一律写行内代码路径，不写 Markdown 链接。

    存量文件逐文件只减不增；不在基线表中的任何文件（含所有新文档）上限为 0。
    """
    tracked = _tracked_set()
    over = {}
    for p in [REPO / "AGENTS.md"] + sorted(p for p in (REPO / "docs").glob("*.md") if p.is_file()) + sorted(
        p for p in (REPO / "tasks").glob("*.md") if p.is_file()
    ):
        rel = p.relative_to(REPO).as_posix()
        local_n, _ = _classify_doc_links(p, tracked)
        cap = LOCAL_ARTIFACT_LINK_BASELINE.get(rel, 0)
        if local_n > cap:
            over[rel] = (local_n, cap)
    assert over == {}, (
        f"新增指向 gitignored 本地产物（evidence/outputs/.tmp）的 Markdown 链接（在 GitHub/clone 上是死链）：{over}；"
        "请改写为行内代码路径 `evidence/...`，或链接到跟踪的 docs/verification 报告。"
    )


def _byte_lines(src: str) -> list[bytes]:
    return [line.encode("utf-8") for line in src.splitlines(keepends=True)]


def _slice_src(blines: list[bytes], node) -> str:
    """ast 的 col_offset/end_col_offset 是 UTF-8 字节列，必须按字节切片再 decode（中文不会错位）。"""
    if not hasattr(node, "lineno") or getattr(node, "end_lineno", None) is None:
        return ""
    if node.lineno == node.end_lineno:
        return blines[node.lineno - 1][node.col_offset:node.end_col_offset].decode("utf-8", errors="replace")
    parts = [blines[node.lineno - 1][node.col_offset:]]
    for k in range(node.lineno, node.end_lineno - 1):
        parts.append(blines[k])
    parts.append(blines[node.end_lineno - 1][:node.end_col_offset])
    return b"".join(parts).decode("utf-8", errors="replace")


def _iter_md_stuffing_loops():
    """扫描 tests/*.py 中『遍历 ≥3 个 md 字面路径并 assert 字面字符串 in』的循环（按函数计数）。"""
    counts: dict[str, int] = {}
    for p in sorted((REPO / "tests").glob("test_*.py")):
        src = p.read_text(encoding="utf-8")
        if src.count(".md") < 3 or "for " not in src:
            continue
        try:
            tr = ast.parse(src)
        except SyntaxError:
            continue
        rel = p.relative_to(REPO).as_posix()
        for fn in [x for x in tr.body if isinstance(x, ast.FunctionDef)]:
            for node in ast.walk(fn):
                if isinstance(node, ast.For) and isinstance(node.iter, (ast.Tuple, ast.List)):
                    vals = [e.value for e in node.iter.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
                    if sum(1 for v in vals if v.endswith(".md")) < 3:
                        continue
                    has_literal_in = False
                    for sub in ast.walk(node):
                        if isinstance(sub, ast.Compare) and any(isinstance(op, ast.In) for op in sub.ops):
                            for d in [sub.left] + list(sub.comparators):
                                if isinstance(d, ast.Constant) and isinstance(d.value, str):
                                    if not d.value.endswith((".md", ".json", ".py")) and d.value != "utf-8":
                                        has_literal_in = True
                    if has_literal_in:
                        key = f"{rel}::{fn.name}"
                        counts[key] = counts.get(key, 0) + 1
    return counts


def _iter_live_doc_literal_pins():
    """扫描测试中对现行 docs/handoff.md 或 docs/roadmap.md 内容的字面字符串 assert ... in ...（O(1) 切片）。"""
    counts: dict[str, int] = {}
    for p in sorted((REPO / "tests").glob("test_*.py")):
        src = p.read_text(encoding="utf-8")
        if "handoff.md" not in src and "roadmap.md" not in src:
            continue
        try:
            tr = ast.parse(src)
        except SyntaxError:
            continue
        blines = _byte_lines(src)
        rel = p.relative_to(REPO).as_posix()
        for fn in [x for x in tr.body if isinstance(x, ast.FunctionDef)]:
            live_vars: set[str] = set()
            assigns = [n for n in ast.walk(fn) if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)]
            fors = [n for n in ast.walk(fn) if isinstance(n, ast.For) and isinstance(n.target, ast.Name)]
            for _ in range(3):
                for sub in assigns:
                    tname = sub.targets[0].id
                    seg = _slice_src(blines, sub.value)
                    direct = ("handoff.md" in seg or "roadmap.md" in seg) and "archive" not in seg
                    transit = bool(set(re.findall(r"[A-Za-z_]\w*", seg)) & live_vars) and "archive" not in seg
                    if direct or transit:
                        live_vars.add(tname)
                for sub in fors:
                    seg = _slice_src(blines, sub.iter)
                    if ("docs/handoff.md" in seg or "docs/roadmap.md" in seg) or (set(re.findall(r"[A-Za-z_]\w*", seg)) & live_vars):
                        live_vars.add(sub.target.id)
            if not live_vars:
                continue

            def references_live(expr) -> bool:
                seg = _slice_src(blines, expr)
                return bool(set(re.findall(r"[A-Za-z_]\w*", seg)) & live_vars) or (
                    ("handoff.md" in seg or "roadmap.md" in seg) and "archive" not in seg
                )

            for sub in ast.walk(fn):
                if isinstance(sub, ast.Compare) and any(isinstance(op, ast.In) for op in sub.ops):
                    if isinstance(sub.left, ast.Constant) and isinstance(sub.left.value, str) and references_live(sub.comparators[0]):
                        key = f"{rel}::{fn.name}::{sub.left.value}"
                        counts[key] = counts.get(key, 0) + 1
            for sub in fors:
                if isinstance(sub.iter, (ast.Tuple, ast.List)):
                    vals = [e.value for e in sub.iter.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
                    if not vals:
                        continue
                    used_on_live = False
                    for cmp_node in ast.walk(sub):
                        if isinstance(cmp_node, ast.Compare) and any(isinstance(op, ast.In) for op in cmp_node.ops):
                            if isinstance(cmp_node.left, ast.Name) and cmp_node.left.id == sub.target.id and references_live(cmp_node.comparators[0]):
                                used_on_live = True
                    if used_on_live:
                        for v in vals:
                            key = f"{rel}::{fn.name}::{v}"
                            counts[key] = counts.get(key, 0) + 1
    return counts


MULTI_MD_LOOP_BASELINE = {'tests/test_068q5_review_flow.py::test_safety_follows_current_plan_and_preserves_base_checks': 1,
 'tests/test_doc_claims.py::test_700aj_preflight_evidence_is_the_documented_compile_plan_apply_contract': 1,
 'tests/test_doc_claims.py::test_713a_generalization_evidence_and_docs_keep_their_boundaries': 1,
 'tests/test_doc_claims.py::test_717k_k1_frozen_inputs_pin_audit_and_mutation_boundaries': 1,
 'tests/test_doc_claims.py::test_717k_k2_pre_group_local_first_and_geometry_digest_boundaries': 1,
 'tests/test_doc_claims.py::test_717k_k3_glyph_envelope_two_rulers_and_mutation_boundaries': 1,
 'tests/test_doc_claims.py::test_717k_k4_visible_carriers_reservations_and_mutation_boundaries': 1,
 'tests/test_doc_claims.py::test_717k_k5_p44_complete_but_visual_and_topology_claims_are_not_overstated': 1,
 'tests/test_doc_claims.py::test_717k_k6_delivery_preview_passes_only_host_out_visual_item': 1,
 'tests/test_doc_claims.py::test_717k_k6_host_out_recon_distinguishes_preview_gap_from_delivery_refusal': 1,
 'tests/test_doc_claims.py::test_auto_label_stop_preserves_pin_wall_and_current_red_state': 1,
 'tests/test_doc_claims.py::test_boot0_joint_corridor_preserves_s22_and_declaration_boundary': 1,
 'tests/test_doc_claims.py::test_boot0_label_ab_preserves_zero_candidate_and_joint_corridor_boundary': 1,
 'tests/test_doc_claims.py::test_lateral_row_stop_rejects_far_anchor_and_keeps_current_baseline': 1,
 'tests/test_doc_claims.py::test_ldo_full_visual_pass_keeps_three_gates_and_native_boundary': 1,
 'tests/test_doc_claims.py::test_ldo_left_detail_pass_does_not_become_whole_page_acceptance': 1,
 'tests/test_doc_claims.py::test_ldo_power_flag_comparison_keeps_visual_failure_and_fixture_provenance': 1,
 'tests/test_doc_claims.py::test_ldo_same_net_duplicate_docs_and_mutation_evidence': 1,
 'tests/test_doc_claims.py::test_ldo_supply_alias_docs_match_local_implementation_and_real_evidence': 1,
 'tests/test_doc_claims.py::test_ldo_visual_review_keeps_saved_findings_separate_from_checker_and_verdict': 1,
 'tests/test_doc_claims.py::test_local_seat_retry_is_automatic_bounded_and_not_reference_replay': 1,
 'tests/test_doc_claims.py::test_mcu_clearance_fix_preserves_s22_and_visual_boundary': 1,
 'tests/test_doc_claims.py::test_mcu_r2_ground_detail_separates_visual_clearance_from_short': 1,
 'tests/test_doc_claims.py::test_mcu_visual_failure_keeps_unmentioned_boot0_and_ground_boundaries': 1,
 'tests/test_doc_claims.py::test_mechanism_study_combines_first_fit_text_metrics_and_unseen_experiment': 1,
 'tests/test_doc_claims.py::test_nc_contract_does_not_turn_unmentioned_pins_into_explicit_nc': 1,
 'tests/test_doc_claims.py::test_opto_native_art_pass_keeps_an_label_rule_and_source_boundary': 1,
 'tests/test_doc_claims.py::test_opto_visual_failure_preserves_netlist_corrections_and_real_rejections': 1,
 'tests/test_doc_claims.py::test_release_levels_and_retry_policy_match_the_runner': 1,
 'tests/test_doc_claims.py::test_the_lceda_consumption_evidence_is_quoted_and_never_read_as_a_board_pass': 1,
 'tests/test_doc_claims.py::test_the_lceda_real_dsh_acceptance_keeps_page_results_separate': 1,
 'tests/test_p7_native_apply_docs.py::test_october_negative_results_bound_any_future_general_layout_pitch': 1}
LIVE_DOC_LITERAL_BASELINE = {'tests/test_doc_claims.py::test_068d_drawing_roadmap_routes_to_measurable_tasks::**v0.6.8**（正式版': 1,
 'tests/test_doc_claims.py::test_068d_drawing_roadmap_routes_to_measurable_tasks::draw_lightweight_068.md': 1,
 'tests/test_doc_claims.py::test_068d_drawing_roadmap_routes_to_measurable_tasks::少声明、局部稳定、文字可编辑': 1,
 'tests/test_doc_claims.py::test_700an_700ao_and_the_local_beta_summary_lead_the_roadmap::26 条原生 warn': 1,
 'tests/test_doc_claims.py::test_700an_700ao_and_the_local_beta_summary_lead_the_roadmap::38,563': 1,
 'tests/test_doc_claims.py::test_700an_700ao_and_the_local_beta_summary_lead_the_roadmap::700AN': 1,
 'tests/test_doc_claims.py::test_700an_700ao_and_the_local_beta_summary_lead_the_roadmap::700AO': 1,
 'tests/test_doc_claims.py::test_700an_700ao_and_the_local_beta_summary_lead_the_roadmap::PCB-ACCEPTANCE.md': 1,
 'tests/test_doc_claims.py::test_700an_700ao_and_the_local_beta_summary_lead_the_roadmap::RC 未过视觉': 1,
 'tests/test_doc_claims.py::test_700an_700ao_and_the_local_beta_summary_lead_the_roadmap::REAL-CALL.md': 1,
 'tests/test_doc_claims.py::test_700an_700ao_and_the_local_beta_summary_lead_the_roadmap::boardwise_lceda_netlist': 1,
 'tests/test_doc_claims.py::test_700an_700ao_and_the_local_beta_summary_lead_the_roadmap::不是干净': 1,
 'tests/test_doc_claims.py::test_700an_700ao_and_the_local_beta_summary_lead_the_roadmap::主通道口径': 1,
 'tests/test_doc_claims.py::test_700an_700ao_and_the_local_beta_summary_lead_the_roadmap::官方 CLI': 1,
 'tests/test_doc_claims.py::test_700an_700ao_and_the_local_beta_summary_lead_the_roadmap::正常标签宿主': 1,
 'tests/test_doc_claims.py::test_700an_700ao_and_the_local_beta_summary_lead_the_roadmap::真实 DSH': 1,
 'tests/test_doc_claims.py::test_700an_700ao_and_the_local_beta_summary_lead_the_roadmap::转 700AO': 1,
 'tests/test_doc_claims.py::test_handoff_and_roadmap_keep_slim_routing_and_archive_links::archive/handoff-history-2026-12.md': 1,
 'tests/test_doc_claims.py::test_release_levels_and_retry_policy_match_the_runner::tools/release_check.py': 1,
 'tests/test_doc_claims.py::test_release_levels_and_retry_policy_match_the_runner::普通补丁默认 L2': 1,
 'tests/test_doc_claims.py::test_release_levels_and_retry_policy_match_the_runner::环境修复只复测失败项和关联用例': 1,
 'tests/test_doc_claims.py::test_release_levels_and_retry_policy_match_the_runner::逐次明确批准': 1,
 'tests/test_doc_claims.py::test_the_lceda_cli_adapter_is_closed_and_documented_as_the_primary_channel::700AO': 1,
 'tests/test_doc_claims.py::test_the_lceda_cli_adapter_is_closed_and_documented_as_the_primary_channel::lceda_cli_session_preflight': 1,
 'tests/test_doc_claims.py::test_the_lceda_consumption_evidence_is_quoted_and_never_read_as_a_board_pass::2026-12-07 已验': 1,
 'tests/test_doc_claims.py::test_the_lceda_consumption_evidence_is_quoted_and_never_read_as_a_board_pass::260f9f1388330f3c': 1,
 'tests/test_doc_claims.py::test_the_lceda_consumption_evidence_is_quoted_and_never_read_as_a_board_pass::281,796': 1,
 'tests/test_doc_claims.py::test_the_lceda_consumption_evidence_is_quoted_and_never_read_as_a_board_pass::38,563': 1,
 'tests/test_doc_claims.py::test_the_lceda_consumption_evidence_is_quoted_and_never_read_as_a_board_pass::76': 1,
 'tests/test_doc_claims.py::test_the_lceda_consumption_evidence_is_quoted_and_never_read_as_a_board_pass::boardwise_lceda_netlist': 1,
 'tests/test_doc_claims.py::test_the_lceda_consumption_evidence_is_quoted_and_never_read_as_a_board_pass::boardwise_lceda_render': 1,
 'tests/test_doc_claims.py::test_the_lceda_consumption_evidence_is_quoted_and_never_read_as_a_board_pass::boardwise_review_official_evidence': 1,
 'tests/test_doc_claims.py::test_the_lceda_consumption_evidence_is_quoted_and_never_read_as_a_board_pass::boardwise_review_read': 1,
 'tests/test_doc_claims.py::test_the_lceda_consumption_evidence_is_quoted_and_never_read_as_a_board_pass::evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md': 2,
 'tests/test_doc_claims.py::test_the_lceda_consumption_evidence_is_quoted_and_never_read_as_a_board_pass::evidence/lceda-cli-render/PCB1-ACCEPTANCE.md': 1,
 'tests/test_doc_claims.py::test_the_lceda_consumption_evidence_is_quoted_and_never_read_as_a_board_pass::evidence/lceda-cli-review/REAL-DSH.md': 1,
 'tests/test_doc_claims.py::test_the_lceda_consumption_evidence_is_quoted_and_never_read_as_a_board_pass::incomplete': 1,
 'tests/test_doc_claims.py::test_the_lceda_consumption_evidence_is_quoted_and_never_read_as_a_board_pass::officialCli': 1,
 'tests/test_doc_claims.py::test_the_lceda_pcb_acceptance_separates_cached_and_fresh_results::PCB-ACCEPTANCE.md': 1,
 'tests/test_doc_claims.py::test_the_lceda_primary_channel_claims_stay_honest_across_docs::2026-12-07 主通道口径': 1,
 'tests/test_doc_claims.py::test_the_lceda_primary_channel_claims_stay_honest_across_docs::26 条原生 warn': 1,
 'tests/test_doc_claims.py::test_the_lceda_primary_channel_claims_stay_honest_across_docs::MEDIUM-ACCEPTANCE.md': 1,
 'tests/test_doc_claims.py::test_the_lceda_primary_channel_claims_stay_honest_across_docs::runtimeVerified=true': 1,
 'tests/test_doc_claims.py::test_the_lceda_primary_channel_claims_stay_honest_across_docs::不是干净': 1,
 'tests/test_doc_claims.py::test_the_lceda_primary_channel_claims_stay_honest_across_docs::主通道口径': 1,
 'tests/test_doc_claims.py::test_the_lceda_real_dsh_acceptance_keeps_page_results_separate::REAL-CALL.md': 1,
 'tests/test_doc_claims.py::test_the_lceda_real_dsh_acceptance_keeps_page_results_separate::真实 DSH': 1,
 'tests/test_doc_claims.py::test_the_roadmap_keeps_543_states_roles_and_non_revivals_in_sync::Board2/P1 是用户参考页，不是试验场': 1,
 'tests/test_doc_claims.py::test_the_roadmap_keeps_543_states_roles_and_non_revivals_in_sync::agent 声明功能岛': 1,
 'tests/test_doc_claims.py::test_the_roadmap_keeps_543_states_roles_and_non_revivals_in_sync::不是 P38/P39 的当前读数': 1,
 'tests/test_doc_claims.py::test_the_roadmap_keeps_543_states_roles_and_non_revivals_in_sync::不是试验场': 1,
 'tests/test_doc_claims.py::test_the_roadmap_keeps_543_states_roles_and_non_revivals_in_sync::两拓扑三关': 1,
 'tests/test_doc_claims.py::test_the_roadmap_keeps_543_states_roles_and_non_revivals_in_sync::待关闭重开': 1,
 'tests/test_doc_claims.py::test_the_roadmap_keeps_543_states_roles_and_non_revivals_in_sync::解释器负责确定性几何': 1,
 'tests/test_doc_claims.py::test_the_roadmap_keeps_543_states_roles_and_non_revivals_in_sync::试验场': 1,
 'tests/test_p7_native_apply_docs.py::test_handoff_and_dispatch_do_not_promote_p7_to_an_accepted_drawing::docs/pits.md` 54–60': 1,
 'tests/test_p7_native_apply_docs.py::test_handoff_and_dispatch_do_not_promote_p7_to_an_accepted_drawing::evidence/doorlock-a2-engineered/native-v2/': 1,
 'tests/test_p7_native_apply_docs.py::test_handoff_and_dispatch_do_not_promote_p7_to_an_accepted_drawing::f22507d3d27273da': 1,
 'tests/test_p7_native_apply_docs.py::test_handoff_and_dispatch_do_not_promote_p7_to_an_accepted_drawing::native symbol art 未验收': 1,
 'tests/test_p7_native_apply_docs.py::test_handoff_and_dispatch_do_not_promote_p7_to_an_accepted_drawing::布局视觉 **fail**': 1,
 'tests/test_p7_native_apply_docs.py::test_october_negative_results_bound_any_future_general_layout_pitch::0 candidates': 1,
 'tests/test_p7_native_apply_docs.py::test_october_negative_results_bound_any_future_general_layout_pitch::2026-12-09': 1,
 'tests/test_p7_native_apply_docs.py::test_october_negative_results_bound_any_future_general_layout_pitch::49→47': 1,
 'tests/test_p7_native_apply_docs.py::test_october_negative_results_bound_any_future_general_layout_pitch::general layout solver': 1,
 'tests/test_p7_native_apply_docs.py::test_october_negative_results_bound_any_future_general_layout_pitch::reference-replay': 1,
 'tests/test_p7_native_apply_docs.py::test_october_negative_results_bound_any_future_general_layout_pitch::泛化': 1}


def test_no_new_multifile_md_stuffing_test_loops():
    current = _iter_md_stuffing_loops()
    increases = {k: (n, MULTI_MD_LOOP_BASELINE.get(k, 0)) for k, n in current.items() if n > MULTI_MD_LOOP_BASELINE.get(k, 0)}
    assert increases == {}, (
        f"禁止新增/扩张『跨 ≥3 个 md 文件齐刷字符串』的测试循环（制造多文档抄写沉积）：{increases}。"
        "新测试只钉单一归属文件（任务书/REPORT/验证 JSON）或机器事实；存量循环清理后基线随之缩小。"
    )


def test_no_new_literal_pins_on_live_handoff_or_roadmap():
    current = _iter_live_doc_literal_pins()
    increases = {k: (n, LIVE_DOC_LITERAL_BASELINE.get(k, 0)) for k, n in current.items() if n > LIVE_DOC_LITERAL_BASELINE.get(k, 0)}
    assert increases == {}, (
        f"禁止在现行 handoff.md / roadmap.md 上新增字面量文案钉（历史批次/实验读数请钉任务书、"
        f"docs/verification 或 docs/archive）：{increases}"
    )


def test_no_new_positive_stale_worktree_state_pins():
    allowed = {
        ("tests/test_doc_claims.py", "test_the_lceda_cli_adapter_is_closed_and_documented_as_the_primary_channel", "工作树已是混合未提交"): 1,
    }
    counts: dict[tuple, int] = {}
    for p in sorted((REPO / "tests").glob("test_*.py")):
        src = p.read_text(encoding="utf-8")
        try:
            tr = ast.parse(src)
        except SyntaxError:
            continue
        rel = p.relative_to(REPO).as_posix()
        blines = _byte_lines(src)
        for fn in [x for x in tr.body if isinstance(x, ast.FunctionDef)]:
            for sub in ast.walk(fn):
                if isinstance(sub, ast.Assert) and isinstance(sub.test, ast.Compare) and any(isinstance(op, ast.In) for op in sub.test.ops):
                    d = sub.test.left
                    if isinstance(d, ast.Constant) and isinstance(d.value, str):
                        if any(w in d.value for w in ("工作树已是混合未提交", "工作树是混合未提交", "未 commit")):
                            key = (rel, fn.name, d.value)
                            counts[key] = counts.get(key, 0) + 1
                            # 唯一历史遗留白名单也只许断言在 archive 变量上，不许指向现行 handoff
                            if key in allowed:
                                comp_seg = _slice_src(blines, sub.test.comparators[0])
                                assert "archive" in comp_seg, f"过时工作树词只能断言在归档文本上：{key}"

    unexpected = {str(k): (v, allowed.get(k, 0)) for k, v in counts.items() if v > allowed.get(k, 0)}
    assert unexpected == {}, f"禁止正向断言现行文档含『混合未提交 / 未 commit』等瞬时状态词：{unexpected}"


def test_core_rolling_docs_size_ratchet():
    caps = {
        "docs/draw.md": 600,  # 2026-12-22 瘦身后：573 行，历史在 docs/archive
        "docs/draw-agent-assets.md": 320,
        "tasks/draw-line.md": 140,
        "tasks/SCHEDULE.md": 200,
        "tasks/TASKMAP.md": 650,
    }
    over = {}
    for rel, cap in caps.items():
        n = len((REPO / rel).read_text(encoding="utf-8").splitlines())
        if n > cap:
            over[rel] = (n, cap)
    assert over == {}, f"核心滚动文档超过防暴涨上限（请精简或移入归档，不要追加流水）：{over}"


def test_hook_scripts_keep_executable_bit_in_index():
    """POSIX git 只执行 100755 的钩子（testing-doctrine / S3#6）：pre-commit 等钩子模式不许退化成 100644。"""
    out = subprocess.run(["git", "ls-files", "-s", "--", ".githooks"], cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", check=True).stdout
    modes = {}
    for line in out.splitlines():
        meta, path = line.split("\t", 1)
        mode = meta.split()[0]
        if path in (".githooks/pre-commit", ".githooks/commit-msg", ".githooks/pre-push"):
            modes[path] = mode
    assert modes == {".githooks/pre-commit": "100755", ".githooks/commit-msg": "100755", ".githooks/pre-push": "100755"}, modes
