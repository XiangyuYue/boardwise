# LCEDA CLI 目标身份与调用留痕（2026-12-05）

## ① 前因后果

第一批 `35c6ab6` 仅提供三种封闭 DRC evidence 读取，未接顶层命令或 review/checkup。
调用方尚不能核对预期工程/页，异常 envelope 也缺一次运行的 session/参数/原始输出。
本批只补既有适配器合同，不新增通道、模型、判据或 DRC 操作。

## ② 当前树状态

基线为混合 `main@d262604`；实现前两文件无未提交改动，已复制到
`.tmp_cli_adapter_provenance/` 并记 SHA-256。绘制线/shared 其余改动保持原样。
旧适配器/owner 聚焦基线 `35 passed, 1 warning`。

## ③ 文件域与禁触清单

仅修改 `src/boardwise/lceda_cli.py`、`tests/test_lceda_cli_adapter.py` 和本任务书。
不改共享 `cli.py`、命令注册、CLI 快照、DRC/checkup 消费链、bridge/connector/DSH、
绘制代码、既有 fixtures 或真实工程；PROGRESS 由主代理单独记录。

## ④ 交付物与验收

- `collect_drc_evidence` 可选 `expected_project_uuid` / `expected_page_uuid`；
  参数必须非空、无首尾空白，实际 UUID 与期望逐字比较，错误为 `TARGET_MISMATCH`。
  这是固定 invocation **返回后**的校验，不能声称错目标时 DRC 没有执行。
- 原有页类型守卫仍在生成的 JS 内、DRC 之前；Python 额外校验有值的
  `documentUuid` 与 `pageUuid` 一致，不一致为 `IDENTITY_MISMATCH`。
- 身份拒绝不输出空 DRC：业务 `payload=null`、`coverage.complete=false`，
  原始宿主结果仍留在 `transport.stdout`，不静默混入其他来源。
- 所有成功/拒绝/异常结果带 `invocation`：session、timeoutMs、includeGroups、
  预期 UUID、固定 source SHA-256、是否尝试启动 CLI。`attempted=true` 仅表示尝试
  调用 runner，不保证进程已启动、宿主已收到或 DRC 已执行。
- `transport` 保留完整 stdout/stderr、returncode 及输出 SHA-256；没有采集到的为 null。
  timeout 返回 bytes 时额外保存对应 Base64，SHA 对原字节计算，避免截断 UTF-8 丢证。
  常规 subprocess 输出是 UTF-8 解码后的文本；其 hash 是捕获文本的 UTF-8 hash。
  这些输出可能含工程信息，只作本地 evidence，不默认公开。
- 旧调用不提供期望 UUID 时保持原行为；不新增 verdict/exitCode。

聚焦命令：

```text
.venv/Scripts/python.exe -m pytest tests/test_lceda_cli_adapter.py tests/test_owner_rules.py -q --basetemp=.tmp_pt_cli_adapter_provenance_final
```

新增最初 20 例在实现前 `20 failed, 20 deselected`；实现后适配器+owner
`55 passed, 1 warning`。再增加两例首尾空白身份不能归一化为匹配的测试。
三项定向变异：去 expected-page 比较 `3 failed / 3 passed`；
去 document/page 一致性 `2 failed`；清空 session 留痕 `9 failed`。
每项均以 cp 恢复并核 SHA；详细日志 `.tmp_cli_adapter_provenance/m1.log`…`m3.log`。
最终恢复态 `57 passed, 1 warning in 9.36s`，`git diff --check` 通过。
适配器 SHA-256 `1640DCB53CF22911F55E2CF1DCBC78B17CEB6A59B95F93798B0A115508452376`，
测试 SHA-256 `7A6EBE7B8F4679F5DBC16C05330399112A7B2923FEC860E7FC1FFD91EFBDAC62`。

## ⑤ 纪律与红线

未执行官方 invoke/真机、未跑全量、未动 Git、未改审查 verdict。
恢复使用 cp，未删除文件、未使用 git restore/checkout；测试均用独立 basetemp。
旧 source 中的目标页型检查未变，本批没有添加任意 JS 透传。

## ⑥ 预算与交卷

单代理最多 40 步/30 分钟。交卷含实际聚焦汇总、三项变异读数和恢复 hash。
未验收：官方 launcher/session/version discovery、真实目标身份/API、
顶层 CLI、review/checkup/DSH 消费。下一最小批为只读连接发现及执行前目标预检，
然后串行做授权测试工程 DRC 真实验收。
