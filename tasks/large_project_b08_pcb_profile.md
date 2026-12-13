# B08 — PCB 阶段内部只读性能分解（先测量，不优化）

状态：**主代理独立复验通过**（插入点、契约、测试、变异、两档实测齐备；逻辑时钟消除负载抖动）。证据
`evidence/large-project-b08/{PROFILE.md,profile.json}`。

## ① 前因后果

B07 的最终基线（`evidence/large-project-b07/BASELINE.md` §4–5）把 14 板档的 wall
9.12 s 中的 **7.84 s（85.9%）** 记在 `checkup` 的 `pcb` 阶段，而 `model` 只有 1.8%：
「单解析复用」即使压到 1 次也买不到秒级收益，总计划因此把 B08 从「复用解析」改成
**PCB 阶段内部热点拆解**。B07 §6 已把入口定位到 `pcbreview.run_pcb_review` 的单元循环
（当时在 `pcbreview.py:1633+`），并明确要求「同类的只读计时、不新增决策」。

本批回答的是「7.84 s 花在哪」，不是「怎么变快」。任何规则、verdict、CLI 参数、
阶段口径都不改；B03 的七阶段与 B04 的 observer 原样保留。

## ② 当前树状态

- HEAD `d97ba0d735192a29ae1577bf1420ca8605709a41`，工作树**混合未提交**（B01–B07
  与他线改动在场）。开工前三份备份与本批改动前 SHA-256 逐字核对通过：
  - `cli.py` `30E59F16…CCFD`
  - `engines/pcbreview.py` `E1C63DF2…AC3FE`
  - `tools/perf_large_project.py` `2F23811A…08ECB`
- 本地备份在 `.tmp_large_project/b08/backup/`（cp，未用 git restore）。
- 真实工程未读、未碰 daemon；测量全部在 `.tmp_large_project/b08/` 的合成归档上。

## ③ 文件域与禁触

修改（仅此三份生产/工具文件）：

| 文件 | 改动 |
|---|---|
| `src/boardwise/engines/pcbreview.py` | `run_pcb_review(..., profile_out=None)`；逐单元/逐规则只读计时；`section.profile` 仅在显式传入时出现 |
| `src/boardwise/cli.py` | `_run_pcb_runner(..., profile_out=None)`；两处调用点仅在 `--timings` 打开时传 `pcb_profile` |
| `tools/perf_large_project.py` | `report.pcb_review.profile` 保留为 `report.pcbProfile`；`--profile-out` 写/合并 profile.json，不碰 B07 baseline |

新建：`tests/test_large_project_pcb_profile.py`、本任务书、
`evidence/large-project-b08/{PROFILE.md,profile.json}`。

经主代理补充授权，另**同步**（不新造载体）：
`tests/_pcb_cache.py` 增加 `profile_out` 形参 + bypass + 原样转发；
`tests/test_pcb_review_cache.py` 增加一条负例（显式 profile_out 不得命中整文件缓存）。

未碰：其他 `src/`/`tests/`/`fixtures`/`contracts/`/`dsh-plugin/`/`connector/`、
B01–B07 文档与证据、真实工程。没有规则增删、verdict 改动、CLI 参数改动、第二套 runner。

## ④ 交付物与验收（全部实测）

1. **默认路径形状不变**：`profile_out=None` 时不读时钟、不加键；profiled 调用的
   section 去掉 `profile` 后与默认调用逐键相等，findings 形状相同
   （`test_default_call_has_no_profile_and_profiling_changes_nothing_else`）。
2. **逐板 / 逐规则可读**：每板 `readBoardMs/readPcbModelMs/crossViewMs/rulesMs/totalMs`
   与 `rules[{id,ms,status}]`；四段和 ≤ `totalMs` + 0.05 ms；35 条规则按列表顺序全命名。
3. **异常 vs 未运行**：规则抛错 → `status=error` 且保留实测 ms、id 进 `rules_errored`；
   `not-run` 的 `ms=None`（永不伪造 0），单元中途抛出时该板条目仍带 `not-run` 规则
   （`test_a_unit_that_never_reaches_the_rules_leaves_them_not_run`）。
4. **CLI on/off**：默认无 `report.timing`、无 `pcb_review.profile`；`--timings` 时
   `report.pcb_review.profile` 出现且 board 数一致，exit/verdict/findings/boards 不变；
   B03 的 `pcb.ms` 口径不变（≥ Σ 单元 `totalMs`）。
5. **缓存兼容**：profiled 调用 bypass 整文件缓存、`profile_out` 按 identity 转发；
   `--timings` 下经缓存包装仍跑真实 runner。
6. **测试**：命令
   `pytest tests/test_large_project_pcb_profile.py tests/test_large_project_timings.py tests/test_large_project_board_scope.py tests/test_large_project_progress.py tests/test_pcb_review_cache.py tests/test_126a_pcb_review_plumbing.py tests/test_126b_pcb_distance_rules.py -q -n 6 --dist loadfile --basetemp=.tmp_pt_b08_profile`
   → **104 passed, 1 skipped**（第二轮；首轮 103 passed 后 B03 的 `pcb<140ms`
   在 6 worker 负载下出现过一次 191 ms 抖动，单跑该用例即绿，判为负载噪声）。
7. **因果变异（先红后 cp 恢复，SHA 均回 `915BDD60…2EBA0`）**：
   - 变异 1「默认也加 profile」→ default 形状用例红（`profile` 不该存在）。
   - 变异 2「readBoardMs 归 0」→ 逐板分解用例红（`0.0 > 0`）。
   - 变异 3「慢规则漏记」→ 慢规则用例红（`ok` 变 `not-run`）。
8. **重测**：`tools/perf_large_project.py run --tier {three,fourteen} --work .tmp_large_project/b08/work --profile-out evidence/large-project-b08/profile.json`
   → 两档 `measured`、exit 1（合成板真实结论），worker wall 2.44 s / 8.17 s，
   `pcb` 1.68 s / 7.30 s；分解见 `PROFILE.md`。

## ⑤ 纪律与红线

不优化、不改规则/verdict/CLI 参数、不新增第二套 runner、不删宽断言、不伪造 0 ms、
不多进程 fanout、不跑全量；变异用 `cp` 备份并逐个 SHA-256 还原，未用 `git restore`；
未 `rm`/`unlink`；未读真实工程；未写 git。

## ⑥ 预算与交卷

子代理 40 步/30 分钟线内完成；读数为本机单次测量（非统计分布），只用于定位，
不作为发布性能结论。交卷内容：分解读数、热点排序、测试与变异证据、B09 最小下一步。
