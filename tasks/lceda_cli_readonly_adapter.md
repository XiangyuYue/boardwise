# LCEDA 官方 CLI 只读 DRC 适配（第一批任务书）

状态：PCB cached/fresh 与原理图 fresh-only 的 fake/合同适配已完成，尚未接入顶层 CLI 或审查报告；官方 CLI 真实 session 仍未验收。本批只允许按本文逐项验收。

## ① 前因后果

用户希望把 LCEDA Pro 官方 CLI 的自带接口接入 boardwise，用来丰富事实获取能力；目标不是
把 boardwise 改造成官方 CLI 的壳，也不是替换离线审查、bridge 守卫、规则和 verdict。

本批来自 2026-12-04 的官方 CLI 盘点。盘点对象是 `D:\lceda-pro` 的 V4 安装树：安装文件版本
`4.1.123`，包版本 `4.1.123.e61f456f`，`version` 文件为
`v41.2.1-jlc-sa-win-x64.6`。官方 `PCB_Drc.checkDetailed` / `getDrcResult` 与
`SCH_Drc.check(true, false, true)` 的静态签名已经确认；其中原理图调用随后在
boardwise bridge 的 V4 `test v4` 窗口上实测返回 3 条 warning，但官方 CLI session
仍未建立，不能把 bridge 实测写成 CLI 真机验收。官方备注明确：`checkDetailed` 可能以
`INCOMPLETE_RESULT` 抛错，`IPCB_DrcResult.failedItems > 0` 表示结果不完整；
`getDrcResult` 在尚未执行检查时返回 `state=notChecked`。因此“调用成功”“`ok:true`”或空数组
都不能直接变成“板子通过”。

原始拒因和边界原文（不能在实现中绕过）：

- 官方 `invoke` 的 `ok:true` 只表示代码执行成功，不表示业务操作成功；不能把任意 JS 透传给
  agent。
- `open` 对 `.eprj3` 有磁盘↔编辑器双向同步语义；boardwise 不自动打开工程。
- 官方 CLI/API 会演进；帮助和内置 `doc` 是版本事实来源，不能按旧类型包或版本号假定运行时能力。
- 当前探针 `doctor` 显示 endpoint 未连接，`mode query` 还遇到 WMIC `ENOENT`；这些是环境/连接
  事实，不能被写成 API 不支持。

## ② 当前树状态

- 工作区：`E:\boardwise`
- 分支：`main`
- 盘点基线 HEAD：`4fc3eeb2cb28a5b5474e197d5645c2ffa2106da6`
- 工作树是混合未提交状态；绘制线、审查线和 shared 文件均有他人改动。
- 本任务书和 `evidence/lceda-cli-inventory/README.md` 是本批新增文档；不得把其他未提交
  hunks 当成自己的实现，也不得以清理工作树作为验收。
- 已有 boardwise 能力：`pcb.drc_check`、`pcb.drc_ruleset`、`pcb gate`、`liveevidence`、
  `doc.list`/`document.current`/`sys.identity`，以及现有 `engines/drc.py` 的保守映射。
- 本批不修改现有 bridge action catalogue、connector、DSH、绘制算法或审查规则。

## ③ 文件域与禁触清单

### 允许修改（实现批，需另开实现 diff）

首个实现批只允许：

- `src/boardwise/lceda_cli.py`：官方 CLI 的进程/JSON envelope 适配；只接受封闭的
  `PCB_Drc.checkDetailed` / `PCB_Drc.getDrcResult` 与 `SCH_Drc.check` 操作，不接受任意 JS。
- `tests/test_lceda_cli_adapter.py`：fake process、JSON envelope、状态和拒绝语义。
- `contracts/module-owners.json`：若新增模块，登记为 `assembly`；不得顺手改其他 owner。
- `tasks/lceda_cli_readonly_adapter.md`、`evidence/lceda-cli-inventory/README.md`：只补本批
  实测证据和结论。

若要接入顶层 CLI、`commands/assembly.py` 或 `contracts/cli/v1.json`，必须先另写 shared/assembly
集成小批，列出调用方、旧参数/退出码和回退；不得在本批顺手扩大命令面。若要让审查报告消费
该 envelope，另立 review 消费批；本批的 adapter 不得复制 `engines/drc.py` 的 verdict 判据。

### 禁止触碰

`src/boardwise/cli.py`、`src/boardwise/bridge/**`、`connector/**`、`dsh-plugin/**`、
`src/boardwise/engines/drc.py`、`src/boardwise/engines/checkup.py`、所有绘制文件、
`tests/fixtures/**`、`outputs/011e*`、`outputs/014_*`、`outputs/015b_*`、`outputs/016_*`、
真实工程容器（`.epro2/.eprj2/.eprj3/.epru/.esch/.epcb`）、`AGENTS.md`、两份 SKILL、
`docs/handoff.md`、`tasks/TASKMAP.md`、`PROGRESS.md`（交卷由主代理单独更新）。

理由：这些文件要么属于 shared/绘制/审查在途改动，要么是公开协议、历史证据、真实工程或
流水账；碰它们会污染并行批次、制造第二套判断或破坏公司板保密边界。

## ④ 交付物与验收

### 4.1 封闭适配合同

适配器只允许三种操作：

```text
cached  -> PCB_Drc.getDrcResult()
fresh   -> PCB_Drc.checkDetailed({includeGroups?: boolean})
schematic-fresh -> SCH_Drc.check(true, false, true)
```

`schematic-fresh` 是原理图专用 fresh-only 能力；官方没有对应的 cached-result 接口。
它只接受当前焦点为原理图页的身份，payload 必须是原样保留的
`ISCH_DrcError[]`。空数组可以作为本次原生原理图 DRC 没有返回错误行的完整事实，
但适配器不把它改写为 boardwise verdict；非数组、身份不完整或 CLI 业务失败仍是
`unreadable`/`error`，绝不折叠成空 DRC。

不得自动 `open`、`stop`、`session close/abort`、`mode switch`，不得调用 `invoke` 的用户代码，
不得写设计，不得保存，不得自动切换页。`fresh` 是“执行 DRC 但不写设计”的只读事实读取，
其非设计写入性质要在结果中披露，不能把它描述成纯缓存读取。

输出使用版本化 evidence envelope（字段名先冻结，不带隐式默认）：

```json
{
  "schema": "boardwise.lceda-cli-evidence/1",
  "source": "lceda-cli",
  "operation": "cached|get-fresh|schematic-fresh",
  "hostVersion": "<从官方 CLI/编辑器读到，读不到为 null>",
  "cliVersion": "<官方 CLI 版本，读不到为 null>",
  "projectUuid": "<读不到为 null>",
  "pageUuid": "<当前 PCB/原理图页 uuid，读不到为 null>",
  "pageType": "pcb|schematic",
  "capability": "PCB_Drc.getDrcResult|PCB_Drc.checkDetailed|SCH_Drc.check",
  "payload": "<IPCB_DrcResult 或 ISCH_DrcError[] 原样保留，或 null>",
  "coverage": {
    "state": "notChecked|checking|passed|failed|incomplete|unreadable",
    "totalCount": "<number|null>",
    "failedItems": "<number|null>",
    "violationsReturned": "<number|null>",
    "complete": "<bool>"
  },
  "unsupported": [],
  "unreadable": [],
  "error": null,
  "payloadSha256": "<payload 的 canonical JSON SHA-256；payload=null 时为 null>"
}
```

规则：

1. 顶层官方 envelope `ok=false`、进程失败、JSON 解码失败、业务抛错、非目标页焦点、身份读不出，
   都是 `error`/`unreadable`，不能返回空 payload。
2. `state=notChecked`、`state=checking`、`state=incomplete`、`failedItems>0` 或明细缺失，
   `coverage.complete` 必须为 `false`；不能映射为 `passed`、`errors=[]` 或 exit 0。
3. PCB `state=passed` 只有在 `failedItems==0`、`totalCount` 可读、`violations` 可读且身份可
   对上的情况下才可把这次**原生 DRC 事实**标成 complete；原理图则要求 payload 是数组且
   身份/hostVersion/cliVersion 可对上。两者都不是 boardwise 板级 verdict。
4. `getDrcResult` 不重新执行 DRC；`fresh` 的调用次数、参数和超时必须出现在审计/证据中。
5. 官方 CLI 的 `ok:true` 只说明代码执行成功；adapter 必须验证 `value` 的业务形状。
6. 不把官方 `IPCB_DrcViolation.minDistance/clearance` 的 10-mil 单位误当 mil；原始字段保留，
   若以后换算，必须另加明确单位字段，不覆盖原值。

### 4.2 兼容矩阵

| 维度 | 本批必须覆盖 | 未覆盖不得声称 |
|---|---|---|
| V4 宿主 | 官方 CLI 4.1.123 静态合同；真机只在授权的 `test`/`test2` probe | 不声称所有 V4 patch 都可用 |
| V3 3.2.x | 不支持 | 不安排适配、不写“兼容” |
| 容器 | adapter 不直接解析 `.epro2/.eprj2/.eprj3` | 不声称容器兼容；`open` 不自动调用 |
| 在线/离线 | 官方 CLI 适配为 online/session；离线继续走 boardwise | 不把离线通过等同在线原生 DRC |
| 单/多板 | 当前 focused PCB 必须明确；多板不得回退第一块 | 重复 PCB 双审、分歧库串板仍未覆盖 |
| 普通器件/CBB | 只验证 DRC payload 形状，不推断器件语义 | 不声称 CBB 或 DRC 规则语义兼容 |
| 官方 CLI 可用性 | `doctor`/session/identity/业务 `value` 逐级证据 | 不用版本号代替 capability probe |
| fallback | CLI 不可用时保留现有 bridge/offline source，并显式写 source | 不静默混合两个来源的 violations |

### 4.3 Negative controls（必须先红）

实现前先复制本批文件并记录 SHA-256；随后按以下变异逐项运行聚焦测试，变异下必须红，
再用 `cp` 备份恢复并核 SHA-256：

1. 删除顶层 `ok` / 业务 payload 守卫：官方 envelope `ok=false` 或 `value` 非结果对象仍被
   当作成功；预期至少一条测试失败。
2. 把 `state=incomplete`、`failedItems>0` 或 `notChecked` 改成 complete/empty；预期至少一条
   完整性测试失败。
3. 丢掉 `projectUuid` 或 `pageUuid` 身份字段，或在身份不可读时写空字符串冒充已对齐；预期
   身份守卫测试失败。
4. 把 `minDistance`/`clearance` 直接标成 mil；单位反向断言必须失败。
5. 让 fallback 把官方 CLI 的异常变成空 `violations=[]`；预期“不确定而非干净”的断言失败。

### 4.4 真实 probe 与交卷

真实 probe 单独串行进行，任务书逐字点名的目标只能是 `test` / `test2`。开工顺序：

1. `boardwise bridge status`，再用官方 CLI `doctor` / `session list` 记录连接事实；WMIC 或
   endpoint 失败原样留证，不自行替代。
2. 用现有窗口身份完成 R1：工程名、projectUuid、目标 PCB 或原理图 pageUuid/pageType 与任务书逐字一致。
3. 原理图先调用 `SCH_Drc.check(true, false, true)`；PCB 再按需要调用 `getDrcResult`（不触发检查）
   和 `checkDetailed`；每次均保存 envelope、stdout/stderr、session id、版本和 payload SHA。
4. 非目标页焦点、未执行缓存、业务抛错和 `failedItems>0` 各取一份负例；不写设计、不保存、
   不自动 `open`，结束时关闭**本任务自己创建的** session（若没有创建则不碰用户 session）。

验收至少包括：

- 聚焦 fake adapter 测试、owner/layer/doc contract；
- 静态帮助/doc 查询结果与本批证据报告逐项一致；
- 真实 `test`/`test2` probe（若授权环境不满足，交“未验证/阻塞”而不是失败伪装）；原理图与 PCB
  两类 DRC 要分开记录，不能用其中一类替代另一类；
- 与现有 `pcb.drc_check` 的字段对拍只作为事实对照，不合并 verdict；
- 不跑全量 pytest、不跑 connector/DSH/Rust 全线，除非另立集成批明确点名。

## ⑤ 纪律与红线

- 不 `git add` / `commit` / `checkout` / `restore` / `push`；不执行任何删除命令。
- 不修改他人未提交文件，不改 bridge action catalogue、connector、DSH、绘制算法和审查规则。
- 不调用官方 CLI `open` 打开未知工程；不执行任意 `invoke`；不切换用户编辑器页面。
- 真机只碰任务书点名的 `test` / `test2`；真实工程和公司板禁地不碰。R1 不成立就停止。
- 不以 `ok:true`、空数组、`state=notChecked` 或 `failedItems=0` 单项宣称板级通过；
  不把 `coverage.complete` 当 boardwise verdict。
- 不用版本号猜 API 存在；先 `doc api`，再 capability probe；运行时失败按错误记录。
- 临时探针放 `.tmp_lceda_cli_adapter/`，长期证据放 `evidence/lceda-cli-adapter/`；pytest
  使用独立 `.tmp_pt_lceda_cli_adapter`，命令必须带 `--basetemp`。
- 任何真实工程容器、导出件、缓存和 session 产物不得入库；报告只引用绝对路径和哈希。

## ⑥ 预算与交卷格式

- 单批一个代理，最多 40 个模型步骤 / 30 分钟；超预算或连续两轮无新证据立即停止交接。
- 实现批只做一个文件域；需要 shared parser/model/bridge/顶层 CLI 时停下，另立集成锁任务。
- 交卷必须包含：实际修改文件与 SHA-256、实际命令和原文汇总行、聚焦测试计数、每个 negative
  control 的先红/恢复读数、兼容矩阵覆盖/未覆盖、真实 probe 的 session/工程/page 身份、
  payload SHA、错误和未解决项。
- 没有真实 capability probe 或没有渲染/回读证据时，交卷标题只能写“静态合同/未验收”或“停止/未验证”，
  不得写“官方 CLI 已接入”“全绿”“板子通过”。

## 后续批次（不并入本批）

1. 官方 CLI adapter 的 fake/合同实现（PCB cached/fresh + schematic fresh-only）；
2. 只读 DRC evidence 消费到 `engines/drc.py` 的 review 集成锁批；
3. 原生 render/visual evidence；
4. IPC-2581C / ODB++ / IPC-D-356A / 3D 制造资料；
5. AGENTS.md、`.agents/skills`、`.kimi-code/skills`、handoff/references 的规范整理。

## 本批交卷读数（2026-12-04）

- 实现文件：`src/boardwise/lceda_cli.py`；测试：`tests/test_lceda_cli_adapter.py`；owner 登记：
  `contracts/module-owners.json`，模块计数钉在 `tests/test_owner_rules.py`。
- 聚焦命令：

  ```text
  .venv/Scripts/python.exe -m pytest tests/test_lceda_cli_adapter.py tests/test_owner_rules.py -q --basetemp=.tmp_pt_lceda_cli_adapter_final2
  ```

  汇总：`35 passed, 1 warning in 15.10s`。警告为既有 `_ctypes` 导入提示和 pytest cache
  `WinError 183`，不是本批失败。
- 变异 A（删除顶层 `ok` 守卫）先红：`2 failed, 13 passed`；变异 B（把非终态放行成
  complete）先红：`3 failed, 12 passed`；变异 C（放行原理图非数组 payload）先红：
  `1 failed, 19 passed`；变异 D（放行焦点页类型）先红：`1 failed, 19 passed`。均已用
  `cp` 备份恢复，恢复后聚焦回归为 `35 passed`。
- 生产文件 SHA-256：adapter 与测试文件最终 hash 以交卷时 `Get-FileHash` 为准。没有使用
  git restore，没有 commit/add/push。
- 已覆盖：固定 source、session/timeout/参数闭合、官方 envelope `ok`、PCB 与 schematic 页守卫、
  PCB `state` 与 `failedItems` 完整性、原理图数组形状与空数组事实、failed 事实不生成
  boardwise verdict、payload canonical SHA-256、10-mil 原始单位保留、异常不折叠为空 DRC、owner 边界。
- 未覆盖：真实官方 CLI session、V4 当前编辑器运行时、`test`/`test2` capability probe、
  多窗口/多板/真实 CBB、顶层 CLI 命令、review/checkup 消费、bridge/connector/DSH、原生
  render 和制造导出。未跑全量 pytest、connector、DSH、Rust；不声称“官方 CLI 已接入”或“板子通过”。

