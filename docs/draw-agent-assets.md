# 绘制线资产架构与复用清单

> **用途**：这是绘制线后续开发的**复用入口和资产边界**，不是新一轮自动布局路线。
> 开工先读本文，再决定是否需要新工具；能复用就不新写。新增/修改命令、合同、动作、
> 检查规则或证据时，必须同步更新本文和 `tests/test_doc_claims.py` 的对应声明钉。
>
> **当前路线**：**agent 判断功能关系与局部调整，编译器提供基础摆放/接线和检查。**
> 编译器不替 agent 决定最终布局，也不以全局最优为目标。

## 0. 开发前必读与记账规则

1. 通用纪律读根 [`AGENTS.md`](../AGENTS.md) 与 `boardwise` skill；绘制裁决读
   `boardwise-draw` skill。任务派单入口仍是 [`tasks/draw-line.md`](../tasks/draw-line.md)。
2. **先查本文的资产表，再写派单。** 派单必须写明：复用哪个现有资产、它为什么
   不够、只补哪一层薄缺口。禁止绕开资产盘点另起第三套模型、布局器、网表语义或
   真机执行器。
3. 所有 agent 局部调整记 **`agent-adjusted`**；编译器生成记 `automatic`，历史重放记
   `reference-replay`。三者不得混账。`route` 只说明来源，不证明图好。
4. 本文所列“已有”指**仓库中存在代码/合同/测试或证据**，不等于当前混合工作树
   已经验收，也不等于已发布。具体批次仍需核当前 SHA、测试和适用边界。
5. 新旧事实冲突时：**CircuitSpec 的电气事实、宿主回读、实际 pin 几何优先**；
   几何 hash 只证明“没动”，不证明“能看”。没有新的独立视觉，不得把旧判废图当基准。

## 1. 资产总图：已有的 agent 主链与辅助链

```text
电气事实 / 宿主回读
  ↓
draw explain、v4-facts、doc.list、geometry、component_pins、netlist、render
  ↓
AI：判断功能组、必须共岛的拓扑、拆/接/局部移动及停止条件
  ↓
draw move-propose（语义理由 → agent-adjusted work order）
  ↓
edit plan --move（工作单一致性检查 → ChangePlan）
  ↓
moveblock：目标空闲、导线重画、逐脚后置条件、netlist identity
  ↓
edit preview / edit apply（经授权才写）
  ↓
sch.netlist + draw lint + export.render + 独立逐岛视觉
```

辅助链 `draw propose / draw compile / draw plan / draw apply` 可以产生初始草稿，
**不是这条 agent 主链的替代品**。编译失败时返回的 `recovery.route="agent-adjusted"`
和 `boardwise edit plan --move` 应该接入上面的主链，而不是被忽略后继续扩自动算法。

## 2. agent 可直接复用的工作单与局部操作资产

| 资产 | 已有实现与证据 | 能做什么 | 边界与当前缺口 |
|---|---|---|---|
| **`draw move-propose`** | [`engines/agentadjusted.py`](../src/boardwise/engines/agentadjusted.py)、[`cli.py`](../src/boardwise/cli.py)、[`commands/draw.py`](../src/boardwise/commands/draw.py)、[`test_agentadjusted.py`](../tests/test_agentadjusted.py) | 从 V4 evidence、designators、grid delta 和语义理由生成 `boardwise.agent-adjusted-move/1` 工作单；`nextCommand` 指向既有 `edit plan --move`；目标空闲与网表一致仍标为未证明 | **不是布局器，也不执行写入。** `recompile-with-locks` 只适用于 direct move 被附件拒绝后的特定场景，且要求整 module 成员、合法旋转、非镜像；不能拿它解决任意拆/接或镜像问题 |
| **`edit plan --move --work-order`** | [`test_591_work_order.py`](../tests/test_591_work_order.py)、[`docs/draw.md`](./draw.md) §「The work order becomes a ChangePlan input」 | 在打开 bridge 前核工作单 schema、`mode=agent-adjusted`、`status=proposed`、器件组与 delta；生成带 `route="agent-adjusted"` 的 ChangePlan | 工作单只是声明一致性检查，**不是质量证明**。仍需 moveblock 和 live guards |
| **离线 `isolate_part` / `attach_part` 数据 API** | [`engines/islandedit.py`](../src/boardwise/engines/islandedit.py)、[`test_islandedit.py`](../tests/test_islandedit.py)、[`evidence/islandedit/SUMMARY.md`](../evidence/islandedit/SUMMARY.md) | agent 已决定目标后，把器件从非 core 源岛隔离为新功能岛或接回同组目标岛；清理过期 attachment，保留 module.parts，复用结构与 archipelago 校验 | **只有引擎 API，没有 CLI/自动布局/画布写入。** 必须处理 core、owner 依赖、重复件、跨 group 和 seriesBranches 拒绝；传 `circuit=` 才运行完整网表关系校验，未传只有结构半段 |
| **`moveblock` 整块移动** | [`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`test_037_moveblock.py`](../tests/test_037_moveblock.py) | 组解析、grid 检查、目标空闲、内部线平移、边界线正交重画、`postcondition_problems`、逐脚网表身份 | 宿主不会替移动件拖动旧导线，所以必须重画。带 label/netflag 附件的边界线会拒绝；跨 pin T、未知/重复位号、off-grid 也会拒绝。**没有通用的 isolate/attach 语义操作** |
| **`move-block attachmentOps` 数据合同** | [`core/changeplan.py`](../src/boardwise/core/changeplan.py)、[`test_700r_attachment_move_contract.py`](../tests/test_700r_attachment_move_contract.py)、[`700R 任务书`](../tasks/700r_attachment_move_contract.md) | 用版本化行陈述 netlabel/netflag 的 `keep` / `move-with-group`、所属 wireOps、原/目标位置与姿态；reader/builder 同责校验，旧计划缺省字节不变 | **合同本身不是移动能力。** 700S1/S2 已补离线规划与 after，700T 已接执行；无有效 after-proof 时 apply 仍零写拒绝 |
| **700S1 附件清单与受守卫导线规划** | [`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`test_700s_attachment_move_plan.py`](../tests/test_700s_attachment_move_plan.py)、[`700S1 任务书`](../tasks/700s_attachment_move_plan.md) | `plan_attachments` 从合成 sch.geometry 生成附件行；`keep` 保留固定远端，`move-with-group` 平移一脚一直 stub 一末端附件；`plan_wires` 重算期望行，手造 ops 不能绕过其它脚/T/覆盖检查 | **只有两种简单形状的离线规划。** 700S2 已有 after；page_pins 空表也算未覆盖，700T 的执行仍需 after-proof 与 live 回读 |
| **700S2 LayoutPlan after 与完整离线检查** | [`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`engines/readability.py`](../src/boardwise/engines/readability.py)、[`test_700s2_move_after.py`](../tests/test_700s2_move_after.py)、[`test_700s2_collinear.py`](../tests/test_700s2_collinear.py) | `layout_after_move` 按显式 id→索引映射投影器件、导线、附件和所属文字；`review_move_after` 比较全页派生网表/wired 状态并跑 readability 与显式 `collinear_wire_overlaps`；受影响线附件必须全覆盖 | **只有离线 after，不是视觉通过或执行能力。** 旧 check 不自动增加 180° 规则；受影响线 junction、无 wire 直接脚附件仍拒绝，700T 才接 apply |
| **700T 工作单、after-proof 与受守卫执行** | [`engines/agentadjusted.py`](../src/boardwise/engines/agentadjusted.py)、[`engines/moveblock.py`](../src/boardwise/engines/moveblock.py)、[`cli.py`](../src/boardwise/cli.py)、[`test_700t_after_proof.py`](../tests/test_700t_after_proof.py)、[`test_700t_attachment_apply.py`](../tests/test_700t_attachment_apply.py)、[`test_700t_v4_wire_attr.py`](../tests/test_700t_v4_wire_attr.py)、[`test_700t_netflag_replacement.py`](../tests/test_700t_netflag_replacement.py) | 工作单携带附件决定与 after-input；live planner 生成附件行和 `plan.after.json`，apply 重算 proof 后按 parts→删线→附件→重画→回读执行；支持 netflag delete+place_power、V4 wire-attr 换 id 和边界线 `wireRoutes: straight` | **仅限已验证形状。** 无 wire 直接脚附件、受影响线 junction 和 wire-attr move-with-group 仍拒绝；replacement 必须同 net/to/rotation/glyph 且唯一，额外增删不通过，P5 未验收 |
| **`edit preview / edit apply`** | [`cli.py`](../src/boardwise/cli.py)、[`core/changeplan.py`](../src/boardwise/core/changeplan.py) | ChangePlan 预览、前置条件、执行、回读、后置条件与失败保留现场 | 写操作必须另获授权、工程白名单和 pageUuid；plan 可执行不等于视觉通过 |
| **位姿-only `sch.modify_primitive`** | bridge 动作目录与 [`docs/bridge.md`](./bridge.md) | 在受控局部调整中修改器件位置/旋转/镜像，不修改 BOM 属性 | 只写位姿；移动后导线仍需 moveblock 等机制处理，不能假设宿主会保持连接 |
| **ATTR `sch.move_attribute` / `PlanAttributeMove`** | [`core/changeplan.py`](../src/boardwise/core/changeplan.py)、[`test_534r_attribute_moves.py`](../tests/test_534r_attribute_moves.py)、[`tasks/shared-platform.md`](../tasks/shared-platform.md) §053R/053U | 对 reference/value/net ATTR 做受控坐标、rotation/alignMode 调整；version 2 可在 wire/net 上控制重复网名可见性 | 必须唯一解析父图元和实际行，完成探针核对；不能清空网名或隐藏必要的可见去向。V3 已停止支持，真机以 V4 为准 |
| **`draw explain`** | [`commands/drawexplain.py`](../src/boardwise/commands/drawexplain.py)、[`test_652_draw_explain.py`](../tests/test_652_draw_explain.py) | 离线只读 `--summary`、`--net`、`--part`、`--from/--to`；查询同网/串联/并联/无关系/未知，支持 source-id 与多板 `--board` | 是 agent 的事实查询，不是布局决策器。`unknown` 和 unproven 不得被改写成已连通 |
| **`draw v4-facts`** | [`engines/v4facts.py`](../src/boardwise/engines/v4facts.py)、[`cli.py`](../src/boardwise/cli.py) | 从 V4 folder project 提取页证据、电源轨、接口、开放问题，可派生 CircuitSpec、PresentationSpec seed、profile book | seed **不是功能分岛**；跨页连通、方向、电压和总线成员仍需 agent 判断，不能自动补齐 |

### 当前主路径应优先复用哪一个？

局部移动优先顺序：

1. `draw move-propose` 写语义工作单；
2. `edit plan --move --work-order` 生成 ChangePlan；
3. `moveblock` 判目标与逐脚后置条件；
4. 经授权才 `edit apply`；
5. `sch.netlist` / `draw lint` / `export.render` / 独立视觉。

**只有这条链无法表达时，才讨论新工具。** 例如当前没有通用 `isolate` / `attach`
命令，不能用 `moveblock` 的成功移动冒充语义拆岛/接岛已完成。

## 3. 数据与执行合同：必须复用，不能另造模型

| 合同 | 职责 | 使用边界 |
|---|---|---|
| [`CircuitSpec`](../src/boardwise/core/circuitspec.py) | 器件、网、NC、开放接口、连接等**电气事实** | 不塞功能分岛、阅读方向或视觉偏好；开放接口需要显式事实，而不是让几何器猜 |
| [`PresentationSpec`](../src/boardwise/core/presentationspec.py) | 功能模块、islands、mainPaths、旗/文字/侧向等**表达语义** | 是 agent 的语义输入，不是让编译器无限扩算法的许可证；多 group assembler 仍未实现 |
| [`LayoutPlan` / `PageLayoutPlan`](../src/boardwise/core/layoutplan.py) | 器件、导线、旗、标签、文字、岛戳、几何/provenance | 可用于机器检查与预览；`draw plan --layout` 只接受 PageLayoutPlan，单 module candidate 走 candidate 路径 |
| [`ChangePlan`](../src/boardwise/core/changeplan.py) | 受守卫局部变化、pre/postconditions、route、工作单关联 | 是 automatic 与 agent-adjusted 的共同执行合同，不应再建第二套 move executor |
| `PlanIsland / PlanMove / PlanWireOp / PlanAttachmentOp / PlanAttributeMove` | 组移动、导线操作、附件去向、ATTR 操作 | 属于 ChangePlan 的局部操作，不是新的功能分岛模型；`PlanAttachmentOp` 有 700R 合同、700S1 简单规划、700S2 离线 after 和 700T 受守卫执行；无有效 proof 仍拒绝 |
| [`SymbolProfile`](../src/boardwise/core/symbolprofile.py) | 实测 body、pin tip、方向、长度、文字锚、合法姿态 | 必须实测并做方向一致性校验；raw Rotation 与 body/tip 冲突时以几何事实为准 |
| [`NativeSymbolArt`](../src/boardwise/engines/svgpreview.py) | 按 `symbol_ref + rotation + mirror` 注入实测原生 SVG | **独立于 SymbolProfile**。精确姿态缺失时 renderer 拒绝同符号部分回退，不能把方框当原生图 |
| `route = automatic / reference-replay / agent-adjusted` | 记录来源 | 不是质量等级；agent-adjusted 仍须全部 guard 与视觉验收 |

## 4. 回读、渲染与证据资产

| 资产 | 用途 | 必须遵守的限制 |
|---|---|---|
| `doc.list` | 工程、板、页身份和活动焦点 | R1 先核工程名、uuid、页名和现场，不能只靠拓扑相似度 |
| `sch.readback` | 页内器件与关键属性 | `unreadable/problems` 非空时不能继续当可靠输入 |
| `sch.geometry` | 器件、导线、文字、图幅、bbox | 有些段可能不可用；缺读数不能当“没有” |
| `sch.component_pins` | 实测 pin 坐标、编号、名字、Rotation、PinLength | profile 标定的基础，可与 body/tip 推导交叉验证 |
| `sch.netlist` | 编辑器自己的工程级网表 | 不用字符串网表代替逐脚分区；注意工程级视角与 host 自动命名 |
| `export.render` | 宿主文档 PNG/SVG/PDF，最终视觉证据 | 传 pageUuid；viewport screenshot 不能代替 document render |
| `sys.get_document_source` | 页源记录与图幅补充事实 | 可能截断，截断处不得解释为属性不存在 |
| `canvas.highlight` | 给 agent 标出待审器件/区域 | 先核当前焦点和 uuid 解析结果 |
| [`svgpreview`](../src/boardwise/engines/svgpreview.py) | 离线 LayoutPlan 诊断预览、文本/keep-out/native art | 默认 body/pin 是诊断层，不等于宿主外观；缺 native art 或文字锚时不得称完整视觉 |

### 可直接学习的历史证据

- **agent 工作单闭环**：[`test_agentadjusted.py`](../tests/test_agentadjusted.py)、
  [`test_591_work_order.py`](../tests/test_591_work_order.py)。它们证明语义理由可以成为
  ChangePlan 输入，而不是一段无人消费的注释。
- **P44 人工/agent 联合座位**：[`evidence/548J/wifi-canvas/agent-adjusted/RULES.md`](../evidence/548J/wifi-canvas/agent-adjusted/RULES.md)。
  重点是按真实宿主脚侧和功能组联合摆放，供电/回流/文字/宿主路径一起验收；**不是**复制坐标。
- **P42 native art 提取与 manifest**：[`evidence/548P42/README.md`](../evidence/548P42/README.md)。
  可复用“原生组提取、去人工 ATTR、逐脚与来源 hash、限定姿态等价证明”的方法。
- **P108 独立验收**：[`evidence/548P108-independent/README.md`](../evidence/548P108-independent/README.md)。
  有独立重编、逐脚负控、native 载体拒因和缺精确姿态判废，是“机器 ok 也不能交付”的完整样例。
- **moveblock 边界与 P47 附件问题**：[`test_037_moveblock.py`](../tests/test_037_moveblock.py)。
  说明移动件必须重画导线，label/netflag 附件不能被当成普通远端点。
- **700Q 反例**：[`evidence/700q/direction-fix/REPORT.md`](../evidence/700q/direction-fix/REPORT.md)、
  [`evidence/700q/end-tap/MAIN-REVIEW.md`](../evidence/700q/end-tap/MAIN-REVIEW.md)。
  前四行方向事实修正确实有效；继续扩 attachment 自动座位仍产生短接并回滚。
  **这是自动优化越界的反例，不是质量基准。**
- **P5 agent 功能分解决策与初摆反例**：[`docs/p5-agent-decision.md`](./p5-agent-decision.md)。
  分压 `R7/R8` 与驱动 `U4/R9` 的拆分和合并无 attachment 对照均被视觉/硬拒否决，
  说明拆/接必须先由 agent 判断并逐次看图，不能用 compile ok 代替功能验收。
  后续 R8 裸改 LayoutPlan 坐标还产生多网短接，**禁止绕过 moveblock 的附件和逐脚后置条件**。

## 5. 编译器与检查器的正确位置

### 5.1 编译器只保留辅助职责

- `draw propose`：把意图提成 PresentationSpec 草稿，不能替 agent 决定功能拓扑；
- `draw compile`：生成初始候选与具名拒因，`ok=True` 只说明存在合法候选；
- `draw plan`：把候选变成受守卫的 ChangePlan，不是额外的美学评分；
- `draw apply`：执行已有 ChangePlan 并回读，不替 agent 决定拆/接/停止；
- `islandlayout / drawcompiler / pagecompiler`：基础摆放、辅助接线和具名拒绝，
  不再作为 agent 的主决策器；
- `draw islands propose` / `serviceGroups` / `mainPaths`：是语义表达入口，
  不能被宣传为已经解决所有功能拓扑或任意三脚 attachment。

**停止原则**：不再以“覆盖所有方案”为目标扩姿态梯、路由梯、评分层和 attachment 特例。
需要瘦身的算法先列调用面、公开合同、旧证据和测试，再决定保留、降级或删除；
不能为了简化而一刀切破坏旧 ChangePlan 与已验收页。

### 5.2 检查器是硬边界，不是优化目标

当前可复用的检查主要来自 [`readability.py`](../src/boardwise/engines/readability.py)、
`derive_netlist`、`draw lint`、`moveblock.postcondition_problems` 与 apply 的范围守卫。

| 问题 | 当前资产与口径 |
|---|---|
| 器件与器件重叠 | body/pin 几何和 occupied 检查，不能放过 |
| 导线穿器件/旗标本体 | `wire-through-body` / `flag-body-on-wire`，不能放过 |
| 文本、网络标签、位号、值重叠 | `text-overlap`、host row 与 `pin-text-press` 等；不能用隐藏文字冒充修复 |
| 导线压在引脚线上 | `wire-on-pin-line`，不能放过 |
| 未声明 T 结/错误短接 | `undeclared-junction` 与逐脚分区，不能放过 |
| NC 误接、声明脚漏接 | `nc-pin-connected` / `required-pin-not-connected`，不能放过 |
| 越出图幅/标题栏禁地 | `out-of-page` 与 pageframe keep-out，不能放过 |
| 网名竖排/载体不对 | `name-row-vertical`、`native-label-off-carrier`，不能放过 |
| 90° 无结点穿插 | `_proper_crossing` 可以识别；当前部分 island 编译还用 soft floor 限制比例，**agent 主导的新口径应把无结点 90° 穿插当诊断，不为零交叉绕大图；变更前必须单独裁决，不能静默放宽** |
| 180° 共线重叠 | 必须作为硬错误。700S2A 的 `collinear_wire_overlaps` 已覆盖异网/同网/反向/自回叠正反例，并由 move-after 显式合并；**旧 `readability.check` 不自动调用，不能宣称所有既有编译入口都有这道闸** |

特别提醒：endpoint 落在另一网导线上与 90° 穿插不是一回事；未声明 T 结必须拒绝。
同名不等于可以任意共线，异名也不等于 90° 就短接，最终要看铜连接和 junction。

## 6. 当前明确不能宣称已经有的能力

1. **没有通用 `isolate` / `attach` 命令**能把器件按语义安全拆成新岛或接回宿主岛；
   `moveblock` 的移动与 netlist identity 是必要基础，但不是完整语义操作。
2. **没有完整的一条 agent 循环命令**自动完成 inspect → 拆/接 → check → render。
   当前应该先用现有小命令组成短循环，而不是再写第二套 executor。
3. **多 group archipelago assembler 未实现**。单 group island 可编译不代表多 group 页面已支持。
4. **NativeSymbolArt 不是所有符号/姿态的现成库**。每份 art 必须有精确姿态来源或限定等价证明。
5. **180° 共线硬闸目前只由 move-after 显式调用**，不能仅凭函数存在就宣称旧 `check()`、
   所有编译入口或真机回读已自动覆盖；其它入口需要各自显式接入与反例。
6. **`recompile-with-locks` 不是通用局部移动方案**：要求整 module 成员，且镜像/非 360 旋转等会被拒绝。
7. **编译 ok、ChangePlan 可执行、route=agent-adjusted、逐脚全通，都不等于视觉通过。**
8. **700R/700S1/700S2/700T 已有附件合同、规划、after 与受守卫执行**：只覆盖已验证的
   两种简单形状、netflag replacement、V4 wire-attr replacement 和边界线 `straight`；无有效
   after-proof 仍拒绝，受影响线 junction 与无 wire 直接脚附件未支持，P5 交付图未验收。

这些缺口要派单时，先写清“现有资产为何不足”，不得把缺口重命名为新框架来绕过。

## 7. 后续开发的标准动作

### 7.1 开始一个绘制任务前

- [ ] 已读 `boardwise` / `boardwise-draw` skill 与本文；
- [ ] 已用 `draw explain` / V4 facts / 宿主回读确认电气事实，不从旧图猜；
- [ ] 已写出必须共岛的功能拓扑和允许拆出的附属件；
- [ ] 已在资产表选择现有工作单、局部操作、检查和渲染路径；
- [ ] 若主张新工具，已写清现有资产为什么不能完成，以及只补哪一层；
- [ ] 已定义“够读即停”的条件，而不是全局最优目标。

### 7.2 做一次 agent 调整时

- [ ] 先存 before：geometry、netlist、render、必要的 pin/profile hash；
- [ ] 用 `draw move-propose` 写语义工作单，或说明为什么现有工作单不适用；
- [ ] 用 `edit plan --move --work-order` / ChangePlan 执行受守卫变化；
- [ ] 重新检查目标空闲、逐脚身份、重叠、180° 共线、未声明 T、NC 与图幅；
- [ ] 重新 `export.render`，由 agent 逐岛判断功能、同类一致性、绕线和标签方向；
- [ ] 记录 `agent-adjusted`、after 证据和未解决项；达到“够读”就停止。

### 7.3 完成或停止一批时

- [ ] 编译/检查、逐脚、视觉三项分开报，不能互相替代；
- [ ] 没有把 90° 无结点穿插误报成短接，也没有把 180° 共线或未声明 T 放过去；
- [ ] 没有把缺 native art、缺方向/文字事实或缺 profile 说成已验收；
- [ ] 已更新本文的资产状态、边界和证据链接；
- [ ] 已更新 `tests/test_doc_claims.py` 的对应声明钉，并跑受影响测试而非默认全量；
- [ ] apply、git 写、push、发布、移动/删除均按当时授权执行，没有借文档授权代替操作授权。

## 8. 本文维护原则

- 资产新增、改名、退役或边界变化时，先改本表再宣传能力；
- 每条“已有”都应有源码/测试/证据链接，不能只写口号；
- 每条“没有”都要能由反例或 named refusal 复核，不能把未评估写成不支持；
- 旧证据只说明当时能力，不自动覆盖当前混合工作树；当前状态以实际 SHA、测试和回读为准；
- **复用优先于新造，agent 判断优先于自动优化，检查器负责拦住坏图而不是追求美图。**
