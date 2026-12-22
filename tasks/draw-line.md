# 绘制线派单入口（540B8）

> **开工前**：绘制线任务**开工前必须加载** `boardwise-draw` skill
> （[`.agents/skills/boardwise-draw/SKILL.md`](../.agents/skills/boardwise-draw/SKILL.md)，与 `.kimi-code/` 副本逐字节相同）；
> 通用 SOP、真机纪律 R1–R3 与交付三关仍以 [`boardwise` skill](../.agents/skills/boardwise/SKILL.md) 为唯一权威。

**先分清任务。** 以下历史批次记录了当时的修法，不是每张新图的开发清单。

- **绘图能力建设（默认）**：按[绘制入门](../docs/draw-agent-quickstart.md)用现有工具画图。派单写明电路功能、要读通的主链和验收时要看的图面关系。交付看成图、逐脚连通和独立读图，不以补丁数或测试通过数代替。
- **绘图引擎开发（另立任务）**：按[绘制专项 SOP](../.agents/skills/boardwise-draw/SKILL.md) §6 排除意图遗漏和工具误用后，附上现有接口无法表达的关系或可复现的执行错误，再进入下文工程实现流程。

## 当前整合与自动首稿进度（2026-12-22，追平 easyedatool 第一枪后最新）

- **代码基线**：正式版 `v0.6.8` 已发布；本地文档提交 `e2d44a3` 已通过双亲 merge `c89eb39` 与 `origin/main` `8ed670f` 合并，连同 `127a5e4`（slim 减负）、`a46569f`（预览修复）、`8f7e88e`（架构说明）、`70add0e`（显式小核心 binding 准入）、`e8af7d5`（R8 核心脚分列摆位与附件回流首段）共 6 笔已推至 GitHub `origin/main`（`e8af7d5`）。工作树跟踪文件干净。下方 12-14/12-16 与 715–717 各段保留为历史派单与当时验收读数。
- **已完成的小批合入（均有测试与 ≥2 变异先红还原）**：
  - slim 第一刀：撤 `compile()` 自动局部标签派生与第二遍 `_compile_once`，聚焦 5 文件 68 passed / 0 failed。
  - `mixed-island` 显式小核心绑定准入：聚焦 287 passed / 2 skipped；`P01–P07` 不再 `circuit-invalid`。
  - R8 布局/回流增量：只取 `_place_core_pin_attachments` 与 `_attachment_rail_stems`/`_attachment_rail_one` 纯增量（不动 slim、不动主线座位重试），4 个新测试从 21 failed 转 23 passed，16 文件广回归 298 passed / 2 skipped / 0 failed。
- **当前真实画得到哪、还差什么**：
  - `hiddenA` 七题在显式 `labelPolicy.highFanout="wire"` 下已能由生产 `main` 自动编出干净双轨梯形并联页（7/7 几何哈希与 R8 已签存档一致，主代理目检双轨梯形可读；但属同母题变体、`wire` 是显式声明非自动推断、离线简化灰框非原生校准）。
  - `P07_chain` 已能自动出候选但 U1.1→R1.1 仍 U 形绕行（`bends=3`），视觉未过；下一枪候选为 R12 `_inline_series_direction` 串联内联方向小批评估。归档光耦自动首稿仍因 `SIG` 标签框偏离锚点、VCC 缺旗、值框压本体 REFUSE。MCU 仍需权威脚映射。
  - 本地另有两条未合并 WIP 分支：`wip/drawapply-carrier-legs-untested`（无测试咬住）、`wip/dsh-draw-workflow-unfinished`（vitest 8 个注册/listener 合同红，未修）。`boardwise-draw` SKILL 与 `docs/draw-agent-quickstart.md` 暂写有 DSH 首调 `boardwise_draw_workflow`，该 DSH 工具未在 `main` 工具面内，改文档/派单时不得向使用者宣称 `main` 已具备此 DSH 工具。
  - 详细三关读数与证据路径见 [`evidence/sch-binding-integrate-1222/REPORT.md`](../evidence/sch-binding-integrate-1222/REPORT.md)。

## 0.6.8 轻量绘制（2026-12-14）

当前按 [068D](draw_lightweight_068.md) 派单。以 712I 四岛版的补偿实线和副边横排为对照。712J 两种合岛均有 16 项硬错误，不再反复改岛名、顺序或阈值试图过关。先验普通电路的默认画法和局部修改，再验 19 件反激图。下文保留第一轮的起点与后续扩页条件。

## 跨题型泛化（2026-12-16，岳明确授权）

当前新增 [713A 跨题型基线](../evidence/713a_draw/REPORT.md)、[713B 停止交接](../evidence/713b_draw/REPORT.md)、[713D 有效对照](../evidence/713d_draw/REPORT.md)、[713E 旗墙归属](../evidence/713e_draw/REPORT.md)、[713F 候选停止](../evidence/713f_draw/CANDIDATE-REPORT.md) 与 [713G 联合座位](713g_parallel_joint_seat.md)。以 LDO、MCU、共地/隔离光耦和反激的匿名化、并联扰动及后续留出拓扑验证通用性。MCU 当前四组合候选族已停止。714A/B 已完成隔离光耦离线分组、独立地旗和 37 项回归，两项地网变异均先红后恢复绿；下一步转 LDO 新型号或反激分区，不继续扩大 MCU 距离扫描。竞品行为逆向只提供可证伪关系，不复制第二套引擎，不把固定 pin1、车道数或页面容量当质量结论。每批仍只含一个缺口，机器、逐脚和视觉分别验收。此前的自动整页反证继续有效，禁止换名复活；本序列不构成任意电路一键成图承诺。

**715A 已补充 LDO 的 IN/OUT 电源脚角色归一化**：只改 `grammar/ldo.py` 的局部 profile，公共 IN/OUT 角色与异网冲突拒绝不变。真实 LDO3 在 UUID 键修正后旧 0/新 1 候选，9/9 脚、三组导体、hard/grammar 全过；邻域 161 passed / 2 skipped，两项映射移除变异各 3 failed，恢复后 6 passed 且 SHA 一致。证据见 [715A 报告](../evidence/715a_draw/REPORT.md)。后续真实符号扩展仍须逐脚回验，不把这条 LDO 局部能力外推为任意文法、视觉或真机通过。

**715B 已固化同网重复脚边界，生产未改**：IN+既有 VIN 同 SUPPLY、OUT+既有 VOUT 同 REG 各 1 候选、10/10 已接脚、三组导体、hard/grammar 为空，证据含 IN/OUT 别名和 one role, one node。全部 8 条通过，邻域 **163 passed / 2 skipped**；IN、OUT 两项变异各 5 failed / 3 passed，新同网用例均变红，恢复后 8 passed 且 SHA 一致。见 [715B 报告](../evidence/715b_draw/REPORT.md)。

**715C 真实 LDO3 离线视觉 fail，未验收**：匿名裁图经独立盲读，两电源轨缺旗、网名和电压不可辨，输入来源与外部去向不清，GND/IN 脚号误读。保存的两条 finding 与 checker 空列表已分开，715A 已加勘误。下一批先解决有依据的电源旗 profile 与轨名，再重编盲读；当前不端图、不写真机。见 [715C 报告](../evidence/715c_draw/REPORT.md)。

**715D 补旗后 C 相对最可读但仍 fail**：B/C 均 1 候选、9/9 脚、三组导体、saved finding 0，C 的 VCC_5V/VCC_3V3/GND 各 1 旗。A/B/C 独立视觉仍全部失败，剩余左侧 IN/GND 走线歧义。下一批只诊断左侧回流，不再调旗名；夹具别名不冒充新实测，生产未改、不端图。见 [715D 报告](../evidence/715d_draw/REPORT.md)。

**715E 左侧 4× 视觉 pass，整页未验收**：同一份 C 布局经独立盲读，U1.1 可追到底部 GND，U1.3 与 C1.1、VCC_5V 同网，支旗与 GND 有可见间隔，IN/GND 无短接。此前小图疑点为分辨率误读，生产与布局未改。下一批只复核同布局的高清整页及 R1/出画去向。见 [715E 报告](../evidence/715e_draw/REPORT.md)。

**715F 离线整页三关通过**：同一未改 C 布局经独立整页盲读，5V 输入、3.3V 输出、C1/C2 去耦、R1 本地泄放与全部地回路均可追踪，主审另核 S-22。生产 compile/readability、9/9 逐脚与三组导体、独立整页视觉分别通过，生产与布局未改。后续转向更多真实拓扑与原生回读，不把夹具别名或离线通过写成真机交付。见 [715F 报告](../evidence/715f_draw/REPORT.md)。

**716A 隔离光耦视觉 fail，未验收**：补 VCC_5V 后 saved finding 0，GND_PRI/GND_SEC 与 12/12 脚保持。PC817 方框圆点缺内部图元，AN excess 140。盲读误称 R2.2=AN、副边无正电源，已按网表校正为 R2.2=OPT_OUT、R2.1=VCC_5V，不把误读当拒因。下一批先接有依据的 PC817 原生图元，安规与真机未做。见 [716A 报告](../evidence/716a_draw/REPORT.md)。

**716B PC817 原生图元使 B 离线三关通过**：A 方框 fail，B 的内部 LED、光敏管、光箭头、支路和交叉项通过；AN 无文字按 S-12 非缺陷，主审 S-22 通过。原生 SHA/primitive/姿态均核验，生产与布局未改，原生历史捕获不冒充当前实测，安规与真机未做。后续转向其它真实拓扑与原生回读。见 [716B 报告](../evidence/716b_draw/REPORT.md)。

**717A MCU 密脚视觉 fail，未验收**：补 VCC_3V3 并启用 native-attr 后 saved finding 0，28 已接脚、52 未提及脚，VCC 旗 11、GND 旗 1。NC 无显式标记，R2 下拉像电源支路，BOOT0_N excess 350，另有 GND excess 310。下一批做 R2/去耦地局部高清和 NC 标记复核，生产未改、真机未做。见 [717A 报告](../evidence/717a_draw/REPORT.md)。

**717B R2/C5 局部 fail，定位为可视贴线**：R2 电气下拉正确，但 C5 VCC 竖线距 R2 本体仅 0.5，R2.2/C5.1 相隔 5；零宽盒无穿越、hard 为空，无电气短接。下一批只修实际线宽下的间隙，长网与 NC 另留。见 [717B 报告](../evidence/717b_draw/REPORT.md)。

**717C R2/C5 可视贴线修复，局部独立视觉 pass**：普通旗标阶梯新增 2 单位外来本体间距偏好与保 S-22 偏置，最小 gap 4.528；生产候选、28 wired、52 未提及脚、saved/hard 保持。关联 focused 90 项通过，两类变异先红恢复。整页 NC、长网和原生未解决。见 [717C 报告](../evidence/717c_draw/REPORT.md)。

**717D NC 合同纠偏**：显式 NC=0，52 是未提及脚，不能打叉冒充设计意图。LayoutPlan/write_preview 无 NC 入口，drawapply 无 NO_CONNECT 写入。717A–C 新增勘误且旧文件不改，当前文档改用 unmentioned。下一步先取得显式设计意图，再走 shared model/CLI 集成锁。见 [717D 报告](../evidence/717d_draw/REPORT.md)。

**717E BOOT0_N 成对标签声明失败**：default/reserved-auto/reserved-straight 均在 C5.1 VCC 旗处 0 候选，未做视觉。生产未改，非全局无解，自动长网策略未完成。下一批做标签/旗标联合通道选位，不再重试 stub 模式。见 [717E 报告](../evidence/717e_draw/REPORT.md)。

**717F 显式 BOOT0_N 标签路径三项视觉 pass**：联合旗标错位、标签属性框预约和同轴优先得到 1 候选、2 个同轴短标签，旧 U 线消失；C5 gap 4.5，逐脚保持。三类变异先红恢复，focused 21+39 通过。自动长网策略、公共地和原生未做。见 [717F 报告](../evidence/717f_draw/REPORT.md)。

**717G 自动过弯标签停止/未验收**：结构触发与来源记录曾过 191+39 focused；主代理发现 C5 横段穿 R2.2 pin wall。guard 后显式 0 候选、自动回 U 线，当前 2 failed, 6 passed。下一步新增通用合法首段方向/横向行，禁删 guard；717F 通过仅属历史 SHA。见 [717G 报告](../evidence/717g_draw/REPORT.md)。

**717H 拒绝 70 外轴，保持停止/未交付**：生产恢复 `9148DD9B…AC4BFD`，≤60 单行、fits 与五腿搜索均无合法候选。主代理上限/pin-wall 3 passed，合并 2 failed, 23 passed。下一步做标签预留与 C4/C5 旗框/GND 走线联合选位或局部座位重排，不扩大预算。见 [717H 报告](../evidence/717h_draw/REPORT.md)。

**717I 局部座位重排通过，717G/F 红项转绿**：branch 件沿行轴外移，完整 build/gate 与墙钟预算复用。C5 左移 10，自动/显式均 1 候选，旗距 10、pin-wall 0、R2 gap 4.5277；独立视觉四项 pass，focused 36 项通过，两类变异先红恢复。下一步转向未见拓扑与声明扰动，不以参考模板冒充泛化。见 [717I 报告](../evidence/717i_draw/REPORT.md)。

**717J 机制对照完成**：学习关系推导、首次适配、成功登记与局部回退，不搬第三方模型；Boardwise 补真实文字包络、独立 readability、逐脚和审计。717K 预注册非 MCU R/C 四输入，验预约因果、真实字形宽度、三成员标签与 P44，拒绝图片相似度指标。见 [机制对照](../evidence/717j_draw/MECHANISM-MAP.md) 与 [试验预注册](../evidence/717j_draw/NEXT-EXPERIMENT.md)。

**717K-K6B HOST_OUT 单项通过，K6C 转 T3 native-off-carrier**：`render_svg` 可选消费真实 `delivery_wires`，缺省与 K5 逐字节一致；T0/T1 的 HOST_OUT 短桩和 name-row 已显示，主 focused **126 passed**。丢线变异 **6 failed, 120 passed**，忽略 name-row **4 failed, 119 passed, 3 errors**，恢复分别 **6/7 passed** 且 SHA 一致。局部独立视觉两臂均 PASS，仅关闭 HOST_OUT。下一批只处理 T3 在 `module_plan` 中 OUT 名字离载体的拒绝，K5 的 GND、支路、S-22、小蓝标和原生/全量未做。见 [K6B 主审](../evidence/717k_draw/K6B-MAIN-REVIEW.md)。

## Test V4 绘制修复计划（2026-12-05，第一轮进行中）

本轮序列以 Test V4 的实际输入为验收对象。优先让人认出反激，同时让使用 Boardwise 的 Agent 在成功和受阻时都能给出可复核的答案。每轮可拆为多个串行小批，每个小批只改一个缺口。涉及 CLI、bridge、共享合同的工作按[集成锁](shared-platform.md)排。

第一轮已有 19 件五岛候选，离线逐脚 44/44。原边开关、次级整流与输出电容有连续实线，输出到分压仍靠旗标跳读。该候选 14/19 件已能叠加有依据的宿主图形，独立读图者能追主开关和光耦反馈，T1 的绕组与 D3 的极性仍看不到。[原候选及实线](../evidence/draw-stage1-review/REPORT.md) · [逐件符号证据](../evidence/draw-sample-symbols/REPORT.md)

同一原框内，四岛合并试验已让 U4 让开 D3.2 和 C13.2，九组旧实线及 C11.1→R7.1 新实线均在。功率岛仍有两处穿体和两处压字，电流取样与补偿两岛均超上沿 24.5，编译拒绝。下一小批保留这十组实线，给 T1.4→D3.2 的 SEC_SW 和 U4.2→U5.2 的 LED_K 留出线通道，复核 C11、R7 的本体以及 C11、R8 的文字。逐岛通过后再核原框内的整页摆放与盲读。[复核与盲读记录](../evidence/draw-sample-review/REPORT.md) · [占脚修复](../evidence/draw-tap-occupancy/REPORT.md)

| 轮次 | 具体工作 | 本轮验收 |
|---|---|---|
| 1 · 先画出能认的反激功率级 | 对照岳已认可的 [542 样例记录](542_schematic_3_0_nov01.md) 和 Test V4 的原生图。用原器件与网表重写阅读关系。Q1 与 T1 原边的开关节点、T1 副边与 D3 的连接、D3 到输出电容的连接都要在同一视野沿实线读通。原副边分居隔离带两侧，反馈取样、TL431 与光耦的方向能从输出追到原边已有端点。需要铜线连续的件归入同一功能岛。先用现有 PresentationSpec 与受守卫调整路径复现，表达受阻时针对该关系派单。 | 对诊断图及新候选分别做盲读。遮住页名、岛名和说明，保留器件符号、位号、网名；独立审图者先说拓扑，再指认原边储能和副边释能各自所走的段、隔离带和反馈方向。记录第一答案及找不到的连接。机检、逐脚和原生视觉均留证后再交岳确认。仅有方框预览时记录待原生视觉。 |
| 2 · 把市电入口与反激放回可读的一页 | 原框 1170 × 825。给 AC_L 与 AC_N 分别留出实线通道，保险丝串在输入上，压敏和 X2 的并联关系可直接看出，两路各到对应的整流桥引脚。按用户参考板的同类支路记录长距离并排、绕行、文字间隙及岛间净距。每一次拆页写出功能边界或具体放置冲突。 | 原 25 件、19 网同页，58 个已声明引脚分区与源网表一致，原副边地分开；入口无导线穿 F1、压 DB1.1 或共线回叠，逐岛与整页检查同时通过。按相同缩放看参考图和新图，重做第一轮盲读。把 700AO 的 RC 反例、电机及蜂鸣器当相邻回归。 |
| 3 · 把 Agent 最常卡住的步骤工具化 | 已有绘制速查和两种整页拒绝示例。后续用本次测过的器件验证批量生成符号书，复用放件、读脚、读几何、清理本次临时件的链；补齐其余阶段的结构化拒因。单独复现 G431 的 64 脚旗位问题，保留真实脚距、电源旗与逐脚回验。 | 用这次反馈的 15 颗器件测试一次批量发起，记录耗时、Agent 调用数、已有 profile 的复用、缺失资料和中断重试后的临时页状态。64 脚独立出结果，成功时核对全部网络与 NC，受阻时精确到哪只脚、哪块空间和已经尝试的受支持操作。让新会话只靠快速入口重做两例。 |
| 4 · 让插件核对 Agent 的交付 | 在 DSH 的 Boardwise 绘制任务里复用已有工具调用记录、页身份、输入及候选摘要、回读与渲染证据。先约定成功、受阻、待验证三种回执，再把证据核对接到绘制交付入口。借用审查线的同会话证据模式，绘制判定留在绘制线。 | 新开 DeepSeek 会话盲跑可成图和故意失败两类输入。已验收图可完成交付，绕过插件手摆、口头声称已调用、换页或拿旧图回执均不能获得“已完成”。宿主不可用、符号缺测或算法拒绝仍能拿到有依据的回执；记录是否发生绕行及卡在哪步。 |

### 从第一轮起使用的标准回复

P11 五岛候选的「待验证」与四岛合并试验的「受阻」各有一份按实测填写的回执；两者分别列出编译、逐脚、实线与盲读结果。[Agent 绘制速查](../docs/draw-agent-quickstart.md)

每次列出任务与目标页、实际工具调用及其结果、受阻对象或产物、逐脚和视觉分别验到哪一步、下一步操作。正常用插件的默认链见 [boardwise-draw §8](../.agents/skills/boardwise-draw/SKILL.md)。自动编译遇阻时，先按拒因修规格，或使用已支持的 `agent-adjusted` 路径重验；复用既有图块记 `reference-replay`。无法继续时交“受阻”，得到候选但尚缺回验或视觉时交“待验证”。DSH 能管住 Boardwise 的完成记录；外部 Agent 绕过插件在其他入口作画，不会得到这份完成记录。

用已有证据填写的一例：“Test V4 市电与反激，离线受阻。整页 `draw compile` 退出 5，AC_N 穿 F1 0.5 单位，AC_L 沿 DB1.1 引脚折返 4.5 单位。诊断布局 58/58；实线仍追不到完整功率路径。下一步调入口并联支路与干线摆位，并重画 Q1、T1、D3 的关系。” [合页复核](../evidence/draw-mains-flyback/REPORT.md) · [入口实验](../evidence/draw-entry-clearance/REPORT.md)

### 验收范围

Test V4 源网中 GATE 只有 Q1.1，VFB_NF 只有 R10.1，未提供 PWM 控制器。此次验收覆盖已有功率级与反馈元件的可读性。完整控制回路用带控制器的独立参考电路验证。542 的人工认可属于那张历史样例，Test V4 每张新候选均需取得自己的验收结果。

## 当前落点（2026-12-09，P7 未验收）

- test V4 新 P7（`f22507d3d27273da`）已有 95 件 A2 原生页。离线逐脚 68/68、NC 21/21、shorts 0，生产 readability `hard=[]`，保存后按 Unique ID 过滤的原生 Protel2 对账 274 脚/68 网一致并有错网负控；这些只证明机器条件。
- 独立原生 PNG 复核判布局视觉 **fail**：U101 压字、C101/C113 串联错觉、竖排网名、JP/VR/连接器压脚与 S-22 出线仍在。原生 DRC 303 个 warning 组、native symbol art 未验收。**P7 只留作失败证据，不是交付。**
- 下一小批不得重复“机器全绿就扩页”：先修原生文字、旗标与出线，逐项消除 `evidence/doorlock-a2-engineered/native-v2/independent-visual.md` 的拒因。`plan.target.pageUuid` 不作页身份；自动改名、离脚标签自动 stub、点表、工程级网表和断点续画按 `docs/pits.md` 54–60 与 `boardwise-draw` §5C 执行。

- **十月反证先于任何新派单**：111–121 的 lint/反激语法与求解器、134/136/137 的标签与布线代价、163/168 的闸门、173/175/178/180 的地族已做过；整页 `0 candidates`、golden 49→47、地旗同形均有原始记录。不得把模板＋约束＋硬闸当具备泛化能力的新方案复活。后续通用工作限于审查、证据、受控局部修复和 reference-replay；新的自动整页任务必须逐案批准，先交新证据再排期。

## 当前落点（2026-12-08，0.6.6 候选）

- **代码基线**：主仓 `HEAD` 仍是 `0364dbe`（v0.6.5 提交树）；0.6.6 的功能与版本改动在
  工作树/独立候选树，未提交。`pyproject`、dsh、Rust 与 `--version` 已到 0.6.6，
  connector 仍 0.6.4（设计如此）。本批只动绘制功能与必要支撑：审查报告消费、公开
  netlist/render 命令和 701 的 DSH 改动不在 0.6.6。
- **本批落点**：多 group 整页装配（701A）、part-first `mainPaths`、官方 CLI 内部
  `lcedaapply`、六缝可复现项修复。行为与边界见 [`docs/draw.md`](../docs/draw.md) 的
  0.6.6 小节；本文件只记交接读数。

### 六缝审计（输出在 `outputs/hole066/s1…s6`）

| 缝 | 只读范围 | 报告 |
|---|---|---|
| S1 | 网表 / 组 / 电气语义 | `outputs/hole066/s1/REPRO.md` |
| S2 | 原生证据 / 逐脚 / 闸门 | `outputs/hole066/s2/REPRO.md` |
| S3 | plan / apply / 写与持久化 | `outputs/hole066/s3/REPRO.md` |
| S4 | 编译 / 布局 / 文法 | `outputs/hole066/s4/REPRO.md` |
| S5 | CLI / DSH / 合同 / 发布集成 | `outputs/hole066/s5/REPRO.md` |
| S6 | 预览 / 原生渲染 / 文字 / 公开文档 | `outputs/hole066/s6/REPRO.md` |

### 修复后的真实读数

| 批 | 聚焦读数 |
|---|---|
| S1 | 290 passed（part-first / 536 / 700f / 548b / 700q / 700h / 548j 等集合，`-n 0`） |
| S2 | 204 passed（基线 176，新增 28；lceda apply / adapter / transport） |
| S3 | 302 passed, 1 skipped |
| S4 | 148 passed；独立复验 133 |
| S6 | 170 passed（adapter / doc_claims / group assembler） |

发布面读数：Python 全量 **15979 passed / 113 skipped / 1 xfailed**；候选聚焦
**897 passed / 6 skipped**；Connector **983**；DSH **279 passed / 1 skipped**；Rust 全绿。
S5 未单列修复批，其 help/合同漂移与根 shim 版本按 S5 报告交发布面处置。

- **仍未承诺**：任意组数/拓扑、CBB 边界、真机视觉；`lcedaapply` 的公开入口另批决定。
  下一步是把官方 geometry 与 bridge census 统一，之后才谈声明 baseline 的继续写。
- 旧读数（2026-11-30 及更早）保留在下面各节，按时间读，不要当当前状态。

## 当前落点（2026-11-30，代码基线 `b7162d8`，已推送）

- **`origin/main` = `68cb477`**（审查线的 4 笔已由他们推送）；本线今天 11 笔推到了 `b7162d8`。
  本地 HEAD 比远端多 1 笔，就是这份文档更新本身，**未推**。2026-11-30 共八批入库，验收账在
  [`evidence/FIXLINE/WAVE-639.md`](../evidence/FIXLINE/WAVE-639.md)（本地 gitignored）。
- **本线域已收口**：洞只剩三条，且都要先扩模型（见「待派」第 5 条），不是再派一批能解决的。
- **洞的全账不在本文件**：逐条状态看 `outputs/hole6xx/TRIAGE.md`（636–643 各一份），
  对账口径 `outputs/hole646/INVENTORY.md`（截至 `5e381f6`，**数字已过期**）；
  修复账、本线裁决与整合闸见 [`evidence/FIXLINE/README.md`](../evidence/FIXLINE/README.md) §1/§3/§6。
- **别再照旧清单开工**：639/640/643 的共享 18 条、636B-02、691b 已在 2026-11-30 修完；
  下面「待派」第 5 条只列**还没修的**。

## 待派 / 待做（按优先级）

1. **U-05（要输入才能动）**：`grid=2.5` 归因。八场景 × grid 5.0/2.5 逐行相同，仓库内复现不出；
   需要触发时的 **circuit/presentation（或 `--spec` 路径）、页框、确切命令**。拿到后按
   `evidence/u05/REPORT.md` §三 读每个 module 的 `_lattice_residue`（`drawcompiler:4678` /
   `pagecompiler:5575`）与它自己的 refusal，再决定是否改归因。
2. **U-14 ①（受控写）**：572B 写路径——`place_wire/text/power/netlabel` 各一次 + `doc.save`，
   事后 `delete_primitives` 回收；需单独授权，只碰 `test V4`。
3. **U-14 ②（新缺口）**：4.1.100 没有 `sch_PrimitiveNetLabel` 命名空间（网络标签是
   `sch_PrimitiveAttribute` 的 `Key=='NET'`），`sch.geometry` 的 `netlabels` 段永久 `available:false`
   → `_draw_geometry_readable`（`cli.py:12179`）要求十段全可用，真机上**空页复用闸永远 False**。
   两条出路（connector 派生该段 / Python 受控例外）各需单独一批。
4. **U-14 ③（缺环境）**：566-D-1 同窗口切工程，缺第二个被点名的可动工程（现只有 `test V4` 与一个
   禁地窗口）。
5. **本线域的洞已经收口（2026-11-30 核实）**。此前那张「还开着」的表已作废：`636A-03`
   （`97c2f13` + `21e87b8`）、`636A-04`（`7b7eb26`）、`633A-06`（`882e893`）、`632A-05`（`761aaa0`）、
   `634A-01/02/05/07`、`635A-01`、`633A-04`、`642A-02`、`632A-02`、`645-B-04` 逐条验过，**全部已修**。

   **只剩三条，都要先扩模型，不是一批能扫掉的**：

   | 洞 | 要什么 |
   |---|---|
   | `628A-02` | 母线被辅助绕组按 net-id 序抢走；真判要「同绕组配对」，而 `CircuitSpec` 不记绕组分界 ⇒ 扩 shared 合同（集成锁），需岳点头 |
   | `626A-03` | `ROLES` 词表未扩（披露已加）；真修会改图 |
   | `H639B-2` 的 `straight` 半条 | `TrackSegment` 没有这个字段（ARC 不进图），先扩 parser/geometry |

   **归别线**：`643A-1…9`（`engines/harvest.py`）与 `640A-N2`（`engines/checkup.py`）属 review 域，
   岳 2026-11-30 明示「审查线有人做」。文法值语义的其余项（`630A`/`631A` 家族）与标题栏接线见
   [`tasks/644_title_block_wiring.md`](../tasks/644_title_block_wiring.md)。

## 近期完成（2026-11-30）

- **收尾三笔**（本线域最后三处）：`633A-06` 禁地判据下沉到**物件级**（本体/脚尖/文字全集/导线段
  逐子段裁剪，帧级判据原样保留，一禁地一模块一条不重复）；`636A-03` 的残留半条——把
  `packing-unsat/truncated/rejected` 三个 kind 接进具名优先表（裁决未动，只让它们可见）；
  `632A-05` 在 `docs/schematic-style-spec.md` 补「S-01 的四种写法」对照表。
- **共享半段 18 条**（639/640/643 里 owner=shared 的全部）：`core/{connection,netpath,measure,
  livepath,interconnect,model}.py`。病根一句话——**把「读不出」折成「0 / 没有」，于是
  `INDETERMINATE` 被洗成干净的 `NOT_PROVEN`**；或把「声明自相矛盾」当「声明说了算」（静默删铜）。
- **636B-02**：删掉零生产读者的 `derive_archipelago_ports`，测试改钉 `islandlayout.island_subgraphs`
  的投影，并加了「表 ≡ `__all__` − 错误类」自检。
- **691b**：全目录闸抓到 `test_145d` 14 红（691 的回归），只改夹具修掉，`drawapply.py` 未动。
- **全目录闸**：`23 failed, 14706 passed, 23 skipped, 2 xfailed, 4 errors`；27 红逐条回勾与本轮无关
  （14 条已由 691b 修，其余归别条线的未提交改动或环境）。**教训**：闸的范围按调用图算，
  不按「本批改了哪些文件」算——固定 149 文件子集漏掉了 145d。
- **更早**（U 系列结单、572B 真机回读、623–626 挖洞、565/570/571/572 修复）：读数在 `PROGRESS.md`
  与 `evidence/*/`，本文件不再展开。

## 1. 业务边界

| 可以派给 draw 线 | 不应夹带 |
|---|---|
| PresentationSpec、LayoutPlan/PageLayoutPlan、岛/archipelago、候选/verify | review 的 Finding、severity、triage/finalize 或报告结论 |
| 布局/布线、文字/旗标、pageframe/textmetrics、draw apply/lint | shared parser/model/bridge 的顺手重写 |
| edit 引擎与画布写侧（edit 不另设第三业务线） | 复制 rules.facts / rules.decap 的电气判断 |
| `commands/draw.py` 的 draw/edit/layout-lint/pintable/validate 注册分派 | review/shared 命令或 apply 的新 DSH 暴露 |
| DSH 离线 `boardwise_draw_compile` / `boardwise_draw_lint` | live page、daemon、apply 或 TS 侧业务判断 |

依赖方向只能是 **draw → shared / draw**。地网域/自动网名、NC/引脚连通、去耦库存与
CapDecision 只从 shared 公共合同读取；不得靠 import review 或复制函数“走捷径”。

### 工程实现约束（岳 2026-11-14 补充）

1. **仅在已确认的引擎开发任务中改实现。** 复用既有解释器和 build/route/flag/text 链，
   只修已证明的缺口；不另起并行实现，不为单张图增加特例、候选或评分规则。
2. **控制模块与代码耦合。** 明确输入、输出与模块职责，减少跨模块内部状态依赖；
   不堆积临时变量、重复派生值和一次性状态。保留能说明含义的命名中间值，
   不为减少变量而把复杂计算塞进长表达式，也不为了拆函数扩大接口。
3. **工具优先考虑 Rust。** 新增独立工具优先使用 Rust，并复用现有 Rust workspace 与合同；
   现有解释器的局部修复沿原链进行。算法优化与语言迁移分批，
   不因使用 Rust 而再造一套绘制引擎；平台边界见 `docs/rust-platform.md`。
4. **审查线与绘制线独立。** 不新增 draw→review 或 review→draw 依赖；
   共用能力只经 shared 公共合同，shared 变更单独走 `tasks/shared-platform.md` 集成批。
   派单文件域不重叠，不借共享文件或可变全局状态把两线绑在一起。
5. **代码可读性优先。** 使用清楚的命名、显式步骤和单一职责；可以多写几行，
   不为节省 token 压缩成难读的一行、嵌套表达式或隐式控制流。

## 2. 公开入口与算法锚

- CLI：`draw`、`edit`、`lint`（layout lint）、`pintable`、`validate`。
- DSH：新增的两个工具仅走离线 `draw compile` 与 `draw lint --snapshot --render`；
  旧 8 个工具顺序不变，新工具是第 9/10 个，没有 `boardwise_draw_apply`。
- 0.6.0 的绘制门槛仍是：反激 `draw compile` 出 `ok=True`，且岳亲眼看 SVG
  「一眼认出反激」。机器 `ok=True` 不等于这道人的门槛已经关闭。542 的 P4 已于
  2026-10-27 同时通过逐脚、lint、主代理/独立代理视觉、岳人眼与重开 `saved_verified`；
  这只关闭该候选，后续新页仍须各自过三关。
- 任何要交给用户的原理图必须依次过：① 编译/可读性 `ok=True`；② 对照源网表逐脚连通；
  ③ 渲染后逐岛视觉自审。缺一不交付，也不许把失败候选落到真实画布。
- **547 / 548 阶梯（2026-11-07…11-14）的逐批记录已移出本文件。** 任务书在
  `tasks/547_smart_medicine_box.md` 与 `tasks/548_drawing_capability_ladder.md`；逐批证据在
  `evidence/548*/`；时间线在 `PROGRESS.md`（grep `548`）。**仍在生效的几何合同**：
  `seriesBranches`（548B1：封闭五键、恰好两件、id/声明去重、无数字/坐标）、`serviceGroups`（548J）、
  `railClustering`（548M/M2，power 与 gnd 同策略）——三个键今天仍在 `core/presentationspec.py` 与
  `engines/drawcompiler.py` 里；语义以 [`docs/draw.md`](../docs/draw.md) 与代码为准，本文件不再逐批复述。
- **547 仍按 G 段暂停收口处理**：不重开 G1，不借辅助成果关闭自动线，也不宣称自动整页或可投板；
  下一步只做「岳手动关闭重开 `test V4` 后只读比对 → 完整四线 + 卫生检查 → 最终复验」。


## 3. 派单规则

1. 绘图派单写清要解决的读图问题。需要改引擎时另开开发单，每单只补一个通用缺口或集成点，
   写清文件域、复现基线与相邻测试。
2. **算法与迁移永不同批**：不改共享 import 时顺手调布局，也不在算法批里做 Rust 翻译。
3. 需要 shared 电气合同、parser/model/bridge/CLI 变化时，改走 `tasks/shared-platform.md`
   的集成锁；不得把 draw→review 边登记成新 legacy。
4. 几何或输出变化必须给前后指纹/图像证据；纯解耦批则要求逐字节或行为等价，不能趁红灯改图。
5. 全量、共享底座与真机串行；真机只碰任务书逐字点名的 `test`/`test2`。删除、git 写、
   push、发布和 worktree 操作逐次问岳。

## 4. 验收与交接

- 小批先跑 `tests/test_540_cli_draw.py` 与对应 drawcompiler/drawapply/lint/edit/pintable
  邻域；owner 变更另跑 `tests/test_owner_rules.py` 和 layer 守卫。
- DSH draw 改动跑 `dsh-plugin` typecheck/test/build 与 `npm run smoke:draw`；真实 smoke
  只用公开/合成输入，不连接编辑器，不删除产物。
- 交接必须说明机器闸、逐脚连通、视觉自审各自证据；不适用时写不适用及原因，不能互相替代。
- **基准口径（548O 复盘，2026-11-14）**：`geometry_sha256` 只是**指纹**，证明"没挪动"，
  不证明"能看"——**不得把「逐字节不变」写成通过**。真基准只有一张：岳接受过的图；在出现
  之前如实写"没有质量基准"。`docs/draw.md` §Baseline 的 P44 四项按功能关系验收：
  P1 宿主脚侧/脚序与同组端子对齐、P2 功能组本地旗、P3 无多余绕行及可见连接、
  P4 功能子组关系与一致对齐；距离和原点跨度逐项记录，不能代替视觉结论。
- **P44 指标勘误（岳 2026-11-14 明确授权）**：以 P44 样例为准，按功能关系修正机械指标。
  P1 统一距离 30–65 与 P4 原点纵向跨度 ≥60 退役；P44 实测距离为 50/95/70/205/165、
  原点跨度 265×25，均只作诊断，不设成新阈值。旧候选 RST 的无必要绕行仍是拒因，
  不能因撤下错误跨度门槛就把旧图放行。
- **勘误（同日）**：`8802d317cfae…` 作废——它是 **548L 自己**的候选（`evidence/548L/README.md:32`，
  原始值 `evidence/548L/renders/cand1.layout.json:581`），当时已被视觉闸判废；548M 起被当作
  "默认页逐字节不变"的验收线，548N2/548O 沿用，于是三批的验收合起来只证明了"没变坏"。
  它也不是"默认页"：那个 spec 带着 `stubLaneReserve: true`，开关全关是 `81557467…`。
  三批的**能力**读数（旗数、拒因、变异红项）不受影响，失效的只有"以不变当通过"这一句。
- CH343/534 等既有工作已在 `0f638de` 提交，按原任务归属，不因 540 解耦而变成 540 成果。
- Rust 顺序：纯函数/几何、parser/model、review 之后才到 draw；connector/DSH 薄适配可留 TS。

**当前 worktree 状态**：542 经岳批准使用 `E:\boardwise-wt-draw` / `drawing-line`；
`E:\boardwise` 主工作区及其未提交 201H 文件保留，`E:\boardwise-wt520` 仍是只读证据档案。
542 P0 已冻结；后续隔离仍须先写清路径、分支、owner、集成锁和证据保留并逐次申请。
