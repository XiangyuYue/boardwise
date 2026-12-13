# B10B — 离线 PCB 单元断点续跑

> 状态：**主代理独立复验通过（2026-12-13）；B11 live 范围可开工**

## ① 前因后果

B10A 已把离线 `checkup --resume RUN_ID` 做成「无 PCB 原理图单元」的垂直切片并 252 项验收；当时对任何
PCB 单元或带 PCB 的输入一律 `resume-pcb-unsupported`（exit 2）。B04 的 partial 只记 PCB 单元的
kind/title/findingCount/boardUuid，不记它审出了什么，所以 PCB 中断后无法既不重跑规则、又把旧行按原顺序
放回报告。本批把 resume 扩展到 PCB 单元：已完成 PCB 只重读几何供 canvas，缓存 entry/findingRows/
ruleErrors 进 partial，恢复时按每单元原文重排 finding_indexes；旧 partial 缺 checkpoint 时具名拒绝，不猜。

## ② 当前树状态

基线 HEAD `d97ba0d735192a29ae1577bf1420ca8605709a41`，混合未提交（B01–B10A 等他人成果原样未动）。
开工前五个文件 SHA-256 与主代理备份逐字一致（cli `ECAD93FB…`、review.py `DE7C2993…`、
pcbreview.py `915BDD60…`、`_pcb_cache.py` `60247BF9…`、`contracts/cli/v1.json` `1A9888C4…`）。
本批因果 hunk：pcbreview 的 resume 分支 + `on_entry`、cli 的 PCB checkpoint/合并重排、缓存 wrapper 的
两个新关键字、resume 帮助文字。

## ③ 文件域与禁触

改：`src/boardwise/cli.py`、`commands/review.py`、`engines/pcbreview.py`、`tests/_pcb_cache.py`、
`tests/test_pcb_review_cache.py`、`tests/test_large_project_resume.py`、`contracts/cli/v1.json`
（官方生成器 `python -m tools.cli_contract --write` 重生成）。新建本任务书与
`evidence/large-project-b10b/REPORT.md`。
未动：`rules/`、其余 tests、fixtures、dsh、connector、B01–B10A 文档；未读真实工程、未连 daemon、
未做任何 git 写、未删除/移动文件。

## ④ 交付物与验收

1. `run_pcb_review(..., on_entry=None, resume_entries=None)`：`on_entry(entry, findings, ruleErrors)`
   只在**本次真的审了**的 PCB 单元完成后触发，默认 None 旧行为；缓存 wrapper 同名同参，两者与
   `on_board`/`profile_out` 一样整体 bypass，且 bypass 不写缓存表。
2. partial 的每个已完成 PCB 单元带 `checkpoint`（schema `boardwise.checkup-pcb-checkpoint/1`、
   boardUuid/title、entry、findingRows、ruleErrors）；`resume_from` 与二次中断的 partial 原样携带；
   旧 partial 无 checkpoint → `resume-pcb-checkpoint-missing`；checkpoint 自述/行数不符 →
   `resume-pcb-checkpoint-unreadable`；都 exit 2 且不写 report、不改旧 partial。
3. `resume_entries`：key 为 BOARD uuid（KiCad 空 uuid 用 `title:` 前缀），命中单元只 `read_board()`，
   跳过 `read_pcb_model`/crossView/rules，复用 entry；未命中单元走原完整路径；单元顺序不变；
   `rules_errored` 合并旧 checkpoint + 新规则错误；残留 entry 具名 `ValueError`，不猜。
4. CLI 按单元顺序把 checkpoint 行与 runner 新行合成一份 PCB findings，按每单元原文重算所有
   `boards[].findings`，再走原来的 canvas 与 base 平移；缺行/越界/重号/跨板归属 →
   `resume-pcb-index-unprovable`（exit 2，不写 report）。canvas 只用本次重读的 geometry 重新生成。
5. 默认无 `--resume` 路径行为不变（full run 无 `source.resume`，PCB 单元带 checkpoint 只是 partial
   的增量字段）；`source.resume` 增 `resumedPcbUnits`，`boardsRunThisRun` 同时列出本次真跑的板与 PCB 文档。
6. scope+PCB 组合回归：初次与 resume 同序显式传 `--board BOARD_A --board BOARD_B`，PCB2 中断后同 scope
   恢复，assert identity.scope/请求顺序、`resumedPcbUnits=PCB1`、findings/pcb_review/scope/canvas 与同样
   显式双板的不中断运行全等、无 scope mismatch（`test_pcb_resume_under_explicit_board_scope`）。

## ⑤ 纪律

未做 git 写、未 `rm`/`unlink`、未 `git restore`；变异用 `cp` 备份 + SHA-256 复原；未改规则/verdict/
输入身份；未删宽旧断言（两条 B10A「PCB 不支持」断言随契约变化改写为新行为和新的具名拒绝）；
未跑全量、未多进程 fanout。

## ⑥ 预算与交卷

主代理派单预算 40 步/30 分钟，本批实际超出（约 80 步）；先完成代码、聚焦套件、两处变异与文档，未扩项。
聚焦套件 `320 passed, 1 skipped in 25.17s`；两处变异先红后复原，文件 SHA-256 与变异前一致。读数原文与
未覆盖项见 `evidence/large-project-b10b/REPORT.md`。
