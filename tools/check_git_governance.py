#!/usr/bin/env python3
"""Git / swarm 提交与交卷治理闸（纯标准库，供 .githooks/pre-commit 与蜂群收尾调用）。

设计原则（岳 2026-12-22 裁）：
- **主 worktree / `main` 分支 / detached HEAD 提交**：必须持有岳点头后由主代理签发的一次性令牌
  ``boardwise-main-commit-ok.json``（放在 git common dir，跨 worktree 共享同一份）。
  令牌绑定签发时的 ``HEAD`` 与**精确排序后的 staged 文件列表**；校验通过后立即用 ``os.replace``
  覆盖写为 ``consumed: true`` 核销（**不使用任何 unlink/删除命令**，遵守零直删红线）。
- **linked worktree 的非 `main` 分支**：允许 agent 自主小批 ``git add <具体文件>`` / ``git commit``；
  若 worktree 根有 ``.boardwise-task.json``，则 staged 文件必须全部落在 ``allowed`` 白名单内；
  非 integrator 任务还不得触碰 ``deny`` 与内置共享热文件名单（``TASKMAP``/``PROGRESS``/``handoff``/
  ``roadmap``/``SCHEDULE``/两份 ``SKILL``/``AGENTS.md``/钩子与治理脚本自身——单写者归 Integrator）。
- **关闭交接（closeout）**：审计 ``base..HEAD`` 的全部提交改动文件是否在白名单内，并要求
  工作树 ``git status --porcelain``（不含 gitignored 文件）完全干净、分支非 main、至少有提交（除非
  只读任务显式声明 ``allow_zero_commits``），否则 ``ok=False``、退出码 1，绝不把未提交尾差当完成。

非 boardwise 夹具仓库（例如 193 保密钩子测试拷贝 .githooks 到 ``name='x'`` 的空测试仓库）：
``is_boardwise_repo`` 为 False，``--pre-commit`` 直接放行，不影响跨平台保密钩子测试。
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

TASK_MANIFEST = ".boardwise-task.json"
TOKEN_FILENAME = "boardwise-main-commit-ok.json"
AUDIT_FILENAME = "boardwise-governance-audit.jsonl"
TOKEN_TTL_SECONDS = 900  # 15 分钟内必须完成本次已批准提交，过期作废

#: 非 integrator 任务默认禁改的共享热文件与治理闸文件（单写者保护 + 防拆闸）。
DEFAULT_HOT_DENY_GLOBS = (
    "tasks/TASKMAP.md",
    "PROGRESS.md",
    "docs/handoff.md",
    "docs/roadmap.md",
    "tasks/SCHEDULE.md",
    "AGENTS.md",
    ".agents/skills/**",
    ".kimi-code/skills/**",
    ".githooks/**",
    "tools/check_git_governance.py",
    "tools/swarm_task.py",
    "tests/conftest.py",
    "tests/_process_guards.py",
    ".gitignore",
    ".gitattributes",
)

_TASK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class GovernanceError(Exception):
    """配置或状态损坏（fail-closed，绝不当作通过）。"""


def run_git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    r = subprocess.run(
        ["git", "-c", "core.quotepath=false", *args],
        cwd=str(repo),
        env=env,
        capture_output=True,
        timeout=60,
    )
    if check and r.returncode != 0:
        err = r.stderr.decode("utf-8", errors="replace").strip()
        raise GovernanceError(f"git {' '.join(args)} 失败：{err}")
    return r


def git_text(repo: Path, *args: str) -> str:
    return run_git(repo, *args).stdout.decode("utf-8", errors="replace").strip()


def git_nul_paths(repo: Path, *args: str) -> list[str]:
    out = run_git(repo, *args).stdout
    return [p.decode("utf-8", errors="replace") for p in out.split(b"\0") if p]


def current_branch(repo: Path) -> str | None:
    r = run_git(repo, "symbolic-ref", "--short", "-q", "HEAD", check=False)
    if r.returncode != 0:
        return None
    name = r.stdout.decode("utf-8", errors="replace").strip()
    return name or None


def common_git_dir(repo: Path) -> Path:
    raw = git_text(repo, "rev-parse", "--git-common-dir")
    p = Path(raw)
    if not p.is_absolute():
        p = repo / p
    return p.resolve()


def git_dir_path(repo: Path) -> Path:
    raw = git_text(repo, "rev-parse", "--git-dir")
    p = Path(raw)
    if not p.is_absolute():
        p = repo / p
    return p.resolve()


def main_repo_root(repo: Path) -> Path:
    common = common_git_dir(repo)
    return common.parent if common.name == ".git" else common


def is_primary_worktree(repo: Path) -> bool:
    return git_dir_path(repo) == common_git_dir(repo)


def is_boardwise_repo(repo: Path) -> bool:
    return (repo / TASK_MANIFEST).is_file() or (
        (repo / "AGENTS.md").is_file() and (repo / "src" / "boardwise").is_dir()
    )


def _norm_rel(path: str) -> str:
    p = path.replace("\\", "/").strip()
    while p.startswith("./"):
        p = p[2:]
    return p


def path_matches(path: str, pattern: str) -> bool:
    """仓库相对 posix 路径的 glob 匹配。

    规则：
    - 无通配符（``*?[]``）的 pattern：匹配该文件本身，或作为目录前缀匹配其下所有文件；
    - pattern 以 ``/`` 结尾：视为目录前缀；
    - 含通配符的 pattern：按整路径匹配（按段处理，``*``/``?`` 不跨 ``/``，``**`` 可跨任意层目录）。
    """
    p = _norm_rel(path)
    pat = _norm_rel(pattern)
    if not pat:
        return False
    if pat.endswith("/"):
        return p.startswith(pat)
    if not re.search(r"[*?[]", pat):
        return p == pat or p.startswith(pat + "/")
    tokens = ["<<DST>>" if seg == "**" else _segment_regex(seg) for seg in pat.split("/")]
    body = "/".join(tokens).replace("<<DST>>/", "(?:.*/)?").replace("<<DST>>", ".*")
    return re.fullmatch(body, p, flags=re.DOTALL) is not None


def _segment_regex(seg: str) -> str:
    """单段（不含 /）通配转正则：* 与 ? 不跨目录分隔符，支持 [abc]/[!a] 字符类。"""
    out: list[str] = []
    i = 0
    n = len(seg)
    while i < n:
        ch = seg[i]
        if ch == "*":
            out.append("[^/]*")
        elif ch == "?":
            out.append("[^/]")
        elif ch == "[":
            j = i + 1
            if j < n and seg[j] in ("!", "^"):
                j += 1
            if j < n and seg[j] == "]":
                j += 1
            while j < n and seg[j] != "]":
                j += 1
            if j >= n:
                out.append(re.escape("["))
            else:
                inner = seg[i + 1:j]
                if inner.startswith("!"):
                    inner = "^" + inner[1:]
                inner = inner.replace("\\", "\\\\")
                out.append("[" + inner + "]")
                i = j
        else:
            out.append(re.escape(ch))
        i += 1
    return "".join(out)


def static_prefix(pattern: str) -> str:
    """glob 的静态路径前缀（用于保守判重叠：宁可多报，不可漏报）。"""
    pat = _norm_rel(pattern).rstrip("/")
    m = re.search(r"[*?[]", pat)
    if m is None:
        return pat
    slash = pat.rfind("/", 0, m.start())
    return pat[:slash] if slash >= 0 else ""


def _prefix_related(a: str, b: str) -> bool:
    if not a or not b:
        return True  # 一方静态前缀到根目录（如 *.py），保守判为相交
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


def scopes_overlap(globs_a: list[str], globs_b: list[str]) -> tuple[bool, str]:
    for ga in globs_a:
        pa = static_prefix(ga)
        for gb in globs_b:
            pb = static_prefix(gb)
            if _prefix_related(pa, pb):
                return True, f"{ga} × {gb}"
    return False, ""


def load_manifest(worktree: Path) -> dict | None:
    p = worktree / TASK_MANIFEST
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        raise GovernanceError(f"{TASK_MANIFEST} 不是合法 JSON：{exc}") from exc
    if not isinstance(data, dict):
        raise GovernanceError(f"{TASK_MANIFEST} 顶层必须是 JSON 对象")
    if not isinstance(data.get("task_id"), str) or not _TASK_ID_RE.match(data["task_id"]):
        raise GovernanceError(f"{TASK_MANIFEST} 缺少合法 task_id")
    allowed = data.get("allowed")
    if not isinstance(allowed, list) or not allowed or not all(isinstance(x, str) and x.strip() for x in allowed):
        raise GovernanceError(f"{TASK_MANIFEST} allowed 必须是非空路径 glob 列表")
    for g in allowed:
        if ".." in g.replace("\\", "/").split("/"):
            raise GovernanceError(f"allowed glob 不得包含 .. 越界段：{g}")
    levels = data.get("allow_levels", ["L0", "L1"])
    if not isinstance(levels, list) or any(lv not in ("L0", "L1", "L2", "L3") for lv in levels):
        raise GovernanceError(f"{TASK_MANIFEST} allow_levels 只能取 L0/L1/L2/L3 列表")
    return data


def deny_globs_for(manifest: dict) -> list[str]:
    explicit = [g for g in manifest.get("deny", []) if isinstance(g, str)]
    if manifest.get("integrator") is True:
        return explicit
    return explicit + list(DEFAULT_HOT_DENY_GLOBS)


def token_path_for(repo: Path) -> Path:
    return common_git_dir(repo) / TOKEN_FILENAME


def _atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp.{os.getpid()}.json")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)  # 原子覆盖同一目标文件，绝不 unlink/删除


def append_audit(repo: Path, event: dict) -> None:
    entry = {"time": time.time(), "pid": os.getpid(), **event}
    log = common_git_dir(repo) / AUDIT_FILENAME
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def consume_token(repo: Path, token_path: Path) -> None:
    data = json.loads(token_path.read_text(encoding="utf-8"))
    data["consumed"] = True
    data["consumed_at"] = time.time()
    _atomic_write_json(token_path, data)
    append_audit(repo, {"event": "consume_main_token", "head": data.get("head"), "staged_count": len(data.get("staged_paths", []))})


def issue_main_token(repo: Path, note: str) -> dict:
    if not note.strip():
        raise GovernanceError("--note 必填：写明岳在哪次对话/以什么内容批准本次 main 提交")
    branch = current_branch(repo)
    if branch != "main":
        raise GovernanceError(f"--approve-main-commit 只在 main 分支签发（当前分支：{branch!r}）")
    staged = sorted(git_nul_paths(repo, "diff", "--cached", "--name-only", "--diff-filter=ACMRDT", "-z"))
    if not staged:
        raise GovernanceError("当前暂存区为空，不能签发绑定空文件集的令牌（先 git add <具体文件>）")
    head = git_text(repo, "rev-parse", "HEAD")
    token = {
        "version": 1,
        "head": head,
        "staged_paths": staged,
        "issued_at": time.time(),
        "ttl_seconds": TOKEN_TTL_SECONDS,
        "consumed": False,
        "approved_by": "yue",
        "note": note.strip(),
    }
    tp = token_path_for(repo)
    _atomic_write_json(tp, token)
    append_audit(repo, {"event": "issue_main_token", "head": head, "staged_paths": staged, "note": note.strip()})
    return token


def check_pre_commit(repo: Path) -> list[str]:
    if not is_boardwise_repo(repo):
        return []
    branch = current_branch(repo)
    staged = sorted(git_nul_paths(repo, "diff", "--cached", "--name-only", "--diff-filter=ACMRDT", "-z"))
    violations: list[str] = []

    if TASK_MANIFEST in staged:
        violations.append(f"{TASK_MANIFEST} 是本机任务清单（已 gitignore），严禁 -f 强加进提交")

    try:
        manifest = load_manifest(repo)
    except GovernanceError as exc:
        violations.append(str(exc))
        return violations

    main_like = branch == "main" or branch is None or is_primary_worktree(repo)
    if not staged:
        if main_like:
            return violations + ["禁止在主仓 / main 分支 / 游离 HEAD 做空提交（--allow-empty 不得绕过一次性令牌闸）"]
        if manifest is not None:
            return violations + ["任务 worktree 内禁止 --allow-empty 空提交（每次提交必须携带真实白名单改动）"]
        return violations

    if main_like:
        tp = token_path_for(repo)
        if not tp.is_file():
            return violations + [
                "主仓主工作树 / main 分支 / 游离 HEAD 的提交必须逐次经岳点头，并由主代理签发一次性令牌后再 commit：",
                '  python tools/check_git_governance.py --approve-main-commit --note "<岳批准说明>"',
                f"（本次暂存 {len(staged)} 个文件：{', '.join(staged[:8])}{' …' if len(staged) > 8 else ''}；令牌必须与暂存清单完全一致）",
            ]
        try:
            token = json.loads(tp.read_text(encoding="utf-8"))
        except Exception as exc:
            return violations + [f"一次性令牌文件损坏，请重新向岳确认后签发：{exc}"]
        head = git_text(repo, "rev-parse", "HEAD")
        problems: list[str] = []
        if token.get("consumed") is True:
            problems.append("令牌已被消费（一次性令牌不可复用）")
        if token.get("head") != head:
            problems.append(f"令牌绑定的 HEAD={token.get('head')} 与当前 HEAD={head} 不一致（签发后分支已动）")
        if token.get("staged_paths") != staged:
            problems.append("暂存文件集合与令牌批准的文件集合不完全一致（禁止点头后夹带文件，或漏提交文件）")
        issued_at = token.get("issued_at")
        age = (time.time() - float(issued_at)) if isinstance(issued_at, (int, float)) else 1e12
        if age < 0 or age > float(token.get("ttl_seconds", TOKEN_TTL_SECONDS)):
            problems.append(f"令牌已过期（签发于 {age:.0f} 秒前）")
        if problems:
            return violations + [f"main 一次性提交令牌校验未过：{p}" for p in problems]
        consume_token(repo, tp)
        return violations

    # linked worktree 非 main 分支：允许自主小批 commit；有任务清单则严格按白名单。
    if manifest is not None:
        mb = manifest.get("branch")
        if mb and mb != branch:
            violations.append(f"当前分支 {branch!r} 与任务清单 branch={mb!r} 不一致（禁止切分支绕白名单）")
        allowed = manifest["allowed"]
        deny = deny_globs_for(manifest)
        outside = [p for p in staged if not any(path_matches(p, g) for g in allowed)]
        denied = [p for p in staged if any(path_matches(p, g) for g in deny)]
        if outside:
            violations.append(f"以下暂存文件不在任务白名单 allowed 内（禁 git add -A 混入他物）：{outside}")
        if denied:
            violations.append(f"以下暂存文件命中任务禁触/共享热文件（由 Integrator 单写者统一维护）：{denied}")
    return list(dict.fromkeys(violations))


def _parse_porcelain_z(raw: bytes) -> tuple[list[str], list[str]]:
    items = [x.decode("utf-8", errors="replace") for x in raw.split(b"\0") if x]
    dirty: list[str] = []
    untracked: list[str] = []
    i = 0
    while i < len(items):
        entry = items[i]
        if len(entry) < 4:
            i += 1
            continue
        xy, path = entry[:2], entry[3:]
        if xy[0] in ("R", "C"):
            i += 2  # rename/copy 在 -z 格式下多占一个字段（原路径）
            if xy != "??":
                dirty.append(path)
            continue
        if xy == "??":
            untracked.append(path)
        else:
            dirty.append(path)
        i += 1
    return dirty, untracked


def closeout_report(worktree: Path) -> dict:
    report: dict = {
        "ok": False,
        "task_id": None,
        "worktree": str(worktree.resolve()),
        "branch": None,
        "base_sha": None,
        "head_sha": None,
        "commits": [],
        "changed_files": [],
        "dirty_tracked": [],
        "untracked": [],
        "violations": [],
    }
    violations: list[str] = []
    try:
        manifest = load_manifest(worktree)
    except GovernanceError as exc:
        report["violations"] = [str(exc)]
        return report
    if manifest is None:
        report["violations"] = [f"当前目录没有 {TASK_MANIFEST}，无法做蜂群任务收尾审计"]
        return report

    report["task_id"] = manifest["task_id"]
    branch = current_branch(worktree)
    report["branch"] = branch
    if not branch or branch == "main":
        violations.append(f"交卷分支必须是非 main 任务分支（当前：{branch!r}）")
    mb = manifest.get("branch")
    if mb and branch != mb:
        violations.append(f"当前分支 {branch!r} 与任务清单声明 {mb!r} 不符")

    try:
        head = git_text(worktree, "rev-parse", "HEAD")
        report["head_sha"] = head
        base_raw = manifest.get("base_sha")
        if not base_raw or not re.fullmatch(r"[0-9a-fA-F]{7,40}", str(base_raw)):
            violations.append(f"任务清单 base_sha 非法：{base_raw!r}")
            base = None
        else:
            full_base = git_text(worktree, "rev-parse", f"{base_raw}^{{commit}}")
            report["base_sha"] = full_base
            base = full_base
            if run_git(worktree, "merge-base", "--is-ancestor", base, "HEAD", check=False).returncode != 0:
                violations.append(f"基线 {base[:12]} 不是当前 HEAD {head[:12]} 的祖先（分支可能已被 rebase 或错位）")

        if base is not None:
            rev = run_git(worktree, "rev-list", "--reverse", f"{base}..HEAD").stdout.decode("utf-8").split()
            commits = []
            for sha in rev:
                subj = git_text(worktree, "log", "-1", "--format=%s", sha)
                commits.append({"sha": sha, "subject": subj})
            report["commits"] = commits
            if not commits and manifest.get("allow_zero_commits") is not True:
                violations.append("分支相对基线没有任何新 commit——禁止把未提交改动当成已完成批次交卷（只读批须显式 allow_zero_commits）")

            changed = sorted(set(git_nul_paths(worktree, "diff", "--name-only", f"{base}..HEAD", "-z")))
            report["changed_files"] = changed
            allowed = manifest["allowed"]
            deny = deny_globs_for(manifest)
            out_files = [p for p in changed if not any(path_matches(p, g) for g in allowed)]
            deny_files = [p for p in changed if any(path_matches(p, g) for g in deny)]
            if out_files:
                violations.append(f"分支提交（{base[:12]}..HEAD）包含白名单外文件：{out_files}")
            if deny_files:
                violations.append(f"分支提交触碰共享热文件/禁触文件（单写者纪律）：{deny_files}")

        raw = run_git(worktree, "status", "--porcelain", "-z", "--untracked-files=all").stdout
        dirty, untracked = _parse_porcelain_z(raw)
        report["dirty_tracked"] = sorted(dirty)
        report["untracked"] = sorted(untracked)
        if dirty:
            violations.append(f"存在未提交的已跟踪文件改动（须在本分支 commit 或说明还原）：{sorted(dirty)}")
        if untracked:
            violations.append(f"存在未跟踪且未 gitignore 的文件（请提交或移入 .tmp_*/evidence/outputs 等忽略目录）：{sorted(untracked)}")
    except GovernanceError as exc:
        violations.append(str(exc))

    report["violations"] = violations
    report["ok"] = not violations
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="boardwise git / swarm 提交与收尾治理闸")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pre-commit", action="store_true", help="pre-commit 钩子检查（staged 白名单 / 一次性 main 令牌）")
    mode.add_argument("--approve-main-commit", action="store_true", help="岳点头后由主代理签发一次性 main 提交令牌")
    mode.add_argument("--closeout", action="store_true", help="任务 worktree 交卷收尾审计（零未提交尾差、全 commit 白名单）")
    ap.add_argument("--note", default="", help="签发令牌时填写岳的批准说明")
    ap.add_argument("--repo", default="", help="目标仓库/worktree 目录（默认当前目录）")
    ap.add_argument("--json-out", default="", help="--closeout 可选写出 JSON 收据路径")
    args = ap.parse_args(argv)

    repo = Path(args.repo).resolve() if args.repo else Path.cwd()
    try:
        if args.pre_commit:
            violations = check_pre_commit(repo)
            if violations:
                print("git governance pre-commit 拒绝：", file=sys.stderr)
                for v in violations:
                    print(f"  ✗ {v}", file=sys.stderr)
                return 1
            scope = "boardwise" if is_boardwise_repo(repo) else "non-boardwise fixture (skip)"
            print(f"git governance pre-commit: ok ({scope})", file=sys.stderr)
            return 0

        if args.approve_main_commit:
            token = issue_main_token(repo, args.note)
            print(json.dumps({"ok": True, "token_file": str(token_path_for(repo)), "head": token["head"], "staged_paths": token["staged_paths"], "ttl_seconds": token["ttl_seconds"]}, ensure_ascii=False, indent=2))
            return 0

        report = closeout_report(repo)
        if args.json_out:
            out = Path(args.json_out)
            if not out.is_absolute():
                out = repo / out
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if not report["ok"]:
            print("closeout 未通过（只能交停止/未验收交接，不能报完成）：", file=sys.stderr)
            for v in report["violations"]:
                print(f"  ✗ {v}", file=sys.stderr)
            return 1
        return 0
    except GovernanceError as exc:
        print(f"git governance 错误：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
