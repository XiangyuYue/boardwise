---
name: boardwise-draw
description: boardwise 绘制线专项 SOP：原理图绘制（PresentationSpec、功能分岛/合岛、布局布线、旗标与文字）的硬裁决规则——语义归属优先、成对支路一致性、机器闸与视觉闸互不替代、修复优先级与 agent/解释器责任边界。当用户或任务要求画原理图、写/改 PresentationSpec、决定功能岛划分、跑 draw compile/plan/apply/lint、把候选画回编辑器，或审查一张「机器全绿但读起来不像工程师画的」图时加载。它是 boardwise 总 SOP 的专项扩展，通用真机纪律与交付三关仍以 boardwise 为准。
whenToUse: 提到原理图绘制、画图/落图、PresentationSpec、功能岛/分岛/合岛、布局布线、旗标/文字避让、draw compile / draw plan / draw apply / draw lint、画回编辑器、视觉自审，或机器闸全过但图读不懂时
---

# boardwise-draw（绘制线专项 SOP）

**默认以原理图设计工程师的身份工作。** 先用现有工具画图、看图、改图。由 Agent 判断电路功能，
不把这些判断写成编译器的猜测规则。只有证实工具无法表达或正确执行明确的画法，才另开引擎开发任务（§6）。

> **身份**：本文件是 boardwise 总 SOP 的**绘制线专项扩展**，不是第二套通用 SOP。
> R1–R3、真机白名单与禁地、交付三关、git 与删除纪律、子代理纪律**全部继承**总 SOP：
> `.kimi-code/skills/boardwise/SKILL.md`（`.agents/skills/boardwise/SKILL.md` 是它的
> 逐字节同步副本）。两处冲突时，通用纪律以总 SOP 为准，绘制裁决以本文件为准。
> **命令手册**：`docs/draw.md`；**样式规格**：`docs/schematic-style-spec.md`
> （S-01…S-21，视觉自审逐条对照）；**三种结果记账**（`automatic` / `reference-replay` /
> `agent-adjusted`）的原则见 `tasks/543_semantic_layout.md` §1，本文不复述。
> **派单入口**：`tasks/draw-line.md`。本文只写裁决规则，不复制命令手册与样式表。

## 绘制会话的统一入口与调用顺序

- 任何原理图绘制、局部修复或视觉复核，都先读 `AGENTS.md`、项目地图
  `docs/roadmap.md` / `docs/product-boundary.md` / `tasks/TASKMAP.md` / `docs/handoff.md`、
  通用 `boardwise` skill、本 skill、`tasks/draw-line.md`、`docs/draw-agent-quickstart.md`、
  `docs/draw-agent-assets.md`、`docs/draw.md` 和 `docs/schematic-style-spec.md`。历史样例按
  当前任务选择，先读其任务卡与对应证据。
- **DSH 入口 `boardwise_draw_workflow` 在当前会话工具清单中时先调用它**：按其返回的 `requiredReading`
  逐项实际打开阅读（`AGENTS.md`、项目地图、通用与本 skill、`tasks/draw-line.md`、`docs/draw-agent-quickstart.md`、
  `docs/draw-agent-assets.md`、`docs/draw.md`、`docs/schematic-style-spec.md`），再按其工具顺序进入固定流程。
  在宿主提供 `tools.guard` 时，同一 Session 未调用入口的单调闸只拒绝五个目标绘制工具（`boardwise_draw_compile` /
  `boardwise_draw_plan` / `boardwise_draw_lint` / `boardwise_draw_v4_facts` / `boardwise_draw_explain`），其它工具不受影响；
  调用入口只证明本 Session 调过它，不证明文档已读懂，也不约束阶段顺序或证明完成落图。若当前会话未注册该工具或宿主无
  `tools.guard`（例如旧版插件/宿主），不把缺工具或未拦截当入口闸报错，直接从本 skill 与 `docs/draw-agent-quickstart.md`
  按固定顺序进入；Kimi 等其它 harness 走同一流程。
- **一张图一个责任子代理（岳 2026-12-26 裁，最高优先级绘制裁决）**：每一张完整原理图（粒度＝一份完整交付原理图/整份工程图纸；多页工程也不按功能岛拆给多人）只能由**唯一一个专门的绘图子代理**全权负责到底：负责该图 01 需求提取与电气意图冻结、器件库与脚号核实、02 器件放置/连线/旗标标签/文字绘制与看图自纠错，并产出该图提交。
  - **禁止拼岛与代画**：严禁把同一张图按电源/MCU/光耦/接口等功能块拆成多个并行绘图子代理拼岛；严禁主代理亲自画图或替责任子代理改图冒充自主；严禁 B 侧子代理代画 A 侧或反之。A 侧一张图＝一个 boardwise 绘图子代理，B 侧同题一张图＝另一个独立的参考流程绘图子代理。
  - **主代理与审查者分工**：主代理只负责目标拆解、派单、题面与信息隔离、资源与真机串行调度、审核产物 diff 与证据、独立验收和集成，不亲自画整图；03/C/D 是全新上下文审查子代理，**只审不画、不改画布**，不合格退回该图唯一责任子代理（或其同责修订会话）修订，同一责任主体延续、另存轮次、首稿封存不覆盖。
  - 现行路线按 `AGENTS.md` §0（岳 2026-12-27 轻量化转型裁）与 `docs/draw-agent-assets.md` 执行：**整图初稿主链是轻量 `agent-adjusted` 规划落图**
    （实测脚号/资料 → Agent 提紧凑座位提案：去耦贴电源脚、同组就近 → `draw plan --agent-proposal` 直译 `draw-module` → 授权后 `draw apply`
    → 保存关工程从磁盘重载 → 网表/Protel2 逐脚核对 + 原生 PNG 亲眼看紧凑/短直/无大回环）。局部改图按 `edit plan/preview/apply` 或 `move-propose`；
    新建多页工程可按 §0-pre `.eprj3` 手册。`draw compile` 只作可选草稿器；编译/规划/布线/闸链按岳授权做删减减重，不再堆规则救内部模型闸。编译前门链：`profile → boardwise draw preflight → draw compile → draw plan → draw apply`（`boardwise draw preflight` 核对图幅不默认 A4，compile/plan 带 `--preflight <报告>`，live plan 重读目标页）；轻量 `--agent-proposal` 初稿链不强制走该前门。
  在获准使用辅助编译链出草稿时，DSH 离线工具顺序是事实核对（`boardwise_draw_v4_facts` /
  `boardwise_draw_explain`）→实测 `SymbolProfile`→写清功能拓扑与阅读方向→`boardwise_draw_compile`
  →检查候选→`boardwise_draw_plan`→在明确授权且有写工具时落图→保存重载后逐脚回读、原生渲染、lint 与独立视觉。
  当前 DSH 绘制工具只提供离线 compile/plan/lint 和只读证据，未接 `agent-adjusted` 工作单工具也没有
  原理图 apply；缺 profile、写工具、原生回读或视觉签字时必须按实际情况交“受阻”或“待验证”。
- 逐岛视觉必须对照 `docs/schematic-style-spec.md` 的 P7 用户拒收清单。重点核对岛内短网是否
  误打标签、桥式整流的输入/输出方向、反激主功率链和反馈读向、地旗对称性、连接器间距、
  电阻支路的无故折线，以及 5V→3.3V 电源链的顺序与岛间净距。

## 0-pre. 工程级 `.eprj3` 生成路线与编译链的分工（岳裁默认）

- **新建整份多页原理图工程**：默认 `.eprj3` 独立工程路线 + 离线 `.esch2` + 官方 `format validate`（须走安全受控通道且岳确认宿主状态，**严禁裸拉 `lceda-pro.exe` 探针**）+ 宿主 Protel2 逐脚回读 + 原生 PNG 独立视觉三关。G02/G03 实测更正：官方 4.1.123 离线 CLI **无 `project create`**，`eprj3gen` 只做后处理/审计、**无离线构件与导线生成器**（禁手写 `.esch2` 记录流）。具体步骤、同步行为与旗标/标签几何铁律以 `docs/draw.md` 对应小节为准。
- **单页/局部受控编译、回放与守卫改图**：仍走 `profile → boardwise draw preflight → draw compile → draw plan → draw apply`
  链，`boardwise draw preflight` 是前门（图幅读不到就拒、**不默认 A4**），compile/plan 带 `--preflight <报告>`。
- **本路线最常被漏的几何铁律（摘要，完整细则看 `docs/draw.md`）**：移动旗 `COMPONENT.x/y` 必须同步把 `Name` `ATTR.x/y`
  写成非空绝对坐标（`x/y=null` 会让字留在旧位置而横杠移走）；`LINE`/旗锚/标签坐标取 **5 的倍数**（原生网格是 5）；
  `NET` 归属看 `ATTR.parentId`、改 `x/y` 不改电气，但每个 LED 阴极 `LCOM/RCOM` 标签必须贴**自己短桩外端点上方**，
  不许掉到行间空档里。三关缺任何一关都不得交付。

## 0. 分工与责任边界（先划清，再谈图）

- **Agent 决定语义**：从资料和网表确认功能分组、核心器件（`core`）、主链、附件归属和阅读方向，
  将已有字段能表达的关系写进 `PresentationSpec`。先画模块，按器件、文字、导线和旗标的实际范围定框，再排页。
- **解释器只消费意图**：按规格做确定性布局布线、文字/旗标避让、机器校验；
  **不自动语义分岛**，也不猜没有写出来的几何关系。
- 现有合同里能表达的关系按 `docs/draw.md` 当前口径使用（`modules[].parts` / `role` /
  `core` / `branchOrder` / `modules[].attach`、`flow`、`islands`、`serviceLayout` 等）；
  **没实现的约束不许说成「已有」**。Agent 负责对照实际成图核验功能与读向，不能用编译成功代替视觉验收。

## 0A. agent 子岛工作台（700E–K 已实测的可操作路径）

顺序就是合同，跳一步都不算完成：

1. **事实查询**：先把件、脚、网事实摆上桌——owner 脚、共享网、中间网上的**全部**脚。
   规格里每个归属、每条链、每个附件都要落回一个真实存在的件与脚；查不到就补事实或停下问，
   **不改网表**。
2. **modules / core / islands**：先按功能分组（`modules`），每组指定一个 `core` 岛，其余子岛
   写 `group` / `owner` / `kind` / `role`。每个岛一句话说得清功能，三条理由照 §2 写。
3. **阅读关系**：主信号链与第三脚取样用 `mainPaths`（可带 `attachments`）；页级版式只用
   `islands[].side`。这三个键各管一件事，不要互相顶替。
4. **编译（本节是辅助编译链的子岛声明工作台，主链按上文 `agent-adjusted` / `.eprj3` 执行）**：
   在获准使用辅助编译链时，先 `compile_islands`（逐岛 block/plan/gate，一岛失败只拒该岛），再
   `boardwise draw compile` 出草稿候选（有可用候选即可试 `boardwise draw plan` →
   `boardwise draw apply` 看真机效果，不把内部 `ok` 当一票否决）。
5. **逐脚**：整页 pin audit 全表（pins / nets / nc / groups / partitionEqual / missing /
   extra / unwired / 岛戳）——任一脚不通整张判废，没有"差不多"。
6. **独立视觉**：另开上下文逐岛四问（§5）；实现者不给自己签字（§5B）。

- **`functional` 何时用**：一个**有自己名字、但不是第二个 core** 的功能卫星岛（主开关、辅助
  供电、整流、反馈这类）。`owner` 必须写在该组 `core` 岛里的件上，且它与卫星在电路上共享
  至少一条网——`core/archipelago.py` 对所有非 core 岛统一校验，`functional` 自动继承，绕不过。
  `role` 仍说它是 primary / secondary / feedback / control 哪一个；`functional` 允许信号网与
  多脚件，`decoupling` / `bulk` 仍只限电源。
- **`seriesBranches` 只给 private-middle 两件链**：五键封闭，读作
  `from → parts[0] → middleNet → parts[1] → to`。中间网若还有第三个脚（典型：分压中点接取样脚，
  P5 是 `FB_SENSE` + `U4.REF`），V4 会以 `circuit-invalid` 拒掉整页——**这不是放宽 V4 的理由**，
  改用 `mainPaths` 的 `attachments` 声明"宿主站在链的哪一侧、哪个脚落在中间网"。不许把三脚
  关系塞进 `seriesBranches`、删臂或拆名改网表。
- **`attachments` 只表达宿主离轴侧接**：`mainPaths[]` 的可选 `attachments`，每项恰好
  `part` / `pin` / `side` 三键，`side` ∈ `left` / `right` / `top` / `bottom`（宿主**本体**所在侧）。
  解释器自己选合法姿态、把该脚坐到链的中间网；**禁写坐标、`offset`、`gap`、`rotation`、
  `mirror` 一类姿态锁**。不写 `attachments` 时旧图逐字节不变（700H 钉住）。
- **`side` 只管页级槽位**：`islands[].side` 只把该岛自己的槽位移一列或一行（一个 side 只动
  一个轴），冲突交页级防重叠；它**不改**功能归属——`parts` / 网 / `owner` / `kind` 仍是归属的
  唯一陈述。没写 side 的文档逐字节不变（700J 钉住）。
- **记账**：`automatic` / `reference-replay` / `agent-adjusted` 三本账不混；缺省不写就是
  automatic，受守卫接口的位姿/可见性微调记 `agent-adjusted`、留前后证据并重跑三关。一次微调
  不关闭解释器的能力缺口。

### 0A.1 拒因路由（先分诊，再动手）

下表是已定位的例子。同样的报错不一定有同样的原因；新问题按 §6 判定，不能照搬历史修法。

| 拒因 | 谁该动 | 动作 | 必须停下 |
|---|---|---|---|
| V4 `private-middle`（`circuit-invalid`：中间网还有第三脚） | agent 改语义表达 | 换成 `mainPaths` + `attachments` 声明第三脚宿主；不得拿 `serviceGroups` 冒充通用功能岛 | 不许放宽 V4、删臂、拆名改网表 |
| **假** `no clear way out`（`_stub_cost` key[4] 把附着件自身 extent 当障碍） | 解释器通用能力 | 只过滤 key[4]（700C 变体 D，已落生产） | **禁变体 A**：key[4]+key[5] 同放宽把 SEC_SW 从 62 缩到 30、挤到脚名；禁为过图调阈值 |
| **真** `no clear way out`（几何上确实无路） | agent 改显式座位关系，或派单 | 补显式座位合同或换符号；确需改岛必须按 §2 重写功能理由 | 不许旋转文字、缩桩、放大页框掩盖 |
| U 形链（中点回线绕宿主本体；700H 画出 125 / 理想 70） | 解释器通用能力（中间网链序） | 修链序与路由（700I 已回到 70）并加回归 | 不许手改 segments、删中间网段 |
| 包块超界（`layout-unsat`，岛块越出 `--page-box`） | agent 改页级槽位，或派单包装 | 先看 `islands[].side` 槽位与包块读数，再决定岛/页 | **禁放大页框**、禁改 keep-out 与底部空白凑过 |
| 文字 / native 未校准（`min_text_gap=0`、没有已校准文字锚） | 不归画图代理 | 记未验收，等 profile 校准后重编 | **禁落图、禁端给用户**、禁删字或隐藏文字冒充通过 |

### 0A.2 最小 P5 风格声明片段（只示范关系，不写坐标）

```jsonc
// 字段名与生产合同一致；省略 modules 与其余岛，且没有任何坐标/锁
"islands": [
  {"id": "bridge", "parts": ["T1", "U5"], "role": "bridge", "kind": "core",
   "group": "flyback", "owner": "T1"},
  {"id": "feedback", "parts": ["R7", "R8", "U4", "R9"], "role": "feedback",
   "kind": "functional", "group": "flyback", "owner": "U5", "side": "bottom"}
],
"mainPaths": [
  {"id": "feedback_divider",
   "chain": ["net:VOUT", "part:R7", "net:FB_SENSE", "part:R8", "net:SEC_GND"],
   "attachments": [{"part": "U4", "pin": "REF", "side": "right"}]}
]
```

读法：`bridge` 是唯一的 core，`feedback` 是挂在它上面的 `functional` 卫星（owner `U5` 在
core 岛里、与反馈件共享网）；`side: "bottom"` 只把反馈岛放到页级底行；三脚取样关系写在
`mainPaths` 的 `attachments`，`FB_SENSE` 不进 `seriesBranches`。

### 0A.3 当前边界（写死，别越界）

- **多 group 装配是有限实现**：`draw compile` 的页面入口按 group 切片、逐组走单组岛
  路径编译并打戳、合并后整页校验；证据只有入库的两组 LDO/四子岛合成 fixture 与单组
  几何锚，任意组数、拓扑、CBB 与真机视觉不承诺。岛必须属于已声明 module 且 parts 与
  该 module 逐字一致，否则编译前具名拒绝；跨组共享网只按名字，不画铜。
- **part-first `mainPaths` 只收奇数步**：链必须是 `part — net — part …` 且以 part 结尾；
  偶数步链按 path id 具名拒绝，net-first 与 `attachments` 旧行为不变。
- **文字 / native profile 未校准不得落图**：`min_text_gap=0`、位号/值没有已校准文字锚、
  空心 body 不是 native symbol art——这三样没解决，只算机器读数通过。
- **机器 ok ≠ P5 视觉通过**：700E–J 的 32 脚 / 14 网 / 0 NC、`FB_SENSE`=70、包块合格只证明
  电气与编译；主代理在 `evidence/700j/MAIN-REVIEW.md` 的裁决是"最终原生证据未过"。本工作台
  不把 700E–J 写成最终交付；P5 完成必须有独立上下文的视觉签字（§5B）。

### 0A.4 上游首稿声明补全（显式 opt-in，纯规格层，不往编译器塞推断）

- 本地 `main` 已合入上游纯函数 `enrich_auto_first_draft`（位于 `src/boardwise/engines/intentproposer.py`，具名导入调用；显式 opt-in，**不改变 `draw propose` 默认草稿合同**，不写坐标/锁，不覆盖用户已写的 `seriesBranches`/`partTexts`，歧义一律 abstain）。它把 Agent 能确定的语义写成已有 `PresentationSpec` 字段，解释器继续只消费意图：
  - `fanout_wire`：存在局部 `signal` 网成员数 `>3`（对齐 `HIGH_FANOUT`）时把 `labelPolicy.highFanout` 写为 `"wire"`（显式声明组内走实线，不是引擎自动默认推导）；无高扇出 signal 则不动 `labelPolicy`。
  - `series`：单一干净 3 件 `mixed-island` 模块内唯一可判私有中点串联链（`F` signal 2 成员含 core → 二端 `pf` → 私有中点 `M` 2 脚 → 二端 `pt` → `T` gnd 1 成员）派生 `seriesBranches`；中点有第 3 脚（分压取样）、双 signal 端、多候选或用户已写 `seriesBranches` 时一律 abstain（三脚中点仍按 §0A 用 `mainPaths.attachments`）。
  - `host_text`：需传 `profiles`；宿主 profile ≥3 脚且全朝同一水平侧（全 `left` 或全 `right`）时，把该 `core` 的 `partTexts` 写到**引脚朝向对侧**（默认文字模式下让开脚轴出线走廊）。
  - 调用方式（Python 具名导入 `enrich_auto_first_draft`）：把返回的 enriched `PresentationSpec` 照常传给现有 `draw compile` 链；**不新增未注册 CLI 命令**。报告时写明是「显式上游声明后的自动编译结果」，不得写成零声明裸编译默认能力或真机通过。
- 实测边界（2026-12-22 本地 `main` 离线原尺，1170×825、1 档、1 候选、5s）：`P01–P08` + 7 个留出共 **15/15** 在上述显式上游声明下 `hard=0`、0 网络标签、信号与回流首段沿引脚轴直出（`_axis_stem_defects` 全空）、0 交叉。未声明 `seriesBranches` 的 `first` 裸输入仍由上游派生后才内联；**离线灰框预览非原生字锚/非原生 symbol art，未做真机落图**。
- 光耦值框/标签框的三字段配方（全为已有字段）：默认文字模式下单独 `partTexts` 可能让旗引线退化；光耦类可试 `textPlacement="native-attr"` + `labelPolicy.highFanout="wire"` + `partTexts`（宿主如 `"U1": "above"`）。离线实测 SIG 标签中心偏移 53.25 → 17.75、值框间隙 -2.5（压本体）→ +10.5、`OPT_OUT` 连续实线 3/3、0 交叉。若 `VCC` 等电源仍缺旗，先查 `CircuitSpec` 网 `class` 是否为 `power` 以及 `profiles` 是否缺 `PWR-<网名>` 旗标符号 profile——**缺 `PWR-*` profile 属上游符号库资产缺口**；克隆其它旗 profile 只能作标注未验证身份的离线替身，**禁止冒充已实测 profile 落真机**。 V4 实测 `PWR-VCC_5V`/`PWR-VCC_3V3` 已入库跟踪（`docs/verification/pwr-vcc-profiles-1222/`，含合并助手与 overlay 配方；V4 `place_power(kind=Power)` 对电源轨统一落 `Power-5V` 字形、网名由 `Global Net Name` 携带；LDO/MCU 还需叠加对应 `textPlacement`/`sidePreferences` 声明，整页原生三关另验）。

## 1. 语义归属优先

功能岛按**电路功能与阅读关系**划分。**不许为了绕开编译器位姿、碰撞、布线或页框困难，拆散
本应属于同一功能组的器件。** 局部算法受阻是算法问题，不是改变语义分岛的理由。**分岛先问
两岛之间有没有铜**：有则同岛（直连铜的功能链归一个 module），无则只靠名字（信号→标签，
地/电源→旗标）；`mainPath` 不是例外，页级 `flow.mainPath=true` 跨模块边编译前具名拒绝，
只剩合岛或去掉 `mainPath`；岛内 `mainPaths[]` 与普通 flow 阅读顺序照旧。

## 2. 拆岛/合岛前必须写清三件事

提交任何分岛/合岛改动前，规格或候选说明里必须有一句：

1. **功能理由**：这组器件在电路上是什么功能、为什么同属一组；
2. **空间/信号关系**：与宿主岛的位置关系，以及跨岛的信号边界；
3. **预期图形结果**：读者应该看到什么（成对并列、同一行、旗标分布、桩长节距）。

只写「这样编译能过 / 某个约束能绕开 / 这样排得下」= **禁止提交该规格**。
附属支路（上下拉、去耦、钳位、检测脚）优先留在宿主岛；必须分开时要有显式 `attach`
或等价关系，**不许留成无约束孤岛**。

## 3. 成对与同类支路默认一致

成对/同类支路（CC1/CC2、上下拉、对称滤波、双通道、同一引脚的重复去耦等）默认：

- 同向、对齐、等节距/等桩长；
- 标签阅读方向一致，标签贴着自己的引脚；
- GND/电源处理一致（同侧、同型旗标）。
- 信号型成对二端支路（例如 CC 下拉）在宿主连接为水平时默认横向，shared pin 朝宿主；
  供电去耦保持其功能支路的阅读方向，不得借“统一”把所有二端件一律旋转。
- 同一器件上的一对 D+/D− 必须等桩长；A/B 镜像组可以采用不同扇出深度，但不得让
  对内一长一短。避让应先成对联合选档，再分别验碰撞，不得逐脚选完才接受偶然差异。

需要不对称时，必须有电路或可读性理由并写进规格；**不允许由局部搜索偶然决定**。
边界：这里讲的是**原理图阅读一致性**，不是 PCB 差分等长/阻抗规则，不要错误推广。

## 4. 禁止结构性问题的局部化妆

竖排文字、无意义拐线、旗标绕合、成对支路姿态不一致——**先回溯分岛、模块关系、
支路约束**：

- 不许只旋转文字、拉长/缩短桩、挪坐标把根因盖住；
- agent 手动微调是合法兜底，但必须走受守卫接口（plan/apply、ATTR 位姿/可见性），
  记 `agent-adjusted`，保存调整前后证据，并重跑三关；不能冒称 `automatic`，也不能
  用它关闭解释器的能力缺口；
- 同类问题再现时，先复查共用的画法和工具用法。出现次数不能证明需要改引擎。

## 4A. 引脚直出：先直出、后弯折（2026-12-04 工程师样式裁决）

- **规则**：从引脚尖端起，首段沿该引脚**自身朝外轴**连续直出，有可见、正长度的直出段，
  之后才允许弯折。**禁止脚尖立刻垂直拐弯，也禁止象征性短桩后马上折返**——P5 反馈支路的
  两处视觉拒因（`LED_K` 文字被 `FB_SENSE` 横段穿过、`CATHODE`/`REF` 旁脚尖立即折线）
  就是它；线压字时**挪线，不挪标签**。
- **视觉硬规则，不是解释器的不变量**：首段方向与「正长度」可复算，**直出多长算自然没有
  统一常数**，由器件、文字、相邻导体和视觉共同验收。**当前没有统一 lint 自动覆盖**——
  `ok=True`、逐脚全通、`draw lint` 干净都只证明各自的机器条件，**不许把 compile/proof ok
  说成这条已过**。
- **两条路径同责**：解释器自动布线与 agent 显式 `wirePaths` 受同一把尺约束。显式路径是
  agent 手写的，**不能把责任推给自动 router**；写 `wirePaths` 的代理对首段方向负责。
- **同一引脚多支路先共享干线**：同一引脚两条以上独立导线都按朝外方向直出时会共享初始段，
  必须先形成**一段共享直出干线**，再在**明确结点**分支；不得静默共线重叠，也不得为避开
  共线让其中一根在脚尖立即垂直拐弯。700AF 的显式 `wirePaths` 只允许两种窄锚：分支起点
  落在唯一同网 sibling 的内部顶点并派生 `LayoutJunction`，或终点落在唯一未受影响同网
  既有端点；每根最多改一个锚，异网、双端改锚、循环/歧义与正长度共线仍拒。700AL 已扩到
  v1 多器件平移，既有 T 须同网同参与集唯一重证；**指定复合场景离线/fake apply 已证，
  live/native 未验收**；其它形状仍停下补能力，不拿坏图凑过。
- 边界细则（90° 无结点交叉可接受、密集 R/C/L 支路的两端文字变体）见
  `docs/schematic-style-spec.md` 的 S-22 与 S-20；本条不复述样式表。

## 5. 结果看电气真值与原生视觉，内部模型闸不作一票否决（2026-12-27 轻量化裁决更新）

- 内部模型 `ok=True` / `readability` 硬违为零**不证明图好，也不再是落图前提**；模型文字框等内部洁癖规则不得把线逼成大回环或碎折角。
- 交付验收只看两件实事：① **电气对**：真机重载后宿主网表 / Protel2 逐脚对拍无拆网无短路无漏脚；② **图能读**：原生 PNG 亲眼看，器件紧凑（去耦贴电源脚、同组靠拢）、连线短直少折角、**没有大回环和莫名绕线**、无明显压字。
- 不满足① 判废；不满足② 优先调紧凑座位或换直连路径重画（离线一轮很快），不把「机器全绿」当借口端废图。判废候选与 PNG 留 evidence 备查。

## 5A. 可见连接与旗标聚簇（岳复审补充）

- **每条不连续导线都要有可见去向**：名字必须贴着自己的载体；同名但不连续的导线各有
  名字，不许为了全模块去重而让一段长线变成无解释裸桩。隐藏重复名只处理重复显示，
  不能删除读者理解连接所需的信息。网表连通、`valueVisible=false` 和 lint 通过都不能
  证明图面已经接上；文字盒与线端的固定容差也不能给明显脱线开脱。
- **地/电源旗使用同一策略**：先按功能支路与阅读关系决定合并与否，再比较终点路径；
  成对但独立的支路默认各自本地旗，不得强制共享。power 高扇出逐脚放旗、gnd 按坐标聚簇
  的旧分歧不是合法视觉裁决。
- **并联支路两端同类判定**：同一宿主、两端网络分别相同的并联支路（例如同组并联去耦），
  其共同回流端可以进入共簇候选，和共同供电端一样过同一距离与视觉闸；不得把
  `other_net` 一律写死成独立旗。信号端不同的独立支路（例如 CC1/CC2 各自下拉）仍各自
  本地旗，不得仅因返回网相同而共享。
- **聚簇距离必须是导线终点的合法绕行距离**：从两条支路各自准备挂旗的导线终点求最短
  合法正交路径，绕开器件、文字、旗标、其他导线和禁入区，累计各段长度；不可达记 `∞`，
  不得共簇。禁止用焊盘欧氏距离，也禁止用两根线上任意点的最近距离。A–B 近、B–C 近
  不构成 A/B/C 共簇的理由。
- 距离只决定能否候选共簇，最终还要过语义与视觉闸；分开后的同名旗之间不画线。

## 5B. 验收独立性（2026-11-14 立，548O 事故）

- **03/C/D 只审不画**：审查子代理只给判读与拒因，不改画布、不替责任子代理画图；绘图不合格退回该图唯一责任子代理修订（另存轮次，首稿封存不覆盖）。
- **实现与验收分属两个上下文。** 写代码的代理不得给自己的图签字。验收代理只拿三样：
  结论、产物路径、可复算的命令；**不拿实现者的推理**。它的任务是从零复算并**试图推翻**
  结论；推翻失败才写成"复算一致"。
- **不得以"两条读数一致"当通过。** 通过必须建立在至少一项**能否证伪**的检查上：指定变异下
  先红、反向实验、或换一条独立路径复算同一个数。看一眼就说"能独立复验"不算。
- **每条绘图交付必须打印 P44 四条的数**（`docs/draw.md` §Baseline 的 P1–P4：离宿主脚距离、
  旗域同形、无绕行、岛的两维跨度）。缺一条只能交"未验收"，不能交"通过"。
- **同一拒因连续两轮无新证据 → 先侦察再实现。** 侦察产出"哪一行决定、三种最小改动、预测
  读数"，不许拿下一轮补丁冒充进展——548O 就是把"拒因搬家"当成了进展。

## 5C. 原生落图后的八条硬纪律（2026-12-08 P7，2026-12-09 历史复核）

1. **页身份只看 live preflight / doc.list**：`plan.target.pageUuid` 可能是旧候选页，不能当本页身份。
2. **保存后重读位号**：宿主可给整页重新编号；按坐标、rotation、mirror 建映射，再用组件
   `UniqueId` 对 Protel2 组件段交叉确认。保存前的 95/95 位号一致不算保存后证据。
3. **离脚 `createNetLabel` 会写导体**：宿主自动 stub 不是单纯文字。离脚名字优先由 boardwise
   规划载体；`created/missing=0` 不证明没有跨网共线、压线或压件。
4. **合并 `Line` 的点表不是 polyline**：禁用相邻点重建短接；计划端点、映射网表、原生 PNG
   各管一件事，无法判定的接触写 unknown。
5. **Protel2 按本页 Unique ID 过滤**：其他页同名网的脚不算本页 extra；逐脚、NC、额外脚都查，
   并必须有错网负控，不许交恒绿脚本。
6. **断点续画先回读前缀**：零器件续线计划会被拒；从失败索引起用同一受守卫单动作接口，
   不重建器件、不重放已确认导线。
7. **原生视觉独立签字**：离线 `hard=[]`、原生逐脚全通和 DRC 证据读完都不能替代原生 PNG 的
   逐岛视觉。竖排网名、文字压件、旗标绕合、S-22 脚尖急折任一未答清就判废；合成/等效符号
   身份与 native symbol art 未验收必须明写。

8. **旧硬闸整页路线已证实臃肿失效，按轻量化路线重走**：111–178 证明堆模板＋约束＋硬闸既不出图也泛化不了；
   不再沿旧编译器堆规则重试。整图生成统一走 §0 的轻量 `agent-adjusted`（紧凑座位提案＋短直少绕布线＋真机电气与 PNG 验收），
   工具内部以删减多余规则/闸为主，不靠扩硬闸换出图。

完整事故与读数在 `evidence/doorlock-a2-engineered/native-v2/`：机器对账通过而独立布局视觉
**fail**，该页只能作失败证据，不是验收通过的交付。

## 6. 修复优先级

**图读不懂，先查语义与约束，再查算法。**

1. **核对意图。** 分岛错误、遗漏主链或附件归属，先修输入。成对支路不一致，先核对两侧的宿主脚、方向和声明。
2. **核对工具用法。** 检查实际传入的规格和回执，确认选对了操作。局部问题按 §4 受控调整，记 `agent-adjusted`，
   保留原始首稿，重新逐脚核对并看图。缺资料、工具未接入或未获授权，按实际原因报受阻。
3. **确认引擎缺口或臃肿点。** 说明想画什么、用过哪些接口、实际差在哪；若根因是规则/闸堆叠过严或绕路逻辑，优先**删减、放宽过程硬闸或简化路径**恢复出图，不必新增复杂算法或测试矩阵，改完同批同步文档。

禁止用手改一堆坐标代替通用能力，禁止每次为算法方便重新分岛。

## 7. 分岛前 / 视觉验收清单

**分岛前：**

- [ ] 每个岛能用一句话说出功能，名称与电路对应；
- [ ] 没有器件因为「编译/布线/页框好过」被搬离它的功能组；
- [ ] 跨岛表达（信号边界、附属关系）已在规格里显式写出；**两岛之间有没有铜先问清：有则同岛，无则名字，`mainPath` 不是例外**；
- [ ] 成对/同类支路的预期姿态已写进「预期图形结果」。

**视觉验收（逐岛）：**

- [ ] 功能归属说得清，读图顺序与主信号流一致；
- [ ] 成对支路同向、对齐、等节距/等桩长、标签方向一致；
- [ ] 无多余拐点、无跨网穿越、无旗标绕合；
- [ ] 地/电源用旗标（可汇聚就近引脚，但不拉全板母线）；
- [ ] 标题栏禁地内无内容；机器读数（lint、逐脚）单独列，不当视觉结论。
- [ ] 每根折线首段是否先沿引脚自身朝外轴直出（无脚尖急折、无象征性短桩折返，S-22）。

**反例（只说明规则，不写页面流水账）**：为解决 USB-C 连接器翻转后 D+/D− 标签方向，
把两只 CC 下拉电阻从 USB 功能组拆成独立岛。拆后失去宿主与成对约束，解释器把两支路
自由摆放：一支竖桩竖字、一支横桩，GND 上端绕合。`draw lint` 0E/0W/0I、逐脚 58/58
全通，图仍然不合格——**机器全绿不改变判废结论**。正确做法：留在 USB 功能组内，
或建立显式附着与成对约束后再重画。

## 8. 命令面与交付口径

- 局部绘制/改图主链（`agent-adjusted`，新建多页走 `.eprj3`）：`boardwise draw move-propose`
  → `edit plan --move` → `moveblock` after-proof 与逐脚校验 → 授权 `edit preview` / `edit apply`
  → 保存并关闭从磁盘重载 → Protel2/`sch.netlist` + `draw lint` + 原生渲染独立视觉。
- 受守卫编译链（辅助首稿与受控单页编译落图链，非全局唯一默认链）：
  `profile → boardwise draw preflight → draw compile → draw plan
  → draw apply → readback → render → draw lint`。`preflight` 只读：项目/页身份、
  真实图幅（读不到就拒，不默认 A4）、项目级位号池、写授权，`ok` 才给
  nextCommand；compile/plan 都带 `--preflight <报告>`，live plan 重读目标页，
  apply 读不到真实图幅时手工 `--page-box` 也不能放行；
  `draw propose` 是意图合同 → PresentationSpec 草稿入口，
  `draw compile`（`ok=True` 才过编译闸）→ plan → apply（守卫 → 落图 → 回读 →
  保存 → 出图）；画完一页先跑 `boardwise draw lint --page …` 再谈交付。
- 操作细节（符号库实测工序、apply 执行序、支路顺序三来源、旗标画法）全在
  `docs/draw.md`；`--profiles` 必须先在真机上量过，不许拿没量过的 profile 落图。
- 交付时必须把三关分开报：编译闸读数、逐脚连通读数、视觉自审的逐岛结论；
  缺哪关就说缺哪关，不合并成一句「通过」。
- **一图一子代理通用作业手册与模板**：通用作业闭环、实测选路表与六节派单合同见 `docs/draw-agent-workflow.md`；5 个通用占位模板在 `docs/draw-agent-templates/`（只含字段结构不含题型答案；流程 `design-intent.json` 不是 `draw compile --intent` 的生产输入）。
- 责任分工：每张图由唯一责任绘图子代理交提交并对整图负责；主代理统筹、审核证据与独立验收，不画整图或代改；03/C/D 只审不画。阶段一 `draw-gen-s1` 已获岳 2026-12-26 授权由主代理自主派发（G01–G05 不改引擎；引擎缺口按 §6 与 AGENTS.md §0.3 三步单批报批，真机写仍须 R1–R3 与任务书点名授权）。
