# base-dsh-dispatch-1222 — review finalize 静态派发断言基线修复

## 任务与结论

- 任务：`base-dsh-1222`；worktree：`E:\boardwise\.tmp_wt\base-dsh-1222`；分支：`task/base-dsh-1222`；`base_sha=7a7970fec5a8bf116164887214104c87708dea3f`。
- 结论：**真实运行时分发正确，无生产代码 bug**。失败的只是旧测试的 `cli.py` 文本截窗断言：`--strict-resistors` 守卫被插入后，正则先命中守卫条件，400 字符窗口不再覆盖真正的 finalize 分支 handler 调用。已把断言改为基于 `ast` 的分支结构/可达性断言，仅改 `tests/test_dsh_plugin_sync.py`。
- 生产源码未保留任何修改；变异验证后 `src/boardwise/cli.py` 已用备份还原，SHA-256 与原值一致，`git diff --exit-code -- src/boardwise/cli.py` 退出码 0。

## 一、根因诊断

### 真实代码与运行路径（`src/boardwise/cli.py`，base `7a7970f`）

- `src/boardwise/cli.py:1365` 定义 `def _cmd_review(args: argparse.Namespace) -> int:`。
- `src/boardwise/cli.py:1368-1373`：

```python
    strict_resistors = getattr(args, "strict_resistors", False)
    if strict_resistors and (
        safety or getattr(args, "file", None) == "finalize" or getattr(args, "live", False)
    ):
        print("--strict-resistors 仅适用于离线文件审查", file=sys.stderr)
        return 2
```

- `src/boardwise/cli.py:1378-1382`：

```python
    if getattr(args, "file", None) == "finalize":
        if safety:
            print(f"{safety}: 不可与 finalize 混用", file=sys.stderr)
            return 2
        return _cmd_review_finalize(args)
```

- `_cmd_review_finalize` 定义在 `src/boardwise/cli.py:2003`；对 `src/**/*.py` 的 `_cmd_review_finalize` 检索只有两处：定义（2003）与调用（1382）。handler 仍是预期 handler。
- `--strict-resistors` 由 `src/boardwise/commands/review.py:64-70` 注册，help 明确写 "Offline review only"。

### 运行时合同核对

- 普通 `review finalize`（`strict_resistors` 为假，`args.file == "finalize"`）：不被 1369 的守卫拦截，进入 1378 的 finalize 分支；无 safety 时在 1382 调用 `_cmd_review_finalize(args)`。正确。
- `review finalize --strict-resistors`：1369 条件为真，打印错误并返回 2。这是既有合同：`tests/test_068q2f_strict.py:69-71` 明确断言 `cli.main(["review", "finalize", "--strict-resistors"]) == 2`，该用例实测通过（见下）。不是被错误吞掉。
- `review finalize --live` / 其它旧 review 标志：仍先到达 `_cmd_review_finalize`（1382）；handler 在 `src/boardwise/cli.py:2104-2121` 因混合旧标志返回 2（`test_537d_finalize_cli.py` 的 `test_finalize_refuses_old_review_flags` 覆盖）。`finalize --safety-*` 在 1379-1381 按既有合同拒绝为 2。
- 因此普通、带 `--live`、带 `--strict-resistors` 的输入都走到应有结果；没有 handler 被移走或普通 finalize 被守卫误吞的生产 bug。

### 哪次提交插入守卫、窗口为何失效

- `git log -S '--strict-resistors' -- src/boardwise/cli.py` 唯一命中：`ee633d60abe73f02b129e6c05b2e6d730105f3ba`（2026-12-17 17:33:02 +0800，`feat: integrate review, drawing, and validation updates`）。
- `git blame -L 1365,1384 -- src/boardwise/cli.py` 显示 1366-1373、1379-1381 均来自 `ee633d60`；1382 的 `return _cmd_review_finalize(args)` 来自 `0f638dea`（537D2a2 接入）。
- `git log -L 1365,1384:src/boardwise/cli.py` 的 diff 显示 `ee633d6` 在 `_cmd_review` 最前面加入 strict 守卫与新 `if safety` 拒绝，同时保留了 finalize 的 handler 调用。
- 旧测试先在 `cli.py` 全文用 `REVIEW_FINALIZE_DISPATCH` 找 `getattr(args,"file",None) == "finalize"`，再截 `[match.start():match.start()+400]`。插入守卫后该正则**第一次命中发生在 1370 行的守卫条件内部**（offset 58917，行 1370 列 19），而真正的 `_cmd_review_finalize(` 在 1382 行（offset 59550），距匹配起点 **633 字符**；400 字符窗口终止于 1376 行，因此必然看不到 handler。
- 对照 `ee633d6^` 的 `cli.py`：同一正则首次命中在 1288 行、就在真正 dispatcher 的 `if getattr(args,"file",None)=="finalize":` 上，距 handler 仅 58 字符，旧窗口当时能绿。即这不是运行时分发回归，而是字符串窗口测试随代码文本增长/新增同型条件而失效。

## 二、AST 断言机制（`tests/test_dsh_plugin_sync.py`）

只改 `test_review_finalize_subcommand_is_wrapped_and_still_dispatched` 函数内部；模块级 `REVIEW_FINALIZE_*` 常量未动，其他测试未动（`import ast` 放在函数内部，避免改文件头）。保留 `REVIEW_FINALIZE_ARGV` 的 `review-finalize.ts` 断言与 `REVIEW_FINALIZE_DISPATCH` 文本存在断言（`_dispatch_is_pinned()` 仍依赖该常量，保持兼容）。

新断言：

1. `ast.parse` `cli.py`，定位 `_cmd_review` 函数。
2. 在该函数 AST 中找恰好一个 `If`：其 test 中包含 `args.file == "finalize"` 或 `getattr(args, "file", None) == "finalize"` 的 Compare，且 test 本身不提及 `strict_resistors`（避开 1369 的守卫条件）。要求该 `If` 是 `_cmd_review.body` 的直接顶层语句，不能被嵌套到别的分支里。
3. 扫描 finalize `If` 之前的顶层语句：若存在无条件 `return`/`raise` 直接失败；若早退 `If` 的 test 提及 `strict_resistors`，则要求它的 test 在语法上是 `strict_resistors` 的合取必要条（Name、`getattr(args,"strict_resistors",...)` 或 `and` 中包含该条件），否则失败。并要求确实存在这种 strict 早退守卫，防断言空转。
4. 按语句顺序扫描 finalize `If` 的 `body`：跳过嵌套 `If`（其内部的调用不是普通 finalize 路径），遇到顶层 `Return`/`Raise` 时，只有它自身包含对 handler 的 `ast.Call` 才通过（当前正是 `return _cmd_review_finalize(args)`）；否则记录失败原因并停止。这样 handler 被改名（M1）、移到分支外（M2）、放到无条件 `return` 之后不可达位置（M3）都会红，纯文本字符串再多也不行。

Handler 名从原常量 `REVIEW_FINALIZE_HANDLER` 去掉尾部 `(` 得到，保留原语义。失败消息以 `AST: ...` 开头，明确指出是哪个分支/哪个不可达位置没有调用 `_cmd_review_finalize()`。

## 三、变异验证（≥2，实测）

备份与基线哈希（变异前执行）：

```text
Copy-Item src/boardwise/cli.py .tmp_base_dsh_1222/cli.py.orig -Force
orig_sha=CD322EBDEB95546E7B6791EDCB1F9AC757B5548F29887FD8332EDB488A789882
backup_sha=CD322EBDEB95546E7B6791EDCB1F9AC757B5548F29887FD8332EDB488A789882
```

每次变异的测试命令（`workdir=E:\boardwise\.tmp_wt\base-dsh-1222`）：

```text
E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\base-dsh-1222 --mode quick tests/test_dsh_plugin_sync.py::test_review_finalize_subcommand_is_wrapped_and_still_dispatched
```

变异由本地 gitignored 辅助脚本 `.tmp_base_dsh_1222/mutate_cli.py` 执行（只做二进制/文本精确替换并按 UTF-8 写回）。

### M1（handler 改名）

- 改法：把 finalize 分支 1382 行的 `return _cmd_review_finalize(args)` 改为 `return _cmd_review_finalize_MOVED(args)`。
- 实测 `$LASTEXITCODE=1`（RED），关键输出原文：

```text
E       AssertionError: AST: the `args.file == "finalize"` branch of _cmd_review does not reachably call _cmd_review_finalize() — an unconditional return at line 1382 precedes any call to _cmd_review_finalize(); the handler was renamed, removed, moved outside the branch, or bypassed by an earlier return/raise
FAILED tests/test_dsh_plugin_sync.py::test_review_finalize_subcommand_is_wrapped_and_still_dispatched
1 failed in 4.60s
L0 quick failed  5.61s  E:\boardwise\.tmp_wt\base-dsh-1222\.tmp_release_checks\v0.6.8\quick-f6f3350560\result.json
```

### M2（handler 移到 finalize 分支外，源码仍有同名字符串）

- 改法：把 finalize `If` 分支内的 `return _cmd_review_finalize(args)` 移到相邻 `else:` 分支体，原 finalize 分支改为 `return 2`；全文件仍含 `_cmd_review_finalize(args)` 字样（实测 `M2_STILL_CONTAINS_CALL_TEXT=True`）。
- 实测 `$LASTEXITCODE=1`（RED），关键输出原文：

```text
E       AssertionError: AST: the `args.file == "finalize"` branch of _cmd_review does not reachably call _cmd_review_finalize() — an unconditional return at line 1382 precedes any call to _cmd_review_finalize(); the handler was renamed, removed, moved outside the branch, or bypassed by an earlier return/raise
FAILED tests/test_dsh_plugin_sync.py::test_review_finalize_subcommand_is_wrapped_and_still_dispatched
1 failed in 4.57s
L0 quick failed  5.58s  E:\boardwise\.tmp_wt\base-dsh-1222\.tmp_release_checks\v0.6.8\quick-4d6c8156ef\result.json
```

### M3（handler 仍在分支内但位于无条件 return 之后不可达）

- 改法：finalize 分支先写 `return 2`，随后保留同缩进的 `return _cmd_review_finalize(args)`；全文件仍含调用字样（实测 `M3_STILL_CONTAINS_CALL_TEXT=True`）。
- 实测 `$LASTEXITCODE=1`（RED），关键输出原文：

```text
E       AssertionError: AST: the `args.file == "finalize"` branch of _cmd_review does not reachably call _cmd_review_finalize() — an unconditional return at line 1382 precedes any call to _cmd_review_finalize(); the handler was renamed, removed, moved outside the branch, or bypassed by an earlier return/raise
FAILED tests/test_dsh_plugin_sync.py::test_review_finalize_subcommand_is_wrapped_and_still_dispatched
1 failed in 4.59s
L0 quick failed  5.57s  E:\boardwise\.tmp_wt\base-dsh-1222\.tmp_release_checks\v0.6.8\quick-2dbf1040fe\result.json
```

### 还原证明

每次变异后均在 `finally` 中执行 `Copy-Item .tmp_base_dsh_1222/cli.py.orig src/boardwise/cli.py -Force`；三次均输出：

```text
RESTORED_SHA=CD322EBDEB95546E7B6791EDCB1F9AC757B5548F29887FD8332EDB488A789882
GIT_DIFF_EXIT=0
```

最终再次复核（交卷前）：`src/boardwise/cli.py` 的 SHA-256 为 `CD322EBDEB95546E7B6791EDCB1F9AC757B5548F29887FD8332EDB488A789882`（与备份一致），`git diff --exit-code -- src/boardwise/cli.py` 退出码 0。最终 `git status --porcelain` 仅包含本批白名单文件（测试与报告），提交后为空。

## 四、必跑测试实测

所有测试均通过 `swarm_task.py run-tests`，`workdir=E:\boardwise\.tmp_wt\base-dsh-1222`。

1. 全文件 focused：

```text
E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\base-dsh-1222 --mode focused --timeout-seconds 600 tests/test_dsh_plugin_sync.py
.......                                                                  [100%]
7 passed in 9.66s
L1 focused passed  10.38s  E:\boardwise\.tmp_wt\base-dsh-1222\.tmp_release_checks\v0.6.8\focused-0fd3396da0\result.json
$LASTEXITCODE=0
```

2. 相邻 review finalize CLI 参数解析/离线校验文件（quick；优先 `test_537d_finalize_cli.py`）：

```text
E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\base-dsh-1222 --mode quick tests/test_537d_finalize_cli.py
........................................................................ [ 93%]
.....                                                                    [100%]
77 passed in 2.61s
L0 quick passed  3.22s  E:\boardwise\.tmp_wt\base-dsh-1222\.tmp_release_checks\v0.6.8\quick-7de8c79a38\result.json
$LASTEXITCODE=0
```

3. 补充 strict 合同回归（确认 `review finalize --strict-resistors` 返回 2 是现有合同）：

```text
E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\base-dsh-1222 --mode quick tests/test_068q2f_strict.py::test_strict_rejects_non_review_routes_before_loading_anything
1 passed in 0.19s
L0 quick passed  0.76s  E:\boardwise\.tmp_wt\base-dsh-1222\.tmp_release_checks\v0.6.8\quick-febbc5e39a\result.json
$LASTEXITCODE=0
```

4. 变绿后的单测 quick（修改断言后的首次确认）：

```text
E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\base-dsh-1222 --mode quick tests/test_dsh_plugin_sync.py::test_review_finalize_subcommand_is_wrapped_and_still_dispatched
1 passed in 4.51s
L0 quick passed  5.05s  E:\boardwise\.tmp_wt\base-dsh-1222\.tmp_release_checks\v0.6.8\quick-ae36f11d20\result.json
$LASTEXITCODE=0
```

证据日志保存在本地 gitignored 目录 `.tmp_base_dsh_1222/`（`M1.log`、`M2.log`、`M3.log`、`focused_dsh_plugin_sync.log`、`quick_finalize_cli.log`、`quick_strict_route.log`、`cli.py.orig`、`mutate_cli.py`、`offset_probe.py`、`pre_probe.py`）。

## 五、改动文件

- `tests/test_dsh_plugin_sync.py`：仅改 `test_review_finalize_subcommand_is_wrapped_and_still_dispatched` 的派发断言为 AST 分支可达性断言；保留 plugin argv 断言与既有 `REVIEW_FINALIZE_*` 常量兼容。
- `docs/verification/base-dsh-dispatch-1222/REPORT.md`：本报告（新建）。
- 未改 `src/**`、`dsh-plugin/**`、`tests/fixtures/**`、`tools/**`、`AGENTS.md` 或任何其它测试。未使用 `git checkout --` / `git restore` / `git reset` 还原；仅使用备份 `Copy-Item` 还原 `cli.py`。
