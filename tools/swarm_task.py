#!/usr/bin/env python3
"""蜂群任务账本、跨进程命名互斥锁与任务测试入口（纯标准库）。

为什么放主仓 ``.boardwise_swarm/`` 而不是用户目录或各自 worktree 目录（实测依据）：
- DSH 的 ``pwsh`` 子进程带受限令牌，写不了 ``E:\\`` 根新目录或 ``C:\\Users\\<user>\\.boardwise``
  （实测 WinError 5），但能写会话工作区内部；且全机所有任务 worktree 都能解析到同一个
  ``git rev-parse --git-common-dir``，其所在目录即主仓根目录。
- 因此账本、账本锁、命名资源锁、pytest 全机并发槽目录统一落在
  ``<主仓根>/.boardwise_swarm/``（已 gitignore；pytest ``testpaths=['tests']`` 不会收集）。
  这样任何 worktree 里的任何进程锁的都是**同一个物理文件**，跨进程互斥不会因 worktree 隔离而分裂。

命令（均由主代理 / Integrator 或 worker 按需调用）：
- ``claim``：原子认领任务——校验 task_id、非 main 分支、文件白名单不与其它存活任务重叠；
  建 worktree（或 ``--no-worktree`` 接管已存在 worktree）、写 ``.boardwise-task.json``、入账。
- ``heartbeat``：更新任务心跳（默认租约 3600 秒；过期任务自动转 ``stale`` 释放文件域占用）。
- ``closeout``：调用 ``check_git_governance.closeout_report`` 做机器收尾；``ok=True`` 才把账本状态改为
  ``ready_for_integration`` 并刷新心跳，否则记 ``changes_requested`` 且退出码 1。
- ``mark-merged`` / ``release``：Integrator 合并完成后或主代理显式释放任务占用（不删 worktree/分支）。
- ``list``：列出账本任务状态。
- ``lock-run``：在命名互斥锁内运行命令（``bridge-real`` 要求任务 ``allow_bridge=true``；``l3-full`` 要求 ``L3`` 权限）。
- ``run-tests``：按任务 ``allow_levels`` 跑 ``release_check.py`` 对应级别，强制设置共享 ``BOARDWISE_TEST_SLOT_DIR``、
  移除分裂槽位的 ``BOARDWISE_HOME``、设置 worktree 本地 gitignored ``.tmp_swarm_tmp`` 临时目录与 ``src`` 导入路径。
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager, nullcontext
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

if __package__:
    from . import check_git_governance as gov
else:
    import check_git_governance as gov

SWARM_DIR_NAME = ".boardwise_swarm"
SLOT_DIR_ENV = "BOARDWISE_TEST_SLOT_DIR"
DEFAULT_LEASE_SECONDS = 3600
DEFAULT_ALLOW_LEVELS = ["L0", "L1"]

#: 与 tools/release_check.py 的 LEVELS 保持一致（用纯字面量避免导入第三方依赖，钩子环境也能跑）。
MODE_TO_LEVEL = {"quick": "L0", "focused": "L1", "retry-failed": "L1", "release": "L2", "full": "L3"}

_TASK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_LOCK_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")


class SwarmError(Exception):
    pass


class LockTimeout(SwarmError):
    pass


@contextmanager
def file_lock(path: Path, timeout: float = 30.0):
    """跨进程文件锁（Windows msvcrt 字节锁 / POSIX flock）；进程退出或崩溃锁自动释放。

    只用 open 创建/覆盖写锁文件，从不 unlink；锁超时抛 ``LockTimeout``。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(path, "a+b")
    if os.path.getsize(path) == 0:
        f.seek(0)
        f.write(b"\0")
        f.flush()
    deadline = time.monotonic() + max(0.0, timeout)
    locked = False
    try:
        while True:
            try:
                if os.name == "nt":
                    import msvcrt

                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise LockTimeout(f"互斥锁等待超时（{timeout}s）：{path}")
                time.sleep(0.05)
        yield f
    finally:
        try:
            if locked:
                if os.name == "nt":
                    import msvcrt

                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        finally:
            f.close()


def _atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp.{os.getpid()}.json")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def swarm_home(repo: Path) -> Path:
    env = os.environ.get("BOARDWISE_SWARM_HOME")
    if env:
        return Path(env).resolve()
    return gov.main_repo_root(repo) / SWARM_DIR_NAME


def slot_dir_for(repo: Path) -> Path:
    return swarm_home(repo) / "slots"


def _ledger_path(repo: Path) -> Path:
    return swarm_home(repo) / "ledger.json"


def _load_ledger_unlocked(repo: Path) -> dict:
    p = _ledger_path(repo)
    if not p.is_file():
        return {"version": 1, "tasks": {}}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        raise SwarmError(f"蜂群账本损坏（{p}）：{exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("tasks"), dict):
        raise SwarmError(f"蜂群账本格式非法：{p}")
    data.setdefault("version", 1)
    return data


def _save_ledger_unlocked(repo: Path, data: dict) -> None:
    _atomic_write_json(_ledger_path(repo), data)


def _expire_stale(data: dict, now: float) -> list[str]:
    expired = []
    for tid, t in data["tasks"].items():
        if t.get("status") == "active":
            lease = float(t.get("lease_seconds", DEFAULT_LEASE_SECONDS))
            hb = float(t.get("heartbeat_at", 0))
            if now - hb > lease:
                t["status"] = "stale"
                t["stale_at"] = now
                t["updated_at"] = now
                expired.append(tid)
    return expired


def _validate_claim_fields(task_id: str, branch: str, allowed: list[str], worktree: Path, repo: Path) -> None:
    if not _TASK_ID_RE.match(task_id):
        raise SwarmError(f"task_id 非法（只允许字母数字开头、含 . _ -，≤64 字符）：{task_id!r}")
    if not branch or branch == "main" or not re.match(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,120}$", branch) or ".." in branch:
        raise SwarmError(f"任务分支名非法或不得为 main：{branch!r}")
    if not allowed or any(not isinstance(g, str) or not g.strip() or ".." in g.replace("\\", "/").split("/") for g in allowed):
        raise SwarmError("allowed 白名单不能为空，且不得包含 .. 路径段")
    main_root = gov.main_repo_root(repo).resolve()
    if worktree.resolve() == main_root:
        raise SwarmError("任务 worktree 不能等于主仓主工作树目录")
    if worktree.resolve().is_relative_to(main_root):
        rel_first = worktree.resolve().relative_to(main_root).parts[0]
        if not (rel_first.startswith(".tmp") or rel_first in (".wt", ".worktrees")):
            raise SwarmError(
                f"仓库内的任务 worktree 必须放在已 gitignore 且 pytest 不收集的点目录（如 {main_root / '.tmp_wt' / task_id}），当前为 {worktree}"
            )


def _touch_heartbeat(repo: Path, task_id: str) -> None:
    try:
        with file_lock(swarm_home(repo) / "ledger.lock", timeout=10.0):
            data = _load_ledger_unlocked(repo)
            t = data["tasks"].get(task_id)
            if t and t.get("status") in ("active", "changes_requested"):
                now = time.time()
                t["heartbeat_at"] = now
                t["updated_at"] = now
                _save_ledger_unlocked(repo, data)
    except (SwarmError, LockTimeout, OSError):
        # 心跳是防死锁辅助，不该把刚跑完测试的结果搅成失败；claim/closeout 本身严格。
        pass


def cmd_claim(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    allowed = list(args.allowed or [])
    if args.spec:
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
        task_id = spec["task_id"]
        branch = spec["branch"]
        allowed = spec["allowed"]
        worktree = Path(spec["worktree"]).resolve()
        base_ref = spec.get("base", args.base)
        owner = spec.get("owner", args.owner or os.environ.get("DSH_SESSION_ID", "agent"))
        lease = int(spec.get("lease_seconds", args.lease_seconds))
        levels = list(spec.get("allow_levels", args.allow_levels.split(",")))
        allow_bridge = bool(spec.get("allow_bridge", args.allow_bridge))
        integrator = bool(spec.get("integrator", args.integrator))
        deny = list(spec.get("deny", args.deny or []))
        no_worktree = bool(spec.get("no_worktree", args.no_worktree))
        reuse_branch = bool(spec.get("reuse_branch", args.reuse_branch))
    else:
        task_id = args.task_id
        branch = args.branch
        worktree = Path(args.worktree).resolve() if args.worktree else (gov.main_repo_root(repo) / ".tmp_wt" / task_id).resolve()
        base_ref = args.base
        owner = args.owner or os.environ.get("DSH_SESSION_ID", "agent")
        lease = int(args.lease_seconds)
        levels = [s.strip() for s in args.allow_levels.split(",") if s.strip()]
        allow_bridge = bool(args.allow_bridge)
        integrator = bool(args.integrator)
        deny = list(args.deny or [])
        no_worktree = bool(args.no_worktree)
        reuse_branch = bool(args.reuse_branch)

    try:
        _validate_claim_fields(task_id, branch, allowed, worktree, repo)
        if any(lv not in ("L0", "L1", "L2", "L3") for lv in levels):
            raise SwarmError(f"allow_levels 非法：{levels}")
        if lease <= 0:
            raise SwarmError("lease_seconds 必须为正数")
    except SwarmError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2

    base_sha = gov.git_text(repo, "rev-parse", f"{base_ref}^{{commit}}")
    home = swarm_home(repo)
    home.mkdir(parents=True, exist_ok=True)

    try:
        with file_lock(home / "ledger.lock", timeout=30.0):
            data = _load_ledger_unlocked(repo)
            expired = _expire_stale(data, time.time())
            now = time.time()

            existing = data["tasks"].get(task_id)
            if existing and existing.get("status") in ("active", "changes_requested"):
                same = (
                    existing.get("branch") == branch
                    and Path(existing["worktree"]).resolve() == worktree
                    and list(existing.get("allowed", [])) == allowed
                )
                if not same:
                    print(json.dumps({"ok": False, "error": f"task_id {task_id} 已被另一组参数占用（owner={existing.get('owner')}, branch={existing.get('branch')}）"}, ensure_ascii=False))
                    return 1
                existing["heartbeat_at"] = now
                existing["updated_at"] = now
                _save_ledger_unlocked(repo, data)
                print(json.dumps({"ok": True, "idempotent": True, "task_id": task_id, "worktree": str(worktree), "branch": branch, "base_sha": existing.get("base_sha"), "expired_others": expired}, ensure_ascii=False, indent=2))
                return 0

            # 冲突检查：与其它 active 任务的文件域 / 分支 / worktree 重叠一律拒绝在开工前。
            for tid, t in data["tasks"].items():
                if tid == task_id or t.get("status") != "active":
                    continue
                if t.get("branch") == branch:
                    print(json.dumps({"ok": False, "error": f"分支 {branch} 正被活跃任务 {tid} 使用"}, ensure_ascii=False))
                    return 1
                if Path(t["worktree"]).resolve() == worktree:
                    print(json.dumps({"ok": False, "error": f"worktree {worktree} 正被活跃任务 {tid} 使用"}, ensure_ascii=False))
                    return 1
                ov, pair = gov.scopes_overlap(allowed, list(t.get("allowed", [])))
                if ov:
                    print(json.dumps({"ok": False, "error": f"文件域与活跃任务 {tid}（{t.get('branch')}）重叠：{pair}；请等其合入、串行排队或拆分互不重叠的文件域"}, ensure_ascii=False))
                    return 1

            if not no_worktree:
                if worktree.exists() and any(worktree.iterdir()):
                    print(json.dumps({"ok": False, "error": f"worktree 目录已存在且非空：{worktree}（不覆盖；可确认后加 --no-worktree 接管）"}, ensure_ascii=False))
                    return 1
                cmd = ["git", "worktree", "add"]
                if reuse_branch:
                    cmd += [str(worktree), branch]
                else:
                    cmd += ["-b", branch, str(worktree), base_sha]
                r = subprocess.run(cmd, cwd=str(repo), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
                if r.returncode != 0:
                    print(json.dumps({"ok": False, "error": f"git worktree add 失败：{r.stderr.strip()}"}, ensure_ascii=False))
                    return 1
            else:
                if not worktree.is_dir():
                    print(json.dumps({"ok": False, "error": f"--no-worktree 指定的目录不存在：{worktree}"}, ensure_ascii=False))
                    return 1

            manifest = {
                "task_id": task_id,
                "owner": owner,
                "worktree": str(worktree.resolve()),
                "branch": branch,
                "base_sha": base_sha,
                "allowed": allowed,
                "deny": deny,
                "integrator": integrator,
                "allow_levels": levels,
                "allow_bridge": allow_bridge,
                "lease_seconds": lease,
                "test_python": str(Path(sys.executable).resolve()),
                "created_at": now,
                "heartbeat_at": now,
            }
            _atomic_write_json(worktree / gov.TASK_MANIFEST, manifest)

            data["tasks"][task_id] = {
                **manifest,
                "status": "active",
                "updated_at": now,
                "closeout": None,
                "merge_sha": None,
            }
            _save_ledger_unlocked(repo, data)
            print(json.dumps({"ok": True, "idempotent": False, "task_id": task_id, "worktree": str(worktree), "branch": branch, "base_sha": base_sha, "manifest": manifest, "expired_others": expired}, ensure_ascii=False, indent=2))
            return 0
    except (SwarmError, LockTimeout, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2


def cmd_heartbeat(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    try:
        with file_lock(swarm_home(repo) / "ledger.lock", timeout=15.0):
            data = _load_ledger_unlocked(repo)
            t = data["tasks"].get(args.task_id)
            if not t:
                print(json.dumps({"ok": False, "error": f"账本中无此任务：{args.task_id}"}, ensure_ascii=False))
                return 1
            now = time.time()
            t["heartbeat_at"] = now
            t["updated_at"] = now
            _save_ledger_unlocked(repo, data)
        print(json.dumps({"ok": True, "task_id": args.task_id, "heartbeat_at": now}, ensure_ascii=False))
        return 0
    except (SwarmError, LockTimeout, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2


def cmd_closeout(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    manifest = gov.load_manifest(repo)
    if manifest is None:
        print(json.dumps({"ok": False, "violations": [f"缺少 {gov.TASK_MANIFEST}"]}, ensure_ascii=False))
        return 1
    report = gov.closeout_report(repo)
    try:
        with file_lock(swarm_home(repo) / "ledger.lock", timeout=15.0):
            data = _load_ledger_unlocked(repo)
            t = data["tasks"].get(manifest["task_id"])
            if t is not None:
                now = time.time()
                t["heartbeat_at"] = now
                t["updated_at"] = now
                t["closeout"] = {
                    "ok": report["ok"],
                    "time": now,
                    "head_sha": report["head_sha"],
                    "commits": report["commits"],
                    "changed_files": report["changed_files"],
                    "violations": report["violations"],
                }
                t["status"] = "ready_for_integration" if report["ok"] else "changes_requested"
                _save_ledger_unlocked(repo, data)
    except (SwarmError, LockTimeout, OSError) as exc:
        report["violations"].append(f"账本写回失败：{exc}")
        report["ok"] = False

    if args.json_out:
        out = Path(args.json_out)
        if not out.is_absolute():
            out = repo / out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["ok"]:
        print("closeout 未通过（只能交停止/未验收交接）：", file=sys.stderr)
        for v in report["violations"]:
            print(f"  ✗ {v}", file=sys.stderr)
        return 1
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    try:
        with file_lock(swarm_home(repo) / "ledger.lock", timeout=15.0):
            data = _load_ledger_unlocked(repo)
            expired = _expire_stale(data, time.time())
            if expired:
                _save_ledger_unlocked(repo, data)
        tasks = list(data["tasks"].values())
        if args.task_id:
            tasks = [t for t in tasks if t["task_id"] == args.task_id]
        if args.active_only:
            tasks = [t for t in tasks if t.get("status") == "active"]
        print(json.dumps({"ok": True, "tasks": tasks, "expired_now": expired}, ensure_ascii=False, indent=2))
        return 0
    except (SwarmError, LockTimeout, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2


def cmd_status_update(args: argparse.Namespace) -> int:
    """mark-merged / release 共用的账本状态更新（不动 worktree、不删分支）。"""
    repo = Path(args.repo).resolve()
    try:
        with file_lock(swarm_home(repo) / "ledger.lock", timeout=15.0):
            data = _load_ledger_unlocked(repo)
            t = data["tasks"].get(args.task_id)
            if not t:
                print(json.dumps({"ok": False, "error": f"账本中无此任务：{args.task_id}"}, ensure_ascii=False))
                return 1
            now = time.time()
            t["status"] = args._new_status
            t["updated_at"] = now
            if args._new_status == "merged":
                t["merge_sha"] = args.merge_sha
            _save_ledger_unlocked(repo, data)
        out = {"ok": True, "task_id": args.task_id, "status": args._new_status}
        if args._new_status == "merged":
            out["cleanup_note"] = "worktree 目录与分支保留未删；worktree remove / prune / 删分支仍需岳逐次批准后回收。"
        print(json.dumps(out, ensure_ascii=False))
        return 0
    except (SwarmError, LockTimeout, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2


def _authorize_named_lock(repo: Path, name: str) -> None:
    manifest = gov.load_manifest(repo)
    if manifest is None:
        return  # 无主清单（如 Integrator 手工维护环境）：仍受命名互斥锁串行保护
    if name == "bridge-real" and manifest.get("allow_bridge") is not True:
        raise SwarmError(
            f"任务 {manifest.get('task_id')} 未声明 allow_bridge=true，禁止占用 bridge-real 真机锁。"
            "真机/bridge 写操作须任务书逐字点名 test/test2 并经岳授权。"
        )
    if name == "l3-full" and "L3" not in list(manifest.get("allow_levels", ["L0", "L1"])):
        raise SwarmError(f"任务 {manifest.get('task_id')} 的 allow_levels 不含 L3，禁止占用全量测试锁或跑 L3")


def cmd_lock_run(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    if not _LOCK_NAME_RE.match(args.name):
        print(json.dumps({"ok": False, "error": f"锁名非法：{args.name!r}"}, ensure_ascii=False))
        return 2
    cmd = list(args.command)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        print(json.dumps({"ok": False, "error": "lock-run 需要在 -- 后给出要执行的命令"}, ensure_ascii=False))
        return 2
    try:
        _authorize_named_lock(repo, args.name)
    except SwarmError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    lock_path = swarm_home(repo) / "locks" / f"{args.name}.lock"
    try:
        with file_lock(lock_path, timeout=float(args.timeout_seconds)):
            print(f"[swarm lock] 已持有 {args.name} 锁（pid={os.getpid()}）：{' '.join(cmd[:4])}", flush=True)
            r = subprocess.run(cmd, cwd=str(repo), timeout=float(args.command_timeout_seconds))
            return r.returncode
    except LockTimeout as exc:
        print(f"[swarm lock] {exc}", file=sys.stderr)
        return 3
    except subprocess.TimeoutExpired:
        print(f"[swarm lock] 被保护命令超时（{args.command_timeout_seconds}s）已终止：{' '.join(cmd[:4])}", file=sys.stderr)
        return 124


def ensure_chmod_on_path(env: dict[str, str]) -> dict[str, str]:
    """Windows 下 release_check 预检要求 PATH 有 chmod：若缺失，从 git 安装目录推导 usr/bin 补入。

    实测背景（2026-12-22）：DSH 默认 shell 的 PATH 只有 Git 的 cmd/ 而没 Git 的 usr/bin，
    release_check 预检因此拒绝启动 pytest。补入的是真实存在 chmod.exe 的目录，不伪造命令。
    """
    if os.name != "nt" or shutil.which("chmod", path=env.get("PATH")):
        return env
    git_exe = shutil.which("git", path=env.get("PATH"))
    candidates: list[Path] = []
    if git_exe:
        gdir = Path(git_exe).resolve().parent
        candidates.extend([gdir.parent / "usr" / "bin", gdir / "usr" / "bin"])
    # 兜底常见安装位置（仅在存在 chmod.exe 时采用）
    for c in candidates:
        if (c / "chmod.exe").is_file():
            env["PATH"] = str(c) + os.pathsep + env.get("PATH", "")
            break
    return env


def cmd_run_tests(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    level = MODE_TO_LEVEL[args.mode]
    manifest = gov.load_manifest(repo)
    levels = list(manifest.get("allow_levels", ["L0", "L1"])) if manifest is not None else ["L0", "L1", "L2"]
    if level not in levels:
        print(
            f"测试级别受限：当前任务 allow_levels={levels}，不允许直接跑 {level}（{args.mode}）。"
            "L2 release / L3 full 由 Integrator 在集成阶段按授权执行；聚焦开发用 quick / focused / retry-failed。",
            file=sys.stderr,
        )
        return 2
    if args.mode == "retry-failed" and not args.previous:
        print("retry-failed 必须指定 --previous <上一轮 id>", file=sys.stderr)
        return 2

    test_python = manifest.get("test_python") if manifest and manifest.get("test_python") else sys.executable
    env = os.environ.copy()
    # 移除会把 pytest 全机槽按 worktree 拆散的 BOARDWISE_HOME；显式指定所有 worktree 共享的主仓槽目录。
    env.pop("BOARDWISE_HOME", None)
    env[SLOT_DIR_ENV] = str(slot_dir_for(repo))
    env["BOARDWISE_NO_AUTO_DAEMON"] = "1"
    src = str(repo / "src")
    env["PYTHONPATH"] = src + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    tmp_dir = repo / ".tmp_swarm_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    env["TEMP"] = env["TMP"] = str(tmp_dir)
    ensure_chmod_on_path(env)

    cmd = [test_python, "-B", "-X", "utf8", str(repo / "tools" / "release_check.py"), args.mode]
    if args.mode == "full" and args.approve_repeat:
        cmd += ["--approve-repeat", args.approve_repeat]
    if args.mode == "retry-failed":
        cmd.append(args.previous)
    cmd.extend(args.targets)

    task_id = manifest.get("task_id") if manifest else None
    lock_ctx = file_lock(swarm_home(repo) / "locks" / "l3-full.lock", timeout=float(args.timeout_seconds)) if args.mode == "full" else nullcontext()

    rc = 1
    try:
        with lock_ctx:
            r = subprocess.run(cmd, cwd=str(repo), env=env, timeout=float(args.timeout_seconds))
            rc = r.returncode
    except subprocess.TimeoutExpired:
        print(f"测试命令超时（{args.timeout_seconds}s）：{' '.join(cmd[:8])}", file=sys.stderr)
        rc = 124
    except LockTimeout as exc:
        print(str(exc), file=sys.stderr)
        rc = 3
    finally:
        if task_id:
            _touch_heartbeat(repo, task_id)
    return rc


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="boardwise 蜂群任务账本、互斥锁与受控测试入口")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("claim", help="认领任务并建/接管任务 worktree")
    p.add_argument("--repo", default=os.getcwd())
    p.add_argument("--spec", default="", help="JSON 任务规格文件（字段同参数）")
    p.add_argument("--task-id", default="")
    p.add_argument("--branch", default="")
    p.add_argument("--worktree", default="")
    p.add_argument("--base", default="origin/main")
    p.add_argument("--allowed", nargs="*", default=None)
    p.add_argument("--deny", nargs="*", default=None)
    p.add_argument("--owner", default="")
    p.add_argument("--lease-seconds", type=int, default=DEFAULT_LEASE_SECONDS)
    p.add_argument("--allow-levels", default="L0,L1", help="逗号分隔，如 L0,L1（默认）；L2/L3 仅 Integrator 或授权任务")
    p.add_argument("--allow-bridge", action="store_true")
    p.add_argument("--integrator", action="store_true")
    p.add_argument("--no-worktree", action="store_true", help="不执行 git worktree add，只登记并写任务清单到已存在 worktree")
    p.add_argument("--reuse-branch", action="store_true", help="worktree add 时复用已存在分支（不新建分支名）")
    p.set_defaults(func=cmd_claim)

    p = sub.add_parser("heartbeat", help="刷新任务租约心跳")
    p.add_argument("--task-id", required=True)
    p.add_argument("--repo", default=os.getcwd())
    p.set_defaults(func=cmd_heartbeat)

    p = sub.add_parser("closeout", help="执行机器收尾审计并更新账本 ready_for_integration")
    p.add_argument("--repo", default=os.getcwd())
    p.add_argument("--json-out", default="")
    p.set_defaults(func=cmd_closeout)

    p = sub.add_parser("list", help="列出账本任务")
    p.add_argument("--repo", default=os.getcwd())
    p.add_argument("--task-id", default="")
    p.add_argument("--active-only", action="store_true")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("mark-merged", help="Integrator 合入 main 后释放文件域占用（不删 worktree/分支）")
    p.add_argument("--task-id", required=True)
    p.add_argument("--merge-sha", required=True)
    p.add_argument("--repo", default=os.getcwd())
    p.set_defaults(func=cmd_status_update, _new_status="merged")

    p = sub.add_parser("release", help="主代理释放未继续的任务占用（不删 worktree/分支）")
    p.add_argument("--task-id", required=True)
    p.add_argument("--repo", default=os.getcwd())
    p.set_defaults(func=cmd_status_update, _new_status="released")

    p = sub.add_parser("lock-run", help="在命名跨进程互斥锁内运行命令")
    p.add_argument("--name", required=True, help="如 bridge-real（真机写）、l3-full（全量）、integration（合并）")
    p.add_argument("--repo", default=os.getcwd())
    p.add_argument("--timeout-seconds", type=float, default=600.0, help="等锁超时秒数")
    p.add_argument("--command-timeout-seconds", type=float, default=1800.0, help="被保护命令执行超时秒数")
    p.add_argument("command", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_lock_run)

    p = sub.add_parser("run-tests", help="按任务允许级别经 release_check.py 运行受控测试")
    p.add_argument("--repo", default=os.getcwd())
    p.add_argument("--mode", choices=list(MODE_TO_LEVEL), required=True)
    p.add_argument("--previous", default="", help="retry-failed 的上一轮 id")
    p.add_argument("--approve-repeat", default="", help="full 模式的 release_check 批准参数（仍需岳逐次批准）")
    p.add_argument("--timeout-seconds", type=float, default=1800.0)
    p.add_argument("targets", nargs="*", help="tests 下明确文件或 nodeid")
    p.set_defaults(func=cmd_run_tests)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
