# lceda_cli_transport —— 官方 CLI 封闭 subprocess runner 接线

状态：**接线完成 / 聚焦绿 / 正常标签宿主真机验收通过（Low 标签宿主按设计失败）**
日期：2026-12-07（接线段 + Medium 宿主验收段）；HEAD `0364dbec`

## 缺口

`src/boardwise/cli.py` 的 `_LCEDA_CLI_RUNNER = None` 使 `lceda status` 恒
`CLI_NOT_READY`（exit 3），即便安装元数据可读；而 adapter 侧已有
`_argv`/`_PROBE_COMMANDS` 白名单与 JSON 闸，缺的只是可注入的封闭进程传输。

## 本批落地

- `src/boardwise/lceda_cli.py`：新增 `subprocess_runner`（bytes 捕获 + UTF-8 decode、
  显式超时、Windows 仅对子 PID `taskkill /T /F`、POSIX 会话组清理、超时保留字节）；
  envelope 闸统一读同一份 capture 的 UTF-8 解码。
- `src/boardwise/cli.py`：`_LCEDA_CLI_RUNNER` 默认绑定该 runner；显式 None 保留
  `CLI_NOT_READY` 退路。
- `src/boardwise/commands/assembly.py`：仅更新 lceda 帮助中的过期 runner 描述。
- `tests/test_lceda_cli_transport.py`（新，14 用例）；`tests/test_lceda_cli_surface.py`
  更新默认 runner 旧钉。

## 验证

- 先红 8 failed / 6 passed → 后绿 transport 14、surface+adapter+transport 135、
  `test_540_cli_shared` 9 passed。
- 变异 3 处（空输出拒绝、超时清理、默认绑定）均按预期红，SHA 还原复核。

## 真机

- **第一段（Low 宿主，`E:\boardwise` 树内 exe）**：exit 3、`runtimeVerified=false`、
  doctor/session-list `REQUEST_TIMEOUT`、stdout 仍 2 B `\r\n`。根因已查明是宿主完整性级别
  （树带 Low 强制标签），**不是 runner/flags 问题**（`evidence/lceda-cli-console-recon/REPORT.md`）。
- **第二段（同一未发布 exe `A020C4C8…2713D` 复制到正常标签目录、PowerShell 直启）**：
  `status` exit 0 / `runtimeVerified=true`（doctor `connected=true` / `versionMatch=true`）；
  `preflight` 在 `test V4` 的 `b6fbe5be75b71b39` 页 `coverage.complete=true`；
  `drc schematic` exit 0、`state=failed`、payload 为 **26 条原生 warn**。见
  `evidence/lceda-cli-transport/MEDIUM-ACCEPTANCE.md`。
- **真实 DSH（2026-12-07 后续验收）**：三工具真实调用完成；当前 `d87d88fe7344edee`
  页 preflight complete、原生 schematic DRC 为 0 项，只限该页。见
  `evidence/lceda-cli-dsh/REAL-CALL.md`。
- **PCB 真实 DSH（后续验收）**：`260f9f1388330f3c` cached 为 1 条
  `Import Changes / Netlist Error`，fresh + groups 为 0 项，两个 `checkedAt` 并列保留，
  见 `evidence/lceda-cli-dsh/PCB-ACCEPTANCE.md`。~~未验：netlist、native render、review 消费~~
  → **2026-12-07 已验**：netlist 38,563 B/2,792 行、render PNG 281,796 B/1191×846、review 合并
  `report.officialCli`（`boardwise_lceda_netlist` / `boardwise_lceda_render` /
  `boardwise_review_official_evidence` 真实 DSH 已调），报告仍 `incomplete`/76 ERROR；见
  `evidence/lceda-cli-netlist/PCB1-ACCEPTANCE.md`、`evidence/lceda-cli-render/PCB1-ACCEPTANCE.md`、
  `evidence/lceda-cli-review/REAL-DSH.md`。
  退出 0 只表示原生证据完整读取，**26 warning 不得写成 board clean 或 verdict**。
- 同会话 PowerShell 直启对照（Medium）：doctor 176 B / exit 0，session list 233 B / exit 0。

证据：`evidence/lceda-cli-transport/{REPORT.md,MEDIUM-ACCEPTANCE.md,status-medium.json,preflight-current.json,drc-schematic-current.json}`；
构建日志 `.tmp_lceda_cli_runner/build-exe.log`。

## 下一步

真实 DSH schematic 与 PCB cached/fresh + groups 验收均已完成，见
`evidence/lceda-cli-dsh/REAL-CALL.md` 与 `evidence/lceda-cli-dsh/PCB-ACCEPTANCE.md`。
后续能力按序：netlist → native render → review 消费。`E:\boardwise` 树内 exe 不能当验收对象：
先在正常标签目录（或用户 Medium 会话）启动。环境负控（Low 宿主必须失败、不得因改 flags
变绿）见 `evidence/lceda-cli-console-recon/REPORT.md` §回归负控。
