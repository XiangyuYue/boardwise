# 通用离线 move 规划 — 合同设计与主审实施裁决

- 批次：draw-offline-move-contract / draw-offline-move-impl
- 状态：引擎与 CLI 已实现，受影响测试 **396 passed**；主审验收见 `evidence/draw-offline-move/LEAD-ACCEPTANCE.md`。真机、全量与发布验收未做。
- 前置证据：`evidence/draw-sec-sw-adjusted/REPORT.md`（主链第一道输入即被拒，零产物交接）
- 本批只新增本文件与 `evidence/draw-offline-move-contract/REPORT.md`；生产源码/测试/contracts/既有 docs/evidence 全只读

---

## ① 前因后果

四岛反激的自动布局三次停止后切到 agent-adjusted 主链。`draw move-propose` 只接受
`boardwise.v4-presentation-evidence/1`（`engines/agentadjusted.py:1243-1246`），而现有可读资产是
**诊断 LayoutPlan**（`boardwise-layout-plan`）；`edit plan --move` 的规划段整体是活页命令
（`cli.py:29086` 之后 `doc.list`/`sch.geometry`/`sch.component_pins`/`sch.netlist`/export），
离线 after（`agentadjusted.build_after_proof:659` → `moveblock.layout_after_move:3249` +
`review_move_after:4039`）只消费**已经建好的** ChangePlan。于是链断在「谁来离线产生 ChangePlan」。

本批要定的不是某个器件坐标，而是一个**通用离线 move 规划入口**：输入 LayoutPlan + CircuitSpec +
PresentationSpec + profiles，输出既有 agent-adjusted 工作单、ChangePlan 与 after-input/after-proof，
且不伪造宿主身份、不另写 planner。

---

## ② 当前树状态

- HEAD `d2626046347fd7dd2874c131c0236ef1793886f6`，工作树混合未提交；本批不碰任何既有 hunk。
- 因果文件当前 SHA-256（开工前复核，不一致即停）：
  - `engines/moveblock.py` `B248164CD2A194D6F371EC4FE4193BDCC41E8977F6882EC231F24B9CED9AF70B`
  - `engines/agentadjusted.py` `BE55381294C6C81BB7A448C9A10B92ED3862B41C5D6BDF6AD8EC4EB59F3F3F74`
  - `cli.py` `448601F9659BB238F0A30700AA17283C6BC95CDB342548B7E5771282B97AF457`
  - `commands/draw.py` `E8BC69B193D0BB0767D8C19B7A44D1FD591432676108DEAE06E137C07A11683F`
- 相邻基线（主代理实测）：`test_agentadjusted + test_591_work_order + test_037_moveblock +
  test_700t_after_proof + test_700al_group_shared_t` = **182 passed in 3.53s**。
- 可读资产：`evidence/draw-tap-occupancy/combined.diagnostic.layout.json`
  （SHA-256 `F3720588…EF55C`，`target` 的 project/board/page 全空，parts 带 group/island）。

---

## ③ 文件域与禁触清单

### 3.1 本设计批只写两个文件

1. `tasks/draw_offline_move_plan.md`（本文件）
2. `evidence/draw-offline-move-contract/REPORT.md`

### 3.2 实现批的唯一文件域（主审批准后）

| 文件 | 改动 | 上限 |
|---|---|---|
| `src/boardwise/engines/layoutgeometry.py` | **新增**：LayoutPlan→geometry 视图适配器（只读投影，非 planner） | 新文件 |
| `src/boardwise/engines/agentadjusted.py` | 抽出既有校验核 + 新增 `propose_layout_move`；after-input 组装函数 | 只加函数，不改 v1 输出 |
| `src/boardwise/engines/moveblock.py` | 仅当适配器无法只靠现有访问面时，加**一个** geometry 协议入口 | 不改既有函数体 |
| `src/boardwise/cli.py` | 两条既有命令各加一个可选 `--layout` 分支 | 活页分支逐字节不动 |
| `src/boardwise/core/changeplan.py` | 离线来源字段（只在离线时写） | 旧 JSON 逐字节不变 |
| `tests/test_offline_move_plan.py` | **新增**测试 | 不改既有测试 |
| `contracts/module-owners.json` | 登记新 `layoutgeometry` 为 draw owner，并同步计数钉 | 仅必要行 |
| `contracts/cli/v1.json` | 用既有 `tools.cli_contract --write` 从真实 parser 重生成 | 禁止手编 |
| `docs/draw.md`、`docs/draw-agent-assets.md` | 同步公开命令、来源边界和资产盘点 | 仅本能力段 |
| `tests/test_doc_claims.py` | 同步机器可验声明钉 | 仅对应声明 |
| `evidence/draw-offline-move/` | 实测、变异与哈希证据 | 新目录 |

### 3.3 禁触清单

- 不碰：`tests/fixtures/`、既有 `evidence/`（仅允许新增 `evidence/draw-offline-move/`）、
  `PROGRESS.md`、`TASKMAP.md`、`.tmp_offline_move/` 备份、任何他人未提交 hunk。
  `contracts/` 与 `docs/` 除上表明确允许的文件外均不碰。
- 不碰：`SEC_SW`/`LED_K`/页框/LCEDA 相关实现与坐标；本批不夹带布局修复。
- 不碰：daemon、真机、`edit apply`、git 任何写操作、删除、全量 pytest。

---

## ④ 交付物与验收

### 4.1 推荐命令面（不新增命令）

**A. 生成工作单（扩展既有 `draw move-propose`）**

```
boardwise draw move-propose --layout <layout.json> \
  --circuit <circuit.json> --presentation <presentation.json> --profiles <profiles.json> \
  --designators C11,C13 --dx 60 --dy 0 --reason "<语义理由>" \
  [--page-box X0,Y0,X1,Y1] [-o work.json]
```

- `--layout` 与既有 `--evidence` **互斥**；给 `--evidence` 时走原分支，v1 JSON 逐字节不变。
- 给 `--layout` 时输出 **v2 工作单**（见 4.2），`schema = boardwise.agent-adjusted-move/2`。
- 四个输入路径 + `--page-box` 全部进 `inputHashes`；缺任一 → exit 2。
- 退出码：0 已写；2 输入不可读；5 语义拒绝（同 v1 的位号/网格/零位移/空理由）。

**B. 离线生成 ChangePlan + after（扩展既有 `edit plan --move`）**

```
boardwise edit plan --move --layout <layout.json> --work-order <work.json> \
  --circuit <circuit.json> --presentation <presentation.json> --profiles <profiles.json> \
  --page-box X0,Y0,X1,Y1 -o plan.json [--json report.json]
```

- `--layout` 与活页互斥；**必须**带 `--work-order`（语义决定只能来自工作单，不能由调用方临时给位号）。
- 离线分支在 `_open_cli` **之前**完成全部读取与校验；导入 bridge 之前就应能拒绝坏输入。
- 产物：`plan.json`（`kind=move-block`，带离线来源）+ `<stem>.after.json`
  （`boardwise.move-after-proof/1`，由 `build_after_proof` 生成）。
- 退出码：0 计划与 after 均写出且 `review.ok=true`；2 输入/哈希不可读；
  5 规划拒绝、覆盖不完整、after `review.ok=false`。
- **不新增** `draw move-apply`/`move-plan` 等命令：没有新语义，只是同一规划器的另一种输入。

**C. 跑 after**

不需要新命令：B 已用 `build_after_proof`（`agentadjusted.py:659`）生成；复核用既有
`verify_after_proof`（`:728`）。`edit apply` 对离线计划**必须拒绝**（见 4.5）。

### 4.2 工作单 v2（旧 schema 装不下，最小版本化）

v1 字段 `schema/mode/status/source/designators/delta/semanticReason/instances/
targetFreeProven/netlistIdentityProven/openQuestions/guards/nextCommand` 原样保留，**新增只在 v2 写**：

| 字段 | 值 | 理由 |
|---|---|---|
| `schema` | `boardwise.agent-adjusted-move/2` | v1 消费者按 schema 分派 |
| `evidenceSchema` | `boardwise-layout-plan` | 写**真实**输入种类，不写 V4 |
| `sourceKind` | `offline-layout` | 明确非宿主证据 |
| `source` | LayoutPlan 路径（字符串，兼容 v1 读取器） | 可追溯 |
| `inputHashes` | `{layout, circuit, presentation, profiles, pageBox}` 各自 sha256 | 防错输入 |
| `identity` | `{projectUuid:null, boardUuid:null, pageUuid:null, hostVersion:null, connectorVersion:null}` | 未知写 **null**，不写 test V4 |
| `coverage` | `{complete:false, missing:[...]}` | 覆盖缺口显式 |
| `instances[]` | 来自 `LayoutPlan.parts`：`partId/symbolUuid=part_id/symbol_ref`、`designator=reference`、`rotation/mirror`、`pageUuid:""` | 只写 LayoutPlan 真有的字段 |

- `coverage.missing` 首版固定含：`host-page-identity`、`target-free`、`netlist-identity`、
  `attachment-fates`（若工作单含附件）。
- `targetFreeProven/netlistIdentityProven` 仍为 `false`（与 v1 同义：留给 after/live 证明）。
- **旧 JSON 不变**：v1 分支不写任何新键；`tests/test_591_work_order.py` 的冻结字面量即守门。

### 4.3 离线 ChangePlan 的身份与来源

- `PlanSource(input_sha256 = LayoutPlan 文件字节的 sha256, project_uuid="", page_uuid="")`
  —— `input_sha256` 绑的是**布局文件**而不是活页 export，含义由新字段声明。
- 新增（仅离线写）：`source.mode = "offline-layout"`、`source.evidenceSchema =
  "boardwise-layout-plan"`、`source.layoutSha256`、`source.coverageComplete = false`。
- `wireOps[*].primitive_id` 由适配器给**布局内稳定 id**（`layout:seg:<index>`），并在
  `source.idKind = "layout-index"` 声明它不是宿主 primitiveId。
- ChangePlan 版本仍是 `1`：新键只在离线时出现，旧计划 `load→dump` 逐字节不变。
- **apply 拒绝**：`_cmd_edit_apply` 在 `_open_cli` 前检查 `source.mode == "offline-layout"` →
  exit 5「离线布局计划可读、不可执行」。这条是负控，不是可选。

### 4.4 复用函数（文件:行，精确到签名）

| 函数 | 位置 | 输入 → 输出 | 在离线链中的角色 |
|---|---|---|---|
| `moveblock.on_grid` | `moveblock.py:1197` | `float → bool` | 网格判断，原样 |
| `moveblock.resolve_group` | `:1253` | `(geometry, names, pins) → list[Part]` | 位号→Part，adapter 供 geometry |
| `moveblock.check_grid` | `:1291` | `(group, dx, dy) → None` | 原样 |
| `moveblock.plan_wires` | `:2021` | `(geometry, group, pins, dx, dy, *, ...) → list[WireMove]` | **wireOps 唯一生产者** |
| `moveblock.check_target_free` | `:2546` | `(geometry, group, dx, dy, *, wire_ops=...) → None` | 目标位/包围盒，原样 |
| `moveblock.plan_islands` | `:2684` | `(live_map, group, pins) → list[PlanIsland]` | live_map 由下一条派生 |
| `readability.derive_netlist` | 被 `moveblock.py:4076-4077` 使用 | `(LayoutPlan, profiles) → {(ref,pin): net}` | 离线网表，**不手填** |
| `moveblock.wire_op_from` | `:3048` | `WireMove → PlanWireOp` | 行转换，原样 |
| `moveblock.layout_after_move` | `:3249` | `(before, plan, *, wire_indices, pin_tips, ...) → LayoutPlan` | after 投影 |
| `moveblock.review_move_after` | `:4039` | `(before, after, circuit, presentation, profiles, ...) → MoveAfterReview` | after 判定 |
| `agentadjusted.build_after_proof` | `agentadjusted.py:659` | `(plan, input_doc, plan_path) → dict` | after-proof |
| `agentadjusted.verify_after_proof` | `:728` | `(plan, proof, plan_path) → None` | 复核 |
| `drawapply.posed_pin_offsets` | `drawapply.py:454` | `(profile, rotation, mirror) → {pinNumber:(dx,dy)}` | **pinTips 唯一生产者** |
| `layoutplan.LayoutPlan.load` | `layoutplan.py:517` 类 | `path → LayoutPlan` | 输入 |

**两个实际消费者等价性**：同一 `plan_wires`/`check_target_free`/`wire_op_from` 同时服务
（a）新离线分支与（b）旧活页分支；等价性以「同一几何、同一 group、同一 delta 产出相同
`WireMove` 列表」为断言，`tests/test_037_moveblock.py` 的既有夹具即对照物。after 侧同一
`layout_after_move`/`review_move_after` 同时服务离线与既有 700T 路径。

**旧 live monkeypatch 调用序冻结**：`tests/test_037_moveblock.py`/`test_700t_after_proof.py`
对 `doc.list→sch.geometry→sch.netlist→sch.component_pins→export` 的断言不改；离线分支不调用
bridge，故该序只在 `--layout` 缺席时存在。

**回退**：`--layout` 是可选参数；删除新文件与新分支即回到现状，v1 路径无行为变化。

### 4.5 身份/覆盖规则（不得伪造）

1. LayoutPlan 的 `target.projectUuid/boardUuid/pageUuid` 为空时，工作单与计划一律写
   `null` + `coverage.complete=false`，**不得**填 `test`/`test2` 或 V4 的 pageUuid。
2. `--page-box` 缺失即拒绝：after-input 的 `pageBox` 是必填键（`agentadjusted.py:375`），
   LayoutPlan 不存页框（实测诊断文件无 `pageBox` 键）。
3. 多板项目且 `board_uuid` 为空 → 拒绝（无法判定属于哪块板）。
4. 原 `LayoutPlan.route` 只作为输入来源事实保留；新工作单与新 ChangePlan 必须写
   `route="agent-adjusted"`，不得留空，也不得把输入的 `automatic` 冒充为本批决策路线。

### 4.6 兼容矩阵

| 维度 | 取值 | 离线行为 |
|---|---|---|
| 证据来源 | V4 / live / offline | V4 与 live 原样；offline 新增 |
| 容器 | `.epro2` / `.eprj3` | 不读容器，只读 LayoutPlan；容器信息缺失即 `unavailable` |
| 板数 | 单板 / 多板 | 单板可；多板且 boardUuid 空 → 拒绝 |
| 器件 | 普通 / CBB | 普通可；CBB 实例（CircuitSpec 标记）→ 首版拒绝，列待裁 |
| 计划版本 | v1 / v2 | 离线只产 v1 平移；v2 旋转留待后续（需 body box 与 file 角） |
| 附件 | attachments / wirePaths | 首版**拒绝**含 `attachmentDecisions`/`wireRoutes`/`wirePaths` 的工作单，理由：附件 id 只有活页有 |

### 4.7 Negative control（每条都必须红）

| # | 注入 | 期望 |
|---|---|---|
| N1 | `inputHashes.layout` 改一位 | exit 5，指出 hash 不符 |
| N2 | 工作单写 `pageUuid:"test"` | exit 5，离线工作单不得有宿主身份 |
| N3 | 异网 T（在 group 引脚中段加一段异网线） | `plan_wires` 拒绝，exit 5 |
| N4 | 目标位压另一器件本体 | `check_target_free` 拒绝，exit 5 |
| N5 | 删 profiles 中某 symbol | exit 2/5，指出缺 profile |
| N6 | after-input 的 `wireOps[*].pointsBefore` 改一点 | `layout_after_move` 拒绝 |
| N7 | 删 `<stem>.after.json` 后 `edit apply` | exit 5，且不打开 bridge |
| N8 | 旧 live：`test_037_moveblock` + `test_700t_after_proof` | 182 条全绿、调用序不变 |

### 4.8 变异设计（红→绿）

- **M1**：把 `moveblock.layout_after_move` 的 points 逐点相等检查改成「前缀相等」→ 新测试
  `test_after_points_identity` 必须红；`cp` 备份 + sha256 还原后绿。
- **M2**：在适配器里给 `part.x` 加 5 → `check_target_free` 或 after identity 必须红；
  还原后绿。
- **M3**：让 `propose_layout_move` 把 `evidenceSchema` 写成 V4 常量 → 断言
  `work["evidenceSchema"] == "boardwise-layout-plan"` 与 `identity.pageUuid is None`
  必须红；还原后绿。
- 还原一律 `cp` 备份 + sha256 比对，禁用 `git checkout --`。

### 4.9 为什么不是第二套 planner（逐条）

- 规划判定全部由既有 `plan_wires`/`check_target_free`/`plan_islands` 产生；新增的
  `layoutgeometry.py` 只把 LayoutPlan **投影**成这些函数已有的 geometry 访问面
  （`occupied_points`/`is_free`/`ObstacleField`/`avoid_from_geometry`/`blocked_boxes`/
  `sheet_ids`/poses），不产生任何坐标决定。
- wireOps 只由 `plan_wires` → `wire_op_from` 产生；pinTips 只由
  `drawapply.posed_pin_offsets` 产生；网表只由 `readability.derive_netlist` 产生。
- after 只由 `layout_after_move` + `review_move_after` + `build_after_proof` 产生。
- 不新增 executor、不新增 route 词汇、不新增 apply 路径（离线计划被 apply 拒绝）。

### 4.10 DSH 默认不新增工具的理由

现有 DSH 工具面没有包装 `draw move-propose` 或 `edit plan --move`，本批不新增工具；
先在无 harness 的 pytest 中验证 CLI、来源与 after 合同，后续若需要只做薄 argv 适配。
`tests/test_dsh_plugin_sync.py` 必须纳入聚焦验收，交卷写明不扩工具面的理由。

---

## ⑤ 纪律与红线

- 零实现、零生产试探、零真机、零 daemon、零 git 写/删除/restore、零全量 pytest、零额外子代理。
- 合同不确定处一律进「待裁」，不得写成既定事实；尤其：适配器访问面是否足以等价于宿主
  geometry、CBB 判定、`source.mode` 是否会破坏旧 `load→dump`。
- 本批不夹带 SEC_SW 布局修复、LED_K、页框或 LCEDA。
- 长命令带超时、单进程。

---

## ⑥ 预算与交卷格式

- 实现批：≤40 步 / 30 分钟，先跑 182 条基线，再跑新测试与变异。
- 交卷必须带：命令原文 → 汇总行 → 差异；本批未解决红项不得写「完成」。

---

## 主审裁决（2026-12-06，覆盖设计稿的对应待裁）

1. 适配器可以产出既有 planner 能消费的 geometry 视图，但所有布局索引导出的 id 必须同时以
   `source.idKind="layout-index"` 声明；不得写成宿主 primitiveId。`moveblock` 既有函数体不改，
   只有访问面确实不足时才允许增加一个新的只读协议入口。
2. 离线来源字段放在 `PlanSource`，因为它们描述输入出处而非目标画布；旧 JSON 逐字节不变。
   apply 除 `mode=offline-layout` 外，还必须把 `idKind=layout-index` 或真实
   `evidenceSchema=boardwise-layout-plan` 当作独立拒绝锚，防止删掉 mode 绕过。
3. CBB 首版具名拒绝；`coverage.complete=false` 不是放行未知语义的理由。
4. v2 旋转、attachments/wirePaths 不同批，首版只允许 v1 平移。
5. 首版不新增 `--board`：目标为多板或板身份无法判定时拒绝；未知身份写 null 且
   `coverage.complete=false`，不得猜测单板或宿主页面。
6. 真实 LayoutPlan 的 `kind` 是 `boardwise-layout-plan`（没有 `/1`）；工作单、计划和
   `evidenceSchema` 一律按真实值写。`pageBox` 的 hash 取规范 `X0,Y0,X1,Y1` 文本的 UTF-8
   字节，不伪装成文件路径 hash。
