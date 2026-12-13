# B02C 任务书：显式 board scope 在 completion 重算后的持久化

> 日期：2026-12-13　批次：B02C（大工程 checkup，B02B 缺口修复）　状态：**主代理独立复验通过；范围重算持久化缺口关闭**
> 上游：`tasks/large_project_b01_scope_contract.md` §C3/§C4（只引用不改）；
> `tasks/large_project_b02b_offline_board_scope.md`（B02B 成果与缺口）；
> 总计划 `tasks/large_project_checkup_plan.md`（只引用不改）。

## ① 前因后果

B02B 已实现离线 `checkup --file ... --board UUID`，但主代理实测发现：首次 report 的
`completion.verdictWhy` 有一条「显式板级范围」理由，调用 `cli._apply_warning_triage(report, [])`
后该理由变为 `[]`，`summary.conclusion` 的范围文案也一起消失。真实探针在
`.tmp_large_project/b02b/lead/regate`：`BEFORE_SCOPE_CLAUSES` 一条、`AFTER` 空。

根因是两条处理路径：首次运行在 `_cmd_checkup_run` 末尾手工改 `completion` 与
`summary.conclusion`；而 `_apply_warning_triage` / `_apply_needs_datasheet` 经由
`_completion_from_report` + `_review_conclusion` 重建，二者都不读 `report.scope`。B01 §C4 要求
显式范围永远 `incomplete` / 非整工程，这个状态必须在 triage、need-datasheet、finalize 等重算后
不丢。

## ② 当前树状态

- HEAD = `d97ba0d735192a29ae1577bf1420ca8605709a41`；工作树为混合未提交（他人多线 hunk 原样保留）。
- B02B 四文件备份在 `.tmp_large_project/b02c/backup/`：`cli.py` 47C10B3C…、`engines/checkup.py`
  E2776E3A…、`engines/pcbreview.py` 133CEA0F…、测试 2C81B26A…。
- 本批只改两处自有 hunk：`src/boardwise/cli.py`（新增
  `_apply_explicit_scope_completion` / `_conclusion_scope_gates`；`_completion_from_report`
  与首次运行共用前者；三个 `_review_conclusion` 调用点共用后者）与
  `tests/test_large_project_board_scope.py`（re-gate 用例 + `_stream` 生成器修正）。
- 本批完成后 SHA：`cli.py` `075EB8AF60637D7664326E89E64BC4C84AA36ADF89CF2E1192BEEAC4B7011803`；
  测试 `9E99934DD93C63C7854BE3A2B1E03A38A625A78BE062DD95F56A574A291E9ED5`。
- `core/netlist.py` 未改（B02A `7A003BA4…`）；`commands/review.py`、`engines/**`、`core/**`、
  `tests/_pcb_cache.py` 均未改。

## ③ 文件域与禁触

允许修改/新建（实际）：

- `src/boardwise/cli.py`
- `tests/test_large_project_board_scope.py`
- `tasks/large_project_b02c_scope_regate.md`、`evidence/large-project-b02c/REPORT.md`

禁触（未碰）：`src/boardwise/commands/review.py`、`src/boardwise/engines/**`、`src/boardwise/core/**`、
`tests/_pcb_cache.py`、其他测试/fixtures/contracts/dsh-plugin/connector、B01/B02A/B02B 文档、
真实工程、daemon。零 git 写、零 `rm`/`unlink`、零 worktree、零全量 pytest。

## ④ 交付物与验收

1. **单一派生路径**：`_apply_explicit_scope_completion(completion, scope)` 读取
   `report["scope"]`，负责 `projectComplete=false`、`verdict=incomplete`、`verdictWhy` 恰好一条范围
   理由；`_completion_from_report` 和 `_cmd_checkup_run` 都调用它。`_conclusion_scope_gates` 从
   `completion.explicitScopeClause`（结构化字段，非 prose）取结论句，三个 `_review_conclusion`
   调用点（首次、triage、need-datasheet）共用；`review finalize` 走 `_apply_warning_triage`，因此同样
   覆盖。
2. **语义**：显式 scope 始终 `projectComplete=false`、`verdict=incomplete`；重复 re-gate 不追加重复
   理由；无 ERROR `summary.exitCode=3`，有 ERROR 仍 1；`conclusion` 保留
   「显式板级范围（所选范围，非整工程）」；`scope.complete` 只表示请求单元完整，不抬 verdict。
3. **默认兼容**：无 scope 的报告不新增 `scope` / `explicitScope` / `explicitScopeClause` 键，
   `completion`、`conclusion`、`exitCode` 在 re-gate 前后不变。
4. **测试**：新增 4 条，实际调用 `_apply_warning_triage` 与 `_apply_needs_datasheet`；覆盖
   `scope.complete=true/false`、ERROR 优先、两次重算幂等、默认 re-gate negative control。修正
   `_stream(pcbs=())` 的 `pcbs or default` 假象：只有 `None` 用默认两块 PCB，显式空元组即无 PCB；
   既有断言未删宽，按真实前提复跑通过。
5. **变异**（先红 → `cp` 恢复 → 核 SHA）：
   - M1 `_completion_from_report` 不调用 scope helper：3 failed（3 条 re-gate 用例）。
   - M2 `_conclusion_scope_gates` 返回 `{}`：3 failed、1 passed（re-gate 结论句断言红）。
   - 两处恢复后 `cli.py` SHA 均为 `075EB8AF…`。

## ⑤ 纪律与红线

零 git 写；恢复只用 `cp`（禁 `git restore`）；不删文件、不 `rm`/`unlink`；不跑全量；pytest 只用
`.venv/Scripts/python.exe -m pytest <点名> -q -n 6 --dist loadfile --basetemp=.tmp_pt_b02c_*`；
不 skip/xfail、不删宽断言、不调参凑过；不新增第二套 completion/verdict；不改 INFO/规则语义；
不碰真实工程、daemon、其他线文件。

## ⑥ 预算与交卷

实际约 25 分钟、50 步内。命令 → 原始汇总 → 差异、变异与恢复 SHA、默认 negative control、未覆盖项
见 `evidence/large-project-b02c/REPORT.md`。未覆盖：真实 14 板工程、`triage`/`need-datasheet`
命令级 sidecar 合并、`review finalize` 端到端、真实规则 ERROR fixture（ERROR 优先用摘要注入输入验证）、
markdown 文案断言；全量按任务书未跑。
