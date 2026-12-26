# 事故记录：官方 `lceda-pro.exe` 探针窗口内立创 GUI 实例退出（2026-12-26 12:19:58）

## 1. 结论与责任归属
- **发生了什么**：2026-12-26 12:19:58，岳原本正在运行的立创 EDA Pro V4 宿主实例全部进程退出（主进程 PID `48884`，另有 PID `7204`、`12820`、`36304`、`37816`）。事后核实这 5 个 PID **同属一个 Electron 应用实例**（分别为 `main`、`utility network.mojom.NetworkService`、`crashpad-handler`、`renderer`、`gpu-process`，CreationDate 均为 `2026-12-22 23:06:11` 至 `23:06:14`），不是 5 个独立窗口。当前系统已无任何 `lceda-pro.exe` 进程。
- **触发窗口**：退出发生在 G02 工具盘点任务第 2 轮「clean-env」官方可执行文件探针执行窗口（`12:19:31.6–12:19:59.3`）内，具体落在最后一条 `D:\lceda-pro\lceda-pro.exe format validate --file <本地最小.esch2>`（`12:19:50–12:19:59`，`exit=1`、`stdout="\r\n"`）运行期间。
- **责任归属**：主代理（本任务主代理）在 G02 任务书中明确写了「记录当前 shell 完整性级别与 `lceda-pro format validate` 离线最小测试的真实结果即可」，允许了子代理在本机 shell 环境直接拉起官方 exe 探针。责任由主代理承担，不推给子代理。
- **根因边界（已证实 vs 未证实）**：
  - 已排除：对原 5 个 PID 的显式 `Stop-Process`/`taskkill`（第 2 轮 4 次 `timedOut=False`，`taskkill /T /F` 分支未进入；第 1 轮 12:17:53 结束后实测原 5 PID 全部仍在；12:23:59 的 `Stop-Process` 时 `lceda-pro` 已为空）；已排除 Windows 崩溃（Application 事件日志无 WER/Application Error/挂起记录）。
  - 已证实的退出形态：非崩溃的优雅退出——`window-state.json`、`DIPS`、`Local Storage`/`Session Storage` leveldb 与 warn 日志 `LastWriteTime` 同步落在 `12:19:58`；warn 日志每分钟常规项停在 `12:19:54`，最后一条为 `[2026-12-26 12:19:58] [ERROR] [APP] ... [folder-watch] chokidar degraded, snapshot takes over E:/LC Project/test V4`。
  - 未证实（如实标 `unknown`）：新拉起的 `lceda-pro.exe`（去掉 `ELECTRON_RUN_AS_NODE` 后进入 Electron 主进程初始化分支）与原实例之间的单实例锁 / IPC / 共享 user-data / 本地服务交互具体内部代码链未获直接回执。

## 2. 三轮官方 exe 探针时间线（原样数据见 G02 `probe_evidence/08_official_cli_probes_and_incident.json`）
1. 第 1 轮（`12:16:52–12:17:53`）：继承 DSH shell 的 `ELECTRON_RUN_AS_NODE=1`，跑 `lceda-pro.exe --help`、`format validate --help`、`format validate --file ...` 各 20s 超时（`TimeoutExpired`）。12:17:53 实测原 5 PID 全部存活。
2. 第 2 轮（`12:19:31.6–12:19:59.3`）：子进程环境变量移除 `ELECTRON_RUN_AS_NODE`/`LCEDA_RUN_AS_NODE`/`LCEDA_CLI_NO_NODE_MODE`，`Popen(creationflags=0x08000000)` 跑 4 条（`--help`、`format --help`、`format validate --help`、`format validate --file min_empty.esch2`），全部在 1.7–14.4s 内返回 `exit=1`、`stdout="\r\n"`，`timeout=False`（未走 `taskkill` 分支）。原实例在 `12:19:58` 退出。另因 shell 工作目录在 `E:\boardwise`（目录带 Low 完整性标签），G02 静态分析记录官方 `app.js` 需 `!ELECTRON_RUN_AS_NODE && !LCEDA_RUN_AS_NODE` 才走 CLI 分支、日志目录写入受限可能只输出 CRLF。
3. 第 3 轮（约 `12:20–12:23:59`）：PowerShell `run_sp.ps1` 去环境变量后用 `Start-Process -RedirectStandardOutput` 跑 3 条 `--help`/`format validate --json`，均在 0.31–0.42s 落入 `timedOut=true` 分支（`rc=-999`，`.out/.err` 0 字节）。G02 按「不反复重试」纪律停止，未做第 4 次官方 exe 调用。此后未重启 GUI、未连接 bridge。

## 3. 静态与角色事实核实（主代理独立复核）
- 进程角色来自 G02 在事故前留存的 `Win32_Process` CommandLine/CreationDate 记录（`08_official_cli_probes_and_incident.json` 的 `safetyIncident.originalPidsAndStartTimes`）。
- `probe_official_cleanenv.py` 与 `probe_official_cli.py` 源码已由主代理逐行读取复核：`except subprocess.TimeoutExpired` 内才有 `taskkill /PID <新子进程pid> /T /F`；第 2 轮回执 `timeout` 全为 `False`。
- 涉事脚本本地保全副本与 SHA-256（主仓本地备份 `.tmp_draw-gen-s1-incident-backup/scripts/`，不入 git 供运行）：
  - `probe_official_cleanenv.py`：`3A7D0A15031BB0AAFF76C0179A1B7CF468866302BEDE7B0022C6BAA58ADDFC03`
  - `probe_official_cli.py`：`1F5657CF9F3503013345157BBD68F559CC8A5CCAD8B4EB2EF6FBC7F4AE6B44C5`
  - `run_sp.ps1`：`A6DC6C31AAD87CC4A8B49B04108C18AF140DFA1DE71F17F3349F865F0D022198`
  - 7 份逐次退出码回执 JSON 备份于本地 `.tmp_draw-gen-s1-incident-backup/official_json/` 并已纳入跟踪证据 `docs/verification/draw-gen-s1/G02/probe_evidence/08_official_cli_probes_and_incident.json`。

## 4. 后续硬禁令（已写入 AGENTS.md、两份 boardwise SKILL、两份 boardwise-draw SKILL 与 docs/draw.md）
1. 严禁任何子代理或主代理用自写 Python/PowerShell/cua 脚本直接 `Popen`/`subprocess.run`/`Start-Process`/`execFileSync` 拉起 `lceda-pro.exe`（包括 `--help`、`format validate`、去掉 `ELECTRON_RUN_AS_NODE` 直启），严禁 `taskkill /T` 清理 `lceda-pro` 树。
2. 查官方 CLI 参数一律读安装包 `app.js` 静态分发代码或文档，绝不靠启动 exe 试参。
3. 官方 LCEDA CLI 主通道只走受控 `boardwise lceda`，且须岳确认宿主状态与授权。`format validate` 未按安全授权通道跑通时如实记「未执行/未验收」，严禁伪造通过。
4. 宿主 GUI 当前未运行时，按 R3「目标缺失就停下来问」暂停一切真机与 A/B 双绘，严禁子代理自行重启立创或替代目标。岳重新打开立创时需自行检查 `E:/LC Project/test V4` 等工程的恢复提示与未保存改动。