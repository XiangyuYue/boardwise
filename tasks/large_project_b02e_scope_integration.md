# B02E — 离线 board scope 的最后测试与 CLI 合同集成

状态：**主代理最终集成验收通过（工作树，未提交）**。HEAD=`d97ba0d735192a29ae1577bf1420ca8605709a41`。

## ① 前因后果

B02D 补齐了 `checkup --file ... --board UUID` 的多数负例，并修掉“无归属页被折进某块板”的缺陷；
主代理复核生产 `cli.py` diff 后认为合理。B02E 不再改功能，只闭合 B02D 遗留的两项：

1. **C6.9 缺口**：B01 §C6.9 要求“读到的网名不能证实归属时不得下结论”，但 scope 测试只覆盖了
   `crossBoardNets` 的 `merged:false`（E0），**没有一条直接把 unproven 网 → `UNKNOWN` 的断言**。
   `merged:false` 只是“没有并网”，不是“规则已经拒绝下结论”，两者不能互相冒充。
2. **合同缺口**：`checkup` 新增的 `--board` 未登记进 `contracts/cli/v1.json`，主代理实跑
   `tests/test_540c_contracts.py` 得到 4 failed / 39 passed，四处红全部指向同一件事。

## ② 当前树状态

混合未提交（含他人未提交改动，本批不碰）。本批开始时实测 SHA-256：

| 文件 | 本批前 |
|---|---|
| `tests/test_large_project_board_scope.py` | `94CE92BD9501B3CE65D83ED4A6C085CAEE1A826324A793BB6C623DBB854A9C5F` |
| `contracts/cli/v1.json` | `FFFCF54FEDB5754943A9F669261B3B7A7BAA9490760E111FB3EE50534D28E4E4` |
| `src/boardwise/cli.py`（不在本批改） | `114411F9237FC7EE42397C8A2E4CBF2475D5547D9AE00A7787EE32725F65BFBD` |
| `src/boardwise/core/netlist.py`（禁改） | `7A003BA4C5A9585DD9CB5B08B1F8E58AFAA08375969E79B54917AB4A74A133DB` |

本批结束时：scope 测试 `8D94984D…E9423230`、合同 `9C859556…E00548`；生产两文件 SHA 未变。

## ③ 文件域与禁触

只允许：`tests/test_large_project_board_scope.py`、`contracts/cli/v1.json`；新建
`tasks/large_project_b02e_scope_integration.md`、`evidence/large-project-b02e/REPORT.md`。

禁触：任何 `src/`、其他测试/fixtures、`dsh-plugin/`、`connector/`、B01–B02D 文档与 `PROGRESS.md`、
`tasks/TASKMAP.md`；真实工程、daemon、git 写、`rm`/`unlink`、全量 pytest。合同不得手工编辑——
只用官方生成器 `python -m tools.cli_contract --write`，并逐段核对不得冲掉他人 hunk。

## ④ 交付物与验收

1. `tests/test_large_project_board_scope.py` 新增
   `test_an_unproven_net_stays_unknown_under_the_scope`：合成两块板（U1 带 4 个 `P<端口><n>`
   引脚 + `PG10-NRST`；U1 的 `NRST_NET` 标 unproven `("pa","pb")`，U2 不标），
   - 走 `cli._board_scope_model` + `NrstClosure._rows`：断言 `outcome.state == "UNKNOWN"`、
     `severity == "INFO"`（既非 WARN 也非 ERROR），message 指名 `NRST_NET` 与 `(pa, pb)`，
     `missing_fact` 含 “agreement by name is not a verified connection”；
   - 对照（同一块板去掉 `unproven_nets`）：同一规则给出 `VIOLATION`/`WARN`，证明 UNKNOWN 的
     成因是 unproven 通道而不是“复位脚只有单成员”；
   - 走 CLI（`--board board-a`）：报告里 `arch-nrst-closure` 恰一行、`board == "Board A"`、
     `severity == "INFO"`，`model.boards == ["Board A"]`，findings 中不含 U2，`exit=3`。
2. 合同用官方生成器重建，相对备份仅 2 个 hunk：checkup `help`/usage 重排（插入
   `[--board UUID]` 与 `--board` 帮助段）与 `actions` 内新增 `--board` 条目；无其他差异。
3. 变异：去掉 unproven → 新用例先红；合同移除 `--board` action → `test_540c_contracts.py`
   4 failed/39 passed 先红；均 `cp` 恢复并核对 SHA。

## ⑤ 纪律与红线

不改生产、不删宽断言、不 skip/xfail、不手工伪造合同、不冲掉他人 contract hunk、不跑全量、
不做任何 git 写（含 `git restore`/`checkout`）。恢复一律 `cp` + SHA-256 复核。不碰真实工程与 daemon。

## ⑥ 预算与交卷

上限 25 步 / 20 分钟。实测命令、原始汇总与差异见
[`evidence/large-project-b02e/REPORT.md`](../evidence/large-project-b02e/REPORT.md)。
