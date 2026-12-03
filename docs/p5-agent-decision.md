# P5 功能拓扑与 agent 决策单

> **阶段**：第 0 步，agent 功能分解决策；不是自动编译路线，也不是可交付原理图。
> **当前状态**：§7.1 的拆分候选已被独立视觉否决，后续的合并无 attachment 对照也被否决；
> 本文保留决策依据和失败原因，**不是继续执行的验收单**。
> **边界**：只使用离线 CircuitSpec / PresentationSpec / LayoutPlan / profile 与既有证据；
> 未连接 DSH EDA、未 apply、未修改生产算法。
> **复用入口**：先读 [`draw-agent-assets.md`](./draw-agent-assets.md)。后续若改变本决策，
> 必须同步修改本文、对应 proposed JSON 和验证测试，不得在算法里悄悄绕过。

## 1. 决策摘要

反馈不再强行作为一个四件岛 `R7/R8/U4/R9`，而是拆成两个**各自完整、边界清楚**的子功能：

| 岛 | 器件 | 必须保持的功能关系 | owner / 共享网 |
|---|---|---|---|
| `feedback_divider` | **R7、R8** | VOUT → R7 → FB_SENSE → R8 → SEC_GND 的完整分压链 | `T1`；共享 VOUT、SEC_GND |
| `feedback_driver` | **U4、R9** | U4 的 REF 取样、LED_K 驱动与 R9 的 LED_A 限流偏置 | `U5`；共享 LED_A、LED_K |

这不是把 U4 单独甩出去，也不是把反馈功能拆散：

- R7/R8 仍是完整分压器；
- U4 仍与 R9 一起表达“取样 → 基准 → 光耦 LED 驱动”的关系；
- U5 仍在 bridge，通过 LED_A / LED_K 与 driver 相连；
- FB_SENSE 通过**跨岛同名边界**进入 U4.1，不再强迫 U4.2 也落在分压干线中。

## 2. 其它功能组保持不变

| 岛 | 器件 | 为什么不改 |
|---|---|---|
| `bridge`（core） | T1、U5 | 变压器与光耦的隔离桥关系必须完整 |
| `primary_switch` | Q1、R5 | 主开关与源极检流电阻的功率/取样关系已经能清楚表达，SRC 已为 5 单位直连 |
| `aux_bias` | D7、C7 | 辅助绕组整流与储能支路已可读 |
| `output_rectifier` | D3、C11 | 副边整流与输出滤波已可读，VOUT 已为 20 单位直连 |

这些岛不再投入旋转、镜像或路由优化。

## 3. 为什么这样拆能解决当前问题

当前四件反馈岛的阻塞不是单一算法不足，而是**分压干线和驱动支路被强行放在同一几何关系中**：

1. U4.REF 被放在分压中点，U4.2/CATHODE 与其同侧，LED_K 因而落在 FB_SENSE 干线里；
2. U4.3 与 R8.2 的 SEC_GND 连接形成约 195 的长回线；
3. R9.1 与 R7.1 仅隔 5，VOUT 结点过挤；
4. 多种 side、姿态和端部座位已实测失败，端部 30 还产生过 U4.2 与 R8.2 短接。

拆开后，预期的阅读关系是：

- `feedback_divider`：R7/R8 的分压 trunk 可以直连，U4.2 不再跨在这条 trunk 上；
- `feedback_driver`：U4.1 用 FB_SENSE 名字取样，U4.3 可以用本地 SEC_GND 旗，
  不再要求一根导线回到 R8.2；
- R9 与 R7 不再被塞进同一个 5 单位 VOUT 结点；
- U4/R9 与 U5 的 LED_A、LED_K 仍通过可见名字连接，不丢功能关系。

**如果实际图不能同时达到这些效果，就停止并重新评审，而不是增加 attachment 算法。**

## 4. 对既有合同的改动

### 4.1 删除的是几何 attachment，不是电气连接

`mainPaths[id=feedback_divider]` 保留：

```text
net:VOUT → part:R7 → net:FB_SENSE → part:R8 → net:SEC_GND
```

删除其 `attachments: [{part: U4, pin: 1, side: top}]`，因为 U4 已不属于
`feedback_divider` 岛。FB_SENSE 仍包含 `R7.2 + R8.1 + U4.1`，电气事实未改。

不再让 `_seat_attachments` 决定 U4 的位置，也不增加 side、旋转、端外距离等新搜索。

### 4.2 两个 role 都使用封闭词表 `feedback`

`feedback_divider` 与 `feedback_driver` 的 `role` 都必须写 **`feedback`**。
不能自造 `feedback divider` / `feedback driver` 作为 role；它们的唯一身份由 island `id`
和 `name` 区分。离线解析已实际拒绝过自造 role，说明该约束不是文档装饰。

### 4.3 owner 不是随意指定

- `feedback_divider.owner = T1`：T1 在 core，且与该岛共享 VOUT、SEC_GND；
- `feedback_driver.owner = U5`：U5 在 core，且与该岛共享 LED_A、LED_K。

这不是为了通过 schema 随便找一个 owner，而是实际的功能宿主关系。

### 4.4 页级 side 只解决槽位，不改变功能归属

- `feedback_driver` 不写 side，使用 `feedback` 默认的 bridge 上方槽位，靠近 U5；
- `feedback_divider.side = "right"`，使用右侧上格，靠近 VOUT 输出关系。

首次没分配 side 时，6 个岛被排成 4 列、宽 1518，超出 1170 页框。按上面声明后仍是 3 列，
没有放大页框，也没有新增打包算法。side 只决定页级槽位，不改变两个岛的 owner、器件或网名。

## 5. 开放接口声明

当前 `openInterfaces=[]`，但 GATE 和 COMP 都是单脚网名，读者无法知道是否有意外接。
决策单中加入以下**合成测试接口声明**，不增加新器件、不改网名：

| net | direction | part | role |
|---|---|---|---|
| GATE | input | Q1 | external gate-drive input for the primary MOSFET |
| COMP | input | U5 | external compensation-network input for the optocoupler control side |

两项都保持 `provenance=ai_asserted`、`draft=true`，不是原设计事实或 BOM 证明。
后续若用户有不同接口事实，应改这里，而不是让布线器猜。

## 6. 为什么 direct move 不是本决策的替代品

`draw move-propose` / `edit plan --move` 适合后续**已确定功能归属后的局部几何移动**，
但当前首先要改变的是岛的归属和边界关系：

- `moveblock` 不会替 agent 决定功能分岛；
- U4 同时涉及 LED_K 标签和 SEC_GND 旗等附件，direct move 不能默认可用；
- 即使把 U4 移开，如果不改岛的归属，仍可能保留不自然的 attachment 语义。

所以本批先改 PresentationSpec 的功能关系，不拿 direct move 的成功/失败来冒充拆岛能力。
后续真正需要几何移动时，仍优先复用 agent-adjusted 工作单，不新建执行器。

## 7. 离线验证结果

已生成并验证：

- [`evidence/p5-decision/proposed.presentation.json`](../evidence/p5-decision/proposed.presentation.json)
- [`evidence/p5-decision/proposed.circuit.json`](../evidence/p5-decision/proposed.circuit.json)
- [`evidence/p5-decision/validation.json`](../evidence/p5-decision/validation.json)

结果：

- `validate_archipelago` 通过；
- 单 group、6 个岛，所有器件恰好归属一次；
- 两个新 feedback 岛的 owner 与共享网均成立；
- `attachments` 确实只从 divider mainPath 删除，未改电气网；
- GATE/COMP 两个开放接口能按现有 CircuitSpec 合同读取。

源输入未改：

- 原 PresentationSpec SHA `69e84edba96c53ceebbe48c0b6e58d9383d583ae070fa9963dac43d32f73dbf3`
- 原 CircuitSpec SHA `290f00078622172271966f502ebe2e25bcdc5c9adb0c12023f1d3caddee8da09`

### 7.1 离线初摆补充读数

按 §4.4 的 side 决策后，`draw compile` 得到 **1 candidate**：

- 6 个岛、3 列，页内容约 1057×295，未超页框；
- `crossings=0`、`bends=1`、`wire_length=1079`；
- `hard=[]`、`soft_floor=[]`；
- R7/R8 的 FB_SENSE 内部短连为 5，U4.3 为 30 的本地地旗，R9 与 R7 已分离；
- 逐脚 32/32 + 2 NC，missing/extra/unwired/wiredNc 全空，分区/网名/岛戳一致。

这些是初摆机器读数，**不是视觉通过或 apply 许可**。当前 native art 精确姿态覆盖仍为 8/12，
缺 R5 270、C11 90、R7 270、R8 270，必须另行完成视觉评审。

## 8. 下一步与停止条件

下一步只做**离线初摆与评审**，不连接 DSH EDA：

1. 用 proposed specs 和已校正的 profile 做基础摆放；
2. 检查 R7/R8 trunk、U4.3 本地回流、R9/R7 分离、全部 32 个应接脚和 2 个 NC；
3. 用现有检查器复核重叠、180° 共线、未声明 T、文本重叠和错误引脚；
4. 由 agent 看图判断“分压 + 驱动”是否仍像一个完整反馈功能；
5. 姿态稳定后，再补最终 native art 并做独立逐岛视觉。

立即停止并重新讨论的情况：

- 需要新增 attachment 座位梯、姿态梯、评分器或第二套布局器才能继续；
- 拆开后名字太多、反馈关系反而更难读；
- 出现任何短接、缺脚、NC 误接或隐藏必要连接；
- 需要改网表、删 LED_K/SEC_GND、隐藏文字或放宽检查才能通过；
- 只想把 U4 单独移开而不说明 R9、U5 与反馈功能的关系。

**本决策不要求再写布局算法。它要求 agent 对功能分组负责，编译器只做初摆和检查。**

## 9. 初摆评审：两个方案均被否决

### 9.1 六岛拆分：局部问题改善，页级关系失败

`proposed.presentation.json` 的六岛拆分在指定 `feedback_divider.side="right"` 后得到 1 candidate，
crossings=0、bends=1、wire_length=1079，但没有通过独立视觉：

- FB_SENSE 名字连接约 619，且两端标签背向；
- `grammarFindings` 从 8 增为 11，其中 4 条是 R7/R8 ↔ U4 的 left-of/near 关系破坏；
- driver 的 VOUT 旗与 U4.3/R9.1 等距，可能被误读为 VOUT 接 TL431 阳极；
- R7.2 与 R8.1 仍有 5 单位中点；
- U5 的 LED 对脚仍不一致；
- native art 只有 8/12，不能完成器件身份验收。

因此拆岛不再作为当前可执行方案。独立证据：`evidence/p5-decision/VISUAL-REVIEW.md`。

### 9.2 合并但删除 attachment：大 U 与文本重叠

`merged.presentation.json` 恢复 R7/R8/U4/R9 同岛，同时完全删除 U4 attachment。
它得到 1 candidate、crossings=0、bends=3、wire_length=1160，grammar findings 降回 8，但仍不合格：

- FB_SENSE 形成约 223 的大 U 回线；
- `text-overlap`：LED_K 文本框落在 R7 本体；
- R9/R7 的 5 单位 VOUT 结点仍在。

改善项是 U4.3 到 R8.2 只有 5，但不足以抵消大回线和文本重叠。该候选同样不得 apply。

### 9.3 后续只走 agent 局部操作，不再自动拆合岛

两个对照说明：无论是“把 U4 拆出去”还是“把 attachment 删除”，都不能由编译结果代替 agent 的视觉判断。
后续不再生成新的自动拆合岛变体，已按以下顺序验证操作能力：

1. **direct move 已证明不足**：`work-u4-direct.json` 可以生成，但 moveblock 因 `netlabel LED_K` 附着而拒绝，证据为 `evidence/p5-decision/direct-move-feasibility.json` 和 `DIRECT-MOVE.md`；
2. **不采用 recompile-with-locks**：它会把决策重新交给编译器，并要求整 module 成员和姿态限制；
3. **新增最小离线数据 API** `boardwise.engines.islandedit`：`isolate_part` / `attach_part` 只改变 PresentationSpec 的岛归属，清理过期 attachment、拒绝 core/owner 依赖/重复件/跨 group/seriesBranches，复用现有结构与 archipelago 校验；传 `circuit=` 才运行完整网表关系校验，未传只有结构半段；
4. 该 API 已用真实 P5 输入验证 U4 isolate → attach 往返、输入文件 SHA 不变，主代理聚焦 **149 passed**，M1=2 failed/16 passed、M2=1 failed/17 passed，均恢复固定 SHA；**这只是数据能力，不是 P5 图面通过**；
5. 后续局部操作必须重新看图，并先定义“够读即停”。任何 DSH EDA 写入都先单独征得用户同意；在此之前只做离线计划和检查。

### 9.4 isolate 与直接 LayoutPlan 移动：仍不能交付

- U4 单独 isolate 的初摆虽然有 1 candidate、0 交叉，但 grammar findings 仍为 11；left-of/right 槽位交换只能减少部分关系破坏，near 仍把名字拉成四百多单位，不能证明拆岛合理。
- 随后对 R8 做 `dx=-85` 的 LayoutPlan 探针，仅改位姿、标签、地旗和相关线端，未走完整附件重路由。检查器立即报出多网短接、未声明 T、穿体、压脚线和旗名穿线，FB_SENSE 交叉仍在。该探针没有生成候选或 apply，结果在 `evidence/p5-decision/move-r8-result.json`。

这次失败证明：**不能用直接编辑 LayoutPlan 坐标冒充 agent-adjusted 能力。** 后续若要移动带标签/旗标的器件，必须补齐附件感知、逐脚后置条件和完整重路由；在此之前不再尝试新的拆合岛或坐标移动。

### 9.5 700R：只有附件数据合同，P5 仍未推进

700R 已在 ChangePlan 增加可选、逐行版本化的 `attachmentOps`：每行陈述一个 netlabel/netflag
属于哪条 wireOps、选择 `keep` 还是 `move-with-group`、原位置/姿态与目标位置。reader 与
`move_block_plan` 共用不变量校验；旧计划缺省该键时保持字典、字节与 pre/post 文案不变。
主代理另补了显式 `null` 反例，避免把 null 当成缺省后静默丢键。

**这不是附件移动能力。** 附件清单生成、计划态完整 after 几何/逐脚检查和 apply 执行仍未做；
当前非空 `attachmentOps` 会在 `_open_cli` 前返回 5，零 daemon、零 bridge、零写。主代理聚焦
**403 passed**，独立变异 M1=30 failed/21 passed、M2=2 failed/49 passed，恢复后 51 passed。
证据见 `evidence/700r/README.md`。本批没有生成 P5 候选、没有视觉验收、没有真机操作，
因此 §9.4 的停止结论不变。下一批只应先做附件清单与计划态 after 检查，不得直接跳到 apply。

### 9.6 700S1：两种简单形状可规划，完整 after 仍未做

700S1 已在 `moveblock` 增加离线 `plan_attachments`，并让 `plan_wires` 可选消费附件行：
`keep` 只保留 boundary wire 的固定远端附件；`move-with-group` 只平移“一个 group 引脚、
一段两点直 stub、一个末端附件”的局部形状，且必须用覆盖所有普通 part 的 page_pins 证明
没有其它引脚。传入行会按当前 geometry 重算并逐字段核对，手造 ops 不能绕过 T、其它脚或
覆盖检查。旧无 ops 路径与 700R apply 零写拒绝不变。

主代理另补了三个覆盖钉：`keep netflag` 正例、`moveVersion=1.0` 拒绝、非移动件空 pin 表
视为未覆盖。最终聚焦 **208 passed**；独立变异 M1=3 failed/26 passed、M2=1 failed/28 passed，
恢复后 208 passed。证据见 `evidence/700s/SUMMARY.md`。

**这仍不是完整计划态 after。** LayoutPlan 适配、全页派生网表/NC、文本、未声明 T 与 180°
复核都留给 700S2；本批没有 P5 候选、视觉、真机或 apply。下一步只能做 700S2，不得把当前
两个正向形状直接用于 P5 写入。

### 9.7 700S2：离线 after 已闭合，执行与 P5 仍未开始

700S2A 新增显式 `collinear_wire_overlaps`，只供 move-after 调用，旧 `readability.check`
不自动增加 180° 规则。700S2B 新增 `layout_after_move` / `review_move_after`：按显式
id→LayoutPlan 索引映射投影器件、导线、附件和所属文字，before 不变、旧 evidence 重置；
review 比较全页派生网表分区与 wired 状态，并跑 CircuitSpec/NC/必需脚、未声明 T、文本、
页面和 180° 检查。受影响线上的每个 label/flag 都必须有 op，直接脚附件无 op 仍拒绝。

主代理补了“漏 op+漏映射会留下附件”的全覆盖反例。最终聚焦 **224 passed**；独立变异
M1=3 failed/25 passed、M2=1 failed/27 passed、M3=2 failed/26 passed，恢复后 224 passed。
证据见 `evidence/700s2/MAIN-AFTER.md`。

**这仍不是 ChangePlan apply 或视觉通过。** 下一批只能接现有工作单与执行链，并先在
`test V4` 的 `700S_ATTACHMENT` 合成页验证；P5 仍不得写入，任何真实工程不碰。

### 9.8 700T：合成页执行闭环成立，P5 尚未验收

700T 已接通工作单、live planner、`plan.after.json` 与既有 move apply：proof 必须重算且
计划 SHA/source/page 全匹配，缺 proof 或篡改仍在开桥前拒绝。执行覆盖 netflag 的
delete+place_power replacement、V4 wire-carried Name ATTR replacement，以及 agent 显式
`wireRoutes: straight` 的边界直连。每个 replacement 都要求同 kind/net/to/rotation/glyph
且唯一，额外附件增删仍失败。

真实 `test V4` 的合成页 `b774a536f921bb97`（宿主名 P9，证据别名 700S_ATTACHMENT）已完成
R11 左移 50：R11.1=VIN、R11.2+R12.1=MID、R12.2=GND，VIN 旗与 MID 文字均保留，
无意外附件增删，保存为 `saved_unverified`。独立离线 snapshot+SVG+bodies+netlist 的
`draw lint` 为 **0 error / 0 warn / 1 info**，L11/L12 均实际运行。证据见
`evidence/700t/live/`。中间多次失败均有回滚证据，没有拿失败页冒充通过。

这只是附件感知局部移动在合成页上的能力证据，**不是 P5 的 32 脚+2 NC、完整 native art
或独立逐岛视觉通过**。P5 仍不得写入；下一阶段只能在离线 P5 上选择一处关系并重新过三关。

独立上下文 `v4-visual-review` 已给出 **视觉复算一致**：水平分压链、MID 居中、无多余
拐线/穿体/重叠，未推翻够读结论。复核也明确边界：GND 只有接地符号、页面很空，且只审
这张合成图和网表，不涉及 PCB 或其它页。机器闸、逐脚回读与视觉分别成立，没有合并成
“整仓通过”。
