# LCEDA CLI status/preflight 命令面（2026-12-05）

## 范围

本批把封闭的 `boardwise.lceda-cli` 适配器接到两个只读命令：

- `boardwise lceda status --cli PATH [--json PATH]`：读取显式安装元数据，并在有受控
  launcher 时探测 `doctor` 与 `session list`；不自动选择 session。
- `boardwise lceda preflight --cli PATH --session ID --project UUID --page UUID
  --page-type schematic|pcb [--json PATH]`：对显式 session 做固定 identity-only 预检，
  不执行 DRC、网表、渲染、open/close 或写操作。

`--cli` 必须显式给出 exe 或安装目录；当前生产 runner 未验证，默认返回
`CLI_NOT_READY`、退出 3，且不启动 GUI。静态安装元数据的 `runtimeVerified` 永远不冒充
官方 session 已连接。JSON 输出分别使用 `boardwise.lceda-cli-status/1` 与已有的
`boardwise.lceda-cli-preflight/1`，不含 boardwise verdict。

## 集成锁与兼容边界

本批仅改 assembly parser、CLI handler、合同生成器和聚焦测试。旧顶层命令顺序保持，
`lceda` 追加在合同尾部；`contracts/cli/v1.json` 由 `tools/cli_contract.py --write`
生成，不手改。未接 review/checkup、DSH、connector、bridge action、真实 launcher、
真实 session 或 DRC evidence 消费；官方 CLI 不可用时既有 bridge/offline 路径不变。

## 验证

```text
.venv/Scripts/python.exe -m tools.cli_contract --write
.venv/Scripts/python.exe -m pytest tests/test_lceda_cli_surface.py tests/test_540c_contracts.py tests/test_lceda_cli_adapter.py tests/test_owner_rules.py -q --basetemp=.tmp_pt_lceda_surface_contract2
172 passed, 1 warning
```

变异：移除预检失败退出 3 的守卫时，目标错配/无 runner 用例先红（2 failed）；移除
安装发现失败分支后，目标错配用例不再拒绝（先得到错误的 0，随后恢复）。源码均以
`Copy-Item` 备份恢复，未使用 git restore/checkout；无 Git 写、无真机、无官方进程启动。
