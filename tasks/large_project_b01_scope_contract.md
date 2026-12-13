# B01 任务书与公共合同：checkup 板级范围（离线）与默认基线

> 日期：2026-12-13　批次：B01（大工程 checkup，M0/M1）　状态：**合同冻结并经主代理复核；B02 已完成；B03 在途**
> 上游：`tasks/large_project_checkup_plan.md`（只引用，不改）。本文是 B02 的唯一范围合同；
> 与总计划冲突时以总计划为准，并先回报而不是自行扩项。

## 1 前因后果

外部 0.6.5 在 14 板 / 70 页工程上执行 `checkup`，长时间无输出且无法选择要审的板。**这是历史现象，
不是当前实测**：本批没有复现它，也不得把它写成 0.6.6 的读数。总计划把可控性拆成 B01…B14；B01 只做
一件事——在动手改生产代码之前，把 `checkup` 的**板级寻址、覆盖披露、默认兼容和拒绝语义**冻结成
可执行合同，并留下当前默认行为的基线。B02 才实现离线 `checkup --file ... --board <BOARD-UUID>`。

约束来自总计划：不得另造第二套模型、第二套 PCB 审查器或第二套选择器。仓库里已经有：
`core/netlist.py` 的 BOARD UUID 选择（698）、`parsers/schematic.py` 的页归属与 unattached 组、
`engines/checkup.py` 的 `page_attribution_from_archive` 与逐板 `modules_section`、
`engines/pcbreview.py` 的 `_review_units` 与 `pcb_review.boards[].boardUuid`。
B01 查明它们的复用边界（§C5），B02 只许消费它们。

## 2 当前树状态（2026-12-13 记录）

- HEAD = `d97ba0d735192a29ae1577bf1420ca8605709a41`；工作树**混合未提交**，含他人多线改动。
- `src/boardwise/cli.py` = `2B4C330CEE7B14B9271A6F136B127087A64EF037B6131E267888963499A680AC`（440+/71- 他人）
- `src/boardwise/commands/review.py` = `073B9DD1A3231C1FA0036D3A1B4E3727BF3CAF7B43BDC356520BC4BA3708D6A8`（18+/6- 他人）
- `src/boardwise/engines/checkup.py` = `FDAD59633E0DD6060F9FCF3C0B1A318DE28F59C20310211B1CF02955124BCEFC`（59+/7- 他人）
- `src/boardwise/engines/pcbreview.py` = `07A7ECB3A9A333C6965A9C3F4DE515F99898F4DA7A7B8B2D8A5764142EA90B83`
- `checkup` 解析器（`commands/review.py:155-284`）当前**没有 `--board`**；实跑 `--board b1` 在 argparse
  阶段被拒，exit 2（证据见 `evidence/large-project-b01/BASELINE.md`）。
- 默认路径已具备逐板事实：`run_review(ProjectModel)` 每板跑规则（`engines/review.py:166-207`），
  每板模块（`checkup.py:452-620`），每 PCB 一节的 `boards[]`（`pcbreview.py:1747-1808`）。

以上 hunk 均不归 B01：本批未修改、未恢复、未清理任何 src。

## 3 文件域与禁触

**只允许新建**：

- `tasks/large_project_b01_scope_contract.md`（本文）
- `evidence/large-project-b01/BASELINE.md`（基线；不覆盖同目录他人 `LEAD-BASELINE.md`）

**禁止修改**：任何 `src/`、`contracts/`、`tests/`、`fixtures/`、`tasks/TASKMAP.md`、`tasks/SCHEDULE.md`、
`docs/roadmap.md`、`tasks/review-line.md`、`tasks/large_project_checkup_plan.md` 及一切现有计划/证据；
禁止 `outputs/011e*`、`014_*`、`015b_*`、`016_*`；禁止真实工程容器或派生副本、外部真实工程。
**禁止** git 写（add/commit/checkout/restore/push）、`rm`/`unlink`/worktree、依赖目录、daemon/编辑器连接。

## 4 交付物与验收

1. 本文六节齐全，且 §C1–§C7 可直接交给 B02 当合同，不需要再解释。
2. `BASELINE.md`：每条命令 → 原始汇总行/错误原文 → 结论；不得只写「通过」。
3. 默认行为 negative control：无 `--board` 时 `report.json` 的 schema、boards、findings、bench 键、
   verdict、exit 全部不变，且**没有 `scope` 键**；以 B01 冻结的 SHA-256 为对拍锚。
4. B02 先红测试清单见 §C6；本批无生产 hunk，故变异不适用（§C6.3 写明理由与 B02 的变异义务）。
5. 兼容矩阵见 §C7；未测条目写「未覆盖」，不得用 adjacent 绿代替。

## 5 纪律红线

零 git 写；不删任何文件（含临时目录，一律回收站）；不改他人文件；不跑全量；pytest 只跑点名测试且
必须 `.venv/Scripts/python.exe -m pytest <点名> -q -n 6 --dist loadfile --basetemp=.tmp_pt_b01_contract`
（Windows 工作区内 basetemp，禁 `-n auto`/`--dist load`）；不真机、不读外部真实工程；对外部板只称
「外部工程/PCB1」，不写产品名；公开文档不复制真实工程数据。

## 6 预算与交卷

≤40 步或 30 分钟，先到先停。交卷必须含：新建文件路径、关键裁决、实际命令与原始汇总、未覆盖项、
B02 最小下一步。遇 blocker 停止交接，不扩范围、不自行接真实工程。

---

# 公共合同（B02 直接消费）

## C1 寻址：只认 BOARD UUID

`checkup --board <BOARD-UUID>`，可重复（每个值一块板）。地址是**容器声明的 BOARD uuid，逐字匹配**；
标题、页 uuid、序号、位置都不是地址（041 §1）。

| 情形 | 裁决 | 退出 |
|---|---|---|
| 无 `--board` | 保持现状：整工程全部板（多板 = 全部板，不是取第一块），报告无 `scope` 键 | 现状 |
| 单板工程 + 匹配 uuid | 与默认审查同一块板，但报告带显式 `scope`（§C3） | 按 C4 |
| 多板 + 一个/多个 uuid | 只审所选板；顺序 = argv 首次出现顺序 | 按 C4 |
| 空白值 `--board ""` / 纯空白 | 具名拒绝 `empty-board-flag`；不读作第一块 | 2 |
| 未知 uuid | 具名拒绝 `unknown-board`，消息列出工程实际 uuid+标题；逐字比较，不做大小写/前缀/标题回退 | 2 |
| 同一 uuid 在同一命令里出现两次 | **拒绝** `duplicate-board-flag`（不静默去重：argv 与 requested 必须一字不差，重复通常是脚本错误） | 2 |
| 工程所有板都无 BOARD uuid（隐式板/KiCad） | 具名拒绝 `non-addressable-board`；绝不由标题/页/哈希铸造 uuid，单板也不例外 | 2 |
| 两个板携带同一 uuid | 拒绝 `ambiguous-board-uuid`，不取第一个（698 既有裁决） | 2 |
| 在线 tier + `--board` | B02 **不支持**：具名拒绝 `board-unsupported-online`，留给 B11；不得半实现 | 2 |

拒绝语义：读取模型后、跑规则/写报告前拒绝；stderr 一行，kind 用上表原文；**不写 report.json**，
不改变 `--out` 里既有产物。五类既有 kind 必须复用 `BoardSelectionError` 的拼写，不得另造同义字。

## C2 默认兼容（negative control）

- 无 `--board`：CLI 面、`report.json` 顶层键集合、`source.boards`、`modules`、`findings`、`drc`、
  `pcb_review`、`completion`、`conclusion`、`summary.exitCode`、退出码全部不变。
- **默认报告不得出现 `scope` 键**（缺失即默认；不是 `{"kind":"all"}`）。
- schema 仍是 `boardwise.checkup/7`；B02 若加键，只允许 additive，并单独核对 `contracts/cli/v1.json`
  （该文件当前有他人未提交改动，不得夹带修改；需要改 schema 时先回报集成面）。
- 对拍：同一输入、同一 `--out`、**同一预热输出状态**。主代理实测：首次运行会创建
  `design-intent.md`，使下一次报告的 `architecture.intent.present` 与 `recordedSignature` 改变；
  顶层 `generatedAt` 每秒变化。预热后再跑一次，两份报告除 `generatedAt` 外递归 JSON 全等
  （`evidence/large-project-b01/LEAD-BASELINE.md`）。因此 B02 必须先预热、保存修改前报告，再在相同
  输出状态跑修改后版本；**唯一允许排除的键是顶层 `generatedAt`**，其余递归 JSON 全等且顶层无
  `scope`。不得跨不同 `--out` 直接比 SHA，也不得排除 architecture/intent/findings 等业务键。

## C3 显式范围：`scope` 对象（只在有 `--board` 时出现）

```json
"scope": {
  "kind": "explicit",
  "requested": ["<uuid>", "..."],
  "covered": [
    {"uuid": "<uuid>", "title": "<title>", "pages": ["<pageUuid>"],
     "pcbs": [{"title": "<PCB META title>", "boardUuid": "<uuid>"}],
     "pagesAttributed": true}
  ],
  "omitted": {
    "boards": [{"uuid": "<uuid>", "title": "<title>", "pages": ["<pageUuid>"]}],
    "unownedPages": [{"pageUuid": "<uuid>", "title": "<title>"}],
    "pcbUnlinked": [{"title": "<PCB META title>", "boardUuid": ""}],
    "crossBoardNets": [{"index": 0, "reason": "board-not-selected"}]
  },
  "missing": {
    "pages": [{"uuid": "<uuid>", "pageUuid": "<uuid>", "reason": "page-not-in-attribution"}],
    "pcbs": [{"uuid": "<uuid>", "title": "<PCB META title>", "reason": "<error>"}]
  },
  "units": {"boards": 1, "pages": 1, "pcbs": 0},
  "complete": true,
  "projectComplete": false
}
```

- **单位**：`requested`/`pages`/`pageUuid`/`uuid` 全是字符串（BOARD uuid 或 SCH_PAGE uuid）；
  `units.*` 是整数计数。PCB 文档没有 uuid：`pcbs[].title` 是文档自己的 META 标题，`boardUuid` 是
  它的板链；不用标题当板地址，也不用标题去 join 原理图板。
- **顺序**：`requested` = argv 首次出现顺序；`covered` 依 `requested`；`pages` 依
  `BoardRef.page_uuids` 文档顺序；`omitted.boards` 依容器板顺序；PCB 依文档顺序。去重只可能发生在
  拒绝路径（重复 uuid 整条命令拒绝），正常路径无静默重排。
- `complete`：**只表示请求单元读取完整**——每个 requested 都进入 `covered`，且被请求板的页归属可证
  （`pagesAttributed` 全真）或该板声明 0 页，且该板所有可归因 PCB 单元都读到；`missing` 非空即
  `false`。它**不表示项目已审全**，也不能把 `completion.verdict` 从 `incomplete` 改回 complete。
- `projectComplete`：**只要显式传 `--board` 就恒为 false**，即使把工程全部板都选中也一样。子集结论
  只覆盖所选板；任何文案、`conclusion.oneLiner`、markdown 标题不得写成整工程通过，必须带
  「所选范围（非整工程）」字样；`completion.verdict` 必须因项目未全审而保持 `incomplete`（C4）。
- `omitted` 是披露而非失败：其他板、无归属页、无板链 PCB 不在请求范围内，不改变 `complete`；
  但一个字节都不许静默丢弃。`missing` 是失败：请求范围内的单元没读到。

## C4 退出语义（保持现有优先级）

现状优先级（`cli.py:301,1095-1096,9969-9976`）：**有 ERROR → 1；否则 verdict `incomplete` → 3；
否则 0**。B02 不得改这条优先级。

- 寻址拒绝（C1）→ **2**，无报告。
- **显式 `--board`（无论覆盖几块板）→ 项目必然未全审**：`completion.verdict` 必须是 `incomplete`，
  追加 `verdictWhy` 子句（例：「显式板级范围：未审板 N 块」），`scope.projectComplete=false`。
  `scope.complete` 只说明请求单元读全与否，**不能推翻项目 incomplete**。
  - 无 ERROR → **exit 3**（即使 `scope.complete=true`，即使把全部板都选中，也不得 exit 0）。
  - 有 ERROR → **exit 1**（ERROR 优先，现状）；`mayClaimPassed` / `mayQuotePassed` 必须为 false。
- 默认无 `--board`：原有优先级不变（有 ERROR→1；否则 incomplete→3；否则 0）。
- `INCOMPLETE_EXIT_CODE = 3`、`verdict: incomplete` 的既有含义（「没看全，不可陈述」）不改；
  显式范围只是多一个「没看全」的理由，不是新的 verdict 词汇，也不是「范围完整即可通过」。

## C5 页 / PCB 归因与复用边界

**页**：请求板的页**成员以 `BoardRef.page_uuids` 为权威**；`page_attribution_from_archive`
（`checkup.py:194-248`）只补存在性、`title` 与 `components`，**不是 BOARD 归属来源**——不得用它
决定一页属于哪块板，也不得另写 SCH_PAGE 扫描器。

- 板声明页 ∈ 归因 → `covered[].pages`。
- 归因里有、但不在任何板 `page_uuids` 的页 → `omitted.unownedPages`；不猜给任何板，也不让它在
  显式范围里变成某板的「未归属」模块。
- 板声明页不在归因（如容器缺该 SCH_PAGE）→ `missing.pages`，`complete=false`。
- 归因整体读不出（`pageAttribution: unresolved`）→ `pagesAttributed:false`，`complete=false`；
  不把空归因当成「没有页」。

**PCB**：板链只许来自 `pcbreview._review_units` / `review_units`（`pcbreview.py:1550-1630`）的
`(title, board_uuid, read_board, read_pcb_model)`，只收 `board_uuid == 所选 uuid` 的单元；
PCB 文档没有 uuid，禁止用标题或位置接板。

- 所选板有多份 PCB 文档都链同一 uuid → **拒绝** `ambiguous-pcb-link`（exit 2，列出文档标题）；
  理由：无法判定哪份是当前板，取第一份就是猜；默认路径不变（仍逐份审），所以这不是默认行为变化。
- PCB 文档 `board_uuid` 为空（板链读不出）→ `omitted.pcbUnlinked`，显式范围不审、如实披露；
  绝不作为所选板的 PCB。
- 所选板一份 PCB 都没有 → `pcbs: []`，不是 missing（现有 `pcb_had_documents=false` 语义保留）。
- 归因到所选板的单元读取/审查抛错 → `missing.pcbs`（带错误原文摘要），`complete=false`。

**跨板网**：`--interconnect` 声明只在两端都在范围内时求值。任一端板未被选择 →
`omitted.crossBoardNets[]`（带声明索引与原因），**不计入** `provenCount`、也不得被表述成「未连接」；
`scope.complete` 不因范围外声明而翻转（它描述的是请求范围），但 `source.crossBoardNets` 必须同时
给出 `declared` / `evaluated` / `notEvaluated` 三个计数。默认路径原样。选择之后，跨板未证边只保留
所选范围内的事实：两端都在范围内的边按既有 `unproven` 语义披露，范围外的边进 `omitted`，**不焊网、
不推测、不把未证关系改写成同网**。

**unproven / NC**：不改。所选板的 unproven 网仍按 107 披露且不得据此下结论；NC 与必连引脚规则
（`conn-nc-and-must-connect`）仍在所选板内照跑；不得跨板焊接同名网。

**分歧库 / 库一致性**：既有库一致性/内容分歧守卫**原样保留**，显式范围**不得绕过**；内容分歧仍按
既有语义**拒绝**，不因板选择而放行，也不得按板做 first-wins 串板；`source.parseStats` 维持工程级。

**复用表（B02 只能这样接）**

| 行为 | 现有实现 | B02 用法 |
|---|---|---|
| UUID 逐字寻址 + 五种具名拒绝 | `core/netlist.py:607-748` `BoardSelectionError` / `project_netlist_view` | 抽出 `resolve_board_uuid(boards, value)` 供两处调用（shared-platform 集成锁），拒绝 kind 与文案单一来源；**不得复制字符串** |
| 标题匹配选板 | `engines/v4facts.py:101-125` `select_board_model` | **禁止**：它按 uuid **或 title** 匹配，标题不是地址 |
| 页归属 | `checkup.page_attribution_from_archive` | 直接用 |
| 逐板模块 | `checkup.modules_section`（`checkup.py:452-620`） | 用所选板的模型调用，复用「未归属」语义 |
| 逐板规则 | `engines/review.py:166-207` `run_review(ProjectModel)` | 传**同类型 `ProjectModel` 子集**：必须保留 `source` / `project_raw` 与所选 `BoardModel` 自身的身份、跨页与未证数据；不得只写 `boards=[...]` 造成裸模型而丢 `project_raw` / `crossBoardNets`。不新增规则遍历器，不改规则 |
| PCB 单元与板链 | `pcbreview._review_units` / `_board_entry.boardUuid` / `schematic_board_for` | 复用身份与 `pcb_review.boards[]` 结构；只加可选的单元筛选，不写第二套 PCB 审查器 |
| 报告与退出 | `cli._checkup_report` / `_checkup_manifest_fields` / `INCOMPLETE_EXIT_CODE` | 只加 `scope` 键与 incomplete 理由；不改既有键与优先级 |

## C6 B02 必须先红的测试（含变异义务）

1. 两板合成工程 `--board b1`：只出 b1 的 findings/modules/`pcb_review.boards[]`；`scope.requested/covered/omitted` 精确匹配；b2 页与 PCB 一字节不进。
2. 默认无 `--board` 同一输入：按 C2 的预热与同目录协议对拍，除顶层 `generatedAt` 外递归 JSON 全等，且无 `scope`。
3. 重复不同 uuid：`--board b1 --board b2` 覆盖两块且 `requested` 保序。
4. 空白 / 未知 / 重复同值 / 无 BOARD uuid：四种拒绝分别 exit 2，kind 精确，`--out` 不新增 report.json。
5. 单板隐式工程 + `--board any`：`non-addressable-board`；单板显式工程 + 匹配 uuid：`scope.complete=true`、findings 与默认一致，但 `completion.verdict=incomplete`、`projectComplete=false`，无 ERROR 时 **exit 3**（不得 exit 0）。
6. 页：无归属页进 `omitted.unownedPages`；板声明页缺失进 `missing.pages` 且 `complete=false`、`verdict=incomplete`，无 ERROR 时 exit 3。
7. PCB：他板 PCB 不审；空板链进 `pcbUnlinked`；同一 uuid 两份 PCB → `ambiguous-pcb-link` exit 2；有 ERROR 时 exit 1 不被范围缺失改写。
8. `--interconnect`：一端出范围 → `notEvaluated`，`provenCount` 不增，范围结论不宣称该声明已证/已否。
9. unproven/NC：所选板 unproven 网仍被拒绝结论；NC 规则仍 ERROR；不跨板焊网。
10. 在线 + `--board` → `board-unsupported-online` exit 2，不连 daemon。
11. **显式选中工程全部板**（两块都传）：`scope.omitted.boards=[]` 且 `scope.complete=true`，但 `completion.verdict=incomplete`、`scope.projectComplete=false`、无 ERROR 时 **exit 3**；不得因「已全覆盖」写成整工程通过或 exit 0。

**变异义务**：每条范围断言至少两处因果变异先红（例：页筛选 `if False:`；PCB uuid 筛选改 `True`；
默认分支无条件写 `scope`；拒绝 kind 改字面量）。用 `cp` 备份 + SHA-256 验证恢复，禁用 `git restore`。
**本批不适用**：B01 不产生生产 hunk，现在写任何「先红」都只是断言现状（如 `--board` 报错），不是
验收；故 B01 只交基线与清单，变异留给 B02 在其真实 diff 上执行。

## C7 兼容矩阵

| 维度 | B01 实测/阅读 | 结论 | 未覆盖 |
|---|---|---|---|
| `.epro2` 默认 | 合成单板实跑（exit 1） | 默认路径可用，无 `scope` | — |
| `.eprj3` 文件夹默认 | 合成两板实跑（exit 3） | 默认逐板覆盖、无 `scope` | 显式 `--board`（未实现） |
| 在线/live | 仅读代码；`--board` 在 argparse 先拒 | B02 明示不支持 | live 范围、焦点、断线（B11） |
| 单板 / 多板 | 上述两例 | 默认分别 1 / 2 板 | 14 板×70 页真实规模（B07 合成） |
| 普通 / CBB | 仅读代码 | 普通件路径由既有测试覆盖 | **CBB 未覆盖**，不以普通件绿代替 |
| unproven / NC | 仅读代码（107 / conn-nc） | 语义不改 | 显式范围内实跑（B02） |
| crossView / report / verdict | 默认实跑 + 代码 | 现有键与优先级不改 | 显式范围的 crossView 计数（B02） |
| 重复 PCB / 分歧库 | 仅读代码 | 显式重复拒绝；默认不变 | 合成重复 PCB 实跑（B02） |

## C8 不承诺

B01 只定义**离线 checkup 的板级范围**。`review` / `review-evidence` / live / `--page` / `--sheet` /
`review-read` / 呈现过滤 / 续跑 / 性能都不在本合同内；B02 不得顺手改它们，也不得把这套 `scope`
说成它们已经支持。
