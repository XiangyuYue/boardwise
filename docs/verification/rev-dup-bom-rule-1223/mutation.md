# rev-dup-bom-rule-1223 红读数与变异验证

所有命令均以任务 worktree `E:\boardwise\.tmp_wt\rev-dup-bom-rule-1223` 为
workdir，测试入口为
`E:\boardwise\.venv\Scripts\python.exe tools/swarm_task.py run-tests --mode focused <单文件>`。

## 1. 实现前红读数

- 新测试 `tests/test_rev1223_dup_bom_rule.py`（实现前，旧规则一律 ERROR）：
  `15 failed, 13 passed in 0.52s`；
  失败包含 `test_all_explicitly_unmounted_is_info[...]`（5 组）、
  `test_mixed_unmounted_is_warn[...]`（5 组）、矛盾、空串、跨页、端到端
  `[A-mixed]` 与 `[B-all-no]`（期望 WARN/INFO，实际 ERROR）。
- 经 lead 授权改写的 `tests/test_sh1223_dup_flags.py`（实现前）：
  `1 failed, 6 passed in 2.95s`；
  失败断言 `assert ['ERROR'] == ['WARN']`（混合副本仍走旧 ERROR）。
- 经 lead 授权改写的 `tests/test_sh1223_add_into_bom.py`（在旧规则下）：
  `1 failed, 8 passed in 0.61s`；同一旧 ERROR 对新三档不相容。

## 2. 备份与哈希

- 生产文件：`src/boardwise/rules/connectivity.py`
- 备份：`.tmp_mut/connectivity.orig.py`（本地 ignored，不提交）
- 备份命令：`Copy-Item src/boardwise/rules/connectivity.py .tmp_mut/connectivity.orig.py -Force`
- 实现完成后基线 SHA-256（与备份一致）：
  `E65A9F8F96696AD91154E4EA7CA7B7EB860A9EBF707DA81ED1D08702537284CB`
- 每次恢复只用
  `Copy-Item -Force .tmp_mut/connectivity.orig.py src/boardwise/rules/connectivity.py`，
  未用 `git checkout --` / `restore` / `reset`。

## 3. M1：全部明确不贴 → INFO 分支恒假

变异 hunk：

```diff
-        if unmounted == total:
+        if False and unmounted == total:
```

- 变异后文件 SHA-256：
  `DBF6621055E5D6A028C894C3B9F77134A4C4C03B63C1E32547C6C59D7965DA32`
- M1 下运行新测试，汇总行：
  `7 failed, 21 passed in 0.32s`
  （`L1 focused failed  1.01s`）。
- 失败项：`test_all_explicitly_unmounted_is_info[first0..4]`（5 组）、
  `test_cross_page_duplicate_uses_the_same_three_tiers`、
  `test_real_parser_flags_reach_check_and_run_review[B-all-no]`。
  端到端失败断言为 `assert ['WARN'] == ['INFO']`：全不贴被错误降入混合或走
  旧 ERROR 的负向路径被钉住。
- 恢复：`Copy-Item -Force` 后规则文件与备份 SHA-256 均为
  `E65A9F8F96696AD91154E4EA7CA7B7EB860A9EBF707DA81ED1D08702537284CB`（相等）。
- 恢复后复跑新测试：
  `28 passed in 0.19s`（`L1 focused passed  0.88s`）。

## 4. M2：把空串错误加入显式否定集合

变异 hunk（`_flag_negative` 内）：

```diff
-        isinstance(value, str) and value.strip().casefold() in {"no", "false"}
+        isinstance(value, str) and value.strip().casefold() in {"no", "false", ""}
```

- 变异后文件 SHA-256：
  `F74220CF72467D259D3BDD2F1C8A4E1C3B17163699F3DA0FAF0DC085B99FBE68`
- M2 下运行新测试，汇总行：
  `3 failed, 25 passed in 0.36s`
  （`L1 focused failed  1.18s`）。
- 失败项：`test_mixed_unmounted_is_warn[first3-second3]`（`""` + `"no"`）、
  `test_all_fitted_unknown_or_conflicting_is_error[first5-second5]`（两个 `""`）、
  `test_empty_string_is_not_an_explicit_negative`；
  断言原文 `assert 'INFO' == 'WARN'`，证明空串被错当不贴会把档位错误抬成 INFO。
- 恢复：`Copy-Item -Force` 后规则文件与备份 SHA-256 均为
  `E65A9F8F96696AD91154E4EA7CA7B7EB860A9EBF707DA81ED1D08702537284CB`（相等）。
- 恢复后复跑新测试：
  `28 passed in 0.34s`（`L1 focused passed  1.22s`）。

## 5. 最终读数组

- `tests/test_rev1223_dup_bom_rule.py`：`28 passed in 0.19s`（恢复后另跑
  `28 passed in 0.34s`）。
- 指定回归（一次 run-tests 只传一个文件，均 green）：
  - `tests/test_040_page_scope.py`：`21 passed in 2.96s`
  - `tests/test_040b_boards.py`：`18 passed in 10.07s`
  - `tests/test_105_b4b_designator_membership.py`：`33 passed in 23.18s`
  - `tests/test_107_dup_net_unproven.py`：`16 passed in 15.17s`
  - `tests/test_553_cross_board_designators.py`：`7 passed in 1.04s`
  - `tests/test_facts_rules.py`：`26 passed in 0.22s`
  - `tests/test_large_project_duplicate_designators.py`：`13 passed in 0.21s`
  - `tests/test_038u2_document_tombstones.py`：`32 passed in 1.09s`
  - `tests/test_sh1223_dup_flags.py`：`7 passed in 4.21s`
  - `tests/test_sh1223_add_into_bom.py`：`9 passed in 0.48s`
  - `tests/test_owner_rules.py`：`16 passed in 10.63s`
- 额外只读邻域：
  - `tests/test_552_multi_unit_designators.py`：`17 passed in 2.55s`
    （552 多单元 `merged_units` 不进重号规则，negative control）。
