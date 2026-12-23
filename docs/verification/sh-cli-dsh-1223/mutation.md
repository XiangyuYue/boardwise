# sh-cli-dsh-1223 变异验证（M1 / M2）

- 工作树：`E:\boardwise\.tmp_wt\sh-cli-dsh-1223`；分支 `swarm/sh-cli-dsh-1223`；基线 `af45dd83d402fb2462062f01c1da29613d8e5533`
- 备份：`.tmp_mut/sh-cli-dsh-1223/cli.py.bak`（`Copy-Item`，gitignored `.tmp_*`）；还原：`Copy-Item -Force`，未使用 `git checkout/restore`。
- 变异前 `src/boardwise/cli.py` SHA-256：`85D5950773272E44B229229C83DC6072A5CD2F8BE0568783E89434FC1AED8C49`
- 测试命令（均经受控入口，workdir=worktree）：
  `E:\boardwise\.venv\Scripts\python.exe tools/swarm_task.py run-tests --mode focused tests/test_sh1223_cli_dryrun_hunt.py`

## M1 — 去掉 dry-run 成功路径的“跳过写盘”守卫

变异：在 `_cmd_review_finalize` 中把成功分支
`if dry_run:\n        # Same issue computation as the real path above.`
改为
`if False and dry_run:\n        # Same issue computation as the real path above.`
（于是 dry-run 通过校验后继续落入写 report/summary/receipt 的代码）。

- 运行结果：exit 1；汇总行原文：`1 failed, 7 passed in 5.26s`
- 失败用例：`FAILED tests/test_sh1223_cli_dryrun_hunt.py::test_dry_run_ok_is_exit_0_json_and_zero_writes`
- 原始日志：`.tmp_mut/sh-cli-dsh-1223/m1.log`（本地产物）
- 还原后 SHA-256：`85D5950773272E44B229229C83DC6072A5CD2F8BE0568783E89434FC1AED8C49`，与变异前一致（MATCH=True）
- 还原后复跑：exit 0；汇总行原文：`8 passed in 5.24s` / `L1 focused passed  6.03s`

## M2 — 把 `--cache-only` 的预检跳过改回旧条件

变异：在 `_cmd_parts_hunt` 中把
`if not args.offline and not cache_only:\n        problem = _pdf_runtime_problem()`
改回
`if not args.offline:\n        problem = _pdf_runtime_problem()`
（于是 `--cache-only` 仍会跑 pypdf 预检）。

- 运行结果：exit 1；汇总行原文：`2 failed, 6 passed in 10.24s`
- 失败用例：
  - `FAILED tests/test_sh1223_cli_dryrun_hunt.py::test_cache_only_apply_facts_uses_cached_text_without_precheck_or_pypdf`
  - `FAILED tests/test_sh1223_cli_dryrun_hunt.py::test_cache_only_with_only_a_pdf_never_calls_pdf_text`
- 原始日志：`.tmp_mut/sh-cli-dsh-1223/m2.log`（本地产物）
- 还原后 SHA-256：`85D5950773272E44B229229C83DC6072A5CD2F8BE0568783E89434FC1AED8C49`，与变异前一致（MATCH=True）
- 还原后复跑：exit 0；汇总行原文：`8 passed in 5.24s` / `L1 focused passed  6.03s`

## M3（可选，未运行）

DRSH 侧 dryRun 收据抑制守卫由 vitest 的实 Session/实 projection 断言钉住（exit 0 与 exit 1 后均 `session.seq === 0`、`receipts === {}`、无 `sessionRecord`、argv 含 `--dry-run`）。本轮预算内完成必做 M1/M2 与两组红/绿读数，未再对 TS 守卫做独立变异；这是未做项，已向 lead 披露。
