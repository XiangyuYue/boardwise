# B03 — checkup 默认关闭的阶段计时（任务书）

> 状态：**主代理独立复验通过（2026-12-13）；B04 可开工**

## ① 前因后果

大工程 `checkup` 过去只有一个最终 `.lock` 与若干 `ms` 计数（tier ladder 的 attempts、
在线 DRC 的 `elapsedMs`），无法回答「这次运行的时间花在模型 / DRC / 架构 / 规则 / PCB /
canvas / write 的哪一段」。B01（选板接口）与 B02（离线选板）已分别落地并经 400 项集成
验收（`evidence/large-project-b02-final/ACCEPTANCE.md`）；总计划 B03 要求在**不改行为**的
前提下补上阶段观测：默认关闭，开启后 stderr 每阶段一行 JSON，`report.json` 增加可选的
`timing`；未开启时零新输出、默认报告不变。

本批只加观测，不做任何性能优化、不调阶段顺序、不改规则/verdict/模型。

## ② 当前树状态

- HEAD = `d97ba0d735192a29ae1577bf1420ca8605709a41`，工作树为多线混合未提交
  （B01/B02、绘制线、lceda 线的 hunk 均在其中）。
- 本批文件开工前 SHA-256（与主代理备份 `.tmp_large_project/b03/backup/` 逐字节一致）：
  - `src/boardwise/cli.py` = `114411F9237FC7EE42397C8A2E4CBF2475D5547D9AE00A7787EE32725F65BFBD`
  - `src/boardwise/commands/review.py` = `5B45AC67A29F49AF0C67FBE083F813B934C2B0AC62778DA5B586FA36C1424D59`
  - `contracts/cli/v1.json` = `9C859556EFCB5B08BAE718812F3AA2E66E259C253AF6DFAE98F631E589E00548`
- 生成器 `python -m tools.cli_contract` 在开工前即为 check mode 0（工作树里的契约与
  parser 同步）；因此本批重新生成后相对备份的差异**只有** `checkup` 的 help/usage 与
  一个新增 action（`--timings`）。
- 本批因果 hunk：`_CheckupTimings` 类、`_cmd_checkup_run` 内七处 `measure/skip/note`、
  写块前的 `report["timing"] = timings.section()` 与 `emit()`、写块后的 `write` 事件与
  `summary()`；`review.py` 只新增一个 `add_argument`。

## ③ 文件域与禁触

允许修改/新建：

- 改：`src/boardwise/cli.py`、`src/boardwise/commands/review.py`、`contracts/cli/v1.json`
- 建：`tests/test_large_project_timings.py`、`tasks/large_project_b03_checkup_timings.md`、
  `evidence/large-project-b03/REPORT.md`

禁触：`src/boardwise/engines/**`、`src/boardwise/core/**`、既有 tests / fixtures / dsh /
connector、B01–B02 文档与证据目录、任何真实工程。改动他人 hunk 会污染审查线/绘制线的未
提交工作树，且混合树无法用 git 恢复，只能靠逐文件 `cp` 备份。

## ④ 交付物与验收（timing 合同，本批冻结）

**开关**：`checkup --timings`（`store_true`，`default=False`）。未开启：不调用
`perf_counter` 参与的任何输出、report 无 `timing` 键、stdout/stderr/verdict/exit 与开关
前逐字节一致（测试对拍时只剔除 `generatedAt` 与两次运行各自的 `--out` 路径文本）。

**report 合同**（开启时 additive）：

```json
"timing": {
  "schema": "boardwise.checkup-timing/1",
  "version": 1,
  "enabled": true,
  "clock": "perf_counter",
  "totalMs": 230.074,
  "totalScope": "until-report-freeze",
  "stages": {
    "model":        {"status": "ok", "ms": 81.852, "tier": "file", "boards": 1, "components": 17, "nets": 13},
    "drc":          {"status": "skipped", "ms": 0.0, "applicable": false, "reason": "…"},
    "architecture": {"status": "ok", "ms": 4.293, "boards": 1, "slots": 16, "filled": 0},
    "rules":        {"status": "ok", "ms": 32.29, "findings": 2, "rulesErrored": 0},
    "pcb":          {"status": "skipped", "ms": 0.0, "applicable": false, "reason": "…"},
    "canvas":       {"status": "skipped", "ms": 0.0, "applicable": false, "reason": "…"},
    "write":        {"status": "not-recorded", "ms": null, "recorded": false,
                     "eventOnly": true, "reason": "…"}
  }
}
```

- 状态词：`ok` / `skipped` / `error`；`write` 在 report 里是 `not-recorded`（见下）。
- `skipped` 必带 `applicable: false` 与 `reason`，`ms` 固定 0.0 —— 它表达「没跑」，
  不是「0 ms 成功」。
- 阶段失败（架构抛错、规则抛错、PCB 有档无结果、写盘 OSError）记 `error` + `reason`，
  `ms` 为真实非负数。
- `totalMs` 是 **report 冻结前**的墙钟（`totalScope: until-report-freeze`）；七个阶段中
  可记录的 ms 之和 ≤ `totalMs`（测试留 0.05 ms 舍入容差）。
- `write`：`report.json` 就是这一阶段的产物，写出前无法携带自己的写耗时；写出后重写会
  改掉 report 字节与 `run.json`/manifest 的对比基准。因此合同是**事件承载真实耗时、
  report 声明 not-recorded**：stderr 的 `stage: write` 事件给真实 ms 与写入文件数，
  report 不估算、不伪造。默认关闭时不多一次重写。

**stderr 合同**（开启时）：每阶段一行独立 JSON，`schema=boardwise.checkup-timing/1`、
`event=stage`、`stage`、`status`、`ms` 及适用计数，全部 `json.loads` 可解析；结束一行
`event=summary`，带 `totalMs`（report 冻结前）、`wallMs`（命令体真实墙钟）、`writeMs`、
`stagesMs`。未开启：0 行。

**验收**：

1. 默认关：无 `timing` 键、无 timing stderr 行；与开启运行的 report 对拍（只剔除
   `generatedAt`/`timing`/`--out` 路径文本）完全相等，exit/verdict/stdout 相同。
2. 开启：七阶段齐全、逐行可解析、ms 非负、阶段和 ≤ `totalMs`、exit 与关闭时一致。
3. 失败阶段：monkeypatch `generate_architecture` 抛错 → `status=error`（不是 ok），
   report 仍写出、`architecture` 键照旧缺席。
4. 契约：`python -m tools.cli_contract --write` 后相对备份只有 `--timings` 及其
   help/usage 两个 delta path。
5. 变异先红后 `cp` + SHA-256 恢复（≥2 处，本批实际 3 处）。

## ⑤ 纪律红线

- 不优化性能、不改规则/verdict/模型、不重排阶段、不格式化整文件、不删宽断言、
  不 skip/xfail、不读真实工程、不碰 daemon/connector/dsh。
- 不做 git 写（commit/add/checkout/restore）；变异恢复一律 `cp` + SHA-256，禁
  `git restore`；删除一律走回收站，禁 `rm`/`unlink`。
- 测试只跑点名的聚焦集：`tests/test_large_project_timings.py`、
  `tests/test_large_project_board_scope.py`、`tests/test_checkup_cli.py`、
  `tests/test_025d_checkup_report.py`、`tests/test_540c_contracts.py`，不跑全量。

## ⑥ 预算与交卷

- 上限 40 步 / 30 分钟，先到先停；交卷 ≤1500 字。
- 交卷必须带：命令 → 原始汇总行 → 差异；timing 合同摘要；七阶段实测读数；默认对拍
  结论；三处变异的 PRE/MUT/POST SHA；未覆盖项。
- 若 `write` 无法被诚实记录，交停止交接，不静默降级、不连续续跑。
