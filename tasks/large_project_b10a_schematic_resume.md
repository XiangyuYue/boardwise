# B10A — 离线无 PCB 原理图断点续跑（含 B04 命名冲突修复）

> 状态：**主代理独立复验通过（2026-12-13）；B10B 可开工**

## ① 前因后果

B04 已落 progress/partial，B09 性能基线完成。B10 要在「同输入 / 同规则 / 同范围」下跳过已完成单元；本批只封闭
**离线 + 上次 partial 无 PCB 单元 + 当前输入无 PCB** 的垂直切片，PCB 续跑留给 B10B。

同时必须先修一个 B04 引入的缺陷：`cli.py` 里 B04 的 `_checkup_input_identity(file_path)` 与 541 的
`_checkup_input_identity(path, out_dir)` 同名。Python 后定义覆盖前定义，`_checkup_strict_baseline` 的两参调用
会抛 `TypeError`，strict 输入哈希整条链失效。

## ② 当前树状态

基线 HEAD `d97ba0d735192a29ae1577bf1420ca8605709a41`，混合未提交。开工前四个文件 SHA256 与主代理备份逐字一致：

| 文件 | 开工 SHA256（= 备份） |
|---|---|
| `src/boardwise/cli.py` | `68DB0EE7AFD6425A8EB17E3360FE2FFCBCC8EC1186EFD498978A48A99A6EF9AE` |
| `src/boardwise/commands/review.py` | `6B204172889ED277A6F5234B82A7F435B6189DB940F2E22628C4A0C7B3EBE243` |
| `src/boardwise/engines/review.py` | `E49AE213486B41562600EB7767336A1B2031F112B39691C12512B1518D64220F` |
| `contracts/cli/v1.json` | `10A63CFC576F7B6FBB17D59878868DB3FE2D1D0AE1535E2FF92C35594501C496` |

## ③ 文件域

改：`src/boardwise/cli.py`、`src/boardwise/commands/review.py`、`src/boardwise/engines/review.py`、
`contracts/cli/v1.json`（`python -m tools.cli_contract --write` 重生成）。新建：
`tests/test_large_project_resume.py`、本任务书、`evidence/large-project-b10a/REPORT.md`。

未动：pcbreview / rules / 既有 tests / fixtures / dsh / connector / B01–B09 文档；未读真实工程、未连 daemon。

## ④ 交付物与验收

1. **命名修复**：B04 helper 改名 `_checkup_progress_input_identity`；541 两参函数恢复语义。回归：新测试断言两个
   函数的参数个数与返回形状，并真跑两次 `checkup --strict` —— 第一次 exit 3 落 `run.json`，第二次 exit 2
   `reject-use-existing`（冲突存在时这一步会 `TypeError`）。
2. **partial 可验证身份**：新增 `identity`（`boardwise.checkup-resume-identity/1`）——输入完整 SHA256（含 folder
   project 树摘要）、`_checkup_engine_identity()`、library / intent / interconnect 行、显式 scope。每个 schematic
   单元带 `boardUuid`（来自 `set_boards` 的 title→uuid 唯一映射；重复 title 写 `null` 且 resume 拒绝）。旧字段全部
   保留（原 `input` 仍是 path+size+mtime），只增不减。
3. **`checkup --resume RUN_ID`**：仅离线；runId 必须是 32 位小写十六进制，partial 必须存在、`aborted`、无 PCB 单元、
   当前输入无 PCB；scope 必须一致。全部在取输出锁 / 连 daemon / 读模型之前具名 exit 2。resume 重算身份逐项比对，
   输入/规则/库/意图/互联/scope 任一变化拒绝且不读旧 findings；旧 partial 只读不改；新 runId 必然不同。
4. **引擎过滤与合并**：`run_review(..., board_uuids=None)` 默认旧行为；resume 只跑未完成板，CLI 把旧单元 payload
   按原单元顺序 + 稳定 `(severity, ruleId)` 排序合并去重；`source.resume` 记录来源与 `resumedUnits`。
   再次中断的新 partial 同时含复用单元与新完成单元。
5. **对照**：同一输入不中断跑 vs 中断+resume，findings / modules / pcb 缺席 / completion / verdict / exit 相同
   （排除 `source.resume`、`generatedAt`、`timings`、progress 等 volatile），无重复 finding、无漏板。无 `--resume`
   时默认行为不变。
6. 测试：8 个新例覆盖 A 完成后 B 中断→resume 只跑 B、身份/scope 拒绝、二次中断、无 PCB 边界（PCB 单元 + 当前输入
   两半）、在线拒绝且不连 daemon、strict 命名回归；跑任务书点名的聚焦套件。

## ⑤ 纪律

未做任何 git 写；未 `rm`/`unlink`；未 `git restore`；变异用 `cp` 备份 + SHA256 复原；未改规则/verdict/旧 partial
证据；未按 title 猜 uuid；未减少审查；未跑全量。

## ⑥ 预算与交卷

聚焦套件 `252 passed in 17.13s`；三处变异先红后复原，`cli.py` SHA256 与变异前一致。详细读数见
`evidence/large-project-b10a/REPORT.md`。未覆盖：PCB 单元/PCB 输入续跑（B10B）、在线续跑（B11）、跨机器 partial
迁移、旧 B04 partial（无 identity）续跑（明确拒绝）。
