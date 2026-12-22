# doc-drift-1222 验证报告

- 任务：`doc-drift-1222`，分支 `task/doc-drift-1222`，worktree `E:\boardwise\.tmp_wt\doc-drift-1222`，`base_sha=7a7970fec5a8bf116164887214104c87708dea3f`。
- 文件域（仅 allowed 六项）：`AGENTS.md`、`docs/workspace-conventions.md`、`tasks/draw-line.md`、`tasks/shared-platform.md`、`tests/test_doc_drift_1222.py`、`docs/verification/doc-drift-1222/REPORT.md`。

## 一、三处口径偏移的改动前后对照

### 1. `tasks/draw-line.md` 派单优先级

- 改前：「当前缺口与下一小批（按优先级）」与「当前待派队列（按优先级，2026-12-22）」均把 P7 原生回读排在第 1 位（沿用 2026-12-09 旧口径），与同文件 2026-12-22 当前进度、`docs/roadmap.md` §1、`tasks/SCHEDULE.md` 现行主攻冲突。
- 改后：两节第一优先级均改为 **自动首稿追平（068D）**：候选 A `P07_chain` 串联内联 U 形绕行（`bends=3`）与候选 B 归档光耦自动首稿的 SIG 标签框偏离锚点 / VCC 缺电源旗 / 值框贴压本体 REFUSE，按排期二选一先派；第二优先级为候选 1 收口后的 **MCU 权威脚映射只读侦察**（未证可解不改布局引擎、不扩大已停止的 MCU 距离扫描）。保留 068D 普通电路默认画法 → 局部修改 → 反激 19 件、713A 留出集与跨题型逐案批准边界。
- P7 明确写为**未验收历史失败项**（布局视觉 **fail**、native symbol art 未验收）：只在岳逐案专项授权时另立专项批处理，不占默认待派第 1 位，也不得写成已验收；拒因与证据仍指向「当前落点（2026-12-09，P7 未验收）」与 `docs/pits.md` 54–60。
- 同时把 §3 第 5 条旧的「worktree 操作逐次问岳」改为引用 `AGENTS.md` / `docs/workspace-conventions.md` 的已合入及时回收与未合入/删分支批准边界，避免同文件再留冲突句。

### 2. `tasks/shared-platform.md` §5

- 改前：「审查线后续在主仓 `main` 开发（岳 2026-12-12 裁）」，且 `git worktree add/remove/prune` 仍逐次经岳明确批准。
- 改后：审查/绘制子代理与 swarm 默认在派单任务 worktree 的非 `main` 分支开发，按 `.boardwise-task.json` 的 `allowed` 白名单隔离文件域；主仓 `main` 仅限岳逐字点名集成批并走一次性令牌；旧 `E:\boardwise\.tmp_review_line` 只标记废弃，不自动回收；shared 集成、全量测试与真机仍由本文件串行。已合入 `main`（tip 为 `main` 祖先）且 `git status --porcelain` 为空、无未跟踪非忽略文件、无独有未备份证据的 swarm/任务 worktree，由 Integrator 按 `AGENTS.md` / `docs/workspace-conventions.md` 在合入核验与 `mark-merged` 后及时回收；其余 worktree 与删分支按批准边界逐次经岳批准，绝不自动回收他人 worktree。

### 3. `AGENTS.md` 与 `docs/workspace-conventions.md` 的 worktree 双轨规则

- 改前：`git worktree remove/prune` 一律逐次经岳批准、未获批准前原样保留不自动清理（AGENTS「业务线派单」「工作区落点」，workspace-conventions §3、§5.1、流程第 6 步）。
- 改后（两文件同步，双轨）：
  1. **已合入 `main`（tip 为 `main` 祖先）且 `git status --porcelain` 为空、无未跟踪非忽略文件、无独有未备份证据的 swarm/任务 worktree**，由 Integrator 在合入核验与 `mark-merged` 后**及时回收**：先核对独有 ignored 备份（有需要先拷出并 SHA-256 核对），再将目录整体送 Windows 回收站并 `git worktree prune`（或 `git worktree remove`，绝不 `--force` 强删、不用 `rm`）。
  2. **删分支、未合入或含未提交/未跟踪独有内容的 worktree、外部或旧实验 worktree 仍逐次经岳批准，绝不自动回收他人 worktree**；移动或回收站删除其它文件仍逐次经岳批准。
- `AGENTS.md` 既有六节派单表、`boardwise-draw` 两个 skill 路径、红线与开发运行边界原文均保留；`docs/workspace-conventions.md` 的 9 个既有 token（含 `git worktree list --porcelain`）保留。

## 二、保留钉清单核对

- `tasks/draw-line.md` 保留：`boardwise-draw`、`开工前必须加载`、`draw_lightweight_068.md`、`指纹`、`不得把「逐字节不变」写成通过`、`8802d317cfae`、`勘误`、`无必要绕行仍是拒因`、`均只作诊断，不设成新阈值`、`f22507d3d27273da`、`布局视觉 **fail**`、`native symbol art 未验收`、`docs/pits.md` 54–60`、`evidence/doorlock-a2-engineered/native-v2/`、`2026-12-09`、`0 candidates`、`49→47`、`reference-replay`、`泛化`。
- `tasks/shared-platform.md` 保留：`兼容矩阵`、`negative control`、`未覆盖不得写`、`分歧库`、`重复PCB`、`moveVersion: 2`、`toRotation`、`after-proof`、`fake`。
- `docs/workspace-conventions.md` 保留：`evidence/<批号>/`、`outputs/review/<批号>/`、`experiments/<名称>/`、`outputs/experiments/<名称>/`、`.tmp_<批号>/`、`.tmp_pt_<批号>`、`保留 / 归档 / 可回收`、`git worktree list --porcelain`、`tests/test_workspace_conventions.py`。
- `tasks/draw-line.md` 仍链接 `docs/archive/draw-manual-and-index-history-2026-12.md`，未新增任何指向 `evidence/`、`outputs/`、`.tmp` 的 Markdown 链接；`draw-line.md` 行数 128，位于 `[30, 140]` 内；`LOCAL_ARTIFACT_LINK_BASELINE`（draw-line.md 34）与多 md 齐刷循环/现行 handoff-roadmap 字面量棘轮均未增长。
- `tests/test_doc_wave1_pins_cleanup.py` 全部通过（归档链接可解析、BATCH_TOKENS 相关扫描循环未被破坏、五文档行数区间满足）；`tests/test_p7_native_apply_docs.py`、`tests/test_540c_workspace.py`、`tests/test_workspace_conventions.py` 全部通过。

## 三、测试记录（全部经 `tools/swarm_task.py run-tests`，串行）

1. 命令：`E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\doc-drift-1222 --mode quick --timeout-seconds 300 tests/test_doc_drift_1222.py tests/test_workspace_conventions.py tests/test_doc_wave1_pins_cleanup.py tests/test_p7_native_apply_docs.py tests/test_540c_workspace.py`
   - 汇总行：`39 passed in 6.18s`；`$LASTEXITCODE=0`；日志 `.tmp_doc_drift_1222/run1-quick.log`。
2. 命令：`E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\doc-drift-1222 --mode quick --timeout-seconds 300 tests/test_doc_claims.py::test_the_cbb_book_pins_its_negative_controls_and_its_unproven_lead tests/test_doc_claims.py::test_the_boundary_doc_names_the_multi_board_guards_without_hiding_the_gap tests/test_doc_claims.py::test_the_general_sop_and_the_agents_route_still_lead_to_the_draw_skill tests/test_doc_claims.py::test_the_draw_baseline_rule_demotes_the_retired_fingerprint tests/test_doc_claims.py::test_the_draw_baseline_uses_p44_functional_relationships tests/test_doc_claims.py::test_068d_drawing_roadmap_routes_to_measurable_tasks tests/test_doc_claims.py::test_repose_v2_docs_match_the_contract_and_fake_only_boundary tests/test_doc_claims.py::test_release_levels_and_retry_policy_match_the_runner tests/test_doc_claims.py::test_the_subagent_dispatch_rule_keeps_all_six_sections_and_the_incident tests/test_doc_claims.py::test_draw_agent_assets_inventory_is_routed_and_covers_agent_workflow`
   - 汇总行：`10 passed in 0.56s`；`$LASTEXITCODE=0`；日志 `.tmp_doc_drift_1222/run2-docclaims.log`。
3. 命令：`E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\doc-drift-1222 --mode focused --timeout-seconds 600 tests/test_agent_governance.py`
   - 汇总行：`23 passed in 30.31s`；`$LASTEXITCODE=0`；日志 `.tmp_doc_drift_1222/run3-governance.log`。
4. 变异恢复后复跑：`E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\doc-drift-1222 --mode quick --timeout-seconds 300 tests/test_doc_drift_1222.py`
   - 汇总行：`4 passed in 0.10s`；`$LASTEXITCODE=0`；日志 `.tmp_doc_drift_1222/run4-post-restore.log`。

## 四、变异证据（先红后 Copy-Item 还原 + SHA-256）

### M1：恢复 `tasks/shared-platform.md` 旧句 `审查线后续在主仓`

- 变异前 SHA-256：`3389F9634A027AA29D9EE9FB9E86399EE1A041DB646EAB49B8E8CCBAE1832898`
- 命令：`E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\doc-drift-1222 --mode quick --timeout-seconds 300 tests/test_doc_drift_1222.py`
- 红读数：`1 failed, 3 passed in 0.15s`；`$LASTEXITCODE=1`；失败测试 `tests/test_doc_drift_1222.py::test_shared_platform_defaults_to_task_worktrees_not_main`；日志 `.tmp_doc_drift_1222/m1.log`。
- 用 `.tmp_doc_drift_1222/post-edit/shared-platform.md` 以 `Copy-Item` 还原；还原后 SHA-256：`3389F9634A027AA29D9EE9FB9E86399EE1A041DB646EAB49B8E8CCBAE1832898`，与变异前一致。

### M2：把 `tasks/draw-line.md` 当前待派队列第 1 条改为 P7 优先

- 变异前 SHA-256：`E8C4131646DEB24B6831A9373B41FB4F09B405CF45F8A866090B6DCDE74046AC`
- 命令：`E:\boardwise\.venv\Scripts\python.exe tools\swarm_task.py run-tests --repo E:\boardwise\.tmp_wt\doc-drift-1222 --mode quick --timeout-seconds 300 tests/test_doc_drift_1222.py`
- 红读数：`1 failed, 3 passed in 0.13s`；`$LASTEXITCODE=1`；失败测试 `tests/test_doc_drift_1222.py::test_draw_line_priority_starts_with_068d_first_draft_not_p7`；日志 `.tmp_doc_drift_1222/m2.log`。
- 用 `.tmp_doc_drift_1222/post-edit/draw-line.md` 以 `Copy-Item` 还原；还原后 SHA-256：`E8C4131646DEB24B6831A9373B41FB4F09B405CF45F8A866090B6DCDE74046AC`，与变异前一致。

## 五、最终文件行数与 SHA-256

| 文件 | 行数 | 最终 SHA-256 |
|---|---|---|
| `AGENTS.md` | 264 | `2A1AF69CD30484B3DA4ED9D9941FF0AC1B0CA18031171A72FCE3D95A60C76DAB` |
| `docs/workspace-conventions.md` | 97 | `D4BD5DDF449EF0F3151D6E1E82C2C622AD5822800FDDC6D92663911B82EE177D` |
| `tasks/draw-line.md` | 128 | `E8C4131646DEB24B6831A9373B41FB4F09B405CF45F8A866090B6DCDE74046AC` |
| `tasks/shared-platform.md` | 693 | `3389F9634A027AA29D9EE9FB9E86399EE1A041DB646EAB49B8E8CCBAE1832898` |
| `tests/test_doc_drift_1222.py` | 168 | `62CBFDAB079FC2B8AEA1AFB928B875FDB3D642D0A3133BE60BE96D487484F47E` |

（变更前 SHA-256 记录在 `.tmp_doc_drift_1222/pre-sha256.txt`，最终 SHA-256 记录在 `.tmp_doc_drift_1222/post-sha256.txt`。）

## 六、未做项

- 未改 `tasks/TASKMAP.md`、`tasks/SCHEDULE.md`、`docs/roadmap.md`、`docs/handoff.md`、`PROGRESS.md`、`tests/test_doc_claims.py`、`tests/test_agent_governance.py` 等禁触文件。
- 未 push、未合入 `main`、未 checkout 其它分支；未运行 L2 `release` / L3 `full` / 全量 pytest；未碰 bridge/daemon/真机。
- 未执行任何删除命令；变异备份与日志保留在 gitignored `.tmp_doc_drift_1222/`。
