# LCEDA CLI 静态发现与封闭探针底座（2026-12-05）

## ① 前因后果

已有三种 DRC adapter 和目标身份/transport 留痕合同，尚无生产消费者。
主代理本轮观察：`cli-node.js` 脱离 Electron 返回 `LCEDA_CLI_CTX is missing`；
直接 `lceda-pro.exe --help` 没有返回帮助，并拉起或复用 GUI。因此不能把静态安装
路径当作已验证的生产启动方式，也不能把缺上下文解释成宿主 API 不支持。

本批只提供静态安装发现与可注入 launcher 的封闭诊断，不再次执行真实 CLI。

## ② 当前树状态

`main@d262604`，绘制线/shared/环境产物混合未提交；上一批 adapter 身份改动也未提交，
由主代理独立验为 57 passed。本批之前两文件复制到
`.tmp_cli_adapter_provenance/*discovery-before.py`，保留上一批内容。

只读安装元数据实测：

```text
D:\lceda-pro\resources\app\package.json:
  name=client.pro.lceda.cn; version=4.1.123.e61f456f
D:\lceda-pro\version:
  v41.2.1-jlc-sa-win-x64.6
```

这些是磁盘事实，不证明官方 CLI endpoint/session 或 DRC 可运行。

## ③ 文件域与禁触清单

仅 `src/boardwise/lceda_cli.py`、`tests/test_lceda_cli_adapter.py` 与本任务书。
不改共享 CLI/命令注册/合同快照、review/checkup/DRC 消费者、bridge/connector/DSH、
绘制线、fixtures、PROGRESS；不动 Git，不删除或还原其他人的文件。

## ④ 交付物与验收

`discover_cli_installation(candidates, environment=...)`：

- 只读调用方提供的候选路径，或显式传入环境映射的 `BOARDWISE_LCEDA_CLI`；
  不读 ambient 环境、不扫 PATH、不调用 `easyeda.exe`。
- 接受安装目录或 `lceda-pro.exe`；验证现已核实的安装布局、官方包名
  `client.pro.lceda.cn`、`version` 和 package version。`easyeda-agent` 即使改名成
  `lceda-pro.exe` 也拒绝。
- 同一路径去重；多份有效安装返回 `CLI_AMBIGUOUS`，不选第一份；缺文件/元数据具名拒绝。
  `runtimeVerified` 始终 false。

`probe_cli_command(cli_path, command, runner=..., timeout_ms=...)`：

- 命令只允许 `doctor` → `doctor`、`session-list` → `session list`、
  `help` → `--help`；拒绝 open/invoke/stop/session close/任意参数。
- **没有默认进程启动器**。没有注入 runner 时返回 `CLI_NOT_READY`，
  `invocation.attempted=false`；未来集成必须先验证启动方式，再注入受控 runner。
- timeout 限 1…60000ms，完整保存 transport；JSON envelope、非零、超时、无效 JSON、
  业务失败、空帮助文本分开披露。
- 缺 `LCEDA_CLI_CTX` 返回 `CLI_CONTEXT_UNAVAILABLE`；doctor 未连接或 session 列表为空
  返回 `CLI_NOT_READY`，原文和原 JSON 保留。help 文本成功只表示取得帮助，不证明 API。
- 不创建/关闭 session，不调用 invoke，不打开/停止/切换/保存工程，不改变 verdict。

实际测试：

```text
.venv/Scripts/python.exe -m pytest tests/test_lceda_cli_adapter.py tests/test_owner_rules.py -q --basetemp=.tmp_pt_cli_discovery_green
83 passed, 1 warning in 15.90s
```

新增28例；实现前首次收集因 discovery API 不存在而红（ImportError）。
变异1移除包名身份谓词，伪装 executable 的 easyeda-agent 被误收：**1 failed**。
变异2移除上下文缺失分类：**2 failed / 7 passed**。
两次均 cp 恢复源码 SHA-256
`302EA124C8B73B5A0266C37493B30356AC45EE16A550B296D66CF0DD3CF937C4`。
日志：`.tmp_cli_adapter_provenance/discovery-m1.log`、`discovery-m2.log`。

## ⑤ 纪律与红线

本批未真实启动 CLI/GUI、未创建 session、未调用 invoke/真机或 test/test2，
未跑全量、未改共享入口、未 Git 写或删除。所有 pytest 均带独立 basetemp。
这仍是 fake/静态合同底座，不得称官方 CLI 已接入生产审查。

## ⑥ 预算与下一步

单代理≤40步/30分钟；只改同一文件域。最终恢复态命令/读数及 SHA 见交卷。
下一步：从官方 launcher 的实际代码/文档追出安全执行入口和上下文来源；验证后再注入
runner，在授权测试工程做 session/目标预检/原理图和 PCB DRC，随后单独集成命令面。
本批不猜启动参数、不伪造 `LCEDA_CLI_CTX`、不把 bridge 结果替代官方 CLI session。
